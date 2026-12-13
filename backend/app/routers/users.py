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
from ..models import Admin, Number, Sms, User, UserRedemption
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


def _serialize(user: User, numbers: int, redemptions: int, sms: int) -> dict:
    return {
        "id": user.id, "username": user.username, "email": user.email,
        "status": user.status, "password_set": user.password_set,
        "oauth": bool(user.oauth_issuer), "avatar_url": user.avatar_url,
        "created_at": utc_iso(user.created_at), "last_login_at": utc_iso(user.last_login_at),
        "numbers_count": numbers, "redemptions_count": redemptions, "sms_count": sms,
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
    number_counts, redemption_counts, sms_counts = _counts(db, [row.id for row in rows])
    return {"ok": True, "data": {
        "items": [_serialize(row, number_counts.get(row.id, 0),
                             redemption_counts.get(row.id, 0), sms_counts.get(row.id, 0))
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
                                           sms_counts.get(user.id, 0))}
