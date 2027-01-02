"""免登录公开接口：访客请求时按需刷新一次，其余时间只读缓存。"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import NoReturn

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from ..db import get_db, ping
from ..errors import fail
from ..expiry import shanghai_now
from ..models import Number, NumberStatus, Sms
from ..security import rate_limiter
from ..services import public_feed, settings_store, sms_send, turnstile

router = APIRouter()
_WINDOW_SECONDS = 60
_MAX_SMS = 200
# 公开号码两次上游查询的最小间隔；管理员可调高，但不会低于 30 秒。
_PUBLIC_MIN_INTERVAL = 30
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
              .filter(Number.public_slug == slug, Number.is_public.is_(True), Number.owner_user_id.is_(None),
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
        "provider": number.provider or "kitesim",
        # 发信入口仅支持发信的 provider 显示；实际发送必须登录（后端拦截）。
        "can_send": sms_send.provider_can_send(number.provider),
        "phone_number": number.phone_number, "phone_display": number.phone_display,
        "label": None, "sms_count": number.sms_count,
        "last_sms_at": last_sms.isoformat() if last_sms is not None else None,
        "poll_count": number.poll_count or 0,
        **number.validity(now),
    }


_DIAL_PUBLIC_MIN_INTERVAL = 5
_DIAL_PUBLIC_DEFAULT_INTERVAL = 10


def public_refresh_interval(provider_id: str | None = None) -> int:
    """公开号码上游刷新最小间隔：Dial 默认 10s/下限 5s，其余默认 40s/下限 30s。"""
    if str(provider_id or "").strip() == "dial":
        return max(_DIAL_PUBLIC_MIN_INTERVAL,
                   settings_store.get_int("dial_public_refresh_interval",
                                          _DIAL_PUBLIC_DEFAULT_INTERVAL))
    return max(_PUBLIC_MIN_INTERVAL, settings_store.get_int("public_refresh_interval", _PUBLIC_MIN_INTERVAL))


@router.get("/turnstile")
def turnstile_config():
    return {"ok": True, "data": turnstile.public_config()}


@router.get("/health")
def health(response: Response):
    # readiness：DB 不可用时返回 503，Docker HEALTHCHECK 才能真正摘流/重启。
    db_ok = ping()
    response.headers["Cache-Control"] = "no-store"
    if not db_ok:
        response.status_code = 503
    return {"ok": db_ok, "data": {"status": "up" if db_ok else "degraded",
                                  "db": db_ok,
                                  "ts": datetime.now(timezone.utc).isoformat()}}


@router.get("/numbers")
def list_numbers(request: Request, response: Response, db: Session = Depends(get_db)):
    _rate_check(request, "public_list", 60, "请求过于频繁")
    response.headers["Cache-Control"] = "no-store"
    rows = (db.query(Number)
            .filter(Number.is_public.is_(True), Number.owner_user_id.is_(None),
                    Number.status == NumberStatus.active.value)
            .order_by(Number.last_sms_at.desc().nullslast(), Number.id.desc())
            .all())
    now = shanghai_now()
    items = [_serialize(n, now) for n in rows if n.effective_status(now) == NumberStatus.active.value]
    return {"ok": True, "data": {"items": items, "updated_at": now.isoformat(),
                                  "next_refresh_after": public_refresh_interval()}}


@router.get("/numbers/{slug}")
def number_detail(slug: str, response: Response, db: Session = Depends(get_db)):
    n, now = _find(db, slug)
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True, "data": _serialize(n, now)}


def read_sms(db: Session, number_id: int, limit: int) -> tuple[list[dict], int]:
    # outbound（管理员发出的短信）绝不进公开页。
    query = db.query(Sms).filter(Sms.number_id == number_id,
                                 Sms.direction == "inbound",
                                 Sms.was_public.is_(True), Sms.owner_user_id.is_(None))
    rows = query.order_by(Sms.id.desc()).limit(limit).all()
    # 未取满 limit 时行数就是总数；满页时对未限行的基础查询计数。
    total = len(rows) if len(rows) < limit else query.count()
    return ([{"id": s.id, "sender": s.sender, "content": s.content,
              "code": s.code, "send_time": s.send_time} for s in rows], total)


@router.get("/numbers/{slug}/sms")
def number_sms(slug: str, request: Request, response: Response,
               limit: int = Query(default=50, ge=1, le=_MAX_SMS), db: Session = Depends(get_db)):
    quota = settings_store.get_int("public_rate_limit", 6)
    quota_wait = _rate_check(request, "public", quota, f"刷新太快了，每分钟最多 {quota} 次")
    number, _ = _find(db, slug)
    number_id = number.id
    interval = public_refresh_interval(getattr(number, "provider", None))
    # 前台永远立即返回快照；到间隔时只在后台发起一次上游查询。
    current = public_feed.snapshot(db, number_id)
    started = public_feed.maybe_refresh(number_id, interval)
    refreshing = started or public_feed.is_refreshing(number_id)
    # 并发期间也可能取消公开／过期；从最新行复核权限。
    db.rollback()
    number, now = _find(db, slug)
    if number.id != number_id:
        public_feed.invalidate(number_id)
        _not_found()
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True, "data": {
        "number": {"slug": number.public_slug, "phone_display": number.phone_display,
                   "poll_count": number.poll_count or 0,
                   **number.validity(now)},
        "items": current.items[:limit], "total": current.total,
        "cached": True, "refreshing": refreshing,
        "fetched_at": current.fetched_at,
        "next_refresh_after": max(10, (_WINDOW_SECONDS + quota - 1) // quota, quota_wait,
                                  public_feed.remaining(number_id, interval)),
    }}
