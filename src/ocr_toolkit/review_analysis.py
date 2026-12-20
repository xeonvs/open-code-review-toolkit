"""Opt-in native Analysis arguments and its bounded private result projection."""

from __future__ import annotations

import hmac
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from ocr_toolkit.analysis_limits import DEFAULT_ANALYSIS_TOKENS
from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.common.markdown import markdown_code_block
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import DLPResult, ForbiddenValue, check_text
from ocr_toolkit.result_contract import COMBINED_SCHEMA as COMBINED_SCHEMA

METADATA_SCHEMA = "ocr.review-analysis/v2"
PRIVATE_RESULT_KEY = "toolkit_analysis"
ENVIRONMENT_OPTIONS = ("OCR_ANALYSIS", "OCR_ANALYSIS_MAX_TOKENS_BUDGET")
_NATIVE_FIELDS = {"analysis", "analysis_raw", "analysis_meta", "review_status"}
_USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
)
_MARKDOWN_BUDGETS = TextBudgets(max_chars=64_000, max_bytes=256_000, max_lines=4096)
_LOOP_STOPS = {"token_budget", "max_rounds", "empty_rounds", "compression"}
_ERROR_STOPS = {
    "analysis timed out": "timeout",
    "analysis was canceled": "cancelled",
    "analysis token budget exhausted": "token_budget",
    "analysis instructions and tool definitions exceed the configured context limit": "context_limit",
    "analysis preparation: could not read the Git comparison": "git_read",
    "analysis input or artifact preparation failed": "preparation",
    "behavior artifacts must be outside the analyzed repository": "artifact_location",
    "could not write analysis result": "result_write",
}
_GENERIC_ERRORS = {"analysis failed", "analysis failed; inspect the local session for diagnostics"}
_PROVIDER_STOPS = {"provider_access", "provider_limit", "provider_request", "provider_server"}
_KNOWN_STOPS = _LOOP_STOPS | set(_ERROR_STOPS.values()) | _PROVIDER_STOPS | {"plan_transport"}
_SUBMISSION_STATES = ("not_submitted", "rejected")
MAX_REPORT_OMISSIONS = 128
CheckState = Literal["not_run", "admitted", "filtered", "incomplete"]
FilterReason = Literal["dlp", "plan_quote", "verification_incomplete"]


@dataclass(slots=True)
class AnalysisChecks:
    """Fixed, value-free stage facts for the private debug journal."""

    initial_dlp: CheckState = "not_run"
    initial_dlp_reason: str | None = None
    plan_quote: CheckState = "not_run"
    final_dlp: CheckState = "not_run"
    final_dlp_reason: str | None = None
    omitted_units: int = 0


def withhold_report(result: dict[str, object], reason: FilterReason) -> None:
    result.pop("markdown", None)
    result["report_state"] = "filtered"
    result["report_filter"] = {"action": "withheld", "reason": reason}


def check_report_markdown(text: str, forbidden: tuple[str | ForbiddenValue, ...]) -> DLPResult:
    return check_text(
        text, publication=True, enabled=True, budgets=_MARKDOWN_BUDGETS, forbidden=forbidden
    )


def dlp_failure(checked: DLPResult) -> tuple[FilterReason, CheckState, str | None]:
    reason = checked.reason
    if reason == "limit":
        return "verification_incomplete", "incomplete", reason
    return (
        "dlp",
        "filtered",
        (
            reason
            if reason in ("forbidden", "secret", "pii", "laundering", "invalid_text")
            else None
        ),
    )


