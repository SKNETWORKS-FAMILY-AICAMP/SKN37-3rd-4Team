"""공유 공간(공유오피스·건물) 규칙, 위치 기반 탐색, 공식 인증, 입주자 제보, 내 공간 멀티 전환 및 알림 설정 서비스."""

from __future__ import annotations

import json
import math
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, insert, select, update

from configs.settings import settings
from src.services.database import (
    get_engine,
    sessions_table,
    space_reports_table,
    spaces_table,
    user_settings_table,
    user_spaces_table,
)

_FREE_WEBMAIL_DOMAINS: set[str] = {
    "gmail.com",
    "googlemail.com",
    "naver.com",
    "daum.net",
    "hanmail.net",
    "kakao.com",
    "nate.com",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "yahoo.com",
    "icloud.com",
    "me.com",
    "proton.me",
    "protonmail.com",
}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


def _parse_json_list(raw: str | None) -> list[str]:
    try:
        loaded = json.loads(raw or "[]")
        if isinstance(loaded, list):
            return [str(x).strip() for x in loaded if str(x).strip()]
    except Exception:
        pass
    return []


def _haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    r = 6_371_000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return int(round(r * c))


def _space_counts(conn: Any, space_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
    if not space_ids:
        return {}, {}
    sub_rows = conn.execute(
        select(user_spaces_table.c.space_id, func.count())
        .where(user_spaces_table.c.space_id.in_(space_ids))
        .group_by(user_spaces_table.c.space_id)
    ).all()
    sub_map = {int(sid): int(cnt) for sid, cnt in sub_rows if sid is not None}

    rep_rows = conn.execute(
        select(space_reports_table.c.space_id, func.count())
        .where(
            space_reports_table.c.space_id.in_(space_ids),
            space_reports_table.c.status == "open",
        )
        .group_by(space_reports_table.c.space_id)
    ).all()
    rep_map = {int(sid): int(cnt) for sid, cnt in rep_rows if sid is not None}
    return sub_map, rep_map


def _space_row_to_dict(
    row: Any,
    *,
    subscriber_count: int = 0,
    open_report_count: int = 0,
    distance_m: int | None = None,
) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "owner_user_id": int(row.owner_user_id),
        "name": str(row.name or ""),
        "space_type": str(row.space_type or "coworking"),
        "address": str(row.address or ""),
        "province": str(row.province or ""),
        "district": str(row.district or ""),
        "neighborhood": row.neighborhood,
        "lat": float(row.lat) if row.lat is not None else None,
        "lng": float(row.lng) if row.lng is not None else None,
        "rules": _parse_json_list(row.rules_json),
        "qr_token": str(row.qr_token or ""),
        "verification_status": str(row.verification_status or "community"),
        "verification_method": str(row.verification_method or "none"),
        "verification_email": row.verification_email,
        "evidence_note": row.evidence_note,
        "rejection_reason": row.rejection_reason,
        "verified_at": _format_dt(row.verified_at) if row.verified_at else None,
        "subscriber_count": subscriber_count,
        "open_report_count": open_report_count,
        "distance_m": distance_m,
        "created_at": _format_dt(row.created_at),
        "updated_at": _format_dt(row.updated_at),
    }


# ==================== SHARED SPACES ====================


