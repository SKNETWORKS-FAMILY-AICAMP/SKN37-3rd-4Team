from __future__ import annotations

import json

from fastapi.testclient import TestClient

import src.api.routes as routes_module
from src.main import app
from src.schemas.query import ChatRequest, ChatTurn
from src.schemas.response import Citation, FinalAnswer
from src.services.session_store import clear_all_sessions, resolve_turn_context

client = TestClient(app)


def test_cors_preflight_allows_frontend_origin() -> None:
    resp = client.options(
        "/api/v1/chat",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "*"


def test_meta_regions_facilities_and_options_endpoints() -> None:
    reg_all = client.get("/api/v1/meta/regions?domain=all")
    assert reg_all.status_code == 200
    reg_data = reg_all.json()
    assert reg_data["total_regions"] > 200
    assert "서울특별시" in reg_data["sido_map"]
    assert "강남구" in reg_data["sido_map"]["서울특별시"]

    reg_lw = client.get("/api/v1/meta/regions?domain=대형폐기물")
    assert reg_lw.status_code == 200
    assert reg_lw.json()["total_regions"] >= 100

    fac_resp = client.get("/api/v1/meta/facilities")
    assert fac_resp.status_code == 200
    fac_data = fac_resp.json()
    assert "본사_오피스" in fac_data["facility_names"]
    assert "서초구" not in fac_data["facility_names"]
    by_name = {item["name"]: item for item in fac_data["facilities"]}
    assert by_name["본사_오피스"]["has_collection_point"] is True

    opt_resp = client.get("/api/v1/meta/options")
    assert opt_resp.status_code == 200
    opt_data = opt_resp.json()
    assert opt_data["price_domains"] == ["종량제봉투", "납부필증", "대형폐기물"]
    assert len(opt_data["sample_queries"]) >= 4


def test_price_filters_and_direct_lookup_endpoints() -> None:
    lw_filters = client.get(
        "/api/v1/price/filters",
        params={"domain": "대형폐기물", "region": "서울특별시 관악구", "query": "나무문틀"},
    )
    assert lw_filters.status_code == 200
    lw_f_data = lw_filters.json()
    assert "문틀" in lw_f_data["items"]

    gb_filters = client.get(
        "/api/v1/price/filters",
        params={"domain": "종량제봉투", "region": "서울특별시 강남구"},
    )
    assert gb_filters.status_code == 200
    assert "20ℓ" in gb_filters.json()["available_capacities"]

    paid_resp = client.post(
        "/api/v1/price/lookup",
        json={"domain": "대형폐기물", "region": "서울특별시 관악구", "item": "나무문틀"},
    )
    assert paid_resp.status_code == 200
    assert paid_resp.json()["status"] == "found"
    assert paid_resp.json()["prices"] == {"나무문틀": 2000}

    free_resp = client.post(
        "/api/v1/price/lookup",
        json={"domain": "대형폐기물", "region": "인천광역시 강화군", "item": "난방기구"},
    )
    assert free_resp.status_code == 200
    assert free_resp.json()["status"] == "found"
    assert free_resp.json()["prices"] == {"모든규격": 0}

    invalid_resp = client.post("/api/v1/price/lookup", json={"query": ""})
    assert invalid_resp.status_code == 422


def test_multiturn_clarify_session_and_history_resolution(monkeypatch) -> None:
    clear_all_sessions()
    captured_states: list[dict] = []

    class _SessionDummyWorkflow:
        async def ainvoke(self, state):
            captured_states.append(dict(state))
            if state["user_query"] == "OTHER 표시는 뭐야?":
                return {
                    "final_answer": FinalAnswer(
                        item="OTHER 표시",
                        disposal_category="추가 정보 필요",
                        steps=["'비닐류 OTHER 포장지' 또는 '플라스틱 OTHER 용기'처럼 다시 물어봐 주세요."],
                        is_fallback=False,
                    )
                }
            return {
                "final_answer": FinalAnswer(
                    item="플라스틱 OTHER 용기",
                    disposal_category="재활용품(플라스틱)",
                    steps=["이물질 제거 후 플라스틱으로 배출합니다."],
                    citations=[Citation(doc_id="MARK_008", title="OTHER", source_type="external_mark")],
                    is_fallback=False,
                )
            }

    async def fake_get_workflow_app():
        return _SessionDummyWorkflow()

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)

    t1 = client.post(
        "/api/v1/chat",
        json={
            "query": "OTHER 표시는 뭐야?",
            "region": "서울특별시 강남구",
            "session_id": "ui-sess-1",
        },
    )
    assert t1.status_code == 200
    assert t1.json()["disposal_category"] == "추가 정보 필요"

    t2 = client.post(
        "/api/v1/chat",
        json={"query": "플라스틱 용기요", "session_id": "ui-sess-1"},
    )
    assert t2.status_code == 200
    assert t2.json()["disposal_category"] == "재활용품(플라스틱)"
    assert captured_states[1]["user_query"] == "플라스틱 용기 OTHER 어떻게 버려?"
    assert captured_states[1]["user_region"] == "서울특별시 강남구"

    hist_resp = client.get("/api/v1/sessions/ui-sess-1")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()["turns"]) == 4

    del_resp = client.delete("/api/v1/sessions/ui-sess-1")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True}
    assert client.get("/api/v1/sessions/ui-sess-1").status_code == 404

    # stateless history 전달 기반 조건·가격 되묻기 병합 검증
    q_bubble, _, _ = resolve_turn_context(
        ChatRequest(
            query="PE 재질이에요",
            history=[
                ChatTurn(role="user", content="창문 뽁뽁이 어떻게 버려?"),
                ChatTurn(
                    role="assistant",
                    content="재질을 알려주세요.",
                    item="창문 뽁뽁이",
                    disposal_category="조건 확인 필요 (비닐류 또는 일반쓰레기(종량제))",
                ),
            ],
        )
    )
    assert q_bubble == "창문 뽁뽁이 (PE 재질) 어떻게 버려?"

    q_price, _, _ = resolve_turn_context(
        ChatRequest(
            query="가로90cm미만",
            history=[
                ChatTurn(role="user", content="장롱 수수료 얼마야?"),
                ChatTurn(
                    role="assistant",
                    content="규격을 선택해 주세요.",
                    item="서울특별시 관악구 대형폐기물",
                    disposal_category="추가 정보 필요 (대형폐기물 가격 조회)",
                ),
            ],
        )
    )
    assert q_price == "장롱 수수료 얼마야? 가로90cm미만"
    clear_all_sessions()


