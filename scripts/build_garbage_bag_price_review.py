# -*- coding: utf-8 -*-
"""
종량제봉투 가격 검토본 및 서비스 조회 후보 데이터셋 생성 스크립트

원칙:
1. 원본 CSV(data/raw/price/garbage_bag_prices.csv)는 절대 수정하지 않습니다.
2. 원본 667개 행과 모든 원본 컬럼 값을 그대로 보존합니다.
3. 기존 중복 재분류 결과(26개 그룹, 54행)와의 행 번호 및 조건 일치를 먼저 검증합니다.
4. 가격 충돌 그룹 및 수동 확인 전 보완 후보·시점/출처 차이 그룹은 일반 서비스 후보에서 제외합니다.
5. 0원 및 공란은 무료로 해석하지 않고 원본값 그대로 유지합니다.

실행:
    python scripts/build_garbage_bag_price_review.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_PATH = PROJECT_ROOT / "data" / "raw" / "price" / "garbage_bag_prices.csv"
RECLASS_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "종량제봉투_중복재분류결과.csv"
)

REVIEWED_OUTPUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "price" / "garbage_bag_prices_reviewed.csv"
)
CANDIDATES_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "garbage_bag_prices_service_candidates.csv"
)

GROUP_COLUMNS = [
    "시도명",
    "시군구명",
    "종량제봉투종류",
    "종량제봉투처리방식",
    "종량제봉투용도",
    "종량제봉투사용대상",
]

PRICE_COLUMNS = [
    "1ℓ가격",
    "1.5ℓ가격",
    "2ℓ가격",
    "2.5ℓ가격",
    "3ℓ가격",
    "5ℓ가격",
    "10ℓ가격",
    "20ℓ가격",
    "30ℓ가격",
    "50ℓ가격",
    "60ℓ가격",
    "75ℓ가격",
    "100ℓ가격",
    "120ℓ가격",
    "125ℓ가격",
]

TIME_SOURCE_DIFF_TYPES = {
    "시점및출처상이_가격패턴차이",
    "가격동일_기준일상이",
    "가격동일_출처상이",
    "시점및출처별_가격차이",
    "시점별_가격차이",
    "출처별_가격차이",
    "시점상이_가격패턴차이",
    "출처상이_가격패턴차이",
}


def read_csv_safely(path: Path) -> pd.DataFrame:
    """여러 인코딩을 순서대로 시도해 CSV를 문자열 원형 그대로 읽습니다."""
    errors: list[str] = []
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            return pd.read_csv(path, encoding=enc, dtype=str, keep_default_na=False)
        except UnicodeDecodeError as exc:
            errors.append(f"{enc}: {exc}")
    raise RuntimeError(f"CSV 인코딩 판독 실패: {path}\n" + "\n".join(errors))


def clean_text(value: Any) -> str:
    """비교용 문자열 정리(원본 컬럼 값 자체는 변경하지 않음)."""
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def parse_price(value: Any) -> float | None:
    """가격 문자열을 숫자로 파싱합니다. 빈 문자열/비숫자는 None을 반환합니다."""
    text = clean_text(value).replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def get_positive_price_columns(row: pd.Series, price_cols: list[str]) -> list[str]:
    """해당 행에서 0보다 큰 양수 가격이 기록된 용량 컬럼 목록을 반환합니다."""
    positive_cols: list[str] = []
    for col in price_cols:
        num = parse_price(row.get(col, ""))
        if num is not None and num > 0:
            positive_cols.append(col)
    return positive_cols


def parse_row_numbers(row_list_text: str) -> list[int]:
    """쉼표로 구분된 원본행번호 문자열을 정수 리스트로 파싱합니다."""
    return [int(part.strip()) for part in row_list_text.split(",") if part.strip()]


def build_region_note(row: pd.Series) -> str:
    """지역명·제공기관 표기상 후속 확인이 필요한 특이사항을 기록합니다."""
    notes: list[str] = []
    sido = clean_text(row.get("시도명", ""))
    sigungu = clean_text(row.get("시군구명", ""))
    provider = clean_text(row.get("제공기관명", ""))

    if sigungu == "없음":
        notes.append("시군구명='없음' 표기 확인 필요")
    if sido == "강원도":
        notes.append("구 시도명('강원도') 표기 확인 필요")
    if sido == "전남광주통합특별시":
        notes.append("시도명 '전남광주통합특별시' 통합 표기 확인 필요")
    if sigungu and sigungu != "없음" and provider and sigungu not in provider:
        notes.append(f"시군구명('{sigungu}')과 제공기관명('{provider}') 상이 확인 필요")

    return " / ".join(notes)


def select_complementary_representative(
    group_rows: pd.DataFrame, price_cols: list[str]
) -> tuple[int | None, str]:
    """
    동일기준_용량별보완후보 그룹에서 다른 행의 양수 용량을 모두 포함하고
    공통 양수 용량 가격이 일치하는 유일한 최대 용량 보유 행을 대표 후보로 선정합니다.
    """
    row_positive_sets: dict[int, set[str]] = {}
    row_positive_prices: dict[int, dict[str, float]] = {}

    for _, row in group_rows.iterrows():
        rno = int(row["원본행번호_검토용"])
        pos_cols = get_positive_price_columns(row, price_cols)
        row_positive_sets[rno] = set(pos_cols)
        row_positive_prices[rno] = {
            col: float(parse_price(row[col]))  # type: ignore[arg-type]
            for col in pos_cols
        }

    candidates: list[int] = []
    for rno, s_rep in row_positive_sets.items():
        if not s_rep:
            continue
        covers_all = True
        for other_rno, s_other in row_positive_sets.items():
            if other_rno == rno:
                continue
            if not s_other.issubset(s_rep):
                covers_all = False
                break
            if any(
                row_positive_prices[rno][col] != row_positive_prices[other_rno][col]
                for col in s_other
            ):
                covers_all = False
                break
        if covers_all and all(
            len(s_rep) > len(s_other)
            for other_rno, s_other in row_positive_sets.items()
            if other_rno != rno
        ):
            candidates.append(rno)

    if len(candidates) == 1:
        rep_rno = candidates[0]
        return (
            rep_rno,
            f"동일 기준 내 타 행의 양수 가격 용량을 모두 포함하며 최다 용량({len(row_positive_sets[rep_rno])}개) 보유 (수동 확인 전 일반 조회 제외)",
        )
    return None, "유일한 용량별 보완 대표 후보를 특정할 수 없어 수동 확인 필요"


def verify_raw_and_reclass_alignment(
    raw_df: pd.DataFrame, reclass_df: pd.DataFrame
) -> dict[int, dict[str, Any]]:
    """
    원본 CSV와 기존 재분류 결과 CSV 간의 행 번호·조건·출처·가격 정합성을 검증하고
    원본행번호별 재분류 메타데이터 맵을 반환합니다.
    """
    missing_group_cols = [c for c in GROUP_COLUMNS if c not in raw_df.columns]
    if missing_group_cols:
        raise ValueError(f"원본 CSV에 필수 조건 컬럼이 없습니다: {missing_group_cols}")

    raw_grouped_rows: dict[tuple[str, ...], list[int]] = {}
    raw_trimmed = raw_df.copy()
    for col in GROUP_COLUMNS:
        raw_trimmed[col] = raw_trimmed[col].map(clean_text)

    for key, grp in raw_trimmed.groupby(GROUP_COLUMNS, dropna=False, sort=False):
        if len(grp) >= 2:
            key_tuple = key if isinstance(key, tuple) else (str(key),)
            raw_grouped_rows[key_tuple] = grp["원본행번호_검토용"].tolist()

    row_meta_map: dict[int, dict[str, Any]] = {}
    reclass_keys_seen: set[tuple[str, ...]] = set()

    for _, r_row in reclass_df.iterrows():
        key_tuple = tuple(clean_text(r_row[col]) for col in GROUP_COLUMNS)
        reclass_keys_seen.add(key_tuple)

        if key_tuple not in raw_grouped_rows:
            raise ValueError(
                f"재분류 결과의 그룹 조건이 원본 CSV 중복 그룹과 일치하지 않습니다: {key_tuple}"
            )

        reclass_rnos = parse_row_numbers(clean_text(r_row["원본행번호목록"]))
        raw_rnos = raw_grouped_rows[key_tuple]
        if sorted(reclass_rnos) != sorted(raw_rnos):
            raise ValueError(
                f"그룹 {r_row['그룹ID']}의 행 번호 불일치: "
                f"원본={raw_rnos}, 재분류={reclass_rnos}"
            )

        # 행별상세_JSON과 원본 CSV 실제 값 대조
        details = json.loads(r_row["행별상세_JSON"])
        detail_by_rno = {int(item["원본행번호"]): item for item in details}
        if set(detail_by_rno.keys()) != set(raw_rnos):
            raise ValueError(
                f"그룹 {r_row['그룹ID']}의 행별상세_JSON 행 번호 불일치"
            )

        for rno in raw_rnos:
            if rno in row_meta_map:
                raise ValueError(f"중복 행 번호가 여러 그룹에 포함됨: {rno}")
            raw_record = raw_df.loc[raw_df["원본행번호_검토용"] == rno].iloc[0]
            json_record = detail_by_rno[rno]
            for check_col in GROUP_COLUMNS + ["데이터기준일자", "제공기관코드", "제공기관명"]:
                if clean_text(raw_record.get(check_col, "")) != clean_text(
                    json_record.get(check_col, "")
                ):
                    raise ValueError(
                        f"행 {rno} 컬럼 '{check_col}' 불일치: "
                        f"원본='{raw_record.get(check_col, '')}', "
                        f"재분류='{json_record.get(check_col, '')}'"
                    )

            row_meta_map[rno] = {
                "그룹ID": clean_text(r_row["그룹ID"]),
                "재분류유형": clean_text(r_row["재분류유형"]),
                "원본행번호목록": ", ".join(str(x) for x in raw_rnos),
                "동일용량가격충돌": clean_text(r_row.get("동일용량가격충돌", "")),
                "판정근거": clean_text(r_row.get("판정근거", "")),
            }

    if set(raw_grouped_rows.keys()) != reclass_keys_seen:
        diff = set(raw_grouped_rows.keys()) ^ reclass_keys_seen
        raise ValueError(f"원본 CSV와 재분류 결과의 중복 그룹 집합이 다릅니다: {diff}")

    return row_meta_map


def build_review_datasets() -> tuple[pd.DataFrame, pd.DataFrame]:
    """원본 CSV와 재분류 결과를 결합해 검토본과 서비스 후보 데이터프레임을 생성합니다."""
    if not RAW_PATH.exists():
        raise FileNotFoundError(f"원본 CSV를 찾을 수 없습니다: {RAW_PATH}")
    if not RECLASS_PATH.exists():
        raise FileNotFoundError(
            f"재분류 결과 CSV를 찾을 수 없습니다: {RECLASS_PATH}"
        )

    raw_df = read_csv_safely(RAW_PATH)
    reclass_df = read_csv_safely(RECLASS_PATH)

    original_columns = list(raw_df.columns)
    price_cols = [c for c in PRICE_COLUMNS if c in original_columns]
    if not price_cols:
        raise ValueError("원본 CSV에서 가격 컬럼을 찾을 수 없습니다.")

    # 작업용 DataFrame에 원본행번호(CSV 2행부터) 부여하되 원본 컬럼 값은 그대로 유지
    work_df = raw_df.copy()
    work_df["원본행번호_검토용"] = range(2, len(work_df) + 2)

    row_meta_map = verify_raw_and_reclass_alignment(work_df, reclass_df)

    # 용량별 보완 후보 그룹별 대표 후보 판정
    comp_rep_map: dict[str, tuple[int | None, str]] = {}
    for _, r_row in reclass_df.iterrows():
        if clean_text(r_row["재분류유형"]) == "동일기준_용량별보완후보":
            gid = clean_text(r_row["그룹ID"])
            rnos = parse_row_numbers(clean_text(r_row["원본행번호목록"]))
            grp_rows = work_df[work_df["원본행번호_검토용"].isin(rnos)]
            comp_rep_map[gid] = select_complementary_representative(grp_rows, price_cols)

    # 각 행에 검토 컬럼 부여
    review_records: list[dict[str, Any]] = []
    for _, row in work_df.iterrows():
        rno = int(row["원본행번호_검토용"])
        pos_cols = get_positive_price_columns(row, price_cols)
        pos_count = len(pos_cols)
        region_note = build_region_note(row)

        if rno not in row_meta_map:
            dup_type = "단독행"
            group_id = ""
            group_rows_str = ""
            if pos_count > 0:
                status = "중복 충돌 미발견"
                service_allowed = "예"
                is_rep = "아니오"
                rep_reason = "단독 행(중복 그룹 없음)이며 양수 가격을 보유해 일반 서비스 조회 허용"
            else:
                status = "양수 가격 없음"
                service_allowed = "아니오"
                is_rep = "아니오"
                rep_reason = "모든 용량 가격이 0 이하/공란이므로 무료 단정 금지 원칙에 따라 조회 제외"
        else:
            meta = row_meta_map[rno]
            dup_type = meta["재분류유형"]
            group_id = meta["그룹ID"]
            group_rows_str = meta["원본행번호목록"]

            if pos_count == 0:
                status = "양수 가격 없음"
                service_allowed = "아니오"
                is_rep = "아니오"
                rep_reason = "중복 그룹 내 양수 가격 미보유 행으로 조회 제외"
            elif dup_type == "동일기준_가격충돌":
                status = "동일 기준 가격 충돌"
                service_allowed = "아니오"
                is_rep = "아니오"
                rep_reason = (
                    f"동일 기준 내 가격 충돌({meta['동일용량가격충돌']}) 미해결로 "
                    "서비스 조회 제외"
                )
            elif dup_type == "동일기준_용량별보완후보":
                rep_rno, comp_reason = comp_rep_map[group_id]
                if rep_rno is None:
                    status = "수동 확인 필요"
                    service_allowed = "아니오"
                    is_rep = "아니오"
                    rep_reason = comp_reason
                elif rno == rep_rno:
                    status = "용량별 보완 대표 후보"
                    service_allowed = "아니오"
                    is_rep = "예"
                    rep_reason = comp_reason
                else:
                    status = "용량별 보완 비대표 후보"
                    service_allowed = "아니오"
                    is_rep = "아니오"
                    rep_reason = (
                        f"대표 후보(원본행 {rep_rno})에 양수 용량이 포함되는 부분 행으로 "
                        "원본 보존 및 조회 제외"
                    )
            elif dup_type in TIME_SOURCE_DIFF_TYPES:
                status = "시점 및 출처 차이"
                service_allowed = "아니오"
                is_rep = "아니오"
                rep_reason = (
                    f"{dup_type}: 기준일 또는 제공기관 차이로 자동 대표 선정 금지, "
                    "수동 확인 전 서비스 조회 제외"
                )
            else:
                status = "수동 확인 필요"
                service_allowed = "아니오"
                is_rep = "아니오"
                rep_reason = f"미정의 중복유형({dup_type})으로 수동 확인 필요"

        record = {col: row[col] for col in original_columns}
        record["원본행번호_검토용"] = rno
        record["검토그룹ID"] = group_id
        record["중복검토유형"] = dup_type
        record["검토상태"] = status
        record["서비스조회허용"] = service_allowed
        record["대표행여부"] = is_rep
        record["대표후보근거"] = rep_reason
        record["검토그룹행번호"] = group_rows_str
        record["양수가격용량수"] = pos_count
        record["양수가격용량목록"] = ", ".join(pos_cols)
        record["비고_검토참고"] = (
            f"{region_note} / 0값 무료 해석 금지".strip(" /")
            if region_note
            else "0값 무료 해석 금지"
        )
        review_records.append(record)

    reviewed_df = pd.DataFrame(review_records)

    # 서비스 조회 허용 행만 별도 추출 (원본 컬럼 + 추적/신뢰 상태 메타데이터 유지)
    candidates_df = reviewed_df[reviewed_df["서비스조회허용"] == "예"].copy()

    return reviewed_df, candidates_df


def main() -> None:
    reviewed_df, candidates_df = build_review_datasets()

    REVIEWED_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    reviewed_df.to_csv(REVIEWED_OUTPUT_PATH, index=False, encoding="utf-8-sig")
    candidates_df.to_csv(CANDIDATES_OUTPUT_PATH, index=False, encoding="utf-8-sig")

    print("=" * 80)
    print("종량제봉투 가격 검토본 및 서비스 후보 생성 완료")
    print("=" * 80)
    print(f"원본 파일(무수정): {RAW_PATH}")
    print(f"재분류 참조 파일: {RECLASS_PATH}")
    print(f"검토본 저장: {REVIEWED_OUTPUT_PATH} ({len(reviewed_df)}행)")
    print(f"서비스 후보 저장: {CANDIDATES_OUTPUT_PATH} ({len(candidates_df)}행)")

    print("\n[검토상태별 행 수]")
    print(reviewed_df["검토상태"].value_counts().to_string())

    print("\n[서비스조회허용 여부]")
    print(reviewed_df["서비스조회허용"].value_counts().to_string())

    print("\n[용량별 보완 대표 후보 목록]")
    reps = reviewed_df[reviewed_df["대표행여부"] == "예"][
        ["원본행번호_검토용", "검토그룹ID", "시도명", "시군구명", "양수가격용량수", "검토그룹행번호"]
    ]
    print(reps.to_string(index=False))


if __name__ == "__main__":
    main()
