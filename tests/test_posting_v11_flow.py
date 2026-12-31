"""Current publication/approval and frozen pre-execution GitLab identity boundaries."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from ocr_toolkit.ocr_result import (
    TOOLKIT_RESULT_SCHEMA_VERSION,
    OcrResultMalformed,
    load_ocr_result,
)
from ocr_toolkit.posting import formatting, freshness, gitlab, gitlab_approval, markers, workflow
from ocr_toolkit.posting.approval import (
    ApprovalEligibility,
    ApprovalResult,
    ApprovalStatus,
    evaluate_approval_policy,
)
from ocr_toolkit.posting.settings import BooleanSetting
from ocr_toolkit.posting.snapshot import BotCommentRefs
from ocr_toolkit.posting.transaction import PostingTransaction
from ocr_toolkit.pre_execution import (
    EVIDENCE_PREFLIGHT_STAGE,
    GITLINK_PREVIEW_UNSUPPORTED,
    OCR_PREVIEW_STAGE,
    PROTECTED_POLICY_RULE_PATH_PENDING,
    STATUS_SCHEMA,
    PreExecutionStatus,
)
from ocr_toolkit.providers.gitlab import (
    GitLabMergeRequestLifecycle,
    GitLabMergeRequestTerminal,
    GitLabProviderError,
)
from ocr_toolkit.result_contract import ReviewOutcome
from ocr_toolkit.review_coverage import parse_review_coverage
from ocr_toolkit.review_receipt import ReceiptReviewIdentity, validated_review_identity
from tests.support import gitlab_config, native_range_input, review_receipt_v8
from tests.test_posting_approval import historical_receipt_v15, publishable_receipt_current
from tests.test_review_receipt_v11 import _receipt_v11
from tests.test_review_receipt_v13 import CURRENT_RANGE, _receipt_v13


@pytest.fixture(autouse=True)
def isolate_git_coverage(monkeypatch: pytest.MonkeyPatch):
    """Isolate publication and provider sequencing from verification of synthetic SHAs."""

    verifier = workflow.verified_review_coverage
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_args: None)
    return verifier


def _identity(*, unprotected: bool = False) -> ReceiptReviewIdentity:
    receipt = publishable_receipt_current(
        target_protection="unprotected" if unprotected else "protected"
    )
    identity = validated_review_identity(receipt)
    assert identity is not None
    return identity


def _outcome(kind: str) -> ReviewOutcome:
    return ReviewOutcome(
        status="failed" if kind == "failed" else "partial" if kind == "partial" else "complete",
        kind=kind,  # type: ignore[arg-type]
        budget_exceeded=False,
        manifest_present=True,
        selected_count=1,
        completed_count=0 if kind == "failed" else 1,
        failed_count=1 if kind in {"partial", "failed"} else 0,
    )


def _result(kind: str, *, comments: bool = False) -> dict[str, Any]:
    terminal = "failed" if kind == "failed" else "partial" if kind == "partial" else "complete"
    selected = [{"item_id": "first"}]
    if kind == "partial":
        selected.append({"item_id": "second"})
    return {
        "status": terminal,
        "comments": (
            [{"path": "module.py", "line": 1, "content": "Review this line."}] if comments else []
        ),
        "warnings": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": terminal,
            "input": native_range_input(CURRENT_RANGE.base, CURRENT_RANGE.head),
            "coverage": {
                "selected": selected,
                "completed": selected[:1] if kind != "failed" else [],
                "reused": [],
                "failed": [{**selected[-1], "classification": "provider"}]
                if kind in ("failed", "partial")
                else [],
                "waived": [],
            },
        },
        "_ocr_toolkit": publishable_receipt_current(selected=len(selected)),
    }


def _pre_execution_status(reason: str) -> PreExecutionStatus:
    review = _receipt_v11()["review"]
    assert isinstance(review, dict)
    return PreExecutionStatus(
        schema_version=STATUS_SCHEMA,
        reason=reason,
        diff_base_sha=review["diff_base_sha"],
        source_sha=review["source_sha"],
        policy_sha=review["policy_sha"],
        stage=(
            OCR_PREVIEW_STAGE if reason == GITLINK_PREVIEW_UNSUPPORTED else EVIDENCE_PREFLIGHT_STAGE
        ),
        review=review,
    )


@pytest.mark.parametrize(
    ("kind", "has_comments"),
    (("clean", False), ("clean", True), ("partial", False), ("failed", False)),
)
@pytest.mark.parametrize("drift", ("target_changed", "policy_changed", "diff_changed"))
def test_stale_result_never_reaches_normal_or_failure_write(
    kind: str, has_comments: bool, drift: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same-H target, policy, or diff drift preserves the previous review."""

    calls: list[str] = []
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _result: _outcome(kind))
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: (_ for _ in ()).throw(freshness.ReviewFreshnessStale(drift)),
    )
    monkeypatch.setattr(
        workflow, "collect_previous_bot_comment_refs", lambda _config: BotCommentRefs()
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args, **_kwargs: calls.append("note"),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_discussion",
        lambda *_args, **_kwargs: calls.append("discussion"),
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: calls.append("cleanup"),
    )

    assert workflow.post_results(gitlab_config(), _result(kind, comments=has_comments)) == 1
    assert calls == []


def test_invalid_schema_with_valid_current_receipt_is_job_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A valid receipt cannot authorize notes for a malformed result body."""

    result = _result("clean")
    result["comments"] = "invalid"
    monkeypatch.setattr(
        workflow, "post_review_note_bounded", lambda *_a, **_k: pytest.fail("write")
    )
    monkeypatch.setattr(
        workflow, "collect_previous_bot_comment_refs", lambda *_a: pytest.fail("read")
    )
    monkeypatch.setenv("OCR_STRICT_POSTING", "false")

    assert workflow.post_results(gitlab_config(), result) == 1


def test_other_job_result_cannot_be_published_after_shared_handoff_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A's post rejects B's valid same-revision receipt before any provider write."""

    result = _result("clean")
    result["_ocr_toolkit"]["review"]["ci_job_id"] = "22"
    monkeypatch.setenv("CI_JOB_ID", "11")
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "2")
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _result: _outcome("clean"))
    monkeypatch.setattr(
        workflow, "collect_previous_bot_comment_refs", lambda _config: BotCommentRefs()
    )
    monkeypatch.setattr(
        freshness,
        "acquire_review_snapshot",
        lambda *_args, **_kwargs: pytest.fail("provider contacted for another job's result"),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args, **_kwargs: pytest.fail("another job's result was published"),
    )

    assert workflow.post_results(gitlab_config(), result) == 1


def test_receiptless_direct_result_still_publishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the legacy direct valid-result entry point operational."""

    writes: list[str] = []
    for key in (
        "GITLAB_CI",
        "CI_PROJECT_ID",
        "CI_COMMIT_SHA",
        "CI_MERGE_REQUEST_EVENT_TYPE",
        "CI_MERGE_REQUEST_IID",
        "CI_MERGE_REQUEST_DIFF_BASE_SHA",
        "CI_MERGE_REQUEST_SOURCE_BRANCH_SHA",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda _config: BotCommentRefs(),
    )
    monkeypatch.setattr(
        workflow,
        "publication_lifecycle_or_exit",
        lambda *_args: (GitLabMergeRequestLifecycle("1", "2", "a" * 40, "opened"), None),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args, **_kwargs: writes.append("summary") or {"id": 1},
    )
    monkeypatch.setattr(
        workflow,
        "finalize_review_approval",
        lambda *_args, **_kwargs: writes.append("finalize") or 0,
    )

    assert workflow.post_results(gitlab_config(), {"comments": [], "warnings": []}) == 0
    assert writes == ["summary", "finalize"]


@pytest.mark.parametrize(
    "ci_marker", (None, "GITLAB_CI", "CI_MERGE_REQUEST_EVENT_TYPE", "CI_PIPELINE_ID")
)
def test_cli_receiptless_result_distinguishes_standalone_from_ci(
    ci_marker: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Target config alone permits direct posting; any CI marker requires v11."""

    result_path = tmp_path / "result.json"
    result_path.write_text(json.dumps({"comments": [], "warnings": []}), encoding="utf-8")
    for key in (
        "GITLAB_CI",
        "CI_COMMIT_SHA",
        "CI_MERGE_REQUEST_EVENT_TYPE",
        "CI_MERGE_REQUEST_DIFF_BASE_SHA",
        "CI_MERGE_REQUEST_SOURCE_BRANCH_SHA",
        "CI_PIPELINE_ID",
        "CI_JOB_ID",
        "CI_PIPELINE_SOURCE",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CI_SERVER_URL", "https://gitlab.example.com")
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "2")
    monkeypatch.setenv("GITLAB_API_TOKEN", "synthetic-token")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    monkeypatch.setenv("OCR_STRICT_POSTING", "false")
    if ci_marker is not None:
        monkeypatch.setenv(ci_marker, "" if ci_marker == "CI_MERGE_REQUEST_EVENT_TYPE" else "true")
    monkeypatch.setattr(gitlab, "fetch_posting_identity", lambda *_args, user_agent: (7, "ocr_bot"))
    writes: list[str] = []
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda _config: writes.append("snapshot") or BotCommentRefs(),
    )
    monkeypatch.setattr(
        workflow,
        "publication_lifecycle_or_exit",
        lambda *_args: (GitLabMergeRequestLifecycle("1", "2", "a" * 40, "opened"), None),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args, **_kwargs: writes.append("summary") or {"id": 1},
    )
    monkeypatch.setattr(
        workflow,
        "finalize_review_approval",
        lambda *_args, **_kwargs: writes.append("finalize") or 0,
    )

    actual = workflow.main([str(result_path), str(tmp_path / "stderr.log")])
    if ci_marker is None:
        assert actual == 0
        assert writes == ["snapshot", "summary", "finalize"]
    else:
        assert actual == 1
        assert writes == []