def report_filter_label(value: dict[str, object], labels: dict[str, str]) -> str | None:
    """Use closed reasons from a consistent Toolkit projection, including old results."""
    filtered = value.get("report_state") == "filtered"
    text = value.get("markdown")
    omission = value.get("report_filter")
    if isinstance(omission, dict):
        reason = omission.get("reason")
        if (
            filtered
            and "markdown" not in value
            and set(omission) == {"action", "reason"}
            and omission.get("action") == "withheld"
            and reason in ("dlp", "plan_quote", "verification_incomplete")
        ):
            return labels[f"report_withheld_{reason}"]
        count = omission.get("omissions")
        if (
            value.get("report_state") is None
            and isinstance(text, str)
            and text
            and set(omission) == {"action", "reason", "omissions"}
            and omission.get("action") == "edited"
            and reason == "plan_quote"
            and type(count) is int
            and 1 <= count <= MAX_REPORT_OMISSIONS
        ):
            return labels["report_edited_plan_quote"].format(count=count)
    return labels["report_withheld_unknown"] if filtered else None


@dataclass(frozen=True, slots=True)
class AnalysisOptions:
    """Keep model-only options out of preview and subprocess environment."""

    enabled: bool = False
    budget: int = DEFAULT_ANALYSIS_TOKENS
    policy: Literal["advice", "auto"] | None = None
    label: bool = False

    def native_args(self) -> list[str]:
        if not self.enabled:
            return []
        return ["--analysis", "--analysis-max-tokens-budget", str(self.budget)]


def extract_options(
    args: list[str], environment: Mapping[str, str], *, local: bool = False
) -> tuple[list[str], AnalysisOptions]:
    """Normalize toolkit environment and explicit OCR argument forms once."""

    enabled = environment.get("OCR_ANALYSIS", "false").strip().lower()
    label = enabled == "label"
    budget = environment.get("OCR_ANALYSIS_MAX_TOKENS_BUDGET", str(DEFAULT_ANALYSIS_TOKENS)).strip()
    remaining = []
    seen: set[str] = set()
    iterator = iter(args)
    for argument in iterator:
        option, equals, value = argument.partition("=")
        if option not in {"--analysis", "--analysis-max-tokens-budget"}:
            remaining.append(argument)
            continue
        if option in seen:
            raise ValueError(f"{option} must be provided at most once")
        seen.add(option)
        if option == "--analysis":
            enabled = value.lower() if equals else "true"
        else:
            budget = value if equals else next(iterator, "")
    if not re.fullmatch(r"[0-9]{1,19}", budget) or int(budget) > 2**63 - 1:
        raise ValueError("--analysis-max-tokens-budget requires a non-negative 64-bit integer")
    if label:
        if (
            local
            or not environment.get("CI_MERGE_REQUEST_IID")
            or not environment.get("CI_JOB_TOKEN")
        ):
            raise ValueError("OCR_ANALYSIS=label requires GitLab MR CI with a job token")
        if "--analysis" in seen or int(budget) == 0:
            raise ValueError(
                "OCR_ANALYSIS=label requires a positive budget and no --analysis override"
            )
        return remaining, AnalysisOptions(False, int(budget), label=True)
    if "--analysis" in seen:
        enabled = {"on": "true", "off": "false"}.get(enabled, enabled)
        if enabled in {"advice", "auto"}:
            if not local:
                raise ValueError("Analysis advice and auto require local review")
            if enabled == "auto" and int(budget) == 0:
                raise ValueError(
                    "--analysis=auto requires a positive separate Analysis token budget"
                )
            return remaining, AnalysisOptions(
                False, int(budget), "auto" if enabled == "auto" else "advice"
            )
    if enabled not in {"true", "false"}:
        raise ValueError("OCR_ANALYSIS requires true or false")
    return remaining, AnalysisOptions(enabled == "true", int(budget))


def has_native_analysis_fields(payload: Mapping[str, object]) -> bool:
    """Recognize native Analysis material before ordinary review handoffs."""

    return payload.get("schema_version") == COMBINED_SCHEMA or bool(
        _NATIVE_FIELDS.intersection(payload)
    )


