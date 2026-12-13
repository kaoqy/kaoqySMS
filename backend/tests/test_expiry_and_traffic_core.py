"""纯标准库回归：可用 `python3 -B -m unittest discover -s backend/tests -p test_expiry_and_traffic_core.py` 运行。"""
from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event
from unittest.mock import patch

from backend.app.expiry import SHANGHAI as SITE_TZ
from backend.app.expiry import expiry_fields, expiry_iso, parse_upstream_time, service_expiry
from backend.app.schedule import PollPlan, PollWindows
from backend.app.traffic import RateLimiter, RefreshCache
from backend.app.upstream_throttle import UpstreamCooldown, UpstreamThrottle, retry_after_delay


class ExpiryTest(unittest.TestCase):
    def test_upstream_time_formats_and_field_priority(self):
        expected = datetime(2040, 1, 2, 0, 0)
        for text in ("2040-01-02 00:00:00", "2040-01-01T16:00:00Z",
                     "2040-01-01T11:00:00-05:00", "2040-01-02T00:00:00+08:00"):
            self.assertEqual(parse_upstream_time(text), expected)
        for invalid in (None, "", "2040-01-02", 20400102, "2040-02-30T00:00:00"):
            self.assertIsNone(parse_upstream_time(invalid))
        self.assertEqual(expiry_iso(expected), "2040-01-02T00:00:00+08:00")
        self.assertEqual(service_expiry({"serviceExpireTime": "2040-01-01T16:00:00Z",
                                         "expireTime": "2040-01-01T00:00:00"}), expected)
        self.assertEqual(service_expiry({"serviceExpireTime": "unknown",
                                         "expireTime": "2040-01-01T16:00:00Z"}), expected)
        self.assertIsNone(service_expiry({"expireTime": "2040-01-01T16:00:00Z",
                                          "orderExpireTime": "2040-01-02T00:00:00"}))

    def test_signed_and_exact_boundary(self):
        now = datetime(2040, 1, 1, 16, tzinfo=timezone.utc)
        at = datetime(2040, 1, 2)
        for delta, seconds, days, expired, soon in (
            (timedelta(microseconds=-1), -1, -1, True, False),
            (timedelta(0), 0, 0, True, False),
            (timedelta(microseconds=1), 0, 0, False, True),
            (timedelta(seconds=1), 1, 0, False, True),
            (timedelta(days=1), 86400, 1, False, True),
            (timedelta(days=7), 604800, 7, False, True),
            (timedelta(days=7, microseconds=1), 604800, 7, False, False),
        ):
            with self.subTest(delta=delta):
                fields = expiry_fields(at + delta, now)
                self.assertEqual((fields["remaining_seconds"], fields["days_left"],
                                  fields["expired"], fields["expiring_soon"]),
                                 (seconds, days, expired, soon))
        self.assertEqual(expiry_fields(None, now), {
            "expire_at": None, "remaining_seconds": None, "days_left": None,
            "expired": False, "expiring_soon": False,
        })


class PollPlanTest(unittest.TestCase):
    def test_density_windows_follow_shanghai_hours(self):
        windows = PollWindows(dense_start=6, dense_end=23, dense_min=25, dense_max=40,
                              sparse_min=35, sparse_max=60, idle_factor=1, idle_after=3)
        dense = datetime(2040, 1, 1, 8, tzinfo=SITE_TZ).astimezone(timezone.utc)
        sparse = datetime(2040, 1, 1, 2, tzinfo=SITE_TZ).astimezone(timezone.utc)
        self.assertEqual(windows.interval_range(dense), (25, 40))
        self.assertEqual(windows.interval_range(sparse), (35, 60))
        with patch("backend.app.schedule.secrets.randbelow", return_value=0):
            self.assertEqual(windows.seconds(dense), 25)
            self.assertEqual(windows.seconds(sparse), 35)
        with patch("backend.app.schedule.secrets.randbelow", side_effect=lambda n: n - 1):
            self.assertEqual(windows.seconds(dense), 40)
            self.assertEqual(windows.seconds(sparse), 60)

    def test_idle_numbers_back_off_within_the_window(self):
        windows = PollWindows(idle_factor=2, idle_after=3)
        at = datetime(2040, 1, 1, 8, tzinfo=SITE_TZ).astimezone(timezone.utc)
        with patch("backend.app.schedule.secrets.randbelow", side_effect=lambda n: n - 1):
            self.assertEqual(windows.seconds(at, idle_polls=0), 40)
            self.assertGreater(windows.seconds(at, idle_polls=4), 40)
            self.assertEqual(windows.seconds(at, idle_polls=50), 80)

    def test_initial_spread_and_independent_intervals(self):
        plan = PollPlan()
        windows = PollWindows(dense_min=25, dense_max=40, sparse_min=35, sparse_max=60,
                              idle_factor=1, idle_after=3)
        at = datetime(2040, 1, 1, 8, tzinfo=SITE_TZ).astimezone(timezone.utc)
        with patch("backend.app.schedule.secrets.randbelow", side_effect=[0, 1999, 0, 9999]):
            self.assertEqual(plan.due(100.0, {1: 0, 2: 0}, windows, at=at), [])
        self.assertEqual(plan.due(102.0, {1: 0, 2: 0}, windows, at=at), [1])
        with patch("backend.app.schedule.secrets.randbelow", return_value=0):
            plan.finished(1, 103.0, windows, at=at, idle_polls=0)
            plan.finished(2, 111.0, windows, at=at, idle_polls=0)
        self.assertEqual(plan.next_poll_at, {1: 128.0, 2: 136.0})
        self.assertEqual(plan.due(129.0, {1: 0}, windows, at=at), [1])
        self.assertNotIn(2, plan.next_poll_at)


