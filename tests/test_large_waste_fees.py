from __future__ import annotations

from fastapi.testclient import TestClient

from mcp_server.tools.price_lookup import lookup_large_waste_fee
from src.api.routes import reset_workflow_app
from src.main import app
from src.services.price_lookup import (
    detect_price_domain,
    format_price_result_as_final_answer,
    is_price_query,
    lookup_price,
)


def test_large_waste_intent_and_domain_detection() -> None:
    assert is_price_query("서울 관악구 장롱 대형폐기물 수수료 얼마야?") is True
    assert is_price_query("서울 관악구 나무문틀 스티커 가격 알려줘") is True
    assert detect_price_domain("서울 관악구 장롱 버리는데 수수료 얼마야?") == "대형폐기물"
    assert detect_price_domain("음식물 납부필증 스티커 가격 알려줘") == "납부필증"
    assert detect_price_domain("서울 관악구 종량제봉투 20L 가격 알려줘") == "종량제봉투"

    # 신청/신고 방법 질문은 가격 조회로 가로채지 않음
    assert is_price_query("대형폐기물 수수료는 어디에 내나요?") is False


def test_large_waste_exact_paid_and_free_lookup() -> None:
    paid = lookup_price("나무문틀 대형폐기물 스티커 가격 얼마야?", user_region="서울특별시 관악구")
    assert paid.status == "found"
    assert paid.domain == "대형폐기물"
    assert paid.region == "서울특별시 관악구"
    assert paid.prices == {"나무문틀": 2000}
    assert paid.data_date == "2026-11-09"
    ans_paid = format_price_result_as_final_answer(paid)
    assert ans_paid.is_fallback is False
    assert "나무문틀: 2,000원" in ans_paid.steps
    assert ans_paid.citations[0].doc_id.startswith("PRICE_LW_")

    free = lookup_price("난방기구 대형폐기물 수수료 얼마야?", user_region="인천광역시 강화군")
    assert free.status == "found"
    assert free.domain == "대형폐기물"
    assert free.prices == {"모든규격": 0}
    ans_free = format_price_result_as_final_answer(free)
    assert ans_free.is_fallback is False
    assert "모든규격: 무료 (0원)" in ans_free.steps


def test_large_waste_multi_spec_and_conflict_exclusion() -> None:
    multi = lookup_price("장롱 대형폐기물 수수료 얼마야?", user_region="서울특별시 관악구")
    assert multi.status == "needs_clarification"
    assert len(multi.available_options) >= 2

    # 부산 남구 '침대 매트리스 (라텍스+포켓스프링 1인용)'은 가격 충돌(15,000 vs 11,000)로 제외됨
    conflict = lookup_price(
        "침대 매트리스 라텍스 포켓스프링 1인용 대형폐기물 수수료 얼마야?",
        user_region="부산광역시 남구",
    )
    assert conflict.status in {"unavailable_excluded", "needs_clarification"}
    assert conflict.prices == {}


def test_large_waste_mcp_and_chat_endpoint_end_to_end() -> None:
    mcp_res = lookup_large_waste_fee("나무문틀 수수료", region="서울 관악구")
    assert mcp_res["status"] == "found"
    assert mcp_res["prices"] == {"나무문틀": 2000}

    reset_workflow_app()
    client = TestClient(app)
    resp = client.post(
        "/api/v1/chat",
        json={"query": "나무문틀 대형폐기물 스티커 가격 알려줘", "region": "서울 관악구"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_fallback"] is False
    assert data["disposal_category"] == "가격 조회 (대형폐기물)"
    assert "2,000원" in data["steps"][0]
    assert data["citations"][0]["doc_id"].startswith("PRICE_LW_")


def test_large_waste_attached_spec_and_range_matching() -> None:
    assert detect_price_domain("서울특별시 서초구 전기장판 가격 얼마야?") == "대형폐기물"

    # 붙여쓰기('3인용소파') 분리 및 동의어('쇼파') 매칭 검증
    attached_gn = lookup_price("3인용소파 수수료 얼마야?", user_region="서울특별시 강남구")
    assert attached_gn.status == "found"
    assert attached_gn.prices == {"3인용": 7000}

    # 범위 규격('3~4인용', '2인용 이상') 매칭 시 관련 없는 1인용·회전의자·안마의자 등이 제외되어야 함
    icheon = lookup_price("3인용 소파 수수료 얼마야?", user_region="경기도 이천시")
    assert icheon.status == "needs_clarification"
    assert len(icheon.available_options) == 2
    specs = {opt["대형폐기물규격"] for opt in icheon.available_options}
    assert specs == {"3~4인용", "2인용 이상"}
