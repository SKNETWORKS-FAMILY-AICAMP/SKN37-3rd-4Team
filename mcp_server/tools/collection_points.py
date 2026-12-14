from __future__ import annotations

from typing import Any

COLLECTION_POINTS_DB: dict[str, list[dict[str, str]]] = {
    "사무실": [
        {
            "type": "재활용/일반쓰레기 스테이션",
            "location": "각 층 탕비실 및 공용 분리수거 스테이션",
            "note": "음식물·음료 잔여물 제거 후 배출, 세척 불가 오염물·감열지는 일반쓰레기(종량제)",
        },
        {
            "type": "폐건전지·보조배터리·소형가전 수거함",
            "location": "건물 로비 또는 공용 OA존 지정 전용수거함",
            "note": "배터리 단자 절연(테이프/비닐) 후 투입, 파손 유리는 밀봉 후 시설관리팀 문의",
        },
    ],
    "서초구": [
        {
            "type": "폐의약품 전용수거함",
            "location": "관내 약국 및 서초구 보건소",
            "note": "시럽·알약·가루약 등 폐의약품은 일반쓰레기·하수구 배출 금지",
        },
    ],
    "공동주택_아파트": [
        {
            "type": "단지 분리배출장 / 투명페트병 전용함",
            "location": "아파트·오피스텔 단지 내 지정 분리배출장",
            "note": "투명페트병 라벨 제거·압착 후 유색 플라스틱과 구분 배출",
        },
        {
            "type": "음식물쓰레기 RFID 종량기",
            "location": "단지 각 동 앞 또는 공용 배출장",
            "note": "세대 RFID 카드 태그 후 물기를 빼서 배출 (뼈·껍데기 제외)",
        },
        {
            "type": "폐건전지·폐형광등·헌옷 수거함",
            "location": "단지 분리배출장 또는 경비실 인근 전용함",
            "note": "솜이불·베개·카펫은 헌옷수거함 투입 금지(대형폐기물/종량제)",
        },
    ],
    "단독주택_원룸": [
        {
            "type": "문전·거점 수거 배출 구역",
            "location": "건물 대문 앞 또는 관할 지자체 지정 거점 장소",
            "note": "지자체별 지정 요일·야간 시간 준수 및 투명페트병 별도 묶음 배출",
        },
        {
            "type": "소형 폐건전지·폐형광등·폐의약품 수거함",
            "location": "가까운 주민센터, 약국 및 보건소",
            "note": "일반쓰레기·종량제봉투 혼합 배출 금지",
        },
    ],
    "사무실_공유오피스": [
        {
            "type": "층별 탕비실 및 공용 스테이션",
            "location": "사무실 공용 탕비실·복도 분리수거함",
            "note": "음료·양념 제거 후 배출, 오염 용기·감열지는 일반쓰레기",
        },
        {
            "type": "보안 문서 파쇄함 및 소형가전 수거함",
            "location": "공용 OA존 파쇄기 옆 및 관리실 안내 전용함",
            "note": "개인정보 포함 서류는 파쇄 후 처리, 배터리는 단자 절연 후 배출",
        },
    ],
    "소상공인_매장": [
        {
            "type": "사업장 폐기물 집하 구역",
            "location": "매장 지정 배출장 (영업용 종량제·특수마대 구분)",
            "note": "가정용 소량 기준과 달리 업소용·사업장 위탁 및 지자체 조례 준수",
        },
        {
            "type": "폐식용유·커피박·음료 컵 전용 수거함",
            "location": "매장 주방 또는 홀 내 분리수거 스테이션",
            "note": "폐식용유 하수구 투기 금지, 얼음·빨대 분리 후 배출",
        },
    ],
    "공통_방문수거": [
        {
            "type": "폐가전 무상 방문수거 (e순환거버넌스)",
            "location": "전국 각 가정 방문 수거 (전화 1599-0903 / 온라인 예약)",
            "note": "대형 폐가전 1대 이상 또는 소형 폐가전 5개 이상 묶음 신청 가능",
        },
        {
            "type": "폐의약품·폐건전지·종이팩 공식 거점",
            "location": "전국 약국·보건소·주민센터 전용수거함",
            "note": "주민센터별 폐건전지·종이팩 보상 교환제(종량제봉투·휴지) 운영",
        },
    ],
}


def lookup_collection_point(location: str) -> dict[str, Any]:
    """시설·지역 기준 기본 전용수거함 정보와 DB에 적재된 수거함 위치를 함께 조회합니다."""
    key = (location or "").strip()
    info = COLLECTION_POINTS_DB.get(key)
    matched_key = key
    if not info and " " in key:
        tail = key.split()[-1]
        if tail in COLLECTION_POINTS_DB:
            info = COLLECTION_POINTS_DB[tail]
            matched_key = tail

    points: list[dict[str, str]] = list(info or [])
    try:
        from src.services.collection_point_service import query_db_collection_points

        if key and key != "전국":
            for entry in query_db_collection_points(region=key, limit=5):
                points.append(
                    {
                        "type": entry["category"],
                        "location": f"{entry['name']} ({entry['address']})" if entry.get("address") else entry["name"],
                        "note": entry.get("note") or entry.get("operating_hours") or "DB 등록 수거장소",
                    }
                )
    except Exception:
        pass

    if not points:
        return {
            "found": False,
            "location": key,
            "message": f"'{key}'에 대한 전용 수거함 위치 정보가 없습니다.",
        }
    return {
        "found": True,
        "location": matched_key,
        "points": points,
    }