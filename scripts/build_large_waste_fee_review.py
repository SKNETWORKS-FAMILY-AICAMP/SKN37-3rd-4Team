# -*- coding: utf-8 -*-
"""
대형폐기물 수거 수수료 검토본 및 서비스 조회 후보 데이터셋 생성 스크립트

원칙:
1. 원본 CSV(data/raw/price/large_waste_fees.csv)는 절대 수정하지 않습니다.
2. 원본 23,499개 행과 모든 원본 컬럼 값을 변경 없이 보존합니다.
3. 동일 조건(시도·시군구·대형폐기물명·구분·규격) 내 가격 충돌 그룹(574개)과
   시점·출처 차이 그룹은 자동 대표 선정 및 서비스 후보에서 제외합니다.
4. 완전 동일·동일가격·동일출처 중복 그룹은 첫 행만 대표로 유지해 조회 키 중복을 방지합니다.
5. 유무료여부('유료'/'무료')와 수수료 값의 정합성을 함께 검증합니다.

실행:
    python scripts/build_large_waste_fee_review.py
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
REVIEWED_OUTPUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "price" / "large_waste_fees_reviewed.csv"
)
CANDIDATES_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "large_waste_fees_service_candidates.csv"
)

GROUP_COLUMNS = [
    "시도명",
    "시군구명",
    "대형폐기물명",
    "대형폐기물구분명",
    "대형폐기물규격",
]

SOURCE_COLUMNS = [
    "데이터기준일자",
    "제공기관코드",
    "제공기관명",
]


def read_csv_safely(path: Path) -> pd.DataFrame:
    for enc in ("cp949", "utf-8-sig", "utf-8"):
        try:
            return pd.read_csv(path, encoding=enc, dtype=str, keep_default_na=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"지원하는 인코딩으로 CSV를 읽을 수 없습니다: {path}")


def parse_fee_value(val: str) -> int | None:
    text = (val or "").strip().replace(",", "")
    if not text:
        return None
    try:
        num = float(text)
    except ValueError:
        return None
    if num < 0 or not num.is_integer():
        return None
    return int(num)


def main() -> None:
    if not RAW_PATH.exists():
        raise FileNotFoundError(f"원본 CSV를 찾을 수 없습니다: {RAW_PATH}")

    raw_df = read_csv_safely(RAW_PATH)
    original_columns = list(raw_df.columns)

    df = raw_df.copy()
    df["원본행번호_검토용"] = range(1, len(df) + 1)

    norm_keys = df[GROUP_COLUMNS].apply(lambda col: col.astype(str).str.strip())
    df["_group_key"] = list(norm_keys.itertuples(index=False, name=None))

    dup_type_by_idx: dict[int, str] = {}
    status_by_idx: dict[int, str] = {}
    allow_by_idx: dict[int, bool] = {}
    rep_by_idx: dict[int, bool] = {}
    reason_by_idx: dict[int, str] = {}
    group_rows_by_idx: dict[int, str] = {}

    detail_records: list[dict[str, Any]] = []

    for g_id, (key_tuple, grp) in enumerate(df.groupby("_group_key", sort=False), start=1):
        row_nos = [int(x) for x in grp["원본행번호_검토용"].tolist()]
        row_nos_str = ",".join(str(x) for x in row_nos)

        if len(grp) == 1:
            idx = grp.index[0]
            fee_val = parse_fee_value(grp.loc[idx, "수수료"])
            ym = str(grp.loc[idx, "유무료여부"]).strip()
            valid_fee = (
                fee_val is not None
                and ((ym == "유료" and fee_val > 0) or (ym == "무료" and fee_val == 0))
            )
            dup_type_by_idx[idx] = "단일행"
            group_rows_by_idx[idx] = row_nos_str
            if valid_fee:
                status_by_idx[idx] = "중복 충돌 미발견"
                allow_by_idx[idx] = True
                rep_by_idx[idx] = True
                reason_by_idx[idx] = "동일 조건 그룹 내 단일 행이며 유무료·수수료 정합성 확인"
            else:
                status_by_idx[idx] = "수동 확인 필요"
                allow_by_idx[idx] = False
                rep_by_idx[idx] = False
                reason_by_idx[idx] = "수수료 값 또는 유무료여부 정합성 확인 필요"
            continue

        fees = {str(x).strip() for x in grp["수수료"].tolist()}
        sources = {
            tuple(str(grp.loc[i, c]).strip() for c in SOURCE_COLUMNS)
            for i in grp.index
        }

        if len(fees) > 1:
            cls_name = (
                "시점 및 출처별 가격 차이" if len(sources) > 1 else "동일 기준 가격 충돌"
            )
            for idx in grp.index:
                dup_type_by_idx[idx] = cls_name
                status_by_idx[idx] = cls_name
                allow_by_idx[idx] = False
                rep_by_idx[idx] = False
                reason_by_idx[idx] = (
                    f"{cls_name} 그룹({len(grp)}행)으로 충돌 해소 전 서비스 조회 제외"
                )
                group_rows_by_idx[idx] = row_nos_str
        elif len(sources) > 1:
            cls_name = "가격 동일, 시점·출처 상이"
            for idx in grp.index:
                dup_type_by_idx[idx] = cls_name
                status_by_idx[idx] = "시점 및 출처 차이"
                allow_by_idx[idx] = False
                rep_by_idx[idx] = False
                reason_by_idx[idx] = "가격은 동일하나 기준일 또는 제공기관이 달라 수동 확인 전 제외"
                group_rows_by_idx[idx] = row_nos_str
        else:
            cls_name = "동일 기준·동일 가격 중복"
            for pos, idx in enumerate(grp.index):
                dup_type_by_idx[idx] = cls_name
                group_rows_by_idx[idx] = row_nos_str
                if pos == 0:
                    status_by_idx[idx] = "중복 충돌 미발견 (동일중복 대표)"
                    allow_by_idx[idx] = True
                    rep_by_idx[idx] = True
                    reason_by_idx[idx] = "동일 조건·동일 가격·동일 출처 완전 중복 그룹 첫 행 대표"
                else:
                    status_by_idx[idx] = "동일 중복 비대표"
                    allow_by_idx[idx] = False
                    rep_by_idx[idx] = False
                    reason_by_idx[idx] = "동일 조건·동일 가격·동일 출처 중복 비대표 행(조회 제외)"

        detail_records.append(
            {
                "중복그룹ID": g_id,
                "분류유형": cls_name,
                "시도명": key_tuple[0],
                "시군구명": key_tuple[1],
                "대형폐기물명": key_tuple[2],
                "대형폐기물구분명": key_tuple[3],
                "대형폐기물규격": key_tuple[4],
                "행수": len(grp),
                "수수료목록": " | ".join(sorted(fees)),
                "원본행번호목록": row_nos_str,
            }
        )

    reviewed_df = df[original_columns].copy()
    reviewed_df["원본행번호_검토용"] = df["원본행번호_검토용"]
    reviewed_df["중복검토유형"] = [dup_type_by_idx[i] for i in df.index]
    reviewed_df["검토상태"] = [status_by_idx[i] for i in df.index]
    reviewed_df["서비스조회허용"] = [allow_by_idx[i] for i in df.index]
    reviewed_df["대표행여부"] = [rep_by_idx[i] for i in df.index]
    reviewed_df["대표후보근거"] = [reason_by_idx[i] for i in df.index]
    reviewed_df["검토그룹행번호"] = [group_rows_by_idx[i] for i in df.index]

    candidates_df = reviewed_df[reviewed_df["서비스조회허용"]].copy()

    DETAIL_INSPECT_PATH.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(detail_records).to_csv(
        DETAIL_INSPECT_PATH, index=False, encoding="utf-8-sig"
    )
    REVIEWED_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    reviewed_df.to_csv(REVIEWED_OUTPUT_PATH, index=False, encoding="utf-8-sig")
    candidates_df.to_csv(CANDIDATES_OUTPUT_PATH, index=False, encoding="utf-8-sig")

    print(
        f"검토 완료: 원본 {len(raw_df)}행 -> 검토본 {len(reviewed_df)}행 / "
        f"서비스 후보 {len(candidates_df)}행 (중복 그룹 {len(detail_records)}개)"
    )
    print("검토상태 분포:", reviewed_df["검토상태"].value_counts().to_dict())


if __name__ == "__main__":
    main()
