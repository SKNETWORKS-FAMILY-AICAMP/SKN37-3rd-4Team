from __future__ import annotations

from pydantic import BaseModel, Field


class RetrievedChunk(BaseModel):
    doc_id: str
    title: str
    content: str
    source_type: str = Field(description="internal 또는 external")
    region: str = "전국"
    facility: str = "공통"
    score: float = Field(default=0.0, description="유사도 점수 (높을수록 관련성 높음)")


class EvidenceCheckResult(BaseModel):
    is_sufficient: bool = Field(..., description="근거가 답변하기에 충분한지 여부")
    reason: str = Field(..., description="판단 사유")
    refined_query: str | None = Field(default=None, description="재검색이 필요할 경우 보완된 검색어")