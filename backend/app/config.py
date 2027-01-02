"""全局配置：env 作为默认值，DB settings 表可覆盖（见 services/settings_store.py）。"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from . import __version__


def _default_data_dir() -> str:
    return os.environ.get("DATA_DIR") or str(Path(__file__).resolve().parent.parent / "data")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_name: str = "kaoqySMS"
    app_version: str = __version__
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"
    tz: str = "Asia/Shanghai"
    data_dir: str = ""
    database_url: str = ""
    allowed_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    # security
    session_secret: str = "dev-only-change-me-32bytes-minimum"
    fernet_key: str = ""
    cookie_secure: bool = False
    session_days: int = 7
    admin_username: str = "admin"
    setup_token: str = ""  # 设置后 /setup 必须带 X-Setup-Token，防未初始化实例被抢占
    admin_password: str = "admin12345"
    public_rate_limit: int = 6
    site_register_daily_limit: int = 0
    site_register_hourly_limit: int = 0

    # temp mail
    mail_provider: str = "cf_admin_api"
    mail_base: str = "https://temp-mail.api.kaoqy.me"
    mail_admin_password: str = ""
    mail_admin_header: str = "x-admin-auth"
    mail_domain: str = "kaoqy.me"
    mail_static_pool: str = ""

    # kitesim upstream
    kitesim_base: str = "https://api.kitesim.co"
    kitesim_origin: str = "https://h5.kitesim.co"
    kitesim_default_country: str = "CA"
    kitesim_trial_package_id: str = "1958014808238002177"
    kitesim_fallback_package_id: str = "1958014854161436673"
    kitesim_pay_method_id: int = 2
    kitesim_min_interval_ms: int = 300
    kitesim_max_concurrency: int = 2

    # dial upstream (getdial.ai)
    dial_base: str = "https://api.getdial.ai"
    dial_public_refresh_interval: int = 10

    # polling / keepalive
    sms_poll_min: int = 25
    sms_poll_max: int = 45
    public_refresh_interval: int = 40
    order_poll_interval: int = 10
    order_poll_timeout: int = 1800
    keepalive_enabled: bool = True
    keepalive_window_start: str = "02:00"
    keepalive_window_end: str = "06:00"

    # MCP / user API keys
    mcp_enabled: bool = True
    mcp_refresh_limit: int = 6
    mcp_refresh_interval: int = 10
    site_api_key_limit: int = 10

    # 上游真实续费提醒
    renewal_reminder_enabled: bool = True

    # Cloudflare Turnstile（人机验证）
    cf_turnstile_enabled: bool = False
    cf_turnstile_site_key: str = ""
    cf_turnstile_secret: str = ""

    # NodeLoc OAuth2 / OpenID Connect
    nodeloc_oauth_enabled: bool = False
    nodeloc_oauth_issuer: str = "https://www.nodeloc.com"
    nodeloc_oauth_client_id: str = ""
    nodeloc_oauth_client_secret: str = ""
    nodeloc_oauth_scopes: str = "openid profile email"
    nodeloc_oauth_redirect_uri: str = ""
    public_base_url: str = ""

    # telegram
    tg_enabled: bool = False
    tg_bot_token: str = ""
    tg_bot_username: str = ""
    tg_chat_id: str = ""
    tg_daily_report: bool = False
    tg_sms_number_ids: list[int] = []

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir) if self.data_dir else Path(_default_data_dir())
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return "sqlite:///" + str(self.data_path / "kaoqysms.db")

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
