from __future__ import annotations

from app.evals.eval_runner import run_eval


def test_mock_eval_reproduces_the_documented_ab_results():
    result = run_eval()
    assert result.traps_total == 10
    assert result.decoys_total == 3

    subq = result.subq
    assert subq.system == "subq_full_context"
    assert subq.recall == 0.9
    assert subq.precision == 1.0
    assert subq.citation_grounding == 1.0
    assert subq.margin_impact_accuracy == 1.0
    assert subq.true_positives == 9
    assert subq.false_positives == 0
    assert subq.false_negatives == 1
    assert subq.caught_ids == [
        "GD-01",
        "GD-02",
        "GD-03",
        "GD-04",
        "GD-05",
        "GD-06",
        "GD-08",
        "GD-09",
        "GD-10",
    ]
    assert subq.missed_ids == ["GD-07"]
    assert subq.latency_ms == 8420
    assert subq.cache_hit_rate == 0.8699
    assert subq.cost_usd == 0.000677

    rag = result.rag
    assert rag.system == "chunked_rag_baseline"
    assert rag.recall == 0.4
    assert rag.precision == 0.6667
    assert rag.citation_grounding == 0.2778
    assert rag.margin_impact_accuracy == 0.0
    assert rag.true_positives == 4
    assert rag.false_positives == 2
    assert rag.false_negatives == 6
    assert rag.caught_ids == ["GD-01", "GD-05", "GD-08", "GD-10"]
    assert rag.missed_ids == ["GD-02", "GD-03", "GD-04", "GD-06", "GD-07", "GD-09"]
    assert rag.latency_ms == 940
    assert rag.cache_hit_rate == 0.0
    assert rag.cost_usd == 0.000633


def test_subq_findings_never_flag_a_decoy_control():
    result = run_eval()
    assert set(result.subq.caught_ids).isdisjoint({"DEC-01", "DEC-02", "DEC-03"})
    assert result.subq.false_positives == 0


def test_eval_is_deterministic_across_runs():
    first = run_eval()
    second = run_eval()
    assert first.subq.model_dump() == second.subq.model_dump()
    assert first.rag.model_dump() == second.rag.model_dump()
    assert first.traps_total == second.traps_total
    assert first.decoys_total == second.decoys_total
