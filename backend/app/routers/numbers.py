"""我的号码 / 短信。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from ..db import begin_serial_write, get_db
from ..deps import audit, current_admin
from ..errors import fail
from ..expiry import shanghai_now, storage_time
from ..models import Account, Admin, Number, NumberStatus, Order, Sms
from ..schemas import NumberPatch, RenewIn
from ..services import account_ops, notify
from ..services import order as order_service
from ..services import sms as sms_service
from ..services.kitesim import ApiError

router = APIRouter()


def _serialize(n: Number, now: datetime | None = None) -> dict:
    now = now if now is not None else shanghai_now()
    expiry = n.validity(now)
    status = n.effective_status(now)
    return {
        "id": n.id, "account_id": n.account_id, "country_code": n.country_code,
        "owner_user_id": n.owner_user_id,
        "phone_number": n.phone_number, "phone_display": n.phone_display,
        "label": n.label, "status": status, "is_public": n.is_public,
        "public_slug": n.public_slug, "order_no": n.order_no, "order_id": n.order_id,
        "sms_count": n.sms_count,
        **expiry,
        "last_sms_at": n.last_sms_at.isoformat() if n.last_sms_at else None,
        "last_polled_at": n.last_polled_at.isoformat() if n.last_polled_at else None,
        "last_error": n.last_error,
        "renewable": status == NumberStatus.active.value and expiry["expire_at"] is not None,
        "renewal_pending": (n.owner_user_id is not None and status == NumberStatus.active.value
                            and expiry["remaining_seconds"] is not None
                            and expiry["remaining_seconds"] <= 30 * 86400),
        "renewal_hint": ("该号码已分配给用户，剩余不足 30 天；用户可持有时间可能超过上游号码剩余时间，请尽快续费。"
                         if (n.owner_user_id is not None and status == NumberStatus.active.value
                             and expiry["remaining_seconds"] is not None
                             and expiry["remaining_seconds"] <= 30 * 86400) else None),
    }


@router.get("/numbers")
def list_numbers(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                 status: str | None = None, public: bool | None = None,
                 db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    now = shanghai_now()
    query = db.query(Number)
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
    total = query.count()
    rows = query.order_by(Number.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [_serialize(n, now) for n in rows],
                                 "total": total, "page": page, "size": size}}


@router.get("/numbers/{number_id}")
def get_number(number_id: int, db: Session = Depends(get_db),
               _: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    data = _serialize(n)
    order = db.query(Order).filter(Order.order_no == n.order_no).first() if n.order_no else None
    data["order"] = {"order_no": order.order_no, "status": order.status,
                     "channel_amount": order.channel_amount,
                     "channel_currency": order.channel_currency,
                     "paid_at": order.paid_at.isoformat() if order.paid_at else None} \
        if order else None
    rows = (db.query(Sms).filter(Sms.number_id == n.id)
            .order_by(Sms.id.desc()).limit(20).all())
    data["sms_preview"] = [{"id": s.id, "content": s.content, "code": s.code,
                            "sender": s.sender, "send_time": s.send_time} for s in rows]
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
            db.query(Sms).filter(Sms.number_id == n.id, Sms.was_public.is_(False)).update(
                {Sms.was_public: True}, synchronize_session=False)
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
    sms_service.mark_access(n.id)
    rows = (db.query(Sms).filter(Sms.number_id == n.id)
            .order_by(Sms.id.desc()).limit(limit).all())
    return {"ok": True, "data": {
        "number": _serialize(n),
        "items": [{"id": s.id, "sender": s.sender, "receiver": s.receiver,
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
        fail(409, "CONFLICT", "只有生效中的号码可加入后台轮询")
    sms_service.mark_access(n.id)
    audit(db, actor=f"admin:{admin.username}", action="sms_poll",
          target_type="number", target_id=number_id, payload={"queued": True},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"added": 0, "queued": True}}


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

    kite = account_ops.get_client(account)
    try:
        packs = kite.number_packages(n.country_code, n.phone_number)
    except ApiError as exc:
        fail(502, "UPSTREAM_ERROR", f"获取续费套餐失败：{exc.message}")

    kinds = {1: "月", 2: "季", 3: "半年"}
    prices = [float(p.get("buyPrice") or 0) for p in packs]
    cheapest = min(prices) if prices else None
    items = []
    for p in packs:
        price = float(p.get("buyPrice") or 0)
        items.append({
            "id": str(p.get("id")),
            "buy_price": price,
            "duration_type": p.get("durationType"),
            "duration_value": p.get("durationValue"),
            "label": f"{kinds.get(p.get('durationType'), '?')}×{p.get('durationValue')}",
            "recommended": cheapest is not None and price == cheapest,
        })
    return {"ok": True, "data": {"phone_number": n.phone_number,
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
        fail(400 if exc.code in ("9105", "9108", "9116") else 502, exc.code, exc.message)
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
