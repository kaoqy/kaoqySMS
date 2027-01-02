"""v0.4.0 Dial provider：mock transport 全覆盖，不发真实请求、不含真实 key。

覆盖：手动 key 登录+同步（每账号一号/ignored/余额/到期估算）、选号认领、
套餐超期拦截、伪支付激活、短信轮询入库、发短信配额 50、guided 注册四步
与 403 pending、错误分类、前缀回退、响应变体、轮询间隔、迁移。
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from backend.app.db import SessionLocal, _make_engine, init_db, session_scope
from backend.app.expiry import shanghai_now, storage_time
from backend.app.models import Account, AuditLog, Number, Sms
from backend.app.providers import ApiError, get_provider
from backend.app.providers.dial import client as dial_client
from backend.app.providers.dial.client import (
    DialClient,
    build_packages,
    estimate_expire_at,
)
from backend.app.routers import public as public_router
from backend.app.schedule import windows_for_provider, windows_from_settings
from backend.app.services import sms as sms_service

FAKE_KEY = "sk_live_test_fake_0001"
GUIDED_KEY = "sk_live_guided_fake_0002"


def _email(prefix="dial"):
    return f"{prefix}-{secrets.token_hex(5)}@example.test"


def _phone():
    return f"+1507555{secrets.randbelow(9000) + 1000:04d}"


def _data(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


class FakeDial:
    """可编程的 Dial 上游 mock（httpx.MockTransport handler）。"""

    def __init__(self):
        self.requests: list[tuple[str, str, dict | None]] = []
        self.prefix_mode = "v1"          # "api" 时 /v1/* 一律 404
        self.upstream_id = f"num-{secrets.token_hex(8)}"
        self.phone = _phone()
        self.created_at = datetime.now(timezone.utc).isoformat().replace(
            "+00:00", "Z")
        self.numbers = [{
            "id": self.upstream_id, "number": self.phone, "country": "US",
            "setupStatus": "ready", "createdAt": self.created_at,
        }]
        self.balance_cents = 350
        self.messages = [{
            "id": f"msg-{secrets.token_hex(4)}",
            "phoneNumberId": self.upstream_id, "from": "+18005550199",
            "body": "Your code is 246810", "createdAt": self.created_at,
            "status": "received", "direction": "inbound",
        }]
        self.numbers_response = None
        self.billing_response = None
        self.account_response = None
        self.send_response = (201, {"message": {"id": "msg-out-1",
                                                "status": "sent"}})
        self.signup_response = (200, {"verificationId": "ver-1"})
        self.verify_email_response = (200, {"registrationId": "reg-1"})
        self.register_number_response = (200, {"ok": True})
        self.verify_number_response = (200, {
            "apiKey": GUIDED_KEY, "phoneNumber": self.phone,
            "phoneNumberId": self.upstream_id, "phoneVerified": True,
            "balance": 3.5,
        })

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = None
        if request.content:
            try:
                body = json.loads(request.content)
            except ValueError:
                body = None
        self.requests.append((request.method, path, body))
        if self.prefix_mode == "api" and path.startswith("/v1/"):
            return httpx.Response(404, json={"error": "not found"})
        for prefix in ("/api/v1", "/v1"):
            if path.startswith(prefix + "/"):
                path = path[len(prefix):]
                break
        auth = request.headers.get("authorization", "")
        if not path.startswith("/auth/") and "sk_live_bad" in auth:
            return httpx.Response(401, json={"error": {"message": "invalid key"}})
        routes = {
            ("GET", "/numbers"): lambda: self.numbers_response
                or (200, {"numbers": self.numbers}),
            ("GET", "/billing"): lambda: self.billing_response or (200, {
                "balanceCents": self.balance_cents,
                "numbersReleaseAt": None,
                "numbers": [{"id": self.upstream_id, "number": self.phone,
                             "releaseAt": None}],
            }),
            ("GET", "/account"): lambda: self.account_response or (200, {
                "id": "acc-123", "email": "owner@example.test",
                "limits": {"numbers": 1},
                "apiKeys": [{"preview": "sk_live_...0001", "current": True}],
            }),
            ("GET", "/messages"): lambda: (200, {"messages": self.messages}),
            ("POST", "/messages"): lambda: self.send_response,
            ("POST", "/auth/signup"): lambda: self.signup_response,
            ("POST", "/auth/verify"): lambda: self.verify_email_response,
            ("POST", "/auth/register-number"):
                lambda: self.register_number_response,
            ("POST", "/auth/verify-number"):
                lambda: self.verify_number_response,
        }
        route = routes.get((request.method, path))
        if route is None:
            return httpx.Response(404, json={"error": "unknown route"})
        status, payload = route()
        return httpx.Response(status, json=payload)


@pytest.fixture()
def dial(monkeypatch):
    fake = FakeDial()
    monkeypatch.setattr(dial_client, "_transport_override",
                        httpx.MockTransport(fake.handler))
    monkeypatch.setattr(dial_client, "_known_prefix", "/v1")
    yield fake
    monkeypatch.setattr(dial_client, "_known_prefix", "/v1")


def _add_dial_account(admin_client, email=None, api_key=FAKE_KEY,
                      try_login=True):
    return _data(admin_client.post("/api/admin/accounts/add", json={
        "provider": "dial", "mode": "manual", "email": email or _email(),
        "fields": {"api_key": api_key}, "try_login": try_login}))


def _synced_number(admin_client, dial):
    data = _add_dial_account(admin_client)
    assert data["login"]["ok"], data
    account_id = data["account"]["id"]
    with SessionLocal() as db:
        number = db.query(Number).filter(
            Number.account_id == account_id).one()
        return account_id, number.id, number.expire_at


# ---------------------------------------------------------------- 元信息/迁移
def test_dial_registered_with_meta(admin_client):
    data = _data(admin_client.get("/api/admin/providers"))
    by_id = {item["id"]: item for item in data["items"]}
    assert "dial" in by_id
    dial_meta = by_id["dial"]
    assert dial_meta["modes"] == ["manual"]
    assert dial_meta["countries"] == [
        {"code": "US", "name": "美国", "assignment": "selected"}]
    for capability in ("manual_account", "available_numbers", "packages",
                       "buy", "renew", "payment", "sms_poll", "sms_send",
                       "balance", "sync_numbers"):
        assert capability in dial_meta["capabilities"]
    fields = {f["name"]: f for f in dial_meta["account_fields"]}
    assert fields["email"]["required_modes"] == ["manual"]
    assert fields["api_key"]["type"] == "password"
    assert fields["api_key"]["secret"] is True
    assert fields["api_key"]["required_modes"] == ["manual"]
    assert "note" in fields
    assert get_provider("dial").password_required_for_login is False


def test_migration_adds_dial_columns(tmp_path):
    path = tmp_path / "legacy-v032.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
          CREATE TABLE accounts (id INTEGER PRIMARY KEY, email TEXT);
          CREATE TABLE numbers (id INTEGER PRIMARY KEY, account_id INTEGER,
                                phone_number TEXT, expire_at DATETIME);
          CREATE TABLE orders (id INTEGER PRIMARY KEY, account_id INTEGER,
                               order_no TEXT);
          CREATE TABLE sms (id INTEGER PRIMARY KEY, number_id INTEGER,
                            remote_id TEXT);
          INSERT INTO accounts VALUES (1, 'legacy@example.test');
          INSERT INTO numbers VALUES (1, 1, '16135550123', NULL);
          INSERT INTO sms VALUES (1, 1, 'm1');
        """)
    engine = _make_engine(f"sqlite:///{path}")
    try:
        init_db(engine)
        init_db(engine)  # 幂等
        with sqlite3.connect(path) as conn:
            assert conn.execute(
                "SELECT provider_fields_enc FROM accounts").fetchone() == ("",)
            assert conn.execute(
                "SELECT upstream_id FROM numbers").fetchone() == (None,)
            assert conn.execute(
                "SELECT direction FROM sms").fetchone() == ("inbound",)
    finally:
        engine.dispose()


