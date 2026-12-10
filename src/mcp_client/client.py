from __future__ import annotations

import json
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from configs.settings import settings

ToolCaller = Callable[[str, dict[str, Any]], Awaitable[Any]]


def _parse_tool_text(raw_text: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_text)
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except Exception:
        return {"raw": raw_text}


async def _collect_mcp_outputs(
    call_fn: ToolCaller, region: str, facility: str
) -> list[dict[str, Any]]:
    """MCP call_tool 인터페이스를 통해 지역 규정 및 수거함 정보를 수집합니다."""
    outputs: list[dict[str, Any]] = []

    if region and region != "전국":
        res = await call_fn("get_local_disposal_rule", {"region": region})
        for item in getattr(res, "content", []) or []:
            if hasattr(item, "text"):
                data = _parse_tool_text(item.text)
                if data.get("found", True):
                    outputs.append({"tool": "get_local_disposal_rule", "data": data})

    target_loc = facility if (facility and facility != "공통") else region
    if target_loc and target_loc != "전국":
        res = await call_fn("get_collection_point_info", {"location": target_loc})
        for item in getattr(res, "content", []) or []:
            if hasattr(item, "text"):
                data = _parse_tool_text(item.text)
                if data.get("found", True):
                    outputs.append({"tool": "get_collection_point_info", "data": data})

    return outputs


async def _fetch_inprocess(region: str, facility: str) -> list[dict[str, Any]]:
    from mcp_server.server import mcp

    async def call_inprocess(name: str, arguments: dict[str, Any]) -> Any:
        return await mcp.call_tool(name, arguments)

    return await _collect_mcp_outputs(call_inprocess, region=region, facility=facility)


async def _fetch_stdio(region: str, facility: str) -> list[dict[str, Any]]:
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

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call_stdio(name: str, arguments: dict[str, Any]) -> Any:
                return await session.call_tool(name, arguments=arguments)

            return await _collect_mcp_outputs(call_stdio, region=region, facility=facility)


async def fetch_mcp_context(region: str, facility: str) -> list[dict[str, Any]]:
    """설정(inprocess/stdio)에 따라 MCP 도구로 지자체 규정 및 수거함 정보를 조회합니다."""
    use_inprocess = bool(getattr(settings, "mcp_use_inprocess", True))
    transport = str(getattr(settings, "mcp_server_transport", "stdio")).strip().lower()
    if use_inprocess or transport == "inprocess":
        return await _fetch_inprocess(region=region, facility=facility)
    return await _fetch_stdio(region=region, facility=facility)