def test_chat_stream_sse_events(monkeypatch) -> None:
    clear_all_sessions()

    class _StreamDummyWorkflow:
        async def astream(self, state, stream_mode="updates"):
            assert stream_mode == "updates"
            yield {"parse_query": {"search_query": state["user_query"]}}
            yield {"retrieve_docs": {"retrieved_chunks": ["c1", "c2"]}}
            yield {
                "generate_answer": {
                    "final_answer": FinalAnswer(
                        item="아이스팩",
                        disposal_category="아이스팩(종량제)",
                        steps=["통째로 종량제봉투에 배출"],
                        citations=[Citation(doc_id="DICT_0179", title="아이스팩", source_type="external_recycling_dict")],
                        is_fallback=False,
                    )
                }
            }

    async def fake_get_workflow_app():
        return _StreamDummyWorkflow()

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)

    resp = client.post(
        "/api/v1/chat/stream",
        json={"query": "아이스팩 어떻게 버려?", "session_id": "sse-sess-1"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    events: list[tuple[str, dict]] = []
    cur_event = ""
    for line in resp.text.splitlines():
        if line.startswith("event: "):
            cur_event = line.removeprefix("event: ").strip()
        elif line.startswith("data: "):
            events.append((cur_event, json.loads(line.removeprefix("data: "))))

    event_types = [ev for ev, _ in events]
    assert "status" in event_types
    assert "answer" in event_types
    assert "done" in event_types

    ret_status = [p for ev, p in events if ev == "status" and p.get("node") == "retrieve_docs"]
    assert ret_status and ret_status[0]["doc_count"] == 2

    answer_payload = next(p for ev, p in events if ev == "answer")
    assert answer_payload["item"] == "아이스팩"
    assert answer_payload["disposal_category"] == "아이스팩(종량제)"

    assert client.get("/api/v1/sessions/sse-sess-1").status_code == 200
    clear_all_sessions()
