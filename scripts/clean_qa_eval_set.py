"""qa_eval_set.json 의 망가진 query 정리 스크립트.

LLM 초안에서 생긴 두 가지 오류를 고친다.
1) 퓨샷 예시가 섞여 여러 줄이 된 경우 → 마지막 줄(진짜 질문)만 남김
2) 앞에 '바꿈:' 이 붙은 경우 → 떼어냄
고친 항목은 화면에 보여주고, 나머지(reviewed 등)는 건드리지 않는다.
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
EVAL_SET_PATH = BASE_DIR / "data" / "eval" / "qa_eval_set.json"
PREFIX = "바꿈:"


def clean_query(query: str) -> str:
    """여러 줄이면 마지막 줄만 남기고, 앞의 '바꿈:' 을 떼어낸다."""
    lines = [line.strip() for line in query.split("\n") if line.strip()]
    last = lines[-1] if lines else ""
    if last.startswith(PREFIX):
        last = last[len(PREFIX):].strip()
    return last


if __name__ == "__main__":
    with open(EVAL_SET_PATH, encoding="utf-8") as f:
        eval_set = json.load(f)

    fixed = 0
    for item in eval_set:
        cleaned = clean_query(item["query"])
        if cleaned != item["query"]:
            print(f"[{item['answer_doc_id']}] {item['query']!r}\n   → {cleaned!r}")
            item["query"] = cleaned
            fixed += 1

    with open(EVAL_SET_PATH, "w", encoding="utf-8") as f:
        json.dump(eval_set, f, ensure_ascii=False, indent=2)
    print(f"\n고친 항목: {fixed}개 → {EVAL_SET_PATH}")
