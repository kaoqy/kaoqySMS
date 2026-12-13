"""站点使用期（按月计费）与上游 KiteSim 服务期是两条独立的时间轴。

- ``Number.expire_at``：上游号码真实到期时间，只给管理员看，前台接口永远不会返回。
- ``Number.user_expire_at``：站点用户在前台兑换/续期得到的按计费时长计算的使用期。

用户前台只展示后者；实际可售库存仍按前者筛选（上游剩余大于 30 天）。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from ..expiry import as_shanghai, expiry_fields, shanghai_now, storage_time
from ..models import Number

# 兑换码没有指定时长时的默认月付时长。
DEFAULT_DAYS = 30
# 前台可兑换库存：上游真实剩余必须大于这个天数。
POOL_MIN_DAYS = 30
# 上游即将到期（管理员需要提前处理）的预警窗口。
UPSTREAM_WARN_DAYS = 7


def validity(number: Number, now: datetime | None = None) -> dict:
    """前台可见的有效期字段，来源只能是用户使用期。"""
    return expiry_fields(number.user_expire_at, now or shanghai_now())


def is_active(number: Number, now: datetime | None = None) -> bool:
    return not validity(number, now)["expired"]


def extend(number: Number, days: int, now: datetime | None = None) -> datetime:
    """从「当前时间」和「现有使用期」中较晚者开始累加，返回新的裸上海时间。"""
    now = now or shanghai_now()
    days = max(1, int(days))
    base = as_shanghai(now)
    if number.user_expire_at is not None:
        current = as_shanghai(number.user_expire_at)
        if current > base:
            base = current
    number.user_expire_at = storage_time(base + timedelta(days=days))
    return number.user_expire_at


def set_expiry(number: Number, value: datetime | None) -> None:
    number.user_expire_at = storage_time(value) if value is not None else None


def upstream_status(number: Number, now: datetime | None = None) -> str:
    """管理员角度的上游服务状态，不返回具体时间给前台。"""
    status = number.effective_status(now or shanghai_now())
    return "active" if status == "active" else status


def service_state(number: Number, now: datetime | None = None) -> str:
    """给前台展示的服务状态，只给 ok/ended，不泄露上游剩余时间。"""
    now = now or shanghai_now()
    return "ok" if number.effective_status(now) == "active" else "ended"


def needs_upstream_renewal(number: Number, now: datetime | None = None) -> bool:
    """用户已付的使用期超过上游真实服务期：管理员必须去上游真实续费。"""
    if number.owner_user_id is None or number.user_expire_at is None:
        return False
    if number.expire_at is None:
        return False
    now = now or shanghai_now()
    user_end = as_shanghai(number.user_expire_at)
    upstream_end = as_shanghai(number.expire_at)
    return user_end > upstream_end or upstream_end <= now


def upstream_expiring(number: Number, now: datetime | None = None) -> bool:
    """上游服务期在预警窗口内（或已结束），用于管理员提前续费。"""
    if number.expire_at is None:
        return False
    remaining = as_shanghai(number.expire_at) - as_shanghai(now or shanghai_now())
    return remaining <= timedelta(days=UPSTREAM_WARN_DAYS)


def admin_fields(number: Number, now: datetime | None = None) -> dict:
    """管理员接口附加的双时间轴信息；不改变原有 expire_at 字段语义。"""
    now = now or shanghai_now()
    user_validity = validity(number, now)
    return {
        "user_expire_at": user_validity["expire_at"],
        "user_days_left": user_validity["days_left"],
        "user_remaining_seconds": user_validity["remaining_seconds"],
        "user_expired": user_validity["expired"],
        "needs_upstream_renewal": needs_upstream_renewal(number, now),
        "upstream_expiring": upstream_expiring(number, now),
        "service_state": service_state(number, now),
        "entitlement_configured": number.user_expire_at is not None,
    }
