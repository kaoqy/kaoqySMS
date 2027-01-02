"""账号池 + 选号。"""
from __future__ import annotations

import re
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_admin, no_store, site_write_guard
from ..errors import fail
from ..expiry import shanghai_now
from ..models import (
    Account,
    AccountStatus,
    Admin,
    Number,
    Order,
    OrderStatus,
    Proxy,
    RegisterState,
)
from ..providers import ApiError, get_provider
from ..schemas import (
    AccountAddIn,
    AccountCreate,
    AccountPatch,
    DialRegisterNumberIn,
    DialRegisterStartIn,
    DialVerifyEmailIn,
    DialVerifyNumberIn,
    RegisterIn,
)
from ..security import decrypt, encrypt
from ..services import account_ops
from ..services import register as register_service
from ..services import sync as sync_service
from ..services.phone import format_phone_display
from ..services.proxy_config import ProxyConfigError, http_proxy
from .proxies import ProxyBinding, proxy_summary

router = APIRouter()


def _serialize(a: Account, numbers_count: int = 0) -> dict:
    return {
        "id": a.id, "provider": a.provider or "kitesim", "email": a.email,
        "kitesim_user_id": a.kitesim_user_id, "upstream_user_id": a.kitesim_user_id,
        "status": a.status, "register_state": a.register_state,
        "balance": a.balance, "note": a.note, "last_error": a.last_error,
        "proxy_id": a.proxy_id, "numbers_count": numbers_count,
        "last_login_at": a.last_login_at.isoformat() if a.last_login_at else None,
        "next_keepalive_at": a.next_keepalive_at.isoformat() if a.next_keepalive_at else None,
        "token_updated_at": a.token_updated_at.isoformat() if a.token_updated_at else None,
        "has_token": bool(a.token_enc),
        "has_password": bool(a.password_enc),
        "has_provider_fields": bool(getattr(a, "provider_fields_enc", "")),
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/accounts")
def list_accounts(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                  status: str | None = None, q: str | None = None,
                  has_numbers: bool | None = None, provider: str | None = None,
                  db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    query = db.query(Account)
    if provider:
        _known_provider(provider)
        query = query.filter(Account.provider == provider)
    if status:
        query = query.filter(Account.status == status)
    if q:
        query = query.filter(or_(Account.email.contains(q), Account.note.contains(q)))
    if has_numbers is True:
        query = query.filter(Account.numbers.any())
    elif has_numbers is False:
        query = query.filter(~Account.numbers.any())
    total = query.count()
    rows = (query.order_by(Account.id.desc())
            .offset((page - 1) * size).limit(size).all())
    ids = [row.id for row in rows]
    counts = dict(db.query(Number.account_id, func.count(Number.id))
                  .filter(Number.account_id.in_(ids)).group_by(Number.account_id).all()) if ids else {}
    proxy_ids = {row.proxy_id for row in rows if row.proxy_id is not None}
    proxies = (dict(db.query(Proxy.id, Proxy.name).filter(Proxy.id.in_(proxy_ids)).all())
               if proxy_ids else {})
    items = []
    for row in rows:
        item = _serialize(row, counts.get(row.id, 0))
        item["proxy_name"] = proxies.get(row.proxy_id) if row.proxy_id is not None else None
        items.append(item)
    return {"ok": True, "data": {"items": items, "total": total, "page": page, "size": size}}


def _checked_proxy_id(db: Session, proxy_id: int | None) -> int | None:
    if proxy_id is None:
        return None
    proxy = db.get(Proxy, proxy_id)
    if proxy is None:
        fail(404, "NOT_FOUND", "代理不存在")
    try:
        http_proxy(proxy)
    except ProxyConfigError as exc:
        fail(409, "PROXY_UNAVAILABLE", str(exc))
    return proxy_id


def _known_provider(provider_id: str):
    try:
        return get_provider(provider_id)
    except ApiError as exc:
        fail(422, exc.code, exc.message)


def _plugin_for_add(provider_id: str, capability: str):
    """添加账号前校验插件存在、已启用、支持该模式能力。"""
    try:
        plugin = get_provider(provider_id, require_enabled=True)
        plugin.require(capability)
    except ApiError as exc:
        status = 409 if exc.code == "PROVIDER_DISABLED" else 422
        fail(status, exc.code, exc.message)
    return plugin


def _upstream_fail(exc: ApiError, prefix: str = ""):
    status = {"UNKNOWN_PROVIDER": 422, "PROVIDER_UNSUPPORTED": 422,
              "PROVIDER_DISABLED": 409}.get(str(exc.code), 502)
    fail(status, str(exc.code) if status != 502 else "UPSTREAM_ERROR",
         f"{prefix}{exc.message}")


def _resolve_proxy_ids(db: Session, proxy_mode: str | None,
                       proxy_id: int | None, count: int = 1) -> list[int | None]:
    """代理选择：none 直连 / specified 指定 / random 从启用池随机抽取。

    proxy_mode 省略时保持旧行为（有 proxy_id=specified，无=none）。
    random 时每账号独立抽取；池为空明确报错，不静默直连。
    """
    mode = proxy_mode or ("specified" if proxy_id is not None else "none")
    if mode == "none":
        if proxy_id is not None:
            fail(422, "VALIDATION", "proxy_mode=none 时不能同时传 proxy_id")
        return [None] * count
    if mode == "specified":
        if proxy_id is None:
            fail(422, "VALIDATION", "proxy_mode=specified 时必须传 proxy_id")
        return [_checked_proxy_id(db, proxy_id)] * count
    if proxy_id is not None:
        fail(422, "VALIDATION", "proxy_mode=random 时不能同时传 proxy_id")
    pool = []
    for proxy in db.query(Proxy).filter(Proxy.status == "active").all():
        try:
            http_proxy(proxy)
        except ProxyConfigError:
            continue
        pool.append(proxy.id)
    if not pool:
        fail(422, "PROXY_POOL_EMPTY", "代理池没有可用（启用且配置有效）的代理")
    return [secrets.choice(pool) for _ in range(count)]


def _field_values(fields: dict | None, **top) -> dict:
    """合并插件 fields 与顶层字段（顶层非空优先）。"""
    values = dict(fields or {})
    for key, value in top.items():
        if value not in (None, ""):
            values[key] = value
    return values


def _validated(plugin, mode: str, values: dict) -> dict:
    try:
        return plugin.validate_account_fields(mode, values)
    except ApiError as exc:
        fail(422, str(exc.code), exc.message)


@router.post("/accounts/register")
def register_accounts(body: RegisterIn, request: Request, db: Session = Depends(get_db),
                      admin: Admin = Depends(current_admin)):
    plugin = _plugin_for_add(body.provider, "auto_register")
    cleaned = _validated(plugin, "auto", _field_values(
        body.fields, password=body.password, invite=body.invite,
        country=body.country))
    proxy_ids = _resolve_proxy_ids(db, body.proxy_mode, body.proxy_id, body.count)
    result = register_service.register_batch(
        db, body.count, cleaned.get("password"), cleaned.get("invite") or "",
        cleaned.get("country"), provider=plugin.id, proxy_ids=proxy_ids)
    result["proxy_ids"] = proxy_ids
    audit(db, actor=f"admin:{admin.username}", action="account_register",
          payload={"count": body.count, "ids": result["account_ids"],
                   "provider": plugin.id},
          ip=request.client.host if request.client else None)
    result.pop("password", None)
    return {"ok": True, "data": result}


@router.post("/accounts")
def create_account(body: AccountCreate, request: Request, db: Session = Depends(get_db),
                   admin: Admin = Depends(current_admin)):
    """手动添加账号：直接填已有邮箱 + 密码，可选立即登录拿 token。"""
    plugin = _plugin_for_add(body.provider, "manual_account")
    cleaned = _validated(plugin, "manual", _field_values(
        body.fields, email=body.email, password=body.password,
        note=body.note, country=body.country))
    proxy_id = _resolve_proxy_ids(db, body.proxy_mode, body.proxy_id)[0]
    account, login_result = _create_manual(
        db, plugin, cleaned, try_login=body.try_login, proxy_id=proxy_id)
    audit(db, actor=f"admin:{admin.username}", action="account_create_manual",
          target_type="account", target_id=account.id,
          payload={"email": account.email, "login": login_result["ok"],
                   "provider": plugin.id},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": {"account": _serialize(account), "login": login_result}}


# 平台标准字段有各自的列/语义，不重复存进 provider_fields_enc；
# 其余声明字段（secret 或 extra，如 Dial api_key）加密保存。
_STANDARD_ACCOUNT_FIELDS = {"email", "password", "note"}


def _create_manual(db: Session, plugin, cleaned: dict, *, try_login: bool,
                   proxy_id: int | None):
    email = (cleaned.get("email") or "").strip()
    if db.query(Account).filter(Account.email == email).first():
        fail(409, "CONFLICT", "该邮箱已经添加过了")
    account = Account(email=email, provider=plugin.id,
                      password_enc=encrypt(cleaned.get("password") or ""),
                      status=AccountStatus.need_relogin.value,
                      register_state="none",
                      note=cleaned.get("note") or cleaned.get("country") or None,
                      proxy_id=proxy_id)
    declared = {f.name: f for f in plugin.meta.account_fields}
    extra_fields = {name: value for name, value in cleaned.items()
                    if value and name in declared
                    and (declared[name].secret
                         or name not in _STANDARD_ACCOUNT_FIELDS)}
    if extra_fields:
        account_ops.set_provider_fields(account, extra_fields)
    db.add(account)
    db.commit()

    login_result = {"ok": False, "message": "未尝试登录"}
    if try_login:
        try:
            account_ops.login_account(db, account,
                                      password=cleaned.get("password"))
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

    return account, login_result


@router.post("/accounts/add")
def add_account(body: AccountAddIn, request: Request, db: Session = Depends(get_db),
                admin: Admin = Depends(current_admin)):
    """统一添加账号：provider + mode(auto|manual) + 代理选择（见 AccountAddIn）。"""
    if body.mode == "manual":
        plugin = _plugin_for_add(body.provider, "manual_account")
        cleaned = _validated(plugin, "manual", _field_values(
            body.fields, email=body.email, password=body.password,
            note=body.note, country=body.country))
        proxy_ids = _resolve_proxy_ids(db, body.proxy_mode, body.proxy_id)
        account, login_result = _create_manual(
            db, plugin, cleaned, try_login=body.try_login, proxy_id=proxy_ids[0])
        data = {"mode": "manual", "provider": plugin.id,
                "account_ids": [account.id], "task_id": None,
                "account": _serialize(account), "login": login_result,
                "proxy_ids": proxy_ids}
        target_id = account.id
    else:
        plugin = _plugin_for_add(body.provider, "auto_register")
        cleaned = _validated(plugin, "auto", _field_values(
            body.fields, password=body.password, invite=body.invite,
            country=body.country))
        proxy_ids = _resolve_proxy_ids(db, body.proxy_mode, body.proxy_id, body.count)
        result = register_service.register_batch(
            db, body.count, cleaned.get("password"), cleaned.get("invite") or "",
            cleaned.get("country"), provider=plugin.id, proxy_ids=proxy_ids)
        data = {"mode": "auto", "provider": plugin.id,
                "account_ids": result["account_ids"], "task_id": result["task_id"],
                "account": None, "login": None, "proxy_ids": proxy_ids}
        target_id = None
    audit(db, actor=f"admin:{admin.username}", action="account_add",
          target_type="account", target_id=target_id,
          payload={"mode": body.mode, "provider": plugin.id,
                   "ids": data["account_ids"]},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": data}


# ---------------------------------------------------------------- Dial guided 注册
# 管理员逐步推进：start(邮箱) -> verify-email -> register-number(手机号)
# -> verify-number。pending 状态存 register_state 的 dial_* 值，
# registrationId/verificationId/api_key/coupon 加密存 provider_fields_enc。
# 审计只记邮箱与状态，绝不记录 code/key/coupon。
_DIAL_PENDING_STATES = {
    RegisterState.dial_pending_coupon.value,
    RegisterState.dial_awaiting_email_code.value,
    RegisterState.dial_awaiting_phone.value,
    RegisterState.dial_awaiting_sms_code.value,
}


def _dial_plugin_or_fail(*, require_enabled: bool = False):
    try:
        return get_provider("dial", require_enabled=require_enabled)
    except ApiError as exc:
        status = 409 if exc.code == "PROVIDER_DISABLED" else 422
        fail(status, exc.code, exc.message)


def _dial_pending_account(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    if (account.provider or "kitesim") != "dial":
        fail(422, "VALIDATION", "该账号不是 Dial 账号")
    if account.register_state not in _DIAL_PENDING_STATES:
        fail(409, "CONFLICT", "该 Dial 账号不在 guided 注册流程中（可能已完成注册）")
    return account


def _dial_guided_payload(account: Account, outcome: dict) -> dict:
    return {
        "account": _serialize(account),
        "account_id": account.id,
        "provider": "dial",
        "register_state": account.register_state,
        "next_step": outcome.get("next_step"),
        "message": outcome.get("message"),
        "sync": outcome.get("sync"),
        "sync_error": outcome.get("sync_error"),
    }


def _dial_upstream_fail(exc: ApiError):
    status = {401: 502, 402: 402, 403: 403, 409: 409, 429: 429}.get(
        exc.code if isinstance(exc.code, int) else -1)
    if status is None:
        status = 422 if exc.category == "validation" else 502
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
    fail(status, str(exc.code), exc.message, headers=headers)


@router.post("/accounts/dial/register/start")
def dial_register_start(body: DialRegisterStartIn, request: Request,
                        db: Session = Depends(get_db),
                        admin: Admin = Depends(current_admin)):
    """guided 第一步：提交邮箱（可选 coupon）触发 Dial 发邮箱验证码。

    上游注册暂停（403 需 coupon）时账号留在 dial_pending_coupon 并返回
    明确提示，不绕过；同一 pending 邮箱可重复调用 start 续跑/补 coupon。
    """
    from ..providers.dial import provider as dial_provider

    _dial_plugin_or_fail(require_enabled=True)
    email = body.email.strip()
    if "@" not in email:
        fail(422, "VALIDATION", "邮箱格式不正确")
    account = db.query(Account).filter(Account.email == email).first()
    if account is not None and not (
            (account.provider or "") == "dial"
            and account.register_state in _DIAL_PENDING_STATES):
        fail(409, "CONFLICT",
             "该邮箱已经添加过了（邮箱全局唯一）；如为 Dial pending 注册可继续推进，"
             "否则请换邮箱或先删除旧账号")
    if account is None:
        account = Account(email=email, provider="dial", password_enc="",
                          status=AccountStatus.need_relogin.value,
                          register_state=RegisterState.dial_pending_coupon.value)
        db.add(account)
        db.commit()
    if body.coupon:
        account_ops.update_provider_fields(account, coupon=body.coupon)
        db.commit()
    fields = account_ops.provider_fields(account)
    client = dial_provider.guided_client(account)
    try:
        result = client.signup(email, coupon=body.coupon or fields.get("coupon"))
    except ApiError as exc:
        account.last_error = exc.message
        if str(exc.code) == "403":
            account.register_state = RegisterState.dial_pending_coupon.value
            db.commit()
            audit(db, actor=f"admin:{admin.username}",
                  action="dial_register_start", target_type="account",
                  target_id=account.id,
                  payload={"email": email, "state": account.register_state,
                           "paused": True},
                  ip=request.client.host if request.client else None)
            return {"ok": True, "data": _dial_guided_payload(account, {
                "next_step": "coupon",
                "message": ("Dial 当前暂停新注册（需 coupon）：账号已保留为 "
                            "pending，拿到 coupon 后用同一邮箱再次调用 start；"
                            f"上游提示：{exc.message}"),
            })}
        db.commit()
        _dial_upstream_fail(exc)
    if result.get("api_key") and result.get("phone_verified"):
        outcome = dial_provider.apply_auth_result(db, account, result)
    else:
        updates = {}
        if result.get("verification_id"):
            updates["verification_id"] = result["verification_id"]
        if result.get("registration_id"):
            updates["registration_id"] = result["registration_id"]
        if result.get("api_key"):
            updates["api_key"] = result["api_key"]
        if updates:
            account_ops.update_provider_fields(account, **updates)
        account.register_state = \
            RegisterState.dial_awaiting_email_code.value
        account.last_error = None
        db.commit()
        outcome = {"next_step": "verify_email",
                   "message": "验证码已发送到邮箱，请输入邮箱验证码"}
    audit(db, actor=f"admin:{admin.username}", action="dial_register_start",
          target_type="account", target_id=account.id,
          payload={"email": email, "state": account.register_state},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _dial_guided_payload(account, outcome)}


@router.post("/accounts/dial/register/verify-email")
def dial_register_verify_email(body: DialVerifyEmailIn, request: Request,
                               db: Session = Depends(get_db),
                               admin: Admin = Depends(current_admin)):
    """guided 第二步：邮箱验证码。拿到 key 且手机号已验证则直接激活+同步，
    否则进入 dial_awaiting_phone 等待绑定手机号。"""
    from ..providers.dial import provider as dial_provider

    _dial_plugin_or_fail()
    account = _dial_pending_account(db, body.account_id)
    fields = account_ops.provider_fields(account)
    client = dial_provider.guided_client(account)
    try:
        result = client.verify_email(account.email, body.code.strip(),
                                     fields.get("verification_id"))
    except ApiError as exc:
        account.last_error = exc.message
        db.commit()
        _dial_upstream_fail(exc)
    outcome = dial_provider.apply_auth_result(db, account, result)
    audit(db, actor=f"admin:{admin.username}",
          action="dial_register_verify_email", target_type="account",
          target_id=account.id, payload={"state": account.register_state},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _dial_guided_payload(account, outcome)}


@router.post("/accounts/dial/register/register-number")
def dial_register_number(body: DialRegisterNumberIn, request: Request,
                         db: Session = Depends(get_db),
                         admin: Admin = Depends(current_admin)):
    """guided 第三步：绑定手机号，Dial 向该号发短信验证码。
    每账号一手机号、同号不能绑多个账号（上游校验，错误透传）。"""
    from ..providers.dial import provider as dial_provider

    _dial_plugin_or_fail()
    account = _dial_pending_account(db, body.account_id)
    fields = account_ops.provider_fields(account)
    client = dial_provider.guided_client(account)
    try:
        result = client.register_number(body.phone_number.strip(),
                                        fields.get("registration_id"))
    except ApiError as exc:
        account.last_error = exc.message
        db.commit()
        _dial_upstream_fail(exc)
    updates = {"pending_phone": body.phone_number.strip()}
    if result.get("registration_id"):
        updates["registration_id"] = result["registration_id"]
    if result.get("api_key"):
        updates["api_key"] = result["api_key"]
    account_ops.update_provider_fields(account, **updates)
    account.register_state = RegisterState.dial_awaiting_sms_code.value
    account.last_error = None
    db.commit()
    audit(db, actor=f"admin:{admin.username}",
          action="dial_register_number", target_type="account",
          target_id=account.id, payload={"state": account.register_state},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _dial_guided_payload(account, {
        "next_step": "verify_number",
        "message": "短信验证码已发送到绑定手机号，请输入短信验证码"})}


@router.post("/accounts/dial/register/verify-number")
def dial_register_verify_number(body: DialVerifyNumberIn, request: Request,
                                db: Session = Depends(get_db),
                                admin: Admin = Depends(current_admin)):
    """guided 第四步：短信验证码。成功保存 API Key、激活并同步号码/余额。"""
    from ..providers.dial import provider as dial_provider

    _dial_plugin_or_fail()
    account = _dial_pending_account(db, body.account_id)
    fields = account_ops.provider_fields(account)
    client = dial_provider.guided_client(account)
    try:
        result = client.verify_number(body.code.strip(),
                                      fields.get("registration_id"),
                                      fields.get("pending_phone"))
    except ApiError as exc:
        account.last_error = exc.message
        db.commit()
        _dial_upstream_fail(exc)
    api_key = result.get("api_key") or fields.get("api_key")
    if not api_key:
        fail(502, "UPSTREAM_ERROR",
             "Dial 未返回 API Key，账号保持 pending，请稍后重试或手动填写 key")
    outcome = dial_provider.activate_account(
        db, account, api_key, balance=result.get("balance"))
    audit(db, actor=f"admin:{admin.username}",
          action="dial_register_verify_number", target_type="account",
          target_id=account.id, payload={"state": account.register_state},
          ip=request.client.host if request.client else None)
    return {"ok": True, "data": _dial_guided_payload(account, {
        "next_step": "done",
        "message": "Dial 注册完成，账号已激活并同步号码", **outcome})}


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
    numbers = db.query(Number).filter(Number.account_id == account_id).all()
    data = _serialize(account, len(numbers))
    now = shanghai_now()
    data["numbers"] = [{"id": n.id, "provider": n.provider or "kitesim",
                        "phone_display": n.phone_display,
                        "status": n.effective_status(now), "is_public": n.is_public,
                        **n.validity(now)} for n in numbers]
    return {"ok": True, "data": data}


def _account_for_proxy(db: Session, account_id: int) -> Account:
    if not 1 <= account_id <= 2**63 - 1:
        fail(404, "NOT_FOUND", "账号不存在")
    account = db.get(Account, account_id)
    if account is None:
        fail(404, "NOT_FOUND", "账号不存在")
    return account


@router.get("/accounts/{account_id}/proxy", dependencies=[Depends(no_store)])
def get_account_proxy(account_id: int, db: Session = Depends(get_db),
                      _: Admin = Depends(current_admin)):
    account = _account_for_proxy(db, account_id)
    proxy = db.get(Proxy, account.proxy_id) if account.proxy_id is not None else None
    return {"ok": True, "data": {"proxy_id": account.proxy_id,
                                  "proxy": proxy_summary(proxy) if proxy is not None else None}}


@router.patch("/accounts/{account_id}/proxy", dependencies=[Depends(no_store), Depends(site_write_guard)])
def patch_account_proxy(account_id: int, body: ProxyBinding, request: Request,
                        db: Session = Depends(get_db), admin: Admin = Depends(current_admin)):
    account = _account_for_proxy(db, account_id)
    proxy = None
    if body.proxy_id is not None:
        proxy = db.get(Proxy, body.proxy_id)
        if proxy is None:
            fail(404, "NOT_FOUND", "代理不存在")
        try:
            http_proxy(proxy)
        except ProxyConfigError as exc:
            fail(409, "PROXY_UNAVAILABLE", str(exc))
    account.proxy_id = body.proxy_id
    try:
        audit(db, actor=f"admin:{admin.username}", action="account_proxy_bind",
              target_type="account", target_id=account_id, payload={"proxy_id": body.proxy_id},
              ip=request.client.host if request.client else None)
    except IntegrityError:
        db.rollback()
        fail(409, "PROXY_UNAVAILABLE", "绑定失败，账号或代理已变更，请刷新后重试")
    except SQLAlchemyError:
        db.rollback()
        fail(500, "PROXY_STORAGE_ERROR", "无法保存账号代理绑定")
    return {"ok": True, "data": {"proxy_id": account.proxy_id,
                                  "proxy": proxy_summary(proxy) if proxy is not None else None}}


@router.post("/accounts/{account_id}/sync-numbers")
def sync_numbers(account_id: int, request: Request, db: Session = Depends(get_db),
                 admin: Admin = Depends(current_admin)):
    """把该账号在上游已存在的号码订单同步进本地（手动添加的账号必须点这个/自动跑）。"""
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    try:
        result = sync_service.sync_account_numbers(db, account)
    except ApiError as exc:
        _upstream_fail(exc, "同步失败：")
    except RuntimeError as exc:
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
        if isinstance(exc, ApiError):
            _upstream_fail(exc, "登录失败：")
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
    try:
        info = account_ops.touch_user_info(db, account)
    except ApiError as exc:
        _upstream_fail(exc)
    if info is None:
        account.status = AccountStatus.need_relogin.value
        db.commit()
        return {"ok": True, "data": {"valid": False, "message": "token 已失效，请重新登录"}}
    return {"ok": True, "data": {"valid": True,
                                 "provider": account.provider or "kitesim",
                                 "balance": info.get("balance"), "user": {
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


# ---------------------------------------------------------------- 选号（多国）
_MAX_COUNTRIES = 4
_COUNTRY_CODE = re.compile(r"^[A-Z]{2}$")
# 同一账号的并发请求在 401 重登时串行化，避免重复登录互相顶掉 token。
# 账号池规模小，锁表按账号 id 增长可接受。
_relogin_locks: dict[int, threading.Lock] = {}
_relogin_locks_guard = threading.Lock()


def _relogin_lock(account_id: int) -> threading.Lock:
    with _relogin_locks_guard:
        return _relogin_locks.setdefault(account_id, threading.Lock())


def _parse_country_codes(country: str | None,
                         countries: list[str] | None) -> list[str]:
    """规范化国家码：逗号分隔、大写、去重（保序）、2 字母、最多 4 个。

    ``countries=CA,US`` 与旧 ``country=CA`` / ``country=CA,US`` 都支持；
    两者同时给出时合并（countries 在前）。都不给时默认 CA（旧行为）。
    """
    raw_parts: list[str] = []
    for value in countries or []:
        raw_parts.extend(value.split(","))
    if country is not None:
        raw_parts.extend(country.split(","))
    if not raw_parts:
        return ["CA"]
    codes: list[str] = []
    for part in raw_parts:
        code = part.strip().upper()
        if not _COUNTRY_CODE.match(code):
            fail(422, "VALIDATION",
                 f"国家码不合法：{part.strip()[:16]!r}（须为 2 个字母，如 CA、US）")
        if code not in codes:
            codes.append(code)
    if len(codes) > _MAX_COUNTRIES:
        fail(422, "VALIDATION", f"一次最多查询 {_MAX_COUNTRIES} 个国家")
    return codes


def _fetch_country(plugin, kite, code: str) -> dict:
    """单国拉取：号码 + 该国套餐（取首号套餐复用，省 N-1 次上游调用）。

    随机分配国（US/AU）上游 ``getPhoneNumber`` 不返回候选，而是抛
    「将为用户随机分配号码」提示（实测）：这不是失败，记
    ``random_notice`` 并改用空号码查套餐合成随机项；套餐非 401 失败
    或为空时仍合成随机项（packages=[]、buy_price=None）。无候选列表
    时同样用空号码查套餐。选号国（CA）出现随机分配文案仍是真失败。
    套餐非 401 失败时降级为空套餐（旧行为）；401（号码或套餐）收进
    error，由调用方统一重登一次后重试该国。任何单国失败都收进
    error，不拖垮其他国家。
    """
    is_random = plugin.assignment_for_country(code) == "random"
    try:
        rows: list[dict] = []
        random_notice = False
        try:
            rows = plugin.available_numbers(kite, code) or []
        except ApiError as exc:
            if not (is_random and str(exc.code) != "401"
                    and plugin.is_random_assignment_notice(exc)):
                raise
            random_notice = True  # 上游随机分配信号，不是拉取失败
        packages: list[dict] = []
        if rows or is_random:
            # 随机国首个候选只作套餐查询占位，绝不回给前端；无候选
            # （含随机分配提示）时用空号码查套餐。
            probe_phone = str(rows[0]["phone_number"]) if rows else ""
            try:
                packages = plugin.packages(kite, code, probe_phone) or []
            except ApiError as exc:
                if str(exc.code) == "401":
                    raise
                packages = []
        return {"country_code": code, "rows": rows, "packages": packages,
                "random_notice": random_notice, "error": None}
    except ApiError as exc:
        return {"country_code": code, "rows": [], "packages": [],
                "random_notice": False, "error": exc}
    except Exception as exc:  # 单国意外错误也只算该国失败
        return {"country_code": code, "rows": [], "packages": [],
                "random_notice": False,
                "error": ApiError("UPSTREAM_ERROR", str(exc) or type(exc).__name__)}


def _fetch_countries(plugin, kite, codes: list[str]) -> dict[str, dict]:
    """有界线程池并行查多国；结果按国家码索引，调用方按请求顺序组装。"""
    if len(codes) == 1:
        result = _fetch_country(plugin, kite, codes[0])
        return {codes[0]: result}
    with ThreadPoolExecutor(max_workers=min(len(codes), _MAX_COUNTRIES),
                            thread_name_prefix="available-numbers") as pool:
        futures = {code: pool.submit(_fetch_country, plugin, kite, code)
                   for code in codes}
        return {code: future.result() for code, future in futures.items()}


def _relogin_once(db: Session, account: Account, token_snapshot: str) -> None:
    """串行化重登：并发请求中若已有别人刷新了 token，就不再重复登录。"""
    with _relogin_lock(account.id):
        try:
            db.refresh(account)
        except Exception:
            pass
        if (account.token_enc or "") != (token_snapshot or ""):
            return  # 并发请求已重登过，直接用新 token 重试
        account_ops.login_account(db, account)


@router.get("/accounts/{account_id}/available-numbers")
def available_numbers(account_id: int, country: str | None = None,
                      countries: list[str] | None = Query(default=None),
                      limit: int = Query(30, ge=1, le=60),
                      db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    """拉一批待选号码。每次真打上游（号码池是共享的，必须实时）。

    支持多国：``?countries=CA,US,AU``（或旧参数 ``?country=CA,US`` /
    ``?country=CA``）。``limit`` 是**每国**上限（保持旧单国行为）。
    CA 等选号国返回具体号码（``assignment="selected"``）；US/AU 上游
    随机分配，不暴露候选号码，每国至多 1 个随机项
    （``phone_number=""``、``phone_display="随机分配"``、
    ``assignment="random"``）。上游对 US/AU 抛「将为用户随机分配
    号码」提示时不算失败：用空号码查套餐填充随机项，套餐查不到
    （非 401 失败/为空）时仍给随机项，此时 ``packages=[]``、
    ``buy_price=None``（价格未知，绝不编造 0）。随机项 ``buy_price``
    优先候选价、其次最低套餐价，都未知时为 ``None``。
    ``countries[]`` 每项带 ``assignment`` 与 ``available_count``
    （上游候选数，随机提示时为 0），``count`` 为返回 items 数。
    单国失败返回 partial（该国 error 非空、其余正常）；全部失败才 502。
    401 时只重登一次并重试失败国家。
    """
    account = db.get(Account, account_id)
    if not account:
        fail(404, "NOT_FOUND", "账号不存在")
    codes = _parse_country_codes(country, countries)
    token_snapshot = account.token_enc or ""
    try:
        plugin = get_provider(account.provider or "kitesim", require_enabled=True)
        plugin.require("available_numbers")
    except ApiError as exc:
        _upstream_fail(exc, "拉取号码失败：")
    try:
        kite = account_ops.get_client(account)
    except ApiError as exc:
        _upstream_fail(exc, "拉取号码失败：")

    results = _fetch_countries(plugin, kite, codes)
    unauthorized = [code for code in codes
                    if results[code]["error"] is not None
                    and str(results[code]["error"].code) == "401"]
    if unauthorized:
        try:
            _relogin_once(db, account, token_snapshot)
            kite = account_ops.get_client(account)
        except (ApiError, RuntimeError) as exc:
            message = exc.message if isinstance(exc, ApiError) else str(exc)
            for code in unauthorized:
                results[code]["error"] = ApiError(
                    "401", f"token 已失效且重新登录失败：{message}")
        else:
            # 只重试 401 失败的国家，已成功的国家不重复打上游。
            results.update(_fetch_countries(plugin, kite, unauthorized))

    if all(results[code]["error"] is not None for code in codes):
        detail = "；".join(
            f"{code}: {results[code]['error'].message}" for code in codes)
        fail(502, "UPSTREAM_ERROR", f"拉取号码失败：{detail}")

    bought = {str(o.package_id) for o in db.query(Order)
              .filter(Order.account_id == account_id,
                      Order.status.in_([OrderStatus.paid.value,
                                        OrderStatus.pending.value])).all()}
    trial_package_id = plugin.recommended_package_id()
    kinds = {1: "月", 2: "季", 3: "半年"}

    def _price(value) -> float:
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    def _price_or_none(value) -> float | None:
        if value is None or value == "":
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    items: list[dict] = []
    countries_meta: list[dict] = []
    for code in codes:  # 按请求顺序分组，不按完成顺序
        result = results[code]
        assignment = plugin.assignment_for_country(code)
        pkgs = [{
            "id": str(p.get("id")),
            "buy_price": _price(p.get("buy_price")),
            "duration_type": p.get("duration_type"),
            "duration_value": p.get("duration_value"),
            "label": p.get("label") or
                     f"{kinds.get(p.get('duration_type'), '?')}×{p.get('duration_value')}",
            "recommended": str(p.get("id")) == trial_package_id,
            "already_bought": str(p.get("id")) in bought,
        } for p in result["packages"] if isinstance(p, dict)]
        country_items = []
        if assignment == "random":
            # US/AU 上游随机分配：候选号码只作内部占位，绝不暴露。
            # 有候选、无候选但空号查到套餐、或上游抛随机分配提示时，
            # 给至多 1 个随机项；提示时套餐查不到也给（价格未知 None）。
            if result["error"] is None and (
                    result["rows"] or pkgs or result.get("random_notice")):
                buy_price = (_price_or_none(result["rows"][0].get("buy_price"))
                             if result["rows"] else None)
                if buy_price is None:
                    pkg_prices = [price for price in (
                        _price_or_none(p.get("buy_price"))
                        for p in result["packages"] if isinstance(p, dict))
                        if price is not None]
                    buy_price = min(pkg_prices) if pkg_prices else None
                country_items.append({
                    "provider": plugin.id,
                    "phone_number": "",
                    "phone_display": "随机分配",
                    "assignment": "random",
                    "buy_price": buy_price,
                    "country_code": code,
                    "packages": pkgs,
                })
        else:
            for row in result["rows"][:limit]:  # limit 为每国上限
                phone = str(row.get("phone_number"))
                country_items.append({
                    "provider": plugin.id,
                    "phone_number": row.get("phone_number"),
                    "phone_display": format_phone_display(phone, code),
                    "assignment": "selected",
                    "buy_price": _price(row.get("buy_price")),
                    "country_code": code,
                    "packages": pkgs,
                    # Dial 等已同步认领型上游的附加信息（其余插件为 None）。
                    "upstream_id": row.get("upstream_id"),
                    "number_id": row.get("number_id"),
                    "expire_at": row.get("expire_at"),
                })
        items.extend(country_items)
        error = result["error"]
        countries_meta.append({
            "country_code": code,
            "assignment": assignment,
            "available_count": len(result["rows"]),
            "count": len(country_items),
            "error": error.message if error is not None else None,
        })

    now = account_ops.utcnow()
    hint = None
    if not items:
        for code in codes:
            hint = plugin.empty_numbers_hint(code)
            if hint:
                break
    return {"ok": True, "data": {
        "provider": plugin.id,
        # 无号码时 batch_id 为 None（旧单国空结果行为保持不变）
        "batch_id": f"b_{now.strftime('%H%M%S')}" if items else None,
        "fetched_at": now.isoformat(),
        "countries": countries_meta,
        "hint": hint,
        "items": items}}


@router.get("/number-packages")
def number_packages(country: str = "CA", phone: str = "", provider: str = "kitesim",
                    db: Session = Depends(get_db), _: Admin = Depends(current_admin)):
    if not phone:
        fail(422, "VALIDATION", "需要 phone 参数")
    plugin = _known_provider(provider)
    account = (db.query(Account).filter(Account.provider == plugin.id).first()
               or Account(email="x", provider=plugin.id))
    try:
        kite = account_ops.get_client(account)
        return {"ok": True, "data": plugin.packages(kite, country, phone)}
    except ApiError as exc:
        _upstream_fail(exc)
