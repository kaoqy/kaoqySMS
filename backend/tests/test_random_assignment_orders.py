"""US/AU 随机分配下单 + 支付确认同步实际号码（mock 上游，不打网络）。

契约：POST /api/admin/orders 的 phone_number 可选；CA 等选号国空号
422；US/AU 空号时内部拉候选首号作上游占位，上游抛「将为用户随机
分配号码」提示或无候选时以空号直接 buy（无套餐明确 NO_PACKAGE），
实际号码以 buy 响应 / 订单详情为准落库（可为空字符串）；支付确认时
详情号码与占位不同则同步 Number/Order。
"""
from __future__ import annotations

import json
from datetime import timedelta
from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.models import Account, Number, Order, OrderStatus
from backend.app.routers import accounts as accounts_router
from backend.app.services import account_ops
from backend.app.services import order as order_service
from backend.app.services.kitesim import ApiError
from backend.app.services.phone import format_phone_display


def _make_account() -> int:
    with session_scope() as db:
        account = Account(email=f"rand-{uuid4().hex}@example.test", status="active")
        db.add(account)
        db.commit()
        return account.id


class FakePurchaseKite:
    """下单链路假上游：候选/套餐/buy/详情/支付单，记录全部调用。"""

    def __init__(self, *, candidates=None, packages=None, buy_result=None,
                 detail=None):
        self.candidates = candidates or {}
        self.packages = packages if packages is not None else [
            {"id": "pkg-1", "buyPrice": 2.0, "durationType": 1, "durationValue": 1}]
        self.buy_result = buy_result or {}
        self.detail = detail or {}
        self.available_calls: list[str] = []
        self.package_calls: list[tuple[str, str]] = []
        self.buy_calls: list[tuple[str, str, str]] = []

    def available_numbers(self, country: str) -> list[dict]:
        self.available_calls.append(country)
        value = self.candidates.get(country, [])
        if isinstance(value, Exception):
            raise value
        return list(value)

    def number_packages(self, country: str, phone_number: str) -> list[dict]:
        self.package_calls.append((country, phone_number))
        return list(self.packages)

    def buy_number(self, country: str, phone_number: str, package_id: str) -> dict:
        self.buy_calls.append((country, phone_number, package_id))
        result = {"orderNo": f"R{uuid4().hex[:16]}", "paidAmount": 2.0}
        result.update(self.buy_result)
        return result

    def order_detail(self, order_no: str) -> dict:
        return dict(self.detail)

    def pay_methods(self, scene: str = "H5") -> list[dict]:
        return [{"id": 2}]

    def payment_create(self, body: dict) -> dict:
        return {"returnCode": "0000", "outTransNo": f"P_{uuid4().hex[:12]}",
                "payInfo": json.dumps(
                    {"action": "https://payments.invalid/?a=1",
                     "total_fee": "15.50", "currency": "HKD"})}


def _install(monkeypatch, kite: FakePurchaseKite) -> None:
    monkeypatch.setattr(order_service, "_kite", lambda db, acc, **kw: kite)


def _db_number_order(number_id: int, order_no: str):
    with session_scope() as db:
        number = db.get(Number, number_id)
        order = db.query(Order).filter(Order.order_no == order_no).one()
        return (number.phone_number, number.phone_display, number.country_code,
                order.phone_number)


@pytest.mark.parametrize("country,placeholder,actual,display", [
    ("US", "12125550000", "12125550199", "+1 2125550199"),
    ("AU", "61412000000", "61412345678", "+61 412 345 678"),
])
def test_random_country_empty_phone_order_uses_placeholder_and_stores_actual(
        admin_client, monkeypatch, country, placeholder, actual, display):
    account_id = _make_account()
    kite = FakePurchaseKite(
        candidates={country: [{"phoneNumber": placeholder, "buyPrice": 2.0},
                              {"phoneNumber": "19999999999", "buyPrice": 2.0}]},
        buy_result={"phoneNumber": actual, "countryCode": country},
        detail={"id": 777},
    )
    _install(monkeypatch, kite)

    # 完全省略 phone_number（前端随机项下单形态）
    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": country, "package_id": "pkg-1"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["assignment"] == "random"
    assert data["country_code"] == country
    assert data["phone_number"] == actual
    assert data["phone_display"] == display
    # 占位号只传给上游套餐/buy，不落库、不回前端
    assert kite.available_calls == [country]
    assert kite.package_calls == [(country, placeholder)]
    assert kite.buy_calls == [(country, placeholder, "pkg-1")]
    assert placeholder not in resp.text
    assert _db_number_order(data["number_id"], data["order_no"]) == (
        actual, display, country, actual)


