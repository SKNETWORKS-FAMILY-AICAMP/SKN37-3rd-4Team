from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


SpaceType = Literal["coworking", "office", "apartment", "campus", "other"]
VerificationStatus = Literal["community", "pending", "verified"]
VerificationMethod = Literal["none", "email_domain", "evidence"]
ReportStatus = Literal["open", "resolved", "dismissed"]
LanguagePref = Literal["auto", "ko", "en", "ja", "zh"]


def _clean_rules(rules: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in rules:
        text = str(item or "").strip()
        if text and text not in cleaned:
            cleaned.append(text[:300])
    return cleaned[:30]


class SpaceCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    space_type: SpaceType = "coworking"
    address: str = Field(default="", max_length=300)
    province: str = Field(default="", max_length=64)
    district: str = Field(default="", max_length=64)
    neighborhood: str | None = Field(default=None, max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    rules: list[str] = Field(default_factory=list)

    @field_validator("rules")
    @classmethod
    def validate_rules(cls, v: list[str]) -> list[str]:
        return _clean_rules(v)


class SpaceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    space_type: SpaceType | None = None
    address: str | None = Field(default=None, max_length=300)
    province: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=64)
    neighborhood: str | None = Field(default=None, max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    rules: list[str] | None = None

    @field_validator("rules")
    @classmethod
    def validate_rules(cls, v: list[str] | None) -> list[str] | None:
        return _clean_rules(v) if v is not None else None


class SpaceItemResponse(BaseModel):
    id: int
    owner_user_id: int
    name: str
    space_type: SpaceType = "coworking"
    address: str = ""
    province: str = ""
    district: str = ""
    neighborhood: str | None = None
    lat: float | None = None
    lng: float | None = None
    rules: list[str] = Field(default_factory=list)
    qr_token: str
    verification_status: VerificationStatus = "community"
    verification_method: VerificationMethod = "none"
    verification_email: str | None = None
    evidence_note: str | None = None
    rejection_reason: str | None = None
    verified_at: str | None = None
    subscriber_count: int = 0
    open_report_count: int = 0
    distance_m: int | None = None
    created_at: str = ""
    updated_at: str = ""


class NearbySpacesResponse(BaseModel):
    total: int
    radius_m: int
    items: list[SpaceItemResponse] = Field(default_factory=list)


class ManagedSpacesResponse(BaseModel):
    total: int
    items: list[SpaceItemResponse] = Field(default_factory=list)


class PosterRuleExtractResponse(BaseModel):
    rules: list[str] = Field(default_factory=list)
    detected_space_name: str | None = None
    summary: str = ""
    rule_count: int = 0


class EmailVerificationRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=256)


class EmailVerificationStartResponse(BaseModel):
    space_id: int
    email: str
    expires_at: str
    message: str
    dev_code: str | None = None


class EmailVerificationConfirmRequest(BaseModel):
    code: str = Field(..., min_length=4, max_length=16)


class EvidenceVerificationRequest(BaseModel):
    evidence_note: str = Field(..., min_length=2, max_length=1000)
    evidence_image_b64: str | None = Field(default=None, max_length=4_000_000)


class AdminSpaceReviewRequest(BaseModel):
    approve: bool
    rejection_reason: str | None = Field(default=None, max_length=500)


class AdminSpaceVerificationListResponse(BaseModel):
    total: int
    pending_count: int
    verified_count: int
    items: list[SpaceItemResponse] = Field(default_factory=list)


class SpaceReportCreateRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=1000)


class SpaceReportResolveRequest(BaseModel):
    status: Literal["resolved", "dismissed"] = "resolved"
    manager_note: str | None = Field(default=None, max_length=500)


class SpaceReportItemResponse(BaseModel):
    id: int
    space_id: int
    reporter_user_id: int
    message: str
    status: ReportStatus = "open"
    manager_note: str | None = None
    created_at: str = ""
    resolved_at: str | None = None


class SpaceReportListResponse(BaseModel):
    total: int
    open_count: int
    items: list[SpaceReportItemResponse] = Field(default_factory=list)


class UserSpaceCreateRequest(BaseModel):
    label: str = Field(default="직장", min_length=1, max_length=32)
    space_id: int | None = None
    custom_space_name: str | None = Field(default=None, max_length=256)
    custom_rules: list[str] = Field(default_factory=list)
    province: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=64)
    neighborhood: str | None = Field(default=None, max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    activate: bool = True

    @field_validator("custom_rules")
    @classmethod
    def validate_custom_rules(cls, v: list[str]) -> list[str]:
        return _clean_rules(v)


class UserSpaceUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=32)
    custom_space_name: str | None = Field(default=None, max_length=256)
    custom_rules: list[str] | None = None
    province: str | None = Field(default=None, max_length=64)
    district: str | None = Field(default=None, max_length=64)
    neighborhood: str | None = Field(default=None, max_length=64)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("custom_rules")
    @classmethod
    def validate_custom_rules(cls, v: list[str] | None) -> list[str] | None:
        return _clean_rules(v) if v is not None else None


class UserSpaceItemResponse(BaseModel):
    id: int
    user_id: int
    label: str
    space_id: int | None = None
    space_name: str
    rules: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus | Literal["personal"] = "personal"
    province: str | None = None
    district: str | None = None
    neighborhood: str | None = None
    lat: float | None = None
    lng: float | None = None
    is_active: bool = False
    created_at: str = ""
    updated_at: str = ""


class UserSpacesListResponse(BaseModel):
    total: int
    active_user_space_id: int | None = None
    items: list[UserSpaceItemResponse] = Field(default_factory=list)


class SessionActiveSpaceRequest(BaseModel):
    space_id: int | None = None


class SessionActiveSpaceResponse(BaseModel):
    session_id: str
    space_id: int | None = None
    space_name: str | None = None
    verification_status: str | None = None
    rules: list[str] = Field(default_factory=list)
    province: str | None = None
    district: str | None = None


class UserSettingsResponse(BaseModel):
    schedule_notify_enabled: bool = True
    schedule_notify_time: str = "18:00"
    schedule_notify_items: list[str] = Field(default_factory=lambda: ["재활용품", "일반쓰레기"])
    space_update_notify_enabled: bool = True
    gps_auto_switch_suggest: bool = True
    manager_notify_enabled: bool = True
    default_language: LanguagePref = "auto"
    updated_at: str = ""


class UserSettingsUpdateRequest(BaseModel):
    schedule_notify_enabled: bool | None = None
    schedule_notify_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    schedule_notify_items: list[str] | None = None
    space_update_notify_enabled: bool | None = None
    gps_auto_switch_suggest: bool | None = None
    manager_notify_enabled: bool | None = None
    default_language: LanguagePref | None = None
