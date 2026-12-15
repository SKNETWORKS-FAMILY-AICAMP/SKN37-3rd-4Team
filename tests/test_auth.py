from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from configs.settings import settings
from src.main import app
from src.services.database import init_db
from src.services.session_store import record_session_turn
from src.schemas.response import FinalAnswer


def test_local_register_login_preferences_and_session_isolation() -> None:
    init_db()
    client = TestClient(app)
    email_a = f"user_a_{uuid.uuid4().hex[:8]}@example.com"
    email_b = f"user_b_{uuid.uuid4().hex[:8]}@example.com"

    reg_a = client.post(
        "/api/v1/auth/register",
        json={"email": email_a, "password": "password123", "nickname": "재현"},
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    assert reg_a.json()["user"]["nickname"] == "재현"

    # 중복 이메일 가입 차단
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": email_a, "password": "password123", "nickname": "중복"},
    )
    assert dup.status_code == 409

    # 잘못된 비밀번호 로그인 차단
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": email_a, "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # 로그인 성공 및 /auth/me 확인
    login_a = client.post(
        "/api/v1/auth/login",
        json={"email": email_a, "password": "password123"},
    )
    assert login_a.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    headers_a = {"Authorization": f"Bearer {token_a}"}
    me_a = client.get("/api/v1/auth/me", headers=headers_a)
    assert me_a.status_code == 200
    assert me_a.json()["email"] == email_a

    # 사용자 동네 + 공간 커스텀 규칙 계정 동기화
    pref_resp = client.patch(
        "/api/v1/auth/me/preferences",
        headers=headers_a,
        json={
            "province": "서울특별시",
            "district": "서초구",
            "neighborhood": "서초동",
            "custom_space_name": "서초아파트 101동",
            "custom_rules": ["투명페트병은 수요일만 배출"],
        },
    )
    assert pref_resp.status_code == 200
    assert pref_resp.json()["district"] == "서초구"
    assert pref_resp.json()["custom_rules"] == ["투명페트병은 수요일만 배출"]

    # 새 세션에서 계정 레벨 커스텀 규칙 자동 상속 확인
    fresh_sid = f"fresh-{uuid.uuid4().hex[:8]}"
    rules_resp = client.get(f"/api/v1/sessions/{fresh_sid}/custom-rules", headers=headers_a)
    assert rules_resp.status_code == 200
    assert rules_resp.json()["space_name"] == "서초아파트 101동"
    assert rules_resp.json()["rules"] == ["투명페트병은 수요일만 배출"]

    # 게스트 세션 귀속 및 사용자 B 접근 차단
    guest_sid = f"guest-{uuid.uuid4().hex[:8]}"
    record_session_turn(
        guest_sid,
        "페트병 버리는 법",
        "서울특별시 서초구",
        "가정",
        FinalAnswer(
            item="페트병",
            disposal_category="플라스틱류",
            steps=["라벨 제거"],
            warnings=[],
            citations=[],
            is_fallback=False,
        ),
    )
    claim_resp = client.post(
        "/api/v1/auth/sessions/claim",
        headers=headers_a,
        json={"session_ids": [guest_sid]},
    )
    assert claim_resp.status_code == 200
    assert claim_resp.json()["claimed_count"] == 1

    sessions_a = client.get("/api/v1/sessions", headers=headers_a)
    assert any(item["session_id"] == guest_sid for item in sessions_a.json()["items"])

    reg_b = client.post(
        "/api/v1/auth/register",
        json={"email": email_b, "password": "password123", "nickname": "유저B"},
    )
    headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}
    assert client.get(f"/api/v1/sessions/{guest_sid}", headers=headers_b).status_code == 403
    sessions_b = client.get("/api/v1/sessions", headers=headers_b)
    assert all(item["session_id"] != guest_sid for item in sessions_b.json()["items"])


def test_kakao_oauth_start_callback_and_polling(monkeypatch) -> None:
    import src.services.auth_service as auth_svc

    init_db()
    monkeypatch.setattr(settings, "kakao_rest_api_key", "dummy-kakao-rest-key")
    monkeypatch.setattr(settings, "kakao_client_secret", "")

    class FakeResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        @property
        def is_success(self) -> bool:
            return 200 <= self.status_code < 300

        def json(self) -> dict:
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, url: str, **kwargs):
            assert "kauth.kakao.com/oauth/token" in url
            return FakeResp(200, {"access_token": "kakao-access-token"})

        async def get(self, url: str, **kwargs):
            assert "kapi.kakao.com/v2/user/me" in url
            return FakeResp(
                200,
                {
                    "id": 99887766,
                    "kakao_account": {
                        "email": "kakao_user@example.com",
                        "profile": {"nickname": "환경지킴이"},
                    },
                },
            )

    monkeypatch.setattr(auth_svc.httpx, "AsyncClient", FakeAsyncClient)

    client = TestClient(app)
    start_resp = client.post("/api/v1/auth/kakao/start")
    assert start_resp.status_code == 200
    state = start_resp.json()["state"]
    assert "kauth.kakao.com/oauth/authorize" in start_resp.json()["authorize_url"]

    # 콜백 이전 상태는 pending
    pending_resp = client.get(f"/api/v1/auth/kakao/status/{state}")
    assert pending_resp.status_code == 200
    assert pending_resp.json()["status"] == "pending"

    # 카카오 콜백 실행
    cb_resp = client.get(
        "/api/v1/auth/kakao/callback",
        params={"state": state, "code": "fake-auth-code"},
    )
    assert cb_resp.status_code == 200
    assert "카카오 로그인 완료" in cb_resp.text
    assert "환경지킴이" in cb_resp.text

    # 앱 폴링 시 completed + JWT + 유저 프로필 반환
    done_resp = client.get(f"/api/v1/auth/kakao/status/{state}")
    assert done_resp.status_code == 200
    done_body = done_resp.json()
    assert done_body["status"] == "completed"
    assert done_body["access_token"]
    assert done_body["user"]["provider"] == "kakao"
    assert done_body["user"]["nickname"] == "환경지킴이"

    # 발급된 JWT로 /auth/me 호출 가능 확인
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {done_body['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["nickname"] == "환경지킴이"