@pytest.mark.parametrize("event_type", ("detached", "merged_result", ""))
def test_receiptless_ci_result_cannot_post_with_same_source_head(
    event_type: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without v11, even a malformed CI job cannot prove B, target, or diff version."""

    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", event_type)
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "2")
    monkeypatch.setenv("CI_COMMIT_SHA", "a" * 40)
    monkeypatch.setenv("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA", "a" * 40)
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", "c" * 40)
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda *_args: pytest.fail("old state must not be read"),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args, **_kwargs: pytest.fail("no result note is authorized"),
    )
    monkeypatch.setattr(
        workflow,
        "publication_lifecycle_or_exit",
        lambda *_args: pytest.fail("H-only lifecycle check is insufficient"),
    )
    monkeypatch.setenv("OCR_STRICT_POSTING", "false")

    assert workflow.post_results(gitlab_config(), {"comments": [], "warnings": []}) == 1


@pytest.mark.parametrize("native_model", ("openai/gpt-5.4", "different-run-model", None))
def test_findings_use_exact_receipt_diff_tuple_and_protected_anchor(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    native_model: str | None,
) -> None:
    """Inline positions use the reviewed B/start/H, even when B differs from T."""

    receipt = publishable_receipt_current(target_protection="unprotected")
    identity = validated_review_identity(receipt)
    assert identity is not None
    observed_refs: list[dict[str, str]] = []
    notes: list[str] = []
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _result: _outcome("clean"))
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: freshness.ReviewFreshnessResult(identity.policy_sha, False),
    )
    monkeypatch.setattr(
        workflow, "collect_previous_bot_comment_refs", lambda _config: BotCommentRefs()
    )
    monkeypatch.setattr(
        workflow,
        "get_diff_refs",
        lambda _config: pytest.fail("must not choose a version by head SHA alone"),
    )

    def discussion(*_args: Any, **kwargs: Any) -> gitlab.GitLabWriteResult:
        observed_refs.append(kwargs["refs"])
        return gitlab.GitLabWriteResult("posted")

    def note(_config: Any, _title: str, body: str, _transaction: Any) -> dict[str, int]:
        notes.append(body)
        return {"id": len(notes)}

    monkeypatch.setattr(workflow, "post_review_discussion", discussion)
    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(workflow, "finalize_review_approval", lambda *_args, **_kwargs: 0)
    result = _result("clean", comments=True)
    result["_ocr_toolkit"] = receipt
    receipt["review_model"] = "openai/gpt-5.4"
    if native_model is not None:
        result["llm"] = {"model": native_model}
    # Reload a transferred result, including one with a substituted receipt model.
    path = tmp_path / "result.json"
    path.write_text(json.dumps(result))
    monkeypatch.setenv("OCR_LLM_MODEL", receipt["review_model"])

    assert workflow.post_results(gitlab_config(), load_ocr_result(path)) == 0
    assert observed_refs == [
        {
            "base_sha": identity.diff_base_sha,
            "start_sha": identity.diff_start_sha,
            "head_sha": identity.diff_head_sha,
        }
    ]
    assert identity.diff_base_sha != identity.target_sha
    assert len(notes) == 1
    model_lines = [line for line in notes[0].splitlines() if line.startswith("- Review model v1:")]
    assert model_lines == (
        ["- Review model v1: `openai/gpt-5.4`"] if native_model == receipt["review_model"] else []
    )
    assert "protected policy anchor" in notes[0]
    assert identity.policy_sha in notes[0]
    assert "comment-only" in notes[0]
    assert "limited, comment-only mode" not in notes[0]
    assert identity.policy_branch is not None
    assert identity.policy_branch not in notes[0]


@pytest.mark.parametrize(
    ("include_analysis", "colliding_analysis_keys"),
    [(False, False), (True, False), (True, True)],
)
def test_no_findings_summary_uses_protected_anchor(
    monkeypatch: pytest.MonkeyPatch,
    include_analysis: bool,
    colliding_analysis_keys: bool,
    tmp_path: Path,
) -> None:
    """Keep the clean summary and protected anchor when optional Analysis is ambiguous."""

    receipt = publishable_receipt_current(target_protection="unprotected")
    notes: list[str] = []
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _result: _outcome("clean"))
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: freshness.ReviewFreshnessResult("f" * 40, True),
    )
    monkeypatch.setattr(
        workflow, "collect_previous_bot_comment_refs", lambda _config: BotCommentRefs()
    )

    def note(_config: Any, _title: str, body: str, _transaction: Any) -> dict[str, int]:
        notes.append(body)
        return {"id": 1}

    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(workflow, "finalize_review_approval", lambda *_args, **_kwargs: 0)
    result = _result("clean")
    result["_ocr_toolkit"] = receipt

    from ocr_toolkit.review_analysis import publication_digest

    result["toolkit_analysis"] = {
        "status": "partial",
        "stop_reason": "max_rounds",
        "markdown": "The API key is required.",
    }
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-job-value")
    receipt["analysis_hmac_sha256"] = publication_digest(
        result["toolkit_analysis"], receipt["review"]
    )
    if colliding_analysis_keys:
        result["toolkit_analysis"]["usage"] = {"input_tokens": 1, "input\u200b_tokens": 2}
    path = tmp_path / "review.json"
    path.write_text(json.dumps(result))
    loaded = load_ocr_result(path)
    if colliding_analysis_keys:
        assert "toolkit_analysis" not in loaded
    assert workflow.post_results(gitlab_config(), loaded, include_analysis=include_analysis) == 0
    assert "The API key is required." not in notes[0]
    assert "round limit reached" not in notes[0]
    assert "Impact Analysis" not in notes[0]
    assert len(notes) == 1
    assert "protected policy anchor" in notes[0]
    assert receipt["review"]["policy_sha"] in notes[0]
    assert "f" * 40 not in notes[0]
    assert "limited, comment-only mode" not in notes[0]


def test_current_partial_posts_summary_without_replacing_old_findings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A current partial review can report coverage while keeping prior findings."""

    calls: list[str] = []
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _result: _outcome("partial"))
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: freshness.ReviewFreshnessResult("b" * 40, False),
    )
    monkeypatch.setattr(
        workflow, "collect_previous_bot_comment_refs", lambda _config: BotCommentRefs()
    )

    def note(*_args: Any) -> dict[str, int]:
        calls.append("summary")
        return {"id": 1}

    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)

    def preserve(_config: Any, _previous: Any, outcome: ReviewOutcome, **_kwargs: Any) -> None:
        calls.append(f"finalize-{outcome.kind}")

    monkeypatch.setattr(workflow, "finalize_previous_review_state", preserve)

    assert workflow.post_results(gitlab_config(), _result("partial")) == 0
    assert calls == ["summary", "finalize-partial"]


@pytest.mark.parametrize("reason", ("excluded", "reused", "waived"))
def test_unfiltered_partial_coverage_carries_forward_matching_findings(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest, reason: str
) -> None:
    result = _result("clean", comments=True)
    result["comments"][0]["severity"] = "low"
    coverage = result["manifest"]["coverage"]
    if reason == "excluded":
        result["message"] = "Review finished within the requested budget."
        coverage["excluded"] = [
            {"item_id": "unreviewed", "path": "asset.bin", "exclude_reason": "binary"}
        ]
        receipt = result["_ocr_toolkit"]["review_coverage"]
        receipt.update(state="partial", changed=2, excluded=1)
        receipt["exclusion_reasons"]["binary"] = 1
    elif reason == "reused":
        coverage["reused"] = coverage["completed"]
        coverage["completed"] = []
    else:
        waived = {"item_id": "unreviewed", "path": "waived.py"}
        coverage["selected"].append(waived)
        coverage["waived"] = [{**waived, "reason": "Synthetic waiver"}]
        result["_ocr_toolkit"]["review_coverage"].update(changed=2, selected=2)

    fingerprint = markers.comment_fingerprint(result["comments"][0])
    assert fingerprint is not None
    previous = BotCommentRefs(
        published_finding_counts={(fingerprint, "low"): 1},
        plain_note_ids=[91, 92],
        summary_plain_note_ids=[92],
        discussions_to_resolve=["previous-thread"],
    )
    summaries: list[str] = []
    deleted: list[int] = []
    monkeypatch.setenv("OCR_POST_MODE", "direct")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true")
    for setting in (workflow.post_mode, workflow.auto_approve):
        setting.cache_clear()
        request.addfinalizer(setting.cache_clear)
    current_coverage = parse_review_coverage(result["_ocr_toolkit"]["review_coverage"])
    monkeypatch.setattr(workflow, "verified_review_coverage", lambda *_args: current_coverage)
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_args: None)
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _config: previous)
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
    monkeypatch.setattr(
        workflow, "post_review_discussion", lambda *_args, **_kwargs: pytest.fail("duplicate")
    )
    monkeypatch.setattr(workflow, "execute_approval", lambda *_args: pytest.fail("approval"))
    monkeypatch.setattr(workflow, "resolve_discussion", lambda *_args: pytest.fail("resolution"))
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda _config, _title, body, _txn: summaries.append(body) or {"id": 100},
    )
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_plain_note",
        lambda _config, note_id: deleted.append(note_id) or True,
    )

    assert workflow.post_results(gitlab_config(), result) == 0
    assert deleted == [92] and len(summaries) == 1
    if reason == "excluded":
        assert "Review complete — no new findings published" in summaries[0]
        assert "1 binary file not reviewed" in summaries[0]
    else:
        assert "no new findings published from reviewed files" in summaries[0]
        assert ("1 file not reviewed" in summaries[0]) is (reason != "reused")
    assert "1 matching previous finding retained" in summaries[0]
    assert "Automatic approval: `not eligible`" in summaries[0]
    assert "Publication filtering signal" not in summaries[0]


