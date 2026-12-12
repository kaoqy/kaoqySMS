"""管理端兑换码与站点兑换流水（与上游支付订单隔离）。"""
from __future__ import annotations

from typing import Literal, NoReturn

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import begin_serial_write, get_db
from ..deps import NO_STORE, audit, current_admin, no_store, site_write_guard
from ..errors import fail
from ..expiry import expiry_iso, parse_upstream_time, shanghai_now, storage_time
from ..models import Admin, Number, RedeemCode, User, UserRedemption
from ..schemas import RedeemCreateIn, RedeemPatchIn
from ..security import mask_secret
from ..services import redemptions

router = APIRouter(dependencies=[Depends(no_store), Depends(site_write_guard)])
CodeStatus = Literal["active", "disabled", "expired", "exhausted"]


def _error(status: int, code: str, message: str) -> NoReturn:
    fail(status, code, message, headers=NO_STORE)


def _expiration(value: str | None):
    if not value or not value.strip():
        return None
    expires = parse_upstream_time(value)
    if expires is None or expires <= storage_time(shanghai_now()):
        _error(422, "VALIDATION", "到期时间必须是将来的有效日期（无偏移时按上海时间）")
    return expires


def _data(row: RedeemCode, creator: str | None, now) -> dict:
    status: CodeStatus = "active"
    if row.disabled:
        status = "disabled"
    elif row.expires_at is not None and row.expires_at <= now:
        status = "expired"
    elif row.used_count >= row.max_uses:
        status = "exhausted"
    return {"id": row.id, "code_masked": row.code_masked, "package_id": row.package_id,
            "duration_days": row.duration_days, "max_uses": row.max_uses, "used_count": row.used_count,
            "disabled": row.disabled, "status": status, "expires_at": expiry_iso(row.expires_at),
            "note": row.note, "created_by": creator, "created_at": redemptions.utc_iso(row.created_at),
            "used_at": redemptions.utc_iso(row.used_at)}


@router.post("/redeem/redeem-codes", status_code=201)
def generate(body: RedeemCreateIn, db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    expires = _expiration(body.expires_at)
    codes = [redemptions.new_code() for _ in range(body.count)]
    db.add_all([RedeemCode(code=redemptions.code_digest(code), code_masked=mask_secret(code),
                           package_id=(body.package_id or "").strip() or None,
                           duration_days=body.duration_days, max_uses=body.max_uses, expires_at=expires,
                           note=(body.note or "").strip() or None, created_by_admin_id=admin.id) for code in codes])
    audit(db, actor=f"admin:{admin.username}", action="redeem_create", target_type="redeem_code",
          payload={"count": body.count, "max_uses": body.max_uses})
    return {"ok": True, "data": {"codes": codes}}


@router.get("/redeem/redeem-codes")
def list_codes(status: CodeStatus | None = None, page: int = Query(1, ge=1, le=1_000_000),
               size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db),
               _: Admin = Depends(current_admin)):
    now = storage_time(shanghai_now())
    query = (db.query(RedeemCode, Admin.username).outerjoin(Admin, Admin.id == RedeemCode.created_by_admin_id))
    if status == "disabled":
        query = query.filter(RedeemCode.disabled.is_(True))
    elif status:
        query = query.filter(RedeemCode.disabled.is_(False))
        if status == "expired":
            query = query.filter(RedeemCode.expires_at <= now)
        else:
            query = query.filter(or_(RedeemCode.expires_at.is_(None), RedeemCode.expires_at > now))
            query = query.filter(RedeemCode.used_count >= RedeemCode.max_uses if status == "exhausted"
                                 else RedeemCode.used_count < RedeemCode.max_uses)
    total = query.count()
    rows = query.order_by(RedeemCode.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [_data(row, creator, now) for row, creator in rows],
                                  "total": total, "page": page, "size": size}}


def _locked_code(db: Session, code_id: int) -> RedeemCode:
    if not 0 < code_id < 2**63:
        _error(404, "NOT_FOUND", "兑换码不存在")
    db.rollback()
    begin_serial_write(db)
    row = db.query(RedeemCode).filter_by(id=code_id).with_for_update().first()
    if row is None:
        _error(404, "NOT_FOUND", "兑换码不存在")
    return row


@router.patch("/redeem/redeem-codes/{code_id}")
def patch(code_id: int, body: RedeemPatchIn, db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    actor = f"admin:{admin.username}"
    row = _locked_code(db, code_id)
    if body.disabled is not None:
        row.disabled = body.disabled
    if body.max_uses is not None:
        if body.max_uses < row.used_count:
            _error(409, "CONFLICT", "可用次数上限不能低于已兑换次数")
        row.max_uses = body.max_uses
    if "expires_at" in body.model_fields_set:
        row.expires_at = _expiration(body.expires_at)
    creator = db.get(Admin, row.created_by_admin_id) if row.created_by_admin_id is not None else None
    audit(db, actor=actor, action="redeem_patch", target_type="redeem_code", target_id=code_id,
          payload={"keys": sorted(body.model_fields_set)})
    return {"ok": True, "data": _data(row, creator.username if creator else None, storage_time(shanghai_now()))}


@router.delete("/redeem/redeem-codes/{code_id}")
def disable(code_id: int, db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    actor = f"admin:{admin.username}"
    row = _locked_code(db, code_id)
    row.disabled = True
    audit(db, actor=actor, action="redeem_disable", target_type="redeem_code", target_id=code_id)
    return {"ok": True, "data": {"disabled": True}}


@router.get("/site-orders")
def site_orders(response: Response, q: str | None = Query(None, max_length=64),
                page: int = Query(1, ge=1, le=1_000_000), size: int = Query(20, ge=1, le=100),
                db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    # 查用户名或脱敏片段，不要求在 URL 中提交完整凭据。
    response.headers["Referrer-Policy"] = "no-referrer"
    query = (db.query(UserRedemption, RedeemCode, Number, User.username).select_from(UserRedemption)
             .join(User, User.id == UserRedemption.user_id)
             .join(RedeemCode, RedeemCode.id == UserRedemption.code_id)
             .outerjoin(Number, Number.id == UserRedemption.number_id))
    if q and (q := q.strip()):
        if redemptions.code_digest(q):
            q = mask_secret(q.upper().replace("-", ""))
        query = query.filter(or_(User.username.contains(q.lower(), autoescape=True),
                                 RedeemCode.code_masked.contains(q.upper(), autoescape=True)))
    total = query.count()
    rows = query.order_by(UserRedemption.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [{**redemptions.record(row, code, number), "username": username}
                                            for row, code, number, username in rows],
                                  "total": total, "page": page, "size": size}}
