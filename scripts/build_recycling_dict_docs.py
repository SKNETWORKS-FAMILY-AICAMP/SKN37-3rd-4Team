"""분리수거 품목 처리방법 사전 CSV 복구 및 RAG 문서 생성 스크립트.

원본 CSV(`data/raw/external/분리수거_품목처리방법.csv`)는 수정하지 않고,
복수 폐기물분류(쉼표 포함)의 따옴표 누락 등으로 인해 컬럼이 밀린 69개 행을
결정적으로 복구한 뒤 정제 CSV(`data/processed/recycling_dict_cleaned.csv`)와
Chroma 적재용 JSON(`data/processed/recycling_dict_docs.json`)을 생성한다.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CSV_PATH = BASE_DIR / "data" / "raw" / "external" / "분리수거_품목처리방법.csv"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
CLEANED_CSV_PATH = PROCESSED_DIR / "recycling_dict_cleaned.csv"
DOCS_JSON_PATH = PROCESSED_DIR / "recycling_dict_docs.json"

SOURCE_FILE = "분리수거_품목처리방법.csv"
COLLECTED_AT = "2026-12-10"
EXPECTED_HEADER = [
    "품목ID",
    "품목명",
    "폐기물분류",
    "조건유형후보",
    "특징원문",
    "유의사항원문",
    "상세페이지URL",
    "검토상태",
    "주의",
]
EXPECTED_REVIEW_STATUS = "조건별 규칙 분리 검토 전"
STANDARD_CAUTION_NOTE = (
    "자동 추출 후보이며 조건의 법적·지역별 유효성 및 문장 적용 범위는 사람이 원문 확인 필요"
)


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def normalize_category(text: str) -> str:
    parts = [p.strip() for p in text.split(",") if p.strip()]
    return ", ".join(parts)


def parse_dictionary_row(row_num: int, row: list[str]) -> dict[str, Any]:
    """정상 행과 컬럼 밀림 행(복수 폐기물분류 미인용)을 구분해 정규 레코드로 복구한다."""
    if len(row) != len(EXPECTED_HEADER):
        raise ValueError(f"{row_num}행 컬럼 개수 불일치: {len(row)} != {len(EXPECTED_HEADER)}")

    item_id = row[0].strip()
    item_name = normalize_space(row[1])
    if not item_id.isdigit() or not item_name:
        raise ValueError(f"{row_num}행 품목ID/품목명 오류: {row[:2]}")

    if row[6].strip().startswith("https://") and row[7].strip() == EXPECTED_REVIEW_STATUS:
        waste_category = normalize_category(row[2])
        condition_candidates = normalize_space(row[3])
        disposal_summary = ""
        feature_text = normalize_space(row[4])
        notice_text = normalize_space(row[5])
        source_url = row[6].strip()
        review_status = row[7].strip()
        caution_note = normalize_space(row[8])
        schema_repaired = False
    elif row[7].strip().startswith("https://") and row[8].strip() == EXPECTED_REVIEW_STATUS:
        waste_category = normalize_category(f"{row[2]}, {row[3]}")
        condition_candidates = ""
        disposal_summary = normalize_space(row[4])
        feature_text = normalize_space(row[5])
        notice_text = normalize_space(row[6])
        source_url = row[7].strip()
        review_status = row[8].strip()
        caution_note = STANDARD_CAUTION_NOTE
        schema_repaired = True
    else:
        raise ValueError(f"{row_num}행 알 수 없는 컬럼 패턴: {row}")

    if f"niIdx={item_id}" not in source_url:
        raise ValueError(f"{row_num}행 품목ID({item_id})와 URL 불일치: {source_url}")
    if not waste_category or (not feature_text and not disposal_summary):
        raise ValueError(f"{row_num}행 핵심 본문 누락: item_id={item_id}")

    return {
        "source_row": row_num,
        "item_id": item_id,
        "item_name": item_name,
        "waste_category": waste_category,
        "condition_candidates": condition_candidates,
        "disposal_summary": disposal_summary,
        "feature_text": feature_text,
        "notice_text": notice_text,
        "source_url": source_url,
        "review_status": review_status,
        "caution_note": caution_note,
        "schema_repaired": schema_repaired,
    }


def build_content(record: dict[str, Any]) -> str:
    """품목 검색과 분리배출 기준 안내에 적합하도록 RAG 청크 본문을 구성한다."""
    lines = [
        f"[분리배출 품목 사전] {record['item_name']}",
        f"폐기물 분류: {record['waste_category']}",
    ]
    if record["condition_candidates"]:
        lines.append(f"조건 유형: {record['condition_candidates']}")
    if record["disposal_summary"]:
        lines.append(f"배출 요약: {record['disposal_summary']}")
    if record["feature_text"]:
        lines.append(f"배출 기준·특징: {record['feature_text']}")
    if record["notice_text"]:
        lines.append(f"유의사항: {record['notice_text']}")
    lines.append(
        "참고: 세부 분리배출 기준은 지자체 여건에 따라 달라질 수 있으므로 관할 지자체 안내를 함께 확인하세요."
    )
    return "\n".join(lines)


def main() -> None:
    if not RAW_CSV_PATH.exists():
        raise FileNotFoundError(f"원본 CSV를 찾을 수 없습니다: {RAW_CSV_PATH}")

    with RAW_CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))

    if not rows or rows[0] != EXPECTED_HEADER:
        raise ValueError(f"헤더 불일치: {rows[0] if rows else None} != {EXPECTED_HEADER}")

    cleaned_rows: list[dict[str, Any]] = []
    rag_docs: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, row in enumerate(rows[1:], start=1):
        rec = parse_dictionary_row(idx, row)
        if rec["item_id"] in seen_ids:
            raise ValueError(f"중복 품목ID 발견: {rec['item_id']}")
        seen_ids.add(rec["item_id"])
        cleaned_rows.append(rec)

        doc = {
            "doc_id": f"DICT_{int(rec['item_id']):04d}",
            "title": f"내 손안의 분리배출 사전 - {rec['item_name']}",
            "source_type": "external_recycling_dict",
            "source_file": SOURCE_FILE,
            "source_url": rec["source_url"],
            "region": "전국",
            "sido": "전국",
            "sigungu": "공통",
            "category": rec["waste_category"],
            "item_name": rec["item_name"],
            "data_date": COLLECTED_AT,
            "schema_repaired": rec["schema_repaired"],
            "review_status": rec["review_status"],
            "content": build_content(rec),
        }
        rag_docs.append(doc)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    csv_fields = [
        "source_row",
        "item_id",
        "item_name",
        "waste_category",
        "condition_candidates",
        "disposal_summary",
        "feature_text",
        "notice_text",
        "source_url",
        "review_status",
        "caution_note",
        "schema_repaired",
    ]
    with CLEANED_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(cleaned_rows)

    DOCS_JSON_PATH.write_text(
        json.dumps(rag_docs, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    repaired_cnt = sum(1 for r in cleaned_rows if r["schema_repaired"])
    normal_cnt = len(cleaned_rows) - repaired_cnt
    print(f"정제 완료: 총 {len(rag_docs)}건 (정상 {normal_cnt}건 / 컬럼복구 {repaired_cnt}건)")
    print(f"고유 품목ID 수: {len(seen_ids)}건")
    print(f"저장 경로: {CLEANED_CSV_PATH}")
    print(f"저장 경로: {DOCS_JSON_PATH}")


if __name__ == "__main__":
    main()
