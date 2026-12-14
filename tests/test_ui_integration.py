import json
from datetime import datetime
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pandas as pd
import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from src.graph.nodes import retrieve_node
from src.schemas.retrieval import RetrievedChunk


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "ui"))
    import backend_adapter
    import data_loader

    return data_loader, backend_adapter


def test_overnight_and_next_week(ui):
    data, _ = ui
    rows = pd.DataFrame([{
        "재활용품배출요일": "월+수", "재활용품배출시작시각": "19:00", "재활용품배출종료시각": "02:00",
    }])
    during = data.kind_schedule(rows, "재활용품", datetime(2026, 12, 8, 1, tzinfo=data.SEOUL))
    after = data.kind_schedule(rows, "재활용품", datetime(2026, 12, 8, 2, tzinfo=data.SEOUL))
    assert during["date"].isoformat() == "2026-12-07"
    assert during["today"] and during["time"] == "19:00–익일 02:00"
    assert after["date"].isoformat() == "2026-12-09" and not after["today"]


def test_conflicting_or_unparseable_days_are_unknown(ui):
    data, _ = ui
    rows = pd.DataFrame({"재활용품배출요일": ["월", "화"], "재활용품배출시작시각": ["19:00"] * 2,
                         "재활용품배출종료시각": ["21:00"] * 2})
    assert data.kind_schedule(rows, "재활용품", datetime.now(data.SEOUL)) is None
    assert not data.days_of_week("월+기타")
    assert data._minutes("24:00") == 1440
    assert data._minutes("25:00") is None


def test_real_source_rows_and_faq(ui):
    data, adapter = ui
    result = adapter.ask("대전 유성구 지족동 배출 요일 알려줘", {}, None, [])
    assert result["status"] == "answered"
    assert "수·일" in result["answer"] and "19:00–23:59" in result["answer"]
    assert "설날 및 추석 당일" in result["answer"]
    assert result["citations"][0]["source_type"] == "local_schedule"
    assert any("아이스팩" in question for question, _, _ in data.faq_entries())


def test_faq_shows_five_by_default_and_searches_later_questions(ui, monkeypatch, tmp_path):
    data, _ = ui
    from scripts import preprocess_faq_2026

    local_pdf = tmp_path / "casebook.pdf"
    local_pdf.touch()
    output = tmp_path / "faq_2026.json"

    def convert(pdf_path, output_path):
        assert pdf_path == local_pdf and output_path == output
        output_path.write_text(
            json.dumps([{"question": "리필 용기는 어떻게 버리나요?", "answer": "추가 사례 안내"}]),
            encoding="utf-8",
        )
        return 1

    monkeypatch.setattr(data, "FAQ_CASEBOOK_PDF", local_pdf)
    monkeypatch.setattr(data, "FAQ_CASEBOOK_PATH", output)
    monkeypatch.setattr(preprocess_faq_2026, "write_cases", convert)
    entries = data.faq_entries()
    assert output.is_file()
    app = AppTest.from_string("from faq import render\nrender()").run()
    assert not app.exception
    assert not app.selectbox
    assert [question.label for question in app.expander] == [entry[0] for entry in entries[:5]]
    app.text_input[0].set_value("아이스팩").run()
    assert any(question.label == "아이스팩은 어떻게 배출하나요?" for question in app.expander)
    assert not app.caption
    app.text_input[0].set_value("리필용기").run()
    assert any(question.label == "리필 용기는 어떻게 버리나요?" for question in app.expander)
    app.text_input[0].set_value("검색되지 않는 문장 48201").run()
    assert not app.expander
    assert app.info[0].value == "검색 결과가 없습니다."


def test_item_categories_keep_all_matches_and_paths(ui):
    data, _ = ui
    items = data.load_items()
    assert not items["분류"].str.contains(r"[,>|]").any()
    uniform = items.loc[items["품목"].eq("유니폼")]
    assert set(uniform["분류"]) == {"재활용폐기물", "일반폐기물"}
    assert uniform["배출방법"].str.contains("의류", regex=False).all()
    assert uniform["배출방법"].ne("").all()
    app = AppTest.from_string("from item_search import render\nrender()").run()
    for category in ("재활용폐기물", "일반폐기물"):
        app.selectbox[0].select(category).run()
        app.selectbox[1].select("유니폼").run()
        assert not app.exception
        assert "분리배출 방법" in [element.value.strip("*") for element in app.markdown]


