"""Immutable ordinary-diff coverage receipts and approval policy."""

from __future__ import annotations

from dataclasses import replace

import pytest

from ocr_toolkit.posting.approval import evaluate_approval_policy
from ocr_toolkit.posting.settings import BooleanSetting
from ocr_toolkit.result_contract import EXCLUSION_REASONS
from ocr_toolkit.review_coverage import ReviewCoverageError, parse_review_coverage
from ocr_toolkit.review_receipt import (
    automatic_approval_metadata_reason,
    toolkit_receipt_is_valid,
)
from tests.test_posting_approval import publishable_receipt_current
from tests.test_review_receipt_v11 import _clean_outcome
from tests.test_review_receipt_v13 import _receipt_v13


def _coverage(*, excluded: int = 0) -> dict[str, object]:
    """Build one closed path-free v15 selection summary."""

    reasons = dict.fromkeys(sorted(EXCLUSION_REASONS), 0)
    reasons["default_path"] = excluded
    return {
        "schema_version": "ocr.review-coverage/v1",
        "state": "partial" if excluded else "complete",
        "changed": 2,
        "selected": 2 - excluded,
        "excluded": excluded,
        "exclusion_reasons": reasons,
        "selection_sha256": "a" * 64,
    }


def test_review_coverage_requires_exact_partition_and_reason_counts() -> None:
    assert parse_review_coverage(_coverage(excluded=1)).state == "partial"
    malformed = _coverage(excluded=1)
    malformed["selected"] = 2
    with pytest.raises(ReviewCoverageError, match="inconsistent"):
        parse_review_coverage(malformed)


@pytest.mark.parametrize("state", [[], {}, None])
def test_review_coverage_rejects_non_string_states(state: object) -> None:
    malformed = _coverage()
    malformed["state"] = state
    with pytest.raises(ReviewCoverageError, match="invalid values"):
        parse_review_coverage(malformed)


def test_legacy_coverage_preserves_signed_counts() -> None:
    current = _coverage(excluded=1)
    legacy = parse_review_coverage(current).payload()
    assert "unchanged" in current["exclusion_reasons"]
    assert "unchanged" not in legacy["exclusion_reasons"]
    assert parse_review_coverage(legacy).payload() == legacy
    del legacy["exclusion_reasons"]["binary"]
    with pytest.raises(ReviewCoverageError, match="inconsistent"):
        parse_review_coverage(legacy)


@pytest.mark.parametrize("reason", ["default_path", "unchanged"])
def test_v15_receipt_blocks_excluded_changed_paths(reason) -> None:
    receipt = _receipt_v13()
    coverage = _coverage(excluded=1)
    coverage["exclusion_reasons"].update(default_path=0)
    coverage["exclusion_reasons"][reason] = 1
    receipt.update(schema_version=15, review_coverage=coverage)
    assert toolkit_receipt_is_valid(receipt)
    assert (
        automatic_approval_metadata_reason(receipt)
        == "one or more immutable changed paths were excluded from review"
    )
    assert not evaluate_approval_policy(
        BooleanSetting(True), _clean_outcome(), [], [], 0, receipt
    ).eligible


def test_only_current_complete_partition_preserves_clean_approval() -> None:
    receipt = _receipt_v13()
    receipt.update(schema_version=15, review_coverage=_coverage())
    assert toolkit_receipt_is_valid(receipt)
    assert automatic_approval_metadata_reason(receipt) == ""
    historical = evaluate_approval_policy(
        BooleanSetting(True), _clean_outcome(), [], [], 0, receipt
    )
    assert not historical.eligible
    assert historical.result.reason == "a current ordinary review receipt is required"
    receipt = publishable_receipt_current()
    assert evaluate_approval_policy(
        BooleanSetting(True), _clean_outcome(), [], [], 0, receipt
    ).eligible
    excluded_outcome = replace(_clean_outcome(), excluded_count=1)
    assert not evaluate_approval_policy(
        BooleanSetting(True), excluded_outcome, [], [], 0, receipt
    ).eligible
