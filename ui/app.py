import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import home
import chatbot
import location
import recycle_marks
import faq
import dashboard
import item_search
import easter_egg_game
import nearby
import auth_ui

from components import load_styles

LOGO_EASTER_EGG_CLICKS = 5


def _on_logo_click() -> None:
    if st.session_state.get("easter_egg_open"):
        st.session_state["easter_egg_open"] = False
        st.session_state["logo_tap_count"] = 0
        return
    taps = st.session_state.get("logo_tap_count", 0) + 1
    if taps >= LOGO_EASTER_EGG_CLICKS:
        st.session_state["logo_tap_count"] = 0
        st.session_state["easter_egg_open"] = True
        easter_egg_game.start_new_game()
        st.toast("🎮 비밀 아케이드가 열렸습니다!")
    else:
        st.session_state["logo_tap_count"] = taps
        if taps >= 3:
            st.toast(f"♻️ 조금만 더... ({taps}/{LOGO_EASTER_EGG_CLICKS})")


# 1. 페이지 설정
st.set_page_config(
    page_title="Re:Cycle All",
    page_icon=str(auth_ui.APP_ICON_PATH) if auth_ui.APP_ICON_PATH.exists() else "♻️",
    layout="centered",
    initial_sidebar_state="collapsed"
)

load_styles()
auth_ui.handle_kakao_query_callback()

show_welcome = (
    ("pytest" not in sys.modules or bool(st.session_state.get("force_auth_gate")))
    and not st.session_state.get("auth_entered", False)
    and auth_ui.current_user() is None
)
if show_welcome:
    auth_ui.render_welcome_gate()
    st.stop()


# 2. 상단 제목, 계정 및 지역 설정
with st.container(key="app_header"):

    title_col, auth_col, region_col = st.columns(
        [1.15, 0.85, 1.0],
        vertical_alignment="center"
    )

    with title_col:
        st.button("♻ Re:Cycle All", key="app_logo_egg", on_click=_on_logo_click)

    with region_col:
        region = location.render()

    with auth_col:
        auth_ui.render_header_auth_popover(region)


# 3. 메인 화면 영역
if st.session_state.get("siren_alert_active"):
    with st.container(key="siren_banner"):
        b_text, b_btn = st.columns([2.6, 1.2], vertical_alignment="center")
        b_text.markdown(
            '<div class="siren-banner-text">🚨 <strong>긴급 환경보안관 경보 발동 중!</strong> '
            '<span>(장난입니다 😅 실제 신고 아님)</span></div>',
            unsafe_allow_html=True,
        )
        if b_btn.button("🙇 자수·해제", key="siren_clear_btn", width="stretch"):
            st.session_state["siren_alert_active"] = False
            st.rerun()

content = st.container(key="main_content")


# 4. 하단 탭
with st.container(key="bottom_nav"):

    menu = st.segmented_control(
        "메인 메뉴",
        ["홈", "상세검색", "성능"],
        default="홈",
        selection_mode="single",
        label_visibility="collapsed",
        key="main_nav_v5",
        width="stretch"
    )
    if "_prev_main_nav" in st.session_state and st.session_state["_prev_main_nav"] != menu:
        st.session_state["easter_egg_open"] = False
    st.session_state["_prev_main_nav"] = menu


# 5. 선택된 화면 표시
with content:

    if st.session_state.get("easter_egg_open"):

        easter_egg_game.render()

    elif menu == "홈" or menu is None:

        # 오늘의 배출 일정
        home.render(region)

        # 분리배출 상담
        chatbot.render(region)

    elif menu == "상세검색":

        search_type = st.radio(
            "검색 유형",
            ["품목 검색", "재활용 품목", "Q&A", "수거 장소"],
            horizontal=True,
            label_visibility="collapsed",
            key="search_type"
        )

        if search_type == "품목 검색":

            item_search.render()

        elif search_type == "재활용 품목":

            recycle_marks.render()

        elif search_type == "Q&A":

            faq.render()

        elif search_type == "수거 장소":

            nearby.render(region)

    elif menu == "성능":

        with st.container(key="performance"):
            dashboard.render()

    st.markdown('<div class="bottom-nav-space" aria-hidden="true"></div>', unsafe_allow_html=True)
