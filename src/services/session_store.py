from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import delete, func, select

from src.schemas.query import ChatRequest, ChatTurn
from src.schemas.response import FinalAnswer
from src.services.database import get_engine, sessions_table

MAX_SESSIONS = 500
MAX_TURNS_PER_SESSION = 20

_FRESH_FULL_QUERY_CUES = (
    "어떻게 버려",
    "어디에 버려",
    "어디에다 버려",
    "버려야",
    "버리나요",
    "분리수거",
    "분리배출",
    "수수료 얼마",
    "가격 얼마",
    "추천해",
)
_CLARIFY_CATEGORIES = ("추가 정보 필요", "조건 확인 필요")


@dataclass
class SessionRecord:
    session_id: str
    user_id: int | None = None
    title: str | None = None
    region: str | None = None
    facility: str | None = None
    custom_space_name: str | None = None
    custom_rules: list[str] = field(default_factory=list)
    turns: list[ChatTurn] = field(default_factory=list)
    updated_at: str | None = None


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso_or_str(dt: object) -> str | None:
    if dt is None:
        return None
    return dt.isoformat() if hasattr(dt, "isoformat") else str(dt)


def _default_session_title(query: str) -> str:
    cleaned = " ".join((query or "").strip().split())
    if len(cleaned) <= 40:
        return cleaned
    return f"{cleaned[:37]}..."


def _row_to_record(row) -> SessionRecord:
    raw_rules = json.loads(row.custom_rules_json or "[]")
    raw_turns = json.loads(row.turns_json or "[]")
    return SessionRecord(
        session_id=row.session_id,
        user_id=getattr(row, "user_id", None),
        title=getattr(row, "title", None),
        region=row.region,
        facility=row.facility,
        custom_space_name=row.custom_space_name,
        custom_rules=[str(r) for r in raw_rules],
        turns=[ChatTurn.model_validate(item) for item in raw_turns],
        updated_at=_iso_or_str(getattr(row, "updated_at", None)),
    )


def _save_record(record: SessionRecord) -> None:
    engine = get_engine()
    rules_json = json.dumps(record.custom_rules, ensure_ascii=False)
    turns_json = json.dumps(
        [turn.model_dump() for turn in record.turns[-MAX_TURNS_PER_SESSION:]],
        ensure_ascii=False,
    )
    now = _now_utc()
    record.updated_at = now.isoformat()
    with engine.begin() as conn:
        existing = conn.execute(
            select(sessions_table.c.session_id).where(
                sessions_table.c.session_id == record.session_id
            )
        ).first()
        if existing is None:
            total = conn.execute(select(func.count()).select_from(sessions_table)).scalar_one()
            if total >= MAX_SESSIONS:
                excess = total - MAX_SESSIONS + 1
                oldest_ids = [
                    r[0]
                    for r in conn.execute(
                        select(sessions_table.c.session_id)
                        .order_by(sessions_table.c.updated_at.asc())
                        .limit(excess)
                    ).all()
                ]
                if oldest_ids:
                    conn.execute(
                        delete(sessions_table).where(sessions_table.c.session_id.in_(oldest_ids))
                    )
            conn.execute(
                sessions_table.insert().values(
                    session_id=record.session_id,
                    user_id=record.user_id,
                    title=record.title,
                    region=record.region,
                    facility=record.facility,
                    custom_space_name=record.custom_space_name,
                    custom_rules_json=rules_json,
                    turns_json=turns_json,
                    updated_at=now,
                )
            )
        else:
            conn.execute(
                sessions_table.update()
                .where(sessions_table.c.session_id == record.session_id)
                .values(
                    user_id=record.user_id,
                    title=record.title,
                    region=record.region,
                    facility=record.facility,
                    custom_space_name=record.custom_space_name,
                    custom_rules_json=rules_json,
                    turns_json=turns_json,
                    updated_at=now,
                )
            )


def get_session_record(session_id: str) -> SessionRecord | None:
    sid = session_id.strip()
    if not sid:
        return None
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            select(sessions_table).where(sessions_table.c.session_id == sid)
        ).first()
        if row is None:
            return None
        return _row_to_record(row)


