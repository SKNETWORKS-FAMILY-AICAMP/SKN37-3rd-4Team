import logging

import streamlit as st

from data_loader import faq_entries


def search_key(text: str) -> str:
    return "".join(text.casefold().split())


def render():
    st.title("자주 묻는 질문")
    try:
        entries = faq_entries()
    except (OSError, ValueError, KeyError):
        logging.getLogger(__name__).exception("환경부 Q&A 파일을 읽지 못했습니다.")
        st.warning("공식 Q&A를 불러올 수 없습니다.")
        return

    query = search_key(st.text_input("검색", placeholder="예: 비닐, 아이스팩"))
    visible = entries[:5]
    if query:
        visible = [entry for entry in entries if any(query in search_key(text) for text in entry[:2])]
    for question, answer, _ in visible:
        with st.expander(question):
            st.write(answer)
    if not visible:
        st.info("검색 결과가 없습니다.")
