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
    parse_subscription_detail,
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
    # 用专属网段，避免与 test_accounts_admin 里 host=127.0.0.1 的 pool-a 代理撞上（同一测试 DB）
    content = f"""socks5://u:{uuid4().hex}@127.0.0.91:1080#local-a
socks5://u:{uuid4().hex}@127.0.0.91:1080#duplicate
127.0.0.92:1081
"""
    monkeypatch.setattr(proxy_subscription, "fetch_subscription", lambda url: content)
    response = admin_client.post("/api/admin/proxies/subscription",
                                 json={"url": "https://subscription.example/list"})
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["imported"] == 2 and result["skipped"] == 0 and result["total"] == 2
    assert result["socks5"] == 2 and result["http"] == 0 and result["unsupported"] == 0
    assert "u:" not in response.text and "127.0.0" not in response.text
    repeated = admin_client.post("/api/admin/proxies/subscription",
                                 json={"url": "https://subscription.example/list"})
    again = repeated.json()["data"]
    assert again["imported"] == 0 and again["skipped"] == 2 and again["total"] == 2
    with session_scope() as db:
        rows = db.query(Proxy).order_by(Proxy.id).all()
        imported = [row for row in rows if row.host in ("127.0.0.91", "127.0.0.92")]
        assert len(imported) == 2
        assert imported[0].name == "local-a"
        assert imported[0].scheme == "socks5"
        assert imported[0].password_enc and imported[0].password_enc != content
    listed = admin_client.get("/api/admin/proxies")
    assert listed.status_code == 200
    assert "password" not in listed.text


def test_airport_subscription_with_socks_and_http():
    text = """
port: 7890
proxies:
  - name: "HK-SOCKS"
    type: socks5
    server: 1.2.3.4
    port: 1080
    username: alice
    password: secret
  - {name: "US-HTTP", type: http, server: 5.6.7.8, port: 8080}
  - {name: "JP-SS", type: ss, server: 9.9.9.9, port: 443, cipher: aes-128-gcm, password: x}
"""
    items, unsupported = proxy_subscription.parse_subscription_detail(text)
    assert [(i.host, i.port, i.scheme) for i in items] == [
        ("1.2.3.4", 1080, "socks5"), ("5.6.7.8", 8080, "http")]
    assert unsupported == 1
    assert items[0].username == "alice" and items[0].password == "secret"
    assert items[0].name == "HK-SOCKS"


def test_uri_list_supports_http_and_skips_other_protocols():
    text = "\n".join([
        "http://u:p@proxy.example:8080#HTTP",
        "socks5://proxy2.example:1080#SOCKS",
        "vmess://eyJ2IjoiMiJ9",
        "trojan://pass@proxy3.example:443",
    ])
    items, unsupported = parse_subscription_detail(
        base64.b64encode(text.encode()).decode(), prefix="sub")
    assert [(i.host, i.port, i.scheme) for i in items] == [
        ("proxy.example", 8080, "http"), ("proxy2.example", 1080, "socks5")]
    assert unsupported == 2
