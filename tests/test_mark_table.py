"""mark_table.py 되묻기 로직 테스트

측정 스크립트(scripts/measure_clarify_v2.py, 17/17)의 질문을 그대로 옮겼다.
DB 대신 실제 마크 표와 같은 모양의 가짜 메타데이터를 쓴다.
"""

import pytest

from src.rag.mark_table import (
    build_clarify_message,
    build_mark_table,
    needs_clarify,
)

# ── 가짜 메타데이터: 실제 마크 표(측정 스크립트 출력)와 같은 모양 ──
PLASTIC_CODES = ["PET", "HDPE", "LDPE", "PP", "PS", "OTHER"]

FAKE_METADATAS = (
    [{"mark_text": "플라스틱", "material": code} for code in PLASTIC_CODES]
    + [{"mark_text": "비닐류", "material": code} for code in PLASTIC_CODES]
    + [
        {"mark_text": "캔류", "material": "철"},
        {"mark_text": "캔류", "material": "알루미늄"},
        {"mark_text": "무색페트", "material": "종량제 배출"},   # 재질이 아닌 표시 → 빠져야 함
        {"mark_text": "플라스틱", "material": "종량제 배출"},
        {"mark_text": "유리", "material": ""},                 # 공란 → 빠져야 함
        {"mark_text": "도포·첩합"},                             # material 없음 → 빠져야 함
        {"title": "Q&A 문서", "material": "OTHER"},            # 마크 문서 아님 → 빠져야 함
    ]
)


@pytest.fixture
def mark_table():
    return build_mark_table(FAKE_METADATAS)


# ── 1. 마크 표 만들기 ─────────────────────
def test_build_mark_table_skips_non_materials(mark_table):
    """재질이 아닌 표시·공란·material 없음은 표에 들어가지 않는다."""
    assert "종량제 배출" not in mark_table
    assert "" not in mark_table


def test_build_mark_table_groups_by_material(mark_table):
    """같은 재질 코드끼리 분류가 모인다."""
    assert mark_table["OTHER"] == {"플라스틱", "비닐류"}
    assert mark_table["철"] == {"캔류"}


def test_build_mark_table_skips_non_mark_docs(mark_table):
    """mark_text가 없는 문서(Q&A 등)는 분류에 섞이지 않는다."""
    assert None not in mark_table["OTHER"]


# ── 2. 되묻기 판정 (측정 스크립트 17개) ──────
ASK_QUERIES = [
    "OTHER 표시는 뭐야?",
    "OTHER 마크 있으면 어떻게 버려?",
    "아더 표시 있는 건 어떻게 버려?",
    "other 표시 뭐야",
    "PP 표시는 뭐야?",
    "PS 표시 있으면 어떻게 버려?",
]

NO_ASK_QUERIES = [
    "플라스틱 OTHER 용기는 어떻게 버려?",
    "비닐류 OTHER 포장지는 어떻게 버려?",
    "페트병은 어떻게 버려?",
    "PET병은 어떻게 버려?",
    "PP 용기는 어떻게 버려?",
    "유리병은 어떻게 버려?",
    "아이스팩은 어떻게 버려?",
    "PS 컵은 어떻게 버려?",
    "HDPE 통은 어떻게 버려?",
    "LDPE 봉지는 어떻게 버려?",
    "종량제 배출은 어떻게 해?",
]


@pytest.mark.parametrize("query", ASK_QUERIES)
def test_needs_clarify_asks(query, mark_table):
    """분류를 밝히지 않은 재질 코드 질문은 되묻는다."""
    assert needs_clarify(query, mark_table)


@pytest.mark.parametrize("query", NO_ASK_QUERIES)
def test_needs_clarify_does_not_ask(query, mark_table):
    """분류를 밝혔거나 마크와 상관없는 질문은 되묻지 않는다."""
    assert not needs_clarify(query, mark_table)


# ── 3. 되묻는 문장 ────────────────────────
def test_clarify_message_contains_examples(mark_table):
    """되묻는 문장에 분류별 예시 질문이 들어간다."""
    message = build_clarify_message(["OTHER"], mark_table)
    assert "'플라스틱 OTHER 용기'" in message
    assert "'비닐류 OTHER 포장지'" in message


@pytest.mark.parametrize("material", PLASTIC_CODES)
def test_clarify_examples_do_not_ask_again(material, mark_table):
    """예시 질문을 그대로 다시 물으면 되묻기가 또 발동하지 않는다 (무한 되묻기 방지)."""
    message = build_clarify_message([material], mark_table)
    # 작은따옴표 사이의 글자가 예시 질문 → 홀수 번째 조각
    examples = message.split("'")[1::2]
    assert len(examples) == 2
    for example in examples:
        assert not needs_clarify(example, mark_table), example