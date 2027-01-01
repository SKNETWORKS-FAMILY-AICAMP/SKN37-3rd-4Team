"""공유 공간(공유오피스·건물), 내 공간 멀티 관리, 알림 설정, 랜덤 분리수거 팁, 고객문의 API 라우터."""

from __future__ import annotations

import hmac
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile, status

from configs.settings import settings
from src.schemas.inquiries import (
    InquiryAdminUpdateRequest,
    InquiryCreateRequest,
    InquiryItemResponse,
    InquiryListResponse,
)
from src.schemas.notifications import (
    NotificationItemResponse,
    NotificationListResponse,
    NotificationReadAllResponse,
)
from src.schemas.spaces import (
    AdminSpaceReviewRequest,
    AdminSpaceVerificationListResponse,
    EmailVerificationConfirmRequest,
    EmailVerificationRequest,
    EmailVerificationStartResponse,
    EvidenceVerificationRequest,
    ManagedSpacesResponse,
    NearbySpacesResponse,
    PosterRuleExtractResponse,
    SessionActiveSpaceRequest,
    SessionActiveSpaceResponse,
    SpaceCreateRequest,
    SpaceItemResponse,
    SpaceReportCreateRequest,
    SpaceReportItemResponse,
    SpaceReportListResponse,
    SpaceReportResolveRequest,
    SpaceUpdateRequest,
    UserSettingsResponse,
    UserSettingsUpdateRequest,
    UserSpaceCreateRequest,
    UserSpaceItemResponse,
    UserSpacesListResponse,
    UserSpaceUpdateRequest,
)
from src.schemas.tips import TipCreateRequest, TipItemResponse, TipListResponse, TipUpdateRequest
from src.services.auth_service import get_user_from_token
from src.services.database import init_db
from src.services.inquiry_service import (
    create_inquiry,
    get_inquiry,
    list_admin_inquiries,
    list_user_inquiries,
    update_admin_inquiry,
)
from src.services.notification_service import (
    delete_notification,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from src.services.space_service import (
    activate_user_space,
    confirm_email_verification,
    create_space,
    create_space_report,
    create_user_space,
    delete_space,
    delete_user_space,
    get_space,
    get_space_by_qr,
    get_user_settings,
    list_admin_space_verifications,
    list_managed_spaces,
    list_space_reports,
    list_user_spaces,
    request_email_verification,
    resolve_space_report,
    review_space_verification,
    search_nearby_spaces,
    set_session_active_space,
    submit_evidence_verification,
    update_space,
    update_user_settings,
    update_user_space,
)
from src.services.tip_service import create_tip, delete_tip, get_random_tip, list_tips, update_tip
from src.services.vision_service import extract_rules_from_poster_photo

space_inquiry_router = APIRouter()


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


async def _optional_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict[str, Any] | None:
    init_db()
    token = _extract_bearer_token(authorization)
    if not token:
        return None
    return get_user_from_token(token)


async def _required_user(
    user: dict[str, Any] | None = Depends(_optional_user),
) -> dict[str, Any]:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다.",
        )
    return user


def _verify_admin_key(x_admin_key: str | None) -> None:
    expected = settings.admin_api_key.strip()
    if expected:
        provided = (x_admin_key or "").strip()
        if not provided or not hmac.compare_digest(provided, expected):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="관리자 인증 키(X-Admin-Key)가 유효하지 않습니다.",
            )
        return
    if settings.app_env.strip().lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="운영 환경에서는 서버 .env에 ADMIN_API_KEY 설정이 필요합니다.",
        )


def _is_valid_admin_key(x_admin_key: str | None) -> bool:
    expected = settings.admin_api_key.strip()
    if not expected:
        return False
    provided = (x_admin_key or "").strip()
    return bool(provided) and hmac.compare_digest(provided, expected)


# ==================== SHARED SPACES ====================


@space_inquiry_router.get("/spaces/nearby", response_model=NearbySpacesResponse)
async def nearby_spaces_endpoint(
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    radius_m: int = Query(default=1000, ge=50, le=20000),
    query: str = Query(default=""),
    space_type: str | None = Query(default=None),
    verified_first: bool = Query(default=True),
    limit: int = Query(default=30, ge=1, le=100),
) -> NearbySpacesResponse:
    init_db()
    data = search_nearby_spaces(
        lat=lat,
        lng=lng,
        radius_m=radius_m,
        query=query,
        space_type=space_type,
        verified_first=verified_first,
        limit=limit,
    )
    return NearbySpacesResponse.model_validate(data)