def _error_code(error: object, *, relay_failure: bool | None = False) -> str | None:
    if not isinstance(error, str):
        return None
    if match := re.fullmatch(r"analysis provider returned HTTP ([45][0-9]{2})", error):
        code = int(match[1])
        if code == 400 and relay_failure is not False:
            return "plan_transport" if relay_failure else None
        if code in (401, 403):
            return "provider_access"
        if code == 429:
            return "provider_limit"
        return "provider_request" if code < 500 else "provider_server"
    return _ERROR_STOPS.get(error)


def _execution_stop(meta: dict[str, object], *, relay_failure: bool | None = False) -> str | None:
    """OCR v2 reports deadlines and cancellation separately from loop stops."""
    stop = meta.get("stop_reason", "none")
    errors = meta.get("errors", [])
    if not isinstance(stop, str) or not isinstance(errors, list):
        return None
    if not errors or (
        len(errors) == 1 and isinstance(errors[0], str) and errors[0] in _GENERIC_ERRORS
    ):
        return stop if stop in _LOOP_STOPS else None
    if len(errors) != 1 or not isinstance(errors[0], str):
        return None
    reason = _error_code(errors[0], relay_failure=relay_failure)
    if stop in ("none", "preparation") or (stop in _LOOP_STOPS and stop == reason):
        return reason
    return None


def _local_diagnostics(
    meta: dict[str, object], usage: object, budget: int, *, relay_failure: bool | None
) -> dict[str, object]:
    """Keep independent observations even when no single cause is established."""
    stop = meta.get("stop_reason")
    known = isinstance(stop, str) and stop in _LOOP_STOPS | {"none", "preparation"}
    facts: dict[str, object] = {"native_stop": stop if known else "unknown"}
    errors = meta.get("errors")
    # Native v2 can append a result-write failure to its primary error.
    if isinstance(errors, list) and len(errors) <= 2:
        facts["errors"] = [
            "generic"
            if isinstance(e, str) and e in _GENERIC_ERRORS
            else _error_code(e, relay_failure=relay_failure) or "unknown"
            for e in errors
        ]
    total = usage.get("total_tokens") if isinstance(usage, dict) else None
    if type(total) is int and budget > 0:
        facts["budget_reached"] = total >= budget
    return facts


def diagnostic_outcome(value: object) -> dict[str, object]:
    """Rebuild only fixed facts for the debug journal, excluding even admitted prose."""
    facts: dict[str, object] = {"status": "unavailable"}
    if not isinstance(value, dict):
        return facts
    for key, allowed in (
        ("status", ("completed", "partial", "failed", "skipped")),
        ("submission_status", _SUBMISSION_STATES),
        ("stop_reason", tuple(_KNOWN_STOPS)),
        ("report_state", ("filtered", "unavailable")),
    ):
        if value.get(key) in allowed:
            facts[key] = value[key]
    plan = value.get("plan")
    if isinstance(plan, dict) and plan.get("comparison") in ("reported", "unavailable"):
        facts["comparison"] = plan["comparison"]
    usage = value.get("usage")
    if isinstance(usage, dict):
        total = usage.get("total_tokens")
        if type(total) is int and 0 <= total < 2**63:
            facts["total_tokens"] = total
    diag = value.get("diagnostics")
    if isinstance(diag, dict):
        stop = diag.get("native_stop")
        if isinstance(stop, str) and stop in _LOOP_STOPS | {"none", "preparation", "unknown"}:
            facts["native_stop"] = stop
        errors = diag.get("errors")
        if isinstance(errors, list) and len(errors) <= 2:
            facts["errors"] = [
                e if isinstance(e, str) and e in _KNOWN_STOPS | {"generic"} else "unknown"
                for e in errors
            ]
        if isinstance(diag.get("budget_reached"), bool):
            facts["budget_reached"] = diag["budget_reached"]
    return facts


