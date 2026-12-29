from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from app import config
from app.agents.margin_guardrails import RULES, run_guardrail
from app.banner import BANNER
from app.corpus_loader import load_vault, total_tokens, visible_documents

ROOT = Path(__file__).resolve().parents[2]


def test_vault_loads_twelve_synthetic_documents():
    docs = load_vault()
    assert len(docs) == 12
    assert all(doc.tokens > 0 for doc in docs)
    assert total_tokens(list(docs)) > 5000
    for doc in docs:
        assert "synthetic: true" in doc.raw
        assert f"notice: {BANNER}" in doc.raw
    seller_docs = visible_documents("seller")
    deal_desk_docs = visible_documents("deal_desk")
    assert len(seller_docs) == 8
    assert len(deal_desk_docs) == 12
    assert {doc.doc_name for doc in deal_desk_docs} - {doc.doc_name for doc in seller_docs} == {
        "02_legacy_rate_card_2024.md",
        "03_email_addendum_2024_rate_cap.md",
        "08_sla_breach_incident_log.md",
        "09_internal_margin_guidelines.md",
    }


def test_golden_dataset_has_10_traps_and_3_decoys_with_verbatim_quotes():
    data = json.loads(config.golden_dataset_path().read_text(encoding="utf-8"))
    assert data["synthetic"] is True
    assert data["banner"] == BANNER
    items = data["items"]
    traps = [item for item in items if item["kind"] == "trap"]
    decoys = [item for item in items if item["kind"] == "decoy"]
    assert len(traps) == 10
    assert len(decoys) == 3
    assert len({item["id"] for item in items}) == 13

    docs = {doc.doc_name: doc for doc in load_vault()}
    for item in items:
        for citation in item.get("citations", []):
            doc = docs.get(citation["doc_name"])
            assert doc is not None, f"{item['id']} cites unknown doc {citation['doc_name']}"
            assert citation["exact_quote"] in doc.body, (
                f"{item['id']} quote missing from {citation['doc_name']}"
            )
        for doc_name in item.get("documents", []):
            assert doc_name in docs

    for trap in traps:
        assert trap["guardrail"] in RULES
        check = run_guardrail(trap["guardrail"])
        assert check.impact_usd == float(trap["expected_margin_impact_usd"])
        assert trap["mock_subq_detected"] in (True, False)
        if trap["mock_subq_detected"]:
            assert 0.0 < trap["mock_subq_confidence"] <= 1.0


def test_mock_auditor_detects_nine_of_ten_traps():
    data = json.loads(config.golden_dataset_path().read_text(encoding="utf-8"))
    detected = [
        item["id"]
        for item in data["items"]
        if item["kind"] == "trap" and item["mock_subq_detected"]
    ]
    assert len(detected) == 9
    assert "GD-07" not in detected


def test_seed_data_check_passes_and_prints_the_banner():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "seed_data.py"), "--check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.splitlines()[0] == BANNER
    assert "Vault check OK: 14 generated files match backend/data/SHA256SUMS" in proc.stdout
