import { useState, type ReactNode } from "react";
import type {
  Category,
  Citation,
  DealFinding,
  FindingStatus,
  Role,
  Severity,
} from "../api";
import { formatCurrency } from "../format";
import type { FindingFilter, FindingKpis as Kpis } from "../logic";

export type { FindingFilter };

interface FindingsPaneProps {
  findings: DealFinding[];
  counts: Record<FindingFilter, number>;
  kpis: Kpis;
  role: Role;
  filter: FindingFilter;
  hiddenCount: number;
  busyId: string | null;
  readOnly: boolean;
  onFilterChange: (filter: FindingFilter) => void;
  onDecision: (id: string, action: "approve" | "reject") => void;
  onTicket: (id: string) => void;
}

const severityStyles: Record<Severity, string> = {
  critical: "border-rose-500/40 bg-rose-500/10 text-rose-300",
  high: "border-orange-500/40 bg-orange-500/10 text-orange-300",
  medium: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  low: "border-slate-500/40 bg-slate-500/10 text-slate-300",
};

const categoryStyles: Record<Category, string> = {
  margin_leakage: "border-violet-500/40 bg-violet-500/10 text-violet-300",
  scope_creep: "border-sky-500/40 bg-sky-500/10 text-sky-300",
  delivery_risk: "border-orange-500/40 bg-orange-500/10 text-orange-300",
  compliance_gap: "border-pink-500/40 bg-pink-500/10 text-pink-300",
};

const categoryLabels: Record<Category, string> = {
  margin_leakage: "Margin leakage",
  scope_creep: "Scope creep",
  delivery_risk: "Delivery risk",
  compliance_gap: "Compliance gap",
};

const statusStyles: Record<FindingStatus, string> = {
  pending: "border-slate-600/50 bg-slate-800/60 text-slate-300",
  approved: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  rejected: "border-rose-500/40 bg-rose-500/10 text-rose-300",
  ticket_created: "border-amber-500/40 bg-amber-500/10 text-amber-300",
};

const statusLabels: Record<FindingStatus, string> = {
  pending: "Pending",
  approved: "Approved",
  rejected: "Rejected",
  ticket_created: "Ticket raised",
};

