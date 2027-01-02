"""私有号码的后台短信轮询排期。

公开号码不进入后台队列（访客请求时由 public_feed 在后台刷新）；这里只负责
已分配的私有号码：每个号码独立计时。间隔按 provider 区分：kitesim
25–45 秒（设置可调），Dial 5–15 秒（上游限流宽松，idle 退避也封顶 15 秒）。
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime
from threading import Lock

from .expiry import shanghai_now


def _between(low: int, high: int) -> int:
    low, high = int(low), int(high)
    if high <= low:
        return max(1, low)
    return low + secrets.randbelow(high - low + 1)


@dataclass(frozen=True)
class PollWindows:
    """每个私有号码下一次抓取的间隔区间（秒），各号码独立随机。"""

    min_interval: int = 25
    max_interval: int = 45
    idle_cap_seconds: int = 180

    def seconds(self, at: datetime | None = None, idle_polls: int = 0) -> int:
        base = _between(max(1, self.min_interval), max(1, self.max_interval))
        if idle_polls < 3:
            return base
        # 连续空轮询逐步退避（上限 4 倍/idle_cap），新短信或手动刷新重置 idle。
        factor = min(4, 1 + (idle_polls - 2) // 3)
        return min(self.idle_cap_seconds, base * factor)

    def sweep_seconds(self, at: datetime | None = None) -> int:
        """扫描 tick 间隔：足够覆盖最小间隔，又不过度空转。"""
        return max(5, min(15, max(5, self.min_interval // 3)))


DEFAULT_WINDOWS = PollWindows()


def sms_interval_seconds(at: datetime | None = None) -> int:
    """后台扫描 tick 间隔；密度由设置决定，有 Dial 私有号时收紧到 5 秒。"""
    from .services import settings_store

    windows = windows_from_settings(settings_store.all_values(mask=False))
    tick = windows.sweep_seconds(at or shanghai_now())
    try:
        from .db import SessionLocal
        from .models import Number, NumberStatus

        with SessionLocal() as db:
            has_dial = db.query(Number.id).filter(
                Number.provider == "dial",
                Number.status == NumberStatus.active.value,
                Number.is_public.is_(False),
                Number.owner_user_id.is_not(None)).first()
        if has_dial:
            tick = min(tick, DIAL_WINDOWS.sweep_seconds())
    except Exception:
        pass
    return tick


def windows_from_settings(values: dict | None = None) -> PollWindows:
    if values is None:
        from .services import settings_store
        data = settings_store.all_values(mask=False)
    else:
        data = values

    def number(key: str, fallback: int, low: int, high: int) -> int:
        raw = data.get(key, fallback)
        if isinstance(raw, bool) or not isinstance(raw, (int, str)):
            return fallback
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return fallback
        return value if low <= value <= high else fallback

    low = number("sms_poll_min", 25, 5, 600)
    high = max(low, number("sms_poll_max", 45, low, 900))
    return PollWindows(min_interval=low, max_interval=high)


# Dial 私有号码轮询窗口：5–15 秒，idle 退避不突破 15 秒。
DIAL_WINDOWS = PollWindows(min_interval=5, max_interval=15, idle_cap_seconds=15)


def windows_for_provider(provider_id: str | None,
                         values: dict | None = None) -> PollWindows:
    """按 provider 取轮询窗口；非 Dial 走设置（默认 25–45 秒）。"""
    if str(provider_id or "").strip() == "dial":
        return DIAL_WINDOWS
    return windows_from_settings(values)


def _window_for(windows, number_id: int) -> PollWindows:
    """windows 可为单个 PollWindows、{number_id: PollWindows} 或回调。"""
    if isinstance(windows, PollWindows):
        return windows
    if callable(windows):
        return windows(number_id)
    return windows.get(number_id) or DEFAULT_WINDOWS


class PollPlan:
    """每个号码独立的下一次抓取时间（单调时钟）。

    仅由串行 sweep 使用；前台/MCP 的即时刷新会在别的线程重排同一号码，故加锁。
    windows 参数可按号码区分 provider（dict/回调），旧单窗口调用兼容。
    """

    def __init__(self) -> None:
        self.next_poll_at: dict[int, float] = {}
        self._lock = Lock()

    def due(self, now: float, numbers: dict[int, int], windows,
            at: datetime | None = None) -> list[int]:
        with self._lock:
            for number_id in self.next_poll_at.keys() - numbers.keys():
                del self.next_poll_at[number_id]
            for number_id, idle in numbers.items():
                if number_id not in self.next_poll_at:
                    delay = _window_for(windows, number_id).seconds(idle_polls=idle)
                    self.next_poll_at[number_id] = now + (1 + secrets.randbelow(delay * 1000)) / 1000
            return sorted((n for n, when in self.next_poll_at.items() if when <= now),
                          key=self.next_poll_at.__getitem__)

    def finished(self, number_id: int, now: float, windows,
                 at: datetime | None = None, idle_polls: int = 0) -> None:
        with self._lock:
            self.next_poll_at[number_id] = now + _window_for(
                windows, number_id).seconds(idle_polls=idle_polls)

    def restart(self, number_id: int, now: float, windows,
                at: datetime | None = None) -> None:
        with self._lock:
            self.next_poll_at[number_id] = now + _window_for(
                windows, number_id).seconds()

    def drop(self, number_id: int) -> None:
        with self._lock:
            self.next_poll_at.pop(number_id, None)

    def clear(self) -> None:
        with self._lock:
            self.next_poll_at.clear()
