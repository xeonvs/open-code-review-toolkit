"""Validate the identity and scope of a portable, private GitLab observation."""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Container
from datetime import date, datetime
from typing import Any

from ocr_toolkit.review_runtime import valid_runtime

from .rates import MODEL, rates

SCHEMA = "ocr.gitlab-telemetry/v1"
type PriceSets = dict[str, dict[str, Any]]
_PRICE_CAPTURE_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:[.,][0-9]{1,6}0*)?(?:Z|[+-](?:[01][0-9]|2[0-3])(?::?[0-5][0-9])?)"
)


class TelemetryError(ValueError):
    """An operator-facing diagnostic with no upstream response or matched text."""


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise TelemetryError("Duplicate fields in telemetry snapshot.")
    return fields


def _invalid_number(_value: str) -> None:
    raise TelemetryError("Invalid number in telemetry snapshot.")


def _id(row: object, field: str) -> int:
    value = row.get(field) if isinstance(row, dict) else None
    if type(value) is not int or not 0 < value < 2**63:
        raise TelemetryError("Invalid telemetry snapshot identity.")
    return value


def _scope(scope: dict[str, Any], value: dict[str, Any]) -> None:
    from .collection.facts import instant
    from .collection.scope import BOT
    from .links import INSTANCE_PATH, web_location

    jobs = scope.get("job_names")
    bot, host, prefix = (scope.get(key) for key in ("bot", "host", "base_path"))
    if not (
        isinstance(bot, str)
        and BOT.fullmatch(bot)
        and isinstance(host, str)
        and isinstance(prefix, str)
        and INSTANCE_PATH.fullmatch(prefix)
        and web_location(f"https://{host}{prefix}/") == (host, f"{prefix}/")
        and scope.get("discovery") in ("explicit", "bot_contributions")
        and instant(scope.get("updated_at")) is not None
        and type(value.get("rolling_end")) is bool
        and type(value.get("costs_enabled")) is bool
        and isinstance(jobs, list)
        and 0 < len(jobs) <= 64
        and all(
            isinstance(job, str)
            and 0 < len(job) <= 128
            and all(ord(c) >= 32 and ord(c) != 127 for c in job)
            for job in jobs
        )
        and jobs == sorted(set(jobs))
    ):
        raise TelemetryError("Invalid saved telemetry scope.")
    _id(scope, "bot_id")


def _price_instant(value: str) -> datetime | None:
    """Require a standard offset and an instant representable at microsecond precision."""
    from .collection.facts import instant

    parsed = instant(value)
    return parsed if parsed is not None and _PRICE_CAPTURE_TIME.fullmatch(value) else None


def price_observations(value: dict[str, Any]) -> tuple[PriceSets, dict[str, str | None]]:
    """Keep complete rate sets and the validated capture time of each set."""
    saved_prices, saved_dates = value.get("prices"), value.get("prices_at_by_model")
    legacy = value.get("prices_at") if "prices_at_by_model" not in value else None
    kept: PriceSets = {}
    dates: dict[str, str | None] = {}
    if isinstance(saved_prices, dict):
        for model, pricing in saved_prices.items():
            if (
                not isinstance(model, str)
                or not MODEL.fullmatch(model)
                or (validated := rates(pricing)) is None
            ):
                continue
            kept[model] = {key: pricing[key] for key in validated}
            captured = saved_dates.get(model) if isinstance(saved_dates, dict) else legacy
            dates[model] = (
                captured if isinstance(captured, str) and _price_instant(captured) else None
            )
    return kept, dates


def price_capture_summary(dates: Collection[str | None]) -> tuple[str | None, str]:
    """Compare UTC instants while retaining the original timestamp spelling on disk."""
    if not dates:
        return None, "unavailable"
    instants = {_price_instant(captured) if captured is not None else None for captured in dates}
    if None in instants:
        return None, "mixed_and_unknown" if len(instants) > 2 else "unknown"
    if len(instants) > 1:
        return None, "mixed"
    return next(iter(dates)), "common"


