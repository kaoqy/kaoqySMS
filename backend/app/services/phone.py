"""号码分配方式与展示格式化。

上游约定（用户确认）：CA 由用户选具体号码（selected）；US / AU 由上游
随机分配（random），选号接口不得把候选号码暴露给前端，下单时只能拿
候选首号作占位传给上游，实际号码以 buy 响应 / 订单详情为准。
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
