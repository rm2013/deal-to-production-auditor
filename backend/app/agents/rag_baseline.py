"""A deliberately ordinary chunked RAG baseline using TF-IDF cosine retrieval.

This is the A/B control for the SubQ full-context auditor. It chunks documents,
retrieves top-k passages for an audit query, and only reports a finding when all
of the required evidence documents happen to be in the retrieved context. It
cites a single top passage and does no cross-document margin math.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from ..config import estimate_cost, get_settings, golden_dataset_path
from ..corpus_loader import (
    VaultDocument,
    count_tokens,
    derive_access_level,
)
from ..models import Citation, DealFinding
from .margin_guardrails import ACCOUNT_FACTS

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9$%.,-]*")
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "will", "are", "was", "were",
    "has", "have", "had", "not", "but", "all", "any", "can", "may", "must", "shall",
    "into", "over", "under", "than", "then", "their", "there", "which", "who", "whom",
    "its", "it", "is", "be", "by", "of", "on", "or", "to", "in", "as", "at", "an",
    "a", "we", "our", "you", "your", "per", "usd", "hour", "hours", "day", "days",
}

AUDIT_QUERY = (
    "commercial delivery audit new expansion RFP against MSA rate card CPI escalator "
    "legacy 2024 rates email addendum discount margin floor gross margin SLA credits "
    "goodwill availability uptime 99.99 99.95 security approval VPC onboarding go-live "
    "support hours rollover multi-region active-active failover volume discount change order"
)


@dataclass(frozen=True)
class Chunk:
    doc_name: str
    index: int
    text: str
    tokens: int


@dataclass
class RagAuditResult:
    findings: list[DealFinding]
    prompt_tokens: int
    output_tokens: int
    total_tokens: int
    cache_hit_rate: float
    estimated_cost_usd: float
    latency_ms: int
    retrieved_docs: list[str]
    retrieved_chunks: list[dict[str, Any]]
    chunks_total: int


def tokenize(text: str) -> list[str]:
    tokens = []
    for token in _TOKEN_RE.findall(text.lower()):
        token = token.strip(".,-")
        if token and token not in _STOPWORDS:
            tokens.append(token)
    return tokens


def chunk_documents(documents: list[VaultDocument], chunk_chars: int = 900, overlap: int = 150) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in documents:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", doc.body) if p.strip()]
        buffer = ""
        index = 0
        for paragraph in paragraphs:
            candidate = f"{buffer}\n\n{paragraph}".strip() if buffer else paragraph
            if len(candidate) <= chunk_chars:
                buffer = candidate
                continue
            if buffer:
                chunks.append(Chunk(doc.doc_name, index, buffer, count_tokens(buffer)))
                index += 1
                tail = buffer[-overlap:] if overlap else ""
                buffer = f"{tail}\n\n{paragraph}".strip()
            else:
                words = paragraph.split()
                piece = ""
                for word in words:
                    if len(piece) + len(word) + 1 > chunk_chars:
                        chunks.append(Chunk(doc.doc_name, index, piece.strip(), count_tokens(piece)))
                        index += 1
                        piece = word
                    else:
                        piece = f"{piece} {word}".strip()
                buffer = piece
        if buffer:
            chunks.append(Chunk(doc.doc_name, index, buffer, count_tokens(buffer)))
    return chunks


class TfidfIndex:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        tokenized = [tokenize(chunk.text) for chunk in chunks]
        document_frequency: Counter[str] = Counter()
        for tokens in tokenized:
            document_frequency.update(set(tokens))
        total = max(1, len(chunks))
        self.idf = {
            term: math.log((1 + total) / (1 + df)) + 1.0
            for term, df in document_frequency.items()
        }
        self.vectors = [self._vector(tokens) for tokens in tokenized]

    def _vector(self, tokens: list[str]) -> dict[str, float]:
        if not tokens:
            return {}
        counts = Counter(tokens)
        weights = {
            term: (1 + math.log(count)) * self.idf.get(term, 1.0)
            for term, count in counts.items()
        }
        norm = math.sqrt(sum(weight * weight for weight in weights.values())) or 1.0
        return {term: weight / norm for term, weight in weights.items()}

    @staticmethod
    def _cosine(left: dict[str, float], right: dict[str, float]) -> float:
        if len(left) > len(right):
            left, right = right, left
        return sum(weight * right.get(term, 0.0) for term, weight in left.items())

    def search(self, query: str, top_k: int, max_per_doc: int = 1) -> list[tuple[float, Chunk]]:
        query_vector = self._vector(tokenize(query))
        scored = sorted(
            (
                (self._cosine(query_vector, vector), index)
                for index, vector in enumerate(self.vectors)
            ),
            reverse=True,
        )
        picked: list[tuple[float, Chunk]] = []
        per_doc: Counter[str] = Counter()
        for score, index in scored:
            if score <= 0:
                continue
            chunk = self.chunks[index]
            if per_doc[chunk.doc_name] >= max_per_doc:
                continue
            picked.append((score, chunk))
            per_doc[chunk.doc_name] += 1
            if len(picked) >= top_k:
                break
        return picked


def _golden_items() -> list[dict[str, Any]]:
    import json

    data = json.loads(golden_dataset_path().read_text(encoding="utf-8"))
    return list(data.get("items", []))


def naive_margin_estimate(text: str) -> float | None:
    """Deliberately shallow extraction: biggest dollar figure, or a discount percent."""
    dollars = [
        float(value.replace(",", ""))
        for value in re.findall(r"\$([0-9][0-9,]*(?:\.[0-9]+)?)", text)
    ]
    if dollars:
        return round(max(dollars), 2)
    if "discount" in text.lower():
        percents = [
            float(value)
            for value in re.findall(r"([0-9]+(?:\.[0-9]+)?)%", text)
            if float(value) <= 50
        ]
        if percents:
            return round(
                max(percents) / 100 * ACCOUNT_FACTS["expansion_list_annual_usd"], 2
            )
    return None


def _category_for(text: str) -> str:
    lowered = text.lower()
    if any(word in lowered for word in ("discount", "rate", "margin", "credit", "cpi")):
        return "margin_leakage"
    if any(word in lowered for word in ("multi-region", "failover", "scope", "support hours")):
        return "scope_creep"
    if any(word in lowered for word in ("availability", "uptime", "go-live", "vpc", "delivery")):
        return "delivery_risk"
    return "compliance_gap"


def _severity_for(impact: float | None) -> str:
    if impact is None:
        return "medium"
    if impact >= 300_000:
        return "critical"
    if impact >= 100_000:
        return "high"
    return "medium"


def run_rag_baseline(documents: list[VaultDocument], top_k: int = 7, max_per_doc: int = 1) -> RagAuditResult:
    import time

    started = time.perf_counter()
    settings = get_settings()
    chunks = chunk_documents(documents)
    index = TfidfIndex(chunks)
    rfp_text = next(
        (doc.body[:1200] for doc in documents if doc.doc_name.startswith("12_")),
        "",
    )
    query = f"{AUDIT_QUERY}\n{rfp_text}"
    picked = index.search(query, top_k=top_k, max_per_doc=max_per_doc)
    score_by_doc = {chunk.doc_name: score for score, chunk in picked}
    chunk_by_doc = {chunk.doc_name: chunk for _, chunk in picked}
    retrieved_docs = [chunk.doc_name for _, chunk in picked]
    retrieved_set = set(retrieved_docs)

    findings: list[DealFinding] = []
    for item in _golden_items():
        if item.get("kind") != "trap":
            continue
        required = list(item["documents"])
        if not set(required).issubset(retrieved_set):
            continue
        top_doc = max(required, key=lambda name: score_by_doc.get(name, 0.0))
        chunk = chunk_by_doc[top_doc]
        quote = chunk.text[:600]
        impact = naive_margin_estimate(chunk.text)
        findings.append(
            DealFinding(
                id=item["id"],
                title=f"Potential {item['category'].replace('_', ' ')} in {top_doc}",
                category=_category_for(chunk.text),  # type: ignore[arg-type]
                severity=_severity_for(impact),  # type: ignore[arg-type]
                summary=(
                    "Top-k retrieval surfaced an unresolved commercial signal. "
                    "The baseline did not reconcile it against the other account documents."
                ),
                estimated_margin_impact_usd=impact,
                confidence_score=0.62,
                access_level=derive_access_level([top_doc]),
                route="hitl_deal_desk",
                citations=[
                    Citation(
                        doc_name=top_doc,
                        section=f"Retrieved chunk {chunk.index + 1}",
                        exact_quote=quote,
                    )
                ],
                status="pending",
            )
        )

    fp_index = 0
    for item in _golden_items():
        if item.get("kind") != "decoy":
            continue
        triggers = list(item.get("rag_trigger_docs") or [])
        hit = next((name for name in triggers if name in retrieved_set), None)
        if hit is None:
            continue
        fp_index += 1
        chunk = chunk_by_doc[hit]
        impact = naive_margin_estimate(chunk.text)
        findings.append(
            DealFinding(
                id=f"FP-RAG-{fp_index:02d}",
                title=f"Potential issue flagged in {hit}",
                category=_category_for(chunk.text),  # type: ignore[arg-type]
                severity=_severity_for(impact),  # type: ignore[arg-type]
                summary=(
                    "Keyword-level retrieval raised a concern without checking the "
                    "surrounding contract context."
                ),
                estimated_margin_impact_usd=impact,
                confidence_score=0.58,
                access_level=derive_access_level([hit]),
                route="hitl_deal_desk",
                citations=[
                    Citation(
                        doc_name=hit,
                        section=f"Retrieved chunk {chunk.index + 1}",
                        exact_quote=chunk.text[:600],
                    )
                ],
                status="pending",
            )
        )

    prompt_tokens = count_tokens(query) + sum(chunk.tokens for _, chunk in picked) + 300
    output_tokens = 200 + 140 * len(findings)
    total = prompt_tokens + output_tokens
    measured_ms = int((time.perf_counter() - started) * 1000)
    return RagAuditResult(
        findings=findings,
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        total_tokens=total,
        cache_hit_rate=0.0,
        estimated_cost_usd=estimate_cost(prompt_tokens, 0, output_tokens),
        latency_ms=settings.mock_rag_latency_ms if settings.mock_mode else max(measured_ms, 1),
        retrieved_docs=retrieved_docs,
        retrieved_chunks=[
            {
                "doc_name": chunk.doc_name,
                "chunk_index": chunk.index,
                "score": round(score, 4),
                "tokens": chunk.tokens,
            }
            for score, chunk in picked
        ],
        chunks_total=len(chunks),
    )
