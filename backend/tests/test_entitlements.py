"""v0.1.6: 站点使用期与上游真实服务期分离、续期与管理员提醒。"""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.expiry import shanghai_now, storage_time
from backend.app.models import Account, Number, User, UserRedemption
from backend.app.routers import site
from backend.app.services import entitlements
from backend.app.traffic import RateLimiter

CODES = "/api/admin/redeem/redeem-codes"
PASSWORD = "local-entitlement-test"


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(site, "_limiter", RateLimiter())


def sign_up(client):
    username = f"ent-{uuid4().hex[:10]}"
    body = {"username": username, "password": PASSWORD}
    assert client.post("/api/site/register", json=body).status_code == 201
    assert client.post("/api/site/login", json=body).status_code == 200
    return username


def new_number(*, expiry_days=45, status="active", package="pack_demo"):
    with session_scope() as db:
        account = Account(email=f"ent-{uuid4().hex}@example.test")
        db.add(account)
        db.flush()
        phone = f"1613555{int(uuid4().hex[:8], 16) % 10000:04d}"
        number = Number(account_id=account.id, status=status, is_public=False, phone_number=phone,
                        phone_display=f"+1 613 {phone[-7:-4]} {phone[-4:]}", country_code="CA",
                        package_id=package, order_id=27,
                        expire_at=storage_time(shanghai_now() + timedelta(days=expiry_days)))
        db.add(number)
        db.flush()
        return number.id, number.public_slug


def generate(admin_client, **kwargs):
    response = admin_client.post(CODES, json=kwargs)
    assert response.status_code == 201, response.text
    return response.json()["data"]["codes"]


def claim(admin_client, slug, *, days=30):
    code, = generate(admin_client, package_id="pack_demo", duration_days=days)
    response = admin_client.post("/api/site/redeem", json={"number_id": slug, "code": code})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_user_period_comes_from_code_not_upstream(admin_client):
    sign_up(admin_client)
    number_id, slug = new_number(expiry_days=45)
    bought = claim(admin_client, slug, days=30)
    assert bought["entitlement_days"] == 30
    # 兑换结果只返回站点使用期（约 30 天），绝不是上游的 45 天。
    with session_scope() as db:
        number = db.get(Number, number_id)
        expected = storage_time(shanghai_now() + timedelta(days=30))
        assert abs((number.user_expire_at - expected).total_seconds()) < 120
        assert number.expire_at > number.user_expire_at

    shop = admin_client.get("/api/site/available-numbers?size=100")
    assert shop.status_code == 200
    assert '"expire_at"' not in shop.text
    assert '"user_expire_at"' not in shop.text

    mine = admin_client.get("/api/site/my/numbers").json()["data"]["items"][0]
    assert 28 <= mine["days_left"] <= 30
    assert mine["service_state"] == "ok"
    assert mine["entitlement_active"] is True
    # 上游 45 天的日期不能出现在前台响应里。
    upstream_date = (shanghai_now() + timedelta(days=45)).date().isoformat()
    assert upstream_date not in admin_client.get("/api/site/my/numbers").text

    admin = admin_client.get(f"/api/admin/numbers/{number_id}").json()["data"]
    assert admin["user_expire_at"] and admin["expire_at"]
    assert admin["user_expire_at"] < admin["expire_at"]
    assert admin["needs_upstream_renewal"] is False


