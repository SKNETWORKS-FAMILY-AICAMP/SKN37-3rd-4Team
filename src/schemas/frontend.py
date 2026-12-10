from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from src.schemas.query import ChatTurn


class RegionMetaResponse(BaseModel):
    domain: str
    total_sido: int
    total_regions: int
    sido_map: dict[str, list[str]] = Field(default_factory=dict)
    regions: list[str] = Field(default_factory=list)


class FacilityInfo(BaseModel):
    name: str
    zones: list[str] = Field(default_factory=list)
    has_collection_point: bool = False
    sample_items: list[str] = Field(default_factory=list)


class FacilityMetaResponse(BaseModel):
    total_facilities: int
    facility_names: list[str] = Field(default_factory=list)
    facilities: list[FacilityInfo] = Field(default_factory=list)


class SampleQueryItem(BaseModel):
    category: str
    label: str
    query: str
    region: str | None = None
    facility: str | None = None


class FrontendOptionsResponse(BaseModel):
    price_domains: list[str] = Field(default_factory=list)
    facilities: list[str] = Field(default_factory=list)
    region_counts: dict[str, int] = Field(default_factory=dict)
    sample_queries: list[SampleQueryItem] = Field(default_factory=list)


class PriceLookupRequest(BaseModel):
    query: str = Field(default="", description="자연어 또는 품목·규격 키워드")
    region: str | None = Field(default=None, description="시·도 및 시·군·구 (예: 서울특별시 관악구)")
    domain: Literal["auto", "종량제봉투", "납부필증", "대형폐기물"] = Field(
        default="auto",
        description="조회 대상 도메인 (auto 시 질의/필드 기반 자동 판별)",
    )
    item: str | None = Field(default=None, description="대형폐기물 품목명 또는 종량제/납부필증 구분")
    capacity: str | None = Field(default=None, description="용량 (예: 20L, 50ℓ)")
    conditions: dict[str, str] = Field(default_factory=dict, description="세부 조건 키-값 매핑")

    @model_validator(mode="after")
    def validate_query_or_filters(self) -> PriceLookupRequest:
        has_any = any(
            [
                self.query.strip(),
                (self.item or "").strip(),
                (self.capacity or "").strip(),
                any(str(v).strip() for v in self.conditions.values()),
            ]
        )
        if not has_any:
            raise ValueError("query, item, capacity, conditions 중 최소 하나는 입력해야 합니다.")
        return self


class PriceLookupResponse(BaseModel):
    status: Literal[
        "found",
        "needs_clarification",
        "unavailable_excluded",
        "capacity_not_positive",
        "not_found",
    ]
    domain: Literal["종량제봉투", "납부필증", "대형폐기물"]
    message: str
    region: str | None = None
    conditions: dict[str, str] = Field(default_factory=dict)
    requested_capacity: str | None = None
    prices: dict[str, int] = Field(default_factory=dict)
    data_date: str | None = None
    provider_name: str | None = None
    provider_code: str | None = None
    department_name: str | None = None
    department_phone: str | None = None
    trust_status: str | None = None
    source_row_number: int | None = None
    available_options: list[dict[str, Any]] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)


class PriceFiltersResponse(BaseModel):
    domain: Literal["종량제봉투", "납부필증", "대형폐기물"]
    region: str | None = None
    total_candidates: int = 0
    filters: dict[str, list[str]] = Field(default_factory=dict)
    available_capacities: list[str] = Field(default_factory=list)
    items: list[str] = Field(default_factory=list)


class SessionHistoryResponse(BaseModel):
    session_id: str
    region: str | None = None
    facility: str | None = None
    turns: list[ChatTurn] = Field(default_factory=list)