@pytest.mark.parametrize("country", ["CA", "GB"])
def test_selected_country_empty_phone_rejected_422(admin_client, monkeypatch, country):
    account_id = _make_account()
    kite = FakePurchaseKite()
    _install(monkeypatch, kite)

    for body in ({"account_id": account_id, "country": country},
                 {"account_id": account_id, "country": country, "phone_number": ""},
                 {"account_id": account_id, "country": country, "phone_number": None}):
        resp = admin_client.post("/api/admin/orders", json=body)
        assert resp.status_code == 422, resp.text
        error = resp.json()["error"]
        assert error["code"] == "VALIDATION"
        assert "phone_number" in error["message"]
    # 校验在打上游之前完成
    assert kite.available_calls == [] and kite.package_calls == []
    assert kite.buy_calls == []


def test_random_country_with_explicit_number_still_compatible(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakePurchaseKite(
        buy_result={"phoneNumber": "12125550199", "countryCode": "US"},
        detail={"id": 778})
    _install(monkeypatch, kite)

    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "US",
        "phone_number": "12125550000", "package_id": "pkg-1"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["assignment"] == "random"
    assert data["phone_number"] == "12125550199"
    # 带具体号码时不再内部拉候选，该号直接作占位
    assert kite.available_calls == []
    assert kite.buy_calls == [("US", "12125550000", "pkg-1")]


def test_random_country_no_candidates_buys_with_empty_phone(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakePurchaseKite(
        candidates={"AU": []},  # 无候选但有套餐：空号直接下单
        buy_result={"phoneNumber": "61412345678", "countryCode": "AU"},
        detail={"id": 782})
    _install(monkeypatch, kite)

    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "AU", "phone_number": ""})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["assignment"] == "random"
    assert data["phone_number"] == "61412345678"
    assert kite.package_calls == [("AU", "")]  # 套餐查询用空号
    assert kite.buy_calls == [("AU", "", "pkg-1")]  # buy 传空号，上游随机分配
    assert _db_number_order(data["number_id"], data["order_no"]) == (
        "61412345678", "+61 412 345 678", "AU", "61412345678")


@pytest.mark.parametrize("country,notice,actual,display", [
    ("US", "美国 US：将为用户随机分配号码", "12125550199", "+1 2125550199"),
    ("AU", "澳大利亚 AU：将为用户随机分配号码", "61412345678", "+61 412 345 678"),
])
def test_random_assignment_notice_order_buys_empty_phone(
        admin_client, monkeypatch, country, notice, actual, display):
    account_id = _make_account()
    kite = FakePurchaseKite(
        candidates={country: ApiError(500, notice)},
        buy_result={"phoneNumber": actual, "countryCode": country},
        detail={"id": 783})
    _install(monkeypatch, kite)

    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": country, "package_id": "pkg-1"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["assignment"] == "random"
    assert data["country_code"] == country
    assert data["phone_number"] == actual  # buy 响应实际号码落库
    assert data["phone_display"] == display
    assert kite.available_calls == [country]
    assert kite.package_calls == [(country, "")]
    assert kite.buy_calls == [(country, "", "pkg-1")]
    assert _db_number_order(data["number_id"], data["order_no"]) == (
        actual, display, country, actual)


def test_random_assignment_notice_without_packages_no_package_error(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakePurchaseKite(
        candidates={"US": ApiError(500, "美国 US：将为用户随机分配号码")},
        packages=[])
    _install(monkeypatch, kite)

    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "US", "phone_number": ""})
    assert resp.status_code == 409, resp.text
    error = resp.json()["error"]
    assert error["code"] == "NO_PACKAGE"
    assert "US" in error["message"]
    assert kite.package_calls == [("US", "")]
    assert kite.buy_calls == []  # 无套餐不下单


def test_actual_phone_falls_back_to_detail_then_placeholder(
        admin_client, monkeypatch):
    account_id = _make_account()
    # buy 响应无 phoneNumber → 取订单详情
    kite = FakePurchaseKite(
        candidates={"AU": [{"phoneNumber": "61412000000", "buyPrice": 2.0}]},
        buy_result={"paidAmount": 2.0},
        detail={"id": 779, "phoneNumber": "61498765432", "countryCode": "AU"})
    _install(monkeypatch, kite)
    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "AU"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["phone_number"] == "61498765432"
    assert data["phone_display"] == "+61 498 765 432"
    assert _db_number_order(data["number_id"], data["order_no"])[0] == "61498765432"

    # buy 与详情都无号码 → 落占位号
    kite2 = FakePurchaseKite(
        candidates={"US": [{"phoneNumber": "12125550000", "buyPrice": 2.0}]},
        detail={"id": 780})
    _install(monkeypatch, kite2)
    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["phone_number"] == "12125550000"
    assert data["assignment"] == "random"


