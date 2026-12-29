from __future__ import annotations

import importlib.util
from pathlib import Path

from app.config import SEED_CLOCK
from app.banner import BANNER

ROOT = Path(__file__).resolve().parents[2]


def load_seed_module():
    spec = importlib.util.spec_from_file_location("seed_data", ROOT / "scripts" / "seed_data.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_seed_module_builds_14_deterministic_files():
    seed = load_seed_module()
    first = seed.build_generated_files()
    second = seed.build_generated_files()
    assert first == second
    assert len(first) == 14
    assert sum(1 for path in first if path.startswith("backend/data/account_vault/")) == 12
    assert "backend/app/evals/golden_dataset.json" in first
    assert "backend/data/audit_seed.jsonl" in first

    checksums = seed.compute_checksums(first)
    assert len(checksums) == 14
    checksum_text = seed.checksum_file(checksums)
    assert checksum_text == (ROOT / "backend" / "data" / "SHA256SUMS").read_text(encoding="utf-8")
    assert len(seed.aggregate_checksum(checksums)) == 64


def test_seed_module_golden_quotes_and_check_pass():
    seed = load_seed_module()
    assert seed.verify_golden_quotes() == []
    assert seed.check() == []
    assert seed.SYNTHETIC_DOC_NOTICE == BANNER


def test_seed_module_audit_seed_is_deterministic_and_system_generated():
    seed = load_seed_module()
    events = seed.build_audit_seed()
    assert len(events) == 10
    assert events[0]["event_type"] == "seed_baseline"
    assert events[0]["origin"] == "seeded_system"
    assert all(event["timestamp"] == SEED_CLOCK for event in events)
    assert all(event["system_generated"] is True for event in events)
    routed = [event for event in events if event["event_type"] == "finding_routed"]
    assert len(routed) == 9
    assert all(event["finding_id"] != "GD-07" for event in routed)
    hitl = [event["finding_id"] for event in routed if event["route"] == "hitl_deal_desk"]
    assert hitl == ["GD-01", "GD-02", "GD-04", "GD-05", "GD-08", "GD-10"]


def test_seed_module_detects_generator_drift(tmp_path, monkeypatch):
    seed = load_seed_module()
    expected = seed.build_generated_files()
    for path, content in expected.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    monkeypatch.setattr(seed, "ROOT", tmp_path)
    monkeypatch.setattr(seed, "VAULT_DIR", tmp_path / "backend" / "data" / "account_vault")
    monkeypatch.setattr(
        seed, "GOLDEN_PATH", tmp_path / "backend" / "app" / "evals" / "golden_dataset.json"
    )
    monkeypatch.setattr(
        seed, "AUDIT_SEED_PATH", tmp_path / "backend" / "data" / "audit_seed.jsonl"
    )
    monkeypatch.setattr(
        seed, "CHECKSUMS_PATH", tmp_path / "backend" / "data" / "SHA256SUMS"
    )
    seed.CHECKSUMS_PATH.write_text(
        seed.checksum_file(seed.compute_checksums(expected)), encoding="utf-8"
    )
    assert seed.check() == []

    vault_file = tmp_path / "backend/data/account_vault/01_msa_2026_master_services.md"
    vault_file.write_text(vault_file.read_text(encoding="utf-8") + "\ntampered\n", encoding="utf-8")
    problems = seed.check()
    assert any("01_msa_2026_master_services.md" in problem for problem in problems)


def test_seed_reset_runtime_creates_empty_baseline(tmp_path, monkeypatch):
    seed = load_seed_module()
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(seed, "RUNTIME_DIR", runtime)
    runtime.mkdir()
    (runtime / "nightly_reset.json").write_text("{}", encoding="utf-8")
    (runtime / "audit_log.jsonl").write_text("stale\n", encoding="utf-8")
    seed.reset_runtime()
    assert (runtime / "audit_log.jsonl").read_text(encoding="utf-8") == ""
    assert (runtime / "decisions.json").read_text(encoding="utf-8").strip() == "{}"
    assert (runtime / "tickets.json").read_text(encoding="utf-8").strip() == "[]"
    assert not (runtime / "nightly_reset.json").exists()
