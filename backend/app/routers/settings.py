"""设置 / 统计 / 调度 / 审计日志。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import jobs
from ..db import get_db
from ..deps import audit, current_admin
from ..errors import fail
from ..expiry import shanghai_now, storage_time
from ..models import Account, Admin, AuditLog, Number, NumberStatus, Order, OrderStatus, Sms
from ..schemas import SettingsIn
from ..services import notify, settings_store

router = APIRouter()


@router.get("/settings")
def get_settings(_: Admin = Depends(current_admin)):
    return {"ok": True, "data": settings_store.all_values(mask=True)}


@router.put("/settings")
def put_settings(body: SettingsIn, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    unknown = [k for k in body.values if k not in settings_store.DEFAULTS]
    if unknown:
        fail(422, "VALIDATION", f"不支持的配置项: {', '.join(unknown)}")
    data = settings_store.set_many(body.values)
    audit(db, actor=f"admin:{admin.username}", action="settings_update",
          payload={"keys": list(body.values)},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": data}


@router.post("/settings/tg/test")
def tg_test(_: Admin = Depends(current_admin)):
    ok = notify.send_test()
    if not ok:
        fail(502, "UPSTREAM_ERROR", "发送失败：请检查 tg_enabled / bot token / chat_id")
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
        "numbers_public": active_numbers.filter(Number.is_public.is_(True)).count(),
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
