"""상담 로그, 사용자 피드백, 운영 통계(Admin Metrics) 영속 저장 서비스."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import delete, func, select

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
    user_id: int | None = None,
) -> int:
    engine = get_engine()
    now = datetime.now(timezone.utc)
    clean_region = (region or "").strip() or None
    clean_facility = (facility or "").strip() or None
    with engine.begin() as conn:
        result = conn.execute(
            chat_logs_table.insert().values(
                session_id=(session_id or "").strip() or None,
                user_id=user_id,
                query=query.strip(),
                region=None if clean_region == "전국" else clean_region,
                facility=None if clean_facility == "공통" else clean_facility,
                item=(answer.item or "")[:256],
                disposal_category=(answer.disposal_category or "")[:256],
                is_fallback=bool(answer.is_fallback),
                citation_count=len(answer.citations or []),
                elapsed_ms=round(max(float(elapsed_ms), 0.0), 2),
                channel=channel,
                answer_json=answer.model_dump_json(),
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
    user_id: int | None = None,
) -> dict[str, Any]:
    engine = get_engine()
    now = datetime.now(timezone.utc)
    clean_comment = (comment or "").strip() or None
    clean_region = (region or "").strip() or None
    with engine.begin() as conn:
        result = conn.execute(
            feedback_table.insert().values(
                session_id=(session_id or "").strip() or None,
                user_id=user_id,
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


# 예상 API 호출 비용 추정 기준 (경량 GPT + text-embedding-3-small 기준 참고 추정치)
_INPUT_PRICE_PER_1M_USD = 0.15
_OUTPUT_PRICE_PER_1M_USD = 0.60
_EMBED_PRICE_PER_1M_USD = 0.02
_USD_TO_KRW = 1450.0


def _estimate_turn_cost(
    *,
    query: str,
    answer_json: str,
    citation_count: int,
    channel: str,
    is_fallback: bool,
) -> dict[str, Any]:
    """실제 토큰 과금 로그가 없는 구간에서 텍스트 길이·근거 수·채널 기반으로 예상 비용을 산출."""
    query_tokens = max(int(len(query or "") * 0.7), 12)
    output_tokens = max(int(len(answer_json or "") * 0.7), 80 if is_fallback else 180)
    # 시스템 프롬프트 + 파싱/가드 오버헤드 + 검색 청크 컨텍스트
    rag_context_tokens = 1200 + max(int(citation_count), 0) * 380
    vision_tokens = 1100 if (channel or "").lower() == "vision" else 0
    input_tokens = query_tokens + rag_context_tokens + vision_tokens

    cost_usd = (
        (input_tokens / 1_000_000) * _INPUT_PRICE_PER_1M_USD
        + (output_tokens / 1_000_000) * _OUTPUT_PRICE_PER_1M_USD
        + (query_tokens / 1_000_000) * _EMBED_PRICE_PER_1M_USD
    )
    cost_krw = cost_usd * _USD_TO_KRW
    return {
        "est_input_tokens": input_tokens,
        "est_output_tokens": output_tokens,
        "est_cost_usd": round(cost_usd, 6),
        "est_cost_krw": round(cost_krw, 2),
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

        all_log_rows = conn.execute(
            select(chat_logs_table)
            .order_by(chat_logs_table.c.created_at.desc(), chat_logs_table.c.id.desc())
            .limit(300)
        ).all()

        recent_rows = all_log_rows[:recent_limit]

        unhelpful_rows = conn.execute(
            select(feedback_table)
            .where(feedback_table.c.rating == "unhelpful")
            .order_by(feedback_table.c.created_at.desc(), feedback_table.c.id.desc())
            .limit(recent_limit)
        ).all()

    # 세션별 그룹화 및 예상 API 비용 집계
    session_buckets: dict[str, list[dict[str, Any]]] = {}
    session_order: list[str] = []
    total_est_cost_usd = 0.0

    for row in all_log_rows:
        cost = _estimate_turn_cost(
            query=row.query or "",
            answer_json=row.answer_json or "",
            citation_count=int(row.citation_count or 0),
            channel=row.channel or "chat",
            is_fallback=bool(row.is_fallback),
        )
        total_est_cost_usd += cost["est_cost_usd"]

        sid = (row.session_id or "").strip() or f"no-session-{row.id}"
        if sid not in session_buckets:
            session_buckets[sid] = []
            session_order.append(sid)
        session_buckets[sid].append(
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
                **cost,
            }
        )

    session_logs: list[dict[str, Any]] = []
    for sid in session_order[:recent_limit]:
        turns_desc = session_buckets[sid]
        turns_asc = list(reversed(turns_desc))
        s_cost_usd = sum(t["est_cost_usd"] for t in turns_asc)
        s_elapsed = sum(t["elapsed_ms"] for t in turns_asc) / len(turns_asc)
        s_fallbacks = sum(1 for t in turns_asc if t["is_fallback"])
        s_region = next((t["region"] for t in turns_desc if t.get("region")), None)
        session_logs.append(
            {
                "session_id": sid,
                "region": s_region,
                "turn_count": len(turns_asc),
                "fallback_count": s_fallbacks,
                "avg_elapsed_ms": round(s_elapsed, 1),
                "est_cost_usd": round(s_cost_usd, 6),
                "est_cost_krw": round(s_cost_usd * _USD_TO_KRW, 2),
                "first_query": turns_asc[0]["query"],
                "last_activity_at": turns_desc[0]["created_at"],
                "turns": turns_asc,
            }
        )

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
        "total_est_cost_usd": round(total_est_cost_usd, 6),
        "total_est_cost_krw": round(total_est_cost_usd * _USD_TO_KRW, 2),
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
        "session_logs": session_logs,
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


def _row_to_history_item(row) -> dict[str, Any]:
    raw_answer = getattr(row, "answer_json", None)
    parsed_answer: dict[str, Any] | None = None
    if raw_answer:
        try:
            parsed_answer = json.loads(raw_answer)
        except Exception:
            parsed_answer = None
    return {
        "id": row.id,
        "session_id": row.session_id,
        "query": row.query,
        "region": row.region,
        "facility": row.facility,
        "item": row.item,
        "disposal_category": row.disposal_category,
        "is_fallback": bool(row.is_fallback),
        "citation_count": int(row.citation_count),
        "elapsed_ms": float(row.elapsed_ms),
        "channel": row.channel,
        "answer": parsed_answer,
        "created_at": _iso_or_str(row.created_at),
    }


def list_chat_history(
    *,
    session_id: str | None = None,
    query: str = "",
    region: str | None = None,
    channel: Literal["chat", "stream", "vision"] | None = None,
    user_id: int | None = None,
    limit: int = 30,
    offset: int = 0,
) -> dict[str, Any]:
    engine = get_engine()
    clean_sid = (session_id or "").strip()
    clean_region = (region or "").strip()
    clean_q = query.strip().casefold()

    with engine.connect() as conn:
        stmt = select(chat_logs_table).order_by(
            chat_logs_table.c.created_at.desc(), chat_logs_table.c.id.desc()
        )
        if user_id is not None:
            stmt = stmt.where(chat_logs_table.c.user_id == user_id)
        if clean_sid:
            stmt = stmt.where(chat_logs_table.c.session_id == clean_sid)
        if clean_region:
            stmt = stmt.where(chat_logs_table.c.region == clean_region)
        if channel is not None:
            stmt = stmt.where(chat_logs_table.c.channel == channel)
        rows = conn.execute(stmt).all()

    items = [_row_to_history_item(row) for row in rows]
    if clean_q:
        items = [
            entry
            for entry in items
            if clean_q
            in " ".join(
                [
                    entry["query"],
                    entry["item"],
                    entry["disposal_category"],
                    entry["region"] or "",
                ]
            ).casefold()
        ]
    total = len(items)
    return {"total": total, "items": items[offset : offset + limit]}


def get_chat_history_item(log_id: int) -> dict[str, Any] | None:
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            select(chat_logs_table).where(chat_logs_table.c.id == log_id)
        ).first()
        if row is None:
            return None
        return _row_to_history_item(row)


def delete_chat_history_item(log_id: int) -> bool:
    engine = get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            delete(chat_logs_table).where(chat_logs_table.c.id == log_id)
        )
        return (result.rowcount or 0) > 0
