"""내 평가셋을 팀 평가 형식(eval_cases.json)으로 바꾸는 스크립트.

data/eval/qa_eval_set.json (Q&A 20) + 마크 질문 6개를
팀 run_eval.py 가 읽는 형식으로 바꿔 data/eval/qa_mark_eval_cases.json 에 저장한다.
정답 문서(doc_id)를 must_cite 에 넣어서, 최종 답변이 그 문서를 근거로 인용하는지 확인한다.
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
EVAL_DIR = BASE_DIR / "data" / "eval"
QA_EVAL_PATH = EVAL_DIR / "qa_eval_set.json"
OUTPUT_PATH = EVAL_DIR / "qa_mark_eval_cases.json"

# 마크 질문: (질문, 정답 doc_id)
# OTHER 는 '플라스틱/비닐류' 중 무엇인지 정해야 정답이 하나로 정해지므로 질문에 '플라스틱'을 넣었다
MARK_CASES = [
    ("PP 마크 있는 플라스틱 용기 어떻게 버려?", "MARK_006"),
    ("플라스틱 OTHER 표시 있는 용기는 어떻게 버려?", "MARK_008"),
    ("과자봉지에 비닐류 PP라고 적혀 있어. 어떻게 버려?", "MARK_013"),
    ("빨간색 분리배출 마크는 뭐야?", "MARK_025"),
    ("멸균팩 표시 있는 우유팩 어떻게 버려?", "MARK_022"),
    ("캔류 알루미늄 마크 붙은 캔은?", "MARK_018"),
]

# 되묻기 질문: 분류를 밝히지 않아 정답이 하나로 정해지지 않는 질문 → 되묻기 답변이 나와야 한다
CLARIFY_CATEGORY = "추가 정보 필요"
CLARIFY_CASES = [
    "PP 마크 어떻게 버려?",
]


def build_case(case_id: str, category: str, query: str, answer_doc_id: str) -> dict:
    """팀 eval_cases.json 형식의 평가 케이스 1개를 만든다."""
    return {
        "id": case_id,
        "category": category,
        "query": query,
        "region": None,
        "facility": None,
        "expected_category_keywords": [],
        "must_cite": [answer_doc_id],
        "should_fallback": False,
    }


if __name__ == "__main__":
    with open(QA_EVAL_PATH, encoding="utf-8") as f:
        qa_eval_set = json.load(f)

    cases = []
    for i, item in enumerate(qa_eval_set, start=1):
        cases.append(build_case(f"QA-EVAL-{i:02d}", "external_qa", item["query"], item["answer_doc_id"]))
    for i, (query, doc_id) in enumerate(MARK_CASES, start=1):
        cases.append(build_case(f"MARK-EVAL-{i:02d}", "external_mark", query, doc_id))
    for i, query in enumerate(CLARIFY_CASES, start=1):
        case = build_case(f"CLARIFY-EVAL-{i:02d}", "clarify", query, "")
        case["must_cite"] = []                                  # 검색을 안 하므로 인용 없음
        case["expected_category_keywords"] = [CLARIFY_CATEGORY]  # 분류로 되묻기인지 확인
        cases.append(case)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(cases, f, ensure_ascii=False, indent=2)
    print(f"저장 완료: {OUTPUT_PATH} (Q&A {len(qa_eval_set)} + 마크 {len(MARK_CASES)} + 되묻기 {len(CLARIFY_CASES)} = {len(cases)}건)")