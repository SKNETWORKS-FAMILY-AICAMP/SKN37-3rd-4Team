"""Render measured team benchmarks from the shared evaluation CSVs."""

import logging

import pandas as pd
import streamlit as st

from data_loader import team_table

METHODS = {
    "baseline": "기본 LLM", "basic_rag": "기본 RAG",
    "improved_rag": "개선 RAG", "agentic_rag": "Agent RAG",
}


def _number(column):
    return pd.to_numeric(column, errors="coerce")


def render():
    try:
        runs = team_table("final_eval_metrics.csv").copy()
        scores = team_table("final_eval_scores.csv")
    except (OSError, ValueError, KeyError):
        logging.getLogger(__name__).warning("팀 비교 평가 CSV를 읽지 못했습니다.")
        st.caption("팀 비교 평가 파일을 불러올 수 없습니다.")
        return

    st.subheader("팀 방식별 비교 평가")
    st.caption("별도 Recycle AI 평가 · 11_evaluation.ipynb · final_eval_metrics.csv / final_eval_scores.csv")
    total = len(runs)
    st.write(f"질문 {runs['question'].nunique()}건 · 방식 {runs['method'].nunique()}개 · 실행 {total}건")
    runs["seconds"] = _number(runs["seconds"])
    runs["total_tokens"] = _number(runs["total_tokens"])
    runs["failed"] = runs["error"].str.strip().ne("")
    summary = runs.groupby("method", sort=False).agg(
        runs=("question", "size"), errors=("failed", "sum"),
        latency=("seconds", "mean"), tokens=("total_tokens", "mean"),
    ).join(scores.set_index("method"))
    summary["방법"] = summary.index.map(lambda method: METHODS.get(method, method))
    for column, count, label in (
        ("accuracy", "accuracy_n", "답변 정확도"),
        ("grounded_rate", "grounded_n", "근거 충실도"),
    ):
        values = _number(summary[column])
        summary[label] = [
            f"{value:.1%} ({int(number)}건)" if pd.notna(value) and pd.notna(number) and number > 0 else "미측정"
            for value, number in zip(values, _number(summary[count]))
        ]
    st.dataframe(
        summary.rename(columns={
            "runs": "실행 건수", "errors": "실행 오류", "latency": "평균 응답 시간(초)", "tokens": "평균 토큰",
        })[["방법", "실행 건수", "실행 오류", "평균 응답 시간(초)", "평균 토큰", "답변 정확도", "근거 충실도"]].round(2),
        hide_index=True,
    )
    with st.expander("질문별 실행 결과와 사례"):
        query = st.selectbox("평가 질문", list(runs["question"].unique()))
        for run in runs.loc[runs["question"].eq(query)].to_dict("records"):
            label = METHODS.get(run["method"], run["method"])
            st.markdown(f"**{label} · {'실행 오류' if run['failed'] else '응답 수신'}**")
            st.write(run["error"] if run["failed"] else run["answer"])
            if run["evidence"]:
                st.caption("검색 근거 기록")
                st.code(run["evidence"], language=None)
        if not runs["failed"].any():
            st.caption("이 비교 실행에서 기록된 실행 오류는 0건입니다.")

    try:
        images = team_table("multimodal_review.csv").copy()
    except (OSError, ValueError, KeyError):
        st.caption("멀티모달 평가 파일을 불러올 수 없습니다.")
        return
    st.subheader("팀 멀티모달 실행")
    measured = _number(images["vision_seconds"])
    tokens = _number(images["vision_tokens"])
    judged = images["recognition_correct"].str.strip().ne("").sum()
    disposal_judged = images["disposal_correct"].str.strip().ne("").sum()
    first, second = st.columns(2)
    first.metric("이미지 평가 건수", f"{len(images)}건")
    second.metric("평균 이미지 분석 시간", f"{measured.mean():.2f}초" if measured.notna().any() else "미측정")
    first.metric("평균 이미지 분석 토큰", f"{tokens.mean():,.0f}개" if tokens.notna().any() else "미측정")
    second.metric("분석 실행 오류", f"{images['error'].str.strip().ne('').sum()}건")
    st.caption(f"인식 수동 채점 {judged}건 · 배출 안내 수동 채점 {disposal_judged}건 · multimodal_review.csv")
    with st.expander("사진 사례와 확인 질문"):
        st.dataframe(
            images[["image", "predicted_items", "clarification", "error"]].rename(columns={
                "image": "사례", "predicted_items": "인식 결과", "clarification": "확인 질문", "error": "실행 오류",
            }), hide_index=True,
        )
