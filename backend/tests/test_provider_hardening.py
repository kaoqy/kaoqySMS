"""Provider 错误分类/信封/节流封顶/启停归一化回归。"""
import pytest

from backend.app.providers.base import ApiError, classify_code, normalize_poll_sms
from backend.app.providers.kitesim.client import KitesimHTTP, KitesimService, create_payment_with
from backend.app.providers.registry import get_provider, is_enabled, set_enabled
from backend.app.upstream_throttle import UpstreamBusy, UpstreamThrottle, retry_after_delay


def test_classify():
    assert classify_code(401) == "auth"
    assert classify_code("429") == "rate_limited"
    assert classify_code(503) == "transient"
    assert classify_code("NETWORK") == "transient"
    assert classify_code("PROXY_CONNECTION_FAILED") == "proxy"
    assert ApiError(503, "x").retryable
    assert not ApiError(9108, "x").retryable
    assert not ApiError(401, "x").retryable


def test_normalize_guards():
    with pytest.raises(ApiError):
        normalize_poll_sms("html")  # type: ignore[arg-type]


def _http(handler):
    http = KitesimHTTP(base="https://api.example.test")
    orig = http.request
    return http, orig


def test_envelope_string_code_ok(monkeypatch):
    http = KitesimHTTP(base="https://api.example.test")
    monkeypatch.setattr(http, "request", lambda *a, **k: (200, {"code": "200", "data": {"a": 1}}))
    assert http.call("/x") == {"a": 1}


def test_envelope_non_dict_200_is_bad_upstream(monkeypatch):
    http = KitesimHTTP(base="https://api.example.test")
    monkeypatch.setattr(http, "request", lambda *a, **k: (200, "<html>waf</html>"))
    with pytest.raises(ApiError) as ei:
        http.call("/x")
    assert ei.value.code == "BAD_UPSTREAM" and ei.value.retryable


def test_envelope_503_html_transient(monkeypatch):
    http = KitesimHTTP(base="https://api.example.test")
    monkeypatch.setattr(http, "request", lambda *a, **k: (503, "<html>bad gateway</html>"))
    with pytest.raises(ApiError) as ei:
        http.call("/x")
    assert ei.value.category == "transient" and "html" not in ei.value.message


def test_retry_after_capped():
    assert retry_after_delay("999999999") == 3600
    assert retry_after_delay("0") == 60


def test_slot_deadline():
    throttle = UpstreamThrottle(lambda: (60000, 1))
    with throttle.slot():
        with pytest.raises(UpstreamBusy):
            with throttle.slot(max_wait=0.05):
                pass


def test_set_enabled_strips_id():
    set_enabled(" kitesim ", False)
    try:
        assert is_enabled("kitesim") is False
        assert get_provider(" kitesim ").id == "kitesim"
    finally:
        set_enabled("kitesim", True)
    assert is_enabled("kitesim") is True


class _FakePay:
    def pay_methods(self, scene):
        return [{"id": "x"}, {"id": 2, "transType": "t", "payChannelCode": "c",
                                "walletType": "ALIPAYCN"}]

    def payment_create(self, body):
        return {"returnCode": "0000", "payInfo": "not-json"}


def test_create_payment_bad_payinfo():
    with pytest.raises(ApiError) as ei:
        create_payment_with(_FakePay(), order_no="O1", amount=1, pay_method_id=2)
    assert ei.value.code == "BAD_UPSTREAM"


# ---- kitesim 登录信封兼容（258816d 回归：200 非 {code:200} 不再一律 BAD_UPSTREAM）----

_TOKEN = "0123456789abcdef" * 2  # 32 位 hex
_SECRET = "s3cr3t-value-must-not-leak"


def _stub_http(monkeypatch, payload, status=200, content_type=""):
    http = KitesimHTTP(base="https://api.example.test")
    http.last_content_type = content_type
    monkeypatch.setattr(http, "request", lambda *a, **k: (status, payload))
    return http


