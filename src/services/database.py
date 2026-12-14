"""SQLite(로컬) 및 PostgreSQL(AWS RDS) 겸용 SQLAlchemy 데이터베이스 계층."""

from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Engine,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    text,
)

from configs.settings import settings

metadata = MetaData()

sessions_table = Table(
    "sessions",
    metadata,
    Column("session_id", String(128), primary_key=True),
    Column("region", String(128), nullable=True),
    Column("facility", String(128), nullable=True),
    Column("custom_space_name", String(256), nullable=True),
    Column("custom_rules_json", Text, nullable=False, default="[]"),
    Column("turns_json", Text, nullable=False, default="[]"),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

chat_logs_table = Table(
    "chat_logs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("session_id", String(128), nullable=True, index=True),
    Column("query", Text, nullable=False),
    Column("region", String(128), nullable=True, index=True),
    Column("facility", String(128), nullable=True),
    Column("item", String(256), nullable=False, default=""),
    Column("disposal_category", String(256), nullable=False, default=""),
    Column("is_fallback", Boolean, nullable=False, default=False, index=True),
    Column("citation_count", Integer, nullable=False, default=0),
    Column("elapsed_ms", Float, nullable=False, default=0.0),
    Column("channel", String(32), nullable=False, default="chat"),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

feedback_table = Table(
    "feedback",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("session_id", String(128), nullable=True, index=True),
    Column("query", Text, nullable=False),
    Column("answer_summary", Text, nullable=False, default=""),
    Column("rating", String(16), nullable=False, index=True),
    Column("comment", Text, nullable=True),
    Column("region", String(128), nullable=True),
    Column("is_fallback", Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

_engine_lock = Lock()
_engines: dict[str, Engine] = {}
_initialized_urls: set[str] = set()


def _resolve_db_url(database_url: str | None = None) -> str:
    url = (database_url or getattr(settings, "database_url", "") or "").strip()
    return url or "sqlite:///./data/recycle_all.db"


def _ensure_sqlite_dir(url: str) -> None:
    if not url.startswith("sqlite:///") or url == "sqlite:///:memory:":
        return
    raw_path = url.removeprefix("sqlite:///")
    if raw_path:
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


def get_engine(database_url: str | None = None) -> Engine:
    url = _resolve_db_url(database_url)
    with _engine_lock:
        engine = _engines.get(url)
        if engine is None:
            _ensure_sqlite_dir(url)
            kwargs: dict[str, Any] = {"future": True}
            if url.startswith("sqlite"):
                kwargs["connect_args"] = {"check_same_thread": False}
            else:
                kwargs["pool_pre_ping"] = True
            engine = create_engine(url, **kwargs)
            _engines[url] = engine
        if url not in _initialized_urls:
            metadata.create_all(engine)
            _initialized_urls.add(url)
        return engine


def init_db(database_url: str | None = None) -> Engine:
    return get_engine(database_url)


def check_db_connection(database_url: str | None = None) -> None:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))


def reset_db_engine(database_url: str | None = None) -> None:
    with _engine_lock:
        if database_url is None:
            for eng in _engines.values():
                eng.dispose()
            _engines.clear()
            _initialized_urls.clear()
        else:
            url = _resolve_db_url(database_url)
            eng = _engines.pop(url, None)
            if eng is not None:
                eng.dispose()
            _initialized_urls.discard(url)
