from __future__ import annotations

from pydantic import BaseModel, Field


class Citation(BaseModel):
    doc_id: str
    title: str
    source_type: str


class FinalAnswer(BaseModel):
    item: str = Field(
        ...,
        description=(
            "안내 대상 핵심 품목명만 간결하게 작성 "
            "(예: '배달 플라스틱 용기, 일회용컵', '보조배터리, 폐건전지'). 설명 문장은 금지"
        ),
    )
    disposal_category: str = Field(
        ...,
        description="배출 분류 (예: 플라스틱류, 일반쓰레기(종량제), 전용수거함, 확인불가)",
    )
    steps: list[str] = Field(
        default_factory=list,
        description="단계별 분리배출 방법",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="오염/라벨/파손 등 주의사항",
    )
    local_or_facility_note: str | None = Field(
        default=None,
        description="지자체 배출 요일 또는 사내 수거함 안내",
    )
    citations: list[Citation] = Field(
        default_factory=list,
        description="근거 문서 출처 목록",
    )
    is_fallback: bool = Field(
        default=False,
        description="근거 부족으로 인한 안전 폴백 응답 여부",
    )