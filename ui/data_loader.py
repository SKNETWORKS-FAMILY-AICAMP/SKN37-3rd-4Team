"""Load official reference data shared by home, search, and chat."""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from configs.settings import settings

ROOT = Path(__file__).resolve().parents[1]
EXTERNAL = ROOT / "data" / "raw" / "external"
SCHEDULE_PATH = EXTERNAL / "생활쓰레기배출정보.csv"
TEAM_DATA_DIR = Path(settings.recycle_team_data_dir) if getattr(settings, "recycle_team_data_dir", None) else (ROOT / "data")
WEEKDAYS = "월화수목금토일"
KINDS = {"재활용품": "재활용품", "음식물쓰레기": "음식물쓰레기", "생활쓰레기": "일반쓰레기"}
SEOUL = ZoneInfo("Asia/Seoul")
SCHEDULE_SOURCE = "전국 생활쓰레기 배출정보 표준데이터"
FAQ_CASEBOOK_PATH = ROOT / "data" / "processed" / "faq_2026.json"
QA_DOCS_PATH = ROOT / "data" / "processed" / "qa_docs.json"
DICT_CLEANED_PATH = ROOT / "data" / "processed" / "recycling_dict_cleaned.csv"
UI_ITEMS_PATH = ROOT / "ui" / "data" / "items.csv"
FAQ_CASEBOOK_SOURCE = "2026년도 내 손안의 분리배출 앱 Q&A 사례 100"
FAQ_CASEBOOK_PDF = TEAM_DATA_DIR / "raw" / "evaluation" / "recycling_qa_2026.pdf"


@lru_cache(maxsize=4)
def _schedule(path: Path, revision: int) -> pd.DataFrame:
    frame = pd.read_csv(path, encoding="utf-8-sig", dtype=str).fillna("")
    for key in ("시도명", "시군구명"):
        frame[key] = frame[key].str.strip()
    frame = frame.loc[frame["시도명"].ne("") & frame["시군구명"].ne("")].copy()
    areas = []
    for target, zone in zip(frame["관리구역대상지역명"], frame["관리구역명"]):
        areas.append(_areas(target) or _areas(zone) or [""])
    frame["동"] = areas
    return frame.explode("동").reset_index(drop=True)


def _areas(text: str) -> list[str]:
    # Keep administrative names and ignore route, street, and housing labels.
    text = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", "", text)
    pieces = re.split(r"[+,/;·\n]", text)
    return list(dict.fromkeys(
        part.strip() for part in pieces
        if re.fullmatch(r"[가-힣][가-힣0-9.·-]{0,19}[읍면동]", part.strip())
        and part.strip() not in {"일부동", "전체동", "행정동", "법정동", "주말동"}
    ))


def load_schedule(path: Path = SCHEDULE_PATH) -> pd.DataFrame:
    return _schedule(path, path.stat().st_mtime_ns)


def region_rows(schedule: pd.DataFrame, region: dict[str, str]) -> pd.DataFrame:
    rows = schedule.loc[
        schedule["시도명"].eq(region.get("province", ""))
        & schedule["시군구명"].eq(region.get("district", ""))
    ]
    if neighborhood := region.get("neighborhood"):
        return rows.loc[rows["동"].eq(neighborhood)]
    return rows


@lru_cache(maxsize=8)
def read_table(path: Path, revision: int) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")


def team_table(name: str) -> pd.DataFrame:
    path = TEAM_DATA_DIR / "processed" / name
    return read_table(path, path.stat().st_mtime_ns)


def load_items() -> pd.DataFrame:
    official = TEAM_DATA_DIR / "raw" / "team" / "품목별기본배출안내_공식1560개.csv"
    if official.is_file():
        frame = read_table(official, official.stat().st_mtime_ns).rename(
            columns={"품목명": "품목", "폐기물분류": "분류", "폐기물분류경로": "분류 경로"}
        )[["품목", "분류", "분류 경로", "배출방법", "유의사항", "상세페이지URL"]]
        frame = frame.assign(분류=frame["분류"].str.split("|", regex=False)).explode("분류", ignore_index=True)
        frame = frame.apply(lambda column: column.str.strip())
        return frame.loc[frame["품목"].ne("") & frame["분류"].ne("")].drop_duplicates()

    if DICT_CLEANED_PATH.is_file():
        raw = read_table(DICT_CLEANED_PATH, DICT_CLEANED_PATH.stat().st_mtime_ns)
        method_col = raw["disposal_summary"].where(raw["disposal_summary"].str.strip().ne(""), raw["feature_text"])
        frame = pd.DataFrame({
            "품목": raw["item_name"],
            "분류": raw["waste_category"],
            "분류 경로": raw["condition_candidates"],
            "배출방법": method_col,
            "유의사항": raw["notice_text"],
            "상세페이지URL": raw["source_url"],
        })
        frame = frame.assign(분류=frame["분류"].str.split(",", regex=False)).explode("분류", ignore_index=True)
        frame = frame.apply(lambda column: column.str.strip())
        return frame.loc[frame["품목"].ne("") & frame["분류"].ne("")].drop_duplicates()

    basic = read_table(UI_ITEMS_PATH, UI_ITEMS_PATH.stat().st_mtime_ns)
    basic["분류 경로"] = ""
    basic["유의사항"] = ""
    basic["상세페이지URL"] = ""
    basic["출처"] = "내 손안의 분리배출"
    return basic.loc[basic["품목"].ne("") & basic["분류"].ne("")].drop_duplicates()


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


