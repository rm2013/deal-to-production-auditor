from __future__ import annotations

from app import config
from app.runtime import effective_audit_log, read_decisions, read_tickets
from app.security import (
    PUBLIC_MODE_REVIEW_MESSAGE,
    PUBLIC_MODE_TICKET_MESSAGE,
    SlidingWindowRateLimiter,
    get_limiters,
    reset_rate_limiters,
)


def _enable_public_mode(monkeypatch) -> None:
    monkeypatch.setenv("PUBLIC_MODE", "1")
    config.get_settings.cache_clear()


def test_public_mode_is_automatic_on_vercel_and_can_be_overridden(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    assert config.public_mode() is True
    monkeypatch.setenv("PUBLIC_MODE", "0")
    assert config.public_mode() is False
    monkeypatch.setenv("PUBLIC_MODE", "1")
    assert config.public_mode() is True
    monkeypatch.delenv("VERCEL")
    monkeypatch.delenv("PUBLIC_MODE")
    assert config.public_mode() is False
    monkeypatch.setenv("PUBLIC_MODE", "yes")
    assert config.public_mode() is True


def test_public_mode_blocks_review_and_ticket_mutations_but_allows_reads(client, monkeypatch):
    _enable_public_mode(monkeypatch)

    meta = client.get("/api/meta").json()
    assert meta["public_mode"] is True
    health = client.get("/api/health").json()
    assert health["public_mode"] is True

    decision = client.post(
        "/api/findings/GD-01/decision", json={"action": "approve", "role": "seller"}
    )
    assert decision.status_code == 403
    assert decision.json()["detail"] == PUBLIC_MODE_REVIEW_MESSAGE

    ticket = client.post(
        "/api/tickets", json={"finding_id": "GD-01", "role": "seller", "note": "x"}
    )
    assert ticket.status_code == 403
    assert ticket.json()["detail"] == PUBLIC_MODE_TICKET_MESSAGE

    audit = client.post("/api/audit", json={"role": "seller"})
    assert audit.status_code == 200
    assert len(audit.json()["findings"]) == 5
    assert client.post("/api/eval").status_code == 200
    assert client.post("/api/export-blueprint", json={"role": "seller"}).status_code == 200

    # Nothing was written to the runtime state; the seeded baseline is served.
    assert not config.audit_log_path().exists()
    assert read_decisions() == {}
    assert read_tickets() == []
    entries, source = effective_audit_log()
    assert source == "seed"
    assert len(entries) == 10
    log = client.get("/api/audit-log").json()
    assert log["public_mode"] is True
    assert log["source"] == "seed"


def test_public_mode_403_responses_keep_security_headers(client, monkeypatch):
    _enable_public_mode(monkeypatch)
    response = client.post(
        "/api/findings/GD-01/decision", json={"action": "approve", "role": "seller"}
    )
    assert response.status_code == 403
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]


def test_nightly_reset_requires_cron_secret_and_clears_runtime_state(client, monkeypatch):
    # No CRON_SECRET configured -> 503.
    response = client.get("/api/internal/nightly-reset")
    assert response.status_code == 503
    assert "CRON_SECRET" in response.json()["detail"]

    # Seed some runtime state.
    client.post(
        "/api/findings/GD-01/decision", json={"action": "approve", "role": "seller"}
    )
    client.post("/api/tickets", json={"finding_id": "GD-01", "role": "seller", "note": "x"})
    assert read_decisions() != {}
    assert read_tickets() != []
    assert effective_audit_log()[1] == "runtime"

    monkeypatch.setenv("CRON_SECRET", "test-secret-value")
    assert client.get("/api/internal/nightly-reset").status_code == 401
    assert (
        client.get(
            "/api/internal/nightly-reset", headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )
    ok = client.get(
        "/api/internal/nightly-reset", headers={"Authorization": "Bearer test-secret-value"}
    )
    assert ok.status_code == 200
    marker = ok.json()
    assert marker["schedule"] == "0 3 * * *"
    assert marker["public_mode"] is False
    assert marker["reset_at"]
    assert len(marker["cleared"]) == 3
    assert read_decisions() == {}
    assert read_tickets() == []
    assert effective_audit_log()[1] == "seed"

    health = client.get("/api/health").json()
    assert health["nightly_reset"]["cron_secret_configured"] is True
    assert health["nightly_reset"]["last_reset"] == marker["reset_at"]

    # The route also accepts POST (useful for manual invocations).
    assert (
        client.post(
            "/api/internal/nightly-reset", headers={"Authorization": "Bearer test-secret-value"}
        ).status_code
        == 200
    )


def test_general_rate_limit_returns_429_with_retry_after(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_MAX_REQUESTS", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    reset_rate_limiters()

    first = client.get("/api/health")
    second = client.get("/api/health")
    third = client.get("/api/health")
    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.json()["detail"] == "Rate limit exceeded. Please retry later."
    assert third.headers["Retry-After"]
    assert third.headers["X-RateLimit-Limit"] == "2"
    assert third.headers["X-RateLimit-Remaining"] == "0"
    assert third.headers["X-Frame-Options"] == "DENY"


def test_mutation_rate_limit_is_separate_from_reads(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_MAX_REQUESTS", "10")
    monkeypatch.setenv("RATE_LIMIT_MUTATION_MAX_REQUESTS", "1")
    reset_rate_limiters()

    assert client.get("/api/health").status_code == 200
    assert client.post("/api/audit", json={"role": "seller"}).status_code == 200
    assert client.post("/api/audit", json={"role": "seller"}).status_code == 429
    # Reads are still allowed: the mutation limiter is separate.
    assert client.get("/api/health").status_code == 200


def test_request_body_limit_returns_413(client, monkeypatch):
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "10")
    response = client.post("/api/audit", json={"role": "seller"})
    assert response.status_code == 413
    assert "maximum is 10 bytes" in response.json()["detail"]
    assert response.headers["X-Frame-Options"] == "DENY"


def test_sliding_window_limiter_tracks_window_and_retry_after():
    clock = {"now": 100.0}
    limiter = SlidingWindowRateLimiter(2, 60, clock=lambda: clock["now"])
    allowed, info = limiter.allow("visitor")
    assert allowed is True and info["remaining"] == 1
    allowed, info = limiter.allow("visitor")
    assert allowed is True and info["remaining"] == 0
    allowed, info = limiter.allow("visitor")
    assert allowed is False
    assert info["remaining"] == 0
    assert info["retry_after"] == 60
    assert limiter.allow("other-visitor")[0] is True
    clock["now"] = 161.0
    assert limiter.allow("visitor")[0] is True
    limiter.reset()
    assert limiter.allow("visitor")[0] is True


def test_limiters_rebuild_when_config_changes(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_MAX_REQUESTS", "3")
    reset_rate_limiters()
    assert get_limiters()["general"].max_requests == 3
    monkeypatch.setenv("RATE_LIMIT_MAX_REQUESTS", "7")
    assert get_limiters()["general"].max_requests == 7


def test_cors_allows_local_dev_and_rejects_unknown_origins(client):
    allowed = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    blocked = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") != "https://evil.example"
