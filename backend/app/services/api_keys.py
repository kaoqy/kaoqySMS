"""站点用户的 API Key：只用于 MCP/只读接口，按用户名下的号码范围授权。"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from ..expiry import as_shanghai, shanghai_now, storage_time
from ..models import ApiKey, Number, User, utcnow

PREFIX = "ksms_"
MIN_LENGTH = 40
MAX_LENGTH = 64
MAX_KEYS = 20
# 使用时间/次数按分钟合并写入，避免每次工具调用都抢一次 SQLite 写锁。
TOUCH_INTERVAL = timedelta(seconds=60)


def generate() -> tuple[str, str]:
    """返回 (明文, SHA-256)。明文只在创建响应中出现一次。"""
    token = PREFIX + secrets.token_urlsafe(32)
    return token, digest(token)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize(token: str | None) -> str | None:
    if not isinstance(token, str):
        return None
    value = token.strip()
    if not value.startswith(PREFIX) or not MIN_LENGTH <= len(value) <= MAX_LENGTH:
        return None
    return value


def mask(key: ApiKey) -> str:
    return f"{key.prefix}…" if key.prefix else f"{PREFIX}…"


def scope_size(key: ApiKey) -> int | None:
    return len(key.number_ids) if isinstance(key.number_ids, list) else None


def scope_numbers(db: Session, key: ApiKey) -> list[Number]:
    query = db.query(Number).filter(Number.owner_user_id == key.user_id)
    if isinstance(key.number_ids, list):
        if not key.number_ids:
            return []
        query = query.filter(Number.id.in_([n for n in key.number_ids if type(n) is int]))
    return query.order_by(Number.id.desc()).all()


def allows(key: ApiKey, number: Number) -> bool:
    if number.owner_user_id != key.user_id:
        return False
    if isinstance(key.number_ids, list):
        return number.id in key.number_ids
    return True


def create(db: Session, *, user: User, name: str, number_ids: list[int] | None,
           expires_at: datetime | None) -> tuple[ApiKey, str]:
    token, hashed = generate()
    key = ApiKey(user_id=user.id, name=name, prefix=token[:12], key_hash=hashed,
                 number_ids=sorted(set(number_ids)) if number_ids is not None else None,
                 expires_at=storage_time(expires_at) if expires_at is not None else None,
                 created_at=utcnow())
    db.add(key)
    db.flush()
    return key, token


def resolve(db: Session, token: str | None) -> tuple[ApiKey, User] | None:
    value = normalize(token)
    if value is None:
        return None
    key = (db.query(ApiKey).filter(ApiKey.key_hash == digest(value),
                                   ApiKey.revoked_at.is_(None)).first())
    if key is None:
        return None
    if key.expires_at is not None and as_shanghai(key.expires_at) <= shanghai_now():
        return None
    user = db.get(User, key.user_id)
    if user is None or user.status != "active":
        return None
    return key, user


def touch(db: Session, key: ApiKey) -> None:
    now = utcnow()
    last = key.last_used_at
    if last is not None and now - last < TOUCH_INTERVAL:
        return
    key.last_used_at = now
    key.request_count = (key.request_count or 0) + 1
    db.commit()


def revoke(key: ApiKey) -> None:
    key.revoked_at = utcnow()


def expire_from_days(days: int | None) -> datetime | None:
    if not days or days <= 0:
        return None
    return shanghai_now() + timedelta(days=min(days, 3650))
