"""v0.2.1 CA+US 选号后端：多国并行、partial errors、401 只重登一次。

全部 mock 上游（account_ops.get_client / login_account），不发真实请求。
"""
from __future__ import annotations

import time
from collections import Counter
from uuid import uuid4

from backend.app.db import session_scope
from backend.app.models import Account
from backend.app.routers import accounts as accounts_router
from backend.app.services.kitesim import ApiError


def _make_account() -> int:
    with session_scope() as db:
        account = Account(email=f"avail-{uuid4().hex}@example.test", status="active")
        db.add(account)
        db.commit()
        return account.id


def _numbers(prefix: str, count: int = 3) -> list[dict]:
    return [{"phoneNumber": f"{prefix}{i:04d}", "buyPrice": 1.0 + i}
            for i in range(count)]


def _packages(pid: str, price: float) -> list[dict]:
    return [{"id": pid, "buyPrice": price, "durationType": 1, "durationValue": 1}]


class FakeKite:
    """numbers/packages 的值可以是 list、ApiError，或返回 list/抛错的 callable。"""

    def __init__(self, numbers: dict, packages: dict | None = None):
        self.numbers = numbers
        self.packages = packages or {}
        self.number_calls: Counter = Counter()
        self.package_calls: Counter = Counter()

    def available_numbers(self, country: str) -> list[dict]:
        self.number_calls[country] += 1
        value = self.numbers[country]
        if callable(value):
            return value(country)
        if isinstance(value, Exception):
            raise value
        return list(value)

    def number_packages(self, country: str, phone_number: str) -> list[dict]:
        self.package_calls[country] += 1
        value = self.packages.get(country, [])
        if callable(value):
            return value(country, phone_number)
        if isinstance(value, Exception):
            raise value
        return list(value)


def _install(monkeypatch, kite: FakeKite, login=None):
    logins = Counter()

    def fake_login(db, account, password=None):
        logins["count"] += 1
        if login is not None:
            return login(db, account)
        return "token"

    monkeypatch.setattr(accounts_router.account_ops, "get_client", lambda account: kite)
    monkeypatch.setattr(accounts_router.account_ops, "login_account", fake_login)
    return logins


def test_dual_country_merged_grouped_with_per_country_packages_and_limit(
        admin_client, monkeypatch):
    account_id = _make_account()

    def slow_ca(country):
        time.sleep(0.05)  # CA 后完成，验证按请求顺序分组而非完成顺序
        return _numbers("1613555")

    kite = FakeKite(
        {"CA": slow_ca, "US": _numbers("1212555")},
        {"CA": _packages("ca-pkg", 2.0), "US": _packages("us-pkg", 3.0)},
    )
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US", "limit": 2})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    # limit 是每国上限：2 + 2
    assert [item["country_code"] for item in data["items"]] == ["CA", "CA", "US", "US"]
    assert data["items"][0]["phone_number"].startswith("1613555")
    assert data["items"][2]["phone_number"].startswith("1212555")
    # 每国独立套餐（取该国首号复用）
    assert data["items"][0]["packages"][0]["id"] == "ca-pkg"
    assert data["items"][2]["packages"][0]["id"] == "us-pkg"
    assert kite.package_calls == Counter({"CA": 1, "US": 1})
    assert data["countries"] == [
        {"country_code": "CA", "count": 2, "error": None},
        {"country_code": "US", "count": 2, "error": None},
    ]
    assert data["batch_id"] and data["fetched_at"]