# ---------------------------------------------------------------- 到期估算
def test_estimate_expire_at():
    now = datetime(2027, 1, 2, 12, 0, 0)
    # releaseAt 优先
    release = datetime(2027, 5, 1, 0, 0, 0)
    assert estimate_expire_at(release_at=release, created_at=now,
                              balance=100, now=now) == release
    # 开通扣费后余额 $3.50：覆盖后续 2 个锚点 → +3 个月 +7 天宽限
    expire = estimate_expire_at(created_at=now, balance=3.5, now=now)
    assert datetime(2027, 4, 8) <= expire <= datetime(2027, 4, 10)
    # 余额为负：上一个锚点 +7 天（已在宽限期）
    expire = estimate_expire_at(created_at=datetime(2026, 12, 20),
                                balance=-1.5, now=now)
    assert expire == datetime(2026, 12, 27)
    # 无 createdAt：(3.5+1.5)/1.5 个月 ≈ 100 天
    expire = estimate_expire_at(balance=3.5, now=now)
    assert now + timedelta(days=95) <= expire <= now + timedelta(days=105)
    # 封顶 12 个月；余额未知按 1 个月
    assert estimate_expire_at(balance=9999, now=now) <= now + timedelta(days=365)
    assert estimate_expire_at(balance=None, now=now) == datetime(2027, 2, 2, 12)


