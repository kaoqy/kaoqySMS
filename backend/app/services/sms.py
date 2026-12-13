"""短信抓取与入库（幂等）。"""
from __future__ import annotations

import logging
import time
from datetime import timezone
from threading import Lock

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import begin_serial_write
from ..expiry import is_expired, parse_upstream_time, service_expiry, shanghai_now, storage_time
from ..models import Account, Number, NumberStatus, Sms, UserRedemption
from ..schedule import PollPlan, windows_from_settings
from . import account_ops, notify
from .kitesim import ApiError, upstream_cooldown_remaining

log = logging.getLogger("kaoqysms.sms")

_poll_lock = Lock()
_polling: set[int] = set()
_sweep_lock = Lock()
_plan = PollPlan()
_SWEEP_MIN_BUDGET = 4
_SWEEP_MAX_BUDGET = 32  # 单轮上限；仍被全局上游节流器封顶，避免冷却后全量扎堆。


def restart_schedule(number_id: int) -> None:
    """手动刷新后让该号码的后台轮询从当前时刻重新开始计算。"""
    _plan.restart(number_id, time.monotonic(), windows_from_settings())


def forget_schedule(number_id: int) -> None:
    """号码不再需要后台轮询（例如转为公开）时移除排期。"""
    _plan.drop(number_id)


def request_refresh(db: Session, number: Number) -> dict:
    """绕过后台轮询立即抓取一次；仍受上游节流，完成后重排该号码的后台计划。

    返回 ``reason`` 供调用方区分限流/上游冷却/号码失效，不抛出上游异常。
    """
    number_id = number.id
    if number.effective_status(shanghai_now()) != NumberStatus.active.value:
        restart_schedule(number_id)
        return {"refreshed": False, "added": 0, "reason": "inactive", "retry_after": 0}
    wait = upstream_cooldown_remaining()
    if wait:
        restart_schedule(number_id)
        return {"refreshed": False, "added": 0, "reason": "cooldown", "retry_after": wait}
    with _poll_lock:
        busy = number_id in _polling
    if busy:
        restart_schedule(number_id)
        return {"refreshed": False, "added": 0, "reason": "busy", "retry_after": 3}
    added = fetch_and_store(db, number)
    restart_schedule(number_id)
    return {"refreshed": True, "added": added, "reason": None, "retry_after": 0}


_public_guard = Lock()
_public_inflight: set[int] = set()
_public_last: dict[int, float] = {}


def public_refresh(db: Session, number: Number, interval: int) -> dict:
    """公开号码按需刷新：同一号码至少间隔 ``interval`` 秒才访问上游。

    返回 ``refreshed`` 表示本次是否真的查询了上游；查询进行中或未到间隔时
    调用方应直接返回已入库的缓存结果。
    """
    number_id = number.id
    interval = max(1, int(interval))
    now = time.monotonic()
    with _public_guard:
        if number_id in _public_inflight:
            return {"refreshed": False, "added": 0, "reason": "busy", "retry_after": interval}
        last = _public_last.get(number_id)
        if last is not None and now - last < interval:
            return {"refreshed": False, "added": 0, "reason": "cached",
                    "retry_after": max(1, int(interval - (now - last) + 0.999))}
        _public_inflight.add(number_id)
        # 先占位，失败也不会在同一窗口内反复打上游。
        _public_last[number_id] = now
    try:
        added = fetch_and_store(db, number, notify_new=False)
    finally:
        with _public_guard:
            _public_inflight.discard(number_id)
    return {"refreshed": True, "added": added, "reason": None, "retry_after": interval}


def reset_public_throttle() -> None:
    """测试/维护用：清空公开号码的刷新节流。"""
    with _public_guard:
        _public_inflight.clear()
        _public_last.clear()


