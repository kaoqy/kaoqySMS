"""下单与支付判定（PROMPT.md §8.6）。"""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from sqlalchemy.orm import Session

from ..expiry import (
    expiry_fields,
    expiry_iso,
    is_expired,
    parse_upstream_time,
    service_expiry,
    shanghai_now,
    storage_time,
)
from ..models import Account, Number, NumberStatus, Order, OrderStatus
from ..providers import ApiError, Provider, get_provider, is_enabled
from . import account_ops
from . import sms as sms_service
from .phone import format_phone_display, normalize_country

log = logging.getLogger("kaoqysms.order")

# 兼容旧 import；提示文案已移入各插件的 error_hint。
UPSTREAM_HINTS: dict[str, str] = {}


class OrderError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _provider(account: Account | None = None, order: Order | None = None) -> Provider:
    pid = (getattr(order, "provider", None) if order is not None else None) \
        or (getattr(account, "provider", None) if account is not None else None) \
        or "kitesim"
    return get_provider(pid)


def _enabled(provider: Provider) -> bool:
    return is_enabled(provider.id)


def _hint(provider: Provider, exc: ApiError) -> str:
    return provider.error_hint(exc) or exc.message


def _dial_number(db: Session, account: Account, phone_number: str) -> Number | None:
    return (db.query(Number)
            .filter(Number.account_id == account.id,
                    Number.provider == "dial",
                    Number.phone_number == phone_number)
            .order_by(Number.id.desc()).first())


def _validate_dial_package(db: Session, account: Account, phone_number: str,
                           pkg: dict, number: Number | None = None) -> None:
    """Dial 认领/续费时长不得超过号码真实到期，超出直接报错不下单。"""
    from ..providers.dial.client import package_end

    row = number or _dial_number(db, account, phone_number)
    if row is None:
        raise OrderError("VALIDATION",
                         "该 Dial 号码尚未同步到本地，请先在账号页同步号码")
    if row.expire_at is None:
        raise OrderError("VALIDATION",
                         "该 Dial 号码缺少真实到期信息，请先同步号码")
    end = package_end(str(pkg.get("id")), storage_time(shanghai_now()))
    if end is None:
        raise OrderError("VALIDATION", f"未知 Dial 套餐：{pkg.get('id')}")
    if end > storage_time(row.expire_at):
        raise OrderError(
            "VALIDATION",
            f"所选时长结束时间（{end.isoformat()}）超过 Dial 号码真实到期"
            f"（{storage_time(row.expire_at).isoformat()}），"
            "请缩短时长或先给 Dial 账号充值续命")


def _kite(db: Session, account: Account, *, probe: bool = True):
    """取账号插件 client；probe 时探活，401 时重登一次。"""
    provider = _provider(account)
    kite = account_ops.get_client(account)
    if not probe:
        return kite
    try:
        provider.status(kite)
    except ApiError as exc:
        if str(exc.code) == "401":
            account_ops.login_account(db, account)
            kite = account_ops.get_client(account)
        else:
            raise
    return kite


