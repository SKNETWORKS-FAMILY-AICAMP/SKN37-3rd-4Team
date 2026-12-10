from __future__ import annotations

import re
from typing import Any

from src.rag.vector_store import embed_query_text, get_chroma_collection
from src.schemas.retrieval import RetrievedChunk

_SIDO_PREFIXES = (
    "전남광주통합특별시",
    "서울특별시",
    "부산광역시",
    "대구광역시",
    "인천광역시",
    "광주광역시",
    "대전광역시",
    "울산광역시",
    "세종특별자치시",
    "경기도",
    "강원특별자치도",
    "강원도",
    "충청북도",
    "충청남도",
    "전북특별자치도",
    "전라북도",
    "전라남도",
    "경상북도",
    "경상남도",
    "제주특별자치도",
)

_BUSINESS_QUERY_CUES = ("영업", "영업장", "업소", "식당", "횟집", "카페", "커피전문점", "화훼업소", "사업장")
_BUSINESS_DOC_CUES = ("영업용", "업소용", "음식점", "수산물 취급업소", "커피전문점", "화훼업소", "사업장")
_SPECIAL_BAG_QUERY_CUES = ("특수봉투", "특수규격마대", "특수마대", "불연성", "집수리", "고양이 모래", "도자기")
_MATERIAL_CODE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])(HDPE|LDPE|OTHER|PET|PP|PS)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_MATERIAL_ALIAS_TOKENS = {"아더": "OTHER", "피피": "PP"}
_MARK_CUE_WORDS = ("표시", "마크", "재질", "기호")
_BUBBLE_ALIAS_TERMS = ("뽁뽁", "에어캡", "단열시트")
_BUBBLE_VARIANT_DOC_IDS = ["QA_031", "QA_033", "DICT_0106", "ENV_PDF_P25_Q03"]


def _normalize_text(value: str | None) -> str:
    return re.sub(r"\s+", "", str(value or "")).lower()


def _split_sido_sigungu(target_region: str) -> tuple[str, str]:
    cleaned = " ".join(str(target_region or "").strip().split())
    if not cleaned or cleaned == "전국":
        return "", ""

    for sido in _SIDO_PREFIXES:
        norm_sido = _normalize_text(sido)
        norm_all = _normalize_text(cleaned)
        if norm_all.startswith(norm_sido):
            rest = norm_all[len(norm_sido) :]
            return sido, rest

    parts = cleaned.split(" ")
    if len(parts) >= 2:
        return parts[0], _normalize_text(" ".join(parts[1:]))
    return "", _normalize_text(cleaned)


def _tokenize_keywords(text: str) -> list[str]:
    """조사·구두점을 제거하고 의미 있는 한글/영문/숫자 토큰(2글자 이상)을 추출합니다."""
    cleaned = re.sub(r"[^0-9가-힣a-zA-Z\s]", " ", text)
    stop_words = {
        "어떻게",
        "어디에",
        "버려",
        "버려도",
        "버리면",
        "버리나요",
        "되나요",
        "돼",
        "안",
        "있나요",
        "방법",
        "규정",
        "안내",
        "분리수거",
        "일반쓰레기",
        "재활용",
        "요일",
        "시간",
        "알려줘",
    }
    tokens: list[str] = []
    for tok in cleaned.split():
        if len(tok) >= 2 and tok not in stop_words:
            tokens.append(tok.lower())
    return tokens


