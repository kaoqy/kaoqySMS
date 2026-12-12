"""短信抓取与入库（幂等）。"""
from __future__ import annotations

import logging
import time
from collections import OrderedDict
from datetime import timedelta
from threading import Lock

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..expiry import is_expired, service_expiry, shanghai_now, storage_time
from ..models import Account, Number, NumberStatus, Sms
from . import account_ops, notify
from .kitesim import ApiError

log = logging.getLogger("kaoqysms.sms")

_HOT_TTL = 900.0
_hot: OrderedDict[int, float] = OrderedDict()  # number_id -> last access monotonic
_hot_lock = Lock()
_poll_lock = Lock()
_polling: set[int] = set()


def _prune_hot(now: float) -> None:
    while _hot and now - next(iter(_hot.values())) >= _HOT_TTL:
        _hot.popitem(last=False)


def mark_access(number_id: int) -> None:
    with _hot_lock:
        now = time.monotonic()
        _prune_hot(now)
        _hot[number_id] = now
        _hot.move_to_end(number_id)


def is_hot(number_id: int) -> bool:
    with _hot_lock:
        _prune_hot(time.monotonic())
        return number_id in _hot


def fetch_and_store(db: Session, number: Number, kite=None, notify_new: bool = True) -> int:
    """拉一次短信并入库，返回新增条数；同号已有抓取时由该请求写入。"""
    number_id = number.id
    with _poll_lock:
        if number_id in _polling:
            return 0
        _polling.add(number_id)
    try:
        return _fetch_and_store(db, number, kite, notify_new)
    finally:
        with _poll_lock:
            _polling.remove(number_id)


def _fetch_and_store(db: Session, number: Number, kite, notify_new: bool) -> int:
    if (number.status != NumberStatus.active.value
            or is_expired(number.expire_at, shanghai_now()) or not number.order_id):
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

    order_info = (data or {}).get("orderInfo")
    if (isinstance(order_info, dict) and str(order_info.get("orderStatus")) == "2"
            and str(order_info.get("id")) == str(number.order_id)):
        expire = service_expiry(order_info)
        if expire is not None:
            # 读上游期间其他事务可能已续期；在数据库里只接受更晚的同单有效期。
            (db.query(Number)
             .filter(Number.id == number.id, Number.order_id == number.order_id,
                     Number.status == NumberStatus.active.value,
                     or_(Number.expire_at.is_(None), Number.expire_at < expire))
             .update({Number.expire_at: expire}, synchronize_session=False))
            db.expire(number, ["expire_at"])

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
    service_now = shanghai_now()
    for number in numbers:
        if is_expired(number.expire_at, service_now):
            continue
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
    changed = (db.query(Number)
               .filter(Number.status == NumberStatus.active.value,
                       Number.expire_at <= storage_time(shanghai_now()))
               .update({Number.status: NumberStatus.expired.value}, synchronize_session=False))
    if changed:
        db.commit()
    return changed