def _get_or_create_record(session_id: str) -> SessionRecord:
    existing = get_session_record(session_id)
    if existing is not None:
        return existing
    record = SessionRecord(session_id=session_id.strip())
    _save_record(record)
    return record


def delete_session_record(session_id: str) -> bool:
    sid = session_id.strip()
    if not sid:
        return False
    engine = get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            delete(sessions_table).where(sessions_table.c.session_id == sid)
        )
        return (result.rowcount or 0) > 0


def list_sessions(
    *,
    query: str = "",
    region: str | None = None,
    user_id: int | None = None,
    limit: int = 30,
    offset: int = 0,
) -> dict[str, object]:
    engine = get_engine()
    clean_region = (region or "").strip()
    clean_q = query.strip().casefold()

    with engine.connect() as conn:
        stmt = select(sessions_table).order_by(sessions_table.c.updated_at.desc())
        if user_id is not None:
            stmt = stmt.where(sessions_table.c.user_id == user_id)
        if clean_region:
            stmt = stmt.where(sessions_table.c.region == clean_region)
        rows = conn.execute(stmt).all()

    matched_items: list[dict[str, object]] = []
    for row in rows:
        record = _row_to_record(row)
        first_user = next((t.content for t in record.turns if t.role == "user"), "")
        title = record.title or (_default_session_title(first_user) if first_user else record.session_id)
        last_msg = record.turns[-1].content if record.turns else ""
        if clean_q:
            haystack = " ".join(
                [
                    record.session_id,
                    title,
                    record.region or "",
                    record.custom_space_name or "",
                    " ".join(t.content for t in record.turns),
                ]
            ).casefold()
            if clean_q not in haystack:
                continue
        matched_items.append(
            {
                "session_id": record.session_id,
                "title": title,
                "region": record.region,
                "facility": record.facility,
                "custom_space_name": record.custom_space_name,
                "turn_count": len(record.turns),
                "last_message_preview": last_msg[:120],
                "updated_at": record.updated_at or "",
            }
        )

    total = len(matched_items)
    sliced = matched_items[offset : offset + limit]
    return {"total": total, "items": sliced}


def update_session_title(session_id: str, title: str | None) -> SessionRecord | None:
    record = get_session_record(session_id)
    if record is None:
        return None
    cleaned = " ".join((title or "").strip().split())[:200]
    record.title = cleaned or None
    _save_record(record)
    return record


def clear_all_sessions() -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(delete(sessions_table))


def _clean_followup_reply(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"[?!.]+$", "", cleaned).strip()
    cleaned = re.sub(r"(?:이에요|예요|입니다|이요|네요|요)$", "", cleaned).strip()
    return cleaned or text.strip()


def _is_clarification_followup(reply: str, last_assistant: ChatTurn | None) -> bool:
    if last_assistant is None:
        return False
    cat = (last_assistant.disposal_category or "").strip()
    if not any(tag in cat for tag in _CLARIFY_CATEGORIES):
        return False
    text = reply.strip()
    if not text or len(text) > 45:
        return False
    return not any(cue in text for cue in _FRESH_FULL_QUERY_CUES)


def _merge_clarification_query(
    reply: str,
    last_user: ChatTurn | None,
    last_assistant: ChatTurn | None,
) -> str:
    if not _is_clarification_followup(reply, last_assistant):
        return reply

    cleaned_reply = _clean_followup_reply(reply)
    cat = (last_assistant.disposal_category or "") if last_assistant else ""
    item = (last_assistant.item or "").strip() if last_assistant else ""
    prev_user_q = (last_user.content or "").strip() if last_user else ""

    # 1) 가격 조회 되묻기: 기존 가격 질문 뒤에 사용자가 보충한 지역/용량/규격 조건 결합
    if "가격 조회" in cat and prev_user_q:
        return f"{prev_user_q} {cleaned_reply}".strip()

    # 2) 마크 재질 되묻기 ("OTHER 표시" 등): 분류 + 재질 코드를 결합해 재되묻기 방지
    mark_match = re.match(
        r"^(HDPE|LDPE|OTHER|PET|PP|PS)\s*(?:표시|마크)?$",
        item,
        re.IGNORECASE,
    )
    if mark_match:
        mat_code = mark_match.group(1).upper()
        if mat_code.lower() in cleaned_reply.lower():
            return f"{cleaned_reply} 어떻게 버려?".strip()
        return f"{cleaned_reply} {mat_code} 어떻게 버려?".strip()

    # 3) 일반 조건/품목 되묻기 ("창문 뽁뽁이" 등): 품목 + 보충 조건 결합
    target_item = item or prev_user_q
    if target_item:
        return f"{target_item} ({cleaned_reply}) 어떻게 버려?".strip()
    return reply


