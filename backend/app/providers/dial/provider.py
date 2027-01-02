"""Dial 内置插件：元信息/表单 + 登录校验 + 号码同步 + guided 注册编排。

两种接入方式：
* 手动 API Key：管理员填邮箱 + sk_live_ key，平台用 account/billing
  校验后同步号码（每账号一号）；
* guided pending 注册：管理员逐步推进 signup → 邮箱验证码 →
  绑定手机号 → 短信验证码，状态存 Account.register_state 的 dial_*
  值，registrationId/verificationId/api_key 加密存 provider_fields_enc。
  上游注册暂停（403，需 coupon）时账号留在 pending，不绕过风控。
"""
from __future__ import annotations

import logging

from ...expiry import expiry_iso, parse_upstream_time, shanghai_now, storage_time
from ...models import AccountStatus, Number, NumberStatus, RegisterState, nanoid
from ...security import encrypt
from ...services import account_ops
from ...services.phone import format_phone_display
from ..base import AccountField, ApiError, ClientContext, Provider, ProviderMeta
from .client import (
    MONTHLY_PRICE,
    SEND_QUOTA_PER_ACCOUNT,
    DialClient,
    estimate_expire_at,
)

log = logging.getLogger("kaoqysms.providers.dial")

__all__ = ["DialProvider", "activate_account", "apply_auth_result",
           "estimate_expire_at", "guided_client"]

_READY_STATUSES = {None, "", "ready", "active", "verified", "provisioned",
                   "completed", "complete", "enabled"}


class DialProvider(Provider):
    meta = ProviderMeta(
        id="dial",
        name="Dial",
        description="Dial (getdial.ai) 美国虚拟号：每账号一号，$1.50/月余额扣费，可收发短信",
        version="1",
        countries=({"code": "US", "name": "美国", "assignment": "selected"},),
        capabilities=(
            "manual_account", "available_numbers", "packages", "buy",
            "renew", "payment", "sms_poll", "sms_send", "keepalive",
            "balance", "sync_numbers",
        ),
        modes=("manual",),
        account_fields=(
            AccountField("email", "邮箱", type="email", modes=("manual",),
                         required_modes=("manual",),
                         placeholder="name@example.com",
                         help="Dial 账号邮箱"),
            AccountField("api_key", "API Key", type="password", secret=True,
                         modes=("manual",), required_modes=("manual",),
                         placeholder="sk_live_...",
                         help="Dial 控制台创建的 API Key（加密保存）"),
            AccountField("note", "备注", modes=("manual",)),
        ),
    )
    password_required_for_login = False

    def create_client(self, context: ClientContext) -> DialClient:
        return DialClient(token=context.token, proxy=context.proxy,
                          account_id=context.account_id, fields=context.fields)

    def validate_account_fields(self, mode: str, values: dict) -> dict:
        cleaned = super().validate_account_fields(mode, values)
        if "@" not in str(cleaned.get("email") or ""):
            raise ApiError("VALIDATION", "邮箱格式不正确")
        api_key = str(cleaned.get("api_key") or "")
        if api_key and not api_key.startswith("sk_"):
            raise ApiError("VALIDATION", "API Key 格式不正确（应为 sk_live_ 开头）")
        return cleaned

    def error_hint(self, exc: ApiError) -> str | None:
        code = str(exc.code)
        if code == "401":
            return "Dial API Key 无效或已撤销，请在 Dial 控制台确认后重新填写"
        if code == "402":
            return "Dial 账号余额不足，请先充值（号码 $1.50/月，宽限 7 天后释放）"
        if code == "403":
            return "Dial 当前暂停新注册（需 coupon）或拒绝了该请求，未做任何绕过"
        if code == "429":
            return "Dial 接口限流，请稍后再试"
        return None

    def empty_numbers_hint(self, country: str) -> str | None:
        if str(country or "").upper() == "US":
            return ("Dial 号码需先同步：每账号仅一个号码，在账号页点「同步号码」"
                    "后即可在此认领；若已认领/已分配则不会重复出现")
        return None

    # ---- 账号级 ----
    def login(self, client, email: str, password: str) -> str:
        """用 fields.api_key 调 account/billing 校验，返回 api_key 作 token。"""
        api_key = getattr(client, "api_key", None) or \
            (getattr(client, "fields", {}) or {}).get("api_key")
        if not api_key:
            raise ApiError("VALIDATION", "Dial 账号缺少 API Key，请填写 sk_live_ 密钥")
        client.api_key = api_key
        info = client.status()  # account + billing，401/402 等在此抛出
        log.info("dial login ok account_email=%s balance=%s",
                 info.get("email"), info.get("balance"))
        return api_key

    def sync_numbers(self, db, account, *, client=None, hooks=None) -> dict:
        """拉 numbers+billing，只导入第一个号码（每账号仅一号）。

        多余号码在结果 ignored 里报告；expire_at 用真实到期估算
        （releaseAt 优先，见 client.estimate_expire_at）；余额写回
        Account.balance。返回 {imported, updated, total, ignored,
        balance, expire_at}。
        """
        dial = client or (hooks.get_client(account) if hooks is not None
                          else account_ops.get_client(account))
        numbers = dial.list_numbers()
        billing = dial.billing()
        balance = billing.get("balance")
        if balance is not None:
            account.balance = balance
        now = hooks.now() if hooks is not None and getattr(hooks, "now", None) \
            else shanghai_now()
        now_storage = storage_time(now)
        ignored: list[dict] = []
        imported = updated = 0
        expire_iso = None
        for index, row in enumerate(numbers):
            if index > 0:
                ignored.append({
                    "upstream_id": row["upstream_id"],
                    "phone_number": row["phone_number"],
                    "reason": "Dial 每账号仅导入一个号码",
                })
                continue
            release_raw = row.get("release_at") \
                or billing["release_by_id"].get(row["upstream_id"] or "") \
                or billing["release_by_number"].get(row["phone_number"]) \
                or billing.get("numbers_release_at")
            expire = estimate_expire_at(
                release_at=parse_upstream_time(release_raw),
                created_at=parse_upstream_time(row.get("created_at")),
                balance=balance, now=now)
            expire_iso = expiry_iso(expire)
            setup = str(row.get("setup_status") or "").strip().lower() or None
            if expire <= now_storage:
                status = NumberStatus.expired.value
            elif setup in _READY_STATUSES:
                status = NumberStatus.active.value
            else:
                status = NumberStatus.selected.value  # 开通中，同步后再激活
            number = None
            if row["upstream_id"]:
                number = (db.query(Number).populate_existing()
                          .filter(Number.account_id == account.id,
                                  Number.upstream_id == row["upstream_id"])
                          .first())
            if number is None:
                number = (db.query(Number).populate_existing()
                          .filter(Number.account_id == account.id,
                                  Number.phone_number == row["phone_number"])
                          .order_by(Number.id.desc()).first())
            if number is not None and number.status in (
                    NumberStatus.released.value, NumberStatus.refunded.value):
                ignored.append({
                    "upstream_id": row["upstream_id"],
                    "phone_number": row["phone_number"],
                    "reason": "本地号码已释放/退款，不自动恢复",
                })
                continue
            if number is None:
                number = Number(
                    account_id=account.id, provider=self.id,
                    country_code="US", phone_number=row["phone_number"],
                    phone_display=format_phone_display(row["phone_number"], "US"),
                    order_no=(f"dial-{row['upstream_id'][:20]}"
                              if row["upstream_id"] else None),
                    order_id=None, upstream_id=row["upstream_id"],
                    status=status, expire_at=expire,
                    public_slug=nanoid(12))
                db.add(number)
                imported += 1
                continue
            changes = {
                "provider": self.id,
                "country_code": "US",
                "phone_number": row["phone_number"],
                "phone_display": format_phone_display(row["phone_number"], "US"),
                "upstream_id": row["upstream_id"] or number.upstream_id,
                "expire_at": expire,
                "status": status,
            }
            if not number.order_no and row["upstream_id"]:
                changes["order_no"] = f"dial-{row['upstream_id'][:20]}"
            changed = False
            for field_name, value in changes.items():
                if getattr(number, field_name) != value:
                    setattr(number, field_name, value)
                    changed = True
            if changed:
                updated += 1
        db.commit()
        log.info("dial sync account=%s imported=%s updated=%s total=%s ignored=%s",
                 account.id, imported, updated, len(numbers), len(ignored))
        return {"imported": imported, "updated": updated,
                "total": len(numbers), "ignored": ignored,
                "balance": balance, "expire_at": expire_iso,
                "monthly_price": MONTHLY_PRICE,
                "send_quota_per_account": SEND_QUOTA_PER_ACCOUNT}


