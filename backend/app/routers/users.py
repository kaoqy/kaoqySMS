"""Admin view of separately authenticated site users."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_admin, no_store, site_write_guard
from ..errors import fail
from ..expiry import expiry_iso, shanghai_now
from ..models import Admin, ApiKey, Number, Sms, User, UserRedemption
from ..services import entitlements
from ..services.api_keys import mask as mask_key
from ..services.redemptions import utc_iso

router = APIRouter(dependencies=[Depends(no_store), Depends(site_write_guard)])


class SiteUserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "disabled"]


def _counts(db: Session, user_ids: list[int]):
    numbers = (db.query(Number.owner_user_id, func.count(Number.id))
               .filter(Number.owner_user_id.in_(user_ids))
               .group_by(Number.owner_user_id).all()) if user_ids else []
    redemptions = (db.query(UserRedemption.user_id, func.count(UserRedemption.id))
                   .filter(UserRedemption.user_id.in_(user_ids))
                   .group_by(UserRedemption.user_id).all()) if user_ids else []
    sms = (db.query(Sms.owner_user_id, func.count(Sms.id))
           .filter(Sms.owner_user_id.in_(user_ids))
           .group_by(Sms.owner_user_id).all()) if user_ids else []
    return dict(numbers), dict(redemptions), dict(sms)


def _serialize(user: User, numbers: int, redemptions: int, sms: int, keys: int = 0) -> dict:
    return {
        "id": user.id, "username": user.username, "email": user.email,
        "status": user.status, "password_set": user.password_set,
        "oauth": bool(user.oauth_issuer), "avatar_url": user.avatar_url,
        "created_at": utc_iso(user.created_at), "last_login_at": utc_iso(user.last_login_at),
        "numbers_count": numbers, "redemptions_count": redemptions, "sms_count": sms,
        "api_keys_count": keys,
    }


def _key_counts(db: Session, user_ids: list[int]) -> dict[int, int]:
    if not user_ids:
        return {}
    rows = (db.query(ApiKey.user_id, func.count(ApiKey.id))
            .filter(ApiKey.user_id.in_(user_ids), ApiKey.revoked_at.is_(None))
            .group_by(ApiKey.user_id).all())
    return dict(rows)


def _number_brief(number: Number, now) -> dict:
    validity = entitlements.validity(number, now)
    return {
        "id": number.id, "phone_number": number.phone_number,
        "phone_display": number.phone_display or number.phone_number,
        "country_code": number.country_code, "label": number.label,
        "status": number.effective_status(now),
        "user_expire_at": validity["expire_at"], "user_days_left": validity["days_left"],
        "user_expired": validity["expired"],
        "service_state": entitlements.service_state(number, now),
        "needs_upstream_renewal": entitlements.needs_upstream_renewal(number, now),
        "upstream_expire_at": expiry_iso(number.expire_at),
        "sms_count": number.sms_count or 0,
    }


@router.get("/site-users")
def list_site_users(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                    status: str | None = None, q: str | None = None,
                    db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    query = db.query(User)
    if status:
        query = query.filter(User.status == status)
    if q and (term := q.strip()):
        query = query.filter(or_(
            User.username.contains(term.lower(), autoescape=True),
            func.lower(User.email).contains(term.lower(), autoescape=True),
        ))
    total = query.count()
    rows = query.order_by(User.id.desc()).offset((page - 1) * size).limit(size).all()
    ids = [row.id for row in rows]
    number_counts, redemption_counts, sms_counts = _counts(db, ids)
    key_counts = _key_counts(db, ids)
    return {"ok": True, "data": {
        "items": [_serialize(row, number_counts.get(row.id, 0),
                             redemption_counts.get(row.id, 0), sms_counts.get(row.id, 0),
                             key_counts.get(row.id, 0))
                  for row in rows],
        "total": total, "page": page, "size": size,
    }}


@router.patch("/site-users/{user_id}")
def patch_site_user(user_id: int, body: SiteUserPatch, request: Request,
                    db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    user = db.get(User, user_id)
    if user is None:
        fail(404, "NOT_FOUND", "站点用户不存在")
    if user.status == "disabled" and body.status == "active":
        user.status = "active"
    elif body.status == "disabled":
        user.status = "disabled"
        user.auth_version = (user.auth_version or 0) + 1
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="site_user_patch",
          target_type="site_user", target_id=user_id, payload={"status": body.status},
          ip=request.client.host if request.client else None)
    number_counts, redemption_counts, sms_counts = _counts(db, [user.id])
    return {"ok": True, "data": _serialize(user, number_counts.get(user.id, 0),
                                           redemption_counts.get(user.id, 0),
                                           sms_counts.get(user.id, 0),
                                           _key_counts(db, [user.id]).get(user.id, 0))}


@router.get("/site-users/{user_id}")
def get_site_user(user_id: int, db: Session = Depends(get_db),
                  _: Admin = Depends(current_admin)):
    user = db.get(User, user_id)
    if user is None:
        fail(404, "NOT_FOUND", "站点用户不存在")
    now = shanghai_now()
    numbers = (db.query(Number).filter(Number.owner_user_id == user.id)
               .order_by(Number.id.desc()).all())
    keys = (db.query(ApiKey).filter(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None))
            .order_by(ApiKey.id.desc()).all())
    number_counts, redemption_counts, sms_counts = _counts(db, [user.id])
    data = _serialize(user, number_counts.get(user.id, 0), redemption_counts.get(user.id, 0),
                      sms_counts.get(user.id, 0), len(keys))
    data["numbers"] = [_number_brief(n, now) for n in numbers]
    data["api_keys"] = [{"id": key.id, "name": key.name, "prefix": mask_key(key),
                         "all_numbers": not isinstance(key.number_ids, list),
                         "created_at": utc_iso(key.created_at),
                         "last_used_at": utc_iso(key.last_used_at)} for key in keys]
    data["needs_upstream_renewal"] = sum(
        1 for n in numbers if entitlements.needs_upstream_renewal(n, now))
    return {"ok": True, "data": data}


@router.post("/site-users/{user_id}/logout")
def force_logout(user_id: int, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    user = db.get(User, user_id)
    if user is None:
        fail(404, "NOT_FOUND", "站点用户不存在")
    user.auth_version = (user.auth_version or 0) + 1
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="site_user_logout", target_type="site_user",
          target_id=user_id, ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"logged_out": True}}


@router.post("/site-users/{user_id}/unbind-oauth")
def unbind_oauth(user_id: int, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    user = db.get(User, user_id)
    if user is None:
        fail(404, "NOT_FOUND", "站点用户不存在")
    if not user.oauth_issuer:
        fail(409, "CONFLICT", "该账号未绑定 NodeLoc")
    if not user.password_set:
        fail(409, "CONFLICT", "该账号尚未设置站点密码，解除绑定后将无法登录")
    user.oauth_issuer = None
    user.oauth_subject = None
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="site_user_unbind_oauth",
          target_type="site_user", target_id=user_id,
          ip=request.client.host if request.client else None)
    number_counts, redemption_counts, sms_counts = _counts(db, [user.id])
    return {"ok": True, "data": _serialize(user, number_counts.get(user.id, 0),
                                           redemption_counts.get(user.id, 0),
                                           sms_counts.get(user.id, 0),
                                           _key_counts(db, [user.id]).get(user.id, 0))}
