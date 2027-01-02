"""Dial (getdial.ai) 插件客户端。

契约（文档 + 实测，宽容兼容变体）：
* Base ``https://api.getdial.ai``，Bearer ``sk_live_`` API Key；
  路径 ``/v1/...``，404 时回退 ``/api/v1/...`` 并记住成功前缀。
* ``GET /numbers`` / ``GET /billing`` / ``GET /account`` /
  ``GET|POST /messages``；注册走 ``/auth/signup|verify|register-number|
  verify-number``（guided pending，见 provider.py 与 routers/accounts）。
* 计费：Virtual 号 $1.50/月，$5 赠金，余额不足进入 7 天宽限后释放；
  每账号仅一个手机号。Dial 没有「买号订单」概念：号码在注册/控制台
  开通后按月从余额扣费，平台侧 buy/renew 是对已同步号码的认领 +
  伪支付（见 buy/renew/create_payment），绝不新购上游号码。

响应形态宽容解析：裸数组、``{numbers|phoneNumbers|messages|items:[...]}``、
``{data:{...}}`` 双层嵌套、error 字符串/对象都兼容；字段别名
（number/phoneNumber、setupStatus/status、balanceCents/balance）都认。
失败统一抛 ApiError，category 按 HTTP 状态分类（401 auth、402/403/409
business、429 rate_limited 带 Retry-After、5xx transient）。
"""
from __future__ import annotations

import calendar
import hashlib
import logging
import re
import secrets
import threading
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from ...config import settings
from ...expiry import shanghai_now, storage_time
from ..base import ApiError, ProviderClient

log = logging.getLogger("kaoqysms.providers.dial")

MONTHLY_PRICE = 1.50          # Virtual 号月费（美元）
SIGNUP_CREDIT = 5.00          # 注册赠金
GRACE_DAYS = 7                # 余额不足后的宽限期
SEND_QUOTA_PER_ACCOUNT = 50   # 平台侧每账号发短信配额（管理员端点拦截）
MAX_PACKAGE_MONTHS = 12

_PREFIXES = ("/v1", "/api/v1")
_known_prefix = "/v1"
_prefix_lock = threading.Lock()
# 测试注入点：httpx.MockTransport。生产为 None，走真实网络。
_transport_override: httpx.BaseTransport | None = None
logging.getLogger("httpcore.socks").addFilter(lambda _record: False)


def _remember_prefix(prefix: str) -> None:
    global _known_prefix
    with _prefix_lock:
        _known_prefix = prefix


def normalize_e164(value: str | None, *, default_country: str = "US") -> str:
    """归一化为 E.164（+<digits>）；不合法抛 ApiError(VALIDATION)。"""
    text = str(value or "").strip()
    digits = re.sub(r"\D", "", text)
    if not digits:
        raise ApiError("VALIDATION", "手机号不能为空")
    if not text.startswith("+"):
        if default_country == "US" and len(digits) == 10:
            digits = "1" + digits
        elif len(digits) == 11 and digits.startswith("1"):
            pass
    if not 7 <= len(digits) <= 15:
        raise ApiError("VALIDATION", f"手机号格式不正确：{value!r}（须为 E.164，如 +15075550123）")
    return "+" + digits


