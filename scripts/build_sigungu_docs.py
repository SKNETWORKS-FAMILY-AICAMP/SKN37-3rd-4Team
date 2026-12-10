from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

INVALID_TOKENS = {"", "없음", "미상", "해당없음", "nan", "none", "null", "-"}


def clean_text(val: object) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = re.sub(r"\s+", " ", str(val)).strip()
    return "" if s.lower() in INVALID_TOKENS else s


def format_time_range(start_val: object, end_val: object) -> str:
    s = clean_text(start_val)
    e = clean_text(end_val)
    if s and e:
        return f"{s}~{e}"
    return s or e


def normalize_method_key(text: str) -> str:
    # 동일 규칙인데 공백/기호만 다른 경우를 묶기 위한 정규화 키
    return re.sub(r"[\s·,()]+", "", text).lower()


def _format_slot(day: str, time_range: str) -> str:
    if day and time_range:
        return f"{day} {time_range}"
    return day or time_range


def collect_category_rules(
    df_group: pd.DataFrame,
    method_col: str,
    day_col: str | None = None,
    start_col: str | None = None,
    end_col: str | None = None,
) -> list[dict[str, str]]:
    merged: dict[str, dict[str, object]] = {}

    for _, row in df_group.iterrows():
        method = clean_text(row[method_col]) if method_col in df_group.columns else ""
        day = clean_text(row[day_col]) if day_col and day_col in df_group.columns else ""
        time_range = (
            format_time_range(row[start_col], row[end_col])
            if start_col
            and end_col
            and start_col in df_group.columns
            and end_col in df_group.columns
            else ""
        )
        if not any([method, day, time_range]):
            continue

        label_method = method or "지자체 기준 배출"
        norm_key = normalize_method_key(label_method)

        if norm_key not in merged:
            merged[norm_key] = {
                "method": label_method,
                "days": [],
                "times": [],
                "slots": [],
            }

        entry = merged[norm_key]
        days_list: list[str] = entry["days"]  # type: ignore[assignment]
        times_list: list[str] = entry["times"]  # type: ignore[assignment]
        slots_list: list[str] = entry["slots"]  # type: ignore[assignment]

        if day and day not in days_list:
            days_list.append(day)
        if time_range and time_range not in times_list:
            times_list.append(time_range)

        slot_text = _format_slot(day, time_range)
        if slot_text and slot_text not in slots_list:
            slots_list.append(slot_text)

    results: list[dict[str, str]] = []
    for item in merged.values():
        method_str: str = item["method"]  # type: ignore[assignment]
        days_str = " / ".join(item["days"])  # type: ignore[arg-type]
        times_str = " / ".join(item["times"])  # type: ignore[arg-type]
        slots_list: list[str] = item["slots"]  # type: ignore[assignment]

        if slots_list:
            summary = f"{method_str} ({' / '.join(slots_list)})"
        else:
            summary = method_str

        results.append(
            {
                "method": method_str,
                "days": days_str,
                "times": times_str,
                "summary": summary,
            }
        )
    return results


def build_sigungu_docs(csv_path: Path, out_path: Path) -> list[dict]:
    df = pd.read_csv(csv_path, encoding="utf-8-sig", low_memory=False)
    docs: list[dict] = []

    for idx, ((sido_raw, sigungu_raw), group) in enumerate(
        df.groupby(["시도명", "시군구명"], dropna=False), start=1
    ):
        sido = clean_text(sido_raw)
        sigungu = clean_text(sigungu_raw)
        region = " ".join(p for p in [sido, sigungu] if p).strip()
        if not region:
            continue

        recyc_rules = collect_category_rules(
            group,
            "재활용품배출방법",
            "재활용품배출요일",
            "재활용품배출시작시각",
            "재활용품배출종료시각",
        )
        gen_rules = collect_category_rules(
            group,
            "생활쓰레기배출방법",
            "생활쓰레기배출요일",
            "생활쓰레기배출시작시각",
            "생활쓰레기배출종료시각",
        )
        food_rules = collect_category_rules(
            group,
            "음식물쓰레기배출방법",
            "음식물쓰레기배출요일",
            "음식물쓰레기배출시작시각",
            "음식물쓰레기배출종료시각",
        )
        bulk_rules = collect_category_rules(
            group,
            "일시적다량폐기물배출방법",
            None,
            "일시적다량폐기물배출시작시각",
            "일시적다량폐기물배출종료시각",
        )

        holidays: list[str] = []
        if "미수거일" in group.columns:
            for val in group["미수거일"]:
                h = clean_text(val)
                if h and h not in holidays:
                    holidays.append(h)

        lines = [f"[{region} 시·군·구별 폐기물·품목 분류 배출 방법]"]
        if recyc_rules:
            lines.append("- 재활용품: " + " | ".join(r["summary"] for r in recyc_rules))
        if gen_rules:
            lines.append("- 생활쓰레기(종량제 등): " + " | ".join(r["summary"] for r in gen_rules))
        if food_rules:
            lines.append("- 음식물쓰레기: " + " | ".join(r["summary"] for r in food_rules))
        if bulk_rules:
            lines.append("- 일시적다량폐기물: " + " | ".join(r["summary"] for r in bulk_rules))
        if holidays:
            lines.append("- 미수거일: " + " / ".join(holidays))

        safe_region = re.sub(r"[^\w가-힣]+", "_", region).strip("_")
        docs.append(
            {
                "doc_id": f"SIGUNGU_{safe_region}_{idx:03d}",
                "title": f"{region} 품목별·분류별 배출 방법",
                "source_type": "external_local_rule",
                "source_file": csv_path.name,
                "region": region,
                "sido": sido,
                "sigungu": sigungu,
                "category": "시군구_배출방법_일정",
                "content": "\n".join(lines),
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8")
    return docs


if __name__ == "__main__":
    created = build_sigungu_docs(
        Path("data/raw/external/생활쓰레기배출정보.csv"),
        Path("data/processed/sigungu_waste_rules.json"),
    )
    print(f"생성 완료: {len(created)}개 시·군·구 문서")