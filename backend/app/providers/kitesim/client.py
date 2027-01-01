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
                try:
                    data = resp.json()
                except ValueError:
                    data = self.last_raw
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
        if status != 200:
            if isinstance(js, dict) and "code" in js:
                raise ApiError(js.get("code", status), js.get("message", "http error"),
                               js.get("data"))
            # 非信封的 5xx（如网关 HTML）按瞬时错误分类，不把 HTML 当业务消息。
            raise ApiError(status, "上游服务暂不可用" if status >= 500 else "http error")
        if not isinstance(js, dict) or "code" not in js:
            # 200 但非信封（WAF/网关 HTML 等）不能当成功数据。
            raise ApiError("BAD_UPSTREAM", "上游响应格式异常")
        if str(js["code"]) != "200":
            raise ApiError(js.get("code"), js.get("message"), js.get("data"))
        return js.get("data")


class KitesimService(ProviderClient):
    """高层业务封装。所有方法成功返回上游 data，失败抛 ApiError。"""

    provider_id = "kitesim"

    def __init__(self, token: str | None = None, http: KitesimHTTP | None = None):
        self.http = http or KitesimHTTP(token=token)

    # ---------------- 认证 ----------------
    def captcha(self) -> dict:
        return self.http.call("/index/captcha-image-base64")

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
        return self.http.call("/index/sign-in", "POST", {
            "email": email, "pass": password,
            "captchaCode": captcha_code, "captchaKey": captcha_key,
        })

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
