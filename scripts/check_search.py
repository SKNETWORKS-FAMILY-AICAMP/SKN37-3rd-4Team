"""혼자 확인용 검색 테스트 스크립트.

qa_docs.json(100) + mark_docs.json(25)를 임시 Chroma DB에 넣고,
source_type 필터를 걸어 질문했을 때 기대한 문서가 상위 k개 안에 나오는지 확인한다.
임베딩은 팀원 저장소와 같은 text-embedding-3-small 을 쓴다.
"""

import json
import shutil
from pathlib import Path

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings

# ── 경로 ──────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
DOC_FILES = [PROCESSED_DIR / "qa_docs.json", PROCESSED_DIR / "mark_docs.json"]
EVAL_SET_PATH = BASE_DIR / "data" / "eval" / "qa_eval_set.json"   # 바꾼 질문 + 정답 doc_id (사람 검수본)
CHROMA_DIR = BASE_DIR / "data" / "chroma_check"   # 혼자 확인용 (.gitignore 에 추가!)

# ── 설정 ──────────────────────────────────────────────
EMBEDDING_MODEL = "text-embedding-3-small"
COLLECTION_NAME = "check_search"
TOP_K = 3

# 마크 테스트: (질문, 정답 item_name 에 들어 있어야 하는 글자)
MARK_TEST_CASES = [
    ("PP 마크 어떻게 버려?", "플라스틱 PP"),
    ("OTHER 표시는 뭐야?", "OTHER"),
    ("과자봉지에 비닐류 PP라고 적혀 있어. 어떻게 버려?", "비닐류 PP"),
    ("빨간색 분리배출 마크는 뭐야?", "도포·첩합"),
    ("멸균팩 표시 있는 우유팩 어떻게 버려?", "멸균팩"),
    ("캔류 알루미늄 마크 붙은 캔은?", "캔류 알루미늄"),
]


def load_documents(paths: list[Path]) -> list[Document]:
    """JSON 파일들을 읽어 LangChain Document 리스트로 바꾼다.

    content 는 page_content 로, 나머지 키는 metadata 로 넣는다.
    Chroma 메타데이터에는 None 을 넣을 수 없어서 값이 None 인 키는 뺀다.
    """
    documents = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            docs = json.load(f)
        for doc in docs:
            metadata = {k: v for k, v in doc.items() if k != "content" and v is not None}
            documents.append(Document(page_content=doc["content"], metadata=metadata))
        print(f"불러옴: {path.name} {len(docs)}건")
    return documents


def build_vector_store(documents: list[Document]) -> Chroma:
    """임시 DB 폴더를 비우고 문서를 임베딩해서 새로 적재한다."""
    if CHROMA_DIR.exists():
        shutil.rmtree(CHROMA_DIR)   # 실행할 때마다 새로 만들어서 중복 적재를 막음
    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    ids = [doc.metadata["doc_id"] for doc in documents]
    return Chroma.from_documents(
        documents=documents,
        embedding=embeddings,
        ids=ids,
        collection_name=COLLECTION_NAME,
        persist_directory=str(CHROMA_DIR),
    )


def search(store: Chroma, query: str, source_type: str) -> list[tuple[Document, float]]:
    """source_type 필터를 걸어 상위 TOP_K 문서와 거리(작을수록 비슷함)를 돌려준다."""
    return store.similarity_search_with_score(query, k=TOP_K, filter={"source_type": source_type})


def print_results(query: str, results: list[tuple[Document, float]]) -> None:
    """검색 결과를 한 줄씩 보기 좋게 출력한다."""
    print(f"\nQ. {query}")
    for rank, (doc, score) in enumerate(results, start=1):
        print(f"  {rank}. [{doc.metadata['doc_id']}] {doc.metadata['item_name']}  (거리 {score:.3f})")


def run_mark_test(store: Chroma) -> None:
    """마크 질문이 기대한 마크 문서를 상위 TOP_K 안에서 찾는지 확인한다."""
    print("\n========== 마크 검색 테스트 (external_mark) ==========")
    hits = 0
    for query, expected in MARK_TEST_CASES:
        results = search(store, query, "external_mark")
        print_results(query, results)
        hit = any(expected in doc.metadata["item_name"] for doc, _ in results)
        hits += hit
        print(f"  → 기대: '{expected}' {'✅' if hit else '❌'}")
    print(f"\n마크 Hit@{TOP_K}: {hits}/{len(MARK_TEST_CASES)}")


def run_qa_test(store: Chroma) -> None:
    """바꾼 질문(query)으로 검색했을 때 정답 문서(answer_doc_id)가 상위 TOP_K 안에 나오는지 확인한다.

    정답 문서는 DB에 들어 있고, 질문만 사용자 말투로 바뀌어 있다.
    → "다르게 물어봐도 맞는 문서를 찾는가?"를 잰다.
    """
    print("\n========== Q&A 검색 테스트 (external_qa) ==========")
    with open(EVAL_SET_PATH, encoding="utf-8") as f:
        eval_set = json.load(f)

    not_reviewed = sum(not item["reviewed"] for item in eval_set)
    if not_reviewed:
        print(f"⚠️ 아직 검수 안 한 질문 {not_reviewed}개가 있어요 (reviewed: false)")

    hits, rank_one = 0, 0
    for item in eval_set:
        results = search(store, item["query"], "external_qa")
        ids = [doc.metadata["doc_id"] for doc, _ in results]
        hit = item["answer_doc_id"] in ids
        hits += hit
        rank_one += bool(ids) and ids[0] == item["answer_doc_id"]
        rank = ids.index(item["answer_doc_id"]) + 1 if hit else "-"
        top1 = results[0][0].metadata["item_name"] if results else "-"
        print(f"{'✅' if hit else '❌'} [{item['answer_doc_id']}] {item['item_name']} | 순위 {rank} | 1위: {top1}")
        print(f"     Q. {item['query']}")

    print(f"\nQ&A Hit@1: {rank_one}/{len(eval_set)}")
    print(f"Q&A Hit@{TOP_K}: {hits}/{len(eval_set)}")


if __name__ == "__main__":
    load_dotenv()   # .env 의 OPENAI_API_KEY 를 환경변수로 불러옴
    documents = load_documents(DOC_FILES)
    store = build_vector_store(documents)
    print(f"적재 완료: {store._collection.count()}건 → {CHROMA_DIR}")

    run_mark_test(store)
    run_qa_test(store)