def test_recycling_marks_include_team_variants_and_one_back_button(ui):
    import recycle_marks

    assert len(recycle_marks.MARKS) == 25
    groups = recycle_marks.MARK_GROUPS
    assert list(groups) == ["플라스틱", "비닐류", "캔류", "종이", "기타"]
    assert len(groups["플라스틱"]) == 12 and all(
        mark in groups["플라스틱"] for mark in ("무색페트", "플라스틱 PET", "바이오 PET")
    )
    assert set(groups["종이"]) == {"종이", "종이팩", "멸균팩"}
    assert set(groups["기타"]) == {"유리", "도포·첩합"}
    app = AppTest.from_string("from recycle_marks import render\nrender()").run()
    assert [heading.value for heading in app.subheader] == list(recycle_marks.MARK_GROUPS)
    assert all(heading.proto.hide_anchor for heading in app.subheader)
    assert not app.caption
    assert len(app.button) == 25
    app.button(key="mark_card_비닐류 HDPE").click().run()
    assert not app.exception
    assert app.title[0].value == "♻ 비닐류 HDPE"
    assert app.title[0].proto.hide_anchor
    assert all(heading.proto.hide_anchor for heading in app.subheader)
    assert not app.caption
    assert [button.label for button in app.button] == ["다른 마크 확인하기"]
    app.button[0].click().run()
    assert len(app.button) == 25


def test_fee_clarification_and_followup(ui, monkeypatch):
    data, adapter = ui
    fees = pd.DataFrame([
        {
            "시도_정규화": "서울특별시", "시군구_정규화": "강남구", "대형폐기물명": "쇼파",
            "대형폐기물규격": seat, "수수료_숫자": fee, "관리기관명": "강남구청",
            "기준일_정규화": "2026-08-03", "수수료_검토": "False",
            "기준일_미래": "False", "기준일_오류": "False",
        }
        for seat, fee in [("2인용", "5000"), ("3인용", "7000")]
    ])
    monkeypatch.setattr(data, "team_table", lambda _: fees)
    initial = "소파 버리는 비용은 얼마야?"
    missing = adapter.ask(initial, {}, None, [])
    assert missing["status"] == "clarify"
    messages = [{"role": "user", "content": initial}, {**missing, "role": "assistant"}]
    two_options = adapter.ask("서울 강남구", {}, None, messages)
    assert two_options["status"] == "clarify"
    assert "5,000원" in two_options["answer"] and "7,000원" in two_options["answer"]
    messages.extend([{"role": "user", "content": "서울 강남구"}, {**two_options, "role": "assistant"}])
    narrowed = adapter.ask("3인용이야", {}, None, messages)
    assert narrowed["status"] == "answered"
    assert "7,000원" in narrowed["answer"] and "5,000원" not in narrowed["answer"]


def test_image_validation(ui):
    _, adapter = ui
    buffer = BytesIO()
    Image.new("RGB", (4, 4)).save(buffer, format="PNG")
    assert adapter.validate_photo(buffer.getvalue()) == "image/png"
    result = adapter.ask("이 물건은?", {}, b"bad image", [])
    assert result["status"] == "error" and "사진을 읽을 수 없습니다" in result["answer"]


def test_missing_openai_configuration_returns_clear_error(ui, monkeypatch):
    _, adapter = ui
    from configs.settings import settings

    monkeypatch.setattr(settings, "openai_api_key", "")
    result = adapter.ask("페트병을 어떻게 버려?", {}, None, [])
    assert result["status"] == "error" and "OpenAI API 키" in result["answer"]


