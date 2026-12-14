"""주변 특수 폐기물 처리장소(헌옷·폐건전지·폐의약품 등) 하이브리드 조회 및 적재 서비스."""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from sqlalchemy import and_, delete, select

from configs.settings import settings
from src.services.database import collection_points_table, get_engine

logger = logging.getLogger("recycling-rag-agent.collection_points")

COLLECTION_CATEGORIES: tuple[str, ...] = (
    "의류수거함",
    "폐건전지",
    "폐의약품",
    "폐형광등",
    "소형가전",
    "종이팩",
)

_CATEGORY_SYNONYMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("의류수거함", ("헌옷", "헌 옷", "의류수거함", "의류 수거함", "의류함", "헌옷수거함", "중고의류")),
    ("폐의약품", ("폐의약품", "의약품", "폐약", "남은약", "남은 약", "알약", "시럽약", "약국수거", "물약")),
    (
        "폐건전지",
        (
            "폐건전지",
            "폐전지",
            "건전지",
            "보조배터리",
            "배터리",
            "리튬배터리",
            "단추형전지",
            "알카라인전지",
            "망간전지",
            "리튬전지",
            "니켈-카드뮴전지",
            "니켈카드뮴",
        ),
    ),
    ("폐형광등", ("폐형광등", "형광등", "형광램프", "폐전구", "전구", "led등", "폐led", "led조명", "led")),
    ("소형가전", ("소형가전", "폐가전", "소형 폐가전", "전자제품", "충전기", "가전수거")),
    ("종이팩", ("종이팩", "우유팩", "멸균팩", "두유팩")),
)

_COLLECTION_TARGET_RE = re.compile(
    r"헌\s*옷|의류\s*수거함|의류함|폐건전지|건전지\s*수거|보조배터리\s*수거|"
    r"폐의약품|의약품\s*수거|폐형광등|형광등\s*수거|소형\s*(?:폐)?가전\s*수거|"
    r"종이팩\s*수거|처리\s*장소|수거\s*장소|수거함",
    re.IGNORECASE,
)
_LOCATION_INTENT_RE = re.compile(
    r"주변|근처|가까운|내\s*위치|위치|지도|어디에\s*있|어디\s*있|어디서\s*(?:버려|내|찾)|찾아|수거\s*장소|처리\s*장소",
    re.IGNORECASE,
)

_OFFICIAL_CATEGORY_GUIDANCE: dict[str, str] = {
    "의류수거함": "의류수거함은 아파트·공동주택 단지 분리배출장 또는 지자체 지정 도로변 수거함을 이용하며, 솜이불·베개·신발(짝 없는 것)·오염된 옷은 넣지 마세요.",
    "폐건전지": "폐건전지는 가까운 주민센터·행정복지센터·공동주택 전용수거함에 단자를 테이프로 절연해 배출하세요 (일부 지자체는 종량제봉투·휴지 교환 운영).",
    "폐의약품": "폐의약품(알약·가루약·시럽)은 일반쓰레기나 하수구에 버리지 말고 가까운 약국·보건소·주민센터 전용수거함에 배출하세요.",
    "폐형광등": "폐형광등은 깨지지 않게 원형 상태로 주민센터·공동주택 폐형광등 수거함에 배출하고, 파손 시 신문지 등으로 감싸 불연성·종량제 기준을 확인하세요.",
    "소형가전": "소형 폐가전은 주민센터·단지 수거함을 이용하거나, 5개 이상(또는 대형폐가전 1개 이상) 시 e순환거버넌스(1599-0903) 무상 방문수거를 신청할 수 있습니다.",
    "종이팩": "우유팩·멸균팩은 물로 헹궈 말린 뒤 일반 종이류가 아닌 주민센터·공동주택 종이팩 전용수거함으로 분리 배출하세요.",
}

_KAKAO_SEARCH_QUERIES: dict[str, tuple[tuple[str, str], ...]] = {
    "폐의약품": (
        ("약국", "약국 내 폐의약품 수거함 비치 여부를 확인하세요."),
        ("보건소", "관할 보건소 폐의약품 수거 거점입니다."),
    ),
    "폐건전지": (("주민센터", "주민센터(행정복지센터) 폐건전지·폐형광등 전용수거함 거점입니다."),),
    "폐형광등": (("주민센터", "주민센터(행정복지센터) 폐형광등·폐건전지 전용수거함 거점입니다."),),
    "종이팩": (("주민센터", "주민센터 종이팩 수거·교환 거점 여부를 확인하세요."),),
    "의류수거함": (
        ("의류수거함", "지도 등록 의류수거함 위치입니다."),
        ("아름다운가게", "상태가 양호한 의류 기부·재사용 매장입니다."),
    ),
    "소형가전": (
        ("주민센터", "주민센터 소형 폐가전 수거함 거점입니다."),
        ("재활용센터", "지자체 재활용센터 수거 안내를 확인하세요."),
    ),
}

