from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

API_URL = "http://127.0.0.1:8000/api/v1/chat"


def _clean_step_text(step: str) -> str:
    # 문장 앞쪽에 붙은 "1) ", "1. ", "(1) " 등 번호 접두사를 반복 제거
    cleaned = re.sub(r"^\s*(?:\(?\d+\s*[.)]\s*)+", "", step or "").strip()
    return cleaned or (step or "").strip()


def send_chat(query: str, region: str | None, facility: str | None) -> tuple[dict, float]:
    payload: dict[str, object] = {"query": query}
    if region:
        payload["region"] = region
    if facility:
        payload["facility"] = facility

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    start_time = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    elapsed_sec = time.perf_counter() - start_time
    return body, elapsed_sec


def print_answer(
    ans: dict,
    region: str | None = None,
    elapsed_sec: float | None = None,
) -> None:
    print(
        f"\n[품목] {ans.get('item')} | [분류] {ans.get('disposal_category')} | [폴백] {ans.get('is_fallback')}"
    )
    if elapsed_sec is not None:
        print(f"[응답 시간] {elapsed_sec:.2f}초")

    steps = ans.get("steps") or []
    if steps:
        print("[배출 방법]")
        for i, s in enumerate(steps, 1):
            print(f"  {i}. {_clean_step_text(s)}")
    warnings = ans.get("warnings") or []
    if warnings:
        print("[주의사항]")
        for w in warnings:
            print(f"  - {w}")

    raw_note = (ans.get("local_or_facility_note") or "").strip()
    if raw_note:
        note = raw_note
    elif region and region != "전국":
        note = f"{region} 차이 정보 없음"
    else:
        note = "해당 시·군·구 차이 정보 없음"
    print(f"[지역/시설 안내] {note}")

    citations = ans.get("citations") or []
    if citations:
        c_list = [f"{c.get('doc_id')} ({c.get('source_type')})" for c in citations]
        print(f"[근거 문서] {', '.join(c_list)}")
    print("-" * 60)


def main() -> None:
    region: str | None = "전국"
    facility: str | None = "공통"

    print(
        "분리수거 안내 챗봇 시작 (종료: /exit 또는 quit, "
        "지역 변경: /region 서초구, 시설 변경: /facility 공동주택_아파트, 상태 확인: /status)"
    )
    print(f"현재 컨텍스트 -> region={region or '미지정'}, facility={facility or '미지정'}\n")

    while True:
        try:
            user_input = input("나> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n대화를 종료합니다.")
            break

        if not user_input:
            continue
        if user_input.lower() in {"/exit", "exit", "quit"}:
            print("대화를 종료합니다.")
            break
        if user_input.lower() in {"/status", "/context"}:
            print(f"현재 컨텍스트 -> region={region or '미지정'}, facility={facility or '미지정'}")
            continue
        if user_input.startswith("/region"):
            val = user_input[len("/region") :].strip()
            region = val or None
            print(f"[설정] region -> {region or '미지정(기본값)'}")
            continue
        if user_input.startswith("/facility"):
            val = user_input[len("/facility") :].strip()
            facility = val or None
            print(f"[설정] facility -> {facility or '미지정(기본값)'}")
            continue

        try:
            ans, elapsed_sec = send_chat(user_input, region, facility)
            print_answer(ans, region=region, elapsed_sec=elapsed_sec)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            print(f"[HTTP {e.code}] {body}")
        except Exception as e:
            print(f"[오류] {e}")


if __name__ == "__main__":
    main()