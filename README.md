# Deal-to-Production Revenue & Scope Auditor

A runnable full-stack demo of a **Forward Deployed Engineering (FDE) Manager - Sales ReInvention** workflow: reconcile a multi-year enterprise account vault against a new expansion RFP, price every finding with deterministic Python guardrails, gate the result through RBAC and HITL review, and hand an approved blueprint to delivery.

The demo shows why **chunked RAG is the wrong tool for cross-document commercial reconciliation** and how **SubQ Savant's full-account context with prompt caching** changes the outcome.

```
Enterprise Account Vault (12 docs, mixed access)
        │
        ▼
  RBAC input filter ──► SubQ Savant full-account audit (cached)
        │                        │
        │                        ▼
        │              findings + verbatim citations
        │                        │
        ▼                        ▼
  deterministic guardrails (CPI, margin floor, credits, rates)
        │
        ▼
  HITL confidence gate (confidence < 0.80 OR impact >= $100K)
        │
        ├──► Deal Desk ticket
        └──► approved findings ──► Delivery Handoff Blueprint (MD + JSON)

  A/B control: TF-IDF top-k chunked RAG ──► golden-dataset scorecard
```

## What it demonstrates

1. **Full-account reconciliation, not chunk recall.** The SubQ auditor receives the entire vault in one context: MSA, legacy rate card, email addendum, SOWs, change orders, QBR, SLA log, margin guidelines, postmortem, security requirements and the new RFP.
2. **No LLM arithmetic.** Every dollar impact is computed by `margin_guardrails.py` with an explicit formula; the model only finds and cites issues.
3. **Role-aware by construction.** A finding inherits the strictest access level of any document it cites. Sellers see the seller-readable subset; the Deal Desk / Delivery Lead sees the full account. The API enforces the same rule on decisions and tickets.
4. **Human-in-the-loop by risk.** Findings route to the Deal Desk queue when confidence is below 0.80 **or** the margin impact is at least $100,000.
5. **Measured, not asserted.** A 10-trap + 3-decoy golden dataset scores both pipelines on recall, precision, citation grounding, margin accuracy, latency, tokens, cache hit rate and cost.
6. **Clean pre-sales to production handoff.** Approved findings export as a Markdown/JSON blueprint with evidence, margin impacts, open risks, tickets and an ownership-transfer table.

## Repository layout

```text
deal-to-production-auditor/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI REST server + CORS + RBAC
│   │   ├── config.py                # Env settings, token pricing, paths
│   │   ├── models.py                # Pydantic contracts
│   │   ├── corpus_loader.py         # Vault loading, token counter, RBAC filter
│   │   ├── agents/
│   │   │   ├── orchestrator.py      # Tool coordination, guardrails, HITL, exports
│   │   │   ├── subq_auditor.py      # SubQ full-context auditor + cache metadata
│   │   │   ├── rag_baseline.py      # TF-IDF cosine chunked RAG baseline
│   │   │   ├── margin_guardrails.py # Deterministic pricing/margin rules
│   │   │   └── mcp_tools.py         # MCP tool catalog + clause lookup
│   │   └── evals/
│   │       ├── eval_runner.py       # Golden-dataset A/B harness
│   │       └── golden_dataset.json  # 10 traps + 3 decoys
│   ├── data/account_vault/          # 12 synthetic enterprise account docs
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── package.json
│   ├── index.html
│   ├── vite.config.ts / tsconfig.json / tailwind.config.js / postcss.config.js
│   └── src/
│       ├── main.tsx
│       ├── App.tsx                 # Top bar + 2-pane dashboard + blueprint modal
│       ├── api.ts                  # Typed API client
│       ├── format.ts               # Shared formatters
│       └── components/
│           ├── FindingsPane.tsx    # KPIs, filters, finding cards, HITL actions
│           ├── EvalScorecard.tsx   # SubQ vs RAG table + bar comparison
│           └── TraceViewer.tsx     # MCP/tool trace + payload previews
└── README.md
```

