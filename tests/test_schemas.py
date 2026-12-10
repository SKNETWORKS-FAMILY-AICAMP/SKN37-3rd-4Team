from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.schemas.query import ChatRequest, ParsedQuery
from src.schemas.response import Citation, FinalAnswer
from src.schemas.retrieval import EvidenceCheckResult


def test_chat_request_defaults_and_validation():
    req = ChatRequest(query="아이스팩 어떻게 버려?")
    assert req.query == "아이스팩 어떻게 버려?"
    assert req.region is None
    assert req.facility is None

    with pytest.raises(ValidationError):
        ChatRequest(query="")


def test_parsed_query_defaults():
    parsed = ParsedQuery(item="투명 페트병")
    assert parsed.item == "투명 페트병"
    assert parsed.material == "미상"
    assert parsed.condition == "일반"
    assert parsed.region == "전국"
    assert parsed.facility == "공통"
    assert parsed.needs_mcp is False
    assert parsed.search_keywords == []


def test_evidence_check_result_schema():
    res = EvidenceCheckResult(
        is_sufficient=False,
        reason="근거 부족",
        refined_query="투명 페트병 배출 방법",
    )
    assert res.is_sufficient is False
    assert res.refined_query == "투명 페트병 배출 방법"


def test_final_answer_schema():
    ans = FinalAnswer(
        item="투명 페트병",
        disposal_category="재활용품(페트)",
        steps=["비우기", "라벨 제거"],
        warnings=["오염 주의"],
        local_or_facility_note=None,
        citations=[
            Citation(
                doc_id="ENV_PDF_P10",
                title="투명페트병 분리배출 요령",
                source_type="external_common_rule",
            )
        ],
        is_fallback=False,
    )
    assert ans.item == "투명 페트병"
    assert ans.is_fallback is False
    assert ans.citations[0].doc_id == "ENV_PDF_P10"