_CSV_COL_CANDIDATES: dict[str, tuple[str, ...]] = {
    "category": ("분류", "카테고리", "수거함유형", "수거품목명", "품목", "유형", "category", "type"),
    "name": (
        "설치장소명",
        "설치장소",
        "시설명",
        "장소명",
        "수거함명",
        "상호명",
        "약국명",
        "기관명",
        "관리구역명",
        "수거함위치",
        "name",
    ),
    "address": (
        "소재지도로명주소",
        "도로명주소",
        "주소",
        "소재지",
        "상세주소",
        "address",
    ),
    "jibun_address": ("소재지지번주소", "지번주소"),
    "sido": ("시도명", "시도", "sido", "province"),
    "sigungu": ("시군구명", "시군구", "자치구", "구군", "sigungu", "district"),
    "dong": ("읍면동명", "읍면동", "행정동", "법정동", "동명", "동", "dong", "neighborhood"),
    "lat": ("위도", "wgs84위도", "y좌표", "lat", "latitude"),
    "lng": ("경도", "wgs84경도", "x좌표", "lng", "lon", "longitude"),
    "operating_hours": ("운영시간", "이용시간", "개방시간", "operating_hours", "hours"),
    "phone": ("전화번호", "연락처", "관리기관전화번호", "대표전화", "phone", "tel"),
    "external_id": ("관리번호", "수거함번호", "id", "external_id", "연번"),
    "provider_code": ("제공기관코드",),
    "note": ("상세위치", "세부위치내용", "세부위치", "설치위치설명", "비고", "안내", "메모", "note"),
}


def normalize_collection_category(raw: str | None) -> str | None:
    text = re.sub(r"\s+", "", (raw or "").strip()).casefold()
    if not text or text in {"전체", "all"}:
        return None
    for canonical, aliases in _CATEGORY_SYNONYMS:
        if text == canonical.casefold():
            return canonical
        for alias in aliases:
            if re.sub(r"\s+", "", alias).casefold() in text:
                return canonical
    return (raw or "").strip() or None


def detect_collection_category(query: str) -> str | None:
    q = (query or "").strip()
    if not q:
        return None
    for canonical, aliases in _CATEGORY_SYNONYMS:
        if canonical in q:
            return canonical
        if any(alias in q or alias.replace(" ", "") in q for alias in aliases):
            return canonical
    return None


def is_collection_location_query(query: str) -> bool:
    q = (query or "").strip()
    if not q:
        return False
    return bool(_COLLECTION_TARGET_RE.search(q) and _LOCATION_INTENT_RE.search(q))


def haversine_distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    radius_m = 6_371_000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return int(round(2 * radius_m * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))))


def build_map_search_url(query_text: str) -> str:
    return f"https://map.kakao.com/link/search/{quote((query_text or '재활용 수거함').strip())}"


def _parse_float_coord(raw: Any, *, min_val: float, max_val: float) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none", "null", "-"}:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if math.isnan(value) or not (min_val <= value <= max_val):
        return None
    return value


def _split_korean_address(address: str) -> tuple[str, str, str]:
    tokens = [tok.strip() for tok in (address or "").split() if tok.strip()]
    if not tokens:
        return "", "", ""
    sido = ""
    sigungu = ""
    dong = ""
    idx = 0
    if re.search(r"(?:특별시|광역시|특별자치시|특별자치도|도|서울|부산|대구|인천|광주|대전|울산|세종)$", tokens[0]):
        sido = tokens[0]
        idx = 1
    if idx < len(tokens) and re.search(r"(?:시|군|구)$", tokens[idx]):
        sigungu = tokens[idx]
        idx += 1
        if idx < len(tokens) and re.search(r"구$", tokens[idx]):
            sigungu = f"{sigungu} {tokens[idx]}"
            idx += 1
    if idx < len(tokens) and re.search(r"(?:읍|면|동|가|로)$", tokens[idx]):
        dong = tokens[idx]
    return sido, sigungu, dong


def _normalize_sido_token(sido: str) -> str:
    cleaned = (sido or "").strip()
    mapping = {
        "서울": "서울특별시",
        "서울시": "서울특별시",
        "부산": "부산광역시",
        "부산시": "부산광역시",
        "대구": "대구광역시",
        "대구시": "대구광역시",
        "인천": "인천광역시",
        "인천시": "인천광역시",
        "광주": "광주광역시",
        "광주시": "광주광역시",
        "대전": "대전광역시",
        "대전시": "대전광역시",
        "울산": "울산광역시",
        "울산시": "울산광역시",
        "세종": "세종특별자치시",
        "세종시": "세종특별자치시",
        "경기": "경기도",
        "강원": "강원특별자치도",
        "충북": "충청북도",
        "충남": "충청남도",
        "전북": "전북특별자치도",
        "전남": "전라남도",
        "경북": "경상북도",
        "경남": "경상남도",
        "제주": "제주특별자치도",
    }
    return mapping.get(cleaned, cleaned)


