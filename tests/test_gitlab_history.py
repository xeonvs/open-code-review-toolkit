"""Cross-job history must never turn unverified exclusions into completed work."""

from __future__ import annotations

import http.client
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from ocr_toolkit import cli, review_runner
from ocr_toolkit import gitlab_history as history
from ocr_toolkit import gitlab_history_groups as groups
from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.diagrams.contracts import DiagramResult, parse_submission
from ocr_toolkit.diagrams.persistence import diagram_payload
from ocr_toolkit.gitlab_history_groups import GroupHistory
from ocr_toolkit.local_reuse_session import PreviewFile
from ocr_toolkit.providers import gitlab_ci
from ocr_toolkit.review_range import ReviewRange
from tests.diagrams.support import flow_submission, references, sequence_submission
from tests.test_local_reuse_session import _edit, _review_preview, load_script

PARENT = "a" * 40
HEAD = "b" * 40
BASE = "c" * 40


@pytest.mark.parametrize(
    ("name", "before", "after", "reason"),
    [
        ("edit.ts", "const x = 1", "const x = 2", None),
        ("info.yaml", "mode: off", "mode: on", "dependencies_unverified"),
        ("widget.newtype", "let x = 1;", "let x = 2;", None),
        ("edit.py", "def f(): return 1", "def f(x): return x", "shared_declarations"),
        ("page.md", "# Old", "[site](outside.md)", None),
        ("page.md", "[site](outside.md)", "# New", None),
        ("page.md", "# Old", "[site](missing.md)", "ambiguous_links"),
        ("page.md", "# Old", "[site](broken)", "ambiguous_links"),
        ("page.md", "# Old", "x" * 64_001, None),
        ("edit.any", "def f(): return 1", "# padding\n" * 6500 + "def f(): return 2", None),
        ("edit.any", "# padding\n" * 6500 + "def f(): return 1", "def f(): return 2", None),
        ("page.md", "# Old", "See other.md", "no_independent_files"),
        ("page.md", "# Old", "# New", None),
        ("edit.py", "# note", "# new note", "dependencies_unverified"),
        ("page.md", "#!tool\n# Old", "# New", "dependencies_unverified"),
        ("edit.py", "def unfinished(", "def f(): pass", "dependencies_unverified"),
        ("edit.py", "def f(): pass", "def unfinished(", "dependencies_unverified"),
    ],
    ids=[
        "typescript",
        "yaml",
        "new-native-type",
        "signature",
        "link",
        "removed-link",
        "missing",
        "broken-chain",
        "size",
        "grow",
        "shrink",
        "empty",
        "clean",
        "no-function",
        "executable-data",
        "invalid-prior-input",
        "invalid-current-input",
    ],
)
def test_selection_reports_one_closed_reason_or_proposes_verified_files(
    job, tmp_path, monkeypatch, capsys, name, before, after, reason
):
    """Keep policy decisions separate from transport failures on two immutable trees."""
    module = load_script()
    env = module.execution._isolated_probe_environment(tmp_path / "home")
    root, base, parent = module.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=name,
        baseline="# Initial",
        changed=before,
        context_files={
            "other.md": "# Unrelated",
            "outside.md": "# Separate",
            "broken": "[bad](absent)",
        },
    )
    head = _edit(root, env, {name: after})
    monkeypatch.chdir(root)
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    paths = {name, "other.md"}
    body = dict(
        job={**history._job(), "head": parent, "pipeline": 11, "job": 21},
        scope="scope",
        paths=history._paths(paths),
        clean=history._paths(paths),
    )
    history.publish(body, open_paths=set())
    raw = json.loads(history.ARTIFACT.read_bytes())
    monkeypatch.setattr(history, "previous_inventory", lambda *_, **kw: (parent, 11, 21, raw))
    run = history.History(ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()))
    proposal = run.narrow(_review_preview(dict.fromkeys(paths, True)), ["review"])
    if reason:
        assert proposal is None
        assert capsys.readouterr().err == ""
        history.report_selection(run)
        assert capsys.readouterr().err == f"GitLab history: full review, reason={reason}\n"
    else:
        assert proposal == (["review", "--exclude", "other.md"], {"other.md"})
        assert capsys.readouterr().err == ""
    assert set(run.full) == paths


@pytest.mark.parametrize("removed", [False, True])
def test_large_unchanged_inputs_and_link_round_trip(job, tmp_path, monkeypatch, removed):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    prefix = "padding " * 8100 + "\n"
    linked = prefix + "[route](routes/chain%2Done)"
    before, after = (linked, "plain") if removed else ("plain", linked)
    root, base, parent = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="notes.md",
        baseline="initial",
        changed=before,
        context_files={
            "routes/chain-one": prefix + "[next](two)\n",
            "routes/two": "[cycle](chain-one) [return](../consumer%2Dside.item#heading)",
            "consumer-side.item": prefix + "result",
            "large.opaque": prefix,
            "reader.opaque": prefix + "[read](consumer%2Dside.item)\n",
            "independent.md": "unrelated",
        },
    )
    head = _edit(root, env, {"notes.md": after})
    monkeypatch.chdir(root)
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    paths = {"notes.md", "consumer-side.item", "large.opaque", "reader.opaque", "independent.md"}
    history.publish(
        dict(
            job={**history._job(), "head": parent, "pipeline": 11, "job": 21},
            scope="scope",
            paths=history._paths(paths),
            clean=history._paths(paths),
        ),
        open_paths=set(),
    )
    raw = json.loads(history.ARTIFACT.read_bytes())
    monkeypatch.setattr(history, "previous_inventory", lambda *_, **kw: (parent, 11, 21, raw))
    run = history.History(ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()))
    assert run.propose(_review_preview(dict.fromkeys(paths, True))) == {
        "independent.md",
        "large.opaque",
    }


