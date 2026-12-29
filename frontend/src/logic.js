// Pure presentation logic shared by the UI and the Node test suite.
// Kept as plain ESM JavaScript so `node --test` can import it directly.

export const HITL_CONFIDENCE_THRESHOLD = 0.8;
export const HITL_MARGIN_IMPACT_THRESHOLD_USD = 100000;

export function isHitlFinding(finding) {
  const impact = finding.estimated_margin_impact_usd;
  return (
    finding.confidence_score < HITL_CONFIDENCE_THRESHOLD ||
    (impact !== null && impact !== undefined && impact >= HITL_MARGIN_IMPACT_THRESHOLD_USD)
  );
}

export function hitlReason(finding) {
  const reasons = [];
  if (finding.confidence_score < HITL_CONFIDENCE_THRESHOLD) {
    reasons.push(
      `confidence ${finding.confidence_score.toFixed(2)} < ${HITL_CONFIDENCE_THRESHOLD.toFixed(2)}`,
    );
  }
  const impact = finding.estimated_margin_impact_usd;
  if (impact !== null && impact !== undefined && impact >= HITL_MARGIN_IMPACT_THRESHOLD_USD) {
    reasons.push(
      `margin impact $${Math.round(impact).toLocaleString("en-US")} >= $${HITL_MARGIN_IMPACT_THRESHOLD_USD.toLocaleString("en-US")}`,
    );
  }
  return reasons.length ? reasons.join("; ") : "manual review";
}

export function countByFilter(findings) {
  return {
    all: findings.length,
    summary: findings.filter((item) => item.route === "deal_summary").length,
    hitl: findings.filter((item) => item.route === "hitl_deal_desk").length,
  };
}

export function filterFindings(findings, filter) {
  if (filter === "summary") return findings.filter((item) => item.route === "deal_summary");
  if (filter === "hitl") return findings.filter((item) => item.route === "hitl_deal_desk");
  return findings;
}

export function summarizeKpis(findings) {
  const deliveryCategories = ["scope_creep", "delivery_risk", "compliance_gap"];
  return {
    marginAtRisk: findings.reduce(
      (sum, item) => sum + (item.estimated_margin_impact_usd ?? 0),
      0,
    ),
    deliveryTraps: findings.filter((item) => deliveryCategories.includes(item.category)).length,
    hitlPending: findings.filter(
      (item) => item.route === "hitl_deal_desk" && item.status === "pending",
    ).length,
    approved: findings.filter((item) => item.status === "approved").length,
  };
}

export function isPublicMode(meta) {
  return Boolean(meta && meta.public_mode);
}

export function isBlueprintReady(blueprint) {
  return Boolean(
    blueprint && Array.isArray(blueprint.approved_findings) && blueprint.approved_findings.length > 0,
  );
}

export function auditLogSourceLabel(source) {
  if (source === "runtime") return "Live runtime log";
  if (source === "seed") return "Seeded baseline (read-only fallback)";
  return "No entries";
}
