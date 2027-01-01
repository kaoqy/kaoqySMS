"""KiteSim 插件客户端（httpx 传输，契约见 PROMPT.md §8、docs/PROVIDERS.md）。

对外两个类：
    KitesimHTTP    —— 薄传输层：url/headers/信封解包/错误码
    KitesimService —— ProviderClient 实现：验证码/注册/登录/号码/套餐/
                      下单/支付/短信（canonical 方法 + legacy 别名）

设计说明（ADR：docs/DECISIONS.md）
* 与 kitesim-tool 的 urllib 版客户端接口保持一致，换 httpx 是为了统一超时、
  便于测试用 respx 打桩（不新增第二套契约）。
* 全局节流：最小请求间隔 kitesim_min_interval_ms，最大并发 kitesim_max_concurrency。
"""
from __future__ import annotations

import json
import logging
import re
import urllib.parse
from typing import Any, NoReturn

import httpx

from ...config import settings
from ...services import settings_store
from ...upstream_throttle import UpstreamBusy, UpstreamCooldown, UpstreamThrottle, retry_after_delay
from ..base import ApiError, ProviderClient

__all__ = ["ApiError", "KitesimHTTP", "KitesimService", "alipay_form",
           "alipay_url", "probe_proxy", "upstream_cooldown_remaining"]

UA_PHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")

BIZ_PHONE_PURCHASE = 1
BIZ_ESIM_ORDER = 2


_throttle = UpstreamThrottle(settings_store.kitesim_throttle_limits)
# HTTP Core's SOCKS handshake trace includes the raw username/password tuple at DEBUG.
logging.getLogger("httpcore.socks").addFilter(lambda _record: False)


def upstream_cooldown_remaining() -> int:
    return _throttle.retry_after()


def clear_upstream_cooldown() -> None:
    _throttle.clear_cooldown()


def _make_client(*, proxy: httpx.Proxy | str | None, timeout: float) -> httpx.Client:
    # No env proxy/NO_PROXY override and no redirect to a different destination.
    return httpx.Client(proxy=proxy, timeout=timeout, trust_env=False, follow_redirects=False)


def _send(method: str, url: str, *, proxy: httpx.Proxy | str | None, timeout: float,
          body: Any = None, headers: dict[str, str] | None = None) -> httpx.Response:
    try:
        with _make_client(proxy=proxy, timeout=timeout) as client:
            return client.request(method, url, json=body, headers=headers)
    except Exception as exc:
        # SOCKS setup can also raise third-party protocol/import errors outside HTTPError.
        # Never surface transport exception text or tracebacks on the proxied path.
        if proxy is not None:
            if isinstance(exc, ImportError):
                raise ApiError("PROXY_UNAVAILABLE", "服务未安装 SOCKS5 支持") from None
            raise ApiError("PROXY_CONNECTION_FAILED", "SOCKS5 连接失败，请检查代理地址、端口和凭据") from None
        if isinstance(exc, (httpx.HTTPError, httpx.InvalidURL)):
            raise ApiError("NETWORK", "无法连接上游服务") from None
        raise


def probe_proxy(proxy: httpx.Proxy) -> None:
    """Check the configured HTTPS origin only; no account headers, body or redirects."""
    try:
        origin = urllib.parse.urlsplit(settings.kitesim_origin)
        if (origin.scheme != "https" or not origin.hostname or "@" in origin.netloc
                or origin.path not in ("", "/") or origin.query or origin.fragment):
            raise ValueError
        url = urllib.parse.urlunsplit(("https", origin.netloc, "/", "", ""))
    except ValueError:
        raise ApiError("PROXY_TEST_TARGET", "KiteSim 测试地址必须是已配置的 HTTPS 来源") from None

    try:
        with _throttle.slot():
            response = _send("HEAD", url, proxy=proxy, timeout=8.0)
            if response.status_code == 429:
                retry_after = _throttle.cool_down(retry_after_delay(response.headers.get("Retry-After")))
                raise ApiError(429, "上游请求过于频繁", retry_after=retry_after)
            if not 200 <= response.status_code < 400:
                raise ApiError("PROXY_TEST_FAILED", "已连接但 KiteSim 未返回成功响应")
    except UpstreamCooldown as exc:
        raise ApiError(429, str(exc), retry_after=exc.retry_after) from None
    except UpstreamBusy as exc:
        raise ApiError("UPSTREAM_BUSY", str(exc)) from None


