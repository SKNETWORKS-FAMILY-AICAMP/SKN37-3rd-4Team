import logging

import streamlit as st

from backend_adapter import reverse_geocode_ui_coords, update_ui_user_preferences
from data_loader import load_schedule, region_rows
from gps_helper import render_gps_button

ALL_NEIGHBORHOODS = "전체"


def apply_region_to_session(province: str, district: str, neighborhood: str = "") -> None:
    clean_prov = (province or "").strip()
    clean_dist = (district or "").strip()
    clean_nb = (neighborhood or "").strip() or ALL_NEIGHBORHOODS
    st.session_state["_pending_region_apply"] = (clean_prov, clean_dist, clean_nb)


def _flush_pending_region_apply() -> None:
    pending = st.session_state.pop("_pending_region_apply", None)
    if not pending:
        return
    clean_prov, clean_dist, clean_nb = pending
    st.session_state["province"] = clean_prov or None
    if clean_prov:
        st.session_state[f"district_{clean_prov}"] = clean_dist or None
        if clean_dist:
            st.session_state[f"neighborhood_{clean_prov}_{clean_dist}"] = clean_nb


def _sync_region_to_user_if_needed(province: str, district: str, neighborhood: str) -> None:
    auth_user = st.session_state.get("auth_user")
    if not isinstance(auth_user, dict) or not auth_user.get("id"):
        return
    clean_nb = "" if neighborhood == ALL_NEIGHBORHOODS else (neighborhood or "")
    prev_tuple = (
        auth_user.get("province") or "",
        auth_user.get("district") or "",
        auth_user.get("neighborhood") or "",
    )
    curr_tuple = (province or "", district or "", clean_nb)
    if curr_tuple == prev_tuple or not district:
        return
    try:
        updated = update_ui_user_preferences(
            int(auth_user["id"]),
            province=province,
            district=district,
            neighborhood=clean_nb,
        )
        st.session_state["auth_user"] = updated
    except Exception:
        logging.getLogger(__name__).debug("로그인 사용자 지역 동기화 건너뜀", exc_info=True)


def render():
    _flush_pending_region_apply()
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

        gps_lat, gps_lng, gps_err = render_gps_button(
            key="region_gps_btn",
            label="📡 현재 위치(GPS)로 우리 동네 찾기",
        )
        if gps_err:
            st.warning(f"GPS 확인 실패: {gps_err}")
        elif gps_lat is not None and gps_lng is not None:
            rev = reverse_geocode_ui_coords(gps_lat, gps_lng)
            if rev.get("matched") and rev.get("province") and rev.get("district"):
                apply_region_to_session(
                    rev["province"],
                    rev["district"],
                    rev.get("neighborhood") or "",
                )
                _sync_region_to_user_if_needed(
                    rev["province"],
                    rev["district"],
                    rev.get("neighborhood") or "",
                )
                st.session_state["region_gps_notice"] = rev.get("message") or "현재 위치로 지역을 설정했습니다."
                st.rerun()
            else:
                st.warning(rev.get("message") or "현재 좌표에서 행정구역을 찾지 못했습니다.")

        if notice := st.session_state.pop("region_gps_notice", None):
            st.success(notice)

    selected_neighborhood = "" if neighborhood == ALL_NEIGHBORHOODS else (neighborhood or "")
    _sync_region_to_user_if_needed(province or "", district or "", neighborhood or "")
    return {**region, "neighborhood": selected_neighborhood}