export default function FindingsPane({
  findings,
  counts,
  kpis,
  role,
  filter,
  hiddenCount,
  busyId,
  readOnly,
  onFilterChange,
  onDecision,
  onTicket,
}: FindingsPaneProps) {
  const tabs: { key: FindingFilter; label: string }[] = [
    { key: "all", label: "All visible" },
    { key: "summary", label: "Executive deal summary" },
    { key: "hitl", label: "HITL Deal Desk queue" },
  ];

  return (
    <section className="panel flex min-h-[640px] flex-col p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-teal-400">
            Deal findings
          </p>
          <h2 className="mt-1 text-lg font-semibold text-white">
            Executive risks &amp; HITL queue
          </h2>
        </div>
        <span className="chip border-slate-700 bg-slate-900 text-slate-400">
          {role === "seller" ? "Seller view" : "Deal Desk / Delivery Lead"}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-2.5 xl:grid-cols-4">
        <KpiCard
          label="Margin at risk"
          value={formatCurrency(kpis.marginAtRisk, true)}
          hint={formatCurrency(kpis.marginAtRisk)}
          accent="text-violet-300"
        />
        <KpiCard
          label="Delivery traps"
          value={String(kpis.deliveryTraps)}
          hint="scope · delivery · compliance"
          accent="text-sky-300"
        />
        <KpiCard
          label="HITL pending"
          value={String(kpis.hitlPending)}
          hint="confidence or $100K gate"
          accent="text-amber-300"
        />
        <KpiCard
          label="Approved"
          value={String(kpis.approved)}
          hint="ready for handoff"
          accent="text-emerald-300"
        />
      </div>

      {role === "seller" && hiddenCount > 0 && (
        <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-amber-500/25 bg-amber-500/[0.06] px-3 py-2.5">
          <span aria-hidden className="mt-0.5 text-amber-300">&#128274;</span>
          <div>
            <p className="text-xs font-semibold text-amber-200">
              {hiddenCount} deal-desk findings hidden by RBAC
            </p>
            <p className="mt-0.5 text-[11px] leading-relaxed text-amber-200/70">
              Margin-floor, legacy rate-card and goodwill-credit evidence is restricted to the
              Deal Desk / Delivery Lead role. Switch role to review the full account.
            </p>
          </div>
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-1.5">
        {tabs.map((tab) => {
          const active = filter === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => onFilterChange(tab.key)}
              className={`inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
                active
                  ? "border-teal-400/40 bg-teal-400/10 text-teal-200"
                  : "border-slate-800 bg-slate-900/60 text-slate-400 hover:border-slate-700 hover:text-slate-200"
              }`}
            >
              {tab.label}
              <span
                className={`rounded-md px-1.5 py-0.5 text-[10px] tabular-nums ${
                  active ? "bg-teal-400/15 text-teal-200" : "bg-slate-800 text-slate-400"
                }`}
              >
                {counts[tab.key]}
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-3 flex-1 space-y-3 overflow-y-auto pr-1">
        {findings.length === 0 && (
          <div className="flex h-full min-h-[220px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 text-center">
            <p className="text-sm font-medium text-slate-300">No findings in this view</p>
            <p className="mt-1 max-w-xs text-xs text-slate-500">
              Run a full account audit or switch the filter / role to see other findings.
            </p>
          </div>
        )}
        {findings.map((finding) => (
          <FindingCard
            key={finding.id}
            finding={finding}
            busy={busyId === finding.id}
            readOnly={readOnly}
            onDecision={onDecision}
            onTicket={onTicket}
          />
        ))}
      </div>

      <p className="mt-3 border-t border-slate-800 pt-3 text-[10px] leading-relaxed text-slate-500">
        Dollar impacts are produced by deterministic Python guardrails
        (<span className="font-mono text-slate-400">margin_guardrails.py</span>), never by the
        language model. HITL routing triggers at confidence &lt; 0.80 or impact &ge; $100,000.
      </p>
    </section>
  );
}

function KpiCard({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string;
  hint: string;
  accent: string;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2.5">
      <p className="text-[10px] font-medium uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-1 text-xl font-semibold tabular-nums ${accent}`}>{value}</p>
      <p className="mt-0.5 truncate text-[10px] text-slate-500" title={hint}>
        {hint}
      </p>
    </div>
  );
}

function FindingCard({
  finding,
  busy,
  readOnly,
  onDecision,
  onTicket,
}: {
  finding: DealFinding;
  busy: boolean;
  readOnly: boolean;
  onDecision: (id: string, action: "approve" | "reject") => void;
  onTicket: (id: string) => void;
}) {
  const isHitl = finding.route === "hitl_deal_desk";
  return (
    <article className="animate-fade-up rounded-xl border border-slate-800 bg-slate-950/40 p-3.5 transition hover:border-slate-700/80">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={`chip uppercase ${severityStyles[finding.severity]}`}>
          {finding.severity}
        </span>
        <span className={`chip ${categoryStyles[finding.category]}`}>
          {categoryLabels[finding.category]}
        </span>
        {isHitl && (
          <span className="chip border-amber-500/40 bg-amber-500/10 text-amber-300">
            HITL deal desk
          </span>
        )}
        {finding.access_level === "deal_desk" && (
          <span className="chip border-slate-600 bg-slate-800/80 text-slate-300">
            &#128274; Deal Desk only
          </span>
        )}
        <span className={`chip ml-auto ${statusStyles[finding.status]}`}>
          {statusLabels[finding.status]}
        </span>
      </div>

      <h3 className="mt-2.5 text-sm font-semibold leading-snug text-white">
        <span className="mr-1.5 font-mono text-[11px] font-normal text-slate-500">
          {finding.id}
        </span>
        {finding.title}
      </h3>
      <p className="mt-1 text-xs leading-relaxed text-slate-400">{finding.summary}</p>

      <div className="mt-3 flex flex-wrap items-center gap-2.5">
        <span className="inline-flex items-center gap-1 rounded-lg border border-violet-500/30 bg-violet-500/10 px-2 py-1 text-[11px] font-semibold tabular-nums text-violet-200">
          <span className="text-[10px] font-normal text-violet-300/70">impact</span>
          {formatCurrency(finding.estimated_margin_impact_usd)}
        </span>
        <ConfidenceMeter value={finding.confidence_score} />
      </div>

      <CitationChips citations={finding.citations} />

      <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-800/80 pt-3">
        {finding.status === "pending" && (
          <>
            <ActionButton
              tone="approve"
              disabled={busy || readOnly}
              onClick={() => onDecision(finding.id, "approve")}
            >
              {isHitl ? "Approve" : "Approve for handoff"}
            </ActionButton>
            <ActionButton
              tone="reject"
              disabled={busy || readOnly}
              onClick={() => onDecision(finding.id, "reject")}
            >
              Reject
            </ActionButton>
            {isHitl && (
              <ActionButton
                tone="ticket"
                disabled={busy || readOnly}
                onClick={() => onTicket(finding.id)}
              >
                Flag Deal Desk ticket
              </ActionButton>
            )}
            {readOnly && (
              <span className="text-[10px] text-amber-300/80">
                Public read-only demo: review actions are disabled.
              </span>
            )}
          </>
        )}
        {finding.status === "approved" && (
          <p className="text-[11px] text-emerald-300/90">
            Approved - included in the next Delivery Handoff Blueprint export.
          </p>
        )}
        {finding.status === "rejected" && (
          <p className="text-[11px] text-rose-300/90">
            Rejected - removed from the handoff blueprint.
          </p>
        )}
        {finding.status === "ticket_created" && (
          <p className="text-[11px] text-amber-300/90">
            Deal Desk ticket raised - tracked outside the blueprint until resolved.
          </p>
        )}
        {busy && (
          <span className="animate-pulse-soft text-[11px] text-slate-500">saving...</span>
        )}
      </div>
    </article>
  );
}

function ActionButton({
  tone,
  disabled,
  onClick,
  children,
}: {
  tone: "approve" | "reject" | "ticket";
  disabled: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  const styles: Record<"approve" | "reject" | "ticket", string> = {
    approve:
      "border-emerald-500/40 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20",
    reject: "border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20",
    ticket: "border-amber-500/40 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20",
  };
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${styles[tone]}`}
    >
      {children}
    </button>
  );
}

function ConfidenceMeter({ value }: { value: number }) {
  const percent = Math.round(value * 100);
  const color =
    value >= 0.8 ? "bg-emerald-400" : value >= 0.65 ? "bg-amber-400" : "bg-rose-400";
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="h-1.5 w-20 overflow-hidden rounded-full bg-slate-800">
        <span
          className={`block h-full rounded-full ${color}`}
          style={{ width: `${percent}%` }}
        />
      </span>
      <span className="text-[10px] tabular-nums text-slate-500">{percent}% conf.</span>
    </span>
  );
}

function CitationChips({ citations }: { citations: Citation[] }) {
  const [openKey, setOpenKey] = useState<string | null>(null);
  return (
    <div className="mt-2.5">
      <div className="flex flex-wrap gap-1.5">
        {citations.map((citation, index) => {
          const key = `${citation.doc_name}-${index}`;
          const active = openKey === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => setOpenKey(active ? null : key)}
              className={`inline-flex max-w-full items-center gap-1 rounded-md border px-1.5 py-1 text-left text-[10px] transition ${
                active
                  ? "border-teal-400/40 bg-teal-400/10 text-teal-200"
                  : "border-slate-700/80 bg-slate-900 text-slate-400 hover:border-slate-600 hover:text-slate-200"
              }`}
              title={citation.section}
            >
              <span className="font-mono">{citation.doc_name.replace(/\.md$/, "")}</span>
              <span className="hidden text-slate-600 sm:inline">·</span>
              <span className="hidden max-w-[140px] truncate text-slate-500 sm:inline">
                {citation.section}
              </span>
              <span aria-hidden className="text-slate-500">{active ? "▴" : "▾"}</span>
            </button>
          );
        })}
      </div>
      {citations.map((citation, index) => {
        const key = `${citation.doc_name}-${index}`;
        if (key !== openKey) return null;
        return (
          <blockquote
            key={key}
            className="mt-2 animate-fade-up rounded-lg border-l-2 border-teal-400/60 bg-slate-900/80 px-3 py-2"
          >
            <p className="text-[10px] font-medium uppercase tracking-wider text-teal-400/80">
              {citation.doc_name} · {citation.section}
            </p>
            <p className="mt-1 font-mono text-[11px] leading-relaxed text-slate-300">
              &ldquo;{citation.exact_quote}&rdquo;
            </p>
          </blockquote>
        );
      })}
    </div>
  );
}
