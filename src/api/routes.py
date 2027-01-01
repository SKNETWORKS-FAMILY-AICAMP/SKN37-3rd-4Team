from __future__ import annotations

import asyncio
import hmac
import html
import json
import logging
from time import perf_counter
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from configs.settings import settings
from src.graph.nodes.clarify_node import get_mark_table
from src.graph.workflow import build_workflow
from src.rag.vector_store import get_chroma_collection
from src.schemas.auth import (
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    ClaimSessionsRequest,
    KakaoStartResponse,
    KakaoStatusResponse,
    UserPreferencesUpdateRequest,
    UserProfileResponse,
)
from src.schemas.frontend import (
    AdminMetricsResponse,
    ChatHistoryItemResponse,
    ChatHistoryListResponse,
    CollectionPointCreateRequest,
    CollectionPointImportResponse,
    CollectionPointItem,
    CustomRulesRequest,
    CustomRulesResponse,
    EvaluationSummaryResponse,
    FacilityMetaResponse,
    FaqListResponse,
    FeedbackListResponse,
    FeedbackRequest,
    FeedbackResponse,
    FrontendOptionsResponse,
    ItemCatalogResponse,
    NearbyCollectionPointsResponse,
    NeighborhoodMetaResponse,
    PriceFiltersResponse,
    PriceLookupRequest,
    PriceLookupResponse,
    ReadinessResponse,
    RecycleMarksResponse,
    RegionMetaResponse,
    RegionScheduleResponse,
    ReverseGeocodeResponse,
    SessionHistoryResponse,
    SessionListResponse,
    SessionUpdateRequest,
    VisionAnalyzeResponse,
)
from src.schemas.query import ChatRequest, ChatTurn, ParsedQuery
from src.schemas.response import FinalAnswer
from src.services.analytics_service import (
    delete_chat_history_item,
    get_admin_metrics,
    get_chat_history_item,
    list_chat_history,
    list_feedback,
    record_chat_log,
    submit_feedback,
)
from src.services.auth_service import (
    authenticate_local_user,
    claim_guest_sessions,
    complete_kakao_callback,
    create_kakao_authorize_state,
    get_kakao_login_status,
    get_user_from_token,
    register_local_user,
    unlink_kakao_account,
    update_user_preferences,
)
from src.services.catalog_service import (
    faq_entries,
    get_recycle_marks,
    get_team_evaluation,
    load_items,
    search_faqs,
    search_items,
)
from src.services.database import check_db_connection, init_db
from src.services.i18n_service import (
    prepare_korean_query,
    resolve_target_language,
    translate_final_answer,
    translate_markdown_text,
    translate_text_list,
)
from src.services.collection_point_service import (
    delete_collection_point,
    import_collection_points_from_csv,
    reverse_geocode_coords,
    search_nearby_collection_points,
    upsert_collection_point,
)
from src.services.price_lookup import load_price_datasets
from src.services.schedule_service import (
    get_region_schedule,
    list_neighborhoods,
    load_schedule,
)
from src.services.vision_service import (
    analyze_waste_photo,
    build_parsed_query_from_vision,
    interpret_multimodal_query,
    validate_photo,
)

_DEFAULT_INTERPRET_MULTIMODAL = interpret_multimodal_query
from src.services.session_store import (
    clear_session_custom_rules,
    delete_session_record,
    get_session_record,
    list_sessions,
    record_session_turn,
    resolve_turn_context,
    set_session_custom_rules,
    update_session_title,
)
from src.services.space_service import (
    get_active_space_context_for_session,
    get_active_space_context_for_user,
)
from src.services.ui_metadata import (
    execute_structured_price_lookup,
    get_facility_metadata,
    get_frontend_options,
    get_price_filters,
    get_region_metadata,
)
from src.utils.llm_factory import get_async_openai_client, load_prompts

logger = logging.getLogger("recycling-rag-agent.api")
router = APIRouter()

_workflow_app: Any = None
_workflow_lock = asyncio.Lock()

_STREAM_NODE_LABELS: dict[str, str] = {
    "parse_query": "질의 분석 완료, 관련 규정을 검색하고 있습니다...",
    "retrieve_docs": "관련 규정 검색 완료",
    "mcp_tools": "지자체·시설 규정 조회 완료",
    "evidence_guard": "근거 검증 완료, 답변을 정리하고 있습니다...",
    "price_lookup": "정제 가격 데이터 조회 완료",
    "ask_clarify": "추가 확인 안내 생성 완료",
}


async def get_workflow_app() -> Any:
    global _workflow_app
    if _workflow_app is None:
        async with _workflow_lock:
            if _workflow_app is None:
                _workflow_app = build_workflow()
    return _workflow_app


async def warmup_resources() -> None:
    """서버 기동 시 워크플로우·프롬프트·Chroma·마크표·메타·가격 CSV 캐시를 미리 워밍업합니다."""
    await get_workflow_app()
    for loader in (
        init_db,
        load_prompts,
        get_chroma_collection,
        get_mark_table,
        load_price_datasets,
        load_schedule,
        load_items,
        faq_entries,
        get_region_metadata,
        get_facility_metadata,
        get_async_openai_client,
    ):
        try:
            loader()
        except Exception as exc:
            logger.debug("리소스 프리워밍 건너뜀 (%s): %s", getattr(loader, "__name__", loader), exc)


def reset_workflow_app() -> None:
    """테스트 환경에서 워크플로우 인스턴스를 초기화할 때 사용합니다."""
    global _workflow_app
    _workflow_app = None


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


