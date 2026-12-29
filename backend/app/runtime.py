"""File-backed runtime state: audit log, HITL decisions and Deal Desk tickets.

State lives in small JSON/JSONL files so the app keeps working across
process restarts. On serverless deployments the paths point at /tmp and the
public read-only mode blocks mutations; the committed audit seed remains the
read-only baseline.
"""
from __future__ import annotations

import hmac
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import (
    audit_log_path,
    audit_seed_path,
    cron_secret,
    decisions_path,
    nightly_reset_marker_path,
    nightly_reset_schedule,
    public_mode,
    tickets_path,
)


def utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            entries.append(parsed)
    return entries


def append_audit_entry(
    entry: dict[str, Any], path: Path | str | None = None
) -> None:
    target = Path(path) if path else audit_log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")


def read_audit_log(path: Path | str | None = None) -> list[dict[str, Any]]:
    target = Path(path) if path else audit_log_path()
    return read_jsonl(target)


def effective_audit_log(
    limit: int | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Return (entries, source).

    Runtime entries take precedence; when the runtime log is empty or absent
    the committed system-generated seed baseline is shown instead.
    """
    runtime_entries = read_jsonl(audit_log_path())
    if runtime_entries:
        entries, source = runtime_entries, "runtime"
    else:
        seed_entries = read_jsonl(audit_seed_path())
        if seed_entries:
            entries, source = seed_entries, "seed"
        else:
            entries, source = [], "empty"
    if limit is not None and limit > 0:
        entries = entries[-limit:]
    return entries, source


def read_decisions() -> dict[str, dict[str, Any]]:
    data = _read_json(decisions_path(), {})
    return data if isinstance(data, dict) else {}


def write_decision(
    finding_id: str, status: str, role: str, timestamp: str | None = None
) -> dict[str, Any]:
    decisions = read_decisions()
    entry = {
        "finding_id": finding_id,
        "status": status,
        "role": role,
        "updated_at": timestamp or utc_now_iso(),
    }
    decisions[finding_id] = entry
    _write_json(decisions_path(), decisions)
    return entry


def read_tickets() -> list[dict[str, Any]]:
    data = _read_json(tickets_path(), [])
    return data if isinstance(data, list) else []


def write_tickets(tickets: list[dict[str, Any]]) -> None:
    _write_json(tickets_path(), tickets)


def add_ticket(ticket: dict[str, Any]) -> None:
    tickets = read_tickets()
    tickets.append(ticket)
    write_tickets(tickets)


def last_nightly_reset() -> dict[str, Any] | None:
    path = nightly_reset_marker_path()
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


def run_nightly_reset(authorization: str | None) -> dict[str, Any]:
    """Clear ephemeral runtime state. Requires ``Authorization: Bearer $CRON_SECRET``."""
    secret = cron_secret()
    if not secret:
        raise RuntimeError("Nightly reset is not configured: CRON_SECRET is required.")
    expected = f"Bearer {secret}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise PermissionError("Unauthorized")
    timestamp = utc_now_iso()
    cleared: list[str] = []
    audit = audit_log_path()
    audit.parent.mkdir(parents=True, exist_ok=True)
    audit.write_text("", encoding="utf-8")
    cleared.append(str(audit))
    decisions = decisions_path()
    _write_json(decisions, {})
    cleared.append(str(decisions))
    tickets = tickets_path()
    _write_json(tickets, [])
    cleared.append(str(tickets))
    marker = {
        "reset_at": timestamp,
        "public_mode": public_mode(),
        "schedule": nightly_reset_schedule(),
        "cleared": cleared,
    }
    marker_path = nightly_reset_marker_path()
    _write_json(marker_path, marker)
    return marker
