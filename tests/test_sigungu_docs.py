from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import pytest

from scripts.build_sigungu_docs import build_sigungu_docs, collect_category_rules

def _make_sample_csv(csv_path: Path) -> None:
    rows = [
        # 서울특별시 중구 - 동일 배출 방법("문전 배출")에 서로 다른 (요일, 시간) 조합 + 중복 행
        {
            "시도명": "서울특별시",
            "시군구명": "중구",
            "재활용품배출방법": "문전 배출",
            "재활용품배출요일": "월요일",
            "재활용품배출시작시각": "18:00",
            "재활용품배출종료시각": "20:00",
            "생활쓰레기배출방법": "규격봉투 배출",
            "생활쓰레기배출요일": "화요일",
            "생활쓰레기배출시작시각": "20:00",
            "생활쓰레기배출종료시각": "",
            "음식물쓰레기배출방법": "전용용기 배출",
            "음식물쓰레기배출요일": "",
            "음식물쓰레기배출시작시각": "06:00",
            "음식물쓰레기배출종료시각": "09:00",
            "일시적다량폐기물배출방법": "신고 후 배출",
            "일시적다량폐기물배출시작시각": "09:00",
            "일시적다량폐기물배출종료시각": "18:00",
            "미수거일": "일요일",
        },
        {
            "시도명": "서울특별시",
            "시군구명": "중구",
            "재활용품배출방법": "문전 배출",
            "재활용품배출요일": "수요일",
            "재활용품배출시작시각": "20:00",
            "재활용품배출종료시각": "22:00",
            "생활쓰레기배출방법": "규격봉투 배출",
            "생활쓰레기배출요일": "화요일",
            "생활쓰레기배출시작시각": "20:00",
            "생활쓰레기배출종료시각": "",
            "음식물쓰레기배출방법": "전용용기 배출",
            "음식물쓰레기배출요일": "",
            "음식물쓰레기배출시작시각": "06:00",
            "음식물쓰레기배출종료시각": "09:00",
            "일시적다량폐기물배출방법": "신고 후 배출",
            "일시적다량폐기물배출시작시각": "09:00",
            "일시적다량폐기물배출종료시각": "18:00",
            "미수거일": "일요일",
        },
        # 서울특별시 중구 - 다른 배출 방법("거점 배출") 추가
        {
            "시도명": "서울특별시",
            "시군구명": "중구",
            "재활용품배출방법": "거점 배출",
            "재활용품배출요일": "금요일",
            "재활용품배출시작시각": "07:00",
            "재활용품배출종료시각": "10:00",
            "생활쓰레기배출방법": "규격봉투 배출",
            "생활쓰레기배출요일": "목요일",
            "생활쓰레기배출시작시각": "21:00",
            "생활쓰레기배출종료시각": "23:00",
            "음식물쓰레기배출방법": "전용용기 배출",
            "음식물쓰레기배출요일": "금요일",
            "음식물쓰레기배출시작시각": "",
            "음식물쓰레기배출종료시각": "",
            "일시적다량폐기물배출방법": "신고 후 배출",
            "일시적다량폐기물배출시작시각": "09:00",
            "일시적다량폐기물배출종료시각": "18:00",
            "미수거일": "설날",
        },
        # 부산광역시 중구 - 같은 시군구명("중구")이지만 다른 시도
        {
            "시도명": "부산광역시",
            "시군구명": "중구",
            "재활용품배출방법": "문전 배출",
            "재활용품배출요일": "토요일",
            "재활용품배출시작시각": "19:00",
            "재활용품배출종료시각": "22:00",
            "생활쓰레기배출방법": "종량제봉투 배출",
            "생활쓰레기배출요일": "월요일",
            "생활쓰레기배출시작시각": "18:00",
            "생활쓰레기배출종료시각": "21:00",
            "음식물쓰레기배출방법": "전용용기 배출",
            "음식물쓰레기배출요일": "월요일",
            "음식물쓰레기배출시작시각": "18:00",
            "음식물쓰레기배출종료시각": "21:00",
            "일시적다량폐기물배출방법": "신고 후 배출",
            "일시적다량폐기물배출시작시각": "09:00",
            "일시적다량폐기물배출종료시각": "17:00",
            "미수거일": "추석",
        },
    ]
    pd.DataFrame(rows).to_csv(csv_path, index=False, encoding="utf-8-sig")


def test_day_time_pairing_and_dedup(tmp_path: Path) -> None:
    csv_path = tmp_path / "sample.csv"
    _make_sample_csv(csv_path)
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    seoul_jung = df[(df["시도명"] == "서울특별시") & (df["시군구명"] == "중구")]

    rules = collect_category_rules(
        seoul_jung,
        "재활용품배출방법",
        "재활용품배출요일",
        "재활용품배출시작시각",
        "재활용품배출종료시각",
    )
    by_method = {r["method"]: r for r in rules}

    # 1) 요일·시간 조합 보존 및 중복 제거, 3) 다른 배출 방법 구분
    assert "문전 배출" in by_method
    assert "거점 배출" in by_method
    assert by_method["문전 배출"]["summary"] == "문전 배출 (월요일 18:00~20:00 / 수요일 20:00~22:00)"
    assert by_method["문전 배출"]["summary"].count("월요일 18:00~20:00") == 1
    assert by_method["거점 배출"]["summary"] == "거점 배출 (금요일 07:00~10:00)"


def test_missing_day_or_time_preserved(tmp_path: Path) -> None:
    csv_path = tmp_path / "sample.csv"
    _make_sample_csv(csv_path)
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    seoul_jung = df[(df["시도명"] == "서울특별시") & (df["시군구명"] == "중구")]

    # 4) 시간 결측(종료시각 없음) / 요일 결측(시작·종료시각만 있음) / 시간 결측(요일만 있음)
    gen_rules = collect_category_rules(
        seoul_jung,
        "생활쓰레기배출방법",
        "생활쓰레기배출요일",
        "생활쓰레기배출시작시각",
        "생활쓰레기배출종료시각",
    )
    assert gen_rules[0]["summary"] == "규격봉투 배출 (화요일 20:00 / 목요일 21:00~23:00)"

    food_rules = collect_category_rules(
        seoul_jung,
        "음식물쓰레기배출방법",
        "음식물쓰레기배출요일",
        "음식물쓰레기배출시작시각",
        "음식물쓰레기배출종료시각",
    )
    assert food_rules[0]["summary"] == "전용용기 배출 (06:00~09:00 / 금요일)"


def test_sigungu_grouping_and_csv_consistency(tmp_path: Path) -> None:
    csv_path = tmp_path / "sample.csv"
    out_path = tmp_path / "sigungu_waste_rules.json"
    _make_sample_csv(csv_path)

    # 5) 동일 시군구(시도+시군구)당 하나의 문서 생성
    docs = build_sigungu_docs(csv_path, out_path)
    assert out_path.exists()
    loaded = json.loads(out_path.read_text(encoding="utf-8"))
    assert len(docs) == 2
    assert len(loaded) == 2

    by_region = {d["region"]: d for d in loaded}
    assert set(by_region.keys()) == {"서울특별시 중구", "부산광역시 중구"}

    # 6) 원본 CSV 정합성 확인
    seoul_content = by_region["서울특별시 중구"]["content"]
    assert "월요일 18:00~20:00 / 수요일 20:00~22:00" in seoul_content
    assert "금요일 07:00~10:00" in seoul_content
    assert "일요일 / 설날" in seoul_content

    busan_content = by_region["부산광역시 중구"]["content"]
    assert "토요일 19:00~22:00" in busan_content
    assert "추석" in busan_content