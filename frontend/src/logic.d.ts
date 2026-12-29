import type { DealFinding, DeliveryBlueprint, Meta } from "./api";

export type FindingFilter = "all" | "summary" | "hitl";

export interface FindingKpis {
  marginAtRisk: number;
  deliveryTraps: number;
  hitlPending: number;
  approved: number;
}

export const HITL_CONFIDENCE_THRESHOLD: number;
export const HITL_MARGIN_IMPACT_THRESHOLD_USD: number;

export function isHitlFinding(finding: DealFinding): boolean;
export function hitlReason(finding: DealFinding): string;
export function countByFilter(findings: DealFinding[]): Record<FindingFilter, number>;
export function filterFindings(findings: DealFinding[], filter: FindingFilter): DealFinding[];
export function summarizeKpis(findings: DealFinding[]): FindingKpis;
export function isPublicMode(meta: Meta | null): boolean;
export function isBlueprintReady(blueprint: DeliveryBlueprint | null): boolean;
export function auditLogSourceLabel(source: string): string;
