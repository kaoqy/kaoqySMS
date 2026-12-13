"""上海时段的短信扫库间隔，以及各号码独立的单调时钟排期。"""
from __future__ import annotations

import secrets
from datetime import datetime
from threading import Lock

from .expiry import as_shanghai, shanghai_now


def _between(low: int, high: int) -> int:
    return low + secrets.randbelow(high - low + 1)


def sms_interval_seconds(at: datetime | None = None) -> int:
    night = (as_shanghai(at) if at is not None else shanghai_now()).hour < 5
    return _between(30, 60) if night else _between(10, 30)


def number_interval_seconds(*, night: bool, hot: bool, hot_min: int, idle_max: int) -> int:
    if hot:
        # 高频设置只改同号最短等待，不改扫描周期。兼容旧值并封顶 60s。
        low = max(10, min(hot_min, 60))
        high = max(20, min(60, low + 8))
        if night:
            low, high = min(60, 2 * low), min(60, 2 * high)
        return _between(low, high)
    high = min(60, max(30, idle_max) * (2 if night else 1))
    return _between(45 if night else max(30, high - 30), high)


class PollPlan:
    """仅由串行 sweep 使用：首次发现号码也排期，不在同一轮全量抓取。

    前台/MCP 的即时刷新会在别的线程重排同一个号码的下一轮时间，所以内部状态加锁。
    """

    def __init__(self) -> None:
        self.next_poll_at: dict[int, float] = {}
        self._hot: set[int] = set()
        self._lock = Lock()

    def due(self, now: float, numbers: dict[int, bool], *, night: bool, hot_min: int,
            idle_max: int) -> list[int]:
        with self._lock:
            for number_id in self.next_poll_at.keys() - numbers.keys():
                del self.next_poll_at[number_id]
            for number_id, hot in numbers.items():
                new = number_id not in self.next_poll_at
                if not new and not (hot and number_id not in self._hot):
                    continue
                delay = number_interval_seconds(night=night, hot=hot, hot_min=hot_min, idle_max=idle_max)
                if new:
                    # 亚秒粒度减少同拍；在首轮之后再查新号。
                    self.next_poll_at[number_id] = now + (1 + secrets.randbelow(delay * 1000)) / 1000
                else:
                    self.next_poll_at[number_id] = min(self.next_poll_at[number_id], now + delay)
            self._hot = {number_id for number_id, hot in numbers.items() if hot}
            return sorted((n for n, when in self.next_poll_at.items() if when <= now),
                          key=self.next_poll_at.__getitem__)

    def finished(self, number_id: int, now: float, *, night: bool, hot_min: int, idle_max: int) -> None:
        with self._lock:
            self.next_poll_at[number_id] = now + number_interval_seconds(
                night=night, hot=number_id in self._hot, hot_min=hot_min, idle_max=idle_max)

    def restart(self, number_id: int, now: float, *, night: bool, hot_min: int, idle_max: int) -> None:
        """手动刷新后从当前时刻重新开始计算该号码的后台轮询间隔。"""
        with self._lock:
            self.next_poll_at[number_id] = now + number_interval_seconds(
                night=night, hot=True, hot_min=hot_min, idle_max=idle_max)
            self._hot.add(number_id)

    def clear(self) -> None:
        with self._lock:
            self.next_poll_at.clear()
            self._hot.clear()
