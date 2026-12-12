"""探测 temp-mail 的建箱能力，把真实响应存档到 docs/UPSTREAM.md。

用法：
    MAIL_BASE=https://temp-mail.api.kaoqy.me MAIL_ADMIN_PASSWORD=xxx \
        python scripts/probe_temp_mail.py

它会：
  1. 调 POST /admin/new_address 建一个邮箱，打印原始响应（字段名以实测为准）
  2. 若拿到 JWT，调 GET /api/parsed_mails 验证读信
  3. 把结果追加到 docs/UPSTREAM.md 的「temp-mail 实测」小节
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

import httpx

BASE = os.environ.get("MAIL_BASE", "https://temp-mail.api.kaoqy.me").rstrip("/")
ADMIN_PWD = os.environ.get("MAIL_ADMIN_PASSWORD", "")
HEADER = os.environ.get("MAIL_ADMIN_HEADER", "x-admin-auth").lower()
DOMAIN = os.environ.get("MAIL_DOMAIN", "")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def headers() -> dict[str, str]:
    h = {"User-Agent": UA, "Accept": "application/json"}
    if HEADER == "authorization":
        h["Authorization"] = f"Bearer {ADMIN_PWD}"
    else:
        h[HEADER] = ADMIN_PWD
    return h


def main() -> int:
    if not ADMIN_PWD:
        print("需要 MAIL_ADMIN_PASSWORD")
        return 2

    lines: list[str] = []
    ts = datetime.now().isoformat(timespec="seconds")
    lines.append(f"\n### temp-mail 实测 {ts}\n")
    lines.append(f"- base: `{BASE}`")
    lines.append(f"- header: `{HEADER}`")

    with httpx.Client(timeout=20) as c:
        # 1) 建箱
        payload = {"name": f"probe{int(datetime.now().timestamp()) % 100000}",
                   "domain": DOMAIN or None, "enablePrefix": True}
        try:
            r = c.post(f"{BASE}/admin/new_address", json=payload, headers=headers())
            lines.append(f"- `POST /admin/new_address` -> **{r.status_code}**")
            lines.append("\n```json\n" + r.text[:1500] + "\n```\n")
            print("status", r.status_code)
            print(r.text[:800])
            data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        except Exception as exc:
            print("建箱失败:", exc)
            lines.append(f"- 建箱异常: `{exc}`")
            data = {}

        node = data.get("data") if isinstance(data.get("data"), dict) else data
        address = None
        for key in ("address", "email", "mail", "name"):
            v = node.get(key) if isinstance(node, dict) else None
            if isinstance(v, str) and "@" in v:
                address = v
                break
        jwt = None
        for key in ("jwt", "token", "address_jwt", "access_token"):
            v = node.get(key) if isinstance(node, dict) else None
            if isinstance(v, str) and v.count(".") >= 2:
                jwt = v
                break
        lines.append(f"- 解析: address=`{address}` jwt={'有' if jwt else '**无**'}")

        # 2) 读信验证
        if jwt:
            r2 = c.get(f"{BASE}/api/parsed_mails?limit=5&offset=0",
                       headers={"Authorization": f"Bearer {jwt}", "User-Agent": UA,
                                "Accept": "application/json"})
            lines.append(f"- `GET /api/parsed_mails` -> **{r2.status_code}** "
                         f"（{(r2.text[:200])}）")
            print("parsed_mails", r2.status_code)

    os.makedirs("docs", exist_ok=True)
    path = os.path.join("docs", "UPSTREAM.md")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"\n已追加到 {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
