"""账号池：代理绑定、号码计数与选号账号过滤。"""
from __future__ import annotations

from uuid import uuid4

from backend.app.db import session_scope
from backend.app.models import Account, Number, Proxy


def test_account_create_with_proxy_and_numbers_count(admin_client):
    with session_scope() as db:
        proxy = Proxy(name="pool-a", scheme="socks5", host="127.0.0.1", port=1080, status="active")
        db.add(proxy)
        db.flush()
        proxy_id = proxy.id

    email = f"pool-{uuid4().hex[:10]}@example.test"
    created = admin_client.post("/api/admin/accounts", json={
        "email": email, "password": "test-password-1", "try_login": False, "proxy_id": proxy_id})
    assert created.status_code == 200, created.text
    account = created.json()["data"]["account"]
    assert account["proxy_id"] == proxy_id
    assert account["numbers_count"] == 0

    with session_scope() as db:
        row = db.get(Account, account["id"])
        number = Number(account_id=row.id, phone_number="16135550199",
                        phone_display="+1 6135550199", status="active")
        db.add(number)
        db.flush()
        empty_account = Account(email=f"empty-{uuid4().hex[:10]}@example.test", status="active")
        db.add(empty_account)
        db.flush()
        empty_id = empty_account.id

    has_numbers = admin_client.get("/api/admin/accounts", params={"has_numbers": "true", "size": 200}).json()["data"]["items"]
    ids = {item["id"] for item in has_numbers}
    assert account["id"] in ids
    item = next(i for i in has_numbers if i["id"] == account["id"])
    assert item["numbers_count"] == 1 and item["proxy_name"] == "pool-a"

    empty = admin_client.get("/api/admin/accounts", params={"has_numbers": "false", "size": 200}).json()["data"]["items"]
    empty_ids = {item["id"] for item in empty}
    assert empty_id in empty_ids and account["id"] not in empty_ids
    assert all(item["numbers_count"] == 0 for item in empty)


def test_account_create_rejects_missing_proxy(admin_client):
    response = admin_client.post("/api/admin/accounts", json={
        "email": f"bad-{uuid4().hex[:10]}@example.test", "password": "test-password-1",
        "try_login": False, "proxy_id": 99999999})
    assert response.status_code == 404
