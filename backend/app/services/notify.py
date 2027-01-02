"""One deployment-wide Telegram bot; only verified recipients and explicitly selected SMS."""
from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from threading import Lock

import httpx
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..expiry import SHANGHAI, shanghai_now, storage_time
from ..models import (
    Number,
    Order,
    OrderStatus,
    Sms,
    TelegramBinding,
    TelegramReport,
    User,
    UserRedemption,
    utcnow,
)
from ..upstream_throttle import UpstreamCooldown, UpstreamThrottle, retry_after_delay
from . import settings_store

log = logging.getLogger("kaoqysms.notify")
sms_delivery_guard = Lock()  # 同进程内，公开开关不会插入一次短信发送的可见性检查和提交之间。
_gate = UpstreamThrottle(lambda: (100, 2))
_TOKEN = re.compile(r"[0-9]{5,16}:[A-Za-z0-9_-]{18,100}")
_BOT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{4,31}")
_ADMIN_CHAT = re.compile(r"(?:-?[1-9][0-9]{0,15}|@[A-Za-z][A-Za-z0-9_]{4,31})")


@dataclass(frozen=True)
class BotConfig:
    token: str = field(repr=False)
    username: str | None = None
    admin_chat: str = ""
    daily_report: bool = False
    number_ids: frozenset[int] = frozenset()

    @property
    def bot_id(self) -> str:
        return self.token.partition(":")[0]


def valid_token(token: str) -> bool:
    return _TOKEN.fullmatch(token) is not None


def valid_username(username: str) -> bool:
    return _BOT_NAME.fullmatch(username) is not None


def valid_admin_chat(value: str) -> bool:
    return _ADMIN_CHAT.fullmatch(value) is not None and (value.startswith("@") or abs(int(value)) < 2**52)


def shared_bot() -> BotConfig | None:
    values = settings_store.all_values(mask=False)
    token = str(values.get("tg_bot_token") or "")
    if str(values.get("tg_enabled")).lower() not in ("true", "1", "yes", "on") or not valid_token(token):
        return None
    username = str(values.get("tg_bot_username") or "")
    chat = str(values.get("tg_chat_id") or "")
    ids = values.get("tg_sms_number_ids")
    return BotConfig(token, username if valid_username(username) else None, chat if valid_admin_chat(chat) else "",
                     str(values.get("tg_daily_report")).lower() in ("true", "1", "yes", "on"),
                     frozenset(n for n in ids if type(n) is int and 0 < n < 2**53) if isinstance(ids, list) else frozenset())


class _HideTelegramURL(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return "api.telegram.org/bot" not in record.getMessage()


logging.getLogger("httpx").addFilter(_HideTelegramURL())


def send_via(token: str, chat_id: str, text: str) -> bool:
    if not valid_token(token) or not valid_admin_chat(chat_id):
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id if chat_id.startswith("@") else int(chat_id), "text": text,
               "parse_mode": "HTML", "disable_web_page_preview": True, "protect_content": True}
    try:
        with _gate.slot():
            resp = httpx.post(url, json=payload, timeout=8, follow_redirects=False, trust_env=False)
            if resp.status_code == 200 and resp.json().get("ok") is True:
                return True
            if resp.status_code == 429:
                _gate.cool_down(retry_after_delay(resp.headers.get("Retry-After")))
            log.warning("TG 发送失败 status=%s", resp.status_code)
    except UpstreamCooldown:
        pass
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        log.warning("TG 请求异常 (%s)", type(exc).__name__)
    return False


def push_sms(db: Session, number: Number, sms: Sms) -> bool:
    """Call after committing new SMS. Recheck privacy/ownership and dedupe by recipient."""
    number_id, sms_id = number.id, sms.id
    with sms_delivery_guard:
        bot = shared_bot()
        if bot is None:
            return False
        db.rollback()
        number = db.get(Number, number_id, populate_existing=True)
        sms = db.get(Sms, sms_id, populate_existing=True)
        if (number is None or sms is None or sms.number_id != number_id or number.is_public
                or sms.was_public or number.effective_status(shanghai_now()) != "active"):
            return False
        admin_chat = bot.admin_chat if number_id in bot.number_ids and sms.pushed_at is None else ""
        owner_chat = ""
        if sms.owner_user_id is not None and number.owner_user_id == sms.owner_user_id and sms.owner_pushed_at is None:
            owner = db.get(User, sms.owner_user_id)
            binding = db.get(TelegramBinding, sms.owner_user_id)
            if owner and owner.status == "active" and binding and binding.bot_id == bot.bot_id:
                owner_chat = binding.chat_id
        if not admin_chat and not owner_chat:
            return False
        phone = html.escape((number.phone_display or number.phone_number)[:32])
        sender = html.escape((sms.sender or "未知发送方")[:64])
        content = sms.content or ""
        preview = html.escape(content[:2900] + ("…" if len(content) > 2900 else ""))
        text = f"<b>kaoqySMS · 新短信</b>\n号码：{phone}\n发送方：{sender}\n\n{preview}"
        db.rollback()
        delivered = False
        for chat in dict.fromkeys([admin_chat, owner_chat]):
            if not chat:
                continue
            if send_via(bot.token, chat, text):
                current = db.get(Sms, sms_id)
                stamp = utcnow()
                if chat == admin_chat:
                    current.pushed_at = stamp
                if chat == owner_chat:
                    current.owner_pushed_at = stamp
                db.commit()
                delivered = True
        return delivered


