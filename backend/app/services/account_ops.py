"""账号通用操作：解密取客户端、登录、保活排期。"""
from __future__ import annotations

import logging
import re
import secrets
import string
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, object_session

from ..expiry import shanghai_now, storage_time
from ..models import Account, AccountStatus, Proxy
from ..security import decrypt, encrypt
from ..vendor.kitesim import ocr
from .kitesim import ApiError, KitesimHTTP, KitesimService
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


def get_client(account: Account, token: str | None = None) -> KitesimService:
    """Resolve the account's route once for a KiteSim operation (never fall back)."""
    tok = token if token is not None else decrypt(account.token_enc)
    proxy = None
    if account.proxy_id is not None:
        db = object_session(account)
        if db is None:
            raise ApiError("PROXY_UNAVAILABLE", "无法读取账号绑定的代理")
        row = db.get(Proxy, account.proxy_id, populate_existing=True)
        if row is None:
            raise ApiError("PROXY_UNAVAILABLE", "账号绑定的代理已不存在，请改绑或解绑")
        try:
            proxy = http_proxy(row)
        except ProxyConfigError as exc:
            raise ApiError("PROXY_UNAVAILABLE", str(exc)) from None
    return KitesimService(http=KitesimHTTP(token=tok or None, proxy=proxy))


def login_account(db: Session, account: Account, password: str | None = None,
                  service: KitesimService | None = None) -> str:
    """用 OCR 过图形验证码登录，成功则把 token 落库并返回。"""
    pwd = password or decrypt(account.password_enc)
    if not pwd:
        raise ApiError("NO_PASSWORD", "账号没有可用密码")

    kite = service or get_client(account, token="")
    last_err = None
    for _ in range(6):
        code, key = ocr.solve_captcha(kite)
        try:
            token = kite.sign_in(account.email, pwd, code, key)
        except ApiError as exc:
            last_err = exc
            if str(exc.code) == "9004":
                continue
            raise
        account.token_enc = encrypt(token)
        account.token_updated_at = utcnow()
        account.last_login_at = utcnow()
        account.status = AccountStatus.active.value
        account.next_keepalive_at = schedule_next_keepalive()
        account.last_error = None
        db.commit()
        return token
    raise last_err or ApiError("LOGIN_FAILED", "验证码连续不通过")


def touch_user_info(db: Session, account: Account) -> dict | None:
    """探活：能拉到 user/info 说明 token 还有效。"""
    try:
        info = get_client(account).user_info()
    except ApiError as exc:
        if str(exc.code) == "401":
            return None
        raise
    account.kitesim_user_id = info.get("id") or account.kitesim_user_id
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


def extract_code(text: str) -> str | None:
    if not text:
        return None
    m = CODE_RE.search(text)
    return m.group(1) if m else None
