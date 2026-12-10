from __future__ import annotations

import time

from types import SimpleNamespace

import pytest

from configs.settings import settings
from mcp_server.tools.collection_points import lookup_collection_point
from mcp_server.tools.local_rules import lookup_local_rule
from src.graph.nodes import retrieve_node
from src.graph.nodes.parse_node import _quick_heuristic_parse
from src.mcp_client.client import fetch_mcp_context
from src.rag import vector_store
from src.schemas.query import ParsedQuery
from src.schemas.retrieval import RetrievedChunk
from src.services.price_lookup import lookup_price


def test_mcp_region_and_collection_suffix_matching() -> None:
    rule = lookup_local_rule("서울특별시 강남구")
    assert rule["found"] is True
    assert rule["region"] == "강남구"

    pts = lookup_collection_point("서울특별시 서초구")
    assert pts["found"] is True
    assert pts["location"] == "서초구"


@pytest.mark.asyncio
async def test_fetch_mcp_context_inprocess_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mcp_use_inprocess", True)

    empty_res = await fetch_mcp_context(region="전국", facility="공통")
    assert empty_res == []

    res = await fetch_mcp_context(region="서울특별시 강남구", facility="본사_오피스")
    tools = {item["tool"] for item in res}
    assert "get_local_disposal_rule" in tools
    assert "get_collection_point_info" in tools


def test_large_waste_warm_lookup_speed() -> None:
    # 캐시 워밍업 후 반복 조회는 0.1초 이내에 완료되어야 함
    lookup_price("나무문틀 대형폐기물 수수료 얼마야?", user_region="서울특별시 관악구")

    t0 = time.perf_counter()
    res = lookup_price("난방기구 대형폐기물 수수료 얼마야?", user_region="인천광역시 강화군")
    elapsed = time.perf_counter() - t0

    assert res.status == "found"
    assert res.prices == {"모든규격": 0}
    assert elapsed < 0.2


def test_expanded_heuristic_fast_parse() -> None:
    mark_parsed = _quick_heuristic_parse({"user_query": "OTHER 표시는 뭐야?"})
    assert mark_parsed is not None
    assert mark_parsed.material == "OTHER"
    assert "OTHER" in mark_parsed.search_keywords

    schedule_parsed = _quick_heuristic_parse(
        {
            "user_query": "전남광주통합특별시 동구 음식물쓰레기 배출 요일이랑 시간 알려줘",
            "user_region": "전남광주통합특별시 동구",
        }
    )
    assert schedule_parsed is not None
    assert schedule_parsed.item == "음식물쓰레기"
    assert schedule_parsed.region == "전남광주통합특별시 동구"

    simple_method = _quick_heuristic_parse({"user_query": "아이스팩 분리배출 방법 알려줘"})
    assert simple_method is not None
    assert simple_method.item == "아이스팩"

    complex_multi = _quick_heuristic_parse(
        {"user_query": "가정에서 나온 고양이 모래랑 깨진 도자기 그릇 어떻게 버려?"}
    )
    assert complex_multi is None


@pytest.mark.asyncio
async def test_batch_embedding_and_cache_reuse(monkeypatch: pytest.MonkeyPatch) -> None:
    vector_store.clear_vector_store_cache()
    calls: list[list[str]] = []

    class _DummyEmbeddings:
        async def create(self, model: str, input: list[str]):
            calls.append(list(input))
            return SimpleNamespace(
                data=[SimpleNamespace(embedding=[float(len(t)), 1.0]) for t in input]
            )

    class _DummyClient:
        embeddings = _DummyEmbeddings()

    monkeypatch.setattr(vector_store, "get_async_openai_client", lambda: _DummyClient())

    first = await vector_store.aembed_query_texts(["창문 뽁뽁이", "창문 뽁뽁이 어떻게 버려?"])
    second = await vector_store.aembed_query_texts(["창문 뽁뽁이", "창문 뽁뽁이 어떻게 버려?"])

    assert len(calls) == 1
    assert calls[0] == ["창문 뽁뽁이", "창문 뽁뽁이 어떻게 버려?"]
    assert first == second
    vector_store.clear_vector_store_cache()


@pytest.mark.asyncio
async def test_retrieve_docs_node_uses_single_batch_embedding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    batch_calls: list[list[str]] = []
    seen_embeddings: list[list[float] | None] = []

    async def _fake_batch(texts: list[str]) -> list[list[float]]:
        batch_calls.append(list(texts))
        return [[0.1, float(i)] for i, _ in enumerate(texts)]

    def _fake_retrieve(
        query_text: str,
        region: str = "전국",
        facility: str = "공통",
        top_k: int = 4,
        is_retry: bool = False,
        precomputed_embedding: list[float] | None = None,
    ) -> list[RetrievedChunk]:
        seen_embeddings.append(precomputed_embedding)
        return [
            RetrievedChunk(
                doc_id=f"DOC_{len(seen_embeddings)}",
                title=query_text,
                content="테스트 내용",
                source_type="external_qa",
                region=region,
                facility=facility,
                score=0.9,
            )
        ]

    monkeypatch.setattr(retrieve_node, "aembed_query_texts", _fake_batch)
    monkeypatch.setattr(retrieve_node, "retrieve_guidelines", _fake_retrieve)

    res = await retrieve_node.retrieve_docs_node(
        {
            "user_query": "창문 뽁뽁이 어떻게 버려?",
            "search_query": "창문 뽁뽁이",
            "parsed_query": ParsedQuery(item="뽁뽁이", region="전국", facility="공통"),
            "retry_count": 0,
        }
    )

    assert len(batch_calls) == 1
    assert batch_calls[0] == ["창문 뽁뽁이", "창문 뽁뽁이 어떻게 버려?"]
    assert seen_embeddings == [[0.1, 0.0], [0.1, 1.0]]
    assert len(res["retrieved_chunks"]) == 2
