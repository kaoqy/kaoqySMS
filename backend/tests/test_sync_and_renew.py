"""同步上游订单 / 剩余天数 / 续费下单。"""
from __future__ import annotations

import json
import secrets
from datetime import timedelta

import pytest

from backend.app.db import session_scope
from backend.app.models import Account, Number, Order, OrderStatus
from backend.app.services import account_ops
from backend.app.services import order as order_service
from backend.app.services import sync as sync_service


def _email() -> str:
    return "sync" + secrets.token_hex(4) + "@example.com"


ORDER_RECORD = {
    "id": 555001,
    "orderNo": "SYNC-ORDER-1",
    "phoneNumber": "16134909999",
    "countryCode": "CA",
    "packageId": "1958014808238002177",
    "orderStatus": 2,
    "expireTime": (account_ops.utcnow() + timedelta(days=40)).strftime("%Y-%m-%dT%H:%M:%S"),
}


class FakeOrderKite:
    def __init__(self, records):
        self.records = records
        self.calls = 0

    def order_page(self, page=1, size=50, status=None, phone=""):
        self.calls += 1
        return {"records": list(self.records) if status == 2 else []}


@pytest.fixture()
def account_row():
    with session_scope() as db:
        acc = Account(email=_email(), status="active", password_enc="", token_enc="")
        db.add(acc)
        db.flush()
        return acc.id


def test_sync_imports_and_is_idempotent(monkeypatch, account_row):
    fake = FakeOrderKite([ORDER_RECORD])
    monkeypatch.setattr(sync_service.account_ops, "get_client", lambda acc: fake)

    with session_scope() as db:
        acc = db.get(Account, account_row)
        first = sync_service.sync_account_numbers(db, acc)
        assert first["imported"] == 1
        assert first["total"] == 1

        nums = db.query(Number).filter(Number.account_id == acc.id).all()
        assert len(nums) == 1
        assert nums[0].order_id == 555001
        assert nums[0].status == "active"

        second = sync_service.sync_account_numbers(db, acc)
        assert second["imported"] == 0          # 幂等
        assert second["updated"] == 0


def test_sync_updates_expire(monkeypatch, account_row):
    fake = FakeOrderKite([ORDER_RECORD])
    monkeypatch.setattr(sync_service.account_ops, "get_client", lambda acc: fake)
    with session_scope() as db:
        acc = db.get(Account, account_row)
        sync_service.sync_account_numbers(db, acc)

    longer = dict(ORDER_RECORD)
    longer["expireTime"] = (account_ops.utcnow() + timedelta(days=200)).strftime(
        "%Y-%m-%dT%H:%M:%S")
    fake2 = FakeOrderKite([longer])
    monkeypatch.setattr(sync_service.account_ops, "get_client", lambda acc: fake2)
    with session_scope() as db:
        acc = db.get(Account, account_row)
        res = sync_service.sync_account_numbers(db, acc)
        assert res["updated"] == 1
        n = db.query(Number).filter(Number.account_id == acc.id).one()
        assert (n.expire_at - account_ops.utcnow()).days > 150


def test_sync_skips_cancelled(monkeypatch, account_row):
    cancelled = dict(ORDER_RECORD)
    cancelled["orderStatus"] = 6
    fake = FakeOrderKite([cancelled])
    monkeypatch.setattr(sync_service.account_ops, "get_client", lambda acc: fake)
    with session_scope() as db:
        acc = db.get(Account, account_row)
        res = sync_service.sync_account_numbers(db, acc)
        assert res["imported"] == 0


