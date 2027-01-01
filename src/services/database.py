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
    inspect,
    text,
)

from configs.settings import settings

metadata = MetaData()

sessions_table = Table(
    "sessions",
    metadata,
    Column("session_id", String(128), primary_key=True),
    Column("user_id", Integer, nullable=True, index=True),
    Column("title", String(200), nullable=True),
    Column("region", String(128), nullable=True),
    Column("facility", String(128), nullable=True),
    Column("active_space_id", Integer, nullable=True, index=True),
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
    Column("user_id", Integer, nullable=True, index=True),
    Column("query", Text, nullable=False),
    Column("region", String(128), nullable=True, index=True),
    Column("facility", String(128), nullable=True),
    Column("item", String(256), nullable=False, default=""),
    Column("disposal_category", String(256), nullable=False, default=""),
    Column("is_fallback", Boolean, nullable=False, default=False, index=True),
    Column("citation_count", Integer, nullable=False, default=0),
    Column("elapsed_ms", Float, nullable=False, default=0.0),
    Column("channel", String(32), nullable=False, default="chat"),
    Column("answer_json", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

feedback_table = Table(
    "feedback",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("session_id", String(128), nullable=True, index=True),
    Column("user_id", Integer, nullable=True, index=True),
    Column("query", Text, nullable=False),
    Column("answer_summary", Text, nullable=False, default=""),
    Column("rating", String(16), nullable=False, index=True),
    Column("comment", Text, nullable=True),
    Column("region", String(128), nullable=True),
    Column("is_fallback", Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

collection_points_table = Table(
    "collection_points",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("category", String(64), nullable=False, index=True),
    Column("name", String(200), nullable=False),
    Column("address", String(300), nullable=False, default=""),
    Column("sido", String(64), nullable=False, default="", index=True),
    Column("sigungu", String(64), nullable=False, default="", index=True),
    Column("dong", String(64), nullable=True, index=True),
    Column("lat", Float, nullable=True, index=True),
    Column("lng", Float, nullable=True, index=True),
    Column("operating_hours", String(128), nullable=True),
    Column("phone", String(64), nullable=True),
    Column("source", String(64), nullable=False, default="public_csv", index=True),
    Column("external_id", String(128), nullable=True, index=True),
    Column("note", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

users_table = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("provider", String(32), nullable=False, default="local", index=True),
    Column("provider_user_id", String(128), nullable=True, index=True),
    Column("kakao_id", String(128), nullable=True, index=True),
    Column("email", String(256), nullable=True, index=True),
    Column("password_hash", String(256), nullable=True),
    Column("nickname", String(128), nullable=False, default=""),
    Column("avatar_url", String(512), nullable=True),
    Column("province", String(64), nullable=True),
    Column("district", String(64), nullable=True),
    Column("neighborhood", String(64), nullable=True),
    Column("custom_space_name", String(256), nullable=True),
    Column("custom_rules_json", Text, nullable=False, default="[]"),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

oauth_states_table = Table(
    "oauth_states",
    metadata,
    Column("state", String(128), primary_key=True),
    Column("provider", String(32), nullable=False, default="kakao"),
    Column("status", String(32), nullable=False, default="pending"),
    Column("user_id", Integer, nullable=True),
    Column("link_user_id", Integer, nullable=True),
    Column("access_token", Text, nullable=True),
    Column("error_message", Text, nullable=True),
    Column("redirect_uri", String(512), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
)

spaces_table = Table(
    "spaces",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("owner_user_id", Integer, nullable=False, index=True),
    Column("name", String(200), nullable=False),
    Column("space_type", String(32), nullable=False, default="coworking", index=True),
    Column("address", String(300), nullable=False, default=""),
    Column("province", String(64), nullable=False, default="", index=True),
    Column("district", String(64), nullable=False, default="", index=True),
    Column("neighborhood", String(64), nullable=True),
    Column("lat", Float, nullable=True, index=True),
    Column("lng", Float, nullable=True, index=True),
    Column("rules_json", Text, nullable=False, default="[]"),
    Column("qr_token", String(64), nullable=False, unique=True, index=True),
    Column("verification_status", String(32), nullable=False, default="community", index=True),
    Column("verification_method", String(32), nullable=False, default="none"),
    Column("verification_email", String(256), nullable=True),
    Column("verification_code", String(16), nullable=True),
    Column("verification_code_expires_at", DateTime(timezone=True), nullable=True),
    Column("evidence_note", Text, nullable=True),
    Column("evidence_image_b64", Text, nullable=True),
    Column("rejection_reason", Text, nullable=True),
    Column("verified_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

user_spaces_table = Table(
    "user_spaces",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=False, index=True),
    Column("label", String(32), nullable=False, default="직장"),
    Column("space_id", Integer, nullable=True, index=True),
    Column("custom_space_name", String(256), nullable=True),
    Column("custom_rules_json", Text, nullable=False, default="[]"),
    Column("province", String(64), nullable=True),
    Column("district", String(64), nullable=True),
    Column("neighborhood", String(64), nullable=True),
    Column("lat", Float, nullable=True),
    Column("lng", Float, nullable=True),
    Column("is_active", Boolean, nullable=False, default=False, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

space_reports_table = Table(
    "space_reports",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("space_id", Integer, nullable=False, index=True),
    Column("reporter_user_id", Integer, nullable=False, index=True),
    Column("message", Text, nullable=False),
    Column("status", String(32), nullable=False, default="open", index=True),
    Column("manager_note", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("resolved_at", DateTime(timezone=True), nullable=True),
)

user_settings_table = Table(
    "user_settings",
    metadata,
    Column("user_id", Integer, primary_key=True),
    Column("schedule_notify_enabled", Boolean, nullable=False, default=True),
    Column("schedule_notify_time", String(16), nullable=False, default="18:00"),
    Column("schedule_notify_items_json", Text, nullable=False, default='["재활용품", "일반쓰레기"]'),
    Column("space_update_notify_enabled", Boolean, nullable=False, default=True),
    Column("gps_auto_switch_suggest", Boolean, nullable=False, default=True),
    Column("manager_notify_enabled", Boolean, nullable=False, default=True),
    Column("default_language", String(16), nullable=False, default="auto"),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

inquiries_table = Table(
    "inquiries",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=True, index=True),
    Column("category", String(32), nullable=False, default="other", index=True),
    Column("title", String(200), nullable=False),
    Column("content", Text, nullable=False),
    Column("contact_email", String(256), nullable=True),
    Column("app_version", String(32), nullable=True),
    Column("device_info", String(128), nullable=True),
    Column("status", String(32), nullable=False, default="open", index=True),
    Column("admin_reply", Text, nullable=True),
    Column("replied_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

recycling_tips_table = Table(
    "recycling_tips",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("category", String(32), nullable=False, default="common", index=True),
    Column("title", String(200), nullable=False),
    Column("body", Text, nullable=False),
    Column("tag", String(64), nullable=True),
    Column("is_active", Boolean, nullable=False, default=True, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False, index=True),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

notifications_table = Table(
    "notifications",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, nullable=False, index=True),
    Column("notif_type", String(32), nullable=False, default="system", index=True),
    Column("title", String(200), nullable=False),
    Column("body", Text, nullable=False),
    Column("link_type", String(32), nullable=True),
    Column("link_id", Integer, nullable=True),
    Column("is_read", Boolean, nullable=False, default=False, index=True),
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


def _ensure_missing_columns(engine: Engine) -> None:
    """기존 로컬 SQLite/DB 파일에 새 컬럼이 누락된 경우 안전하게 보강합니다."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    migrations = {
        "sessions": [("title", "VARCHAR(200)"), ("user_id", "INTEGER"), ("active_space_id", "INTEGER")],
        "chat_logs": [("answer_json", "TEXT"), ("user_id", "INTEGER")],
        "feedback": [("user_id", "INTEGER")],
        "users": [("kakao_id", "VARCHAR(128)")],
        "oauth_states": [("link_user_id", "INTEGER")],
    }
    with engine.begin() as conn:
        for table_name, columns in migrations.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
            for col_name, col_type in columns:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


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
            _ensure_missing_columns(engine)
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
