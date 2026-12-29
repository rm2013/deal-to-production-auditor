"""Strict Pydantic data contracts shared by the API, agents, and eval harness."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["seller", "deal_desk"]
Category = Literal["margin_leakage", "scope_creep", "delivery_risk", "compliance_gap"]
Severity = Literal["critical", "high", "medium", "low"]
Route = Literal["deal_summary", "hitl_deal_desk"]
FindingStatus = Literal["pending", "approved", "rejected", "ticket_created"]


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_name: str
    section: str
    exact_quote: str


class DealFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    category: Category
    severity: Severity
    summary: str
    estimated_margin_impact_usd: float | None = None
    confidence_score: float = Field(ge=0.0, le=1.0)
    access_level: Role
    route: Route
    citations: list[Citation]
    status: FindingStatus = "pending"


class EvalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: Literal["subq_full_context", "chunked_rag_baseline"]
    recall: float
    precision: float
    citation_grounding: float
    margin_impact_accuracy: float
    latency_ms: int
    total_tokens: int
    cache_hit_rate: float
    cost_usd: float
    true_positives: int
    false_positives: int
    false_negatives: int
    caught_ids: list[str]
    missed_ids: list[str]
    notes: str


class TraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    timestamp: str
    stage: str
    tool: str
    status: Literal["ok", "warn", "error", "skipped"]
    duration_ms: int
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict)


class DealDeskTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    finding_id: str
    title: str
    severity: Severity
    status: Literal["open", "in_review", "closed"] = "open"
    created_at: str
    created_by_role: Role
    note: str = ""
    margin_impact_usd: float | None = None


class DeliveryBlueprint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account: str
    generated_at: str
    role: Role
    mode: str
    ready_for_handoff: bool
    approved_findings: list[DealFinding]
    open_findings: list[DealFinding]
    tickets: list[DealDeskTicket]
    markdown: str
    json_payload: dict[str, Any]


class AuditRequest(BaseModel):
    role: Role = "seller"


class DecisionRequest(BaseModel):
    action: Literal["approve", "reject"]
    role: Role


class TicketRequest(BaseModel):
    finding_id: str
    role: Role
    note: str = ""


class ExportRequest(BaseModel):
    role: Role
    include_open: bool = True


class AuditResponse(BaseModel):
    role: Role
    mode: str
    provider: str
    model: str
    findings: list[DealFinding]
    hidden_findings_count: int
    trace: list[TraceEvent]
    total_tokens: int
    cached_tokens: int
    cache_hit_rate: float
    estimated_cost_usd: float
    latency_ms: int
    generated_at: str


class EvalResponse(BaseModel):
    subq: EvalResult
    rag: EvalResult
    traps_total: int
    decoys_total: int
    generated_at: str
    notes: str
    trace: list[TraceEvent]


class MetaResponse(BaseModel):
    mode: str
    provider: str
    model: str
    roles: list[str]
    margin_floor: float
    vault_documents: int
    version: str
    account: str = ""
    public_mode: bool = False
    banner: str = ""
    results_label: str = ""
    synthetic_note: str = ""
    hitl_confidence_threshold: float = 0.80
    hitl_margin_impact_threshold_usd: float = 100_000.0


class VaultDocInfo(BaseModel):
    doc_name: str
    doc_id: str
    title: str
    date: str
    access_level: Role
    tokens: int


class VaultResponse(BaseModel):
    role: Role
    documents: list[VaultDocInfo]
    total_tokens: int
    hidden_documents: int


class DecisionResponse(BaseModel):
    finding: DealFinding
    trace_event: TraceEvent


class TicketResponse(BaseModel):
    ticket: DealDeskTicket
    finding: DealFinding
    trace_event: TraceEvent


class BlueprintResponse(BaseModel):
    blueprint: DeliveryBlueprint
    trace_event: TraceEvent


class HealthResponse(BaseModel):
    status: Literal["ok"]
    mode: str
    provider: str
    model: str
    banner: str = ""
    results_label: str = ""
    synthetic: bool = True
    public_mode: bool = False
    max_request_body_bytes: int = 65536
    rate_limit: dict[str, Any] = Field(default_factory=dict)
    nightly_reset: dict[str, Any] = Field(default_factory=dict)


class AuditLogResponse(BaseModel):
    entries: list[dict[str, Any]]
    source: Literal["runtime", "seed", "empty"]
    public_mode: bool
    banner: str
    total_entries: int


class ClauseMatch(BaseModel):
    doc_name: str
    access_level: Role
    line_number: int
    text: str


class ClauseLookupResponse(BaseModel):
    query: str
    role: Role
    matches: list[ClauseMatch]
    searched_documents: int


class ToolParameter(BaseModel):
    name: str
    type: str
    description: str
    required: bool = False


class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: list[ToolParameter]


class ToolCatalogResponse(BaseModel):
    tools: list[ToolDefinition]
