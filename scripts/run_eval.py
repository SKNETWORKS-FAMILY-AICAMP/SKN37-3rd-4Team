from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from src.graph.workflow import build_workflow  # noqa: E402


async def evaluate_cases(eval_path: Path) -> None:
    if not eval_path.exists():
        raise FileNotFoundError(f"평가 파일이 없습니다: {eval_path}")

    cases: list[dict[str, Any]] = json.loads(eval_path.read_text(encoding="utf-8-sig"))
    app = build_workflow()
    passed_count = 0

    for case in cases:
        case_id = case.get("id", "UNKNOWN")
        category = case.get("category", "")

        # 여기! 각 평가 케이스의 region과 facility를 초기 상태에 함께 전달
        initial_state: dict[str, Any] = {
            "user_query": case["query"],
            "user_region": case.get("region") or "",
            "user_facility": case.get("facility") or "",
            "retry_count": 0,
            "retrieved_chunks": [],
            "mcp_results": [],
        }

        result = await app.ainvoke(initial_state)
        answer = result.get("final_answer")

        cited_ids = [c.doc_id for c in (answer.citations if answer else [])]
        combined_text = " ".join(
            [
                answer.item if answer and answer.item else "",
                answer.disposal_category if answer and answer.disposal_category else "",
                " ".join(answer.steps if answer and answer.steps else []),
                " ".join(answer.warnings if answer and answer.warnings else []),
                answer.local_or_facility_note or "" if answer else "",
            ]
        )

        expected_fallback = case.get("should_fallback", False)
        fallback_ok = bool(answer is not None and answer.is_fallback == expected_fallback)
        must_cite_ok = all(cid in cited_ids for cid in case.get("must_cite", []))
        forbidden_cite_ok = not any(cid in cited_ids for cid in case.get("forbidden_cite", []))
        kw_ok = all(kw in combined_text for kw in case.get("expected_category_keywords", []))

        is_passed = fallback_ok and must_cite_ok and forbidden_cite_ok and kw_ok
        if is_passed:
            passed_count += 1

        status = "PASS" if is_passed else "FAIL"
        print(
            f"[{status}] {case_id} ({category}) | "
            f"fallback={fallback_ok} (got={getattr(answer, 'is_fallback', None)}, exp={expected_fallback}), "
            f"must_cite={must_cite_ok}, no_forbidden={forbidden_cite_ok}, kw={kw_ok} | "
            f"cited={cited_ids}"
        )
        if not is_passed and answer:
            print(f"       category_out={answer.disposal_category} | warnings={answer.warnings[:1]}")

    print(f"\n총 평가 결과: {passed_count}/{len(cases)} 통과")


if __name__ == "__main__":
    default_eval = ROOT_DIR / "data" / "fine_tuning" / "eval_cases.json"
    eval_path = Path(sys.argv[1]) if len(sys.argv) > 1 else default_eval
    asyncio.run(evaluate_cases(eval_path))