"""短信抓取与入库（幂等）。"""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from sqlalchemy.orm import Session

from ..models import Account, Number, NumberStatus, Sms
from . import account_ops, notify
from .kitesim import ApiError

log = logging.getLogger("kaoqysms.sms")

_hot: dict[int, float] = {}          # number_id -> last access monotonic


def mark_access(number_id: int) -> None:
    _hot[number_id] = time.monotonic()


def is_hot(number_id: int, ttl: float = 900.0) -> bool:
    ts = _hot.get(number_id)
    return bool(ts and time.monotonic() - ts < ttl)


def fetch_and_store(db: Session, number: Number, kite=None, notify_new: bool = True) -> int:
    """拉一次短信并入库，返回新增条数。"""
    if not number.order_id:
        return 0
    account = db.get(Account, number.account_id)
    if not account:
        return 0
    try:
        kite = kite or account_ops.get_client(account)
        data = kite.sms(number.order_id, number.phone_number)
    except ApiError as exc:
        number.last_error = str(exc)
        db.commit()
        log.warning("短信抓取失败 number=%s: %s", number.id, exc)
        return 0

    added = 0
    notes = (data or {}).get("noteList") or []
    for note in notes:
        remote_id = str(note.get("id"))
        exists = (db.query(Sms)
                  .filter(Sms.number_id == number.id, Sms.remote_id == remote_id)
                  .first())
        if exists:
            continue
        content = note.get("content") or ""
        row = Sms(number_id=number.id, remote_id=remote_id,
                  sender=note.get("caller"), receiver=note.get("callee"),
                  content=content, code=account_ops.extract_code(content),
                  send_time=note.get("sendTime") or note.get("createTime"))
        db.add(row)
        db.flush()
        added += 1
        if notify_new:
            notify.push_sms(db, number, row)

    number.last_polled_at = account_ops.utcnow()
    number.last_error = None
    if added:
        number.sms_count = (number.sms_count or 0) + added
        number.last_sms_at = account_ops.utcnow()
    db.commit()
    return added


def poll_hot(db: Session) -> int:
    """热号高频、其余低频（PROMPT.md §11.2）。"""
    total = 0
    numbers = (db.query(Number)
               .filter(Number.status == NumberStatus.active.value)
               .all())
    now = account_ops.utcnow()
    for number in numbers:
        try:
            if is_hot(number.id):
                total += fetch_and_store(db, number)
            elif number.last_polled_at is None or \
                    now - number.last_polled_at > timedelta(seconds=60):
                total += fetch_and_store(db, number)
        except Exception as exc:
            log.warning("轮询异常 number=%s: %s", number.id, exc)
    return total


def expire_stale(db: Session) -> int:
    """把过了服务期的号码标记为 expired。"""
    now = account_ops.local_naive()
    changed = 0
    for number in db.query(Number).filter(Number.status == NumberStatus.active.value).all():
        if number.expire_at and number.expire_at < now:
            number.status = NumberStatus.expired.value
            changed += 1
    if changed:
        db.commit()
    return changed
