"""NodeLoc OAuth 2.0 / OpenID Connect login.

Only server-side configuration is used.  The browser receives an authorization
code, never a client secret or access token.  Every callback is bound to a
short-lived state row plus PKCE and a nonce.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import re
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import OAuthState, User, utcnow
from . import settings_store

STATE_LIFETIME = 600
_SCOPES = {"openid", "profile", "email", "nodeloc.tier"}
_USERNAME_RE = re.compile(r"[A-Za-z0-9_.-]{3,32}")


class OAuthError(Exception):
    """A deliberately short, non-secret error suitable for a redirect code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class OAuthConfig:
    issuer: str
    client_id: str
    client_secret: str = field(repr=False)
    scopes: str = "openid profile email"
    redirect_uri: str = ""

    @property
    def scope_list(self) -> list[str]:
        return [scope for scope in self.scopes.split() if scope in _SCOPES]

    @property
    def has_email_scope(self) -> bool:
        return "email" in self.scope_list


def normalize_issuer(value: str) -> str:
    text = (value or "").strip().rstrip("/")
    if not text:
        raise ValueError("issuer 不能为空")
    parts = urlsplit(text)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment or parts.path not in ("", "/")):
        raise ValueError("issuer 必须是 HTTPS 站点根地址")
    return text


def normalize_redirect(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    parts = urlsplit(text)
    if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username
            or parts.password or parts.fragment):
        raise ValueError("回调地址必须是完整的 HTTP(S) 地址")
    return text


def normalize_scopes(value: str) -> str:
    scopes = list(dict.fromkeys((value or "").split()))
    if not scopes or "openid" not in scopes or any(scope not in _SCOPES for scope in scopes):
        raise ValueError("scope 必须包含 openid，且只能是 openid/profile/email/nodeloc.tier")
    return " ".join(scopes)


def load_config() -> OAuthConfig | None:
    values = settings_store.all_values(mask=False)
    if not settings_store.get_bool("nodeloc_oauth_enabled", False):
        return None
    try:
        issuer = normalize_issuer(str(values.get("nodeloc_oauth_issuer") or ""))
        redirect = normalize_redirect(str(values.get("nodeloc_oauth_redirect_uri") or ""))
        scopes = normalize_scopes(str(values.get("nodeloc_oauth_scopes") or "openid profile email"))
    except ValueError:
        return None
    client_id = str(values.get("nodeloc_oauth_client_id") or "").strip()
    client_secret = str(values.get("nodeloc_oauth_client_secret") or "").strip()
    if not client_id or not client_secret:
        return None
    return OAuthConfig(issuer, client_id, client_secret, scopes, redirect)


def normalize_public_base(value: str) -> str:
    text = (value or "").strip().rstrip("/")
    if not text:
        return ""
    parts = urlsplit(text)
    if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username
            or parts.password or parts.query or parts.fragment
            or parts.path not in ("", "/")):
        raise ValueError("站点公开地址必须是 http(s) 站点根地址")
    return text


def callback_path() -> str:
    return "/api/site/oauth/nodeloc/callback"


def callback_url(request_base: str) -> str:
    return f"{request_base.rstrip('/')}{callback_path()}"


def effective_callback(request) -> str:
    """当前部署实际会发给 NodeLoc 的回调地址，用于设置页诊断。"""
    explicit = str(settings_store.get("nodeloc_oauth_redirect_uri", "") or "").strip()
    if explicit:
        return explicit
    configured = normalize_public_base(str(settings_store.get("public_base_url", "") or ""))
    return callback_url(configured or request_base(request))


def redirect_uri(config: OAuthConfig, request_base: str) -> str:
    """回调地址优先级：显式配置 > 站点公开地址 > 请求推导。

    反代后 ``request.base_url`` 常是 http://127.0.0.1:8000，与 NodeLoc 应用里登记的
    https 域名不一致；优先使用管理员填写的公开地址即可消除 mismatch。
    """
    if config.redirect_uri:
        return config.redirect_uri
    configured = normalize_public_base(str(settings_store.get("public_base_url", "") or ""))
    return callback_url(configured or request_base)


