from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

PAGE_TOPIC_HINTS: dict[int, str] = {
    5: "생활계 폐기물 분류, 아이스팩(냉동팩 겉 비닐 재활용·통째 종량제), 에어캡(비닐류), 연탄재",
    6: "종이류 배출요령, 감열지(영수증), 비닐 코팅 종이, 금박·은박지, 벽지 종량제 배출",
    7: "종이팩(우유팩·멸균팩) 세척·압착·전용수거함, 종이컵 배출요령",
    8: "금속캔, 철캔, 알루미늄캔, 고철류, 부탄가스, 살충제용기, 스프레이 내용물·가스 제거 후 배출",
    9: "유리병 배출요령, 빈용기보증금 환급, 깨진 유리·내열식기류·도자기·거울 유리병류 제외",
    10: "페트병, 플라스틱 용기류(PE·PP 등), 비닐류(필름류) 이물질 제거 및 라벨·부속품 분리",
    11: "발포합성수지(스티로폼) 완충재·용기 세척 및 이물질·테이프 제거",
    12: "의류·원단류, 폐식용유, 영농폐기물, 폐형광등, 폐건전지 전용수거함 배출",
    13: "세부요령: 종이팩, 유리병, 금속캔, 기타캔류(부탄가스·살충제·스프레이 용기 가스 제거)",
    14: "세부요령: 합성수지류(플라스틱 용기·트레이), 비닐포장재·일회용비닐봉투, 스티로폼 완충재",
    15: "세부요령: 종이류(신문·책자·상자), 고철류·비철금속, 의류 및 원단류",
    16: "폐가전제품 무상방문수거(1599-0903), 대형·소형가전, 대형폐기물 배출",
    17: "음식물류폐기물 배출요령 및 제외 품목(핵과류 씨, 갑각류·어패류 껍데기, 닭뼈·생선뼈, 티백, 한약재, 복어 내장)",
    18: "음식물류폐기물로 넣어서는 안 되는 물질(채소 뿌리·껍질, 딱딱한 과일씨·껍데기, 뼈, 조개·달걀껍데기, 차·한약 찌꺼기)",
    19: "유해폐기물: 폐형광등, 폐건전지, 폐의약품(약국·보건소 전용수거함, 1차 포장재 투입·2차 포장재 분리)",
    20: "가연성폐기물, 불연성폐기물(깨진 유리, 내열유리, 도자기, 화분, 타일 등), 기타폐기물(아이스팩, 에어캡, 연탄재)",
    21: "FAQ 종이류: 영수증·감열지 종량제 배출, 핸드타월, 휴지, 코팅지, 스프링 책자, 종이컵",
    22: "FAQ 종이팩·유리병: 세척·압착, 깨진 유리 신문지 감싸 종량제·특수규격마대, 내열유리 특수마대",
    23: "FAQ 유리병·금속캔·페트병: 병뚜껑, 알루미늄 호일, 부탄가스통 노즐·구멍 가스 제거 후 캔류 배출, 페인트통",
    24: "FAQ 페트병·플라스틱류·스티로폼류: 펌핑식 용기(노즐·스프링 분리 후 세척), 고무대야, 완구류, 알약 포장재(플라스틱+알루미늄 종량제)",
    25: "FAQ 비닐류·기타: 과자·빵·라면봉지, 뽁뽁이, 아이스팩, 시럽약·가루약 등 폐의약품 약국·보건소 배출",
    26: "폐기물관리법 과태료 부과기준(투기·매립·소각 위반 차수별 금액)",
}

FAQ_SECTION_HEADERS = {
    "종이류",
    "종이팩",
    "유리병",
    "금속캔(철캔, 알루미늄캔)",
    "페트병",
    "플라스틱류",
    "스티로폼류",
    "비닐류",
    "기타",
}


def classify_page(page_num: int) -> str:
    if page_num <= 2:
        return "표지_목차"
    if page_num <= 16:
        return "재활용품_폐가전_배출요령"
    if page_num <= 18:
        return "음식물류폐기물"
    if page_num == 19:
        return "유해폐기물"
    if page_num == 20:
        return "가연성_불연성_기타폐기물"
    if page_num <= 25:
        return "분리배출_앱_FAQ"
    if page_num == 26:
        return "과태료_부과기준"
    if page_num <= 34:
        return "분리배출_품목_사전"
    return "부록_표지"


