from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_vercel_config_uses_fastapi_preset_public_output_and_security_headers():
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert config["version"] == 2
    # Forces the FastAPI preset for the deployment even if Project Settings say "Other".
    assert config["framework"] == "fastapi"
    assert "outputDirectory" not in config
    assert "npm --prefix frontend ci" in config["buildCommand"]
    assert "npm --prefix frontend run build" in config["buildCommand"]
    assert "cp -r frontend/dist public" in config["buildCommand"]
    assert not any("/api/" in r["source"] for r in config.get("rewrites", []))
    header_keys = {h["key"] for h in config["headers"][0]["headers"]}
    assert {
        "Strict-Transport-Security",
        "Content-Security-Policy",
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
        "Permissions-Policy",
        "Cross-Origin-Opener-Policy",
    }.issubset(header_keys)
    assert config["crons"] == [
        {"path": "/api/internal/nightly-reset", "schedule": "0 3 * * *"}
    ]


def test_vercel_entrypoint_is_configured_at_project_root():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.vercel]" in pyproject
    assert 'entrypoint = "index:app"' in pyproject
    assert "[tool.pytest.ini_options]" in pyproject
    assert 'testpaths = ["backend/tests"]' in pyproject
    assert not (ROOT / "api" / "index.py").exists()
    ignore = (ROOT / ".vercelignore").read_text(encoding="utf-8").splitlines()
    for entry in [".venv", "frontend/node_modules", ".vercel", ".env", "backend/.env"]:
        assert entry in ignore

    sys.path.insert(0, str(ROOT))
    import index  # noqa: PLC0415
    from app.main import app as main_app  # noqa: PLC0415

    assert index.app is main_app
    assert "Deal-to-Production" in index.app.title


def test_requirements_are_in_sync_and_include_runtime_and_test_deps():
    root_requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    backend_requirements = (ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
    assert root_requirements == backend_requirements
    for package in ["fastapi", "uvicorn", "pydantic", "python-dotenv", "openai", "json-repair", "httpx", "pytest"]:
        assert package in root_requirements


def test_frontend_has_social_metadata_favicon_noscript_and_synthetic_banner():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    for needle in [
        'rel="canonical"',
        'href="https://deal-auditor.ssc-i.com/"',
        'property="og:title"',
        'property="og:description"',
        'content="https://deal-auditor.ssc-i.com/og-image.png"',
        'name="twitter:card"',
        'name="twitter:image"',
        'rel="icon"',
        "<noscript>",
        "SYNTHETIC DEMO - NOT REAL DATA",
        "Deal-to-Production Revenue &amp; Scope Auditor",
    ]:
        assert needle in html
    static_dir = ROOT / "backend" / "app" / "static"
    assert (static_dir / "favicon.svg").exists()
    assert (static_dir / "robots.txt").exists()
    assert (static_dir / "sitemap.xml").exists()
    assert (static_dir / "og-image.png").exists()
    assert "https://deal-auditor.ssc-i.com/sitemap.xml" in (
        static_dir / "robots.txt"
    ).read_text(encoding="utf-8")
    assert "https://deal-auditor.ssc-i.com/" in (
        static_dir / "sitemap.xml"
    ).read_text(encoding="utf-8")


def test_frontend_api_client_defaults_to_same_origin_and_vite_proxies_api():
    api_ts = (ROOT / "frontend" / "src" / "api.ts").read_text(encoding="utf-8")
    assert '?? ""' in api_ts
    assert "http://localhost:8000" not in api_ts
    vite = (ROOT / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    assert '"/api": "http://127.0.0.1:8000"' in vite
    assert 'publicDir: "../backend/app/static"' in vite
    app_tsx = (ROOT / "frontend" / "src" / "App.tsx").read_text(encoding="utf-8")
    assert "SYNTHETIC DEMO - NOT REAL DATA" in app_tsx
    assert "readOnly={readOnly}" in app_tsx
    assert "public read-only" in app_tsx


def test_makefile_dockerfile_and_ci_targets_exist():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ["setup:", "seed-data:", "check-data:", "frontend-build:", "run:", "test:", "eval:", "dev-frontend:"]:
        assert target in makefile
    assert "scripts/seed_data.py --check" in makefile
    assert "node --test frontend/src/logic.test.js" in makefile
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "scripts/seed_data.py" in dockerfile
    assert "uvicorn app.main:app" in dockerfile
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "make check-data" in ci
    assert "make test" in ci
    assert "make eval" in ci


def test_env_examples_document_public_mode_and_secret():
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for needle in ["MOCK_MODE=true", "PUBLIC_MODE=0", "CRON_SECRET=", "RATE_LIMIT_MAX_REQUESTS=120"]:
        assert needle in env_example
    assert env_example == (ROOT / "backend" / ".env.example").read_text(encoding="utf-8")
