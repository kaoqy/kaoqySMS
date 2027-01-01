"""把上游已存在的号码同步进本地库：经账号 provider 插件执行。

具体同步规则（分页、去重、状态映射）是上游语义，位于各插件的
``sync_numbers``；这里只组装平台 hooks（取 client、401 重登、时钟）。
"""
from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy.orm import Session

from ..expiry import shanghai_now
from ..models import Account
from ..providers import ApiError  # noqa: F401  兼容旧 import
from . import account_ops


def sync_account_numbers(db: Session, account: Account, service=None) -> dict:
    """拉上游订单 → upsert numbers。返回 {imported, updated, total}。"""
    provider = account_ops.provider_for(account)
    hooks = SimpleNamespace(
        get_client=lambda acc: account_ops.get_client(acc),
        login=lambda d, acc: account_ops.login_account(d, acc),
        now=lambda: shanghai_now(),
    )
    return provider.sync_numbers(db, account, client=service, hooks=hooks)
