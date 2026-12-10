
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw" / "price"
OUT_DIR = ROOT / "data" / "processed" / "price" / "inspection"

FILES = {
    "종량제봉투": DATA_DIR / "garbage_bag_prices.csv",
    "납부필증": DATA_DIR / "payment_certificate_prices.csv",
}

def load_csv(path):
    for enc in ["utf-8-sig", "cp949", "euc-kr"]:
        try:
            return pd.read_csv(path, encoding=enc, dtype=str).fillna("")
        except UnicodeDecodeError:
            pass
    raise ValueError(f"인코딩 확인 필요: {path}")


def inspect(name, df):
    print("\n" + "=" * 75)
    print(f"[{name} 상세 점검]")
    print("=" * 75)

    # 1. 시도명 확인
    print("\n[1] 고유 시도명")
    sido_values = sorted(df["시도명"].unique())
    for value in sido_values:
        print(repr(value))

    # 2. 시도별 시군구 수
    print("\n[2] 시도별 시군구 수")
    region_count = (
        df[["시도명", "시군구명"]]
        .drop_duplicates()
        .groupby("시도명")["시군구명"]
        .nunique()
        .sort_values(ascending=False)
    )
    print(region_count.to_string())

    # 3. 공백이 포함된 지역명
    print("\n[3] 앞뒤 공백 확인")
    for col in ["시도명", "시군구명"]:
        mask = df[col] != df[col].str.strip()
        print(f"{col}: {mask.sum()}건")
        if mask.any():
            print(df.loc[mask, col].unique().tolist())

    # 4. 동일 지역 및 동일 조건 중복 검사
    if name == "종량제봉투":
        condition_cols = [
            "시도명", "시군구명",
            "종량제봉투종류", "종량제봉투처리방식",
            "종량제봉투용도", "종량제봉투사용대상"
        ]
        price_cols = [c for c in df.columns if c.endswith("가격")]

    else:
        condition_cols = [
            "시도명", "시군구명",
            "납부필증사용대상", "납부필증유형"
        ]
        price_cols = [c for c in df.columns if c.endswith("가격")]

    print("\n[4] 동일 지역·동일 조건 행 검사")
    duplicated = df[
        df.duplicated(subset=condition_cols, keep=False)
    ].sort_values(condition_cols)

    print(f"중복 조건 행 수: {len(duplicated)}")
    if not duplicated.empty:
        print(duplicated[
            condition_cols + price_cols
        ].to_string(index=False))

    # 5. 가격 0 현황
    print("\n[5] 가격 컬럼별 0 현황")
    for col in price_cols:
        values = pd.to_numeric(df[col], errors="coerce")
        zero_count = (values == 0).sum()
        print(f"{col}: {zero_count}/{len(df)}")

    # 6. 모든 용량 가격이 0인 행
    numeric_prices = df[price_cols].apply(
        pd.to_numeric, errors="coerce"
    )

    all_zero = numeric_prices.eq(0).all(axis=1)

    print("\n[6] 모든 용량 가격이 0인 행")
    print(f"{all_zero.sum()}건")

    if all_zero.any():
        print(df.loc[all_zero, condition_cols].to_string(index=False))

    # 결과 저장
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    df[["시도명", "시군구명"]].drop_duplicates().sort_values(
        ["시도명", "시군구명"]
    ).to_csv(
        OUT_DIR / f"{name}_지역목록_상세.csv",
        index=False,
        encoding="utf-8-sig"
    )

    duplicated.to_csv(
        OUT_DIR / f"{name}_중복조건.csv",
        index=False,
        encoding="utf-8-sig"
    )


def main():
    for name, path in FILES.items():
        if not path.exists():
            print(f"파일 없음: {path}")
            continue

        df = load_csv(path)
        inspect(name, df)


if __name__ == "__main__":
    main()
