from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import config  # noqa: E402
from app.agents import orchestrator  # noqa: E402
from app.main import app  # noqa: E402
from app.security import reset_rate_limiters  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    """Give every test its own runtime directory and clean settings/limits."""
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("MOCK_MODE", "true")
    for name in (
        "PUBLIC_MODE",
        "VERCEL",
        "CRON_SECRET",
        "MARGIN_FLOOR",
        "RATE_LIMIT_MAX_REQUESTS",
        "RATE_LIMIT_MUTATION_MAX_REQUESTS",
        "RATE_LIMIT_WINDOW_SECONDS",
        "MAX_REQUEST_BODY_BYTES",
        "AUDIT_LOG_PATH",
        "AUDIT_SEED_PATH",
        "DECISIONS_PATH",
        "TICKETS_PATH",
        "NIGHTLY_RESET_MARKER_PATH",
        "SUBQ_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    config.get_settings.cache_clear()
    orchestrator.reset_store()
    reset_rate_limiters()
    yield
    config.get_settings.cache_clear()
    orchestrator.reset_store()
    reset_rate_limiters()


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client
