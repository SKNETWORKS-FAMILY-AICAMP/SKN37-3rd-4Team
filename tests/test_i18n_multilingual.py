from __future__ import annotations

import io
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from streamlit.testing.v1 import AppTest

from src.api import routes as api_routes
from src.main import app
from src.schemas.response import Citation, FinalAnswer
from src.services.i18n_service import (
    SUPPORTED_LANGUAGES,
    detect_language,
    normalize_lang_code,
    resolve_target_language,
)
from src.services.vision_service import VisionAnalysisResult

UI_DIR = Path(__file__).resolve().parents[1] / "ui"


class _FakeWorkflowApp:
    def __init__(self) -> None:
        self.seen_states: list[dict] = []

    async def ainvoke(self, state: dict) -> dict:
        self.seen_states.append(state)
        return {
            "final_answer": FinalAnswer(
                item="페트병",
                disposal_category="플라스틱류",
                steps=["내용물을 비우고 라벨을 제거한 뒤 압착해 배출하세요."],
                warnings=["이물질이 남아 있으면 일반쓰레기(종량제봉투)로 버리세요."],
                local_or_facility_note="주민센터 수거함 이용 가능",
                citations=[Citation(doc_id="ENV_PET_01", title="환경부 가이드", source_type="env_guide")],
                is_fallback=False,
            )
        }


def _tiny_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(47, 107, 87)).save(buf, format="PNG")
    return buf.getvalue()


def test_detect_and_normalize_all_supported_languages() -> None:
    for code in ("ko", "en", "zh-CN", "zh-TW", "vi", "th", "ja", "uz", "ru"):
        assert code in SUPPORTED_LANGUAGES

    assert normalize_lang_code("auto") == "auto"
    assert normalize_lang_code("zh") == "zh-CN"
    assert normalize_lang_code("zh_tw") == "zh-TW"
    assert normalize_lang_code("vn") == "vi"

    assert detect_language("페트병 어떻게 버려?") == "ko"
    assert detect_language("How do I recycle a plastic bottle?") == "en"
    assert detect_language("我怎么分类塑料瓶和废电池？") == "zh-CN"
    assert detect_language("請問塑膠瓶和廢電池應該怎麼回收分類？") == "zh-TW"
    assert detect_language("Tôi vứt pin cũ và chai nhựa ở đâu?") == "vi"
    assert detect_language("ขวดพลาสติกทิ้งอย่างไร") == "th"
    assert detect_language("ペットボトルはどうやって捨てますか？") == "ja"
    assert detect_language("Plastik butilkani qanday tashlash kerak?") == "uz"
    assert detect_language("Куда выбросить пластиковую бутылку?") == "ru"

    # 명시적 lang 파라미터가 auto 감지를 우선한다
    assert resolve_target_language("vi", "How do I throw away plastic?") == "vi"
    assert resolve_target_language("auto", "我怎么分类塑料瓶？") == "zh-CN"
    assert resolve_target_language("auto", "페트병 버리는 법") == "ko"