async def get_optional_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict[str, Any] | None:
    init_db()
    token = _extract_bearer_token(authorization)
    if not token:
        return None
    return get_user_from_token(token)


async def get_current_user(
    user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> dict[str, Any]:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다.",
        )
    return user


def _build_initial_state(
    request: ChatRequest,
    pre_parsed_query: ParsedQuery | None = None,
    current_user: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str, str, str, list[str]]:
    effective_query, effective_region, effective_facility, custom_space_name, custom_rules = (
        resolve_turn_context(request)
    )
    active_space: dict[str, Any] | None = None
    if current_user is not None:
        active_space = get_active_space_context_for_user(current_user["id"])
    if active_space is None and request.session_id:
        active_space = get_active_space_context_for_session(request.session_id)

    if active_space is not None:
        if not effective_region:
            sp_prov = (active_space.get("province") or "").strip()
            sp_dist = (active_space.get("district") or "").strip()
            if sp_prov and sp_dist:
                effective_region = f"{sp_prov} {sp_dist}".strip()
        if not custom_space_name and active_space.get("space_name"):
            custom_space_name = str(active_space["space_name"])
        if not custom_rules and active_space.get("rules"):
            custom_rules = list(active_space["rules"])

    if current_user is not None:
        if not effective_region:
            saved_prov = (current_user.get("province") or "").strip()
            saved_dist = (current_user.get("district") or "").strip()
            if saved_prov and saved_dist:
                effective_region = f"{saved_prov} {saved_dist}".strip()
        if not custom_space_name and current_user.get("custom_space_name"):
            custom_space_name = str(current_user["custom_space_name"])
        if not custom_rules and current_user.get("custom_rules"):
            custom_rules = list(current_user["custom_rules"])
    initial_state: dict[str, Any] = {
        "user_query": effective_query,
        "user_region": effective_region,
        "user_facility": effective_facility,
        "custom_space_name": custom_space_name,
        "custom_rules": custom_rules,
        "retry_count": 0,
        "retrieved_chunks": [],
        "mcp_results": [],
    }
    if pre_parsed_query is not None:
        initial_state["parsed_query"] = pre_parsed_query
    return initial_state, effective_region, effective_facility, custom_space_name, custom_rules


def _sse_event(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def build_stream_status_payload(node_name: str, upd: Any) -> dict[str, Any]:
    """LangGraph 노드 업데이트를 SSE status 이벤트 payload로 변환합니다."""
    payload: dict[str, Any] = {
        "node": node_name,
        "label": _STREAM_NODE_LABELS.get(node_name, f"{node_name} 단계 완료"),
    }
    if isinstance(upd, dict):
        if node_name == "retrieve_docs":
            payload["doc_count"] = len(upd.get("retrieved_chunks") or [])
        elif node_name == "evidence_guard":
            chk = upd.get("evidence_check")
            if chk is not None and not getattr(chk, "is_sufficient", True):
                reason = getattr(chk, "reason", "") or ""
                payload["label"] = (
                    "도메인 외·근거 부족 안내를 준비하고 있습니다..."
                    if "OOD" in reason
                    else "추가 근거를 재검색하고 있습니다..."
                )
    return payload


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check() -> ReadinessResponse | JSONResponse:
    checks: dict[str, dict[str, Any]] = {}

    try:
        wf = await get_workflow_app()
        checks["workflow"] = {"ok": wf is not None}
    except Exception as exc:
        logger.warning("Readiness workflow check failed: %s", exc)
        checks["workflow"] = {"ok": False, "detail": type(exc).__name__}

    try:
        collection = get_chroma_collection()
        doc_count = int(collection.count())
        checks["chroma"] = {"ok": doc_count > 0, "doc_count": doc_count}
    except Exception as exc:
        logger.warning("Readiness chroma check failed: %s", exc)
        checks["chroma"] = {"ok": False, "detail": type(exc).__name__}

    try:
        datasets = load_price_datasets()
        row_counts = {
            domain: int(len(entry["candidates"]))
            for domain, entry in datasets.items()
        }
        checks["price_csv"] = {
            "ok": all(count > 0 for count in row_counts.values()),
            "rows": row_counts,
        }
    except Exception as exc:
        logger.warning("Readiness price_csv check failed: %s", exc)
        checks["price_csv"] = {"ok": False, "detail": type(exc).__name__}

    try:
        schedule_df = load_schedule()
        row_count = int(len(schedule_df))
        checks["schedule_csv"] = {"ok": row_count > 0, "rows": row_count}
    except Exception as exc:
        logger.warning("Readiness schedule_csv check failed: %s", exc)
        checks["schedule_csv"] = {"ok": False, "detail": type(exc).__name__}

    try:
        check_db_connection()
        checks["database"] = {"ok": True}
    except Exception as exc:
        logger.warning("Readiness database check failed: %s", exc)
        checks["database"] = {"ok": False, "detail": type(exc).__name__}

    all_ready = all(item.get("ok") is True for item in checks.values())
    payload = ReadinessResponse(
        status="ready" if all_ready else "not_ready",
        checks=checks,
    )
    if not all_ready:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
    return payload


def _persist_turn_and_log(
    *,
    session_id: str | None,
    raw_query: str,
    region: str,
    facility: str,
    answer: FinalAnswer,
    custom_space_name: str,
    custom_rules: list[str],
    elapsed_ms: float,
    channel: Literal["chat", "stream", "vision"],
    user_id: int | None = None,
) -> None:
    record_session_turn(
        session_id,
        raw_query,
        region,
        facility,
        answer,
        custom_space_name=custom_space_name,
        custom_rules=custom_rules,
        user_id=user_id,
    )
    try:
        record_chat_log(
            session_id=session_id,
            query=raw_query,
            region=region,
            facility=facility,
            answer=answer,
            elapsed_ms=elapsed_ms,
            channel=channel,
            user_id=user_id,
        )
    except Exception as exc:
        logger.debug("chat_log 저장 건너뜀: %s", exc)


async def _execute_chat_request(
    request: ChatRequest,
    channel: Literal["chat", "stream", "vision"] = "chat",
    pre_parsed_query: ParsedQuery | None = None,
    current_user: dict[str, Any] | None = None,
) -> FinalAnswer:
    started = perf_counter()
    target_lang = resolve_target_language(request.lang, request.query)
    initial_state, region, facility, custom_space_name, custom_rules = _build_initial_state(
        request,
        pre_parsed_query=pre_parsed_query,
        current_user=current_user,
    )
    initial_state["user_query"] = await prepare_korean_query(initial_state["user_query"])

    try:
        app = await get_workflow_app()
        result = await app.ainvoke(initial_state)
        answer = result.get("final_answer")
        if answer is None:
            logger.error(
                "워크플로우 완료 후 final_answer가 비어 있습니다. region=%r facility=%r query=%r",
                region or "전국",
                facility or "공통",
                request.query,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="최종 답변이 생성되지 않았습니다.",
            )

        if target_lang != "ko":
            answer = await translate_final_answer(answer, target_lang)

        elapsed_ms = (perf_counter() - started) * 1000.0
        _persist_turn_and_log(
            session_id=request.session_id,
            raw_query=request.query,
            region=region,
            facility=facility,
            answer=answer,
            custom_space_name=custom_space_name,
            custom_rules=custom_rules,
            elapsed_ms=elapsed_ms,
            channel=channel,
            user_id=current_user["id"] if current_user else None,
        )

        cited_ids = [c.doc_id for c in (getattr(answer, "citations", None) or [])]
        logger.info(
            "chat 처리 완료 | region=%r facility=%r fallback=%s citations=%s",
            region or "전국",
            facility or "공통",
            getattr(answer, "is_fallback", None),
            cited_ids,
        )
        return answer
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "질의 처리 중 예외 발생 | region=%r facility=%r query=%r",
            region or "전국",
            facility or "공통",
            request.query,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="질의 처리 중 내부 오류가 발생했습니다.",
        ) from exc


