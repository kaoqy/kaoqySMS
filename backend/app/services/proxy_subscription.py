"""Parse an airport-style proxy subscription into usable SOCKS5/HTTP endpoints.

The URL is fetched server-side and only an admin can submit it.  The parser
accepts the formats commonly returned by subscription providers:

* base64-encoded URI lists (``socks5://``, ``http://``, ``https://``, ``socks://``);
* Clash / mihomo YAML with a ``proxies:`` list;
* plain ``scheme://user:pass@host:port#name`` lines;
* ``host:port[:user:pass]`` lines (defaults to SOCKS5).

Only SOCKS5 and HTTP(S) proxies can be used by the upstream client, so other
protocols (ss/vmess/trojan/hysteria/...) are counted and skipped.  Credentials
are encrypted before they reach the database and are never echoed.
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
from ..security import decrypt, encrypt
from .proxy_config import ProxyConfigError, validated_host

MAX_BYTES = 512 * 1024
MAX_IMPORTS = 200
_SUB_URL = re.compile(r"^https?://", re.IGNORECASE)
_SUPPORTED = {"socks5", "socks5h", "socks", "http", "https"}
# host:port[:user[:password]]；密码可含冒号（user 不可），故 password 段允许冒号。
_COLON_LINE = re.compile(r"^[A-Za-z0-9._-]+:\d{1,5}(?::[^:\s]+(?::\S+)?)?$")
_CLASH_TYPE = {
    "socks5": "socks5", "socks": "socks5", "socks5h": "socks5",
    "http": "http", "https": "https",
}
# 已知但下游（httpx）不支持的协议；URI/Clash 中任何不在支持集内的
# scheme/type 也计入 unsupported，这里只作显式清单便于维护。
_UNSUPPORTED = {"ss", "ssr", "vmess", "vless", "trojan", "hysteria", "hysteria2",
                "tuic", "wireguard", "snell", "anytls", "ssh", "mieru", "juicity",
                "socks4", "socks4a"}


class SubscriptionError(ValueError):
    """Safe to show: never includes credentials or response bodies."""


@dataclass(frozen=True)
class ParsedProxy:
    host: str
    port: int
    username: str | None = None
    password: str | None = None
    name: str = ""
    scheme: str = "socks5"

    @property
    def key(self) -> tuple[str, int, str | None, str | None, str]:
        # 含 password：同 host/port/user 不同密码是不同端点，不能误去重。
        return (self.host.lower(), self.port, self.username, self.password, self.scheme)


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
                "Accept": "text/plain, application/yaml, text/yaml, application/octet-stream, */*",
                "User-Agent": "kaoqySMS/0.3.0 proxy-subscription",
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


def _scheme(value: str) -> str:
    scheme = value.lower()
    if scheme in ("socks", "socks5", "socks5h"):
        return "socks5"
    # https 保留 https（下游 validated_host/http_proxy 均接受），不再降为 http。
    return "https" if scheme == "https" else "http"


def _from_uri(line: str) -> ParsedProxy | None:
    parts = urlsplit(line)
    scheme = parts.scheme.lower()
    if scheme not in _SUPPORTED:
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
                       unquote(parts.password) if parts.password is not None else None,
                       name, _scheme(scheme))


def _from_colon(line: str) -> ParsedProxy | None:
    if line.startswith("["):
        return None
    # 只切前 3 个冒号：host:port:user:pa:ss 的密码段保留其余冒号。
    parts = line.split(":", 3)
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


def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _flow_map(text: str) -> dict[str, str]:
    """Parse a limited Clash flow mapping ``{name: a, type: socks5, port: 1080}``."""
    text = text.strip().lstrip("{").rstrip("}")
    values: dict[str, str] = {}
    key = ""
    buf = ""
    quote = ""
    for char in text:
        if quote:
            buf += char
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            buf += char
        elif char == ":" and not key:
            key = _scalar(buf)
            buf = ""
        elif char == ",":
            if key:
                values[key] = _scalar(buf)
            key, buf = "", ""
        else:
            buf += char
    if key:
        values[key] = _scalar(buf)
    return values


_PROXIES_KEY = re.compile(r"""^["']?proxies["']?\s*:(.*)$""")


def _flow_list_entries(text: str) -> list[dict[str, str]]:
    """Parse an inline ``proxies: [{...}, {...}]`` flow sequence (best effort)."""
    entries: list[dict[str, str]] = []
    depth = 0
    quote = ""
    buf = ""
    for char in text:
        if quote:
            buf += char
            if char == quote:
                quote = ""
            continue
        if char in "\"'":
            quote = char
            buf += char
        elif char == "{":
            depth += 1
            buf += char
        elif char == "}":
            depth -= 1
            buf += char
            if depth == 0 and buf.strip():
                entries.append(_flow_map(buf))
                buf = ""
        elif depth:
            buf += char
    return entries


def _clash_proxies(text: str) -> list[dict[str, str]]:
    """Minimal parser for the top-level ``proxies:`` list in Clash/mihomo configs.

    Only a root-level ``proxies:`` key counts: the root indent is the minimum
    indent of any content line, so a nested ``proxies:`` under
    ``proxy-groups:`` (which commonly appears *before* the real block) is
    ignored instead of being mistaken for the block start.  The top-level
    block is found wherever it sits in the document.
    """
    lines = text.lstrip("\ufeff").splitlines()
    indents = []
    for raw in lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and stripped not in ("---", "..."):
            indents.append(len(raw) - len(raw.lstrip()))
    if not indents:
        return []
    root_indent = min(indents)

    entries: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    in_proxies = False
    item_indent: int | None = None

    def flush() -> None:
        nonlocal current
        if current:
            entries.append(current)
        current = None

    for raw in lines:
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped in ("---", "..."):
            continue
        indent = len(line) - len(line.lstrip())
        if not in_proxies:
            match = _PROXIES_KEY.match(stripped) if indent == root_indent else None
            if match:
                remainder = match.group(1).strip()
                if remainder.startswith("["):
                    # Inline flow sequence on the key line itself.
                    entries.extend(_flow_list_entries(remainder))
                    continue
                if remainder and not remainder.startswith("#"):
                    continue  # scalar value: no block follows
                in_proxies = True
                item_indent = None
            continue
        if indent <= root_indent and not stripped.startswith("-"):
            # Another root-level key ends the proxies block; keep scanning so
            # a later top-level block is still found, nested ones stay ignored.
            flush()
            in_proxies = False
            match = _PROXIES_KEY.match(stripped) if indent == root_indent else None
            if match and not match.group(1).strip():
                in_proxies = True
                item_indent = None
            continue
        if stripped.startswith("-") and (item_indent is None or indent <= item_indent):
            if item_indent is None:
                item_indent = indent
            flush()
            current = {}
            remainder = stripped[1:].strip()
            if remainder.startswith("{"):
                current.update(_flow_map(remainder))
                flush()
                continue
            if ":" in remainder:
                key, value = remainder.split(":", 1)
                current[_scalar(key).lower()] = _scalar(value)
            continue
        if current is not None and ":" in stripped:
            key, value = stripped.split(":", 1)
            current[_scalar(key).lower()] = _scalar(value)
    flush()
    return entries


def _from_clash(entry: dict[str, str]) -> ParsedProxy | None:
    kind = (entry.get("type") or "").strip().lower()
    scheme = _CLASH_TYPE.get(kind)
    if scheme is None:
        return None
    host = (entry.get("server") or "").strip()
    port_text = (entry.get("port") or "").strip()
    if not host or not port_text.isdigit():
        return None
    port = int(port_text)
    if not 1 <= port <= 65535:
        return None
    if scheme == "http" and (entry.get("tls") or "").strip().lower() in (
            "true", "yes", "1", "on"):
        # Clash ``type: http`` + ``tls: true`` 是 HTTPS 代理，不能降为 http。
        scheme = "https"
    return ParsedProxy(host, port,
                       (entry.get("username") or "").strip() or None,
                       (entry.get("password") or "").strip() or None,
                       (entry.get("name") or "").strip(), scheme)


def parse_subscription_detail(text: str, *, prefix: str = "") -> tuple[list[ParsedProxy], int]:
    """返回 (可用代理, 明确跳过的非 SOCKS/HTTP 线路数)。"""
    # BOM 必须先剥：否则首行 URI 的 scheme 匹配失败被整行丢弃，
    # base64 探测也会因 BOM 字符不在字母表内而失败。
    text = (text or "").lstrip("\ufeff")
    decoded = _decode_base64(text)
    source = (decoded if decoded is not None else text).lstrip("\ufeff")
    parsed: list[ParsedProxy] = []
    seen: set[tuple[str, int, str | None, str | None, str]] = set()
    unsupported = 0

    def add(item: ParsedProxy | None) -> None:
        if item is None:
            return
        if item.key in seen:
            return
        seen.add(item.key)
        label = item.name or f"{prefix.strip()} {item.host}:{item.port}".strip()
        parsed.append(ParsedProxy(item.host, item.port, item.username, item.password,
                                  label[:80], item.scheme))

    for entry in _clash_proxies(source):
        kind = (entry.get("type") or "").strip().lower()
        if kind and kind not in _CLASH_TYPE:
            # ss/vmess/socks4 等不支持的 type 计入 unsupported，不静默丢弃。
            unsupported += 1
            continue
        add(_from_clash(entry))

    for raw in source.splitlines():
        line = raw.strip().lstrip("\ufeff").strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        if re.match(r"^[a-z0-9+.-]+://", line, re.IGNORECASE):
            scheme = line.split("://", 1)[0].lower()
            if scheme not in _SUPPORTED:
                # socks4/socks4a/ss/vmess/... 等未知或不支持 scheme 计入 unsupported。
                unsupported += 1
                continue
            add(_from_uri(line))
        elif "@" in line and " " not in line:
            auth, endpoint = line.rsplit("@", 1)
            if ":" not in auth or ":" not in endpoint:
                continue
            username, password = auth.split(":", 1)
            host, port = endpoint.rsplit(":", 1)
            try:
                add(ParsedProxy(host, int(port), username, password))
            except ValueError:
                continue
        elif _COLON_LINE.match(line):
            add(_from_colon(line))
        if len(parsed) >= MAX_IMPORTS:
            break
    return parsed[:MAX_IMPORTS], unsupported


def parse_subscription(text: str, *, prefix: str = "") -> list[ParsedProxy]:
    return parse_subscription_detail(text, prefix=prefix)[0]


def import_subscription(db: Session, url: str, *, prefix: str = "") -> dict:
    url = validate_url(url)
    text = fetch_subscription(url)
    items, unsupported = parse_subscription_detail(text, prefix=prefix)
    if not items:
        raise SubscriptionError("订阅中没有可用的 SOCKS5 或 HTTP 代理")
    # 去重 key 含 password。库里存的是密文，故在服务端解密后比对明文 key
    # （只进内存集合，绝不回显/落日志）；解密失败的行用唯一哨兵，永不误判
    # 为已存在。取舍：订阅里密码轮换会新增一条代理行、旧行保留待管理员清理，
    # 而不是静默跳过新密码或覆盖旧凭据。
    existing: set[tuple] = set()
    for row in db.query(Proxy).all():
        if row.password_enc:
            password = decrypt(row.password_enc) or object()
        else:
            password = None
        existing.add((row.host.lower(), row.port, row.username, password, row.scheme))
    imported = skipped = invalid = 0
    for item in items:
        if item.key in existing:
            skipped += 1
            continue
        try:
            host = validated_host(item.scheme, item.host, item.port, item.username, item.password)
            proxy = Proxy(name=item.name or f"订阅 {host}:{item.port}", scheme=item.scheme,
                          host=host, port=item.port, username=item.username,
                          password_enc=encrypt(item.password) if item.password else None,
                          status="active",
                          note=f"从订阅导入 · {item.scheme.upper()}")
            db.add(proxy)
            db.flush()
        except (ProxyConfigError, ValueError):
            invalid += 1
            continue
        existing.add(item.key)
        imported += 1
    db.commit()
    return {"imported": imported, "skipped": skipped + invalid + unsupported,
            "total": len(items) + unsupported, "unsupported": unsupported,
            "socks5": sum(1 for i in items if i.scheme == "socks5"),
            "http": sum(1 for i in items if i.scheme == "http"),
            "https": sum(1 for i in items if i.scheme == "https")}
