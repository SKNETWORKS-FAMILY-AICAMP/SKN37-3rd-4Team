from __future__ import annotations

import json

import pytest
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
    assert "사무실" in fac_data["facility_names"]
    assert "본사_오피스" not in fac_data["facility_names"]
    assert "공동주택_아파트" in fac_data["facility_names"]
    assert "단독주택_원룸" in fac_data["facility_names"]
    assert "공통_방문수거" in fac_data["facility_names"]
    assert "서초구" not in fac_data["facility_names"]
    by_name = {item["name"]: item for item in fac_data["facilities"]}
    assert by_name["사무실"]["has_collection_point"] is True
    assert by_name["공동주택_아파트"]["has_collection_point"] is True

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

    sofa_filters = client.get(
        "/api/v1/price/filters",
        params={"domain": "대형폐기물", "region": "서울특별시 서초구", "query": "3인용 소파"},
    )
    assert sofa_filters.status_code == 200
    sofa_data = sofa_filters.json()
    assert sofa_data["total_candidates"] == 1
    assert sofa_data["items"] == ["소파(응접세트)"]
    assert sofa_data["matched_options"][0]["수수료"] == "7,000원"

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
    q_bubble, _, _, _, _ = resolve_turn_context(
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

    q_price, _, _, _, _ = resolve_turn_context(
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


def test_custom_rules_crud_and_chat_propagation(monkeypatch) -> None:
    clear_all_sessions()
    captured_states: list[dict] = []

    class _CustomRuleDummyWorkflow:
        async def ainvoke(self, state):
            captured_states.append(dict(state))
            return {
                "final_answer": FinalAnswer(
                    item="음식물쓰레기",
                    disposal_category="음식물류폐기물",
                    steps=["1층 RFID 종량기에 태그 후 배출"],
                    local_or_facility_note="OO아파트 101동 기준 적용",
                    citations=[
                        Citation(
                            doc_id="USER_CUSTOM_RULE",
                            title="사용자 등록 공간 규칙 (OO아파트 101동)",
                            source_type="user_custom_rule",
                        )
                    ],
                    is_fallback=False,
                )
            }

    async def fake_get_workflow_app():
        return _CustomRuleDummyWorkflow()

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)

    empty_resp = client.post("/api/v1/sessions/apt-1/custom-rules", json={"raw_text": "   "})
    assert empty_resp.status_code == 422

    upsert_resp = client.post(
        "/api/v1/sessions/apt-1/custom-rules",
        json={
            "space_name": "OO아파트 101동",
            "raw_text": "- 투명페트병은 지하 1층 전용함\n- 음식물은 1층 RFID 태그",
        },
    )
    assert upsert_resp.status_code == 200
    upsert_data = upsert_resp.json()
    assert upsert_data["space_name"] == "OO아파트 101동"
    assert upsert_data["rule_count"] == 2
    assert upsert_data["rules"][0] == "투명페트병은 지하 1층 전용함"

    get_resp = client.get("/api/v1/sessions/apt-1/custom-rules")
    assert get_resp.status_code == 200
    assert get_resp.json()["rule_count"] == 2

    chat_resp = client.post(
        "/api/v1/chat",
        json={"query": "음식물쓰레기 어떻게 버려?", "session_id": "apt-1"},
    )
    assert chat_resp.status_code == 200
    assert captured_states[0]["custom_space_name"] == "OO아파트 101동"
    assert captured_states[0]["custom_rules"] == [
        "투명페트병은 지하 1층 전용함",
        "음식물은 1층 RFID 태그",
    ]
    assert chat_resp.json()["citations"][0]["doc_id"] == "USER_CUSTOM_RULE"

    # 세션 없이 단발성 custom_rules 인라인 전달
    inline_resp = client.post(
        "/api/v1/chat",
        json={
            "query": "아이스팩 어떻게 버려?",
            "custom_space_name": "우리 빌라",
            "custom_rules": ["금요일 밤 대문 앞 수거"],
        },
    )
    assert inline_resp.status_code == 200
    assert captured_states[1]["custom_space_name"] == "우리 빌라"
    assert captured_states[1]["custom_rules"] == ["금요일 밤 대문 앞 수거"]

    del_resp = client.delete("/api/v1/sessions/apt-1/custom-rules")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True}
    assert client.get("/api/v1/sessions/apt-1/custom-rules").json()["rule_count"] == 0
    clear_all_sessions()


