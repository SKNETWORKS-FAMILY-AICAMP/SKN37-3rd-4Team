from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SYSTEM_PROMPT = (
    "당신은 분리수거 공식 안내 어시스턴트입니다.\n"
    "반드시 [참고 근거(Context)] 및 [지역/시설 조회 결과]에 있는 사실과 공통 분리배출 기준을 바탕으로 "
    "FinalAnswer 스키마에 맞는 JSON으로만 답변하세요.\n"
    "- item: 핵심 품목명만 짧게 적으세요.\n"
    "- disposal_category: 핵심 분류를 명확히 적으세요. "
    "(닭뼈·생선뼈·조개/갑각류 껍데기·달걀껍데기·단단한 씨앗/껍데기는 음식물류폐기물이 아니라 일반쓰레기(종량제)로 분류)\n"
    "- steps: 번호 접두사(1), 1. 등) 없이 단계별 배출 방법 문장 리스트로 작성하세요.\n"
    "- warnings: 오염·복합재질·안전·재활용 저해 등 주의사항 리스트를 작성하세요.\n"
    "- local_or_facility_note: 지정된 region/facility에 실제 해당 정보가 있을 때만 요약하고, "
    "없으면 별도 지역/시설 차이 정보가 없음을 짧게 적으세요.\n"
    "- citations: 활용한 근거 문서의 doc_id, title, source_type을 빠짐없이 포함하세요."
)


def _make_sample(
    query: str,
    region: str,
    facility: str,
    contexts: list[dict[str, str]],
    answer_obj: dict[str, Any],
) -> dict[str, Any]:
    ctx_lines = [
        f"- doc_id: {c['doc_id']} | title: {c['title']} | source_type: {c['source_type']} | region: {c.get('region', '전국')}\n"
        f"  내용: {c['content']}"
        for c in contexts
    ]
    user_content = (
        f"[사용자 질문]\n{query}\n\n"
        f"[현재 컨텍스트]\n지역(region): {region} | 시설(facility): {facility}\n\n"
        f"[참고 근거(Context)]\n" + "\n".join(ctx_lines) + "\n\n"
        f"[MCP 조회 결과]\n없음"
    )
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
            {"role": "assistant", "content": json.dumps(answer_obj, ensure_ascii=False)},
        ]
    }


