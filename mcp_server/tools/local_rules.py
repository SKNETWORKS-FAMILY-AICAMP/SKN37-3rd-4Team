from __future__ import annotations

from typing import Any

LOCAL_RULES_DB: dict[str, dict[str, Any]] = {
    "서초구": {
        "region": "서초구",
        "schedule": "지자체 및 공동주택/사업장 지정 배출일 기준 (오염된 재활용품은 종량제봉투 배출)",
        "special_rules": [
            "음식물·양념 오염 용기는 세척 불가 시 종량제봉투 배출",
            "폐의약품은 인근 약국 및 보건소 전용수거함 배출",
            "대형·불연성 폐기물은 지자체 기준 및 전용마대/신고 절차 준수",
        ],
    },
    "강남구": {
        "region": "강남구",
        "schedule": "지자체 및 건물·주택별 지정 배출 시간/요일 기준",
        "special_rules": [
            "재활용품 이물질 제거 및 세척 후 배출",
            "폐건전지·폐형광등·폐의약품은 전용수거함 배출",
        ],
    },
}


def lookup_local_rule(region: str) -> dict[str, Any]:
    """지자체별 배출 요일과 특이 규정을 조회합니다."""
    key = (region or "").strip()
    rule = LOCAL_RULES_DB.get(key)
    matched_key = key
    if not rule and " " in key:
        tail = key.split()[-1]
        if tail in LOCAL_RULES_DB:
            rule = LOCAL_RULES_DB[tail]
            matched_key = tail
    if not rule:
        return {
            "found": False,
            "region": key,
            "message": f"'{key}'에 대한 별도 지자체 규정 정보가 없습니다.",
        }
    return {
        "found": True,
        "region": matched_key,
        "rule": rule,
    }