"""SQLAlchemy engine / session / Base。SQLite 打开 WAL 提升并发写。"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs = {"pool_pre_ping": True, "future": True, "hide_parameters": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    return create_engine(url, **kwargs)


engine = _make_engine(settings.db_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _record):
    if settings.db_url.startswith("sqlite"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA cache_size=-16000")
        cur.execute("PRAGMA temp_store=MEMORY")
        cur.close()


# create_all 只创建缺少的表；旧表用显式、可重复执行的加法迁移补上可空列。
_ADDITIONS = {
    "site_users": {
        "password_set": "BOOLEAN NOT NULL DEFAULT TRUE",
        "oauth_issuer": "TEXT DEFAULT NULL",
        "oauth_subject": "TEXT DEFAULT NULL",
        "avatar_url": "TEXT DEFAULT NULL",
    },
    "accounts": {"proxy_id": "INTEGER DEFAULT NULL REFERENCES proxies(id)",
                 "provider": "VARCHAR(32) NOT NULL DEFAULT 'kitesim'",
                 # v0.4.0 Dial：插件 secret/extra 字段加密 JSON。
                 "provider_fields_enc": "TEXT NOT NULL DEFAULT ''"},
    "numbers": {
        "provider": "VARCHAR(32) NOT NULL DEFAULT 'kitesim'",
        "owner_user_id": "INTEGER DEFAULT NULL REFERENCES site_users(id)",
        "user_expire_at": "DATETIME DEFAULT NULL",
        "poll_count": "INTEGER NOT NULL DEFAULT 0",
        "idle_polls": "INTEGER NOT NULL DEFAULT 0",
        # v0.4.0 Dial：上游号码 id（轮询/发送用，非订单号）。
        "upstream_id": "VARCHAR(64) DEFAULT NULL",
    },
    "orders": {"provider": "VARCHAR(32) NOT NULL DEFAULT 'kitesim'"},
    "sms": {"owner_user_id": "INTEGER DEFAULT NULL REFERENCES site_users(id)",
            "owner_pushed_at": "TIMESTAMP DEFAULT NULL",
            "was_public": "BOOLEAN NOT NULL DEFAULT FALSE",
            # v0.4.0 Dial：inbound/outbound，旧行默认 inbound。
            "direction": "VARCHAR(16) NOT NULL DEFAULT 'inbound'",
            # outbound 发送状态（sending/sent/queued/failed）。
            "send_status": "VARCHAR(16) DEFAULT NULL"},
}

# v0.1.6 起同一号码可以多次续期，因此 user_redemptions.number_id 不再唯一。
# SQLite 不能直接删除表内的 UNIQUE 约束，只能在确认存在旧唯一索引时重建一次。
_REDEMPTIONS_V2 = (
    "CREATE TABLE user_redemptions_v016 ("
    " id INTEGER NOT NULL,"
    " user_id INTEGER NOT NULL,"
    " code_id INTEGER NOT NULL,"
    " number_id INTEGER,"
    " order_no VARCHAR(32) NOT NULL,"
    " kind VARCHAR(16) NOT NULL DEFAULT 'redeem',"
    " days INTEGER,"
    " expire_after DATETIME,"
    " created_at DATETIME NOT NULL,"
    " PRIMARY KEY (id),"
    " UNIQUE (order_no),"
    " FOREIGN KEY(user_id) REFERENCES site_users (id),"
    " FOREIGN KEY(code_id) REFERENCES redeem_codes (id),"
    " FOREIGN KEY(number_id) REFERENCES numbers (id)"
    ")"
)


def _redemption_number_unique(conn) -> bool:
    for index in conn.exec_driver_sql("PRAGMA index_list('user_redemptions')").fetchall():
        if not index[2]:
            continue
        columns = [row[2] for row in conn.exec_driver_sql(f"PRAGMA index_info('{index[1]}')")]
        if columns == ["number_id"]:
            return True
    return False


def _migrate_redemptions(conn) -> None:
    if not _redemption_number_unique(conn):
        return
    conn.exec_driver_sql(_REDEMPTIONS_V2)
    conn.exec_driver_sql(
        "INSERT INTO user_redemptions_v016 (id, user_id, code_id, number_id, order_no,"
        " kind, days, expire_after, created_at)"
        " SELECT id, user_id, code_id, number_id, order_no, 'redeem', NULL, NULL, created_at"
        " FROM user_redemptions"
    )
    conn.exec_driver_sql("DROP TABLE user_redemptions")
    conn.exec_driver_sql("ALTER TABLE user_redemptions_v016 RENAME TO user_redemptions")


def init_db(bind: Engine | None = None) -> None:
    from . import models  # noqa: F401  确保模型注册

    bind = engine if bind is None else bind
    with bind.begin() as conn:
        if conn.dialect.name == "sqlite":
            # SQLite 的默认事务模式不会为 DDL 自动 BEGIN；序列化并发启动的迁移。
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        Base.metadata.create_all(bind=conn)
        inspector = inspect(conn)
        added: set[tuple[str, str]] = set()
        for table, additions in _ADDITIONS.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in additions.items():
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                    added.add((table, name))
                    if table == "sms" and name == "was_public":
                        number_cols = {c["name"] for c in
                                       inspector.get_columns("numbers")}
                        if "is_public" in number_cols:
                            conn.exec_driver_sql(
                                "UPDATE sms SET was_public=TRUE WHERE number_id IN "
                                "(SELECT id FROM numbers WHERE is_public=TRUE)")
        # v0.3.0 provider 列：旧库加列时 DEFAULT 已回填 kitesim；再兜底
        # 清理 NULL/空串（手工改库等），保证平台路由永远有插件 id。
        for table in ("accounts", "numbers", "orders"):
            conn.exec_driver_sql(
                f"UPDATE {table} SET provider='kitesim' "
                "WHERE provider IS NULL OR provider=''")
            conn.exec_driver_sql(
                f"CREATE INDEX IF NOT EXISTS ix_{table}_provider ON {table} (provider)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_accounts_proxy_id ON accounts (proxy_id)")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_numbers_upstream_id ON numbers (upstream_id)")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_sms_direction ON sms (direction)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_numbers_owner_user_id ON numbers (owner_user_id)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_sms_owner_user_id ON sms (owner_user_id)")
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_site_users_oauth_identity "
            "ON site_users (oauth_issuer, oauth_subject)"
        )
        if conn.dialect.name == "sqlite":
            _migrate_redemptions(conn)
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_user_redemptions_user_id ON user_redemptions (user_id)")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_user_redemptions_code_id ON user_redemptions (code_id)")
        conn.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_user_redemptions_number_id ON user_redemptions (number_id)")
        # 热路径复合索引：公开列表/短信倒序/订单轮询/保活到期/审计筛选。
        _cols = {t: {c["name"] for c in inspect(conn).get_columns(t)}
                 for t in ("sms", "numbers", "orders", "accounts", "audit_logs",
                           "api_keys", "site_users", "user_redemptions")}
        for ddl in (
            "CREATE INDEX IF NOT EXISTS ix_sms_number_id_id ON sms (number_id, id DESC)",
            "CREATE INDEX IF NOT EXISTS ix_sms_owner_id ON sms (owner_user_id, id DESC)",
            "CREATE INDEX IF NOT EXISTS ix_numbers_public ON numbers "
            "(is_public, owner_user_id, status, last_sms_at DESC)",
            "CREATE INDEX IF NOT EXISTS ix_numbers_owner_status ON numbers (owner_user_id, status)",
            "CREATE INDEX IF NOT EXISTS ix_orders_status_created ON orders (status, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_accounts_status_keepalive ON accounts "
            "(status, next_keepalive_at)",
            "CREATE INDEX IF NOT EXISTS ix_audit_action_id ON audit_logs (action, id DESC)",
            "CREATE INDEX IF NOT EXISTS ix_api_keys_user_revoked ON api_keys (user_id, revoked_at)",
            "CREATE INDEX IF NOT EXISTS ix_sms_fetched_at ON sms (fetched_at)",
            "CREATE INDEX IF NOT EXISTS ix_sms_owner_number_id ON sms (owner_user_id, number_id, id DESC)",
            "CREATE INDEX IF NOT EXISTS ix_site_users_created ON site_users (created_at)",
            "CREATE INDEX IF NOT EXISTS ix_orders_status_paid ON orders (status, paid_at)",
            "CREATE INDEX IF NOT EXISTS ix_redemptions_created ON user_redemptions (created_at)",
            "CREATE INDEX IF NOT EXISTS ix_redemptions_number_user ON user_redemptions "
            "(number_id, user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_numbers_pool ON numbers "
            "(owner_user_id, is_public, status, expire_at, country_code)",
            "CREATE INDEX IF NOT EXISTS ix_numbers_account_phone ON numbers (account_id, phone_number)",
            # 发信箱：管理员全量倒序 / 用户只看自己发送的。
            "CREATE INDEX IF NOT EXISTS ix_sms_direction_id ON sms (direction, id DESC)",
            "CREATE INDEX IF NOT EXISTS ix_sms_owner_direction_id ON sms "
            "(owner_user_id, direction, id DESC)",
        ):
            # 极旧库可能缺列（迁移测试的最小 schema）：缺列的索引跳过，不阻断启动。
            import re as _re
            _m = _re.search(r"ON (\w+) \(([^)]+)\)", ddl)
            if _m:
                _need = {c.strip().split()[0] for c in _m.group(2).split(",")}
                if not _need <= _cols.get(_m.group(1), set()):
                    continue
            conn.exec_driver_sql(ddl)
        if ("numbers", "user_expire_at") in added:
            # 旧版本用户的使用期就是当时的号码到期时间；一次性继承，之后两条时间轴分开计算。
            conn.exec_driver_sql(
                "UPDATE numbers SET user_expire_at = expire_at"
                " WHERE owner_user_id IS NOT NULL AND expire_at IS NOT NULL"
            )


def begin_serial_write(db: Session) -> None:
    """Start a short write-first transaction; caller must release any read snapshot first."""
    conn = db.connection()
    if conn.dialect.name == "sqlite":
        conn.exec_driver_sql("BEGIN IMMEDIATE")


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """给后台任务用（不依赖 FastAPI 依赖注入）。"""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ping() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