def create_space(
    *,
    owner_user_id: int,
    name: str,
    space_type: str = "coworking",
    address: str = "",
    province: str = "",
    district: str = "",
    neighborhood: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    rules: list[str] | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    qr_token = f"sp_{secrets.token_urlsafe(12)}"
    rules_json = json.dumps(rules or [], ensure_ascii=False)
    with engine.begin() as conn:
        res = conn.execute(
            insert(spaces_table).values(
                owner_user_id=owner_user_id,
                name=name.strip(),
                space_type=space_type,
                address=address.strip(),
                province=province.strip(),
                district=district.strip(),
                neighborhood=(neighborhood or "").strip() or None,
                lat=lat,
                lng=lng,
                rules_json=rules_json,
                qr_token=qr_token,
                verification_status="community",
                verification_method="none",
                created_at=now,
                updated_at=now,
            )
        )
        new_id = int(res.inserted_primary_key[0])
        row = conn.execute(select(spaces_table).where(spaces_table.c.id == new_id)).first()
    return _space_row_to_dict(row)


def get_space(space_id: int, *, database_url: str | None = None) -> dict[str, Any] | None:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        row = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if row is None:
            return None
        sub_map, rep_map = _space_counts(conn, [int(row.id)])
    return _space_row_to_dict(
        row,
        subscriber_count=sub_map.get(int(row.id), 0),
        open_report_count=rep_map.get(int(row.id), 0),
    )


def get_space_by_qr(qr_token: str, *, database_url: str | None = None) -> dict[str, Any] | None:
    token = (qr_token or "").strip()
    if not token:
        return None
    engine = get_engine(database_url)
    with engine.connect() as conn:
        row = conn.execute(select(spaces_table).where(spaces_table.c.qr_token == token)).first()
        if row is None:
            return None
        sub_map, rep_map = _space_counts(conn, [int(row.id)])
    return _space_row_to_dict(
        row,
        subscriber_count=sub_map.get(int(row.id), 0),
        open_report_count=rep_map.get(int(row.id), 0),
    )


def update_space(
    space_id: int,
    *,
    owner_user_id: int,
    is_admin: bool = False,
    name: str | None = None,
    space_type: str | None = None,
    address: str | None = None,
    province: str | None = None,
    district: str | None = None,
    neighborhood: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    rules: list[str] | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.begin() as conn:
        existing = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if existing is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        if not is_admin and int(existing.owner_user_id) != int(owner_user_id):
            raise PermissionError("이 공간을 수정할 권한이 없습니다.")

        values: dict[str, Any] = {"updated_at": _now_utc()}
        if name is not None:
            values["name"] = name.strip()
        if space_type is not None:
            values["space_type"] = space_type
        if address is not None:
            values["address"] = address.strip()
        if province is not None:
            values["province"] = province.strip()
        if district is not None:
            values["district"] = district.strip()
        if neighborhood is not None:
            values["neighborhood"] = neighborhood.strip() or None
        if lat is not None:
            values["lat"] = lat
        if lng is not None:
            values["lng"] = lng
        if rules is not None:
            values["rules_json"] = json.dumps(rules, ensure_ascii=False)

        conn.execute(update(spaces_table).where(spaces_table.c.id == space_id).values(**values))
        row = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        sub_map, rep_map = _space_counts(conn, [space_id])
    result = _space_row_to_dict(
        row,
        subscriber_count=sub_map.get(space_id, 0),
        open_report_count=rep_map.get(space_id, 0),
    )
    if rules is not None:
        from src.services.notification_service import notify_space_subscribers

        notify_space_subscribers(
            space_id,
            exclude_user_id=owner_user_id,
            title="구독 중인 공간 규칙이 업데이트됐어요",
            body=f"'{result['name']}'의 분리배출 규칙이 변경되었습니다.",
            database_url=database_url,
        )
    return result


def delete_space(
    space_id: int,
    *,
    owner_user_id: int,
    is_admin: bool = False,
    database_url: str | None = None,
) -> bool:
    engine = get_engine(database_url)
    with engine.begin() as conn:
        existing = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if existing is None:
            return False
        if not is_admin and int(existing.owner_user_id) != int(owner_user_id):
            raise PermissionError("이 공간을 삭제할 권한이 없습니다.")
        conn.execute(delete(space_reports_table).where(space_reports_table.c.space_id == space_id))
        conn.execute(delete(user_spaces_table).where(user_spaces_table.c.space_id == space_id))
        conn.execute(
            update(sessions_table)
            .where(sessions_table.c.active_space_id == space_id)
            .values(active_space_id=None)
        )
        conn.execute(delete(spaces_table).where(spaces_table.c.id == space_id))
    return True


def list_managed_spaces(
    owner_user_id: int,
    *,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        rows = conn.execute(
            select(spaces_table)
            .where(spaces_table.c.owner_user_id == owner_user_id)
            .order_by(spaces_table.c.updated_at.desc(), spaces_table.c.id.desc())
        ).all()
        ids = [int(r.id) for r in rows]
        sub_map, rep_map = _space_counts(conn, ids)
    items = [
        _space_row_to_dict(
            r,
            subscriber_count=sub_map.get(int(r.id), 0),
            open_report_count=rep_map.get(int(r.id), 0),
        )
        for r in rows
    ]
    return {"total": len(items), "items": items}


def search_nearby_spaces(
    *,
    lat: float | None = None,
    lng: float | None = None,
    radius_m: int = 1000,
    query: str = "",
    space_type: str | None = None,
    verified_first: bool = True,
    limit: int = 30,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    q_lower = (query or "").strip().lower()
    stmt = select(spaces_table)
    if space_type:
        stmt = stmt.where(spaces_table.c.space_type == space_type)
    with engine.connect() as conn:
        rows = conn.execute(stmt).all()
        ids = [int(r.id) for r in rows]
        sub_map, rep_map = _space_counts(conn, ids)

    matched: list[tuple[int, int, dict[str, Any]]] = []
    for r in rows:
        if q_lower:
            haystack = " ".join(
                str(x or "") for x in (r.name, r.address, r.province, r.district, r.neighborhood)
            ).lower()
            if q_lower not in haystack:
                continue

        dist: int | None = None
        if lat is not None and lng is not None:
            if r.lat is None or r.lng is None:
                continue
            dist = _haversine_m(lat, lng, float(r.lat), float(r.lng))
            if dist > radius_m:
                continue

        item = _space_row_to_dict(
            r,
            subscriber_count=sub_map.get(int(r.id), 0),
            open_report_count=rep_map.get(int(r.id), 0),
            distance_m=dist,
        )
        verify_rank = 0 if (verified_first and item["verification_status"] == "verified") else 1
        dist_rank = dist if dist is not None else 10**9
        matched.append((verify_rank, dist_rank, item))

    matched.sort(key=lambda t: (t[0], t[1], -t[2]["subscriber_count"], -t[2]["id"]))
    items = [t[2] for t in matched[:limit]]
    return {"total": len(items), "radius_m": radius_m, "items": items}


# ==================== OFFICIAL VERIFICATION ====================


def request_email_verification(
    space_id: int,
    *,
    owner_user_id: int,
    email: str,
    database_url: str | None = None,
) -> dict[str, Any]:
    cleaned_email = email.strip().lower()
    if "@" not in cleaned_email or "." not in cleaned_email.split("@", 1)[-1]:
        raise ValueError("올바른 회사 이메일 형식을 입력해 주세요.")
    domain = cleaned_email.split("@", 1)[-1]
    if domain in _FREE_WEBMAIL_DOMAINS:
        raise ValueError(
            "개인 포털 이메일(gmail, naver 등)은 공식 도메인 인증에 사용할 수 없습니다. "
            "회사 공식 이메일을 입력하거나 현장 증빙 인증을 이용해 주세요."
        )

    engine = get_engine(database_url)
    now = _now_utc()
    expires_at = now + timedelta(minutes=15)
    code = f"{secrets.randbelow(900000) + 100000}"

    with engine.begin() as conn:
        existing = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if existing is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        if int(existing.owner_user_id) != int(owner_user_id):
            raise PermissionError("이 공간의 관리자만 인증을 신청할 수 있습니다.")
        conn.execute(
            update(spaces_table)
            .where(spaces_table.c.id == space_id)
            .values(
                verification_method="email_domain",
                verification_email=cleaned_email,
                verification_code=code,
                verification_code_expires_at=expires_at,
                rejection_reason=None,
                updated_at=now,
            )
        )

    is_prod = settings.app_env.strip().lower() == "production"
    return {
        "space_id": space_id,
        "email": cleaned_email,
        "expires_at": _format_dt(expires_at),
        "message": f"{cleaned_email} 주소로 6자리 인증 코드를 발급했습니다. 15분 내에 입력해 주세요.",
        "dev_code": None if is_prod else code,
    }


def confirm_email_verification(
    space_id: int,
    *,
    owner_user_id: int,
    code: str,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        existing = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if existing is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        if int(existing.owner_user_id) != int(owner_user_id):
            raise PermissionError("이 공간의 관리자만 인증을 완료할 수 있습니다.")
        saved_code = (existing.verification_code or "").strip()
        if not saved_code or saved_code != code.strip():
            raise ValueError("인증 코드가 일치하지 않습니다.")
        expires_at = existing.verification_code_expires_at
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if now > expires_at:
                raise ValueError("인증 코드가 만료되었습니다. 다시 요청해 주세요.")

        conn.execute(
            update(spaces_table)
            .where(spaces_table.c.id == space_id)
            .values(
                verification_status="verified",
                verification_method="email_domain",
                verification_code=None,
                verification_code_expires_at=None,
                rejection_reason=None,
                verified_at=now,
                updated_at=now,
            )
        )
        row = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        sub_map, rep_map = _space_counts(conn, [space_id])
    return _space_row_to_dict(
        row,
        subscriber_count=sub_map.get(space_id, 0),
        open_report_count=rep_map.get(space_id, 0),
    )


def submit_evidence_verification(
    space_id: int,
    *,
    owner_user_id: int,
    evidence_note: str,
    evidence_image_b64: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        existing = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if existing is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        if int(existing.owner_user_id) != int(owner_user_id):
            raise PermissionError("이 공간의 관리자만 인증을 신청할 수 있습니다.")
        conn.execute(
            update(spaces_table)
            .where(spaces_table.c.id == space_id)
            .values(
                verification_status="pending",
                verification_method="evidence",
                evidence_note=evidence_note.strip(),
                evidence_image_b64=(evidence_image_b64 or "").strip() or None,
                rejection_reason=None,
                updated_at=now,
            )
        )
        row = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        sub_map, rep_map = _space_counts(conn, [space_id])
    return _space_row_to_dict(
        row,
        subscriber_count=sub_map.get(space_id, 0),
        open_report_count=rep_map.get(space_id, 0),
    )


def list_admin_space_verifications(
    *,
    status_filter: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        all_rows = conn.execute(
            select(spaces_table).order_by(spaces_table.c.updated_at.desc(), spaces_table.c.id.desc())
        ).all()
        ids = [int(r.id) for r in all_rows]
        sub_map, rep_map = _space_counts(conn, ids)

    pending_count = sum(1 for r in all_rows if r.verification_status == "pending")
    verified_count = sum(1 for r in all_rows if r.verification_status == "verified")
    filtered = [r for r in all_rows if not status_filter or r.verification_status == status_filter]
    items = [
        _space_row_to_dict(
            r,
            subscriber_count=sub_map.get(int(r.id), 0),
            open_report_count=rep_map.get(int(r.id), 0),
        )
        for r in filtered
    ]
    return {
        "total": len(items),
        "pending_count": pending_count,
        "verified_count": verified_count,
        "items": items,
    }


def review_space_verification(
    space_id: int,
    *,
    approve: bool,
    rejection_reason: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        existing = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if existing is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        if approve:
            values = {
                "verification_status": "verified",
                "rejection_reason": None,
                "verified_at": now,
                "updated_at": now,
            }
        else:
            values = {
                "verification_status": "community",
                "rejection_reason": (rejection_reason or "증빙 자료 확인이 필요합니다.").strip(),
                "updated_at": now,
            }
        conn.execute(update(spaces_table).where(spaces_table.c.id == space_id).values(**values))
        row = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        sub_map, rep_map = _space_counts(conn, [space_id])
    result = _space_row_to_dict(
        row,
        subscriber_count=sub_map.get(space_id, 0),
        open_report_count=rep_map.get(space_id, 0),
    )
    from src.services.notification_service import create_notification

    if approve:
        create_notification(
            int(existing.owner_user_id),
            notif_type="space_verified",
            title="공식 인증이 승인되었어요",
            body=f"'{result['name']}'이(가) 공식 인증 공간으로 등록되었습니다.",
            link_type="managed_spaces",
            link_id=space_id,
            respect_setting="manager_notify_enabled",
            database_url=database_url,
        )
    else:
        reason = result.get("rejection_reason") or "증빙 자료 확인이 필요합니다."
        create_notification(
            int(existing.owner_user_id),
            notif_type="space_rejected",
            title="공식 인증 심사 결과 안내",
            body=f"'{result['name']}' 인증이 반려되었습니다. ({reason})",
            link_type="managed_spaces",
            link_id=space_id,
            respect_setting="manager_notify_enabled",
            database_url=database_url,
        )
    return result


# ==================== SPACE REPORTS (입주자 수정 제보) ====================


def _report_row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "space_id": int(row.space_id),
        "reporter_user_id": int(row.reporter_user_id),
        "message": str(row.message or ""),
        "status": str(row.status or "open"),
        "manager_note": row.manager_note,
        "created_at": _format_dt(row.created_at),
        "resolved_at": _format_dt(row.resolved_at) if row.resolved_at else None,
    }


def create_space_report(
    space_id: int,
    *,
    reporter_user_id: int,
    message: str,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        space = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if space is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        res = conn.execute(
            insert(space_reports_table).values(
                space_id=space_id,
                reporter_user_id=reporter_user_id,
                message=message.strip(),
                status="open",
                created_at=now,
            )
        )
        new_id = int(res.inserted_primary_key[0])
        row = conn.execute(
            select(space_reports_table).where(space_reports_table.c.id == new_id)
        ).first()
    result = _report_row_to_dict(row)
    if int(space.owner_user_id) != int(reporter_user_id):
        from src.services.notification_service import create_notification

        preview = message.strip()
        if len(preview) > 80:
            preview = preview[:77] + "..."
        create_notification(
            int(space.owner_user_id),
            notif_type="space_report",
            title="내 관리 공간에 새 제보가 도착했어요",
            body=f"'{space.name}': {preview}",
            link_type="managed_spaces",
            link_id=space_id,
            respect_setting="manager_notify_enabled",
            database_url=database_url,
        )
    return result


def list_space_reports(
    space_id: int,
    *,
    owner_user_id: int,
    is_admin: bool = False,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        space = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if space is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        if not is_admin and int(space.owner_user_id) != int(owner_user_id):
            raise PermissionError("이 공간의 제보 목록을 조회할 권한이 없습니다.")
        rows = conn.execute(
            select(space_reports_table)
            .where(space_reports_table.c.space_id == space_id)
            .order_by(space_reports_table.c.created_at.desc(), space_reports_table.c.id.desc())
        ).all()
    items = [_report_row_to_dict(r) for r in rows]
    return {
        "total": len(items),
        "open_count": sum(1 for x in items if x["status"] == "open"),
        "items": items,
    }


def resolve_space_report(
    space_id: int,
    report_id: int,
    *,
    owner_user_id: int,
    status: str = "resolved",
    manager_note: str | None = None,
    is_admin: bool = False,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        space = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
        if space is None:
            raise KeyError("공간을 찾을 수 없습니다.")
        if not is_admin and int(space.owner_user_id) != int(owner_user_id):
            raise PermissionError("이 공간의 제보를 처리할 권한이 없습니다.")
        rep = conn.execute(
            select(space_reports_table).where(
                space_reports_table.c.id == report_id,
                space_reports_table.c.space_id == space_id,
            )
        ).first()
        if rep is None:
            raise KeyError("제보를 찾을 수 없습니다.")
        conn.execute(
            update(space_reports_table)
            .where(space_reports_table.c.id == report_id)
            .values(
                status=status,
                manager_note=(manager_note or "").strip() or None,
                resolved_at=now,
            )
        )
        row = conn.execute(
            select(space_reports_table).where(space_reports_table.c.id == report_id)
        ).first()
    return _report_row_to_dict(row)


# ==================== USER MULTI-SPACES (집·직장·자주 가는 곳) ====================


def _hydrate_user_space(row: Any, shared_space: Any | None) -> dict[str, Any]:
    if shared_space is not None:
        space_name = str(shared_space.name or "")
        rules = _parse_json_list(shared_space.rules_json)
        verification_status = str(shared_space.verification_status or "community")
        province = shared_space.province or row.province
        district = shared_space.district or row.district
        neighborhood = shared_space.neighborhood or row.neighborhood
        lat = float(shared_space.lat) if shared_space.lat is not None else row.lat
        lng = float(shared_space.lng) if shared_space.lng is not None else row.lng
    else:
        space_name = str(row.custom_space_name or row.label or "")
        rules = _parse_json_list(row.custom_rules_json)
        verification_status = "personal"
        province = row.province
        district = row.district
        neighborhood = row.neighborhood
        lat = float(row.lat) if row.lat is not None else None
        lng = float(row.lng) if row.lng is not None else None

    return {
        "id": int(row.id),
        "user_id": int(row.user_id),
        "label": str(row.label or "직장"),
        "space_id": int(row.space_id) if row.space_id is not None else None,
        "space_name": space_name,
        "rules": rules,
        "verification_status": verification_status,
        "province": province,
        "district": district,
        "neighborhood": neighborhood,
        "lat": lat,
        "lng": lng,
        "is_active": bool(row.is_active),
        "created_at": _format_dt(row.created_at),
        "updated_at": _format_dt(row.updated_at),
    }


def list_user_spaces(user_id: int, *, database_url: str | None = None) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        rows = conn.execute(
            select(user_spaces_table)
            .where(user_spaces_table.c.user_id == user_id)
            .order_by(user_spaces_table.c.is_active.desc(), user_spaces_table.c.updated_at.desc())
        ).all()
        space_ids = [int(r.space_id) for r in rows if r.space_id is not None]
        shared_map: dict[int, Any] = {}
        if space_ids:
            s_rows = conn.execute(
                select(spaces_table).where(spaces_table.c.id.in_(space_ids))
            ).all()
            shared_map = {int(s.id): s for s in s_rows}

    items = [
        _hydrate_user_space(r, shared_map.get(int(r.space_id)) if r.space_id is not None else None)
        for r in rows
    ]
    active_id = next((item["id"] for item in items if item["is_active"]), None)
    return {"total": len(items), "active_user_space_id": active_id, "items": items}


def create_user_space(
    user_id: int,
    *,
    label: str = "직장",
    space_id: int | None = None,
    custom_space_name: str | None = None,
    custom_rules: list[str] | None = None,
    province: str | None = None,
    district: str | None = None,
    neighborhood: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    activate: bool = True,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        shared_space = None
        if space_id is not None:
            shared_space = conn.execute(
                select(spaces_table).where(spaces_table.c.id == space_id)
            ).first()
            if shared_space is None:
                raise KeyError("연결할 공유 공간을 찾을 수 없습니다.")
        elif not (custom_space_name or "").strip():
            raise ValueError("공유 공간(space_id)을 선택하거나 개인 공간명(custom_space_name)을 입력해 주세요.")

        if activate:
            conn.execute(
                update(user_spaces_table)
                .where(user_spaces_table.c.user_id == user_id)
                .values(is_active=False)
            )

        res = conn.execute(
            insert(user_spaces_table).values(
                user_id=user_id,
                label=label.strip() or "직장",
                space_id=space_id,
                custom_space_name=(custom_space_name or "").strip() or None,
                custom_rules_json=json.dumps(custom_rules or [], ensure_ascii=False),
                province=(province or "").strip() or None,
                district=(district or "").strip() or None,
                neighborhood=(neighborhood or "").strip() or None,
                lat=lat,
                lng=lng,
                is_active=activate,
                created_at=now,
                updated_at=now,
            )
        )
        new_id = int(res.inserted_primary_key[0])
        row = conn.execute(
            select(user_spaces_table).where(user_spaces_table.c.id == new_id)
        ).first()
    return _hydrate_user_space(row, shared_space)


def update_user_space(
    user_id: int,
    user_space_id: int,
    *,
    label: str | None = None,
    custom_space_name: str | None = None,
    custom_rules: list[str] | None = None,
    province: str | None = None,
    district: str | None = None,
    neighborhood: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.begin() as conn:
        existing = conn.execute(
            select(user_spaces_table).where(
                user_spaces_table.c.id == user_space_id,
                user_spaces_table.c.user_id == user_id,
            )
        ).first()
        if existing is None:
            raise KeyError("내 공간을 찾을 수 없습니다.")

        values: dict[str, Any] = {"updated_at": _now_utc()}
        if label is not None:
            values["label"] = label.strip() or existing.label
        if existing.space_id is None:
            if custom_space_name is not None:
                values["custom_space_name"] = custom_space_name.strip() or None
            if custom_rules is not None:
                values["custom_rules_json"] = json.dumps(custom_rules, ensure_ascii=False)
            if province is not None:
                values["province"] = province.strip() or None
            if district is not None:
                values["district"] = district.strip() or None
            if neighborhood is not None:
                values["neighborhood"] = neighborhood.strip() or None
            if lat is not None:
                values["lat"] = lat
            if lng is not None:
                values["lng"] = lng

        conn.execute(
            update(user_spaces_table)
            .where(user_spaces_table.c.id == user_space_id)
            .values(**values)
        )
        row = conn.execute(
            select(user_spaces_table).where(user_spaces_table.c.id == user_space_id)
        ).first()
        shared = (
            conn.execute(select(spaces_table).where(spaces_table.c.id == row.space_id)).first()
            if row.space_id is not None
            else None
        )
    return _hydrate_user_space(row, shared)


def activate_user_space(
    user_id: int,
    user_space_id: int,
    *,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        existing = conn.execute(
            select(user_spaces_table).where(
                user_spaces_table.c.id == user_space_id,
                user_spaces_table.c.user_id == user_id,
            )
        ).first()
        if existing is None:
            raise KeyError("내 공간을 찾을 수 없습니다.")
        conn.execute(
            update(user_spaces_table)
            .where(user_spaces_table.c.user_id == user_id)
            .values(is_active=False)
        )
        conn.execute(
            update(user_spaces_table)
            .where(user_spaces_table.c.id == user_space_id)
            .values(is_active=True, updated_at=now)
        )
        row = conn.execute(
            select(user_spaces_table).where(user_spaces_table.c.id == user_space_id)
        ).first()
        shared = (
            conn.execute(select(spaces_table).where(spaces_table.c.id == row.space_id)).first()
            if row.space_id is not None
            else None
        )
    return _hydrate_user_space(row, shared)


def delete_user_space(
    user_id: int,
    user_space_id: int,
    *,
    database_url: str | None = None,
) -> bool:
    engine = get_engine(database_url)
    with engine.begin() as conn:
        res = conn.execute(
            delete(user_spaces_table).where(
                user_spaces_table.c.id == user_space_id,
                user_spaces_table.c.user_id == user_id,
            )
        )
        return (res.rowcount or 0) > 0


def get_active_space_context_for_user(
    user_id: int,
    *,
    database_url: str | None = None,
) -> dict[str, Any] | None:
    """로그인 사용자의 현재 활성 공간(구독 공간이면 최신 규칙 실시간 조회)을 반환합니다."""
    engine = get_engine(database_url)
    with engine.connect() as conn:
        row = conn.execute(
            select(user_spaces_table)
            .where(
                user_spaces_table.c.user_id == user_id,
                user_spaces_table.c.is_active.is_(True),
            )
            .order_by(user_spaces_table.c.updated_at.desc())
            .limit(1)
        ).first()
        if row is None:
            return None
        shared = (
            conn.execute(select(spaces_table).where(spaces_table.c.id == row.space_id)).first()
            if row.space_id is not None
            else None
        )
    return _hydrate_user_space(row, shared)


# ==================== GUEST SESSION ACTIVE SPACE ====================


def set_session_active_space(
    session_id: str,
    *,
    space_id: int | None,
    user_id: int | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    sid = session_id.strip()
    if not sid:
        raise ValueError("session_id가 필요합니다.")
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        shared = None
        if space_id is not None:
            shared = conn.execute(select(spaces_table).where(spaces_table.c.id == space_id)).first()
            if shared is None:
                raise KeyError("연결할 공유 공간을 찾을 수 없습니다.")

        existing = conn.execute(
            select(sessions_table).where(sessions_table.c.session_id == sid)
        ).first()
        if existing is None:
            conn.execute(
                insert(sessions_table).values(
                    session_id=sid,
                    user_id=user_id,
                    active_space_id=space_id,
                    custom_space_name=shared.name if shared is not None else None,
                    custom_rules_json="[]",
                    turns_json="[]",
                    updated_at=now,
                )
            )
        else:
            conn.execute(
                update(sessions_table)
                .where(sessions_table.c.session_id == sid)
                .values(active_space_id=space_id, updated_at=now)
            )

    if shared is None:
        return {
            "session_id": sid,
            "space_id": None,
            "space_name": None,
            "verification_status": None,
            "rules": [],
            "province": None,
            "district": None,
        }
    return {
        "session_id": sid,
        "space_id": int(shared.id),
        "space_name": str(shared.name or ""),
        "verification_status": str(shared.verification_status or "community"),
        "rules": _parse_json_list(shared.rules_json),
        "province": shared.province,
        "district": shared.district,
    }


def get_active_space_context_for_session(
    session_id: str | None,
    *,
    database_url: str | None = None,
) -> dict[str, Any] | None:
    sid = (session_id or "").strip()
    if not sid:
        return None
    engine = get_engine(database_url)
    with engine.connect() as conn:
        sess = conn.execute(
            select(sessions_table).where(sessions_table.c.session_id == sid)
        ).first()
        if sess is None or sess.active_space_id is None:
            return None
        shared = conn.execute(
            select(spaces_table).where(spaces_table.c.id == sess.active_space_id)
        ).first()
        if shared is None:
            return None
    return {
        "space_id": int(shared.id),
        "space_name": str(shared.name or ""),
        "rules": _parse_json_list(shared.rules_json),
        "verification_status": str(shared.verification_status or "community"),
        "province": shared.province,
        "district": shared.district,
    }


# ==================== USER NOTIFICATION & CONVENIENCE SETTINGS ====================


def _settings_row_to_dict(row: Any | None) -> dict[str, Any]:
    if row is None:
        return {
            "schedule_notify_enabled": True,
            "schedule_notify_time": "18:00",
            "schedule_notify_items": ["재활용품", "일반쓰레기"],
            "space_update_notify_enabled": True,
            "gps_auto_switch_suggest": True,
            "manager_notify_enabled": True,
            "default_language": "auto",
            "updated_at": "",
        }
    return {
        "schedule_notify_enabled": bool(row.schedule_notify_enabled),
        "schedule_notify_time": str(row.schedule_notify_time or "18:00"),
        "schedule_notify_items": _parse_json_list(row.schedule_notify_items_json),
        "space_update_notify_enabled": bool(row.space_update_notify_enabled),
        "gps_auto_switch_suggest": bool(row.gps_auto_switch_suggest),
        "manager_notify_enabled": bool(row.manager_notify_enabled),
        "default_language": str(row.default_language or "auto"),
        "updated_at": _format_dt(row.updated_at),
    }


def get_user_settings(user_id: int, *, database_url: str | None = None) -> dict[str, Any]:
    engine = get_engine(database_url)
    with engine.connect() as conn:
        row = conn.execute(
            select(user_settings_table).where(user_settings_table.c.user_id == user_id)
        ).first()
    return _settings_row_to_dict(row)


def update_user_settings(
    user_id: int,
    *,
    schedule_notify_enabled: bool | None = None,
    schedule_notify_time: str | None = None,
    schedule_notify_items: list[str] | None = None,
    space_update_notify_enabled: bool | None = None,
    gps_auto_switch_suggest: bool | None = None,
    manager_notify_enabled: bool | None = None,
    default_language: str | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        existing = conn.execute(
            select(user_settings_table).where(user_settings_table.c.user_id == user_id)
        ).first()
        current = _settings_row_to_dict(existing)
        merged = {
            "schedule_notify_enabled": (
                schedule_notify_enabled
                if schedule_notify_enabled is not None
                else current["schedule_notify_enabled"]
            ),
            "schedule_notify_time": (
                schedule_notify_time
                if schedule_notify_time is not None
                else current["schedule_notify_time"]
            ),
            "schedule_notify_items_json": json.dumps(
                schedule_notify_items
                if schedule_notify_items is not None
                else current["schedule_notify_items"],
                ensure_ascii=False,
            ),
            "space_update_notify_enabled": (
                space_update_notify_enabled
                if space_update_notify_enabled is not None
                else current["space_update_notify_enabled"]
            ),
            "gps_auto_switch_suggest": (
                gps_auto_switch_suggest
                if gps_auto_switch_suggest is not None
                else current["gps_auto_switch_suggest"]
            ),
            "manager_notify_enabled": (
                manager_notify_enabled
                if manager_notify_enabled is not None
                else current["manager_notify_enabled"]
            ),
            "default_language": (
                default_language
                if default_language is not None
                else current["default_language"]
            ),
            "updated_at": now,
        }
        if existing is None:
            conn.execute(insert(user_settings_table).values(user_id=user_id, **merged))
        else:
            conn.execute(
                update(user_settings_table)
                .where(user_settings_table.c.user_id == user_id)
                .values(**merged)
            )
        row = conn.execute(
            select(user_settings_table).where(user_settings_table.c.user_id == user_id)
        ).first()
    return _settings_row_to_dict(row)
