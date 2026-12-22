"""实例级密钥：首次启动自动生成并持久化到 /data/instance.json。

设计目标（PROMPT.md §15）：**不依赖 env 也能跑**。
    * SESSION_SECRET / FERNET_KEY 若未由 env 提供，就生成一次写进 /data/instance.json；
    * 重启后复用同一份，保证 JWT 不失效、加密字段仍可解密；
    * 文件权限尽量收紧（POSIX 下 0600）；
    * 文件已存在但读不出来时**失败关闭**：抛错而不是覆盖，旧密钥丢了就再也解不开
      历史加密数据；写入走临时文件 + os.replace，避免断电留下半截文件。
"""
from __future__ import annotations

import json
import logging
import os
import secrets
from base64 import urlsafe_b64encode
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from threading import Lock

from ..config import settings

log = logging.getLogger("kaoqysms.instance")

FILE_NAME = "instance.json"
_thread_lock = Lock()


@contextmanager
def _instance_lock(path: Path):
    """跨线程、跨进程序列化实例密钥创建/修复（POSIX 与 Windows）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(f".{path.name}.lock")
    with _thread_lock, lock_path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class InstanceKeyError(RuntimeError):
    """instance.json 存在但无法安全读取；宁可启动失败也不覆盖旧密钥。"""


def _path() -> Path:
    return settings.data_path / FILE_NAME


def _gen_fernet_key() -> str:
    # 用标准库生成 32 字节 urlsafe base64，避免额外依赖
    return urlsafe_b64encode(secrets.token_bytes(32)).decode()


def _write_atomic(path: Path, data: dict) -> None:
    """同目录临时文件写完 fsync 后原子替换；任何失败都不破坏原文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass


def _read_existing(path: Path) -> dict:
    """读取已有 instance.json；损坏或缺少密钥时失败关闭，绝不覆盖。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise InstanceKeyError(
            f"{path} 无法解析（{exc}）；拒绝覆盖旧密钥。请从备份恢复该文件，"
            "或确认不再需要旧数据后手动删除它再启动"
        ) from exc
    if not isinstance(data, dict):
        raise InstanceKeyError(f"{path} 不是 JSON 对象；拒绝覆盖旧密钥")
    for key in ("session_secret", "fernet_key", "instance_id"):
        value = data.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise InstanceKeyError(f"{path} 的 {key} 字段无效；拒绝覆盖旧密钥")
    for key in ("session_secret", "fernet_key"):
        if not data.get(key):
            # v0.1.0 起本文件总是同时写入这两把密钥；缺失只可能是损坏或被改写。
            raise InstanceKeyError(
                f"{path} 缺少 {key}；拒绝重新生成（会让旧加密数据永久无法解密）。"
                "请从备份恢复，或确认无需旧数据后手动删除该文件再启动"
            )
    return data


def load_or_create() -> dict:
    path = _path()
    with _instance_lock(path):
        if path.exists():
            data = _read_existing(path)
            if not data.get("instance_id"):
                data["instance_id"] = sha256(secrets.token_bytes(16)).hexdigest()[:16]
                _write_atomic(path, data)
                log.info("已补全 instance_id -> %s", path)
            return data

        data = {
            "session_secret": secrets.token_urlsafe(48),
            "fernet_key": _gen_fernet_key(),
            "instance_id": sha256(secrets.token_bytes(16)).hexdigest()[:16],
        }
        _write_atomic(path, data)
        log.info("已生成实例密钥 -> %s", path)
        return data


def apply_to_settings() -> dict:
    """把实例密钥填进 settings（env 显式提供时以 env 为准）。"""
    env_secret = os.environ.get("SESSION_SECRET", "").strip()
    env_fernet = os.environ.get("FERNET_KEY", "").strip()
    if env_secret and env_fernet:
        # 两把密钥都由 env 提供：不依赖、也不触碰 instance.json。
        return {}

    data = load_or_create()
    if not env_secret:
        settings.session_secret = data["session_secret"]
    if not env_fernet:
        settings.fernet_key = data["fernet_key"]
    return data
