from __future__ import annotations

from src.graph.state import AgentState
from src.mcp_client.client import fetch_mcp_context
from src.utils.logger import logger


async def mcp_tool_node(state: AgentState) -> dict:
    parsed = state.get("parsed_query")
    region = getattr(parsed, "region", "전국") if parsed else "전국"
    facility = getattr(parsed, "facility", "공통") if parsed else "공통"

    try:
        results = await fetch_mcp_context(region=region, facility=facility)
        return {"mcp_results": results}
    except Exception as exc:
        logger.warning(f"MCP 도구 호출 실패 (계속 진행): {exc}")
        return {"mcp_results": []}