def _region_match_level(meta: dict[str, Any], target_region: str) -> int:
    """
    지역 일치 수준 반환:
      2: 시·도 + 시·군·구 모두 일치
      1: 시·군·구(또는 지역명) 부분 일치
      0: 불일치 또는 '전국'
    """
    if not target_region or target_region == "전국":
        return 0

    req_sido, req_sigungu = _split_sido_sigungu(target_region)
    norm_target = _normalize_text(target_region)
    meta_sido = _normalize_text(meta.get("sido"))
    meta_sigungu = _normalize_text(meta.get("sigungu"))
    meta_region = _normalize_text(meta.get("region"))

    if req_sido and req_sigungu:
        sido_ok = (meta_sido == _normalize_text(req_sido)) or (
            _normalize_text(req_sido) in meta_region
        )
        sigungu_ok = (meta_sigungu == req_sigungu) or (req_sigungu in meta_region)
        if sido_ok and sigungu_ok:
            return 2
        if sigungu_ok:
            return 1
        return 0

    if norm_target and (
        norm_target == meta_sigungu
        or norm_target in meta_sigungu
        or norm_target in meta_region
    ):
        return 1
    return 0


def _matches_region(meta: dict[str, Any], target_region: str) -> bool:
    return _region_match_level(meta, target_region) > 0


def _matches_region_text(region_value: str | None, target_region: str) -> bool:
    if not target_region or target_region == "전국":
        return False
    req_sido, req_sigungu = _split_sido_sigungu(target_region)
    norm_val = _normalize_text(region_value)
    if not norm_val:
        return False
    if req_sido and req_sigungu:
        return (_normalize_text(req_sido) in norm_val) and (req_sigungu in norm_val)
    return _normalize_text(target_region) in norm_val


def _fetch_region_candidates(
    collection: Any, region: str, limit: int = 3
) -> list[tuple[str, dict[str, Any], float]]:
    if not region or region == "전국":
        return []

    req_sido, _ = _split_sido_sigungu(region)
    parts = [p for p in str(region).strip().split() if p]
    search_targets: list[str] = []
    if parts:
        search_targets.append(parts[-1])
    if str(region).strip() not in search_targets:
        search_targets.append(str(region).strip())

    candidates: list[tuple[str, dict[str, Any], float]] = []
    seen_ids: set[str] = set()

    for target in search_targets:
        try:
            res = collection.get(
                where={"sigungu": target},
                include=["documents", "metadatas"],
                limit=limit * 2,
            )
            docs = res.get("documents") or []
            metas = res.get("metadatas") or []
            for doc, meta in zip(docs, metas):
                if not doc or not meta:
                    continue
                doc_id = str(meta.get("doc_id", ""))
                if doc_id and doc_id in seen_ids:
                    continue
                if req_sido and meta.get("sido") and _normalize_text(meta.get("sido")) != _normalize_text(req_sido):
                    continue
                if doc_id:
                    seen_ids.add(doc_id)
                candidates.append((doc, meta, 0.50))
        except Exception:
            continue

    return candidates[:limit]


def _extract_material_codes(query_text: str) -> list[str]:
    found: list[str] = []
    for match in _MATERIAL_CODE_PATTERN.finditer(query_text or ""):
        code = match.group(1).upper()
        if code not in found:
            found.append(code)
    for alias, code in _MATERIAL_ALIAS_TOKENS.items():
        if alias in (query_text or "") and code not in found:
            found.append(code)
    return found


def _fetch_material_candidates(
    collection: Any, materials: list[str], base_sim: float
) -> list[tuple[str, dict[str, Any], float]]:
    if not materials:
        return []
    candidates: list[tuple[str, dict[str, Any], float]] = []
    seen_ids: set[str] = set()
    for mat in materials:
        try:
            res = collection.get(
                where={"material": mat},
                include=["documents", "metadatas"],
            )
            for doc, meta in zip(res.get("documents") or [], res.get("metadatas") or []):
                if not doc or not meta:
                    continue
                doc_id = str(meta.get("doc_id", ""))
                if doc_id and doc_id in seen_ids:
                    continue
                if doc_id:
                    seen_ids.add(doc_id)
                candidates.append((doc, meta, base_sim))
        except Exception:
            continue
    return candidates


