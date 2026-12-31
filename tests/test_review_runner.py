"""Regression tests for safe local OCR execution diagnostics."""

from __future__ import annotations

import io
import json
import os
import signal
import stat
import subprocess
import sys
from contextlib import redirect_stderr
from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from ocr_toolkit import cli, ocr_result, review_runner
from ocr_toolkit.common.git import isolated_git_environment
from ocr_toolkit.context.ci_outcomes import CIOutcomeSnapshot
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue, admission
from ocr_toolkit.context.policy import parse_policy
from ocr_toolkit.context.store import ContextStore
from ocr_toolkit.evidence import EvidenceRecord, EvidenceSnapshot, EvidenceStore, RefRole
from ocr_toolkit.evidence.actions import record_action
from ocr_toolkit.evidence.artifacts import EvidenceArtifacts, repository_artifacts
from ocr_toolkit.evidence.gitlink_projection import (
    GitlinkProjection,
    gitlink_selection_proof,
    make_gitlink_projection,
)
from ocr_toolkit.evidence.gitlinks import plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.evidence.review_context import normalize_merge_request_context
from ocr_toolkit.mcp_config import MCPCapability, MCPComposition
from ocr_toolkit.posting import approval, gitlab, settings, snapshot, workflow
from ocr_toolkit.providers.gitlab import (
    GitLabMergeRequestStale,
    GitLabProviderError,
    GitLabReviewSnapshot,
)
from ocr_toolkit.reporting.dlp import publication_dlp_state
from ocr_toolkit.result_contract import EXCLUSION_REASONS, parse_result_outcome
from ocr_toolkit.review_range import ReviewRange
from tests.support import gitlab_config, native_range_input, patched_attr, patched_env
from tests.test_context_broker import ci_outcome
from tests.test_context_policy import ci_policy_value, encoded_policy, remediation_policy_value
from tests.test_evidence_repository import git

DEFAULT_IDENTITY = review_runner.ReviewIdentity(
    source_sha="a" * 40,
    policy_sha="b" * 40,
    mr_author_id=41,
    context_mode="off",
    context=None,
    target_sha="b" * 40,
    target_protection="protected",
    project_id="1",
    merge_request_iid="2",
    diff_base_sha="c" * 40,
    diff_start_sha="d" * 40,
    diff_head_sha="a" * 40,
    diff_version_id=7,
    target_branch="main",
    policy_project_id="1",
    policy_branch="main",
    policy_protection="protected",
    protection_mode="auto",
)
BACKGROUND_STATUS_IDENTITY = replace(
    DEFAULT_IDENTITY,
    source_sha="b" * 40,
    diff_base_sha="a" * 40,
    diff_head_sha="b" * 40,
    diff_start_sha="c" * 40,
    policy_sha="c" * 40,
    target_sha="c" * 40,
)
LOCAL_IDENTITY = review_runner.ReviewIdentity(
    source_sha="a" * 40,
    policy_sha="b" * 40,
    mr_author_id=None,
    context_mode="off",
    context=None,
    target_sha="b" * 40,
    target_protection="local",
)
BUILTIN_EVIDENCE_TOOLS = (
    "ocr_toolkit_evidence",
    "ocr_toolkit_evidence_search",
    "ocr_toolkit_evidence_coverage",
)


def action_counts(
    *,
    summary: int = 1,
    list: int = 0,
    get: int = 0,
    search: int = 0,
    coverage: int = 0,
    unattributed: int = 0,
    completed: dict[str, int] | None = None,
) -> dict[str, dict[str, int]]:
    """Return one exact synthetic action-receipt-v3 projection."""

    attempted = {
        "summary": summary,
        "list": list,
        "get": get,
        "search": search,
        "coverage": coverage,
        "unattributed": unattributed,
    }
    return {
        "attempted": attempted,
        "completed": completed
        if completed is not None
        else {name: attempted[name] for name in ("summary", "list", "get", "search", "coverage")},
    }


SUMMARY_ACTION_COUNTS = action_counts()


def test_run_resolves_disabled_dlp_once_and_warns_before_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    observed: list[bool] = []

    def run(*_args: object, **kwargs: object) -> int:
        observed.append(kwargs["dlp_enabled"] is False)
        return 0

    monkeypatch.setattr(review_runner, "_run_evidence_review", run)
    monkeypatch.setenv("OCR_DLP_ENABLED", "false")

    assert (
        review_runner.run_evidence_review(tmp_path / "result.json", tmp_path / "stderr.log", [])
        == 0
    )
    assert observed == [True]
    warning = capsys.readouterr().err
    assert "WARNING: OCR DLP IS DISABLED" in warning
    assert "automatic approval is blocked" in warning


def test_invalid_dlp_setting_fails_before_review_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    called: list[bool] = []
    monkeypatch.setattr(
        review_runner,
        "_run_evidence_review",
        lambda *_args, **_kwargs: called.append(True) or 0,
    )
    monkeypatch.setenv("OCR_DLP_ENABLED", "invalid-private-value")

    with pytest.raises(review_runner.ReviewRunnerError, match="OCR_DLP_ENABLED must be one of"):
        review_runner.run_evidence_review(tmp_path / "result.json", tmp_path / "stderr.log", [])
    assert called == []


def _previous_pre_execution_status() -> review_runner.PreExecutionStatus:
    """Return one real, note-eligible status for the same immutable MR tuple."""

    return review_runner.PreExecutionStatus(
        schema_version=review_runner.STATUS_SCHEMA,
        reason=review_runner.PROTECTED_TARGET_RULE_PATH_PENDING,
        diff_base_sha=DEFAULT_IDENTITY.diff_base_sha or "",
        source_sha=DEFAULT_IDENTITY.source_sha,
        policy_sha=DEFAULT_IDENTITY.policy_sha,
        review=review_runner._status_review(DEFAULT_IDENTITY),
    )


@pytest.mark.parametrize("early_failure", ["dlp", "progress", "report_option"])
def test_early_review_failure_invalidates_previous_pre_execution_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, early_failure: str
) -> None:
    """A previous same-identity note status cannot survive new setup failure."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(review_runner.local_chatgpt, "auth_mode", lambda *_a, **_kw: "api")
    artifacts = repository_artifacts(tmp_path)
    review_runner.prepare_artifact_directory(artifacts)
    review_runner.write_pre_execution_status(
        artifacts.pre_execution_status, _previous_pre_execution_status()
    )
    monkeypatch.setattr(
        review_runner,
        "_run_evidence_review",
        lambda *_args, **_kwargs: pytest.fail("review execution must not start"),
    )
    kwargs: dict[str, Path] = {}
    if early_failure == "dlp":
        monkeypatch.setenv("OCR_DLP_ENABLED", "invalid")
    elif early_failure == "progress":
        monkeypatch.setenv("OCR_REVIEW_PROGRESS", "invalid")
    else:
        kwargs["report_path"] = tmp_path / "report.md"

    with pytest.raises(review_runner.ReviewRunnerError):
        review_runner.run_evidence_review(
            tmp_path / "result.json", tmp_path / "stderr.log", [], **kwargs
        )
    assert not artifacts.pre_execution_status.exists()
    assert artifacts.review_run_lock.is_file()
    assert stat.S_IMODE(artifacts.review_run_lock.stat().st_mode) == 0o600


def test_concurrent_review_does_not_clear_active_review_status_or_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The losing process fails before it can touch the winning run's files."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(review_runner.local_chatgpt, "auth_mode", lambda *_a, **_kw: "api")
    monkeypatch.delenv("OCR_DLP_ENABLED", raising=False)
    monkeypatch.setenv("OCR_REVIEW_PROGRESS", "false")
    artifacts = repository_artifacts(tmp_path)
    child = (
        "from pathlib import Path\n"
        "from ocr_toolkit import review_runner\n"
        "try:\n"
        "    review_runner.run_evidence_review(Path('loser.json'), Path('loser.log'), [])\n"
        "except review_runner.ReviewRunnerBusy as exc:\n"
        "    print(str(exc))\n"
        "else:\n"
        "    raise SystemExit('concurrent review unexpectedly proceeded')\n"
    )

    def active_review(*_args: object, **_kwargs: object) -> int:
        review_runner.write_pre_execution_status(
            artifacts.pre_execution_status, _previous_pre_execution_status()
        )
        artifacts.bootstrap.write_text("winner", encoding="utf-8")
        artifacts.bootstrap.chmod(0o600)
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(Path(review_runner.__file__).resolve().parents[1])
        completed = subprocess.run(
            [sys.executable, "-c", child],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        assert "another review is already running" in completed.stdout
        assert artifacts.pre_execution_status.exists()
        assert artifacts.bootstrap.read_text(encoding="utf-8") == "winner"
        assert not (tmp_path / "loser.json").exists()
        return 0

    monkeypatch.setattr(review_runner, "_run_evidence_review", active_review)
    assert (
        review_runner.run_evidence_review(tmp_path / "result.json", tmp_path / "stderr.log", [])
        == 0
    )
    assert artifacts.pre_execution_status.exists()
    assert artifacts.review_run_lock.is_file()
    lock_inode = artifacts.review_run_lock.stat().st_ino
    monkeypatch.setattr(review_runner, "_run_evidence_review", lambda *_args, **_kwargs: 0)
    assert review_runner.run_evidence_review(tmp_path / "next.json", tmp_path / "next.log", []) == 0
    assert artifacts.review_run_lock.stat().st_ino == lock_inode
    assert not artifacts.pre_execution_status.exists()


@pytest.mark.parametrize("unsafe_kind", ["symlink", "hardlink", "fifo"])
def test_review_rejects_unsafe_lock_without_clearing_previous_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unsafe_kind: str
) -> None:
    """An unsafe lock name cannot redirect IO or trigger artifact cleanup."""

    monkeypatch.chdir(tmp_path)
    artifacts = repository_artifacts(tmp_path)
    review_runner.prepare_artifact_directory(artifacts)
    review_runner.write_pre_execution_status(
        artifacts.pre_execution_status, _previous_pre_execution_status()
    )
    outside = tmp_path / "outside"
    outside.write_text("unchanged", encoding="utf-8")
    if unsafe_kind == "symlink":
        artifacts.review_run_lock.symlink_to(outside)
    elif unsafe_kind == "hardlink":
        os.link(outside, artifacts.review_run_lock)
    else:
        os.mkfifo(artifacts.review_run_lock)

    with pytest.raises(
        review_runner.ReviewRunnerNoHandoff, match="private pre-execution state is unsafe"
    ):
        review_runner.run_evidence_review(tmp_path / "result.json", tmp_path / "stderr.log", [])
    assert outside.read_text(encoding="utf-8") == "unchanged"
    assert artifacts.pre_execution_status.exists()


def complete_review_payload(*, tool_calls: dict[str, object]) -> dict[str, object]:
    """Return one complete review whose public signal must survive diagnostics."""

    return {
        "status": "complete",
        "message": "Review completed with one actionable finding.",
        "comments": [
            {
                "path": "src/safe.py",
                "line": 7,
                "content": "Guard the empty collection before indexing it.",
                "severity": "medium",
                "category": "bug",
            }
        ],
        "warnings": [],
        "tool_calls": tool_calls,
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "coverage": {
                "selected": [{"item_id": "synthetic-item"}],
                "completed": [{"item_id": "synthetic-item"}],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }


def _ordinary_review_refs(root: Path, *paths: str) -> tuple[str, str]:
    git(root, "init", "-q")
    for path in paths:
        source = root / path
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("value = 1\n", encoding="utf-8")
    git(root, "add", "--", *paths)
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    for path in paths:
        (root / path).write_text("value = 2\n", encoding="utf-8")
    git(root, "commit", "-qam", "head")
    return base, git(root, "rev-parse", "HEAD")


def _bind_ordinary_native_manifest(
    payload: dict[str, object], projection: GitlinkProjection
) -> dict:
    manifest = payload["manifest"]
    selected = projection.ordinary_diff
    rows = [
        {"item_id": item_id, "path": entry.path, "fingerprint": fingerprint}
        for (item_id, fingerprint), entry in zip(projection.fingerprints, selected, strict=True)
    ]
    manifest["input"] = {
        **native_range_input(projection.plan.base_sha, projection.plan.head_sha),
        "source_artifact_sha256": gitlink_selection_proof(projection, selected)[
            "source_artifact_sha256"
        ],
    }
    manifest["execution"] = {"ocr_version": f"v{review_runner.preflight.RECOMMENDED_OCR_VERSION}"}
    manifest["coverage"].update(selected=rows, completed=rows.copy(), excluded=[])
    return manifest


def enriched_identity() -> review_runner.ReviewIdentity:
    """Return one provider-normalized enriched-review identity."""

    context = normalize_merge_request_context(
        provider="gitlab",
        project_id="7",
        merge_request_iid="9",
        source_sha="a" * 40,
        title="Validate current behavior",
        description="Review the implementation and its tests.",
        labels=["review"],
        source_branch="feature/context",
    )
    return replace(DEFAULT_IDENTITY, context_mode="enriched", context=context)


def configure_enrichment_test(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    provider_acquire: object,
    policy_value: dict[str, object] | None = None,
    ci_acquire: object | None = None,
) -> EvidenceArtifacts:
    """Install only the composition-edge fakes shared by enrichment tests."""

    policy = parse_policy(encoded_policy(policy_value or remediation_policy_value()))
    artifacts = repository_artifacts(tmp_path)
    artifacts.directory.mkdir(mode=0o700)
    monkeypatch.setattr(review_runner, "load_protected_policy", lambda *_args, **_kwargs: policy)
    monkeypatch.setattr(review_runner, "acquire_gitlab_context", provider_acquire)
    if ci_acquire is not None:
        monkeypatch.setattr(review_runner, "acquire_gitlab_ci_outcomes", ci_acquire)
    monkeypatch.delenv("OCR_REVIEW_CONTEXT_ADAPTERS_JSON", raising=False)
    return artifacts


def test_enrichment_admits_provider_neutral_ci_without_approval_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bind a protected same-revision pass without making it suppress or approve findings."""

    policy = ci_policy_value()
    policy.pop("forge_discussions")
    policy.pop("remediation_threads")
    policy["references"] = []
    snapshot = CIOutcomeSnapshot("complete", (ci_outcome(),), 0, 0)
    monkeypatch.setattr(review_runner.time, "time", lambda: 150)
    artifacts = configure_enrichment_test(
        tmp_path,
        monkeypatch,
        provider_acquire=lambda *_args, **_kwargs: None,
        policy_value=policy,
        ci_acquire=lambda *_args, **_kwargs: snapshot,
    )

    context_config, receipt = review_runner._prepare_enrichment(
        enriched_identity(),
        artifacts,
        SimpleNamespace(read_blob=lambda *_args: b""),  # type: ignore[arg-type]
    )

    assert context_config is not None and receipt is not None
    assert receipt.completeness == {"forge:ci_outcomes": "complete"}
    assert receipt.required_degraded is False
    assert receipt.mutable_admitted is False
    assert receipt.bootstrap_hints == {"required_passed": 1}
    assert not {
        "functional-tests",
        "src/",
        "tests/",
        "passed",
        "required",
        "reviewed_head",
        "declared",
        "same_revision_pipeline",
    } & set(receipt.forbidden_publication)
    payload = {
        "status": "complete",
        "comments": [{"content": "Update tests/ for the latest change to src/app.py."}],
        "warnings": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "coverage": {
                "selected": [{"item_id": "item-1"}],
                "completed": [{"item_id": "item-1"}],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
        "tool_calls": {
            "total": 1,
            "by_tool": {"ocr_toolkit_evidence": 1},
        },
    }
    projected, publication, filtered = review_runner._publication_projection(
        payload,
        forbidden=receipt.forbidden_sources,
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )
    assert projected is payload
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert filtered is False
    protected = ForbiddenMatcher.compile(
        (*receipt.forbidden_sources, ForbiddenValue("src/", "operator_secret"))
    )
    assert protected.match_details("src/app.py") == ("forbidden", ("operator_secret",))
    restored = ContextStore.read(
        artifacts.context_store,
        expected_run_id=context_config.run_id,
        expected_policy_digest=context_config.policy_digest,
        now=150,
    )
    assert [record.resource_class for record in restored.records] == ["ci_outcome"]
    assert "pipeline_id" not in artifacts.context_store.read_text(encoding="utf-8")


def test_unprotected_enrichment_guard_never_loads_policy_or_acquires_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep protected-policy and provider acquisition unreachable in constrained mode."""

    artifacts = repository_artifacts(tmp_path)
    artifacts.directory.mkdir(mode=0o700)
    artifacts.context_store.write_text("stale", encoding="utf-8")
    identity = replace(
        enriched_identity(),
        context_mode="metadata",
        target_protection="unprotected",
    )
    calls: list[str] = []
    monkeypatch.setattr(
        review_runner,
        "load_protected_policy",
        lambda *_args, **_kwargs: calls.append("policy") or None,
    )
    monkeypatch.setattr(
        review_runner,
        "acquire_gitlab_context",
        lambda *_args, **_kwargs: calls.append("gitlab") or None,
    )
    monkeypatch.delenv("OCR_REVIEW_CONTEXT_ADAPTERS_JSON", raising=False)

    assert review_runner._prepare_enrichment(
        identity,
        artifacts,
        SimpleNamespace(),  # type: ignore[arg-type]
    ) == (None, None)
    assert calls == []
    assert not artifacts.context_store.exists()


def test_optional_ci_record_rejection_does_not_degrade_required_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep malformed optional CI evidence visible without treating it as required."""

    policy = ci_policy_value()
    policy.pop("forge_discussions")
    policy.pop("remediation_threads")
    policy["references"] = []
    snapshot = CIOutcomeSnapshot("complete", (ci_outcome(),), 0, 0)
    monkeypatch.setattr(review_runner.time, "time", lambda: 150)
    monkeypatch.setattr(review_runner, "prepare_ci_outcome_records", lambda *_args, **_kwargs: ())
    artifacts = configure_enrichment_test(
        tmp_path,
        monkeypatch,
        provider_acquire=lambda *_args, **_kwargs: None,
        policy_value=policy,
        ci_acquire=lambda *_args, **_kwargs: snapshot,
    )

    _context_config, receipt = review_runner._prepare_enrichment(
        enriched_identity(),
        artifacts,
        SimpleNamespace(read_blob=lambda *_args: b""),  # type: ignore[arg-type]
    )

    assert receipt is not None
    assert receipt.completeness == {"forge:ci_outcomes": "partial"}
    assert receipt.degradation_counts["invalid"] == 1
    assert receipt.required_degraded is False


def test_default_termination_signal_is_translated_for_cleanup() -> None:
    previous = review_runner._install_termination_handlers()
    try:
        handler = signal.getsignal(signal.SIGTERM)
        assert callable(handler)
        with pytest.raises(review_runner.ReviewRunnerError, match="interrupted by signal"):
            handler(signal.SIGTERM, None)
    finally:
        review_runner._restore_termination_handlers(previous)


@pytest.mark.parametrize(
    ("anchor_state", "completeness"),
    tuple(product(("current", "outdated"), ("complete", "partial"))),
)
def test_enrichment_composes_one_provider_snapshot_without_remediation_reference_discovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    anchor_state: str,
    completeness: str,
) -> None:
    monkeypatch.setattr(review_runner.time, "time", lambda: 150)
    identity = enriched_identity()
    discussion = SimpleNamespace(
        thread=0,
        reply=0,
        author_class="user",
        author_pseudonym="actor-0123456789abcdef",
        body="Investigate DEMO-7 before merge.",
        created_at=100,
        updated_at=110,
        resolved=False,
        outdated=False,
        anchor={"path": "src/review.py", "line": 8},
        version="110",
        digest="c" * 64,
    )
    remediation_reply = SimpleNamespace(
        order=0,
        author_class="user",
        author_pseudonym="actor-fedcba9876543210",
        body="DEMO-99 is claimed to be fixed; verify the current code.",
        created_at=120,
        updated_at=130,
    )
    remediation = SimpleNamespace(
        root_author_pseudonym="actor-0123456789abcdef",
        root_body="Finding DEMO-99: validate the command before execution.",
        anchor_state=anchor_state,
        replies=(remediation_reply,),
        completeness=completeness,
        resolved_count=0,
        outdated_count=int(anchor_state == "outdated"),
        version="130",
        digest="d" * 64,
    )
    snapshot = SimpleNamespace(
        discussions=SimpleNamespace(state="complete", records=(discussion,)),
        remediation_threads=SimpleNamespace(state="complete", records=(remediation,)),
    )
    calls = 0

    def acquire(*_args: object, **_kwargs: object) -> SimpleNamespace:
        nonlocal calls
        calls += 1
        return snapshot

    policy_value = remediation_policy_value()
    policy_value["remediation_threads"]["include_outdated"] = True  # type: ignore[index]
    artifacts = configure_enrichment_test(
        tmp_path,
        monkeypatch,
        provider_acquire=acquire,
        policy_value=policy_value,
    )

    context_config, receipt = review_runner._prepare_enrichment(
        identity,
        artifacts,
        SimpleNamespace(read_blob=lambda *_args: b""),  # type: ignore[arg-type]
    )

    assert calls == 1
    assert context_config is not None and receipt is not None
    assert receipt.history_threads is receipt.history_bot_id is receipt.history_policy is None
    assert receipt.history_run_id is receipt.history_omitted is None and not receipt.history_checks
    assert receipt.mutable_admitted is True
    assert receipt.required_degraded is True
    assert receipt.completeness["legacy:references"] == "unavailable"
    restored = ContextStore.read(
        artifacts.context_store,
        expected_run_id=context_config.run_id,
        expected_policy_digest=context_config.policy_digest,
        now=150,
    )
    assert [record.resource_class for record in restored.records] == [
        "issue",
        "remediation_thread",
    ]
    assert review_runner._remediation_mutable_admitted(restored.records) is True
    assert not {"current", "outdated", "complete", "partial", "user"} & set(
        receipt.forbidden_publication
    )
    assert remediation.root_body in receipt.forbidden_publication
    assert remediation_reply.body in receipt.forbidden_publication
    assert remediation.root_author_pseudonym in receipt.forbidden_publication
    matcher = ForbiddenMatcher.compile(receipt.forbidden_sources)
    comments, omitted, fields = review_runner._safe_publication_comments(
        [
            {
                "content": "Validate user input in the current implementation.",
                "existing_code": "concurrent_requests = 4",
            },
            {"content": "Validate generated output.", "existing_code": remediation.root_body},
            {"content": remediation.root_body},
        ],
        budgets=TextBudgets(2_000, 8_000, 30),
        matcher=matcher,
    )
    assert comments == [
        {
            "content": "Validate user input in the current implementation.",
            "existing_code": "concurrent_requests = 4",
        },
        {"content": "Validate generated output."},
    ]
    assert (omitted, fields) == (1, 2)
    assert ForbiddenMatcher.compile(
        (*receipt.forbidden_sources, ForbiddenValue("current", "operator_secret"))
    ).matches("Validate the current implementation.")
    assert (
        review_runner._remediation_mutable_admitted(
            tuple(record for record in restored.records if record.resource_class == "issue")
        )
        is False
    )
    serialized = artifacts.context_store.read_text(encoding="utf-8")
    assert "DEMO-7" in serialized
    assert "DEMO-99" in serialized
    assert "gitlab" in serialized
    assert "must-not-survive" not in serialized


