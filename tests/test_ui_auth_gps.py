from __future__ import annotations

import uuid
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.services.collection_point_service import upsert_collection_point
from src.services.database import init_db

APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"


def test_streamlit_welcome_gate_email_login_custom_rules_and_guest() -> None:
    init_db()
    email = f"st_user_{uuid.uuid4().hex[:8]}@example.com"

    app = AppTest.from_file(APP_PATH, default_timeout=20)
    app.session_state["force_auth_gate"] = True
    app.run()
    assert not app.exception

    labels = [b.label for b in app.button]
    assert "💛 카카오로 시작하기" in labels
    assert "✉️ 이메일로 로그인 / 회원가입" in labels
    assert "👤 게스트로 사용하기" in labels

    # 이메일 로그인/회원가입 폼 열기
    app.button(key="gate_toggle_email").click().run()
    app.button(key="gate_form_toggle_mode").click().run()
    app.text_input(key="gate_form_nickname").set_value("스트림릿유저").run()
    app.text_input(key="gate_form_email").set_value(email).run()
    app.text_input(key="gate_form_password").set_value("password123").run()
    app.button(key="gate_form_submit_local").click().run()
    assert not app.exception

    assert app.session_state["auth_user"]["nickname"] == "스트림릿유저"
    assert any("분리배출 상담" in entry.value for entry in app.title)

    # 커스텀 규칙 저장 시 계정에도 동기화되는지 확인
    app.text_input(key="custom_rules_space_input").set_value("한양아파트 202동").run()
    app.text_area(key="custom_rules_text_input").set_value("페트병은 수요일만 배출").run()
    app.button(key="custom_rules_save_btn").click().run()
    assert not app.exception
    assert app.session_state["auth_user"]["custom_space_name"] == "한양아파트 202동"
    assert app.session_state["auth_user"]["custom_rules"] == ["페트병은 수요일만 배출"]

    # 로그아웃 시 다시 첫 진입 화면으로 복귀 후 게스트 진입 확인
    app.button(key="hdr_logout_btn").click().run()
    assert not app.exception
    assert "auth_user" not in app.session_state
    assert any(b.key == "gate_guest_btn" for b in app.button)

    app.button(key="gate_guest_btn").click().run()
    assert not app.exception
    assert app.session_state["auth_entered"] is True
    assert any("분리배출 상담" in entry.value for entry in app.title)


def test_streamlit_gps_region_and_nearby_map() -> None:
    init_db()
    upsert_collection_point(
        category="폐건전지",
        name="석관동주민센터 GPS 테스트",
        address="서울특별시 성북구 석관동 168-31",
        sido="서울특별시",
        sigungu="성북구",
        dong="석관동",
        lat=37.6137,
        lng=127.0626,
        source="test_st_gps",
    )

    app = AppTest.from_file(APP_PATH, default_timeout=20)
    app.session_state["region_gps_btn_mock_coords"] = {"lat": 37.6137, "lng": 127.0626}
    app.run()
    app.button(key="region_gps_btn_fallback_btn").click().run()
    assert not app.exception

    assert app.session_state["province"] == "서울특별시"
    assert app.session_state["district_서울특별시"] == "성북구"
    assert app.session_state["neighborhood_서울특별시_성북구"] == "석관동"

    # 상세검색 -> 수거 장소 탭에서 내 위치 GPS 버튼 동작 확인
    app.segmented_control(key="main_nav_v5").set_value("상세검색").run()
    app.radio(key="search_type").set_value("수거 장소").run()
    app.session_state["nearby_gps_btn_mock_coords"] = {"lat": 37.6137, "lng": 127.0626}
    app.button(key="nearby_gps_btn_fallback_btn").click().run()
    assert not app.exception

    assert app.session_state["nearby_use_coords"] is True
    assert abs(float(app.session_state["nearby_lat_input"]) - 37.6137) < 0.001
    assert app.session_state["nearby_my_gps"]["lat"] == 37.6137
    assert any("석관동주민센터 GPS 테스트" in entry.value for entry in app.markdown)