# ---- 上游信封兼容解析 ----
# 258816d 曾把 200 非 {code:200} 信封一律判 BAD_UPSTREAM，实测登录因此失败：
# 上游实际信封形态未知（可能随接口/版本变化）。这里兼容合理变体，但仍拒绝
# HTML/WAF 文本、空响应与明显错误信封。诊断信息只带类型/顶层键名/HTTP 状态/
# 内容类型，绝不回显 token、密码、验证码等值。

_ENVELOPE_KEYS = {"code", "message", "msg", "success", "status", "data", "result"}
_TOKEN_KEYS = ("token", "accessToken", "access_token", "authToken", "auth_token",
               "sessionToken", "session_token", "userToken", "jwt", "idToken",
               "id_token")
_CAPTCHA_KEY_KEYS = ("captchaKey", "captcha_key", "captchaId", "captcha_id", "key", "id")
_CAPTCHA_IMAGE_KEYS = ("captchaImageBase64", "captcha_image_base64", "imageBase64",
                       "captchaImage", "captcha_image", "image", "img", "base64",
                       "captcha")
_HEX_TOKEN_RE = re.compile(r"[0-9a-fA-F]{32}")
_HTML_RE = re.compile(r"<!doctype\s+html|<html[\s>]|<head[\s>]|<body[\s>]", re.I)


def _is_html_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    return text.startswith("<") or bool(_HTML_RE.search(text[:512]))


def _describe(js: Any, status: int | None, content_type: str = "") -> str:
    """脱敏诊断：只描述形态，不含任何响应值。"""
    parts = []
    if status is not None:
        parts.append(f"HTTP {status}")
    parts.append(f"类型 {type(js).__name__}")
    if isinstance(js, dict):
        keys = sorted(str(k)[:40] for k in js)[:12]
        parts.append(f"顶层键 [{', '.join(keys)}]" if keys else "顶层键 []")
    elif isinstance(js, (list, str)):
        parts.append(f"长度 {len(js)}")
    if content_type:
        parts.append(f"内容类型 {content_type[:64]}")
    return "，".join(parts)


def _bad_upstream(js: Any, status: int | None, content_type: str = "",
                  reason: str = "上游响应格式异常") -> ApiError:
    return ApiError("BAD_UPSTREAM", f"{reason}（{_describe(js, status, content_type)}）")


def _is_success_code(code: Any) -> bool:
    if code is True:
        return True
    if isinstance(code, bool):
        return False
    if isinstance(code, (int, float)):
        return code in (200, 0)
    if isinstance(code, str):
        return code.strip().lower() in ("200", "0", "success", "ok", "true")
    return False


def _is_failure_flag(value: Any) -> bool:
    if value is False:
        return True
    if isinstance(value, str):
        return value.strip().lower() in ("false", "error", "fail", "failed")
    return False


def _is_success_flag(value: Any) -> bool:
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in ("true", "success", "ok", "200")
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value in (1, 200)


def _envelope_message(js: dict) -> str | None:
    for key in ("message", "msg", "errorMessage", "error_msg", "error"):
        value = js.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _maybe_json(value: Any) -> Any:
    """data 为 JSON 字符串（如 '{"token": ...}'）时解一层；其余原样返回。"""
    if isinstance(value, str):
        text = value.strip()
        if text[:1] in ("{", "["):
            try:
                return json.loads(text)
            except ValueError:
                return value
    return value


