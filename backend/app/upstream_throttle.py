"""进程内上游请求准入：动态配置、单调启动间隔和全局冷却。"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import ceil
from threading import Condition

_DEFAULT_COOLDOWN = 60
_MAX_RETRY_SECONDS = 3600  # 冷却封顶 1 小时：异常 Retry-After 不能永久封死上游


def retry_after_delay(header: str | None, now: datetime | None = None) -> int:
    if header:
        text = header.strip()
        if text.isascii() and text.isdecimal():
            digits = text.lstrip("0")
            if digits:
                if len(digits) > len(str(_MAX_RETRY_SECONDS)):
                    return _MAX_RETRY_SECONDS
                return min(int(digits), _MAX_RETRY_SECONDS)
        else:
            try:
                at = parsedate_to_datetime(text)
                if at.utcoffset() is not None:
                    delta = at - (now if now is not None else datetime.now(timezone.utc))
                    if delta.total_seconds() > 0:
                        return ceil(delta.total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    return _DEFAULT_COOLDOWN


class UpstreamBusy(Exception):
    """排队超过等待上限：可重试，避免同步线程被无限期占用。"""


class UpstreamCooldown(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after
        super().__init__("上游限流冷却中")


class UpstreamThrottle:
    def __init__(self, limits: Callable[[], tuple[int, int]],
                 clock: Callable[[], float] = time.monotonic):
        self._limits = limits
        self._clock = clock
        self._changed = Condition()
        self._last_started: float | None = None
        self._active = 0
        self._blocked_until: float | None = None

    def _remaining(self, now: float) -> int:
        if self._blocked_until is None:
            return 0
        # 减去极小量避免浮点误差把 12 秒算成 13 秒（ceil 向上取整）。
        return max(0, min(_MAX_RETRY_SECONDS, ceil(self._blocked_until - now - 1e-6)))

    def clear_cooldown(self) -> None:
        with self._changed:
            self._blocked_until = None
            self._changed.notify_all()

    def retry_after(self) -> int:
        with self._changed:
            return self._remaining(self._clock())

    def cool_down(self, seconds: int) -> int:
        with self._changed:
            now = self._clock()
            deadline = now + seconds
            if self._blocked_until is None or deadline > self._blocked_until:
                self._blocked_until = deadline
            self._changed.notify_all()
            return self._remaining(now)

    @contextmanager
    def slot(self, max_wait: float = 90.0) -> Iterator[None]:
        deadline = self._clock() + max_wait
        with self._changed:
            while True:
                if self._clock() > deadline:
                    raise UpstreamBusy("上游排队超时，请稍后重试")
                now = self._clock()
                retry_after = self._remaining(now)
                if retry_after:
                    # 不等待冷却后重放请求（尤其是已排队的非幂等操作）。
                    raise UpstreamCooldown(retry_after)
                interval_ms, concurrency = self._limits()
                now = self._clock()
                elapsed = now - self._last_started if self._last_started is not None else None
                wait = max(0, interval_ms) / 1000.0 - elapsed if elapsed is not None else 0
                if self._active < max(1, concurrency) and wait <= 0:
                    self._active += 1
                    self._last_started = now
                    break
                # 即使在途请求未返回，也会重新读取管理员调整后的配置。
                remaining = deadline - self._clock()
                if remaining <= 0:
                    raise UpstreamBusy("上游排队超时，请稍后重试")
                self._changed.wait(min(wait, 1.0, remaining) if wait > 0
                                   else min(1.0, remaining))
        try:
            yield
        finally:
            with self._changed:
                self._active -= 1
                self._changed.notify_all()
