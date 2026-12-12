"""支付判定状态机（PROMPT.md §8.6）：mock 上游，不打网络。"""
from __future__ import annotations

from datetime import timedelta

import pytest

from backend.app.db import session_scope
from backend.app.models import Account, Number, Order, OrderStatus
from backend.app.services import account_ops
from backend.app.services import order as order_service


class FakeKite:
    def __init__(self, query_result, detail=None, detail_error=False):
        self.query_result = query_result
        self.detail = detail or {}
        self.detail_error = detail_error
        self.deleted = []

    def payment_query(self, *a, **kw):
        return self.query_result

    def order_detail(self, order_no):
        if self.detail_error:
            raise RuntimeError("boom")
        return self.detail

    def delete_order(self, order_id):
        self.deleted.append(order_id)
        return None


@pytest.fixture()
def order_row():
    with session_scope() as db:
        acc = Account(email=f"t{account_ops.utcnow().timestamp()}@x.com",
                      status="active", password_enc="", token_enc="")
        db.add(acc)
        db.flush()
        number = Number(account_id=acc.id, phone_number="16134907519",
                        phone_display="+1 6134907519", status="unpaid")
        db.add(number)
        db.flush()
        order = Order(account_id=acc.id, number_id=number.id,
                      phone_number="16134907519", order_no=f"T{int(account_ops.utcnow().timestamp()*1000)}",
                      package_id="1958014808238002177", amount=1.0, currency="USD",
                      status=OrderStatus.pending.value, out_trans_no="P_TEST_1",
                      expire_at=account_ops.local_naive() + timedelta(minutes=20))
        db.add(order)
        db.flush()
        return {"order_no": order.order_no, "account_id": acc.id, "number_id": number.id}


def _patch_kite(monkeypatch, fake):
    monkeypatch.setattr(order_service, "_kite", lambda db, acc: fake)
    monkeypatch.setattr(order_service.sms_service, "fetch_and_store",
                        lambda *a, **kw: 0)
    monkeypatch.setattr(order_service.notify, "push_order_paid", lambda *a, **kw: True)


def test_paid_path(monkeypatch, order_row):
    fake = FakeKite({"returnCode": "0000", "resultCode": "0000"},
                    detail={"orderStatus": 2, "id": 103588,
                            "expireTime": "2027-03-11T21:17:55",
                            "channelPayAmount": 7.75, "channelCurrency": "HKD"})
    _patch_kite(monkeypatch, fake)
    with session_scope() as db:
        result = order_service.check_paid(db, order_row["order_no"])
        assert result["status"] == "paid"
        assert result["number"]["status"] == "active"
        order = db.query(Order).filter(Order.order_no == order_row["order_no"]).one()
        assert order.status == "paid"
        assert order.channel_currency == "HKD"


def test_pending_path(monkeypatch, order_row):
    _patch_kite(monkeypatch, FakeKite({"returnCode": "0000", "resultCode": "P000"}))
    with session_scope() as db:
        result = order_service.check_paid(db, order_row["order_no"])
        assert result["status"] == "pending"


def test_failed_path(monkeypatch, order_row):
    _patch_kite(monkeypatch, FakeKite({"returnCode": "0000", "resultCode": "9996"}))
    with session_scope() as db:
        result = order_service.check_paid(db, order_row["order_no"])
        assert result["status"] == "failed"


def test_expired_path(monkeypatch, order_row):
    _patch_kite(monkeypatch, FakeKite({"returnCode": "0000", "resultCode": "0000"}))
    with session_scope() as db:
        order = db.query(Order).filter(Order.order_no == order_row["order_no"]).one()
        order.expire_at = account_ops.local_naive() - timedelta(minutes=1)
        db.flush()
        result = order_service.check_paid(db, order_row["order_no"])
        assert result["status"] == "expired"


def test_pay_body_trade_information_is_compact():
    from backend.app.services.kitesim import KitesimService

    body = KitesimService.build_payment_body(
        order_no="X", amount=1.0,
        pay_method={"transType": "ALIPAY_H5", "payChannelCode": "allinpay",
                    "walletType": "ALIPAYCN"}, goods_detail="number")
    assert body["transBusinessType"] == 1
    assert " " not in body["tradeInformation"]
    assert body["tradeInformation"] == '{"business_type":"5","other_business_type":"number"}'
