"""管理员登录 / 登出 / 改密。"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import SESSION_COOKIE, audit, current_admin
from ..errors import fail
from ..models import Admin
from ..schemas import LoginIn, PasswordIn
from ..security import create_session_token, hash_password, verify_password

router = APIRouter()


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    admin = db.query(Admin).filter(Admin.username == body.username).first()
    now = datetime.utcnow()
    if not admin:
        fail(401, "AUTH_FAILED", "用户名或密码错误")
    if admin.locked_until and admin.locked_until > now:
        left = int((admin.locked_until - now).total_seconds() // 60) + 1
        fail(401, "AUTH_FAILED", f"尝试次数过多，请 {left} 分钟后再试")

    if not verify_password(body.password, admin.password_hash):
        admin.failed_count = (admin.failed_count or 0) + 1
        if admin.failed_count >= 5:
            admin.locked_until = now + timedelta(minutes=15)
            admin.failed_count = 0
        db.commit()
        audit(db, actor="anonymous", action="admin_login_failed",
              target_type="admin", target_id=admin.id,
              ip=request.client.host if request.client else None)
        fail(401, "AUTH_FAILED", "用户名或密码错误")

    admin.failed_count = 0
    admin.locked_until = None
    admin.last_login_at = now
    db.commit()

    token = create_session_token(admin.username)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax",
                        secure=settings.cookie_secure,
                        max_age=settings.session_days * 86400, path="/")
    audit(db, actor=f"admin:{admin.username}", action="admin_login",
          target_type="admin", target_id=admin.id,
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"username": admin.username, "token": token}}


@router.post("/logout")
def logout(response: Response, admin: Admin = Depends(current_admin)):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True, "data": {"username": admin.username}}


@router.get("/me")
def me(admin: Admin = Depends(current_admin)):
    return {"ok": True, "data": {"username": admin.username,
                                 "last_login_at": admin.last_login_at.isoformat()
                                 if admin.last_login_at else None}}


@router.post("/password")
def change_password(body: PasswordIn, admin: Admin = Depends(current_admin),
                    db: Session = Depends(get_db)):
    if not verify_password(body.old_password, admin.password_hash):
        fail(400, "AUTH_FAILED", "原密码不正确")
    admin.password_hash = hash_password(body.new_password)
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="admin_change_password")
    return {"ok": True, "data": {"changed": True}}