def test_enrichment_dlp_rejection_cannot_make_approval_eligible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identity = enriched_identity()
    snapshot = SimpleNamespace(
        discussions=SimpleNamespace(
            state="partial",
            records=(),
            omitted=1,
            dlp_rejected=1,
        ),
        remediation_threads=SimpleNamespace(state="complete", records=()),
    )
    artifacts = configure_enrichment_test(
        tmp_path,
        monkeypatch,
        provider_acquire=lambda *_args, **_kwargs: snapshot,
    )

    _context_config, receipt = review_runner._prepare_enrichment(
        identity,
        artifacts,
        SimpleNamespace(read_blob=lambda *_args: b""),  # type: ignore[arg-type]
    )

    assert receipt is not None
    assert receipt.required_degraded is True
    assert receipt.mutable_admitted is False
    assert receipt.completeness["forge:gitlab_discussions"] == "partial"
    assert receipt.degradation_counts == {"invalid": 1, "limit": 0, "unavailable": 1}


def test_safe_mr_and_enrichment_data_preserve_auto_approval_but_remediation_does_not() -> None:
    """Keep safe MR context approval-neutral and remediation comment-only."""

    identity = replace(enriched_identity(), ci_job_id="11")
    payload: dict[str, object] = {
        "status": "complete",
        "comments": [],
        "warnings": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "coverage": {
                "selected": [{"item_id": "item-1"}],
                "completed": [{"item_id": "item-1"}],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
        "tool_calls": {
            "total": 3,
            "by_tool": {
                "ocr_toolkit_evidence": 1,
                "context_list": 1,
                "context_get": 1,
            },
        },
    }
    composition = MCPComposition(
        payload={},
        capabilities=(
            MCPCapability(
                "ocr_toolkit_evidence",
                (
                    "ocr_toolkit_evidence",
                    "ocr_toolkit_evidence_search",
                    "ocr_toolkit_evidence_coverage",
                    "context_list",
                    "context_get",
                ),
                True,
            ),
        ),
        external_servers=(),
        secret_values=(),
    )
    safe_enrichment = review_runner.EnrichmentReceipt(
        policy_digest="c" * 64,
        completeness={
            "forge:ci_outcomes": "complete",
            "forge:gitlab_discussions": "complete",
            "reference:tracker:engineering:issue": "complete",
        },
        degradation_counts={"invalid": 0, "limit": 0, "unavailable": 0},
        required_degraded=False,
        mutable_admitted=False,
        forbidden_publication=(
            "Validate current behavior",
            "Review the implementation and its tests.",
        ),
        bootstrap_hints={"required_passed": 1},
    )

    metadata = review_runner._review_receipt(
        payload,
        composition,
        identity,
        safe_enrichment,
        SUMMARY_ACTION_COUNTS,
        review_range=ReviewRange("c" * 40, "a" * 40),
    )
    metadata["schema_version"] = ocr_result.TOOLKIT_RESULT_SCHEMA_VERSION
    metadata["tool_execution"] = {
        "state": "absent",
        "failed": None,
        "read_misses": None,
        "read_miss_breakdown": None,
    }
    complete_coverage = {
        "schema_version": "ocr.review-coverage/v1",
        "state": "complete",
        "changed": 1,
        "selected": 1,
        "excluded": 0,
        "exclusion_reasons": dict.fromkeys(EXCLUSION_REASONS, 0),
        "selection_sha256": "e" * 64,
    }
    metadata["review_coverage"] = complete_coverage
    metadata["publication"] = {"schema": "ocr.publication/v2", "state": "passed"}
    eligible = approval.evaluate_approval_policy(
        settings.BooleanSetting(True),
        parse_result_outcome(payload),
        [],
        [],
        0,
        metadata,
    )

    assert eligible.eligible is True
    assert metadata["review"]["ci_job_id"] == "11"  # type: ignore[index]
    assert metadata["context"]["per_source"] == safe_enrichment.completeness  # type: ignore[index]
    assert metadata["context"]["tool_usage"] == {  # type: ignore[index]
        "context_get": 1,
        "context_list": 1,
    }
    assert "Validate current behavior" not in repr(metadata)
    assert "Review the implementation and its tests." not in repr(metadata)

    for changed, expected_reason in (
        (replace(safe_enrichment, mutable_admitted=True), "mutable review context was admitted"),
        (
            replace(safe_enrichment, required_degraded=True),
            "the selected review context was degraded",
        ),
    ):
        blocked = review_runner._review_receipt(
            payload,
            composition,
            identity,
            changed,
            SUMMARY_ACTION_COUNTS,
            review_range=ReviewRange("c" * 40, "a" * 40),
        )
        blocked["schema_version"] = ocr_result.TOOLKIT_RESULT_SCHEMA_VERSION
        blocked["tool_execution"] = metadata["tool_execution"]
        blocked["review_coverage"] = complete_coverage
        blocked["publication"] = {"schema": "ocr.publication/v2", "state": "passed"}
        decision = approval.evaluate_approval_policy(
            settings.BooleanSetting(True),
            parse_result_outcome(payload),
            [],
            [],
            0,
            blocked,
        )
        assert decision.eligible is False
        assert decision.result.reason == expected_reason


def test_combined_context_budget_counts_nested_remediation_text() -> None:
    """Charge nested remediation text against the combined context budget."""

    from ocr_toolkit.context.policy import parse_policy
    from tests.test_context_policy import encoded_policy, remediation_policy_value
    from tests.test_context_store import remediation_pending

    policy = parse_policy(encoded_policy(remediation_policy_value()))
    policy = replace(
        policy,
        budgets=replace(policy.budgets, max_chars=32, max_bytes=64, max_lines=10),
    )
    record = remediation_pending()

    admitted, limited = review_runner._bounded_combined_records([record], policy)

    assert admitted == []
    assert limited == {record.source}


def test_evidence_mcp_self_query_exercises_all_read_actions() -> None:
    """Fail preflight unless summary, list, and stable-ID get share one store."""

    sha = "a" * 40
    record = EvidenceRecord(
        kind="repository.manifest",
        value={"path": "pyproject.toml"},
        source_path="pyproject.toml",
        ref=RefRole.HEAD,
        commit_sha=sha,
        component="python",
        provenance="test",
    )
    store = EvidenceStore()
    assert store.add(record)
    store.head = EvidenceSnapshot(RefRole.HEAD, sha, (record,))
    actions: list[str] = []
    real_call = review_runner.call_tool

    def record_call(store: EvidenceStore, arguments: dict[str, object]) -> dict[str, object]:
        actions.append(str(arguments.get("action")))
        return real_call(store, arguments)

    with patched_attr(review_runner, "call_tool", record_call):
        review_runner._verify_evidence_mcp(store)

    assert actions == ["summary", "list", "get"]


def test_evidence_mcp_self_query_rejects_invalid_list_envelope() -> None:
    """Treat malformed internal MCP responses as a preflight failure."""

    store = EvidenceStore()

    def call(_store: EvidenceStore, arguments: object) -> dict[str, object]:
        action = arguments.get("action") if isinstance(arguments, dict) else None
        if action == "summary":
            return {"isError": False}
        return {"isError": False, "content": [{"text": json.dumps({"records": {}})}]}

    with (
        patched_attr(review_runner, "call_tool", call),
        pytest.raises(review_runner.ReviewRunnerError, match="invalid records"),
    ):
        review_runner._verify_evidence_mcp(store)


def test_evidence_mcp_self_query_does_not_satisfy_model_usage(tmp_path: Path) -> None:
    """A successful toolkit preflight query cannot synthesize a model tool call."""

    store = EvidenceStore()
    review_runner._verify_evidence_mcp(store)
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps({"status": "success", "tool_calls": {"total": 0, "by_tool": {}}}),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="required evidence use"):
        review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY)


def test_ocr_result_requires_builtin_mcp_usage_for_completed_review(tmp_path: Path) -> None:
    """Accept proven built-in usage and reject a completed review without it."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 2, "by_tool": {"ocr_toolkit_evidence": 2}},
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    counts = action_counts(list=1)
    assert review_runner._record_ocr_result_mcp_usage(
        result, composition, DEFAULT_IDENTITY, evidence_action_counts=counts
    ) == {"ocr_toolkit_evidence": 2}
    assert json.loads(result.read_text(encoding="utf-8"))["_ocr_toolkit"] == {
        "schema_version": 13,
        "range": {
            "schema": "ocr.review-range/v1",
            "state": "unverified",
            "base_sha": None,
            "head_sha": None,
            "exact_range": None,
        },
        "diagram": {
            "schema": "ocr.review-diagram/v1",
            "mode": "off",
            "state": "disabled",
            "reason": "none",
            "calls": 0,
            "failed_calls": 0,
            "submission": None,
        },
        "review": {
            "source_sha": "a" * 40,
            "diff_base_sha": "c" * 40,
            "diff_start_sha": "d" * 40,
            "diff_head_sha": "a" * 40,
            "diff_version_id": 7,
            "project_id": "1",
            "merge_request_iid": "2",
            "target_branch": "main",
            "policy_sha": "b" * 40,
            "target_sha": "b" * 40,
            "target_protection": "protected",
            "policy_project_id": "1",
            "policy_branch": "main",
            "policy_protection": "protected",
            "protection_mode": "auto",
            "mr_author_id": 41,
        },
        "context": {
            "mode": "off",
            "state": "disabled",
            "classes": [],
            "policy_digest": None,
            "per_source": {},
            "degradation_counts": {"invalid": 0, "limit": 0, "unavailable": 0},
            "required_degraded": False,
            "mutable_admitted": False,
            "legacy_policy": False,
            "tool_usage": {"context_get": 0, "context_list": 0},
        },
        "mcp": {
            "federation": None,
            "capabilities": [
                {
                    "server": "ocr_toolkit_evidence",
                    "transport": "builtin",
                    "tools": list(BUILTIN_EVIDENCE_TOOLS),
                }
            ],
            "usage": {"ocr_toolkit_evidence": 2},
        },
        "evidence": {
            "mandatory": True,
            "used": True,
            "calls": 2,
            "actions": {"state": "verified", **counts},
        },
        "dlp": {"enabled": True},
        "publication": {"schema": "ocr.publication/v2", "state": "passed"},
        "tool_execution": {"state": "absent", "failed": None},
        "cleanup": {"result": "passed"},
    }

    result.write_text(
        json.dumps({"status": "success", "tool_calls": {"total": 1, "by_tool": {"file_read": 1}}}),
        encoding="utf-8",
    )
    with pytest.raises(review_runner.ReviewRunnerError, match="required evidence use"):
        review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY)


def test_evidence_action_attribution_fails_before_publication_without_exact_reconciliation(
    tmp_path: Path,
) -> None:
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    cases = (
        ("mismatch", {"summary": 1, "list": 0, "get": 0, "search": 0, "coverage": 0}),
        ("missing", None),
        ("incomplete", {"summary": 1}),
        (
            "type-confused",
            {"summary": True, "list": 1, "get": 0, "search": 0, "coverage": 0},
        ),
    )
    for name, counts in cases:
        result = tmp_path / f"case-{name}.json"
        raw = json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 2, "by_tool": {"ocr_toolkit_evidence": 2}},
            }
        )
        result.write_text(raw, encoding="utf-8")
        with pytest.raises(review_runner.ReviewRunnerError, match="action attribution"):
            review_runner._record_ocr_result_mcp_usage(
                result,
                composition,
                DEFAULT_IDENTITY,
                evidence_action_counts=counts,
            )
        assert not result.exists()


def test_evidence_action_attribution_failure_is_advisory_independent(tmp_path: Path) -> None:
    """Discover receipt failure before an optional toolkit advisory can be attached."""

    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    for advisory in (
        None,
        ocr_result.background_recommended_advisory(actual=2_100, recommended=2_000),
    ):
        result = tmp_path / f"result-{advisory is not None}.json"
        result.write_text(
            json.dumps(
                {
                    "status": "success",
                    "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                }
            ),
            encoding="utf-8",
        )

        with pytest.raises(review_runner.ReviewRunnerError, match="action attribution"):
            review_runner._finalize_ocr_result(
                result,
                composition,
                replace(DEFAULT_IDENTITY, mr_author_id=41),
                None,
                forbidden=(),
                toolkit_advisory=advisory,
            )

        assert not result.exists()


def test_generated_mr_receipt_is_validated_before_atomic_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Do not let a producer-side receipt regression become a posting-time surprise."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    monkeypatch.setattr(review_runner, "toolkit_receipt_is_valid", lambda _receipt: False)

    with pytest.raises(review_runner.ReviewRunnerError, match="invalid review receipt"):
        review_runner._finalize_ocr_result(
            result,
            composition,
            replace(DEFAULT_IDENTITY, mr_author_id=41),
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
        )

    assert not result.exists()


@pytest.mark.parametrize(
    "diagnostics",
    [
        {"failure": 1},
        {"failure": True, "failure_by_tool": {}, "failure_details": []},
        {"failure": -1, "failure_by_tool": {}, "failure_details": []},
        {
            "failure": 1,
            "failure_by_tool": {"file_read": 1},
            "failure_details": [
                {
                    "tool_call_number": 2,
                    "tool_name": "file_read",
                    "error": "Unavailable",
                    "arguments": {},
                }
            ],
        },
        {
            "failure": 1,
            "failure_by_tool": {"file_read": 1},
            "failure_details": [
                {
                    "tool_call_number": 2,
                    "tool_name": "file_read",
                    "error": "Unavailable",
                    "arguments": "x" * 32_769,
                }
            ],
        },
        {
            "failure": 1,
            "failure_by_tool": {"file_read": 1},
            "failure_details": [],
        },
        {
            "failure": 1,
            "failure_by_tool": {"unknown_tool": 1},
            "failure_details": [
                {"tool_call_number": 2, "tool_name": "unknown_tool", "error": "failure"}
            ],
        },
        {
            "failure": 1,
            "failure_by_tool": {"file_read": 1},
            "failure_details": [
                {
                    "tool_call_number": 99,
                    "tool_name": "file_read",
                    "error": "failure",
                }
            ],
        },
    ],
)
def test_additive_failure_diagnostics_cannot_discard_a_valid_review_signal(
    tmp_path: Path,
    diagnostics: dict[str, object],
) -> None:
    """Keep findings postable when only OCR's additive diagnostics are malformed."""

    result = tmp_path / "result.json"
    payload = complete_review_payload(
        tool_calls={
            "total": 2,
            "by_tool": {"ocr_toolkit_evidence": 1, "file_read": 1},
            **diagnostics,
        }
    )
    result.write_text(json.dumps(payload), encoding="utf-8")
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    operator_log = io.StringIO()

    with redirect_stderr(operator_log):
        _usage, filtered, publication = review_runner._finalize_ocr_result(
            result,
            composition,
            DEFAULT_IDENTITY,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
        )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert filtered is False
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert persisted["status"] == "complete"
    assert persisted["comments"] == payload["comments"]
    assert persisted["manifest"] == payload["manifest"]
    assert persisted["tool_calls"] == {
        "total": 2,
        "by_tool": {"file_read": 1, "ocr_toolkit_evidence": 1},
    }
    receipt = persisted[ocr_result.TOOLKIT_RESULT_KEY]
    assert approval.toolkit_receipt_is_valid(receipt)
    assert receipt["tool_execution"] == {"state": "invalid", "failed": None}
    assert "authoritative review result retained" in operator_log.getvalue()