@space_inquiry_router.get("/spaces/by-qr/{qr_token}", response_model=SpaceItemResponse)
async def get_space_by_qr_endpoint(qr_token: str) -> SpaceItemResponse:
    init_db()
    item = get_space_by_qr(qr_token)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="해당 QR 코드의 공간을 찾을 수 없습니다.")
    return SpaceItemResponse.model_validate(item)


@space_inquiry_router.post("/spaces/extract-rules", response_model=PosterRuleExtractResponse)
async def extract_rules_from_poster_endpoint(
    image: UploadFile = File(...),
    _current_user: dict[str, Any] = Depends(_required_user),
) -> PosterRuleExtractResponse:
    raw = await image.read()
    try:
        result = await extract_rules_from_poster_photo(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return PosterRuleExtractResponse(
        rules=result.rules,
        detected_space_name=result.detected_space_name,
        summary=result.summary,
        rule_count=len(result.rules),
    )


@space_inquiry_router.post("/spaces", response_model=SpaceItemResponse, status_code=status.HTTP_201_CREATED)
async def create_space_endpoint(
    request: SpaceCreateRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> SpaceItemResponse:
    init_db()
    item = create_space(
        owner_user_id=current_user["id"],
        name=request.name,
        space_type=request.space_type,
        address=request.address,
        province=request.province,
        district=request.district,
        neighborhood=request.neighborhood,
        lat=request.lat,
        lng=request.lng,
        rules=request.rules,
    )
    return SpaceItemResponse.model_validate(item)


@space_inquiry_router.get("/spaces/{space_id}", response_model=SpaceItemResponse)
async def get_space_endpoint(space_id: int) -> SpaceItemResponse:
    init_db()
    item = get_space(space_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="공간을 찾을 수 없습니다.")
    return SpaceItemResponse.model_validate(item)


@space_inquiry_router.put("/spaces/{space_id}", response_model=SpaceItemResponse)
async def update_space_endpoint(
    space_id: int,
    request: SpaceUpdateRequest,
    current_user: dict[str, Any] = Depends(_required_user),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> SpaceItemResponse:
    init_db()
    try:
        item = update_space(
            space_id,
            owner_user_id=current_user["id"],
            is_admin=_is_valid_admin_key(x_admin_key),
            name=request.name,
            space_type=request.space_type,
            address=request.address,
            province=request.province,
            district=request.district,
            neighborhood=request.neighborhood,
            lat=request.lat,
            lng=request.lng,
            rules=request.rules,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return SpaceItemResponse.model_validate(item)


@space_inquiry_router.delete("/spaces/{space_id}")
async def delete_space_endpoint(
    space_id: int,
    current_user: dict[str, Any] = Depends(_required_user),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> dict[str, bool]:
    init_db()
    try:
        deleted = delete_space(
            space_id,
            owner_user_id=current_user["id"],
            is_admin=_is_valid_admin_key(x_admin_key),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return {"deleted": deleted}


# ==================== OFFICIAL VERIFICATION ====================


@space_inquiry_router.post(
    "/spaces/{space_id}/verify/email/request",
    response_model=EmailVerificationStartResponse,
)
async def request_space_email_verification_endpoint(
    space_id: int,
    request: EmailVerificationRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> EmailVerificationStartResponse:
    init_db()
    try:
        res = request_email_verification(
            space_id,
            owner_user_id=current_user["id"],
            email=request.email,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return EmailVerificationStartResponse.model_validate(res)


@space_inquiry_router.post(
    "/spaces/{space_id}/verify/email/confirm",
    response_model=SpaceItemResponse,
)
async def confirm_space_email_verification_endpoint(
    space_id: int,
    request: EmailVerificationConfirmRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> SpaceItemResponse:
    init_db()
    try:
        item = confirm_email_verification(
            space_id,
            owner_user_id=current_user["id"],
            code=request.code,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SpaceItemResponse.model_validate(item)


@space_inquiry_router.post(
    "/spaces/{space_id}/verify/evidence",
    response_model=SpaceItemResponse,
)
async def submit_space_evidence_verification_endpoint(
    space_id: int,
    request: EvidenceVerificationRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> SpaceItemResponse:
    init_db()
    try:
        item = submit_evidence_verification(
            space_id,
            owner_user_id=current_user["id"],
            evidence_note=request.evidence_note,
            evidence_image_b64=request.evidence_image_b64,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return SpaceItemResponse.model_validate(item)


@space_inquiry_router.get(
    "/admin/spaces/verifications",
    response_model=AdminSpaceVerificationListResponse,
)
async def admin_list_space_verifications_endpoint(
    verification_status: Literal["community", "pending", "verified"] | None = Query(default=None),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> AdminSpaceVerificationListResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    data = list_admin_space_verifications(status_filter=verification_status)
    return AdminSpaceVerificationListResponse.model_validate(data)


@space_inquiry_router.post(
    "/admin/spaces/{space_id}/verify",
    response_model=SpaceItemResponse,
)
async def admin_review_space_verification_endpoint(
    space_id: int,
    request: AdminSpaceReviewRequest,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> SpaceItemResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    try:
        item = review_space_verification(
            space_id,
            approve=request.approve,
            rejection_reason=request.rejection_reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return SpaceItemResponse.model_validate(item)


# ==================== SPACE REPORTS ====================


@space_inquiry_router.post(
    "/spaces/{space_id}/reports",
    response_model=SpaceReportItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_space_report_endpoint(
    space_id: int,
    request: SpaceReportCreateRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> SpaceReportItemResponse:
    init_db()
    try:
        item = create_space_report(
            space_id,
            reporter_user_id=current_user["id"],
            message=request.message,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return SpaceReportItemResponse.model_validate(item)


@space_inquiry_router.get("/spaces/{space_id}/reports", response_model=SpaceReportListResponse)
async def list_space_reports_endpoint(
    space_id: int,
    current_user: dict[str, Any] = Depends(_required_user),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> SpaceReportListResponse:
    init_db()
    try:
        data = list_space_reports(
            space_id,
            owner_user_id=current_user["id"],
            is_admin=_is_valid_admin_key(x_admin_key),
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return SpaceReportListResponse.model_validate(data)


@space_inquiry_router.patch(
    "/spaces/{space_id}/reports/{report_id}",
    response_model=SpaceReportItemResponse,
)
async def resolve_space_report_endpoint(
    space_id: int,
    report_id: int,
    request: SpaceReportResolveRequest,
    current_user: dict[str, Any] = Depends(_required_user),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> SpaceReportItemResponse:
    init_db()
    try:
        item = resolve_space_report(
            space_id,
            report_id,
            owner_user_id=current_user["id"],
            status=request.status,
            manager_note=request.manager_note,
            is_admin=_is_valid_admin_key(x_admin_key),
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return SpaceReportItemResponse.model_validate(item)


# ==================== MY SPACES, MANAGED SPACES & SETTINGS ====================


@space_inquiry_router.get("/me/managed-spaces", response_model=ManagedSpacesResponse)
async def list_my_managed_spaces_endpoint(
    current_user: dict[str, Any] = Depends(_required_user),
) -> ManagedSpacesResponse:
    init_db()
    return ManagedSpacesResponse.model_validate(list_managed_spaces(current_user["id"]))


@space_inquiry_router.get("/me/spaces", response_model=UserSpacesListResponse)
async def list_my_spaces_endpoint(
    current_user: dict[str, Any] = Depends(_required_user),
) -> UserSpacesListResponse:
    init_db()
    return UserSpacesListResponse.model_validate(list_user_spaces(current_user["id"]))


@space_inquiry_router.post(
    "/me/spaces",
    response_model=UserSpaceItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_my_space_endpoint(
    request: UserSpaceCreateRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> UserSpaceItemResponse:
    init_db()
    try:
        item = create_user_space(
            current_user["id"],
            label=request.label,
            space_id=request.space_id,
            custom_space_name=request.custom_space_name,
            custom_rules=request.custom_rules,
            province=request.province,
            district=request.district,
            neighborhood=request.neighborhood,
            lat=request.lat,
            lng=request.lng,
            activate=request.activate,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return UserSpaceItemResponse.model_validate(item)


@space_inquiry_router.patch("/me/spaces/{user_space_id}", response_model=UserSpaceItemResponse)
async def update_my_space_endpoint(
    user_space_id: int,
    request: UserSpaceUpdateRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> UserSpaceItemResponse:
    init_db()
    try:
        item = update_user_space(
            current_user["id"],
            user_space_id,
            label=request.label,
            custom_space_name=request.custom_space_name,
            custom_rules=request.custom_rules,
            province=request.province,
            district=request.district,
            neighborhood=request.neighborhood,
            lat=request.lat,
            lng=request.lng,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return UserSpaceItemResponse.model_validate(item)


@space_inquiry_router.post(
    "/me/spaces/{user_space_id}/activate",
    response_model=UserSpaceItemResponse,
)
async def activate_my_space_endpoint(
    user_space_id: int,
    current_user: dict[str, Any] = Depends(_required_user),
) -> UserSpaceItemResponse:
    init_db()
    try:
        item = activate_user_space(current_user["id"], user_space_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return UserSpaceItemResponse.model_validate(item)


@space_inquiry_router.delete("/me/spaces/{user_space_id}")
async def delete_my_space_endpoint(
    user_space_id: int,
    current_user: dict[str, Any] = Depends(_required_user),
) -> dict[str, bool]:
    init_db()
    return {"deleted": delete_user_space(current_user["id"], user_space_id)}


@space_inquiry_router.post(
    "/sessions/{session_id}/active-space",
    response_model=SessionActiveSpaceResponse,
)
async def set_session_active_space_endpoint(
    session_id: str,
    request: SessionActiveSpaceRequest,
    current_user: dict[str, Any] | None = Depends(_optional_user),
) -> SessionActiveSpaceResponse:
    init_db()
    try:
        res = set_session_active_space(
            session_id,
            space_id=request.space_id,
            user_id=current_user["id"] if current_user else None,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SessionActiveSpaceResponse.model_validate(res)


@space_inquiry_router.get("/me/settings", response_model=UserSettingsResponse)
async def get_my_settings_endpoint(
    current_user: dict[str, Any] = Depends(_required_user),
) -> UserSettingsResponse:
    init_db()
    return UserSettingsResponse.model_validate(get_user_settings(current_user["id"]))


@space_inquiry_router.put("/me/settings", response_model=UserSettingsResponse)
async def update_my_settings_endpoint(
    request: UserSettingsUpdateRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> UserSettingsResponse:
    init_db()
    updated = update_user_settings(
        current_user["id"],
        schedule_notify_enabled=request.schedule_notify_enabled,
        schedule_notify_time=request.schedule_notify_time,
        schedule_notify_items=request.schedule_notify_items,
        space_update_notify_enabled=request.space_update_notify_enabled,
        gps_auto_switch_suggest=request.gps_auto_switch_suggest,
        manager_notify_enabled=request.manager_notify_enabled,
        default_language=request.default_language,
    )
    return UserSettingsResponse.model_validate(updated)


# ==================== RECYCLING TIPS (HOME RANDOM + ADMIN CRUD) ====================


@space_inquiry_router.get("/tips/random", response_model=TipItemResponse)
async def get_random_tip_endpoint(
    space_type: str | None = Query(default=None),
    exclude_ids: str = Query(default="", description="쉼표로 구분된 최근 본 팁 ID 목록 (예: 1,4,7)"),
) -> TipItemResponse:
    init_db()
    parsed_excludes: list[int] = []
    for raw in exclude_ids.split(","):
        cleaned = raw.strip()
        if cleaned.isdigit():
            parsed_excludes.append(int(cleaned))
    tip = get_random_tip(space_type=space_type, exclude_ids=parsed_excludes)
    return TipItemResponse.model_validate(tip)


@space_inquiry_router.get("/admin/tips", response_model=TipListResponse)
async def admin_list_tips_endpoint(
    category: Literal["common", "office", "home"] | None = Query(default=None),
    include_inactive: bool = Query(default=True),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> TipListResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    return TipListResponse.model_validate(
        list_tips(category=category, include_inactive=include_inactive)
    )


@space_inquiry_router.post(
    "/admin/tips",
    response_model=TipItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def admin_create_tip_endpoint(
    request: TipCreateRequest,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> TipItemResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    tip = create_tip(
        category=request.category,
        title=request.title,
        body=request.body,
        tag=request.tag,
        is_active=request.is_active,
    )
    return TipItemResponse.model_validate(tip)


@space_inquiry_router.put("/admin/tips/{tip_id}", response_model=TipItemResponse)
async def admin_update_tip_endpoint(
    tip_id: int,
    request: TipUpdateRequest,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> TipItemResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    updated = update_tip(
        tip_id,
        category=request.category,
        title=request.title,
        body=request.body,
        tag=request.tag,
        is_active=request.is_active,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="분리수거 팁을 찾을 수 없습니다.")
    return TipItemResponse.model_validate(updated)


@space_inquiry_router.delete("/admin/tips/{tip_id}")
async def admin_delete_tip_endpoint(
    tip_id: int,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> dict[str, bool]:
    _verify_admin_key(x_admin_key)
    init_db()
    return {"deleted": delete_tip(tip_id)}


# ==================== CUSTOMER INQUIRIES (고객문의 & 개발자 확인) ====================


@space_inquiry_router.post(
    "/inquiries",
    response_model=InquiryItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_inquiry_endpoint(
    request: InquiryCreateRequest,
    current_user: dict[str, Any] = Depends(_required_user),
) -> InquiryItemResponse:
    init_db()
    saved = create_inquiry(
        category=request.category,
        title=request.title,
        content=request.content,
        user_id=current_user["id"],
        contact_email=None,
        app_version=request.app_version,
        device_info=request.device_info,
    )
    return InquiryItemResponse.model_validate(saved)


@space_inquiry_router.get("/me/inquiries", response_model=InquiryListResponse)
async def list_my_inquiries_endpoint(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict[str, Any] = Depends(_required_user),
) -> InquiryListResponse:
    init_db()
    return InquiryListResponse.model_validate(list_user_inquiries(current_user["id"], limit=limit))


@space_inquiry_router.get("/admin/inquiries", response_model=InquiryListResponse)
async def admin_list_inquiries_endpoint(
    inquiry_status: Literal["open", "in_progress", "resolved"] | None = Query(default=None),
    category: Literal["bug", "feature", "space", "account", "other"] | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> InquiryListResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    return InquiryListResponse.model_validate(
        list_admin_inquiries(
            status_filter=inquiry_status,
            category_filter=category,
            limit=limit,
        )
    )


@space_inquiry_router.get("/admin/inquiries/{inquiry_id}", response_model=InquiryItemResponse)
async def admin_get_inquiry_endpoint(
    inquiry_id: int,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> InquiryItemResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    item = get_inquiry(inquiry_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고객문의를 찾을 수 없습니다.")
    return InquiryItemResponse.model_validate(item)


@space_inquiry_router.patch("/admin/inquiries/{inquiry_id}", response_model=InquiryItemResponse)
async def admin_update_inquiry_endpoint(
    inquiry_id: int,
    request: InquiryAdminUpdateRequest,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> InquiryItemResponse:
    _verify_admin_key(x_admin_key)
    init_db()
    updated = update_admin_inquiry(
        inquiry_id,
        status=request.status,
        admin_reply=request.admin_reply,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="고객문의를 찾을 수 없습니다.")
    return InquiryItemResponse.model_validate(updated)


# ==================== IN-APP NOTIFICATIONS (인앱 알림 센터) ====================


@space_inquiry_router.get("/me/notifications", response_model=NotificationListResponse)
async def list_my_notifications_endpoint(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict[str, Any] = Depends(_required_user),
) -> NotificationListResponse:
    init_db()
    return NotificationListResponse.model_validate(
        list_user_notifications(current_user["id"], limit=limit)
    )


@space_inquiry_router.patch(
    "/me/notifications/{notification_id}/read",
    response_model=NotificationItemResponse,
)
async def mark_my_notification_read_endpoint(
    notification_id: int,
    current_user: dict[str, Any] = Depends(_required_user),
) -> NotificationItemResponse:
    init_db()
    item = mark_notification_read(current_user["id"], notification_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="알림을 찾을 수 없습니다.")
    return NotificationItemResponse.model_validate(item)


@space_inquiry_router.post(
    "/me/notifications/read-all",
    response_model=NotificationReadAllResponse,
)
async def mark_all_my_notifications_read_endpoint(
    current_user: dict[str, Any] = Depends(_required_user),
) -> NotificationReadAllResponse:
    init_db()
    updated = mark_all_notifications_read(current_user["id"])
    return NotificationReadAllResponse(updated_count=updated)


@space_inquiry_router.delete("/me/notifications/{notification_id}")
async def delete_my_notification_endpoint(
    notification_id: int,
    current_user: dict[str, Any] = Depends(_required_user),
) -> dict[str, bool]:
    init_db()
    return {"deleted": delete_notification(current_user["id"], notification_id)}