def _row_to_item(row: Any, distance_m: int | None = None) -> dict[str, Any]:
    lat = row.lat
    lng = row.lng
    search_hint = f"{row.name} {row.address}".strip() or row.category
    return {
        "id": row.id,
        "category": row.category,
        "name": row.name,
        "address": row.address,
        "sido": row.sido,
        "sigungu": row.sigungu,
        "dong": row.dong,
        "lat": lat,
        "lng": lng,
        "distance_m": distance_m,
        "operating_hours": row.operating_hours,
        "phone": row.phone,
        "source": row.source,
        "note": row.note,
        "map_url": (
            f"https://map.kakao.com/link/map/{quote(row.name)},{lat},{lng}"
            if lat is not None and lng is not None
            else build_map_search_url(search_hint)
        ),
    }


def upsert_collection_point(
    *,
    category: str,
    name: str,
    address: str = "",
    sido: str = "",
    sigungu: str = "",
    dong: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    operating_hours: str | None = None,
    phone: str | None = None,
    source: str = "manual",
    external_id: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    engine = get_engine()
    norm_cat = normalize_collection_category(category) or "기타"
    clean_name = name.strip()
    clean_addr = address.strip()
    inferred_sido, inferred_sigungu, inferred_dong = _split_korean_address(clean_addr)
    final_sido = _normalize_sido_token(sido or inferred_sido)
    final_sigungu = (sigungu or inferred_sigungu).strip()
    final_dong = (dong or inferred_dong or "").strip() or None
    clean_ext = (external_id or "").strip() or None
    now = datetime.now(timezone.utc)

    values = {
        "category": norm_cat,
        "name": clean_name[:200],
        "address": clean_addr[:300],
        "sido": final_sido[:64],
        "sigungu": final_sigungu[:64],
        "dong": final_dong[:64] if final_dong else None,
        "lat": lat,
        "lng": lng,
        "operating_hours": (operating_hours or "").strip()[:128] or None,
        "phone": (phone or "").strip()[:64] or None,
        "source": (source or "manual").strip()[:64],
        "external_id": clean_ext[:128] if clean_ext else None,
        "note": (note or "").strip() or None,
    }

    with engine.begin() as conn:
        existing_row = None
        if clean_ext:
            existing_row = conn.execute(
                select(collection_points_table).where(
                    and_(
                        collection_points_table.c.source == values["source"],
                        collection_points_table.c.external_id == clean_ext,
                    )
                )
            ).first()
        if existing_row is None:
            existing_row = conn.execute(
                select(collection_points_table).where(
                    and_(
                        collection_points_table.c.source == values["source"],
                        collection_points_table.c.category == values["category"],
                        collection_points_table.c.name == values["name"],
                        collection_points_table.c.address == values["address"],
                    )
                )
            ).first()

        if existing_row is not None:
            conn.execute(
                collection_points_table.update()
                .where(collection_points_table.c.id == existing_row.id)
                .values(**values)
            )
            row = conn.execute(
                select(collection_points_table).where(collection_points_table.c.id == existing_row.id)
            ).first()
            return _row_to_item(row)

        result = conn.execute(
            collection_points_table.insert().values(**values, created_at=now)
        )
        pk = int(result.inserted_primary_key[0]) if result.inserted_primary_key else 0
        row = conn.execute(
            select(collection_points_table).where(collection_points_table.c.id == pk)
        ).first()
        return _row_to_item(row)


def delete_collection_point(point_id: int) -> bool:
    engine = get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            delete(collection_points_table).where(collection_points_table.c.id == point_id)
        )
        return (result.rowcount or 0) > 0