class RateLimiterTest(unittest.TestCase):
    def test_window_boundary_reduction_and_inactive_cleanup(self):
        now = 0.0
        limiter = RateLimiter(clock=lambda: now)
        self.assertTrue(limiter.consume("inactive", 1).allowed)
        for started_at in (0.0, 1.0, 2.0):
            now = started_at
            self.assertTrue(limiter.consume("used", 3).allowed)
        now = 59.3
        self.assertEqual(limiter.consume("used", 3), (False, 1))
        self.assertEqual(limiter.consume("used", 1), (False, 3))
        now = 60.0
        self.assertEqual(limiter.consume("used", 3), (True, 1))
        self.assertNotIn("inactive", limiter._hits)
        self.assertEqual(limiter.consume("disabled", 0), (False, 60))
        self.assertNotIn("disabled", limiter._hits)

    def test_concurrent_requests_share_quota(self):
        workers = 12
        limiter = RateLimiter(clock=lambda: 0)
        ready = Barrier(workers)

        def consume(_):
            ready.wait(timeout=5)
            return limiter.consume("ip", 6).allowed

        with ThreadPoolExecutor(max_workers=workers) as pool:
            self.assertEqual(sum(pool.map(consume, range(workers))), 6)


class RefreshCacheTest(unittest.TestCase):
    def test_ttl_from_completion_cleanup_and_failure_not_cached(self):
        now = 0.0
        cache = RefreshCache(5, clock=lambda: now)

        def slow():
            nonlocal now
            now += 10
            return "first"

        self.assertEqual(cache.get("A", slow), ("first", False))
        now = 14.99
        self.assertEqual(cache.get("A", lambda: "unexpected"), ("first", True))
        now = 15.0
        self.assertEqual(cache.get("B", lambda: "second"), ("second", False))
        self.assertNotIn("A", cache._entries)

        def fails():
            raise ValueError("mock failed")

        with self.assertRaises(ValueError):
            cache.get("A", fails)
        self.assertEqual(cache.get("A", lambda: "retry"), ("retry", False))

    def test_one_refresh_per_key_without_global_io_lock(self):
        cache = RefreshCache(5, clock=lambda: 0)
        started, release = Event(), Event()
        workers = 8
        ready = Barrier(workers)
        calls = []

        def load():
            calls.append(1)
            started.set()
            if not release.wait(timeout=5):
                raise TimeoutError("mock not released")
            return "sms"

        def request():
            ready.wait(timeout=5)
            return cache.get("number", load)

        with ThreadPoolExecutor(max_workers=workers + 1) as pool:
            futures = [pool.submit(request) for _ in range(workers)]
            try:
                self.assertTrue(started.wait(timeout=5))
                other = pool.submit(cache.get, "other", lambda: "other sms")
                self.assertEqual(other.result(timeout=5), ("other sms", False))
            finally:
                release.set()
            results = [future.result(timeout=5) for future in futures]
        self.assertEqual(calls, [1])
        self.assertEqual(results.count(("sms", False)), 1)
        self.assertEqual(results.count(("sms", True)), workers - 1)


class UpstreamThrottleTest(unittest.TestCase):
    def test_retry_after_http_date_delta_and_fallback(self):
        now = datetime(2040, 1, 2, 0, 0, 0, 500_000, tzinfo=timezone.utc)
        self.assertEqual(retry_after_delay("32", now), 32)
        self.assertEqual(retry_after_delay("Mon, 02 Jan 2040 00:00:12 GMT", now), 12)
        for invalid in (None, "0", "-1", "not a date", "Mon, 02 Jan 2040 00:00:00 GMT"):
            self.assertEqual(retry_after_delay(invalid, now), 60)

    def test_cooldown_is_global_monotonic_and_not_shortened(self):
        now = 10.0
        limits = (0, 1)
        throttle = UpstreamThrottle(lambda: limits, clock=lambda: now)
        with throttle.slot():
            self.assertEqual(throttle.cool_down(20), 20)
        limits = (100, 4)
        now = 15.1
        self.assertEqual(throttle.cool_down(3), 15)
        with self.assertRaises(UpstreamCooldown) as error, throttle.slot():
            self.fail("cooldown must reject, not queue")
        self.assertEqual(error.exception.retry_after, 15)
        now = 30.0
        with throttle.slot():
            self.assertEqual(throttle.retry_after(), 0)

    def test_live_config_keeps_inflight_and_last_start(self):
        now = 0.0
        limits = (0, 2)
        checked, entered = Event(), Event()

        def get_limits():
            checked.set()
            return limits

        throttle = UpstreamThrottle(get_limits, clock=lambda: now)

        def request():
            with throttle.slot():
                entered.set()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with throttle.slot(), throttle.slot():
                limits = (1000, 1)  # 不丢已有在途槽位和 last_started==0。
                checked.clear()
                later = pool.submit(request)
                self.assertTrue(checked.wait(timeout=5))
                self.assertFalse(entered.is_set())
                now = 1.0
            later.result(timeout=5)
            self.assertTrue(entered.is_set())

        # 无在途请求时新的间隔也仍以最后一次请求启动时为基准。
        entered.clear()
        checked.clear()
        now = 1.5
        with ThreadPoolExecutor(max_workers=1) as pool:
            later = pool.submit(request)
            try:
                self.assertTrue(checked.wait(timeout=5))
                self.assertFalse(entered.is_set())
            finally:
                now = 2.0
            later.result(timeout=5)
            self.assertTrue(entered.is_set())


if __name__ == "__main__":
    unittest.main()
