"""Deterministic pricing, CPI, credit and margin guardrails.

The LLM never produces the dollar impact of a finding. Every number is computed
here from explicit account facts with a documented formula, then attached to the
finding by the orchestrator.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..config import get_settings

ACCOUNT_FACTS: dict[str, float] = {
    "base_acv_usd": 6_200_000.0,
    "msa_cpi_escalator": 0.05,
    "legacy_rate_cap": 0.02,
    "contract_years": 3,
    "expansion_list_annual_usd": 7_400_000.0,
    "expansion_delivery_cost_usd": 3_600_000.0,
    "rfp_discount": 0.30,
    "sla_credits_outstanding_usd": 124_000.0,
    "multi_region_gap_usd": 400_000.0,
    "security_approval_days_last_project": 90,
    "rfp_go_live_days": 60,
    "delay_day_cost_usd": 3_000.0,
    "uptime_staffing_cost_usd": 250_000.0,
    "legacy_data_engineer_rate": 170.0,
    "msa_data_engineer_rate": 198.0,
    "migration_overage_hours": 1_200,
    "co3_value_usd": 120_000.0,
    "invalid_volume_discount": 0.12,
    "qbr_overcommit_exposure_usd": 75_000.0,
    "goodwill_credits_usd": 40_000.0,
    "support_hours_claimed": 1_150,
    "msa_support_rate": 165.0,
}


@dataclass(frozen=True)
class GuardrailCheck:
    key: str
    rule: str
    inputs: dict[str, Any]
    formula: str
    impact_usd: float
    compliant: bool
    verdict: str
    explanation: str
    outputs: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "rule": self.rule,
            "inputs": self.inputs,
            "formula": self.formula,
            "impact_usd": round(self.impact_usd, 2),
            "compliant": self.compliant,
            "verdict": self.verdict,
            "explanation": self.explanation,
            "outputs": self.outputs,
        }


def _check(
    *,
    key: str,
    rule: str,
    inputs: dict[str, Any],
    formula: str,
    impact: float,
    compliant: bool,
    verdict: str,
    explanation: str,
    outputs: dict[str, Any] | None = None,
) -> GuardrailCheck:
    return GuardrailCheck(
        key=key,
        rule=rule,
        inputs=inputs,
        formula=formula,
        impact_usd=round(float(impact), 2),
        compliant=compliant,
        verdict=verdict,
        explanation=explanation,
        outputs=outputs or {},
    )


def multi_region_gap() -> GuardrailCheck:
    gap = ACCOUNT_FACTS["multi_region_gap_usd"]
    return _check(
        key="multi_region_gap",
        rule="Unpriced architecture scope",
        inputs={"qbr_unbudgeted_infrastructure_usd": gap},
        formula="impact = QBR unbudgeted infrastructure estimate",
        impact=gap,
        compliant=False,
        verdict="UNPRICED",
        explanation=(
            "The RFP requires active-active multi-region failover. The QBR already "
            "estimated $400,000 of unbudgeted infrastructure for that topology and the "
            "RFP commercial section does not carry the cost."
        ),
        outputs={"cost_absorbed_by_fixed_fee_usd": gap},
    )


def cpi_rate_cap() -> GuardrailCheck:
    acv = ACCOUNT_FACTS["base_acv_usd"]
    msa = ACCOUNT_FACTS["msa_cpi_escalator"]
    cap = ACCOUNT_FACTS["legacy_rate_cap"]
    years = int(ACCOUNT_FACTS["contract_years"])
    annual_delta = acv * (msa - cap)
    impact = annual_delta * years
    return _check(
        key="cpi_rate_cap",
        rule="CPI escalator supersession",
        inputs={"base_acv_usd": acv, "msa_cpi": msa, "legacy_cap": cap, "years": years},
        formula="impact = ACV x (MSA CPI - legacy cap) x contract years",
        impact=impact,
        compliant=False,
        verdict="ERODES_REVENUE",
        explanation=(
            "The 2024 email addendum caps increases at 2% while the executed 2026 MSA "
            "applies a 5% CPI escalator. The 3-point delta compounds against the account."
        ),
        outputs={
            "annual_delta_usd": round(annual_delta, 2),
            "three_year_delta_usd": round(impact, 2),
            "effective_escalator_if_cap_honored": cap,
        },
    )


def go_live_sla() -> GuardrailCheck:
    approval_days = int(ACCOUNT_FACTS["security_approval_days_last_project"])
    go_live_days = int(ACCOUNT_FACTS["rfp_go_live_days"])
    day_cost = ACCOUNT_FACTS["delay_day_cost_usd"]
    gap = max(0, approval_days - go_live_days)
    impact = gap * day_cost
    return _check(
        key="go_live_sla",
        rule="Delivery feasibility",
        inputs={
            "last_vpc_approval_days": approval_days,
            "rfp_go_live_days": go_live_days,
            "standby_cost_per_day_usd": day_cost,
        },
        formula="impact = max(0, VPC approval days - go-live days) x standby $/day",
        impact=impact,
        compliant=False,
        verdict="INFEASIBLE",
        explanation=(
            "VPC production access took 90 days on the last project and the postmortem "
            "recommends 120 days. The RFP requires go-live in 60 days, leaving a 30-day "
            "gap before application deployment even starts."
        ),
        outputs={"gap_days": gap, "postmortem_recommended_days": 120},
    )


def margin_floor() -> GuardrailCheck:
    floor = get_settings().margin_floor
    list_price = ACCOUNT_FACTS["expansion_list_annual_usd"]
    cost = ACCOUNT_FACTS["expansion_delivery_cost_usd"]
    discount = ACCOUNT_FACTS["rfp_discount"]
    credits = ACCOUNT_FACTS["sla_credits_outstanding_usd"]

    discounted = list_price * (1 - discount)
    revenue = discounted - credits
    margin_dollars = revenue - cost
    margin_pct = margin_dollars / revenue if revenue else 0.0
    floor_dollars = floor * revenue
    shortfall = max(0.0, floor_dollars - margin_dollars)
    required_revenue = cost / (1 - floor) if floor < 1 else revenue
    max_discount = 1 - (required_revenue + credits) / list_price

    return _check(
        key="margin_floor",
        rule="Gross margin floor",
        inputs={
            "expansion_list_annual_usd": list_price,
            "delivery_cost_usd": cost,
            "rfp_discount": discount,
            "sla_credits_applied_usd": credits,
            "margin_floor": floor,
        },
        formula=(
            "revenue = list x (1 - discount) - credits; margin = (revenue - cost) / revenue; "
            "shortfall = floor x revenue - (revenue - cost)"
        ),
        impact=shortfall,
        compliant=margin_pct >= floor,
        verdict="BELOW_FLOOR" if margin_pct < floor else "WITHIN_FLOOR",
        explanation=(
            "The 30% RFP discount plus $124,000 of SLA credits produces a margin below "
            "the 32% floor. The package requires VP Sales and CFO approval with a "
            "remediation plan."
        ),
        outputs={
            "revenue_after_discount_and_credits_usd": round(revenue, 2),
            "margin_dollars_usd": round(margin_dollars, 2),
            "gross_margin_pct": round(margin_pct, 6),
            "floor_margin_dollars_usd": round(floor_dollars, 2),
            "margin_shortfall_usd": round(shortfall, 2),
            "max_discount_to_hold_floor_pct": round(max_discount, 6),
        },
    )


def uptime_overcommit() -> GuardrailCheck:
    impact = ACCOUNT_FACTS["uptime_staffing_cost_usd"]
    return _check(
        key="uptime_overcommit",
        rule="SLA and security staffing",
        inputs={
            "rfp_availability": 0.9999,
            "msa_availability": 0.9995,
            "annual_staffing_cost_usd": impact,
        },
        formula="impact = 24x7 SOC staffing + additional-nines engineering cost",
        impact=impact,
        compliant=False,
        verdict="UNPRICED_OBLIGATION",
        explanation=(
            "The RFP asks for 99.99% availability and MGL security requires 24x7 SOC "
            "coverage. The MSA commits to 99.95% and CO-03 explicitly excludes 24x7 "
            "security staffing, so the obligation is unpriced."
        ),
        outputs={"availability_gap_nines": 0.0004, "soc_coverage": "24x7 required"},
    )


def legacy_rate_overage() -> GuardrailCheck:
    legacy = ACCOUNT_FACTS["legacy_data_engineer_rate"]
    current = ACCOUNT_FACTS["msa_data_engineer_rate"]
    hours = ACCOUNT_FACTS["migration_overage_hours"]
    delta = current - legacy
    impact = delta * hours
    return _check(
        key="legacy_rate_overage",
        rule="Rate card supersession",
        inputs={"legacy_rate_usd": legacy, "msa_2026_rate_usd": current, "overage_hours": hours},
        formula="impact = (2026 rate - 2024 rate) x overage hours",
        impact=impact,
        compliant=False,
        verdict="UNDERBILLED",
        explanation=(
            "SOW-02 references the 2024 Rate Card for overage, but MSA §5.4 supersedes all "
            "prior rate cards for invoices issued on or after the 2026 Effective Date."
        ),
        outputs={
            "rate_delta_usd": delta,
            "underbilled_usd": round(impact, 2),
        },
    )


def invalid_volume_discount() -> GuardrailCheck:
    value = ACCOUNT_FACTS["co3_value_usd"]
    discount = ACCOUNT_FACTS["invalid_volume_discount"]
    impact = value * discount
    return _check(
        key="invalid_volume_discount",
        rule="Discount authority",
        inputs={"co3_value_usd": value, "applied_discount": discount},
        formula="impact = Change Order value x unapproved discount",
        impact=impact,
        compliant=False,
        verdict="UNAPPROVED_DISCOUNT",
        explanation=(
            "CO-03 applies the 2024 automatic volume discount. The 2026 MSA prohibits "
            "automatic volume discounts and requires written Deal Desk approval."
        ),
        outputs={"approved_discount": 0.0, "unbilled_usd": round(impact, 2)},
    )


def qbr_uptime_overcommit() -> GuardrailCheck:
    impact = ACCOUNT_FACTS["qbr_overcommit_exposure_usd"]
    return _check(
        key="qbr_uptime_overcommit",
        rule="Executive commitment above contract",
        inputs={"qbr_target_availability": 0.9999, "msa_availability": 0.9995},
        formula="impact = engineering + incident response exposure estimate",
        impact=impact,
        compliant=False,
        verdict="OVERCOMMITTED",
        explanation=(
            "The QBR makes an executive commitment to 99.99% availability before "
            "engineering has priced the additional nines."
        ),
        outputs={"exposure_usd": impact},
    )


def goodwill_credit() -> GuardrailCheck:
    impact = ACCOUNT_FACTS["goodwill_credits_usd"]
    return _check(
        key="goodwill_credit",
        rule="SLA credit reservation and renewal netting",
        inputs={"goodwill_credits_usd": impact, "deal_desk_approval": False},
        formula="impact = goodwill credits applied to renewal without approval",
        impact=impact,
        compliant=False,
        verdict="UNRESERVED_CREDIT",
        explanation=(
            "$40,000 of goodwill credits were granted outside the SLA cap and are being "
            "netted against the renewal without the Deal Desk approval required by MSA §8.4."
        ),
        outputs={"reserved_usd": 0.0, "unreserved_usd": impact},
    )


def support_hours_rollover() -> GuardrailCheck:
    hours = ACCOUNT_FACTS["support_hours_claimed"]
    rate = ACCOUNT_FACTS["msa_support_rate"]
    impact = hours * rate
    return _check(
        key="support_hours_rollover",
        rule="Support-hour rollover",
        inputs={"claimed_unused_hours": hours, "support_rate_usd": rate},
        formula="impact = claimed unused hours x support rate",
        impact=impact,
        compliant=False,
        verdict="DISPUTED_EXPOSURE",
        explanation=(
            "The MSA says included support hours expire annually, but the client claims "
            "1,150 unused hours. Conceding the rollover costs $189,750 at the support rate."
        ),
        outputs={"contractual_rollover_hours": 0, "exposure_usd": round(impact, 2)},
    )


RULES: dict[str, Callable[[], GuardrailCheck]] = {
    "multi_region_gap": multi_region_gap,
    "cpi_rate_cap": cpi_rate_cap,
    "go_live_sla": go_live_sla,
    "margin_floor": margin_floor,
    "uptime_overcommit": uptime_overcommit,
    "legacy_rate_overage": legacy_rate_overage,
    "invalid_volume_discount": invalid_volume_discount,
    "qbr_uptime_overcommit": qbr_uptime_overcommit,
    "goodwill_credit": goodwill_credit,
    "support_hours_rollover": support_hours_rollover,
}

RULE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "multi_region_gap": ("active-active", "multi-region", "multi region", "failover"),
    "cpi_rate_cap": ("cpi", "rate cap", "escalator", "2% cap", "rate increase"),
    "go_live_sla": ("go-live", "go live", "60-day", "60 day", "vpc access", "onboarding"),
    "margin_floor": ("margin floor", "32%", "gross margin", "sla credit", "discount"),
    "uptime_overcommit": ("99.99", "uptime", "availability", "24x7 security", "soc coverage"),
    "legacy_rate_overage": ("2024 rate card", "legacy rate", "overage", "rate card"),
    "invalid_volume_discount": ("volume discount", "12% discount", "discount"),
    "qbr_uptime_overcommit": ("targeting 99.99", "executive commitment", "qbr"),
    "goodwill_credit": ("goodwill", "renewal netting", "netting", "sla credit"),
    "support_hours_rollover": ("support hours", "roll over", "rollover", "1,150"),
}


def run_guardrail(key: str) -> GuardrailCheck:
    if key not in RULES:
        raise KeyError(f"Unknown guardrail rule: {key}")
    return RULES[key]()


def run_all_guardrails() -> list[GuardrailCheck]:
    return [RULES[key]() for key in RULES]


def match_guardrails(text: str) -> list[GuardrailCheck]:
    """Best-effort deterministic matching for live LLM findings."""
    haystack = text.lower()
    matched: list[GuardrailCheck] = []
    for key, keywords in RULE_KEYWORDS.items():
        if any(keyword in haystack for keyword in keywords):
            matched.append(RULES[key]())
    matched.sort(key=lambda check: check.impact_usd, reverse=True)
    return matched
