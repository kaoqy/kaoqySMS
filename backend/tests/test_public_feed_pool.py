from __future__ import annotations

from contextlib import contextmanager
from threading import Event, Thread

from backend.app.services import public_feed


def test_refresh_queue_full_does_not_claim_second_number(monkeypatch):
    public_feed.reset()
    monkeypatch.setattr(public_feed, "MAX_QUEUE", 1)
    monkeypatch.setattr(public_feed, "_ensure_workers", lambda: True)

    assert public_feed.maybe_refresh(101, 30) is True
    assert public_feed.maybe_refresh(102, 30) is False
    assert len(public_feed._queue) == 1
    assert 102 not in public_feed._inflight
    assert 102 not in public_feed._last_attempt


def test_worker_start_failure_rolls_back_claim(monkeypatch):
    public_feed.reset()
    monkeypatch.setattr(public_feed, "_start", lambda: (_ for _ in ()).throw(RuntimeError("boom")))

    assert public_feed.maybe_refresh(101, 30) is False
    assert not public_feed._queue
    assert not public_feed._inflight
    assert 101 not in public_feed._last_attempt
    assert public_feed._workers == 0


def test_reset_generation_prevents_old_worker_cache_write(monkeypatch):
    public_feed.reset()
    number = object()
    monkeypatch.setattr(public_feed, "_visible", lambda _: True)

    class DB:
        def get(self, *_args, **_kwargs):
            return number

        def rollback(self):
            return None

    @contextmanager
    def db_scope():
        yield DB()

    monkeypatch.setattr(public_feed, "session_scope", db_scope)

    def fetch(*_args, **_kwargs):
        public_feed.reset()

    monkeypatch.setattr(public_feed.sms_service, "fetch_and_store", fetch)
    monkeypatch.setattr(public_feed, "_snapshot", lambda *_: public_feed.Snapshot([], 0, "now", 1.0))

    public_feed._refresh(101, 1)
    assert 101 not in public_feed._cache


def test_invalidate_one_number_does_not_discard_another_refresh(monkeypatch):
    public_feed.reset()
    number = object()
    monkeypatch.setattr(public_feed, "_visible", lambda _: True)

    class DB:
        def get(self, number_id, *_args, **_kwargs):
            return number

        def rollback(self):
            return None

    @contextmanager
    def db_scope():
        yield DB()

    monkeypatch.setattr(public_feed, "session_scope", db_scope)
    monkeypatch.setattr(public_feed.sms_service, "fetch_and_store", lambda *_a, **_kw: None)
    monkeypatch.setattr(public_feed, "_snapshot", lambda *_: public_feed.Snapshot([], 1, "fresh", 1.0))

    # Prime a different number's write generation before invalidating 101.
    public_feed._number_generation[202] = 0
    public_feed.invalidate(101)
    public_feed._refresh(202, 1)
    assert 202 in public_feed._cache


def test_refresh_rechecks_visibility_after_fetch(monkeypatch):
    public_feed.reset()
    state = {"visible": True}
    number = object()
    monkeypatch.setattr(public_feed, "_visible", lambda _: state["visible"])

    class DB:
        def get(self, *_args, **_kwargs):
            return number

        def rollback(self):
            return None

    @contextmanager
    def db_scope():
        yield DB()

    monkeypatch.setattr(public_feed, "session_scope", db_scope)

    def fetch(*_args, **_kwargs):
        state["visible"] = False

    monkeypatch.setattr(public_feed.sms_service, "fetch_and_store", fetch)
    monkeypatch.setattr(public_feed, "_snapshot", lambda *_: public_feed.Snapshot([], 0, "now", 1.0))

    public_feed._refresh(101, 1)
    assert 101 not in public_feed._cache


def test_snapshot_discards_build_from_before_invalidate(monkeypatch):
    public_feed.reset()
    started = Event()
    release = Event()
    calls = []

    def build(_db, _number_id):
        calls.append(1)
        if len(calls) == 1:
            started.set()
            assert release.wait(2)
            return public_feed.Snapshot([], 1, "stale", 1.0)
        return public_feed.Snapshot([], 2, "fresh", 2.0)

    monkeypatch.setattr(public_feed, "_snapshot", build)
    result = []
    thread = Thread(target=lambda: result.append(public_feed.snapshot(object(), 101)))
    thread.start()
    assert started.wait(2)
    public_feed.invalidate(101)
    release.set()
    thread.join(2)

    assert not thread.is_alive()
    assert len(calls) == 2
    assert result[0].total == 2 and result[0].fetched_at == "fresh"
    assert public_feed._cache[101] == result[0]


def test_snapshot_single_flight(monkeypatch):
    public_feed.reset()
    started = Event()
    release = Event()
    calls = []
    expected = public_feed.Snapshot([], 0, "now", 1.0)

    def build(_db, _number_id):
        calls.append(1)
        started.set()
        assert release.wait(2)
        return expected

    monkeypatch.setattr(public_feed, "_snapshot", build)
    results = []

    def run():
        results.append(public_feed.snapshot(object(), 101))

    first = Thread(target=run)
    second = Thread(target=run)
    first.start()
    assert started.wait(2)
    second.start()
    release.set()
    first.join(2)
    second.join(2)

    assert calls == [1]
    assert results == [expected, expected]
