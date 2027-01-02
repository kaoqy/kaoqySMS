"""经上游号码发送短信（Dial sms_send）与发信箱。

权限口径（路由层判定，本模块只执行）：
- 公开号码：登录站点用户可发；未登录拦截。
- 私有号码：仅持有者（owner）或管理员可发。
- 管理员：任意生效号码可发。

配额口径：每上游账号（Account）共 50 条，所有发送者（管理员/持有者/
公开号码登录用户）合并计数；上游拒绝的失败记录保留在发信箱但不占配额。
"""
from __future__ import annotations

import secrets

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..db import begin_serial_write
from ..errors import fail
from ..expiry import shanghai_now
from ..models import Account, Number, Sms
from ..providers import ApiError, get_provider
from . import account_ops


def provider_can_send(provider_id: str | None) -> bool:
    """provider 是否支持发信（kitesim 不支持，前端据此隐藏入口）。"""
    try:
        return get_provider(provider_id or "kitesim").supports("sms_send")
    except ApiError:
        return False


def quota(used: int) -> dict:
    from ..providers.dial.client import SEND_QUOTA_PER_ACCOUNT

    limit = SEND_QUOTA_PER_ACCOUNT
    return {"used": used, "limit": limit, "remaining": max(0, limit - used)}


def outbound_count(db: Session, account_id: int) -> int:
    """该上游账号已占配额的发信数（失败不计，旧行 send_status 为空计入）。"""
    return (db.query(func.count(Sms.id)).join(Number, Sms.number_id == Number.id)
            .filter(Number.account_id == account_id,
                    Sms.direction == "outbound",
                    or_(Sms.send_status.is_(None),
                        Sms.send_status != "failed")).scalar()) or 0


def outbound_counts(db: Session, account_ids: set[int]) -> dict[int, int]:
    if not account_ids:
        return {}
    return dict(
        db.query(Number.account_id, func.count(Sms.id))
        .join(Sms, Sms.number_id == Number.id)
        .filter(Number.account_id.in_(account_ids),
                Sms.direction == "outbound",
                or_(Sms.send_status.is_(None), Sms.send_status != "failed"))
        .group_by(Number.account_id).all())


def send(db: Session, number: Number, to_raw: str, content_raw: str,
         *, sender_user_id: int | None) -> dict:
    """发送一条短信并落库 outbound。调用方已完成权限判定。

    预占一行（send_status=sending）再打上游：并发发送也不会突破配额；
    上游拒绝时该行标记 failed 保留在发信箱，不占配额。
    """
    from ..providers.dial.client import SEND_QUOTA_PER_ACCOUNT, normalize_e164

    if number.effective_status(shanghai_now()) != "active":
        fail(409, "CONFLICT", "只有生效中的号码可以发送短信")
    if not provider_can_send(number.provider):
        fail(422, "PROVIDER_UNSUPPORTED",
             f"上游 {number.provider or 'kitesim'} 不支持发送短信")
    account = db.get(Account, number.account_id)
    if not account:
        fail(404, "NOT_FOUND", "号码所属账号不存在")
    try:
        plugin = account_ops.provider_for(account)
        plugin.require("sms_send")
    except ApiError as exc:
        fail(422, str(exc.code), exc.message)
    if not number.upstream_id:
        fail(409, "CONFLICT", "该号码缺少上游号码 id，请先同步号码")
    try:
        to = normalize_e164(to_raw)
    except ApiError as exc:
        fail(422, str(exc.code), exc.message)
    content = content_raw.strip()
    if not content:
        fail(422, "VALIDATION", "短信内容不能为空")

    db.rollback()
    begin_serial_write(db)
    used = outbound_count(db, account.id)
    if used >= SEND_QUOTA_PER_ACCOUNT:
        db.rollback()
        fail(409, "SMS_SEND_QUOTA_EXCEEDED",
             f"该上游账号已达发短信配额（{SEND_QUOTA_PER_ACCOUNT} 条/账号）")
    row = Sms(number_id=number.id, direction="outbound",
              remote_id=f"out-{secrets.token_hex(12)}",
              sender=number.phone_number, receiver=to, content=content,
              code=None, was_public=False, owner_user_id=sender_user_id,
              send_status="sending")
    db.add(row)
    db.commit()
    row_id = row.id

    try:
        client = account_ops.get_client(account)
        result = plugin.send_sms(client, number.upstream_id, to, content)
    except ApiError as exc:
        db.query(Sms).filter(Sms.id == row_id).update(
            {Sms.send_status: "failed"}, synchronize_session=False)
        db.commit()
        status = 429 if str(exc.code) == "429" else \
            422 if exc.category == "validation" else 502
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        fail(status, str(exc.code) if status != 502 else "UPSTREAM_ERROR",
             f"发送失败：{exc.message}", headers=headers)
    updates = {Sms.send_status: str(result.get("status") or "sent")[:16]}
    if result.get("remote_id"):
        # 上游 id 可能与已入库行冲突（极小概率）：冲突时保留本地预占 id。
        clash = (db.query(Sms.id)
                 .filter(Sms.number_id == number.id,
                         Sms.remote_id == str(result["remote_id"]),
                         Sms.id != row_id).first())
        if not clash:
            updates[Sms.remote_id] = str(result["remote_id"])
    db.query(Sms).filter(Sms.id == row_id).update(
        updates, synchronize_session=False)
    db.commit()
    return {"id": row_id, "remote_id": result.get("remote_id"),
            "status": updates[Sms.send_status],
            "to": to, "from": number.phone_number,
            "sms_send_quota": quota(outbound_count(db, account.id))}


def serialize_outbox(row: Sms, number: Number | None,
                     sender_username: str | None = None) -> dict:
    return {
        "id": row.id,
        "number_id": row.number_id,
        "phone_number": number.phone_number if number else row.sender,
        "phone_display": (number.phone_display or number.phone_number)
        if number else row.sender,
        "provider": (number.provider or "kitesim") if number else None,
        "receiver": row.receiver,
        "content": row.content,
        "status": row.send_status or "sent",
        "sender_username": sender_username,
        "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
    }
