"""SOCKS subscription parsing and import; no external request is made."""
from __future__ import annotations

import base64
from uuid import uuid4

import pytest

from backend.app.db import session_scope
from backend.app.models import Proxy
from backend.app.services import proxy_subscription
from backend.app.services.proxy_subscription import (
    SubscriptionError,
    parse_subscription,
    validate_url,
)


def test_parses_uri_base64_and_common_plain_formats():
    plain = """
# comment
socks5://alice:s3cret@one.example:1080#Office
socks5h://bob:p%40ss@two.example:1081
three.example:1082:carol:pass3
four.example:1083
socks5://alice:s3cret@one.example:1080
vmess://ignored
"""
    parsed = parse_subscription(plain, prefix="订阅")
    assert [(p.host, p.port, p.username, p.password) for p in parsed] == [
        ("one.example", 1080, "alice", "s3cret"),
        ("two.example", 1081, "bob", "p@ss"),
        ("three.example", 1082, "carol", "pass3"),
        ("four.example", 1083, None, None),
    ]
    assert parsed[0].name == "Office"
    assert parsed[1].name.startswith("订阅 ")
    encoded = base64.b64encode(b"socks5://u:p@five.example:1084").decode()
    assert parse_subscription(encoded)[0].host == "five.example"


def test_invalid_subscription_is_rejected_without_echo():
    for value in ("ftp://example.test/sub", "file:///etc/passwd", "https://user:pass@example.test"):
        with pytest.raises(SubscriptionError):
            validate_url(value)


def test_subscription_import_deduplicates_and_never_returns_credentials(admin_client, monkeypatch):
    content = f"""socks5://u:{uuid4().hex}@127.0.0.1:1080#local-a
socks5://u:{uuid4().hex}@127.0.0.1:1080#duplicate
127.0.0.2:1081
"""
    monkeypatch.setattr(proxy_subscription, "fetch_subscription", lambda url: content)
    response = admin_client.post("/api/admin/proxies/subscription",
                                 json={"url": "https://subscription.example/list"})
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result == {"imported": 2, "skipped": 0, "total": 2}
    assert "u:" not in response.text and "127.0.0" not in response.text
    repeated = admin_client.post("/api/admin/proxies/subscription",
                                 json={"url": "https://subscription.example/list"})
    assert repeated.json()["data"] == {"imported": 0, "skipped": 2, "total": 2}
    with session_scope() as db:
        rows = db.query(Proxy).order_by(Proxy.id).all()
        imported = [row for row in rows if row.host in ("127.0.0.1", "127.0.0.2")]
        assert len(imported) == 2
        assert imported[0].name == "local-a"
        assert imported[0].password_enc and imported[0].password_enc != content
    listed = admin_client.get("/api/admin/proxies")
    assert listed.status_code == 200
    assert "password" not in listed.text