@pytest.mark.asyncio
async def test_guard_and_generate_support_custom_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from src.graph.nodes import generate_node, guard_node
    from src.schemas.retrieval import EvidenceCheckResult, RetrievedChunk

    guard_prompts_seen: list[str] = []
    gen_prompts_seen: list[str] = []

    class _DummyCompletions:
        async def parse(self, model: str, messages: list[dict], response_format, **kwargs):
            user_msg = messages[-1]["content"]
            if response_format is EvidenceCheckResult:
                guard_prompts_seen.append(user_msg)
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                parsed=EvidenceCheckResult(
                                    is_sufficient=True,
                                    reason="사용자 공간 규칙으로 답변 가능",
                                    refined_query=None,
                                )
                            )
                        )
                    ]
                )
            gen_prompts_seen.append(user_msg)
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            parsed=FinalAnswer(
                                item="투명페트병",
                                disposal_category="재활용품(페트)",
                                steps=["지하 1층 전용함에 배출"],
                                local_or_facility_note="OO아파트 기준: 지하 1층 전용함",
                                citations=[
                                    Citation(
                                        doc_id="USER_CUSTOM_RULE",
                                        title="사용자 규칙",
                                        source_type="user_custom_rule",
                                    ),
                                    Citation(
                                        doc_id="HALLUCINATED_ID",
                                        title="가짜문서",
                                        source_type="external",
                                    ),
                                ],
                                is_fallback=False,
                            )
                        )
                    )
                ]
            )

    class _DummyClient:
        beta = SimpleNamespace(chat=SimpleNamespace(completions=_DummyCompletions()))

    monkeypatch.setattr(guard_node, "get_async_openai_client", lambda: _DummyClient())
    monkeypatch.setattr(generate_node, "get_async_openai_client", lambda: _DummyClient())

    # 1) 검색 점수가 없어도 custom_rules가 있고 OOD가 아니면 가드 통과 가능
    g_res = await guard_node.evidence_guard_node(
        {
            "user_query": "우리 아파트 투명페트병 어디에 버려?",
            "retrieved_chunks": [],
            "custom_space_name": "OO아파트",
            "custom_rules": ["투명페트병은 지하 1층 전용함"],
            "retry_count": 0,
        }
    )
    assert g_res["evidence_check"].is_sufficient is True
    assert "[USER_CUSTOM_RULE]" in guard_prompts_seen[0]

    # 2) 명백한 OOD는 custom_rules가 있어도 차단
    ood_res = await guard_node.evidence_guard_node(
        {
            "user_query": "파이썬 딕셔너리 에러 알려줘",
            "retrieved_chunks": [],
            "custom_space_name": "OO아파트",
            "custom_rules": ["투명페트병은 지하 1층 전용함"],
            "retry_count": 0,
        }
    )
    assert ood_res["evidence_check"].is_sufficient is False

    # 3) generate_node는 USER_CUSTOM_RULE 인용만 허용하고 가짜 doc_id는 제거
    ans_res = await generate_node.generate_answer_node(
        {
            "user_query": "투명페트병 어디에 버려?",
            "retrieved_chunks": [
                RetrievedChunk(
                    doc_id="ENV_PDF_P10",
                    title="환경부 페트병",
                    content="라벨 제거 후 배출",
                    source_type="external_guide",
                    score=0.85,
                )
            ],
            "mcp_results": [],
            "custom_space_name": "OO아파트",
            "custom_rules": ["투명페트병은 지하 1층 전용함"],
        }
    )
    assert "USER_CUSTOM_RULE" in gen_prompts_seen[0]
    cited_ids = [c.doc_id for c in ans_res["final_answer"].citations]
    assert cited_ids == ["USER_CUSTOM_RULE"]


