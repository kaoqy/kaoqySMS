"""密码哈希、JWT、字段加密、简单内存限流。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from .config import settings
from .traffic import RateLimiter

_ph = PasswordHasher()
_fernet: Fernet | None = None


def hash_password(raw: str) -> str:
    return _ph.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, raw)
    except (VerifyMismatchError, Exception):
        return False


def _get_fernet() -> Fernet:
    global _fernet
    if _fernet is None:
        key = settings.fernet_key
        if not key:
            # 无配置时从 session_secret 派生一个稳定的 key，避免明文落库
            import base64
            import hashlib

            digest = hashlib.sha256(settings.session_secret.encode()).digest()
            key = base64.urlsafe_b64encode(digest).decode()
        _fernet = Fernet(key.encode() if isinstance(key, str) else key)
    return _fernet


def encrypt(plain: str) -> str:
    if not plain:
        return ""
    return _get_fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except (InvalidToken, Exception):
        return ""


def create_session_token(subject: str, kind: Literal["admin", "user"] = "admin", *,
                         version: int = 0) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.session_days)).timestamp()),
        "iss": settings.app_name,
        "role": kind,
        "ver": version,
    }
    return jwt.encode(payload, settings.session_secret, algorithm="HS256")


def decode_session_token(token: str, kind: Literal["admin", "user"] = "admin") -> dict | None:
    try:
        payload = jwt.decode(token, settings.session_secret, algorithms=["HS256"],
                             issuer=settings.app_name, options={"require": ["sub", "iat", "exp"]})
        # v0.1.3 及之前只签发过管理员会话。无 role 的旧 token 不允许进入站点域。
        role = payload.get("role", "admin")
        if role == kind and isinstance(payload.get("sub"), str):
            return payload
    except (jwt.InvalidTokenError, TypeError, ValueError, OverflowError):
        pass
    return None


def mask_secret(value: str | None, keep: int = 4) -> str:
    if not value:
        return ""
    if len(value) <= keep * 2:
        return "*" * len(value)
    return value[:keep] + "*" * 6 + value[-keep:]


def mask_phone(phone: str, mode: Literal["tail4", "middle"] = "tail4") -> str:
    digits = "".join(c for c in (phone or "") if c.isascii() and c.isdigit())
    if len(digits) < 7:
        return "****"
    if mode == "middle" and len(digits) >= 10:
        return f"+{digits[:4]} **** {digits[-4:]}"
    prefix = digits[:-4]
    if len(digits) == 11 and digits.startswith("1"):
        return f"+1 ({prefix[1:4]}) {prefix[4:]}-****"
    return f"+{prefix}****"


rate_limiter = RateLimiter()