_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


def _public_domain(hostname: str | None) -> bool:
    """公网域名（排除 localhost、IP 与单标签主机名）。"""
    if not hostname:
        return False
    host = hostname.lower().strip("[]")
    if host in _LOCAL_HOSTS or "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True
    return False


def _first_header(headers, name: str) -> str:
    value = headers.get(name) or ""
    return value.split(",")[0].strip()


def _host_key(value: str) -> str | None:
    """把 host / host:port 归一为可比较的小写键，拒绝路径或凭据。"""
    text = (value or "").strip()
    if not text or len(text) > 255 or any(ch in text for ch in "/\\@ \t\r\n"):
        return None
    return text.lower()


def _origin(value: str) -> tuple[str, str] | None:
    """解析 Origin/Referer 的 scheme+host；只接受 http(s) 根地址。"""
    text = (value or "").strip()
    if not text:
        return None
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username or parts.password):
        return None
    host = _host_key(parts.netloc)
    return (parts.scheme, host) if host else None


def _forwarded(headers) -> tuple[str | None, str | None]:
    """解析 RFC 7239 Forwarded 的第一段（proto/host）。"""
    raw = _first_header(headers, "forwarded")
    if not raw:
        return None, None
    proto = host = None
    for part in raw.split(";"):
        key, _, value = part.partition("=")
        value = value.strip().strip('"')
        if key.strip().lower() == "proto" and value.lower() in ("http", "https"):
            proto = value.lower()
        elif key.strip().lower() == "host":
            host = _host_key(value)
    return proto, host


def _tls_hint(headers) -> bool:
    if _first_header(headers, "x-forwarded-ssl").lower() == "on":
        return True
    if _first_header(headers, "front-end-https").lower() == "on":
        return True
    if _first_header(headers, "x-url-scheme").lower() == "https":
        return True
    visitor = headers.get("cf-visitor") or ""
    return '"scheme":"https"' in visitor.replace(" ", "")


def request_base(request) -> str:
    """还原浏览器看到的站点根地址，供 OAuth 回调使用。

    顺序：同主机的 Origin/Referer（浏览器真实协议）→ Forwarded →
    X-Forwarded-Proto/Host → 代理 TLS 提示 → request.base_url。
    反代若把 X-Forwarded-Proto 写成 http，浏览器 Origin 仍能纠正为 https。
    """
    headers = request.headers
    host = _host_key(_first_header(headers, "host"))
    forwarded_host = _host_key(_first_header(headers, "x-forwarded-host"))
    allowed = {value for value in (host, forwarded_host) if value}

    for name in ("origin", "referer"):
        parsed = _origin(headers.get(name) or "")
        if parsed is None:
            continue
        scheme, origin_host = parsed
        if origin_host in allowed:
            return f"{scheme}://{origin_host}"

    proto, fwd_host = _forwarded(headers)
    if proto and (fwd_host or host):
        return f"{proto}://{fwd_host or host}"

    xproto = _first_header(headers, "x-forwarded-proto").lower()
    if xproto in ("http", "https") and (forwarded_host or host):
        return f"{xproto}://{forwarded_host or host}"

    if _tls_hint(headers) and (forwarded_host or host):
        return f"https://{forwarded_host or host}"

    base = str(request.base_url).rstrip("/")
    parts = urlsplit(base)
    # NodeLoc 登记的回调通常是 https；没有可信头时，公网域名按 HTTPS 生成。
    if (parts.scheme == "http" and _public_domain(parts.hostname)
            and not str(settings_store.get("public_base_url", "") or "").strip()):
        return f"https://{parts.netloc}"
    return base