def create_order(db: Session, account: Account, phone_number: str | None = "",
                 country: str = "CA",
                 package_id: str | None = None, pay_method_id: int | None = None,
                 ) -> dict:
    """下单。CA 等选号国必须传具体号码；US/AU 上游随机分配，可传空号。

    随机国空号时内部拉候选：有候选取首个作上游 ``phoneNumber`` 占位；
    上游抛「将为用户随机分配号码」提示或无候选时占位为空，套餐用空号
    查询、有套餐就以空号直接 buy（上游随机分配），无套餐明确
    ``NO_PACKAGE``。实际号码以 buy 响应为准，其次订单详情，最后
    占位号（可为空字符串落库，支付确认时详情号码同步）。旧调用带
    具体号码下 US/AU 单仍兼容（该号作占位）。
    """
    provider = _provider(account)
    if not _enabled(provider):
        raise OrderError("PROVIDER_DISABLED", f"上游插件已停用：{provider.id}")
    country = normalize_country(country) or "CA"
    phone_number = str(phone_number or "").strip()
    assignment = provider.assignment_for_country(country)
    if not phone_number and assignment != "random":
        raise OrderError(
            "VALIDATION",
            f"{country} 为选号下单，phone_number 不能为空，请先选择具体号码")
    if account.status != "active":
        raise OrderError("ACCOUNT_DISABLED", "账号不可用，请先重新登录或启用")

    kite = _kite(db, account)

    # placeholder 是实际传给上游套餐/buy 的号码；随机国空号时取候选
    # 首号，上游抛随机分配提示/无候选时保持为空、由上游随机分配。
    placeholder = phone_number
    if assignment == "random" and not placeholder:
        try:
            candidates = provider.available_numbers(kite, country) or []
        except ApiError as exc:
            if str(exc.code) == "401" or not provider.is_random_assignment_notice(exc):
                raise OrderError(str(exc.code), _hint(provider, exc)) from exc
            candidates = []  # 随机分配提示：随机模式，空号继续下单
        rows = [row for row in candidates
                if isinstance(row, dict) and row.get("phone_number")] \
            if isinstance(candidates, list) else []
        placeholder = str(rows[0]["phone_number"]) if rows else ""

    try:
        # placeholder 为空（随机国无候选）时套餐用空号查（实测可查）。
        packages = provider.packages(kite, country, placeholder)
    except ApiError as exc:
        raise OrderError(str(exc.code), _hint(provider, exc)) from exc
    if not packages:
        raise OrderError(
            "NO_PACKAGE",
            f"上游暂无可购买的 {country} 套餐，请稍后重试"
            if assignment == "random" and not placeholder
            else "该号码没有可买套餐")
    pkg = None
    if package_id:
        pkg = next((p for p in packages if str(p["id"]) == str(package_id)), None)
        if pkg is None and provider.id == "dial":
            # Dial 套餐按剩余真实到期动态生成：不在列表里多半已超期，
            # 不能像 kitesim 那样静默回退到最便宜套餐。
            raise OrderError(
                "VALIDATION",
                "所选 Dial 套餐已不可用（可能超过号码真实到期），请重新选号")
    if pkg is None:
        pkg = min(packages, key=lambda p: float(p.get("buy_price") or 0))
    if provider.id == "dial":
        _validate_dial_package(db, account, placeholder, pkg)

    try:
        upstream = provider.buy(kite, country, placeholder, str(pkg["id"]))
    except ApiError as exc:
        raise OrderError(str(exc.code), _hint(provider, exc)) from exc

    order_no = upstream["order_no"]
    detail = provider.order_detail(kite, order_no) or {}

    # 随机分配的实际号码：buy 响应优先，其次订单详情，最后占位号
    # （空号下单且上游未回号码时为空字符串，支付确认再同步详情号码）。
    actual_phone = str(upstream.get("phone_number") or "").strip() \
        or str(detail.get("phone_number") or "").strip() or placeholder
    actual_country = normalize_country(
        upstream.get("country_code") or detail.get("country_code")) or country

    # 认领型上游（Dial）：buy 指向已同步的本地号码行，复用它而不是
    # 新建 unpaid 行；号码保持 active（上游已开通），伪支付确认后激活订单。
    number = None
    if upstream.get("local_number_id"):
        number = db.get(Number, upstream["local_number_id"])
    if number is not None:
        number.package_id = str(pkg["id"])
        if upstream.get("upstream_id") and not number.upstream_id:
            number.upstream_id = str(upstream["upstream_id"])
        db.flush()
    else:
        number = Number(
            account_id=account.id, provider=provider.id, country_code=actual_country,
            phone_number=actual_phone,
            phone_display=format_phone_display(actual_phone, actual_country)
            or ("随机分配" if assignment == "random" else ""),
            order_no=order_no, order_id=detail.get("id"), package_id=str(pkg["id"]),
            status=NumberStatus.unpaid.value,
        )
        db.add(number)
        db.flush()

    method_id = int(pay_method_id or provider.default_pay_method_id() or 0)
    try:
        pay = provider.create_payment(
            kite, order_no=order_no,
            amount=float(upstream.get("paid_amount") or pkg.get("buy_price") or 0),
            pay_method_id=method_id)
    except ApiError as exc:
        raise OrderError(str(exc.code), _hint(provider, exc)) from exc
    url = pay["pay_url"]

    order = Order(
        account_id=account.id, provider=provider.id, number_id=number.id,
        phone_number=actual_phone,
        order_no=order_no, order_id=detail.get("id"), package_id=str(pkg["id"]),
        amount=float(upstream.get("paid_amount") or 0), currency="USD",
        pay_method_id=method_id, pay_url=url, pay_form_html=pay.get("pay_form_html"),
        out_trans_no=pay.get("out_trans_no"), out_trade_no=pay.get("out_trade_no"),
        channel_amount=pay.get("channel_amount"),
        channel_currency=pay.get("channel_currency"),
        status=OrderStatus.pending.value,
        expire_at=(parse_upstream_time(detail.get("order_expire_time"))
                   or parse_upstream_time(upstream.get("order_expire_time"))
                   or (account_ops.local_naive() + timedelta(minutes=20))),
    )
    db.add(order)
    db.commit()
    log.info("下单成功 order=%s phone=%s assignment=%s",
             order_no, actual_phone, assignment)

    return {
        "provider": provider.id,
        "order_no": order_no,
        "order_id": detail.get("id"),
        "number_id": number.id,
        "phone_number": actual_phone,
        "phone_display": number.phone_display,
        "country_code": actual_country,
        "assignment": assignment,
        "paid_amount": order.amount,
        "currency": order.currency,
        "channel_amount": order.channel_amount,
        "channel_currency": order.channel_currency,
        "pay_url": url,
        "expire_at": expiry_iso(order.expire_at),
        "status": order.status,
    }