def _unwrap_payload(js: dict) -> Any:
    """成功信封取 data/result；缺失时取剩余业务字段（token/captchaKey 等）。"""
    for key in ("data", "result"):
        if key in js:
            return _maybe_json(js[key])
    payload = {k: v for k, v in js.items() if k not in _ENVELOPE_KEYS}
    return payload or None


def _parse_success(js: Any, status: int, content_type: str) -> Any:
    """HTTP 2xx 响应 -> 业务数据；形态不可信时抛 BAD_UPSTREAM（脱敏诊断）。"""
    if js is None:
        raise _bad_upstream(js, status, content_type, "上游响应为空")
    if isinstance(js, bool) or isinstance(js, (int, float)):
        return js
    if isinstance(js, list):
        return js
    if isinstance(js, str):
        text = js.strip()
        if not text:
            raise _bad_upstream(js, status, content_type, "上游响应为空")
        if _is_html_text(text):
            raise _bad_upstream(js, status, content_type)
        if text[:1] in ("{", "["):
            try:
                return _parse_success(json.loads(text), status, content_type)
            except ValueError:
                raise _bad_upstream(js, status, content_type) from None
        # 裸 token（32 位 hex）与裸成功词放行；其它纯文本（WAF 提示等）拒绝。
        if _HEX_TOKEN_RE.fullmatch(text) or text.lower() in ("success", "ok", "true"):
            return text
        raise _bad_upstream(js, status, content_type)
    if not isinstance(js, dict) or not js:
        raise _bad_upstream(js, status, content_type,
                            "上游响应为空" if js == {} else "上游响应格式异常")

    message = _envelope_message(js)
    has_code = "code" in js
    code = js.get("code")
    # code 为非数字字符串且无 message/data 时更像业务字段（如国家代码），
    # 不当信封错误码；其余 code 一律按信封处理。
    code_is_envelope = has_code and (
        isinstance(code, (int, float, bool)) or _is_success_code(code)
        or (isinstance(code, str) and code.strip().lstrip("-").isdigit())
        or message is not None or "data" in js or "result" in js)
    if code_is_envelope and not _is_success_code(code):
        raise ApiError(code, message or f"上游返回错误码 {code}"
                       f"（{_describe(js, status, content_type)}）", js.get("data"))
    if "success" in js and (_is_failure_flag(js["success"]) or js["success"] in (0, "0")):
        raise ApiError(code if code_is_envelope else "UPSTREAM_REJECTED",
                       message or f"上游返回失败（{_describe(js, status, content_type)}）",
                       js.get("data"))
    status_value = js.get("status")
    if isinstance(status_value, (int, float)) and not isinstance(status_value, bool) \
            and status_value >= 400 and message:
        raise ApiError(int(status_value), message, js.get("data"))
    if _is_failure_flag(status_value) and message and not _is_success_code(code):
        raise ApiError(code if code_is_envelope else "UPSTREAM_REJECTED",
                       message, js.get("data"))

    if set(js) <= _ENVELOPE_KEYS and message and not (
            message.lower() in ("success", "ok", "true") or "成功" in message) \
            and not js.get("data") and not js.get("result") \
            and not _is_success_code(code) and not _is_success_flag(js.get("success")):
        # 无成功标记、只有 message 且无数据：是错误信封而非成功响应。
        raise ApiError("UPSTREAM_REJECTED", message, js.get("data"))
    success_envelope = (
        (code_is_envelope and _is_success_code(code))
        or ("success" in js and _is_success_flag(js["success"]))
        or (status_value is True
            or (_is_success_flag(status_value) and status_value not in (0, 1, "0")))
        or (set(js) <= _ENVELOPE_KEYS and ("data" in js or "result" in js)
            and message is not None))
    if success_envelope:
        data = _unwrap_payload(js)
        if _is_html_text(data):
            raise _bad_upstream(js, status, content_type)
        return data
    # 裸业务对象（如 {captchaKey, captchaImageBase64} / {token} / 用户信息）。
    return js


