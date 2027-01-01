"""Provider 错误分类/信封/节流封顶/启停归一化回归。"""
import pytest

from backend.app.providers.base import ApiError, classify_code, normalize_poll_sms
from backend.app.providers.kitesim.client import KitesimHTTP, create_payment_with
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
