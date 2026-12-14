from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from configs.settings import settings
from mcp_server.tools.collection_points import lookup_collection_point
from src.main import app
from src.services.collection_point_service import (
    detect_collection_category,
    haversine_distance_m,
    import_collection_points_from_csv,
    is_collection_location_query,
    normalize_collection_category,
    search_nearby_collection_points,
    upsert_collection_point,
)

UI_DIR = Path(__file__).resolve().parents[1] / "ui"


def test_collection_category_normalization_and_intent_detection() -> None:
    assert normalize_collection_category("헌옷") == "의류수거함"
    assert normalize_collection_category("배터리") == "폐건전지"
    assert normalize_collection_category("폐의약품") == "폐의약품"
    assert normalize_collection_category("전체") is None

    assert detect_collection_category("강남구 헌옷 수거함 위치 알려줘") == "의류수거함"
    assert detect_collection_category("근처 약국 폐의약품 수거함 어디야") == "폐의약품"
    assert is_collection_location_query("근처 폐건전지 수거함 위치 알려줘") is True
    assert is_collection_location_query("우리 동네 헌옷 수거함 어디에 있어?") is True

    # 일반 분리배출/도서/생활품 질의는 주변 수거장소 라우팅으로 가로채지 않는다
    assert is_collection_location_query("페트병은 어떻게 버려?") is False
    assert is_collection_location_query("하드커버 책 표지 버리는 곳 어디야?") is False


def test_import_korean_csv_and_upsert_deduplication() -> None:
    csv_text = "\n".join(
        [
            "관리번호,설치장소명,소재지도로명주소,WGS84위도,WGS84경도,운영시간,전화번호",
            "B-001,역삼1동 주민센터 폐건전지 수거함,서울특별시 강남구 역삼동 123-4,37.4951,127.0332,09:00-18:00,02-3423-0001",
            "B-002,선정릉역 앞 의류수거함,서울특별시 강남구 삼성동 45-1,37.5103,127.0438,상시,",
            "B-003,,,bad,bad,,",
        ]
    )
    summary = import_collection_points_from_csv(
        csv_text.encode("cp949"),
        default_category="폐건전지",
        source="test_csv_imp",
    )
    assert summary["imported_count"] == 2
    assert summary["skipped_count"] == 1
    assert summary["category_counts"]["폐건전지"] == 1
    assert summary["category_counts"]["의류수거함"] == 1

    # 동일 관리번호 재적재 시 중복 행이 늘어나지 않아야 한다
    again = import_collection_points_from_csv(
        csv_text.encode("utf-8-sig"),
        default_category="폐건전지",
        source="test_csv_imp",
    )
    assert again["imported_count"] == 2

    # 복합 수거품목명('폐형광등+폐건전지') 및 지번주소 동 추출, 제공기관별 동일 관리번호 충돌 방지 확인
    multi_csv = "\n".join(
        [
            "관리번호,설치장소명,시도명,시군구명,소재지도로명주소,소재지지번주소,위도,경도,수거품목명,제공기관코드,상세위치",
            "1,경포동사무소,강원특별자치도,강릉시,강원특별자치도 강릉시 운정길 16,강원특별자치도 강릉시 난곡동 88-3,37.7838,128.8806,폐형광등+폐건전지,4201000,1층 현관",
            "1,석관동주민센터,서울특별시,성북구,서울특별시 성북구 화랑로 310,서울특별시 성북구 석관동 168-31,37.6137,127.0626,폐건전지,3070000,정문 옆",
        ]
    )
    multi_summary = import_collection_points_from_csv(
        multi_csv.encode("cp949"),
        source="test_multi_csv",
    )
    assert multi_summary["category_counts"]["폐형광등"] == 1
    assert multi_summary["category_counts"]["폐건전지"] == 2

    # Haversine 거리 계산 및 MCP 연계 확인
    dist = haversine_distance_m(37.4951, 127.0332, 37.5103, 127.0438)
    assert 1500 < dist < 2500

    mcp_res = lookup_collection_point("서울특별시 강남구")
    assert mcp_res["found"] is True
    assert any("역삼1동" in p["location"] for p in mcp_res["points"])


