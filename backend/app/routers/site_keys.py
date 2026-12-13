"""站点用户的 API Key（用于 MCP）以及管理端的 Key 总览。"""
from __future__ import annotations

from typing import NoReturn

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import NO_STORE, audit, current_admin, current_user_ready, no_store, site_write_guard
from ..errors import fail
from ..expiry import expiry_iso, shanghai_now, storage_time
from ..models import Admin, ApiKey, Number, User
from ..schemas import ApiKeyIn, ApiKeyPatch
from ..services import api_keys, settings_store
from ..services.redemptions import utc_iso

site_router = APIRouter(dependencies=[Depends(no_store), Depends(site_write_guard)])
admin_router = APIRouter(dependencies=[Depends(no_store), Depends(site_write_guard)])


def _error(status: int, code: str, message: str) -> NoReturn:
    fail(status, code, message, headers=NO_STORE)


def _numbers(db: Session, user_id: int) -> list[Number]:
    return (db.query(Number).filter(Number.owner_user_id == user_id)
            .order_by(Number.id.desc()).all())


def _number_brief(number: Number) -> dict:
    return {"id": number.id, "phone_display": number.phone_display or number.phone_number,
            "country_code": number.country_code, "label": number.label}


def _serialize(key: ApiKey, numbers: dict[int, Number], *, username: str | None = None) -> dict:
    scope = key.number_ids if isinstance(key.number_ids, list) else None
    selected = [_number_brief(numbers[n]) for n in scope if n in numbers] if scope is not None else []
    expired = key.expires_at is not None and key.expires_at <= storage_time(shanghai_now())
    return {
        "id": key.id, "user_id": key.user_id, "username": username,
        "name": key.name, "prefix": api_keys.mask(key),
        "all_numbers": scope is None,
        "number_ids": scope,
        "numbers": selected,
        "state": "revoked" if key.revoked_at is not None else ("expired" if expired else "active"),
        "request_count": key.request_count or 0,
        "created_at": utc_iso(key.created_at),
        "last_used_at": utc_iso(key.last_used_at),
        "expires_at": expiry_iso(key.expires_at),
        "revoked_at": utc_iso(key.revoked_at),
    }


def _clean_name(value: str) -> str:
    name = (value or "").strip()
    if not 1 <= len(name) <= 48:
        _error(422, "VALIDATION", "Key 名称需要 1–48 个字符")
    return name


def _scope(db: Session, user: User, number_ids: list[int] | None) -> list[int] | None:
    if number_ids is None:
        return None
    if not isinstance(number_ids, list) or not number_ids:
        _error(422, "VALIDATION", "请至少选择一个号码，或选择「全部号码」")
    if any(type(value) is not int or not 0 < value < 2**63 for value in number_ids):
        _error(422, "VALIDATION", "号码范围包含无效编号")
    wanted = sorted(set(number_ids))
    if len(wanted) > 200:
        _error(422, "VALIDATION", "单个 Key 最多授权 200 个号码")
    owned = {n for (n,) in db.query(Number.id).filter(Number.owner_user_id == user.id,
                                                      Number.id.in_(wanted)).all()}
    if owned != set(wanted):
        _error(422, "VALIDATION", "号码范围包含不属于当前账号的号码")
    return wanted


@site_router.get("/api-keys")
def list_api_keys(db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    rows = (db.query(ApiKey).filter(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None))
            .order_by(ApiKey.id.desc()).all())
    numbers = {n.id: n for n in _numbers(db, user.id)}
    return {"ok": True, "data": {
        "items": [_serialize(key, numbers) for key in rows],
        "numbers": [_number_brief(n) for n in numbers.values()],
        "endpoint": "/api/mcp",
        "key_limit": settings_store.get_int("site_api_key_limit", 10),
        "mcp_enabled": settings_store.get_bool("mcp_enabled", True),
        "refresh_limit_per_minute": settings_store.get_int("mcp_refresh_limit", 6),
        "refresh_interval_seconds": settings_store.get_int("mcp_refresh_interval", 10),
    }}