def _fetch_alias_candidates(
    collection: Any, query_text: str
) -> list[tuple[str, dict[str, Any], float]]:
    if not any(term in (query_text or "") for term in _BUBBLE_ALIAS_TERMS):
        return []
    try:
        res = collection.get(
            ids=_BUBBLE_VARIANT_DOC_IDS,
            include=["documents", "metadatas"],
        )
        return [
            (doc, meta, 0.58)
            for doc, meta in zip(res.get("documents") or [], res.get("metadatas") or [])
            if doc and meta
        ]
    except Exception:
        return []


def _replace_lowest_non_protected(
    selected: list[RetrievedChunk],
    replacement: RetrievedChunk,
    region: str,
    top_k: int,
) -> None:
    if len(selected) < top_k:
        selected.append(replacement)
        return

    # 지정 지역 문서와 외부 공통 가이드(external_guide)는 가급적 보호하고 가장 낮은 점수 항목 교체
    protected_idx: set[int] = set()
    has_region_doc = any(
        region and region != "전국" and _matches_region_text(c.region, region)
        for c in selected
    )
    has_guide_doc = any(c.source_type == "external_guide" for c in selected)

    if has_region_doc:
        for idx, item in enumerate(selected):
            if _matches_region_text(item.region, region):
                protected_idx.add(idx)
                break

    if has_guide_doc:
        for idx, item in enumerate(selected):
            if item.source_type == "external_guide" and idx not in protected_idx:
                protected_idx.add(idx)
                break

    replaceable_indices = [i for i in range(len(selected)) if i not in protected_idx]
    target_idx = (
        min(replaceable_indices, key=lambda i: selected[i].score)
        if replaceable_indices
        else min(range(len(selected)), key=lambda i: selected[i].score)
    )
    selected[target_idx] = replacement


