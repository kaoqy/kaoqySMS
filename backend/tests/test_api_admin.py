def test_requires_auth(client):
    resp = client.get("/api/admin/accounts")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_REQUIRED"


def test_login_and_me(client):
    resp = client.post("/api/admin/login", json={"username": "admin", "password": "test12345"})
    assert resp.status_code == 200
    assert "kaoqysms_session" in resp.cookies or resp.json()["data"]["token"]

    me = client.get("/api/admin/me")
    assert me.status_code == 200
    assert me.json()["data"]["username"] == "admin"


def test_login_wrong_password(client):
    resp = client.post("/api/admin/login", json={"username": "admin", "password": "nope"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_FAILED"


def test_change_password_requires_old(admin_client):
    resp = admin_client.post("/api/admin/password",
                             json={"old_password": "wrong", "new_password": "abcdefgh"})
    assert resp.status_code == 400


def test_settings_roundtrip(admin_client):
    resp = admin_client.get("/api/admin/settings")
    assert resp.status_code == 200
    assert "sms_poll_min" in resp.json()["data"]
    assert "public_refresh_interval" in resp.json()["data"]

    bad = admin_client.put("/api/admin/settings", json={"values": {"nope_key": 1}})
    assert bad.status_code == 422

    ok = admin_client.put("/api/admin/settings", json={"values": {"public_rate_limit": 9}})
    assert ok.status_code == 200
    assert ok.json()["data"]["public_rate_limit"] == 9


def test_stats_and_jobs(admin_client):
    resp = admin_client.get("/api/admin/stats")
    assert resp.status_code == 200
    trend = resp.json()["data"]["trend_14d"]
    assert len(trend["days"]) == 14
    for key in ("sms", "orders_paid", "site_users", "redemptions"):
        assert len(trend[key]) == 14
        assert all(isinstance(v, int) and v >= 0 for v in trend[key])
    assert admin_client.get("/api/admin/jobs").status_code == 200