@pytest.mark.parametrize(
    ("code", "kind", "receipt", "failure_class", "expect_post"),
    [
        (1, "partial", True, "provider", True),
        (1, "partial", True, "budget", False),
        (1, "partial", False, "provider", False),
        (1, "clean", True, "", False),
        (1, "failed", True, "provider", False),
        (2, "partial", True, "provider", False),
    ],
)
def test_nonzero_result_routes_only_admitted_operational_partial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    code: int,
    kind: str,
    receipt: bool,
    failure_class: str,
    expect_post: bool,
) -> None:
    result = _result(kind, comments=True)
    if not receipt:
        result.pop("_ocr_toolkit")
    if failure_class:
        result["manifest"]["coverage"]["failed"][0]["classification"] = failure_class
    path = tmp_path / "result.json"
    path.write_text(json.dumps(result))
    path.chmod(0o600)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", "detached")
    monkeypatch.setenv("CI_COMMIT_SHA", CURRENT_RANGE.head)
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", CURRENT_RANGE.base)
    calls: list[object] = []
    monkeypatch.setattr(workflow, "post_results", lambda _config, payload: calls.append(payload))
    assert workflow.post_ocr_failure(gitlab_config(), tmp_path / "stderr", code, path) == 1
    assert bool(calls) == expect_post


def test_current_failed_result_is_job_only_after_freshness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failed result status is bound to the live tuple and does not collect old notes."""

    calls: list[str] = []
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _result: _outcome("failed"))
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: calls.append("freshness"),
    )
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda _config: pytest.fail("failed result must not collect old review state"),
    )

    def failure_note(*_args: Any) -> dict[str, int]:
        calls.append("failure-note")
        return {"id": 1}

    monkeypatch.setattr(workflow, "post_review_note_bounded", failure_note)
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)

    assert workflow.post_results(gitlab_config(), _result("failed")) == 1
    assert calls == ["freshness"]


@pytest.mark.parametrize(
    "changes",
    (
        {"CI_MERGE_REQUEST_EVENT_TYPE": "merged_result"},
        {"CI_MERGE_REQUEST_EVENT_TYPE": "merge_train"},
        {"CI_COMMIT_SHA": "f" * 40},
        {"CI_MERGE_REQUEST_SOURCE_BRANCH_SHA": "f" * 40},
        {"CI_MERGE_REQUEST_DIFF_BASE_SHA": "f" * 40},
        {"CI_PROJECT_ID": "99"},
        {"CI_MERGE_REQUEST_IID": "99"},
    ),
)
def test_transferred_receipt_is_rejected_before_provider_read(
    changes: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid receipt cannot travel to another job, MR, CI diff, or pipeline kind."""

    identity = _identity()
    environment = {
        "CI_PROJECT_ID": "1",
        "CI_MERGE_REQUEST_IID": "2",
        "CI_MERGE_REQUEST_EVENT_TYPE": "detached",
        "CI_COMMIT_SHA": identity.source_sha,
        "CI_MERGE_REQUEST_SOURCE_BRANCH_SHA": "",
        "CI_MERGE_REQUEST_DIFF_BASE_SHA": identity.diff_base_sha,
    }
    for key, value in (environment | changes).items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(
        freshness,
        "acquire_review_snapshot",
        lambda *_args, **_kwargs: pytest.fail("CI mismatch must stop before provider read"),
    )

    assert workflow.publication_freshness_or_exit(gitlab_config(), identity) == 1


