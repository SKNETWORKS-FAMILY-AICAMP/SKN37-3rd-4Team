from __future__ import annotations

import re

from configs.settings import settings
from src.graph.state import AgentState
from src.schemas.query import ParsedQuery
from src.utils.llm_factory import get_async_openai_client, load_prompts


def _quick_heuristic_parse(state: AgentState) -> ParsedQuery | None:
    """단순 질의일 때 LLM 호출 없이 빠르게 ParsedQuery를 구성"""
    query = (state.get("user_query") or "").strip()
    if not query or len(query) > 80:
        return None

    # 복합 조건이나 비교/예외 질문은 LLM 파싱으로 넘김
    if any(tok in query for tok in ("또는", "나누", "분리", "어디에", "어떻게", "버리나요", "버려")):
        tokens = [t for t in re.findall(r"[가-힣A-Za-z0-9]+", query) if len(t) > 1]
        keywords = tokens[:5]
        return ParsedQuery(
            item=tokens[0] if tokens else query[:20],
            material="",
            condition="",
            search_keywords=keywords,
            region=state.get("user_region") or "",
            facility=state.get("user_facility") or "",
        )
    return None


async def parse_query_node(state: AgentState) -> dict:
    use_fast_parse = bool(getattr(settings, "use_fast_parse", True))
    parsed: ParsedQuery | None = _quick_heuristic_parse(state) if use_fast_parse else None

    if parsed is None:
        client = get_async_openai_client()
        prompts = load_prompts()

        user_input = (
            f"질문: {state['user_query']}\n"
            f"사용자 지정 지역: {state.get('user_region') or '없음'}\n"
            f"사용자 지정 시설: {state.get('user_facility') or '없음'}"
        )

        model_name = getattr(settings, "finetuned_parser_model", settings.base_llm_model)
        completion = await client.beta.chat.completions.parse(
            model=model_name,
            messages=[
                {"role": "system", "content": prompts.get("parse_prompt", "")},
                {"role": "user", "content": user_input},
            ],
            response_format=ParsedQuery,
        )
        parsed = completion.choices[0].message.parsed

    if state.get("user_region"):
        parsed.region = state["user_region"]
    if state.get("user_facility"):
        parsed.facility = state["user_facility"]

    search_terms = " ".join(
        [
            getattr(parsed, "item", "") or "",
            getattr(parsed, "material", "") or "",
            getattr(parsed, "condition", "") or "",
            *(getattr(parsed, "search_keywords", None) or []),
        ]
    ).strip()

    return {
        "parsed_query": parsed,
        "search_query": search_terms or state["user_query"],
    }