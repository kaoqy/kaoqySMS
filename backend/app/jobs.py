"""APScheduler 任务注册（PROMPT.md §11）。"""
from __future__ import annotations

import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from .db import session_scope
from .services import keepalive, settings_store
from .services import order as order_service
from .services import sms as sms_service

log = logging.getLogger("kaoqysms.jobs")
_scheduler: BackgroundScheduler | None = None


def _sms_job() -> None:
    try:
        with session_scope() as db:
            added = sms_service.poll_hot(db)
            if added:
                log.info("短信轮询新增 %s 条", added)
    except Exception as exc:
        log.exception("sms_poller 异常: %s", exc)


def _order_job() -> None:
    try:
        with session_scope() as db:
            from .models import Order, OrderStatus

            pending = (db.query(Order)
                       .filter(Order.status.in_([OrderStatus.created.value,
                                                 OrderStatus.pending.value]))
                       .limit(20).all())
            for order in pending:
                try:
                    order_service.check_paid(db, order.order_no)
                except Exception as exc:
                    log.warning("订单轮询失败 %s: %s", order.order_no, exc)
    except Exception as exc:
        log.exception("order_watcher 异常: %s", exc)


def _keepalive_job() -> None:
    try:
        keepalive.dispatch_due()
    except Exception as exc:
        log.exception("keepalive 异常: %s", exc)


def _expire_job() -> None:
    try:
        with session_scope() as db:
            sms_service.expire_stale(db)
            keepalive.ensure_scheduled(db)
    except Exception as exc:
        log.exception("expire 异常: %s", exc)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        try:
            if _scheduler.running:
                _scheduler.shutdown(wait=False)
        except Exception:
            pass
        finally:
            _scheduler = None


def start_scheduler() -> BackgroundScheduler | None:
    global _scheduler
    if os.environ.get("KAOQYSMS_DISABLE_SCHEDULER") == "1":
        log.info("scheduler disabled by env")
        return None
    if _scheduler is not None and getattr(_scheduler, "running", False):
        return _scheduler
    _scheduler = None
    sched = BackgroundScheduler(timezone="UTC", job_defaults={
        "max_instances": 1, "coalesce": True, "misfire_grace_time": 60})
    sched.add_job(_sms_job, IntervalTrigger(
        seconds=max(5, settings_store.get_int("sms_poll_interval", 5))),
        id="sms_poller", replace_existing=True)
    sched.add_job(_order_job, IntervalTrigger(
        seconds=max(10, settings_store.get_int("order_poll_interval", 10))),
        id="order_watcher", replace_existing=True)
    sched.add_job(_keepalive_job, IntervalTrigger(minutes=5),
                  id="keepalive_dispatch", replace_existing=True)
    sched.add_job(_expire_job, IntervalTrigger(minutes=30),
                  id="expire_sweep", replace_existing=True)
    try:
        sched.start()
    except Exception as exc:            # 测试/重复启动时不要炸
        log.warning("scheduler start failed: %s", exc)
        return None
    _scheduler = sched
    log.info("scheduler started with %s jobs", len(sched.get_jobs()))
    return sched


def list_jobs() -> list[dict]:
    if not _scheduler:
        return []
    out = []
    for job in _scheduler.get_jobs():
        out.append({"id": job.id,
                    "next_run": job.next_run_time.isoformat() if job.next_run_time else None})
    return out


def run_job(job_id: str) -> bool:
    mapping = {"sms_poller": _sms_job, "order_watcher": _order_job,
               "keepalive_dispatch": _keepalive_job, "expire_sweep": _expire_job}
    fn = mapping.get(job_id)
    if not fn:
        return False
    fn()
    return True