def admit_analysis(
    payload: dict[str, object],
    *,
    requested: bool,
    forbidden: tuple[str | ForbiddenValue, ...],
    checks: AnalysisChecks | None = None,
    local_budget: int | None = None,
    relay_failure: bool | None = False,
) -> dict[str, object] | None:
    """Consume native data before generic metadata, publication or reporting reads it."""

    if PRIVATE_RESULT_KEY in payload:
        raise ValueError("OCR result contains a reserved Analysis field")
    combined = payload.get("schema_version") == COMBINED_SCHEMA
    if not requested:
        if has_native_analysis_fields(payload):
            raise ValueError("unsolicited native Analysis result")
        return None
    if (
        not combined
        or payload.get("review_status") != payload.get("status")
        or not isinstance(payload.get("review_status"), str)
    ):
        raise ValueError("native Analysis result does not identify its primary review outcome")
    payload.pop("schema_version")
    payload.pop("review_status")
    markdown = payload.pop("analysis", None)
    payload.pop("analysis_raw", None)
    meta = payload.pop("analysis_meta", None)
    # The native session was removed during review teardown.
    payload.pop("session_id", None)
    if not isinstance(meta, dict) or meta.get("schema_version") != METADATA_SCHEMA:
        return {"status": "unavailable"}
    status = meta.get("execution_status")
    completion = meta.get("declared_completion")
    if not isinstance(status, str) or status not in {"completed", "partial", "skipped", "failed"}:
        return {"status": "unavailable"}
    accepted = meta.get("submission_accepted")
    if type(accepted) is not bool or (status == "completed" and not accepted):
        return {"status": "unavailable"}
    result: dict[str, object] = {"status": status}
    if status in ("partial", "failed") and (
        stop := _execution_stop(meta, relay_failure=relay_failure)
    ):
        result["stop_reason"] = stop
    if status == "failed" and not accepted and meta.get("submission_status") in _SUBMISSION_STATES:
        result["submission_status"] = meta["submission_status"]
    errors = meta.get("errors")
    if (
        status == "skipped"
        and isinstance(errors, list)
        and any(
            isinstance(error, str)
            and re.fullmatch(
                r"(?:analysis )?cannot reproduce the active Git view: GIT_[A-Z0-9_]{1,48} is set",
                error,
            )
            for error in errors
        )
    ):
        result["reason"] = "git_view"
    if isinstance(completion, str) and completion in {"complete", "partial", "unknown"}:
        result["declared_completion"] = completion
    usage = meta.get("usage")
    if isinstance(usage, dict):
        counts = {key: usage[key] for key in _USAGE_KEYS if key in usage}
        if (
            counts
            and all(type(count) is int and 0 <= count < 2**63 for count in counts.values())
            and (
                "total_tokens" not in counts
                or counts["total_tokens"]
                >= counts.get("input_tokens", 0) + counts.get("output_tokens", 0)
            )
        ):
            result["usage"] = counts
    if status == "failed" and local_budget is not None:
        result["diagnostics"] = _local_diagnostics(
            meta, result.get("usage"), local_budget, relay_failure=relay_failure
        )
    if status in {"completed", "partial"}:
        if not isinstance(markdown, str) or not markdown:
            result["report_state"] = "unavailable"
            return result
        checked = check_report_markdown(markdown, forbidden)
        if checked.admitted:
            if checked.text is not None and checked.text.strip():
                result["markdown"] = checked.text
            else:
                result["report_state"] = "unavailable"
            if checks is not None:
                checks.initial_dlp = "admitted"
        else:
            filter_reason, stage, reason = dlp_failure(checked)
            withhold_report(result, filter_reason)
            if checks is not None:
                checks.initial_dlp = stage
                checks.initial_dlp_reason = reason
    return result


def publication_digest(value: object, identity: object) -> str | None:
    """Bind the optional MR publication to the exact review-time admitted result."""
    key = os.environ.get("CI_JOB_TOKEN")
    if not key:
        return None
    message = (
        b"toolkit-analysis-v1\0"
        + json.dumps([identity, value], sort_keys=True, separators=(",", ":")).encode()
    )
    return hmac.digest(key.encode(), message, "sha256").hex()