def test_valid_failure_details_are_console_only_and_keep_the_review_postable(
    tmp_path: Path,
) -> None:
    """Publish findings while retaining only a safe aggregate failed-call status."""

    result = tmp_path / "result.json"
    secret = "synthetic-provider-token-123456"
    payload = complete_review_payload(
        tool_calls={
            "total": 2,
            "by_tool": {"ocr_toolkit_evidence": 1, "file_read": 1},
            "failure": 1,
            "failure_by_tool": {"file_read": 1},
            "failure_details": [
                {
                    "tool_call_number": 2,
                    "tool_name": "file_read",
                    "file_path": "src/private\npath.py\x1b[31m",
                    "error": f"Authorization: Bearer {secret}\n/merge\x1b[2J timeout",
                }
            ],
        }
    )
    result.write_text(json.dumps(payload), encoding="utf-8")
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    operator_log = io.StringIO()

    with patched_env(OCR_LLM_TOKEN=secret), redirect_stderr(operator_log):
        _usage, filtered, publication = review_runner._finalize_ocr_result(
            result,
            composition,
            DEFAULT_IDENTITY,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(secret,),
        )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    serialized = result.read_text(encoding="utf-8")
    assert filtered is False
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert persisted["comments"] == payload["comments"]
    assert persisted["tool_calls"] == {
        "total": 2,
        "by_tool": {"file_read": 1, "ocr_toolkit_evidence": 1},
        "failure": 1,
    }
    receipt = persisted[ocr_result.TOOLKIT_RESULT_KEY]
    assert approval.toolkit_receipt_is_valid(receipt)
    assert receipt["tool_execution"] == {"state": "verified", "failed": 1}
    for private_value in (secret, "failure_details", "failure_by_tool", "/merge", "\x1b"):
        assert private_value not in serialized
    diagnostics = operator_log.getvalue()
    assert diagnostics.count("\n") == 2
    assert "call=2 tool=file_read path=src/private path.py" in diagnostics
    assert "Authorization: ***" in diagnostics
    assert secret not in diagnostics
    assert "\x1b" not in diagnostics


@pytest.mark.parametrize("problem", ("none", "wrong-total", "duplicate-failure"))
def test_read_miss_counts_require_consistent_additive_telemetry(problem: str, monkeypatch) -> None:
    """Reject contradictory tool counts before attributing a native read miss."""

    head = "b" * 40
    counts = {
        "total": 4 if problem == "wrong-total" else 3,
        "by_tool": {"file_read": 3},
        "failure": 3,
        "failure_by_tool": {"file_read": 3},
        "failure_details": [
            {
                "tool_call_number": 1,
                "tool_name": "file_read",
                "arguments": '{"file_path":"missing.py"}',
                "error": f'file "missing.py" does not exist in revision {head}.',
            },
            {
                "tool_call_number": 1 if problem == "duplicate-failure" else 2,
                "tool_name": "file_read",
                "arguments": '{"file_path":"present.py","start_line":8,"end_line":9}',
                "error": 'file "present.py" has only 3 lines, requested range 8-9',
            },
            {"tool_call_number": 3, "tool_name": "file_read", "error": "another failure"},
        ],
    }
    failures = review_runner._tool_failure_telemetry(
        counts, native_version="1.15.0", review_range=ReviewRange("a" * 40, head)
    )
    assert failures.valid is (problem != "duplicate-failure")
    assert (failures.missing_file, failures.past_end) == ((1, 1) if problem == "none" else (0, 0))
    if problem == "none":
        assert failures.failed == 3
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
        assert (
            "- OCR read misses: 2 (missing file 1, past end 1)"
            in review_runner._render_tool_failure_diagnostics(failures)
        )
        assert any(
            "one exact repository-relative path" in line
            for line in review_runner._render_tool_failure_diagnostics(failures)
        )
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "Russian")
        assert any(
            "Пропуски чтения OCR: 2" in line
            for line in review_runner._render_tool_failure_diagnostics(failures)
        )


@pytest.mark.parametrize("public_case", ["clean", "finding", "filtered", "warning", "partial"])
@pytest.mark.parametrize(
    "arguments",
    [
        "",
        '{"value":"private-argument-canary"}',
        "person@example.invalid\x00\t\u202e",
        "😀" * 32_768,
    ],
    ids=["empty", "private-value", "controls-pii", "utf8-limit"],
)
@pytest.mark.usefixtures("fresh_auto_approve")
def test_private_failure_arguments_preserve_finalized_signal_and_gitlab_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, public_case: str, arguments: str
) -> None:
    """Drop opaque arguments before DLP and preserve the complete posting projection."""

    root = tmp_path / "checkout"
    root.mkdir()
    base, head = _ordinary_review_refs(root, "src/safe.py", "src/second.py")
    monkeypatch.chdir(root)
    reader = GitRepositoryReader(root)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    selected = projection.ordinary_diff
    identity = replace(DEFAULT_IDENTITY, source_sha=head, diff_head_sha=head, diff_base_sha=base)
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    notes: list[str] = []
    monkeypatch.setattr(
        workflow, "collect_previous_bot_comment_refs", lambda _: snapshot.BotCommentRefs()
    )
    monkeypatch.setattr(
        workflow,
        "current_merge_request_lifecycle",
        lambda *_args: workflow.GitLabMergeRequestLifecycle("1", "2", head, "opened"),
    )
    monkeypatch.setattr(workflow, "get_diff_refs", lambda _: None)
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_args: None)
    monkeypatch.setattr(
        workflow,
        "post_review_discussion",
        lambda *_args, **kwargs: notes.append(kwargs["body"]) or gitlab.GitLabWriteResult("posted"),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda _c, title, body, _t: notes.append(title + body) or {"id": len(notes)},
    )
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_: True)
    monkeypatch.setattr(workflow, "delete_previous_bot_comments_if_collected", lambda *_: None)
    monkeypatch.setattr(workflow.secrets, "token_hex", lambda _: "a" * 32)
    outputs = []
    for include_arguments in (False, True):
        detail = {"tool_call_number": 2, "tool_name": "file_read", "error": "Unavailable"}
        if include_arguments:
            detail["arguments"] = arguments
        payload = complete_review_payload(
            tool_calls={
                "total": 2,
                "by_tool": {"ocr_toolkit_evidence": 1, "file_read": 1},
                "failure": 1,
                "failure_by_tool": {"file_read": 1},
                "failure_details": [detail],
            }
        )
        payload["token_usage"] = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
        manifest = _bind_ordinary_native_manifest(payload, projection)
        coverage = manifest["coverage"]
        if public_case == "clean":
            payload["comments"] = []
        elif public_case == "filtered":
            payload["comments"][0]["content"] = "Contact person@example.invalid"
        elif public_case == "warning":
            payload["warnings"] = [
                {"type": "comment_args_repaired", "message": "Repaired serialized comments"}
            ]
        elif public_case == "partial":
            manifest["terminal_state"] = "partial"
            unfinished = coverage["completed"].pop()
            coverage["failed"].append(
                {**unfinished, "classification": "provider", "reason": "Unavailable"}
            )
            payload["status"] = "partial"
        result = tmp_path / f"result-{include_arguments}.json"
        result.write_text(json.dumps(payload), encoding="utf-8")
        log = io.StringIO()
        with redirect_stderr(log):
            _, filtered, publication = review_runner._finalize_ocr_result(
                result,
                composition,
                identity,
                None,
                SUMMARY_ACTION_COUNTS,
                forbidden=("private-argument-canary",),
                projection=projection,
                selected_diff=selected,
            )
        persisted = json.loads(result.read_text(encoding="utf-8"))
        serialized = result.read_text(encoding="utf-8")
        notes.clear()
        with patched_env(OCR_AUTO_APPROVE="false"):
            assert workflow.post_results(gitlab_config(), persisted) == 0
        assert notes and "Technical details" in notes[-1]
        assert "private-argument-canary" not in serialized + log.getvalue() + "".join(notes)
        assert "failure_details" not in serialized
        assert filtered is (public_case == "filtered")
        outputs.append((serialized, publication, log.getvalue(), list(notes)))
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize(
    "arguments",
    [None, [], {}, 1, True, "x" * 32_769, "\ud800"],
    ids=["null", "array", "object", "integer", "bool", "oversized", "surrogate"],
)
def test_invalid_private_failure_arguments_are_only_diagnostic_degradation(
    arguments: object,
) -> None:
    """Reject malformed or oversized private data without raising from the parser."""

    telemetry = review_runner._tool_failure_telemetry(
        {
            "total": 1,
            "by_tool": {"file_read": 1},
            "failure": 1,
            "failure_by_tool": {"file_read": 1},
            "failure_details": [
                {
                    "tool_call_number": 1,
                    "tool_name": "file_read",
                    "error": "Unavailable",
                    "arguments": arguments,
                }
            ],
        }
    )
    assert telemetry.present and not telemetry.valid
    assert telemetry.details == ()


def test_local_review_also_keeps_signal_when_failure_diagnostics_are_malformed(
    tmp_path: Path,
) -> None:
    """Apply the signal-preservation invariant independently of provider mode."""

    result = tmp_path / "result.json"
    payload = complete_review_payload(
        tool_calls={
            "total": 1,
            "by_tool": {"ocr_toolkit_evidence": 1},
            "failure": "unknown",
            "failure_by_tool": {"ocr_toolkit_evidence": 1},
            "failure_details": {"error": "not a list"},
        }
    )
    result.write_text(json.dumps(payload), encoding="utf-8")
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    review_runner._finalize_ocr_result(
        result,
        composition,
        LOCAL_IDENTITY,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
    )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert persisted["comments"] == payload["comments"]
    assert persisted["manifest"] == payload["manifest"]
    assert persisted["tool_calls"] == {
        "total": 1,
        "by_tool": {"ocr_toolkit_evidence": 1},
    }
    assert ocr_result.TOOLKIT_RESULT_KEY not in persisted


def test_ocr_failure_diagnostic_conflict_does_not_override_completed_evidence(
    tmp_path: Path,
) -> None:
    """Prefer the toolkit-owned completion receipt over contradictory OCR diagnostics."""

    result = tmp_path / "result.json"
    payload = complete_review_payload(
        tool_calls={
            "total": 1,
            "by_tool": {"ocr_toolkit_evidence": 1},
            "failure": 1,
            "failure_by_tool": {"ocr_toolkit_evidence": 1},
            "failure_details": [
                {
                    "tool_call_number": 1,
                    "tool_name": "ocr_toolkit_evidence",
                    "error": "upstream classified the completed call as failed",
                }
            ],
        }
    )
    result.write_text(json.dumps(payload), encoding="utf-8")
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    review_runner._finalize_ocr_result(
        result,
        composition,
        DEFAULT_IDENTITY,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
    )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert persisted["comments"] == payload["comments"]
    receipt = persisted[ocr_result.TOOLKIT_RESULT_KEY]
    assert receipt["evidence"]["used"] is True
    assert receipt["tool_execution"] == {"state": "conflicting", "failed": None}
    assert approval.toolkit_receipt_is_valid(receipt)


def test_local_finalization_uses_direct_posting_without_a_provider_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A local review must not invent GitLab protection while remaining postable."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "complete",
                "comments": [],
                "warnings": [],
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "complete",
                    "coverage": {
                        "selected": [{"item_id": "synthetic-item"}],
                        "completed": [{"item_id": "synthetic-item"}],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    assert review_runner._record_ocr_result_mcp_usage(
        result,
        composition,
        LOCAL_IDENTITY,
        evidence_action_counts=SUMMARY_ACTION_COUNTS,
    ) == {"ocr_toolkit_evidence": 1}
    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert "_ocr_toolkit" not in persisted
    assert "_ocr_toolkit_advisory" not in persisted

    notes: list[str] = []
    monkeypatch.setattr(
        workflow,
        "collect_previous_bot_comment_refs",
        lambda _config: snapshot.BotCommentRefs(),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda _config, _title, body, _transaction: notes.append(body) or {"id": 1},
    )
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
    monkeypatch.setattr(
        workflow,
        "delete_previous_bot_comments_if_collected",
        lambda *_args: None,
    )

    assert workflow.post_results(gitlab_config(), persisted) == 0
    assert len(notes) == 1
    assert "Review complete — no findings" in notes[0]
    assert "verified MCP calls" not in notes[0]


@pytest.mark.parametrize(
    "identity",
    [
        replace(LOCAL_IDENTITY, mr_author_id=41),
        replace(LOCAL_IDENTITY, target_protection="unknown"),
    ],
)
def test_non_provider_identity_cannot_emit_receipt_metadata(
    tmp_path: Path,
    identity: review_runner.ReviewIdentity,
) -> None:
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="invalid review identity"):
        review_runner._finalize_ocr_result(
            result,
            composition,
            identity,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
        )

    assert not result.exists()


def test_evidence_action_receipt_reconciles_each_fixed_tool_independently(
    tmp_path: Path,
) -> None:
    """Bind search and coverage counts to their exact OCR by-tool identities."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {
                    "total": 5,
                    "by_tool": {
                        "ocr_toolkit_evidence": 3,
                        "ocr_toolkit_evidence_search": 1,
                        "ocr_toolkit_evidence_coverage": 1,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    counts = action_counts(list=1, get=1, search=1, coverage=1)

    usage = review_runner._record_ocr_result_mcp_usage(
        result,
        composition,
        DEFAULT_IDENTITY,
        evidence_action_counts=counts,
    )
    receipt = json.loads(result.read_text(encoding="utf-8"))["_ocr_toolkit"]

    assert usage == {"ocr_toolkit_evidence": 5}
    assert receipt["evidence"] == {
        "mandatory": True,
        "used": True,
        "calls": 5,
        "actions": {"state": "verified", **counts},
    }


def test_failed_attempts_reconcile_without_impersonating_completed_evidence(
    tmp_path: Path,
) -> None:
    """Accept OCR attempt telemetry while retaining successful-use authority separately."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {
                    "total": 5,
                    "by_tool": {
                        "ocr_toolkit_evidence": 3,
                        "ocr_toolkit_evidence_search": 1,
                        "ocr_toolkit_evidence_coverage": 1,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    counts = action_counts(
        get=1,
        search=1,
        coverage=1,
        unattributed=1,
        completed={"summary": 1, "list": 0, "get": 0, "search": 0, "coverage": 0},
    )

    review_runner._record_ocr_result_mcp_usage(
        result,
        composition,
        DEFAULT_IDENTITY,
        evidence_action_counts=counts,
    )
    evidence = json.loads(result.read_text(encoding="utf-8"))["_ocr_toolkit"]["evidence"]

    assert evidence == {
        "mandatory": True,
        "used": True,
        "calls": 5,
        "actions": {"state": "verified", **counts},
    }


def test_ocr_preparse_attempts_become_unattributed_without_success_authority(
    tmp_path: Path,
) -> None:
    """Model OCR's counter-before-argument-parse boundary exactly."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {
                    "total": 5,
                    "by_tool": {
                        "ocr_toolkit_evidence": 3,
                        "ocr_toolkit_evidence_search": 1,
                        "ocr_toolkit_evidence_coverage": 1,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    received = action_counts(
        completed={"summary": 1, "list": 0, "get": 0, "search": 0, "coverage": 0}
    )

    review_runner._record_ocr_result_mcp_usage(
        result, composition, DEFAULT_IDENTITY, evidence_action_counts=received
    )
    evidence = json.loads(result.read_text(encoding="utf-8"))["_ocr_toolkit"]["evidence"]

    assert evidence["calls"] == 5
    assert evidence["used"] is True
    assert evidence["actions"]["attempted"] == {
        "summary": 1,
        "list": 0,
        "get": 0,
        "search": 0,
        "coverage": 0,
        "unattributed": 4,
    }
    assert evidence["actions"]["completed"] == received["completed"]


def test_mcp_received_attempts_cannot_exceed_ocr_preparse_totals(tmp_path: Path) -> None:
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(
        review_runner.ReviewRunnerError, match="evidence-action-attribution-invalid"
    ):
        review_runner._record_ocr_result_mcp_usage(
            result,
            composition,
            DEFAULT_IDENTITY,
            evidence_action_counts=action_counts(list=1),
        )


def test_evidence_action_reconciliation_exhaustively_covers_small_state_space() -> None:
    """Prove every bounded attempted/completed transition and per-tool residual."""

    named_actions = ("summary", "list", "get", "search", "coverage")
    attempted_actions = (*named_actions, "unattributed")
    accepted = 0
    rejected = 0

    for attempted_values in product(range(2), repeat=len(attempted_actions)):
        attempted = dict(zip(attempted_actions, attempted_values, strict=True))
        ocr_by_tool = {
            "ocr_toolkit_evidence": sum(
                attempted[action] for action in ("summary", "list", "get", "unattributed")
            ),
            "ocr_toolkit_evidence_search": attempted["search"],
            "ocr_toolkit_evidence_coverage": attempted["coverage"],
        }
        for completed_values in product(range(2), repeat=len(named_actions)):
            completed = dict(zip(named_actions, completed_values, strict=True))
            counts = {"attempted": attempted, "completed": completed}
            valid = all(completed[action] <= attempted[action] for action in named_actions)

            if not valid:
                with pytest.raises(ValueError, match="attribution is unavailable"):
                    review_runner.verified_evidence_actions(ocr_by_tool, counts, mandatory=False)
                rejected += 1
                continue

            projected = review_runner.verified_evidence_actions(
                ocr_by_tool, counts, mandatory=False
            )
            assert projected == {"state": "verified", **counts}
            accepted += 1

            if completed["summary"] == 0:
                with pytest.raises(ValueError, match="mandatory evidence summary"):
                    review_runner.verified_evidence_actions(ocr_by_tool, counts, mandatory=True)

    assert accepted == 486
    assert rejected == 1_562

    baseline = action_counts(list=1, get=1, search=1, coverage=1)
    baseline_by_tool = {
        "ocr_toolkit_evidence": 3,
        "ocr_toolkit_evidence_search": 1,
        "ocr_toolkit_evidence_coverage": 1,
    }
    for tool in baseline_by_tool:
        with_residual = {**baseline_by_tool, tool: baseline_by_tool[tool] + 1}
        projected = review_runner.verified_evidence_actions(with_residual, baseline, mandatory=True)
        assert projected["attempted"] == {
            **baseline["attempted"],
            "unattributed": 1,
        }

    for tool in baseline_by_tool:
        too_small = {**baseline_by_tool, tool: baseline_by_tool[tool] - 1}
        with pytest.raises(ValueError, match="does not match OCR tool usage"):
            review_runner.verified_evidence_actions(too_small, baseline, mandatory=True)


def test_failed_summary_attempt_cannot_satisfy_mandatory_evidence(tmp_path: Path) -> None:
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="mandatory evidence summary"):
        review_runner._record_ocr_result_mcp_usage(
            result,
            composition,
            DEFAULT_IDENTITY,
            evidence_action_counts=action_counts(
                completed={
                    "summary": 0,
                    "list": 0,
                    "get": 0,
                    "search": 0,
                    "coverage": 0,
                }
            ),
        )


def test_mandatory_evidence_rejects_available_receipt_without_summary(
    tmp_path: Path,
) -> None:
    """Do not let list/get calls impersonate the mandatory summary action."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {
                    "total": 2,
                    "by_tool": {"ocr_toolkit_evidence": 2},
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="mandatory evidence summary"):
        review_runner._record_ocr_result_mcp_usage(
            result,
            composition,
            DEFAULT_IDENTITY,
            evidence_action_counts=action_counts(summary=0, list=1, get=1),
        )


