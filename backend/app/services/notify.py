"""Telegram 推送（PROMPT.md §12）。"""
from __future__ import annotations

import html
import logging
import time

import httpx
from sqlalchemy.orm import Session

from . import settings_store

log = logging.getLogger("kaoqysms.notify")


def _cfg():
    return (settings_store.get_bool("tg_enabled", False),
            settings_store.get("tg_bot_token") or "",
            str(settings_store.get("tg_chat_id") or ""))


def send(text: str, retries: int = 2) -> bool:
    enabled, token, chat_id = _cfg()
    if not enabled or not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text[:4000],
               "parse_mode": "HTML", "disable_web_page_preview": True}
    for attempt in range(retries + 1):
        try:
            resp = httpx.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                return True
            log.warning("TG 发送失败 status=%s body=%s", resp.status_code, resp.text[:200])
        except httpx.HTTPError as exc:
            log.warning("TG 网络错误: %s", exc)
        time.sleep([1, 3, 7][min(attempt, 2)])
    return False


def push_sms(db: Session, number, sms) -> bool:
    if not settings_store.get_bool("tg_on_sms", True):
        return False
    label = number.label or number.phone_display
    head = f"\U0001F4E9 <b>{html.escape(str(label))}</b> {html.escape(number.phone_display)}"
    body = html.escape(sms.content or "")
    if sms.code:
        head = f"\U0001F511 验证码：<code>{html.escape(sms.code)}</code>\n" + head
    text = f"{head}\n\n{body}\n\n<i>{html.escape(str(sms.sender or ''))} · " \
           f"{html.escape(str(sms.send_time or ''))}</i>"
    ok = send(text)
    if ok:
        sms.pushed_at = __import__("datetime").datetime.utcnow()
        db.commit()
    return ok


def push_order_paid(db: Session, order, number) -> bool:
    if not settings_store.get_bool("tg_on_order_paid", True):
        return False
    text = (f"✅ 支付成功\n订单 <code>{html.escape(order.order_no)}</code>\n"
            f"号码 {html.escape(number.phone_display if number else order.phone_number)}\n"
            f"实付 {order.channel_amount or ''} {order.channel_currency or ''}")
    return send(text)


def push_register(db: Session, account) -> bool:
    if not settings_store.get_bool("tg_on_register", True):
        return False
    text = (f"\U0001F195 账号注册成功\n{html.escape(account.email)}\n"
            f"userId <code>{account.kitesim_user_id}</code>")
    return send(text)


def push_error(db: Session, module: str, error: str) -> bool:
    if not settings_store.get_bool("tg_on_error", True):
        return False
    return send(f"⚠️ {html.escape(module)} 失败\n{html.escape(error)[:1500]}")


def send_test() -> bool:
    return send("✅ kaoqySMS 测试消息：配置成功")