@pytest.mark.parametrize("topology", ["grandparent", "merge"])
def test_signed_ancestor_cannot_replace_the_only_git_parent(job, tmp_path, monkeypatch, topology):
    """A valid job and matching final trees cannot prove the intervening edges."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, base, prior = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="edit.md",
        baseline="# Initial",
        changed="# Draft",
        context_files={"other.md": "# Separate"},
    )
    intervening = _edit(root, env, {"edit.md": "# Intermediate"})
    head = _edit(root, env, {"edit.md": "# Revised"})
    if topology == "merge":
        head = execution._run(
            [
                "git",
                "commit-tree",
                f"{head}^{{tree}}",
                "-p",
                prior,
                "-p",
                intervening,
                "-m",
                "Two parents",
            ],
            cwd=root,
            env=env,
        ).strip()
    monkeypatch.chdir(root)
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", base)
    paths = {"edit.md", "other.md"}
    history.publish(
        dict(
            job={**history._job(), "head": prior, "pipeline": 11, "job": 21},
            paths=history._paths(paths),
            clean=history._paths(paths),
            scope="scope",
        ),
        open_paths=set(),
    )
    raw = json.loads(history.ARTIFACT.read_bytes())
    monkeypatch.setattr(history, "previous_inventory", lambda *_, **kw: (prior, 11, 21, raw))
    run = history.History(ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()))
    assert run.narrow(_review_preview(dict.fromkeys(paths, True)), ["review"]) is None
    assert run.fallback == history.FullReason.PARENT_UNAVAILABLE


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("scope", "settings_changed"),
        ("signature", "invalid_proof"),
        ("bad_encoding", "invalid_proof"),
        ("unsigned_field", "invalid_proof"),
        ("other_domain", "invalid_proof"),
        ("missing_scope", "invalid_proof"),
        ("paths", "file_set_changed"),
        ("mode", "file_set_changed"),
        ("invalid_artifact", "invalid_proof"),
        ("ancestry", "parent_unavailable"),
        ("shallow", "parent_unavailable"),
        ("ancestry_timeout", "budget_exhausted"),
        ("absent_commit", "parent_unavailable"),
        ("unchanged", "no_changes"),
        ("no_match", "no_clean_match"),
    ],
)
def test_parent_fallback_requires_the_specific_evidence(job, monkeypatch, capsys, case, reason):
    from ocr_toolkit.evidence.repository import RepositoryObject, ShallowAncestryUnavailable
    from tests.support import PROJECT_ROOT

    monkeypatch.chdir(PROJECT_ROOT)
    paths = {"first.md", "other.md"}
    body = dict(
        job={**history._job(), "head": PARENT, "pipeline": 11, "job": 21},
        paths=history._paths(paths if case != "paths" else {"first.md"}),
        clean=history._paths({"first.md"}),
        scope="previous" if case == "scope" else "scope",
    )
    if case == "missing_scope":
        del body["scope"]
    raw = {
        "body": body,
        "mac": "invalid" if case == "signature" else history._mac("inventory", body),
    }
    if case == "bad_encoding":
        raw["mac"] = "é"
    if case == "unsigned_field":
        raw["extra"] = "unbound"
    if case == "other_domain":
        raw["mac"] = history._mac("probe-chain-v2", body)
    monkeypatch.setattr(
        history,
        "previous_inventory",
        lambda *_, **kw: (PARENT, 11, 21, None if case == "invalid_artifact" else raw),
    )

    def ancestry(*_):
        if case == "ancestry_timeout":
            raise history.RepositoryReadTimeout("expired")
        if case == "shallow":
            raise ShallowAncestryUnavailable("unavailable")
        return case != "ancestry"

    if case != "absent_commit":
        monkeypatch.setattr(history.GitRepositoryReader, "is_sole_parent", ancestry)

    def objects(_, ref):
        return [
            RepositoryObject(
                p,
                "100755" if case == "mode" and ref == HEAD else "100644",
                "blob",
                ref if case != "unchanged" and p == "first.md" else BASE,
            )
            for p in paths
        ]

    monkeypatch.setattr(history.GitRepositoryReader, "list_objects", objects)

    def unexpected_scan(*args, **kwargs):
        pytest.fail("no unchanged clean entry warrants a dependency scan")

    monkeypatch.setattr(history.local, "_independent_paths", unexpected_scan)
    run = history.History(ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()))
    assert run.narrow(_review_preview(dict.fromkeys(paths, True)), []) is None
    history.report_selection(run)
    assert capsys.readouterr().err == f"GitLab history: full review, reason={reason}\n"


@pytest.mark.parametrize("budget", [0, 1, "read_timeout", "oversize"])
@pytest.mark.parametrize("independent_clean", [False, True])
def test_import_budget_preserves_unaffected_clean_candidates(
    job, tmp_path, monkeypatch, budget, independent_clean
):
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="edit.md",
        baseline="initial",
        changed="first",
        context_files={"helper.py": "def helper(): return 1\n"},
    )
    parent = _edit(root, env, {"consumer.py": "import helper\n", "independent.md": "unrelated"})
    head = _edit(root, env, {"edit.md": "second"})
    monkeypatch.chdir(root)
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    paths = {"consumer.py", "independent.md", "edit.md"}
    clean = {"consumer.py"} | ({"independent.md"} if independent_clean else set())
    body = dict(
        job={**history._job(), "head": parent, "pipeline": 11, "job": 21},
        paths=history._paths(paths),
        clean=history._paths(clean),
        scope="scope",
    )
    history.publish(body, open_paths=set())
    raw = json.loads(history.ARTIFACT.read_bytes())
    monkeypatch.setattr(history, "previous_inventory", lambda *_, **kw: (parent, 11, 21, raw))
    preview = _review_preview(dict.fromkeys(paths, True))
    run = history.History(ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()))
    assert run.propose(preview) == clean
    if isinstance(budget, int):
        monkeypatch.setattr(history.local, "MAX_TOTAL_SOURCE_BYTES", budget)
    else:

        def refused(_, ref, path):
            assert ref == head and path == "helper.py"
            if budget == "read_timeout":
                raise history.RepositoryReadTimeout("expired")
            raise history.RepositoryReadBudget("oversized")

        monkeypatch.setattr(history.GitRepositoryReader, "read_blob", refused)
    run = history.History(ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()))
    proposal = run.narrow(preview, ["review"])
    if independent_clean:
        assert proposal == (["review", "--exclude", "independent.md"], {"independent.md"})
    else:
        expected = "file_too_large" if budget == "oversize" else "budget_exhausted"
        assert proposal is None and run.fallback == expected


def test_fallback_keeps_private_errors_out_of_the_job(job, monkeypatch, capsys):
    run = history.History(ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()))
    raw = _review_preview({"private.md": True})

    def failed(*args, **kwargs):
        raise OSError("private.md " + job["GITLAB_API_TOKEN"])

    monkeypatch.setattr(history, "previous_inventory", failed)
    for preview, code in (
        (_review_preview({}), "preview_invalid"),
        (_review_preview({f"file{i}": True for i in range(513)}), "budget_exhausted"),
        (_review_preview({"private.md": False}), "excluded_files"),
        (b"invalid private.md", "preview_invalid"),
        (raw, "parent_unavailable"),
    ):
        assert run.narrow(preview, []) is None
        history.report_selection(run)
        assert capsys.readouterr().err == f"GitLab history: full review, reason={code}\n"
    assert list(run.full) == ["private.md"]


@pytest.mark.parametrize(
    ("paths", "reason"),
    [
        ({"readme", "README"}, "preview_invalid"),
        ({f"long-file-{n:03}-" + "x" * 60 for n in range(500)}, "budget_exhausted"),
    ],
    ids=["ambiguous-paths", "oversize-argument"],
)
def test_unrepresentable_exclusions_keep_full_dispatch(monkeypatch, paths, reason):
    run = history.History(ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()))
    run.full = history.local._preview(_review_preview(dict.fromkeys(paths | {"changed"}, True)))
    monkeypatch.setattr(run, "propose", lambda _: paths)
    assert run.narrow(b"", ["review"]) is None
    assert run.fallback == reason and not run.skipped


@pytest.mark.parametrize(
    "case",
    [
        "complete",
        "missing",
        "expired",
        "previous_limit",
        "nul",
        "--batch-check",
        "--batch",
        "deadline",
    ],
)
def test_dependency_scan_uses_the_two_immutable_trees(job, tmp_path, monkeypatch, case):
    """Scan every selected object and both sides of edits before skipping a clean file."""
    import subprocess

    from ocr_toolkit.review_limits import MAX_FILES

    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    edit = "notes.md"
    previous = "x" * (history.MAX_SOURCE_BYTES + 1) if case == "previous_limit" else "First draft"
    root, base, _ = execution._synthetic_repo(
        tmp_path, env, source_path=edit, baseline="Start", changed=previous
    )
    count = MAX_FILES - 1 if case == "complete" else 2
    files = {f"module{i:03}.newtype": f"let value = {i};" for i in range(count)}
    if case == "nul":
        files[max(files)] += "\0"
    parent = _edit(root, env, files)
    head = _edit(root, env, {edit: "Revised draft"})
    # Neither the index nor a working-tree file can supply the new contents.
    (root / edit).write_text("[ambiguous](missing.md)")
    monkeypatch.chdir(root)
    monkeypatch.setenv("CI_COMMIT_SHA", head)
    paths = {edit, *files}
    body = dict(
        job={**history._job(), "head": parent, "pipeline": 11, "job": 21},
        paths=history._paths(paths),
        clean=history._paths(set(files)),
        scope="scope",
    )
    history.publish(body, open_paths=set())
    raw = json.loads(history.ARTIFACT.read_bytes())
    monkeypatch.setattr(history, "previous_inventory", lambda *_, **kw: (parent, 11, 21, raw))
    batches = []
    read_blobs = history.GitRepositoryReader.read_blobs
    git_run = subprocess.run

    def delayed(command, **kwargs):
        if command[-1] == case:
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return git_run(command, **kwargs)

    def batch(reader, entries, **limits):
        batches.append(tuple(entry.path for entry in entries))
        if case == "deadline":
            reader.deadline = 0
        blobs = read_blobs(reader, entries, **limits)
        if case == "missing":
            del blobs[entries[-1].path]
        if case == "expired" and len(batches) == 2:
            monkeypatch.setattr(history, "monotonic", lambda: reader.deadline + 1)
        return blobs

    def single(*args):
        pytest.fail("the immutable trees were already listed")

    monkeypatch.setattr(history.GitRepositoryReader, "read_blobs", batch)
    monkeypatch.setattr(history.GitRepositoryReader, "read_blob", single)
    monkeypatch.setattr(subprocess, "run", delayed)
    run = history.History(ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()))
    proposal = run.narrow(_review_preview(dict.fromkeys(paths, True)), ["review"])
    if case == "complete":
        assert proposal is not None and proposal[1] == set(files)
        # Selected sources and the repository-wide path scan each read both trees.
        assert batches[0] == batches[-1] == (edit,)
        assert batches[1] == tuple(sorted(paths))
        assert paths <= set().union(*batches[2:-1])
        assert not run.skipped
        assert run.confirm(_review_preview({p: p == edit for p in paths}), proposal[1])
        assert run.skipped == set(files)
    else:
        assert proposal is None and not run.skipped
        assert (
            run.fallback
            == {
                "missing": "other",
                "expired": "budget_exhausted",
                "--batch-check": "budget_exhausted",
                "--batch": "budget_exhausted",
                "deadline": "budget_exhausted",
                "previous_limit": "file_too_large",
                "nul": "other",
            }[case]
        )


@pytest.mark.parametrize(
    "outcome", ["reordered", "mismatch", "rejection", "confirmed", "oversize", "profile", "gitlink"]
)
def test_second_preview_decides_dispatch_and_reports_once(
    job, tmp_path, monkeypatch, capsys, outcome
):
    """Unconfirmed exclusions must never reach the main command."""
    run = history.History(ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()))
    paths = {"first.md": True, "other.md": True}
    run.full = history.local._preview(_review_preview(paths))
    monkeypatch.setattr(run, "propose", lambda _: {"other.md"})
    requests = []

    def preview(args, **kwargs):
        if outcome != "profile":
            assert kwargs["retain_preview"]
        rows = paths.copy()
        if "--exclude" in args:
            if outcome == "oversize":
                raise history.local.PreviewLimit("rows", 513, 512)
            if outcome == "rejection":
                raise review_runner.BackgroundPreviewUnclassified(1)
            rows["other.md" if outcome == "confirmed" else "first.md"] = False
            if outcome == "reordered":
                rows = {"other.md": False, "first.md": True}
        return review_runner.BackgroundQualification(preview_stdout=_review_preview(rows))

    def dispatch(result, stderr, args, **kwargs):
        requests.append(args)
        return 0

    monkeypatch.setattr(review_runner, "_qualify_review_background", preview)
    monkeypatch.setattr(review_runner, "run_review", dispatch)
    full_args = ["--from", BASE, "--to", HEAD]
    code, _ = review_runner._run_background_qualified_review(
        tmp_path / "out",
        tmp_path / "err",
        full_args,
        ocr_binary="ocr",
        session_home=tmp_path,
        artifacts=review_runner.repository_artifacts(tmp_path),
        refs=review_runner.ReviewRefs(BASE, HEAD),
        identity=review_runner.ReviewIdentity(HEAD, BASE, None, "off", None, BASE, "local"),
        gitlink_detected=outcome == "gitlink",
        state=review_runner.ReviewRunState(
            history=None if outcome in {"profile", "gitlink"} else run, gitlab_reuse=True
        ),
    )
    notices = [line for line in capsys.readouterr().err.splitlines() if "GitLab history" in line]
    if outcome == "gitlink":
        assert code == 2 and requests == [] and notices == []
        return
    assert code == 0
    if outcome == "confirmed":
        assert run.skipped == {"other.md"}
        assert requests == [[*full_args, "--exclude", "other.md"]]
        assert notices == ["GitLab history: reusing 1 clean files."]
    else:
        assert not run.skipped and requests == [full_args]
        reason = {
            "mismatch": "preview_mismatch",
            "reordered": "preview_mismatch",
            "rejection": "preview_invalid",
            "profile": "profile",
            "oversize": "budget_exhausted",
        }[outcome]
        assert notices == [f"GitLab history: full review, reason={reason}"]


@pytest.mark.parametrize("completion", ["subprocess_timeout", "darwin_timeout", "late_success"])
def test_optional_history_preview_deadline_restores_full_review(tmp_path, monkeypatch, completion):
    """A timed-out candidate cannot replace the original native selection or background."""

    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="first.md",
        baseline="# Initial\n",
        changed="# Changed\n",
        context_files={"other.md": "# Before\n"},
    )
    head = _edit(root, env, {"other.md": "# After\n"})
    monkeypatch.chdir(root)
    reader = review_runner.GitRepositoryReader(root, local_only=True)
    projection = review_runner.make_gitlink_projection(
        reader, review_runner.plan_review_input(reader, base, head)
    )
    artifacts = review_runner.repository_artifacts(root)
    review_runner.prepare_artifact_directory(artifacts)
    bootstrap = "Original review context\n"
    review_runner.write_private_text(artifacts.bootstrap, bootstrap)
    full_args = ["--from", base, "--to", head, "--background-file", str(artifacts.bootstrap)]
    paths = {"first.md": True, "other.md": True}
    run = history.History(
        ReviewRange(base, head),
        "scope",
        ForbiddenMatcher.compile(()),
        full=history.local._preview(_review_preview(paths)),
        groups=GroupHistory(items={}, discussion=None, eligible=True, live={}),
    )
    monkeypatch.setattr(run, "propose", lambda _: {"other.md"})
    ocr_binary = "/synthetic/ocr"
    calls = []
    clock = 0.0
    monkeypatch.setattr(review_runner, "time", SimpleNamespace(monotonic=lambda: clock))

    def native(args, *, stdout, env, timeout=None, **_kwargs):
        nonlocal clock
        calls.append(tuple(args))
        assert env == review_runner._ocr_child_environment(projection.child_environment())
        assert args[0] == "review" and args[-1] == "--preview"
        background = Path(args[args.index("--background-file") + 1])
        if "--exclude" in args:
            assert args[args.index("--exclude") + 1] == "other.md"
            assert background != artifacts.bootstrap
            supplemented = background.read_text()
            assert supplemented.startswith(bootstrap)
            row = supplemented.split("<prior_work>", 1)[1].split("</prior_work>", 1)[0]
            assert json.loads(row) == ["other.md", "modified", 1, 1]
            assert timeout == 10
            if completion != "late_success":
                raise subprocess.TimeoutExpired(args, timeout)
            clock += 11
            stdout.write(_review_preview({**paths, "other.md": False}))
        else:
            assert args == ["review", *full_args, "--preview"]
            assert background.read_text() == bootstrap
            assert timeout is None
            stdout.write(_review_preview(paths))
        return 0

    system_run = subprocess.run

    def shell(argv, **kwargs):
        if argv[0] == ocr_binary:
            return subprocess.CompletedProcess(argv, native(argv[1:], **kwargs))
        return system_run(argv, **kwargs)

    def dispatch(_result, _stderr, args, **kwargs):
        calls.append("dispatch")
        assert args == full_args
        assert artifacts.bootstrap.read_text() == bootstrap
        assert kwargs["child_environment"] == projection.child_environment()
        assert kwargs.get("darwin_ocr") is guard
        return 0

    monkeypatch.setattr(review_runner.subprocess, "run", shell)
    monkeypatch.setattr(review_runner, "run_review", dispatch)
    guard = SimpleNamespace(path=ocr_binary, run=native) if completion == "darwin_timeout" else None
    code, qualified = review_runner._run_background_qualified_review(
        tmp_path / "out",
        tmp_path / "err",
        full_args,
        ocr_binary=ocr_binary,
        session_home=tmp_path,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs(base, head),
        identity=review_runner.ReviewIdentity(head, base, None, "enriched", None, base, "local"),
        projection=projection,
        state=review_runner.ReviewRunState(history=run, gitlab_reuse=True, darwin_ocr=guard),
    )
    assert code == 0
    assert not run.skipped and run.fallback == "budget_exhausted"
    assert qualified.supplemented_background is None
    assert qualified.selected_diff == projection.ordinary_diff and not qualified.excluded_diff
    assert qualified.preview_stdout == _review_preview(paths)
    assert len(calls) == 3 and calls[-1] == "dispatch"
    assert not list(tmp_path.glob("background-preview-*"))


def test_failed_producer_reports_separately_from_full_selection(job, capsys):
    run = history.History(ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()))
    run.full = history.local._preview(_review_preview({"first.md": True}))
    result = {"_ocr_toolkit": {"review_coverage": {"excluded": 1}}}
    run.seal(result)
    assert history.KEY not in result
    assert capsys.readouterr().err == "GitLab history: no inventory, reason=excluded_files\n"
    result["_ocr_toolkit"]["review_coverage"]["excluded"] = 0
    result["warnings"] = ["private warning"]
    run.seal(result)
    assert history.KEY not in result
    assert capsys.readouterr().err == "GitLab history: no inventory, reason=warnings\n"
    del result["warnings"]
    run.seal(result)
    assert history.KEY not in result
    assert capsys.readouterr().err == "GitLab history: no inventory, reason=unverified_trace\n"
    run.verified_paths = set(run.full)
    run.seal(result)
    assert history.KEY not in result
    assert capsys.readouterr().err == "GitLab history: no inventory, reason=no_eligible_groups\n"
    run.clean = set(run.full)
    result = {
        "_ocr_toolkit": {"review_coverage": {"excluded": 0}, "publication": {"state": "passed"}},
        "comments": [{"path": "first.md"}],
    }
    run.seal(result)
    assert history.KEY not in result
    assert capsys.readouterr().err == "GitLab history: no inventory, reason=findings\n"
    result["_ocr_toolkit"]["publication"]["state"] = "blocked"
    run.seal(result)
    assert history.KEY not in result
    assert capsys.readouterr().err == "GitLab history: no inventory, reason=publication\n"


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, str]:
    """Describe a detached MR job without using actual runner credentials."""
    env = dict(
        CI_API_V4_URL="https://gitlab.example.invalid/api/v4",
        CI_PROJECT_ID="7",
        CI_MERGE_REQUEST_SOURCE_PROJECT_ID="7",
        CI_MERGE_REQUEST_PROJECT_ID="7",
        CI_MERGE_REQUEST_IID="9",
        CI_JOB_ID="22",
        CI_PIPELINE_ID="12",
        CI_JOB_NAME="review",
        CI_PIPELINE_SOURCE="merge_request_event",
        CI_MERGE_REQUEST_EVENT_TYPE="detached",
        CI_COMMIT_SHA=HEAD,
        CI_MERGE_REQUEST_DIFF_BASE_SHA=BASE,
        GITLAB_API_TOKEN="synthetic-bot",
    )
    monkeypatch.chdir(tmp_path)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return env


def test_history_export_does_not_expose_a_partial_or_overwrite_a_prior_file(job, monkeypatch):
    def full(_fd):
        assert not history.ARTIFACT.exists()
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(history.os, "fsync", full)
        with pytest.raises(OSError, match="disk full"):
            history.write_inventory(b"interrupted")
    assert not history.ARTIFACT.exists()
    history.write_inventory(b"original")
    with pytest.raises(FileExistsError):
        history.write_inventory(b"retry")
    assert history.ARTIFACT.read_bytes() == b"original"
    assert not list(Path.cwd().glob(".ocr-history-*"))


@pytest.mark.parametrize("kind", ["flow", "nested", "new_target", "unused"])
def test_diagram_evidence_vetoes_only_cited_whole_groups(job, kind):
    refs = ReviewRange(BASE, HEAD)
    target = "packets.py"
    paths = {"app.py", target, "sibling.py", "independent.py"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {}, observed=True)
    cited = dict(members=list(map(groups._tag, [target, "sibling.py"])), eligible=True)
    owner = dict(members=[groups._tag("app.py")], eligible=False)
    independent = dict(members=[groups._tag("independent.py")], eligible=True)
    view.fresh = [owner, independent]
    skipped = set()
    if kind == "new_target":
        skipped = {target, "sibling.py"}
        view.retained = [cited]
    else:
        view.fresh.append(cited)
    run = history.History(
        refs,
        "scope",
        ForbiddenMatcher.compile(()),
        groups=view,
        diagram=True,
        full={path: PreviewFile("modified", 1, 1, True, "") for path in paths},
        skipped=skipped,
    )
    if kind == "unused":
        diagram = DiagramResult("on", "not-generated")
    else:
        raw = sequence_submission() if kind == "nested" else flow_submission()
        raw.update(base_sha=BASE, head_sha=HEAD)
        if kind == "nested":
            branch = raw["diagram"]["steps"][1]["branches"][0]
            branch["steps"][1]["branches"][0]["steps"][0]["references"] = references(target)
        else:
            raw["diagram"]["edges"][0]["references"] = references(target)
        diagram = DiagramResult(
            "on", "generated", submission=parse_submission(raw, expected_range=refs), calls=1
        )
    result = {
        "_ocr_toolkit": {
            "diagram": diagram_payload(diagram),
            "publication": {"state": "passed"},
            "review_coverage": {
                "excluded": len(skipped),
                "exclusion_reasons": {"user_exclude": len(skipped)},
            },
        }
    }
    if skipped:
        with pytest.raises(history.Fallback):
            run.seal(result, exit_code=0)
        assert history.KEY not in result and cited["eligible"]
        return
    run.seal(result, exit_code=0)
    proof = history.verify(result)
    assert proof["body"]["groups"] == [owner, independent, cited]
    assert independent["eligible"] and not owner["eligible"]
    assert cited["eligible"] is (kind == "unused")
    assert target not in json.dumps(proof)


def _group_builder(view):
    by_tag = {groups._tag(p): p for p in view.items}

    def group(*members, reads=(), diffs=(), eligible=True):
        record = dict(
            job=10,
            members=list(map(groups._tag, members)),
            eligible=eligible,
            reads=list(map(groups._tag, reads)),
            diffs=list(map(groups._tag, diffs)),
        )
        record["inputs"] = view._inputs(record, by_tag)
        return record

    return group


def test_header_only_transition_preserves_only_independent_groups(job, monkeypatch):
    preview = dict.fromkeys(
        ("empty", "peer", "reader", "other"), PreviewFile("added", 0, 0, True, "")
    )
    view = GroupHistory({p: (p, "original") for p in preview}, "digest", True, {})
    group = _group_builder(view)
    prior = dict(
        discussion="digest",
        partition=groups._partition(preview),
        groups=[group("empty", "peer"), group("reader", reads=("empty",)), group("other")],
        unlinked=[],
    )
    monkeypatch.setattr(groups, "_chain", lambda *args, **kwargs: prior)
    run = history.History(
        ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()), full=preview
    )
    preview["empty"] = PreviewFile("added", 0, 0, False, "unchanged")
    assert run.inventory_scope() == "scope"
    allowed = view.previous_members(view.parent(run), preview, set(), set())
    assert view.candidates(prior, allowed) == {"other"}
    prior["groups"] = [group("peer"), group("reader", reads=("empty",)), group("other")]
    fresh = dict(group("empty"), findings=0)
    assert not groups._can_renew(prior, fresh)
    prior["unchanged"] = [groups._tag("empty")]
    assert groups._can_renew(prior, fresh)
    assert not groups._can_renew(prior, dict(fresh, reads=[groups._tag("peer")]))
    assert not groups._can_renew(prior, dict(fresh, findings=1))
    preview["empty"] = PreviewFile("added", 2, 0, True, "")
    with pytest.raises(history.Fallback):
        view.previous_members(view.parent(run), preview, set(), set())
    allowed = view.previous_members(view.parent(run), preview, set(), {"empty"})
    assert view.candidates(prior, allowed) == {"peer", "other"}
    preview["empty"] = PreviewFile("added", 0, 0, False, "user_exclude")
    assert run.inventory_scope() != "scope"
    with pytest.raises(history.Fallback):
        view.parent(run)


@pytest.mark.parametrize("restored", [False, True])
def test_header_only_inventory_survives_another_addition(job, monkeypatch, restored):
    preview = {"peer": PreviewFile("added", 1, 0, True, "")}
    empty = PreviewFile("added", 0, 0, False, "unchanged")
    if restored:
        preview["empty"] = empty
    view = GroupHistory({"peer": ("peer", "original")}, "digest", True, {})
    prior = dict(
        discussion="digest",
        partition=groups._partition(preview),
        groups=[dict(_group_builder(view)("peer"), findings=0)],
        unchanged=[groups._tag("empty")] if restored else [],
        unlinked=[],
    )
    monkeypatch.setattr(groups, "_chain", lambda *args, **kwargs: prior)
    preview["empty"] = preview["peer"] if restored else empty
    preview["new"] = preview["peer"]
    run = history.History(
        ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()), full=preview
    )
    assert view.parent(run) is prior
    if restored:
        allowed = view.previous_members(prior, preview, {"new"}, {"new", "empty"})
        assert view.candidates(prior, allowed) == {"peer"}


def test_candidate_closure_preserves_whole_groups_and_transitive_consumers(job):
    paths = {"first", "second", "consumer", "caller", "other"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    group = _group_builder(view)
    prior = dict(
        groups=[
            group("first", "second"),
            group("consumer", reads=("second",)),
            group("caller", diffs=("consumer",)),
            group("other"),
        ],
        unlinked=[],
    )
    assert view.candidates(prior, paths) == paths
    assert view.candidates(prior, paths - {"first"}) == {"other"}
    assert view.candidates({**prior, "unlinked": [groups._tag("first")]}, paths) == {"other"}
    view.items["first"] = ("first", "changed")
    assert view.candidates(prior, paths) == {"other"}
    assert view.retained == [prior["groups"][-1]]


def test_history_lookup_charges_all_parents_against_one_budget(monkeypatch):
    body = {"groups": ["group"]}
    lookup = history.HistoryLookup(deadline=25, remaining=2 * len(history.canonical_json(body)))

    def read(child, scope, *, domain, deadline, lookup):
        assert deadline == 25 and lookup.deadline == deadline
        return body

    monkeypatch.setattr(history, "read_parent_inventory", read)
    for _ in range(2):
        assert lookup.parent({}, "scope", groups.DOMAIN) == body
    assert lookup.remaining == 0
    with pytest.raises(history.Fallback, match="history_limit"):
        lookup.parent({}, "scope", groups.DOMAIN)


@pytest.mark.parametrize("case", ["slow_git", "expired", "missing_origin", "malformed"])
def test_group_chain_requires_timely_and_bounded_origin(job, monkeypatch, case):
    from types import SimpleNamespace

    clock = 10
    monkeypatch.setattr(
        groups, "time", SimpleNamespace(monotonic=lambda: clock, time=lambda: 1000000)
    )
    edges = []

    def read(child, scope, *, domain, deadline, lookup):
        edges.append(child["job"])
        if len(edges) > 1:
            raise history.Fallback(history.FullReason.PARENT_UNAVAILABLE)
        assert deadline == 25 and domain == groups.DOMAIN
        parent = {**child, "head": PARENT, "job": child["job"] - 1}
        body = dict(
            version=2,
            job=parent,
            scope=scope,
            partition="stable",
            discussion="d",
            created=1000000,
            unlinked=[],
            eligible=True,
            parent=None,
            groups=[
                dict(
                    members=["file"],
                    job=parent["job"],
                    origin="x",
                    reads=[],
                    diffs=[],
                    inputs="i",
                    eligible=True,
                    findings=0,
                )
            ],
        )
        if case == "expired":
            body["created"] -= groups.MAX_AGE + 1
        if case == "missing_origin":
            body["parent"] = "missing"
            body["groups"][0]["eligible"] = False
        if case == "malformed":
            body["groups"] = [None]
        return body

    def verify(*_args):
        nonlocal clock
        if case == "slow_git":
            clock = 26
        return True

    monkeypatch.setattr(history, "read_parent_inventory", read)

    def reader(_root, *, deadline, command_timeout, local_only):
        assert deadline == 25 and command_timeout == 5 and local_only
        return SimpleNamespace(is_sole_parent=verify)

    monkeypatch.setattr(groups, "GitRepositoryReader", reader)
    with pytest.raises((history.Fallback, TimeoutError)) as exc:
        groups._chain("scope")
    if case == "slow_git":
        assert isinstance(exc.value, TimeoutError)
    else:
        assert (
            str(exc.value)
            == {
                "malformed": "invalid_proof",
                "expired": "history_limit",
                "missing_origin": "parent_unavailable",
            }[case]
        )
    assert edges == ([22, 21] if case == "missing_origin" else [22])


def test_ancestor_pipeline_must_precede_its_immediate_child(job, monkeypatch):
    child = {**history._job(), "head": PARENT, "pipeline": 9, "job": 19}
    ancestor = "e" * 40

    def page(url, *_args, **_kwargs):
        if url.endswith("/repository/commits/" + PARENT):
            return {"id": PARENT, "parent_ids": [ancestor]}, False
        assert url.endswith("/merge_requests/9/pipelines?per_page=100")
        # 10 would be admitted against the current runner's pipeline 12.
        return [
            dict(id=10, sha=ancestor, status="success", source="merge_request_event", project_id=7)
        ], False

    monkeypatch.setattr(gitlab_ci, "_read_page", page)
    with pytest.raises(history.Fallback) as error:
        history.read_parent_inventory(child, "scope", domain="probe-chain-v2")
    assert error.value.reason == history.FullReason.PARENT_UNAVAILABLE
    assert history._job()["pipeline"] == 12


def test_reuse_is_explicit_and_needs_a_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same CLI option is opt-in for both invocation types."""
    parser = cli.build_parser()
    args = ["review", "--result", "out", "--stderr", "errors"]
    assert not parser.parse_args(args).reuse
    assert parser.parse_args([*args, "--reuse"]).reuse
    monkeypatch.delenv("CI_MERGE_REQUEST_IID", raising=False)
    with pytest.raises(review_runner.ReviewRunnerError, match="requires"):
        review_runner.run_evidence_review(Path("out"), Path("errors"), [], reuse=True)


