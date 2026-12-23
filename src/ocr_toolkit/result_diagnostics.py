"""Project hostile result documents into closed, count-only failure diagnostics."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ocr_toolkit.evidence.actions import MAX_ACTION_CALLS, validate_action_counts
from ocr_toolkit.result_contract import LEGACY_OUTCOMES, MANIFEST_OUTCOMES

RESULT_KEYS = frozenset(
    {
        "status",
        "llm",
        "trace_id",
        "message",
        "summary",
        "tool_calls",
        "comments",
        "groups",
        "warnings",
        "project_summary",
        "resume",
        "session_id",
        "manifest",
        "retry_report",
    }
)
RESULT_STATUSES = frozenset((*LEGACY_OUTCOMES, *MANIFEST_OUTCOMES))


EVIDENCE_UNCONFIRMED_EXIT = 76
TARGET_HEAD_CHANGED_EXIT = 77
_WARNING = b'[ocr] WARNING: MCP server "ocr_toolkit_evidence" '
_START = b'[ocr] WARNING: failed to start MCP server "ocr_toolkit_evidence":'
_EVIDENCE_NAMES = (
    b"ocr_toolkit_evidence",
    b"ocr_toolkit_evidence_search",
    b"ocr_toolkit_evidence_coverage",
)
_REGISTRATION = frozenset(
    _WARNING + prefix + b'"' + name + b'" ' + suffix
    for name in _EVIDENCE_NAMES
    for prefix, suffix in (
        (b"tool ", b"conflicts with built-in tool, skipping"),
        (b"tool ", b"conflicts with already-registered tool, skipping"),
        (b"allowed tool ", b"not found in server's tool list"),
    )
)


def evidence_warnings(stderr: bytes) -> frozenset[str]:
    """Project exact upstream warnings; discard names, arguments and error detail."""
    facts = set()
    for line in stderr.split(b"\n"):
        line = line.removesuffix(b"\r")
        if line.startswith(_START):
            facts.add("server-start-failed")
        elif line in _REGISTRATION:
            facts.add("tool-registration-warning")
    return frozenset(facts)


def _start_cause(detail: bytes) -> str:
    """Unwrap only the built-in server and the SDK's two startup methods."""
    for prefix in (
        b'connect to MCP server "ocr_toolkit_evidence": ',
        b'list tools from MCP server "ocr_toolkit_evidence": ',
        b"connection closed: ",
        b'calling "initialize": ',
        b'calling "tools/list": ',
    ):
        detail = detail.removeprefix(prefix)
    if detail == b"context deadline exceeded":
        return "init-deadline"
    if detail in (
        b"EOF",
        b"unexpected EOF",
        b"stdout closed",
        b"client is closing",
        b"server is closing",
    ):
        return "stdout-closed"
    if match := re.fullmatch(rb"exit status ([1-9][0-9]{0,2})", detail):
        code = int(match[1])
        if code <= 255:
            return f"process-exited exit_code={code}"
    if detail in (b"signal: killed", b"signal: terminated", b"signal: segmentation fault"):
        return "process-exited"
    if detail.startswith(
        (
            b"unsupported protocol version:",
            b"JSON-RPC error",
            b"jsonrpc2: invalid ",
            b"invalid character ",
            b"json: cannot unmarshal ",
            b"unexpected end of JSON input",
            b"invalid request",
            b"method not found",
        )
    ):
        return "protocol-error"
    return "unknown"


def evidence_start_cause(stderr: bytes) -> str:
    """Conflicting or unfamiliar native failures cannot establish one cause."""
    causes = {
        _start_cause(line[len(_START) :].strip())
        for line in stderr.split(b"\n")
        if line.startswith(_START)
    }
    return causes.pop() if len(causes) == 1 else "unknown"


def evidence_rejection_cause(
    warnings: frozenset[str] | None,
    protocol: dict[str, int] | None,
    actions: dict[str, dict[str, int]] | None,
) -> str:
    if warnings is None:
        return "unknown"
    if "server-start-failed" in warnings:
        return "evidence server not available to OCR"
    if "tool-registration-warning" in warnings:
        return "tools listed but not registered or not confirmed by OCR"
    if (
        protocol
        and protocol["initialize"]
        and protocol["sessions_started"] == protocol["closed_without_calls"] > 0
        and protocol["tools/list"] >= protocol["sessions_started"]
        and actions
        and not any(actions["attempted"].values())
    ):
        return "tools listed but not called"
    return "unknown"


def _count(value: object) -> int | None:
    """Accept only bounded counters, never booleans or numeric text."""

    return value if type(value) is int and 0 <= value <= MAX_ACTION_CALLS else None


@dataclass(frozen=True, slots=True)
class ResultDiagnostic:
    """Retain only closed facts from the exact document seen by finalization."""

    status: str
    keys: tuple[str, ...]
    unknown_keys: int
    manifest_present: bool
    tool_calls: str
    telemetry_detail: str
    total: int | None
    evidence_calls: int | None
    exit_code: int | None
    summary_attempted: int | None
    summary_completed: int | None

    def render(self) -> str:
        """Render bounded public facts without repository or provider text."""

        def shown(value: int | None) -> str:
            return "unavailable" if value is None else str(value)

        return (
            f"OCR result diagnostics: status={self.status} keys=[{','.join(self.keys)}] "
            f"unknown_keys={self.unknown_keys} manifest={'present' if self.manifest_present else 'absent'} "
            f"tool_calls={self.tool_calls} ocr_exit_code={shown(self.exit_code)} "
            f"telemetry_detail={self.telemetry_detail} "
            f"reported_total={shown(self.total)} reported_evidence_calls={shown(self.evidence_calls)} "
            f"summary_receipt={'unavailable' if self.summary_attempted is None else 'available'} "
            f"summary_attempted={shown(self.summary_attempted)} "
            f"summary_completed={shown(self.summary_completed)}"
        )


def result_diagnostic(
    payload: dict[str, object],
    *,
    exit_code: int | None,
    action_counts: object,
) -> ResultDiagnostic:
    """Observe result shape before admission without conferring admission authority."""

    status = payload.get("status")
    telemetry = payload.get("tool_calls")
    total = None
    evidence = None
    state = "missing" if "tool_calls" not in payload else "null" if telemetry is None else "invalid"
    detail = (
        "missing-field"
        if state == "missing"
        else "explicit-null"
        if state == "null"
        else "not-object"
    )
    if isinstance(telemetry, dict):
        total = _count(telemetry.get("total"))
        by_tool = telemetry.get("by_tool")
        detail = "total-invalid" if total is None else "by-tool-not-object"
        if total is not None and isinstance(by_tool, dict):
            primary = _count(by_tool.get("ocr_toolkit_evidence", 0))
            detail = "evidence-count-invalid" if primary is None else "evidence-exceeds-total"
            if primary is not None and primary <= total:
                state = "present"
                evidence = primary
                detail = (
                    "evidence-entry-absent"
                    if "ocr_toolkit_evidence" not in by_tool
                    else "evidence-zero"
                    if primary == 0
                    else "evidence-reported"
                )
    actions = validate_action_counts(action_counts)
    return ResultDiagnostic(
        status if isinstance(status, str) and status in RESULT_STATUSES else "unknown",
        tuple(sorted(RESULT_KEYS.intersection(payload))),
        sum(key not in RESULT_KEYS for key in payload),
        "manifest" in payload,
        state,
        detail,
        total,
        evidence,
        exit_code if type(exit_code) is int and -(2**31) <= exit_code < 2**32 else None,
        actions["attempted"]["summary"] if actions is not None else None,
        actions["completed"]["summary"] if actions is not None else None,
    )
