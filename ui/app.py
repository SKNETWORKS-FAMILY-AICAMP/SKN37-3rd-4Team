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

from components import load_styles


# 1. 페이지 설정
st.set_page_config(
    page_title="Re:Cycle All",
    page_icon="♻️",
    layout="centered",
    initial_sidebar_state="collapsed"
)

load_styles()


# 2. 상단 제목 및 지역 설정
with st.container(key="app_header"):

    title_col, region_col = st.columns(
        [1.3, 1],
        vertical_alignment="center"
    )

    with title_col:
        st.markdown(
            '<div class="app-logo">♻ Re:Cycle All</div>',
            unsafe_allow_html=True
        )

    with region_col:
        region = location.render()


# 3. 메인 화면 영역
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


# 5. 선택된 화면 표시
with content:

    if menu == "홈" or menu is None:

        # 오늘의 배출 일정
        home.render(region)

        # 분리배출 상담
        chatbot.render(region)

    elif menu == "상세검색":

        search_type = st.radio(
            "검색 유형",
            ["품목 검색", "재활용 품목", "Q&A"],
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

    elif menu == "성능":

        with st.container(key="performance"):
            dashboard.render()

    st.markdown('<div class="bottom-nav-space" aria-hidden="true"></div>', unsafe_allow_html=True)
