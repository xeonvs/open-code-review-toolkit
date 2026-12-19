"""Conservative policy and typed outcomes for GitLab automatic approval."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from ocr_toolkit.common.catalogs import DEFAULT_LANGUAGE, catalog, report_labels
from ocr_toolkit.ocr_result import TOOLKIT_RESULT_SCHEMA_VERSION
from ocr_toolkit.posting.settings import BooleanSetting
from ocr_toolkit.reporting.metadata import OCR_FINDING_CATEGORIES, OCR_FINDING_SEVERITIES
from ocr_toolkit.result_contract import ReviewOutcome
from ocr_toolkit.review_receipt import (
    EXCLUDED_PATHS_APPROVAL_REASON,
    INVALID_APPROVAL_RECEIPT_REASON,
    approval_metadata_reasons,
    automatic_approval_metadata_reason,
    publication_dlp_state,
    publication_outcome_for_summary,
    toolkit_receipt_is_valid,
)

__all__ = [
    "INVALID_APPROVAL_RECEIPT_REASON",
    "ApprovalEligibility",
    "ApprovalResult",
    "ApprovalStatus",
    "approval_summary_line",
    "automatic_approval_metadata_reason",
    "evaluate_approval_policy",
    "provisional_approval_result",
    "publication_dlp_state",
    "publication_outcome_for_summary",
    "toolkit_receipt_is_valid",
]

ALLOWED_CATEGORIES = frozenset({"style", "documentation", "maintainability"})
MAX_APPROVABLE_FINDINGS = 3


class ApprovalStatus(str, Enum):
    """Closed public states for one automatic-approval transaction."""

    APPROVED = "approved"
    NOT_ELIGIBLE = "not eligible"
    DISABLED = "disabled"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ApprovalResult:
    """Bounded status rendered in the review summary and runner log."""

    status: ApprovalStatus
    reason: str
    other_blockers: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ApprovalEligibility:
    """Policy conclusion before provider state is consulted."""

    eligible: bool
    result: ApprovalResult


@dataclass(frozen=True, slots=True)
class _Blocker:
    reason: str
    group: str = ""

    @property
    def label(self) -> str:
        return self.group or self.reason


def _finding_blocker(comments: list[dict[str, Any]], labels: dict[str, str]) -> _Blocker | None:
    """Keep the original first failure while counting all finding policy causes."""

    first_issue = ""
    above_low = disallowed_category = 0
    malformed_severity = malformed_category = False
    for comment in comments:
        severity = comment.get("severity")
        category = comment.get("category")
        if severity != "low":
            first_issue = first_issue or "severity"
            if isinstance(severity, str) and severity in OCR_FINDING_SEVERITIES:
                above_low += 1
            else:
                malformed_severity = True
        if not isinstance(category, str) or category not in ALLOWED_CATEGORIES:
            first_issue = first_issue or "category"
            if isinstance(category, str) and category in OCR_FINDING_CATEGORIES:
                disallowed_category += 1
            else:
                malformed_category = True

    details = []
    reason = ""
    # The primary line is a stable machine input for existing telemetry readers.
    primary = catalog("reporting", DEFAULT_LANGUAGE)
    if len(comments) > MAX_APPROVABLE_FINDINGS:
        details.append(
            labels["blocker_limit"].format(count=len(comments), limit=MAX_APPROVABLE_FINDINGS)
        )
        reason = primary["blocker_maximum"].format(limit=MAX_APPROVABLE_FINDINGS)

    if above_low:
        details.append(labels["blocker_above"].format(count=above_low))
    if malformed_severity:
        details.append(labels["blocker_bad_severity"])
    if disallowed_category:
        details.append(labels["blocker_category"].format(count=disallowed_category))
    if malformed_category:
        details.append(labels["blocker_bad_category"])

    if not reason and first_issue == "severity":
        form = "one" if above_low == 1 else "many"
        reason = (
            primary["blocker_bad_severity"]
            if malformed_severity
            else primary[f"blocker_above_{form}"].format(count=above_low)
        )
    if not reason and first_issue == "category":
        form = "one" if disallowed_category == 1 else "many"
        reason = (
            primary["blocker_bad_category"]
            if malformed_category
            else primary[f"blocker_category_{form}"].format(count=disallowed_category)
        )
    return (
        _Blocker(reason, labels["blocker_findings"].format(details=", ".join(details)))
        if reason
        else None
    )


def evaluate_approval_policy(
    setting: BooleanSetting,
    outcome: ReviewOutcome,
    comments: list[dict[str, Any]],
    warnings: list[Any],
    omitted_count: int,
    toolkit_metadata: Any = None,
) -> ApprovalEligibility:
    """Evaluate the fixed automatic-approval policy from authoritative OCR data."""

    if not setting.enabled:
        reason = (
            "configuration was invalid and failed closed"
            if not setting.valid
            else "disabled by OCR_AUTO_APPROVE"
        )
        return ApprovalEligibility(
            False,
            ApprovalResult(ApprovalStatus.DISABLED, reason),
        )
    metadata_reasons = approval_metadata_reasons(toolkit_metadata)
    metadata_reason = metadata_reasons[0] if metadata_reasons else ""
    terminal_reason = ""
    if (
        metadata_reason == INVALID_APPROVAL_RECEIPT_REASON
        or toolkit_metadata["review"]["target_protection"] == "unprotected"
    ):
        terminal_reason = metadata_reason
    elif toolkit_metadata["schema_version"] != TOOLKIT_RESULT_SCHEMA_VERSION:
        terminal_reason = "a current ordinary review receipt is required"
    elif toolkit_metadata["evidence"]["mandatory"] is not outcome.requires_evidence_mcp:
        terminal_reason = INVALID_APPROVAL_RECEIPT_REASON
    elif not outcome.manifest_present:
        terminal_reason = "the OCR result has no authoritative coverage manifest"
    if terminal_reason:
        return ApprovalEligibility(
            False, ApprovalResult(ApprovalStatus.NOT_ELIGIBLE, metadata_reason or terminal_reason)
        )

    labels = report_labels()
    canonical = catalog("reporting", DEFAULT_LANGUAGE)
    translated = {
        text: labels[key] for key, text in canonical.items() if key.startswith("approval_reason_")
    }
    translated[EXCLUDED_PATHS_APPROVAL_REASON] = labels["blocker_exclusions"]
    blockers = [_Blocker(reason, translated.get(reason, "")) for reason in metadata_reasons]
    excluded = bool(outcome.excluded_count) or EXCLUDED_PATHS_APPROVAL_REASON in metadata_reasons
    failed_coverage = outcome.failed_count or outcome.waived_count
    if outcome.kind != "clean" or outcome.budget_exceeded:
        exclusion_only = (
            excluded
            and outcome.kind in {"partial", "skipped"}
            and not (outcome.budget_exceeded or failed_coverage or outcome.publication_incomplete)
        )
        outcome_reason = canonical["blocker_incomplete"]
        outcome_label = (
            labels["blocker_exclusions"] if exclusion_only else labels["blocker_incomplete"]
        )
        if outcome.budget_exceeded:
            outcome_label = labels["blocker_budget"]
        blockers.append(_Blocker(outcome_reason, outcome_label))
    if outcome.failed_count or outcome.waived_count or outcome.excluded_count:
        blockers.append(
            _Blocker(
                canonical["blocker_coverage"],
                labels["blocker_exclusions"] if not failed_coverage else labels["blocker_coverage"],
            )
        )
    if outcome.reused_count:
        blockers.append(_Blocker(canonical["blocker_reuse"], labels["blocker_reuse"]))
    if warnings:
        blockers.append(_Blocker(canonical["blocker_warnings"], labels["blocker_warnings"]))
    if omitted_count:
        blockers.append(_Blocker(canonical["blocker_omitted"], labels["blocker_omitted"]))
    if finding := _finding_blocker(comments, labels):
        blockers.append(finding)

    if blockers:
        primary = blockers[0]
        others = tuple(
            dict.fromkeys(
                blocker.label for blocker in blockers[1:] if blocker.label != primary.label
            )
        )
        return ApprovalEligibility(
            False, ApprovalResult(ApprovalStatus.NOT_ELIGIBLE, primary.reason, others)
        )

    return ApprovalEligibility(
        True,
        ApprovalResult(
            ApprovalStatus.SKIPPED,
            "awaiting post-publication SHA verification",
        ),
    )


def approval_summary_line(result: ApprovalResult) -> str:
    """Render exactly one bounded automatic-approval state line."""

    return f"- Automatic approval: `{result.status.value}` — {result.reason}."


def provisional_approval_result(eligibility: ApprovalEligibility) -> ApprovalResult:
    """Return a fail-closed state safe to publish before provider readback."""

    if not eligibility.eligible:
        return eligibility.result
    return ApprovalResult(
        ApprovalStatus.FAILED,
        "automatic approval has not yet been confirmed",
    )
