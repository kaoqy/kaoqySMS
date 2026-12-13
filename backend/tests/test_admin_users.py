"""Admin site-user directory and registration quota behavior."""
from __future__ import annotations

from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.models import User
from backend.app.routers import site
from backend.app.traffic import RateLimiter

PASSWORD = "user-list-password"


@pytest.fixture(autouse=True)
def reset_limiter(monkeypatch):
    monkeypatch.setattr(site, "_limiter", RateLimiter())


def _register(client, username=None):
    name = username or f"list-{uuid4().hex[:10]}"
    response = client.post("/api/site/register", json={"username": name, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return name


def test_admin_list_search_and_disable_invalidates_site_session(admin_client):
    username = _register(admin_client)
    assert admin_client.post("/api/site/login", json={"username": username, "password": PASSWORD}).status_code == 200
    listing = admin_client.get("/api/admin/site-users", params={"q": username})
    assert listing.status_code == 200
    data = listing.json()["data"]
    assert data["total"] >= 1
    row = next(item for item in data["items"] if item["username"] == username)
    assert row["status"] == "active" and row["password_set"] is True
    assert row["oauth"] is False and row["numbers_count"] == 0

    assert admin_client.get("/api/site/me").status_code == 200
    disabled = admin_client.patch(f"/api/admin/site-users/{row['id']}", json={"status": "disabled"})
    assert disabled.status_code == 200 and disabled.json()["data"]["status"] == "disabled"
    assert admin_client.get("/api/site/me").status_code == 401

    enabled = admin_client.patch(f"/api/admin/site-users/{row['id']}", json={"status": "active"})
    assert enabled.status_code == 200 and enabled.json()["data"]["status"] == "active"


def test_registration_daily_and_hourly_limits(admin_client):
    with session_scope() as db:
        current = db.query(User).count()
    try:
        response = admin_client.put("/api/admin/settings", json={"values": {
            "site_register_daily_limit": current + 1,
            "site_register_hourly_limit": current + 1,
        }})
        assert response.status_code == 200, response.text
        _register(admin_client)
        blocked = admin_client.post("/api/site/register", json={
            "username": f"blocked-{uuid4().hex[:10]}", "password": PASSWORD,
        })
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "REGISTRATION_LIMIT"
    finally:
        admin_client.put("/api/admin/settings", json={"values": {
            "site_register_daily_limit": 0,
            "site_register_hourly_limit": 0,
        }})


def test_user_detail_force_logout_and_oauth_unbind_guard(admin_client):
    username = _register(admin_client)
    assert admin_client.post("/api/site/login", json={"username": username,
                                                      "password": PASSWORD}).status_code == 200
    listing = admin_client.get("/api/admin/site-users", params={"q": username}).json()["data"]
    row = next(item for item in listing["items"] if item["username"] == username)
    detail = admin_client.get(f"/api/admin/site-users/{row['id']}")
    assert detail.status_code == 200
    data = detail.json()["data"]
    assert data["numbers"] == [] and data["api_keys"] == []
    assert data["needs_upstream_renewal"] == 0
    assert data["api_keys_count"] == 0

    assert admin_client.post(f"/api/admin/site-users/{row['id']}/unbind-oauth").status_code == 409
    forced = admin_client.post(f"/api/admin/site-users/{row['id']}/logout")
    assert forced.status_code == 200 and forced.json()["data"]["logged_out"] is True
    assert admin_client.get("/api/site/me").status_code == 401
