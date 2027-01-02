"""账号通用操作：按账号 provider 路由插件、解密取客户端、登录、保活排期。"""
from __future__ import annotations

import json
import logging
import re
import secrets
import string
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, object_session

from ..expiry import shanghai_now, storage_time
from ..models import Account, AccountStatus, Proxy
from ..providers import ApiError, ClientContext, Provider, get_provider
from ..security import decrypt, encrypt
from ..vendor.kitesim import ocr  # noqa: F401  兼容旧 patch 点（插件登录共用同一模块）
from .proxy_config import ProxyConfigError, http_proxy

log = logging.getLogger("kaoqysms.account")


def utcnow() -> datetime:
    """内部时间基准（UTC naive）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def local_naive() -> datetime:
    """兼容已有上海裸时间字段，不依赖进程或容器时区。"""
    return storage_time(shanghai_now())


def gen_password(length: int = 11) -> str:
    """生成 8-15 位、含大小写+数字+符号的强密码。"""
    length = max(8, min(15, length))
    pools = [string.ascii_lowercase, string.ascii_uppercase, string.digits, "!@#$%^&*"]
    chars = [secrets.choice(p) for p in pools]
    alphabet = "".join(pools)
    chars += [secrets.choice(alphabet) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def provider_for(account: Account, *, require_enabled: bool = False) -> Provider:
    """按账号的 provider 字段取插件；未知插件抛 UNKNOWN_PROVIDER。"""
    return get_provider(getattr(account, "provider", None) or "kitesim",
                        require_enabled=require_enabled)


def provider_fields(account: Account) -> dict:
    """解密账号的插件 secret/extra 字段（provider_fields_enc 的 JSON）。"""
    raw = decrypt(getattr(account, "provider_fields_enc", "") or "")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        log.warning("账号 %s 的 provider_fields 无法解析，按空处理", account.id)
        return {}
    return data if isinstance(data, dict) else {}


def set_provider_fields(account: Account, fields: dict) -> None:
    """加密保存插件字段；只保留非空字符串值，空 dict 清空列。"""
    cleaned = {str(k): str(v) for k, v in (fields or {}).items()
               if v not in (None, "")}
    account.provider_fields_enc = encrypt(json.dumps(cleaned)) if cleaned else ""


def update_provider_fields(account: Account, **updates) -> dict:
    """合并更新插件字段（值为 None/空串表示删除该键），返回新 dict。"""
    fields = provider_fields(account)
    for key, value in updates.items():
        if value in (None, ""):
            fields.pop(key, None)
        else:
            fields[key] = str(value)
    set_provider_fields(account, fields)
    return fields


def get_client(account: Account, token: str | None = None):
    """Resolve the account's provider + proxy route once (never fall back)."""
    provider = provider_for(account)
    tok = token if token is not None else decrypt(account.token_enc)
    proxy = None
    if account.proxy_id is not None:
        db = object_session(account)
        if db is None:
            raise ApiError("PROXY_UNAVAILABLE", "无法读取账号绑定的代理")
        row = db.get(Proxy, account.proxy_id, populate_existing=True)
        if row is None:
            raise ApiError("PROXY_UNAVAILABLE", "账号绑定的代理已不存在，请改绑或解除绑定")
        try:
            proxy = http_proxy(row)
        except ProxyConfigError as exc:
            raise ApiError("PROXY_UNAVAILABLE", str(exc)) from None
    return provider.create_client(ClientContext(
        token=tok or None, proxy=proxy, account_id=account.id,
        fields=provider_fields(account)))


def login_account(db: Session, account: Account, password: str | None = None,
                  service=None) -> str:
    """经账号所属插件登录，成功则把 token 落库并返回。"""
    pwd = password or decrypt(account.password_enc)
    provider = provider_for(account)
    if not pwd and provider.password_required_for_login:
        raise ApiError("NO_PASSWORD", "账号没有可用密码")
    client = service or get_client(account, token="")
    token = provider.login(client, account.email, pwd)
    account.token_enc = encrypt(token)
    account.token_updated_at = utcnow()
    account.last_login_at = utcnow()
    account.status = AccountStatus.active.value
    account.next_keepalive_at = schedule_next_keepalive()
    account.last_error = None
    db.commit()
    return token


def touch_user_info(db: Session, account: Account) -> dict | None:
    """探活：能拉到上游 status 说明 token 还有效（401 返回 None）。"""
    provider = provider_for(account)
    try:
        info = provider.status(get_client(account))
    except ApiError as exc:
        if str(exc.code) == "401":
            return None
        raise
    if isinstance(info, dict):
        # kitesim_user_id 是整数列；字符串型上游 id（Dial）不往里塞。
        upstream_id = info.get("id")
        if isinstance(upstream_id, str) and upstream_id.isdigit():
            upstream_id = int(upstream_id)
        if isinstance(upstream_id, int) and not isinstance(upstream_id, bool):
            account.kitesim_user_id = upstream_id
        account.balance = info.get("balance")
    account.last_login_at = utcnow()
    db.commit()
    return info


def schedule_next_keepalive(window_start: str = "02:00", window_end: str = "06:00") -> datetime:
    """在窗口内随机一个时刻（含 0-15 分钟抖动），避免固定指纹。"""
    now = utcnow()
    try:
        sh, sm = [int(x) for x in window_start.split(":")]
        eh, em = [int(x) for x in window_end.split(":")]
    except Exception:
        sh, sm, eh, em = 2, 0, 6, 0
    start_min = sh * 60 + sm
    end_min = max(start_min + 1, eh * 60 + em)
    target_min = secrets.randbelow(end_min - start_min) + start_min
    target_min += secrets.randbelow(16)          # 0-15 分钟抖动
    target = now.replace(hour=0, minute=0, second=0, microsecond=0) + \
        timedelta(minutes=target_min)
    if target <= now:
        target += timedelta(days=1)
    return target


CODE_RE = re.compile(r"\b(\d{4,8})\b")
# WhatsApp 等把验证码写成 733-915 / 733 915 分组形式，纯数字正则抓不到。
GROUPED_CODE_RE = re.compile(r"\b(\d{3,4})[- ](\d{3,4})\b")


def extract_code(text: str) -> str | None:
    if not text:
        return None
    grouped = GROUPED_CODE_RE.search(text)
    if grouped:
        return grouped.group(1) + grouped.group(2)
    m = CODE_RE.search(text)
    return m.group(1) if m else None
