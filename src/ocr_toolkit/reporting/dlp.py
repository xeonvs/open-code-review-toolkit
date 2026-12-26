"""Provider-neutral validation of DLP admission and original coverage facts."""

from __future__ import annotations

from typing import Any

from ocr_toolkit.ocr_result import MAX_TOOLKIT_MCP_USAGE_COUNT
from ocr_toolkit.reporting.result import read_failed_coverage
from ocr_toolkit.result_contract import (
    FORBIDDEN_SOURCE_CLASSES,
    MAX_COVERAGE_RECORDS,
    OcrResultContractError,
    ReviewOutcome,
)


def format_dlp_admission(publication: Any) -> str:
    """Render only closed DLP facts, without implying a provider mutation."""

    state = admission_dlp_state(publication)
    if state is None:
        return "- DLP admission: unavailable"
    if state == "disabled":
        return (
            "- DLP admission: **disabled** — sensitive context or model output may have "
            "crossed configured service and output boundaries; automatic approval is blocked"
        )
    if state == "passed":
        return "- DLP admission: passed"
    versioned = isinstance(publication, dict) and publication.get("schema") == "ocr.publication/v2"
    public_reasons = (
        publication["reason_counts"]
        if state == "publication-filtered"
        else publication["private_sanitization"]["reason_counts"]
        if versioned
        else publication["reason_counts"]
    )
    reasons = ", ".join(
        f"{reason}: {count}" for reason, count in sorted(public_reasons.items()) if count > 0
    )
    if state == "private-sanitized":
        fields = (
            publication["private_sanitization"]["fields"]
            if versioned
            else publication["sanitized_fields"]
        )
        return (
            f"- DLP admission: private fields sanitized ({fields}); "
            f"admitted findings unchanged; reasons: {reasons}"
        )
    retained, omitted = publication["retained"], publication["omitted"]
    field_description = (
        f"{omitted['fields']} field(s) before posting"
        if versioned
        else f"{omitted['fields']} aggregate omitted-or-sanitized field(s)"
    )
    line = (
        f"- DLP admission: filtered; retained {retained['comments']} finding(s), "
        f"{retained['warnings']} warning(s); omitted {omitted['comments']} finding(s), "
        f"{omitted['warnings']} warning(s), {field_description}"
    )
    if reasons:
        line += f"; reasons: {reasons}"
    else:
        line += "; native manifest omitted after private field sanitization"
    line += format_forbidden_sources(publication)
    if versioned:
        private = publication["private_sanitization"]
        line += f"; private-only sanitization: {private['fields']} field(s)"
        private_reasons = ", ".join(
            f"{reason}: {count}"
            for reason, count in sorted(private["reason_counts"].items())
            if count > 0
        )
        if private_reasons:
            line += f"; private reasons: {private_reasons}"
    else:
        line += "; historical field attribution unavailable"
    return line


def publication_dlp_state(value: Any) -> str | None:
    """Validate the exact current publication-policy receipt."""

    return _dlp_state(value, allow_unknown_coverage=False)


def admission_dlp_state(value: Any) -> str | None:
    """Validate execution-owner admission facts, including unknown legacy coverage.

    This does not validate or authorize a platform publication receipt.
    """

    return _dlp_state(value, allow_unknown_coverage=True)