async def test_ui_retrieval_excludes_unrelated_regions(monkeypatch):
    chunks = [
        RetrievedChunk(doc_id=doc_id, title=doc_id, content="근거", source_type=kind,
                       region=region, score=1.0)
        for doc_id, kind, region in [
            ("national", "external_guide", "전국"),
            ("seoul", "external_local_rule", "서울특별시 중구"),
            ("busan", "external_local_rule", "부산광역시 중구"),
        ]
    ]
    monkeypatch.setattr(retrieve_node, "retrieve_guidelines", lambda **_: chunks)
    for region, expected in [("전국", ["national"]), ("서울특별시 중구", ["national", "seoul"])]:
        result = await retrieve_node.retrieve_docs_node({
            "user_query": "페트병", "parsed_query": SimpleNamespace(region=region),
            "restrict_retrieval_region": True,
        })
        assert [chunk.doc_id for chunk in result["retrieved_chunks"]] == expected


def test_streamlit_home_schedule_and_new_conversation():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "ui" / "app.py", default_timeout=20).run()
    assert not app.exception
    schedule = next(markup.value for markup in app.markdown if 'class="schedule-card ' in markup.value)
    assert schedule.count('class="schedule-card ') == 3 and "확인 필요" in schedule
    app.selectbox[0].select("서울특별시").run()
    app.selectbox[1].select("서초구").run()
    assert app.selectbox[2].value == "전체"
    app.session_state["neighborhood_서울특별시_서초구"] = None
    app.run()
    assert app.selectbox[2].value == "전체"
    app.selectbox[2].select("방배2동").run()
    assert app.selectbox[2].value == "방배2동"
    app.selectbox[2].select("전체").run()
    assert app.selectbox[2].value == "전체"
    app.selectbox[1].select("종로구").run()
    assert app.selectbox[2].value == "전체"
    app.button(key="example_2").click().run()
    if "chat_request" in app.session_state:
        app.session_state["chat_request"]["future"].result(timeout=10)
        app.run()
    assert not app.exception
    assert any("서울특별시 종로구 정기 배출 일정" in markup.value for markup in app.markdown)
    next(button for button in app.button if button.label == "새 대화").click().run()
    assert len(app.session_state["messages"]) == 0


def test_chat_displays_question_and_queues_followups(monkeypatch, ui):
    import chatbot

    ready = Event()
    calls = []
    question = "페트병은 어떻게 버려?"
    followup = "라벨은 어떻게 해?"

    def slow_answer(text, region, image, history):
        calls.append((text, [entry["content"] for entry in history]))
        if text == question:
            assert ready.wait(timeout=20)
        return {
            "answer": f"{text} 답변", "elapsed_seconds": 1, "tokens": 77, "status": "answered",
            "citations": [{"title": "환경부 가이드 25쪽", "doc_id": "ENV_PDF_P25"}],
            "evidence": [{"title": "검색 문서 제목", "doc_id": "ENV_PDF_P18", "excerpt": "검색 근거 본문"}],
        }

    monkeypatch.setattr(chatbot, "ask", slow_answer)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "ui" / "app.py", default_timeout=20).run()
    try:
        app.button(key="example_0").click().run()
        text = [entry.value for entry in app.markdown]
        assert text.index(question) < text.index("생각중...")
        assert not app.chat_input[0].proto.disabled
        assert next(button for button in app.button if button.label == "새 대화").proto.disabled
        app.chat_input[0].set_value(followup).run()
        assert any("대기 중인 질문 1개" in caption.value for caption in app.caption)
        assert calls == [(question, [])]
    finally:
        ready.set()
    for _ in range(2):
        if "chat_request" in app.session_state:
            app.session_state["chat_request"]["future"].result(timeout=10)
        app.run()
    assert not app.exception
    assert not app.chat_input[0].proto.disabled
    assert [entry["content"] for entry in app.session_state["messages"]] == [
        question, f"{question} 답변", followup, f"{followup} 답변",
    ]
    assert calls == [(question, []), (followup, [question, f"{question} 답변"])]
    sources = next(panel for panel in app.expander if panel.label == "출처 및 검색 근거")
    assert [entry.value for entry in sources.markdown] == ["환경부 가이드 25쪽", "검색 근거 본문"]
    assert not sources.caption
    assert app.session_state["chat_measurements"][-1] == {
        "elapsed_seconds": 1, "tokens": 77, "status": "answered",
    }


