from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1)
    item: str | None = None
    disposal_category: str | None = None


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, description="사용자 분리수거 질문")
    region: str | None = Field(default=None, description="지자체명 (예: 서울특별시 강남구)")
    facility: str | None = Field(default=None, description="생활 공간·시설명 (예: 공동주택_아파트, 사무실)")
    session_id: str | None = Field(default=None, description="멀티턴 맥락 유지를 위한 세션 ID")
    history: list[ChatTurn] = Field(default_factory=list, description="이전 대화 턴 목록 (선택)")
    custom_space_name: str | None = Field(default=None, description="사용자 공간명 (예: 우리 아파트, OO빌라)")
    custom_rules: list[str] = Field(default_factory=list, description="사용자 등록 건물·아파트 자체 배출 규칙")
    lang: str = Field(
        default="auto",
        description="응답 언어 (auto, ko, en, zh-CN, zh-TW, vi, th, ja, uz, ru 등)",
    )

    @field_validator("lang")
    @classmethod
    def normalize_lang(cls, value: str | None) -> str:
        from src.services.i18n_service import normalize_lang_code

        return normalize_lang_code(value)

    @field_validator("query")
    @classmethod
    def validate_non_blank_query(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("질문(query)은 공백만으로 구성될 수 없습니다.")
        return stripped

    @field_validator("region", "facility", "session_id", "custom_space_name")
    @classmethod
    def normalize_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("custom_rules")
    @classmethod
    def normalize_custom_rules(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for raw in value:
            line = str(raw or "").strip()
            if line and line not in cleaned:
                cleaned.append(line[:500])
            if len(cleaned) >= 20:
                break
        return cleaned


class ParsedQuery(BaseModel):
    item: str = Field(..., description="배출하려는 핵심 품목명")
    material: str = Field(default="미상", description="추정 재질 (플라스틱, 종이, 유리, 캔, 복합 등)")
    condition: str = Field(default="일반", description="오염, 파손, 내용물 잔존 등 상태 조건")
    region: str = Field(default="전국", description="적용 지역")
    facility: str = Field(default="공통", description="적용 내부 시설명")
    needs_mcp: bool = Field(default=False, description="배출 요일이나 수거함 위치 등 MCP 조회 필요 여부")
    search_keywords: list[str] = Field(default_factory=list, description="RAG 검색 보강 키워드")