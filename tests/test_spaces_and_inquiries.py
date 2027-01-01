from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from configs.settings import settings
from src.api.routes import _build_initial_state
from src.main import app
from src.schemas.query import ChatRequest
from src.services.database import init_db, reset_db_engine
from src.services.vision_service import PosterRulesExtractionResult


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_spaces_inquiries.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setattr(settings, "admin_api_key", "test-admin-secret")
    monkeypatch.setattr(settings, "app_env", "development")
    reset_db_engine()
    init_db()
    with TestClient(app) as client:
        yield client
    reset_db_engine()


def _register_and_headers(client: TestClient, email: str, nickname: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "nickname": nickname},
    )
    assert res.status_code == 201, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _admin_headers() -> dict[str, str]:
    return {"X-Admin-Key": "test-admin-secret"}


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(45, 122, 94)).save(buf, format="PNG")
    return buf.getvalue()


def test_shared_spaces_nearby_qr_and_verification_flows(isolated_client: TestClient):
    manager_headers = _register_and_headers(isolated_client, "cm@fastfive.co.kr", "매니저")
    other_headers = _register_and_headers(isolated_client, "user@example.com", "입주자")

    # 1. Create two coworking spaces (Gangnam & Yeoksam)
    res1 = isolated_client.post(
        "/api/v1/spaces",
        headers=manager_headers,
        json={
            "name": "패스트파이브 강남2호점",
            "space_type": "coworking",
            "address": "서울 강남구 테헤란로 152",
            "province": "서울특별시",
            "district": "강남구",
            "neighborhood": "역삼동",
            "lat": 37.5005,
            "lng": 127.0365,
            "rules": ["음료 얼음은 3층 싱크대에 배출", "종이컵은 일반쓰레기"],
        },
    )
    assert res1.status_code == 201, res1.text
    space1 = res1.json()
    assert space1["verification_status"] == "community"
    assert space1["qr_token"].startswith("sp_")

    res2 = isolated_client.post(
        "/api/v1/spaces",
        headers=manager_headers,
        json={
            "name": "스파크플러스 역삼점",
            "space_type": "coworking",
            "address": "서울 강남구 역삼로 180",
            "province": "서울특별시",
            "district": "강남구",
            "lat": 37.4998,
            "lng": 127.0362,
            "rules": ["배달 용기는 2층 팬트리 전용함"],
        },
    )
    assert res2.status_code == 201
    space2 = res2.json()

    # Non-owner cannot edit space
    forbidden = isolated_client.put(
        f"/api/v1/spaces/{space1['id']}",
        headers=other_headers,
        json={"name": "무단 수정 시도"},
    )
    assert forbidden.status_code == 403

    # QR lookup works even for guest (no auth header)
    qr_res = isolated_client.get(f"/api/v1/spaces/by-qr/{space1['qr_token']}")
    assert qr_res.status_code == 200
    assert qr_res.json()["id"] == space1["id"]

    # 2. Email domain verification: rejects personal webmail, accepts corporate domain
    bad_email = isolated_client.post(
        f"/api/v1/spaces/{space1['id']}/verify/email/request",
        headers=manager_headers,
        json={"email": "someone@gmail.com"},
    )
    assert bad_email.status_code == 400

    ok_email = isolated_client.post(
        f"/api/v1/spaces/{space1['id']}/verify/email/request",
        headers=manager_headers,
        json={"email": "cm@fastfive.co.kr"},
    )
    assert ok_email.status_code == 200
    code = ok_email.json()["dev_code"]
    assert code is not None

    confirm_res = isolated_client.post(
        f"/api/v1/spaces/{space1['id']}/verify/email/confirm",
        headers=manager_headers,
        json={"code": code},
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["verification_status"] == "verified"
    assert confirm_res.json()["verification_method"] == "email_domain"

    # 3. Evidence verification -> Admin approval queue
    ev_res = isolated_client.post(
        f"/api/v1/spaces/{space2['id']}/verify/evidence",
        headers=manager_headers,
        json={"evidence_note": "매니저 명함 및 3층 탕비실 안내문 사진 첨부"},
    )
    assert ev_res.status_code == 200
    assert ev_res.json()["verification_status"] == "pending"

    # Admin without key fails
    assert isolated_client.get("/api/v1/admin/spaces/verifications").status_code == 403

    # Admin lists pending & approves
    q_res = isolated_client.get(
        "/api/v1/admin/spaces/verifications?verification_status=pending",
        headers=_admin_headers(),
    )
    assert q_res.status_code == 200
    assert q_res.json()["pending_count"] == 1
    assert q_res.json()["verified_count"] == 1

    approve_res = isolated_client.post(
        f"/api/v1/admin/spaces/{space2['id']}/verify",
        headers=_admin_headers(),
        json={"approve": True},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["verification_status"] == "verified"

    # 4. Nearby search returns spaces with distances and verified first
    nearby = isolated_client.get(
        "/api/v1/spaces/nearby",
        params={"lat": 37.5000, "lng": 127.0363, "radius_m": 500},
    )
    assert nearby.status_code == 200
    assert nearby.json()["total"] == 2
    assert all(item["distance_m"] is not None for item in nearby.json()["items"])

    # 5. Resident report & manager resolution
    rep_res = isolated_client.post(
        f"/api/v1/spaces/{space1['id']}/reports",
        headers=other_headers,
        json={"message": "3층 탕비실 캔 수거함이 오른쪽으로 이동했어요"},
    )
    assert rep_res.status_code == 201
    report_id = rep_res.json()["id"]

    managed = isolated_client.get("/api/v1/me/managed-spaces", headers=manager_headers)
    assert managed.status_code == 200
    sp1_managed = next(x for x in managed.json()["items"] if x["id"] == space1["id"])
    assert sp1_managed["open_report_count"] == 1

    resolve_res = isolated_client.patch(
        f"/api/v1/spaces/{space1['id']}/reports/{report_id}",
        headers=manager_headers,
        json={"status": "resolved", "manager_note": "규칙에 반영했습니다."},
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "resolved"


def test_poster_rule_extraction_endpoint(isolated_client: TestClient):
    headers = _register_and_headers(isolated_client, "poster@fastfive.co.kr", "포스터매니저")
    fake_result = PosterRulesExtractionResult(
        rules=["음료 얼음은 3층 싱크대에 버려주세요", "종이컵은 일반쓰레기통에 배출하세요"],
        detected_space_name="패스트파이브 강남2호점",
        summary="탕비실 분리수거 안내문에서 2건 추출",
    )
    with patch(
        "src.api.space_inquiry_routes.extract_rules_from_poster_photo",
        new=AsyncMock(return_value=fake_result),
    ):
        res = isolated_client.post(
            "/api/v1/spaces/extract-rules",
            headers=headers,
            files={"image": ("poster.png", _make_png_bytes(), "image/png")},
        )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["rule_count"] == 2
    assert body["detected_space_name"] == "패스트파이브 강남2호점"


def test_user_multi_spaces_live_sync_guest_session_and_settings(isolated_client: TestClient):
    manager_headers = _register_and_headers(isolated_client, "mgr@office.co.kr", "관리자")
    user_headers = _register_and_headers(isolated_client, "worker@example.com", "직장인")
    user_profile = isolated_client.get("/api/v1/auth/me", headers=user_headers).json()

    # Manager registers shared coworking space
    sp = isolated_client.post(
        "/api/v1/spaces",
        headers=manager_headers,
        json={
            "name": "패스트파이브 강남점",
            "province": "서울특별시",
            "district": "강남구",
            "rules": ["얼음은 3층 싱크대"],
        },
    ).json()

    # User adds personal Home space & subscribes to Coworking space as Workplace
    home = isolated_client.post(
        "/api/v1/me/spaces",
        headers=user_headers,
        json={
            "label": "집",
            "custom_space_name": "서초 OO아파트",
            "custom_rules": ["투명페트병은 목요일 배출"],
            "province": "서울특별시",
            "district": "서초구",
            "activate": True,
        },
    ).json()
    assert home["is_active"] is True

    work = isolated_client.post(
        "/api/v1/me/spaces",
        headers=user_headers,
        json={"label": "직장", "space_id": sp["id"], "activate": True},
    ).json()
    assert work["is_active"] is True
    assert work["rules"] == ["얼음은 3층 싱크대"]

    # Manager updates shared space rule -> live propagation to subscribed user & chat state!
    isolated_client.put(
        f"/api/v1/spaces/{sp['id']}",
        headers=manager_headers,
        json={"rules": ["얼음은 3층 싱크대", "배달 용기는 2층 팬트리"]},
    )

    state, region, _, space_name, rules = _build_initial_state(
        ChatRequest(query="배달 용기 어디 버려?"),
        current_user=user_profile,
    )
    assert region == "서울특별시 강남구"
    assert space_name == "패스트파이브 강남점"
    assert "배달 용기는 2층 팬트리" in rules

    # Switch back to Home -> chat state switches to Home rules & Seocho-gu!
    act_home = isolated_client.post(
        f"/api/v1/me/spaces/{home['id']}/activate",
        headers=user_headers,
    )
    assert act_home.status_code == 200
    _, region2, _, space_name2, rules2 = _build_initial_state(
        ChatRequest(query="페트병 언제 버려?"),
        current_user=user_profile,
    )
    assert region2 == "서울특별시 서초구"
    assert space_name2 == "서초 OO아파트"
    assert rules2 == ["투명페트병은 목요일 배출"]

    # Guest session active space subscription
    guest_res = isolated_client.post(
        "/api/v1/sessions/guest-sess-01/active-space",
        json={"space_id": sp["id"]},
    )
    assert guest_res.status_code == 200
    assert guest_res.json()["space_name"] == "패스트파이브 강남점"
    _, g_region, _, g_space, g_rules = _build_initial_state(
        ChatRequest(query="종이컵 어디 버려?", session_id="guest-sess-01"),
        current_user=None,
    )
    assert g_region == "서울특별시 강남구"
    assert g_space == "패스트파이브 강남점"
    assert len(g_rules) == 2

    # User notification & convenience settings
    st_get = isolated_client.get("/api/v1/me/settings", headers=user_headers)
    assert st_get.status_code == 200
    assert st_get.json()["default_language"] == "auto"

    st_put = isolated_client.put(
        "/api/v1/me/settings",
        headers=user_headers,
        json={
            "schedule_notify_time": "19:30",
            "default_language": "en",
            "gps_auto_switch_suggest": False,
        },
    )
    assert st_put.status_code == 200
    assert st_put.json()["schedule_notify_time"] == "19:30"
    assert st_put.json()["default_language"] == "en"
    assert st_put.json()["gps_auto_switch_suggest"] is False


def test_tips_random_and_admin_crud(isolated_client: TestClient):
    # Random tip auto-seeds and supports exclude_ids
    t1 = isolated_client.get("/api/v1/tips/random?space_type=coworking")
    assert t1.status_code == 200
    tip1_id = t1.json()["id"]
    assert tip1_id > 0

    t2 = isolated_client.get(f"/api/v1/tips/random?space_type=coworking&exclude_ids={tip1_id}")
    assert t2.status_code == 200
    assert t2.json()["id"] != tip1_id

    # Admin CRUD (requires X-Admin-Key)
    assert isolated_client.get("/api/v1/admin/tips").status_code == 403

    created = isolated_client.post(
        "/api/v1/admin/tips",
        headers=_admin_headers(),
        json={
            "category": "office",
            "title": "회의실 플라스틱 생수병은 라벨을 떼어주세요",
            "body": "투명페트병 전용 수거함에 라벨 제거 후 압착 배출하면 재활용 품질이 높아집니다.",
            "tag": "회의실",
        },
    )
    assert created.status_code == 201
    new_id = created.json()["id"]

    updated = isolated_client.put(
        f"/api/v1/admin/tips/{new_id}",
        headers=_admin_headers(),
        json={"title": "수정된 회의실 생수병 팁", "is_active": False},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "수정된 회의실 생수병 팁"
    assert updated.json()["is_active"] is False

    deleted = isolated_client.delete(f"/api/v1/admin/tips/{new_id}", headers=_admin_headers())
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_customer_inquiries_user_guest_and_developer_admin(isolated_client: TestClient):
    user_headers = _register_and_headers(isolated_client, "customer@example.com", "고객")

    # Guest inquiry is blocked (members only)
    g_inq = isolated_client.post(
        "/api/v1/inquiries",
        json={
            "category": "bug",
            "title": "지도에서 위치가 조금 밀려요",
            "content": "강남역 부근에서 GPS 눌렀을 때 핀이 50m 정도 어긋납니다.",
            "app_version": "2.0.0",
            "device_info": "Android 15",
        },
    )
    assert g_inq.status_code == 401

    # Logged-in user inquiry (no contact_email stored)
    u_inq = isolated_client.post(
        "/api/v1/inquiries",
        headers=user_headers,
        json={
            "category": "space",
            "title": "우리 공유오피스도 공식 인증 부탁드려요",
            "content": "명함 사진 올렸는데 확인 부탁드립니다.",
        },
    )
    assert u_inq.status_code == 201
    inq_id = u_inq.json()["id"]
    assert u_inq.json()["contact_email"] is None

    # Developer lists all inquiries (protected by X-Admin-Key)
    assert isolated_client.get("/api/v1/admin/inquiries").status_code == 403

    admin_list = isolated_client.get("/api/v1/admin/inquiries", headers=_admin_headers())
    assert admin_list.status_code == 200
    assert admin_list.json()["total"] == 1
    assert admin_list.json()["open_count"] == 1

    # Developer replies to user's inquiry -> auto-resolves & creates in-app notification
    reply = isolated_client.patch(
        f"/api/v1/admin/inquiries/{inq_id}",
        headers=_admin_headers(),
        json={"admin_reply": "확인 완료하여 공식 인증 배지를 발급해 드렸습니다!"},
    )
    assert reply.status_code == 200
    assert reply.json()["status"] == "resolved"
    assert reply.json()["replied_at"] is not None

    my_list = isolated_client.get("/api/v1/me/inquiries", headers=user_headers)
    assert my_list.status_code == 200
    assert my_list.json()["total"] == 1
    assert my_list.json()["resolved_count"] == 1
    assert "공식 인증 배지" in my_list.json()["items"][0]["admin_reply"]

    # In-app notification created automatically for the user
    notif_res = isolated_client.get("/api/v1/me/notifications", headers=user_headers)
    assert notif_res.status_code == 200
    notif_data = notif_res.json()
    assert notif_data["total"] == 1
    assert notif_data["unread_count"] == 1
    notif_id = notif_data["items"][0]["id"]
    assert notif_data["items"][0]["notif_type"] == "inquiry_reply"
    assert notif_data["items"][0]["link_type"] == "inquiry"
    assert notif_data["items"][0]["is_read"] is False

    # Mark single notification read
    read_res = isolated_client.patch(
        f"/api/v1/me/notifications/{notif_id}/read",
        headers=user_headers,
    )
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True

    # Delete notification
    del_res = isolated_client.delete(
        f"/api/v1/me/notifications/{notif_id}",
        headers=user_headers,
    )
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True


def test_nickname_change_and_read_all_notifications(isolated_client: TestClient):
    headers = _register_and_headers(isolated_client, "nick@example.com", "초기닉네임")
    patched = isolated_client.patch(
        "/api/v1/auth/me/preferences",
        headers=headers,
        json={"nickname": "분리수거마스터"},
    )
    assert patched.status_code == 200
    assert patched.json()["nickname"] == "분리수거마스터"

    me = isolated_client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["nickname"] == "분리수거마스터"

    # Verify read-all notifications endpoint
    read_all = isolated_client.post("/api/v1/me/notifications/read-all", headers=headers)
    assert read_all.status_code == 200
    assert read_all.json()["updated_count"] == 0