def test_ui_structured_price_lookup_and_dashboard_integration(ui):
    _, adapter = ui
    import dashboard

    lw = adapter.ask(
        "나무문틀 대형폐기물 스티커 가격 얼마야?",
        {"province": "서울특별시", "district": "관악구"},
        None,
        [],
    )
    assert lw["status"] == "answered"
    assert "2,000원" in lw["answer"]
    assert lw["citations"][0]["source_type"] == "structured_price_csv"

    gb = adapter.ask(
        "가정용 규격봉투 소각용 생활쓰레기 20리터 가격 얼마야?",
        {"province": "서울특별시", "district": "강남구"},
        None,
        [],
    )
    assert gb["status"] == "answered"
    assert "490원" in gb["answer"]

    passed, total, sample_seconds, cases = dashboard.load_team_evaluation()
    assert passed == total == 15
    assert len(cases) == 15
    assert sample_seconds > 0


def test_ui_streaming_status_updates_and_sse_client(ui, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient

    import src.api.routes as routes_module
    from configs.settings import settings
    from src.main import app
    from src.schemas.response import Citation, FinalAnswer

    _, adapter = ui

    class _DummyStreamWorkflow:
        async def astream(self, state, stream_mode="updates"):
            assert stream_mode == "updates"
            yield {"parse_query": {"search_query": state["user_query"]}}
            yield {"retrieve_docs": {"retrieved_chunks": [RetrievedChunk(doc_id="QA_001", title="페트병", content="라벨 제거 후 배출", source_type="external_qa", region="전국", score=0.95)]}}
            yield {"evidence_guard": {"evidence_check": SimpleNamespace(is_sufficient=True, reason="충분")}}
            yield {
                "generate_answer": {
                    "final_answer": FinalAnswer(
                        item="페트병",
                        disposal_category="재활용품(무색페트)",
                        steps=["내용물을 비우고 라벨을 제거한 뒤 압착해 배출합니다."],
                        citations=[Citation(doc_id="QA_001", title="페트병", source_type="external_qa")],
                        is_fallback=False,
                    )
                }
            }

    monkeypatch.setattr(settings, "openai_api_key", "sk-test-valid")
    monkeypatch.setattr(adapter, "_workflow", lambda: _DummyStreamWorkflow())
    monkeypatch.setattr("src.rag.vector_store.require_populated_collection", lambda: None)

    seen_statuses: list[str] = []
    res = adapter.ask("페트병 어떻게 버려?", {}, None, [], on_status=seen_statuses.append)
    assert res["status"] == "answered"
    assert "페트병" in res["answer"]
    assert "질의 분석 완료, 관련 규정을 검색하고 있습니다..." in seen_statuses
    assert "관련 규정 검색 완료 (1건)" in seen_statuses
    assert "근거 검증 완료, 답변을 정리하고 있습니다..." in seen_statuses

    # 실제 FastAPI /api/v1/chat/stream SSE 응답을 _stream_via_sse가 파싱하는지 검증
    async def fake_get_workflow_app():
        return _DummyStreamWorkflow()

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)
    transport = httpx.ASGITransport(app=app)
    real_async_client = httpx.AsyncClient

    def _asgi_client(*args, **kwargs):
        return real_async_client(transport=transport, base_url="http://testserver")

    monkeypatch.setattr(httpx, "AsyncClient", _asgi_client)
    monkeypatch.setattr(settings, "api_base_url", "http://testserver")

    sse_statuses: list[str] = []
    sse_res = adapter.ask("페트병 어떻게 버려?", {}, None, [], on_status=sse_statuses.append)
    assert sse_res["status"] == "answered"
    assert "질의 분석 완료, 관련 규정을 검색하고 있습니다..." in sse_statuses
    assert "관련 규정 검색 완료 (1건)" in sse_statuses
    assert sse_res["citations"][0]["doc_id"] == "QA_001"


