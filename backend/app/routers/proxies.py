"""Admin-managed SOCKS5 proxies. Do not return or audit either credential."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_admin, no_store, site_write_guard
from ..errors import fail
from ..models import Account, Admin, Proxy
from ..providers import ApiError, get_provider
from ..security import encrypt
from ..services.proxy_config import ProxyConfigError, http_proxy, stored_password, validated_host
from ..services.proxy_subscription import SubscriptionError, import_subscription

router = APIRouter(dependencies=[Depends(no_store), Depends(site_write_guard)])

ProxyStatus = Literal["active", "disabled"]
ProxyPort = Annotated[int, Field(strict=True, ge=1, le=65535)]
ProxyName = Annotated[str, Field(min_length=1, max_length=80)]
ProxyHost = Annotated[str, Field(min_length=1, max_length=254)]
ProxyNote = Annotated[str, Field(max_length=500)]


class ProxyPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProxyName | None = None
    scheme: Literal["socks5", "http", "https"] | None = None
    host: ProxyHost | None = None
    port: ProxyPort | None = None
    username: SecretStr | None = None
    password: SecretStr | None = None
    status: ProxyStatus | None = None
    note: ProxyNote | None = None


class ProxyCreate(ProxyPatch):
    name: ProxyName
    scheme: Literal["socks5", "http", "https"] = "socks5"
    host: ProxyHost
    port: ProxyPort
    status: ProxyStatus = "active"


class ProxyBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proxy_id: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)] | None


class ProxySubscriptionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=8, max_length=2048, repr=False)
    prefix: str = Field(default="", max_length=40)


def proxy_summary(proxy: Proxy) -> dict:
    return {
        "id": proxy.id, "name": proxy.name, "scheme": proxy.scheme,
        "host": proxy.host, "port": proxy.port, "status": proxy.status,
        "note": proxy.note, "created_at": proxy.created_at.isoformat() if proxy.created_at else None,
        "has_auth": proxy.username is not None or proxy.password_enc is not None,
    }


def _get_proxy(db: Session, proxy_id: int) -> Proxy:
    if not 1 <= proxy_id <= 2**63 - 1:
        fail(404, "NOT_FOUND", "代理不存在")
    proxy = db.get(Proxy, proxy_id)
    if proxy is None:
        fail(404, "NOT_FOUND", "代理不存在")
    return proxy


def _checked_values(body: ProxyPatch, proxy: Proxy) -> dict:
    values = body.model_dump(exclude_unset=not isinstance(body, ProxyCreate))
    for field in ("name", "scheme", "host", "port", "status"):
        if field in values and values[field] is None:
            fail(422, "VALIDATION", f"{field} 不能为空")
    if "name" in values:
        values["name"] = values["name"].strip()
        if not values["name"]:
            fail(422, "VALIDATION", "代理名称不能为空")
    for field in ("username", "password"):
        if values.get(field) is not None:
            values[field] = values[field].get_secret_value()
    if (isinstance(body, ProxyCreate) or values.get("status") == "active"
            or values.keys() & {"scheme", "host", "port", "username", "password"}):
        try:
            password = values["password"] if "password" in values else stored_password(proxy)
            host = validated_host(
                values.get("scheme", proxy.scheme),
                values.get("host", proxy.host),
                values.get("port", proxy.port),
                values.get("username", proxy.username),
                password,
            )
        except ProxyConfigError as exc:
            fail(422, "PROXY_INVALID", str(exc))
        if "host" in values:
            values["host"] = host
        if "password" in values:
            # Do not put exception details from encryption or SQLAlchemy into app logs/responses.
            try:
                values["password_enc"] = encrypt(password) if password is not None else None
            except Exception:
                fail(500, "PROXY_STORAGE_ERROR", "无法安全保存代理密码")
            del values["password"]
    return values


def _audit(db: Session, request: Request, admin: Admin, action: str,
           proxy_id: int, payload: dict | None = None) -> None:
    audit(db, actor=f"admin:{admin.username}", action=action, target_type="proxy",
          target_id=proxy_id, payload=payload, ip=request.client.host if request.client else None)


def _save_proxy(db: Session, request: Request, admin: Admin, proxy: Proxy,
                action: str, *, new: bool = False) -> None:
    try:
        if new:
            db.add(proxy)
            db.flush()
        _audit(db, request, admin, action, proxy.id)
    except SQLAlchemyError:
        db.rollback()
        fail(500, "PROXY_STORAGE_ERROR", "无法保存代理配置")


@router.get("/proxies")
def list_proxies(page: int = Query(1, ge=1, le=2**31 - 1),
                 size: int = Query(20, ge=1, le=200), status: ProxyStatus | None = None,
                 db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    query = db.query(Proxy)
    if status is not None:
        query = query.filter(Proxy.status == status)
    total = query.count()
    rows = query.order_by(Proxy.id.desc()).offset((page - 1) * size).limit(size).all()
    return {"ok": True, "data": {"items": [proxy_summary(row) for row in rows],
                                  "total": total, "page": page, "size": size}}


@router.post("/proxies")
def create_proxy(body: ProxyCreate, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    proxy = Proxy()
    for field, value in _checked_values(body, proxy).items():
        setattr(proxy, field, value)
    _save_proxy(db, request, admin, proxy, "proxy_create", new=True)
    return {"ok": True, "data": proxy_summary(proxy)}


@router.post("/proxies/subscription")
def import_proxy_subscription(body: ProxySubscriptionIn, request: Request,
                              db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    try:
        result = import_subscription(db, body.url, prefix=body.prefix)
    except SubscriptionError as exc:
        fail(422, "SUBSCRIPTION_INVALID", str(exc))
    audit(db, actor=f"admin:{admin.username}", action="proxy_subscription_import",
          target_type="proxy", payload={"imported": result["imported"],
                                         "skipped": result["skipped"]},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": result}


@router.patch("/proxies/{proxy_id}")
def patch_proxy(proxy_id: int, body: ProxyPatch, request: Request, db: Session = Depends(get_db),
                admin: Admin = Depends(current_admin)):
    proxy = _get_proxy(db, proxy_id)
    for field, value in _checked_values(body, proxy).items():
        setattr(proxy, field, value)
    _save_proxy(db, request, admin, proxy, "proxy_patch")
    return {"ok": True, "data": proxy_summary(proxy)}


@router.delete("/proxies/{proxy_id}")
def delete_proxy(proxy_id: int, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    proxy = _get_proxy(db, proxy_id)
    in_use = "代理仍绑定到账号，请先在账号详情中解除绑定再删除"
    if db.query(Account.id).filter(Account.proxy_id == proxy_id).first():
        fail(409, "PROXY_IN_USE", in_use)
    try:
        db.delete(proxy)
        _audit(db, request, admin, "proxy_delete", proxy_id)
    except IntegrityError:
        db.rollback()
        fail(409, "PROXY_IN_USE", in_use)
    except SQLAlchemyError:
        db.rollback()
        fail(500, "PROXY_STORAGE_ERROR", "无法删除代理配置")
    return {"ok": True, "data": {"deleted": proxy_id}}


@router.post("/proxies/{proxy_id}/test")
def test_proxy_connection(proxy_id: int, request: Request, provider: str = "kitesim",
                          db: Session = Depends(get_db),
                          admin: Admin = Depends(current_admin)):
    proxy = _get_proxy(db, proxy_id)
    try:
        plugin = get_provider(provider)
    except ApiError as exc:
        fail(422, exc.code, exc.message)
    try:
        plugin.probe_proxy(http_proxy(proxy))
        result = {"ok": True}
    except (ProxyConfigError, ApiError) as exc:
        if isinstance(exc, ApiError) and exc.retry_after is not None:
            fail(429, "UPSTREAM_RATE_LIMITED", exc.message,
                 headers={"Retry-After": str(exc.retry_after)})
        result = {"ok": False, "error": exc.message if isinstance(exc, ApiError) else str(exc)}
    _audit(db, request, admin, "proxy_test", proxy_id, {"connection_ok": result["ok"]})
    return {"ok": True, "data": result}
