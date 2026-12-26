"""Pure review health and finding-visibility presentation for output adapters."""

from __future__ import annotations

from dataclasses import dataclass

from ocr_toolkit.common.catalogs import report_labels


@dataclass(frozen=True, slots=True)
class FindingVisibility:
    """Describe adapter-owned delivery without changing review health."""

    count: int
    published: bool = False
    omitted: int = 0
    readback_omitted: int = 0
    suppressed: int = 0
    carried_forward: int = 0
    stubs: int = 0
    previous_open: bool = False


def review_outcome_line(
    *,
    findings: FindingVisibility,
    warning_count: int,
    outcome_status: str,
    outcome_message: str,
    unreviewed_file_count: int | None = None,
    binary_excluded_count: int = 0,
    selection_excluded_count: int = 0,
    emoji: bool = False,
    labels: dict[str, str] | None = None,
) -> str:
    """Render one shared decision line; publication facts belong to the adapter."""

    labels = labels or report_labels()
    budget_stop = outcome_status == "budget_exceeded" or (
        outcome_status == "partial" and "budget" in outcome_message.casefold()
    )
    partial_result = outcome_status in {"partial", "completed_with_errors", "budget_exceeded"}
    has_finding_state = (
        findings.count > 0
        or findings.omitted > 0
        or findings.suppressed > 0
        or findings.carried_forward > 0
        or findings.previous_open
    )
    if outcome_status == "skipped":
        marker, status_text = "ℹ️", labels["outcome_title_skip"]  # noqa: RUF001
        result_text = labels["outcome_text_skip"]
    elif outcome_status == "failed":
        marker, status_text = "❌", labels["outcome_title_fail"]
        result_text = labels["outcome_text_fail"]
    else:
        if budget_stop:
            marker, status_text = "⚠️", labels["outcome_title_budget"]
        elif partial_result:
            marker, status_text = "⚠️", labels["outcome_title_partial"]
        elif outcome_status == "publication-filtered" or outcome_status == "admission-filtered":
            marker, status_text = "⚠️", labels["outcome_title_filtered"]
        elif findings.readback_omitted:
            marker, status_text = "⚠️", labels["outcome_title_redacted"]
        elif (
            outcome_status in {"warning", "completed_with_warnings"}
            or warning_count
            or findings.stubs
        ):
            marker, status_text = "⚠️", labels["outcome_title_warn"]
        elif has_finding_state:
            marker, status_text = "🔎", labels["outcome_title_done"]
        else:
            marker, status_text = "✅", labels["outcome_title_done"]

        channel = "public" if findings.published else "local"
        scope = "_partial" if partial_result else ""
        if findings.count:
            kind = "one" if findings.count == 1 else "many"
        elif findings.omitted or findings.readback_omitted or findings.stubs:
            kind = "none"
        elif findings.suppressed or findings.carried_forward or findings.previous_open:
            kind = "new"
        else:
            kind = ""
        key = f"{channel}_{kind}" if kind else "empty"
        result_text = labels[f"outcome_text_{key}{scope}"].format(count=findings.count)
        for signal, count in (
            ("omitted", findings.omitted or None),
            ("stub", findings.stubs or None),
            ("readback", findings.readback_omitted or None),
            ("suppressed", findings.suppressed or None),
            ("retained", findings.carried_forward or None),
            ("unreviewed", unreviewed_file_count if partial_result else None),
            ("binary_excluded", binary_excluded_count or None),
            ("selection_excluded", selection_excluded_count or None),
        ):
            if count is not None:
                form = "one" if count == 1 else "many"
                result_text += "; " + labels[f"outcome_text_{signal}_{form}"].format(count=count)

        if findings.previous_open:
            result_text += "; " + labels["outcome_text_previous_open"]

    prefix = f"{marker} " if emoji else ""
    return f"{prefix}**{status_text} — {result_text}**"