def create_renewal(db: Session, number: Number, package_id: str | None = None,
                   pay_method_id: int | None = None) -> dict:
    """给已有号码生成续费支付链接（复用 orders 表，支付确认走同一个 check_paid）。"""
    account = db.get(Account, number.account_id)
    if not account:
        raise OrderError("NOT_FOUND", "号码所属账号不存在")
    provider = _provider(account)
    if not _enabled(provider):
        raise OrderError("PROVIDER_DISABLED", f"上游插件已停用：{provider.id}")

    kite = _kite(db, account)

    packages = provider.packages(kite, number.country_code, number.phone_number)
    if not packages:
        raise OrderError("NO_PACKAGE", "该号码暂无可续费套餐")
    pkg = None
    if package_id:
        pkg = next((p for p in packages if str(p["id"]) == str(package_id)), None)
        if pkg is None and provider.id == "dial":
            raise OrderError(
                "VALIDATION",
                "所选 Dial 套餐已不可用（可能超过号码真实到期），请刷新续费选项")
    if pkg is None:
        pkg = min(packages, key=lambda p: float(p.get("buy_price") or 0))
    if provider.id == "dial":
        # 续费只续平台认领时长，绝不把 expire_at 延长过真实到期。
        _validate_dial_package(db, account, number.phone_number, pkg,
                               number=number)

    try:
        upstream = provider.renew(kite, number.phone_number, str(pkg["id"]),
                                  number.country_code)
    except ApiError as exc:
        raise OrderError(str(exc.code), _hint(provider, exc)) from exc

    order_no = upstream["order_no"]
    amount = float(upstream.get("paid_amount") or upstream.get("originalAmount")
                   or pkg.get("buy_price") or 0)

    method_id = int(pay_method_id or provider.default_pay_method_id() or 0)
    try:
        pay = provider.create_payment(kite, order_no=order_no, amount=amount,
                                      pay_method_id=method_id)
    except ApiError as exc:
        raise OrderError(str(exc.code), _hint(provider, exc)) from exc
    url = pay["pay_url"]

    order = Order(
        account_id=account.id, provider=provider.id, number_id=number.id,
        phone_number=number.phone_number,
        order_no=order_no, order_id=upstream.get("order_id"), package_id=str(pkg["id"]),
        amount=amount, currency=str(upstream.get("currency") or "USD"),
        pay_method_id=method_id, pay_url=url, pay_form_html=pay.get("pay_form_html"),
        out_trans_no=pay.get("out_trans_no"), out_trade_no=pay.get("out_trade_no"),
        channel_amount=pay.get("channel_amount"),
        channel_currency=pay.get("channel_currency"),
        status=OrderStatus.pending.value,
        expire_at=(parse_upstream_time(upstream.get("order_expire_time"))
                   or (account_ops.local_naive() + timedelta(minutes=20))),
    )
    db.add(order)
    db.commit()
    log.info("续费下单成功 order=%s phone=%s", order_no, number.phone_number)

    return {
        "provider": provider.id,
        "order_no": order_no, "order_id": upstream.get("order_id"), "number_id": number.id,
        "phone_number": number.phone_number, "phone_display": number.phone_display,
        "paid_amount": amount, "currency": order.currency,
        "channel_amount": order.channel_amount, "channel_currency": order.channel_currency,
        "pay_url": url,
        "expire_at": expiry_iso(order.expire_at),
        "status": order.status,
    }


