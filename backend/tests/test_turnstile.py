"""Cloudflare Turnstile（旋转门）开关与站点表单校验。"""
from __future__ import annotations

from uuid import uuid4

from backend.app.services import settings_store, turnstile

PASSWORD = "turnstile-pass-2026"


def test_public_config_reflects_toggle(monkeypatch):
    monkeypatch.setattr(settings_store, "get_bool", lambda key, default=False: True)
    monkeypatch.setattr(settings_store, "get", lambda key, default=None: "site-key" if key == "cf_turnstile_site_key" else "")
    assert turnstile.public_config() == {"enabled": True, "site_key": "site-key"}
    monkeypatch.setattr(settings_store, "get_bool", lambda key, default=False: False)
    assert turnstile.public_config() == {"enabled": False, "site_key": ""}


def test_verify_requires_token_when_enabled(monkeypatch):
    monkeypatch.setattr(settings_store, "get_bool", lambda key, default=False: True)
    monkeypatch.setattr(settings_store, "get",
                        lambda key, default=None: "secret" if key == "cf_turnstile_secret" else "")
    ok, message = turnstile.verify("")
    assert ok is False and "人机验证" in message
    monkeypatch.setattr(settings_store, "get_bool", lambda key, default=False: False)
    assert turnstile.verify("") == (True, "")


def test_verify_calls_siteverify_and_handles_failure(monkeypatch):
    monkeypatch.setattr(settings_store, "get_bool", lambda key, default=False: True)
    monkeypatch.setattr(settings_store, "get",
                        lambda key, default=None: "secret" if key == "cf_turnstile_secret" else "")
    calls = []

    class Response:
        status_code = 200

        def __init__(self, success):
            self.success = success

        def json(self):
            return {"success": self.success}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, data=None):
            calls.append((url, data))
            return Response(True)

    monkeypatch.setattr(turnstile.httpx, "Client", FakeClient)
    assert turnstile.verify("token-1", "1.2.3.4") == (True, "")
    assert calls and calls[0][0].endswith("/siteverify")
    assert calls[0][1]["secret"] == "secret" and calls[0][1]["response"] == "token-1"
    assert calls[0][1]["remoteip"] == "1.2.3.4"


def test_site_register_requires_turnstile_when_enabled(client, monkeypatch):
    monkeypatch.setattr(settings_store, "get_bool", lambda key, default=False: True)
    monkeypatch.setattr(settings_store, "get",
                        lambda key, default=None: "secret" if key == "cf_turnstile_secret" else "")
    body = {"username": f"cap-{uuid4().hex[:12]}", "password": PASSWORD}
    blocked = client.post("/api/site/register", json=body)
    assert blocked.status_code == 400
    assert blocked.json()["error"]["code"] == "TURNSTILE_FAILED"
    monkeypatch.setattr(turnstile, "verify", lambda token, ip=None: (True, ""))
    ok = client.post("/api/site/register", json={**body, "turnstile_token": "ok-token"})
    assert ok.status_code == 201


def test_settings_reject_enabling_turnstile_without_keys(admin_client):
    response = admin_client.put("/api/admin/settings", json={"values": {
        "cf_turnstile_enabled": True, "cf_turnstile_site_key": "", "cf_turnstile_secret": ""}})
    assert response.status_code == 422
