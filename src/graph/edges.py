from __future__ import annotations

from configs.settings import settings
from src.graph.state import AgentState
from src.graph.nodes.clarify_node import materials_to_clarify
from src.services.price_lookup import is_hybrid_disposal_and_price_query, is_price_query

MAX_RETRIES = getattr(settings, "max_retrieve_retries", 1)


_EMPTY_CONTEXT_VALUES = {"", "전국", "공통", "없음", "미지정", "해당없음", "해당 없음", "none", "null"}


def _has_specific_context(value: str | None) -> bool:
    cleaned = (value or "").strip()
    return cleaned.lower() not in _EMPTY_CONTEXT_VALUES


def route_entry_intent(state: AgentState) -> str:
    query = state.get("user_query", "")
    if is_price_query(query) and not is_hybrid_disposal_and_price_query(query):
        return "price_lookup"
    # 재질 코드만 있고 분류를 밝히지 않은 마크 질문은 검색 전에 되묻는다
    if materials_to_clarify(query):
        return "ask_clarify"
    return "parse_query"


def route_after_retrieve(state: AgentState) -> str:
    parsed = state.get("parsed_query")
    if parsed and (
        _has_specific_context(getattr(parsed, "region", ""))
        or _has_specific_context(getattr(parsed, "facility", ""))
    ):
        return "mcp_tools"
    return "evidence_guard"


def route_after_guard(state: AgentState) -> str:
    check = state.get("evidence_check")
    if check and check.is_sufficient:
        return "generate"

    # 명백한 OOD 질의는 재검색 없이 즉시 fallback으로 보냄
    if check:
        reason = check.reason or ""
        if "OOD" in reason or (
            any(tok in reason for tok in ("범위 밖", "무관", "관련 없는"))
            and not check.refined_query
        ):
            return "fallback"

    if state.get("retry_count", 0) <= MAX_RETRIES:
        return "retry_retrieve"
    return "fallback"