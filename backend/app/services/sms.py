"""短信抓取与入库（幂等）。"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timezone
from threading import Lock

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import begin_serial_write, session_scope
from ..expiry import is_expired, parse_upstream_time, service_expiry, shanghai_now, storage_time
from ..models import Account, Number, NumberStatus, Sms, UserRedemption
from ..providers import ApiError, get_provider
from ..schedule import PollPlan, windows_for_provider, windows_from_settings
from . import account_ops, notify

log = logging.getLogger("kaoqysms.sms")


def upstream_cooldown_remaining(provider_id: str = "kitesim") -> int:
    """某插件的限流冷却剩余秒数（默认 kitesim，兼容旧调用）。"""
    try:
        return get_provider(provider_id).cooldown_remaining()
    except ApiError:
        return 0


def _cooldown(provider_id: str | None) -> int:
    pid = provider_id or "kitesim"
    if pid == "kitesim":
        return upstream_cooldown_remaining()
    return upstream_cooldown_remaining(pid)

_poll_lock = Lock()
_polling: set[int] = set()
_sweep_lock = Lock()
_plan = PollPlan()
_SWEEP_MIN_BUDGET = 4
_SWEEP_MAX_BUDGET = 32  # 单轮上限；仍被全局上游节流器封顶，避免冷却后全量扎堆。
_SWEEP_WORKERS = 4  # 单轮有界并行上限；每号码独立 session，同号仍由 _polling 防重叠。


def _windows(provider_id: str | None):
    # Dial 固定 5-15s；其余走设置窗口（保持 monkeypatch 点 windows_from_settings）。
    if str(provider_id or "").strip() == "dial":
        return windows_for_provider("dial")
    return windows_from_settings()


def restart_schedule(number_id: int, provider_id: str | None = None) -> None:
    """手动刷新后让该号码的后台轮询从当前时刻重新开始计算。"""
    if provider_id is None:
        try:
            with session_scope() as db:
                row = db.get(Number, number_id)
                provider_id = row.provider if row is not None else None
        except Exception:
            provider_id = None
    _plan.restart(number_id, time.monotonic(), _windows(provider_id))


def forget_schedule(number_id: int) -> None:
    """号码不再需要后台轮询（例如转为公开）时移除排期。"""
    _plan.drop(number_id)


def request_refresh(db: Session, number: Number) -> dict:
    """绕过后台轮询立即抓取一次；仍受上游节流，完成后重排该号码的后台计划。

    返回 ``reason`` 供调用方区分限流/上游冷却/号码失效，不抛出上游异常。
    """
    number_id = number.id
    if number.effective_status(shanghai_now()) != NumberStatus.active.value:
        restart_schedule(number_id, getattr(number, 'provider', None))
        return {"refreshed": False, "added": 0, "reason": "inactive", "retry_after": 0}
    wait = _cooldown(getattr(number, 'provider', None))
    if wait:
        restart_schedule(number_id, getattr(number, 'provider', None))
        return {"refreshed": False, "added": 0, "reason": "cooldown", "retry_after": wait}
    with _poll_lock:
        busy = number_id in _polling
    if busy:
        restart_schedule(number_id, getattr(number, 'provider', None))
        return {"refreshed": False, "added": 0, "reason": "busy", "retry_after": 3}
    added = fetch_and_store(db, number)
    restart_schedule(number_id, getattr(number, 'provider', None))
    return {"refreshed": True, "added": added, "reason": None, "retry_after": 0}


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
    # 轮询门槛：kitesim 用 order_id，Dial 用 upstream_id，二者有一即可。
    upstream_ref = getattr(number, "upstream_id", None) or number.order_id
    if (number.status != NumberStatus.active.value
            or is_expired(number.expire_at, shanghai_now()) or not upstream_ref):
        return 0
    account = db.get(Account, number.account_id)
    if not account:
        return 0
    number_id, upstream_order, phone = number.id, upstream_ref, number.phone_number
    order_id_snapshot, upstream_id_snapshot = number.order_id, \
        getattr(number, "upstream_id", None)
    try:
        kite = kite or account_ops.get_client(account)
        provider = account_ops.provider_for(account)
        db.rollback()
        data = provider.poll_sms(kite, upstream_order, phone)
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
    if (number is None or number.order_id != order_id_snapshot
            or getattr(number, "upstream_id", None) != upstream_id_snapshot
            or number.phone_number != phone
            or number.effective_status(shanghai_now()) != NumberStatus.active.value):
        db.rollback()
        return 0
    owner_id = number.owner_user_id
    claimed_at = (db.query(UserRedemption.created_at)
                  .filter_by(number_id=number_id, user_id=owner_id)
                  .order_by(UserRedemption.created_at.asc()).limit(1).scalar()) if owner_id is not None else None
    if claimed_at is not None and claimed_at.utcoffset() is None:
        claimed_at = claimed_at.replace(tzinfo=timezone.utc)
    cutoff = storage_time(claimed_at) if claimed_at is not None else None
    order_info = (data or {}).get("order_info")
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
    notes = (data or {}).get("messages") or []
    # 一次查询取出已存在的 remote_id，避免每条短信一次 SQL（高并发下最耗时的部分）。
    remote_ids = list(dict.fromkeys(
        str(note["remote_id"]) for note in notes if note.get("remote_id") is not None))
    existing_ids: set[str] = set()
    if remote_ids:
        existing_ids = {row[0] for row in
                        db.query(Sms.remote_id)
                        .filter(Sms.number_id == number_id, Sms.remote_id.in_(remote_ids))
                        .all()}
    for note in notes:
        if note.get("remote_id") is None:
            continue
        remote_id = str(note["remote_id"])
        if remote_id in existing_ids:
            continue
        existing_ids.add(remote_id)
        content = note.get("content") or ""
        sent = note.get("send_time")
        sent_at = parse_upstream_time(sent)
        # Unknown/historical timestamps never grant access to prior-owner messages.
        after_claim = cutoff is not None and sent_at is not None and sent_at > cutoff
        added.append(Sms(number_id=number_id, remote_id=remote_id,
                         direction="inbound",
                         was_public=number.is_public,
                         owner_user_id=owner_id if after_claim else None,
                         sender=note.get("sender"), receiver=note.get("receiver"),
                         content=content,
                         code=note.get("code") or account_ops.extract_code(content),
                         send_time=sent))
    if added:
        # 批量入库：一次 add_all + 一次 flush，替代逐条 flush 的往返。
        db.add_all(added)
        db.flush()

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


def _poll_one(number_id: int) -> int | None:
    """在独立 session 里抓一个号码；返回新增条数，冷却跳过时返回 None。

    None 表示本轮未真正尝试（上游冷却），调用方不应重排该号码，
    让它保持到期状态、下一轮优先重试，与旧串行逻辑的 break 语义一致。
    """
    with session_scope() as db:
        number = db.get(Number, number_id, populate_existing=True)
        if number is None or number.owner_user_id is None or number.is_public:
            return 0
        if _cooldown(getattr(number, "provider", None)):
            return None
        return fetch_and_store(db, number)


def poll_private(db: Session) -> int:
    """只为已分配的私有号码排期；公开号码完全按需刷新，不占后台配额。

    单轮最多处理 ``_SWEEP_MAX_BUDGET`` 个到期号码，以至多
    ``_SWEEP_WORKERS`` 个 worker 有界并行；每号码独立 session，
    单个号码失败不影响同轮其他号码。
    """
    if not _sweep_lock.acquire(blocking=False):
        return 0
    try:
        started = time.monotonic()
        now = shanghai_now()
        eligible = (db.query(Number.id, Number.provider, Number.idle_polls)
                    .filter(Number.status == NumberStatus.active.value,
                            Number.is_public.is_(False),
                            or_(Number.order_id.is_not(None),
                                Number.upstream_id.is_not(None)),
                            Number.owner_user_id.is_not(None),
                            or_(Number.expire_at.is_(None), Number.expire_at > storage_time(now)))
                    .all())
        db.rollback()  # 不在上游 I/O 期间持有候选列表的读快照。
        clock = time.monotonic()
        provider_of = {row[0]: (row[1] if len(row) > 1 else "kitesim")
                       for row in eligible}
        numbers = {row[0]: ((row[2] or 0) if len(row) > 2 else 0) for row in eligible}
        # 按 provider 分窗口：Dial 5-15s，其余走设置（默认 25-45s）。
        by_provider = {pid: _windows(pid) for pid in set(provider_of.values())}
        windows = {nid: by_provider[provider_of.get(nid)] for nid in numbers}
        due = _plan.due(clock, numbers, windows, at=now)
        # 号码越多，单轮处理越多，但仍受上限与上游节流保护。
        budget = min(_SWEEP_MAX_BUDGET, max(_SWEEP_MIN_BUDGET, len(numbers) // 2))
        batch = [nid for nid in due
                 if not _cooldown(provider_of.get(nid))][:budget]
        if not batch:
            return 0
        total = processed = failed = 0
        with ThreadPoolExecutor(max_workers=min(_SWEEP_WORKERS, len(batch)),
                                thread_name_prefix="sms-poll") as pool:
            futures = {pool.submit(_poll_one, number_id): number_id
                       for number_id in batch}
            for future in as_completed(futures):
                number_id = futures[future]
                try:
                    added = future.result()
                except Exception as exc:
                    failed += 1
                    log.warning("轮询异常 number=%s (%s)", number_id, type(exc).__name__)
                    _plan.finished(number_id, time.monotonic(), windows, idle_polls=numbers.get(number_id, 0) + 1)
                    continue
                if added is None:
                    continue  # 冷却跳过：保持到期，下一轮重试。
                processed += 1
                total += added
                _plan.finished(number_id, time.monotonic(), windows,
                               idle_polls=0 if added else numbers.get(number_id, 0) + 1)
        log.debug("短信轮询完成 处理=%s 失败=%s 新增=%s 耗时=%.2fs",
                  processed, failed, total, time.monotonic() - started)
        return total
    finally:
        _sweep_lock.release()


# 兼容旧调用点与外部脚本。
poll_hot = poll_private


def expire_stale(db: Session) -> int:
    """把过了服务期的号码标记为 expired，并清理公开快照/排期。"""
    now = storage_time(shanghai_now())
    expired_ids = [row[0] for row in
                   db.query(Number.id)
                   .filter(Number.status == NumberStatus.active.value,
                           Number.expire_at <= now).all()]
    changed = (db.query(Number)
               .filter(Number.status == NumberStatus.active.value,
                       Number.expire_at <= now)
               .update({Number.status: NumberStatus.expired.value}, synchronize_session=False))
    if changed:
        db.commit()
        from . import public_feed
        for number_id in expired_ids:
            public_feed.invalidate(number_id)
            _plan.drop(number_id)
    return changed
