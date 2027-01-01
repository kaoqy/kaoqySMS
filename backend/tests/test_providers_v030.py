"""v0.3.0 上游插件化：迁移 / 注册表 / provider 路由 / 添加账号 / 筛选。

全部 mock 上游（fake provider 插件），不发真实请求。
"""
from __future__ import annotations

import secrets
import sqlite3

import pytest

from backend.app.db import SessionLocal, _make_engine, init_db, session_scope
from backend.app.models import Account, Number, Order, Proxy
from backend.app.providers import (
    AccountField,
    ApiError,
    Provider,
    ProviderMeta,
    get_provider,
    register_provider,
    set_enabled,
    unregister_provider,
)
from backend.app.routers import accounts as accounts_router
from backend.app.services import sms as sms_service


def _email(prefix="prov"):
    return f"{prefix}-{secrets.token_hex(5)}@example.test"


def _data(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


# ---------------------------------------------------------------- fake 插件
class FakeClient:
    def status(self):
        return {"id": 99, "balance": 3.5}

    def available_numbers(self, country):
        return [{"phone_number": "16135550199", "buy_price": 1.0}]

    def packages(self, country, phone_number):
        return [{"id": "fake-pkg", "buy_price": 1.0,
                 "duration_type": 1, "duration_value": 1}]

    def buy(self, country, phone_number, package_id):
        return {"order_no": f"FAKE-{secrets.token_hex(6)}",
                "phone_number": phone_number, "country_code": country,
                "paid_amount": 1.0}

    def order_detail(self, order_no):
        return {"id": 4242, "order_status": "2",
                "phone_number": "16135550199", "country_code": "CA",
                "expireTime": "2099-01-01T00:00:00"}

    def create_payment(self, *, order_no, amount, pay_method_id=None):
        return {"pay_url": "https://pay.invalid/x", "pay_form_html": "<form/>",
                "out_trans_no": "FT-1", "out_trade_no": "FT-2",
                "channel_amount": 7.0, "channel_currency": "HKD"}

    def check_payment(self, out_trans_no):
        return {"return_code": "0000", "result_code": "0000",
                "message": "ok", "raw": {"returnCode": "0000"}}

    def poll_sms(self, order_id, phone_number):
        return {"messages": [{"remote_id": "m1", "sender": "+1000",
                              "receiver": phone_number,
                              "content": "code 654321",
                              "send_time": "2099-01-01 00:00:00"}],
                "order_info": None}


class FakeProvider(Provider):
    meta = ProviderMeta(
        id="fakeprov", name="Fake Provider", description="测试插件",
        countries=({"code": "CA", "name": "加拿大", "assignment": "selected"},),
        capabilities=("manual_account", "available_numbers", "packages", "buy",
                      "payment", "sms_poll", "keepalive", "balance"),
        modes=("manual",),
        account_fields=(
            AccountField("email", "邮箱", type="email", modes=("manual",),
                         required_modes=("manual",)),
            AccountField("password", "密码", type="password", secret=True,
                         required_modes=("manual",)),
            AccountField("api_key", "API Key", modes=("manual",), secret=True),
        ),
    )

    def create_client(self, context):
        return FakeClient()

    def login(self, client, email, password):
        return "fake-token"

    def default_pay_method_id(self):
        return 2


@pytest.fixture()
def fake_provider():
    register_provider(FakeProvider())
    yield "fakeprov"
    unregister_provider("fakeprov")
    set_enabled("kitesim", True)


def _fake_account(email=None):
    with session_scope() as db:
        acc = Account(email=email or _email("fake"), provider="fakeprov",
                      status="active", password_enc="", token_enc="")
        db.add(acc)
        db.flush()
        return acc.id


# ---------------------------------------------------------------- 迁移
def test_migration_adds_provider_and_backfills(tmp_path):
    path = tmp_path / "legacy-v023.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
          CREATE TABLE accounts (id INTEGER PRIMARY KEY, email TEXT);
          CREATE TABLE numbers (id INTEGER PRIMARY KEY, account_id INTEGER,
                                phone_number TEXT, expire_at DATETIME);
          CREATE TABLE orders (id INTEGER PRIMARY KEY, account_id INTEGER,
                               order_no TEXT);
          INSERT INTO accounts VALUES (1, 'legacy@example.test');
          INSERT INTO numbers VALUES (1, 1, '16135550123', NULL);
          INSERT INTO orders VALUES (1, 1, 'LEGACY-1');
        """)
    engine = _make_engine(f"sqlite:///{path}")
    try:
        init_db(engine)
        init_db(engine)  # 幂等
        with sqlite3.connect(path) as conn:
            for table in ("accounts", "numbers", "orders"):
                cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
                assert "provider" in cols
                assert conn.execute(
                    f"SELECT provider FROM {table}").fetchall() == [("kitesim",)]
            indexes = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'")}
            assert {"ix_accounts_provider", "ix_numbers_provider",
                    "ix_orders_provider"} <= indexes
            conn.execute("UPDATE accounts SET provider=''")
            conn.commit()
        init_db(engine)  # 空串兜底回填
        with sqlite3.connect(path) as conn:
            assert conn.execute("SELECT provider FROM accounts").fetchone() == ("kitesim",)
    finally:
        engine.dispose()


# ---------------------------------------------------------------- 注册表与 API
def test_registry_unknown_provider_errors():
    with pytest.raises(ApiError) as exc:
        get_provider("no-such-provider")
    assert exc.value.code == "UNKNOWN_PROVIDER"


def test_providers_list_api(admin_client, fake_provider):
    data = _data(admin_client.get("/api/admin/providers"))
    by_id = {item["id"]: item for item in data["items"]}
    assert {"kitesim", "fakeprov"} <= set(by_id)
    kite = by_id["kitesim"]
    assert kite["name"] == "KiteSim" and kite["enabled"] is True
    assert "auto_register" in kite["capabilities"]
    assert kite["modes"] == ["auto", "manual"]
    assert {c["code"] for c in kite["countries"]} == {"CA", "US", "AU"}
    fields = {f["name"]: f for f in kite["account_fields"]}
    assert fields["email"]["required_modes"] == ["manual"]
    assert fields["password"]["secret"] is True
    assert isinstance(kite["accounts_count"], int)
    one = _data(admin_client.get("/api/admin/providers/kitesim"))
    assert one["id"] == "kitesim"
    assert admin_client.get("/api/admin/providers/nope").status_code == 404


def test_provider_toggle_persists_and_blocks_add(admin_client):
    try:
        data = _data(admin_client.patch("/api/admin/providers/kitesim",
                                        json={"enabled": False}))
        assert data["enabled"] is False
        resp = admin_client.post("/api/admin/accounts/add", json={
            "provider": "kitesim", "mode": "manual", "email": _email(),
            "password": "Passw0rd!1", "try_login": False})
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "PROVIDER_DISABLED"
        # 已有账号列表/筛选不受停用影响
        assert admin_client.get(
            "/api/admin/accounts?provider=kitesim").status_code == 200
    finally:
        _data(admin_client.patch("/api/admin/providers/kitesim",
                                 json={"enabled": True}))
    assert admin_client.patch("/api/admin/providers/nope",
                              json={"enabled": True}).status_code == 404


# ---------------------------------------------------------------- 添加账号
def _make_proxy(admin_client, name=None):
    return _data(admin_client.post("/api/admin/proxies", json={
        "name": name or f"p-{secrets.token_hex(3)}",
        "host": "localhost", "port": 1080}))


def test_add_manual_proxy_modes(admin_client):
    proxy = _make_proxy(admin_client)
    # none：直连
    data = _data(admin_client.post("/api/admin/accounts/add", json={
        "provider": "kitesim", "mode": "manual", "email": _email(),
        "password": "Passw0rd!1", "try_login": False, "proxy_mode": "none"}))
    assert data["mode"] == "manual" and data["provider"] == "kitesim"
    assert data["account"]["provider"] == "kitesim"
    assert data["account"]["proxy_id"] is None and data["proxy_ids"] == [None]
    # specified：指定代理
    data = _data(admin_client.post("/api/admin/accounts/add", json={
        "mode": "manual", "email": _email(), "password": "Passw0rd!1",
        "try_login": False, "proxy_mode": "specified", "proxy_id": proxy["id"]}))
    assert data["account"]["proxy_id"] == proxy["id"]
    # random：从启用池抽取（结果必在启用池内）
    data = _data(admin_client.post("/api/admin/accounts/add", json={
        "mode": "manual", "email": _email(), "password": "Passw0rd!1",
        "try_login": False, "proxy_mode": "random"}))
    with SessionLocal() as db:
        active_ids = {row[0] for row in db.query(Proxy.id)
                      .filter(Proxy.status == "active").all()}
    assert data["account"]["proxy_id"] in active_ids
    # 冲突组合报错
    for body in ({"proxy_mode": "none", "proxy_id": proxy["id"]},
                 {"proxy_mode": "random", "proxy_id": proxy["id"]},
                 {"proxy_mode": "specified"}):
        resp = admin_client.post("/api/admin/accounts/add", json={
            "mode": "manual", "email": _email(), "password": "Passw0rd!1",
            "try_login": False, **body})
        assert resp.status_code == 422, resp.text


def test_add_random_proxy_empty_pool(admin_client):
    with SessionLocal() as db:
        active = db.query(Proxy).filter(Proxy.status == "active").all()
        ids = [p.id for p in active]
        for p in active:
            p.status = "disabled"
        db.commit()
    try:
        resp = admin_client.post("/api/admin/accounts/add", json={
            "mode": "manual", "email": _email(), "password": "Passw0rd!1",
            "try_login": False, "proxy_mode": "random"})
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "PROXY_POOL_EMPTY"
    finally:
        with SessionLocal() as db:
            for pid in ids:
                row = db.get(Proxy, pid)
                if row is not None:
                    row.status = "active"
            db.commit()


def test_add_account_validation(admin_client, fake_provider):
    cases = [
        ({"provider": "nope", "mode": "manual", "email": _email(),
          "password": "x"}, 422, "UNKNOWN_PROVIDER"),
        ({"provider": "fakeprov", "mode": "auto"}, 422, "PROVIDER_UNSUPPORTED"),
        ({"provider": "kitesim", "mode": "manual", "password": "x"},
         422, "VALIDATION"),                                   # 缺 email
        ({"provider": "kitesim", "mode": "manual", "email": "bad",
          "password": "x"}, 422, "VALIDATION"),                # 邮箱格式
        ({"provider": "kitesim", "mode": "manual", "email": _email(),
          "password": "x", "fields": {"undeclared": "1"}},
         422, "VALIDATION"),                                   # 未声明字段
        ({"provider": "kitesim", "mode": "auto", "country": "XX"},
         422, "VALIDATION"),                                   # select 越界
        ({"provider": "kitesim", "mode": "auto",
          "fields": {"email": _email()}}, 422, "VALIDATION"),  # 字段模式不符
    ]
    for body, status, code in cases:
        resp = admin_client.post("/api/admin/accounts/add",
                                 json={"try_login": False, **body})
        assert resp.status_code == status, (body, resp.text)
        assert resp.json()["error"]["code"] == code, (body, resp.text)


def test_add_auto_routes_provider_and_proxies(admin_client, monkeypatch):
    captured = {}

    def fake_batch(db, count, password=None, invite="", country=None,
                   proxy_id=None, provider="kitesim", proxy_ids=None):
        captured.update(count=count, provider=provider, proxy_ids=proxy_ids,
                        invite=invite, country=country)
        return {"task_id": "reg_test", "account_ids": [900001, 900002],
                "provider": provider}

    monkeypatch.setattr(accounts_router.register_service,
                        "register_batch", fake_batch)
    proxy = _make_proxy(admin_client)
    data = _data(admin_client.post("/api/admin/accounts/add", json={
        "provider": "kitesim", "mode": "auto", "count": 2, "invite": "INV",
        "country": "US", "proxy_mode": "specified", "proxy_id": proxy["id"]}))
    assert data["mode"] == "auto" and data["task_id"] == "reg_test"
    assert data["account"] is None and data["proxy_ids"] == [proxy["id"]] * 2
    assert captured == {"count": 2, "provider": "kitesim",
                        "proxy_ids": [proxy["id"]] * 2,
                        "invite": "INV", "country": "US"}
    # 旧注册接口同样支持 provider/proxy_mode 且响应带 provider
    data = _data(admin_client.post("/api/admin/accounts/register", json={
        "count": 1, "provider": "kitesim", "proxy_mode": "none"}))
    assert data["provider"] == "kitesim" and data["proxy_ids"] == [None]


def test_legacy_manual_create_defaults_kitesim(admin_client):
    data = _data(admin_client.post("/api/admin/accounts", json={
        "email": _email("legacy"), "password": "Passw0rd!1",
        "try_login": False}))
    assert data["account"]["provider"] == "kitesim"


# ---------------------------------------------------------------- provider 路由
def test_fake_provider_end_to_end(admin_client, fake_provider):
    account_id = _fake_account()
    # 选号按账号 provider 路由
    data = _data(admin_client.get(
        f"/api/admin/accounts/{account_id}/available-numbers?country=CA"))
    assert data["provider"] == "fakeprov"
    assert data["items"][0]["phone_number"] == "16135550199"
    assert data["items"][0]["provider"] == "fakeprov"
    # 下单
    data = _data(admin_client.post("/api/admin/orders", json={
        "account_id": account_id, "phone_number": "16135550199",
        "country": "CA", "package_id": "fake-pkg"}))
    assert data["provider"] == "fakeprov" and data["pay_url"]
    order_no = data["order_no"]
    with SessionLocal() as db:
        order = db.query(Order).filter(Order.order_no == order_no).one()
        number = db.get(Number, order.number_id)
        assert order.provider == number.provider == "fakeprov"
        number_id = number.id
    # 支付确认
    data = _data(admin_client.post(f"/api/admin/orders/{order_no}/check"))
    assert data["status"] == "paid" and data["provider"] == "fakeprov"
    assert data["number"]["provider"] == "fakeprov"
    # 短信轮询经插件
    with session_scope() as db:
        number = db.get(Number, number_id)
        assert sms_service.fetch_and_store(db, number) == 1
    # verify/balance 经插件 status
    data = _data(admin_client.post(f"/api/admin/accounts/{account_id}/verify"))
    assert data["valid"] is True and data["provider"] == "fakeprov"
    assert data["balance"] == 3.5


def test_provider_filters(admin_client, fake_provider):
    account_id = _fake_account()
    with session_scope() as db:
        number = Number(account_id=account_id, provider="fakeprov",
                        phone_number="16135550198", status="active")
        order = Order(account_id=account_id, provider="fakeprov",
                      phone_number="16135550198",
                      order_no=f"FAKE-F-{secrets.token_hex(4)}", status="paid")
        db.add_all([number, order])
        db.commit()
    for path in ("/api/admin/accounts", "/api/admin/numbers", "/api/admin/orders"):
        items = _data(admin_client.get(f"{path}?provider=fakeprov&size=100"))["items"]
        assert items and all(i["provider"] == "fakeprov" for i in items), path
        resp = admin_client.get(f"{path}?provider=nope")
        assert resp.status_code == 422, path
        assert resp.json()["error"]["code"] == "UNKNOWN_PROVIDER"
    items = _data(admin_client.get(
        "/api/admin/accounts?provider=kitesim&size=5"))["items"]
    assert all(i["provider"] == "kitesim" for i in items)
