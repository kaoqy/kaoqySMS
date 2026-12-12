"""号码服务期及订单支付截止。兼容数据库中已有的上海裸时间，不迁移数据。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    SHANGHAI = ZoneInfo("Asia/Shanghai")
except ZoneInfoNotFoundError:  # 没有系统 tzdata 时，现代上海时间固定为 UTC+8。
    SHANGHAI = timezone(timedelta(hours=8))

SECOND = timedelta(seconds=1)
DAY = timedelta(days=1)


def shanghai_now() -> datetime:
    return datetime.now(SHANGHAI)


def as_shanghai(value: datetime) -> datetime:
    if value.utcoffset() is None:
        return value.replace(tzinfo=SHANGHAI)
    return value.astimezone(SHANGHAI)


def storage_time(value: datetime) -> datetime:
    return as_shanghai(value).replace(tzinfo=None)


def expiry_iso(value: datetime | None) -> str | None:
    return as_shanghai(value).isoformat() if value is not None else None


def parse_upstream_time(value: object) -> datetime | None:
    """接受上游的上海裸时间和带偏移的 ISO 时间，存入库前转为上海裸时间。"""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) < 16 or text[10] not in ("T", " "):
        return None  # 不把日期、数字或空值猜成某时刻
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"  # 兼容 Python 3.10 的 fromisoformat
    try:
        return storage_time(datetime.fromisoformat(text))
    except (ValueError, OverflowError):
        return None


def service_expiry(record: dict) -> datetime | None:
    """仅用于已付订单；服务期专用字段优先，兼容实测的 expireTime。"""
    payment_deadline = parse_upstream_time(record.get("orderExpireTime"))
    for key in ("serviceExpireTime", "expireTime"):
        candidate = parse_upstream_time(record.get(key))
        if candidate is not None and candidate != payment_deadline:
            return candidate
    return None


def _remaining(value: datetime, now: datetime) -> timedelta:
    return as_shanghai(value).astimezone(timezone.utc) - as_shanghai(now).astimezone(timezone.utc)


def is_expired(value: datetime | None, now: datetime) -> bool:
    return value is not None and _remaining(value, now) <= timedelta(0)


def expiry_fields(value: datetime | None, now: datetime) -> dict:
    delta = _remaining(value, now) if value is not None else None
    return {
        "expire_at": expiry_iso(value),
        "remaining_seconds": delta // SECOND if delta is not None else None,
        "days_left": delta // DAY if delta is not None else None,
        "expired": delta is not None and delta <= timedelta(0),
        "expiring_soon": delta is not None and timedelta(0) < delta <= 7 * DAY,
    }
