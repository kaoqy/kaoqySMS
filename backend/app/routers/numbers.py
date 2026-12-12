"""我的号码 / 短信。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_admin
from ..errors import fail
from ..models import Account, Admin, Number, NumberStatus, Order, Sms
from ..schemas import NumberPatch, RenewIn
from ..services import account_ops
from ..services import order as order_service
from ..services import sms as sms_service
from ..services.kitesim import ApiError

router = APIRouter()


def _days_left(n: Number) -> int | None:
    """剩余天数：>=0 表示还没过期，<0 表示已过期多少天。"""
    if not n.expire_at:
        return None
    seconds = (n.expire_at - account_ops.local_naive()).total_seconds()
    return int(seconds // 86400)


def _serialize(n: Number) -> dict:
    days_left = _days_left(n)
    return {
        "id": n.id, "account_id": n.account_id, "country_code": n.country_code,
        "phone_number": n.phone_number, "phone_display": n.phone_display,
        "label": n.label, "status": n.status, "is_public": n.is_public,
        "public_slug": n.public_slug, "order_no": n.order_no, "order_id": n.order_id,
        "sms_count": n.sms_count,
        "expire_at": n.expire_at.isoformat() if n.expire_at else None,
        "last_sms_at": n.last_sms_at.isoformat() if n.last_sms_at else None,
        "last_polled_at": n.last_polled_at.isoformat() if n.last_polled_at else None,
        "last_error": n.last_error,
        "days_left": days_left,
        "renewable": n.status == NumberStatus.active.value and days_left is not None,
        "expiring_soon": days_left is not None and 0 <= days_left <= 7,
    }


@router.get("/numbers")
def list_numbers(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                 status: str | None = None, public: bool | None = None,
                 db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    query = db.query(Number)
    if status:
        query = query.filter(Number.status == status)
    if public is not None:
        query = query.filter(Number.is_public.is_(public))
    total = query.count()
    rows = query.order_by(Number.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [_serialize(n) for n in rows],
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
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    if body.is_public is not None:
        if body.is_public and n.status != NumberStatus.active.value:
            fail(409, "CONFLICT", "只有生效中的号码才能公开")
        n.is_public = body.is_public
    if body.label is not None:
        n.label = body.label
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="number_patch",
          target_type="number", target_id=number_id, payload=body.model_dump())
    return {"ok": True, "data": _serialize(n)}


@router.delete("/numbers/{number_id}")
def delete_number(number_id: int, db: Session = Depends(get_db),
                  admin: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    if n.status == NumberStatus.active.value:
        fail(409, "CONFLICT", "生效中的号码不能删除，请先等它过期")
    n.status = NumberStatus.released.value
    n.is_public = False
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="number_release",
          target_type="number", target_id=number_id)
    return {"ok": True, "data": {"released": number_id}}


@router.get("/numbers/{number_id}/sms")
def number_sms(number_id: int, live: int = 1, limit: int = Query(100, ge=1, le=300),
               db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    n = db.get(Number, number_id)
    if not n:
        fail(404, "NOT_FOUND", "号码不存在")
    sms_service.mark_access(n.id)
    if live:
        sms_service.fetch_and_store(db, n, notify_new=True)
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
    added = sms_service.fetch_and_store(db, n, notify_new=True)
    audit(db, actor=f"admin:{admin.username}", action="sms_poll",
          target_type="number", target_id=number_id, payload={"added": added},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"added": added}}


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
