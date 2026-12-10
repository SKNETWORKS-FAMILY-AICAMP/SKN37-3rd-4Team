from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass, field

from src.schemas.query import ChatRequest, ChatTurn
from src.schemas.response import FinalAnswer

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
    region: str | None = None
    facility: str | None = None
    custom_space_name: str | None = None
    custom_rules: list[str] = field(default_factory=list)
    turns: list[ChatTurn] = field(default_factory=list)


_SESSIONS: OrderedDict[str, SessionRecord] = OrderedDict()


def _get_or_create_record(session_id: str) -> SessionRecord:
    record = _SESSIONS.get(session_id)
    if record is None:
        if len(_SESSIONS) >= MAX_SESSIONS:
            _SESSIONS.popitem(last=False)
        record = SessionRecord(session_id=session_id)
        _SESSIONS[session_id] = record
    else:
        _SESSIONS.move_to_end(session_id)
    return record


def get_session_record(session_id: str) -> SessionRecord | None:
    record = _SESSIONS.get(session_id)
    if record is not None:
        _SESSIONS.move_to_end(session_id)
    return record


def delete_session_record(session_id: str) -> bool:
    return _SESSIONS.pop(session_id, None) is not None


def clear_all_sessions() -> None:
    _SESSIONS.clear()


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
    mark_match = re.match(r"^(HDPE|LDPE|OTHER|PET|PP|PS)\s*(?:표시|마크)?$", item, re.IGNORECASE)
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
) -> SessionRecord:
    record = _get_or_create_record(session_id.strip())
    record.custom_rules = list(rules)
    record.custom_space_name = (space_name or "").strip() or None
    return record


def clear_session_custom_rules(session_id: str) -> bool:
    record = _SESSIONS.get(session_id.strip())
    if record is None:
        return False
    had_rules = bool(record.custom_rules or record.custom_space_name)
    record.custom_rules = []
    record.custom_space_name = None
    return had_rules


def resolve_turn_context(request: ChatRequest) -> tuple[str, str, str, str, list[str]]:
    """요청의 session_id / history를 바탕으로 (query, region, facility, custom_space_name, custom_rules)를 결정합니다."""
    session_id = (request.session_id or "").strip() or None
    record = _SESSIONS.get(session_id) if session_id else None

    effective_region = request.region if request.region is not None else (record.region if record else None)
    effective_facility = request.facility if request.facility is not None else (record.facility if record else None)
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

    turns: list[ChatTurn] = list(request.history) if request.history else (list(record.turns) if record else [])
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
) -> None:
    sid = (session_id or "").strip()
    if not sid:
        return
    record = _get_or_create_record(sid)
    if region:
        record.region = None if region == "전국" else region
    if facility:
        record.facility = None if facility == "공통" else facility
    if custom_space_name:
        record.custom_space_name = custom_space_name
    if custom_rules:
        record.custom_rules = list(custom_rules)

    summary_text = " ".join(answer.steps[:2]) if answer.steps else " ".join(answer.warnings[:1])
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