"""免登录公开接口（IP 限流 + 5 秒服务端缓存）。"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import NoReturn

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import fail
from ..expiry import shanghai_now
from ..models import Number, NumberStatus, Sms
from ..security import rate_limiter
from ..services import settings_store
from ..services import sms as sms_service
from ..services.kitesim import upstream_cooldown_remaining
from ..traffic import RefreshCache

router = APIRouter()
log = logging.getLogger("kaoqysms.public")
_WINDOW_SECONDS = 60
_MAX_SMS = 200
_CACHE_SECONDS = 5
_cache: RefreshCache[tuple[int, str], tuple[list[dict], str]] = RefreshCache(_CACHE_SECONDS)
_NO_STORE = {"Cache-Control": "no-store"}


def _not_found() -> NoReturn:
    fail(404, "NOT_FOUND", "号码不存在或未公开", headers=_NO_STORE)


def _rate_check(request: Request, bucket: str, limit: int, message: str) -> int:
    ip = request.client.host if request.client else "unknown"
    decision = rate_limiter.consume(f"{bucket}:{ip}", limit, _WINDOW_SECONDS)
    if not decision.allowed:
        fail(429, "RATE_LIMITED", message, headers={**_NO_STORE, "Retry-After": str(decision.retry_after)})
    return decision.retry_after


def _find(db: Session, slug: str) -> tuple[Number, datetime]:
    number = (db.query(Number).populate_existing()
              .filter(Number.public_slug == slug, Number.is_public.is_(True),
                      Number.status == NumberStatus.active.value)
              .first())
    now = shanghai_now()
    if not number or number.effective_status(now) != NumberStatus.active.value:
        _not_found()
    return number, now


def _serialize(number: Number, now: datetime) -> dict:
    last_sms = number.last_sms_at
    if last_sms is not None and last_sms.utcoffset() is None:
        last_sms = last_sms.replace(tzinfo=timezone.utc)
    return {
        "slug": number.public_slug, "country_code": number.country_code,
        "phone_number": number.phone_number, "phone_display": number.phone_display,
        "label": number.label, "sms_count": number.sms_count,
        "last_sms_at": last_sms.isoformat() if last_sms is not None else None,
        **number.validity(now),
    }


@router.get("/health")
def health():
    return {"ok": True, "data": {"status": "up", "ts": datetime.now(timezone.utc).isoformat()}}


@router.get("/numbers")
def list_numbers(request: Request, response: Response, db: Session = Depends(get_db)):
    _rate_check(request, "public_list", 60, "请求过于频繁")
    response.headers["Cache-Control"] = "no-store"
    rows = (db.query(Number)
            .filter(Number.is_public.is_(True), Number.status == NumberStatus.active.value)
            .order_by(Number.last_sms_at.desc().nullslast(), Number.id.desc())
            .all())
    now = shanghai_now()
    items = [_serialize(n, now) for n in rows if n.effective_status(now) == NumberStatus.active.value]
    return {"ok": True, "data": {"items": items, "updated_at": now.isoformat()}}


@router.get("/numbers/{slug}")
def number_detail(slug: str, response: Response, db: Session = Depends(get_db)):
    n, now = _find(db, slug)
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True, "data": _serialize(n, now)}


def _load_sms(db: Session, number: Number) -> tuple[list[dict], str]:
    try:
        sms_service.fetch_and_store(db, number, notify_new=True)
    except Exception as exc:
        # 失败仍回已入库的短信；写入失败时先清掉 Session 的失败事务。
        db.rollback()
        log.warning("公开短信刷新失败 number=%s (%s)", number.id, type(exc).__name__)
    rows = (db.query(Sms).filter(Sms.number_id == number.id)
            .order_by(Sms.id.desc()).limit(_MAX_SMS).all())
    return ([{"id": s.id, "sender": s.sender, "content": s.content,
              "code": s.code, "send_time": s.send_time} for s in rows],
            datetime.now(timezone.utc).isoformat())


@router.get("/numbers/{slug}/sms")
def number_sms(slug: str, request: Request, response: Response,
               limit: int = Query(default=50, ge=1, le=_MAX_SMS), db: Session = Depends(get_db)):
    quota = settings_store.get_int("public_rate_limit", 6)
    quota_wait = _rate_check(request, "public", quota, f"刷新太快了，每分钟最多 {quota} 次")
    number, _ = _find(db, slug)
    sms_service.mark_access(number.id)

    number_id = number.id
    (items, fetched_at), cached = _cache.get((number_id, slug), lambda: _load_sms(db, number))
    # 慢请求或并发等待期间可能过期、被取消公开或被替换；结束旧读事务，
    # 从最新行复核权限并计算有效期（缓存只留短信数据/抓取时刻）。
    db.rollback()
    number, now = _find(db, slug)
    if number.id != number_id:
        _not_found()
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True, "data": {
        "number": {"slug": number.public_slug, "phone_display": number.phone_display,
                   **number.validity(now)},
        "items": items[:limit],
        "cached": cached,
        "fetched_at": fetched_at,
        "next_refresh_after": max(_CACHE_SECONDS, (_WINDOW_SECONDS + quota - 1) // quota,
                                  quota_wait, upstream_cooldown_remaining()),
    }}
