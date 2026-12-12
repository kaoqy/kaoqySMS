"""实例级密钥：首次启动自动生成并持久化到 /data/instance.json。

设计目标（PROMPT.md §15）：**不依赖 env 也能跑**。
    * SESSION_SECRET / FERNET_KEY 若未由 env 提供，就生成一次写进 /data/instance.json；
    * 重启后复用同一份，保证 JWT 不失效、加密字段仍可解密；
    * 文件权限尽量收紧（POSIX 下 0600）。
"""
from __future__ import annotations

import json
import logging
import os
import secrets
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path

from ..config import settings

log = logging.getLogger("kaoqysms.instance")

FILE_NAME = "instance.json"


def _path() -> Path:
    return settings.data_path / FILE_NAME


def _gen_fernet_key() -> str:
    # 用标准库生成 32 字节 urlsafe base64，避免额外依赖
    return urlsafe_b64encode(secrets.token_bytes(32)).decode()


def load_or_create() -> dict:
    path = _path()
    data: dict = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:                     # 文件损坏不要静默覆盖
            log.error("instance.json 解析失败（%s），将重新生成密钥", exc)
            data = {}

    changed = False
    if not data.get("session_secret"):
        data["session_secret"] = secrets.token_urlsafe(48)
        changed = True
    if not data.get("fernet_key"):
        data["fernet_key"] = _gen_fernet_key()
        changed = True
    if not data.get("instance_id"):
        data["instance_id"] = sha256(secrets.token_bytes(16)).hexdigest()[:16]
        changed = True

    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        log.info("已生成实例密钥 -> %s", path)
    return data


def apply_to_settings() -> dict:
    """把实例密钥填进 settings（env 显式提供时以 env 为准）。"""
    data = load_or_create()
    env_secret = os.environ.get("SESSION_SECRET", "").strip()
    env_fernet = os.environ.get("FERNET_KEY", "").strip()

    if not env_secret:
        settings.session_secret = data["session_secret"]
    if not env_fernet:
        settings.fernet_key = data["fernet_key"]
    return data
