"""首次启动初始化：建管理员、排保活。"""
from __future__ import annotations

import logging
import os

from ..config import settings
from ..db import SessionLocal
from ..models import Admin
from ..security import hash_password

log = logging.getLogger("kaoqysms.bootstrap")


DEFAULT_ADMIN_PASSWORD = "admin12345"


def seed_admin_if_needed() -> None:
    """只有在 env 显式给了 ADMIN_PASSWORD 时才自动建管理员。

    默认（docker run 不带任何 env）不建 —— 交给首次访问的 /setup 初始化向导，
    用户完全不用碰 env，也不会出现「默认密码 admin12345」的隐患。
    """
    with SessionLocal() as db:
        if db.query(Admin).count() > 0:
            return
        pwd = (os.environ.get("ADMIN_PASSWORD") or "").strip()
        if not pwd or pwd == DEFAULT_ADMIN_PASSWORD:
            log.info("尚未初始化：请打开首页按向导创建管理员（/setup）")
            return
        db.add(Admin(username=settings.admin_username, password_hash=hash_password(pwd)))
        db.commit()
        log.warning("已按 env 创建管理员 %s，请登录后修改密码", settings.admin_username)
