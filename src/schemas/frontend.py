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
    matched_options: list[dict[str, Any]] = Field(default_factory=list)


class CustomRulesRequest(BaseModel):
    space_name: str | None = Field(default=None, description="공간명 (예: OO아파트 101동, 우리 매장)")
    rules: list[str] = Field(default_factory=list, description="규칙 문장 리스트")
    raw_text: str | None = Field(default=None, description="줄바꿈으로 구분된 공지 원문 (rules 대신 입력 가능)")

    @model_validator(mode="after")
    def build_normalized_rules(self) -> CustomRulesRequest:
        merged: list[str] = []
        candidates = list(self.rules)
        if self.raw_text:
            candidates.extend(self.raw_text.splitlines())
        for item in candidates:
            cleaned = str(item or "").strip().lstrip("-*• ").strip()
            if cleaned and cleaned not in merged:
                merged.append(cleaned[:500])
            if len(merged) >= 20:
                break
        if not merged:
            raise ValueError("rules 또는 raw_text에 최소 1개 이상의 규칙을 입력해야 합니다.")
        self.rules = merged
        if self.space_name is not None:
            self.space_name = self.space_name.strip() or None
        return self


class CustomRulesResponse(BaseModel):
    session_id: str
    space_name: str | None = None
    rules: list[str] = Field(default_factory=list)
    rule_count: int = 0


class SessionHistoryResponse(BaseModel):
    session_id: str
    title: str | None = None
    region: str | None = None
    facility: str | None = None
    custom_space_name: str | None = None
    custom_rules: list[str] = Field(default_factory=list)
    turns: list[ChatTurn] = Field(default_factory=list)
    updated_at: str | None = None


class SessionUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class SessionSummaryItem(BaseModel):
    session_id: str
    title: str
    region: str | None = None
    facility: str | None = None
    custom_space_name: str | None = None
    turn_count: int = 0
    last_message_preview: str = ""
    updated_at: str = ""


class SessionListResponse(BaseModel):
    total: int = 0
    items: list[SessionSummaryItem] = Field(default_factory=list)


class ChatHistoryItemResponse(BaseModel):
    id: int
    session_id: str | None = None
    query: str
    region: str | None = None
    facility: str | None = None
    item: str = ""
    disposal_category: str = ""
    is_fallback: bool = False
    citation_count: int = 0
    elapsed_ms: float = 0.0
    channel: Literal["chat", "stream", "vision"] = "chat"
    answer: dict[str, Any] | None = None
    created_at: str = ""


class ChatHistoryListResponse(BaseModel):
    total: int = 0
    items: list[ChatHistoryItemResponse] = Field(default_factory=list)


class NeighborhoodMetaResponse(BaseModel):
    province: str
    district: str
    total: int = 0
    neighborhoods: list[str] = Field(default_factory=list)


class ScheduleCategoryItem(BaseModel):
    prefix: str
    label: str
    days: str | None = None
    time: str | None = None
    next: str | None = None
    next_date: str | None = None
    today: bool = False
    active_now: bool = False
    known: bool = False


class RegionScheduleResponse(BaseModel):
    province: str = ""
    district: str = ""
    neighborhood: str = ""
    region: str = ""
    date_label: str = ""
    any_known: bool = False
    needs_neighborhood: bool = False
    categories: list[ScheduleCategoryItem] = Field(default_factory=list)
    non_collection_days: list[str] = Field(default_factory=list)
    departments: list[str] = Field(default_factory=list)
    source: str = ""


class CatalogItemEntry(BaseModel):
    item: str
    category: str
    category_path: str = ""
    disposal_method: str = ""
    notice: str = ""
    source_url: str = ""
    source: str = ""


class ItemCatalogResponse(BaseModel):
    categories: list[str] = Field(default_factory=list)
    total_matches: int = 0
    items: list[CatalogItemEntry] = Field(default_factory=list)


class RecycleMarkEntry(BaseModel):
    group: str
    name: str
    sample_items: str
    method: str
    warnings: str


class RecycleMarksResponse(BaseModel):
    groups: list[str] = Field(default_factory=list)
    total: int = 0
    marks: list[RecycleMarkEntry] = Field(default_factory=list)


class FaqEntry(BaseModel):
    question: str
    answer: str
    source: str