def test_migrated_schedule_and_catalog_endpoints() -> None:
    client = TestClient(app)

    nb_resp = client.get(
        "/api/v1/meta/neighborhoods",
        params={"province": "서울특별시", "district": "서초구"},
    )
    assert nb_resp.status_code == 200
    assert "방배2동" in nb_resp.json()["neighborhoods"]

    sched_resp = client.get(
        "/api/v1/schedule",
        params={"province": "대전광역시", "district": "유성구", "neighborhood": "지족동"},
    )
    assert sched_resp.status_code == 200
    sched = sched_resp.json()
    assert sched["any_known"] is True
    assert len(sched["categories"]) == 3
    assert any("설날" in d for d in sched["non_collection_days"])

    missing_sched = client.get("/api/v1/schedule", params={"region": "전국"})
    assert missing_sched.status_code == 422

    marks_resp = client.get("/api/v1/catalog/marks")
    assert marks_resp.status_code == 200
    assert marks_resp.json()["total"] == 25

    vinyl_marks = client.get("/api/v1/catalog/marks", params={"group": "비닐류"})
    assert vinyl_marks.status_code == 200
    assert vinyl_marks.json()["total"] == 6

    items_resp = client.get("/api/v1/catalog/items", params={"query": "유니폼"})
    assert items_resp.status_code == 200
    assert items_resp.json()["total_matches"] >= 1

    faqs_resp = client.get("/api/v1/catalog/faqs", params={"query": "아이스팩"})
    assert faqs_resp.status_code == 200
    assert faqs_resp.json()["total"] >= 1

    eval_resp = client.get("/api/v1/catalog/evaluation")
    assert eval_resp.status_code == 200
    eval_data = eval_resp.json()
    assert eval_data["passed"] == eval_data["total"] == 15
    assert eval_data["sample_seconds"] > 0


