from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv
from openai import OpenAI


def load_eval_cases(eval_path: Path) -> list[dict[str, Any]]:
    if not eval_path.exists():
        raise FileNotFoundError(f"평가 파일을 찾을 수 없습니다: {eval_path}")

    raw = json.loads(eval_path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    if isinstance(raw, dict) and isinstance(raw.get("cases"), list):
        return [item for item in raw["cases"] if isinstance(item, dict)]
    raise ValueError(
        f"평가 파일 형식이 올바르지 않습니다(리스트 또는 'cases' 키 필요): {eval_path}"
    )


def extract_case_id(case: dict[str, Any], idx: int) -> str:
    for key in ("id", "eval_id", "case_id"):
        val = case.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return f"EVAL-{idx:02d}"


def extract_query(case: dict[str, Any]) -> str:
    for key in ("query", "question", "prompt", "text"):
        val = case.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def extract_expected_ids(case: dict[str, Any]) -> set[str]:
    for key in ("expected_doc_ids", "expected_ids", "target_doc_ids", "doc_ids"):
        val = case.get(key)
        if isinstance(val, list):
            return {str(x).strip() for x in val if str(x).strip()}
        if isinstance(val, str) and val.strip():
            return {val.strip()}
    return set()


def parse_where_filter(where_raw: str | None) -> dict[str, Any] | None:
    if not where_raw or not where_raw.strip():
        return None
    parsed = json.loads(where_raw)
    if not isinstance(parsed, dict):
        raise ValueError("--where 옵션은 JSON 객체 형태여야 합니다. 예: '{\"source_type\": \"external_local_rule\"}'")
    return parsed


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="ChromaDB 검색 품질 점검 스크립트")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    parser.add_argument(
        "--eval-file",
        type=Path,
        default=Path("data/fine_tuning/eval_cases.json"),
    )
    parser.add_argument(
        "--chroma-dir",
        type=Path,
        default=None,
        help="ingest_chroma.py와 동일한 ChromaDB 저장 경로",
    )
    parser.add_argument("--collection", type=str, default="recycling_rag")
    parser.add_argument("--embedding-model", type=str, default="text-embedding-3-small")
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument(
        "--where",
        type=str,
        default=None,
        help="Chroma 메타데이터 필터 JSON 문자열",
    )
    args = parser.parse_args()

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError(".env 또는 환경변수에 OPENAI_API_KEY가 설정되어 있지 않습니다.")

    root = args.project_root.resolve()
    eval_path = args.eval_file if args.eval_file.is_absolute() else (root / args.eval_file)
    default_chroma = Path(os.getenv("CHROMA_PERSIST_DIR", "data/chroma_db_clean"))
    chroma_dir = args.chroma_dir if args.chroma_dir is not None else default_chroma
    if not chroma_dir.is_absolute():
        chroma_dir = (root / chroma_dir).resolve()

    where_filter = parse_where_filter(args.where)
    cases = load_eval_cases(eval_path)

    client = OpenAI(api_key=api_key)
    chroma_client = chromadb.PersistentClient(path=str(chroma_dir))
    collection = chroma_client.get_collection(name=args.collection)

    total_docs = collection.count()
    print(
        f"[DB 정보] path={chroma_dir} | collection={args.collection} | "
        f"count={total_docs} | where={where_filter}"
    )
    if total_docs == 0:
        print("경고: 컬렉션에 저장된 문서가 0건입니다.")
        return

    n_results = min(max(1, args.top_k), total_docs)
    hit_count = 0
    mrr_sum = 0.0
    evaluated_count = 0

    for idx, case in enumerate(cases, start=1):
        case_id = extract_case_id(case, idx)
        query = extract_query(case)
        if not query:
            print(f"[{case_id}] 질의가 비어 있어 건너뜁니다.")
            continue

        emb = (
            client.embeddings.create(model=args.embedding_model, input=[query])
            .data[0]
            .embedding
        )
        query_kwargs: dict[str, Any] = {
            "query_embeddings": [emb],
            "n_results": n_results,
            "include": ["metadatas", "distances"],
        }
        if where_filter is not None:
            query_kwargs["where"] = where_filter

        res = collection.query(**query_kwargs)
        ids = res["ids"][0] if res.get("ids") else []
        dists = res["distances"][0] if res.get("distances") else []
        metas = res["metadatas"][0] if res.get("metadatas") else []

        expected_ids = extract_expected_ids(case)
        matched = False
        reciprocal_rank = 0.0
        if expected_ids:
            evaluated_count += 1
            for rank_idx, doc_id in enumerate(ids, start=1):
                if doc_id in expected_ids:
                    matched = True
                    reciprocal_rank = 1.0 / rank_idx
                    break
            if matched:
                hit_count += 1
            mrr_sum += reciprocal_rank

        status_str = f" | hit={matched}" if expected_ids else ""
        print(f"\n[{case_id}]{status_str} query={query}")
        for rank, (doc_id, dist, meta) in enumerate(zip(ids, dists, metas), start=1):
            sim = 1.0 - float(dist)
            meta = meta or {}
            source_type = meta.get("source_type", "")
            region = meta.get("region", "")
            category = meta.get("category", "")
            title = meta.get("title", "")
            print(
                f"  {rank}. id={doc_id} | sim={sim:.4f} | "
                f"source_type={source_type} | region={region} | "
                f"category={category} | title={title}"
            )

    if evaluated_count > 0:
        hit_at_k = hit_count / evaluated_count
        mrr_at_k = mrr_sum / evaluated_count
        print(
            f"\n[평가 요약] Hit@{n_results}: {hit_count}/{evaluated_count} ({hit_at_k:.2%}) | "
            f"MRR@{n_results}: {mrr_at_k:.4f}"
        )


if __name__ == "__main__":
    main()