def test_ocr_result_receipt_blocks_approval_when_mr_context_was_admitted(
    tmp_path: Path,
) -> None:
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    review_runner._record_ocr_result_mcp_usage(
        result,
        composition,
        replace(DEFAULT_IDENTITY, context_mode="metadata"),
        evidence_action_counts=SUMMARY_ACTION_COUNTS,
    )

    assert json.loads(result.read_text(encoding="utf-8"))["_ocr_toolkit"] == {
        "schema_version": 13,
        "range": {
            "schema": "ocr.review-range/v1",
            "state": "unverified",
            "base_sha": None,
            "head_sha": None,
            "exact_range": None,
        },
        "diagram": {
            "schema": "ocr.review-diagram/v1",
            "mode": "off",
            "state": "disabled",
            "reason": "none",
            "calls": 0,
            "failed_calls": 0,
            "submission": None,
        },
        "review": {
            "source_sha": "a" * 40,
            "diff_base_sha": "c" * 40,
            "diff_start_sha": "d" * 40,
            "diff_head_sha": "a" * 40,
            "diff_version_id": 7,
            "project_id": "1",
            "merge_request_iid": "2",
            "target_branch": "main",
            "policy_sha": "b" * 40,
            "target_sha": "b" * 40,
            "target_protection": "protected",
            "policy_project_id": "1",
            "policy_branch": "main",
            "policy_protection": "protected",
            "protection_mode": "auto",
            "mr_author_id": 41,
        },
        "context": {
            "mode": "metadata",
            "state": "degraded",
            "classes": ["merge_request_metadata"],
            "policy_digest": None,
            "per_source": {},
            "degradation_counts": {"invalid": 0, "limit": 0, "unavailable": 0},
            "required_degraded": False,
            "mutable_admitted": False,
            "legacy_policy": False,
            "tool_usage": {"context_get": 0, "context_list": 0},
        },
        "mcp": {
            "federation": None,
            "capabilities": [
                {
                    "server": "ocr_toolkit_evidence",
                    "transport": "builtin",
                    "tools": list(BUILTIN_EVIDENCE_TOOLS),
                }
            ],
            "usage": {"ocr_toolkit_evidence": 1},
        },
        "evidence": {
            "mandatory": True,
            "used": True,
            "calls": 1,
            "actions": {"state": "verified", **SUMMARY_ACTION_COUNTS},
        },
        "dlp": {"enabled": True},
        "publication": {"schema": "ocr.publication/v2", "state": "passed"},
        "tool_execution": {"state": "absent", "failed": None},
        "cleanup": {"result": "passed"},
    }