def add_months(value: datetime, months: int) -> datetime:
    """日历月加法（月末钳制，如 1/31 + 1 月 = 2/28）。"""
    month_index = value.year * 12 + (value.month - 1) + months
    year, month = divmod(month_index, 12)
    month += 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def estimate_expire_at(*, release_at: datetime | None = None,
                       created_at: datetime | None = None,
                       balance: float | None = None,
                       now: datetime | None = None) -> datetime:
    """估算 Dial 号码真实到期（释放）时间，返回上海裸时间。

    公式（假设不再充值）：
    1. billing 的 releaseAt 优先（上游已排定的释放时刻，最权威）；
    2. 有 createdAt：以开通时刻为月锚点，当前月费已扣（paid-through
       到下一个锚点），余额还能覆盖 floor(balance/1.50) 个后续锚点，
       第一个扣费失败的锚点 + 7 天宽限即释放时刻。
       例：赠金 $5 开通扣 $1.50 后余额 $3.50 → 覆盖后续 2 个锚点，
       到期 ≈ 开通 + 3 个月 + 7 天；
    3. 无 createdAt：从同步时刻起算 (balance+1.50)/1.50 个月
       （按 30 天/月折算，封顶 12 个月）；余额未知按 1 个月，
       余额为负按宽限期 7 天。
    """
    now = storage_time(now) if now is not None else storage_time(shanghai_now())
    if release_at is not None:
        return storage_time(release_at)
    if created_at is not None:
        created = storage_time(created_at)
        # 下一个尚未到达的月锚点（当前周期已付费到该锚点）。
        months = 0
        while add_months(created, months + 1) <= now and months < 600:
            months += 1
        next_anchor = add_months(created, months + 1)
        if balance is None:
            covered = 0
        elif balance < 0:
            # 已在宽限期：上一个锚点扣费失败，+7 天释放（可能已过期）。
            last_anchor = add_months(created, months)
            return last_anchor + timedelta(days=GRACE_DAYS)
        else:
            covered = int(balance // MONTHLY_PRICE)
        covered = min(covered, 36)
        first_unpaid_anchor = add_months(next_anchor, covered)
        return first_unpaid_anchor + timedelta(days=GRACE_DAYS)
    if balance is None:
        return add_months(now, 1)
    if balance < 0:
        return now + timedelta(days=GRACE_DAYS)
    days = round(((balance + MONTHLY_PRICE) / MONTHLY_PRICE) * 30)
    return now + timedelta(days=min(days, 365))


# ---------------------------------------------------------------- 套餐
_PACKAGE_RE = re.compile(r"^dial-([md])(\d{1,3})$")


def parse_package_id(package_id: str | None) -> dict | None:
    """dial-m<n>=n 个月，dial-d<n>=n 天；不认识返回 None。"""
    match = _PACKAGE_RE.match(str(package_id or "").strip())
    if not match:
        return None
    value = int(match.group(2))
    if value <= 0:
        return None
    if match.group(1) == "m":
        return {"months": value, "days": None,
                "price": round(MONTHLY_PRICE * value, 2)}
    return {"months": None, "days": value,
            "price": max(0.01, round(MONTHLY_PRICE * value / 30, 2))}


def package_end(package_id: str, start: datetime) -> datetime | None:
    parsed = parse_package_id(package_id)
    if parsed is None:
        return None
    if parsed["months"]:
        return add_months(start, parsed["months"])
    return start + timedelta(days=parsed["days"])


def build_packages(expire_at: datetime | None,
                   now: datetime | None = None) -> list[dict]:
    """按剩余真实到期生成可选时长：整月套餐 + 到到期日的按天套餐。

    任何套餐的结束时间都不超过 expire_at；剩余不足 1 个月时只有
    按天套餐；已过期/无到期信息返回空列表。
    """
    if expire_at is None:
        return []
    now = storage_time(now) if now is not None else storage_time(shanghai_now())
    expire = storage_time(expire_at)
    if expire <= now:
        return []
    packages: list[dict] = []
    months = 0
    while months < MAX_PACKAGE_MONTHS and add_months(now, months + 1) <= expire:
        months += 1
    for value in range(1, months + 1):
        packages.append({
            "id": f"dial-m{value}", "buy_price": round(MONTHLY_PRICE * value, 2),
            "duration_type": 1, "duration_value": value,
            "duration_months": value, "duration_days": None,
            "label": f"{value} 个月",
            "ends_at": add_months(now, value).isoformat(),
            "expire_at": expire.isoformat(),
        })
    remaining_days = (expire - now).days
    covered_until = add_months(now, months) if months else now
    if remaining_days >= 1 and expire - covered_until >= timedelta(days=1):
        packages.append({
            "id": f"dial-d{remaining_days}",
            "buy_price": max(0.01, round(MONTHLY_PRICE * remaining_days / 30, 2)),
            "duration_type": 0, "duration_value": remaining_days,
            "duration_months": None, "duration_days": remaining_days,
            "label": f"到真实到期日（约 {remaining_days} 天）",
            "ends_at": (now + timedelta(days=remaining_days)).isoformat(),
            "expire_at": expire.isoformat(),
        })
    return packages


# ---------------------------------------------------------------- 解析辅助
def _unwrap(payload: Any) -> Any:
    """剥掉 {data:{...}} / {result:{...}} 信封层（可双层），业务字段原样保留。"""
    seen = 0
    while isinstance(payload, dict) and seen < 3:
        keys = set(payload)
        inner = None
        for key in ("data", "result"):
            if isinstance(payload.get(key), (dict, list)) and \
                    keys <= {key, "message", "msg", "status", "success", "code"}:
                inner = payload[key]
                break
        if inner is None:
            break
        payload = inner
        seen += 1
    return payload


def _error_message(payload: Any, status: int) -> str:
    payload = _unwrap(payload)
    if isinstance(payload, dict):
        for key in ("error", "message", "msg", "detail", "errorMessage"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, dict):
                for sub in ("message", "msg", "detail", "code"):
                    text = value.get(sub)
                    if isinstance(text, str) and text.strip():
                        return text.strip()
        nested = payload.get("data")
        if isinstance(nested, dict):
            return _error_message(nested, status)
    if isinstance(payload, str) and payload.strip() and not payload.strip().startswith("<"):
        return payload.strip()[:300]
    return f"Dial 上游错误（HTTP {status}）"


def _category_for_status(status: int) -> str:
    if status == 401:
        return "auth"
    if status == 429:
        return "rate_limited"
    if status in (400, 422):
        return "validation"
    if 500 <= status <= 599:
        return "transient"
    return "business"  # 402 余额不足 / 403 注册暂停 / 404 / 409 冲突等


def _retry_after(headers: httpx.Headers) -> int | None:
    raw = headers.get("Retry-After") or headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(1, int(float(raw)))
    except (TypeError, ValueError):
        pass
    try:
        when = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    delta = when - datetime.now(when.tzinfo)
    return max(1, int(delta.total_seconds()))


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first(row: dict, *keys: str) -> Any:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def _rows(payload: Any, *keys: str) -> list[dict]:
    payload = _unwrap(payload)
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in keys:
            value = payload.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
            if isinstance(value, dict):
                nested = _rows(value, *keys)
                if nested:
                    return nested
    return []


def parse_number_row(row: dict) -> dict | None:
    phone = _first(row, "number", "phoneNumber", "phone_number", "phone")
    upstream_id = _first(row, "id", "phoneNumberId", "numberId", "phone_number_id")
    if phone is None and upstream_id is None:
        return None
    return {
        "upstream_id": str(upstream_id) if upstream_id is not None else None,
        "phone_number": str(phone) if phone is not None else None,
        "country": str(_first(row, "country", "countryCode", "country_code")
                       or "US").upper(),
        "setup_status": _first(row, "setupStatus", "status", "setup_status"),
        "created_at": _first(row, "createdAt", "created_at", "provisionedAt"),
        "release_at": _first(row, "releaseAt", "release_at", "numbersReleaseAt"),
    }


def parse_billing(payload: Any) -> dict:
    payload = _unwrap(payload)
    if not isinstance(payload, dict):
        raise ApiError("BAD_UPSTREAM", "Dial billing 响应格式异常")
    balance = None
    cents = _as_float(_first(payload, "balanceCents", "balance_cents"))
    if cents is not None:
        balance = round(cents / 100, 2)
    else:
        balance = _as_float(_first(payload, "balance", "balanceUsd", "amount"))
    release_by_id: dict[str, Any] = {}
    release_by_number: dict[str, Any] = {}
    for row in _rows(payload, "numbers", "phoneNumbers"):
        parsed = parse_number_row(row)
        if not parsed or not parsed["release_at"]:
            continue
        if parsed["upstream_id"]:
            release_by_id[parsed["upstream_id"]] = parsed["release_at"]
        if parsed["phone_number"]:
            release_by_number[parsed["phone_number"]] = parsed["release_at"]
    return {
        "balance": balance,
        "numbers_release_at": _first(payload, "numbersReleaseAt", "releaseAt",
                                     "numbers_release_at"),
        "release_by_id": release_by_id,
        "release_by_number": release_by_number,
        "raw": payload,
    }


def parse_account(payload: Any) -> dict:
    payload = _unwrap(payload)
    if not isinstance(payload, dict):
        raise ApiError("BAD_UPSTREAM", "Dial account 响应格式异常")
    account = payload.get("account") if isinstance(payload.get("account"), dict) \
        else payload
    api_keys = account.get("apiKeys") or account.get("api_keys") or []
    preview = None
    if isinstance(api_keys, list):
        current = next((k for k in api_keys
                        if isinstance(k, dict) and k.get("current")), None)
        chosen = current or (api_keys[0] if api_keys else None)
        if isinstance(chosen, dict):
            preview = _first(chosen, "preview", "prefix", "masked")
    upstream_id = _first(account, "id", "accountId", "account_id")
    return {
        "upstream_id": str(upstream_id) if upstream_id is not None else None,
        "email": _first(account, "email"),
        "limits": account.get("limits"),
        "api_key_preview": preview,
        "raw": account,
    }


def parse_auth_result(payload: Any) -> dict:
    """注册各步响应归一化：apiKey/registrationId/verificationId 等变体。"""
    payload = _unwrap(payload)
    if not isinstance(payload, dict):
        raise ApiError("BAD_UPSTREAM", "Dial 注册响应格式异常")
    sources = [payload]
    for key in ("account", "registration", "user", "data"):
        if isinstance(payload.get(key), dict):
            sources.append(payload[key])

    def pick(*keys):
        for source in sources:
            value = _first(source, *keys)
            if value is not None:
                return value
        return None

    balance = None
    cents = _as_float(pick("balanceCents", "balance_cents"))
    if cents is not None:
        balance = round(cents / 100, 2)
    else:
        balance = _as_float(pick("balance", "balanceUsd"))
    phone = pick("phoneNumber", "phone_number", "number")
    verified = pick("phoneVerified", "phone_verified", "verified")
    if verified is None:
        verified = bool(phone)
    return {
        "api_key": pick("apiKey", "api_key", "key", "token"),
        "account_id": pick("accountId", "account_id", "id"),
        "phone_number": str(phone) if phone is not None else None,
        "phone_number_id": pick("phoneNumberId", "numberId", "phone_number_id"),
        "phone_verified": bool(verified),
        "balance": balance,
        "registration_id": pick("registrationId", "registration_id"),
        "verification_id": pick("verificationId", "verification_id"),
    }


# ---------------------------------------------------------------- 客户端
class DialClient(ProviderClient):
    provider_id = "dial"

    def __init__(self, api_key: str | None = None, token: str | None = None,
                 proxy=None, account_id: int | None = None,
                 fields: dict | None = None, base_url: str | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.fields = dict(fields or {})
        self.api_key = (self.fields.get("api_key") or api_key or token or None)
        self.proxy = proxy
        self.account_id = account_id
        self.base_url = (base_url or settings.dial_base).rstrip("/")
        self.transport = transport
        with _prefix_lock:
            self._prefix = _known_prefix

    # ---- 传输 ----
    def _send(self, method: str, url: str, *, body: Any = None,
              headers: dict | None = None, params: dict | None = None,
              non_idempotent: bool = False) -> httpx.Response:
        transport = self.transport or _transport_override
        try:
            with httpx.Client(proxy=self.proxy, timeout=20.0, trust_env=False,
                              follow_redirects=False,
                              transport=transport) as client:
                return client.request(method, url, json=body, headers=headers,
                                      params=params)
        except Exception as exc:
            if self.proxy is not None and transport is None:
                if isinstance(exc, ImportError):
                    raise ApiError("PROXY_UNAVAILABLE", "服务未安装 SOCKS5 支持") from None
                raise ApiError("PROXY_CONNECTION_FAILED",
                               "SOCKS5 连接失败，请检查代理地址、端口和凭据") from None
            if isinstance(exc, (httpx.HTTPError, httpx.InvalidURL)):
                message = "无法连接 Dial 上游"
                if non_idempotent:
                    message += "（发送结果未知，请勿重复发送，先查上游记录）"
                raise ApiError("NETWORK", message) from None
            raise

    def _request(self, method: str, path: str, *, body: Any = None,
                 params: dict | None = None, auth: bool = True,
                 non_idempotent: bool = False) -> Any:
        """带前缀回退的请求：404 时换另一前缀重试一次并记住成功前缀。"""
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if auth and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        prefixes = [self._prefix] + [p for p in _PREFIXES if p != self._prefix]
        first_error: ApiError | None = None
        for index, prefix in enumerate(prefixes):
            url = f"{self.base_url}{prefix}{path}"
            response = self._send(method, url, body=body, headers=headers,
                                  params=params, non_idempotent=non_idempotent)
            log.debug("dial %s %s%s -> %s", method, prefix, path,
                      response.status_code)
            try:
                payload = response.json()
            except ValueError:
                payload = response.text
            if 200 <= response.status_code < 300:
                if prefix != self._prefix:
                    self._prefix = prefix
                    _remember_prefix(prefix)
                return _unwrap(payload)
            error = ApiError(
                response.status_code, _error_message(payload, response.status_code),
                data=payload if isinstance(payload, (dict, list)) else None,
                retry_after=_retry_after(response.headers)
                if response.status_code == 429 else None,
                category=_category_for_status(response.status_code))
            if response.status_code != 404 or index == len(prefixes) - 1:
                if response.status_code == 404 and first_error is not None:
                    raise first_error
                if index > 0:
                    # 回退前缀有明确响应（非 404）：它就是正确前缀。
                    self._prefix = prefix
                    _remember_prefix(prefix)
                raise error
            first_error = error
        raise first_error or ApiError("BAD_UPSTREAM", "Dial 请求失败")  # pragma: no cover

    # ---- 账号 / 计费 / 号码 ----
    def account(self) -> dict:
        return parse_account(self._request("GET", "/account"))

    def billing(self) -> dict:
        return parse_billing(self._request("GET", "/billing"))

    def list_numbers(self) -> list[dict]:
        payload = self._request("GET", "/numbers")
        rows = [parse_number_row(row)
                for row in _rows(payload, "numbers", "phoneNumbers", "items")]
        return [row for row in rows if row and row["phone_number"]]

    def status(self) -> dict:
        account = self.account()
        billing = self.billing()
        upstream_id = account["upstream_id"]
        numeric_id = int(upstream_id) if upstream_id and upstream_id.isdigit() else None
        return {
            "id": numeric_id,
            "upstream_id": upstream_id,
            "email": account["email"],
            "balance": billing["balance"],
            "limits": account["limits"],
            "api_key_preview": account["api_key_preview"],
            "numbers_release_at": billing["numbers_release_at"],
        }

    # ---- 短信 ----
    def poll_sms(self, order_id: int | str, phone_number: str) -> dict:
        payload = self._request(
            "GET", "/messages",
            params={"direction": "inbound", "numberId": str(order_id)})
        messages = []
        for row in _rows(payload, "messages", "items"):
            direction = str(row.get("direction") or "inbound").lower()
            if direction in ("outbound", "outgoing", "sent"):
                continue
            owner = _first(row, "phoneNumberId", "numberId", "phone_number_id")
            recipient = _first(row, "to", "recipient", "toNumber")
            # 号码被上游替换时 phoneNumberId 会变（旧 id 的历史并入新号）；
            # 收件号码对得上就认领，避免整批短信被 owner 过滤掉。
            if owner is not None and str(owner) != str(order_id) \
                    and str(recipient or "") != str(phone_number):
                continue
            content = _first(row, "body", "content", "text", "message") or ""
            sender = _first(row, "from", "sender", "fromNumber")
            send_time = _first(row, "createdAt", "created_at", "receivedAt",
                               "sendTime", "timestamp")
            remote_id = _first(row, "id", "messageId")
            if remote_id is None:
                digest = hashlib.sha256(
                    f"{sender}|{send_time}|{content}".encode()).hexdigest()[:32]
                remote_id = f"dial-{digest}"
            metadata = row.get("metadata") if isinstance(
                row.get("metadata"), dict) else {}
            otp = _first(metadata, "otpCode", "otp_code", "code") \
                or _first(row, "otpCode", "otp_code")
            messages.append({
                "remote_id": str(remote_id),
                "sender": str(sender) if sender is not None else None,
                "receiver": phone_number,
                "content": str(content),
                "code": str(otp) if otp is not None else None,
                "send_time": str(send_time) if send_time is not None else None,
                "direction": "inbound",
                "status": row.get("status"),
            })
        return {"messages": messages, "order_info": None}

    def send_sms(self, number_ref: int | str, to: str, content: str) -> dict:
        """POST /messages，非幂等绝不自动重试；10DLC 等拒绝原样透传。"""
        payload = self._request(
            "POST", "/messages", non_idempotent=True,
            body={"to": normalize_e164(to), "fromNumberId": str(number_ref),
                  "body": content})
        message = payload
        if isinstance(payload, dict) and isinstance(payload.get("message"), dict):
            message = payload["message"]
        if not isinstance(message, dict):
            message = {}
        remote_id = _first(message, "id", "messageId")
        return {
            "remote_id": str(remote_id) if remote_id is not None else None,
            "status": message.get("status") or "sent",
            "to": normalize_e164(to),
            "from_number_id": str(number_ref),
            "raw": message,
        }

    # ---- 注册（guided pending；不绕过 coupon/风控）----
    def signup(self, email: str, coupon: str | None = None) -> dict:
        body: dict[str, Any] = {"email": email}
        if coupon:
            body["coupon"] = coupon
        return parse_auth_result(
            self._request("POST", "/auth/signup", body=body, auth=False))

    def verify_email(self, email: str, code: str,
                     verification_id: str | None = None) -> dict:
        body: dict[str, Any] = {"email": email, "code": code}
        if verification_id:
            body["verificationId"] = verification_id
        return parse_auth_result(
            self._request("POST", "/auth/verify", body=body, auth=False))

    def register_number(self, phone_number: str,
                        registration_id: str | None = None) -> dict:
        body: dict[str, Any] = {"phoneNumber": normalize_e164(phone_number)}
        if registration_id:
            body["registrationId"] = registration_id
        payload = self._request("POST", "/auth/register-number", body=body)
        return parse_auth_result(payload) if isinstance(payload, dict) else {}

    def verify_number(self, code: str, registration_id: str | None = None,
                      phone_number: str | None = None) -> dict:
        body: dict[str, Any] = {"code": code}
        if registration_id:
            body["registrationId"] = registration_id
        if phone_number:
            body["phoneNumber"] = normalize_e164(phone_number)
        return parse_auth_result(
            self._request("POST", "/auth/verify-number", body=body))

    # ---- 本地号码认领语义（available/packages/buy/renew）----
    # Dial 号码已在上游开通并按月扣费，平台不新购：选号/套餐/认领都基于
    # 已同步进本地库的号码行（每账号一号）。这里只读本地库做校验，
    # 真正落单由 services/order 完成。
    def _local_numbers(self) -> list[dict]:
        from ...db import session_scope
        from ...models import Number

        with session_scope() as db:
            query = db.query(Number).filter(Number.provider == "dial")
            if self.account_id is not None:
                query = query.filter(Number.account_id == self.account_id)
            return [{
                "id": n.id, "account_id": n.account_id,
                "phone_number": n.phone_number, "upstream_id": n.upstream_id,
                "order_no": n.order_no, "status": n.status,
                "owner_user_id": n.owner_user_id, "is_public": n.is_public,
                "expire_at": n.expire_at, "country_code": n.country_code,
            } for n in query.all()]

    def _claimed_number_ids(self) -> set[int]:
        from ...db import session_scope
        from ...models import Order, OrderStatus

        with session_scope() as db:
            rows = (db.query(Order.number_id)
                    .filter(Order.provider == "dial",
                            Order.number_id.is_not(None),
                            Order.status.in_([OrderStatus.pending.value,
                                              OrderStatus.paid.value]))
                    .all())
            return {row[0] for row in rows}

    def _find_local(self, phone_number: str) -> dict | None:
        phone = str(phone_number or "").strip()
        rows = self._local_numbers()
        for row in rows:
            if row["phone_number"] == phone:
                return row
        # 本账号查不到时按号码全局找（number-packages 等无账号上下文入口）。
        if self.account_id is not None:
            saved, self.account_id = self.account_id, None
            try:
                for row in self._local_numbers():
                    if row["phone_number"] == phone:
                        return row
            finally:
                self.account_id = saved
        return None

    def available_numbers(self, country: str) -> list[dict]:
        if str(country or "").upper() != "US":
            return []
        now = storage_time(shanghai_now())
        claimed = self._claimed_number_ids()
        rows = []
        for row in self._local_numbers():
            expire = storage_time(row["expire_at"]) if row["expire_at"] else None
            if (row["owner_user_id"] is not None or row["is_public"]
                    or row["status"] != "active" or row["id"] in claimed
                    or expire is None or expire <= now):
                continue
            rows.append({
                "phone_number": row["phone_number"],
                "buy_price": MONTHLY_PRICE,
                "upstream_id": row["upstream_id"],
                "number_id": row["id"],
                "expire_at": expire.isoformat(),
                "assignment": "selected",
            })
        return rows

    def packages(self, country: str, phone_number: str) -> list[dict]:
        row = self._find_local(phone_number)
        if row is None:
            return []
        return build_packages(row["expire_at"])

    def _validate_claim(self, phone_number: str, package_id: str,
                        *, for_buy: bool) -> tuple[dict, dict]:
        row = self._find_local(phone_number)
        if row is None:
            raise ApiError("NO_AVAILABLE_NUMBER",
                           "该 Dial 号码尚未同步到本地，请先在账号页同步号码")
        if self.account_id is not None and row["account_id"] != self.account_id:
            raise ApiError("VALIDATION", "该号码不属于当前 Dial 账号")
        now = storage_time(shanghai_now())
        expire = storage_time(row["expire_at"]) if row["expire_at"] else None
        if row["status"] != "active" or expire is None or expire <= now:
            raise ApiError("NO_AVAILABLE_NUMBER",
                           "该 Dial 号码未生效或已过真实到期，请先同步确认状态")
        if for_buy:
            if row["owner_user_id"] is not None or row["is_public"]:
                raise ApiError(409, "该号码已被分配，不能重复认领",
                               category="business")
            if row["id"] in self._claimed_number_ids():
                raise ApiError(409, "该号码已有认领订单，不能重复下单",
                               category="business")
        parsed = parse_package_id(package_id)
        if parsed is None:
            raise ApiError("VALIDATION", f"未知 Dial 套餐：{package_id}")
        end = package_end(package_id, now)
        if end is None or end > expire:
            raise ApiError(
                "VALIDATION",
                f"所选时长结束时间超过 Dial 号码真实到期（{expire.isoformat()}），"
                "请缩短时长或先给 Dial 账号充值续命")
        return row, parsed

    def _new_order_no(self, upstream_id: str | None) -> str:
        from ...db import session_scope
        from ...models import Order

        stem = f"dial-{(upstream_id or 'number')[:8]}"
        for _ in range(10):
            candidate = f"{stem}-{secrets.token_hex(4)}"
            with session_scope() as db:
                exists = db.query(Order.id).filter(
                    Order.order_no == candidate).first()
            if not exists:
                return candidate
        return f"{stem}-{secrets.token_hex(6)}"[:32]

    def buy(self, country: str, phone_number: str, package_id: str) -> dict:
        """认领已同步号码（不新购上游号码、不扣上游余额）。"""
        row, parsed = self._validate_claim(phone_number, package_id, for_buy=True)
        return {
            "order_no": self._new_order_no(row["upstream_id"]),
            "phone_number": row["phone_number"],
            "country_code": "US",
            "paid_amount": parsed["price"],
            "currency": "USD",
            "order_id": None,
            "upstream_id": row["upstream_id"],
            "local_number_id": row["id"],
            "claim": True,
        }

    def renew(self, phone_number: str, package_id: str,
              country: str = "US") -> dict:
        """续认领时长；不延长上游真实到期（到期靠 Dial 余额自动扣费）。"""
        row, parsed = self._validate_claim(phone_number, package_id, for_buy=False)
        return {
            "order_no": self._new_order_no(row["upstream_id"]),
            "phone_number": row["phone_number"],
            "country_code": "US",
            "paid_amount": parsed["price"],
            "currency": "USD",
            "order_id": None,
            "upstream_id": row["upstream_id"],
            "local_number_id": row["id"],
            "claim": True,
        }

    def order_detail(self, order_no: str) -> dict:
        """伪订单详情：恒为已生效（order_status=2），供 check_paid 激活。"""
        detail: dict[str, Any] = {
            "order_no": order_no, "order_status": 2, "claim": True,
            "country_code": "US",
        }
        from ...db import session_scope
        from ...models import Number, Order

        with session_scope() as db:
            order = db.query(Order).filter(Order.order_no == order_no).first()
            number = db.get(Number, order.number_id) \
                if order is not None and order.number_id else None
            if number is not None:
                detail["phone_number"] = number.phone_number
                detail["upstream_id"] = number.upstream_id
        return detail

    def create_payment(self, *, order_no: str, amount: float,
                       pay_method_id: int | None = None) -> dict:
        """伪支付占位：Dial 已按月从余额扣费，平台侧无需真实支付渠道。"""
        trans_no = f"dial-pseudo-{secrets.token_hex(8)}"
        return {
            "pay_url": f"dial-pseudo://{order_no}",
            "pay_form_html": None,
            "out_trans_no": trans_no,
            "out_trade_no": trans_no,
            "channel_amount": float(amount or 0),
            "channel_currency": "USD",
        }

    def check_payment(self, out_trans_no: str) -> dict:
        return {"return_code": "0000", "result_code": "0000",
                "message": "Dial 伪支付：上游已按月扣费，无需渠道支付",
                "raw": {"pseudo": True, "out_trans_no": out_trans_no}}