@pytest.mark.parametrize(
    "error",
    (
        GitLabProviderError("missing diff facts"),
        GitLabMergeRequestTerminal(GitLabMergeRequestLifecycle("1", "2", "a" * 40, "merged")),
    ),
)
def test_missing_provider_facts_or_terminal_mr_block_normal_write(
    error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unavailable provider identity and terminal MR preserve the old publication."""

    identity = _identity()
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "2")
    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", "detached")
    monkeypatch.setenv("CI_COMMIT_SHA", identity.source_sha)
    monkeypatch.setenv("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA", "")
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", identity.diff_base_sha or "")
    monkeypatch.setattr(
        freshness,
        "acquire_review_snapshot",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(error),
    )

    assert workflow.publication_freshness_or_exit(gitlab_config(), identity) == 1


def test_config_receipt_mismatch_stops_before_provider_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    identity = _identity()
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: pytest.fail("config mismatch must stop before provider read"),
    )
    wrong = replace(gitlab_config(), project_id="99")
    assert workflow.publication_freshness_or_exit(wrong, identity) == 1


@pytest.mark.parametrize("reason", ("target_changed", "diff_changed", "authority_changed"))
def test_approval_rechecks_staleness_after_sync_before_write(
    reason: freshness.FreshnessReason, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retarget, diff, or protection drift cannot create an approval."""

    calls: list[str] = []

    def synchronized(
        *_args: Any, **_kwargs: Any
    ) -> tuple[gitlab_approval.GitLabApprovalState, None]:
        calls.append("sync")
        return gitlab_approval.GitLabApprovalState(False, 41), None

    monkeypatch.setattr(gitlab_approval, "wait_for_synchronized_approval_state", synchronized)
    monkeypatch.setattr(
        gitlab,
        "approve_merge_request",
        lambda *_args: calls.append("approve"),
    )

    def stale() -> None:
        calls.append("freshness")
        raise freshness.ReviewFreshnessStale(reason)

    result = gitlab_approval.execute_approval(
        gitlab_config(),
        ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
        "a" * 40,
        41,
        review_identity=_identity(),
        freshness_check=stale,
    )

    assert calls == ["sync", "freshness"]
    assert result.result.status is ApprovalStatus.SKIPPED
    assert result.preserve_previous_review


def test_approval_unavailable_or_terminal_never_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provider uncertainty after sync has the same previous-review ownership boundary."""

    writes: list[str] = []
    monkeypatch.setattr(
        gitlab_approval,
        "wait_for_synchronized_approval_state",
        lambda *_args, **_kwargs: (gitlab_approval.GitLabApprovalState(False, 41), None),
    )
    monkeypatch.setattr(
        gitlab,
        "approve_merge_request",
        lambda *_args: writes.append("approve"),
    )
    for error in (
        freshness.ReviewFreshnessUnavailable("provider_unavailable"),
        GitLabMergeRequestTerminal(GitLabMergeRequestLifecycle("1", "2", "a" * 40, "closed")),
    ):

        def unavailable() -> None:
            raise error

        result = gitlab_approval.execute_approval(
            gitlab_config(),
            ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
            "a" * 40,
            41,
            review_identity=_identity(),
            freshness_check=unavailable,
        )
        assert result.preserve_previous_review
    assert writes == []


def test_unprotected_target_cannot_approve_even_if_eligibility_is_wrong(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        gitlab_approval,
        "wait_for_synchronized_approval_state",
        lambda *_args, **_kwargs: pytest.fail("unprotected target must not sync approval"),
    )
    result = gitlab_approval.execute_approval(
        gitlab_config(),
        ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
        "a" * 40,
        41,
        review_identity=_identity(unprotected=True),
        freshness_check=lambda: None,
    )
    assert result.result.status is ApprovalStatus.SKIPPED
    assert "unprotected" in result.result.reason


@pytest.mark.parametrize("receipt", (None, review_receipt_v8(), _receipt_v13()))
def test_eligible_approval_requires_current_identity_before_sync_or_write(
    receipt: dict[str, Any] | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Legacy receipts and missing identity cannot bypass the adapter directly."""

    monkeypatch.setattr(
        gitlab_approval,
        "wait_for_synchronized_approval_state",
        lambda *_args, **_kwargs: pytest.fail("missing current identity must stop before sync"),
    )
    monkeypatch.setattr(
        gitlab,
        "approve_merge_request",
        lambda *_args: pytest.fail("missing current identity must never approve"),
    )
    identity = validated_review_identity(receipt)
    result = gitlab_approval.execute_approval(
        gitlab_config(),
        ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
        "a" * 40,
        41,
        review_identity=identity,
        freshness_check=lambda: None,
    )
    assert result.result.status is ApprovalStatus.FAILED
    assert result.preserve_previous_review


@pytest.mark.parametrize("read_misses", (0, 1))
def test_current_protected_approval_checks_freshness_between_sync_and_write(
    monkeypatch: pytest.MonkeyPatch,
    read_misses: int,
) -> None:
    """The only approval path rechecks the exact receipt before SHA-bound PUT."""

    calls: list[str] = []

    def synchronized(
        *_args: Any, **_kwargs: Any
    ) -> tuple[gitlab_approval.GitLabApprovalState, None]:
        calls.append("sync")
        own_approved = calls.count("sync") == 2
        return gitlab_approval.GitLabApprovalState(own_approved, 41), None

    def approved(*_args: Any) -> gitlab.GitLabWriteResult:
        assert _args[-1] == "a" * 40
        calls.append("approve")
        return gitlab.GitLabWriteResult("posted")

    monkeypatch.setattr(gitlab_approval, "wait_for_synchronized_approval_state", synchronized)
    monkeypatch.setattr(gitlab, "approve_merge_request", approved)
    receipt = publishable_receipt_current()
    receipt["tool_execution"] = {
        "state": "verified",
        "failed": 1,
        "read_misses": read_misses,
        "read_miss_breakdown": {"missing_file": read_misses, "past_end": 0},
    }
    eligibility = evaluate_approval_policy(
        BooleanSetting(True), _outcome("clean"), [], [], 0, receipt
    )
    result = gitlab_approval.execute_approval(
        gitlab_config(),
        eligibility,
        "a" * 40,
        41,
        review_identity=validated_review_identity(receipt),
        freshness_check=lambda: calls.append("freshness"),
    )

    if read_misses:
        assert calls == ["sync", "freshness", "approve", "sync"]
        assert result.result.status is ApprovalStatus.APPROVED
    else:
        assert calls == []
        assert result.result.reason == "one or more OCR tool calls failed"
    assert not result.preserve_previous_review


@pytest.mark.parametrize(("sha", "author"), (("f" * 40, 41), ("a" * 40, 99)))
def test_approval_refuses_receipt_source_or_author_substitution(
    sha: str, author: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        gitlab_approval,
        "wait_for_synchronized_approval_state",
        lambda *_args, **_kwargs: pytest.fail("substitution must stop before sync"),
    )
    result = gitlab_approval.execute_approval(
        gitlab_config(),
        ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
        sha,
        author,
        review_identity=_identity(),
        freshness_check=lambda: None,
    )
    assert result.preserve_previous_review
    assert result.result.status is ApprovalStatus.SKIPPED


def test_late_stale_approval_rolls_back_only_current_run_and_keeps_prior_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def publish(*_args: Any) -> bool:
        calls.append("publish")
        return True

    monkeypatch.setattr(workflow, "finalize_posting", publish)
    monkeypatch.setattr(workflow, "publication_freshness_or_exit", lambda *_args: None)
    monkeypatch.setattr(
        workflow,
        "execute_approval",
        lambda *_args, **_kwargs: gitlab_approval.ApprovalExecution(
            ApprovalResult(ApprovalStatus.SKIPPED, "stale"), preserve_previous_review=True
        ),
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: calls.append("rollback-current"),
    )
    monkeypatch.setattr(
        workflow,
        "replace_current_summary",
        lambda *_args: pytest.fail("stale result must not update summary"),
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: pytest.fail("prior review must be preserved"),
    )
    assert (
        workflow.finalize_review_approval(
            gitlab_config(),
            BotCommentRefs(),
            _outcome("clean"),
            PostingTransaction(),
            ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
            "a" * 40,
            41,
            "f" * 32,
            lambda _approval: "summary",
            review_identity=_identity(),
        )
        == 1
    )
    assert calls == ["publish", "rollback-current"]


@pytest.mark.parametrize("next_write", ("fallback", "omitted", "summary"))
def test_mid_publication_drift_stops_next_write_and_rolls_back_current_run(
    next_write: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A live drift between notes cannot publish the rest of an old review."""

    stale = False
    writes: list[str] = []
    previous = BotCommentRefs(plain_note_ids=[91])

    def freshness_check(*_args: Any) -> None:
        if stale:
            raise freshness.ReviewFreshnessStale("target_changed")

    def discussion(*_args: Any, **_kwargs: Any) -> gitlab.GitLabWriteResult:
        nonlocal stale
        writes.append("inline")
        stale = True
        return gitlab.GitLabWriteResult("posted")

    def note(*_args: Any, **_kwargs: Any) -> dict[str, int]:
        writes.append("note")
        return {"id": 1}

    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _result: _outcome("clean"))
    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _config: previous)
    monkeypatch.setattr(workflow, "post_review_discussion", discussion)
    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda _config, refs, _transaction: writes.append(
            "rollback-current" if refs is previous else "wrong-baseline"
        ),
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: pytest.fail("stale review must preserve previous notes"),
    )
    comments = [
        {"path": "module.py", "line": 1, "content": "First finding."},
    ]
    if next_write == "fallback":
        comments.append({"path": "module.py", "content": "Fallback finding."})
    elif next_write == "omitted":
        comments.append({"path": "module.py", "line": 2, "content": "Omitted finding."})
        monkeypatch.setattr(workflow, "max_post_comments", lambda: 1)
    result = _result("clean")
    result["comments"] = comments

    assert workflow.post_results(gitlab_config(), result) == 1
    assert writes == ["inline", "rollback-current"]


@pytest.mark.parametrize("cleanup_confirmed", [True, False])
def test_drift_between_draft_publications_stops_remaining_writes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cleanup_confirmed: bool,
) -> None:
    stale = False
    writes: list[str] = []
    transaction = PostingTransaction()
    assert transaction.record_draft(11)
    assert transaction.record_draft(12)

    def freshness_check(*_args: Any) -> None:
        if stale:
            raise freshness.ReviewFreshnessStale("source_changed")

    def publish(_config: Any, note_id: int) -> bool:
        nonlocal stale
        writes.append(f"publish-{note_id}")
        stale = True
        return True

    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(workflow, "post_mode", lambda: "draft")
    monkeypatch.setattr(workflow.gitlab_api, "publish_draft_note", publish)
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_draft_note",
        lambda _config, note_id: writes.append(f"delete-draft-{note_id}") or cleanup_confirmed,
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda _config, _previous, current: writes.append(f"rollback-{current.draft_note_ids!r}"),
    )
    monkeypatch.setattr(
        workflow,
        "execute_approval",
        lambda *_args, **_kwargs: pytest.fail("stale review must not approve"),
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: pytest.fail("stale review must preserve previous notes"),
    )

    assert (
        workflow.finalize_review_approval(
            gitlab_config(),
            BotCommentRefs(plain_note_ids=[91]),
            _outcome("clean"),
            transaction,
            ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
            "a" * 40,
            41,
            "f" * 32,
            lambda _approval: "summary",
            review_identity=_identity(),
        )
        == 1
    )
    assert writes == ["publish-11", "delete-draft-12"]
    assert ("unattempted draft cleanup could not be confirmed" in capsys.readouterr().err) is (
        not cleanup_confirmed
    )


def test_draft_publish_failure_after_first_visible_note_preserves_previous(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transaction = PostingTransaction()
    assert transaction.record_draft(11)
    assert transaction.record_draft(12)
    assert transaction.record_draft(13)
    writes: list[str] = []
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: freshness.ReviewFreshnessResult("b" * 40, False),
    )
    monkeypatch.setattr(workflow, "post_mode", lambda: "draft")
    monkeypatch.setattr(
        workflow.gitlab_api,
        "publish_draft_note",
        lambda _config, note_id: writes.append(f"publish-{note_id}") or note_id == 11,
    )
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_draft_note",
        lambda _config, note_id: writes.append(f"delete-draft-{note_id}") or True,
    )
    monkeypatch.setattr(
        workflow,
        "publish_failure_exit",
        lambda _config, current: writes.append(f"failure-{current.draft_note_ids!r}") or 1,
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: pytest.fail("failed publish must preserve prior notes"),
    )
    assert (
        workflow.finalize_review_approval(
            gitlab_config(),
            BotCommentRefs(plain_note_ids=[91]),
            _outcome("clean"),
            transaction,
            ApprovalEligibility(False, ApprovalResult(ApprovalStatus.NOT_ELIGIBLE, "partial")),
            "a" * 40,
            41,
            "f" * 32,
            lambda _approval: "summary",
            review_identity=_identity(),
        )
        == 1
    )
    assert writes == ["publish-11", "publish-12", "delete-draft-13"]


def test_first_draft_publish_failure_retains_ambiguous_attempt_and_cleans_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transaction = PostingTransaction()
    assert transaction.record_draft(11)
    assert transaction.record_draft(12)
    writes: list[str] = []
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: freshness.ReviewFreshnessResult("b" * 40, False),
    )
    monkeypatch.setattr(workflow, "post_mode", lambda: "draft")
    monkeypatch.setattr(
        workflow.gitlab_api,
        "publish_draft_note",
        lambda _config, note_id: writes.append(f"publish-{note_id}") or False,
    )
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_draft_note",
        lambda _config, note_id: writes.append(f"delete-draft-{note_id}") or True,
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: pytest.fail("attempted publication cannot be rolled back by draft ID"),
    )

    assert (
        workflow.finalize_review_approval(
            gitlab_config(),
            BotCommentRefs(plain_note_ids=[91]),
            _outcome("clean"),
            transaction,
            ApprovalEligibility(False, ApprovalResult(ApprovalStatus.NOT_ELIGIBLE, "partial")),
            "a" * 40,
            41,
            "f" * 32,
            lambda _approval: "summary",
            review_identity=_identity(),
        )
        == 1
    )
    assert writes == ["publish-11", "delete-draft-12"]


def test_drift_during_summary_lookup_blocks_final_update_and_old_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stale = False
    writes: list[str] = []

    def freshness_check(*_args: Any) -> None:
        if stale:
            raise freshness.ReviewFreshnessStale("target_changed")

    def lookup(*_args: Any) -> int:
        nonlocal stale
        stale = True
        return 21

    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
    monkeypatch.setattr(
        workflow,
        "execute_approval",
        lambda *_args, **_kwargs: gitlab_approval.ApprovalExecution(
            ApprovalResult(ApprovalStatus.APPROVED, "approved")
        ),
    )
    monkeypatch.setattr(workflow, "find_current_summary_note", lookup)
    monkeypatch.setattr(
        workflow,
        "update_plain_note",
        lambda *_args: pytest.fail("stale summary must not be updated"),
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: writes.append("rollback-current"),
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: pytest.fail("previous review must be preserved"),
    )

    assert (
        workflow.finalize_review_approval(
            gitlab_config(),
            BotCommentRefs(plain_note_ids=[91]),
            _outcome("clean"),
            PostingTransaction(),
            ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
            "a" * 40,
            41,
            "f" * 32,
            lambda approval: approval.status.value,
            review_identity=_identity(),
        )
        == 1
    )
    assert writes == ["rollback-current"]


def test_unconfirmed_summary_update_preserves_previous_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A final summary write failure cannot certify old-note replacement."""

    writes: list[str] = []
    monkeypatch.setattr(workflow, "post_mode", lambda: "direct")
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
    monkeypatch.setattr(workflow, "publication_freshness_or_exit", lambda *_args: None)
    monkeypatch.setattr(
        workflow,
        "execute_approval",
        lambda *_args, **_kwargs: gitlab_approval.ApprovalExecution(
            ApprovalResult(ApprovalStatus.SKIPPED, "already approved")
        ),
    )
    monkeypatch.setattr(
        workflow,
        "replace_current_summary",
        lambda *_args, **_kwargs: False,
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: writes.append("rollback-current"),
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: pytest.fail("old state must be preserved"),
    )
    assert (
        workflow.finalize_review_approval(
            gitlab_config(),
            BotCommentRefs(plain_note_ids=[91]),
            _outcome("clean"),
            PostingTransaction(),
            ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
            "a" * 40,
            41,
            "f" * 32,
            lambda approval: approval.status.value,
            review_identity=_identity(),
        )
        == 1
    )
    assert writes == ["rollback-current"]


def test_drift_before_previous_cleanup_preserves_old_notes_and_resolutions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stale = True
    writes: list[str] = []
    previous = BotCommentRefs(plain_note_ids=[91], discussions_to_resolve=["prior-thread"])

    def freshness_check(*_args: Any) -> None:
        if stale:
            raise freshness.ReviewFreshnessStale("target_changed")

    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_plain_note",
        lambda *_args: pytest.fail("stale review must not delete old notes"),
    )
    monkeypatch.setattr(
        workflow,
        "resolve_discussion",
        lambda *_args: pytest.fail("stale review must not resolve old discussions"),
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: writes.append("rollback-current"),
    )
    assert not workflow.finalize_previous_review_state(
        gitlab_config(),
        previous,
        _outcome("clean"),
        review_identity=_identity(),
        transaction=PostingTransaction(),
    )
    assert writes == ["rollback-current"]


def test_drift_between_previous_cleanup_writes_stops_remaining_mutations(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stale = False
    writes: list[str] = []
    previous = BotCommentRefs(plain_note_ids=[91, 92], discussions_to_resolve=["prior-thread"])

    def freshness_check(*_args: Any) -> None:
        if stale:
            raise freshness.ReviewFreshnessStale("source_changed")

    def delete_plain(_config: Any, note_id: int) -> bool:
        nonlocal stale
        writes.append(f"delete-{note_id}")
        stale = True
        return True

    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(workflow.gitlab_api, "delete_plain_note", delete_plain)
    monkeypatch.setattr(
        workflow,
        "resolve_discussion",
        lambda *_args: pytest.fail("stale review must not resolve old discussions"),
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: writes.append("rollback-current"),
    )
    assert not workflow.finalize_previous_review_state(
        gitlab_config(),
        previous,
        _outcome("clean"),
        review_identity=_identity(),
        transaction=PostingTransaction(),
    )
    assert writes == ["delete-91"]
    error = capsys.readouterr().err
    assert "previous review cleanup is partial; current-run comments retained" in error
    assert "previous review preserved" not in error


def test_unconfirmed_previous_cleanup_retains_current_review_and_stops(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    writes: list[str] = []
    previous = BotCommentRefs(plain_note_ids=[91, 92], discussions_to_resolve=["prior-thread"])
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_args: None)
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_plain_note",
        lambda _config, note_id: writes.append(f"delete-{note_id}") or False,
    )
    monkeypatch.setattr(
        workflow,
        "resolve_discussion",
        lambda *_args: pytest.fail("unconfirmed cleanup must stop before resolving"),
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: pytest.fail("an attempted delete cannot be rolled back"),
    )
    assert not workflow.finalize_previous_review_state(
        gitlab_config(),
        previous,
        _outcome("clean"),
        review_identity=_identity(),
        transaction=PostingTransaction(),
    )
    assert writes == ["delete-91"]
    assert "provider did not confirm the mutation" in capsys.readouterr().err


@pytest.mark.parametrize(("excluded_count", "reused_count"), ((0, 0), (1, 0), (0, 1)))
def test_confirmed_previous_cleanup_checks_freshness_and_preserves_partial_findings(
    monkeypatch: pytest.MonkeyPatch, excluded_count: int, reused_count: int
) -> None:
    writes: list[str] = []
    previous = BotCommentRefs(
        plain_note_ids=[91, 92],
        summary_plain_note_ids=[92],
        discussions_to_resolve=["prior-thread"],
    )
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: writes.append("fresh") or None,
    )
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_plain_note",
        lambda _config, note_id: writes.append(f"delete-{note_id}") or True,
    )
    monkeypatch.setattr(
        workflow,
        "resolve_discussion",
        lambda _config, discussion_id: writes.append(f"resolve-{discussion_id}") or True,
    )
    assert workflow.finalize_previous_review_state(
        gitlab_config(),
        previous,
        replace(
            _outcome("clean"),
            excluded_count=excluded_count,
            completed_count=0 if reused_count else 1,
            reused_count=reused_count,
        ),
        review_identity=_identity(),
        transaction=PostingTransaction(),
    )
    assert writes == (
        ["fresh", "delete-92"]
        if excluded_count or reused_count
        else ["fresh", "delete-91", "fresh", "delete-92", "fresh", "resolve-prior-thread"]
    )


