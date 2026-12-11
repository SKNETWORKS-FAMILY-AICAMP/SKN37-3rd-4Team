import json
import re

import streamlit as st

from data_loader import ROOT
import team_evaluation


@st.cache_data
def load_team_evaluation():
    report_path = ROOT / "docs" / "시스템 아키텍쳐.md"
    cases_path = ROOT / "data" / "fine_tuning" / "eval_cases.json"
    report = report_path.read_text(encoding="utf-8-sig")
    cases = json.loads(cases_path.read_text(encoding="utf-8-sig"))
    score = re.search(r"평가 스위트.*?\*\*(\d+)/(\d+)(?:\s*및\s*\d+/\d+)?\s*통과", report)
    latency = re.search(r"노드별 레이턴시.*?\*\*총 ([\d.]+)s\*\*", report)
    if latency:
        sample_seconds = float(latency[1])
    else:
        rag_latency = re.search(r"단일·OOD RAG\s*([\d.]+)\\?~([\d.]+)s", report)
        if not rag_latency:
            raise ValueError("평가 보고서 형식 확인 필요")
        sample_seconds = float(rag_latency[1])
    if not score:
        raise ValueError("평가 보고서 형식 확인 필요")
    passed, total = map(int, score.groups())
    return passed, total, sample_seconds, cases


def render():
    st.title("성능 분석")
    try:
        passed, total, sample_seconds, cases = load_team_evaluation()
    except (OSError, ValueError, KeyError):
        st.warning("팀 평가 보고서를 불러올 수 없습니다.")
        cases = []
    else:
        st.caption("팀 기존 평가 · 시스템 아키텍쳐 문서")
        first, second = st.columns(2)
        first.metric("평가 건수", f"{total}건")
        second.metric("평가 기준 통과", f"{passed}/{total}건")
        first.metric("예시 응답 시간", f"{sample_seconds:.2f}초")
        second.metric("평균 응답 시간", "미측정")
        st.caption("통과 조건은 폴백, 필수·금지 인용, 기대 키워드입니다. 응답 시간은 노드 프로파일 단일 실행값입니다.")
        if passed == total and len(cases) == total:
            with st.expander("질문 유형별 결과 및 성공 사례"):
                for case in cases:
                    with st.container(key=f"performance_case_{case['id']}"):
                        st.write(f"{case['id']} · {case['category']} · 통과")
                        st.caption(case["query"])

    result_path = ROOT / "data" / "processed" / "ui_eval_results.json"
    if result_path.exists():
        try:
            report = json.loads(result_path.read_text(encoding="utf-8-sig"))
            results = report["results"]
            if not results:
                raise ValueError("평가 데이터 없음")
            st.subheader("다시 실행한 평가")
            passed = sum(case["passed"] for case in results)
            measured = [case["tokens"] for case in results if case["tokens"] is not None]
            first, second = st.columns(2)
            first.metric("평가 기준 통과", f"{passed}/{len(results)}건")
            second.metric("평균 응답 시간", f"{sum(case['seconds'] for case in results) / len(results):.2f}초")
            first.metric("측정된 토큰 합계", f"{sum(measured):,}개" if measured else "미측정")
            second.metric("토큰 측정 건수", f"{len(measured)}/{len(results)}건")
            with st.expander("질문 유형, 성공 및 실패 사례"):
                st.dataframe(results, hide_index=True)
        except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError):
            st.warning("다시 실행한 평가 결과 파일의 형식을 확인해 주세요.")

    team_evaluation.render()
    with st.expander("별도 평가 항목"):
        st.write("검색 정확도 · 환각 발생률 · 현재 통합 UI의 멀티모달 정확도")
        st.caption("미측정")

    runs = st.session_state.get("chat_measurements", [])
    if runs:
        st.subheader("현재 세션 상담 실행")
        measured = [run["tokens"] for run in runs if run["tokens"] is not None]
        first, second = st.columns(2)
        first.metric("실행 건수", f"{len(runs)}건")
        second.metric("평균 실행 시간", f"{sum(run['elapsed_seconds'] for run in runs) / len(runs):.2f}초")
        first.metric("측정된 토큰 합계", f"{sum(measured):,}개" if measured else "미측정")
        second.metric("토큰 측정 건수", f"{len(measured)}/{len(runs)}건")