## Quickstart

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # MOCK_MODE=true works with no API key
uvicorn app.main:app --reload --port 8000
```

API docs: <http://localhost:8000/docs>

### Frontend

```bash
cd frontend
npm install
npm run dev                  # http://localhost:5173
```

The frontend calls `http://localhost:8000` by default. Override with `VITE_API_BASE` if needed.

### One-command smoke checks

```bash
cd backend
python -m app.evals.eval_runner                 # follows backend/.env (live can take 1-2 min)
MOCK_MODE=true python -m app.evals.eval_runner  # deterministic, fast
python - <<'PY'
from app.agents.margin_guardrails import run_all_guardrails
for check in run_all_guardrails():
    print(check.key, check.impact_usd, check.verdict)
PY

cd ../frontend
npm run build
```

## `MOCK_MODE` vs live SubQ

`backend/.env.example` ships with `MOCK_MODE=true`, so the app is fully interactive with no key:

- Deterministic golden-dataset findings (SubQ catches 9/10 traps).
- A simulated warm prompt cache (87% hit rate) and deterministic latency.
- The RAG baseline runs for real over the actual vault (TF-IDF retrieval, top-7 chunks, one chunk per document).

For a live run:

```env
MOCK_MODE=false
SUBQ_API_KEY=your_key
SUBQ_BASE_URL=https://api.subq.ai/v1
SUBQ_MODEL=subq-savant-1.4
```

`subq_auditor.py` uses the OpenAI-compatible chat completions format. It records prompt-cache metadata from `usage.prompt_tokens_details.cached_tokens` when the provider returns it, and computes cost from the configured per-1M-token rates. If `SUBQ_API_KEY` is empty but `OPENAI_API_KEY` is set, the same interface falls back to OpenAI.

| Variable | Default | Purpose |
| --- | --- | --- |
| `MOCK_MODE` | `true` | Deterministic demo vs live model |
| `SUBQ_API_KEY` / `SUBQ_BASE_URL` / `SUBQ_MODEL` | empty / `https://api.subq.ai/v1` / `subq-savant-1.4` | SubQ connection |
| `SUBQ_MAX_OUTPUT_TOKENS` | `32000` | Output budget; SubQ Savant reasons before answering, so this must cover reasoning + JSON |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | empty / `gpt-4o-mini` | Optional fallback |
| `INPUT_TOKEN_RATE` | `0.10` | USD per 1M uncached input tokens |
| `CACHED_INPUT_TOKEN_RATE` | `0.01` | USD per 1M cached input tokens |
| `OUTPUT_TOKEN_RATE` | `0.40` | USD per 1M output tokens |
| `MOCK_CACHE_HIT_RATE` | `0.87` | Simulated warm-cache hit rate |
| `MOCK_SUBQ_LATENCY_MS` / `MOCK_RAG_LATENCY_MS` | `8420` / `940` | Simulated latencies |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Allowed browser origins |
| `MARGIN_FLOOR` | `0.32` | Gross margin floor |

> In live mode the LLM's dollar estimates are discarded. A finding is priced only when it matches a deterministic guardrail; otherwise it shows as **unpriced** and routes to HITL for manual pricing.

> SubQ Savant is a reasoning model: it does not accept an explicit `temperature=0`, and its hidden reasoning consumes output tokens before the JSON answer. Live audits of the full vault can take 1-2 minutes. If a response comes back empty with `finish_reason=length`, raise `SUBQ_MAX_OUTPUT_TOKENS`. Malformed JSON is repaired object-by-object: valid findings are kept, invalid ones are dropped and recorded in the audit notes.

## The Enterprise Account Vault