def _decode_csv_bytes(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _resolve_col_map(fieldnames: list[str] | None) -> dict[str, str]:
    normalized_lookup: dict[str, str] = {}
    for orig in fieldnames or []:
        key = re.sub(r"[\s()_\-]+", "", orig).casefold()
        if key and key not in normalized_lookup:
            normalized_lookup[key] = orig

    resolved: dict[str, str] = {}
    for canonical, candidates in _CSV_COL_CANDIDATES.items():
        for cand in candidates:
            norm_cand = re.sub(r"[\s()_\-]+", "", cand).casefold()
            if norm_cand in normalized_lookup:
                resolved[canonical] = normalized_lookup[norm_cand]
                break
    return resolved


def _expand_categories(raw_cat: str, fallback_cat: str | None, context_text: str) -> list[str]:
    """복합 수거품목('폐형광등+폐건전지' 등)을 정규화된 개별 카테고리 목록으로 확장합니다."""
    if raw_cat:
        found: list[str] = []
        for part in re.split(r"[+,/·|]+", raw_cat):
            norm = normalize_collection_category(part)
            if norm and norm not in found:
                found.append(norm)
        if found:
            return found
    detected = detect_collection_category(context_text)
    if detected:
        return [detected]
    return [fallback_cat or "기타"]


def import_collection_points_from_csv(
    content: bytes,
    *,
    default_category: str | None = None,
    source: str = "public_csv",
) -> dict[str, Any]:
    """공공데이터(헌옷·폐건전지·폐의약품 등) CSV 바이트를 배치 파싱해 DB에 upsert 합니다."""
    text = _decode_csv_bytes(content)
    reader = csv.DictReader(io.StringIO(text))
    col_map = _resolve_col_map(reader.fieldnames)
    fallback_cat = normalize_collection_category(default_category)

    engine = get_engine()
    clean_source = (source or "public_csv").strip()[:64]
    now = datetime.now(timezone.utc)

    with engine.connect() as conn:
        existing_rows = conn.execute(
            select(
                collection_points_table.c.id,
                collection_points_table.c.category,
                collection_points_table.c.name,
                collection_points_table.c.address,
                collection_points_table.c.external_id,
            ).where(collection_points_table.c.source == clean_source)
        ).all()

    by_ext: dict[tuple[str, str], int] = {}
    by_natural: dict[tuple[str, str, str], int] = {}
    for row in existing_rows:
        if row.external_id:
            by_ext[(row.category, row.external_id)] = row.id
        by_natural[(row.category, row.name, row.address)] = row.id

    imported_count = 0
    skipped_count = 0
    category_counts: dict[str, int] = {}
    to_insert: list[dict[str, Any]] = []
    to_update: list[tuple[int, dict[str, Any]]] = []
    seen_batch_ext: set[tuple[str, str]] = set()
    seen_batch_nat: set[tuple[str, str, str]] = set()

    for raw_row in reader:
        def _val(field: str) -> str:
            col = col_map.get(field)
            return str(raw_row.get(col) or "").strip() if col else ""

        name = _val("name")
        road_addr = _val("address")
        jibun_addr = _val("jibun_address")
        address = road_addr or jibun_addr
        if not name and not address:
            skipped_count += 1
            continue

        sido_in = _val("sido")
        sigungu_in = _val("sigungu")
        dong_in = _val("dong")
        _, _, road_dong = _split_korean_address(road_addr)
        inf_sido, inf_sigungu, jibun_dong = _split_korean_address(jibun_addr or address)
        final_sido = _normalize_sido_token(sido_in or inf_sido)[:64]
        final_sigungu = (sigungu_in or inf_sigungu).strip()[:64]
        final_dong = ((dong_in or jibun_dong or road_dong or "").strip()[:64]) or None

        lat = _parse_float_coord(_val("lat"), min_val=-90.0, max_val=90.0)
        lng = _parse_float_coord(_val("lng"), min_val=-180.0, max_val=180.0)
        raw_ext = _val("external_id")
        provider_code = _val("provider_code")
        base_ext = (
            f"{provider_code or f'{final_sido}:{final_sigungu}'}:{raw_ext}".strip(":")
            if raw_ext
            else None
        )
        raw_cat = _val("category")
        categories = _expand_categories(raw_cat, fallback_cat, f"{name} {address}")
        note_text = _val("note") or None
        hours_text = _val("operating_hours")[:128] or None
        phone_text = _val("phone")[:64] or None

        for category in categories:
            display_name = (name or f"{category} ({address[:30]})")[:200]
            clean_addr = address[:300]
            ext_key = (
                (f"{base_ext}:{category}" if len(categories) > 1 else base_ext)[:128]
                if base_ext
                else None
            )

            row_values = {
                "category": category,
                "name": display_name,
                "address": clean_addr,
                "sido": final_sido,
                "sigungu": final_sigungu,
                "dong": final_dong,
                "lat": lat,
                "lng": lng,
                "operating_hours": hours_text,
                "phone": phone_text,
                "source": clean_source,
                "external_id": ext_key,
                "note": note_text,
            }

            existing_id = (
                by_ext.get((category, ext_key)) if ext_key else None
            ) or by_natural.get((category, display_name, clean_addr))

            if existing_id is not None:
                to_update.append((existing_id, row_values))
            else:
                nat_key = (category, display_name, clean_addr)
                if (ext_key and (category, ext_key) in seen_batch_ext) or nat_key in seen_batch_nat:
                    skipped_count += 1
                    continue
                if ext_key:
                    seen_batch_ext.add((category, ext_key))
                seen_batch_nat.add(nat_key)
                to_insert.append({**row_values, "created_at": now})

            imported_count += 1
            category_counts[category] = category_counts.get(category, 0) + 1

    with engine.begin() as conn:
        for idx in range(0, len(to_insert), 1000):
            conn.execute(collection_points_table.insert(), to_insert[idx : idx + 1000])
        for row_id, values in to_update:
            conn.execute(
                collection_points_table.update()
                .where(collection_points_table.c.id == row_id)
                .values(**values)
            )

    return {
        "imported_count": imported_count,
        "skipped_count": skipped_count,
        "category_counts": category_counts,
        "detected_columns": col_map,
    }


def load_collection_points_directory(
    directory: str | Path | None = None,
) -> dict[str, Any]:
    """지정 폴더의 공공데이터 수거함 CSV 전체를 DB에 일괄 적재합니다."""
    target_dir = Path(directory or getattr(settings, "collection_points_dir", "./data/raw/collection_points"))
    if not target_dir.is_dir():
        return {"files_loaded": 0, "imported_count": 0, "category_counts": {}}

    total_imported = 0
    total_counts: dict[str, int] = {}
    files_loaded = 0

    for csv_path in sorted(target_dir.glob("*.csv")):
        default_cat = detect_collection_category(csv_path.stem)
        summary = import_collection_points_from_csv(
            csv_path.read_bytes(),
            default_category=default_cat,
            source=f"public_csv:{csv_path.stem}",
        )
        files_loaded += 1
        total_imported += summary["imported_count"]
        for cat, cnt in summary["category_counts"].items():
            total_counts[cat] = total_counts.get(cat, 0) + cnt

    return {
        "files_loaded": files_loaded,
        "imported_count": total_imported,
        "category_counts": total_counts,
    }


def ensure_default_collection_points_loaded() -> None:
    """실서비스 런타임에서 collection_points 테이블이 비어 있을 때만 기본 CSV 폴더를 적재합니다."""
    import sys

    if "pytest" in sys.modules:
        return
    engine = get_engine()
    with engine.connect() as conn:
        has_any = conn.execute(select(collection_points_table.c.id).limit(1)).first()
    if has_any is None:
        load_collection_points_directory()


def _extract_region_tokens(region: str | None, dong: str | None = None) -> tuple[str, str, str]:
    text = " ".join(part for part in (region or "", dong or "") if part).strip()
    if not text:
        return "", "", ""
    sido, sigungu, inferred_dong = _split_korean_address(text)
    sido = _normalize_sido_token(sido)
    if not sido and not sigungu:
        tokens = text.split()
        if len(tokens) == 1:
            tok = tokens[0]
            if tok.endswith(("동", "읍", "면")):
                inferred_dong = tok
            elif tok.endswith(("시", "군", "구")):
                sigungu = tok
            else:
                sido = _normalize_sido_token(tok)
    return sido, sigungu, (dong or inferred_dong or "").strip()


def _matches_region_row(row: Any, sido: str, sigungu: str, dong: str) -> bool:
    haystack = " ".join(
        part for part in (row.sido, row.sigungu, row.dong or "", row.address, row.name) if part
    )
    if sido and _normalize_sido_token(row.sido or "") != sido and sido not in haystack:
        return False
    if sigungu and sigungu not in haystack:
        return False
    if dong and dong not in haystack:
        return False
    return True


def query_db_collection_points(
    *,
    category: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    region: str | None = None,
    dong: str | None = None,
    radius_m: int = 2000,
    limit: int = 20,
) -> list[dict[str, Any]]:
    engine = get_engine()
    norm_cat = normalize_collection_category(category)
    sido, sigungu, clean_dong = _extract_region_tokens(region, dong)

    stmt = select(collection_points_table)
    if norm_cat:
        stmt = stmt.where(collection_points_table.c.category == norm_cat)
    if lat is not None and lng is not None:
        dlat = radius_m / 111_000.0
        dlng = radius_m / (111_000.0 * max(0.2, math.cos(math.radians(lat))))
        stmt = stmt.where(
            and_(
                collection_points_table.c.lat.is_not(None),
                collection_points_table.c.lng.is_not(None),
                collection_points_table.c.lat >= lat - dlat,
                collection_points_table.c.lat <= lat + dlat,
                collection_points_table.c.lng >= lng - dlng,
                collection_points_table.c.lng <= lng + dlng,
            )
        )
    elif sigungu:
        stmt = stmt.where(collection_points_table.c.sigungu.contains(sigungu))
    elif sido:
        stmt = stmt.where(collection_points_table.c.sido == sido)
    elif clean_dong:
        stmt = stmt.where(
            collection_points_table.c.dong.contains(clean_dong)
            | collection_points_table.c.address.contains(clean_dong)
        )

    with engine.connect() as conn:
        rows = conn.execute(stmt).all()

    matched: list[dict[str, Any]] = []
    for row in rows:
        dist: int | None = None
        if lat is not None and lng is not None and row.lat is not None and row.lng is not None:
            dist = haversine_distance_m(lat, lng, row.lat, row.lng)
            if dist > radius_m:
                continue
        elif sido or sigungu or clean_dong:
            if not _matches_region_row(row, sido, sigungu, clean_dong):
                continue
        matched.append(_row_to_item(row, distance_m=dist))

    matched.sort(
        key=lambda item: (
            item["distance_m"] if item["distance_m"] is not None else 10**9,
            item["name"],
        )
    )
    return matched[:limit]


async def geocode_with_kakao(address_or_region: str) -> tuple[float, float] | None:
    api_key = (getattr(settings, "kakao_rest_api_key", "") or "").strip()
    query = (address_or_region or "").strip()
    if not api_key or not query:
        return None

    headers = {"Authorization": f"KakaoAK {api_key}"}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://dapi.kakao.com/v2/local/search/address.json",
                headers=headers,
                params={"query": query, "size": 1},
            )
            if resp.is_success:
                docs = resp.json().get("documents") or []
                if docs:
                    return float(docs[0]["y"]), float(docs[0]["x"])

            kw_resp = await client.get(
                "https://dapi.kakao.com/v2/local/search/keyword.json",
                headers=headers,
                params={"query": query, "size": 1},
            )
            if kw_resp.is_success:
                docs = kw_resp.json().get("documents") or []
                if docs:
                    return float(docs[0]["y"]), float(docs[0]["x"])
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("카카오 지오코딩 호출 실패: %s", exc)
    return None


