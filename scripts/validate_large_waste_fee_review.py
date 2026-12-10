# -*- coding: utf-8 -*-
"""
대형폐기물 수수료 검토본 및 서비스 후보 데이터셋 자동 검증 스크립트

검증 항목:
- LW_CHK_01: 원본 행 수와 검토본 행 수 일치
- LW_CHK_02: 원본 컬럼 값 무변경 보존
- LW_CHK_03: 원본행번호_검토용 정확 매칭
- LW_CHK_04: 중복 그룹 전수 검토 반영
- LW_CHK_05: 가격 충돌·시점출처차이 그룹 서비스 후보 제외
- LW_CHK_06: 서비스 후보 조회 키 중복 0건
- LW_CHK_07: 유료 0원 및 무료 양수 요금 0건
- LW_CHK_08: 제공기관 및 데이터기준일자 결측 0건
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_PATH = PROJECT_ROOT / "data" / "raw" / "price" / "large_waste_fees.csv"
DETAIL_INSPECT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "대형폐기물_중복분류상세.csv"
)
REVIEWED_PATH = (
    PROJECT_ROOT / "data" / "processed" / "price" / "large_waste_fees_reviewed.csv"
)
CANDIDATES_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "large_waste_fees_service_candidates.csv"
)
REPORT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "대형폐기물_검토검증보고서.csv"
)

KEY_COLS = [
    "시도명",
    "시군구명",
    "대형폐기물명",
    "대형폐기물구분명",
    "대형폐기물규격",
]


def read_raw(path: Path) -> pd.DataFrame:
    for enc in ("cp949", "utf-8-sig", "utf-8"):
        try:
            return pd.read_csv(path, encoding=enc, dtype=str, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"원본 CSV 인코딩 오류: {path}")


def main() -> None:
    raw_df = read_raw(RAW_PATH)
    rev_df = pd.read_csv(REVIEWED_PATH, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    cand_df = pd.read_csv(CANDIDATES_PATH, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    detail_df = pd.read_csv(
        DETAIL_INSPECT_PATH, encoding="utf-8-sig", dtype=str, keep_default_na=False
    )

    orig_cols = list(raw_df.columns)
    checks: list[dict[str, Any]] = []

    # LW_CHK_01
    c1 = len(raw_df) == len(rev_df)
    checks.append(
        {
            "검증번호": "LW_CHK_01",
            "검증항목": "원본 행 수와 검토본 행 수 일치",
            "판정": "PASS" if c1 else "FAIL",
            "실제결과": f"원본 {len(raw_df)}행, 검토본 {len(rev_df)}행",
        }
    )

    # LW_CHK_02
    diff_cells = int((raw_df[orig_cols].values != rev_df[orig_cols].values).sum()) if c1 else -1
    c2 = diff_cells == 0
    checks.append(
        {
            "검증번호": "LW_CHK_02",
            "검증항목": "원본 컬럼 값 무변경 보존",
            "판정": "PASS" if c2 else "FAIL",
            "실제결과": f"불일치 셀 {diff_cells}건",
        }
    )

    # LW_CHK_03
    expected_row_nos = [str(i) for i in range(1, len(raw_df) + 1)]
    row_no_ok = rev_df["원본행번호_검토용"].tolist() == expected_row_nos
    rev_by_no = rev_df.set_index("원본행번호_검토용")
    cand_mismatch = 0
    for _, row in cand_df.iterrows():
        rno = row["원본행번호_검토용"]
        if rno not in rev_by_no.index:
            cand_mismatch += 1
        elif (
            row[orig_cols].tolist() != rev_by_no.loc[rno, orig_cols].tolist()
        ):
            cand_mismatch += 1
    c3 = row_no_ok and cand_mismatch == 0
    checks.append(
        {
            "검증번호": "LW_CHK_03",
            "검증항목": "원본행번호 정확 매칭",
            "판정": "PASS" if c3 else "FAIL",
            "실제결과": f"검토본매칭={row_no_ok}, 후보불일치={cand_mismatch}건",
        }
    )

    # LW_CHK_04
    dup_row_nos = [
        rno
        for s in detail_df["원본행번호목록"].tolist()
        for rno in str(s).split(",")
        if rno
    ]
    unreviewed_dup = sum(
        1 for rno in dup_row_nos if rev_by_no.loc[rno, "중복검토유형"] == "단일행"
    )
    c4 = unreviewed_dup == 0 and len(detail_df) > 0
    checks.append(
        {
            "검증번호": "LW_CHK_04",
            "검증항목": "중복 그룹 전수 검토 반영",
            "판정": "PASS" if c4 else "FAIL",
            "실제결과": f"{len(detail_df)}개 그룹 / {len(dup_row_nos)}행 (미검토 {unreviewed_dup}건)",
        }
    )

    # LW_CHK_05
    excluded_statuses = {"동일 기준 가격 충돌", "시점 및 출처별 가격 차이", "시점 및 출처 차이", "동일 중복 비대표", "수동 확인 필요"}
    cand_bad_status = int(cand_df["검토상태"].isin(excluded_statuses).sum())
    rev_bad_allow = int(
        ((rev_df["검토상태"].isin(excluded_statuses)) & (rev_df["서비스조회허용"] == "True")).sum()
    )
    c5 = cand_bad_status == 0 and rev_bad_allow == 0
    checks.append(
        {
            "검증번호": "LW_CHK_05",
            "검증항목": "충돌·비대표 그룹 서비스 후보 제외",
            "판정": "PASS" if c5 else "FAIL",
            "실제결과": f"후보포함={cand_bad_status}건, 검토본오허용={rev_bad_allow}건",
        }
    )

    # LW_CHK_06
    cand_keys = cand_df[KEY_COLS].apply(lambda col: col.astype(str).str.strip())
    dup_keys = int(cand_keys.duplicated().sum())
    c6 = dup_keys == 0
    checks.append(
        {
            "검증번호": "LW_CHK_06",
            "검증항목": "서비스 후보 조회 키 중복 0건",
            "판정": "PASS" if c6 else "FAIL",
            "실제결과": f"조회키중복={dup_keys}건",
        }
    )

    # LW_CHK_07
    bad_fee_cnt = 0
    for _, r in cand_df.iterrows():
        fee = int(float(r["수수료"]))
        ym = r["유무료여부"].strip()
        if (ym == "유료" and fee <= 0) or (ym == "무료" and fee != 0):
            bad_fee_cnt += 1
    c7 = bad_fee_cnt == 0
    checks.append(
        {
            "검증번호": "LW_CHK_07",
            "검증항목": "유료 양수 및 무료 0원 정합성 확인",
            "판정": "PASS" if c7 else "FAIL",
            "실제결과": f"불일치={bad_fee_cnt}건",
        }
    )

    # LW_CHK_08
    date_null = int((cand_df["데이터기준일자"].str.strip() == "").sum())
    prov_null = int((cand_df["제공기관명"].str.strip() == "").sum())
    c8 = date_null == 0 and prov_null == 0
    checks.append(
        {
            "검증번호": "LW_CHK_08",
            "검증항목": "제공기관 및 데이터기준일자 정보 유지",
            "판정": "PASS" if c8 else "FAIL",
            "실제결과": f"기준일결측={date_null}건, 제공기관결측={prov_null}건",
        }
    )

    report_df = pd.DataFrame(checks)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report_df.to_csv(REPORT_PATH, index=False, encoding="utf-8-sig")

    print("=" * 90)
    print("대형폐기물 수수료 검토 데이터 자동 검증 결과")
    print("=" * 90)
    print(report_df.to_string(index=False))
    all_pass = all(c["판정"] == "PASS" for c in checks)
    print(f"\n검증 보고서 저장: {REPORT_PATH}")
    print(f"최종 판정: {'전체 통과 (ALL PASS)' if all_pass else '실패 항목 존재'}")
    if not all_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
