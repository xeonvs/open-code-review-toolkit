"""Pure shared finding, coverage and warning summary sections."""

from __future__ import annotations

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
from ocr_toolkit.reporting.text import compact_escaped_text
from ocr_toolkit.result_contract import ReviewOutcome


def inline_code(value: str) -> str:
    """Escape controls and delimiters in report labels."""
    return _inline_code(value, escape_controls=True)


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
        for diagnostic in diagnostics.records:
            detail = f" — {diagnostic.detail}" if diagnostic.detail else ""
            lines.append(f"- {inline_code(diagnostic.path)} — {diagnostic.reason}{detail}")
        if diagnostics.invalid:
            lines.append("- " + labels["section_invalid"].format(count=diagnostics.invalid))
        if diagnostics.omitted:
            lines.append("- " + labels["section_omitted"].format(count=diagnostics.omitted))

    safe_warnings = []
    for warning in warnings[:10]:
        safe = compact_escaped_text(
            neutralize_quick_actions(redact_sensitive(ocr_warning_text(warning))), 500
        )
        if safe:
            safe_warnings.append(safe)
    if safe_warnings:
        lines.extend(["", "### " + labels["section_warnings"], ""])
        lines.extend(f"- {warning}" for warning in safe_warnings)
        if len(warnings) > len(safe_warnings):
            lines.append(
                "- " + labels["section_more"].format(count=len(warnings) - len(safe_warnings))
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
