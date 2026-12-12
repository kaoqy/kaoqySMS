from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.models import Account, Number, Sms
from backend.app.routers import numbers as admin_numbers
from backend.app.routers import public
from backend.app.services import sms as sms_service
from backend.app.traffic import RateLimiter, RefreshCache


def test_health(client):
    resp = client.get("/api/public/health")
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_public_numbers_empty(client):
    resp = client.get("/api/public/numbers")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert isinstance(body["data"]["items"], list)


def test_public_number_not_found(client):
    resp = client.get("/api/public/numbers/doesnotexist/sms")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"
    assert resp.headers["Cache-Control"] == "no-store"


def test_public_rate_limit(client, monkeypatch):
    now = 10.0
    monkeypatch.setattr(public.rate_limiter, "_clock", lambda: now)
    monkeypatch.setattr(public.settings_store, "get_int", lambda *_: 2)
    url = "/api/public/numbers/doesnotexist/sms"
    origin = {"Origin": "http://localhost:8000"}
    assert client.get(url).status_code == 404
    now += 2
    assert client.get(url).status_code == 404
    now = 69.5
    response = client.get(url, headers=origin)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert response.headers["Retry-After"] == "1"
    assert response.headers["Cache-Control"] == "no-store"
    assert "Retry-After" in response.headers["Access-Control-Expose-Headers"]
    now = 70.0
    assert client.get(url).status_code == 404


def test_public_list_rate_limit_has_retry_after(client, monkeypatch):
    monkeypatch.setattr(public.rate_limiter, "_clock", lambda: 0.0)
    for _ in range(60):
        assert client.get("/api/public/numbers").status_code == 200
    response = client.get("/api/public/numbers")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"


@pytest.fixture()
def public_number():
    with session_scope() as db:
        account = Account(email=f"public-{uuid4().hex}@example.test", status="active")
        db.add(account)
        db.flush()
        number = Number(account_id=account.id, phone_number="16135550123",
                        phone_display="+1 6135550123", status="active", is_public=True)
        db.add(number)
        db.flush()
        for i in range(5):
            db.add(Sms(number_id=number.id, remote_id=str(i), content=f"mock sms {i}"))
        return number.id, number.public_slug


def test_shared_expiry_fields_and_exact_cutoff(admin_client, monkeypatch, public_number):
    number_id, slug = public_number
    now = datetime(2040, 1, 1, 16, tzinfo=timezone.utc)
    cutoff = datetime(2040, 1, 3)
    monkeypatch.setattr(public, "shanghai_now", lambda: now)
    monkeypatch.setattr(admin_numbers, "shanghai_now", lambda: now)
    with session_scope() as db:
        db.get(Number, number_id).expire_at = cutoff

    path = f"/api/public/numbers/{slug}"
    listed = admin_client.get("/api/public/numbers")
    detail = admin_client.get(path)
    admin = admin_client.get(f"/api/admin/numbers/{number_id}").json()["data"]
    assert listed.headers["Cache-Control"] == "no-store"
    assert detail.headers["Cache-Control"] == "no-store"
    listed_number = next(n for n in listed.json()["data"]["items"] if n["slug"] == slug)
    for data in (listed_number, detail.json()["data"], admin):
        assert data["expire_at"] == "2040-01-03T00:00:00+08:00"
        assert data["days_left"] == 1
        assert data["remaining_seconds"] == 86400
        assert data["expiring_soon"] is True
        assert data["expired"] is False

    now += timedelta(days=1)
    not_visible = admin_client.get(path)
    assert not_visible.status_code == 404
    assert not_visible.headers["Cache-Control"] == "no-store"
    assert all(n["slug"] != slug for n in admin_client.get("/api/public/numbers").json()["data"]["items"])
    assert admin_client.get(path + "/sms").status_code == 404
    admin = admin_client.get(f"/api/admin/numbers/{number_id}").json()["data"]
    assert admin["status"] == "expired"
    assert admin["expired"] is True
    assert admin["days_left"] == admin["remaining_seconds"] == 0
    assert admin["expiring_soon"] is admin["renewable"] is False
    now += timedelta(microseconds=1)
    admin = admin_client.get("/api/admin/numbers?status=expired&size=200").json()["data"]["items"]
    expired = next(n for n in admin if n["id"] == number_id)
    assert expired["days_left"] == expired["remaining_seconds"] == -1


def test_unknown_expiry_can_still_be_public(client, public_number):
    _, slug = public_number
    response = client.get(f"/api/public/numbers/{slug}")
    data = response.json()["data"]
    assert data["expire_at"] is data["days_left"] is data["remaining_seconds"] is None
    assert data["expired"] is data["expiring_soon"] is False


