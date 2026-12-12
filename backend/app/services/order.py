"""下单与支付判定（PROMPT.md §8.6）。"""
from __future__ import annotations

import json
import logging
import time
from datetime import timedelta

from sqlalchemy.orm import Session

from ..config import settings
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
from . import account_ops, notify, settings_store
from . import sms as sms_service
from .kitesim import ApiError, KitesimService, alipay_form, alipay_url

log = logging.getLogger("kaoqysms.order")

UPSTREAM_HINTS = {
    "9105": "该号码已被他人购买，请换一个号码",
    "9108": "该账号还有未支付订单，请先在订单页取消",
    "9116": "该账号已有生效中的号码（平台限制：一个账号一个号）",
    "0012": "支付参数签名失败（tradeInformation 必须是紧凑 JSON）",
}


class OrderError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _kite(db: Session, account: Account) -> KitesimService:
    kite = account_ops.get_client(account)
    try:
        kite.user_info()
    except ApiError as exc:
        if str(exc.code) == "401":
            account_ops.login_account(db, account)
            kite = account_ops.get_client(account)
        else:
            raise
    return kite


def create_order(db: Session, account: Account, phone_number: str, country: str = "CA",
                 package_id: str | None = None, pay_method_id: int | None = None,
                 ) -> dict:
    if account.status != "active":
        raise OrderError("ACCOUNT_DISABLED", "账号不可用，请先重新登录或启用")

    kite = _kite(db, account)

    packages = kite.number_packages(country, phone_number)
    if not packages:
        raise OrderError("NO_PACKAGE", "该号码没有可买套餐")
    pkg = None
    if package_id:
        pkg = next((p for p in packages if str(p["id"]) == str(package_id)), None)
    if pkg is None:
        pkg = min(packages, key=lambda p: float(p.get("buyPrice") or 0))

    try:
        upstream = kite.buy_number(country, phone_number, str(pkg["id"]))
    except ApiError as exc:
        raise OrderError(str(exc.code), UPSTREAM_HINTS.get(str(exc.code), exc.message)) from exc

    order_no = upstream["orderNo"]
    detail = kite.order_detail(order_no) or {}

    number = Number(
        account_id=account.id, country_code=country, phone_number=phone_number,
        phone_display=f"+{phone_number[0]} {phone_number[1:]}",
        order_no=order_no, order_id=detail.get("id"), package_id=str(pkg["id"]),
        status=NumberStatus.unpaid.value,
    )
    db.add(number)
    db.flush()

    method_id = int(pay_method_id or settings_store.get_int(
        "kitesim_pay_method_id", settings.kitesim_pay_method_id))
    methods = kite.pay_methods("H5")
    method = next((m for m in methods if int(m["id"]) == method_id), None)
    if method is None:
        raise OrderError("NO_PAY_METHOD", f"支付方式 {method_id} 不可用")

    body = KitesimService.build_payment_body(
        order_no=order_no,
        amount=float(upstream.get("paidAmount") or pkg.get("buyPrice") or 0),
        pay_method=method,
        goods_detail="number",
    )
    pay = kite.payment_create(body)
    if str(pay.get("returnCode")) != "0000":
        raise OrderError(str(pay.get("returnCode")),
                         f"支付单创建失败：{pay.get('returnMsg')}")

    pay_info = json.loads(pay["payInfo"])
    url = alipay_url(pay_info)
    form = alipay_form(pay_info)

    order = Order(
        account_id=account.id, number_id=number.id, phone_number=phone_number,
        order_no=order_no, order_id=detail.get("id"), package_id=str(pkg["id"]),
        amount=float(upstream.get("paidAmount") or 0), currency="USD",
        pay_method_id=method_id, pay_url=url, pay_form_html=form,
        out_trans_no=pay.get("outTransNo"), out_trade_no=pay_info.get("out_trade_no"),
        channel_amount=float(pay_info.get("total_fee") or 0) or None,
        channel_currency=pay_info.get("currency") or None,
        status=OrderStatus.pending.value,
        expire_at=(parse_upstream_time(detail.get("orderExpireTime"))
                   or parse_upstream_time(upstream.get("orderExpireTime"))
                   or (account_ops.local_naive() + timedelta(minutes=20))),
    )
    db.add(order)
    db.commit()
    log.info("下单成功 order=%s phone=%s", order_no, phone_number)

    return {
        "order_no": order_no,
        "order_id": detail.get("id"),
        "number_id": number.id,
        "phone_number": phone_number,
        "phone_display": number.phone_display,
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

    kite = _kite(db, account)

    packages = kite.number_packages(number.country_code, number.phone_number)
    if not packages:
        raise OrderError("NO_PACKAGE", "该号码暂无可续费套餐")
    pkg = None
    if package_id:
        pkg = next((p for p in packages if str(p["id"]) == str(package_id)), None)
    if pkg is None:
        pkg = min(packages, key=lambda p: float(p.get("buyPrice") or 0))

    try:
        upstream = kite.create_renewal_order(number.phone_number, str(pkg["id"]),
                                            number.country_code)
    except ApiError as exc:
        raise OrderError(str(exc.code), UPSTREAM_HINTS.get(str(exc.code), exc.message)) from exc

    order_no = upstream["orderNo"]
    amount = float(upstream.get("paidAmount") or upstream.get("originalAmount")
                   or pkg.get("buyPrice") or 0)

    method_id = int(pay_method_id or settings_store.get_int(
        "kitesim_pay_method_id", settings.kitesim_pay_method_id))
    methods = kite.pay_methods("H5")
    method = next((m for m in methods if int(m["id"]) == method_id), None)
    if method is None:
        raise OrderError("NO_PAY_METHOD", f"支付方式 {method_id} 不可用")

    body = KitesimService.build_payment_body(
        order_no=order_no, amount=amount, pay_method=method, goods_detail="number")
    pay = kite.payment_create(body)
    if str(pay.get("returnCode")) != "0000":
        raise OrderError(str(pay.get("returnCode")), f"支付单创建失败：{pay.get('returnMsg')}")

    pay_info = json.loads(pay["payInfo"])
    url = alipay_url(pay_info)

    order = Order(
        account_id=account.id, number_id=number.id, phone_number=number.phone_number,
        order_no=order_no, order_id=upstream.get("id"), package_id=str(pkg["id"]),
        amount=amount, currency=str(upstream.get("currency") or "USD"),
        pay_method_id=method_id, pay_url=url, pay_form_html=alipay_form(pay_info),
        out_trans_no=pay.get("outTransNo"), out_trade_no=pay_info.get("out_trade_no"),
        channel_amount=float(pay_info.get("total_fee") or 0) or None,
        channel_currency=pay_info.get("currency") or None,
        status=OrderStatus.pending.value,
        expire_at=(parse_upstream_time(upstream.get("orderExpireTime"))
                   or (account_ops.local_naive() + timedelta(minutes=20))),
    )
    db.add(order)
    db.commit()
    log.info("续费下单成功 order=%s phone=%s", order_no, number.phone_number)

    return {
        "order_no": order_no, "order_id": upstream.get("id"), "number_id": number.id,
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
    if number is None:
        number = Number(account_id=order.account_id, country_code="CA",
                        phone_number=order.phone_number,
                        phone_display=f"+{order.phone_number[0]} {order.phone_number[1:]}",
                        order_no=order.order_no)
        db.add(number)
    current = storage_time(number.expire_at) if number.expire_at is not None else None
    can_update = number.status not in (NumberStatus.released.value, NumberStatus.refunded.value)
    if can_update:
        candidate = service_expiry(detail)
        same_order = number.order_no in (None, order.order_no)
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

    try:
        kite = _kite(db, account)
        result = kite.payment_query(order.out_trans_no, "allinpay")
    except ApiError as exc:
        if str(exc.code) == "429":
            # 请求未取得渠道结果，不能把暂时限流当作支付失败。
            return {"status": "pending", "order_no": order.order_no, "message": "上游暂时限流"}
        order.status = OrderStatus.failed.value
        order.error_msg = str(exc)
        db.commit()
        return {"status": "failed", "order_no": order.order_no, "message": str(exc)}

    return_code = str(result.get("returnCode") or "")
    result_code = str(result.get("resultCode") or "")
    order.upstream_result_code = result_code or return_code

    if return_code != "0000":
        order.status = OrderStatus.failed.value
        order.error_msg = result.get("returnMsg") or "渠道返回失败"
        db.commit()
        return {"status": "failed", "order_no": order.order_no,
                "message": order.error_msg, "upstream": result}

    if result_code in ("P000", "9997"):
        order.status = OrderStatus.pending.value
        db.commit()
        return {"status": "pending", "order_no": order.order_no,
                "message": "渠道处理中，请稍后再点一次（后台也会自动轮询）",
                "upstream": result}

    if result_code != "0000":
        order.status = OrderStatus.failed.value
        order.error_msg = result.get("resultMsg") or f"渠道返回 {result_code}"
        db.commit()
        return {"status": "failed", "order_no": order.order_no,
                "message": order.error_msg, "upstream": result}

    # resultCode == 0000 → 二次确认订单已生效
    detail: dict = {}
    for attempt in range(3):
        try:
            detail = kite.order_detail(order.order_no) or {}
        except ApiError as exc:
            if str(exc.code) == "429":
                break
        else:
            if str(detail.get("orderStatus")) == "2":
                break
        detail = {}  # 未确认的详情不能提供号码的有效期。
        if attempt < 2:
            time.sleep(1.5 if attempt == 0 else 3.0)

    order.status = OrderStatus.paid.value
    order.paid_at = account_ops.local_naive()
    order.channel_amount = float(detail.get("channelPayAmount") or order.channel_amount or 0) \
        or order.channel_amount
    order.channel_currency = detail.get("channelCurrency") or order.channel_currency
    number = _activate_number(db, order, detail)
    order.number_id = number.id
    db.commit()

    try:
        sms_service.fetch_and_store(db, number, notify_new=True)
    except Exception as exc:                     # 短信失败不影响支付成功
        log.warning("支付后拉短信失败 %s: %s", number.id, exc)

    notify.push_order_paid(db, order, number)
    return _paid_payload(order, number, detail)


def _paid_payload(order: Order, number: Number | None, detail: dict | None = None) -> dict:
    now = shanghai_now()
    return {
        "status": "paid",
        "order_no": order.order_no,
        "paid_at": order.paid_at.isoformat() if order.paid_at else None,
        "channel_amount": order.channel_amount,
        "channel_currency": order.channel_currency,
        "upstream": {
            "result_code": order.upstream_result_code,
            "pay_time": (detail or {}).get("paymentTime"),
        },
        "number": {
            "id": number.id if number else None,
            "phone_number": number.phone_number if number else order.phone_number,
            "phone_display": number.phone_display if number else None,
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
        kite = account_ops.get_client(account)
        detail = kite.order_detail(order.order_no)
        if detail and detail.get("id") and int(detail.get("orderStatus") or 0) == 1:
            kite.delete_order(detail["id"])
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
    kite = _kite(db, account)
    methods = kite.pay_methods("H5")
    method = next((m for m in methods if int(m["id"]) == order.pay_method_id), None)
    if not method:
        raise OrderError("NO_PAY_METHOD", "支付方式不可用")
    body = KitesimService.build_payment_body(order_no=order.order_no, amount=order.amount,
                                             pay_method=method, goods_detail="number")
    pay = kite.payment_create(body)
    if str(pay.get("returnCode")) != "0000":
        raise OrderError(str(pay.get("returnCode")), pay.get("returnMsg") or "支付单创建失败")
    info = json.loads(pay["payInfo"])
    order.pay_url = alipay_url(info)
    order.pay_form_html = alipay_form(info)
    order.out_trans_no = pay.get("outTransNo")
    order.out_trade_no = info.get("out_trade_no")
    order.channel_amount = float(info.get("total_fee") or 0) or order.channel_amount
    order.channel_currency = info.get("currency") or order.channel_currency
    order.status = OrderStatus.pending.value
    db.commit()
    return {"order_no": order.order_no, "pay_url": order.pay_url,
            "out_trans_no": order.out_trans_no}