def test_renewal_extends_user_period_and_flags_real_renewal(admin_client):
    sign_up(admin_client)
    number_id, slug = new_number(expiry_days=40)
    claim(admin_client, slug, days=30)
    with session_scope() as db:
        upstream_before = db.get(Number, number_id).expire_at

    code, = generate(admin_client, package_id="pack_demo", duration_days=15)
    renewed = admin_client.post(f"/api/site/my/numbers/{number_id}/renew", json={"code": code})
    assert renewed.status_code == 200, renewed.text
    data = renewed.json()["data"]
    assert data["number_id"] == number_id and data["entitlement_days"] == 15
    with session_scope() as db:
        number = db.get(Number, number_id)
        assert number.expire_at == upstream_before
        expected = storage_time(shanghai_now() + timedelta(days=45))
        assert abs((number.user_expire_at - expected).total_seconds()) < 120
        receipts = db.query(UserRedemption).filter_by(number_id=number_id).all()
        assert [r.kind for r in receipts] == ["redeem", "renew"]
        assert receipts[1].days == 15 and receipts[1].expire_after == number.user_expire_at

    # 同码重放不会重复延长。
    replay = admin_client.post(f"/api/site/my/numbers/{number_id}/renew", json={"code": code})
    assert replay.status_code == 200 and replay.json()["data"]["already_renewed"]
    with session_scope() as db:
        assert db.query(UserRedemption).filter_by(number_id=number_id, kind="renew").count() == 1

    # 用户使用期 45 天已超过上游 40 天：管理端必须看到真实续费提醒。
    admin = admin_client.get(f"/api/admin/numbers/{number_id}").json()["data"]
    assert admin["needs_upstream_renewal"] is True and admin["renewal_pending"] is True
    assert "真实续费" in admin["renewal_hint"]
    flagged = admin_client.get("/api/admin/numbers", params={"renewal": True, "size": 100}).json()["data"]
    assert number_id in {row["id"] for row in flagged["items"]}
    stats = admin_client.get("/api/admin/stats").json()["data"]
    assert stats["renewals_needed"] >= 1

    mine = admin_client.get("/api/site/my/numbers").json()["data"]["items"][0]
    assert mine["days_left"] >= 43
    records = admin_client.get("/api/site/my/redemptions").json()["data"]
    assert records["total"] == 2
    assert {row["kind"] for row in records["items"]} == {"redeem", "renew"}


def test_renewal_requires_live_upstream_and_entitlement(admin_client, monkeypatch):
    sign_up(admin_client)
    number_id, slug = new_number(expiry_days=45)
    claim(admin_client, slug, days=30)
    with session_scope() as db:
        db.get(Number, number_id).expire_at = storage_time(shanghai_now() - timedelta(days=1))
    code, = generate(admin_client, package_id="pack_demo", duration_days=30)
    blocked = admin_client.post(f"/api/site/my/numbers/{number_id}/renew", json={"code": code})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "UPSTREAM_INACTIVE"

    # 使用期结束后不能再读短信或即时刷新。
    with session_scope() as db:
        number = db.get(Number, number_id)
        number.expire_at = storage_time(shanghai_now() + timedelta(days=45))
        number.user_expire_at = storage_time(shanghai_now() - timedelta(minutes=1))
    assert admin_client.get(f"/api/site/my/numbers/{number_id}/sms").status_code == 403
    assert admin_client.post(f"/api/site/my/numbers/{number_id}/refresh").status_code == 403


def test_admin_can_adjust_and_release_entitlement(admin_client):
    sign_up(admin_client)
    number_id, slug = new_number()
    claim(admin_client, slug, days=30)
    extended = admin_client.post(f"/api/admin/numbers/{number_id}/entitlement", json={"days": 10})
    assert extended.status_code == 200, extended.text
    assert extended.json()["data"]["user_days_left"] >= 39
    trimmed = admin_client.post(f"/api/admin/numbers/{number_id}/entitlement", json={"days": -5})
    assert trimmed.json()["data"]["user_days_left"] <= 35
    released = admin_client.post(f"/api/admin/numbers/{number_id}/release")
    assert released.status_code == 200, released.text
    with session_scope() as db:
        number = db.get(Number, number_id)
        assert number.owner_user_id is None and number.user_expire_at is None
    assert admin_client.get("/api/site/my/numbers").json()["data"]["total"] == 0
    assert admin_client.get("/api/admin/site-users").json()["data"]["total"] >= 1


def test_entitlement_math_is_monotonic():
    now = shanghai_now()
    with session_scope() as db:
        owner = User(username=f"math-{uuid4().hex[:10]}", password_hash="x")
        account = Account(email=f"math-{uuid4().hex}@example.test")
        db.add_all([owner, account])
        db.flush()
        number = Number(account_id=account.id, phone_number="16135559999", status="active",
                        owner_user_id=owner.id)
        db.add(number)
        db.flush()
        entitlements.extend(number, 30, now)
        first = number.user_expire_at
        entitlements.extend(number, 30, now)  # 仍在有效期内：累加而不是覆盖
        assert number.user_expire_at > first
        assert entitlements.validity(number, now)["days_left"] >= 59
        assert not entitlements.needs_upstream_renewal(number, now)
        number.expire_at = storage_time(now + timedelta(days=1))
        assert entitlements.needs_upstream_renewal(number, now)
        db.rollback()

