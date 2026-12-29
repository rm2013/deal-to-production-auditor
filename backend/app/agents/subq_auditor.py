"""SubQ Savant ultra-long-context auditor with prompt-caching metadata."""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import (
    HITL_CONFIDENCE_THRESHOLD,
    HITL_MARGIN_IMPACT_THRESHOLD_USD,
    estimate_cost,
    get_settings,
    golden_dataset_path,
)
from ..corpus_loader import (
    VaultDocument,
    count_tokens,
    derive_access_level,
    format_documents_for_prompt,
    total_tokens,
)
from ..models import Citation, DealFinding, Role
from .margin_guardrails import run_guardrail


class AuditorError(RuntimeError):
    """Raised when a live SubQ/OpenAI audit cannot be completed."""


@dataclass
class FindingDraft:
    finding: DealFinding
    guardrail_key: str | None = None


@dataclass
class AuditUsage:
    provider: str
    model: str
    prompt_tokens: int
    cached_tokens: int
    output_tokens: int
    cache_hit_rate: float
    estimated_cost_usd: float
    latency_ms: int
    prompt_cache_key: str
    simulated: bool

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.output_tokens

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "cached_tokens": self.cached_tokens,
            "output_tokens": self.output_tokens,
            "cache_hit_rate": round(self.cache_hit_rate, 4),
            "estimated_cost_usd": self.estimated_cost_usd,
            "latency_ms": self.latency_ms,
            "prompt_cache_key": self.prompt_cache_key,
            "simulated": self.simulated,
        }


@dataclass
class AuditResult:
    drafts: list[FindingDraft]
    usage: AuditUsage
    raw_response: str = ""
    notes: list[str] = field(default_factory=list)


SYSTEM_PROMPT = """You are the SubQ full-account commercial auditor for a Forward Deployed Engineering team.
You receive the ENTIRE enterprise account vault in one context: MSA, SOWs, change orders, rate cards,
email addenda, QBR decks, SLA logs, margin guidelines, postmortems, security requirements and a new RFP.

Your job is cross-document reconciliation, not summarization. Find contradictions, unpriced scope,
delivery commitments that conflict with history, compliance obligations that are not priced, and
margin leakage. Compare the NEW RFP against every historical document, including small email addenda
and internal margin guidance.

Rules:
1. Every finding must cite at least one document with a VERBATIM quote copied exactly from the document. Keep each exact_quote under 400 characters and escape embedded double quotes as \\" so the JSON stays valid.
2. Never estimate dollar impact. Set estimated_margin_impact_usd to null; deterministic Python guardrails price findings.
3. Do not invent documents, clauses or numbers.
4. Prefer findings that require two or more documents to prove. A single-document observation is only valid if it is a real commercial issue.
5. Do not flag resolved incidents, requirements already covered by a Change Order, or renewal rules that do not apply to a new order.
6. confidence_score must reflect evidence strength: 0.9+ when multiple exact quotes reconcile, 0.7-0.89 when one document is indirect, below 0.7 when ambiguous.

Return strict JSON only:
{"findings":[{"id":"FND-001","title":"...","category":"margin_leakage|scope_creep|delivery_risk|compliance_gap",
"severity":"critical|high|medium|low","summary":"...","confidence_score":0.0,
"citations":[{"doc_name":"exact_file_name.md","section":"clause or slide","exact_quote":"..."}]}]}
"""


def _golden_items() -> list[dict[str, Any]]:
    path: Path = golden_dataset_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("items", []))


def _cache_key(model: str, documents: list[VaultDocument]) -> str:
    digest = hashlib.sha256()
    digest.update(SYSTEM_PROMPT.encode("utf-8"))
    digest.update(model.encode("utf-8"))
    for doc in sorted(documents, key=lambda d: d.doc_name):
        digest.update(doc.doc_name.encode("utf-8"))
        digest.update(doc.raw.encode("utf-8"))
    return digest.hexdigest()[:16]


def _usage(
    *,
    provider: str,
    model: str,
    prompt_tokens: int,
    cached_tokens: int,
    output_tokens: int,
    latency_ms: int,
    cache_key: str,
    simulated: bool,
) -> AuditUsage:
    cached_tokens = max(0, min(cached_tokens, prompt_tokens))
    cache_hit_rate = cached_tokens / prompt_tokens if prompt_tokens else 0.0
    return AuditUsage(
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        cached_tokens=cached_tokens,
        output_tokens=output_tokens,
        cache_hit_rate=cache_hit_rate,
        estimated_cost_usd=estimate_cost(prompt_tokens, cached_tokens, output_tokens),
        latency_ms=latency_ms,
        prompt_cache_key=cache_key,
        simulated=simulated,
    )


