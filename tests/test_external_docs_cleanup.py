from __future__ import annotations

import csv
import json
from pathlib import Path

from scripts.build_recycling_dict_docs import (
    EXPECTED_REVIEW_STATUS,
    STANDARD_CAUTION_NOTE,
    parse_dictionary_row,
)
from scripts.build_special_waste_docs import infer_target_scope
from scripts.ingest_chroma import normalize_metadata

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_special_waste_outputs_integrity() -> None:
    raw_path = PROJECT_ROOT / "data" / "raw" / "external" / "특수폐기물품목처리방법.csv"
    csv_path = PROJECT_ROOT / "data" / "processed" / "special_waste_cleaned.csv"
    json_path = PROJECT_ROOT / "data" / "processed" / "special_waste_docs.json"

    with raw_path.open("r", encoding="utf-8-sig", newline="") as f:
        raw_rows = list(csv.DictReader(f))
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        cleaned_rows = list(csv.DictReader(f))
    docs = json.loads(json_path.read_text(encoding="utf-8"))

    assert len(raw_rows) == 86
    assert len(cleaned_rows) == len(raw_rows)
    assert len(docs) == len(raw_rows)
    assert len({d["doc_id"] for d in docs}) == 86

    by_id = {d["doc_id"]: d for d in docs}
    assert by_id["SPECIAL_001"]["target_scope"] == "가정용·소량"
    assert by_id["SPECIAL_056"]["target_scope"].startswith("영업용·업소용")
    assert by_id["SPECIAL_062"]["target_scope"] == "영업용·업소용"
    assert by_id["SPECIAL_043"]["needs_review"] is True
    assert by_id["SPECIAL_051"]["needs_review"] is True
    assert by_id["SPECIAL_008"]["needs_review"] is False

    for doc in docs:
        assert doc["source_type"] == "external_special_waste"
        assert doc["region"] == "전국"
        meta = normalize_metadata(doc)
        assert meta["doc_id"] == doc["doc_id"]
        assert meta["item_name"] == doc["item_name"]


def test_special_waste_scope_inference() -> None:
    household_method = (
        "해당 품목은 가정 등에서 소량 발생한 잔재물 대상입니다. "
        "주의사항: 영업 목적으로 다량 발생한 공사 잔재물은 넣지 마세요."
    )
    assert infer_target_scope("시멘트 잔재물", household_method) == "가정용·소량"


def test_recycling_dict_outputs_and_shift_recovery() -> None:
    raw_path = PROJECT_ROOT / "data" / "raw" / "external" / "분리수거_품목처리방법.csv"
    csv_path = PROJECT_ROOT / "data" / "processed" / "recycling_dict_cleaned.csv"
    json_path = PROJECT_ROOT / "data" / "processed" / "recycling_dict_docs.json"

    with raw_path.open("r", encoding="utf-8-sig", newline="") as f:
        raw_rows = list(csv.reader(f))[1:]
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        cleaned_rows = list(csv.DictReader(f))
    docs = json.loads(json_path.read_text(encoding="utf-8"))

    assert len(raw_rows) == 886
    assert len(cleaned_rows) == 886
    assert len(docs) == 886
    assert len({d["doc_id"] for d in docs}) == 886

    repaired_rows = [r for r in cleaned_rows if r["schema_repaired"] == "True"]
    assert len(repaired_rows) == 69
    for row in cleaned_rows:
        assert row["source_url"].startswith("https://")
        assert f"niIdx={row['item_id']}" in row["source_url"]
        assert row["review_status"] == EXPECTED_REVIEW_STATUS
        assert row["caution_note"] == STANDARD_CAUTION_NOTE

    by_id = {d["doc_id"]: d for d in docs}
    sample_repaired = by_id["DICT_1054"]
    assert sample_repaired["category"] == "음식물류폐기물, 일반폐기물"
    assert sample_repaired["schema_repaired"] is True
    assert "뼈와 살을 분리하여 배출" in sample_repaired["content"]

    for doc in docs:
        assert doc["source_type"] == "external_recycling_dict"
        assert doc["region"] == "전국"
        meta = normalize_metadata(doc)
        assert meta["doc_id"] == doc["doc_id"]
        assert meta["source_url"].startswith("https://")


def test_parse_dictionary_row_handles_both_schemas() -> None:
    normal_row = [
        "1825",
        "만두 찜기",
        "재활용폐기물",
        "재질·분리",
        "금속 단일재질은 고철로 배출합니다.",
        "뚜껑은 마대에 배출합니다.",
        "https://xn--oy2b29bd3a601b.kr/front/dischargeMethod/dictionaryView.do?niIdx=1825",
        EXPECTED_REVIEW_STATUS,
        STANDARD_CAUTION_NOTE,
    ]
    shifted_row = [
        "1285",
        "유니폼",
        "재활용폐기물",
        " 일반폐기물",
        "상태가 좋으면 의류수거함으로 배출합니다.",
        "해지면 일반쓰레기로 배출합니다.",
        "수거함 대상 확인 후 배출",
        "https://xn--oy2b29bd3a601b.kr/front/dischargeMethod/dictionaryView.do?niIdx=1285",
        EXPECTED_REVIEW_STATUS,
    ]

    rec_a = parse_dictionary_row(1, normal_row)
    rec_b = parse_dictionary_row(2, shifted_row)

    assert rec_a["schema_repaired"] is False
    assert rec_a["waste_category"] == "재활용폐기물"
    assert rec_b["schema_repaired"] is True
    assert rec_b["waste_category"] == "재활용폐기물, 일반폐기물"
    assert rec_b["caution_note"] == STANDARD_CAUTION_NOTE
