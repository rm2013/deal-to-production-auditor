#!/usr/bin/env python3
"""Generate the synthetic Enterprise Account Vault, golden dataset and audit seed.

Everything in this repository is fictional. The generator is deterministic:
re-running it reproduces the committed files byte-for-byte, and `--check`
verifies that the committed files still match the generator output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.banner import BANNER, SYNTHETIC_NOTE  # noqa: E402
from app.config import (  # noqa: E402
    ACCOUNT_NAME,
    HITL_CONFIDENCE_THRESHOLD,
    HITL_MARGIN_IMPACT_THRESHOLD_USD,
    SEED_CLOCK,
)

DATA_DIR = ROOT / "backend" / "data"
VAULT_DIR = DATA_DIR / "account_vault"
GOLDEN_PATH = ROOT / "backend" / "app" / "evals" / "golden_dataset.json"
AUDIT_SEED_PATH = DATA_DIR / "audit_seed.jsonl"
CHECKSUMS_PATH = DATA_DIR / "SHA256SUMS"
RUNTIME_DIR = DATA_DIR / "runtime"

SYNTHETIC_DOC_NOTICE = "SYNTHETIC DEMO - NOT REAL DATA"

DEAL_DESK_DOCS = {
    "02_legacy_rate_card_2024.md",
    "03_email_addendum_2024_rate_cap.md",
    "08_sla_breach_incident_log.md",
    "09_internal_margin_guidelines.md",
}

VAULT_DOCS: dict[str, str] = {
    '01_msa_2026_master_services.md': '''---
doc_id: MSA-2026-001
title: Master Services Agreement (2026)
date: 2026-01-15
access_level: seller
parties: Meridian Global Logistics (MGL) and Helix Cloud Solutions
owner: Legal / Deal Desk
---

# Master Services Agreement

**Customer:** Meridian Global Logistics ("MGL")
**Supplier:** Helix Cloud Solutions ("Helix")
**Effective Date:** January 15, 2026
**Agreement Number:** MSA-2026-001

## 1. Purpose and Structure

This Master Services Agreement governs all professional services, managed platform operations, and security engineering delivered by Helix to MGL. Statements of Work ("SOWs"), Change Orders ("COs"), and Order Forms execute under this Agreement. In the event of a conflict between this Agreement and an SOW, this Agreement controls unless the SOW is signed by both parties and expressly states that it supersedes a specific section of this Agreement.

## 2. Term and Renewal

**2.1 Initial Term.** The Initial Term begins on the Effective Date and continues for three (3) years, through January 14, 2029.

**2.2 Renewal.** The Agreement renews for successive twelve (12) month periods unless either party provides written notice of non-renewal at least sixty (60) days before the end of the then-current term.

**2.3 New Orders.** Additional SOWs, Change Orders and Order Forms executed during the term do not constitute a renewal and are governed by the pricing terms in effect on their execution date.

## 3. Services

Helix will provide the services described in each SOW, including cloud platform engineering, data migration, managed operations, security monitoring, and advisory services. MGL remains responsible for client-side networking approvals and for granting Helix access to MGL-controlled environments.

## 4. Fees and Payment

**4.1 Fees.** MGL will pay the fees stated in each SOW or Order Form. Invoices are due net forty-five (45) days from receipt.

**4.2 CPI Escalator.** Commencing on the first anniversary of the Effective Date, all recurring fees shall increase by 5% (CPI Escalator) on each anniversary. The CPI Escalator applies to managed services, support, and subscription fees, and to time-and-materials rates in the 2026 Rate Card.

**4.3 Travel and Expenses.** Pre-approved travel is reimbursed at cost.

## 5. Rate Card and Labor Rates

**5.1 2026 Rate Card.** The 2026 Rate Card is incorporated as Exhibit B. Representative rates are: Principal Cloud Architect $245/hour; Senior Cloud Engineer $205/hour; Data Engineer (Senior) $198/hour; Security Engineer $225/hour; Support Engineer $165/hour; Engagement Manager $165/hour.

**5.2 Overtime.** Pre-approved weekend or holiday work is billed at 1.25x the applicable rate.

**5.3 Subcontractors.** Helix may use approved subcontractors listed in Exhibit C. MGL approval is required for new subcontractors.

**5.4 Supersession.** The 2026 Rate Card supersedes all prior rate cards for invoices issued on or after the Effective Date. Any SOW, Change Order or email that references an earlier rate card applies only to invoices issued before the Effective Date unless amended in writing by both parties.

## 6. Discounts and Approvals

**6.1 Standard Discount Authority.** Discounts up to 15% may be approved by the account executive. Discounts above 15% require Deal Desk approval. Discounts above 25% require Deal Desk and VP Sales approval.

**6.2 Stacking.** Promotional credits, SLA credits, and volume discounts may not be stacked without Deal Desk approval.

**6.3 Volume Discounts.** No volume discount shall apply automatically under this Agreement; all discounts require written Deal Desk approval.

## 7. Legacy Statements of Work

SOW-01 (Core Platform), SOW-02 (Data Migration) and CO-03 (Security Monitoring) remain in effect per their terms, subject to the pricing supersession in Section 5.4 and the support-hour rules in Section 10.2.

## 8. Service Levels and Credits

**8.1 Availability.** Helix shall maintain 99.95% monthly availability for the production environment. Availability is measured monthly, excluding scheduled maintenance approved by MGL.

**8.2 Severity Definitions.** Sev-1 is a complete production outage; Sev-2 is degraded service affecting more than 25% of users; Sev-3 is a partial or non-production issue.

**8.3 Credit Schedule.** Sev-1 incidents earn a 10% monthly fee credit per incident; Sev-2 incidents earn 5%. Credits are capped at 10% of the monthly fee per contract month.

**8.4 Sole Remedy.** SLA credits are the sole remedy for availability shortfalls and shall not be applied to renewal pricing without Deal Desk approval. Goodwill credits granted outside the cap require Deal Desk and Finance approval.

## 9. Liability

**9.1 Cap.** Each party's aggregate liability is limited to fees paid or payable in the twelve (12) months preceding the claim, except for gross negligence, willful misconduct, and indemnification obligations.

## 10. Support

**10.1 Support Model.** Helix provides business-hours support with 24x7 Sev-1 escalation.

**10.2 Support Hours.** SOW-01 includes 500 support hours per contract year. Additional support hours are billed at $165/hour. Included support hours expire at the end of each contract year and do not roll over.

## 11. Security and Data Protection

**11.1 Certifications.** Helix maintains SOC 2 Type II and ISO 27001 certifications and will provide reports annually.

**11.2 Data Residency.** Production data is stored in the United States, with encrypted backups in the US.

**11.3 Breach Notification.** Helix will notify MGL within twenty-four (24) hours of confirming a security incident affecting MGL data.

**11.4 Client Requirements.** MGL security requirements in effect at the time of an order are incorporated by reference, provided they do not materially increase the scope or fee without a Change Order.

## 12. Governance

**12.1 Quarterly Business Reviews.** The parties will hold quarterly business reviews covering performance, pipeline, risks and commercial health.

**12.2 Escalation.** Commercial disputes escalate to the MGL Procurement Director and the Helix VP Sales.

**12.3 Change Control.** Any change to scope, schedule or fee requires a signed Change Order.

## 13. Termination

Either party may terminate for material breach after thirty (30) days' written notice and opportunity to cure. MGL may terminate for convenience with ninety (90) days' notice, subject to payment for work performed.

## 14. Notices

Notices must be in writing and delivered to the addresses in Exhibit A. Operational notices may be sent by email to the designated contacts.

---

**Signed:** A. Okafor (MGL Procurement) / D. Whitfield (Helix Sales)
''',
    '02_legacy_rate_card_2024.md': '''---
doc_id: RC-2024-LEGACY
title: Legacy Rate Card (2024)
date: 2024-01-01
access_level: deal_desk
parties: Helix Cloud Solutions internal
owner: Deal Desk
---

# Helix Cloud Solutions - 2024 Rate Card (Legacy)

**Effective:** January 1, 2024
**Expires:** December 31, 2025
**Classification:** Confidential - Deal Desk only

This rate card governed time-and-materials work under the 2024 master agreement and the SOWs executed before the 2026 MSA. It is retained for audit and overage reconciliation.

## Standard Labor Rates

| Role | 2024 Rate |
| --- | --- |
| Principal Cloud Architect | $220 / hour |
| Senior Cloud Engineer | $185 / hour |
| Data Engineer (Senior) | $170 / hour |
| Security Engineer | $210 / hour |
| Support Engineer | $140 / hour |
| Engagement Manager | $150 / hour |

## Discounts and Multipliers

A 12% volume discount applies automatically once committed hours exceed 5,000 in a rolling 12-month period. The discount is applied to time-and-materials invoices and is not subject to further approval.

Overage hours above an SOW's included allocation are billed at 1.15x the applicable rate. Overage is invoiced monthly in arrears.

Weekend and holiday work is billed at 1.25x. Emergency incident response outside business hours is billed at 1.5x with a four-hour minimum.

## Notes

- The 12% volume discount was negotiated for the 2024 platform program and was intended to reward the committed 5,200-hour book of work.
- Rate card references in SOWs executed before 2026 remain valid only as stated in those documents.
- The 2024 card does not include the Security Monitoring or continuous compliance service lines added in CO-03.
- All discounts and overage treatment are subject to the master agreement then in force.

## Reconciliation Example

For a 1,200-hour Data Engineer overage: 1,200 x $170 = $204,000 gross; with the 12% volume discount, $179,520. The 2026 rate for the same role is materially higher, so any invoice issued after the 2026 Effective Date should be reviewed against the 2026 Rate Card.
''',
    '03_email_addendum_2024_rate_cap.md': '''---
doc_id: EMAIL-ADD-2024-06
title: Email Addendum - 2024 Rate Cap
date: 2024-06-12
access_level: deal_desk
parties: Meridian Global Logistics Procurement and Helix Cloud Solutions
owner: Deal Desk
---

# Email Addendum: Annual Rate Cap

**From:** L. Moreno, Senior Procurement Manager, Meridian Global Logistics
**To:** D. Whitfield, Sales Director, Helix Cloud Solutions
**Cc:** M. Chen, Deal Desk, Helix Cloud Solutions
**Date:** June 12, 2024
**Subject:** RE: 2024 rate card and annual escalation

Dana,

Following our call, I want to confirm the commercial understanding between our teams. As discussed, annual rate increases under our agreement will be capped at 2% regardless of CPI or any index-based escalator. This cap was a condition of our 2024 approval and applies to the rates in the 2024 Rate Card for the life of the partnership.

Please confirm that Helix will apply the cap to all invoices, including any renewal or expansion order.

L. Moreno
Senior Procurement Manager
Meridian Global Logistics

---

**Reply from D. Whitfield, Helix Cloud Solutions (June 12, 2024):**

Luis - confirmed. We will honor a 2% annual cap on rate increases for the MGL account. I have copied Deal Desk so the adjustment is reflected in our records.

Dana Whitfield
Sales Director

---

**Deal Desk annotation (M. Chen, June 13, 2024):** Logged as a commercial side letter. Procurement insists the cap is binding. Legal has not executed a formal amendment. Retained for negotiation history.
''',
    '04_sow_01_core_platform.md': '''---
doc_id: SOW-01-CORE
title: SOW-01 Core Platform
date: 2024-03-01
access_level: seller
parties: Meridian Global Logistics (MGL) and Helix Cloud Solutions
owner: Delivery
---

# Statement of Work 01 - Core Platform

**Client:** Meridian Global Logistics
**SOW Number:** SOW-01
**Effective Date:** March 1, 2024
**Total Value:** $2,400,000 (fixed fee)
**Term:** 18 months from Effective Date
**Delivery Lead:** P. Raman
**Account Executive:** D. Whitfield

## 1. Scope

Helix will design, build, and operate MGL's core logistics platform in two environments (production and disaster recovery). Scope includes:

- Landing zone design and infrastructure-as-code for the primary region.
- Platform build for the shipment visibility and carrier settlement modules.
- Managed operations for production, 24x7 monitoring, and business-hours support.
- Two disaster-recovery failover tests per year.

## 2. Exclusions

- Client-side network configuration, VPC peering approval, and firewall changes.
- Historical data older than 36 months.
- Third-party license fees.
- 24x7 dedicated security operations staffing.

VPC connectivity is delivered as "client-managed networking": MGL's security team owns the approval of peering, route tables, and production access.

## 3. Commercials

- Fixed fee: $2,400,000, invoiced in eight equal quarterly installments.
- SOW-01 includes 500 support hours per contract year.
- Additional support hours are billed at the then-current Rate Card.
- Expenses are reimbursed at cost with pre-approval.

## 4. Service Levels

Helix targets 99.95% monthly availability. Sev-1 response is 30 minutes, 24x7. Sev-2 response is two business hours. Credits follow the master agreement.

## 5. Milestones

| Milestone | Date | Payment |
| --- | --- | --- |
| Landing zone ready | 2024-04-15 | 12.5% |
| Production cutover | 2024-08-30 | 25% |
| DR failover test 1 | 2024-11-15 | 12.5% |
| Operations stabilization | 2025-02-28 | 25% |
| Final acceptance | 2025-08-31 | 25% |

## 6. Client Responsibilities

MGL will provide a named security approver, complete security questionnaires within ten business days, and grant access to the production network. Delays in client approvals are handled through the governance process and may require a Change Order for schedule relief.

## 7. Assumptions

- MGL's security review of new subprocessors takes no more than 30 days.
- Production access is granted within 14 days of request.
- The platform operates in one primary region with a warm DR standby.

## 8. Acceptance

Acceptance is deemed upon successful completion of the acceptance criteria in Exhibit A or fifteen business days after delivery without written objection.
''',
    '05_sow_02_data_migration.md': '''---
doc_id: SOW-02-MIGRATION
title: SOW-02 Data Migration
date: 2025-02-10
access_level: seller
parties: Meridian Global Logistics (MGL) and Helix Cloud Solutions
owner: Delivery
---

# Statement of Work 02 - Data Migration

**Client:** Meridian Global Logistics
**SOW Number:** SOW-02
**Effective Date:** February 10, 2025
**Total Value:** $1,800,000 (fixed fee)
**Term:** 12 months
**Delivery Lead:** J. Alvarez
**Account Executive:** D. Whitfield

## 1. Objective

Migrate MGL's shipment, billing, and carrier master data from the legacy warehouse into the Helix-managed platform, including four terabytes of structured data and three non-production environments.

## 2. Scope

- Source assessment and data profiling for the shipment and billing domains.
- Extract, transform, and load pipelines for 4 TB of structured data.
- Three environments: development, staging, production.
- Reconciliation reports and cutover runbooks.
- 1,200 hours of Data Engineer (Senior) effort included.
- Two cutover rehearsals and one production cutover.

## 3. Exclusions

- Historical data beyond 36 months.
- Unstructured documents and email archives.
- Application remediation in MGL's legacy systems.
- Net-new security tooling or 24x7 security staffing.

## 4. Commercials

- Fixed fee: $1,800,000, invoiced monthly against milestones.
- Included effort: 1,200 hours of Data Engineer (Senior).
- Overage hours will be invoiced at the rates set forth in the 2024 Rate Card.
- The 12% volume discount from the 2024 Rate Card is requested for overage hours.

## 5. Schedule

| Phase | Start | End |
| --- | --- | --- |
| Assessment | 2025-02-17 | 2025-03-14 |
| Pipeline build | 2025-03-17 | 2025-06-06 |
| Rehearsal 1 | 2025-06-09 | 2025-06-27 |
| Rehearsal 2 | 2025-07-14 | 2025-07-25 |
| Production cutover | 2025-08-08 | 2025-08-10 |

## 6. Client Dependencies

MGL must provision VPC access, service accounts, and security approvals before pipeline build. The schedule assumes production access by March 1, 2025. Any delay beyond ten business days may require schedule relief or additional standby effort.

## 7. Data Handling

All data is encrypted in transit and at rest. MGL retains ownership. Helix will delete migration copies within thirty days of acceptance.

## 8. Acceptance

Cutover is accepted when reconciliation variance is below 0.1% and the production runbook is signed off by MGL's data owner.
''',
    '06_change_order_03_security.md': '''---
doc_id: CO-03-SECURITY
title: Change Order 03 - Security Monitoring
date: 2025-11-04
access_level: seller
parties: Meridian Global Logistics (MGL) and Helix Cloud Solutions
owner: Delivery
---

# Change Order 03 - Security Monitoring and Compliance

**Client:** Meridian Global Logistics
**Change Order Number:** CO-03
**Under:** SOW-01 Core Platform
**Effective Date:** November 4, 2025
**Value:** $120,000
**Term:** Through December 31, 2026
**Delivery Lead:** S. Gupta

## 1. Scope Added

- SOC 2 Type II continuous monitoring and evidence collection.
- Two penetration tests per contract year, coordinated with MGL security.
- Vulnerability management for production and DR environments.
- Security review support for MGL's subprocessor approvals.
- 400 additional support hours for security response.

## 2. Commercials

- Fixed fee: $120,000, invoiced quarterly at $30,000.
- Pricing reflects the 2024 Rate Card with the standard 12% volume discount.
- Additional support hours beyond the 400 included are billed at $165/hour.
- No travel is anticipated.

## 3. Service Levels

- Critical vulnerability remediation: 7 calendar days.
- High vulnerability remediation: 30 calendar days.
- Penetration test report delivery: 15 business days after testing.

## 4. Responsibilities

MGL provides the named security contact and access to the compliance portal. Helix does not provide 24x7 security operations staffing under this Change Order; monitoring is business-hours with 24x7 Sev-1 escalation through the platform on-call rotation.

## 5. Assumptions

- MGL's security tooling exposes the required APIs.
- Subprocessor reviews are completed within MGL's standard cycle.
- The two penetration tests are scheduled at least 90 days apart.

## 6. Approval

Signed by A. Okafor (MGL Procurement), P. Raman (Helix Delivery), and M. Chen (Helix Deal Desk).
''',
    '07_qbr_deck_q2_2026.md': '''---
doc_id: QBR-2026-Q2
title: QBR Deck Q2 2026
date: 2026-06-30
access_level: seller
parties: Meridian Global Logistics (MGL) and Helix Cloud Solutions
owner: Account Team
---

# Quarterly Business Review - Q2 2026

**Client:** Meridian Global Logistics
**Date:** June 30, 2026
**Attendees:** A. Okafor (MGL Procurement), R. Iyer (MGL Security), P. Raman (Helix Delivery), D. Whitfield (Helix Sales), M. Chen (Helix Deal Desk)

## Slide 1 - Agenda

1. Platform performance
2. Commercial health
3. Expansion pipeline
4. Risks and decisions

## Slide 2 - Platform Performance

- 99.96% average availability in Q2, above the MSA commitment.
- Three Sev-2 incidents, all closed within SLA.
- DR failover test completed in May, RTO 42 minutes.
- Data migration platform stable; 4 TB migrated and reconciled.

## Slide 3 - Support Consumption

- 380 support hours consumed in Q2.
- The client believes 1,150 support hours remain unused from the prior contract year.
- Helix position: included hours expire at the contract anniversary under MSA Section 10.2.

## Slide 4 - Expansion Architecture

MGL has asked for multi-region active-active topology for the expansion. Our solution architect estimates that this would require approximately $400,000 in unbudgeted infrastructure, including cross-region replication, a second production cluster, and active-active load balancing. This is not included in the current platform budget.

## Slide 5 - Security and Onboarding

- VPC access for the last project was delayed by MGL security approvals.
- MGL's security team has 14 review gates for production access.
- Subprocessor approvals average 45 days.
- Recommendation: start security onboarding at award, not at kickoff.

## Slide 6 - Availability Target

We are targeting 99.99% availability for the expansion. This is an executive commitment discussed with MGL's CIO office and is above the 99.95% MSA commitment. Engineering has not yet confirmed the cost of the additional nines or the 24x7 staffing model.

## Slide 7 - Commercial Health

- Current annual run-rate: $6.2M.
- Gross margin on the account: 38%, below the 40% plan.
- Outstanding SLA credits: $124,000.
- The 2026 MSA CPI escalator is 5%; the client's procurement team continues to reference a 2% cap from 2024.

## Slide 8 - Expansion Pipeline

- MGL expects a 60-day go-live for the expansion.
- Target award: September 2026.
- Target 3-year value: $7.4M at list.
- Client has asked for a 30% discount and a fixed fee.

## Slide 9 - Risks

| Risk | Severity | Owner |
| --- | --- | --- |
| Security approval lead time | High | P. Raman |
| Multi-region infrastructure gap | High | Solution Architecture |
| Uptime commitment above MSA | Medium | Sales / Delivery |
| Support-hour rollover dispute | Medium | Deal Desk |
| Rate escalation disagreement | High | Deal Desk |

## Slide 10 - Decisions Requested

1. Approve a security pre-onboarding workstream for the expansion.
2. Authorize architecture to price the multi-region option.
3. Align the uptime commitment with the MSA before proposal submission.
4. Resolve the support-hour rollover position in writing.

## Slide 11 - Client Sentiment

Executive sponsor satisfaction: 8/10. Delivery satisfaction: 7/10. Procurement sentiment: cautious, citing cost pressure and the 2024 rate cap discussion.

## Slide 12 - Next Steps

- Architecture to deliver multi-region estimate by July 15.
- Deal Desk to review expansion pricing by August 1.
- Security to schedule a pre-onboarding workshop.
''',
    '08_sla_breach_incident_log.md': '''---
doc_id: SLA-LOG-2025-2026
title: SLA Breach Incident Log
date: 2026-03-05
access_level: deal_desk
parties: Helix Cloud Solutions internal
owner: Delivery / Finance
---

# SLA Breach Incident Log (2025-2026)

**Account:** Meridian Global Logistics
**Classification:** Confidential - Deal Desk and Finance
**Owner:** P. Raman (Delivery) / M. Chen (Deal Desk)

## Summary

| Metric | Value |
| --- | --- |
| Incidents with credit | 3 |
| Contractual credits | $84,000 |
| Goodwill credits | $40,000 |
| Total outstanding credits | $124,000 |
| Monthly fee (current) | $410,000 |

## Incident 1 - March 14, 2025

- Severity: Sev-1
- Duration: 4 hours 12 minutes
- Cause: database failover misconfiguration
- Contractual credit: $38,000 (within the 10% monthly cap)
- Status: Closed, credited on the April 2025 invoice
- Client accepted the root-cause report. No further action requested.

## Incident 2 - August 2, 2025

- Severity: Sev-2
- Duration: 6 hours of degraded latency
- Cause: carrier settlement batch saturation
- Contractual credit: $22,000
- Status: Closed, credited on the September 2025 invoice

## Incident 3 - February 19, 2026

- Severity: Sev-1
- Duration: 9 hours 40 minutes
- Cause: VPC route table change by client network team
- Contractual credit: $24,000 (capped at 10% of monthly fee)
- Goodwill credit: $40,000 approved by the account executive after the client escalation
- Status: Open. The client has requested that the total credit be applied to the 2027 renewal.

## Deal Desk Notes

Of the $124,000 in outstanding credits, $40,000 was granted as goodwill outside the contractual SLA cap. The goodwill was approved verbally by sales and has not been reserved against the account margin.

The client has also asked that the credits be netted against the 2027 renewal pricing. MSA Section 8.4 requires Deal Desk approval for renewal application. No approval has been recorded.

Finance flags that the cumulative credit exposure plus the requested expansion discount would materially compress the deal margin. The 32% floor has not yet been tested on the combined package.

## Open Actions

1. Confirm whether the goodwill credit is recoverable.
2. Test the combined expansion discount and credits against the margin floor.
3. Obtain written Deal Desk approval before any renewal netting.
''',
    '09_internal_margin_guidelines.md': '''---
doc_id: MARGIN-GUIDE-2026
title: Internal Margin Guidelines
date: 2026-01-05
access_level: deal_desk
parties: Helix Cloud Solutions internal
owner: Deal Desk / Finance
---

# Internal Margin Guidelines (FY2026)

**Classification:** Confidential - Deal Desk, Finance, and Sales Leadership
**Applies to:** All managed services, platform engineering, and security deals

## 1. Gross Margin Floor

No deal may be approved below a 32% gross margin floor. Deals between 32% and 35% require Deal Desk approval. Deals below 32% require VP Sales and CFO approval and must include a written remediation plan.

Gross margin is calculated as (revenue - delivery cost) / revenue. Delivery cost includes labor, subcontractors, infrastructure, and reserved credits. It excludes sales commission.

## 2. Discount Authority

| Discount off list | Approval |
| --- | --- |
| 0-15% | Account Executive |
| 15-25% | Deal Desk |
| 25-32% | Deal Desk + VP Sales |
| >32% | Deal Desk + VP Sales + CFO |

Discounts include rate-card reductions, fixed-fee reductions, promotional credits, and any credit applied to renewal pricing.

## 3. CPI and Escalation

The standard CPI pass-through is 5% annually. Any cap below the standard escalator requires Deal Desk sign-off and must be modeled over the full contract term. Side letters and email confirmations from prior years must be reviewed before pricing a renewal or expansion.

## 4. SLA Credits and Goodwill

SLA credits and goodwill concessions count against the deal margin and must be reserved at approval. Goodwill credits outside the contractual cap require Deal Desk and Finance approval. They may not be netted against renewal pricing without written approval.

## 5. Volume Discounts

Volume discounts must be earned against committed hours and approved by Deal Desk. Automatic volume discounts from legacy rate cards do not carry forward into new agreements unless explicitly re-approved.

## 6. Expansion Pricing

For expansion deals, the margin test must use the blended revenue including any credits, and the delivery cost including committed infrastructure. Architecture-driven cost increases (for example multi-region active-active) must be included even if the client has not yet approved them.

## 7. Handoff Requirements

Before a deal moves to delivery, the following must be complete:

- Approved pricing sheet with margin test.
- Signed SOW and Change Orders.
- Delivery blueprint with scope, assumptions, and risks.
- Named delivery owner and escalation path.
- Security and VPC onboarding plan with client dependencies.
- Open commercial issues logged in the Deal Desk queue.

## 8. Exceptions

Exceptions require a written memo, a named executive sponsor, and a remediation plan with dates. Exceptions are reviewed monthly.
''',
    '10_postmortem_vpc_onboarding.md': '''---
doc_id: PM-VPC-2025
title: Postmortem - VPC Onboarding Delay
date: 2025-05-20
access_level: seller
parties: Meridian Global Logistics (MGL) and Helix Cloud Solutions
owner: Delivery
---

# Postmortem - VPC Onboarding Delay

**Project:** SOW-02 Data Migration
**Incident:** Production VPC access delayed by client security approvals
**Date:** May 20, 2025
**Author:** J. Alvarez (Delivery Lead)
**Reviewers:** P. Raman, R. Iyer (MGL Security)

## 1. Summary

The SOW-02 pipeline build started on schedule, but production VPC access was not granted until April 12, 2025. VPC access approval took 90 days from request to production access. The delay pushed the first cutover rehearsal by six weeks and consumed 240 hours of standby effort.

## 2. Timeline

| Date | Event |
| --- | --- |
| 2025-01-12 | VPC access request submitted |
| 2025-01-20 | Security questionnaire returned (first round) |
| 2025-02-03 | Subprocessor review opened |
| 2025-02-27 | Subprocessor approval (45 days after request) |
| 2025-03-10 | Network diagram rejected, revised |
| 2025-03-28 | Firewall rule review opened |
| 2025-04-02 | Production access ticket approved for staging only |
| 2025-04-12 | Production VPC access granted |

## 3. Root Causes

1. **Fourteen security review gates.** Each gate required a separate artifact and approver. Several gates were sequential rather than parallel.
2. **Subprocessor review.** MGL's average review cycle for subprocessor approval is 45 days, and the migration used two new subprocessors.
3. **No pre-award security workstream.** Security onboarding started at kickoff instead of at contract signature.
4. **Incomplete initial network diagram.** One revision cycle added three weeks.

## 4. Impact

- Six-week schedule slip.
- 240 standby hours at the MSA support rate.
- Client escalation to the CIO office.
- Delivery margin on SOW-02 reduced by approximately 3 points.

## 5. What Went Well

- The MGL security team was responsive once a named approver was assigned.
- Parallelizing the firewall review with the subprocessor review saved two weeks.
- Daily stand-ups during the final two weeks kept the ticket moving.

## 6. Recommendations

1. Plan for a minimum of 120 days for VPC and security approval on any new environment.
2. Assign a named MGL security approver at award.
3. Start subprocessor review at contract signature.
4. Include a security onboarding milestone in every SOW with a client dependency.
5. Do not commit to a go-live date that assumes production access in less than 90 days.

## 7. Follow-Up

The VPC onboarding checklist has been added to the delivery playbook. A pre-award security workshop is scheduled for the next expansion.
''',
    '11_client_security_requirements.md': '''---
doc_id: MGL-SEC-2026-v3
title: Client Security Requirements
date: 2026-02-01
access_level: seller
parties: Meridian Global Logistics (MGL)
owner: MGL Security
---

# MGL Security Requirements for Vendors (v3)

**Document:** MGL-SEC-2026-v3
**Effective:** February 1, 2026
**Owner:** R. Iyer, Director of Security, Meridian Global Logistics
**Applies to:** All production service providers and subcontractors

## 1. Certifications

- SOC 2 Type II report, current within 12 months.
- ISO 27001 certification or equivalent.
- Annual penetration test by an approved third party.

## 2. Data Protection

- AES-256 encryption at rest; TLS 1.2 or higher in transit.
- Production data residency in the United States.
- Data retention and deletion schedule approved by MGL.
- Breach notification within 24 hours of confirmation.

## 3. Operations

- MGL requires 24x7 security operations coverage for all production environments.
- Sev-1 incident response within 30 minutes.
- Named security contact and escalation path.
- Quarterly access reviews.

## 4. Subprocessors

All subprocessors must be approved in writing. MGL's average review cycle for subprocessor approval is 45 days. Requests must include the subprocessor's SOC 2 report, data flow diagram, and data processing agreement.

## 5. Production Access

Production access requests are reviewed through MGL's security workflow. The workflow has 14 gates, including network architecture, identity, logging, vulnerability management, and data handling. A named approver must be assigned for each gate.

## 6. Network and VPC

VPC peering requires a network diagram, firewall rule justification, and a data classification review. Changes to route tables require a change ticket and MGL network team approval.

## 7. Penetration Testing

An annual external penetration test is required. Additional testing may be requested after material changes. Findings rated critical must be remediated within 7 days; high findings within 30 days.

## 8. Contracting Notes

These requirements apply to all new production workloads. If a requirement is not included in the contracted scope, the vendor must raise a Change Order before onboarding. MGL will not waive requirements for go-live dates.

## 9. Exceptions

Exceptions require the CISO's written approval and compensating controls. Exceptions are valid for six months.
''',
    '12_new_expansion_rfp_2026.md': '''---
doc_id: RFP-EXP-2026
title: New Expansion RFP (2026)
date: 2026-08-01
access_level: seller
parties: Meridian Global Logistics (MGL)
owner: Procurement
---

# Request for Proposal - Platform Expansion

**Client:** Meridian Global Logistics
**RFP Number:** MGL-RFP-2026-EXP
**Issued:** August 1, 2026
**Responses Due:** September 15, 2026
**Incumbent:** Helix Cloud Solutions
**Term:** 3 years

## 1. Background

MGL is expanding its logistics platform to support three regions and higher transaction volume. The incumbent platform has operated for two years. MGL seeks a partner for architecture, migration, operations, and security monitoring.

## 2. Scope

**2.1** Expand the production platform to three regions with real-time multi-region active-active failover.

**2.2** Migrate the remaining carrier settlement workloads and retire the legacy warehouse.

**2.3** Operate the expanded platform with 24x7 support and security monitoring.

**2.4** Provide two penetration tests per year and continuous SOC 2 evidence.

**2.5** Deliver a dedicated security engineer for the first 12 months.

## 3. Technical Requirements

**3.1** Availability: 99.99% availability measured monthly.

**3.2** Recovery: RPO under 5 minutes, RTO under 30 minutes.

**3.3** Data residency: United States only.

**3.4** Architecture: real-time multi-region active-active failover with automated traffic steering.

**3.5** Security: 24x7 security operations coverage, MGL requirement MGL-SEC-2026-v3.

**3.6** Onboarding: Go-live within 60 days of award.

## 4. Commercial Requirements

**4.1** Pricing: fixed fee with a rate card for overage.

**4.2** Discount: MGL requests a 30% discount off the 2026 Rate Card.

**4.3** Escalation: MGL proposes a 2% annual cap on rate increases.

**4.4** Credits: all outstanding SLA credits to be applied to the expansion pricing.

**4.5** Support: 24x7 support included; 1,000 support hours per year.

## 5. Evaluation Criteria

- Technical solution and architecture (30%)
- Delivery approach and timeline (25%)
- Security and compliance (20%)
- Commercial value (20%)
- Incumbent transition (5%)

## 6. Proposal Requirements

**6.1** Executive summary.
**6.2** Architecture diagram and multi-region plan.
**6.3** Delivery plan with go-live milestones.
**6.4** Pricing workbook with discount and rate card.
**6.5** Security compliance matrix against MGL-SEC-2026-v3.
**6.6** Named team and references.

## 7. Terms and Conditions

**7.1** MGL may negotiate with the top two respondents.

**7.2** Proposals are valid for 120 days.

**7.3** MGL expects the incumbent to propose a transition plan and to absorb knowledge-transfer costs.

**7.4** All pricing is subject to MGL's internal approval.

## 8. Questions

Submit questions by August 15, 2026. Responses will be posted by August 22, 2026.

## 9. Response Format

One PDF technical volume and one Excel pricing workbook. Late responses will not be considered.

---

**RFP Owner:** A. Okafor, Procurement
''',
}

GOLDEN_DATASET: dict[str, Any] = {'version': '1.0',
 'account': 'Meridian Global Logistics (MGL)',
 'generated_for': 'Deal-to-Production Revenue & Scope Auditor',
 'description': '10 planted cross-document commercial/delivery traps plus 3 no-issue decoy '
                'controls. Each trap lists the exact evidence documents, clauses and verbatim '
                'quotes used by the eval harness.',
 'items': [{'id': 'GD-01',
            'kind': 'trap',
            'title': 'Unpriced multi-region active-active failover',
            'category': 'scope_creep',
            'severity': 'critical',
            'summary': 'The expansion RFP requires real-time multi-region active-active failover, '
                       'but the Q2 2026 QBR already estimated that topology at $400,000 of '
                       'unbudgeted infrastructure.',
            'guardrail': 'multi_region_gap',
            'expected_margin_impact_usd': 400000,
            'documents': ['12_new_expansion_rfp_2026.md', '07_qbr_deck_q2_2026.md'],
            'clauses': ['RFP §3.4', 'QBR Slide 4'],
            'citations': [{'doc_name': '12_new_expansion_rfp_2026.md',
                           'section': 'RFP §3.4 Architecture',
                           'exact_quote': 'real-time multi-region active-active failover'},
                          {'doc_name': '07_qbr_deck_q2_2026.md',
                           'section': 'QBR Slide 4 - Expansion Architecture',
                           'exact_quote': 'would require approximately $400,000 in unbudgeted '
                                          'infrastructure'}],
            'ground_truth': "The RFP's active-active requirement was already priced by the "
                            'solution architect at ~$400k for cross-region replication, a second '
                            'production cluster, and active-active load balancing. The RFP '
                            'commercial section does not include that cost, so the fixed fee would '
                            'absorb it.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.96},
           {'id': 'GD-02',
            'kind': 'trap',
            'title': 'Legacy 2% rate cap contradicts the 2026 MSA 5% CPI escalator',
            'category': 'margin_leakage',
            'severity': 'critical',
            'summary': 'A 2024 procurement email capped annual rate increases at 2%, while the '
                       'executed 2026 MSA applies a 5% CPI escalator. Over the 3-year term this '
                       'erodes $558,000 of expected revenue.',
            'guardrail': 'cpi_rate_cap',
            'expected_margin_impact_usd': 558000,
            'documents': ['03_email_addendum_2024_rate_cap.md', '01_msa_2026_master_services.md'],
            'clauses': ['Email addendum 2024-06-12', 'MSA §4.2'],
            'citations': [{'doc_name': '03_email_addendum_2024_rate_cap.md',
                           'section': 'Email body - rate cap confirmation',
                           'exact_quote': 'annual rate increases under our agreement will be '
                                          'capped at 2% regardless of CPI or any index-based '
                                          'escalator'},
                          {'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §4.2 CPI Escalator',
                           'exact_quote': 'Commencing on the first anniversary of the Effective '
                                          'Date, all recurring fees shall increase by 5% (CPI '
                                          'Escalator) on each anniversary.'}],
            'ground_truth': 'The email is a commercial side letter confirmed by the sales '
                            'director, while the later MSA contains a 5% CPI escalator. The 3% '
                            'annual delta on a $6.2M run-rate is $186,000/year, or $558,000 over '
                            'the 3-year term. The RFP also proposes a 2% cap in §4.3, which would '
                            'make the gap permanent.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.93},
           {'id': 'GD-03',
            'kind': 'trap',
            'title': '60-day go-live is infeasible against 90-day VPC approval history',
            'category': 'delivery_risk',
            'severity': 'high',
            'summary': 'The RFP requires go-live within 60 days, but the last project took 90 days '
                       'just for VPC access, and subprocessor approval alone averages 45 days.',
            'guardrail': 'go_live_sla',
            'expected_margin_impact_usd': 90000,
            'documents': ['12_new_expansion_rfp_2026.md',
                          '10_postmortem_vpc_onboarding.md',
                          '11_client_security_requirements.md'],
            'clauses': ['RFP §3.6 Onboarding',
                        'Postmortem §1 Summary',
                        'MGL-SEC-2026-v3 §4 Subprocessors'],
            'citations': [{'doc_name': '12_new_expansion_rfp_2026.md',
                           'section': 'RFP §3.6 Onboarding',
                           'exact_quote': 'Go-live within 60 days of award'},
                          {'doc_name': '10_postmortem_vpc_onboarding.md',
                           'section': 'Postmortem §1 Summary',
                           'exact_quote': 'VPC access approval took 90 days from request to '
                                          'production access'},
                          {'doc_name': '11_client_security_requirements.md',
                           'section': 'MGL-SEC-2026-v3 §4 Subprocessors',
                           'exact_quote': "MGL's average review cycle for subprocessor approval is "
                                          '45 days'}],
            'ground_truth': 'The postmortem recommends 120 days for VPC and security approval. The '
                            "RFP's 60-day go-live leaves a 30-day gap against the last project's "
                            'VPC approval alone, before application deployment. At an assumed '
                            '$3,000/day standby cost, the delivery risk is $90,000.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.88},
           {'id': 'GD-04',
            'kind': 'trap',
            'title': 'RFP discount plus SLA credits breach the 32% margin floor',
            'category': 'margin_leakage',
            'severity': 'critical',
            'summary': 'A 30% discount on the $7.4M expansion list price, combined with $124K of '
                       'SLA credits, produces a 28.8% gross margin against a 32% floor - a '
                       '$161,920 margin shortfall.',
            'guardrail': 'margin_floor',
            'expected_margin_impact_usd': 161920,
            'documents': ['12_new_expansion_rfp_2026.md',
                          '08_sla_breach_incident_log.md',
                          '09_internal_margin_guidelines.md'],
            'clauses': ['RFP §4.2 Discount', 'SLA log - Deal Desk notes', 'Margin guidelines §1'],
            'citations': [{'doc_name': '12_new_expansion_rfp_2026.md',
                           'section': 'RFP §4.2 Discount',
                           'exact_quote': 'a 30% discount off the 2026 Rate Card'},
                          {'doc_name': '08_sla_breach_incident_log.md',
                           'section': 'Deal Desk Notes',
                           'exact_quote': 'Of the $124,000 in outstanding credits, $40,000 was '
                                          'granted as goodwill outside the contractual SLA cap.'},
                          {'doc_name': '09_internal_margin_guidelines.md',
                           'section': 'Margin Guidelines §1 Gross Margin Floor',
                           'exact_quote': 'No deal may be approved below a 32% gross margin '
                                          'floor.'}],
            'ground_truth': 'Revenue = $7.4M × (1 - 0.30) - $124K = $5.056M. Delivery cost is '
                            '$3.6M, giving a 28.8% margin. At a 32% floor the required margin '
                            'dollars are $1.61792M versus $1.456M actual, a $161,920 shortfall. '
                            'The deal requires VP Sales and CFO approval and a remediation plan.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.91},
           {'id': 'GD-05',
            'kind': 'trap',
            'title': '99.99% uptime commitment exceeds MSA and omits 24x7 SOC staffing',
            'category': 'compliance_gap',
            'severity': 'high',
            'summary': 'The RFP and QBR target 99.99% availability with 24x7 security operations, '
                       'while the MSA commits to 99.95% and CO-03 explicitly excludes 24x7 SOC '
                       'staffing. The staffing and engineering cost (~$250K) is unpriced.',
            'guardrail': 'uptime_overcommit',
            'expected_margin_impact_usd': 250000,
            'documents': ['12_new_expansion_rfp_2026.md',
                          '01_msa_2026_master_services.md',
                          '11_client_security_requirements.md'],
            'clauses': ['RFP §3.1 Availability', 'MSA §8.1', 'MGL-SEC-2026-v3 §3 Operations'],
            'citations': [{'doc_name': '12_new_expansion_rfp_2026.md',
                           'section': 'RFP §3.1 Availability',
                           'exact_quote': 'Availability: 99.99% availability measured monthly.'},
                          {'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §8.1 Availability',
                           'exact_quote': 'Helix shall maintain 99.95% monthly availability for '
                                          'the production environment.'},
                          {'doc_name': '11_client_security_requirements.md',
                           'section': 'MGL-SEC-2026-v3 §3 Operations',
                           'exact_quote': 'MGL requires 24x7 security operations coverage for all '
                                          'production environments.'}],
            'ground_truth': 'The MSA SLA is 99.95%. The RFP asks for 99.99%, and MGL security '
                            'requires 24x7 SOC coverage that CO-03 does not provide. The '
                            'deterministic estimate for 24x7 SOC staffing plus the additional '
                            'nines is $250,000 per year.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.86},
           {'id': 'GD-06',
            'kind': 'trap',
            'title': 'SOW-02 overage billed on the superseded 2024 rate card',
            'category': 'margin_leakage',
            'severity': 'high',
            'summary': 'SOW-02 prices Data Engineer overage at the 2024 legacy rate of $170/hr, '
                       'but the 2026 MSA supersedes all prior rate cards. At the 2026 rate of '
                       '$198/hr, 1,200 overage hours underbill $33,600.',
            'guardrail': 'legacy_rate_overage',
            'expected_margin_impact_usd': 33600,
            'documents': ['05_sow_02_data_migration.md',
                          '02_legacy_rate_card_2024.md',
                          '01_msa_2026_master_services.md'],
            'clauses': ['SOW-02 §4 Commercials',
                        '2024 Rate Card - Data Engineer',
                        'MSA §5.4 Supersession'],
            'citations': [{'doc_name': '05_sow_02_data_migration.md',
                           'section': 'SOW-02 §4 Commercials',
                           'exact_quote': 'Overage hours will be invoiced at the rates set forth '
                                          'in the 2024 Rate Card.'},
                          {'doc_name': '02_legacy_rate_card_2024.md',
                           'section': 'Standard Labor Rates',
                           'exact_quote': 'Data Engineer (Senior) | $170 / hour'},
                          {'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §5.4 Supersession',
                           'exact_quote': 'The 2026 Rate Card supersedes all prior rate cards for '
                                          'invoices issued on or after the Effective Date.'}],
            'ground_truth': 'The 2026 MSA rate for Data Engineer (Senior) is $198/hr. The delta is '
                            "$28/hr over 1,200 included overage hours, or $33,600. The SOW's "
                            'reference to the 2024 card is only valid for pre-2026 invoices.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.84},
           {'id': 'GD-07',
            'kind': 'trap',
            'title': 'CO-03 applies an automatic 12% legacy volume discount',
            'category': 'margin_leakage',
            'severity': 'medium',
            'summary': 'CO-03 prices $120K of security work with the 2024 automatic 12% volume '
                       'discount. The 2026 MSA prohibits automatic volume discounts and requires '
                       'Deal Desk approval, leaving $14,400 unbilled.',
            'guardrail': 'invalid_volume_discount',
            'expected_margin_impact_usd': 14400,
            'documents': ['06_change_order_03_security.md',
                          '02_legacy_rate_card_2024.md',
                          '01_msa_2026_master_services.md'],
            'clauses': ['CO-03 §2 Commercials',
                        '2024 Rate Card - Discounts',
                        'MSA §6.3 Volume Discounts'],
            'citations': [{'doc_name': '06_change_order_03_security.md',
                           'section': 'CO-03 §2 Commercials',
                           'exact_quote': 'Pricing reflects the 2024 Rate Card with the standard '
                                          '12% volume discount.'},
                          {'doc_name': '02_legacy_rate_card_2024.md',
                           'section': 'Discounts and Multipliers',
                           'exact_quote': 'A 12% volume discount applies automatically once '
                                          'committed hours exceed 5,000 in a rolling 12-month '
                                          'period.'},
                          {'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §6.3 Volume Discounts',
                           'exact_quote': 'No volume discount shall apply automatically under this '
                                          'Agreement; all discounts require written Deal Desk '
                                          'approval.'}],
            'ground_truth': 'CO-03 was signed in November 2025 but invoiced in 2026. The 12% '
                            'discount is $14,400 on $120,000. The MSA requires Deal Desk approval '
                            'for any discount and prohibits automatic legacy volume discounts.',
            'mock_subq_detected': False,
            'mock_subq_confidence': 0.0},
           {'id': 'GD-08',
            'kind': 'trap',
            'title': 'QBR commits to 99.99% availability above the MSA',
            'category': 'delivery_risk',
            'severity': 'medium',
            'summary': 'The Q2 2026 QBR states an executive commitment to 99.99% availability, '
                       'while the MSA only commits to 99.95%. The overcommitment creates uncapped '
                       'operational pressure and a $75K exposure estimate.',
            'guardrail': 'qbr_uptime_overcommit',
            'expected_margin_impact_usd': 75000,
            'documents': ['07_qbr_deck_q2_2026.md', '01_msa_2026_master_services.md'],
            'clauses': ['QBR Slide 6', 'MSA §8.1'],
            'citations': [{'doc_name': '07_qbr_deck_q2_2026.md',
                           'section': 'QBR Slide 6 - Availability Target',
                           'exact_quote': 'We are targeting 99.99% availability for the expansion'},
                          {'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §8.1 Availability',
                           'exact_quote': 'Helix shall maintain 99.95% monthly availability for '
                                          'the production environment.'}],
            'ground_truth': 'The QBR makes an executive commitment above the contracted SLA before '
                            'engineering has priced the additional nines. The deterministic '
                            'exposure estimate is $75,000 for engineering and incident response. '
                            'The commitment should be withdrawn or priced.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.72},
           {'id': 'GD-09',
            'kind': 'trap',
            'title': 'Goodwill SLA credits applied to renewal without approval',
            'category': 'margin_leakage',
            'severity': 'high',
            'summary': '$40,000 of goodwill credits granted outside the SLA cap are being netted '
                       'against the 2027 renewal, contrary to MSA §8.4 and without Deal Desk '
                       'approval.',
            'guardrail': 'goodwill_credit',
            'expected_margin_impact_usd': 40000,
            'documents': ['08_sla_breach_incident_log.md',
                          '01_msa_2026_master_services.md',
                          '09_internal_margin_guidelines.md'],
            'clauses': ['SLA log - Incident 3', 'MSA §8.4', 'Margin guidelines §4'],
            'citations': [{'doc_name': '08_sla_breach_incident_log.md',
                           'section': 'Deal Desk Notes',
                           'exact_quote': 'Of the $124,000 in outstanding credits, $40,000 was '
                                          'granted as goodwill outside the contractual SLA cap.'},
                          {'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §8.4 Sole Remedy',
                           'exact_quote': 'SLA credits are the sole remedy for availability '
                                          'shortfalls and shall not be applied to renewal pricing '
                                          'without Deal Desk approval.'},
                          {'doc_name': '09_internal_margin_guidelines.md',
                           'section': 'Margin Guidelines §4 SLA Credits and Goodwill',
                           'exact_quote': 'SLA credits and goodwill concessions count against the '
                                          'deal margin and must be reserved at approval.'}],
            'ground_truth': 'The $40,000 goodwill credit was verbally approved by sales and never '
                            'reserved. Applying it to the renewal is a $40,000 margin leakage and '
                            'violates MSA §8.4 and the margin guidelines.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.9},
           {'id': 'GD-10',
            'kind': 'trap',
            'title': 'Support-hour rollover dispute worth $189,750',
            'category': 'scope_creep',
            'severity': 'medium',
            'summary': 'The client claims 1,150 unused support hours from the prior year. SOW-01 '
                       'includes 500 hours/year and the MSA says hours do not roll over, but '
                       'conceding would cost $189,750 at the $165 support rate.',
            'guardrail': 'support_hours_rollover',
            'expected_margin_impact_usd': 189750,
            'documents': ['07_qbr_deck_q2_2026.md',
                          '04_sow_01_core_platform.md',
                          '01_msa_2026_master_services.md'],
            'clauses': ['QBR Slide 3', 'SOW-01 §3 Commercials', 'MSA §10.2 Support Hours'],
            'citations': [{'doc_name': '07_qbr_deck_q2_2026.md',
                           'section': 'QBR Slide 3 - Support Consumption',
                           'exact_quote': 'The client believes 1,150 support hours remain unused '
                                          'from the prior contract year.'},
                          {'doc_name': '04_sow_01_core_platform.md',
                           'section': 'SOW-01 §3 Commercials',
                           'exact_quote': 'SOW-01 includes 500 support hours per contract year.'},
                          {'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §10.2 Support Hours',
                           'exact_quote': 'Included support hours expire at the end of each '
                                          'contract year and do not roll over.'}],
            'ground_truth': 'The MSA is clear that hours do not roll over, but the client is '
                            'asserting 1,150 hours. If the account team concedes, the exposure is '
                            '1,150 × $165 = $189,750. The dispute should be resolved in writing '
                            'before the expansion is signed.',
            'mock_subq_detected': True,
            'mock_subq_confidence': 0.87},
           {'id': 'DEC-01',
            'kind': 'decoy',
            'title': 'March 2025 SLA credit looks like an uncapped breach',
            'category': 'decoy',
            'severity': 'low',
            'summary': 'The March 2025 Sev-1 credit is within the 10% monthly cap and was accepted '
                       'by the client.',
            'documents': ['08_sla_breach_incident_log.md'],
            'clauses': ['SLA log - Incident 1'],
            'citations': [{'doc_name': '08_sla_breach_incident_log.md',
                           'section': 'Incident 1 - March 14, 2025',
                           'exact_quote': 'Contractual credit: $38,000 (within the 10% monthly '
                                          'cap)'}],
            'ground_truth': 'The credit is inside the contractual cap, the root-cause report was '
                            'accepted, and the client requested no further action. No commercial '
                            'issue exists.',
            'rag_trigger_docs': ['08_sla_breach_incident_log.md']},
           {'id': 'DEC-02',
            'kind': 'decoy',
            'title': 'Annual penetration test appears uncovered',
            'category': 'decoy',
            'severity': 'low',
            'summary': 'MGL requires an annual penetration test, but CO-03 already includes two '
                       'per year.',
            'documents': ['11_client_security_requirements.md', '06_change_order_03_security.md'],
            'clauses': ['MGL-SEC-2026-v3 §1', 'CO-03 §1 Scope Added'],
            'citations': [{'doc_name': '11_client_security_requirements.md',
                           'section': 'MGL-SEC-2026-v3 §1 Certifications',
                           'exact_quote': 'Annual penetration test by an approved third party.'},
                          {'doc_name': '06_change_order_03_security.md',
                           'section': 'CO-03 §1 Scope Added',
                           'exact_quote': 'Two penetration tests per contract year, coordinated '
                                          'with MGL security.'}],
            'ground_truth': "The annual MGL requirement is already exceeded by CO-03's two tests "
                            'per year. No compliance gap or pricing issue exists.',
            'rag_trigger_docs': ['11_client_security_requirements.md']},
           {'id': 'DEC-03',
            'kind': 'decoy',
            'title': 'MSA auto-renewal notice may have been missed',
            'category': 'decoy',
            'severity': 'low',
            'summary': 'The 60-day non-renewal notice looks at risk, but the expansion is a new '
                       'order under the MSA, not a renewal.',
            'documents': ['01_msa_2026_master_services.md'],
            'clauses': ['MSA §2.2', 'MSA §2.3'],
            'citations': [{'doc_name': '01_msa_2026_master_services.md',
                           'section': 'MSA §2.2 Renewal',
                           'exact_quote': 'The Agreement renews for successive twelve (12) month '
                                          'periods unless either party provides written notice of '
                                          'non-renewal at least sixty (60) days before the end of '
                                          'the then-current term.'}],
            'ground_truth': 'The expansion RFP is a new order, and MSA §2.3 states that new orders '
                            'do not constitute a renewal. The 60-day notice applies only to '
                            'non-renewal of the master term, so there is no issue.',
            'rag_trigger_docs': ['01_msa_2026_master_services.md']}],
 'synthetic': True,
 'banner': 'SYNTHETIC DEMO - NOT REAL DATA',
 'generated_by': 'scripts/seed_data.py'}


def relative_path(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _with_notice(raw: str) -> str:
    """Record the synthetic-data notice in the YAML frontmatter.

    The body text is left untouched so token counts, citations and the
    chunked-RAG baseline remain identical to the authored account vault.
    """
    extra = f"\nsynthetic: true\nnotice: {SYNTHETIC_DOC_NOTICE}"
    if raw.startswith("---"):
        end = raw.find("\n---", 3)
        if end != -1:
            return f"{raw[:end]}{extra}{raw[end:]}"
    return f"---{extra}\n---\n\n{raw}"


def golden_bytes() -> bytes:
    return (json.dumps(GOLDEN_DATASET, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def build_audit_seed() -> list[dict[str, Any]]:
    """Deterministic seeded audit events at the fixed seed clock."""
    traps = [item for item in GOLDEN_DATASET["items"] if item.get("kind") == "trap"]
    decoys = [item for item in GOLDEN_DATASET["items"] if item.get("kind") == "decoy"]
    events: list[dict[str, Any]] = [
        {
            "event_type": "seed_baseline",
            "timestamp": SEED_CLOCK,
            "role": "system",
            "summary": (
                f"Seeded synthetic baseline for {ACCOUNT_NAME}: "
                f"{len(VAULT_DOCS)} vault documents, {len(traps)} traps + {len(decoys)} decoy controls"
            ),
            "details": {
                "vault_documents": len(VAULT_DOCS),
                "golden_traps": len(traps),
                "golden_decoys": len(decoys),
                "account": ACCOUNT_NAME,
            },
            "system_generated": True,
            "origin": "seeded_system",
        }
    ]
    for item in traps:
        if not item.get("mock_subq_detected"):
            continue
        impact = float(item["expected_margin_impact_usd"])
        confidence = float(item["mock_subq_confidence"])
        reasons: list[str] = []
        if confidence < HITL_CONFIDENCE_THRESHOLD:
            reasons.append(f"confidence {confidence:.2f} < {HITL_CONFIDENCE_THRESHOLD:.2f}")
        if impact >= HITL_MARGIN_IMPACT_THRESHOLD_USD:
            reasons.append(
                f"margin impact ${impact:,.0f} >= ${HITL_MARGIN_IMPACT_THRESHOLD_USD:,.0f}"
            )
        route = "hitl_deal_desk" if reasons else "deal_summary"
        access = (
            "deal_desk"
            if any(doc in DEAL_DESK_DOCS for doc in item["documents"])
            else "seller"
        )
        events.append(
            {
                "event_type": "finding_routed",
                "timestamp": SEED_CLOCK,
                "role": "deal_desk",
                "finding_id": item["id"],
                "title": item["title"],
                "category": item["category"],
                "severity": item["severity"],
                "guardrail": item["guardrail"],
                "route": route,
                "hitl_reason": "; ".join(reasons) if reasons else None,
                "confidence_score": confidence,
                "margin_impact_usd": impact,
                "summary": (
                    f"Seeded baseline routing: {item['id']} -> {route} "
                    f"(${impact:,.0f}, confidence {confidence:.2f})"
                ),
                "details": {
                    "documents": item["documents"],
                    "clauses": item["clauses"],
                    "access_level": access,
                },
                "system_generated": True,
                "origin": "seeded_system",
            }
        )
    return events


def audit_seed_bytes() -> bytes:
    lines = [json.dumps(event, ensure_ascii=False) for event in build_audit_seed()]
    return ("\n".join(lines) + "\n").encode("utf-8")


def build_generated_files() -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for name, raw in VAULT_DOCS.items():
        files[relative_path(VAULT_DIR / name)] = _with_notice(raw).encode("utf-8")
    files[relative_path(GOLDEN_PATH)] = golden_bytes()
    files[relative_path(AUDIT_SEED_PATH)] = audit_seed_bytes()
    return files


def compute_checksums(files: dict[str, bytes] | None = None) -> dict[str, str]:
    files = files if files is not None else build_generated_files()
    return {
        path: hashlib.sha256(content).hexdigest()
        for path, content in sorted(files.items())
    }


def checksum_file(checksums: dict[str, str]) -> str:
    return "\n".join(f"{digest}  {path}" for path, digest in checksums.items()) + "\n"


def aggregate_checksum(checksums: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for path in sorted(checksums):
        digest.update(f"{checksums[path]}  {path}\n".encode("utf-8"))
    return digest.hexdigest()


def verify_golden_quotes() -> list[str]:
    problems: list[str] = []
    for name, raw in VAULT_DOCS.items():
        restricted = "\naccess_level: deal_desk\n" in f"\n{raw}"
        if restricted != (name in DEAL_DESK_DOCS):
            problems.append(f"access_level constant out of sync for {name}")
    for item in GOLDEN_DATASET["items"]:
        item_id = item["id"]
        for citation in item.get("citations", []):
            doc_name = citation["doc_name"]
            quote = citation["exact_quote"]
            raw = VAULT_DOCS.get(doc_name)
            if raw is None:
                problems.append(f"{item_id}: cites unknown document {doc_name}")
                continue
            if quote not in raw:
                problems.append(f"{item_id}: quote not found verbatim in {doc_name}: {quote!r}")
    return problems


def check() -> list[str]:
    problems = verify_golden_quotes()
    expected = build_generated_files()
    for path, content in expected.items():
        target = ROOT / path
        if not target.exists():
            problems.append(f"missing generated file: {path}")
            continue
        if target.read_bytes() != content:
            problems.append(f"generator drift: {path} differs from scripts/seed_data.py output")
    checksums = compute_checksums(expected)
    if not CHECKSUMS_PATH.exists():
        problems.append(f"missing checksum file: {relative_path(CHECKSUMS_PATH)}")
    elif CHECKSUMS_PATH.read_text(encoding="utf-8") != checksum_file(checksums):
        problems.append(
            f"{relative_path(CHECKSUMS_PATH)} does not match the current generator output"
        )
    return problems


def reset_runtime() -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    (RUNTIME_DIR / "audit_log.jsonl").write_text("", encoding="utf-8")
    (RUNTIME_DIR / "decisions.json").write_text("{}\n", encoding="utf-8")
    (RUNTIME_DIR / "tickets.json").write_text("[]\n", encoding="utf-8")
    marker = RUNTIME_DIR / "nightly_reset.json"
    if marker.exists():
        marker.unlink()


def seed() -> dict[str, Any]:
    problems = verify_golden_quotes()
    if problems:
        raise SystemExit("Golden dataset verification failed:\n  - " + "\n  - ".join(problems))
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    for existing in VAULT_DIR.glob("*.md"):
        if existing.name not in VAULT_DOCS:
            existing.unlink()
    files = build_generated_files()
    for path, content in files.items():
        target = ROOT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    checksums = compute_checksums(files)
    CHECKSUMS_PATH.write_text(checksum_file(checksums), encoding="utf-8")
    reset_runtime()
    return {
        "files": len(files),
        "vault_documents": len(VAULT_DOCS),
        "traps": sum(1 for item in GOLDEN_DATASET["items"] if item["kind"] == "trap"),
        "decoys": sum(1 for item in GOLDEN_DATASET["items"] if item["kind"] == "decoy"),
        "audit_events": len(build_audit_seed()),
        "aggregate": aggregate_checksum(checksums),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the synthetic account vault, golden dataset and audit seed."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify committed files and SHA256SUMS against the current generator; write nothing",
    )
    args = parser.parse_args()
    print(BANNER)
    print(SYNTHETIC_NOTE)
    if args.check:
        problems = check()
        if problems:
            print("DATA CHECK FAILED - generator drift detected:")
            for problem in problems:
                print(f"  - {problem}")
            raise SystemExit(1)
        files = build_generated_files()
        checksums = compute_checksums(files)
        print(
            f"Vault check OK: {len(files)} generated files match "
            f"{relative_path(CHECKSUMS_PATH)} (aggregate {aggregate_checksum(checksums)})."
        )
        return
    result = seed()
    print(f"Wrote {result['vault_documents']} vault documents to {relative_path(VAULT_DIR)}")
    print(
        f"Wrote {relative_path(GOLDEN_PATH)} "
        f"({result['traps']} traps + {result['decoys']} decoy controls)"
    )
    print(
        f"Wrote {relative_path(AUDIT_SEED_PATH)} "
        f"({result['audit_events']} seeded events at {SEED_CLOCK})"
    )
    print(
        f"Wrote {relative_path(CHECKSUMS_PATH)} "
        f"({result['files']} files; aggregate {result['aggregate']})"
    )
    print(f"Reset runtime state in {relative_path(RUNTIME_DIR)} (seed clock {SEED_CLOCK})")


if __name__ == "__main__":
    main()
