from __future__ import annotations

from app.agents.orchestrator import reset_store, run_audit
from app.corpus_loader import derive_access_level, load_vault, visible_documents

SELLER_VISIBLE_IDS = ["GD-01", "GD-05", "GD-03", "GD-10", "GD-08"]
DEAL_DESK_IDS = ["GD-02", "GD-01", "GD-04", "GD-05", "GD-03", "GD-09", "GD-06", "GD-10", "GD-08"]
HITL_IDS = {"GD-01", "GD-02", "GD-04", "GD-05", "GD-08", "GD-10"}
SUMMARY_IDS = {"GD-03", "GD-06", "GD-09"}


def test_finding_inherits_the_strictest_cited_access_level():
    assert derive_access_level(["01_msa_2026_master_services.md"]) == "seller"
    assert (
        derive_access_level(["01_msa_2026_master_services.md", "03_email_addendum_2024_rate_cap.md"])
        == "deal_desk"
    )
    assert derive_access_level(["01_msa_2026_master_services.md", "08_sla_breach_incident_log.md"]) == "deal_desk"
    assert derive_access_level(["unknown.md"]) == "seller"


def test_seller_view_is_filtered_on_input_and_output():
    result = run_audit("seller")
    assert [finding.id for finding in result.findings] == SELLER_VISIBLE_IDS
    assert result.hidden_findings_count == 4
    assert all(finding.access_level == "seller" for finding in result.findings)

    rbac_event = next(event for event in result.trace if event.stage == "rbac_filter")
    assert rbac_event.payload["role"] == "seller"
    assert len(rbac_event.payload["visible_documents"]) == 8
    assert rbac_event.payload["restricted_documents"] == 4
    assert rbac_event.status == "warn"


def test_deal_desk_view_sees_the_full_account():
    result = run_audit("deal_desk")
    assert [finding.id for finding in result.findings] == DEAL_DESK_IDS
    assert result.hidden_findings_count == 0
    rbac_event = next(event for event in result.trace if event.stage == "rbac_filter")
    assert rbac_event.payload["restricted_documents"] == 0
    assert len(rbac_event.payload["visible_documents"]) == 12


def test_seller_sends_fewer_tokens_than_deal_desk():
    seller = run_audit("seller")
    deal_desk = run_audit("deal_desk")
    assert seller.total_tokens < deal_desk.total_tokens
    assert len(visible_documents("seller")) == 8
    assert len(load_vault()) == 12


def test_hitl_routing_thresholds():
    result = run_audit("deal_desk")
    by_id = {finding.id: finding for finding in result.findings}
    assert {fid for fid, f in by_id.items() if f.route == "hitl_deal_desk"} == HITL_IDS
    assert {fid for fid, f in by_id.items() if f.route == "deal_summary"} == SUMMARY_IDS
    hitl_event = next(event for event in result.trace if event.stage == "hitl_confidence_gate")
    reasons = {item["finding_id"]: item["reason"] for item in hitl_event.payload["hitl"]}
    assert reasons["GD-01"] == "margin impact $400,000 >= $100,000"
    assert reasons["GD-08"] == "confidence 0.72 < 0.80"
    assert reasons["GD-04"] == "margin impact $161,920 >= $100,000"
    assert hitl_event.payload["thresholds"] == {
        "confidence_below": 0.8,
        "margin_impact_at_or_above_usd": 100000.0,
    }


def test_seller_hitl_split():
    result = run_audit("seller")
    hitl = [f.id for f in result.findings if f.route == "hitl_deal_desk"]
    summary = [f.id for f in result.findings if f.route == "deal_summary"]
    assert hitl == ["GD-01", "GD-05", "GD-10", "GD-08"]
    assert summary == ["GD-03"]


def test_fresh_audit_starts_with_all_findings_pending():
    first = run_audit("deal_desk")
    assert all(finding.status == "pending" for finding in first.findings)
    reset_store()
    second = run_audit("deal_desk")
    assert all(finding.status == "pending" for finding in second.findings)
