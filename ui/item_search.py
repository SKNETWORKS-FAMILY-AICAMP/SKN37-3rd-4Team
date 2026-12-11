import logging

import streamlit as st

from data_loader import load_items


def render():
    try:
        items = load_items()
    except (OSError, ValueError, KeyError):
        logging.getLogger(__name__).exception("품목 사전을 읽지 못했습니다.")
        st.warning("품목 데이터를 불러올 수 없습니다.")
        return

    category = st.selectbox(
        "폐기물 분류", sorted(items["분류"].unique()), index=None,
        placeholder="분류를 선택하세요", key="item_category",
    )
    if category is None:
        return

    filtered = items.loc[items["분류"].eq(category)]
    name = st.selectbox(
        "세부 품목", sorted(filtered["품목"].unique()), index=None,
        placeholder="품목을 선택하세요", key=f"item_name_{category}",
    )
    if name is None:
        return

    with st.container(border=True):
        st.subheader(name)
        st.caption(category)
        for row in filtered.loc[filtered["품목"].eq(name)].to_dict("records"):
            for path in row["분류 경로"].split("|"):
                levels = [level.strip() for level in path.split(">")]
                if levels[0] == category and len(levels) > 1:
                    st.write(" › ".join(levels[1:]))
            st.markdown("**분리배출 방법**")
            st.write(row["배출방법"] or "등록된 정보가 없습니다.")
            if row.get("유의사항"):
                st.write(row["유의사항"])
            if row.get("상세페이지URL", "").startswith(("https://", "http://")):
                st.link_button("출처 · 공식 품목사전", row["상세페이지URL"])
            elif row.get("출처"):
                st.caption(row["출처"])
    st.caption("배출장소와 시간은 지역별 기준을 확인해 주세요.")
