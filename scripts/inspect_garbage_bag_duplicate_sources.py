from pathlib import Path
import pandas as pd


# 프로젝트 루트 기준 입력 파일
INPUT_FILE = Path(
    "data/processed/price/inspection/종량제봉투_중복분류상세.csv"
)

# 중복분류 요약에서 확인된 26개 그룹의 원본 행 번호
TARGET_GROUPS = [
    (19, 22),
    (51, 414),
    (53, 446),
    (82, 83),
    (91, 620),
    (92, 547),
    (119, 121),
    (124, 128),
    (180, 182),
    (181, 183),
    (225, 226),
    (256, 634, 635),
    (257, 637),
    (258, 639),
    (349, 353, 654),
    (350, 653),
    (351, 651),
    (377, 378),
    (390, 392),
    (449, 668),
    (521, 522),
    (548, 598),
    (551, 631),
    (568, 659),
    (579, 580),
    (589, 591),
]

# 가격 외에 출처와 조건을 비교하기 위한 컬럼
METADATA_COLUMNS = [
    "원본행번호",
    "시도명",
    "시군구명",
    "종량제봉투종류",
    "종량제봉투처리방식",
    "종량제봉투용도",
    "종량제봉투사용대상",
    "데이터기준일자",
    "제공기관명",
    "제공기관코드",
    "관리부서명",
    "관리부서전화번호",
    "분류유형",
]


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"입력 파일을 찾을 수 없습니다: {INPUT_FILE}\n"
            "먼저 종량제봉투 중복분류 스크립트를 실행해 "
            "'종량제봉투_중복분류상세.csv'를 생성했는지 확인하세요."
        )

    df = pd.read_csv(INPUT_FILE, encoding="utf-8-sig")

    required = {"원본행번호", "시도명", "시군구명"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(
            f"입력 파일에 필수 컬럼이 없습니다: {sorted(missing)}\n"
            f"현재 컬럼: {list(df.columns)}"
        )

    # 원본 행 번호를 숫자로 비교할 수 있도록 변환
    df["원본행번호"] = pd.to_numeric(df["원본행번호"], errors="coerce")

    price_columns = [c for c in df.columns if c.endswith("가격")]
    columns = [
        c for c in METADATA_COLUMNS + price_columns
        if c in df.columns
    ]

    print("=" * 100)
    print("종량제봉투 중복 그룹 출처 비교")
    print("=" * 100)
    print(f"입력 파일: {INPUT_FILE}")
    print(f"확인 대상 그룹: {len(TARGET_GROUPS)}개")
    print(f"가격 컬럼: {len(price_columns)}개")

    found_rows = set()

    for group in TARGET_GROUPS:
        print("\n" + "=" * 100)
        print(f"원본 행 번호: {group}")
        print("=" * 100)

        group_df = df[df["원본행번호"].isin(group)].copy()
        group_df = group_df.sort_values("원본행번호")

        found = set(group_df["원본행번호"].dropna().astype(int))
        found_rows.update(found)
        missing_rows = set(group) - found

        if group_df.empty:
            print("해당 그룹의 행을 찾지 못했습니다.")
            continue

        print(group_df[columns].to_string(index=False))

        if missing_rows:
            print(f"\n[주의] 입력 파일에서 찾지 못한 원본 행 번호: {sorted(missing_rows)}")

    print("\n" + "=" * 100)
    print("검사 완료")
    print("=" * 100)
    print(f"요청한 원본 행 수(중복 포함): {sum(len(g) for g in TARGET_GROUPS)}")
    print(f"실제로 찾은 고유 원본 행 수: {len(found_rows)}")


if __name__ == "__main__":
    main()
