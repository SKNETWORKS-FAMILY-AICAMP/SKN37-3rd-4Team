"""Translate Streamlit requests into the team's existing LangGraph state."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from functools import lru_cache
from time import perf_counter

import data_loader as dl
from src.services.schedule_service import (
    SCHEDULE_QUERY_RE as SCHEDULE_QUERY,
    department_contacts,
    match_region_from_text,
)
from src.services.vision_service import (
    FORMATS,
    MAX_IMAGE_MB,
    analyze_waste_photo,
    build_parsed_query_from_vision,
    interpret_multimodal_query,
    validate_photo,
)

LOGGER = logging.getLogger(__name__)
FEE_QUERY = re.compile(r"수수료|비용|스티커\s*값|얼마(?:야|예요|인가|\s*[?？]|$)")


class ConfigurationError(Exception):
    pass


def _response(answer: str, **updates) -> dict:
    return {
        "answer": answer, "citations": [], "evidence": [], "clarification": None,
        "tokens": None, "status": "answered", **updates,
    }


def _clarify(question: str) -> dict:
    return _response(question, clarification=question, status="clarify")


def _matching_region(question: str, selected: dict, schedule, extra_regions=None) -> dict:
    return match_region_from_text(question, selected, schedule, extra_regions)


def _structured_price_response(question: str, region: dict) -> dict | None:
    """저장소의 정제된 종량제·납부필증·대형폐기물 가격 조회 서비스를 호출합니다."""
    from src.services.price_lookup import format_price_result_as_final_answer, lookup_price

    region_hint = " ".join(
        region.get(key, "") for key in ("province", "district") if region.get(key)
    ).strip()
    price_res = lookup_price(question, user_region=region_hint or None)
    if price_res.status == "needs_clarification" and not price_res.region:
        if region.get("district") or price_res.clarification_questions:
            return _clarify(price_res.message)
        return _clarify("어느 시·군·구 기준인가요? 상단에서 지역을 설정하거나 질문에 시·도와 시·군·구를 적어 주세요.")

    ans = format_price_result_as_final_answer(price_res)
    parts = [f"**{ans.item} · {ans.disposal_category}**"]
    if ans.steps:
        parts.append("\n".join(f"- {step}" for step in ans.steps))
    if ans.warnings:
        parts.append("\n".join(f"- {warning}" for warning in ans.warnings))
    if ans.local_or_facility_note:
        parts.append(ans.local_or_facility_note)

    citations = [citation.model_dump() for citation in ans.citations]
    if price_res.status == "needs_clarification":
        return (
            _clarify("\n\n".join(parts))
            if citations == []
            else _response(
                "\n\n".join(parts),
                citations=citations,
                clarification=price_res.message,
                status="clarify",
                _final_answer=ans,
            )
        )
    status = "answered" if price_res.status == "found" else "unavailable"
    return _response("\n\n".join(parts), citations=citations, status=status, _final_answer=ans)


def _nearby_collection_response(question: str, selected: dict) -> dict | None:
    from src.services.collection_point_service import (
        detect_collection_category,
        is_collection_location_query,
        search_nearby_collection_points_sync,
    )

    if not is_collection_location_query(question):
        return None

    category = detect_collection_category(question)
    region = dict(selected or {})
    try:
        region = _matching_region(question, region, dl.load_schedule())
    except (OSError, ValueError, KeyError):
        pass

    dong_match = re.search(r"([가-힣0-9]+(?:동|읍|면))\b", question)
    explicit_dong = dong_match.group(1) if dong_match else ""
    if not region.get("district") and not explicit_dong:
        return _clarify("어느 시·군·구(또는 읍·면·동) 기준인가요? 상단에서 지역을 설정하거나 질문에 지역명을 적어 주세요.")

    region_text = " ".join(
        str(region.get(k) or "").strip() for k in ("province", "district") if region.get(k)
    ).strip()
    dong_text = explicit_dong or str(region.get("neighborhood") or "").strip()

    res = search_nearby_collection_points_sync(
        category=category,
        region=region_text or None,
        dong=dong_text or None,
        radius_m=2500,
        limit=8,
    )
    title_target = category or "전용 수거장소"
    area_label = " ".join(part for part in (region_text, dong_text) if part).strip() or "주변"
    lines = [f"**{area_label} {title_target} 안내**"]

    items = res.get("items") or []
    if items:
        for entry in items[:8]:
            dist_part = f" ({entry['distance_m']}m)" if entry.get("distance_m") is not None else ""
            addr_part = f" · {entry['address']}" if entry.get("address") else ""
            phone_part = f" · ☎ {entry['phone']}" if entry.get("phone") else ""
            note_part = f"\n  - {entry['note']}" if entry.get("note") else ""
            lines.append(f"- **{entry['name']}**{dist_part} [{entry['category']}]{addr_part}{phone_part}{note_part}")
    else:
        lines.append("- 등록된 세부 수거함 위치가 아직 없어 공식 거점 기준으로 안내합니다.")

    for guide in res.get("guidance") or []:
        lines.append(f"- {guide}")

    if res.get("map_search_url"):
        lines.append(f"- [카카오맵에서 '{area_label} {title_target}' 검색하기]({res['map_search_url']})")

    citations = [
        {"title": entry["name"], "doc_id": entry.get("address") or entry["category"], "source_type": "collection_point"}
        for entry in items[:5]
    ]
    return _response("\n\n".join(lines), citations=citations, status="answered")


def _local_response(question: str, selected: dict) -> dict | None:
    # Schedule snapshots and referrals come directly from the source CSV.
    from src.services.price_lookup import is_price_query

    if nearby := _nearby_collection_response(question, selected):
        return nearby

    is_fee = bool(FEE_QUERY.search(question) or is_price_query(question))
    if not (is_fee or SCHEDULE_QUERY.search(question)):
        return None
    if is_fee:
        fees = None
        extra_regions = None
        try:
            fees = dl.team_table("bulky_waste_fee.csv")
            extra_regions = dl.fee_regions(fees)
        except (OSError, ValueError, KeyError):
            return _structured_price_response(question, selected)
    else:
        fees = None
        extra_regions = None
    try:
        schedule = dl.load_schedule()
    except (OSError, ValueError, KeyError):
        LOGGER.exception("지역 안내 데이터 조회 실패")
        return _response("지역 안내 데이터를 불러올 수 없습니다.", status="error")
    region = _matching_region(question, selected, schedule, extra_regions)
    if not region.get("district"):
        return _clarify("어느 시·군·구 기준인가요? 상단에서 지역을 설정하거나 질문에 시·도와 시·군·구를 적어 주세요.")

    rows = dl.region_rows(schedule, region)
    region_text = " ".join(value for value in region.values() if value)
    contact = department_contacts(rows)
    citations = [{"title": dl.SCHEDULE_SOURCE, "doc_id": region_text, "source_type": "local_schedule"}] if not rows.empty else []
    if is_fee:
        if fees is not None and extra_regions is not None:
            matches = dl.fee_matches(fees, region, question)
            if not matches.empty:
                lines = [f"**{region_text} 대형폐기물 수수료**"]
                sources = []
                for item, size, amount, office, date in matches.head(12).itertuples(index=False, name=None):
                    lines.append(f"- {item} · {size or '규격 확인 필요'} · {int(float(amount)):,}원 · 기준일 {date or '미등록'}")
                    source = {"title": office or "전국 대형폐기물 수수료 표준데이터", "doc_id": f"{item} · {date}", "source_type": "local_fee"}
                    if source not in sources:
                        sources.append(source)
                if len(matches) > 12:
                    lines.append(f"조회 결과 {len(matches)}건 중 12건입니다.")
                clarification = None
                if len(matches) > 1:
                    clarification = "어떤 규격인가요? 예를 들어 소파의 좌석 수를 알려주세요."
                    lines.append(clarification)
                lines.append("신고할 때는 관할 지자체에서 규격과 적용 금액을 확인해 주세요.")
                return _response("\n\n".join(lines), citations=sources, clarification=clarification,
                                 status="clarify" if clarification else "answered")
        answer = (
            f"**{region_text}**의 수수료표에서 질문에 해당하는 금액을 확인하지 못했습니다. "
            "정확한 품목명과 규격을 알려주시거나 관할 지자체 대형폐기물 신고 창구에서 확인해 주세요."
        )
        if contact:
            answer += "\n\n생활폐기물 담당 부서 · " + " / ".join(contact[:3])
        return _response(answer, citations=citations, status="unavailable")

    now = datetime.now(dl.SEOUL)
    lines = [f"**{region_text} 정기 배출 일정**"]
    checked = False
    requested = {
        prefix for prefix, label in dl.KINDS.items()
        if prefix in question or label in question or prefix == "음식물쓰레기" and "음식물" in question
    }
    for prefix, label in dl.KINDS.items():
        if requested and prefix not in requested:
            continue
        info = dl.kind_schedule(rows, prefix, now)
        checked |= info is not None
        detail = f"{info['days']} · {info['time']} · 다음 일정 {info['next']}" if info else "확인 필요"
        lines.append(f"- {label} · {detail}")
    exceptions = dl.non_collection_days(rows)
    if exceptions:
        lines.append("\n미수거일 원문 · " + " / ".join(exceptions[:4]))
    if not checked and not region.get("neighborhood") and any(rows["동"]):
        followup = "어느 읍·면·동 기준인가요? 상단에서 세부 지역을 선택해 주세요."
        return _response("\n".join(lines) + "\n\n" + followup, citations=citations, clarification=followup, status="clarify")
    lines.append("\n공휴일과 임시 변경은 지역 공지를 확인해 주세요.")
    return _response("\n".join(lines), citations=citations, status="answered" if checked else "unavailable")


@lru_cache(maxsize=1)
def _workflow():
    from src.graph.workflow import build_workflow

    return build_workflow()


def _emit_status(on_status, label: str) -> None:
    if on_status is not None and label:
        on_status(label)


def _format_final_answer(answer: Any, region_text: str, retrieved_chunks: list[Any]) -> dict:
    parts = [f"**{answer.item} · {answer.disposal_category}**"]
    if answer.steps:
        parts.append("\n".join(f"{i}. {step}" for i, step in enumerate(answer.steps, start=1)))
    if answer.warnings:
        parts.append("\n".join(f"- {warning}" for warning in answer.warnings))
    if answer.local_or_facility_note and region_text:
        parts.append(answer.local_or_facility_note)
    return _response(
        "\n\n".join(parts),
        citations=[citation.model_dump() for citation in answer.citations],
        evidence=[
            {"title": chunk.title, "doc_id": chunk.doc_id, "excerpt": chunk.content[:450]}
            for chunk in retrieved_chunks
        ],
        status="unavailable" if answer.is_fallback else "answered",
        _final_answer=answer,
    )


async def _stream_via_sse(
    base_url: str,
    question: str,
    region_text: str,
    history: list,
    on_status=None,
    session_id: str | None = None,
    lang: str = "auto",
) -> dict:
    """FastAPI /api/v1/chat/stream SSE 엔드포인트에서 진행 상태와 최종 답변을 수신합니다."""
    import json

    import httpx

    from src.schemas.response import FinalAnswer

    url = f"{base_url.rstrip('/')}/api/v1/chat/stream"
    payload: dict[str, Any] = {
        "query": question,
        "region": region_text or None,
        "lang": lang or "auto",
        "history": [
            {"role": m["role"], "content": m["content"]}
            for m in history[-6:]
            if m.get("role") in {"user", "assistant"} and m.get("content")
        ],
    }
    if session_id:
        payload["session_id"] = session_id

    final_answer: FinalAnswer | None = None
    event_name = ""
    async with httpx.AsyncClient(timeout=60.0) as http_client:
        async with http_client.stream("POST", url, json=payload) as resp:
            resp.raise_for_status()
            async for raw_line in resp.aiter_lines():
                line = raw_line.strip()
                if line.startswith("event:"):
                    event_name = line.removeprefix("event:").strip()
                elif line.startswith("data:"):
                    data = json.loads(line.removeprefix("data:").strip())
                    if event_name == "status":
                        label = str(data.get("label") or "").strip()
                        if data.get("node") == "retrieve_docs" and "doc_count" in data:
                            label = f"{label} ({data['doc_count']}건)"
                        _emit_status(on_status, label)
                    elif event_name == "answer":
                        final_answer = FinalAnswer.model_validate(data)
                    elif event_name == "error":
                        raise RuntimeError(str(data.get("detail") or "SSE 스트리밍 오류가 발생했습니다."))

    if final_answer is None:
        raise RuntimeError("SSE 응답에서 최종 답변을 수신하지 못했습니다.")
    formatted = _format_final_answer(final_answer, region_text, [])
    if session_id:
        formatted["_remote_persisted"] = True
    return formatted


async def _request(
    question: str,
    region: dict,
    image: bytes | None,
    media_type: str | None,
    history: list,
    on_status=None,
    session_id: str | None = None,
    lang: str = "auto",
    user_id: int | None = None,
) -> dict:
    from configs.settings import settings
    from src.api.routes import build_stream_status_payload
    from src.graph.nodes.guard_node import looks_obviously_ood
    from src.rag.vector_store import require_populated_collection
    from src.utils.llm_factory import request_openai_client

    api_base_url = (getattr(settings, "api_base_url", None) or "").strip()
    if api_base_url and image is None:
        _emit_status(on_status, "질의를 분석하고 있습니다...")
        resolved = region
        try:
            resolved = _matching_region(question, region, dl.load_schedule())
        except (OSError, ValueError, KeyError):
            pass
        region_text = " ".join(resolved.get(key, "") for key in ("province", "district")).strip() if resolved.get("district") else ""
        return await _stream_via_sse(
            api_base_url,
            question,
            region_text,
            history,
            on_status=on_status,
            session_id=session_id,
            lang=lang,
        )

    if not settings.openai_api_key.strip() or settings.openai_api_key.startswith("sk-your"):
        raise ConfigurationError("AI 상담을 시작하려면 OpenAI API 키를 설정해 주세요.")

    with_context = image is not None or bool(history)
    if not with_context and not looks_obviously_ood(question):
        require_populated_collection()

    pre_parsed = None
    async with request_openai_client() as client:
        if image is not None:
            _emit_status(on_status, "사진 속 품목과 분리배출 표시를 분석하고 있습니다...")
            analysis, _ = await analyze_waste_photo(
                image=image,
                question=question,
                history=history,
                detail="auto",
                client=client,
            )
            if not analysis.is_waste_related:
                msg = (
                    analysis.clarification
                    or "사진에서 분리배출 또는 폐기물 대상을 확인하지 못했습니다. 버리려는 물건이 보이도록 다시 촬영해 주세요."
                )
                return _response(msg, status="unavailable")
            if analysis.clarification and not analysis.suggested_query.strip():
                return _clarify(analysis.clarification)
            question = analysis.suggested_query.strip() or question
            if local := _local_response(question, region):
                return local
            require_populated_collection()
            pre_parsed = build_parsed_query_from_vision(
                analysis,
                region=" ".join(region.get(k, "") for k in ("province", "district")).strip()
                if region.get("district")
                else "",
                query=question,
            )
        elif with_context:
            _emit_status(on_status, "대화 맥락을 정리하고 있습니다...")
            interpreted_q, clarification = await interpret_multimodal_query(
                question,
                history=history,
                client=client,
            )
            if clarification:
                return _clarify(clarification)
            question = interpreted_q or question
            if local := _local_response(question, region):
                return local
            require_populated_collection()

        resolved = region
        try:
            resolved = _matching_region(question, region, dl.load_schedule())
        except (OSError, ValueError, KeyError):
            LOGGER.warning("질의에 명시된 지역을 일정 데이터에서 확인하지 못했습니다.")
        region_text = " ".join(resolved.get(key, "") for key in ("province", "district")).strip() if resolved.get("district") else ""
        rules_info = (
            get_ui_custom_rules(session_id or "", user_id=user_id)
            if (session_id or user_id is not None)
            else {"space_name": "", "rules": []}
        )
        initial_state = {
            "user_query": question,
            "user_region": region_text,
            "user_facility": "",
            "custom_space_name": rules_info.get("space_name") or "",
            "custom_rules": list(rules_info.get("rules") or []),
            "restrict_retrieval_region": True,
            "retry_count": 0,
            "retrieved_chunks": [],
            "mcp_results": [],
        }
        if pre_parsed is not None:
            pre_parsed.region = region_text or "전국"
            pre_parsed.needs_mcp = bool(region_text)
            initial_state["parsed_query"] = pre_parsed

        _emit_status(on_status, "질의를 분석하고 있습니다...")
        wf = _workflow()
        if hasattr(wf, "astream"):
            final_answer = None
            retrieved_chunks: list = []
            async for update in wf.astream(initial_state, stream_mode="updates"):
                for node_name, upd in update.items():
                    payload = build_stream_status_payload(node_name, upd)
                    label = payload["label"]
                    if node_name == "retrieve_docs" and "doc_count" in payload:
                        label = f"{label} ({payload['doc_count']}건)"
                    _emit_status(on_status, label)
                    if isinstance(upd, dict):
                        if "retrieved_chunks" in upd:
                            retrieved_chunks = upd.get("retrieved_chunks") or []
                        if upd.get("final_answer") is not None:
                            final_answer = upd["final_answer"]
            if final_answer is None:
                raise RuntimeError("스트리밍 실행 후 최종 답변이 생성되지 않았습니다.")
            return _format_final_answer(final_answer, region_text, retrieved_chunks)

        state = await wf.ainvoke(initial_state)

    return _format_final_answer(
        state["final_answer"],
        region_text,
        state.get("retrieved_chunks", []),
    )


def _region_text_from_dict(region: dict | None) -> str:
    if not region:
        return ""
    return " ".join(
        str(region.get(key) or "").strip() for key in ("province", "district") if region.get(key)
    ).strip()


def _build_final_answer_for_log(question: str, result: dict, final_answer: Any = None):
    from src.schemas.response import Citation, FinalAnswer

    if isinstance(final_answer, FinalAnswer):
        return final_answer

    citations = []
    for raw_c in result.get("citations") or []:
        if isinstance(raw_c, Citation):
            citations.append(raw_c)
        elif isinstance(raw_c, dict):
            citations.append(
                Citation(
                    doc_id=str(raw_c.get("doc_id") or ""),
                    title=str(raw_c.get("title") or ""),
                    source_type=str(raw_c.get("source_type") or "ui"),
                )
            )

    status = str(result.get("status") or "answered")
    category = (
        "추가 확인 필요"
        if status == "clarify"
        else ("안내 불가" if status == "unavailable" else "지역/요금 안내")
    )
    clean_q = (question or "").strip() or "사진 문의"
    answer_text = str(result.get("answer") or "").strip()
    return FinalAnswer(
        item=clean_q[:40],
        disposal_category=category,
        steps=[answer_text] if answer_text else [],
        warnings=[],
        local_or_facility_note=None,
        citations=citations,
        is_fallback=(status == "unavailable"),
    )


def _persist_ui_turn(
    session_id: str,
    question: str,
    region: dict | None,
    result: dict,
    final_answer: Any,
    elapsed_ms: float,
    channel: str,
    user_id: int | None = None,
) -> None:
    """Streamlit 채팅 턴과 로그를 SQLite 세션/이력 DB에 저장합니다."""
    from src.services.analytics_service import record_chat_log
    from src.services.database import init_db
    from src.services.session_store import record_session_turn

    init_db()
    region_text = _region_text_from_dict(region) or None
    ans = _build_final_answer_for_log(question, result, final_answer)
    raw_query = (question or "").strip() or "(사진 첨부)"
    record_session_turn(session_id, raw_query, region_text, None, ans, user_id=user_id)
    record_chat_log(
        session_id=session_id,
        query=raw_query,
        region=region_text,
        facility=None,
        answer=ans,
        elapsed_ms=elapsed_ms,
        channel="vision" if channel == "vision" else "chat",
        user_id=user_id,
    )


def _format_saved_answer_markdown(answer_data: dict | None, region_text: str, fallback_text: str = "") -> str:
    if not isinstance(answer_data, dict):
        return fallback_text
    steps = [str(s) for s in (answer_data.get("steps") or []) if str(s).strip()]
    warnings = [str(w) for w in (answer_data.get("warnings") or []) if str(w).strip()]
    note = str(answer_data.get("local_or_facility_note") or "").strip()
    category = str(answer_data.get("disposal_category") or "").strip()
    if (
        len(steps) == 1
        and not warnings
        and not note
        and (steps[0].startswith("**") or category in {"추가 확인 필요", "안내 불가", "지역/요금 안내"})
    ):
        return steps[0]

    item = str(answer_data.get("item") or "").strip()
    header = f"**{item} · {category}**" if (item or category) else ""
    parts = [header] if header else []
    if steps:
        parts.append("\n".join(f"{i}. {step}" for i, step in enumerate(steps, start=1)))
    if warnings:
        parts.append("\n".join(f"- {warning}" for warning in warnings))
    if note and (region_text or "수거함" in note):
        parts.append(note)
    return "\n\n".join(parts) or fallback_text


def list_ui_sessions(
    query: str = "",
    limit: int = 20,
    user_id: int | None = None,
) -> list[dict]:
    """Streamlit 채팅 기록 팝오버에 표시할 저장된 세션 목록을 반환합니다."""
    try:
        from src.services.database import init_db
        from src.services.session_store import list_sessions

        init_db()
        res = list_sessions(query=query, user_id=user_id, limit=limit)
        return list(res.get("items") or [])
    except Exception:
        LOGGER.exception("저장된 세션 목록 조회 실패")
        return []


def load_ui_session_messages(session_id: str) -> tuple[str | None, list[dict]]:
    """저장된 세션의 대화 내역을 Streamlit 메시지 포맷 목록으로 복원합니다."""
    sid = (session_id or "").strip()
    if not sid:
        return None, []
    try:
        from src.services.analytics_service import list_chat_history
        from src.services.database import init_db
        from src.services.session_store import get_session_record

        init_db()
        record = get_session_record(sid)
        if record is None:
            return None, []

        history_res = list_chat_history(session_id=sid, limit=100)
        history_items = list(reversed(history_res.get("items") or []))
        if history_items:
            messages: list[dict] = []
            for entry in history_items:
                messages.append({"role": "user", "content": entry["query"], "image": None})
                ans_data = entry.get("answer")
                region_str = entry.get("region") or record.region or ""
                content = _format_saved_answer_markdown(
                    ans_data,
                    region_str,
                    fallback_text=entry.get("disposal_category") or "",
                )
                citations = (
                    list(ans_data.get("citations") or [])
                    if isinstance(ans_data, dict)
                    else []
                )
                category = ans_data.get("disposal_category") if isinstance(ans_data, dict) else ""
                status = (
                    "unavailable"
                    if entry.get("is_fallback")
                    else ("clarify" if category == "추가 확인 필요" else "answered")
                )
                messages.append(
                    {
                        "role": "assistant",
                        "content": content,
                        "image": None,
                        "citations": citations,
                        "evidence": [],
                        "status": status,
                    }
                )
            return record.region, messages

        fallback_messages: list[dict] = []
        for turn in record.turns:
            fallback_messages.append(
                {
                    "role": turn.role,
                    "content": turn.content,
                    "image": None,
                    **({"citations": [], "evidence": [], "status": "answered"} if turn.role == "assistant" else {}),
                }
            )
        return record.region, fallback_messages
    except Exception:
        LOGGER.exception("세션 대화 복원 실패: %s", sid)
        return None, []


def rename_ui_session(session_id: str, title: str) -> bool:
    sid = (session_id or "").strip()
    clean_title = (title or "").strip()
    if not sid or not clean_title:
        return False
    try:
        from src.services.database import init_db
        from src.services.session_store import update_session_title

        init_db()
        return update_session_title(sid, clean_title) is not None
    except Exception:
        LOGGER.exception("세션 제목 수정 실패: %s", sid)
        return False


def delete_ui_session(session_id: str) -> bool:
    sid = (session_id or "").strip()
    if not sid:
        return False
    try:
        from src.services.database import init_db
        from src.services.session_store import delete_session_record

        init_db()
        return delete_session_record(sid)
    except Exception:
        LOGGER.exception("세션 삭제 실패: %s", sid)
        return False


def save_ui_feedback(
    *,
    session_id: str | None,
    query: str,
    rating_label: str,
    answer_summary: str,
    region: dict | None,
    is_fallback: bool = False,
    user_id: int | None = None,
) -> bool:
    rating = {"도움 됨": "helpful", "도움 안 됨": "unhelpful"}.get(rating_label)
    if rating is None:
        return False
    try:
        from src.services.analytics_service import submit_feedback
        from src.services.database import init_db

        init_db()
        submit_feedback(
            query=(query or "").strip() or "(질문)",
            rating=rating,
            session_id=session_id,
            answer_summary=answer_summary,
            region=_region_text_from_dict(region) or None,
            is_fallback=is_fallback,
            user_id=user_id,
        )
        return True
    except Exception:
        LOGGER.exception("답변 피드백 저장 실패")
        return False


def reverse_geocode_ui_coords(lat: float, lng: float) -> dict:
    from src.services.collection_point_service import reverse_geocode_coords

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(reverse_geocode_coords(lat, lng))

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(reverse_geocode_coords(lat, lng))).result()


def get_ui_custom_rules(session_id: str, user_id: int | None = None) -> dict:
    from src.services.auth_service import get_user_by_id
    from src.services.database import init_db
    from src.services.session_store import get_session_record

    init_db()
    record = get_session_record(session_id.strip())
    if record is not None and (record.custom_rules or record.custom_space_name):
        return {
            "space_name": record.custom_space_name or "",
            "rules": list(record.custom_rules),
        }
    if user_id is not None:
        user = get_user_by_id(user_id)
        if user is not None:
            return {
                "space_name": user.get("custom_space_name") or "",
                "rules": list(user.get("custom_rules") or []),
            }
    return {"space_name": "", "rules": []}


def save_ui_custom_rules(
    *,
    session_id: str,
    raw_text: str,
    space_name: str = "",
    user_id: int | None = None,
) -> list[str]:
    from src.services.auth_service import update_user_preferences
    from src.services.database import init_db
    from src.services.session_store import set_session_custom_rules

    init_db()
    rules = [line.strip() for line in raw_text.splitlines() if line.strip()]
    set_session_custom_rules(
        session_id=session_id,
        rules=rules,
        space_name=space_name.strip() or None,
        user_id=user_id,
    )
    if user_id is not None:
        update_user_preferences(
            user_id,
            custom_space_name=space_name.strip(),
            custom_rules=rules,
        )
    return rules


def clear_ui_custom_rules(*, session_id: str, user_id: int | None = None) -> None:
    from src.services.auth_service import update_user_preferences
    from src.services.database import init_db
    from src.services.session_store import clear_session_custom_rules

    init_db()
    clear_session_custom_rules(session_id)
    if user_id is not None:
        update_user_preferences(user_id, custom_space_name="", custom_rules=[])


def register_ui_user(*, email: str, password: str, nickname: str = "") -> dict:
    from src.services.auth_service import register_local_user
    from src.services.database import init_db

    init_db()
    return register_local_user(email=email, password=password, nickname=nickname)


def login_ui_user(*, email: str, password: str) -> dict:
    from src.services.auth_service import authenticate_local_user
    from src.services.database import init_db

    init_db()
    return authenticate_local_user(email=email, password=password)


def get_ui_user_from_token(token: str | None) -> dict | None:
    from src.services.auth_service import get_user_from_token
    from src.services.database import init_db

    init_db()
    return get_user_from_token(token)


def update_ui_user_preferences(user_id: int, **kwargs) -> dict:
    from src.services.auth_service import update_user_preferences
    from src.services.database import init_db

    init_db()
    return update_user_preferences(user_id, **kwargs)


def claim_ui_guest_sessions(user_id: int, session_ids: list[str]) -> int:
    from src.services.auth_service import claim_guest_sessions
    from src.services.database import init_db

    init_db()
    return claim_guest_sessions(user_id, session_ids)


def start_ui_kakao_oauth(*, redirect_uri: str, link_user_id: int | None = None) -> dict[str, str]:
    from src.services.auth_service import create_kakao_authorize_state
    from src.services.database import init_db

    init_db()
    return create_kakao_authorize_state(
        redirect_uri=redirect_uri,
        link_user_id=link_user_id,
    )


def complete_ui_kakao_callback(*, state: str, code: str | None = None, error: str | None = None) -> tuple[bool, str]:
    from src.services.auth_service import complete_kakao_callback
    from src.services.database import init_db

    init_db()
    return asyncio.run(complete_kakao_callback(state=state, code=code, error=error))


def get_ui_kakao_status(state: str) -> dict:
    from src.services.auth_service import get_kakao_login_status
    from src.services.database import init_db

    init_db()
    return get_kakao_login_status(state)


def unlink_ui_kakao_account(user_id: int) -> dict:
    from src.services.auth_service import unlink_kakao_account
    from src.services.database import init_db

    init_db()
    return unlink_kakao_account(user_id)


def find_nearby_collection_points(
    *,
    category: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    region: dict | None = None,
    dong: str | None = None,
    radius_m: int = 2000,
    limit: int = 20,
    include_external: bool = True,
) -> dict:
    from src.services.collection_point_service import search_nearby_collection_points_sync
    from src.services.database import init_db

    init_db()
    region_text = _region_text_from_dict(region) or None
    dong_text = (dong or (region or {}).get("neighborhood") or "").strip() or None
    return search_nearby_collection_points_sync(
        category=category,
        lat=lat,
        lng=lng,
        region=region_text,
        dong=dong_text,
        radius_m=radius_m,
        limit=limit,
        include_external=include_external,
    )


def import_ui_collection_points_csv(
    content: bytes,
    *,
    default_category: str | None = None,
) -> dict:
    from src.services.collection_point_service import import_collection_points_from_csv
    from src.services.database import init_db

    init_db()
    return import_collection_points_from_csv(
        content,
        default_category=default_category,
        source="public_csv",
    )


def create_ui_collection_point(**kwargs) -> dict:
    from src.services.collection_point_service import upsert_collection_point
    from src.services.database import init_db

    init_db()
    return upsert_collection_point(**kwargs)


def delete_ui_collection_point(point_id: int) -> bool:
    from src.services.collection_point_service import delete_collection_point
    from src.services.database import init_db

    init_db()
    return delete_collection_point(point_id)


def ask(
    question: str,
    region: dict,
    image: bytes | None,
    history: list,
    on_status=None,
    session_id: str | None = None,
    lang: str = "auto",
    user_id: int | None = None,
) -> dict:
    from openai import APIConnectionError, AuthenticationError, RateLimitError
    from configs.settings import settings
    from src.rag.vector_store import VectorStoreUnavailable
    from src.services.i18n_service import (
        detect_language,
        prepare_korean_query,
        resolve_target_language,
        translate_final_answer,
        translate_markdown_text,
    )
    from src.utils.usage import capture_usage

    started = perf_counter()
    try:
        media_type = validate_photo(image) if image is not None else None
    except ValueError as error:
        return _response(str(error), status="error", elapsed_seconds=perf_counter() - started)

    egg_result = None
    question = question.strip()
    target_lang = resolve_target_language(lang, question)
    use_remote_sse = bool((getattr(settings, "api_base_url", None) or "").strip()) and image is None

    with capture_usage() as calls:
        try:
            if not question and image is None:
                result = _clarify("분리배출할 품목을 입력하거나 사진을 첨부해 주세요.")
            else:
                try:
                    from easter_egg_game import detect_chat_easter_egg
                except ImportError:
                    from ui.easter_egg_game import detect_chat_easter_egg

                egg_result = detect_chat_easter_egg(question) if image is None else None
                if egg_result is not None:
                    _emit_status(on_status, "히든 이벤트 발동!")
                    result = _response(**egg_result)
                else:
                    routing_question = question
                    if not use_remote_sse and detect_language(question) != "ko":
                        _emit_status(on_status, "질의를 한국어 검색용으로 변환하고 있습니다...")
                        routing_question = asyncio.run(prepare_korean_query(question))

                    local_question = routing_question
                    previous = history[-1].get("context_question") if history else None
                    if (
                        image is None and previous and history[-1].get("status") == "clarify"
                        and not (FEE_QUERY.search(routing_question) or SCHEDULE_QUERY.search(routing_question))
                        and re.search(r"\d+\s*(?:인용|인승|cm|l|ℓ|리터)|[가-힣]+[시군구읍면동](?:입니다|이에요|이요|에서|요|[.?\s]|$)", routing_question, re.IGNORECASE)
                    ):
                        local_question = f"{previous} {routing_question}"
                    result = _local_response(local_question, region) if (image is None and not use_remote_sse) else None
                    if result is not None:
                        _emit_status(on_status, "정제 데이터 조회 완료")
                        result["context_question"] = local_question
                    else:
                        result = asyncio.run(
                            _request(
                                question if use_remote_sse else routing_question,
                                region,
                                image,
                                media_type,
                                history,
                                on_status=on_status,
                                session_id=session_id,
                                lang=target_lang,
                                user_id=user_id,
                            )
                        )
        except (ConfigurationError, VectorStoreUnavailable) as error:
            result = _response(str(error), status="error")
        except AuthenticationError:
            result = _response("OpenAI 인증에 실패했습니다. API 키 설정을 확인해 주세요.", status="error")
        except RateLimitError:
            result = _response("OpenAI 요청 한도에 도달했습니다. 잠시 후 다시 시도해 주세요.", status="error")
        except APIConnectionError:
            result = _response("OpenAI에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.", status="error")
        except Exception:
            LOGGER.exception("AI 요청 처리 실패")
            result = _response("답변을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.", status="error")

    final_answer = result.pop("_final_answer", None)
    remote_persisted = bool(result.pop("_remote_persisted", False))
    if (
        not use_remote_sse
        and not remote_persisted
        and target_lang not in {"ko", "auto"}
        and egg_result is None
        and result.get("status") != "error"
    ):
        try:
            _emit_status(on_status, "선택된 언어로 답변을 번역하고 있습니다...")
            if final_answer is not None:
                final_answer = asyncio.run(translate_final_answer(final_answer, target_lang))
                translated_fmt = _format_final_answer(
                    final_answer,
                    _region_text_from_dict(region),
                    [],
                )
                result["answer"] = translated_fmt["answer"]
            elif result.get("answer"):
                result["answer"] = asyncio.run(translate_markdown_text(result["answer"], target_lang))
            if result.get("clarification"):
                result["clarification"] = result["answer"]
        except Exception:
            LOGGER.exception("UI 응답 다국어 번역 실패 (한국어 원문 유지)")
    elapsed = perf_counter() - started
    clean_sid = (session_id or "").strip() or None
    if (
        clean_sid
        and not remote_persisted
        and egg_result is None
        and result.get("status") != "error"
        and (question or image is not None)
    ):
        try:
            _persist_ui_turn(
                clean_sid,
                question,
                region,
                result,
                final_answer,
                elapsed_ms=elapsed * 1000,
                channel="vision" if image is not None else "chat",
                user_id=user_id,
            )
        except Exception:
            LOGGER.exception("UI 채팅 턴 DB 저장 실패")

    return {**result, "elapsed_seconds": elapsed, "tokens": sum(calls) if calls else None}
