"""Validate admin-managed SOCKS endpoints and prepare credentials for HTTPX."""
from __future__ import annotations

import ipaddress
import re

import httpx

from ..models import Proxy
from ..security import decrypt

PROXY_SCHEMES = {"socks5", "http", "https"}
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE | re.ASCII)


class ProxyConfigError(ValueError):
    """Safe to display: messages must never include inputs or decrypted credentials."""


def normalize_host(host: str) -> str:
    error = "代理主机须为域名或 IP 地址，不含协议、端口或路径"
    if not isinstance(host, str) or not host or not host.isascii() or any(c.isspace() for c in host):
        raise ProxyConfigError(error)
    # An IPv6 literal can be entered bracketed or bare; scopes/zone IDs are not supported.
    if "%" in host:
        raise ProxyConfigError(error)
    if ":" in host:
        try:
            address = host[1:-1] if host.startswith("[") and host.endswith("]") else host
            return str(ipaddress.IPv6Address(address))
        except ValueError:
            raise ProxyConfigError(error) from None
    try:
        return str(ipaddress.IPv4Address(host))
    except ValueError:
        hostname = host.removesuffix(".")
        if (len(hostname) > 253 or all(c in "0123456789." for c in hostname)
                or any(not _HOST_LABEL.fullmatch(label) for label in hostname.split("."))):
            raise ProxyConfigError(error) from None
        return host.lower()


def _valid_credential(value: str) -> bool:
    if (not isinstance(value, str) or not 1 <= len(value) <= 255
            or not value.strip() or not value.isprintable()):
        return False
    # SOCKS5 username/password lengths are single bytes, not character counts.
    return len(value.encode("utf-8")) <= 255


def validated_host(scheme: str, host: str, port: int,
                   username: str | None, password: str | None) -> str:
    if scheme not in PROXY_SCHEMES:
        raise ProxyConfigError("只支持 SOCKS5 或 HTTP(S) 代理")
    normalized = normalize_host(host)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ProxyConfigError("代理端口须为 1–65535 之间的整数")
    if username is not None or password is not None:
        if username is None or password is None:
            raise ProxyConfigError("代理用户名和密码须同时设置或清除")
        if not _valid_credential(username) or not _valid_credential(password):
            raise ProxyConfigError("代理用户名和密码须为 1–255 字节的可打印非空文本")
    return normalized


def stored_password(proxy: Proxy) -> str | None:
    if proxy.password_enc is None:
        return None
    password = decrypt(proxy.password_enc)
    if not password:
        raise ProxyConfigError("无法解密代理密码，请重新设置凭据")
    return password


def http_proxy(proxy: Proxy) -> httpx.Proxy:
    if proxy.status != "active":
        raise ProxyConfigError("代理已停用，请启用、改绑或解除绑定")
    password = stored_password(proxy)
    host = validated_host(proxy.scheme, proxy.host, proxy.port, proxy.username, password)
    authority = f"[{host}]" if ":" in host else host
    # Keep credentials out of URLs, including in failures and HTTP request logs.
    auth = (proxy.username, password) if proxy.username is not None and password is not None else None
    scheme = proxy.scheme if proxy.scheme in PROXY_SCHEMES else "socks5"
    try:
        return httpx.Proxy(f"{scheme}://{authority}:{proxy.port}", auth=auth)
    except (ValueError, httpx.InvalidURL):
        raise ProxyConfigError("代理地址无效，请检查主机和端口") from None
