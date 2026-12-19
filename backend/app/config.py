"""Environment-backed configuration for the auditor backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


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


def golden_dataset_path() -> Path:
    return Path(__file__).resolve().parent / "evals" / "golden_dataset.json"
