import test from "node:test";
import assert from "node:assert/strict";
import {
  auditLogSourceLabel,
  countByFilter,
  filterFindings,
  hitlReason,
  isBlueprintReady,
  isHitlFinding,
  isPublicMode,
  summarizeKpis,
} from "./logic.js";

function finding(overrides = {}) {
  return {
    id: "GD-01",
    title: "Example",
    category: "scope_creep",
    severity: "high",
    summary: "",
    estimated_margin_impact_usd: 50000,
    confidence_score: 0.9,
    access_level: "seller",
    route: "deal_summary",
    citations: [],
    status: "pending",
    ...overrides,
  };
}

test("HITL routing triggers below 0.80 confidence", () => {
  assert.equal(isHitlFinding(finding({ confidence_score: 0.79 })), true);
  assert.equal(isHitlFinding(finding({ confidence_score: 0.8 })), false);
});

test("HITL routing triggers at or above $100,000 margin impact", () => {
  assert.equal(isHitlFinding(finding({ estimated_margin_impact_usd: 100000 })), true);
  assert.equal(isHitlFinding(finding({ estimated_margin_impact_usd: 99999.99 })), false);
  assert.equal(isHitlFinding(finding({ estimated_margin_impact_usd: null, confidence_score: 0.95 })), false);
});

test("hitlReason names every triggered threshold", () => {
  assert.equal(
    hitlReason(finding({ confidence_score: 0.72, estimated_margin_impact_usd: 250000 })),
    "confidence 0.72 < 0.80; margin impact $250,000 >= $100,000",
  );
  assert.equal(hitlReason(finding({ confidence_score: 0.9, estimated_margin_impact_usd: 33600 })), "manual review");
});

test("filterFindings and countByFilter split routes", () => {
  const findings = [
    finding({ id: "A", route: "deal_summary" }),
    finding({ id: "B", route: "hitl_deal_desk" }),
    finding({ id: "C", route: "hitl_deal_desk" }),
  ];
  assert.deepEqual(countByFilter(findings), { all: 3, summary: 1, hitl: 2 });
  assert.deepEqual(filterFindings(findings, "hitl").map((item) => item.id), ["B", "C"]);
  assert.deepEqual(filterFindings(findings, "summary").map((item) => item.id), ["A"]);
  assert.equal(filterFindings(findings, "all").length, 3);
});

test("summarizeKpis matches the seller-view demo figures", () => {
  const findings = [
    finding({ id: "GD-01", category: "scope_creep", estimated_margin_impact_usd: 400000, route: "hitl_deal_desk" }),
    finding({ id: "GD-03", category: "delivery_risk", estimated_margin_impact_usd: 90000, route: "deal_summary" }),
    finding({ id: "GD-05", category: "compliance_gap", estimated_margin_impact_usd: 250000, route: "hitl_deal_desk", status: "approved" }),
    finding({ id: "GD-06", category: "margin_leakage", estimated_margin_impact_usd: 33600, route: "deal_summary", status: "rejected" }),
  ];
  assert.deepEqual(summarizeKpis(findings), {
    marginAtRisk: 773600,
    deliveryTraps: 3,
    hitlPending: 1,
    approved: 1,
  });
});

test("public mode is read from meta.public_mode only", () => {
  assert.equal(isPublicMode(null), false);
  assert.equal(isPublicMode({ public_mode: false }), false);
  assert.equal(isPublicMode({ public_mode: true }), true);
});

test("blueprint is handoff-ready only when at least one finding is approved", () => {
  assert.equal(isBlueprintReady(null), false);
  assert.equal(isBlueprintReady({ approved_findings: [] }), false);
  assert.equal(isBlueprintReady({ approved_findings: [{ id: "GD-02" }] }), true);
});

test("audit log source labels describe the fallback order", () => {
  assert.equal(auditLogSourceLabel("runtime"), "Live runtime log");
  assert.equal(auditLogSourceLabel("seed"), "Seeded baseline (read-only fallback)");
  assert.equal(auditLogSourceLabel("empty"), "No entries");
});
