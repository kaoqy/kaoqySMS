"""依赖注入：DB / 当前管理员 / 审计。"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import Admin, AuditLog
from .security import decode_session_token

SESSION_COOKIE = "kaoqysms_session"


def current_admin(
    request: Request,
    kaoqysms_session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: Session = Depends(get_db),
) -> Admin:
    token = kaoqysms_session or request.headers.get("x-session-token")
    if not token:
        raise HTTPException(status_code=401, detail={"code": "AUTH_REQUIRED", "message": "请先登录"})
    payload = decode_session_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail={"code": "AUTH_FAILED", "message": "会话已失效"})
    admin = db.query(Admin).filter(Admin.username == payload.get("sub")).first()
    if not admin:
        raise HTTPException(status_code=401, detail={"code": "AUTH_FAILED", "message": "账号不存在"})
    return admin


def audit(db: Session, *, actor: str, action: str, target_type: str | None = None,
          target_id: str | int | None = None, payload: dict | None = None,
          ip: str | None = None) -> None:
    db.add(AuditLog(actor=actor, action=action, target_type=target_type,
                    target_id=str(target_id) if target_id is not None else None,
                    payload=payload, ip=ip))
    db.commit()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
