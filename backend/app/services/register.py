"""一键注册编排（PROMPT.md §9.5）。有界并行执行，进度写 register_state。"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from sqlalchemy.orm import Session

from ..db import session_scope
from ..models import Account, AccountStatus, Mailbox, RegisterState
from ..security import encrypt
from ..vendor.kitesim import ocr
from . import account_ops, settings_store
from .kitesim import ApiError
from .mailbox import MailboxError, get_provider

log = logging.getLogger("kaoqysms.register")

_batch_lock = threading.Lock()
# 注册编排上限：单批至多 5 个账号、批内至多 2 个 worker 并行；
# 批次之间仍由 _batch_lock 串行，避免多批同时冲击邮箱/上游。
_BATCH_MAX = 5
_BATCH_WORKERS = 2


def _set_state(account: Account, state: RegisterState, err: str | None = None) -> None:
    account.register_state = state.value
    if err:
        account.last_error = err


def register_one(db: Session, account: Account, password: str, invite: str = "") -> None:
    kite = account_ops.get_client(account, token="")
    provider = get_provider()

    # 1) 建邮箱
    _set_state(account, RegisterState.fetching_mail)
    db.commit()
    mailbox = provider.create(name=f"ks{int(uuid.uuid4().int % 10**8):08d}")
    account.email = mailbox.address
    account.password_enc = encrypt(password)
    db.add(Mailbox(address=mailbox.address, jwt_enc=encrypt(mailbox.jwt),
                   provider=mailbox.provider, status="used",
                   used_by_account_id=account.id))
    _set_state(account, RegisterState.mail_created)
    db.commit()

    # 2) 发邮箱验证码
    kite.send_email_code(mailbox.address)
    _set_state(account, RegisterState.code_sent)
    db.commit()

    # 3) 等邮件取码
    code = provider.wait_code(mailbox.jwt, timeout=180)
    if not code:
        raise MailboxError("等待验证码邮件超时")
    _set_state(account, RegisterState.code_received)
    db.commit()

    # 4) 图形验证码 + 注册（9004 时换图重试）
    last_err = None
    for _ in range(20):
        cap, key = ocr.solve_captcha(kite)
        try:
            kite.sign_up(mailbox.address, password, code, cap, key, invite=invite,
                         device_id=f"web-{uuid.uuid4().hex[:12]}")
            last_err = None
            break
        except ApiError as exc:
            last_err = exc
            if str(exc.code) != "9004":
                raise
    if last_err:
        raise last_err
    _set_state(account, RegisterState.signed_up)
    db.commit()

    # 5) 立即登录
    account_ops.login_account(db, account, password=password, service=kite)
    _set_state(account, RegisterState.logged_in)
    account.status = AccountStatus.active.value
    db.commit()


def _register_account(aid: int, password: str, invite: str) -> bool:
    """每账号独立 session；失败只标记该账号，不影响同批其他账号。"""
    with session_scope() as db:
        account = db.get(Account, aid)
        if not account:
            return False
        try:
            register_one(db, account, password, invite)
        except Exception as exc:
            log.warning("注册失败 account=%s: %s", aid, exc)
            db.rollback()  # 先清掉失败事务，再写失败状态。
            account = db.get(Account, aid)
            if account is not None:
                _set_state(account, RegisterState.failed, str(exc))
                account.status = AccountStatus.need_relogin.value
                db.commit()
            return False
        log.info("注册成功 %s", account.email)
        return True


def _run_batch(account_ids: list[int], password: str, invite: str) -> None:
    with _batch_lock:                      # 批次间串行，做礼貌节流
        started = time.monotonic()
        ids = account_ids[:_BATCH_MAX]
        succeeded = failed = 0
        if ids:
            with ThreadPoolExecutor(max_workers=min(_BATCH_WORKERS, len(ids)),
                                    thread_name_prefix="register") as pool:
                futures = [pool.submit(_register_account, aid, password, invite)
                           for aid in ids]
                for future in as_completed(futures):
                    try:
                        if future.result():
                            succeeded += 1
                        else:
                            failed += 1
                    except Exception as exc:  # _register_account 已隔离，此处兜底
                        failed += 1
                        log.warning("注册 worker 异常 (%s)", type(exc).__name__)
        log.info("注册批次完成 成功=%s 失败=%s 耗时=%.2fs",
                 succeeded, failed, time.monotonic() - started)


def register_batch(db: Session, count: int, password: str | None = None,
                   invite: str = "", country: str | None = None,
                   proxy_id: int | None = None) -> dict:
    """创建 N 个待注册账号（单批上限 5）并后台有界并行执行，立即返回 task_id。"""
    pwd = password or account_ops.gen_password()
    accounts = [
        Account(email=f"pending-{uuid.uuid4().hex[:12]}@local",
                password_enc=encrypt(pwd),
                status=AccountStatus.need_relogin.value,
                register_state=RegisterState.fetching_mail.value,
                note=country or settings_store.get("register_default_country", "CA"),
                proxy_id=proxy_id)
        for _ in range(max(1, min(count, _BATCH_MAX)))
    ]
    db.add_all(accounts)
    db.flush()  # 一次 flush 拿到全部 id，替代逐个 flush。
    ids = [acc.id for acc in accounts]
    db.commit()

    task_id = f"reg_{uuid.uuid4().hex[:12]}"
    threading.Thread(target=_run_batch, args=(ids, pwd, invite), daemon=True,
                     name=task_id).start()
    return {"task_id": task_id, "account_ids": ids, "password": pwd}