@pytest.mark.parametrize("payload,expected", [
    ({"code": 200, "message": "ok", "data": {"a": 1}}, {"a": 1}),
    ({"code": "200", "data": _TOKEN}, _TOKEN),
    ({"code": 0, "msg": "success", "data": {"a": 1}}, {"a": 1}),
    ({"code": "0", "data": [1, 2]}, [1, 2]),
    ({"code": "success", "data": {"a": 1}}, {"a": 1}),
    ({"code": True, "data": {"a": 1}}, {"a": 1}),
    ({"success": True, "data": {"a": 1}}, {"a": 1}),
    ({"success": True, "msg": "ok", "token": _TOKEN}, {"token": _TOKEN}),
    ({"status": 200, "data": {"a": 1}}, {"a": 1}),
    ({"status": "200", "captchaKey": "k", "captchaImageBase64": "aW1n"},
     {"captchaKey": "k", "captchaImageBase64": "aW1n"}),
    ({"code": 200, "msg": "ok", "token": _TOKEN}, {"token": _TOKEN}),
    ({"code": 0, "msg": "success", "data": None}, None),
    ({"message": "success", "data": {"a": 1}}, {"a": 1}),
    ({"msg": "success", "result": {"a": 1}}, {"a": 1}),
    ({"code": 200, "result": {"a": 1}}, {"a": 1}),
    ({"captchaKey": "k", "captchaImageBase64": "aW1n"},
     {"captchaKey": "k", "captchaImageBase64": "aW1n"}),          # 裸业务对象
    ({"token": _TOKEN}, {"token": _TOKEN}),
    ({"id": 41, "balance": 0, "status": 1}, {"id": 41, "balance": 0, "status": 1}),
    ([{"phoneNumber": "+1"}], [{"phoneNumber": "+1"}]),          # 裸列表
    (_TOKEN, _TOKEN),                                            # 裸 token 字符串
    (f"  {_TOKEN}\n", _TOKEN),
    ("success", "success"),
    ('{"code": 200, "data": {"a": 1}}', {"a": 1}),               # 双重编码 JSON
    ({"code": 200, "data": '{"token": "abc"}'}, {"token": "abc"}),
])
def test_envelope_variants_ok(monkeypatch, payload, expected):
    assert _stub_http(monkeypatch, payload).call("/x") == expected


@pytest.mark.parametrize("payload", [
    "<html><body>waf</body></html>",
    "<!DOCTYPE html><html>blocked</html>",
    "Access Denied by WAF, please retry later",
    "Forbidden",
    "",
    "   ",
    None,
    {},
    {"code": 200, "data": "<html>waf</html>"},
])
def test_envelope_garbage_200_rejected(monkeypatch, payload):
    with pytest.raises(ApiError) as ei:
        _stub_http(monkeypatch, payload).call("/x")
    assert ei.value.code == "BAD_UPSTREAM" and ei.value.retryable
    assert "HTTP 200" in ei.value.message and "类型" in ei.value.message


@pytest.mark.parametrize("payload,code,message", [
    ({"code": 9004, "message": "验证码错误", "data": None}, 9004, "验证码错误"),
    ({"code": "5001", "msg": "账号不存在"}, "5001", "账号不存在"),
    ({"success": False, "msg": "密码错误"}, "UPSTREAM_REJECTED", "密码错误"),
    ({"status": 403, "message": "无权限"}, 403, "无权限"),
    ({"msg": "验证码错误", "data": None}, "UPSTREAM_REJECTED", "验证码错误"),
])
def test_envelope_business_error_passthrough(monkeypatch, payload, code, message):
    with pytest.raises(ApiError) as ei:
        _stub_http(monkeypatch, payload).call("/x")
    assert ei.value.code == code and ei.value.message == message


def test_envelope_error_without_message_keeps_code_and_redacts(monkeypatch):
    payload = {"code": 9004, "data": {"token": _SECRET}}
    with pytest.raises(ApiError) as ei:
        _stub_http(monkeypatch, payload).call("/x")
    assert ei.value.code == 9004  # 登录重试逻辑靠 9004 识别验证码错误
    assert _SECRET not in ei.value.message
    assert "顶层键 [code, data]" in ei.value.message