def test_pre_execution_status_requires_full_live_tuple_and_exact_setup_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    setup = _pre_execution_status(PROTECTED_POLICY_RULE_PATH_PENDING)
    gitlink = _pre_execution_status(GITLINK_PREVIEW_UNSUPPORTED)
    calls: list[str] = []

    def advanced(*_args: Any) -> freshness.ReviewFreshnessResult:
        calls.append("freshness")
        return freshness.ReviewFreshnessResult("f" * 40, True)

    monkeypatch.setattr(workflow, "validate_review_freshness", advanced)
    assert (
        workflow.pre_execution_status_fresh_or_exit(
            gitlab_config(), replace(setup, review=None), exact_policy=True
        )
        == 1
    )
    assert calls == []
    assert (
        workflow.pre_execution_status_fresh_or_exit(gitlab_config(), setup, exact_policy=True) == 1
    )
    assert workflow.pre_execution_status_fresh_or_exit(gitlab_config(), gitlink) is None
    assert calls == ["freshness", "freshness"]


def test_setup_status_drift_before_old_note_cleanup_preserves_previous_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    status = _pre_execution_status(PROTECTED_POLICY_RULE_PATH_PENDING)
    previous = BotCommentRefs(setup_plain_note_ids=[91])
    stale = False
    writes: list[str] = []

    def freshness_check(*_args: Any) -> freshness.ReviewFreshnessResult:
        if stale:
            raise freshness.ReviewFreshnessStale("target_changed")
        return freshness.ReviewFreshnessResult(status.policy_sha or "", False)

    def publish(*_args: Any) -> bool:
        nonlocal stale
        writes.append("publish-current")
        stale = True
        return True

    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(
        workflow,
        "current_merge_request_lifecycle",
        lambda *_args: GitLabMergeRequestLifecycle("1", "2", status.source_sha, "opened"),
    )
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _config: previous)
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args: writes.append("create-current") or {"id": 11},
    )
    monkeypatch.setattr(workflow, "finalize_posting", publish)
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_plain_note",
        lambda *_args: pytest.fail("stale status must not delete old setup note"),
    )
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda _config, refs, _transaction: writes.append(
            "rollback-current" if refs is previous else "wrong-baseline"
        ),
    )

    assert workflow.post_pre_execution_status(gitlab_config(), status) == 1
    assert writes == ["create-current", "publish-current", "rollback-current"]


@pytest.mark.parametrize("confirmed", [True, False])
def test_setup_cleanup_retains_replacement_after_first_delete_attempt(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], confirmed: bool
) -> None:
    status = _pre_execution_status(PROTECTED_POLICY_RULE_PATH_PENDING)
    previous = BotCommentRefs(setup_plain_note_ids=[91, 92])
    stale = False
    writes: list[str] = []

    def freshness_check(*_args: Any) -> freshness.ReviewFreshnessResult:
        if stale:
            raise freshness.ReviewFreshnessStale("target_changed")
        return freshness.ReviewFreshnessResult(status.policy_sha or "", False)

    def delete(_config: Any, note_id: int) -> bool:
        nonlocal stale
        writes.append(f"delete-{note_id}")
        stale = True
        return confirmed

    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(
        workflow,
        "current_merge_request_lifecycle",
        lambda *_args: GitLabMergeRequestLifecycle("1", "2", status.source_sha, "opened"),
    )
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _config: previous)
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args: writes.append("create-current") or {"id": 11},
    )
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
    monkeypatch.setattr(workflow.gitlab_api, "delete_plain_note", delete)
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: pytest.fail("replacement must survive attempted old-note cleanup"),
    )

    assert workflow.post_pre_execution_status(gitlab_config(), status) == 1
    assert writes == ["create-current", "delete-91"]
    assert "cleanup is partial" in capsys.readouterr().err


def test_setup_draft_drift_after_publish_keeps_visible_partial_and_old_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A published setup draft has no proven visible-note ID for rollback."""

    status = _pre_execution_status(PROTECTED_POLICY_RULE_PATH_PENDING)
    previous = BotCommentRefs(setup_plain_note_ids=[91])
    stale = False
    writes: list[str] = []

    def freshness_check(*_args: Any) -> freshness.ReviewFreshnessResult:
        if stale:
            raise freshness.ReviewFreshnessStale("policy_changed")
        return freshness.ReviewFreshnessResult(status.policy_sha or "", False)

    def create(
        _config: Any, _title: str, _body: str, transaction: PostingTransaction
    ) -> dict[str, int]:
        assert transaction.record_draft(11)
        writes.append("create-draft")
        return {"id": 11}

    def publish(*_args: Any) -> bool:
        nonlocal stale
        writes.append("publish-draft")
        stale = True
        return True

    monkeypatch.setattr(workflow, "validate_review_freshness", freshness_check)
    monkeypatch.setattr(workflow, "post_mode", lambda: "draft")
    monkeypatch.setattr(
        workflow,
        "current_merge_request_lifecycle",
        lambda *_args: GitLabMergeRequestLifecycle("1", "2", status.source_sha, "opened"),
    )
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _config: previous)
    monkeypatch.setattr(workflow, "post_review_note_bounded", create)
    monkeypatch.setattr(workflow, "finalize_posting", publish)
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: pytest.fail("published draft must not use draft-ID rollback"),
    )
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_plain_note",
        lambda *_args: pytest.fail("old setup note must be preserved"),
    )

    assert workflow.post_pre_execution_status(gitlab_config(), status) == 1
    assert writes == ["create-draft", "publish-draft"]


def test_setup_draft_ambiguous_publish_failure_does_not_delete_draft_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed PUT may have published, so draft-ID DELETE is not a rollback."""

    status = _pre_execution_status(PROTECTED_POLICY_RULE_PATH_PENDING)
    transaction_ids: list[tuple[int, ...]] = []
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_args: freshness.ReviewFreshnessResult(status.policy_sha or "", False),
    )
    monkeypatch.setattr(workflow, "post_mode", lambda: "draft")
    monkeypatch.setattr(
        workflow,
        "current_merge_request_lifecycle",
        lambda *_args: GitLabMergeRequestLifecycle("1", "2", status.source_sha, "opened"),
    )
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda _config: BotCommentRefs(setup_plain_note_ids=[91]),
    )

    def create(
        _config: Any, _title: str, _body: str, transaction: PostingTransaction
    ) -> dict[str, int]:
        assert transaction.record_draft(11)
        return {"id": 11}

    def publish(_config: Any, transaction: PostingTransaction) -> bool:
        transaction_ids.append(transaction.draft_note_ids)
        return False

    monkeypatch.setattr(workflow, "post_review_note_bounded", create)
    monkeypatch.setattr(workflow, "finalize_posting", publish)
    monkeypatch.setattr(
        workflow,
        "publish_failure_exit",
        lambda *_args: pytest.fail("ambiguous published draft cannot be rolled back by ID"),
    )
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_plain_note",
        lambda *_args: pytest.fail("old setup note must be preserved"),
    )

    assert workflow.post_pre_execution_status(gitlab_config(), status) == 1
    assert transaction_ids == [(11,)]