@router.post("/chat", response_model=FinalAnswer, status_code=status.HTTP_200_OK)
async def chat_endpoint(
    request: ChatRequest,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> FinalAnswer:
    return await _execute_chat_request(request, current_user=current_user)


async def _parse_vision_inputs(
    query: str,
    history: str | None,
    file: UploadFile | None,
) -> tuple[str, bytes | None, str | None, list[dict[str, Any]], list[ChatTurn]]:
    cleaned_query = query.strip()
    image_bytes: bytes | None = None
    media_type: str | None = None
    if file is not None:
        image_bytes = await file.read()
        try:
            media_type = validate_photo(image_bytes)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    if not cleaned_query and image_bytes is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="질문(query) 또는 이미지 파일(file) 중 하나 이상이 필요합니다.",
        )

    parsed_history: list[dict[str, Any]] = []
    chat_turns: list[ChatTurn] = []
    if history and history.strip():
        try:
            raw_history = json.loads(history)
            if not isinstance(raw_history, list):
                raise ValueError("history는 JSON 배열이어야 합니다.")
            for item in raw_history:
                turn = ChatTurn.model_validate(item)
                chat_turns.append(turn)
                parsed_history.append(turn.model_dump())
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="history 형식이 올바르지 않습니다.",
            ) from exc

    return cleaned_query, image_bytes, media_type, parsed_history, chat_turns


@router.post("/vision/analyze", response_model=VisionAnalyzeResponse, status_code=status.HTTP_200_OK)
async def vision_analyze_endpoint(
    file: UploadFile = File(...),
    query: str = Form(default=""),
    detail: Literal["auto", "low", "high"] = Form(default="auto"),
    lang: str = Form(default="auto"),
) -> VisionAnalyzeResponse:
    image_bytes = await file.read()
    try:
        validate_photo(image_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    target_lang = resolve_target_language(lang, query)
    try:
        analysis, image_meta = await analyze_waste_photo(
            image=image_bytes,
            question=query.strip(),
            detail=detail,
        )
    except Exception as exc:
        logger.exception("사진 구조화 분석 중 예외 발생 | query=%r", query.strip())
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="이미지 분석 중 내부 오류가 발생했습니다.",
        ) from exc

    summary_out = analysis.summary
    clarification_out = analysis.clarification
    if target_lang != "ko":
        if summary_out:
            summary_out = await translate_markdown_text(summary_out, target_lang)
        if clarification_out:
            clarification_out = await translate_markdown_text(clarification_out, target_lang)

    return VisionAnalyzeResponse(
        is_waste_related=analysis.is_waste_related,
        summary=summary_out,
        items=[item.model_dump() for item in analysis.items],
        suggested_query=analysis.suggested_query,
        clarification=clarification_out,
        image_meta=image_meta,
    )


