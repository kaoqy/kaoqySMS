"""v0.2.1 后端性能与编排：有界并行上限、失败隔离、批量入库、防重叠。

上限约定：sms 单轮 32 / worker 4；订单单轮 20（最旧优先）/ worker 4；
keepalive 单轮 20（最旧优先）/ worker 3；register 单批 5 / worker 2。
"""
from __future__ import annotations

import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy.orm import Session

from backend.app import jobs
from backend.app.db import session_scope
from backend.app.models import Account, Number, Order, Sms, User
from backend.app.schedule import PollWindows
from backend.app.services import keepalive, register, sms

PAST = datetime(2000, 1, 1, tzinfo=timezone.utc)


def _suffix() -> str:
    return uuid.uuid4().hex[:10]


class Tracker:
    """记录调用与最大并发，模拟慢上游 I/O。"""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.current = 0
        self.max_concurrency = 0
        self.calls: list = []

    def run(self, key, delay: float = 0.03, fail: bool = False):
        with self.lock:
            self.current += 1
            self.max_concurrency = max(self.max_concurrency, self.current)
            self.calls.append(key)
        try:
            time.sleep(delay)
            if fail:
                raise RuntimeError(f"boom {key}")
        finally:
            with self.lock:
                self.current -= 1


def _cleanup(account_ids=(), number_ids=(), order_ids=(), user_ids=()):
    with session_scope() as db:
        if number_ids:
            db.query(Sms).filter(Sms.number_id.in_(number_ids)).delete(
                synchronize_session=False)
        if order_ids:
            db.query(Order).filter(Order.id.in_(order_ids)).delete(
                synchronize_session=False)
        if number_ids:
            db.query(Number).filter(Number.id.in_(number_ids)).delete(
                synchronize_session=False)
        if account_ids:
            db.query(Account).filter(Account.id.in_(account_ids)).delete(
                synchronize_session=False)
        if user_ids:
            db.query(User).filter(User.id.in_(user_ids)).delete(
                synchronize_session=False)
        db.commit()


# ---------------------------------------------------------------- sms 轮询

class _FakePlan:
    def __init__(self, due_ids):
        self.due_ids = due_ids
        self.finished_ids: list[int] = []
        self.seen_numbers: dict = {}

    def due(self, now, numbers, windows, at=None):
        self.seen_numbers = dict(numbers)
        return list(self.due_ids)

    def finished(self, number_id, now, windows, at=None, idle_polls=0):
        self.finished_ids.append(number_id)


class _FakeCandidateDB:
    def __init__(self, ids):
        self.ids = ids

    def query(self, *a):
        return self

    def filter(self, *a):
        return self

    def all(self):
        return [(i,) for i in self.ids]

    def rollback(self):
        pass


@contextmanager
def _fake_sms_session():
    yield SimpleNamespace(
        get=lambda model, nid, populate_existing=True: SimpleNamespace(
            id=nid, owner_user_id=1, is_public=False))


def test_sms_poll_parallel_cap_and_failure_isolation(monkeypatch):
    tracker = Tracker()
    plan = _FakePlan(list(range(1, 65)))
    monkeypatch.setattr(sms, "_plan", plan)
    monkeypatch.setattr(sms, "windows_from_settings", lambda: PollWindows())
    monkeypatch.setattr(sms, "upstream_cooldown_remaining", lambda: 0)
    monkeypatch.setattr(sms, "session_scope", _fake_sms_session)

    def fake_fetch(db, number):
        tracker.run(number.id, fail=(number.id == 3))
        return 1

    monkeypatch.setattr(sms, "fetch_and_store", fake_fetch)
    total = sms.poll_private(_FakeCandidateDB(list(range(1, 65))))

    assert len(tracker.calls) == 32               # 单轮上限 32
    assert set(tracker.calls) == set(range(1, 33))
    assert 2 <= tracker.max_concurrency <= 4      # 有界并行 worker 上限 4
    assert total == 31                            # 1 个失败被隔离
    assert set(plan.finished_ids) == set(tracker.calls)


def test_sms_poll_cooldown_skips_without_reschedule(monkeypatch):
    tracker = Tracker()
    plan = _FakePlan([1, 2, 3])
    monkeypatch.setattr(sms, "_plan", plan)
    monkeypatch.setattr(sms, "windows_from_settings", lambda: PollWindows())
    monkeypatch.setattr(sms, "upstream_cooldown_remaining", lambda: 7)
    monkeypatch.setattr(sms, "session_scope", _fake_sms_session)
    monkeypatch.setattr(sms, "fetch_and_store",
                        lambda db, number: tracker.run(number.id) or 1)

    assert sms.poll_private(_FakeCandidateDB([1, 2, 3])) == 0
    assert tracker.calls == []
    assert plan.finished_ids == []                # 保持到期，下一轮重试
    assert sms._poll_one(1) is None               # 轮内冷却同样跳过


