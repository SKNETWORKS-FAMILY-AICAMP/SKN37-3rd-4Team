from __future__ import annotations

from configs.settings import settings
from src.graph.state import AgentState
from src.graph.nodes.clarify_node import materials_to_clarify
from src.services.price_lookup import is_price_query

MAX_RETRIES = getattr(settings, "max_retrieve_retries", 1)


def route_entry_intent(state: AgentState) -> str:
    query = state.get("user_query", "")
    if is_price_query(query):
        return "price_lookup"
    # 재질 코드만 있고 분류를 밝히지 않은 마크 질문은 검색 전에 되묻는다
    if materials_to_clarify(query):
        return "ask_clarify"
    return "parse_query"


def route_after_retrieve(state: AgentState) -> str:
    parsed = state.get("parsed_query")
    if parsed and (
        getattr(parsed, "needs_mcp", False)
        or getattr(parsed, "region", "전국") != "전국"
        or getattr(parsed, "facility", "공통") != "공통"
    ):
        return "mcp_tools"
    return "evidence_guard"


def route_after_guard(state: AgentState) -> str:
    check = state.get("evidence_check")
    if check and check.is_sufficient:
        return "generate"

    # 명백한 OOD 질의는 재검색 없이 즉시 fallback으로 보냄
    if check and "OOD" in (check.reason or ""):
        return "fallback"

    if state.get("retry_count", 0) <= MAX_RETRIES:
        return "retry_retrieve"
    return "fallback"