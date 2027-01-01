"""运维：SQLite 在线备份、备份清单/修剪/校验与系统自检。

备份走 sqlite3 的在线 backup API（源库只读打开），不直接拷贝 db 文件——
WAL 模式下裸拷贝会漏掉 -wal 里的已提交事务。备份文件与同名 .json 清单
一起落在 ``settings.data_path/backups``，清单记录版本/时间/大小/sha256/
完整性校验结果，供后台列表与 restore.sh 恢复前核对；instance.json 另存
<stem>.instance.json 成对副本（与 backup.sh 约定一致），恢复时一并还原。

恢复不在这里做：在线覆盖正在使用的数据库不安全，统一走部署目录的
restore.sh（停服后执行）。
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import re
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import settings
from ..expiry import SHANGHAI, shanghai_now

log = logging.getLogger("kaoqysms.ops")

# 进程启动时刻（模块导入即进程拉起后不久），自检 uptime 以此为基准。
PROCESS_STARTED_AT = datetime.now(timezone.utc)
_PROCESS_STARTED_MONO = time.monotonic()

BACKUP_DIR_NAME = "backups"
# backup.sh 同秒碰撞时会加 -<pid> 后缀，一并纳入修剪范围。
_NAME_RE = re.compile(r"^kaoqysms-\d{8}-\d{6}(-\d+)?\.db$")
# 校验备份时必须存在的关键表（缺了说明不是本应用的库或备份不完整）。
KEY_TABLES = ("admin_users", "site_users", "accounts", "numbers", "sms",
              "orders", "settings")
# 自检行数概览：展示名 -> 实际表名。
_COUNT_TABLES = {"accounts": "accounts", "numbers": "numbers", "sms": "sms",
                 "orders": "orders", "users": "site_users"}
_COUNT_LABELS = {"accounts": "上游账号", "numbers": "号码", "sms": "短信",
                 "orders": "订单", "users": "站点用户"}

_create_lock = threading.Lock()


class OpsError(RuntimeError):
    """备份/运维操作失败（路由层转成统一错误信封）。"""


class InvalidBackupName(OpsError):
    """备份文件名不合法（路径穿越、非 .db 等）。"""


class BackupNotFound(OpsError):
    """备份文件不存在。"""


# ---------------------------------------------------------------- 基础工具

def backup_dir() -> Path:
    path = settings.data_path / BACKUP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    """当前 SQLite 数据库文件路径（从 engine URL 解析，不猜文件名）。"""
    from ..db import engine

    database = engine.url.database
    if engine.url.get_backend_name() != "sqlite" or not database \
            or database == ":memory:":
        raise OpsError("当前数据库不是文件型 SQLite，无法在线备份")
    path = Path(database)
    return path if path.is_absolute() else (Path.cwd() / path).resolve()


def _human_bytes(size: int | float | None) -> str:
    value = float(size or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"  # pragma: no cover


def _human_duration(seconds: float) -> str:
    seconds = int(max(0, seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days} 天")
    if hours:
        parts.append(f"{hours} 小时")
    if minutes:
        parts.append(f"{minutes} 分钟")
    if secs or not parts:
        parts.append(f"{secs} 秒")
    return " ".join(parts)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _chmod_private(path: Path) -> None:
    # 备份含加密后的账号凭据等敏感数据，权限尽量收紧（Windows 上忽略）。
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _connect_ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{quote(str(path))}?mode=ro", uri=True, timeout=30)


# ---------------------------------------------------------------- 校验

def validate_backup_file(path: str | Path) -> dict:
    """校验一个备份文件：integrity_check + 关键表齐全。永不抛错，返回结论。"""
    target = Path(path)
    result: dict = {"ok": False, "integrity": None, "tables": {},
                    "missing_tables": [], "message": ""}
    if not target.is_file():
        result["message"] = "备份文件不存在"
        return result
    try:
        conn = _connect_ro(target)
        try:
            rows = [row[0] for row in conn.execute("PRAGMA integrity_check")]
            result["integrity"] = "ok" if rows == ["ok"] else "; ".join(rows[:5])
            existing = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
    except sqlite3.Error as exc:
        result["integrity"] = f"error: {exc}"
        result["message"] = f"无法读取备份文件（{exc}）"
        return result
    result["tables"] = {table: table in existing for table in KEY_TABLES}
    result["missing_tables"] = [t for t in KEY_TABLES if t not in existing]
    result["ok"] = result["integrity"] == "ok" and not result["missing_tables"]
    if result["ok"]:
        result["message"] = "完整性校验通过，关键表齐全"
    elif result["missing_tables"]:
        result["message"] = f"缺少关键表：{', '.join(result['missing_tables'])}"
    else:
        result["message"] = f"完整性校验未通过：{result['integrity']}"
    return result


# ---------------------------------------------------------------- 备份

def _manifest_path(db_file: Path) -> Path:
    return db_file.with_suffix(".json")


def _instance_copy_path(db_file: Path) -> Path:
    # 与 backup.sh / restore.sh 约定一致：<stem>.instance.json 为实例密钥副本，
    # 恢复时与 DB 成对还原，否则加密字段无法解密。
    return db_file.with_name(db_file.stem + ".instance.json")


def _remove_companions(db_file: Path) -> None:
    _manifest_path(db_file).unlink(missing_ok=True)
    _instance_copy_path(db_file).unlink(missing_ok=True)


def _read_manifest(db_file: Path) -> dict | None:
    manifest = _manifest_path(db_file)
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _entry(db_file: Path) -> dict:
    stat = db_file.stat()
    manifest = _read_manifest(db_file)
    created_at = (manifest or {}).get("created_at") or datetime.fromtimestamp(
        stat.st_mtime, tz=SHANGHAI).isoformat()
    return {
        "name": db_file.name,
        "size": stat.st_size,
        "created_at": created_at,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=SHANGHAI).isoformat(),
        "app_version": (manifest or {}).get("app_version"),
        "sha256": (manifest or {}).get("sha256"),
        "integrity": (manifest or {}).get("integrity"),
        "instance_included": _instance_copy_path(db_file).is_file(),
        "manifest": manifest,
    }


def list_backups() -> list[dict]:
    """备份目录内全部 .db，新到旧。清单缺失/损坏时 manifest 为 None。"""
    files = [p for p in backup_dir().glob("*.db") if p.is_file()]
    files.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return [_entry(p) for p in files]


def create_backup() -> dict:
    """在线备份当前数据库，写清单并校验；返回备份条目（同 list_backups 元素）。"""
    source_path = db_path()
    if not source_path.is_file():
        raise OpsError("数据库文件不存在，无法备份")
    directory = backup_dir()
    with _create_lock:
        # 文件名精确到秒：同一秒内重复创建时等到下一秒，保持命名格式不变。
        while True:
            now = shanghai_now()
            name = f"kaoqysms-{now:%Y%m%d-%H%M%S}.db"
            target = directory / name
            if not target.exists():
                break
            time.sleep(max(0.05, 1.0 - now.microsecond / 1_000_000))
        tmp = directory / f".{name}.{os.getpid()}.tmp"
        try:
            source = _connect_ro(source_path)
            try:
                dest = sqlite3.connect(tmp, timeout=30)
                try:
                    source.backup(dest)
                    # 备份切回 DELETE journal：单文件自包含，校验/下载/恢复时
                    # 不再生成 -wal/-shm 旁文件。
                    dest.execute("PRAGMA journal_mode=DELETE")
                    dest.commit()
                finally:
                    dest.close()
            finally:
                source.close()
            check = validate_backup_file(tmp)
            if not check["ok"]:
                raise OpsError(f"备份校验未通过，已丢弃：{check['message']}")
            instance_included = _copy_instance(directory, target)
            manifest = {
                "name": name,
                "instance_included": instance_included,
                "app_version": settings.app_version,
                "created_at": now.isoformat(),
                "size": tmp.stat().st_size,
                "sha256": _sha256(tmp),
                "integrity": check["integrity"],
            }
            _chmod_private(tmp)
            os.replace(tmp, target)
            manifest_tmp = directory / f".{name}.json.tmp"
            manifest_tmp.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            _chmod_private(manifest_tmp)
            os.replace(manifest_tmp, _manifest_path(target))
            _fsync_dir(directory)
        except OpsError:
            _discard_tmp(tmp)
            _remove_companions(target)
            raise
        except (OSError, sqlite3.Error) as exc:
            _discard_tmp(tmp)
            _remove_companions(target)
            raise OpsError(f"创建备份失败：{exc}") from exc
    log.info("backup created %s (%s)", name, _human_bytes(manifest["size"]))
    return _entry(target)


def _discard_tmp(tmp: Path) -> None:
    tmp.unlink(missing_ok=True)
    for suffix in ("-wal", "-shm", "-journal"):
        tmp.with_name(tmp.name + suffix).unlink(missing_ok=True)


def _copy_instance(directory: Path, target: Path) -> bool:
    """把 instance.json 复制为备份的成对副本（0600）；失败只降级不丢备份。"""
    source = settings.data_path / "instance.json"
    if not source.is_file():
        return False
    tmp = directory / f".{target.stem}.instance.json.tmp"
    try:
        tmp.write_bytes(source.read_bytes())
        _chmod_private(tmp)
        os.replace(tmp, _instance_copy_path(target))
        return True
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        log.warning("instance.json copy for %s failed: %s", target.name, exc)
        return False


def prune_backups(keep: int = 10) -> list[str]:
    """只保留最近 keep 份本应用命名的备份（连同清单），返回被删除的文件名。

    非 kaoqysms-YYYYMMDD-HHMMSS.db 命名的 .db（例如恢复脚本留下的快照）
    不参与修剪，避免误删。
    """
    keep = max(0, int(keep))
    files = [p for p in backup_dir().glob("*.db")
             if p.is_file() and _NAME_RE.match(p.name)]
    files.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    removed: list[str] = []
    for stale in files[keep:]:
        try:
            stale.unlink()
            _remove_companions(stale)
        except OSError as exc:
            log.warning("prune backup %s failed: %s", stale.name, exc)
            continue
        removed.append(stale.name)
    if removed:
        log.info("pruned %s old backup(s), keep=%s", len(removed), keep)
    return removed


def resolve_backup(name: str) -> Path:
    """把备份文件名解析为备份目录内的真实路径，防路径穿越与符号链接外逃。"""
    if not name or name != Path(name).name or "/" in name or "\\" in name \
            or not name.endswith(".db") or name.startswith("."):
        raise InvalidBackupName("备份文件名不合法")
    directory = backup_dir().resolve()
    target = (directory / name).resolve()
    if target.parent != directory:
        raise InvalidBackupName("备份文件名不合法")
    if not target.is_file():
        raise BackupNotFound("备份不存在")
    return target


def delete_backup(name: str) -> str:
    target = resolve_backup(name)
    try:
        target.unlink()
        _remove_companions(target)
    except OSError as exc:
        raise OpsError(f"删除备份失败：{exc}") from exc
    log.info("backup deleted %s", target.name)
    return target.name


# ---------------------------------------------------------------- 自检

def _item(key: str, label: str, status: str, message: str, value=None) -> dict:
    return {"key": key, "label": label, "status": status,
            "message": message, "value": value}


def _database_item(db: Session | None) -> dict:
    from ..db import engine, ping

    if not ping():
        return _item("database", "数据库", "error", "数据库连接失败（ping 不通）",
                     {"ping": False})
    counts: dict[str, int | None] = {}
    failed: list[str] = []

    def _count(conn, table: str) -> int:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0)

    try:
        if db is not None:
            for label, table in _COUNT_TABLES.items():
                try:
                    counts[label] = _count(db, table)
                except Exception:
                    db.rollback()
                    counts[label] = None
                    failed.append(label)
        else:
            with engine.connect() as conn:
                for label, table in _COUNT_TABLES.items():
                    try:
                        counts[label] = _count(conn, table)
                    except Exception:
                        counts[label] = None
                        failed.append(label)
    except Exception as exc:
        return _item("database", "数据库", "error",
                     f"数据库连接正常但统计失败（{type(exc).__name__}）",
                     {"ping": True, "counts": counts})
    try:
        path = db_path()
        size = path.stat().st_size if path.is_file() else 0
        wal = path.with_name(path.name + "-wal")
        wal_size = wal.stat().st_size if wal.is_file() else 0
    except OpsError:
        size, wal_size = 0, 0
    overview = "、".join(
        f"{_COUNT_LABELS[k]} {counts[k]}" if counts.get(k) is not None
        else f"{_COUNT_LABELS[k]} ?" for k in _COUNT_TABLES)
    message = f"连接正常，数据库 {_human_bytes(size)}"
    if wal_size:
        message += f"（WAL {_human_bytes(wal_size)}）"
    message += f"；{overview}"
    status = "warn" if failed else "ok"
    if failed:
        message += f"；{'、'.join(_COUNT_LABELS[k] for k in failed)} 统计失败"
    return _item("database", "数据库", status, message,
                 {"ping": True, "size_bytes": size, "wal_bytes": wal_size,
                  "counts": counts})


def _disk_item() -> dict:
    try:
        usage = shutil.disk_usage(settings.data_path)
    except OSError as exc:
        return _item("disk", "磁盘空间", "error", f"无法读取数据目录磁盘信息（{exc}）")
    free_ratio = usage.free / usage.total if usage.total else 0
    if usage.free < 100 * 1024 * 1024:
        status = "error"
    elif usage.free < 1024 * 1024 * 1024 or free_ratio < 0.05:
        status = "warn"
    else:
        status = "ok"
    message = (f"数据目录所在磁盘剩余 {_human_bytes(usage.free)} / "
               f"总量 {_human_bytes(usage.total)}（可用 {free_ratio:.0%}）")
    if status != "ok":
        message += "，空间偏紧，请及时清理或扩容"
    return _item("disk", "磁盘空间", status, message,
                 {"total_bytes": usage.total, "used_bytes": usage.used,
                  "free_bytes": usage.free, "free_ratio": round(free_ratio, 4)})


def _instance_item() -> dict:
    # 只报存在与否，绝不读取/回显内容（里面是实例密钥）。
    exists = (settings.data_path / "instance.json").is_file()
    env_provided = bool(os.environ.get("SESSION_SECRET", "").strip()
                        and os.environ.get("FERNET_KEY", "").strip())
    if exists:
        return _item("instance", "实例密钥", "ok",
                     "instance.json 存在（内容不展示），请与备份一同妥善保管",
                     {"exists": True, "env_provided": env_provided})
    if env_provided:
        return _item("instance", "实例密钥", "ok",
                     "instance.json 不存在，密钥由环境变量提供",
                     {"exists": False, "env_provided": True})
    return _item("instance", "实例密钥", "warn",
                 "未找到 instance.json 且环境变量未提供完整密钥，"
                 "重启可能生成新密钥导致加密数据无法解密",
                 {"exists": False, "env_provided": False})


def _backups_item() -> dict:
    try:
        backups = list_backups()
    except OSError as exc:
        return _item("backups", "备份", "error", f"无法读取备份目录（{exc}）")
    if not backups:
        return _item("backups", "备份", "warn",
                     "尚无备份，建议立即创建一份", {"count": 0, "latest_at": None})
    latest = backups[0]
    status, note = "ok", ""
    try:
        created = datetime.fromisoformat(str(latest["created_at"]))
        age_days = (datetime.now(timezone.utc)
                    - created.astimezone(timezone.utc)).total_seconds() / 86400
        if age_days > 7:
            status, note = "warn", f"，最近一份已是 {age_days:.0f} 天前，建议重新备份"
    except (TypeError, ValueError):
        pass
    return _item("backups", "备份", status,
                 f"共 {len(backups)} 份备份，最近一份 {latest['name']}{note}",
                 {"count": len(backups), "latest_name": latest["name"],
                  "latest_at": latest["created_at"]})


def _scheduler_item() -> dict:
    try:
        from .. import jobs

        scheduler = getattr(jobs, "_scheduler", None)
        running = bool(scheduler is not None and scheduler.running)
        job_list = jobs.list_jobs() if running else []
    except Exception as exc:
        return _item("scheduler", "调度器", "error",
                     f"调度器状态读取失败（{type(exc).__name__}）")
    if running:
        names = "、".join(job["id"] for job in job_list) or "无"
        return _item("scheduler", "调度器", "ok",
                     f"调度器运行中，共 {len(job_list)} 个任务（{names}）",
                     {"running": True, "jobs": job_list})
    if os.environ.get("KAOQYSMS_DISABLE_SCHEDULER") == "1":
        return _item("scheduler", "调度器", "warn",
                     "调度器未运行（已被环境变量 KAOQYSMS_DISABLE_SCHEDULER 禁用）",
                     {"running": False, "jobs": []})
    return _item("scheduler", "调度器", "warn",
                 "调度器未运行，短信轮询/保活等后台任务不会执行",
                 {"running": False, "jobs": []})


def selfcheck(db: Session | None = None) -> dict:
    """系统自检：每项带 status(ok/warn/error) 与中文说明，整体取最差一项。"""
    uptime = time.monotonic() - _PROCESS_STARTED_MONO
    items = [
        _item("version", "应用版本", "ok",
              f"当前版本 v{settings.app_version}", settings.app_version),
        _item("uptime", "运行时长", "ok",
              f"进程已运行 {_human_duration(uptime)}"
              f"（启动于 {PROCESS_STARTED_AT.astimezone(SHANGHAI):%Y-%m-%d %H:%M:%S}）",
              {"uptime_seconds": int(uptime),
               "started_at": PROCESS_STARTED_AT.astimezone(SHANGHAI).isoformat()}),
        _database_item(db),
        _disk_item(),
        _instance_item(),
        _backups_item(),
        _scheduler_item(),
        _item("python", "Python 版本", "ok",
              f"Python {platform.python_version()}", platform.python_version()),
    ]
    statuses = {item["status"] for item in items}
    overall = "error" if "error" in statuses else "warn" if "warn" in statuses else "ok"
    return {
        "status": overall,
        "app_version": settings.app_version,
        "python_version": platform.python_version(),
        "uptime_seconds": int(uptime),
        "started_at": PROCESS_STARTED_AT.astimezone(SHANGHAI).isoformat(),
        "checked_at": shanghai_now().isoformat(),
        "items": items,
    }