def test_sms_poll_public_numbers_not_enqueued(monkeypatch):
    sfx = _suffix()
    with session_scope() as db:
        user = User(username=f"perf{sfx}", password_hash="x")
        account = Account(email=f"perf-{sfx}@test.local", password_enc="",
                          status="active")
        db.add_all([user, account])
        db.flush()
        private = Number(account_id=account.id, phone_number=f"1{sfx[:9]}",
                         order_id=111, status="active", is_public=False,
                         owner_user_id=user.id)
        public = Number(account_id=account.id, phone_number=f"2{sfx[:9]}",
                        order_id=222, status="active", is_public=True,
                        owner_user_id=user.id)
        db.add_all([private, public])
        db.flush()
        ids = (account.id, private.id, public.id, user.id)
        db.commit()
    account_id, private_id, public_id, user_id = ids
    try:
        plan = _FakePlan([])
        monkeypatch.setattr(sms, "_plan", plan)
        monkeypatch.setattr(sms, "windows_from_settings", lambda: PollWindows())
        monkeypatch.setattr(sms, "upstream_cooldown_remaining", lambda: 0)
        with session_scope() as db:
            assert sms.poll_private(db) == 0
        assert private_id in plan.seen_numbers
        assert public_id not in plan.seen_numbers  # 公开号码不入队
    finally:
        _cleanup([account_id], [private_id, public_id], user_ids=[user_id])


def test_fetch_and_store_batches_insert(monkeypatch):
    sfx = _suffix()
    with session_scope() as db:
        account = Account(email=f"batch-{sfx}@test.local", password_enc="",
                          status="active")
        db.add(account)
        db.flush()
        number = Number(account_id=account.id, phone_number=f"3{sfx[:9]}",
                        order_id=333, status="active", is_public=False)
        db.add(number)
        db.flush()
        account_id, number_id = account.id, number.id
        db.commit()

    class FakeKite:
        def sms(self, order_id, phone):
            return {"noteList": [
                {"id": 1, "content": "code 111111", "sendTime": "2026-01-01 00:00:01"},
                {"id": 2, "content": "code 222222", "sendTime": "2026-01-01 00:00:02"},
                {"id": 2, "content": "dup", "sendTime": "2026-01-01 00:00:02"},
                {"id": 3, "content": "code 333333", "sendTime": "2026-01-01 00:00:03"},
            ]}

    add_all_calls: list[int] = []
    flush_calls = 0
    orig_add_all, orig_flush = Session.add_all, Session.flush

    def spy_add_all(self, instances):
        add_all_calls.append(len(list(instances)))
        return orig_add_all(self, instances)

    def spy_flush(self, objects=None):
        nonlocal flush_calls
        flush_calls += 1
        return orig_flush(self, objects)

    monkeypatch.setattr(Session, "add_all", spy_add_all)
    monkeypatch.setattr(Session, "flush", spy_flush)
    try:
        with session_scope() as db:
            number = db.get(Number, number_id)
            assert sms.fetch_and_store(db, number, kite=FakeKite(),
                                       notify_new=False) == 3
        assert add_all_calls == [3]               # 一次批量 add_all
        # 1 次显式批量 flush + 1 次 commit flush；逐条 flush 会是 4 次。
        assert flush_calls == 2
        with session_scope() as db:
            number = db.get(Number, number_id)
            assert sms.fetch_and_store(db, number, kite=FakeKite(),
                                       notify_new=False) == 0  # 幂等
            assert db.query(Sms).filter_by(number_id=number_id).count() == 3
    finally:
        _cleanup([account_id], [number_id])


# ---------------------------------------------------------------- 订单轮询

def test_order_job_oldest_first_cap_parallel_failure_isolation(monkeypatch):
    sfx = _suffix()
    with session_scope() as db:
        account = Account(email=f"order-{sfx}@test.local", password_enc="",
                          status="active")
        db.add(account)
        db.flush()
        orders = [Order(account_id=account.id, phone_number="10000000000",
                        order_no=f"perf-{sfx}-{i:02d}", status="pending",
                        created_at=PAST + timedelta(minutes=i))
                  for i in range(25)]
        db.add_all(orders)
        db.flush()
        account_id = account.id
        order_ids = [o.id for o in orders]
        db.commit()

    tracker = Tracker()

    def fake_check_paid(db, order_no):
        tracker.run(order_no, fail=order_no.endswith("-00"))
        return {"status": "pending"}

    monkeypatch.setattr(jobs.order_service, "check_paid", fake_check_paid)
    try:
        stats = jobs._order_job()
        assert stats == {"processed": 19, "failed": 1, "skipped": False}
        assert set(tracker.calls) == {f"perf-{sfx}-{i:02d}" for i in range(20)}
        assert 2 <= tracker.max_concurrency <= 4
    finally:
        _cleanup([account_id], order_ids=order_ids)


