"""특수폐기물(특수봉투·특수규격마대) 품목 처리방법 정제 및 RAG 문서 생성 스크립트.

원본 CSV(`data/raw/external/특수폐기물품목처리방법.csv`)는 수정하지 않고,
가정용/영업용 적용 대상, 자료 검토 필요 플래그, 불연성 마대 여부 등을 구조화해
정제 CSV(`data/processed/special_waste_cleaned.csv`)와
Chroma 적재용 JSON(`data/processed/special_waste_docs.json`)을 생성한다.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CSV_PATH = BASE_DIR / "data" / "raw" / "external" / "특수폐기물품목처리방법.csv"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
CLEANED_CSV_PATH = PROCESSED_DIR / "special_waste_cleaned.csv"
DOCS_JSON_PATH = PROCESSED_DIR / "special_waste_docs.json"

SOURCE_FILE = "특수폐기물품목처리방법.csv"
COLLECTED_AT = "2026-12-10"

BUSINESS_KEYWORDS = ("음식점", "수산물 취급업소", "커피전문점", "화훼업소", "영업", "업소")
MADA_KEYWORDS = ("특수규격마대", "불연성")


def clean_method_text(raw_method: str) -> str:
    """원문 앞의 반복 접두사와 과도한 공백을 정리한다."""
    text = re.sub(r"\s+", " ", raw_method).strip()
    if text.startswith("배출 방법:"):
        text = text[len("배출 방법:") :].strip()
    return text


def infer_target_scope(item_name: str, method_text: str) -> str:
    """품목명과 주 배출 설명(주의사항 제외)에서 적용 대상을 구분한다."""
    lead_text = method_text.split("주의사항:", maxsplit=1)[0]
    combined_lead = f"{item_name} {lead_text}"
    has_business = any(kw in combined_lead for kw in BUSINESS_KEYWORDS)
    has_household_anywhere = "가정" in f"{item_name} {method_text}"
    if has_business and has_household_anywhere:
        return "영업용·업소용(가정 소량은 별도 확인 필요)"
    if has_business:
        return "영업용·업소용"
    if "가정" in combined_lead or "소량" in combined_lead:
        return "가정용·소량"
    return "공통(가정·소량 기준 확인 필요)"


def infer_bag_type_hint(bag_eligibility: str, method_text: str) -> str:
    """특수봉투 구분 및 본문 근거로 봉투·처리 유형을 요약한다."""
    if bag_eligibility == "사용 불가":
        if "대형폐기물" in method_text:
            return "특수봉투 사용 불가 (대형폐기물·지자체 별도 수거 대상)"
        if "전용수거함" in method_text or "약국" in method_text or "보건소" in method_text:
            return "특수봉투 사용 불가 (전용수거함·별도 수거 대상)"
        if "무상방문수거" in method_text or "폐가전" in method_text:
            return "특수봉투 사용 불가 (폐가전 무상수거 등 대상)"
        if "분리배출" in method_text or "재활용" in method_text:
            return "특수봉투 사용 불가 (재활용 분리배출 또는 별도 처리)"
        return "특수봉투 사용 불가 (일반 종량제 또는 지자체 지정 경로)"

    if "대형폐기물 또는 별도 수거" in method_text:
        return "구분 표기 확인 필요 (대형폐기물·별도 수거 안내 포함)"
    if any(kw in method_text for kw in MADA_KEYWORDS):
        return "불연성 폐기물용 종량제봉투(특수규격마대)"
    return "특수생활폐기물 종량제봉투·특수봉투(지자체 기준 확인 필요)"


def detect_review_note(bag_eligibility: str, method_text: str) -> tuple[bool, str]:
    """원문 내 검토 필요 경고 또는 구분-본문 불일치 여부를 판별한다."""
    notes: list[str] = []
    if "자료 검토 필요" in method_text:
        notes.append("원문 자체에 '자료 검토 필요'가 명시되어 있어 공식 지자체 기준 확인 후 안내 필요")
    if bag_eligibility == "사용" and "대형폐기물 또는 별도 수거" in method_text:
        notes.append("특수봉투 구분은 '사용'이나 본문은 대형폐기물·별도 수거 절차를 안내함")
    if not notes:
        return False, ""
    return True, " / ".join(notes)


def build_content(record: dict[str, Any]) -> str:
    """검색 품질과 답변 신뢰성을 높이도록 구조화된 RAG 청크 본문을 생성한다."""
    lines = [
        f"[특수폐기물·특수규격마대 안내] {record['item_name']} (분류: {record['category']})",
        f"특수봉투 사용 여부: {record['bag_eligibility']} ({record['bag_type_hint']})",
        f"적용 대상: {record['target_scope']}",
    ]
    if record["needs_review"]:
        lines.append(f"검토 주의: {record['review_note']}")
    lines.append(f"배출 방법: {record['method_cleaned']}")
    return "\n".join(lines)


def main() -> None:
    if not RAW_CSV_PATH.exists():
        raise FileNotFoundError(f"원본 CSV를 찾을 수 없습니다: {RAW_CSV_PATH}")

    with RAW_CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        expected_cols = ["폐기물 종류", "세부 품목", "특수봉투 구분", "배출 방법"]
        if reader.fieldnames != expected_cols:
            raise ValueError(f"헤더 불일치: {reader.fieldnames} != {expected_cols}")
        raw_rows = list(reader)

    cleaned_rows: list[dict[str, Any]] = []
    rag_docs: list[dict[str, Any]] = []

    for idx, row in enumerate(raw_rows, start=1):
        category = str(row["폐기물 종류"]).strip()
        item_name = str(row["세부 품목"]).strip()
        bag_eligibility = str(row["특수봉투 구분"]).strip()
        method_cleaned = clean_method_text(str(row["배출 방법"]))

        if not category or not item_name or bag_eligibility not in {"사용", "사용 불가"} or not method_cleaned:
            raise ValueError(f"{idx}행 필수값 누락 또는 잘못된 특수봉투 구분: {row}")

        target_scope = infer_target_scope(item_name, method_cleaned)
        bag_type_hint = infer_bag_type_hint(bag_eligibility, method_cleaned)
        needs_review, review_note = detect_review_note(bag_eligibility, method_cleaned)

        record = {
            "source_row": idx,
            "category": category,
            "item_name": item_name,
            "bag_eligibility": bag_eligibility,
            "target_scope": target_scope,
            "bag_type_hint": bag_type_hint,
            "needs_review": needs_review,
            "review_note": review_note,
            "method_cleaned": method_cleaned,
        }
        cleaned_rows.append(record)

        doc = {
            "doc_id": f"SPECIAL_{idx:03d}",
            "title": f"특수폐기물 품목 처리방법 - {item_name}",
            "source_type": "external_special_waste",
            "source_file": SOURCE_FILE,
            "region": "전국",
            "sido": "전국",
            "sigungu": "공통",
            "category": category,
            "item_name": item_name,
            "data_date": COLLECTED_AT,
            "bag_eligibility": bag_eligibility,
            "target_scope": target_scope,
            "needs_review": needs_review,
            "content": build_content(record),
        }
        rag_docs.append(doc)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    csv_fields = [
        "source_row",
        "category",
        "item_name",
        "bag_eligibility",
        "target_scope",
        "bag_type_hint",
        "needs_review",
        "review_note",
        "method_cleaned",
    ]
    with CLEANED_CSV_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(cleaned_rows)

    DOCS_JSON_PATH.write_text(
        json.dumps(rag_docs, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    usable = sum(1 for r in cleaned_rows if r["bag_eligibility"] == "사용")
    unusable = sum(1 for r in cleaned_rows if r["bag_eligibility"] == "사용 불가")
    review_cnt = sum(1 for r in cleaned_rows if r["needs_review"])
    biz_cnt = sum(1 for r in cleaned_rows if "영업용·업소용" in r["target_scope"])

    print(f"정제 완료: 총 {len(rag_docs)}건 (사용 {usable}건 / 사용 불가 {unusable}건)")
    print(f"영업용·업소용 포함 건수: {biz_cnt}건 | 검토 주의 건수: {review_cnt}건")
    print(f"저장 경로: {CLEANED_CSV_PATH}")
    print(f"저장 경로: {DOCS_JSON_PATH}")


if __name__ == "__main__":
    main()