def test_bad_upstream_diagnostic_has_content_type_not_body(monkeypatch):
    http = _stub_http(monkeypatch, f"<html>{_SECRET}</html>",
                      content_type="text/html")
    with pytest.raises(ApiError) as ei:
        http.call("/index/sign-in", "POST", {"pass": _SECRET})
    assert "HTTP 200" in ei.value.message
    assert "内容类型 text/html" in ei.value.message
    assert _SECRET not in ei.value.message and ei.value.data is None


@pytest.mark.parametrize("status,payload,code,message", [
    (401, {"code": 401, "msg": "登录已过期"}, 401, "登录已过期"),
    (400, {"success": False, "msg": "参数错误"}, 400, "参数错误"),
    (201, {"code": 200, "data": _TOKEN}, None, None),
])
def test_non_200_envelope(monkeypatch, status, payload, code, message):
    http = _stub_http(monkeypatch, payload, status=status)
    if code is None:
        assert http.call("/x") == _TOKEN
    else:
        with pytest.raises(ApiError) as ei:
            http.call("/x")
        assert ei.value.code == code and ei.value.message == message


def _service(monkeypatch, payload, status=200):
    return KitesimService(http=_stub_http(monkeypatch, payload, status=status))


@pytest.mark.parametrize("payload", [
    {"code": 200, "data": _TOKEN},
    {"code": 200, "data": {"token": _TOKEN}},
    {"code": 0, "msg": "ok", "data": {"accessToken": _TOKEN}},
    {"success": True, "access_token": _TOKEN},
    {"status": 200, "token": _TOKEN},
    {"token": _TOKEN},
    _TOKEN,
    {"code": "success", "data": {"data": {"authToken": _TOKEN}}},
    {"code": 200, "data": f'{{"token": "{_TOKEN}"}}'},
])
def test_sign_in_normalizes_token(monkeypatch, payload):
    svc = _service(monkeypatch, payload)
    assert svc.sign_in("a@example.test", _SECRET, "1234", "k") == _TOKEN


@pytest.mark.parametrize("payload", [
    {"code": 200, "msg": "success", "data": None},
    {"code": 200, "data": "success"},
    {"code": 200, "data": {"user": _SECRET}},
    {"unexpected": _SECRET},
])
def test_sign_in_without_token_redacted_error(monkeypatch, payload):
    svc = _service(monkeypatch, payload)
    with pytest.raises(ApiError) as ei:
        svc.sign_in("a@example.test", _SECRET, "9876", "captcha-key-value")
    assert ei.value.code == "BAD_UPSTREAM"
    assert _SECRET not in ei.value.message
    assert "9876" not in ei.value.message
    assert "captcha-key-value" not in ei.value.message
    assert "顶层键" in ei.value.message or "类型" in ei.value.message


@pytest.mark.parametrize("payload", [
    {"code": 200, "data": {"captchaKey": "k1", "captchaImageBase64": "aW1n"}},
    {"captchaKey": "k1", "captchaImageBase64": "aW1n"},
    {"success": True, "captcha_key": "k1", "imageBase64": "aW1n"},
    {"status": 200, "key": "k1", "image": "data:image/png;base64,aW1n"},
    {"data": {"captchaKey": "k1", "captchaImageBase64": "aW1n"}},
])
def test_captcha_normalizes_dict(monkeypatch, payload):
    out = _service(monkeypatch, payload).captcha()
    assert out["captchaKey"] == "k1" and out["captchaImageBase64"] == "aW1n"


@pytest.mark.parametrize("payload", [
    {"code": 200, "data": {"captchaKey": _SECRET}},
    {"code": 200, "data": {"captchaImageBase64": _SECRET}},
    {"code": 200, "data": _SECRET},
])
def test_captcha_missing_fields_redacted_error(monkeypatch, payload):
    with pytest.raises(ApiError) as ei:
        _service(monkeypatch, payload).captcha()
    assert ei.value.code == "BAD_UPSTREAM" and _SECRET not in ei.value.message