async def search_kakao_collection_places(
    *,
    category: str | None,
    lat: float,
    lng: float,
    radius_m: int = 2000,
    limit: int = 10,
) -> list[dict[str, Any]]:
    api_key = (getattr(settings, "kakao_rest_api_key", "") or "").strip()
    if not api_key:
        return []

    norm_cat = normalize_collection_category(category)
    if norm_cat and norm_cat in _KAKAO_SEARCH_QUERIES:
        specs = _KAKAO_SEARCH_QUERIES[norm_cat]
    else:
        specs = (
            ("주민센터", "폐건전지·폐형광등·종이팩·소형가전 전용수거함 거점입니다."),
            ("약국", "폐의약품 수거함 비치 여부를 확인하세요."),
        )

    headers = {"Authorization": f"KakaoAK {api_key}"}
    kakao_radius = min(max(int(radius_m), 100), 20000)
    results: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            for keyword, note in specs:
                resp = await client.get(
                    "https://dapi.kakao.com/v2/local/search/keyword.json",
                    headers=headers,
                    params={
                        "query": keyword,
                        "x": str(lng),
                        "y": str(lat),
                        "radius": kakao_radius,
                        "sort": "distance",
                        "size": min(max(limit, 1), 15),
                    },
                )
                if not resp.is_success:
                    logger.warning("카카오 장소 검색 응답 오류 (%s): %s", resp.status_code, keyword)
                    continue
                for doc in resp.json().get("documents") or []:
                    name = str(doc.get("place_name") or "").strip()
                    addr = str(doc.get("road_address_name") or doc.get("address_name") or "").strip()
                    dedup_key = (name, addr)
                    if not name or dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)
                    doc_lat = _parse_float_coord(doc.get("y"), min_val=-90.0, max_val=90.0)
                    doc_lng = _parse_float_coord(doc.get("x"), min_val=-180.0, max_val=180.0)
                    raw_dist = doc.get("distance")
                    dist_m = int(raw_dist) if str(raw_dist or "").isdigit() else (
                        haversine_distance_m(lat, lng, doc_lat, doc_lng)
                        if doc_lat is not None and doc_lng is not None
                        else None
                    )
                    sido, sigungu, dong = _split_korean_address(addr)
                    item_cat = norm_cat or (
                        "폐의약품" if keyword in {"약국", "보건소"} else "폐건전지"
                    )
                    results.append(
                        {
                            "id": None,
                            "category": item_cat,
                            "name": name,
                            "address": addr,
                            "sido": _normalize_sido_token(sido),
                            "sigungu": sigungu,
                            "dong": dong or None,
                            "lat": doc_lat,
                            "lng": doc_lng,
                            "distance_m": dist_m,
                            "operating_hours": None,
                            "phone": str(doc.get("phone") or "").strip() or None,
                            "source": "kakao_local",
                            "note": note,
                            "map_url": str(doc.get("place_url") or "").strip()
                            or build_map_search_url(f"{name} {addr}".strip()),
                        }
                    )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("카카오 주변 장소 검색 실패: %s", exc)
        return []

    results.sort(
        key=lambda item: (
            item["distance_m"] if item["distance_m"] is not None else 10**9,
            item["name"],
        )
    )
    return results[:limit]