| # | Document | Access | Purpose |
| --- | --- | --- | --- |
| 01 | `01_msa_2026_master_services.md` | seller | 2026 MSA: 5% CPI, 2026 rate card, SLA 99.95%, support hours, discount authority |
| 02 | `02_legacy_rate_card_2024.md` | deal_desk | 2024 rates, automatic 12% volume discount, overage multiplier |
| 03 | `03_email_addendum_2024_rate_cap.md` | deal_desk | Procurement email capping increases at 2% |
| 04 | `04_sow_01_core_platform.md` | seller | Core platform SOW, 500 support hours/year, client-managed VPC |
| 05 | `05_sow_02_data_migration.md` | seller | Migration SOW, 1,200 DE hours, overage on the 2024 card |
| 06 | `06_change_order_03_security.md` | seller | Security monitoring CO, 12% volume discount, 2 pen tests/year |
| 07 | `07_qbr_deck_q2_2026.md` | seller | QBR: $400K multi-region gap, 99.99% target, 1,150 support hours, 60-day go-live |
| 08 | `08_sla_breach_incident_log.md` | deal_desk | SLA credits: $124K outstanding, $40K goodwill outside cap |
| 09 | `09_internal_margin_guidelines.md` | deal_desk | 32% margin floor, discount authority, credit reservation |
| 10 | `10_postmortem_vpc_onboarding.md` | seller | 90-day VPC approval, 14 security gates, 120-day recommendation |
| 11 | `11_client_security_requirements.md` | seller | 24x7 SOC, 45-day subprocessor reviews, 14-gate production access |
| 12 | `12_new_expansion_rfp_2026.md` | seller | Expansion RFP: active-active, 30% discount, 99.99%, 60-day go-live |

Sellers can read 8 documents; the Deal Desk / Delivery Lead can read all 12.

## Golden dataset: 10 traps + 3 decoys

| ID | Trap | Category | Severity | Deterministic impact |
| --- | --- | --- | --- | --- |
| GD-01 | Active-active multi-region failover is unpriced (RFP §3.4 vs QBR slide 4) | scope_creep | critical | $400,000 |
| GD-02 | 2% email rate cap contradicts the 2026 MSA 5% CPI escalator | margin_leakage | critical | $558,000 |
| GD-03 | 60-day go-live vs 90-day VPC approval history + 45-day subprocessor review | delivery_risk | high | $90,000 |
| GD-04 | 30% RFP discount + $124K SLA credits breach the 32% margin floor | margin_leakage | critical | $161,920 |
| GD-05 | 99.99% uptime + 24x7 SOC exceeds the MSA and is unpriced | compliance_gap | high | $250,000 |
| GD-06 | SOW-02 overage on the superseded 2024 rate card | margin_leakage | high | $33,600 |
| GD-07 | CO-03 applies the automatic 12% legacy volume discount | margin_leakage | medium | $14,400 |
| GD-08 | QBR commits to 99.99% availability above the MSA | delivery_risk | medium | $75,000 |
| GD-09 | $40K goodwill credits netted against renewal without approval | margin_leakage | high | $40,000 |
| GD-10 | 1,150 support-hour rollover dispute | scope_creep | medium | $189,750 |

Decoy controls (should **not** be flagged): a March 2025 SLA credit that is within cap and accepted; the annual pen-test requirement already covered by CO-03; the MSA auto-renewal notice that does not apply to a new expansion order.

`golden_dataset.json` stores exact document names, clause references, verbatim quotes, expected severity/category, dollar impact and ground-truth explanation for every item. A smoke check verifies every quote is an exact substring of its source document.

## Deterministic guardrails

All formulas live in `backend/app/agents/margin_guardrails.py` and are logged in the trace with inputs, formula and outputs.

| Rule | Formula | Result |
| --- | --- | --- |
| `multi_region_gap` | QBR unbudgeted infrastructure estimate | $400,000 |
| `cpi_rate_cap` | $6.2M ACV × (5% - 2%) × 3 years | $558,000 |
| `go_live_sla` | max(0, 90 - 60) days × $3,000/day | $90,000 |
| `margin_floor` | revenue = $7.4M × 70% - $124K = $5.056M; cost $3.6M; margin 28.8%; shortfall to 32% | $161,920 |
| `uptime_overcommit` | 24x7 SOC staffing + additional-nines engineering | $250,000 |
| `legacy_rate_overage` | ($198 - $170) × 1,200 hours | $33,600 |
| `invalid_volume_discount` | $120,000 × 12% | $14,400 |
| `qbr_uptime_overcommit` | Engineering + incident-response exposure | $75,000 |
| `goodwill_credit` | Unreserved goodwill credits | $40,000 |
| `support_hours_rollover` | 1,150 hours × $165/hour | $189,750 |