async def test_hybrid_search_merges_db_and_kakao_local(monkeypatch) -> None:
    import src.services.collection_point_service as svc

    upsert_collection_point(
        category="의류수거함",
        name="역삼 공원 의류수거함",
        address="서울특별시 강남구 역삼동 100",
        lat=37.4980,
        lng=127.0280,
        source="test_hybrid_db",
    )

    async def fake_geocode(query: str):
        assert "강남구" in query
        return (37.4979, 127.0276)

    async def fake_kakao_places(*, category, lat, lng, radius_m=2000, limit=10):
        return [
            {
                "id": None,
                "category": category or "의류수거함",
                "name": "역삼1동 주민센터",
                "address": "서울특별시 강남구 역삼로 220",
                "sido": "서울특별시",
                "sigungu": "강남구",
                "dong": "역삼동",
                "lat": 37.4960,
                "lng": 127.0310,
                "distance_m": 360,
                "operating_hours": None,
                "phone": "02-3423-1234",
                "source": "kakao_local",
                "note": "카카오 실시간 검색",
                "map_url": "https://map.kakao.com/link/map/test",
            }
        ]

    monkeypatch.setattr(settings, "kakao_rest_api_key", "dummy-kakao-key")
    monkeypatch.setattr(svc, "geocode_with_kakao", fake_geocode)
    monkeypatch.setattr(svc, "search_kakao_collection_places", fake_kakao_places)

    res = await search_nearby_collection_points(
        category="헌옷",
        region="서울특별시 강남구",
        radius_m=2000,
        limit=10,
    )
    assert res["external_api_enabled"] is True
    assert res["resolved_coords"] == {"lat": 37.4979, "lng": 127.0276}
    assert set(res["sources_used"]) == {"db", "kakao_local"}
    names = [item["name"] for item in res["items"]]
    assert "역삼 공원 의류수거함" in names
    assert "역삼1동 주민센터" in names
    # 거리순 정렬 확인
    distances = [item["distance_m"] for item in res["items"] if item["distance_m"] is not None]
    assert distances == sorted(distances)


