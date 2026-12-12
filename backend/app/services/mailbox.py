"""temp-mail 建箱与取码（PROMPT.md §9）。

三种 provider：
    cf_admin_api  用管理员密码调 /admin/new_address（默认，无需 Turnstile）
    static_pool   预置 address:jwt 列表
    manual        后台手工录入（由 API 层直接写 mailboxes 表，此处不实现建箱）
"""
from __future__ import annotations

import html
import logging
import re
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config import settings
from . import settings_store

log = logging.getLogger("kaoqysms.mailbox")

UA_BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
CODE_RE = re.compile(r"\b(\d{6})\b")


class MailboxError(Exception):
    pass


@dataclass
class CreatedMailbox:
    address: str
    jwt: str
    provider: str = "cf_temp_mail"


class MailboxProvider(Protocol):
    name: str

    def create(self, name: str | None = None, domain: str | None = None) -> CreatedMailbox: ...

    def wait_code(self, jwt: str, timeout: int = 180) -> str | None: ...


def _admin_headers() -> dict[str, str]:
    pwd = settings_store.get("mail_admin_password") or settings.mail_admin_password
    header = str(settings_store.get("mail_admin_header") or "x-admin-auth").lower()
    headers = {"User-Agent": UA_BROWSER, "Accept": "application/json"}
    if not pwd:
        raise MailboxError("未配置 temp-mail 管理员密码（MAIL_ADMIN_PASSWORD）")
    if header == "authorization":
        headers["Authorization"] = f"Bearer {pwd}"
    else:
        headers[header] = pwd
    return headers


class CfAdminProvider:
    name = "cf_admin_api"

    def __init__(self, base: str | None = None, timeout: float = 20.0):
        self.base = (base or settings_store.get("mail_base") or settings.mail_base).rstrip("/")
        self.timeout = timeout

    def create(self, name: str | None = None, domain: str | None = None) -> CreatedMailbox:
        domain = domain or settings_store.get("mail_domain") or settings.mail_domain
        payload = {"name": name, "domain": domain, "enablePrefix": True}
        last: Exception | None = None
        for attempt in range(3):
            try:
                resp = httpx.post(f"{self.base}/admin/new_address", json=payload,
                                  headers=_admin_headers(), timeout=self.timeout)
                if resp.status_code == 401:
                    raise MailboxError("temp-mail 管理员密码无效（401）")
                resp.raise_for_status()
                data = resp.json()
                address, jwt_token = self._parse(data)
                if not address:
                    raise MailboxError(f"建箱响应里没有地址: {str(data)[:200]}")
                return CreatedMailbox(address=address, jwt=jwt_token or "", provider=self.name)
            except (httpx.HTTPError, MailboxError) as exc:
                last = exc
                time.sleep([1, 3, 7][attempt])
        raise MailboxError(f"建箱失败: {last}")

    @staticmethod
    def _parse(data: object) -> tuple[str | None, str | None]:
        """兼容不同版本：address/email/name + jwt/token/address_jwt。"""
        if not isinstance(data, dict):
            return None, None
        node = data.get("data") if isinstance(data.get("data"), dict) else data
        address = None
        for key in ("address", "email", "mail", "name"):
            v = node.get(key)
            if isinstance(v, str) and "@" in v:
                address = v
                break
        jwt_token = None
        for key in ("jwt", "token", "address_jwt", "access_token"):
            v = node.get(key)
            if isinstance(v, str) and v.count(".") >= 2:
                jwt_token = v
                break
        return address, jwt_token

    def wait_code(self, jwt: str, timeout: int = 180) -> str | None:
        if not jwt:
            raise MailboxError("没有邮箱 JWT，无法取信")
        deadline = time.time() + timeout
        delay = 3.0
        seen: set[int] = set()
        while time.time() < deadline:
            try:
                resp = httpx.get(f"{self.base}/api/parsed_mails?limit=20&offset=0",
                                 headers={"Authorization": f"Bearer {jwt}",
                                          "User-Agent": UA_BROWSER,
                                          "Accept": "application/json"},
                                 timeout=self.timeout)
                if resp.status_code == 429:
                    time.sleep(5)
                    continue
                resp.raise_for_status()
                for mail in resp.json().get("results", []):
                    mid = mail.get("id")
                    if mid in seen:
                        continue
                    seen.add(mid)
                    body = (mail.get("text") or "") + "\n" + html.unescape(mail.get("html") or "")
                    hit = CODE_RE.search(body)
                    if hit:
                        log.info("收到验证码邮件 id=%s subject=%s", mid, mail.get("subject"))
                        return hit.group(1)
            except httpx.HTTPError as exc:
                log.warning("取信失败: %s", exc)
            time.sleep(delay)
            delay = min(10.0, delay * 1.5)
        return None


class StaticPoolProvider:
    name = "static_pool"

    def create(self, name: str | None = None, domain: str | None = None) -> CreatedMailbox:
        raw = settings_store.get("mail_static_pool") or settings.mail_static_pool or ""
        for item in raw.split(","):
            item = item.strip()
            if not item or ":" not in item:
                continue
            address, jwt_token = item.split(":", 1)
            return CreatedMailbox(address=address.strip(), jwt=jwt_token.strip(),
                                  provider=self.name)
        raise MailboxError("静态邮箱池为空或已用尽")

    def wait_code(self, jwt: str, timeout: int = 180) -> str | None:
        return CfAdminProvider().wait_code(jwt, timeout)


def get_provider() -> MailboxProvider:
    name = (settings_store.get("mail_provider") or settings.mail_provider or "").lower()
    if name == "static_pool":
        return StaticPoolProvider()
    return CfAdminProvider()
