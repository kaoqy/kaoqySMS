"""发短信权限矩阵 + 发信箱（v0.4.0 优化轮）。

公开号码：登录用户可发、未登录 401；私有号码：仅持有者/管理员，
非持有者 404；配额每上游账号 50 条所有发送者合并计数、失败不占；
发信箱用户只看自己、管理员看全部；kitesim 不支持发信直接拦截。
"""
from __future__ import annotations

import secrets
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from test_dial_provider import FakeDial, _add_dial_account, _data

from backend.app.db import SessionLocal, session_scope
from backend.app.expiry import shanghai_now, storage_time
from backend.app.main import app
from backend.app.models import Number, Sms, User
from backend.app.providers.dial import client as dial_client

PASSWORD = "test-pass-2026"


@pytest.fixture(autouse=True)
def _reset_site_limiter(monkeypatch):
    from backend.app.routers import site
    from backend.app.traffic import RateLimiter

    monkeypatch.setattr(site, "_limiter", RateLimiter())


@pytest.fixture()
def dial(monkeypatch):
    fake = FakeDial()
    monkeypatch.setattr(dial_client, "_transport_override",
                        httpx.MockTransport(fake.handler))
    monkeypatch.setattr(dial_client, "_known_prefix", "/v1")
    yield fake
    monkeypatch.setattr(dial_client, "_known_prefix", "/v1")