class FaqListResponse(BaseModel):
    total: int = 0
    faqs: list[FaqEntry] = Field(default_factory=list)


class EvaluationSummaryResponse(BaseModel):
    passed: int = 0
    total: int = 0
    sample_seconds: float = 0.0
    cases: list[dict[str, Any]] = Field(default_factory=list)


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, dict[str, Any]] = Field(default_factory=dict)


class FeedbackRequest(BaseModel):
    session_id: str | None = None
    query: str = Field(..., min_length=1)
    answer_summary: str = Field(default="")
    rating: Literal["helpful", "unhelpful"]
    comment: str | None = None
    region: str | None = None
    is_fallback: bool = False

    @model_validator(mode="after")
    def validate_non_blank_query(self) -> FeedbackRequest:
        if not self.query.strip():
            raise ValueError("query는 공백일 수 없습니다.")
        self.query = self.query.strip()
        return self


class FeedbackResponse(BaseModel):
    id: int
    session_id: str | None = None
    query: str
    rating: Literal["helpful", "unhelpful"]
    comment: str | None = None
    created_at: str


class FeedbackDetailEntry(BaseModel):
    id: int
    session_id: str | None = None
    query: str
    answer_summary: str = ""
    rating: Literal["helpful", "unhelpful"]
    comment: str | None = None
    region: str | None = None
    is_fallback: bool = False
    created_at: str


class FeedbackListResponse(BaseModel):
    total: int = 0
    items: list[FeedbackDetailEntry] = Field(default_factory=list)


class AdminMetricsResponse(BaseModel):
    total_sessions: int = 0
    total_queries: int = 0
    fallback_count: int = 0
    fallback_rate: float = 0.0
    avg_elapsed_ms: float = 0.0
    helpful_count: int = 0
    unhelpful_count: int = 0
    helpful_rate: float = 0.0
    total_est_cost_usd: float = 0.0
    total_est_cost_krw: float = 0.0
    top_regions: list[dict[str, Any]] = Field(default_factory=list)
    recent_queries: list[dict[str, Any]] = Field(default_factory=list)
    session_logs: list[dict[str, Any]] = Field(default_factory=list)
    recent_unhelpful: list[FeedbackDetailEntry] = Field(default_factory=list)


class VisionDetectedItemResponse(BaseModel):
    name: str
    material_mark: str | None = None
    packaging_form: str | None = None
    contaminated: bool = False
    bulky_spec: str | None = None


class VisionAnalyzeResponse(BaseModel):
    is_waste_related: bool = True
    summary: str = ""
    items: list[VisionDetectedItemResponse] = Field(default_factory=list)
    suggested_query: str = ""
    clarification: str | None = None
    image_meta: dict[str, Any] = Field(default_factory=dict)


class CollectionPointCreateRequest(BaseModel):
    category: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    address: str = Field(default="", max_length=300)
    sido: str = Field(default="", max_length=64)
    sigungu: str = Field(default="", max_length=64)
    dong: str | None = Field(default=None, max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    operating_hours: str | None = Field(default=None, max_length=128)
    phone: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=1000)


class CollectionPointItem(BaseModel):
    id: int | None = None
    category: str
    name: str
    address: str = ""
    sido: str = ""
    sigungu: str = ""
    dong: str | None = None
    lat: float | None = None
    lng: float | None = None
    distance_m: int | None = None
    operating_hours: str | None = None
    phone: str | None = None
    source: str = "public_csv"
    note: str | None = None
    map_url: str = ""


class CollectionPointImportResponse(BaseModel):
    imported_count: int = 0
    skipped_count: int = 0
    category_counts: dict[str, int] = Field(default_factory=dict)


class NearbyCollectionPointsResponse(BaseModel):
    total: int = 0
    items: list[CollectionPointItem] = Field(default_factory=list)
    resolved_coords: dict[str, float] | None = None
    resolved_region: str | None = None
    external_api_enabled: bool = False
    sources_used: list[str] = Field(default_factory=list)
    guidance: list[str] = Field(default_factory=list)
    map_search_url: str = ""


class ReverseGeocodeResponse(BaseModel):
    matched: bool = False
    province: str = ""
    district: str = ""
    neighborhood: str = ""
    source: str = "none"
    distance_m: int | None = None
    message: str = ""