def test_publication_projection_blocks_context_copy_secret_pii_and_laundering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forbidden = (
        "prefix private context sentence suffix",
        "ghp_abcdefghijklmnopqrstuvwxyz123456",
        "<!-- private hidden-only context sentence -->",
    )
    safe_payload: dict[str, object] = {
        "status": "success",
        "comments": [{"content": "Safe finding."}],
    }
    projected, publication, blocked = review_runner._publication_projection(
        safe_payload, forbidden=forbidden, allowed_tools=frozenset()
    )
    assert projected is safe_payload
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert blocked is False

    excerpt_payload: dict[str, object] = {
        "status": "success",
        "comments": [{"content": "abcdefghijklmnopqrstuvwx"}],
        "summary": {"usage": {"prompt_tokens": 8, "completion_tokens": 2, "cached_tokens": 3}},
    }
    projected, publication, blocked = review_runner._publication_projection(
        excerpt_payload,
        forbidden=("prefix abcdefghijklmnopqrstuvwx suffix",),
        allowed_tools=frozenset(),
    )
    assert projected["comments"] == []
    assert projected["usage"] == {
        "input_tokens": 8,
        "output_tokens": 2,
        "cached_tokens": 3,
    }
    from ocr_toolkit.result_usage import reported_token_total

    assert reported_token_total(projected) is None
    explicit, _, _ = review_runner._publication_projection(
        {
            **excerpt_payload,
            "summary": {"usage": {"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10}},
        },
        forbidden=("prefix abcdefghijklmnopqrstuvwx suffix",),
        allowed_tools=frozenset(),
    )
    assert reported_token_total(explicit) == 10
    assert publication["state"] == "publication-filtered"
    assert blocked is True

    from ocr_toolkit.reporting.metadata import format_token_usage_summary
    from ocr_toolkit.telemetry.publications.usage import parse_ocr_token_usage

    rendered = format_token_usage_summary(projected)
    assert parse_ocr_token_usage(rendered) == {"input": 8, "output": 2, "cached": 3, "total": 10}
    without_usage, _, _ = review_runner._publication_projection(
        excerpt_payload,
        forbidden=("prefix abcdefghijklmnopqrstuvwx suffix", rendered),
        allowed_tools=frozenset(),
    )
    assert "usage" not in without_usage

    for text in (
        "Copied private context sentence.",
        "<!-- private hidden-only context sentence -->",
        "private context <!--split-->sentence",
        "private context &#x73;entence",
        "private con&#x200b;text sentence",
        'private con<span data-x="' + "x" * 600 + '">text</span> sentence',
        "Contact synthetic@example.invalid.",
        "Contact synthetic&#64;example.invalid.",
        "+1<span>202</span>5550142",
        "ghp_abcdefghij<span>klmnop</span>qrstuvwxyz123456",
        "See [hidden](https://example.invalid/path?token=synthetic-material).",
        "See [hidden](&#x68;ttps://example.invalid/path?token=synthetic-material).",
        "See [hidden][destination].\n[destination]: https://example.invalid/path?token=synthetic-material",
        "See <https://example.invalid/path?token=synthetic-material>.",
        "Unicode control: &#x202e;hidden.",
    ):
        hostile_payload: dict[str, object] = {
            "status": "success",
            "comments": [{"content": text}],
        }
        projected, publication, blocked = review_runner._publication_projection(
            hostile_payload, forbidden=forbidden, allowed_tools=frozenset()
        )
        assert projected["comments"] == []
        assert publication["state"] == "publication-filtered"
        assert blocked is True
        assert text not in json.dumps(projected)

    for text in (
        "See [docs](https://example.invalid/path).",
        "See [docs](&#x68;ttps://example.invalid/path).",
        "See [docs][destination].\n[destination]: https://example.invalid/path",
        "See <https://example.invalid/path>.",
    ):
        projected, publication, blocked = review_runner._publication_projection(
            {"status": "success", "comments": [{"content": text}]},
            forbidden=forbidden,
            allowed_tools=frozenset(),
        )
        assert projected["comments"]
        assert publication["state"] == "passed" and not blocked

    long_finding = {"content": "safe " * 399 + "safe"}
    work_bound_payload: dict[str, object] = {"status": "success", "comments": [long_finding]}
    large_forbidden = ("private " * 20_000,)
    projected, publication, blocked = review_runner._publication_projection(
        work_bound_payload, forbidden=large_forbidden, allowed_tools=frozenset()
    )
    assert projected["comments"] == [long_finding]
    assert publication["state"] == "passed" and not blocked

    monkeypatch.setattr(admission, "MAX_FORBIDDEN_MATCH_WORK", 100)
    projected, publication, blocked = review_runner._publication_projection(
        work_bound_payload,
        forbidden=large_forbidden,
        allowed_tools=frozenset(),
    )
    assert projected["comments"] == []
    assert publication["state"] == "publication-filtered"
    assert publication["reason_counts"]["limit"] == 1
    assert blocked is True


def test_publication_dlp_allows_tabs_only_in_code_fields_without_skipping_controls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve code indentation while every other DLP detector remains authoritative."""

    safe_comment: dict[str, object] = {
        "path": "src/example.py",
        "content": "Keep the bounded branch.",
        "existing_code": "if ready:\n\treturn current",
        "suggestion_code": "if ready:\n\treturn updated",
    }
    safe_payload: dict[str, object] = {
        "status": "success",
        "comments": [safe_comment],
        "warnings": [],
    }
    projected, publication, blocked = review_runner._publication_projection(
        safe_payload,
        forbidden=(),
        allowed_tools=frozenset(),
    )

    assert projected is safe_payload
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert blocked is False

    tab_secret = "synthetic\ttab-bearing\tsecret"
    monkeypatch.setenv("SYNTHETIC_SECRET", tab_secret)
    for value, forbidden in (
        (tab_secret, ()),
        ("private\ttab-bearing\tcode", ("private\ttab-bearing\tcode",)),
    ):
        payload = {
            **safe_payload,
            "comments": [{**safe_comment, "existing_code": value}],
        }
        projected, publication, blocked = review_runner._publication_projection(
            payload,
            forbidden=forbidden,
            allowed_tools=frozenset(),
        )
        assert projected["comments"][0].get("existing_code") is None
        assert publication["state"] == "publication-filtered"
        assert blocked is True

    hostile_values = (
        "line\vhidden",
        "line\fhidden",
        "line\x00hidden",
        "line\u202ehidden",
        "owner = 'synthetic@example.invalid'",
        "Authorization: Bearer synthetic-tab-field-token",
        "<span>hidden</span>",
        "private code sentence",
    )
    for value in hostile_values:
        payload = {
            **safe_payload,
            "comments": [
                {
                    **safe_comment,
                    "existing_code": value,
                }
            ],
        }
        projected, publication, blocked = review_runner._publication_projection(
            payload,
            forbidden=("private code sentence",),
            allowed_tools=frozenset(),
        )
        assert publication["state"] == "publication-filtered"
        assert blocked is True
        assert value not in json.dumps(projected)

    content_with_tab = {
        **safe_payload,
        "comments": [{"content": "Finding\twith hidden layout"}],
    }
    projected, publication, blocked = review_runner._publication_projection(
        content_with_tab,
        forbidden=(),
        allowed_tools=frozenset(),
    )
    assert projected["comments"] == []
    assert publication["reason_counts"]["invalid_text"] == 1
    assert blocked is True


def test_publication_dlp_retains_only_safe_local_findings_without_provider_receipt(
    tmp_path: Path,
) -> None:
    """Apply ordinary DLP to local output without preserving rejected finding text."""
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "comments": [
                    {
                        "path": "src/safe.py",
                        "line": 7,
                        "content": "Guard the empty collection before indexing it.",
                        "severity": "medium",
                        "category": "bug",
                    },
                    {
                        "path": "src/private.py",
                        "line": 9,
                        "content": "Copied private discussion sentence.",
                    },
                    {
                        "path": "src/optional.py",
                        "line": 11,
                        "content": "Validate the safe branch before returning.",
                        "suggestion_code": "owner = 'synthetic@example.invalid'",
                    },
                ],
                "warnings": [
                    "Safe bounded warning.",
                    "Contact synthetic@example.invalid.",
                ],
                "tool_calls": {
                    "total": 2,
                    "by_tool": {"ocr_toolkit_evidence": 1, "task_done": 1},
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    local_state = review_runner.ReviewRunState(local=True)
    usage, blocked, publication = review_runner._finalize_ocr_result(
        result,
        composition,
        LOCAL_IDENTITY,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=("private discussion sentence",),
        report_consumer=local_state.admit_report,
        state=local_state,
    )

    assert usage == {"ocr_toolkit_evidence": 1}
    assert blocked is True
    assert publication["state"] == "publication-filtered"
    assert publication["reason_counts"] == {
        "forbidden": 1,
        "invalid_text": 0,
        "laundering": 0,
        "limit": 0,
        "pii": 2,
        "secret": 0,
    }
    persisted = json.loads(result.read_text(encoding="utf-8"))
    safe_comments = [
        {
            "path": "src/safe.py",
            "line": 7,
            "content": "Guard the empty collection before indexing it.",
            "severity": "medium",
            "category": "bug",
        },
        {
            "path": "src/optional.py",
            "line": 11,
            "content": "Validate the safe branch before returning.",
        },
    ]
    assert persisted["status"] == "completed_with_errors"
    assert persisted["comments"] == safe_comments
    assert persisted["warnings"] == ["Safe bounded warning."]
    assert "_ocr_toolkit" not in persisted
    assert persisted["tool_calls"] == {
        "total": 2,
        "by_tool": {"ocr_toolkit_evidence": 1, "task_done": 1},
    }
    assert publication["retained"] == {"comments": 2, "warnings": 1}
    assert publication["omitted"] == {"comments": 1, "warnings": 1, "fields": 2}
    assert local_state.report is not None
    assert list(local_state.report.comments) == safe_comments
    assert local_state.report.publication == publication
    assert local_state.report.outcome.kind == "clean"
    assert local_state.report.outcome.manifest_present is False
    assert local_state.report.outcome.coverage_summary == ""
    assert publication_dlp_state(publication) is None
    console = io.StringIO()
    review_runner.write_local_report(local_state.report, console)
    rendered = console.getvalue()
    assert "Guard the empty collection" in rendered
    assert "Validate the safe branch" in rendered
    assert "private discussion sentence" not in rendered
    assert "synthetic@example.invalid" not in rendered
    assert "ocr_toolkit_evidence" in rendered


def test_publication_preserves_technical_findings_and_omits_sensitive_neighbors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run real immutable source proof, finalization and local Markdown delivery together."""
    root = tmp_path.resolve() / "source"
    root.mkdir()
    prefix = [
        "git",
        "-C",
        str(root),
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "user.name=Synthetic Author",
        "-c",
        "user.email=author@example.invalid",
    ]
    environment = isolated_git_environment()

    def git(*args: str) -> str:
        return subprocess.run(
            [*prefix, *args], env=environment, check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    git("commit", "--allow-empty", "-qm", "base")
    base = git("rev-parse", "HEAD")
    product = "MAX_SCAN_BYTES = 16 * 1024 * 1024"
    date_range = "2026-11-03…2026-11-30"
    dated_link = "[§8](../../BUDGET.md#8-замер-2026-11-30)"
    phone = "+1 202 555 0114"
    secret = "synthetic-private-value"
    path = "scan.py"
    (root / path).write_text(
        product + "\nwindow = None\nguide = None\nowner = None\nconfig = None\n",
        encoding="utf-8",
    )
    git("add", path)
    git("commit", "-qm", "head")
    head = git("rev-parse", "HEAD")
    monkeypatch.chdir(root)
    safe = [
        {
            "path": path,
            "start_line": 1,
            "end_line": 1,
            "content": f"Preserve the limit when changing `{product}`.",
            "existing_code": product,
        },
        {"path": path, "line": 2, "content": f"| Period | {date_range} |"},
        {"path": path, "line": 3, "content": f"Read {dated_link} for the budget."},
    ]
    rejected = [
        {
            "path": path,
            "line": 4,
            "content": f"Window {date_range}. Compare `{product}`. Contact {phone}.",
        },
        {"path": path, "line": 5, "content": f'Read {dated_link}. password="{secret}"'},
    ]
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "complete",
                "comments": [*safe, *rejected],
                "warnings": [],
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "complete",
                    "input": native_range_input(base, head),
                    "coverage": {
                        "selected": [{"item_id": "scan"}],
                        "completed": [{"item_id": "scan"}],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    local_state = review_runner.ReviewRunState(local=True)

    _, blocked, publication = review_runner._finalize_ocr_result(
        result,
        composition,
        replace(LOCAL_IDENTITY, source_sha=head),
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        report_consumer=local_state.admit_report,
        state=local_state,
        expected_range=ReviewRange(base, head),
        ocr_exit_code=0,
    )

    assert blocked and publication["state"] == "publication-filtered"
    assert publication["omitted"] == {"comments": 2, "warnings": 0, "fields": 2}
    assert publication["reason_counts"]["pii"] == publication["reason_counts"]["secret"] == 1
    persisted = result.read_text(encoding="utf-8")
    finalized = json.loads(persisted)
    assert finalized["status"] == "completed_with_errors"
    assert finalized["comments"] == safe
    assert local_state.report is not None
    assert list(local_state.report.comments) == safe
    assert local_state.report.outcome.status == "complete"
    markdown = tmp_path / "review.md"
    review_runner.publish_local_report(local_state.report, markdown)
    rendered = markdown.read_text(encoding="utf-8")
    assert all(value in rendered for value in (product, date_range, dated_link))
    for private in (phone, secret, "Window", "Contact"):
        assert private not in persisted and private not in rendered


def test_background_preview_advisory_is_atomically_finalized_without_blocking_approval(
    tmp_path: Path,
) -> None:
    """Keep the accepted numeric advisory outside warnings, DLP, and approval inputs."""

    base, head = _ordinary_review_refs(tmp_path, "src/safe.py")
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    identity = replace(DEFAULT_IDENTITY, source_sha=head, diff_head_sha=head, diff_base_sha=base)
    payload = complete_review_payload(
        tool_calls={"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}}
    )
    payload["comments"] = []
    _bind_ordinary_native_manifest(payload, projection)
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    advisory = ocr_result.background_recommended_advisory(actual=2_100, recommended=2_000)

    _usage, blocked, publication = review_runner._finalize_ocr_result(
        result,
        composition,
        identity,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        toolkit_advisory=advisory,
        projection=projection,
        selected_diff=projection.ordinary_diff,
    )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert persisted["warnings"] == []
    assert persisted[ocr_result.TOOLKIT_ADVISORY_KEY] == {
        "schema_version": "ocr.toolkit-advisory/v1",
        "kind": "background_recommended_limit",
        "actual": 2_100,
        "recommended": 2_000,
        "unit": "characters",
    }
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert blocked is False
    outcome = parse_result_outcome(persisted)
    eligibility = approval.evaluate_approval_policy(
        settings.BooleanSetting(enabled=True, valid=True),
        outcome,
        [],
        persisted["warnings"],
        0,
        persisted["_ocr_toolkit"],
    )
    assert eligibility.eligible is True
    serialized = result.read_text(encoding="utf-8")
    assert "Installed OCR reported" not in serialized
    assert "private discussion sentence" not in serialized
    assert "synthetic@example.invalid" not in serialized


def test_raw_ocr_result_cannot_supply_the_reserved_toolkit_advisory(tmp_path: Path) -> None:
    """Reject even a well-shaped advisory before receipt and publication policy run."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                ocr_result.TOOLKIT_ADVISORY_KEY: ocr_result.toolkit_advisory_payload(
                    ocr_result.background_recommended_advisory(
                        actual=2_100,
                        recommended=2_000,
                    )
                )
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="not valid bounded JSON"):
        review_runner._finalize_ocr_result(
            result,
            composition,
            replace(DEFAULT_IDENTITY, mr_author_id=41),
            None,
            forbidden=(),
        )

    assert not result.exists()


def test_raw_ocr_result_rejects_duplicate_reserved_advisory_keys(tmp_path: Path) -> None:
    """Fail closed before JSON duplicate-key collapse can select an advisory value."""

    result = tmp_path / "result.json"
    result.write_text(
        '{"_ocr_toolkit_advisory":{},"_ocr_toolkit_advisory":{}}',
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="not valid bounded JSON"):
        review_runner._finalize_ocr_result(
            result,
            composition,
            replace(DEFAULT_IDENTITY, mr_author_id=41),
            None,
            forbidden=(),
        )


def test_publication_dlp_ignores_private_non_rendered_identifiers_but_filters_sinks() -> None:
    payload: dict[str, object] = {
        "status": "complete",
        "message": "Review completed.",
        "comments": [
            {
                "path": "src/safe.py",
                "start_line": 7,
                "end_line": 7,
                "content": "Guard the empty collection before indexing it.",
            }
        ],
        "warnings": [],
        "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "coverage": {
                "selected": [{"item_id": "sha-a1234567890abcdef1234567890abcdef1234567"}],
                "completed": [{"item_id": "sha-a1234567890abcdef1234567890abcdef1234567"}],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
        "locations": [
            {
                "source_sha": "a1234567890abcdef1234567890abcdef1234567",
                "private_diagnostic": "bounded internal diagnostic",
            }
        ],
    }

    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=(),
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )

    assert projected is payload
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert blocked is False

    payload["locations"] = [
        {
            "private_diagnostic": "synthetic@example.invalid",
            "hidden@example.invalid": "must be removed with its hostile key",
        }
    ]
    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=(),
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )
    assert blocked is False
    assert publication["state"] == "private-sanitized"
    assert publication["private_sanitization"]["fields"] == 2
    assert projected["status"] == "complete"
    assert projected["locations"] == [{"private_diagnostic": "ocr-redacted-000001"}]
    assert projected["comments"] == payload["comments"]

    payload["locations"] = []
    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=("ocr.run-manifest/v1",),
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )
    assert blocked is True
    assert publication["state"] == "publication-filtered"
    assert projected["status"] == "completed_with_errors"
    assert "manifest" not in projected
    assert projected["comments"] == payload["comments"]

    payload["locations"] = []
    payload["comments"] = [
        {
            "path": "src/safe.py",
            "content": '<span title="synthetic&#64;example.invalid">safe</span>',
        }
    ]
    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=(),
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )
    assert blocked is True
    assert publication["state"] == "publication-filtered"
    assert publication["omitted"] == {"comments": 1, "warnings": 0, "fields": 1}


def test_private_sanitization_ignores_unknown_usage_keys_but_not_supported_buckets() -> None:
    payload: dict[str, object] = {
        "status": "success",
        "comments": [],
        "warnings": [],
        "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
        "usage": {
            "input_tokens": 12,
            "output_tokens": 3,
            "provider_private_label": "synthetic@example.invalid",
        },
    }

    projected, publication, blocked = review_runner._publication_projection(
        payload, forbidden=(), allowed_tools=frozenset({"ocr_toolkit_evidence"})
    )

    assert publication["state"] == "private-sanitized"
    assert blocked is False
    assert projected["usage"] == {
        "input_tokens": 12,
        "output_tokens": 3,
        "provider_private_label": "ocr-redacted-000001",
    }

    payload["usage"] = {
        "input_tokens": 12,
        "output_tokens": 3,
        "cached_tokens": "synthetic@example.invalid",
    }
    projected, publication, blocked = review_runner._publication_projection(
        payload, forbidden=(), allowed_tools=frozenset({"ocr_toolkit_evidence"})
    )
    assert publication["state"] == "publication-filtered"
    assert blocked is True
    assert "usage" not in projected
    assert projected["comments"] == []


def test_stage_grouped_retry_report_is_private_and_approval_projection_neutral() -> None:
    payload: dict[str, object] = {
        "status": "complete",
        "comments": [{"path": "src/safe.py", "content": "Keep the validated branch."}],
        "warnings": [],
        "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "coverage": {
                "selected": [{"item_id": "safe-a"}],
                "completed": [{"item_id": "safe-a"}],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }
    baseline = review_runner._canonical_result_projection(payload)
    payload["retry_report"] = {
        "schema_version": "ocr.llm-retry-report/v1",
        "requests": [
            {
                "review_stage": "Core review",
                "file_path": "private@example.invalid",
                "provider_detail": "Authorization: Bearer private-retry-token",
            }
        ],
    }

    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=(),
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )

    assert blocked is False
    assert publication["state"] == "private-sanitized"
    assert review_runner._canonical_result_projection(projected) == baseline
    serialized = json.dumps(projected)
    assert "private@example.invalid" not in serialized
    assert "private-retry-token" not in serialized
    assert projected["status"] == "complete"
    assert projected["comments"] == payload["comments"]


def test_provider_private_result_fields_are_removed_without_blocking_publication() -> None:
    """Strip provider replay state while preserving canonical review and approval inputs."""

    hostile_values: list[object] = [
        "Bearer provider-secret-token",
        "reviewer@example.invalid",
        "/private/session/replay.jsonl",
        "https://provider.example.invalid/v1/responses",
        "request-id-123456",
        "openai/private-model",
        "<script>alert(1)</script>",
        "/ocr resolve @mr.bot suppress",
        "e\u0301 \u202e hidden",
        "nul\x00 tab\t vt\v ff\f",
        "x" * 10_001,
        {"nested": ["provider", {"secret": "nested-private-value"}]},
    ]
    payload: dict[str, object] = {
        "status": "complete",
        "comments": [
            {
                "path": "src/safe.py",
                "content": "Keep the bounded branch.",
                "thinking": "private comment reasoning",
            }
        ],
        "warnings": [],
        "tool_calls": {"total": 2, "by_tool": {"file_read": 2}},
        "usage": {
            "input_tokens": 12,
            "output_tokens": 5,
            "reasoning_tokens": 2,
        },
        "reasoning_content": hostile_values[0],
        "native_payload": {"turns": hostile_values},
        "session": {
            "tool_choice": {"type": "function", "name": "code_comment"},
            "redacted_thinking": hostile_values[1],
            "encrypted_content": hostile_values[2],
        },
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "coverage": {
                "selected": [{"item_id": "safe-a"}],
                "completed": [{"item_id": "safe-a"}],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }
    baseline = review_runner._canonical_result_projection(payload)

    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=("provider-secret-token",),
        allowed_tools=review_runner.PUBLIC_REVIEW_TOOL_CALL_NAMES,
    )

    assert blocked is False
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert approval.publication_dlp_state(publication) == "passed"
    assert review_runner._canonical_result_projection(projected) == baseline
    assert projected["usage"] == payload["usage"]
    assert projected["tool_calls"] == payload["tool_calls"]
    assert "thinking" not in projected["comments"][0]  # type: ignore[index]
    assert projected["session"] == {}
    serialized = json.dumps(projected, ensure_ascii=False)
    for key in review_runner.PROVIDER_PRIVATE_RESULT_KEYS:
        assert key not in serialized
    for value in ("provider-secret-token", "reviewer@example.invalid", "request-id-123456"):
        assert value not in serialized


def test_finalized_result_drops_provider_private_fields_before_receipt_binding(
    tmp_path: Path,
) -> None:
    """Persist only the canonical result and a valid unchanged receipt projection."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "complete",
                "comments": [
                    {
                        "path": "src/safe.py",
                        "content": "Keep the validated branch.",
                        "thinking": "private reasoning projection",
                    }
                ],
                "warnings": [],
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                "reasoning_content": "private chat reasoning",
                "native_payload": {"encrypted_content": "private ciphertext"},
                "request": {"tool_choice": "auto"},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "complete",
                    "coverage": {
                        "selected": [{"item_id": "safe-a"}],
                        "completed": [{"item_id": "safe-a"}],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    usage, blocked, publication = review_runner._finalize_ocr_result(
        result,
        composition,
        replace(DEFAULT_IDENTITY, mr_author_id=41, target_protection="protected"),
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
    )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    metadata = persisted[ocr_result.TOOLKIT_RESULT_KEY]
    assert usage == {"ocr_toolkit_evidence": 1}
    assert blocked is False
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert approval.toolkit_receipt_is_valid(metadata)
    assert metadata["publication"] == {"schema": "ocr.publication/v2", "state": "passed"}
    assert persisted["comments"] == [
        {"path": "src/safe.py", "content": "Keep the validated branch."}
    ]
    assert persisted["request"] == {}
    serialized = result.read_text(encoding="utf-8")
    for key in review_runner.PROVIDER_PRIVATE_RESULT_KEYS:
        assert key not in serialized


@pytest.mark.parametrize("public_field", ["comment", "warning"])
def test_provider_private_fields_in_public_projection_fail_closed(public_field: str) -> None:
    """Treat provider replay state laundered through a public field as filtered output."""

    comments: list[dict[str, object]] = []
    warnings: list[object] = []
    private_value = {"reasoning_content": "apparently harmless private reasoning"}
    if public_field == "comment":
        comments.append({"path": "src/safe.py", "content": private_value})
    else:
        warnings.append(private_value)
    payload: dict[str, object] = {
        "status": "complete",
        "comments": comments,
        "warnings": warnings,
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "coverage": {
                "selected": [{"item_id": "safe-a"}],
                "completed": [{"item_id": "safe-a"}],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }

    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=(),
        allowed_tools=review_runner.PUBLIC_REVIEW_TOOL_CALL_NAMES,
    )

    assert blocked is True
    assert publication["state"] == "publication-filtered"
    assert publication["reason_counts"]["invalid_text"] == 1  # type: ignore[index]
    assert approval.publication_dlp_state(publication) == "publication-filtered"
    assert projected["comments"] == []
    assert projected["warnings"] == []
    assert "reasoning_content" not in json.dumps(projected)


def test_review_groups_remain_private_and_cannot_change_approval(tmp_path: Path) -> None:
    """Keep additive group and round diagnostics outside every approval authority."""

    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    base, head = _ordinary_review_refs(tmp_path, "src/core.py")
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    identity = replace(DEFAULT_IDENTITY, source_sha=head, diff_head_sha=head, diff_base_sha=base)
    base_payload = complete_review_payload(
        tool_calls={"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}}
    )
    base_payload["comments"] = []
    _bind_ordinary_native_manifest(base_payload, projection)
    baseline_projection = review_runner._canonical_result_projection(base_payload)

    for name, groups, expected_state in (
        (
            "safe",
            [{"label": "Core behavior", "files": ["src/core.py"], "rounds": 2}],
            "passed",
        ),
        (
            "private",
            [
                {
                    "label": "Contact private@example.invalid",
                    "files": ["Authorization: Bearer private-group-token"],
                    "rounds": 2,
                }
            ],
            "private-sanitized",
        ),
    ):
        result = tmp_path / f"{name}.json"
        result.write_text(
            json.dumps({**base_payload, "groups": groups, "review_rounds": 2}),
            encoding="utf-8",
        )

        _usage, blocked, publication = review_runner._finalize_ocr_result(
            result,
            composition,
            identity,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
            projection=projection,
            selected_diff=projection.ordinary_diff,
        )

        persisted = json.loads(result.read_text(encoding="utf-8"))
        receipt = persisted["_ocr_toolkit"]
        assert blocked is False
        assert publication["state"] == expected_state
        assert review_runner._canonical_result_projection(persisted) == baseline_projection
        assert "groups" not in receipt
        assert "review_rounds" not in receipt
        decision = approval.evaluate_approval_policy(
            settings.BooleanSetting(True),
            parse_result_outcome(persisted),
            persisted["comments"],
            persisted["warnings"],
            0,
            receipt,
        )
        assert decision.eligible is True

    private_serialized = (tmp_path / "private.json").read_text(encoding="utf-8")
    assert "private@example.invalid" not in private_serialized
    assert "private-group-token" not in private_serialized


def test_warning_objects_are_conservatively_publication_relevant() -> None:
    payload: dict[str, object] = {
        "status": "success",
        "comments": [],
        "warnings": [
            {
                "message": "Safe bounded warning.",
                "provider_private_label": "synthetic@example.invalid",
            }
        ],
        "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
    }

    projected, publication, blocked = review_runner._publication_projection(
        payload, forbidden=(), allowed_tools=frozenset({"ocr_toolkit_evidence"})
    )

    assert publication["state"] == "publication-filtered"
    assert blocked is True
    assert projected["warnings"] == []
    assert "synthetic@example.invalid" not in json.dumps(projected)

    payload["warnings"] = [
        {
            "message": "Safe bounded warning.",
            "error": {"detail": "Authorization: Bearer synthetic-secret-token"},
        }
    ]
    projected, publication, blocked = review_runner._publication_projection(
        payload, forbidden=(), allowed_tools=frozenset({"ocr_toolkit_evidence"})
    )
    assert publication["state"] == "publication-filtered"
    assert blocked is True
    assert "synthetic-secret-token" not in json.dumps(projected)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("message", "Authorization: Bearer synthetic-secret-token"),
        ("warnings", ["private warning detail"]),
    ],
)
def test_unsafe_displayed_result_units_are_partial(field: str, value: object) -> None:
    payload: dict[str, object] = {
        "status": "success",
        "comments": [],
        "warnings": [],
        "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
    }
    payload[field] = value
    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=("private warning detail", "private-tool-name"),
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )

    assert publication["state"] == "publication-filtered"
    assert blocked is True
    serialized = json.dumps(projected)
    assert "synthetic-secret-token" not in serialized
    assert "private warning detail" not in serialized
    assert "private-tool-name" not in serialized


def test_unknown_tool_name_is_private_sanitized_without_blocking_publication() -> None:
    """Keep unlisted tool names private without changing review or approval inputs."""

    payload: dict[str, object] = {
        "status": "success",
        "comments": [],
        "warnings": [],
        "tool_calls": {
            "total": 2,
            "by_tool": {"ocr_toolkit_evidence": 1, "private-tool-name": 1},
        },
    }
    baseline = review_runner._canonical_result_projection(payload)

    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=("private-tool-name",),
        allowed_tools=review_runner.PUBLIC_REVIEW_TOOL_CALL_NAMES,
    )

    assert blocked is False
    assert publication["state"] == "private-sanitized"
    assert projected["status"] == "success"
    assert projected["tool_calls"] == {
        "total": 2,
        "by_tool": {"ocr_toolkit_evidence": 1},
    }
    assert "private-tool-name" not in json.dumps(projected)
    assert review_runner._canonical_result_projection(projected) == baseline


def test_closed_tool_names_do_not_create_dlp_or_approval_false_positives() -> None:
    """Treat compile-time tool labels as labels rather than MR-controlled text."""

    payload: dict[str, object] = {
        "status": "success",
        "comments": [],
        "warnings": [],
        "tool_calls": {
            "total": 2,
            "by_tool": {"file_read": 1, "ocr_toolkit_evidence": 1},
        },
    }

    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=("file_read",),
        allowed_tools=review_runner.PUBLIC_REVIEW_TOOL_CALL_NAMES,
    )

    assert projected is payload
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert blocked is False


def test_invalid_closed_tool_counter_is_private_sanitized() -> None:
    """Sanitize a hostile non-numeric counter without publishing or blocking it."""

    payload: dict[str, object] = {
        "status": "success",
        "comments": [],
        "warnings": [],
        "tool_calls": {
            "total": 2,
            "by_tool": {
                "file_read": "Authorization: Bearer synthetic-tool-token",
                "ocr_toolkit_evidence": 1,
            },
        },
    }

    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=(),
        allowed_tools=review_runner.PUBLIC_REVIEW_TOOL_CALL_NAMES,
    )

    assert blocked is False
    assert publication["state"] == "private-sanitized"
    assert "synthetic-tool-token" not in json.dumps(projected)
    assert review_runner._canonical_result_projection(projected) == (
        review_runner._canonical_result_projection(payload)
    )


def test_unsafe_manifest_failure_detail_is_partial_and_destroyed() -> None:
    payload: dict[str, object] = {
        "status": "partial",
        "comments": [],
        "warnings": [],
        "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "partial",
            "coverage": {
                "selected": [{"item_id": "safe-a"}, {"item_id": "safe-b"}],
                "completed": [{"item_id": "safe-a"}],
                "reused": [],
                "failed": [
                    {
                        "item_id": "safe-b",
                        "path": "src/private.py",
                        "classification": "provider",
                        "reason": "private failure detail",
                    }
                ],
                "waived": [],
            },
        },
    }
    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=("private failure detail",),
        allowed_tools=frozenset({"ocr_toolkit_evidence"}),
    )

    assert publication["state"] == "publication-filtered"
    assert blocked is True
    assert "manifest" not in projected
    assert "private failure detail" not in json.dumps(projected)


def test_filtered_budget_projection_preserves_the_original_stop_state() -> None:
    """Keep a real token-budget stop stronger than independent publication filtering."""

    payload: dict[str, object] = {
        "status": "partial",
        "summary": {"budget_exceeded": True},
        "comments": [{"content": "Safe finding."}],
        "warnings": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "partial",
            "coverage": {
                "selected": [{"item_id": "safe-a"}, {"item_id": "safe-b"}],
                "completed": [{"item_id": "safe-a"}],
                "reused": [],
                "failed": [
                    {
                        "item_id": "safe-b",
                        "path": "src/private.py",
                        "classification": "budget",
                        "reason": "private failure detail",
                    }
                ],
                "waived": [],
            },
        },
    }
    projected, publication, blocked = review_runner._publication_projection(
        payload,
        forbidden=("private failure detail",),
        allowed_tools=frozenset(),
    )
    projected_outcome = parse_result_outcome(projected)
    summary_outcome = approval.publication_outcome_for_summary(
        projected_outcome,
        publication,
    )

    assert blocked is True
    assert projected["status"] == "budget_exceeded"
    assert projected["summary"] == {"budget_exceeded": True}
    assert projected_outcome.budget_exceeded is True
    assert summary_outcome.kind == "partial"
    assert summary_outcome.budget_exceeded is True
    assert summary_outcome.coverage_summary == (
        "Coverage: selected 2; completed 1; reused 0; failed 1; waived 0."
    )


