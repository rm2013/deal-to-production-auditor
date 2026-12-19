"""FastAPI server for the Deal-to-Production Revenue & Scope Auditor."""

from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .agents.mcp_tools import clause_lookup, tool_catalog
from .agents.orchestrator import (
    create_ticket,
    decide,
    export_blueprint,
    get_findings,
    run_audit,
)
from .agents.subq_auditor import AuditorError
from .config import get_settings, mode_label
from .corpus_loader import load_vault, total_tokens, visible_documents
from .evals.eval_runner import run_eval
from .models import (
    AuditRequest,
    AuditResponse,
    BlueprintResponse,
    ClauseLookupResponse,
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

VERSION = "1.0.0"

app = FastAPI(
    title="Deal-to-Production Revenue & Scope Auditor",
    description=(
        "SubQ full-account audit, deterministic margin guardrails, RBAC, HITL routing "
        "and a chunked-RAG A/B eval harness."
    ),
    version=VERSION,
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


def resolve_role(role: str | None, header_role: str | None = None) -> Role:
    candidate = (header_role or role or "seller").strip().lower()
    if candidate not in ("seller", "deal_desk"):
        raise HTTPException(
            status_code=400, detail="role must be 'seller' or 'deal_desk'"
        )
    return candidate  # type: ignore[return-value]


def _raise_lookup(exc: Exception) -> None:
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "Deal-to-Production Revenue & Scope Auditor",
        "version": VERSION,
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        mode=mode_label(),
        provider=settings.provider,
        model=settings.active_model,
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
    except (KeyError, PermissionError) as exc:
        _raise_lookup(exc)
        raise  # pragma: no cover - _raise_lookup always raises


@app.post("/api/tickets", response_model=TicketResponse)
def raise_ticket(request: TicketRequest) -> TicketResponse:
    try:
        return create_ticket(request.finding_id, request.role, request.note)
    except (KeyError, PermissionError) as exc:
        _raise_lookup(exc)
        raise  # pragma: no cover - _raise_lookup always raises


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


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