@pytest.mark.parametrize("listing", ["pipelines", "jobs"])
@pytest.mark.parametrize("partial", ["unidentifiable", "extra_page"])
def test_parent_lookup_must_prove_unique_selection(job, monkeypatch, listing, partial):
    pipeline = dict(id=11, sha=PARENT, project_id=7, status="success", source="merge_request_event")
    producer = dict(
        id=21, name="review", status="success", commit=dict(id=PARENT), pipeline=pipeline
    )
    pages = {
        f"repository/commits/{HEAD}": dict(id=HEAD, parent_ids=[PARENT]),
        "merge_requests/9/pipelines?per_page=100": [pipeline],
        "pipelines/11/jobs?per_page=100": [producer],
    }
    key = (
        "merge_requests/9/pipelines?per_page=100"
        if listing == "pipelines"
        else "pipelines/11/jobs?per_page=100"
    )
    if partial == "unidentifiable":
        pages[key].append({})
    else:
        pages[key].extend({"id": i, "sha": BASE, "name": "other"} for i in range(100, 199))
        pages[key + "&page=2"] = [pages[key][0]]

    def read(url, token, **kwargs):
        assert not kwargs["artifact"], "uniqueness was not established"
        return pages[url.split("/projects/7/")[1]], False

    monkeypatch.setattr(gitlab_ci, "_read_page", read)
    with pytest.raises(gitlab_ci.GitLabProviderError) as failure:
        gitlab_ci.previous_inventory(HEAD, job)
    assert not isinstance(failure.value, gitlab_ci.NoParentJob)
    if partial == "extra_page":
        pages[key + "&page=2"] = []
        monkeypatch.setattr(
            gitlab_ci,
            "_read_page",
            lambda url, token, **kw: (
                ({"valid": True}, False) if kw["artifact"] else read(url, token, **kw)
            ),
        )
        assert gitlab_ci.previous_inventory(HEAD, job) == (PARENT, 11, 21, {"valid": True})


