from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


InquiryCategory = Literal["bug", "feature", "space", "account", "other"]
InquiryStatus = Literal["open", "in_progress", "resolved"]


class InquiryCreateRequest(BaseModel):
    category: InquiryCategory = "other"
    title: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=5, max_length=4000)
    contact_email: str | None = Field(default=None, max_length=256)
    app_version: str | None = Field(default=None, max_length=32)
    device_info: str | None = Field(default=None, max_length=128)


class InquiryAdminUpdateRequest(BaseModel):
    status: InquiryStatus | None = None
    admin_reply: str | None = Field(default=None, max_length=4000)


class InquiryItemResponse(BaseModel):
    id: int
    user_id: int | None = None
    category: InquiryCategory = "other"
    title: str
    content: str
    contact_email: str | None = None
    app_version: str | None = None
    device_info: str | None = None
    status: InquiryStatus = "open"
    admin_reply: str | None = None
    replied_at: str | None = None
    created_at: str = ""
    updated_at: str = ""


class InquiryListResponse(BaseModel):
    total: int
    open_count: int = 0
    in_progress_count: int = 0
    resolved_count: int = 0
    items: list[InquiryItemResponse] = Field(default_factory=list)