def test_order_job_lock_prevents_manual_overlap(monkeypatch):
    calls = []
    monkeypatch.setattr(jobs.order_service, "check_paid",
                        lambda db, order_no: calls.append(order_no))
    assert jobs._order_lock.acquire(blocking=False)
    try:
        assert jobs._order_job()["skipped"] is True
        assert jobs.run_job("order_watcher") is True   # 手动触发同样跳过
        assert calls == []
    finally:
        jobs._order_lock.release()


# ---------------------------------------------------------------- 保活

def test_keepalive_dispatch_oldest_first_cap_parallel_failure_isolation(monkeypatch):
    sfx = _suffix()
    with session_scope() as db:
        accounts = [Account(email=f"ka-{sfx}-{i:02d}@test.local",
                            password_enc="", status="active",
                            next_keepalive_at=PAST + timedelta(minutes=i))
                    for i in range(25)]
        db.add_all(accounts)
        db.flush()
        account_ids = [a.id for a in accounts]
        db.commit()

    tracker = Tracker()

    def fake_keepalive_one(aid, force=False):
        tracker.run(aid, fail=(aid == account_ids[0]))
        return {"ok": True, "message": "ok"}

    monkeypatch.setattr(keepalive.settings_store, "get_bool",
                        lambda key, default=None: True)
    monkeypatch.setattr(keepalive, "keepalive_one", fake_keepalive_one)
    try:
        done = keepalive.dispatch_due()
        assert done == 19                          # 1 个失败被隔离
        assert set(tracker.calls) == set(account_ids[:20])  # 最旧 20 个
        assert 2 <= tracker.max_concurrency <= 3
    finally:
        _cleanup(account_ids)


def test_keepalive_one_same_account_overlap_skipped():
    keepalive._inflight.add(999999)
    try:
        result = keepalive.keepalive_one(999999)
        assert result["skipped"] is True
    finally:
        keepalive._inflight.discard(999999)


# ---------------------------------------------------------------- 注册

@contextmanager
def _fake_register_session():
    yield SimpleNamespace(
        get=lambda model, aid: SimpleNamespace(
            id=aid, email=f"a{aid}@test.local", status="need_relogin",
            register_state="fetching_mail", last_error=None),
        commit=lambda: None, rollback=lambda: None)


def test_register_batch_parallel_cap_and_failure_isolation(monkeypatch):
    tracker = Tracker()
    monkeypatch.setattr(register, "session_scope", _fake_register_session)

    def fake_register_one(db, account, password, invite=""):
        tracker.run(account.id, fail=(account.id == 2))

    monkeypatch.setattr(register, "register_one", fake_register_one)
    register._run_batch([1, 2, 3, 4, 5, 6], "pw", "")
    assert set(tracker.calls) == {1, 2, 3, 4, 5}   # 单批上限 5，失败不中断
    assert 2 <= tracker.max_concurrency <= 2       # worker 上限 2


def test_register_batch_lock_serializes_batches(monkeypatch):
    tracker = Tracker()
    monkeypatch.setattr(register, "session_scope", _fake_register_session)
    monkeypatch.setattr(register, "register_one",
                        lambda db, account, password, invite="":
                        tracker.run(account.id, delay=0))
    assert register._batch_lock.acquire(blocking=False)
    worker = threading.Thread(target=register._run_batch, args=([1], "pw", ""))
    worker.start()
    try:
        time.sleep(0.1)
        assert tracker.calls == []                 # 上一批未完，本批不启动
    finally:
        register._batch_lock.release()
    worker.join(timeout=5)
    assert not worker.is_alive()
    assert tracker.calls == [1]


def test_register_batch_caps_at_five_accounts(monkeypatch):
    captured = {}

    class FakeThread:
        def __init__(self, target=None, args=(), daemon=None, name=None):
            captured["target"], captured["args"] = target, args

        def start(self):
            captured["started"] = True

    monkeypatch.setattr(register.threading, "Thread", FakeThread)
    with session_scope() as db:
        result = register.register_batch(db, count=99)
    try:
        assert len(result["account_ids"]) == 5
        assert captured["started"] is True
        assert captured["args"][0] == result["account_ids"]
    finally:
        _cleanup(result["account_ids"])
