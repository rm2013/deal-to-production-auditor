import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  type AuditLogResponse,
  type DealDeskTicket,
  type DealFinding,
  type DeliveryBlueprint,
  type EvalResponse,
  type Meta,
  type Role,
  type TraceEvent,
} from "./api";
import AuditLog from "./components/AuditLog";
import FindingsPane, { type FindingFilter } from "./components/FindingsPane";
import EvalScorecard from "./components/EvalScorecard";
import TraceViewer from "./components/TraceViewer";
import {
  formatCurrency,
  formatCurrencyPrecise,
  formatMs,
  formatNumber,
  formatPercent,
} from "./format";
import {
  countByFilter,
  filterFindings,
  isBlueprintReady,
  isPublicMode,
  summarizeKpis,
} from "./logic";

type RightTab = "eval" | "trace" | "audit";

interface AuditStats {
  tokens: number;
  cachedTokens: number;
  cacheHitRate: number;
  costUsd: number;
  latencyMs: number;
}

const FALLBACK_BANNER = "SYNTHETIC DEMO - NOT REAL DATA";

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [role, setRole] = useState<Role>("seller");
  const [findings, setFindings] = useState<DealFinding[]>([]);
  const [hiddenCount, setHiddenCount] = useState(0);
  const [trace, setTrace] = useState<TraceEvent[]>([]);
  const [traceLabel, setTraceLabel] = useState("Account audit");
  const [auditStats, setAuditStats] = useState<AuditStats | null>(null);
  const [evalResult, setEvalResult] = useState<EvalResponse | null>(null);
  const [auditLog, setAuditLog] = useState<AuditLogResponse | null>(null);
  const [tickets, setTickets] = useState<DealDeskTicket[]>([]);
  const [filter, setFilter] = useState<FindingFilter>("all");
  const [rightTab, setRightTab] = useState<RightTab>("trace");
  const [auditing, setAuditing] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [loadingAuditLog, setLoadingAuditLog] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [blueprint, setBlueprint] = useState<DeliveryBlueprint | null>(null);
  const bootstrapped = useRef(false);

  const readOnly = isPublicMode(meta);

  const refreshAuditLog = useCallback(async (targetRole: Role) => {
    setLoadingAuditLog(true);
    try {
      const [log, visibleTickets] = await Promise.all([
        api.auditLog(100),
        api.tickets(targetRole),
      ]);
      setAuditLog(log);
      setTickets(visibleTickets);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingAuditLog(false);
    }
  }, []);

  const runAudit = useCallback(async (targetRole: Role) => {
    setAuditing(true);
    setError(null);
    try {
      const result = await api.audit(targetRole);
      setFindings(result.findings);
      setHiddenCount(result.hidden_findings_count);
      setTrace(result.trace);
      setTraceLabel(
        `Account audit · ${targetRole === "seller" ? "seller view" : "deal desk / delivery lead"}`,
      );
      setAuditStats({
        tokens: result.total_tokens,
        cachedTokens: result.cached_tokens,
        cacheHitRate: result.cache_hit_rate,
        costUsd: result.estimated_cost_usd,
        latencyMs: result.latency_ms,
      });
      setFilter("all");
      setRightTab("trace");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setAuditing(false);
    }
  }, []);

  useEffect(() => {
    if (bootstrapped.current) return;
    bootstrapped.current = true;
    void (async () => {
      try {
        setMeta(await api.meta());
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
      await runAudit("seller");
      await refreshAuditLog("seller");
    })();
  }, [refreshAuditLog, runAudit]);

  function switchRole(next: Role) {
    if (next === role) return;
    setRole(next);
    setNotice(
      next === "deal_desk"
        ? "Deal Desk view unlocked: restricted margin, rate-card and SLA findings are now visible."
        : "Seller view: deal-desk-only findings are now hidden by RBAC.",
    );
    void runAudit(next);
    void refreshAuditLog(next);
  }

  async function runEval() {
    setEvaluating(true);
    setError(null);
    try {
      const result = await api.evaluate();
      setEvalResult(result);
      setTrace(result.trace);
      setTraceLabel("A/B eval · golden dataset");
      setRightTab("eval");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setEvaluating(false);
    }
  }

  async function handleDecision(id: string, action: "approve" | "reject") {
    setBusyId(id);
    setError(null);
    try {
      const result = await api.decide(id, action, role);
      setFindings((prev) => prev.map((item) => (item.id === id ? result.finding : item)));
      setTrace((prev) => [...prev, result.trace_event]);
      setNotice(`${id} ${action === "approve" ? "approved for handoff" : "rejected"}.`);
      void refreshAuditLog(role);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyId(null);
    }
  }

  async function handleTicket(id: string) {
    setBusyId(id);
    setError(null);
    try {
      const result = await api.ticket(id, role, "Escalated from the HITL queue");
      setFindings((prev) => prev.map((item) => (item.id === id ? result.finding : item)));
      setTrace((prev) => [...prev, result.trace_event]);
      setNotice(`${result.ticket.id} raised for ${id}.`);
      void refreshAuditLog(role);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyId(null);
    }
  }

  async function exportBlueprint() {
    setExporting(true);
    setError(null);
    try {
      const result = await api.blueprint(role, true);
      setBlueprint(result.blueprint);
      setTrace((prev) => [...prev, result.trace_event]);
      if (!isBlueprintReady(result.blueprint)) {
        setNotice(
          "Blueprint exported as a draft - approve at least one finding for a handoff-ready package.",
        );
      }
      void refreshAuditLog(role);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }

  const counts = useMemo(() => countByFilter(findings), [findings]);

  const filtered = useMemo(() => filterFindings(findings, filter), [filter, findings]);

  const kpis = useMemo(() => summarizeKpis(findings), [findings]);

  const mode = meta?.mode ?? "DEMO / MOCK";
  const live = mode.includes("LIVE");
  const banner = meta?.banner ?? FALLBACK_BANNER;

  function downloadBlueprint(format: "md" | "json") {
    if (!blueprint) return;
    const content =
      format === "md" ? blueprint.markdown : JSON.stringify(blueprint.json_payload, null, 2);
    const mime = format === "md" ? "text/markdown" : "application/json";
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `delivery-handoff-blueprint.${format}`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="min-h-screen bg-slate-950">
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 bg-[radial-gradient(60%_45%_at_20%_0%,rgba(20,184,166,0.10),transparent),radial-gradient(45%_35%_at_85%_5%,rgba(139,92,246,0.08),transparent)]"
      />
      <div className="relative mx-auto max-w-[1600px] px-4 py-4 sm:px-6">
        <header className="panel px-4 py-3.5 sm:px-5">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-teal-400/30 bg-teal-400/10 shadow-glow">
                <span className="text-sm font-black tracking-tighter text-teal-300">D→P</span>
              </div>
              <div>
                <h1 className="text-balance text-base font-semibold leading-tight text-white sm:text-lg">
                  Deal-to-Production Revenue &amp; Scope Auditor
                </h1>
                <p className="text-[11px] text-slate-500">
                  FDE Manager · Sales ReInvention · full-account reconciliation with SubQ Savant
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 sm:ml-auto">
              <span
                className="chip border-amber-400/50 bg-amber-400/10 text-amber-200"
                aria-label="Synthetic demo notice"
              >
                {banner}
              </span>
              {readOnly && (
                <span className="chip border-sky-400/40 bg-sky-400/10 text-sky-200">
                  public read-only
                </span>
              )}
              <span
                className={`chip ${
                  live
                    ? "border-teal-400/40 bg-teal-400/10 text-teal-300"
                    : "border-amber-400/40 bg-amber-400/10 text-amber-300"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${live ? "bg-teal-400" : "bg-amber-400"}`}
                />
                {mode}
              </span>
              <span className="chip border-slate-700 bg-slate-900 text-slate-400">
                {meta?.vault_documents ?? 12} vault docs
              </span>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950/60 p-0.5">
              {(
                [
                  { key: "seller", label: "Seller view" },
                  { key: "deal_desk", label: "Deal Desk / Delivery Lead" },
                ] as { key: Role; label: string }[]
              ).map((option) => (
                <button
                  key={option.key}
                  type="button"
                  onClick={() => switchRole(option.key)}
                  className={`rounded-md px-2.5 py-1.5 text-[11px] font-medium transition ${
                    role === option.key
                      ? "bg-slate-800 text-white shadow-sm"
                      : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  {option.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-1.5 sm:ml-auto">
              <button
                type="button"
                onClick={() => void runAudit(role)}
                disabled={auditing}
                className="inline-flex items-center gap-1.5 rounded-lg bg-teal-400 px-3 py-1.5 text-[11px] font-semibold text-slate-950 transition hover:bg-teal-300 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {auditing ? "Auditing..." : "Run Full Account Audit"}
              </button>
              <button
                type="button"
                onClick={() => void runEval()}
                disabled={evaluating}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-[11px] font-medium text-slate-300 transition hover:border-slate-600 hover:text-white disabled:opacity-50"
              >
                {evaluating ? "Running eval..." : "Run A/B Eval vs RAG"}
              </button>
              <button
                type="button"
                onClick={() => void exportBlueprint()}
                disabled={exporting}
                className="rounded-lg border border-violet-500/30 bg-violet-500/10 px-3 py-1.5 text-[11px] font-medium text-violet-200 transition hover:bg-violet-500/20 disabled:opacity-50"
              >
                {exporting ? "Exporting..." : "Export Delivery Blueprint"}
              </button>
            </div>
          </div>

          {auditStats && (
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-800/80 pt-2.5 text-[10px] text-slate-500">
              <span>
                Context <span className="font-mono text-slate-400">{formatNumber(auditStats.tokens)}</span> tokens
              </span>
              <span>
                Cache <span className="font-mono text-teal-300">{formatPercent(auditStats.cacheHitRate)}</span>{" "}
                ({formatNumber(auditStats.cachedTokens)} cached)
              </span>
              <span>
                Cost <span className="font-mono text-slate-300">{formatCurrencyPrecise(auditStats.costUsd)}</span>
              </span>
              <span>
                Latency <span className="font-mono text-slate-400">{formatMs(auditStats.latencyMs)}</span>
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                {meta?.provider ?? "mock"} · {meta?.model ?? "deterministic"}
              </span>
            </div>
          )}
        </header>

        {(error || notice) && (
          <div className="mt-3 space-y-2">
            {error && (
              <div className="flex items-start justify-between gap-3 rounded-xl border border-rose-500/30 bg-rose-500/[0.07] px-3 py-2 text-xs text-rose-200">
                <span>
                  <span className="font-semibold">Request failed:</span> {error}
                </span>
                <button type="button" onClick={() => setError(null)} className="text-rose-300/70 hover:text-rose-200">
                  dismiss
                </button>
              </div>
            )}
            {notice && (
              <div className="flex items-start justify-between gap-3 rounded-xl border border-teal-500/30 bg-teal-500/[0.06] px-3 py-2 text-xs text-teal-200">
                <span>{notice}</span>
                <button type="button" onClick={() => setNotice(null)} className="text-teal-300/70 hover:text-teal-200">
                  dismiss
                </button>
              </div>
            )}
          </div>
        )}

        <main className="mt-3 grid items-start gap-3 xl:grid-cols-2">
          <FindingsPane
            findings={filtered}
            counts={counts}
            kpis={kpis}
            role={role}
            filter={filter}
            hiddenCount={hiddenCount}
            busyId={busyId}
            readOnly={readOnly}
            onFilterChange={setFilter}
            onDecision={handleDecision}
            onTicket={handleTicket}
          />

          <div className="flex flex-col gap-3">
            <div className="inline-flex w-fit rounded-lg border border-slate-800 bg-slate-900/60 p-0.5">
              {(
                [
                  { key: "eval", label: "Eval scorecard" },
                  { key: "trace", label: "Trace viewer" },
                  { key: "audit", label: "Audit log" },
                ] as { key: RightTab; label: string }[]
              ).map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => {
                    setRightTab(tab.key);
                    if (tab.key === "audit") void refreshAuditLog(role);
                  }}
                  className={`rounded-md px-3 py-1.5 text-[11px] font-medium transition ${
                    rightTab === tab.key
                      ? "bg-slate-800 text-white shadow-sm"
                      : "text-slate-500 hover:text-slate-300"
                  }`}
                >
                  {tab.label}
                  {tab.key === "eval" && evalResult && (
                    <span className="ml-1.5 rounded bg-teal-400/15 px-1 py-0.5 text-[9px] text-teal-300">
                      ready
                    </span>
                  )}
                  {tab.key === "audit" && auditLog && (
                    <span className="ml-1.5 rounded bg-slate-700 px-1 py-0.5 text-[9px] text-slate-300">
                      {auditLog.total_entries}
                    </span>
                  )}
                </button>
              ))}
            </div>

            {rightTab === "eval" ? (
              <EvalScorecard result={evalResult} onRun={() => void runEval()} loading={evaluating} />
            ) : rightTab === "audit" ? (
              <AuditLog
                log={auditLog}
                tickets={tickets}
                onRefresh={() => void refreshAuditLog(role)}
                loading={loadingAuditLog}
              />
            ) : (
              <TraceViewer events={trace} label={traceLabel} />
            )}
          </div>
        </main>

        <footer className="mt-4 flex flex-wrap items-center justify-between gap-2 px-1 pb-2 text-[10px] text-slate-600">
          <span>
            <strong className="text-amber-300/80">{banner}.</strong> SubQ Savant full-account
            context · deterministic Python margin guardrails · RBAC · HITL routing · golden-dataset
            A/B eval. All documents, companies and figures are fictional and generated by
            scripts/seed_data.py.
          </span>
          <span className="font-mono">v{meta?.version ?? "1.0.0"} · MGL expansion RFP 2026</span>
        </footer>
      </div>

      {blueprint && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-3 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label="Delivery Handoff Blueprint"
        >
          <div className="panel flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden">
            <div className="flex flex-wrap items-center gap-2 border-b border-slate-800 px-4 py-3">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-violet-300">
                  Pre-sales → production
                </p>
                <h3 className="text-sm font-semibold text-white">Delivery Handoff Blueprint</h3>
              </div>
              <span
                className={`chip ${
                  blueprint.ready_for_handoff
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    : "border-amber-500/40 bg-amber-500/10 text-amber-300"
                }`}
              >
                {blueprint.ready_for_handoff ? "handoff ready" : "draft - approve findings"}
              </span>
              <button
                type="button"
                onClick={() => setBlueprint(null)}
                className="ml-auto rounded-lg border border-slate-700 px-2 py-1 text-[11px] text-slate-400 transition hover:text-white"
              >
                close
              </button>
            </div>
            <div className="grid min-h-0 flex-1 overflow-hidden md:grid-cols-[1.5fr_1fr]">
              <pre className="max-h-[calc(92vh_-_8rem)] overflow-auto whitespace-pre-wrap border-b border-slate-800 p-4 font-mono text-[10.5px] leading-relaxed text-slate-300 md:border-b-0 md:border-r">
                {blueprint.markdown}
              </pre>
              <div className="max-h-[calc(92vh_-_8rem)] overflow-auto p-4">
                <h4 className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Handoff summary
                </h4>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <SummaryStat label="Approved" value={String(blueprint.approved_findings.length)} />
                  <SummaryStat label="Open risks" value={String(blueprint.open_findings.length)} />
                  <SummaryStat label="Tickets" value={String(blueprint.tickets.length)} />
                  <SummaryStat
                    label="Approved margin"
                    value={formatCurrency(
                      blueprint.approved_findings.reduce(
                        (sum, item) => sum + (item.estimated_margin_impact_usd ?? 0),
                        0,
                      ),
                      true,
                    )}
                  />
                </div>
                <p className="mt-3 text-[10px] leading-relaxed text-slate-500">
                  The blueprint carries approved findings, verbatim citations, deterministic
                  margin impacts, open risks and an ownership-transfer table into delivery.
                </p>
                <div className="mt-4 flex flex-col gap-2">
                  <button
                    type="button"
                    onClick={() => downloadBlueprint("md")}
                    className="rounded-lg bg-violet-500 px-3 py-2 text-[11px] font-semibold text-white transition hover:bg-violet-400"
                  >
                    Download Markdown
                  </button>
                  <button
                    type="button"
                    onClick={() => downloadBlueprint("json")}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-[11px] font-medium text-slate-300 transition hover:border-slate-600 hover:text-white"
                  >
                    Download JSON
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function SummaryStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/50 px-2.5 py-2">
      <p className="text-[9px] uppercase tracking-wider text-slate-500">{label}</p>
      <p className="mt-0.5 text-sm font-semibold tabular-nums text-slate-200">{value}</p>
    </div>
  );
}
