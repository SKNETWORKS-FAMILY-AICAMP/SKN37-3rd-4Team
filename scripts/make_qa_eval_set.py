"""Q&A 검색 평가용 '바꾼 질문' 초안 생성 스크립트.

qa_test_set.json(정답 문서 20건)의 원래 질문을
실제 사용자가 채팅창에 칠 법한 말투로 LLM이 바꿔 쓰고,
qa_eval_set.json 으로 저장한다.

⚠️ LLM이 만든 건 '초안'이다. 저장된 파일을 열어 사람이 직접 읽고
   이상한 질문은 고친 뒤 reviewed 를 true 로 바꾼다.
"""

import json
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# ── 경로 ──────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
TEST_SET_PATH = PROCESSED_DIR / "qa_test_set.json"
EVAL_SET_PATH = BASE_DIR / "data" / "eval" / "qa_eval_set.json"

# ── 설정 ──────────────────────────────────────────────
LLM_MODEL = "gpt-5-nano"   # 팀원 저장소 configs/settings.py 의 base_llm_model

# 퓨샷 예시 2개로 말투를 알려준다
PROMPT_TEMPLATE = """너는 분리배출 앱을 쓰는 평범한 20~30대 사용자야.
아래 원래 질문을, 같은 내용을 묻되 채팅창에 짧고 편하게 치는 말투로 바꿔 써.
- 원래 질문의 단어를 그대로 베끼지 말고, 사람들이 실제로 부르는 이름이나 줄임말을 써.
- 한 문장, 40자 이내. 바꾼 질문만 출력해.

예시)
원래: 테이프크리너 리필종이는 어떻게 버리나요?
바꿈: 돌돌이 테이프 다 쓴 거 종이로 버려도 돼?

원래: 깨진 유리컵은 어떻게 배출하나요?
바꿈: 유리컵 깨졌는데 어디다 버려?

원래: {question}
바꿈:"""


def load_json(path: Path) -> list:
    """JSON 파일을 읽어 리스트로 돌려준다."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def paraphrase(llm: ChatOpenAI, question: str) -> str:
    """원래 질문을 사용자 말투로 바꾼 질문 1개를 만든다."""
    response = llm.invoke(PROMPT_TEMPLATE.format(question=question))
    return response.content.strip()


def build_eval_item(test_doc: dict, query: str) -> dict:
    """평가 항목 1개를 만든다. 정답은 doc_id 로 확인한다."""
    return {
        "answer_doc_id": test_doc["doc_id"],
        "item_name": test_doc["item_name"],
        "category": test_doc["category"],
        "original_question": test_doc["question"],
        "query": query,          # 검색에 실제로 쓸 질문 (검수 때 고쳐도 됨)
        "reviewed": False,       # 사람이 확인하면 true 로 바꾸기
    }


def save_json(path: Path, data: list) -> None:
    """리스트를 한글이 깨지지 않게 JSON으로 저장한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    load_dotenv()
    if EVAL_SET_PATH.exists():
        # 검수한 내용을 실수로 덮어쓰지 않도록 멈춘다
        raise SystemExit(f"이미 있어요: {EVAL_SET_PATH}\n다시 만들려면 파일을 직접 지운 뒤 실행하세요.")

    llm = ChatOpenAI(model=LLM_MODEL)
    test_docs = load_json(TEST_SET_PATH)

    eval_set = []
    for test_doc in test_docs:
        query = paraphrase(llm, test_doc["question"])
        eval_set.append(build_eval_item(test_doc, query))
        print(f"[{test_doc['doc_id']}] {test_doc['question']}\n   → {query}")

    save_json(EVAL_SET_PATH, eval_set)
    print(f"\n저장 완료: {EVAL_SET_PATH} ({len(eval_set)}건)")
    print("👉 파일을 열어 질문을 검수하고 reviewed 를 true 로 바꿔 주세요.")
