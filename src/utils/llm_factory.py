from __future__ import annotations

import asyncio
import weakref
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from openai import AsyncOpenAI

from configs.settings import settings

_ASYNC_CLIENTS_BY_LOOP: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, dict[str, AsyncOpenAI]
] = weakref.WeakKeyDictionary()


def get_async_openai_client(api_key: str | None = None) -> AsyncOpenAI:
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


@lru_cache(maxsize=1)
def load_prompts() -> dict[str, Any]:
    prompt_path = Path("configs/prompts.yaml")
    if not prompt_path.exists():
        return {}
    return yaml.safe_load(prompt_path.read_text(encoding="utf-8")) or {}