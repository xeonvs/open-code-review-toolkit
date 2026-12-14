"""Private workspace inputs, selector ownership and publication refusal."""

import json
import os
from pathlib import Path

import pytest

from ocr_toolkit import ocr_result, review_runner, workspace_review
from ocr_toolkit.evidence.gitlink_projection import (
    PreviewExclusion,
    RawDiffEntry,
    make_gitlink_projection,
)
from ocr_toolkit.evidence.gitlinks import plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.evidence.workspace import WorkspaceError, capture_workspace
from ocr_toolkit.posting import workflow
from ocr_toolkit.review_signals import ReviewRunnerError
from tests.support import gitlab_config
from tests.test_workspace_capture import repo as repo


@pytest.fixture
def snapshot(repo):
    with capture_workspace(repo) as captured:
        yield captured


@pytest.mark.parametrize(
    "option",
    [
        "--repo",
        "--from",
        "--to=HEAD",
        "--commit",
        "-cHEAD",
        "-B",
        "--preview",
        "--resume",
        "--output",
        "--",
        "--background-file",
    ],
)
def test_workspace_selectors_cannot_be_overridden(snapshot, option):
    with pytest.raises(ReviewRunnerError, match="selector"):
        workspace_review.review_args(snapshot, [option, "replacement"])


@pytest.mark.parametrize(
    "args",
    [
        ["--rule", "../file"],
        ["--rule=/outside"],
        ["--rule", "test", "--rule", "other"],
        ["--rule"],
        ["--model", "--analysis"],
        ["--rule="],
    ],
)
def test_workspace_rule_ambiguity(snapshot, args):
    with pytest.raises((ReviewRunnerError, RepositoryEvidenceError)):
        workspace_review.review_args(snapshot, args)


def test_workspace_args_do_not_adopt_untracked_rules(snapshot):
    rules = snapshot.source / ".opencodereview/rule.json"
    rules.parent.mkdir()
    rules.write_text('{"exclude":["app.py"]}')
    prefix = ["--from", snapshot.base, "--to", snapshot.head]
    assert workspace_review.review_args(snapshot, []) == prefix
    assert workspace_review.review_args(
        snapshot, ["--analysis", "--rule=" + str(rules), "--effort", "low", "--no-filter"]
    ) == [
        *prefix,
        "--analysis",
        "--rule",
        ".opencodereview/rule.json",
        "--effort",
        "low",
        "--no-filter",
    ]


@pytest.mark.parametrize("local,reuse", [(False, False), (True, True)])
def test_workspace_refuses_ci_and_recovery_before_io(snapshot, tmp_path, local, reuse):
    result = tmp_path / "r.json"
    with pytest.raises(ReviewRunnerError, match="local and does not support reuse"):
        review_runner.run_evidence_review(
            result, tmp_path / "s", [], local=local, reuse=reuse, workspace=snapshot
        )
    assert not result.exists()


@pytest.mark.parametrize("kind", ["live", "relative", "existing", "link", "collision"])
def test_workspace_refuses_unsafe_outputs_before_model(snapshot, tmp_path, kind, monkeypatch):
    result, stderr = tmp_path / "r.json", tmp_path / "s"
    if kind == "live":
        result = snapshot.source / "result"
    elif kind == "relative":
        result = Path("r.json")
    elif kind == "existing":
        result.write_text("unchanged")
    elif kind == "link":
        result.symlink_to(snapshot.source / "app.py")
    else:
        stderr = result
    monkeypatch.setattr(
        review_runner, "_run_evidence_review", lambda *_a, **_kw: pytest.fail("dispatch")
    )
    with pytest.raises(ReviewRunnerError, match="Workspace"):
        review_runner.run_evidence_review(result, stderr, [], local=True, workspace=snapshot)
    assert (snapshot.source / "app.py").read_text() == "value = 2\n"
    if kind == "existing":
        assert result.read_text() == "unchanged"


