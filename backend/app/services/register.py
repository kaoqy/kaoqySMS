"""一键注册编排（PROMPT.md §9.5）。串行执行，进度写 register_state。"""
from __future__ import annotations

import logging
import threading
import uuid

from sqlalchemy.orm import Session

from ..db import session_scope
from ..models import Account, AccountStatus, Mailbox, RegisterState
from ..security import encrypt
from ..vendor.kitesim import ocr
from . import account_ops, notify, settings_store
from .kitesim import ApiError, KitesimService
from .mailbox import MailboxError, get_provider

log = logging.getLogger("kaoqysms.register")

_batch_lock = threading.Lock()


def _set_state(account: Account, state: RegisterState, err: str | None = None) -> None:
    account.register_state = state.value
    if err:
        account.last_error = err


def register_one(db: Session, account: Account, password: str, invite: str = "") -> None:
    provider = get_provider()
    kite = KitesimService()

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
    notify.push_register(db, account)


def _run_batch(account_ids: list[int], password: str, invite: str) -> None:
    with _batch_lock:                      # 全局串行，做礼貌节流
        for aid in account_ids:
            with session_scope() as db:
                account = db.get(Account, aid)
                if not account:
                    continue
                try:
                    register_one(db, account, password, invite)
                    log.info("注册成功 %s", account.email)
                except (ApiError, MailboxError, RuntimeError) as exc:
                    log.warning("注册失败 account=%s: %s", aid, exc)
                    _set_state(account, RegisterState.failed, str(exc))
                    account.status = AccountStatus.need_relogin.value
                    db.commit()
                    notify.push_error(db, "注册", f"account#{aid}: {exc}")


def register_batch(db: Session, count: int, password: str | None = None,
                   invite: str = "", country: str | None = None) -> dict:
    """创建 N 个待注册账号并后台串行执行，立即返回 task_id。"""
    pwd = password or account_ops.gen_password()
    ids: list[int] = []
    for _ in range(max(1, min(count, 5))):
        placeholder = f"pending-{uuid.uuid4().hex[:12]}@local"
        acc = Account(email=placeholder, password_enc=encrypt(pwd),
                      status=AccountStatus.need_relogin.value,
                      register_state=RegisterState.fetching_mail.value,
                      note=country or settings_store.get("register_default_country", "CA"))
        db.add(acc)
        db.flush()
        ids.append(acc.id)
    db.commit()

    task_id = f"reg_{uuid.uuid4().hex[:12]}"
    threading.Thread(target=_run_batch, args=(ids, pwd, invite), daemon=True,
                     name=task_id).start()
    return {"task_id": task_id, "account_ids": ids, "password": pwd}
