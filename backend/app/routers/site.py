"""隔离的站点会话、号码分配及私有短信。"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from typing import NoReturn

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from ..config import settings
from ..db import begin_serial_write, get_db
from ..deps import NO_STORE, SITE_COOKIE, SITE_COOKIE_PATH, current_user, no_store, site_write_guard
from ..errors import fail
from ..expiry import expiry_iso, shanghai_now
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
    RedeemIn,
    SiteLoginIn,
    SitePasswordIn,
    SiteRegisterIn,
    TelegramBindIn,
    TelegramVerifyIn,
)
from ..security import create_session_token, hash_password, mask_phone, verify_password
from ..services import notify, redemptions, sms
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


def _set_cookie(response: Response, user: User) -> None:
    token = create_session_token(user.username, kind="user", version=user.auth_version)
    response.set_cookie(SITE_COOKIE, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=settings.session_days * 86400, path=SITE_COOKIE_PATH)


@router.post("/register", status_code=201)
def register(body: SiteRegisterIn, request: Request, db: Session = Depends(get_db)):
    _rate(f"site-registration:{_ip(request)}", 5, 900)
    if db.query(Admin.id).first() is None:
        _error(409, "SETUP_REQUIRED", "请先初始化站点")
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
    user = db.query(User).filter_by(username=username).first()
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
def me(user: User = Depends(current_user)):
    return {"ok": True, "data": {"username": user.username, "email": user.email,
                                  "last_login_at": redemptions.utc_iso(user.last_login_at)}}


@router.post("/change-password")
def change_password(body: SitePasswordIn, response: Response, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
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
def available_numbers(country: str | None = Query(None, max_length=8), page: int = Query(1, ge=1, le=1_000_000),
                      size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
                      _: User = Depends(current_user)):
    filters = redemptions.pool_filter(shanghai_now())
    countries = [c for (c,) in (db.query(Number.country_code).filter(*filters)
                                .distinct().order_by(Number.country_code).all())]
    query = db.query(Number).filter(*filters)
    if country:
        query = query.filter(Number.country_code == country.strip().upper())
    total = query.count()
    rows = query.order_by(Number.id.desc()).offset((page - 1) * size).limit(size).all()
    # 管理员标签是任意文本，可能包含完整号码、邮箱等内部元数据；不发给尚未兑换的人。
    items = [{"id": n.public_slug, "phone_masked": mask_phone(n.phone_number), "country_code": n.country_code,
              "package_id": n.package_id, "label": None, "expire_at": expiry_iso(n.expire_at)} for n in rows]
    return {"ok": True, "data": {"items": items, "countries": countries, "total": total, "page": page, "size": size}}


@router.post("/redeem")
def redeem(body: RedeemIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _rate(f"site-redeem-user:{user.id}", 15, 600)
    _rate(f"site-redeem-ip:{_ip(request)}", 45, 600)
    try:
        output = redemptions.redeem(db, user_id=user.id, username=user.username,
                                   code=body.code, number_id=body.number_id)
    except IntegrityError:
        _error(409, "CONFLICT", "号码状态已变化，请重新选择")
    except OperationalError:
        fail(503, "BUSY", "兑换暂时不可用，请稍后重试", headers={**NO_STORE, "Retry-After": "2"})
    sms.mark_access(output["number_id"])
    return {"ok": True, "data": output}


@router.get("/my/numbers")
def my_numbers(page: int = Query(1, ge=1, le=1_000_000), size: int = Query(20, ge=1, le=100),
               db: Session = Depends(get_db), user: User = Depends(current_user)):
    counts = redemptions.sms_counts(db, user.id)
    query = db.query(Number).filter(Number.owner_user_id == user.id)
    total = query.count()
    rows = (query.outerjoin(counts, Number.id == counts.c.number_id).add_columns(counts.c.total)
            .order_by(Number.id.desc()).offset((page - 1) * size).limit(size).all())
    now = shanghai_now()
    return {"ok": True, "data": {"items": [redemptions.mine(n, count or 0, now) for n, count in rows],
                                  "total": total, "page": page, "size": size}}


@router.get("/my/numbers/{number_id}/sms")
@router.post("/my/numbers/{number_id}/refresh")
def my_sms(number_id: int, limit: int = Query(50, ge=1, le=200),
           db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not 0 < number_id < 2**63:
        _error(404, "NOT_FOUND", "号码不存在")
    number = db.query(Number).filter(Number.id == number_id, Number.owner_user_id == user.id).first()
    if number is None:
        _error(404, "NOT_FOUND", "号码不存在")
    wait = _rate(f"site-inbox:{user.id}", 12)
    now = shanghai_now()
    if number.effective_status(now) == "active":
        sms.mark_access(number_id)
    query = db.query(Sms).filter(Sms.number_id == number_id, Sms.owner_user_id == user.id)
    rows = query.order_by(Sms.id.desc()).limit(limit).all()
    total = max(len(rows), query.count())
    items = [{"id": row.id, "sender": row.sender, "content": row.content,
              "code": row.code, "send_time": row.send_time} for row in rows]
    return {"ok": True, "data": {"number": redemptions.mine(number, total, now), "items": items,
                                  "total": total, "fetched_at": redemptions.utc_iso(utcnow()),
                                  "next_refresh_after": max(10, wait)}}


@router.get("/my/redemptions")
def my_redemptions(page: int = Query(1, ge=1, le=1_000_000), size: int = Query(20, ge=1, le=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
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
def get_telegram(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"ok": True, "data": _telegram(db, user.id)}


@router.post("/me/telegram/bind")
def bind_telegram(body: TelegramBindIn, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    chat_id = body.chat_id
    if int(chat_id) >= 2**52:
        _error(422, "VALIDATION", "请输入有效的私人 Chat ID")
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
def verify_telegram(body: TelegramVerifyIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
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
def unbind_telegram(db: Session = Depends(get_db), user: User = Depends(current_user)):
    with notify.sms_delivery_guard:
        user_id = _lock_user(db, user)
        db.query(TelegramBinding).filter_by(user_id=user_id).delete()
        db.query(TelegramChallenge).filter_by(user_id=user_id).delete()
        db.commit()
    return {"ok": True, "data": _telegram(db, user_id)}


@router.post("/me/telegram/test")
def test_telegram(db: Session = Depends(get_db), user: User = Depends(current_user)):
    _rate(f"site-telegram-test:{user.id}", 2, 300)
    bot = notify.shared_bot()
    binding = db.get(TelegramBinding, user.id)
    if not bot or not binding or binding.bot_id != bot.bot_id:
        _error(409, "BIND_REQUIRED", "请先验证私人 Chat ID")
    chat = binding.chat_id
    db.rollback()
    if not notify.send_via(bot.token, chat, "kaoqySMS · 私有短信推送已绑定（测试）"):
        _error(502, "UPSTREAM_ERROR", "发送失败，请确认共用 Bot 可以向你发送消息")
    return {"ok": True, "data": {"sent": True}}
