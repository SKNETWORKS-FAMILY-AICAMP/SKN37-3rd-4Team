from __future__ import annotations

import json

from src.graph.edges import route_after_retrieve, route_entry_intent
from src.graph.nodes.generate_node import (
    _build_ambiguous_variant_notice,
    _build_hybrid_price_block,
    _format_chunk_region_label,
)
from src.graph.nodes.parse_node import _extract_content_tokens, _quick_heuristic_parse
from src.graph.nodes.retrieve_node import _merge_retrieved_chunks
from src.rag.retriever import _extract_material_codes, _split_sido_sigungu
from src.schemas.query import ParsedQuery
from src.schemas.retrieval import RetrievedChunk


def test_parse_node_preserves_multi_item_and_skips_stopwords() -> None:
    q = "가정에서 나온 고양이 모래랑 깨진 도자기 그릇 어떻게 버려?"
    assert _quick_heuristic_parse({"user_query": q}) is None

    tokens = _extract_content_tokens(q)
    assert "가정에서" not in tokens
    assert "나온" not in tokens
    assert "도자기" in tokens
    assert "그릇" in tokens

    simple = _quick_heuristic_parse({"user_query": "아이스팩 어떻게 버려?"})
    assert simple is not None
    assert simple.item == "아이스팩"


def test_edges_skip_mcp_on_empty_region_and_facility() -> None:
    empty_parsed = ParsedQuery(item="페트병", region="", facility="", needs_mcp=False)
    placeholder_parsed = ParsedQuery(item="페트병", region="없음", facility="미지정", needs_mcp=True)
    default_parsed = ParsedQuery(item="페트병", region="전국", facility="공통", needs_mcp=False)
    local_parsed = ParsedQuery(item="페트병", region="서울특별시 강남구", facility="", needs_mcp=False)
    fac_parsed = ParsedQuery(item="종이컵", region="", facility="사무실", needs_mcp=False)

    assert route_after_retrieve({"parsed_query": empty_parsed}) == "evidence_guard"
    assert route_after_retrieve({"parsed_query": placeholder_parsed}) == "evidence_guard"
    assert route_after_retrieve({"parsed_query": default_parsed}) == "evidence_guard"
    assert route_after_retrieve({"parsed_query": local_parsed}) == "mcp_tools"
    assert route_after_retrieve({"parsed_query": fac_parsed}) == "mcp_tools"


def test_edges_routes_hybrid_disposal_and_price_to_parse_query() -> None:
    assert (
        route_entry_intent({"user_query": "서울 관악구 종량제봉투 20L 가격 알려줘"})
        == "price_lookup"
    )
    assert (
        route_entry_intent(
            {"user_query": "깨진 유리 특수규격마대로 버려야 해? 강남구 마대 20리터 가격도 알려줘"}
        )
        == "parse_query"
    )


def test_retriever_split_sido_supports_jeonnam_gwangju() -> None:
    sido, sigungu = _split_sido_sigungu("전남광주통합특별시 동구")
    assert sido == "전남광주통합특별시"
    assert sigungu == "동구"


def test_generate_helpers_mask_internal_region_and_build_hybrid_price() -> None:
    assert _format_chunk_region_label("서초구", "internal", "") == "시설 규정(지역 미지정)"
    assert _format_chunk_region_label("서초구", "internal", "서울특별시 강남구") == "서초구"
    assert _format_chunk_region_label("서울특별시 강남구", "external_local_rule", "") == "서울특별시 강남구"

    price_json, cit = _build_hybrid_price_block(
        "닭뼈 일반쓰레기로 버려? 생활쓰레기 규격봉투 가정용 소각용 20L 가격도 알려줘",
        "서울 관악구",
    )
    assert price_json is not None
    data = json.loads(price_json)
    assert data["status"] == "found"
    assert "20ℓ: 490원" in data["steps"]
    assert cit is not None
    assert cit.source_type == "structured_price_csv"