def test_chat_vision_endpoint_validation_and_workflow(monkeypatch: pytest.MonkeyPatch) -> None:
    from io import BytesIO

    from PIL import Image

    import src.api.routes as routes_module

    client = TestClient(app)

    # 1) 질문/파일 모두 누락 -> 422
    empty_resp = client.post("/api/v1/chat/vision", data={"query": "   "})
    assert empty_resp.status_code == 422

    # 2) 손상된 이미지 -> 422
    bad_img = client.post(
        "/api/v1/chat/vision",
        data={"query": "이거 어떻게 버려?"},
        files={"file": ("broken.png", b"not-an-image", "image/png")},
    )
    assert bad_img.status_code == 422

    buf = BytesIO()
    Image.new("RGB", (8, 8)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    # 3) 재질 확인이 필요할 때 되묻기 응답 반환
    async def mock_interpret_clarify(*args, **kwargs):
        return "", "용기인지 비닐 포장재인지 알려주세요."

    monkeypatch.setattr(routes_module, "interpret_multimodal_query", mock_interpret_clarify)
    clarify_resp = client.post(
        "/api/v1/chat/vision",
        data={"query": "이거 어떻게 버려?"},
        files={"file": ("sample.png", png_bytes, "image/png")},
    )
    assert clarify_resp.status_code == 200
    assert clarify_resp.json()["disposal_category"] == "추가 정보 필요"

    # 4) 정상 해석 후 워크플로우 실행
    async def mock_interpret_ok(question, image=None, media_type=None, history=None, client=None):
        assert image == png_bytes
        assert media_type == "image/png"
        return "투명 페트병 어떻게 버려?", None

    seen_states: list[dict] = []

    class _DummyWorkflow:
        async def ainvoke(self, state: dict) -> dict:
            seen_states.append(state)
            return {
                "final_answer": FinalAnswer(
                    item="투명 페트병",
                    disposal_category="재활용품(무색페트)",
                    steps=["라벨을 제거하고 압착해 전용함에 배출합니다."],
                    citations=[Citation(doc_id="DICT_0123", title="페트병", source_type="external_recycling_dict")],
                    is_fallback=False,
                )
            }

    async def fake_wf():
        return _DummyWorkflow()

    monkeypatch.setattr(routes_module, "interpret_multimodal_query", mock_interpret_ok)
    monkeypatch.setattr(routes_module, "get_workflow_app", fake_wf)

    ok_resp = client.post(
        "/api/v1/chat/vision",
        data={"query": "이거 어떻게 버려?", "region": "서울특별시 강남구", "session_id": "vis-1"},
        files={"file": ("pet.png", png_bytes, "image/png")},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["item"] == "투명 페트병"
    assert seen_states[0]["user_query"] == "투명 페트병 어떻게 버려?"
    assert seen_states[0]["user_region"] == "서울특별시 강남구"


def test_db_persistence_feedback_and_admin_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.services.database import chat_logs_table, feedback_table, get_engine, reset_db_engine

    clear_all_sessions()
    with get_engine().begin() as conn:
        conn.execute(chat_logs_table.delete())
        conn.execute(feedback_table.delete())

    class _PersistDummyWorkflow:
        async def ainvoke(self, state: dict) -> dict:
            is_fb = "맛집" in state["user_query"]
            return {
                "final_answer": FinalAnswer(
                    item="음식물쓰레기" if not is_fb else "문의하신 대상",
                    disposal_category="음식물류폐기물" if not is_fb else "확인불가 (공식 지침 미등록)",
                    steps=["1층 RFID 배출"] if not is_fb else [],
                    citations=[] if is_fb else [Citation(doc_id="USER_CUSTOM_RULE", title="규칙", source_type="user_custom_rule")],
                    is_fallback=is_fb,
                )
            }

    async def fake_wf():
        return _PersistDummyWorkflow()

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_wf)

    # 1) 세션 커스텀 규칙 및 대화 저장
    upsert = client.post(
        "/api/v1/sessions/persist-1/custom-rules",
        json={"space_name": "행복아파트", "rules": ["음식물은 1층 RFID"]},
    )
    assert upsert.status_code == 200

    c1 = client.post(
        "/api/v1/chat",
        json={"query": "음식물 어떻게 버려?", "region": "서울특별시 강남구", "session_id": "persist-1"},
    )
    assert c1.status_code == 200
    c2 = client.post(
        "/api/v1/chat",
        json={"query": "강남역 맛집 추천해줘", "session_id": "persist-1"},
    )
    assert c2.status_code == 200

    # 2) DB 엔진 초기화(서버 재시작 시뮬레이션) 후에도 세션/커스텀 규칙 유지 확인
    reset_db_engine()
    sess_resp = client.get("/api/v1/sessions/persist-1")
    assert sess_resp.status_code == 200
    sess_data = sess_resp.json()
    assert sess_data["custom_space_name"] == "행복아파트"
    assert sess_data["custom_rules"] == ["음식물은 1층 RFID"]
    assert len(sess_data["turns"]) == 4

    # 3) 피드백 등록(빈 query 422 검증 포함) 및 목록 필터링
    bad_fb = client.post("/api/v1/feedback", json={"query": "   ", "rating": "helpful"})
    assert bad_fb.status_code == 422

    fb_ok = client.post(
        "/api/v1/feedback",
        json={
            "session_id": "persist-1",
            "query": "음식물 어떻게 버려?",
            "answer_summary": "1층 RFID 배출",
            "rating": "helpful",
            "region": "서울특별시 강남구",
        },
    )
    assert fb_ok.status_code == 201

    fb_bad = client.post(
        "/api/v1/feedback",
        json={
            "session_id": "persist-1",
            "query": "강남역 맛집 추천해줘",
            "answer_summary": "확인불가",
            "rating": "unhelpful",
            "comment": "범위 외 안내 테스트",
            "is_fallback": True,
        },
    )
    assert fb_bad.status_code == 201

    unhelpful_only = client.get("/api/v1/admin/feedback", params={"rating": "unhelpful"})
    assert unhelpful_only.status_code == 200
    assert unhelpful_only.json()["total"] == 1
    assert unhelpful_only.json()["items"][0]["comment"] == "범위 외 안내 테스트"

    # 4) 관리자 통계 집계 확인
    metrics_resp = client.get("/api/v1/admin/metrics")
    assert metrics_resp.status_code == 200
    metrics = metrics_resp.json()
    assert metrics["total_sessions"] == 1
    assert metrics["total_queries"] == 2
    assert metrics["fallback_count"] == 1
    assert metrics["fallback_rate"] == 50.0
    assert metrics["helpful_count"] == 1
    assert metrics["unhelpful_count"] == 1
    assert metrics["helpful_rate"] == 50.0
    assert metrics["top_regions"] == [{"region": "서울특별시 강남구", "count": 2}]
    assert len(metrics["recent_queries"]) == 2
    assert len(metrics["recent_unhelpful"]) == 1
    clear_all_sessions()


def test_vision_preprocessing_analyze_and_stream_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    from io import BytesIO
    from types import SimpleNamespace

    from PIL import Image

    from src.services import vision_service

    # 1) 고해상도 이미지(2400x1600) 리사이즈 + JPEG 최적화 검증
    large_buf = BytesIO()
    Image.new("RGB", (2400, 1600), color=(20, 120, 60)).save(large_buf, format="JPEG")
    processed_bytes, mime, meta = vision_service.prepare_photo_for_vision(large_buf.getvalue())
    assert mime == "image/jpeg"
    assert meta["resized"] is True
    assert max(meta["width"], meta["height"]) == 1280
    assert meta["processed_bytes"] > 0

    # 2) _build_suggested_query_from_items 복합·비용 질의 조합 확인
    synthesized = vision_service._build_suggested_query_from_items(
        [
            vision_service.DetectedWasteItem(name="테이크아웃 컵", material_mark="PP", packaging_form="용기"),
            vision_service.DetectedWasteItem(name="빨대", contaminated=True),
        ],
        "이거 어떻게 버려?",
    )
    assert "테이크아웃 컵(PP 용기)" in synthesized and "빨대(오염됨)" in synthesized

    # 3) POST /api/v1/vision/analyze 구조화 응답 & 422 검증
    bad_analyze = client.post(
        "/api/v1/vision/analyze",
        files={"file": ("bad.png", b"invalid-bytes", "image/png")},
    )
    assert bad_analyze.status_code == 422

    async def fake_analyze(image, question="", history=None, detail="auto", client=None):
        assert detail == "auto"
        return (
            vision_service.VisionAnalysisResult(
                is_waste_related=True,
                items=[
                    vision_service.DetectedWasteItem(
                        name="투명 페트병",
                        material_mark="무색페트",
                        packaging_form="용기",
                        contaminated=False,
                    )
                ],
                suggested_query="무색페트 투명 페트병 어떻게 버려?",
                clarification=None,
                summary="라벨이 붙은 투명 페트병입니다.",
            ),
            {"original_width": 2400, "original_height": 1600, "width": 1280, "height": 853, "resized": True},
        )

    monkeypatch.setattr(routes_module, "analyze_waste_photo", fake_analyze)
    analyze_resp = client.post(
        "/api/v1/vision/analyze",
        data={"query": "이거 분리배출 방법"},
        files={"file": ("bottle.jpg", large_buf.getvalue(), "image/jpeg")},
    )
    assert analyze_resp.status_code == 200
    a_data = analyze_resp.json()
    assert a_data["is_waste_related"] is True
    assert a_data["items"][0]["material_mark"] == "무색페트"
    assert a_data["suggested_query"] == "무색페트 투명 페트병 어떻게 버려?"
    assert a_data["image_meta"]["resized"] is True

    # 4) POST /api/v1/chat/vision/stream SSE 이벤트 검증
    class _VisionStreamWorkflow:
        async def astream(self, state, stream_mode="updates"):
            assert state["user_query"] == "무색페트 투명 페트병 어떻게 버려?"
            yield {"retrieve_docs": {"retrieved_chunks": []}}
            yield {
                "generate_answer": {
                    "final_answer": FinalAnswer(
                        item="투명 페트병",
                        disposal_category="재활용품(무색페트)",
                        steps=["내용물을 비우고 라벨을 떼어 전용함에 배출합니다."],
                        citations=[Citation(doc_id="DICT_0123", title="페트병", source_type="external_recycling_dict")],
                        is_fallback=False,
                    )
                }
            }

    async def fake_wf():
        return _VisionStreamWorkflow()

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_wf)
    stream_resp = client.post(
        "/api/v1/chat/vision/stream",
        data={"query": "", "region": "서울특별시 강남구", "session_id": "vis-stream-1"},
        files={"file": ("bottle.jpg", large_buf.getvalue(), "image/jpeg")},
    )
    assert stream_resp.status_code == 200
    events: list[tuple[str, dict]] = []
    cur_ev = ""
    for line in stream_resp.text.splitlines():
        if line.startswith("event: "):
            cur_ev = line.removeprefix("event: ").strip()
        elif line.startswith("data: "):
            events.append((cur_ev, json.loads(line.removeprefix("data: "))))
    ev_types = [ev for ev, _ in events]
    assert "vision" in ev_types and "answer" in ev_types and "done" in ev_types
    vision_ev = next(p for ev, p in events if ev == "vision")
    assert vision_ev["items"][0]["name"] == "투명 페트병"
    answer_ev = next(p for ev, p in events if ev == "answer")
    assert answer_ev["item"] == "투명 페트병"

    # 5) 비폐기물 사진 차단 SSE 검증
    async def fake_non_waste(*args, **kwargs):
        return (
            vision_service.VisionAnalysisResult(
                is_waste_related=False,
                items=[],
                suggested_query="",
                clarification="풍경 사진으로 보입니다. 버리려는 물건을 찍어 주세요.",
                summary="풍경 사진",
            ),
            {"width": 100, "height": 100, "resized": False},
        )

    monkeypatch.setattr(routes_module, "analyze_waste_photo", fake_non_waste)
    non_waste_resp = client.post(
        "/api/v1/chat/vision/stream",
        data={"query": ""},
        files={"file": ("scenery.jpg", large_buf.getvalue(), "image/jpeg")},
    )
    assert non_waste_resp.status_code == 200
    nw_events = []
    cur_ev = ""
    for line in non_waste_resp.text.splitlines():
        if line.startswith("event: "):
            cur_ev = line.removeprefix("event: ").strip()
        elif line.startswith("data: "):
            nw_events.append((cur_ev, json.loads(line.removeprefix("data: "))))
    nw_ans = next(p for ev, p in nw_events if ev == "answer")
    assert nw_ans["is_fallback"] is True
    assert "풍경 사진" in nw_ans["warnings"][0]
    clear_all_sessions()


