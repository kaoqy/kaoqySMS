"""v0.1.6：NodeLoc 未启用时，空 OAuth 字段不能阻止保存其它设置。"""
from __future__ import annotations

SETTINGS = "/api/admin/settings"


def oauth_values(**overrides):
    values = {
        "nodeloc_oauth_enabled": False,
        "nodeloc_oauth_issuer": "",
        "nodeloc_oauth_client_id": "",
        "nodeloc_oauth_client_secret": "",
        "nodeloc_oauth_scopes": "",
        "nodeloc_oauth_redirect_uri": "",
    }
    values.update(overrides)
    return values


def test_disabled_oauth_allows_empty_fields(admin_client):
    response = admin_client.put(SETTINGS, json={"values": {
        **oauth_values(), "site_register_hourly_limit": 7,
    }})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["nodeloc_oauth_enabled"] is False
    assert data["nodeloc_oauth_client_id"] == ""
    assert data["nodeloc_oauth_scopes"] == ""
    assert data["nodeloc_oauth_issuer"] == ""
    assert data["site_register_hourly_limit"] == 7
    # 前台状态接口仍应报告未启用，而不是 500。
    status = admin_client.get("/api/site/oauth/nodeloc/status")
    assert status.status_code == 200 and status.json()["data"]["enabled"] is False

    # 清理：恢复默认注册限制，避免影响其它用例。
    assert admin_client.put(SETTINGS, json={"values": {"site_register_hourly_limit": 0}}).status_code == 200


def test_enabling_oauth_still_requires_credentials(admin_client):
    missing = admin_client.put(SETTINGS, json={"values": oauth_values(nodeloc_oauth_enabled=True)})
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "VALIDATION"

    invalid_issuer = admin_client.put(SETTINGS, json={"values": oauth_values(
        nodeloc_oauth_enabled=True, nodeloc_oauth_issuer="http://idp.example",
        nodeloc_oauth_client_id="id", nodeloc_oauth_client_secret="secret",
        nodeloc_oauth_scopes="openid profile",
    )})
    assert invalid_issuer.status_code == 422

    valid = admin_client.put(SETTINGS, json={"values": oauth_values(
        nodeloc_oauth_enabled=True, nodeloc_oauth_issuer="https://idp.example",
        nodeloc_oauth_client_id="id", nodeloc_oauth_client_secret="secret-value-123456",
        nodeloc_oauth_scopes="openid profile email",
    )})
    assert valid.status_code == 200, valid.text
    assert valid.json()["data"]["nodeloc_oauth_enabled"] is True

    # 关闭后把凭据留空也应能保存（这是升级用户最常见的状态）。
    disabled = admin_client.put(SETTINGS, json={"values": oauth_values()})
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["data"]["nodeloc_oauth_enabled"] is False


def test_mcp_settings_are_validated(admin_client):
    assert admin_client.put(SETTINGS, json={"values": {"mcp_refresh_limit": 0}}).status_code == 422
    assert admin_client.put(SETTINGS, json={"values": {"mcp_refresh_interval": 1}}).status_code == 422
    assert admin_client.put(SETTINGS, json={"values": {"mcp_enabled": "yes"}}).status_code == 422
    saved = admin_client.put(SETTINGS, json={"values": {
        "mcp_enabled": True, "mcp_refresh_limit": 8, "mcp_refresh_interval": 12,
        "renewal_reminder_enabled": True,
    }})
    assert saved.status_code == 200, saved.text
    data = saved.json()["data"]
    assert data["mcp_refresh_limit"] == 8 and data["mcp_refresh_interval"] == 12
    admin_client.put(SETTINGS, json={"values": {"mcp_refresh_limit": 6, "mcp_refresh_interval": 10}})