def fetch_and_store(db: Session, number: Number, kite=None, notify_new: bool = True) -> int:
    """后台拉一次短信并入库；同一号码的抓取不重叠。"""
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
    number_id, upstream_order, phone = number.id, number.order_id, number.phone_number
    try:
        kite = kite or account_ops.get_client(account)
        db.rollback()
        data = kite.sms(upstream_order, phone)
    except ApiError as exc:
        db.rollback()
        number.last_error = str(exc)
        db.commit()
        log.warning("短信抓取失败 number=%s: %s", number_id, exc)
        return 0

    # 在短写事务里核实归属，不能把等待上游时已兑换的旧短信转给新所有者。
    begin_serial_write(db)
    number = (db.query(Number).populate_existing().filter(Number.id == number_id)
              .with_for_update().first())
    if (number is None or number.order_id != upstream_order or number.phone_number != phone
            or number.effective_status(shanghai_now()) != NumberStatus.active.value):
        db.rollback()
        return 0
    owner_id = number.owner_user_id
    claimed_at = (db.query(UserRedemption.created_at)
                  .filter_by(number_id=number_id, user_id=owner_id).scalar()) if owner_id is not None else None
    if claimed_at is not None and claimed_at.utcoffset() is None:
        claimed_at = claimed_at.replace(tzinfo=timezone.utc)
    cutoff = storage_time(claimed_at) if claimed_at is not None else None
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

    added: list[Sms] = []
    notes = (data or {}).get("noteList") or []
    for note in notes:
        if note.get("id") is None:
            continue
        remote_id = str(note["id"])
        exists = (db.query(Sms.id)
                  .filter(Sms.number_id == number_id, Sms.remote_id == remote_id).first())
        if exists:
            continue
        content = note.get("content") or ""
        sent = note.get("sendTime") or note.get("createTime")
        sent_at = parse_upstream_time(sent)
        # Unknown/historical timestamps never grant access to prior-owner messages.
        after_claim = cutoff is not None and sent_at is not None and sent_at > cutoff
        row = Sms(number_id=number_id, remote_id=remote_id, was_public=number.is_public,
                  owner_user_id=owner_id if after_claim else None,
                  sender=note.get("caller"), receiver=note.get("callee"),
                  content=content, code=account_ops.extract_code(content), send_time=sent)
        db.add(row)
        db.flush()
        added.append(row)

    number.last_polled_at = account_ops.utcnow()
    number.last_error = None
    # 只统计真正发出并成功解析的上游查询，便于后台观察轮询成本。
    number.poll_count = (number.poll_count or 0) + 1
    number.idle_polls = 0 if added else min(50, (number.idle_polls or 0) + 1)
    if added:
        number.sms_count = (number.sms_count or 0) + len(added)
        number.last_sms_at = account_ops.utcnow()
    db.commit()
    if notify_new:
        for row in added:
            try:
                notify.push_sms(db, number, row)
            except Exception as exc:
                db.rollback()
                log.warning("短信推送异常 number=%s (%s)", number_id, type(exc).__name__)
    return len(added)


def poll_private(db: Session) -> int:
    """只为已分配的私有号码排期；公开号码完全按需刷新，不占后台配额。"""
    if not _sweep_lock.acquire(blocking=False):
        return 0
    try:
        now = shanghai_now()
        eligible = (db.query(Number.id, Number.idle_polls)
                    .filter(Number.status == NumberStatus.active.value,
                            Number.order_id.is_not(None),
                            Number.owner_user_id.is_not(None),
                            or_(Number.expire_at.is_(None), Number.expire_at > storage_time(now)))
                    .all())
        db.rollback()  # 不在上游 I/O 期间持有候选列表的读快照。
        clock = time.monotonic()
        windows = windows_from_settings()
        numbers = {number_id: min(50, idle or 0) for number_id, idle in eligible}
        due = _plan.due(clock, numbers, windows, at=now)
        # 号码越多，单轮处理越多，但仍受上限与上游节流保护。
        budget = min(_SWEEP_MAX_BUDGET, max(_SWEEP_MIN_BUDGET, len(numbers) // 2))
        total = 0
        for number_id in due[:budget]:
            if upstream_cooldown_remaining():
                break
            try:
                number = db.get(Number, number_id, populate_existing=True)
                if number is not None and number.owner_user_id is not None:
                    total += fetch_and_store(db, number)
            except Exception as exc:
                db.rollback()
                log.warning("轮询异常 number=%s (%s)", number_id, type(exc).__name__)
            finally:
                db.rollback()
                idle = _idle_polls(db, number_id)
                _plan.finished(number_id, time.monotonic(), windows, at=shanghai_now(), idle_polls=idle)
        return total
    finally:
        _sweep_lock.release()


def _idle_polls(db: Session, number_id: int) -> int:
    value = (db.query(Number.idle_polls).filter(Number.id == number_id).scalar())
    return min(50, value or 0)


# 兼容旧调用点与外部脚本。
poll_hot = poll_private


def expire_stale(db: Session) -> int:
    """把过了服务期的号码标记为 expired。"""
    changed = (db.query(Number)
               .filter(Number.status == NumberStatus.active.value,
                       Number.expire_at <= storage_time(shanghai_now()))
               .update({Number.status: NumberStatus.expired.value}, synchronize_session=False))
    if changed:
        db.commit()
    return changed
