"""我的号码 / 短信。"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from ..db import begin_serial_write, get_db
from ..deps import audit, current_admin
from ..errors import fail
from ..expiry import as_shanghai, shanghai_now, storage_time
from ..models import Account, Admin, Number, NumberStatus, Order, Sms, User
from ..providers import ApiError, get_provider
from ..schemas import EntitlementIn, NumberPatch, RenewIn, SmsSendIn
from ..services import account_ops, entitlements, notify, public_feed, sms_send
from ..services import order as order_service
from ..services import sms as sms_service

router = APIRouter()


def _send_quota(used: int) -> dict:
    return sms_send.quota(used)


def _outbound_count(db: Session, account_id: int) -> int:
    return sms_send.outbound_count(db, account_id)


def _serialize(n: Number, now: datetime | None = None, owner_username: str | None = None,
               sms_send_used: int | None = None) -> dict:
    now = now if now is not None else shanghai_now()
    expiry = n.validity(now)
    status = n.effective_status(now)
    entitlement = entitlements.admin_fields(n, now)
    needs = entitlement["needs_upstream_renewal"]
    return {
        "id": n.id, "account_id": n.account_id,
        "provider": n.provider or "kitesim", "country_code": n.country_code,
        "owner_user_id": n.owner_user_id, "owner_username": owner_username,
        "phone_number": n.phone_number, "phone_display": n.phone_display,
        "label": n.label, "status": status, "is_public": n.is_public,
        "public_slug": n.public_slug, "order_no": n.order_no, "order_id": n.order_id,
        "upstream_id": getattr(n, "upstream_id", None),
        # 发短信配额（每 Dial 账号 50 条）；非 Dial 为 None。
        "can_send": sms_send.provider_can_send(n.provider),
        "sms_send_quota": (_send_quota(sms_send_used or 0)
                           if sms_send.provider_can_send(n.provider) else None),
        "sms_count": n.sms_count, "poll_count": n.poll_count or 0,
        # 管理员看到的 expire_at 仍然是上游的真实服务期。
        **expiry,
        **entitlement,
        "last_sms_at": n.last_sms_at.isoformat() if n.last_sms_at else None,
        "last_polled_at": n.last_polled_at.isoformat() if n.last_polled_at else None,
        "last_error": n.last_error,
        "renewable": status == NumberStatus.active.value and expiry["expire_at"] is not None,
        "renewal_pending": needs,
        "renewal_hint": ("用户使用期已超过该号码在上游的真实服务期，请尽快完成真实续费。"
                         if needs else None),
        "upstream_hint": ("该号码的上游服务期即将结束，请提前安排真实续费。"
                          if (n.owner_user_id is not None and entitlement["upstream_expiring"]
                              and not needs) else None),
    }


@router.get("/numbers")
def list_numbers(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                 status: str | None = None, public: bool | None = None,
                 owner: str | None = Query(None, pattern="^(owned|free)$"),
                 renewal: bool | None = None, q: str | None = Query(None, max_length=48),
                 provider: str | None = None,
                 db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    now = shanghai_now()
    query = db.query(Number)
    if provider:
        try:
            get_provider(provider)
        except ApiError as exc:
            fail(422, exc.code, exc.message)
        query = query.filter(Number.provider == provider)
    if status == NumberStatus.active.value:
        query = query.filter(Number.status == status,
                             or_(Number.expire_at.is_(None), Number.expire_at > storage_time(now)))
    elif status == NumberStatus.expired.value:
        query = query.filter(or_(Number.status == status,
                                 and_(Number.status == NumberStatus.active.value,
                                      Number.expire_at <= storage_time(now))))
    elif status:
        query = query.filter(Number.status == status)
    if public is not None:
        query = query.filter(Number.is_public.is_(public))
    if owner == "owned":
        query = query.filter(Number.owner_user_id.is_not(None))
    elif owner == "free":
        query = query.filter(Number.owner_user_id.is_(None))
    if renewal:
        # 用户使用期超过上游真实服务期，或上游已经到期：都需要管理员真实续费。
        query = query.filter(Number.owner_user_id.is_not(None), Number.expire_at.is_not(None),
                             or_(Number.expire_at <= storage_time(now),
                                 and_(Number.user_expire_at.is_not(None),
                                      Number.user_expire_at > Number.expire_at)))
    if q and (term := q.strip()):
        query = query.filter(or_(Number.phone_number.contains(term, autoescape=True),
                                 Number.phone_display.contains(term, autoescape=True),
                                 Number.label.contains(term, autoescape=True)))
    total = query.count()
    rows = query.order_by(Number.id.desc()).offset((page - 1) * size).limit(size).all()
    owners = {}
    owner_ids = {n.owner_user_id for n in rows if n.owner_user_id is not None}
    if owner_ids:
        owners = {uid: username for uid, username in
                  db.query(User.id, User.username).filter(User.id.in_(owner_ids)).all()}
    dial_account_ids = {n.account_id for n in rows
                        if (n.provider or "kitesim") == "dial"}
    send_used = sms_send.outbound_counts(db, dial_account_ids)
    return {"ok": True, "data": {
        "items": [_serialize(n, now, owners.get(n.owner_user_id),
                             sms_send_used=send_used.get(n.account_id, 0))
                  for n in rows],
        "total": total, "page": page, "size": size}}


@router.get("/numbers/{number_id}")
def get_number(number_id: int, db: Session = Depends(get_db),
               _: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    owner = db.get(User, n.owner_user_id) if n.owner_user_id is not None else None
    data = _serialize(
        n, owner_username=owner.username if owner else None,
        sms_send_used=_outbound_count(db, n.account_id)
        if (n.provider or "kitesim") == "dial" else None)
    data["owner"] = ({"id": owner.id, "username": owner.username, "email": owner.email,
                      "status": owner.status} if owner else None)
    order = db.query(Order).filter(Order.order_no == n.order_no).first() if n.order_no else None
    data["order"] = {"order_no": order.order_no,
                     "provider": order.provider or "kitesim", "status": order.status,
                     "channel_amount": order.channel_amount,
                     "channel_currency": order.channel_currency,
                     "paid_at": order.paid_at.isoformat() if order.paid_at else None} \
        if order else None
    rows = (db.query(Sms).filter(Sms.number_id == n.id)
            .order_by(Sms.id.desc()).limit(20).all())
    data["sms_preview"] = [{"id": s.id, "content": s.content, "code": s.code,
                            "direction": s.direction or "inbound",
                            "sender": s.sender, "receiver": s.receiver,
                            "send_time": s.send_time} for s in rows]
    return {"ok": True, "data": data}


@router.patch("/numbers/{number_id}")
def patch_number(number_id: int, body: NumberPatch, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    actor = f"admin:{admin.username}"
    db.rollback()
    with notify.sms_delivery_guard:
        return _patch_number(number_id, body, db, actor)


def _patch_number(number_id: int, body: NumberPatch, db: Session, actor: str):
    begin_serial_write(db)
    n = db.query(Number).filter(Number.id == number_id).with_for_update().first()
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    if body.is_public is not None:
        if body.is_public and n.owner_user_id is not None:
            fail(409, "CONFLICT", "已兑换的号码不能公开")
        if body.is_public and n.effective_status(shanghai_now()) != NumberStatus.active.value:
            fail(409, "CONFLICT", "只有生效中的号码才能公开")
        if body.is_public and not n.is_public:
            # 不回溯公开历史短信：只有公开之后新收到的才 was_public，
            # 避免前任用户/私有期间的验证码被访客读到。
            # 公开号码不参与后台轮询，移除排期并让下一次前台请求重新刷新缓存。
            sms_service.forget_schedule(n.id)
            public_feed.reset_throttle(n.id)
        elif not body.is_public and n.is_public and n.owner_user_id is None:
            public_feed.invalidate(n.id)
            sms_service.restart_schedule(n.id, n.provider)
        n.is_public = body.is_public
    if body.label is not None:
        n.label = body.label
    audit(db, actor=actor, action="number_patch",
          target_type="number", target_id=number_id, payload=body.model_dump())
    return {"ok": True, "data": _serialize(n)}


@router.delete("/numbers/{number_id}")
def delete_number(number_id: int, db: Session = Depends(get_db),
                  admin: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    if n.effective_status(shanghai_now()) == NumberStatus.active.value:
        fail(409, "CONFLICT", "生效中的号码不能删除，请先等它过期")
    n.status = NumberStatus.released.value
    n.is_public = False
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="number_release",
          target_type="number", target_id=number_id)
    return {"ok": True, "data": {"released": number_id}}


@router.get("/numbers/{number_id}/sms")
def number_sms(number_id: int, limit: int = Query(100, ge=1, le=300),
               db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    rows = (db.query(Sms).filter(Sms.number_id == n.id)
            .order_by(Sms.id.desc()).limit(limit).all())
    return {"ok": True, "data": {
        "number": _serialize(
            n, sms_send_used=_outbound_count(db, n.account_id)
            if (n.provider or "kitesim") == "dial" else None),
        "items": [{"id": s.id, "sender": s.sender, "receiver": s.receiver,
                   "direction": s.direction or "inbound",
                   "content": s.content, "code": s.code, "send_time": s.send_time,
                   "fetched_at": s.fetched_at.isoformat() if s.fetched_at else None}
                  for s in rows],
        "fetched_at": account_ops.utcnow().isoformat()}}


@router.post("/numbers/{number_id}/sms/poll")
def poll_sms(number_id: int, request: Request, db: Session = Depends(get_db),
             admin: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    if n.effective_status(shanghai_now()) != NumberStatus.active.value:
        fail(409, "CONFLICT", "只有生效中的号码可以立即查询")
    result = sms_service.request_refresh(db, n)
    if not result["refreshed"] and result["reason"] == "cooldown":
        fail(429, "UPSTREAM_BUSY", "上游限流冷却中，请稍后重试",
             headers={"Retry-After": str(max(1, result["retry_after"]))})
    audit(db, actor=f"admin:{admin.username}", action="sms_poll",
          target_type="number", target_id=number_id,
          payload={"refreshed": result["refreshed"], "added": result["added"]},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"added": result["added"], "queued": result["refreshed"],
                                 "reason": result["reason"]}}


@router.post("/numbers/{number_id}/sms/send")
def send_sms(number_id: int, body: SmsSendIn, request: Request,
             db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    """管理员经上游号码发送短信（任意生效号码）。

    配额每上游账号 50 条、所有发送者合并计数，失败不占配额；
    权限矩阵与配额口径见 services/sms_send.py。
    """
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    result = sms_send.send(db, n, body.to, body.content, sender_user_id=None)
    audit(db, actor=f"admin:{admin.username}", action="sms_send",
          target_type="number", target_id=number_id,
          payload={"to": result["to"],
                   "quota_remaining": result["sms_send_quota"]["remaining"]},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": result}


@router.get("/sms/outbox")
def admin_outbox(page: int = Query(1, ge=1, le=1_000_000),
                 size: int = Query(20, ge=1, le=100),
                 number_id: int | None = None,
                 db: Session = Depends(get_db),
                 _: Admin = Depends(current_admin)):
    """管理员发信箱：全部 outbound 记录分页（可按号码过滤）。"""
    query = db.query(Sms).filter(Sms.direction == "outbound")
    if number_id is not None:
        query = query.filter(Sms.number_id == number_id)
    total = query.count()
    rows = (query.order_by(Sms.id.desc())
            .offset((page - 1) * size).limit(size).all())
    numbers = {n.id: n for n in db.query(Number).filter(
        Number.id.in_({r.number_id for r in rows})).all()} if rows else {}
    senders = {}
    sender_ids = {r.owner_user_id for r in rows if r.owner_user_id is not None}
    if sender_ids:
        senders = {uid: name for uid, name in db.query(User.id, User.username)
                   .filter(User.id.in_(sender_ids)).all()}
    return {"ok": True, "data": {
        "items": [sms_send.serialize_outbox(
            r, numbers.get(r.number_id),
            sender_username=senders.get(r.owner_user_id)
            if r.owner_user_id is not None else "管理员") for r in rows],
        "total": total, "page": page, "size": size}}


@router.get("/numbers/{number_id}/renew-options")
def renew_options(number_id: int, db: Session = Depends(get_db),
                  _: Admin = Depends(current_admin)):
    """续费套餐（上游对同一国家的套餐是通用的）。"""
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    account = db.get(Account, n.account_id) if n.account_id else None
    if not account:
        fail(404, "NOT_FOUND", "号码所属账号不存在")

    try:
        plugin = account_ops.provider_for(account)
        kite = account_ops.get_client(account)
        packs = plugin.packages(kite, n.country_code, n.phone_number)
    except ApiError as exc:
        status = {"UNKNOWN_PROVIDER": 422, "PROVIDER_UNSUPPORTED": 422}.get(
            str(exc.code), 502)
        fail(status, str(exc.code) if status != 502 else "UPSTREAM_ERROR",
             f"获取续费套餐失败：{exc.message}")

    kinds = {1: "月", 2: "季", 3: "半年"}
    prices = [float(p.get("buy_price") or 0) for p in packs]
    cheapest = min(prices) if prices else None
    items = []
    for p in packs:
        price = float(p.get("buy_price") or 0)
        items.append({
            "id": str(p.get("id")),
            "buy_price": price,
            "duration_type": p.get("duration_type"),
            "duration_value": p.get("duration_value"),
            "label": p.get("label") or
                     f"{kinds.get(p.get('duration_type'), '?')}×{p.get('duration_value')}",
            "recommended": cheapest is not None and price == cheapest,
        })
    return {"ok": True, "data": {"provider": n.provider or "kitesim",
                                 "phone_number": n.phone_number,
                                 "country_code": n.country_code,
                                 "packages": items}}


@router.post("/numbers/{number_id}/renew")
def renew(number_id: int, body: RenewIn, request: Request,
          db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    try:
        result = order_service.create_renewal(db, n, body.package_id, body.pay_method_id)
    except order_service.OrderError as exc:
        status = {"PROVIDER_DISABLED": 409, "UNKNOWN_PROVIDER": 422,
                  "VALIDATION": 422, "NO_PACKAGE": 409}.get(
            exc.code, 400 if exc.code in ("9105", "9108", "9116") else 502)
        fail(status, exc.code, exc.message)
    audit(db, actor=f"admin:{admin.username}", action="number_renew",
          target_type="number", target_id=number_id,
          payload={"order_no": result["order_no"], "package": body.package_id},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": result}


@router.get("/numbers/{number_id}/stats")
def number_stats(number_id: int, db: Session = Depends(get_db),
                 _: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    return {"ok": True, "data": {"sms_count": n.sms_count,
                                 "last_sms_at": n.last_sms_at.isoformat()
                                 if n.last_sms_at else None}}


@router.post("/numbers/{number_id}/entitlement")
def adjust_entitlement(number_id: int, body: EntitlementIn, request: Request,
                       db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    """管理员调整站点用户使用期（正数延长，负数缩短，最多缩到当前时间）。"""
    db.rollback()
    begin_serial_write(db)
    n = db.query(Number).filter(Number.id == number_id).with_for_update().first()
    if n is None:
        fail(404, "NOT_FOUND", "号码不存在")
    if n.owner_user_id is None:
        fail(409, "CONFLICT", "该号码尚未分配给站点用户")
    now = shanghai_now()
    if body.days > 0:
        entitlements.extend(n, body.days, now)
    else:
        current = n.user_expire_at
        if current is None:
            fail(409, "CONFLICT", "该号码没有设置站点使用期")
        target = as_shanghai(current) + timedelta(days=body.days)
        floor = as_shanghai(now)
        n.user_expire_at = storage_time(max(target, floor))
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="number_entitlement",
          target_type="number", target_id=number_id, payload={"days": body.days},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _serialize(n)}


@router.post("/numbers/{number_id}/release")
def release_from_user(number_id: int, request: Request, db: Session = Depends(get_db),
                      admin: Admin = Depends(current_admin)):
    """管理员收回号码：清除站点归属与使用期，号码仍保留在上游账号下。"""
    db.rollback()
    begin_serial_write(db)
    n = db.query(Number).filter(Number.id == number_id).with_for_update().first()
    if n is None:
        fail(404, "NOT_FOUND", "号码不存在")
    if n.owner_user_id is None:
        fail(409, "CONFLICT", "该号码当前没有站点归属")
    previous = n.owner_user_id
    n.owner_user_id = None
    n.user_expire_at = None
    n.is_public = False
    db.commit()
    public_feed.invalidate(number_id)
    sms_service.forget_schedule(number_id)
    audit(db, actor=f"admin:{admin.username}", action="number_release_user",
          target_type="number", target_id=number_id, payload={"previous_user_id": previous},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"released": number_id, "previous_user_id": previous}}
