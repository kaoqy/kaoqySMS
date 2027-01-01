"""KiteSim 内置插件：元信息/表单声明 + 登录/注册/同步等上游语义。

平台层只经 providers.registry 拿到本插件并调用 Provider 接口；
KiteSim 特有的图形验证码 OCR、邮箱验证码注册、随机分配提示、
支付组装、订单同步规则都收敛在这里与 client.py。
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime

from ...config import settings
from ...expiry import is_expired, parse_upstream_time, service_expiry, shanghai_now, storage_time
from ...models import Mailbox, Number, NumberStatus, RegisterState, nanoid
from ...security import encrypt
from ...services import settings_store
from ...services.phone import format_phone_display, is_random_assignment_notice
from ...vendor.kitesim import ocr
from ..base import (
    AccountField,
    ApiError,
    ClientContext,
    Provider,
    ProviderClient,
    ProviderMeta,
    RegisterHooks,
    normalize_check_payment,
)
from . import client as kite_client
from .client import KitesimHTTP, KitesimService

log = logging.getLogger("kaoqysms.providers.kitesim")

UPSTREAM_HINTS = {
    "9105": "该号码已被他人购买，请换一个号码",
    "9108": "该账号还有未支付订单，请先在订单页取消",
    "9116": "该账号已有生效中的号码（平台限制：一个账号一个号）",
    "0012": "支付参数签名失败（tradeInformation 必须是紧凑 JSON）",
}

_COUNTRIES = (
    {"code": "CA", "name": "加拿大", "assignment": "selected"},
    {"code": "US", "name": "美国", "assignment": "random"},
    {"code": "AU", "name": "澳大利亚", "assignment": "random"},
)


def _price(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


class KitesimProvider(Provider):
    meta = ProviderMeta(
        id="kitesim",
        name="KiteSim",
        description="KiteSim 在线接码上游（CA 选号，US/AU 随机分配）",
        version="1",
        countries=_COUNTRIES,
        capabilities=(
            "auto_register", "manual_account", "available_numbers", "packages",
            "buy", "renew", "payment", "sms_poll", "keepalive", "balance",
            "sync_numbers", "proxy",
        ),
        modes=("auto", "manual"),
        account_fields=(
            AccountField("email", "邮箱", type="email", modes=("manual",),
                         required_modes=("manual",),
                         placeholder="name@example.com",
                         help="已有的 KiteSim 账号邮箱"),
            AccountField("password", "密码", type="password", secret=True,
                         required_modes=("manual",),
                         help="手动添加必填；自动注册留空则随机生成"),
            AccountField("invite", "邀请码", modes=("auto",),
                         help="可选，自动注册时传给上游"),
            AccountField("country", "默认国家", type="select",
                         options=tuple({"value": c["code"],
                                        "label": f"{c['name']} {c['code']}"}
                                       for c in _COUNTRIES),
                         help="可选，记录账号的默认选号国家"),
            AccountField("note", "备注", modes=("manual",)),
        ),
    )

    # ---- 构造 / 声明 ----
    def create_client(self, context: ClientContext) -> KitesimService:
        return KitesimService(http=KitesimHTTP(token=context.token or None,
                                               proxy=context.proxy))

    def validate_account_fields(self, mode: str, values: dict) -> dict:
        cleaned = super().validate_account_fields(mode, values)
        if mode == "manual" and "@" not in str(cleaned.get("email") or ""):
            raise ApiError("VALIDATION", "邮箱格式不正确")
        return cleaned

    def is_random_assignment_notice(self, exc_or_message) -> bool:
        return is_random_assignment_notice(exc_or_message)

    def error_hint(self, exc: ApiError) -> str | None:
        return UPSTREAM_HINTS.get(str(exc.code))

    def default_pay_method_id(self) -> int | None:
        return settings_store.get_int("kitesim_pay_method_id",
                                      settings.kitesim_pay_method_id)

    def recommended_package_id(self) -> str:
        return str(settings_store.get("kitesim_trial_package_id", "") or "")

    def cooldown_remaining(self) -> int:
        return kite_client.upstream_cooldown_remaining()

    def clear_cooldown(self) -> None:
        kite_client.clear_upstream_cooldown()

    def probe_proxy(self, proxy) -> None:
        kite_client.probe_proxy(proxy)

    # ---- 账号级 ----
    def login(self, client, email: str, password: str) -> str:
        """图形验证码 OCR 登录：9004（验证码错误）时换图重试，至多 6 次。"""
        last_err = None
        for _ in range(6):
            code, key = ocr.solve_captcha(client)
            try:
                return client.sign_in(email, password, code, key)
            except ApiError as exc:
                last_err = exc
                if str(exc.code) == "9004":
                    continue
                raise
        raise last_err or ApiError("LOGIN_FAILED", "验证码连续不通过")

    def register_account(self, db, account, *, password: str, invite: str = "",
                         client=None, hooks: RegisterHooks | None = None) -> None:
        """建邮箱 → 发验证码 → 等邮件取码 → 图形验证码注册 → 立即登录。"""
        hooks = hooks or RegisterHooks()
        if client is None:
            raise ApiError("VALIDATION", "register_account 需要已绑定代理的 client")
        if hooks.mailbox_factory is None or hooks.login is None:
            raise ApiError("VALIDATION", "register_account 需要 mailbox/login hooks")
        set_state = hooks.set_state or (lambda acc, state: setattr(
            acc, "register_state", state.value))
        mail_provider = hooks.mailbox_factory()

        set_state(account, RegisterState.fetching_mail)
        db.commit()
        mailbox = mail_provider.create(name=f"ks{int(uuid.uuid4().int % 10**8):08d}")
        account.email = mailbox.address
        account.password_enc = encrypt(password)
        db.add(Mailbox(address=mailbox.address, jwt_enc=encrypt(mailbox.jwt),
                       provider=mailbox.provider, status="used",
                       used_by_account_id=account.id))
        set_state(account, RegisterState.mail_created)
        db.commit()

        client.send_email_code(mailbox.address)
        set_state(account, RegisterState.code_sent)
        db.commit()

        code = mail_provider.wait_code(mailbox.jwt, timeout=180)
        if not code:
            from ...services.mailbox import MailboxError

            raise MailboxError("等待验证码邮件超时")
        set_state(account, RegisterState.code_received)
        db.commit()

        last_err = None
        for _ in range(20):
            cap, key = ocr.solve_captcha(client)
            try:
                client.sign_up(mailbox.address, password, code, cap, key,
                               invite=invite,
                               device_id=f"web-{uuid.uuid4().hex[:12]}")
                last_err = None
                break
            except ApiError as exc:
                last_err = exc
                if str(exc.code) != "9004":
                    raise
        if last_err:
            raise last_err
        set_state(account, RegisterState.signed_up)
        db.commit()

        hooks.login(db, account, password, client)

    def sync_numbers(self, db, account, *, client=None, hooks=None) -> dict:
        """拉上游订单页 → upsert numbers。返回 {imported, updated, total}。

        上游 getOrderPage 的 status 参数必填且过滤不严格，按 0..6 全拉
        再按 orderNo 去重；同一号码支付成功优先。
        """
        kite = client
        if kite is None:
            kite = hooks.get_client(account)

        records: dict[str, dict] = {}
        seen_orders: set[str] = set()
        failed_statuses: list[int] = []
        last_sync_error: ApiError | None = None
        for st in range(0, 7):
            try:
                page = self.list_orders(kite, page=1, size=50, status=st) or {}
            except ApiError as exc:
                if str(exc.code) == "429":
                    raise  # 限流时不将不完整的分页当成完整同步
                if str(exc.code) == "401" and hooks is not None:
                    hooks.login(db, account)
                    kite = hooks.get_client(account)
                    page = self.list_orders(kite, page=1, size=50, status=st) or {}
                else:
                    log.warning("同步跳过 status=%s: %s", st, exc)
                    failed_statuses.append(st)
                    last_sync_error = exc
                    continue
            for rec in page.get("records") or []:
                order_no = rec.get("orderNo")
                if order_no:
                    seen_orders.add(order_no)
                if (order_no and str(rec.get("phoneNumber") or "").strip()
                        and _order_status(rec) in (1, 2)
                        and (order_no not in records
                             or _rank(rec) > _rank(records[order_no]))):
                    records[order_no] = rec

        by_phone: dict[str, dict] = {}
        for rec in records.values():
            phone = str(rec["phoneNumber"]).strip()
            if phone not in by_phone or _rank(rec) > _rank(by_phone[phone]):
                by_phone[phone] = rec

        now = hooks.now() if hooks is not None and getattr(hooks, 'now', None) else shanghai_now()
        imported = updated = 0
        for phone, rec in by_phone.items():
            paid = _order_status(rec) == 2
            expire = service_expiry(rec) if paid else None
            status = _paid_status(expire, now) if paid else NumberStatus.unpaid.value
            order_id = rec.get("id")
            order_no = rec["orderNo"]
            number = (db.query(Number).populate_existing()
                      .filter(Number.account_id == account.id,
                              Number.phone_number == phone)
                      .order_by((Number.order_no == order_no).desc().nullslast(),
                                Number.id.desc())
                      .first())
            if number is None:
                country_code = str(rec.get("countryCode") or "CA").strip().upper()
                number = Number(
                    account_id=account.id,
                    provider=account.provider or self.id,
                    country_code=country_code,
                    phone_number=phone,
                    phone_display=format_phone_display(phone, country_code),
                    order_no=order_no,
                    order_id=order_id,
                    package_id=str(rec.get("packageId")) if rec.get("packageId") else None,
                    status=status,
                    expire_at=expire,
                    public_slug=nanoid(12),
                )
                db.add(number)
                imported += 1
                continue
            if number.status in (NumberStatus.released.value,
                                 NumberStatus.refunded.value):
                continue
            initial = number.status in (NumberStatus.selected.value,
                                        NumberStatus.unpaid.value)
            if not paid and not initial:
                continue
            current = storage_time(number.expire_at) if number.expire_at is not None else None
            extends = expire is not None and (current is None or expire > current)
            same_order = number.order_no in (None, order_no)
            if initial or same_order or extends:
                changes = {"expire_at": expire if initial or extends else current}
                changes["status"] = (_paid_status(changes["expire_at"], now)
                                     if paid else NumberStatus.unpaid.value)
                if initial or same_order or number.order_id is None:
                    changes["order_no"] = order_no
                    changes["order_id"] = order_id if order_id is not None or not same_order \
                        else number.order_id
                    if rec.get("packageId"):
                        changes["package_id"] = str(rec["packageId"])
                changed = False
                for field_name, value in changes.items():
                    if getattr(number, field_name) != value:
                        setattr(number, field_name, value)
                        changed = True
                if changed:
                    updated += 1

        if len(failed_statuses) == 7 and last_sync_error is not None:
            # 全部状态都拉不到：这是失败不是"同步到 0 条"。
            raise last_sync_error
        db.commit()
        log.info("同步完成 account=%s imported=%s updated=%s total=%s partial=%s",
                 account.id, imported, updated, len(seen_orders), failed_statuses)
        return {"imported": imported, "updated": updated, "total": len(seen_orders),
                "partial": bool(failed_statuses), "failed_statuses": failed_statuses}

    # ---- 号码级归一化（保留原始键，新增平台归一化键）----
    def available_numbers(self, client, country: str) -> list[dict]:
        rows = super().available_numbers(client, country)
        if not isinstance(rows, list):
            raise ApiError("BAD_UPSTREAM", "上游号码列表格式异常")
        out = []
        for row in rows:
            if not isinstance(row, dict) or not row.get("phoneNumber"):
                continue
            out.append({**row, "phone_number": str(row["phoneNumber"]),
                        # 缺价保留 None，平台据此回退到套餐价，不编造 0。
                        "buy_price": (_price(row.get("buyPrice"))
                                      if row.get("buyPrice") is not None else None)})
        return out

    def packages(self, client, country: str, phone_number: str) -> list[dict]:
        rows = super().packages(client, country, phone_number)
        out = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            out.append({**row, "id": str(row.get("id")),
                        "buy_price": _price(row.get("buyPrice")),
                        "duration_type": row.get("durationType"),
                        "duration_value": row.get("durationValue")})
        return out

    def buy(self, client, country: str, phone_number: str, package_id: str) -> dict:
        return _normalize_buy(super().buy(client, country, phone_number, package_id))

    def renew(self, client, phone_number: str, package_id: str,
              country: str = "CA") -> dict:
        return _normalize_buy(super().renew(client, phone_number, package_id, country))

    def order_detail(self, client, order_no: str) -> dict:
        detail = dict(super().order_detail(client, order_no) or {})
        detail.setdefault("phone_number", detail.get("phoneNumber"))
        detail.setdefault("country_code", detail.get("countryCode"))
        detail.setdefault("order_status", detail.get("orderStatus"))
        detail.setdefault("order_expire_time", detail.get("orderExpireTime"))
        detail.setdefault("channel_amount", detail.get("channelPayAmount"))
        detail.setdefault("channel_currency", detail.get("channelCurrency"))
        detail.setdefault("pay_time", detail.get("paymentTime"))
        return detail

    def create_payment(self, client, *, order_no: str, amount: float,
                       pay_method_id: int | None = None) -> dict:
        fn = getattr(client, "create_payment", None)
        if callable(fn) and getattr(fn, "__func__", None) is not ProviderClient.create_payment:
            return fn(order_no=order_no, amount=amount, pay_method_id=pay_method_id)
        return kite_client.create_payment_with(
            client, order_no=order_no, amount=amount, pay_method_id=pay_method_id)

    def check_payment(self, client, order) -> dict:
        fn = getattr(client, "check_payment", None)
        if callable(fn) and getattr(fn, "__func__", None) is not ProviderClient.check_payment:
            return normalize_check_payment(fn(order.out_trans_no))
        return normalize_check_payment(
            client.payment_query(order.out_trans_no, "allinpay"))


def _normalize_buy(upstream: dict | None) -> dict:
    upstream = dict(upstream or {})
    upstream.setdefault("order_no", upstream.get("orderNo"))
    upstream.setdefault("phone_number", upstream.get("phoneNumber"))
    upstream.setdefault("country_code", upstream.get("countryCode"))
    upstream.setdefault("paid_amount", upstream.get("paidAmount"))
    upstream.setdefault("order_id", upstream.get("id"))
    upstream.setdefault("order_expire_time", upstream.get("orderExpireTime"))
    return upstream


def _order_status(record: dict) -> int:
    try:
        return int(record.get("orderStatus") or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def _rank(record: dict) -> tuple:
    paid = _order_status(record) == 2
    expire = service_expiry(record) if paid else None
    created = parse_upstream_time(record.get("createTime"))
    return (paid, expire or datetime.min, created or datetime.min,
            str(record.get("orderNo") or ""))


def _paid_status(expire: datetime | None, now: datetime) -> str:
    return NumberStatus.expired.value if is_expired(expire, now) else NumberStatus.active.value
