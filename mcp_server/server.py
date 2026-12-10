from __future__ import annotations

try:
    from mcp.server.mcpserver import MCPServer as ServerClass
except ImportError:
    from mcp.server.fastmcp import FastMCP as ServerClass

from mcp_server.tools.collection_points import lookup_collection_point
from mcp_server.tools.local_rules import lookup_local_rule

mcp = ServerClass("recycling-rules-mcp")


@mcp.tool()
def get_local_disposal_rule(region: str) -> dict:
    """지자체(예: 서초구, 강남구)별 배출 요일과 특이 규정을 조회합니다."""
    return lookup_local_rule(region)


@mcp.tool()
def get_collection_point_info(location: str) -> dict:
    """시설명(예: 본사_오피스) 또는 지역명 기준으로 전용 수거함 위치를 조회합니다."""
    return lookup_collection_point(location)


if __name__ == "__main__":
    mcp.run()