@pytest.mark.asyncio
async def test_build_parsed_query_from_vision_skips_parse_node_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.graph.nodes import parse_node
    from src.services import vision_service

    analysis = vision_service.VisionAnalysisResult(
        is_waste_related=True,
        items=[
            vision_service.DetectedWasteItem(
                name="음료 페트병",
                material_mark="PET",
                packaging_form="용기",
                contaminated=False,
            )
        ],
        suggested_query="PET 음료 페트병 어떻게 버려?",
        summary="PET 페트병",
    )
    pre_parsed = vision_service.build_parsed_query_from_vision(
        analysis,
        region="서울특별시 강남구",
        query="PET 음료 페트병 어떻게 버려?",
    )
    assert pre_parsed.item == "음료 페트병"
    assert pre_parsed.material == "PET"
    assert pre_parsed.region == "서울특별시 강남구"
    assert pre_parsed.needs_mcp is True

    monkeypatch.setattr(
        parse_node,
        "get_async_openai_client",
        lambda: (_ for _ in ()).throw(AssertionError("parse LLM should be skipped when pre_parsed is set")),
    )
    res = await parse_node.parse_query_node(
        {
            "user_query": "PET 음료 페트병 어떻게 버려?",
            "user_region": "서울특별시 강남구",
            "user_facility": "",
            "parsed_query": pre_parsed,
        }
    )
    assert res["parsed_query"].item == "음료 페트병"
    assert "음료 페트병" in res["search_query"]
    assert "PET" in res["search_query"]