def build_datasets(out_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ctx_p21 = {
        "doc_id": "ENV_PDF_P21",
        "title": "재활용품 분리배출 가이드라인(환경부) - 21쪽",
        "source_type": "external_guide",
        "region": "전국",
        "content": (
            "종이조각도 모이면 종이류로 배출하되 개인정보가 포함된 영수증·고지서는 식별 불가 처리합니다. "
            "마트 영수증(감열지)과 코팅된 종이(광고지·전단지·사진)는 종량제봉투로 배출합니다. "
            "물기만 닦은 핸드타월은 종이류, 이물질이 묻은 휴지는 종량제봉투로 배출합니다. "
            "스프링 등 부속품은 가급적 제거 후 종이류로 배출하고, 종이컵은 이물질 없이 종이류로 배출하되 "
            "다량의 이물질이 묻은 경우 종량제봉투로 배출합니다."
        ),
    }
    ctx_p22 = {
        "doc_id": "ENV_PDF_P22",
        "title": "재활용품 분리배출 가이드라인(환경부) - 22쪽",
        "source_type": "external_guide",
        "region": "전국",
        "content": (
            "종이팩은 내용물을 비우고 물로 세척 후 압착하여 종이팩 전용수거함에 배출하며, "
            "다량의 이물질이 묻은 경우 종량제봉투로 배출합니다. 살균팩·멸균팩 구분 없이 종이팩으로 배출합니다. "
            "깨진 유리는 신문지에 싸서 종량제봉투(다량 시 특수규격마대)로 배출합니다. "
            "내열유리는 일반유리와 혼합 시 재활용 불량을 유발하므로 특수규격마대(불연물질)로 배출합니다. "
            "빈용기보증금 대상 유리병은 소매점·무인회수기에서 보증금을 환급받을 수 있습니다."
        ),
    }
    ctx_p23 = {
        "doc_id": "ENV_PDF_P23",
        "title": "재활용품 분리배출 가이드라인(환경부) - 23쪽",
        "source_type": "external_guide",
        "region": "전국",
        "content": (
            "유리병에 이물질이 묻었으면 깨끗이 세척 후 유리병으로 배출하고, 병뚜껑은 재질에 맞게 배출합니다. "
            "캔에 이물질이 묻었으면 내용물을 씻어서 캔류로 배출하며, 재질이 다른 뚜껑은 별도 배출합니다. "
            "사용 후 알루미늄 호일은 제품이므로 캔류와 구분하여 종량제봉투 또는 지자체 기준에 따라 배출합니다. "
            "부탄가스통 등 가스용기는 통풍이 잘되는 곳에서 노즐을 누르거나 구멍을 뚫어 가스를 제거한 후 캔류로 배출합니다. "
            "페인트통은 남은 내용물이 없으면 캔류 수거함, 내용물이 있으면 지자체 협의 후 생활계유해폐기물로 배출합니다. "
            "페트병은 깨끗이 씻고 라벨·뚜껑은 가급적 분리해서 배출합니다."
        ),
    }
    ctx_p24 = {
        "doc_id": "ENV_PDF_P24",
        "title": "재활용품 분리배출 가이드라인(환경부) - 24쪽",
        "source_type": "external_guide",
        "region": "전국",
        "content": (
            "페트병 수거함이 없으면 플라스틱류 수거함에 배출합니다. "
            "샴푸·세제 등 플라스틱 용기는 내용물을 씻어서 플라스틱류로 배출하고, "
            "펌핑식 용기는 부속품(노즐·스프링 등) 분리 후 본체를 씻어서 플라스틱류로 배출합니다. "
            "고무대야나 분리가 어려운 대형 완구류는 종량제봉투 또는 대형폐기물 신고 후 배출합니다. "
            "알약 포장재는 플라스틱+알루미늄 복합재질로 분리가 어려워 종량제봉투로 배출합니다. "
            "스티로폼은 내용물을 비우고 씻은 뒤 테이프·상표 등 이물질을 제거해 배출합니다."
        ),
    }
    ctx_p25 = {
        "doc_id": "ENV_PDF_P25",
        "title": "재활용품 분리배출 가이드라인(환경부) - 25쪽",
        "source_type": "external_guide",
        "region": "전국",
        "content": (
            "과자·빵·라면 봉지 등 비닐류는 이물질이 묻었으면 깨끗이 씻어서 비닐류로 배출하고, "
            "이물질 제거가 어려운 경우 종량제봉투로 배출합니다. 재활용 표시가 없는 1회용 봉투도 비닐류로 배출합니다. "
            "뽁뽁이(버블랩)는 비닐류로 배출합니다. "
            "아이스팩 냉동팩은 겉 비닐을 깨끗이 비워 비닐류로 배출하거나 통째로 종량제봉투로 배출합니다. "
            "시럽 감기약·처방 가루약 등 폐의약품은 약국·보건소 등 전용수거함으로 배출합니다."
        ),
    }
    ctx_p17 = {
        "doc_id": "ENV_PDF_P17",
        "title": "재활용품 분리배출 가이드라인(환경부) - 17쪽",
        "source_type": "external_guide",
        "region": "전국",
        "content": (
            "닭뼈·돼지뼈·소뼈·생선뼈, 조개·갑각류 껍데기, 달걀껍데기, 복숭아·밤·호두 등 "
            "딱딱한 껍데기·씨앗류는 음식물류폐기물이 아니므로 쓰레기종량제봉투로 배출합니다."
        ),
    }
    ctx_seocho = {
        "doc_id": "SIGUNGU_서울특별시_서초구_130",
        "title": "서초구 생활폐기물 배출 안내",
        "source_type": "external_local_rule",
        "region": "서초구",
        "content": (
            "서초구 음식물쓰레기 배출 요일은 일·월·화·수·목·금, 시간은 18:00~01:00이며 "
            "미수거일은 공휴일과 일요일입니다. 재활용품은 이물질·물기 제거 후 품목별로 배출합니다."
        ),
    }

    train_samples: list[dict[str, Any]] = [
        _make_sample(
            query="마트 영수증이랑 코팅된 전단지 종이함에 버려도 돼?",
            region="전국",
            facility="공통",
            contexts=[ctx_p21],
            answer_obj={
                "item": "감열지 영수증 및 코팅 전단지",
                "disposal_category": "일반쓰레기(종량제)",
                "steps": [
                    "감열지 영수증과 코팅된 전단지는 종이류 수거함이 아닌 일반쓰레기(종량제봉투)로 배출합니다.",
                    "코팅되지 않은 일반 종이류·종이조각만 물기와 이물질 없이 모아 종이류로 배출합니다.",
                ],
                "warnings": [
                    "감열지 영수증과 코팅지는 종이류 재활용함에 섞지 않도록 주의하세요.",
                    "잘못된 분리배출은 재활용 공정에 지장을 줄 수 있습니다.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P21",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 21쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="고지서에 개인정보가 있는데 어떻게 버리고, 물티슈는 어디에 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p21],
            answer_obj={
                "item": "개인정보 포함 고지서 및 물티슈",
                "disposal_category": "고지서: 종이류 / 물티슈: 일반쓰레기(종량제)",
                "steps": [
                    "개인정보가 적힌 고지서는 식별할 수 없도록 처리한 뒤 종이류로 배출합니다.",
                    "물티슈는 일반쓰레기(종량제봉투)로 배출합니다.",
                ],
                "warnings": [
                    "개인정보가 노출된 채로 배출되지 않도록 먼저 가림·파쇄 등 처리를 하세요.",
                    "물티슈나 이물질 묻은 휴지는 종이류 수거함에 넣지 않도록 주의하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P21",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 21쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="우유팩이랑 두유팩은 씻어서 어떻게 버려야 해?",
            region="전국",
            facility="공통",
            contexts=[ctx_p22],
            answer_obj={
                "item": "종이팩(우유팩·두유팩)",
                "disposal_category": "종이팩 전용수거함(오염 심할 시 종량제)",
                "steps": [
                    "내용물을 비우고 물로 세척한 뒤 압착하여 종이팩 전용수거함에 배출합니다.",
                    "이물질이 많이 묻어 세척이 어려운 경우 일반쓰레기(종량제봉투)로 배출합니다.",
                ],
                "warnings": [
                    "내용물이나 이물질이 남으면 세균 번식·악취 등 재활용 지장을 줄 수 있으므로 헹궈서 배출하세요.",
                    "다량의 이물질이 남은 종이팩은 종량제봉투로 배출해야 함을 유의하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P22",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 22쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="깨진 내열유리 용기 유리병 수거함에 버리면 안 돼?",
            region="전국",
            facility="공통",
            contexts=[ctx_p22],
            answer_obj={
                "item": "깨진 내열유리 용기",
                "disposal_category": "특수규격마대(불연물질) 또는 일반쓰레기(종량제)",
                "steps": [
                    "깨진 유리나 내열유리는 유리병 재활용 수거함에 넣지 않고 신문지 등으로 감쌉니다.",
                    "내열유리는 특수규격마대(불연물질)로 배출하고, 깨진 유리 소량은 종량제봉투(다량은 특수규격마대)로 배출합니다.",
                ],
                "warnings": [
                    "내열유리는 일반 유리와 섞이면 재활용 불량을 유발하므로 유리병 수거함에 넣지 마세요.",
                    "날카로운 파편에 다치지 않도록 감싸서 배출하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P22",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 22쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="소주병·맥주병 빈 병 보증금 환급 받으려면 어디로 가야 해?",
            region="전국",
            facility="공통",
            contexts=[ctx_p22],
            answer_obj={
                "item": "빈용기보증금 대상 유리병",
                "disposal_category": "빈용기 반환(소매점·무인회수기) 또는 유리병류",
                "steps": [
                    "빈용기보증금 대상 유리병은 내용물을 비우고 이물질을 넣지 않은 상태로 준비합니다.",
                    "소매점이나 무인회수기에 반환하여 보증금을 환급받거나 유리병 기준에 따라 배출합니다.",
                ],
                "warnings": [
                    "담배꽁초 등 이물질을 넣거나 깨뜨리지 않도록 주의하세요.",
                    "환급 대상 및 지자체 배출 기준은 해당 안내를 확인하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P22",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 22쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="다 쓴 부탄가스통이랑 요리하고 남은 알루미늄 호일 어떻게 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p23],
            answer_obj={
                "item": "부탄가스통 및 사용 후 알루미늄 호일",
                "disposal_category": "부탄가스통: 금속캔류 / 알루미늄 호일: 일반쓰레기(종량제)",
                "steps": [
                    "부탄가스통은 통풍이 잘되는 곳에서 노즐을 누르거나 구멍을 뚫어 가스를 제거한 뒤 캔류로 배출합니다.",
                    "사용 후 알루미늄 호일은 캔류와 구분하여 일반쓰레기(종량제봉투) 또는 지자체 기준에 따라 배출합니다.",
                ],
                "warnings": [
                    "잔류가스가 남은 상태에서 화기나 밀폐된 곳에서 작업하지 않도록 주의하세요.",
                    "알루미늄 호일은 캔류 함에 섞지 않도록 주의하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P23",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 23쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="다 쓴 페인트통이랑 이물질 묻은 캔·페트병 어떻게 처리해?",
            region="전국",
            facility="공통",
            contexts=[ctx_p23],
            answer_obj={
                "item": "페인트통 및 캔·페트병",
                "disposal_category": "잔여물 없는 페인트통·캔·페트병: 재활용품 / 잔여물 있는 페인트통: 생활계유해폐기물",
                "steps": [
                    "이물질이나 내용물이 묻은 캔·페트병은 씻어서 배출하고, 페트병 라벨·뚜껑은 가급적 분리합니다.",
                    "남은 내용물이 없는 페인트통은 캔류 수거함으로, 내용물이 남은 경우 지자체 협의 후 생활계유해폐기물로 배출합니다.",
                ],
                "warnings": [
                    "남은 내용물이나 이물질을 그대로 두지 않도록 주의하세요.",
                    "내용물이 남은 페인트통을 일반 재활용함에 임의로 넣지 마세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P23",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 23쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="펌프 달린 샴푸통이랑 다 먹은 알약 포장재 어떻게 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p24],
            answer_obj={
                "item": "펌핑식 샴푸용기 및 알약 포장재",
                "disposal_category": "샴푸용기: 플라스틱류 / 알약 포장재: 일반쓰레기(종량제)",
                "steps": [
                    "펌핑식 용기는 노즐·스프링 등 부속품을 분리하고 내용물을 씻어 플라스틱류로 배출합니다.",
                    "알약 포장재는 플라스틱과 알루미늄 복합재질로 분리가 어려워 일반쓰레기(종량제봉투)로 배출합니다.",
                ],
                "warnings": [
                    "내용물이나 이물질이 남지 않도록 세척 후 배출하세요.",
                    "분리가 어려운 복합재질 포장재는 재활용함에 넣지 않도록 주의하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P24",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 24쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="고무대야나 큰 장난감, 테이프 붙은 스티로폼은 어떻게 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p24],
            answer_obj={
                "item": "고무대야·대형 완구 및 스티로폼",
                "disposal_category": "스티로폼: 발포합성수지(스티로폼) / 고무대야·대형 완구: 일반쓰레기(종량제) 또는 대형폐기물",
                "steps": [
                    "스티로폼은 내용물을 비우고 씻은 뒤 테이프·상표 등 이물질을 제거하여 배출합니다.",
                    "고무대야나 분리가 어려운 대형 완구류는 종량제봉투에 담거나 대형폐기물 신고 후 배출합니다.",
                ],
                "warnings": [
                    "스티로폼에 테이프·상표나 이물질이 남은 채로 배출하지 않도록 주의하세요.",
                    "여러 재질이 섞여 분리가 어려운 대형 품목은 지자체 대형폐기물·종량제 기준을 따르세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P24",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 24쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="음식물 묻은 과자봉지랑 택배 뽁뽁이, 재활용 표시 없는 비닐봉투 어떻게 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p25],
            answer_obj={
                "item": "과자봉지·비닐봉투 및 뽁뽁이",
                "disposal_category": "세척·재활용 가능 비닐 및 뽁뽁이: 비닐류 / 이물질 제거 불가 비닐: 일반쓰레기(종량제)",
                "steps": [
                    "과자·빵·라면 봉지나 재활용 표시가 없는 1회용 봉투, 뽁뽁이는 이물질이 있으면 깨끗이 씻어 비닐류로 배출합니다.",
                    "이물질 제거가 어려운 비닐류는 일반쓰레기(종량제봉투)로 배출합니다.",
                ],
                "warnings": [
                    "이물질 제거가 어려운 오염된 비닐을 비닐류 수거함에 넣지 않도록 주의하세요.",
                    "오염된 비닐의 혼합 배출은 재활용을 어렵게 만듭니다.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P25",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 25쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="아이스팩은 어떻게 버리고, 남은 감기약은 어디에 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p25],
            answer_obj={
                "item": "아이스팩 및 폐의약품",
                "disposal_category": "아이스팩: 비닐류 또는 일반쓰레기(종량제) / 폐의약품: 전용수거함",
                "steps": [
                    "아이스팩 냉동팩은 겉 비닐을 깨끗이 비워 비닐류로 배출하거나 통째로 종량제봉투로 배출합니다.",
                    "남은 시럽약·가루약 등 폐의약품은 약국이나 보건소 등의 전용수거함으로 배출합니다.",
                ],
                "warnings": [
                    "폐의약품을 일반쓰레기나 하수구에 버리지 않도록 주의하세요.",
                    "아이스팩을 통째로 버릴 때는 종량제봉투로, 겉 비닐만 재활용할 때는 깨끗이 비워서 배출하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P25",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 25쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="서초구에서 치킨 먹고 남은 뼈랑 남은 음식물 어떻게 버려?",
            region="서초구",
            facility="공통",
            contexts=[ctx_p17, ctx_seocho],
            answer_obj={
                "item": "닭뼈 및 남은 음식물",
                "disposal_category": "닭뼈: 일반쓰레기(종량제) / 남은 음식물: 음식물류폐기물",
                "steps": [
                    "닭뼈는 음식물류폐기물이 아니므로 일반쓰레기(종량제봉투)로 배출합니다.",
                    "음식물류폐기물에 해당하는 남은 음식물은 물기와 이물질을 제거한 뒤 전용 방식으로 배출합니다.",
                ],
                "warnings": [
                    "닭뼈·돼지뼈·소뼈·생선뼈 등 동물성 뼈는 음식물류폐기물이 아니라 일반쓰레기(종량제)로 배출하세요.",
                    "물기나 이물질을 그대로 두지 않도록 주의하세요.",
                ],
                "local_or_facility_note": (
                    "서초구 음식물쓰레기 배출 요일은 일·월·화·수·목·금, 시간은 18:00~01:00이며 "
                    "미수거일은 공휴일과 일요일입니다."
                ),
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P17",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 17쪽",
                        "source_type": "external_guide",
                    },
                    {
                        "doc_id": "SIGUNGU_서울특별시_서초구_130",
                        "title": "서초구 생활폐기물 배출 안내",
                        "source_type": "external_local_rule",
                    },
                ],
                "is_fallback": False,
            },
        ),
    ]

    val_samples: list[dict[str, Any]] = [
        _make_sample(
            query="다 쓴 물티슈나 오염된 종이컵은 어디에 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p21],
            answer_obj={
                "item": "오염된 종이컵 및 물티슈",
                "disposal_category": "일반쓰레기(종량제)",
                "steps": [
                    "다량의 이물질이 묻은 종이컵과 물티슈는 일반쓰레기(종량제봉투)로 배출합니다.",
                    "이물질이 없는 종이컵·종이류만 구분하여 재활용 기준에 맞게 배출합니다.",
                ],
                "warnings": [
                    "이물질이나 오염이 남은 종이컵·휴지·물티슈를 재활용함에 섞지 않도록 주의하세요.",
                    "잘못된 분리배출은 재활용을 어렵게 만듭니다.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P21",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 21쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="깨진 유리조각이랑 잔여물이 남은 페인트통은 어떻게 버려?",
            region="전국",
            facility="공통",
            contexts=[ctx_p22, ctx_p23],
            answer_obj={
                "item": "깨진 유리조각 및 잔여물 남은 페인트통",
                "disposal_category": "깨진 유리: 일반쓰레기(종량제) 또는 특수규격마대 / 잔여 페인트통: 생활계유해폐기물",
                "steps": [
                    "깨진 유리는 신문지 등에 싸서 종량제봉투(양이 많으면 특수규격마대)로 배출합니다.",
                    "내용물이 남은 페인트통은 지자체와 협의하여 생활계유해폐기물로 배출합니다.",
                ],
                "warnings": [
                    "깨진 유리나 잔여 내용물이 남은 용기를 일반 재활용함에 그대로 버리지 마세요.",
                    "파손·오염으로 인한 안전사고에 주의하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P22",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 22쪽",
                        "source_type": "external_guide",
                    },
                    {
                        "doc_id": "ENV_PDF_P23",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 23쪽",
                        "source_type": "external_guide",
                    },
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="샴푸통 펌프랑 이물질 묻은 라면봉지는 어떻게 처리해?",
            region="전국",
            facility="공통",
            contexts=[ctx_p24, ctx_p25],
            answer_obj={
                "item": "펌핑식 샴푸용기 및 오염된 라면봉지",
                "disposal_category": "샴푸용기: 플라스틱류 / 이물질 제거 불가 라면봉지: 일반쓰레기(종량제)",
                "steps": [
                    "펌핑식 용기는 부속품(노즐·스프링 등)을 분리하고 본체를 씻어서 플라스틱류로 배출합니다.",
                    "라면봉지는 이물질이 있으면 깨끗이 씻어 비닐류로 배출하되, 이물질 제거가 어려우면 종량제봉투로 배출합니다.",
                ],
                "warnings": [
                    "내용물이나 이물질이 남지 않도록 헹군 뒤 배출하세요.",
                    "세척·이물질 제거가 어려운 포장재는 재활용함에 넣지 않도록 주의하세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P24",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 24쪽",
                        "source_type": "external_guide",
                    },
                    {
                        "doc_id": "ENV_PDF_P25",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 25쪽",
                        "source_type": "external_guide",
                    },
                ],
                "is_fallback": False,
            },
        ),
        _make_sample(
            query="남은 시럽약이나 가루약은 어떻게 버려야 해?",
            region="전국",
            facility="공통",
            contexts=[ctx_p25],
            answer_obj={
                "item": "남은 폐의약품",
                "disposal_category": "전용수거함(약국·보건소)",
                "steps": [
                    "남은 시럽 감기약·처방 가루약 등 폐의약품은 일반 쓰레기통이나 하수구에 버리지 않고 모읍니다.",
                    "약국이나 보건소 등에 비치된 전용수거함으로 배출합니다.",
                ],
                "warnings": [
                    "폐의약품을 하수구나 생활쓰레기에 혼합 배출하지 않도록 주의하세요.",
                    "환경오염과 생태계 교란을 막기 위해 전용수거함을 이용해 주세요.",
                ],
                "local_or_facility_note": "전국 공통 기준이 적용되며 별도 지역/시설 차이 정보가 없습니다.",
                "citations": [
                    {
                        "doc_id": "ENV_PDF_P25",
                        "title": "재활용품 분리배출 가이드라인(환경부) - 25쪽",
                        "source_type": "external_guide",
                    }
                ],
                "is_fallback": False,
            },
        ),
    ]

    out_dir.mkdir(parents=True, exist_ok=True)
    train_path = out_dir / "train.jsonl"
    val_path = out_dir / "val.jsonl"

    train_path.write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in train_samples) + "\n",
        encoding="utf-8",
    )
    val_path.write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in val_samples) + "\n",
        encoding="utf-8",
    )

    for p in (train_path, val_path):
        for idx, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            obj = json.loads(line)
            assert "messages" in obj and len(obj["messages"]) == 3, f"{p} line {idx} invalid"
            assistant_obj = json.loads(obj["messages"][2]["content"])
            for field in (
                "item",
                "disposal_category",
                "steps",
                "warnings",
                "local_or_facility_note",
                "citations",
                "is_fallback",
            ):
                assert field in assistant_obj, f"{p} line {idx} missing {field}"

    return train_samples, val_samples


if __name__ == "__main__":
    tr, va = build_datasets(Path("data/fine_tuning"))
    print(f"생성 완료: train={len(tr)}건, val={len(va)}건 (data/fine_tuning)")