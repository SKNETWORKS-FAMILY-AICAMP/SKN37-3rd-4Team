# -*- coding: utf-8 -*-
"""
종량제봉투 중복 그룹 검토 결과 생성 스크립트

- 원본 CSV는 수정하지 않습니다.
- 중복분류상세 CSV를 읽어 중복 조건별 1행의 검토 결과 CSV를 생성합니다.
- 가격을 자동 통합하거나 중복 행을 삭제하지 않습니다.
- 가격 0은 무료로 단정하지 않고 원본값 그대로 보존합니다.

실행:
    python scripts/make_garbage_bag_duplicate_review.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "종량제봉투_중복분류상세.csv"
)

OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "price"
    / "inspection"
    / "종량제봉투_중복검토결과.csv"
)

# 동일한 중복 조건인지 판단하는 기준 컬럼
GROUP_COLUMNS = [
    "시도명",
    "시군구명",
    "종량제봉투종류",
    "종량제봉투처리방식",
    "종량제봉투용도",
    "종량제봉투사용대상",
]

# 출처 및 기준 차이를 확인하기 위한 컬럼
SOURCE_COLUMNS = [
    "데이터기준일자",
    "제공기관명",
    "제공기관코드",
    "관리부서명",
    "관리부서전화번호",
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


def read_csv_safely(path: Path) -> pd.DataFrame:
    """공공데이터 CSV에서 자주 사용하는 인코딩을 순서대로 시도합니다."""
    encodings = ["utf-8-sig", "cp949", "euc-kr", "utf-8"]

    last_error: Exception | None = None
    for encoding in encodings:
        try:
            return pd.read_csv(path, encoding=encoding, dtype=str)
        except UnicodeDecodeError as exc:
            last_error = exc

    raise RuntimeError(
        f"CSV 인코딩을 확인할 수 없습니다: {path}\n"
        f"마지막 오류: {last_error}"
    )


def clean_text(value: Any) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def price_as_number(value: Any) -> float | None:
    """가격값을 숫자로 변환합니다. 빈 값은 None으로 둡니다."""
    text = clean_text(value).replace(",", "")
    if text == "":
        return None

    try:
        return float(text)
    except ValueError:
        return None


def unique_values(values: pd.Series) -> list[str]:
    result: list[str] = []
    for value in values:
        text = clean_text(value)
        if text and text not in result:
            result.append(text)
    return result


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def inspect_group(group: pd.DataFrame, group_number: int) -> dict[str, Any]:
    first = group.iloc[0]
    result: dict[str, Any] = {
        "그룹ID": f"GB_DUP_{group_number:03d}",
    }

    # 지역 및 봉투 조건
    for column in GROUP_COLUMNS:
        result[column] = clean_text(first.get(column, ""))

    # 원본 행 번호와 분류 유형
    if "원본행번호" in group.columns:
        result["원본행번호목록"] = ", ".join(
            unique_values(group["원본행번호"])
        )
    else:
        result["원본행번호목록"] = ""

    result["중복행수"] = len(group)

    if "분류유형" in group.columns:
        classifications = unique_values(group["분류유형"])
    elif "유형" in group.columns:
        # 이전 버전 파일 호환
        classifications = unique_values(group["유형"])
    else:
        classifications = []

    result["분류유형"] = ", ".join(classifications)

    # 출처·기준일 목록
    source_summary: dict[str, list[str]] = {}
    for column in SOURCE_COLUMNS:
        if column in group.columns:
            values = unique_values(group[column])
        else:
            values = []
        source_summary[column] = values
        result[f"{column}목록"] = " / ".join(values)

    # 동일 용량에 서로 다른 양수 가격이 있는지 확인
    conflicts: list[str] = []
    price_patterns: list[tuple[float | None, ...]] = []

    for _, row in group.iterrows():
        pattern = tuple(
            price_as_number(row.get(column, ""))
            for column in PRICE_COLUMNS
            if column in group.columns
        )
        price_patterns.append(pattern)

    for column in PRICE_COLUMNS:
        if column not in group.columns:
            continue

        positive_values = set()
        for value in group[column]:
            number = price_as_number(value)
            if number is not None and number > 0:
                positive_values.add(number)

        if len(positive_values) >= 2:
            formatted = ", ".join(
                str(int(v)) if float(v).is_integer() else str(v)
                for v in sorted(positive_values)
            )
            conflicts.append(f"{column}={formatted}")

    result["가격충돌용량"] = " / ".join(conflicts)
    result["가격충돌용량수"] = len(conflicts)

    # 행별 가격과 출처를 남겨 나중에 원본과 대조할 수 있도록 함
    detail_columns = [
        column
        for column in (
            ["원본행번호"]
            + GROUP_COLUMNS
            + SOURCE_COLUMNS
            + PRICE_COLUMNS
        )
        if column in group.columns
    ]

    row_details = []
    for _, row in group[detail_columns].iterrows():
        row_details.append(
            {
                column: clean_text(row[column])
                for column in detail_columns
            }
        )

    result["행별상세_JSON"] = json_text(row_details)

    # 자동 삭제/통합 없이 검토 방향만 제안
    all_source_values_same = all(
        len(source_summary[column]) <= 1
        for column in SOURCE_COLUMNS
    )

    all_price_patterns_same = (
        len(set(price_patterns)) <= 1
    )

    if conflicts:
        recommendation = "원본확인필수_통합금지"
        reason = (
            "동일 용량에 서로 다른 양수 가격이 있습니다. "
            "공식 원본 또는 담당 기관 확인 전에는 통합하지 않습니다."
        )
    elif all_price_patterns_same:
        if all_source_values_same:
            recommendation = "완전중복후보_원본확인"
            reason = (
                "가격 패턴과 출처·기준일 정보가 동일합니다. "
                "원본 행 확인 후 중복 처리 여부를 결정합니다."
            )
        else:
            recommendation = "가격동일_출처정보보존"
            reason = (
                "가격 패턴은 같지만 출처 또는 기준일 정보가 다릅니다. "
                "출처 메타데이터를 보존합니다."
            )
    else:
        if all_source_values_same:
            recommendation = "용량별보완후통합검토"
            reason = (
                "동일 출처·기준일에서 가격 패턴이 다르고 "
                "동일 용량의 양수 가격 충돌은 발견되지 않았습니다. "
                "0의 의미와 원본을 확인한 뒤 용량별 보완을 검토합니다."
            )
        else:
            recommendation = "기준일출처별분리보존"
            reason = (
                "가격 패턴이 다르고 출처 또는 기준일도 다릅니다. "
                "서로 다른 자료로 보존하고 통합하지 않습니다."
            )

    result["자동통합여부"] = "아니오"
    result["검토권고"] = recommendation
    result["검토사유"] = reason
    result["0값처리주의"] = (
        "0을 무료로 단정하지 않음. 미제공·미등록 여부 확인 전 원본값 보존"
    )
    result["검토상태"] = "미검토"

    return result


def main() -> None:
    if not INPUT_PATH.exists():
        raise FileNotFoundError(
            "입력 파일을 찾을 수 없습니다.\n"
            f"확인한 경로: {INPUT_PATH}\n"
            "먼저 classify_price_duplicates.py를 실행해 "
            "종량제봉투_중복분류상세.csv를 생성했는지 확인하세요."
        )

    df = read_csv_safely(INPUT_PATH)

    missing_group_columns = [
        column for column in GROUP_COLUMNS if column not in df.columns
    ]
    if missing_group_columns:
        raise ValueError(
            "입력 파일에 중복 그룹 판별 컬럼이 없습니다: "
            + ", ".join(missing_group_columns)
        )

    existing_price_columns = [
        column for column in PRICE_COLUMNS if column in df.columns
    ]
    if not existing_price_columns:
        raise ValueError("가격 컬럼을 찾을 수 없습니다.")

    # 그룹 키의 공백 차이로 그룹이 나뉘지 않도록 비교용 문자열만 정리
    for column in GROUP_COLUMNS:
        df[column] = df[column].map(clean_text)

    grouped = df.groupby(
        GROUP_COLUMNS,
        dropna=False,
        sort=False,
    )

    review_rows = []
    for group_number, (_, group) in enumerate(grouped, start=1):
        if len(group) < 2:
            continue
        review_rows.append(inspect_group(group, group_number))

    review_df = pd.DataFrame(review_rows)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    review_df.to_csv(
        OUTPUT_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    print("=" * 90)
    print("종량제봉투 중복 검토 결과 생성 완료")
    print("=" * 90)
    print(f"입력 파일: {INPUT_PATH}")
    print(f"출력 파일: {OUTPUT_PATH}")
    print(f"중복 그룹 수: {len(review_df)}")

    if not review_df.empty:
        print("\n[검토 권고별 그룹 수]")
        print(
            review_df["검토권고"]
            .value_counts(dropna=False)
            .to_string()
        )

        print("\n[가격 충돌 그룹]")
        conflict_df = review_df[
            review_df["가격충돌용량수"] > 0
        ][
            GROUP_COLUMNS
            + ["원본행번호목록", "가격충돌용량"]
        ]
        if conflict_df.empty:
            print("없음")
        else:
            print(conflict_df.to_string(index=False))

    print("\n주의: 이 스크립트는 검토 결과만 생성하며 원본 가격을 수정하지 않습니다.")


if __name__ == "__main__":
    main()
