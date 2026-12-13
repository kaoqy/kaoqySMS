"""短信轮询密度：白天高密度、夜间低密度，号码各自排期。

v0.1.7 起公开号码不再进入后台轮询队列，只在访客请求时按需刷新（见 public 路由）。
这里只负责私有号码：管理员可配置高密度时段（默认 06:00–23:00，25–40 秒）和
其余时段的低密度窗口（默认 35–60 秒），以控制高并发下的上游占用。
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime
from threading import Lock

from .expiry import as_shanghai, shanghai_now


def _between(low: int, high: int) -> int:
    low, high = int(low), int(high)
    if high <= low:
        return max(1, low)
    return low + secrets.randbelow(high - low + 1)


@dataclass(frozen=True)
class PollWindows:
    """一轮扫描中各号码下一次抓取的间隔区间（秒）。"""

    dense_start: int = 6
    dense_end: int = 23
    dense_min: int = 25
    dense_max: int = 40
    sparse_min: int = 35
    sparse_max: int = 60
    # 连续多轮没有新短信时，间隔最多放大的倍数（1.0 表示不放宽）。
    idle_factor: float = 2.0
    idle_after: int = 3

    def is_dense(self, at: datetime) -> bool:
        hour = as_shanghai(at).hour
        start, end = self.dense_start % 24, self.dense_end % 24
        if start == end:
            return True
        return start <= hour < end if start < end else (hour >= start or hour < end)

    def interval_range(self, at: datetime) -> tuple[int, int]:
        return (self.dense_min, self.dense_max) if self.is_dense(at) else (self.sparse_min, self.sparse_max)

    def seconds(self, at: datetime, idle_polls: int = 0) -> int:
        low, high = self.interval_range(at)
        delay = _between(max(1, low), max(1, high))
        if self.idle_factor > 1 and idle_polls >= max(1, self.idle_after):
            # 空闲号码逐步放宽，但不超过窗口上限的 idle_factor 倍。
            growth = min(self.idle_factor, 1 + 0.25 * (idle_polls - self.idle_after + 1))
            delay = min(int(high * self.idle_factor), int(delay * growth))
        return max(1, delay)

    def sweep_seconds(self, at: datetime) -> int:
        """扫描 tick 间隔：要能覆盖最小窗口，同时避免无意义的空转。"""
        low = min(self.dense_min, self.sparse_min)
        return max(8, min(30, max(1, low) // 2 or 8))


DEFAULT_WINDOWS = PollWindows()


def sms_interval_seconds(at: datetime | None = None) -> int:
    """后台扫描 tick 间隔。兼容旧调用点；密度窗口由设置决定。"""
    from .services import settings_store

    windows = windows_from_settings(settings_store.all_values(mask=False))
    return windows.sweep_seconds(at or shanghai_now())


def windows_from_settings(values: dict | None = None) -> PollWindows:
    """从设置快照构建窗口；非法值回退默认，避免管理员误填导致空转。"""
    from .services import settings_store

    data = values if values is not None else settings_store.all_values(mask=False)

    def number(key: str, fallback: int, low: int, high: int) -> int:
        raw = data.get(key, fallback)
        if isinstance(raw, bool) or not isinstance(raw, (int, str)):
            return fallback
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return fallback
        return value if low <= value <= high else fallback

    dense_min = number("sms_dense_min", 25, 5, 600)
    dense_max = max(dense_min, number("sms_dense_max", 40, dense_min, 900))
    sparse_min = number("sms_sparse_min", 35, 5, 3600)
    sparse_max = max(sparse_min, number("sms_sparse_max", 60, sparse_min, 3600))
    factor = number("sms_idle_factor", 2, 1, 4)
    return PollWindows(
        dense_start=number("sms_dense_start", 6, 0, 23),
        dense_end=number("sms_dense_end", 23, 0, 24),
        dense_min=dense_min, dense_max=dense_max,
        sparse_min=sparse_min, sparse_max=sparse_max,
        idle_factor=float(factor),
        idle_after=number("sms_idle_after", 3, 1, 50),
    )


class PollPlan:
    """仅由串行 sweep 使用：首次发现号码也排期，不在同一轮全量抓取。

    前台/MCP 的即时刷新会在别的线程重排同一个号码的下一轮时间，所以内部状态加锁。
    """

    def __init__(self) -> None:
        self.next_poll_at: dict[int, float] = {}
        self._lock = Lock()

    def due(self, now: float, numbers: dict[int, int], windows: PollWindows,
            at: datetime | None = None) -> list[int]:
        """``numbers`` 为 {number_id: idle_polls}；返回已到点、按到期先后排序的号码。"""
        at = at or shanghai_now()
        with self._lock:
            for number_id in self.next_poll_at.keys() - numbers.keys():
                del self.next_poll_at[number_id]
            for number_id, idle in numbers.items():
                if number_id not in self.next_poll_at:
                    delay = windows.seconds(at, idle)
                    # 亚秒粒度减少同拍；在首轮之后再查新号。
                    self.next_poll_at[number_id] = now + (1 + secrets.randbelow(delay * 1000)) / 1000
            return sorted((n for n, when in self.next_poll_at.items() if when <= now),
                          key=self.next_poll_at.__getitem__)

    def finished(self, number_id: int, now: float, windows: PollWindows,
                 at: datetime | None = None, idle_polls: int = 0) -> None:
        with self._lock:
            self.next_poll_at[number_id] = now + windows.seconds(at or shanghai_now(), idle_polls)

    def restart(self, number_id: int, now: float, windows: PollWindows,
                at: datetime | None = None) -> None:
        """手动刷新后从当前时刻重新开始计算该号码的后台轮询间隔。"""
        with self._lock:
            self.next_poll_at[number_id] = now + windows.seconds(at or shanghai_now(), 0)

    def drop(self, number_id: int) -> None:
        with self._lock:
            self.next_poll_at.pop(number_id, None)

    def clear(self) -> None:
        with self._lock:
            self.next_poll_at.clear()
