"""Mock SMS orderInfo and SQLite expiry sweep; no upstream calls."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.models import Account, Number
from backend.app.services import sms


@pytest.fixture()
def saved_number():
    with session_scope() as db:
        account = Account(email=f"sms-{uuid4().hex}@example.test")
        db.add(account)
        db.flush()
        number = Number(account_id=account.id, phone_number="16135550123", status="active",
                        order_no="FIRST", order_id=123)
        db.add(number)
        db.flush()
        return number.id


def test_sms_metadata_only_extends_matching_paid_order(saved_number, monkeypatch):
    monkeypatch.setattr(sms, "shanghai_now", lambda: datetime(2040, 1, 2))

    class FakeKite:
        order_info = {"id": "123", "orderStatus": 2,
                      "serviceExpireTime": "2040-02-01T16:00:00Z",
                      "expireTime": "2040-01-20T00:00:00"}

        def sms(self, order_id, phone_number):
            assert order_id == 123 and phone_number == "16135550123"
            return {"orderInfo": self.order_info, "noteList": []}

    with session_scope() as db:
        kite = FakeKite()
        number = db.get(Number, saved_number)
        sms.fetch_and_store(db, number, kite=kite, notify_new=False)
        assert number.expire_at == datetime(2040, 2, 2)
        kite.order_info["serviceExpireTime"] = "2040-01-21T00:00:00"
        sms.fetch_and_store(db, number, kite=kite, notify_new=False)
        assert number.expire_at == datetime(2040, 2, 2)
        kite.order_info.update(id=922, serviceExpireTime="2040-05-01T00:00:00")
        sms.fetch_and_store(db, number, kite=kite, notify_new=False)
        assert number.expire_at == datetime(2040, 2, 2)
        kite.order_info.update(id=123, orderStatus=1)
        sms.fetch_and_store(db, number, kite=kite, notify_new=False)
        assert number.expire_at == datetime(2040, 2, 2)


def test_sweep_uses_shanghai_storage_and_exact_boundary(saved_number, monkeypatch):
    now = datetime(2040, 1, 1, 16, tzinfo=timezone.utc)
    monkeypatch.setattr(sms, "shanghai_now", lambda: now)
    with session_scope() as db:
        number = db.get(Number, saved_number)
        number.expire_at = datetime(2040, 1, 2, 0, 0, 0, 1)
        db.commit()
        sms.expire_stale(db)
        db.refresh(number)
        assert number.status == "active"
        now += timedelta(microseconds=1)
        sms.expire_stale(db)
        db.refresh(number)
        assert number.status == "expired"
