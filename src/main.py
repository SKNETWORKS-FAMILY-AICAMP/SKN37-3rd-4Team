from __future__ import annotations

from fastapi import FastAPI

from src.api.routes import router

app = FastAPI(
    title="분리수거 품목별 안내 RAG 질의응답 API",
    version="0.1.0",
    description="Chroma DB, LangGraph, Pydantic, MCP 기반 환각 방지 분리수거 안내 시스템",
)
app.include_router(router, prefix="/api/v1")