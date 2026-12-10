"""
되묻기 조건 측정 v2: 검색 결과가 아니라 '질문 + 마크 표'로 판단한다.

v1과 다른 점
    v1은 검색 결과에 같은 재질의 다른 분류 문서가 함께 나왔는지 봤다.
    → 두 문서가 함께 검색될지는 검색 운에 달려 있고, 질문 내용을 보지 않아 기각 (5/9).

v2 조건
    ① 질문에 재질 코드(OTHER, PP ...)나 그 별명(아더 ...)이 있다
    ② 마크 표에서 그 재질 코드가 2개 이상의 분류(플라스틱, 비닐류 ...)에 있다
    ③ 질문에 그 분류를 뜻하는 말이 하나도 없다
    → 셋 다 맞으면 되묻기

원칙
    - 팀 코드는 수정하지 않는다.
    - 검색도 LLM도 부르지 않는다. DB는 시작할 때 마크 표를 만들 때 한 번만 읽는다.

실행
    python -m scripts.measure_clarify_v2
"""

import re

import chromadb

# ── DB 설정 ─────────────────────────────
DB_PATH = "data/chroma_db_v2"
COLLECTION_NAME = "waste_rules_v2"
MARK_COUNT = 25   # MARK_001 ~ MARK_025
# 재질 코드가 아닌 표시 (별표 비고 4: 부속은 종량제, 몸체는 원래 마크대로 → 되물을 필요 없음)
NON_MATERIAL_LABELS = {"종량제 배출"}

# ── 별명 표 ──────────────────────────────
# 질문 속 별명 → 재질 코드
MATERIAL_ALIASES = {
    "아더": "OTHER",
}
# 분류 → 질문에서 그 분류를 뜻하는 말 (여기 없는 분류는 분류 이름 그대로 찾는다)
MARK_TEXT_WORDS = {
    "플라스틱": ["플라스틱", "용기", "병", "통", "컵", "뚜껑"],
    "비닐류": ["비닐", "봉지", "봉투", "포장지", "필름", "랩"],
}

# ── 기대 결과 ────────────────────────────
ASK = True
NO_ASK = False
UNKNOWN = None

# ── 측정할 질문: (질문, 기대 결과) ─────────
TEST_QUERIES = [
    # ── 개발용: 지금까지 결과를 보면서 고친 질문 ──
    # 애매한 질문
    ("OTHER 표시는 뭐야?", ASK),
    ("OTHER 마크 있으면 어떻게 버려?", ASK),
    ("아더 표시 있는 건 어떻게 버려?", ASK),
    ("other 표시 뭐야", ASK),
    ("PP 표시는 뭐야?", ASK),                        # 마크 표 확인: PP는 플라스틱·비닐류 둘 다
    # 재질을 밝힌 질문
    ("플라스틱 OTHER 용기는 어떻게 버려?", NO_ASK),
    ("비닐류 OTHER 포장지는 어떻게 버려?", NO_ASK),
    # 일반 질문
    ("페트병은 어떻게 버려?", NO_ASK),
    ("PET병은 어떻게 버려?", NO_ASK),
    ("PP 용기는 어떻게 버려?", NO_ASK),
    ("유리병은 어떻게 버려?", NO_ASK),
    ("아이스팩은 어떻게 버려?", NO_ASK),

    # ── 확인용: 결과를 보기 전에 기대값을 정한 새 질문 ──
    ("PS 컵은 어떻게 버려?", NO_ASK),
    ("HDPE 통은 어떻게 버려?", NO_ASK),
    ("LDPE 봉지는 어떻게 버려?", NO_ASK),
    ("PS 표시 있으면 어떻게 버려?", ASK),
    # 데이터 버그 기록용: material에 '종량제 배출'이 잘못 들어가 있음
    ("종량제 배출은 어떻게 해?", NO_ASK),
]


# ═════════════════════════════════════════
# 덩어리 2. 마크 표 만들기 (시작할 때 한 번)
# ═════════════════════════════════════════
def load_mark_table(collection):
    """마크 문서 전체를 읽어 {material: {mark_text, ...}} 표를 만든다."""
    # f"{i:03d}": 숫자를 세 자리로 맞추고 빈자리는 0으로 채운다 (8 → "008")
    mark_ids = [f"MARK_{i:03d}" for i in range(1, MARK_COUNT + 1)]
    result = collection.get(ids=mark_ids, include=["metadatas"])

    table = {}
    for meta in result["metadatas"]:
        material = meta.get("material")
        # 재질 코드가 없는 마크(예: 도포·첩합)와 재질이 아닌 표시(예: 종량제 배출)는 뺀다
        if material is None or material in NON_MATERIAL_LABELS:
            continue
        table.setdefault(material, set()).add(meta.get("mark_text"))
    return table


