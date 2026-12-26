"""Aggregate publication claims without exposing private payload fields."""

from collections import Counter, defaultdict
from decimal import Decimal
from itertools import repeat
from typing import Any

from ocr_toolkit.ocr_result import PUBLIC_REVIEW_TOOL_CALL_NAMES
from ocr_toolkit.posting.fallback import FALLBACK_REASONS
from ocr_toolkit.reporting.metadata import OCR_FINDING_CATEGORY_ORDER, OCR_FINDING_SEVERITY_ORDER
from ocr_toolkit.review_runtime import valid_runtime
from ocr_toolkit.telemetry.assumptions import ModelAssumption
from ocr_toolkit.telemetry.publications.approval import PRIMARY_REFUSAL_CODES
from ocr_toolkit.telemetry.publications.grammar import (
    OCR_FAILURE_STATUS_TYPES,
    OCR_FEDERATION_COUNTERS,
    OCR_MCP_KINDS,
    OCR_PROVIDER_FAILURE_REASON_SET,
    OCR_PUBLICATION_DLP_REASON_KEYS,
    OCR_PUBLICATION_DLP_SOURCE_KEYS,
    OCR_SETUP_AUTHORITIES,
    model_publication,
)
from ocr_toolkit.telemetry.rates import cost_token_counts, publication_model

from .common import closed, count, data, distribution, quantile, ratio, sum_fields, timestamp
from .cost import COST_SOURCES, CacheCosts, observe_cost
from .delivery import OUTCOMES, PARTIAL_OUTCOMES, SUCCESS_OUTCOMES

_GROUPS = {
    "severity": OCR_FINDING_SEVERITY_ORDER,
    "categories": OCR_FINDING_CATEGORY_ORDER,
    "posting": (
        "inline",
        "general",
        "fallback",
        "omitted",
        "suppressed",
        "retained",
        "limited",
        "failed",
        "carried_forward",
        "publication_limit",
    ),
    "gitlab_history": (
        "history_reviews",
        "history_fresh",
        "history_verified",
        "history_unverified",
        "history_lost_reviews",
    ),
    "coverage": ("selected", "completed", "reused", "failed", "waived", "excluded"),
    "tool_calls_by_name": (*sorted(PUBLIC_REVIEW_TOOL_CALL_NAMES), "other"),
    "mcp": ("servers", "calls"),
    "completed_evidence_actions": ("summary", "list", "get", "search", "coverage"),
    "tokens": ("input", "output", "cached", "cache_write", "reasoning", "total", "other"),
    "repository_coverage": ("ordinary_completed", "ordinary_changed", "gitlink_changes"),
    "federation": ("tools", "ocr_attempts", *OCR_FEDERATION_COUNTERS),
    "ocr_core_advisory": ("actual", "recommended"),
    "fallback_reasons": (*FALLBACK_REASONS, "other"),
}
_MODEL_BUCKETS = {
    "posting_mode": ("draft", "direct"),
    "approval_state": ("approved", "not eligible", "disabled", "skipped", "failed"),
    "diagram_state": (
        "disabled",
        "unsupported",
        "not-generated",
        "not-applicable",
        "generated",
        "omitted-invalid",
    ),
}
_DLP_REASONS = tuple(sorted(OCR_PUBLICATION_DLP_REASON_KEYS))
_DLP_SOURCES = tuple(sorted(OCR_PUBLICATION_DLP_SOURCE_KEYS))


