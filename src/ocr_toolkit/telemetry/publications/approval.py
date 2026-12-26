"""Recognize only the fixed primary approval result in Technical details."""

import re

from ocr_toolkit.common.catalogs import DEFAULT_LANGUAGE, LANGUAGES, catalog

_PRIMARY = re.compile(
    r"- Automatic approval: `(approved|not eligible|disabled|skipped|failed)` — ([^\r\n]+)\."
)
_REFUSALS = {
    "the review-time approval receipt is missing or invalid": "invalid_receipt",
    "a current ordinary review receipt is required": "current_receipt_required",
    "the OCR result has no authoritative coverage manifest": "manifest_missing",
    "the OCR review did not complete cleanly": "review_incomplete",
    "coverage contained failed, waived, or excluded items": "coverage_incomplete",
    "coverage reused items without a verified prior GitLab review": "unverified_reuse",
    "the OCR review reported warnings": "review_warnings",
    "one or more findings were omitted from publication": "findings_omitted",
    "the review reported more than 3 findings": "too_many_findings",
    "a finding had a blocking or malformed severity": "blocking_severity",
    "a finding had a blocking or malformed category": "blocking_category",
    "DLP was disabled by OCR_DLP_ENABLED; the review is comment-only": "dlp_disabled",
    "the GitLab target branch was unprotected; limited reviews are comment-only": "limited_target",
    "the GitLab target branch was unprotected; automatic approval is unavailable": "unprotected_target",
    "publication DLP filtered the complete review result": "publication_filtered",
    "OCR tool failure diagnostics were malformed or contradictory": "invalid_tool_diagnostics",
    "one or more OCR tool calls failed": "tool_calls_failed",
    "the selected review context was degraded": "degraded_context",
    "mutable review context was admitted": "mutable_context",
    "external MCP use was advisory, incomplete or accounting-mismatched": "unverified_external_mcp",
    "native review range identity was not verified": "unverified_range",
    "changed Git submodule pointers were not reviewed; automatic approval is unavailable": "gitlinks_excluded",
    "one or more immutable changed paths were excluded from review": "paths_excluded",
}
for _language in LANGUAGES:
    _REFUSALS[catalog("reporting", _language)["gitlab_partial_approval"]] = "paths_excluded"
_labels = catalog("reporting", DEFAULT_LANGUAGE)
for _field, _code in (("above", "blocking_severity"), ("category", "blocking_category")):
    _REFUSALS[_labels["blocker_bad_" + ("severity" if _field == "above" else "category")]] = _code
    # More than three findings uses a different primary policy reason.
    for _count in (1, 2, 3):
        _form = "one" if _count == 1 else "many"
        _REFUSALS[_labels[f"blocker_{_field}_{_form}"].format(count=_count)] = _code
PRIMARY_REFUSAL_CODES = frozenset((*_REFUSALS.values(), "other"))


def primary_approval(technical: str) -> dict[str, str | None]:
    lines = [line for line in technical.splitlines() if line.startswith("- Automatic approval:")]
    match = _PRIMARY.fullmatch(lines[0]) if len(lines) == 1 else None
    status = match[1] if match else None
    return {
        "approval_state": status,
        **(
            {"approval_primary_reason": _REFUSALS.get(match[2], "other")}
            if match and status == "not eligible"
            else {}
        ),
    }
