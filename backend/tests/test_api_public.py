from backend.app.services import settings_store


def test_health(client):
    resp = client.get("/api/public/health")
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_public_numbers_empty(client):
    resp = client.get("/api/public/numbers")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert isinstance(body["data"]["items"], list)


def test_public_number_not_found(client):
    resp = client.get("/api/public/numbers/doesnotexist/sms")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_public_rate_limit(client, monkeypatch):
    """刷新接口按 IP 限流（默认 6 次/分钟），超了返回 429。"""
    from backend.app.services import sms as sms_service

    monkeypatch.setattr(sms_service, "fetch_and_store", lambda *a, **kw: 0)
    settings_store.set_many({"public_rate_limit": 2})
    url = "/api/public/numbers/doesnotexist/sms"
    assert client.get(url).status_code == 404
    assert client.get(url).status_code == 404
    assert client.get(url).status_code == 429