def test_numbers_list_days_left_and_flags(admin_client):
    with session_scope() as db:
        acc = Account(email=_email(), status="active", password_enc="", token_enc="")
        db.add(acc)
        db.flush()
        soon = Number(account_id=acc.id, phone_number="16134908888",
                      phone_display="+1 6134908888", status="active",
                      expire_at=account_ops.local_naive() + timedelta(days=3))
        far = Number(account_id=acc.id, phone_number="16134907777",
                     phone_display="+1 6134907777", status="active",
                     expire_at=account_ops.local_naive() + timedelta(days=60))
        gone = Number(account_id=acc.id, phone_number="16134906666",
                      phone_display="+1 6134906666", status="expired",
                      expire_at=account_ops.local_naive() - timedelta(days=5))
        db.add_all([soon, far, gone])
        db.commit()
        ids = {"soon": soon.id, "far": far.id, "gone": gone.id}

    items = admin_client.get("/api/admin/numbers?page=1&size=200").json()["data"]["items"]
    by_id = {i["id"]: i for i in items}

    assert by_id[ids["soon"]]["days_left"] in (2, 3)
    assert by_id[ids["soon"]]["expiring_soon"] is True
    assert by_id[ids["soon"]]["renewable"] is True

    assert by_id[ids["far"]]["expiring_soon"] is False
    assert by_id[ids["far"]]["renewable"] is True

    assert by_id[ids["gone"]]["days_left"] < 0
    assert by_id[ids["gone"]]["renewable"] is False


class FakeRenewKite:
    def number_packages(self, country, phone):
        return [{"id": "1958014808238002177", "buyPrice": 1.0, "durationType": 2,
                 "durationValue": 3, "originalPrice": 15.8, "autoRenewPrice": 1.0},
                {"id": "1958014854161436673", "buyPrice": 28.8, "durationType": 3,
                 "durationValue": 6, "originalPrice": 0.0, "autoRenewPrice": 28.8}]

    def create_renewal_order(self, phone_number, package_id, country="CA", **kw):
        assert phone_number
        return {"orderNo": "RENEW-1", "id": 777, "paidAmount": 1.0, "currency": "USD"}

    def pay_methods(self, scene="H5"):
        return [{"id": 2, "transType": "ALIPAY_H5", "payChannelCode": "allinpay",
                 "walletType": "ALIPAYCN"}]

    def payment_create(self, body):
        assert body["transBusinessType"] == 1
        assert " " not in body["tradeInformation"]
        return {"returnCode": "0000", "outTransNo": "P_RENEW_1",
                "payInfo": json.dumps({
                    "action": "https://api-sea-global.alipayplus.com/gateway.do?_input_charset=UTF-8",
                    "method": "post", "total_fee": "7.75", "currency": "HKD",
                    "out_trade_no": "2026121200000001", "sign": "x"})}


def test_create_renewal_order(monkeypatch, admin_client):
    with session_scope() as db:
        acc = Account(email=_email(), status="active", password_enc="", token_enc="")
        db.add(acc)
        db.flush()
        n = Number(account_id=acc.id, phone_number="16134907519",
                   phone_display="+1 6134907519", status="active",
                   expire_at=account_ops.local_naive() + timedelta(days=88))
        db.add(n)
        db.commit()
        number_id = n.id

    fake = FakeRenewKite()
    monkeypatch.setattr(order_service, "_kite", lambda db, acc: fake)

    resp = admin_client.post(f"/api/admin/numbers/{number_id}/renew",
                             json={"package_id": "1958014808238002177"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["order_no"] == "RENEW-1"
    assert data["pay_url"].startswith("https://api-sea-global.alipayplus.com/gateway.do")
    assert data["channel_amount"] == 7.75

    with session_scope() as db:
        order = db.query(Order).filter(Order.order_no == "RENEW-1").one()
        assert order.status == OrderStatus.pending.value
        assert order.number_id == number_id
        assert order.out_trans_no == "P_RENEW_1"


def test_renew_options(monkeypatch, admin_client):
    with session_scope() as db:
        acc = Account(email=_email(), status="active", password_enc="", token_enc="")
        db.add(acc)
        db.flush()
        n = Number(account_id=acc.id, phone_number="16134907519",
                   phone_display="+1 6134907519", status="active",
                   expire_at=account_ops.local_naive() + timedelta(days=10))
        db.add(n)
        db.commit()
        number_id = n.id

    monkeypatch.setattr("backend.app.routers.numbers.account_ops.get_client",
                        lambda acc: FakeRenewKite())
    resp = admin_client.get(f"/api/admin/numbers/{number_id}/renew-options")
    assert resp.status_code == 200, resp.text
    packs = resp.json()["data"]["packages"]
    assert len(packs) == 2
    assert [p["recommended"] for p in packs] == [True, False]
    assert packs[0]["label"] == "季×3"
