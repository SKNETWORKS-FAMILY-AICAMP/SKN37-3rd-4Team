# -*- coding: utf-8 -*-
"""
납부필증 가격 검토본 및 서비스 조회 후보 데이터셋 생성 스크립트

원칙:
1. 원본 CSV(data/raw/price/payment_certificate_prices.csv)는 절대 수정하지 않습니다.
2. 종량제봉투와 다른 납부필증 고유 컬럼(조건 4개, 가격 20개)과 중복 패턴을 그대로 반영합니다.
3. 원본 342개 행과 모든 원본 컬럼 값을 변경 없이 보존합니다.
4. 시점·출처 차이, 읍·면별 관리부서 다중 등록(장수군), 용량 분리 기재(부산 서구),
   0원 포함 보완 후보(군포시), 전 용량 0원 행은 수동 확인 전 일반 서비스 후보에서 제외합니다.
5. 0원 및 공란은 무료로 해석하지 않고 원본값 그대로 유지합니다.

실행:
    python scripts/build_payment_certificate_price_review.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_PATH = PROJECT_ROOT / "data" / "raw" / "price" / "payment_certificate_prices.csv"
DETAIL_INSPECT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "납부필증_중복분류상세.csv"
)

RECLASS_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "납부필증_중복재분류결과.csv"
)
REVIEWED_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "payment_certificate_prices_reviewed.csv"
)
CANDIDATES_OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "payment_certificate_prices_service_candidates.csv"
)

GROUP_COLUMNS = [
    "시도명",
    "시군구명",
    "납부필증사용대상",
    "납부필증유형",
]

SOURCE_COLUMNS = [
    "데이터기준일자",
    "제공기관명",
    "제공기관코드",
    "관리부서명",
    "관리부서전화번호",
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


def fmt_num(value: float) -> str:
    return str(int(value)) if value.is_integer() else str(value)


def get_positive_price_columns(row: pd.Series, price_cols: list[str]) -> list[str]:
    """해당 행에서 0보다 큰 양수 가격이 기록된 용량 컬럼 목록을 반환합니다."""
    positive_cols: list[str] = []
    for col in price_cols:
        num = parse_price(row.get(col, ""))
        if num is not None and num > 0:
            positive_cols.append(col)
    return positive_cols


def unique_values(series: pd.Series) -> list[str]:
    out: list[str] = []
    for value in series:
        text = clean_text(value)
        if text and text not in out:
            out.append(text)
    return out


def build_region_and_text_note(row: pd.Series) -> str:
    """지역명, 제공기관명, 문자열 잘림 등 후속 확인이 필요한 참고 사항을 기록합니다."""
    notes: list[str] = []
    sido = clean_text(row.get("시도명", ""))
    sigungu = clean_text(row.get("시군구명", ""))
    provider = clean_text(row.get("제공기관명", ""))
    raw_target = str(row.get("납부필증사용대상", ""))

    if sigungu == "없음":
        notes.append("시군구명='없음' 표기 확인 필요")
    if sido == "강원도":
        notes.append("구 시도명('강원도') 표기 확인 필요")
    if sido == "전남광주통합특별시":
        notes.append("시도명 '전남광주통합특별시' 통합 표기 확인 필요")
    if sigungu and sigungu != "없음" and provider and sigungu not in provider:
        notes.append(f"시군구명('{sigungu}')과 제공기관명('{provider}') 상이 확인 필요")
    if raw_target != raw_target.strip():
        notes.append("납부필증사용대상 원본 앞뒤 공백 포함")
    if raw_target.count("(") > raw_target.count(")"):
        notes.append("납부필증사용대상 괄호 미완결(원본 잘림 가능성) 확인 필요")

    return " / ".join(notes)


def classify_duplicate_group(
    group: pd.DataFrame, group_number: int, price_cols: list[str]
) -> tuple[dict[str, Any], int | None]:
    """
    납부필증 중복 그룹(2행 이상)의 가격·출처·관리부서·용량 포함관계를 분석합니다.
    반환: (재분류 요약 dict, 유일 포함관계 대표 후보 원본행번호 또는 None)
    """
    first = group.iloc[0]
    group_id = f"PC_REVIEW_{group_number:03d}"

    dates = unique_values(group["데이터기준일자"])
    providers = unique_values(group["제공기관명"])
    provider_codes = unique_values(group["제공기관코드"])
    departments = unique_values(group["관리부서명"])

    same_date = len(dates) <= 1
    same_provider = len(providers) <= 1 and len(provider_codes) <= 1
    same_source_basis = same_date and same_provider
    same_department = len(departments) <= 1

    # 동일 용량 양수 가격 충돌 확인
    conflicts: list[str] = []
    for col in price_cols:
        pos_vals = sorted(
            {
                float(num)
                for num in (parse_price(v) for v in group[col])
                if num is not None and num > 0
            }
        )
        if len(pos_vals) >= 2:
            conflicts.append(f"{col}=" + ", ".join(fmt_num(x) for x in pos_vals))

    # 가격 패턴 동일 여부
    patterns = [
        tuple(clean_text(row.get(c, "")) for c in price_cols)
        for _, row in group.iterrows()
    ]
    same_pattern = len(set(patterns)) == 1

    # 행별 양수 용량 집합 및 가격
    pos_sets_by_rno: dict[int, set[str]] = {}
    pos_prices_by_rno: dict[int, dict[str, float]] = {}
    for _, row in group.iterrows():
        rno = int(row["원본행번호_검토용"])
        pcols = get_positive_price_columns(row, price_cols)
        pos_sets_by_rno[rno] = set(pcols)
        pos_prices_by_rno[rno] = {
            c: float(parse_price(row[c]))  # type: ignore[arg-type]
            for c in pcols
        }

    # 포함관계 기반 유일 최대 양수 용량 행 탐색
    rep_candidates: list[int] = []
    if not conflicts and same_source_basis:
        for rno, s_rep in pos_sets_by_rno.items():
            if not s_rep:
                continue
            covers_all = all(
                s_other.issubset(s_rep)
                and all(
                    pos_prices_by_rno[rno][c] == pos_prices_by_rno[other][c]
                    for c in s_other
                )
                for other, s_other in pos_sets_by_rno.items()
                if other != rno
            )
            strictly_larger = all(
                len(s_rep) > len(s_other)
                for other, s_other in pos_sets_by_rno.items()
                if other != rno
            )
            if covers_all and strictly_larger:
                rep_candidates.append(rno)

    rep_rno = rep_candidates[0] if len(rep_candidates) == 1 else None

    if conflicts and same_source_basis:
        reclass_type = "동일기준_가격충돌"
        action = "원본확인필수_통합금지"
        reason = "동일 기준일·제공기관 내에서 같은 용량의 양수 가격이 다릅니다."
    elif conflicts and not same_source_basis:
        reclass_type = "시점및출처별_가격차이"
        action = "기준일출처별분리보존"
        reason = "같은 용량의 가격 차이가 있으나 기준일 또는 제공기관이 다릅니다."
    elif same_pattern and not same_source_basis:
        if len(dates) > 1 and not same_provider:
            reclass_type = "가격동일_기준일및출처상이"
        elif len(dates) > 1:
            reclass_type = "가격동일_기준일상이"
        else:
            reclass_type = "가격동일_출처상이"
        action = "출처메타데이터별도보존"
        reason = "가격 패턴은 같지만 기준일 또는 제공기관 정보가 다릅니다."
    elif same_pattern and same_source_basis:
        if not same_department:
            reclass_type = "동일기준_관리부서상이_완전동일가격"
            action = "관리부서확인후대표검토"
            reason = (
                "가격·기준일·제공기관은 동일하지만 관리부서명(읍·면 등)이 서로 다릅니다. "
                "임의 삭제 없이 확인 전 조회에서 제외합니다."
            )
        else:
            reclass_type = "완전동일_중복후보"
            action = "원본확인후중복처리검토"
            reason = "가격 패턴과 출처·기준일·관리부서 정보가 모두 동일합니다."
    elif same_source_basis:
        if rep_rno is not None:
            reclass_type = "동일기준_용량별보완후보"
            action = "원본확인후용량별보완검토"
            reason = (
                "동일 기준 내에서 한 행이 타 행의 양수 용량을 포함하며 충돌이 없습니다 "
                "(0원 행 포함 여부 확인 필요)."
            )
        else:
            reclass_type = "동일기준_용량분리기재"
            action = "수동확인후용량병합여부결정"
            reason = (
                "동일 기준 내에서 서로 다른 용량이 별도 행에 분리 기재되어 있어 "
                "단일 대표 행 선정 시 일부 용량이 누락됩니다."
            )
    else:
        reclass_type = "시점및출처상이_가격패턴차이"
        action = "기준일출처별분리보존"
        reason = "가격 패턴과 기준일 또는 제공기관 정보가 모두 다릅니다."

    detail_cols = [
        c
        for c in ["원본행번호_검토용"] + GROUP_COLUMNS + SOURCE_COLUMNS + price_cols
        if c in group.columns
    ]
    row_details = [
        {c: clean_text(row[c]) for c in detail_cols} for _, row in group.iterrows()
    ]

    union_sizes = set().union(*pos_sets_by_rno.values()) if pos_sets_by_rno else set()

    summary_row = {
        "그룹ID": group_id,
        **{col: clean_text(first.get(col, "")) for col in GROUP_COLUMNS},
        "중복행수": len(group),
        "원본행번호목록": ", ".join(str(x) for x in group["원본행번호_검토용"].tolist()),
        "기준일목록": " / ".join(dates),
        "제공기관목록": " / ".join(providers),
        "제공기관코드목록": " / ".join(provider_codes),
        "관리부서목록": " / ".join(departments),
        "기준일동일여부": "예" if same_date else "아니오",
        "제공기관동일여부": "예" if same_provider else "아니오",
        "관리부서동일여부": "예" if same_department else "아니오",
        "동일용량가격충돌": " / ".join(conflicts),
        "가격충돌용량수": len(conflicts),
        "양수가격용량합집합": ", ".join(c for c in price_cols if c in union_sizes),
        "가격패턴동일여부": "예" if same_pattern else "아니오",
        "재분류유형": reclass_type,
        "권고처리": action,
        "판정근거": reason,
        "자동통합여부": "아니오",
        "0값처리주의": "0을 무료로 단정하지 않음. 원본값 보존 후 의미 확인",
        "행별상세_JSON": json.dumps(row_details, ensure_ascii=False),
    }
    return summary_row, rep_rno


def build_payment_review_datasets() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """납부필증 원본 CSV로부터 재분류 요약, 검토본, 서비스 후보 데이터프레임을 생성합니다."""
    if not RAW_PATH.exists():
        raise FileNotFoundError(f"원본 CSV를 찾을 수 없습니다: {RAW_PATH}")

    raw_df = read_csv_safely(RAW_PATH)
    original_columns = list(raw_df.columns)

    missing_group_cols = [c for c in GROUP_COLUMNS if c not in original_columns]
    if missing_group_cols:
        raise ValueError(f"원본 CSV에 필수 조건 컬럼이 없습니다: {missing_group_cols}")

    price_cols = [c for c in PRICE_COLUMNS if c in original_columns]
    if len(price_cols) != len(PRICE_COLUMNS):
        raise ValueError(
            f"예상된 가격 컬럼과 다릅니다: {set(PRICE_COLUMNS) ^ set(price_cols)}"
        )

    work_df = raw_df.copy()
    work_df["원본행번호_검토용"] = range(2, len(work_df) + 2)

    # 비교용 공백 정리 키로 그룹핑 (원본 컬럼 값은 수정하지 않음)
    trimmed = work_df.copy()
    for col in GROUP_COLUMNS:
        trimmed[col] = trimmed[col].map(clean_text)

    grouped = trimmed.groupby(GROUP_COLUMNS, dropna=False, sort=False)

    reclass_rows: list[dict[str, Any]] = []
    row_meta_map: dict[int, dict[str, Any]] = {}
    group_counter = 0

    for _, group in grouped:
        if len(group) < 2:
            continue
        group_counter += 1
        summary_row, rep_rno = classify_duplicate_group(group, group_counter, price_cols)
        reclass_rows.append(summary_row)

        for rno in group["원본행번호_검토용"].tolist():
            row_meta_map[int(rno)] = {
                "그룹ID": summary_row["그룹ID"],
                "재분류유형": summary_row["재분류유형"],
                "원본행번호목록": summary_row["원본행번호목록"],
                "동일용량가격충돌": summary_row["동일용량가격충돌"],
                "판정근거": summary_row["판정근거"],
                "대표후보행번호": rep_rno,
            }

    # 기존 납부필증_중복분류상세.csv가 있으면 행 집합 일치 여부 확인
    if DETAIL_INSPECT_PATH.exists():
        det_df = read_csv_safely(DETAIL_INSPECT_PATH)
        det_rnos = {int(x) for x in det_df["원본행번호"] if clean_text(x)}
        if det_rnos != set(row_meta_map.keys()):
            raise ValueError(
                f"기존 납부필증_중복분류상세.csv와 중복 행 집합이 다릅니다: "
                f"기존={len(det_rnos)}, 현재={len(row_meta_map)}"
            )

    reclass_df = pd.DataFrame(reclass_rows)

    review_records: list[dict[str, Any]] = []
    for _, row in work_df.iterrows():
        rno = int(row["원본행번호_검토용"])
        pos_cols = get_positive_price_columns(row, price_cols)
        pos_count = len(pos_cols)
        note = build_region_and_text_note(row)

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
            rep_rno = meta["대표후보행번호"]

            if pos_count == 0:
                status = "양수 가격 없음"
                service_allowed = "아니오"
                is_rep = "아니오"
                rep_reason = "중복 그룹 내 양수 가격 미보유(전 용량 0원) 행으로 조회 제외"
            elif dup_type == "동일기준_가격충돌":
                status = "동일 기준 가격 충돌"
                service_allowed = "아니오"
                is_rep = "아니오"
                rep_reason = (
                    f"동일 기준 내 가격 충돌({meta['동일용량가격충돌']}) 미해결로 조회 제외"
                )
            elif dup_type == "동일기준_용량별보완후보":
                if rep_rno is not None and rno == rep_rno:
                    status = "용량별 보완 대표 후보"
                    service_allowed = "아니오"
                    is_rep = "예"
                    rep_reason = (
                        f"동일 기준 내 타 행의 양수 용량을 포함하며 최다 용량({pos_count}개) 보유 "
                        "(0원 행 포함 그룹으로 수동 확인 전 일반 조회 제외)"
                    )
                else:
                    status = "용량별 보완 비대표 후보"
                    service_allowed = "아니오"
                    is_rep = "아니오"
                    rep_reason = "대표 후보에 포함되는 부분 행으로 조회 제외"
            elif dup_type in {
                "가격동일_기준일및출처상이",
                "가격동일_기준일상이",
                "가격동일_출처상이",
                "시점및출처별_가격차이",
                "시점및출처상이_가격패턴차이",
            }:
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
                rep_reason = f"{dup_type}: {meta['판정근거']}"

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
            f"{note} / 0값 무료 해석 금지".strip(" /")
            if note
            else "0값 무료 해석 금지"
        )
        review_records.append(record)

    reviewed_df = pd.DataFrame(review_records)
    candidates_df = reviewed_df[reviewed_df["서비스조회허용"] == "예"].copy()
    return reclass_df, reviewed_df, candidates_df


def main() -> None:
    reclass_df, reviewed_df, candidates_df = build_payment_review_datasets()

    RECLASS_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REVIEWED_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    reclass_df.to_csv(RECLASS_OUTPUT_PATH, index=False, encoding="utf-8-sig")
    reviewed_df.to_csv(REVIEWED_OUTPUT_PATH, index=False, encoding="utf-8-sig")
    candidates_df.to_csv(CANDIDATES_OUTPUT_PATH, index=False, encoding="utf-8-sig")

    print("=" * 80)
    print("납부필증 가격 검토본 및 서비스 후보 생성 완료")
    print("=" * 80)
    print(f"원본 파일(무수정): {RAW_PATH}")
    print(f"중복 재분류 저장: {RECLASS_OUTPUT_PATH} ({len(reclass_df)}그룹)")
    print(f"검토본 저장: {REVIEWED_OUTPUT_PATH} ({len(reviewed_df)}행)")
    print(f"서비스 후보 저장: {CANDIDATES_OUTPUT_PATH} ({len(candidates_df)}행)")

    print("\n[중복 재분류 유형별 그룹 수]")
    print(reclass_df["재분류유형"].value_counts().to_string())

    print("\n[검토상태별 행 수]")
    print(reviewed_df["검토상태"].value_counts().to_string())

    print("\n[서비스조회허용 여부]")
    print(reviewed_df["서비스조회허용"].value_counts().to_string())


if __name__ == "__main__":
    main()
