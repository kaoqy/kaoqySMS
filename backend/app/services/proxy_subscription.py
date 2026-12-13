"""Import SOCKS5 endpoints from an admin-supplied subscription document.

The URL is fetched server-side, but only the admin can submit it.  The parser
accepts the common plain-text and base64 forms used by proxy subscriptions;
credentials are encrypted before they reach the database and are never echoed.
"""
from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

import httpx
from sqlalchemy.orm import Session

from ..models import Proxy
from ..security import encrypt
from .proxy_config import ProxyConfigError, validated_host

MAX_BYTES = 512 * 1024
MAX_IMPORTS = 200
_SUB_URL = re.compile(r"^https?://", re.IGNORECASE)


class SubscriptionError(ValueError):
    """Safe to show: never includes credentials or response bodies."""


@dataclass(frozen=True)
class ParsedProxy:
    host: str
    port: int
    username: str | None = None
    password: str | None = None
    name: str = ""


def validate_url(url: str) -> str:
    value = (url or "").strip()
    if len(value) > 2048 or not _SUB_URL.match(value):
        raise SubscriptionError("订阅地址必须是 http(s) 链接")
    parts = urlsplit(value)
    if not parts.hostname or parts.username or parts.password:
        raise SubscriptionError("订阅地址格式不正确")
    return value


def fetch_subscription(url: str) -> str:
    try:
        with httpx.Client(timeout=12, follow_redirects=False, trust_env=False) as client:
            response = client.get(url, headers={
                "Accept": "text/plain, application/octet-stream, */*",
                "User-Agent": "kaoqySMS/0.1.6 proxy-subscription",
            })
    except httpx.HTTPError:
        raise SubscriptionError("无法连接订阅地址") from None
    if 300 <= response.status_code < 400:
        raise SubscriptionError("订阅地址返回了重定向，请填写最终地址")
    if response.status_code != 200:
        raise SubscriptionError("订阅地址返回了非 200 响应")
    body = response.content
    if len(body) > MAX_BYTES:
        raise SubscriptionError("订阅内容过大")
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return body.decode("gb18030")
        except UnicodeDecodeError:
            raise SubscriptionError("订阅内容不是可识别的文本") from None


def _decode_base64(text: str) -> str | None:
    compact = re.sub(r"\s+", "", text)
    if not compact or "://" in compact or len(compact) > MAX_BYTES:
        return None
    if not re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
        return None
    try:
        padded = compact + "=" * (-len(compact) % 4)
        raw = base64.b64decode(padded, altchars=b"-_", validate=False)
        decoded = raw.decode("utf-8-sig")
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return None
    return decoded if "://" in decoded or ":" in decoded else None


def _from_uri(line: str) -> ParsedProxy | None:
    parts = urlsplit(line)
    if parts.scheme.lower() not in ("socks5", "socks5h"):
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if not parts.hostname or port is None:
        return None
    name = unquote(parts.fragment).strip()
    return ParsedProxy(parts.hostname, port,
                       unquote(parts.username) if parts.username is not None else None,
                       unquote(parts.password) if parts.password is not None else None, name)


def _from_colon(line: str) -> ParsedProxy | None:
    if line.startswith("["):
        return None
    parts = line.rsplit(":", 3)
    if len(parts) == 2:
        host, port = parts
        username = password = None
    elif len(parts) == 4:
        host, port, username, password = parts
    elif len(parts) == 3:
        host, port, username = parts
        password = None
    else:
        return None
    try:
        port_value = int(port)
    except ValueError:
        return None
    if not host or not 1 <= port_value <= 65535:
        return None
    return ParsedProxy(host, port_value, username or None, password or None)


def parse_subscription(text: str, *, prefix: str = "") -> list[ParsedProxy]:
    decoded = _decode_base64(text)
    source = decoded if decoded is not None else text
    parsed: list[ParsedProxy] = []
    seen: set[tuple[str, int, str | None]] = set()
    for raw in source.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if "socks5://" in line.lower() or "socks5h://" in line.lower():
            item = _from_uri(line)
        elif "@" in line:
            auth, endpoint = line.rsplit("@", 1)
            if ":" not in auth or ":" not in endpoint:
                continue
            username, password = auth.split(":", 1)
            host, port = endpoint.rsplit(":", 1)
            try:
                item = ParsedProxy(host, int(port), username, password)
            except ValueError:
                item = None
        else:
            item = _from_colon(line)
        if item is None:
            continue
        key = (item.host.lower(), item.port, item.username)
        if key in seen:
            continue
        seen.add(key)
        label = item.name or f"{prefix.strip()} {item.host}:{item.port}".strip()
        parsed.append(ParsedProxy(item.host, item.port, item.username, item.password, label[:80]))
        if len(parsed) >= MAX_IMPORTS:
            break
    return parsed


def import_subscription(db: Session, url: str, *, prefix: str = "") -> dict:
    url = validate_url(url)
    text = fetch_subscription(url)
    items = parse_subscription(text, prefix=prefix)
    if not items:
        raise SubscriptionError("订阅中没有可识别的 SOCKS5 代理")
    existing = {(row.host.lower(), row.port, row.username) for row in db.query(Proxy).all()}
    imported = skipped = invalid = 0
    for item in items:
        key = (item.host.lower(), item.port, item.username)
        if key in existing:
            skipped += 1
            continue
        try:
            host = validated_host("socks5", item.host, item.port, item.username, item.password)
            proxy = Proxy(name=item.name or f"订阅 {host}:{item.port}", scheme="socks5",
                          host=host, port=item.port, username=item.username,
                          password_enc=encrypt(item.password) if item.password else None,
                          status="active", note="从 SOCKS 订阅导入")
            db.add(proxy)
            db.flush()
        except (ProxyConfigError, ValueError):
            invalid += 1
            continue
        existing.add(key)
        imported += 1
    db.commit()
    return {"imported": imported, "skipped": skipped + invalid, "total": len(items)}
