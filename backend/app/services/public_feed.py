"""公开号码短信快照：前台只读缓存，刷新在后台完成。

公开号码不进入后台轮询队列。访客请求时立即返回当前快照；仅当距上次尝试
已超过最小间隔且没有在途刷新时，才在后台线程查询一次上游。查询完成后
整体替换快照，失败则保留旧快照，因此页面刷新永远不会等待上游。
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock, Thread

from sqlalchemy.orm import Session

from ..db import session_scope
from ..expiry import shanghai_now
from ..models import Number, NumberStatus, Sms
from . import sms as sms_service

log = logging.getLogger("kaoqysms.public_feed")

MAX_SNAPSHOTS = 512
MAX_ITEMS = 200


@dataclass(frozen=True)
class Snapshot:
    items: list[dict]
    total: int
    fetched_at: str
    updated_at: float


_lock = Lock()
_cache: dict[int, Snapshot] = {}
_inflight: set[int] = set()
_last_attempt: dict[int, float] = {}


def read_rows(db: Session, number_id: int) -> tuple[list[dict], int]:
    query = db.query(Sms).filter(Sms.number_id == number_id)
    rows = query.order_by(Sms.id.desc()).limit(MAX_ITEMS).all()
    items = [{"id": s.id, "sender": s.sender, "content": s.content,
              "code": s.code, "send_time": s.send_time} for s in rows]
    return items, max(len(rows), query.count())


def _snapshot(db: Session, number_id: int) -> Snapshot:
    items, total = read_rows(db, number_id)
    return Snapshot(items, total, datetime.now(timezone.utc).isoformat(), time.monotonic())


def _prune(now: float) -> None:
    if len(_cache) <= MAX_SNAPSHOTS:
        return
    excess = len(_cache) - MAX_SNAPSHOTS
    for number_id in sorted(_cache, key=lambda key: _cache[key].updated_at)[:excess]:
        _cache.pop(number_id, None)


def snapshot(db: Session, number_id: int) -> Snapshot:
    """返回缓存快照；首次访问时从本地数据库建立，不访问上游。"""
    with _lock:
        cached = _cache.get(number_id)
    if cached is not None:
        return cached
    fresh = _snapshot(db, number_id)
    with _lock:
        _cache[number_id] = fresh
        _prune(fresh.updated_at)
    return fresh


def invalidate(number_id: int) -> None:
    with _lock:
        _cache.pop(number_id, None)


def reset_throttle(number_id: int) -> None:
    """管理员切换公开状态后，让下一次前台请求可以立即刷新。"""
    with _lock:
        _last_attempt.pop(number_id, None)
        _cache.pop(number_id, None)


def remaining(number_id: int, interval: int) -> int:
    with _lock:
        last = _last_attempt.get(number_id)
    if last is None:
        return 0
    return max(0, int(interval - (time.monotonic() - last) + 0.999))


def is_refreshing(number_id: int) -> bool:
    with _lock:
        return number_id in _inflight


def maybe_refresh(number_id: int, interval: int) -> bool:
    """到间隔且无在途刷新时启动后台查询；立即返回，不阻塞请求。"""
    interval = max(1, int(interval))
    now = time.monotonic()
    with _lock:
        if number_id in _inflight:
            return False
        last = _last_attempt.get(number_id)
        if last is not None and now - last < interval:
            return False
        _inflight.add(number_id)
        _last_attempt[number_id] = now
    _start(number_id)
    return True


def _start(number_id: int) -> None:
    Thread(target=_refresh, args=(number_id,), daemon=True,
           name=f"public-sms-{number_id}").start()


def _refresh(number_id: int) -> None:
    try:
        with session_scope() as db:
            number = db.get(Number, number_id, populate_existing=True)
            if (number is None or not number.is_public or number.owner_user_id is not None
                    or number.effective_status(shanghai_now()) != NumberStatus.active.value):
                invalidate(number_id)
                return
            sms_service.fetch_and_store(db, number, notify_new=False)
            fresh = _snapshot(db, number_id)
        with _lock:
            _cache[number_id] = fresh
            _prune(fresh.updated_at)
    except Exception as exc:
        log.warning("公开号码刷新失败 number=%s (%s)", number_id, type(exc).__name__)
    finally:
        with _lock:
            _inflight.discard(number_id)


def reset() -> None:
    """测试/维护用：清空快照与节流状态。"""
    with _lock:
        _cache.clear()
        _inflight.clear()
        _last_attempt.clear()
