"""홈 화면 랜덤 분리수거 팁 조회 및 운영자(Admin) 팁 CRUD 서비스."""

from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, insert, select, update

from src.services.database import get_engine, recycling_tips_table

_DEFAULT_SEED_TIPS: list[dict[str, str]] = [
    {
        "category": "office",
        "title": "영수증·코팅 종이컵은 종이류가 아니라 일반쓰레기예요!",
        "body": "감열지 영수증은 화학 코팅 때문에 재활용이 불가하고, 음료가 묻은 테이크아웃 종이컵도 종량제 봉투에 버려주세요.",
        "tag": "탕비실·사무실",
    },
    {
        "category": "office",
        "title": "테이크아웃 아이스 컵은 얼음을 비우고 헹궈 배출해요",
        "body": "얼음과 남은 음료는 탕비실 싱크대에 버린 뒤, 투명 플라스틱 컵과 뚜껑만 가볍게 헹궈 플라스틱 전용함에 넣어주세요.",
        "tag": "카페·음료",
    },
    {
        "category": "office",
        "title": "종이 빨대·플라스틱 빨대는 모두 일반쓰레기예요",
        "body": "빨대는 크기가 작고 코팅·오염이 있어 선별장에서 재활용되지 않습니다. 컵과 분리해 일반쓰레기통에 버려주세요.",
        "tag": "탕비실·사무실",
    },
    {
        "category": "office",
        "title": "배달 플라스틱 용기는 기름기를 닦아낸 뒤 분리배출해요",
        "body": "국물이나 빨간 양념이 남으면 재활용이 어려워요. 물로 헹궈 깨끗해지는 용기만 플라스틱으로, 얼룩이 심하면 일반쓰레기로 배출하세요.",
        "tag": "배달·점심",
    },
    {
        "category": "office",
        "title": "택배 상자의 테이프와 송장 스티커는 꼭 떼어주세요",
        "body": "비닐 테이프와 코팅 송장이 붙은 채로 버리면 종이 재생 공정에서 이물질이 됩니다. 제거 후 상자를 접어 배출하세요.",
        "tag": "사무실·택배",
    },
    {
        "category": "office",
        "title": "커피 캡슐은 재질에 따라 알루미늄 전용 수거 또는 일반쓰레기",
        "body": "브랜드 전용 수거 프로그램이 없다면 내부 커피 찌꺼기와 복합 재질 때문에 일반쓰레기로 배출하는 것이 안전합니다.",
        "tag": "탕비실·사무실",
    },
    {
        "category": "home",
        "title": "투명 페트병은 라벨을 떼고 찌그러뜨려 뚜껑을 닫아 배출!",
        "body": "생수·음료용 무색 투명 페트병은 일반 플라스틱과 분리해 전용 수거함에 넣으면 고품질 재생 섬유로 다시 태어납니다.",
        "tag": "투명페트병",
    },
    {
        "category": "home",
        "title": "우유팩·두유팩은 일반 종이류와 따로 모아 배출해요",
        "body": "종이팩은 고급 천연 펄프로 만들어져 일반 폐지와 재활용 공정이 다릅니다. 씻어서 펼쳐 말린 뒤 종이팩 전용함에 넣어주세요.",
        "tag": "종이팩",
    },
    {
        "category": "home",
        "title": "고흡수성 수지(젤 타입) 아이스팩은 통째로 일반쓰레기!",
        "body": "물 100% 아이스팩은 물을 버리고 비닐로 배출하지만, 젤 타입은 하수구에 버리면 미세플라스틱 오염을 일으키므로 통째로 종량제 봉투에 버리세요.",
        "tag": "아이스팩",
    },
    {
        "category": "home",
        "title": "깨진 유리컵·도자기는 재활용이 아니라 불연성 폐기물이에요",
        "body": "유리병과 달리 내열유리·거울·도자기는 녹는점이 다릅니다. 신문지로 감싸 안전하게 불연성 전용 마대에 배출해 주세요.",
        "tag": "유리·안전",
    },
    {
        "category": "home",
        "title": "폐건전지와 보조배터리는 꼭 전용 수거함에 넣어주세요",
        "body": "일반쓰레기에 섞이면 압축 과정에서 화재 위험이 큽니다. 주민센터·아파트·지하철역의 폐건전지 전용 수거함을 이용해 주세요.",
        "tag": "화재예방",
    },
    {
        "category": "home",
        "title": "양파껍질·달걀껍데기·닭 뼈는 음식물쓰레기가 아니에요",
        "body": "동물이 먹기 어려운 딱딱한 껍데기·뼈·티백·원두 찌꺼기는 사료화할 수 없으므로 일반쓰레기(종량제 봉투)로 배출하세요.",
        "tag": "음식물",
    },
    {
        "category": "common",
        "title": "치킨 박스 중 기름이 스며든 종이는 일반쓰레기로!",
        "body": "기름이 묻지 않은 윗부분은 종이류로 재활용할 수 있지만, 기름이 배어든 바닥 종이나 속지는 일반쓰레기로 버려야 합니다.",
        "tag": "종이·배달",
    },
    {
        "category": "common",
        "title": "알루미늄 캔은 내용물을 비우고 가볍게 압착해 배출해요",
        "body": "캔 안에 담배꽁초나 이물질을 넣지 말고, 물로 한 번 헹군 뒤 찌그러뜨려 배출하면 수거·운반 효율이 높아집니다.",
        "tag": "캔류",
    },
    {
        "category": "common",
        "title": "비닐류는 'OTHER' 마크가 있어도 깨끗하면 비닐 분리배출!",
        "body": "과자봉지·라면봉지·에어캡(뽁뽁이)은 이물질이 없다면 비닐류로 배출해 주세요. 단, 랩이나 오염된 비닐은 일반쓰레기입니다.",
        "tag": "비닐류",
    },
]


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _format_dt(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "category": str(row.category or "common"),
        "title": str(row.title or ""),
        "body": str(row.body or ""),
        "tag": row.tag,
        "is_active": bool(row.is_active),
        "created_at": _format_dt(row.created_at),
        "updated_at": _format_dt(row.updated_at),
    }


