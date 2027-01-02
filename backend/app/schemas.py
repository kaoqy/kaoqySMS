"""pydantic I/O 模型。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field, field_validator

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    ok: bool = True
    data: T | None = None


class ErrBody(BaseModel):
    code: str
    message: str


class ErrEnvelope(BaseModel):
    ok: bool = False
    error: ErrBody


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class PasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8, max_length=128)


class SiteLoginIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    turnstile_token: str | None = Field(default=None, max_length=2048)


class SiteRegisterIn(SiteLoginIn):
    email: str | None = Field(default=None, max_length=255)
    turnstile_token: str | None = Field(default=None, max_length=2048)


class SitePasswordIn(BaseModel):
    old_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class CompletePasswordIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class RedeemIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    number_id: str | int


class NumberRenewIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    number_ids: list[int] | None = Field(default=None, max_length=200)
    expires_in_days: int | None = Field(default=None, ge=0, le=3650)


class ApiKeyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=48)
    number_ids: list[int] | None = Field(default=None, max_length=200)


class RedeemCreateIn(BaseModel):
    count: int = Field(default=1, ge=1, le=50)
    package_id: str | None = Field(default=None, max_length=64)
    duration_days: int = Field(default=30, ge=1, le=3650)
    max_uses: int = Field(default=1, ge=1, le=1000)
    expires_at: str | None = Field(default=None, max_length=48)
    note: str | None = Field(default=None, max_length=500)


class RedeemPatchIn(BaseModel):
    disabled: bool | None = None
    max_uses: int | None = Field(default=None, ge=1, le=1000)
    expires_at: str | None = Field(default=None, max_length=48)


class TelegramBindIn(BaseModel):
    chat_id: str = Field(pattern=r"^[1-9][0-9]{0,15}$")


class TelegramVerifyIn(BaseModel):
    code: str = Field(pattern=r"^[0-9]{8}$", repr=False)


class RegisterIn(BaseModel):
    count: int = Field(default=1, ge=1, le=5)
    password: str | None = Field(default=None, max_length=64)
    invite: str = ""
    country: str | None = None
    proxy_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    # v0.3.0 插件化：provider 插件 id；proxy_mode none|specified|random
    # （省略时 proxy_id 有值=specified、无值=none，保持旧行为）；
    # fields 为插件声明的额外账号字段。
    provider: str = Field(default="kitesim", min_length=1, max_length=32)
    proxy_mode: str | None = Field(default=None, pattern="^(none|specified|random)$")
    fields: dict[str, Any] | None = None


class AccountCreate(BaseModel):
    """手动添加已有账号（不走自动注册）。密码是否必填由插件声明决定
    （KiteSim 必填，Dial 用 fields.api_key）。"""
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(default="", max_length=128)
    note: str | None = None
    country: str | None = None
    try_login: bool = True
    proxy_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    provider: str = Field(default="kitesim", min_length=1, max_length=32)
    proxy_mode: str | None = Field(default=None, pattern="^(none|specified|random)$")
    fields: dict[str, Any] | None = None


class AccountAddIn(BaseModel):
    """统一添加账号（v0.3.0）：provider + mode(auto|manual) + 代理选择。

    manual 用 email/password/note/try_login；auto 用 count/password(可空)/
    invite/country。fields 承载插件声明的额外字段（与顶层同名字段合并，
    顶层优先）。proxy_mode: none=直连，specified=用 proxy_id，
    random=从启用代理池随机抽取（auto 多账号时每账号独立抽取）。
    """
    provider: str = Field(default="kitesim", min_length=1, max_length=32)
    mode: str = Field(pattern="^(auto|manual)$")
    email: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, max_length=255)
    note: str | None = None
    country: str | None = None
    invite: str = ""
    count: int = Field(default=1, ge=1, le=5)
    try_login: bool = True
    proxy_id: int | None = Field(default=None, ge=1, le=2**63 - 1)
    proxy_mode: str | None = Field(default=None, pattern="^(none|specified|random)$")
    fields: dict[str, Any] | None = None


class ProviderPatchIn(BaseModel):
    enabled: bool


class DialRegisterStartIn(BaseModel):
    """Dial guided 注册第一步：邮箱 (+ 可选 coupon)。"""
    email: str = Field(min_length=3, max_length=255)
    coupon: str | None = Field(default=None, max_length=128, repr=False)


class DialVerifyEmailIn(BaseModel):
    account_id: int = Field(ge=1, le=2**63 - 1)
    code: str = Field(min_length=1, max_length=32, repr=False)


class DialRegisterNumberIn(BaseModel):
    account_id: int = Field(ge=1, le=2**63 - 1)
    phone_number: str = Field(min_length=5, max_length=32)


class DialVerifyNumberIn(BaseModel):
    account_id: int = Field(ge=1, le=2**63 - 1)
    code: str = Field(min_length=1, max_length=32, repr=False)


class SmsSendIn(BaseModel):
    """管理员经上游号码发送短信（Dial，配额每账号 50 条）。"""
    to: str = Field(min_length=5, max_length=32)
    content: str = Field(min_length=1, max_length=1000)


class AccountPatch(BaseModel):
    status: str | None = None
    note: str | None = None


class OrderIn(BaseModel):
    account_id: int
    # US/AU 上游随机分配，可省略/传空；CA 等选号国必须传具体号码，
    # 缺失时由下单服务明确报错（422），见 services/order.create_order。
    phone_number: str = ""
    country: str = "CA"
    package_id: str | None = None
    pay_method_id: int = 2

    @field_validator("phone_number", mode="before")
    @classmethod
    def _normalize_phone(cls, value):
        return "" if value is None else str(value).strip()

    @field_validator("country", mode="before")
    @classmethod
    def _normalize_country(cls, value):
        # 与选号接口一致：大写规范化 + 2 字母校验，避免 "ca"/"CA " 直达上游。
        if value is None:
            return "CA"
        code = str(value).strip().upper()
        if len(code) != 2 or not code.isalpha() or not code.isascii():
            raise ValueError("country 须为 2 个字母的国家码，如 CA、US、AU")
        return code


class RenewIn(BaseModel):
    package_id: str = Field(min_length=1, max_length=64)
    pay_method_id: int | None = None


class NumberPatch(BaseModel):
    is_public: bool | None = None
    label: str | None = None


class EntitlementIn(BaseModel):
    """管理员调整站点使用期：正数延长，负数缩短。"""
    days: int = Field(ge=-3650, le=3650)


class SettingsIn(BaseModel):
    values: dict[str, Any]


class Paged(BaseModel):
    items: list[Any]
    total: int
    page: int
    size: int
