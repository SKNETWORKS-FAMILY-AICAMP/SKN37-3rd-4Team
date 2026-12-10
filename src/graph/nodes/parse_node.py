from __future__ import annotations

import re

from configs.settings import settings
from src.graph.state import AgentState
from src.schemas.query import ParsedQuery
from src.utils.llm_factory import get_async_openai_client, load_prompts


_STOPWORD_TOKENS = {
    "가정에서",
    "집에서",
    "사무실",
    "탕비실",
    "식당에서",
    "업소에서",
    "영업장에서",
    "나온",
    "남은",
    "먹고",
    "내용물",
    "집수리하고",
    "집수리",
    "어떻게",
    "어디에",
    "어디로",
    "무슨",
    "어떤",
    "버려",
    "버려요",
    "버리나요",
    "버려야",
    "버리는",
    "넣어야",
    "넣어도",
    "해도",
    "되나요",
    "알려줘",
    "알려주세요",
    "또는",
    "그리고",
}

_COMPLEX_QUERY_CUES = (
    "또는",
    "나누",
    "분리",
    "이랑",
    "하고",
    "및",
    ",",
    "가정에서",
    "집수리",
    "영업",
    "업소",
    "식당",
    "횟집",
    "카페",
    "가격",
)


def _extract_content_tokens(query: str) -> list[str]:
    raw_tokens = [t for t in re.findall(r"[가-힣A-Za-z0-9]+", query) if len(t) > 1]
    cleaned: list[str] = []
    for tok in raw_tokens:
        if tok in _STOPWORD_TOKENS:
            continue
        stripped = re.sub(r"(에서|이랑|으로|에는|에도|을|를|은|는|랑)$", "", tok)
        candidate = stripped if len(stripped) > 1 else tok
        if candidate not in _STOPWORD_TOKENS and candidate not in cleaned:
            cleaned.append(candidate)
    return cleaned


def _quick_heuristic_parse(state: AgentState) -> ParsedQuery | None:
    """단순 단일 품목 질의일 때만 LLM 호출 없이 빠르게 ParsedQuery를 구성"""
    query = (state.get("user_query") or "").strip()
    if not query or len(query) > 45:
        return None

    # 복수 품목·조건·수식어·가격 복합 질의는 LLM 파서로 전달
    if any(cue in query for cue in _COMPLEX_QUERY_CUES) or re.search(r"[가-힣0-9]랑\s", query):
        return None

    if any(tok in query for tok in ("어디에", "어떻게", "버리나요", "버려요", "버려")):
        tokens = _extract_content_tokens(query)
        if not tokens:
            return None
        return ParsedQuery(
            item=tokens[0],
            material="",
            condition="",
            search_keywords=tokens[:8],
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

    _placeholder_vals = {
        "없음",
        "언급 없음",
        "언급없음",
        "미상",
        "알수없음",
        "정보 없음",
        "정보없음",
        "판단 불가",
        "판단불가",
        "미지정",
        "해당없음",
        "해당 없음",
        "불명",
        "알 수 없음",
        "none",
        "null",
    }
    for attr in ("item", "material", "condition", "region", "facility"):
        raw_val = (getattr(parsed, attr, "") or "").strip()
        if raw_val.lower() in _placeholder_vals:
            setattr(parsed, attr, "")

    cleaned_kws: list[str] = []
    for kw in getattr(parsed, "search_keywords", None) or []:
        cleaned_kw = str(kw).strip()
        if cleaned_kw and cleaned_kw.lower() not in _placeholder_vals:
            cleaned_kws.append(cleaned_kw)
    parsed.search_keywords = cleaned_kws

    if state.get("user_region"):
        parsed.region = state["user_region"]
    if state.get("user_facility"):
        parsed.facility = state["user_facility"]

    raw_terms = [
        getattr(parsed, "item", "") or "",
        getattr(parsed, "material", "") or "",
        getattr(parsed, "condition", "") or "",
        *(getattr(parsed, "search_keywords", None) or []),
    ]
    ordered_terms: list[str] = []
    for term in raw_terms:
        cleaned = str(term).strip()
        if cleaned and cleaned not in ordered_terms:
            ordered_terms.append(cleaned)

    # 파싱 과정에서 핵심 단어가 빠지지 않도록 원문 핵심 명사 보강
    joined_so_far = " ".join(ordered_terms)
    for tok in _extract_content_tokens(state.get("user_query", "")):
        if tok not in joined_so_far and tok not in ordered_terms:
            ordered_terms.append(tok)

    search_terms = " ".join(ordered_terms).strip()

    return {
        "parsed_query": parsed,
        "search_query": search_terms or state["user_query"],
    }