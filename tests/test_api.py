from __future__ import annotations

from fastapi.testclient import TestClient

import src.api.routes as routes_module
from src.main import app
from src.schemas.response import Citation, FinalAnswer

client = TestClient(app)


class _DummyWorkflow:
    def __init__(self, handler):
        self._handler = handler
        self.last_state = None

    async def ainvoke(self, state):
        self.last_state = state
        return self._handler(state)


def test_health_check():
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_chat_blank_query_returns_422():
    for blank in ["", "   ", "\n\t"]:
        resp = client.post(
            "/api/v1/chat",
            json={"query": blank, "region": "서초구", "facility": "사무실"},
        )
        assert resp.status_code == 422


def test_chat_normal_with_region_and_facility(monkeypatch):
    def fake_handler(state):
        assert state["user_query"].strip() == "투명 페트병 라벨 떼고 버려?"
        assert state["user_region"].strip() == "서초구"
        assert state["user_facility"].strip() == "사무실"
        return {
            "final_answer": FinalAnswer(
                item="투명 페트병",
                disposal_category="재활용품(페트)",
                steps=["내용물을 비우고 라벨을 제거합니다.", "압축 후 배출합니다."],
                warnings=["이물질이 남지 않도록 헹궈 주세요."],
                local_or_facility_note="사무실 분리수거 스테이션 이용",
                citations=[
                    Citation(
                        doc_id="FAC-01",
                        title="사무실 분리수거 규정",
                        source_type="internal",
                    )
                ],
                is_fallback=False,
            )
        }

    dummy_app = _DummyWorkflow(fake_handler)

    async def fake_get_workflow_app():
        return dummy_app

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)

    resp = client.post(
        "/api/v1/chat",
        json={
            "query": "  투명 페트병 라벨 떼고 버려?  ",
            "region": " 서초구 ",
            "facility": " 사무실 ",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["item"] == "투명 페트병"
    assert data["disposal_category"] == "재활용품(페트)"
    assert data["is_fallback"] is False
    assert len(data["citations"]) == 1
    assert data["citations"][0]["doc_id"] == "FAC-01"


def test_chat_default_optional_fields(monkeypatch):
    def fake_handler(state):
        assert state["user_region"] == ""
        assert state["user_facility"] == ""
        return {
            "final_answer": FinalAnswer(
                item="닭뼈",
                disposal_category="일반쓰레기(종량제)",
                steps=["종량제 봉투에 담아 배출합니다."],
                warnings=["음식물류폐기물 수거함에 넣지 마세요."],
                local_or_facility_note=None,
                citations=[
                    Citation(
                        doc_id="SIGUNGU_경상남도_밀양시_053",
                        title="밀양시 배출 방법",
                        source_type="external_local_rule",
                    )
                ],
                is_fallback=False,
            )
        }

    dummy_app = _DummyWorkflow(fake_handler)

    async def fake_get_workflow_app():
        return dummy_app

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)

    resp = client.post(
        "/api/v1/chat",
        json={"query": "닭뼈도 음식물쓰레기인가요?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["disposal_category"] == "일반쓰레기(종량제)"
    assert data["local_or_facility_note"] is None


def test_chat_ood_fallback(monkeypatch):
    def fake_handler(state):
        return {
            "final_answer": FinalAnswer(
                item="주식 시장 전망",
                disposal_category="확인불가 (공식 지침 미등록)",
                steps=[],
                warnings=["국내 생활·재활용 폐기물 분리배출 범위 밖(OOD) 질의입니다."],
                local_or_facility_note=None,
                citations=[],
                is_fallback=True,
            )
        }

    dummy_app = _DummyWorkflow(fake_handler)

    async def fake_get_workflow_app():
        return dummy_app

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)

    resp = client.post(
        "/api/v1/chat",
        json={"query": "내일 주식 시장 전망 알려줘"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_fallback"] is True
    assert data["citations"] == []


def test_chat_missing_final_answer_returns_500(monkeypatch):
    def fake_handler(state):
        return {}

    dummy_app = _DummyWorkflow(fake_handler)

    async def fake_get_workflow_app():
        return dummy_app

    monkeypatch.setattr(routes_module, "get_workflow_app", fake_get_workflow_app)

    resp = client.post(
        "/api/v1/chat",
        json={"query": "페트병 어떻게 버려?"},
    )
    assert resp.status_code == 500


def test_readiness_check_ready_and_unavailable(monkeypatch):
    resp = client.get("/api/v1/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["checks"]["workflow"]["ok"] is True
    assert body["checks"]["chroma"]["doc_count"] > 0
    assert body["checks"]["price_csv"]["ok"] is True
    assert body["checks"]["schedule_csv"]["ok"] is True
    assert body["checks"]["database"]["ok"] is True

    monkeypatch.setattr(
        routes_module,
        "get_chroma_collection",
        lambda: (_ for _ in ()).throw(RuntimeError("chroma down")),
    )
    fail_resp = client.get("/api/v1/ready")
    assert fail_resp.status_code == 503
    fail_body = fail_resp.json()
    assert fail_body["status"] == "not_ready"
    assert fail_body["checks"]["chroma"]["ok"] is False
    assert fail_body["checks"]["chroma"]["detail"] == "RuntimeError"