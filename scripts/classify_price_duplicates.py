
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw" / "price"
OUT_DIR = ROOT / "data" / "processed" / "price" / "inspection"

FILES = {
    "종량제봉투": {
        "path": DATA_DIR / "garbage_bag_prices.csv",
        "keys": [
            "시도명", "시군구명",
            "종량제봉투종류", "종량제봉투처리방식",
            "종량제봉투용도", "종량제봉투사용대상"
        ],
    },
    "납부필증": {
        "path": DATA_DIR / "payment_certificate_prices.csv",
        "keys": [
            "시도명", "시군구명",
            "납부필증사용대상", "납부필증유형"
        ],
    },
}


def load_csv(path):
    for enc in ["utf-8-sig", "cp949", "euc-kr"]:
        try:
            return pd.read_csv(path, encoding=enc, dtype=str).fillna("")
        except UnicodeDecodeError:
            continue
    raise ValueError(f"인코딩 확인 실패: {path}")


def classify(name, config):
    df = load_csv(config["path"])
    keys = config["keys"]

    price_cols = [c for c in df.columns if c.endswith("가격")]

    # 원본 CSV의 행 번호 기록 (헤더 다음 행부터 2)
    df.insert(0, "원본행번호", range(2, len(df) + 2))

    # 가격을 숫자로 변환
    prices = df[price_cols].apply(
        lambda col: pd.to_numeric(
            col.str.replace(",", "", regex=False),
            errors="coerce"
        )
    )

    df[price_cols] = prices

    metadata_cols = [
        c for c in [
            "관리부서명", "관리부서전화번호",
            "데이터기준일자", "제공기관코드", "제공기관명"
        ] if c in df.columns
    ]

    duplicate_groups = df.groupby(
        keys, dropna=False, sort=False
    )

    summary = []
    details = []

    for group_key, group in duplicate_groups:
        if len(group) < 2:
            continue

        price_data = group[price_cols]

        # 각 용량에서 서로 다른 0 초과 가격이 존재하는지 확인
        conflict_cols = []
        for col in price_cols:
            values = set(
                price_data[col].dropna()
                .loc[lambda x: x > 0]
                .tolist()
            )
            if len(values) > 1:
                conflict_cols.append(col)

        # 가격 조합 자체가 동일한 행의 개수
        unique_price_patterns = len(
            price_data.drop_duplicates()
        )

        # 가격이 전부 0인 행 개수
        all_zero_count = (
            price_data.fillna(0).eq(0).all(axis=1).sum()
        )

        if conflict_cols:
            category = "가격충돌"
        elif unique_price_patterns == 1:
            category = "완전동일"
        else:
            category = "보완가능_또는_기준차이"

        key_values = (
            group_key if isinstance(group_key, tuple)
            else (group_key,)
        )

        row = dict(zip(keys, key_values))
        row.update({
            "행수": len(group),
            "유형": category,
            "가격패턴수": unique_price_patterns,
            "충돌용량": ", ".join(conflict_cols),
            "전체0행수": int(all_zero_count),
            "원본행번호": ", ".join(
                group["원본행번호"].astype(str)
            ),
        })
        summary.append(row)

        # 세부 데이터에는 가격뿐 아니라 출처 정보도 포함
        for _, record in group.iterrows():
            detail = record.to_dict()
            detail["분류유형"] = category
            detail["충돌용량"] = ", ".join(conflict_cols)
            details.append(detail)

    summary_df = pd.DataFrame(summary)
    detail_df = pd.DataFrame(details)

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    summary_path = OUT_DIR / f"{name}_중복분류요약.csv"
    detail_path = OUT_DIR / f"{name}_중복분류상세.csv"

    summary_df.to_csv(
        summary_path, index=False, encoding="utf-8-sig"
    )
    detail_df.to_csv(
        detail_path, index=False, encoding="utf-8-sig"
    )

    print("\n" + "=" * 65)
    print(f"[{name} 중복 분류 결과]")
    print("=" * 65)

    if summary_df.empty:
        print("중복 조건 없음")
    else:
        print(summary_df["유형"].value_counts().to_string())
        print(f"\n중복 조건 그룹 수: {len(summary_df)}")
        print(f"상세 행 수: {len(detail_df)}")

    print(f"\n저장 완료:")
    print(summary_path)
    print(detail_path)


def main():
    for name, config in FILES.items():
        classify(name, config)


if __name__ == "__main__":
    main()
