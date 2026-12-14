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
        return _clarify("\n\n".join(parts)) if citations == [] else _response(
            "\n\n".join(parts), citations=citations, clarification=price_res.message, status="clarify"
        )
    status = "answered" if price_res.status == "found" else "unavailable"
    return _response("\n\n".join(parts), citations=citations, status=status)


def _local_response(question: str, selected: dict) -> dict | None:
    # Schedule snapshots and referrals come directly from the source CSV.
    from src.services.price_lookup import is_price_query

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
    )


async def _stream_via_sse(
    base_url: str,
    question: str,
    region_text: str,
    history: list,
    on_status=None,
) -> dict:
    """FastAPI /api/v1/chat/stream SSE 엔드포인트에서 진행 상태와 최종 답변을 수신합니다."""
    import json

    import httpx

    from src.schemas.response import FinalAnswer

    url = f"{base_url.rstrip('/')}/api/v1/chat/stream"
    payload = {
        "query": question,
        "region": region_text or None,
        "history": [
            {"role": m["role"], "content": m["content"]}
            for m in history[-6:]
            if m.get("role") in {"user", "assistant"} and m.get("content")
        ],
    }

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
    return _format_final_answer(final_answer, region_text, [])


async def _request(
    question: str,
    region: dict,
    image: bytes | None,
    media_type: str | None,
    history: list,
    on_status=None,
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
        return await _stream_via_sse(api_base_url, question, region_text, history, on_status=on_status)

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
        initial_state = {
            "user_query": question, "user_region": region_text, "user_facility": "",
            "restrict_retrieval_region": True, "retry_count": 0, "retrieved_chunks": [], "mcp_results": [],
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


def ask(question: str, region: dict, image: bytes | None, history: list, on_status=None) -> dict:
    from openai import APIConnectionError, AuthenticationError, RateLimitError
    from src.rag.vector_store import VectorStoreUnavailable
    from src.utils.usage import capture_usage

    started = perf_counter()
    try:
        media_type = validate_photo(image) if image is not None else None
    except ValueError as error:
        return _response(str(error), status="error", elapsed_seconds=perf_counter() - started)

    with capture_usage() as calls:
        try:
            question = question.strip()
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
                    local_question = question
                    previous = history[-1].get("context_question") if history else None
                    if (
                        image is None and previous and history[-1].get("status") == "clarify"
                        and not (FEE_QUERY.search(question) or SCHEDULE_QUERY.search(question))
                        and re.search(r"\d+\s*(?:인용|인승|cm|l|ℓ|리터)|[가-힣]+[시군구읍면동](?:입니다|이에요|이요|에서|요|[.?\s]|$)", question, re.IGNORECASE)
                    ):
                        local_question = f"{previous} {question}"
                    result = _local_response(local_question, region) if image is None else None
                    if result is not None:
                        _emit_status(on_status, "정제 데이터 조회 완료")
                        result["context_question"] = local_question
                    else:
                        result = asyncio.run(_request(question, region, image, media_type, history, on_status=on_status))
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
    return {**result, "elapsed_seconds": perf_counter() - started, "tokens": sum(calls) if calls else None}
