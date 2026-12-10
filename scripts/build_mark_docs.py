"""분리배출 표시(마크) 문서 생성 스크립트.

별표(분리배출 표시 도안)의 마크 표와 환경부 가이드라인의 배출 방법을
상수로 옮겨 적고, 마크 x 재질 1쌍을 문서 1개로 만들어 JSON으로 저장한다.
PDF는 코드가 읽지 않는다. (25개뿐이라 사람이 표를 보고 옮겨 적음)
"""

import json
from pathlib import Path

# ── 경로 ──────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
DOCS_PATH = PROCESSED_DIR / "mark_docs.json"

# ── 출처 정보 ─────────────────────────────────────────
MARK_SOURCE_FILE = "separation_mark_guideline.pdf"   # 별표: 분리배출 표시 도안
MARK_SOURCE_NAME = "분리배출 표시에 관한 지침 [별표] (기후에너지환경부고시 제2025-165호)"
GUIDE_SOURCE_FILE = "재활용품 분리배출 가이드라인(환경부).pdf"
COLLECTED_AT = "2026-12-09"
EXPECTED_COUNT = 25   # 바이오 재질 제외

# ── 상수 1: 마크 표 (별표 2번 표에서 옮김) ───────────────
# 키: 마크 글자 / 재질 "" 은 별표의 공란("-")
MARK_TABLE = {
    "무색페트": {"color": "노랑색", "materials": ["", "종량제 배출"]},
    "플라스틱": {"color": "파랑색", "materials": ["PET", "HDPE", "LDPE", "PP", "PS", "OTHER", "종량제 배출"]},
    "비닐류": {"color": "보라색", "materials": ["PET", "HDPE", "LDPE", "PP", "PS", "OTHER", "종량제 배출"]},
    "캔류": {"color": "회색", "materials": ["철", "알루미늄"]},
    "종이": {"color": "검정색", "materials": [""]},
    "일반팩": {"color": "녹색", "materials": ["", "종량제 배출"]},
    "멸균팩": {"color": "청록색", "materials": ["", "종량제 배출"]},
    "유리": {"color": "주황색", "materials": [""]},
}

# ── 상수 2: 버리는 법 (가이드라인에서 옮김) ──────────────
# 키: 마크 글자 (같은 마크 글자는 재질이 달라도 버리는 법이 같음, 가이드라인 14쪽)
DISPOSAL = {
    "무색페트": {
        "page": 10,
        "method": "내용물을 비우고 물로 헹구는 등 이물질을 제거하여 배출한다. 부착상표, 부속품 등 본체와 다른 재질은 제거한 후 배출한다.",
        "not_included": "",
    },
    "플라스틱": {
        "page": 14,
        "method": "내용물을 비우고 물로 헹구는 등 이물질을 제거하여 배출한다. 물로 헹굴 수 없는 구조의 용기류(치약용기 등)는 내용물을 비운 후 배출한다. 부착상표, 부속품 등 본체와 다른 재질은 제거한 후 배출한다.",
        "not_included": "플라스틱 이외의 재질이 부착된 완구·문구류, 옷걸이, 칫솔, 파일철, 유모차, CD·DVD 등은 종량제봉투, 특수규격마대 또는 대형폐기물 등 지자체 조례에 따라 배출한다.",
    },
    "비닐류": {
        "page": 14,
        "method": "내용물을 비우고 물로 헹구는 등 이물질을 제거하여 배출한다. 흩날리지 않도록 봉투에 담아 배출한다. 분리배출 표시가 없는 비닐류도 포함한다.",
        "not_included": "이물질이 깨끗하게 제거되지 않은 랩필름, 식탁보, 고무장갑, 장판, 돗자리 등은 종량제봉투 등 지자체 조례에 따라 배출한다.",
    },
    "캔류": {
        "page": 13,
        "method": "내용물을 비우고 물로 헹구는 등 이물질을 제거하여 배출한다. 담배꽁초 등 이물질을 넣지 않는다. 플라스틱 뚜껑 등 금속캔과 다른 재질은 제거한 후 배출한다. 부탄가스·살충제 등 가스용기는 통풍이 잘되는 곳에서 노즐을 눌러 내용물을 완전히 제거한 후 배출한다.",
        "not_included": "알루미늄 호일은 종량제 봉투로 배출한다. 내용물이 남은 락카·페인트통은 특수규격마대 등 지자체 조례에 따라 배출한다.",
    },
    "종이": {
        "page": 6,
        "method": "물기에 젖지 않도록 하고 반듯하게 펴서 쌓은 후 끈 등으로 묶어서 배출한다. 스프링, 테이프 등 종이류와 다른 재질은 제거한 후 배출한다.",
        "not_included": "영수증(감열지), 금박지·은박지, 부직포, 다른 재질이 혼합된 벽지, 플라스틱합성지는 종량제 봉투로 배출한다.",
    },
    "일반팩": {
        "page": 13,
        "method": "내용물을 비우고 물로 헹군 뒤 말려서 배출한다. 빨대, 비닐 등 종이팩과 다른 재질은 제거한다. 일반 종이류와 섞이지 않게 종이팩 전용수거함에 배출하고, 전용수거함이 없으면 끈으로 묶어 종이류와 구분해 배출한다.",
        "not_included": "종이컵, 신문지 등 일반 종이류는 종이류 수거함으로 배출한다.",
    },
    "멸균팩": {
        "page": 13,
        "method": "내용물을 비우고 물로 헹군 뒤 말려서 배출한다. 빨대, 비닐 등 종이팩과 다른 재질은 제거한다. 일반 종이류와 섞이지 않게 종이팩 전용수거함에 배출하고, 전용수거함이 없으면 끈으로 묶어 종이류와 구분해 배출한다.",
        "not_included": "종이컵, 신문지 등 일반 종이류는 종이류 수거함으로 배출한다.",
    },
    "유리": {
        "page": 13,
        "method": "내용물을 비우고 물로 헹구는 등 이물질을 제거하여 배출한다. 담배꽁초 등 이물질을 넣지 않고, 깨지지 않도록 주의한다. 소주·맥주 등 빈용기보증금 대상 병은 소매점에 반납해 보증금을 환급받는다.",
        "not_included": "깨진 유리는 신문지에 싸서 종량제 봉투로 배출한다. 내열유리, 크리스탈, 판유리, 사기·도자기류는 특수규격마대 등 지자체 조례에 따라 배출한다.",
    },
}