def send_test() -> bool:
    bot = shared_bot()
    return bool(bot and bot.admin_chat and send_via(bot.token, bot.admin_chat, "kaoqySMS · 管理端连通测试"))


def daily_report(db: Session, day: date | None = None) -> bool:
    """Previous Shanghai day; counts only. Reserve one send attempt per date."""
    bot = shared_bot()
    if not bot or not bot.daily_report or not bot.admin_chat:
        return False
    day = day if day is not None else shanghai_now().date() - timedelta(days=1)
    key = day.isoformat()
    if db.get(TelegramReport, key) is not None:
        return False
    start = datetime.combine(day, time.min, SHANGHAI)
    end = start + timedelta(days=1)
    start_utc = start.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end.astimezone(timezone.utc).replace(tzinfo=None)
    messages = db.query(Sms).filter(Sms.fetched_at >= start_utc, Sms.fetched_at < end_utc,
                                   Sms.direction == "inbound",
                                   Sms.was_public.is_(False)).join(Number).filter(Number.is_public.is_(False)).count()
    # paid_at 在历史数据中沿用上海裸时间。
    paid = db.query(Order).filter(Order.status == OrderStatus.paid.value, Order.paid_at >= storage_time(start),
                                  Order.paid_at < storage_time(end)).count()
    redeemed = db.query(UserRedemption).filter(UserRedemption.created_at >= start_utc,
                                               UserRedemption.created_at < end_utc).count()
    active = db.query(Number.id).filter(Number.status == "active", Number.is_public.is_(False),
                                       or_(Number.expire_at.is_(None), Number.expire_at > storage_time(shanghai_now()))).count()
    report = TelegramReport(day=key)
    db.add(report)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    text = (f"<b>kaoqySMS · 日报</b>\n{key}（上海时间）\n"
            f"入库私有短信：{messages}\n确认付款：{paid}\n用户兑换：{redeemed}\n当前生效私有号码：{active}")
    if not send_via(bot.token, bot.admin_chat, text):
        return False
    report.sent_at = utcnow()
    db.commit()
    return True


def renewal_requested(phone: str, username: str, days: int, user_expire_at: str) -> bool:
    """用户在前台续期后立即提醒管理员去上游完成真实续费。"""
    bot = shared_bot()
    if not bot or not bot.admin_chat:
        return False
    text = ("<b>kaoqySMS · 用户已续期，请真实续费</b>\n"
            f"号码：{html.escape((phone or '')[:32])}\n"
            f"用户：{html.escape((username or '')[:32])}\n"
            f"本次增加：{int(days)} 天\n"
            f"站点使用期至：{html.escape((user_expire_at or '—')[:40])}\n"
            "上游的真实到期时间不会随用户续期改变，请在后台核对该号码并完成续费。")
    return send_via(bot.token, bot.admin_chat, text)


def upstream_renewal_report(db: Session) -> bool:
    """每日汇总：用户使用期已超过上游真实服务期，或上游即将到期的号码。"""
    if not settings_store.get_bool("renewal_reminder_enabled", True):
        return False
    bot = shared_bot()
    if not bot or not bot.admin_chat:
        return False
    now = shanghai_now()
    filters = (
        Number.owner_user_id.is_not(None), Number.expire_at.is_not(None),
        or_(Number.expire_at <= storage_time(now),
            and_(Number.user_expire_at.is_not(None), Number.user_expire_at > Number.expire_at)),
    )
    total = db.query(Number.id).filter(*filters).count()
    if not total:
        return False
    rows = (db.query(Number, User.username).join(User, User.id == Number.owner_user_id)
            .filter(*filters).order_by(Number.expire_at).limit(15).all())
    lines = []
    for number, username in rows:
        phone = html.escape(number.phone_display or number.phone_number)
        lines.append(f"· #{number.id} {phone}（{html.escape(username or '')}）"
                     f" 上游 {number.expire_at:%m-%d} / 使用期 "
                     f"{(number.user_expire_at.strftime('%m-%d') if number.user_expire_at else '—')}")
    tail = f"\n其余 {total - len(rows)} 个请到后台查看。" if total > len(rows) else ""
    text = ("<b>kaoqySMS · 真实续费提醒</b>\n"
            f"共有 {total} 个已分配号码需要核对上游服务期：\n" + "\n".join(lines) + tail +
            "\n用户续期只在站点侧延长使用期，请到上游完成真实续费。")
    return send_via(bot.token, bot.admin_chat, text)
