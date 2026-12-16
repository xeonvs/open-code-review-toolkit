"""Serve bounded repository evidence through read-only MCP over stdio."""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import time
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO, cast

from ocr_toolkit import __version__
from ocr_toolkit.context.mcp import (
    GET_TOOL,
    LIST_TOOL,
    ContextMCPError,
    call_context_tool,
    tool_definitions,
)
from ocr_toolkit.context.store import ContextStore
from ocr_toolkit.diagrams.collector import DiagramCollector
from ocr_toolkit.diagrams.lifecycle import diagram_warning
from ocr_toolkit.diagrams.mcp import (
    DIAGRAM_TOOL_NAME,
    call_diagram_tool,
    diagram_status,
    optional_diagram_tool_definition,
)
from ocr_toolkit.evidence.actions import UNATTRIBUTED_ACTION, record_action
from ocr_toolkit.evidence.coverage import coverage_domains, record_in_coverage
from ocr_toolkit.evidence.model import CoverageRecord, EvidenceDelta, EvidenceRecord, RefRole
from ocr_toolkit.evidence.policy.schema import is_legacy_policy_value
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.evidence.store.values import evidence_redaction_scope
from ocr_toolkit.review_range import ReviewRange

TOOL_NAME = "ocr_toolkit_evidence"
SEARCH_TOOL_NAME = "ocr_toolkit_evidence_search"
COVERAGE_TOOL_NAME = "ocr_toolkit_evidence_coverage"
SERVER_NAME = "open-code-review-toolkit-evidence"
PROTOCOL_VERSION = "2025-11-25"
SUPPORTED_PROTOCOL_VERSIONS = {
    "2024-11-05",
    "2025-03-26",
    "2025-06-18",
    PROTOCOL_VERSION,
}
MAX_REQUEST_BYTES = 64_000
MAX_RESPONSE_BYTES = 64_000
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50
DEFAULT_SEARCH_RESULTS = 20
MAX_SEARCH_RESULTS = 50
MAX_SEARCH_QUERY_CHARS = 128
MAX_SEARCH_QUERY_TOKENS = 8
_SEARCH_OPERATOR_CHARACTERS = frozenset("*?[]{}()|\\^$~:=!<>`\"'")
_SEARCH_VALUE_KEYS: dict[str, frozenset[str]] = {
    "dotnet": frozenset(
        {"identity", "name", "value", "version", "project_path", "central_source_path"}
    ),
    "dependency": frozenset({"identity", "name", "package", "requirement", "version"}),
    "runtime": frozenset({"identity", "name", "runtime", "version"}),
    "container": frozenset({"digest", "identity", "image", "name", "tag", "version"}),
    "ci": frozenset({"digest", "identity", "image", "name", "tag", "version"}),
    "application": frozenset({"identity", "name", "version"}),
    "framework": frozenset({"framework", "identity", "name", "plugin", "version"}),
    "template": frozenset({"engine", "identity", "name", "path"}),
    "repository": frozenset(
        {"decision_id", "identity", "matched_paths", "name", "path", "scope", "scopes"}
    ),
    "ansible": frozenset({"collection", "group", "identity", "name", "role", "version"}),
}
_MISSING_REQUEST_ID = object()


class EvidenceMCPError(ValueError):
    """Describe one safe client-visible evidence MCP request error."""