def _dlp_state(value: Any, *, allow_unknown_coverage: bool) -> str | None:
    """Validate closed DLP facts with an explicit coverage-knowledge boundary."""

    versioned = isinstance(value, dict) and value.get("schema") == "ocr.publication/v2"
    private_fields = 0
    coverage_diagnostics = None
    if isinstance(value, dict) and "coverage_diagnostics" in value:
        if not versioned or value.get("state") != "publication-filtered":
            return None
        coverage_diagnostics = value["coverage_diagnostics"]
        if coverage_diagnostics is None:
            return None
        value = {key: item for key, item in value.items() if key != "coverage_diagnostics"}
    if isinstance(value, dict) and "source_attribution" in value:
        attribution = value["source_attribution"]
        if (
            not isinstance(attribution, dict)
            or set(attribution) != {"schema", "counts"}
            or attribution["schema"] != "ocr.forbidden-sources/v1"
            or not isinstance(attribution["counts"], dict)
            or set(attribution["counts"]) != FORBIDDEN_SOURCE_CLASSES
            or any(
                type(v) is not int or not 0 <= v <= MAX_TOOLKIT_MCP_USAGE_COUNT
                for v in attribution["counts"].values()
            )
            or value.get("state") not in ("private-sanitized", "publication-filtered")
        ):
            return None
        private_value = value.get("private_sanitization")
        private_counts = (
            private_value.get("reason_counts") if isinstance(private_value, dict) else None
        )
        counts = (
            value.get("reason_counts")
            if not versioned
            else (
                private_counts
                if value.get("state") == "private-sanitized"
                else value.get("reason_counts")
            )
        )
        if not isinstance(counts, dict) or type(counts.get("forbidden")) is not int:
            return None
        private_counts = private_counts if versioned and isinstance(private_counts, dict) else {}
        private_forbidden = (
            private_counts.get("forbidden", 0)
            if value.get("state") == "publication-filtered"
            else 0
        )
        if type(private_forbidden) is not int:
            return None
        forbidden_total = counts["forbidden"] + private_forbidden
        if any(v > forbidden_total for v in attribution["counts"].values()):
            return None
        value = {key: item for key, item in value.items() if key != "source_attribution"}
    if versioned:
        if value == {"schema": "ocr.publication/v2", "state": "disabled"}:
            return "disabled"
        if value == {"schema": "ocr.publication/v2", "state": "passed"}:
            return "passed"
        private = value.get("private_sanitization") if isinstance(value, dict) else None
        if (
            not isinstance(private, dict)
            or set(private) != {"fields", "reason_counts"}
            or type(private["fields"]) is not int
            or not 0 <= private["fields"] <= MAX_TOOLKIT_MCP_USAGE_COUNT
            or not _valid_dlp_reason_counts(private["reason_counts"])
            or (private["fields"] == 0) != (not any(private["reason_counts"].values()))
        ):
            return None
        if value.get("state") == "private-sanitized":
            return (
                "private-sanitized"
                if set(value) == {"schema", "state", "private_sanitization"}
                and private["fields"] > 0
                else None
            )
        if value.get("state") != "publication-filtered":
            return None
        private_fields = private["fields"]
        if set(value) != {
            "schema",
            "state",
            "reason_counts",
            "retained",
            "omitted",
            "original",
            "private_sanitization",
        }:
            return None
        value = {
            key: item
            for key, item in value.items()
            if key not in {"schema", "private_sanitization"}
        }
    if (
        versioned
        and isinstance(original := value.get("original"), dict)
        and "operational_partial" in original
    ):
        if (
            original["operational_partial"] is not True
            or original.get("outcome") != "partial"
            or type(original.get("failed")) is not int
            or original["failed"] < 1
        ):
            return None
        value = {
            **value,
            "original": {k: v for k, v in original.items() if k != "operational_partial"},
        }
    if value == {"state": "disabled"}:
        return "disabled"
    if value == {"state": "passed"}:
        return "passed"
    if not isinstance(value, dict):
        return None
    if value.get("state") == "private-sanitized":
        if set(value) != {"state", "reason_counts", "sanitized_fields"}:
            return None
        reason_counts = value.get("reason_counts")
        sanitized_fields = value.get("sanitized_fields")
        if (
            not _valid_dlp_reason_counts(reason_counts)
            or not any(reason_counts.values())
            or not isinstance(sanitized_fields, int)
            or isinstance(sanitized_fields, bool)
            or not 0 < sanitized_fields <= MAX_TOOLKIT_MCP_USAGE_COUNT
        ):
            return None
        return "private-sanitized"
    if not isinstance(value, dict) or set(value) != {
        "state",
        "reason_counts",
        "retained",
        "omitted",
        "original",
    }:
        return None
    if value.get("state") != "publication-filtered":
        return None
    reason_counts = value.get("reason_counts")
    retained = value.get("retained")
    omitted = value.get("omitted")
    original = value.get("original")
    if (
        not _valid_dlp_reason_counts(reason_counts)
        or not isinstance(retained, dict)
        or set(retained) != {"comments", "warnings"}
        or not isinstance(omitted, dict)
        or set(omitted) != {"comments", "warnings", "fields"}
        or any(
            not isinstance(count, int)
            or isinstance(count, bool)
            or not 0 <= count <= MAX_TOOLKIT_MCP_USAGE_COUNT
            for counts in (retained, omitted)
            for count in counts.values()
        )
        or not isinstance(original, dict)
        or set(original)
        not in (
            {"outcome", "selected", "completed", "reused", "failed", "waived"},
            {
                "outcome",
                "selected",
                "completed",
                "reused",
                "failed",
                "waived",
                "excluded",
            },
        )
        or not isinstance(original.get("outcome"), str)
        or original["outcome"] not in {"clean", "warning", "partial", "failed", "skipped"}
        or any(
            not isinstance(original.get(field), int)
            or isinstance(original.get(field), bool)
            or not 0 <= original[field] <= MAX_TOOLKIT_MCP_USAGE_COUNT
            for field in ("selected", "completed", "reused", "failed", "waived")
        )
    ):
        return None
    if not any(reason_counts.values()) and (not private_fields or any(omitted.values())):
        return None
    selected = original["selected"]
    completed = original["completed"]
    reused = original["reused"]
    failed = original["failed"]
    waived = original["waived"]
    excluded = original.get("excluded", 0)
    if type(excluded) is not int or not 0 <= excluded <= MAX_COVERAGE_RECORDS:
        return None
    outcome = original["outcome"]
    derived_outcomes = {"failed"} | (
        {"skipped"}
        if selected == 0
        else {"clean", "warning"}
        if failed == 0
        else {"failed"}
        if failed == selected
        else {"partial"}
    )
    if (
        allow_unknown_coverage
        and selected == completed == reused == failed == waived == excluded == 0
    ):
        derived_outcomes |= {"clean", "warning", "partial"}
    if selected != completed + reused + failed + waived or outcome not in derived_outcomes:
        return None
    if coverage_diagnostics is not None and (
        failed == 0 or read_failed_coverage(coverage_diagnostics, failed) is None
    ):
        return None
    return "publication-filtered"