def test_publication_dlp_atomically_sanitizes_private_fields_without_losing_manifest(
    tmp_path: Path,
) -> None:
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "complete",
                "comments": [
                    {
                        "path": "src/safe.py",
                        "start_line": 7,
                        "content": "Guard the empty collection before indexing it.",
                    }
                ],
                "warnings": [],
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "complete",
                    "coverage": {
                        "selected": [{"item_id": "synthetic-item"}],
                        "completed": [{"item_id": "synthetic-item"}],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                },
                "locations": [{"diagnostic": "synthetic@example.invalid"}],
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    usage, blocked, publication = review_runner._finalize_ocr_result(
        result,
        composition,
        DEFAULT_IDENTITY,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
    )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert usage == {"ocr_toolkit_evidence": 1}
    assert blocked is False
    assert publication["state"] == "private-sanitized"
    assert publication["private_sanitization"]["fields"] == 1
    assert persisted["status"] == "complete"
    assert persisted["manifest"]["terminal_state"] == "complete"
    assert persisted["comments"][0]["content"].startswith("Guard the empty")
    assert persisted["locations"] == [{"diagnostic": "ocr-redacted-000001"}]
    assert "synthetic@example.invalid" not in result.read_text(encoding="utf-8")


def test_resolve_ocr_binary_rejects_relative_and_repository_owned_path_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    local_ocr = repository / "ocr"
    local_ocr.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    local_ocr.chmod(0o700)
    external = tmp_path / "bin"
    external.mkdir()
    external_ocr = external / "ocr"
    external_ocr.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    external_ocr.chmod(0o700)
    monkeypatch.chdir(repository)

    monkeypatch.setenv("PATH", ".")
    with pytest.raises(review_runner.ReviewRunnerError, match="search path"):
        review_runner._resolve_ocr_binary()

    monkeypatch.setenv("PATH", str(repository))
    with pytest.raises(review_runner.ReviewRunnerError, match="executable is unsafe"):
        review_runner._resolve_ocr_binary()

    monkeypatch.setenv("PATH", str(external))
    assert review_runner._resolve_ocr_binary() == str(external_ocr)


def test_context_tool_calls_never_satisfy_mandatory_evidence_summary(tmp_path: Path) -> None:
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {"total": 2, "by_tool": {"context_list": 1, "context_get": 1}},
            }
        )
    )
    composition = MCPComposition(
        payload={},
        capabilities=(
            MCPCapability(
                "ocr_toolkit_evidence",
                ("ocr_toolkit_evidence", "context_list", "context_get"),
                True,
            ),
        ),
        external_servers=(),
        secret_values=(),
    )
    enrichment = review_runner.EnrichmentReceipt(
        policy_digest="c" * 64,
        completeness={},
        degradation_counts={"invalid": 0, "limit": 0, "unavailable": 0},
        required_degraded=False,
        mutable_admitted=False,
        forbidden_publication=(),
        bootstrap_hints={},
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="required evidence use"):
        review_runner._record_ocr_result_mcp_usage(
            result,
            composition,
            review_runner.ReviewIdentity(
                "a" * 40, "b" * 40, 41, "enriched", None, "b" * 40, "protected"
            ),
            enrichment,
        )


def test_ocr_result_allows_manifest_failure_without_tool_calls(tmp_path: Path) -> None:
    """Persist a failed pre-tool result without inventing evidence usage."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "failed",
                "comments": [],
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "failed",
                    "coverage": {
                        "selected": [],
                        "completed": [],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                    "run_failure": {"classification": "configuration"},
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    assert review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY) == {}
    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert persisted["_ocr_toolkit"]["evidence"] == {
        "mandatory": False,
        "used": False,
        "calls": 0,
        "actions": {
            "state": "verified",
            **action_counts(summary=0),
        },
    }
    assert persisted["_ocr_toolkit"]["mcp"]["usage"] == {}


def test_failed_result_preserves_attempts_without_claiming_successful_evidence(
    tmp_path: Path,
) -> None:
    """A non-mandatory failed result may authenticate failed attempts without use."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "failed",
                "comments": [],
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "failed",
                    "coverage": {
                        "selected": [],
                        "completed": [],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                    "run_failure": {"classification": "configuration"},
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    failed_attempt = action_counts(
        summary=0,
        unattributed=1,
        completed={"summary": 0, "list": 0, "get": 0, "search": 0, "coverage": 0},
    )

    assert review_runner._record_ocr_result_mcp_usage(
        result, composition, DEFAULT_IDENTITY, evidence_action_counts=failed_attempt
    ) == {"ocr_toolkit_evidence": 1}
    evidence = json.loads(result.read_text(encoding="utf-8"))["_ocr_toolkit"]["evidence"]
    assert evidence == {
        "mandatory": False,
        "used": False,
        "calls": 1,
        "actions": {"state": "verified", **failed_attempt},
    }


def test_ocr_result_allows_skipped_review_without_tool_calls(tmp_path: Path) -> None:
    """Do not invent an MCP-use requirement when OCR found no supported files."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "skipped",
                "message": "No supported files changed.",
                "comments": [],
                "tool_calls": {"total": 0, "by_tool": {}},
            }
        ),
        encoding="utf-8",
    )

    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    assert review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY) == {}


def test_ocr_result_allows_manifest_skipped_message_without_tool_calls(tmp_path: Path) -> None:
    """Use manifest coverage, not a legacy message literal, for versioned skips."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "skipped",
                "message": "Review skipped because no items were selected.",
                "comments": [],
                "tool_calls": {"total": 0, "by_tool": {}},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "skipped",
                    "coverage": {
                        "selected": [],
                        "completed": [],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    assert review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY) == {}


def test_ocr_result_manifest_complete_requires_builtin_mcp_usage(tmp_path: Path) -> None:
    """Apply the existing evidence requirement to the new complete status."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "complete",
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "complete",
                    "coverage": {
                        "selected": [{"item_id": "synthetic-item"}],
                        "completed": [{"item_id": "synthetic-item"}],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    assert review_runner._record_ocr_result_mcp_usage(
        result, composition, DEFAULT_IDENTITY, evidence_action_counts=SUMMARY_ACTION_COUNTS
    ) == {"ocr_toolkit_evidence": 1}


@pytest.mark.parametrize(
    "payload",
    [
        {
            "status": "skipped",
            "message": "provider skipped",
            "comments": [],
            "tool_calls": {"total": 0, "by_tool": {}},
        },
        {
            "status": "skipped",
            "message": "No supported files changed.",
            "comments": [],
            "tool_calls": {"total": 1, "by_tool": {}},
        },
    ],
)
def test_ocr_result_rejects_unpinned_skipped_contract(
    tmp_path: Path, payload: dict[str, object]
) -> None:
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="no-supported-files contract"):
        review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY)


def test_ocr_result_rejects_provider_owned_toolkit_receipt(tmp_path: Path) -> None:
    """Do not trust OCR output that impersonates toolkit-authored provenance."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "success",
                "tool_calls": {
                    "total": 1,
                    "by_tool": {"ocr_toolkit_evidence": 1},
                },
                "_ocr_toolkit": {"schema_version": 1, "mcp_usage": {}},
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="valid bounded JSON"):
        review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY)


def test_ocr_result_receipt_ignores_unconfigured_tool_names(tmp_path: Path) -> None:
    """Aggregate only known positive tool calls under their owning server."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "completed_with_warnings",
                "tool_calls": {
                    "total": 8,
                    "by_tool": {
                        "ocr_toolkit_evidence": 2,
                        "search_docs": 3,
                        "get_docs": 2,
                        "unconfigured_tool": 1,
                        "invalid_bool": True,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, builtin=True),),
        external_servers=(),
        secret_values=(),
    )

    assert review_runner._record_ocr_result_mcp_usage(
        result,
        composition,
        DEFAULT_IDENTITY,
        evidence_action_counts=action_counts(list=1),
    ) == {"ocr_toolkit_evidence": 2}


@pytest.mark.parametrize(
    "by_tool,error",
    [
        ({"ocr_toolkit_evidence": True}, "invalid known MCP usage count"),
        ({"ocr_toolkit_evidence": 1_000_000_001}, "invalid known MCP usage count"),
        ({"ocr_toolkit_evidence": 2}, "inconsistent aggregate MCP usage"),
        (
            {"external_a": 600_000_000, "external_b": 600_000_000, "ocr_toolkit_evidence": 1},
            "per-server MCP usage bound",
        ),
    ],
)
def test_ocr_result_rejects_unbounded_known_mcp_usage(
    tmp_path: Path, by_tool: dict[str, object], error: str
) -> None:
    """Do not serialize a receipt that its hostile readback owner must reject."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps({"status": "success", "tool_calls": {"total": 1, "by_tool": by_tool}}),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(
            MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),
            MCPCapability("external", ("external_a", "external_b")),
        ),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match=error):
        review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY)


@pytest.mark.parametrize(
    "tool_calls",
    [
        [],
        {},
        {"total": 0},
        {"total": 0, "by_tool": []},
        {"total": True, "by_tool": {}},
        {"total": -1, "by_tool": {}},
        {"total": 1_000_000_001, "by_tool": {}},
    ],
)
def test_failed_result_rejects_explicit_malformed_aggregate_tool_usage(
    tmp_path: Path, tool_calls: object
) -> None:
    """Only an absent failed-result telemetry envelope means no tool calls."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "failed",
                "comments": [],
                "tool_calls": tool_calls,
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "failed",
                    "coverage": {
                        "selected": [],
                        "completed": [],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                    "run_failure": {"classification": "configuration"},
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="aggregate MCP usage"):
        review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY)


def test_budget_limited_result_preserves_verified_mcp_usage(tmp_path: Path) -> None:
    """Treat a budget stop as a partial completed review, not unsupported output."""

    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "budget_exceeded",
                "summary": {"budget_exceeded": True, "total_tokens": 321},
                "comments": [{"path": "example.py", "line": 7}],
                "tool_calls": {
                    "total": 2,
                    "by_tool": {"ocr_toolkit_evidence": 2},
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    assert review_runner._record_ocr_result_mcp_usage(
        result,
        composition,
        DEFAULT_IDENTITY,
        evidence_action_counts=action_counts(list=1),
    ) == {"ocr_toolkit_evidence": 2}
    persisted = json.loads(result.read_text(encoding="utf-8"))
    assert persisted["summary"] == {"budget_exceeded": True, "total_tokens": 321}
    assert persisted["comments"] == [{"path": "example.py", "line": 7}]


def test_ocr_result_receipt_rejects_hard_link_without_rewriting(tmp_path: Path) -> None:
    """Do not replace a result name that aliases another filesystem entry."""

    target = tmp_path / "target.json"
    original = json.dumps(
        {
            "status": "success",
            "tool_calls": {
                "total": 1,
                "by_tool": {"ocr_toolkit_evidence": 1},
            },
        }
    )
    target.write_text(original, encoding="utf-8")
    result = tmp_path / "result.json"
    os.link(target, result)
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, builtin=True),),
        external_servers=(),
        secret_values=(),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="valid bounded JSON"):
        review_runner._record_ocr_result_mcp_usage(result, composition, DEFAULT_IDENTITY)

    assert target.read_text(encoding="utf-8") == original


def test_run_review_unit_wires_argv_and_artifact_streams_to_subprocess() -> None:
    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        assert argv == ["ocr", "review", "--from", "base", "--to", "head"]
        environment = kwargs["env"]
        assert isinstance(environment, dict)
        assert "OCR_RAW_LOGGING" not in environment
        assert environment["OCR_LLM_TOKEN"] == "synthetic-provider-token"
        kwargs["stdout"].write(b'{"comments": []}\n')  # type: ignore[union-attr]
        kwargs["stderr"].write(b"review complete\n")  # type: ignore[union-attr]
        return subprocess.CompletedProcess(argv, 0)

    with (
        TemporaryDirectory() as tmp,
        patched_env(OCR_RAW_LOGGING="1", OCR_LLM_TOKEN="synthetic-provider-token"),
        patched_attr(review_runner.subprocess, "run", fake_run),
    ):
        result_path = Path(tmp) / "artifacts" / "result.json"
        stderr_path = Path(tmp) / "artifacts" / "stderr.log"
        exit_code = review_runner.run_review(
            result_path, stderr_path, ["--from", "base", "--to", "head"]
        )

        assert exit_code == 0
        assert result_path.read_text(encoding="utf-8") == '{"comments": []}\n'
        assert stat.S_IMODE(result_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(stderr_path.stat().st_mode) == 0o600


def test_run_review_unit_redacts_failure_from_mocked_child_output() -> None:
    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        kwargs["stderr"].write(  # type: ignore[union-attr]
            b"Authorization: Bearer synthetic-secret-value\nprovider timeout\n"
        )
        return subprocess.CompletedProcess(argv, 1)

    output = io.StringIO()
    with (
        TemporaryDirectory() as tmp,
        patched_env(OCR_LLM_TOKEN="synthetic-secret-value"),
        patched_attr(review_runner.subprocess, "run", fake_run),
        redirect_stderr(output),
    ):
        exit_code = review_runner.run_review(
            Path(tmp) / "result.json", Path(tmp) / "stderr.log", ["--from", "base"]
        )

    assert exit_code == 1
    assert "provider timeout" in output.getvalue()
    assert "synthetic-secret-value" not in output.getvalue()
    assert "Authorization: ***" in output.getvalue()


def test_run_review_keeps_classified_provider_stderr_private() -> None:
    """Log only the closed reason when a valid private retry report exists."""

    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        payload = {
            "retry_report": {
                "schema_version": "ocr.llm-retry-report/v1",
                "total_requests": 1,
                "retried_requests": 0,
                "total_retries": 0,
                "recovered_requests": 0,
                "failed_requests": 1,
                "cancelled_requests": 0,
                "requests": [
                    {
                        "outcome": "failed",
                        "provider": "private-provider",
                        "model": "private-model",
                        "file_path": "/private/path.py",
                        "attempts": [
                            {
                                "attempt": 1,
                                "outcome": "error",
                                "error_class": "rate_limited",
                                "failure_phase": "http",
                                "status_code": 429,
                                "request_id": "private-request-id",
                            }
                        ],
                    }
                ],
            }
        }
        kwargs["stdout"].write(json.dumps(payload).encode())  # type: ignore[union-attr]
        kwargs["stderr"].write(b"private provider body and token\n")  # type: ignore[union-attr]
        return subprocess.CompletedProcess(argv, 1)

    output = io.StringIO()
    with (
        TemporaryDirectory() as tmp,
        patched_attr(review_runner.subprocess, "run", fake_run),
        redirect_stderr(output),
    ):
        result_path = Path(tmp) / "result.json"
        stderr_path = Path(tmp) / "stderr.log"
        exit_code = review_runner.run_review(
            result_path, stderr_path, ["--from", "base", "--to", "head"]
        )

        assert stderr_path.read_text(encoding="utf-8") == "private provider body and token\n"

    assert exit_code == 1
    controlled_output = output.getvalue()
    assert controlled_output.count("OCR provider diagnostics:") == 1
    assert (
        "OCR provider diagnostics: summary=rate-or-spending-limit "
        "detail=http-rate-limited status=429 failed_requests=1"
    ) in controlled_output
    assert "private provider body" not in controlled_output
    assert "private-provider" not in controlled_output


@pytest.mark.skipif(os.name == "nt", reason="synthetic executable contract is POSIX-only")
@pytest.mark.parametrize("budget", ["0", "120000"])
def test_run_review_crosses_real_subprocess_boundary_with_private_artifacts(
    tmp_path: Path, budget: str
) -> None:
    """Exercise the production launcher against a child process beyond its boundary."""

    binary_directory = tmp_path / "bin"
    binary_directory.mkdir()
    executable = binary_directory / "ocr"
    executable.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "if sys.stdin.read() != '': raise SystemExit(90)\n"
        "print(json.dumps({'argv': sys.argv[1:], 'secret_present': "
        "'OCR_LLM_TOKEN' in os.environ}, sort_keys=True))\n"
        "print('synthetic child stderr', file=sys.stderr)\n",
        encoding="utf-8",
    )
    executable.chmod(0o700)
    result_path = tmp_path / "artifacts" / "result.json"
    stderr_path = tmp_path / "artifacts" / "stderr.log"
    result_path.parent.mkdir()
    result_path.write_text("stale result", encoding="utf-8")
    stderr_path.write_text("stale stderr", encoding="utf-8")
    result_path.chmod(0o644)
    stderr_path.chmod(0o644)

    with patched_env(
        PATH=os.pathsep.join((str(binary_directory), os.environ.get("PATH", ""))),
        OCR_LLM_TOKEN="synthetic-secret-value",
    ):
        exit_code = review_runner.run_review(
            result_path,
            stderr_path,
            [
                "--from",
                "base ref",
                "--to=head-ref",
                "--format",
                "json",
                "--max-tokens-budget",
                budget,
            ],
        )

    assert exit_code == 0
    assert json.loads(result_path.read_text(encoding="utf-8")) == {
        "argv": [
            "review",
            "--from",
            "base ref",
            "--to=head-ref",
            "--format",
            "json",
            "--max-tokens-budget",
            budget,
        ],
        "secret_present": True,
    }
    assert stderr_path.read_text(encoding="utf-8") == "synthetic child stderr\n"
    assert stat.S_IMODE(result_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(stderr_path.stat().st_mode) == 0o600


def test_run_review_rejects_symlink_artifact() -> None:
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "target"
        target.write_text("preserve", encoding="utf-8")
        result_path = Path(tmp) / "result.json"
        os.symlink(target, result_path)

        with pytest.raises(review_runner.ReviewRunnerError, match="must not be a symlink"):
            review_runner.run_review(result_path, Path(tmp) / "stderr.log", ["--from", "base"])

        assert target.read_text(encoding="utf-8") == "preserve"


def test_run_review_tightens_existing_artifact_permissions() -> None:
    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(argv, 0)

    with TemporaryDirectory() as tmp, patched_attr(review_runner.subprocess, "run", fake_run):
        result_path = Path(tmp) / "result.json"
        stderr_path = Path(tmp) / "stderr.log"
        result_path.write_text("old", encoding="utf-8")
        stderr_path.write_text("old", encoding="utf-8")
        result_path.chmod(0o644)
        stderr_path.chmod(0o644)

        assert review_runner.run_review(result_path, stderr_path, ["--from", "base"]) == 0
        assert stat.S_IMODE(result_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(stderr_path.stat().st_mode) == 0o600


def test_run_review_rejects_same_result_and_stderr_path() -> None:
    with TemporaryDirectory() as tmp:
        artifact = Path(tmp) / "artifact"
        with pytest.raises(review_runner.ReviewRunnerError, match="must be different"):
            review_runner.run_review(artifact, artifact, ["--from", "base"])


def test_run_review_rejects_hard_link_artifact_without_truncating() -> None:
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "target"
        target.write_text("preserve", encoding="utf-8")
        result_path = Path(tmp) / "result.json"
        os.link(target, result_path)

        with pytest.raises(review_runner.ReviewRunnerError, match="must not have hard links"):
            review_runner.run_review(result_path, Path(tmp) / "stderr.log", ["--from", "base"])

        assert target.read_text(encoding="utf-8") == "preserve"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFO support is unavailable")
def test_run_review_rejects_fifo_artifact_without_blocking() -> None:
    with TemporaryDirectory() as tmp:
        result_path = Path(tmp) / "result.json"
        os.mkfifo(result_path)

        with pytest.raises(review_runner.ReviewRunnerError, match="private result artifact"):
            review_runner.run_review(result_path, Path(tmp) / "stderr.log", ["--from", "base"])


def test_review_refs_require_one_immutable_diff_mode() -> None:
    assert review_runner._review_refs(["--from", "base", "--to=head"]) == (
        review_runner.ReviewRefs("base", "head")
    )
    assert review_runner._review_refs(["-c", "abc123"]) == review_runner.ReviewRefs(
        "abc123^", "abc123"
    )
    with pytest.raises(review_runner.ReviewRunnerError, match="immutable"):
        review_runner._review_refs([])
    with pytest.raises(review_runner.ReviewRunnerError, match="cannot be combined"):
        review_runner._review_refs(["--commit", "abc123", "--from", "base"])


def test_review_refs_are_resolved_before_evidence_and_ocr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bind both consumers to the same commit pair before the review starts."""

    class Reader:
        def __init__(self, root: Path) -> None:
            assert root == tmp_path

        def resolve_commit(self, ref: str) -> str:
            return {"target": "a" * 40, "source": "b" * 40}[ref]

        def is_ancestor(self, base: str, head: str) -> bool:
            assert (base, head) == ("a" * 40, "b" * 40)
            return True

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(review_runner, "GitRepositoryReader", Reader)

    assert review_runner._immutable_review_refs(
        review_runner.ReviewRefs("target", "source")
    ) == review_runner.ReviewRefs("a" * 40, "b" * 40)


