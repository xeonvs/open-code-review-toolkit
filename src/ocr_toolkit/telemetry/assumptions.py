"""An operator's private, optionally dated model assumption for telemetry pricing."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from ocr_toolkit.review_model import admitted_model


@dataclass(frozen=True, slots=True)
class ModelAssumption:
    model: str
    since: date | None
    until: date | None

    def applies(self, review: dict[str, Any]) -> bool:
        from .collection.facts import instant

        if self.since is None and self.until is None:
            return True
        published = instant(review.get("created_at"))
        if published is None:
            return False
        day = published.date()
        return (self.since is None or day >= self.since) and (
            self.until is None or day <= self.until
        )

    def document(self) -> dict[str, str | None]:
        return {
            "model": self.model,
            "since": self.since.isoformat() if self.since else None,
            "until": self.until.isoformat() if self.until else None,
        }


def read_assumption(value: object) -> ModelAssumption | None:
    if not isinstance(value, dict) or set(value) != {"model", "since", "until"}:
        return None
    model = admitted_model(value["model"])
    if model is None:
        return None
    try:
        since, until = (
            date.fromisoformat(value[key]) if value[key] is not None else None
            for key in ("since", "until")
        )
    except (TypeError, ValueError):
        return None
    result = ModelAssumption(model, since, until)
    if (since and until and since > until) or result.document() != value:
        return None
    return result