@pytest.mark.parametrize("signal", [False, True])
def test_parent_on_later_pages(job, monkeypatch, signal):
    pipeline = dict(id=11, sha=PARENT, project_id=7, status="success", source="merge_request_event")
    producer = dict(
        id=21, name="review", status="success", commit=dict(id=PARENT), pipeline=pipeline
    )
    others = [dict(id=i, sha=BASE, name="other") for i in range(100, 101 if signal else 200)]
    pages = {
        f"repository/commits/{HEAD}": (dict(id=HEAD, parent_ids=[PARENT]), False),
        "merge_requests/9/pipelines?per_page=100": (others, signal),
        "merge_requests/9/pipelines?per_page=100&page=2": ([pipeline], False),
        "pipelines/11/jobs?per_page=100": (others, signal),
        "pipelines/11/jobs?per_page=100&page=2": ([producer], False),
        "jobs/21/artifacts/.ocr-ci-history.json": ({"valid": True}, False),
    }

    def read(url, token, **kwargs):
        return pages[url.split("/projects/7/")[1]]

    monkeypatch.setattr(gitlab_ci, "_read_page", read)
    assert gitlab_ci.previous_inventory(HEAD, job) == (PARENT, 11, 21, {"valid": True})


@pytest.mark.parametrize("case", ["missing", "duplicate", "merge", "wrong_order"])
def test_batch_uses_only_exact_sole_parent(job, monkeypatch, case):
    cache = gitlab_ci.HistoryPages(pipelines={BASE: [dict(id=11, status="failed")]})
    target = dict(id=HEAD, parent_ids=[PARENT])
    other = dict(id=PARENT, parent_ids=[BASE])
    rows = {
        "missing": [other],
        "duplicate": [target, target],
        "merge": [dict(id=HEAD, parent_ids=[PARENT, BASE])],
        "wrong_order": [other, target],
    }[case]
    calls = []

    def read(url, token, **kwargs):
        calls.append(url)
        assert f"ref_name={BASE}..{HEAD}&first_parent=true" in url
        return rows, True

    monkeypatch.setattr(gitlab_ci, "_read_page", read)
    if case == "wrong_order":
        with pytest.raises(gitlab_ci.NoParentJob):
            gitlab_ci.previous_inventory(HEAD, job, listings=cache)
        with pytest.raises(gitlab_ci.GitLabProviderError, match="ineligible history pipeline"):
            gitlab_ci.previous_inventory(PARENT, job, listings=cache)
    else:
        with pytest.raises(gitlab_ci.GitLabProviderError) as failure:
            gitlab_ci.previous_inventory(HEAD, job, listings=cache)
        assert not isinstance(failure.value, gitlab_ci.NoParentJob)
    assert len(calls) == 1