@dataclass(frozen=True, slots=True)
class _Query:
    """Hold normalized list filters used to bind an opaque cursor."""

    kind: str | None
    delta_kind: str | None
    component: str | None
    ref: str | None

    def key(self) -> str:
        """Return a stable fingerprint for cursor/query binding."""

        value = json.dumps(
            {
                "component": self.component,
                "delta_kind": self.delta_kind,
                "kind": self.kind,
                "ref": self.ref,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _text_result(payload: object) -> dict[str, object]:
    """Return one MCP text result containing deterministic bounded JSON."""

    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if len(text.encode("utf-8")) > MAX_RESPONSE_BYTES - 1_024:
        raise EvidenceMCPError("evidence response exceeds the bounded response budget")
    return {"content": [{"type": "text", "text": text}]}


@evidence_redaction_scope()
def evidence_summary(store: EvidenceStore) -> dict[str, object]:
    """Build compact counts and immutable refs without detailed values."""

    kinds: dict[str, int] = {}
    components: dict[str, int] = {}
    changes: dict[str, int] = {}
    delta_kinds: dict[str, int] = {}
    for record in store.records:
        kinds[record.kind] = kinds.get(record.kind, 0) + 1
        components[record.component] = components.get(record.component, 0) + 1
    for delta in store.safe_deltas:
        changes[delta.change] = changes.get(delta.change, 0) + 1
        delta_kinds[delta.kind] = delta_kinds.get(delta.kind, 0) + 1
    coverage_states: dict[str, int] = {}
    for coverage_record in store.coverage:
        coverage_states[coverage_record.state.value] = (
            coverage_states.get(coverage_record.state.value, 0) + 1
        )
    policy_records = tuple(
        record
        for record in store.records
        if record.kind in {"repository.accepted_decision", "repository.guidance"}
    )
    mr_context_records = tuple(
        record for record in store.records if record.kind == "review.merge_request_context"
    )
    merge_request_context = {
        "contract": ("review.merge-request-context/v1" if mr_context_records else "absent"),
        "records": len(mr_context_records),
        "trust": "invocation" if mr_context_records else None,
        "content_role": "untrusted_data" if mr_context_records else None,
        "authoritative_for_actions": False,
    }
    policy = {
        "accepted_decisions": sum(
            record.kind == "repository.accepted_decision" for record in policy_records
        ),
        "guidance_documents": sum(
            record.kind == "repository.guidance" for record in policy_records
        ),
        "structured_target_records": sum(
            not is_legacy_policy_value(record.value)
            and record.ref.value in {"base", "policy"}
            and record.trust.value == "target_repository"
            for record in policy_records
        ),
        "legacy_text_records": sum(
            is_legacy_policy_value(record.value) for record in policy_records
        ),
        "target_only": all(
            record.ref.value in {"base", "policy"} and record.trust.value == "target_repository"
            for record in policy_records
        ),
        "authoritative_for_actions": False,
    }
    return {
        "schema_version": store.schema_version,
        "policy": policy,
        "merge_request_context": merge_request_context,
        "policy_ref": store.policy.commit_sha if store.policy else None,
        "target": store.target.commit_sha if store.target else None,
        "target_context": {
            "records": sum(record.ref is RefRole.TARGET for record in store.records),
            "trust": "target_repository" if store.target else None,
            "content_role": "untrusted_code_evidence" if store.target else None,
            "authoritative_for_policy": False,
            "absence_authoritative": False,
        },
        "coverage_contract": ("repository.evidence-coverage/v1" if store.coverage else "absent"),
        "base": store.base.commit_sha if store.base else None,
        "head": store.head.commit_sha if store.head else None,
        "records": len(store.records),
        "coverage_records": len(store.coverage),
        "coverage_states": dict(sorted(coverage_states.items())),
        "kinds": dict(sorted(kinds.items())),
        "components": dict(sorted(components.items())),
        "deltas": dict(sorted(changes.items())),
        "delta_kinds": dict(sorted(delta_kinds.items())),
        "diagnostics": sorted(store.diagnostics),
    }


def _optional_filter(arguments: dict[str, object], name: str) -> str | None:
    """Read one bounded optional exact-match filter."""

    value = arguments.get(name)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > 256:
        raise EvidenceMCPError(f"{name} must be a non-empty string of at most 256 characters")
    if any(
        character == "\x7f" or unicodedata.category(character) in {"Cc", "Cf"}
        for character in value
    ):
        raise EvidenceMCPError(f"{name} must not contain control or format characters")
    return value


def _encode_cursor(offset: int, query: _Query) -> str:
    """Encode an opaque, query-bound self-validating pagination position."""

    state = f"{offset}:{query.key()}"
    checksum = hashlib.sha256(f"ocr-evidence-v1:{state}".encode()).hexdigest()[:16]
    return base64.urlsafe_b64encode(f"{state}:{checksum}".encode()).decode().rstrip("=")


def _decode_cursor(value: object, query: _Query) -> int:
    """Validate and decode a cursor bound to the current filters."""

    if value is None or value == "":
        return 0
    if not isinstance(value, str) or len(value) > 256:
        raise EvidenceMCPError("cursor must be a bounded opaque string")
    try:
        padded = value + "=" * (-len(value) % 4)
        raw = base64.b64decode(padded, altchars=b"-_", validate=True).decode("ascii")
        offset_raw, fingerprint, checksum = raw.split(":")
        offset = int(offset_raw)
    except (UnicodeDecodeError, ValueError) as exc:
        raise EvidenceMCPError("cursor is invalid") from exc
    state = f"{offset}:{fingerprint}"
    expected = hashlib.sha256(f"ocr-evidence-v1:{state}".encode()).hexdigest()[:16]
    if offset < 0 or fingerprint != query.key() or checksum != expected:
        raise EvidenceMCPError("cursor is invalid for this evidence query")
    return offset


def _list_records(store: EvidenceStore, arguments: dict[str, object]) -> dict[str, object]:
    """Return one bounded deterministic page of filtered records."""

    query = _Query(
        kind=_optional_filter(arguments, "kind"),
        delta_kind=_optional_filter(arguments, "delta_kind"),
        component=_optional_filter(arguments, "component"),
        ref=_optional_filter(arguments, "ref"),
    )
    if query.delta_kind is not None and query.kind != "repository.evidence_delta":
        raise EvidenceMCPError("delta_kind requires kind=repository.evidence_delta")
    if query.kind == "repository.evidence_delta" and query.ref is not None:
        raise EvidenceMCPError("evidence deltas span base and head and do not accept ref")
    if query.ref not in {None, "base", "head", "policy", "target", "shared"}:
        raise EvidenceMCPError("ref must be base, head, policy, target, or shared")
    page_size = arguments.get("page_size", DEFAULT_PAGE_SIZE)
    if isinstance(page_size, bool) or not isinstance(page_size, int):
        raise EvidenceMCPError("page_size must be an integer")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise EvidenceMCPError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")
    offset = _decode_cursor(arguments.get("cursor"), query)
    if query.kind == "repository.evidence_delta":
        candidates: tuple[EvidenceRecord | CoverageRecord | EvidenceDelta, ...] = store.safe_deltas
    else:
        candidates = (*store.records, *store.coverage)
    records = [
        record
        for record in candidates
        if (query.kind is None or (isinstance(record, EvidenceDelta) or record.kind == query.kind))
        and (
            query.delta_kind is None
            or (isinstance(record, EvidenceDelta) and record.kind == query.delta_kind)
        )
        and (query.component is None or record.component == query.component)
        and (
            query.ref is None
            or (not isinstance(record, EvidenceDelta) and record.ref.value == query.ref)
        )
    ]
    if offset > len(records):
        raise EvidenceMCPError("cursor points beyond the available evidence")
    page = records[offset : offset + page_size]
    next_offset = offset + len(page)
    return {
        "records": [
            record.to_mcp_dict() if isinstance(record, EvidenceDelta) else record.to_dict()
            for record in page
        ],
        "next_cursor": _encode_cursor(next_offset, query) if next_offset < len(records) else None,
        "returned": len(page),
    }


def _get_record(store: EvidenceStore, arguments: dict[str, object]) -> dict[str, object]:
    """Return one record selected by its stable content-addressed ID."""

    record_id = arguments.get("id")
    valid_id = isinstance(record_id, str) and (
        (len(record_id) == 68 and record_id.startswith("ev1_"))
        or (len(record_id) == 69 and record_id.startswith(("cov1_", "del1_")))
    )
    if not valid_id:
        raise EvidenceMCPError("id must be a stable ev1, cov1, or del1 evidence identifier")
    all_records: tuple[EvidenceRecord | CoverageRecord | EvidenceDelta, ...] = (
        *store.records,
        *store.coverage,
        *store.safe_deltas,
    )
    record = next((item for item in all_records if item.id == record_id), None)
    if record is None:
        raise EvidenceMCPError("evidence record was not found")
    return {
        "record": (record.to_mcp_dict() if isinstance(record, EvidenceDelta) else record.to_dict())
    }


def _search_query(value: object) -> tuple[str, ...]:
    """Normalize one bounded literal query without accepting search operators."""

    if not isinstance(value, str) or not 1 <= len(value) <= MAX_SEARCH_QUERY_CHARS:
        raise EvidenceMCPError(
            f"query must contain between 1 and {MAX_SEARCH_QUERY_CHARS} characters"
        )
    if any(
        character in _SEARCH_OPERATOR_CHARACTERS or unicodedata.category(character) in {"Cc", "Cf"}
        for character in value
    ):
        raise EvidenceMCPError("query must be literal text without operators or controls")
    normalized = unicodedata.normalize("NFKC", value).casefold().strip()
    if len(normalized) > MAX_SEARCH_QUERY_CHARS:
        raise EvidenceMCPError("normalized query exceeds the character limit")
    if any(
        character in _SEARCH_OPERATOR_CHARACTERS or unicodedata.category(character) in {"Cc", "Cf"}
        for character in normalized
    ):
        raise EvidenceMCPError("query must be literal text without operators or controls")
    tokens = tuple(normalized.split())
    if not tokens or len(tokens) > MAX_SEARCH_QUERY_TOKENS:
        raise EvidenceMCPError(
            f"query must contain between 1 and {MAX_SEARCH_QUERY_TOKENS} literal tokens"
        )
    if any(token in {"and", "or", "not"} for token in tokens):
        raise EvidenceMCPError("query must be literal text without boolean operators")
    return tokens


def _search_scalars(value: object, allowed_keys: frozenset[str], *, key: str = "") -> list[str]:
    """Extract only per-kind allowlisted scalar leaves from one admitted value."""

    if isinstance(value, Mapping):
        result: list[str] = []
        for child_key, child in value.items():
            if isinstance(child_key, str):
                result.extend(_search_scalars(child, allowed_keys, key=child_key))
        return result
    if isinstance(value, (list, tuple)):
        if key not in allowed_keys:
            return []
        return [
            str(item)
            for item in value
            if isinstance(item, (str, int)) and not isinstance(item, bool)
        ]
    if key in allowed_keys and isinstance(value, (str, int)) and not isinstance(value, bool):
        return [str(value)]
    return []


def _normalized_search_fields(record: EvidenceRecord | EvidenceDelta) -> tuple[str, ...]:
    """Return normalized searchable fields without widening the response projection."""

    if isinstance(record, EvidenceDelta):
        values = [record.kind, record.component, record.identity]
        allowed = _SEARCH_VALUE_KEYS.get(record.kind.split(".", 1)[0], frozenset({"identity"}))
        values.extend(_search_scalars(record.before, allowed))
        values.extend(_search_scalars(record.after, allowed))
    else:
        values = [record.kind, record.component, record.source_path]
        allowed = _SEARCH_VALUE_KEYS.get(record.kind.split(".", 1)[0], frozenset({"identity"}))
        values.extend(_search_scalars(record.value, allowed))
    return tuple(unicodedata.normalize("NFKC", value).casefold() for value in values)


def _search_records(store: EvidenceStore, arguments: dict[str, object]) -> dict[str, object]:
    """Search admitted metadata and allowlisted scalars without returning matched values."""

    tokens = _search_query(arguments.get("query"))
    kind = _optional_filter(arguments, "kind")
    delta_kind = _optional_filter(arguments, "delta_kind")
    component = _optional_filter(arguments, "component")
    ref = _optional_filter(arguments, "ref")
    if delta_kind is not None and kind != "repository.evidence_delta":
        raise EvidenceMCPError("delta_kind requires kind=repository.evidence_delta")
    if kind == "repository.evidence_delta" and ref is not None:
        raise EvidenceMCPError("evidence deltas span base and head and do not accept ref")
    if ref not in {None, "base", "head", "policy", "target", "shared"}:
        raise EvidenceMCPError("ref must be base, head, policy, target, or shared")
    max_results = arguments.get("max_results", DEFAULT_SEARCH_RESULTS)
    if isinstance(max_results, bool) or not isinstance(max_results, int):
        raise EvidenceMCPError("max_results must be an integer")
    if not 1 <= max_results <= MAX_SEARCH_RESULTS:
        raise EvidenceMCPError(f"max_results must be between 1 and {MAX_SEARCH_RESULTS}")
    candidates: tuple[EvidenceRecord | EvidenceDelta, ...] = (*store.records, *store.safe_deltas)
    matches: list[dict[str, object]] = []
    total_matches = 0
    for record in candidates:
        if isinstance(record, EvidenceDelta):
            if kind not in {None, "repository.evidence_delta"}:
                continue
            if delta_kind is not None and record.kind != delta_kind:
                continue
            if ref is not None:
                continue
        elif kind is not None and record.kind != kind:
            continue
        if component is not None and record.component != component:
            continue
        if not isinstance(record, EvidenceDelta) and ref is not None and record.ref.value != ref:
            continue
        fields = _normalized_search_fields(record)
        if not all(any(token in field for field in fields) for token in tokens):
            continue
        total_matches += 1
        if len(matches) >= max_results:
            continue
        item: dict[str, object] = {
            "id": record.id,
            "kind": (
                "repository.evidence_delta" if isinstance(record, EvidenceDelta) else record.kind
            ),
            "component": record.component,
        }
        if isinstance(record, EvidenceDelta):
            item["delta_kind"] = record.kind
        else:
            item.update({"ref": record.ref.value, "source_path": record.source_path})
        matches.append(item)
    return {
        "schema_version": "ocr.evidence-search/v1",
        "matches": matches,
        "returned": len(matches),
        "total_matches": total_matches,
        "truncated": total_matches > len(matches),
    }


def _coverage_query(store: EvidenceStore, arguments: dict[str, object]) -> dict[str, object]:
    """Return whether one exact evidence scope can support a negative conclusion."""

    kind = _optional_filter(arguments, "kind")
    ref = _optional_filter(arguments, "ref")
    component = _optional_filter(arguments, "component")
    source_path = _optional_filter(arguments, "path")
    if kind is None:
        raise EvidenceMCPError("kind is required")
    if ref not in {"base", "head"}:
        raise EvidenceMCPError("ref must be base or head")
    matching_records = [
        record
        for record in store.records
        if record_in_coverage(record, kind, source_path)
        and record.ref.value == ref
        and (component is None or record.component == component)
    ]
    exact_scope = component is not None and source_path is not None
    domains = coverage_domains(kind)
    applicable = (
        [
            record
            for record in store.coverage
            if record.domain in domains
            and record.ref.value == ref
            and record.component == component
            and record.scope == source_path
        ]
        if exact_scope
        else []
    )
    state_counts: dict[str, int] = {}
    for record in applicable:
        state_counts[record.state.value] = state_counts.get(record.state.value, 0) + 1
    diagnostics = set(store.diagnostics)
    incomplete = any(
        diagnostic
        in {
            "global evidence record limit reached",
            "typed evidence was truncated by store byte limit",
            f"per-kind evidence record limit reached for {kind}",
            f"omitted ambiguous {kind} evidence value",
            f"omitted oversized {kind} evidence value",
            f"typed {kind} comparison incomplete; unsafe semantic deltas omitted",
        }
        for diagnostic in diagnostics
    )
    complete = (
        exact_scope
        and bool(applicable)
        and not incomplete
        and all(record.state.value == "complete" for record in applicable)
    )
    return {
        "schema_version": "ocr.evidence-coverage-query/v1",
        "state": "complete" if complete else "unknown",
        "matches": len(matching_records),
        "coverage_records": len(applicable),
        "coverage_states": dict(sorted(state_counts.items())),
        "truncated": incomplete,
        "absence_authoritative": complete and not matching_records,
    }


def call_tool(store: EvidenceStore, arguments: object) -> dict[str, object]:
    """Execute one closed, read-only evidence action."""

    if not isinstance(arguments, dict):
        raise EvidenceMCPError("tool arguments must be an object")
    typed = cast(dict[str, object], arguments)
    # The public schema is one union-shaped object. OCR/provider adapters may
    # materialize every declared property even when an action does not consume
    # it, so reject unknown names globally and let each action read only its own
    # fields.
    declared = {
        "action",
        "kind",
        "delta_kind",
        "component",
        "ref",
        "page_size",
        "cursor",
        "id",
    }
    unknown = set(typed) - declared
    if unknown:
        raise EvidenceMCPError(f"unsupported tool argument: {sorted(unknown)[0]}")

    action = typed.get("action")
    if action == "summary":
        payload = evidence_summary(store)
    elif action == "list":
        payload = _list_records(store, typed)
    elif action == "get":
        payload = _get_record(store, typed)
    else:
        raise EvidenceMCPError("action must be summary, list, or get")
    return _text_result(payload)


def call_named_tool(store: EvidenceStore, name: str, arguments: object) -> dict[str, object]:
    """Dispatch one fixed built-in evidence tool through its closed contract."""

    if name == TOOL_NAME:
        return call_tool(store, arguments)
    if not isinstance(arguments, dict):
        raise EvidenceMCPError("tool arguments must be an object")
    typed = cast(dict[str, object], arguments)
    if name == SEARCH_TOOL_NAME:
        unknown = set(typed) - {
            "query",
            "kind",
            "delta_kind",
            "component",
            "ref",
            "max_results",
        }
        if unknown:
            raise EvidenceMCPError(f"unsupported tool argument: {sorted(unknown)[0]}")
        return _text_result(_search_records(store, typed))
    if name == COVERAGE_TOOL_NAME:
        unknown = set(typed) - {"kind", "ref", "component", "path"}
        if unknown:
            raise EvidenceMCPError(f"unsupported tool argument: {sorted(unknown)[0]}")
        return _text_result(_coverage_query(store, typed))
    raise EvidenceMCPError("unknown built-in evidence tool")


def _tool_definition() -> dict[str, object]:
    """Return the versioned public MCP tool declaration."""

    return {
        "name": TOOL_NAME,
        "description": (
            "Read bounded, redacted repository evidence for immutable base/head refs and "
            "optional actual-target code context (ref=target). "
            "Use summary first, list to narrow, and get for one stable record. Query "
            "kind=repository.evidence_delta with optional delta_kind for base/head changes. "
            "Current structured decisions and guidance are target-derived non-authoritative "
            "context; compatible legacy text records preserve their explicit ref and trust. "
            "Missing facts support a negative conclusion only when applicable scoped coverage is complete; "
            "absent, partial, runtime-dependent, or unavailable coverage means unknown."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["summary", "list", "get"],
                    "description": (
                        "Use summary for counts, list to filter records, and get only after "
                        "list returns a stable record id."
                    ),
                },
                "kind": {
                    "type": "string",
                    "maxLength": 256,
                    "description": "Optional exact record-kind filter for action=list only.",
                },
                "delta_kind": {
                    "type": "string",
                    "maxLength": 256,
                    "description": (
                        "Optional original fact-kind filter for action=list with "
                        "kind=repository.evidence_delta only."
                    ),
                },
                "component": {
                    "type": "string",
                    "maxLength": 256,
                    "description": "Optional exact component filter for action=list only.",
                },
                "ref": {
                    "type": "string",
                    "enum": ["base", "head", "policy", "target", "shared"],
                    "description": "Optional immutable-ref filter for action=list only.",
                },
                "page_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_PAGE_SIZE,
                    "description": "Bounded page size for action=list only.",
                },
                "cursor": {
                    "type": "string",
                    "maxLength": 256,
                    "description": "Opaque next_cursor from a prior action=list call.",
                },
                "id": {
                    "type": "string",
                    "pattern": "^(ev1|cov1|del1)_[0-9a-f]{64}$",
                    "description": "Stable record id returned by action=list; action=get only.",
                },
            },
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    }