def set_session_custom_rules(
    session_id: str,
    rules: list[str],
    space_name: str | None = None,
    user_id: int | None = None,
) -> SessionRecord:
    record = _get_or_create_record(session_id.strip())
    if user_id is not None and record.user_id is None:
        record.user_id = user_id
    record.custom_rules = list(rules)
    record.custom_space_name = (space_name or "").strip() or None
    _save_record(record)
    return record


def clear_session_custom_rules(session_id: str) -> bool:
    record = get_session_record(session_id)
    if record is None:
        return False
    had_rules = bool(record.custom_rules or record.custom_space_name)
    record.custom_rules = []
    record.custom_space_name = None
    _save_record(record)
    return had_rules


def resolve_turn_context(request: ChatRequest) -> tuple[str, str, str, str, list[str]]:
    """요청의 session_id / history를 바탕으로 (query, region, facility, custom_space_name, custom_rules)를 결정합니다."""
    session_id = (request.session_id or "").strip() or None
    record = get_session_record(session_id) if session_id else None

    effective_region = (
        request.region if request.region is not None else (record.region if record else None)
    )
    effective_facility = (
        request.facility
        if request.facility is not None
        else (record.facility if record else None)
    )
    effective_space_name = (
        request.custom_space_name
        if request.custom_space_name is not None
        else (record.custom_space_name if record else None)
    )
    effective_custom_rules = (
        list(request.custom_rules)
        if request.custom_rules
        else (list(record.custom_rules) if record else [])
    )

    turns: list[ChatTurn] = (
        list(request.history) if request.history else (list(record.turns) if record else [])
    )
    last_user = next((t for t in reversed(turns) if t.role == "user"), None)
    last_assistant = next((t for t in reversed(turns) if t.role == "assistant"), None)

    effective_query = _merge_clarification_query(request.query, last_user, last_assistant)
    return (
        effective_query,
        (effective_region or ""),
        (effective_facility or ""),
        (effective_space_name or ""),
        effective_custom_rules,
    )


def record_session_turn(
    session_id: str | None,
    raw_query: str,
    region: str | None,
    facility: str | None,
    answer: FinalAnswer,
    custom_space_name: str | None = None,
    custom_rules: list[str] | None = None,
    user_id: int | None = None,
) -> None:
    sid = (session_id or "").strip()
    if not sid:
        return
    record = _get_or_create_record(sid)
    if user_id is not None and record.user_id is None:
        record.user_id = user_id
    if region:
        record.region = None if region == "전국" else region
    if facility:
        record.facility = None if facility == "공통" else facility
    if custom_space_name:
        record.custom_space_name = custom_space_name
    if custom_rules:
        record.custom_rules = list(custom_rules)

    if not record.title and raw_query.strip():
        record.title = _default_session_title(raw_query)

    summary_text = (
        " ".join(answer.steps[:2]) if answer.steps else " ".join(answer.warnings[:1])
    )
    record.turns.append(ChatTurn(role="user", content=raw_query.strip()))
    record.turns.append(
        ChatTurn(
            role="assistant",
            content=summary_text or answer.disposal_category,
            item=answer.item,
            disposal_category=answer.disposal_category,
        )
    )
    if len(record.turns) > MAX_TURNS_PER_SESSION:
        record.turns = record.turns[-MAX_TURNS_PER_SESSION:]
    _save_record(record)
