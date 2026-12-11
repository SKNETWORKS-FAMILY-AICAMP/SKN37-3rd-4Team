from __future__ import annotations

import asyncio
import weakref
from contextlib import asynccontextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from openai import AsyncOpenAI

from configs.settings import settings

_ASYNC_CLIENTS_BY_LOOP: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, dict[str, AsyncOpenAI]
] = weakref.WeakKeyDictionary()
_request_client: ContextVar[AsyncOpenAI | None] = ContextVar("request_openai_client", default=None)


def get_async_openai_client(api_key: str | None = None) -> AsyncOpenAI:
    if api_key is None:
        scoped = _request_client.get()
        if scoped is not None:
            return scoped
    key = api_key if api_key is not None else settings.openai_api_key
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return AsyncOpenAI(api_key=key)
    bucket = _ASYNC_CLIENTS_BY_LOOP.setdefault(loop, {})
    client = bucket.get(key)
    if client is None:
        client = AsyncOpenAI(api_key=key)
        bucket[key] = client
    return client


@asynccontextmanager
async def request_openai_client():
    """Streamlit 등 요청별 이벤트 루프를 사용하는 환경에서 루프 범위 클라이언트를 제공합니다."""
    async with AsyncOpenAI(api_key=settings.openai_api_key, timeout=40.0, max_retries=1) as client:
        token = _request_client.set(client)
        try:
            yield client
        finally:
            _request_client.reset(token)


def build_parse_kwargs(model_name: str, reasoning_effort: str | None = None) -> dict[str, Any]:
    """추론 지원 모델(GPT-6/GPT-5 등)에만 reasoning_effort 옵션을 안전하게 전달합니다."""
    effort = (
        getattr(settings, "llm_reasoning_effort", "none")
        if reasoning_effort is None
        else reasoning_effort
    )
    if not effort:
        return {}
    normalized_model = (model_name or "").strip().lower()
    normalized_effort = effort.strip().lower()
    if normalized_model.startswith(("gpt-6", "gpt-5")):
        return {"reasoning_effort": normalized_effort}
    if normalized_model.startswith(("o1", "o3", "o4")) and normalized_effort != "none":
        return {"reasoning_effort": normalized_effort}
    return {}


@lru_cache(maxsize=1)
def load_prompts() -> dict[str, Any]:
    prompt_path = Path("configs/prompts.yaml")
    if not prompt_path.exists():
        return {}
    return yaml.safe_load(prompt_path.read_text(encoding="utf-8")) or {}