"""创建或重置管理员账号。

用法：
    python scripts/seed_admin.py --username admin --password 'NewStrongPass1'
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.app.db import SessionLocal, init_db            # noqa: E402
from backend.app.models import Admin                        # noqa: E402
from backend.app.security import hash_password              # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", default=os.environ.get("ADMIN_USERNAME", "admin"))
    ap.add_argument("--password", default=os.environ.get("ADMIN_PASSWORD"))
    args = ap.parse_args()
    if not args.password:
        print("需要 --password 或环境变量 ADMIN_PASSWORD")
        return 2

    init_db()
    with SessionLocal() as db:
        admin = db.query(Admin).filter(Admin.username == args.username).first()
        if admin:
            admin.password_hash = hash_password(args.password)
            admin.failed_count = 0
            admin.locked_until = None
            print(f"已重置管理员密码: {args.username}")
        else:
            db.add(Admin(username=args.username, password_hash=hash_password(args.password)))
            print(f"已创建管理员: {args.username}")
        db.commit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