def print_mark_table(table):
    """마크 표를 출력한다. 분류가 2개 이상인 재질에는 ⚠️를 붙인다."""
    print("── 마크 표 (재질 코드 → 분류) ──")
    for material in sorted(table):
        mark_texts = sorted(table[material])
        flag = "⚠️" if len(mark_texts) >= 2 else "  "
        print(f"{flag} {material}: {mark_texts}")
    print()


# ═════════════════════════════════════════
# 덩어리 3. 질문에서 재질 코드 찾기
# ═════════════════════════════════════════
def contains_code(query, code):
    """질문에 재질 코드가 '단어로' 들어 있는지 확인한다.

    - 대소문자를 구분하지 않는다 ("other"도 OTHER로 본다)
    - 앞뒤에 영문자가 붙어 있으면 다른 단어로 본다 ("PET" 안의 "PE"는 PE가 아님)
    """
    # (?<![A-Za-z]) : 바로 앞에 영문자가 없어야 함
    # (?![A-Za-z])  : 바로 뒤에 영문자가 없어야 함
    # re.escape     : 코드에 특수문자가 있어도 글자 그대로 찾게 함
    pattern = rf"(?<![A-Za-z]){re.escape(code)}(?![A-Za-z])"
    return re.search(pattern, query, flags=re.IGNORECASE) is not None


def find_materials(query, mark_table):
    """질문에 나온 재질 코드 목록을 돌려준다 (별명도 재질 코드로 바꿔서)."""
    found = [material for material in mark_table if contains_code(query, material)]

    # 별명이 있으면 해당 재질 코드로 추가 (이미 찾은 코드는 중복으로 넣지 않음)
    for alias, material in MATERIAL_ALIASES.items():
        if alias in query and material in mark_table and material not in found:
            found.append(material)
    return sorted(found)


# ═════════════════════════════════════════
# 덩어리 4. 되묻기 판정
# ═════════════════════════════════════════
def words_for(mark_text):
    """분류를 뜻하는 말 목록. 별명 표에 없으면 분류 이름 그대로 쓴다."""
    return MARK_TEXT_WORDS.get(mark_text, [mark_text])


def needs_clarify(query, mark_table):
    """되물어야 하는 재질 코드 목록을 돌려준다. 비어 있으면 되묻기 안 함."""
    to_ask = []
    for material in find_materials(query, mark_table):
        mark_texts = mark_table[material]

        # 분류가 하나뿐이면 애매하지 않음 → 넘어감
        if len(mark_texts) < 2:
            continue

        # 사용자가 이미 분류를 말했는지 확인
        mentioned = any(
            word in query
            for mark_text in mark_texts
            for word in words_for(mark_text)
        )
        if not mentioned:
            to_ask.append(material)
    return to_ask


# ═════════════════════════════════════════
# 덩어리 5. 채점과 출력
# ═════════════════════════════════════════
def label(expected):
    """기대값(True/False/None)을 사람이 읽기 쉬운 글자로 바꾼다."""
    if expected is None:
        return "모름"
    return "발동" if expected else "안 함"


def main():
    client = chromadb.PersistentClient(path=DB_PATH)
    collection = client.get_collection(COLLECTION_NAME)

    # 마크 표는 시작할 때 한 번만 만든다
    mark_table = load_mark_table(collection)
    print_mark_table(mark_table)

    matched = 0
    false_alarm = []   # 발동하면 안 되는데 발동
    missed = []        # 발동해야 하는데 안 함

    for query, expected in TEST_QUERIES:
        materials = find_materials(query, mark_table)
        to_ask = needs_clarify(query, mark_table)
        fired = bool(to_ask)

        if expected is None:
            mark = "❔"
        elif fired == expected:
            mark = "✅"
            matched += 1
        else:
            mark = "❌"
            (false_alarm if fired else missed).append(query)

        print(f"{mark} {query}")
        print(f"   기대={label(expected)} | 실제={label(fired)}")
        print(f"   찾은 재질={materials} | 되물을 재질={to_ask}")

    known = sum(1 for _, expected in TEST_QUERIES if expected is not None)
    print("\n── 요약 ──")
    print(f"기대와 일치: {matched}/{known}")
    print(f"잘못 발동: {len(false_alarm)}개 {false_alarm}")
    print(f"놓침: {len(missed)}개 {missed}")


if __name__ == "__main__":
    main()