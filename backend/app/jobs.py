"""APScheduler 任务注册（PROMPT.md §11）。"""
from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from threading import Lock

from apscheduler.schedulers.background import BackgroundScheduler

from .config import settings
from .db import session_scope
from .expiry import SHANGHAI, shanghai_now
from .schedule import sms_interval_seconds
from .services import keepalive, notify, settings_store
from .services import order as order_service
from .services import sms as sms_service

log = logging.getLogger("kaoqysms.jobs")
_scheduler: BackgroundScheduler | None = None
_lifecycle_lock = Lock()
# 订单轮询编排上限：单轮最旧优先取 20 单，至多 4 个 worker 并行。
_ORDER_BATCH = 20
_ORDER_WORKERS = 4
# 定时轮询与手动 run_job 共用同一把非阻塞锁，避免同一批订单被重复检查。
_order_lock = Lock()


def _queue_sms(sched: BackgroundScheduler) -> None:
    now = shanghai_now()
    delay = sms_interval_seconds(now)
    sched.add_job(_sms_job, 'date', run_date=now + timedelta(seconds=delay),
                  args=[sched], id="sms_poller", replace_existing=True, misfire_grace_time=None)
    log.debug("下一轮短信扫描：%s 秒后", delay)


def _sms_job(sched: BackgroundScheduler) -> None:
    try:
        with session_scope() as db:
            added = sms_service.poll_private(db)
            log.debug("短信轮询结束，新增 %s 条", added)
            if added:
                log.info("短信轮询新增 %s 条", added)
    except Exception as exc:
        log.exception("sms_poller 异常: %s", exc)
    finally:
        with _lifecycle_lock:
            if _scheduler is sched and sched.running:
                _queue_sms(sched)


def _check_one_order(order_no: str) -> None:
    """每订单独立 session，避免并行 worker 共享同一 SQLAlchemy session。"""
    with session_scope() as db:
        order_service.check_paid(db, order_no)


def _order_job() -> dict:
    """单轮最旧优先处理至多 20 个待支付订单，4 worker 有界并行、失败隔离。

    手动 run_job 与定时触发共用非阻塞锁：已有一轮在跑时直接跳过，
    不排队、不重复检查同一批订单。返回本轮统计供日志/测试使用。
    """
    if not _order_lock.acquire(blocking=False):
        log.debug("order_watcher 已在运行，跳过本轮")
        return {"processed": 0, "failed": 0, "skipped": True}
    started = time.monotonic()
    processed = failed = 0
    try:
        with session_scope() as db:
            from .models import Order, OrderStatus

            order_nos = [row[0] for row in
                         db.query(Order.order_no)
                         .filter(Order.status.in_([OrderStatus.created.value,
                                                   OrderStatus.pending.value]))
                         .order_by(Order.created_at.asc(), Order.id.asc())
                         .limit(_ORDER_BATCH).all()]
            db.rollback()  # 不在上游 I/O 期间持有候选列表的读快照。
        if order_nos:
            with ThreadPoolExecutor(max_workers=min(_ORDER_WORKERS, len(order_nos)),
                                    thread_name_prefix="order-watch") as pool:
                futures = {pool.submit(_check_one_order, order_no): order_no
                           for order_no in order_nos}
                for future in as_completed(futures):
                    try:
                        future.result()
                        processed += 1
                    except Exception as exc:
                        failed += 1
                        log.warning("订单轮询失败 %s: %s", futures[future], exc)
    except Exception as exc:
        log.exception("order_watcher 异常: %s", exc)
    finally:
        _order_lock.release()
        log.info("订单轮询完成 处理=%s 失败=%s 耗时=%.2fs",
                 processed, failed, time.monotonic() - started)
    return {"processed": processed, "failed": failed, "skipped": False}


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


def _renewal_reminder_job() -> None:
    try:
        with session_scope() as db:
            if notify.upstream_renewal_report(db):
                log.info("真实续费提醒已发送")
    except Exception as exc:
        log.error("renewal_reminder 异常 (%s)", type(exc).__name__)


def _telegram_report_job() -> None:
    try:
        with session_scope() as db:
            if notify.daily_report(db):
                log.info("Telegram 日报已发送")
    except Exception as exc:
        log.error("telegram_daily_report 异常 (%s)", type(exc).__name__)


def stop_scheduler() -> None:
    global _scheduler
    with _lifecycle_lock:
        sched, _scheduler = _scheduler, None
    if sched is not None and sched.running:
        sched.shutdown(wait=False)


def start_scheduler() -> BackgroundScheduler | None:
    global _scheduler
    if os.environ.get("KAOQYSMS_DISABLE_SCHEDULER") == "1":
        log.info("scheduler disabled by env")
        return None
    with _lifecycle_lock:
        if _scheduler is not None and _scheduler.running:
            return _scheduler
        sched = BackgroundScheduler(timezone=settings.tz, job_defaults={
            "max_instances": 1, "coalesce": True, "misfire_grace_time": 60})
        _queue_sms(sched)
        sched.add_job(_order_job, 'interval',
                      seconds=max(10, settings_store.get_int("order_poll_interval", 10)),
                      id="order_watcher", replace_existing=True)
        sched.add_job(_keepalive_job, 'interval', minutes=5, id="keepalive_dispatch")
        sched.add_job(_expire_job, 'interval', minutes=30, id="expire_sweep")
        sched.add_job(_telegram_report_job, 'cron', hour=9, minute=0, timezone=SHANGHAI,
                      id="telegram_daily_report", misfire_grace_time=1800)
        sched.add_job(_renewal_reminder_job, 'cron', hour=9, minute=10, timezone=SHANGHAI,
                      id="renewal_reminder", misfire_grace_time=1800)
        sched.start()
        _scheduler = sched
    log.info("scheduler started with %s jobs (%s)", len(sched.get_jobs()), settings.tz)
    return sched


def list_jobs() -> list[dict]:
    sched = _scheduler
    if not sched:
        return []
    out = []
    for job in sched.get_jobs():
        out.append({"id": job.id,
                    "next_run": job.next_run_time.isoformat() if job.next_run_time else None})
    return out


def run_job(job_id: str) -> bool:
    mapping = {"order_watcher": _order_job,
               "keepalive_dispatch": _keepalive_job, "expire_sweep": _expire_job,
               "renewal_reminder": _renewal_reminder_job,
               "telegram_daily_report": _telegram_report_job}
    fn = mapping.get(job_id)
    if not fn:
        return False
    fn()
    return True