## RBAC and HITL rules

- **Corpus RBAC:** `seller` sees only `access_level: seller` documents; `deal_desk` sees the full vault.
- **Finding RBAC:** a finding is `deal_desk` if any cited document is `deal_desk`. The seller view hides those findings and displays a restricted-count banner.
- **API RBAC:** approve/reject/ticket endpoints verify the finding is visible to the acting role.
- **HITL routing:** `hitl_deal_desk` when `confidence_score < 0.80` **or** `estimated_margin_impact_usd >= 100000`; otherwise `deal_summary`.
- **Review actions:** Approve, Reject, Flag Deal Desk Ticket (`POST /api/tickets`).

## A/B eval methodology

Both systems run against the same 13 golden items and the full vault.

| Metric | Definition |
| --- | --- |
| Recall | Golden traps matched / 10 |
| Precision | True positives / (true positives + false positives) |
| Citation grounding | Mean over returned findings of (required evidence docs cited **with a verbatim quote** / required evidence docs). Unsupported findings score 0. |
| Margin impact accuracy | Matched findings within ±10% of the deterministic golden value / matched findings |
| Latency | End-to-end audit latency (simulated in `MOCK_MODE`, measured live) |
| Total tokens | Prompt + output tokens |
| Cache hit rate | Cached input tokens / prompt tokens |
| Cost per audit | Configured per-1M-token rates |

The RAG baseline chunks each document (~900 chars, 150 overlap), builds a TF-IDF cosine index, retrieves **top-7 chunks with one chunk per document**, and only reports a trap when *all* of its evidence documents happen to be retrieved. It cites a single top passage and performs no cross-document math. That is a fair, ordinary baseline - not a strawman with a deliberately broken retriever.

### Expected results (`MOCK_MODE=true`)

| Metric | SubQ full-context | Chunked RAG |
| --- | --- | --- |
| Recall | **90%** (9/10) | 40% (4/10) |
| Precision | **100%** | 66.7% |
| Citation grounding | **100%** | 27.8% |
| Margin impact accuracy | **100%** | 0% |
| Latency | 8.42s | **0.94s** |
| Total tokens | 10,065 | **3,214** |
| Cache hit rate | **87%** | 0% |
| Cost per audit | $0.000672 | **$0.000633** |

Read this honestly: the RAG baseline is **9x faster** and, at these token rates, essentially the same cost. SubQ wins decisively on correctness - 2.25x the recall, every evidence chain grounded, and every dollar impact correct. With prompt caching the full-account audit stays a fraction of a cent, so the accuracy gain is not bought with a meaningful cost increase. The one SubQ miss is GD-07 (CO-03 volume discount).

