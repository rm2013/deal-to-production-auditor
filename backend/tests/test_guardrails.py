from __future__ import annotations

import pytest

from app import config
from app.agents import margin_guardrails as mg

EXPECTED = {
    "multi_region_gap": (400_000.0, "UNPRICED"),
    "cpi_rate_cap": (558_000.0, "ERODES_REVENUE"),
    "go_live_sla": (90_000.0, "INFEASIBLE"),
    "margin_floor": (161_920.0, "BELOW_FLOOR"),
    "uptime_overcommit": (250_000.0, "UNPRICED_OBLIGATION"),
    "legacy_rate_overage": (33_600.0, "UNDERBILLED"),
    "invalid_volume_discount": (14_400.0, "UNAPPROVED_DISCOUNT"),
    "qbr_uptime_overcommit": (75_000.0, "OVERCOMMITTED"),
    "goodwill_credit": (40_000.0, "UNRESERVED_CREDIT"),
    "support_hours_rollover": (189_750.0, "DISPUTED_EXPOSURE"),
}


def test_every_guardrail_has_deterministic_impact_verdict_and_formula():
    checks = mg.run_all_guardrails()
    assert [check.key for check in checks] == list(mg.RULES)
    assert len(checks) == 10
    for check in checks:
        expected_impact, expected_verdict = EXPECTED[check.key]
        assert check.impact_usd == expected_impact
        assert check.verdict == expected_verdict
        assert check.formula
        assert check.inputs
        assert check.outputs
        assert check.compliant is False


def test_total_margin_at_risk_is_the_sum_of_all_guardrails():
    total = sum(check.impact_usd for check in mg.run_all_guardrails())
    assert total == 1_812_670.0


def test_formulas_match_the_documented_account_facts():
    facts = mg.ACCOUNT_FACTS
    assert mg.cpi_rate_cap().impact_usd == pytest.approx(
        facts["base_acv_usd"] * (facts["msa_cpi_escalator"] - facts["legacy_rate_cap"])
        * facts["contract_years"]
    )
    assert mg.go_live_sla().impact_usd == pytest.approx(
        (facts["security_approval_days_last_project"] - facts["rfp_go_live_days"])
        * facts["delay_day_cost_usd"]
    )
    assert mg.legacy_rate_overage().impact_usd == pytest.approx(
        (facts["msa_data_engineer_rate"] - facts["legacy_data_engineer_rate"])
        * facts["migration_overage_hours"]
    )
    assert mg.invalid_volume_discount().impact_usd == pytest.approx(
        facts["co3_value_usd"] * facts["invalid_volume_discount"]
    )
    assert mg.support_hours_rollover().impact_usd == pytest.approx(
        facts["support_hours_claimed"] * facts["msa_support_rate"]
    )


def test_margin_floor_reports_revenue_margin_and_shortfall(monkeypatch):
    check = mg.margin_floor()
    assert check.outputs["revenue_after_discount_and_credits_usd"] == 5_056_000.0
    assert check.outputs["margin_dollars_usd"] == 1_456_000.0
    assert check.outputs["gross_margin_pct"] == 0.287975
    # 32% floor of $5.056M = $1,617,920; actual margin $1,456,000 -> $161,920 short.
    assert check.outputs["floor_margin_dollars_usd"] == 1_617_920.0
    assert check.outputs["margin_shortfall_usd"] == 161_920.0

    # Lowering the floor below the actual margin makes the check compliant.
    monkeypatch.setenv("MARGIN_FLOOR", "0.28")
    config.get_settings.cache_clear()
    relaxed = mg.margin_floor()
    assert relaxed.compliant is True
    assert relaxed.verdict == "WITHIN_FLOOR"
    assert relaxed.impact_usd == 0.0


def test_run_guardrail_rejects_unknown_keys():
    try:
        mg.run_guardrail("does_not_exist")
    except KeyError as exc:
        assert "does_not_exist" in str(exc)
    else:  # pragma: no cover - the call above must raise
        raise AssertionError("expected KeyError")


def test_match_guardrails_sorts_keyword_matches_by_impact():
    matches = mg.match_guardrails(
        "The RFP asks for active-active multi-region failover and breaches the margin floor discount."
    )
    keys = [check.key for check in matches]
    assert set(keys) == {"multi_region_gap", "margin_floor", "invalid_volume_discount"}
    assert keys == ["multi_region_gap", "margin_floor", "invalid_volume_discount"]
    assert mg.match_guardrails("nothing relevant here") == []


def test_account_facts_match_the_vault_documents():
    facts = mg.ACCOUNT_FACTS
    assert facts["base_acv_usd"] == 6_200_000.0
    assert facts["expansion_list_annual_usd"] == 7_400_000.0
    assert facts["expansion_delivery_cost_usd"] == 3_600_000.0
    assert facts["rfp_discount"] == 0.30
    assert facts["sla_credits_outstanding_usd"] == 124_000.0
