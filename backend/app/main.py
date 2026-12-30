"""FastAPI server for the Deal-to-Production Revenue & Scope Auditor.

Run from the repository root with:
    .venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from .agents.mcp_tools import clause_lookup, tool_catalog
from .agents.orchestrator import (
    create_ticket,
    decide,
    export_blueprint,
    get_findings,
    list_tickets,
    run_audit,
)
from .agents.subq_auditor import AuditorError
from .banner import BANNER, RESULTS_LABEL, SYNTHETIC_NOTE
from .config import (
    ACCOUNT_NAME,
    HITL_CONFIDENCE_THRESHOLD,
    HITL_MARGIN_IMPACT_THRESHOLD_USD,
    cron_secret,
    frontend_dist,
    frontend_public_dir,
    get_settings,
    max_request_body_bytes,
    mode_label,
    nightly_reset_schedule,
    public_mode,
    rate_limit_max_requests,
    rate_limit_mutation_max_requests,
    rate_limit_window_seconds,
)
from .corpus_loader import load_vault, total_tokens, visible_documents
from .evals.eval_runner import run_eval
from .models import (
    AuditLogResponse,
    AuditRequest,
    AuditResponse,
    BlueprintResponse,
    ClauseLookupResponse,
    DealDeskTicket,
    DealFinding,
    DecisionRequest,
    DecisionResponse,
    EvalResponse,
    ExportRequest,
    HealthResponse,
    MetaResponse,
    Role,
    TicketRequest,
    TicketResponse,
    ToolCatalogResponse,
    VaultDocInfo,
    VaultResponse,
)
from .runtime import (
    effective_audit_log,
    last_nightly_reset,
    run_nightly_reset,
)
from .security import (
    SECURITY_HEADERS,
    PublicModeError,
    body_too_large,
    client_key,
    get_limiters,
    reset_rate_limiters,
)

VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    print(BANNER)
    print(
        f"{RESULTS_LABEL} - mode={mode_label()} public_mode={public_mode()}"
    )
    yield


app = FastAPI(
    title="Deal-to-Production Revenue & Scope Auditor",
    description=(
        f"{BANNER}. SubQ full-account audit, deterministic margin guardrails, RBAC, "
        "HITL routing and a chunked-RAG A/B eval harness."
    ),
    version=VERSION,
    lifespan=lifespan,
)

_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(_settings.cors_origins),
    # Local dev convenience: Vite may pick any free port (5173, 5174, ...).
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1):\d+$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error_response(
    status_code: int, detail: str, extra_headers: dict[str, str] | None = None
) -> JSONResponse:
    headers = dict(SECURITY_HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    return JSONResponse(status_code=status_code, content={"detail": detail}, headers=headers)


@app.middleware("http")
async def security_rate_limit_and_input_limits(request: Request, call_next):
    path = request.url.path
    rate_headers: dict[str, str] = {}
    if path.startswith("/api/"):
        if body_too_large(request.headers.get("content-length")):
            return _error_response(
                413,
                f"Request body too large; maximum is {max_request_body_bytes()} bytes.",
            )
        limiters = get_limiters()
        is_mutation = request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}
        limiter = limiters["mutation"] if is_mutation else limiters["general"]
        allowed, info = limiter.allow(
            client_key(
                request.headers, request.client.host if request.client else None
            )
        )
        rate_headers = {
            "X-RateLimit-Limit": str(limiter.max_requests),
            "X-RateLimit-Remaining": str(info.get("remaining", 0)),
        }
        if not allowed:
            retry_after = str(info.get("retry_after", 1))
            return _error_response(
                429,
                "Rate limit exceeded. Please retry later.",
                {**rate_headers, "Retry-After": retry_after},
            )

    response = await call_next(request)
    for key, value in SECURITY_HEADERS.items():
        response.headers[key] = value
    for key, value in rate_headers.items():
        response.headers[key] = value
    return response


def resolve_role(role: str | None, header_role: str | None = None) -> Role:
    candidate = (header_role or role or "seller").strip().lower()
    if candidate not in ("seller", "deal_desk"):
        raise HTTPException(
            status_code=400, detail="role must be 'seller' or 'deal_desk'"
        )
    return candidate  # type: ignore[return-value]


def _raise_lookup(exc: Exception) -> None:
    if isinstance(exc, (PermissionError, PublicModeError)):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    marker = last_nightly_reset()
    return HealthResponse(
        status="ok",
        mode=mode_label(),
        provider=settings.provider,
        model=settings.active_model,
        banner=BANNER,
        results_label=RESULTS_LABEL,
        synthetic=True,
        public_mode=public_mode(),
        max_request_body_bytes=max_request_body_bytes(),
        rate_limit={
            "max_requests": rate_limit_max_requests(),
            "mutation_max_requests": rate_limit_mutation_max_requests(),
            "window_seconds": rate_limit_window_seconds(),
        },
        nightly_reset={
            "schedule": nightly_reset_schedule(),
            "last_reset": marker.get("reset_at") if marker else None,
            "cron_secret_configured": bool(cron_secret()),
        },
    )


@app.get("/api/meta", response_model=MetaResponse)
def meta() -> MetaResponse:
    settings = get_settings()
    return MetaResponse(
        mode=mode_label(),
        provider=settings.provider,
        model=settings.active_model,
        roles=["seller", "deal_desk"],
        margin_floor=settings.margin_floor,
        vault_documents=len(load_vault()),
        version=VERSION,
        account=ACCOUNT_NAME,
        public_mode=public_mode(),
        banner=BANNER,
        results_label=RESULTS_LABEL,
        synthetic_note=SYNTHETIC_NOTE,
        hitl_confidence_threshold=HITL_CONFIDENCE_THRESHOLD,
        hitl_margin_impact_threshold_usd=HITL_MARGIN_IMPACT_THRESHOLD_USD,
    )


@app.get("/api/vault", response_model=VaultResponse)
def vault(
    role: str | None = Query(default=None),
    x_role: str | None = Header(default=None, alias="X-Role"),
) -> VaultResponse:
    resolved = resolve_role(role, x_role)
    all_docs = list(load_vault())
    docs = visible_documents(resolved)
    return VaultResponse(
        role=resolved,
        documents=[
            VaultDocInfo(
                doc_name=doc.doc_name,
                doc_id=doc.doc_id,
                title=doc.title,
                date=doc.date,
                access_level=doc.access_level,
                tokens=doc.tokens,
            )
            for doc in docs
        ],
        total_tokens=total_tokens(docs),
        hidden_documents=len(all_docs) - len(docs),
    )


@app.get("/api/findings", response_model=list[DealFinding])
def list_findings(
    role: str | None = Query(default=None),
    x_role: str | None = Header(default=None, alias="X-Role"),
) -> list[DealFinding]:
    return get_findings(resolve_role(role, x_role))


@app.post("/api/audit", response_model=AuditResponse)
def audit(
    request: AuditRequest,
    x_role: str | None = Header(default=None, alias="X-Role"),
) -> AuditResponse:
    role = resolve_role(request.role, x_role)
    try:
        return run_audit(role)
    except AuditorError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/eval", response_model=EvalResponse)
def evaluate() -> EvalResponse:
    try:
        return run_eval()
    except AuditorError as exc:
        raise HTTPException(status_code=502, detail=f"A/B eval failed: {exc}") from exc


@app.post("/api/findings/{finding_id}/decision", response_model=DecisionResponse)
def finding_decision(finding_id: str, request: DecisionRequest) -> DecisionResponse:
    try:
        return decide(finding_id, request.action, request.role)
    except (KeyError, PermissionError, PublicModeError) as exc:
        _raise_lookup(exc)
        raise  # pragma: no cover - _raise_lookup always raises


@app.post("/api/tickets", response_model=TicketResponse)
def raise_ticket(request: TicketRequest) -> TicketResponse:
    try:
        return create_ticket(request.finding_id, request.role, request.note)
    except (KeyError, PermissionError, PublicModeError) as exc:
        _raise_lookup(exc)
        raise  # pragma: no cover - _raise_lookup always raises


@app.get("/api/tickets", response_model=list[DealDeskTicket])
def get_tickets(
    role: str | None = Query(default=None),
    x_role: str | None = Header(default=None, alias="X-Role"),
) -> list[DealDeskTicket]:
    return list_tickets(resolve_role(role, x_role))


@app.post("/api/export-blueprint", response_model=BlueprintResponse)
def export(request: ExportRequest) -> BlueprintResponse:
    return export_blueprint(request.role, request.include_open)


@app.get("/api/clause-lookup", response_model=ClauseLookupResponse)
def lookup_clause(
    query: str = Query(min_length=1),
    role: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
    x_role: str | None = Header(default=None, alias="X-Role"),
) -> ClauseLookupResponse:
    return clause_lookup(resolve_role(role, x_role), query, limit)


@app.get("/api/tools", response_model=ToolCatalogResponse)
def tools() -> ToolCatalogResponse:
    return tool_catalog()


@app.get("/api/audit-log", response_model=AuditLogResponse)
def audit_log(limit: int = Query(default=100, ge=1, le=500)) -> AuditLogResponse:
    entries, source = effective_audit_log(limit)
    return AuditLogResponse(
        entries=entries,
        source=source,  # type: ignore[arg-type]
        public_mode=public_mode(),
        banner=BANNER,
        total_entries=len(entries),
    )


@app.api_route("/api/internal/nightly-reset", methods=["GET", "POST"])
def nightly_reset(request: Request) -> dict[str, Any]:
    try:
        result = run_nightly_reset(request.headers.get("authorization"))
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail="Unauthorized") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    reset_rate_limiters()
    return result


# ---------------------------------------------------------------------------
# Built React frontend (optional in dev; Vite proxies /api to this server)
# ---------------------------------------------------------------------------

DIST = frontend_dist()
PUBLIC_DIR = frontend_public_dir()

PUBLIC_FILES: dict[str, tuple[str, str]] = {
    "/robots.txt": ("robots.txt", "text/plain; charset=utf-8"),
    "/sitemap.xml": ("sitemap.xml", "application/xml; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
    "/og-image.png": ("og-image.png", "image/png"),
}


def _public_file(route: str) -> FileResponse:
    filename, media_type = PUBLIC_FILES[route]
    target = PUBLIC_DIR / filename
    if not target.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(
        target, media_type=media_type, headers={"Cache-Control": "public, max-age=3600"}
    )


@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    return _public_file("/robots.txt")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml():
    return _public_file("/sitemap.xml")


@app.get("/favicon.svg", include_in_schema=False)
def favicon_svg():
    return _public_file("/favicon.svg")


@app.get("/og-image.png", include_in_schema=False)
def og_image_png():
    return _public_file("/og-image.png")


def _frontend_base() -> Path | None:
    if (DIST / "index.html").exists():
        return DIST
    public = Path(__file__).resolve().parents[2] / "public"
    if (public / "index.html").exists():
        return public
    return None


@app.get("/", include_in_schema=False)
def root():
    base = _frontend_base()
    if base is not None:
        return FileResponse(base / "index.html")
    return JSONResponse(
        {
            "service": "Deal-to-Production Revenue & Scope Auditor",
            "version": VERSION,
            "banner": BANNER,
            "docs": "/docs",
            "health": "/api/health",
        }
    )


@app.get("/{full_path:path}", include_in_schema=False)
def frontend(full_path: str):
    if full_path.startswith("api"):
        raise HTTPException(status_code=404, detail="Not found")
    base = _frontend_base()
    if base is not None:
        if full_path:
            candidate = (base / full_path).resolve()
            try:
                candidate.relative_to(base.resolve())
            except ValueError:
                candidate = Path("/nonexistent")
            if candidate.is_file():
                return FileResponse(candidate)
        index = base / "index.html"
        if index.exists():
            return FileResponse(index)
    return HTMLResponse(
        f"<h1>Deal-to-Production Revenue &amp; Scope Auditor API is running</h1>"
        f"<p>{BANNER}</p>"
        "<p>The frontend has not been built yet. Run <code>make setup</code> then "
        "<code>make run</code>, or run the Vite dev server from <code>frontend/</code>.</p>",
        status_code=200,
    )


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
