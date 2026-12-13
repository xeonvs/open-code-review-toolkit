"""Opt-in native Analysis arguments and its bounded private result projection."""

from __future__ import annotations

import hmac
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from ocr_toolkit.common.markdown import (
    markdown_code_block,
    neutralize_quick_actions,
    neutralize_suggestion_fences,
)
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenValue, check_text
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
_LOOP_STOPS = {
    "token_budget": "Analysis token budget reached",
    "max_rounds": "round limit reached",
    "empty_rounds": "too many empty rounds",
    "compression": "context compression limit reached",
}
_STOP_LABELS = {
    **_LOOP_STOPS,
    "timeout": "Analysis timed out",
    "cancelled": "Analysis was cancelled",
}
_ERROR_STOPS = {
    "analysis timed out": "timeout",
    "analysis was canceled": "cancelled",
    "analysis token budget exhausted": "token_budget",
}


@dataclass(frozen=True, slots=True)
class AnalysisOptions:
    """Keep model-only options out of preview and subprocess environment."""

    enabled: bool = False
    budget: int = 0
    policy: Literal["advice", "auto"] | None = None

    def native_args(self) -> list[str]:
        if not self.enabled:
            return []
        return ["--analysis", "--analysis-max-tokens-budget", str(self.budget)]


def extract_options(
    args: list[str], environment: Mapping[str, str], *, local: bool = False
) -> tuple[list[str], AnalysisOptions]:
    """Normalize toolkit environment and explicit OCR argument forms once."""

    enabled = environment.get("OCR_ANALYSIS", "false").strip().lower()
    budget = environment.get("OCR_ANALYSIS_MAX_TOKENS_BUDGET", "0").strip()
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


def _partial_stop(meta: dict[str, object]) -> str | None:
    """OCR v2 reports deadlines and cancellation separately from loop stops."""
    stop = meta.get("stop_reason", "none")
    errors = meta.get("errors", [])
    if not isinstance(stop, str) or not isinstance(errors, list):
        return None
    if not errors:
        return stop if stop in _LOOP_STOPS else None
    if len(errors) != 1 or not isinstance(errors[0], str):
        return None
    reason = _ERROR_STOPS.get(errors[0])
    if stop in ("none", "preparation") or (stop in _LOOP_STOPS and stop == reason):
        return reason
    return None


def admit_analysis(
    payload: dict[str, object],
    *,
    requested: bool,
    forbidden: tuple[str | ForbiddenValue, ...],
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
    if status == "partial" and (stop := _partial_stop(meta)):
        result["stop_reason"] = stop
    errors = meta.get("errors")
    if (
        status == "skipped"
        and isinstance(errors, list)
        and any(
            isinstance(error, str)
            and re.fullmatch(
                r"analysis cannot reproduce the active Git view: GIT_[A-Z0-9_]{1,48} is set", error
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
    if status in {"completed", "partial"}:
        if not isinstance(markdown, str) or not markdown:
            result["report_state"] = "unavailable"
            return result
        checked = check_text(
            markdown, publication=True, enabled=True, budgets=_MARKDOWN_BUDGETS, forbidden=forbidden
        )
        if checked.admitted and checked.text is not None and checked.text.strip():
            result["markdown"] = checked.text
        else:
            result["report_state"] = "filtered"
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


def describe(value: object) -> str:
    if not isinstance(value, dict):
        return "unavailable"
    status = value.get("status")
    if status not in ("completed", "skipped", "failed", "partial", "unavailable"):
        return "unavailable"
    details = [str(status)]
    if status == "partial":
        stop = value.get("stop_reason")
        label = _STOP_LABELS.get(stop) if isinstance(stop, str) else None
        details.append(label or "stop reason unavailable")
    if status == "skipped" and value.get("reason") == "git_view":
        details.append("Git environment overrides prevent Analysis from reproducing this checkout")
    if value.get("declared_completion") in ("complete", "partial", "unknown"):
        details.append("declared " + value["declared_completion"])
    if value.get("report_state") in ("filtered", "unavailable"):
        details.append(value["report_state"])
    plan = value.get("plan")
    if isinstance(plan, dict):
        details.append(
            "plan comparison reported"
            if plan.get("comparison") == "reported"
            else "plan comparison unavailable"
        )
    return ", ".join(details)


def markdown_section(value: object, *, budget: int | None = None) -> str:
    """Render already admitted Analysis for a private Markdown destination."""
    text = value.get("markdown") if isinstance(value, dict) else None
    usage = value.get("usage") if isinstance(value, dict) else None
    total = usage.get("total_tokens") if isinstance(usage, dict) else None
    accounting = ""
    if budget is not None:
        spent = f"{total:,}" if type(total) is int and 0 <= total < 2**63 else "unknown"
        limit = f"{budget:,}" if budget else "unlimited"
        accounting = f"\n\nAnalysis token usage is {spent}. The soft budget is {limit}. Provider cost is unknown."
        if budget and type(total) is int and budget < total < 2**63:
            accounting += " Usage exceeded the soft budget."
    return (
        "## Behavior/Impact Analysis\n\nStatus: "
        + describe(value)
        + accounting
        + ("\n\n" + markdown_code_block("text", text) if isinstance(text, str) and text else "")
        + "\n"
    )


def public_section(value: object, digest: object, identity: object) -> str:
    """Recheck the receipt-bound text before placing it inside a GitLab note."""
    if (
        not isinstance(value, dict)
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
        or not hmac.compare_digest(publication_digest(value, identity) or "", digest)
    ):
        return ""

    title = "Behavior/Impact Analysis (" + describe(value) + ")"
    body = value.get("markdown")
    if isinstance(body, str):
        checked = check_text(body, publication=True, enabled=True, budgets=_MARKDOWN_BUDGETS)
        if not checked.admitted or checked.text != body:
            body = "Report text filtered at publication."
        body = neutralize_quick_actions(
            neutralize_suggestion_fences(markdown_code_block("text", body))
        )
    else:
        body = "No report text available."
    return f"<details>\n<summary>{title}</summary>\n\n{body}\n\n</details>"
