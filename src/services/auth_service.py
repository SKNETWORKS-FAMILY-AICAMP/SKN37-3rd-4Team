"""사용자 인증(이메일·비밀번호, 카카오 OAuth, JWT 발급) 및 계정 환경동기화 서비스."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import and_, delete, or_, select

from configs.settings import settings
from src.services.database import get_engine, oauth_states_table, sessions_table, users_table

logger = logging.getLogger("recycling-rag-agent.auth")

_PBKDF2_ITERATIONS = 210_000
_LOCAL_JWT_SECRET_PATH = Path("./data/.jwt_secret")
_RUNTIME_JWT_SECRET: str | None = None


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: Any) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(str(dt)).replace(tzinfo=timezone.utc)


def _iso_or_str(dt: Any) -> str:
    if hasattr(dt, "isoformat"):
        return dt.isoformat()
    return str(dt or "")


def _get_jwt_secret() -> str:
    global _RUNTIME_JWT_SECRET
    configured = (getattr(settings, "auth_jwt_secret", "") or "").strip()
    if configured:
        return configured
    if _RUNTIME_JWT_SECRET:
        return _RUNTIME_JWT_SECRET
    try:
        if _LOCAL_JWT_SECRET_PATH.exists():
            stored = _LOCAL_JWT_SECRET_PATH.read_text(encoding="utf-8").strip()
            if stored:
                _RUNTIME_JWT_SECRET = stored
                return stored
        _LOCAL_JWT_SECRET_PATH.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_urlsafe(48)
        _LOCAL_JWT_SECRET_PATH.write_text(generated, encoding="utf-8")
        _RUNTIME_JWT_SECRET = generated
        return generated
    except OSError:
        _RUNTIME_JWT_SECRET = secrets.token_urlsafe(48)
        return _RUNTIME_JWT_SECRET


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(f"{raw}{padding}".encode("ascii"))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    parts = encoded.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(computed, expected)


def create_access_token(*, user_id: int, provider: str) -> str:
    now = int(_now_utc().timestamp())
    expire_mins = max(5, int(getattr(settings, "auth_token_expire_minutes", 60 * 24 * 7)))
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": str(user_id),
                "provider": provider,
                "iat": now,
                "exp": now + expire_mins * 60,
            }
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(_get_jwt_secret().encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any] | None:
    parts = (token or "").strip().split(".")
    if len(parts) != 3:
        return None
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(
        _get_jwt_secret().encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except (ValueError, json.JSONDecodeError):
        return None

    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(_now_utc().timestamp()):
        return None
    return payload


def _row_to_user(row: Any) -> dict[str, Any]:
    try:
        raw_rules = json.loads(row.custom_rules_json or "[]")
    except json.JSONDecodeError:
        raw_rules = []
    kakao_id = getattr(row, "kakao_id", None) or (
        row.provider_user_id if row.provider == "kakao" else None
    )
    return {
        "id": int(row.id),
        "provider": str(row.provider or "local"),
        "kakao_linked": bool(kakao_id),
        "has_password": bool(getattr(row, "password_hash", None)),
        "email": row.email,
        "nickname": str(row.nickname or ""),
        "avatar_url": row.avatar_url,
        "province": row.province,
        "district": row.district,
        "neighborhood": row.neighborhood,
        "custom_space_name": row.custom_space_name,
        "custom_rules": [str(r) for r in raw_rules if str(r).strip()],
        "created_at": _iso_or_str(row.created_at),
    }


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(select(users_table).where(users_table.c.id == user_id)).first()
    return _row_to_user(row) if row is not None else None


def get_user_from_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    payload = decode_access_token(token)
    if payload is None:
        return None
    try:
        uid = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    return get_user_by_id(uid)


def register_local_user(*, email: str, password: str, nickname: str = "") -> dict[str, Any]:
    clean_email = email.strip().lower()
    clean_nick = nickname.strip() or clean_email.split("@", 1)[0]
    now = _now_utc()
    engine = get_engine()

    with engine.begin() as conn:
        dup = conn.execute(
            select(users_table.c.id).where(
                and_(
                    users_table.c.provider == "local",
                    users_table.c.email == clean_email,
                )
            )
        ).first()
        if dup is not None:
            raise ValueError("이미 가입된 이메일 주소입니다.")

        res = conn.execute(
            users_table.insert().values(
                provider="local",
                provider_user_id=None,
                email=clean_email,
                password_hash=hash_password(password),
                nickname=clean_nick[:128],
                avatar_url=None,
                custom_rules_json="[]",
                created_at=now,
                updated_at=now,
            )
        )
        uid = int(res.inserted_primary_key[0])
        row = conn.execute(select(users_table).where(users_table.c.id == uid)).first()

    user = _row_to_user(row)
    return {
        "access_token": create_access_token(user_id=user["id"], provider="local"),
        "token_type": "bearer",
        "user": user,
    }


def authenticate_local_user(*, email: str, password: str) -> dict[str, Any]:
    clean_email = email.strip().lower()
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            select(users_table).where(
                and_(
                    users_table.c.provider == "local",
                    users_table.c.email == clean_email,
                )
            )
        ).first()
    if row is None or not verify_password(password, row.password_hash):
        raise ValueError("이메일 또는 비밀번호가 올바르지 않습니다.")
    user = _row_to_user(row)
    return {
        "access_token": create_access_token(user_id=user["id"], provider="local"),
        "token_type": "bearer",
        "user": user,
    }


def update_user_preferences(
    user_id: int,
    *,
    nickname: str | None = None,
    province: str | None = None,
    district: str | None = None,
    neighborhood: str | None = None,
    custom_space_name: str | None = None,
    custom_rules: list[str] | None = None,
) -> dict[str, Any]:
    engine = get_engine()
    values: dict[str, Any] = {"updated_at": _now_utc()}
    if nickname is not None:
        cleaned_nick = nickname.strip()
        if cleaned_nick:
            values["nickname"] = cleaned_nick[:128]
    if province is not None:
        values["province"] = province.strip() or None
    if district is not None:
        values["district"] = district.strip() or None
    if neighborhood is not None:
        cleaned_nb = neighborhood.strip()
        values["neighborhood"] = None if cleaned_nb in {"", "전체"} else cleaned_nb
    if custom_space_name is not None:
        values["custom_space_name"] = custom_space_name.strip() or None
    if custom_rules is not None:
        cleaned_rules = [str(r).strip() for r in custom_rules if str(r).strip()]
        values["custom_rules_json"] = json.dumps(cleaned_rules, ensure_ascii=False)

    with engine.begin() as conn:
        conn.execute(
            users_table.update().where(users_table.c.id == user_id).values(**values)
        )
        row = conn.execute(select(users_table).where(users_table.c.id == user_id)).first()
    if row is None:
        raise ValueError("사용자를 찾을 수 없습니다.")
    return _row_to_user(row)


def claim_guest_sessions(user_id: int, session_ids: list[str]) -> int:
    clean_ids = [sid.strip() for sid in session_ids if sid and sid.strip()]
    if not clean_ids:
        return 0
    engine = get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            sessions_table.update()
            .where(
                and_(
                    sessions_table.c.session_id.in_(clean_ids),
                    sessions_table.c.user_id.is_(None),
                )
            )
            .values(user_id=user_id)
        )
        return int(result.rowcount or 0)


def _upsert_kakao_user(
    *,
    kakao_id: str,
    nickname: str,
    email: str | None,
    avatar_url: str | None,
) -> dict[str, Any]:
    now = _now_utc()
    engine = get_engine()
    with engine.begin() as conn:
        existing = conn.execute(
            select(users_table).where(
                or_(
                    users_table.c.kakao_id == kakao_id,
                    and_(
                        users_table.c.provider == "kakao",
                        users_table.c.provider_user_id == kakao_id,
                    ),
                )
            )
        ).first()
        if existing is None:
            res = conn.execute(
                users_table.insert().values(
                    provider="kakao",
                    provider_user_id=kakao_id,
                    kakao_id=kakao_id,
                    email=email,
                    password_hash=None,
                    nickname=nickname[:128] or f"카카오사용자_{kakao_id[-4:]}",
                    avatar_url=avatar_url,
                    custom_rules_json="[]",
                    created_at=now,
                    updated_at=now,
                )
            )
            uid = int(res.inserted_primary_key[0])
        else:
            uid = int(existing.id)
            updates: dict[str, Any] = {"updated_at": now, "kakao_id": kakao_id}
            if nickname and (existing.provider == "kakao" or not existing.nickname):
                updates["nickname"] = nickname[:128]
            if email and not existing.email:
                updates["email"] = email
            if avatar_url:
                updates["avatar_url"] = avatar_url
            conn.execute(users_table.update().where(users_table.c.id == uid).values(**updates))
        row = conn.execute(select(users_table).where(users_table.c.id == uid)).first()
    return _row_to_user(row)


def _link_kakao_to_existing_user(
    *,
    user_id: int,
    kakao_id: str,
    nickname: str,
    avatar_url: str | None,
) -> dict[str, Any]:
    now = _now_utc()
    engine = get_engine()
    with engine.begin() as conn:
        target = conn.execute(select(users_table).where(users_table.c.id == user_id)).first()
        if target is None:
            raise ValueError("연동 대상 계정을 찾을 수 없습니다.")

        conflict = conn.execute(
            select(users_table.c.id).where(
                and_(
                    users_table.c.id != user_id,
                    or_(
                        users_table.c.kakao_id == kakao_id,
                        and_(
                            users_table.c.provider == "kakao",
                            users_table.c.provider_user_id == kakao_id,
                        ),
                    ),
                )
            )
        ).first()
        if conflict is not None:
            raise ValueError("이미 다른 계정에 연동된 카카오 계정입니다.")

        updates: dict[str, Any] = {
            "kakao_id": kakao_id,
            "updated_at": now,
        }
        if not target.nickname and nickname:
            updates["nickname"] = nickname[:128]
        if not target.avatar_url and avatar_url:
            updates["avatar_url"] = avatar_url
        conn.execute(users_table.update().where(users_table.c.id == user_id).values(**updates))
        row = conn.execute(select(users_table).where(users_table.c.id == user_id)).first()
    return _row_to_user(row)


def unlink_kakao_account(user_id: int) -> dict[str, Any]:
    now = _now_utc()
    engine = get_engine()
    with engine.begin() as conn:
        target = conn.execute(select(users_table).where(users_table.c.id == user_id)).first()
        if target is None:
            raise ValueError("사용자를 찾을 수 없습니다.")
        if not target.password_hash:
            raise ValueError("이메일/비밀번호 로그인 수단이 없는 계정은 카카오 연동을 해제할 수 없습니다.")
        updates: dict[str, Any] = {"kakao_id": None, "updated_at": now}
        if target.provider == "kakao":
            updates["provider"] = "local"
            updates["provider_user_id"] = None
        conn.execute(users_table.update().where(users_table.c.id == user_id).values(**updates))
        row = conn.execute(select(users_table).where(users_table.c.id == user_id)).first()
    return _row_to_user(row)


def create_kakao_authorize_state(
    *,
    redirect_uri: str,
    link_user_id: int | None = None,
) -> dict[str, str]:
    client_id = (getattr(settings, "kakao_rest_api_key", "") or "").strip()
    if not client_id:
        raise ValueError(
            "KAKAO_REST_API_KEY가 설정되지 않아 카카오 로그인을 시작할 수 없습니다."
        )
    effective_redirect = (
        (getattr(settings, "kakao_redirect_uri", None) or "").strip()
        or redirect_uri.strip()
    )
    state = secrets.token_urlsafe(32)
    now = _now_utc()
    expires_at = now + timedelta(minutes=10)

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            delete(oauth_states_table).where(oauth_states_table.c.expires_at < now)
        )
        conn.execute(
            oauth_states_table.insert().values(
                state=state,
                provider="kakao",
                status="pending",
                link_user_id=link_user_id,
                redirect_uri=effective_redirect,
                expires_at=expires_at,
                created_at=now,
            )
        )

    query = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": effective_redirect,
            "response_type": "code",
            "state": state,
        }
    )
    return {
        "state": state,
        "authorize_url": f"https://kauth.kakao.com/oauth/authorize?{query}",
        "redirect_uri": effective_redirect,
    }


async def complete_kakao_callback(
    *,
    state: str,
    code: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> tuple[bool, str]:
    clean_state = (state or "").strip()
    if not clean_state:
        return False, "잘못된 OAuth state 요청입니다."

    engine = get_engine()
    now = _now_utc()
    with engine.connect() as conn:
        state_row = conn.execute(
            select(oauth_states_table).where(oauth_states_table.c.state == clean_state)
        ).first()

    if state_row is None:
        return False, "만료되었거나 유효하지 않은 로그인 세션입니다. 앱에서 다시 시도해 주세요."
    exp_dt = _as_utc(state_row.expires_at)
    if exp_dt is not None and exp_dt < now:
        with engine.begin() as conn:
            conn.execute(
                oauth_states_table.update()
                .where(oauth_states_table.c.state == clean_state)
                .values(status="expired", error_message="로그인 유효 시간이 만료되었습니다.")
            )
        return False, "로그인 유효 시간이 만료되었습니다. 앱에서 다시 시도해 주세요."

    if error or not (code or "").strip():
        msg = (error_description or error or "카카오 로그인이 취소되었습니다.").strip()
        with engine.begin() as conn:
            conn.execute(
                oauth_states_table.update()
                .where(oauth_states_table.c.state == clean_state)
                .values(status="error", error_message=msg)
            )
        return False, msg

    client_id = (getattr(settings, "kakao_rest_api_key", "") or "").strip()
    client_secret = (getattr(settings, "kakao_client_secret", "") or "").strip()
    if not client_id:
        return False, "서버에 KAKAO_REST_API_KEY가 설정되어 있지 않습니다."

    token_data: dict[str, str] = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "redirect_uri": str(state_row.redirect_uri),
        "code": code.strip(),
    }
    if client_secret:
        token_data["client_secret"] = client_secret

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            token_resp = await client.post(
                "https://kauth.kakao.com/oauth/token",
                data=token_data,
                headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"},
            )
            if not token_resp.is_success:
                logger.warning("카카오 토큰 교환 실패 (%s): %s", token_resp.status_code, token_resp.text)
                msg = f"카카오 토큰 교환에 실패했습니다 ({token_resp.status_code})."
                with engine.begin() as conn:
                    conn.execute(
                        oauth_states_table.update()
                        .where(oauth_states_table.c.state == clean_state)
                        .values(status="error", error_message=msg)
                    )
                return False, msg

            kakao_access = str(token_resp.json().get("access_token") or "").strip()
            profile_resp = await client.get(
                "https://kapi.kakao.com/v2/user/me",
                headers={"Authorization": f"Bearer {kakao_access}"},
            )
            if not profile_resp.is_success:
                logger.warning("카카오 프로필 조회 실패 (%s)", profile_resp.status_code)
                msg = f"카카오 프로필 조회에 실패했습니다 ({profile_resp.status_code})."
                with engine.begin() as conn:
                    conn.execute(
                        oauth_states_table.update()
                        .where(oauth_states_table.c.state == clean_state)
                        .values(status="error", error_message=msg)
                    )
                return False, msg

            profile = profile_resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("카카오 OAuth 통신 오류: %s", exc)
        msg = "카카오 인증 서버 통신 중 오류가 발생했습니다."
        with engine.begin() as conn:
            conn.execute(
                oauth_states_table.update()
                .where(oauth_states_table.c.state == clean_state)
                .values(status="error", error_message=msg)
            )
        return False, msg

    kakao_id = str(profile.get("id") or "").strip()
    if not kakao_id:
        return False, "카카오 사용자 ID를 확인하지 못했습니다."

    kakao_account = profile.get("kakao_account") or {}
    account_profile = kakao_account.get("profile") or {}
    props = profile.get("properties") or {}
    nickname = str(
        account_profile.get("nickname") or props.get("nickname") or ""
    ).strip()
    avatar_url = (
        account_profile.get("profile_image_url") or props.get("profile_image") or None
    )
    raw_email = str(kakao_account.get("email") or "").strip().lower() or None

    link_user_id = getattr(state_row, "link_user_id", None)
    clean_avatar = str(avatar_url).strip() if avatar_url else None
    if link_user_id is not None:
        try:
            user = _link_kakao_to_existing_user(
                user_id=int(link_user_id),
                kakao_id=kakao_id,
                nickname=nickname,
                avatar_url=clean_avatar,
            )
        except ValueError as exc:
            msg = str(exc)
            with engine.begin() as conn:
                conn.execute(
                    oauth_states_table.update()
                    .where(oauth_states_table.c.state == clean_state)
                    .values(status="error", error_message=msg)
                )
            return False, msg
        done_msg = f"{user['nickname']}님 계정에 카카오 연동이 완료되었습니다!"
    else:
        user = _upsert_kakao_user(
            kakao_id=kakao_id,
            nickname=nickname,
            email=raw_email,
            avatar_url=clean_avatar,
        )
        done_msg = f"{user['nickname']}님, 카카오 로그인이 완료되었습니다!"

    jwt_token = create_access_token(user_id=user["id"], provider=user["provider"])

    with engine.begin() as conn:
        conn.execute(
            oauth_states_table.update()
            .where(oauth_states_table.c.state == clean_state)
            .values(
                status="completed",
                user_id=user["id"],
                access_token=jwt_token,
                error_message=None,
            )
        )
    return True, done_msg


def get_kakao_login_status(state: str) -> dict[str, Any]:
    clean_state = (state or "").strip()
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            select(oauth_states_table).where(oauth_states_table.c.state == clean_state)
        ).first()
    if row is None:
        return {"state": clean_state, "status": "expired", "error_message": "유효하지 않거나 만료된 로그인 요청입니다."}

    exp_dt = _as_utc(row.expires_at)
    if exp_dt is not None and exp_dt < _now_utc() and row.status == "pending":
        return {"state": clean_state, "status": "expired", "error_message": "로그인 유효 시간이 만료되었습니다."}

    if row.status == "completed" and row.user_id and row.access_token:
        user = get_user_by_id(int(row.user_id))
        return {
            "state": clean_state,
            "status": "completed",
            "access_token": row.access_token,
            "token_type": "bearer",
            "user": user,
        }
    return {
        "state": clean_state,
        "status": str(row.status),
        "error_message": row.error_message,
    }