def _local_department_guidance(region: str | None) -> str | None:
    clean_region = (region or "").strip()
    if not clean_region:
        return None
    try:
        from src.services.schedule_service import department_contacts, load_schedule_df

        sido, sigungu, _ = _extract_region_tokens(clean_region)
        df = load_schedule_df()
        subset = df
        if sido:
            subset = subset[subset["시도명"] == sido]
        if sigungu:
            subset = subset[subset["시군구명"] == sigungu]
        contacts = department_contacts(subset)
        if contacts:
            return f"관할 청소·폐기물 담당 부서 문의: {' / '.join(contacts[:2])}"
    except Exception:
        pass
    return None


def _build_guidance_notes(
    *,
    category: str | None,
    region: str | None,
    found_count: int,
    external_enabled: bool,
) -> list[str]:
    notes: list[str] = []
    norm_cat = normalize_collection_category(category)
    if norm_cat and norm_cat in _OFFICIAL_CATEGORY_GUIDANCE:
        notes.append(_OFFICIAL_CATEGORY_GUIDANCE[norm_cat])
    elif not norm_cat:
        notes.append(
            "폐건전지·폐형광등·종이팩·소형가전은 가까운 주민센터·공동주택 전용수거함을, 폐의약품은 약국·보건소 전용수거함을 이용하세요."
        )

    dept_note = _local_department_guidance(region)
    if dept_note:
        notes.append(dept_note)

    if found_count == 0:
        if not external_enabled:
            notes.append(
                "등록된 세부 주소 데이터가 없어 공식 거점 안내를 제공합니다. 지자체 수거함 CSV를 등록하거나 KAKAO_REST_API_KEY를 설정하면 반경 내 거리순 검색이 활성화됩니다."
            )
        else:
            notes.append("지정한 조건과 반경 내 등록된 수거장소가 없어 공식 거점 안내를 함께 표시합니다.")
    return notes