@site_router.post("/api-keys", status_code=201)
def create_api_key(body: ApiKeyIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(current_user_ready)):
    limit = max(1, settings_store.get_int("site_api_key_limit", 10))
    active = (db.query(func.count(ApiKey.id))
              .filter(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None)).scalar()) or 0
    if active >= limit:
        _error(409, "KEY_LIMIT", f"每个账号最多保留 {limit} 个 API Key，请先撤销不用的 Key")
    scope = _scope(db, user, body.number_ids)
    key, token = api_keys.create(db, user=user, name=_clean_name(body.name), number_ids=scope,
                                 expires_at=api_keys.expire_from_days(body.expires_in_days))
    db.commit()
    audit(db, actor=f"user:{user.id}", action="api_key_create", target_type="api_key",
          target_id=key.id, payload={"name": key.name, "all_numbers": scope is None},
          ip=request.client.host if request.client else None)
    numbers = {n.id: n for n in _numbers(db, user.id)}
    return {"ok": True, "data": {"key": token, **_serialize(key, numbers)}}


@site_router.patch("/api-keys/{key_id}")
def patch_api_key(key_id: int, body: ApiKeyPatch, request: Request,
                  db: Session = Depends(get_db), user: User = Depends(current_user_ready)):
    key = (db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.user_id == user.id,
                                   ApiKey.revoked_at.is_(None)).first())
    if key is None:
        _error(404, "NOT_FOUND", "API Key 不存在或已撤销")
    if body.name is not None:
        key.name = _clean_name(body.name)
    if "number_ids" in body.model_fields_set:
        key.number_ids = _scope(db, user, body.number_ids)
    db.commit()
    audit(db, actor=f"user:{user.id}", action="api_key_patch", target_type="api_key",
          target_id=key.id, payload={"keys": sorted(body.model_fields_set)},
          ip=request.client.host if request.client else None)
    numbers = {n.id: n for n in _numbers(db, user.id)}
    return {"ok": True, "data": _serialize(key, numbers)}


@site_router.delete("/api-keys/{key_id}")
def revoke_api_key(key_id: int, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(current_user_ready)):
    key = (db.query(ApiKey).filter(ApiKey.id == key_id, ApiKey.user_id == user.id,
                                   ApiKey.revoked_at.is_(None)).first())
    if key is None:
        _error(404, "NOT_FOUND", "API Key 不存在或已撤销")
    api_keys.revoke(key)
    db.commit()
    audit(db, actor=f"user:{user.id}", action="api_key_revoke", target_type="api_key",
          target_id=key.id, ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"revoked": key.id}}


@admin_router.get("/api-keys")
def admin_list_api_keys(q: str | None = Query(None, max_length=48),
                        state: str | None = None,
                        page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                        db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    query = (db.query(ApiKey, User.username).join(User, User.id == ApiKey.user_id))
    if state == "revoked":
        query = query.filter(ApiKey.revoked_at.is_not(None))
    elif state == "active":
        query = query.filter(ApiKey.revoked_at.is_(None))
    if q and (term := q.strip()):
        query = query.filter(or_(User.username.contains(term.lower(), autoescape=True),
                                 ApiKey.name.contains(term, autoescape=True),
                                 ApiKey.prefix.contains(term, autoescape=True)))
    total = query.count()
    rows = query.order_by(ApiKey.id.desc()).offset((page - 1) * size).limit(size).all()
    numbers = {}
    for key, _username in rows:
        for n in _numbers(db, key.user_id):
            numbers[n.id] = n
    return {"ok": True, "data": {
        "items": [_serialize(key, numbers, username=username) for key, username in rows],
        "total": total, "page": page, "size": size}}


@admin_router.delete("/api-keys/{key_id}")
def admin_revoke_api_key(key_id: int, request: Request, db: Session = Depends(get_db),
                         admin: Admin = Depends(current_admin)):
    key = db.get(ApiKey, key_id)
    if key is None:
        _error(404, "NOT_FOUND", "API Key 不存在")
    if key.revoked_at is None:
        api_keys.revoke(key)
        db.commit()
    audit(db, actor=f"admin:{admin.username}", action="api_key_revoke", target_type="api_key",
          target_id=key.id, payload={"user_id": key.user_id},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"revoked": key.id}}
