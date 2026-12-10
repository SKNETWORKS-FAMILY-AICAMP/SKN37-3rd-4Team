from __future__ import annotations

from typing import Any

from src.services.price_lookup import lookup_price


def lookup_garbage_bag_price(query: str, region: str = "") -> dict[str, Any]:
    """정제된 종량제봉투 서비스 후보 CSV에서 조건별 가격을 조회합니다."""
    return lookup_price(
        query=query,
        user_region=region or None,
        domain_override="종량제봉투",
    ).to_dict()


def lookup_payment_certificate_price(query: str, region: str = "") -> dict[str, Any]:
    """정제된 납부필증 서비스 후보 CSV에서 조건별 가격을 조회합니다."""
    return lookup_price(
        query=query,
        user_region=region or None,
        domain_override="납부필증",
    ).to_dict()


def lookup_large_waste_fee(query: str, region: str = "") -> dict[str, Any]:
    """정제된 대형폐기물 서비스 후보 CSV에서 지역·품목·규격별 수거 수수료를 조회합니다."""
    return lookup_price(
        query=query,
        user_region=region or None,
        domain_override="대형폐기물",
    ).to_dict()