def test_build_packages_bounded_by_expiry():
    now = datetime(2027, 1, 2, 12, 0, 0)
    packages = build_packages(now + timedelta(days=100), now=now)
    ids = [p["id"] for p in packages]
    assert ids[:3] == ["dial-m1", "dial-m2", "dial-m3"]
    assert ids[-1] == "dial-d100"
    assert all(p["label"] for p in packages)
    # 不足 1 个月：只有按天到到期日
    packages = build_packages(now + timedelta(days=10), now=now)
    assert [p["id"] for p in packages] == ["dial-d10"]
    assert build_packages(now - timedelta(days=1), now=now) == []
    assert build_packages(None, now=now) == []


# ---------------------------------------------------------------- 手动 key + 同步
def test_manual_add_login_and_sync_first_number_only(admin_client, dial):
    dial.numbers.append({
        "id": "num-extra", "number": _phone(), "country": "US",
        "setupStatus": "ready", "createdAt": dial.created_at})
    data = _add_dial_account(admin_client)
    assert data["provider"] == "dial" and data["login"]["ok"], data
    account = data["account"]
    assert account["status"] == "active"
    assert account["has_provider_fields"] is True
    with SessionLocal() as db:
        row = db.get(Account, account["id"])
        assert FAKE_KEY not in (row.provider_fields_enc or "")
        assert row.balance == 3.5
        numbers = db.query(Number).filter(
            Number.account_id == account["id"]).all()
        assert len(numbers) == 1
        number = numbers[0]
        assert number.provider == "dial" and number.country_code == "US"
        assert number.upstream_id == dial.upstream_id
        assert number.order_id is None
        assert number.order_no.startswith("dial-")
        assert number.status == "active"
        # $5 赠金扣首月后余额 $3.50 → 约 3 个月量级
        remaining = storage_time(number.expire_at) - storage_time(shanghai_now())
        assert timedelta(days=80) < remaining < timedelta(days=115)
    # 再次同步：多余号码进 ignored，不重复导入
    result = _data(admin_client.post(
        f"/api/admin/accounts/{account['id']}/sync-numbers"))
    assert result["imported"] == 0 and result["total"] == 2
    assert len(result["ignored"]) == 1
    assert result["ignored"][0]["upstream_id"] == "num-extra"
    assert result["balance"] == 3.5


def test_manual_add_bad_key_keeps_account(admin_client, dial):
    data = _add_dial_account(admin_client, api_key="sk_live_bad_fake")
    assert data["login"]["ok"] is False
    assert data["account"]["status"] == "need_relogin"
    assert data["account"]["has_provider_fields"] is True


