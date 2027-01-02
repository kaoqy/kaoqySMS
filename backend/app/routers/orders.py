"""下单 / 支付 / 查询。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_admin
from ..errors import fail
from ..expiry import expiry_iso, shanghai_now
from ..models import Account, Admin, Number, Order
from ..providers import ApiError, get_provider
from ..schemas import OrderIn
from ..services import order as order_service

router = APIRouter()


def _serialize(o: Order) -> dict:
    return {
        "id": o.id, "provider": o.provider or "kitesim",
        "order_no": o.order_no, "order_id": o.order_id,
        "account_id": o.account_id, "number_id": o.number_id,
        "phone_number": o.phone_number, "package_id": o.package_id,
        "amount": o.amount, "currency": o.currency,
        "channel_amount": o.channel_amount, "channel_currency": o.channel_currency,
        "pay_method_id": o.pay_method_id, "pay_url": o.pay_url,
        "out_trans_no": o.out_trans_no, "out_trade_no": o.out_trade_no,
        "status": o.status, "upstream_result_code": o.upstream_result_code,
        "error_msg": o.error_msg,
        "expire_at": expiry_iso(o.expire_at),
        "paid_at": o.paid_at.isoformat() if o.paid_at else None,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


@router.post("/orders")
def create_order(body: OrderIn, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    account = db.get(Account, body.account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    try:
        result = order_service.create_order(db, account, body.phone_number, body.country,
                                            body.package_id, body.pay_method_id)
    except order_service.OrderError as exc:
        # VALIDATION：选号国（CA 等）空号码；NO_PACKAGE：无可买套餐
        # （含随机国空号查不到套餐）。其余沿用旧映射（业务冲突 400、
        # 上游失败 502）。
        status = {"VALIDATION": 422, "NO_PACKAGE": 409,
                  "PROVIDER_DISABLED": 409, "UNKNOWN_PROVIDER": 422,
                  "402": 402, "403": 403, "409": 409, "429": 429}.get(
            exc.code, 400 if exc.code in ("9105", "9108", "9116") else 502)
        fail(status, exc.code, exc.message)
    audit(db, actor=f"admin:{admin.username}", action="order_create",
          target_type="order", target_id=result["order_no"],
          payload={"phone": result.get("phone_number"),
                   "country": result.get("country_code") or body.country,
                   "assignment": result.get("assignment"),
                   "package": body.package_id},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": result}


@router.get("/orders")
def list_orders(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                status: str | None = None, provider: str | None = None,
                db: Session = Depends(get_db),
                _: Admin = Depends(current_admin)):
    query = db.query(Order)
    if provider:
        try:
            get_provider(provider)
        except ApiError as exc:
            fail(422, exc.code, exc.message)
        query = query.filter(Order.provider == provider)
    if status:
        query = query.filter(Order.status == status)
    total = query.count()
    rows = query.order_by(Order.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [_serialize(o) for o in rows],
                                 "total": total, "page": page, "size": size}}


@router.get("/orders/{order_no}")
def get_order(order_no: str, db: Session = Depends(get_db),
              _: Admin = Depends(current_admin)):
    order = db.query(Order).filter(Order.order_no == order_no).first()
    if not order:
        fail(404, "NOT_FOUND", "订单不存在")
    data = _serialize(order)
    number = db.get(Number, order.number_id) if order.number_id else None
    now = shanghai_now()
    data["number"] = {"id": number.id,
                      "provider": number.provider or "kitesim",
                      "phone_display": number.phone_display,
                      "status": number.effective_status(now), "is_public": number.is_public,
                      "public_slug": number.public_slug, **number.validity(now)} if number else None
    return {"ok": True, "data": data}


@router.post("/orders/{order_no}/check")
def check_order(order_no: str, request: Request, db: Session = Depends(get_db),
                admin: Admin = Depends(current_admin)):
    try:
        result = order_service.check_paid(db, order_no)
    except order_service.OrderError as exc:
        fail(404 if exc.code == "NOT_FOUND" else 400, exc.code, exc.message)
    if result.get("status") == "paid":
        audit(db, actor=f"admin:{admin.username}", action="order_paid",
              target_type="order", target_id=order_no,
              ip=request.client.host if request.client else None)
    return {"ok": True, "data": result}


@router.post("/orders/{order_no}/cancel")
def cancel_order(order_no: str, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    try:
        result = order_service.cancel_order(db, order_no)
    except order_service.OrderError as exc:
        fail(409 if exc.code == "CONFLICT" else 404, exc.code, exc.message)
    audit(db, actor=f"admin:{admin.username}", action="order_cancel",
          target_type="order", target_id=order_no)
    return {"ok": True, "data": result}


@router.get("/orders/{order_no}/pay-url")
def pay_url(order_no: str, db: Session = Depends(get_db),
            _: Admin = Depends(current_admin)):
    try:
        return {"ok": True, "data": order_service.regenerate_pay_url(db, order_no)}
    except order_service.OrderError as exc:
        fail(409 if exc.code == "CONFLICT" else 400, exc.code, exc.message)
