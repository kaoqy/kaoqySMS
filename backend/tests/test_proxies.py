"""Admin SOCKS5 management and account routing; every upstream response is in-memory."""
from __future__ import annotations

import logging
import secrets

import httpx
import pytest

from backend.app.db import SessionLocal, session_scope
from backend.app.models import Account, AuditLog, Proxy
from backend.app.security import create_session_token, decrypt, encrypt
from backend.app.services import account_ops, kitesim, register
from backend.app.services.mailbox import CreatedMailbox
from backend.app.upstream_throttle import UpstreamThrottle

PROXIES = "/api/admin/proxies"
ACCOUNTS = "/api/admin/accounts"
USER = "mock-user@:/%é"
PASSWORD = "mock-password?#@/%!"
ENTRY = {"name": "本地 SOCKS5", "host": "localhost", "port": 1080}


def _data(response):
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    return body["data"]


def _create(client, **fields):
    return _data(client.post(PROXIES, json={**ENTRY, **fields}))


def _account(client):
    result = _data(client.post(ACCOUNTS, json={
        "email": f"proxy-{secrets.token_hex(5)}@example.test", "password": "test-only-password",
        "try_login": False,
    }))
    return result["account"]["id"]


def _capture_http(monkeypatch, respond):
    # Capture the actual production Client configuration before substituting MockTransport.
    client_class = httpx.Client
    calls, requests = [], []
    throttle = UpstreamThrottle(lambda: (0, 2))
    monkeypatch.setattr(kitesim, "_throttle", throttle)

    def handle(request):
        requests.append(request)
        return respond(request)

    def fake_client(**options):
        assert throttle._active == 1
        calls.append(options)
        return client_class(transport=httpx.MockTransport(handle), timeout=options["timeout"],
                            trust_env=options["trust_env"],
                            follow_redirects=options["follow_redirects"])

    monkeypatch.setattr(kitesim.httpx, "Client", fake_client)
    return calls, requests


