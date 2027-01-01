from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.models import Account, Number, Sms
from backend.app.routers import numbers as admin_numbers
from backend.app.routers import public
from backend.app.services import public_feed
from backend.app.services import sms as sms_service
from backend.app.traffic import RateLimiter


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
            db.add(Sms(number_id=number.id, remote_id=str(i), content=f"mock sms {i}", was_public=True))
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


def test_public_sms_total_not_truncated_to_requested_limit(client, public_number, monkeypatch):
    monkeypatch.setattr(public.settings_store, "get_int", lambda key, default=0: default)
    monkeypatch.setattr(public_feed, "maybe_refresh", lambda *_: False)
    number_id, slug = public_number
    with session_scope() as db:
        for i in range(205):
            db.add(Sms(number_id=number_id, remote_id=f"extra-{i}", content=f"extra {i}", was_public=True))
    body = client.get(f"/api/public/numbers/{slug}/sms", params={"limit": 3}).json()["data"]
    assert len(body["items"]) == 3
    assert body["total"] == 210


def test_site_sms_total_not_truncated_to_requested_limit(client):
    from backend.app.models import User

    username = f"inbox-{uuid4().hex[:12]}"
    assert client.post("/api/site/register", json={
        "username": username, "password": "test-pass-2026"}).status_code == 201
    assert client.post("/api/site/login", json={
        "username": username, "password": "test-pass-2026"}).status_code == 200
    with session_scope() as db:
        user = db.query(User).filter_by(username=username).one()
        account = Account(email=f"inbox-{uuid4().hex}@example.test", status="active")
        db.add(account)
        db.flush()
        number = Number(account_id=account.id, phone_number=f"1613{uuid4().int % 10**7:07d}",
                        status="active", owner_user_id=user.id,
                        user_expire_at=datetime.now() + timedelta(days=30))
        db.add(number)
        db.flush()
        number_id = number.id
        for i in range(5):
            db.add(Sms(number_id=number_id, owner_user_id=user.id, remote_id=f"owned-{i}",
                       content=f"private {i}"))
    body = client.get(f"/api/site/my/numbers/{number_id}/sms", params={"limit": 3}).json()["data"]
    assert len(body["items"]) == 3
    assert body["total"] == 5


class _InlineThread:
    """测试里同步执行后台刷新，避免等待真实线程。"""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None, name=None):
        self.target = target
        self.args = args
        self.kwargs = kwargs or {}

    def start(self):
        if self.target:
            self.target(*self.args, **self.kwargs)


@pytest.mark.parametrize("quota", [6, 2, 1])
def test_public_sms_returns_snapshot_and_refreshes_in_background(client, monkeypatch, public_number, quota):
    clock = {"now": 0.0}
    limiter = RateLimiter(clock=lambda: clock["now"])
    monkeypatch.setattr(public, "rate_limiter", limiter)
    monkeypatch.setattr(public.settings_store, "get_int",
                        lambda key, default=0: quota if key == "public_rate_limit" else default)
    monkeypatch.setattr(public_feed, "Thread", _InlineThread)
    calls = []

    def fake_fetch(db, number, kite=None, notify_new=True):
        calls.append(number.id)
        db.add(Sms(number_id=number.id, remote_id=f"new-{len(calls)}", content="new sms", was_public=True))
        db.commit()
        return 1

    monkeypatch.setattr(sms_service, "fetch_and_store", fake_fetch)
    number_id, slug = public_number
    path = f"/api/public/numbers/{slug}/sms"
    first = client.get(path, params={"limit": 1})
    assert first.status_code == 200
    assert first.headers["Cache-Control"] == "no-store"
    data = first.json()["data"]
    # 第一次请求返回请求前的快照，后台刷新同步执行完毕后写入新快照。
    assert data["cached"] is True and data["refreshing"] is True
    assert len(data["items"]) == 1 and data["total"] == 5
    assert data["items"][0]["content"] == "mock sms 4"
    assert calls == [number_id]

    if quota == 1:
        assert client.get(path).status_code == 429
        clock["now"] = 60.0
        second = client.get(path, params={"limit": 3})
        body = second.json()["data"]
        assert body["cached"] is True
        assert body["total"] == 6 and body["items"][0]["content"] == "new sms"
        assert calls == [number_id]
        return
    second = client.get(path, params={"limit": 3})
    body = second.json()["data"]
    assert body["cached"] is True
    assert body["total"] == 6 and body["items"][0]["content"] == "new sms"
    # 30 秒内不再触发上游。
    assert calls == [number_id]
    if quota == 2:
        assert client.get(path).status_code == 429
        clock["now"] = 60.0
        assert client.get(path).status_code == 200
        return
    # 到间隔后下一次请求会触发一次新的后台刷新。
    with public_feed._lock:
        attempted, until = public_feed._last_attempt[number_id]
        public_feed._last_attempt[number_id] = (attempted - 30, until - 30)
    third = client.get(path).json()["data"]
    assert third["refreshing"] is True
    assert calls == [number_id, number_id]


def test_public_refresh_interval_is_at_least_thirty_seconds(client, monkeypatch, public_number):
    monkeypatch.setattr(public.settings_store, "get_int",
                        lambda key, default=0: 5 if key == "public_refresh_interval" else 6)
    assert public.public_refresh_interval() == 30
    monkeypatch.setattr(public.settings_store, "get_int",
                        lambda key, default=0: 90 if key == "public_refresh_interval" else 6)
    assert public.public_refresh_interval() == 90


def test_public_cache_does_not_bypass_visibility(client, monkeypatch, public_number):
    monkeypatch.setattr(public.settings_store, "get_int", lambda *_: 6)
    monkeypatch.setattr(public_feed, "Thread", _InlineThread)
    monkeypatch.setattr(sms_service, "fetch_and_store", lambda *a, **kw: 0)
    number_id, slug = public_number
    path = f"/api/public/numbers/{slug}/sms"
    result = client.get(path)
    assert result.status_code == 200
    body = result.json()["data"]
    assert body["next_refresh_after"] >= 10
    assert len(body["items"]) == 5
    with session_scope() as db:
        db.get(Number, number_id).is_public = False
    assert client.get(path).status_code == 404


def test_sms_metadata_reflects_refreshed_validity_not_cached_record(client, monkeypatch, public_number):
    now = datetime(2040, 1, 1, 16, tzinfo=timezone.utc)
    number_id, slug = public_number
    monkeypatch.setattr(public.settings_store, "get_int", lambda key, default=0: 6)
    monkeypatch.setattr(public, "shanghai_now", lambda: now)
    monkeypatch.setattr(public_feed, "Thread", _InlineThread)
    monkeypatch.setattr(sms_service, "fetch_and_store", lambda *a, **kw: 0)

    path = f"/api/public/numbers/{slug}"
    assert client.get(path).json()["data"]["expire_at"] is None
    with session_scope() as db:
        db.get(Number, number_id).expire_at = datetime(2040, 1, 3)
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
