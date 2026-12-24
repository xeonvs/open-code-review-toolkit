"""Compare observed review usage at one supported workload within each model."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from math import exp, expm1, isclose, log, log1p
from random import Random
from statistics import mean
from typing import Any

from ocr_toolkit.review_runtime import BYTE_FIELDS, valid_runtime
from ocr_toolkit.telemetry.rates import publication_model

from .common import count, data, quantile, review_rows
from .delivery import SUCCESS_OUTCOMES

REFERENCE_FILES = 5
MIN_MERGE_REQUESTS = 5
BOOTSTRAP_ROUNDS = 160
_REFERENCE = log(REFERENCE_FILES)
_MAX_LOG_TOKENS = log(2**63 - 1)
type Version = tuple[str, str]
type MergeRequest = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Usage:
    """Hold only model-usage counts and a transient merge-request sampling key."""

    mr: MergeRequest
    version: Version
    log_files: float
    log_tokens: float
    calls: int | None
    input_tokens: int | None


def _population(
    records: list[dict[str, Any]],
) -> tuple[dict[str, list[Usage]], Counter[str], dict[Version, list[dict[str, int | None]]]]:
    """Select complete comparable reviews and count exclusions and byte observations."""
    cohorts: dict[str, list[Usage]] = defaultdict(list)
    exclusions: Counter[str] = Counter()
    sizes: dict[Version, list[dict[str, int | None]]] = defaultdict(list)
    for record in records:
        mr = (record["project_id"], record["iid"])
        for review in review_rows(record):
            runtime = review.get("review_runtime")
            version = None
            if valid_runtime(runtime):
                version = runtime["toolkit"], runtime["ocr"]
                sizes[version].append({field: runtime[field] for field in BYTE_FIELDS})
            coverage = data(review.get("coverage"))
            files = count(coverage.get("completed"))
            tokens = data(review.get("tokens"))
            token_total = count(tokens.get("total"))
            model = publication_model(review)
            outcome = review.get("outcome")
            if not isinstance(outcome, str) or outcome not in SUCCESS_OUTCOMES:
                exclusions["unfinished"] += 1
            elif model is None:
                exclusions["unknown_model"] += 1
            elif version is None:
                exclusions["unknown_version"] += 1
            elif (
                not files
                or files != count(coverage.get("selected"))
                or review.get("coverage_invalid")
            ):
                exclusions["unverified_workload"] += 1
            elif not token_total:
                exclusions["unknown_tokens"] += 1
            else:
                cohorts[model].append(
                    Usage(
                        mr,
                        version,
                        log(files),
                        log(token_total),
                        count(review.get("tool_calls")),
                        count(tokens.get("input")),
                    )
                )
    return cohorts, exclusions, sizes


def _fit(
    groups: dict[Version, list[Usage]], value: Callable[[Usage], float]
) -> tuple[float, dict[Version, float]]:
    """Estimate a common within-version slope and one value per version."""
    centers: dict[Version, tuple[float, float]] = {}
    squared = product = 0.0
    for version, items in groups.items():
        x = mean(item.log_files for item in items)
        y = mean(map(value, items))
        centers[version] = (x, y)
        squared += sum((item.log_files - x) ** 2 for item in items)
        product += sum((item.log_files - x) * (value(item) - y) for item in items)
    slope = product / squared if squared > 1e-12 else 0.0
    estimates = {version: y + slope * (_REFERENCE - x) for version, (x, y) in centers.items()}
    return slope, {
        version: estimate
        for version, estimate in estimates.items()
        if abs(estimate) <= _MAX_LOG_TOKENS
    }


def _version_key(version: Version) -> tuple[object, ...]:
    """Order typed version pairs numerically, with development builds first."""
    toolkit, ocr = version
    core, separator, development = toolkit.partition(".dev")
    return (
        tuple(map(int, core.split("."))),
        not separator,
        int(development) if separator else 0,
        tuple(map(int, ocr.split("."))),
    )


def _interval(log_values: list[float]) -> list[float] | None:
    """Return a central 90 percent interval only with enough valid resamples."""
    if len(log_values) < 0.9 * BOOTSTRAP_ROUNDS:
        return None
    log_values.sort()
    low, high = quantile(log_values, 0.05), quantile(log_values, 0.95)
    assert low is not None and high is not None
    return [exp(low), exp(high)]


def _in_scope(items: list[Usage]) -> bool:
    """Require independent merge requests and observed support for the reference size."""
    return len({item.mr for item in items}) >= MIN_MERGE_REQUESTS and min(
        item.log_files for item in items
    ) <= _REFERENCE <= max(item.log_files for item in items)


def _bootstrap(
    groups: dict[Version, list[Usage]],
) -> tuple[dict[Version, list[float]], dict[tuple[Version, Version], list[float]]]:
    """Resample merge requests together across versions to retain paired evidence."""
    units: dict[MergeRequest, list[Usage]] = defaultdict(list)
    for items in groups.values():
        for item in items:
            units[item.mr].append(item)
    versions = sorted(groups, key=_version_key)
    neighbors = tuple(pairwise(versions))
    values: dict[Version, list[float]] = defaultdict(list)
    ratios: dict[tuple[Version, Version], list[float]] = defaultdict(list)
    population = [units[mr] for mr in sorted(units)]
    random = Random(0)
    for _ in range(BOOTSTRAP_ROUNDS if population else 0):
        sample: dict[Version, list[Usage]] = defaultdict(list)
        for unit in random.choices(population, k=len(population)):
            for item in unit:
                sample[item.version].append(item)
        _, estimates = _fit(sample, lambda row: row.log_tokens)
        for version, estimate in estimates.items():
            values[version].append(estimate)
        for earlier, later in neighbors:
            if earlier in estimates and later in estimates:
                ratios[earlier, later].append(estimates[later] - estimates[earlier])
    return values, ratios


def _model_summary(items: list[Usage]) -> list[dict[str, Any]]:
    """Report version estimates and ratios only within one observed model."""
    all_groups: dict[Version, list[Usage]] = defaultdict(list)
    for item in items:
        all_groups[item.version].append(item)
    comparable = {version: rows for version, rows in all_groups.items() if _in_scope(rows)}
    slope, estimates = _fit(comparable, lambda row: row.log_tokens)
    call_groups = {
        version: observed
        for version, rows in comparable.items()
        if (observed := [row for row in rows if row.calls is not None]) and _in_scope(observed)
    }
    _, normalized_calls = _fit(call_groups, lambda row: log1p(row.calls or 0))
    intervals, ratios = _bootstrap(comparable)
    result = []
    predecessor = None
    for version in sorted(all_groups, key=_version_key):
        rows = all_groups[version]
        estimate = estimates.get(version)
        per_call = [
            row.input_tokens / row.calls
            for row in rows
            if row.input_tokens is not None and row.calls
        ]
        comparison = None
        if estimate is not None and predecessor is not None:
            interval = _interval(ratios[predecessor, version])
            if interval is not None:
                comparison = {
                    "reference": {"toolkit": predecessor[0], "ocr": predecessor[1]},
                    "ratio": exp(estimate - estimates[predecessor]),
                    "interval90": interval,
                    "direction": "higher"
                    if interval[0] > 1 and not isclose(interval[0], 1)
                    else "lower"
                    if interval[1] < 1 and not isclose(interval[1], 1)
                    else None,
                }
        adjusted = [row.log_tokens + slope * (_REFERENCE - row.log_files) for row in rows]
        result.append(
            {
                "toolkit": version[0],
                "ocr": version[1],
                "reviews": len(rows),
                "merge_requests": len({row.mr for row in rows}),
                "tokens": exp(estimate) if estimate is not None else None,
                "interval90": _interval(intervals[version]),
                "sample_tokens": [exp(value) for value in adjusted if abs(value) <= _MAX_LOG_TOKENS]
                if estimate is not None
                else [],
                "tool_calls": max(0.0, expm1(normalized_calls[version]))
                if version in normalized_calls
                else None,
                "mean_input_per_call": mean(per_call) if per_call else None,
                "comparison": comparison,
            }
        )
        if estimate is not None:
            predecessor = version
    return result


def version_usage(records: list[dict[str, Any]], labels: dict[str, str]) -> dict[str, Any]:
    """Publish aggregate usage facts without exposing merge-request identities."""
    cohorts, excluded, sizes = _population(records)
    return {
        "reference_files": REFERENCE_FILES,
        "included": sum(map(len, cohorts.values())),
        "excluded": dict(sorted(excluded.items())),
        "models": [
            {"model": labels[model], "versions": _model_summary(cohorts[model])}
            for model in sorted(cohorts)
        ],
        "input_sizes": [
            {
                "toolkit": version[0],
                "ocr": version[1],
                "samples": sorted(
                    sizes[version],
                    key=lambda row: tuple(
                        -1 if row[key] is None else row[key] for key in BYTE_FIELDS
                    ),
                ),
            }
            for version in sorted(sizes, key=_version_key)
        ],
    }
