"""상담 로그, 사용자 피드백, 운영 통계(Admin Metrics) 영속 저장 서비스."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import func, select

from src.schemas.response import FinalAnswer
from src.services.database import chat_logs_table, feedback_table, get_engine, sessions_table


def _iso_or_str(dt: Any) -> str:
    if hasattr(dt, "isoformat"):
        return dt.isoformat()
    return str(dt or "")


def record_chat_log(
    *,
    session_id: str | None,
    query: str,
    region: str | None,
    facility: str | None,
    answer: FinalAnswer,
    elapsed_ms: float,
    channel: Literal["chat", "stream", "vision"] = "chat",
) -> int:
    engine = get_engine()
    now = datetime.now(timezone.utc)
    clean_region = (region or "").strip() or None
    clean_facility = (facility or "").strip() or None
    with engine.begin() as conn:
        result = conn.execute(
            chat_logs_table.insert().values(
                session_id=(session_id or "").strip() or None,
                query=query.strip(),
                region=None if clean_region == "전국" else clean_region,
                facility=None if clean_facility == "공통" else clean_facility,
                item=(answer.item or "")[:256],
                disposal_category=(answer.disposal_category or "")[:256],
                is_fallback=bool(answer.is_fallback),
                citation_count=len(answer.citations or []),
                elapsed_ms=round(max(float(elapsed_ms), 0.0), 2),
                channel=channel,
                created_at=now,
            )
        )
        inserted_pk = result.inserted_primary_key
        return int(inserted_pk[0]) if inserted_pk else 0


def submit_feedback(
    *,
    query: str,
    rating: Literal["helpful", "unhelpful"],
    session_id: str | None = None,
    answer_summary: str = "",
    comment: str | None = None,
    region: str | None = None,
    is_fallback: bool = False,
) -> dict[str, Any]:
    engine = get_engine()
    now = datetime.now(timezone.utc)
    clean_comment = (comment or "").strip() or None
    clean_region = (region or "").strip() or None
    with engine.begin() as conn:
        result = conn.execute(
            feedback_table.insert().values(
                session_id=(session_id or "").strip() or None,
                query=query.strip(),
                answer_summary=(answer_summary or "").strip()[:1000],
                rating=rating,
                comment=clean_comment,
                region=clean_region,
                is_fallback=bool(is_fallback),
                created_at=now,
            )
        )
        inserted_pk = result.inserted_primary_key
        feedback_id = int(inserted_pk[0]) if inserted_pk else 0

    return {
        "id": feedback_id,
        "session_id": (session_id or "").strip() or None,
        "query": query.strip(),
        "rating": rating,
        "comment": clean_comment,
        "created_at": now.isoformat(),
    }


def list_feedback(
    *,
    rating: Literal["helpful", "unhelpful"] | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    engine = get_engine()
    with engine.connect() as conn:
        stmt = select(feedback_table).order_by(
            feedback_table.c.created_at.desc(), feedback_table.c.id.desc()
        )
        count_stmt = select(func.count()).select_from(feedback_table)
        if rating is not None:
            stmt = stmt.where(feedback_table.c.rating == rating)
            count_stmt = count_stmt.where(feedback_table.c.rating == rating)

        total = int(conn.execute(count_stmt).scalar_one())
        rows = conn.execute(stmt.limit(limit)).all()

    return {
        "total": total,
        "items": [
            {
                "id": row.id,
                "session_id": row.session_id,
                "query": row.query,
                "answer_summary": row.answer_summary,
                "rating": row.rating,
                "comment": row.comment,
                "region": row.region,
                "is_fallback": bool(row.is_fallback),
                "created_at": _iso_or_str(row.created_at),
            }
            for row in rows
        ],
    }


def get_admin_metrics(recent_limit: int = 20) -> dict[str, Any]:
    engine = get_engine()
    with engine.connect() as conn:
        total_sessions = int(
            conn.execute(select(func.count()).select_from(sessions_table)).scalar_one()
        )
        total_queries = int(
            conn.execute(select(func.count()).select_from(chat_logs_table)).scalar_one()
        )
        fallback_count = int(
            conn.execute(
                select(func.count())
                .select_from(chat_logs_table)
                .where(chat_logs_table.c.is_fallback.is_(True))
            ).scalar_one()
        )
        avg_elapsed = conn.execute(
            select(func.avg(chat_logs_table.c.elapsed_ms))
        ).scalar_one()

        helpful_count = int(
            conn.execute(
                select(func.count())
                .select_from(feedback_table)
                .where(feedback_table.c.rating == "helpful")
            ).scalar_one()
        )
        unhelpful_count = int(
            conn.execute(
                select(func.count())
                .select_from(feedback_table)
                .where(feedback_table.c.rating == "unhelpful")
            ).scalar_one()
        )

        region_rows = conn.execute(
            select(
                chat_logs_table.c.region,
                func.count(chat_logs_table.c.id).label("cnt"),
            )
            .where(chat_logs_table.c.region.is_not(None))
            .group_by(chat_logs_table.c.region)
            .order_by(func.count(chat_logs_table.c.id).desc())
            .limit(10)
        ).all()

        recent_rows = conn.execute(
            select(chat_logs_table)
            .order_by(chat_logs_table.c.created_at.desc(), chat_logs_table.c.id.desc())
            .limit(recent_limit)
        ).all()

        unhelpful_rows = conn.execute(
            select(feedback_table)
            .where(feedback_table.c.rating == "unhelpful")
            .order_by(feedback_table.c.created_at.desc(), feedback_table.c.id.desc())
            .limit(recent_limit)
        ).all()

    total_feedback = helpful_count + unhelpful_count
    return {
        "total_sessions": total_sessions,
        "total_queries": total_queries,
        "fallback_count": fallback_count,
        "fallback_rate": round((fallback_count / total_queries) * 100, 1) if total_queries else 0.0,
        "avg_elapsed_ms": round(float(avg_elapsed or 0.0), 1),
        "helpful_count": helpful_count,
        "unhelpful_count": unhelpful_count,
        "helpful_rate": round((helpful_count / total_feedback) * 100, 1) if total_feedback else 0.0,
        "top_regions": [{"region": row.region, "count": int(row.cnt)} for row in region_rows],
        "recent_queries": [
            {
                "id": row.id,
                "session_id": row.session_id,
                "query": row.query,
                "region": row.region,
                "item": row.item,
                "disposal_category": row.disposal_category,
                "is_fallback": bool(row.is_fallback),
                "citation_count": int(row.citation_count),
                "elapsed_ms": float(row.elapsed_ms),
                "channel": row.channel,
                "created_at": _iso_or_str(row.created_at),
            }
            for row in recent_rows
        ],
        "recent_unhelpful": [
            {
                "id": row.id,
                "session_id": row.session_id,
                "query": row.query,
                "answer_summary": row.answer_summary,
                "rating": row.rating,
                "comment": row.comment,
                "region": row.region,
                "is_fallback": bool(row.is_fallback),
                "created_at": _iso_or_str(row.created_at),
            }
            for row in unhelpful_rows
        ],
    }