def test_collection_points_api_crud_import_and_nearby(monkeypatch) -> None:
    monkeypatch.setattr(settings, "kakao_rest_api_key", "")
    client = TestClient(app)

    create_resp = client.post(
        "/api/v1/collection-points",
        json={
            "category": "폐의약품",
            "name": "지족행복약국",
            "address": "대전광역시 유성구 지족동 888",
            "lat": 36.3845,
            "lng": 127.3189,
            "operating_hours": "09:00-19:00",
            "phone": "042-825-0000",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    point_id = created["id"]
    assert created["category"] == "폐의약품"
    assert created["sido"] == "대전광역시"
    assert created["sigungu"] == "유성구"

    csv_payload = (
        "시설명,도로명주소,위도,경도,비고\n"
        "지족동 주민센터 폐건전지함,대전광역시 유성구 지족동 900,36.3850,127.3195,주민센터 1층 로비\n"
    ).encode("utf-8")
    import_resp = client.post(
        "/api/v1/collection-points/import",
        files={"file": ("points.csv", csv_payload, "text/csv")},
        data={"default_category": "폐건전지"},
    )
    assert import_resp.status_code == 200
    assert import_resp.json()["imported_count"] == 1

    nearby_resp = client.get(
        "/api/v1/collection-points/nearby",
        params={"category": "폐의약품", "lat": 36.3840, "lng": 127.3185, "radius_m": 1500},
    )
    assert nearby_resp.status_code == 200
    body = nearby_resp.json()
    assert body["external_api_enabled"] is False
    assert any(item["name"] == "지족행복약국" and item["distance_m"] < 200 for item in body["items"])
    assert body["guidance"]

    del_resp = client.delete(f"/api/v1/collection-points/{point_id}")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True}

    not_found = client.delete(f"/api/v1/collection-points/{point_id}")
    assert not_found.status_code == 404


def test_ui_chatbot_and_nearby_tab(monkeypatch) -> None:
    if str(UI_DIR) not in sys.path:
        sys.path.insert(0, str(UI_DIR))
    import backend_adapter as adapter

    monkeypatch.setattr(settings, "kakao_rest_api_key", "")
    upsert_collection_point(
        category="폐건전지",
        name="역삼2동 주민센터 수거함",
        address="서울특별시 강남구 역삼동 777",
        lat=37.4965,
        lng=127.0410,
        source="test_ui_point",
    )

    chat_res = adapter.ask(
        "강남구 폐건전지 수거함 위치 알려줘",
        {},
        None,
        [],
        session_id="nearby-ui-sess",
    )
    assert chat_res["status"] == "answered"
    assert "역삼2동 주민센터 수거함" in chat_res["answer"]

    # 지역 미설정 일반 질문 시 되묻기
    clarify_res = adapter.ask("근처 헌옷 수거함 어디 있어?", {}, None, [])
    assert clarify_res["status"] == "clarify"

    app_test = AppTest.from_string(
        "import nearby\nnearby.render({'province': '서울특별시', 'district': '강남구'})"
    ).run()
    assert not app_test.exception
    assert any("역삼2동 주민센터 수거함" in m.value for m in app_test.markdown)

    import nearby

    entries = [
        {"name": "A수거함", "lat": 37.5, "lng": 127.0},
        {"name": "B수거함", "lat": 37.51, "lng": 127.01},
    ]
    assert nearby._extract_selected_point({"indices": {"collection_points": [1]}}, entries)["name"] == "B수거함"
    assert nearby._extract_selected_point({"objects": {"collection_points": [{"row_idx": 0}]}}, entries)["name"] == "A수거함"
    assert nearby._extract_selected_point(None, entries) is None


def test_reverse_geocode_db_fallback_and_kakao(monkeypatch) -> None:
    import src.services.collection_point_service as svc

    upsert_collection_point(
        category="폐건전지",
        name="석관동주민센터 테스트",
        address="서울특별시 성북구 석관동 168-31",
        sido="서울특별시",
        sigungu="성북구",
        dong="석관동",
        lat=37.6137,
        lng=127.0626,
        source="test_reverse_geocode",
    )

    monkeypatch.setattr(settings, "kakao_rest_api_key", "")
    client = TestClient(app)

    db_resp = client.get(
        "/api/v1/meta/reverse-geocode",
        params={"lat": 37.6138, "lng": 127.0627},
    )
    assert db_resp.status_code == 200
    body = db_resp.json()
    assert body["matched"] is True
    assert body["source"] == "db_nearest"
    assert body["province"] == "서울특별시"
    assert body["district"] == "성북구"
    assert body["neighborhood"] == "석관동"
    assert body["distance_m"] is not None and body["distance_m"] < 200

    empty_resp = client.get(
        "/api/v1/meta/reverse-geocode",
        params={"lat": 0.0, "lng": 0.0},
    )
    assert empty_resp.status_code == 200
    assert empty_resp.json()["matched"] is False
    assert empty_resp.json()["source"] == "none"

    async def fake_kakao_reverse(lat: float, lng: float):
        return ("서울", "강남구", "역삼1동")

    monkeypatch.setattr(svc, "_reverse_geocode_kakao", fake_kakao_reverse)
    kakao_resp = client.get(
        "/api/v1/meta/reverse-geocode",
        params={"lat": 37.4951, "lng": 127.0332},
    )
    assert kakao_resp.status_code == 200
    kbody = kakao_resp.json()
    assert kbody["matched"] is True
    assert kbody["source"] == "kakao_local"
    assert kbody["province"] == "서울특별시"
    assert kbody["district"] == "강남구"
