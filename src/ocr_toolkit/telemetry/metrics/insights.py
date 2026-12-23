"""Summarize finding feedback and independent Analysis with explicit populations."""

from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from ocr_toolkit.telemetry.publications.analysis import ANALYSIS_OUTCOMES

from .common import ratio
from .observations import SOURCE_STATES, Analysis, Finding, Observations

_RATINGS = ("positive", "negative", "mixed", "unrated", "unknown")
VERDICTS = (
    "confirmed",
    "partly_confirmed",
    "wrong",
    "disputed",
    "legacy_mixed",
    "unrated",
    "unknown",
)
_STOP_REASON_OUTCOMES = ("partial", "failed", "skipped")


def _sources[Note](sets: list[Observations[Note]]) -> dict[str, Any]:
    """Count latest source coverage by MR, including older and inaccessible MRs."""

    sources = Counter(item.source for item in sets)
    return {
        "sources": {state: sources[state] for state in SOURCE_STATES},
        "source_coverage": ratio(sources["complete"], len(sets)),
    }


def _weeks[Note](
    items: list[Note],
    start: datetime,
    horizon: datetime,
    event_at: Callable[[Note], datetime | None],
) -> dict[date, list[Note]]:
    """Group actual in-period note events by UTC weeks starting on Monday."""

    weeks: dict[date, list[Note]] = defaultdict(list)
    for item in items:
        when = event_at(item)
        if when is not None and start <= when <= horizon:
            day = when.date()
            weeks[day - timedelta(days=day.weekday())].append(item)
    return weeks


def _rating(finding: Finding) -> str:
    """Classify polarity once per finding using only paired observations."""

    positive, negative = finding["positive"], finding["negative"]
    if positive is None or negative is None:
        return "unknown"
    if positive and negative:
        return "mixed"
    if positive:
        return "positive"
    return "negative" if negative else "unrated"


def _verdict(finding: Finding, rating: str) -> str:
    """Use overlap to distinguish partial agreement from opposing verdicts."""

    if rating == "mixed":
        both = finding["both"]
        if both is None:
            return "legacy_mixed"
        return "partly_confirmed" if both == finding["negative"] else "disputed"
    return {"positive": "confirmed", "negative": "wrong"}.get(rating, rating)


def _quality(findings: list[Finding]) -> dict[str, Any]:
    """Calculate per-finding rates and paired known proposal applications."""

    ratings: Counter[str] = Counter()
    verdicts: Counter[str] = Counter()
    severity_category: dict[str, Counter[str]] = defaultdict(Counter)
    states: Counter[str] = Counter()
    observed: Counter[str] = Counter()
    proposals_observed = proposals_with_outcomes = applied = 0
    for finding in findings:
        rating = _rating(finding)
        ratings[rating] += 1
        verdicts[_verdict(finding, rating)] += 1
        severity_category[finding["severity"] or "unknown"][finding["category"] or "unknown"] += 1
        for field in ("resolved", "author_reply", "repeated"):
            value = finding[field]
            observed[field] += value is not None
            states[field] += value is True
        if (proposals := finding["proposals"]) is not None:
            proposals_observed += proposals
            observed["proposals"] += 1
        proposals_with_outcomes += finding["proposals_known"] or 0
        applied += finding["applied"] or 0
    rated = ratings["positive"] + ratings["negative"] + ratings["mixed"]
    return {
        "findings": len(findings),
        "ratings": {rating: ratings[rating] for rating in _RATINGS},
        "verdicts": {verdict: verdicts[verdict] for verdict in VERDICTS},
        "rated_coverage": ratio(rated, len(findings)),
        "rating_observation_coverage": ratio(rated + ratings["unrated"], len(findings)),
        "positive_rating": ratio(ratings["positive"], ratings["positive"] + ratings["negative"]),
        "fully_confirmed_rating": ratio(verdicts["confirmed"], rated),
        "at_least_partly_confirmed_rating": ratio(
            verdicts["confirmed"] + verdicts["partly_confirmed"], rated
        ),
        "disputed_rating": ratio(verdicts["disputed"], rated),
        "resolution": ratio(states["resolved"], observed["resolved"]),
        "author_reply": ratio(states["author_reply"], observed["author_reply"]),
        "repeated": ratio(states["repeated"], observed["repeated"]),
        "proposals_observed": proposals_observed,
        "proposal_observation_coverage": ratio(observed["proposals"], len(findings)),
        "proposal_outcome_coverage": ratio(proposals_with_outcomes, proposals_observed),
        "proposal_application": ratio(applied, proposals_with_outcomes),
        "severity_category": {
            severity: dict(categories) for severity, categories in severity_category.items()
        },
    }


def quality_summary(
    sets: list[Observations[Finding]], start: datetime, horizon: datetime
) -> dict[str, Any]:
    """Count verified individual findings, even when broader coverage is unknown."""

    findings = [finding for item in sets for finding in item.items]
    categories: dict[str, list[Finding]] = defaultdict(list)
    severities: dict[str, list[Finding]] = defaultdict(list)
    for finding in findings:
        categories[finding["category"] or "unknown"].append(finding)
        severities[finding["severity"] or "unknown"].append(finding)
    return {
        **_quality(findings),
        **_sources(sets),
        "merge_requests_with_findings": sum(bool(item.items) for item in sets),
        "date_coverage": ratio(
            sum(item["created_at"] is not None for item in findings), len(findings)
        ),
        "by_category": {
            category: _quality(items) for category, items in sorted(categories.items())
        },
        "by_severity": {
            severity: _quality(items) for severity, items in sorted(severities.items())
        },
        "weekly": [
            {"week_start": week.isoformat(), **_quality(items)}
            for week, items in sorted(
                _weeks(findings, start, horizon, lambda item: item["created_at"]).items()
            )
        ],
    }


def _analysis(analyses: list[Analysis]) -> dict[str, Any]:
    """Report observed published Analysis outcomes, stop reasons and known usage."""

    outcomes = Counter(item["outcome"] for item in analyses)
    tokens = [value for item in analyses if (value := item["tokens"]) is not None]
    reasons = Counter(item["reason"] for item in analyses if item["reason"] is not None)
    return {
        "messages": len(analyses),
        "outcomes": {outcome: outcomes[outcome] for outcome in sorted(ANALYSIS_OUTCOMES)},
        "reasons": dict(reasons),
        "reason_coverage": ratio(
            sum(
                item["reason"] is not None and item["outcome"] in _STOP_REASON_OUTCOMES
                for item in analyses
            ),
            sum(outcomes[outcome] for outcome in _STOP_REASON_OUTCOMES),
        ),
        "tokens": sum(tokens) if tokens else None,
        "token_coverage": ratio(len(tokens), len(analyses)),
    }


def analysis_summary(
    sets: list[Observations[Analysis]], start: datetime, horizon: datetime
) -> dict[str, Any]:
    """Keep Analysis independent of Review, including dates and usage counts."""

    analyses = [analysis for item in sets for analysis in item.items]
    return {
        **_analysis(analyses),
        **_sources(sets),
        "date_coverage": ratio(
            sum(item["published_at"] is not None for item in analyses), len(analyses)
        ),
        "weekly": [
            {"week_start": week.isoformat(), **_analysis(items)}
            for week, items in sorted(
                _weeks(analyses, start, horizon, lambda item: item["published_at"]).items()
            )
        ],
    }
