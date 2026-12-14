"""품목 사전, 분리배출 표시 마크(25종), 공식 FAQ 조회 백엔드 서비스."""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from configs.settings import settings

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXTERNAL_DIR = PROJECT_ROOT / "data" / "raw" / "external"
TEAM_DATA_DIR = (
    Path(settings.recycle_team_data_dir)
    if getattr(settings, "recycle_team_data_dir", None)
    else (PROJECT_ROOT / "data")
)
FAQ_CASEBOOK_PATH = PROJECT_ROOT / "data" / "processed" / "faq_2026.json"
QA_DOCS_PATH = PROJECT_ROOT / "data" / "processed" / "qa_docs.json"
DICT_CLEANED_PATH = PROJECT_ROOT / "data" / "processed" / "recycling_dict_cleaned.csv"
UI_ITEMS_PATH = PROJECT_ROOT / "ui" / "data" / "items.csv"
FAQ_CASEBOOK_SOURCE = "2026년도 내 손안의 분리배출 앱 Q&A 사례 100"
FAQ_CASEBOOK_PDF = TEAM_DATA_DIR / "raw" / "evaluation" / "recycling_qa_2026.pdf"

PLASTIC_CODES = ("PET", "HDPE", "LDPE", "PP", "PS", "OTHER")
_CONTAINER_GUIDE = (
    "음료용기, 세정용기",
    "내용물을 비우고 헹굽니다. 상표와 다른 재질의 부속품을 제거한 뒤 배출합니다.",
    "다른 재질이 붙은 혼합 제품은 지자체 안내를 확인하세요.",
)
_FILM_GUIDE = (
    "일회용 비닐봉투, 비닐 포장재",
    "내용물과 이물질을 제거하고 봉투에 담아 흩날리지 않게 배출합니다.",
    "이물질을 제거하기 어려운 랩은 지역의 일반폐기물 배출 기준을 확인하세요.",
)
_BIO_PLASTIC_GUIDE = (
    "바이오 재질이 표시된 포장재",
    "포장에 표시된 재질과 지자체 안내에 따라 분리배출합니다.",
    "바이오 원료 표시는 생분해 여부를 의미하지 않습니다.",
)
_CAN_GUIDE = (
    "음료캔, 통조림캔",
    "내용물을 비우고 물로 헹군 뒤 금속캔으로 배출합니다.",
    "플라스틱 뚜껑 등 다른 재질은 분리하세요.",
)

MARK_GROUPS: dict[str, dict[str, tuple[str, str, str]]] = {
    "플라스틱": {
        "무색페트": (
            "투명 생수병, 투명 음료 페트병",
            "내용물을 비우고 헹군 뒤 라벨을 제거합니다. 병을 누르고 뚜껑을 닫아 무색페트 전용 수거함에 배출합니다.",
            "유색 페트병이나 일회용 플라스틱 컵과 섞지 마세요.",
        ),
        **{f"플라스틱 {code}": _CONTAINER_GUIDE for code in PLASTIC_CODES},
        **{f"바이오 {code}": _BIO_PLASTIC_GUIDE for code in PLASTIC_CODES[:-1]},
    },
    "비닐류": {f"비닐류 {code}": _FILM_GUIDE for code in PLASTIC_CODES},
    "캔류": {"캔류 철": _CAN_GUIDE, "캔류 알루미늄": _CAN_GUIDE},
    "종이": {
        "종이": (
            "신문지, 책자, 종이 상자",
            "물기에 젖지 않게 펴서 모으고 테이프나 스프링 등 다른 재질을 제거한 뒤 배출합니다.",
            "감열지나 다른 재질을 입힌 종이는 종이류 수거함에 넣지 마세요.",
        ),
        "종이팩": (
            "우유팩, 주스팩",
            "내용물을 비우고 물로 헹군 뒤 말려 종이팩 수거함에 배출합니다.",
            "빨대, 비닐 등 다른 재질을 제거하세요.",
        ),
        "멸균팩": (
            "멸균우유팩, 두유팩",
            "비우고 헹군 뒤 말려 멸균팩 수거함에 배출합니다. 전용 수거함이 없으면 지역 안내를 확인하세요.",
            "일반 종이류와 섞지 말고 빨대나 뚜껑 등 다른 재질은 제거하세요.",
        ),
    },
    "기타": {
        "유리": (
            "음료병, 기타 유리병",
            "내용물을 비우고 유리병 수거함에 배출합니다. 보증금 대상 빈 병은 반환할 수 있습니다.",
            "깨진 유리, 도자기와 내열유리는 유리병 수거함에 섞지 마세요.",
        ),
        "도포·첩합": (
            "재질이 겹쳐 붙은 복합 포장재",
            "제품에 표시된 배출 안내와 지자체 기준을 확인하세요.",
            "재질을 분리할 수 없으면 종량제봉투 배출 대상인지 확인하세요.",
        ),
    },
}
MARKS: dict[str, tuple[str, str, str]] = {
    mark: guide for group in MARK_GROUPS.values() for mark, guide in group.items()
}


