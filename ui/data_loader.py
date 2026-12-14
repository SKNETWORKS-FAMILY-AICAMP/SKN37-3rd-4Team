"""Thin UI compatibility layer delegating reference data and schedules to backend services."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from configs.settings import settings
from src.services import catalog_service as _catalog
from src.services import schedule_service as _schedule

ROOT = Path(__file__).resolve().parents[1]
EXTERNAL = ROOT / "data" / "raw" / "external"
SCHEDULE_PATH = _schedule.SCHEDULE_PATH
TEAM_DATA_DIR = (
    Path(settings.recycle_team_data_dir)
    if getattr(settings, "recycle_team_data_dir", None)
    else (ROOT / "data")
)
WEEKDAYS = _schedule.WEEKDAYS
KINDS = _schedule.KINDS
SEOUL = _schedule.SEOUL
SCHEDULE_SOURCE = _schedule.SCHEDULE_SOURCE
FAQ_CASEBOOK_PATH = _catalog.FAQ_CASEBOOK_PATH
QA_DOCS_PATH = _catalog.QA_DOCS_PATH
DICT_CLEANED_PATH = _catalog.DICT_CLEANED_PATH
UI_ITEMS_PATH = _catalog.UI_ITEMS_PATH
FAQ_CASEBOOK_SOURCE = _catalog.FAQ_CASEBOOK_SOURCE
FAQ_CASEBOOK_PDF = TEAM_DATA_DIR / "raw" / "evaluation" / "recycling_qa_2026.pdf"

_areas = _schedule.extract_areas
region_rows = _schedule.region_rows
read_table = _catalog.read_table
guide_pages = _catalog.guide_pages
days_of_week = _schedule.days_of_week
_minutes = _schedule.parse_minutes
_time_text = _schedule.format_minutes
next_window = _schedule.next_window
kind_schedule = _schedule.kind_schedule
non_collection_days = _schedule.non_collection_days


def load_schedule(path: Path | None = None) -> pd.DataFrame:
    return _schedule.load_schedule(path or SCHEDULE_PATH)


def team_table(name: str) -> pd.DataFrame:
    return _catalog.team_table(name, team_data_dir=TEAM_DATA_DIR)


def load_items() -> pd.DataFrame:
    return _catalog.load_items(
        team_data_dir=TEAM_DATA_DIR,
        dict_cleaned_path=DICT_CLEANED_PATH,
        ui_items_path=UI_ITEMS_PATH,
    )


def fee_regions(fees: pd.DataFrame) -> pd.DataFrame:
    return fees[["시도_정규화", "시군구_정규화"]].rename(
        columns={"시도_정규화": "시도명", "시군구_정규화": "시군구명"}
    ).drop_duplicates()


def fee_matches(fees: pd.DataFrame, region: dict, question: str) -> pd.DataFrame:
    rows = fees.loc[
        fees["시도_정규화"].eq(region.get("province", ""))
        & fees["시군구_정규화"].eq(region.get("district", ""))
        & fees["수수료_검토"].str.casefold().eq("false")
        & fees["기준일_미래"].str.casefold().eq("false")
        & fees["기준일_오류"].str.casefold().eq("false")
        & fees["수수료_숫자"].str.fullmatch(r"[0-9]+(?:\.0+)?")
    ].copy()
    normalize = lambda text: re.sub(r"[^가-힣0-9a-z]", "", text.casefold()).replace("쇼파", "소파")
    query = normalize(question)
    rows["검색품목"] = rows["대형폐기물명"].map(lambda name: normalize(name.split("(")[0]))
    candidates = {name for name in rows["검색품목"] if len(name) >= 2 and name in query}
    names = {name for name in candidates if not any(name in other and other != name for other in candidates)}
    rows = rows.loc[rows["검색품목"].isin(names)]
    for specification in re.findall(r"\d+\s*(?:인용|인승|cm|센티)", question, re.IGNORECASE):
        value = normalize(specification).replace("센티", "cm")
        matched = rows["대형폐기물규격"].map(normalize).str.contains(value, regex=False)
        if matched.any():
            rows = rows.loc[matched]
    columns = ["대형폐기물명", "대형폐기물규격", "수수료_숫자", "관리기관명", "기준일_정규화"]
    return rows[columns].drop_duplicates().sort_values(["대형폐기물명", "대형폐기물규격"])


def faq_entries() -> list[tuple[str, str, str]]:
    return _catalog.faq_entries(
        faq_casebook_path=FAQ_CASEBOOK_PATH,
        faq_casebook_pdf=FAQ_CASEBOOK_PDF,
        qa_docs_path=QA_DOCS_PATH,
    )
