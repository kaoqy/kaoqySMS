"""进程内公开访问限流与短时单飞缓存（不依赖 Web 或数据库层）。"""
from __future__ import annotations

import time
from collections import OrderedDict, deque
from collections.abc import Callable, Hashable
from concurrent.futures import Future
from math import ceil
from threading import Lock
from typing import Generic, NamedTuple, TypeVar


class RateDecision(NamedTuple):
    allowed: bool
    retry_after: int  # 到下次有额度的时间（秒）；尚有额度时为 0


class RateLimiter:
    """线程安全的滑动窗口；仅已接受的请求占额度。"""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = Lock()
        self._hits: dict[str, tuple[float, deque[float]]] = {}
        self._next_cleanup: float | None = None

    def consume(self, key: str, limit: int, window: float = 60.0) -> RateDecision:
        with self._lock:
            now = self._clock()
            if self._next_cleanup is None or now >= self._next_cleanup:
                for old_key, (old_window, hits) in list(self._hits.items()):
                    if now - hits[-1] >= old_window:
                        del self._hits[old_key]
                self._next_cleanup = now + 60.0

            if limit <= 0:
                return RateDecision(False, max(1, ceil(window)))

            _, hits = self._hits[key] if key in self._hits else (window, deque())
            while hits and now - hits[0] >= window:
                hits.popleft()
            allowed = len(hits) < limit
            if allowed:
                hits.append(now)
            self._hits[key] = window, hits

            if len(hits) < limit:
                return RateDecision(True, 0)
            # 配额被缩小时，可能不止一条记录要到期才能腾出一个名额。
            wait = window - (now - hits[len(hits) - limit])
            return RateDecision(allowed, max(1, ceil(wait)))

    def peek(self, key: str, limit: int, window: float = 60.0) -> RateDecision:
        """只查额度不占用（登录失败计数等场景）。"""
        with self._lock:
            now = self._clock()
            entry = self._hits.get(key)
            if entry is None:
                return RateDecision(True, 0)
            _, hits = entry
            while hits and now - hits[0] >= window:
                hits.popleft()
            if len(hits) < limit:
                return RateDecision(True, 0)
            wait = window - (now - hits[len(hits) - limit])
            return RateDecision(False, max(1, ceil(wait)))

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        return self.consume(key, limit, window).allowed


K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class RefreshCache(Generic[K, V]):
    """同键仅一个线程刷新；缓存 TTL 自刷新完成起算，按单调时钟淘汰。"""

    def __init__(self, ttl: float, clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl
        self._clock = clock
        self._lock = Lock()
        self._entries: OrderedDict[K, tuple[float, V]] = OrderedDict()
        self._pending: dict[K, Future[V]] = {}

    def _prune(self, now: float) -> None:
        while self._entries and next(iter(self._entries.values()))[0] <= now:
            self._entries.popitem(last=False)

    def get(self, key: K, load: Callable[[], V]) -> tuple[V, bool]:
        with self._lock:
            self._prune(self._clock())
            cached = self._entries.get(key)
            if cached is not None:
                return cached[1], True
            future = self._pending.get(key)
            leader = future is None
            if future is None:
                future = self._pending[key] = Future()
        if not leader:
            return future.result(), True

        try:
            value = load()
        except BaseException as exc:
            with self._lock:
                del self._pending[key]
            future.set_exception(exc)
            raise
        with self._lock:
            now = self._clock()
            self._prune(now)
            self._entries[key] = (now + self._ttl, value)
            del self._pending[key]
        future.set_result(value)
        return value, False
