"""Bind a live governed gateway to file history without caching tool results."""

from __future__ import annotations

import os
from typing import Any

from ocr_toolkit.mcp_config import MCPComposition, MCPConfigError, parse_mcp_servers
from ocr_toolkit.reporting.federation import valid_reconciliation


def private_settings(
    *, profile: str, composition: MCPComposition | None = None
) -> tuple[str, dict[str, str]]:
    """Use only inside a keyed comparison. The socket belongs to the current process."""
    source = os.environ.get("OCR_MCP_SERVERS_JSON", "")
    try:
        servers = parse_mcp_servers(source, profile=profile)
    except MCPConfigError as exc:
        raise ValueError("unavailable MCP registry") from exc
    if not servers or (composition is not None and tuple(servers) != composition.external_servers):
        raise ValueError("changed MCP registry")
    names = {
        source_name for spec in servers for _, source_name in (*spec.env_from, *spec.headers_from)
    } | {spec.token_from for spec in servers if spec.token_from is not None}
    values = {name: os.environ.get(name, "") for name in names}
    if not all(values.values()) or (
        composition is not None and tuple(sorted(set(values.values()))) != composition.secret_values
    ):
        raise ValueError("changed MCP credentials")
    return source, values


def completed_calls(federation: Any) -> bool:
    """Distinguish successful advisory use from missing or failed execution evidence."""
    if not valid_reconciliation(federation):
        return False
    receipt = federation["receipt"]
    return bool(
        receipt["schema"] == "ocr.federation/v2"
        and receipt["state"] == "finalized"
        and receipt["tools"]
        and all(
            federation["ocr_attempts"][alias] == row["attempted"] == row["completed"]
            for alias, row in receipt["tools"].items()
        )
    )