def _pkce(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def begin(db: Session, config: OAuthConfig, redirect_uri_value: str, next_path: str) -> tuple[str, str, str]:
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    nonce = secrets.token_urlsafe(32)
    now = utcnow()
    db.query(OAuthState).filter(OAuthState.expires_at <= now).delete(synchronize_session=False)
    db.add(OAuthState(state=state, verifier=verifier, nonce=nonce, redirect_uri=redirect_uri_value,
                      next_path=next_path if next_path in ("/me", "/shop") else "/me",
                      created_at=now, expires_at=now + timedelta(seconds=STATE_LIFETIME)))
    db.commit()
    return state, verifier, nonce


def authorization_url(config: OAuthConfig, redirect_uri_value: str, state: str,
                      verifier: str, nonce: str) -> str:
    query = urlencode({
        "client_id": config.client_id,
        "redirect_uri": redirect_uri_value,
        "response_type": "code",
        "scope": config.scopes,
        "state": state,
        "nonce": nonce,
        "code_challenge": _pkce(verifier),
        "code_challenge_method": "S256",
    })
    return f"{config.issuer}/oauth-provider/authorize?{query}"


def consume_state(db: Session, state: str) -> OAuthState | None:
    if not isinstance(state, str) or not 16 <= len(state) <= 64:
        return None
    row = db.get(OAuthState, state)
    if row is None:
        return None
    db.delete(row)
    db.commit()
    if row.expires_at <= utcnow():
        return None
    return row


def _get_json(url: str, *, headers: dict[str, str] | None = None) -> dict:
    try:
        with httpx.Client(timeout=12, follow_redirects=False, trust_env=False) as client:
            response = client.get(url, headers={"Accept": "application/json", **(headers or {})})
    except httpx.HTTPError:
        raise OAuthError("provider_unavailable") from None
    if response.status_code != 200:
        raise OAuthError("provider_unavailable")
    try:
        data = response.json()
    except ValueError:
        raise OAuthError("provider_invalid") from None
    if not isinstance(data, dict):
        raise OAuthError("provider_invalid")
    return data


def _exchange(config: OAuthConfig, code: str, redirect_uri_value: str, verifier: str) -> dict:
    try:
        with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
            response = client.post(
                f"{config.issuer}/oauth-provider/token",
                auth=(config.client_id, config.client_secret),
                data={"grant_type": "authorization_code", "code": code,
                      "redirect_uri": redirect_uri_value, "code_verifier": verifier},
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError:
        raise OAuthError("token_unavailable") from None
    if response.status_code != 200:
        raise OAuthError("token_rejected")
    try:
        data = response.json()
    except ValueError:
        raise OAuthError("token_invalid") from None
    if not isinstance(data, dict) or not data.get("access_token") or not data.get("id_token"):
        raise OAuthError("token_invalid")
    return data


def _verify_id_token(config: OAuthConfig, id_token: str, nonce: str) -> dict:
    try:
        header = jwt.get_unverified_header(id_token)
        if header.get("alg") != "RS256":
            raise OAuthError("id_token_algorithm")
        jwks = _get_json(f"{config.issuer}/.well-known/jwks.json")
        keys = jwks.get("keys")
        if not isinstance(keys, list):
            raise OAuthError("jwks_invalid")
        kid = header.get("kid")
        candidates = [key for key in keys if isinstance(key, dict)
                      and (not kid or key.get("kid") == kid)
                      and key.get("kty") == "RSA" and key.get("alg", "RS256") == "RS256"]
        if not candidates:
            raise OAuthError("jwks_invalid")
        public_key = RSAAlgorithm.from_jwk(json.dumps(candidates[0]))
        claims = jwt.decode(
            id_token, public_key, algorithms=["RS256"], audience=config.client_id,
            issuer=config.issuer, options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except OAuthError:
        raise
    except Exception:
        raise OAuthError("id_token_invalid") from None
    if not isinstance(claims, dict) or not claims.get("sub"):
        raise OAuthError("id_token_invalid")
    if not hmac_compare(claims.get("nonce"), nonce):
        raise OAuthError("nonce_mismatch")
    return claims


def hmac_compare(left: Any, right: Any) -> bool:
    import hmac

    return isinstance(left, str) and isinstance(right, str) and hmac.compare_digest(left, right)


def _profile(claims: dict, userinfo: dict) -> dict:
    sub = str(claims.get("sub") or "")
    info_sub = str(userinfo.get("sub") or "")
    if not sub or (info_sub and info_sub != sub):
        raise OAuthError("subject_mismatch")
    username = userinfo.get("preferred_username") or userinfo.get("username") or claims.get("preferred_username")
    if not isinstance(username, str) or not username.strip():
        username = str(userinfo.get("name") or claims.get("name") or "")
    email = userinfo.get("email") or claims.get("email")
    email_verified = userinfo.get("email_verified", claims.get("email_verified", False)) is True
    avatar = userinfo.get("picture") or userinfo.get("avatar_url") or claims.get("picture")
    return {
        "sub": sub,
        "username": username.strip()[:64],
        "email": email.strip().lower() if isinstance(email, str) and email.strip() else None,
        "email_verified": email_verified,
        "avatar_url": avatar if isinstance(avatar, str) and len(avatar) <= 512 else None,
    }


def exchange_identity(config: OAuthConfig, code: str, redirect_uri_value: str,
                      verifier: str, nonce: str) -> dict:
    token = _exchange(config, code, redirect_uri_value, verifier)
    claims = _verify_id_token(config, str(token["id_token"]), nonce)
    userinfo = _get_json(
        f"{config.issuer}/oauth-provider/userinfo",
        headers={"Authorization": f"Bearer {token['access_token']}"},
    )
    return _profile(claims, userinfo)


def _safe_username(value: str, sub: str) -> str:
    candidate = value.strip().lower()
    if not _USERNAME_RE.fullmatch(candidate):
        digest = hashlib.sha256(sub.encode("utf-8")).hexdigest()[:10]
        candidate = f"nl-{digest}"
    if len(candidate) < 3:
        candidate = f"nl-{candidate}"
    return candidate[:32]


def _unique_username(db: Session, base: str, current_id: int | None = None) -> str:
    candidate = base[:32]
    suffix = 2
    while True:
        found = db.query(User).filter(func.lower(User.username) == candidate.lower()).first()
        if found is None or found.id == current_id:
            return candidate
        tail = f"-{suffix}"
        candidate = f"{base[:32 - len(tail)]}{tail}"
        suffix += 1


def upsert_user(db: Session, config: OAuthConfig, profile: dict) -> tuple[User, bool]:
    issuer, subject = config.issuer, profile["sub"]
    email = profile.get("email") if profile.get("email_verified") else None
    user = db.query(User).filter(User.oauth_issuer == issuer,
                                 User.oauth_subject == subject).first()
    linked = False
    if user is None and email:
        by_email = db.query(User).filter(func.lower(User.email) == email.lower()).first()
        if by_email is not None and not by_email.password_set and (not by_email.oauth_subject
                                     or (by_email.oauth_issuer == issuer
                                         and by_email.oauth_subject == subject)):
            user = by_email
            linked = True
        elif by_email is not None:
            # A different external identity owns this verified address. Do not
            # take over that account; create a separate local identity instead.
            email = None

    if user is None:
        base = _safe_username(profile.get("username") or "", subject)
        user = User(username=_unique_username(db, base), email=email,
                    password_hash="", password_set=False, status="active")
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise OAuthError("identity_conflict") from None
    elif user.oauth_subject and (user.oauth_issuer != issuer or user.oauth_subject != subject):
        raise OAuthError("identity_conflict")

    user.oauth_issuer = issuer
    user.oauth_subject = subject
    user.avatar_url = profile.get("avatar_url") or user.avatar_url
    if email and (not user.email or user.email.lower() == email.lower()):
        user.email = email
    if user.status != "active":
        db.rollback()
        raise OAuthError("account_disabled")
    user.last_login_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise OAuthError("identity_conflict") from None
    return user, linked
