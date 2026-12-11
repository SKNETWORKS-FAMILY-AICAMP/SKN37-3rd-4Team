import inspect
import logging
import re
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from backend_adapter import ask
from easter_egg_game import render_chat_easter_egg
from photo import clear_attachment, render_attachment

_EGG_AVATARS = {
    "siren": "🚨",
    "comfort": "💚",
    "fine": "💸",
    "credits": "🎬",
}

EXAMPLES = (
    "페트병은 어떻게 버려?",
    "소파 버리는 비용은 얼마야?",
    "우리 동네 배출 요일을 알려줘.",
)
_CODE_SPAN_RE = re.compile(r"(```[\s\S]*?```|`[^`]*`)")
_SINGLE_TILDE_RE = re.compile(r"(?<!\\)(?<!~)~(?!~)")


def _escape_markdown_tildes(text: str) -> str:
    """Streamlit 마크다운에서 범위 물결표(~) 두 개가 취소선으로 렌더링되지 않도록 이스케이프합니다."""
    parts = _CODE_SPAN_RE.split(text)
    for idx in range(0, len(parts), 2):
        parts[idx] = _SINGLE_TILDE_RE.sub(lambda _: r"\~", parts[idx])
    return "".join(parts)


def set_question(question):
    if not st.session_state.get("chat_request"):
        st.session_state.pending = question


def reset_chat():
    if st.session_state.get("chat_request"):
        return
    st.session_state.messages = []
    st.session_state.pop("chat_queue", None)
    st.session_state.pop("pending", None)
    st.session_state.pop("siren_alert_active", None)
    clear_attachment()
    for key in list(st.session_state):
        if key.startswith("feedback_"):
            del st.session_state[key]


def render_sources(message):
    citations = message.get("citations", [])
    evidence = message.get("evidence", [])
    if not (citations or evidence):
        return
    with st.expander("출처 및 검색 근거"):
        for source in citations:
            st.write(_escape_markdown_tildes(source["title"]))
        for chunk in evidence:
            st.write(_escape_markdown_tildes(chunk["excerpt"]))


@st.cache_resource(show_spinner=False)
def response_pool():
    return ThreadPoolExecutor(max_workers=4, thread_name_prefix="recycle-chat")


@st.fragment(run_every=0.25)
def render_waiting(request):
    status_log = list(request.get("status_log") or [])
    with st.chat_message("assistant", avatar="♻️"):
        if status_log:
            st.markdown(f"**생각중...** {status_log[-1]}")
            if len(status_log) > 1:
                st.caption(" → ".join(status_log[:-1]))
        else:
            st.markdown("생각중...")

    future = request["future"]
    if not future.done():
        return
    try:
        result = future.result()
    except Exception:
        logging.getLogger(__name__).exception("상담 요청 처리 실패")
        result = {
            "answer": "답변을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.",
            "elapsed_seconds": None, "tokens": None, "status": "error",
        }
    messages = st.session_state.messages
    measurements = st.session_state.setdefault("chat_measurements", [])
    st.session_state.pop("chat_request")
    if result.get("easter_egg") == "siren":
        st.session_state["siren_alert_active"] = True
    messages.extend([request["message"], {**result, "role": "assistant", "content": result["answer"]}])
    if result["elapsed_seconds"] is not None:
        measurements.append({key: result[key] for key in ("elapsed_seconds", "tokens", "status")})
    st.rerun()


def render(region):
    messages = st.session_state.setdefault("messages", [])
    queue = st.session_state.setdefault("chat_queue", [])
    request = st.session_state.get("chat_request")
    if request is None and queue:
        pool = response_pool()
        request = queue[0]
        message = request["message"]
        st.session_state.chat_request = request
        queue.pop(0)
        status_log: list[str] = []
        request["status_log"] = status_log

        def _on_status(label: str) -> None:
            if label and (not status_log or status_log[-1] != label):
                status_log.append(label)

        if "on_status" in inspect.signature(ask).parameters:
            request["future"] = pool.submit(
                ask,
                message["content"],
                request["region"],
                message["image"],
                list(messages),
                on_status=_on_status,
            )
        else:
            request["future"] = pool.submit(
                ask, message["content"], request["region"], message["image"], list(messages)
            )

    with st.container(key="chat_header"):
        title, reset = st.columns([3, 1], vertical_alignment="center")
        title.title("분리배출 상담")
        reset.button("새 대화", width="stretch", on_click=reset_chat, disabled=request is not None)

    visible_messages = [*messages, request["message"]] if request else messages
    chat_panel = st.container(key="chat_panel")
    with chat_panel.container(height=240, border=False, autoscroll=True):
        if not visible_messages:
            with st.chat_message("assistant", avatar="♻️"):
                st.markdown("**안녕하세요!** 버리려는 물건을 질문하거나 사진을 보내주세요.")
            st.markdown('<p class="chat-recommendations-label">추천 질문</p>', unsafe_allow_html=True)
            for i, question in enumerate(EXAMPLES):
                st.button(question, key=f"example_{i}", width="stretch", on_click=set_question, args=(question,))

        for i, message in enumerate(visible_messages):
            egg_type = message.get("easter_egg")
            avatar = _EGG_AVATARS.get(egg_type, "♻️") if message["role"] == "assistant" else None
            with st.chat_message(message["role"], avatar=avatar):
                if image := message.get("image"):
                    st.image(image, width=180)
                if not (message["role"] == "assistant" and egg_type and render_chat_easter_egg(message)):
                    st.markdown(_escape_markdown_tildes(message["content"]))
                if message["role"] == "assistant":
                    render_sources(message)
                    st.radio(
                        "답변 평가", ["미평가", "도움 됨", "도움 안 됨"],
                        horizontal=True, key=f"feedback_{i}",
                    )

        waiting_slot = st.container() if request else None

    with chat_panel:
        with st.container(key="chat_composer"):
            attachments, composer = st.columns([1, 8], vertical_alignment="center")
            image = render_attachment(attachments)
            text = composer.chat_input("분리배출 질문 입력", max_chars=1000, key="chat_question")
        photo_only = False
        if image:
            with st.container(key="photo_preview"):
                st.image(image, width=76)
                photo_only = st.button("사진만 보내기", key="send_photo_only")
        if queue:
            st.caption(f"대기 중인 질문 {len(queue)}개")

    pending = st.session_state.pop("pending", None)
    if pending or text or photo_only:
        question = pending or text or "사진 속 품목의 분리배출 방법을 알려주세요."
        attachment = image if not pending else None
        queue.append({
            "message": {"role": "user", "content": question, "image": attachment},
            "region": dict(region),
        })
        if attachment:
            clear_attachment()
        st.rerun()

    if waiting_slot is not None:
        with waiting_slot:
            render_waiting(request)
