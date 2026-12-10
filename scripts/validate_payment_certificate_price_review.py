# -*- coding: utf-8 -*-
"""
납부필증 가격 검토본 및 서비스 후보 자동 검증 스크립트

검증 항목:
1. 원본 행 수(342행)와 검토본 행 수 일치 여부
2. 원본 29개 컬럼 값의 무변경 보존 여부
3. 원본행번호_검토용의 정확한 매칭 여부 (검토본 및 서비스 후보)
4. 7개 중복 그룹(29행)의 전수 검토 및 그룹 정보 반영 여부
5. 수동 확인 필요·시점/출처 차이·용량별 보완 후보의 일반 조회 제외 여부
6. 서비스 후보 내 조회 키(4개 조건) 중복 0건 여부
7. 0원·공란 무료 미해석 및 양수 가격 없음 행(5행) 제외 여부
8. 제공기관 및 데이터기준일자 정보 유지 여부

실행:
    python scripts/validate_payment_certificate_price_review.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_PATH = PROJECT_ROOT / "data" / "raw" / "price" / "payment_certificate_prices.csv"
RECLASS_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "납부필증_중복재분류결과.csv"
)
REVIEWED_PATH = (
    PROJECT_ROOT / "data" / "processed" / "price" / "payment_certificate_prices_reviewed.csv"
)
CANDIDATES_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "payment_certificate_prices_service_candidates.csv"
)
REPORT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "납부필증_검토검증보고서.csv"
)

GROUP_COLUMNS = [
    "시도명",
    "시군구명",
    "납부필증사용대상",
    "납부필증유형",
]

SOURCE_COLUMNS = [
    "관리부서명",
    "관리부서전화번호",
    "데이터기준일자",
    "제공기관코드",
    "제공기관명",
]

PRICE_COLUMNS = [
    "1ℓ가격",
    "2ℓ가격",
    "3ℓ가격",
    "4ℓ가격",
    "5ℓ가격",
    "6ℓ가격",
    "7ℓ가격",
    "10ℓ가격",
    "15ℓ가격",
    "20ℓ가격",
    "22ℓ가격",
    "25ℓ가격",
    "26ℓ가격",
    "30ℓ가격",
    "40ℓ가격",
    "50ℓ가격",
    "60ℓ가격",
    "70ℓ가격",
    "120ℓ가격",
    "200ℓ가격",
]


def read_csv_safely(path: Path) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            return pd.read_csv(path, encoding=enc, dtype=str, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"CSV 인코딩 판독 실패: {path}")


def parse_row_numbers(text: str) -> list[int]:
    return [int(x.strip()) for x in str(text).split(",") if x.strip()]


def parse_price(value: Any) -> float | None:
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def add_result(
    results: list[dict[str, str]],
    check_no: int,
    name: str,
    passed: bool,
    expected: str,
    actual: str,
    detail: str,
) -> None:
    results.append(
        {
            "검증번호": f"PC_CHK_{check_no:02d}",
            "검증항목": name,
            "판정": "PASS" if passed else "FAIL",
            "기대기준": expected,
            "실제결과": actual,
            "상세내용": detail,
        }
    )


def run_validation() -> tuple[list[dict[str, str]], bool]:
    for path in (RAW_PATH, RECLASS_PATH, REVIEWED_PATH, CANDIDATES_PATH):
        if not path.exists():
            raise FileNotFoundError(f"필수 파일을 찾을 수 없습니다: {path}")

    raw_df = read_csv_safely(RAW_PATH)
    reclass_df = read_csv_safely(RECLASS_PATH)
    reviewed_df = read_csv_safely(REVIEWED_PATH)
    candidates_df = read_csv_safely(CANDIDATES_PATH)

    raw_cols = list(raw_df.columns)
    raw_with_no = raw_df.copy()
    raw_with_no["원본행번호_검토용"] = [str(i) for i in range(2, len(raw_df) + 2)]

    results: list[dict[str, str]] = []

    # 1. 행 수 일치
    row_count_ok = len(raw_df) == len(reviewed_df)
    add_result(
        results,
        1,
        "원본 행 수와 검토본 행 수 일치",
        row_count_ok,
        f"원본 {len(raw_df)}행 == 검토본 {len(raw_df)}행",
        f"원본 {len(raw_df)}행, 검토본 {len(reviewed_df)}행",
        "원본 전체 행 보존 여부 확인",
    )

    # 2. 원본 컬럼 값 무변경 보존
    missing_raw_cols = [c for c in raw_cols if c not in reviewed_df.columns]
    if missing_raw_cols or not row_count_ok:
        cols_ok = False
        diff_cells = -1
        detail = f"누락 컬럼={missing_raw_cols}"
    else:
        diff_cells = int(raw_df[raw_cols].ne(reviewed_df[raw_cols]).sum().sum())
        cols_ok = diff_cells == 0
        detail = f"원본 {len(raw_cols)}개 컬럼 모든 셀 값 비교 완료"
    add_result(
        results,
        2,
        "원본 컬럼 값 무변경 보존",
        cols_ok,
        "불일치 셀 0건",
        f"불일치 셀 {diff_cells}건",
        detail,
    )

    # 3. 원본행번호 정확 매칭
    expected_rnos = [str(i) for i in range(2, len(raw_df) + 2)]
    rev_rnos_ok = (
        "원본행번호_검토용" in reviewed_df.columns
        and reviewed_df["원본행번호_검토용"].tolist() == expected_rnos
    )
    raw_by_rno = raw_with_no.set_index("원본행번호_검토용")
    cand_mismatch = 0
    for _, crow in candidates_df.iterrows():
        rno = str(crow["원본행번호_검토용"])
        if rno not in raw_by_rno.index:
            cand_mismatch += 1
            continue
        rrow = raw_by_rno.loc[rno]
        if any(str(crow[c]) != str(rrow[c]) for c in raw_cols):
            cand_mismatch += 1
    add_result(
        results,
        3,
        "원본행번호 정확 매칭",
        rev_rnos_ok and cand_mismatch == 0,
        "검토본 순차 매칭 및 서비스 후보 불일치 0건",
        f"검토본매칭={rev_rnos_ok}, 후보불일치={cand_mismatch}건",
        "검토본 2~343번 및 서비스 후보의 원본행 대조",
    )

    # 4. 중복 그룹(7개, 29행) 전수 검토 반영
    reclass_rno_set: set[int] = set()
    for _, rrow in reclass_df.iterrows():
        reclass_rno_set.update(parse_row_numbers(rrow["원본행번호목록"]))

    reviewed_dup = reviewed_df[reviewed_df["중복검토유형"] != "단독행"]
    reviewed_dup_rnos = {int(x) for x in reviewed_dup["원본행번호_검토용"]}
    dup_ok = (
        reviewed_dup_rnos == reclass_rno_set
        and reviewed_dup["검토그룹ID"].nunique() == len(reclass_df)
    )
    add_result(
        results,
        4,
        "7개 중복 그룹 전수 검토 반영",
        dup_ok,
        f"{len(reclass_df)}개 그룹 / {len(reclass_rno_set)}행 일치",
        f"{reviewed_dup['검토그룹ID'].nunique()}개 그룹 / {len(reviewed_dup_rnos)}행",
        "재분류 결과의 모든 그룹 및 원본행번호 반영 확인",
    )

    # 5. 중복 그룹 행의 서비스 후보 제외 여부
    cand_rnos = {int(x) for x in candidates_df["원본행번호_검토용"]}
    dup_in_cand = sorted(reclass_rno_set & cand_rnos)
    dup_excluded_ok = (
        len(dup_in_cand) == 0
        and reviewed_dup["서비스조회허용"].eq("아니오").all()
    )
    add_result(
        results,
        5,
        "중복 그룹(시점·출처·부서·분리기재·보완후보) 서비스 후보 제외",
        dup_excluded_ok,
        "중복 행 서비스 후보 포함 0건",
        f"후보포함={len(dup_in_cand)}건",
        "수동 확인 전까지 중복 그룹 29행 전체 일반 조회 제외 확인",
    )

    # 6. 서비스 후보 내 조회 키(4개 조건) 중복 0건 여부
    cand_trimmed = candidates_df.copy()
    for col in GROUP_COLUMNS:
        cand_trimmed[col] = cand_trimmed[col].str.strip()
    cand_dup_keys = int(cand_trimmed.duplicated(subset=GROUP_COLUMNS, keep=False).sum())
    consistent_allowed = (
        reviewed_df[reviewed_df["서비스조회허용"] == "예"]["원본행번호_검토용"].tolist()
        == candidates_df["원본행번호_검토용"].tolist()
    )
    add_result(
        results,
        6,
        "서비스 후보 조회 키 중복 0건",
        cand_dup_keys == 0 and consistent_allowed,
        "조회 키(4개 조건) 중복 0건, 검토본 허용행 일치",
        f"조회키중복={cand_dup_keys}건, 검토본일치={consistent_allowed}",
        "단일 조건에서 복수 행이 중복 조회되지 않는지 확인",
    )

    # 7. 0원·공란 무료 미해석 및 양수 가격 없음 행 제외 여부
    price_cols = [c for c in PRICE_COLUMNS if c in raw_cols]
    all_zero_rnos: set[int] = set()
    for _, rrow in raw_with_no.iterrows():
        if not any((parse_price(rrow[c]) or 0) > 0 for c in price_cols):
            all_zero_rnos.add(int(rrow["원본행번호_검토용"]))

    zero_in_cand = sorted(all_zero_rnos & cand_rnos)
    cand_min_pos = int(pd.to_numeric(candidates_df["양수가격용량수"], errors="coerce").min())
    non_num = sum(
        1
        for c in price_cols
        for val in reviewed_df[c]
        if val != "" and parse_price(val) is None
    )
    zero_ok = (
        len(zero_in_cand) == 0
        and cand_min_pos >= 1
        and non_num == 0
        and reviewed_df.loc[
            reviewed_df["원본행번호_검토용"].astype(int).isin(all_zero_rnos),
            "검토상태",
        ]
        .eq("양수 가격 없음")
        .all()
    )
    add_result(
        results,
        7,
        "0원·공란 무료 미해석 및 양수 가격 없음 제외",
        zero_ok,
        f"양수 가격 없음 행({len(all_zero_rnos)}행) 제외, 가격 문자열 무변환",
        f"0원행후보포함={len(zero_in_cand)}건, 후보최소양수용량={cand_min_pos}, 비숫자가격={non_num}건",
        "0원을 무료로 치환하지 않고 원본 보존 및 전 용량 0원 행 제외 확인",
    )

    # 8. 제공기관 및 기준일 정보 유지
    source_cols_ok = all(
        c in reviewed_df.columns and c in candidates_df.columns
        for c in SOURCE_COLUMNS
    )
    cand_missing_date = int((candidates_df["데이터기준일자"].str.strip() == "").sum())
    cand_missing_provider = int((candidates_df["제공기관명"].str.strip() == "").sum())
    source_ok = (
        source_cols_ok
        and cols_ok
        and cand_missing_date == 0
        and cand_missing_provider == 0
    )
    add_result(
        results,
        8,
        "제공기관 및 데이터기준일자 정보 유지",
        source_ok,
        "출처 컬럼 보존 및 후보 내 기준일·제공기관 결측 0건",
        f"컬럼보존={source_cols_ok}, 기준일결측={cand_missing_date}건, 제공기관결측={cand_missing_provider}건",
        "서비스 후보와 검토본 모두 출처 및 기준일 메타데이터 유지 확인",
    )

    all_passed = all(item["판정"] == "PASS" for item in results)
    return results, all_passed


def main() -> None:
    results, all_passed = run_validation()
    report_df = pd.DataFrame(results)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report_df.to_csv(REPORT_PATH, index=False, encoding="utf-8-sig")

    print("=" * 90)
    print("납부필증 가격 검토 데이터 자동 검증 결과")
    print("=" * 90)
    print(report_df[["검증번호", "검증항목", "판정", "실제결과"]].to_string(index=False))
    print(f"\n검증 보고서 저장: {REPORT_PATH}")
    print(
        f"최종 판정: {'전체 통과 (ALL PASS)' if all_passed else '실패 항목 존재 (FAIL)'}"
    )

    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
