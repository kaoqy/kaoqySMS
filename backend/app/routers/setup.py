"""首次启动初始化向导（免登录，仅在没有管理员时可用）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..db import begin_serial_write, get_db
from ..deps import SESSION_COOKIE, audit
from ..errors import fail
from ..models import Admin
from ..security import create_session_token, hash_password, rate_limiter
from ..services import settings_store

router = APIRouter()


class SetupIn(BaseModel):
    username: str = Field(default="admin", min_length=1, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    mail_base: str = Field(default="", max_length=255)
    mail_admin_password: str = Field(default="", max_length=255)
    mail_domain: str = Field(default="", max_length=255)
    tg_bot_token: str = Field(default="", max_length=255)
    tg_chat_id: str = Field(default="", max_length=64)


def needs_setup(db: Session) -> bool:
    return db.query(Admin).count() == 0


@router.get("/setup-status")
def setup_status(db: Session = Depends(get_db)):
    """前端启动时先问这个：需要初始化就跳 /setup。"""
    return {"ok": True, "data": {
        "needs_setup": needs_setup(db),
        "version": settings.app_version,
        "app_name": settings.app_name,
    }}


@router.post("/setup")
def setup(body: SetupIn, request: Request, response: Response,
          db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if not rate_limiter.consume(f"setup:{ip}", 5, 3600).allowed:
        fail(429, "RATE_LIMITED", "初始化尝试过于频繁")
    if settings.setup_token and request.headers.get("x-setup-token") != settings.setup_token:
        fail(403, "SETUP_TOKEN_REQUIRED", "需要正确的初始化令牌（X-Setup-Token）")
    db.rollback()
    begin_serial_write(db)
    if not needs_setup(db):
        db.rollback()
        fail(409, "CONFLICT", "已经初始化过了，请直接登录")

    admin = Admin(username=body.username, password_hash=hash_password(body.password))
    db.add(admin)
    db.commit()

    values: dict = {}
    if body.mail_base:
        values["mail_base"] = body.mail_base.strip()
    if body.mail_admin_password:
        values["mail_admin_password"] = body.mail_admin_password.strip()
    if body.mail_domain:
        values["mail_domain"] = body.mail_domain.strip()
    if body.tg_bot_token:
        values["tg_bot_token"] = body.tg_bot_token.strip()
        values["tg_enabled"] = True
    if body.tg_chat_id:
        values["tg_chat_id"] = body.tg_chat_id.strip()
    if values:
        settings_store.set_many(values)

    token = create_session_token(admin.username)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax",
                        secure=settings.cookie_secure,
                        max_age=settings.session_days * 86400, path="/")
    audit(db, actor=f"admin:{admin.username}", action="setup_complete",
          payload={"keys": list(values)},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"username": admin.username, "token": token,
                                 "saved": list(values)}}
