"""Isolated offline UI preview; all data synthetic, external HTTP blocked.

python scripts/preview_demo.py --port 8120
Demo logins: admin / DemoOnly-020! and lin / DemoOnly-020!
Never point --data at a production directory. Existing non-demo data is refused.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--data", type=Path)
    parser.add_argument("--dist", type=Path)
    parser.add_argument("--port", type=int, default=8120)
    args = parser.parse_args()
    root = args.repo.resolve()
    data = (args.data or root / ".demo" / "v020").resolve()
    dist = (args.dist or root / "frontend" / "dist").resolve()
    if not (dist / "index.html").is_file():
        parser.error("Build frontend/dist before starting the preview")
    if data.exists() and any(data.iterdir()) and not (data / ".kaoqysms-demo").is_file():
        parser.error("Refusing to touch a non-demo directory")
    data.mkdir(parents=True, exist_ok=True)
    (data / ".kaoqysms-demo").write_text("Synthetic offline demo only.\n", encoding="utf-8")
    os.environ.update({
        "DATA_DIR": str(data), "DATABASE_URL": "sqlite:///" + str(data / "demo.db"),
        "KAOQYSMS_DISABLE_SCHEDULER": "1", "KEEPALIVE_ENABLED": "false",
        "TG_ENABLED": "false", "ADMIN_PASSWORD": "", "SESSION_SECRET": "",
        "FERNET_KEY": "", "COOKIE_SECURE": "false", "LOG_LEVEL": "WARNING",
    })
    sys.path.insert(0, str(root))
    import httpx
    import uvicorn
    from fastapi.responses import FileResponse, JSONResponse
    from fastapi.staticfiles import StaticFiles

    def offline(*_args, **_kwargs):
        raise RuntimeError("External HTTP is disabled in the offline demo")

    httpx.HTTPTransport.handle_request = offline
    httpx.AsyncHTTPTransport.handle_async_request = offline
    from backend.app.db import init_db, session_scope
    from backend.app.expiry import shanghai_now, storage_time
    from backend.app.main import app
    from backend.app.models import Account, Admin, ApiKey, AuditLog, Number, Order, Proxy, Sms, User
    from backend.app.security import encrypt, hash_password
    from backend.app.services import settings_store, sms
    from backend.app.services.instance import apply_to_settings

    apply_to_settings()
    init_db()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    local = shanghai_now()
    with session_scope() as db:
        if not db.query(Admin).first():
            hashed = hash_password("DemoOnly-020!")
            db.add(Admin(username="admin", password_hash=hashed))
            member = User(username="lin", email="lin@example.test", password_hash=hashed,
                          password_set=True, status="active", last_login_at=now)
            db.add(member)
            db.add(User(username="chen", email="chen@example.test", password_hash=hashed,
                        password_set=True, status="active"))
            proxy = Proxy(name="示例出口 · 东京", host="proxy.example.test", port=1080,
                          scheme="socks5", status="active", note="演示线路，不连接外网")
            db.add(proxy)
            db.flush()
            accounts = []
            for i, status in enumerate(["active", "active", "active", "active", "need_relogin", "disabled", "active"]):
                account = Account(provider="kitesim", email=f"desk{i + 1:02d}@example.test", status=status,
                                  password_enc=encrypt("demo-upstream-password"), token_enc="",
                                  note=["日常收件", "公开展示", "待分配", "备用线路", "需重新登录", "已停用", "选号待用（未持有号码）"][i],
                                  proxy_id=proxy.id if i % 2 == 0 else None,
                                  register_state="logged_in", last_login_at=now - timedelta(hours=i + 1),
                                  created_at=now - timedelta(days=10 + i))
                db.add(account)
                accounts.append(account)
            db.flush()
            numbers = []
            labels = ["项目通知", "工作收件", "加拿大公开线路", "产品演示", "备用号码", "旅行备用"]
            # NANP 555-0100..0199 is a reserved fictional range.
            phones = ["16135550123", "16475550148", "16045550167", "14165550180", "15145550135", "14035550160"]
            for i, phone in enumerate(phones):
                n = Number(provider="kitesim", account_id=accounts[i % 4].id, phone_number=phone,
                           phone_display=f"+1 ({phone[1:4]}) {phone[4:7]}-{phone[7:]}",
                           country_code="CA", label=labels[i], status="active", is_public=i in (2, 3),
                           owner_user_id=member.id if i < 2 else None,
                           user_expire_at=storage_time(local + timedelta(days=[3, 24][i])) if i < 2 else None,
                           expire_at=storage_time(local + timedelta(days=[60, 90, 120, 45, 95, 66][i])),
                           # slug 须与生产 nanoid 一致为纯字母数字，否则兑换接口校验拒绝。
                           public_slug=f"demoPublic{i + 1}", package_id="demo-monthly",
                           sms_count=3 if i < 4 else 0, poll_count=12 + i * 7,
                           last_polled_at=now - timedelta(seconds=24 + i * 12),
                           last_sms_at=now - timedelta(minutes=12 + i), created_at=now - timedelta(days=14))
                db.add(n)
                numbers.append(n)
            db.flush()
            contents = [
                ("Signal Desk", "[演示] 你的登录验证码为 483921，10 分钟内有效。请勿转发。", "483921"),
                ("Workspace", "[演示] 周报已生成，你可以在工作台查看本周收件概况。", None),
                ("Service", "[演示] 账号设置已更新。这是一条本地生成的示例短信。", None),
            ]
            for i, number in enumerate(numbers[:4]):
                for j, (sender, content, code) in enumerate(reversed(contents)):
                    db.add(Sms(number_id=number.id, remote_id=f"demo-{i}-{j}", sender=sender,
                               content=content, code=code, was_public=number.is_public,
                               owner_user_id=number.owner_user_id,
                               fetched_at=now - timedelta(minutes=12 + i + (2 - j) * 25),
                               send_time=(local - timedelta(minutes=12 + i + (2 - j) * 25)).isoformat()))
            # 近 14 天历史短信，让仪表盘趋势图有真实形态（合成数据）。
            for day in range(1, 14):
                for k in range((day * 7) % 5 + 1):
                    number = numbers[(day + k) % len(numbers)]
                    db.add(Sms(number_id=number.id, remote_id=f"demo-hist-{day}-{k}",
                               sender="Signal Desk", content="[演示] 历史示例短信。",
                               code=None, was_public=number.is_public,
                               owner_user_id=number.owner_user_id,
                               fetched_at=now - timedelta(days=day, hours=k),
                               send_time=(local - timedelta(days=day, hours=k)).isoformat()))
            for i, number in enumerate(numbers):
                db.add(Order(provider="kitesim", account_id=number.account_id, number_id=number.id,
                             phone_number=number.phone_number, order_no=f"DEMO-2026000{i}",
                             package_id="demo-monthly", amount=18.0, currency="HKD",
                             status="paid", paid_at=now - timedelta(days=2 + i * 2),
                             created_at=now - timedelta(days=2 + i * 2)))
            # 待支付订单：演示订单批量查询/取消与详情时间线。
            for i in range(3):
                number = numbers[i]
                db.add(Order(provider="kitesim", account_id=number.account_id, number_id=number.id,
                             phone_number=number.phone_number, order_no=f"DEMO-PENDING-{i}",
                             package_id="demo-monthly", amount=18.0, currency="HKD",
                             status="pending", pay_url="https://example.test/pay/demo",
                             expire_at=storage_time(local + timedelta(hours=2 + i)),
                             created_at=now - timedelta(hours=1 + i)))
            # Dial 演示数据（合成）：已激活账号+号码（真实到期约 87 天、发短信配额已用 3）、
            # 两个 guided pending 账号（待绑定手机号 / 待 coupon）。
            dial_account = Account(provider="dial", email="dial-desk@example.test",
                                   status="active", password_enc="", token_enc="",
                                   note="Dial 美国虚拟号（演示）", balance=3.50,
                                   register_state="logged_in", last_login_at=now,
                                   created_at=now - timedelta(days=3))
            db.add(dial_account)
            db.add(Account(provider="dial", email="dial-pending@example.test",
                           status="need_relogin", password_enc="", token_enc="",
                           note="引导注册进行中（演示）",
                           register_state="dial_awaiting_phone",
                           created_at=now - timedelta(hours=2)))
            db.add(Account(provider="dial", email="dial-coupon@example.test",
                           status="need_relogin", password_enc="", token_enc="",
                           note="注册暂停待 coupon（演示）",
                           register_state="dial_pending_coupon",
                           last_error="Dial 当前暂停新注册（需 coupon）",
                           created_at=now - timedelta(hours=5)))
            db.flush()
            dial_number = Number(provider="dial", account_id=dial_account.id,
                                 phone_number="15075550146",
                                 phone_display="+1 (507) 555-0146",
                                 country_code="US", label="Dial 演示号",
                                 status="active", is_public=True,
                                 upstream_id="demo-dial-number-1",
                                 order_no="dial-demo-dial",
                                 public_slug="demoDial01",
                                 expire_at=storage_time(local + timedelta(days=87)),
                                 sms_count=5, poll_count=42,
                                 last_polled_at=now - timedelta(seconds=9),
                                 last_sms_at=now - timedelta(minutes=18),
                                 created_at=now - timedelta(days=3))
            db.add(dial_number)
            db.flush()
            db.add(Sms(number_id=dial_number.id, remote_id="demo-dial-in-1",
                       sender="Signal Desk", direction="inbound", was_public=True,
                       content="[演示] 你的登录验证码为 731205，10 分钟内有效。",
                       code="731205", fetched_at=now - timedelta(minutes=18),
                       send_time=(local - timedelta(minutes=18)).isoformat()))
            db.add(Sms(number_id=dial_number.id, remote_id="demo-dial-in-2",
                       sender="+14155550123", direction="inbound", was_public=True,
                       content="[演示] 会议改到明天下午三点，收到请回复。",
                       fetched_at=now - timedelta(hours=2),
                       send_time=(local - timedelta(hours=2)).isoformat()))
            for j, (text, status) in enumerate([
                    ("[演示] 已收到，谢谢！", "sent"),
                    ("[演示] 明天见，记得带证件。", "delivered"),
                    ("[演示] 这条被上游拒绝（10DLC）。", "failed")]):
                db.add(Sms(number_id=dial_number.id, remote_id=f"demo-dial-out-{j}",
                           sender=dial_number.phone_number, receiver="+14155550123",
                           direction="outbound", send_status=status,
                           owner_user_id=member.id,
                           content=text,
                           fetched_at=now - timedelta(hours=1, minutes=j * 7),
                           send_time=(local - timedelta(hours=1, minutes=j * 7)).isoformat()))
            # lin 私有 Dial 号：演示持有者发信入口与发信箱标签。
            dial_account2 = Account(provider="dial", email="dial-lin@example.test",
                                    status="active", password_enc="", token_enc="",
                                    note="Dial 私有号（演示）", balance=3.50,
                                    register_state="logged_in", last_login_at=now,
                                    created_at=now - timedelta(days=2))
            db.add(dial_account2)
            db.flush()
            db.add(Number(provider="dial", account_id=dial_account2.id,
                          phone_number="15075550147",
                          phone_display="+1 (507) 555-0147",
                          country_code="US", label="我的 Dial 号",
                          status="active", is_public=False,
                          owner_user_id=member.id,
                          user_expire_at=storage_time(local + timedelta(days=60)),
                          upstream_id="demo-dial-number-2",
                          order_no="dial-demo-lin", public_slug="demoDial02",
                          expire_at=storage_time(local + timedelta(days=87)),
                          sms_count=0, poll_count=12,
                          created_at=now - timedelta(days=2)))
            db.add(ApiKey(user_id=member.id, name="个人助手 · 演示", prefix="sms_demo",
                          key_hash="demo-key-not-valid-for-authentication", request_count=24,
                          last_used_at=now - timedelta(hours=2),
                          created_at=now - timedelta(days=3), expires_at=now + timedelta(days=27)))
            audit_rows = [
                ("admin_login", "admin", None, {"ip": "127.0.0.1"}),
                ("number_patch", "number", "3", {"is_public": True}),
                ("order_paid", "order", "DEMO-20260002", {"amount": 18.0, "currency": "HKD"}),
                ("settings_update", "settings", None, {"keys": ["tg_enabled", "public_rate_limit"]}),
                ("account_relogin", "account", "5", {"result": "ok"}),
                ("redeem", "number", "1", {"user": "lin"}),
                ("admin_login_failed", "admin", None, {"reason": "bad_password"}),
                ("job_run", "job", "expire_sweep", {"ran": True}),
            ]
            for i, (action, target_type, target_id, payload) in enumerate(audit_rows):
                db.add(AuditLog(actor="admin:demo", action=action, target_type=target_type,
                                target_id=target_id, payload=payload, ip="127.0.0.1",
                                created_at=now - timedelta(minutes=20 + i * 90)))
    settings_store.set_many({"tg_enabled": False, "keepalive_enabled": False,
                            "cf_turnstile_enabled": False, "nodeloc_oauth_enabled": False,
                            "public_rate_limit": 120, "public_refresh_interval": 40})
    sms.fetch_and_store = lambda db, number, kite=None, notify_new=True: 0
    # Mount current output only in this demo process, never change the source static tree.
    app.router.routes[:] = [route for route in app.router.routes
                            if getattr(route, "path", None) not in ("/assets", "/", "/{full_path:path}")]
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="demo-assets")

    @app.get("/{path:path}", include_in_schema=False)
    def demo_spa(path: str):
        if path == "api" or path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = (dist / path).resolve()
        target = candidate if candidate.is_relative_to(dist) and candidate.is_file() else dist / "index.html"
        return FileResponse(target, headers={"Cache-Control": "no-store"})

    print(f"Offline demo: http://127.0.0.1:{args.port} (synthetic data only)", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
