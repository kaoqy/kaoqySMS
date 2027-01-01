"""NodeLoc OIDC login, forced password setup and account linking (offline)."""
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from backend.app.db import session_scope
from backend.app.models import OAuthState, User
from backend.app.routers import site
from backend.app.security import verify_password
from backend.app.services import oauth, settings_store
from backend.app.traffic import RateLimiter

PASSWORD = "oauth-local-password"
CONFIG = {
    "nodeloc_oauth_enabled": True,
    "nodeloc_oauth_issuer": "https://idp.example",
    "nodeloc_oauth_client_id": "client-id",
    "nodeloc_oauth_client_secret": "client-secret-" + "x" * 24,
    "nodeloc_oauth_scopes": "openid profile email",
    "nodeloc_oauth_redirect_uri": "",
}


@pytest.fixture(autouse=True)
def clean_limiter(monkeypatch):
    monkeypatch.setattr(site, "_limiter", RateLimiter())


@pytest.fixture()
def oauth_admin(admin_client):
    response = admin_client.put("/api/admin/settings", json={"values": CONFIG})
    assert response.status_code == 200, response.text
    return admin_client


def _start(client, next_path="/me"):
    response = client.get(f"/api/site/oauth/nodeloc/start?next={next_path}",
                          follow_redirects=False)
    assert response.status_code == 302, response.text
    location = response.headers["location"]
    query = parse_qs(urlsplit(location).query)
    return location, query, query["state"][0]


def test_issuer_start_and_secret_storage(oauth_admin):
    status = oauth_admin.get("/api/site/oauth/nodeloc/status").json()["data"]
    assert status["enabled"] is True and status["provider"] == "NodeLoc"
    assert status["email_scope"] is True
    assert status["callback_url"].endswith("/api/site/oauth/nodeloc/callback")
    with session_scope() as db:
        from backend.app.models import Setting
        stored = db.get(Setting, "nodeloc_oauth_client_secret").value["v"]
        assert stored.startswith("enc:")
    assert settings_store.get("nodeloc_oauth_client_secret") == CONFIG["nodeloc_oauth_client_secret"]

    location, query, state = _start(oauth_admin, "/shop")
    assert location.startswith("https://idp.example/oauth-provider/authorize?")
    assert query["client_id"] == ["client-id"]
    assert query["redirect_uri"] == ["http://testserver/api/site/oauth/nodeloc/callback"]
    assert query["scope"] == ["openid profile email"]
    assert query["code_challenge_method"] == ["S256"]
    assert len(query["code_challenge"][0]) == 43 and "=" not in query["code_challenge"][0]
    with session_scope() as db:
        row = db.get(OAuthState, state)
        assert row is not None and row.next_path == "/shop"
        assert row.expires_at > row.created_at and row.verifier


