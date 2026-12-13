"""v0.1.6: 用户 API Key、号码范围与 MCP Streamable HTTP。"""
from __future__ import annotations

import time
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.db import session_scope
from backend.app.expiry import shanghai_now, storage_time
from backend.app.main import app
from backend.app.models import Account, ApiKey, Number, Sms, User
from backend.app.routers import mcp, site
from backend.app.services import sms
from backend.app.traffic import RateLimiter

PASSWORD = "local-mcp-test"


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(site, "_limiter", RateLimiter())
    monkeypatch.setattr(mcp, "_limiter", RateLimiter())


def sign_up(client, username=None):
    username = username or f"mcp-{uuid4().hex[:10]}"
    body = {"username": username, "password": PASSWORD}
    assert client.post("/api/site/register", json=body).status_code == 201
    assert client.post("/api/site/login", json=body).status_code == 200
    return username


def new_number(*, expiry_days=45, order_id=27):
    with session_scope() as db:
        account = Account(email=f"mcp-{uuid4().hex}@example.test")
        db.add(account)
        db.flush()
        phone = f"1613555{int(uuid4().hex[:8], 16) % 10000:04d}"
        number = Number(account_id=account.id, status="active", phone_number=phone,
                        phone_display=f"+1 613 {phone[-7:-4]} {phone[-4:]}", country_code="CA",
                        package_id="pack_demo", order_id=order_id,
                        expire_at=storage_time(shanghai_now() + timedelta(days=expiry_days)))
        db.add(number)
        db.flush()
        return number.id, number.public_slug


def claim(admin_client, slug, *, days=30, buyer=None):
    code = admin_client.post("/api/admin/redeem/redeem-codes",
                             json={"package_id": "pack_demo", "duration_days": days}
                             ).json()["data"]["codes"][0]
    response = (buyer or admin_client).post("/api/site/redeem",
                                            json={"number_id": slug, "code": code})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def create_key(client, *, name="agent", number_ids=None):
    response = client.post("/api/site/api-keys", json={"name": name, "number_ids": number_ids})
    assert response.status_code == 201, response.text
    return response.json()["data"]


def rpc(client, token, method, params=None, request_id=1):
    return client.post("/api/mcp", json={"jsonrpc": "2.0", "id": request_id,
                                         "method": method, "params": params or {}},
                       headers={"Authorization": f"Bearer {token}"})


def tool(client, token, name, arguments=None):
    response = rpc(client, token, "tools/call", {"name": name, "arguments": arguments or {}})
    assert response.status_code == 200, response.text
    return response.json()["result"]


def test_api_key_is_scoped_and_secret_shown_once(admin_client):
    sign_up(admin_client)
    first_id, first_slug = new_number()
    second_id, second_slug = new_number()
    claim(admin_client, first_slug)
    claim(admin_client, second_slug)
    created = create_key(admin_client, number_ids=[first_id])
    assert created["key"].startswith("ksms_")
    assert created["number_ids"] == [first_id] and created["all_numbers"] is False
    assert created["numbers"][0]["id"] == first_id

    listing = admin_client.get("/api/site/api-keys").json()["data"]
    assert len(listing["items"]) == 1
    assert created["key"] not in admin_client.get("/api/site/api-keys").text
    assert listing["items"][0]["prefix"].startswith("ksms_")
    assert listing["endpoint"] == "/api/mcp"

    with session_scope() as db:
        stored = db.query(ApiKey).one()
        assert stored.key_hash != created["key"] and len(stored.key_hash) == 64

    assert admin_client.post("/api/site/api-keys", json={"name": "x", "number_ids": [999999]}
                             ).json()["error"]["code"] == "VALIDATION"

    admin_list = admin_client.get("/api/admin/api-keys").json()["data"]
    assert admin_list["total"] >= 1
    assert any(item["id"] == created["id"] and item["user_id"] == created["user_id"]
               for item in admin_list["items"])


