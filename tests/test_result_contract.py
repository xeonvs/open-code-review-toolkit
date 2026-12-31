"""Contracts for legacy and versioned OCR result outcomes."""

from __future__ import annotations

from typing import Any

import pytest

from ocr_toolkit.result_contract import OcrResultContractError, parse_result_outcome


@pytest.mark.parametrize(
    "mutation",
    [
        lambda result: result.update(status=None),
        lambda result: result.update(status=""),
        lambda result: result.update(summary=[]),
        lambda result: result.update(summary={"budget_exceeded": 1}),
        lambda result: result.update(manifest=[]),
        lambda result: result["manifest"].update(schema_version="future"),
        lambda result: result["manifest"].update(operation="summary"),
        lambda result: result["manifest"].update(coverage=[]),
        lambda result: result["manifest"]["coverage"].update(selected=None),
        lambda result: result["manifest"]["coverage"].update(selected=[{}] * 10_001),
        lambda result: result["manifest"]["coverage"].update(selected=[None]),
        lambda result: result["manifest"]["coverage"].update(selected=[{"item_id": ""}]),
        lambda result: result["manifest"]["coverage"].update(selected=[{"item_id": "a b"}]),
        lambda result: result["manifest"]["coverage"].update(selected=[{"item_id": "a" * 257}]),
        lambda result: result["manifest"]["coverage"]["selected"].append({"item_id": "a"}),
        lambda result: result["manifest"]["coverage"].update(completed=[]),
        lambda result: result["manifest"].update(run_failure="unknown"),
    ],
)
def test_malformed_native_boundary_fields_raise_closed_contract_errors(mutation: Any) -> None:
    """Exercise hostile types, record budgets, identities and exact partitions."""

    result = manifest_result("complete", selected=["a"], completed=["a"])
    mutation(result)
    with pytest.raises(OcrResultContractError):
        parse_result_outcome(result)


@pytest.mark.parametrize("reason", (None, "", "   ", "x" * 2001))
def test_waived_items_require_a_bounded_nonempty_reason(reason: object) -> None:
    result = manifest_result("complete", selected=["a"], waived=["a"])
    result["manifest"]["coverage"]["waived"][0]["reason"] = reason
    with pytest.raises(OcrResultContractError, match="reason"):
        parse_result_outcome(result)


def test_terminal_state_must_match_derived_coverage_even_when_outer_status_agrees() -> None:
    result = manifest_result("partial", selected=["a"], completed=["a"])
    with pytest.raises(OcrResultContractError, match="disagrees with coverage"):
        parse_result_outcome(result)


@pytest.mark.parametrize(
    "payload",
    (
        {"status": "unknown"},
        {"status": "budget_exceeded"},
        {"status": "success", "summary": {"budget_exceeded": True}},
    ),
)
def test_legacy_status_and_budget_contracts_cannot_be_truthy_guesses(payload) -> None:
    with pytest.raises(OcrResultContractError):
        parse_result_outcome(payload)


def test_legacy_default_has_no_manifest_coverage_claim() -> None:
    outcome = parse_result_outcome({"summary": None})
    assert outcome.status == "success" and outcome.coverage_summary == ""


def manifest_result(
    status: str,
    *,
    selected: list[str],
    completed: list[str] | None = None,
    reused: list[str] | None = None,
    failed: list[tuple[str, str]] | None = None,
    waived: list[str] | None = None,
    run_failure: str = "",
    budget_exceeded: bool = False,
) -> dict[str, Any]:
    """Build a compact synthetic v1 result fixture."""

    completed = completed or []
    reused = reused or []
    failed = failed or []
    waived = waived or []
    manifest: dict[str, Any] = {
        "schema_version": "ocr.run-manifest/v1",
        "run_id": "synthetic-run",
        "operation": "review",
        "terminal_state": status,
        "coverage": {
            "selected": [{"item_id": item} for item in selected],
            "completed": [{"item_id": item} for item in completed],
            "reused": [{"item_id": item} for item in reused],
            "excluded": [],
            "failed": [
                {"item_id": item, "classification": classification}
                for item, classification in failed
            ],
            "waived": [{"item_id": item, "reason": "accepted risk"} for item in waived],
        },
    }
    if run_failure:
        manifest["run_failure"] = {"classification": run_failure}
    return {
        "status": status,
        "summary": {"budget_exceeded": budget_exceeded},
        "manifest": manifest,
    }


@pytest.mark.parametrize(
    ("status", "expected_kind"),
    [
        ("success", "clean"),
        ("completed_with_warnings", "warning"),
        ("completed_with_errors", "partial"),
        ("skipped", "skipped"),
    ],
)
def test_legacy_statuses_remain_supported(status: str, expected_kind: str) -> None:
    """Preserve the pre-manifest result vocabulary during migration."""

    outcome = parse_result_outcome({"status": status})

    assert outcome.kind == expected_kind
    assert not outcome.manifest_present


def test_manifest_complete_exposes_bounded_coverage_summary() -> None:
    """Normalize a fully covered manifest without exposing item paths or reasons."""

    outcome = parse_result_outcome(
        manifest_result(
            "complete",
            selected=["a", "b", "c"],
            completed=["a"],
            reused=["b"],
            waived=["c"],
        )
    )

    assert outcome.kind == "clean"
    assert outcome.manifest_present
    assert outcome.coverage_summary == (
        "Coverage: selected 3; completed 1; reused 1; failed 0; waived 1."
    )