def ensure_default_tips_seeded(database_url: str | None = None) -> None:
    """테이블이 비어 있을 때 기본 분리수거 팁을 자동 시딩합니다."""
    engine = get_engine(database_url)
    with engine.begin() as conn:
        count = conn.execute(select(func.count()).select_from(recycling_tips_table)).scalar_one()
        if count > 0:
            return
        now = _now_utc()
        conn.execute(
            insert(recycling_tips_table),
            [
                {
                    "category": item["category"],
                    "title": item["title"],
                    "body": item["body"],
                    "tag": item.get("tag"),
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                }
                for item in _DEFAULT_SEED_TIPS
            ],
        )


def get_random_tip(
    *,
    space_type: str | None = None,
    exclude_ids: list[int] | None = None,
    database_url: str | None = None,
) -> dict[str, Any]:
    """홈 진입 시 중복 없이 공간 유형 가중치를 반영한 랜덤 팁 1건을 반환합니다."""
    ensure_default_tips_seeded(database_url)
    engine = get_engine(database_url)
    with engine.connect() as conn:
        rows = conn.execute(
            select(recycling_tips_table).where(recycling_tips_table.c.is_active.is_(True))
        ).all()
    if not rows:
        return {
            "id": 0,
            "category": "common",
            "title": "비우고, 헹구고, 분리하고, 섞지 않기!",
            "body": "분리배출의 4가지 핵심 원칙만 지켜도 재활용률이 크게 높아집니다.",
            "tag": "기본원칙",
            "is_active": True,
            "created_at": _format_dt(_now_utc()),
            "updated_at": _format_dt(_now_utc()),
        }

    excluded = set(exclude_ids or [])
    candidates = [r for r in rows if int(r.id) not in excluded]
    if not candidates:
        candidates = list(rows)

    preferred_category: str | None = None
    if space_type in {"coworking", "office", "campus"}:
        preferred_category = "office"
    elif space_type in {"apartment", "home"}:
        preferred_category = "home"

    weights: list[float] = []
    for r in candidates:
        if preferred_category and r.category == preferred_category:
            weights.append(3.0)
        elif r.category == "common":
            weights.append(1.5)
        else:
            weights.append(1.0)

    picked = random.choices(candidates, weights=weights, k=1)[0]
    return _row_to_dict(picked)


def list_tips(
    *,
    category: str | None = None,
    include_inactive: bool = True,
    database_url: str | None = None,
) -> dict[str, Any]:
    ensure_default_tips_seeded(database_url)
    engine = get_engine(database_url)
    stmt = select(recycling_tips_table)
    if category:
        stmt = stmt.where(recycling_tips_table.c.category == category)
    if not include_inactive:
        stmt = stmt.where(recycling_tips_table.c.is_active.is_(True))
    stmt = stmt.order_by(recycling_tips_table.c.id.desc())
    with engine.connect() as conn:
        rows = conn.execute(stmt).all()
    items = [_row_to_dict(r) for r in rows]
    active_count = sum(1 for item in items if item["is_active"])
    return {"total": len(items), "active_count": active_count, "items": items}


def create_tip(
    *,
    category: str,
    title: str,
    body: str,
    tag: str | None = None,
    is_active: bool = True,
    database_url: str | None = None,
) -> dict[str, Any]:
    ensure_default_tips_seeded(database_url)
    engine = get_engine(database_url)
    now = _now_utc()
    with engine.begin() as conn:
        res = conn.execute(
            insert(recycling_tips_table).values(
                category=category,
                title=title.strip(),
                body=body.strip(),
                tag=(tag or "").strip() or None,
                is_active=is_active,
                created_at=now,
                updated_at=now,
            )
        )
        new_id = int(res.inserted_primary_key[0])
        row = conn.execute(
            select(recycling_tips_table).where(recycling_tips_table.c.id == new_id)
        ).first()
    return _row_to_dict(row)


def update_tip(
    tip_id: int,
    *,
    category: str | None = None,
    title: str | None = None,
    body: str | None = None,
    tag: str | None = None,
    is_active: bool | None = None,
    database_url: str | None = None,
) -> dict[str, Any] | None:
    ensure_default_tips_seeded(database_url)
    engine = get_engine(database_url)
    values: dict[str, Any] = {"updated_at": _now_utc()}
    if category is not None:
        values["category"] = category
    if title is not None:
        values["title"] = title.strip()
    if body is not None:
        values["body"] = body.strip()
    if tag is not None:
        values["tag"] = tag.strip() or None
    if is_active is not None:
        values["is_active"] = is_active

    with engine.begin() as conn:
        existing = conn.execute(
            select(recycling_tips_table).where(recycling_tips_table.c.id == tip_id)
        ).first()
        if existing is None:
            return None
        conn.execute(
            update(recycling_tips_table)
            .where(recycling_tips_table.c.id == tip_id)
            .values(**values)
        )
        row = conn.execute(
            select(recycling_tips_table).where(recycling_tips_table.c.id == tip_id)
        ).first()
    return _row_to_dict(row)


def delete_tip(tip_id: int, *, database_url: str | None = None) -> bool:
    ensure_default_tips_seeded(database_url)
    engine = get_engine(database_url)
    with engine.begin() as conn:
        res = conn.execute(
            delete(recycling_tips_table).where(recycling_tips_table.c.id == tip_id)
        )
        return (res.rowcount or 0) > 0