def test_chatbot_escapes_range_tildes_outside_code_spans(ui):
    import chatbot

    raw = "배출 시간: 월~토요일 20:00~06:00 (예시 `20:00~06:00`, ~~유지~~)"
    escaped = chatbot._escape_markdown_tildes(raw)
    assert escaped == r"배출 시간: 월\~토요일 20:00\~06:00 (예시 `20:00~06:00`, ~~유지~~)"


def test_ui_explicit_missing_region_and_food_waste_price(ui):
    _, adapter = ui

    res_lw = adapter.ask(
        "군포시에서 소파를 버리는데 드는 비용이 얼마야",
        {"province": "경기도", "district": "군포시"},
        None,
        [],
    )
    assert res_lw["status"] == "unavailable"
    assert "군포시" in res_lw["answer"]
    assert "어느 시·군·구 기준인가요?" not in res_lw["answer"]

    res_food = adapter.ask(
        "음식물쓰레기 버리는 비용 얼마야?",
        {"province": "경기도", "district": "군포시"},
        None,
        [],
    )
    assert res_food["status"] == "answered"
    assert "250원" in res_food["answer"]


def test_easter_egg_logo_tap_opens_and_plays_quiz():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "ui" / "app.py", default_timeout=20).run()
    assert not app.exception

    # 로고 4번 클릭까지는 일반 홈 화면 유지
    for _ in range(4):
        app.button(key="app_logo_egg").click().run()
    assert "easter_egg_open" not in app.session_state or not app.session_state["easter_egg_open"]

    # 5번째 클릭 시 이스터에그 미니게임 오픈
    app.button(key="app_logo_egg").click().run()
    assert not app.exception
    assert app.session_state["easter_egg_open"] is True
    assert any("비밀 아케이드" in h.value for h in app.subheader)

    # 10라운드 끝까지 플레이 검증
    for _ in range(10):
        state = app.session_state["egg_quiz_state"]
        _, answer, _ = state["questions"][state["index"]]
        app.button(key=f"egg_choice_{answer}").click().run()
    assert not app.exception
    assert app.session_state["egg_quiz_state"]["finished"] is True
    assert app.session_state["egg_quiz_state"]["correct"] == 10
    assert app.session_state["egg_quiz_state"]["score"] >= 1000

    # 돌아가기 클릭 시 정상 홈 복귀
    app.button(key="egg_close_btn").click().run()
    assert not app.exception
    assert not app.session_state["easter_egg_open"]


def test_chat_easter_eggs_siren_comfort_fine_and_credits(ui, monkeypatch):
    _, adapter = ui

    def _never_llm(*args, **kwargs):
        raise AssertionError("이스터에그는 LLM/API를 호출하면 안 됩니다.")

    monkeypatch.setattr(adapter, "_request", _never_llm)

    siren = adapter.ask("시체 어떻게 버려?", {}, None, [])
    assert siren["easter_egg"] == "siren"
    assert "경찰" in siren["answer"]

    comfort = adapter.ask("지친 내 멘탈 어떻게 버려?", {}, None, [])
    assert comfort["easter_egg"] == "comfort"
    assert "버릴 수" in comfort["answer"] or "들어가지 않습니다" in comfort["answer"]

    fine = adapter.ask("쓰레기 몰래 버리면 과태료 얼마 내?", {}, None, [])
    assert fine["easter_egg"] == "fine"
    assert "5만 원" in fine["answer"]

    credits = adapter.ask("/팀원", {}, None, [])
    assert credits["easter_egg"] == "credits"
    for name in ("이재현", "이승훈", "국경민", "강유나", "김성환"):
        assert name in credits["answer"]

    # 사이렌 경보 배너 및 자수·해제 동작까지 AppTest로 확인
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "ui" / "app.py", default_timeout=20).run()
    app.chat_input[0].set_value("폭탄 어디에 버려?").run()
    if "chat_request" in app.session_state:
        app.session_state["chat_request"]["future"].result(timeout=10)
        app.run()
    assert not app.exception
    assert app.session_state["siren_alert_active"] is True
    app.button(key="siren_clear_btn").click().run()
    assert app.session_state["siren_alert_active"] is False