def test_available_numbers_hint_before_sync(admin_client, dial):
    data = _add_dial_account(admin_client, try_login=False)
    account_id = data["account"]["id"]
    result = _data(admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers?country=US"))
    assert result["provider"] == "dial"
    assert result["items"] == []
    assert "同步" in (result["hint"] or "")


# ---------------------------------------------------------------- 认领/伪支付/超期
def test_claim_order_pseudo_payment_and_renew(admin_client, dial):
    account_id, number_id, expire_at = _synced_number(admin_client, dial)
    result = _data(admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers?country=US"))
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["phone_number"] == dial.phone
    assert item["upstream_id"] == dial.upstream_id
    package_ids = [p["id"] for p in item["packages"]]
    assert "dial-m1" in package_ids and "dial-m6" not in package_ids

    # 超期套餐直接报错不下单
    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "phone_number": dial.phone,
        "country": "US", "package_id": "dial-m6"})
    assert resp.status_code == 422, resp.text

    order = _data(admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "phone_number": dial.phone,
        "country": "US", "package_id": "dial-m2"}))
    assert order["provider"] == "dial"
    assert order["number_id"] == number_id
    assert order["pay_url"].startswith("dial-pseudo://")
    checked = _data(admin_client.post(
        f"/api/admin/orders/{order['order_no']}/check"))
    assert checked["status"] == "paid"
    assert checked["number"]["id"] == number_id
    with SessionLocal() as db:
        number = db.get(Number, number_id)
        assert number.status == "active"
        assert number.expire_at == expire_at  # 真实到期不被认领延长
        assert number.package_id == "dial-m2"
    # 已认领号码不再出现在选号列表
    result = _data(admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers?country=US"))
    assert result["items"] == [] and "同步" in (result["hint"] or "")
    # 重复认领冲突
    resp = admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "phone_number": dial.phone,
        "country": "US", "package_id": "dial-m1"})
    assert resp.status_code == 409, resp.text

    # 续费超期拦截；正常续费走伪支付且不延长真实到期
    resp = admin_client.post(f"/api/admin/numbers/{number_id}/renew",
                             json={"package_id": "dial-m6"})
    assert resp.status_code == 422, resp.text
    renewal = _data(admin_client.post(
        f"/api/admin/numbers/{number_id}/renew",
        json={"package_id": "dial-m1"}))
    checked = _data(admin_client.post(
        f"/api/admin/orders/{renewal['order_no']}/check"))
    assert checked["status"] == "paid"
    with SessionLocal() as db:
        assert db.get(Number, number_id).expire_at == expire_at


# ---------------------------------------------------------------- 轮询入库/公开过滤
def test_poll_sms_stores_inbound_and_public_excludes_outbound(admin_client, dial):
    account_id, number_id, _ = _synced_number(admin_client, dial)
    with session_scope() as db:
        number = db.get(Number, number_id)
        number.is_public = True
        db.commit()
        assert sms_service.fetch_and_store(db, number) == 1
        assert sms_service.fetch_and_store(db, number) == 0  # 幂等去重
        rows = db.query(Sms).filter(Sms.number_id == number_id).all()
        assert len(rows) == 1
        assert rows[0].direction == "inbound"
        assert rows[0].code == "246810"
        assert rows[0].was_public is True
        # 即使 outbound 被误标 was_public，公开查询也必须过滤
        db.add(Sms(number_id=number_id, direction="outbound",
                   remote_id="out-public-check", sender=dial.phone,
                   receiver="+15075550111", content="secret outbound",
                   was_public=True, owner_user_id=None))
        db.commit()
        items, total = public_router.read_sms(db, number_id, 50)
        assert total == 1
        assert all("outbound" not in item["content"] for item in items)


