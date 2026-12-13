"""Offline tests for claiming a prepaid line and isolating phone/SMS data."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.db import session_scope
from backend.app.expiry import shanghai_now, storage_time
from backend.app.main import app
from backend.app.models import (
    Account,
    Number,
    Order,
    RedeemCode,
    Sms,
    TelegramBinding,
    User,
    UserRedemption,
)
from backend.app.routers import site
from backend.app.security import mask_phone
from backend.app.services import notify, sms
from backend.app.traffic import RateLimiter

CODES = "/api/admin/redeem/redeem-codes"
REDEEM = "/api/site/redeem"
PASSWORD = "local-redeem-test"


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(site, "_limiter", RateLimiter())


def sign_up(client):
    username = f"line-{uuid4().hex[:10]}"
    body = {"username": username, "password": PASSWORD}
    assert client.post("/api/site/register", json=body).status_code == 201
    assert client.post("/api/site/login", json=body).status_code == 200
    return username


def new_number(*, public=False, status="active", package="pack_demo", expiry_days=45, country="CA"):
    with session_scope() as db:
        account = Account(email=f"prepaid-{uuid4().hex}@example.test")
        db.add(account)
        db.flush()
        phone = f"1613555{int(uuid4().hex[:8], 16) % 10000:04d}"
        number = Number(account_id=account.id, status=status, is_public=public, phone_number=phone,
                        phone_display=f"+1 613 {phone[-7:-4]} {phone[-4:]}", country_code=country,
                        label=f"private operator note {phone}", package_id=package, order_id=27,
                        expire_at=storage_time(shanghai_now() + timedelta(days=expiry_days)))
        db.add(number)
        db.flush()
        return number.id, number.public_slug, phone


def generate(admin_client, **kwargs):
    response = admin_client.post(CODES, json=kwargs)
    assert response.status_code == 201, response.text
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()["data"]["codes"]


def test_purchase_is_local_private_and_idempotent(admin_client, monkeypatch):
    username = sign_up(admin_client)
    number_id, slug, phone = new_number()
    _, public_slug, _ = new_number(public=True)
    _, expired_slug, _ = new_number(expiry_days=-1)
    _, soon_slug, _ = new_number(expiry_days=20)
    _, exact_slug, _ = new_number(expiry_days=30)
    _, unpaid_slug, _ = new_number(status="unpaid")
    with session_scope() as db:
        orders_before = db.query(Order).count()
        db.add(Sms(number_id=number_id, remote_id="past", content="HISTORICAL_OPERATOR_ONLY"))

    def not_called(*a, **kw):
        pytest.fail("Site browsing and redemption must not touch the upstream")

    monkeypatch.setattr(sms, "fetch_and_store", not_called)
    listing = admin_client.get("/api/site/available-numbers?country=CA&size=100")
    assert listing.status_code == 200
    rows = {n["id"]: n for n in listing.json()["data"]["items"]}
    assert all(s not in rows for s in (public_slug, expired_slug, soon_slug, exact_slug, unpaid_slug))
    assert rows[slug]["phone_masked"] == mask_phone(phone)
    assert phone not in listing.text and "phone_number" not in rows[slug] and rows[slug]["label"] is None
    code, = generate(admin_client, package_id="pack_demo", duration_days=30)
    masked = admin_client.get(CODES).json()["data"]["items"][0]
    assert masked["code_masked"].startswith(code[:4]) and masked["code_masked"].endswith(code[-4:])
    assert code not in admin_client.get(CODES).text
    success = admin_client.post(REDEEM, json={"number_id": slug, "code": code.lower()})
    assert success.status_code == 200
    bought = success.json()["data"]
    assert bought["number_id"] == number_id and bought["sms_count"] == 0
    replay = admin_client.post(REDEEM, json={"number_id": slug, "code": code}).json()["data"]
    assert replay["order_no"] == bought["order_no"] and replay["already_redeemed"]
    assert admin_client.get(f"/api/public/numbers/{slug}").status_code == 404
    assert admin_client.patch(f"/api/admin/numbers/{number_id}", json={"is_public": True}).status_code == 409
    with session_scope() as db:
        db.get(Number, number_id).expire_at = storage_time(shanghai_now() + timedelta(days=20))
    renewal = admin_client.get(f"/api/admin/numbers/{number_id}").json()["data"]
    assert renewal["renewal_pending"] is True
    assert "续费" in renewal["renewal_hint"]
    mine = admin_client.get("/api/site/my/numbers").json()["data"]["items"]
    assert mine[0]["phone_number"] == phone
    assert listed_order(admin_client, username)["order_no"] == bought["order_no"]
    records = admin_client.get("/api/site/my/redemptions").json()["data"]
    assert records["total"] == 1 and records["items"][0]["phone_masked"] == mask_phone(phone)
    with session_scope() as db:
        user = db.query(User).filter_by(username=username).one()
        assert db.get(Number, number_id).owner_user_id == user.id
        assert db.get(RedeemCode, masked["id"]).used_count == 1
        assert db.query(Order).count() == orders_before
        db.add(Sms(number_id=number_id, owner_user_id=user.id, content="PRIVATE_ONLY", remote_id="new"))
    assert admin_client.get(f"/api/site/my/numbers/{number_id}/sms").json()["data"]["total"] == 1
    # v0.1.6：前台“刷新”会绕过后台轮询即时抓取一次；这里用空实现验证路由与会话。
    monkeypatch.setattr(sms, "fetch_and_store", lambda *args, **kwargs: 0)
    refreshed = admin_client.post(f"/api/site/my/numbers/{number_id}/refresh")
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["data"]["refreshed"] is True
    assert refreshed.json()["data"]["items"][0]["content"] == "PRIVATE_ONLY"
    assert "HISTORICAL_OPERATOR_ONLY" not in refreshed.text
    assert refreshed.headers["Cache-Control"] == "no-store"
    with TestClient(app) as other:
        sign_up(other)
        assert other.get("/api/site/my/numbers").json()["data"]["total"] == 0
        assert other.get(f"/api/site/my/numbers/{number_id}/sms").status_code == 404
        assert other.post(f"/api/site/my/numbers/{number_id}/refresh").status_code == 404


def listed_order(client, query):
    resp = client.get("/api/admin/site-orders", params={"q": query})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["total"] == 1
    return data["items"][0]


def test_expiry_disable_and_package_mismatch(admin_client):
    sign_up(admin_client)
    _, slug, _ = new_number()
    assert admin_client.post(CODES, json={"expires_at": "2000-01-01T00:00"}).status_code == 422
    code, = generate(admin_client, package_id="other", expires_at="2099-03-01T11:23")
    assert admin_client.post(REDEEM, json={"number_id": slug, "code": code}).json()["error"]["code"] == "PACKAGE_MISMATCH"
    row = admin_client.get(CODES).json()["data"]["items"][0]
    assert row["expires_at"] == "2099-03-01T11:23:00+08:00"
    assert row["used_count"] == 0
    url = f"{CODES}/{row['id']}"
    assert admin_client.patch(url, json={"expires_at": None}).json()["data"]["expires_at"] is None
    assert admin_client.delete(url).status_code == 200
    assert admin_client.post(REDEEM, json={"number_id": slug, "code": code}).json()["error"]["code"] == "CODE_UNAVAILABLE"


@pytest.mark.parametrize("same_number", [False, True])
def test_concurrent_redemption_never_oversells(admin_client, same_number):
    # Two simultaneous requests share either the stock (two codes) or the code's last use (two lines).
    _, first_slug, _ = new_number()
    second_slug = first_slug if same_number else new_number()[1]
    codes = generate(admin_client, count=2 if same_number else 1)
    with TestClient(app) as buyer1, TestClient(app) as buyer2:
        sign_up(buyer1)
        sign_up(buyer2)
        barrier = Barrier(2)

        def claim(args):
            buyer, slug, code = args
            barrier.wait(timeout=10)
            return buyer.post(REDEEM, json={"number_id": slug, "code": code}).status_code

        with ThreadPoolExecutor(2) as pool:
            result = list(pool.map(claim, [(buyer1, first_slug, codes[0]), (buyer2, second_slug, codes[-1])]))
    assert sorted(result) == [200, 409]
    with session_scope() as db:
        rows = db.query(RedeemCode).filter(RedeemCode.code.in_([site.redemptions.code_digest(c) for c in codes])).all()
        assert sum(row.used_count for row in rows) == 1
        assert db.query(UserRedemption).filter(UserRedemption.code_id.in_([r.id for r in rows])).count() == 1


def test_background_sms_assigns_only_new_messages_and_dedupes_each_push(admin_client, monkeypatch):
    username = sign_up(admin_client)
    number_id, slug, _ = new_number()
    code, = generate(admin_client)
    assert admin_client.post(REDEEM, json={"number_id": slug, "code": code}).status_code == 200
    token = "87654321:local_shared_token_000000"
    with session_scope() as db:
        user = db.query(User).filter_by(username=username).one()
        db.add(TelegramBinding(user_id=user.id, chat_id="123", bot_id=token.partition(":")[0]))
    called = []

    def send(token, chat, text):
        called.append((token, chat, text))
        return True

    class FakeKite:
        def sms(self, order_id, phone):
            now = shanghai_now()
            return {"noteList": [
                {"id": "old", "content": "older message", "sendTime": (now - timedelta(hours=1)).isoformat()},
                {"id": "new", "content": "assigned message", "sendTime": (now + timedelta(seconds=2)).isoformat()},
            ]}

    monkeypatch.setattr(notify, "shared_bot", lambda: notify.BotConfig(
        token, admin_chat="-555", number_ids=frozenset({number_id})))
    monkeypatch.setattr(notify, "send_via", send)
    with session_scope() as db:
        assert sms.fetch_and_store(db, db.get(Number, number_id), kite=FakeKite()) == 2
        assert sms.fetch_and_store(db, db.get(Number, number_id), kite=FakeKite()) == 0
        rows = {row.remote_id: row for row in db.query(Sms).filter_by(number_id=number_id).all()}
        assert rows["old"].pushed_at and not rows["old"].owner_pushed_at
        assert rows["new"].pushed_at and rows["new"].owner_pushed_at
    assert all(t == token for t, _, _ in called)
    assert [chat for _, chat, text in called if "assigned message" in text] == ["-555", "123"]
    assert [chat for _, chat, text in called if "older message" in text] == ["-555"]
    data = admin_client.get(f"/api/site/my/numbers/{number_id}/sms").json()["data"]
    assert data["total"] == 1 and data["items"][0]["content"] == "assigned message"
