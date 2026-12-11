import logging

import streamlit as st

from data_loader import load_schedule, region_rows

ALL_NEIGHBORHOODS = "전체"


def render():
    province = st.session_state.get("province")
    district = st.session_state.get(f"district_{province}")
    neighborhood = st.session_state.get(f"neighborhood_{province}_{district}")
    label = district or province or "지역 설정"
    if neighborhood and neighborhood != ALL_NEIGHBORHOODS:
        label = neighborhood

    with st.popover(f"📍 {label}", width="stretch"):
        try:
            schedule = load_schedule()
        except (OSError, ValueError, KeyError):
            logging.getLogger(__name__).exception("배출 일정 목록을 읽지 못했습니다.")
            st.warning("지역 목록을 불러올 수 없습니다.")
            return {}
        province = st.selectbox(
            "시·도", sorted(schedule["시도명"].unique()), index=None,
            placeholder="시·도를 선택하세요", key="province"
        )
        districts = schedule.loc[schedule["시도명"].eq(province), "시군구명"]
        district = st.selectbox(
            "시·군·구", sorted(districts.unique()), index=None,
            disabled=not province, placeholder="시·군·구를 선택하세요",
            key=f"district_{province}"
        )
        region = {"province": province or "", "district": district or ""}
        rows = region_rows(schedule, region)
        areas = sorted(set(rows["동"]) - {"", ALL_NEIGHBORHOODS})
        neighborhood_key = f"neighborhood_{province}_{district}"
        if neighborhood_key in st.session_state and st.session_state[neighborhood_key] is None:
            st.session_state[neighborhood_key] = ALL_NEIGHBORHOODS
        neighborhood = st.selectbox(
            "읍·면·동", [ALL_NEIGHBORHOODS, *areas], disabled=not district,
            key=neighborhood_key
        )
    selected_neighborhood = "" if neighborhood == ALL_NEIGHBORHOODS else neighborhood
    return {**region, "neighborhood": selected_neighborhood}