def test_chat_api_auto_detects_and_translates_while_preserving_ko_rag(monkeypatch) -> None:
    fake_wf = _FakeWorkflowApp()

    async def fake_get_workflow():
        return fake_wf

    async def fake_prepare_ko(query: str, *, client=None) -> str:
        return "강남구에서 페트병 어떻게 버려?"

    async def fake_translate_answer(ans: FinalAnswer, target_lang: str, *, client=None) -> FinalAnswer:
        return FinalAnswer(
            item=f"[{target_lang}] {ans.item}",
            disposal_category=f"[{target_lang}] {ans.disposal_category}",
            steps=[f"[{target_lang}] Empty, remove label, compress, and recycle."],
            warnings=[f"[{target_lang}] Put dirty ones in volume-based bag (종량제봉투)."],
            local_or_facility_note=f"[{target_lang}] Community Center available.",
            citations=ans.citations,
            is_fallback=ans.is_fallback,
        )

    monkeypatch.setattr(api_routes, "get_workflow_app", fake_get_workflow)
    monkeypatch.setattr(api_routes, "prepare_korean_query", fake_prepare_ko)
    monkeypatch.setattr(api_routes, "translate_final_answer", fake_translate_answer)

    client = TestClient(app)

    # 1) 영어 질문 + lang=auto -> 내부 검색은 한국어로, 응답은 영어로
    resp = client.post(
        "/api/v1/chat",
        json={"query": "How do I dispose of a plastic bottle in Gangnam?", "lang": "auto"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert fake_wf.seen_states[0]["user_query"] == "강남구에서 페트병 어떻게 버려?"
    assert body["item"].startswith("[en]")
    assert "종량제봉투" in body["warnings"][0]
    assert body["citations"][0]["doc_id"] == "ENV_PET_01"

    # 2) 2차 언어 명시(태국어 th) + SSE 스트리밍
    with client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={"query": "페트병 버리는 법", "lang": "th"},
    ) as stream_resp:
        assert stream_resp.status_code == 200
        raw_sse = stream_resp.read().decode("utf-8")
    assert '"[th] 페트병"' in raw_sse


def test_vision_and_nearby_endpoints_support_lang_parameter(monkeypatch) -> None:
    fake_wf = _FakeWorkflowApp()

    async def fake_get_workflow():
        return fake_wf

    async def fake_analyze_photo(*, image, question="", history=None, detail="auto", client=None):
        return (
            VisionAnalysisResult(
                is_waste_related=True,
                summary="투명 페트병 사진입니다.",
                items=[],
                suggested_query="투명 페트병 어떻게 버려?",
                clarification=None,
            ),
            {"width": 32, "height": 32},
        )

    async def fake_translate_md(text: str, target_lang: str, *, client=None) -> str:
        return f"[{target_lang}] {text}"

    async def fake_translate_answer(ans: FinalAnswer, target_lang: str, *, client=None) -> FinalAnswer:
        return FinalAnswer(
            item=f"[{target_lang}] {ans.item}",
            disposal_category=f"[{target_lang}] {ans.disposal_category}",
            steps=[f"[{target_lang}] {s}" for s in ans.steps],
            warnings=ans.warnings,
            citations=ans.citations,
            is_fallback=ans.is_fallback,
        )

    async def fake_translate_list(items: list[str], target_lang: str, *, client=None) -> list[str]:
        return [f"[{target_lang}] {x}" for x in items]

    monkeypatch.setattr(api_routes, "get_workflow_app", fake_get_workflow)
    monkeypatch.setattr(api_routes, "analyze_waste_photo", fake_analyze_photo)
    monkeypatch.setattr(api_routes, "translate_markdown_text", fake_translate_md)
    monkeypatch.setattr(api_routes, "translate_final_answer", fake_translate_answer)
    monkeypatch.setattr(api_routes, "translate_text_list", fake_translate_list)

    client = TestClient(app)

    # /vision/analyze: suggested_query는 한국어 검색용 유지, summary는 목표 언어로 번역
    v_resp = client.post(
        "/api/v1/vision/analyze",
        files={"file": ("pet.png", _tiny_png_bytes(), "image/png")},
        data={"query": "這是什麼怎麼丟？", "lang": "auto"},
    )
    assert v_resp.status_code == 200
    v_body = v_resp.json()
    assert v_body["suggested_query"] == "투명 페트병 어떻게 버려?"
    assert v_body["summary"].startswith("[zh-TW]")

    # /chat/vision: 사진만으로 요청해도 lang="uz" 지정 시 우즈베크어로 최종 응답
    cv_resp = client.post(
        "/api/v1/chat/vision",
        files={"file": ("pet.png", _tiny_png_bytes(), "image/png")},
        data={"query": "", "lang": "uz"},
    )
    assert cv_resp.status_code == 200
    assert cv_resp.json()["item"].startswith("[uz]")

    # /collection-points/nearby?lang=ja
    np_resp = client.get("/api/v1/collection-points/nearby", params={"lang": "ja"})
    assert np_resp.status_code == 200
    assert any(line.startswith("[ja]") for line in np_resp.json()["guidance"])


def test_ui_adapter_and_chatbot_multilingual_flow(monkeypatch) -> None:
    if str(UI_DIR) not in sys.path:
        sys.path.insert(0, str(UI_DIR))
    import backend_adapter as adapter
    import src.services.i18n_service as i18n_svc

    async def fake_prepare_ko(query: str, *, client=None) -> str:
        return "대전 유성구 지족동 배출 요일 알려줘"

    async def fake_translate_md(text: str, target_lang: str, *, client=None) -> str:
        return f"[{target_lang}] Regular collection schedule for Jijok-dong:\n{text}"

    monkeypatch.setattr(i18n_svc, "prepare_korean_query", fake_prepare_ko)
    monkeypatch.setattr(i18n_svc, "translate_markdown_text", fake_translate_md)

    res = adapter.ask(
        "When is trash collection in Jijok-dong?",
        {},
        None,
        [],
        lang="auto",
    )
    assert res["status"] == "answered"
    assert res["answer"].startswith("[en] Regular collection schedule")

    app_test = AppTest.from_file(Path(__file__).resolve().parents[1] / "ui" / "app.py", default_timeout=20).run()
    assert not app_test.exception
    assert app_test.selectbox(key="chat_lang_code").value == "auto"


async def test_i18n_structured_parse_uses_valid_parse_kwargs() -> None:
    from types import SimpleNamespace
    from src.services.i18n_service import prepare_korean_query, translate_final_answer

    captured_calls: list[dict] = []

    class _FakeCompletions:
        async def parse(self, **kwargs):
            captured_calls.append(kwargs)
            schema = kwargs["response_format"]
            if schema.__name__ == "_NormalizedKoreanQuery":
                parsed = schema(korean_query="페트병 어떻게 버려?")
            else:
                parsed = schema(
                    item="PET bottle (페트병)",
                    disposal_category="Plastic (플라스틱류)",
                    steps=["Remove label and compress."],
                    warnings=["Rinse before disposal."],
                    local_or_facility_note=None,
                )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))],
                usage=None,
            )

    fake_client = SimpleNamespace(
        beta=SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))
    )

    ko_q = await prepare_korean_query("How do I recycle a PET bottle?", client=fake_client)
    assert ko_q == "페트병 어떻게 버려?"

    translated = await translate_final_answer(
        FinalAnswer(
            item="페트병",
            disposal_category="플라스틱류",
            steps=["라벨을 떼고 압축해 배출하세요."],
            warnings=["깨끗이 헹궈서 버리세요."],
        ),
        "en",
        client=fake_client,
    )
    assert translated.item == "PET bottle (페트병)"
    assert all("temperature" not in call for call in captured_calls)
