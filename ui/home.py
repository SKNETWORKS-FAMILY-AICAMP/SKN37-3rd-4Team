import logging
from datetime import datetime
from html import escape

import streamlit as st

import data_loader as dl


def render(region):
    now = datetime.now(dl.SEOUL)
    today = now.date()
    date_label = f"오늘: {today.month}월 {today.day}일({dl.WEEKDAYS[today.weekday()]})"
    rows = None
    error = False
    if region.get("district"):
        try:
            rows = dl.region_rows(dl.load_schedule(), region)
        except (OSError, ValueError, KeyError):
            logging.getLogger(__name__).exception("배출 일정을 읽지 못했습니다.")
            error = True

    cards = []
    available = []
    for prefix, label in dl.KINDS.items():
        info = dl.kind_schedule(rows, prefix, now) if rows is not None else None
        if not info:
            status, icon, style = "확인 필요", "—", ""
            days = next_date = time_text = "—"
        else:
            active = info["today"]
            status = "오늘 배출 일정 있음" if active else "오늘 배출 일정 없음"
            icon, style = ("✓", "available") if active else ("×", "unavailable")
            days, next_date, time_text = info["days"], info["next"], info["time"]
            if active:
                available.append(f"{label} ({time_text})")
        cards.append(
            f'<div class="schedule-card {style}">'
            f'<div class="schedule-name">{label}</div>'
            f'<div class="schedule-icon">{icon}</div>'
            f'<div class="schedule-status">{status}</div>'
            f'<div class="schedule-days">{escape(days)}</div>'
            f'<div class="schedule-next">{escape(next_date)}</div>'
            f'<div class="schedule-time">{escape(time_text)}</div></div>'
        )

    st.markdown(
        f'<div class="schedule-panel"><div class="schedule-date">{date_label}</div>'
        f'<div class="schedule-grid">{"".join(cards)}</div></div>',
        unsafe_allow_html=True,
    )
    if error:
        notice = "배출 일정 데이터를 불러올 수 없습니다."
    elif not region.get("district"):
        notice = "지역을 설정하면 배출 일정을 확인할 수 있습니다."
    elif rows.empty:
        notice = "선택한 지역의 배출 정보가 없습니다."
    elif available:
        notice = "오늘 배출 일정: " + " · ".join(available)
    else:
        notice = "배출 요일 또는 세부 지역을 확인해 주세요."
    st.markdown(
        f'<div class="schedule-alert">{escape(notice)}</div>', unsafe_allow_html=True,
    )
    if rows is not None and not rows.empty:
        with st.container(key="schedule_guidance"):
            st.markdown(
                '<p class="schedule-note">정기 일정 기준 · 공휴일과 임시 변경은 지역 공지 확인</p>',
                unsafe_allow_html=True,
            )
            with st.expander("배출 안내 및 출처"):
                st.caption(f"{dl.SCHEDULE_SOURCE} · 정기 일정 기준")
                for value in dl.non_collection_days(rows):
                    st.write(f"미수거일 원문 · {value}")
