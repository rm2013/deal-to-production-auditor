"""Orchestrator: coordinates the audit, deterministic guardrails, HITL routing and exports."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from ..config import (
    ACCOUNT_NAME,
    HITL_CONFIDENCE_THRESHOLD,
    HITL_MARGIN_IMPACT_THRESHOLD_USD,
    get_settings,
    mode_label,
    public_mode,
)
from ..corpus_loader import (
    derive_access_level,
    load_vault,
    total_tokens,
    visible_documents,
)
from ..models import (
    AuditResponse,
    BlueprintResponse,
    DealDeskTicket,
    DealFinding,
    DecisionResponse,
    DeliveryBlueprint,
    Role,
    TicketResponse,
    TraceEvent,
)
from ..runtime import (
    add_ticket,
    append_audit_entry,
    read_decisions,
    read_tickets,
    utc_now_iso,
    write_decision,
)
from ..security import PUBLIC_MODE_REVIEW_MESSAGE, PUBLIC_MODE_TICKET_MESSAGE, PublicModeError
from .margin_guardrails import GuardrailCheck, match_guardrails, run_guardrail
from .subq_auditor import AuditUsage, audit_account

_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
_VALID_STATUSES = {"pending", "approved", "rejected", "ticket_created"}

_MOCK_DURATIONS = {
    "load_account_vault": 42,
    "rbac_filter": 6,
    "margin_rules_check": 18,
    "hitl_confidence_gate": 3,
    "flag_deal_desk_ticket": 7,
    "approve_finding": 4,
    "reject_finding": 4,
    "export_delivery_blueprint": 11,
}

_ACCOUNT = ACCOUNT_NAME


@dataclass
class _Store:
    findings: dict[str, DealFinding] = field(default_factory=dict)
    tickets: list[DealDeskTicket] = field(default_factory=list)
    sequence: int = 0


_STORE = _Store()
_LOCK = threading.Lock()


def _now() -> str:
    return utc_now_iso()


def reset_store() -> None:
    """Clear the in-process cache (used by tests to simulate a restart)."""
    with _LOCK:
        _STORE.findings.clear()
        _STORE.tickets.clear()
        _STORE.sequence = 0


def _next_event_id() -> str:
    _STORE.sequence += 1
    return f"TR-{_STORE.sequence:03d}"


def _duration(stage: str, measured_ms: int = 0) -> int:
    if get_settings().mock_mode:
        return _MOCK_DURATIONS.get(stage, max(1, measured_ms))
    return max(1, measured_ms)


def _event(
    *,
    stage: str,
    tool: str,
    status: str,
    duration_ms: int,
    summary: str,
    payload: dict[str, Any] | None = None,
    timestamp: str | None = None,
) -> TraceEvent:
    return TraceEvent(
        id=_next_event_id(),
        timestamp=timestamp or _now(),
        stage=stage,
        tool=tool,
        status=status,  # type: ignore[arg-type]
        duration_ms=duration_ms,
        summary=summary,
        payload=payload or {},
    )


def _hitl_reason(finding: DealFinding) -> str:
    reasons: list[str] = []
    if finding.confidence_score < HITL_CONFIDENCE_THRESHOLD:
        reasons.append(
            f"confidence {finding.confidence_score:.2f} < {HITL_CONFIDENCE_THRESHOLD:.2f}"
        )
    if (
        finding.estimated_margin_impact_usd is not None
        and finding.estimated_margin_impact_usd >= HITL_MARGIN_IMPACT_THRESHOLD_USD
    ):
        reasons.append(
            f"margin impact ${finding.estimated_margin_impact_usd:,.0f} >= "
            f"${HITL_MARGIN_IMPACT_THRESHOLD_USD:,.0f}"
        )
    return "; ".join(reasons) if reasons else "manual review"


def _sort_key(finding: DealFinding) -> tuple[int, float, str]:
    return (
        _SEVERITY_ORDER.get(finding.severity, 9),
        -(finding.estimated_margin_impact_usd or 0.0),
        finding.id,
    )


def _visible(finding: DealFinding, role: Role) -> bool:
    return role == "deal_desk" or finding.access_level == "seller"


def _apply_status(finding: DealFinding, decisions: dict[str, dict[str, Any]]) -> DealFinding:
    entry = decisions.get(finding.id)
    status = entry.get("status") if isinstance(entry, dict) else None
    if status not in _VALID_STATUSES:
        return finding
    return finding.model_copy(update={"status": status})


def _ensure_findings() -> None:
    """In mock mode, populate the in-process cache without making a model call."""
    if _STORE.findings or not get_settings().mock_mode:
        return
    audit = audit_account(visible_documents("deal_desk"), "deal_desk")
    _STORE.findings = {draft.finding.id: draft.finding for draft in audit.drafts}


def _checks_for(draft_guardrail: str | None, finding: DealFinding) -> list[GuardrailCheck]:
    if draft_guardrail:
        return [run_guardrail(draft_guardrail)]
    text = " ".join(
        [finding.title, finding.summary]
        + [citation.exact_quote for citation in finding.citations]
    )
    return match_guardrails(text)


def run_audit(role: Role) -> AuditResponse:
    with _LOCK:
        all_docs = list(load_vault())
        visible_docs = visible_documents(role)
        trace: list[TraceEvent] = []

        trace.append(
            _event(
                stage="load_account_vault",
                tool="load_account_vault",
                status="ok",
                duration_ms=_duration("load_account_vault"),
                summary=(
                    f"Loaded {len(all_docs)} vault documents "
                    f"({total_tokens(all_docs):,} tokens)"
                ),
                payload={
                    "documents": len(all_docs),
                    "tokens": total_tokens(all_docs),
                    "access_breakdown": {
                        "seller": sum(1 for d in all_docs if d.access_level == "seller"),
                        "deal_desk": sum(1 for d in all_docs if d.access_level == "deal_desk"),
                    },
                    "source": "backend/data/account_vault",
                },
            )
        )

        hidden_docs = len(all_docs) - len(visible_docs)
        trace.append(
            _event(
                stage="rbac_filter",
                tool="rbac_filter",
                status="warn" if hidden_docs else "ok",
                duration_ms=_duration("rbac_filter"),
                summary=(
                    f"Role '{role}': {len(visible_docs)} documents visible, "
                    f"{hidden_docs} restricted"
                ),
                payload={
                    "role": role,
                    "visible_documents": [doc.doc_name for doc in visible_docs],
                    "visible_tokens": total_tokens(visible_docs),
                    "restricted_documents": hidden_docs,
                },
            )
        )

        audit = audit_account(visible_docs, role)
        usage: AuditUsage = audit.usage
        trace.append(
            _event(
                stage="subq_full_account_audit",
                tool="full_account_audit",
                status="ok",
                duration_ms=usage.latency_ms,
                summary=(
                    f"SubQ full-context audit returned {len(audit.drafts)} findings · "
                    f"{usage.cache_hit_rate:.0%} cache hit · ${usage.estimated_cost_usd:.6f}"
                ),
                payload={
                    **usage.as_dict(),
                    "findings": len(audit.drafts),
                    "documents_in_context": len(visible_docs),
                    "context_strategy": "single full-account prompt with stable prefix caching",
                    "notes": audit.notes,
                },
            )
        )

        priced: list[DealFinding] = []
        check_by_id: dict[str, GuardrailCheck | None] = {}
        for draft in audit.drafts:
            finding = draft.finding
            checks = _checks_for(draft.guardrail_key, finding)
            check = checks[0] if checks else None
            impact = check.impact_usd if check else None
            confidence = finding.confidence_score
            route = (
                "hitl_deal_desk"
                if confidence < HITL_CONFIDENCE_THRESHOLD
                or (
                    impact is not None
                    and impact >= HITL_MARGIN_IMPACT_THRESHOLD_USD
                )
                else "deal_summary"
            )
            access = derive_access_level([citation.doc_name for citation in finding.citations])
            updated = finding.model_copy(
                update={
                    "estimated_margin_impact_usd": impact,
                    "route": route,
                    "access_level": access,
                }
            )
            priced.append(updated)
            check_by_id[updated.id] = check

        visible_priced = [finding for finding in priced if _visible(finding, role)]
        margin_checks = [
            {
                "finding_id": finding.id,
                "rule_key": check.key,
                "rule": check.rule,
                "impact_usd": check.impact_usd,
                "compliant": check.compliant,
                "verdict": check.verdict,
                "formula": check.formula,
                "outputs": check.outputs,
            }
            for finding in visible_priced
            if (check := check_by_id.get(finding.id)) is not None
        ]
        margin_total = sum(item["impact_usd"] for item in margin_checks)
        trace.append(
            _event(
                stage="margin_rules_check",
                tool="margin_rules_check",
                status="warn" if margin_total else "ok",
                duration_ms=_duration("margin_rules_check"),
                summary=(
                    f"{len(margin_checks)} deterministic guardrail checks · "
                    f"${margin_total:,.0f} margin at risk"
                ),
                payload={
                    "checks": margin_checks,
                    "unpriced_findings": [
                        finding.id
                        for finding in visible_priced
                        if finding.estimated_margin_impact_usd is None
                    ],
                    "engine": "pure Python - no LLM arithmetic",
                },
            )
        )

        hitl = [finding for finding in visible_priced if finding.route == "hitl_deal_desk"]
        summary_items = [
            finding for finding in visible_priced if finding.route == "deal_summary"
        ]
        trace.append(
            _event(
                stage="hitl_confidence_gate",
                tool="hitl_confidence_gate",
                status="warn" if hitl else "ok",
                duration_ms=_duration("hitl_confidence_gate"),
                summary=(
                    f"{len(hitl)} findings routed to HITL Deal Desk, "
                    f"{len(summary_items)} to executive summary"
                ),
                payload={
                    "thresholds": {
                        "confidence_below": HITL_CONFIDENCE_THRESHOLD,
                        "margin_impact_at_or_above_usd": HITL_MARGIN_IMPACT_THRESHOLD_USD,
                    },
                    "hitl": [
                        {"finding_id": finding.id, "reason": _hitl_reason(finding)}
                        for finding in hitl
                    ],
                    "deal_summary": [finding.id for finding in summary_items],
                },
            )
        )

        decisions = read_decisions()
        final = sorted(
            (_apply_status(finding, decisions) for finding in priced), key=_sort_key
        )
        _STORE.findings = {finding.id: finding for finding in final}
        visible_findings = [finding for finding in final if _visible(finding, role)]
        hidden_findings = len(final) - len(visible_findings)

        if not public_mode():
            append_audit_entry(
                {
                    "event_type": "audit_run",
                    "timestamp": _now(),
                    "role": role,
                    "finding_ids": [finding.id for finding in visible_findings],
                    "hidden_findings_count": hidden_findings,
                    "mode": mode_label(usage.provider),
                    "provider": usage.provider,
                    "model": usage.model,
                    "summary": (
                        f"Full account audit as {role}: {len(visible_findings)} findings visible, "
                        f"{hidden_findings} restricted · {usage.cache_hit_rate:.0%} cache hit · "
                        f"${usage.estimated_cost_usd:.6f}"
                    ),
                    "details": {
                        "total_tokens": usage.total_tokens,
                        "cached_tokens": usage.cached_tokens,
                        "cache_hit_rate": round(usage.cache_hit_rate, 4),
                        "estimated_cost_usd": usage.estimated_cost_usd,
                        "latency_ms": usage.latency_ms,
                        "hitl_finding_ids": [
                            finding.id
                            for finding in visible_findings
                            if finding.route == "hitl_deal_desk"
                        ],
                        "access_levels": {
                            "seller": sum(
                                1 for finding in visible_findings if finding.access_level == "seller"
                            ),
                            "deal_desk": sum(
                                1
                                for finding in visible_findings
                                if finding.access_level == "deal_desk"
                            ),
                        },
                    },
                    "system_generated": True,
                    "origin": "mock_session" if get_settings().mock_mode else "live",
                }
            )

        return AuditResponse(
            role=role,
            mode=mode_label(usage.provider),
            provider=usage.provider,
            model=usage.model,
            findings=visible_findings,
            hidden_findings_count=hidden_findings,
            trace=trace,
            total_tokens=usage.total_tokens,
            cached_tokens=usage.cached_tokens,
            cache_hit_rate=round(usage.cache_hit_rate, 4),
            estimated_cost_usd=usage.estimated_cost_usd,
            latency_ms=usage.latency_ms,
            generated_at=_now(),
        )


def get_findings(role: Role) -> list[DealFinding]:
    with _LOCK:
        _ensure_findings()
        decisions = read_decisions()
        return sorted(
            (
                _apply_status(finding, decisions)
                for finding in _STORE.findings.values()
                if _visible(finding, role)
            ),
            key=_sort_key,
        )


def _locate_visible(finding_id: str, role: Role) -> DealFinding:
    _ensure_findings()
    finding = _STORE.findings.get(finding_id)
    if finding is None:
        raise KeyError(f"Finding not found: {finding_id}")
    if not _visible(finding, role):
        raise PermissionError(f"Finding {finding_id} is restricted for role {role}")
    return _apply_status(finding, read_decisions())


def decide(finding_id: str, action: str, role: Role) -> DecisionResponse:
    if public_mode():
        raise PublicModeError(PUBLIC_MODE_REVIEW_MESSAGE)
    with _LOCK:
        finding = _locate_visible(finding_id, role)
        status = "approved" if action == "approve" else "rejected"
        timestamp = _now()
        write_decision(finding_id, status, role, timestamp)
        updated = finding.model_copy(update={"status": status})  # type: ignore[arg-type]
        _STORE.findings[finding_id] = updated
        stage = "approve_finding" if action == "approve" else "reject_finding"
        event = _event(
            stage=stage,
            tool="hitl_decision",
            status="ok",
            duration_ms=_duration(stage),
            summary=f"{status.title()} {finding_id} as {role}",
            payload={
                "finding_id": finding_id,
                "action": action,
                "role": role,
                "route": finding.route,
                "margin_impact_usd": finding.estimated_margin_impact_usd,
            },
            timestamp=timestamp,
        )
        append_audit_entry(
            {
                "event_type": "decision",
                "timestamp": timestamp,
                "role": role,
                "finding_id": finding_id,
                "action": action,
                "status": status,
                "route": finding.route,
                "margin_impact_usd": finding.estimated_margin_impact_usd,
                "summary": f"{status.title()} {finding_id} as {role}",
                "details": {
                    "title": finding.title,
                    "access_level": finding.access_level,
                    "severity": finding.severity,
                },
                "system_generated": False,
                "origin": "live",
            }
        )
        return DecisionResponse(finding=updated, trace_event=event)


def create_ticket(finding_id: str, role: Role, note: str = "") -> TicketResponse:
    if public_mode():
        raise PublicModeError(PUBLIC_MODE_TICKET_MESSAGE)
    with _LOCK:
        finding = _locate_visible(finding_id, role)
        existing = read_tickets()
        timestamp = _now()
        ticket = DealDeskTicket(
            id=f"DDT-2026-{len(existing) + 1:03d}",
            finding_id=finding.id,
            title=finding.title,
            severity=finding.severity,
            status="open",
            created_at=timestamp,
            created_by_role=role,
            note=note,
            margin_impact_usd=finding.estimated_margin_impact_usd,
        )
        add_ticket(ticket.model_dump())
        write_decision(finding_id, "ticket_created", role, timestamp)
        updated = finding.model_copy(update={"status": "ticket_created"})
        _STORE.findings[finding_id] = updated
        event = _event(
            stage="flag_deal_desk_ticket",
            tool="flag_deal_desk_ticket",
            status="warn",
            duration_ms=_duration("flag_deal_desk_ticket"),
            summary=f"Created {ticket.id} for {finding_id}",
            payload={
                "ticket": ticket.model_dump(),
                "role": role,
            },
            timestamp=timestamp,
        )
        append_audit_entry(
            {
                "event_type": "ticket",
                "timestamp": timestamp,
                "role": role,
                "finding_id": finding_id,
                "ticket_id": ticket.id,
                "note": note,
                "margin_impact_usd": finding.estimated_margin_impact_usd,
                "summary": f"Created {ticket.id} for {finding_id} as {role}",
                "details": ticket.model_dump(),
                "system_generated": False,
                "origin": "live",
            }
        )
        return TicketResponse(ticket=ticket, finding=updated, trace_event=event)


def list_tickets(role: Role) -> list[DealDeskTicket]:
    with _LOCK:
        _ensure_findings()
        tickets: list[DealDeskTicket] = []
        for raw in read_tickets():
            try:
                ticket = DealDeskTicket.model_validate(raw)
            except Exception:  # noqa: BLE001 - ignore malformed persisted rows
                continue
            finding = _STORE.findings.get(ticket.finding_id)
            if finding is not None and not _visible(finding, role):
                continue
            tickets.append(ticket)
        return sorted(tickets, key=lambda ticket: (ticket.created_at, ticket.id))


def _blueprint_markdown(
    role: Role,
    approved: list[DealFinding],
    open_items: list[DealFinding],
    tickets: list[DealDeskTicket],
    ready: bool,
) -> str:
    margin = sum(f.estimated_margin_impact_usd or 0 for f in approved)
    mode = mode_label()
    lines = [
        f"# Delivery Handoff Blueprint - {_ACCOUNT}",
        "",
        "**SYNTHETIC DEMO - NOT REAL DATA.** All documents, companies and figures are fictional.",
        "",
        f"**Generated:** {_now()}  ",
        f"**Prepared by role:** `{role}`  ",
        f"**Mode:** {mode}  ",
        f"**Ready for handoff:** {'YES' if ready else 'NO - approve at least one finding'}  ",
        f"**Approved margin exposure:** ${margin:,.0f}",
        "",
        "## 1. Executive Summary",
        "",
        f"{len(approved)} approved findings and {len(open_items)} open items are carried into delivery.",
        "Each approved finding includes verbatim evidence, a deterministic margin impact, and an",
        "ownership transfer row so pre-sales commitments are not re-litigated after kickoff.",
        "",
        "## 2. Approved Commercial Findings",
        "",
    ]
    if not approved:
        lines += [
            "_No findings have been approved yet. Approve HITL items in the dashboard and export again._",
            "",
        ]
    for finding in approved:
        impact = (
            f"${finding.estimated_margin_impact_usd:,.0f}"
            if finding.estimated_margin_impact_usd is not None
            else "unpriced"
        )
        lines += [
            f"### {finding.id} - {finding.title}",
            "",
            f"- **Severity:** {finding.severity}",
            f"- **Category:** {finding.category}",
            f"- **Confidence:** {finding.confidence_score:.2f}",
            f"- **Deterministic margin impact:** {impact}",
            f"- **Status:** {finding.status}",
            "",
            finding.summary,
            "",
            "**Evidence chain:**",
            "",
        ]
        for citation in finding.citations:
            lines.append(
                f"- `{citation.doc_name}` ({citation.section}): "
                f"> {citation.exact_quote}"
            )
        lines.append("")

    lines += ["## 3. Open Risks Carried Forward", ""]
    if not open_items:
        lines.append("_No open items._")
    for finding in open_items:
        lines.append(
            f"- **{finding.id}** {finding.title} ({finding.route}, "
            f"{finding.estimated_margin_impact_usd or 0:,.0f} USD) - resolve before handoff."
        )
    lines += ["", "## 4. Deal Desk Tickets", ""]
    if not tickets:
        lines.append("_No tickets raised._")
    for ticket in tickets:
        lines.append(
            f"- `{ticket.id}` {ticket.title} - {ticket.status}, severity {ticket.severity}, "
            f"margin ${ticket.margin_impact_usd or 0:,.0f}"
        )

    lines += [
        "",
        "## 5. Delivery Handoff Checklist",
        "",
        "- [x] Approved findings exported with citations",
        "- [x] Deterministic margin impacts attached",
        "- [x] Deal Desk tickets linked",
        "- [ ] Security / VPC onboarding plan confirmed with MGL",
        "- [ ] Delivery owner accepts scope and assumptions",
        "- [ ] Commercial exceptions logged in the Deal Desk queue",
        "",
        "## 6. Ownership Transfer",
        "",
        "| Finding | Pre-sales owner | Delivery owner | Scope | Status |",
        "| --- | --- | --- | --- | --- |",
    ]
    for finding in approved:
        delivery_owner = {
            "margin_leakage": "M. Chen (Deal Desk)",
            "delivery_risk": "P. Raman (Delivery Lead)",
            "scope_creep": "S. Gupta (Engagement Manager)",
            "compliance_gap": "S. Gupta (Security Lead)",
        }[finding.category]
        lines.append(
            f"| {finding.id} | D. Whitfield (Sales) | {delivery_owner} | "
            f"{finding.category} | {finding.status} |"
        )
    lines += [
        "",
        "---",
        "",
        "_Generated by the Deal-to-Production Revenue & Scope Auditor. Dollar impacts are",
        "computed by deterministic Python guardrails, never by the language model._",
    ]
    return "\n".join(lines)


def export_blueprint(role: Role, include_open: bool = True) -> BlueprintResponse:
    with _LOCK:
        _ensure_findings()
        decisions = read_decisions()
        visible = [
            _apply_status(finding, decisions)
            for finding in _STORE.findings.values()
            if _visible(finding, role)
        ]
        approved = sorted(
            (finding for finding in visible if finding.status == "approved"), key=_sort_key
        )
        open_items = sorted(
            (
                finding
                for finding in visible
                if finding.status in ("pending", "ticket_created")
            ),
            key=_sort_key,
        ) if include_open else []
        visible_ids = {finding.id for finding in visible}
        tickets: list[DealDeskTicket] = []
        for raw in read_tickets():
            try:
                ticket = DealDeskTicket.model_validate(raw)
            except Exception:  # noqa: BLE001 - ignore malformed persisted rows
                continue
            if ticket.finding_id in visible_ids:
                tickets.append(ticket)
        ready = bool(approved)
        markdown = _blueprint_markdown(role, approved, open_items, tickets, ready)
        json_payload = {
            "account": _ACCOUNT,
            "generated_at": _now(),
            "role": role,
            "mode": mode_label(),
            "synthetic": True,
            "banner": "SYNTHETIC DEMO - NOT REAL DATA",
            "ready_for_handoff": ready,
            "approved_findings": [finding.model_dump() for finding in approved],
            "open_findings": [finding.model_dump() for finding in open_items],
            "tickets": [ticket.model_dump() for ticket in tickets],
            "margin_at_risk_approved_usd": sum(
                finding.estimated_margin_impact_usd or 0 for finding in approved
            ),
            "handoff_checklist": [
                "Security / VPC onboarding plan confirmed with MGL",
                "Delivery owner accepts scope and assumptions",
                "Commercial exceptions logged in the Deal Desk queue",
            ],
        }
        blueprint = DeliveryBlueprint(
            account=_ACCOUNT,
            generated_at=_now(),
            role=role,
            mode=json_payload["mode"],
            ready_for_handoff=ready,
            approved_findings=approved,
            open_findings=open_items,
            tickets=tickets,
            markdown=markdown,
            json_payload=json_payload,
        )
        event = _event(
            stage="export_delivery_blueprint",
            tool="export_delivery_blueprint",
            status="ok" if ready else "warn",
            duration_ms=_duration("export_delivery_blueprint"),
            summary=(
                f"Exported blueprint with {len(approved)} approved findings "
                f"({len(markdown):,} chars)"
            ),
            payload={
                "approved_count": len(approved),
                "open_count": len(open_items),
                "tickets": len(tickets),
                "ready_for_handoff": ready,
                "role": role,
            },
        )
        if not public_mode():
            append_audit_entry(
                {
                    "event_type": "blueprint_export",
                    "timestamp": event.timestamp,
                    "role": role,
                    "summary": (
                        f"Exported blueprint with {len(approved)} approved findings and "
                        f"{len(open_items)} open items"
                    ),
                    "details": {
                        "approved_count": len(approved),
                        "open_count": len(open_items),
                        "tickets": len(tickets),
                        "ready_for_handoff": ready,
                        "approved_finding_ids": [finding.id for finding in approved],
                    },
                    "system_generated": True,
                    "origin": "live",
                }
            )
        return BlueprintResponse(blueprint=blueprint, trace_event=event)
