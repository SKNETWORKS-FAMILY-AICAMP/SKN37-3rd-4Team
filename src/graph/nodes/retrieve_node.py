from __future__ import annotations

from configs.settings import settings
from src.graph.state import AgentState
from src.rag.retriever import retrieve_guidelines
from src.schemas.retrieval import RetrievedChunk


def _call_retrieve(
    query_text: str,
    region: str,
    facility: str,
    top_k: int,
    is_retry: bool,
) -> list[RetrievedChunk]:
    try:
        return retrieve_guidelines(
            query_text=query_text,
            region=region,
            facility=facility,
            top_k=top_k,
            is_retry=is_retry,
        )
    except TypeError:
        return retrieve_guidelines(
            query_text=query_text,
            region=region,
            facility=facility,
            top_k=top_k,
        )


def _merge_retrieved_chunks(
    primary: list[RetrievedChunk],
    secondary: list[RetrievedChunk],
    top_k: int,
) -> list[RetrievedChunk]:
    """search_query 결과와 원문 user_query 결과를 doc_id 기준 최고 점수로 병합합니다."""
    by_id: dict[str, RetrievedChunk] = {}
    for chunk in [*primary, *secondary]:
        prev = by_id.get(chunk.doc_id)
        if prev is None or chunk.score > prev.score:
            by_id[chunk.doc_id] = chunk
    merged = sorted(by_id.values(), key=lambda c: c.score, reverse=True)
    return merged[:top_k]


async def retrieve_docs_node(state: AgentState) -> dict:
    parsed = state.get("parsed_query")
    region = getattr(parsed, "region", "전국") if parsed else "전국"
    facility = getattr(parsed, "facility", "공통") if parsed else "공통"
    raw_query = (state.get("user_query") or "").strip()
    search_query = (state.get("search_query") or raw_query).strip()
    is_retry = state.get("retry_count", 0) > 0
    top_k = int(getattr(settings, "top_k_docs", 5))

    chunks = _call_retrieve(search_query, region, facility, top_k, is_retry)
    if raw_query and raw_query != search_query:
        raw_chunks = _call_retrieve(raw_query, region, facility, top_k, is_retry)
        chunks = _merge_retrieved_chunks(chunks, raw_chunks, top_k)

    return {"retrieved_chunks": chunks}