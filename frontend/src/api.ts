export type Role = "seller" | "deal_desk";
export type Category = "margin_leakage" | "scope_creep" | "delivery_risk" | "compliance_gap";
export type Severity = "critical" | "high" | "medium" | "low";
export type Route = "deal_summary" | "hitl_deal_desk";
export type FindingStatus = "pending" | "approved" | "rejected" | "ticket_created";

export interface Citation {
  doc_name: string;
  section: string;
  exact_quote: string;
}

export interface DealFinding {
  id: string;
  title: string;
  category: Category;
  severity: Severity;
  summary: string;
  estimated_margin_impact_usd: number | null;
  confidence_score: number;
  access_level: Role;
  route: Route;
  citations: Citation[];
  status: FindingStatus;
}

export interface TraceEvent {
  id: string;
  timestamp: string;
  stage: string;
  tool: string;
  status: "ok" | "warn" | "error" | "skipped";
  duration_ms: number;
  summary: string;
  payload: Record<string, unknown>;
}

export interface AuditResponse {
  role: Role;
  mode: string;
  provider: string;
  model: string;
  findings: DealFinding[];
  hidden_findings_count: number;
  trace: TraceEvent[];
  total_tokens: number;
  cached_tokens: number;
  cache_hit_rate: number;
  estimated_cost_usd: number;
  latency_ms: number;
  generated_at: string;
}

export interface EvalResult {
  system: "subq_full_context" | "chunked_rag_baseline";
  recall: number;
  precision: number;
  citation_grounding: number;
  margin_impact_accuracy: number;
  latency_ms: number;
  total_tokens: number;
  cache_hit_rate: number;
  cost_usd: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  caught_ids: string[];
  missed_ids: string[];
  notes: string;
}

export interface EvalResponse {
  subq: EvalResult;
  rag: EvalResult;
  traps_total: number;
  decoys_total: number;
  generated_at: string;
  notes: string;
  trace: TraceEvent[];
}

export interface Meta {
  mode: string;
  provider: string;
  model: string;
  roles: string[];
  margin_floor: number;
  vault_documents: number;
  version: string;
  account: string;
  public_mode: boolean;
  banner: string;
  results_label: string;
  synthetic_note: string;
  hitl_confidence_threshold: number;
  hitl_margin_impact_threshold_usd: number;
}

export interface AuditLogEntry {
  event_type: string;
  timestamp: string;
  role?: string;
  finding_id?: string;
  ticket_id?: string;
  summary?: string;
  details?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface AuditLogResponse {
  entries: AuditLogEntry[];
  source: "runtime" | "seed" | "empty";
  public_mode: boolean;
  banner: string;
  total_entries: number;
}

export interface DealDeskTicket {
  id: string;
  finding_id: string;
  title: string;
  severity: Severity;
  status: "open" | "in_review" | "closed";
  created_at: string;
  created_by_role: Role;
  note: string;
  margin_impact_usd: number | null;
}

export interface DeliveryBlueprint {
  account: string;
  generated_at: string;
  role: Role;
  mode: string;
  ready_for_handoff: boolean;
  approved_findings: DealFinding[];
  open_findings: DealFinding[];
  tickets: DealDeskTicket[];
  markdown: string;
  json_payload: Record<string, unknown>;
}

export interface DecisionResponse {
  finding: DealFinding;
  trace_event: TraceEvent;
}

export interface TicketResponse {
  ticket: DealDeskTicket;
  finding: DealFinding;
  trace_event: TraceEvent;
}

export interface BlueprintResponse {
  blueprint: DeliveryBlueprint;
  trace_event: TraceEvent;
}

// Same-origin by default: FastAPI serves the built frontend and the Vite dev
// server proxies /api to http://127.0.0.1:8000 (see vite.config.ts).
// Set VITE_API_BASE only when the API lives on another origin.
export const API_BASE = (
  (import.meta.env.VITE_API_BASE as string | undefined) ?? ""
).replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
      ...init,
    });
  } catch (error) {
    throw new Error(
      `Cannot reach the API at ${API_BASE || "this origin"}. Is the FastAPI backend running? (${
        error instanceof Error ? error.message : String(error)
      })`,
    );
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      detail = body.detail ?? detail;
    } catch {
      // keep the status text
    }
    throw new Error(`${response.status} ${detail}`);
  }
  return (await response.json()) as T;
}

export const api = {
  meta: () => request<Meta>("/api/meta"),
  audit: (role: Role) =>
    request<AuditResponse>("/api/audit", {
      method: "POST",
      body: JSON.stringify({ role }),
    }),
  evaluate: () => request<EvalResponse>("/api/eval", { method: "POST" }),
  decide: (findingId: string, action: "approve" | "reject", role: Role) =>
    request<DecisionResponse>(`/api/findings/${encodeURIComponent(findingId)}/decision`, {
      method: "POST",
      body: JSON.stringify({ action, role }),
    }),
  ticket: (findingId: string, role: Role, note: string) =>
    request<TicketResponse>("/api/tickets", {
      method: "POST",
      body: JSON.stringify({ finding_id: findingId, role, note }),
    }),
  tickets: (role: Role) => request<DealDeskTicket[]>(`/api/tickets?role=${encodeURIComponent(role)}`),
  auditLog: (limit = 100) => request<AuditLogResponse>(`/api/audit-log?limit=${limit}`),
  blueprint: (role: Role, includeOpen = true) =>
    request<BlueprintResponse>("/api/export-blueprint", {
      method: "POST",
      body: JSON.stringify({ role, include_open: includeOpen }),
    }),
};
