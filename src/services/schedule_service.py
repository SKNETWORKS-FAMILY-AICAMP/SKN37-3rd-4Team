"""지자체 정기 배출 일정 조회 및 읍·면·동 매칭 백엔드 서비스."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCHEDULE_PATH = PROJECT_ROOT / "data" / "raw" / "external" / "생활쓰레기배출정보.csv"
WEEKDAYS = "월화수목금토일"
KINDS = {"재활용품": "재활용품", "음식물쓰레기": "음식물쓰레기", "생활쓰레기": "일반쓰레기"}
SEOUL = ZoneInfo("Asia/Seoul")
SCHEDULE_SOURCE = "전국 생활쓰레기 배출정보 표준데이터"
SCHEDULE_QUERY_RE = re.compile(
    r"배출\s*(?:요일|시간|일정)|(?:언제|몇\s*시).*(?:내놓|배출|버려)|오늘.*(?:내놓|배출|버려)"
)


def extract_areas(text: str) -> list[str]:
    """관리구역 설명 문자열에서 읍·면·동 행정명만 추출합니다."""
    cleaned = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", "", text or "")
    pieces = re.split(r"[+,/;·\n]", cleaned)
    return list(
        dict.fromkeys(
            part.strip()
            for part in pieces
            if re.fullmatch(r"[가-힣][가-힣0-9.·-]{0,19}[읍면동]", part.strip())
            and part.strip() not in {"일부동", "전체동", "행정동", "법정동", "주말동"}
        )
    )


@lru_cache(maxsize=4)
def _load_schedule_cached(path: Path, revision: int) -> pd.DataFrame:
    frame = pd.read_csv(path, encoding="utf-8-sig", dtype=str).fillna("")
    for key in ("시도명", "시군구명"):
        frame[key] = frame[key].str.strip()
    frame = frame.loc[frame["시도명"].ne("") & frame["시군구명"].ne("")].copy()
    areas = [
        extract_areas(target) or extract_areas(zone) or [""]
        for target, zone in zip(frame["관리구역대상지역명"], frame["관리구역명"])
    ]
    frame["동"] = areas
    return frame.explode("동").reset_index(drop=True)


def load_schedule(path: Path = SCHEDULE_PATH) -> pd.DataFrame:
    return _load_schedule_cached(path, path.stat().st_mtime_ns)


def region_rows(schedule: pd.DataFrame, region: dict[str, str]) -> pd.DataFrame:
    rows = schedule.loc[
        schedule["시도명"].eq(region.get("province", ""))
        & schedule["시군구명"].eq(region.get("district", ""))
    ]
    if neighborhood := region.get("neighborhood"):
        return rows.loc[rows["동"].eq(neighborhood)]
    return rows


def list_neighborhoods(
    province: str,
    district: str,
    schedule: pd.DataFrame | None = None,
) -> list[str]:
    frame = schedule if schedule is not None else load_schedule()
    rows = region_rows(frame, {"province": province.strip(), "district": district.strip()})
    return sorted({str(area).strip() for area in rows["동"] if str(area).strip()})


def days_of_week(text: str) -> set[int]:
    if not re.fullmatch(
        r"[월화수목금토일](?:요일)?(?:[+,\s]+[월화수목금토일](?:요일)?)*",
        text.strip(),
    ):
        return set()
    return {WEEKDAYS.index(day) for day in re.findall(r"([월화수목금토일])(?:요일)?", text)}


def parse_minutes(text: str) -> int | None:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text.strip())
    if not match:
        return None
    hour, minute = map(int, match.groups())
    if hour == 24 and minute == 0:
        return 1440
    return hour * 60 + minute if hour < 24 and minute < 60 else None


def format_minutes(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def next_window(
    days: set[int], start: int, end: int, now: datetime
) -> tuple[datetime, datetime]:
    overnight = end < start
    for offset in range(-1 if overnight else 0, 8):
        day = now.date() + timedelta(days=offset)
        if day.weekday() not in days:
            continue
        midnight = datetime.combine(day, datetime.min.time(), tzinfo=now.tzinfo)
        opens = midnight + timedelta(minutes=start)
        closes = midnight + timedelta(minutes=end + (1440 if overnight else 0))
        if now < closes:
            return opens, closes
    raise ValueError("유효한 배출 시간대를 찾을 수 없습니다.")


def kind_schedule(
    rows: pd.DataFrame, prefix: str, now: datetime
) -> dict[str, Any] | None:
    columns = [f"{prefix}배출{field}" for field in ("요일", "시작시각", "종료시각")]
    rules = set()
    for raw_days, raw_start, raw_end in rows[columns].itertuples(index=False, name=None):
        days = days_of_week(raw_days)
        start, end = parse_minutes(raw_start), parse_minutes(raw_end)
        if not days or start is None or end is None or start == 1440 or start == end:
            return None
        rules.add((tuple(sorted(days)), start, end))
    if len(rules) != 1:
        return None
    days, start, end = rules.pop()
    opens, closes = next_window(set(days), start, end, now)
    today = opens.date() == now.date() or opens <= now < closes
    ended_next_day = "익일 " if end < start else ""
    return {
        "days": "·".join(WEEKDAYS[day] for day in days),
        "time": f"{format_minutes(start)}–{ended_next_day}{format_minutes(end)}",
        "next": (
            f"{opens:%m/%d} ({WEEKDAYS[opens.weekday()]})"
            + (" · 배출 중" if opens <= now < closes else "")
        ),
        "date": opens.date(),
        "today": today,
        "active_now": opens <= now < closes,
    }


def non_collection_days(rows: pd.DataFrame) -> list[str]:
    return sorted(
        {value.strip() for value in rows["미수거일"] if value.strip() not in {"", "없음", "-"}}
    )


def department_contacts(rows: pd.DataFrame) -> list[str]:
    return sorted(
        {
            f"{department} {phone}".strip()
            for department, phone in rows[["관리부서명", "관리부서전화번호"]].itertuples(
                index=False, name=None
            )
            if re.fullmatch(r"[0-9()+\- ]+", phone)
        }
    )


def is_schedule_query(question: str) -> bool:
    return bool(SCHEDULE_QUERY_RE.search(question or ""))


def parse_region_text(
    region_text: str | None, schedule: pd.DataFrame | None = None
) -> tuple[str, str, str]:
    """'시도 시군구 [읍면동]' 문자열을 (province, district, neighborhood)로 분해합니다."""
    cleaned = (region_text or "").strip()
    if not cleaned or cleaned in {"전국", "공통"}:
        return "", "", ""
    parts = cleaned.split()
    if len(parts) == 1:
        matched = match_region_from_text(cleaned, {}, schedule or load_schedule())
        return (
            matched.get("province", ""),
            matched.get("district", ""),
            matched.get("neighborhood", ""),
        )
    province = parts[0]
    district = parts[1]
    neighborhood = parts[2] if len(parts) >= 3 else ""
    return province, district, neighborhood


def match_region_from_text(
    question: str,
    selected: dict[str, str] | None = None,
    schedule: pd.DataFrame | None = None,
    extra_regions: pd.DataFrame | None = None,
) -> dict[str, str]:
    selected_dict = dict(selected or {})
    frame = schedule if schedule is not None else load_schedule()
    districts = frame[["시도명", "시군구명"]].drop_duplicates()
    if extra_regions is not None:
        districts = pd.concat([districts, extra_regions]).drop_duplicates()

    candidates = [
        (province, district)
        for province, district in districts.itertuples(index=False, name=None)
        if district in question and len(district) >= 2
    ]
    if candidates:
        max_len = max(len(district) for _, district in candidates)
        candidates = [
            (province, district)
            for province, district in candidates
            if len(district) == max_len
        ]
        if len(candidates) > 1:
            stated = [
                (province, district)
                for province, district in candidates
                if province[:2] in question
            ]
            candidates = stated or [
                (province, district)
                for province, district in candidates
                if province == selected_dict.get("province")
            ]
        if len(candidates) != 1:
            return {}
        province, district = candidates[0]
        region: dict[str, str] = {"province": province, "district": district}
        rows = region_rows(frame, region)
        areas = [area for area in rows["동"].unique() if area and area in question]
        if areas:
            region["neighborhood"] = max(areas, key=len)
        elif (
            province == selected_dict.get("province")
            and district == selected_dict.get("district")
        ):
            region["neighborhood"] = selected_dict.get("neighborhood", "")
        return region

    if selected_dict.get("district") and not selected_dict.get("neighborhood"):
        rows = region_rows(frame, selected_dict)
        areas = [area for area in rows["동"].unique() if area and area in question]
        if areas:
            return {**selected_dict, "neighborhood": max(areas, key=len)}
    return selected_dict


def get_region_schedule(
    province: str = "",
    district: str = "",
    neighborhood: str = "",
    region: str | None = None,
    now: datetime | None = None,
    schedule: pd.DataFrame | None = None,
) -> dict[str, Any]:
    frame = schedule if schedule is not None else load_schedule()
    prov, dist, neigh = province.strip(), district.strip(), neighborhood.strip()
    if region and (not prov or not dist):
        parsed_prov, parsed_dist, parsed_neigh = parse_region_text(region, frame)
        prov = prov or parsed_prov
        dist = dist or parsed_dist
        neigh = neigh or parsed_neigh

    current = now or datetime.now(SEOUL)
    rows = region_rows(
        frame, {"province": prov, "district": dist, "neighborhood": neigh}
    )
    region_label = " ".join(part for part in (prov, dist, neigh) if part)
    categories: list[dict[str, Any]] = []
    any_known = False
    for prefix, label in KINDS.items():
        info = kind_schedule(rows, prefix, current) if not rows.empty else None
        if info is not None:
            any_known = True
            categories.append(
                {
                    "prefix": prefix,
                    "label": label,
                    "days": info["days"],
                    "time": info["time"],
                    "next": info["next"],
                    "next_date": info["date"].isoformat(),
                    "today": info["today"],
                    "active_now": info["active_now"],
                    "known": True,
                }
            )
        else:
            categories.append(
                {
                    "prefix": prefix,
                    "label": label,
                    "days": None,
                    "time": None,
                    "next": None,
                    "next_date": None,
                    "today": False,
                    "active_now": False,
                    "known": False,
                }
            )

    has_neighborhoods = (
        not rows.empty and not neigh and any(bool(str(v).strip()) for v in rows["동"])
    )
    return {
        "province": prov,
        "district": dist,
        "neighborhood": neigh,
        "region": region_label,
        "date_label": f"{current.month}월 {current.day}일({WEEKDAYS[current.weekday()]})",
        "any_known": any_known,
        "needs_neighborhood": not any_known and has_neighborhoods,
        "categories": categories,
        "non_collection_days": non_collection_days(rows) if not rows.empty else [],
        "departments": department_contacts(rows) if not rows.empty else [],
        "source": SCHEDULE_SOURCE,
    }
