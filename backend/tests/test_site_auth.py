"""Site credentials/cookies never grant admin access; user secrets are not returned."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.db import session_scope
from backend.app.main import app
from backend.app.models import Setting, TelegramBinding, TelegramChallenge, User
from backend.app.routers import site
from backend.app.security import decode_session_token, decrypt
from backend.app.services import settings_store
from backend.app.traffic import RateLimiter

PASSWORD = "test-pass-2026"


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(site, "_limiter", RateLimiter())


def test_site_registration_session_and_admin_scope(client):
    email = f"test-{uuid4().hex}@example.test"
    body = {"username": f"Account-{uuid4().hex[:12]}", "password": PASSWORD, "email": email}
    response = client.post("/api/site/register", json=body)
    assert response.status_code == 201
    name = body["username"].lower()
    assert response.json()["data"] == {"username": name}
    assert client.get("/api/site/me").status_code == 401
    assert client.post("/api/site/register", json={**body, "username": name}).status_code == 409
    assert client.post("/api/site/register", json={**body, "username": name + "e", "email": email.upper()}).status_code == 409
    assert client.post("/api/site/login", json=body).status_code == 200
    token = client.cookies.get("site_session")
    assert decode_session_token(token, kind="user")["sub"] == name
    assert decode_session_token(token, kind="admin") is None
    assert client.get("/api/site/me").headers["Cache-Control"] == "no-store"
    assert client.get("/api/admin/stats", headers={"X-Session-Token": token}).status_code == 401
    with session_scope() as db:
        user = db.query(User).filter_by(username=name).one()
        assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash
        assert user.status == "active" and user.last_login_at
        user.status = "disabled"
    assert client.get("/api/site/me").status_code == 401


def test_password_rotation_logout_and_admin_cookie(client, admin_client):
    admin_token = admin_client.cookies.get("kaoqysms_session")
    assert admin_token and decode_session_token(admin_token, kind="user") is None
    with TestClient(app) as other:
        other.cookies.set("site_session", admin_token, path="/api/site")
        assert other.get("/api/site/me").status_code == 401
    name = "new-" + uuid4().hex[:12]
    assert client.post("/api/site/register", json={"username": name, "password": PASSWORD}).status_code == 201
    response = client.post("/api/site/login", json={"username": name, "password": PASSWORD})
    cookie = response.headers["Set-Cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api/site" in cookie
    previous = client.cookies.get("site_session")
    body = {"old_password": PASSWORD, "new_password": "new-test-password"}
    assert client.post("/api/site/change-password", json={**body, "old_password": "wrong-pass"}).status_code == 400
    assert client.post("/api/site/change-password", json=body).status_code == 200
    assert client.cookies.get("site_session") != previous
    with TestClient(app) as other:
        other.cookies.set("site_session", previous, path="/api/site")
        assert other.get("/api/site/me").status_code == 401
    assert client.get("/api/admin/me").status_code == 200
    assert client.post("/api/site/logout", headers={"Origin": "https://unrelated.invalid"}).status_code == 403
    assert client.post("/api/site/logout").status_code == 200
    assert client.get("/api/site/me").status_code == 401
    assert client.get("/api/admin/me").status_code == 200


def test_login_lockout_with_retry_after(client):
    username = "lock-" + uuid4().hex[:10]
    assert client.post("/api/site/register", json={"username": username, "password": PASSWORD}).status_code == 201
    for _ in range(5):
        assert client.post("/api/site/login", json={"username": username, "password": "incorrect-password"}).status_code == 401
    response = client.post("/api/site/login", json={"username": username, "password": PASSWORD})
    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 900


def test_telegram_uses_instance_bot_and_requires_proof_before_binding(admin_client, monkeypatch):
    client = admin_client
    username = "tg-" + uuid4().hex[:10]
    assert client.post("/api/site/register", json={"username": username, "password": PASSWORD}).status_code == 201
    assert client.post("/api/site/login", json={"username": username, "password": PASSWORD}).status_code == 200
    url = "/api/site/me/telegram"
    token = "12345678:local_test_bot_000000000000"
    options = {"tg_enabled": True, "tg_bot_token": token, "tg_bot_username": "test_kaoqysms_bot",
               "tg_chat_id": "-123", "tg_daily_report": True, "tg_sms_number_ids": [5, 1, 5]}
    calls = []
    code = "10101818"
    monkeypatch.setattr(site.secrets, "randbelow", lambda _: int(code))
    monkeypatch.setattr(site.notify, "send_via", lambda *args: calls.append(args) or True)
    try:
        response = client.put("/api/admin/settings", json={"values": options})
        assert response.status_code == 200 and token not in response.text
        assert response.json()["data"]["tg_sms_number_ids"] == [1, 5]
        with session_scope() as db:
            ciphertext = db.get(Setting, "tg_bot_token").value["v"]
            assert ciphertext.startswith("enc:") and decrypt(ciphertext[4:]) == token
        assert client.get(url).json()["data"] == {"bot_ready": True, "bot_username": "test_kaoqysms_bot",
                                                    "verified": False, "tg_chat_id": None}
        assert client.post(url + "/test").status_code == 409
        assert client.post(url + "/bind", json={"chat_id": "-1001"}).status_code == 422
        response = client.post(url + "/bind", json={"chat_id": "7654321"})
        assert response.status_code == 200 and code not in response.text and token not in response.text
        assert calls[0][0:2] == (token, "7654321") and code in calls[0][2]
        with session_scope() as db:
            user_id = db.query(User).filter_by(username=username).one().id
            assert db.get(TelegramBinding, user_id) is None
            assert db.get(TelegramChallenge, user_id).code_digest != code
        assert client.post(url + "/verify", json={"code": "00000000"}).status_code == 400
        verified = client.post(url + "/verify", json={"code": code})
        assert verified.json()["data"]["tg_chat_id"] == "7654321"
        assert verified.json()["data"]["verified"] is True
        assert client.post(url + "/verify", json={"code": code}).status_code == 409
        assert client.post(url + "/test").json()["data"]["sent"] is True
        assert calls[1][0:2] == (token, "7654321")
        assert client.post(url + "/bind", json={"chat_id": "1234567"}).status_code == 200
        assert client.get(url).json()["data"]["tg_chat_id"] == "7654321"
        assert client.delete(url).json()["data"]["tg_chat_id"] is None
        assert client.post(url + "/verify", json={"code": code}).status_code == 409
    finally:
        settings_store.set_many({key: settings_store.DEFAULTS[key] for key in options})
