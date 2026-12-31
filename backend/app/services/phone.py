"""号码分配方式与展示格式化。

上游约定（用户实测）：CA 由用户选具体号码（selected）；US / AU 由上游
随机分配（random），``getPhoneNumber`` 对 US/AU 不返回候选列表，而是
抛业务错误、message 含「将为用户随机分配号码」之类提示——这不是失败，
是随机模式信号（见 :func:`is_random_assignment_notice`）。选号接口不得
把候选号码暴露给前端；下单时无候选就传空号码由上游随机分配，有候选
时拿首号作占位，实际号码以 buy 响应 / 订单详情为准。
"""
from __future__ import annotations

import re

# 上游随机分配号码的国家；其余国家（含 CA）为选号下单。
RANDOM_ASSIGNMENT_COUNTRIES = frozenset({"US", "AU"})


def normalize_country(country: str | None) -> str:
    return str(country or "").strip().upper()


def assignment_for_country(country: str | None) -> str:
    """返回 ``"random"``（US/AU 上游随机分配）或 ``"selected"``（选号）。"""
    return "random" if normalize_country(country) in RANDOM_ASSIGNMENT_COUNTRIES \
        else "selected"


# 中文「随机分配」/ 英文 random assign（含 randomly assigned、
# random assignment、assigned randomly 等语序）。
_RANDOM_ASSIGNMENT_NOTICE = re.compile(
    r"随机\s*分配"
    r"|random(?:ly)?[\s_-]+assign\w*"
    r"|assign\w*[\s_-]+(?:\w+[\s_-]+)?random(?:ly)?",
    re.IGNORECASE)


def is_random_assignment_notice(exc_or_message) -> bool:
    """上游消息是否为「随机分配」提示（而非真失败）。

    接受异常对象（取其 ``message`` 属性，缺失时用 ``str``）或消息
    字符串。只做文案识别：调用方必须另外限定
    ``assignment_for_country(country) == "random"`` 才可把它当随机
    模式信号，选号国（CA 等）出现同文案仍是真失败；401 等鉴权错误
    也应由调用方优先处理，不要被本识别吞掉。
    """
    if exc_or_message is None:
        return False
    message = getattr(exc_or_message, "message", None)
    if not isinstance(message, str) or not message:
        message = str(exc_or_message)
    return bool(_RANDOM_ASSIGNMENT_NOTICE.search(message))


def format_phone_display(phone_number: str | None,
                         country: str | None = None) -> str:
    """把上游号码（通常为纯数字国际格式）格式化为展示形式。

    CA/US（NANP）：``16134907519`` → ``+1 6134907519``（保持旧展示）；
    AU：``61412345678`` → ``+61 412 345 678``，本地格式 ``0412345678``
    同样归一到 +61，绝不能套 NANP 的 ``+6 14...``。
    国家未知时按号码前缀推断（61→AU、1→NANP），其余直接 ``+<digits>``。
    """
    digits = re.sub(r"\D", "", str(phone_number or ""))
    if not digits:
        return ""
    code = normalize_country(country)
    if code == "AU" or (not code and digits.startswith("61")):
        if digits.startswith("61"):
            rest = digits[2:]
        elif digits.startswith("0"):
            rest = digits[1:]  # 本地格式去掉长途冠码 0
        else:
            rest = digits
        if len(rest) == 9:
            return f"+61 {rest[:3]} {rest[3:6]} {rest[6:]}"
        return f"+61 {rest}" if rest else "+61"
    if code in ("CA", "US") or (not code and digits.startswith("1")):
        if len(digits) == 11 and digits.startswith("1"):
            return f"+1 {digits[1:]}"
        if len(digits) == 10:
            return f"+1 {digits}"
        return f"+{digits}"
    return f"+{digits}"
