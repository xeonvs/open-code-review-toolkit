"""Closed path-free coverage for an immutable ordinary review diff."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Literal

from ocr_toolkit.evidence.gitlink_projection import (
    GitlinkProjection,
    ReviewSelection,
    review_selection_digest,
)
from ocr_toolkit.result_contract import EXCLUSION_REASONS, MAX_COVERAGE_RECORDS

REVIEW_COVERAGE_SCHEMA = "ocr.review-coverage/v1"
ReviewCoverageState = Literal["complete", "partial"]


class ReviewCoverageError(ValueError):
    """Reject an unsupported or inconsistent immutable-diff coverage claim."""


@dataclass(frozen=True, slots=True)
class ReviewCoverage:
    """Path-free immutable-diff counts and a digest of every selection decision."""

    schema_version: str
    state: ReviewCoverageState
    changed: int
    selected: int
    excluded: int
    exclusion_reasons: dict[str, int]
    selection_sha256: str

    def payload(self) -> dict[str, object]:
        return asdict(self)


def parse_review_coverage(value: Any) -> ReviewCoverage:
    """Parse one exact current ordinary-review coverage receipt."""

    if not isinstance(value, dict) or set(value) != set(ReviewCoverage.__dataclass_fields__):
        raise ReviewCoverageError("review coverage has an unsupported shape")
    if (
        value.get("schema_version") != REVIEW_COVERAGE_SCHEMA
        or value.get("state") not in ("complete", "partial")
        or any(
            type(value.get(field)) is not int or not 0 <= value[field] <= MAX_COVERAGE_RECORDS
            for field in ("changed", "selected", "excluded")
        )
        or not isinstance(value.get("selection_sha256"), str)
        or len(value["selection_sha256"]) != 64
        or any(character not in "0123456789abcdef" for character in value["selection_sha256"])
    ):
        raise ReviewCoverageError("review coverage has invalid values")
    reasons = value.get("exclusion_reasons")
    if (
        not isinstance(reasons, dict)
        or reasons.keys() | {"unchanged"} != EXCLUSION_REASONS
        or any(
            type(count) is not int or not 0 <= count <= MAX_COVERAGE_RECORDS
            for count in reasons.values()
        )
        or value["changed"] != value["selected"] + value["excluded"]
        or value["excluded"] != sum(reasons.values())
        or (value["state"] == "complete") != (value["excluded"] == 0)
    ):
        raise ReviewCoverageError("review coverage counts are inconsistent")
    # Keep the original v1 wire shape when the optional counter is zero.
    # Normalize a copy only, never modify the signed input.
    if reasons.get("unchanged") == 0:
        reasons = reasons.copy()
        del reasons["unchanged"]
        value = {**value, "exclusion_reasons": reasons}
    return ReviewCoverage(**value)


def coverage_from_selection(
    projection: GitlinkProjection, selection: ReviewSelection
) -> ReviewCoverage:
    """Construct coverage only from a qualified immutable full-diff partition."""

    reason_counts = Counter(exclusion.reason for exclusion in selection.excluded)
    value = {
        "schema_version": REVIEW_COVERAGE_SCHEMA,
        "state": "partial" if selection.excluded else "complete",
        "changed": len(projection.ordinary_diff),
        "selected": len(selection.selected),
        "excluded": len(selection.excluded),
        "exclusion_reasons": {
            reason: reason_counts.get(reason, 0) for reason in sorted(EXCLUSION_REASONS)
        },
        "selection_sha256": review_selection_digest(projection, selection),
    }
    return parse_review_coverage(value)
