"""되묻기 노드: 재질 코드만 있고 분류가 없는 마크 질문에 되묻는 답을 만든다.

판정 로직은 src/rag/mark_table.py에 있고, 이 파일은 DB에서 마크 표를 만들고
로직을 불러 FinalAnswer로 감싸기만 한다.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from src.graph.state import AgentState
from src.rag.mark_table import build_clarify_message, build_mark_table, needs_clarify
from src.rag.vector_store import get_chroma_collection
from src.schemas.response import FinalAnswer

logger = logging.getLogger(__name__)

MARK_SOURCE_TYPE = "external_mark"      # build_mark_docs.py가 마크 문서에 붙인 값
CLARIFY_CATEGORY = "추가 정보 필요"      # 되묻기 답변의 분류 (fallback과 구분)


@lru_cache(maxsize=1)
def get_mark_table() -> dict[str, set[str]]:
    """DB의 마크 문서로 마크 표를 만든다. 앱이 켜진 뒤 처음 한 번만 만들고 재사용한다."""
    try:
        collection = get_chroma_collection()
        result = collection.get(
            where={"source_type": MARK_SOURCE_TYPE},
            include=["metadatas"],
        )
    except Exception:
        # 표를 못 만들면 되묻기만 끄고, 나머지 흐름은 그대로 돌게 한다
        logger.exception("마크 표를 만들지 못해 되묻기를 건너뜁니다")
        return {}
    return build_mark_table(result["metadatas"])


def materials_to_clarify(user_query: str) -> list[str]:
    """되물어야 할 재질 코드 목록. 비어 있으면 되묻기 안 함."""
    return needs_clarify(user_query, get_mark_table())


async def ask_clarify_node(state: AgentState) -> dict:
    """되묻는 문장을 FinalAnswer로 만들어 돌려준다."""
    materials = materials_to_clarify(state.get("user_query", ""))
    message = build_clarify_message(materials, get_mark_table())

    answer = FinalAnswer(
        item=f"{materials[0]} 표시",
        disposal_category=CLARIFY_CATEGORY,
        steps=[message],
        is_fallback=False,
    )
    return {"final_answer": answer}