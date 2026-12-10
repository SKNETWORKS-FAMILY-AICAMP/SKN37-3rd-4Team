from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv
from openai import OpenAI, RateLimitError

METADATA_STR_KEYS = (
    "doc_id",
    "title",
    "source_type",
    "source_file",
    "region",
    "sido",
    "sigungu",
    "category",
    "item_name",
    "facility",
    "zone_name",
    "data_date",
    "material",      # ← 추가: 마크 재질 (PP, OTHER 등) - 재질 필터용
    "mark_text",     # ← 추가: 마크 글자 (플라스틱, 비닐류 등)
    "mark_color",    # ← 추가: 마크 색
    "source_url",    # ← 추가: 원본 출처 링크
    "date",          # ← 추가: Q&A 작성일
)


def load_json_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get("records"), list):
        return [item for item in data["records"] if isinstance(item, dict)]
    raise ValueError(f"지원하지 않는 JSON 구조입니다: {path}")


def normalize_metadata(rec: dict[str, Any]) -> dict[str, str | int | float | bool]:
    meta: dict[str, str | int | float | bool] = {}
    for key in METADATA_STR_KEYS:
        val = rec.get(key)
        if val is not None:
            text = str(val).strip()
            if text:
                meta[key] = text

    # Chroma 메타데이터는 None을 허용하지 않으므로 유효한 스칼라 타입만 유지
    for num_key in ("page", "chunk_index"):
        val = rec.get(num_key)
        if isinstance(val, int) and not isinstance(val, bool):
            meta[num_key] = val

    return meta


def collect_valid_records(
    input_paths: list[Path],
    internal_dir: Path | None,
    limit: int | None,
) -> list[dict[str, Any]]:
    raw_records: list[dict[str, Any]] = []

    for path in input_paths:
        raw_records.extend(load_json_records(path))

    if internal_dir and internal_dir.exists():
        for json_file in sorted(internal_dir.glob("*.json")):
            raw_records.extend(load_json_records(json_file))

    seen_ids: set[str] = set()
    valid_records: list[dict[str, Any]] = []

    for idx, rec in enumerate(raw_records, start=1):
        content = str(rec.get("content", "")).strip()
        if not content:
            continue

        doc_id = str(rec.get("doc_id", "")).strip()
        if not doc_id:
            doc_id = f"DOC_{idx:05d}"

        if doc_id in seen_ids:
            continue
        seen_ids.add(doc_id)

        cleaned = dict(rec)
        cleaned["doc_id"] = doc_id
        cleaned["content"] = content
        valid_records.append(cleaned)

        if limit is not None and limit > 0 and len(valid_records) >= limit:
            break

    return valid_records


def embed_batch(
    client: OpenAI,
    batch: list[str],
    model: str,
    batch_idx: int,
    total_batches: int,
    max_retries: int = 6,
) -> list[list[float]]:
    delay = 2.0
    for attempt in range(max_retries + 1):
        try:
            resp = client.embeddings.create(model=model, input=batch)
            vectors = [item.embedding for item in resp.data]
            if len(vectors) != len(batch):
                raise RuntimeError(
                    f"임베딩 개수 불일치: 요청 {len(batch)}건, 응답 {len(vectors)}건"
                )
            return vectors
        except RateLimitError as e:
            if attempt == max_retries:
                raise RuntimeError(
                    f"배치 {batch_idx}/{total_batches} 임베딩 재시도 횟수 초과"
                ) from e
            print(
                f"[TPM 제한 대기] 배치 {batch_idx}/{total_batches} -> "
                f"{delay:.1f}초 후 재시도 ({attempt + 1}/{max_retries})"
            )
            time.sleep(delay)
            delay = min(delay * 2.0, 30.0)
    raise RuntimeError("임베딩 생성에 실패했습니다.")


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="정제 문서 ChromaDB 안정 적재 스크립트")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument(
        "--inputs",
        type=Path,
        nargs="+",
        default=[Path("data/processed/sigungu_waste_rules.json")],
        help="적재할 정제 JSON 파일 목록",
    )
    parser.add_argument(
        "--internal-dir",
        type=Path,
        default=Path("data/raw/internal"),
        help="내부 문서 JSON 디렉터리(없으면 자동 건너뜀)",
    )
    parser.add_argument(
        "--chroma-dir",
        type=Path,
        default=Path("data/chroma_db_clean"),
        help="ChromaDB 저장 디렉터리 경로",
    )
    parser.add_argument("--collection", type=str, default="recycling_rag")
    parser.add_argument("--embedding-model", type=str, default="text-embedding-3-small")
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--sleep-sec", type=float, default=0.5)
    parser.add_argument("--limit", type=int, default=None, help="최대 적재 문서 수 제한")
    parser.add_argument("--reset", action="store_true", help="기존 컬렉션 삭제 후 새로 생성")
    args = parser.parse_args()

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError(".env 또는 환경변수에 OPENAI_API_KEY가 설정되어 있지 않습니다.")

    root = args.project_root.resolve()
    input_paths = [
        p if p.is_absolute() else (root / p)
        for p in args.inputs
    ]
    internal_dir = (
        args.internal_dir if args.internal_dir.is_absolute() else (root / args.internal_dir)
    )
    chroma_dir = (
        args.chroma_dir if args.chroma_dir.is_absolute() else (root / args.chroma_dir)
    ).resolve()
    chroma_dir.mkdir(parents=True, exist_ok=True)

    valid_records = collect_valid_records(
        input_paths=input_paths,
        internal_dir=internal_dir,
        limit=args.limit,
    )
    if not valid_records:
        raise RuntimeError("적재할 유효 문서가 없습니다. 입력 JSON 경로와 내용을 확인하세요.")

    client = OpenAI(api_key=api_key)
    chroma_client = chromadb.PersistentClient(path=str(chroma_dir))

    if args.reset:
        try:
            chroma_client.delete_collection(name=args.collection)
        except Exception:
            pass

    collection = chroma_client.get_or_create_collection(
        name=args.collection,
        metadata={"hnsw:space": "cosine"},
    )

    total = len(valid_records)
    total_batches = (total + args.batch_size - 1) // args.batch_size

    for batch_idx, start_idx in enumerate(range(0, total, args.batch_size), start=1):
        chunk = valid_records[start_idx : start_idx + args.batch_size]
        batch_ids = [r["doc_id"] for r in chunk]
        batch_docs = [r["content"] for r in chunk]
        batch_metas = [normalize_metadata(r) for r in chunk]
        batch_embs = embed_batch(
            client=client,
            batch=batch_docs,
            model=args.embedding_model,
            batch_idx=batch_idx,
            total_batches=total_batches,
        )

        collection.upsert(
            ids=batch_ids,
            documents=batch_docs,
            metadatas=batch_metas,
            embeddings=batch_embs,
        )
        print(
            f"[적재 진행] 배치 {batch_idx}/{total_batches} 완료 "
            f"(누적 {min(start_idx + args.batch_size, total)}/{total}건)"
        )

        if args.sleep_sec > 0 and start_idx + args.batch_size < total:
            time.sleep(args.sleep_sec)

    print(
        f"적재 완료: 경로='{chroma_dir}' | 컬렉션='{args.collection}' | "
        f"총 {collection.count()}건 저장됨"
    )


if __name__ == "__main__":
    main()