def test_only_active_parent_job(job: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse ambiguous pipelines, replaced jobs and erased or incomplete producers."""
    pipeline = dict(id=11, sha=PARENT, project_id=7, status="success", source="merge_request_event")
    producer = dict(
        id=21, name="review", status="success", commit=dict(id=PARENT), pipeline=pipeline
    )
    pages: dict[str, Any] = {
        f"repository/commits/{HEAD}": dict(id=HEAD, parent_ids=[PARENT]),
        "merge_requests/9/pipelines?per_page=100": [dict(id=11, sha=PARENT, status="success")],
        "pipelines/11": pipeline,
        "pipelines/11/jobs?per_page=100": [producer],
        "jobs/21/artifacts/.ocr-ci-history.json": {"payload": "sample"},
    }

    def read(url: str, token: str, **kwargs: Any) -> tuple[object, bool]:
        assert token == job["GITLAB_API_TOKEN"]
        return pages[url.split("/projects/7/")[1]], False

    monkeypatch.setattr(gitlab_ci, "_read_page", read)
    assert gitlab_ci.previous_inventory(HEAD, job) == (PARENT, 11, 21, {"payload": "sample"})
    for key, value in list(pages.items()):
        if isinstance(value, list):
            pages[key] = []
            with pytest.raises(gitlab_ci.NoParentJob):
                gitlab_ci.previous_inventory(HEAD, job)
            for replacement in ([{}], value * 2, [dict(value[0], status="running")]):
                pages[key] = replacement
                with pytest.raises(ValueError) as failure:
                    gitlab_ci.previous_inventory(HEAD, job)
                assert not isinstance(failure.value, gitlab_ci.NoParentJob)
            pages[key] = value
    for mismatch in (
        dict(id=12),
        dict(project_id=8),
        dict(sha=HEAD),
        dict(source="push"),
        dict(status="running"),
    ):
        pages["pipelines/11"] = {**pipeline, **mismatch}
        with pytest.raises(gitlab_ci.GitLabProviderError):
            gitlab_ci.previous_inventory(HEAD, job)
    pages["pipelines/11"] = pipeline
    producer["erased_at"] = "today"
    with pytest.raises(ValueError):
        gitlab_ci.previous_inventory(HEAD, job)


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        ("partial_listing", "parent_unavailable"),
        ("lost_total", "parent_unavailable"),
        ("invalid_artifact", "invalid_proof"),
        ("nonfinite", "invalid_proof"),
        ("overflow", "invalid_proof"),
        ("deleted_artifact", "parent_unavailable"),
        ("partial_artifact", "parent_unavailable"),
    ],
)
def test_parent_lookup_distinguishes_transfer_from_invalid_proof(
    job, tmp_path, monkeypatch, capsys, failure, reason
):
    from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab

    pipeline = dict(id=11, sha=PARENT, project_id=7, status="success", source="merge_request_event")
    producer = dict(
        id=21, name="review", status="success", commit=dict(id=PARENT), pipeline=pipeline
    )
    pages = {
        f"repository/commits/{HEAD}": dict(id=HEAD, parent_ids=[PARENT]),
        "merge_requests/9/pipelines?per_page=100": [pipeline],
        "pipelines/11/jobs?per_page=100": [producer],
    }
    calls = []

    def serve(peer):
        endpoint = peer.path.removeprefix("/api/v4/projects/7/")
        calls.append(endpoint)
        if endpoint == "merge_requests/9/pipelines?per_page=100&page=2":
            data = (
                b"[]"
                if failure == "partial_listing"
                else json.dumps([dict(pipeline, id=8, sha=BASE)]).encode()
            )
        elif endpoint == "merge_requests/9/pipelines?per_page=100&page=3":
            # Even without a second total header we must reach page three
            # and reject the repeated pipeline ID.
            data = json.dumps([pipeline]).encode()
        elif endpoint in pages:
            data = json.dumps(pages[endpoint]).encode()
        else:
            assert endpoint == f"jobs/21/artifacts/{history.ARTIFACT.name}"
            if failure == "deleted_artifact":
                peer.send_error(404)
                return
            data = {
                "nonfinite": b'{"mac":"bad","body":{"value":NaN}}',
                "overflow": b'{"mac":"bad","body":{"value":1e9999}}',
            }.get(failure, b'{"private-proof":')
        peer.send_response(200)
        if failure == "partial_listing" and endpoint == "merge_requests/9/pipelines?per_page=100":
            peer.send_header("Link", '</api/v4/projects/7/pipelines?page=2>; rel="next"')
        if failure == "lost_total" and endpoint == "merge_requests/9/pipelines?per_page=100":
            peer.send_header("X-Total-Pages", "3")
        if failure == "partial_artifact" and endpoint.startswith("jobs/"):
            peer.send_header("X-Next-Page", "2")
        peer.send_header("Content-Type", "application/json")
        peer.send_header("Content-Length", str(len(data)))
        peer.end_headers()
        peer.wfile.write(data)

    monkeypatch.setattr(_GitLabHandler, "do_GET", serve)
    with _https_gitlab(tmp_path / "tls") as api:
        monkeypatch.setenv("CI_API_V4_URL", api)
        run = history.History(ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()))
        assert run.narrow(_review_preview({"first.md": True}), []) is None
        history.report_selection(run)
    assert capsys.readouterr().err == f"GitLab history: full review, reason={reason}\n"
    assert len(calls) == (3 if failure == "partial_listing" else 4)
    if failure == "lost_total":
        assert calls[-1].endswith("&page=3")


@pytest.mark.parametrize("exit_code", [0, 1])
def test_history_is_job_bound_and_rechecked(
    exit_code: int, job: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither an edited clean list nor a valid receipt for a replaced job suffices."""
    body = dict(
        job={**history._job(), "head": PARENT, "pipeline": 11, "job": 21},
        scope="scope",
        paths=history._paths({"a.py", "b.py"}),
        clean=history._paths({"a.py"}),
    )
    history.publish(body, open_paths=set())
    raw = json.loads(history.ARTIFACT.read_bytes())
    assert "a.py" not in history.ARTIFACT.read_text()
    assert job["GITLAB_API_TOKEN"] not in history.ARTIFACT.read_text()
    monkeypatch.setattr(history, "previous_inventory", lambda *_, **kw: (PARENT, 11, 21, raw))
    prior = history._previous("scope")
    with pytest.raises(ValueError):
        history._previous("other")
    run = history.History(
        ReviewRange(BASE, HEAD),
        "scope",
        ForbiddenMatcher.compile(()),
        previous=prior,
        full=history.local._preview(_review_preview({"a.py": True, "b.py": True})),
        skipped={"a.py"},
    )
    result: dict[str, Any] = {
        "_ocr_toolkit": {
            "review_coverage": {"excluded": 1, "exclusion_reasons": {"user_exclude": 1}}
        }
    }
    run.seal(result, exit_code=exit_code)
    assert history.verify(result.copy())["skipped"] == body["clean"]
    with pytest.raises(ValueError):
        history.verify({**result, "comments": []})
    raw["body"]["clean"] = []
    assert not history.producer_available(history.verify(result.copy()))
    monkeypatch.setattr(
        history,
        "previous_inventory",
        lambda *_, **kw: (PARENT, 11, 23, json.loads(history.ARTIFACT.read_bytes())),
    )
    assert not history.producer_available(history.verify(result.copy()))
    monkeypatch.setenv("GITLAB_API_TOKEN", "rotated")
    with pytest.raises(ValueError):
        history.verify(result.copy())


@pytest.mark.parametrize("warning", ["refiled", "omitted", "ordinary", "full"])
def test_previous_signed_handoff_cannot_hide_a_reassigned_finding(job, warning):
    """Recreate the earlier handoff format, including loss of warning text to DLP."""
    result = {
        "comments": [{"path": "b.py", "content": "Check the limit."}],
        "warnings": [{"type": "comment_refiled" if warning != "ordinary" else "other"}],
        "_ocr_toolkit": {"publication": {"state": "passed"}},
    }
    if warning == "omitted":
        result["warnings"] = []
        result["_ocr_toolkit"]["publication"] = {
            "state": "publication-filtered",
            "omitted": {"warnings": 1},
        }
    skipped = [] if warning == "full" else history._paths({"a.py"})
    proof = dict(body={"job": history._job()}, skipped=skipped, producer=None)
    result[history.KEY] = dict(proof=proof, mac=history._mac("handoff", [result, proof]))
    if warning in {"refiled", "omitted"}:
        with pytest.raises(ValueError, match="target"):
            history.verify(result)
    else:
        assert history.verify(result) == proof


def test_current_handoff_authenticates_the_raw_warning_check(job):
    run = history.History(
        ReviewRange(BASE, HEAD),
        "scope",
        ForbiddenMatcher.compile(()),
        full=history.local._preview(_review_preview({"a.py": True, "b.py": True})),
        skipped={"a.py"},
        relocation_checked=True,
    )
    result = {
        "comments": [{"path": "b.py", "content": "Check the limit."}],
        "warnings": [],
        "_ocr_toolkit": {
            "review_coverage": {"excluded": 1, "exclusion_reasons": {"user_exclude": 1}},
            "publication": {"state": "publication-filtered", "omitted": {"warnings": 1}},
        },
    }
    coverage = result["_ocr_toolkit"]["review_coverage"]
    coverage["exclusion_reasons"] = {"binary": 1}
    with pytest.raises(ValueError, match="invalid reuse coverage"):
        run.seal(result)
    assert history.KEY not in result
    coverage["exclusion_reasons"] = {"user_exclude": 1}
    run.seal(result, exit_code=0)
    assert history.verify(result.copy())["relocation_checked"] is True
    result[history.KEY]["proof"].pop("relocation_checked")
    with pytest.raises(ValueError, match="invalid history handoff"):
        history.verify(result)


def test_finding_and_dlp_exclusions(job: dict[str, str]) -> None:
    """Omit findings and reject filtering without attribution before projection."""
    full = {p: PreviewFile("added", 1, 0, True, "") for p in ("a.py", "b.py")}
    run = history.History(
        ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()), full=full, clean=set(full)
    )
    metadata = {
        "review_coverage": {"excluded": 0},
        "publication": {"state": "publication-filtered"},
    }
    result: dict[str, Any] = {"_ocr_toolkit": metadata, "comments": [{"path": "b.py"}]}
    run.seal(result)
    assert history.KEY not in result
    metadata["publication"]["state"] = "passed"
    run.seal(result, exit_code=1)
    assert history.KEY not in result
    run.seal(result)
    assert history.verify(result)["body"]["clean"] == history._paths({"a.py"})


