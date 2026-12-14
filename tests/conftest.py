from __future__ import annotations

import pytest

from configs.settings import settings
from src.services.database import init_db, reset_db_engine


@pytest.fixture(autouse=True, scope="session")
def isolated_test_database(tmp_path_factory: pytest.TempPathFactory):
    db_file = tmp_path_factory.mktemp("db") / "test_recycle_all.db"
    original_url = settings.database_url
    settings.database_url = f"sqlite:///{db_file.as_posix()}"
    reset_db_engine()
    init_db()
    try:
        yield db_file
    finally:
        reset_db_engine()
        settings.database_url = original_url
