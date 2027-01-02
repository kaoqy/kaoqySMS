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
    false,
    true,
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
    # Dial guided 注册（v0.4.0）：管理员逐步推进的 pending 状态。
    dial_pending_coupon = "dial_pending_coupon"
    dial_awaiting_email_code = "dial_awaiting_email_code"
    dial_awaiting_phone = "dial_awaiting_phone"
    dial_awaiting_sms_code = "dial_awaiting_sms_code"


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


class User(Base):
    __tablename__ = "site_users"
    __table_args__ = (
        UniqueConstraint("oauth_issuer", "oauth_subject", name="uq_site_users_oauth_identity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    password_set: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    auth_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    oauth_issuer: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    oauth_subject: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class OAuthState(Base):
    __tablename__ = "oauth_states"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    verifier: Mapped[str] = mapped_column(String(128))
    nonce: Mapped[str] = mapped_column(String(64))
    redirect_uri: Mapped[str] = mapped_column(String(512))
    next_path: Mapped[str] = mapped_column(String(255), default="/me")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class TelegramBinding(Base):
    __tablename__ = "telegram_bindings"

    user_id: Mapped[int] = mapped_column(ForeignKey("site_users.id", ondelete="CASCADE"), primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(64), unique=True)
    bot_id: Mapped[str] = mapped_column(String(16))
    verified_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class TelegramChallenge(Base):
    __tablename__ = "telegram_challenges"

    user_id: Mapped[int] = mapped_column(ForeignKey("site_users.id", ondelete="CASCADE"), primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(64))
    bot_id: Mapped[str] = mapped_column(String(16))
    code_digest: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    attempts_left: Mapped[int] = mapped_column(Integer, default=5, server_default="5")


class TelegramReport(Base):
    __tablename__ = "telegram_reports"

    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Proxy(Base):
    __tablename__ = "proxies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(96))
    scheme: Mapped[str] = mapped_column(String(16), default="socks5", server_default="socks5")
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(Integer)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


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
    # 上游插件 id（providers 注册表）；旧数据迁移回填 kitesim。
    provider: Mapped[str] = mapped_column(String(32), default="kitesim",
                                          server_default="kitesim", index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_enc: Mapped[str] = mapped_column(Text, default="")
    # 插件声明的 secret/extra 账号字段（JSON 后 Fernet 加密），如 Dial api_key、
    # guided 注册的 registrationId/verificationId。绝不存明文、绝不进审计日志。
    provider_fields_enc: Mapped[str] = mapped_column(Text, default="",
                                                     server_default="")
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

    proxy_id: Mapped[int | None] = mapped_column(ForeignKey("proxies.id"), nullable=True, index=True)

    numbers: Mapped[list[Number]] = relationship(back_populates="account")


class Number(Base):
    __tablename__ = "numbers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="kitesim",
                                          server_default="kitesim", index=True)
    country_code: Mapped[str] = mapped_column(String(8), default="CA")
    phone_number: Mapped[str] = mapped_column(String(32), index=True)
    phone_display: Mapped[str] = mapped_column(String(32), default="")
    order_no: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 上游号码 id（Dial numberId 等非订单型上游）；短信轮询/发送以它为准，
    # 与 kitesim 的 order_id 二选一即可轮询。
    upstream_id: Mapped[str | None] = mapped_column(String(64), nullable=True,
                                                    index=True)
    package_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default=NumberStatus.active.value, index=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    public_slug: Mapped[str] = mapped_column(String(24), unique=True, default=lambda: nanoid(12))
    label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 上游（KiteSim）真实服务期：只给管理员看，前台从不展示这个时间。
    expire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 站点用户按月计费的使用期：兑换/续期时独立计算，与上游到期时间分开。
    user_expire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sms_count: Mapped[int] = mapped_column(Integer, default=0)
    # 累计向上游查询次数（公开按需刷新 + 私有后台轮询 + 手动刷新）。
    poll_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # 连续未取到新短信的轮询次数，用于把空闲号码的间隔推到窗口上限，减少流量。
    idle_polls: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_sms_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("site_users.id"), nullable=True, index=True)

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
    provider: Mapped[str] = mapped_column(String(32), default="kitesim",
                                          server_default="kitesim", index=True)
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
    # inbound=收到的短信（公开/用户可见）；outbound=经上游发出的短信，
    # 只在发信箱（发送者本人/管理员）可见，公开与收件查询必须过滤掉。
    # outbound 时 owner_user_id 是发送者（管理员发送为 NULL）。
    direction: Mapped[str] = mapped_column(String(16), default="inbound",
                                           server_default="inbound", index=True)
    # outbound 发送状态：sending/sent/queued/failed；inbound 与旧行为 NULL。
    send_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    remote_id: Mapped[str] = mapped_column(String(64))
    sender: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receiver: Mapped[str | None] = mapped_column(String(64), nullable=True)
    content: Mapped[str] = mapped_column(Text, default="")
    code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    send_time: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("site_users.id"), nullable=True, index=True)
    owner_pushed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    was_public: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    number: Mapped[Number] = relationship(back_populates="sms")


class RedeemCode(Base):
    __tablename__ = "redeem_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # code 存高熵短码的 SHA-256，显示只用 code_masked。运营者也无法取回明文。
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    code_masked: Mapped[str] = mapped_column(String(32), default="")
    package_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    credit: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    used_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    max_uses: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    disabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UserRedemption(Base):
    __tablename__ = "user_redemptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("site_users.id"), index=True)
    code_id: Mapped[int] = mapped_column(ForeignKey("redeem_codes.id"), index=True)
    number_id: Mapped[int | None] = mapped_column(ForeignKey("numbers.id"), nullable=True, index=True)
    order_no: Mapped[str] = mapped_column(String(32), unique=True, default=lambda: "SD-" + uuid.uuid4().hex[:24])
    kind: Mapped[str] = mapped_column(String(16), default="redeem", server_default="redeem")
    days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 本次兑换/续期结束后的用户使用期快照；与上游 KiteSim 到期时间无关。
    expire_after: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ApiKey(Base):
    """站点用户创建的 MCP / API 凭据。只存 SHA-256，明文仅在创建时返回一次。"""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("site_users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(48))
    prefix: Mapped[str] = mapped_column(String(16), default="")
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # None 表示该用户名下全部号码（含以后新兑换的）；列表表示仅限这些号码。
    number_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    request_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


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
