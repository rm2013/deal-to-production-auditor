"""Loads the Enterprise Account Vault, counts tokens, and applies RBAC."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache

from .config import vault_dir
from .models import Role

_FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


@dataclass(frozen=True)
class VaultDocument:
    doc_name: str
    doc_id: str
    title: str
    date: str
    access_level: Role
    owner: str
    body: str
    raw: str
    tokens: int


def count_tokens(text: str) -> int:
    """Approximate token count (4 characters per token) without a model tokenizer."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    match = _FRONTMATTER.match(raw)
    if not match:
        return {}, raw
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()
    return meta, match.group(2)


@lru_cache(maxsize=1)
def load_vault() -> tuple[VaultDocument, ...]:
    documents: list[VaultDocument] = []
    for path in sorted(vault_dir().glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(raw)
        access = meta.get("access_level", "seller").strip()
        if access not in ("seller", "deal_desk"):
            access = "seller"
        documents.append(
            VaultDocument(
                doc_name=path.name,
                doc_id=meta.get("doc_id", path.stem),
                title=meta.get("title", path.stem.replace("_", " ").title()),
                date=meta.get("date", ""),
                access_level=access,  # type: ignore[arg-type]
                owner=meta.get("owner", ""),
                body=body.strip(),
                raw=raw,
                tokens=count_tokens(raw),
            )
        )
    return tuple(documents)


def document_map() -> dict[str, VaultDocument]:
    return {doc.doc_name: doc for doc in load_vault()}


def get_document(doc_name: str) -> VaultDocument | None:
    return document_map().get(doc_name)


def visible_documents(role: Role) -> list[VaultDocument]:
    docs = list(load_vault())
    if role == "deal_desk":
        return docs
    return [doc for doc in docs if doc.access_level == "seller"]


def derive_access_level(doc_names: list[str]) -> Role:
    """A finding inherits the strictest access level of any document it cites."""
    docs = document_map()
    for name in doc_names:
        doc = docs.get(name)
        if doc is not None and doc.access_level == "deal_desk":
            return "deal_desk"
    return "seller"


def total_tokens(documents: list[VaultDocument]) -> int:
    return sum(doc.tokens for doc in documents)


def format_documents_for_prompt(documents: list[VaultDocument]) -> str:
    blocks: list[str] = []
    for doc in documents:
        header = (
            f'<document doc_name="{doc.doc_name}" doc_id="{doc.doc_id}" '
            f'access_level="{doc.access_level}" date="{doc.date}">'
        )
        blocks.append("\n".join([header, f"# {doc.title}", doc.body, "</document>"]))
    return "\n\n".join(blocks)