@pytest.mark.parametrize("event_type", ["", "merged_result", "merge_train"])
def test_unsupported_gitlab_pipeline_stops_before_provider_or_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, event_type: str
) -> None:
    """Synthetic or unclassified MR jobs cannot execute the source review."""

    source = "b" * 40
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "2")
    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", event_type)
    monkeypatch.setenv("CI_COMMIT_SHA", source)
    monkeypatch.setattr(
        review_runner,
        "_immutable_review_refs",
        lambda _refs: review_runner.ReviewRefs("a" * 40, source),
    )
    monkeypatch.setattr(
        review_runner,
        "acquire_review_snapshot",
        lambda *_args, **_kwargs: pytest.fail("provider must not run for unsupported CI"),
    )
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_args, **_kwargs: pytest.fail("OCR must not run for unsupported CI"),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="detached merge-request pipeline"):
        review_runner.run_evidence_review(
            tmp_path / "result.json",
            tmp_path / "stderr.log",
            ["--from", "a" * 40, "--to", source],
        )


def test_missing_gitlab_mr_identity_stops_before_provider_or_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A CI invocation cannot silently become a standalone local review."""

    source = "b" * 40
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CI_MERGE_REQUEST_IID", raising=False)
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", "detached")
    monkeypatch.setenv("CI_COMMIT_SHA", source)
    monkeypatch.setattr(
        review_runner,
        "_immutable_review_refs",
        lambda _refs: review_runner.ReviewRefs("a" * 40, source),
    )
    monkeypatch.setattr(
        review_runner,
        "acquire_review_snapshot",
        lambda *_args, **_kwargs: pytest.fail("provider must not run without MR identity"),
    )
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_args, **_kwargs: pytest.fail("OCR must not run without MR identity"),
    )

    with pytest.raises(review_runner.ReviewRunnerError, match="GitLab merge-request identity"):
        review_runner.run_evidence_review(
            tmp_path / "result.json",
            tmp_path / "stderr.log",
            ["--from", "a" * 40, "--to", source],
        )


def _auto_review_snapshot(*, diff_base: str = "a" * 40) -> GitLabReviewSnapshot:
    """One authenticated same-project fallback snapshot with distinct B, T and P."""

    return GitLabReviewSnapshot(
        project_id="1",
        merge_request_iid="2",
        source_sha="b" * 40,
        target_branch="integration",
        target_sha="c" * 40,
        target_protection="unprotected",
        policy_branch="main",
        policy_sha="d" * 40,
        policy_protection="protected",
        protection_mode="auto",
        diff_base_sha=diff_base,
        diff_start_sha="c" * 40,
        diff_head_sha="b" * 40,
        diff_version_id=7,
        author_id=41,
        context=None,
    )


def _prepare_preflight_status_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[EvidenceArtifacts, review_runner.ReviewRefs]:
    artifacts = repository_artifacts(tmp_path)
    review_runner.prepare_artifact_directory(artifacts)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OCR_REVIEW_CONTEXT_MODE", "off")
    monkeypatch.setattr(review_runner, "is_merge_request_environment", lambda _env: True)
    refs = review_runner.ReviewRefs("a" * 40, "b" * 40)
    return artifacts, refs


@pytest.mark.parametrize("failure", ["missing_mr", "provider", "target_object", "policy_object"])
def test_unavailable_preflight_identity_writes_only_closed_job_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    artifacts, refs = _prepare_preflight_status_test(tmp_path, monkeypatch)
    if failure == "missing_mr":
        monkeypatch.setattr(review_runner, "is_merge_request_environment", lambda _env: False)
    elif failure == "provider":
        monkeypatch.setattr(
            review_runner,
            "acquire_review_snapshot",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                GitLabProviderError("synthetic metadata unavailable")
            ),
        )
    else:
        monkeypatch.setattr(
            review_runner,
            "acquire_review_snapshot",
            lambda *_args, **_kwargs: _auto_review_snapshot(),
        )

    class Reader:
        def __init__(self, root: Path) -> None:
            assert root == tmp_path

        def fetch_commit(self, sha: str) -> None:
            if (failure == "target_object" and sha == "c" * 40) or (
                failure == "policy_object" and sha == "d" * 40
            ):
                raise RepositoryEvidenceError("synthetic private object unavailable")

        def resolve_commit(self, sha: str) -> str:
            return sha

    monkeypatch.setattr(review_runner, "GitRepositoryReader", Reader)
    with pytest.raises(review_runner.ReviewRunnerError):
        review_runner._prepare_policy_context(refs, [], artifacts)
    persisted = json.loads(artifacts.pre_execution_status.read_text(encoding="utf-8"))
    assert persisted["reason"] == "review_identity_unavailable"
    assert persisted["stage"] == "evidence_preflight"
    assert persisted["model_execution"] == "not_started"
    assert persisted["policy_sha"] is None
    assert persisted["provider"] is None
    assert persisted["diff_base_sha"] == refs.base
    assert persisted["source_sha"] == refs.head
    assert persisted["review"] is None


@pytest.mark.parametrize("failure", ["provider_stale", "diff_mismatch"])
def test_authenticated_preflight_revision_drift_records_stale_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    artifacts, refs = _prepare_preflight_status_test(tmp_path, monkeypatch)
    monkeypatch.setattr(review_runner, "GitRepositoryReader", lambda _root: SimpleNamespace())
    if failure == "provider_stale":

        def acquire(*_args: object, **_kwargs: object) -> GitLabReviewSnapshot:
            raise GitLabMergeRequestStale("1", "2")
    else:

        def acquire(*_args: object, **_kwargs: object) -> GitLabReviewSnapshot:
            return _auto_review_snapshot(diff_base="e" * 40)

    monkeypatch.setattr(review_runner, "acquire_review_snapshot", acquire)
    with pytest.raises(review_runner.ReviewRunnerError):
        review_runner._prepare_policy_context(refs, [], artifacts)
    persisted = json.loads(artifacts.pre_execution_status.read_text(encoding="utf-8"))
    assert persisted["reason"] == "reviewed_revision_no_longer_current"
    assert persisted["provider"] == "gitlab"
    assert (persisted["project_id"], persisted["change_id"]) == ("1", "2")
    assert persisted["policy_sha"] is None
    assert persisted["model_execution"] == "not_started"
    assert persisted["review"] is None


def test_auto_fallback_missing_rules_uses_protected_policy_setup_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts, refs = _prepare_preflight_status_test(tmp_path, monkeypatch)
    monkeypatch.setattr(
        review_runner,
        "acquire_review_snapshot",
        lambda *_args, **_kwargs: _auto_review_snapshot(),
    )

    class Reader:
        root = tmp_path

        def __init__(self, root: Path) -> None:
            assert root == tmp_path

        def fetch_commit(self, _sha: str) -> None:
            return None

        def resolve_commit(self, sha: str) -> str:
            return sha

        def read_blob(self, sha: str, path: str) -> None:
            assert (sha, path) == ("d" * 40, "rules.md")
            return None

        def object_at(self, sha: str, path: str) -> object | None:
            assert path == "rules.md"
            return None if sha == refs.base else object()

        def bounded_regular_blob_size(self, _value: object) -> None:
            return None

    monkeypatch.setattr(review_runner, "GitRepositoryReader", Reader)
    with pytest.raises(review_runner.ReviewRunnerError, match="setup is pending"):
        review_runner._prepare_policy_context(refs, ["--rule", "rules.md"], artifacts)
    persisted = json.loads(artifacts.pre_execution_status.read_text(encoding="utf-8"))
    assert persisted["reason"] == "protected_policy_rule_path_pending"
    assert persisted["policy_sha"] == "d" * 40
    assert persisted["diff_base_sha"] == refs.base
    assert persisted["source_sha"] == refs.head
    assert persisted["schema_version"] == "ocr.pre-execution-status/v5"
    assert persisted["review"]["source_sha"] == refs.head
    assert persisted["review"]["diff_base_sha"] == refs.base
    assert persisted["review"]["target_sha"] == "c" * 40
    assert persisted["review"]["target_protection"] == "unprotected"
    assert persisted["review"]["policy_sha"] == "d" * 40
    assert persisted["review"]["policy_protection"] == "protected"


def test_local_policy_preflight_never_writes_gitlab_identity_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts, refs = _prepare_preflight_status_test(tmp_path, monkeypatch)
    monkeypatch.setattr(review_runner, "GitRepositoryReader", lambda _root: SimpleNamespace())
    monkeypatch.setattr(review_runner, "is_merge_request_environment", lambda _env: False)
    monkeypatch.setattr(
        review_runner,
        "acquire_review_snapshot",
        lambda *_args, **_kwargs: pytest.fail("--local must not read GitLab"),
    )
    identity, _args = review_runner._prepare_policy_context(refs, [], artifacts, local=True)
    assert identity.target_protection == "local"
    assert not artifacts.pre_execution_status.exists()


def test_local_review_orchestration_collects_policy_records_from_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The local runner passes B as policy evidence before starting OCR."""

    artifacts = repository_artifacts(tmp_path)
    refs = review_runner.ReviewRefs("a" * 40, "b" * 40)
    calls: list[dict[str, object]] = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OCR_REVIEW_CONTEXT_MODE", "off")
    monkeypatch.setenv("OCR_REVIEW_PROGRESS", "false")
    monkeypatch.delenv("OCR_REVIEW_CONTEXT_ADAPTERS_JSON", raising=False)
    monkeypatch.setattr(review_runner.local_chatgpt, "auth_mode", lambda *_a, **_kw: "api")
    monkeypatch.setattr(review_runner, "repository_artifacts", lambda: artifacts)
    monkeypatch.setattr(review_runner, "_immutable_review_refs", lambda _refs: refs)
    monkeypatch.setattr(
        review_runner, "GitRepositoryReader", lambda _root, **_kw: SimpleNamespace()
    )
    monkeypatch.setattr(review_runner, "plan_gitlink_input", lambda *_args: None)
    monkeypatch.setattr(review_runner, "_write_isolated_runtime_config", lambda: None)
    monkeypatch.setattr(
        review_runner,
        "acquire_review_snapshot",
        lambda *_a, **_kw: pytest.fail("local review must not read GitLab"),
    )

    def collect(**kwargs: object) -> None:
        calls.append(kwargs)
        raise review_runner.ReviewRunnerError("stop after repository collection boundary")

    monkeypatch.setattr(review_runner, "collect_repository_evidence", collect)
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_a, **_kw: pytest.fail("OCR must not run after collector failure"),
    )
    with pytest.raises(review_runner.ReviewRunnerError, match="collection boundary"):
        review_runner.run_evidence_review(
            tmp_path / "result.json",
            tmp_path / "stderr.log",
            ["--from", refs.base, "--to", refs.head],
            local=True,
        )
    assert calls == [
        {
            "base_ref": refs.base,
            "head_ref": refs.head,
            "policy_ref": refs.base,
            "target_ref": None,
            "include_policy_records": True,
        }
    ]


def test_immutable_ref_rewrite_preserves_non_diff_ocr_options() -> None:
    """Keep caller review settings while replacing only movable diff selectors."""

    assert review_runner._without_diff_options(
        [
            "--from",
            "target",
            "--to=source",
            "--format",
            "json",
            "--max-comments=20",
            "--effort",
            "high",
        ]
    ) == ["--format", "json", "--max-comments=20", "--effort", "high"]


@pytest.mark.parametrize(
    "arguments",
    [
        ["--background", "inline"],
        ["--background=inline"],
        ["--background-file", "other.md"],
        ["--background-file=other.md"],
    ],
)
def test_review_rejects_caller_owned_background(arguments: list[str]) -> None:
    with pytest.raises(review_runner.ReviewRunnerError, match="managed by ocr-ci"):
        review_runner._reject_owned_review_options(arguments)


@pytest.mark.parametrize("option", ["--background", "--background-file"])
def test_review_rejects_missing_caller_background_value(option: str) -> None:
    with pytest.raises(review_runner.ReviewRunnerError, match="requires a value"):
        review_runner._reject_owned_review_options([option])


@pytest.mark.parametrize("argument", ["--preview", "-p", "--preview=true"])
def test_review_rejects_caller_owned_preview(argument: str) -> None:
    """Reserve preview for the toolkit's installed-OCR background gate."""

    with pytest.raises(review_runner.ReviewRunnerError, match="pre-model"):
        review_runner._reject_owned_review_options([argument])


@pytest.mark.parametrize(
    "arguments",
    [
        ["--output", "/tmp/result.json"],
        ["--output=/tmp/result.json"],
        ["-o", "/tmp/result.json"],
        ["-o=/tmp/result.json"],
        ["-o/tmp/result.json"],
    ],
)
def test_review_rejects_caller_owned_output(arguments: list[str]) -> None:
    """Reserve every OCR output spelling for the toolkit result descriptor."""

    with pytest.raises(review_runner.ReviewRunnerError, match="managed by ocr-ci"):
        review_runner._reject_owned_review_options(arguments)


@pytest.mark.parametrize(
    ("returncode", "stderr", "advisory", "notices", "rejection"),
    [
        (0, b"", None, (), None),
        (
            0,
            b"[ocr] --background-file content is 2001 characters, exceeding the recommended "
            b"2000 (continuing but review quality might be impacted)\n",
            (2_001, 2_000),
            (),
            None,
        ),
        (
            0,
            b"[ocr] --max-tools 30 is below minimum 50, using 50\n",
            None,
            ("--max-tools 30", "normalization target of 50", "template remains authoritative"),
            None,
        ),
        (
            0,
            b"[ocr] --max-tools 30 is below minimum 50, using 50\n"
            b"[ocr] --background-file content is 2001 characters, exceeding the recommended "
            b"2000 (continuing but review quality might be impacted)\n",
            (2_001, 2_000),
            ("--max-tools 30", "normalization target of 50", "template remains authoritative"),
            None,
        ),
        (
            1,
            b"Error: background content is 8001 characters, exceeding the hard limit of 8000 "
            b"(aborting)\n",
            None,
            (),
            ("ocr_background_character_limit", 8_001, 8_000, "characters"),
        ),
        (
            1,
            b'Error: background file "/private/synthetic/background.md" is 1048577 bytes, '
            b"exceeding the maximum of 1048576 bytes; please provide a smaller file\n",
            None,
            (),
            ("ocr_background_file_size_limit", 1_048_577, 1_048_576, "bytes"),
        ),
    ],
)
def test_background_preview_parser_accepts_only_closed_installed_ocr_forms(
    returncode: int,
    stderr: bytes,
    advisory: tuple[int, int] | None,
    notices: tuple[str, ...],
    rejection: tuple[str, int, int, str] | None,
) -> None:
    """Keep paths and raw OCR diagnostics outside the public qualification result."""

    if rejection is None:
        result = review_runner._parse_background_preview(returncode=returncode, stderr=stderr)
        if advisory is None:
            assert result.advisory is None
        else:
            assert result.advisory is not None
            assert (result.advisory.actual, result.advisory.recommended) == advisory
        for expected in notices:
            assert expected in result.operator_notices[0]
        if not notices:
            assert result.operator_notices == ()
        return
    with pytest.raises(review_runner.BackgroundQualificationRejected) as raised:
        review_runner._parse_background_preview(returncode=returncode, stderr=stderr)
    error = raised.value
    assert (error.reason, error.actual, error.limit, error.unit) == rejection
    assert "private" not in str(error)
    assert "background.md" not in str(error)


@pytest.mark.parametrize(
    ("returncode", "stderr"),
    [
        (1, b"provider token rejected\n"),
        (0, b"prefix [ocr] --background-file content is 2001 characters\n"),
        (0, b"[ocr] --max-tools 30 is below minimum 50, using 50\nunknown\n"),
        (0, b"[ocr] --max-tools 30 is below minimum 50, using 50\n" * 2),
        (0, b"[ocr] --max-tools 50 is below minimum 50, using 50\n"),
        (0, b"[ocr] --max-tools 30 is below minimum 50, using 51\n"),
        (0, "[ocr] --max-tools \uff13\uff10 is below minimum 50, using 50\n".encode()),
        (
            1,
            b'Error: background file "/private/value\npath" is 9 bytes, exceeding the maximum '
            b"of 8 bytes; please provide a smaller file\n",
        ),
        (
            0,
            b"[ocr] --background-file content is 2000 characters, exceeding the recommended "
            b"2000 (continuing but review quality might be impacted)\n",
        ),
        (0, b"\xff"),
    ],
)
def test_background_preview_parser_rejects_near_misses(returncode: int, stderr: bytes) -> None:
    """Fail closed when OCR output is not one exact supported background diagnostic."""

    with pytest.raises(review_runner.ReviewRunnerError):
        review_runner._parse_background_preview(returncode=returncode, stderr=stderr)


