from __future__ import annotations

import inspect

from configs.settings import settings
from src.graph.nodes.guard_node import looks_obviously_ood
from src.graph.state import AgentState
from src.rag.retriever import _matches_region_text, retrieve_guidelines
from src.rag.vector_store import aembed_query_texts
from src.schemas.retrieval import RetrievedChunk


def _supports_precomputed_embedding() -> bool:
    try:
        return "precomputed_embedding" in inspect.signature(retrieve_guidelines).parameters
    except (TypeError, ValueError):
        return False


def _call_retrieve(
    query_text: str,
    region: str,
    facility: str,
    top_k: int,
    is_retry: bool,
    precomputed_embedding: list[float] | None = None,
) -> list[RetrievedChunk]:
    kwargs: dict = {
        "query_text": query_text,
        "region": region,
        "facility": facility,
        "top_k": top_k,
        "is_retry": is_retry,
    }
    if precomputed_embedding is not None:
        kwargs["precomputed_embedding"] = precomputed_embedding
    try:
        return retrieve_guidelines(**kwargs)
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


def _filter_by_region(chunks: list[RetrievedChunk], region: str) -> list[RetrievedChunk]:
    """UI 등에서 지역 엄격 제한이 켜졌을 때 타 지자체 전용 문서를 제외합니다."""
    normalized = (region or "").strip()
    filtered: list[RetrievedChunk] = []
    for chunk in chunks:
        if chunk.source_type != "external_local_rule":
            filtered.append(chunk)
            continue
        if normalized and normalized != "전국":
            chunk_region = (chunk.region or "").strip()
            if chunk_region == normalized or _matches_region_text(chunk_region, normalized):
                filtered.append(chunk)
    return filtered


async def retrieve_docs_node(state: AgentState) -> dict:
    raw_query = (state.get("user_query") or "").strip()
    if looks_obviously_ood(raw_query):
        return {"retrieved_chunks": []}

    parsed = state.get("parsed_query")
    region = getattr(parsed, "region", "전국") if parsed else "전국"
    facility = getattr(parsed, "facility", "공통") if parsed else "공통"
    search_query = (state.get("search_query") or raw_query).strip()
    is_retry = state.get("retry_count", 0) > 0
    top_k = int(getattr(settings, "top_k_docs", 5))

    has_dual_query = bool(raw_query and raw_query != search_query)
    search_emb: list[float] | None = None
    raw_emb: list[float] | None = None

    if _supports_precomputed_embedding():
        batch_queries = [search_query, raw_query] if has_dual_query else [search_query]
        embeddings = await aembed_query_texts(batch_queries)
        search_emb = embeddings[0]
        if has_dual_query and len(embeddings) > 1:
            raw_emb = embeddings[1]

    chunks = _call_retrieve(search_query, region, facility, top_k, is_retry, search_emb)
    if has_dual_query:
        raw_chunks = _call_retrieve(raw_query, region, facility, top_k, is_retry, raw_emb)
        chunks = _merge_retrieved_chunks(chunks, raw_chunks, top_k)

    if state.get("restrict_retrieval_region"):
        chunks = _filter_by_region(chunks, region)

    return {"retrieved_chunks": chunks}