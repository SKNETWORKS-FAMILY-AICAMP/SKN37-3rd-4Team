from __future__ import annotations

from typing import Any, TypedDict

from src.schemas.query import ParsedQuery
from src.schemas.response import FinalAnswer
from src.schemas.retrieval import EvidenceCheckResult, RetrievedChunk


class AgentState(TypedDict, total=False):
    user_query: str
    user_region: str
    user_facility: str
    custom_space_name: str
    custom_rules: list[str]
    restrict_retrieval_region: bool
    search_query: str
    parsed_query: ParsedQuery
    retrieved_chunks: list[RetrievedChunk]
    mcp_results: list[dict[str, Any]]
    evidence_check: EvidenceCheckResult
    retry_count: int
    final_answer: FinalAnswer