async def search_nearby_collection_points(
    *,
    category: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    region: str | None = None,
    dong: str | None = None,
    radius_m: int = 2000,
    limit: int = 20,
    include_external: bool = True,
) -> dict[str, Any]:
    """DB 적재 수거함과 선택적 카카오 로컬 API 결과를 병합해 주변 수거장소를 반환합니다."""
    ensure_default_collection_points_loaded()
    norm_cat = normalize_collection_category(category)
    clean_region = " ".join(p for p in (region or "", dong or "") if p).strip() or None
    external_enabled = bool((getattr(settings, "kakao_rest_api_key", "") or "").strip())

    resolved_lat = lat
    resolved_lng = lng
    if (resolved_lat is None or resolved_lng is None) and include_external and external_enabled and clean_region:
        geocoded = await geocode_with_kakao(clean_region)
        if geocoded is not None:
            resolved_lat, resolved_lng = geocoded

    db_items = query_db_collection_points(
        category=norm_cat,
        lat=resolved_lat,
        lng=resolved_lng,
        region=region,
        dong=dong,
        radius_m=radius_m,
        limit=limit,
    )

    sources_used: list[str] = []
    if db_items:
        sources_used.append("db")

    merged = list(db_items)
    seen = {(item["name"], item["address"]) for item in merged}

    if include_external and external_enabled and resolved_lat is not None and resolved_lng is not None:
        live_items = await search_kakao_collection_places(
            category=norm_cat,
            lat=resolved_lat,
            lng=resolved_lng,
            radius_m=radius_m,
            limit=limit,
        )
        if live_items:
            sources_used.append("kakao_local")
        for item in live_items:
            key = (item["name"], item["address"])
            if key not in seen:
                seen.add(key)
                merged.append(item)

    merged.sort(
        key=lambda item: (
            item["distance_m"] if item["distance_m"] is not None else 10**9,
            item["source"] != "public_csv",
            item["name"],
        )
    )
    final_items = merged[:limit]
    if not sources_used:
        sources_used.append("guidance")

    guidance = _build_guidance_notes(
        category=norm_cat,
        region=clean_region,
        found_count=len(final_items),
        external_enabled=external_enabled,
    )
    search_target = " ".join(p for p in (clean_region or "", norm_cat or "수거함") if p).strip()
    return {
        "total": len(final_items),
        "items": final_items,
        "resolved_coords": (
            {"lat": resolved_lat, "lng": resolved_lng}
            if resolved_lat is not None and resolved_lng is not None
            else None
        ),
        "resolved_region": clean_region,
        "external_api_enabled": external_enabled,
        "sources_used": sources_used,
        "guidance": guidance,
        "map_search_url": build_map_search_url(search_target),
    }