def read_document(raw: bytes) -> dict[str, Any]:
    from ocr_toolkit.review_model import model_slug

    from .assumptions import read_assumption
    from .collection.facts import instant
    from .collection.timings import valid_trace

    value = json.loads(raw, object_pairs_hook=unique_fields, parse_constant=_invalid_number)
    if not isinstance(value, dict) or value.get("schema") != SCHEMA:
        raise TelemetryError("Unsupported telemetry snapshot. Collect a fresh snapshot.")
    scope, projects, records = (value.get(field) for field in ("scope", "projects", "records"))
    if (
        not isinstance(scope, dict)
        or not isinstance(projects, list)
        or len(projects) > 100
        or not isinstance(records, list)
        or len(records) > 10_000
    ):
        raise TelemetryError("Incomplete or oversized telemetry snapshot.")
    _scope(scope, value)
    if ("quiet_after" in scope or "quiet_kept" in scope) and not (
        type(scope.get("quiet_after")) is int
        and 1 <= scope["quiet_after"] <= 10_000
        and type(scope.get("quiet_kept")) is int
        and 0 <= scope["quiet_kept"] <= len(records)
    ):
        raise TelemetryError("Invalid saved quiet refresh counts.")
    if "assumed_model" in value and (
        value["costs_enabled"] is not True or read_assumption(value["assumed_model"]) is None
    ):
        raise TelemetryError("Invalid saved operator model assumption.")
    try:
        start, end = date.fromisoformat(scope["start"]), date.fromisoformat(scope["end"])
    except (TypeError, KeyError, ValueError):
        raise TelemetryError("Invalid snapshot period.") from None
    if not 0 <= (end - start).days < 10_000:
        raise TelemetryError("Invalid snapshot period.")
    project_ids = {_id(row, "id") for row in projects}
    for project in projects:
        model, observed = project.get("cost_model"), project.get("cost_model_observed_at")
        if model is None and observed is None:
            continue
        if not model_slug(model) or instant(observed) is None:
            raise TelemetryError("Invalid project cost model observation.")
    mr_ids = {(_id(row, "project_id"), _id(row, "iid")) for row in records}
    if (
        len(project_ids) != len(projects)
        or len(mr_ids) != len(records)
        or any(pid not in project_ids for pid, _iid in mr_ids)
    ):
        raise TelemetryError("Telemetry snapshot identities are inconsistent.")
    for row in records:
        for field in ("runs", "reviews", "checkpoints", "discussions", "revisions"):
            if not isinstance(row.get(field), list) or any(
                not isinstance(item, dict) for item in row[field]
            ):
                raise TelemetryError("Invalid telemetry observation list.")
        for field in ("process", "completeness", "correlation", "reactions"):
            if not isinstance(row.get(field), dict):
                raise TelemetryError("Invalid telemetry observation.")
        if not all(map(valid_trace, row["runs"])):
            raise TelemetryError("Invalid saved job trace observations.")
        _validate_note_history(row)
    if {"prices", "prices_at", "prices_at_by_model"} & value.keys():
        kept, dates = price_observations(value)
        value.update(prices=kept or None, prices_at=price_capture_summary(dates.values())[0])
        if "prices_at_by_model" in value:
            value["prices_at_by_model"] = dates
    return value


def _validate_note_history(record: dict[str, Any]) -> None:
    """Reject ambiguous identities and unapproved fields before offline use or refresh."""
    from ocr_toolkit.reporting.metadata import OCR_FINDING_CATEGORIES, OCR_FINDING_SEVERITIES

    from .collection.discussions import MAX_NOTES
    from .collection.facts import instant
    from .publications.analysis import ANALYSIS_OUTCOMES, ANALYSIS_REASONS

    def choice(value: Any, choices: Container[str]) -> bool:
        return value is None or (isinstance(value, str) and value in choices)

    def number(value: Any) -> bool:
        return value is None or (type(value) is int and 0 <= value < 2**63)

    if len(record["reviews"]) > MAX_NOTES:
        raise TelemetryError("Invalid telemetry note list.")
    seen: set[int] = set()
    for review in record["reviews"]:
        if "review_runtime" in review and not valid_runtime(review["review_runtime"]):
            raise TelemetryError("Invalid saved review runtime observation.")
        # Legacy v1 demo data can still be displayed offline. Refresh
        # requires stable identities before starting a collection.
        if "source_note_id" not in review:
            continue
        identity = _id(review, "source_note_id")
        if identity in seen:
            raise TelemetryError("Duplicate telemetry note.")
        seen.add(identity)
    for field in ("findings", "analyses"):
        notes = record.get(field, [])
        if not isinstance(notes, list) or len(notes) > MAX_NOTES:
            raise TelemetryError("Invalid telemetry note list.")
        for note in notes:
            identity = _id(note, "note_id")
            if identity in seen:
                raise TelemetryError("Duplicate telemetry note.")
            seen.add(identity)
            created = note.get("created_at")
            if "created_at" not in note or (created is not None and instant(created) is None):
                raise TelemetryError("Invalid note timestamp.")
            if field == "findings":
                valid = (
                    note.keys() - {"both", "proposals_known"}
                    == {
                        "note_id",
                        "created_at",
                        "category",
                        "severity",
                        "author_reply",
                        "resolved",
                        "repeated",
                        "positive",
                        "negative",
                        "proposals",
                        "applied",
                    }
                    and choice(note["category"], OCR_FINDING_CATEGORIES)
                    and choice(note["severity"], OCR_FINDING_SEVERITIES)
                    and all(
                        type(note[k]) is bool or note[k] is None
                        for k in ("resolved", "author_reply", "repeated")
                    )
                    and all(
                        number(note[k]) for k in ("positive", "negative", "proposals", "applied")
                    )
                    and (
                        note["applied"] is None
                        or (note["proposals"] is not None and note["applied"] <= note["proposals"])
                    )
                )
                if valid and "both" in note:
                    both, positive, negative = note["both"], note["positive"], note["negative"]
                    valid = (
                        type(both) is int
                        and positive is not None
                        and negative is not None
                        and 0 <= both <= min(positive, negative)
                    )
                if valid and "proposals_known" in note:
                    known = note["proposals_known"]
                    valid = (
                        type(known) is int
                        and note["proposals"] is not None
                        and 0 <= known < note["proposals"]
                        and (
                            note["applied"] is None
                            if known == 0
                            else note["applied"] is not None and note["applied"] <= known
                        )
                    )
            else:
                updated = note.get("updated_at")
                first, last = instant(created), instant(updated)
                valid = (
                    note.keys() - {"updated_at"}
                    == {"note_id", "created_at", "outcome", "reason", "tokens"}
                    and isinstance(note["outcome"], str)
                    and note["outcome"] in ANALYSIS_OUTCOMES
                    and choice(note["reason"], ANALYSIS_REASONS)
                    and number(note["tokens"])
                    and (updated is None or (last is not None and (first is None or last >= first)))
                )
            if not valid:
                raise TelemetryError("Invalid telemetry note observation.")