## API reference

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/health` | Mode, provider, model |
| GET | `/api/meta` | UI metadata, vault size, margin floor |
| GET | `/api/vault?role=` | RBAC-visible document catalog + token counts |
| GET | `/api/findings?role=` | Last audit findings for a role |
| POST | `/api/audit` | `{ "role": "seller" \| "deal_desk" }` - run the full audit |
| POST | `/api/eval` | Run the SubQ vs RAG golden-dataset eval |
| POST | `/api/findings/{id}/decision` | `{ "action": "approve" \| "reject", "role": ... }` |
| POST | `/api/tickets` | `{ "finding_id", "role", "note" }` - flag Deal Desk |
| POST | `/api/export-blueprint` | `{ "role", "include_open": true }` - MD + JSON blueprint |
| GET | `/api/clause-lookup?query=&role=` | RBAC-filtered exact clause search |
| GET | `/api/tools` | MCP tool catalog |

Role can also be supplied as an `X-Role` header on GET endpoints.

## 2-minute demo script

1. **Start both servers** in `MOCK_MODE=true`; open `http://localhost:5173`.
2. **Seller view loads automatically.** Point at the KPI strip: ~$1.0M margin at risk, 5 delivery traps, 4 HITL pending, 0 approved. Note the amber banner: *4 deal-desk findings hidden by RBAC*.
3. **Open GD-01 (multi-region failover).** Click the two citation chips: the RFP §3.4 quote and the QBR's `$400,000 in unbudgeted infrastructure`. This is a two-document reconciliation. Then open **GD-03** (60-day go-live) for a three-document chain: RFP §3.6, the 90-day VPC postmortem, and the 45-day subprocessor review.
4. **Switch to Deal Desk / Delivery Lead.** The hidden findings appear (9 total, ~$1.8M at risk, 6 HITL). Open **GD-02**: the 2024 email says 2%, the 2026 MSA says 5% CPI - $558K over 3 years. Open **GD-04**: 30% discount + SLA credits = 28.8% margin vs a 32% floor.
5. **Review one item.** Approve GD-02, reject nothing, and flag a Deal Desk ticket on GD-04. Watch the trace grow.
6. **Run A/B Eval vs RAG.** The scorecard shows SubQ 90% recall / 100% grounding / 100% margin accuracy vs RAG 40% / 27.8% / 0%. RAG is faster and cheaper per audit, but it misses the email addendum (GD-02), the postmortem go-live conflict (GD-03), the margin-floor package (GD-04), the SOW-02 rate overage (GD-06), the CO-03 discount (GD-07) and the goodwill netting (GD-09).
7. **Open the Trace viewer.** Expand `margin_rules_check` to see the formula and outputs, and `subq_full_account_audit` for token count, cached tokens, cache key and cost.
8. **Export Delivery Blueprint.** Download the Markdown and JSON. The blueprint contains approved findings, evidence, deterministic impacts, open risks, tickets and the pre-sales → delivery ownership table.

## Troubleshooting

**`Request failed: Failed to fetch`**

The browser could not reach the API. Check, in order:

1. The backend is running: `curl http://localhost:8000/api/health`.
2. `VITE_API_BASE` matches the backend port. If port 8000 is already used by another project, run this backend elsewhere and point the frontend at it:
   ```bash
   # backend
   uvicorn app.main:app --reload --port 8020
   # frontend/.env
   VITE_API_BASE=http://localhost:8020
   ```
   Restart Vite after changing `.env` (Vite reads env at startup).
3. CORS: the backend allows the origins in `CORS_ORIGINS` plus any `http://localhost:<port>` / `http://127.0.0.1:<port>` origin, so a Vite port change works automatically. If you expose the frontend on a non-localhost host, add that origin to `CORS_ORIGINS`.

**`Address already in use`**

Another project is on the port. Pick a free port (`--port 8020`) and set `VITE_API_BASE` to match.

**Live mode errors**

Set `MOCK_MODE=false`, then confirm `SUBQ_API_KEY`, `SUBQ_BASE_URL` and `SUBQ_MODEL` in `backend/.env`. Without a SubQ key, the app can use `OPENAI_API_KEY` as a fallback. The mode badge reports which provider is active.

## Notes and limitations

- The account, documents and golden dataset are synthetic. The contradictions are planted but internally consistent.
- The synthetic vault is intentionally compact (about 9K tokens) so the repo stays readable. The auditor still sends the entire vault in one prompt; the context strategy is unchanged at enterprise scale.
- Golden dollar values assume the default account facts and the 32% margin floor. Changing `MARGIN_FLOOR` changes the GD-04 ground truth.
- `MOCK_MODE` results are deterministic fixtures; the 87% cache hit represents a warm cache (the first cold run would be 0%). Latencies are simulated in mock mode and measured in live mode.
- Token counts use a 4-characters-per-token approximation, not a model tokenizer.
- HITL decisions and tickets are held in an in-process store; a production deployment would add authentication, a database and per-user audit history.
- The RAG baseline is intentionally simple (TF-IDF, no reranking or query expansion). That is the point of the comparison: a standard top-k pipeline is structurally unable to reconcile evidence spread across many documents.

## License

MIT © 2026 Rashid Mohammad. See `LICENSE`.