@lru_cache(maxsize=8)
def read_table(path: Path, revision: int) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")


def team_table(name: str, team_data_dir: Path | None = None) -> pd.DataFrame:
    base_dir = team_data_dir or TEAM_DATA_DIR
    path = base_dir / "processed" / name
    return read_table(path, path.stat().st_mtime_ns)


def load_items(
    team_data_dir: Path | None = None,
    dict_cleaned_path: Path | None = None,
    ui_items_path: Path | None = None,
) -> pd.DataFrame:
    base_dir = team_data_dir or TEAM_DATA_DIR
    official = base_dir / "raw" / "team" / "품목별기본배출안내_공식1560개.csv"
    if official.is_file():
        frame = read_table(official, official.stat().st_mtime_ns).rename(
            columns={"품목명": "품목", "폐기물분류": "분류", "폐기물분류경로": "분류 경로"}
        )[["품목", "분류", "분류 경로", "배출방법", "유의사항", "상세페이지URL"]]
        frame = frame.assign(분류=frame["분류"].str.split("|", regex=False)).explode(
            "분류", ignore_index=True
        )
        frame = frame.apply(lambda column: column.str.strip())
        return frame.loc[frame["품목"].ne("") & frame["분류"].ne("")].drop_duplicates()

    cleaned_path = dict_cleaned_path or DICT_CLEANED_PATH
    if cleaned_path.is_file():
        raw = read_table(cleaned_path, cleaned_path.stat().st_mtime_ns)
        method_col = raw["disposal_summary"].where(
            raw["disposal_summary"].str.strip().ne(""), raw["feature_text"]
        )
        frame = pd.DataFrame(
            {
                "품목": raw["item_name"],
                "분류": raw["waste_category"],
                "분류 경로": raw["condition_candidates"],
                "배출방법": method_col,
                "유의사항": raw["notice_text"],
                "상세페이지URL": raw["source_url"],
            }
        )
        frame = frame.assign(분류=frame["분류"].str.split(",", regex=False)).explode(
            "분류", ignore_index=True
        )
        frame = frame.apply(lambda column: column.str.strip())
        return frame.loc[frame["품목"].ne("") & frame["분류"].ne("")].drop_duplicates()

    fallback_path = ui_items_path or UI_ITEMS_PATH
    basic = read_table(fallback_path, fallback_path.stat().st_mtime_ns)
    basic["분류 경로"] = ""
    basic["유의사항"] = ""
    basic["상세페이지URL"] = ""
    basic["출처"] = "내 손안의 분리배출"
    return basic.loc[basic["품목"].ne("") & basic["분류"].ne("")].drop_duplicates()


def _normalize_search(text: str) -> str:
    return "".join(text.casefold().split())


def search_items(
    category: str | None = None,
    query: str = "",
    limit: int = 100,
) -> dict[str, Any]:
    frame = load_items()
    categories = sorted(frame["분류"].unique().tolist())
    scoped = frame
    if category and category.strip():
        scoped = scoped.loc[scoped["분류"].eq(category.strip())]
    q_norm = _normalize_search(query)
    if q_norm:
        mask = scoped["품목"].map(_normalize_search).str.contains(q_norm, regex=False) | scoped[
            "배출방법"
        ].map(_normalize_search).str.contains(q_norm, regex=False)
        scoped = scoped.loc[mask]

    records: list[dict[str, str]] = []
    for row in scoped.head(limit).to_dict("records"):
        records.append(
            {
                "item": str(row.get("품목", "")),
                "category": str(row.get("분류", "")),
                "category_path": str(row.get("분류 경로", "")),
                "disposal_method": str(row.get("배출방법", "")),
                "notice": str(row.get("유의사항", "")),
                "source_url": str(row.get("상세페이지URL", "")),
                "source": str(row.get("출처", "")),
            }
        )
    return {
        "categories": categories,
        "total_matches": int(len(scoped)),
        "items": records,
    }


def get_recycle_marks(group: str | None = None) -> dict[str, Any]:
    selected_group = (group or "").strip()
    groups = list(MARK_GROUPS.keys())
    items: list[dict[str, str]] = []
    for grp_name, grp_marks in MARK_GROUPS.items():
        if selected_group and grp_name != selected_group:
            continue
        for mark_name, (sample_items, method, warnings) in grp_marks.items():
            items.append(
                {
                    "group": grp_name,
                    "name": mark_name,
                    "sample_items": sample_items,
                    "method": method,
                    "warnings": warnings,
                }
            )
    return {"groups": groups, "total": len(items), "marks": items}