def test_bubble_wrap_noun_preservation_and_variant_conflict_notice() -> None:
    tokens = _extract_content_tokens("창문 뽁뽁이 어떻게 버려?")
    assert "뽁뽁이" in tokens

    chunks = [
        RetrievedChunk(doc_id="QA_031", title="단열시트", content="PE는 비닐, PVC는 종량제봉투 배출", source_type="external_qa", region="전국", facility="공통", score=0.8),
        RetrievedChunk(doc_id="QA_033", title="은박 에어캡", content="종량제봉투 배출", source_type="external_qa", region="전국", facility="공통", score=0.75),
    ]
    notice = _build_ambiguous_variant_notice("창문 뽁뽁이 어떻게 버려?", chunks)
    assert "품목 충돌 감지" in notice
    assert _build_ambiguous_variant_notice("PE 단열시트 어떻게 버려?", chunks) == "없음"


def test_material_code_extraction_and_dual_merge() -> None:
    assert _extract_material_codes("OTHER 표시는 뭐야?") == ["OTHER"]
    assert _extract_material_codes("플라스틱 pp, PS 마크") == ["PP", "PS"]

    a = RetrievedChunk(doc_id="DOC_1", title="t1", content="c1", source_type="external_qa", region="전국", facility="공통", score=0.7)
    b = RetrievedChunk(doc_id="DOC_2", title="t2", content="c2", source_type="external_mark", region="전국", facility="공통", score=0.8)
    a_better = RetrievedChunk(doc_id="DOC_1", title="t1", content="c1", source_type="external_qa", region="전국", facility="공통", score=0.9)

    merged = _merge_retrieved_chunks([a, b], [a_better], top_k=2)
    assert [c.doc_id for c in merged] == ["DOC_1", "DOC_2"]
    assert merged[0].score == 0.9


def test_build_parse_kwargs_reasoning_effort() -> None:
    from src.utils.llm_factory import build_parse_kwargs

    assert build_parse_kwargs("gpt-6-luna") == {"reasoning_effort": "none"}
    assert build_parse_kwargs("gpt-6-luna", reasoning_effort="low") == {"reasoning_effort": "low"}
    assert build_parse_kwargs("gpt-4o-mini") == {}
    assert build_parse_kwargs("o3-mini", reasoning_effort="none") == {}
    assert build_parse_kwargs("o3-mini", reasoning_effort="low") == {"reasoning_effort": "low"}
    assert build_parse_kwargs("gpt-6-luna", reasoning_effort="") == {}


async def test_daily_ood_fast_short_circuit_without_disposal_false_positive(monkeypatch) -> None:
    from src.graph.edges import route_after_guard
    from src.graph.nodes import guard_node, parse_node, retrieve_node
    from src.schemas.retrieval import EvidenceCheckResult

    assert guard_node.looks_obviously_ood("오늘 강남역 맛집 추천해줘") is True
    assert guard_node.looks_obviously_ood("내일 서울 날씨 어때?") is True
    assert guard_node.looks_obviously_ood("맛집에서 나온 음식물쓰레기 어떻게 버려?") is False
    assert guard_node.looks_obviously_ood("우주선 티타늄 폐기물 화성 기지에서 어떻게 분리수거해?") is True

    # 명백한 일상 OOD는 parse/retrieve 단계에서 LLM/임베딩 호출 없이 통과
    monkeypatch.setattr(
        parse_node,
        "get_async_openai_client",
        lambda: (_ for _ in ()).throw(AssertionError("LLM should not be called")),
    )
    monkeypatch.setattr(
        retrieve_node,
        "aembed_query_texts",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("Embeddings should not be called")),
    )
    parsed_res = await parse_node.parse_query_node({"user_query": "오늘 강남역 맛집 추천해줘"})
    assert parsed_res["parsed_query"].region == "전국"
    ret_res = await retrieve_node.retrieve_docs_node({"user_query": "오늘 강남역 맛집 추천해줘"})
    assert ret_res["retrieved_chunks"] == []
    guard_res = await guard_node.evidence_guard_node({"user_query": "오늘 강남역 맛집 추천해줘"})
    assert guard_res["evidence_check"].is_sufficient is False
    assert route_after_guard({"evidence_check": guard_res["evidence_check"], "retry_count": 1}) == "fallback"

    # LLM 가드가 '범위 밖' 사유를 반환하고 refined_query가 없으면 재검색 없이 즉시 fallback
    llm_ood = EvidenceCheckResult(
        is_sufficient=False,
        reason="생활 폐기물 분리배출 범위 밖 질의입니다.",
        refined_query=None,
    )
    assert route_after_guard({"evidence_check": llm_ood, "retry_count": 1}) == "fallback"
