"""OCR result artifact loading and provider failure classification."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from ocr_toolkit.common.markdown import inline_code, neutralize_quick_actions
from ocr_toolkit.common.redaction import redact_sensitive
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenMatcher, check_text
from ocr_toolkit.ocr_result import (
    OcrResultMalformed,
    OcrResultMissing,
    OcrResultTooLarge,
    load_ocr_result,
)
from ocr_toolkit.provider_failure import ProviderFailureReason
from ocr_toolkit.reporting.text import clean_text, compact_escaped_text
from ocr_toolkit.reporting.warnings import ocr_warning_text
from ocr_toolkit.result_contract import ReviewOutcome

__all__ = [
    "OcrResultMalformed",
    "OcrResultMissing",
    "OcrResultTooLarge",
    "llm_billing_failure_reason",
    "load_ocr_result",
    "normalize_coverage_diagnostics",
    "ocr_warning_text",
]

LLM_BILLING_FAILURE_RE = re.compile(
    r"(?i)\b("
    r"(?:http\s*)?status(?:[_\s]*code)?[\"']?\s*[:=]\s*[\"']?402|"
    r"code[\"']?\s*[:=]\s*[\"']?402|payment required|insufficient[_ -]?funds|insufficient user balance|"
    r"insufficient balance|insufficient[_ -]?quota|quota[_ -]?exceeded|"
    r"out of credits|credit balance"
    r")\b"
)

MAX_COVERAGE_DIAGNOSTICS = 160
MAX_COVERAGE_DIAGNOSTIC_BYTES = 24_000
MAX_COVERAGE_DETAIL_CHARS = 240
_COVERAGE_PATH_BUDGET = TextBudgets(4096, 12_000, 1)
FAILURE_REASON_LABELS = {
    "timeout": "review timed out",
    "provider": "provider request failed",
    "cancelled": "review cancelled",
    "configuration": "configuration failed",
    "input": "input could not be reviewed",
    "budget": "token limit reached",
    "panic": "unknown subtask failure",
    "unknown": "unknown subtask failure",
}


@dataclass(frozen=True, slots=True)
class CoverageDiagnostic:
    """Hold one safe actionable failed-file receipt."""

    path: str
    reason: str
    detail: str = ""


@dataclass(frozen=True, slots=True)
class CoverageDiagnostics:
    """Hold bounded diagnostics and explicit information loss counters."""

    records: tuple[CoverageDiagnostic, ...]
    omitted: int
    invalid: int
    failed_total: int
    unique_file_count: int
    budget_limited: int = 0

    @property
    def file_count(self) -> int | None:
        """Return a safe unique-file count only when every failure has a path."""

        return self.unique_file_count if self.unique_file_count > 0 and self.invalid == 0 else None

    def unreviewed_file_count(self, outcome: ReviewOutcome) -> int | None:
        """Count excluded, failed, and waived files when their paths are known."""

        if not (outcome.waived_count or outcome.excluded_count):
            return self.file_count
        selected_paths = outcome.unreviewed_selected_paths
        if selected_paths is None:
            return (
                None
                if outcome.failed_count or outcome.waived_count or self.failed_total
                else outcome.excluded_count
            )
        if any(not _safe_repository_path(path) for path in selected_paths):
            return None
        return len(selected_paths) + outcome.excluded_count


def _safe_repository_path(value: object) -> str:
    """Return one normalized repository-relative path or an empty value."""

    if not isinstance(value, str) or not value or len(value) > 1_024 or "\\" in value:
        return ""
    parts = value.split("/")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in parts):
        return ""
    if any(character == "\x7f" or ord(character) < 32 for character in value):
        return ""
    if redact_sensitive(value) != value:
        return ""
    return path.as_posix()


def _legacy_reason(warning: Any) -> str:
    """Map legacy warning shapes into a closed reviewer-facing vocabulary."""

    warning_type = clean_text(warning.get("type")) if isinstance(warning, dict) else ""
    text = f"{warning_type}\n{ocr_warning_text(warning)}".casefold()
    if "timeout" in text or "timed out" in text:
        return "review timed out"
    if "budget" in text or "token limit" in text:
        return "token limit reached"
    if "provider" in text or "request" in text:
        return "provider request failed"
    if "tool" in text and "loop" in text:
        return "tool loop failed"
    if "parse" in text or "invalid result" in text:
        return "result could not be parsed"
    return "unknown subtask failure"


def _safe_detail(value: object, reason: str) -> str:
    """Return optional redacted Markdown-neutral detail within a small budget."""

    text = compact_escaped_text(
        neutralize_quick_actions(redact_sensitive(clean_text(value))),
        MAX_COVERAGE_DETAIL_CHARS,
    )
    return "" if not text or text.casefold() == reason.casefold() else text


def _coverage_size(path: str, reason: str, detail: str = "") -> int:
    """Reserve UTF-8 bytes for an escaped coverage row and its delimiters."""
    return len((inline_code(path, escape_controls=True) + reason + detail).encode()) + 16


def _admitted_coverage_path(value: object, matcher: ForbiddenMatcher | None = None) -> str:
    """Check the repository path and its exact inline Markdown representation."""
    path = _safe_repository_path(value)
    if path and all(
        check_text(
            text,
            budgets=_COVERAGE_PATH_BUDGET,
            publication=True,
            forbidden_matcher=matcher,
            enabled=True,
        ).admitted
        for text in (path, inline_code(path, escape_controls=True))
    ):
        return path
    return ""


def project_failed_coverage(
    outcome: ReviewOutcome, matcher: ForbiddenMatcher
) -> dict[str, object] | None:
    """Keep only closed failures and independently admitted paths from the manifest."""
    if not outcome.failed_items or len(outcome.failed_items) != outcome.failed_count:
        return None
    records: list[dict[str, str]] = []
    seen: set[str] = set()
    invalid = omitted = size = 0
    for failure in sorted(outcome.failed_items, key=lambda item: (str(item.path), item.item_id)):
        path = _admitted_coverage_path(failure.path, matcher)
        if not path or path in seen:
            invalid += 1
            continue
        seen.add(path)
        row_size = _coverage_size(path, FAILURE_REASON_LABELS[failure.classification])
        if (
            len(records) >= MAX_COVERAGE_DIAGNOSTICS
            or size + row_size > MAX_COVERAGE_DIAGNOSTIC_BYTES
        ):
            omitted += 1
            continue
        records.append({"path": path, "classification": failure.classification})
        size += row_size
    return {
        "records": records,
        "invalid": invalid,
        "omitted": omitted,
        "budget_limited": _budget_path_count(outcome),
    }


def read_failed_coverage(value: Any, failed_count: int) -> CoverageDiagnostics | None:
    """Validate the bounded manifest projection carried by a filtered receipt."""
    if not isinstance(value, dict) or set(value) != {
        "records",
        "invalid",
        "omitted",
        "budget_limited",
    }:
        return None
    invalid, omitted, budget = (value[key] for key in ("invalid", "omitted", "budget_limited"))
    if any(type(n) is not int or not 0 <= n <= failed_count for n in (invalid, omitted, budget)):
        return None
    rows = value["records"]
    if (
        not isinstance(rows, list)
        or len(rows) > MAX_COVERAGE_DIAGNOSTICS
        or len(rows) + invalid + omitted != failed_count
    ):
        return None
    seen: set[str] = set()
    records = []
    size = shown_budget = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"path", "classification"}:
            return None
        path = _admitted_coverage_path(row["path"])
        classification = row["classification"]
        if (
            not path
            or path in seen
            or not isinstance(classification, str)
            or classification not in FAILURE_REASON_LABELS
        ):
            return None
        reason = FAILURE_REASON_LABELS[classification]
        seen.add(path)
        records.append(CoverageDiagnostic(path, reason))
        size += _coverage_size(path, reason)
        shown_budget += classification == "budget"
    if (
        size > MAX_COVERAGE_DIAGNOSTIC_BYTES
        or not shown_budget <= budget <= shown_budget + invalid + omitted
    ):
        return None
    return CoverageDiagnostics(
        tuple(records), omitted, invalid, failed_count, len(records) + omitted, budget
    )


def normalize_coverage_diagnostics(
    outcome: ReviewOutcome,
    warnings: Sequence[Any],
    *,
    legacy_warning_fallback: bool = True,
) -> CoverageDiagnostics:
    """Normalize manifest failures or legacy warnings at the reporting boundary."""

    candidates: list[tuple[object, str, object]] = []
    if outcome.manifest_present:
        candidates.extend(
            (
                item.path,
                FAILURE_REASON_LABELS.get(item.classification, "unknown subtask failure"),
                item.reason,
            )
            for item in outcome.failed_items
        )
    elif outcome.kind == "partial" and legacy_warning_fallback:
        for warning in warnings:
            path = warning.get("file") or warning.get("path") if isinstance(warning, dict) else None
            candidates.append((path, _legacy_reason(warning), ocr_warning_text(warning)))

    records: list[CoverageDiagnostic] = []
    seen: set[tuple[str, str]] = set()
    invalid = 0
    for raw_path, reason, raw_detail in candidates:
        path = _safe_repository_path(raw_path)
        if not path:
            invalid += 1
            continue
        key = (path, reason)
        if key in seen:
            continue
        seen.add(key)
        records.append(CoverageDiagnostic(path, reason, _safe_detail(raw_detail, reason)))
    records.sort(key=lambda item: (item.path, item.reason, item.detail))
    unique_file_count = len({record.path for record in records})
    bounded: list[CoverageDiagnostic] = []
    size = 0
    for record in records[:MAX_COVERAGE_DIAGNOSTICS]:
        row_size = _coverage_size(record.path, record.reason, record.detail)
        if size + row_size > MAX_COVERAGE_DIAGNOSTIC_BYTES:
            break
        bounded.append(record)
        size += row_size
    return CoverageDiagnostics(
        records=tuple(bounded),
        omitted=len(records) - len(bounded),
        invalid=invalid,
        failed_total=len(seen) + invalid,
        unique_file_count=unique_file_count,
        budget_limited=_budget_path_count(outcome),
    )


def _budget_path_count(outcome: ReviewOutcome) -> int:
    """Count distinct budget-affected files with usable paths."""
    return len(
        {
            path
            for item in outcome.failed_items
            if item.classification == "budget" and (path := _safe_repository_path(item.path))
        }
    )


def llm_billing_failure_reason(
    warnings: Sequence[Any],
) -> ProviderFailureReason | None:
    """Map a legacy OCR billing warning to the shared safe provider reason."""

    for warning in warnings:
        text = ocr_warning_text(warning)
        if text and LLM_BILLING_FAILURE_RE.search(text):
            return ProviderFailureReason.RATE_OR_SPENDING_LIMIT
    return None