def _activate_number(db: Session, order: Order, detail: dict) -> Number:
    # check_paid 在查询渠道之前读过此号码；按最新行判断，避免把等待期间的
    # 续期更新当作更老的 ORM 状态覆盖掉。
    number = db.get(Number, order.number_id, populate_existing=True) if order.number_id else None
    if number is None:
        number = (db.query(Number).populate_existing()
                  .filter(Number.order_no == order.order_no).first())
    # 随机分配（US/AU）支付后才确认实际号码：详情带 phoneNumber /
    # countryCode 且与下单占位不同时，以详情为准同步 Number 与 Order。
    detail_phone = str(detail.get("phone_number") or "").strip()
    detail_country = normalize_country(detail.get("country_code"))
    if number is None:
        country_code = detail_country or "CA"
        number = Number(account_id=order.account_id,
                        provider=getattr(order, "provider", None) or "kitesim",
                        country_code=country_code,
                        phone_number=order.phone_number,
                        phone_display=format_phone_display(order.phone_number,
                                                           country_code),
                        order_no=order.order_no)
        db.add(number)
    if (number.provider or getattr(order, "provider", None)) == "dial":
        # Dial 认领/续费：真实到期由上游余额扣费决定，伪支付确认只
        # 更新状态与套餐，绝不延长 expire_at。
        if number.status not in (NumberStatus.released.value,
                                 NumberStatus.refunded.value):
            number.status = (NumberStatus.expired.value
                             if is_expired(number.expire_at, shanghai_now())
                             else NumberStatus.active.value)
            number.package_id = order.package_id or number.package_id
            number.last_error = None
        if not number.public_slug:
            from ..models import nanoid

            number.public_slug = nanoid(12)
        db.flush()
        return number
    current = storage_time(number.expire_at) if number.expire_at is not None else None
    can_update = number.status not in (NumberStatus.released.value, NumberStatus.refunded.value)
    if can_update:
        candidate = service_expiry(detail)
        same_order = number.order_no in (None, order.order_no)
        if same_order and (detail_phone or detail_country):
            # 续费订单（same_order 为假）不改号码身份，避免详情异常串号。
            if detail_phone:
                number.phone_number = detail_phone
                order.phone_number = detail_phone
            if detail_country:
                number.country_code = detail_country
            number.phone_display = format_phone_display(number.phone_number,
                                                        number.country_code)
        initial = number.status in (None, NumberStatus.selected.value, NumberStatus.unpaid.value)
        extends = candidate is not None and (current is None or candidate > current)
        if initial and same_order:
            # v0.1.2 曾在未付号码上写入支付窗口；它不是号码的服务期。
            number.expire_at = candidate
        elif extends:
            number.expire_at = candidate
        if same_order:
            # 保持号码绑定的订单号和短信查询用的主键同源；不把未经证实的
            # 续费订单 id 拼到原购买订单号上。
            number.order_no = order.order_no
            number.order_id = detail.get("id") or number.order_id or order.order_id
            number.package_id = number.package_id or order.package_id
        if same_order or extends:
            number.status = (NumberStatus.expired.value
                             if is_expired(number.expire_at, shanghai_now())
                             else NumberStatus.active.value)
            number.last_error = None
    if not number.public_slug:
        from ..models import nanoid

        number.public_slug = nanoid(12)
    db.flush()
    return number


