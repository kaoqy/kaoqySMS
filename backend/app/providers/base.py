"""上游 Provider 插件抽象（v0.3.0）。

平台层（routers / services / jobs）只经本模块的接口与注册表访问上游，
不再直接 import 某个上游的 client。每个上游是一个内置插件：

* :class:`Provider` —— 插件门面：元信息（id/name/描述/能力/账号表单字段/
  支持国家）+ 账号级操作（register/login/keepalive/balance/status）+
  号码级操作（available_numbers/packages/buy/renew/check_payment/poll_sms…）。
  默认实现把调用委托给 client 的同名 canonical 方法，或旧版 legacy
  方法名（number_packages/buy_number/payment_query/sms/user_info…），
  因此新插件只需实现 client 的 canonical 方法，旧注入的 fake client
  也能继续工作；语义特殊的插件（如 kitesim 的支付组装、验证码登录）
  在 Provider 子类里覆写对应方法。
* :class:`ProviderClient` —— 单账号会话客户端（token + 代理已绑定），
  由 ``Provider.create_client(ClientContext)`` 构造。

归一化约定（平台只依赖这些键，插件可额外透传原始字段）：

* packages: ``[{id, buy_price, duration_type, duration_value, ...}]``
* available_numbers: ``[{phone_number, buy_price, ...}]``
* buy/renew: ``{order_no, phone_number, country_code, paid_amount,
  currency, order_id, order_expire_time, ...}``
* create_payment: ``{pay_url, pay_form_html, out_trans_no, out_trade_no,
  channel_amount, channel_currency}``
* check_payment: ``{return_code, result_code, message, raw}``
* poll_sms: ``{messages: [{remote_id, sender, receiver, content,
  send_time}], order_info: {...} | None}``
* status: ``{id, balance, ...}``（id 为上游用户 id，可为 None）

失败统一抛 :class:`ApiError`（code/message/data/retry_after），
平台据 code 做 401 重登、429 冷却、代理错误透传等通用处理。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

DEFAULT_PROVIDER_ID = "kitesim"


# 错误分类：平台据此决策（重试/重登/终态/透传），不再到处硬编码 code 字符串。
# auth=凭据失效 rate_limited=限流 transient=瞬时(网络/5xx/坏信封) proxy=代理
# business=上游业务拒绝 validation=参数 unsupported=能力不支持
CATEGORIES = ("auth", "rate_limited", "transient", "proxy", "business",
              "validation", "unsupported")


def classify_code(code: int | str) -> str:
    text = str(code)
    if text in ("401", "403"):
        return "auth"
    if text == "429":
        return "rate_limited"
    if text.startswith("PROXY_"):
        return "proxy"
    if text in ("NETWORK", "BAD_UPSTREAM", "UPSTREAM_BUSY", "TIMEOUT") or \
            (text.isdigit() and 500 <= int(text) <= 599):
        return "transient"
    if text in ("UNKNOWN_PROVIDER", "VALIDATION", "NO_PACKAGE",
                "NO_AVAILABLE_NUMBER", "NO_PAY_METHOD"):
        return "validation"
    if text in ("PROVIDER_UNSUPPORTED",):
        return "unsupported"
    if text == "PROVIDER_DISABLED":
        return "business"
    return "business"


class ApiError(Exception):
    """上游业务错误或传输错误（所有 provider 共用同一异常类型）。"""

    def __init__(self, code: int | str, message: str, data: Any = None, *,
                 retry_after: int | None = None, category: str | None = None):
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message
        self.data = data
        self.retry_after = retry_after
        self.category = category if category in CATEGORIES else classify_code(code)

    @property
    def retryable(self) -> bool:
        """瞬时/限流/代理错误可稍后重试；业务/鉴权/参数错误重试无意义。"""
        return self.category in ("transient", "rate_limited", "proxy")


class UnknownProviderError(ApiError):
    def __init__(self, provider_id: str):
        super().__init__("UNKNOWN_PROVIDER", f"未知的上游插件：{provider_id}")
        self.provider_id = provider_id


class ProviderDisabledError(ApiError):
    def __init__(self, provider_id: str):
        super().__init__("PROVIDER_DISABLED", f"上游插件已停用：{provider_id}")
        self.provider_id = provider_id


class UnsupportedCapabilityError(ApiError):
    def __init__(self, provider_id: str, capability: str):
        super().__init__("PROVIDER_UNSUPPORTED",
                         f"上游插件 {provider_id} 不支持能力：{capability}")
        self.provider_id = provider_id
        self.capability = capability


@dataclass(frozen=True)
class AccountField:
    """添加账号表单字段声明，前端据此动态渲染、后端据此校验。"""

    name: str
    label: str
    type: str = "text"                 # text|password|email|select|textarea
    required: bool = False
    modes: tuple[str, ...] = ("manual", "auto")   # 该字段出现的添加模式
    required_modes: tuple[str, ...] = ()          # 在这些模式下必填
    placeholder: str = ""
    help: str = ""
    secret: bool = False
    options: tuple[dict, ...] = ()     # select: [{value, label}]

    def to_dict(self) -> dict:
        return {
            "name": self.name, "label": self.label, "type": self.type,
            "required": self.required, "modes": list(self.modes),
            "required_modes": list(self.required_modes),
            "placeholder": self.placeholder, "help": self.help,
            "secret": self.secret, "options": [dict(o) for o in self.options],
        }


@dataclass(frozen=True)
class ProviderMeta:
    id: str
    name: str
    description: str = ""
    version: str = "1"
    # [{code, name, assignment: selected|random}]
    countries: tuple[dict, ...] = ()
    # 能力声明：auto_register/manual_account/available_numbers/packages/buy/
    # renew/payment/sms_poll/sms_send/keepalive/balance/sync_numbers/proxy
    capabilities: tuple[str, ...] = ()
    account_fields: tuple[AccountField, ...] = ()
    modes: tuple[str, ...] = ("manual",)          # 支持的添加账号模式

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "description": self.description,
            "version": self.version,
            "countries": [dict(c) for c in self.countries],
            "capabilities": list(self.capabilities),
            "modes": list(self.modes),
            "account_fields": [f.to_dict() for f in self.account_fields],
        }


@dataclass
class ClientContext:
    """构造单账号 client 所需的平台上下文（凭据已解密、代理已解析）。"""

    token: str | None = None
    proxy: Any = None                  # httpx.Proxy | str | None
    account_id: int | None = None
    # 插件声明的 secret/extra 账号字段（已解密），如 Dial 的 api_key。
    fields: dict = None

    def __post_init__(self):
        if self.fields is None:
            self.fields = {}


@dataclass
class RegisterHooks:
    """自动注册时平台提供的回调，避免插件反向依赖平台编排层。"""

    set_state: Callable[..., None] | None = None        # (account, state_enum)
    mailbox_factory: Callable[[], Any] | None = None   # () -> 邮箱 provider
    login: Callable[..., Any] | None = None            # (db, account, password, service)


class ProviderClient:
    """单账号上游会话。子类实现 canonical 方法；legacy 名为兼容别名。"""

    provider_id: str = ""

    def _unsupported(self, capability: str):
        raise UnsupportedCapabilityError(self.provider_id or "?", capability)

    # ---- canonical 接口（新插件实现这些）----
    def available_numbers(self, country: str) -> list[dict]:
        self._unsupported("available_numbers")

    def packages(self, country: str, phone_number: str) -> list[dict]:
        self._unsupported("packages")

    def buy(self, country: str, phone_number: str, package_id: str) -> dict:
        self._unsupported("buy")

    def renew(self, phone_number: str, package_id: str, country: str = "CA") -> dict:
        self._unsupported("renew")

    def order_detail(self, order_no: str) -> dict:
        self._unsupported("order_detail")

    def list_orders(self, page: int = 1, size: int = 50,
                    status: int | None = None, phone: str = "") -> dict:
        self._unsupported("sync_numbers")

    def cancel_order(self, order_id: int | str):
        self._unsupported("cancel_order")

    def pay_methods(self, scene: str = "H5") -> list[dict]:
        self._unsupported("payment")

    def create_payment(self, *, order_no: str, amount: float,
                       pay_method_id: int | None = None) -> dict:
        self._unsupported("payment")

    def check_payment(self, out_trans_no: str) -> dict:
        self._unsupported("payment")

    def poll_sms(self, order_id: int | str, phone_number: str) -> dict:
        self._unsupported("sms_poll")

    def send_sms(self, number_ref: int | str, to: str, content: str) -> dict:
        """经上游号码发送短信（非幂等，平台不自动重试）。

        number_ref 为上游号码标识（Dial upstream_id 等）；返回
        ``{remote_id, status, to, ...}``。
        """
        self._unsupported("sms_send")

    def status(self) -> dict:
        self._unsupported("status")

    # ---- legacy 别名（旧平台调用名，委托 canonical）----
    def number_packages(self, country: str, phone_number: str) -> list[dict]:
        return self.packages(country, phone_number)

    def buy_number(self, country: str, phone_number: str, package_id: str) -> dict:
        return self.buy(country, phone_number, package_id)

    def create_renewal_order(self, phone_number: str, package_id: str,
                             country: str = "CA", **_kw) -> dict:
        return self.renew(phone_number, package_id, country)

    def order_page(self, page: int = 1, size: int = 50,
                   status: int | None = None, phone: str = "") -> dict:
        return self.list_orders(page, size, status, phone)

    def delete_order(self, order_id: int | str):
        return self.cancel_order(order_id)

    def payment_query(self, out_trans_no: str, channel: str = "",
                      pay_order_id: str | None = None) -> dict:
        return self.check_payment(out_trans_no)

    def sms(self, order_id: int | str, phone_number: str) -> dict:
        return self.poll_sms(order_id, phone_number)

    def user_info(self) -> dict:
        return self.status()


# canonical -> legacy 方法名映射（委托时依次尝试）
_LEGACY = {
    "packages": "number_packages",
    "buy": "buy_number",
    "renew": "create_renewal_order",
    "list_orders": "order_page",
    "cancel_order": "delete_order",
    "poll_sms": "sms",
    "status": "user_info",
}


class Provider:
    """插件门面。子类至少声明 meta 并实现 create_client。"""

    meta: ProviderMeta
    # 登录是否必须有账号密码；API Key 型上游（Dial）置 False，
    # 平台 login_account 不再因无密码提前报错。
    password_required_for_login: bool = True

    @property
    def id(self) -> str:
        return self.meta.id

    def create_client(self, context: ClientContext) -> ProviderClient:
        raise UnsupportedCapabilityError(self.id, "create_client")

    # ---- 能力与声明 ----
    def supports(self, capability: str) -> bool:
        return capability in self.meta.capabilities

    def require(self, capability: str) -> None:
        if not self.supports(capability):
            raise UnsupportedCapabilityError(self.id, capability)

    def assignment_for_country(self, country: str | None) -> str:
        code = str(country or "").strip().upper()
        for row in self.meta.countries:
            if row.get("code") == code:
                return row.get("assignment") or "selected"
        return "selected"

    def is_random_assignment_notice(self, exc_or_message) -> bool:
        return False

    def error_hint(self, exc: ApiError) -> str | None:
        """把上游错误码翻译成给管理员看的提示；None 表示用原始 message。"""
        return None

    def default_pay_method_id(self) -> int | None:
        return None

    def recommended_package_id(self) -> str:
        return ""

    def empty_numbers_hint(self, country: str) -> str | None:
        """选号无结果时给管理员的提示（如 Dial 需先同步）；None 表示无提示。"""
        return None

    def cooldown_remaining(self) -> int:
        return 0

    def probe_proxy(self, proxy) -> None:
        raise UnsupportedCapabilityError(self.id, "proxy")

    # ---- 账号表单校验（按声明）----
    def validate_account_fields(self, mode: str, values: dict) -> dict:
        """校验添加账号字段，返回清洗后的 dict；失败抛 ApiError(VALIDATION)。

        未声明的字段、模式不支持、必填缺失、select 值不在 options 内都报错。
        子类可覆写追加语义校验（如邮箱格式），先调用 super()。
        """
        if mode not in self.meta.modes:
            raise ApiError("VALIDATION",
                           f"插件 {self.id} 不支持 {mode} 添加模式"
                           f"（支持：{', '.join(self.meta.modes)}）")
        declared = {f.name: f for f in self.meta.account_fields}
        unknown = sorted(set(values) - set(declared))
        if unknown:
            raise ApiError("VALIDATION",
                           f"插件 {self.id} 未声明字段：{', '.join(unknown)}")
        cleaned: dict[str, Any] = {}
        for name, spec in declared.items():
            if mode not in spec.modes:
                if values.get(name) not in (None, ""):
                    raise ApiError("VALIDATION",
                                   f"字段 {name} 不适用于 {mode} 模式")
                continue
            value = values.get(name)
            if value is not None and not isinstance(value, str):
                raise ApiError("VALIDATION", f"字段 {name} 须为字符串")
            if isinstance(value, str):
                value = value.strip()
            if value in (None, ""):
                if spec.required or mode in spec.required_modes:
                    raise ApiError("VALIDATION", f"字段 {name}（{spec.label}）必填")
                cleaned[name] = None
                continue
            if spec.type == "select" and spec.options:
                allowed = {str(o.get("value")) for o in spec.options}
                if str(value) not in allowed:
                    raise ApiError(
                        "VALIDATION",
                        f"字段 {name} 取值不合法（可选：{', '.join(sorted(allowed))}）")
            cleaned[name] = value
        return cleaned

    # ---- 账号级操作（子类按需覆写）----
    def login(self, client, email: str, password: str) -> str:
        """用账号凭据登录上游，返回 token。"""
        raise UnsupportedCapabilityError(self.id, "login")

    def register_account(self, db, account, *, password: str, invite: str = "",
                         client=None, hooks: RegisterHooks | None = None) -> None:
        """自动注册一个上游账号并登录（状态推进经 hooks 回调平台）。"""
        raise UnsupportedCapabilityError(self.id, "auto_register")

    def sync_numbers(self, db, account, *, client=None, hooks=None) -> dict:
        """把上游已有号码同步进本地库，返回 {imported, updated, total}。"""
        raise UnsupportedCapabilityError(self.id, "sync_numbers")

    def status(self, client) -> dict:
        return self._delegate(client, "status")

    def balance(self, client) -> float | None:
        info = self.status(client) or {}
        if not isinstance(info, dict):
            raise ApiError("BAD_UPSTREAM", "上游状态格式异常")
        value = info.get("balance")
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    def keepalive(self, client) -> dict:
        """探活：token 有效返回 status dict，失效抛 ApiError(401)。"""
        return self.status(client)

    # ---- 号码级操作（默认委托 client，子类可做归一化/特殊语义）----
    def _delegate(self, client, canonical: str, *args, **kwargs):
        fn = getattr(client, canonical, None)
        if not callable(fn) or getattr(fn, "__func__", None) is getattr(
                ProviderClient, canonical, None):
            legacy = _LEGACY.get(canonical)
            fn = getattr(client, legacy, None) if legacy else None
        if not callable(fn):
            raise UnsupportedCapabilityError(self.id, canonical)
        return fn(*args, **kwargs)

    def available_numbers(self, client, country: str) -> list[dict]:
        return self._delegate(client, "available_numbers", country) or []

    def packages(self, client, country: str, phone_number: str) -> list[dict]:
        return self._delegate(client, "packages", country, phone_number) or []

    def buy(self, client, country: str, phone_number: str, package_id: str) -> dict:
        return self._delegate(client, "buy", country, phone_number, package_id)

    def renew(self, client, phone_number: str, package_id: str,
              country: str = "CA") -> dict:
        return self._delegate(client, "renew", phone_number, package_id, country)

    def order_detail(self, client, order_no: str) -> dict:
        return self._delegate(client, "order_detail", order_no) or {}

    def list_orders(self, client, page: int = 1, size: int = 50,
                    status: int | None = None, phone: str = "") -> dict:
        return self._delegate(client, "list_orders", page, size, status, phone) or {}

    def cancel_order(self, client, order_id: int | str):
        return self._delegate(client, "cancel_order", order_id)

    def create_payment(self, client, *, order_no: str, amount: float,
                       pay_method_id: int | None = None) -> dict:
        fn = getattr(client, "create_payment", None)
        if not callable(fn) or getattr(fn, "__func__", None) is ProviderClient.create_payment:
            raise UnsupportedCapabilityError(self.id, "payment")
        return fn(order_no=order_no, amount=amount, pay_method_id=pay_method_id)

    def check_payment(self, client, order) -> dict:
        """order 为本地 Order 行；返回归一化 {return_code, result_code, message, raw}。"""
        fn = getattr(client, "check_payment", None)
        if not callable(fn) or getattr(fn, "__func__", None) is ProviderClient.check_payment:
            raise UnsupportedCapabilityError(self.id, "payment")
        result = fn(order.out_trans_no)
        return normalize_check_payment(result)

    def poll_sms(self, client, order_id: int | str, phone_number: str) -> dict:
        result = self._delegate(client, "poll_sms", order_id, phone_number)
        return normalize_poll_sms(result)

    def send_sms(self, client, number_ref: int | str, to: str,
                 content: str) -> dict:
        fn = getattr(client, "send_sms", None)
        if not callable(fn) or getattr(fn, "__func__", None) is ProviderClient.send_sms:
            raise UnsupportedCapabilityError(self.id, "sms_send")
        result = fn(number_ref, to, content)
        if result is not None and not isinstance(result, dict):
            raise ApiError("BAD_UPSTREAM", "上游发送短信响应格式异常")
        return result or {}


def normalize_check_payment(result: dict | None) -> dict:
    if result is not None and not isinstance(result, dict):
        raise ApiError("BAD_UPSTREAM", "上游支付查询格式异常")
    result = result or {}
    if "return_code" in result or "result_code" in result:
        return {"return_code": str(result.get("return_code") or ""),
                "result_code": str(result.get("result_code") or ""),
                "message": result.get("message") or "",
                "raw": result.get("raw", result)}
    return {"return_code": str(result.get("returnCode") or ""),
            "result_code": str(result.get("resultCode") or ""),
            "message": result.get("returnMsg") or result.get("resultMsg") or "",
            "raw": result}


def normalize_poll_sms(result: dict | None) -> dict:
    if result is not None and not isinstance(result, dict):
        raise ApiError("BAD_UPSTREAM", "上游短信格式异常")
    result = result or {}
    if "messages" in result:
        return {"messages": list(result.get("messages") or []),
                "order_info": result.get("order_info")}
    messages = []
    for note in result.get("noteList") or []:
        if not isinstance(note, dict) or note.get("id") is None:
            continue
        messages.append({
            "remote_id": str(note["id"]),
            "sender": note.get("caller"), "receiver": note.get("callee"),
            "content": note.get("content") or "",
            "send_time": note.get("sendTime") or note.get("createTime"),
        })
    order_info = result.get("orderInfo")
    return {"messages": messages,
            "order_info": order_info if isinstance(order_info, dict) else None}
