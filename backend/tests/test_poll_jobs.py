"""Scheduler date jobs deliberately re-arm after a run, without overlapping work."""
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.app import jobs
from backend.app.expiry import SHANGHAI


def test_daily_scan_reschedules_even_on_failure(monkeypatch):
    calls = []
    scheduler = SimpleNamespace(running=True, add_job=lambda *a, **kw: calls.append((a, kw)))
    now = datetime(2040, 1, 1, 18, tzinfo=timezone.utc).astimezone(SHANGHAI)

    def fail(_db):
        raise RuntimeError("offline test")

    monkeypatch.setattr(jobs, "_scheduler", scheduler)
    monkeypatch.setattr(jobs, "session_scope", nullcontext)
    monkeypatch.setattr(jobs, "shanghai_now", lambda: now)
    monkeypatch.setattr(jobs.sms_service, "poll_hot", fail)
    monkeypatch.setattr(jobs, "sms_interval_seconds", lambda _: 43)
    jobs._sms_job(scheduler)
    assert len(calls) == 1
    assert calls[0][0] == (jobs._sms_job, "date")
    kw = calls[0][1]
    assert kw["run_date"] == now + timedelta(seconds=43)
    assert kw["id"] == "sms_poller" and kw["args"] == [scheduler]
    scheduler.running = False
    jobs._sms_job(scheduler)
    assert len(calls) == 1
