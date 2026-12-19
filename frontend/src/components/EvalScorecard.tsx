import type { EvalResponse, EvalResult } from "../api";
import {
  formatCurrencyPrecise,
  formatMs,
  formatNumber,
  formatPercent,
} from "../format";

interface EvalScorecardProps {
  result: EvalResponse | null;
  onRun: () => void;
  loading: boolean;
}

type MetricKey =
  | "recall"
  | "precision"
  | "citation_grounding"
  | "margin_impact_accuracy"
  | "latency_ms"
  | "total_tokens"
  | "cache_hit_rate"
  | "cost_usd";

interface Metric {
  key: MetricKey;
  label: string;
  hint: string;
  higherBetter: boolean;
  format: (value: number) => string;
}

const metrics: Metric[] = [
  {
    key: "recall",
    label: "Recall",
    hint: "Golden traps caught / 10",
    higherBetter: true,
    format: (v) => formatPercent(v),
  },
  {
    key: "precision",
    label: "Precision",
    hint: "True positives / all returned",
    higherBetter: true,
    format: (v) => formatPercent(v),
  },
  {
    key: "citation_grounding",
    label: "Citation grounding",
    hint: "Evidence-chain coverage with verbatim quotes",
    higherBetter: true,
    format: (v) => formatPercent(v),
  },
  {
    key: "margin_impact_accuracy",
    label: "Margin impact accuracy",
    hint: "Within ±10% of deterministic golden value",
    higherBetter: true,
    format: (v) => formatPercent(v),
  },
  {
    key: "latency_ms",
    label: "Latency",
    hint: "End-to-end audit time",
    higherBetter: false,
    format: (v) => formatMs(v),
  },
  {
    key: "total_tokens",
    label: "Total tokens",
    hint: "Prompt + output",
    higherBetter: false,
    format: (v) => formatNumber(v),
  },
  {
    key: "cache_hit_rate",
    label: "Cache hit rate",
    hint: "Cached input / prompt tokens",
    higherBetter: true,
    format: (v) => formatPercent(v),
  },
  {
    key: "cost_usd",
    label: "Cost per audit",
    hint: "At configured SubQ token rates",
    higherBetter: false,
    format: (v) => formatCurrencyPrecise(v),
  },
];

const qualityMetrics: MetricKey[] = [
  "recall",
  "precision",
  "citation_grounding",
  "margin_impact_accuracy",
];

