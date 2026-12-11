from __future__ import annotations

from fastapi.testclient import TestClient

from mcp_server.tools.price_lookup import (
    lookup_garbage_bag_price,
    lookup_payment_certificate_price,
)
from src.api.routes import reset_workflow_app
from src.main import app
from src.services.price_lookup import is_price_query, lookup_price


def test_is_price_query_distinguishes_disposal_vs_price():
    assert is_price_query("서울 관악구 종량제봉투 20L 가격 알려줘") is True
    assert is_price_query("부산 해운대구 단독주택 납부필증 20리터 얼마예요?") is True
    assert is_price_query("김포시 규격봉투 50L 비용") is True

    # 일반 분리배출 질문은 가격 조회로 가로채지 않아야 함
    assert is_price_query("닭뼈 종량제 봉투에 버려요?") is False
    assert is_price_query("투명 페트병 라벨 떼고 버려?") is False
    assert is_price_query("음식물 납부필증은 어디서 사나요?") is False


def test_lookup_garbage_bag_price_found_exact():
    res = lookup_price("서울 관악구 생활쓰레기 규격봉투 가정용 소각용 20L 가격 알려줘")
    assert res.status == "found"
    assert res.domain == "종량제봉투"
    assert res.region == "서울특별시 관악구"
    assert res.prices == {"20ℓ": 490}
    assert res.data_date == "2026-11-12"
    assert res.provider_name == "서울특별시 관악구"
    assert "중복 충돌 미발견" in (res.trust_status or "")


def test_lookup_payment_certificate_price_found_exact():
    res = lookup_price("서울 관악구 공동주택 납부필증 60L 가격 얼마인가요?")
    assert res.status == "found"
    assert res.domain == "납부필증"
    assert res.region == "서울특별시 관악구"
    assert res.prices == {"60ℓ": 6000}
    assert res.data_date == "2026-11-12"
    assert res.provider_name == "서울특별시 관악구"


def test_lookup_ambiguous_or_missing_region_asks_clarification():
    # 지역 미지정
    no_region = lookup_price("종량제봉투 20L 가격 알려줘")
    assert no_region.status == "needs_clarification"
    assert no_region.prices == {}

    # 동명이인 시군구(중구) - 시·도 미지정 시 임의 추정 금지
    amb_junggu = lookup_price("중구 종량제봉투 20L 가격")
    assert amb_junggu.status == "needs_clarification"
    assert amb_junggu.prices == {}

    # 고성군(강원 vs 경남)
    amb_goseong = lookup_price("고성군 종량제봉투 가격")
    assert amb_goseong.status == "needs_clarification"

    # 제주(제주시 vs 서귀포시)
    amb_jeju = lookup_price("제주 종량제봉투 20L 가격")
    assert amb_jeju.status == "needs_clarification"

    # 광주(광주광역시/전남광주 vs 경기 광주시)
    amb_gwangju = lookup_price("광주 종량제봉투 가격")
    assert amb_gwangju.status == "needs_clarification"

    # 경기 광주처럼 시도가 명시되면 경기도 광주시로 특정
    gg_gwangju = lookup_price("경기 광주 종량제봉투 20L 가격")
    assert gg_gwangju.region == "경기도 광주시"


def test_lookup_multiple_conditions_asks_clarification():
    # 관악구에는 생활쓰레기·음식물쓰레기 규격봉투가 모두 있음
    res = lookup_price("서울 관악구 규격봉투 5L 가격")
    assert res.status == "needs_clarification"
    assert res.region == "서울특별시 관악구"
    assert len(res.available_options) >= 2


def test_excluded_conflict_and_unverified_groups_never_return_prices():
    # 김포시 규격봉투 소각용 가정용 (동일 기준 가격 충돌 그룹)
    gimpo = lookup_price("경기도 김포시 규격봉투 소각용 생활쓰레기 가정용 50L 가격")
    assert gimpo.status == "unavailable_excluded"
    assert gimpo.prices == {}

    # 청송군 가정용 규격봉투 (동일 기준 가격 충돌 그룹)
    cheongsong = lookup_price("경북 청송군 규격봉투 가정용 20L 가격")
    assert cheongsong.status == "unavailable_excluded"
    assert cheongsong.prices == {}

    # 서울 강동구 재사용규격봉투 기타 (용량별 보완 후보 - 수동 확인 전 제외)
    gangdong = lookup_price("서울 강동구 재사용규격봉투 20L 가격")
    assert gangdong.status == "unavailable_excluded"
    assert gangdong.prices == {}

    # 전북 장수군 납부필증 (읍면 관리부서 다중 등록 - 수동 확인 필요)
    jangsu = lookup_price("전북 장수군 공동주택 납부필증 5L 가격")
    assert jangsu.status == "unavailable_excluded"
    assert jangsu.prices == {}

    # 서울 중랑구 규격봉투 소각용 사업장용 (모든 용량 0원 행)
    jungnang = lookup_price("서울 중랑구 규격봉투 소각용 사업장용 20L 가격")
    assert jungnang.status == "unavailable_excluded"
    assert jungnang.prices == {}