def extract_clean_lines(raw_text: str, page_num: int) -> list[str]:
    lines: list[str] = []
    for line in raw_text.splitlines():
        s = re.sub(r"\s+", " ", line).replace("\x00", "").strip()
        if not s:
            continue
        if re.fullmatch(r"(재활용품 분리배출\s*)?\d{1,2}(\s*재활용품 분리배출)?", s):
            continue
        if s == "※ 품목별 분리배출 방법은 지자체별 여건에 따라 일부 달라질 수 있음":
            continue
        lines.append(s)

    if 28 <= page_num <= 34:
        merged: list[str] = []
        for s in lines:
            if (
                merged
                and len(merged[-1]) <= 24
                and not merged[-1].endswith(("배출", "처리", "참고", "불가", "가능"))
                and not re.fullmatch(r"[가-하]|품목 구분 배출방법", s)
            ):
                merged[-1] = f"{merged[-1]} {s}"
            else:
                merged.append(s)
        lines = merged

    return lines


def split_faq_lines(lines: list[str]) -> list[tuple[str, str]]:
    """FAQ 페이지를 Q&A 단위로 나누고 직전 품목/섹션 소제목을 함께 유지한다."""
    active_section = ""
    current_qa: list[str] = []
    qa_pairs: list[tuple[str, str]] = []

    for s in lines:
        if s == "08. 분리배출 앱 FAQ":
            continue
        if re.match(r"^Q\s*:", s):
            if current_qa:
                qa_pairs.append((active_section, "\n".join(current_qa).strip()))
                current_qa = []
            current_qa.append(s)
        elif not current_qa and s in FAQ_SECTION_HEADERS:
            active_section = s
        elif current_qa:
            if s in FAQ_SECTION_HEADERS:
                active_section = s
            else:
                current_qa.append(s)

    if current_qa:
        qa_pairs.append((active_section, "\n".join(current_qa).strip()))

    return [
        (f"Q{idx:02d}", f"[품목 구분: {sec}]\n{body}" if sec else body)
        for idx, (sec, body) in enumerate(qa_pairs, start=1)
    ]


def build_env_guide_docs(pdf_path: Path, out_path: Path) -> list[dict[str, Any]]:
    if not pdf_path.exists():
        raise FileNotFoundError(f"가이드라인 PDF를 찾을 수 없습니다: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    docs: list[dict[str, Any]] = []

    for page_num, page in enumerate(reader.pages, start=1):
        lines = extract_clean_lines(page.extract_text() or "", page_num)
        if not lines:
            continue

        category = classify_page(page_num)
        hint = PAGE_TOPIC_HINTS.get(page_num, "")

        if 21 <= page_num <= 25:
            units = split_faq_lines(lines)
        else:
            units = [(f"P{page_num:02d}", "\n".join(lines).strip())]

        for chunk_idx, (suffix, body) in enumerate(units, start=1):
            if 21 <= page_num <= 25:
                doc_id = f"ENV_PDF_P{page_num:02d}_{suffix}"
                title = f"재활용품 분리배출 가이드라인(환경부) - {page_num}쪽 ({suffix})"
            else:
                doc_id = f"ENV_PDF_P{page_num:02d}"
                title = f"재활용품 분리배출 가이드라인(환경부) - {page_num}쪽"

            header = f"[재활용품 분리배출 가이드라인(환경부) {page_num}쪽 | {category}]"
            content = f"{header}\n핵심 주제/품목: {hint}\n{body}" if hint else f"{header}\n{body}"

            docs.append(
                {
                    "doc_id": doc_id,
                    "title": title,
                    "source_type": "external_guide",
                    "source_file": pdf_path.name,
                    "region": "전국",
                    "sido": "전국",
                    "sigungu": "",
                    "category": category,
                    "page": page_num,
                    "chunk_index": chunk_idx,
                    "content": content,
                }
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8")
    return docs


def main() -> None:
    parser = argparse.ArgumentParser(description="환경부 분리배출 가이드라인 PDF 정제 스크립트(청크 세분화)")
    parser.add_argument(
        "--input-pdf",
        type=Path,
        default=Path("data/raw/external/재활용품 분리배출 가이드라인(환경부).pdf"),
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=Path("data/processed/env_guide_docs.json"),
    )
    args = parser.parse_args()

    docs = build_env_guide_docs(args.input_pdf, args.output_json)
    print(f"환경부 가이드라인 청크 생성 완료: {len(docs)}건 -> {args.output_json}")


if __name__ == "__main__":
    main()