# ---------------------------------------------------------------- 发短信配额
def test_send_sms_quota_and_10dlc_error(admin_client, dial):
    account_id, number_id, _ = _synced_number(admin_client, dial)
    # 10DLC 拒绝透传且不占配额
    dial.send_response = (403, {"error": {
        "message": "10DLC registration required for US messaging"}})
    resp = admin_client.post(f"/api/admin/numbers/{number_id}/sms/send",
                             json={"to": "+15075550111", "content": "hi"})
    assert resp.status_code == 502, resp.text
    assert "10DLC" in resp.json()["error"]["message"]
    detail = _data(admin_client.get(f"/api/admin/numbers/{number_id}"))
    assert detail["sms_send_quota"] == {"used": 0, "limit": 50,
                                        "remaining": 50}
    # 成功发送落库 outbound 并返回剩余配额
    dial.send_response = (201, {"message": {"id": "msg-out-ok",
                                            "status": "queued"}})
    sent = _data(admin_client.post(
        f"/api/admin/numbers/{number_id}/sms/send",
        json={"to": "5075550111", "content": "hello"}))
    assert sent["remote_id"] == "msg-out-ok"
    assert sent["sms_send_quota"] == {"used": 1, "limit": 50, "remaining": 49}
    with SessionLocal() as db:
        # 失败记录保留在发信箱（send_status=failed）但不占配额
        failed = db.query(Sms).filter(Sms.number_id == number_id,
                                      Sms.direction == "outbound",
                                      Sms.send_status == "failed").one()
        assert failed.content == "hi"
        row = db.query(Sms).filter(Sms.number_id == number_id,
                                   Sms.direction == "outbound",
                                   Sms.send_status != "failed").one()
        assert row.receiver == "+15075550111"
        assert row.was_public is False and row.owner_user_id is None
    # 填满到 50 条后拦截
    with session_scope() as db:
        db.add_all([Sms(number_id=number_id, direction="outbound",
                        remote_id=f"out-fill-{i}", sender=dial.phone,
                        receiver="+15075550111", content="x")
                    for i in range(49)])
        db.commit()
    resp = admin_client.post(f"/api/admin/numbers/{number_id}/sms/send",
                             json={"to": "+15075550111", "content": "hi"})
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "SMS_SEND_QUOTA_EXCEEDED"
    listing = _data(admin_client.get(
        "/api/admin/numbers?provider=dial&size=100"))
    mine = [n for n in listing["items"] if n["id"] == number_id]
    assert mine and mine[0]["sms_send_quota"]["remaining"] == 0
    assert mine[0]["upstream_id"] == dial.upstream_id


# ---------------------------------------------------------------- guided 注册
def test_guided_register_four_steps(admin_client, dial):
    email = _email("guided")
    start = _data(admin_client.post("/api/admin/accounts/dial/register/start",
                                    json={"email": email}))
    assert start["register_state"] == "dial_awaiting_email_code"
    assert start["next_step"] == "verify_email"
    account_id = start["account_id"]

    verified = _data(admin_client.post(
        "/api/admin/accounts/dial/register/verify-email",
        json={"account_id": account_id, "code": "123456"}))
    assert verified["register_state"] == "dial_awaiting_phone"
    assert verified["next_step"] == "register_number"

    bound = _data(admin_client.post(
        "/api/admin/accounts/dial/register/register-number",
        json={"account_id": account_id, "phone_number": dial.phone}))
    assert bound["register_state"] == "dial_awaiting_sms_code"
    assert bound["next_step"] == "verify_number"

    done = _data(admin_client.post(
        "/api/admin/accounts/dial/register/verify-number",
        json={"account_id": account_id, "code": "654321"}))
    assert done["next_step"] == "done"
    assert done["account"]["status"] == "active"
    assert done["sync"]["imported"] == 1
    with SessionLocal() as db:
        account = db.get(Account, account_id)
        assert GUIDED_KEY not in (account.provider_fields_enc or "")
        assert GUIDED_KEY not in (account.token_enc or "")
        number = db.query(Number).filter(
            Number.account_id == account_id).one()
        assert number.upstream_id == dial.upstream_id
        # 审计绝不记录 code/key
        payloads = [str(row.payload) for row in db.query(AuditLog).filter(
            AuditLog.target_id == str(account_id)).all()]
        joined = " ".join(payloads)
        assert "123456" not in joined and "654321" not in joined
        assert GUIDED_KEY not in joined
    # 上游请求带上了 registrationId
    register_calls = [body for method, path, body in dial.requests
                      if path.endswith("/auth/register-number")]
    assert register_calls and register_calls[0]["registrationId"] == "reg-1"


