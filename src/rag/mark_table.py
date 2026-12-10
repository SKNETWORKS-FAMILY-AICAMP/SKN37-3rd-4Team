"""
마크 재질 되묻기 로직

질문에 재질 코드(OTHER, PP ...)만 있고 분류(플라스틱, 비닐류 ...)가 없으면
되물어야 할 재질 목록을 돌려준다. 그래프 노드는 이 모듈을 부르기만 한다.

- DB를 직접 부르지 않는다. 메타데이터 리스트를 받아 표를 만든다 (테스트하기 쉽게)
- 판정은 원래 질문(user_query)으로 한다. parse가 만든 search_query는 매번 달라진다

검증: scripts/measure_clarify_v2.py (17/17)
"""

import re

# ── 상수 ────────────────────────────────
# 재질 코드가 아닌 표시 (별표 비고 4: 부속은 종량제, 몸체는 원래 마크대로 → 되물을 필요 없음)
NON_MATERIAL_LABELS = {"종량제 배출"}

# 질문 속 별명 → 재질 코드
MATERIAL_ALIASES = {
    "아더": "OTHER",
}

# 분류 → 질문에서 그 분류를 뜻하는 말
# 원칙: 딱딱한 모양 = 플라스틱, 얇은 막 = 비닐류 (여기 없는 분류는 분류 이름 그대로 찾는다)
MARK_TEXT_WORDS = {
    "플라스틱": ["플라스틱", "용기", "병", "통", "컵", "뚜껑"],
    "비닐류": ["비닐", "봉지", "봉투", "포장지", "필름", "랩"],
}

# 분류 → 되묻는 문장 속 예시 질문에 붙일 단어
EXAMPLE_WORDS = {
    "플라스틱": "용기",
    "비닐류": "포장지",
}


# ═════════════════════════════════════════
# 마크 표
# ═════════════════════════════════════════
def build_mark_table(metadatas):
    """마크 문서 메타데이터 리스트로 {material: {mark_text, ...}} 표를 만든다.

    예) [{"mark_text": "플라스틱", "material": "OTHER"},
         {"mark_text": "비닐류", "material": "OTHER"}]
        → {"OTHER": {"플라스틱", "비닐류"}}
    """
    table = {}
    for meta in metadatas:
        material = meta.get("material")
        mark_text = meta.get("mark_text")
        # 재질 코드가 없거나("", None) 재질이 아닌 표시면 뺀다
        if not material or material in NON_MATERIAL_LABELS:
            continue
        # 마크 문서가 아니면(mark_text 없음) 뺀다
        if not mark_text:
            continue
        table.setdefault(material, set()).add(mark_text)
    return table


# ═════════════════════════════════════════
# 질문에서 재질 코드 찾기
# ═════════════════════════════════════════
def contains_code(query, code):
    """질문에 재질 코드가 '단어로' 들어 있는지 확인한다.

    - 대소문자를 구분하지 않는다 ("other"도 OTHER로 본다)
    - 앞뒤에 영문자가 붙어 있으면 다른 단어로 본다 ("PET" 안의 "PE"는 PE가 아님)
    """
    pattern = rf"(?<![A-Za-z]){re.escape(code)}(?![A-Za-z])"
    return re.search(pattern, query, flags=re.IGNORECASE) is not None


def find_materials(query, mark_table):
    """질문에 나온 재질 코드 목록을 돌려준다 (별명도 재질 코드로 바꿔서)."""
    found = [material for material in mark_table if contains_code(query, material)]
    for alias, material in MATERIAL_ALIASES.items():
        if alias in query and material in mark_table and material not in found:
            found.append(material)
    return sorted(found)


# ═════════════════════════════════════════
# 되묻기 판정
# ═════════════════════════════════════════
def words_for(mark_text):
    """분류를 뜻하는 말 목록. 별명 표에 없으면 분류 이름 그대로 쓴다."""
    return MARK_TEXT_WORDS.get(mark_text, [mark_text])


def needs_clarify(query, mark_table):
    """되물어야 하는 재질 코드 목록을 돌려준다. 비어 있으면 되묻기 안 함."""
    to_ask = []
    for material in find_materials(query, mark_table):
        mark_texts = mark_table[material]
        # 분류가 하나뿐이면 애매하지 않음
        if len(mark_texts) < 2:
            continue
        # 사용자가 이미 분류를 말했으면 되물을 필요 없음
        mentioned = any(
            word in query
            for mark_text in mark_texts
            for word in words_for(mark_text)
        )
        if not mentioned:
            to_ask.append(material)
    return to_ask


# ═════════════════════════════════════════
# 되묻는 문장
# ═════════════════════════════════════════
def build_clarify_message(materials, mark_table):
    """되묻는 문장을 만든다. 사용자가 그대로 다시 물을 수 있게 예시 질문을 넣는다.

    예) "OTHER 표시는 비닐류, 플라스틱 마크에 모두 있어서 버리는 법이 달라요.
         '비닐류 OTHER 포장지' 또는 '플라스틱 OTHER 용기'처럼 다시 물어봐 주세요."
    """
    # 재질이 여러 개여도 첫 번째로만 안내한다 (한 번에 하나씩 묻는 게 읽기 쉬움)
    material = materials[0]
    mark_texts = sorted(mark_table[material])

    examples = [
        f"{mark_text} {material} {EXAMPLE_WORDS.get(mark_text, '')}".strip()
        for mark_text in mark_texts
    ]
    example_text = " 또는 ".join(f"'{example}'" for example in examples)

    return (
        f"{material} 표시는 {', '.join(mark_texts)} 마크에 모두 있어서 버리는 법이 달라요. "
        f"{example_text}처럼 다시 물어봐 주세요."
    )