def _mock_audit(documents: list[VaultDocument], role: Role) -> AuditResult:
    settings = get_settings()
    # The fixture is generated from the full golden dataset on purpose: MOCK_MODE
    # exercises the output-RBAC path (hidden_findings_count) as well as the input
    # filter. Live mode only ever sees the documents passed in.
    drafts: list[FindingDraft] = []
    for item in _golden_items():
        if item.get("kind") != "trap" or not item.get("mock_subq_detected"):
            continue
        check = run_guardrail(item["guardrail"])
        citations = [Citation(**citation) for citation in item["citations"]]
        access = derive_access_level([citation.doc_name for citation in citations])
        confidence = float(item["mock_subq_confidence"])
        route = (
            "hitl_deal_desk"
            if confidence < HITL_CONFIDENCE_THRESHOLD
            or check.impact_usd >= HITL_MARGIN_IMPACT_THRESHOLD_USD
            else "deal_summary"
        )
        finding = DealFinding(
            id=item["id"],
            title=item["title"],
            category=item["category"],
            severity=item["severity"],
            summary=item["summary"],
            estimated_margin_impact_usd=check.impact_usd,
            confidence_score=confidence,
            access_level=access,
            route=route,
            citations=citations,
            status="pending",
        )
        drafts.append(FindingDraft(finding=finding, guardrail_key=item["guardrail"]))

    prompt_tokens = total_tokens(documents) + count_tokens(SYSTEM_PROMPT)
    cached = int(prompt_tokens * settings.mock_cache_hit_rate)
    usage = _usage(
        provider="mock",
        model=settings.active_model,
        prompt_tokens=prompt_tokens,
        cached_tokens=cached,
        output_tokens=1_200,
        latency_ms=settings.mock_subq_latency_ms,
        cache_key=_cache_key(settings.active_model, documents),
        simulated=True,
    )
    return AuditResult(
        drafts=drafts,
        usage=usage,
        notes=[
            "MOCK_MODE: deterministic full-vault fixtures and simulated warm-cache metadata; the API response is RBAC-filtered per role.",
            f"RBAC is applied to the corpus sent to the auditor (role={role}) and to the returned findings.",
        ],
    )