def stop_label(value: dict[str, object], labels: dict[str, str]) -> str:
    if value.get("status") == "skipped" and value.get("reason") == "git_view":
        return labels["stop_git_view"]
    if value.get("status") not in ("partial", "failed"):
        return ""
    stop = value.get("stop_reason")
    reason = labels["stop_unknown"]
    if isinstance(stop, str) and stop in _KNOWN_STOPS:
        reason = labels["stop_" + stop]
    submission = value.get("submission_status")
    if (
        value["status"] == "failed"
        and isinstance(submission, str)
        and submission in _SUBMISSION_STATES
    ):
        return labels["stop_submission"].format(
            reason=reason, submission=labels["submission_" + submission]
        )
    return reason


def describe(value: object, labels: dict[str, str] | None = None) -> str:
    labels = labels or report_labels()
    if not isinstance(value, dict):
        return labels["unavailable"].lower()
    status = value.get("status")
    if status not in ("completed", "skipped", "failed", "partial", "unavailable"):
        return labels["unavailable"].lower()
    details = [labels[status].lower()]
    if reason := stop_label(value, labels):
        details.append(reason)
    if value.get("declared_completion") in ("complete", "partial", "unknown"):
        details.append(
            labels["local_declared"].format(
                declaration=labels[value["declared_completion"]].lower()
            )
        )
    if filter_label := report_filter_label(value, labels):
        details.append(filter_label)
    elif value.get("report_state") == "unavailable":
        details.append(labels["unavailable"].lower())
    plan = value.get("plan")
    if isinstance(plan, dict):
        details.append(
            labels[
                "local_plan_reported"
                if plan.get("comparison") == "reported"
                else "local_plan_unavailable"
            ]
        )
    summary = ", ".join(details)
    facts = value.get("diagnostics")
    if status == "failed" and isinstance(facts, dict) and "stop_reason" not in value:
        errors = facts.get("errors")
        signals = [facts.get("native_stop"), *(errors if isinstance(errors, list) else [])]
        observed = [
            labels["stop_" + code]
            for code in signals
            if isinstance(code, str) and code in _KNOWN_STOPS
        ]
        if observed:
            summary += ". " + labels["local_observed"].format(
                signals=" · ".join(dict.fromkeys(observed))
            )
        if (
            facts.get("budget_reached") is True
            and value.get("submission_status") == "not_submitted"
        ):
            summary += ". " + labels["local_unsubmitted_limit"]
    return summary


def markdown_section(value: object, *, budget: int | None = None) -> str:
    """Render already admitted Analysis for a private Markdown destination."""
    labels = report_labels()
    text = (
        value.get("markdown")
        if isinstance(value, dict) and value.get("report_state") is None
        else None
    )
    usage = value.get("usage") if isinstance(value, dict) else None
    total = usage.get("total_tokens") if isinstance(usage, dict) else None
    accounting = ""
    if budget is not None:
        spent = f"{total:,}" if type(total) is int and 0 <= total < 2**63 else labels["unknown"]
        limit = f"{budget:,}" if budget else labels["unlimited"]
        accounting = "\n\n" + labels["local_usage"].format(spent=spent, limit=limit)
        if budget and type(total) is int and budget < total < 2**63:
            accounting += " " + labels["local_overshoot"]
    return (
        "## "
        + labels["local_title"]
        + "\n\n"
        + labels["local_status"].format(status=describe(value, labels))
        + accounting
        + ("\n\n" + markdown_code_block("text", text) if isinstance(text, str) and text else "")
        + "\n"
    )


def publication_verified(value: object, digest: object, identity: object) -> bool:
    """Verify the exact job, identity and admitted value before any GitLab write."""
    return bool(
        isinstance(value, dict)
        and isinstance(digest, str)
        and re.fullmatch(r"[0-9a-f]{64}", digest)
        and hmac.compare_digest(publication_digest(value, identity) or "", digest)
    )
