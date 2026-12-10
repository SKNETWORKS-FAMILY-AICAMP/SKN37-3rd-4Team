from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from mcp_server.tools.collection_points import COLLECTION_POINTS_DB
from src.schemas.frontend import (
    FacilityInfo,
    FacilityMetaResponse,
    FrontendOptionsResponse,
    PriceFiltersResponse,
    PriceLookupRequest,
    PriceLookupResponse,
    RegionMetaResponse,
    SampleQueryItem,
)
from src.services.price_lookup import (
    GARBAGE_CONDITION_COLS,
    LARGE_WASTE_CONDITION_COLS,
    PAYMENT_CONDITION_COLS,
    _extract_large_waste_tokens,
    _extract_region_candidates,
    _match_large_waste_rows,
    _parse_int_price,
    load_price_datasets,
    lookup_price,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SIGUNGU_RULES_PATH = PROJECT_ROOT / "data" / "processed" / "sigungu_waste_rules.json"
FACILITY_RULES_PATH = PROJECT_ROOT / "data" / "raw" / "internal" / "facility_recycling_rules.json"

PRICE_DOMAINS: tuple[Literal["종량제봉투", "납부필증", "대형폐기물"], ...] = (
    "종량제봉투",
    "납부필증",
    "대형폐기물",
)

_SAMPLE_QUERIES: tuple[SampleQueryItem, ...] = (
    SampleQueryItem(
        category="모호 마크 되묻기",
        label="OTHER 표시 묻기",
        query="OTHER 표시는 뭐야?",
    ),
    SampleQueryItem(
        category="동명 품목 되묻기",
        label="창문 뽁뽁이 분리배출",
        query="창문 뽁뽁이 어떻게 버려?",
    ),
    SampleQueryItem(
        category="지자체 배출 요일",
        label="전남광주 동구 음식물쓰레기",
        query="전남광주통합특별시 동구 음식물쓰레기 배출 요일이랑 시간 알려줘",
        region="전남광주통합특별시 동구",
    ),
    SampleQueryItem(
        category="종량제봉투 가격",
        label="강남구 종량제 20L",
        query="서울특별시 강남구 가정용 규격봉투 소각용 생활쓰레기 20리터 가격 얼마야?",
        region="서울특별시 강남구",
    ),
    SampleQueryItem(
        category="대형폐기물 수수료",
        label="관악구 나무문틀 스티커",
        query="나무문틀 대형폐기물 스티커 가격 얼마야?",
        region="서울특별시 관악구",
    ),
    SampleQueryItem(
        category="생활 공간 규정",
        label="아파트 음식물·투명페트병",
        query="음식물쓰레기랑 투명페트병 어떻게 버려?",
        facility="공동주택_아파트",
    ),
    SampleQueryItem(
        category="전국 방문수거",
        label="폐가전 무상 방문수거",
        query="냉장고랑 소형 폐가전 무료로 버리는 방법 알려줘",
        facility="공통_방문수거",
    ),
)


def _add_region_pair(sido_sets: dict[str, set[str]], sido: Any, sigungu: Any) -> None:
    sido_str = str(sido or "").strip()
    sigungu_str = str(sigungu or "").strip()
    if not sido_str or sido_str in {"전국", "공통", "없음"}:
        return
    bucket = sido_sets.setdefault(sido_str, set())
    if sigungu_str and sigungu_str not in {"없음", "전국", "공통"}:
        bucket.add(sigungu_str)


@lru_cache(maxsize=8)
def get_region_metadata(
    domain: Literal["all", "disposal", "종량제봉투", "납부필증", "대형폐기물"] = "all",
) -> RegionMetaResponse:
    sido_sets: dict[str, set[str]] = {}

    if domain in {"all", "disposal"} and SIGUNGU_RULES_PATH.exists():
        try:
            docs = json.loads(SIGUNGU_RULES_PATH.read_text(encoding="utf-8"))
            for item in docs:
                _add_region_pair(sido_sets, item.get("sido"), item.get("sigungu"))
        except Exception:
            pass

    target_price_domains = (
        PRICE_DOMAINS
        if domain == "all"
        else ((domain,) if domain in PRICE_DOMAINS else ())
    )
    if target_price_domains:
        try:
            datasets = load_price_datasets()
            for p_domain in target_price_domains:
                cand_df = datasets[p_domain]["candidates"]
                for sido, sigungu in (
                    cand_df[["시도명", "시군구명"]].drop_duplicates().itertuples(index=False, name=None)
                ):
                    _add_region_pair(sido_sets, sido, sigungu)
        except Exception:
            pass

    sido_map = {sido: sorted(sigungus) for sido, sigungus in sorted(sido_sets.items())}
    regions: list[str] = []
    for sido, sigungus in sido_map.items():
        if sigungus:
            regions.extend(f"{sido} {sg}" for sg in sigungus)
        else:
            regions.append(sido)

    return RegionMetaResponse(
        domain=domain,
        total_sido=len(sido_map),
        total_regions=len(regions),
        sido_map=sido_map,
        regions=regions,
    )


@lru_cache(maxsize=1)
def get_facility_metadata() -> FacilityMetaResponse:
    merged: dict[str, dict[str, Any]] = {}

    if FACILITY_RULES_PATH.exists():
        try:
            docs = json.loads(FACILITY_RULES_PATH.read_text(encoding="utf-8"))
            for doc in docs:
                name = str(doc.get("facility") or "").strip()
                if not name:
                    continue
                entry = merged.setdefault(
                    name,
                    {"zones": set(), "items": []},
                )
                zone = str(doc.get("zone_name") or "").strip()
                if zone:
                    entry["zones"].add(zone)
                for raw_item in str(doc.get("item_name") or "").split(","):
                    cleaned = raw_item.strip()
                    if cleaned and cleaned not in entry["items"] and len(entry["items"]) < 8:
                        entry["items"].append(cleaned)
        except Exception:
            pass

    for loc_name in COLLECTION_POINTS_DB:
        # '서초구'처럼 시설명이 아닌 예시 지자체 키는 시설 목록에서 제외
        if loc_name.endswith(("구", "시", "군")):
            continue
        merged.setdefault(loc_name, {"zones": set(), "items": []})

    facilities = [
        FacilityInfo(
            name=name,
            zones=sorted(info["zones"]),
            has_collection_point=name in COLLECTION_POINTS_DB,
            sample_items=info["items"],
        )
        for name, info in sorted(merged.items())
    ]
    return FacilityMetaResponse(
        total_facilities=len(facilities),
        facility_names=[f.name for f in facilities],
        facilities=facilities,
    )


def get_frontend_options() -> FrontendOptionsResponse:
    fac_meta = get_facility_metadata()
    region_counts = {
        key: get_region_metadata(key).total_regions
        for key in ("all", "disposal", "종량제봉투", "납부필증", "대형폐기물")
    }
    return FrontendOptionsResponse(
        price_domains=list(PRICE_DOMAINS),
        facilities=fac_meta.facility_names,
        region_counts=region_counts,
        sample_queries=list(_SAMPLE_QUERIES),
    )


def _filter_df_by_region(
    cand_df: pd.DataFrame, region: str | None
) -> tuple[pd.DataFrame, str | None]:
    region_clean = (region or "").strip()
    if not region_clean or region_clean == "전국":
        return cand_df, None

    pairs, _ = _extract_region_candidates(cand_df, "", region_clean)
    if not pairs:
        return cand_df.iloc[0:0], region_clean

    mask = pd.Series(False, index=cand_df.index)
    for sido, sigungu in pairs:
        mask |= (cand_df["시도명"].astype(str).str.strip() == sido) & (
            cand_df["시군구명"].astype(str).str.strip() == sigungu
        )
    resolved_label = (
        f"{pairs[0][0]} {pairs[0][1]}"
        if len(pairs) == 1 and pairs[0][1] and pairs[0][1] != "없음"
        else region_clean
    )
    return cand_df[mask], resolved_label


def get_price_filters(
    domain: Literal["종량제봉투", "납부필증", "대형폐기물"],
    region: str | None = None,
    query: str = "",
    limit: int = 50,
) -> PriceFiltersResponse:
    datasets = load_price_datasets()
    cand_df = datasets[domain]["candidates"]
    scoped_df, resolved_region = _filter_df_by_region(cand_df, region)

    cond_cols = {
        "종량제봉투": GARBAGE_CONDITION_COLS,
        "납부필증": PAYMENT_CONDITION_COLS,
        "대형폐기물": LARGE_WASTE_CONDITION_COLS[:1],  # 대형폐기물구분명(대분류)만 필터 제공
    }[domain]

    filters: dict[str, list[str]] = {}
    for col in cond_cols:
        vals = sorted(
            {
                str(v).strip()
                for v in scoped_df[col].tolist()
                if str(v).strip()
            }
        )
        filters[col] = vals

    available_capacities: list[str] = []
    items: list[str] = []
    matched_options: list[dict[str, Any]] = []
    total_candidates = len(scoped_df)

    if domain in {"종량제봉투", "납부필증"}:
        price_cols = [c for c in scoped_df.columns if c.endswith("가격")]
        for col in price_cols:
            if any(_parse_int_price(v) is not None for v in scoped_df[col].tolist()):
                available_capacities.append(col.replace("가격", ""))
    else:
        clamped_limit = max(1, min(limit, 200))
        cleaned_query = (query or "").strip()
        if cleaned_query:
            tokens = _extract_large_waste_tokens(cleaned_query)
            target_df = _match_large_waste_rows(scoped_df, tokens) if tokens else scoped_df.iloc[0:0]
            total_candidates = len(target_df)
            for row in target_df.head(clamped_limit).itertuples(index=False):
                fee_raw = str(getattr(row, "수수료", "0") or "0").strip()
                try:
                    fee_num = int(float(fee_raw))
                except ValueError:
                    fee_num = 0
                ym = str(getattr(row, "유무료여부", "") or "").strip()
                matched_options.append(
                    {
                        "대형폐기물구분명": str(getattr(row, "대형폐기물구분명", "") or "").strip(),
                        "대형폐기물명": str(getattr(row, "대형폐기물명", "") or "").strip(),
                        "대형폐기물규격": str(getattr(row, "대형폐기물규격", "") or "").strip(),
                        "수수료": "무료 (0원)" if ym == "무료" else f"{fee_num:,}원",
                        "유무료여부": ym,
                        "데이터기준일자": str(getattr(row, "데이터기준일자", "") or "").strip(),
                        "제공기관명": str(getattr(row, "제공기관명", "") or "").strip(),
                    }
                )
        else:
            target_df = scoped_df

        raw_items = sorted(
            {
                str(v).strip()
                for v in target_df["대형폐기물명"].tolist()
                if str(v).strip()
            }
        )
        items = raw_items[:clamped_limit]

    return PriceFiltersResponse(
        domain=domain,
        region=resolved_region,
        total_candidates=total_candidates,
        filters=filters,
        available_capacities=available_capacities,
        items=items,
        matched_options=matched_options,
    )


def execute_structured_price_lookup(req: PriceLookupRequest) -> PriceLookupResponse:
    parts: list[str] = []
    if req.domain != "auto" and req.domain not in req.query:
        parts.append(req.domain)
    if req.item and req.item.strip() not in req.query:
        parts.append(req.item.strip())
    for val in req.conditions.values():
        v = str(val or "").strip()
        if v and v not in req.query:
            parts.append(v)
    if req.capacity and req.capacity.strip() not in req.query:
        parts.append(req.capacity.strip())
    if req.query.strip():
        parts.append(req.query.strip())

    effective_query = " ".join(parts).strip()
    result = lookup_price(query=effective_query, user_region=req.region)
    return PriceLookupResponse.model_validate(result.to_dict())
