"""Closed local diagnostics for a failed OCR invocation with Analysis enabled."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.provider_failure import ProviderFailureReason
from ocr_toolkit.result_contract import COMBINED_SCHEMA, ReviewOutcome


class PrimaryFailure(Enum):
    """Only toolkit-authored guidance may survive a rejected combined result."""

    UNAVAILABLE = "failure_unavailable"
    TOO_LARGE = "failure_too_large"
    BUDGET = "failure_budget"
    TIMEOUT = "failure_timeout"
    CONFIGURATION = "failure_configuration"
    INPUT = "failure_input"
    PROVIDER = "failure_provider"
    CANCELLED = "failure_cancelled"
    INTERNAL = "failure_internal"
    MIXED = "failure_mixed"


@dataclass(frozen=True, slots=True)
class DispatchStop:
    """Keep the native scheduling estimate distinct from billed usage."""

    used: int
    estimate: int
    limit: int


_DISPATCH = re.compile(
    r"stopped dispatch: used (0|[1-9][0-9]{0,8}) tokens \+ group estimate ([1-9][0-9]{0,8}) "
    r"= projected ([1-9][0-9]{0,8}) exceeds budget ([1-9][0-9]{0,8})"
)


def _dispatch_stop(raw: dict[str, object], limit: str | None) -> DispatchStop | None:
    """Accept one exact, consistent OCR warning for the caller's own budget."""

    warnings = raw.get("warnings")
    if not isinstance(warnings, list):
        return None
    stop = None
    for warning in warnings:
        if not isinstance(warning, dict) or warning.get("type") != "token_budget_reached":
            continue
        message = warning.get("message")
        if stop is not None or not isinstance(message, str):
            return None
        match = _DISPATCH.fullmatch(message)
        if not match or match[4] != limit:
            return None
        used, estimate, projected, budget = map(int, match.groups())
        if used + estimate != projected or projected <= budget:
            return None
        stop = DispatchStop(used, estimate, budget)
    return stop


def primary_failure(
    raw: dict[str, object], outcome: ReviewOutcome, limit: str | None
) -> PrimaryFailure | DispatchStop:
    """Use only the validated terminal partition, never native reasons, paths or prose."""

    manifest = raw.get("manifest")
    if (
        outcome.kind != "failed"
        or raw.get("schema_version") != COMBINED_SCHEMA
        or raw.get("review_status") != outcome.status
        or not isinstance(manifest, dict)
    ):
        return PrimaryFailure.UNAVAILABLE
    classes = {item.classification for item in outcome.failed_items}
    run = manifest.get("run_failure")
    if isinstance(run, dict):
        classes.add(run["classification"])
    if len(classes) > 1:
        return PrimaryFailure.MIXED
    if classes == {"budget"} and outcome.budget_exceeded:
        if run is None and all(
            item.reason == "aggregate token budget reached before dispatch completed"
            for item in outcome.failed_items
        ):
            return _dispatch_stop(raw, limit) or PrimaryFailure.BUDGET
        return PrimaryFailure.BUDGET
    return {
        "provider": PrimaryFailure.PROVIDER,
        "timeout": PrimaryFailure.TIMEOUT,
        "configuration": PrimaryFailure.CONFIGURATION,
        "input": PrimaryFailure.INPUT,
        "cancelled": PrimaryFailure.CANCELLED,
        "internal": PrimaryFailure.INTERNAL,
        "panic": PrimaryFailure.INTERNAL,
    }.get(next(iter(classes), "unknown"), PrimaryFailure.UNAVAILABLE)


@dataclass(frozen=True, slots=True)
class AnalysisFailure:
    """A local observation, never admission of either review or Analysis."""

    exit_code: int
    reason: PrimaryFailure | ProviderFailureReason | DispatchStop

    def summary(self, labels: dict[str, str] | None = None) -> str:
        labels = labels or report_labels()
        if isinstance(self.reason, DispatchStop):
            detail = labels["failure_dispatch"].format(
                estimate=self.reason.estimate, used=self.reason.used, limit=self.reason.limit
            )
        elif isinstance(self.reason, ProviderFailureReason):
            detail = labels["failure_provider_code"].format(code=self.reason.value)
        else:
            detail = labels[self.reason.value]
        if isinstance(self.reason, DispatchStop) or self.reason is PrimaryFailure.BUDGET:
            detail += " " + labels["failure_guidance"]
        return labels["failure_summary"].format(exit_code=self.exit_code, detail=detail)
