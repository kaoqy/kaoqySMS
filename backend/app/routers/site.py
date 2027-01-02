"""隔离的站点会话、号码分配及私有短信。"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, time, timedelta, timezone
from typing import NoReturn
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from ..config import settings
from ..db import begin_serial_write, get_db
from ..deps import (
    NO_STORE,
    SITE_COOKIE,
    SITE_COOKIE_PATH,
    current_user,
    current_user_ready,
    no_store,
    site_write_guard,
)
from ..errors import fail
from ..expiry import SHANGHAI, shanghai_now
from ..models import (
    Admin,
    AuditLog,
    Number,
    RedeemCode,
    Sms,
    TelegramBinding,
    TelegramChallenge,
    User,
    UserRedemption,
    utcnow,
)
from ..schemas import (
    CompletePasswordIn,
    NumberRenewIn,
    RedeemIn,
    SiteLoginIn,
    SitePasswordIn,
    SiteRegisterIn,
    SmsSendIn,
    TelegramBindIn,
    TelegramVerifyIn,
)
from ..security import create_session_token, hash_password, mask_phone, verify_password
from ..services import (
    entitlements,
    notify,
    oauth,
    redemptions,
    settings_store,
    sms,
    sms_send,
    turnstile,
)
from ..traffic import RateLimiter

router = APIRouter(dependencies=[Depends(no_store), Depends(site_write_guard)])
_limiter = RateLimiter()


def _error(status: int, code: str, message: str) -> NoReturn:
    fail(status, code, message, headers=NO_STORE)


def _rate(key: str, limit: int, window: int = 60) -> int:
    result = _limiter.consume(key, limit, window)
    if not result.allowed:
        fail(429, "RATE_LIMITED", "请求过于频繁，请稍后重试",
             headers={**NO_STORE, "Retry-After": str(result.retry_after)})
    return result.retry_after


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _registration_quota(db: Session) -> None:
    daily = settings_store.get_int("site_register_daily_limit", 0)
    hourly = settings_store.get_int("site_register_hourly_limit", 0)
    now = utcnow()
    if daily > 0:
        start_local = datetime.combine(shanghai_now().date(), time.min, SHANGHAI)
        start = start_local.astimezone(timezone.utc).replace(tzinfo=None)
        if db.query(User).filter(User.created_at >= start).count() >= daily:
            _error(429, "REGISTRATION_LIMIT", "今日站点注册名额已满，请稍后再试")
    if hourly > 0 and db.query(User).filter(User.created_at >= now - timedelta(hours=1)).count() >= hourly:
        _error(429, "REGISTRATION_LIMIT", "最近一小时注册名额已满，请稍后再试")


def _set_cookie(response: Response, user: User) -> None:
    token = create_session_token(user.username, kind="user", version=user.auth_version)
    response.set_cookie(SITE_COOKIE, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=settings.session_days * 86400, path=SITE_COOKIE_PATH)


def _oauth_redirect(path: str) -> RedirectResponse:
    response = RedirectResponse(path, status_code=303)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/oauth/nodeloc/status")
def nodeloc_oauth_status(request: Request):
    config = oauth.load_config()
    return {"ok": True, "data": {
        "enabled": config is not None,
        "provider": "NodeLoc",
        "email_scope": bool(config and config.has_email_scope),
        # 让登录页/设置页能看到服务端实际生成的回调，便于和 NodeLoc 登记值核对。
        "callback_url": oauth.effective_callback(request),
    }}


@router.get("/oauth/nodeloc/start")
def nodeloc_oauth_start(request: Request, next: str = "/me", db: Session = Depends(get_db)):
    config = oauth.load_config()
    if config is None:
        _error(404, "OAUTH_DISABLED", "管理员尚未启用 NodeLoc 登录")
    _rate(f"oauth-start:{_ip(request)}", 20, 600)
    redirect_uri = oauth.redirect_uri(config, oauth.request_base(request))
    state, verifier, nonce = oauth.begin(db, config, redirect_uri, next)
    response = RedirectResponse(oauth.authorization_url(config, redirect_uri, state, verifier, nonce),
                                status_code=302)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/oauth/nodeloc/callback")
def nodeloc_oauth_callback(request: Request, code: str | None = None, state: str | None = None,
                           error: str | None = None, db: Session = Depends(get_db)):
    config = oauth.load_config()
    if config is None:
        return _oauth_redirect("/login?oauth_error=disabled")
    if error:
        return _oauth_redirect("/login?oauth_error=access_denied")
    if not code or not state:
        return _oauth_redirect("/login?oauth_error=invalid_request")
    saved = oauth.consume_state(db, state)
    if saved is None:
        return _oauth_redirect("/login?oauth_error=state")
    try:
        profile = oauth.exchange_identity(config, code, saved.redirect_uri, saved.verifier, saved.nonce)
        user, _linked = oauth.upsert_user(db, config, profile)
    except oauth.OAuthError as exc:
        return _oauth_redirect(f"/login?oauth_error={exc.code}")
    target = saved.next_path if saved.next_path in ("/me", "/shop") else "/me"
    if not user.password_set:
        target = f"/set-password?{urlencode({'next': target})}"
    response = _oauth_redirect(target)
    _set_cookie(response, user)
    return response


@router.post("/register", status_code=201)
def register(body: SiteRegisterIn, request: Request, db: Session = Depends(get_db)):
    _rate(f"site-registration:{_ip(request)}", 5, 900)
    if db.query(Admin.id).first() is None:
        _error(409, "SETUP_REQUIRED", "请先初始化站点")
    _registration_quota(db)
    ok, message = turnstile.verify(body.turnstile_token, _ip(request))
    if not ok:
        _error(400, "TURNSTILE_FAILED", message)
    username = body.username.lower()
    email = (body.email or "").strip().lower() or None
    if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        _error(422, "VALIDATION", "邮箱格式不正确")
    db.rollback()
    user = User(username=username, email=email, password_hash=hash_password(body.password), status="active")
    db.add(user)
    try:
        db.flush()
        db.add(AuditLog(actor=f"user:{user.id}", action="site_register", target_type="site_user",
                        target_id=str(user.id), ip=_ip(request)))
        db.commit()
    except IntegrityError:
        db.rollback()
        _error(409, "CONFLICT", "用户名或邮箱已被使用")
    return {"ok": True, "data": {"username": username}}


@router.post("/login")
def login(body: SiteLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    username = body.username.lower()
    ip = _ip(request)
    account_bucket = f"site-login:{ip}:{username}"
    _rate(f"site-login-ip:{ip}", 30, 900)
    _rate(account_bucket, 5, 900)
    ok, message = turnstile.verify(body.turnstile_token, ip)
    if not ok:
        _error(400, "TURNSTILE_FAILED", message)
    user = db.query(User).filter_by(username=username).first()
    if user and user.status == "active" and not user.password_set:
        _error(403, "PASSWORD_SETUP_REQUIRED", "请先使用 NodeLoc 登录并设置站点密码")
    if not user or user.status != "active" or not verify_password(body.password, user.password_hash):
        _error(401, "AUTH_FAILED", "用户名或密码错误")
    user.last_login_at = utcnow()
    db.commit()
    _limiter.clear(account_bucket)
    _set_cookie(response, user)
    return {"ok": True, "data": {"username": user.username}}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(SITE_COOKIE, path=SITE_COOKIE_PATH, httponly=True, samesite="lax",
                           secure=settings.cookie_secure)
    return {"ok": True, "data": {"logged_out": True}}


@router.get("/me")
def me(db: Session = Depends(get_db), user: User = Depends(current_user)):
    # 发信箱入口仅在支持发信的 provider 号码/已有发信记录时出现；
    # kitesim 号码不产生任何发信入口。
    owned_providers = [row[0] for row in db.query(Number.provider)
                       .filter(Number.owner_user_id == user.id).distinct().all()]
    has_sendable = any(sms_send.provider_can_send(p) for p in owned_providers)
    has_outbox = has_sendable or db.query(Sms.id).filter(
        Sms.direction == "outbound", Sms.owner_user_id == user.id).first() is not None
    return {"ok": True, "data": {
        "username": user.username, "email": user.email, "avatar_url": user.avatar_url,
        "password_set": user.password_set, "oauth": bool(user.oauth_issuer),
        "last_login_at": redemptions.utc_iso(user.last_login_at),
        "has_sendable_number": has_sendable, "has_outbox": has_outbox,
    }}


@router.post("/complete-password")
def complete_password(body: CompletePasswordIn, response: Response, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    if user.password_set:
        _error(409, "PASSWORD_ALREADY_SET", "站点密码已经设置，请使用修改密码")
    _rate(f"site-password-setup:{user.id}", 5, 900)
    user_id, version = user.id, user.auth_version
    db.rollback()
    begin_serial_write(db)
    row = db.query(User).filter(User.id == user_id, User.status == "active").with_for_update().first()
    if row is None or row.auth_version != version:
        _error(401, "AUTH_FAILED", "站点会话已失效")
    if row.password_set:
        _error(409, "PASSWORD_ALREADY_SET", "站点密码已经设置，请使用修改密码")
    row.password_hash = hash_password(body.new_password)
    row.password_set = True
    row.auth_version = version + 1
    db.commit()
    db.refresh(user)
    _set_cookie(response, user)
    return {"ok": True, "data": {"changed": True, "password_set": True}}


@router.post("/change-password")
def change_password(body: SitePasswordIn, response: Response, db: Session = Depends(get_db),
                    user: User = Depends(current_user_ready)):
    _rate(f"site-password:{user.id}", 5, 900)
    user_id, old_hash, version = user.id, user.password_hash, user.auth_version
    if not verify_password(body.old_password, old_hash):
        _error(400, "AUTH_FAILED", "原密码不正确")
    db.rollback()
    new_hash = hash_password(body.new_password)
    changed = db.query(User).filter(User.id == user_id, User.status == "active",
                                    User.auth_version == version).update(
        {User.password_hash: new_hash, User.auth_version: version + 1}, synchronize_session=False)
    if changed != 1:
        db.rollback()
        _error(409, "CONFLICT", "会话已变更，请重新登录后再试")
    db.commit()
    db.refresh(user)
    _set_cookie(response, user)
    return {"ok": True, "data": {"changed": True}}


@router.get("/available-numbers")
def available_numbers(request: Request, country: str | None = Query(None, max_length=8),
                      page: int = Query(1, ge=1, le=1_000_000),
                      size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    """兑换目录不要求登录；只返回脱敏信息，兑换时再校验站点会话。"""
    _rate(f"site-shop:{_ip(request)}", 60)
    filters = redemptions.pool_filter(shanghai_now(), 30)
    countries = [c for (c,) in (db.query(Number.country_code).filter(*filters)
                                .distinct().order_by(Number.country_code).all())]
    query = db.query(Number).filter(*filters)
    if country:
        query = query.filter(Number.country_code == country.strip().upper())
    total = query.count()
    rows = query.order_by(Number.id.desc()).offset((page - 1) * size).limit(size).all()
    # 管理员标签是任意文本，可能包含完整号码、邮箱等内部元数据；不发给尚未兑换的人。
    # 上游真实到期时间只属于管理员，前台库存卡片不返回任何 KiteSim 日期。
    items = [{"id": n.public_slug, "phone_masked": mask_phone(n.phone_number), "country_code": n.country_code,
              "package_id": n.package_id, "label": None} for n in rows]
    return {"ok": True, "data": {"items": items, "countries": countries, "total": total, "page": page,
                                 "size": size, "billing": "monthly"}}


@router.post("/redeem")
def redeem(body: RedeemIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    _rate(f"site-redeem-user:{user.id}", 15, 600)
    _rate(f"site-redeem-ip:{_ip(request)}", 45, 600)
    try:
        output = redemptions.redeem(db, user_id=user.id, username=user.username,
                                   code=body.code, number_id=body.number_id)
    except IntegrityError:
        _error(409, "CONFLICT", "号码状态已变化，请重新选择")
    except OperationalError:
        fail(503, "BUSY", "兑换暂时不可用，请稍后重试", headers={**NO_STORE, "Retry-After": "2"})
    return {"ok": True, "data": output}


@router.get("/my/numbers")
def my_numbers(page: int = Query(1, ge=1, le=1_000_000), size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    counts = redemptions.sms_counts(db, user.id)
    query = db.query(Number).filter(Number.owner_user_id == user.id)
    total = query.count()
    rows = (query.outerjoin(counts, Number.id == counts.c.number_id).add_columns(counts.c.total)
            .order_by(Number.id.desc()).offset((page - 1) * size).limit(size).all())
    now = shanghai_now()
    sendable_accounts = {n.account_id for n, _ in rows
                         if sms_send.provider_can_send(n.provider)}
    send_used = sms_send.outbound_counts(db, sendable_accounts)
    items = []
    for n, count in rows:
        item = redemptions.mine(n, count or 0, now)
        item["can_send"] = sms_send.provider_can_send(n.provider)
        item["sms_send_quota"] = (sms_send.quota(send_used.get(n.account_id, 0))
                                  if item["can_send"] else None)
        items.append(item)
    return {"ok": True, "data": {"items": items,
                                  "total": total, "page": page, "size": size}}


def _owned_number(db: Session, user: User, number_id: int) -> Number:
    if not 0 < number_id < 2**63:
        _error(404, "NOT_FOUND", "号码不存在")
    number = db.query(Number).filter(Number.id == number_id, Number.owner_user_id == user.id).first()
    if number is None:
        _error(404, "NOT_FOUND", "号码不存在")
    return number


def _require_entitlement(number: Number, now: datetime) -> None:
    if not entitlements.is_active(number, now):
        _error(403, "ENTITLEMENT_EXPIRED", "该号码的站点使用期已结束，请先在用户中心续期")


def _inbox(db: Session, user: User, number: Number, limit: int, *, refreshed: bool = False,
           added: int = 0) -> dict:
    now = shanghai_now()
    query = db.query(Sms).filter(Sms.number_id == number.id,
                                 Sms.direction == "inbound",
                                 Sms.owner_user_id == user.id)
    rows = query.order_by(Sms.id.desc()).limit(limit).all()
    # 未取满 limit 时行数就是总数；满页时对未限行的基础查询计数。
    total = len(rows) if len(rows) < limit else query.count()
    items = [{"id": row.id, "sender": row.sender, "content": row.content,
              "code": row.code, "send_time": row.send_time} for row in rows]
    interval = max(5, settings_store.get_int("mcp_refresh_interval", 10))
    return {"ok": True, "data": {"number": redemptions.mine(number, total, now), "items": items,
                                  "total": total, "fetched_at": redemptions.utc_iso(utcnow()),
                                  "refreshed": refreshed, "added": added,
                                  "next_refresh_after": interval}}


@router.get("/my/numbers/{number_id}/sms")
def my_sms(number_id: int, limit: int = Query(50, ge=1, le=200),
           db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    number = _owned_number(db, user, number_id)
    now = shanghai_now()
    _require_entitlement(number, now)
    _rate(f"site-inbox:{user.id}", 12)
    if number.effective_status(now) == "active":
        return _inbox(db, user, number, limit)


@router.post("/my/numbers/{number_id}/refresh")
def refresh_my_sms(number_id: int, limit: int = Query(50, ge=1, le=200),
                   db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    """直接向上游刷新一次；后台轮询计划同步重新开始计时。"""
    number = _owned_number(db, user, number_id)
    now = shanghai_now()
    _require_entitlement(number, now)
    _rate(f"site-inbox:{user.id}", 12)
    interval = max(5, settings_store.get_int("mcp_refresh_interval", 10))
    _rate(f"site-refresh:{user.id}:{number.id}", 1, interval)
    result = sms.request_refresh(db, number)
    if not result["refreshed"]:
        if result["reason"] == "cooldown":
            fail(429, "UPSTREAM_BUSY", "上游限流冷却中，请稍后重试",
                 headers={**NO_STORE, "Retry-After": str(max(1, result["retry_after"]))})
        if result["reason"] == "inactive":
            _error(409, "NUMBER_INACTIVE", "该号码当前不在生效状态，无法刷新")
        _error(409, "REFRESH_BUSY", "该号码正在刷新中，请稍后再试")
    db.refresh(number)
    return _inbox(db, user, number, limit, refreshed=True, added=result["added"])


def _public_number(db: Session, slug: str) -> Number:
    number = (db.query(Number)
              .filter(Number.public_slug == slug, Number.is_public.is_(True),
                      Number.owner_user_id.is_(None))
              .first())
    if number is None or number.effective_status(shanghai_now()) != "active":
        _error(404, "NOT_FOUND", "号码不存在或未公开")
    return number


@router.get("/public-numbers/{slug}/send-info")
def public_send_info(slug: str, db: Session = Depends(get_db),
                     user: User = Depends(current_user_ready)):
    """登录用户查看公开号码发信能力与剩余配额（打开弹窗前）。"""
    number = _public_number(db, slug)
    can_send = sms_send.provider_can_send(number.provider)
    return {"ok": True, "data": {
        "can_send": can_send, "provider": number.provider or "kitesim",
        "sms_send_quota": (sms_send.quota(
            sms_send.outbound_count(db, number.account_id))
            if can_send else None)}}


@router.post("/public-numbers/{slug}/sms/send")
def send_from_public(slug: str, body: SmsSendIn, request: Request,
                     db: Session = Depends(get_db),
                     user: User = Depends(current_user_ready)):
    """公开号码发短信：必须登录站点用户，未登录由依赖层 401 拦截。"""
    _rate(f"site-send:{user.id}", 10, 600)
    _rate(f"site-send-ip:{_ip(request)}", 30, 600)
    number = _public_number(db, slug)
    result = sms_send.send(db, number, body.to, body.content,
                           sender_user_id=user.id)
    db.add(AuditLog(actor=f"user:{user.id}", action="sms_send_public",
                    target_type="number", target_id=str(number.id),
                    payload={"quota_remaining":
                             result["sms_send_quota"]["remaining"]},
                    ip=_ip(request)))
    db.commit()
    return {"ok": True, "data": result}


@router.post("/my/numbers/{number_id}/sms/send")
def send_from_mine(number_id: int, body: SmsSendIn, request: Request,
                   db: Session = Depends(get_db),
                   user: User = Depends(current_user_ready)):
    """私有号码发短信：仅持有者（非持有者 404 不泄露），且使用期有效。"""
    _rate(f"site-send:{user.id}", 10, 600)
    number = _owned_number(db, user, number_id)
    _require_entitlement(number, shanghai_now())
    result = sms_send.send(db, number, body.to, body.content,
                           sender_user_id=user.id)
    db.add(AuditLog(actor=f"user:{user.id}", action="sms_send_private",
                    target_type="number", target_id=str(number.id),
                    payload={"quota_remaining":
                             result["sms_send_quota"]["remaining"]},
                    ip=_ip(request)))
    db.commit()
    return {"ok": True, "data": result}


@router.get("/my/outbox")
def my_outbox(page: int = Query(1, ge=1, le=1_000_000),
              size: int = Query(20, ge=1, le=100),
              db: Session = Depends(get_db),
              user: User = Depends(current_user_ready)):
    """我的发信箱：只看自己发送的记录（公开号/私有号均含），分页倒序。"""
    query = db.query(Sms).filter(Sms.direction == "outbound",
                                 Sms.owner_user_id == user.id)
    total = query.count()
    rows = (query.order_by(Sms.id.desc())
            .offset((page - 1) * size).limit(size).all())
    numbers = {n.id: n for n in db.query(Number).filter(
        Number.id.in_({r.number_id for r in rows})).all()} if rows else {}
    return {"ok": True, "data": {
        "items": [sms_send.serialize_outbox(r, numbers.get(r.number_id))
                  for r in rows],
        "total": total, "page": page, "size": size}}


@router.post("/my/numbers/{number_id}/renew")
def renew_number(number_id: int, body: NumberRenewIn, background: BackgroundTasks,
                 db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    """使用兑换码延长站点使用期；上游真实续费仍由管理员在后台完成。"""
    _rate(f"site-renew-user:{user.id}", 10, 600)
    try:
        output = redemptions.renew(db, user_id=user.id, username=user.username,
                                   code=body.code, number_id=number_id)
    except IntegrityError:
        _error(409, "CONFLICT", "号码状态已变化，请重试")
    except OperationalError:
        fail(503, "BUSY", "续期暂时不可用，请稍后重试", headers={**NO_STORE, "Retry-After": "2"})
    background.add_task(notify.renewal_requested, output["phone_display"], user.username,
                        output["entitlement_days"], output.get("expire_at") or "")
    return {"ok": True, "data": output}


@router.get("/my/redemptions")
def my_redemptions(page: int = Query(1, ge=1, le=1_000_000), size: int = Query(20, ge=1, le=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    query = (db.query(UserRedemption, RedeemCode, Number).select_from(UserRedemption)
             .join(RedeemCode, RedeemCode.id == UserRedemption.code_id)
             .outerjoin(Number, Number.id == UserRedemption.number_id)
             .filter(UserRedemption.user_id == user.id))
    total = query.count()
    rows = query.order_by(UserRedemption.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [redemptions.record(*row) for row in rows],
                                  "total": total, "page": page, "size": size}}


_BIND_LIFETIME = 600


def _telegram(db: Session, user_id: int) -> dict:
    bot = notify.shared_bot()
    binding = db.get(TelegramBinding, user_id)
    return {"bot_ready": bot is not None, "bot_username": bot.username if bot else None,
            "tg_chat_id": binding.chat_id if binding else None,
            "verified": bool(bot and binding and binding.bot_id == bot.bot_id)}


def _bind_digest(user_id: int, chat_id: str, bot_id: str, code: str) -> str:
    return hmac.new(settings.session_secret.encode(), f"telegram:{user_id}:{chat_id}:{bot_id}:{code}".encode(),
                    hashlib.sha256).hexdigest()


def _lock_user(db: Session, user: User) -> int:
    user_id, version = user.id, user.auth_version
    db.rollback()
    begin_serial_write(db)
    row = db.query(User).filter(User.id == user_id).with_for_update().first()
    if row is None or row.status != "active" or row.auth_version != version:
        _error(401, "AUTH_FAILED", "站点会话已失效")
    return user_id


@router.get("/me/telegram")
def get_telegram(db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    return {"ok": True, "data": _telegram(db, user.id)}


@router.post("/me/telegram/bind")
def bind_telegram(body: TelegramBindIn, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(current_user_ready)):
    chat_id = body.chat_id
    if int(chat_id) >= 2**52:
        _error(422, "VALIDATION", "请输入有效的私聊 Chat ID")
    _rate(f"site-telegram-bind:{user.id}", 3, 600)
    _rate(f"site-telegram-chat:{chat_id}", 3, 600)
    _rate(f"site-telegram-ip:{_ip(request)}", 15, 600)
    bot = notify.shared_bot()
    if not bot:
        _error(503, "BOT_UNAVAILABLE", "站点尚未启用共用 Bot")
    code = f"{secrets.randbelow(100_000_000):08d}"
    user_id = _lock_user(db, user)
    digest = _bind_digest(user_id, chat_id, bot.bot_id, code)
    challenge = db.get(TelegramChallenge, user_id)
    if challenge is None:
        challenge = TelegramChallenge(user_id=user_id)
        db.add(challenge)
    challenge.chat_id = chat_id
    challenge.bot_id = bot.bot_id
    challenge.code_digest = digest
    challenge.attempts_left = 5
    challenge.expires_at = utcnow() + timedelta(seconds=_BIND_LIFETIME)
    db.commit()
    text = (f"kaoqySMS · Chat ID 绑定验证码：<code>{code}</code>\n"
            "10 分钟内在发起绑定的网页填写。如果不是你发起的，请忽略，不要分享此验证码。")
    if not notify.send_via(bot.token, chat_id, text):
        db.query(TelegramChallenge).filter_by(user_id=user_id, code_digest=digest).delete()
        db.commit()
        _error(502, "UPSTREAM_ERROR", "未能发送验证码。请先在 Telegram 打开共用 Bot 并点 Start，再核对 Chat ID")
    return {"ok": True, "data": {"expires_in": _BIND_LIFETIME}}


@router.post("/me/telegram/verify")
def verify_telegram(body: TelegramVerifyIn, db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    _rate(f"site-telegram-verify:{user.id}", 8, 600)
    bot = notify.shared_bot()
    if not bot:
        _error(503, "BOT_UNAVAILABLE", "站点尚未启用共用 Bot")
    with notify.sms_delivery_guard:
        user_id = _verify_binding(db, user, bot, body.code)
    return {"ok": True, "data": _telegram(db, user_id)}


def _verify_binding(db: Session, user: User, bot: notify.BotConfig, code: str) -> int:
    user_id = _lock_user(db, user)
    challenge = db.get(TelegramChallenge, user_id)
    if (challenge is None or challenge.expires_at <= utcnow() or challenge.attempts_left <= 0
            or challenge.bot_id != bot.bot_id):
        _error(409, "BIND_EXPIRED", "验证码已失效，请重新发送")
    digest = _bind_digest(user_id, challenge.chat_id, bot.bot_id, code)
    if not hmac.compare_digest(digest, challenge.code_digest):
        challenge.attempts_left -= 1
        db.commit()
        _error(400, "BIND_CODE_INVALID", "验证码不正确")
    binding = db.get(TelegramBinding, user_id) or TelegramBinding(user_id=user_id)
    binding.chat_id = challenge.chat_id
    binding.bot_id = bot.bot_id
    binding.verified_at = utcnow()
    db.add(binding)
    db.delete(challenge)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        _error(409, "CHAT_IN_USE", "该 Chat ID 已绑定另一个站点账号，请先解除原绑定")
    return user_id


@router.delete("/me/telegram")
def unbind_telegram(db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    with notify.sms_delivery_guard:
        user_id = _lock_user(db, user)
        db.query(TelegramBinding).filter_by(user_id=user_id).delete()
        db.query(TelegramChallenge).filter_by(user_id=user_id).delete()
        db.commit()
    return {"ok": True, "data": _telegram(db, user_id)}


@router.post("/me/telegram/test")
def test_telegram(db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    _rate(f"site-telegram-test:{user.id}", 2, 300)
    bot = notify.shared_bot()
    binding = db.get(TelegramBinding, user.id)
    if not bot or not binding or binding.bot_id != bot.bot_id:
        _error(409, "BIND_REQUIRED", "请先验证私聊 Chat ID")
    chat = binding.chat_id
    db.rollback()
    if not notify.send_via(bot.token, chat, "kaoqySMS · 私有短信推送已绑定（测试）"):
        _error(502, "UPSTREAM_ERROR", "发送失败，请确认共用 Bot 可以向你发送消息")
    return {"ok": True, "data": {"sent": True}}
