"""Provider 注册表：内置插件注册、启停配置（settings 表）、未知插件报错。

启停状态存 settings 键 ``providers_enabled``（{provider_id: bool}），
未配置的插件默认启用。停用语义：不能新增账号/自动注册/选号新购/续费下单；
已有账号的登录、保活、短信轮询、支付确认、同步不受影响，避免数据 stranded。
"""
from __future__ import annotations

import logging
import threading

from .base import Provider, ProviderDisabledError, UnknownProviderError

log = logging.getLogger("kaoqysms.providers")

_lock = threading.Lock()
_providers: dict[str, Provider] = {}
_builtins_ready = False


def register_provider(provider: Provider, *, replace: bool = False) -> Provider:
    with _lock:
        if provider.id in _providers and not replace:
            raise ValueError(f"provider 已注册：{provider.id}")
        _providers[provider.id] = provider
    return provider


def unregister_provider(provider_id: str) -> None:
    """仅供测试/开发卸载插件；内置插件下次 ensure_builtins 会重新注册。"""
    with _lock:
        _providers.pop(provider_id, None)


def ensure_builtins() -> None:
    global _builtins_ready
    if _builtins_ready and {"kitesim", "dial"} <= set(_providers):
        return
    with _lock:
        if "kitesim" not in _providers:
            from .kitesim.provider import KitesimProvider

            _providers["kitesim"] = KitesimProvider()
        if "dial" not in _providers:
            from .dial.provider import DialProvider

            _providers["dial"] = DialProvider()
        _builtins_ready = True


def _enabled_map() -> dict:
    try:
        from ..services import settings_store

        value = settings_store.get("providers_enabled", {})
    except Exception:
        log.warning("读取 providers_enabled 失败，暂按全部启用处理")
        return {}
    return value if isinstance(value, dict) else {}


def is_enabled(provider_id: str) -> bool:
    return _enabled_map().get(str(provider_id or "").strip(), True) is not False


_set_lock = threading.Lock()


def set_enabled(provider_id: str, enabled: bool) -> bool:
    provider = get_provider(provider_id)  # 未知插件先报错，不写脏配置
    from ..services import settings_store

    with _set_lock:
        values = dict(_enabled_map())
        values[provider.id] = bool(enabled)
        settings_store.set_many({"providers_enabled": values})
    log.info("provider %s 已%s", provider.id, "启用" if enabled else "停用")
    return bool(enabled)



def get_provider(provider_id: str | None, *, require_enabled: bool = False) -> Provider:
    ensure_builtins()
    pid = str(provider_id or "").strip()
    provider = _providers.get(pid)
    if provider is None:
        raise UnknownProviderError(pid or "(empty)")
    if require_enabled and not is_enabled(pid):
        raise ProviderDisabledError(pid)
    return provider


def list_providers() -> list[Provider]:
    ensure_builtins()
    return [_providers[pid] for pid in sorted(_providers)]


def provider_ids() -> list[str]:
    return [p.id for p in list_providers()]
