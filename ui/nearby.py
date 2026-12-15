"""Streamlit 주변 특수 폐기물 처리장소(헌옷·폐건전지·폐의약품 등) 안내 화면."""

from __future__ import annotations

from typing import Any

import pandas as pd
import pydeck as pdk
import streamlit as st

from backend_adapter import find_nearby_collection_points, import_ui_collection_points_csv
from gps_helper import render_gps_button

CATEGORIES = ["전체", "의류수거함", "폐건전지", "폐의약품", "폐형광등", "소형가전", "종이팩"]
RADIUS_OPTIONS = {"1km": 1000, "2km": 2000, "5km": 5000}

_CATEGORY_COLORS: dict[str, list[int]] = {
    "의류수거함": [47, 107, 87, 230],
    "폐건전지": [230, 126, 34, 230],
    "폐의약품": [214, 69, 80, 230],
    "폐형광등": [212, 172, 13, 230],
    "소형가전": [59, 130, 246, 230],
    "종이팩": [16, 185, 129, 230],
}
_DEFAULT_PIN_COLOR = [75, 85, 99, 230]
_LAYER_ID = "collection_points"


def _render_point_card(entry: dict[str, Any], *, highlighted: bool = False) -> None:
    with st.container(border=True):
        dist_txt = f" · {entry['distance_m']}m" if entry.get("distance_m") is not None else ""
        prefix = "📍 **[선택됨]** " if highlighted else ""
        st.markdown(f"{prefix}**{entry['name']}**")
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
            st.caption(f"상세 위치: {entry['note']}")
        if entry.get("map_url"):
            st.link_button("지도에서 보기", entry["map_url"], width="stretch")