@pytest.mark.parametrize(("quota", "expected"), [(6, 10), (7, 9), (2, 30), (1, 60)])
def test_public_sms_success_and_cached_response_respect_quota(client, monkeypatch, public_number,
                                                              quota, expected):
    now = 0.0
    limiter = RateLimiter(clock=lambda: now)
    monkeypatch.setattr(public, "rate_limiter", limiter)
    monkeypatch.setattr(public, "_cache", RefreshCache(5, clock=lambda: now))
    monkeypatch.setattr(public.settings_store, "get_int", lambda *_: quota)
    monkeypatch.setattr(public, "upstream_cooldown_remaining", lambda: 0)
    calls = []
    monkeypatch.setattr(sms_service, "fetch_and_store", lambda *a, **kw: calls.append(1))
    _, slug = public_number
    path = f"/api/public/numbers/{slug}/sms"
    first = client.get(path, params={"limit": 1})
    assert first.status_code == 200
    assert first.headers["Cache-Control"] == "no-store"
    data = first.json()["data"]
    assert data["next_refresh_after"] == expected
    assert data["cached"] is False
    assert data["items"][0]["content"] == "mock sms 4"
    if quota == 1:
        assert client.get(path).headers["Retry-After"] == "60"
        now = 60.0
        assert client.get(path).status_code == 200
    else:
        second = client.get(path, params={"limit": 3}).json()["data"]
        assert second["cached"] is True
        assert second["next_refresh_after"] == (60 if quota == 2 else expected)
        assert second["fetched_at"] == data["fetched_at"]
        assert [s["content"] for s in second["items"]] == ["mock sms 4", "mock sms 3", "mock sms 2"]
        assert calls == [1]
        now = 5.0
        if quota == 2:
            assert client.get(path).status_code == 429
        else:
            assert client.get(path).json()["data"]["cached"] is False
            assert calls == [1, 1]


def test_public_sms_falls_back_to_db_and_waits_for_upstream_cooldown(client, monkeypatch,
                                                               public_number):
    # 与传输层 429 测试分开：这里验证数据库回退和响应契约。
    def unavailable(db, number, **kwargs):
        raise RuntimeError("mock temporary failure")

    monkeypatch.setattr(public.settings_store, "get_int", lambda *_: 6)
    monkeypatch.setattr(public, "upstream_cooldown_remaining", lambda: 45)
    monkeypatch.setattr(sms_service, "fetch_and_store", unavailable)
    number_id, slug = public_number
    path = f"/api/public/numbers/{slug}/sms"
    result = client.get(path)
    assert result.status_code == 200
    body = result.json()["data"]
    assert body["next_refresh_after"] == 45
    assert len(body["items"]) == 5
    with session_scope() as db:
        db.get(Number, number_id).is_public = False
    assert client.get(path).status_code == 404


def test_sms_metadata_reflects_refreshed_validity_not_cached_record(client, monkeypatch, public_number):
    now = datetime(2040, 1, 1, 16, tzinfo=timezone.utc)
    number_id, slug = public_number
    monkeypatch.setattr(public.settings_store, "get_int", lambda *_: 6)
    monkeypatch.setattr(public, "shanghai_now", lambda: now)

    def refresh(db, number, **kwargs):
        number.expire_at = datetime(2040, 1, 3)
        db.commit()

    monkeypatch.setattr(sms_service, "fetch_and_store", refresh)
    path = f"/api/public/numbers/{slug}"
    assert client.get(path).json()["data"]["expire_at"] is None
    first = client.get(path + "/sms").json()["data"]
    assert first["number"]["expire_at"] == "2040-01-03T00:00:00+08:00"
    assert first["number"]["remaining_seconds"] == 86400
    with session_scope() as db:
        db.get(Number, number_id).expire_at = datetime(2040, 1, 4)
    second = client.get(path + "/sms").json()["data"]
    assert second["cached"] is True
    assert second["number"]["expire_at"] == "2040-01-04T00:00:00+08:00"
    assert second["number"]["remaining_seconds"] == 172800


def test_public_sms_disabled_quota_stays_disabled(client, monkeypatch, public_number):
    monkeypatch.setattr(public.settings_store, "get_int", lambda *_: 0)
    _, slug = public_number
    path = f"/api/public/numbers/{slug}"
    assert client.get(path).status_code == 200
    result = client.get(path + "/sms")
    assert result.status_code == 429
    assert result.headers["Retry-After"] == "60"
