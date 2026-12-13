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
        cur.close()


# create_all 只创建缺少的表；旧表用显式、可重复执行的加法迁移补上可空列。
_ADDITIONS = {
    "site_users": {
        "password_set": "BOOLEAN NOT NULL DEFAULT TRUE",
        "oauth_issuer": "TEXT DEFAULT NULL",
        "oauth_subject": "TEXT DEFAULT NULL",
        "avatar_url": "TEXT DEFAULT NULL",
    },
    "accounts": {"proxy_id": "INTEGER DEFAULT NULL REFERENCES proxies(id)"},
    "numbers": {"owner_user_id": "INTEGER DEFAULT NULL REFERENCES site_users(id)"},
    "sms": {"owner_user_id": "INTEGER DEFAULT NULL REFERENCES site_users(id)",
            "owner_pushed_at": "TIMESTAMP DEFAULT NULL",
            "was_public": "BOOLEAN NOT NULL DEFAULT FALSE"},
}


def init_db(bind: Engine | None = None) -> None:
    from . import models  # noqa: F401  确保模型注册

    bind = engine if bind is None else bind
    with bind.begin() as conn:
        if conn.dialect.name == "sqlite":
            # SQLite 的默认事务模式不会为 DDL 自动 BEGIN；序列化并发启动的迁移。
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        Base.metadata.create_all(bind=conn)
        inspector = inspect(conn)
        for table, additions in _ADDITIONS.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in additions.items():
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                    if table == "sms" and name == "was_public":
                        conn.exec_driver_sql("UPDATE sms SET was_public=TRUE WHERE number_id IN "
                                             "(SELECT id FROM numbers WHERE is_public=TRUE)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_accounts_proxy_id ON accounts (proxy_id)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_numbers_owner_user_id ON numbers (owner_user_id)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_sms_owner_user_id ON sms (owner_user_id)")
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_site_users_oauth_identity "
            "ON site_users (oauth_issuer, oauth_subject)"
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
