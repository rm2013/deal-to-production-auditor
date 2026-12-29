import type { AuditLogEntry, AuditLogResponse, DealDeskTicket } from "../api";
import { formatCurrency } from "../format";
import { auditLogSourceLabel } from "../logic";

interface AuditLogProps {
  log: AuditLogResponse | null;
  tickets: DealDeskTicket[];
  onRefresh: () => void;
  loading: boolean;
}

const eventStyles: Record<string, string> = {
  seed_baseline: "border-violet-500/40 bg-violet-500/10 text-violet-300",
  finding_routed: "border-sky-500/40 bg-sky-500/10 text-sky-300",
  audit_run: "border-teal-500/40 bg-teal-500/10 text-teal-300",
  decision: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  ticket: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  blueprint_export: "border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-300",
};

function eventStyle(eventType: string): string {
  return eventStyles[eventType] ?? "border-slate-700 bg-slate-900 text-slate-400";
}

function eventLabel(eventType: string): string {
  return eventType.replace(/_/g, " ");
}

export default function AuditLog({ log, tickets, onRefresh, loading }: AuditLogProps) {
  const entries: AuditLogEntry[] = log ? [...log.entries].reverse() : [];
  return (
    <section className="panel p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-teal-400">
            Accountability
          </p>
          <h2 className="mt-1 text-lg font-semibold text-white">Audit log &amp; tickets</h2>
          <p className="mt-1 text-xs text-slate-500">
            Append-only JSONL trail of audits, HITL decisions, tickets and exports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="chip border-slate-700 bg-slate-900 text-slate-400">
            {auditLogSourceLabel(log?.source ?? "empty")}
          </span>
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition hover:border-slate-600 hover:text-white disabled:opacity-50"
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </div>

      {log?.public_mode && (
        <div className="mt-3 rounded-xl border border-amber-500/25 bg-amber-500/[0.06] px-3 py-2 text-[11px] leading-relaxed text-amber-200/90">
          Public read-only demo: visitor review actions are disabled and do not change shared
          state. The committed seeded baseline is shown when the runtime log is empty.
        </div>
      )}

      <div className="mt-4 space-y-2.5">
        {entries.length === 0 && (
          <div className="flex min-h-[160px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 px-6 text-center">
            <p className="text-sm font-medium text-slate-300">No audit events yet</p>
            <p className="mt-1 max-w-sm text-xs text-slate-500">
              Run an account audit or use the review actions to append events to the log.
            </p>
          </div>
        )}
        {entries.map((entry, index) => {
          const eventType = String(entry.event_type ?? "event");
          const timestamp = String(entry.timestamp ?? "");
          return (
            <article
              key={`${eventType}-${timestamp}-${index}`}
              className="rounded-xl border border-slate-800 bg-slate-950/40 px-3 py-2.5"
            >
              <div className="flex flex-wrap items-center gap-1.5">
                <span className={`chip uppercase ${eventStyle(eventType)}`}>
                  {eventLabel(eventType)}
                </span>
                {entry.role && (
                  <span className="chip border-slate-700 bg-slate-900 text-slate-400">
                    role: {String(entry.role)}
                  </span>
                )}
                {entry.finding_id && (
                  <span className="chip border-slate-700 bg-slate-900 font-mono text-slate-300">
                    {String(entry.finding_id)}
                  </span>
                )}
                {entry.ticket_id && (
                  <span className="chip border-amber-500/30 bg-amber-500/10 font-mono text-amber-200">
                    {String(entry.ticket_id)}
                  </span>
                )}
                <span className="ml-auto font-mono text-[10px] tabular-nums text-slate-500">
                  {timestamp}
                </span>
              </div>
              {entry.summary && (
                <p className="mt-1.5 text-[11px] leading-relaxed text-slate-300">
                  {String(entry.summary)}
                </p>
              )}
              {entry.details && Object.keys(entry.details).length > 0 && (
                <details className="group mt-1.5">
                  <summary className="inline-flex items-center gap-1 text-[10px] font-medium text-slate-500 transition hover:text-slate-300">
                    <span className="transition group-open:rotate-90">&#9656;</span>
                    Details
                  </summary>
                  <pre className="mt-1.5 max-h-56 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-2.5 font-mono text-[10px] leading-relaxed text-slate-400">
                    {JSON.stringify(entry.details, null, 2)}
                  </pre>
                </details>
              )}
            </article>
          );
        })}
      </div>

      <div className="mt-5 border-t border-slate-800 pt-3">
        <div className="flex items-center justify-between">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Deal Desk tickets
          </h3>
          <span className="font-mono text-[10px] text-slate-500">{tickets.length} visible</span>
        </div>
        {tickets.length === 0 ? (
          <p className="mt-2 text-[11px] text-slate-500">
            No tickets raised for the current role.
          </p>
        ) : (
          <ul className="mt-2 space-y-1.5">
            {tickets.map((ticket) => (
              <li
                key={ticket.id}
                className="flex flex-wrap items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950/40 px-2.5 py-1.5 text-[11px] text-slate-300"
              >
                <span className="font-mono text-amber-300">{ticket.id}</span>
                <span className="font-mono text-slate-500">{ticket.finding_id}</span>
                <span className="truncate">{ticket.title}</span>
                <span className="ml-auto font-mono text-slate-400">
                  {formatCurrency(ticket.margin_impact_usd)}
                </span>
                <span className="chip border-slate-700 bg-slate-900 text-slate-400">
                  {ticket.status}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <p className="mt-3 border-t border-slate-800 pt-3 text-[10px] leading-relaxed text-slate-500">
        {log?.banner ?? "SYNTHETIC DEMO - NOT REAL DATA"}. Runtime events are written to
        <span className="font-mono text-slate-400"> backend/data/runtime/</span> locally or to
        ephemeral <span className="font-mono text-slate-400">/tmp</span> on serverless
        deployments. Public read-only deployments show the committed seeded baseline.
      </p>
    </section>
  );
}
