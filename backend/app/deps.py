"""依赖注入：DB / 当前管理员 / 审计。"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Admin, AuditLog, User
from .security import decode_session_token

SESSION_COOKIE = "kaoqysms_session"
SITE_COOKIE = "site_session"
SITE_COOKIE_PATH = "/api/site"
NO_STORE = {"Cache-Control": "no-store"}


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


def current_user(token: str | None = Cookie(default=None, alias=SITE_COOKIE),
                 db: Session = Depends(get_db)) -> User:
    if not token:
        raise HTTPException(status_code=401, detail={"code": "AUTH_REQUIRED", "message": "请先登录站点账号"},
                            headers=NO_STORE)
    payload = decode_session_token(token, kind="user")
    user = (db.query(User).filter(User.username == payload["sub"], User.status == "active").first()
            if payload else None)
    if not payload or not user or payload.get("ver") != user.auth_version:
        raise HTTPException(status_code=401, detail={"code": "AUTH_FAILED", "message": "站点会话已失效"},
                            headers=NO_STORE)
    return user


def current_user_ready(user: User = Depends(current_user)) -> User:
    if not user.password_set:
        raise HTTPException(status_code=403, detail={
            "code": "PASSWORD_SETUP_REQUIRED",
            "message": "请先设置站点密码，再使用号码与短信功能",
        }, headers=NO_STORE)
    return user


def current_api_key(request: Request, db: Session = Depends(get_db)):
    """MCP / 用户 API：Bearer 或 X-API-Key。返回 (ApiKey, User)。"""
    from .services import api_keys

    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else None
    resolved = api_keys.resolve(db, token or request.headers.get("x-api-key"))
    if resolved is None:
        raise HTTPException(status_code=401, detail={
            "code": "API_KEY_INVALID",
            "message": "API Key 无效、已撤销或已过期",
        }, headers={**NO_STORE, "WWW-Authenticate": 'Bearer realm="kaoqySMS MCP"'})
    key, user = resolved
    if not user.password_set:
        raise HTTPException(status_code=403, detail={
            "code": "PASSWORD_SETUP_REQUIRED",
            "message": "请先在用户中心设置站点密码",
        }, headers=NO_STORE)
    return key, user


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def site_write_guard(request: Request) -> None:
    """Block browser cross-site form posts; allow same-origin and configured CORS callers."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "禁止跨站写入"},
                            headers=NO_STORE)
    origin = request.headers.get("origin")
    if origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}" \
            and origin not in settings.origins and request.headers.get("sec-fetch-site") != "same-origin":
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "请求来源不受信任"},
                            headers=NO_STORE)


def audit(db: Session, *, actor: str, action: str, target_type: str | None = None,
          target_id: str | int | None = None, payload: dict | None = None,
          ip: str | None = None) -> None:
    db.add(AuditLog(actor=actor, action=action, target_type=target_type,
                    target_id=str(target_id) if target_id is not None else None,
                    payload=payload, ip=ip))
    db.commit()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
