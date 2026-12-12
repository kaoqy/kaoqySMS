"""把上游已存在的号码订单同步进本地库（手动添加/重登后自动跑，也可手动触发）。

上游 `getOrderPage` 的 status 参数是**必填**的（不传会 500），且过滤不严格，
所以按 0..6 全拉一遍再按 orderNo 去重（与前端一致）。
"""
from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from ..models import Account, Number, NumberStatus, nanoid
from . import account_ops
from .kitesim import ApiError

log = logging.getLogger("kaoqysms.sync")

STATUS_FILTERS = range(0, 7)


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", ""))
    except Exception:
        return None


def _map_status(record: dict, expire: datetime | None) -> str | None:
    try:
        raw = int(record.get("orderStatus") or 0)
    except (TypeError, ValueError):
        raw = 0
    if raw == 2:                                  # 已支付
        if expire and expire < account_ops.utcnow():
            return NumberStatus.expired.value
        return NumberStatus.active.value
    if raw == 1:                                  # 待支付
        return NumberStatus.unpaid.value
    return None                                   # 已取消/退款等，忽略


def sync_account_numbers(db: Session, account: Account, service=None) -> dict:
    """拉上游订单 → upsert numbers。返回 {imported, updated, total}。"""
    kite = service or account_ops.get_client(account)

    records: dict[str, dict] = {}
    for st in STATUS_FILTERS:
        try:
            page = kite.order_page(page=1, size=50, status=st) or {}
        except ApiError as exc:
            if str(exc.code) == "401":
                account_ops.login_account(db, account)
                kite = account_ops.get_client(account)
                page = kite.order_page(page=1, size=50, status=st) or {}
            else:
                log.info("同步跳过 status=%s: %s", st, exc)
                continue
        for rec in page.get("records") or []:
            order_no = rec.get("orderNo")
            if order_no:
                records[order_no] = rec

    imported = updated = 0
    for rec in records.values():
        phone = str(rec.get("phoneNumber") or "").strip()
        if not phone:
            continue
        expire = _parse_dt(rec.get("expireTime") or rec.get("serviceExpireTime"))
        status = _map_status(rec, expire)
        if status is None:
            continue

        order_id = rec.get("id")
        order_no = rec.get("orderNo")

        number = None
        if order_id is not None:
            number = (db.query(Number)
                      .filter(Number.account_id == account.id, Number.order_id == order_id)
                      .first())
        if number is None:
            number = (db.query(Number)
                      .filter(Number.account_id == account.id, Number.phone_number == phone)
                      .first())

        if number is None:
            number = Number(
                account_id=account.id,
                country_code=str(rec.get("countryCode") or "CA"),
                phone_number=phone,
                phone_display=f"+{phone[0]} {phone[1:]}" if phone else phone,
                order_no=order_no,
                order_id=order_id,
                package_id=str(rec.get("packageId")) if rec.get("packageId") else None,
                status=status,
                expire_at=expire,
                public_slug=nanoid(12),
            )
            db.add(number)
            imported += 1
            continue

        changed = False
        if order_id is not None and number.order_id != order_id:
            number.order_id = order_id
            changed = True
        if order_no and number.order_no != order_no:
            number.order_no = order_no
            changed = True
        if expire and number.expire_at != expire:
            number.expire_at = expire
            changed = True
        if rec.get("packageId") and number.package_id != str(rec.get("packageId")):
            number.package_id = str(rec.get("packageId"))
            changed = True
        if number.status != status and number.status != NumberStatus.released.value:
            number.status = status
            changed = True
        if changed:
            updated += 1

    db.commit()
    log.info("同步完成 account=%s imported=%s updated=%s total=%s",
             account.id, imported, updated, len(records))
    return {"imported": imported, "updated": updated, "total": len(records)}