# ── 상수 3: 재질 설명 (별표 비고 + 검색용 다른 이름) ──────
MATERIAL_INFO = {
    "": "",
    "PET": "PET(폴리에틸렌테레프탈레이트, 페트)",
    "HDPE": "HDPE(고밀도 폴리에틸렌)",
    "LDPE": "LDPE(저밀도 폴리에틸렌)",
    "PP": "PP(폴리프로필렌, 피피)",
    "PS": "PS(폴리스티렌)",
    "OTHER": ("OTHER(아더, 기타 플라스틱, 복합재질 마크): 목록에 없는 단일재질, 2가지 이상 플라스틱이 섞인 복합재질(PET-G 포함), "
          "합성수지와 다른 재질이 붙어 섞인 경우를 뜻한다. (별표 비고 6)"),
    "철": "철(철캔)",
    "알루미늄": "알루미늄(알미늄, 알루미늄캔)",
    "종량제 배출": "",   # 아래 JONGRYANG_NOTE 로 따로 처리
}

# 마크 글자 자체에 붙는 설명 (별표 비고)
MARK_NOTES = {
    "무색페트": "세제·화장품·워셔액 등 식용이 아닌 화학제품 병은 무색 투명한 PET라도 '플라스틱 PET'로 표시한다. (별표 비고 1)",
    "비닐류": "'비닐류'는 필름, 시트형 포장재를 의미한다. (별표 비고 5)",
}

# '종량제 배출' 재질일 때 덧붙이는 설명 (별표 비고 4)
JONGRYANG_NOTE = ("'종량제 배출' 표시는 몸체 외의 구성부분(마개, 잡자재 등)이 다른 재질과 코팅·라미네이션되어 "
                  "분리할 수 없는 경우에 붙는다. 표시된 구성부분은 떼어서 종량제 봉투로 배출하고, "
                  "몸체는 원래 마크의 배출 방법을 따른다. (별표 비고 4)")

