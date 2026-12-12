"""手动添加账号 + 查看密码。"""
from __future__ import annotations

import secrets


def _new_email() -> str:
    return "manual" + secrets.token_hex(4) + "@example.com"


def test_create_account_without_login(admin_client):
    email = _new_email()
    resp = admin_client.post("/api/admin/accounts", json={
        "email": email, "password": "Manual#2026", "note": "手动加的",
        "try_login": False})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["account"]["email"] == email
    assert data["account"]["has_password"] is True
    assert data["account"]["status"] == "need_relogin"
    assert data["login"]["ok"] is False
    assert "未尝试" in data["login"]["message"]


def test_create_account_duplicate_conflict(admin_client):
    email = _new_email()
    body = {"email": email, "password": "Manual#2026", "try_login": False}
    assert admin_client.post("/api/admin/accounts", json=body).status_code == 200
    resp = admin_client.post("/api/admin/accounts", json=body)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


def test_create_account_bad_email(admin_client):
    resp = admin_client.post("/api/admin/accounts", json={
        "email": "not-an-email", "password": "x", "try_login": False})
    assert resp.status_code == 422


def test_reveal_password(admin_client):
    email = _new_email()
    created = admin_client.post("/api/admin/accounts", json={
        "email": email, "password": "Secret#123", "try_login": False}).json()["data"]
    acc_id = created["account"]["id"]

    resp = admin_client.get(f"/api/admin/accounts/{acc_id}/password")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["email"] == email
    assert data["password"] == "Secret#123"


def test_reveal_password_not_found(admin_client):
    resp = admin_client.get("/api/admin/accounts/999999/password")
    assert resp.status_code == 404


def test_password_reveal_is_audited(admin_client):
    email = _new_email()
    acc_id = admin_client.post("/api/admin/accounts", json={
        "email": email, "password": "Audit#123", "try_login": False
    }).json()["data"]["account"]["id"]
    admin_client.get(f"/api/admin/accounts/{acc_id}/password")

    logs = admin_client.get("/api/admin/audit-logs?page=1&size=50").json()["data"]["items"]
    assert any(r["action"] == "account_password_view" for r in logs)
    assert any(r["action"] == "account_create_manual" for r in logs)


def test_account_list_has_password_flag(admin_client):
    email = _new_email()
    admin_client.post("/api/admin/accounts", json={
        "email": email, "password": "Flag#123", "try_login": False})
    items = admin_client.get("/api/admin/accounts?page=1&size=100").json()["data"]["items"]
    row = next(x for x in items if x["email"] == email)
    assert row["has_password"] is True
    assert "password" not in row          # 列表不返回明文
