"""设置 / 统计 / 调度 / 审计日志。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import jobs
from ..db import get_db
from ..deps import audit, current_admin, no_store, site_write_guard
from ..errors import fail
from ..expiry import shanghai_now, storage_time
from ..models import Account, Admin, AuditLog, Number, NumberStatus, Order, OrderStatus, Sms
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
    for key in ("tg_enabled", "tg_daily_report", "nodeloc_oauth_enabled"):
        if key in values and not isinstance(values[key], bool):
            fail(422, "VALIDATION", f"{key} 必须是布尔值")
    for key, normalizer in (
        ("nodeloc_oauth_issuer", oauth.normalize_issuer),
        ("nodeloc_oauth_redirect_uri", oauth.normalize_redirect),
        ("nodeloc_oauth_scopes", oauth.normalize_scopes),
    ):
        if key in values:
            if not isinstance(values[key], str):
                fail(422, "VALIDATION", f"{key} 必须是字符串")
            try:
                values[key] = normalizer(values[key])
            except ValueError as exc:
                fail(422, "VALIDATION", str(exc))
    if "nodeloc_oauth_client_id" in values:
        value = values["nodeloc_oauth_client_id"]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 128 or "*" in value:
            fail(422, "VALIDATION", "NodeLoc Client ID 格式不正确")
        values["nodeloc_oauth_client_id"] = value.strip()
    if "nodeloc_oauth_client_secret" in values:
        value = values["nodeloc_oauth_client_secret"]
        if not isinstance(value, str) or len(value) > 255:
            fail(422, "VALIDATION", "NodeLoc Client Secret 格式不正确")
        if "*" in value:
            values.pop("nodeloc_oauth_client_secret")
        elif not value.strip():
            fail(422, "VALIDATION", "NodeLoc Client Secret 不能为空")
    if values.get("nodeloc_oauth_enabled") is True:
        client_id = values.get("nodeloc_oauth_client_id", settings_store.get("nodeloc_oauth_client_id", ""))
        secret = values.get("nodeloc_oauth_client_secret", settings_store.get("nodeloc_oauth_client_secret", ""))
        if not client_id or not secret:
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
    return {"ok": True, "data": {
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
