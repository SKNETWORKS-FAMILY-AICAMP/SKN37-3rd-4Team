from __future__ import annotations

from src.graph.state import AgentState
from src.rag.retriever import retrieve_guidelines


async def retrieve_docs_node(state: AgentState) -> dict:
    parsed = state.get("parsed_query")
    region = getattr(parsed, "region", "전국") if parsed else "전국"
    facility = getattr(parsed, "facility", "공통") if parsed else "공통"
    query_text = state.get("search_query") or state["user_query"]
    is_retry = state.get("retry_count", 0) > 0

    try:
        chunks = retrieve_guidelines(
            query_text=query_text,
            region=region,
            facility=facility,
            top_k=4,
            is_retry=is_retry,
        )
    except TypeError:
        chunks = retrieve_guidelines(
            query_text=query_text,
            region=region,
            facility=facility,
            top_k=4,
        )

    return {"retrieved_chunks": chunks}