"""고객문의 접수(사용자·게스트) 및 개발자/운영자 확인·답변 관리 서비스."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import insert, select, update

from src.services.database import get_engine, inquiries_table


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "user_id": int(row.user_id) if row.user_id is not None else None,
        "category": str(row.category or "other"),
        "title": str(row.title or ""),
        "content": str(row.content or ""),
        "contact_email": row.contact_email,
        "app_version": row.app_version,
        "device_info": row.device_info,
        "status": str(row.status or "open"),
        "admin_reply": row.admin_reply,
        "replied_at": _format_dt(row.replied_at) if row.replied_at else None,
        "created_at": _format_dt(row.created_at),
        "updated_at": _format_dt(row.updated_at),
    }


def create_inquiry(
    *,
    category: str,
    title: str,
    content: str,
    user_id: int | None = None,
    contact_email: str | None = None,
    app_version: str | None = None,
    device_info: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        res = conn.execute(
            insert(inquiries_table).values(
                user_id=user_id,
                category=category,
                title=title.strip(),
                content=content.strip(),
                contact_email=(contact_email or "").strip() or None,
                app_version=(app_version or "").strip() or None,
                device_info=(device_info or "").strip() or None,
                status="open",
                created_at=now,
                updated_at=now,
            )
        )
        new_id = int(res.inserted_primary_key[0])
        row = conn.execute(
            select(inquiries_table).where(inquiries_table.c.id == new_id)
        ).first()
    return _row_to_dict(row)


def _summarize_inquiry_rows(rows: list[Any]) -> dict[str, Any]:
    items = [_row_to_dict(r) for r in rows]
    return {
        "total": len(items),
        "open_count": sum(1 for x in items if x["status"] == "open"),
        "in_progress_count": sum(1 for x in items if x["status"] == "in_progress"),
        "resolved_count": sum(1 for x in items if x["status"] == "resolved"),
        "items": items,
    }


def list_user_inquiries(
    user_id: int,
    *,
    limit: int = 50,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        rows = conn.execute(
            select(inquiries_table)
            .where(inquiries_table.c.user_id == user_id)
            .order_by(inquiries_table.c.created_at.desc(), inquiries_table.c.id.desc())
            .limit(limit)
        ).all()
    return _summarize_inquiry_rows(rows)


def list_admin_inquiries(
    *,
    status_filter: str | None = None,
    category_filter: str | None = None,
    limit: int = 100,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    stmt = select(inquiries_table)
    if status_filter:
        stmt = stmt.where(inquiries_table.c.status == status_filter)
    if category_filter:
        stmt = stmt.where(inquiries_table.c.category == category_filter)
    stmt = stmt.order_by(inquiries_table.c.created_at.desc(), inquiries_table.c.id.desc()).limit(limit)
    with engine.connect() as conn:
        rows = conn.execute(stmt).all()
    return _summarize_inquiry_rows(rows)


def get_inquiry(inquiry_id: int, *, database_url: str | None = None) -> dict[str, Any] | None:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        row = conn.execute(
            select(inquiries_table).where(inquiries_table.c.id == inquiry_id)
        ).first()
    return _row_to_dict(row) if row is not None else None


def update_admin_inquiry(
    inquiry_id: int,
    *,
    status: str | None = None,
    admin_reply: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any] | None:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        existing = conn.execute(
            select(inquiries_table).where(inquiries_table.c.id == inquiry_id)
        ).first()
        if existing is None:
            return None
        values: dict[str, Any] = {"updated_at": now}
        if admin_reply is not None:
            values["admin_reply"] = admin_reply.strip()
            values["replied_at"] = now
            if status is None and existing.status == "open":
                values["status"] = "resolved"
        if status is not None:
            values["status"] = status
        conn.execute(
            update(inquiries_table)
            .where(inquiries_table.c.id == inquiry_id)
            .values(**values)
        )
        row = conn.execute(
            select(inquiries_table).where(inquiries_table.c.id == inquiry_id)
        ).first()
    result = _row_to_dict(row)
    if admin_reply is not None and admin_reply.strip() and existing.user_id is not None:
        from src.services.notification_service import create_notification

        create_notification(
            int(existing.user_id),
            notif_type="inquiry_reply",
            title="고객문의 답변이 도착했어요",
            body=f"'{existing.title}' 문의에 개발팀 답변이 등록되었습니다.",
            link_type="inquiry",
            link_id=int(inquiry_id),
            database_url=database_url,
        )
    return result
