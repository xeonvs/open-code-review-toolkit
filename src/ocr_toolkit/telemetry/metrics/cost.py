"""Estimate USD cost from usage, catalog rates, and an explicit model source."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from ocr_toolkit.telemetry.assumptions import ModelAssumption
from ocr_toolkit.telemetry.publications.grammar import model_publication
from ocr_toolkit.telemetry.rates import cost_token_counts, publication_model, rates

from .common import ratio, review_rows, rows
from .delivery import SUCCESS_OUTCOMES

CostSource = Literal[
    "publication_model", "operator_assumed_model", "current_project_configuration", "unavailable"
]
CostGap = Literal["model_unavailable", "usage_unavailable", "rates_unavailable"]
type PricedUnit = tuple[Decimal, CostSource]
COST_SOURCES = (
    "publication_model",
    "operator_assumed_model",
    "current_project_configuration",
    "unavailable",
)
_FAILED_MODEL_OUTCOMES = ("failed", "failed_result")
_REPEAT_ATTEMPTS = (
    "retry_same_pipeline",
    "rerun_same_revision",
    "retry_in_pipeline",
    "same_revision_new_pipeline",
    "repeat_same_pipeline",
    "repeat_new_pipeline",
)


@dataclass(frozen=True, slots=True)
class CostObservation:
    """Keep both prices for the same validated usage and model source."""

    source: CostSource
    usage_available: bool
    estimate: Decimal | None = None
    gap: CostGap | None = None
    undiscounted: Decimal | None = None


@dataclass(slots=True)
class CacheCosts:
    """Compare only priced results with at least one reported cache counter."""

    results: int = 0
    reads: int = 0
    writes: int = 0
    read_input: int = 0
    cached: int = 0
    full: Decimal = Decimal(0)
    observed: Decimal = Decimal(0)

    def add(self, tokens: dict[str, int], estimate: Decimal, full_price: Decimal) -> None:
        """Include explicit zeros and keep the read share on its own denominator."""

        if "cached" not in tokens and "cache_write" not in tokens:
            return
        self.results += 1
        self.full += full_price
        self.observed += estimate
        self.writes += "cache_write" in tokens
        if "cached" in tokens:
            self.reads += 1
            self.read_input += tokens["input"]
            self.cached += tokens["cached"]

    def summary(self, priced: int) -> dict[str, Any]:
        """Preserve write premiums, missing observations and a zero price baseline."""

        difference = self.full - self.observed
        return {
            "cache_coverage": ratio(self.results, priced),
            "cache_read_coverage": ratio(self.reads, priced),
            "cache_write_coverage": ratio(self.writes, priced),
            "cached_input_share": ratio(self.cached, self.read_input),
            "full_price_usd": float(self.full) if self.results else None,
            "cache_price_usd": float(self.observed) if self.results else None,
            "cache_difference_usd": float(difference) if self.results else None,
            "cache_difference_percent": float(100 * difference / self.full) if self.full else None,
        }


def observe_cost(
    row: dict[str, Any],
    prices: dict[str, Any],
    *,
    project_model: str | None = None,
    assumption: ModelAssumption | None = None,
) -> CostObservation:
    """Prefer the model from the publication, including when its catalog price is missing."""

    observed_model = publication_model(row)
    source: CostSource
    if observed_model is not None:
        model, source = observed_model, "publication_model"
    elif row.get("model_rejected") is True:
        model, source = None, "unavailable"
    elif assumption is not None and assumption.applies(row):
        model, source = assumption.model, "operator_assumed_model"
    elif project_model:
        model, source = project_model, "current_project_configuration"
    else:
        model, source = None, "unavailable"

    usage = cost_token_counts(row.get("tokens"))
    if model is None:
        return CostObservation(source, usage is not None, gap="model_unavailable")
    if usage is None:
        return CostObservation(source, usage_available=False, gap="usage_unavailable")
    input_tokens, output_tokens, cached, written, complete = usage
    if not complete:
        return CostObservation(source, usage_available=True, gap="usage_unavailable")
    pricing = rates(prices.get(model))
    if (
        pricing is None
        or (cached and "input_cache_read" not in pricing)
        or (written and "input_cache_write" not in pricing)
    ):
        return CostObservation(source, usage_available=True, gap="rates_unavailable")
    estimate = (
        (input_tokens - cached - written) * pricing["prompt"]
        + (written * pricing["input_cache_write"] if written else 0)
        + output_tokens * pricing["completion"]
        + (cached * pricing["input_cache_read"] if cached else 0)
    )
    undiscounted = input_tokens * pricing["prompt"] + output_tokens * pricing["completion"]
    return CostObservation(
        source, usage_available=True, estimate=estimate, undiscounted=undiscounted
    )


def estimated_cost(row: dict[str, Any], prices: dict[str, Any]) -> Decimal | None:
    """Return the explicit-publication estimate without a project fallback."""

    return observe_cost(row, prices).estimate


def _priced_population(
    estimates: list[PricedUnit], eligible: int, *, average: bool
) -> dict[str, Any]:
    """Use only priced units in the estimate and expose the eligible cohort size."""

    units = len(estimates)
    total = sum((amount for amount, _ in estimates), Decimal(0))
    sources = Counter(source for _, source in estimates)
    sources["unavailable"] = eligible - units
    return {
        "estimated_usd": float(total / units if average else total) if units else None,
        "pricing_coverage": ratio(units, eligible),
        "units": units,
        "by_source": {source: sources[source] for source in COST_SOURCES},
    }


def insight_costs(
    records: list[dict[str, Any]],
    prices: dict[str, Any],
    project_models: dict[int, str],
    *,
    applied: int,
    assumption: ModelAssumption | None = None,
) -> dict[str, Any]:
    """Estimate published Review usage where the pricing and event units are linked."""

    changes: list[PricedUnit] = []
    successes: list[PricedUnit] = []
    failures: list[PricedUnit] = []
    known_changes = known_successes = known_failures = repeats = 0
    for record in records:
        model = project_models.get(record["project_id"])
        priced: list[PricedUnit] = []
        publications = 0
        for row in review_rows(record):
            if not model_publication(row):
                if (
                    row.get("result_kind") == "status"
                    and row.get("status_type") == "failed_result"
                    and row.get("outcome") == "failed"
                ):
                    known_failures += 1
                continue
            publications += 1
            observation = observe_cost(row, prices, project_model=model, assumption=assumption)
            outcome = row.get("outcome")
            success = isinstance(outcome, str) and outcome in SUCCESS_OUTCOMES
            failed = outcome in _FAILED_MODEL_OUTCOMES
            known_successes += success
            known_failures += failed
            if observation.estimate is not None:
                unit = (observation.estimate, observation.source)
                priced.append(unit)
                if success:
                    successes.append(unit)
                if failed:
                    failures.append(unit)
        if publications:
            known_changes += 1
            if len(priced) == publications:
                used = {source for _, source in priced}
                source: CostSource = next(
                    candidate
                    for candidate in (
                        "current_project_configuration",
                        "operator_assumed_model",
                        "publication_model",
                    )
                    if candidate in used
                )
                changes.append((sum((amount for amount, _ in priced), Decimal(0)), source))
        repeats += sum(
            row.get("attempt_kind") in _REPEAT_ATTEMPTS for row in rows(record.get("runs"))
        )
    # GitLab note usage is attributable to a publication. The snapshot does not
    # identify the priced execution responsible for a specific proposal or retry.
    return {
        "per_change": _priced_population(changes, known_changes, average=True),
        "per_successful_result": _priced_population(successes, known_successes, average=True),
        "per_applied_proposal": _priced_population([], applied, average=True),
        "failed_result_spend": _priced_population(failures, known_failures, average=False),
        "repeat_spend": _priced_population([], repeats, average=False),
    }