@router.post("/chat/vision", response_model=FinalAnswer, status_code=status.HTTP_200_OK)
async def chat_vision_endpoint(
    query: str = Form(default=""),
    region: str | None = Form(default=None),
    facility: str | None = Form(default=None),
    session_id: str | None = Form(default=None),
    history: str | None = Form(default=None),
    lang: str = Form(default="auto"),
    file: UploadFile | None = File(default=None),
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> FinalAnswer:
    cleaned_query, image_bytes, media_type, parsed_history, chat_turns = await _parse_vision_inputs(
        query, history, file
    )
    target_lang = resolve_target_language(lang, cleaned_query)

    pre_parsed: ParsedQuery | None = None
    if image_bytes is not None and interpret_multimodal_query is _DEFAULT_INTERPRET_MULTIMODAL:
        try:
            analysis, _ = await analyze_waste_photo(
                image=image_bytes,
                question=cleaned_query,
                history=parsed_history,
                detail="auto",
            )
        except Exception as exc:
            logger.exception("이미지 구조화 해석 중 예외 발생 | query=%r", cleaned_query)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="이미지·질의 해석 중 내부 오류가 발생했습니다.",
            ) from exc
        if not analysis.is_waste_related:
            msg = (
                analysis.clarification
                or "사진에서 분리배출 또는 폐기물 대상을 확인하지 못했습니다. 버리려는 물건이 잘 보이도록 다시 올려주세요."
            )
            non_waste = FinalAnswer(
                item="비폐기물 이미지",
                disposal_category="확인불가 (폐기물 미식별)",
                steps=[],
                warnings=[msg],
                citations=[],
                is_fallback=True,
            )
            return await translate_final_answer(non_waste, target_lang) if target_lang != "ko" else non_waste
        if analysis.clarification and not analysis.suggested_query.strip():
            clarify_ans = FinalAnswer(
                item="이미지·질의 확인",
                disposal_category="추가 정보 필요",
                steps=[analysis.clarification],
                warnings=[],
                citations=[],
                is_fallback=False,
            )
            return await translate_final_answer(clarify_ans, target_lang) if target_lang != "ko" else clarify_ans
        effective_query = analysis.suggested_query.strip() or cleaned_query
        pre_parsed = build_parsed_query_from_vision(
            analysis,
            region=region or "",
            facility=facility or "",
            query=effective_query,
        )
    elif image_bytes is not None or parsed_history:
        try:
            interpreted_q, clarification = await interpret_multimodal_query(
                cleaned_query,
                image=image_bytes,
                media_type=media_type,
                history=parsed_history,
            )
        except Exception as exc:
            logger.exception("멀티모달 질의 해석 중 예외 발생 | query=%r", cleaned_query)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="이미지·질의 해석 중 내부 오류가 발생했습니다.",
            ) from exc
        if clarification:
            clarify_ans = FinalAnswer(
                item="이미지·질의 확인",
                disposal_category="추가 정보 필요",
                steps=[clarification],
                warnings=[],
                citations=[],
                is_fallback=False,
            )
            return await translate_final_answer(clarify_ans, target_lang) if target_lang != "ko" else clarify_ans
        effective_query = interpreted_q
    else:
        effective_query = cleaned_query

    chat_req = ChatRequest(
        query=effective_query,
        region=region,
        facility=facility,
        session_id=session_id,
        history=chat_turns,
        lang=target_lang,
    )
    return await _execute_chat_request(
        chat_req,
        channel="vision",
        pre_parsed_query=pre_parsed,
        current_user=current_user,
    )


async def _stream_workflow_events(
    request: ChatRequest,
    started: float,
    channel: Literal["stream", "vision"] = "stream",
    emit_initial_status: bool = True,
    pre_parsed_query: ParsedQuery | None = None,
    current_user: dict[str, Any] | None = None,
):
    target_lang = resolve_target_language(request.lang, request.query)
    initial_state, region, facility, custom_space_name, custom_rules = _build_initial_state(
        request,
        pre_parsed_query=pre_parsed_query,
        current_user=current_user,
    )
    if emit_initial_status:
        yield _sse_event(
            "status",
            {"node": "start", "label": "질의를 분석하고 있습니다..."},
        )
    try:
        initial_state["user_query"] = await prepare_korean_query(initial_state["user_query"])
        app = await get_workflow_app()
        final_answer: FinalAnswer | None = None

        if hasattr(app, "astream"):
            async for update in app.astream(initial_state, stream_mode="updates"):
                for node_name, upd in update.items():
                    payload = build_stream_status_payload(node_name, upd)
                    if isinstance(upd, dict) and upd.get("final_answer") is not None:
                        final_answer = upd["final_answer"]
                    yield _sse_event("status", payload)
        else:
            result = await app.ainvoke(initial_state)
            final_answer = result.get("final_answer")

        if final_answer is None:
            yield _sse_event(
                "error",
                {"detail": "최종 답변이 생성되지 않았습니다."},
            )
            return

        if target_lang != "ko":
            final_answer = await translate_final_answer(final_answer, target_lang)

        elapsed_ms = (perf_counter() - started) * 1000.0
        _persist_turn_and_log(
            session_id=request.session_id,
            raw_query=request.query,
            region=region,
            facility=facility,
            answer=final_answer,
            custom_space_name=custom_space_name,
            custom_rules=custom_rules,
            elapsed_ms=elapsed_ms,
            channel=channel,
            user_id=current_user["id"] if current_user else None,
        )
        yield _sse_event("answer", final_answer.model_dump())
        yield _sse_event("done", {"ok": True})
    except Exception:
        logger.exception(
            "스트리밍 질의 처리 중 예외 발생 | region=%r facility=%r query=%r",
            region or "전국",
            facility or "공통",
            request.query,
        )
        yield _sse_event("error", {"detail": "질의 처리 중 내부 오류가 발생했습니다."})