export default function EvalScorecard({ result, onRun, loading }: EvalScorecardProps) {
  return (
    <section className="panel p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-teal-400">
            Eval scorecard
          </p>
          <h2 className="mt-1 text-lg font-semibold text-white">
            SubQ full-context vs chunked RAG
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            Golden dataset: {result?.traps_total ?? 10} planted traps +{" "}
            {result?.decoys_total ?? 3} decoy controls
          </p>
        </div>
        <button
          type="button"
          onClick={onRun}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-teal-400/40 bg-teal-400/10 px-3 py-1.5 text-xs font-semibold text-teal-200 transition hover:bg-teal-400/20 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? "Running eval..." : result ? "Re-run A/B eval" : "Run A/B eval vs RAG"}
        </button>
      </div>

      {!result ? (
        <div className="mt-5 flex min-h-[320px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 px-6 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-teal-400/30 bg-teal-400/10 text-xl text-teal-300">
            A/B
          </div>
          <p className="mt-3 text-sm font-medium text-slate-200">No eval run yet</p>
          <p className="mt-1 max-w-sm text-xs leading-relaxed text-slate-500">
            Run the golden dataset against both pipelines to compare recall, precision,
            citation grounding, margin accuracy, latency, tokens, cache hits and cost.
          </p>
          <button
            type="button"
            onClick={onRun}
            disabled={loading}
            className="mt-4 rounded-lg bg-teal-400 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-teal-300 disabled:opacity-50"
          >
            {loading ? "Running..." : "Run A/B Eval vs RAG"}
          </button>
        </div>
      ) : (
        <>
          <div className="mt-4 grid gap-2.5 sm:grid-cols-3">
            <Readout
              label="SubQ recall"
              value={formatPercent(result.subq.recall)}
              detail={`${result.subq.true_positives}/${result.traps_total} traps`}
              tone="teal"
            />
            <Readout
              label="RAG recall"
              value={formatPercent(result.rag.recall)}
              detail={`${result.rag.true_positives}/${result.traps_total} traps`}
              tone="slate"
            />
            <Readout
              label="Recall uplift"
              value={`${(
                (result.subq.recall / Math.max(result.rag.recall, 0.01))
              ).toFixed(1)}x`}
              detail="SubQ vs chunked RAG"
              tone="violet"
            />
          </div>

          <div className="mt-4 overflow-x-auto rounded-xl border border-slate-800">
            <table className="w-full min-w-[520px] text-left text-xs">
              <thead className="bg-slate-900/80 text-[10px] uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-3 py-2 font-medium">Metric</th>
                  <th className="px-3 py-2 font-medium text-teal-300">SubQ full-context</th>
                  <th className="px-3 py-2 font-medium text-slate-300">Chunked RAG</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {metrics.map((metric) => {
                  const subq = result.subq[metric.key];
                  const rag = result.rag[metric.key];
                  const subqWins = metric.higherBetter ? subq > rag : subq < rag;
                  const ragWins = metric.higherBetter ? rag > subq : rag < subq;
                  return (
                    <tr key={metric.key} className="bg-slate-950/30">
                      <td className="px-3 py-2">
                        <p className="font-medium text-slate-300">{metric.label}</p>
                        <p className="text-[10px] text-slate-500">{metric.hint}</p>
                      </td>
                      <td
                        className={`px-3 py-2 font-mono tabular-nums ${
                          subqWins ? "text-teal-300" : "text-slate-400"
                        }`}
                      >
                        {metric.format(subq)}
                        {subqWins && <Winner />}
                      </td>
                      <td
                        className={`px-3 py-2 font-mono tabular-nums ${
                          ragWins ? "text-amber-300" : "text-slate-400"
                        }`}
                      >
                        {metric.format(rag)}
                        {ragWins && <Winner />}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/40 p-3">
            <div className="flex items-center justify-between">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Quality comparison
              </p>
              <div className="flex items-center gap-3 text-[10px] text-slate-500">
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-sm bg-teal-400" /> SubQ
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-sm bg-slate-500" /> RAG
                </span>
              </div>
            </div>
            <div className="mt-3 space-y-2.5">
              {qualityMetrics.map((key) => {
                const metric = metrics.find((m) => m.key === key)!;
                const subq = result.subq[key];
                const rag = result.rag[key];
                return (
                  <div key={key}>
                    <div className="flex items-center justify-between text-[10px] text-slate-500">
                      <span>{metric.label}</span>
                      <span className="font-mono">
                        {formatPercent(subq)} / {formatPercent(rag)}
                      </span>
                    </div>
                    <div className="mt-1 space-y-1">
                      <Bar value={subq} tone="teal" />
                      <Bar value={rag} tone="slate" />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            <SystemFooter label="SubQ full-context" result={result.subq} tone="teal" />
            <SystemFooter label="Chunked RAG baseline" result={result.rag} tone="slate" />
          </div>

          <p className="mt-3 text-[10px] leading-relaxed text-slate-500">{result.notes}</p>
        </>
      )}
    </section>
  );
}

function Readout({
  label,
  value,
  detail,
  tone,
}: {
  label: string;
  value: string;
  detail: string;
  tone: "teal" | "slate" | "violet";
}) {
  const tones = {
    teal: "border-teal-500/30 bg-teal-500/[0.07] text-teal-200",
    slate: "border-slate-700 bg-slate-900/60 text-slate-200",
    violet: "border-violet-500/30 bg-violet-500/[0.07] text-violet-200",
  };
  return (
    <div className={`rounded-xl border px-3 py-2.5 ${tones[tone]}`}>
      <p className="text-[10px] font-medium uppercase tracking-wider opacity-70">{label}</p>
      <p className="mt-0.5 text-xl font-semibold tabular-nums">{value}</p>
      <p className="text-[10px] opacity-60">{detail}</p>
    </div>
  );
}

function Winner() {
  return (
    <span className="ml-1.5 rounded bg-white/10 px-1 py-0.5 text-[9px] font-semibold uppercase tracking-wide">
      win
    </span>
  );
}

function Bar({ value, tone }: { value: number; tone: "teal" | "slate" }) {
  const width = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div className="h-1.5 overflow-hidden rounded-full bg-slate-800/80">
      <div
        className={`h-full rounded-full ${tone === "teal" ? "bg-teal-400" : "bg-slate-500"}`}
        style={{ width: `${width}%` }}
      />
    </div>
  );
}

function SystemFooter({
  label,
  result,
  tone,
}: {
  label: string;
  result: EvalResult;
  tone: "teal" | "slate";
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 px-3 py-2.5">
      <p
        className={`text-[10px] font-semibold uppercase tracking-wider ${
          tone === "teal" ? "text-teal-300" : "text-slate-400"
        }`}
      >
        {label}
      </p>
      <p className="mt-1 text-[10px] text-slate-500">
        TP {result.true_positives} · FP {result.false_positives} · FN {result.false_negatives}
      </p>
      <p className="mt-1.5 text-[10px] text-slate-500">
        <span className="text-emerald-400/80">Caught:</span>{" "}
        {result.caught_ids.length ? result.caught_ids.join(", ") : "none"}
      </p>
      <p className="mt-0.5 text-[10px] text-slate-500">
        <span className="text-rose-400/80">Missed:</span>{" "}
        {result.missed_ids.length ? result.missed_ids.join(", ") : "none"}
      </p>
    </div>
  );
}