def _parse_error(js: Any, status: int, content_type: str) -> ApiError:
    """非 2xx：信封业务错误透传 message/msg；HTML 等不回显正文。"""
    if isinstance(js, dict) and js:
        message = _envelope_message(js)
        code = js.get("code")
        if message and ("code" in js or "success" in js or "status" in js
                        or "msg" in js or "message" in js):
            return ApiError(code if code is not None else status, message, js.get("data"))
        if "code" in js and not _is_success_code(code):
            return ApiError(code, f"上游返回错误码 {code}"
                            f"（{_describe(js, status, content_type)}）", js.get("data"))
    reason = "上游服务暂不可用" if status >= 500 else "http error"
    return ApiError(status, f"{reason}（{_describe(js, status, content_type)}）")


def _extract_token(value: Any, _depth: int = 0) -> str | None:
    if _depth > 3:
        return None
    value = _maybe_json(value)
    if isinstance(value, str):
        text = value.strip()
        if text and not _is_html_text(text) and text.lower() not in ("success", "ok", "true"):
            return text
        return None
    if isinstance(value, dict):
        for key in _TOKEN_KEYS:
            token = value.get(key)
            if isinstance(token, str) and token.strip() and not _is_html_text(token):
                return token.strip()
        for key in ("data", "result"):
            if key in value:
                token = _extract_token(value[key], _depth + 1)
                if token:
                    return token
    return None


class KitesimHTTP:
    def __init__(self, token: str | None = None, base: str | None = None,
                 origin: str | None = None, timeout: float = 15.0,
                 proxy: httpx.Proxy | str | None = None):
        self.token = token
        self.base = (base or settings.kitesim_base).rstrip("/")
        self.origin = origin or settings.kitesim_origin
        self.timeout = timeout
        self._proxy = proxy
        self.last_raw: str = ""
        self.last_status: int | None = None
        self.last_content_type: str = ""

    def _headers(self, token: str | None = None) -> dict[str, str]:
        h = {
            "User-Agent": UA_PHONE,
            "Origin": self.origin,
            "Referer": self.origin + "/",
            "Accept": "application/json, text/plain, */*",
        }
        tok = self.token if token is None else token
        if tok:
            h["token"] = tok
        return h

    def request(self, method: str, path: str, body: Any = None,
                token: str | None = None) -> tuple[int, Any]:
        url = path if path.startswith("http") else self.base + path
        try:
            with _throttle.slot():
                resp = _send(method, url, proxy=self._proxy, timeout=self.timeout,
                             body=body, headers=self._headers(token))
                if resp.status_code == 429:
                    self._rate_limited(resp)
                self.last_raw = resp.text[:4096]
                self.last_status = resp.status_code
                self.last_content_type = (
                    resp.headers.get("content-type", "").split(";")[0].strip().lower())
                try:
                    data = resp.json()
                except ValueError:
                    # Content-Type 不可信时仍尝试解析 JSON 正文（去 BOM）。
                    text = resp.text.strip().lstrip("\ufeff")
                    try:
                        data = json.loads(text) if text[:1] in ('{', '[', '"') else resp.text
                    except ValueError:
                        data = resp.text
                if isinstance(data, dict) and str(data.get("code")) == "429":
                    self._rate_limited(resp)
                return resp.status_code, data
        except UpstreamCooldown as exc:
            raise ApiError(429, str(exc), retry_after=exc.retry_after) from None
        except UpstreamBusy as exc:
            raise ApiError("UPSTREAM_BUSY", str(exc)) from None

    def _rate_limited(self, resp: httpx.Response) -> NoReturn:
        # 先设置冷却，再释放在途槽位，避免排队请求抢先发出。
        retry_after = _throttle.cool_down(retry_after_delay(resp.headers.get("Retry-After")))
        self.last_raw = resp.text[:4096]
        raise ApiError(429, "上游请求过于频繁", retry_after=retry_after)

    def call(self, path: str, method: str = "GET", body: Any = None,
             token: str | None = None) -> Any:
        status, js = self.request(method, path, body, token)
        self.last_status = status
        content_type = getattr(self, "last_content_type", "") or ""
        if not 200 <= status < 300:
            raise _parse_error(js, status, content_type)
        return _parse_success(js, status, content_type)