@lru_cache(maxsize=1)
def guide_pages() -> dict[int, dict[str, Any]]:
    records = json.loads(
        (EXTERNAL_DIR / "env_guide_pages.json").read_text(encoding="utf-8-sig")
    )
    return {int(record["page"]): record for record in records}


def faq_entries(
    faq_casebook_path: Path | None = None,
    faq_casebook_pdf: Path | None = None,
    qa_docs_path: Path | None = None,
) -> list[tuple[str, str, str]]:
    entries: list[tuple[str, str, str]] = []
    for record in guide_pages().values():
        if not 21 <= int(record["page"]) <= 25:
            continue
        for question, answer in re.findall(
            r"(?ms)^Q\s*:\s*(.*?)\s*^A\s*:\s*(.*?)(?=^Q\s*:|\Z)",
            record["content"],
        ):
            lines = [
                line.replace("\x07", "").strip()
                for line in answer.splitlines()
                if line.strip()
            ]
            while lines and re.fullmatch(r"[가-힣 ]+류|기 타", lines[-1]):
                lines.pop()
            if lines:
                entries.append(
                    (" ".join(question.split()), " ".join(lines), record["title"])
                )

    casebook_path = faq_casebook_path or FAQ_CASEBOOK_PATH
    casebook_pdf = faq_casebook_pdf or FAQ_CASEBOOK_PDF
    qa_path = qa_docs_path or QA_DOCS_PATH
    casebook_entries: list[tuple[str, str, str]] = []
    try:
        if casebook_path.is_file():
            cases = json.loads(casebook_path.read_text(encoding="utf-8"))
            casebook_entries = [
                (row["question"], row["answer"], FAQ_CASEBOOK_SOURCE) for row in cases
            ]
        elif casebook_pdf.is_file():
            from scripts.preprocess_faq_2026 import write_cases

            write_cases(casebook_pdf, casebook_path)
            cases = json.loads(casebook_path.read_text(encoding="utf-8"))
            casebook_entries = [
                (row["question"], row["answer"], FAQ_CASEBOOK_SOURCE) for row in cases
            ]
        elif qa_path.is_file():
            cases = json.loads(qa_path.read_text(encoding="utf-8"))
            casebook_entries = [
                (row["question"], row["answer"], FAQ_CASEBOOK_SOURCE)
                for row in cases
                if row.get("question") and row.get("answer")
            ]
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        logger.exception("로컬 Q&A 사례집 데이터를 읽지 못했습니다.")
    else:
        entries.extend(casebook_entries)
    return entries


def search_faqs(query: str = "", limit: int = 50) -> dict[str, Any]:
    entries = faq_entries()
    q_norm = _normalize_search(query)
    matched = (
        [
            entry
            for entry in entries
            if any(q_norm in _normalize_search(text) for text in entry[:2])
        ]
        if q_norm
        else entries
    )
    return {
        "total": len(matched),
        "faqs": [
            {"question": q, "answer": a, "source": src}
            for q, a, src in matched[:limit]
        ],
    }


def get_team_evaluation() -> dict[str, Any]:
    """문서에 기록된 팀 평가 통과 현황과 평가셋 케이스 목록을 반환합니다."""
    report_path = PROJECT_ROOT / "docs" / "시스템 아키텍쳐.md"
    cases_path = PROJECT_ROOT / "data" / "fine_tuning" / "eval_cases.json"
    report = report_path.read_text(encoding="utf-8-sig")
    cases = json.loads(cases_path.read_text(encoding="utf-8-sig"))
    score = re.search(r"평가 스위트.*?\*\*(\d+)/(\d+)(?:\s*및\s*\d+/\d+)?\s*통과", report)
    latency = re.search(r"노드별 레이턴시.*?\*\*총 ([\d.]+)s\*\*", report)
    if latency:
        sample_seconds = float(latency[1])
    else:
        rag_latency = re.search(r"(?:단일·OOD|일반)\s*RAG\s*([\d.]+)\\?~([\d.]+)s", report)
        if not rag_latency:
            raise ValueError("평가 보고서 형식 확인 필요")
        sample_seconds = float(rag_latency[1])
    if not score:
        raise ValueError("평가 보고서 형식 확인 필요")
    passed, total = map(int, score.groups())
    return {
        "passed": passed,
        "total": total,
        "sample_seconds": sample_seconds,
        "cases": cases,
    }
