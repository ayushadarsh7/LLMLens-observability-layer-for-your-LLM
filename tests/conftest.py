from __future__ import annotations

import pytest


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-api-key-for-ci")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "obs.db"))
    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c
