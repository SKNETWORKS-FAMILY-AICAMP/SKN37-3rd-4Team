"""
되묻기 조건 측정 스크립트

목적
    검색 결과 상위 문서에 '같은 material(재질 코드), 다른 mark_text(분류)'인
    마크 문서가 함께 있는지 확인한다. 있으면 되묻기가 필요한 애매한 질문으로 본다.
    예) MARK_008(플라스틱 OTHER) + MARK_015(비닐류 OTHER) → "OTHER" 충돌 → 되묻기

원칙
    - 팀 코드는 수정하지 않는다. RetrievedChunk에 mark_text·material이 없으므로
      doc_id로 Chroma에서 메타데이터를 다시 조회한다.
    - LLM을 부르지 않고 검색만 한다. 결과가 매번 같아서 질문당 1번만 돌리면 된다.

한계
    - 원래 질문으로 검색한다. 실제 그래프는 parse 노드가 만든 search_query로 검색하므로,
      여기서 통과해도 그래프에 넣은 뒤 debug_repeat_query.py로 다시 확인해야 한다.

실행
    python scripts/measure_clarify_condition.py
"""

import chromadb

from src.rag.retriever import retrieve_guidelines

# ── DB 설정 ─────────────────────────────
DB_PATH = "data/chroma_db_v2"
COLLECTION_NAME = "waste_rules_v2"

# ── 검색 설정 (retrieve_node.py와 같은 값) ──
REGION = "전국"      # parse가 지역을 못 뽑았을 때 기본값
FACILITY = "공통"    # parse가 시설을 못 뽑았을 때 기본값
TOP_K = 4            # 그래프가 답변에 쓰는 문서 개수

# ── 기대 결과 ────────────────────────────
ASK = True        # 되묻기가 발동해야 함
NO_ASK = False    # 발동하면 안 됨
UNKNOWN = None    # 미리 정하지 않고 결과를 보고 판단

# ── 측정할 질문: (질문, 기대 결과) ─────────
TEST_QUERIES = [
    # 애매한 질문: 플라스틱 OTHER / 비닐류 OTHER 중 무엇인지 모름
    ("OTHER 표시는 뭐야?", ASK),
    ("OTHER 마크 있으면 어떻게 버려?", ASK),
    ("아더 표시 있는 건 어떻게 버려?", ASK),
    # 재질을 밝힌 질문: 이미 분류가 정해져 있어 되물을 필요 없음
    ("플라스틱 OTHER 용기는 어떻게 버려?", NO_ASK),
    ("비닐류 OTHER 포장지는 어떻게 버려?", NO_ASK),
    # 일반 질문: 마크와 상관없음
    ("페트병은 어떻게 버려?", NO_ASK),
    ("PP 용기는 어떻게 버려?", NO_ASK),
    ("유리병은 어떻게 버려?", NO_ASK),
    ("아이스팩은 어떻게 버려?", NO_ASK),
    # 확인 필요: PP가 플라스틱·비닐류 양쪽에 있으면 진짜 애매한 질문일 수 있음
    ("PP 표시는 뭐야?", UNKNOWN),
]


def search(query):
    """팀 retriever로 검색하고 doc_id 리스트를 돌려준다."""
    chunks = retrieve_guidelines(
        query_text=query,
        region=REGION,
        facility=FACILITY,
        top_k=TOP_K,
    )
    # RetrievedChunk는 객체라서 점(.)으로 필드를 꺼낸다
    return [chunk.doc_id for chunk in chunks]


def fetch_mark_meta(collection, doc_ids):
    """doc_id 중 마크 문서만 골라 {doc_id: (mark_text, material)}로 돌려준다."""
    # 마크 문서만 남긴다 (Q&A·가이드 문서는 비교 대상이 아님)
    mark_ids = [doc_id for doc_id in doc_ids if doc_id.startswith("MARK_")]

    # 마크 문서가 없으면 DB를 부르지 않고 바로 끝낸다 (일반 질문은 대부분 여기서 끝남)
    if not mark_ids:
        return {}

    # 본문·임베딩은 필요 없으니 메타데이터만 받는다
    result = collection.get(ids=mark_ids, include=["metadatas"])

    mark_meta = {}
    for doc_id, meta in zip(result["ids"], result["metadatas"]):
        material = meta.get("material")
        # 재질 코드가 없는 마크(예: MARK_025 도포·첩합)는 비교할 수 없으니 뺀다
        if material is None:
            continue
        mark_meta[doc_id] = (meta.get("mark_text"), material)
    return mark_meta


def group_by_material(mark_meta):
    """같은 재질 코드끼리 분류를 모아 {material: {mark_text, ...}}로 돌려준다.

    예) {"MARK_008": ("플라스틱", "OTHER"), "MARK_015": ("비닐류", "OTHER")}
        → {"OTHER": {"플라스틱", "비닐류"}}
    """
    groups = {}
    for mark_text, material in mark_meta.values():
        # 그 재질 칸이 없으면 빈 집합을 만들고, 있으면 꺼내서 분류를 넣는다
        # 집합이라 같은 분류가 두 번 들어와도 하나로 합쳐진다
        groups.setdefault(material, set()).add(mark_text)
    return groups


def find_conflicts(groups):
    """분류가 2개 이상인 재질 코드 목록을 돌려준다. 비어 있으면 되묻기 안 함.

    예) {"OTHER": {"플라스틱", "비닐류"}} → ["OTHER"]   (발동)
        {"OTHER": {"플라스틱"}}           → []          (안 함)
    """
    # sorted: 출력 순서를 항상 같게 해서 결과 비교를 쉽게 한다
    return sorted(material for material, mark_texts in groups.items() if len(mark_texts) >= 2)


def label(expected):
    """기대값(True/False/None)을 사람이 읽기 쉬운 글자로 바꾼다."""
    if expected is None:
        return "모름"
    return "발동" if expected else "안 함"


def main():
    client = chromadb.PersistentClient(path=DB_PATH)
    # get_collection: 이미 있는 컬렉션만 가져온다 (이름 오타면 에러가 나서 바로 알 수 있음)
    collection = client.get_collection(COLLECTION_NAME)

    matched = 0
    false_alarm = []   # 발동하면 안 되는데 발동 → 멀쩡한 질문에 되묻기
    missed = []        # 발동해야 하는데 안 함 → 애매한데 그냥 답함

    for query, expected in TEST_QUERIES:
        # 검색 → 마크 메타 → 재질별 묶기 → 충돌 찾기
        doc_ids = search(query)
        mark_meta = fetch_mark_meta(collection, doc_ids)
        conflicts = find_conflicts(group_by_material(mark_meta))
        fired = bool(conflicts)   # 충돌이 하나라도 있으면 발동

        # 기대와 비교 (UNKNOWN은 채점하지 않음)
        if expected is None:
            mark = "❔"
        elif fired == expected:
            mark = "✅"
            matched += 1
        else:
            mark = "❌"
            (false_alarm if fired else missed).append(query)

        print(f"{mark} {query}")
        print(f"   기대={label(expected)} | 실제={label(fired)} | 충돌={conflicts}")
        print(f"   검색={doc_ids}")
        print(f"   마크={mark_meta}")

    # 채점 대상(UNKNOWN 제외) 개수
    known = sum(1 for _, expected in TEST_QUERIES if expected is not None)

    print("\n── 요약 ──")
    print(f"기대와 일치: {matched}/{known}")
    print(f"잘못 발동: {len(false_alarm)}개 {false_alarm}")
    print(f"놓침: {len(missed)}개 {missed}")


if __name__ == "__main__":
    main()