def _search_tool_definition() -> dict[str, object]:
    """Declare the literal, bounded evidence search tool."""

    return {
        "name": SEARCH_TOOL_NAME,
        "description": (
            "Locate unknown evidence records by bounded literal text after using the summary. "
            "Search covers admitted paths, identities, and per-kind allowlisted scalar fields; "
            "results contain stable IDs but never matched values. Use "
            "kind=repository.evidence_delta with optional delta_kind for base/head changes. "
            "Use the primary evidence tool with action=get for a selected ID."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["query"],
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": MAX_SEARCH_QUERY_CHARS,
                    "description": "One to eight literal NFKC/case-insensitive tokens; no operators.",
                },
                "kind": {"type": "string", "maxLength": 256},
                "delta_kind": {
                    "type": "string",
                    "maxLength": 256,
                    "description": (
                        "Optional original fact-kind filter with "
                        "kind=repository.evidence_delta only."
                    ),
                },
                "component": {"type": "string", "maxLength": 256},
                "ref": {"type": "string", "enum": ["base", "head", "policy", "target", "shared"]},
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_SEARCH_RESULTS,
                },
            },
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    }


def _coverage_tool_definition() -> dict[str, object]:
    """Declare the exact scoped absence-proof tool."""

    return {
        "name": COVERAGE_TOOL_NAME,
        "description": (
            "Check exact scoped evidence completeness before making a negative claim. "
            "absence_authoritative is true only for an exact component/path scope with "
            "applicable complete coverage and zero "
            "matching records and no truncation; every missing, partial, runtime-dependent, "
            "or unavailable scope returns unknown."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["kind", "ref"],
            "properties": {
                "kind": {
                    "type": "string",
                    "maxLength": 256,
                    "description": "Exact evidence kind and coverage domain.",
                },
                "ref": {"type": "string", "enum": ["base", "head"]},
                "component": {
                    "type": "string",
                    "maxLength": 256,
                    "description": "Exact evidence component required for authoritative absence.",
                },
                "path": {
                    "type": "string",
                    "maxLength": 256,
                    "description": (
                        "Exact manifest source path or plugin semantic coverage scope required for "
                        "authoritative absence."
                    ),
                },
            },
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    }


def evidence_tool_definitions() -> list[dict[str, object]]:
    """Return the fixed built-in evidence tools in stable routing order."""

    return [_tool_definition(), _search_tool_definition(), _coverage_tool_definition()]


def _success(request_id: object, result: object) -> dict[str, object]:
    """Create a JSON-RPC success response."""

    response: dict[str, object] = {"jsonrpc": "2.0", "result": result}
    if request_id is not _MISSING_REQUEST_ID:
        response["id"] = request_id
    return response


def _error(request_id: object, code: int, message: str) -> dict[str, object]:
    """Create a JSON-RPC error response without repository-derived details."""

    response: dict[str, object] = {
        "jsonrpc": "2.0",
        "error": {"code": code, "message": message},
    }
    if request_id is not _MISSING_REQUEST_ID:
        response["id"] = request_id
    return response


def _valid_envelope(raw: dict[str, object]) -> bool:
    if raw.get("jsonrpc") != "2.0":
        return False
    request_id = raw.get("id")
    if isinstance(request_id, str):
        try:
            request_id.encode("utf-8")
        except UnicodeError:
            return False
        return True
    return request_id is None or type(request_id) is int


def _known_call(params: object, *, context: bool, diagram: bool) -> bool:
    if not isinstance(params, dict):
        return False
    name = params.get("name")
    return isinstance(name, str) and (
        name in (TOOL_NAME, SEARCH_TOOL_NAME, COVERAGE_TOOL_NAME)
        or (context and name in (LIST_TOOL, GET_TOOL))
        or (diagram and name == DIAGRAM_TOOL_NAME)
    )


def handle_request(
    store: EvidenceStore | None,
    raw: object,
    context_store: ContextStore | None = None,
    *,
    action_receipt_path: Path | None = None,
    context_enabled: bool = False,
    diagram_collector: DiagramCollector | None = None,
    diagram_output_enabled: bool = False,
    request_bytes: int | None = None,
) -> dict[str, object] | None:
    """Handle one validated JSON-RPC request or notification."""

    if not isinstance(raw, dict) or not _valid_envelope(raw):
        return _error(None, -32600, "Invalid Request")
    request_id = raw.get("id", _MISSING_REQUEST_ID)
    method = raw.get("method")
    params = raw.get("params", {})
    if isinstance(method, str) and method.startswith("notifications/") and "id" not in raw:
        return None
    if method == "initialize":
        if not isinstance(params, dict):
            return _error(request_id, -32602, "Invalid params")
        version = params.get("protocolVersion")
        negotiated_version = (
            version
            if isinstance(version, str) and version in SUPPORTED_PROTOCOL_VERSIONS
            else PROTOCOL_VERSION
        )
        return _success(
            request_id,
            {
                "protocolVersion": negotiated_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
            },
        )
    if method == "ping":
        return _success(request_id, {})
    if method == "tools/list":
        tools = evidence_tool_definitions()
        if context_enabled or context_store is not None:
            tools.extend(tool_definitions())
        if diagram_output_enabled or diagram_collector is not None:
            tools.append(optional_diagram_tool_definition())
        return _success(request_id, {"tools": tools})
    if method == "tools/call":
        if not _known_call(
            params,
            context=context_enabled or context_store is not None,
            diagram=diagram_output_enabled or diagram_collector is not None,
        ):
            return _error(request_id, -32602, "Invalid tool call")
        if store is None:
            return _error(request_id, -32603, "Evidence unavailable")
        name = params.get("name")
        if (diagram_output_enabled or diagram_collector is not None) and name == DIAGRAM_TOOL_NAME:
            return _success(
                request_id,
                call_diagram_tool(
                    diagram_collector, params.get("arguments", {}), request_bytes=request_bytes
                ),
            )
        if isinstance(name, str) and name in {TOOL_NAME, SEARCH_TOOL_NAME, COVERAGE_TOOL_NAME}:
            arguments = params.get("arguments", {})
            if name == TOOL_NAME:
                action = arguments.get("action") if isinstance(arguments, dict) else None
                attempt_action = (
                    action
                    if isinstance(action, str) and action in {"summary", "list", "get"}
                    else UNATTRIBUTED_ACTION
                )
            else:
                action = "search" if name == SEARCH_TOOL_NAME else "coverage"
                attempt_action = action
            attempt_recorded = action_receipt_path is None
            if action_receipt_path is not None:
                try:
                    record_action(action_receipt_path, attempt_action)
                except (OSError, ValueError):
                    pass
                else:
                    attempt_recorded = True
            try:
                result = call_named_tool(store, str(name), arguments)
            except EvidenceMCPError as exc:
                return _success(
                    request_id,
                    {"content": [{"type": "text", "text": str(exc)}], "isError": True},
                )
            if action_receipt_path is not None and attempt_recorded:
                try:
                    record_action(action_receipt_path, action, completed=True)
                except (OSError, ValueError):
                    pass
            if (
                name == TOOL_NAME
                and action == "summary"
                and (diagram_output_enabled or diagram_collector is not None)
            ):
                # This optional metadata is not an evidence record or a
                # completeness claim. Preserve the ordinary summary if adding
                # it fails or would exceed the actual wire-response budget.
                try:
                    content = result.get("content")
                    if isinstance(content, list) and len(content) == 1:
                        payload = json.loads(content[0]["text"])
                        payload["diagram_output"] = diagram_status(diagram_collector)
                        augmented = _text_result(payload)
                        wire = json.dumps(
                            _success(request_id, augmented),
                            separators=(",", ":"),
                            ensure_ascii=False,
                        ).encode("utf-8")
                        if len(wire) <= MAX_RESPONSE_BYTES:
                            result = augmented
                except Exception:
                    diagram_warning()
            return _success(request_id, result)
        if context_store is not None and isinstance(name, str) and name in {LIST_TOOL, GET_TOOL}:
            try:
                result = call_context_tool(context_store, str(name), params.get("arguments", {}))
            except ContextMCPError as exc:
                return _success(
                    request_id,
                    {"content": [{"type": "text", "text": str(exc)}], "isError": True},
                )
            return _success(request_id, result)
        return _error(request_id, -32602, "Invalid tool call")
    return _error(request_id, -32601, "Method not found")


def _bounded_lines(stdin: TextIO) -> Iterator[str]:
    """Read protocol lines without allowing one request to grow without a bound."""

    while True:
        # TextIO limits code points rather than bytes. The byte check below remains
        # authoritative, while this cap prevents unbounded allocation before it.
        line = stdin.readline(MAX_REQUEST_BYTES + 2)
        if not line:
            return
        if not line.endswith("\n") or len(line.encode("utf-8")) > MAX_REQUEST_BYTES:
            yield ""
            while line and not line.endswith("\n"):
                line = stdin.readline(MAX_REQUEST_BYTES + 2)
            continue
        yield line


def _load_inputs(
    store_path: Path,
    context_path: Path | None,
    context_run_id: str,
    context_policy_digest: str,
    diagram_path: Path | None,
    diagram_run_id: str,
    action_receipt_path: Path | None,
    started: int,
) -> tuple[EvidenceStore, ContextStore | None, DiagramCollector | None] | None:
    """Load mandatory stores together once, after discovery, before any tool runs."""
    store = context_store = diagram_collector = None
    reading = time.monotonic_ns()
    source = "evidence"
    outcome = "store_loaded"
    try:
        store = EvidenceStore.read(store_path)
        if context_path is not None:
            source = "context"
            context_store = ContextStore.read(
                context_path,
                expected_run_id=context_run_id,
                expected_policy_digest=context_policy_digest,
                now=int(time.time()),
            )
    except (OSError, ValueError) as exc:
        io_error = isinstance(exc, OSError) or isinstance(exc.__cause__, OSError)
        outcome = source + ("-io" if io_error else "-invalid")
    ready = time.monotonic_ns()
    if action_receipt_path is not None:
        try:
            record_action(
                action_receipt_path,
                outcome,
                elapsed_ms=(ready - started) // 1_000_000,
                read_ms=(ready - reading) // 1_000_000,
            )
        except (OSError, ValueError):
            pass
    if outcome != "store_loaded" or store is None:
        print(f"Evidence MCP store failure: {outcome}", file=sys.stderr)
        return None
    if diagram_path is not None:
        try:
            if store.base is None or store.head is None:
                raise ValueError("diagram refs unavailable")
            diagram_collector = DiagramCollector(
                diagram_path,
                diagram_run_id,
                ReviewRange(store.base.commit_sha, store.head.commit_sha),
            )
        except Exception:
            diagram_warning()
    return store, context_store, diagram_collector


def serve(
    store_path: Path,
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
    *,
    action_receipt_path: Path | None = None,
    context_path: Path | None = None,
    context_run_id: str = "",
    context_policy_digest: str = "",
    diagram_path: Path | None = None,
    diagram_run_id: str = "",
) -> int:
    """Serve newline-delimited MCP JSON-RPC until the client closes stdin."""

    started = time.monotonic_ns()
    store = None
    context_store = None
    diagram_collector = None
    initialized = listed = False
    observed_no_calls = True
    if action_receipt_path is not None:
        try:
            record_action(action_receipt_path, "sessions_started")
        except (OSError, ValueError):
            observed_no_calls = False
    for line in _bounded_lines(stdin):
        protocol_event = ""
        has_request_id = True
        if not line or len(line.encode("utf-8")) > MAX_REQUEST_BYTES:
            observed_no_calls = False
            response = _error(None, -32700, "Request exceeds the byte limit")
        else:
            try:
                request = json.loads(line)
            except (json.JSONDecodeError, RecursionError):
                observed_no_calls = False
                response = _error(None, -32700, "Parse error")
            else:
                has_request_id = isinstance(request, dict) and "id" in request
                if isinstance(request, dict):
                    method = request.get("method")
                    if method in ("initialize", "tools/list"):
                        protocol_event = method
                    if (
                        method == "tools/call"
                        and store is None
                        and _valid_envelope(request)
                        and _known_call(
                            request.get("params"),
                            context=context_path is not None,
                            diagram=diagram_path is not None,
                        )
                    ):
                        loaded = _load_inputs(
                            store_path,
                            context_path,
                            context_run_id,
                            context_policy_digest,
                            diagram_path,
                            diagram_run_id,
                            action_receipt_path,
                            started,
                        )
                        if loaded is None:
                            return 2
                        store, context_store, diagram_collector = loaded
                    if (
                        method == "tools/call"
                        and isinstance(params := request.get("params"), dict)
                        and params.get("name") in (TOOL_NAME, SEARCH_TOOL_NAME, COVERAGE_TOOL_NAME)
                    ):
                        observed_no_calls = False
                response = handle_request(
                    store,
                    request,
                    context_store,
                    context_enabled=context_path is not None,
                    action_receipt_path=action_receipt_path,
                    diagram_collector=diagram_collector,
                    diagram_output_enabled=diagram_path is not None,
                    request_bytes=len(line.encode("utf-8")),
                )
        if response is None or not has_request_id:
            continue
        serialized = json.dumps(response, separators=(",", ":"), ensure_ascii=False)
        if len(serialized.encode("utf-8")) > MAX_RESPONSE_BYTES:
            protocol_event = ""
            safe_id = response.get("id")
            if not isinstance(safe_id, (str, int)) or isinstance(safe_id, bool):
                safe_id = None
            serialized = json.dumps(_error(safe_id, -32603, "Response exceeds the byte limit"))
            if len(serialized.encode("utf-8")) > MAX_RESPONSE_BYTES:
                serialized = json.dumps(_error(None, -32603, "Response exceeds the byte limit"))
        stdout.write(serialized + "\n")
        stdout.flush()
        if protocol_event and action_receipt_path is not None and "result" in response:
            try:
                elapsed = (time.monotonic_ns() - started) // 1_000_000
                record_action(
                    action_receipt_path,
                    protocol_event,
                    elapsed_ms=elapsed if protocol_event == "tools/list" and not listed else None,
                )
            except (OSError, ValueError):
                observed_no_calls = False
            else:
                initialized |= protocol_event == "initialize"
                listed |= initialized and protocol_event == "tools/list"
    if listed and observed_no_calls and action_receipt_path is not None:
        try:
            record_action(action_receipt_path, "closed_without_calls")
        except (OSError, ValueError):
            pass
    return 0
