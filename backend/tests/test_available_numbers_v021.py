"""选号后端：多国并行、partial errors、401 只重登一次。

v0.2.1 起 CA+US 双国；其后新增 AU，且 US/AU 为上游随机分配
（不暴露候选号码、每国至多 1 个随机项），CA 仍为选号。上游对 US/AU
的 getPhoneNumber 抛「将为用户随机分配号码」提示而非返回候选：不算
失败，空号查套餐合成随机项（套餐查不到仍给、buy_price=None）。
全部 mock 上游（account_ops.get_client / login_account），不发真实请求。
"""
from __future__ import annotations

import time
from collections import Counter
from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.models import Account
from backend.app.routers import accounts as accounts_router
from backend.app.services.kitesim import ApiError
from backend.app.services.phone import is_random_assignment_notice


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
        self.package_phones: dict[str, list[str]] = {}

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
        self.package_phones.setdefault(country, []).append(phone_number)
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
    # limit 是选号国每国上限（CA 2 条）；US 随机分配至多 1 个随机项
    assert [item["country_code"] for item in data["items"]] == ["CA", "CA", "US"]
    assert data["items"][0]["phone_number"].startswith("1613555")
    assert data["items"][0]["assignment"] == "selected"
    us_item = data["items"][2]
    assert us_item["phone_number"] == ""
    assert us_item["phone_display"] == "随机分配"
    assert us_item["assignment"] == "random"
    assert us_item["buy_price"] == 1.0  # 首个候选的 buyPrice
    # 候选号码绝不暴露给前端
    assert "1212555" not in resp.text
    # 每国独立套餐（取该国首号复用；US 首号只作内部占位查套餐）
    assert data["items"][0]["packages"][0]["id"] == "ca-pkg"
    assert us_item["packages"][0]["id"] == "us-pkg"
    assert kite.package_calls == Counter({"CA": 1, "US": 1})
    assert kite.package_phones["US"] == ["12125550000"]
    assert data["countries"] == [
        {"country_code": "CA", "assignment": "selected",
         "available_count": 3, "count": 2, "error": None},
        {"country_code": "US", "assignment": "random",
         "available_count": 3, "count": 1, "error": None},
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
        assert item["assignment"] == "selected"
        assert item["packages"][0]["id"] == "ca-pkg"
        assert data["countries"] == [
            {"country_code": "CA", "assignment": "selected",
             "available_count": 2, "count": 2, "error": None}]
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
    assert data["countries"][0] == {"country_code": "CA", "assignment": "selected",
                                    "available_count": 1, "count": 1, "error": None}
    assert data["countries"][1]["country_code"] == "US"
    assert data["countries"][1]["assignment"] == "random"
    assert data["countries"][1]["available_count"] == 0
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


def test_three_countries_ca_selected_us_au_random_grouped(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite(
        {"CA": _numbers("1613555", 2), "US": _numbers("1212555", 5),
         "AU": _numbers("61412", 4)},
        {"CA": _packages("ca-pkg", 2.0), "US": _packages("us-pkg", 3.0),
         "AU": _packages("au-pkg", 4.0)},
    )
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US,AU"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    # CA 具体号码 + US/AU 各 1 个随机项，按请求顺序分组
    assert [(i["country_code"], i["assignment"]) for i in data["items"]] == [
        ("CA", "selected"), ("CA", "selected"),
        ("US", "random"), ("AU", "random")]
    for item in data["items"][2:]:
        assert item["phone_number"] == ""
        assert item["phone_display"] == "随机分配"
    assert data["items"][3]["packages"][0]["id"] == "au-pkg"
    # US/AU 候选号码不出现在响应任何位置
    assert "1212555" not in resp.text and "61412" not in resp.text
    assert data["countries"] == [
        {"country_code": "CA", "assignment": "selected",
         "available_count": 2, "count": 2, "error": None},
        {"country_code": "US", "assignment": "random",
         "available_count": 5, "count": 1, "error": None},
        {"country_code": "AU", "assignment": "random",
         "available_count": 4, "count": 1, "error": None},
    ]


def test_au_failure_is_partial_not_fatal(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite(
        {"CA": _numbers("1613555", 1), "US": _numbers("1212555", 2),
         "AU": ApiError(500, "au upstream down")},
        {"CA": _packages("ca-pkg", 2.0), "US": _packages("us-pkg", 3.0)},
    )
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US,AU"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert [i["country_code"] for i in data["items"]] == ["CA", "US"]
    au_meta = data["countries"][2]
    assert au_meta["country_code"] == "AU"
    assert au_meta["assignment"] == "random"
    assert au_meta["available_count"] == 0 and au_meta["count"] == 0
    assert "au upstream down" in au_meta["error"]


def test_random_country_without_candidates_uses_empty_phone_packages(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite(
        {"AU": [], "US": []},
        {"AU": [{"id": "au-pkg", "buyPrice": 5.0, "durationType": 1,
                 "durationValue": 1},
                {"id": "au-pkg-2", "buyPrice": 3.5, "durationType": 2,
                 "durationValue": 3}],
         "US": []},
    )
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "AU,US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    # AU 无候选但空号查到套餐 → 仍给随机项，buy_price 取最低套餐价；
    # US 无候选且无套餐 → 无 item（但不算 error）。
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert item["country_code"] == "AU" and item["assignment"] == "random"
    assert item["phone_number"] == "" and item["phone_display"] == "随机分配"
    assert item["buy_price"] == 3.5
    assert kite.package_phones == {"AU": [""], "US": [""]}
    assert data["countries"] == [
        {"country_code": "AU", "assignment": "random",
         "available_count": 0, "count": 1, "error": None},
        {"country_code": "US", "assignment": "random",
         "available_count": 0, "count": 0, "error": None},
    ]


def test_random_buy_price_falls_back_to_lowest_package(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite(
        {"AU": [{"phoneNumber": "61412345678"}]},  # 候选无 buyPrice
        {"AU": _packages("au-pkg", 4.5)},
    )
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "AU"})
    assert resp.status_code == 200, resp.text
    item = resp.json()["data"]["items"][0]
    assert item["buy_price"] == 4.5
    assert "61412345678" not in resp.text


# ------------------------------------------------ 随机分配提示（上游抛错）

_US_NOTICE = ApiError(500, "美国 US：将为用户随机分配号码")
_AU_NOTICE = ApiError(500, "澳大利亚 AU：将为用户随机分配号码")


@pytest.mark.parametrize("message,expected", [
    ("美国 US：将为用户随机分配号码", True),
    ("澳大利亚 AU：将为用户随机分配号码", True),
    ("A number will be randomly assigned to you", True),
    ("Random assignment for this country", True),
    ("random assign", True),
    ("The number is assigned randomly", True),
    ("us upstream down", False),
    ("随机失败，请重试", False),
    ("", False),
    (None, False),
])
def test_is_random_assignment_notice(message, expected):
    assert is_random_assignment_notice(message) is expected
    if message:
        assert is_random_assignment_notice(ApiError(500, message)) is expected


def test_random_assignment_notice_three_countries_no_error(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite(
        {"CA": _numbers("1613555", 2), "US": _US_NOTICE, "AU": _AU_NOTICE},
        {"CA": _packages("ca-pkg", 2.0), "US": _packages("us-pkg", 3.0),
         "AU": _packages("au-pkg", 4.0)},
    )
    logins = _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US,AU"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    # CA 正常选号；US/AU 随机分配提示合成随机项，不是拉取失败
    assert [(i["country_code"], i["assignment"]) for i in data["items"]] == [
        ("CA", "selected"), ("CA", "selected"),
        ("US", "random"), ("AU", "random")]
    us_item, au_item = data["items"][2], data["items"][3]
    for item in (us_item, au_item):
        assert item["phone_number"] == ""
        assert item["phone_display"] == "随机分配"
    assert us_item["packages"][0]["id"] == "us-pkg"
    assert us_item["buy_price"] == 3.0  # 空号查到的套餐价
    assert au_item["packages"][0]["id"] == "au-pkg"
    assert au_item["buy_price"] == 4.0
    # 套餐用空号码查询
    assert kite.package_phones["US"] == [""]
    assert kite.package_phones["AU"] == [""]
    assert data["countries"] == [
        {"country_code": "CA", "assignment": "selected",
         "available_count": 2, "count": 2, "error": None},
        {"country_code": "US", "assignment": "random",
         "available_count": 0, "count": 1, "error": None},
        {"country_code": "AU", "assignment": "random",
         "available_count": 0, "count": 1, "error": None},
    ]
    assert logins["count"] == 0  # 提示不是 401，不重登


def test_random_assignment_notice_without_packages_still_random_item(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite(
        {"US": _US_NOTICE, "AU": _AU_NOTICE},
        # US 套餐为空；AU 套餐查询非 401 失败：都仍给随机项
        {"US": [], "AU": ApiError(500, "packages down")},
    )
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "US,AU"})
    # 全部是随机提示不算全部失败，不能 502
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert [(i["country_code"], i["assignment"]) for i in data["items"]] == [
        ("US", "random"), ("AU", "random")]
    for item in data["items"]:
        assert item["phone_number"] == ""
        assert item["packages"] == []
        assert item["buy_price"] is None  # 价格未知，不编造 0
    assert [c["error"] for c in data["countries"]] == [None, None]
    assert [c["count"] for c in data["countries"]] == [1, 1]


def test_selected_country_random_notice_text_is_partial_error(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeKite(
        {"CA": ApiError(500, "加拿大 CA：将为用户随机分配号码"),
         "US": _numbers("1212555", 1)},
        {"US": _packages("us-pkg", 3.0)},
    )
    _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "CA,US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    # CA 是选号国：随机分配文案仍是真失败（partial），US 不受影响
    assert [i["country_code"] for i in data["items"]] == ["US"]
    ca_meta = data["countries"][0]
    assert ca_meta["assignment"] == "selected"
    assert ca_meta["count"] == 0
    assert "随机分配" in ca_meta["error"]
    assert data["countries"][1]["error"] is None
    # CA 没查套餐（号码拉取已失败）
    assert kite.package_calls == Counter({"US": 1})

    # 单独查 CA 遇此文案 → 全部失败 502
    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"country": "CA"})
    assert resp.status_code == 502, resp.text


def test_random_assignment_notice_package_401_relogins_and_retries(
        admin_client, monkeypatch):
    account_id = _make_account()
    attempts = {"packages": 0}

    def us_packages(country, phone_number):
        attempts["packages"] += 1
        if attempts["packages"] == 1:
            raise ApiError(401, "token expired")
        return _packages("us-pkg", 3.0)

    kite = FakeKite({"US": _US_NOTICE}, {"US": us_packages})
    logins = _install(monkeypatch, kite)

    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"country": "US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    # 套餐 401 仍走重登逻辑：重登一次后重试该国，随机项带套餐
    assert logins["count"] == 1
    assert kite.number_calls == Counter({"US": 2})
    assert kite.package_phones["US"] == ["", ""]
    assert data["items"][0]["assignment"] == "random"
    assert data["items"][0]["packages"][0]["id"] == "us-pkg"
    assert data["countries"][0]["error"] is None