@pytest.mark.parametrize(("method", "path", "body"), [
    ("GET", PROXIES, None),
    ("POST", PROXIES, ENTRY),
    ("PATCH", f"{PROXIES}/1", {"note": "secret"}),
    ("DELETE", f"{PROXIES}/1", None),
    ("POST", f"{PROXIES}/1/test", None),
    ("GET", f"{ACCOUNTS}/1/proxy", None),
    ("PATCH", f"{ACCOUNTS}/1/proxy", {"proxy_id": None}),
])
def test_proxy_operations_require_admin(client, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    anonymous = client.request(method, path, **kwargs)
    assert anonymous.status_code == 401
    site_token = create_session_token("admin", kind="user")  # Even if the usernames match.
    site_user = client.request(method, path, headers={"x-session-token": site_token}, **kwargs)
    assert site_user.status_code == 401


def test_proxy_writes_forbid_cross_site(admin_client):
    headers = {"sec-fetch-site": "cross-site"}
    assert admin_client.post(PROXIES, headers=headers, json=ENTRY).status_code == 403
    assert admin_client.patch(f"{ACCOUNTS}/1/proxy", headers=headers,
                              json={"proxy_id": None}).status_code == 403


def test_proxy_crud_pages_and_never_returns_credentials(admin_client):
    with session_scope() as db:
        last_log = db.query(AuditLog.id).order_by(AuditLog.id.desc()).first()
        last_log_id = last_log[0] if last_log else 0
    proxy = _create(admin_client, host="LOCALHOST", username=USER, password=PASSWORD)
    pid = proxy["id"]
    assert proxy["scheme"] == "socks5" and proxy["status"] == "active"
    assert proxy["host"] == "localhost" and proxy["has_auth"] is True
    assert {"username", "password", "password_enc"}.isdisjoint(proxy)
    with session_scope() as db:
        stored = db.get(Proxy, pid)
        original = stored.password_enc
        assert original != PASSWORD and decrypt(original) == PASSWORD

    other = _create(admin_client, host="[::1]", status="disabled")
    assert other["host"] == "::1" and other["has_auth"] is False
    response = admin_client.get(PROXIES, params={"page": 1, "size": 1})
    assert response.headers["Cache-Control"] == "no-store"
    first = _data(response)
    second = _data(admin_client.get(PROXIES, params={"page": 2, "size": 1}))
    assert first["total"] >= 2 and first["items"] == [other]
    assert second["items"] == [proxy]
    assert {"username", "password", "password_enc"}.isdisjoint(second["items"][0])

    path = f"{PROXIES}/{pid}"
    assert _data(admin_client.patch(path, json={"note": "保留认证"}))["has_auth"] is True
    with session_scope() as db:
        assert db.get(Proxy, pid).password_enc == original
    invalid = admin_client.patch(path, json={"username": None})
    assert invalid.status_code == 422
    assert USER not in invalid.text and PASSWORD not in invalid.text
    rotated = _data(admin_client.patch(path, json={"password": "other-mock-password"}))
    assert rotated["has_auth"] is True and "other-mock-password" not in str(rotated)
    with session_scope() as db:
        stored = db.get(Proxy, pid)
        assert stored.username == USER and decrypt(stored.password_enc) == "other-mock-password"
    assert _data(admin_client.patch(path, json={"username": None, "password": None}))["has_auth"] is False
    with session_scope() as db:
        stored = db.get(Proxy, pid)
        assert stored.username is None and stored.password_enc is None
        logs = (db.query(AuditLog).filter_by(target_type="proxy", target_id=str(pid))
                .filter(AuditLog.id > last_log_id).all())
        assert {row.action for row in logs} == {"proxy_create", "proxy_patch"}
        assert all(row.payload is None for row in logs)
    assert _data(admin_client.delete(path)) == {"deleted": pid}


@pytest.mark.parametrize("invalid", [
    {"scheme": "socks4"}, {"host": "socks5://localhost"}, {"host": "localhost:1080"},
    {"host": "localhost@proxy.test"}, {"host": "host/path"}, {"host": "255.256.1.1"},
    {"port": 0}, {"port": 65536}, {"port": "1080"}, {"port": True},
    {"username": USER}, {"password": PASSWORD}, {"username": USER, "password": ""},
    {"username": USER, "password": "隐" * 86}, {"username": USER, "password": "x\ny"},
])
def test_proxy_rejects_invalid_config_without_echo(admin_client, invalid):
    response = admin_client.post(PROXIES, json={**ENTRY, **invalid})
    assert response.status_code == 422
    assert USER not in response.text and PASSWORD not in response.text


def test_binding_requires_active_proxy_and_explicit_unbind_to_delete(admin_client):
    aid = _account(admin_client)
    path = f"{ACCOUNTS}/{aid}/proxy"
    assert _data(admin_client.get(path)) == {"proxy_id": None, "proxy": None}
    assert admin_client.patch(path, json={}).status_code == 422
    assert admin_client.patch(path, json={"proxy_id": 123456789}).status_code == 404
    row = _create(admin_client, status="disabled", username=USER, password=PASSWORD)
    pid = row["id"]
    proxy_path = f"{PROXIES}/{pid}"
    assert admin_client.patch(path, json={"proxy_id": pid}).status_code == 409
    active = _data(admin_client.patch(proxy_path, json={"status": "active"}))
    binding = _data(admin_client.patch(path, json={"proxy_id": pid}))
    assert binding == {"proxy_id": pid, "proxy": active}
    assert _data(admin_client.get(path)) == binding
    assert _data(admin_client.get(f"{ACCOUNTS}/{aid}"))["proxy_id"] == pid
    _data(admin_client.patch(proxy_path, json={"status": "disabled"}))
    assert _data(admin_client.get(path))["proxy"]["status"] == "disabled"
    conflict = admin_client.delete(proxy_path)
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "PROXY_IN_USE"
    assert _data(admin_client.patch(path, json={"proxy_id": None})) == {"proxy_id": None, "proxy": None}
    assert _data(admin_client.delete(proxy_path)) == {"deleted": pid}


def test_binding_is_followed_by_get_post_and_login_then_unbind_is_direct(admin_client, monkeypatch):
    monkeypatch.setattr(account_ops.ocr, "solve_captcha", lambda service: (
        service.captcha()["captchaKey"], "key"))

    def respond(request):
        values = {
            "/user/info": {"id": 41, "balance": 0},
            "/index/captcha-image-base64": {"captchaKey": "ABC1",
                                            "captchaImageBase64": "aW1n"},
            "/index/sign-in": "new-token",
            "/payment/query": {"mock": True},
        }
        return httpx.Response(200, json={"code": 200, "data": values[request.url.path]})

    calls, requests = _capture_http(monkeypatch, respond)
    pid = _create(admin_client, host="::1", username=USER, password=PASSWORD)["id"]
    aid = _account(admin_client)
    path = f"{ACCOUNTS}/{aid}/proxy"
    _data(admin_client.patch(path, json={"proxy_id": pid}))
    with session_scope() as db:
        account = db.get(Account, aid)
        account.token_enc = encrypt("stored-token")
        client = account_ops.get_client(account)
        assert client.user_info()["id"] == 41
        assert client.payment_query("test-order", "test-channel") == {"mock": True}
        assert account_ops.login_account(db, account) == "new-token"
    assert [request.method for request in requests] == ["GET", "POST", "GET", "POST"]
    assert [request.headers.get("token") for request in requests] == ["stored-token", "stored-token", None, None]
    for call, request in zip(calls, requests, strict=True):
        proxy = call["proxy"]
        assert proxy.url.host == "::1" and proxy.url.port == 1080 and proxy.url.scheme == "socks5"
        assert proxy.auth == (USER, PASSWORD) and not proxy.url.username and not proxy.url.password
        assert USER not in str(request.url) and PASSWORD not in str(request.url)
        assert not call["trust_env"] and not call["follow_redirects"]
    _data(admin_client.patch(path, json={"proxy_id": None}))
    with session_scope() as db:
        assert account_ops.get_client(db.get(Account, aid)).user_info()["id"] == 41
    assert calls[-1]["proxy"] is None and not calls[-1]["trust_env"]
    assert requests[-1].headers["token"] == "new-token"


@pytest.mark.parametrize("changes", [
    {"status": "disabled"}, {"password_enc": "bad-ciphertext"}, {"username": None},
    {"port": 70000},
])
def test_bound_invalid_proxy_never_opens_client(admin_client, monkeypatch, changes):
    aid = _account(admin_client)
    pid = _create(admin_client, username=USER, password=PASSWORD)["id"]
    binding = f"{ACCOUNTS}/{aid}/proxy"
    _data(admin_client.patch(binding, json={"proxy_id": pid}))
    with session_scope() as db:
        row = db.get(Proxy, pid)
        for field, value in changes.items():
            setattr(row, field, value)
    calls, requests = _capture_http(monkeypatch, lambda _: pytest.fail("invalid proxy sent HTTP"))
    response = admin_client.post(f"{ACCOUNTS}/{aid}/verify")
    assert response.status_code == 502
    assert USER not in response.text and PASSWORD not in response.text
    assert not calls and not requests
    assert _data(admin_client.get(binding))["proxy_id"] == pid  # No automatic unbind or fallback.


def test_missing_proxy_and_detached_binding_fail_closed(monkeypatch):
    calls, requests = _capture_http(monkeypatch, lambda _: pytest.fail("invalid proxy sent HTTP"))
    orphan = Account(email="missing-proxy@example.test", proxy_id=123456789)
    with pytest.raises(kitesim.ApiError, match="PROXY_UNAVAILABLE"):
        account_ops.get_client(orphan).user_info()
    with SessionLocal() as db:
        db.add(orphan)  # Attach without committing an invalid foreign key into the fixture DB.
        with pytest.raises(kitesim.ApiError, match="PROXY_UNAVAILABLE"):
            account_ops.get_client(orphan).user_info()
    assert not calls and not requests


def test_connectivity_uses_fixed_https_origin_does_not_redirect_or_disclose_errors(admin_client, monkeypatch, caplog):
    monkeypatch.setattr(kitesim.settings, "kitesim_origin", "https://kitesim.invalid")
    caplog.set_level(logging.DEBUG, logger="httpcore.socks")

    def respond(request):
        logging.getLogger("httpcore.socks").debug("setup_socks5_connection.started auth=%r", (USER, PASSWORD))
        if len(requests) == 1:
            return httpx.Response(302, headers={"Location": "https://not-the-origin.invalid/"})
        raise httpx.ProxyError(f"proxy credentials should never surface: {USER} {PASSWORD}", request=request)

    calls, requests = _capture_http(monkeypatch, respond)
    pid = _create(admin_client, username=USER, password=PASSWORD)["id"]
    path = f"{PROXIES}/{pid}/test"
    payload = {"url": "https://user-supplied.invalid", "method": "POST"}
    assert _data(admin_client.post(path, json=payload)) == {"ok": True}
    assert len(requests) == 1
    fail = admin_client.post(path)
    result = _data(fail)
    assert result["ok"] is False and "SOCKS5" in result["error"]
    assert USER not in fail.text and PASSWORD not in fail.text
    assert len(calls) == len(requests) == 2  # One attempt each; no environment/direct fallback.
    assert all(call["proxy"].auth == (USER, PASSWORD) for call in calls)
    assert all(str(req.url) == "https://kitesim.invalid/" and req.method == "HEAD" for req in requests)
    assert all("token" not in req.headers and "proxy-authorization" not in req.headers for req in requests)
    assert USER not in caplog.text and PASSWORD not in caplog.text


def test_probe_obeys_existing_upstream_cooldown(admin_client, monkeypatch):
    calls, requests = _capture_http(monkeypatch, lambda _: httpx.Response(429,
                                    headers={"Retry-After": "12"}))
    pid = _create(admin_client)["id"]
    path = f"{PROXIES}/{pid}/test"
    for _ in range(2):
        response = admin_client.post(path)
        assert response.status_code == 429
        assert 0 < int(response.headers["Retry-After"]) <= 12
    assert len(calls) == len(requests) == 1


def test_registration_uses_bound_proxy_without_sending_credentials_to_mail_provider(admin_client, monkeypatch):
    class MailProvider:
        def create(self, *, name):
            return CreatedMailbox(address=f"{name}@example.test", jwt="test-mail-jwt", provider="fake")

        def wait_code(self, jwt, timeout):
            assert jwt == "test-mail-jwt" and timeout == 180
            return "123456"

    monkeypatch.setattr(register, "get_provider", MailProvider)
    monkeypatch.setattr(register.ocr, "solve_captcha", lambda service: (
        service.captcha()["captchaKey"], "key"))

    def respond(request):
        data = {"/index/captcha-image-base64": {"captchaKey": "CODE", "captchaImageBase64": "aW1n"}, "/index/sign-in": "reg-token"}
        return httpx.Response(200, json={"code": 200, "data": data.get(request.url.path)})

    calls, requests = _capture_http(monkeypatch, respond)
    pid = _create(admin_client)["id"]
    aid = _account(admin_client)
    _data(admin_client.patch(f"{ACCOUNTS}/{aid}/proxy", json={"proxy_id": pid}))
    with session_scope() as db:
        account = db.get(Account, aid)
        register.register_one(db, account, "TestOnly!123")
        assert account.register_state == "logged_in" and decrypt(account.token_enc) == "reg-token"
    assert [r.url.path for r in requests] == [
        "/index/send-email", "/index/captcha-image-base64", "/index/sign-up",
        "/index/captcha-image-base64", "/index/sign-in",
    ]
    assert len(calls) == 5 and all(call["proxy"].url.host == "localhost" for call in calls)
