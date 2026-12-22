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
            for i, status in enumerate(["active", "active", "active", "active", "need_relogin", "disabled"]):
                account = Account(email=f"desk{i + 1:02d}@example.test", status=status,
                                  password_enc=encrypt("demo-upstream-password"), token_enc="",
                                  note=["日常收件", "公开展示", "待分配", "备用线路", "需重新登录", "已停用"][i],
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
                n = Number(account_id=accounts[i % 4].id, phone_number=phone,
                           phone_display=f"+1 ({phone[1:4]}) {phone[4:7]}-{phone[7:]}",
                           country_code="CA", label=labels[i], status="active", is_public=i in (2, 3),
                           owner_user_id=member.id if i < 2 else None,
                           user_expire_at=storage_time(local + timedelta(days=[3, 24][i])) if i < 2 else None,
                           expire_at=storage_time(local + timedelta(days=[60, 90, 120, 45, 95, 66][i])),
                           public_slug=f"demo-public-{i + 1}", package_id="demo-monthly",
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
            for i, number in enumerate(numbers):
                db.add(Order(account_id=number.account_id, number_id=number.id,
                             phone_number=number.phone_number, order_no=f"DEMO-2026000{i}",
                             package_id="demo-monthly", amount=18.0, currency="HKD",
                             status="paid", paid_at=now - timedelta(days=14), created_at=now - timedelta(days=14)))
            db.add(ApiKey(user_id=member.id, name="个人助手 · 演示", prefix="sms_demo",
                          key_hash="demo-key-not-valid-for-authentication", request_count=24,
                          created_at=now - timedelta(days=3), expires_at=now + timedelta(days=27)))
            for i, action in enumerate(["number.toggle_public", "account.add", "settings.update", "login"]):
                db.add(AuditLog(actor="admin", action=action, target_type="demo", target_id=str(i),
                                payload={"demo": True}, created_at=now - timedelta(minutes=20 + i * 40)))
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
