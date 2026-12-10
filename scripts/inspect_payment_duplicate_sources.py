
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

FILE = (
    ROOT / "data" / "processed" / "price"
    / "inspection" / "납부필증_중복분류상세.csv"
)

df = pd.read_csv(FILE, encoding="utf-8-sig")

targets = [
    (21, 241),
    (79, 271),
    (210, 211),
    (288, 289),
    (163, 166, 169, 172, 175, 178, 181),
    (164, 167, 170, 173, 176, 179, 182),
    (165, 168, 171, 174, 177, 180, 183),
]

metadata_cols = [
    "원본행번호",
    "시도명",
    "시군구명",
    "납부필증사용대상",
    "납부필증유형",
    "데이터기준일자",
    "제공기관명",
    "제공기관코드",
    "관리부서명",
    "관리부서전화번호",
    "분류유형",
]

price_cols = [c for c in df.columns if c.endswith("가격")]
columns = metadata_cols + price_cols

# 실제 파일에 존재하는 컬럼만 사용
columns = [c for c in columns if c in df.columns]

for rows in targets:
    selected = df[df["원본행번호"].isin(rows)]

    print("\n" + "=" * 70)
    print(f"원본 행 번호: {rows}")
    print("=" * 70)

    if selected.empty:
        print("해당 원본 행을 찾을 수 없습니다.")
        continue

    print(
        selected[columns].to_string(
            index=False,
            max_cols=None
        )
    )
