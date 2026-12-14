from __future__ import annotations

import re

from configs.settings import settings
from src.graph.nodes.guard_node import looks_obviously_ood
from src.graph.state import AgentState
from src.schemas.query import ParsedQuery
from src.utils.llm_factory import build_parse_kwargs, get_async_openai_client, load_prompts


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
    "분리해서",
    "분리해야",
    "분리해",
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

_MATERIAL_CODE_RE = re.compile(
    r"(?<![A-Za-z0-9])(HDPE|LDPE|OTHER|PET|PP|PS)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_SCHEDULE_WASTE_CATEGORIES = (
    "음식물쓰레기",
    "음식물",
    "재활용품",
    "재활용",
    "일반쓰레기",
    "생활쓰레기",
    "종량제봉투",
    "대형폐기물",
)
_SIMPLE_DISPOSAL_CUES = (
    "어디에",
    "어떻게",
    "버리나요",
    "버려요",
    "버려",
    "버리는법",
    "버리는 법",
    "분리수거",
    "분리배출",
    "배출방법",
    "배출 방법",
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
    """단순 단일 품목·재질 마크·지역 배출요일 질의일 때 LLM 호출 없이 빠르게 ParsedQuery를 구성"""
    query = (state.get("user_query") or "").strip()
    if not query or len(query) > 45:
        return None

    user_region = (state.get("user_region") or "").strip()
    user_facility = (state.get("user_facility") or "").strip()

    # 지역 배출 요일/시간 단일 질의에서는 "요일이랑 시간"을 복수 품목으로 오해하지 않도록 정규화
    is_schedule_query = bool(
        user_region
        and any(k in query for k in ("요일", "시간", "배출일", "언제"))
        and any(w in query for w in _SCHEDULE_WASTE_CATEGORIES)
    )
    cue_check_text = (
        re.sub(r"요일\s*(?:이랑|과|및)\s*시간|시간\s*(?:이랑|과|및)\s*요일", "요일 시간", query)
        if is_schedule_query
        else query
    )

    # 복수 품목·조건·수식어·가격 복합 질의는 LLM 파서로 전달
    if any(cue in cue_check_text for cue in _COMPLEX_QUERY_CUES) or re.search(
        r"[가-힣0-9]랑\s", cue_check_text
    ):
        return None

    tokens = _extract_content_tokens(cue_check_text)

    mat_match = _MATERIAL_CODE_RE.search(query)
    if mat_match and any(k in query for k in ("표시", "마크", "기호", "재질", "뭐야", "버려")):
        mat_code = mat_match.group(1).upper()
        has_mark_cue = any(k in query for k in ("표시", "마크", "기호"))
        item_label = f"{mat_code} 마크" if has_mark_cue else mat_code
        kws = [mat_code, *[t for t in tokens if t.upper() != mat_code]]
        return ParsedQuery(
            item=item_label,
            material=mat_code,
            condition="",
            search_keywords=kws[:8],
            region=user_region,
            facility=user_facility,
        )

    if is_schedule_query:
        matched_cat = next((w for w in _SCHEDULE_WASTE_CATEGORIES if w in query), "생활쓰레기")
        kws = [matched_cat, "배출", "요일", "시간"]
        for tok in tokens:
            if tok not in kws and tok not in user_region:
                kws.append(tok)
        return ParsedQuery(
            item=matched_cat,
            material="",
            condition="",
            search_keywords=kws[:8],
            region=user_region,
            facility=user_facility,
        )

    if any(tok in query for tok in _SIMPLE_DISPOSAL_CUES):
        if not tokens:
            return None
        return ParsedQuery(
            item=tokens[0],
            material="",
            condition="",
            search_keywords=tokens[:8],
            region=user_region,
            facility=user_facility,
        )
    return None


async def parse_query_node(state: AgentState) -> dict:
    if looks_obviously_ood(state["user_query"]):
        return {
            "parsed_query": ParsedQuery(
                item="문의하신 대상",
                material="",
                condition="",
                search_keywords=[],
                region="전국",
                facility="공통",
                needs_mcp=False,
            ),
            "search_query": "",
        }

    use_fast_parse = bool(getattr(settings, "use_fast_parse", True))
    parsed: ParsedQuery | None = state.get("parsed_query") or (
        _quick_heuristic_parse(state) if use_fast_parse else None
    )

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
            **build_parse_kwargs(model_name),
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
    _search_noise_terms = {"기타", "일반", "없음", "미상", "불명"}
    ordered_terms: list[str] = []
    for term in raw_terms:
        cleaned = str(term).strip()
        if cleaned and cleaned not in _search_noise_terms and cleaned not in ordered_terms:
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