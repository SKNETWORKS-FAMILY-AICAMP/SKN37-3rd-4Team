from __future__ import annotations

try:
    from mcp.server.mcpserver import MCPServer as ServerClass
except ImportError:
    from mcp.server.fastmcp import FastMCP as ServerClass

from mcp_server.tools.collection_points import lookup_collection_point
from mcp_server.tools.local_rules import lookup_local_rule
from mcp_server.tools.price_lookup import (
    lookup_garbage_bag_price,
    lookup_large_waste_fee,
    lookup_payment_certificate_price,
)

mcp = ServerClass("recycling-rules-mcp")


@mcp.tool()
def get_local_disposal_rule(region: str) -> dict:
    """지자체(예: 서초구, 강남구)별 배출 요일과 특이 규정을 조회합니다."""
    return lookup_local_rule(region)


@mcp.tool()
def get_collection_point_info(location: str) -> dict:
    """시설명(예: 본사_오피스) 또는 지역명 기준으로 전용 수거함 위치를 조회합니다."""
    return lookup_collection_point(location)


@mcp.tool()
def get_garbage_bag_price(query: str, region: str = "") -> dict:
    """정제된 종량제봉투 가격 데이터에서 지역·종류·처리방식·용도·대상·용량별 가격을 조회합니다."""
    return lookup_garbage_bag_price(query=query, region=region)


@mcp.tool()
def get_payment_certificate_price(query: str, region: str = "") -> dict:
    """정제된 납부필증 가격 데이터에서 지역·사용대상·유형·용량별 가격을 조회합니다."""
    return lookup_payment_certificate_price(query=query, region=region)


@mcp.tool()
def get_large_waste_fee(query: str, region: str = "") -> dict:
    """정제된 대형폐기물 수수료 데이터에서 지역·품목·규격별 수거 수수료를 조회합니다."""
    return lookup_large_waste_fee(query=query, region=region)


if __name__ == "__main__":
    mcp.run()