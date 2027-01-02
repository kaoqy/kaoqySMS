"""设置 / 统计 / 调度 / 审计日志。"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import jobs
from ..db import get_db
from ..deps import audit, current_admin, no_store, site_write_guard
from ..errors import fail
from ..expiry import SHANGHAI, shanghai_now, storage_time
from ..models import (
    Account,
    Admin,
    ApiKey,
    AuditLog,
    Number,
    NumberStatus,
    Order,
    OrderStatus,
    Sms,
    User,
    UserRedemption,
)
from ..schemas import SettingsIn
from ..services import notify, oauth, settings_store

router = APIRouter()


@router.get("/settings", dependencies=[Depends(no_store)])
def get_settings(_: Admin = Depends(current_admin)):
    return {"ok": True, "data": settings_store.all_values(mask=True)}


@router.put("/settings", dependencies=[Depends(no_store), Depends(site_write_guard)])
def put_settings(body: SettingsIn, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    unknown = [k for k in body.values if k not in settings_store.DEFAULTS]
    if unknown:
        fail(422, "VALIDATION", f"不支持的配置项: {', '.join(unknown)}")
    values = body.values.copy()
    if "providers_enabled" in values:
        enabled_map = values["providers_enabled"]
        if not isinstance(enabled_map, dict) or not all(
                isinstance(k, str) and isinstance(v, bool)
                for k, v in enabled_map.items()):
            fail(422, "VALIDATION", "providers_enabled 须为 {provider_id: bool}")
    for key in ("tg_enabled", "tg_daily_report", "nodeloc_oauth_enabled", "mcp_enabled",
                "renewal_reminder_enabled", "cf_turnstile_enabled"):
        if key in values and not isinstance(values[key], bool):
            fail(422, "VALIDATION", f"{key} 必须是布尔值")
    # 未启用 NodeLoc 登录时，Issuer/Scopes 可以留空，配置页才能保存其它设置；
    # 只有显式启用时才强制校验完整的 OAuth 配置。
    oauth_enabled = values.get("nodeloc_oauth_enabled",
                               settings_store.get_bool("nodeloc_oauth_enabled", False)) is True
    for key, normalizer in (
        ("nodeloc_oauth_issuer", oauth.normalize_issuer),
        ("nodeloc_oauth_redirect_uri", oauth.normalize_redirect),
        ("nodeloc_oauth_scopes", oauth.normalize_scopes),
        ("public_base_url", oauth.normalize_public_base),
    ):
        if key in values:
            if not isinstance(values[key], str):
                fail(422, "VALIDATION", f"{key} 必须是字符串")
            raw = values[key].strip()
            if not raw and not oauth_enabled and key != "nodeloc_oauth_redirect_uri":
                values[key] = ""
                continue
            try:
                values[key] = normalizer(values[key])
            except ValueError as exc:
                fail(422, "VALIDATION", str(exc))
    if "cf_turnstile_site_key" in values:
        value = values["cf_turnstile_site_key"]
        if not isinstance(value, str) or len(value.strip()) > 128 or "*" in value:
            fail(422, "VALIDATION", "Turnstile Site Key 格式不正确")
        values["cf_turnstile_site_key"] = value.strip()
    if "cf_turnstile_secret" in values:
        value = values["cf_turnstile_secret"]
        if not isinstance(value, str) or len(value) > 255:
            fail(422, "VALIDATION", "Turnstile Secret Key 格式不正确")
        if "*" in value:
            values.pop("cf_turnstile_secret")
        else:
            values["cf_turnstile_secret"] = value.strip()
    if values.get("cf_turnstile_enabled") is True:
        site_key = values.get("cf_turnstile_site_key",
                              settings_store.get("cf_turnstile_site_key", ""))
        secret = values.get("cf_turnstile_secret",
                            settings_store.get("cf_turnstile_secret", ""))
        if not str(site_key or "").strip() or not str(secret or "").strip():
            fail(422, "VALIDATION", "启用 Turnstile 人机验证前请填写 Site Key 和 Secret Key")
    if "public_base_url" in values:
        value = values["public_base_url"]
        if not isinstance(value, str):
            fail(422, "VALIDATION", "站点公开地址必须是字符串")
        values["public_base_url"] = oauth.normalize_public_base(value)
    if "nodeloc_oauth_client_id" in values:
        value = values["nodeloc_oauth_client_id"]
        if not isinstance(value, str) or len(value.strip()) > 128 or "*" in value:
            fail(422, "VALIDATION", "NodeLoc Client ID 格式不正确")
        values["nodeloc_oauth_client_id"] = value.strip()
    if "nodeloc_oauth_client_secret" in values:
        value = values["nodeloc_oauth_client_secret"]
        if not isinstance(value, str) or len(value) > 255:
            fail(422, "VALIDATION", "NodeLoc Client Secret 格式不正确")
        if "*" in value:
            values.pop("nodeloc_oauth_client_secret")
        else:
            values["nodeloc_oauth_client_secret"] = value.strip()
    if oauth_enabled:
        client_id = values.get("nodeloc_oauth_client_id",
                               settings_store.get("nodeloc_oauth_client_id", ""))
        secret = values.get("nodeloc_oauth_client_secret",
                            settings_store.get("nodeloc_oauth_client_secret", ""))
        if not str(client_id or "").strip() or not str(secret or "").strip():
            fail(422, "VALIDATION", "启用 NodeLoc 登录前请填写 Client ID 和 Client Secret")
    for key, valid in (("tg_chat_id", notify.valid_admin_chat), ("tg_bot_username", notify.valid_username),
                       ("tg_bot_token", notify.valid_token)):
        if key in values:
            value = values[key]
            # A masked token from GET is a no-op, not a replacement secret.
            if key == "tg_bot_token" and isinstance(value, str) and "*" in value:
                values.pop(key)
                continue
            if not isinstance(value, str) or (value.strip() and not valid(value.strip())):
                fail(422, "VALIDATION", f"{key} 格式不正确")
            values[key] = value.strip()
    for key in ("site_register_daily_limit", "site_register_hourly_limit"):
        if key in values:
            value = values[key]
            if type(value) is not int or not 0 <= value <= 100000:
                fail(422, "VALIDATION", "注册限额必须是 0–100000 的整数（0 表示不限制）")
    for key, low, high, label in (
        ("mcp_refresh_limit", 1, 60, "MCP 每分钟刷新次数"),
        ("mcp_refresh_interval", 3, 120, "MCP 同号刷新间隔（秒）"),
        ("site_api_key_limit", 1, 50, "每个账号的 API Key 上限"),
        ("sms_poll_min", 5, 600, "私有号码最小轮询间隔"),
        ("sms_poll_max", 5, 900, "私有号码最大轮询间隔"),
        ("public_refresh_interval", 30, 3600, "公开号码刷新间隔"),
        ("dial_public_refresh_interval", 5, 3600, "Dial 公开号码刷新间隔"),
    ):
        if key in values:
            value = values[key]
            if type(value) is not int or not low <= value <= high:
                fail(422, "VALIDATION", f"{label}必须是 {low}–{high} 的整数")
    if values.get("sms_poll_max", 0) and values.get("sms_poll_min", 0) \
            and values["sms_poll_max"] < values["sms_poll_min"]:
        fail(422, "VALIDATION", "私有号码最大轮询间隔不能小于最小间隔")
    if "tg_sms_number_ids" in values:
        ids = values["tg_sms_number_ids"]
        if (not isinstance(ids, list) or len(ids) > 200
                or any(type(n) is not int or not 0 < n < 2**53 for n in ids)):
            fail(422, "VALIDATION", "请输入最多 200 个有效的号码 ID")
        values["tg_sms_number_ids"] = sorted(set(ids))
    actor = f"admin:{admin.username}"
    db.rollback()
    if any(key.startswith("tg_") for key in values):
        with notify.sms_delivery_guard:
            data = settings_store.set_many(values)
    else:
        data = settings_store.set_many(values)
    audit(db, actor=actor, action="settings_update",
          payload={"keys": list(body.values)},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": data}


@router.post("/settings/tg/test", dependencies=[Depends(no_store), Depends(site_write_guard)])
def tg_test(_: Admin = Depends(current_admin)):
    ok = notify.send_test()
    if not ok:
        fail(502, "UPSTREAM_ERROR", "发送失败：请确认已启用共用 Bot，并检查管理员 Chat ID 与发送权限")
    return {"ok": True, "data": {"sent": True}}


@router.get("/stats")
def stats(db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    orders_total = db.query(Order).count()
    paid = db.query(Order).filter(Order.status == OrderStatus.paid.value).count()
    active_numbers = db.query(Number).filter(
        Number.status == NumberStatus.active.value,
        or_(Number.expire_at.is_(None), Number.expire_at > storage_time(shanghai_now())),
    )
    public_polls = (db.query(func.coalesce(func.sum(Number.poll_count), 0))
                    .filter(Number.is_public.is_(True)).scalar()) or 0
    now = shanghai_now()
    local = storage_time(now)
    renewals_needed = db.query(Number).filter(
        Number.owner_user_id.is_not(None), Number.expire_at.is_not(None),
        or_(Number.expire_at <= local,
            (Number.user_expire_at.is_not(None)) & (Number.user_expire_at > Number.expire_at)),
    ).count()
    # 存储的 created_at/fetched_at 为 UTC naive；把上海自然日零点换算为 UTC。
    day_start = (datetime.combine(now.date(), time.min, SHANGHAI)
                 .astimezone(timezone.utc).replace(tzinfo=None))
    accounts_with_numbers = db.query(Account.id).filter(Account.numbers.any()).count()
    # 近 14 个上海自然日的趋势序列（仪表盘图表）：一次取时间戳在 Python 分桶，
    # 避免为每个指标写 14 条 count 查询；存储时间为 UTC naive。
    trend_start_day = now.date() - timedelta(days=13)
    trend_start = (datetime.combine(trend_start_day, time.min, SHANGHAI)
                   .astimezone(timezone.utc).replace(tzinfo=None))

    def daily_counts(column, *filters):
        buckets = [0] * 14
        rows = db.query(column).filter(column >= trend_start, *filters).all()
        for (ts,) in rows:
            if ts is None:
                continue
            day = ts.replace(tzinfo=timezone.utc).astimezone(SHANGHAI).date()
            idx = (day - trend_start_day).days
            if 0 <= idx < 14:
                buckets[idx] += 1
        return buckets

    trend_days = [(trend_start_day + timedelta(days=i)).isoformat() for i in range(14)]
    trend_14d = {
        "days": trend_days,
        "sms": daily_counts(Sms.fetched_at),
        "orders_paid": daily_counts(Order.paid_at, Order.status == OrderStatus.paid.value),
        "site_users": daily_counts(User.created_at),
        "redemptions": daily_counts(UserRedemption.created_at),
    }
    return {"ok": True, "data": {
        "trend_14d": trend_14d,
        "accounts_need_relogin": db.query(Account).filter(Account.status == "need_relogin").count(),
        "accounts_banned": db.query(Account).filter(Account.status == "banned").count(),
        "accounts_disabled": db.query(Account).filter(Account.status == "disabled").count(),
        "accounts_with_numbers": accounts_with_numbers,
        "accounts_empty": db.query(Account).count() - accounts_with_numbers,
        "numbers_private": db.query(Number).filter(Number.owner_user_id.is_not(None)).count(),
        "numbers_expiring_7d": active_numbers.filter(
            Number.expire_at.is_not(None),
            Number.expire_at <= storage_time(now + timedelta(days=7))).count(),
        "polls_today": db.query(Number).filter(Number.last_polled_at >= day_start).count(),
        "sms_today": db.query(Sms).filter(Sms.fetched_at >= day_start).count(),
        "site_users_today": db.query(User).filter(User.created_at >= day_start).count(),
        "redemptions_today": db.query(UserRedemption).filter(UserRedemption.created_at >= day_start).count(),
        "turnstile_enabled": settings_store.get_bool("cf_turnstile_enabled", False),
        "site_users": db.query(User).count(),
        "site_users_active": db.query(User).filter(User.status == "active").count(),
        "api_keys": db.query(ApiKey).filter(ApiKey.revoked_at.is_(None)).count(),
        "public_polls": int(public_polls),
        "renewals_needed": renewals_needed,
        "accounts": db.query(Account).count(),
        "accounts_active": db.query(Account).filter(Account.status == "active").count(),
        "numbers": db.query(Number).count(),
        "numbers_active": active_numbers.count(),
        "numbers_public": active_numbers.filter(Number.is_public.is_(True), Number.owner_user_id.is_(None)).count(),
        "sms": db.query(Sms).count(),
        "orders": orders_total,
        "orders_paid": paid,
        "pay_success_rate": round(paid / orders_total, 3) if orders_total else 0.0,
    }}


@router.get("/jobs")
def list_jobs(_: Admin = Depends(current_admin)):
    return {"ok": True, "data": {"items": jobs.list_jobs()}}


@router.post("/jobs/{job_id}/run")
def run_job(job_id: str, db: Session = Depends(get_db),
            admin: Admin = Depends(current_admin)):
    if not jobs.run_job(job_id):
        fail(404, "NOT_FOUND", "任务不存在")
    audit(db, actor=f"admin:{admin.username}", action="job_run", target_id=job_id)
    return {"ok": True, "data": {"ran": job_id}}


@router.get("/audit-logs")
def audit_logs(page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
               db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    query = db.query(AuditLog)
    total = query.count()
    rows = query.order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [
        {"id": r.id, "actor": r.actor, "action": r.action,
         "target_type": r.target_type, "target_id": r.target_id,
         "payload": r.payload, "ip": r.ip,
         "created_at": r.created_at.isoformat() if r.created_at else None}
        for r in rows], "total": total, "page": page, "size": size}}
