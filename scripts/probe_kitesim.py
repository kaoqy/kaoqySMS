"""Kitesim 上游冒烟：验证码识别 -> 登录 -> 列号码 -> 列套餐。

用法：
    KITESIM_EMAIL=you@x.com KITESIM_PASSWORD='Passw0rd1' python scripts/probe_kitesim.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.services.kitesim import ApiError, KitesimService  # noqa: E402
from backend.app.vendor.kitesim import ocr                          # noqa: E402

EMAIL = os.environ.get("KITESIM_EMAIL", "")
PASSWORD = os.environ.get("KITESIM_PASSWORD", "")
COUNTRY = os.environ.get("KITESIM_DEFAULT_COUNTRY", "CA")


def main() -> int:
    if not (EMAIL and PASSWORD):
        print("需要 KITESIM_EMAIL / KITESIM_PASSWORD")
        return 2

    kite = KitesimService()
    print("1) 验证码识别 …")
    code, key = ocr.solve_captcha(kite)
    print(f"   captcha={code}")

    print("2) 登录 …")
    try:
        token = kite.sign_in(EMAIL, PASSWORD, code, key)
    except ApiError as exc:
        print(f"   失败 [{exc.code}] {exc.message}")
        return 1
    print(f"   token={token}")

    logged = KitesimService(token=token)
    info = logged.user_info()
    print(f"3) 用户 {info['id']} {info['passport']} 余额 {info['balance']}")

    numbers = logged.available_numbers(COUNTRY)
    print(f"4) {COUNTRY} 可买号码 {len(numbers)} 个")
    for row in numbers[:3]:
        print(f"   {row['phoneNumber']}  ${row['buyPrice']}")

    if numbers:
        packs = logged.number_packages(COUNTRY, numbers[0]["phoneNumber"])
        print(f"5) 套餐 {len(packs)} 个")
        for p in packs:
            print(f"   {p['id']}  type={p['durationType']}/{p['durationValue']}  "
                  f"${p['buyPrice']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
