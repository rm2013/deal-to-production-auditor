"""Environment-backed configuration for the auditor backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT = Path(__file__).resolve().parents[2]
# Root .env is the canonical deployment/LAN file; backend/.env is kept for
# backwards compatibility with the original local demo setup.
load_dotenv(ROOT / ".env", override=False)
load_dotenv(BACKEND_DIR / ".env", override=False)

SEED_CLOCK = "2026-02-14T09:00:00Z"
ACCOUNT_NAME = "Meridian Global Logistics (MGL)"
HITL_CONFIDENCE_THRESHOLD = 0.80
HITL_MARGIN_IMPACT_THRESHOLD_USD = 100_000.0
NIGHTLY_RESET_SCHEDULE = "0 3 * * *"
PUBLIC_MODE_REVIEW_MESSAGE = (
    "Public read-only demo: visitor review actions are disabled and do not change shared state."
)
PUBLIC_MODE_TICKET_MESSAGE = (
    "Public read-only demo: visitor ticket actions are disabled and do not change shared state."
)


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _as_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    subq_api_key: str
    subq_base_url: str
    subq_model: str
    subq_max_output_tokens: int
    openai_api_key: str
    openai_base_url: str
    openai_model: str
    mock_mode: bool
    input_token_rate: float
    cached_input_token_rate: float
    output_token_rate: float
    mock_cache_hit_rate: float
    mock_subq_latency_ms: int
    mock_rag_latency_ms: int
    cors_origins: tuple[str, ...]
    margin_floor: float

    @property
    def provider(self) -> str:
        if self.mock_mode:
            return "mock"
        if self.subq_api_key:
            return "subq"
        if self.openai_api_key:
            return "openai"
        return "unconfigured"

    @property
    def active_model(self) -> str:
        if self.mock_mode:
            return "deterministic-mock"
        return self.subq_model if self.subq_api_key else self.openai_model


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    origins = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    )
    return Settings(
        subq_api_key=os.getenv("SUBQ_API_KEY", "").strip(),
        subq_base_url=os.getenv("SUBQ_BASE_URL", "https://api.subq.ai/v1").strip(),
        subq_model=os.getenv("SUBQ_MODEL", "subq-savant-1.4").strip(),
        subq_max_output_tokens=_as_int("SUBQ_MAX_OUTPUT_TOKENS", 32000),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        mock_mode=_as_bool(os.getenv("MOCK_MODE"), True),
        input_token_rate=_as_float("INPUT_TOKEN_RATE", 0.10),
        cached_input_token_rate=_as_float("CACHED_INPUT_TOKEN_RATE", 0.01),
        output_token_rate=_as_float("OUTPUT_TOKEN_RATE", 0.40),
        mock_cache_hit_rate=_as_float("MOCK_CACHE_HIT_RATE", 0.87),
        mock_subq_latency_ms=_as_int("MOCK_SUBQ_LATENCY_MS", 8420),
        mock_rag_latency_ms=_as_int("MOCK_RAG_LATENCY_MS", 940),
        cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
        margin_floor=_as_float("MARGIN_FLOOR", 0.32),
    )


def estimate_cost(prompt_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    """Estimate USD cost using configurable per-1M-token rates."""
    settings = get_settings()
    cached = max(0, min(cached_tokens, prompt_tokens))
    uncached = max(0, prompt_tokens - cached)
    cost = (
        uncached / 1_000_000 * settings.input_token_rate
        + cached / 1_000_000 * settings.cached_input_token_rate
        + output_tokens / 1_000_000 * settings.output_token_rate
    )
    return round(cost, 6)


def mode_label(provider: str | None = None) -> str:
    """Human-readable mode badge, honest about the OpenAI fallback."""
    settings = get_settings()
    if settings.mock_mode:
        return "DEMO / MOCK"
    active = provider or settings.provider
    if active == "subq":
        return "LIVE SUBQ"
    if active == "openai":
        return "LIVE OPENAI FALLBACK"
    return "LIVE - UNCONFIGURED"


def vault_dir() -> Path:
    return BACKEND_DIR / "data" / "account_vault"


def data_dir() -> Path:
    return BACKEND_DIR / "data"


def golden_dataset_path() -> Path:
    return Path(__file__).resolve().parent / "evals" / "golden_dataset.json"


def frontend_dist() -> Path:
    return ROOT / "frontend" / "dist"


def frontend_public_dir() -> Path:
    """Committed static metadata files (robots, sitemap, favicon).

    Kept under backend/app/static so they are always present in the Python
    function bundle; Vite also uses this directory as its publicDir.
    """
    return BACKEND_DIR / "app" / "static"


def public_mode() -> bool:
    """Whether visitor actions are read-only.

    Explicit PUBLIC_MODE=1/0 wins. Otherwise Vercel deployments (VERCEL is set
    by the platform) default to public read-only mode, while local/Docker runs
    stay interactive.
    """
    raw = os.getenv("PUBLIC_MODE")
    if raw is not None and raw.strip() != "":
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    return bool(os.getenv("VERCEL"))


def runtime_dir() -> Path:
    """Writable runtime state directory.

    Local runs write into backend/data/runtime (gitignored). Serverless
    deployments get an ephemeral /tmp directory by default so the app never
    writes into the read-only function bundle.
    """
    raw = os.getenv("RUNTIME_DIR")
    if raw and raw.strip():
        return Path(raw)
    if os.getenv("VERCEL"):
        return Path("/tmp/deal-to-production-auditor")
    return data_dir() / "runtime"


def audit_log_path() -> Path:
    raw = os.getenv("AUDIT_LOG_PATH")
    return Path(raw) if raw and raw.strip() else runtime_dir() / "audit_log.jsonl"


def audit_seed_path() -> Path:
    """Committed, read-only system-generated audit baseline.

    Runtime audit entries (if any) take precedence. When the runtime log is
    empty or absent - as on Vercel, where /tmp is ephemeral - the UI displays
    this seed instead.
    """
    raw = os.getenv("AUDIT_SEED_PATH")
    return Path(raw) if raw and raw.strip() else data_dir() / "audit_seed.jsonl"


def decisions_path() -> Path:
    raw = os.getenv("DECISIONS_PATH")
    return Path(raw) if raw and raw.strip() else runtime_dir() / "decisions.json"


def tickets_path() -> Path:
    raw = os.getenv("TICKETS_PATH")
    return Path(raw) if raw and raw.strip() else runtime_dir() / "tickets.json"


def nightly_reset_marker_path() -> Path:
    raw = os.getenv("NIGHTLY_RESET_MARKER_PATH")
    return Path(raw) if raw and raw.strip() else runtime_dir() / "nightly_reset.json"


def nightly_reset_schedule() -> str:
    return NIGHTLY_RESET_SCHEDULE


def cron_secret() -> str:
    return os.getenv("CRON_SECRET", "")


def max_request_body_bytes() -> int:
    return _as_int("MAX_REQUEST_BODY_BYTES", 65536)


def rate_limit_max_requests() -> int:
    return _as_int("RATE_LIMIT_MAX_REQUESTS", 120)


def rate_limit_mutation_max_requests() -> int:
    return _as_int("RATE_LIMIT_MUTATION_MAX_REQUESTS", 20)


def rate_limit_window_seconds() -> int:
    return _as_int("RATE_LIMIT_WINDOW_SECONDS", 60)
