import json
import random
import re
from pathlib import Path

import pymupdf

# ==========================================
# 경로·상수
# ==========================================
BASE_DIR = Path(__file__).resolve().parent.parent

PDF_PATH = BASE_DIR / "data" / "raw" / "external" / "recycling_app_qa_2026.pdf"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
DOCS_PATH = PROCESSED_DIR / "qa_docs.json"
TEST_SET_PATH = PROCESSED_DIR / "qa_test_set.json"

SOURCE_FILE = "recycling_app_qa_2026.pdf"
SOURCE_URL = "https://www.paju.go.kr/webcontent/ckeditor/2026/4/8/74a0d78c-e755-4152-b2e8-9c5c4d36e980.pdf"
COLLECTED_AT = "2026-12-09"

HEADER_KEYWORDS = ["분리배출 앱", "Q&A 사례 100"]
DATE_PATTERN = r"\d{4}-\d{2}-\d{2}"
CHAPTER_ITEM_PATTERN = r"\d{2}\. "

START_PAGE = 5
SPLIT_X = 120       # 이보다 왼쪽이면 왼쪽 박스(번호·품목명·날짜)
FOOTER_Y = 780      # 이보다 아래면 쪽번호 영역
ROW_TOLERANCE = 20  # 질문이 번호보다 살짝 아래에 있어서 주는 여유값

TEST_SIZE = 20
RANDOM_SEED = 42


# ==========================================
# 1. 텍스트 읽기·정리
# ==========================================
def get_lines(page):
    """페이지 텍스트를 줄 리스트로 돌려줍니다 (빈 줄 제외)."""
    raw_lines = page.get_text().split("\n")
    return [line.strip() for line in raw_lines if line.strip()]


def remove_header(lines):
    """반복 머리글과 맨 위 쪽번호를 지웁니다."""
    lines = [line for line in lines if not any(keyword in line for keyword in HEADER_KEYWORDS)]
    if lines and lines[0].isdigit():
        lines = lines[1:]
    return lines


def join_lines(lines):
    """여러 줄을 공백 하나로 이어 붙입니다."""
    text = " ".join(lines)
    return re.sub(r"\s+", " ", text).strip()


def is_chapter_page(lines):
    """챕터 표지 페이지인지 판별합니다."""
    if any(line.endswith("?") for line in lines):
        return False
    return any(re.match(CHAPTER_ITEM_PATTERN, line) for line in lines)


# ==========================================
# 2. 좌표 기반 Q&A 추출
# ==========================================
def get_positioned_lines(page):
    """페이지의 줄들을 (x, y, 글자) 목록으로 돌려줍니다."""
    results = []
    for block in page.get_text("dict")["blocks"]:
        if block["type"] != 0:          # 0 = 글자, 1 = 이미지
            continue
        for line in block["lines"]:
            text = "".join(span["text"] for span in line["spans"]).strip()
            if not text:
                continue
            x0, y0 = line["bbox"][0], line["bbox"][1]
            results.append((x0, y0, text))
    return results


def parse_page_qa(page):
    """한 페이지에서 좌표로 Q&A를 잘라냅니다."""
    lines = []
    for x0, y0, text in get_positioned_lines(page):
        if any(keyword in text for keyword in HEADER_KEYWORDS) or y0 > FOOTER_Y:
            continue
        lines.append((x0, y0, text))

    # 왼쪽 박스의 "숫자만 있는 줄" = 각 row의 시작점
    row_starts = sorted(y0 for x0, y0, text in lines if x0 < SPLIT_X and text.isdigit())

    rows = [{"left": [], "right": []} for _ in row_starts]
    for x0, y0, text in sorted(lines, key=lambda l: l[1]):
        idx = None
        for i, start in enumerate(row_starts):
            if start <= y0 + ROW_TOLERANCE:
                idx = i
        if idx is None:
            continue
        side = "left" if x0 < SPLIT_X else "right"
        rows[idx][side].append(text)

    results = []
    for row in rows:
        number, date, item_lines = None, "", []
        for text in row["left"]:
            if text.isdigit():
                number = int(text)
            elif re.fullmatch(DATE_PATTERN, text):
                date = text
            else:
                item_lines.append(text)

        question_lines, answer_lines = [], []
        in_question = True
        for text in row["right"]:
            if in_question:
                question_lines.append(text)
                if text.endswith("?"):
                    in_question = False
            else:
                answer_lines.append(text)

        results.append({
            "question": join_lines(question_lines),
            "answer": join_lines(answer_lines),
            "date": date,
            "item": join_lines(item_lines),
            "number": number,
        })
    return results