@pytest.mark.parametrize(
    "path",
    [
        ".git/config",
        ".git/index",
        ".git/info/attributes",
        ".git/commondir",
        ".git/HEAD",
        ".git/objects/info/alternates",
        ".opencodereview/rule.json",
        "source-store",
    ],
)
def test_workspace_drift_blocks_dispatch_and_admission(snapshot, path):
    reader = GitRepositoryReader(snapshot.root, local_only=True)
    projection = make_gitlink_projection(
        reader, plan_review_input(reader, snapshot.base, snapshot.head)
    )
    if path == "source-store":
        store = snapshot.source / ".git/objects"
        store.rename(store.with_name("old"))
        store.mkdir()
    else:
        target = snapshot.root / path
        target.parent.mkdir(exist_ok=True)
        target.write_text("changed")
    with pytest.raises(ReviewRunnerError, match="changed"):
        workspace_review.verify_execution(snapshot, projection, False)


def test_workspace_missing_projection_cannot_dispatch(snapshot):
    with pytest.raises(ReviewRunnerError, match="coverage"):
        workspace_review.verify_execution(snapshot, None, False)


def test_source_owned_git_binary_never_runs(repo, monkeypatch):
    fake = repo / "git"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o700)
    monkeypatch.setenv("PATH", str(repo))
    with pytest.raises(WorkspaceError, match="Git executable"), capture_workspace(repo):
        pytest.fail("executable admitted")


@pytest.mark.parametrize("configured", [True, False])
def test_workspace_failure_preserves_private_boundary(
    snapshot, tmp_path, monkeypatch, configured, capsys
):
    original = Path.cwd()
    result = tmp_path / "review.json"
    monkeypatch.setenv("GIT_CONFIG_COUNT", "5")
    if configured:
        monkeypatch.setenv("OCR_MCP_SERVERS_JSON", "unavailable")
    else:
        monkeypatch.delenv("OCR_MCP_SERVERS_JSON", raising=False)
    monkeypatch.setenv("OCR_REVIEW_CONTEXT_MODE", "off")
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")

    def fail(result_path, stderr_path, args, **kwargs):
        assert Path.cwd() == snapshot.root
        assert result_path.is_relative_to(snapshot.root)
        assert "GIT_CONFIG_COUNT" not in os.environ
        assert "OCR_MCP_SERVERS_JSON" not in os.environ
        assert os.environ["GIT_ALLOW_PROTOCOL"] == ""
        assert os.environ["GIT_NO_LAZY_FETCH"] == "1"
        assert not result.exists()
        result_path.write_text("unadmitted raw data")
        raise ReviewRunnerError("blocked")

    monkeypatch.setattr(review_runner, "_run_evidence_review", fail)
    with pytest.raises(ReviewRunnerError, match="blocked"):
        review_runner.run_evidence_review(
            result, tmp_path / "stderr", [], local=True, workspace=snapshot
        )
    assert original == Path.cwd() and os.environ["GIT_CONFIG_COUNT"] == "5"
    assert os.environ.get("OCR_MCP_SERVERS_JSON") == ("unavailable" if configured else None)
    assert ("disabled external MCP" in capsys.readouterr().err) == configured
    payload = json.loads(result.read_text())
    assert payload["review"] is None
    assert payload["_ocr_toolkit_workspace"]["base"] == snapshot.base
    assert payload["_ocr_toolkit_workspace"]["head"] == snapshot.head
    assert "unadmitted" not in result.read_text()
    assert "Private workspace" in result.with_suffix(".json.md").read_text()
    assert result.stat().st_mode & 0o777 == 0o600
    assert (tmp_path / "stderr").read_text() == "Workspace stopped at configuration.\n"


def test_workspace_preview_withholds_unsafe_path(snapshot, capsys):
    entry = RawDiffEntry(None, "s" * 1025, "000000", "100644", "0" * 40, "1" * 40, "A")
    removed = RawDiffEntry("gone.py", None, "100644", "000000", "1" * 40, "0" * 40, "D")
    workspace_review.show_selection(snapshot, (entry,), (PreviewExclusion(removed, "deleted"),))
    text = capsys.readouterr().err
    assert "added: [withheld]" in text and "deleted: 'gone.py'" in text
    assert entry.path not in text


