from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from configs.settings import settings


def _parse_tool_text(raw_text: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_text)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except Exception:
        return {"raw": raw_text}


async def fetch_mcp_context(region: str, facility: str) -> list[dict[str, Any]]:
    """MCP Server를 stdio로 호출해 지자체 규정 및 시설 수거함 정보를 가져옵니다."""
    project_root = str(Path(__file__).resolve().parents[2])
    server_script_cfg = getattr(settings, "mcp_server_script", "mcp_server/server.py")
    server_script = str((Path(project_root) / server_script_cfg).resolve())

    env = os.environ.copy()
    existing_py_path = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{project_root}{os.pathsep}{existing_py_path}" if existing_py_path else project_root
    )

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[server_script],
        env=env,
        cwd=project_root,
    )
    outputs: list[dict[str, Any]] = []

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            if region and region != "전국":
                res = await session.call_tool("get_local_disposal_rule", arguments={"region": region})
                for item in getattr(res, "content", []) or []:
                    if hasattr(item, "text"):
                        data = _parse_tool_text(item.text)
                        if data.get("found", True):
                            outputs.append({"tool": "get_local_disposal_rule", "data": data})

            target_loc = facility if (facility and facility != "공통") else region
            if target_loc and target_loc != "전국":
                res = await session.call_tool(
                    "get_collection_point_info", arguments={"location": target_loc}
                )
                for item in getattr(res, "content", []) or []:
                    if hasattr(item, "text"):
                        data = _parse_tool_text(item.text)
                        if data.get("found", True):
                            outputs.append({"tool": "get_collection_point_info", "data": data})

    return outputs