class KitesimService(ProviderClient):
    """高层业务封装。所有方法成功返回上游 data，失败抛 ApiError。"""

    provider_id = "kitesim"

    def __init__(self, token: str | None = None, http: KitesimHTTP | None = None):
        self.http = http or KitesimHTTP(token=token)

    # ---------------- 认证 ----------------
    def captcha(self) -> dict:
        """归一化为 {captchaKey, captchaImageBase64, ...原始字段}。

        兼容字段别名、data/result 嵌套与 data URI 前缀；缺字段时抛带
        脱敏诊断（类型/顶层键名）的 BAD_UPSTREAM，不回显 key/图片值。
        """
        result = _maybe_json(self.http.call("/index/captcha-image-base64"))
        if isinstance(result, dict):
            for nest in ("data", "result"):
                inner = _maybe_json(result.get(nest))
                if isinstance(inner, dict) and any(
                        k in inner for k in _CAPTCHA_KEY_KEYS + _CAPTCHA_IMAGE_KEYS):
                    result = {**result, **inner}
                    break
        if not isinstance(result, dict) or not result:
            raise _bad_upstream(result, getattr(self.http, "last_status", None),
                                getattr(self.http, "last_content_type", "") or "",
                                "上游验证码响应格式异常")
        out = dict(result)
        key = next((result[k] for k in _CAPTCHA_KEY_KEYS
                    if result.get(k) not in (None, "")), None)
        image = next((result[k] for k in _CAPTCHA_IMAGE_KEYS
                      if isinstance(result.get(k), str) and result[k].strip()), None)
        if key is None or image is None or _is_html_text(image):
            raise _bad_upstream(result, getattr(self.http, "last_status", None),
                                getattr(self.http, "last_content_type", "") or "",
                                "上游验证码响应缺少 captchaKey/captchaImageBase64")
        image = image.strip()
        if image.lower().startswith("data:") and "," in image:
            image = image.split(",", 1)[1].strip()
        out["captchaKey"] = str(key)
        out["captchaImageBase64"] = image
        return out

    def send_email_code(self, email: str):
        return self.http.call("/index/send-email", "POST", {"email": email})

    def sign_up(self, email: str, password: str, code: str, captcha_code: str,
                captcha_key: str, invite: str = "", device_id: str = ""):
        return self.http.call("/index/sign-up", "POST", {
            "email": email, "pass": password, "code": code, "invite": invite,
            "captchaCode": captcha_code, "captchaKey": captcha_key,
            "deviceId": device_id,
        })

    def sign_in(self, email: str, password: str, captcha_code: str, captcha_key: str) -> str:
        """归一化为 token 字符串（裸 token / data 字符串 / dict 含 token 别名）。"""
        result = self.http.call("/index/sign-in", "POST", {
            "email": email, "pass": password,
            "captchaCode": captcha_code, "captchaKey": captcha_key,
        })
        token = _extract_token(result)
        if not token:
            raise _bad_upstream(result, getattr(self.http, "last_status", None),
                                getattr(self.http, "last_content_type", "") or "",
                                "上游登录响应未包含 token")
        return token

    def user_info(self) -> dict:
        return self.http.call("/user/info")

    # ---------------- 号码 / 套餐 ----------------
    def available_numbers(self, country: str) -> list[dict]:
        return self.http.call(f"/countryCode/getPhoneNumber/{country}") or []

    def number_packages(self, country: str, phone_number: str) -> list[dict]:
        q = urllib.parse.urlencode({"countryCode": country, "phoneNumber": phone_number})
        return self.http.call(f"/package/getNumberPackageList?{q}") or []

    def buy_number(self, country: str, phone_number: str, package_id: str) -> dict:
        return self.http.call("/userPhonePurchase/buyPhoneNumberOrder", "POST", {
            "countryCode": country, "phoneNumber": phone_number, "packageId": package_id,
            "couponId": None, "autoRenew": 0, "isSelected": 0, "couponType": None,
            "type": 1, "serviceId": "",
        })

    def create_renewal_order(self, phone_number: str, package_id: str,
                             country: str = "CA", coupon_id=None,
                             coupon_type=None, is_selected: int = 0) -> dict:
        """号码续费下单（POST /userPhoneRenewal/createRenewalNumberOrder）。"""
        return self.http.call("/userPhoneRenewal/createRenewalNumberOrder", "POST", {
            "phoneNumber": phone_number, "packageId": package_id,
            "isSelected": is_selected, "countryCode": country,
            "couponId": coupon_id, "couponType": coupon_type,
        })

    def order_detail(self, order_no: str) -> dict:
        q = urllib.parse.urlencode({"orderNo": order_no})
        return self.http.call(f"/userPhonePurchase/getOrderDetail?{q}")

    def order_page(self, page: int = 1, size: int = 50, status: int | None = None,
                   phone: str = "") -> dict:
        params = {"page": page, "size": size, "phone": phone}
        if status is not None:
            params["status"] = status
        return self.http.call(f"/userPhonePurchase/getOrderPage?{urllib.parse.urlencode(params)}")

    def delete_order(self, order_id: int | str):
        return self.http.call(f"/userPhonePurchase/deleteOrder?id={order_id}")

    # ---------------- 支付 ----------------
    def pay_methods(self, scene: str = "H5") -> list[dict]:
        return self.http.call(f"/rechargeMethod/list/{scene}") or []

    def payment_create(self, body: dict) -> dict:
        return self.http.call("/payment/create", "POST", body)

    def payment_query(self, out_trans_no: str, channel: str,
                      pay_order_id: str | None = None) -> dict:
        body = {"originalOrderNo": out_trans_no, "thirdPartyPayChannel": channel}
        if pay_order_id:
            body["payOrderId"] = pay_order_id
        return self.http.call("/payment/query", "POST", body)

    # ---------------- 短信 ----------------
    def sms(self, order_id: int | str, phone_number: str) -> dict:
        q = urllib.parse.urlencode({"orderId": order_id, "phoneNumber": phone_number})
        return self.http.call(f"/userPhonePurchase/seePhoneNubmerSms?{q}")

    # ---------------- ProviderClient canonical 接口 ----------------
    # 平台层只调用这些名字；上面的 legacy 名（number_packages/buy_number/
    # payment_query/sms/user_info/order_page/delete_order）保留兼容。
    def packages(self, country: str, phone_number: str) -> list[dict]:
        return self.number_packages(country, phone_number)

    def buy(self, country: str, phone_number: str, package_id: str) -> dict:
        return self.buy_number(country, phone_number, package_id)

    def renew(self, phone_number: str, package_id: str,
              country: str = "CA") -> dict:
        return self.create_renewal_order(phone_number, package_id, country)

    def list_orders(self, page: int = 1, size: int = 50,
                    status: int | None = None, phone: str = "") -> dict:
        return self.order_page(page, size, status, phone)

    def cancel_order(self, order_id: int | str):
        return self.delete_order(order_id)

    def status(self) -> dict:
        return self.user_info()

    def poll_sms(self, order_id: int | str, phone_number: str) -> dict:
        return self.sms(order_id, phone_number)

    def check_payment(self, out_trans_no: str) -> dict:
        return self.payment_query(out_trans_no, "allinpay")

    def create_payment(self, *, order_no: str, amount: float,
                       pay_method_id: int | None = None) -> dict:
        """选支付方式 → 组装支付单 → 返回归一化支付链接（见 providers/base）。"""
        return create_payment_with(self, order_no=order_no, amount=amount,
                                   pay_method_id=pay_method_id)

    # ---------------- 组装支付请求 ----------------
    @staticmethod
    def build_payment_body(*, order_no: str, amount: float, pay_method: dict,
                           goods_detail: str = "number", currency: str = "HKD",
                           os_type: str = "IOS",
                           business_type: int = BIZ_PHONE_PURCHASE) -> dict:
        body = {
            "transBusinessType": business_type,
            "orderNo": order_no,
            "amount": amount,
            "currency": currency,
            "transType": pay_method.get("transType") or "",
            "thirdPartyPayChannel": pay_method.get("payChannelCode") or "",
            "returnUrl": (f"{settings.kitesim_origin}/#/pages/successful/successful"
                          f"?type={goods_detail}&back=/pages/order/order"),
            "referUrl": settings.kitesim_origin,
            "paymentInstitution": pay_method.get("walletType") or "",
            "goodsDetail": goods_detail,
            "osType": os_type,
        }
        if (pay_method.get("walletType") or "") == "ALIPAYCN":
            # 必须是紧凑 JSON，带空格会 0012 签名失败
            body["tradeInformation"] = json.dumps(
                {"business_type": "5", "other_business_type": goods_detail},
                separators=(",", ":"))
        return body


