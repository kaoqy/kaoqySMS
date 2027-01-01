"""运维后台：系统自检与数据库备份（创建/列表/下载/删除）。

全部仅管理员可用且 no-store；写操作过 site_write_guard 并写审计。
恢复不在后台在线执行，统一走部署目录的 restore.sh。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import NO_STORE, audit, current_admin, no_store, site_write_guard
from ..errors import fail
from ..models import Admin
from ..services import ops

router = APIRouter(dependencies=[Depends(no_store)])


class BackupCreateIn(BaseModel):
    keep: int = Field(default=10, ge=1, le=100)


def _resolve_or_fail(name: str):
    try:
        return ops.resolve_backup(name)
    except ops.InvalidBackupName:
        fail(400, "VALIDATION", "备份文件名不合法")
    except ops.BackupNotFound:
        fail(404, "NOT_FOUND", "备份不存在")


@router.get("/ops/selfcheck")
def get_selfcheck(db: Session = Depends(get_db),
                  _: Admin = Depends(current_admin)):
    return {"ok": True, "data": ops.selfcheck(db)}


@router.get("/ops/backups")
def get_backups(_: Admin = Depends(current_admin)):
    items = ops.list_backups()
    return {"ok": True, "data": {"items": items, "total": len(items)}}


@router.post("/ops/backups", dependencies=[Depends(site_write_guard)])
def create_backup(request: Request, body: BackupCreateIn | None = None,
                  db: Session = Depends(get_db),
                  admin: Admin = Depends(current_admin)):
    keep = body.keep if body is not None else 10
    try:
        backup = ops.create_backup()
        pruned = ops.prune_backups(keep)
    except ops.OpsError as exc:
        fail(500, "BACKUP_FAILED", str(exc))
    audit(db, actor=f"admin:{admin.username}", action="ops_backup_create",
          target_type="backup", target_id=backup["name"],
          payload={"size": backup["size"], "sha256": backup["sha256"],
                   "keep": keep, "pruned": pruned},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"backup": backup, "pruned": pruned}}


@router.get("/ops/backups/{name}/download")
def download_backup(name: str, request: Request, db: Session = Depends(get_db),
                    admin: Admin = Depends(current_admin)):
    path = _resolve_or_fail(name)
    audit(db, actor=f"admin:{admin.username}", action="ops_backup_download",
          target_type="backup", target_id=path.name,
          ip=request.client.host if request.client else None)
    return FileResponse(path, media_type="application/octet-stream",
                        filename=path.name, headers=NO_STORE)


@router.delete("/ops/backups/{name}", dependencies=[Depends(site_write_guard)])
def delete_backup(name: str, request: Request, db: Session = Depends(get_db),
                  admin: Admin = Depends(current_admin)):
    _resolve_or_fail(name)
    try:
        deleted = ops.delete_backup(name)
    except ops.OpsError as exc:
        fail(500, "BACKUP_FAILED", str(exc))
    audit(db, actor=f"admin:{admin.username}", action="ops_backup_delete",
          target_type="backup", target_id=deleted,
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"name": deleted, "deleted": True}}
