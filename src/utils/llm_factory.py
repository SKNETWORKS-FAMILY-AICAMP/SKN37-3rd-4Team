from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from openai import AsyncOpenAI

from configs.settings import settings


@lru_cache(maxsize=1)
def get_async_openai_client() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.openai_api_key)


@lru_cache(maxsize=1)
def load_prompts() -> dict[str, Any]:
    prompt_path = Path("configs/prompts.yaml")
    if not prompt_path.exists():
        return {}
    return yaml.safe_load(prompt_path.read_text(encoding="utf-8")) or {}