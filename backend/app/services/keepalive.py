"""每日不定时重新登录保活（PROMPT.md §11.1）。"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from ..db import session_scope
from ..models import Account, AccountStatus
from . import account_ops, notify, settings_store
from .kitesim import ApiError

log = logging.getLogger("kaoqysms.keepalive")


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

        # 2) 完整重新登录（OCR）
        try:
            account_ops.login_account(db, account)
        except (ApiError, RuntimeError) as exc:
            account.status = AccountStatus.need_relogin.value
            account.last_error = str(exc)
            db.commit()
            notify.push_error(db, "保活", f"account#{account_id}: {exc}")
            return {"ok": False, "relogin": False, "message": str(exc)}
        return {"ok": True, "relogin": True, "message": "已重新登录"}


def dispatch_due() -> int:
    """由调度器调用：执行所有到点的保活。"""
    if not settings_store.get_bool("keepalive_enabled", True):
        return 0
    done = 0
    with session_scope() as db:
        now = account_ops.utcnow()
        due = (db.query(Account)
               .filter(Account.status == AccountStatus.active.value,
                       Account.next_keepalive_at.isnot(None),
                       Account.next_keepalive_at <= now)
               .all())
        ids = [a.id for a in due]
    for aid in ids:
        result = keepalive_one(aid)
        log.info("保活 account=%s -> %s", aid, result.get("message"))
        done += 1
    return done
