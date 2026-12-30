from __future__ import annotations

import app.main as main_module
from app import config
from app.agents.orchestrator import reset_store
from app.banner import BANNER


def test_health_reports_synthetic_mode_and_limits(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["mode"] == "DEMO / MOCK"
    assert body["provider"] == "mock"
    assert body["model"] == "deterministic-mock"
    assert body["banner"] == BANNER
    assert body["synthetic"] is True
    assert body["public_mode"] is False
    assert body["max_request_body_bytes"] == 65536
    assert body["rate_limit"] == {
        "max_requests": 120,
        "mutation_max_requests": 20,
        "window_seconds": 60,
    }
    assert body["nightly_reset"]["schedule"] == "0 3 * * *"
    assert body["nightly_reset"]["cron_secret_configured"] is False


def test_meta_exposes_account_banner_and_hitl_thresholds(client):
    body = client.get("/api/meta").json()
    assert body["vault_documents"] == 12
    assert body["roles"] == ["seller", "deal_desk"]
    assert body["account"] == "Meridian Global Logistics (MGL)"
    assert body["public_mode"] is False
    assert body["banner"] == BANNER
    assert body["results_label"] == "Synthetic demo results"
    assert "scripts/seed_data.py" in body["synthetic_note"]
    assert body["hitl_confidence_threshold"] == 0.8
    assert body["hitl_margin_impact_threshold_usd"] == 100000.0
    assert body["margin_floor"] == 0.32


def test_vault_endpoint_applies_rbac_and_validates_role(client):
    seller = client.get("/api/vault?role=seller").json()
    assert seller["role"] == "seller"
    assert len(seller["documents"]) == 8
    assert seller["hidden_documents"] == 4
    assert all(doc["access_level"] == "seller" for doc in seller["documents"])

    deal_desk = client.get("/api/vault", headers={"X-Role": "deal_desk"}).json()
    assert len(deal_desk["documents"]) == 12
    assert deal_desk["hidden_documents"] == 0

    assert client.get("/api/vault?role=admin").status_code == 400
    assert client.get("/api/vault").json()["role"] == "seller"


def test_audit_returns_rbac_filtered_findings_and_full_trace(client):
    response = client.post("/api/audit", json={"role": "seller"})
    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "seller"
    assert body["mode"] == "DEMO / MOCK"
    assert [finding["id"] for finding in body["findings"]] == [
        "GD-01",
        "GD-05",
        "GD-03",
        "GD-10",
        "GD-08",
    ]
    assert body["hidden_findings_count"] == 4
    assert body["total_tokens"] > 0
    assert 0 < body["cache_hit_rate"] < 1
    assert body["estimated_cost_usd"] > 0
    assert body["latency_ms"] == 8420
    stages = [event["stage"] for event in body["trace"]]
    assert stages == [
        "load_account_vault",
        "rbac_filter",
        "subq_full_account_audit",
        "margin_rules_check",
        "hitl_confidence_gate",
    ]
    margin_event = body["trace"][3]
    assert margin_event["payload"]["engine"] == "pure Python - no LLM arithmetic"
    assert margin_event["payload"]["checks"][0]["formula"]
    assert margin_event["payload"]["checks"][0]["outputs"]

    deal_desk = client.post("/api/audit", json={"role": "deal_desk"}).json()
    assert len(deal_desk["findings"]) == 9
    assert deal_desk["hidden_findings_count"] == 0
    assert deal_desk["total_tokens"] > body["total_tokens"]


def test_findings_endpoint_works_before_an_explicit_audit(client):
    response = client.get("/api/findings?role=seller")
    assert response.status_code == 200
    findings = response.json()
    assert [finding["id"] for finding in findings] == [
        "GD-01",
        "GD-05",
        "GD-03",
        "GD-10",
        "GD-08",
    ]
    assert all(finding["status"] == "pending" for finding in findings)
    deal_desk = client.get("/api/findings?role=deal_desk").json()
    assert len(deal_desk) == 9


def test_eval_endpoint_returns_both_systems(client):
    response = client.post("/api/eval")
    assert response.status_code == 200
    body = response.json()
    assert body["traps_total"] == 10
    assert body["decoys_total"] == 3
    assert body["subq"]["recall"] == 0.9
    assert body["rag"]["recall"] == 0.4
    assert body["subq"]["caught_ids"] == [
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
    assert body["rag"]["caught_ids"] == ["GD-01", "GD-05", "GD-08", "GD-10"]


def test_decision_updates_status_and_persists_across_restart(client):
    response = client.post(
        "/api/findings/GD-01/decision", json={"action": "approve", "role": "seller"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["finding"]["status"] == "approved"
    assert body["trace_event"]["stage"] == "approve_finding"

    rejected = client.post(
        "/api/findings/GD-03/decision", json={"action": "reject", "role": "seller"}
    )
    assert rejected.json()["finding"]["status"] == "rejected"

    reset_store()
    findings = {f["id"]: f for f in client.get("/api/findings?role=seller").json()}
    assert findings["GD-01"]["status"] == "approved"
    assert findings["GD-03"]["status"] == "rejected"

    re_audit = client.post("/api/audit", json={"role": "seller"}).json()
    statuses = {finding["id"]: finding["status"] for finding in re_audit["findings"]}
    assert statuses["GD-01"] == "approved"
    assert statuses["GD-03"] == "rejected"
    assert statuses["GD-05"] == "pending"


def test_decision_errors_for_missing_restricted_and_invalid_input(client):
    assert (
        client.post(
            "/api/findings/GD-99/decision", json={"action": "approve", "role": "deal_desk"}
        ).status_code
        == 404
    )
    restricted = client.post(
        "/api/findings/GD-02/decision", json={"action": "approve", "role": "seller"}
    )
    assert restricted.status_code == 403
    assert "restricted" in restricted.json()["detail"]
    invalid_action = client.post(
        "/api/findings/GD-01/decision", json={"action": "maybe", "role": "seller"}
    )
    assert invalid_action.status_code == 422
    invalid_role = client.post(
        "/api/findings/GD-01/decision", json={"action": "approve", "role": "admin"}
    )
    assert invalid_role.status_code == 422

    allowed = client.post(
        "/api/findings/GD-02/decision", json={"action": "approve", "role": "deal_desk"}
    )
    assert allowed.status_code == 200


def test_ticket_creation_persists_and_is_role_filtered(client):
    created = client.post(
        "/api/tickets",
        json={"finding_id": "GD-02", "role": "deal_desk", "note": "Needs Deal Desk review"},
    )
    assert created.status_code == 200
    body = created.json()
    assert body["ticket"]["id"] == "DDT-2026-001"
    assert body["ticket"]["finding_id"] == "GD-02"
    assert body["ticket"]["status"] == "open"
    assert body["ticket"]["created_by_role"] == "deal_desk"
    assert body["ticket"]["note"] == "Needs Deal Desk review"
    assert body["finding"]["status"] == "ticket_created"

    seller_tickets = client.get("/api/tickets?role=seller")
    assert seller_tickets.status_code == 200
    assert seller_tickets.json() == []
    deal_desk_tickets = client.get("/api/tickets?role=deal_desk").json()
    assert [ticket["id"] for ticket in deal_desk_tickets] == ["DDT-2026-001"]

    seller_created = client.post(
        "/api/tickets",
        json={"finding_id": "GD-01", "role": "seller", "note": "Seller escalation"},
    )
    assert seller_created.json()["ticket"]["id"] == "DDT-2026-002"
    assert [t["id"] for t in client.get("/api/tickets?role=seller").json()] == ["DDT-2026-002"]

    reset_store()
    assert [t["id"] for t in client.get("/api/tickets?role=deal_desk").json()] == [
        "DDT-2026-001",
        "DDT-2026-002",
    ]

    assert (
        client.post(
            "/api/tickets", json={"finding_id": "GD-02", "role": "seller", "note": ""}
        ).status_code
        == 403
    )


def test_blueprint_draft_then_handoff_ready(client):
    draft = client.post(
        "/api/export-blueprint", json={"role": "deal_desk", "include_open": True}
    )
    assert draft.status_code == 200
    draft_body = draft.json()["blueprint"]
    assert draft_body["ready_for_handoff"] is False
    assert draft_body["approved_findings"] == []
    assert len(draft_body["open_findings"]) == 9
    assert "**Ready for handoff:** NO - approve at least one finding" in draft_body["markdown"]

    client.post("/api/findings/GD-02/decision", json={"action": "approve", "role": "deal_desk"})
    client.post("/api/tickets", json={"finding_id": "GD-01", "role": "deal_desk", "note": "VPC risk"})
    ready = client.post(
        "/api/export-blueprint", json={"role": "deal_desk", "include_open": True}
    ).json()["blueprint"]
    assert ready["ready_for_handoff"] is True
    assert [finding["id"] for finding in ready["approved_findings"]] == ["GD-02"]
    assert len(ready["open_findings"]) == 8
    assert [ticket["id"] for ticket in ready["tickets"]] == ["DDT-2026-001"]
    assert "# Delivery Handoff Blueprint - Meridian Global Logistics (MGL)" in ready["markdown"]
    assert BANNER in ready["markdown"]
    assert "## 6. Ownership Transfer" in ready["markdown"]
    assert "GD-02" in ready["markdown"]
    assert ready["json_payload"]["synthetic"] is True
    assert ready["json_payload"]["banner"] == BANNER
    assert ready["json_payload"]["margin_at_risk_approved_usd"] == 558000.0

    seller_draft = client.post(
        "/api/export-blueprint", json={"role": "seller", "include_open": True}
    ).json()["blueprint"]
    assert seller_draft["approved_findings"] == []
    assert all(f["access_level"] == "seller" for f in seller_draft["open_findings"])


def test_audit_log_falls_back_to_the_seed_baseline(client):
    fresh = client.get("/api/audit-log")
    assert fresh.status_code == 200
    body = fresh.json()
    assert body["source"] == "seed"
    assert body["public_mode"] is False
    assert body["banner"] == BANNER
    assert body["total_entries"] == 10
    assert body["entries"][0]["event_type"] == "seed_baseline"
    assert body["entries"][0]["timestamp"] == "2026-02-14T09:00:00Z"
    assert sum(1 for e in body["entries"] if e["event_type"] == "finding_routed") == 9
    assert all(entry["system_generated"] is True for entry in body["entries"])

    client.post(
        "/api/findings/GD-01/decision", json={"action": "approve", "role": "seller"}
    )
    runtime = client.get("/api/audit-log").json()
    assert runtime["source"] == "runtime"
    assert runtime["entries"][-1]["event_type"] == "decision"
    assert runtime["entries"][-1]["finding_id"] == "GD-01"
    assert runtime["entries"][-1]["system_generated"] is False

    limited = client.get("/api/audit-log?limit=1").json()
    assert limited["total_entries"] == 1
    assert limited["entries"][0]["event_type"] == "decision"
    assert client.get("/api/audit-log?limit=0").status_code == 422


def test_clause_lookup_is_rbac_filtered(client):
    seller = client.get("/api/clause-lookup", params={"query": "32%", "role": "seller"}).json()
    assert seller["matches"] == []
    assert seller["searched_documents"] == 8
    deal_desk = client.get("/api/clause-lookup", params={"query": "32%", "role": "deal_desk"}).json()
    assert len(deal_desk["matches"]) >= 1
    assert all(match["access_level"] == "deal_desk" for match in deal_desk["matches"])
    assert deal_desk["searched_documents"] == 12

    msa = client.get(
        "/api/clause-lookup",
        params={"query": "Master Services Agreement", "role": "seller", "limit": 3},
    ).json()
    assert len(msa["matches"]) <= 3
    assert any(m["doc_name"] == "01_msa_2026_master_services.md" for m in msa["matches"])
    assert client.get("/api/clause-lookup", params={"query": "x", "role": "seller"}).status_code == 200
    assert client.get("/api/clause-lookup", params={"query": ""}).status_code == 422


def test_tools_endpoint_lists_the_mcp_catalog(client):
    body = client.get("/api/tools").json()
    names = [tool["name"] for tool in body["tools"]]
    assert names == [
        "full_account_audit",
        "margin_rules_check",
        "clause_lookup",
        "flag_deal_desk_ticket",
        "export_delivery_blueprint",
    ]
    assert all(tool["description"] for tool in body["tools"])


def test_security_headers_are_set_on_api_and_static_responses(client):
    for path in ("/api/health", "/api/meta", "/api/does-not-exist"):
        response = client.get(path)
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert "default-src 'self'" in response.headers["Content-Security-Policy"]
        assert "max-age=63072000" in response.headers["Strict-Transport-Security"]
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "camera=()" in response.headers["Permissions-Policy"]
        assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"


def test_static_metadata_files_are_served(client):
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert "text/plain" in robots.headers["content-type"]
    assert "Sitemap:" in robots.text
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert "application/xml" in sitemap.headers["content-type"]
    assert "<urlset" in sitemap.text
    favicon = client.get("/favicon.svg")
    assert favicon.status_code == 200
    assert "image/svg+xml" in favicon.headers["content-type"]
    assert "<svg" in favicon.text
    og_image = client.get("/og-image.png")
    assert og_image.status_code == 200
    assert og_image.headers["content-type"] == "image/png"
    assert og_image.content.startswith(b"\x89PNG")
    assert "deal-auditor.ssc-i.com" in robots.text
    assert "https://deal-auditor.ssc-i.com/" in sitemap.text


def test_built_frontend_is_served_with_spa_fallback(client, tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        "<!doctype html><html><body><div id=\"root\"></div></body></html>",
        encoding="utf-8",
    )
    (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")
    monkeypatch.setattr(main_module, "DIST", dist)

    root = client.get("/")
    assert root.status_code == 200
    assert "text/html" in root.headers["content-type"]
    assert 'id="root"' in root.text

    asset = client.get("/assets/app.js")
    assert asset.status_code == 200
    assert "console.log" in asset.text

    fallback = client.get("/some/deep/link")
    assert fallback.status_code == 200
    assert 'id="root"' in fallback.text

    api_missing = client.get("/api/does-not-exist")
    assert api_missing.status_code == 404
    assert "id=\"root\"" not in api_missing.text

    traversal = client.get("/../../etc/passwd")
    assert "root:" not in traversal.text


def test_root_returns_service_json_when_frontend_is_not_built(client, tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "DIST", tmp_path / "missing")
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "Deal-to-Production Revenue & Scope Auditor"
    assert body["banner"] == BANNER
    assert body["version"] == "1.0.0"


def test_env_example_defaults_are_documented_and_backend_env_is_sourced():
    env_example = (config.ROOT / ".env.example").read_text(encoding="utf-8")
    for needle in [
        "MOCK_MODE=true",
        "SUBQ_API_KEY=",
        "MARGIN_FLOOR=0.32",
        "PUBLIC_MODE=0",
        "CRON_SECRET=",
        "MAX_REQUEST_BODY_BYTES=65536",
        "RATE_LIMIT_MAX_REQUESTS=120",
    ]:
        assert needle in env_example
    assert (config.ROOT / ".env.example").read_text(encoding="utf-8") == (
        config.BACKEND_DIR / ".env.example"
    ).read_text(encoding="utf-8")