@pytest.mark.parametrize(
    "loss",
    ["finding", "all_hidden", "warning", "safe_warning", "message", "unverified", "excluded"],
)
def test_filtered_inventory_requires_attributed_loss(job, loss):
    """Only independent singletons without visible or withheld findings can seed a child."""
    full = {p: PreviewFile("added", 1, 0, True, "") for p in ("a.py", "b.py", "c.py", "reader.py")}
    run = history.History(
        ReviewRange(BASE, HEAD),
        "scope",
        ForbiddenMatcher.compile(()),
        full=full,
        clean=set(full) - {"reader.py"},
        verified_paths=set(full),
    )
    secret = "Contact synthetic@example.invalid."
    payload = {
        "status": "success",
        "comments": [{"path": "a.py", "content": secret}, {"path": "b.py", "content": "Safe."}],
    }
    if loss == "all_hidden":
        payload["comments"] = [{"path": "a.py", "content": secret}]
    elif loss == "warning":
        payload["warnings"] = [secret]
    elif loss == "safe_warning":
        payload["warnings"] = ["Check coverage."]
    elif loss == "message":
        payload["message"] = secret
    elif loss == "unverified":
        run.verified_paths.remove("b.py")
    result, publication, filtered = review_runner._publication_projection(
        payload,
        forbidden=(),
        allowed_tools=frozenset(),
        finding_losses=lambda indices: run.qualify_filtered_files(payload, indices),
    )
    assert filtered and secret not in json.dumps(result)
    result["_ocr_toolkit"] = {
        "review_coverage": {"excluded": int(loss == "excluded")},
        "publication": publication,
    }
    run.seal(result)
    if loss not in {"finding", "all_hidden"}:
        assert history.KEY not in result
        return
    with pytest.raises(ValueError):
        history.verify({**result, "comments": [{"path": "c.py", "content": "Changed."}]})
    body = history.verify(result)["body"]
    assert body["clean"] == history._paths({"b.py", "c.py"} if loss == "all_hidden" else {"c.py"})
    history.publish(body, open_paths=set())
    assert all(value not in history.ARTIFACT.read_text() for value in (*full, secret, "Safe."))


@pytest.mark.parametrize("open_paths", [None, {"a.py"}])
def test_unmapped_or_last_open_finding_prevents_export(job, open_paths):
    """Do not publish uncertain or empty inventories after a successful retry."""
    body = {"clean": history._paths({"a.py"})}
    history.publish(body, open_paths=open_paths)
    assert not history.ARTIFACT.exists()


def test_interrupted_inventory_is_unavailable(
    job: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Map interrupted transfer to the same fallback as a denied artifact."""
    opener = MagicMock()
    response = opener.open.return_value.__enter__.return_value
    response.status = 200
    response.headers.get_content_type.return_value = "application/json"
    response.read1.side_effect = http.client.IncompleteRead(b"partial")
    monkeypatch.setattr(gitlab_ci.urllib.request, "build_opener", lambda *_: opener)
    with pytest.raises(gitlab_ci.GitLabProviderError) as failure:
        gitlab_ci.previous_inventory(HEAD, job)
    assert isinstance(failure.value.__cause__, http.client.IncompleteRead)


def test_runner_paths_and_job_ids_are_not_review_settings(job, monkeypatch, tmp_path):
    """Match equivalent jobs across runners but reject changed policy or model inputs."""
    from ocr_toolkit.evidence.artifacts import repository_artifacts
    from ocr_toolkit.evidence.invocation import collect_invocation_evidence
    from ocr_toolkit.evidence.store import EvidenceStore
    from ocr_toolkit.providers.gitlab import invocation_identifiers

    def scope(root, head, number, *, model="reviewer", rules="{}"):
        """Prepare real invocation facts and job-specific staging paths."""
        root.mkdir(exist_ok=True)
        monkeypatch.chdir(root)
        monkeypatch.setenv("HOME", str(root))
        environment = dict(
            job, CI_COMMIT_SHA=head, CI_JOB_ID=str(number), CI_PIPELINE_ID=str(number - 10)
        )
        for key, value in environment.items():
            monkeypatch.setenv(key, value)
        identity = review_runner.ReviewIdentity(
            head,
            BASE,
            1,
            "off",
            None,
            BASE,
            "protected",
            project_id="7",
            merge_request_iid="9",
            ci_job_id=str(number),
        )
        artifacts = repository_artifacts(root)
        artifacts.directory.mkdir(exist_ok=True, mode=0o700)
        artifacts.policy_rules.write_text(rules)
        store = EvidenceStore()
        for record in collect_invocation_evidence(
            invocation_identifiers(environment), head_sha=head
        ):
            store.add(record)
        server = {"command": str(root / "bin/python"), "args": ["-I", "-m", "ocr_toolkit.evidence"]}
        monkeypatch.setattr(
            history,
            "read_ocr_config",
            lambda: {
                "llm": {"model": model},
                "mcp_servers": {"ocr_toolkit_evidence": server},
            },
        )
        args = [
            "--from",
            BASE,
            "--to",
            head,
            "--rule",
            str(artifacts.policy_rules),
            "--background-file",
            str(artifacts.bootstrap),
        ]
        return history.History.prepare(
            identity,
            ReviewRange(BASE, head),
            args,
            artifacts,
            f"- head: `{head}`\n",
            store,
            {"head": head},
            (),
        ).scope

    previous = scope(tmp_path / "first", PARENT, 21)
    runner = tmp_path / "second"
    assert scope(runner, HEAD, 22) == previous
    assert scope(runner, HEAD, 22, model="other") != previous
    assert scope(runner, HEAD, 22, rules='{"exclude":["tests/**"]}') != previous
    monkeypatch.setattr(history, "__version__", "other")
    assert scope(runner, HEAD, 22) != previous


@pytest.mark.parametrize(
    "case",
    [
        "stable",
        "missing",
        "tampered",
        "other_edit",
        "read",
        "diff",
        "unlinked",
        "unlinked_dependency",
        "discussion",
        "no_bridge",
        "split",
        "old_path",
        "old_token",
    ],
)
def test_quiet_diagram_proves_every_signed_edge(job, tmp_path, monkeypatch, case):
    """Keep the last two trees valid even when an earlier transition is unsafe."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    first = {
        "no_bridge": "detached",
        "split": "legacy",
        "old_path": "source_id panel.md",
        "old_token": "source_id contract_id",
        "unlinked_dependency": "source_id contract_id",
    }.get(case, "source_id")
    root, base, original = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="source.md",
        baseline="initial",
        changed=first,
        context_files={
            "owner.md": "owner_id",
            "panel.md": "panel_id",
            "caller": "owner.md source.md owner_id source_id",
            "alternate": "owner.md source.md owner_id legacy",
            "binding": "contract_id panel_id",
            "extra": "initial",
        },
    )
    edits = {"source.md": "source_id 2"}
    if case == "other_edit":
        edits["extra"] = "changed"
    middle = _edit(root, env, edits)
    parent = _edit(root, env, {"source.md": "source_id 3"})
    head = _edit(root, env, {"source.md": "source_id 4"})
    monkeypatch.chdir(root)
    paths = ["owner.md", "panel.md", "source.md"]
    view = GroupHistory({p: (p, "original") for p in paths}, "d", True, {})
    group = _group_builder(view)
    preview = _review_preview(dict.fromkeys(paths, True))
    run = history.History(
        ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()), groups=view, diagram=True
    )
    monkeypatch.setattr(history, "_job", lambda: {"head": head, "job": 13})
    held = dict(group("panel.md"), job=10, origin="panel", findings=0)
    jobs = {}
    mac = None
    for number, revision in enumerate((original, middle, parent), 10):
        earliest = number == 10
        owner = group(
            "owner.md",
            eligible=False,
            reads=("source.md",) if earliest and case == "read" else (),
            diffs=("source.md",) if earliest and case == "diff" else (),
        )
        fresh = [
            dict(g, job=number, origin="fresh", findings=0)
            for g in (owner, group("source.md", eligible=False))
        ]
        body = dict(
            version=2,
            job={"head": revision, "job": number},
            scope="scope",
            created=int(groups.time.time()),
            eligible=True,
            parent=mac,
            partition=groups._partition(history.local._preview(preview)),
            discussion=f"summary-{number}" if revision != parent or case == "discussion" else "d",
            unlinked=[groups._tag("owner.md")] if earliest and case.startswith("unlinked") else [],
            groups=[*fresh, held],
        )
        mac = groups._mac(groups.DOMAIN, body)
        jobs[number + 1] = body
    if case == "tampered":
        jobs[11]["groups"][0]["origin"] = "altered"

    def read(child, *args, **kwargs):
        if case == "missing" and child["job"] == 11:
            raise history.Fallback(history.FullReason.PARENT_UNAVAILABLE)
        return jobs[child["job"]]

    monkeypatch.setattr(history, "read_parent_inventory", read)
    if case in {"stable", "unlinked"}:
        assert run.propose(preview) == {"panel.md"}
    else:
        assert run.narrow(preview, []) is None
        assert run.fallback == {
            "missing": history.FullReason.PARENT_UNAVAILABLE,
            "tampered": history.FullReason.INVALID_PROOF,
            "discussion": history.FullReason.CONTEXT_CHANGED,
            "unlinked_dependency": history.FullReason.NO_CLEAN_MATCH,
        }.get(case, history.FullReason.NO_INDEPENDENT_FILES)