def retrieve_guidelines(
    query_text: str,
    region: str = "전국",
    facility: str = "공통",
    top_k: int = 4,
    is_retry: bool = False,
    precomputed_embedding: list[float] | None = None,
) -> list[RetrievedChunk]:
    collection = get_chroma_collection()
    if collection.count() == 0:
        return []

    query_embedding = (
        precomputed_embedding
        if precomputed_embedding is not None
        else embed_query_text(query_text)
    )
    n_candidates = min(max(top_k * 3, 12), collection.count())
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_candidates,
        include=["documents", "metadatas", "distances"],
    )

    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]

    candidate_pool: list[tuple[str, dict[str, Any], float]] = []
    seen_doc_ids: set[str] = set()

    for doc, meta, dist in zip(docs, metas, dists):
        doc_id = str((meta or {}).get("doc_id", ""))
        if doc_id and doc_id in seen_doc_ids:
            continue
        if doc_id:
            seen_doc_ids.add(doc_id)
        similarity = max(0.0, 1.0 - float(dist))
        candidate_pool.append((doc, meta or {}, similarity))

    for doc, meta, base_sim in _fetch_region_candidates(collection, region, limit=3):
        doc_id = str(meta.get("doc_id", ""))
        if doc_id and doc_id in seen_doc_ids:
            continue
        if doc_id:
            seen_doc_ids.add(doc_id)
        candidate_pool.append((doc, meta, base_sim))

    target_materials = _extract_material_codes(query_text)
    has_mark_cue = any(cue in query_text for cue in _MARK_CUE_WORDS)
    mat_base_sim = 0.62 if has_mark_cue else 0.50
    for doc, meta, base_sim in _fetch_material_candidates(collection, target_materials, mat_base_sim):
        doc_id = str(meta.get("doc_id", ""))
        if doc_id and doc_id in seen_doc_ids:
            continue
        if doc_id:
            seen_doc_ids.add(doc_id)
        candidate_pool.append((doc, meta, base_sim))

    for doc, meta, base_sim in _fetch_alias_candidates(collection, query_text):
        doc_id = str(meta.get("doc_id", ""))
        if doc_id and doc_id in seen_doc_ids:
            continue
        if doc_id:
            seen_doc_ids.add(doc_id)
        candidate_pool.append((doc, meta, base_sim))

    query_tokens = _tokenize_keywords(query_text)
    is_business_query = any(cue in query_text for cue in _BUSINESS_QUERY_CUES)
    is_special_bag_query = any(cue in query_text for cue in _SPECIAL_BAG_QUERY_CUES)
    chunks: list[RetrievedChunk] = []

    for doc, meta, similarity in candidate_pool:
        context_bonus = 0.0
        match_level = _region_match_level(meta, region)
        facility_matched = bool(
            facility
            and facility not in {"공통", "없음", "미지정"}
            and (meta.get("facility") == facility or meta.get("zone_name") == facility)
        )

        if not is_retry:
            if facility_matched:
                context_bonus += 0.10
            if match_level == 2:
                context_bonus += 0.18
            elif match_level == 1:
                context_bonus += 0.08
        else:
            if facility_matched:
                context_bonus += 0.03
            if match_level == 2:
                context_bonus += 0.09
            elif match_level == 1:
                context_bonus += 0.04

        if is_business_query and any(cue in doc for cue in _BUSINESS_DOC_CUES):
            context_bonus += 0.12
        if is_special_bag_query and meta.get("source_type") == "external_special_waste":
            context_bonus += 0.06
        if target_materials and str(meta.get("material", "")).upper() in target_materials:
            context_bonus += 0.30 if has_mark_cue else 0.18

        title_item_text = f"{meta.get('title', '')} {meta.get('item_name', '')}".lower()
        haystack = f"{title_item_text} {meta.get('category', '')} {doc}".lower()
        matched_tokens = [tok for tok in query_tokens if tok in haystack]
        keyword_bonus = min(0.18, 0.06 * len(matched_tokens))
        title_match_bonus = (
            0.10
            if any(tok in title_item_text for tok in query_tokens if tok not in {"상자", "용기", "봉투", "쓰레기"})
            else 0.0
        )

        total_score = round(min(1.0, similarity + context_bonus + keyword_bonus + title_match_bonus), 4)

        chunks.append(
            RetrievedChunk(
                doc_id=meta.get("doc_id", "UNKNOWN"),
                title=meta.get("title", ""),
                content=doc,
                source_type=meta.get("source_type", "external"),
                region=meta.get("region", "전국"),
                facility=meta.get("facility", "공통"),
                score=total_score,
            )
        )

    chunks.sort(key=lambda c: c.score, reverse=True)

    selected: list[RetrievedChunk] = []
    seen_ids: set[str] = set()

    for c in chunks[:top_k]:
        if c.doc_id not in seen_ids:
            selected.append(c)
            seen_ids.add(c.doc_id)

    # 지정 지역이 있으면 해당 지역 문서 최소 1개 슬롯 확보
    if region and region != "전국":
        has_target_region = any(
            _matches_region_text(c.region, region) for c in selected
        )
        if not has_target_region:
            best_region_chunk = next(
                (
                    c
                    for c in chunks
                    if _matches_region_text(c.region, region)
                    and c.doc_id not in seen_ids
                ),
                None,
            )
            if best_region_chunk:
                _replace_lowest_non_protected(selected, best_region_chunk, region, top_k)
                seen_ids = {c.doc_id for c in selected}

    # 공통 품목·규정 질의 대응을 위해 external_guide 슬롯 최소 1개 확보
    has_guide = any(c.source_type == "external_guide" for c in selected)
    if not has_guide:
        best_guide = next(
            (
                c
                for c in chunks
                if c.source_type == "external_guide" and c.doc_id not in seen_ids
            ),
            None,
        )
        if best_guide:
            _replace_lowest_non_protected(selected, best_guide, region, top_k)
            seen_ids = {c.doc_id for c in selected}

    selected.sort(key=lambda c: c.score, reverse=True)
    return selected[:top_k]