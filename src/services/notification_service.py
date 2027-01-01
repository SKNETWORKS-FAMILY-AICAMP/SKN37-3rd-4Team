"""사용자 인앱 알림 센터(문의 답변·공간 인증·규칙 변경·제보 알림) 서비스."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import and_, delete, insert, select, update

from src.services.database import (
    get_engine,
    notifications_table,
    user_settings_table,
    user_spaces_table,
)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "user_id": int(row.user_id),
        "notif_type": str(row.notif_type or "system"),
        "title": str(row.title or ""),
        "body": str(row.body or ""),
        "link_type": row.link_type,
        "link_id": int(row.link_id) if row.link_id is not None else None,
        "is_read": bool(row.is_read),
        "created_at": _format_dt(row.created_at),
    }


def _is_setting_enabled(
    conn: Any,
    user_id: int,
    setting_column: str,
) -> bool:
    row = conn.execute(
        select(user_settings_table).where(user_settings_table.c.user_id == user_id)
    ).first()
    if row is None:
        return True
    return bool(getattr(row, setting_column, True))


def create_notification(
    user_id: int,
    *,
    notif_type: str = "system",
    title: str,
    body: str,
    link_type: str | None = None,
    link_id: int | None = None,
    respect_setting: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any] | None:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        if respect_setting and not _is_setting_enabled(conn, user_id, respect_setting):
            return None
        res = conn.execute(
            insert(notifications_table).values(
                user_id=user_id,
                notif_type=notif_type,
                title=title.strip()[:200],
                body=body.strip(),
                link_type=link_type,
                link_id=link_id,
                is_read=False,
                created_at=now,
            )
        )
        new_id = int(res.inserted_primary_key[0])
        row = conn.execute(
            select(notifications_table).where(notifications_table.c.id == new_id)
        ).first()
    return _row_to_dict(row)


def notify_space_subscribers(
    space_id: int,
    *,
    exclude_user_id: int | None = None,
    title: str,
    body: str,
    database_url: str | None = None,
) -> int:
    engine = get_engine(database_url)
    now = _now_utc()
    count = 0
    with engine.begin() as conn:
        rows = conn.execute(
            select(user_spaces_table.c.user_id)
            .where(user_spaces_table.c.space_id == space_id)
            .distinct()
        ).all()
        for row in rows:
            uid = int(row.user_id)
            if exclude_user_id is not None and uid == int(exclude_user_id):
                continue
            if not _is_setting_enabled(conn, uid, "space_update_notify_enabled"):
                continue
            conn.execute(
                insert(notifications_table).values(
                    user_id=uid,
                    notif_type="space_rule_updated",
                    title=title.strip()[:200],
                    body=body.strip(),
                    link_type="my_spaces",
                    link_id=space_id,
                    is_read=False,
                    created_at=now,
                )
            )
            count += 1
    return count


def list_user_notifications(
    user_id: int,
    *,
    limit: int = 50,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        rows = conn.execute(
            select(notifications_table)
            .where(notifications_table.c.user_id == user_id)
            .order_by(notifications_table.c.created_at.desc(), notifications_table.c.id.desc())
            .limit(limit)
        ).all()
    items = [_row_to_dict(r) for r in rows]
    unread_count = sum(1 for x in items if not x["is_read"])
    return {
        "total": len(items),
        "unread_count": unread_count,
        "items": items,
    }


def mark_notification_read(
    user_id: int,
    notification_id: int,
    *,
    database_url: str | None = None,
) -> dict[str, Any] | None:
    engine = get_engine(database_url)
    with engine.begin() as conn:
        existing = conn.execute(
            select(notifications_table).where(
                and_(
                    notifications_table.c.id == notification_id,
                    notifications_table.c.user_id == user_id,
                )
            )
        ).first()
        if existing is None:
            return None
        if not existing.is_read:
            conn.execute(
                update(notifications_table)
                .where(notifications_table.c.id == notification_id)
                .values(is_read=True)
            )
        row = conn.execute(
            select(notifications_table).where(notifications_table.c.id == notification_id)
        ).first()
    return _row_to_dict(row)


def mark_all_notifications_read(
    user_id: int,
    *,
    database_url: str | None = None,
) -> int:
    engine = get_engine(database_url)
    with engine.begin() as conn:
        res = conn.execute(
            update(notifications_table)
            .where(
                and_(
                    notifications_table.c.user_id == user_id,
                    notifications_table.c.is_read.is_(False),
                )
            )
            .values(is_read=True)
        )
        return int(res.rowcount or 0)


def delete_notification(
    user_id: int,
    notification_id: int,
    *,
    database_url: str | None = None,
) -> bool:
    engine = get_engine(database_url)
    with engine.begin() as conn:
        res = conn.execute(
            delete(notifications_table).where(
                and_(
                    notifications_table.c.id == notification_id,
                    notifications_table.c.user_id == user_id,
                )
            )
        )
        return bool(res.rowcount and res.rowcount > 0)