def test_older_reads_can_only_expand_current_impact(job, monkeypatch):
    paths = {"owner", "changed", "older", "unrelated"}
    tag = groups._tag
    view = GroupHistory({}, "d", True, {})
    run = SimpleNamespace(scope="scope", full={p: SimpleNamespace(selected=True) for p in paths})
    monkeypatch.setattr(groups, "_partition", lambda _: "stable")
    monkeypatch.setattr(
        groups,
        "GitRepositoryReader",
        lambda *a, **kw: SimpleNamespace(is_sole_parent=lambda *_: True),
    )

    def inventory(number, ancestor, reads):
        return dict(
            version=2,
            job={"job": number, "head": str(number)},
            scope=run.scope,
            partition="stable",
            discussion="d",
            created=int(groups.time.time()),
            unlinked=[],
            eligible=True,
            parent=ancestor,
            groups=[
                dict(
                    members=[tag(p)],
                    job=number,
                    origin="x",
                    reads=list(map(tag, reads)) if p == "owner" else [],
                    diffs=[],
                    inputs="i",
                    eligible=False,
                    findings=0,
                )
                for p in sorted(paths)
            ],
        )

    original = inventory(20, None, ["older", "changed"])
    recent = inventory(21, groups._mac(groups.DOMAIN, original), ["changed"])
    jobs = {22: recent, 21: original}
    monkeypatch.setattr(
        history, "read_parent_inventory", lambda child, *_a, **_kw: jobs[child["job"]]
    )
    prior = view.parent(run)
    assert view.previous_readers(prior, {"older"}, paths) == set()
    assert view.previous_readers(prior, {"changed"}, paths) == {"owner", "older"}
    jobs[22] = inventory(21, None, ["changed"])
    assert view.previous_readers(view.parent(run), {"changed"}, paths) == {"owner"}


@pytest.mark.parametrize(
    ("bridge", "expected"),
    [
        ("", set()),
        ("key_a key_b key_c key_d", {"e.md", "f.md", "g.md", "h.md"}),
        ("key_a key_b key_c key_d key_e", {"g.md", "h.md"}),
    ],
)
def test_ambiguous_diagram_targets_keep_unaffected_whole_groups(
    job, tmp_path, monkeypatch, bridge, expected
):
    """Exercise proposal only. The unobserved runtime binding remains unproven."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    contents = {f"{name}.md": f"key_{name} 202\n" for name in "abcdefgh"}
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path="b.md",
        baseline="key_b 101\n",
        changed=contents.pop("b.md"),
        context_files={"bindings": bridge, **dict.fromkeys(contents, "initial\n")},
    )
    parent = _edit(root, env, contents)
    head = _edit(root, env, {"b.md": "key_b 303\n"})
    monkeypatch.chdir(root)
    paths = sorted([*contents, "b.md"])
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    group = _group_builder(view)
    prior = dict(
        job={"head": parent},
        groups=[
            group("a.md", reads=("b.md", "d.md"), eligible=False),
            group("b.md"),
            group("c.md"),
            group("d.md"),
            group("e.md", "f.md"),
            group("g.md"),
            group("h.md"),
        ],
        unlinked=[],
    )
    monkeypatch.setattr(view, "parent", lambda _: prior)
    run = history.History(
        ReviewRange(base, head),
        "scope",
        ForbiddenMatcher.compile(()),
        groups=view,
        diagram=True,
        federation_key="bound",
    )
    preview = _review_preview(dict.fromkeys(paths, True))
    if expected:
        assert run.propose(preview) == expected
    else:
        assert run.narrow(preview, []) is None
        assert run.fallback == history.FullReason.NO_INDEPENDENT_FILES


@pytest.mark.parametrize("renew", [False, True])
def test_unlinked_parent_cannot_supply_a_partial_origin(job, monkeypatch, renew):
    """An open root without matching credit excludes even a clean singleton."""
    tag = groups._tag("module")
    record = dict(
        members=[tag],
        job=20,
        origin="one",
        reads=[],
        diffs=[],
        inputs="i",
        eligible=True,
        findings=0,
    )
    original = dict(
        version=2,
        job={"job": 20, "head": "old"},
        scope="scope",
        partition="stable",
        discussion="d",
        created=int(groups.time.time()),
        unlinked=[tag],
        eligible=True,
        parent=None,
        groups=[record],
    )
    recent = dict(
        original,
        job={"job": 21, "head": "new"},
        unlinked=[],
        parent=groups._mac(groups.DOMAIN, original),
        groups=[dict(record, job=21, origin="two") if renew else record],
    )
    monkeypatch.setattr(
        groups,
        "GitRepositoryReader",
        lambda *a, **kw: SimpleNamespace(is_sole_parent=lambda *_: True),
    )
    monkeypatch.setattr(
        history,
        "read_parent_inventory",
        lambda child, *_a, **_kw: {22: recent, 21: original}[child["job"]],
    )
    with pytest.raises(history.Fallback, match="invalid_proof"):
        groups._chain("scope")


def test_context_off_post_rechecks_indirect_origin(job, tmp_path, monkeypatch):
    """Losing a grandparent must revoke credit even if the parent is unchanged."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    root, _, first = execution._synthetic_repo(
        tmp_path, env, source_path="edit.md", baseline="old", changed="first"
    )
    second = _edit(root, env, {"edit.md": "second"})
    third = _edit(root, env, {"edit.md": "third"})
    monkeypatch.chdir(root)
    monkeypatch.setenv("CI_COMMIT_SHA", third)
    common = dict(
        scope="scope",
        paths=history._paths({"edit.md", "quiet.md"}),
        clean=history._paths({"quiet.md"}),
    )
    baseline = dict(**common, job={**history._job(), "head": first, "pipeline": 9, "job": 19})
    link = dict(
        **common,
        job={**history._job(), "head": second, "pipeline": 11, "job": 21},
        parent=history._mac("inventory", baseline),
        carried=common["clean"],
    )
    available = {third: link, second: baseline}

    def fetch(head, environment, **kwargs):
        if head not in available:
            raise OSError("history unavailable")
        body = available[head]
        parent = body["job"]
        return (
            parent["head"],
            parent["pipeline"],
            parent["job"],
            dict(body=body, mac=history._mac("inventory", body)),
        )

    monkeypatch.setattr(history, "previous_inventory", fetch)
    proof = dict(body=common, producer=history._mac("inventory", link))
    assert history.producer_available(proof)
    del available[second]
    assert not history.producer_available(proof)
    available[second] = {**baseline, "clean": []}
    assert not history.producer_available(proof)
    link["parent"] = history._mac("inventory", available[second])
    proof["producer"] = history._mac("inventory", link)
    assert not history.producer_available(proof)


def test_relay_requires_live_origins_and_clean_transitions():
    lookup = history.HistoryLookup(deadline=25)
    first = dict(parent="a", carried=["x", "y"], job={"job": 12})
    link = dict(parent="b", carried=["x", "y"], job={"job": 11})
    lookup.observe(first)
    assert lookup.transfer_only(link)
    assert not lookup.transfer_only({**link, "carried": ["x"]})
    assert not lookup.transfer_only({"job": {"job": 10}})

    lookup = history.HistoryLookup(deadline=25)
    group = dict(job=10, eligible=True, findings=0)
    lookup.observe(dict(first, version=2, groups=[group]))
    middle = dict(link, version=2, groups=[group], unlinked=[])
    assert lookup.transfer_only(middle)
    assert not lookup.transfer_only(dict(middle, groups=[dict(group, findings=1)]))
    assert not lookup.transfer_only(dict(middle, unlinked=["x"]))
    assert not lookup.transfer_only(dict(middle, job={"job": 10}))


def test_oversized_copies_keep_the_ordinary_signed_inventory(job, monkeypatch):
    body = {"parent": "parent", "scope": "scope"}
    expected = {"body": body, "mac": history._mac("inventory", body)}
    monkeypatch.setattr(history, "MAX_PAGE_BYTES", len(history.canonical_json(expected)))
    history.write_signed_inventory("inventory", body, {"parent": {"sample": 1}})
    assert json.loads(history.ARTIFACT.read_bytes()) == expected


@pytest.mark.parametrize("enriched", [False, True])
def test_renewed_origin_requires_job_and_artifact(job, monkeypatch, enriched):
    domain = groups.DOMAIN if enriched else "inventory"
    source = dict(
        job={**history._job(), "job": 20, "head": PARENT, "pipeline": 10},
        parent="older",
        scope="scope",
        carried=[],
    )
    if enriched:
        source.update(version=2, groups=[], unlinked=[])
    pointer = history._mac(domain, source)
    lookup = history.HistoryLookup(deadline=25, copies={pointer: source})
    child = dict(parent=pointer, carried=["path"])
    if enriched:
        child.update(version=2, groups=[dict(job=20, eligible=True)])
    lookup.observe(child)

    def removed(*args, **kwargs):
        assert kwargs["relay_job_id"] is None
        raise OSError("source removed")

    monkeypatch.setattr(history, "previous_inventory", removed)
    with pytest.raises(history.Fallback, match="parent_unavailable"):
        lookup.parent(history._job(), "scope", domain)


