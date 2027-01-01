"""Cloudflare Turnstile（人机验证）服务端校验。"""
from __future__ import annotations

import logging

import httpx

from . import settings_store

log = logging.getLogger("kaoqysms.turnstile")
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def enabled() -> bool:
    return settings_store.get_bool("cf_turnstile_enabled", False)


def public_config() -> dict:
    on = enabled()
    return {"enabled": on, "site_key": str(settings_store.get("cf_turnstile_site_key", "") or "") if on else ""}


def verify(token: str | None, remote_ip: str | None = None) -> tuple[bool, str]:
    """返回 (通过?, 错误信息)。未启用时直接通过。"""
    if not enabled():
        return True, ""
    secret = str(settings_store.get("cf_turnstile_secret", "") or "").strip()
    if not secret:
        return False, "站点已启用 Turnstile 人机验证，但管理员尚未配置 Secret Key"
    value = (token or "").strip()
    if not value or len(value) > 2048:
        return False, "请先完成人机验证"
    try:
        with httpx.Client(timeout=8, follow_redirects=False, trust_env=False) as client:
            response = client.post(VERIFY_URL, data={
                "secret": secret, "response": value,
                **({"remoteip": remote_ip} if remote_ip else {}),
            })
        body = response.json() if response.status_code == 200 else {}
        if isinstance(body, dict) and body.get("success") is True:
            return True, ""
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.warning("Turnstile 校验请求失败 (%s)", type(exc).__name__)
        return False, "人机验证服务暂时不可用，请稍后重试"
    return False, "人机验证未通过，请重试"
