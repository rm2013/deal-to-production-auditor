"""MCP-style tool catalog and the clause lookup implementation."""

from __future__ import annotations

from ..corpus_loader import visible_documents
from ..models import (
    ClauseLookupResponse,
    ClauseMatch,
    Role,
    ToolCatalogResponse,
    ToolDefinition,
    ToolParameter,
)

_TOOLS: list[ToolDefinition] = [
    ToolDefinition(
        name="full_account_audit",
        description=(
            "Send the entire Enterprise Account Vault to SubQ in one cached context and "
            "return cross-document commercial and delivery findings with verbatim citations."
        ),
        parameters=[
            ToolParameter(name="role", type="string", description="seller or deal_desk", required=True),
            ToolParameter(name="focus", type="string", description="Optional audit focus, e.g. 'expansion RFP'"),
        ],
    ),
    ToolDefinition(
        name="margin_rules_check",
        description=(
            "Run deterministic Python guardrails for CPI delta, gross-margin floor, SLA "
            "credit exposure, rate-card supersession and delivery feasibility."
        ),
        parameters=[
            ToolParameter(name="finding_id", type="string", description="Finding to price", required=True),
            ToolParameter(name="rule_key", type="string", description="Optional explicit guardrail key"),
        ],
    ),
    ToolDefinition(
        name="clause_lookup",
        description=(
            "Search the RBAC-visible account vault for a clause id, term or dollar figure "
            "and return exact line matches with document names."
        ),
        parameters=[
            ToolParameter(name="query", type="string", description="Clause id or search term", required=True),
            ToolParameter(name="role", type="string", description="seller or deal_desk", required=True),
            ToolParameter(name="limit", type="integer", description="Maximum matches (default 20)"),
        ],
    ),
    ToolDefinition(
        name="flag_deal_desk_ticket",
        description=(
            "Create a Deal Desk ticket for a HITL finding. Requires a visible finding id "
            "and records the acting role, severity and deterministic margin impact."
        ),
        parameters=[
            ToolParameter(name="finding_id", type="string", description="Finding id", required=True),
            ToolParameter(name="role", type="string", description="Acting role", required=True),
            ToolParameter(name="note", type="string", description="Optional reviewer note"),
        ],
    ),
    ToolDefinition(
        name="export_delivery_blueprint",
        description=(
            "Export approved findings into a reusable Markdown and JSON delivery handoff "
            "blueprint with scope, assumptions, risks and ownership transfer."
        ),
        parameters=[
            ToolParameter(name="role", type="string", description="seller or deal_desk", required=True),
            ToolParameter(name="include_open", type="boolean", description="Include pending items as open risks"),
        ],
    ),
]


def tool_catalog() -> ToolCatalogResponse:
    return ToolCatalogResponse(tools=_TOOLS)


def clause_lookup(role: Role, query: str, limit: int = 20) -> ClauseLookupResponse:
    needle = query.strip().lower()
    documents = visible_documents(role)
    matches: list[ClauseMatch] = []
    if needle:
        for doc in documents:
            for line_number, line in enumerate(doc.body.splitlines(), start=1):
                if needle in line.lower():
                    matches.append(
                        ClauseMatch(
                            doc_name=doc.doc_name,
                            access_level=doc.access_level,
                            line_number=line_number,
                            text=line.strip(),
                        )
                    )
                    if len(matches) >= limit:
                        break
            if len(matches) >= limit:
                break
    return ClauseLookupResponse(
        query=query,
        role=role,
        matches=matches,
        searched_documents=len(documents),
    )