def _scan_finding_objects(text: str) -> list[str]:
    """Extract balanced {...} objects from the findings array, one at a time."""
    key = text.find('"findings"')
    if key < 0:
        return []
    start = text.find("[", key)
    if start < 0:
        return []
    objects: list[str] = []
    depth = 0
    in_string = False
    escape = False
    object_start: int | None = None
    for index in range(start + 1, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            if depth == 0:
                object_start = index
            depth += 1
        elif char == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and object_start is not None:
                    objects.append(text[object_start : index + 1])
                    object_start = None
        elif char == "]" and depth == 0:
            break
    return objects


def _extract_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise AuditorError(f"Model response did not contain a JSON object: {raw[:240]}")
    candidate = text[start : end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError as exc:
        first_error = exc

    # Repair 1: trailing commas before a closing brace/bracket.
    repaired = re.sub(r",\s*([}\]])", r"\1", candidate)
    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        pass

    # Repair 2: use json-repair when available (handles unescaped quotes, missing commas).
    try:
        from json_repair import repair_json
    except ImportError:
        repair_json = None  # type: ignore[assignment]
    if repair_json is not None:
        try:
            library_payload = repair_json(repaired, return_objects=True)
        except Exception:  # noqa: BLE001 - a malformed model response must never crash the audit
            library_payload = None
        if isinstance(library_payload, dict) and isinstance(
            library_payload.get("findings"), list
        ):
            library_findings = [
                item for item in library_payload["findings"] if isinstance(item, dict)
            ]
            if library_findings:
                return {
                    "findings": library_findings,
                    "_repair": {
                        "dropped_findings": 0,
                        "original_error": str(first_error),
                        "strategy": "json_repair",
                    },
                }

    # Repair 3: salvage individually valid finding objects (e.g. one unescaped quote).
    objects = _scan_finding_objects(repaired)
    valid: list[dict[str, Any]] = []
    dropped = 0
    for obj in objects:
        try:
            parsed = json.loads(obj)
        except json.JSONDecodeError:
            dropped += 1
            continue
        if isinstance(parsed, dict):
            valid.append(parsed)
        else:
            dropped += 1
    if valid:
        return {
            "findings": valid,
            "_repair": {
                "dropped_findings": dropped,
                "original_error": str(first_error),
            },
        }
    raise AuditorError(f"Model returned invalid JSON: {first_error}") from first_error


def _coerce_finding(
    raw: dict[str, Any], index: int, allowed_docs: set[str]
) -> FindingDraft | None:
    citations: list[Citation] = []
    seen: set[tuple[str, str]] = set()
    for citation in raw.get("citations") or []:
        if not isinstance(citation, dict):
            continue
        doc_name = str(citation.get("doc_name", ""))
        quote = str(citation.get("exact_quote", "")).strip()
        if doc_name not in allowed_docs or not quote:
            continue
        key = (doc_name, quote)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            Citation(
                doc_name=doc_name,
                section=str(citation.get("section", "unspecified")),
                exact_quote=quote,
            )
        )
    if not citations:
        return None

    category = raw.get("category")
    if category not in ("margin_leakage", "scope_creep", "delivery_risk", "compliance_gap"):
        category = "compliance_gap"
    severity = raw.get("severity")
    if severity not in ("critical", "high", "medium", "low"):
        severity = "medium"
    try:
        confidence = float(raw.get("confidence_score", 0.5))
    except (TypeError, ValueError):
        confidence = 0.5
    confidence = max(0.0, min(1.0, confidence))
    access = derive_access_level([citation.doc_name for citation in citations])

    finding = DealFinding(
        id=str(raw.get("id") or f"FND-{index:03d}"),
        title=str(raw.get("title") or "Untitled finding"),
        category=category,  # type: ignore[arg-type]
        severity=severity,  # type: ignore[arg-type]
        summary=str(raw.get("summary") or ""),
        estimated_margin_impact_usd=None,
        confidence_score=confidence,
        access_level=access,
        route="deal_summary",
        citations=citations,
        status="pending",
    )
    return FindingDraft(finding=finding, guardrail_key=None)


def _live_audit(documents: list[VaultDocument], role: Role) -> AuditResult:
    settings = get_settings()
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - dependency is in requirements
        raise AuditorError("The openai package is required for live mode.") from exc

    if settings.subq_api_key:
        api_key, base_url, model, provider = (
            settings.subq_api_key,
            settings.subq_base_url,
            settings.subq_model,
            "subq",
        )
    elif settings.openai_api_key:
        api_key, base_url, model, provider = (
            settings.openai_api_key,
            settings.openai_base_url,
            settings.openai_model,
            "openai",
        )
    else:
        raise AuditorError(
            "MOCK_MODE is false but neither SUBQ_API_KEY nor OPENAI_API_KEY is configured."
        )

    client = OpenAI(api_key=api_key, base_url=base_url)
    vault_text = format_documents_for_prompt(documents)
    user_prompt = (
        f"Acting role: {role}. The new expansion RFP is 12_new_expansion_rfp_2026.md.\n"
        "Audit the entire vault below. Reconcile the RFP against the MSA, legacy rate cards, "
        "email addenda, SOWs, change orders, QBR, SLA log, margin guidelines, postmortem and "
        "security requirements. Return strict JSON.\n\n"
        f"{vault_text}"
    )
    cache_key = _cache_key(model, documents)
    started = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            # SubQ Savant requires the default temperature (1) and rejects an
            # explicit temperature=0, so the parameter is intentionally omitted.
            # It is a reasoning model: the output budget must cover hidden
            # reasoning plus the final JSON answer.
            max_tokens=settings.subq_max_output_tokens,
        )
    except Exception as exc:  # pragma: no cover - network dependent
        raise AuditorError(f"Live audit request failed: {exc}") from exc
    latency_ms = int((time.perf_counter() - started) * 1000)

    raw = response.choices[0].message.content or ""
    if not raw.strip():
        finish_reason = response.choices[0].finish_reason
        completion_details = getattr(response.usage, "completion_tokens_details", None)
        reasoning_tokens = (
            getattr(completion_details, "reasoning_tokens", 0)
            if completion_details
            else 0
        )
        raise AuditorError(
            "SubQ returned no content "
            f"(finish_reason={finish_reason}, reasoning_tokens={reasoning_tokens}, "
            f"max_output_tokens={settings.subq_max_output_tokens}). "
            "The model is a reasoning model: increase SUBQ_MAX_OUTPUT_TOKENS if it "
            "exhausted the output budget before producing the JSON answer."
        )
    payload = _extract_json(raw)
    drafts: list[FindingDraft] = []
    notes: list[str] = []
    repair = payload.pop("_repair", None)
    if repair:
        notes.append(
            "JSON repair: kept "
            f"{len(payload.get('findings') or [])} finding(s), dropped "
            f"{repair.get('dropped_findings', 0)} malformed object(s)."
        )
    allowed_docs = {doc.doc_name for doc in documents}
    for index, item in enumerate(payload.get("findings") or [], start=1):
        if not isinstance(item, dict):
            continue
        draft = _coerce_finding(item, index, allowed_docs)
        if draft is None:
            notes.append(f"Dropped finding {index}: no citation to a known document.")
            continue
        drafts.append(draft)

    usage_data = response.usage
    prompt_tokens = int(getattr(usage_data, "prompt_tokens", 0) or 0)
    output_tokens = int(getattr(usage_data, "completion_tokens", 0) or 0)
    details = getattr(usage_data, "prompt_tokens_details", None)
    cached_tokens = int(getattr(details, "cached_tokens", 0) or 0) if details else 0
    usage = _usage(
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        cached_tokens=cached_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
        cache_key=cache_key,
        simulated=False,
    )
    return AuditResult(drafts=drafts, usage=usage, raw_response=raw, notes=notes)


def audit_account(documents: list[VaultDocument], role: Role) -> AuditResult:
    if get_settings().mock_mode:
        return _mock_audit(documents, role)
    return _live_audit(documents, role)
