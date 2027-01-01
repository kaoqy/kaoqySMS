"""运维：在线备份/清单/校验/修剪/下载穿越防护/自检结构/未登录 401。"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time

import pytest

from backend.app.config import settings
from backend.app.db import SessionLocal
from backend.app.models import AuditLog
from backend.app.services import ops

NAME_RE = re.compile(r"^kaoqysms-\d{8}-\d{6}\.db$")


@pytest.fixture()
def ops_data(tmp_path, monkeypatch):
    """备份目录切到临时 data 目录，源库仍是 conftest 的测试库。"""
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    return tmp_path


def _fake_backup(directory, name, mtime):
    path = directory / name
    path.write_bytes(b"fake")
    path.with_suffix(".json").write_text(json.dumps({"name": name}), encoding="utf-8")
    (directory / (path.stem + ".instance.json")).write_text("{}", encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def test_create_backup_manifest_and_validate(ops_data):
    entry = ops.create_backup()
    assert NAME_RE.match(entry["name"])
    backup_file = ops_data / "backups" / entry["name"]
    assert backup_file.is_file()
    assert entry["size"] == backup_file.stat().st_size > 0
    assert entry["integrity"] == "ok"

    manifest = json.loads(backup_file.with_suffix(".json").read_text(encoding="utf-8"))
    assert manifest["name"] == entry["name"]
    assert manifest["app_version"] == settings.app_version
    assert manifest["created_at"]
    assert manifest["size"] == entry["size"]
    assert manifest["integrity"] == "ok"
    assert manifest["sha256"] == hashlib.sha256(backup_file.read_bytes()).hexdigest()
    assert entry["manifest"] == manifest

    check = ops.validate_backup_file(backup_file)
    assert check["ok"] is True
    assert check["integrity"] == "ok"
    assert check["missing_tables"] == []
    assert all(check["tables"].values())


def test_create_backup_includes_instance_copy(ops_data):
    (ops_data / "instance.json").write_text('{"session_secret": "x"}', encoding="utf-8")
    entry = ops.create_backup()
    companion = ops_data / "backups" / (entry["name"][:-3] + ".instance.json")
    assert entry["instance_included"] is True
    assert entry["manifest"]["instance_included"] is True
    assert companion.read_text(encoding="utf-8") == '{"session_secret": "x"}'

    # 删除备份时清单与 instance 副本一并清理，不留密钥孤儿。
    ops.delete_backup(entry["name"])
    assert not companion.exists()
    assert not (ops_data / "backups" / entry["name"]).exists()
    assert list((ops_data / "backups").iterdir()) == []


def test_validate_backup_file_rejects_corrupt_and_foreign(tmp_path):
    corrupt = tmp_path / "kaoqysms-20260101-000000.db"
    corrupt.write_bytes(b"not a sqlite database")
    check = ops.validate_backup_file(corrupt)
    assert check["ok"] is False

    foreign = tmp_path / "kaoqysms-20260101-000001.db"
    conn = sqlite3.connect(foreign)
    conn.execute("CREATE TABLE something (id INTEGER)")
    conn.commit()
    conn.close()
    check = ops.validate_backup_file(foreign)
    assert check["ok"] is False
    assert check["integrity"] == "ok"
    assert "accounts" in check["missing_tables"]

    assert ops.validate_backup_file(tmp_path / "missing.db")["ok"] is False


def test_list_and_prune_backups(ops_data):
    directory = ops.backup_dir()
    base = time.time() - 1000
    for i in range(5):
        _fake_backup(directory, f"kaoqysms-2026010{i + 1}-000000.db", base + i * 100)
    # 非本应用命名的 .db 不参与修剪。
    _fake_backup(directory, "pre-restore.db", base - 100)

    items = ops.list_backups()
    assert [item["name"] for item in items[:2]] == [
        "kaoqysms-20260105-000000.db", "kaoqysms-20260104-000000.db"]
    assert items[0]["manifest"] == {"name": "kaoqysms-20260105-000000.db"}
    assert items[0]["size"] == 4
    assert items[0]["created_at"]

    removed = ops.prune_backups(keep=2)
    assert sorted(removed) == [f"kaoqysms-2026010{i}-000000.db" for i in (1, 2, 3)]
    remaining = sorted(p.name for p in directory.glob("*.db"))
    assert remaining == ["kaoqysms-20260104-000000.db",
                         "kaoqysms-20260105-000000.db", "pre-restore.db"]
    # 被修剪备份的清单一并删除，保留的清单还在。
    assert not (directory / "kaoqysms-20260101-000000.json").exists()
    assert not (directory / "kaoqysms-20260101-000000.instance.json").exists()
    assert (directory / "kaoqysms-20260105-000000.json").exists()


def test_resolve_backup_rejects_traversal(ops_data):
    ops.create_backup()
    for bad in ("../kaoqysms.db", "..\\kaoqysms.db", "/etc/passwd.db",
                "sub/kaoqysms-20260101-000000.db", "instance.json",
                ".hidden.db", "", ".."):
        with pytest.raises(ops.InvalidBackupName):
            ops.resolve_backup(bad)
    with pytest.raises(ops.BackupNotFound):
        ops.resolve_backup("kaoqysms-19990101-000000.db")


def test_selfcheck_structure_and_no_instance_leak(ops_data):
    (ops_data / "instance.json").write_text(
        json.dumps({"session_secret": "DO-NOT-LEAK-MARKER"}), encoding="utf-8")
    ops.create_backup()

    report = ops.selfcheck()
    assert report["status"] in ("ok", "warn", "error")
    assert report["app_version"] == settings.app_version
    assert report["python_version"]
    assert report["uptime_seconds"] >= 0
    assert report["started_at"] and report["checked_at"]

    items = {item["key"]: item for item in report["items"]}
    assert set(items) == {"version", "uptime", "database", "disk",
                          "instance", "backups", "scheduler", "python"}
    for item in report["items"]:
        assert item["status"] in ("ok", "warn", "error")
        assert item["label"] and item["message"]
    # 整体状态取最差一项。
    statuses = {item["status"] for item in report["items"]}
    expected = "error" if "error" in statuses else "warn" if "warn" in statuses else "ok"
    assert report["status"] == expected

    database = items["database"]
    assert database["status"] == "ok"
    assert database["value"]["ping"] is True
    assert database["value"]["size_bytes"] > 0
    assert set(database["value"]["counts"]) == {
        "accounts", "numbers", "sms", "orders", "users"}
    assert items["disk"]["value"]["free_bytes"] > 0
    assert items["disk"]["value"]["total_bytes"] >= items["disk"]["value"]["free_bytes"]
    assert items["instance"]["value"]["exists"] is True
    assert items["backups"]["value"]["count"] == 1
    assert items["backups"]["value"]["latest_at"]
    assert "running" in items["scheduler"]["value"]
    assert "DO-NOT-LEAK-MARKER" not in json.dumps(report, ensure_ascii=False)


def test_ops_api_requires_admin(client):
    assert client.get("/api/admin/ops/selfcheck").status_code == 401
    assert client.get("/api/admin/ops/backups").status_code == 401
    assert client.post("/api/admin/ops/backups", json={}).status_code == 401
    assert client.get(
        "/api/admin/ops/backups/kaoqysms-20260101-000000.db/download"
    ).status_code == 401
    assert client.delete(
        "/api/admin/ops/backups/kaoqysms-20260101-000000.db").status_code == 401


def test_ops_api_backup_lifecycle(admin_client, ops_data):
    created = admin_client.post("/api/admin/ops/backups", json={"keep": 10})
    assert created.status_code == 200, created.text
    assert created.headers["cache-control"] == "no-store"
    backup = created.json()["data"]["backup"]
    assert NAME_RE.match(backup["name"])
    assert created.json()["data"]["pruned"] == []

    listed = admin_client.get("/api/admin/ops/backups")
    assert listed.status_code == 200
    assert listed.headers["cache-control"] == "no-store"
    assert [i["name"] for i in listed.json()["data"]["items"]] == [backup["name"]]

    selfcheck = admin_client.get("/api/admin/ops/selfcheck")
    assert selfcheck.status_code == 200
    assert selfcheck.headers["cache-control"] == "no-store"
    assert selfcheck.json()["data"]["items"]

    download = admin_client.get(f"/api/admin/ops/backups/{backup['name']}/download")
    assert download.status_code == 200
    assert download.headers["cache-control"] == "no-store"
    assert backup["name"] in download.headers["content-disposition"]
    assert download.content.startswith(b"SQLite format 3")

    deleted = admin_client.delete(f"/api/admin/ops/backups/{backup['name']}")
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["data"] == {"name": backup["name"], "deleted": True}
    assert admin_client.get("/api/admin/ops/backups").json()["data"]["total"] == 0
    assert admin_client.get(
        f"/api/admin/ops/backups/{backup['name']}/download").status_code == 404
    assert admin_client.delete(
        f"/api/admin/ops/backups/{backup['name']}").status_code == 404

    with SessionLocal() as db:
        actions = [row.action for row in db.query(AuditLog)
                   .filter(AuditLog.target_id == backup["name"]).all()]
    assert "ops_backup_create" in actions
    assert "ops_backup_download" in actions
    assert "ops_backup_delete" in actions


def test_ops_api_create_prunes_to_keep(admin_client, ops_data):
    directory = ops.backup_dir()
    base = time.time() - 1000
    for i in range(3):
        _fake_backup(directory, f"kaoqysms-2026010{i + 1}-000000.db", base + i * 100)

    created = admin_client.post("/api/admin/ops/backups", json={"keep": 2})
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    assert len(data["pruned"]) == 2
    items = admin_client.get("/api/admin/ops/backups").json()["data"]["items"]
    assert len(items) == 2
    assert items[0]["name"] == data["backup"]["name"]

    # keep 越界走统一校验错误。
    assert admin_client.post(
        "/api/admin/ops/backups", json={"keep": 0}).status_code == 422


def test_ops_api_download_traversal_blocked(admin_client, ops_data):
    # 数据目录根放一个诱饵文件，穿越成功才会读到它。
    (ops_data / "kaoqysms.db").write_bytes(b"SQLite format 3 decoy")
    ops.create_backup()
    for name in ("..%2Fkaoqysms.db", "%2e%2e%2fkaoqysms.db",
                 "..%5Ckaoqysms.db", "instance.json"):
        resp = admin_client.get(f"/api/admin/ops/backups/{name}/download")
        assert resp.status_code in (400, 404), (name, resp.status_code)
        assert b"decoy" not in resp.content
        resp = admin_client.delete(f"/api/admin/ops/backups/{name}")
        assert resp.status_code in (400, 404), (name, resp.status_code)
    assert (ops_data / "kaoqysms.db").exists()
