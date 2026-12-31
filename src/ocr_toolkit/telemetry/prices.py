"""Capture normalized per-token rates from the operator's configured model catalog."""

from __future__ import annotations

from datetime import UTC, datetime
from http.client import HTTPException
from typing import Any

from ocr_toolkit.preflight import PreflightError, _request_json
from ocr_toolkit.provider_config import ProviderConfigError, provider_config_from_environment
from ocr_toolkit.telemetry.rates import MODEL, rates
from ocr_toolkit.telemetry.snapshot import PriceSets, price_observations


def normalized_prices(payload: object) -> dict[str, dict[str, str]]:
    models = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return {}
    prices = {}
    ambiguous: set[str] = set()
    for model in models:
        if (
            not isinstance(model, dict)
            or not isinstance(model.get("id"), str)
            or not MODEL.fullmatch(model["id"])
        ):
            continue
        if pricing := rates(model.get("pricing")):
            name = model["id"]
            if name in prices and prices[name] != pricing:
                ambiguous.add(name)
            prices[name] = pricing
    return {
        name: {key: str(rate) for key, rate in pricing.items()}
        for name, pricing in prices.items()
        if name not in ambiguous
    }


def capture_prices() -> tuple[dict[str, dict[str, str]] | None, str | None]:
    try:
        provider = provider_config_from_environment()
        payload = _request_json(provider.require_models_url(), provider.request_headers())
        prices = normalized_prices(payload)
    except (
        PreflightError,
        ProviderConfigError,
        ValueError,
        RecursionError,
        HTTPException,
        OSError,
    ):
        return None, None
    if not prices:
        return None, None
    return prices, datetime.now(UTC).isoformat()


def refresh_prices(
    models: set[str],
    previous: dict[str, Any],
) -> tuple[PriceSets, dict[str, str | None], str | None]:
    """Prefer a fresh whole rate set, falling back only to the same saved model."""
    if not models:
        return {}, {}, None
    prices, captured = capture_prices()
    fresh, fresh_dates = price_observations({"prices": prices, "prices_at": captured})
    saved, saved_dates = price_observations(previous)
    updated = models & fresh.keys()
    missing = models - updated
    retained = missing & saved.keys()
    kept = {
        model: fresh[model] if model in updated else saved[model]
        for model in sorted(updated | retained)
    }
    dates = {
        model: fresh_dates[model] if model in updated else saved_dates[model] for model in kept
    }
    if not missing:
        return kept, dates, None
    reason = "Price catalog refresh incomplete." if fresh else "Price catalog unavailable."
    warning = f"{reason} Retained rate sets: {len(retained)}. Models without rates: {len(missing - retained)}."
    return kept, dates, warning
