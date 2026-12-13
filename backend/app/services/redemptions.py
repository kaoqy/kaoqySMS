"""兑换的是运营者已支付的号码：只改本地归属，不请求上游或付款。"""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..db import begin_serial_write
from ..deps import NO_STORE
from ..errors import fail
from ..expiry import expiry_iso, shanghai_now, storage_time
from ..models import AuditLog, Number, NumberStatus, RedeemCode, Sms, UserRedemption, utcnow
from ..security import mask_phone


def new_code() -> str:
    return base64.b32encode(secrets.token_bytes(12)).decode("ascii").rstrip("=")


def code_digest(value: str) -> str | None:
    value = value.strip().upper().replace("-", "")
    if re.fullmatch(r"[A-Z2-7]{20}", value):
        return hashlib.sha256(value.encode("ascii")).hexdigest()
    return None


def pool_filter(now: datetime, min_days: int = 0) -> tuple:
    filters = (Number.owner_user_id.is_(None), Number.is_public.is_(False),
               Number.status == NumberStatus.active.value)
    if min_days > 0:
        return filters + (Number.expire_at.is_not(None),
                          Number.expire_at > storage_time(now + timedelta(days=min_days)))
    return filters + (or_(Number.expire_at.is_(None), Number.expire_at > storage_time(now)),)


def utc_iso(value: datetime | None) -> str | None:
    return (value.replace(tzinfo=timezone.utc) if value.utcoffset() is None else value).isoformat() \
        if value is not None else None


def sms_counts(db: Session, user_id: int):
    return (db.query(Sms.number_id.label("number_id"), func.count(Sms.id).label("total"))
            .filter(Sms.owner_user_id == user_id).group_by(Sms.number_id).subquery())


def mine(number: Number, count: int, now: datetime) -> dict:
    return {"id": number.id, "phone_number": number.phone_number,
            "phone_display": number.phone_display or number.phone_number,
            "country_code": number.country_code, "label": number.label,
            "status": number.effective_status(now), "sms_count": count,
            **number.validity(now)}


def record(row: UserRedemption, code: RedeemCode, number: Number | None) -> dict:
    return {"id": row.id, "order_no": row.order_no, "number_id": row.number_id,
            "code_masked": code.code_masked, "phone_masked": mask_phone(number.phone_number) if number else None,
            "created_at": utc_iso(row.created_at), "expire_at": expiry_iso(number.expire_at) if number else None}


def _result(db: Session, user_id: int, number: Number, receipt: UserRedemption,
            *, replay: bool) -> dict:
    count = db.query(Sms).filter(Sms.number_id == number.id, Sms.owner_user_id == user_id).count()
    return {"number_id": number.id, "order_no": receipt.order_no,
            "phone_display": number.phone_display or number.phone_number,
            "expire_at": expiry_iso(number.expire_at), "sms_count": count, "already_redeemed": replay}


def redeem(db: Session, *, user_id: int, username: str, code: str, number_id: str | int) -> dict:
    digest = code_digest(code)
    if not digest:
        fail(404, "INVALID_CODE", "兑换码不正确", headers=NO_STORE)
    if isinstance(number_id, str) and (not number_id.isascii() or not number_id.isalnum() or len(number_id) > 24):
        fail(422, "VALIDATION", "号码编号不正确", headers=NO_STORE)
    if isinstance(number_id, int) and not 0 < number_id < 2**63:
        fail(422, "VALIDATION", "号码编号不正确", headers=NO_STORE)

    db.rollback()  # 鉴权已读库；释放快照，再在 SQLite 写锁中重新核验。
    try:
        begin_serial_write(db)
        voucher = db.query(RedeemCode).filter(RedeemCode.code == digest).with_for_update().first()
        if voucher is None:
            fail(404, "INVALID_CODE", "兑换码不正确", headers=NO_STORE)
        by_id = Number.id == number_id if isinstance(number_id, int) else Number.public_slug == number_id
        number = db.query(Number).filter(by_id).with_for_update().first()
        if number is None:
            fail(404, "NOT_FOUND", "号码已不在可兑换清单", headers=NO_STORE)
        if number.owner_user_id == user_id:
            receipt = (db.query(UserRedemption).filter_by(user_id=user_id, number_id=number.id,
                                                         code_id=voucher.id).first())
            if receipt is not None:
                output = _result(db, user_id, number, receipt, replay=True)
                db.commit()
                return output

        now = shanghai_now()
        local = storage_time(now)
        if (voucher.disabled or voucher.used_count >= voucher.max_uses or
                (voucher.expires_at is not None and voucher.expires_at <= local)):
            fail(409, "CODE_UNAVAILABLE", "兑换码已禁用、过期或用完", headers=NO_STORE)
        if voucher.package_id and voucher.package_id != number.package_id:
            fail(409, "PACKAGE_MISMATCH", "兑换码不适用于这个号码的套餐", headers=NO_STORE)
        if db.query(Number).filter(Number.id == number.id, *pool_filter(now, 30)).update(
                {Number.owner_user_id: user_id, Number.is_public: False}, synchronize_session=False) != 1:
            fail(409, "NUMBER_UNAVAILABLE", "号码已不在可兑换清单，请重新选择", headers=NO_STORE)
        used_at = utcnow()
        if db.query(RedeemCode).filter(RedeemCode.id == voucher.id, RedeemCode.disabled.is_(False),
                                      RedeemCode.used_count < RedeemCode.max_uses).update(
                {RedeemCode.used_count: RedeemCode.used_count + 1, RedeemCode.used_at: used_at},
                synchronize_session=False) != 1:
            fail(409, "CODE_UNAVAILABLE", "兑换码已用完", headers=NO_STORE)
        receipt = UserRedemption(user_id=user_id, code_id=voucher.id, number_id=number.id, created_at=used_at)
        db.add(receipt)
        db.flush()
        db.add(AuditLog(actor=f"user:{user_id}", action="redeem", target_type="site_order",
                        target_id=receipt.order_no, payload={"number_id": number.id, "code_id": voucher.id, "username": username}))
        output = _result(db, user_id, number, receipt, replay=False)
        db.commit()
        return output
    except BaseException:
        db.rollback()
        raise
