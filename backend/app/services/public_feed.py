"""公开号码短信快照：前台只读缓存，刷新在后台完成。

公开号码不进入后台轮询队列。访客请求时立即返回当前快照；仅当距上次尝试
已超过最小间隔且没有在途刷新时，才在后台查询一次上游。查询完成后整体替换
快照，失败则保留旧快照，因此页面刷新永远不会等待上游。

后台刷新有硬上限：同时最多 ``MAX_WORKERS`` 个工作线程，排队最多 ``MAX_QUEUE``
个号码。排队满或名额用完时本次请求只读缓存、不占用节流窗口（下一个请求仍可
再试）。``_last_attempt`` 只清理已过冷却的条目，不会把仍在冷却中的号码提前
放行；``reset``/``invalidate`` 通过 generation 让旧 worker 的结果不再写回。
"""
from __future__ import annotations

import logging
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Condition, Lock, Thread

from sqlalchemy.orm import Session

from ..db import session_scope
from ..expiry import shanghai_now
from ..models import Number, NumberStatus, Sms
from . import sms as sms_service

log = logging.getLogger("kaoqysms.public_feed")

MAX_SNAPSHOTS = 512
MAX_ITEMS = 200
MAX_WORKERS = 4      # 同时在跑的后台刷新线程数
MAX_QUEUE = 32       # 等待中的号码数
MAX_ATTEMPTS = 2048  # _last_attempt 的硬上限（超过后不再接受新的刷新）


@dataclass(frozen=True)
class Snapshot:
    items: list[dict]
    total: int
    fetched_at: str
    updated_at: float


_lock = Lock()
_cond = Condition(_lock)
_cache: dict[int, Snapshot] = {}
_inflight: dict[int, int] = {}        # number_id -> token（排队中或执行中）
_last_attempt: dict[int, tuple[float, float]] = {}  # number_id -> (尝试时刻, 冷却截止)
_building: dict[int, tuple[int, int]] = {}  # number_id -> (全局代际, 号码代际)
_queue: deque[tuple[int, int]] = deque()
_workers = 0
_token_seq = 0
_generation = 0
_number_generation: dict[int, int] = {}


def read_rows(db: Session, number_id: int) -> tuple[list[dict], int]:
    # outbound（管理员发出的短信）绝不进公开快照。
    query = db.query(Sms).filter(Sms.number_id == number_id,
                                 Sms.direction == "inbound",
                                 Sms.was_public.is_(True), Sms.owner_user_id.is_(None))
    rows = query.order_by(Sms.id.desc()).limit(MAX_ITEMS).all()
    items = [{"id": s.id, "sender": s.sender, "content": s.content,
              "code": s.code, "send_time": s.send_time} for s in rows]
    # 未取满时行数就是总数，省掉一次 COUNT(*)；满页时对未限行的基础查询计数。
    total = len(rows) if len(rows) < MAX_ITEMS else query.count()
    return items, total


def _snapshot(db: Session, number_id: int) -> Snapshot:
    items, total = read_rows(db, number_id)
    return Snapshot(items, total, datetime.now(timezone.utc).isoformat(), time.monotonic())


def _prune(now: float) -> None:
    if len(_cache) <= MAX_SNAPSHOTS:
        return
    excess = len(_cache) - MAX_SNAPSHOTS
    for number_id in sorted(_cache, key=lambda key: _cache[key].updated_at)[:excess]:
        _cache.pop(number_id, None)


def _prune_attempts(now: float) -> None:
    """只清理冷却已结束的尝试记录，仍在冷却中的号码不会被提前放行。"""
    if len(_last_attempt) <= MAX_ATTEMPTS // 2:
        return
    for number_id in [key for key, (_, until) in _last_attempt.items() if until <= now]:
        _last_attempt.pop(number_id, None)


def snapshot(db: Session, number_id: int) -> Snapshot:
    """返回缓存快照；首次访问时从本地数据库建立，不访问上游。

    同一号码的首次未命中只由一个请求查库，其余并发请求等待并复用结果。
    invalidate/reset 若在查询期间发生，则丢弃旧结果并重新读取。
    """
    while True:
        with _cond:
            while True:
                cached = _cache.get(number_id)
                if cached is not None:
                    return cached
                if number_id not in _building:
                    _building[number_id] = (_generation, _number_generation.get(number_id, 0))
                    generation = _building[number_id]
                    break
                _cond.wait()
        try:
            fresh = _snapshot(db, number_id)
        except BaseException:
            with _cond:
                if _building.get(number_id) == generation:
                    _building.pop(number_id, None)
                _cond.notify_all()
            raise
        with _cond:
            current = generation == (_generation, _number_generation.get(number_id, 0))
            if _building.get(number_id) == generation:
                _building.pop(number_id, None)
            if current:
                _cache[number_id] = fresh
                _prune(fresh.updated_at)
            _cond.notify_all()
        if current:
            return fresh