def _extract_selected_point(
    selection: Any,
    coord_entries: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not selection or not coord_entries:
        return None
    indices = (selection.get("indices") or {}).get(_LAYER_ID) or []
    if indices:
        idx = int(indices[0])
        if 0 <= idx < len(coord_entries):
            return coord_entries[idx]
    objects = (selection.get("objects") or {}).get(_LAYER_ID) or []
    if objects:
        obj = objects[0]
        raw_idx = obj.get("row_idx")
        if raw_idx is not None and 0 <= int(raw_idx) < len(coord_entries):
            return coord_entries[int(raw_idx)]
    return None


def _render_interactive_map(
    items: list[dict[str, Any]],
    *,
    center_lat: float | None,
    center_lng: float | None,
    my_gps: dict[str, float] | None = None,
) -> dict[str, Any] | None:
    coord_entries = [
        entry
        for entry in items
        if entry.get("lat") is not None and entry.get("lng") is not None
    ]
    if not coord_entries and not my_gps:
        return None

    map_rows = [
        {
            "row_idx": idx,
            "lat": float(entry["lat"]),
            "lon": float(entry["lng"]),
            "name": entry["name"],
            "category": entry["category"],
            "distance_txt": f" · {entry['distance_m']}m" if entry.get("distance_m") is not None else "",
            "address": entry.get("address") or "주소 정보 없음",
            "note": entry.get("note") or "",
            "color": _CATEGORY_COLORS.get(entry["category"], _DEFAULT_PIN_COLOR),
            "radius": 10,
        }
        for idx, entry in enumerate(coord_entries)
    ]
    map_df = pd.DataFrame(map_rows)

    avg_lat = (
        center_lat
        if center_lat is not None
        else (
            float(my_gps["lat"])
            if my_gps
            else float(map_df["lat"].mean())
        )
    )
    avg_lon = (
        center_lng
        if center_lng is not None
        else (
            float(my_gps["lng"])
            if my_gps
            else float(map_df["lon"].mean())
        )
    )

    layers = []
    if not map_df.empty:
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                id=_LAYER_ID,
                data=map_df,
                get_position=["lon", "lat"],
                get_fill_color="color",
                get_line_color=[255, 255, 255],
                line_width_min_pixels=2,
                stroked=True,
                radius_units="pixels",
                get_radius="radius",
                radius_min_pixels=7,
                radius_max_pixels=18,
                pickable=True,
                auto_highlight=True,
            )
        )
    if my_gps:
        gps_df = pd.DataFrame(
            [
                {
                    "lat": float(my_gps["lat"]),
                    "lon": float(my_gps["lng"]),
                    "name": "내 현재 위치 (GPS)",
                    "category": "내 위치",
                    "distance_txt": "",
                    "address": f"{my_gps['lat']:.5f}, {my_gps['lng']:.5f}",
                    "note": "브라우저 GPS 기준",
                }
            ]
        )
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                id="my_gps_pin",
                data=gps_df,
                get_position=["lon", "lat"],
                get_fill_color=[37, 99, 235, 240],
                get_line_color=[255, 255, 255],
                line_width_min_pixels=3,
                stroked=True,
                radius_units="pixels",
                get_radius=12,
                radius_min_pixels=10,
                radius_max_pixels=16,
                pickable=True,
            )
        )

    deck = pdk.Deck(
        layers=layers,
        initial_view_state=pdk.ViewState(
            latitude=avg_lat,
            longitude=avg_lon,
            zoom=13,
            pitch=0,
        ),
        map_style=None,
        tooltip={
            "html": "<b>{name}</b><br/>{category}{distance_txt}<br/>{address}<br/><i>{note}</i>",
            "style": {
                "backgroundColor": "#1f2937",
                "color": "#ffffff",
                "fontSize": "12px",
                "padding": "6px 8px",
            },
        },
    )

    event = st.pydeck_chart(
        deck,
        height=340,
        width="stretch",
        selection_mode="single-object",
        on_select="rerun",
        key="nearby_map_chart",
    )
    st.caption("지도의 핀을 클릭하면 아래에 선택한 수거장소의 상세 정보가 표시됩니다.")
    return _extract_selected_point(getattr(event, "selection", None), coord_entries)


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

    gps_lat, gps_lng, gps_err = render_gps_button(
        key="nearby_gps_btn",
        label="📡 현재 내 위치(GPS)로 주변 찾기",
    )
    if gps_err:
        st.warning(f"GPS 확인 실패: {gps_err}")
    elif gps_lat is not None and gps_lng is not None:
        st.session_state["nearby_use_coords"] = True
        st.session_state["nearby_lat_input"] = round(gps_lat, 6)
        st.session_state["nearby_lng_input"] = round(gps_lng, 6)
        st.session_state["nearby_my_gps"] = {"lat": gps_lat, "lng": gps_lng}
        st.rerun()

    use_coords = st.checkbox(
        "GPS 좌표(위도·경도)로 직접 조회",
        value=False,
        key="nearby_use_coords",
    )
    if not use_coords:
        st.session_state.pop("nearby_my_gps", None)
    lat: float | None = None
    lng: float | None = None
    if use_coords:
        c_lat, c_lng = st.columns(2)
        lat = float(
            c_lat.number_input(
                "위도(lat)",
                min_value=33.0,
                max_value=39.0,
                value=float(st.session_state.get("nearby_lat_input", 37.6137)),
                format="%.6f",
                key="nearby_lat_input",
            )
        )
        lng = float(
            c_lng.number_input(
                "경도(lng)",
                min_value=124.0,
                max_value=132.0,
                value=float(st.session_state.get("nearby_lng_input", 127.0626)),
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
        limit=100,
    )
    items = result.get("items") or []
    sources = ", ".join(result.get("sources_used") or [])
    ext_badge = "연동됨" if result.get("external_api_enabled") else "미설정(DB·공식안내 모드)"
    st.caption(f"조회 결과 {len(items)}건 · 데이터 출처: {sources} · 카카오 로컬 API: {ext_badge}")

    resolved_coords = result.get("resolved_coords") or {}
    my_gps = st.session_state.get("nearby_my_gps") if use_coords else None
    selected_point = _render_interactive_map(
        items,
        center_lat=resolved_coords.get("lat"),
        center_lng=resolved_coords.get("lng"),
        my_gps=my_gps,
    )
    if selected_point is not None:
        _render_point_card(selected_point, highlighted=True)

    if items:
        list_limit = 20
        if len(items) > list_limit:
            st.caption(f"목록에서는 상위 {list_limit}건만 표시하며, 나머지 위치는 위 지도 핀에서 클릭해 확인하실 수 있습니다.")
        for entry in items[:list_limit]:
            _render_point_card(entry, highlighted=False)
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
