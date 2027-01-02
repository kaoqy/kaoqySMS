"""设置读写：env 为默认值，settings 表覆盖；带进程内缓存。"""
from __future__ import annotations

import threading
from typing import Any

from ..config import settings as env
from ..db import SessionLocal
from ..models import Setting

DEFAULTS: dict[str, Any] = {
    "nodeloc_oauth_enabled": env.nodeloc_oauth_enabled,
    "nodeloc_oauth_issuer": env.nodeloc_oauth_issuer,
    "nodeloc_oauth_client_id": env.nodeloc_oauth_client_id,
    "nodeloc_oauth_client_secret": env.nodeloc_oauth_client_secret,
    "nodeloc_oauth_scopes": env.nodeloc_oauth_scopes,
    "nodeloc_oauth_redirect_uri": env.nodeloc_oauth_redirect_uri,
    "public_base_url": env.public_base_url,
    "cf_turnstile_enabled": env.cf_turnstile_enabled,
    "cf_turnstile_site_key": env.cf_turnstile_site_key,
    "cf_turnstile_secret": env.cf_turnstile_secret,
    "tg_enabled": env.tg_enabled,
    "tg_bot_token": env.tg_bot_token,
    "tg_bot_username": env.tg_bot_username,
    "tg_chat_id": env.tg_chat_id,
    "tg_daily_report": env.tg_daily_report,
    "tg_sms_number_ids": env.tg_sms_number_ids,
    "mail_provider": env.mail_provider,
    "mail_base": env.mail_base,
    "mail_admin_password": env.mail_admin_password,
    "mail_domain": env.mail_domain,
    "sms_poll_min": env.sms_poll_min,
    "sms_poll_max": env.sms_poll_max,
    "public_refresh_interval": env.public_refresh_interval,
    "dial_public_refresh_interval": env.dial_public_refresh_interval,
    "order_poll_interval": env.order_poll_interval,
    "order_poll_timeout": env.order_poll_timeout,
    "keepalive_enabled": env.keepalive_enabled,
    "keepalive_window_start": env.keepalive_window_start,
    "keepalive_window_end": env.keepalive_window_end,
    "public_rate_limit": env.public_rate_limit,
    "site_register_daily_limit": env.site_register_daily_limit,
    "site_register_hourly_limit": env.site_register_hourly_limit,
    "register_default_country": env.kitesim_default_country,
    "register_concurrency": 1,
    "kitesim_pay_method_id": env.kitesim_pay_method_id,
    "kitesim_trial_package_id": env.kitesim_trial_package_id,
    "kitesim_fallback_package_id": env.kitesim_fallback_package_id,
    "kitesim_min_interval_ms": env.kitesim_min_interval_ms,
    "kitesim_max_concurrency": env.kitesim_max_concurrency,
    "mail_admin_header": env.mail_admin_header,
    "mcp_enabled": env.mcp_enabled,
    "mcp_refresh_limit": env.mcp_refresh_limit,
    "mcp_refresh_interval": env.mcp_refresh_interval,
    "site_api_key_limit": env.site_api_key_limit,
    "renewal_reminder_enabled": env.renewal_reminder_enabled,
    # 上游插件启停 {provider_id: bool}，未配置默认启用（providers/registry）。
    "providers_enabled": {},
}

SECRET_KEYS = {"tg_bot_token", "mail_admin_password", "nodeloc_oauth_client_secret",
               "cf_turnstile_secret"}

_lock = threading.Lock()
_cache: dict[str, Any] | None = None


def _load() -> dict[str, Any]:
    global _cache
    cache = _cache
    if cache is not None:      # 快路径：整表替换的只读 dict，读路径不必拿锁
        return cache
    with _lock:
        if _cache is None:
            data = dict(DEFAULTS)
            try:
                with SessionLocal() as db:
                    for row in db.query(Setting).all():
                        if row.key in DEFAULTS and isinstance(row.value, dict) and "v" in row.value:
                            value = row.value["v"]
                            if row.key in SECRET_KEYS and isinstance(value, str) and value.startswith("enc:"):
                                from ..security import decrypt

                                value = decrypt(value[4:])
                            data[row.key] = value
            except Exception:
                pass
            _cache = data
        return _cache


def invalidate() -> None:
    global _cache
    with _lock:
        _cache = None


def get(key: str, default: Any = None) -> Any:
    return _load().get(key, DEFAULTS.get(key, default))


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def get_int(key: str, default: int = 0) -> int:
    return _as_int(get(key, default), default)


def kitesim_throttle_limits() -> tuple[int, int]:
    data = _load()  # 同一次配置快照，不必重建进程内节流器。

    def configured(key: str, fallback: int, minimum: int, ui_max: int) -> int:
        raw = data[key]
        if isinstance(raw, (int, str)) and not isinstance(raw, bool):
            value = _as_int(raw, fallback)
            if minimum <= value <= max(fallback, ui_max):
                return value
        return fallback

    # 默认仍是 env（300 ms、2）；UI 可显式调整，但错误输入不降级限制。
    interval = configured("kitesim_min_interval_ms", max(0, env.kitesim_min_interval_ms), 0, 5000)
    concurrency = configured("kitesim_max_concurrency", max(1, env.kitesim_max_concurrency), 1, 8)
    return interval, concurrency


def get_bool(key: str, default: bool = False) -> bool:
    v = get(key, default)
    if isinstance(v, bool):
        return v
    return str(v).lower() in ("1", "true", "yes", "on")


def all_values(mask: bool = True) -> dict[str, Any]:
    from ..security import mask_secret

    data = dict(_load())
    if mask:
        for k in SECRET_KEYS:
            if data.get(k):
                data[k] = mask_secret(str(data[k]))
    return data


def set_many(values: dict[str, Any]) -> dict[str, Any]:
    allowed = {k: v for k, v in values.items() if k in DEFAULTS}
    skip_secrets = {k for k, v in allowed.items()
                    if k in SECRET_KEYS and (v is None or "*" in str(v))}
    for k in skip_secrets:
        allowed.pop(k, None)
    with SessionLocal() as db:
        for k, v in allowed.items():
            if k in SECRET_KEYS and v:
                from ..security import encrypt

                v = "enc:" + encrypt(v)
            row = db.get(Setting, k)
            if row:
                row.value = {"v": v}
            else:
                db.add(Setting(key=k, value={"v": v}))
        db.commit()
    invalidate()
    return all_values()
