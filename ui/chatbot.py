import inspect
import logging
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import streamlit as st

from backend_adapter import (
    ask,
    clear_ui_custom_rules,
    delete_ui_session,
    get_ui_custom_rules,
    list_ui_sessions,
    load_ui_session_messages,
    rename_ui_session,
    save_ui_custom_rules,
    save_ui_feedback,
)
import auth_ui

_CHAT_LANG_LABELS = {
    "auto": "🌐 언어: 자동 감지 (Auto)",
    "ko": "🇰🇷 한국어 (Korean)",
    "en": "🇺🇸 English",
    "zh-CN": "🇨🇳 中文(简体)",
    "zh-TW": "🇹🇼 中文(繁體)",
    "vi": "🇻🇳 Tiếng Việt",
    "th": "🇹🇭 ภาษาไทย",
    "ja": "🇯🇵 日本語",
    "uz": "🇺🇿 Oʻzbekcha",
    "ru": "🇷🇺 Русский",
}
from easter_egg_game import render_chat_easter_egg
from photo import clear_attachment, render_attachment

_SEOUL_TZ = ZoneInfo("Asia/Seoul")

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


def _ensure_chat_session_id() -> str:
    session_id = st.session_state.get("chat_session_id")
    if not session_id:
        session_id = uuid.uuid4().hex[:12]
        st.session_state["chat_session_id"] = session_id
    return session_id


def _clear_feedback_state() -> None:
    for key in list(st.session_state):
        if key.startswith("feedback_"):
            del st.session_state[key]


def _format_history_time(raw: str | None) -> str:
    if not raw:
        return ""
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(_SEOUL_TZ).strftime("%m/%d %H:%M")
    except ValueError:
        return str(raw)[:16]


def reset_chat():
    if st.session_state.get("chat_request"):
        return
    st.session_state.messages = []
    st.session_state["chat_session_id"] = uuid.uuid4().hex[:12]
    st.session_state.pop("chat_queue", None)
    st.session_state.pop("pending", None)
    st.session_state.pop("siren_alert_active", None)
    st.session_state.pop("history_rename_input", None)
    clear_attachment()
    _clear_feedback_state()


def _activate_loaded_session(session_id: str, loaded_messages: list[dict]) -> None:
    st.session_state["chat_session_id"] = session_id
    st.session_state.messages = loaded_messages
    st.session_state.pop("chat_queue", None)
    st.session_state.pop("pending", None)
    st.session_state.pop("siren_alert_active", None)
    st.session_state.pop("history_rename_input", None)
    clear_attachment()
    _clear_feedback_state()