def search_nearby_collection_points_sync(**kwargs: Any) -> dict[str, Any]:
    """동기 컨텍스트(Streamlit 등)에서 주변 수거장소 검색을 호출하기 위한 래퍼입니다."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(search_nearby_collection_points(**kwargs))

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(search_nearby_collection_points(**kwargs))).result()


async def _reverse_geocode_kakao(lat: float, lng: float) -> tuple[str, str, str] | None:
    api_key = (getattr(settings, "kakao_rest_api_key", "") or "").strip()
    if not api_key:
        return None
    headers = {"Authorization": f"KakaoAK {api_key}"}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                "https://dapi.kakao.com/v2/local/geo/coord2regioncode.json",
                headers=headers,
                params={"x": str(lng), "y": str(lat)},
            )
            if not resp.is_success:
                return None
            docs = resp.json().get("documents") or []
            if not docs:
                return None
            chosen = next((doc for doc in docs if doc.get("region_type") == "H"), docs[0])
            return (
                str(chosen.get("region_1depth_name") or "").strip(),
                str(chosen.get("region_2depth_name") or "").strip(),
                str(chosen.get("region_3depth_name") or "").strip(),
            )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("카카오 역지오코딩 호출 실패: %s", exc)
        return None


def _reverse_geocode_from_db(lat: float, lng: float, radius_m: int = 15000) -> tuple[str, str, str, int] | None:
    ensure_default_collection_points_loaded()
    dlat = radius_m / 111_000.0
    dlng = radius_m / (111_000.0 * max(0.2, math.cos(math.radians(lat))))
    stmt = select(collection_points_table).where(
        and_(
            collection_points_table.c.lat.is_not(None),
            collection_points_table.c.lng.is_not(None),
            collection_points_table.c.lat >= lat - dlat,
            collection_points_table.c.lat <= lat + dlat,
            collection_points_table.c.lng >= lng - dlng,
            collection_points_table.c.lng <= lng + dlng,
        )
    )
    engine = get_engine()
    with engine.connect() as conn:
        rows = conn.execute(stmt).all()

    best: tuple[int, Any] | None = None
    for row in rows:
        if row.lat is None or row.lng is None:
            continue
        dist = haversine_distance_m(lat, lng, row.lat, row.lng)
        if dist > radius_m:
            continue
        if best is None or dist < best[0]:
            best = (dist, row)

    if best is None:
        return None
    dist, row = best
    sido = str(row.sido or "").strip()
    sigungu = str(row.sigungu or "").strip()
    dong = str(row.dong or "").strip()
    if not sido or not sigungu:
        parsed_sido, parsed_sigungu, parsed_dong = _split_korean_address(str(row.address or ""))
        sido = sido or parsed_sido
        sigungu = sigungu or parsed_sigungu
        dong = dong or parsed_dong
    return sido, sigungu, dong, dist


def _normalize_to_schedule_region(
    raw_province: str,
    raw_district: str,
    raw_neighborhood: str,
) -> tuple[str, str, str]:
    from src.services.schedule_service import list_neighborhoods, load_schedule

    schedule = load_schedule()
    norm_prov = _normalize_sido_token(raw_province)
    prov_rows = schedule[schedule["시도명"] == norm_prov]
    if prov_rows.empty and norm_prov:
        prov_rows = schedule[schedule["시도명"].str.contains(re.escape(norm_prov), na=False)]
    if prov_rows.empty:
        return norm_prov, raw_district.strip(), raw_neighborhood.strip()

    matched_prov = str(prov_rows.iloc[0]["시도명"])
    clean_dist = " ".join(raw_district.split()).strip()
    available_districts = sorted({str(val).strip() for val in prov_rows["시군구명"].dropna()})

    matched_dist = ""
    if clean_dist in available_districts:
        matched_dist = clean_dist
    else:
        compact_dist = clean_dist.replace(" ", "")
        for cand in available_districts:
            if cand.replace(" ", "") == compact_dist:
                matched_dist = cand
                break
        if not matched_dist and clean_dist:
            for cand in available_districts:
                if clean_dist in cand or cand in clean_dist:
                    matched_dist = cand
                    break

    matched_dong = ""
    clean_dong = raw_neighborhood.strip()
    if matched_dist and clean_dong:
        neighborhoods = list_neighborhoods(matched_prov, matched_dist, schedule=schedule)
        if clean_dong in neighborhoods:
            matched_dong = clean_dong
        else:
            stem = re.sub(r"[0-9]+", "", clean_dong)
            for nb in neighborhoods:
                if clean_dong in nb or nb in clean_dong or (stem and nb.startswith(stem)):
                    matched_dong = nb
                    break

    return matched_prov, matched_dist or clean_dist, matched_dong


async def reverse_geocode_coords(lat: float, lng: float) -> dict[str, Any]:
    """GPS 위도·경도를 시·도 / 시·군·구 / 읍·면·동으로 역지오코딩하고 배출일정 지역명과 정규화합니다."""
    kakao_hit = await _reverse_geocode_kakao(lat, lng)
    if kakao_hit is not None:
        raw_prov, raw_dist, raw_dong = kakao_hit
        source = "kakao_local"
        distance_m = None
    else:
        db_hit = _reverse_geocode_from_db(lat, lng)
        if db_hit is None:
            return {
                "matched": False,
                "province": "",
                "district": "",
                "neighborhood": "",
                "source": "none",
                "distance_m": None,
                "message": "현재 좌표 주변의 등록 지역 정보를 찾지 못했습니다. 상단에서 시·도/시·군·구를 직접 선택해 주세요.",
            }
        raw_prov, raw_dist, raw_dong, distance_m = db_hit
        source = "db_nearest"

    province, district, neighborhood = _normalize_to_schedule_region(raw_prov, raw_dist, raw_dong)
    matched = bool(province and district)
    label = " ".join(part for part in (province, district, neighborhood) if part).strip()
    message = (
        f"현재 위치가 '{label}'(으)로 감지되었습니다."
        if matched
        else "행정구역을 정확히 매칭하지 못했습니다."
    )
    return {
        "matched": matched,
        "province": province,
        "district": district,
        "neighborhood": neighborhood,
        "source": source,
        "distance_m": distance_m,
        "message": message,
    }
