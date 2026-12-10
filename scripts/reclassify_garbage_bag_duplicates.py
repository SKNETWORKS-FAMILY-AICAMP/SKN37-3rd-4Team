# -*- coding: utf-8 -*-
"""
종량제봉투 중복 그룹 재분류 스크립트

목적
- 종량제봉투_중복분류상세.csv의 중복 그룹을 다시 검사합니다.
- 동일 기준의 가격 충돌과 시점/출처 차이에 따른 가격 차이를 구분합니다.
- 원본 CSV 및 기존 검토 결과 파일은 수정하지 않습니다.

실행
    python scripts/reclassify_garbage_bag_duplicates.py

출력
    data/processed/price/inspection/종량제봉투_중복재분류결과.csv
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data" / "processed" / "price" / "inspection" / "종량제봉투_중복분류상세.csv"
OUTPUT = ROOT / "data" / "processed" / "price" / "inspection" / "종량제봉투_중복재분류결과.csv"

GROUP_COLS = [
    "시도명", "시군구명", "종량제봉투종류", "종량제봉투처리방식",
    "종량제봉투용도", "종량제봉투사용대상",
]
SOURCE_COLS = [
    "데이터기준일자", "제공기관명", "제공기관코드",
    "관리부서명", "관리부서전화번호",
]
PRICE_COLS = [
    "1ℓ가격", "1.5ℓ가격", "2ℓ가격", "2.5ℓ가격", "3ℓ가격",
    "5ℓ가격", "10ℓ가격", "20ℓ가격", "30ℓ가격", "50ℓ가격",
    "60ℓ가격", "75ℓ가격", "100ℓ가격", "120ℓ가격", "125ℓ가격",
]


def read_csv(path: Path) -> pd.DataFrame:
    errors = []
    for enc in ("utf-8-sig", "cp949", "euc-kr", "utf-8"):
        try:
            return pd.read_csv(path, encoding=enc, dtype=str, keep_default_na=False)
        except UnicodeDecodeError as exc:
            errors.append(f"{enc}: {exc}")
    raise RuntimeError("CSV 인코딩을 판독하지 못했습니다.\n" + "\n".join(errors))


def s(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def num(value: Any) -> float | None:
    value = s(value).replace(",", "")
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def vals(df: pd.DataFrame, col: str) -> list[str]:
    if col not in df.columns:
        return []
    out = []
    for value in df[col]:
        value = s(value)
        if value and value not in out:
            out.append(value)
    return out


def fmt_num(value: float) -> str:
    return str(int(value)) if value.is_integer() else str(value)


def inspect_group(group: pd.DataFrame, number: int) -> dict[str, Any]:
    first = group.iloc[0]
    out: dict[str, Any] = {"그룹ID": f"GB_REVIEW_{number:03d}"}

    for col in GROUP_COLS:
        out[col] = s(first.get(col, ""))

    out["중복행수"] = len(group)
    out["원본행번호목록"] = ", ".join(vals(group, "원본행번호"))

    # 출처 차이 판정은 기준일/제공기관명/제공기관코드에 초점을 둡니다.
    dates = vals(group, "데이터기준일자")
    providers = vals(group, "제공기관명")
    provider_codes = vals(group, "제공기관코드")
    source_signature = {
        (s(row.get("데이터기준일자")), s(row.get("제공기관명")),
         s(row.get("제공기관코드")))
        for _, row in group.iterrows()
    }
    same_date = len(dates) <= 1
    same_provider = len(providers) <= 1 and len(provider_codes) <= 1
    same_source_basis = same_date and same_provider

    out["기준일목록"] = " / ".join(dates)
    out["제공기관목록"] = " / ".join(providers)
    out["제공기관코드목록"] = " / ".join(provider_codes)
    out["기준일동일여부"] = "예" if same_date else "아니오"
    out["제공기관동일여부"] = "예" if same_provider else "아니오"

    # 각 행의 양수 가격을 용량별로 수집합니다.
    conflict_details = []
    complementary_sizes = []
    positive_by_row: list[set[str]] = []

    for _, row in group.iterrows():
        positive_sizes = set()
        for col in PRICE_COLS:
            if col not in group.columns:
                continue
            value = num(row.get(col, ""))
            if value is not None and value > 0:
                positive_sizes.add(col)
        positive_by_row.append(positive_sizes)

    for col in PRICE_COLS:
        if col not in group.columns:
            continue
        values_by_row = []
        for _, row in group.iterrows():
            value = num(row.get(col, ""))
            if value is not None and value > 0:
                values_by_row.append(value)
        distinct = sorted(set(values_by_row))
        if len(distinct) >= 2:
            conflict_details.append(
                f"{col}=" + ", ".join(fmt_num(x) for x in distinct)
            )

    # 서로 다른 행에서 양수로 제공한 용량의 합집합이 실제로 보완되는지 표시
    union_sizes = set().union(*positive_by_row) if positive_by_row else set()
    if len(group) > 1:
        for i in range(len(positive_by_row)):
            for j in range(i + 1, len(positive_by_row)):
                only_i = positive_by_row[i] - positive_by_row[j]
                only_j = positive_by_row[j] - positive_by_row[i]
                if only_i and only_j:
                    complementary_sizes = sorted(only_i | only_j)
                    break
            if complementary_sizes:
                break

    out["동일용량가격충돌"] = " / ".join(conflict_details)
    out["가격충돌용량수"] = len(conflict_details)
    out["행별양수가격용량"] = json.dumps(
        [sorted(x) for x in positive_by_row], ensure_ascii=False
    )
    out["양수가격용량합집합"] = ", ".join(
        col for col in PRICE_COLS if col in union_sizes
    )

    # 가격 패턴 동일 여부: 빈 값과 0도 원본 패턴으로 구분해 비교
    patterns = []
    for _, row in group.iterrows():
        patterns.append(tuple(s(row.get(c, "")) for c in PRICE_COLS if c in group.columns))
    same_pattern = len(set(patterns)) == 1
    out["가격패턴동일여부"] = "예" if same_pattern else "아니오"

    # 분류 결정: 가격충돌을 우선 판정하되, 기준이 다른 경우에는 오류가 아닌 차이로 표시
    if same_pattern and same_source_basis:
        category = "완전동일_중복후보"
        action = "원본확인후중복처리검토"
        reason = "가격 패턴과 기준일·제공기관 정보가 모두 동일합니다."
    elif same_pattern and not same_source_basis:
        if len(dates) > 1:
            category = "가격동일_기준일상이"
        else:
            category = "가격동일_출처상이"
        action = "출처메타데이터별도보존"
        reason = "가격 패턴은 같지만 기준일 또는 제공기관 정보가 다릅니다."
    elif conflict_details and same_source_basis:
        category = "동일기준_가격충돌"
        action = "원본확인필수_통합금지"
        reason = "동일 기준일·제공기관 내에서 같은 용량의 양수 가격이 다릅니다."
    elif conflict_details and not same_source_basis:
        if len(dates) > 1 and not same_provider:
            category = "시점및출처별_가격차이"
        elif len(dates) > 1:
            category = "시점별_가격차이"
        else:
            category = "출처별_가격차이"
        action = "기준일출처별분리보존"
        reason = "같은 용량의 가격 차이가 있으나 기준일 또는 제공기관이 다릅니다. 가격 오류로 단정하지 않습니다."
    elif same_source_basis:
        category = "동일기준_용량별보완후보"
        action = "원본확인후용량별보완검토"
        reason = "동일 기준에서 가격 패턴이 다르고 같은 용량의 양수 가격 충돌은 발견되지 않았습니다."
    else:
        if len(dates) > 1 and not same_provider:
            category = "시점및출처상이_가격패턴차이"
        elif len(dates) > 1:
            category = "시점상이_가격패턴차이"
        else:
            category = "출처상이_가격패턴차이"
        action = "기준일출처별분리보존"
        reason = "가격 패턴과 기준일 또는 제공기관 정보가 다릅니다. 임의 통합하지 않습니다."

    out["재분류유형"] = category
    out["권고처리"] = action
    out["판정근거"] = reason
    out["자동통합여부"] = "아니오"
    out["0값처리주의"] = "0을 무료로 단정하지 않음. 원본값 보존 후 의미 확인"
    out["검토상태"] = "미검토"

    # 각 행의 가격·출처 원문을 JSON으로 보존
    detail_cols = [
        c for c in ["원본행번호"] + GROUP_COLS + SOURCE_COLS + PRICE_COLS
        if c in group.columns
    ]
    records = []
    for _, row in group[detail_cols].iterrows():
        records.append({c: s(row[c]) for c in detail_cols})
    out["행별상세_JSON"] = json.dumps(records, ensure_ascii=False)

    return out


def main() -> None:
    if not INPUT.exists():
        raise FileNotFoundError(
            f"입력 파일이 없습니다: {INPUT}\n"
            "먼저 scripts/classify_price_duplicates.py를 실행해 "
            "종량제봉투_중복분류상세.csv를 생성하세요."
        )

    df = read_csv(INPUT)
    missing = [c for c in GROUP_COLS if c not in df.columns]
    if missing:
        raise ValueError("그룹 판별 컬럼 누락: " + ", ".join(missing))

    for col in GROUP_COLS:
        df[col] = df[col].map(s)

    missing_prices = [c for c in PRICE_COLS if c not in df.columns]
    if len(missing_prices) == len(PRICE_COLS):
        raise ValueError("가격 컬럼을 찾을 수 없습니다.")

    grouped = df.groupby(GROUP_COLS, dropna=False, sort=False)
    rows = [
        inspect_group(group, idx)
        for idx, (_, group) in enumerate(grouped, start=1)
        if len(group) > 1
    ]

    result = pd.DataFrame(rows)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

    print("=" * 72)
    print("종량제봉투 중복 재분류 완료")
    print("=" * 72)
    print(f"입력 그룹 상세: {INPUT}")
    print(f"출력 파일: {OUTPUT}")
    print(f"재분류 그룹 수: {len(result)}")

    if not result.empty:
        print("\n[재분류 유형별 그룹 수]")
        print(result["재분류유형"].value_counts().to_string())

        print("\n[동일기준 가격충돌]")
        collision = result[result["재분류유형"] == "동일기준_가격충돌"]
        if collision.empty:
            print("없음")
        else:
            print(collision[
                GROUP_COLS + ["원본행번호목록", "동일용량가격충돌"]
            ].to_string(index=False))

        print("\n[시점/출처별 가격차이]")
        different = result[
            result["재분류유형"].str.contains("가격차이|가격패턴차이", na=False)
        ]
        if different.empty:
            print("없음")
        else:
            print(different[
                GROUP_COLS + [
                    "원본행번호목록", "기준일목록", "제공기관목록", "재분류유형"
                ]
            ].to_string(index=False))

    print("\n주의: 이 스크립트는 분류 결과만 생성합니다. 원본 가격을 수정하거나 행을 삭제하지 않습니다.")


if __name__ == "__main__":
    main()
