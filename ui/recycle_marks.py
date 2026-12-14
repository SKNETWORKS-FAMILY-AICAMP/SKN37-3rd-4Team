import streamlit as st

from src.services.catalog_service import MARK_GROUPS, MARKS, PLASTIC_CODES


def select_mark(mark):
    st.session_state.selected_mark = mark


def render_mark_buttons(group, marks):
    marks = list(marks)
    for start in range(0, len(marks), 3):
        batch = marks[start:start + 3]
        for column, mark in zip(st.columns(len(batch)), batch):
            column.button(
                f"♻ {mark.removeprefix(group + ' ')}", key=f"mark_card_{mark}", width="stretch",
                on_click=select_mark, args=(mark,),
            )


def render():
    with st.container(key="recycling_marks"):
        selected = st.session_state.get("selected_mark")
        if selected not in MARKS:
            for index, (group, marks) in enumerate(MARK_GROUPS.items()):
                with st.container(key=f"recycling_group_{index}"):
                    st.subheader(group, anchor=False)
                    render_mark_buttons(group, marks)
            return

        items, method, warnings = MARKS[selected]
        st.title(f"♻ {selected}", anchor=False)
        for heading, body in (("분리배출 방법", method), ("주의사항", warnings), ("대표 품목", items)):
            with st.container(border=True):
                st.subheader(heading, anchor=False)
                st.write(body)
        st.button("다른 마크 확인하기", width="stretch", on_click=select_mark, args=(None,))
