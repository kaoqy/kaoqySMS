"""免登录公开接口（限流 + 5s 缓存）。"""
from __future__ import annotations

import time
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import fail
from ..models import Number, NumberStatus, Sms
from ..security import rate_limiter
from ..services import account_ops, settings_store
from ..services import sms as sms_service

router = APIRouter()
_cache: dict[int, tuple[float, dict]] = {}


def _guard(request: Request) -> None:
    limit = settings_store.get_int("public_rate_limit", 6)
    ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(f"public:{ip}", limit, 60.0):
        fail(429, "RATE_LIMITED", f"刷新太快了，每分钟最多 {limit} 次")


def _find(db: Session, slug: str) -> Number:
    number = (db.query(Number)
              .filter(Number.public_slug == slug, Number.is_public.is_(True),
                      Number.status == NumberStatus.active.value)
              .first())
    if not number:
        fail(404, "NOT_FOUND", "号码不存在或未公开")
    return number


@router.get("/health")
def health():
    return {"ok": True, "data": {"status": "up", "ts": datetime.utcnow().isoformat()}}


@router.get("/numbers")
def list_numbers(request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(f"public_list:{ip}", 60, 60.0):
        fail(429, "RATE_LIMITED", "请求过于频繁")
    rows = (db.query(Number)
            .filter(Number.is_public.is_(True), Number.status == NumberStatus.active.value)
            .order_by(Number.last_sms_at.desc().nullslast(), Number.id.desc())
            .all())
    now = account_ops.utcnow()
    items = []
    for n in rows:
        days_left = None
        if n.expire_at:
            days_left = max(0, (n.expire_at - now).days)
        items.append({
            "slug": n.public_slug, "country_code": n.country_code,
            "phone_number": n.phone_number, "phone_display": n.phone_display,
            "label": n.label, "sms_count": n.sms_count,
            "last_sms_at": n.last_sms_at.isoformat() if n.last_sms_at else None,
            "expire_at": n.expire_at.isoformat() if n.expire_at else None,
            "days_left": days_left,
        })
    return {"ok": True, "data": {"items": items,
                                 "updated_at": datetime.utcnow().isoformat()}}


@router.get("/numbers/{slug}")
def number_detail(slug: str, db: Session = Depends(get_db)):
    n = _find(db, slug)
    return {"ok": True, "data": {
        "slug": n.public_slug, "country_code": n.country_code,
        "phone_number": n.phone_number, "phone_display": n.phone_display,
        "label": n.label, "sms_count": n.sms_count,
        "expire_at": n.expire_at.isoformat() if n.expire_at else None,
    }}


@router.get("/numbers/{slug}/sms")
def number_sms(slug: str, request: Request, limit: int = Query(default=50, ge=1, le=200),
               db: Session = Depends(get_db)):
    _guard(request)
    number = _find(db, slug)
    sms_service.mark_access(number.id)

    cached = _cache.get(number.id)
    now_ts = time.time()
    if cached and now_ts - cached[0] < 5.0:
        payload = dict(cached[1])
        payload["cached"] = True
        return {"ok": True, "data": payload}

    try:
        sms_service.fetch_and_store(db, number, notify_new=True)
    except Exception:
        pass

    rows = (db.query(Sms).filter(Sms.number_id == number.id)
            .order_by(Sms.id.desc()).limit(limit).all())
    payload = {
        "number": {"slug": number.public_slug, "phone_display": number.phone_display},
        "items": [{"id": s.id, "sender": s.sender, "content": s.content,
                   "code": s.code, "send_time": s.send_time} for s in rows],
        "cached": False,
        "fetched_at": datetime.utcnow().isoformat(),
        "next_refresh_after": 5,
    }
    _cache[number.id] = (now_ts, payload)
    return {"ok": True, "data": payload}
