"""一键注册编排：平台负责批次/状态/并发，具体注册流程经 provider 插件。

有界并行执行，进度写 register_state。插件的 register_account 收到
平台 hooks（状态推进、邮箱 provider、登录落库），不反向依赖编排层。
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from sqlalchemy.orm import Session

from ..db import session_scope
from ..models import Account, AccountStatus, RegisterState
from ..providers import RegisterHooks
from ..providers import get_provider as get_plugin
from ..security import encrypt
from ..vendor.kitesim import ocr  # noqa: F401  兼容旧 patch 点（与插件共用模块）
from . import account_ops, settings_store
from .mailbox import get_provider as get_mail_provider

# 兼容旧名称：邮箱 provider 工厂（测试 patch 点）。
get_provider_mailbox = get_mail_provider
get_provider = get_mail_provider  # noqa: F811  旧代码/测试以此名 patch 邮箱工厂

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
    provider = account_ops.provider_for(account)
    provider.require("auto_register")
    client = account_ops.get_client(account, token="")
    hooks = RegisterHooks(
        set_state=_set_state,
        mailbox_factory=lambda: get_provider(),
        login=lambda d, acc, pwd, svc: account_ops.login_account(
            d, acc, password=pwd, service=svc),
    )
    provider.register_account(db, account, password=password, invite=invite,
                              client=client, hooks=hooks)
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
                   proxy_id: int | None = None, provider: str = "kitesim",
                   proxy_ids: list[int | None] | None = None) -> dict:
    """创建 N 个待注册账号（单批上限 5）并后台有界并行执行，立即返回 task_id。

    proxy_ids 给定时按账号逐个绑定（随机代理模式每账号独立抽取结果）。
    """
    plugin = get_plugin(provider, require_enabled=True)
    plugin.require("auto_register")
    pwd = password or account_ops.gen_password()
    total = max(1, min(count, _BATCH_MAX))
    accounts = [
        Account(email=f"pending-{uuid.uuid4().hex[:12]}@local",
                provider=plugin.id,
                password_enc=encrypt(pwd),
                status=AccountStatus.need_relogin.value,
                register_state=RegisterState.fetching_mail.value,
                note=country or settings_store.get("register_default_country", "CA"),
                proxy_id=(proxy_ids[i] if proxy_ids is not None else proxy_id))
        for i in range(total)
    ]
    db.add_all(accounts)
    db.flush()  # 一次 flush 拿到全部 id，替代逐个 flush。
    ids = [acc.id for acc in accounts]
    db.commit()

    task_id = f"reg_{uuid.uuid4().hex[:12]}"
    threading.Thread(target=_run_batch, args=(ids, pwd, invite), daemon=True,
                     name=task_id).start()
    return {"task_id": task_id, "account_ids": ids, "password": pwd,
            "provider": plugin.id}