@lru_cache(maxsize=1)
def guide_pages() -> dict[int, dict]:
    records = json.loads((EXTERNAL / "env_guide_pages.json").read_text(encoding="utf-8-sig"))
    return {int(record["page"]): record for record in records}


def faq_entries() -> list[tuple[str, str, str]]:
    entries = []
    for record in guide_pages().values():
        if not 21 <= int(record["page"]) <= 25:
            continue
        for question, answer in re.findall(
            r"(?ms)^Q\s*:\s*(.*?)\s*^A\s*:\s*(.*?)(?=^Q\s*:|\Z)", record["content"]
        ):
            lines = [line.replace("\x07", "").strip() for line in answer.splitlines() if line.strip()]
            while lines and re.fullmatch(r"[가-힣 ]+류|기 타", lines[-1]):
                lines.pop()
            if lines:
                entries.append((" ".join(question.split()), " ".join(lines), record["title"]))
    try:
        if FAQ_CASEBOOK_PATH.is_file():
            cases = json.loads(FAQ_CASEBOOK_PATH.read_text(encoding="utf-8"))
            casebook_entries = [(row["question"], row["answer"], FAQ_CASEBOOK_SOURCE) for row in cases]
        elif FAQ_CASEBOOK_PDF.is_file():
            from scripts.preprocess_faq_2026 import write_cases

            write_cases(FAQ_CASEBOOK_PDF, FAQ_CASEBOOK_PATH)
            cases = json.loads(FAQ_CASEBOOK_PATH.read_text(encoding="utf-8"))
            casebook_entries = [(row["question"], row["answer"], FAQ_CASEBOOK_SOURCE) for row in cases]
        elif QA_DOCS_PATH.is_file():
            cases = json.loads(QA_DOCS_PATH.read_text(encoding="utf-8"))
            casebook_entries = [
                (row["question"], row["answer"], FAQ_CASEBOOK_SOURCE)
                for row in cases
                if row.get("question") and row.get("answer")
            ]
        else:
            casebook_entries = []
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        logging.getLogger(__name__).exception("로컬 Q&A 사례집 데이터를 읽지 못했습니다.")
    else:
        entries.extend(casebook_entries)
    return entries


def days_of_week(text: str) -> set[int]:
    if not re.fullmatch(r"[월화수목금토일](?:요일)?(?:[+,\s]+[월화수목금토일](?:요일)?)*", text.strip()):
        return set()
    return {WEEKDAYS.index(day) for day in re.findall(r"([월화수목금토일])(?:요일)?", text)}


def _minutes(text: str) -> int | None:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text.strip())
    if not match:
        return None
    hour, minute = map(int, match.groups())
    if hour == 24 and minute == 0:
        return 1440
    return hour * 60 + minute if hour < 24 and minute < 60 else None


def _time_text(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def next_window(days: set[int], start: int, end: int, now: datetime) -> tuple[datetime, datetime]:
    overnight = end < start
    for offset in range(-1 if overnight else 0, 8):
        day = now.date() + timedelta(days=offset)
        if day.weekday() not in days:
            continue
        midnight = datetime.combine(day, datetime.min.time(), tzinfo=now.tzinfo)
        opens = midnight + timedelta(minutes=start)
        closes = midnight + timedelta(minutes=end + (1440 if overnight else 0))
        if now < closes:
            return opens, closes
    raise ValueError("유효한 배출 시간대를 찾을 수 없습니다.")


def kind_schedule(rows: pd.DataFrame, prefix: str, now: datetime) -> dict | None:
    columns = [f"{prefix}배출{field}" for field in ("요일", "시작시각", "종료시각")]
    rules = set()
    for raw_days, raw_start, raw_end in rows[columns].itertuples(index=False, name=None):
        days = days_of_week(raw_days)
        start, end = _minutes(raw_start), _minutes(raw_end)
        if not days or start is None or end is None or start == 1440 or start == end:
            return None
        rules.add((tuple(sorted(days)), start, end))
    if len(rules) != 1:
        return None
    days, start, end = rules.pop()
    opens, closes = next_window(set(days), start, end, now)
    today = opens.date() == now.date() or opens <= now < closes
    ended_next_day = "익일 " if end < start else ""
    return {
        "days": "·".join(WEEKDAYS[day] for day in days),
        "time": f"{_time_text(start)}–{ended_next_day}{_time_text(end)}",
        "next": f"{opens:%m/%d} ({WEEKDAYS[opens.weekday()]})" + (" · 배출 중" if opens <= now < closes else ""),
        "date": opens.date(),
        "today": today,
    }


def non_collection_days(rows: pd.DataFrame) -> list[str]:
    return sorted({value.strip() for value in rows["미수거일"] if value.strip() not in {"", "없음", "-"}})