def test_mcp_initialize_list_and_scope(admin_client, monkeypatch):
    sign_up(admin_client)
    number_id, slug = new_number()
    other_id, other_slug = new_number()
    claim(admin_client, slug)
    claim(admin_client, other_slug)
    key = create_key(admin_client, number_ids=[number_id])["key"]

    init = rpc(admin_client, key, "initialize", {"protocolVersion": "2025-06-18"})
    assert init.status_code == 200
    result = init.json()["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["serverInfo"]["name"] == "kaoqySMS"
    assert "tools" in result["capabilities"]

    listed = rpc(admin_client, key, "tools/list").json()["result"]["tools"]
    names = {tool["name"] for tool in listed}
    assert {"list_numbers", "list_messages", "get_latest_code", "wait_for_code",
            "refresh_number", "get_number"} <= names

    numbers = tool(admin_client, key, "list_numbers")
    assert numbers["isError"] is False
    items = numbers["structuredContent"]["numbers"]
    assert [item["number_id"] for item in items] == [number_id]
    assert "entitlement_expire_at" in items[0] and "days_left" in items[0]
    # 上游真实到期时间绝不出现。
    upstream = (shanghai_now() + timedelta(days=45)).date().isoformat()
    assert upstream not in numbers["content"][0]["text"]

    denied = tool(admin_client, key, "get_number", {"number_id": other_id})
    assert denied["isError"] is True and "授权范围" in denied["content"][0]["text"]


def test_mcp_refresh_is_rate_limited_and_resets_plan(admin_client, monkeypatch):
    sign_up(admin_client)
    number_id, slug = new_number()
    claim(admin_client, slug)
    key = create_key(admin_client, number_ids=[number_id])["key"]
    calls = []

    def fake_fetch(db, number, kite=None, notify_new=True):
        calls.append(number.id)
        return 1

    monkeypatch.setattr(sms, "fetch_and_store", fake_fetch)
    with session_scope() as db:
        number = db.get(Number, number_id)
        user = db.query(User).filter(User.username.like("mcp-%")).order_by(User.id.desc()).first()
        db.add(Sms(number_id=number_id, owner_user_id=user.id, remote_id="r1",
                   content="Your code is 123456", code="123456", sender="BANK"))

    first = tool(admin_client, key, "list_messages", {"number_id": number_id, "refresh": True})
    assert first["isError"] is False
    data = first["structuredContent"]
    assert data["refreshed"] is True and data["added"] == 1
    assert data["messages"][0]["code"] == "123456"
    assert calls == [number_id]

    second = tool(admin_client, key, "list_messages", {"number_id": number_id, "refresh": True})
    assert second["isError"] is False
    assert second["structuredContent"]["refreshed"] is False
    assert "refresh_error" in second["structuredContent"]
    assert calls == [number_id]  # 第二次被限流，没有再次请求上游

    latest = tool(admin_client, key, "get_latest_code", {"number_id": number_id})
    assert latest["structuredContent"]["code"] == "123456"

    # 手动刷新后，后台该号码的下一轮时间从当前时刻重新计算。
    with session_scope() as db:
        number = db.get(Number, number_id)
        started = time.monotonic()
        result = sms.request_refresh(db, number)
    assert result["refreshed"] is True
    assert sms._plan.next_poll_at[number_id] > started


def test_mcp_requires_valid_key_and_admin_can_disable(admin_client):
    sign_up(admin_client)
    number_id, slug = new_number()
    claim(admin_client, slug)
    created = create_key(admin_client, number_ids=[number_id])

    assert rpc(admin_client, "ksms_" + "x" * 40, "tools/list").status_code == 401
    assert admin_client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
                             ).status_code == 401

    assert admin_client.put("/api/admin/settings", json={"values": {"mcp_enabled": False}}).status_code == 200
    disabled = rpc(admin_client, created["key"], "tools/list")
    assert disabled.status_code == 403
    assert admin_client.put("/api/admin/settings", json={"values": {"mcp_enabled": True}}).status_code == 200

    assert admin_client.delete(f"/api/site/api-keys/{created['id']}").status_code == 200
    assert rpc(admin_client, created["key"], "tools/list").status_code == 401
    assert admin_client.get("/api/site/api-keys").json()["data"]["items"] == []


def test_mcp_never_leaks_another_users_number(admin_client):
    sign_up(admin_client)
    number_id, slug = new_number()
    claim(admin_client, slug)
    key = create_key(admin_client, number_ids=None)["key"]

    with TestClient(app) as other:
        other_name = sign_up(other)
        other_id, other_slug = new_number()
        claim(admin_client, other_slug, buyer=other)
        denied = tool(other, key, "get_number", {"number_id": other_id})
        assert denied["isError"] is True
        del other_id

        # 同一个 Key 只属于第一个用户，不能读到第二个用户的号码。
        listed = tool(admin_client, key, "list_numbers")["structuredContent"]["numbers"]
        assert {item["number_id"] for item in listed} == {number_id}
        with session_scope() as db:
            assert db.query(User).filter_by(username=other_name).one()
