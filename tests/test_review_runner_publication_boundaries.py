"""Verify publication handoffs without native execution or a live provider."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from ocr_toolkit import (
    gitlab_history,
    local_reuse_session,
    ocr_result,
    review_analysis,
    review_runner,
)
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue
from ocr_toolkit.evidence import source_reader
from ocr_toolkit.evidence.gitlink_projection import (
    PreviewExclusion,
    gitlink_selection_proof,
    make_gitlink_projection,
)
from ocr_toolkit.evidence.gitlinks import plan_gitlink_input, plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.local_reuse_state import CachedFile
from ocr_toolkit.mcp_config import MCPCapability, MCPComposition
from ocr_toolkit.native_capabilities import qualified_local_review_assets
from ocr_toolkit.posting import gitlab, snapshot, workflow
from ocr_toolkit.posting.approval import evaluate_approval_policy, toolkit_receipt_is_valid
from ocr_toolkit.posting.settings import BooleanSetting
from ocr_toolkit.posting.workflow import verified_review_coverage
from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
from ocr_toolkit.result_contract import parse_result_outcome
from ocr_toolkit.review_debug import DebugBundle
from ocr_toolkit.review_range import ReviewRange
from ocr_toolkit.review_receipt import validated_review_identity
from ocr_toolkit.telemetry.publications import parse_publication
from tests.support import gitlab_config, native_range_input
from tests.test_evidence_repository import git
from tests.test_gitlinks import _fixture as gitlink_fixture
from tests.test_gitlinks import _ordinary_exclusion_fixture
from tests.test_review_runner import (
    BUILTIN_EVIDENCE_TOOLS,
    DEFAULT_IDENTITY,
    LOCAL_IDENTITY,
    SUMMARY_ACTION_COUNTS,
    _bind_ordinary_native_manifest,
    _ordinary_review_refs,
)

_COMPOSITION = MCPComposition(
    payload={},
    capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
    external_servers=(),
    secret_values=(),
)
_SAFE = {"path": "main.php", "line": 2, "content": "Preserve the boundary check."}
_PRIVATE = {"path": "main.php", "line": 2, "content": "Contact +1 202 555 0114."}


def _native_result(base: str, head: str) -> dict:
    item = {"item_id": "completed", "path": "main.php"}
    return {
        "status": "complete",
        "comments": [_SAFE.copy()],
        "warnings": [],
        "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "input": native_range_input(base, head),
            "coverage": {
                "selected": [item.copy()],
                "excluded": [],
                "completed": [item.copy()],
                "failed": [],
                "reused": [],
                "waived": [],
            },
        },
    }


@pytest.mark.parametrize(
    ("changes", "exit_code", "message"),
    [
        pytest.param(
            {"analysis_raw": "private trace"}, 0, "unsolicited", id="unsolicited-analysis"
        ),
        pytest.param({"status": "unexpected"}, 0, "outcome is invalid", id="unknown-status"),
        pytest.param({}, 1, "exit does not match", id="successful-result-on-failed-exit"),
        pytest.param({"warnings": {}}, None, "not valid bounded JSON", id="invalid-warnings"),
    ],
)
def test_unadmitted_native_envelopes_leave_no_publishable_result(
    tmp_path: Path, changes: dict, exit_code: int | None, message: str
) -> None:
    base, head = "b" * 40, "a" * 40
    result = tmp_path / "result.json"
    result.write_text(json.dumps({**_native_result(base, head), **changes}), encoding="utf-8")
    reports = []

    with pytest.raises(review_runner.ReviewRunnerError, match=message):
        review_runner._finalize_ocr_result(
            result,
            _COMPOSITION,
            LOCAL_IDENTITY,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
            report_consumer=reports.append,
            ocr_exit_code=exit_code,
        )

    assert not result.exists()
    assert not reports


@pytest.mark.parametrize("mismatch", ["caller", "native"])
def test_range_mismatch_discards_only_an_unadmitted_native_result(
    tmp_path: Path, mismatch: str
) -> None:
    base, head, other = "b" * 40, "a" * 40, "c" * 40
    result = tmp_path / "result.json"
    payload = _native_result(base, other if mismatch == "native" else head)
    original = json.dumps(payload)
    result.write_text(original, encoding="utf-8")
    expected_range = ReviewRange(base, other if mismatch == "caller" else head)
    reports = []

    with pytest.raises(review_runner.ReviewRunnerError, match="range"):
        review_runner._finalize_ocr_result(
            result,
            _COMPOSITION,
            LOCAL_IDENTITY,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
            expected_range=expected_range,
            report_consumer=reports.append,
        )

    if mismatch == "caller":
        assert result.read_text(encoding="utf-8") == original
    else:
        assert not result.exists()
    assert not reports


@pytest.mark.parametrize("kind", ["carry", "skip", "gitlab", "full", "unrelated", "resume"])
@pytest.mark.parametrize("failure", ["comment_refiled", "code_comment"])
def test_failed_finding_requires_an_unnarrowed_assignment(tmp_path, kind, capsys, failure):
    """A rejected or relocated finding may target a file omitted through history."""
    refs = ReviewRange("b" * 40, "a" * 40)
    payload = _native_result(refs.base, refs.head)
    payload["warnings"] = [
        {"type": "general", "message": "comment_refiled"},
        {
            "type": "other"
            if kind == "unrelated" or failure == "code_comment"
            else "comment_refiled",
            "file": "main.php",
            "message": "Private witness +1 202 555 0114.",
        },
    ]
    if failure == "code_comment":
        tool = "file_read" if kind == "unrelated" else "code_comment"
        payload["tool_calls"] = {
            "total": 2,
            "by_tool": {"ocr_toolkit_evidence": 1, tool: 1},
            "failure": 1,
            "failure_by_tool": {tool: 1},
            "failure_details": [{"tool_call_number": 2, "tool_name": tool, "error": "Rejected"}],
        }
    payload["manifest"]["coverage"]["excluded"] = [
        {"item_id": "unused", "path": "excluded.php", "exclude_reason": "user_exclude"}
    ]
    matcher = ForbiddenMatcher.compile(())
    state = review_runner.ReviewRunState(local=kind != "gitlab", reuse=True)
    if kind == "gitlab":
        state.history = gitlab_history.History(refs, "scope", matcher, skipped={"excluded.php"})
    else:
        session = local_reuse_session.ReuseSession(
            tmp_path, tmp_path / "cache", refs, [], "d" * 64, (), (), matcher, None
        )
        state.reuse_session = session
        if kind == "carry":
            session.carried = {"excluded.php": CachedFile("100644", "c" * 40, refs.base, "run", ())}
        elif kind in {"skip", "unrelated"}:
            session.skipped = {"excluded.php"}
        elif kind == "resume":
            session.resumed = {"other.php"}

    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload))
    reports = []

    def finalize():
        return review_runner._finalize_ocr_result(
            result,
            _COMPOSITION,
            LOCAL_IDENTITY if state.local else DEFAULT_IDENTITY,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
            state=state,
            ocr_exit_code=0,
            report_consumer=reports.append if state.local else None,
        )

    if kind in {"carry", "skip", "gitlab"}:
        with pytest.raises(review_runner.ReviewRunnerError, match=failure):
            finalize()
        assert not result.exists() and not reports
        assert "Private witness" not in capsys.readouterr().err
    else:
        _, filtered, publication = finalize()
        assert filtered and publication["omitted"]["warnings"] == 1
        assert reports and json.loads(result.read_text())["comments"] == [_SAFE]


def test_operational_partial_remains_distinct_after_publication_filtering(tmp_path: Path) -> None:
    base, head = "b" * 40, "a" * 40
    payload = _native_result(base, head)
    payload["status"] = payload["manifest"]["terminal_state"] = "partial"
    coverage = payload["manifest"]["coverage"]
    failed = {"item_id": "failed", "path": "other.php"}
    coverage["selected"].append(failed)
    coverage["failed"].append({**failed, "classification": "provider"})
    payload["comments"].append(_PRIVATE)
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")
    reports = []

    _, filtered, publication = review_runner._finalize_ocr_result(
        result,
        _COMPOSITION,
        LOCAL_IDENTITY,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        expected_range=ReviewRange(base, head),
        report_consumer=reports.append,
        ocr_exit_code=1,
    )

    assert filtered and publication["original"]["operational_partial"] is True
    assert publication["original"]["failed"] == 1
    assert json.loads(result.read_text(encoding="utf-8"))["comments"] == [_SAFE]
    assert reports[0].outcome.kind == "partial"
    assert reports[0].outcome.failed_count == 1
    assert "202 555 0114" not in result.read_text(encoding="utf-8")


@pytest.mark.parametrize("damage_manifest", [False, True])
def test_finalizer_binds_filtered_gitlink_coverage_and_admitted_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage_manifest: bool
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    base, head = gitlink_fixture(repo, "updated")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-approval-token")
    reader = GitRepositoryReader(repo)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    selected = projection.ordinary_diff
    selection = gitlink_selection_proof(projection, selected)
    item_id, fingerprint = projection.fingerprints[0]
    item = {"item_id": item_id, "path": "main.php", "fingerprint": fingerprint}
    payload = _native_result(base, head)
    manifest = payload["manifest"]
    manifest["execution"] = {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"}
    manifest["coverage"]["selected"] = [item]
    manifest["coverage"]["completed"] = [item]
    manifest["input"]["source_artifact_sha256"] = (
        "0" * 64 if damage_manifest else selection["source_artifact_sha256"]
    )
    payload["comments"].append(_PRIVATE)
    payload.update(
        schema_version=review_analysis.COMBINED_SCHEMA,
        review_status="complete",
        analysis="Inspect the updated threshold.",
        analysis_raw="private native trace placeholder",
        analysis_meta={
            "schema_version": review_analysis.METADATA_SCHEMA,
            "execution_status": "completed",
            "submission_accepted": True,
            "declared_completion": "complete",
        },
        llm={"model": "fixture-model", "provider_trace": "private provider data"},
    )
    identity = replace(DEFAULT_IDENTITY, source_sha=head, diff_head_sha=head, diff_base_sha=base)
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")
    reports = []

    def finalize():
        return review_runner._finalize_ocr_result(
            result,
            _COMPOSITION,
            identity,
            None,
            SUMMARY_ACTION_COUNTS,
            forbidden=(),
            projection=projection,
            selected_diff=selected,
            analysis_requested=True,
            configured_model="fixture-model",
            report_consumer=reports.append,
            ocr_exit_code=0,
        )

    if damage_manifest:
        with pytest.raises(review_runner.ReviewRunnerError, match="did not prove the immutable"):
            finalize()
        assert not result.exists() and not reports
        return

    _, filtered, _ = finalize()
    raw = result.read_text(encoding="utf-8")
    saved = json.loads(raw)
    receipt = saved[ocr_result.TOOLKIT_RESULT_KEY]
    assert filtered and toolkit_receipt_is_valid(receipt)
    assert saved[ocr_result.TOOLKIT_GITLINK_SELECTION_KEY] == selection
    assert reports[0].repository_coverage.payload() == receipt["repository_coverage"]
    assert receipt["repository_coverage"]["gitlink_updated"] == 1
    assert receipt["repository_coverage"]["ordinary_completed"] == 1
    assert saved["comments"] == [_SAFE] and saved["llm"] == {"model": "fixture-model"}
    admitted_analysis = saved[review_analysis.PRIVATE_RESULT_KEY]
    assert admitted_analysis["markdown"] == "Inspect the updated threshold."
    assert receipt["analysis_hmac_sha256"] == review_analysis.publication_digest(
        admitted_analysis, receipt["review"]
    )
    assert "private native trace placeholder" not in raw and "private provider data" not in raw


@pytest.mark.parametrize("filter_publication", [False, True])
def test_preview_only_gitignore_remains_partial_on_posting_readback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filter_publication: bool
) -> None:
    repo = tmp_path / "checkout"
    repo.mkdir()
    base, head = _ordinary_exclusion_fixture(repo)
    monkeypatch.chdir(repo)
    reader = GitRepositoryReader(repo)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    ignored, reviewed = projection.ordinary_diff
    selected = (reviewed,)
    selected_id, fingerprint = projection.fingerprints[1]
    record = {"item_id": selected_id, "path": reviewed.path, "fingerprint": fingerprint}
    payload = _native_result(base, head)
    safe = dict(_SAFE, path=reviewed.path, line=1)
    payload["comments"] = [safe, dict(_PRIVATE, path=reviewed.path)] if filter_publication else []
    manifest = payload["manifest"]
    manifest["execution"] = {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"}
    manifest["coverage"].update(selected=[record], completed=[record])
    manifest["input"]["source_artifact_sha256"] = gitlink_selection_proof(projection, selected)[
        "source_artifact_sha256"
    ]
    identity = replace(DEFAULT_IDENTITY, source_sha=head, diff_head_sha=head, diff_base_sha=base)
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")

    _, filtered, publication = review_runner._finalize_ocr_result(
        result,
        _COMPOSITION,
        identity,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        projection=projection,
        selected_diff=selected,
        excluded_diff=(PreviewExclusion(ignored, "gitignore"),),
        omission_asset=next(
            iter(
                qualified_local_review_assets(
                    RECOMMENDED_OCR_VERSION, "gitignore_preview_exclusions"
                )
            )
        ),
        ocr_exit_code=0,
    )

    assert filtered is filter_publication
    if filtered:
        assert publication["original"]["excluded"] == 0
    saved = json.loads(result.read_text(encoding="utf-8"))
    receipt = saved[ocr_result.TOOLKIT_RESULT_KEY]
    review_identity = validated_review_identity(receipt)
    assert review_identity is not None
    assert verified_review_coverage(saved, review_identity).state == "partial"
    assert not evaluate_approval_policy(
        BooleanSetting(True), parse_result_outcome(saved), [], [], 0, receipt
    ).eligible
    if filtered:
        assert saved["comments"] == [safe]
        notes: list[str] = []
        monkeypatch.setenv("OCR_POST_MODE", "direct")
        monkeypatch.setenv("OCR_AUTO_APPROVE", "true")
        monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_args: None)
        monkeypatch.setattr(
            workflow, "collect_previous_bot_comment_refs", lambda _: snapshot.BotCommentRefs()
        )
        monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
        monkeypatch.setattr(
            workflow, "post_review_discussion", lambda **_: gitlab.GitLabWriteResult("posted")
        )
        monkeypatch.setattr(
            workflow,
            "post_review_note_bounded",
            lambda _config, _title, body, _transaction: notes.append(body) or {"id": 30},
        )
        assert workflow.post_results(gitlab_config(), saved) == 0
        summary = notes[-1]
        assert "Review incomplete" in summary
        assert "OCR reported partial coverage" in summary
        assert (
            "Coverage: selected 1; completed 1; reused 0; failed 0; waived 0; excluded 1."
            in summary
        )
        assert "hidden.py" not in summary and "555 0114" not in summary
        assert saved[ocr_result.TOOLKIT_RESULT_KEY]["publication"]["original"]["excluded"] == 0

        proof = saved[ocr_result.TOOLKIT_REVIEW_SELECTION_KEY]
        proof["schema_version"] = "ocr.review-selection/v1"
        del proof["omission_executable"], proof["omissions"]
        with pytest.raises(RepositoryEvidenceError, match="filtered original coverage is invalid"):
            verified_review_coverage(saved, review_identity)
    del saved[ocr_result.TOOLKIT_REVIEW_SELECTION_KEY]
    with pytest.raises(RepositoryEvidenceError, match=r"omitted an immutable|proof is invalid"):
        verified_review_coverage(saved, review_identity)


@pytest.mark.parametrize("remove_finding_path", [False, True])
def test_manifest_identity_dlp_retains_only_bound_findings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, remove_finding_path: bool
) -> None:
    repo = tmp_path / "checkout"
    repo.mkdir()
    withheld_path = "src/fixture-context-only.py"
    safe = dict(_SAFE, path="src/safe.py")
    base, head = _ordinary_review_refs(repo, withheld_path, safe["path"])
    monkeypatch.chdir(repo)
    reader = GitRepositoryReader(repo)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    payload = _native_result(base, head)
    payload["comments"] = [safe]
    manifest = _bind_ordinary_native_manifest(payload, projection)
    if remove_finding_path:
        forbidden = withheld_path
        payload["comments"].append(dict(_SAFE, path=withheld_path))
    else:
        forbidden = manifest["coverage"]["selected"][0]["fingerprint"]
    identity = replace(DEFAULT_IDENTITY, source_sha=head, diff_head_sha=head, diff_base_sha=base)
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")

    _, filtered, publication = review_runner._finalize_ocr_result(
        result,
        _COMPOSITION,
        identity,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(forbidden,),
        projection=projection,
        selected_diff=projection.ordinary_diff,
        ocr_exit_code=0,
    )

    raw = result.read_text(encoding="utf-8")
    saved = ocr_result.load_ocr_result(result)
    assert filtered and "manifest" not in saved
    assert publication["retained"]["comments"] == 1
    assert publication["omitted"]["comments"] == int(remove_finding_path)
    assert publication["private_sanitization"]["reason_counts"]["forbidden"] > 0
    assert saved["comments"] == [safe] and forbidden not in raw
    receipt = saved[ocr_result.TOOLKIT_RESULT_KEY]
    review_identity = validated_review_identity(receipt)
    assert review_identity is not None
    assert verified_review_coverage(saved, review_identity).state == "complete"
    assert not evaluate_approval_policy(
        BooleanSetting(True), parse_result_outcome(saved), saved["comments"], [], 0, receipt
    ).eligible


@pytest.mark.parametrize(
    ("exclude_file", "include_safe"), ((False, True), (True, True), (False, False))
)
def test_disabled_readback_keeps_private_git_identity_and_drops_redacted_anchors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exclude_file: bool, include_safe: bool
) -> None:
    repo = tmp_path / "checkout"
    repo.mkdir()
    private_path = "src/password=synthetic-selected.py"
    excluded_path = "src/password=synthetic-excluded.py"
    safe_path = "src/safe.py"
    base, head = _ordinary_review_refs(repo, private_path, excluded_path, safe_path)
    monkeypatch.chdir(repo)
    reader = GitRepositoryReader(repo)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    excluded = next(entry for entry in projection.ordinary_diff if entry.path == excluded_path)
    selected = tuple(
        entry for entry in projection.ordinary_diff if not exclude_file or entry != excluded
    )
    exclusion = (PreviewExclusion(excluded, "user_exclude"),) if exclude_file else ()
    safe_finding = dict(_SAFE, path=safe_path, line=1)
    findings = [safe_finding] if include_safe else []
    private_findings = [dict(_SAFE, path=private_path)]
    if not include_safe:
        private_findings.append(dict(_SAFE, path=excluded_path))
    payload = _native_result(base, head)
    payload["comments"] = [*findings, *private_findings]
    payload["internal"] = "password=synthetic-provider-trace"
    manifest = _bind_ordinary_native_manifest(payload, projection)
    coverage = manifest["coverage"]
    if exclude_file:
        (excluded_record,) = [row for row in coverage["selected"] if row["path"] == excluded_path]
        coverage["selected"].remove(excluded_record)
        coverage["completed"].remove(excluded_record)
        coverage["excluded"] = [
            {
                "item_id": excluded_record["item_id"],
                "path": excluded_path,
                "exclude_reason": "user_exclude",
            }
        ]
    manifest["input"]["source_artifact_sha256"] = gitlink_selection_proof(projection, selected)[
        "source_artifact_sha256"
    ]
    identity = replace(
        DEFAULT_IDENTITY,
        source_sha=head,
        diff_head_sha=head,
        diff_base_sha=base,
        diff_start_sha=base,
        policy_sha=base,
        target_sha=base,
    )
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")

    _, filtered, publication = review_runner._finalize_ocr_result(
        result,
        _COMPOSITION,
        identity,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        dlp_enabled=False,
        projection=projection,
        selected_diff=selected,
        excluded_diff=exclusion,
        ocr_exit_code=0,
    )

    saved = ocr_result.load_ocr_result(result)
    assert not filtered and publication["state"] == "disabled"
    assert saved["comments"] == findings
    assert ocr_result.readback_omitted_findings(saved) == len(private_findings)
    assert ocr_result.readback_omitted_findings(json.loads(result.read_text())) == 0
    assert "synthetic-provider-trace" not in saved["internal"]
    receipt = saved[ocr_result.TOOLKIT_RESULT_KEY]
    review_identity = validated_review_identity(receipt)
    assert review_identity is not None
    assert verified_review_coverage(saved, review_identity).excluded == int(exclude_file)
    assert not evaluate_approval_policy(
        BooleanSetting(True), parse_result_outcome(saved), saved["comments"], [], 0, receipt
    ).eligible

    bodies: list[str] = []
    deleted: list[int] = []
    previous = snapshot.BotCommentRefs(
        plain_note_ids=[20, 21],
        summary_plain_note_ids=[20],
        discussion_note_refs=[("old-finding", 22)],
    )
    monkeypatch.setenv("OCR_POST_MODE", "direct")
    monkeypatch.setenv("OCR_AUTO_APPROVE", "true")
    monkeypatch.setattr(workflow, "validate_review_freshness", lambda *_args: None)
    monkeypatch.setattr(workflow, "collect_previous_bot_comment_refs", lambda _: previous)
    monkeypatch.setattr(workflow, "finalize_posting", lambda *_args: True)
    monkeypatch.setattr(
        workflow,
        "post_review_discussion",
        lambda *_args, **kwargs: (
            bodies.append(kwargs["body"]) or gitlab.GitLabWriteResult("posted")
        ),
    )
    monkeypatch.setattr(
        workflow,
        "post_review_note_bounded",
        lambda _cfg, title, body, _txn: bodies.append(title + body) or {"id": 30},
    )
    monkeypatch.setattr(
        workflow.gitlab_api, "delete_plain_note", lambda _cfg, note: deleted.append(note) or True
    )
    monkeypatch.setattr(
        workflow.gitlab_api,
        "delete_discussion_note",
        lambda _cfg, _thread, note: deleted.append(note) or True,
    )

    assert workflow.post_results(gitlab_config(), saved) == 0
    assert len(bodies) == 1 + len(findings)
    if include_safe:
        assert safe_finding["content"] in bodies[0]
        assert "1 finding published" in bodies[-1]
        assert "1 finding withheld after location redaction" in bodies[-1]
    else:
        assert "no findings published; 2 findings withheld after location redaction" in bodies[-1]
    assert ("OCR reported partial coverage" in bodies[-1]) is exclude_file
    assert (
        "Review incomplete" if exclude_file else "Review complete; output incomplete"
    ) in bodies[-1]
    event = parse_publication(bodies[-1])
    assert event and event["outcome"] == "incomplete"
    assert event["coverage"]["completed"] == len(selected)
    assert event["posting"]["omitted"] == 0
    assert not any("synthetic-selected" in body or "synthetic-excluded" in body for body in bodies)
    assert deleted == [20]

    tampered = json.loads(result.read_text())
    tampered["comments"][-1]["path"] = "src/password=synthetic-unselected.py"
    result.write_text(json.dumps(tampered))
    with pytest.raises(ocr_result.OcrResultMalformed, match="outside native selected coverage"):
        ocr_result.load_ocr_result(result)


def test_publication_journal_keeps_composition_rejections_value_free(tmp_path: Path) -> None:
    composed = {"detail": "benign"}
    payload = _native_result("b" * 40, "a" * 40)
    payload["comments"].extend(
        [
            {"path": "main.php", "line": 3, "content": composed},
            {"path": "main.php", "line": 4, "content": [None] * 32768},
            {"path": "main.php", "line": 5, "content": {"reasoning_content": "private trace"}},
        ]
    )
    payload["request"] = {
        "owner +1 202 555 0114": "private trace",
        "extra": "owner@example.invalid",
    }
    debug = DebugBundle(tmp_path / "debug", other_outputs=())
    try:
        projected, publication, filtered = review_runner._publication_projection(
            payload,
            forbidden=(ForbiddenValue(str(composed), "external_context"),),
            allowed_tools=review_runner.PUBLIC_REVIEW_TOOL_CALL_NAMES,
            debug=debug,
        )
    finally:
        debug.close()

    assert filtered and projected["comments"] == [_SAFE]
    assert publication["reason_counts"]["limit"] == 1
    assert publication["source_attribution"]["counts"]["external_context"] == 1
    assert {
        (tuple(decision["path"]), decision["reason"])
        for decision in debug.decisions
        if decision["action"] == "reject-rendered-prose"
    } == {(("comments", 1, "content"), "forbidden"), (("comments", 2, "content"), "limit")}
    journal = json.dumps(debug.decisions)
    for private in (str(composed), "202 555 0114", "owner@example.invalid", "private trace"):
        assert private not in journal


@pytest.mark.parametrize("source_budget_exhausted", [False, True])
def test_source_request_budget_never_waives_unproven_optional_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source_budget_exhausted: bool
) -> None:
    root = tmp_path / "source"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "commit", "--allow-empty", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    existing = ("List<Entry> value;", "<Widget enabled />")
    path = "types.txt"
    (root / path).write_text("\n".join(existing) + "\n", encoding="utf-8")
    git(root, "add", path)
    git(root, "commit", "-qm", "head")
    head = git(root, "rev-parse", "HEAD")
    monkeypatch.chdir(root)
    if source_budget_exhausted:
        monkeypatch.setattr(source_reader, "MAX_TEXT_SPANS", 1)
    findings = [
        {"path": path, "line": line, "content": "Inspect the declaration."} for line in (1, 2)
    ]
    with_code = [
        {**finding, "existing_code": source}
        for finding, source in zip(findings, existing, strict=True)
    ]
    payload = _native_result(base, head)
    payload["comments"] = with_code
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")

    _, filtered, publication = review_runner._finalize_ocr_result(
        result,
        _COMPOSITION,
        replace(LOCAL_IDENTITY, source_sha=head),
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        expected_range=ReviewRange(base, head),
    )

    assert filtered is source_budget_exhausted
    assert json.loads(result.read_text(encoding="utf-8"))["comments"] == (
        findings if source_budget_exhausted else with_code
    )
    if source_budget_exhausted:
        assert publication["omitted"] == {"comments": 0, "warnings": 0, "fields": 2}


def test_disabled_dlp_still_excludes_native_failure_arguments_from_publication(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = _native_result("b" * 40, "a" * 40)
    payload["tool_calls"] = {
        "total": 2,
        "by_tool": {"ocr_toolkit_evidence": 1, "file_read": 1},
        "failure": 1,
        "failure_by_tool": {"file_read": 1},
        "failure_details": [
            {
                "tool_call_number": 2,
                "tool_name": "file_read",
                "file_path": "main.php",
                "arguments": "private source arguments placeholder",
                "error": "Source file unavailable",
            }
        ],
    }
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")

    _, filtered, publication = review_runner._finalize_ocr_result(
        result,
        _COMPOSITION,
        LOCAL_IDENTITY,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
        dlp_enabled=False,
    )

    saved = result.read_text(encoding="utf-8")
    diagnostic = capsys.readouterr().err
    assert not filtered and publication["state"] == "disabled"
    assert json.loads(saved)["tool_calls"] == {
        "total": 2,
        "by_tool": {"ocr_toolkit_evidence": 1, "file_read": 1},
        "failure": 1,
    }
    assert "private source arguments placeholder" not in saved + diagnostic
    assert "Source file unavailable" in diagnostic and "Source file unavailable" not in saved
