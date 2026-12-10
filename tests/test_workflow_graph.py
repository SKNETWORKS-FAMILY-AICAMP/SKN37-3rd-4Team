"""그래프 구조 테스트: 필요한 엣지가 빠지지 않았는지 LLM 없이 확인한다.

배경: 되묻기 노드를 추가하다 parse_query → retrieve_docs 엣지가 지워졌는데
      에러 없이 모든 답변이 비어 버린 적이 있다 (2026-12-10, 평가 0/15 · 0/26).
"""

from src.graph.workflow import build_workflow

START = "__start__"
END = "__end__"

# 꼭 있어야 하는 엣지: (출발 노드, 도착 노드)
REQUIRED_EDGES = {
    # 입구 분기
    (START, "price_lookup"),
    (START, "ask_clarify"),
    (START, "parse_query"),
    # 기본 흐름
    ("parse_query", "retrieve_docs"),        # 2026-12-10에 빠졌던 엣지
    ("retrieve_docs", "mcp_tools"),
    ("retrieve_docs", "evidence_guard"),
    ("mcp_tools", "evidence_guard"),
    # guard 다음 분기
    ("evidence_guard", "generate_answer"),
    ("evidence_guard", "retrieve_docs"),     # 재검색
    ("evidence_guard", "fallback_answer"),
    # 끝
    ("price_lookup", END),
    ("ask_clarify", END),
    ("generate_answer", END),
    ("fallback_answer", END),
}


def get_edges():
    """컴파일된 그래프의 엣지를 (출발, 도착) 집합으로 돌려준다."""
    graph = build_workflow().get_graph()
    return {(edge.source, edge.target) for edge in graph.edges}


def test_required_edges_exist():
    """꼭 있어야 하는 엣지가 하나도 빠지지 않았다."""
    missing = REQUIRED_EDGES - get_edges()
    assert not missing, f"빠진 엣지: {missing}"


def test_no_unexpected_edges():
    """정답지에 없는 엣지가 생기지 않았다.

    LangGraph는 나가는 엣지가 없는 노드를 에러 없이 END에 자동 연결한다.
    (예: parse_query → retrieve_docs가 지워지면 parse_query → __end__가 생김)
    그래서 '막다른 노드' 대신 '예상하지 못한 엣지'로 확인한다.
    """
    extra = get_edges() - REQUIRED_EDGES
    assert not extra, f"예상하지 못한 엣지: {extra}"