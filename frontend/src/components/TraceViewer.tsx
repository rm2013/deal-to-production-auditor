import type { TraceEvent } from "../api";
import { formatMs } from "../format";

interface TraceViewerProps {
  events: TraceEvent[];
  label: string;
}

const statusStyles: Record<TraceEvent["status"], string> = {
  ok: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  warn: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  error: "border-rose-500/40 bg-rose-500/10 text-rose-300",
  skipped: "border-slate-600 bg-slate-800 text-slate-400",
};

const dotStyles: Record<TraceEvent["status"], string> = {
  ok: "bg-emerald-400",
  warn: "bg-amber-400",
  error: "bg-rose-400",
  skipped: "bg-slate-500",
};

export default function TraceViewer({ events, label }: TraceViewerProps) {
  const totalMs = events.reduce((sum, event) => sum + event.duration_ms, 0);
  const simulated = events.some((event) => event.payload?.simulated === true);

  return (
    <section className="panel p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-teal-400">
            Observability
          </p>
          <h2 className="mt-1 text-lg font-semibold text-white">Trace viewer</h2>
          <p className="mt-1 text-xs text-slate-500">
            {label} · {events.length} events · {formatMs(totalMs)} total
          </p>
        </div>
        <span className="chip border-slate-700 bg-slate-900 text-slate-400">
          MCP / tool calls
        </span>
      </div>

      {events.length === 0 ? (
        <div className="mt-5 flex min-h-[320px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 px-6 text-center">
          <p className="text-sm font-medium text-slate-200">No trace yet</p>
          <p className="mt-1 max-w-sm text-xs text-slate-500">
            Run an account audit or the A/B eval to populate the orchestrator, guardrail and
            HITL trace.
          </p>
        </div>
      ) : (
        <ol className="mt-4 space-y-2.5">
          {events.map((event, index) => (
            <li key={event.id} className="relative pl-6">
              <span className="absolute left-[7px] top-0 h-full w-px bg-slate-800" />
              <span
                className={`absolute left-[3px] top-2.5 h-2.5 w-2.5 rounded-full ring-4 ring-slate-900 ${dotStyles[event.status]}`}
              />
              <div className="rounded-xl border border-slate-800 bg-slate-950/40 px-3 py-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono text-[10px] text-slate-600">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span className="text-xs font-semibold text-slate-200">{event.stage}</span>
                  <span className="chip border-slate-700 bg-slate-900 font-mono text-slate-400">
                    {event.tool}
                  </span>
                  <span className={`chip ${statusStyles[event.status]}`}>{event.status}</span>
                  <span className="ml-auto font-mono text-[10px] tabular-nums text-slate-500">
                    {formatMs(event.duration_ms)}
                  </span>
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                  {event.summary}
                </p>
                <details className="group mt-1.5">
                  <summary className="inline-flex items-center gap-1 text-[10px] font-medium text-slate-500 transition hover:text-slate-300">
                    <span className="transition group-open:rotate-90">&#9656;</span>
                    JSON payload
                    <span className="font-mono text-slate-600">{event.id}</span>
                  </summary>
                  <pre className="mt-1.5 max-h-56 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-2.5 font-mono text-[10px] leading-relaxed text-slate-400">
                    {JSON.stringify(event.payload, null, 2)}
                  </pre>
                </details>
              </div>
            </li>
          ))}
        </ol>
      )}

      <p className="mt-3 border-t border-slate-800 pt-3 text-[10px] text-slate-500">
        Chronological orchestrator log with tool name, status, duration and payload preview.
        {simulated && " Durations, cache hits and costs are simulated in MOCK_MODE."}
      </p>
    </section>
  );
}