def test_callback_creates_user_and_blocks_features_until_password(oauth_admin, monkeypatch):
    _, _, state = _start(oauth_admin)
    profile = {"sub": f"nodeloc-{uuid4().hex}", "username": "Alice",
               "email": f"alice-{uuid4().hex}@example.test", "email_verified": True,
               "avatar_url": "https://idp.example/avatar.png"}
    monkeypatch.setattr(site.oauth, "exchange_identity",
                        lambda config, code, redirect_uri, verifier, nonce: profile)
    response = oauth_admin.get(f"/api/site/oauth/nodeloc/callback?code=code&state={state}",
                               follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/set-password?next=%2Fme")
    assert "site_session=" in response.headers["set-cookie"]

    me = oauth_admin.get("/api/site/me").json()["data"]
    assert me["username"] == "alice"
    assert me["email"] == profile["email"]
    assert me["password_set"] is False and me["oauth"] is True
    # v0.1.7 起兑换目录公开（脱敏），未设密码也能浏览
    catalog = oauth_admin.get("/api/site/available-numbers")
    assert catalog.status_code == 200
    # 但兑换本身仍要求先设密码
    blocked = oauth_admin.post("/api/site/redeem", json={"code": "NOPE", "number_id": 0})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PASSWORD_SETUP_REQUIRED"

    changed = oauth_admin.post("/api/site/complete-password", json={"new_password": PASSWORD})
    assert changed.status_code == 200 and changed.json()["data"]["password_set"] is True
    assert oauth_admin.get("/api/site/available-numbers").status_code == 200
    assert oauth_admin.get("/api/site/me").json()["data"]["password_set"] is True

    local = oauth_admin.post("/api/site/logout")
    assert local.status_code == 200
    logged = oauth_admin.post("/api/site/login", json={"username": "alice", "password": PASSWORD})
    assert logged.status_code == 200
    with session_scope() as db:
        user = db.query(User).filter_by(username="alice").one()
        assert user.oauth_subject == profile["sub"]
        assert verify_password(PASSWORD, user.password_hash)

    replay = oauth_admin.get(f"/api/site/oauth/nodeloc/callback?code=code&state={state}",
                             follow_redirects=False)
    assert replay.status_code == 303
    assert replay.headers["location"] == "/login?oauth_error=state"


def test_verified_email_does_not_link_unverified_local_password_account(oauth_admin):
    email = f"linked-{uuid4().hex}@example.test"
    with session_scope() as db:
        db.add(User(username=f"link-{uuid4().hex[:10]}", email=email, password_hash="hash",
                    password_set=True, status="active"))
        db.commit()
    config = oauth.OAuthConfig("https://idp.example", "client-id", "client-secret")
    profile = {"sub": f"sub-{uuid4().hex}", "username": "different-name",
               "email": email, "email_verified": True, "avatar_url": None}
    with session_scope() as db:
        user, linked = oauth.upsert_user(db, config, profile)
        # 本地注册邮箱未验证：不能凭 OAuth 已验证邮箱接管本地密码账号。
        assert linked is False
        assert user.email != email and user.password_set is False
        assert user.oauth_subject == profile["sub"]


def test_unverified_or_conflicting_email_is_not_taken_over(oauth_admin):
    email = f"conflict-{uuid4().hex}@example.test"
    with session_scope() as db:
        db.add(User(username=f"owner-{uuid4().hex[:10]}", email=email, password_hash="hash",
                    password_set=True, status="active", oauth_issuer="https://other.example",
                    oauth_subject="other-sub"))
        db.commit()
    config = oauth.OAuthConfig("https://idp.example", "client-id", "client-secret")
    profile = {"sub": f"sub-{uuid4().hex}", "username": "newname",
               "email": email, "email_verified": True, "avatar_url": None}
    with session_scope() as db:
        user, linked = oauth.upsert_user(db, config, profile)
        assert linked is False and user.email != email
        assert user.oauth_subject == profile["sub"]


@pytest.mark.parametrize("values", [
    {"nodeloc_oauth_issuer": "http://idp.example"},
    {"nodeloc_oauth_issuer": "https://idp.example/path"},
    {"nodeloc_oauth_scopes": "profile"},
    {"nodeloc_oauth_redirect_uri": "javascript:alert(1)"},
    {"nodeloc_oauth_enabled": True, "nodeloc_oauth_client_id": "", "nodeloc_oauth_client_secret": ""},
])
def test_invalid_oauth_settings_are_rejected(admin_client, values):
    response = admin_client.put("/api/admin/settings", json={"values": values})
    assert response.status_code == 422
    if values.get("nodeloc_oauth_client_secret"):
        assert values["nodeloc_oauth_client_secret"] not in response.text


def test_id_token_signature_issuer_audience_and_nonce(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update({"kid": "test-key", "alg": "RS256", "use": "sig"})
    config = oauth.OAuthConfig("https://idp.example", "client-id", "client-secret")
    now = int(__import__("time").time())
    claims = {"iss": "https://idp.example", "aud": "client-id", "sub": "subject-1",
              "iat": now, "exp": now + 300, "nonce": "expected-nonce"}
    token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key"})
    monkeypatch.setattr(oauth, "_get_json", lambda url, headers=None: {"keys": [jwk]})
    assert oauth._verify_id_token(config, token, "expected-nonce")["sub"] == "subject-1"
    with pytest.raises(oauth.OAuthError) as wrong_nonce:
        oauth._verify_id_token(config, token, "different-nonce")
    assert wrong_nonce.value.code == "nonce_mismatch"
    with pytest.raises(oauth.OAuthError):
        oauth._verify_id_token(oauth.OAuthConfig("https://idp.example", "other-client", "secret"),
                               token, "expected-nonce")


class _FakeRequest:
    def __init__(self, headers: dict[str, str], base: str):
        self.headers = headers
        self.base_url = base


def test_request_base_prefers_browser_origin_over_broken_proxy_header():
    request = _FakeRequest({"host": "sms.kaoqy.me", "origin": "https://sms.kaoqy.me",
                            "x-forwarded-proto": "http"}, "http://sms.kaoqy.me/")
    assert oauth.request_base(request) == "https://sms.kaoqy.me"


def test_request_base_uses_forwarded_and_tls_hints():
    assert oauth.request_base(_FakeRequest(
        {"host": "sms.kaoqy.me", "x-forwarded-proto": "https"},
        "http://sms.kaoqy.me/")) == "https://sms.kaoqy.me"
    assert oauth.request_base(_FakeRequest(
        {"host": "sms.kaoqy.me", "forwarded": "for=1.2.3.4;proto=https;host=sms.kaoqy.me"},
        "http://sms.kaoqy.me/")) == "https://sms.kaoqy.me"
    assert oauth.request_base(_FakeRequest(
        {"host": "sms.kaoqy.me", "x-forwarded-ssl": "on"},
        "http://sms.kaoqy.me/")) == "https://sms.kaoqy.me"


def test_request_base_keeps_localhost_http_and_ignores_foreign_origin():
    assert oauth.request_base(_FakeRequest(
        {"host": "localhost:8000"}, "http://localhost:8000/")) == "http://localhost:8000"
    assert oauth.request_base(_FakeRequest(
        {"host": "sms.kaoqy.me", "origin": "https://evil.example",
         "x-forwarded-proto": "http"}, "http://sms.kaoqy.me/")) == "http://sms.kaoqy.me"


def test_request_base_upgrades_public_domain_without_proxy_headers():
    assert oauth.request_base(_FakeRequest(
        {"host": "sms.kaoqy.me"}, "http://sms.kaoqy.me/")) == "https://sms.kaoqy.me"
    assert oauth.request_base(_FakeRequest(
        {"host": "192.0.2.10:8000"}, "http://192.0.2.10:8000/")) == "http://192.0.2.10:8000"


def test_redirect_uri_priority(monkeypatch):
    config = oauth.OAuthConfig("https://idp.example", "id", "secret")
    monkeypatch.setattr(oauth.settings_store, "get", lambda key, default=None: "")
    assert oauth.redirect_uri(config, "http://sms.kaoqy.me") == \
        "http://sms.kaoqy.me/api/site/oauth/nodeloc/callback"
    explicit = oauth.OAuthConfig("https://idp.example", "id", "secret", redirect_uri="https://x.example/cb")
    assert oauth.redirect_uri(explicit, "http://sms.kaoqy.me") == "https://x.example/cb"
    monkeypatch.setattr(oauth.settings_store, "get",
                        lambda key, default=None: "https://sms.example" if key == "public_base_url" else "")
    assert oauth.redirect_uri(config, "http://127.0.0.1:8000") == \
        "https://sms.example/api/site/oauth/nodeloc/callback"