def invalidate(number_id: int) -> None:
    with _cond:
        _cache.pop(number_id, None)
        _number_generation[number_id] = _number_generation.get(number_id, 0) + 1
        _cond.notify_all()


def reset_throttle(number_id: int) -> None:
    """管理员切换公开状态后，让下一次前台请求可以立即刷新。"""
    with _cond:
        _last_attempt.pop(number_id, None)
        _cache.pop(number_id, None)
        _number_generation[number_id] = _number_generation.get(number_id, 0) + 1
        _cond.notify_all()


def remaining(number_id: int, interval: int) -> int:
    with _lock:
        last = _last_attempt.get(number_id)
    if last is None:
        return 0
    until = max(last[1], last[0] + max(1, int(interval)))
    return max(0, int(until - time.monotonic() + 0.999))


def is_refreshing(number_id: int) -> bool:
    with _lock:
        return number_id in _inflight


def maybe_refresh(number_id: int, interval: int) -> bool:
    """到间隔且无在途刷新时排队一次后台查询；立即返回，不阻塞请求。"""
    global _token_seq
    interval = max(1, int(interval))
    now = time.monotonic()
    with _cond:
        if number_id in _inflight:
            return False
        last = _last_attempt.get(number_id)
        if last is not None and now < max(last[1], last[0] + interval):
            return False
        if len(_queue) >= MAX_QUEUE:
            return False
        _prune_attempts(now)
        if len(_last_attempt) >= MAX_ATTEMPTS:
            # 仍在冷却的记录不提前删除，改为拒绝新的刷新（下一请求再试）。
            return False
        _token_seq += 1
        token = _token_seq
        _inflight[number_id] = token
        _queue.append((number_id, token))
        _last_attempt[number_id] = (now, now + interval)
    if not _ensure_workers():
        return False
    return True


def _abandon_queue() -> None:
    """线程起不来时撤销所有排队项，避免号码永远卡在“刷新中”。调用方需持锁。"""
    while _queue:
        number_id, token = _queue.popleft()
        if _inflight.get(number_id) == token:
            del _inflight[number_id]
        _last_attempt.pop(number_id, None)


def _ensure_workers() -> bool:
    global _workers
    while True:
        with _cond:
            if not _queue or _workers >= MAX_WORKERS:
                return True
            _workers += 1
        try:
            _start()
        except Exception as exc:
            with _cond:
                _workers -= 1
                _abandon_queue()
            log.warning("公开号码刷新线程启动失败 (%s)", type(exc).__name__)
            return False


def _visible(number: Number | None) -> bool:
    return (number is not None and number.is_public and number.owner_user_id is None
            and number.effective_status(shanghai_now()) == NumberStatus.active.value)


def _start() -> None:
    Thread(target=_worker_loop, daemon=True, name="public-sms-worker").start()


def _worker_loop() -> None:
    global _workers
    while True:
        with _cond:
            if not _queue:
                _workers = max(0, _workers - 1)
                return
            number_id, token = _queue.popleft()
        try:
            _refresh(number_id, token)
        finally:
            with _cond:
                if _inflight.get(number_id) == token:
                    del _inflight[number_id]


def _refresh(number_id: int, token: int = 0) -> None:
    with _lock:
        generation = (_generation, _number_generation.get(number_id, 0))
    try:
        with session_scope() as db:
            number = db.get(Number, number_id, populate_existing=True)
            if not _visible(number):
                invalidate(number_id)
                return
            sms_service.fetch_and_store(db, number, notify_new=False)
            # 抓取期间号码可能被取消公开、分配给用户或过期：写缓存前再复核一次。
            db.rollback()
            number = db.get(Number, number_id, populate_existing=True)
            if not _visible(number):
                invalidate(number_id)
                return
            fresh = _snapshot(db, number_id)
        with _lock:
            if generation != (_generation, _number_generation.get(number_id, 0)):
                return  # 期间被 invalidate/reset：旧 worker 不写回
            _cache[number_id] = fresh
            _prune(fresh.updated_at)
    except Exception as exc:
        log.warning("公开号码刷新失败 number=%s (%s)", number_id, type(exc).__name__)


def reset() -> None:
    """测试/维护用：清空快照、节流与排队状态；旧 worker 的结果不再写回。"""
    global _generation
    with _cond:
        _cache.clear()
        _inflight.clear()
        _last_attempt.clear()
        _building.clear()
        _number_generation.clear()
        _queue.clear()
        _generation += 1
        _cond.notify_all()
