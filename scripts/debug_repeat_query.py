"""같은 질문을 여러 번 돌려서 검색·인용이 흔들리는지 확인하는 디버깅 스크립트.

사용법:
    python scripts/debug_repeat_query.py "실내등 유리 커버 버리는 법?" 3
"""

import asyncio
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))   # src 를 import 할 수 있게 프로젝트 루트를 경로에 추가

from src.graph.workflow import build_workflow  # noqa: E402

DEFAULT_QUERY = "실내등 유리 커버 버리는 법?"
DEFAULT_TIMES = 3


async def run(query: str, times: int) -> None:
    """같은 질문을 times 번 돌리고 search_query, 검색 결과, 인용 문서를 출력한다."""
    app = build_workflow()
    for i in range(1, times + 1):
        state = await app.ainvoke({
            "user_query": query,
            "user_region": "",
            "user_facility": "",
            "retry_count": 0,
            "retrieved_chunks": [],
            "mcp_results": [],
        })
        retrieved = [c.doc_id for c in state.get("retrieved_chunks", [])]
        answer = state.get("final_answer")
        cited = [c.doc_id for c in (answer.citations if answer else [])]
        print(f"\n[{i}회차]")
        print(f"  search_query = {state.get('search_query')}")
        print(f"  검색 = {retrieved}")
        print(f"  인용 = {cited}")
        print(f"  분류 = {answer.disposal_category if answer else None}")


if __name__ == "__main__":
    query = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_QUERY
    times = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_TIMES
    asyncio.run(run(query, times))
