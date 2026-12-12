"""Mock transport only: upstream 429 stops both retries and already queued work."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Event

import httpx
import pytest

from backend.app.services import kitesim, settings_store
from backend.app.upstream_throttle import UpstreamThrottle


def test_settings_store_limits_are_read_as_one_live_snapshot(monkeypatch):
    now = 0.0
    settings_store.set_many({"kitesim_min_interval_ms": 0, "kitesim_max_concurrency": 2})
    throttle = UpstreamThrottle(settings_store.kitesim_throttle_limits, clock=lambda: now)
    monkeypatch.setattr(kitesim, "_throttle", throttle)
    try:
        assert settings_store.kitesim_throttle_limits() == (0, 2)
        with throttle.slot(), throttle.slot():
            settings_store.set_many({"kitesim_min_interval_ms": 10, "kitesim_max_concurrency": 1})
            assert settings_store.kitesim_throttle_limits() == (10, 1)
            assert throttle._active == 2 and throttle._last_started == 0.0
        # The first call with the updated settings continues using that last start.
        now = 1.0
        with throttle.slot():
            assert throttle._last_started == 1.0
        settings_store.set_many({"kitesim_min_interval_ms": False, "kitesim_max_concurrency": 99})
        assert settings_store.kitesim_throttle_limits() == (
            settings_store.DEFAULTS["kitesim_min_interval_ms"],
            settings_store.DEFAULTS["kitesim_max_concurrency"],
        )
    finally:
        settings_store.set_many({key: settings_store.DEFAULTS[key] for key in (
            "kitesim_min_interval_ms", "kitesim_max_concurrency")})


@pytest.mark.parametrize(("status", "code"), [(429, 401), (200, 429), (200, "429")])
def test_http_429_enters_global_cooldown_without_replaying_post(monkeypatch, status, code):
    now = 0.0
    throttle = UpstreamThrottle(lambda: (0, 1), clock=lambda: now)
    monkeypatch.setattr(kitesim, "_throttle", throttle)
    requests = []

    def scripted(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(status, headers={"Retry-After": "24"}, json={"code": code})
        return httpx.Response(200, json={"code": 200, "data": "ok"})

    with httpx.Client(transport=httpx.MockTransport(scripted)) as mock_client:
        monkeypatch.setattr(kitesim, "_make_client", lambda **kwargs: nullcontext(mock_client))
        write_client = kitesim.KitesimHTTP(base="https://upstream.invalid")
        read_client = kitesim.KitesimHTTP(base="https://upstream.invalid")
        with pytest.raises(kitesim.ApiError) as error:
            write_client.call("/mock-write", "POST", {"mock": True})
        assert error.value.code == 429 and error.value.retry_after == 24
        assert [r.method for r in requests] == ["POST"]
        now = 12.25
        with pytest.raises(kitesim.ApiError) as early:
            read_client.call("/mock-read")
        assert early.value.code == 429 and early.value.retry_after == 12
        assert kitesim.upstream_cooldown_remaining() == 12
        assert len(requests) == 1
        now = 24.0
        assert read_client.call("/mock-read") == "ok"
        assert [r.method for r in requests] == ["POST", "GET"]


def test_inflight_429_cancels_waiting_admission(monkeypatch):
    started, release, checked = Event(), Event(), Event()

    def limits():
        checked.set()
        return 0, 1

    monkeypatch.setattr(kitesim, "_throttle", UpstreamThrottle(limits, clock=lambda: 0.0))
    requests = []

    def scripted(request):
        requests.append(str(request.url))
        started.set()
        if not release.wait(timeout=5):
            raise TimeoutError("mock not released")
        return httpx.Response(429)  # fallback cooldown, no header

    monkeypatch.setattr(kitesim, "_make_client", lambda **kwargs: httpx.Client(
        transport=httpx.MockTransport(scripted)))
    first = kitesim.KitesimHTTP(base="https://upstream.invalid")
    second = kitesim.KitesimHTTP(base="https://upstream.invalid")
    with ThreadPoolExecutor(max_workers=2) as pool:
        sent = pool.submit(first.call, "/mock-read")
        try:
            assert started.wait(timeout=5)
            checked.clear()
            waiting = pool.submit(second.call, "/mock-write", "POST")
            assert checked.wait(timeout=5)
        finally:
            release.set()
        for request in (sent, waiting):
            with pytest.raises(kitesim.ApiError) as error:
                request.result(timeout=5)
            assert error.value.code == 429 and error.value.retry_after == 60
    assert requests == ["https://upstream.invalid/mock-read"]
