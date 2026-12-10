from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from configs.settings import settings
from src.api.routes import router, warmup_resources


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await warmup_resources()
    yield


app = FastAPI(
    title="분리수거 품목별 안내 RAG 질의응답 API",
    version="0.1.0",
    description="Chroma DB, LangGraph, Pydantic, MCP 기반 환각 방지 분리수거 안내 시스템",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(getattr(settings, "cors_allow_origins", ["*"])),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api/v1")