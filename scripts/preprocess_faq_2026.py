"""Extract the numbered Q&A from the team's local copy of the 2026 casebook."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data" / "processed" / "faq_2026.json"
CHAPTER_COUNTS = (10, 3, 4, 10, 10, 4, 5, 8, 7, 10, 10, 19)


def extract_cases(pdf_path: Path) -> list[dict[str, str | int]]:
    cases = []
    counts = [0] * len(CHAPTER_COUNTS)
    chapter = 0
    text_flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    with pymupdf.open(pdf_path) as document:
        for page_number, page in enumerate(document, start=1):
            # The PDF's stream order sometimes puts answers ahead of questions.
            # Read the text by position and use the printed case markers and fonts.
            spans = [
                span for block in page.get_text("dict", flags=text_flags)["blocks"]
                for line in block.get("lines", [])
                for span in line["spans"]
                if span["text"].strip()
            ]
            spans.sort(key=lambda span: (span["bbox"][1], span["bbox"][0]))
            for span in spans:
                if span["font"] == "SDGothicNeoaUni-gBd" and span["size"] > 40 and span["text"].strip().isdigit():
                    printed_chapter = int(span["text"])
                    if printed_chapter != chapter + 1 or printed_chapter > len(counts):
                        raise ValueError(f"예상과 다른 장 번호 · PDF {page_number}쪽")
                    chapter = printed_chapter

            markers = [
                (span["bbox"][1], int(span["text"]))
                for span in spans
                if span["font"] == "SDGyeokdongG207Bk" and span["text"].strip().isdigit()
            ]
            for index, (top, number) in enumerate(markers):
                bottom = markers[index + 1][0] if index + 1 < len(markers) else page.rect.height
                if not chapter or number != counts[chapter - 1] + 1:
                    raise ValueError(f"사례 번호가 연속되지 않습니다 · PDF {page_number}쪽 사례 {number}")
                text_spans = [
                    span for span in spans
                    if top <= span["bbox"][1] < bottom and 145 < span["bbox"][0] < 480
                ]
                question = [span for span in text_spans if span["font"] == "SDGothicNeoaUni-gBd"]
                answer = [span for span in text_spans if span["font"] == "SDGothicNeoaUni-cLt"]
                if not question or not answer or question[-1]["bbox"][1] >= answer[0]["bbox"][1]:
                    raise ValueError(f"질문과 답변을 짝지을 수 없습니다 · PDF {page_number}쪽 사례 {number}")
                cases.append({
                    "id": f"QA2026-{chapter:02d}-{number:02d}",
                    "page": page_number,
                    "question": " ".join(" ".join(span["text"] for span in question).split()),
                    "answer": " ".join(" ".join(span["text"] for span in answer).split()),
                })
                counts[chapter - 1] += 1

    if tuple(counts) != CHAPTER_COUNTS:
        raise ValueError(f"2026년 사례집 장별 문항 수와 일치하지 않습니다 · {counts}")
    return cases


def write_cases(pdf_path: Path, output_path: Path) -> int:
    if pdf_path.resolve() == output_path.resolve():
        raise ValueError("원본 PDF와 출력 JSON 경로는 달라야 합니다.")
    cases = extract_cases(pdf_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_path.parent) as directory:
        staged = Path(directory) / output_path.name
        staged.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        staged.replace(output_path)
    return len(cases)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    count = write_cases(args.pdf, args.output)
    print(f"{count}개 사례 저장 · {args.output}")


if __name__ == "__main__":
    main()