def test_workspace_result_too_large_never_loses_marker(snapshot, tmp_path, monkeypatch):
    result = tmp_path / "private.json"
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", "256")
    with pytest.raises(ReviewRunnerError, match="limit"):
        workspace_review.publish_result(result, snapshot, {"comments": ["x" * 512]})
    assert not result.exists()


@pytest.mark.parametrize(
    "result",
    [
        {"_ocr_toolkit_workspace": None},
        {"schema_version": "ocr.workspace/v1"},
        {"_ocr_toolkit_workspace": {}, "_ocr_toolkit": {"schema_version": 15}},
    ],
)
def test_private_workspace_rejection_precedes_prior_ci_status(result, tmp_path, monkeypatch):
    path = tmp_path / "result"
    path.write_text(json.dumps({**result, "comments": [{"content": "private finding"}]}))
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", "a" * 40)
    monkeypatch.setattr(workflow, "reviewed_sha", lambda: "b" * 40)
    monkeypatch.setattr(
        workflow, "read_pre_execution_status", lambda *_a, **_kw: pytest.fail("status")
    )
    monkeypatch.setattr(workflow, "_post_results", lambda *_a, **_kw: pytest.fail("write"))
    assert workflow.post_results(gitlab_config(), result) == 1
    assert workflow.post_ocr_failure(gitlab_config(), tmp_path / "stderr", 2, path) == 1
    assert ocr_result.load_ocr_result(path) == {"_ocr_toolkit_workspace": None}
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", "5")
    assert workflow.post_ocr_failure(gitlab_config(), tmp_path / "stderr", 2, path) == 1


def test_workspace_analysis_uses_the_same_private_git_policy(snapshot, monkeypatch):
    def assert_isolated(root, env):
        assert root == snapshot.root
        assert env["GIT_CONFIG_GLOBAL"] == env["GIT_CONFIG_SYSTEM"] == os.devnull
        assert env["GIT_ALLOW_PROTOCOL"] == "" and env["GIT_NO_LAZY_FETCH"] == "1"
        assert not any(key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")) for key in env)
        assert not {"GIT_CONFIG_COUNT", "GIT_ATTR_NOSYSTEM", "GIT_NO_REPLACE_OBJECTS"} & env.keys()

    monkeypatch.setattr(workspace_review, "_check_system_attributes", assert_isolated)
    reader = GitRepositoryReader(snapshot.root, local_only=True)
    projection = make_gitlink_projection(
        reader, plan_review_input(reader, snapshot.base, snapshot.head)
    )
    prepared = workspace_review.analysis_projection(snapshot, projection)
    workspace_review.verify_execution(snapshot, prepared, True)
    assert prepared.ordinary_diff == projection.ordinary_diff
    assert prepared.fingerprints == projection.fingerprints
    assert "GIT_CONFIG_COUNT" in projection.child_environment()


def test_committed_default_rule_is_used_without_reading_working_override(repo):
    from tests.test_gitlinks import _git

    rule = ".opencodereview/rule.json"
    target = repo / rule
    target.parent.mkdir()
    target.write_text("{}")
    _git(repo, "add", rule)
    _git(repo, "commit", "-qm", "add trusted default")
    target.write_text('{"exclude":["app.py"]}')
    with capture_workspace(repo) as captured:
        assert workspace_review.review_args(captured, [])[-2:] == ["--rule", rule]
        assert not (captured.root / rule).exists()


def test_relative_search_path_is_removed_for_snapshot_and_restored(repo, tmp_path, monkeypatch):
    value = os.pathsep.join([".", "", "local-bin", os.environ["PATH"]])
    monkeypatch.setenv("PATH", value)
    outputs = tuple(tmp_path / name for name in ("result", "stderr", "report"))
    with capture_workspace(repo) as snapshot, workspace_review.execution(snapshot, outputs):
        assert all(os.path.isabs(entry) for entry in os.environ["PATH"].split(os.pathsep))
        assert os.environ["PATH"] == snapshot.search_path
    assert os.environ["PATH"] == value