def test_noneligible_review_rechecks_after_draft_publication_before_old_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Comment-only and partial reviews cannot replace old state after a late retarget."""

    calls: list[str] = []
    freshness_results = iter((None, 1))
    monkeypatch.setattr(
        workflow,
        "publication_freshness_or_exit",
        lambda *_args: next(freshness_results),
    )
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
    monkeypatch.setattr(
        workflow,
        "rollback_current_run_comments",
        lambda *_args: calls.append("rollback-current"),
    )
    monkeypatch.setattr(
        workflow,
        "finalize_previous_review_state",
        lambda *_args, **_kwargs: pytest.fail("prior review must be preserved"),
    )
    decision = ApprovalEligibility(
        False,
        ApprovalResult(ApprovalStatus.NOT_ELIGIBLE, "partial coverage"),
    )

    assert (
        workflow.finalize_review_approval(
            gitlab_config(),
            BotCommentRefs(),
            _outcome("partial"),
            PostingTransaction(),
            decision,
            "a" * 40,
            41,
            "f" * 32,
            lambda _approval: "summary",
            review_identity=_identity(unprotected=True),
        )
        == 1
    )
    assert calls == ["rollback-current"]


def test_existing_approval_does_not_skip_second_identity_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An already approved state never excuses a stale target or policy authority."""

    monkeypatch.setattr(
        gitlab_approval,
        "wait_for_synchronized_approval_state",
        lambda *_args, **_kwargs: (gitlab_approval.GitLabApprovalState(True, 41), None),
    )

    def stale() -> None:
        raise freshness.ReviewFreshnessStale("target_changed")

    result = gitlab_approval.execute_approval(
        gitlab_config(),
        ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
        "a" * 40,
        41,
        review_identity=_identity(),
        freshness_check=stale,
    )
    assert result.preserve_previous_review
    assert result.result.status is ApprovalStatus.SKIPPED


