from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from openai import OpenAI

from configs.settings import settings

load_dotenv(override=False)


def _resolve_openai_api_key() -> str:
    key = (getattr(settings, "openai_api_key", "") or os.getenv("OPENAI_API_KEY") or "").strip()
    if not key or key.startswith("sk-your"):
        raise ValueError(
            ".env 파일 또는 환경변수에 유효한 OPENAI_API_KEY가 설정되어 있지 않습니다."
        )
    return key


@lru_cache(maxsize=1)
def get_openai_client() -> OpenAI:
    return OpenAI(api_key=_resolve_openai_api_key())


def embed_query_text(text: str) -> list[float]:
    client = get_openai_client()
    embedding_model = getattr(settings, "embedding_model", "text-embedding-3-small")
    resp = client.embeddings.create(model=embedding_model, input=[text])
    return resp.data[0].embedding


def get_chroma_collection():
    persist_dir = Path(getattr(settings, "chroma_persist_dir", "./data/chroma_db"))
    persist_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(persist_dir))
    collection_name = getattr(settings, "chroma_collection_name", "recycling_rag")

    try:
        return client.get_collection(name=collection_name)
    except Exception:
        return client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )