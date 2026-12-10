"""Cada test corre contra una base SQLite nueva en un directorio temporal."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("WR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("WR_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("WR_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("WR_OLLAMA_URL", "http://127.0.0.1:9")  # Ollama ausente a propósito
    (tmp_path / "data").mkdir()
    from backend import config, db as dbmod
    config.get_settings.cache_clear()
    dbmod.reset_engine()
    import backend.services.http as http
    http._client = None
    from backend.main import init_db
    init_db()
    from backend.adapters.base import load_all
    from backend.services.catalog import sync_catalog
    load_all()
    sync_catalog()
    yield dbmod
    dbmod.reset_engine()
    config.get_settings.cache_clear()