def alipay_url(pay_info: dict) -> str:
    pi = dict(pay_info)
    action = pi.pop("action")
    pi.pop("method", None)
    return action + "&" + urllib.parse.urlencode(pi)


def alipay_form(pay_info: dict, form_id: str = "alipaysubmit") -> str:
    import html

    pi = dict(pay_info)
    action = pi.pop("action")
    pi.pop("method", None)
    out = [f'<form id="{form_id}" name="{form_id}" action="{html.escape(action)}"'
           ' accept-charset="UTF-8" method="post">']
    for k, v in pi.items():
        out.append(f'<input type="hidden" name="{html.escape(k)}"'
                   f' value="{html.escape(str(v))}" />')
    out.append("</form>")
    out.append(f"<script>document.forms['{form_id}'].submit();</script>")
    return "\n".join(out)


def create_payment_with(client, *, order_no: str, amount: float,
                        pay_method_id: int | None = None) -> dict:
    """用任意具备 pay_methods/payment_create 的 client 组装 KiteSim 支付单。

    Provider 门面在 client 未实现 canonical create_payment（如测试 fake）
    时走这里，保证支付组装逻辑只存在于插件内。
    """
    methods = client.pay_methods("H5") or []
    if not isinstance(methods, list):
        raise ApiError("BAD_UPSTREAM", "上游支付方式格式异常")
    def _mid(m):
        try:
            return int(m.get("id")) if isinstance(m, dict) else None
        except (TypeError, ValueError):
            return None
    method = next((m for m in methods
                   if pay_method_id is not None and _mid(m) == int(pay_method_id)),
                  None)
    if method is None:
        raise ApiError("NO_PAY_METHOD", f"支付方式 {pay_method_id} 不可用")
    body = KitesimService.build_payment_body(order_no=order_no, amount=amount,
                                             pay_method=method, goods_detail="number")
    pay = client.payment_create(body)
    if not isinstance(pay, dict):
        raise ApiError("BAD_UPSTREAM", "上游支付单格式异常")
    if str(pay.get("returnCode")) != "0000":
        raise ApiError(str(pay.get("returnCode")),
                       f"支付单创建失败：{pay.get('returnMsg')}")
    try:
        pay_info = json.loads(pay["payInfo"])
        if not isinstance(pay_info, dict) or not pay_info.get("action"):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ApiError("BAD_UPSTREAM", "上游支付信息格式异常") from None
    return {
        "pay_url": alipay_url(pay_info),
        "pay_form_html": alipay_form(pay_info),
        "out_trans_no": pay.get("outTransNo"),
        "out_trade_no": pay_info.get("out_trade_no"),
        "channel_amount": float(pay_info.get("total_fee") or 0) or None,
        "channel_currency": pay_info.get("currency") or None,
    }