def check_paid(db: Session, order_no: str) -> dict:
    """实现 §8.6：查询渠道结果 → 二次确认 → 号码生效。幂等。"""
    order = db.query(Order).filter(Order.order_no == order_no).first()
    if not order:
        raise OrderError("NOT_FOUND", "订单不存在")

    number = db.get(Number, order.number_id) if order.number_id else None
    if order.status == OrderStatus.paid.value:
        return _paid_payload(order, number)

    if (order.status in (OrderStatus.created.value, OrderStatus.pending.value)
            and is_expired(order.expire_at, shanghai_now())):
        order.status = OrderStatus.expired.value
        _try_cancel_upstream(db, order)
        db.commit()
        return {"status": "expired", "order_no": order.order_no,
                "message": "支付窗口已过（20 分钟），订单已作废"}

    account = db.get(Account, order.account_id)
    if not account or not order.out_trans_no:
        order.status = OrderStatus.failed.value
        order.error_msg = "缺少 outTransNo 或账号不存在"
        db.commit()
        return {"status": "failed", "order_no": order.order_no,
                "message": order.error_msg}

    provider = _provider(account, order)
    try:
        # 不预探活（省一半上游量）：乐观查支付，401 才重登重试一次。
        kite = _kite(db, account, probe=False)
        try:
            result = provider.check_payment(kite, order)
        except ApiError as exc:
            if str(exc.code) != "401":
                raise
            account_ops.login_account(db, account)
            kite = _kite(db, account, probe=False)
            result = provider.check_payment(kite, order)
    except ApiError as exc:
        if exc.retryable:
            # 未取得渠道结果（限流/代理/网络/上游5xx/坏信封）；不能误标支付失败。
            return {"status": "pending", "order_no": order.order_no, "message": exc.message}
        order.status = OrderStatus.failed.value
        order.error_msg = str(exc)
        db.commit()
        return {"status": "failed", "order_no": order.order_no, "message": str(exc)}

    return_code = str(result.get("return_code") or "")
    result_code = str(result.get("result_code") or "")
    raw_result = result.get("raw") or {}
    order.upstream_result_code = result_code or return_code

    if return_code != "0000":
        order.status = OrderStatus.failed.value
        order.error_msg = raw_result.get("returnMsg") or result.get("message") or "渠道返回失败"
        db.commit()
        return {"status": "failed", "order_no": order.order_no,
                "message": order.error_msg, "upstream": raw_result}

    if result_code in ("P000", "9997"):
        order.status = OrderStatus.pending.value
        db.commit()
        return {"status": "pending", "order_no": order.order_no,
                "message": "渠道处理中，请稍后再点一次（后台也会自动轮询）",
                "upstream": raw_result}

    if result_code != "0000":
        order.status = OrderStatus.failed.value
        order.error_msg = raw_result.get("resultMsg") or result.get("message") or f"渠道返回 {result_code}"
        db.commit()
        return {"status": "failed", "order_no": order.order_no,
                "message": order.error_msg, "upstream": raw_result}

    # resultCode == 0000 → 二次确认订单已生效
    detail: dict = {}
    for attempt in range(3):
        try:
            detail = provider.order_detail(kite, order.order_no) or {}
        except ApiError as exc:
            if str(exc.code) == "429":
                break
        else:
            if str(detail.get("order_status")) == "2":
                break
        detail = {}  # 未确认的详情不能提供号码的有效期。
        if attempt < 2:
            time.sleep(1.5 if attempt == 0 else 3.0)

    order.status = OrderStatus.paid.value
    order.paid_at = account_ops.local_naive()
    order.channel_amount = float(detail.get("channel_amount") or order.channel_amount or 0) \
        or order.channel_amount
    order.channel_currency = detail.get("channel_currency") or order.channel_currency
    number = _activate_number(db, order, detail)
    order.number_id = number.id
    db.commit()

    # 激活后交给私有轮询队列（restart_schedule 按号码 provider 分窗口：
    # Dial 5-15s，kitesim 25-45s）。
    sms_service.restart_schedule(number.id)

    return _paid_payload(order, number, detail)