# ==========================================
# 3. 청크·메타데이터
# ==========================================
def build_document(qa, index):
    """Q&A 1건을 청크 문서(글 + 메타데이터)로 만듭니다."""
    content = f"[품목] {qa['item']}\n질문: {qa['question']}\n답변: {qa['answer']}"
    return {
        "doc_id": f"QA_{index:03d}",
        "title": f"내 손안의 분리배출 Q&A - {qa['item']}",
        "source_type": "external_qa",
        "source_file": SOURCE_FILE,
        "source_url": SOURCE_URL,
        "region": "전국",
        "sido": "전국",
        "sigungu": "공통",
        "category": qa["chapter"],
        "item_name": qa["item"],
        "page": qa["page"],
        "date": qa["date"],
        "collected_at": COLLECTED_AT,
        "content": content,
        # 테스트 채점용 원본
        "question": qa["question"],
        "answer": qa["answer"],
    }


# ==========================================
# 4. 테스트셋 분리·저장
# ==========================================
def split_test_set(docs):
    """챕터별로 골고루 TEST_SIZE건을 테스트용으로 떼어냅니다."""
    rng = random.Random(RANDOM_SEED)

    by_chapter = {}
    for doc in docs:
        by_chapter.setdefault(doc["category"], []).append(doc)

    test_ids = set()
    # 1차: 챕터마다 1건씩
    for chapter_docs in by_chapter.values():
        test_ids.add(rng.choice(chapter_docs)["doc_id"])

    # 2차: Q&A가 많은 챕터부터 1건씩 더
    big_chapters = sorted(by_chapter.values(), key=len, reverse=True)
    for chapter_docs in big_chapters:
        if len(test_ids) >= TEST_SIZE:
            break
        remaining = [d for d in chapter_docs if d["doc_id"] not in test_ids]
        if remaining:
            test_ids.add(rng.choice(remaining)["doc_id"])

    test_docs = [doc for doc in docs if doc["doc_id"] in test_ids]
    train_docs = [doc for doc in docs if doc["doc_id"] not in test_ids]
    return train_docs, test_docs


def save_json(path, data):
    """데이터를 JSON 파일로 저장합니다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ==========================================
# 실행
# ==========================================
if __name__ == "__main__":
    pdf = pymupdf.open(PDF_PATH)

    all_qa = []
    chapter_expected = {}   # {챕터: 표지 목록 개수}
    chapter_counts = {}     # {챕터: 추출 개수}
    current_chapter = None

    for num in range(START_PAGE, len(pdf)):
        page = pdf[num]
        lines = remove_header(get_lines(page))

        if is_chapter_page(lines):
            current_chapter = lines[0]
            chapter_expected[current_chapter] = sum(
                1 for line in lines if re.match(CHAPTER_ITEM_PATTERN, line)
            )
            chapter_counts[current_chapter] = 0
        elif current_chapter is not None:
            for qa in parse_page_qa(page):
                qa["chapter"] = current_chapter
                qa["page"] = num + 1          # 인쇄된 쪽번호
                all_qa.append(qa)
                chapter_counts[current_chapter] += 1

    pdf.close()

    # 검증 1: 챕터별 개수
    for chapter, expected in chapter_expected.items():
        count = chapter_counts[chapter]
        mark = "✅" if count == expected else "❌"
        print(f"{mark} {chapter}: 목록 {expected} / 추출 {count}")
    print("전체 Q&A 개수:", len(all_qa))

    # 검증 2: 빈 칸 있는 Q&A
    empty = [
        qa for qa in all_qa
        if not (qa["question"] and qa["answer"] and qa["date"] and qa["item"]) or qa["number"] is None
    ]
    print("빈 칸 있는 Q&A:", len(empty))

    # 청크 만들기 → 테스트 분리 → 저장
    docs = [build_document(qa, i) for i, qa in enumerate(all_qa, start=1)]
    train_docs, test_docs = split_test_set(docs)

    save_json(DOCS_PATH, docs)
    save_json(TEST_SET_PATH, test_docs)

    print(f"저장 완료: DB용 {len(docs)}건 (전체) / 평가 정답 목록 {len(test_docs)}건")
    print("테스트 챕터 분포:", {c: sum(1 for d in test_docs if d["category"] == c) for c in chapter_expected})
    print("\n청크 예시:\n" + train_docs[0]["content"])