@pytest.mark.parametrize("reason", ["default_path", "unchanged"])
def test_manifest_exclusions_are_disjoint_and_visible(reason: str) -> None:
    result = manifest_result("complete", selected=["a"], completed=["a"])
    result["manifest"]["coverage"]["selected"][0]["path"] = "selected.py"
    result["manifest"]["coverage"]["excluded"] = [
        {"item_id": "b", "path": "hidden.py", "exclude_reason": reason}
    ]
    outcome = parse_result_outcome(result)
    assert outcome.excluded_count == 1
    assert outcome.coverage_summary.endswith("waived 0; excluded 1.")

    result["manifest"]["coverage"]["excluded"][0]["item_id"] = "a"
    with pytest.raises(OcrResultContractError, match="overlap"):
        parse_result_outcome(result)


@pytest.mark.parametrize("old_path", ["src/old.py", None, [], "", "src/new.py"])
def test_manifest_excluded_rename_allows_only_a_distinct_bounded_old_path(old_path: object) -> None:
    result = manifest_result("complete", selected=["a"], completed=["a"])
    result["manifest"]["coverage"]["excluded"] = [
        {
            "item_id": "b",
            "path": "src/new.py",
            "old_path": old_path,
            "exclude_reason": "user_exclude",
        }
    ]
    if old_path == "src/old.py":
        assert parse_result_outcome(result).excluded_count == 1
    else:
        with pytest.raises(OcrResultContractError, match=r"coverage\.excluded\[0\]"):
            parse_result_outcome(result)


def test_manifest_partial_and_budget_failure_are_supported() -> None:
    """Publish completed findings while clearly identifying incomplete coverage."""

    outcome = parse_result_outcome(
        manifest_result(
            "partial",
            selected=["a", "b"],
            completed=["a"],
            failed=[("b", "budget")],
            budget_exceeded=True,
        )
    )

    assert outcome.kind == "partial"
    assert outcome.budget_exceeded
    assert outcome.failed_count == 1


def test_manifest_run_failure_forces_failed_outcome() -> None:
    """A run-level stop remains failed even when some items completed."""

    outcome = parse_result_outcome(
        manifest_result(
            "failed",
            selected=["a", "b"],
            completed=["a"],
            failed=[("b", "unknown")],
            run_failure="internal",
        )
    )

    assert outcome.kind == "failed"
    assert not outcome.requires_evidence_mcp


@pytest.mark.parametrize(
    "reason",
    [
        "LLM request timed out; configure OCR_LLM_TIMEOUT or provider timeout_sec",
        "file review exhausted its task deadline (--timeout)",
    ],
)
@pytest.mark.parametrize("status", ["partial", "failed"])
def test_timeout_diagnostics_preserve_structured_outcome(reason: str, status: str) -> None:
    """OCR timeout prose cannot turn incomplete coverage into clean or budgeted work."""

    result = manifest_result(
        status,
        selected=["a", "b"],
        completed=["a"] if status == "partial" else [],
        failed=[("b", "timeout")] if status == "partial" else [("a", "timeout"), ("b", "timeout")],
    )
    for item in result["manifest"]["coverage"]["failed"]:
        item["reason"] = reason

    outcome = parse_result_outcome(result)

    assert outcome.kind == status
    assert not outcome.budget_exceeded
    assert all(item.classification == "timeout" for item in outcome.failed_items)
    assert all(item.reason == reason for item in outcome.failed_items)
    assert reason not in outcome.coverage_summary


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda result: result["manifest"].update({"terminal_state": "complete"}),
            "terminal_state",
        ),
        (
            lambda result: result["manifest"]["coverage"]["failed"].append(
                {"item_id": "a", "classification": "provider"}
            ),
            "not disjoint",
        ),
        (
            lambda result: result["manifest"]["coverage"]["failed"][0].update(
                {"classification": "surprise"}
            ),
            "classification",
        ),
    ],
)
def test_manifest_contradictions_fail_closed(mutate: Any, message: str) -> None:
    """Reject status, partition, and enum variants that could hide lost coverage."""

    result = manifest_result(
        "partial",
        selected=["a", "b"],
        completed=["a"],
        failed=[("b", "provider")],
    )
    mutate(result)

    with pytest.raises(OcrResultContractError, match=message):
        parse_result_outcome(result)


def test_new_terminal_status_requires_supported_manifest() -> None:
    """Never infer new status semantics when the versioned evidence is absent."""

    with pytest.raises(OcrResultContractError, match="requires a supported manifest"):
        parse_result_outcome({"status": "partial"})


def test_budget_flag_requires_matching_manifest_failure() -> None:
    """Reject an aggregate budget claim without machine-readable attribution."""

    result = manifest_result(
        "partial",
        selected=["a", "b"],
        completed=["a"],
        failed=[("b", "provider")],
        budget_exceeded=True,
    )

    with pytest.raises(OcrResultContractError, match="no matching manifest budget failure"):
        parse_result_outcome(result)


def test_additive_retry_report_does_not_change_outcome_semantics() -> None:
    """Keep retry-report presentation outside the review-health contract."""

    result = manifest_result(
        "complete",
        selected=["a"],
        completed=["a"],
    )
    result["retry_report"] = {
        "schema_version": "ocr.llm-retry-report/v1",
        "total_requests": 2,
        "retried_requests": 1,
        "requests": [
            {
                "file_path": "private/example.py",
                "task_type": "main_task",
                "review_stage": "Core review",
                "outcome": "recovered",
            }
        ],
    }

    outcome = parse_result_outcome(result)

    assert outcome.kind == "clean"
    assert outcome.manifest_present
    assert outcome.selected_count == 1
    assert outcome.completed_count == 1
