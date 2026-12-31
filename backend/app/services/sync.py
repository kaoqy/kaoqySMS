"""把上游已存在的号码订单同步进本地库（手动添加/重登后自动跑，也可手动触发）。

上游 `getOrderPage` 的 status 参数是**必填**的（不传会 500），且过滤不严格，
所以按 0..6 全拉一遍再按 orderNo 去重（与前端一致）。
"""
from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from ..expiry import is_expired, parse_upstream_time, service_expiry, shanghai_now, storage_time
from ..models import Account, Number, NumberStatus, nanoid
from . import account_ops
from .kitesim import ApiError
from .phone import format_phone_display

log = logging.getLogger("kaoqysms.sync")

STATUS_FILTERS = range(0, 7)


def _order_status(record: dict) -> int:
    try:
        return int(record.get("orderStatus") or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def _rank(record: dict) -> tuple:
    paid = _order_status(record) == 2
    expire = service_expiry(record) if paid else None
    created = parse_upstream_time(record.get("createTime"))
    return (paid, expire or datetime.min, created or datetime.min,
            str(record.get("orderNo") or ""))


def _paid_status(expire: datetime | None, now: datetime) -> str:
    return NumberStatus.expired.value if is_expired(expire, now) else NumberStatus.active.value


def sync_account_numbers(db: Session, account: Account, service=None) -> dict:
    """拉上游订单 → upsert numbers。返回 {imported, updated, total}。"""
    kite = service or account_ops.get_client(account)

    records: dict[str, dict] = {}
    seen_orders: set[str] = set()
    for st in STATUS_FILTERS:
        try:
            page = kite.order_page(page=1, size=50, status=st) or {}
        except ApiError as exc:
            if str(exc.code) == "429":
                raise  # 上游限流时不将不完整的分页当成完整同步。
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
                seen_orders.add(order_no)
            if (order_no and str(rec.get("phoneNumber") or "").strip()
                    and _order_status(rec) in (1, 2)
                    and (order_no not in records or _rank(rec) > _rank(records[order_no]))):
                records[order_no] = rec

    # 同一号码选一个候选：支付成功优先；历史/待支付订单不能按遍历顺序覆盖它。
    by_phone: dict[str, dict] = {}
    for rec in records.values():
        phone = str(rec["phoneNumber"]).strip()
        if phone not in by_phone or _rank(rec) > _rank(by_phone[phone]):
            by_phone[phone] = rec

    now = shanghai_now()
    imported = updated = 0
    for phone, rec in by_phone.items():
        paid = _order_status(rec) == 2
        expire = service_expiry(rec) if paid else None
        status = _paid_status(expire, now) if paid else NumberStatus.unpaid.value
        order_id = rec.get("id")
        order_no = rec["orderNo"]
        number = (db.query(Number).populate_existing()
                  .filter(Number.account_id == account.id, Number.phone_number == phone)
                  .order_by((Number.order_no == order_no).desc().nullslast(), Number.id.desc())
                  .first())

        if number is None:
            country_code = str(rec.get("countryCode") or "CA").strip().upper()
            number = Number(
                account_id=account.id,
                country_code=country_code,
                phone_number=phone,
                phone_display=format_phone_display(phone, country_code),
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

        if number.status in (NumberStatus.released.value, NumberStatus.refunded.value):
            continue
        initial = number.status in (NumberStatus.selected.value, NumberStatus.unpaid.value)
        if not paid and not initial:
            continue

        current = storage_time(number.expire_at) if number.expire_at is not None else None
        extends = expire is not None and (current is None or expire > current)
        same_order = number.order_no in (None, order_no)
        # 只有已付且确实延长服务期的不同订单能替换号码上的有效期；
        # 保留已知可用的原购买订单主键（续费订单的 id 不一定能读短信）。
        if initial or same_order or extends:
            changes = {"expire_at": expire if initial or extends else current}
            changes["status"] = (_paid_status(changes["expire_at"], now)
                                 if paid else NumberStatus.unpaid.value)
            if initial or same_order or number.order_id is None:
                changes["order_no"] = order_no
                changes["order_id"] = order_id if order_id is not None or not same_order \
                    else number.order_id
                if rec.get("packageId"):
                    changes["package_id"] = str(rec["packageId"])
            changed = False
            for field, value in changes.items():
                if getattr(number, field) != value:
                    setattr(number, field, value)
                    changed = True
            if changed:
                updated += 1

    db.commit()
    log.info("同步完成 account=%s imported=%s updated=%s total=%s",
             account.id, imported, updated, len(seen_orders))
    return {"imported": imported, "updated": updated, "total": len(seen_orders)}
