from __future__ import annotations

import re

from configs.settings import settings
from src.graph.state import AgentState
from src.schemas.retrieval import EvidenceCheckResult
from src.utils.llm_factory import build_parse_kwargs, get_async_openai_client, load_prompts

OUT_OF_DOMAIN_TOKENS = (
    "우주선",
    "화성",
    "달기지",
    "방사성",
    "핵폐기물",
    "전투기",
    "파이썬",
    "python",
    "딕셔너리",
    "코드",
    "알고리즘",
    "함수",
    "에러",
    "버그",
    "git",
    "자바스크립트",
    "javascript",
    "리액트",
    "쿠버네티스",
    "sql쿼리",
    "프로그래밍",
)

DAILY_OOD_TOKENS = (
    "맛집",
    "레스토랑",
    "카페추천",
    "메뉴추천",
    "점심추천",
    "저녁추천",
    "야식추천",
    "여행지",
    "여행코스",
    "숙소추천",
    "호텔예약",
    "날씨",
    "일기예보",
    "주식",
    "주가",
    "비트코인",
    "코인시세",
    "환율",
    "로또",
    "운세",
    "사주",
    "영화추천",
    "드라마추천",
    "유튜브추천",
    "게임추천",
    "영어번역",
    "번역해",
    "자기소개서",
    "자소서",
    "이력서",
    "연애상담",
    "다이어트식단",
    "운동루틴",
    "노래추천",
    "웹툰추천",
)

_DISPOSAL_INTENT_CUES = (
    "버려",
    "버리",
    "배출",
    "분리",
    "재활용",
    "종량제",
    "음식물",
    "쓰레기",
    "폐기물",
    "수거",
    "수수료",
    "스티커",
    "마대",
    "마크",
    "플라스틱",
    "비닐",
    "페트",
    "유리",
    "캔",
    "종이",
)


def looks_obviously_ood(query: str) -> bool:
    normalized = re.sub(r"\s+", "", query or "").lower()
    if any(tok.lower() in normalized for tok in OUT_OF_DOMAIN_TOKENS):
        return True
    if any(tok.lower() in normalized for tok in DAILY_OOD_TOKENS):
        return not any(cue in normalized for cue in _DISPOSAL_INTENT_CUES)
    return False


_looks_obviously_ood = looks_obviously_ood


async def evidence_guard_node(state: AgentState) -> dict:
    chunks = state.get("retrieved_chunks", [])
    retry_count = state.get("retry_count", 0)
    parsed = state.get("parsed_query")
    item_hint = parsed.item if parsed and getattr(parsed, "item", None) else state["user_query"]
    custom_rules = state.get("custom_rules") or []
    custom_space_name = (state.get("custom_space_name") or "").strip()

    min_score = getattr(settings, "min_relevance_score", 0.30)
    fast_pass_score = getattr(settings, "fast_guard_pass_score", 0.60)

    if _looks_obviously_ood(state["user_query"]):
        return {
            "retry_count": retry_count + 1,
            "evidence_check": EvidenceCheckResult(
                is_sufficient=False,
                reason="국내 생활·재활용 폐기물 분리배출 범위 밖(OOD)의 질의로 판단됩니다.",
                refined_query=None,
            ),
        }

    if (not chunks or chunks[0].score < min_score) and not custom_rules:
        return {
            "retry_count": retry_count + 1,
            "evidence_check": EvidenceCheckResult(
                is_sufficient=False,
                reason=f"최고 검색 유사도({chunks[0].score if chunks else 0.0:.4f})가 기준치({min_score}) 미만입니다.",
                refined_query=item_hint,
            ),
        }

    if bool(getattr(settings, "use_fast_guard", True)) and chunks and chunks[0].score >= fast_pass_score:
        return {
            "evidence_check": EvidenceCheckResult(
                is_sufficient=True,
                reason="검색 유사도가 충분하여 근거가 확보된 것으로 판정했습니다.",
                refined_query=None,
            )
        }

    client = get_async_openai_client()
    prompts = load_prompts()
    context_parts = [
        f"[{c.doc_id}] ({c.source_type}, region={c.region}) {c.content[:250]}" for c in chunks
    ]
    if custom_rules:
        space_label = custom_space_name or "사용자 지정 공간"
        rules_text = "\n".join(f"- {r}" for r in custom_rules)
        context_parts.append(
            f"[USER_CUSTOM_RULE] (user_custom_rule, space={space_label})\n{rules_text}"
        )
    context_text = "\n\n".join(context_parts)

    completion = await client.beta.chat.completions.parse(
        model=settings.base_llm_model,
        messages=[
            {"role": "system", "content": prompts["guard_prompt"]},
            {
                "role": "user",
                "content": (
                    f"사용자 질문: {state['user_query']}\n"
                    f"추출 품목/조건: {item_hint}\n\n"
                    f"[검색된 Context]\n{context_text}"
                ),
            },
        ],
        response_format=EvidenceCheckResult,
        **build_parse_kwargs(settings.base_llm_model),
    )
    check: EvidenceCheckResult = completion.choices[0].message.parsed

    updates: dict = {"evidence_check": check}
    if not check.is_sufficient:
        updates["retry_count"] = retry_count + 1
        if check.refined_query:
            updates["search_query"] = check.refined_query
    return updates