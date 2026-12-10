
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data" / "raw" / "price"
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed" / "price" / "inspection"

FILES = {
    "종량제봉투": DATA_DIR / "garbage_bag_prices.csv",
    "납부필증": DATA_DIR / "payment_certificate_prices.csv",
}


def load_csv(path):
    """인코딩을 순차적으로 시도하여 CSV를 읽는다."""
    encodings = ["utf-8-sig", "cp949", "euc-kr", "utf-8"]

    for encoding in encodings:
        try:
            df = pd.read_csv(path, encoding=encoding, dtype=str)
            print(f"읽기 성공: {path.name} / encoding={encoding}")
            return df
        except UnicodeDecodeError:
            continue

    raise ValueError(f"CSV 인코딩을 확인할 수 없습니다: {path}")


def inspect_dataframe(name, df):
    print("\n" + "=" * 70)
    print(f"[{name} 데이터 점검]")
    print("=" * 70)

    print(f"행 수: {len(df):,}")
    print(f"열 수: {len(df.columns):,}")

    print("\n[컬럼 목록]")
    for i, column in enumerate(df.columns, start=1):
        print(f"{i:02d}. {column}")

    print("\n[상위 5개 행]")
    print(df.head().to_string(index=False))

    print("\n[결측치 상위 15개 컬럼]")
    print(df.isna().sum().sort_values(ascending=False).head(15))

    print("\n[지역 데이터]")
    region_cols = ["시도명", "시군구명"]

    if all(col in df.columns for col in region_cols):
        print(f"고유 시도 수: {df['시도명'].nunique()}")
        print(f"고유 시군구 수: {df['시군구명'].nunique()}")

        regions = (
            df[region_cols]
            .drop_duplicates()
            .sort_values(region_cols)
        )

        print(f"고유 시도-시군구 조합 수: {len(regions)}")

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        regions.to_csv(
            OUTPUT_DIR / f"{name}_지역목록.csv",
            index=False,
            encoding="utf-8-sig"
        )

    print("\n[중복 행]")
    print(f"완전 중복 행 수: {df.duplicated().sum():,}")


def main():
    for name, path in FILES.items():
        print(f"\n파일 확인: {path}")

        if not path.exists():
            print("파일이 없습니다. 파일명과 경로를 확인하세요.")
            continue

        df = load_csv(path)
        inspect_dataframe(name, df)


if __name__ == "__main__":
    main()