def _valid_dlp_reason_counts(value: Any) -> bool:
    return bool(
        isinstance(value, dict)
        and set(value) == {"forbidden", "invalid_text", "laundering", "limit", "pii", "secret"}
        and all(
            isinstance(count, int)
            and not isinstance(count, bool)
            and 0 <= count <= MAX_TOOLKIT_MCP_USAGE_COUNT
            for count in value.values()
        )
    )


def publication_outcome_for_summary(outcome: ReviewOutcome, publication: Any) -> ReviewOutcome:
    """Recover only validated original coverage facts from a filtered receipt."""

    if publication_dlp_state(publication) != "publication-filtered":
        return outcome
    return _original_outcome(outcome, publication)


def admitted_outcome_for_summary(outcome: ReviewOutcome, publication: Any) -> ReviewOutcome:
    """Recover owner-observed outcome without inventing legacy coverage counts."""

    if admission_dlp_state(publication) != "publication-filtered":
        return outcome
    return _original_outcome(outcome, publication)


def _original_outcome(outcome: ReviewOutcome, publication: Any) -> ReviewOutcome:
    """Recover original outcome only after the caller validates its DLP facts."""

    if outcome.kind != "partial" or outcome.manifest_present:
        raise OcrResultContractError(
            "publication-filtered receipt is not bound to a safe result projection"
        )
    original = publication["original"]
    kind = original["outcome"]
    if outcome.budget_exceeded and kind != "partial":
        raise OcrResultContractError(
            "publication-filtered receipt contradicts the result budget state"
        )
    counts = {
        field: original[field] for field in ("selected", "completed", "reused", "failed", "waived")
    }
    excluded = original.get("excluded", 0)
    manifest_present = any(counts.values()) or excluded > 0
    status = {
        "clean": "complete" if manifest_present else "success",
        "warning": "completed_with_warnings",
        "partial": "budget_exceeded" if outcome.budget_exceeded else "completed_with_errors",
        "failed": "failed",
        "skipped": "skipped",
    }[kind]
    return ReviewOutcome(
        status=status,
        kind=kind,
        budget_exceeded=outcome.budget_exceeded and kind == "partial",
        manifest_present=manifest_present,
        selected_count=counts["selected"],
        completed_count=counts["completed"],
        reused_count=counts["reused"],
        failed_count=counts["failed"],
        waived_count=counts["waived"],
        excluded_count=excluded,
    )


def format_forbidden_sources(publication: Any) -> str:
    """Only validated closed aggregate classes can enter shared reporting."""

    if admission_dlp_state(publication) is None or "source_attribution" not in publication:
        return ""
    entries = [
        f"{key}={value}"
        for key, value in sorted(publication["source_attribution"]["counts"].items())
        if value
    ]
    return "; forbidden sources: " + ", ".join(entries) if entries else ""