def _site_user():
    """独立 TestClient 注册+登录一个站点用户，返回 (client, username)。"""
    username = f"u{secrets.token_hex(5)}"
    c = TestClient(app)
    resp = c.post("/api/site/register",
                  json={"username": username, "password": PASSWORD})
    assert resp.status_code == 201, resp.text
    resp = c.post("/api/site/login",
                  json={"username": username, "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return c, username


def _dial_number(admin_client, dial):
    data = _add_dial_account(admin_client)
    assert data["login"]["ok"], data
    account_id = data["account"]["id"]
    with SessionLocal() as db:
        number = db.query(Number).filter(
            Number.account_id == account_id).one()
        return account_id, number.id, number.public_slug


def _make_public(number_id):
    with session_scope() as db:
        n = db.get(Number, number_id)
        n.is_public = True
        n.owner_user_id = None
        db.commit()


def _make_owned(number_id, username):
    with session_scope() as db:
        user = db.query(User).filter(User.username == username).one()
        n = db.get(Number, number_id)
        n.is_public = False
        n.owner_user_id = user.id
        n.user_expire_at = storage_time(shanghai_now() + timedelta(days=30))
        db.commit()
        return user.id


def test_public_number_send_requires_login(admin_client, dial):
    _, number_id, slug = _dial_number(admin_client, dial)
    _make_public(number_id)
    # 公开详情暴露 can_send（前端入口），kitesim 则为 False（见下）
    detail = _data(TestClient(app).get(f"/api/public/numbers/{slug}"))
    assert detail["provider"] == "dial" and detail["can_send"] is True
    # 未登录发送/查配额一律 401
    anon = TestClient(app)
    resp = anon.post(f"/api/site/public-numbers/{slug}/sms/send",
                     json={"to": "+15075550111", "content": "hi"})
    assert resp.status_code == 401, resp.text
    assert anon.get(
        f"/api/site/public-numbers/{slug}/send-info").status_code == 401
    # 登录用户可发，记录发送者，配额合并计数
    user_client, username = _site_user()
    info = _data(user_client.get(
        f"/api/site/public-numbers/{slug}/send-info"))
    assert info["can_send"] is True
    assert info["sms_send_quota"] == {"used": 0, "limit": 50, "remaining": 50}
    sent = _data(user_client.post(
        f"/api/site/public-numbers/{slug}/sms/send",
        json={"to": "+15075550111", "content": "hello public"}))
    assert sent["sms_send_quota"]["remaining"] == 49
    with SessionLocal() as db:
        row = db.query(Sms).filter(Sms.id == sent["id"]).one()
        user = db.query(User).filter(User.username == username).one()
        assert row.owner_user_id == user.id and row.send_status == "sent"
        assert row.was_public is False
    # 管理员再发一条：同一上游账号配额继续扣（合并口径）
    sent2 = _data(admin_client.post(
        f"/api/admin/numbers/{number_id}/sms/send",
        json={"to": "+15075550111", "content": "from admin"}))
    assert sent2["sms_send_quota"] == {"used": 2, "limit": 50, "remaining": 48}


def test_private_number_only_owner_or_admin(admin_client, dial):
    _, number_id, slug = _dial_number(admin_client, dial)
    owner_client, owner_name = _site_user()
    other_client, _ = _site_user()
    _make_owned(number_id, owner_name)
    # 非持有者：私有发送 404、公开路径也 404（未公开）
    resp = other_client.post(f"/api/site/my/numbers/{number_id}/sms/send",
                             json={"to": "+15075550111", "content": "hi"})
    assert resp.status_code == 404, resp.text
    resp = other_client.post(f"/api/site/public-numbers/{slug}/sms/send",
                             json={"to": "+15075550111", "content": "hi"})
    assert resp.status_code == 404, resp.text
    # 未登录 401
    assert TestClient(app).post(
        f"/api/site/my/numbers/{number_id}/sms/send",
        json={"to": "+15075550111", "content": "hi"}).status_code == 401
    # 持有者可发；我的号码列表带 can_send 与配额
    mine = _data(owner_client.get("/api/site/my/numbers"))
    row = [n for n in mine["items"] if n["id"] == number_id][0]
    assert row["can_send"] is True and row["provider"] == "dial"
    assert row["sms_send_quota"]["remaining"] == 50
    sent = _data(owner_client.post(
        f"/api/site/my/numbers/{number_id}/sms/send",
        json={"to": "+15075550111", "content": "mine"}))
    assert sent["sms_send_quota"]["remaining"] == 49
    # 管理员可发私有号码
    sent2 = _data(admin_client.post(
        f"/api/admin/numbers/{number_id}/sms/send",
        json={"to": "+15075550111", "content": "admin on private"}))
    assert sent2["sms_send_quota"]["remaining"] == 48


def test_outbox_visibility_and_pagination(admin_client, dial):
    _, number_id, slug = _dial_number(admin_client, dial)
    _make_public(number_id)
    alice, alice_name = _site_user()
    bob, _ = _site_user()
    _data(alice.post(f"/api/site/public-numbers/{slug}/sms/send",
                     json={"to": "+15075550111", "content": "alice-1"}))
    _data(bob.post(f"/api/site/public-numbers/{slug}/sms/send",
                   json={"to": "+15075550112", "content": "bob-1"}))
    _data(admin_client.post(f"/api/admin/numbers/{number_id}/sms/send",
                            json={"to": "+15075550113",
                                  "content": "admin-1"}))
    # 失败记录进发信箱但不占配额
    dial.send_response = (403, {"error": {"message": "10DLC required"}})
    resp = alice.post(f"/api/site/public-numbers/{slug}/sms/send",
                      json={"to": "+15075550111", "content": "alice-fail"})
    assert resp.status_code == 502, resp.text
    dial.send_response = (201, {"message": {"id": "msg-ok", "status": "sent"}})
    info = _data(alice.get(f"/api/site/public-numbers/{slug}/send-info"))
    assert info["sms_send_quota"]["used"] == 3  # 失败不计

    mine = _data(alice.get("/api/site/my/outbox", params={"size": 1}))
    assert mine["total"] == 2 and len(mine["items"]) == 1  # 分页
    assert mine["items"][0]["content"] == "alice-fail"
    assert mine["items"][0]["status"] == "failed"
    page2 = _data(alice.get("/api/site/my/outbox",
                            params={"size": 1, "page": 2}))
    assert page2["items"][0]["content"] == "alice-1"
    assert page2["items"][0]["receiver"] == "+15075550111"
    assert page2["items"][0]["phone_number"] == dial.phone
    # Bob 只看自己的
    bob_box = _data(bob.get("/api/site/my/outbox"))
    assert bob_box["total"] == 1
    assert bob_box["items"][0]["content"] == "bob-1"
    # 管理员看全部并带发送者
    admin_box = _data(admin_client.get(
        "/api/admin/sms/outbox", params={"number_id": number_id, "size": 100}))
    contents = {i["content"]: i for i in admin_box["items"]}
    assert {"alice-1", "bob-1", "admin-1", "alice-fail"} <= set(contents)
    assert contents["alice-1"]["sender_username"] == alice_name
    assert contents["admin-1"]["sender_username"] == "管理员"
    # 未登录发信箱 401；/me 入口标记
    assert TestClient(app).get("/api/site/my/outbox").status_code == 401
    me = _data(alice.get("/api/site/me"))
    assert me["has_outbox"] is True


def test_kitesim_number_cannot_send(admin_client, dial):
    # 造一个 kitesim 私有号码：can_send False，发送被能力拦截
    _, number_id, _ = _dial_number(admin_client, dial)
    owner_client, owner_name = _site_user()
    _make_owned(number_id, owner_name)
    with session_scope() as db:
        db.get(Number, number_id).provider = "kitesim"
        db.commit()
    mine = _data(owner_client.get("/api/site/my/numbers"))
    row = [n for n in mine["items"] if n["id"] == number_id][0]
    assert row["can_send"] is False and row["sms_send_quota"] is None
    resp = owner_client.post(f"/api/site/my/numbers/{number_id}/sms/send",
                             json={"to": "+15075550111", "content": "hi"})
    assert resp.status_code == 422, resp.text
    me = _data(owner_client.get("/api/site/me"))
    assert me["has_sendable_number"] is False and me["has_outbox"] is False
