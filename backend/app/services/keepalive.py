"""每日不定时重新登录保活（PROMPT.md §11.1）。"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

from sqlalchemy.orm import Session

from ..db import session_scope
from ..models import Account, AccountStatus
from ..providers import ApiError
from . import account_ops, settings_store

log = logging.getLogger("kaoqysms.keepalive")

# 保活编排上限：单轮最旧优先（next_keepalive_at 最早）取 20 个账号，
# 至多 3 个 worker 并行；同一账号同时只允许一个保活在跑。
_DISPATCH_BATCH = 20
_DISPATCH_WORKERS = 3
_inflight_lock = Lock()
_inflight: set[int] = set()


def ensure_scheduled(db: Session) -> int:
    """为没有排期的账号补一个保活时间。"""
    fixed = 0
    for account in db.query(Account).filter(Account.status == AccountStatus.active.value).all():
        if account.next_keepalive_at is None:
            account.next_keepalive_at = account_ops.schedule_next_keepalive(
                str(settings_store.get("keepalive_window_start", "02:00")),
                str(settings_store.get("keepalive_window_end", "06:00")))
            fixed += 1
    if fixed:
        db.commit()
    return fixed


def keepalive_one(account_id: int, force: bool = False) -> dict:
    with _inflight_lock:
        if account_id in _inflight:
            return {"ok": False, "skipped": True, "message": "保活进行中"}
        _inflight.add(account_id)
    try:
        return _keepalive_one(account_id, force)
    finally:
        with _inflight_lock:
            _inflight.discard(account_id)


def _keepalive_one(account_id: int, force: bool = False) -> dict:
    with session_scope() as db:
        account = db.get(Account, account_id)
        if not account:
            return {"ok": False, "message": "账号不存在"}
        if account.status == AccountStatus.disabled.value:
            return {"ok": False, "message": "账号已禁用"}

        # 1) 先探活，省一次 OCR
        if not force and account.token_enc:
            try:
                info = account_ops.touch_user_info(db, account)
                if info:
                    account.next_keepalive_at = account_ops.schedule_next_keepalive(
                        str(settings_store.get("keepalive_window_start", "02:00")),
                        str(settings_store.get("keepalive_window_end", "06:00")))
                    db.commit()
                    return {"ok": True, "relogin": False, "message": "token 仍有效"}
            except ApiError as exc:
                log.info("探活异常 account=%s: %s", account_id, exc)
                if exc.retryable and not force:
                    # 上游抖动/限流/代理故障不是凭据失效：推迟排期，不踢出保活。
                    from datetime import timedelta
                    account.next_keepalive_at = account_ops.utcnow() + timedelta(minutes=30)
                    account.last_error = str(exc)
                    db.commit()
                    return {"ok": False, "relogin": False, "retry": True,
                            "message": f"上游暂时不可用，30 分钟后重试：{exc.message}"}

        # 2) 完整重新登录（OCR）
        try:
            account_ops.login_account(db, account)
        except (ApiError, RuntimeError) as exc:
            if isinstance(exc, ApiError) and exc.retryable and not force:
                from datetime import timedelta
                account.next_keepalive_at = account_ops.utcnow() + timedelta(minutes=30)
                account.last_error = str(exc)
                db.commit()
                return {"ok": False, "relogin": False, "retry": True,
                        "message": f"上游暂时不可用，30 分钟后重试：{exc.message}"}
            account.status = AccountStatus.need_relogin.value
            account.last_error = str(exc)
            db.commit()
            return {"ok": False, "relogin": False, "message": str(exc)}
        return {"ok": True, "relogin": True, "message": "已重新登录"}


def dispatch_due() -> int:
    """由调度器调用：执行到点的保活。

    单轮最旧优先至多 20 个账号、3 worker 有界并行；单个账号异常
    不中断同轮其他账号。返回本轮实际完成（未跳过、未异常）的账号数。
    """
    if not settings_store.get_bool("keepalive_enabled", True):
        return 0
    started = time.monotonic()
    with session_scope() as db:
        now = account_ops.utcnow()
        ids = [row[0] for row in
               db.query(Account.id)
               .filter(Account.status == AccountStatus.active.value,
                       Account.next_keepalive_at.isnot(None),
                       Account.next_keepalive_at <= now)
               .order_by(Account.next_keepalive_at.asc(), Account.id.asc())
               .limit(_DISPATCH_BATCH).all()]
        db.rollback()  # 不在上游 I/O 期间持有候选列表的读快照。
    if not ids:
        return 0
    done = failed = skipped = 0
    with ThreadPoolExecutor(max_workers=min(_DISPATCH_WORKERS, len(ids)),
                            thread_name_prefix="keepalive") as pool:
        futures = {pool.submit(keepalive_one, aid): aid for aid in ids}
        for future in as_completed(futures):
            aid = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                failed += 1
                log.warning("保活异常 account=%s (%s)", aid, type(exc).__name__)
                continue
            if result.get("skipped"):
                skipped += 1
                continue
            log.info("保活 account=%s -> %s", aid, result.get("message"))
            done += 1
    log.info("保活轮询完成 处理=%s 失败=%s 跳过=%s 耗时=%.2fs",
             done, failed, skipped, time.monotonic() - started)
    return done