def test_guided_signup_paused_pending_then_coupon(admin_client, dial):
    dial.signup_response = (403, {"error":
                                  "Signups are paused; a coupon is required"})
    email = _email("paused")
    start = _data(admin_client.post("/api/admin/accounts/dial/register/start",
                                    json={"email": email}))
    assert start["register_state"] == "dial_pending_coupon"
    assert start["next_step"] == "coupon"
    assert "coupon" in start["message"]
    account_id = start["account_id"]
    # 同一 pending 邮箱带 coupon 重试续跑（不报邮箱冲突）
    dial.signup_response = (200, {"verificationId": "ver-2"})
    retry = _data(admin_client.post("/api/admin/accounts/dial/register/start",
                                    json={"email": email,
                                          "coupon": "TEST-COUPON"}))
    assert retry["account_id"] == account_id
    assert retry["register_state"] == "dial_awaiting_email_code"
    signup_bodies = [body for method, path, body in dial.requests
                     if path.endswith("/auth/signup")]
    assert signup_bodies[-1]["coupon"] == "TEST-COUPON"
    with SessionLocal() as db:
        payloads = " ".join(str(row.payload) for row in db.query(AuditLog)
                            .filter(AuditLog.target_id == str(account_id)))
        assert "TEST-COUPON" not in payloads


def test_guided_email_conflict_friendly(admin_client, dial):
    data = _add_dial_account(admin_client, try_login=False)
    email = data["account"]["email"]
    resp = admin_client.post("/api/admin/accounts/dial/register/start",
                             json={"email": email})
    assert resp.status_code == 409, resp.text
    assert "已经添加" in resp.json()["error"]["message"]


def test_guided_verify_email_direct_activation(admin_client, dial):
    dial.verify_email_response = (200, {
        "apiKey": GUIDED_KEY, "accountId": "acc-9",
        "phoneNumber": dial.phone, "phoneVerified": True, "balance": 3.5})
    start = _data(admin_client.post("/api/admin/accounts/dial/register/start",
                                    json={"email": _email("direct")}))
    done = _data(admin_client.post(
        "/api/admin/accounts/dial/register/verify-email",
        json={"account_id": start["account_id"], "code": "111111"}))
    assert done["next_step"] == "done"
    assert done["account"]["status"] == "active"
    assert done["sync"]["imported"] == 1


# ---------------------------------------------------------------- 传输/解析变体
def test_prefix_fallback_remembered(dial):
    dial.prefix_mode = "api"
    client = DialClient(api_key=FAKE_KEY)
    info = client.status()
    assert info["balance"] == 3.5
    v1_hits = [path for _, path, _ in dial.requests
               if path.startswith("/v1/")]
    assert len(v1_hits) == 1  # 只有第一次探路，后续直达 /api/v1
    client2 = DialClient(api_key=FAKE_KEY)
    client2.account()
    v1_hits = [path for _, path, _ in dial.requests
               if path.startswith("/v1/")]
    assert len(v1_hits) == 1


def test_response_variants(dial):
    dial.numbers_response = (200, {"phoneNumbers": [{
        "phoneNumberId": "num-var", "phoneNumber": dial.phone,
        "status": "ready", "created_at": dial.created_at}]})
    dial.billing_response = (200, {"data": {"balance": 7.25}})
    dial.account_response = (200, {"account": {
        "id": 42, "email": "nested@example.test",
        "apiKeys": [{"preview": "sk_live_...x", "current": True}]}})
    client = DialClient(api_key=FAKE_KEY)
    numbers = client.list_numbers()
    assert numbers[0]["upstream_id"] == "num-var"
    assert numbers[0]["phone_number"] == dial.phone
    assert numbers[0]["setup_status"] == "ready"
    info = client.status()
    assert info["id"] == 42 and info["balance"] == 7.25
    assert info["email"] == "nested@example.test"


