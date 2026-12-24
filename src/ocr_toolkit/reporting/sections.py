"""Pure shared finding, coverage and warning summary sections."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.common.markdown import inline_code as _inline_code
from ocr_toolkit.common.markdown import neutralize_quick_actions
from ocr_toolkit.common.redaction import redact_sensitive
from ocr_toolkit.reporting.metadata import (
    CATEGORY_EMOJI,
    OCR_FINDING_CATEGORY_ORDER,
    OCR_FINDING_SEVERITY_ORDER,
    SEVERITY_EMOJI,
    finding_metadata,
)
from ocr_toolkit.reporting.result import CoverageDiagnostics, ocr_warning_text
from ocr_toolkit.reporting.text import compact_escaped_text, compact_text
from ocr_toolkit.result_contract import ReviewOutcome


def inline_code(value: str) -> str:
    """Escape controls and delimiters in report labels."""
    return _inline_code(value, escape_controls=True)


_GRACE_ROUND = {
    "reached the aggregate token budget before finishing; the grace round completed the task": "warning_grace_completed",
    "reached the aggregate token budget before finishing; the grace round did not complete the task": "warning_grace_incomplete",
}


def _warning_groups(warnings: Sequence[Any]) -> list[tuple[Any, int]]:
    """Group identical warning fields except their private file lists."""
    groups: list[tuple[Any, int]] = []
    positions: dict[str, int] = {}
    for warning in warnings:
        identity = None
        if isinstance(warning, dict) and isinstance(warning.get("type"), str):
            try:
                identity = json.dumps(
                    {key: value for key, value in warning.items() if key != "file"},
                    sort_keys=True,
                )
            except (TypeError, ValueError, RecursionError):
                pass
        if identity is not None and (position := positions.get(identity)) is not None:
            original, count = groups[position]
            groups[position] = (original, count + 1)
        else:
            if identity is not None:
                positions[identity] = len(groups)
            groups.append((warning, 1))
    return groups


def _warning_line(warning: Any, labels: dict[str, str]) -> str:
    """Localize closed messages and escape all other warning text for one line."""
    if isinstance(warning, dict) and warning.get("type") == "review_limit_reached":
        message = warning.get("message")
        if isinstance(message, str) and message in _GRACE_ROUND:
            warning = {**warning, "type": "", "message": labels[_GRACE_ROUND[message]]}
    text = neutralize_quick_actions(redact_sensitive(ocr_warning_text(warning)))
    return compact_escaped_text(compact_text(text, 500), 500)


def report_sections(
    comments: Sequence[dict[str, Any]],
    diagnostics: CoverageDiagnostics,
    warnings: Sequence[Any],
    *,
    use_emoji: bool = False,
    labels: dict[str, str] | None = None,
) -> list[str]:
    """Render the same bounded diagnostic sections for every output adapter."""
    labels = labels or report_labels()
    lines: list[str] = []
    severity_counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    for comment in comments:
        severity, category = finding_metadata(comment)
        if severity:
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
        if category:
            category_counts[category] = category_counts.get(category, 0) + 1
    if severity_counts or category_counts:
        lines.extend(["", "### " + labels["section_findings"], ""])
        for value in OCR_FINDING_SEVERITY_ORDER:
            count = severity_counts.get(value, 0)
            if count:
                icon = f"{SEVERITY_EMOJI[value]} " if use_emoji else ""
                lines.append(f"- {icon}{inline_code(value)}: {count}")
        for value in OCR_FINDING_CATEGORY_ORDER:
            count = category_counts.get(value, 0)
            if count:
                icon = f"{CATEGORY_EMOJI[value]} " if use_emoji else ""
                lines.append(f"- {icon}{inline_code(value)}: {count}")

    if diagnostics.records or diagnostics.invalid or diagnostics.omitted:
        lines.extend(["", "### " + labels["section_incomplete"], ""])
        if diagnostics.budget_limited:
            lines.extend(
                [labels["section_budget_unfinished"].format(count=diagnostics.budget_limited), ""]
            )
        entries = []
        for diagnostic in diagnostics.records:
            detail = f" — {diagnostic.detail}" if diagnostic.detail else ""
            entries.append(f"- {inline_code(diagnostic.path)} — {diagnostic.reason}{detail}")
        lines.extend(entries[:10])
        if len(entries) > 10:
            title = labels["section_more_files"].format(count=len(entries) - 10)
            lines.extend(
                [
                    "",
                    "<details>",
                    f"<summary>{title}</summary>",
                    "",
                    *entries[10:],
                    "",
                    "</details>",
                    "",
                ]
            )
        if diagnostics.invalid:
            lines.append("- " + labels["section_invalid"].format(count=diagnostics.invalid))
        if diagnostics.omitted:
            lines.append("- " + labels["section_omitted"].format(count=diagnostics.omitted))

    safe_warnings = []
    displayed_warnings = 0
    for warning, count in _warning_groups(warnings)[:10]:
        safe = _warning_line(warning, labels)
        if safe:
            if count > 1:
                safe = labels["section_warning_group"].format(count=count, warning=safe)
            safe_warnings.append(safe)
            displayed_warnings += count
    if safe_warnings:
        lines.extend(["", "### " + labels["section_warnings"], ""])
        lines.extend(f"- {warning}" for warning in safe_warnings)
        if len(warnings) > displayed_warnings:
            lines.append(
                "- " + labels["section_more"].format(count=len(warnings) - displayed_warnings)
            )

    return lines


def coverage_description(outcome: ReviewOutcome, labels: dict[str, str]) -> str:
    """Present validated counts without changing the historical manifest contract."""
    if not outcome.manifest_present:
        return ""
    return labels["review_exclusions" if outcome.excluded_count else "review_coverage"].format(
        selected=outcome.selected_count,
        completed=outcome.completed_count,
        reused=outcome.reused_count,
        failed=outcome.failed_count,
        waived=outcome.waived_count,
        excluded=outcome.excluded_count,
    )
