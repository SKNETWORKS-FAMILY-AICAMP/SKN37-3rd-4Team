from __future__ import annotations

from src.graph.state import AgentState
from src.services.price_lookup import (
    format_price_result_as_final_answer,
    lookup_price,
)


async def price_lookup_node(state: AgentState) -> dict:
    """종량제봉투·납부필증 가격 질의를 정제된 CSV에서 구조화 조회해 FinalAnswer를 생성합니다."""
    result = lookup_price(
        query=state.get("user_query", ""),
        user_region=state.get("user_region"),
    )
    answer = format_price_result_as_final_answer(result)
    return {"final_answer": answer}