# 빨강색 도포·첩합 마크 (별표 1번 (2)) — 마크 표와 모양이 달라 따로 정의
COATED_MARK = {
    "mark": "도포·첩합",
    "color": "빨강색",
    "content": (
    "[마크] 도포·첩합 분리배출 표시 (빨강색)\n"
    "다른 이름: 빨간 마크, 빨간색 분리배출 표시, 도포 첩합 표시, 코팅·라미네이션 표시\n"   # ← 추가
    "의미: 종이팩, 폴리스티렌페이퍼(PSP), 페트병, 기타 합성수지 용기·트레이류에 금속, 생분해성 수지 등 "
    "다른 재질이 섞이거나 코팅(도포)·라미네이션(첩합)되어 떼어낼 수 없는 경우에 붙는다. (별표 1번 (2))\n"
    "버리는 법: 재활용이 어려우므로 분리배출하지 않고 종량제 봉투로 배출한다."
    ),
}


def build_title(mark: str, material: str) -> str:
    """마크 글자와 재질로 문서 제목에 쓸 이름을 만든다. 예: '플라스틱 PP'"""
    return f"{mark} {material}".strip()


def build_content(mark: str, material: str) -> str:
    """마크 1개 문서의 본문(청크)을 만든다. 검색에 쓰이는 부분."""
    name = build_title(mark, material)
    lines = [f"[마크] {name} 분리배출 표시 ({MARK_TABLE[mark]['color']})"]

    if MATERIAL_INFO[material]:
        lines.append(f"재질: {MATERIAL_INFO[material]}")
    if mark in MARK_NOTES:
        lines.append(f"참고: {MARK_NOTES[mark]}")
    if material == "종량제 배출":
        lines.append(f"참고: {JONGRYANG_NOTE}")

    disposal = DISPOSAL[mark]
    lines.append(f"버리는 법: {disposal['method']}")
    if disposal["not_included"]:
        lines.append(f"주의: {disposal['not_included']}")
    return "\n".join(lines)


def build_document(mark: str, material: str, index: int) -> dict:
    """마크 x 재질 1쌍으로 문서 1개(청크 + 메타데이터)를 만든다."""
    name = build_title(mark, material)
    return {
        "doc_id": f"MARK_{index:03d}",
        "title": f"분리배출 표시 - {name}",
        "source_type": "external_mark",
        "source_file": f"{MARK_SOURCE_FILE}, {GUIDE_SOURCE_FILE}",
        "source_name": MARK_SOURCE_NAME,
        "region": "전국",
        "sido": "전국",
        "sigungu": "공통",
        "category": "분리배출_표시",
        "item_name": name,
        "mark_text": mark,
        "mark_color": MARK_TABLE[mark]["color"],
        "material": material,
        "page": DISPOSAL[mark]["page"],   # 버리는 법을 가져온 가이드라인 쪽
        "collected_at": COLLECTED_AT,
        "content": build_content(mark, material),
    }


def build_coated_document(index: int) -> dict:
    """빨강색 도포·첩합 마크 문서를 만든다."""
    return {
        "doc_id": f"MARK_{index:03d}",
        "title": f"분리배출 표시 - {COATED_MARK['mark']}",
        "source_type": "external_mark",
        "source_file": MARK_SOURCE_FILE,
        "source_name": MARK_SOURCE_NAME,
        "region": "전국",
        "sido": "전국",
        "sigungu": "공통",
        "category": "분리배출_표시",
        "item_name": COATED_MARK["mark"],
        "mark_text": COATED_MARK["mark"],
        "mark_color": COATED_MARK["color"],
        "material": "",
        "page": None,   # 가이드라인이 아니라 별표에 근거가 있음
        "collected_at": COLLECTED_AT,
        "content": COATED_MARK["content"],
    }


def save_json(path: Path, data: list) -> None:
    """리스트를 한글이 깨지지 않게 JSON으로 저장한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    docs = []
    for mark, info in MARK_TABLE.items():
        for material in info["materials"]:
            docs.append(build_document(mark, material, len(docs) + 1))
    docs.append(build_coated_document(len(docs) + 1))

    # 검증 1: 개수
    status = "✅" if len(docs) == EXPECTED_COUNT else "❌"
    print(f"{status} 문서 수: {len(docs)} / 기대 {EXPECTED_COUNT}")

    # 검증 2: 버리는 법이 빠진 마크 글자가 없는지
    missing = [mark for mark in MARK_TABLE if mark not in DISPOSAL]
    print(f"{'✅' if not missing else '❌'} 버리는 법 누락: {missing}")

    save_json(DOCS_PATH, docs)
    print(f"저장 완료: {DOCS_PATH}")
    print("\n[예시] 플라스틱 PP")
    print(next(d for d in docs if d["item_name"] == "플라스틱 PP")["content"])