# ---------------------------------------------------------------- guided 注册
def guided_client(account, db=None) -> DialClient:
    """为 pending 账号构造 client（api_key 可能尚不存在，字段解密注入）。"""
    return account_ops.get_client(account)


def activate_account(db, account, api_key: str, *,
                     balance: float | None = None) -> dict:
    """保存 key、激活账号并同步号码/余额；同步失败不回滚激活。"""
    account_ops.update_provider_fields(account, api_key=api_key)
    account.token_enc = encrypt(api_key)
    account.token_updated_at = account_ops.utcnow()
    account.last_login_at = account_ops.utcnow()
    account.status = AccountStatus.active.value
    account.register_state = RegisterState.logged_in.value
    account.last_error = None
    account.next_keepalive_at = account_ops.schedule_next_keepalive()
    if balance is not None:
        account.balance = balance
    db.commit()
    result: dict = {"sync": None, "sync_error": None}
    try:
        from ...services import sync as sync_service

        result["sync"] = sync_service.sync_account_numbers(db, account)
    except Exception as exc:  # 号码可能还在开通中，管理员稍后手动同步
        db.rollback()
        result["sync_error"] = str(exc)
        log.warning("dial activate sync failed account=%s: %s", account.id, exc)
    return result


def apply_auth_result(db, account, result: dict) -> dict:
    """把注册某步的归一化结果推进到账号状态机。

    返回 {register_state, next_step, message, sync, sync_error}：
    next_step ∈ verify_email | register_number | verify_number | done。
    """
    updates = {}
    if result.get("registration_id"):
        updates["registration_id"] = result["registration_id"]
    if result.get("verification_id"):
        updates["verification_id"] = result["verification_id"]
    if result.get("phone_number"):
        updates["pending_phone"] = result["phone_number"]
    if updates:
        account_ops.update_provider_fields(account, **updates)
    api_key = result.get("api_key")
    if api_key and result.get("phone_verified"):
        activation = activate_account(db, account, api_key,
                                      balance=result.get("balance"))
        return {"register_state": account.register_state, "next_step": "done",
                "message": "Dial 注册完成，账号已激活并同步号码",
                **activation}
    if api_key:
        account_ops.update_provider_fields(account, api_key=api_key)
    if result.get("balance") is not None:
        account.balance = result["balance"]
    account.register_state = RegisterState.dial_awaiting_phone.value
    account.status = AccountStatus.need_relogin.value
    db.commit()
    return {"register_state": account.register_state,
            "next_step": "register_number",
            "message": "邮箱已验证，请绑定手机号接收短信验证码（每账号一号）",
            "sync": None, "sync_error": None}