def render_history_popover(current_session_id: str, messages: list[dict]) -> None:
    uid = auth_ui.current_user_id()
    with st.expander("🏠 우리 아파트·공간 커스텀 규칙", expanded=False):
        saved_rules = get_ui_custom_rules(current_session_id, user_id=uid)
        if st.session_state.pop("_pending_custom_rules_clear", False):
            st.session_state["custom_rules_space_input"] = ""
            st.session_state["custom_rules_text_input"] = ""
        else:
            if "custom_rules_space_input" not in st.session_state:
                st.session_state["custom_rules_space_input"] = saved_rules.get("space_name") or ""
            if "custom_rules_text_input" not in st.session_state:
                st.session_state["custom_rules_text_input"] = "\n".join(saved_rules.get("rules") or [])
        space_val = st.text_input(
            "공간명",
            key="custom_rules_space_input",
            placeholder="예: OO아파트 101동",
        )
        rules_val = st.text_area(
            "규칙 입력 (줄바꿈 구분)",
            key="custom_rules_text_input",
            placeholder="투명페트병은 수요일에만 배출",
            height=80,
        )
        r_clear_col, r_save_col = st.columns(2)
        if r_clear_col.button("규칙 초기화", key="custom_rules_clear_btn", width="stretch"):
            clear_ui_custom_rules(session_id=current_session_id, user_id=uid)
            st.session_state["_pending_custom_rules_clear"] = True
            if uid is not None and isinstance(st.session_state.get("auth_user"), dict):
                st.session_state["auth_user"]["custom_space_name"] = None
                st.session_state["auth_user"]["custom_rules"] = []
            st.toast("커스텀 규칙을 초기화했습니다.")
            st.rerun()
        if r_save_col.button("규칙 저장", key="custom_rules_save_btn", width="stretch"):
            saved_list = save_ui_custom_rules(
                session_id=current_session_id,
                raw_text=rules_val,
                space_name=space_val,
                user_id=uid,
            )
            if uid is not None and isinstance(st.session_state.get("auth_user"), dict):
                st.session_state["auth_user"]["custom_space_name"] = space_val.strip() or None
                st.session_state["auth_user"]["custom_rules"] = saved_list
            st.toast("커스텀 규칙이 저장되었습니다.")
            st.rerun()

    st.caption("이전 대화를 불러와 이어서 질문하거나 정리할 수 있습니다.")
    search_query = st.text_input(
        "기록 검색",
        key="history_search_query",
        placeholder="품목·질문·지역 검색",
        label_visibility="collapsed",
    )
    sessions = list_ui_sessions(query=search_query, limit=15, user_id=uid)

    if messages or any(item.get("session_id") == current_session_id for item in sessions):
        with st.container(key="history_rename_box"):
            title_col, save_col = st.columns([2.2, 1.0], vertical_alignment="center")
            new_title = title_col.text_input(
                "대화 제목",
                key="history_rename_input",
                placeholder="현재 대화 제목 변경",
                label_visibility="collapsed",
            )
            if save_col.button("제목 저장", key="history_rename_btn", width="stretch"):
                if rename_ui_session(current_session_id, new_title):
                    st.session_state.pop("history_rename_input", None)
                    st.rerun()

    if not sessions:
        st.caption("저장된 대화가 아직 없습니다.")
        return

    for entry in sessions:
        sid = str(entry.get("session_id") or "")
        if not sid:
            continue
        title = str(
            entry.get("title") or entry.get("last_message_preview") or sid
        ).strip()
        if len(title) > 28:
            title = f"{title[:28]}…"
        if sid == current_session_id:
            title = f"{title} (현재)"
        region_label = entry.get("region") or "전국"
        turns = int(entry.get("turn_count") or 0)
        ts = _format_history_time(entry.get("updated_at"))
        meta = f"{region_label} · {turns}턴" + (f" · {ts}" if ts else "")

        with st.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(meta)
            load_col, del_col = st.columns([1.4, 1.0])
            if load_col.button("불러오기", key=f"hist_load_{sid}", width="stretch"):
                _, loaded_messages = load_ui_session_messages(sid)
                _activate_loaded_session(sid, loaded_messages)
                st.rerun()
            if del_col.button("삭제", key=f"hist_del_{sid}", width="stretch"):
                delete_ui_session(sid)
                if sid == current_session_id:
                    reset_chat()
                st.rerun()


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
    session_id = _ensure_chat_session_id()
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

        ask_params = inspect.signature(ask).parameters
        ask_kwargs = {}
        if "on_status" in ask_params:
            ask_kwargs["on_status"] = _on_status
        if "session_id" in ask_params:
            ask_kwargs["session_id"] = session_id
        if "lang" in ask_params:
            ask_kwargs["lang"] = request.get("lang") or st.session_state.get("chat_lang_code", "auto")
        if "user_id" in ask_params:
            ask_kwargs["user_id"] = auth_ui.current_user_id()
        request["future"] = pool.submit(
            ask,
            message["content"],
            request["region"],
            message["image"],
            list(messages),
            **ask_kwargs,
        )

    with st.container(key="chat_header"):
        title, history_col, reset = st.columns([2.1, 0.85, 1.05], vertical_alignment="center")
        title.title("분리배출 상담")
        with history_col:
            with st.popover("기록", width="stretch", disabled=request is not None):
                render_history_popover(session_id, messages)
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
                    rating_choice = st.radio(
                        "답변 평가", ["미평가", "도움 됨", "도움 안 됨"],
                        horizontal=True, key=f"feedback_{i}",
                    )
                    saved_key = f"feedback_saved_{i}"
                    if rating_choice != "미평가" and st.session_state.get(saved_key) != rating_choice:
                        prev_query = (
                            messages[i - 1]["content"]
                            if i > 0 and messages[i - 1].get("role") == "user"
                            else ""
                        )
                        if save_ui_feedback(
                            session_id=session_id,
                            query=prev_query or "(질문)",
                            rating_label=rating_choice,
                            answer_summary=message.get("content", ""),
                            region=region,
                            is_fallback=message.get("status") == "unavailable",
                            user_id=auth_ui.current_user_id(),
                        ):
                            st.session_state[saved_key] = rating_choice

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
        selected_lang = st.selectbox(
            "응답 언어",
            list(_CHAT_LANG_LABELS),
            index=0,
            format_func=lambda code: _CHAT_LANG_LABELS[code],
            key="chat_lang_code",
            label_visibility="collapsed",
        )

    pending = st.session_state.pop("pending", None)
    if pending or text or photo_only:
        question = pending or text or "사진 속 품목의 분리배출 방법을 알려주세요."
        attachment = image if not pending else None
        queue.append({
            "message": {"role": "user", "content": question, "image": attachment},
            "region": dict(region),
            "lang": selected_lang,
        })
        if attachment:
            clear_attachment()
        st.rerun()

    if waiting_slot is not None:
        with waiting_slot:
            render_waiting(request)