def test_provider_rejection_of_stale_approval_preserves_previous_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 409 after the last read is classified as provider-confirmed drift."""

    monkeypatch.setattr(
        gitlab_approval,
        "wait_for_synchronized_approval_state",
        lambda *_args, **_kwargs: (gitlab_approval.GitLabApprovalState(False, 41), None),
    )
    monkeypatch.setattr(
        gitlab,
        "approve_merge_request",
        lambda *_args: gitlab.GitLabWriteResult("write_failed", http_status=409),
    )
    result = gitlab_approval.execute_approval(
        gitlab_config(),
        ApprovalEligibility(True, ApprovalResult(ApprovalStatus.SKIPPED, "pending")),
        "a" * 40,
        41,
        review_identity=_identity(),
        freshness_check=lambda: None,
    )
    assert result.result.status is ApprovalStatus.SKIPPED
    assert result.preserve_previous_review


@pytest.mark.parametrize(
    "receipt_factory", (review_receipt_v8, _receipt_v11, _receipt_v13, historical_receipt_v15)
)
def test_historical_receipt_is_readback_only_for_current_publication(
    monkeypatch: pytest.MonkeyPatch,
    receipt_factory,
) -> None:
    """A historical receipt is valid for readback but cannot authorize a new write."""

    receipt = receipt_factory()
    assert validated_review_identity(receipt) is not None
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda *_args, **_kwargs: pytest.fail("historical receipt cannot cause new writes"),
    )
    assert workflow.post_results(gitlab_config(), {"_ocr_toolkit": receipt}) == 1


@pytest.mark.parametrize("historical", (True, False))
def test_ordinary_receipt_version_cannot_claim_the_other_tool_execution_shape(
    tmp_path: Path, historical: bool
) -> None:
    receipt = historical_receipt_v15() if historical else publishable_receipt_current()
    result = tmp_path / "receipt.json"
    result.write_text(json.dumps({"_ocr_toolkit": receipt}), encoding="utf-8")
    assert load_ocr_result(result)["_ocr_toolkit"] == receipt
    receipt["schema_version"] = TOOLKIT_RESULT_SCHEMA_VERSION if historical else 15
    result.write_text(json.dumps({"_ocr_toolkit": receipt}), encoding="utf-8")
    with pytest.raises(OcrResultMalformed, match="OCR toolkit receipt is invalid"):
        load_ocr_result(result)


def test_formatting_only_displays_validated_policy_sha_without_branch_name() -> None:
    identity = _identity(unprotected=True)
    summary = formatting.summarize_result(
        total=0,
        inline_count=0,
        fallback_count=0,
        warning_count=0,
        protected_policy_anchor_sha=identity.policy_sha,
    )
    assert "protected policy anchor" in summary
    assert identity.policy_sha in summary
    assert identity.policy_branch is not None
    assert identity.policy_branch not in summary
    assert "limited, comment-only mode" not in summary


@pytest.mark.parametrize("scenario", ("public", "budget", "private-manifest"))
def test_operational_partial_retains_safe_finding_after_publication_filter(
    tmp_path, monkeypatch, isolate_git_coverage, scenario
):
    """Retain admitted partial diagnostics but reject a substituted coverage path."""

    from ocr_toolkit import review_runner
    from ocr_toolkit.evidence.gitlink_projection import (
        PreviewExclusion,
        gitlink_selection_proof,
        make_gitlink_projection,
    )
    from ocr_toolkit.evidence.gitlinks import plan_review_input
    from ocr_toolkit.evidence.repository import GitRepositoryReader
    from ocr_toolkit.mcp_config import MCPCapability, MCPComposition
    from ocr_toolkit.ocr_result import TOOLKIT_REVIEW_SELECTION_KEY
    from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
    from tests.test_gitlinks import _git
    from tests.test_review_runner import (
        BUILTIN_EVIDENCE_TOOLS,
        DEFAULT_IDENTITY,
        SUMMARY_ACTION_COUNTS,
    )

    budget = scenario == "budget"
    private_manifest = scenario == "private-manifest"
    monkeypatch.setattr(workflow, "verified_review_coverage", isolate_git_coverage)
    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic")
    _git(tmp_path, "config", "user.email", "synthetic@example.invalid")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    files = ("module.py", "worker.py", "ignored.py")
    if budget:
        files += ("budget.py",)
    for name in files:
        (tmp_path / name).write_text("value = 1\n", encoding="utf-8")
    _git(tmp_path, "add", *files)
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    selected = tuple(entry for entry in projection.ordinary_diff if entry.path != "ignored.py")
    ignored = next(entry for entry in projection.ordinary_diff if entry.path == "ignored.py")
    excluded = (PreviewExclusion(ignored, "user_exclude"),)
    records = {
        entry.path: {"item_id": item_id, "path": entry.path, "fingerprint": digest}
        for entry, (item_id, digest) in zip(
            projection.ordinary_diff, projection.fingerprints, strict=True
        )
    }

    result = _result("partial", comments=True)
    result.pop("_ocr_toolkit")
    if not private_manifest:
        result["comments"].append(
            {"path": "module.py", "line": 1, "content": "hidden synthetic content"}
        )
    result["tool_calls"] = {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}}
    manifest = result["manifest"]
    manifest["input"] = {
        **native_range_input(base, head),
        "source_artifact_sha256": gitlink_selection_proof(projection, selected)[
            "source_artifact_sha256"
        ],
    }
    manifest["execution"] = {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"}
    manifest["coverage"] = {
        "selected": [records[entry.path] for entry in selected],
        "excluded": [
            {
                "item_id": records[ignored.path]["item_id"],
                "path": ignored.path,
                "exclude_reason": excluded[0].reason,
            }
        ],
        "completed": [records["module.py"]],
        "failed": [{**records["worker.py"], "classification": "provider"}],
        "reused": [],
        "waived": [],
    }
    if budget:
        result["summary"] = {"budget_exceeded": True}
        manifest["coverage"]["failed"].append({**records["budget.py"], "classification": "budget"})
    identity = replace(
        DEFAULT_IDENTITY,
        source_sha=head,
        diff_head_sha=head,
        diff_start_sha=base,
        diff_base_sha=base,
        target_sha=base,
        policy_sha=base,
    )
    path = tmp_path / "review.json"
    path.write_text(json.dumps(result))
    review_runner._finalize_ocr_result(
        path,
        MCPComposition(
            {}, (MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),), (), ()
        ),
        identity,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=("ignored.py" if private_manifest else "hidden synthetic content",),
        ocr_exit_code=1,
        projection=projection,
        selected_diff=selected,
        excluded_diff=excluded,
    )
    projected = load_ocr_result(path)
    receipt = projected["_ocr_toolkit"]
    assert "manifest" not in projected
    assert projected["comments"] == result["comments"][:1]
    if private_manifest:
        assert not any(receipt["publication"]["omitted"].values())
        assert receipt["publication"]["private_sanitization"]["fields"]
        assert "ignored.py" not in path.read_text()
    assert receipt["publication"]["original"]["operational_partial"] is True
    receipt_identity = validated_review_identity(receipt)
    assert receipt_identity is not None
    assert receipt_identity.schema_version == TOOLKIT_RESULT_SCHEMA_VERSION
    assert workflow.verified_review_coverage(projected, receipt_identity).excluded == 1
    assert workflow._admitted_operational_partial(projected)
    rejected = deepcopy(projected)
    publication = rejected["_ocr_toolkit"]["publication"]
    publication["original"]["operational_partial"] = 1
    assert not workflow._admitted_operational_partial(rejected)
    if not private_manifest:
        historical = _receipt_v11()
        historical["publication"] = deepcopy(publication)
        historical_original = historical["publication"]["original"]
        historical_original.pop("excluded")
        assert validated_review_identity(historical) is None
        historical_original.pop("operational_partial")
        assert validated_review_identity(historical) is not None
    publication["original"]["operational_partial"] = True
    publication["retained"]["comments"] = 0
    assert not workflow._admitted_operational_partial(rejected)

    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", "detached")
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", base)
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true")
    monkeypatch.setenv("OCR_POST_MODE", "direct")
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_: freshness.ReviewFreshnessResult(base, False),
    )
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda *_: BotCommentRefs(plain_note_ids=[53]),
    )
    findings, summaries = [], []
    monkeypatch.setattr(
        gitlab, "approve_merge_request", lambda *_: pytest.fail("partial review approved")
    )

    def discussion(*args, **kwargs):
        findings.append((args, kwargs))
        return gitlab.GitLabWriteResult("posted")

    def note(_config, _title, body, _transaction):
        summaries.append(body)
        return {"id": 123}

    monkeypatch.setattr(workflow, "post_review_discussion", discussion)
    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(
        workflow,
        "delete_previous_bot_comments_if_collected",
        lambda *_: pytest.fail("prior findings deleted"),
    )
    tampered = deepcopy(projected)
    del tampered[TOOLKIT_REVIEW_SELECTION_KEY]
    assert workflow.post_results(gitlab_config(), tampered) == 1
    tampered = deepcopy(projected)
    tampered["_ocr_toolkit"]["publication"]["coverage_diagnostics"]["records"][0]["path"] = (
        "ignored.py"
    )
    assert workflow.post_results(gitlab_config(), tampered) == 1
    assert findings == summaries == []
    assert workflow.post_ocr_failure(gitlab_config(), tmp_path / "stderr", 1, path) == 1
    assert len(findings) == len(summaries) == 1
    assert "Review this line." in str(findings) and "hidden synthetic content" not in str(findings)
    from ocr_toolkit.telemetry.publications import parse_publication
    from ocr_toolkit.telemetry.publications.signals import parse_ocr_publication_dlp_signal

    marker = next(
        line for line in summaries[0].splitlines() if "ocr.publication-dlp-signal/v4" in line
    )
    signal, invalid = parse_ocr_publication_dlp_signal(marker)
    assert "operational_partial" not in marker and signal is not None and not invalid
    assert "; excluded 1." in summaries[0]
    assert "`worker.py` — provider request failed" in summaries[0]
    if budget:
        assert "`budget.py` — token limit reached" in summaries[0]
        assert "Selected files left unfinished at the token limit — 1." in summaries[0]
    if private_manifest:
        assert "Private manifest fields were sanitized." in summaries[0]
        assert "ignored.py" not in summaries[0]
    expected_status = "Review stopped at token budget" if budget else "Review incomplete"
    assert f"**{expected_status} — 1 finding published" in summaries[0]
    publication_event = parse_publication(summaries[0])
    assert publication_event and publication_event["coverage"]["excluded"] == 1
    assert publication_event["outcome"] == ("budget_exceeded" if budget else "incomplete")


@pytest.mark.parametrize("suppress_high", [False, True])
def test_exact_duplicates_use_one_inline_slot_before_posting_limit(
    monkeypatch: pytest.MonkeyPatch,
    suppress_high: bool,
) -> None:
    result = _result("clean")
    first = {"path": "module.py", "line": 8, "content": "Check the index.", "severity": "medium"}
    findings = [
        first,
        dict(reversed(list(first.items()))),
        {**first, "content": "Close the file."},
        {**first, "severity": "high"},
        {**first, "suggestion_code": "check(index)"},
        {**first, "line": 9},
    ]
    result["comments"] = findings
    monkeypatch.setattr(workflow, "max_post_comments", lambda: 5)
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_args: None)
    # Previous releases assigned the high-severity occurrence ordinal 2.
    high_marker = markers.occurrence_comment_fingerprint(first, 2)
    assert high_marker is not None
    previous = BotCommentRefs(suppressed_fingerprints={high_marker} if suppress_high else set())
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: previous)
    posted = []

    def discussion(**kwargs: Any) -> gitlab.GitLabWriteResult:
        posted.append((kwargs["line"], kwargs["body"], kwargs["fingerprint"]))
        return gitlab.GitLabWriteResult("posted")

    monkeypatch.setattr(workflow, "post_review_discussion", discussion)
    monkeypatch.setattr(workflow, "post_review_note_bounded", lambda *_args: {"id": 1})
    monkeypatch.setattr(workflow, "finalize_review_approval", lambda *args, **kwargs: 0)

    assert workflow.post_results(gitlab_config(), result) == 0
    expected_lines = [8, 8, 8, 9] if suppress_high else [8, 8, 8, 8, 9]
    assert [line for line, _, _ in posted] == expected_lines
    assert "Close the file." in posted[1][1]
    assert [fp for _, body, fp in posted if "high" in body] == (
        [] if suppress_high else [high_marker]
    )
    assert len({fingerprint for _, _, fingerprint in posted}) == len(expected_lines)


def test_suppressed_remapped_finding_keeps_its_duplicate_off_the_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    finding = {"path": "module.py", "existing_code": "work()", "content": "Check the result."}
    previous = BotCommentRefs()
    posted = []
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_args: None)
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: previous)
    monkeypatch.setattr(workflow, "remap_existing_code_location", lambda *a, **kw: ("module.py", 8))
    monkeypatch.setattr(workflow, "post_review_note_bounded", lambda *_args: {"id": 1})
    monkeypatch.setattr(workflow, "finalize_review_approval", lambda *a, **kw: 0)

    def discussion(**kwargs: Any) -> gitlab.GitLabWriteResult:
        posted.append((kwargs["path"], kwargs["line"], kwargs["fingerprint"]))
        return gitlab.GitLabWriteResult("posted")

    monkeypatch.setattr(workflow, "post_review_discussion", discussion)

    def publish() -> None:
        result = _result("clean")
        result["comments"] = [dict(finding), dict(finding)]
        assert workflow.post_results(gitlab_config(), result) == 0

    publish()
    assert len(posted) == 1
    path, line, marker = posted.pop()
    assert (path, line) == ("module.py", 8)
    previous.suppressed_inline_keys.add((path, line))
    previous.suppressed_fingerprints.add(marker)
    publish()
    assert posted == []


@pytest.mark.parametrize(
    ("scenario", "language", "publish_findings"),
    [
        ("binary", "en", False),
        ("binary", "en", True),
        ("binary", "ru", False),
        ("binary", "ru", True),
        ("mixed", "en", True),
        ("warning", "en", True),
        ("failed", "en", True),
    ],
)
def test_verified_exclusions_in_gitlab_summary(
    tmp_path, monkeypatch, isolate_git_coverage, request, scenario, language, publish_findings
):
    """Produce a receipt from an actual Git range and read the published note as telemetry."""
    from ocr_toolkit import review_runner
    from ocr_toolkit.common.catalogs import report_labels
    from ocr_toolkit.evidence.gitlink_projection import (
        PreviewExclusion,
        gitlink_selection_proof,
        make_gitlink_projection,
    )
    from ocr_toolkit.evidence.gitlinks import plan_review_input
    from ocr_toolkit.evidence.repository import GitRepositoryReader
    from ocr_toolkit.mcp_config import MCPCapability, MCPComposition
    from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
    from ocr_toolkit.telemetry.publications import parse_publication
    from tests.test_gitlinks import _git
    from tests.test_review_runner import (
        BUILTIN_EVIDENCE_TOOLS,
        DEFAULT_IDENTITY,
        SUMMARY_ACTION_COUNTS,
    )

    monkeypatch.chdir(tmp_path)
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic")
    _git(tmp_path, "config", "user.email", "synthetic@example.invalid")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "asset.txt").write_bytes(b"synthetic\0binary")
    for name in ("module.py", "worker.py"):
        (tmp_path / name).write_text("value = 1\n", encoding="utf-8")
    if scenario == "mixed":
        (tmp_path / "unused.jpg").write_text("synthetic text\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    assert projection.binary_paths == {"asset.txt"}
    selected = tuple(entry for entry in projection.ordinary_diff if entry.path.endswith(".py"))
    excluded = tuple(
        PreviewExclusion(
            entry, "binary" if entry.path in projection.binary_paths else "user_exclude"
        )
        for entry in projection.ordinary_diff
        if entry not in selected
    )
    records = {
        entry.path: {"item_id": item_id, "path": entry.path, "fingerprint": digest}
        for entry, (item_id, digest) in zip(
            projection.ordinary_diff, projection.fingerprints, strict=True
        )
    }

    result = _result("partial" if scenario == "failed" else "clean", comments=publish_findings)
    result.pop("_ocr_toolkit")
    if scenario == "warning":
        result["warnings"] = ["Synthetic OCR warning."]
    result["tool_calls"] = {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}}
    manifest = result["manifest"]
    manifest["input"] = {
        **native_range_input(base, head),
        "source_artifact_sha256": gitlink_selection_proof(projection, selected)[
            "source_artifact_sha256"
        ],
    }
    manifest["execution"] = {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"}
    manifest["coverage"] = {
        "selected": [records["module.py"], records["worker.py"]],
        "completed": [records["module.py"]]
        if scenario == "failed"
        else [records["module.py"], records["worker.py"]],
        "excluded": [
            {
                "item_id": records[item.entry.path]["item_id"],
                "path": item.entry.path,
                "exclude_reason": item.reason,
            }
            for item in excluded
        ],
        "failed": [{**records["worker.py"], "classification": "provider"}]
        if scenario == "failed"
        else [],
        "reused": [],
        "waived": [],
    }
    identity = replace(
        DEFAULT_IDENTITY,
        source_sha=head,
        diff_head_sha=head,
        diff_start_sha=base,
        diff_base_sha=base,
        target_sha=base,
        policy_sha=base,
    )
    path = tmp_path / "review.json"
    path.write_text(json.dumps(result), encoding="utf-8")
    review_runner._finalize_ocr_result(
        path,
        MCPComposition(
            {}, (MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),), (), ()
        ),
        identity,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        ocr_exit_code=1 if scenario == "failed" else 0,
        projection=projection,
        selected_diff=selected,
        excluded_diff=excluded,
    )
    projected = load_ocr_result(path)
    monkeypatch.setattr(workflow, "verified_review_coverage", isolate_git_coverage)
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", "detached")
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", base)
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true")
    monkeypatch.setenv("OCR_POST_MODE", "direct")
    for setting in (workflow.post_mode, workflow.auto_approve):
        setting.cache_clear()
        request.addfinalizer(setting.cache_clear)
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_: freshness.ReviewFreshnessResult(base, False),
    )
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda *_: BotCommentRefs(plain_note_ids=[53]),
    )
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_: True)
    monkeypatch.setattr(
        workflow, "post_review_discussion", lambda **_kwargs: gitlab.GitLabWriteResult("posted")
    )
    monkeypatch.setattr(
        workflow, "execute_approval", lambda *_: pytest.fail("partial coverage approved")
    )
    monkeypatch.setattr(
        workflow.gitlab_api, "delete_plain_note", lambda *_: pytest.fail("prior findings deleted")
    )
    summaries = []
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda _config, _title, body, _txn: summaries.append(body) or {"id": 100},
    )

    assert workflow.post_results(gitlab_config(), projected) == 0
    assert len(summaries) == 1
    summary = summaries[0]
    labels = report_labels()
    if scenario == "binary":
        assert f"**{labels['outcome_title_done']} — " in summary
        assert labels["outcome_text_binary_excluded_one"].format(count=1) in summary
        assert labels["guide_scope_partial"] not in summary
    else:
        assert "**Review incomplete — " in summary
        assert "binary file not reviewed" not in summary
        assert labels["guide_scope_partial"] in summary
    technical = summary.split("<details>", 1)[1]
    reasons = labels["exclusion_reason_count"].format(
        reason=labels["exclusion_reason_binary"], count=1
    )
    if scenario == "mixed":
        reasons += ", user exclusion 1"
    assert labels["exclusion_reasons"].format(reasons=reasons) in technical
    coverage = dict(
        selected=2,
        completed=1 if scenario == "failed" else 2,
        reused=0,
        failed=1 if scenario == "failed" else 0,
        waived=0,
        excluded=len(excluded),
    )
    assert technical.splitlines().count("- " + labels["review_exclusions"].format(**coverage)) == 1
    assert "Automatic approval: `not eligible`" in technical
    observed = parse_publication(summary)
    assert observed is not None
    assert observed["outcome"] == "incomplete"
    assert observed["coverage"] == coverage
    assert observed["findings"] == int(publish_findings)


@pytest.mark.parametrize("comments", [False, True])
@pytest.mark.parametrize("tokens", [None, 0, 301])
def test_isolated_target_exit_and_single_usage(monkeypatch, capsys, tokens, comments):
    result = _result("clean", comments=comments)
    if tokens is not None:
        result["token_usage"] = {"total_tokens": tokens}
    else:
        result["token_usage"] = {"input_tokens": 10, "output_tokens": 15}
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _: _outcome("clean"))
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: BotCommentRefs())

    def moved(*args):
        raise freshness.TargetHeadChanged()

    monkeypatch.setattr(workflow, "validate_review_freshness", moved)
    assert workflow.post_results(gitlab_config(), result) == 77
    expected = "unavailable" if tokens is None else str(tokens)
    assert [line for line in capsys.readouterr().err.splitlines() if "review-spend" in line] == [
        f"[ocr-ci] review-spend outcome=refused reason=target_changed tokens={expected}"
    ]
    assert workflow.publication_freshness_or_exit(gitlab_config(), _identity()) == 1
    assert "review-spend" not in capsys.readouterr().err
    result[workflow.review_analysis.PRIVATE_RESULT_KEY] = {"request": {"reservation": 5}}
    assert not workflow._can_retry_target(result)


def test_retry_exit_skips_all_post_reads(monkeypatch):
    monkeypatch.setenv("OCR_EXIT_CODE", "77")
    monkeypatch.setattr(workflow, "load_gitlab_config", lambda: pytest.fail("provider read"))
    assert workflow.main([]) == 77


@pytest.mark.parametrize("comments", [False, True])
def test_target_moves_at_final_check_before_first_create(monkeypatch, capsys, comments):
    result = _result("clean", comments=comments)
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _: _outcome("clean"))
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: BotCommentRefs())
    monkeypatch.setattr(workflow, "post_mode", lambda: "direct")
    checks = iter((False, True))

    def advance(*args):
        if next(checks):
            raise freshness.TargetHeadChanged()

    monkeypatch.setattr(workflow, "validate_review_freshness", advance)
    monkeypatch.setattr(workflow, "post_review_note_bounded", lambda *a, **k: pytest.fail("write"))
    monkeypatch.setattr(workflow, "post_review_discussion", lambda *a, **k: pytest.fail("write"))
    assert workflow.post_results(gitlab_config(), result) == 77
    assert capsys.readouterr().err.count("review-spend") == 1


@pytest.mark.parametrize("fail_summary", [False, True])
def test_lost_parent_keeps_fresh_findings_without_granting_approval(
    monkeypatch: pytest.MonkeyPatch,
    fail_summary: bool,
) -> None:
    """A lost artifact after review must not discard new findings or turn the job green."""
    result = _result("clean", comments=not fail_summary)
    result[workflow.gitlab_history.KEY] = {}
    notes: list[str] = []
    writes: list[str] = []
    monkeypatch.setattr(
        workflow.gitlab_history, "verify", lambda _: {"body": {}, "skipped": ["digest"]}
    )
    monkeypatch.setattr(workflow.gitlab_history, "producer_available", lambda _, **kw: False)
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _: _outcome("clean"))
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_: freshness.ReviewFreshnessResult("b" * 40, False),
    )
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: BotCommentRefs())

    def discussion(*args: Any, **kwargs: Any) -> gitlab.GitLabWriteResult:
        writes.append("finding")
        return gitlab.GitLabWriteResult("posted")

    def note(_config: Any, _title: str, body: str, _transaction: Any) -> dict[str, int] | None:
        notes.append(body)
        if fail_summary:
            return None
        return {"id": 1}

    def finalize(*args: Any, **kwargs: Any) -> int:
        assert not args[4].eligible
        writes.append("finish")
        return 0

    monkeypatch.setattr(workflow, "post_review_discussion", discussion)
    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(workflow, "finalize_review_approval", finalize)
    monkeypatch.setattr(workflow, "posting_failure_exit", lambda *_: 0)
    assert workflow.post_results(gitlab_config(), result) == 1
    assert writes == ([] if fail_summary else ["finding", "finish"])
    assert "Run a full review" in notes[0]


def test_expired_federation_posts_findings_without_approval(monkeypatch: pytest.MonkeyPatch):
    """Preserve valid findings but refuse a clean verdict after the gateway expires."""
    from ocr_toolkit.review_receipt import toolkit_receipt_is_valid
    from ocr_toolkit.telemetry.publications.signals import parse_ocr_federation

    result = _result("clean", comments=True)
    metadata = result["_ocr_toolkit"] = publishable_receipt_current(external=True)
    federation = metadata["mcp"]["federation"]
    federation["receipt"]["state"] = "finalized_timeout"
    assert not toolkit_receipt_is_valid(metadata)
    federation["state"] = "degraded"
    assert toolkit_receipt_is_valid(metadata)
    clean = evaluate_approval_policy(BooleanSetting(True), _outcome("clean"), [], [], 0, metadata)
    assert not clean.eligible and "external MCP" in clean.result.reason
    monkeypatch.setattr(workflow, "parse_result_outcome", lambda _: _outcome("clean"))
    monkeypatch.setattr(
        workflow,
        "validate_review_freshness",
        lambda *_: freshness.ReviewFreshnessResult("b" * 40, False),
    )
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: BotCommentRefs())
    monkeypatch.setattr(workflow, "post_mode", lambda: "direct")
    findings = []
    summaries = []

    def discussion(*args, **kwargs):
        findings.append(args)
        return gitlab.GitLabWriteResult("posted")

    def note(_config, _title, body, _transaction):
        summaries.append(body)
        return {"id": 1}

    def finalize(*args, **kwargs):
        assert not args[4].eligible
        return 0

    monkeypatch.setattr(workflow, "post_review_discussion", discussion)
    monkeypatch.setattr(workflow, "post_review_note_bounded", note)
    monkeypatch.setattr(workflow, "finalize_review_approval", finalize)
    assert workflow.post_results(gitlab_config(), result) == 0
    assert len(findings) == len(summaries) == 1
    assert "External MCP deadline reached" in summaries[0]
    signal, malformed = parse_ocr_federation(summaries[0])
    assert not malformed and signal is not None
    assert signal["state"] == "degraded" and signal["used"]
