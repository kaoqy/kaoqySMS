"""上游插件管理：列表（元信息/能力/表单声明/启停/账号数）与启停。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_admin
from ..errors import fail
from ..models import Account, Admin, Number, Order
from ..providers import ApiError, get_provider, is_enabled, list_providers, set_enabled
from ..schemas import ProviderPatchIn

router = APIRouter()


def _counts(db: Session, model) -> dict[str, int]:
    return dict(db.query(model.provider, func.count(model.id))
                .group_by(model.provider).all())


def _serialize(provider, accounts: dict, numbers: dict, orders: dict) -> dict:
    data = provider.meta.to_dict()
    data["enabled"] = is_enabled(provider.id)
    data["accounts_count"] = accounts.get(provider.id, 0)
    data["numbers_count"] = numbers.get(provider.id, 0)
    data["orders_count"] = orders.get(provider.id, 0)
    try:
        data["cooldown_remaining"] = provider.cooldown_remaining()
    except Exception:
        data["cooldown_remaining"] = 0
    return data


@router.get("/providers")
def list_provider_plugins(db: Session = Depends(get_db),
                          _: Admin = Depends(current_admin)):
    accounts, numbers, orders = _counts(db, Account), _counts(db, Number), _counts(db, Order)
    items = [_serialize(p, accounts, numbers, orders) for p in list_providers()]
    return {"ok": True, "data": {"items": items, "total": len(items)}}


@router.get("/providers/{provider_id}")
def get_provider_plugin(provider_id: str, db: Session = Depends(get_db),
                        _: Admin = Depends(current_admin)):
    try:
        provider = get_provider(provider_id)
    except ApiError as exc:
        fail(404, exc.code, exc.message)
    return {"ok": True, "data": _serialize(
        provider, _counts(db, Account), _counts(db, Number), _counts(db, Order))}


@router.patch("/providers/{provider_id}")
def patch_provider_plugin(provider_id: str, body: ProviderPatchIn, request: Request,
                          db: Session = Depends(get_db),
                          admin: Admin = Depends(current_admin)):
    try:
        provider = get_provider(provider_id)
        set_enabled(provider_id, body.enabled)
    except ApiError as exc:
        fail(404, exc.code, exc.message)
    audit(db, actor=f"admin:{admin.username}", action="provider_toggle",
          target_type="provider", target_id=provider.id,
          payload={"enabled": body.enabled},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _serialize(
        provider, _counts(db, Account), _counts(db, Number), _counts(db, Order))}


@router.post("/providers/{provider_id}/clear-cooldown")
def clear_provider_cooldown(provider_id: str, request: Request,
                            db: Session = Depends(get_db),
                            admin: Admin = Depends(current_admin)):
    try:
        provider = get_provider(provider_id)
    except ApiError as exc:
        fail(404, exc.code, exc.message)
    clear = getattr(provider, "clear_cooldown", None)
    if callable(clear):
        clear()
    audit(db, actor=f"admin:{admin.username}", action="provider_clear_cooldown",
          target_type="provider", target_id=provider.id, payload={},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _serialize(
        provider, _counts(db, Account), _counts(db, Number), _counts(db, Order))}