def test_error_classification(dial):
    cases = [
        (401, {"error": "bad key"}, "auth"),
        (402, {"error": {"message": "insufficient balance"}}, "business"),
        (403, {"error": "signups paused"}, "business"),
        (409, {"message": "phone already registered"}, "business"),
        (422, {"error": "disposable email domain"}, "validation"),
        (500, {"error": "boom"}, "transient"),
    ]
    for status, payload, category in cases:
        dial.account_response = (status, payload)
        client = DialClient(api_key=FAKE_KEY)
        with pytest.raises(ApiError) as exc:
            client.account()
        assert exc.value.code == status
        assert exc.value.category == category
    # 429 带 Retry-After
    def rate_limited(request):
        return httpx.Response(429, json={"error": "slow down"},
                              headers={"Retry-After": "17"})

    client = DialClient(api_key=FAKE_KEY,
                        transport=httpx.MockTransport(rate_limited))
    with pytest.raises(ApiError) as exc:
        client.account()
    assert exc.value.category == "rate_limited"
    assert exc.value.retry_after == 17


def test_poll_windows_provider_aware(monkeypatch):
    dial_windows = windows_for_provider("dial")
    assert (dial_windows.min_interval, dial_windows.max_interval) == (5, 15)
    for idle in (0, 3, 10, 50):
        assert 5 <= dial_windows.seconds(idle_polls=idle) <= 15
    kite_windows = windows_from_settings({})
    assert (kite_windows.min_interval, kite_windows.max_interval) == (25, 45)
    # 公开刷新：Dial 默认 10s/下限 5s，kitesim 下限 30s
    monkeypatch.setattr(public_router.settings_store, "get_int",
                        lambda key, default=0: 1)
    assert public_router.public_refresh_interval("dial") == 5
    assert public_router.public_refresh_interval("kitesim") == 30
    monkeypatch.setattr(
        public_router.settings_store, "get_int",
        lambda key, default=0: default)
    assert public_router.public_refresh_interval("dial") == 10


def test_poll_sms_real_shape_variants_and_grouped_code():
    """真实形状回归：WhatsApp 分组验证码、metadata.otpCode、号码替换后
    phoneNumberId 变化但 to 对得上、receivedAt 时间字段。"""
    from backend.app.services.account_ops import extract_code

    assert extract_code("您的 WhatsApp 验证码: 733-915\n请不要共享") == "733915"
    assert extract_code("code 246 810 ok") == "246810"
    assert extract_code("Your code is 246810") == "246810"
    assert extract_code("no code here") is None

    def handler(request):
        return httpx.Response(200, json={"messages": [
            {"id": "msg-wa", "phoneNumberId": "pn_replaced_new",
             "from": "+18336241791", "to": "+15077075015",
             "body": "您的 WhatsApp 验证码: 733-915",
             "receivedAt": "2027-01-02T09:50:23.797Z",
             "direction": "inbound", "status": "received"},
            {"id": "msg-otp", "phoneNumberId": "pn_old",
             "from": "12345", "to": "+15077075015",
             "body": "verification", "createdAt": "2027-01-02T09:51:00Z",
             "direction": "inbound", "metadata": {"otpCode": "112233"}},
            {"id": "msg-other", "phoneNumberId": "pn_other",
             "from": "12345", "to": "+15075559999",
             "body": "not mine 999999", "direction": "inbound"},
            {"id": "msg-out", "phoneNumberId": "pn_old",
             "from": "+15077075015", "to": "+15075550111",
             "body": "outbound 888888", "direction": "outbound"},
        ]})

    client = DialClient(api_key=FAKE_KEY,
                        transport=httpx.MockTransport(handler))
    result = client.poll_sms("pn_old", "+15077075015")
    notes = {n["remote_id"]: n for n in result["messages"]}
    assert set(notes) == {"msg-wa", "msg-otp"}
    assert notes["msg-wa"]["send_time"] == "2027-01-02T09:50:23.797Z"
    assert notes["msg-otp"]["code"] == "112233"
