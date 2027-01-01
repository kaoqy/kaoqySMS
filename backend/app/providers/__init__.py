"""上游 Provider 插件包（v0.3.0）。平台层经 registry 访问插件。"""
from .base import (
    DEFAULT_PROVIDER_ID,
    AccountField,
    ApiError,
    ClientContext,
    Provider,
    ProviderClient,
    ProviderDisabledError,
    ProviderMeta,
    RegisterHooks,
    UnknownProviderError,
    UnsupportedCapabilityError,
)
from .registry import (
    ensure_builtins,
    get_provider,
    is_enabled,
    list_providers,
    provider_ids,
    register_provider,
    set_enabled,
    unregister_provider,
)

ensure_builtins()

__all__ = [
    "DEFAULT_PROVIDER_ID", "AccountField", "ApiError", "ClientContext",
    "Provider", "ProviderClient", "ProviderDisabledError", "ProviderMeta",
    "RegisterHooks", "UnknownProviderError", "UnsupportedCapabilityError",
    "ensure_builtins", "get_provider", "is_enabled", "list_providers",
    "provider_ids", "register_provider", "set_enabled", "unregister_provider",
]