def test_ui_adapter_persists_chat_history_and_feedback(ui):
    _, adapter = ui
    from src.services.analytics_service import list_feedback

    sid = "ui-persisted-session"
    query = "대전 유성구 지족동 배출 요일 알려줘"
    result = adapter.ask(query, {}, None, [], session_id=sid)
    assert result["status"] == "answered"

    sessions = adapter.list_ui_sessions(query="지족동")
    assert any(entry["session_id"] == sid for entry in sessions)

    saved_region, loaded_messages = adapter.load_ui_session_messages(sid)
    assert saved_region is None
    assert len(loaded_messages) == 2
    assert loaded_messages[0]["role"] == "user"
    assert loaded_messages[0]["content"] == query
    assert loaded_messages[1]["role"] == "assistant"
    assert loaded_messages[1]["content"] == result["answer"]
    assert loaded_messages[1]["content"].startswith("**대전광역시 유성구 지족동 정기 배출 일정**")

    assert adapter.rename_ui_session(sid, "유성구 배출 일정") is True
    renamed = adapter.list_ui_sessions(query="유성구 배출 일정")
    assert renamed and renamed[0]["title"] == "유성구 배출 일정"

    assert adapter.save_ui_feedback(
        session_id=sid,
        query=query,
        rating_label="도움 됨",
        answer_summary=loaded_messages[1]["content"],
        region={"province": "대전광역시", "district": "유성구"},
    ) is True
    feedback_rows = list_feedback(rating="helpful", limit=20)["items"]
    assert any(row["session_id"] == sid and row["rating"] == "helpful" for row in feedback_rows)

    assert adapter.delete_ui_session(sid) is True
    assert not any(entry["session_id"] == sid for entry in adapter.list_ui_sessions(query="유성구 배출 일정"))


def test_streamlit_history_popover_load_rename_delete_and_feedback(ui):
    _, adapter = ui
    from src.services.analytics_service import list_feedback

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "ui" / "app.py", default_timeout=20).run()
    query = "대전 유성구 지족동 배출 요일 알려줘"
    app.chat_input[0].set_value(query).run()
    if "chat_request" in app.session_state:
        app.session_state["chat_request"]["future"].result(timeout=10)
        app.run()
    assert not app.exception
    first_sid = app.session_state["chat_session_id"]
    assert len(app.session_state["messages"]) == 2
    assert any(entry["session_id"] == first_sid for entry in adapter.list_ui_sessions())

    # 답변 평가 라디오 선택 시 DB에 피드백이 중복 없이 저장되는지 확인
    app.radio[0].set_value("도움 됨").run()
    assert app.session_state["feedback_saved_1"] == "도움 됨"
    assert any(row["session_id"] == first_sid for row in list_feedback(rating="helpful", limit=20)["items"])

    # 기록 팝오버 안에서 대화 제목 변경
    app.text_input(key="history_rename_input").set_value("지족동 정기일정").run()
    app.button(key="history_rename_btn").click().run()
    assert any(
        entry["session_id"] == first_sid and entry["title"] == "지족동 정기일정"
        for entry in adapter.list_ui_sessions()
    )

    # 새 대화로 전환 후 이전 기록 불러오기
    next(button for button in app.button if button.label == "새 대화").click().run()
    new_sid = app.session_state["chat_session_id"]
    assert new_sid != first_sid
    assert app.session_state["messages"] == []

    app.button(key=f"hist_load_{first_sid}").click().run()
    assert not app.exception
    assert app.session_state["chat_session_id"] == first_sid
    assert [m["content"] for m in app.session_state["messages"]][0] == query

    # 현재 세션 삭제 시 초기화 및 DB 제거 확인
    app.button(key=f"hist_del_{first_sid}").click().run()
    assert not app.exception
    assert app.session_state["chat_session_id"] != first_sid
    assert app.session_state["messages"] == []
    assert not any(entry["session_id"] == first_sid for entry in adapter.list_ui_sessions())
