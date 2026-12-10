from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, status

from src.graph.workflow import build_workflow
from src.schemas.query import ChatRequest
from src.schemas.response import FinalAnswer

logger = logging.getLogger("recycling-rag-agent.api")
router = APIRouter()

_workflow_app: Any = None
_workflow_lock = asyncio.Lock()


async def get_workflow_app() -> Any:
    global _workflow_app
    if _workflow_app is None:
        async with _workflow_lock:
            if _workflow_app is None:
                _workflow_app = build_workflow()
    return _workflow_app


def reset_workflow_app() -> None:
    """테스트 환경에서 워크플로우 인스턴스를 초기화할 때 사용합니다."""
    global _workflow_app
    _workflow_app = None


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/chat", response_model=FinalAnswer, status_code=status.HTTP_200_OK)
async def chat_endpoint(request: ChatRequest) -> FinalAnswer:
    region = request.region or ""
    facility = request.facility or ""

    initial_state: dict[str, Any] = {
        "user_query": request.query,
        "user_region": region,
        "user_facility": facility,
        "retry_count": 0,
        "retrieved_chunks": [],
        "mcp_results": [],
    }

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