def test_background_preview_uses_exact_production_argv_and_cleans_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run installed OCR preview without provider/model execution or retained output."""

    session_home = tmp_path / "home"
    session_home.mkdir(mode=0o700)
    argv_seen: list[str] = []

    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        argv_seen.extend(argv)
        environment = kwargs["env"]
        assert isinstance(environment, dict)
        assert "OCR_RAW_LOGGING" not in environment
        assert environment["OCR_LLM_TOKEN"] == "synthetic-provider-token"
        kwargs["stdout"].write(b'{"files":[]}\n')  # type: ignore[union-attr]
        kwargs["stderr"].write(  # type: ignore[union-attr]
            b"[ocr] --background-file content is 2100 characters, exceeding the recommended "
            b"2000 (continuing but review quality might be impacted)\n"
        )
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(review_runner.subprocess, "run", fake_run)
    production_args = [
        "--from",
        "a" * 40,
        "--to",
        "b" * 40,
        "--rule",
        "/private/rules.json",
        "--format",
        "json",
        "--background-file",
        "/private/bootstrap.md",
    ]

    with patched_env(OCR_RAW_LOGGING="1", OCR_LLM_TOKEN="synthetic-provider-token"):
        result = review_runner._qualify_review_background(
            production_args,
            ocr_binary="/private/ocr",
            session_home=session_home,
        )

    assert argv_seen == ["/private/ocr", "review", *production_args, "--preview"]
    assert result.advisory == ocr_result.OcrToolkitAdvisory(
        actual=2_100,
        recommended=2_000,
    )
    assert list(session_home.iterdir()) == []


def test_background_preview_preserves_rejection_when_cleanup_also_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep OCR's structured hard rejection available to the status handoff."""

    artifacts = repository_artifacts(tmp_path)
    review_runner.prepare_artifact_directory(artifacts)
    session_home = tmp_path / "home"
    session_home.mkdir(mode=0o700)

    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        kwargs["stderr"].write(  # type: ignore[union-attr]
            b"Error: background content is 8001 characters, exceeding the hard limit of 8000 "
            b"(aborting)\n"
        )
        return subprocess.CompletedProcess(argv, 1)

    original_rmtree = review_runner.shutil.rmtree

    def fail_after_cleanup(path: Path) -> None:
        original_rmtree(path)
        raise OSError("synthetic cleanup failure")

    monkeypatch.setattr(review_runner.subprocess, "run", fake_run)
    monkeypatch.setattr(review_runner.shutil, "rmtree", fail_after_cleanup)
    model_calls: list[str] = []
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_args, **_kwargs: model_calls.append("called") or 0,
    )

    exit_code, qualification = review_runner._run_background_qualified_review(
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        ["--from", "a" * 40, "--to", "b" * 40, "--background-file", "bootstrap.md"],
        ocr_binary="/private/ocr",
        session_home=session_home,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs("a" * 40, "b" * 40),
        identity=BACKGROUND_STATUS_IDENTITY,
    )

    assert exit_code == 2
    assert qualification.advisory is None
    assert model_calls == []
    persisted = json.loads(artifacts.pre_execution_status.read_text(encoding="utf-8"))
    assert (persisted["actual"], persisted["limit"], persisted["unit"]) == (
        8_001,
        8_000,
        "characters",
    )


def test_background_preview_cleanup_failure_closes_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail closed when an otherwise successful preview cannot clean its artifacts."""

    session_home = tmp_path / "home"
    session_home.mkdir(mode=0o700)

    def fake_run(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(argv, 0)

    original_rmtree = review_runner.shutil.rmtree

    def fail_after_cleanup(path: Path) -> None:
        original_rmtree(path)
        raise OSError("synthetic cleanup failure")

    monkeypatch.setattr(review_runner.subprocess, "run", fake_run)
    monkeypatch.setattr(review_runner.shutil, "rmtree", fail_after_cleanup)

    with pytest.raises(review_runner.ReviewRunnerError, match="cleanup failed"):
        review_runner._qualify_review_background(
            ["--from", "a" * 40, "--to", "b" * 40],
            ocr_binary="/private/ocr",
            session_home=session_home,
        )


def test_hard_background_rejection_persists_status_without_running_model_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stop between preview and actual OCR when installed OCR rejects the background."""

    artifacts = repository_artifacts(tmp_path)
    review_runner.prepare_artifact_directory(artifacts)
    session_home = tmp_path / "home"
    session_home.mkdir(mode=0o700)

    def reject(*_args: object, **_kwargs: object) -> review_runner.BackgroundQualification:
        raise review_runner.BackgroundQualificationRejected(
            reason="ocr_background_character_limit",
            actual=8_001,
            limit=8_000,
            unit="characters",
        )

    model_calls: list[str] = []
    monkeypatch.setattr(review_runner, "_qualify_review_background", reject)
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_args, **_kwargs: model_calls.append("called") or 0,
    )

    exit_code, qualification = review_runner._run_background_qualified_review(
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        ["--from", "a" * 40, "--to", "b" * 40, "--background-file", "bootstrap.md"],
        ocr_binary="/private/ocr",
        session_home=session_home,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs("a" * 40, "b" * 40),
        identity=BACKGROUND_STATUS_IDENTITY,
    )

    assert exit_code == 2
    assert qualification.advisory is None
    assert model_calls == []
    persisted = json.loads(artifacts.pre_execution_status.read_text(encoding="utf-8"))
    assert persisted == {
        "actual": 8_001,
        "change_id": None,
        "diff_base_sha": "a" * 40,
        "limit": 8_000,
        "policy_sha": "c" * 40,
        "project_id": None,
        "provider": None,
        "review": review_runner._status_review(BACKGROUND_STATUS_IDENTITY),
        "reason": "ocr_background_character_limit",
        "schema_version": "ocr.pre-execution-status/v5",
        "source_sha": "b" * 40,
        "stage": "ocr_preview",
        "model_execution": "not_started",
        "diagnostic_count": None,
        "terminal_state": None,
        "unit": "characters",
    }


def test_preview_gate_clears_stale_handoff_artifacts_before_preflight(
    tmp_path: Path,
) -> None:
    """Prevent stale OCR output from being posted when preview fails first."""

    result = tmp_path / "artifacts" / "result.json"
    stderr = tmp_path / "artifacts" / "stderr.log"
    result.parent.mkdir()
    result.write_text("stale result", encoding="utf-8")
    stderr.write_text("stale stderr", encoding="utf-8")
    result.chmod(0o644)
    stderr.chmod(0o644)

    review_runner._prepare_review_output_artifacts(result, stderr)

    assert result.read_bytes() == b""
    assert stderr.read_bytes() == b""
    assert stat.S_IMODE(result.stat().st_mode) == 0o600
    assert stat.S_IMODE(stderr.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    ("ocr_exit_code", "target_protection"),
    [
        (0, "local"),
        (0, "protected"),
        (1, "local"),
        (0, "unprotected"),
    ],
)
@pytest.mark.parametrize("progress_on", [False, True])
@pytest.mark.parametrize("legacy_recipe", [True, False])
def test_evidence_review_prepares_internal_context_before_ocr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    ocr_exit_code: int,
    target_protection: str,
    legacy_recipe: bool,
    progress_on: bool,
) -> None:
    """Clean every execution while preserving immutable input and terminal attribution."""

    root = tmp_path / "checkout"
    root.mkdir()
    base, head = _ordinary_review_refs(root, "src/safe.py")
    monkeypatch.chdir(root)
    monkeypatch.setenv("OCR_REVIEW_PROGRESS", "true" if progress_on else "false")
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")
    # Older recipes forward both flags. Direct jobs can rely on the same variables.
    monkeypatch.setenv("OCR_MAX_TOOLS", "30")
    monkeypatch.setenv("OCR_MAX_TOKENS_BUDGET", "12345")
    legacy = ["--max-tools", "30", "--max-tokens-budget", "12345"]
    monkeypatch.setenv("CI_PROJECT_ID", "1")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "2")
    monkeypatch.setenv("CI_MERGE_REQUEST_EVENT_TYPE", "detached")
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    monkeypatch.delenv("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA", raising=False)
    events: list[object] = []
    composition_inputs: list[dict[str, object]] = []
    bootstrap_inputs: list[dict[str, object]] = []
    session_homes: list[Path] = []
    real_subprocess_run = subprocess.run
    original_home = os.environ.get("HOME")
    artifacts = review_runner.repository_artifacts(root)
    review_runner.prepare_artifact_directory(artifacts)
    artifacts.pre_execution_status.write_text("stale", encoding="utf-8")
    artifacts.pre_execution_status.chmod(0o600)
    head_sha = head

    class Store:
        head = SimpleNamespace(commit_sha=head_sha)
        base = None
        policy = None
        target = None

        def add(self, record: object) -> bool:
            events.append(("enrich", record))
            return True

        def add_diagnostic(self, diagnostic: str) -> None:
            events.append(("diagnostic", diagnostic))

        def write(self, path: Path) -> None:
            events.append(("write", path))
            path.write_text("evidence", encoding="utf-8")

    composition = MCPComposition(
        payload=review_runner.mcp_config.build_mcp_composition(profile="gitlab_mr").payload,
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, builtin=True),),
        external_servers=(),
        secret_values=(),
    )

    def collect(**kwargs: str) -> Store:
        events.append(("collect", kwargs))
        return Store()

    def run(result: Path, stderr: Path, args: list[str], **_kwargs: object) -> int:
        session_homes.append(Path(os.environ["HOME"]))
        events.append(("ocr", result, stderr, args))
        status = "complete" if ocr_exit_code == 0 else "failed"
        result.write_text(json.dumps({"status": status}), encoding="utf-8")
        if ocr_exit_code == 0:
            record_action(artifacts.action_receipt, "summary")
            record_action(artifacts.action_receipt, "summary", completed=True)
        return ocr_exit_code

    def preview(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        if argv[0] != "/synthetic/ocr":
            return real_subprocess_run(argv, **kwargs)  # type: ignore[return-value]
        if argv[1:] == ["--version"]:
            version = review_runner.preflight.RECOMMENDED_OCR_VERSION
            return subprocess.CompletedProcess(argv, 0, stdout=f"open-code-review v{version}\n")
        events.append(("preview", argv))
        stdout = json.dumps(
            {
                "files": [
                    {
                        "path": "src/safe.py",
                        "status": "modified",
                        "insertions": 1,
                        "deletions": 1,
                        "will_review": True,
                    }
                ],
                "total_insertions": 1,
                "total_deletions": 1,
                "total_files": 1,
                "reviewable_count": 1,
                "excluded_count": 0,
            }
        ).encode()
        kwargs["stdout"].write(stdout)  # type: ignore[union-attr]
        kwargs["stderr"].write(  # type: ignore[union-attr]
            b"[ocr] --max-tools 30 is below minimum 50, using 50\n"
        )
        return subprocess.CompletedProcess(argv, 0)

    finalized: list[dict[str, object]] = []

    def finalize(
        *_args: object, **kwargs: object
    ) -> tuple[dict[str, int], bool, dict[str, object]]:
        assert "report_consumer" not in kwargs
        if progress_on:
            state = kwargs["state"]
            assert isinstance(state, review_runner.ReviewRunState)
            assert state.local is False and state.progress is not None
        else:
            assert "state" not in kwargs
        assert _args[4]["completed"]["summary"] == 1
        finalized.append(kwargs)
        events.append("ocr-usage")
        return (
            {"ocr_toolkit_evidence": 1},
            False,
            {"schema": "ocr.publication/v2", "state": "passed"},
        )

    def write_bootstrap(path: Path, content: str) -> None:
        events.append(("bootstrap", path, content))
        path.write_text(content, encoding="utf-8")

    def compose(**kwargs: object) -> MCPComposition:
        composition_inputs.append(kwargs)
        return composition

    def bootstrap(*_args: object, **kwargs: object) -> str:
        bootstrap_inputs.append(kwargs)
        return "bootstrap"

    identity = replace(
        DEFAULT_IDENTITY,
        source_sha=head,
        diff_head_sha=head,
        diff_base_sha=base,
        policy_sha=base,
        target_sha=base,
        target_protection=target_protection,
        mr_author_id=41 if target_protection != "local" else None,
        policy_protection=("unprotected" if target_protection == "unprotected" else "protected"),
        protection_mode=("unprotected" if target_protection == "unprotected" else "auto"),
    )

    with (
        patched_attr(review_runner, "_write_isolated_runtime_config", lambda: None),
        patched_attr(
            review_runner,
            "_prepare_policy_context",
            lambda _refs, args, _artifacts: (identity, args),
        ),
        patched_attr(review_runner, "repository_artifacts", lambda: artifacts),
        patched_attr(review_runner, "collect_repository_evidence", collect),
        patched_attr(
            review_runner,
            "collect_invocation_evidence",
            lambda _identifiers, *, head_sha: (f"invocation:{head_sha}",),
        ),
        patched_attr(review_runner, "invocation_identifiers", lambda _environment: ("ci",)),
        patched_attr(
            review_runner.mcp_config,
            "build_mcp_composition",
            compose,
        ),
        patched_attr(
            review_runner.mcp_config,
            "apply_mcp_composition",
            lambda _composition: events.append("apply"),
        ),
        patched_attr(
            review_runner.mcp_config,
            "verify_mcp_composition",
            lambda _composition: events.append("verify"),
        ),
        patched_attr(review_runner, "render_bootstrap", bootstrap),
        patched_attr(review_runner, "write_private_text", write_bootstrap),
        patched_attr(
            review_runner,
            "evidence_summary",
            lambda *_args: {"base": base, "head": head, "records": 3},
        ),
        patched_attr(
            review_runner, "_verify_evidence_mcp", lambda _store: events.append("self-query")
        ),
        patched_attr(
            review_runner,
            "_finalize_ocr_result",
            finalize,
        ),
        patched_attr(review_runner, "_resolve_ocr_binary", lambda: "/synthetic/ocr"),
        patched_attr(review_runner.subprocess, "run", preview),
        patched_attr(review_runner, "run_review", run),
    ):
        result = cli.main(
            [
                "review",
                "--result",
                str(tmp_path / "result.json"),
                "--stderr",
                str(tmp_path / "stderr.log"),
                "--",
                "--from",
                base,
                "--to",
                head,
                "--rule",
                "examples/gitlab/rules.json",
                "--format",
                "json",
                *(legacy if legacy_recipe else []),
            ],
        )

    output = capsys.readouterr()
    # pytest exposes a conventional blocking descriptor-backed stderr here.
    # Optional progress must never alter it or risk blocking review execution.
    assert "OCR progress:" not in output.err
    assert "OCR progress:" not in output.out
    assert "OCR progress:" not in (tmp_path / "stderr.log").read_text(encoding="utf-8")
    assert result == ocr_exit_code
    assert not artifacts.pre_execution_status.exists()
    assert len(session_homes) == 1
    assert not session_homes[0].exists()
    assert os.environ.get("HOME") == original_home
    assert events[0] == (
        "collect",
        {
            "base_ref": base,
            "head_ref": head,
            "policy_ref": base,
            "target_ref": base,
            "include_policy_records": target_protection != "unprotected",
        },
    )
    assert composition_inputs == [
        {
            "profile": "gitlab_mr" if target_protection != "local" else "local",
            "context": None,
            "allow_external": target_protection != "unprotected",
        }
    ]
    assert bootstrap_inputs == [
        {
            "capabilities": composition.capabilities,
            "context_hints": None,
            "unprotected_target": target_protection == "unprotected",
            "protected_policy_fallback": False,
            "reserve_diagram_space": False,
        }
    ]
    assert events[1] == ("enrich", f"invocation:{head}")
    assert events[2] == ("write", artifacts.store)
    assert events[3] == ("bootstrap", artifacts.bootstrap, "bootstrap")
    assert events[4] == "apply"
    assert events[5] == "verify"
    assert events[6] == "self-query"
    assert events[7][0] == "preview"  # type: ignore[index]
    assert events[7][1] == [  # type: ignore[index]
        "/synthetic/ocr",
        "review",
        "--from",
        base,
        "--to",
        head,
        "--max-tools",
        "30",
        "--max-tokens-budget",
        "12345",
        "--rule",
        "examples/gitlab/rules.json",
        "--format",
        "json",
        "--background-file",
        str(artifacts.bootstrap),
        "--preview",
    ]
    assert events[8][0] == "ocr"  # type: ignore[index]
    assert events[8][3] == events[7][1][2:-1]  # type: ignore[index]
    if ocr_exit_code == 0:
        assert events[9] == "ocr-usage"
        assert finalized[0]["toolkit_advisory"] is None
    else:
        assert "ocr-usage" not in events
    assert not artifacts.store.exists()
    assert not artifacts.bootstrap.exists()


def test_git_add_all_ignores_active_review_state_without_repository_ignore_rules(
    tmp_path: Path,
) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    artifacts = repository_artifacts(tmp_path)
    with review_runner.locked_review_run(artifacts):
        artifacts.store.write_text("synthetic private evidence")
        (tmp_path / "source.txt").write_text("ordinary edit")
        subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
        index = subprocess.check_output(["git", "ls-files", "-z"], cwd=tmp_path)
        assert index == b"source.txt\0"


def test_ordinary_cleanup_removes_all_ephemeral_inputs_but_keeps_static_status(
    tmp_path: Path,
) -> None:
    """Remove every private review input without deleting the posting handoff status."""

    artifacts = repository_artifacts(tmp_path)
    review_runner.prepare_artifact_directory(artifacts)
    ephemeral = (
        artifacts.store,
        artifacts.bootstrap,
        artifacts.policy_rules,
        artifacts.context_store,
        artifacts.action_receipt,
        artifacts.action_receipt_lock,
        artifacts.diagram,
        artifacts.diagram_lock,
    )
    for path in (*ephemeral, artifacts.pre_execution_status):
        path.write_text("private", encoding="utf-8")
        path.chmod(0o600)

    with review_runner.locked_review_run(artifacts):
        review_runner._remove_ephemeral_review_artifacts(artifacts)
        assert artifacts.review_run_lock.is_file()

    assert all(not path.exists() for path in ephemeral)
    assert artifacts.pre_execution_status.read_text(encoding="utf-8") == "private"
    assert artifacts.review_run_lock.is_file()


@pytest.mark.skipif(not hasattr(signal, "pthread_sigmask"), reason="POSIX signal masks")
def test_cleanup_records_owned_signal_before_restoring_handlers():
    previous = review_runner._install_termination_handlers()
    try:
        guard = review_runner._block_termination_signals()
        assert guard is not None
        try:
            signal.raise_signal(signal.SIGTERM)
            # Cancellation must already be recorded, even with no worker to
            # receive the signal before the main thread exits cleanup.
            recorded = guard.pending.copy()
        finally:
            with pytest.raises(review_runner.ReviewRunnerError, match="interrupted"):
                review_runner._restore_signal_mask(guard)
        assert recorded == [signal.SIGTERM]
    finally:
        review_runner._restore_termination_handlers(previous)
