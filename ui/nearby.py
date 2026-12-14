"""Streamlit 주변 특수 폐기물 처리장소(헌옷·폐건전지·폐의약품 등) 안내 화면."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from backend_adapter import find_nearby_collection_points, import_ui_collection_points_csv

CATEGORIES = ["전체", "의류수거함", "폐건전지", "폐의약품", "폐형광등", "소형가전", "종이팩"]
RADIUS_OPTIONS = {"1km": 1000, "2km": 2000, "5km": 5000}


def render(region: dict | None = None) -> None:
    selected_region = dict(region or {})
    area_parts = [
        str(selected_region.get(k) or "").strip()
        for k in ("province", "district", "neighborhood")
        if selected_region.get(k)
    ]
    area_label = " ".join(area_parts) or "미설정 (상단 📍에서 지역 선택)"
    st.caption(f"기준 지역 · {area_label}")

    col1, col2 = st.columns([1.4, 1.0], vertical_alignment="center")
    category = col1.selectbox("수거함 유형", CATEGORIES, index=0, key="nearby_category")
    radius_label = col2.selectbox(
        "검색 반경",
        list(RADIUS_OPTIONS),
        index=1,
        key="nearby_radius_label",
    )

    use_coords = st.checkbox(
        "GPS 좌표(위도·경도)로 직접 조회",
        value=False,
        key="nearby_use_coords",
    )
    lat: float | None = None
    lng: float | None = None
    if use_coords:
        c_lat, c_lng = st.columns(2)
        lat = float(
            c_lat.number_input(
                "위도(lat)",
                min_value=33.0,
                max_value=39.0,
                value=37.4979,
                format="%.6f",
                key="nearby_lat_input",
            )
        )
        lng = float(
            c_lng.number_input(
                "경도(lng)",
                min_value=124.0,
                max_value=132.0,
                value=127.0276,
                format="%.6f",
                key="nearby_lng_input",
            )
        )

    result = find_nearby_collection_points(
        category=None if category == "전체" else category,
        lat=lat,
        lng=lng,
        region=selected_region,
        radius_m=RADIUS_OPTIONS[radius_label],
        limit=20,
    )
    items = result.get("items") or []
    sources = ", ".join(result.get("sources_used") or [])
    ext_badge = "연동됨" if result.get("external_api_enabled") else "미설정(DB·공식안내 모드)"
    st.caption(f"조회 결과 {len(items)}건 · 데이터 출처: {sources} · 카카오 로컬 API: {ext_badge}")

    coords_rows = [
        {"lat": entry["lat"], "lon": entry["lng"], "name": entry["name"]}
        for entry in items
        if entry.get("lat") is not None and entry.get("lng") is not None
    ]
    if coords_rows:
        st.map(pd.DataFrame(coords_rows), latitude="lat", longitude="lon", size=14)

    if items:
        for entry in items:
            with st.container(border=True):
                dist_txt = f" · {entry['distance_m']}m" if entry.get("distance_m") is not None else ""
                st.markdown(f"**{entry['name']}**")
                st.caption(f"{entry['category']}{dist_txt} · {entry['source']}")
                if entry.get("address"):
                    st.write(entry["address"])
                meta_parts = [
                    p
                    for p in (
                        f"운영시간 {entry['operating_hours']}" if entry.get("operating_hours") else "",
                        f"☎ {entry['phone']}" if entry.get("phone") else "",
                    )
                    if p
                ]
                if meta_parts:
                    st.caption(" · ".join(meta_parts))
                if entry.get("note"):
                    st.caption(entry["note"])
                if entry.get("map_url"):
                    st.link_button("지도에서 보기", entry["map_url"], width="stretch")
    else:
        st.info("조건에 맞는 등록 수거함 좌표가 아직 없어 아래 공식 거점 안내와 지도 검색을 제공합니다.")

    for guide in result.get("guidance") or []:
        st.caption(f"• {guide}")
    if result.get("map_search_url"):
        st.link_button("카카오맵에서 주변 수거장소 검색", result["map_search_url"], width="stretch")

    with st.expander("공공데이터 수거함 CSV 등록 (테스트·추가)"):
        st.caption("공공데이터포털·지자체에서 내려받은 헌옷/폐건전지/폐의약품 수거함 CSV를 DB에 적재합니다.")
        csv_cat = st.selectbox(
            "기본 분류(CSV에 분류 컬럼이 없을 때)",
            CATEGORIES[1:],
            index=0,
            key="nearby_csv_default_cat",
        )
        uploaded_csv = st.file_uploader(
            "수거함 CSV 파일",
            type=["csv"],
            key="nearby_csv_uploader",
        )
        if uploaded_csv is not None and st.button("DB에 적재", key="nearby_csv_import_btn", width="stretch"):
            summary = import_ui_collection_points_csv(
                uploaded_csv.getvalue(),
                default_category=csv_cat,
            )
            st.success(f"{summary['imported_count']}건 적재 완료 (건너뜀 {summary['skipped_count']}건)")
            st.rerun()
