"""ORM 模型（对应 PROMPT.md §5）。"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .expiry import expiry_fields, is_expired


def utcnow() -> datetime:
    # 统一用 naive UTC（SQLite 存的就是 naive），避免 aware/naive 比较报错
    return datetime.now(timezone.utc).replace(tzinfo=None)


def nanoid(n: int = 12) -> str:
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "".join(alphabet[b % len(alphabet)] for b in uuid.uuid4().bytes)[:n]


class AccountStatus(str, enum.Enum):
    active = "active"
    need_relogin = "need_relogin"
    banned = "banned"
    disabled = "disabled"


class RegisterState(str, enum.Enum):
    none = "none"
    fetching_mail = "fetching_mail"
    mail_created = "mail_created"
    code_sent = "code_sent"
    code_received = "code_received"
    signed_up = "signed_up"
    logged_in = "logged_in"
    failed = "failed"


class NumberStatus(str, enum.Enum):
    selected = "selected"
    unpaid = "unpaid"
    paid = "paid"
    active = "active"
    expired = "expired"
    released = "released"
    refunded = "refunded"


class OrderStatus(str, enum.Enum):
    created = "created"
    pending = "pending"
    paid = "paid"
    expired = "expired"
    cancelled = "cancelled"
    failed = "failed"


class Admin(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Mailbox(Base):
    __tablename__ = "mailboxes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    address: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    jwt_enc: Mapped[str] = mapped_column(Text, default="")
    provider: Mapped[str] = mapped_column(String(32), default="cf_temp_mail")
    status: Mapped[str] = mapped_column(String(16), default="available")
    used_by_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_enc: Mapped[str] = mapped_column(Text, default="")
    kitesim_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_enc: Mapped[str] = mapped_column(Text, default="")
    token_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=AccountStatus.active.value, index=True)
    register_state: Mapped[str] = mapped_column(String(24), default=RegisterState.none.value)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    balance: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_keepalive_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    numbers: Mapped[list[Number]] = relationship(back_populates="account")


class Number(Base):
    __tablename__ = "numbers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    country_code: Mapped[str] = mapped_column(String(8), default="CA")
    phone_number: Mapped[str] = mapped_column(String(32), index=True)
    phone_display: Mapped[str] = mapped_column(String(32), default="")
    order_no: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    package_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=NumberStatus.active.value, index=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    public_slug: Mapped[str] = mapped_column(String(24), unique=True, default=lambda: nanoid(12))
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    expire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sms_count: Mapped[int] = mapped_column(Integer, default=0)
    last_sms_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    account: Mapped[Account] = relationship(back_populates="numbers")
    sms: Mapped[list[Sms]] = relationship(back_populates="number", cascade="all, delete-orphan")

    def effective_status(self, now: datetime) -> str:
        if self.status == NumberStatus.active.value and is_expired(self.expire_at, now):
            return NumberStatus.expired.value
        return self.status

    def validity(self, now: datetime) -> dict:
        # 旧版本可能把待支付截止写进了号码列，不能当作服务期展示。
        expiry = None if self.status in (NumberStatus.selected.value, NumberStatus.unpaid.value) \
            else self.expire_at
        return expiry_fields(expiry, now)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    number_id: Mapped[int | None] = mapped_column(ForeignKey("numbers.id"), nullable=True)
    phone_number: Mapped[str] = mapped_column(String(32), index=True)
    order_no: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    package_id: Mapped[str] = mapped_column(String(32), default="")
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    channel_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    channel_currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    pay_method_id: Mapped[int] = mapped_column(Integer, default=2)
    pay_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    pay_form_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    out_trans_no: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    out_trade_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=OrderStatus.created.value, index=True)
    upstream_result_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    expire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Sms(Base):
    __tablename__ = "sms"
    __table_args__ = (UniqueConstraint("number_id", "remote_id", name="uq_sms_number_remote"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    number_id: Mapped[int] = mapped_column(ForeignKey("numbers.id"), index=True)
    remote_id: Mapped[str] = mapped_column(String(64))
    sender: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receiver: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content: Mapped[str] = mapped_column(Text, default="")
    code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    send_time: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    number: Mapped[Number] = relationship(back_populates="sms")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(32), default="system")
    action: Mapped[str] = mapped_column(String(64), index=True)
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
