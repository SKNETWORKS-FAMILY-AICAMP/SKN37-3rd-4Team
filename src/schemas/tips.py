from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


TipCategory = Literal["common", "office", "home"]


class TipCreateRequest(BaseModel):
    category: TipCategory = "common"
    title: str = Field(..., min_length=2, max_length=200)
    body: str = Field(..., min_length=5, max_length=1000)
    tag: str | None = Field(default=None, max_length=64)
    is_active: bool = True


class TipUpdateRequest(BaseModel):
    category: TipCategory | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    body: str | None = Field(default=None, min_length=5, max_length=1000)
    tag: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class TipItemResponse(BaseModel):
    id: int
    category: TipCategory = "common"
    title: str
    body: str
    tag: str | None = None
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""


class TipListResponse(BaseModel):
    total: int
    active_count: int = 0
    items: list[TipItemResponse] = Field(default_factory=list)
