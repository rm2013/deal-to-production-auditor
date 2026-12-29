"""Golden-dataset A/B eval harness: SubQ full context vs chunked RAG baseline."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from ..agents.margin_guardrails import match_guardrails, run_guardrail
from ..agents.rag_baseline import run_rag_baseline
from ..agents.subq_auditor import audit_account
from ..config import (
    HITL_CONFIDENCE_THRESHOLD,
    HITL_MARGIN_IMPACT_THRESHOLD_USD,
    get_settings,
    golden_dataset_path,
)
from ..corpus_loader import load_vault, total_tokens
from ..models import DealFinding, EvalResponse, EvalResult, TraceEvent


class _TraceBuilder:
    events: list[TraceEvent]

    def __init__(self) -> None:
        self.events = []

    def add(
        self,
        *,
        stage: str,
        tool: str,
        status: str,
        duration_ms: int,
        summary: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        self.events.append(
            TraceEvent(
                id=f"EV-{len(self.events) + 1:03d}",
                timestamp=datetime.now(UTC).isoformat(timespec="seconds"),
                stage=stage,
                tool=tool,
                status=status,  # type: ignore[arg-type]
                duration_ms=duration_ms,
                summary=summary,
                payload=payload or {},
            )
        )


def _golden() -> list[dict[str, Any]]:
    data = json.loads(golden_dataset_path().read_text(encoding="utf-8"))
    return list(data.get("items", []))


def _match_golden(finding: DealFinding, traps: list[dict[str, Any]]) -> str | None:
    trap_by_id = {trap["id"]: trap for trap in traps}
    cited = {citation.doc_name for citation in finding.citations}
    if finding.id in trap_by_id:
        trap = trap_by_id[finding.id]
        if cited & set(trap["documents"]) or finding.category == trap["category"]:
            return finding.id
    best_id: str | None = None
    best_score = 0
    for trap in traps:
        overlap = len(cited & set(trap["documents"]))
        if overlap < 2:
            continue
        score = overlap + (1 if finding.category == trap["category"] else 0)
        if score > best_score:
            best_score = score
            best_id = trap["id"]
    return best_id if best_score >= 3 else None


def _score(
    findings: list[DealFinding],
    traps: list[dict[str, Any]],
    doc_text: dict[str, str],
    *,
    system: str,
    latency_ms: int,
    total_tokens_used: int,
    cache_hit_rate: float,
    cost_usd: float,
    notes: str,
) -> EvalResult:
    matched: dict[str, DealFinding] = {}
    false_positives = 0
    for finding in findings:
        golden_id = _match_golden(finding, traps)
        if golden_id and golden_id not in matched:
            matched[golden_id] = finding
        else:
            false_positives += 1

    true_positives = len(matched)
    recall = true_positives / len(traps) if traps else 0.0
    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 0.0
    )

    # Citation grounding: share of the required evidence chain that is cited with a
    # verbatim quote, averaged across all returned findings (unsupported findings = 0).
    trap_by_id = {trap["id"]: trap for trap in traps}
    grounding_scores: list[float] = []
    for finding in findings:
        golden_id = _match_golden(finding, traps)
        if golden_id is None:
            grounding_scores.append(0.0)
            continue
        expected = set(trap_by_id[golden_id]["documents"])
        grounded_docs = {
            citation.doc_name
            for citation in finding.citations
            if citation.doc_name in expected
            and citation.exact_quote in doc_text.get(citation.doc_name, "")
        }
        grounding_scores.append(len(grounded_docs) / len(expected) if expected else 0.0)
    citation_grounding = (
        sum(grounding_scores) / len(grounding_scores) if grounding_scores else 0.0
    )

    correct_margin = 0
    for golden_id, finding in matched.items():
        expected = float(trap_by_id[golden_id]["expected_margin_impact_usd"])
        got = finding.estimated_margin_impact_usd
        if got is not None and abs(got - expected) <= max(1.0, 0.10 * expected):
            correct_margin += 1
    margin_accuracy = correct_margin / true_positives if true_positives else 0.0

    caught = sorted(matched)
    missed = sorted(trap["id"] for trap in traps if trap["id"] not in matched)
    return EvalResult(
        system=system,  # type: ignore[arg-type]
        recall=round(recall, 4),
        precision=round(precision, 4),
        citation_grounding=round(citation_grounding, 4),
        margin_impact_accuracy=round(margin_accuracy, 4),
        latency_ms=latency_ms,
        total_tokens=total_tokens_used,
        cache_hit_rate=round(cache_hit_rate, 4),
        cost_usd=cost_usd,
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=len(missed),
        caught_ids=caught,
        missed_ids=missed,
        notes=notes,
    )


def _price_drafts(drafts: list[Any]) -> list[DealFinding]:
    priced: list[DealFinding] = []
    for draft in drafts:
        finding = draft.finding
        if draft.guardrail_key:
            check = run_guardrail(draft.guardrail_key)
        else:
            matches = match_guardrails(
                " ".join(
                    [finding.title, finding.summary]
                    + [citation.exact_quote for citation in finding.citations]
                )
            )
            check = matches[0] if matches else None
        impact = check.impact_usd if check else None
        route = (
            "hitl_deal_desk"
            if finding.confidence_score < HITL_CONFIDENCE_THRESHOLD
            or (impact is not None and impact >= HITL_MARGIN_IMPACT_THRESHOLD_USD)
            else "deal_summary"
        )
        priced.append(
            finding.model_copy(
                update={"estimated_margin_impact_usd": impact, "route": route}
            )
        )
    return priced


def run_eval() -> EvalResponse:
    settings = get_settings()
    documents = list(load_vault())
    golden = _golden()
    traps = [item for item in golden if item.get("kind") == "trap"]
    decoys = [item for item in golden if item.get("kind") == "decoy"]
    doc_text = {doc.doc_name: doc.body for doc in documents}
    trace = _TraceBuilder()

    trace.add(
        stage="load_account_vault",
        tool="load_account_vault",
        status="ok",
        duration_ms=42,
        summary=f"Loaded {len(documents)} documents for the golden-dataset eval",
        payload={"documents": len(documents), "tokens": total_tokens(documents)},
    )

    audit = audit_account(documents, "deal_desk")
    subq_findings = _price_drafts(audit.drafts)
    trace.add(
        stage="subq_full_account_audit",
        tool="full_account_audit",
        status="ok",
        duration_ms=audit.usage.latency_ms,
        summary=(
            f"SubQ returned {len(subq_findings)} findings with "
            f"{audit.usage.cache_hit_rate:.0%} cache hit"
        ),
        payload=audit.usage.as_dict(),
    )

    rag = run_rag_baseline(documents, top_k=7, max_per_doc=1)
    trace.add(
        stage="chunk_corpus",
        tool="chunked_rag_index",
        status="ok",
        duration_ms=8,
        summary=f"Built TF-IDF index over {rag.chunks_total} chunks",
        payload={
            "chunks": rag.chunks_total,
            "chunk_chars": 900,
            "overlap_chars": 150,
            "vectorizer": "tf-idf cosine (local, no embeddings)",
        },
    )
    trace.add(
        stage="rag_retrieval",
        tool="top_k_retrieval",
        status="warn",
        duration_ms=rag.latency_ms,
        summary=(
            f"Top-7 retrieval covered {len(rag.retrieved_docs)} documents; "
            f"{len(rag.findings)} signals returned"
        ),
        payload={
            "retrieved_documents": rag.retrieved_docs,
            "retrieved_chunks": rag.retrieved_chunks,
            "prompt_tokens": rag.prompt_tokens,
            "output_tokens": rag.output_tokens,
        },
    )

    subq_eval = _score(
        subq_findings,
        traps,
        doc_text,
        system="subq_full_context",
        latency_ms=audit.usage.latency_ms,
        total_tokens_used=audit.usage.total_tokens,
        cache_hit_rate=audit.usage.cache_hit_rate,
        cost_usd=audit.usage.estimated_cost_usd,
        notes=(
            "Single full-account context with stable-prefix caching. Every finding is "
            "priced by deterministic guardrails and cites the reconciled evidence chain."
        ),
    )
    rag_eval = _score(
        rag.findings,
        traps,
        doc_text,
        system="chunked_rag_baseline",
        latency_ms=rag.latency_ms,
        total_tokens_used=rag.total_tokens,
        cache_hit_rate=rag.cache_hit_rate,
        cost_usd=rag.estimated_cost_usd,
        notes=(
            "Top-7 TF-IDF chunks, one per document. Reports only when all evidence "
            "documents happen to be retrieved; cites one passage and does no cross-doc math."
        ),
    )

    trace.add(
        stage="golden_dataset_scoring",
        tool="eval_scorer",
        status="ok",
        duration_ms=5,
        summary=(
            f"SubQ recall {subq_eval.recall:.0%} vs RAG {rag_eval.recall:.0%} on "
            f"{len(traps)} traps ({len(decoys)} decoys)"
        ),
        payload={
            "traps_total": len(traps),
            "decoys_total": len(decoys),
            "subq": {
                "recall": subq_eval.recall,
                "precision": subq_eval.precision,
                "caught": subq_eval.caught_ids,
            },
            "rag": {
                "recall": rag_eval.recall,
                "precision": rag_eval.precision,
                "caught": rag_eval.caught_ids,
            },
        },
    )

    return EvalResponse(
        subq=subq_eval,
        rag=rag_eval,
        traps_total=len(traps),
        decoys_total=len(decoys),
        generated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        notes=(
            "10 planted cross-document traps + 3 decoy controls. Metrics: recall, precision, "
            "citation grounding (evidence-chain coverage with verbatim quotes), margin impact "
            "accuracy (±10% of the deterministic golden value), latency, tokens, cache hit "
            f"rate and cost at ${settings.input_token_rate}/1M input, "
            f"${settings.cached_input_token_rate}/1M cached input."
        ),
        trace=trace.events,
    )


def main() -> None:
    from ..banner import BANNER, RESULTS_LABEL, SYNTHETIC_NOTE

    print(BANNER)
    print(f"{RESULTS_LABEL} - {SYNTHETIC_NOTE}")
    result = run_eval()
    summary = {
        "banner": BANNER,
        "traps": result.traps_total,
        "decoys": result.decoys_total,
        "subq": result.subq.model_dump(),
        "rag": result.rag.model_dump(),
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