def test_country_param_accepts_comma_list_lowercase_and_dedupes(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite({"CA": _numbers("1613555", 1), "US": _numbers("1212555", 1)})
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"country": "ca,US,ca"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert [c["country_code"] for c in data["countries"]] == ["CA", "US"]
    assert kite.number_calls == Counter({"CA": 1, "US": 1})


def test_legacy_single_country_call_stays_compatible(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite({"CA": _numbers("1613555", 2)}, {"CA": _packages("ca-pkg", 2.0)})
    _install(monkeypatch, kite)

    for params in ({"country": "CA"}, {}):  # 旧单国调用与无参默认 CA
        resp = admin_client.get(
            f"/api/admin/accounts/{account_id}/available-numbers", params=params)
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert len(data["items"]) == 2
        item = data["items"][0]
        assert {"phone_number", "phone_display", "buy_price", "packages"} <= set(item)
        assert item["country_code"] == "CA"
        assert item["packages"][0]["id"] == "ca-pkg"
        assert data["countries"] == [{"country_code": "CA", "count": 2, "error": None}]
        assert data["batch_id"] and data["fetched_at"]


def test_single_country_failure_is_partial_not_fatal(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite({"CA": _numbers("1613555", 1),
                     "US": ApiError(500, "us upstream down")})
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert [item["country_code"] for item in data["items"]] == ["CA"]
    assert data["countries"][0] == {"country_code": "CA", "count": 1, "error": None}
    assert data["countries"][1]["country_code"] == "US"
    assert data["countries"][1]["count"] == 0
    assert "us upstream down" in data["countries"][1]["error"]


def test_all_countries_failing_returns_502(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite({"CA": ApiError(500, "ca down"), "US": ApiError(503, "us down")})
    logins = _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US"})
    assert resp.status_code == 502, resp.text
    assert resp.json()["error"]["code"] == "UPSTREAM_ERROR"
    assert logins["count"] == 0  # 非 401 不重登


def test_invalid_country_codes_rejected_without_upstream_call(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite({"CA": _numbers("1613555", 1)})
    _install(monkeypatch, kite)

    for params in ({"country": "C"}, {"country": "CAN"}, {"country": "C1"},
                   {"countries": "CA,US,GB,FR,DE"}, {"countries": ""},
                   {"country": "CA,,US"}):
        resp = admin_client.get(
            f"/api/admin/accounts/{account_id}/available-numbers", params=params)
        assert resp.status_code == 422, (params, resp.text)
    assert kite.number_calls == Counter()


def test_401_relogins_once_and_retries_only_failed_countries(admin_client, monkeypatch):
    account_id = _make_account()
    state = {"us_attempts": 0}

    def us_numbers(country):
        state["us_attempts"] += 1
        if state["us_attempts"] == 1:
            raise ApiError(401, "token expired")
        return _numbers("1212555", 1)

    kite = FakeKite({"CA": _numbers("1613555", 1), "US": us_numbers})
    logins = _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert [item["country_code"] for item in data["items"]] == ["CA", "US"]
    assert logins["count"] == 1
    # CA 首轮成功不重试；US 重试一次
    assert kite.number_calls == Counter({"CA": 1, "US": 2})


def test_both_401_relogin_exactly_once(admin_client, monkeypatch):
    account_id = _make_account()
    attempts: Counter = Counter()

    def flaky(country):
        attempts[country] += 1
        if attempts[country] == 1:
            raise ApiError("401", "token expired")
        return _numbers("1613555" if country == "CA" else "1212555", 1)

    kite = FakeKite({"CA": flaky, "US": flaky})
    logins = _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US"})
    assert resp.status_code == 200, resp.text
    assert logins["count"] == 1  # 并发双 401 也只重登一次
    assert kite.number_calls == Counter({"CA": 2, "US": 2})


def test_401_after_relogin_stays_partial_and_does_not_relogin_again(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite({"CA": _numbers("1613555", 1),
                     "US": ApiError(401, "token expired")})
    logins = _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert [item["country_code"] for item in data["items"]] == ["CA"]
    assert "token expired" in data["countries"][1]["error"]
    assert logins["count"] == 1
    assert kite.number_calls == Counter({"CA": 1, "US": 2})


def test_package_failure_keeps_items_with_empty_packages(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite({"CA": _numbers("1613555", 1)},
                    {"CA": ApiError(500, "packages down")})
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"country": "CA"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["items"][0]["packages"] == []
