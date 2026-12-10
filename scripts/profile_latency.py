from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from src.graph.workflow import build_workflow  # noqa: E402


async def profile_query(
    query: str,
    region: str = "전국",
    facility: str = "공통",
) -> dict[str, Any]:
    app = build_workflow()

    initial_state: dict[str, Any] = {
        "user_query": query,
        "user_region": region,
        "user_facility": facility,
        "retry_count": 0,
        "retrieved_chunks": [],
        "mcp_results": [],
    }

    node_times: dict[str, float] = {}
    last_ts = time.perf_counter()
    total_start = last_ts

    # LangGraph astream(stream_mode="updates")로 노드별 완료 시점 측정
    async for chunk in app.astream(initial_state, stream_mode="updates"):
        now = time.perf_counter()
        for node_name in chunk.keys():
            node_times[node_name] = node_times.get(node_name, 0.0) + (now - last_ts)
        last_ts = now

    total_elapsed = time.perf_counter() - total_start

    # 최종 상태 조회 (노드별 출력 요약용)
    final_state = await app.ainvoke(initial_state)
    answer = final_state.get("final_answer")

    return {
        "query": query,
        "region": region,
        "facility": facility,
        "total_sec": round(total_elapsed, 3),
        "node_times_sec": {k: round(v, 3) for k, v in node_times.items()},
        "is_fallback": getattr(answer, "is_fallback", None),
        "disposal_category": getattr(answer, "disposal_category", None),
        "citations_count": len(getattr(answer, "citations", []) or []),
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description="워크플로우 노드별 소요시간 측정")
    parser.add_argument(
        "--query",
        type=str,
        default="깨진 유리컵이나 내열식기류는 유리병 수거함에 버리나요?",
        help="테스트할 단일 질문",
    )
    parser.add_argument("--region", type=str, default="전국", help="지역 정보")
    parser.add_argument("--facility", type=str, default="공통", help="시설 정보")
    parser.add_argument(
        "--eval-sample",
        type=int,
        default=0,
        help="0보다 크면 eval_cases.json에서 앞에서 N개만 순서대로 측정",
    )
    args = parser.parse_args()

    targets: list[tuple[str, str, str]] = []
    if args.eval_sample > 0:
        eval_path = ROOT_DIR / "data" / "fine_tuning" / "eval_cases.json"
        cases = json.loads(eval_path.read_text(encoding="utf-8-sig"))[: args.eval_sample]
        for c in cases:
            targets.append((c["query"], c.get("region") or "전국", c.get("facility") or "공통"))
    else:
        targets.append((args.query, args.region, args.facility))

    for idx, (q, reg, fac) in enumerate(targets, start=1):
        print(f"\n=== [{idx}/{len(targets)}] 측정 시작: {q} ===")
        res = await profile_query(q, reg, fac)
        print(f"총 소요시간: {res['total_sec']}s | fallback={res['is_fallback']} | category={res['disposal_category']}")
        print("노드별 소요시간(초):")
        for node_name, sec in res["node_times_sec"].items():
            pct = (sec / res["total_sec"] * 100) if res["total_sec"] > 0 else 0
            print(f"  - {node_name}: {sec}s ({pct:.1f}%)")


if __name__ == "__main__":
    asyncio.run(main())