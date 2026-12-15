"""Streamlit 로그인 · 회원가입 · 카카오 OAuth(로그인/연동) · 첫 진입 게이트 화면."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import httpx
import streamlit as st

from backend_adapter import (
    claim_ui_guest_sessions,
    complete_ui_kakao_callback,
    get_ui_kakao_status,
    login_ui_user,
    register_ui_user,
    start_ui_kakao_oauth,
    unlink_ui_kakao_account,
    update_ui_user_preferences,
)
from location import apply_region_to_session

LOGGER = logging.getLogger(__name__)
APP_ICON_PATH = Path(__file__).resolve().parents[1] / "frontend" / "assets" / "images" / "app_icon.png"


def current_user() -> dict[str, Any] | None:
    user = st.session_state.get("auth_user")
    return user if isinstance(user, dict) and user.get("id") else None


def current_user_id() -> int | None:
    user = current_user()
    return int(user["id"]) if user else None


def _apply_logged_in_user(user: dict[str, Any], token: str | None = None) -> None:
    st.session_state["auth_user"] = user
    if token:
        st.session_state["auth_token"] = token
    st.session_state["auth_entered"] = True
    st.session_state.pop("st_kakao_pending", None)

    guest_sid = st.session_state.get("chat_session_id")
    if guest_sid and user.get("id"):
        try:
            claim_ui_guest_sessions(int(user["id"]), [str(guest_sid)])
        except Exception:
            LOGGER.debug("게스트 세션 귀속 건너뜀", exc_info=True)

    if user.get("province") and user.get("district") and not st.session_state.get("province"):
        apply_region_to_session(
            user["province"],
            user["district"],
            user.get("neighborhood") or "",
        )


def logout_ui_user() -> None:
    st.session_state.pop("auth_user", None)
    st.session_state.pop("auth_token", None)
    st.session_state.pop("st_kakao_pending", None)
    st.session_state["auth_entered"] = False


def _resolve_kakao_redirect_uri() -> str:
    from configs.settings import settings

    explicit = (getattr(settings, "kakao_redirect_uri", None) or "").strip()
    if explicit:
        return explicit
    try:
        resp = httpx.get("http://localhost:8000/api/v1/health", timeout=0.6)
        if resp.is_success:
            return "http://localhost:8000/api/v1/auth/kakao/callback"
    except httpx.HTTPError:
        pass
    return "http://localhost:8501"


def handle_kakao_query_callback() -> None:
    """Streamlit URL(?code=...&state=...)로 직접 카카오 콜백이 들어온 경우 처리합니다."""
    params = st.query_params
    code = params.get("code")
    state = params.get("state")
    err = params.get("error")
    if not state or (not code and not err):
        return

    ok, msg = complete_ui_kakao_callback(state=str(state), code=str(code) if code else None, error=str(err) if err else None)
    for k in ("code", "state", "error", "error_description"):
        if k in params:
            del params[k]

    if ok:
        status_res = get_ui_kakao_status(str(state))
        if status_res.get("status") == "completed" and status_res.get("user"):
            _apply_logged_in_user(status_res["user"], status_res.get("access_token"))
            st.toast(msg)
            st.rerun()
    st.session_state["auth_flash_error"] = msg
    st.rerun()


@st.fragment(run_every=1.5)
def _poll_kakao_pending_fragment(key_prefix: str) -> None:
    pending = st.session_state.get("st_kakao_pending")
    if not isinstance(pending, dict) or not pending.get("state"):
        return

    status_res = get_ui_kakao_status(str(pending["state"]))
    st_val = status_res.get("status")
    if st_val == "completed" and status_res.get("user"):
        _apply_logged_in_user(status_res["user"], status_res.get("access_token"))
        st.toast("💛 카카오 로그인/연동이 완료되었습니다!")
        st.rerun()
    elif st_val in {"error", "expired"}:
        st.session_state.pop("st_kakao_pending", None)
        st.session_state["auth_flash_error"] = status_res.get("error_message") or "카카오 인증에 실패했습니다."
        st.rerun()
    else:
        st.info("카카오 인증 완료를 기다리고 있습니다...")
        if st.button("인증 대기 취소", key=f"{key_prefix}_kakao_cancel", width="stretch"):
            st.session_state.pop("st_kakao_pending", None)
            st.rerun()


def _render_kakao_action_block(*, key_prefix: str, link_user_id: int | None = None) -> None:
    pending = st.session_state.get("st_kakao_pending")
    btn_label = "💛 카카오 계정 연동하기" if link_user_id is not None else "💛 카카오로 시작하기"

    if isinstance(pending, dict) and pending.get("authorize_url"):
        st.link_button("🔗 카카오 로그인 창 열기", pending["authorize_url"], width="stretch")
        st.caption(f"Redirect URI: `{pending.get('redirect_uri', '')}`")
        _poll_kakao_pending_fragment(key_prefix)
        return

    if st.button(btn_label, key=f"{key_prefix}_kakao_start", width="stretch"):
        try:
            started = start_ui_kakao_oauth(
                redirect_uri=_resolve_kakao_redirect_uri(),
                link_user_id=link_user_id,
            )
            st.session_state["st_kakao_pending"] = started
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))


def _render_email_auth_form(*, key_prefix: str) -> None:
    reg_key = f"{key_prefix}_register_mode"
    is_register = bool(st.session_state.get(reg_key, False))

    if st.button(
        "이미 계정이 있나요? 로그인으로 전환" if is_register else "계정이 없나요? 이메일로 회원가입",
        key=f"{key_prefix}_toggle_mode",
        width="stretch",
    ):
        st.session_state[reg_key] = not is_register
        st.rerun()

    nickname = ""
    if is_register:
        nickname = st.text_input("닉네임 (선택)", key=f"{key_prefix}_nickname")
    email = st.text_input("이메일", key=f"{key_prefix}_email", placeholder="name@example.com")
    password = st.text_input(
        "비밀번호 (6자 이상)" if is_register else "비밀번호",
        type="password",
        key=f"{key_prefix}_password",
    )

    submit_label = "회원가입 완료" if is_register else "이메일로 로그인"
    if st.button(submit_label, key=f"{key_prefix}_submit_local", type="primary", width="stretch"):
        if not email.strip() or not password:
            st.warning("이메일과 비밀번호를 입력해 주세요.")
            return
        try:
            res = (
                register_ui_user(email=email, password=password, nickname=nickname)
                if is_register
                else login_ui_user(email=email, password=password)
            )
            _apply_logged_in_user(res["user"], res.get("access_token"))
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))


def render_welcome_gate() -> None:
    """로그인 / 게스트 선택 첫 진입 화면을 렌더링합니다."""
    if err_msg := st.session_state.pop("auth_flash_error", None):
        st.error(err_msg)

    with st.container(border=True):
        if APP_ICON_PATH.exists():
            _, img_col, _ = st.columns([1.4, 1, 1.4])
            img_col.image(str(APP_ICON_PATH), width=92)
        st.markdown(
            "<h2 style='text-align:center; margin:6px 0 4px;'>Re:Cycle All</h2>"
            "<p style='text-align:center; color:#4b5563; font-size:0.9rem; margin-bottom:16px;'>"
            "AI 분리배출 상담 · 우리 동네 배출일정 · 주변 수거함 안내</p>",
            unsafe_allow_html=True,
        )

        _render_kakao_action_block(key_prefix="gate")

        show_email = bool(st.session_state.get("gate_show_email", False))
        if st.button("✉️ 이메일로 로그인 / 회원가입", key="gate_toggle_email", width="stretch"):
            st.session_state["gate_show_email"] = not show_email
            st.rerun()

        if st.session_state.get("gate_show_email"):
            st.divider()
            _render_email_auth_form(key_prefix="gate_form")

        st.divider()
        if st.button("👤 게스트로 사용하기", key="gate_guest_btn", width="stretch"):
            st.session_state["auth_entered"] = True
            st.rerun()
        st.caption("로그인하면 내 동네 · 대화 기록 · 커스텀 규칙이 웹과 휴대폰 앱에서 함께 유지됩니다.")


def render_header_auth_popover(region: dict | None = None) -> None:
    user = current_user()
    if user:
        nick = (user.get("nickname") or "").strip() or f"사용자#{user['id']}"
        short_nick = nick if len(nick) <= 6 else f"{nick[:6]}…"
        chip_label = f"{'💛' if user.get('kakao_linked') else '👤'} {short_nick}"
    else:
        chip_label = "👤 로그인"

    with st.popover(chip_label, width="stretch"):
        if err_msg := st.session_state.pop("auth_flash_error", None):
            st.error(err_msg)

        if user is None:
            st.markdown("**🔐 로그인 · 계정 연동**")
            st.caption("로그인 시 내 동네 · 기록 · 커스텀 규칙이 계정에 저장됩니다.")
            _render_kakao_action_block(key_prefix="hdr")
            st.divider()
            _render_email_auth_form(key_prefix="hdr_form")
            return

        nick = (user.get("nickname") or "").strip() or f"사용자#{user['id']}"
        st.markdown(f"**{'💛 카카오 연동 계정' if user.get('kakao_linked') else '👤 내 계정'} · {nick}**")
        if user.get("email"):
            st.caption(user["email"])

        saved_region = " ".join(
            str(user.get(k) or "").strip()
            for k in ("province", "district", "neighborhood")
            if user.get(k)
        ) or "미설정"
        st.write(f"📍 저장된 동네: {saved_region}")
        rules_list = list(user.get("custom_rules") or [])
        st.write(f"🏠 공간 규칙: {user.get('custom_space_name') or '미설정'} ({len(rules_list)}개)")

        if not user.get("kakao_linked"):
            _render_kakao_action_block(key_prefix="hdr_link", link_user_id=int(user["id"]))
        elif user.get("has_password"):
            if st.button("카카오 연동 해제", key="hdr_unlink_kakao", width="stretch"):
                try:
                    st.session_state["auth_user"] = unlink_ui_kakao_account(int(user["id"]))
                    st.toast("카카오 계정 연동이 해제되었습니다.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

        sel = dict(region or {})
        if sel.get("district"):
            if st.button("현재 동네 내 계정에 저장", key="hdr_sync_region", width="stretch"):
                updated = update_ui_user_preferences(
                    int(user["id"]),
                    province=sel.get("province") or "",
                    district=sel.get("district") or "",
                    neighborhood=sel.get("neighborhood") or "",
                )
                st.session_state["auth_user"] = updated
                st.toast("현재 동네가 계정에 저장되었습니다.")
                st.rerun()

        if st.button("로그아웃", key="hdr_logout_btn", width="stretch"):
            logout_ui_user()
            st.rerun()
