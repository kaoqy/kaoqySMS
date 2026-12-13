"""v0.1.6 启动迁移：拆分双有效期、允许同一号码多次续期。"""
from __future__ import annotations

import sqlite3
from datetime import datetime

from sqlalchemy.orm import Session

from backend.app.db import _make_engine, init_db
from backend.app.models import Number, UserRedemption


def test_upgrade_v015_database(tmp_path):
    path = tmp_path / "legacy-v015.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
          CREATE TABLE site_users (
            id INTEGER PRIMARY KEY, username TEXT, email TEXT, password_hash TEXT,
            password_set BOOLEAN NOT NULL DEFAULT TRUE, status TEXT, auth_version INTEGER,
            oauth_issuer TEXT, oauth_subject TEXT, avatar_url TEXT,
            created_at DATETIME, last_login_at DATETIME
          );
          CREATE TABLE accounts (id INTEGER PRIMARY KEY, email TEXT);
          CREATE TABLE numbers (
            id INTEGER PRIMARY KEY, account_id INTEGER, country_code TEXT, phone_number TEXT,
            phone_display TEXT, order_no TEXT, order_id INTEGER, package_id TEXT, status TEXT,
            is_public BOOLEAN, public_slug TEXT, label TEXT, expire_at DATETIME, sms_count INTEGER,
            last_sms_at DATETIME, last_polled_at DATETIME, last_error TEXT,
            created_at DATETIME, updated_at DATETIME, owner_user_id INTEGER
          );
          CREATE TABLE redeem_codes (
            id INTEGER PRIMARY KEY, code TEXT, code_masked TEXT, package_id TEXT,
            duration_days INTEGER, credit INTEGER, used_count INTEGER, max_uses INTEGER,
            disabled BOOLEAN, expires_at DATETIME, note TEXT, created_by_admin_id INTEGER,
            created_at DATETIME, used_at DATETIME
          );
          CREATE TABLE user_redemptions (
            id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, code_id INTEGER NOT NULL,
            number_id INTEGER UNIQUE, order_no VARCHAR(32) NOT NULL UNIQUE,
            created_at DATETIME NOT NULL
          );
          INSERT INTO site_users (id, username, password_hash, status, auth_version)
          VALUES (1, 'legacy', 'hash', 'active', 0);
          INSERT INTO accounts VALUES (1, 'legacy@example.test');
          INSERT INTO numbers (id, account_id, phone_number, status, is_public, public_slug,
                               expire_at, owner_user_id)
          VALUES (1, 1, '16135550123', 'active', 0, 'legacy-slug', '2099-12-12 12:34:56', 1);
          INSERT INTO redeem_codes (id, code, code_masked, duration_days, used_count, max_uses,
                                    disabled)
          VALUES (1, 'digest', 'ABCD****WXYZ', 30, 1, 1, 0);
          INSERT INTO user_redemptions (id, user_id, code_id, number_id, order_no, created_at)
          VALUES (1, 1, 1, 1, 'SD-LEGACY0001', '2026-12-01 10:00:00');
        """)
    engine = _make_engine(f"sqlite:///{path}")
    try:
        init_db(engine)
        init_db(engine)  # 可重复执行
        with Session(engine) as db:
            number = db.get(Number, 1)
            # 老的已分配号码一次性继承原到期时间，之后两条时间轴独立演进。
            assert number.user_expire_at == datetime(2099, 12, 12, 12, 34, 56)
            assert number.expire_at == number.user_expire_at
            first = db.get(UserRedemption, 1)
            assert first.kind == "redeem" and first.days is None
            # 同一号码现在可以有第二条续期记录。
            db.add(UserRedemption(user_id=1, code_id=1, number_id=1, order_no="SD-LEGACY0002",
                                  kind="renew", days=30, expire_after=datetime(2099, 12, 12, 12, 34, 56)))
            db.commit()
            rows = db.query(UserRedemption).filter_by(number_id=1).order_by(UserRedemption.id).all()
            assert [(row.kind, row.order_no) for row in rows] == [
                ("redeem", "SD-LEGACY0001"), ("renew", "SD-LEGACY0002")]
        with sqlite3.connect(path) as connection:
            assert ("api_keys",) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            indexes = connection.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
            assert ("ix_user_redemptions_number_id",) in indexes
            unique_columns = []
            for index in connection.execute("PRAGMA index_list('user_redemptions')").fetchall():
                if index[2]:
                    unique_columns.append([row[2] for row in connection.execute(
                        f"PRAGMA index_info('{index[1]}')").fetchall()])
            assert ["number_id"] not in unique_columns
            assert ["order_no"] in unique_columns
    finally:
        engine.dispose()
