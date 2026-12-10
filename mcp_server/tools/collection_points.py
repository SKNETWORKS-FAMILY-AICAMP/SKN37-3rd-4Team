from __future__ import annotations

from typing import Any

COLLECTION_POINTS_DB: dict[str, list[dict[str, str]]] = {
    "본사_오피스": [
        {
            "type": "재활용/일반쓰레기 스테이션",
            "location": "각 층 탕비실 및 중앙 분리수거 스테이션",
            "note": "음식물·음료 잔여물 제거 후 배출, 세척 불가 오염물은 일반쓰레기(종량제)",
        },
        {
            "type": "폐건전지·보조배터리·소형가전 수거함",
            "location": "1층 로비 안내데스크 옆 전용수거함",
            "note": "배터리 단자 절연(테이프/비닐) 후 투입",
        },
    ],
    "사내_오피스": [
        {
            "type": "재활용/일반쓰레기 스테이션",
            "location": "층별 분리수거 스테이션 및 탕비실",
            "note": "오염 용기·휴지/물티슈·감열지는 일반쓰레기(종량제) 배출",
        },
        {
            "type": "폐건전지·소형가전 수거함",
            "location": "1층 로비 안내데스크 옆 전용수거함",
            "note": "파손 유리·특수 폐기물은 시설관리팀 문의",
        },
    ],
    "서초구": [
        {
            "type": "폐의약품 전용수거함",
            "location": "관내 약국 및 서초구 보건소",
            "note": "시럽·알약·가루약 등 폐의약품은 일반쓰레기·하수구 배출 금지",
        },
    ],
}


def lookup_collection_point(location: str) -> dict[str, Any]:
    """시설 또는 지역 내 전용 수거함 위치 및 운영 정보를 조회합니다."""
    key = (location or "").strip()
    info = COLLECTION_POINTS_DB.get(key)
    matched_key = key
    if not info and " " in key:
        tail = key.split()[-1]
        if tail in COLLECTION_POINTS_DB:
            info = COLLECTION_POINTS_DB[tail]
            matched_key = tail
    if not info:
        return {
            "found": False,
            "location": key,
            "message": f"'{key}'에 대한 전용 수거함 위치 정보가 없습니다.",
        }
    return {
        "found": True,
        "location": matched_key,
        "points": info,
    }