def test_ca_selected_order_assignment_selected(admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakePurchaseKite(
        buy_result={"phoneNumber": "16135550123", "countryCode": "CA"},
        detail={"id": 781})
    _install(monkeypatch, kite)

    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "CA",
        "phone_number": "16135550123", "package_id": "pkg-1"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["assignment"] == "selected"
    assert data["country_code"] == "CA"
    assert data["phone_display"] == "+1 6135550123"
    assert kite.available_calls == []


class FakeCheckKite:
    def __init__(self, detail: dict):
        self.detail = detail

    def payment_query(self, *args, **kwargs):
        return {"returnCode": "0000", "resultCode": "0000"}

    def order_detail(self, order_no: str) -> dict:
        return dict(self.detail)


def _make_pending_order(*, country: str, placeholder: str, display: str):
    with session_scope() as db:
        account = Account(email=f"chk-{uuid4().hex}@example.test", status="active")
        db.add(account)
        db.flush()
        order_no = f"C{uuid4().hex[:16]}"
        number = Number(account_id=account.id, country_code=country,
                        phone_number=placeholder, phone_display=display,
                        order_no=order_no, status="unpaid")
        db.add(number)
        db.flush()
        order = Order(account_id=account.id, number_id=number.id,
                      phone_number=placeholder, order_no=order_no,
                      package_id="pkg-1", amount=2.0, currency="USD",
                      status=OrderStatus.pending.value,
                      out_trans_no=f"P_{uuid4().hex[:12]}",
                      expire_at=account_ops.local_naive() + timedelta(minutes=20))
        db.add(order)
        db.commit()
        return number.id, order_no


def test_check_paid_syncs_actual_phone_from_detail(monkeypatch):
    number_id, order_no = _make_pending_order(
        country="AU", placeholder="61412000000", display="+61 412 000 000")
    fake = FakeCheckKite({"orderStatus": 2, "id": 9001,
                          "phoneNumber": "61412345678", "countryCode": "AU"})
    monkeypatch.setattr(order_service, "_kite", lambda db, acc, **kw: fake)
    monkeypatch.setattr(order_service.sms_service, "restart_schedule",
                        lambda number_id: None)

    with session_scope() as db:
        result = order_service.check_paid(db, order_no)
    assert result["status"] == "paid"
    assert result["number"]["phone_number"] == "61412345678"
    assert result["number"]["phone_display"] == "+61 412 345 678"
    assert result["number"]["country_code"] == "AU"
    assert result["number"]["assignment"] == "random"
    # Number 与 Order 都从占位号同步到实际号码
    assert _db_number_order(number_id, order_no) == (
        "61412345678", "+61 412 345 678", "AU", "61412345678")


def test_check_paid_syncs_country_change_from_detail(monkeypatch):
    number_id, order_no = _make_pending_order(
        country="US", placeholder="12125550000", display="+1 2125550000")
    fake = FakeCheckKite({"orderStatus": 2, "id": 9002,
                          "phoneNumber": "61412345678", "countryCode": "AU"})
    monkeypatch.setattr(order_service, "_kite", lambda db, acc, **kw: fake)
    monkeypatch.setattr(order_service.sms_service, "restart_schedule",
                        lambda number_id: None)

    with session_scope() as db:
        result = order_service.check_paid(db, order_no)
    assert result["status"] == "paid"
    assert _db_number_order(number_id, order_no) == (
        "61412345678", "+61 412 345 678", "AU", "61412345678")


def test_format_phone_display_by_country():
    assert format_phone_display("16134907519", "CA") == "+1 6134907519"
    assert format_phone_display("12125550199", "US") == "+1 2125550199"
    assert format_phone_display("61412345678", "AU") == "+61 412 345 678"
    assert format_phone_display("0412345678", "AU") == "+61 412 345 678"
    assert format_phone_display("+61 412 345 678", "AU") == "+61 412 345 678"
    assert format_phone_display("", "AU") == ""


class FakeNoticeChainKite:
    """选号+下单+支付确认全链路假上游：available 抛随机分配提示。"""

    def __init__(self):
        self.available_calls: list[str] = []
        self.package_calls: list[tuple[str, str]] = []
        self.buy_calls: list[tuple[str, str, str]] = []
        self._details = [
            {"id": 9101},  # create_order 内的订单详情
            {"orderStatus": 2, "id": 9101,  # check_paid 的订单详情
             "phoneNumber": "61498765432", "countryCode": "AU"},
        ]

    def available_numbers(self, country: str) -> list[dict]:
        self.available_calls.append(country)
        raise ApiError(500, "澳大利亚 AU：将为用户随机分配号码")

    def number_packages(self, country: str, phone_number: str) -> list[dict]:
        self.package_calls.append((country, phone_number))
        return [{"id": "pkg-1", "buyPrice": 2.0,
                 "durationType": 1, "durationValue": 1}]

    def buy_number(self, country: str, phone_number: str, package_id: str) -> dict:
        self.buy_calls.append((country, phone_number, package_id))
        return {"orderNo": f"R{uuid4().hex[:16]}", "paidAmount": 2.0,
                "phoneNumber": "61412345678", "countryCode": "AU"}

    def order_detail(self, order_no: str) -> dict:
        return dict(self._details.pop(0) if len(self._details) > 1
                    else self._details[0])

    def pay_methods(self, scene: str = "H5") -> list[dict]:
        return [{"id": 2}]

    def payment_create(self, body: dict) -> dict:
        return {"returnCode": "0000", "outTransNo": f"P_{uuid4().hex[:12]}",
                "payInfo": json.dumps(
                    {"action": "https://payments.invalid/?a=1",
                     "total_fee": "15.50", "currency": "HKD"})}

    def payment_query(self, *args, **kwargs):
        return {"returnCode": "0000", "resultCode": "0000"}


def test_random_notice_full_chain_available_order_check_paid(
        admin_client, monkeypatch):
    account_id = _make_account()
    kite = FakeNoticeChainKite()
    monkeypatch.setattr(accounts_router.account_ops, "get_client",
                        lambda account: kite)
    _install(monkeypatch, kite)
    monkeypatch.setattr(order_service.sms_service, "restart_schedule",
                        lambda number_id: None)

    # 1) 选号：上游抛随机分配提示 → 随机项无 error，套餐空号填充
    resp = admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers",
        params={"countries": "AU"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["countries"][0]["error"] is None
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert item["assignment"] == "random" and item["phone_number"] == ""
    assert item["packages"][0]["id"] == "pkg-1"
    assert kite.package_calls == [("AU", "")]

    # 2) 下单：available 再抛提示 → 空号查套餐、buy 传空号，
    #    buy 响应实际号码落库
    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "AU",
        "phone_number": item["phone_number"], "package_id": "pkg-1"})
    assert resp.status_code == 200, resp.text
    order = resp.json()["data"]
    assert kite.buy_calls == [("AU", "", "pkg-1")]
    assert kite.package_calls == [("AU", ""), ("AU", "")]
    assert order["phone_number"] == "61412345678"
    assert _db_number_order(order["number_id"], order["order_no"]) == (
        "61412345678", "+61 412 345 678", "AU", "61412345678")

    # 3) 支付确认：详情号码为准同步 Number/Order
    with session_scope() as db:
        result = order_service.check_paid(db, order["order_no"])
    assert result["status"] == "paid"
    assert result["number"]["phone_number"] == "61498765432"
    assert result["number"]["phone_display"] == "+61 498 765 432"
    assert result["number"]["assignment"] == "random"
    assert _db_number_order(order["number_id"], order["order_no"]) == (
        "61498765432", "+61 498 765 432", "AU", "61498765432")