def test_session_listing_rename_and_chat_history_endpoints(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    from sqlalchemy import create_engine, inspect, text

    from src.services.database import _ensure_missing_columns, chat_logs_table, get_engine

    clear_all_sessions()
    with get_engine().begin() as conn:
        conn.execute(chat_logs_table.delete())

    # 1) 구 스키마 SQLite 마이그레이션 호환 검증
    legacy_db = tmp_path / "legacy.db"
    legacy_engine = create_engine(f"sqlite:///{legacy_db.as_posix()}")
    with legacy_engine.begin() as conn:
        conn.execute(text("CREATE TABLE sessions (session_id VARCHAR(128) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE chat_logs (id INTEGER PRIMARY KEY)"))
    _ensure_missing_columns(legacy_engine)
    inspector = inspect(legacy_engine)
    assert "title" in {c["name"] for c in inspector.get_columns("sessions")}
    assert "answer_json" in {c["name"] for c in inspector.get_columns("chat_logs")}
    legacy_engine.dispose()

    class _HistoryDummyWorkflow:
        async def ainvoke(self, state: dict) -> dict:
            q = state["user_query"]
            return {
                "final_answer": FinalAnswer(
                    item="페트병" if "페트" in q else "소파",
                    disposal_category="재활용품(무색페트)" if "페트" in q else "대형폐기물",
                    steps=["라벨 제거 후 배출"] if "페트" in q else ["스티커 부착 후 배출"],
                    warnings=["이물질 세척 필요"],
                    citations=[Citation(doc_id="DICT_0123", title="페트병", source_type="external_recycling_dict")],
                    is_fallback=False,
                )
            }

    async def fake_wf():
        return _HistoryDummyWorkflow()

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_wf)

    assert client.post(
        "/api/v1/chat",
        json={"query": "투명 페트병 어떻게 버려?", "region": "서울특별시 강남구", "session_id": "hist-a"},
    ).status_code == 200
    assert client.post(
        "/api/v1/chat",
        json={"query": "소파 버리는 방법 알려줘", "region": "서울특별시 서초구", "session_id": "hist-b"},
    ).status_code == 200

    # 2) 세션 목록 조회·검색·필터링
    all_sessions = client.get("/api/v1/sessions")
    assert all_sessions.status_code == 200
    s_data = all_sessions.json()
    assert s_data["total"] == 2
    assert s_data["items"][0]["session_id"] == "hist-b"
    assert s_data["items"][1]["title"] == "투명 페트병 어떻게 버려?"
    assert s_data["items"][1]["turn_count"] == 2

    filtered_sessions = client.get("/api/v1/sessions", params={"q": "페트병"})
    assert filtered_sessions.status_code == 200
    assert [s["session_id"] for s in filtered_sessions.json()["items"]] == ["hist-a"]

    # 3) 세션 제목 수정 (PATCH) 및 404 처리
    renamed = client.patch("/api/v1/sessions/hist-a", json={"title": "강남구 페트병 정리방"})
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "강남구 페트병 정리방"
    assert client.patch("/api/v1/sessions/missing-id", json={"title": "없음"}).status_code == 404

    # 4) 상세 채팅 기록 조회·검색·단건 조회·단건 삭제
    hist_list = client.get("/api/v1/history", params={"session_id": "hist-a"})
    assert hist_list.status_code == 200
    h_data = hist_list.json()
    assert h_data["total"] == 1
    log_entry = h_data["items"][0]
    assert log_entry["item"] == "페트병"
    assert log_entry["answer"]["steps"] == ["라벨 제거 후 배출"]
    assert log_entry["answer"]["citations"][0]["doc_id"] == "DICT_0123"

    search_hist = client.get("/api/v1/history", params={"q": "소파", "region": "서울특별시 서초구"})
    assert search_hist.status_code == 200
    assert search_hist.json()["total"] == 1

    log_id = log_entry["id"]
    single = client.get(f"/api/v1/history/{log_id}")
    assert single.status_code == 200
    assert single.json()["query"] == "투명 페트병 어떻게 버려?"

    deleted = client.delete(f"/api/v1/history/{log_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True}
    assert client.get(f"/api/v1/history/{log_id}").status_code == 404
    assert client.get("/api/v1/sessions/hist-a").status_code == 200
    clear_all_sessions()
