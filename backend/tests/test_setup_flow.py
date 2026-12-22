"""初始化向导 + 实例密钥。"""
from __future__ import annotations

from threading import Barrier, Thread

from backend.app.config import settings
from backend.app.services import instance


def test_setup_status_false_when_admin_exists(client):
    """conftest 用 env 建了管理员，所以这里不该再要求初始化。"""
    resp = client.get("/api/public/setup-status")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["needs_setup"] is False
    assert data["version"] == settings.app_version


def test_setup_conflict_when_already_initialized(client):
    resp = client.post("/api/public/setup", json={
        "username": "other", "password": "Strong#2026"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


def test_instance_secrets_generated_and_stable(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    first = instance.load_or_create()
    assert len(first["session_secret"]) >= 32
    assert first["fernet_key"]
    assert (tmp_path / "instance.json").exists()

    second = instance.load_or_create()
    assert second["session_secret"] == first["session_secret"]
    assert second["fernet_key"] == first["fernet_key"]
    assert second["instance_id"] == first["instance_id"]


def test_instance_concurrent_first_start_returns_same_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    barrier = Barrier(6)
    results = []
    failures = []

    def create():
        try:
            barrier.wait(timeout=3)
            results.append(instance.load_or_create())
        except BaseException as exc:
            failures.append(exc)

    threads = [Thread(target=create) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=4)

    assert not failures
    assert all(not thread.is_alive() for thread in threads)
    assert len(results) == 6
    assert len({row["session_secret"] for row in results}) == 1
    assert len({row["fernet_key"] for row in results}) == 1
    assert len({row["instance_id"] for row in results}) == 1


def test_apply_to_settings_fills_missing_secret(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "session_secret", "")
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    data = instance.apply_to_settings()
    assert settings.session_secret == data["session_secret"]