@router.post("/chat/stream")
async def chat_stream_endpoint(
    request: ChatRequest,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> StreamingResponse:
    started = perf_counter()
    return StreamingResponse(
        _stream_workflow_events(
            request,
            started=started,
            channel="stream",
            current_user=current_user,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/vision/stream")
async def chat_vision_stream_endpoint(
    query: str = Form(default=""),
    region: str | None = Form(default=None),
    facility: str | None = Form(default=None),
    session_id: str | None = Form(default=None),
    history: str | None = Form(default=None),
    lang: str = Form(default="auto"),
    file: UploadFile | None = File(default=None),
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> StreamingResponse:
    started = perf_counter()
    cleaned_query, image_bytes, _media_type, parsed_history, chat_turns = await _parse_vision_inputs(
        query, history, file
    )
    target_lang = resolve_target_language(lang, cleaned_query)

    async def vision_event_generator():
        try:
            effective_query = cleaned_query
            pre_parsed: ParsedQuery | None = None
            if image_bytes is not None:
                yield _sse_event(
                    "status",
                    {"node": "vision_analyze", "label": "사진 속 품목과 분리배출 표시를 분석하고 있습니다..."},
                )
                analysis, image_meta = await analyze_waste_photo(
                    image=image_bytes,
                    question=cleaned_query,
                    history=parsed_history,
                    detail="auto",
                )
                yield _sse_event(
                    "vision",
                    {
                        "is_waste_related": analysis.is_waste_related,
                        "summary": analysis.summary,
                        "items": [item.model_dump() for item in analysis.items],
                        "suggested_query": analysis.suggested_query,
                        "image_meta": image_meta,
                    },
                )
                if not analysis.is_waste_related:
                    msg = (
                        analysis.clarification
                        or "사진에서 분리배출 또는 폐기물 대상을 확인하지 못했습니다. 버리려는 물건이 보이도록 다시 촬영해 주세요."
                    )
                    fallback = FinalAnswer(
                        item="비폐기물 이미지",
                        disposal_category="확인불가 (폐기물 미식별)",
                        steps=[],
                        warnings=[msg],
                        citations=[],
                        is_fallback=True,
                    )
                    if target_lang != "ko":
                        fallback = await translate_final_answer(fallback, target_lang)
                    yield _sse_event("answer", fallback.model_dump())
                    yield _sse_event("done", {"ok": True})
                    return
                if analysis.clarification and not analysis.suggested_query.strip():
                    clarify_ans = FinalAnswer(
                        item="이미지·질의 확인",
                        disposal_category="추가 정보 필요",
                        steps=[analysis.clarification],
                        warnings=[],
                        citations=[],
                        is_fallback=False,
                    )
                    if target_lang != "ko":
                        clarify_ans = await translate_final_answer(clarify_ans, target_lang)
                    yield _sse_event("answer", clarify_ans.model_dump())
                    yield _sse_event("done", {"ok": True})
                    return
                effective_query = analysis.suggested_query.strip() or cleaned_query
                pre_parsed = build_parsed_query_from_vision(
                    analysis,
                    region=region or "",
                    facility=facility or "",
                    query=effective_query,
                )
            elif parsed_history:
                yield _sse_event(
                    "status",
                    {"node": "vision_analyze", "label": "이전 대화 맥락을 정리하고 있습니다..."},
                )
                interpreted_q, clarification = await interpret_multimodal_query(
                    cleaned_query,
                    history=parsed_history,
                )
                if clarification:
                    clarify_ans = FinalAnswer(
                        item="질의 확인",
                        disposal_category="추가 정보 필요",
                        steps=[clarification],
                        warnings=[],
                        citations=[],
                        is_fallback=False,
                    )
                    if target_lang != "ko":
                        clarify_ans = await translate_final_answer(clarify_ans, target_lang)
                    yield _sse_event("answer", clarify_ans.model_dump())
                    yield _sse_event("done", {"ok": True})
                    return
                effective_query = interpreted_q

            chat_req = ChatRequest(
                query=effective_query,
                region=region,
                facility=facility,
                session_id=session_id,
                history=chat_turns,
                lang=target_lang,
            )
            async for chunk in _stream_workflow_events(
                chat_req,
                started=started,
                channel="vision",
                emit_initial_status=False,
                pre_parsed_query=pre_parsed,
                current_user=current_user,
            ):
                yield chunk
        except Exception:
            logger.exception("비전 스트리밍 처리 중 예외 발생 | query=%r", cleaned_query)
            yield _sse_event("error", {"detail": "이미지 질의 처리 중 내부 오류가 발생했습니다."})

    return StreamingResponse(
        vision_event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _assert_session_access(record: Any, current_user: dict[str, Any] | None) -> None:
    owner_id = getattr(record, "user_id", None)
    if owner_id is None:
        return
    if current_user is None or int(owner_id) != int(current_user["id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="해당 대화 기록에 접근할 권한이 없습니다.",
        )


@router.get("/sessions", response_model=SessionListResponse)
async def list_sessions_endpoint(
    q: str = Query(default=""),
    region: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> SessionListResponse:
    return SessionListResponse.model_validate(
        list_sessions(
            query=q,
            region=region,
            user_id=current_user["id"] if current_user else None,
            limit=limit,
            offset=offset,
        )
    )


@router.get("/sessions/{session_id}", response_model=SessionHistoryResponse)
async def get_session_endpoint(
    session_id: str,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> SessionHistoryResponse:
    record = get_session_record(session_id.strip())
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="세션을 찾을 수 없습니다.")
    _assert_session_access(record, current_user)
    return SessionHistoryResponse(
        session_id=record.session_id,
        title=record.title,
        region=record.region,
        facility=record.facility,
        custom_space_name=record.custom_space_name,
        custom_rules=record.custom_rules,
        turns=record.turns,
        updated_at=record.updated_at,
    )


@router.patch("/sessions/{session_id}", response_model=SessionHistoryResponse)
async def update_session_endpoint(
    session_id: str,
    request: SessionUpdateRequest,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> SessionHistoryResponse:
    existing = get_session_record(session_id.strip())
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="세션을 찾을 수 없습니다.")
    _assert_session_access(existing, current_user)
    record = update_session_title(session_id.strip(), request.title)
    return SessionHistoryResponse(
        session_id=record.session_id,
        title=record.title,
        region=record.region,
        facility=record.facility,
        custom_space_name=record.custom_space_name,
        custom_rules=record.custom_rules,
        turns=record.turns,
        updated_at=record.updated_at,
    )


@router.delete("/sessions/{session_id}")
async def delete_session_endpoint(
    session_id: str,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> dict[str, bool]:
    existing = get_session_record(session_id.strip())
    if existing is not None:
        _assert_session_access(existing, current_user)
    return {"deleted": delete_session_record(session_id.strip())}


@router.get("/history", response_model=ChatHistoryListResponse)
async def list_chat_history_endpoint(
    session_id: str | None = Query(default=None),
    q: str = Query(default=""),
    region: str | None = Query(default=None),
    channel: Literal["chat", "stream", "vision"] | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> ChatHistoryListResponse:
    return ChatHistoryListResponse.model_validate(
        list_chat_history(
            session_id=session_id,
            query=q,
            region=region,
            channel=channel,
            user_id=current_user["id"] if current_user else None,
            limit=limit,
            offset=offset,
        )
    )


@router.get("/history/{log_id}", response_model=ChatHistoryItemResponse)
async def get_chat_history_item_endpoint(log_id: int) -> ChatHistoryItemResponse:
    item = get_chat_history_item(log_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="상담 기록을 찾을 수 없습니다.")
    return ChatHistoryItemResponse.model_validate(item)


@router.delete("/history/{log_id}")
async def delete_chat_history_item_endpoint(log_id: int) -> dict[str, bool]:
    return {"deleted": delete_chat_history_item(log_id)}


@router.post("/sessions/{session_id}/custom-rules", response_model=CustomRulesResponse)
@router.put("/sessions/{session_id}/custom-rules", response_model=CustomRulesResponse)
async def upsert_custom_rules_endpoint(
    session_id: str,
    request: CustomRulesRequest,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> CustomRulesResponse:
    existing = get_session_record(session_id.strip())
    if existing is not None:
        _assert_session_access(existing, current_user)
    record = set_session_custom_rules(
        session_id=session_id,
        rules=request.rules,
        space_name=request.space_name,
        user_id=current_user["id"] if current_user else None,
    )
    if current_user is not None:
        update_user_preferences(
            current_user["id"],
            custom_space_name=request.space_name or "",
            custom_rules=request.rules,
        )
    return CustomRulesResponse(
        session_id=record.session_id,
        space_name=record.custom_space_name,
        rules=record.custom_rules,
        rule_count=len(record.custom_rules),
    )


@router.get("/sessions/{session_id}/custom-rules", response_model=CustomRulesResponse)
async def get_custom_rules_endpoint(
    session_id: str,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> CustomRulesResponse:
    sid = session_id.strip()
    record = get_session_record(sid)
    if record is None:
        if current_user is not None:
            return CustomRulesResponse(
                session_id=sid,
                space_name=current_user.get("custom_space_name"),
                rules=list(current_user.get("custom_rules") or []),
                rule_count=len(current_user.get("custom_rules") or []),
            )
        return CustomRulesResponse(session_id=sid, space_name=None, rules=[], rule_count=0)
    _assert_session_access(record, current_user)
    space_name = record.custom_space_name
    rules = list(record.custom_rules)
    if not rules and current_user is not None:
        space_name = space_name or current_user.get("custom_space_name")
        rules = list(current_user.get("custom_rules") or [])
    return CustomRulesResponse(
        session_id=record.session_id,
        space_name=space_name,
        rules=rules,
        rule_count=len(rules),
    )


@router.delete("/sessions/{session_id}/custom-rules")
async def delete_custom_rules_endpoint(
    session_id: str,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> dict[str, bool]:
    existing = get_session_record(session_id.strip())
    if existing is not None:
        _assert_session_access(existing, current_user)
    deleted = clear_session_custom_rules(session_id)
    if current_user is not None:
        update_user_preferences(
            current_user["id"],
            custom_space_name="",
            custom_rules=[],
        )
    return {"deleted": deleted}


@router.post("/auth/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def auth_register_endpoint(request: AuthRegisterRequest) -> AuthTokenResponse:
    init_db()
    try:
        res = register_local_user(
            email=request.email,
            password=request.password,
            nickname=request.nickname,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return AuthTokenResponse.model_validate(res)


@router.post("/auth/login", response_model=AuthTokenResponse)
async def auth_login_endpoint(request: AuthLoginRequest) -> AuthTokenResponse:
    init_db()
    try:
        res = authenticate_local_user(email=request.email, password=request.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    return AuthTokenResponse.model_validate(res)


@router.get("/auth/me", response_model=UserProfileResponse)
async def auth_me_endpoint(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> UserProfileResponse:
    return UserProfileResponse.model_validate(current_user)


@router.patch("/auth/me/preferences", response_model=UserProfileResponse)
async def auth_update_preferences_endpoint(
    request: UserPreferencesUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> UserProfileResponse:
    updated = update_user_preferences(
        current_user["id"],
        nickname=request.nickname,
        province=request.province,
        district=request.district,
        neighborhood=request.neighborhood,
        custom_space_name=request.custom_space_name,
        custom_rules=request.custom_rules,
    )
    return UserProfileResponse.model_validate(updated)


@router.post("/auth/sessions/claim")
async def auth_claim_sessions_endpoint(
    request: ClaimSessionsRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, int]:
    claimed = claim_guest_sessions(current_user["id"], request.session_ids)
    return {"claimed_count": claimed}


@router.post("/auth/kakao/start", response_model=KakaoStartResponse)
async def kakao_start_endpoint(request: Request) -> KakaoStartResponse:
    init_db()
    callback_url = str(request.url_for("kakao_callback_endpoint"))
    try:
        res = create_kakao_authorize_state(redirect_uri=callback_url)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return KakaoStartResponse.model_validate(res)


@router.post("/auth/kakao/link/start", response_model=KakaoStartResponse)
async def kakao_link_start_endpoint(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> KakaoStartResponse:
    init_db()
    callback_url = str(request.url_for("kakao_callback_endpoint"))
    try:
        res = create_kakao_authorize_state(
            redirect_uri=callback_url,
            link_user_id=current_user["id"],
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return KakaoStartResponse.model_validate(res)


@router.delete("/auth/kakao/link", response_model=UserProfileResponse)
async def kakao_unlink_endpoint(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> UserProfileResponse:
    init_db()
    try:
        updated = unlink_kakao_account(current_user["id"])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return UserProfileResponse.model_validate(updated)


@router.get("/auth/kakao/callback", name="kakao_callback_endpoint", response_class=HTMLResponse)
async def kakao_callback_endpoint(
    state: str = Query(default=""),
    code: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
) -> HTMLResponse:
    init_db()
    ok, message = await complete_kakao_callback(
        state=state,
        code=code,
        error=error,
        error_description=error_description,
    )
    safe_msg = html.escape(message)
    badge = "✅ 카카오 로그인 완료" if ok else "⚠️ 카카오 로그인 실패"
    accent = "#2F6B57" if ok else "#B91C1C"
    body = f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Re:Cycle All - 카카오 로그인</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; background: #F6FAF7; display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 20px; }}
    .card {{ background: #fff; border: 2px solid {accent}; border-radius: 16px; padding: 28px; max-width: 420px; text-align: center; box-shadow: 0 8px 24px rgba(0,0,0,0.08); }}
    h1 {{ font-size: 20px; color: {accent}; margin: 0 0 12px; }}
    p {{ font-size: 15px; color: #334155; line-height: 1.5; margin: 0 0 16px; }}
    small {{ color: #64748B; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{badge}</h1>
    <p>{safe_msg}</p>
    <small>이 브라우저 창을 닫고 Re:Cycle All 앱으로 돌아가 주세요.</small>
  </div>
  <script>setTimeout(function() {{ try {{ window.close(); }} catch (e) {{}} }}, 1500);</script>
</body>
</html>"""
    return HTMLResponse(content=body, status_code=status.HTTP_200_OK)


@router.get("/auth/kakao/status/{state}", response_model=KakaoStatusResponse)
async def kakao_status_endpoint(state: str) -> KakaoStatusResponse:
    init_db()
    return KakaoStatusResponse.model_validate(get_kakao_login_status(state))


@router.get("/meta/regions", response_model=RegionMetaResponse)
async def meta_regions_endpoint(
    domain: Literal["all", "disposal", "종량제봉투", "납부필증", "대형폐기물"] = Query(default="all"),
) -> RegionMetaResponse:
    return get_region_metadata(domain=domain)


@router.get("/meta/facilities", response_model=FacilityMetaResponse)
async def meta_facilities_endpoint() -> FacilityMetaResponse:
    return get_facility_metadata()


@router.get("/meta/options", response_model=FrontendOptionsResponse)
async def meta_options_endpoint() -> FrontendOptionsResponse:
    return get_frontend_options()


@router.get("/price/filters", response_model=PriceFiltersResponse)
async def price_filters_endpoint(
    domain: Literal["종량제봉투", "납부필증", "대형폐기물"] = Query(default="대형폐기물"),
    region: str | None = Query(default=None),
    query: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
) -> PriceFiltersResponse:
    return get_price_filters(domain=domain, region=region, query=query, limit=limit)


@router.post("/price/lookup", response_model=PriceLookupResponse)
async def price_lookup_endpoint(request: PriceLookupRequest) -> PriceLookupResponse:
    return execute_structured_price_lookup(request)


@router.get("/meta/neighborhoods", response_model=NeighborhoodMetaResponse)
async def meta_neighborhoods_endpoint(
    province: str = Query(..., min_length=1),
    district: str = Query(..., min_length=1),
) -> NeighborhoodMetaResponse:
    neighborhoods = list_neighborhoods(province=province, district=district)
    return NeighborhoodMetaResponse(
        province=province.strip(),
        district=district.strip(),
        total=len(neighborhoods),
        neighborhoods=neighborhoods,
    )


@router.get("/meta/reverse-geocode", response_model=ReverseGeocodeResponse)
async def reverse_geocode_endpoint(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
) -> ReverseGeocodeResponse:
    init_db()
    return ReverseGeocodeResponse.model_validate(await reverse_geocode_coords(lat, lng))


@router.get("/schedule", response_model=RegionScheduleResponse)
async def schedule_endpoint(
    province: str = Query(default=""),
    district: str = Query(default=""),
    neighborhood: str = Query(default=""),
    region: str | None = Query(default=None),
) -> RegionScheduleResponse:
    data = get_region_schedule(
        province=province,
        district=district,
        neighborhood=neighborhood,
        region=region,
    )
    if not data["district"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="province/district 또는 region(예: '서울특별시 강남구')을 입력해 주세요.",
        )
    return RegionScheduleResponse.model_validate(data)


@router.get("/catalog/items", response_model=ItemCatalogResponse)
async def catalog_items_endpoint(
    category: str | None = Query(default=None),
    query: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=500),
) -> ItemCatalogResponse:
    return ItemCatalogResponse.model_validate(
        search_items(category=category, query=query, limit=limit)
    )


@router.get("/catalog/marks", response_model=RecycleMarksResponse)
async def catalog_marks_endpoint(
    group: str | None = Query(default=None),
) -> RecycleMarksResponse:
    return RecycleMarksResponse.model_validate(get_recycle_marks(group=group))


@router.get("/catalog/faqs", response_model=FaqListResponse)
async def catalog_faqs_endpoint(
    query: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
) -> FaqListResponse:
    return FaqListResponse.model_validate(search_faqs(query=query, limit=limit))


@router.get("/catalog/evaluation", response_model=EvaluationSummaryResponse)
async def catalog_evaluation_endpoint() -> EvaluationSummaryResponse:
    return EvaluationSummaryResponse.model_validate(get_team_evaluation())


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def submit_feedback_endpoint(
    request: FeedbackRequest,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> FeedbackResponse:
    saved = submit_feedback(
        session_id=request.session_id,
        query=request.query,
        answer_summary=request.answer_summary,
        rating=request.rating,
        comment=request.comment,
        region=request.region,
        is_fallback=request.is_fallback,
        user_id=current_user["id"] if current_user else None,
    )
    return FeedbackResponse.model_validate(saved)


@router.get("/admin/feedback", response_model=FeedbackListResponse)
async def admin_feedback_endpoint(
    rating: Literal["helpful", "unhelpful"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> FeedbackListResponse:
    return FeedbackListResponse.model_validate(list_feedback(rating=rating, limit=limit))


def _verify_admin_api_key(x_admin_key: str | None) -> None:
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


@router.get("/admin/metrics", response_model=AdminMetricsResponse)
async def admin_metrics_endpoint(
    recent_limit: int = Query(default=20, ge=1, le=100),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> AdminMetricsResponse:
    _verify_admin_api_key(x_admin_key)
    return AdminMetricsResponse.model_validate(get_admin_metrics(recent_limit=recent_limit))


@router.get("/collection-points/nearby", response_model=NearbyCollectionPointsResponse)
async def nearby_collection_points_endpoint(
    category: str | None = Query(default=None, description="의류수거함, 폐건전지, 폐의약품, 폐형광등, 소형가전, 종이팩"),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    region: str | None = Query(default=None, description="시·도 또는 시·군·구 (예: 서울특별시 강남구)"),
    dong: str | None = Query(default=None, description="읍·면·동 이름 (예: 역삼동)"),
    radius_m: int = Query(default=2000, ge=100, le=20000),
    limit: int = Query(default=20, ge=1, le=200),
    include_external: bool = Query(default=True),
    lang: str = Query(default="ko", description="안내 문구 언어 (ko, en, zh-CN, zh-TW, vi, th, ja, uz, ru)"),
) -> NearbyCollectionPointsResponse:
    init_db()
    result = await search_nearby_collection_points(
        category=category,
        lat=lat,
        lng=lng,
        region=region,
        dong=dong,
        radius_m=radius_m,
        limit=limit,
        include_external=include_external,
    )
    target_lang = resolve_target_language(lang, region or dong or "")
    if target_lang not in {"ko", "auto"} and result.get("guidance"):
        result["guidance"] = await translate_text_list(list(result["guidance"]), target_lang)
    return NearbyCollectionPointsResponse.model_validate(result)


@router.post(
    "/collection-points",
    response_model=CollectionPointItem,
    status_code=status.HTTP_201_CREATED,
)
async def create_collection_point_endpoint(
    request: CollectionPointCreateRequest,
) -> CollectionPointItem:
    init_db()
    saved = upsert_collection_point(
        category=request.category,
        name=request.name,
        address=request.address,
        sido=request.sido,
        sigungu=request.sigungu,
        dong=request.dong,
        lat=request.lat,
        lng=request.lng,
        operating_hours=request.operating_hours,
        phone=request.phone,
        source="manual",
        note=request.note,
    )
    return CollectionPointItem.model_validate(saved)


@router.post("/collection-points/import", response_model=CollectionPointImportResponse)
async def import_collection_points_endpoint(
    file: UploadFile = File(...),
    default_category: str | None = Form(default=None),
) -> CollectionPointImportResponse:
    init_db()
    content = await file.read()
    if not content.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="비어 있는 CSV 파일입니다.",
        )
    summary = import_collection_points_from_csv(
        content,
        default_category=default_category,
        source="public_csv",
    )
    return CollectionPointImportResponse.model_validate(summary)


@router.delete("/collection-points/{point_id}")
async def delete_collection_point_endpoint(point_id: int) -> dict[str, bool]:
    init_db()
    deleted = delete_collection_point(point_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"수거장소 ID({point_id})를 찾을 수 없습니다.",
        )
    return {"deleted": True}


from src.api.space_inquiry_routes import space_inquiry_router  # noqa: E402

router.include_router(space_inquiry_router)