# -*- coding: utf-8 -*-
"""
종량제봉투 및 납부필증 구조화 가격 조회 서비스

원칙:
1. 벡터 검색이나 LLM 추정 없이 정제된 CSV(service_candidates / reviewed)만 조회합니다.
2. 가격 충돌, 시점·출처 차이, 수동 확인 필요, 전 용량 0원 행은 가격을 답변하지 않습니다.
3. 지역이나 세부 조건이 모호하면 임의로 추정하지 않고 추가 정보를 요청합니다.
4. 0원/공란은 무료로 해석하지 않습니다.
5. 조회 결과에는 가격, 지역, 종류·조건, 데이터 기준일자, 제공기관, 신뢰 상태를 포함합니다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from src.schemas.response import Citation, FinalAnswer


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_PRICE_DIR = PROJECT_ROOT / "data" / "processed" / "price"

GARBAGE_CANDIDATES_PATH = PROCESSED_PRICE_DIR / "garbage_bag_prices_service_candidates.csv"
GARBAGE_REVIEWED_PATH = PROCESSED_PRICE_DIR / "garbage_bag_prices_reviewed.csv"
PAYMENT_CANDIDATES_PATH = PROCESSED_PRICE_DIR / "payment_certificate_prices_service_candidates.csv"
PAYMENT_REVIEWED_PATH = PROCESSED_PRICE_DIR / "payment_certificate_prices_reviewed.csv"
LARGE_WASTE_CANDIDATES_PATH = PROCESSED_PRICE_DIR / "large_waste_fees_service_candidates.csv"
LARGE_WASTE_REVIEWED_PATH = PROCESSED_PRICE_DIR / "large_waste_fees_reviewed.csv"

GARBAGE_CONDITION_COLS = [
    "종량제봉투종류",
    "종량제봉투처리방식",
    "종량제봉투용도",
    "종량제봉투사용대상",
]

PAYMENT_CONDITION_COLS = [
    "납부필증사용대상",
    "납부필증유형",
]

LARGE_WASTE_CONDITION_COLS = [
    "대형폐기물구분명",
    "대형폐기물명",
    "대형폐기물규격",
]

SIDO_ALIASES: dict[str, set[str]] = {
    "서울": {"서울특별시"},
    "서울시": {"서울특별시"},
    "서울특별시": {"서울특별시"},
    "부산": {"부산광역시"},
    "부산시": {"부산광역시"},
    "부산광역시": {"부산광역시"},
    "대구": {"대구광역시"},
    "대구시": {"대구광역시"},
    "대구광역시": {"대구광역시"},
    "인천": {"인천광역시"},
    "인천시": {"인천광역시"},
    "인천광역시": {"인천광역시"},
    "광주": {"광주광역시", "전남광주통합특별시"},
    "광주시": {"광주광역시", "전남광주통합특별시"},
    "광주광역시": {"광주광역시", "전남광주통합특별시"},
    "대전": {"대전광역시"},
    "대전시": {"대전광역시"},
    "대전광역시": {"대전광역시"},
    "울산": {"울산광역시"},
    "울산시": {"울산광역시"},
    "울산광역시": {"울산광역시"},
    "세종": {"세종특별자치시"},
    "세종시": {"세종특별자치시"},
    "세종특별자치시": {"세종특별자치시"},
    "경기": {"경기도"},
    "경기도": {"경기도"},
    "강원": {"강원특별자치도", "강원도"},
    "강원도": {"강원특별자치도", "강원도"},
    "강원특별자치도": {"강원특별자치도", "강원도"},
    "충북": {"충청북도"},
    "충청북도": {"충청북도"},
    "충남": {"충청남도"},
    "충청남도": {"충청남도"},
    "전북": {"전북특별자치도"},
    "전라북도": {"전북특별자치도"},
    "전북특별자치도": {"전북특별자치도"},
    "전남": {"전라남도", "전남광주통합특별시"},
    "전라남도": {"전라남도", "전남광주통합특별시"},
    "전남광주통합특별시": {"전남광주통합특별시"},
    "경북": {"경상북도"},
    "경상북도": {"경상북도"},
    "경남": {"경상남도"},
    "경상남도": {"경상남도"},
    "제주": {"제주특별자치도"},
    "제주도": {"제주특별자치도"},
    "제주특별자치도": {"제주특별자치도"},
}

PRICE_INTENT_KEYWORDS = (
    "가격",
    "얼마",
    "비용",
    "요금",
    "금액",
    "단가",
    "판매가",
    "수수료",
    "몇원",
    "몇 원",
)

PRICE_TARGET_KEYWORDS = (
    "종량제",
    "쓰레기봉투",
    "음식물쓰레기",
    "음식물 쓰레기",
    "음식물",
    "음식물봉투",
    "규격봉투",
    "재사용봉투",
    "재사용규격봉투",
    "특수규격마대",
    "불연성마대",
    "김장용봉투",
    "봉투",
    "마대",
    "납부필증",
    "전용용기",
    "스티커",
    "대형폐기물",
    "대형 폐기물",
)

LARGE_WASTE_ITEM_HINTS = (
    "장롱",
    "옷장",
    "침대",
    "매트리스",
    "소파",
    "쇼파",
    "책상",
    "의자",
    "식탁",
    "탁자",
    "문틀",
    "서랍장",
    "화장대",
    "장식장",
    "냉장고",
    "세탁기",
    "에어컨",
    "자전거",
    "런닝머신",
    "러닝머신",
    "피아노",
    "욕조",
    "수족관",
    "텔레비전",
    "tv",
    "모니터",
    "컴퓨터",
    "프린터",
    "청소기",
    "전자레인지",
    "전기장판",
    "전기요",
    "선풍기",
    "에어프라이어",
    "밥솥",
    "정수기",
    "행거",
    "유모차",
    "보행기",
    "캐리어",
    "이불",
    "변기",
    "싱크대",
    "난방기구",
    "거울",
)

LARGE_WASTE_SYNONYMS: dict[str, tuple[str, ...]] = {
    "옷장": ("장롱", "옷장"),
    "장롱": ("장롱", "옷장"),
    "쇼파": ("소파", "쇼파"),
    "소파": ("소파", "쇼파"),
    "테이블": ("탁자", "테이블"),
    "탁자": ("탁자", "테이블"),
    "티비": ("텔레비전", "TV", "티비"),
    "tv": ("텔레비전", "TV"),
    "런닝머신": ("러닝머신", "런닝머신"),
}

_LARGE_WASTE_STOPWORDS = {
    "대형폐기물",
    "대형",
    "폐기물",
    "수거수수료",
    "수거",
    "수수료",
    "스티커",
    "가격",
    "얼마",
    "얼마야",
    "얼마에요",
    "얼마예요",
    "얼마인가요",
    "비용",
    "요금",
    "금액",
    "알려줘",
    "알려주세요",
    "문의",
    "버리는데",
    "버릴때",
    "버리는",
    "배출",
    "처리",
    "가구류",
    "가전제품류",
    "생활용품류",
}

DISPOSAL_QUESTION_CUES = (
    "버려야",
    "버리나요",
    "버려요",
    "버리는",
    "배출방법",
    "배출 방법",
    "분리배출",
    "분리수거",
    "재활용",
    "불연성",
)

CAPACITY_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:ℓ|l|L|리터)")


@dataclass
class PriceLookupResult:
    """구조화된 가격 조회 결과."""

    status: Literal[
        "found",
        "needs_clarification",
        "unavailable_excluded",
        "capacity_not_positive",
        "not_found",
    ]
    domain: Literal["종량제봉투", "납부필증", "대형폐기물"]
    message: str
    region: str | None = None
    conditions: dict[str, str] = field(default_factory=dict)
    requested_capacity: str | None = None
    prices: dict[str, int] = field(default_factory=dict)
    data_date: str | None = None
    provider_name: str | None = None
    provider_code: str | None = None
    department_name: str | None = None
    department_phone: str | None = None
    trust_status: str | None = None
    source_row_number: int | None = None
    available_options: list[dict[str, Any]] = field(default_factory=list)
    clarification_questions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "domain": self.domain,
            "message": self.message,
            "region": self.region,
            "conditions": self.conditions,
            "requested_capacity": self.requested_capacity,
            "prices": self.prices,
            "data_date": self.data_date,
            "provider_name": self.provider_name,
            "provider_code": self.provider_code,
            "department_name": self.department_name,
            "department_phone": self.department_phone,
            "trust_status": self.trust_status,
            "source_row_number": self.source_row_number,
            "available_options": self.available_options,
            "clarification_questions": self.clarification_questions,
        }


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"가격 데이터 파일을 찾을 수 없습니다: {path}")
    return pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)


@lru_cache(maxsize=1)
def load_price_datasets() -> dict[str, dict[str, pd.DataFrame]]:
    """정제된 종량제봉투·납부필증 후보 및 검토본 CSV를 캐시해 로드합니다."""
    return {
        "종량제봉투": {
            "candidates": _read_csv(GARBAGE_CANDIDATES_PATH),
            "reviewed": _read_csv(GARBAGE_REVIEWED_PATH),
        },
        "납부필증": {
            "candidates": _read_csv(PAYMENT_CANDIDATES_PATH),
            "reviewed": _read_csv(PAYMENT_REVIEWED_PATH),
        },
        "대형폐기물": {
            "candidates": _read_csv(LARGE_WASTE_CANDIDATES_PATH),
            "reviewed": _read_csv(LARGE_WASTE_REVIEWED_PATH),
        },
    }


def is_price_query(query: str) -> bool:
    """질문이 종량제봉투·납부필증·대형폐기물 가격/수수료를 묻는 구조화 조회 대상인지 판별합니다."""
    text = (query or "").strip()
    if not text:
        return False
    if any(non_price in text for non_price in ("어디서 사", "어디에 내", "신고 방법", "신청 방법")):
        return False
    has_price_kw = any(kw in text for kw in PRICE_INTENT_KEYWORDS)
    if not has_price_kw:
        return False
    has_target_kw = any(kw in text for kw in PRICE_TARGET_KEYWORDS)
    has_large_item = any(item in text.lower() for item in LARGE_WASTE_ITEM_HINTS)
    has_capacity = bool(CAPACITY_PATTERN.search(text))
    return has_price_kw and (has_target_kw or has_large_item or has_capacity)


def is_hybrid_disposal_and_price_query(query: str) -> bool:
    """배출 방법 질문과 가격 문의를 함께 묻는 복합 질의인지 판별합니다."""
    text = (query or "").strip()
    if not is_price_query(text):
        return False
    return any(cue in text for cue in DISPOSAL_QUESTION_CUES)


def detect_price_domain(query: str) -> Literal["종량제봉투", "납부필증", "대형폐기물"]:
    """질문 대상이 종량제봉투·납부필증·대형폐기물 중 무엇인지 판별합니다."""
    text = query or ""
    if any(tok in text for tok in ("납부필증", "전용용기", "플라스틱칩")):
        return "납부필증"
    if "음식물" in text and "스티커" in text:
        return "납부필증"
    if any(tok in text for tok in ("종량제", "봉투", "마대")):
        return "종량제봉투"
    if (
        any(tok in text for tok in ("대형폐기물", "대형 폐기물", "수수료", "스티커"))
        or any(item in text.lower() for item in LARGE_WASTE_ITEM_HINTS)
    ):
        return "대형폐기물"
    return "종량제봉투"


def _parse_int_price(val: str) -> int | None:
    text = (val or "").strip().replace(",", "")
    if not text:
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    if num > 0:
        return int(num) if num.is_integer() else int(round(num))
    return None


def _extract_capacity(query: str) -> str | None:
    match = CAPACITY_PATTERN.search(query or "")
    if not match:
        return None
    raw_num = match.group(1)
    if "." in raw_num:
        num_val = float(raw_num)
        formatted = str(int(num_val)) if num_val.is_integer() else raw_num
    else:
        formatted = str(int(raw_num))
    return f"{formatted}ℓ가격"


def _extract_sido_candidates(text: str) -> set[str]:
    found: set[str] = set()
    # 긴 별칭 우선 매칭
    for alias in sorted(SIDO_ALIASES.keys(), key=len, reverse=True):
        if alias in text:
            found.update(SIDO_ALIASES[alias])
    return found


@lru_cache(maxsize=1)
def _all_known_sigungus() -> list[str]:
    """가격 3종 데이터와 시군구 배출 규칙에 등록된 전국 시·군·구 명칭 목록을 반환합니다."""
    import json

    names: set[str] = set()
    try:
        for dom_ds in load_price_datasets().values():
            rev = dom_ds.get("reviewed")
            if rev is not None and "시군구명" in rev.columns:
                for sg in rev["시군구명"].tolist():
                    cleaned = str(sg).strip()
                    if cleaned and cleaned != "없음" and cleaned not in SIDO_ALIASES:
                        names.add(cleaned)
    except Exception:
        pass

    sigungu_json = PROJECT_ROOT / "data" / "processed" / "sigungu_waste_rules.json"
    if sigungu_json.exists():
        try:
            for item in json.loads(sigungu_json.read_text(encoding="utf-8")):
                cleaned = str(item.get("sigungu") or "").strip()
                if cleaned and cleaned not in {"없음", "공통", "전국"} and cleaned not in SIDO_ALIASES:
                    names.add(cleaned)
        except Exception:
            pass
    return sorted(names, key=len, reverse=True)


def _match_sigungus_in_text(combined_text: str, unique_sigungus: list[str]) -> list[str]:
    """문자열 경계를 고려해 텍스트 내 전체 시·군·구 명칭을 추출합니다."""
    matched: list[str] = []
    for sg in unique_sigungus:
        if sg in combined_text:
            idx = combined_text.find(sg)
            before_char = combined_text[idx - 1] if idx > 0 else ""
            if len(sg) == 2 and before_char and "가" <= before_char <= "힣":
                prefix_is_sido = any(combined_text[:idx].endswith(a) for a in SIDO_ALIASES)
                if not prefix_is_sido:
                    continue
            matched.append(sg)
    return matched


def _describe_requested_region(query: str, user_region: str | None) -> str:
    """조회 실패 안내 시 사용자가 요청한 지역명을 보기 좋게 정리합니다."""
    hint = (user_region or "").strip()
    if hint and hint != "전국":
        return hint
    combined = f"{hint} {query or ''}".strip()
    sidos = sorted(_extract_sido_candidates(combined))
    sigungus = _match_sigungus_in_text(combined, _all_known_sigungus())
    if sidos and sigungus:
        return f"{sidos[0]} {sigungus[0]}"
    if sigungus:
        return sigungus[0]
    if sidos:
        return sidos[0]
    return ""


def _extract_region_candidates(
    reviewed_df: pd.DataFrame, query: str, user_region: str | None
) -> tuple[list[tuple[str, str]], bool]:
    """
    질문 및 user_region에서 (시도명, 시군구명) 후보 쌍을 찾습니다.
    반환: (후보 (시도명, 시군구명) 목록, 사용자가 지역 힌트를 제공했는지 여부)
    """
    region_hint = (user_region or "").strip()
    if region_hint == "전국":
        region_hint = ""

    combined_text = f"{region_hint} {query or ''}".strip()
    unique_regions = reviewed_df[["시도명", "시군구명"]].drop_duplicates()
    all_pairs = sorted(
        {
            (str(sd).strip(), str(sg).strip())
            for sd, sg in unique_regions.itertuples(index=False, name=None)
        }
    )

    sido_filter = _extract_sido_candidates(combined_text)

    # 1) 시군구명 직접 매칭 (긴 이름 우선, 예: '서구' vs '강서구')
    unique_sigungus = sorted({sg for _, sg in all_pairs if sg and sg != "없음"}, key=len, reverse=True)
    matched_sigungus = _match_sigungus_in_text(combined_text, unique_sigungus)

    # 전체명 매칭이 없으면 접미사('시', '군', '구') 제외한 2글자 이상 지역명 매칭 시도 (예: '관악', '수원', '김포')
    if not matched_sigungus:
        # 단, 다른 도메인/전국 목록에 존재하는 시군구명(예: '군포시')이 명시된 경우는 해당 데이터셋 미등록으로 판단
        explicit_known = _match_sigungus_in_text(combined_text, _all_known_sigungus())
        hint_has_sigungu = any(
            tok.endswith(("시", "군", "구")) and tok not in SIDO_ALIASES
            for tok in region_hint.split()
        )
        if explicit_known or hint_has_sigungu:
            return [], True

        for sg in unique_sigungus:
            stem = sg[:-1] if sg.endswith(("시", "군", "구")) and len(sg) >= 3 else ""
            if not stem:
                continue
            # '광주', '제주'처럼 시도명 약칭과 겹치는 어간은 다른 시도가 명시되어 모호성이 해소된 경우에만 매칭
            if stem in SIDO_ALIASES:
                sg_sidos = {sd for sd, s_g in all_pairs if s_g == sg}
                disambiguated_by_other_sido = bool(sido_filter & sg_sidos) and not bool(
                    sg_sidos & SIDO_ALIASES[stem]
                )
                if not disambiguated_by_other_sido:
                    continue
            pattern = re.compile(rf"(?<![가-힣]){re.escape(stem)}(?![가-힣])")
            if pattern.search(combined_text):
                matched_sigungus.append(sg)

    if matched_sigungus:
        # 가장 구체적인(가장 먼저 찾은 긴) 시군구명으로 후보 구성
        target_sg = matched_sigungus[0]
        pairs = [(sd, sg) for sd, sg in all_pairs if sg == target_sg]
        if sido_filter:
            filtered = [(sd, sg) for sd, sg in pairs if sd in sido_filter]
            if filtered:
                pairs = filtered
            else:
                # 시도가 명시되었는데 해당 시도에는 그 시군구명이 없는 경우
                return [], True
        return pairs, True

    # 명시적 어간(예: '군포')이 타 데이터셋의 시·군·구와 일치하면 시·도 전체 후보로 오인하지 않음
    for known_sg in _all_known_sigungus():
        stem = known_sg[:-1] if known_sg.endswith(("시", "군", "구")) and len(known_sg) >= 3 else ""
        if not stem or stem in SIDO_ALIASES:
            continue
        if re.search(rf"(?<![가-힣]){re.escape(stem)}(?![가-힣])", combined_text):
            return [], True

    # 2) 시군구명 없이 세종·광주 등 '없음' 지역 포함 시도만 지정된 경우
    if sido_filter:
        pairs = [(sd, sg) for sd, sg in all_pairs if sd in sido_filter]
        return pairs, True

    return [], bool(region_hint)


def _extract_garbage_conditions(query: str) -> dict[str, str]:
    text = query or ""
    cond: dict[str, str] = {}

    if "특수규격마대" in text or "특수마대" in text or "불연성마대" in text or "마대" in text:
        cond["종량제봉투종류"] = "특수규격마대"
    elif "재사용" in text:
        cond["종량제봉투종류"] = "재사용규격봉투"
    elif "김장" in text:
        cond["종량제봉투종류"] = "김장용봉투"
    elif "규격봉투" in text:
        cond["종량제봉투종류"] = "규격봉투"

    if "소각" in text:
        cond["종량제봉투처리방식"] = "소각용"
    elif "매립" in text:
        cond["종량제봉투처리방식"] = "매립용"

    if "음식물" in text:
        cond["종량제봉투용도"] = "음식물쓰레기"
    elif "생활쓰레기" in text or "일반쓰레기" in text:
        cond["종량제봉투용도"] = "생활쓰레기"

    if "가정용" in text or "가정" in text:
        cond["종량제봉투사용대상"] = "가정용"
    elif "사업장" in text:
        cond["종량제봉투사용대상"] = "사업장용"
    elif "영업용" in text:
        cond["종량제봉투사용대상"] = "영업용"

    return cond


def _extract_payment_conditions(query: str) -> dict[str, str]:
    text = query or ""
    cond: dict[str, str] = {}

    if "단독주택" in text or "단독" in text:
        cond["납부필증사용대상"] = "단독주택"
    elif "공동주택" in text or "아파트" in text:
        cond["납부필증사용대상"] = "공동주택"
    elif "사업장" in text:
        cond["납부필증사용대상"] = "사업장용"

    if "전용용기" in text:
        cond["납부필증유형"] = "전용용기"
    elif "납부필증" in text:
        cond["납부필증유형"] = "납부필증"

    return cond


def _filter_by_conditions(
    df: pd.DataFrame, extracted: dict[str, str], condition_cols: list[str]
) -> pd.DataFrame:
    if df.empty or not extracted:
        return df
    mask = pd.Series(True, index=df.index)
    for col, val in extracted.items():
        if col not in condition_cols or col not in df.columns:
            continue
        col_series = df[col].str.strip()
        # 정확 일치 우선, 없으면 부분 포함(예: '가정용+사업장용'에 '가정용' 포함)
        exact = col_series == val
        if exact.any():
            mask &= exact
        else:
            mask &= col_series.str.contains(re.escape(val), na=False)
    return df[mask]


def _row_positive_prices(row: pd.Series, price_cols: list[str]) -> dict[str, int]:
    prices: dict[str, int] = {}
    for col in price_cols:
        val = _parse_int_price(row.get(col, ""))
        if val is not None:
            prices[col.replace("가격", "")] = val
    return prices


def _format_region_label(sido: str, sigungu: str) -> str:
    if sigungu and sigungu != "없음":
        return f"{sido} {sigungu}"
    return sido


def _describe_conditions(row: pd.Series, condition_cols: list[str]) -> dict[str, str]:
    return {col: str(row.get(col, "")).strip() for col in condition_cols}


def _collect_distinct_options(
    df: pd.DataFrame, condition_cols: list[str], price_cols: list[str]
) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        opts = _describe_conditions(row, condition_cols)
        opts["보유용량"] = list(_row_positive_prices(row, price_cols).keys())
        options.append(opts)
    return options


_LARGE_WASTE_ATTACHED_SPEC_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:인용|단|칸|평|cm|kg|인치))(?=[가-힣A-Za-z])",
    re.IGNORECASE,
)
_LARGE_WASTE_SPEC_ONLY_RE = re.compile(
    r"^\d+(?:[.~-]\d+)?\s*(?:인용|단|칸|평|cm|kg|인치|ℓ|l|이상|이하|미만|초과)?$",
    re.IGNORECASE,
)
_LARGE_WASTE_NUM_UNIT_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(인용|단|칸|평|cm|kg|인치)$", re.IGNORECASE)


def _extract_large_waste_tokens(
    query: str, target_sido: str = "", target_sigungu: str = ""
) -> list[str]:
    """질문에서 지역·가격 불용어를 제거하고 대형폐기물 품목·규격 핵심 토큰을 추출합니다."""
    text = query or ""
    for rem in (target_sido, target_sigungu, target_sigungu[:-1] if len(target_sigungu) >= 3 else ""):
        if rem:
            text = text.replace(rem, " ")
    for alias in sorted(SIDO_ALIASES.keys(), key=len, reverse=True):
        text = text.replace(alias, " ")

    # '3인용소파', '60cm선풍기' 같은 규격+품목 붙여쓰기를 분리
    text = _LARGE_WASTE_ATTACHED_SPEC_RE.sub(r"\1 ", text)

    raw_tokens = re.findall(r"[가-힣A-Za-z0-9]+", text)
    tokens: list[str] = []
    for tok in raw_tokens:
        stripped = re.sub(r"(에서|으로|은|는|이|가|을|를|의|에|도)$", "", tok)
        cand = stripped if len(stripped) >= 2 else tok
        if not cand or cand in _LARGE_WASTE_STOPWORDS:
            continue
        if len(cand) == 1 and not cand.isdigit():
            continue
        if cand not in tokens:
            tokens.append(cand)
    return tokens


def _spec_token_matches_detail(detail_text: str, tok: str) -> bool:
    """개별 규격/품목 토큰(숫자 범위 규격 예: '3~4인용', '2인용 이상' 포함)의 상세 텍스트 일치 여부를 판별합니다."""
    lowered = detail_text.lower()
    variants = LARGE_WASTE_SYNONYMS.get(tok.lower(), (tok,))
    if any(v.lower() in lowered for v in variants):
        return True

    m_tok = _LARGE_WASTE_NUM_UNIT_RE.match(tok.strip())
    if not m_tok:
        return False

    num = float(m_tok.group(1))
    unit = re.escape(m_tok.group(2).lower())

    # 1) '3~4인용', '100~150cm' 범위 매칭
    for lo_s, hi_s in re.findall(rf"(\d+(?:\.\d+)?)\s*[~-]\s*(\d+(?:\.\d+)?)\s*{unit}", lowered):
        if float(lo_s) <= num <= float(hi_s):
            return True

    # 2) '2인용 이상', '150cm 초과' 하한 매칭
    for lo_s, op in re.findall(rf"(\d+(?:\.\d+)?)\s*{unit}\s*(이상|초과)", lowered):
        lo = float(lo_s)
        if (op == "이상" and num >= lo) or (op == "초과" and num > lo):
            return True

    # 3) '4인용 이하', '200cm 미만' 상한 매칭
    for hi_s, op in re.findall(rf"(\d+(?:\.\d+)?)\s*{unit}\s*(이하|미만)", lowered):
        hi = float(hi_s)
        if (op == "이하" and num <= hi) or (op == "미만" and num < hi):
            return True

    return False


def _match_large_waste_rows(df: pd.DataFrame, tokens: list[str]) -> pd.DataFrame:
    """대형폐기물명·규격·구분명에서 품목/규격 토큰과 일치하는 행을 단계적으로 좁힙니다."""
    if df.empty or not tokens:
        return df.iloc[0:0]

    names = df["대형폐기물명"].astype(str).str.strip()
    specs = df["대형폐기물규격"].astype(str).str.strip()
    norm_names = names.str.replace(r"\s+", "", regex=True).str.lower()
    norm_specs = specs.str.replace(r"\s+", "", regex=True).str.lower()

    # 규격 전용 토큰('3인용', '60cm')으로 다른 품목 행이 끌려오지 않도록 품목 토큰을 우선 앵커로 사용
    item_anchor_tokens = [tok for tok in tokens if not _LARGE_WASTE_SPEC_ONLY_RE.match(tok)]
    anchor_tokens = item_anchor_tokens or tokens

    # 1) 품목명 정확 일치 우선 (예: '문틀', '의자', '장롱')
    exact_mask = pd.Series(False, index=df.index)
    for tok in anchor_tokens:
        variants = LARGE_WASTE_SYNONYMS.get(tok.lower(), (tok,))
        for v in variants:
            v_norm = re.sub(r"\s+", "", v).lower()
            exact_mask |= norm_names == v_norm
            exact_mask |= norm_names.str.contains(rf"(?:^|[/(]){re.escape(v_norm)}(?:$|[)/])", regex=True)

    matched = df[exact_mask] if exact_mask.any() else df.iloc[0:0]

    # 2) 정확 일치가 없으면 품목명 부분 일치 (양방향: '문틀' in '나무문틀' 또는 '장롱' in '장롱(옷장)') 및 규격 직접 일치
    if matched.empty:
        sub_mask = pd.Series(False, index=df.index)
        for tok in anchor_tokens:
            variants = LARGE_WASTE_SYNONYMS.get(tok.lower(), (tok,))
            for v in variants:
                v_norm = re.sub(r"\s+", "", v).lower()
                if len(v_norm) >= 2:
                    sub_mask |= norm_names.str.contains(re.escape(v_norm), regex=False)
                    sub_mask |= norm_names.apply(lambda nm: len(nm) >= 2 and nm in v_norm)
                    sub_mask |= norm_specs.str.contains(re.escape(v_norm), regex=False)
        matched = df[sub_mask] if sub_mask.any() else df.iloc[0:0]

    if matched.empty:
        return matched

    # 3) 나머지 토큰(예: '환자용', '1인용', '3인용'→'3~4인용', '60cm', '라텍스')으로 규격·구분 세부 필터링
    combined_detail = (
        matched["대형폐기물명"].astype(str)
        + " "
        + matched["대형폐기물구분명"].astype(str)
        + " "
        + matched["대형폐기물규격"].astype(str)
    )

    refined = matched
    for tok in tokens:
        tok_mask = combined_detail.loc[refined.index].apply(
            lambda txt, _tok=tok: _spec_token_matches_detail(txt, _tok)
        )
        if tok_mask.any():
            refined = refined[tok_mask]
    return refined


def _lookup_large_waste_fee(
    query: str, user_region: str | None = None
) -> PriceLookupResult:
    """정제된 대형폐기물 수수료 CSV에서 지역·품목·규격별 수거 수수료를 조회합니다."""
    domain: Literal["대형폐기물"] = "대형폐기물"
    datasets = load_price_datasets()[domain]
    cand_df = datasets["candidates"]
    rev_df = datasets["reviewed"]

    region_pairs, has_region_hint = _extract_region_candidates(rev_df, query, user_region)
    if not region_pairs:
        if has_region_hint:
            requested_label = _describe_requested_region(query, user_region)
            return PriceLookupResult(
                status="not_found",
                domain=domain,
                region=requested_label or None,
                message=(
                    f"현재 확보된 대형폐기물 수수료 자료(143개 시·군·구)에서는 "
                    f"{requested_label or '입력하신 지역'}의 정보를 찾을 수 없습니다. "
                    "관할 지자체에 문의해 주세요."
                ),
            )
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            clarification_questions=[
                "조회하려는 지역(시·도 및 시·군·구, 예: 서울특별시 관악구)과 대형폐기물 품목을 알려주세요."
            ],
            message="대형폐기물 수수료는 지자체마다 다르므로 시·도와 시·군·구 및 품목을 함께 알려주세요.",
        )

    if len(region_pairs) > 1:
        region_labels = [_format_region_label(sd, sg) for sd, sg in region_pairs]
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            clarification_questions=[f"어느 지역인지 선택해 주세요: {', '.join(region_labels)}"],
            message=(
                f"동일한 지역명이 여러 시·도에 존재합니다({', '.join(region_labels)}). "
                "정확한 시·도와 시·군·구를 알려주세요."
            ),
        )

    target_sido, target_sigungu = region_pairs[0]
    region_label = _format_region_label(target_sido, target_sigungu)

    region_cand = cand_df[
        (cand_df["시도명"].str.strip() == target_sido)
        & (cand_df["시군구명"].str.strip() == target_sigungu)
    ]
    region_rev = rev_df[
        (rev_df["시도명"].str.strip() == target_sido)
        & (rev_df["시군구명"].str.strip() == target_sigungu)
    ]

    item_tokens = _extract_large_waste_tokens(query, target_sido, target_sigungu)
    if not item_tokens:
        cats = sorted({c for c in region_cand["대형폐기물구분명"].tolist() if c})
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            region=region_label,
            clarification_questions=[
                f"조회할 대형폐기물 품목명과 규격(크기)을 알려주세요. (등록 구분: {', '.join(cats)})"
            ],
            trust_status="품목 미지정 (추가 정보 필요)",
            message=f"{region_label}의 대형폐기물 수수료를 조회하려면 구체적인 품목명과 규격을 알려주세요.",
        )

    matched_cand = _match_large_waste_rows(region_cand, item_tokens)
    matched_rev = _match_large_waste_rows(region_rev, item_tokens)

    if matched_cand.empty:
        if not matched_rev.empty:
            statuses = sorted(set(matched_rev["검토상태"].tolist()))
            providers = sorted({p.strip() for p in matched_rev["제공기관명"] if p.strip()})
            dates = sorted({d.strip() for d in matched_rev["데이터기준일자"] if d.strip()})
            return PriceLookupResult(
                status="unavailable_excluded",
                domain=domain,
                region=region_label,
                data_date=" / ".join(dates) if dates else None,
                provider_name=" / ".join(providers) if providers else None,
                trust_status=f"조회 제외 ({', '.join(statuses)})",
                message=(
                    f"현재 확보된 자료에서 {region_label}의 해당 대형폐기물 수수료는 "
                    f"[{', '.join(statuses)}] 상태로 검증이 완료되지 않아 안내할 수 없습니다. 관할 지자체에 확인해 주세요."
                ),
            )
        return PriceLookupResult(
            status="not_found",
            domain=domain,
            region=region_label,
            message=f"현재 확보된 자료에서 {region_label}의 '{' '.join(item_tokens)}' 대형폐기물 수수료를 찾지 못했습니다. 관할 지자체에 확인해 주세요.",
        )

    # 동일 조건에 충돌 행이 공존하면서 1건만 남은 경우 포함해 복수 후보/충돌 안내
    if len(matched_cand) > 1 or len(matched_rev) > len(matched_cand):
        options = []
        for _, r in matched_cand.iterrows():
            fee_num = int(float(r["수수료"]))
            fee_str = "무료 (0원)" if r["유무료여부"].strip() == "무료" else f"{fee_num:,}원"
            opts = _describe_conditions(r, LARGE_WASTE_CONDITION_COLS)
            opts["수수료"] = fee_str
            options.append(opts)
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            region=region_label,
            available_options=options,
            clarification_questions=[
                "품목·규격(크기/인용/재질)을 더 구체적으로 선택해 주세요."
            ],
            trust_status="복수 품목·규격 존재 (추가 정보 필요)",
            message=f"{region_label}에는 '{' '.join(item_tokens)}' 관련 대형폐기물 규격별 수수료가 여러 건 등록되어 있습니다. 아래 규격 중 해당하는 조건을 알려주세요.",
        )

    row = matched_cand.iloc[0]
    fee_val = int(float(row["수수료"]))
    ym = row["유무료여부"].strip()
    row_no = int(row["원본행번호_검토용"])
    row_conds = _describe_conditions(row, LARGE_WASTE_CONDITION_COLS)
    spec_label = row_conds["대형폐기물규격"] or row_conds["대형폐기물명"]
    fee_text = "무료 (0원)" if ym == "무료" else f"{fee_val:,}원"
    trust_label = f"검증 완료 ({row['검토상태']} / {ym} · 서비스 조회 허용)"

    return PriceLookupResult(
        status="found",
        domain=domain,
        region=region_label,
        conditions=row_conds,
        prices={spec_label: fee_val},
        data_date=row["데이터기준일자"].strip(),
        provider_name=row["제공기관명"].strip(),
        provider_code=row["제공기관코드"].strip(),
        department_name=row["관리기관명"].strip(),
        department_phone="",
        trust_status=trust_label,
        source_row_number=row_no,
        message=(
            f"{region_label} 대형폐기물({row_conds['대형폐기물명']} / {spec_label}) 수수료: {fee_text} "
            f"(기준일: {row['데이터기준일자'].strip()}, 제공기관: {row['제공기관명'].strip()})"
        ),
    )


def lookup_price(
    query: str,
    user_region: str | None = None,
    domain_override: Literal["종량제봉투", "납부필증", "대형폐기물"] | None = None,
) -> PriceLookupResult:
    """
    종량제봉투, 납부필증 또는 대형폐기물 수수료를 구조화된 정제 CSV에서 조회합니다.
    """
    domain = domain_override or detect_price_domain(query)
    if domain == "대형폐기물":
        return _lookup_large_waste_fee(query=query, user_region=user_region)

    datasets = load_price_datasets()[domain]
    cand_df = datasets["candidates"]
    rev_df = datasets["reviewed"]

    condition_cols = (
        GARBAGE_CONDITION_COLS if domain == "종량제봉투" else PAYMENT_CONDITION_COLS
    )
    price_cols = [c for c in cand_df.columns if c.endswith("가격")]
    requested_cap_col = _extract_capacity(query)
    requested_cap_label = (
        requested_cap_col.replace("가격", "") if requested_cap_col else None
    )

    extracted_conds = (
        _extract_garbage_conditions(query)
        if domain == "종량제봉투"
        else _extract_payment_conditions(query)
    )

    # 1. 지역 특정
    region_pairs, has_region_hint = _extract_region_candidates(rev_df, query, user_region)
    if not region_pairs:
        if has_region_hint:
            requested_label = _describe_requested_region(query, user_region)
            return PriceLookupResult(
                status="not_found",
                domain=domain,
                region=requested_label or None,
                requested_capacity=requested_cap_label,
                conditions=extracted_conds,
                message=(
                    f"현재 확보된 자료에서는 {requested_label or '입력하신 지역'}의 "
                    f"{domain} 가격 정보를 찾을 수 없습니다. "
                    "관할 지자체에 문의해 주세요."
                ),
            )
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            requested_capacity=requested_cap_label,
            conditions=extracted_conds,
            clarification_questions=[
                "조회하려는 지역(시·도 및 시·군·구, 예: 서울특별시 관악구)을 알려주세요."
            ],
            message=(
                f"{domain} 가격은 지자체마다 다르므로 시·도와 시·군·구를 함께 알려주셔야 "
                "정확히 조회할 수 있습니다."
            ),
        )

    # 동명이인 시군구 등 복수 지역 매칭 시 임의 추정 금지
    if len(region_pairs) > 1:
        region_labels = [_format_region_label(sd, sg) for sd, sg in region_pairs]
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            requested_capacity=requested_cap_label,
            conditions=extracted_conds,
            clarification_questions=[
                f"어느 지역인지 선택해 주세요: {', '.join(region_labels)}"
            ],
            message=(
                f"동일한 지역명이 여러 시·도에 존재합니다({', '.join(region_labels)}). "
                "정확한 시·도와 시·군·구를 알려주세요."
            ),
        )

    target_sido, target_sigungu = region_pairs[0]
    region_label = _format_region_label(target_sido, target_sigungu)

    region_cand = cand_df[
        (cand_df["시도명"].str.strip() == target_sido)
        & (cand_df["시군구명"].str.strip() == target_sigungu)
    ]
    region_rev = rev_df[
        (rev_df["시도명"].str.strip() == target_sido)
        & (rev_df["시군구명"].str.strip() == target_sigungu)
    ]

    # 2. 조건 필터링 (납부필증유형='납부필증'은 해당 지역에 실제 '납부필증' 유형 행이 있을 때만 적용)
    effective_conds = dict(extracted_conds)
    if (
        domain == "납부필증"
        and effective_conds.get("납부필증유형") == "납부필증"
        and not region_rev["납부필증유형"].str.contains("납부필증", na=False).any()
    ):
        effective_conds.pop("납부필증유형", None)

    filtered_cand = _filter_by_conditions(region_cand, effective_conds, condition_cols)
    filtered_rev = _filter_by_conditions(region_rev, effective_conds, condition_cols)

    # 서비스 후보가 비어 있는 경우: 검토본의 제외 상태인지, 아예 없는 조건인지 구분
    if filtered_cand.empty:
        if not filtered_rev.empty:
            statuses = sorted(set(filtered_rev["검토상태"].tolist()))
            providers = sorted(
                {p.strip() for p in filtered_rev["제공기관명"] if p.strip()}
            )
            dates = sorted(
                {d.strip() for d in filtered_rev["데이터기준일자"] if d.strip()}
            )
            return PriceLookupResult(
                status="unavailable_excluded",
                domain=domain,
                region=region_label,
                conditions=effective_conds,
                requested_capacity=requested_cap_label,
                data_date=" / ".join(dates) if dates else None,
                provider_name=" / ".join(providers) if providers else None,
                trust_status=f"조회 제외 ({', '.join(statuses)})",
                message=(
                    f"현재 확보된 자료에서 {region_label}의 해당 {domain} 데이터는 "
                    f"[{', '.join(statuses)}] 상태로 검증이 완료되지 않아 가격을 안내할 수 없습니다. "
                    "관할 지자체에 확인해 주세요."
                ),
            )
        return PriceLookupResult(
            status="not_found",
            domain=domain,
            region=region_label,
            conditions=effective_conds,
            requested_capacity=requested_cap_label,
            message=(
                f"현재 확보된 자료에서는 {region_label}의 해당 조건 {domain} 가격을 확인할 수 없습니다. "
                "관할 지자체에 확인해 주세요."
            ),
        )

    # 3. 검토본에는 다른 조건 조합(제외된 행 포함)이 더 있는데 후보가 1개만 남은 경우 임의 추정 방지
    distinct_rev_conds = {
        tuple(str(r[c]).strip() for c in condition_cols)
        for _, r in filtered_rev.iterrows()
    }
    distinct_cand_conds = {
        tuple(str(r[c]).strip() for c in condition_cols)
        for _, r in filtered_cand.iterrows()
    }
    if len(distinct_rev_conds) > len(distinct_cand_conds):
        options = _collect_distinct_options(filtered_cand, condition_cols, price_cols)
        diff_axes = [
            col for col in condition_cols if filtered_rev[col].nunique() > 1
        ]
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            region=region_label,
            conditions=effective_conds,
            requested_capacity=requested_cap_label,
            available_options=options,
            clarification_questions=[
                f"구분 조건을 명확히 지정해 주세요 ({', '.join(diff_axes) if diff_axes else '세부 조건'}). "
                "일부 조건은 가격 충돌 또는 확인 필요 상태로 일반 조회에서 제외되어 있습니다."
            ],
            trust_status="복수 조건 및 일부 제외 조건 공존 (추가 정보 필요)",
            message=(
                f"{region_label}에는 요청하신 범위 내에 조회 가능한 조건과 제외된 조건이 함께 존재합니다. "
                f"정확한 확인을 위해 {', '.join(diff_axes) if diff_axes else '세부'} 조건을 알려주세요."
            ),
        )

    # 4. 조건이 완전히 특정되지 않아 복수 후보가 남은 경우
    if len(filtered_cand) > 1:
        options = _collect_distinct_options(filtered_cand, condition_cols, price_cols)
        diff_axes = [
            col for col in condition_cols if filtered_cand[col].nunique() > 1
        ]
        questions = [
            f"구분 조건을 선택해 주세요 ({', '.join(diff_axes) if diff_axes else '세부 조건'})"
        ]
        return PriceLookupResult(
            status="needs_clarification",
            domain=domain,
            region=region_label,
            conditions=effective_conds,
            requested_capacity=requested_cap_label,
            available_options=options,
            clarification_questions=questions,
            trust_status="복수 조건 존재 (추가 정보 필요)",
            message=(
                f"{region_label}에는 조건별 {domain} 가격이 여러 종류 등록되어 있습니다. "
                f"정확한 안내를 위해 {', '.join(diff_axes)} 조건을 알려주세요."
            ),
        )

    # 4. 단일 행으로 확정된 경우 (단, 같은 조건으로 reviewed에 제외 행이 공존할 수는 없으나 안전 확인)
    row = filtered_cand.iloc[0]
    pos_prices = _row_positive_prices(row, price_cols)
    row_conditions = _describe_conditions(row, condition_cols)
    row_no = int(row["원본행번호_검토용"])
    trust_label = f"검증 완료 ({row['검토상태']} / 서비스 조회 허용)"

    # 특정 용량을 물어봤는데 해당 용량에 양수 가격이 없는 경우(0원/미제공)
    if requested_cap_label is not None and requested_cap_label not in pos_prices:
        avail_caps = ", ".join(pos_prices.keys()) if pos_prices else "없음"
        return PriceLookupResult(
            status="capacity_not_positive",
            domain=domain,
            region=region_label,
            conditions=row_conditions,
            requested_capacity=requested_cap_label,
            prices=pos_prices,
            data_date=row["데이터기준일자"].strip(),
            provider_name=row["제공기관명"].strip(),
            provider_code=row["제공기관코드"].strip(),
            department_name=row["관리부서명"].strip(),
            department_phone=row["관리부서전화번호"].strip(),
            trust_status=trust_label,
            source_row_number=row_no,
            message=(
                f"{region_label}의 해당 조건에서 요청하신 '{requested_cap_label}' 용량은 "
                "확보된 자료에 양수 가격이 등록되어 있지 않습니다(미판매·미제공일 수 있으며 무료로 단정하지 않습니다). "
                f"등록된 양수 용량: {avail_caps}. 정확한 내용은 관할 지자체에 확인해 주세요."
            ),
        )

    selected_prices = (
        {requested_cap_label: pos_prices[requested_cap_label]}
        if requested_cap_label is not None
        else pos_prices
    )
    price_summary = ", ".join(f"{cap} {price:,}원" for cap, price in selected_prices.items())
    cond_summary = " · ".join(v for v in row_conditions.values() if v)

    return PriceLookupResult(
        status="found",
        domain=domain,
        region=region_label,
        conditions=row_conditions,
        requested_capacity=requested_cap_label,
        prices=selected_prices,
        data_date=row["데이터기준일자"].strip(),
        provider_name=row["제공기관명"].strip(),
        provider_code=row["제공기관코드"].strip(),
        department_name=row["관리부서명"].strip(),
        department_phone=row["관리부서전화번호"].strip(),
        trust_status=trust_label,
        source_row_number=row_no,
        message=(
            f"{region_label} {domain}({cond_summary}) 가격: {price_summary} "
            f"(기준일: {row['데이터기준일자'].strip()}, 제공기관: {row['제공기관명'].strip()})"
        ),
    )


def format_price_result_as_final_answer(result: PriceLookupResult) -> FinalAnswer:
    """PriceLookupResult를 기존 챗봇 API 스키마(FinalAnswer)로 변환합니다."""
    cond_text = " · ".join(v for v in result.conditions.values() if v)
    item_label = f"{result.region or '지역 미지정'} {result.domain}"
    if cond_text:
        item_label += f" ({cond_text})"
    if result.requested_capacity:
        item_label += f" {result.requested_capacity}"

    if result.status == "found":
        if result.domain == "대형폐기물":
            price_lines = [
                f"{cap}: {'무료 (0원)' if (price == 0 and '무료' in (result.trust_status or '')) else f'{price:,}원'}"
                for cap, price in result.prices.items()
            ]
            warnings = [
                "대형폐기물은 지자체별 사전 배출 신고 및 수수료 납부(스티커 부착 또는 신고필증 번호 기재)가 필요합니다.",
                "실제 적용 규격·수수료 변동 여부는 관할 지자체 안내 기준을 함께 확인해 주세요.",
            ]
        else:
            price_lines = [f"{cap}: {price:,}원" for cap, price in result.prices.items()]
            warnings = [
                "표기된 0원 또는 미기재 용량은 무료를 뜻하지 않으며 미판매·미제공일 수 있습니다.",
                "실제 판매처·재고 여부는 관할 지자체 안내 기준을 함께 확인해 주세요.",
            ]
        dept_info = (
            f" / 담당기관: {result.department_name}"
            if result.department_name and not result.department_phone
            else (
                f" / 담당부서: {result.department_name}({result.department_phone})"
                if result.department_name
                else ""
            )
        )
        note = (
            f"지역: {result.region} | 조건: {cond_text} | "
            f"데이터 기준일자: {result.data_date} | "
            f"제공기관: {result.provider_name}({result.provider_code}){dept_info} | "
            f"신뢰 상태: {result.trust_status}"
        )
        prefix = {"종량제봉투": "GB", "납부필증": "PC", "대형폐기물": "LW"}[result.domain]
        return FinalAnswer(
            item=item_label,
            disposal_category=f"가격 조회 ({result.domain})",
            steps=price_lines,
            warnings=warnings,
            local_or_facility_note=note,
            citations=[
                Citation(
                    doc_id=f"PRICE_{prefix}_{result.source_row_number}",
                    title=f"{result.domain} 가격 데이터 ({result.region}, 원본행 {result.source_row_number})",
                    source_type="structured_price_csv",
                )
            ],
            is_fallback=False,
        )

    if result.status == "needs_clarification":
        steps = [result.message]
        for idx, opt in enumerate(result.available_options[:8], start=1):
            desc = " / ".join(
                f"{k}={v}"
                for k, v in opt.items()
                if k not in {"보유용량", "수수료"} and v
            )
            if "수수료" in opt:
                steps.append(f"선택 가능 {idx}: {desc} (수수료: {opt['수수료']})")
            else:
                caps = ", ".join(opt.get("보유용량", []))
                steps.append(f"선택 가능 {idx}: {desc} (등록 용량: {caps})")
        if len(result.available_options) > 8:
            steps.append(f"외 {len(result.available_options) - 8}개 조건이 더 있습니다.")

        return FinalAnswer(
            item=item_label,
            disposal_category=f"추가 정보 필요 ({result.domain} 가격 조회)",
            steps=steps,
            warnings=[
                "정확한 지역 또는 세부 조건을 특정할 수 없어 임의로 추정하지 않았습니다.",
                *(result.clarification_questions or []),
            ],
            local_or_facility_note=(
                f"지역: {result.region} | 신뢰 상태: {result.trust_status}"
                if result.region
                else "지역 미지정 | 신뢰 상태: 추가 정보 필요"
            ),
            citations=[],
            is_fallback=False,
        )

    if result.status == "capacity_not_positive":
        avail_text = ", ".join(
            f"{cap}({price:,}원)" for cap, price in result.prices.items()
        )
        note = (
            f"지역: {result.region} | 조건: {cond_text} | "
            f"데이터 기준일자: {result.data_date} | "
            f"제공기관: {result.provider_name} | "
            f"신뢰 상태: {result.trust_status}"
        )
        prefix = "GB" if result.domain == "종량제봉투" else "PC"
        return FinalAnswer(
            item=item_label,
            disposal_category=f"용량 가격 미확인 ({result.domain})",
            steps=[
                result.message,
                f"해당 조건에서 확인 가능한 용량별 가격: {avail_text}",
            ],
            warnings=[
                "원본 데이터의 0원은 무료가 아니며 해당 용량 미판매·미제공일 수 있습니다.",
            ],
            local_or_facility_note=note,
            citations=[
                Citation(
                    doc_id=f"PRICE_{prefix}_{result.source_row_number}",
                    title=f"{result.domain} 가격 데이터 ({result.region}, 원본행 {result.source_row_number})",
                    source_type="structured_price_csv",
                )
            ],
            is_fallback=True,
        )

    # unavailable_excluded 또는 not_found
    note_parts = []
    if result.region:
        note_parts.append(f"지역: {result.region}")
    if result.data_date:
        note_parts.append(f"데이터 기준일자: {result.data_date}")
    if result.provider_name:
        note_parts.append(f"제공기관: {result.provider_name}")
    if result.trust_status:
        note_parts.append(f"신뢰 상태: {result.trust_status}")

    return FinalAnswer(
        item=item_label,
        disposal_category=f"가격 확인불가 ({result.domain})",
        steps=[],
        warnings=[result.message],
        local_or_facility_note=" | ".join(note_parts) if note_parts else None,
        citations=[],
        is_fallback=True,
    )