def test_random_notice_empty_placeholder_stored_then_synced_on_paid(
        admin_client, monkeypatch):
    account_id = _make_account()
    # buy 响应与下单详情都无号码 → 空字符串落库，展示「随机分配」
    kite = FakePurchaseKite(
        candidates={"US": ApiError(500, "美国 US：将为用户随机分配号码")},
        buy_result={"paidAmount": 2.0}, detail={"id": 784})
    _install(monkeypatch, kite)

    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "country": "US"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["phone_number"] == ""
    assert data["phone_display"] == "随机分配"
    assert kite.buy_calls == [("US", "", "pkg-1")]
    assert _db_number_order(data["number_id"], data["order_no"]) == (
        "", "随机分配", "US", "")

    # 支付确认时详情给出实际号码 → 同步落库
    fake = FakeCheckKite({"orderStatus": 2, "id": 784,
                          "phoneNumber": "12125550199", "countryCode": "US"})
    monkeypatch.setattr(order_service, "_kite", lambda db, acc, **kw: fake)
    monkeypatch.setattr(order_service.sms_service, "restart_schedule",
                        lambda number_id: None)
    with session_scope() as db:
        result = order_service.check_paid(db, data["order_no"])
    assert result["status"] == "paid"
    assert result["number"]["phone_number"] == "12125550199"
    assert _db_number_order(data["number_id"], data["order_no"]) == (
        "12125550199", "+1 2125550199", "US", "12125550199")
