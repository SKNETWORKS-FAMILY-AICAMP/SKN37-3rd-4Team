"""data/raw/collection_points 폴더의 공공데이터 수거함 CSV 파일들을 SQLite/DB에 일괄 적재합니다."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.services.collection_point_service import load_collection_points_directory  # noqa: E402
from src.services.database import init_db  # noqa: E402


def main() -> None:
    target = sys.argv[1] if len(sys.argv) > 1 else None
    init_db()
    summary = load_collection_points_directory(target)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
