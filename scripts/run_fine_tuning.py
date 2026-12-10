from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import APIStatusError, OpenAI, PermissionDeniedError

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def validate_jsonl(path: Path) -> int:
    if not path.exists():
        raise FileNotFoundError(f"학습/검증 파일이 없습니다: {path}")

    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"파일이 비어 있습니다: {path}")

    for idx, line in enumerate(lines, start=1):
        obj = json.loads(line)
        messages = obj.get("messages")
        if not isinstance(messages, list) or len(messages) < 2:
            raise ValueError(f"{path} {idx}번째 줄: 'messages' 형식이 올바르지 않습니다.")
        for msg in messages:
            if not isinstance(msg, dict) or "role" not in msg or "content" not in msg:
                raise ValueError(f"{path} {idx}번째 줄: 메시지에 'role' 또는 'content'가 없습니다.")

    return len(lines)


def save_job_record(record_path: Path, payload: dict[str, Any]) -> None:
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run_fine_tuning(
    train_path: Path,
    val_path: Path | None,
    model: str,
    suffix: str | None,
    n_epochs: int | str,
    record_path: Path,
) -> None:
    load_dotenv(ROOT_DIR / ".env")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or api_key.startswith("sk-your"):
        raise EnvironmentError(".env 또는 환경변수에 유효한 OPENAI_API_KEY가 설정되어 있지 않습니다.")

    train_count = validate_jsonl(train_path)
    val_count = validate_jsonl(val_path) if val_path and val_path.exists() else 0
    print(f"[검증 완료] train={train_count}건 ({train_path}), val={val_count}건 ({val_path if val_count else '없음'})")

    client = OpenAI(api_key=api_key)

    print("[업로드 중] 학습 파일 업로드...")
    with train_path.open("rb") as f_train:
        train_file = client.files.create(file=f_train, purpose="fine-tune")
    print(f"  - training_file_id: {train_file.id}")

    val_file_id: str | None = None
    if val_path and val_path.exists() and val_count > 0:
        print("[업로드 중] 검증 파일 업로드...")
        with val_path.open("rb") as f_val:
            val_file = client.files.create(file=f_val, purpose="fine-tune")
        val_file_id = val_file.id
        print(f"  - validation_file_id: {val_file_id}")

    hyperparameters: dict[str, Any] = {}
    if str(n_epochs).lower() != "auto":
        hyperparameters["n_epochs"] = int(n_epochs)

    create_kwargs: dict[str, Any] = {
        "training_file": train_file.id,
        "model": model,
    }
    if val_file_id:
        create_kwargs["validation_file"] = val_file_id
    if suffix:
        create_kwargs["suffix"] = suffix
    if hyperparameters:
        create_kwargs["hyperparameters"] = hyperparameters

    try:
        print(f"[잡 생성 중] base_model={model}")
        job = client.fine_tuning.jobs.create(**create_kwargs)
    except PermissionDeniedError as e:
        record = {
            "status": "permission_denied_403",
            "model": model,
            "training_file_id": train_file.id,
            "validation_file_id": val_file_id,
            "error": str(e),
        }
        save_job_record(record_path, record)
        print("\n[403 권한 제한] 현재 조직 계정에서 새 Fine-Tuning 잡 생성이 허용되지 않습니다.")
        print(f"업로드된 파일 ID 기록: {record_path}")
        print("대안: 작성된 train.jsonl / val.jsonl / eval_cases.json으로 베이스라인 회귀 평가 및 프롬프트 고도화를 진행하세요.")
        return
    except APIStatusError as e:
        record = {
            "status": f"api_error_{e.status_code}",
            "model": model,
            "training_file_id": train_file.id,
            "validation_file_id": val_file_id,
            "error": str(e),
        }
        save_job_record(record_path, record)
        raise

    record = {
        "status": job.status,
        "job_id": job.id,
        "fine_tuned_model": job.fine_tuned_model,
        "model": model,
        "training_file_id": train_file.id,
        "validation_file_id": val_file_id,
    }
    save_job_record(record_path, record)

    print("\n[파인튜닝 잡 생성 완료]")
    print(f"  - job_id: {job.id}")
    print(f"  - status: {job.status}")
    print(f"  - fine_tuned_model: {job.fine_tuned_model or '(학습 완료 후 할당됨)'}")
    print(f"  - 기록 저장 경로: {record_path}")
    print("\n완료된 뒤 .env의 FINETUNED_GENERATOR_MODEL에 생성된 fine_tuned_model ID를 넣어 평가하세요.")


def parse_args() -> argparse.Namespace:
    default_model = os.getenv("FINETUNED_GENERATOR_MODEL") or os.getenv("BASE_LLM_MODEL") or "gpt-4o-mini"
    parser = argparse.ArgumentParser(description="분리수거 generate 파인튜닝 잡 생성 스크립트")
    parser.add_argument(
        "--train-file",
        type=Path,
        default=ROOT_DIR / "data" / "fine_tuning" / "train.jsonl",
    )
    parser.add_argument(
        "--val-file",
        type=Path,
        default=ROOT_DIR / "data" / "fine_tuning" / "val.jsonl",
    )
    parser.add_argument("--model", type=str, default=default_model)
    parser.add_argument("--suffix", type=str, default="faq-disposal-gen")
    parser.add_argument("--n-epochs", type=str, default="auto", help="정수 또는 'auto'")
    parser.add_argument(
        "--record-file",
        type=Path,
        default=ROOT_DIR / "data" / "fine_tuning" / "latest_ft_job.json",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_fine_tuning(
        train_path=args.train_file,
        val_path=args.val_file,
        model=args.model,
        suffix=args.suffix,
        n_epochs=args.n_epochs,
        record_path=args.record_file,
    )