def technical_summary(
    reviews: list[dict[str, Any]],
    models: dict[str, str],
    *,
    prices: dict[str, Any],
    costs: bool,
    project_model_hints: list[str | None] | None = None,
    assumption: ModelAssumption | None = None,
) -> dict[str, Any]:
    """Aggregate review signals and keep pricing coverage separate from cache coverage."""

    recognized = [row for row in reviews if row.get("recognized", True) is True]
    hints = project_model_hints if project_model_hints is not None else repeat(None, len(reviews))
    model_entries = [
        (row, hint) for row, hint in zip(reviews, hints, strict=True) if model_publication(row)
    ]
    model_rows = [row for row, _ in model_entries]
    observed, fields = Counter(), Counter()
    approval_refusals: Counter[str] = Counter()
    groups: dict[str, Counter[str]] = defaultdict(Counter)
    dlp: dict[str, Counter[str]] = defaultdict(Counter)
    by_model: dict[str, Counter[str]] = defaultdict(Counter)
    priced_successful = 0
    successful_cost = Decimal(0)
    model_costs: dict[str, Decimal] = defaultdict(Decimal)
    by_cost_source: dict[str, Counter[str]] = defaultdict(Counter)
    unpriced: Counter[str] = Counter()
    source_costs: dict[str, Decimal] = defaultdict(Decimal)
    amounts: list[float] = []
    daily: dict[str, Decimal] = defaultdict(Decimal)
    daily_models: list[tuple[str, str, str, str, Decimal, Decimal]] = []
    configured_models = {
        model: f"Configuration price {index:02d}"
        for index, model in enumerate(
            sorted({model for model in project_model_hints or [] if model}), 1
        )
    }
    cache_costs = CacheCosts()
    assumable = 0
    for row in recognized:
        if row.get("approval_state") == "not eligible":
            observed["recognized_refusals"] += 1
            reason = closed(row.get("approval_primary_reason"), PRIMARY_REFUSAL_CODES)
            if reason != "unknown":
                approval_refusals[reason] += 1
        observed["outcomes." + closed(row.get("outcome"), OUTCOMES)] += 1
        observed[
            "kinds."
            + closed(
                row.get("result_kind", "model"),
                ("model", "pre_model", "terminal_lifecycle", "status", "provider_failure"),
            )
        ] += 1
        if row.get("result_kind") == "provider_failure":
            observed[
                "provider_failure_reason."
                + closed(row.get("provider_failure_reason"), OCR_PROVIDER_FAILURE_REASON_SET)
            ] += 1
        if row.get("result_kind") == "status":
            observed[
                "status_type." + closed(row.get("status_type"), OCR_FAILURE_STATUS_TYPES.values())
            ] += 1
        if rejection := data(row.get("review_rejection")):
            observed[
                "review_rejection."
                + closed(
                    rejection.get("reason"),
                    ("evidence-use-unconfirmed", "evidence-action-attribution-invalid"),
                )
            ] += 1
            sum_fields(groups["review_rejection"], rejection, ("reported_calls",))
        if row.get("outcome") == "setup_pending":
            observed[
                "setup_authority."
                + closed(row.get("setup_authority"), (*OCR_SETUP_AUTHORITIES, "unavailable"))
            ] += 1
        if row.get("terminal_lifecycle") in ("merged", "closed"):
            observed["terminal_lifecycle." + row["terminal_lifecycle"]] += 1
        if limits := data(row.get("pre_model_limit")):
            unit = closed(
                limits.get("unit"), ("characters", "bytes", "tokens", "files", "records", "entries")
            )
            sum_fields(groups["pre_model_limit." + unit], limits, ("actual", "limit"))
        if isinstance(coverage := row.get("repository_coverage"), dict):
            coverage_state = closed(coverage.get("state"), ("partial", "not_started"))
            sum_fields(
                groups["repository_coverage." + coverage_state],
                coverage,
                _GROUPS["repository_coverage"],
            )
        else:
            coverage_state = "unavailable"
        observed[
            "repository_signal."
            + ("invalid" if row.get("repository_coverage_invalid") else coverage_state)
        ] += 1
    for row, project_model in model_entries:
        for group, keys in _GROUPS.items():
            if group == "repository_coverage":
                continue
            value = data(row.get(group))
            fields[group] += any(count(value.get(key)) is not None for key in keys)
            sum_fields(groups[group], value, keys)
        for field in (
            "findings",
            "tool_calls",
            "reviewer_suppressed_findings",
            "retained_findings",
            "warning_count",
        ):
            if (value_count := count(row.get(field))) is not None:
                fields[field] += 1
                observed[field] += value_count
        observed[
            "review_modes."
            + (
                "invalid"
                if row.get("review_mode_invalid") is True
                else closed(
                    row.get("review_mode"),
                    ("protected_default_fallback", "limited_comment_only", "unavailable"),
                )
            )
        ] += 1
        for field, choices in _MODEL_BUCKETS.items():
            if (state := row.get(field)) in choices:
                fields[field] += 1
                observed[field + "." + state] += 1
        observed["legacy_context_policy"] += row.get("legacy_context_policy") is True
        if mcp := data(row.get("mcp")):
            kind = closed(mcp.get("kind"), OCR_MCP_KINDS.values())
            sum_fields(
                groups["mcp." + kind],
                mcp.get("calls_by_name"),
                ("ocr_toolkit", "ocr_toolkit_evidence", "ocr_toolkit_federation", "other"),
            )
        signal = data(row.get("publication_filter"))
        if signal:
            fields["publication_filter"] += 1
            dlp["states"][
                closed(
                    signal.get("state"),
                    ("passed", "disabled", "filtered", "publication-filtered", "private-sanitized"),
                )
            ] += 1
            public = data(signal.get("public_output"))
            sum_fields(
                dlp["reasons"],
                public.get("reason_counts", signal.get("reason_counts")),
                _DLP_REASONS,
            )
            sum_fields(dlp["retained"], signal.get("retained"), ("comments", "warnings", "fields"))
            sum_fields(
                dlp["omitted"], public or signal.get("omitted"), ("comments", "warnings", "fields")
            )
            sum_fields(
                dlp["retained"],
                {key: signal.get("retained_" + key) for key in ("comments", "warnings")},
                ("comments", "warnings"),
            )
            sum_fields(
                dlp["historical_field_counts"], signal, ("omitted_fields", "sanitized_fields")
            )
            sum_fields(
                dlp["historical_reasons"], signal.get("historical_reason_counts"), _DLP_REASONS
            )
            if not public and not signal.get("omitted"):
                sum_fields(
                    dlp["omitted"],
                    {key: signal.get("omitted_" + key) for key in ("comments", "warnings")},
                    ("comments", "warnings"),
                )
            sum_fields(dlp["retained"], signal, ("carried_forward_comments",))
            sum_fields(
                dlp["private_sanitization_fields"], signal.get("private_sanitization"), ("fields",)
            )
            sum_fields(
                dlp["private_sanitization"],
                data(signal.get("private_sanitization")).get("reason_counts"),
                _DLP_REASONS,
            )
            sum_fields(dlp["sources"], signal.get("source_attribution"), _DLP_SOURCES)
        for gate in ("arguments", "result"):
            sum_fields(
                groups["federation_" + gate],
                data(data(row.get("federation")).get("dlp_gates")).get(gate),
                _DLP_REASONS,
            )
        model = publication_model(row)
        label = models.get(model, "unknown") if model is not None else "unknown"
        by_model[label]["results"] += 1
        sum_fields(by_model[label], row.get("tokens"), _GROUPS["tokens"])
        if costs:
            observation = observe_cost(
                row, prices, project_model=project_model, assumption=assumption
            )
            if observation.gap is not None:
                unpriced[observation.gap] += 1
                if (
                    observation.gap == "model_unavailable"
                    and row.get("model_rejected") is not True
                    and (usage := cost_token_counts(row.get("tokens")))
                    and usage.complete
                ):
                    assumable += 1
            source_counts = by_cost_source[observation.source]
            source_counts["model_results"] += 1
            source_counts["usage_available"] += observation.usage_available
            if observation.estimate is not None:
                amounts.append(float(observation.estimate))
                day = timestamp(row.get("created_at"))
                day_label = day.date().isoformat() if day else "unknown"
                daily[day_label] += observation.estimate
                if observation.undiscounted is not None:
                    cache_costs.add(row["tokens"], observation.estimate, observation.undiscounted)
                    runtime = row.get("review_runtime")
                    toolkit, ocr = (
                        (runtime["toolkit"], runtime["ocr"])
                        if valid_runtime(runtime)
                        else (
                            "unknown",
                            "unknown",
                        )
                    )
                    comparison_label = label
                    if observation.source == "operator_assumed_model":
                        comparison_label = "Operator price"
                    elif observation.source == "current_project_configuration" and project_model:
                        comparison_label = configured_models[project_model]
                    daily_models.append(
                        (
                            day_label,
                            comparison_label,
                            toolkit,
                            ocr,
                            observation.estimate,
                            observation.undiscounted,
                        )
                    )
                if closed(row.get("outcome"), SUCCESS_OUTCOMES) in SUCCESS_OUTCOMES:
                    priced_successful += 1
                    successful_cost += observation.estimate
                source_counts["priced_results"] += 1
                source_costs[observation.source] += observation.estimate
                if observation.source == "publication_model":
                    by_model[label]["priced_results"] += 1
                    model_costs[label] += observation.estimate
    tool_calls = [count(row.get("tool_calls")) for row in model_rows]
    tool_distribution = distribution(float(value) for value in tool_calls if value is not None)
    unrecognized_tokens: Counter[str] = Counter()
    for row in reviews:
        if row.get("recognized", True) is not True:
            sum_fields(unrecognized_tokens, row.get("tokens"), _GROUPS["tokens"])
    result: dict[str, Any] = {
        "observed_publications": len(reviews),
        "recognized_publications": len(recognized),
        "recognized_publication_coverage": ratio(len(recognized), len(reviews)),
        "model_results": len(model_rows),
        "successful_model_results": sum(
            closed(row.get("outcome"), SUCCESS_OUTCOMES) in SUCCESS_OUTCOMES for row in model_rows
        ),
        "partial_model_results": sum(
            closed(row.get("outcome"), PARTIAL_OUTCOMES) in PARTIAL_OUTCOMES for row in model_rows
        ),
        "clean_model_results": sum(
            row.get("outcome") == "complete"
            and count(row.get("findings")) == 0
            and row.get("findings_reported", True) is True
            and not data(row.get("posting")).get("omitted")
            and count(row.get("retained_findings")) == 0
            and not row.get("retained_findings_invalid")
            and not row.get("previous_open")
            and not row.get("reviewer_suppressed_findings")
            and not row.get("repository_coverage")
            and not row.get("repository_coverage_invalid")
            and not row.get("coverage_invalid")
            for row in model_rows
        ),
        "summary": dict(observed),
        "unrecognized_token_counts": dict(unrecognized_tokens),
        "field_coverage": {
            field: ratio(fields[field], len(model_rows))
            for field in (
                *_GROUPS,
                "findings",
                "tool_calls",
                "publication_filter",
                "reviewer_suppressed_findings",
                "retained_findings",
                "warning_count",
                *_MODEL_BUCKETS,
            )
            if field != "repository_coverage"
        },
        "counts": {field: dict(values) for field, values in groups.items() if values},
        "publication_dlp": {field: dict(values) for field, values in dlp.items() if values},
        "approval_refusals": {
            "by_primary_reason": dict(approval_refusals),
            "primary_reason_coverage": ratio(
                sum(approval_refusals.values()), observed["recognized_refusals"]
            ),
        },
        "tool_call_distribution": {
            key.removesuffix("_seconds"): value for key, value in tool_distribution.items()
        },
        "models": [
            {
                "model": label,
                **dict(counters),
                **(
                    {"estimated_usd": float(model_costs[label]) if label in model_costs else None}
                    if costs
                    else {}
                ),
            }
            for label, counters in sorted(by_model.items())
        ],
    }
    if costs:
        priced = sum(values["priced_results"] for values in by_cost_source.values())
        missing_cache = priced - cache_costs.reads
        with_usage = sum(values["usage_available"] for values in by_cost_source.values())
        amounts.sort()
        common_daily: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
        common_versions: dict[tuple[str, str, str], Decimal] = defaultdict(Decimal)
        review_prices = []
        for day, model, toolkit, ocr, estimate, undiscounted in daily_models:
            price = undiscounted if missing_cache else estimate
            common_daily[day, model] += price
            common_versions[model, toolkit, ocr] += price
            review_prices.append({"model": model, "usd": float(price)})
        result["cost"] = {
            "cache_unknown": missing_cache,
            "writes_unknown": priced - cache_costs.writes,
            "cache_effect": cache_costs.summary(priced),
            "unpriced_results": len(model_rows) - priced,
            "assumable_results": assumable,
            "budget_stops": sum(row.get("outcome") == "budget_exceeded" for row in model_rows),
            "incomplete_results": sum(row.get("outcome") == "incomplete" for row in model_rows),
            "mean_usd": float(sum(source_costs.values()) / priced) if priced else None,
            "median_usd": quantile(amounts, 0.5),
            "p90_usd": quantile(amounts, 0.9),
            "daily_spend": [
                {"date": day, "estimated_usd": float(value)} for day, value in sorted(daily.items())
            ],
            "comparison": {
                "basis": "full_input_price" if missing_cache else "observed_cache",
                "total_usd": float(sum(common_daily.values())) if common_daily else None,
                "daily": [
                    {"date": day, "model": model, "estimated_usd": float(value)}
                    for (day, model), value in sorted(common_daily.items())
                ],
                "versions": [
                    {"model": model, "toolkit": toolkit, "ocr": ocr, "estimated_usd": float(value)}
                    for (model, toolkit, ocr), value in sorted(common_versions.items())
                ],
                "reviews": review_prices,
            },
            "priced_successful_results": priced_successful,
            "estimated_cost_per_100_priced_successful_results": float(
                successful_cost * 100 / priced_successful
            )
            if priced_successful
            else None,
            "estimated_usd": float(sum(source_costs.values())) if priced else None,
            "pricing_coverage": ratio(priced, len(model_rows)),
            "usage_coverage": ratio(with_usage, len(model_rows)),
            "unpriced_by_reason": dict(unpriced),
            "by_source": {
                source: {
                    "model_results": by_cost_source[source]["model_results"],
                    "estimated_usd": float(source_costs[source])
                    if source in source_costs
                    else None,
                    "pricing_coverage": ratio(
                        by_cost_source[source]["priced_results"],
                        by_cost_source[source]["model_results"],
                    ),
                    "usage_coverage": ratio(
                        by_cost_source[source]["usage_available"],
                        by_cost_source[source]["model_results"],
                    ),
                }
                for source in COST_SOURCES
            },
        }
    return result
