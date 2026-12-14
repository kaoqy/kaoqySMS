import os
import sys
import tempfile
from pathlib import Path

# 让 `pytest backend/tests`（console script 不会把 CWD 加进 sys.path）也能 import backend
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# 必须在导入 app 之前设置环境，config 在 import 时读取 env
_TMP = tempfile.mkdtemp(prefix="kaoqysms-test-")
os.environ["DATA_DIR"] = _TMP
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_TMP, "test.db")
os.environ["SESSION_SECRET"] = "test-secret-0123456789abcdef0123456789"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test12345"
os.environ["FERNET_KEY"] = ""
os.environ["TG_ENABLED"] = "false"
os.environ["KEEPALIVE_ENABLED"] = "false"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:8000"
os.environ["PUBLIC_RATE_LIMIT"] = "6"
os.environ["KITESIM_MIN_INTERVAL_MS"] = "300"
os.environ["KITESIM_MAX_CONCURRENCY"] = "2"
os.environ["KAOQYSMS_DISABLE_SCHEDULER"] = "1"

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.db import init_db  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.services import settings_store  # noqa: E402
from backend.app.services.bootstrap import seed_admin_if_needed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _prepare_db():
    init_db()
    seed_admin_if_needed()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def admin_client(client):
    resp = client.post("/api/admin/login", json={"username": "admin", "password": "test12345"})
    assert resp.status_code == 200, resp.text
    return client


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    from backend.app.routers import public
    from backend.app.services import kitesim
    from backend.app.traffic import RateLimiter
    from backend.app.upstream_throttle import UpstreamThrottle

    settings_store.invalidate()
    monkeypatch.setattr(public, "rate_limiter", RateLimiter())
    # 上游冷却器是进程级单例；避免前一个用例的 429 冷却影响后一个用例。
    monkeypatch.setattr(kitesim, "_throttle",
                        UpstreamThrottle(lambda: (0, 2)))
    from backend.app.services import public_feed
    public_feed.reset()
    yield
    settings_store.invalidate()


@pytest.fixture(autouse=True)
def _no_real_http(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Tests must use a mock transport, not a network connection")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)