def test_isolation_requires_clean_unreferenced_singletons_on_every_edge(job):
    paths = {"solo", "reader", "read", "diff", "thread", "dirty", "lost", "missing"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    make = _group_builder(view)
    current = dict(job={"job": 10}, unlinked=[], groups=[dict(make(p), findings=0) for p in paths])
    older = dict(
        job={"job": 10},
        unlinked=[groups._tag("thread")],
        groups=[
            dict(make("reader", reads=("read",), diffs=("diff",)), findings=0),
            *(
                dict(make(p, eligible=p != "lost"), findings=int(p == "dirty"))
                for p in paths - {"reader", "missing"}
            ),
        ],
    )
    view.older = [older]
    assert view.isolated_candidates(current, paths) == {"solo"}


@pytest.mark.parametrize("older", [False, True])
def test_isolation_distinguishes_reader_from_supplier(job, older):
    paths = {"diagram", "reader", "supplier", "joint", "patch", "peer", "drawn", "mixed", "extra"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    make = _group_builder(view)
    current = dict(job={"job": 10}, unlinked=[], groups=[dict(make(p), findings=0) for p in paths])
    observed = dict(
        job={"job": 10},
        unlinked=[],
        groups=[
            dict(make("diagram", reads=("drawn",)), findings=0),
            dict(make("reader", reads=("supplier",), eligible=False), findings=0),
            dict(make("peer", reads=("joint",), diffs=("patch",)), findings=0),
            dict(make("mixed", "extra", reads=("patch",)), findings=0),
            *(dict(make(p), findings=0) for p in ("drawn", "supplier", "joint", "patch")),
        ],
    )
    if older:
        view.older = [observed]
    else:
        current = observed
    assert view.isolated_candidates(current, paths) == {"supplier"}
    assert view.isolated_candidates(current, paths - {"supplier"}) == set()
    assert view.previous_readers(observed, {"supplier"}, paths) == {"reader"}
    assert not view.previous_readers(observed, {"reader"}, paths)


@pytest.mark.parametrize(
    "case", ["joint", "mixed", "diff", "diagram", "finding", "outside", "search"]
)
def test_isolation_keeps_ambiguous_historical_inputs_fresh(job, case):
    paths = {"added", "reader", "supplier", "sibling"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    make = _group_builder(view)
    current = dict(job={"job": 10}, unlinked=[], groups=[dict(make(p), findings=0) for p in paths])
    prior = {p: dict(make(p), findings=0) for p in paths}
    members = ["reader"]
    if case == "diagram":
        del prior["added"]
    if case == "mixed":
        members.append("sibling")
        del prior["sibling"]
    inputs = ["supplier", "sibling"] if case == "joint" else ["supplier"]
    caller = make(*members, diffs=inputs) if case == "diff" else make(*members, reads=inputs)
    if case == "outside":
        caller["outside"] = True
    if case == "search":
        caller["fragments"] = [["query", "result"]]
    prior["reader"] = dict(caller, findings=int(case == "finding"))
    view.older = [dict(job={"job": 10}, unlinked=[], groups=list(prior.values()))]
    assert not view.isolated_candidates(current, {"supplier"})


def test_unrelated_reader_does_not_reverse_another_read(job):
    paths = {"diagram", "edited", "reader", "supplier", "consumer", "changed"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    make = _group_builder(view)
    prior = dict(
        job={"job": 10},
        unlinked=[groups._tag("edited")],
        groups=[
            dict(make("diagram"), findings=0),
            dict(make("edited", reads=("reader",)), findings=0),
            dict(make("reader", reads=("supplier",)), findings=0),
            dict(make("supplier"), findings=0),
            dict(make("consumer", reads=("changed",)), findings=0),
            dict(make("changed"), findings=0),
        ],
    )
    isolated = view.isolated_candidates(prior, {"supplier"})
    assert isolated == {"supplier"}
    observed = view.previous_readers(prior, {"edited", "changed"}, paths, isolated=isolated)
    assert "consumer" in observed
    assert observed.isdisjoint(isolated)
    assert view.previous_readers(prior, {"supplier"}, paths) == {"reader", "edited"}


def test_isolation_uses_the_first_fresh_group_for_diagram_reads(job):
    paths = {"carried", "drawing", "supplier"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    make = _group_builder(view)
    current = dict(
        job={"job": 11},
        unlinked=[],
        groups=[
            dict(make("carried"), findings=0),
            dict(make("drawing", reads=("supplier",)), job=11, findings=0),
            dict(make("supplier"), job=11, findings=0),
        ],
    )
    assert view.isolated_candidates(current, paths) == {"carried"}


def test_fresh_parent_origin_excludes_carried_groups_and_unlinked_findings(job):
    paths = {"owner", "fresh", "carried", "dirty", "thread", "dependent", "other"}
    view = GroupHistory({p: (p, "original") for p in paths}, "digest", True, {})
    make = _group_builder(view)
    prior = dict(
        job={"job": 12},
        parent="mac",
        unlinked=[groups._tag("thread")],
        groups=[
            dict(
                make(p, reads=("other",) if p == "dependent" else ()),
                findings=int(p == "dirty"),
                job=10 if p == "carried" else 12,
            )
            for p in paths
        ],
    )
    allowed = paths - {"owner", "other"}
    assert view.renewed_candidates(prior, allowed, {"owner"}) == {"fresh"}
    assert not view.renewed_candidates(dict(prior, parent=None), allowed, {"owner"})
    prior["groups"] = [g for g in prior["groups"] if groups._tag("owner") not in g["members"]]
    prior["groups"].append(dict(make("owner", reads=("fresh", "other")), job=12, findings=0))
    assert not view.renewed_candidates(prior, allowed, {"owner"})


def test_exact_repeat_never_makes_an_open_finding_clean(job, monkeypatch):
    full = {"a": PreviewFile("added", 1, 0, True, "")}
    run = history.History(
        ReviewRange(BASE, HEAD),
        "scope",
        ForbiddenMatcher.compile(()),
        full=full,
        clean=set(full),
        observed=True,
        verified_paths=set(full),
        diff_version=7,
    )
    result = {
        "_ocr_toolkit": {"review_coverage": {"excluded": 0}, "publication": {"state": "passed"}},
        "comments": [{"path": "a"}],
    }
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")
    run.seal(result)
    proof = history.verify(result)
    body = proof["body"]
    assert not body["clean"]
    assert proof["repeat_inputs"] == run.repeat_inputs()
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "on")
    assert proof["repeat_inputs"] != run.repeat_inputs()
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")
    run.diff_version = 8
    assert proof["repeat_inputs"] != run.repeat_inputs()
    history.publish(body, open_paths={"a"})
    assert not history.ARTIFACT.exists()
    body["published"] = dict(inputs=proof["repeat_inputs"], discussion="verified")
    history.publish(body, open_paths={"a"})
    assert json.loads(history.ARTIFACT.read_bytes())["body"]["clean"] == []
    run.verified_paths.clear()
    assert not run.can_repeat(result)


def test_repeat_rejects_retargeted_origin_before_lookup(job, monkeypatch):
    pointer = dict(job={**history._job(), "pipeline": 11, "job": 21}, origin=9, producer="origin")
    raw = dict(repeat=pointer, mac=history._mac("repeat-pointer", pointer))
    pointer["origin"] = 8

    def read(head, env, **options):
        assert "origin" not in options
        return HEAD, 11, 21, raw

    monkeypatch.setattr(history, "previous_inventory", read)
    with pytest.raises(history.Fallback, match="invalid_proof"):
        history._previous("scope")


@pytest.mark.parametrize("case", ["independent", "reads", "bridge", "old_bridge", "path"])
def test_changed_diagram_owner_scans_isolated_members_across_history(
    job, tmp_path, monkeypatch, case
):
    """An earlier hidden link or an observed read still brings the other group back."""
    execution = load_script().execution
    env = execution._isolated_probe_environment(tmp_path / "home")
    first = "a.data"
    other = "b.data"

    def source(name, value):
        return f"{name}() = {value}\n"

    def owner(value):
        return source("legacy" if case == "old_bridge" and value == 1 else "alpha", value)

    bridge = {"bridge": "alpha beta", "old_bridge": "legacy beta", "path": "a.data b.data"}.get(
        case, "unrelated"
    )
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        env,
        source_path=first,
        baseline=owner(0),
        changed=owner(1),
        context_files={other: source("beta", 0), "router": bridge},
    )
    original = _edit(root, env, {other: source("beta", 1)})
    parent = _edit(root, env, {first: owner(2)})
    head = _edit(root, env, {first: owner(3)})
    monkeypatch.chdir(root)
    view = GroupHistory({p: (p, "original") for p in (first, other)}, "d", True, {})
    make = _group_builder(view)
    held = dict(make(other, reads=(first,) if case == "reads" else ()), findings=0)

    def inventory(number, sha, previous):
        return dict(
            job={"job": number, "head": sha},
            parent=previous,
            unlinked=[],
            groups=[dict(make(first, eligible=False), job=number, findings=0), held],
        )

    view.older = [inventory(10, original, None)]
    prior = inventory(11, parent, "signed")
    monkeypatch.setattr(view, "parent", lambda _: prior)
    run = history.History(
        ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()), groups=view, diagram=True
    )
    proposal = run.narrow(_review_preview({first: True, other: True}), [])
    if case == "independent":
        assert proposal and proposal[1] == {other}, run.fallback
    else:
        assert proposal is None


def test_excluded_comma_is_not_a_native_group_member(job):
    run = history.History(ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()))
    rows = {"edited.md": True, "old.md": True, "ignored,rule.md": False}
    run.full = history.local._preview(_review_preview(rows))
    assert run.confirm(_review_preview({**rows, "old.md": False}), {"old.md"})
    with pytest.raises(ValueError):
        history.local._preview(_review_preview({"a,b.md": True}))