def test_zero_capacity_is_not_treated_as_free():
    # 서울 관악구 생활쓰레기 규격봉투는 100L 가격이 0으로 기록됨 -> 무료 단정 금지
    res = lookup_price("서울 관악구 생활쓰레기 규격봉투 가정용 소각용 100L 가격")
    assert res.status == "capacity_not_positive"
    assert "무료로 단정하지 않습니다" in res.message
    assert "100ℓ" not in res.prices


def test_mcp_price_tool_wrappers():
    gb = lookup_garbage_bag_price("생활쓰레기 규격봉투 가정용 소각용 20L 가격", region="서울 관악구")
    assert gb["status"] == "found"
    assert gb["prices"] == {"20ℓ": 490}

    pc = lookup_payment_certificate_price("단독주택 납부필증 20L 가격", region="부산 해운대구")
    assert pc["status"] == "found"
    assert pc["prices"] == {"20ℓ": 2000}


def test_chat_endpoint_routes_price_query_end_to_end():
    reset_workflow_app()
    client = TestClient(app)

    # 정상 조회 (OpenAI/Chroma 호출 없이 구조화 조회 수행)
    resp = client.post(
        "/api/v1/chat",
        json={"query": "생활쓰레기 규격봉투 가정용 소각용 20L 가격 알려줘", "region": "서울 관악구"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_fallback"] is False
    assert "490원" in data["steps"][0]
    assert "2026-11-12" in data["local_or_facility_note"]
    assert "서울특별시 관악구" in data["local_or_facility_note"]
    assert data["citations"][0]["source_type"] == "structured_price_csv"

    # 용도(생활쓰레기 vs 음식물쓰레기) 미지정 시 남은 단일 음식물쓰레기 행으로 임의 추정하지 않음
    amb_gimpo_resp = client.post(
        "/api/v1/chat",
        json={"query": "경기도 김포시 규격봉투 소각용 가정용 50L 가격"},
    )
    assert amb_gimpo_resp.status_code == 200
    assert "추가 정보 필요" in amb_gimpo_resp.json()["disposal_category"]

    # 생활쓰레기 명시 시 가격 충돌 그룹(김포시)은 안전하게 fallback 처리
    conflict_resp = client.post(
        "/api/v1/chat",
        json={"query": "경기도 김포시 규격봉투 소각용 생활쓰레기 가정용 50L 가격"},
    )
    assert conflict_resp.status_code == 200
    conflict_data = conflict_resp.json()
    assert conflict_data["is_fallback"] is True
    assert conflict_data["steps"] == []


def test_explicit_missing_sigungu_never_falls_back_to_other_sido_cities():
    # 대형폐기물: 군포시는 데이터셋 미등록 -> 경기도 내 타 시·군·구 목록으로 되묻지 않고 not_found 반환
    lw = lookup_price("군포시에서 소파를 버리는데 드는 비용이 얼마야", user_region="경기도 군포시")
    assert lw.status == "not_found"
    assert lw.region == "경기도 군포시"
    assert "군포시" in lw.message

    lw_query_only = lookup_price("군포시에서 소파를 버리는데 드는 비용이 얼마야")
    assert lw_query_only.status == "not_found"
    assert lw_query_only.region == "군포시"

    # 납부필증: 부천시는 납부필증 데이터 미등록 -> not_found 반환
    pc = lookup_price("납부필증 20L 가격 얼마야?", user_region="경기도 부천시")
    assert pc.status == "not_found"
    assert pc.region == "경기도 부천시"
    assert "부천시" in pc.message

    # 종량제봉투: 명시된 시·군·구가 미등록인 경우에도 타 시·군·구 되묻기 대신 not_found 반환
    gb = lookup_price("종량제봉투 20L 가격 얼마야?", user_region="경기도 미등록시")
    assert gb.status == "not_found"
    assert gb.region == "경기도 미등록시"

    # 음식물쓰레기 비용 질의 인식 및 조회 검증
    assert is_price_query("음식물쓰레기 버리는 비용 얼마야?") is True
    food = lookup_price("음식물쓰레기 버리는 비용 얼마야?", user_region="경기도 군포시")
    assert food.status == "found"
    assert food.domain == "종량제봉투"
    assert food.prices["5ℓ"] == 250
