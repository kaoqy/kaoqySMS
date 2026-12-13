"""Add-only startup migration against a seeded pre-v0.1.4 SQLite database."""
import sqlite3
from datetime import datetime

from sqlalchemy.orm import Session

from backend.app.db import _make_engine, init_db
from backend.app.models import Number, Sms


def test_upgrade_existing_database_without_rewriting_data(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
          CREATE TABLE accounts (id INTEGER PRIMARY KEY, email TEXT);
          CREATE TABLE numbers (
            id INTEGER PRIMARY KEY, account_id INTEGER, country_code TEXT, phone_number TEXT,
            phone_display TEXT, order_no TEXT, order_id INTEGER, package_id TEXT, status TEXT,
            is_public BOOLEAN, public_slug TEXT, label TEXT, expire_at DATETIME, sms_count INTEGER,
            last_sms_at DATETIME, last_polled_at DATETIME, last_error TEXT, created_at DATETIME, updated_at DATETIME
          );
          CREATE TABLE sms (
            id INTEGER PRIMARY KEY, number_id INTEGER, remote_id TEXT, sender TEXT, receiver TEXT,
            content TEXT, code TEXT, send_time TEXT, fetched_at DATETIME, pushed_at DATETIME
          );
          INSERT INTO accounts VALUES (1, 'legacy@example.test');
          INSERT INTO numbers (id, account_id, phone_number, status, is_public, public_slug, expire_at)
          VALUES (1, 1, '16135550123', 'active', 1, 'legacy-number', '2099-12-12 12:34:56');
          INSERT INTO sms (id, number_id, remote_id, content, pushed_at)
          VALUES (1, 1, 'old-sms', 'persisted fixture', '2026-12-12 10:00:00');
        """)
    engine = _make_engine(f"sqlite:///{path}")
    try:
        init_db(engine)
        init_db(engine)
        with Session(engine) as db:
            number = db.get(Number, 1)
            assert number.owner_user_id is None and number.is_public is True
            assert number.expire_at == datetime(2099, 12, 12, 12, 34, 56)
            assert number.validity(datetime(2099, 12, 11))["expire_at"] == "2099-12-12T12:34:56+08:00"
            sms = db.get(Sms, 1)
            assert sms.owner_user_id is sms.owner_pushed_at is None and sms.was_public is True
            assert sms.content == "persisted fixture" and sms.pushed_at == datetime(2026, 12, 12, 10)
        with sqlite3.connect(path) as connection:
            assert connection.execute("SELECT email, proxy_id FROM accounts").fetchall() == [("legacy@example.test", None)]
            for table in ("site_users", "redeem_codes", "user_redemptions", "proxies",
                          "telegram_bindings", "telegram_challenges", "telegram_reports",
                          "oauth_states"):
                assert connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                                          (table,)).fetchone() == (table,)
            assert ("ix_numbers_owner_user_id",) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='index'").fetchall()
    finally:
        engine.dispose()


def test_upgrade_existing_site_users_gets_oauth_columns(tmp_path):
    path = tmp_path / "legacy-site.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
          CREATE TABLE site_users (
            id INTEGER PRIMARY KEY, username TEXT, email TEXT, password_hash TEXT,
            status TEXT, auth_version INTEGER, created_at DATETIME, last_login_at DATETIME
          );
          INSERT INTO site_users (id, username, email, password_hash, status, auth_version)
          VALUES (1, 'legacy-user', 'legacy-user@example.test', 'existing-hash', 'active', 0);
        """)
    engine = _make_engine(f"sqlite:///{path}")
    try:
        init_db(engine)
        with Session(engine) as db:
            from backend.app.models import User
            user = db.get(User, 1)
            assert user.password_set is True
            assert user.oauth_issuer is None and user.oauth_subject is None
            assert user.password_hash == "existing-hash"
        with sqlite3.connect(path) as connection:
            assert ("uq_site_users_oauth_identity",) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='index'").fetchall()
    finally:
        engine.dispose()
