"""账号池 + 选号。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_admin
from ..errors import fail
from ..expiry import shanghai_now
from ..models import Account, AccountStatus, Admin, Number, Order, OrderStatus
from ..schemas import AccountCreate, AccountPatch, RegisterIn
from ..security import decrypt, encrypt
from ..services import account_ops, settings_store
from ..services import register as register_service
from ..services import sync as sync_service
from ..services.kitesim import ApiError

router = APIRouter()


def _serialize(a: Account) -> dict:
    return {
        "id": a.id, "email": a.email, "kitesim_user_id": a.kitesim_user_id,
        "status": a.status, "register_state": a.register_state,
        "balance": a.balance, "note": a.note, "last_error": a.last_error,
        "last_login_at": a.last_login_at.isoformat() if a.last_login_at else None,
        "next_keepalive_at": a.next_keepalive_at.isoformat() if a.next_keepalive_at else None,
        "token_updated_at": a.token_updated_at.isoformat() if a.token_updated_at else None,
        "has_token": bool(a.token_enc),
        "has_password": bool(a.password_enc),
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/accounts")
def list_accounts(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                  status: str | None = None, q: str | None = None,
                  db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    query = db.query(Account)
    if status:
        query = query.filter(Account.status == status)
    if q:
        query = query.filter(or_(Account.email.contains(q), Account.note.contains(q)))
    total = query.count()
    rows = (query.order_by(Account.id.desc())
            .offset((page - 1) * size).limit(size).all())
    return {"ok": True, "data": {"items": [_serialize(a) for a in rows],
                                 "total": total, "page": page, "size": size}}


@router.post("/accounts/register")
def register_accounts(body: RegisterIn, request: Request, db: Session = Depends(get_db),
                      admin: Admin = Depends(current_admin)):
    result = register_service.register_batch(db, body.count, body.password, body.invite,
                                             body.country)
    audit(db, actor=f"admin:{admin.username}", action="account_register",
          payload={"count": body.count, "ids": result["account_ids"]},
          ip=request.client.host if request.client else None)
    result.pop("password", None)
    return {"ok": True, "data": result}


@router.post("/accounts")
def create_account(body: AccountCreate, request: Request, db: Session = Depends(get_db),
                   admin: Admin = Depends(current_admin)):
    """手动添加账号：直接填已有邮箱 + 密码，可选立即登录拿 token。"""
    email = (body.email or "").strip()
    if "@" not in email:
        fail(422, "VALIDATION", "邮箱格式不正确")
    if db.query(Account).filter(Account.email == email).first():
        fail(409, "CONFLICT", "该邮箱已经添加过了")

    account = Account(email=email, password_enc=encrypt(body.password),
                      status=AccountStatus.need_relogin.value,
                      register_state="none",
                      note=body.note or body.country or None)
    db.add(account)
    db.commit()

    login_result = {"ok": False, "message": "未尝试登录"}
    if body.try_login:
        try:
            account_ops.login_account(db, account, password=body.password)
            login_result = {"ok": True, "message": "登录成功，token 已保存"}
            try:
                synced = sync_service.sync_account_numbers(db, account)
                login_result["message"] += (
                    f"；已同步号码 {synced['total']} 条"
                    f"（新增 {synced['imported']} / 更新 {synced['updated']}）")
            except (ApiError, RuntimeError) as exc:
                login_result["message"] += f"；但同步号码失败：{exc}"
        except (ApiError, RuntimeError) as exc:
            account.status = AccountStatus.need_relogin.value
            account.last_error = str(exc)
            db.commit()
            login_result = {"ok": False, "message": f"已添加，但登录失败：{exc}"}

    audit(db, actor=f"admin:{admin.username}", action="account_create_manual",
          target_type="account", target_id=account.id,
          payload={"email": email, "login": login_result["ok"]},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"account": _serialize(account), "login": login_result}}


@router.get("/accounts/{account_id}/password")
def reveal_password(account_id: int, request: Request, db: Session = Depends(get_db),
                    admin: Admin = Depends(current_admin)):
    """查看账号密码（明文，仅管理员；每次调用都记审计）。"""
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    password = decrypt(account.password_enc)
    if not password:
        fail(404, "NOT_FOUND", "该账号没有保存密码（可能只存了 token）")
    audit(db, actor=f"admin:{admin.username}", action="account_password_view",
          target_type="account", target_id=account_id,
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"email": account.email, "password": password}}


@router.get("/accounts/{account_id}")
def get_account(account_id: int, db: Session = Depends(get_db),
                _: Admin = Depends(current_admin)):
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    data = _serialize(account)
    numbers = db.query(Number).filter(Number.account_id == account_id).all()
    now = shanghai_now()
    data["numbers"] = [{"id": n.id, "phone_display": n.phone_display,
                        "status": n.effective_status(now), "is_public": n.is_public,
                        **n.validity(now)} for n in numbers]
    return {"ok": True, "data": data}


@router.post("/accounts/{account_id}/sync-numbers")
def sync_numbers(account_id: int, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    """把该账号在上游已存在的号码订单同步进本地（手动添加的账号必须点这个/自动跑）。"""
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    try:
        result = sync_service.sync_account_numbers(db, account)
    except (ApiError, RuntimeError) as exc:
        fail(502, "UPSTREAM_ERROR", f"同步失败：{exc}")
    audit(db, actor=f"admin:{admin.username}", action="account_sync_numbers",
          target_type="account", target_id=account_id, payload=result,
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": result}


@router.post("/accounts/{account_id}/relogin")
def relogin(account_id: int, request: Request, db: Session = Depends(get_db),
            admin: Admin = Depends(current_admin)):
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    try:
        account_ops.login_account(db, account)
        try:
            sync_service.sync_account_numbers(db, account)
        except (ApiError, RuntimeError):
            pass
    except (ApiError, RuntimeError) as exc:
        account.last_error = str(exc)
        db.commit()
        fail(502, "UPSTREAM_ERROR", f"登录失败：{exc}")
    audit(db, actor=f"admin:{admin.username}", action="account_relogin",
          target_type="account", target_id=account_id,
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _serialize(account)}


@router.post("/accounts/{account_id}/verify")
def verify_account(account_id: int, db: Session = Depends(get_db),
                   _: Admin = Depends(current_admin)):
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    info = account_ops.touch_user_info(db, account)
    if info is None:
        account.status = AccountStatus.need_relogin.value
        db.commit()
        return {"ok": True, "data": {"valid": False, "message": "token 已失效，请重新登录"}}
    return {"ok": True, "data": {"valid": True, "user": {
        "id": info.get("id"), "passport": info.get("passport"),
        "balance": info.get("balance")}}}


@router.patch("/accounts/{account_id}")
def patch_account(account_id: int, body: AccountPatch,
                  db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    if body.status:
        if body.status not in {s.value for s in AccountStatus}:
            fail(422, "VALIDATION", "status 不合法")
        account.status = body.status
    if body.note is not None:
        account.note = body.note
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="account_patch",
          target_type="account", target_id=account_id, payload=body.model_dump())
    return {"ok": True, "data": _serialize(account)}


@router.delete("/accounts/{account_id}")
def delete_account(account_id: int, force: bool = False, db: Session = Depends(get_db),
                   admin: Admin = Depends(current_admin)):
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    active = (db.query(Number)
              .filter(Number.account_id == account_id,
                      Number.status == "active").count())
    if active and not force:
        fail(409, "CONFLICT", "该账号还有生效中的号码，加 ?force=1 强制删除")
    db.delete(account)
    db.commit()
    audit(db, actor=f"admin:{admin.username}", action="account_delete",
          target_type="account", target_id=account_id)
    return {"ok": True, "data": {"deleted": account_id}}


@router.get("/accounts/{account_id}/available-numbers")
def available_numbers(account_id: int, country: str = "CA",
                      limit: int = Query(30, ge=1, le=60),
                      db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    """拉一批待选号码。每次真打上游（号码池是共享的，必须实时）。"""
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")

    kite = account_ops.get_client(account)
    try:
        raw = kite.available_numbers(country)
    except ApiError as exc:
        if str(exc.code) == "401":
            account_ops.login_account(db, account)
            kite = account_ops.get_client(account)
            raw = kite.available_numbers(country)
        else:
            fail(502, "UPSTREAM_ERROR", f"拉取号码失败：{exc.message}")

    if not raw:
        return {"ok": True, "data": {"items": [], "batch_id": None,
                                     "fetched_at": account_ops.utcnow().isoformat()}}

    # 同一国家的套餐对每个号码都一样，取第一个号码的套餐复用（省 N-1 次上游调用）
    packages: list[dict] = []
    try:
        packages = kite.number_packages(country, raw[0]["phoneNumber"])
    except ApiError:
        packages = []

    bought = {str(o.package_id) for o in db.query(Order)
              .filter(Order.account_id == account_id,
                      Order.status.in_([OrderStatus.paid.value,
                                        OrderStatus.pending.value])).all()}

    kinds = {1: "月", 2: "季", 3: "半年"}
    items = []
    for row in raw[:limit]:
        pkgs = []
        for p in packages:
            pid = str(p.get("id"))
            pkgs.append({
                "id": pid,
                "buy_price": float(p.get("buyPrice") or 0),
                "duration_type": p.get("durationType"),
                "duration_value": p.get("durationValue"),
                "label": f"{kinds.get(p.get('durationType'), '?')}×{p.get('durationValue')}",
                "recommended": pid == str(settings_store.get(
                    "kitesim_trial_package_id", "")),
                "already_bought": pid in bought,
            })
        items.append({
            "phone_number": row.get("phoneNumber"),
            "phone_display": f"+{str(row.get('phoneNumber'))[0]} "
                             f"{str(row.get('phoneNumber'))[1:]}",
            "buy_price": float(row.get("buyPrice") or 0),
            "packages": pkgs,
        })
    return {"ok": True, "data": {
        "batch_id": f"b_{account_ops.utcnow().strftime('%H%M%S')}",
        "fetched_at": account_ops.utcnow().isoformat(),
        "items": items}}


@router.get("/number-packages")
def number_packages(country: str = "CA", phone: str = "",
                    db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    if not phone:
        fail(422, "VALIDATION", "需要 phone 参数")
    kite = account_ops.get_client(db.query(Account).first() or Account(email="x"))
    try:
        return {"ok": True, "data": kite.number_packages(country, phone)}
    except ApiError as exc:
        fail(502, "UPSTREAM_ERROR", exc.message)