def _paid_payload(order: Order, number: Number | None, detail: dict | None = None) -> dict:
    now = shanghai_now()
    provider = _provider(order=order)
    return {
        "status": "paid",
        "provider": provider.id,
        "order_no": order.order_no,
        "paid_at": order.paid_at.isoformat() if order.paid_at else None,
        "channel_amount": order.channel_amount,
        "channel_currency": order.channel_currency,
        "upstream": {
            "result_code": order.upstream_result_code,
            "pay_time": (detail or {}).get("pay_time"),
        },
        "number": {
            "id": number.id if number else None,
            "phone_number": number.phone_number if number else order.phone_number,
            "phone_display": number.phone_display if number else None,
            "country_code": number.country_code if number else None,
            "provider": number.provider if number else provider.id,
            "assignment": provider.assignment_for_country(number.country_code)
            if number else None,
            "status": number.effective_status(now) if number else None,
            **(number.validity(now) if number else expiry_fields(None, now)),
            "is_public": number.is_public if number else None,
            "public_slug": number.public_slug if number else None,
        },
    }


def _try_cancel_upstream(db: Session, order: Order) -> None:
    account = db.get(Account, order.account_id)
    if not account:
        return
    try:
        provider = _provider(account, order)
        kite = account_ops.get_client(account)
        detail = provider.order_detail(kite, order.order_no)
        if detail and detail.get("id") and int(detail.get("order_status") or 0) == 1:
            provider.cancel_order(kite, detail["id"])
    except Exception as exc:
        log.warning("上游取消订单失败 %s: %s", order.order_no, exc)


def cancel_order(db: Session, order_no: str) -> dict:
    order = db.query(Order).filter(Order.order_no == order_no).first()
    if not order:
        raise OrderError("NOT_FOUND", "订单不存在")
    if order.status == OrderStatus.paid.value:
        raise OrderError("CONFLICT", "订单已支付，不能取消")
    _try_cancel_upstream(db, order)
    order.status = OrderStatus.cancelled.value
    number = db.get(Number, order.number_id) if order.number_id else None
    if number and number.status == NumberStatus.unpaid.value:
        number.status = NumberStatus.released.value
    db.commit()
    return {"status": "cancelled", "order_no": order.order_no}


def regenerate_pay_url(db: Session, order_no: str) -> dict:
    """payment/create 不幂等：会新建渠道单，旧链接作废。"""
    order = db.query(Order).filter(Order.order_no == order_no).first()
    if not order:
        raise OrderError("NOT_FOUND", "订单不存在")
    if order.status == OrderStatus.paid.value:
        raise OrderError("CONFLICT", "订单已支付")
    account = db.get(Account, order.account_id)
    provider = _provider(account, order)
    kite = _kite(db, account)
    try:
        pay = provider.create_payment(kite, order_no=order.order_no,
                                      amount=order.amount,
                                      pay_method_id=order.pay_method_id)
    except ApiError as exc:
        if str(exc.code) == "NO_PAY_METHOD":
            raise OrderError("NO_PAY_METHOD", "支付方式不可用") from exc
        raise OrderError(str(exc.code),
                         exc.message if "支付单创建失败" in exc.message
                         else f"支付单创建失败：{exc.message}") from exc
    order.pay_url = pay["pay_url"]
    order.pay_form_html = pay.get("pay_form_html")
    order.out_trans_no = pay.get("out_trans_no")
    order.out_trade_no = pay.get("out_trade_no")
    order.channel_amount = pay.get("channel_amount") or order.channel_amount
    order.channel_currency = pay.get("channel_currency") or order.channel_currency
    order.status = OrderStatus.pending.value
    db.commit()
    return {"provider": provider.id, "order_no": order.order_no,
            "pay_url": order.pay_url, "out_trans_no": order.out_trans_no}
