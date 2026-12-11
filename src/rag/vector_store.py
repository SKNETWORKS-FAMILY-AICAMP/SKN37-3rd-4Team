from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from openai import AsyncOpenAI, OpenAI

from configs.settings import settings
from src.utils.llm_factory import get_async_openai_client as _get_loop_async_openai_client
from src.utils.usage import record_usage

load_dotenv(override=False)

_EMBEDDING_CACHE_MAXSIZE = 256
_embedding_cache: dict[tuple[str, str], list[float]] = {}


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


def get_async_openai_client() -> AsyncOpenAI:
    return _get_loop_async_openai_client(api_key=_resolve_openai_api_key())


def _cache_set_embedding(key: tuple[str, str], vec: list[float]) -> None:
    if len(_embedding_cache) >= _EMBEDDING_CACHE_MAXSIZE:
        oldest_key = next(iter(_embedding_cache))
        _embedding_cache.pop(oldest_key, None)
    _embedding_cache[key] = vec


def _prepare_embedding_batch(texts: list[str], embedding_model: str) -> tuple[list[str], list[str]]:
    normalized = [str(t or "") for t in texts]
    missing: list[str] = []
    seen_missing: set[str] = set()
    for txt in normalized:
        cache_key = (embedding_model, txt)
        if cache_key not in _embedding_cache and txt not in seen_missing:
            missing.append(txt)
            seen_missing.add(txt)
    return normalized, missing


def embed_query_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    embedding_model = getattr(settings, "embedding_model", "text-embedding-3-small")
    normalized, missing = _prepare_embedding_batch(texts, embedding_model)
    if missing:
        client = get_openai_client()
        resp = client.embeddings.create(model=embedding_model, input=missing)
        record_usage(resp)
        for txt, item in zip(missing, resp.data):
            _cache_set_embedding((embedding_model, txt), item.embedding)
    return [_embedding_cache[(embedding_model, txt)] for txt in normalized]


async def aembed_query_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    embedding_model = getattr(settings, "embedding_model", "text-embedding-3-small")
    normalized, missing = _prepare_embedding_batch(texts, embedding_model)
    if missing:
        client = get_async_openai_client()
        resp = await client.embeddings.create(model=embedding_model, input=missing)
        record_usage(resp)
        for txt, item in zip(missing, resp.data):
            _cache_set_embedding((embedding_model, txt), item.embedding)
    return [_embedding_cache[(embedding_model, txt)] for txt in normalized]


def embed_query_text(text: str) -> list[float]:
    return embed_query_texts([text])[0]


@lru_cache(maxsize=4)
def _get_cached_chroma_collection(persist_dir_str: str, collection_name: str):
    persist_dir = Path(persist_dir_str)
    persist_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(persist_dir))
    try:
        return client.get_collection(name=collection_name)
    except Exception:
        return client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )


class VectorStoreUnavailable(RuntimeError):
    """ChromaDB 인덱스 파일이 없거나 비어 있을 때 발생합니다."""


def require_populated_collection():
    path = Path(getattr(settings, "chroma_persist_dir", "./data/chroma_db_v2"))
    if not (path / "chroma.sqlite3").is_file():
        raise VectorStoreUnavailable("검색 DB가 없습니다. Chroma 데이터와 설정 경로를 확인해 주세요.")
    collection_name = getattr(settings, "chroma_collection_name", "waste_rules_v2")
    try:
        client = chromadb.PersistentClient(path=str(path))
        collection = client.get_collection(name=collection_name)
        count = collection.count()
    except Exception as error:
        raise VectorStoreUnavailable(
            "검색 컬렉션을 열 수 없습니다. Chroma 데이터와 설정을 확인해 주세요."
        ) from error
    if not count:
        raise VectorStoreUnavailable("검색 컬렉션이 비어 있습니다. 분리배출 자료 적재 상태를 확인해 주세요.")
    return collection


def get_chroma_collection():
    persist_dir = str(Path(getattr(settings, "chroma_persist_dir", "./data/chroma_db")))
    collection_name = getattr(settings, "chroma_collection_name", "recycling_rag")
    return _get_cached_chroma_collection(persist_dir, collection_name)


def clear_vector_store_cache() -> None:
    _embedding_cache.clear()
    _get_cached_chroma_collection.cache_clear()