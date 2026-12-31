"""Changed-head local review selection, bounded state and real OCR provenance."""

import http.server
import io
import json
import os
import re
import sqlite3
import stat
import threading
from collections import Counter
from contextlib import closing, nullcontext
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import (
    cli,
    gitlab_history,
    local_reuse_imports,
    local_reuse_session,
    provider_config,
    review_runner,
)
from ocr_toolkit.config_writer import write_ocr_config
from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.artifacts import repository_artifacts
from ocr_toolkit.evidence.project import _DIAGRAM_GUIDANCE
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.local_reuse_dependencies import dependency_path
from ocr_toolkit.local_reuse_imports import StaticImport, import_dependencies
from ocr_toolkit.local_reuse_replay import ReplayVerifier, observed_replay
from ocr_toolkit.local_reuse_state import (
    MAX_FINDING_TEXT,
    MAX_FINDINGS,
    MAX_STATE_BYTES,
    CachedFile,
    DependencyScope,
    ReuseError,
    ReviewCache,
    ToolReplay,
    cache_path_for,
    canonical_json,
    checkpoint_path_for,
    identity_key,
    read_cache,
    read_checkpoint,
    write_cache,
    write_checkpoint,
)
from ocr_toolkit.ocr_result import encode_ocr_result, transform_ocr_result
from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
from ocr_toolkit.providers.local import local_summary
from ocr_toolkit.reporting.model import failed_report
from ocr_toolkit.reporting.reuse import (
    RESULT_KEY,
    BaselineGroups,
    ReusedFile,
    ReuseReport,
)
from ocr_toolkit.result_contract import CoverageFailure, ReviewOutcome
from ocr_toolkit.review_range import ReviewRange
from tests.diagrams.support import references
from tests.test_ocr_compat import load_script

_RUN = "11111111-1111-1111-1111-111111111111"


def _fixture(tmp_path, environment, *, guidance_overview=False, bounded_dependencies=False):
    compat = load_script()
    paths = sorted(f"module_{index:02}.py" for index in range(17))
    guidance = {}
    if guidance_overview:
        paths = [
            f"example_package_{index:02}_with_policy_guidance/{path}"
            for index, path in enumerate(paths)
        ]
        guidance = {
            str(Path(path).with_name("AGENTS.md")): "Check example values.\n" for path in paths
        }
    baseline = "".join(f"def value_{index}():\n    return 1 + {index}\n" for index in range(20))
    changed = baseline.replace("return 1 +", "return 2 +")
    if bounded_dependencies:
        guidance["package.json"] = json.dumps(
            {"dependencies": {f"dep-{i:04}": "1.0.0" for i in range(650)}}
        )
    first, *others = paths
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=first,
        baseline=baseline,
        changed=changed,
        context_files={**dict.fromkeys(others, baseline), **guidance},
    )
    head = _edit(root, environment, dict.fromkeys(others, changed))
    return root, base, head, paths, changed


def _mixed_fixture(tmp_path, environment, *, bounded_tools=False):
    compat = load_script()
    paths = [f"file_{index:02}.{'md' if index % 2 else 'json'}" for index in range(23)]
    texts = {
        path: (
            "# Release notes\n\nExample state is ready.\n"
            if path.endswith(".md")
            else f'{{\n  "{Path(path).stem}_state": "ready"\n}}\n'
        )
        for path in paths
    }
    texts[paths[7]] += f"See [configuration]({paths[6]}).\n"
    texts[paths[9]] += f"The setting is `{Path(paths[6]).stem}_state`.\n"
    if bounded_tools:
        appendix = "\n## Appendix\n" + "x" * 2045 + "🧪beyond\n"
        appendix += "Example marker\n" * 128 + "\n" * 400 + "End of appendix.\n"
        texts[paths[1]] += appendix
        texts[paths[3]] += appendix
    initial = {path: text.replace("ready", "waiting") for path, text in texts.items()}
    if bounded_tools:
        initial[paths[1]] = initial[paths[1]].replace("End of appendix.", "End of examples.")
    first, *others = paths
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=first,
        baseline=initial[first],
        changed=texts[first],
        context_files={path: initial[path] for path in others},
    )
    head = _edit(root, environment, {path: texts[path] for path in others})
    return root, base, head, paths, texts


def _edit(root, environment, files):
    compat = load_script()
    for path, content in files.items():
        (root / path).write_text(content, encoding="utf-8")
    compat.execution._run(["git", "add", *files], cwd=root, env=environment)
    compat.execution._run(
        ["git", "commit", "-m", "adjust example values"], cwd=root, env=environment
    )
    return compat.execution._run(["git", "rev-parse", "HEAD"], cwd=root, env=environment).strip()


def _review_preview(paths):
    return json.dumps(
        {
            "files": [
                {
                    "path": path,
                    "status": "modified",
                    "insertions": 1,
                    "deletions": 1,
                    "will_review": selected,
                    **({} if selected else {"exclude_reason": "user_exclude"}),
                }
                for path, selected in paths.items()
            ],
            "total_files": len(paths),
            "total_insertions": len(paths),
            "total_deletions": len(paths),
            "excluded_count": list(paths.values()).count(False),
            "reviewable_count": sum(paths.values()),
        }
    ).encode()


def test_header_only_preview_is_not_a_reuse_skip(tmp_path, monkeypatch):
    from ocr_toolkit.local_reuse_files import FileReuseHistory

    root, _, base, home = _reuse_fixture(tmp_path, monkeypatch)
    env = load_script().execution._isolated_probe_environment(tmp_path / "git-home")
    head = _edit(root, env, {"empty.py": ""})
    session = _prepare_session(root, base, head, home)
    session.reuse = FileReuseHistory.load(session.cache_path, session.signing_key, "a" * 64)
    data = json.loads(_review_preview({"empty.py": False}))
    row = data["files"][0]
    row["exclude_reason"] = "unchanged"
    with pytest.raises(local_reuse_session.ReuseError, match="invalid"):
        local_reuse_session._preview(json.dumps(data).encode())
    row.update(insertions=0, deletions=0, status="added")
    data.update(total_insertions=0, total_deletions=0)
    assert session.select(json.dumps(data).encode()) is None
    session.begin_review()
    work = session.workload()
    assert not session.reuse.path.exists()
    assert work.exclusion_reasons == (("unchanged", 1),)
    assert work.selected == work.skipped == 0


def test_preview_exports_only_closed_exclusion_counts():
    """Keep private paths and unknown native reasons out of preview JSON."""
    from ocr_toolkit.reporting.preview import Preview
    from ocr_toolkit.review_controls import ReviewLimit, ReviewLimits

    control = json.loads(
        _review_preview({"sample.py": True, "extra.ext": False, "private.py": False})
    )
    control["files"][1]["exclude_reason"] = "unsupported_ext"
    control["files"][2]["exclude_reason"] = "unrecognized detail"
    work = local_reuse_session.fresh_workload(json.dumps(control).encode())
    report = Preview(
        work, "medium", ReviewLimits(budget=ReviewLimit(0, "cli")), "off", False, 0, False
    ).payload()
    assert report["exclusion_reasons"] == {"unsupported_ext": 1, "other": 1}
    assert "private.py" not in json.dumps(report)
    assert "unrecognized detail" not in json.dumps(report)


def test_private_cache_rejects_injected_shape_and_link(tmp_path):
    path = tmp_path / "incremental.json"
    cache = ReviewCache(
        ReviewRange("a" * 40, "b" * 40),
        "c" * 64,
        "d" * 64,
        {"sample.py": CachedFile("100644", "e" * 40, "b" * 40, _RUN, ())},
        "f" * 64,
    )
    write_cache(path, cache)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert read_cache(path) == cache
    raw = json.loads(path.read_text())
    raw["files"]["sample.py"]["unknown"] = True
    path.write_text(json.dumps(raw))
    with pytest.raises(ReuseError, match="unsupported shape"):
        read_cache(path)
    target = tmp_path / "target"
    path.rename(target)
    path.symlink_to(target)
    with pytest.raises(OSError):
        read_cache(path)
    write_cache(path, cache)
    assert not path.is_symlink()
    assert json.loads(target.read_text()) == raw


def test_private_cache_keeps_one_bounded_scope_and_rejects_invalid_replay_controls(tmp_path):
    path = tmp_path / "incremental.json"
    members = tuple(f"source_{index:03}.md" for index in range(64))
    replays = tuple(
        ToolReplay(
            "code_search",
            canonical_json(
                {"search_text": f"example {index} " + "x" * 480, "file_patterns": ["x" * 250] * 4}
            ).decode(),
            "1" * 64,
        )
        for index in range(32)
    )
    scope = DependencyScope(members, (), replays)
    cache = ReviewCache(
        ReviewRange("a" * 40, "b" * 40),
        "c" * 64,
        "d" * 64,
        {name: CachedFile("100644", "e" * 40, "b" * 40, _RUN, (), scope) for name in members},
        "f" * 64,
    )
    write_cache(path, cache)
    raw = json.loads(path.read_text())
    assert read_cache(path) == cache
    assert len(raw["scopes"]) == 1
    assert {file["scope"] for file in raw["files"].values()} == {members[0]}
    assert path.stat().st_size < 100_000
    raw["scopes"][members[0]]["replays"][0]["arguments"] = (
        '{"file_patterns":[":(attr:unsupported)*"],"search_text":"example"}'
    )
    path.write_text(json.dumps(raw))
    with pytest.raises(ReuseError, match="unsupported"):
        read_cache(path)


def test_private_checkpoint_authenticates_worktree_and_prior_baseline(tmp_path, monkeypatch):
    baseline_path = tmp_path / "baseline.json"
    checkpoint_path = checkpoint_path_for(baseline_path)
    key = identity_key(baseline_path)
    scope = DependencyScope(("sample.py",), ())
    file = CachedFile("100644", "e" * 40, "b" * 40, _RUN, (), scope)
    checkpoint = ReviewCache(
        ReviewRange("a" * 40, "b" * 40),
        "c" * 64,
        "d" * 64,
        {"sample.py": file},
        "f" * 64,
    )
    baseline = replace(checkpoint, files={"sample.py": replace(file, scope=None)})
    write_cache(baseline_path, baseline)
    write_checkpoint(checkpoint_path, checkpoint, key, baseline)
    assert read_checkpoint(checkpoint_path, key, baseline) == checkpoint
    assert read_checkpoint(checkpoint_path, key, None) is None
    assert read_checkpoint(checkpoint_path, key, checkpoint) is None

    original = checkpoint_path.read_bytes()
    copied = checkpoint_path_for(tmp_path / "other.json")
    copied.write_bytes(original)
    copied.chmod(0o600)
    with pytest.raises(ReuseError, match="authenticated"):
        read_checkpoint(copied, key, baseline)

    def interrupt(*args, **kwargs):
        raise OSError("replacement interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            write_checkpoint(
                checkpoint_path, replace(checkpoint, inputs_digest="0" * 64), key, baseline
            )
    assert checkpoint_path.read_bytes() == original
    assert read_cache(baseline_path) == baseline
    assert not list(tmp_path.glob(".*.tmp"))

    damaged = json.loads(original)
    damaged["record"]["snapshot"]["files"]["sample.py"]["source_run"] = (
        "22222222-2222-2222-2222-222222222222"
    )
    checkpoint_path.write_text(json.dumps(damaged))
    with pytest.raises(ReuseError, match="authenticated"):
        read_checkpoint(checkpoint_path, key, baseline)
    with pytest.raises(ReuseError, match="independently qualified"):
        write_checkpoint(checkpoint_path, baseline, key, baseline)
    assert read_cache(baseline_path) == baseline


@pytest.mark.parametrize("failure", [None, "invalid", "oversize", "fsync", "replace"])
@pytest.mark.parametrize("prior_present", [False, True])
def test_complete_baseline_preparation_precedes_checkpoint_retirement(
    tmp_path, monkeypatch, capsys, failure, prior_present
):
    root, base, head, operator_home = _reuse_fixture(tmp_path, monkeypatch)
    session = _prepare_session(root, base, head, operator_home)
    assert session is not None
    kept = "module_00.py"
    entry = GitRepositoryReader(root).object_at(head, kept)
    assert entry is not None
    checkpoint = ReviewCache(
        session.review_range,
        session.digest,
        "d" * 64,
        {
            kept: CachedFile(
                entry.mode, entry.object_sha, head, _RUN, (), DependencyScope((kept,), ())
            )
        },
        "f" * 64,
    )
    checkpoint_path = checkpoint_path_for(session.cache_path)
    prior = replace(checkpoint, inputs_digest="a" * 64) if prior_present else None
    if prior is not None:
        write_cache(session.cache_path, prior)
    write_checkpoint(checkpoint_path, checkpoint, session.signing_key, prior)
    assert read_checkpoint(checkpoint_path, session.signing_key, prior) == checkpoint
    checkpoint_bytes = checkpoint_path.read_bytes()
    session.pending = checkpoint
    if failure == "invalid":
        session.pending = replace(checkpoint, native_rules_digest="invalid")
    elif failure == "oversize":
        finding = {"path": kept, "content": "x" * MAX_FINDING_TEXT}
        findings = (finding,) * (MAX_STATE_BYTES // MAX_FINDING_TEXT + 1)
        session.pending = replace(
            checkpoint, files={kept: replace(checkpoint.files[kept], findings=findings)}
        )

    original_replace = os.replace
    original_fsync = os.fsync
    observed = []

    def observe_sync(descriptor):
        if stat.S_ISREG(os.fstat(descriptor).st_mode):
            assert checkpoint_path.read_bytes() == checkpoint_bytes
            observed.append("prepared")
            if failure == "fsync":
                raise OSError("replacement staging interrupted")
        elif observed == ["prepared"]:
            assert not checkpoint_path.exists()
            observed.append("retired")
        original_fsync(descriptor)

    def replace_after_retirement(source, destination, **kwargs):
        assert destination == session.cache_path.name
        assert observed == ["prepared", "retired"]
        assert not checkpoint_path.exists()
        observed.append("replace")
        if failure == "replace":
            raise OSError("replacement interrupted")
        original_replace(source, destination, **kwargs)

    with monkeypatch.context() as write:
        write.setattr(os, "fsync", observe_sync)
        write.setattr(os, "replace", replace_after_retirement)
        session.save()
    assert read_cache(session.cache_path) == (prior if failure else checkpoint)
    assert not list(checkpoint_path.parent.glob(".*.tmp"))
    assert ("could not retain private review state" in capsys.readouterr().err) == bool(failure)
    if failure in {"invalid", "oversize", "fsync"}:
        assert observed == (["prepared"] if failure == "fsync" else [])
        assert checkpoint_path.read_bytes() == checkpoint_bytes
        assert read_checkpoint(checkpoint_path, session.signing_key, prior) == checkpoint
        return
    assert observed == ["prepared", "retired", "replace"]
    session.cache_path.unlink(missing_ok=bool(failure) and not prior_present)
    next_session = _prepare_session(root, base, head, operator_home)
    assert (
        next_session is not None and next_session.prior is None and next_session.checkpoint is None
    )


@pytest.mark.parametrize("version", (1, 2))
def test_private_checkpoint_preserves_legacy_baseline_format(tmp_path, version):
    baseline_path = tmp_path / "baseline.json"
    checkpoint_path = checkpoint_path_for(baseline_path)
    key = identity_key(baseline_path)
    file = CachedFile("100644", "e" * 40, "b" * 40, _RUN, ())
    baseline = ReviewCache(
        ReviewRange("a" * 40, "b" * 40),
        "c" * 64,
        "d" * 64,
        {"sample.py": file},
        "f" * 64,
    )
    write_cache(baseline_path, baseline)
    legacy = json.loads(baseline_path.read_text())
    legacy["schema"] = f"ocr.local-incremental-state/v{version}"
    legacy.pop("baseline_groups")
    legacy.pop("scopes")
    if version == 1:
        legacy.pop("preview")
        legacy["files"]["sample.py"].pop("scope")
    baseline_path.write_text(json.dumps(legacy))
    legacy_bytes = baseline_path.read_bytes()
    prior = read_cache(baseline_path)
    assert prior is not None
    checkpoint = replace(
        baseline,
        files={"sample.py": replace(file, scope=DependencyScope(("sample.py",), ()))},
    )
    write_checkpoint(checkpoint_path, checkpoint, key, prior)
    assert baseline_path.read_bytes() == legacy_bytes
    assert read_checkpoint(checkpoint_path, key, read_cache(baseline_path)) == checkpoint


def test_checkout_slot_tracks_branch_detached_worktree_and_credential(tmp_path, monkeypatch):
    compat = load_script()
    operator_home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(operator_home)
    root, base, head, paths, _ = _fixture(tmp_path, environment)
    isolated_home = tmp_path / "isolated"
    isolated_home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(isolated_home))
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)

    def prepare(checkout, token="synthetic-first-token"):
        write_ocr_config(
            {"llm": {"auth_token": token, "extra_headers": {"X-Review": "Bearer headerRover"}}}
        )
        session = local_reuse_session.prepare(
            repository_artifacts(checkout),
            ReviewRange(base, head),
            operator_home=operator_home,
            args=["--from", base, "--to", head],
            native_version=RECOMMENDED_OCR_VERSION,
            bootstrap=f"- head: `{head}`\n",
            external_tools=False,
            diagram=False,
            dlp_enabled=True,
        )
        assert session is not None
        return session

    def save_sample(session):
        path = paths[0]
        item = GitRepositoryReader(session.root).object_at(head, path)
        assert item is not None
        session.current = {path: item}
        session.full = {path: local_reuse_session.PreviewFile("modified", 1, 1, True, "")}
        session.native_run, session.native_rules = _RUN, "d" * 64
        session._stage((), ())
        session.save()

    first = prepare(root)
    assert not local_reuse_session._replay_text_admitted("headerRover", first.matcher)
    assert not local_reuse_session._replay_text_admitted("Bearer headerRover", first.matcher)
    assert not local_reuse_session._replay_text_admitted("synthetic-first-token", first.matcher)
    assert local_reuse_session._replay_text_admitted("unrelated_literal", first.matcher)
    changed_credential = prepare(root, "synthetic-other-token")
    assert changed_credential.cache_path == first.cache_path
    assert changed_credential.digest != first.digest
    assert not first.cache_path.is_relative_to(root)
    assert "synthetic-" not in first.digest and "synthetic-" not in changed_credential.digest
    assert first.checkout_scope == "refs/heads/main"
    save_sample(first)
    compat.execution._run(["git", "switch", "-c", "other"], cwd=root, env=environment)
    other = prepare(root)
    assert other.cache_path == first.cache_path and other.digest != first.digest
    assert other.prior is not None and other.prior.inputs_digest == first.digest
    save_sample(other)
    compat.execution._run(["git", "switch", "main"], cwd=root, env=environment)
    back = prepare(root)
    assert back.digest == first.digest
    assert back.prior is not None and back.prior.inputs_digest == other.digest

    linked = tmp_path / "linked"
    compat.execution._run(
        ["git", "worktree", "add", "--detach", str(linked), head], cwd=root, env=environment
    )
    detached = prepare(linked)
    assert detached.checkout_scope == "detached"
    assert detached.cache_path != first.cache_path
    assert detached.prior is None
    save_sample(detached)
    assert read_cache(detached.cache_path) is not None
    detached.cache_path.unlink()
    assert prepare(linked).prior is None
    with pytest.raises(ReuseError, match="outside Git"):
        cache_path_for(root, linked)


def _prepare_session(root, base, head, operator_home):
    write_ocr_config({"llm": {"auth_token": "synthetic-first-token"}})
    return local_reuse_session.prepare(
        repository_artifacts(root),
        ReviewRange(base, head),
        operator_home=operator_home,
        args=["--from", base, "--to", head],
        native_version=RECOMMENDED_OCR_VERSION,
        bootstrap=f"- head: `{head}`\n",
        external_tools=False,
        diagram=False,
        dlp_enabled=True,
    )


def _reuse_fixture(tmp_path, monkeypatch):
    compat = load_script()
    operator_home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(operator_home)
    root, base, head, _paths, _ = _fixture(tmp_path, environment)
    isolated_home = tmp_path / "isolated"
    isolated_home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(isolated_home))
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    return root, base, head, operator_home


@pytest.mark.parametrize("condition", ["different_commit", "unsupported_ref", "unborn"])
def test_checkout_fallback_names_repair_and_preserves_baseline(
    tmp_path, monkeypatch, capsys, condition
):
    root, base, head, home = _reuse_fixture(tmp_path, monkeypatch)
    baseline = cache_path_for(home, root)
    identity_key(baseline)
    cached = CachedFile("100644", "e" * 40, head, _RUN, (), None)
    previous = ReviewCache(ReviewRange(base, head), "a" * 64, "b" * 64, {"a.py": cached}, "c" * 64)
    write_cache(baseline, previous)
    git = load_script().execution._run
    env = dict(os.environ)
    if condition == "unborn":
        git(["git", "symbolic-ref", "HEAD", "refs/heads/unborn"], cwd=root, env=env)
        expected = "could not resolve checkout HEAD"
    elif condition == "unsupported_ref":
        git(["git", "update-ref", "refs/test/review", head], cwd=root, env=env)
        git(["git", "symbolic-ref", "HEAD", "refs/test/review"], cwd=root, env=env)
        expected = "outside refs/heads/"
    else:
        git(["git", "switch", "--detach", base], cwd=root, env=env)
        expected = f"--to {head} does not match checkout HEAD {base}"
    assert _prepare_session(root, base, head, home) is None
    diagnostic = capsys.readouterr().err
    assert expected in diagnostic
    assert "without saving a baseline" in diagnostic
    assert "refs/test/review" not in diagnostic
    assert read_cache(baseline) == previous
    git(["git", "switch", "--detach", head], cwd=root, env=env)
    assert _prepare_session(root, base, head, home) is not None


@pytest.mark.parametrize("damage", ["malformed", "wide_mode"])
def test_reuse_checkpoint_requires_a_readable_or_absent_baseline(tmp_path, monkeypatch, damage):
    root, base, head, operator_home = _reuse_fixture(tmp_path, monkeypatch)
    session = _prepare_session(root, base, head, operator_home)
    assert session is not None
    kept, fresh = "module_00.py", "module_01.py"
    preview = _review_preview({kept: True, fresh: True})
    assert session.select(preview) is None
    assert session.current is not None and session.full is not None
    entry = session.current[kept]
    checkpoint = ReviewCache(
        session.review_range,
        session.digest,
        "d" * 64,
        {
            kept: CachedFile(
                entry.mode, entry.object_sha, head, _RUN, (), DependencyScope((kept,), ())
            )
        },
        local_reuse_session._preview_digest(session.full),
    )
    key = identity_key(session.cache_path)
    checkpoint_path = checkpoint_path_for(session.cache_path)
    write_checkpoint(checkpoint_path, checkpoint, key, None)

    absent = _prepare_session(root, base, head, operator_home)
    assert absent is not None and absent.prior is None and absent.checkpoint == checkpoint
    assert absent.select(preview) == ["--from", base, "--to", head, "--exclude", kept]

    if damage == "malformed":
        session.cache_path.write_text("{}")
        session.cache_path.chmod(0o600)
    else:
        write_cache(session.cache_path, checkpoint)
        session.cache_path.chmod(0o644)
    unreadable = _prepare_session(root, base, head, operator_home)
    assert unreadable is not None and unreadable.prior is None and unreadable.checkpoint is None
    assert unreadable.select(preview) is None


@pytest.mark.parametrize("extra_path_retained", [False, True])
@pytest.mark.parametrize("extra_kind", ["count", "shape"])
def test_partial_checkpoint_applies_finding_contract_to_retained_groups(
    tmp_path, monkeypatch, extra_path_retained, extra_kind
):
    root, base, head, operator_home = _reuse_fixture(tmp_path, monkeypatch)
    session = _prepare_session(root, base, head, operator_home)
    assert session is not None
    kept, unverified, interrupted = "module_00.py", "module_01.py", "module_02.py"
    assert (
        session.select(_review_preview(dict.fromkeys((kept, unverified, interrupted), True)))
        is None
    )
    session.native_run, session.native_rules = _RUN, "d" * 64
    session.fresh_scopes = {kept: DependencyScope((kept,), ())}
    session.fresh_groups = BaselineGroups(2, 1, (("search_tool", 1),))
    finding = {"path": kept, "content": "Retain the verified example finding.", "line": 2}
    extra = {
        "path": kept if extra_path_retained else unverified,
        "content": "Extra example finding.",
        "line": 2,
    }
    if extra_kind == "count":
        comments = (finding, *(extra for _ in range(MAX_FINDINGS)))
    else:
        comments = (finding, {**extra, "line": 1_000_000_001})
    raw = {"status": "partial", "comments": list(comments)}
    outcome = ReviewOutcome(
        "partial",
        "partial",
        False,
        manifest_present=True,
        selected_count=3,
        completed_count=2,
        failed_count=1,
        failed_items=(
            CoverageFailure("example", interrupted, "provider", "Example provider error"),
        ),
    )
    report = replace(
        failed_report("result-validation"),
        outcome=outcome,
        failure_stage=None,
        publication={"state": "passed"},
        comments=comments,
    )
    result, delivered = session.admit(raw, report, forbidden=())
    assert delivered.outcome == outcome and delivered.comments == comments
    assert result["comments"] == list(comments)
    summary = local_summary(delivered)
    groups = 0 if extra_path_retained else 1
    assert f"Checkpoint eligibility from this run: groups {groups}, files {groups}." in summary
    assert f"Completed files outside eligible groups: {2 - groups}. Unfinished files: 1." in summary
    expected_reasons = (
        "finding_admission 1, search_tool 1" if extra_path_retained else "search_tool 1"
    )
    assert f"Unqualified groups by reason: {expected_reasons}." in summary
    assert "Model requests avoided: unknown without a matching cold review." in summary
    assert (f"- `{kept}`" in summary) is (not extra_path_retained)
    assert "checkpoint saved" not in summary
    session.save()

    checkpoint = read_checkpoint(checkpoint_path_for(session.cache_path), session.signing_key, None)
    assert not session.cache_path.exists()
    if extra_path_retained:
        assert checkpoint is None
    else:
        assert checkpoint is not None and set(checkpoint.files) == {kept}
        assert checkpoint.files[kept].findings == (finding,)


def test_editor_selection_variables_do_not_disqualify_reuse(tmp_path, monkeypatch):
    root, base, head, operator_home = _reuse_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("GIT_EDITOR", "true")
    monkeypatch.setenv("GIT_SEQUENCE_EDITOR", "true")
    session = _prepare_session(root, base, head, operator_home)
    assert session is not None
    assert "GIT_EDITOR" not in session.child_environment
    assert "GIT_SEQUENCE_EDITOR" not in session.child_environment


def test_unsupported_git_setting_is_named_in_fallback_message(tmp_path, monkeypatch, capsys):
    root, base, head, operator_home = _reuse_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", "/nonexistent")
    assert _prepare_session(root, base, head, operator_home) is None
    assert "GIT_CEILING_DIRECTORIES" in capsys.readouterr().err


def test_unknown_git_setting_name_and_value_stay_out_of_fallback_message(
    tmp_path, monkeypatch, capsys
):
    root, base, head, operator_home = _reuse_fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("GIT_X\nINJECTED_NAME", "secret-value")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", "/nonexistent")
    assert _prepare_session(root, base, head, operator_home) is None
    err = capsys.readouterr().err
    assert "GIT_CEILING_DIRECTORIES" in err
    assert "INJECTED_NAME" not in err
    assert "secret-value" not in err
    assert "/nonexistent" not in err
    assert len(err.strip().splitlines()) == 1


@pytest.mark.parametrize("narrowed", (False, True))
def test_native_handoff_at_limit_keeps_local_marker_when_narrowed(tmp_path, monkeypatch, narrowed):
    result = tmp_path / "result.json"
    native = {"status": "success", "comments": [], "groups": ["value " * 200]}
    raw = encode_ocr_result(native)
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", str(len(raw)))
    result.write_bytes(raw)
    files = (ReusedFile("module.py", "b" * 40, _RUN, ()),) if narrowed else ()
    report = ReuseReport(files, 0, "Full review" if not narrowed else "", reviewed_now=1)
    finalized = transform_ocr_result(
        result, lambda value: local_reuse_session.bounded_reuse_result(value, report)
    )
    assert stat.S_IMODE(result.stat().st_mode) == 0o600
    assert result.stat().st_size <= len(raw)
    assert json.loads(result.read_text()) == finalized
    if narrowed:
        assert finalized[RESULT_KEY]["details_in_report"] is True
        assert finalized[RESULT_KEY]["reused_count"] == 1
    else:
        assert finalized == native
        expanded = {**native, "groups": ["expanded " * 400]}
        compact = local_reuse_session.bounded_reuse_result(expanded, report)
        assert len(encode_ocr_result(compact)) <= len(raw)
        assert compact["status"] == native["status"] and compact["comments"] == native["comments"]


def test_reuse_keeps_existing_private_paths_and_report_contract(tmp_path):
    from ocr_toolkit import local_reuse_state as state

    slot = state.cache_path_for(tmp_path, Path.cwd())
    assert slot.parent == tmp_path / ".ocr-toolkit-state" / "incremental"
    assert state.CACHE_NAME == "incremental.json"
    assert state.STATE_SCHEMA == "ocr.local-incremental-state/v3"
    assert state._CHECKPOINT_SCHEMA == "ocr.local-incremental-checkpoint/v1"
    assert local_reuse_session.bounded_reuse_result(
        {}, ReuseReport((), 0, baseline_qualified_files=1)
    ) == {
        "toolkit_incremental": {
            "baseline_qualified_files": 1,
            "dropped_findings": 0,
            "full_reason": None,
            "reused": [],
            "reused_count": 0,
            "schema": "ocr.local-incremental-result/v1",
        }
    }


def test_compact_native_handoff_cannot_claim_success_without_fresh_findings(tmp_path, monkeypatch):
    path = tmp_path / "result.json"
    native = {
        "status": "complete",
        "manifest": {"run_id": _RUN},
        "comments": [{"content": "synthetic " * 120}],
    }
    raw = encode_ocr_result(native)
    path.write_bytes(raw)
    monkeypatch.setenv("OCR_MAX_RESULT_BYTES", str(len(raw)))
    reuse = ReuseReport((ReusedFile("module.py", "b" * 40, _RUN, ()),), 0)
    result = transform_ocr_result(
        path, lambda value: local_reuse_session.bounded_reuse_result(value, reuse)
    )
    assert set(result) == {RESULT_KEY, "status"}
    assert result["status"] == "failed"
    assert result[RESULT_KEY]["native_findings_omitted"] == 1
    assert result[RESULT_KEY]["status"] == "incomplete"
    assert json.loads(path.read_text()) == result


def test_unknown_dependency_scope_is_saved_and_forces_full_recheck(tmp_path, capsys):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, previous, paths, previous_text = _fixture(tmp_path, environment)
    path = paths[0]
    full = {path: local_reuse_session.PreviewFile("modified", 1, 1, True, "")}
    reader = GitRepositoryReader(root)
    entry = reader.object_at(previous, path)
    assert entry is not None
    session = local_reuse_session.ReuseSession(
        root,
        tmp_path / "incremental.json",
        ReviewRange(base, previous),
        [],
        "c" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        full=full,
        current={path: entry},
        native_run=_RUN,
        native_rules="d" * 64,
    )
    session._stage((), ())
    session.save()
    cache = read_cache(session.cache_path)
    assert cache is not None and cache.files[path].scope is None
    assert "Verified group dependencies for 0 of 1 files" in capsys.readouterr().err
    head = _edit(root, environment, {path: previous_text.replace("return 2 +", "return 3 +")})
    followup = local_reuse_session.ReuseSession(
        root,
        session.cache_path,
        ReviewRange(base, head),
        [],
        session.digest,
        (),
        (),
        session.matcher,
        cache,
    )
    preview = {
        "files": [
            {
                "path": path,
                "status": "modified",
                "will_review": True,
                "insertions": 1,
                "deletions": 1,
            }
        ],
        "total_files": 1,
        "total_insertions": 1,
        "total_deletions": 1,
        "reviewable_count": 1,
        "excluded_count": 0,
    }
    assert followup.select(json.dumps(preview).encode()) is None
    assert "saved with unverified group dependencies" in followup.reason


def test_dependency_closure_and_current_finding_admission(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, prior, paths, original = _fixture(tmp_path, environment)
    provider, dependent, transitive, *unrelated = paths
    dependency = f"from {Path(provider).stem} import named_export\n"
    dependent_text = dependency + original
    transitive_text = f"from {Path(dependent).stem} import another_export\n" + original
    prior = _edit(root, environment, {dependent: dependent_text, transitive: transitive_text})
    updated = _edit(root, environment, {provider: original.replace("return 2 +", "return 3 +")})
    reader = GitRepositoryReader(root)
    assert local_reuse_session._independent_paths(
        reader, prior, updated, set(paths), {provider}
    ) == set(unrelated)

    path = unrelated[0]
    entry = reader.object_at(updated, path)
    assert entry is not None
    finding = {
        "path": path,
        "start_line": 2,
        "end_line": 2,
        "content": "Review the return value.",
        "existing_code": "    return 2 + 0",
    }
    files = {
        path: CachedFile(
            entry.mode,
            entry.object_sha,
            prior,
            _RUN,
            (
                finding,
                {**finding, "content": "opaque-marker-only-for-this-test"},
                {**finding, "start_line": 999, "end_line": 999},
                {**finding, "existing_code": "other_name = 3"},
            ),
        )
    }
    result, dropped = local_reuse_session._revalidate(
        root, updated, files, ForbiddenMatcher.compile(("opaque-marker-only-for-this-test",))
    )
    assert result[0].findings == (finding,)
    assert dropped == 3


def test_connected_paths_scans_wide_trees_and_follows_removed_references(tmp_path):
    execution = load_script().execution
    environment = execution._isolated_probe_environment(tmp_path / "home")
    changed = "emitter.newtype"
    root, previous, current = execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=changed,
        baseline="ingress.route",
        changed="idle",
        context_files={
            **{f"tiny{i:05}.txt": "\n" for i in range(9_998)},
            "ingress.route": "zz-view",
            "zz-view": "output",
        },
    )
    reader = GitRepositoryReader(root, local_only=True)
    old, new = (
        {entry.path: entry for entry in reader.list_objects(ref)} for ref in (previous, current)
    )
    assert len(new) == 10_001
    with pytest.raises(RepositoryEvidenceError, match="batch blob request exceeds 10000 entries"):
        reader.read_blobs(tuple(new.values()))
    assert local_reuse_session.connected_paths(reader, new, old, {changed}) == {
        changed,
        "ingress.route",
        "zz-view",
    }


def test_clean_inventory_cannot_identify_which_group_read_a_changed_file(tmp_path):
    """Identical clean paths and read counts can require different fresh reviews."""
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, prior, paths, original = _fixture(tmp_path, environment)
    provider, left, right, *rest = paths
    head = _edit(root, environment, {provider: original.replace("return 2 +", "return 3 +")})
    reader = GitRepositoryReader(root)
    preview = _review_preview(dict.fromkeys(paths, True))
    digest = local_reuse_session._preview_digest(local_reuse_session._preview(preview))
    entries = reader.list_objects(prior)

    def selected_for_reuse(observed_reader):
        files = {}
        for entry in entries:
            if entry.path not in paths:
                continue
            reads = (dependency_path(provider),) if entry.path == observed_reader else ()
            scope = DependencyScope((entry.path,), reads)
            files[entry.path] = CachedFile(entry.mode, entry.object_sha, prior, _RUN, (), scope)
        cache = ReviewCache(ReviewRange(base, prior), "c" * 64, "d" * 64, files, digest)
        session = local_reuse_session.ReuseSession(
            root,
            tmp_path / "incremental.json",
            ReviewRange(base, head),
            [],
            cache.inputs_digest,
            (),
            (),
            ForbiddenMatcher.compile(()),
            cache,
        )
        assert session.select(preview) is not None
        return set(session.proposed or ())

    assert selected_for_reuse(left) == {right, *rest}
    assert selected_for_reuse(right) == {left, *rest}


def test_a_removed_reference_keeps_the_old_callee_fresh(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, _, paths, _ = _fixture(tmp_path, environment)
    caller, old, new, *unrelated = paths
    old_caller = "def run_probe():\n    return health_check()\n"
    previous = _edit(
        root,
        environment,
        {
            caller: old_caller,
            old: "def health_check():\n    return 1\n",
            new: "def readiness_probe():\n    return 2\n",
        },
    )
    head = _edit(root, environment, {caller: old_caller.replace("health_check", "readiness_probe")})
    assert local_reuse_session._independent_paths(
        GitRepositoryReader(root), previous, head, set(paths), {caller}
    ) == set(unrelated)


def test_reexport_through_unchanged_modules_and_unresolved_local_import_are_fresh(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    implementation = "src/project/implementation.py"
    caller = "consumer.py"
    unresolved = "opaque.py"
    unrelated = "plain.py"
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=implementation,
        baseline="def implementation():\n    return 1\n",
        changed="def implementation():\n    return 2\n",
        context_files={
            "src/project/__init__.py": "from .facade import renamed\n",
            "src/project/facade.py": "from .implementation import implementation as renamed\n",
            caller: "from project import renamed\ndef check():\n    return renamed() + 1\n",
            unresolved: "from project.missing import item\ndef other():\n    return item + 1\n",
            unrelated: "def untouched():\n    return 1\n",
        },
    )
    members = {implementation, caller, unresolved, unrelated}
    before = {
        path: (root / path).read_text().replace(" + 1", " + 2").replace("return 1", "return 2")
        for path in members - {implementation}
    }
    prior = _edit(root, environment, before)
    head = _edit(root, environment, {implementation: "def implementation():\n    return 3\n"})
    reader = GitRepositoryReader(root)
    assert set(reader.changed_paths(base, head)) == members
    assert local_reuse_session._independent_paths(
        reader, prior, head, members, {implementation}
    ) == {unrelated}


@pytest.mark.parametrize(
    "statement",
    (
        "from importlib import import_module",
        "from importlib import import_module as resolve",
        "from builtins import __import__ as load",
        "from builtins import len, exec as evaluate",
        "from importlib import util as sources",
        "from importlib.util import spec_from_file_location as spec",
        "from importlib.machinery import SourceFileLoader as loader",
        "from importlib.metadata import entry_points as available",
        "from importlib.resources.readers import FileReader as reader",
        "from pkgutil import resolve_name as lookup",
        "from pydoc import locate",
        "from pydoc import locate as lookup",
        "from pydoc import *",
        "import pydoc as docs\nlookup = docs.locate",
        "from runpy import run_module as run",
        "from zipimport import zipimporter as archive",
        "from importlib import *",
        "import importlib.util as sources",
    ),
)
def test_loader_import_is_dynamic_before_alias_binding(statement):
    module = local_reuse_session._python_module(statement)
    assert module.dynamic_imports
    assert module.static_imports


@pytest.mark.parametrize("binding", ("__builtins__", "another_module.__builtins__"))
def test_builtin_namespace_can_provide_a_dynamic_loader(binding):
    assert local_reuse_session._python_module(f"builtins_namespace = {binding}").dynamic_imports


@pytest.mark.parametrize(
    "statement",
    (
        "from pathlib import Path as LocalPath",
        "from builtins import len as measure",
        "from importlib.metadata import PackageNotFoundError, version as read_version",
        "from .importlib import import_module as local_import",
        "from .pydoc import locate as lookup",
    ),
)
def test_static_imports_with_aliases_keep_their_ordinary_classification(statement):
    module = local_reuse_session._python_module(statement)
    assert not module.dynamic_imports
    assert module.static_imports


def test_import_planner_keeps_loader_module_and_its_importers_fresh(tmp_path, monkeypatch):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, _, paths, original = _fixture(tmp_path, environment)
    loader, caller, changed, *unrelated = paths
    prior = _edit(
        root,
        environment,
        {
            loader: "from importlib import import_module as resolve\n" + original,
            caller: f"from {Path(loader).stem} import resolve as lookup\n" + original,
        },
    )
    head = _edit(root, environment, {changed: original.replace("return 2 +", "return 3 +")})
    preview = _review_preview(dict.fromkeys(paths, True))
    cache = ReviewCache(
        ReviewRange(base, prior),
        "c" * 64,
        "d" * 64,
        {
            entry.path: CachedFile(
                entry.mode, entry.object_sha, prior, _RUN, (), DependencyScope((entry.path,), ())
            )
            for entry in GitRepositoryReader(root).list_objects(prior)
            if entry.path in paths
        },
        local_reuse_session._preview_digest(local_reuse_session._preview(preview)),
    )
    session = local_reuse_session.ReuseSession(
        root,
        tmp_path / "incremental.json",
        ReviewRange(base, head),
        [],
        cache.inputs_digest,
        (),
        (),
        ForbiddenMatcher.compile(()),
        cache,
    )
    assert session.select(preview) == ["--exclude", ",".join(unrelated)]
    assert set(session.proposed or ()) == set(unrelated)

    monkeypatch.setattr(local_reuse_imports, "_MAX_IMPORT_RESOLUTION_STEPS", len(paths))
    limited = replace(session, proposed=None)
    assert limited.select(preview) is None
    assert limited.proposed is None
    assert "dependency inputs could not be qualified" in limited.reason


def test_import_resolution_work_is_charged_before_visiting_ambiguous_candidates(monkeypatch):
    candidates = (
        "src/pkg/helpers.py",
        "compat/pkg/helpers.py",
        "examples/pkg/helpers.py",
    )
    paths = ("caller.py", *candidates)
    selected = {"caller.py": ((StaticImport("pkg.helpers"),), False)}
    visited = []

    def load_imports(path):
        visited.append(path)
        return (), False

    dependencies = import_dependencies(paths, selected, load_imports)
    assert set(visited) == set(candidates)
    assert dependencies.dependants({candidates[0]}) == {candidates[0], "caller.py"}

    visited.clear()
    monkeypatch.setattr(local_reuse_imports, "_MAX_IMPORT_RESOLUTION_STEPS", 10)
    with pytest.raises(ReuseError, match="work limit"):
        import_dependencies(paths, selected, load_imports)
    assert visited == []


def test_import_resolution_charges_member_queries_with_no_candidates(monkeypatch):
    paths = ("caller.py",)
    selected = {
        "caller.py": ((StaticImport("pkg.optional.helpers", 0, ("first", "second")),), False)
    }

    def load_imports(path):
        pytest.fail(f"unexpected dependency: {path}")

    assert import_dependencies(paths, selected, load_imports).unknown == {"caller.py"}
    monkeypatch.setattr(local_reuse_imports, "_MAX_IMPORT_RESOLUTION_STEPS", 10)
    with pytest.raises(ReuseError, match="work limit"):
        import_dependencies(paths, selected, load_imports)


@pytest.mark.parametrize("character_limit", (170, 300))
def test_import_resolution_charges_qualified_keys_and_package_prefixes(
    monkeypatch, character_limit
):
    helper = "examples/example_namespace/pkg/nested/helper.py"
    initializer = "examples/example_namespace/pkg/__init__.py"
    paths = ("caller.py", helper, initializer)
    selected = {"caller.py": ((StaticImport("pkg.nested.helper"),), False)}
    visited = []

    def load_imports(path):
        visited.append(path)
        return (), False

    assert not import_dependencies(paths, selected, load_imports).unknown
    assert set(visited) == {helper, initializer}
    visited.clear()

    # Both caps fit the immutable path inventory and lookup of the short module name.
    # The lower one stops at the full key and the higher one stops at the prefix scan.
    monkeypatch.setattr(local_reuse_imports, "_MAX_IMPORT_LOOKUP_CHARS", character_limit)
    with pytest.raises(ReuseError, match="work limit"):
        import_dependencies(paths, selected, load_imports)
    assert visited == []


@pytest.mark.parametrize("valid_finding", [False, True])
def test_carried_group_admission_and_reporting_are_atomic(tmp_path, valid_finding):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, head, paths, _ = _fixture(tmp_path, environment)
    group = tuple(paths[:2])
    scope = DependencyScope(group, ())
    reader = GitRepositoryReader(root)
    current = {path: reader.object_at(head, path) for path in group}
    line = 2 if valid_finding else 9999
    record = {"path": group[0], "start_line": line, "end_line": line, "content": "Old finding."}
    assert all(entry is not None for entry in current.values())
    carried = {
        path: CachedFile(
            entry.mode, entry.object_sha, head, _RUN, (record,) if path == group[0] else (), scope
        )
        for path, entry in current.items()
    }
    session = local_reuse_session.ReuseSession(
        root,
        tmp_path / "incremental.json",
        ReviewRange(base, head),
        [],
        "c" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        full={path: local_reuse_session.PreviewFile("modified", 1, 1, True, "") for path in group},
        current=current,
        carried=carried,
        native_rules="d" * 64,
        complete=True,
    )
    report = replace(
        failed_report("result-validation"),
        outcome=ReviewOutcome("complete", "clean", False),
        publication={"state": "passed"},
    )
    result, admitted = session.admit({"status": "complete", "comments": []}, report, forbidden=())
    session.skipped.add("private-fixture.ts")
    assert local_reuse_session._path_admitted("feature!.py", ForbiddenMatcher.compile(()))
    assert not local_reuse_session._path_admitted(
        "feature!.py", ForbiddenMatcher.compile(("feature!.py",))
    )
    with pytest.raises(ReuseError, match="current DLP"):
        session.admit(
            {"status": "complete", "comments": []}, report, forbidden=("private-fixture.ts",)
        )
    session.skipped.clear()
    assert result[RESULT_KEY]["dropped_findings"] == (0 if valid_finding else 1)
    summary = local_summary(admitted)
    assert (
        "Toolkit coverage: groups reused 1, files reused 2."
        if valid_finding
        else "Toolkit coverage: groups reused 0, files reused 0."
    ) in summary
    grouped = f"- `{group[0]}`, `{group[1]}` from commit `{head}` and OCR run `{_RUN}`."
    assert (grouped in summary) is valid_finding
    assert all(f"`{path}` requires fresh review." in summary for path in group) is (
        not valid_finding
    )
    session.save()
    cache = read_cache(session.cache_path)
    assert cache is not None and {
        path for path, item in cache.files.items() if item.scope is None
    } == (set() if valid_finding else set(group))


def test_static_dependency_qualification_follows_content_under_arbitrary_names(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    content = "def compute_value():\n    return 1\n"
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="script",
        baseline=content,
        changed=content.replace("return 1", "return 2"),
        context_files={"specimen.data": "def other_value():\n    return 7\n"},
    )
    current = _edit(root, environment, {"script": content.replace("return 1", "return 3")})
    reader = GitRepositoryReader(root)
    assert local_reuse_session._independent_paths(
        reader, prior, current, {"script", "specimen.data"}, {"script"}
    ) == {"specimen.data"}
    shared = _edit(root, environment, {"script": "shared_value = 5\n" + content})
    with pytest.raises(ReuseError, match="shared declarations"):
        local_reuse_session._independent_paths(
            reader, prior, shared, {"script", "specimen.data"}, {"script"}
        )


def test_changed_unknown_code_requires_full_dependency_qualification(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="export.js",
        baseline="export const limit = 1;\n",
        changed="export const limit = 2;\n",
        context_files={"use.js": 'import {limit} from "./export.js";\n'},
    )
    head = _edit(root, environment, {"export.js": "export const limit = 3;\n"})
    with pytest.raises(ReuseError, match="unsupported shared source semantics"):
        local_reuse_session._independent_paths(
            GitRepositoryReader(root), prior, head, {"export.js", "use.js"}, {"export.js"}
        )


def test_native_confirmed_exclusion_changes_group_context(tmp_path, qualified_native_ocr):
    """An exact second preview can still put formerly separate files in one conversation."""

    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    module = load_script()
    env = module.execution._isolated_probe_environment(tmp_path / "home")
    repo, base, _ = module.execution._synthetic_repo(
        tmp_path,
        env,
        source_path="store.ts",
        baseline="export const limit = 1\n",
        changed="export const limit = 2\n",
    )
    head = _edit(
        repo,
        env,
        {
            "cart.ts": "export const total = 3\n",
            "report.sql": "SELECT 1\n",
            "notes.md": "Release notes.\n",
        },
    )
    rule = tmp_path / "rules.json"
    rule.write_text('{"include":["*.md"]}')
    args = [
        binary,
        "review",
        "--from",
        base,
        "--to",
        head,
        "--format",
        "json",
        "--effort",
        "low",
        "--concurrency",
        "1",
        "--rule",
        str(rule),
    ]
    narrowed = [*args, "--exclude", "notes.md"]
    full = local_reuse_session._preview(
        module.execution._run([*args, "--preview"], cwd=repo, env=env).encode()
    )
    run = gitlab_history.History(
        ReviewRange(base, head), "scope", ForbiddenMatcher.compile(()), full=full
    )
    assert set(full) == {"store.ts", "cart.ts", "report.sql", "notes.md"}
    assert all(row.selected for row in full.values())
    assert run.confirm(
        module.execution._run([*narrowed, "--preview"], cwd=repo, env=env).encode(), {"notes.md"}
    )
    requests = []

    def finish(body):
        text = "\n".join(message.get("content") or "" for message in body["messages"])
        requests.append(sorted(re.findall(r'<file path="([^"]+)">', text)))
        return {"name": "task_done", "arguments": "{}"}, "done"

    with module.peer._stub_gateway(tool_script=finish) as url:
        env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="fixture",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        for command, expected in (
            (args, [[p] for p in sorted(full)]),
            (narrowed, [sorted(set(full) - run.skipped)]),
        ):
            requests.clear()
            result = json.loads(module.execution._run(command, cwd=repo, env=env))
            assert result["status"] == "complete"
            assert sorted(sorted(group["files"]) for group in result["groups"]) == expected
            assert sorted(requests) == expected


def test_mixed_language_push_refuses_typescript_signature_and_sql_edits(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    files = {
        "store.ts": "export function openLedger(id: string) { return id; }\n",
        "cart.ts": 'import { openLedger } from "./store";\nopenLedger("cart");\n',
        "report.sql": "SELECT debit, credit FROM entries;\n",
        "dashboard.ts": "export const amount = (row: number[]) => row[0];\n",
    }
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="notes.md",
        baseline="Status pending.\n",
        changed="Status ready.\n",
        context_files=files,
    )
    selected = {*files, "notes.md"}
    reader = GitRepositoryReader(root, local_only=True)
    signature_head = _edit(
        root, environment, {"store.ts": "export function openLedger(id: number) { return id; }\n"}
    )
    reordered = "SELECT credit, debit FROM entries;\n"
    sql_head = _edit(root, environment, {"report.sql": reordered})
    with closing(sqlite3.connect(":memory:")) as database:
        database.execute("CREATE TABLE entries (debit INTEGER, credit INTEGER)")
        database.execute("INSERT INTO entries VALUES (3, 5)")
        for revision, query, expected_amount in (
            (signature_head, files["report.sql"], 3),
            (sql_head, reordered, 5),
        ):
            assert reader.read_blob(revision, "dashboard.ts") == files["dashboard.ts"].encode()
            assert reader.read_blob(revision, "report.sql") == query.encode()
            assert database.execute(query).fetchone()[0] == expected_amount

    for path, previous, head in (
        ("store.ts", prior, signature_head),
        ("report.sql", signature_head, sql_head),
    ):
        with pytest.raises(ReuseError, match="unsupported shared source semantics"):
            local_reuse_session._independent_paths(reader, previous, head, selected, {path})


@pytest.mark.parametrize("variable", ["memo", "cache"])
def test_markdown_stem_matches_an_unrelated_typescript_variable(tmp_path, variable):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="cache.md",
        baseline="Status pending.\n",
        changed="Status ready.\n",
        context_files={"other.ts": f"export const {variable} = 1;\n"},
    )
    head = _edit(root, environment, {"cache.md": "Status published.\n"})
    candidates = local_reuse_session._independent_paths(
        GitRepositoryReader(root, local_only=True),
        prior,
        head,
        {"cache.md", "other.ts"},
        {"cache.md"},
    )
    assert candidates == ({"other.ts"} if variable == "memo" else set())


def test_json_edit_rechecks_executable_consumers_and_dot_prefixed_file_references(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=".settings.json",
        baseline='{"featureEnabled": false}\n',
        changed='{"featureEnabled": true}\n',
        context_files={
            "guide.md": "See [settings](./.settings.json).\n",
            "other.md": "Unrelated document.\n",
            "program.sh": 'printf "%s" "$runtime_flag"\n',
        },
    )
    head = _edit(root, environment, {".settings.json": '{"featureEnabled": false}\n'})
    reader = GitRepositoryReader(root)
    selected = {".settings.json", "guide.md", "other.md", "program.sh"}
    assert local_reuse_session._independent_paths(
        reader, prior, head, selected, {".settings.json"}
    ) == {"other.md"}
    changed_interface = _edit(root, environment, {".settings.json": '{"newOption": false}\n'})
    with pytest.raises(ReuseError, match="new data interface"):
        local_reuse_session._independent_paths(
            reader, head, changed_interface, selected, {".settings.json"}
        )


@pytest.mark.parametrize(
    ("mode", "prefix"),
    ((0o755, ""), (0o644, "#!/bin/sh\n")),
)
def test_executable_content_cannot_qualify_as_markdown_data(tmp_path, mode, prefix):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="settings.json",
        baseline='{"featureEnabled": false}\n',
        changed='{"featureEnabled": true}\n',
        context_files={"unrelated.md": "Unrelated document.\n"},
    )
    script = root / "check.md"
    script.touch(mode=mode)
    prior = _edit(root, environment, {"check.md": prefix + 'printf "%s" "$runtime_flag"\n'})
    head = _edit(root, environment, {"settings.json": '{"featureEnabled": false}\n'})
    reader = GitRepositoryReader(root)
    selected = {"settings.json", "unrelated.md", "check.md"}
    assert local_reuse_session._independent_paths(
        reader, prior, head, selected, {"settings.json"}
    ) == {"unrelated.md"}
    changed_script = _edit(root, environment, {"check.md": prefix + 'printf "%s" "$other_flag"\n'})
    with pytest.raises(ReuseError, match="unsupported shared source semantics"):
        local_reuse_session._independent_paths(reader, head, changed_script, selected, {"check.md"})


@pytest.mark.parametrize(
    "link",
    (
        "[Setup](../guide%2Dsetup.md#configure)\n",
        r"[Setup](../guide\-setup.md)" + "\n",
        "[Setup][guide]\n\n[guide]: ../guide%2Dsetup.md\n",
        "[Unavailable](../unknown%2Dsetup.md)\n",
        '<a href="../guide%2Dsetup.md">Setup</a>\n',
    ),
)
def test_markdown_rechecks_resolved_or_ambiguous_link_dependencies(tmp_path, link):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="guide-setup.md",
        baseline="Previous setup.\n",
        changed="Reviewed setup.\n",
        context_files={"notes/link.md": link, "unrelated.md": "Unrelated document.\n"},
    )
    head = _edit(root, environment, {"guide-setup.md": "Current setup.\n"})
    assert local_reuse_session._independent_paths(
        GitRepositoryReader(root),
        prior,
        head,
        {"guide-setup.md", "notes/link.md", "unrelated.md"},
        {"guide-setup.md"},
    ) == {"unrelated.md"}


def test_large_markdown_dependency_after_the_read_limit(tmp_path):
    """Truncating either revision would miss the only link to the unchanged consumer."""
    from ocr_toolkit.evidence.repository import RepositoryEvidenceError

    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    limit = local_reuse_session._MAX_SYNTAX_BYTES
    prefix = "A line.\n" * (limit // 8 + 1)
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="notes.md",
        baseline="Previous release.\n",
        changed=prefix + "See [details](guide.md).\n",
        context_files={"guide.md": "Details.\n", "other.md": "Unrelated.\n"},
    )
    head = _edit(root, environment, {"notes.md": "Current release.\n"})
    selected = {"notes.md", "guide.md", "other.md"}
    bounded = GitRepositoryReader(root, local_only=True, max_file_bytes=limit)
    with pytest.raises(RepositoryEvidenceError, match="blob exceeds"):
        local_reuse_session._independent_paths(bounded, prior, head, selected, {"notes.md"})
    complete = GitRepositoryReader(root, local_only=True, max_file_bytes=limit + 128)
    for before, after in ((prior, head), (head, prior)):
        assert local_reuse_session._independent_paths(
            complete, before, after, selected, {"notes.md"}
        ) == {"other.md"}


def test_unselected_markdown_link_makes_its_selected_chain_uncertain(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, _, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="details.md",
        baseline="Previous setup.\n",
        changed="Reviewed setup.\n",
        context_files={
            "guide.md": "[Index](catalog/index.md) and [Setup](linked%2Dsetup.md)\n",
            "catalog/index.md": "[Details](../details.md)\n",
            "cover.md": "[Guide](guide.md)\n",
            "linked-setup.md": "More guidance.\n",
            "unrelated.md": "Unrelated document.\n",
        },
    )
    head = _edit(root, environment, {"details.md": "Current setup.\n"})
    reader = GitRepositoryReader(root)
    selected = {"details.md", "guide.md", "unrelated.md"}
    for selection in (selected, selected | {"cover.md", "linked-setup.md"}):
        assert local_reuse_session._independent_paths(
            reader, prior, head, selection, {"details.md"}
        ) == {"unrelated.md"}


@pytest.mark.parametrize("rule", ("manual.TXT", "guidance/intro.markdown", ".md"))
def test_native_file_rule_references_fail_reuse_qualification(tmp_path, rule):
    path = tmp_path / "rule.json"
    path.write_text(json.dumps({"rules": [{"path": "**/*.py", "rule": rule}]}))
    with pytest.raises(ReuseError, match="inline rules"):
        local_reuse_session._rule_layer(path)


def test_narrowed_preview_requires_exact_selection(tmp_path):
    cache = CachedFile("100644", "d" * 40, "b" * 40, _RUN, ())
    session = local_reuse_session.ReuseSession(
        tmp_path,
        tmp_path / "unused.json",
        ReviewRange("a" * 40, "c" * 40),
        [],
        "d" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        full=local_reuse_session._preview(_review_preview({"new.py": True, "same.py": True})),
        proposed={"same.py": cache},
    )
    assert not session.confirm(_review_preview({"new.py": False, "same.py": False}))
    assert session.carried is None
    assert session.confirm(_review_preview({"new.py": True, "same.py": False}))
    assert session.carried == {"same.py": cache}
    assert session.fresh == {"new.py"}
    with pytest.raises(ReuseError, match="narrowed"):
        session.verify_native({"manifest": {}})
    from tests.test_result_contract import manifest_result

    session.rule_inputs_stable = True
    session.native_version = "1.14.11"
    item = {"item_id": "d" * 64, "path": "new.py", "fingerprint": "c" * 64}
    payload = manifest_result("complete", selected=[], completed=[])
    payload["comments"] = []
    manifest = payload["manifest"]
    manifest.update(
        run_id=_RUN,
        execution={"ocr_version": "v1.14.11", "rule_config_sha256": "e" * 64},
        input={
            "mode": "range",
            "requested_from": session.review_range.base,
            "resolved_base": session.review_range.base,
            "requested_head": session.review_range.head,
            "resolved_head": session.review_range.head,
            "exact_range": session.review_range.exact_range,
        },
    )
    coverage = manifest["coverage"]
    coverage["selected"] = coverage["completed"] = [item]
    with pytest.raises(ReuseError, match="narrowed"):
        session.verify_native(payload)
    coverage["excluded"] = [
        {"item_id": "f" * 64, "path": "same.py", "exclude_reason": "user_exclude"}
    ]
    assert session.verify_native(payload)
    session.full["tests/ignored.py"] = local_reuse_session.PreviewFile(
        "modified", 1, 1, False, "default_path"
    )
    with pytest.raises(ReuseError, match="narrowed"):
        session.verify_native(payload)
    coverage["excluded"].append(
        {"item_id": "b" * 64, "path": "tests/ignored.py", "exclude_reason": "default_path"}
    )
    assert session.verify_native(payload)
    session.full["tracked.py"] = local_reuse_session.PreviewFile(
        "modified", 1, 1, False, "gitignore"
    )
    with pytest.raises(ReuseError, match="narrowed"):
        session.verify_native(payload)
    session.allows_gitignore_omission = True
    assert session.verify_native(payload)
    coverage["excluded"].pop()
    with pytest.raises(ReuseError, match="narrowed"):
        session.verify_native(payload)


@pytest.mark.parametrize(
    "analysis_input, source_reads", (("flag", False), ("env", False), ("flag", True))
)
def test_native_reuse_reviews_two_files_reuses_fifteen_and_invalidates_rules(
    tmp_path,
    monkeypatch,
    qualified_native_ocr,
    capsys,
    analysis_input,
    source_reads,
    check_darwin_recovery_launches,
):
    _native_reuse_case(
        tmp_path,
        monkeypatch,
        qualified_native_ocr,
        capsys,
        analysis_input,
        source_reads,
        check_launches=check_darwin_recovery_launches,
    )


def test_native_diagram_and_analysis_seed_independent_file_groups(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_reuse_case(
        tmp_path, monkeypatch, qualified_native_ocr, capsys, "flag", False, diagram=True
    )


def test_native_diagram_baseline_reuses_other_groups_on_the_same_head(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_reuse_case(
        tmp_path,
        monkeypatch,
        qualified_native_ocr,
        capsys,
        "flag",
        True,
        diagram=True,
        same_head=True,
    )


def test_native_incomplete_carried_finding_returns_partial_after_delivery(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_reuse_case(
        tmp_path, monkeypatch, qualified_native_ocr, capsys, "flag", False, drop=True
    )


def test_native_reuse_reuses_21_markdown_and_json_files_after_unchanged_search(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_reuse_case(
        tmp_path, monkeypatch, qualified_native_ocr, capsys, "flag", True, mixed=True
    )


def test_native_reuse_reuses_bounded_markdown_results_and_rechecks_invalidated_groups(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_reuse_case(
        tmp_path,
        monkeypatch,
        qualified_native_ocr,
        capsys,
        "flag",
        False,
        mixed=True,
        bounded_tools=True,
    )


@pytest.mark.parametrize(
    ("tool", "arguments", "result"),
    (
        (
            "ocr_toolkit_evidence",
            {"action": "list"},
            {
                "records": [],
                "next_cursor": "continued",
                "returned": 0,
            },
        ),
        (
            "ocr_toolkit_evidence",
            {"action": "list", "cursor": "later"},
            {
                "records": [],
                "next_cursor": None,
                "returned": 0,
            },
        ),
        (
            "ocr_toolkit_evidence_search",
            {"query": "example"},
            {
                "schema_version": "ocr.evidence-search/v1",
                "matches": [],
                "truncated": False,
                "returned": 0,
                "total_matches": 3,
            },
        ),
        (
            "ocr_toolkit_evidence_search",
            {"query": "example"},
            {
                "schema_version": "ocr.evidence-search/v1",
                "matches": [],
                "truncated": True,
                "returned": 0,
                "total_matches": 3,
            },
        ),
        (
            "ocr_toolkit_evidence_coverage",
            {"kind": "repository.file"},
            {
                "schema_version": "ocr.evidence-coverage-query/v1",
                "state": "unknown",
                "coverage_records": 1,
                "truncated": False,
            },
        ),
    ),
)
def test_incomplete_evidence_results_cannot_qualify_for_replay(tool, arguments, result):
    with pytest.raises(ReuseError, match="incomplete"):
        observed_replay(tool, arguments, json.dumps(result))


def test_followup_search_hit_invalidates_a_previous_repository_wide_miss(tmp_path):
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    root, base, prior = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path="store.ts",
        baseline="export const ready = false;\n",
        changed="export const ready = true;\n",
        context_files={"notes.md": "Status ready.\n"},
    )
    line = "export function openLedger(id: string) { return id; }"
    head = _edit(root, environment, {"store.ts": line + "\n"})
    reader = GitRepositoryReader(root, local_only=True)
    baseline = ReplayVerifier(reader, ReviewRange(base, prior), None, lambda _: True)
    current = ReplayVerifier(reader, ReviewRange(base, head), None, lambda _: True)
    query = {"search_text": "openLedger"}
    miss = "No matches found"
    repository_search = observed_replay("code_search", query, miss)
    stable_observations = (
        observed_replay(
            "code_search", {**query, "side": "old"}, f"SIDE: old\nREVISION: {base}\n{miss}"
        ),
        observed_replay("code_search", {**query, "file_patterns": ["notes.md"]}, miss),
        observed_replay("file_find", {"query_name": "store.ts"}, "store.ts"),
    )
    assert all(baseline.verifies(replay) for replay in (repository_search, *stable_observations))
    assert not current.verifies(repository_search)
    assert current.verifies(
        observed_replay("code_search", query, f"File: store.ts\nMatch lines: 1\n1|{line}\n\n")
    )
    assert all(current.verifies(replay) for replay in stable_observations)


@pytest.mark.parametrize("trace_limited", [False, True])
def test_native_reuse_names_why_every_group_is_unqualified(
    tmp_path, monkeypatch, qualified_native_ocr, capsys, trace_limited
):
    """Deliver per-group or bounded-trace reasons without changing native coverage."""

    if trace_limited:
        monkeypatch.setattr("ocr_toolkit.review_trace.MAX_OBSERVED_SOURCE_BYTES", 1_000)
    _native_reuse_case(
        tmp_path,
        monkeypatch,
        qualified_native_ocr,
        capsys,
        "flag",
        False,
        diagnostics_only=True,
        trace_limited=trace_limited,
    )


@pytest.mark.parametrize(
    "retry_change",
    ["none", "rules", "changed-head", "replay", "partial-trace", "complete-trace", "filtered"],
)
def test_native_reuse_checkpoint_after_provider_failure(
    tmp_path, monkeypatch, qualified_native_ocr, capsys, retry_change
):
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    executable = str(Path(binary).resolve(strict=True))
    compat = load_script()
    home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(home)
    bin_dir = Path(executable).parent
    if Path(executable).name != "ocr":
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "ocr").symlink_to(executable)
    environment["PATH"] = f"{bin_dir}{os.pathsep}{environment['PATH']}"
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_", "CI_")):
            monkeypatch.delenv(name)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    root, base, head, paths, content = _fixture(tmp_path, environment)
    monkeypatch.chdir(root)
    completed = set(paths[:7])
    unverified = paths[3]
    qualified = completed - {unverified}
    reader, dependency = paths[0], paths[1]
    search_owner = paths[2]

    observe = local_reuse_session.ReuseSession.observe_native_dependencies

    def observe_mismatched_fingerprint(session, session_home, *, native_root=None):
        observe(session, session_home, native_root=native_root)
        assert session.observed_dependencies is not None
        assert reader in session.observed_dependencies.done_items
        session.observed_dependencies.done_items[reader] = "f" * 64

    class Peer(compat.peer._StubHandler):
        limited = False
        finding_text = "Review the return value."
        seen: set[str] = set()
        request_lock = threading.Lock()

        def do_POST(self):
            size = int(self.headers["Content-Length"])
            assert 0 < size <= 2_000_000
            body = self.rfile.read(size)
            request = json.loads(body)
            tools = {tool["function"]["name"] for tool in request.get("tools") or ()}
            if "task_done" in tools:
                path = self._review_path(request["messages"])
                assert path in paths
                with self.request_lock:
                    self.seen.add(path)
                if self.limited and path not in completed:
                    self.send_response(429)
                    self.send_header("Content-Length", "0")
                    self.send_header("x-should-retry", "false")
                    self.end_headers()
                    return
            self.rfile = io.BytesIO(body)
            super().do_POST()

        @staticmethod
        def tool_script(request):
            messages = request["messages"]
            path = Peer._review_path(messages)
            calls = [
                call["function"]["name"]
                for message in messages
                for call in message.get("tool_calls") or []
            ]
            if not calls:
                name, arguments = "ocr_toolkit_evidence", {"action": "summary"}
            elif path == reader and len(calls) == 1:
                name, arguments = (
                    "file_read",
                    {"file_path": dependency, "start_line": 2, "end_line": 2},
                )
            elif path == search_owner and len(calls) == 1:
                name, arguments = "file_find", {"query_name": dependency}
            elif Peer.limited and path == unverified and len(calls) == 1:
                name, arguments = (
                    "code_search",
                    {"search_text": "example", "file_patterns": [":(glob)**/*.py"]},
                )
            elif "code_comment" not in calls:
                name, arguments = (
                    "code_comment",
                    {
                        "comments": [
                            {
                                "path": path,
                                "existing_code": "    return 2 + 0",
                                "content": (
                                    "Contact synthetic@example.invalid."
                                    if retry_change == "filtered"
                                    and Peer.limited
                                    and path == reader
                                    else Peer.finding_text
                                ),
                                "category": "maintainability",
                                "severity": "low",
                            }
                        ]
                    },
                )
            else:
                name, arguments = "task_done", {}
            return {"name": name, "arguments": json.dumps(arguments)}, f"local-{len(calls)}"

    def run(label, expected_exit):
        result, diagnostic, report = (
            tmp_path / f"{label}.{ext}" for ext in ("json", "stderr", "md")
        )
        Peer.seen.clear()
        args = ["--from", base, "--to", head, "--concurrency", "2", "--no-filter"]
        if expected_exit == os.EX_TEMPFAIL:
            code = cli.main(
                [
                    "review",
                    "--local",
                    "--reuse",
                    "--result",
                    str(result),
                    "--stderr",
                    str(diagnostic),
                    "--report",
                    str(report),
                    "--",
                    *args,
                ]
            )
        else:
            # Qualify the isolated strict-group checkpoint independently of native resume
            # and intentional file skips, both of which also handle public --reuse retries.
            code = review_runner.run_evidence_review(
                result, diagnostic, args, local=True, group_reuse=True, report_path=report
            )
        output = capsys.readouterr()
        assert code == expected_exit, (
            output.err,
            diagnostic.read_text() if diagnostic.exists() else "",
        )
        if expected_exit == os.EX_TEMPFAIL:
            assert not result.exists() and not report.exists()
            return None, "", output.err
        return json.loads(result.read_text()), report.read_text(), output.err

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/v1"
    original_url_parser = provider_config._parse_https_url
    monkeypatch.setattr(
        provider_config,
        "_parse_https_url",
        lambda value, option: (
            urlsplit(value) if value == url else original_url_parser(value, option)
        ),
    )
    for name, value in {
        "OCR_LLM_URL": url,
        "OCR_LLM_MODEL": "synthetic-model",
        "OCR_LLM_TOKEN": "synthetic-token",
        "OCR_LLM_PROTOCOL": "openai",
        "OCR_REVIEW_EFFORT": "low",
        "OCR_TELEMETRY_ENABLED": "false",
    }.items():
        monkeypatch.setenv(name, value)

    try:
        with monkeypatch.context() as invocation:
            if retry_change == "complete-trace":
                invocation.setattr(
                    local_reuse_session.ReuseSession,
                    "observe_native_dependencies",
                    observe_mismatched_fingerprint,
                )
            _, baseline_report, _ = run("baseline", 0)
        baseline_path = cache_path_for(home, root)
        checkpoint_path = checkpoint_path_for(baseline_path)
        baseline_bytes = baseline_path.read_bytes()
        assert not checkpoint_path.exists()
        if retry_change == "complete-trace":
            baseline = read_cache(baseline_path)
            assert baseline is not None and not any(file.scope for file in baseline.files.values())
            assert "Unqualified groups by reason: native_trace_corrupt 17." in baseline_report
            return
        rules = root / ".opencodereview" / "rule.json"
        rules.parent.mkdir(exist_ok=True)
        rules.write_text('{"exclude":["unused-example.py"]}')

        Peer.limited = True
        with monkeypatch.context() as invocation:
            if retry_change == "partial-trace":
                invocation.setattr(
                    local_reuse_session.ReuseSession,
                    "observe_native_dependencies",
                    observe_mismatched_fingerprint,
                )
            partial, markdown, diagnostics = run("interrupted", 1)
        assert Peer.seen == set(paths)
        if retry_change == "filtered":
            assert "synthetic@example.invalid" not in markdown
            assert "The filtered publication result could not seed a checkpoint." in markdown
            assert "Checkpoint eligibility from this run: groups 0, files 0." in markdown
            assert "Completed files outside eligible groups: 7. Unfinished files: 10." in markdown
            assert not checkpoint_path.exists()
            return
        assert partial["status"] == "partial"
        assert "selected 17; completed 7; reused 0; failed 10" in markdown
        assert baseline_path.read_bytes() == baseline_bytes
        if retry_change == "partial-trace":
            assert "Checkpoint eligibility from this run: groups 0, files 0." in markdown
            assert "Unqualified groups by reason: native_trace_corrupt 7." in markdown
            assert not checkpoint_path.exists()
            return
        assert "OCR reuse checkpoint saved" in diagnostics
        assert "Groups saved: 6. Files saved: 6." in diagnostics
        assert "Checkpoint eligibility from this run: groups 6, files 6." in markdown
        assert "Completed files outside eligible groups: 1. Unfinished files: 10." in markdown
        assert "Unqualified groups by reason: search_pathspec 1." in markdown
        assert stat.S_IMODE(checkpoint_path.stat().st_mode) == 0o600
        checkpoint = read_checkpoint(
            checkpoint_path, identity_key(baseline_path), read_cache(baseline_path)
        )
        assert checkpoint is not None and set(checkpoint.files) == qualified
        assert {file.source_run for file in checkpoint.files.values()} == {
            partial["manifest"]["run_id"]
        }
        assert all(file.findings for file in checkpoint.files.values())
        assert checkpoint.files[reader].scope.head_paths == (dependency_path(dependency),)
        assert "retry_report" not in checkpoint_path.read_text()

        if retry_change == "none":
            saved_checkpoint = checkpoint_path.read_bytes()
            with review_runner.locked_review_run(repository_artifacts(root)):
                _, _, busy = run("concurrent-review", os.EX_TEMPFAIL)
            assert "another review is already running" in busy
            assert checkpoint_path.read_bytes() == saved_checkpoint
            assert baseline_path.read_bytes() == baseline_bytes

            again, again_report, _ = run("interrupted-again", 1)
            assert Peer.seen == set(paths) - qualified
            assert again["status"] == "partial"
            assert "Native Coverage: selected 11; completed 1; reused 0; failed 10" in again_report
            assert "Checkpoint eligibility from this run: groups 0, files 0." in again_report
            assert "Narrowed review inputs require fresh group evidence" in again_report
            assert checkpoint_path.read_bytes() == saved_checkpoint
            assert baseline_path.read_bytes() == baseline_bytes

        Peer.limited = False
        Peer.finding_text = "Check the updated return value."
        if retry_change == "rules":
            rules.write_text('{"exclude":["another-unused-example.py"]}')
        elif retry_change == "changed-head":
            head = _edit(root, environment, {dependency: f"{content}\n# changed dependency\n"})
        elif retry_change == "replay":
            scoped_file = checkpoint.files[search_owner]
            assert scoped_file.scope is not None
            (search,) = scoped_file.scope.replays
            changed_scope = replace(scoped_file.scope, replays=(replace(search, result="f" * 64),))
            checkpoint.files[search_owner] = replace(scoped_file, scope=changed_scope)
            write_checkpoint(
                checkpoint_path, checkpoint, identity_key(baseline_path), read_cache(baseline_path)
            )
        result, markdown, diagnostics = run("retry", 0)
        excluded = {"none": qualified, "replay": qualified - {search_owner}}.get(
            retry_change, set()
        )
        assert Peer.seen == set(paths) - excluded
        assert result["status"] == "complete"
        assert result["manifest"]["coverage"]["reused"] == []
        reused = result["toolkit_incremental"]["reused"]
        assert {file["path"] for file in reused} == excluded
        assert all(
            file["source_run"] == partial["manifest"]["run_id"]
            and file["findings"][0]["content"] == "Review the return value."
            for file in reused
        )
        assert any(finding["content"] == Peer.finding_text for finding in result["comments"])
        assert (
            f"Toolkit coverage: groups reused {len(excluded)}, files reused {len(excluded)}."
            in markdown
        )
        assert "OCR reuse baseline saved" in diagnostics
        assert not checkpoint_path.exists()
        baseline = read_cache(baseline_path)
        assert baseline is not None and set(baseline.files) == set(paths)
        assert {path for path, file in baseline.files.items() if file.scope} == (
            excluded if retry_change in {"none", "replay"} else set(paths)
        )
        if retry_change == "none":
            # Interruption after atomic baseline replacement can leave its old checkpoint behind.
            checkpoint_path.write_bytes(saved_checkpoint)
            checkpoint_path.chmod(0o600)
            refresh, refresh_report, _ = run("full-refresh", 0)
            assert Peer.seen == set(paths)
            assert refresh["toolkit_incremental"]["reused_count"] == 0
            assert "Review the return value." not in refresh_report
            assert Peer.finding_text in refresh_report
            refreshed = read_cache(baseline_path)
            assert refreshed is not None
            assert all(file.scope for file in refreshed.files.values())
            assert not checkpoint_path.exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_native_reuse_replays_diff_search_evidence_and_deterministic_read_failure(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
):
    _native_reuse_case(
        tmp_path, monkeypatch, qualified_native_ocr, capsys, "flag", False, advanced=True
    )


def _native_reuse_case(
    tmp_path,
    monkeypatch,
    qualified_native_ocr,
    capsys,
    analysis_input,
    source_reads,
    *,
    diagram=False,
    same_head=False,
    drop=False,
    mixed=False,
    diagnostics_only=False,
    trace_limited=False,
    advanced=False,
    bounded_tools=False,
    check_launches=nullcontext,
):
    qualifying_candidate = bool(os.environ.get("OCR_QUALIFY_CANDIDATE"))
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    bin_dir = Path(binary).parent
    if Path(binary).name != "ocr":
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "ocr").symlink_to(binary)
    environment["PATH"] = f"{bin_dir}{os.pathsep}{environment['PATH']}"
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_", "CI_")):
            monkeypatch.delenv(name)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "")
    monkeypatch.setenv("GIT_NO_LAZY_FETCH", "1")

    if mixed:
        root, base, first, paths, texts = _mixed_fixture(
            tmp_path, environment, bounded_tools=bounded_tools
        )
        rule = root / ".opencodereview" / "rule.json"
        rule.parent.mkdir(exist_ok=True)
        rule.write_text('{"include":["*.md"]}')
    else:
        root, base, first, paths, previous_text = _fixture(
            tmp_path,
            environment,
            guidance_overview=diagram,
            bounded_dependencies=analysis_input == "env",
        )
        texts = dict.fromkeys(paths, previous_text)
    monkeypatch.chdir(root)
    seen: Counter[str] = Counter()
    lock = threading.Lock()
    direct_affected, direct_unchanged, broad = paths[2:5]
    direct_targets = {direct_unchanged: paths[5]}
    if not mixed:
        direct_targets[direct_affected] = paths[0]
    confirmed_reads: set[str] = set()
    confirmed_search: set[str] = set()
    search_text = "Release notes" if mixed else "missing_synthetic_symbol"
    operator_token = "roverJune"
    unqualified_reasons = (
        "Unqualified groups by reason: native_trace_truncated 17 ("
        if trace_limited
        else "Unqualified groups by reason: search_pathspec 15, search_tool 1, unsupported_tool 1."
    )
    evidence_path = paths[10]
    advanced_calls = {
        paths[6]: ("file_find", {"query_name": paths[10]}),
        paths[7]: ("file_read_diff", {"path_array": [paths[8], paths[-1]]}),
        paths[8]: ("file_read", {"file_path": paths[11], "start_line": 999, "end_line": 999}),
        paths[9]: ("ocr_toolkit_evidence_search", {"query": "missing example evidence"}),
        evidence_path: (
            "ocr_toolkit_evidence",
            {"action": "list", "kind": "repository.file", "ref": "base", "page_size": 50},
        ),
    }
    bounded_read, bounded_search, changed_read, changed_search = (
        paths[3],
        paths[5],
        paths[11],
        paths[13],
    )
    bounded_calls = {
        bounded_read: (
            ("file_read", {"file_path": bounded_read, "start_line": 4, "end_line": 540}),
        ),
        bounded_search: (
            ("code_search", {"search_text": "Example marker", "file_patterns": [bounded_read]}),
            (
                "code_search",
                {
                    "search_text": "Example (marker|sample)",
                    "use_perl_regexp": True,
                    "file_patterns": ["*.md", f":(exclude){paths[1]}"],
                },
            ),
        ),
        changed_read: (("file_read", {"file_path": paths[1], "start_line": 4, "end_line": 540}),),
        changed_search: (
            (
                "code_search",
                {
                    "search_text": "Example state is (ready|active)",
                    "use_perl_regexp": True,
                    "file_patterns": [paths[1]],
                },
            ),
        ),
    }
    bounded_responses: dict[str, tuple[str, ...]] = {}
    diagram_on = False
    diagram_owner = paths[0]
    confirmed_diagram: set[str] = set()
    observed_backgrounds: dict[bool, set[bytes]] = {True: set(), False: set()}
    changed_now = set()
    if mixed:
        edited_texts = {path: text.replace("ready", "active") for path, text in texts.items()}
        comment_anchors = {
            path: texts[path].splitlines()[2 if path.endswith(".md") else 1] for path in paths
        }
        updated_anchors = {
            path: text.replace("ready", "active") for path, text in comment_anchors.items()
        }
        if bounded_tools:
            edited_texts[paths[1]] = edited_texts[paths[1]].replace(
                "End of appendix.", "End of material."
            )
    else:
        edited_texts = {
            path: text.replace("return 2 +", "return 3 +") for path, text in texts.items()
        }
        comment_anchors = dict.fromkeys(paths, "    return 2 + 0")
        updated_anchors = dict.fromkeys(paths, "    return 3 + 0")

    def tool_script(request):
        messages = request["messages"]
        names = [
            call["function"]["name"]
            for message in messages
            for call in message.get("tool_calls") or ()
        ]
        path = compat.peer._StubHandler._review_path(messages)
        assert path in paths
        reviewed = {
            member
            for message in messages
            if isinstance(content := message.get("content"), str)
            for block in re.findall(r"<review_files>(.*?)</review_files>", content, re.S)
            for member in re.findall(r'<file path="([^"\r\n]+)">', block)
        }
        if not names:
            if diagram:
                # The exact private background has to reach the native model prompt.
                bootstrap = repository_artifacts(root).bootstrap.read_bytes().decode("utf-8")
                assert "Optional overview truncated" in bootstrap
                assert any(
                    bootstrap.rstrip("\n") in (message.get("content") or "") for message in messages
                )
                assert bootstrap.endswith(_DIAGRAM_GUIDANCE) == diagram_on
                file_review = bootstrap.removesuffix(_DIAGRAM_GUIDANCE)
                normalized = re.sub(
                    r"- head: `[0-9a-f]{40}`\n", "- head: <review head>\n", file_review, count=1
                )
                with lock:
                    observed_backgrounds[diagram_on].add(normalized.encode("utf-8"))
            assert path in reviewed and reviewed <= set(paths)
            with lock:
                seen.update(reviewed)
            name, arguments = "ocr_toolkit_evidence", {"action": "summary"}
        elif diagram_on and path == diagram_owner and len(names) == 1:
            assert any(tool["function"]["name"] == DIAGRAM_TOOL_NAME for tool in request["tools"])
            name, arguments = "file_read_diff", {"path_array": paths[1:]}
        elif diagram_on and path == diagram_owner and len(names) == 2:
            assert any(
                f"==== FILE: {paths[-1]} ====" in (message.get("content") or "")
                for message in messages
            )
            name, arguments = (
                DIAGRAM_TOOL_NAME,
                {
                    "state": "generated",
                    "base_sha": base,
                    "head_sha": first,
                    "diagram": {
                        "kind": "flowchart",
                        "nodes": [
                            {
                                "id": "start",
                                "kind": "step",
                                "label": "Start change",
                                "references": references(paths[0], 2, 2),
                            },
                            {
                                "id": "finish",
                                "kind": "step",
                                "label": "Finish change",
                                "references": references(paths[-1], 2, 2),
                            },
                        ],
                        "edges": [
                            {
                                "source": "start",
                                "target": "finish",
                                "condition": "Next step",
                                "references": references(paths[-1], 2, 2),
                            }
                        ],
                    },
                },
            )
        elif source_reads and len(names) == 1 and path in direct_targets:
            name, arguments = (
                "file_read",
                {
                    "file_path": direct_targets[path],
                    "side": "new",
                    "start_line": 2,
                    "end_line": 2,
                },
            )
        elif source_reads and len(names) == 1 and path == broad:
            name, arguments = "code_search", {"search_text": search_text}
        elif diagnostics_only and len(names) == 1:
            if path == paths[0]:
                name, arguments = "code_search", {"search_text": operator_token}
            elif path == paths[1]:
                name, arguments = "unregistered_review_tool", {}
            else:
                # Native accepts this pathspec syntax. The replay grammar is narrower.
                name, arguments = (
                    "code_search",
                    {"search_text": "private_synthetic_probe", "file_patterns": [":(glob)**/*.py"]},
                )
        elif advanced and len(names) == 1 and path in advanced_calls:
            name, arguments = advanced_calls[path]
        elif advanced and len(names) == 2 and path == evidence_path:
            page = next(
                json.loads(message["content"])
                for message in reversed(messages)
                if message.get("role") == "tool"
            )
            name, arguments = (
                "ocr_toolkit_evidence",
                {"action": "get", "id": page["records"][0]["id"]},
            )
        elif bounded_tools and path in bounded_calls and len(names) <= len(bounded_calls[path]):
            name, arguments = bounded_calls[path][len(names) - 1]
        elif "code_comment" not in names:
            rendered = [
                message.get("content", "") for message in messages if message.get("role") == "tool"
            ]
            if bounded_tools and path in bounded_calls:
                with lock:
                    bounded_responses[path] = tuple(rendered[1:])
            if DIAGRAM_TOOL_NAME in names and any(
                '"received"' in response for response in rendered
            ):
                with lock:
                    confirmed_diagram.add(path)
            if (
                path in direct_targets
                and "file_read" in names
                and any(
                    f"File: {direct_targets[path]} (Total lines:" in response
                    for response in rendered
                )
            ):
                with lock:
                    confirmed_reads.add(path)
            search_marker = "Match lines:" if mixed else "No matches found"
            if "code_search" in names and any(search_marker in response for response in rendered):
                with lock:
                    confirmed_search.add(path)
            name, arguments = (
                "code_comment",
                {
                    "comments": [
                        {
                            "path": target,
                            "existing_code": (
                                updated_anchors[target]
                                if target in changed_now
                                else comment_anchors[target]
                            ),
                            "thinking": "Synthetic private reasoning.",
                            "content": "Review the return value.",
                            "category": "maintainability",
                            "severity": "low",
                        }
                        # The native same-head retry may combine the owner and
                        # cited target into one assignment. Exercise both anchors.
                        for target in (sorted(reviewed) if same_head else [path])
                    ]
                },
            )
        else:
            name, arguments = "task_done", {}
        return {"name": name, "arguments": json.dumps(arguments)}, f"reuse-{len(names)}"

    from tests.analysis_peer import source_probe

    observations = []
    probe = source_probe(paths[0], observations, "The return value changed.")
    with compat.peer._stub_gateway(tool_script=tool_script, analysis_script=probe) as url:
        original_url_parser = provider_config._parse_https_url
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda candidate, option: (
                urlsplit(candidate) if candidate == url else original_url_parser(candidate, option)
            ),
        )
        for key, value in {
            "OCR_LLM_URL": url,
            "OCR_LLM_MODEL": "synthetic-model",
            "OCR_LLM_TOKEN": operator_token if diagnostics_only else "synthetic-token",
            "OCR_LLM_PROTOCOL": "openai",
            "OCR_REVIEW_EFFORT": "low",
            "OCR_TELEMETRY_ENABLED": "false",
        }.items():
            monkeypatch.setenv(key, value)

        def run(label, head, *, reuse=True, analysis=False, expected_exit=0):
            result, diagnostic, report = (
                tmp_path / f"{label}.{part}" for part in ("json", "stderr", "md")
            )
            seen.clear()
            switches = ["--reuse"] if reuse else []
            if label == "narrowed" and source_reads and not qualifying_candidate:
                switches.append("--analysis=advice")
            native_flags = [] if bounded_tools else ["--no-filter"]
            if analysis:
                switches += ["--analysis-max-tokens-budget", "20000"]
                if analysis_input == "flag":
                    switches.append("--analysis")
            with monkeypatch.context() as invocation:
                if diagram_on:
                    invocation.setenv("OCR_REVIEW_DIAGRAM_MODE", "local")
                if analysis and analysis_input == "env":
                    invocation.setenv("OCR_ANALYSIS", "true")
                code = cli.main(
                    [
                        "review",
                        "--local",
                        *switches,
                        "--result",
                        str(result),
                        "--stderr",
                        str(diagnostic),
                        "--report",
                        str(report),
                        "--",
                        "--from",
                        base,
                        "--to",
                        head,
                        "--concurrency",
                        "2",
                        *native_flags,
                    ]
                )
            captured = capsys.readouterr()
            assert code == expected_exit, (
                captured.err,
                diagnostic.read_text() if diagnostic.exists() else "",
                captured.out,
            )
            assert report.stat().st_mode & 0o077 == 0
            payload = json.loads(result.read_text())
            if reuse:
                assert "toolkit_incremental" in payload, captured.err
            if diagnostics_only:
                assert "Reuse baseline: 17 groups, 0 qualified." in captured.err
                assert unqualified_reasons in captured.err
                if trace_limited:
                    assert "1001 source bytes read, source bytes limit reached)." in captured.err
                assert all(
                    value not in captured.err
                    for value in (
                        operator_token,
                        "private_synthetic_probe",
                        "unregistered_review_tool",
                    )
                )
            return payload, report.read_text()

        diagram_on = diagram
        include_analysis = not (diagnostics_only or mixed or advanced)
        if include_analysis:
            (root / paths[0]).write_text("live_sentinel = True\n")
        try:
            baseline, baseline_report = run("baseline", first, analysis=include_analysis)
        finally:
            if include_analysis:
                (root / paths[0]).write_text(texts[paths[0]])
        diagram_on = False
        assert seen == Counter(dict.fromkeys(paths, 1))
        assert baseline["toolkit_incremental"]["reused_count"] == 0
        if include_analysis:
            assert (
                "A change diagram requires a full review."
                if diagram
                else "Behavior/Impact Analysis requires a full review."
            ) in baseline_report
            assert baseline["toolkit_analysis"]["status"] == "completed"
            assert "The return value changed." in baseline_report
            (observed,) = observations
            assert "return 2 +" in observed and "live_sentinel" not in observed
        baseline_path = cache_path_for(Path(environment["HOME"]), root)
        cache = read_cache(baseline_path)
        assert cache is not None and cache.review_range.head == first
        assert not (root / ".review-context" / "incremental.json").exists()
        if diagnostics_only:
            assert cache.baseline_groups is not None
            assert baseline["manifest"]["terminal_state"] == "complete"
            assert (
                cache.baseline_groups.payload()
                == baseline["toolkit_incremental"]["baseline_groups"]
            )
            assert not any(file.scope for file in cache.files.values())
            assert unqualified_reasons in baseline_report
            if trace_limited:
                assert "1001 source bytes read, source bytes limit reached)." in baseline_report
            private_state = baseline_path.read_text()
            assert all(
                value not in private_state + baseline_report
                for value in (operator_token, "private_synthetic_probe", "unregistered_review_tool")
            )
            return
        if diagram:
            assert confirmed_diagram == {diagram_owner}
            assert baseline["tool_calls"]["by_tool"][DIAGRAM_TOOL_NAME] == 1
            assert "```mermaid" in baseline_report
            assert {p for p in paths if cache.files[p].scope is None} == {diagram_owner, paths[-1]}
            assert cache.baseline_groups is not None
            assert cache.baseline_groups.payload() == {
                "total": len(baseline["groups"]),
                "qualified": len(baseline["groups"]) - 2,
                "reasons": {"diagram": 2},
            }
        if same_head:
            assert confirmed_reads == set(direct_targets)
            assert confirmed_search == {broad}
            broad_scope = cache.files[broad].scope
            assert broad_scope and {item.tool for item in broad_scope.replays} == {"code_search"}
            narrowed, markdown = run("same-head", first)
            targets = {diagram_owner, paths[-1]}
            assert seen == Counter(dict.fromkeys(targets, 1))
            assert narrowed["manifest"]["input"]["resolved_head"] == first
            assert {
                item["path"] for item in narrowed["manifest"]["coverage"]["completed"]
            } == targets
            carry = narrowed["toolkit_incremental"]
            assert carry["reused_count"] == len(paths) - 2 and carry["dropped_findings"] == 0
            assert {item["path"] for item in carry["reused"]} == set(paths) - targets
            assert not carry.get("skipped_files")
            assert {item["path"] for item in narrowed["comments"]} == targets
            assert all(
                item["source_head"] == first
                and item["source_run"] == baseline["manifest"]["run_id"]
                and len(item["findings"]) == 1
                for item in carry["reused"]
            )
            assert "Native Coverage: selected 2; completed 2; reused 0" in markdown
            assert "toolkit_analysis" not in narrowed and "```mermaid" not in markdown
            assert len(observed_backgrounds[True]) == 1
            assert observed_backgrounds[True] == observed_backgrounds[False]

            diagram_on = True
            refreshed, refreshed_report = run("refreshed", first)
            assert seen == Counter(dict.fromkeys(paths, 1))
            assert refreshed["toolkit_incremental"]["reused_count"] == 0
            assert "```mermaid" in refreshed_report
            assert refreshed["toolkit_incremental"]["not_reviewed_again"] == 0
            return
        if source_reads:
            assert confirmed_reads == set(direct_targets)
            assert confirmed_search == {broad}
            assert baseline["tool_calls"]["by_tool"]["code_search"] == 1
            scope = cache.files[broad].scope
            assert scope is not None and {item.tool for item in scope.replays} == {"code_search"}
            assert "No matches found" not in baseline_path.read_text()
            assert search_text not in baseline_report
            for source, target in direct_targets.items():
                scope = cache.files[source].scope
                assert scope is not None and scope.head_paths == (dependency_path(target),)
        if advanced:
            assert cache.baseline_groups is not None
            assert not cache.baseline_groups.reasons, (cache.baseline_groups, baseline_report)
            for path, (tool, _) in advanced_calls.items():
                scope = cache.files[path].scope
                assert scope is not None
                if tool == "file_read":
                    assert scope.head_paths == (dependency_path(paths[11]),)
                else:
                    assert {item.tool for item in scope.replays} == {tool}
                    assert len(scope.replays) == (2 if path == evidence_path else 1)
        if bounded_tools:
            assert cache.baseline_groups is not None
            assert not cache.baseline_groups.reasons, (cache.baseline_groups, baseline_report)
            assert compat.peer._StubHandler.request_stages.count("filter") == len(paths)
            assert "approve_all_comments" not in baseline["tool_calls"]["by_tool"]
            assert set(bounded_responses) == set(bounded_calls)
            for path, target in ((bounded_read, bounded_read), (changed_read, paths[1])):
                (output,) = bounded_responses[path]
                assert "IS_TRUNCATED: true\nLINE_RANGE: 4-503" in output
                assert "10 more bytes omitted" in output and "🧪" not in output
                scope = cache.files[path].scope
                assert scope is not None and scope.head_paths == (dependency_path(target),)
            for output in bounded_responses[bounded_search]:
                assert "Showing the first 100 matches across 1 matching files" in output
            for path, replays in ((bounded_search, 2), (changed_search, 1)):
                scope = cache.files[path].scope
                assert scope is not None and len(scope.replays) == replays
            bounded_responses.clear()
        old_run = baseline["manifest"]["run_id"]
        changed_now.update(paths[1:3] if diagram else paths[:2])
        corrupted_path = paths[-1]
        if drop:
            corrupted_file = cache.files[corrupted_path]
            cache.files[corrupted_path] = replace(
                corrupted_file, findings=({**corrupted_file.findings[0], "end_line": 9_999},)
            )
            write_cache(baseline_path, cache)
        edits = {path: edited_texts[path] for path in changed_now}
        if not (diagram or mixed or source_reads) and analysis_input == "env":
            # A count change in an edited group must not discard verified
            # findings and their original positions in the other groups.
            edits[paths[0]] += "\n# Additional context.\n"
        if source_reads and not mixed:
            edits[paths[0]] = edits[paths[0]].replace(
                "return 3 + 19", "return 3 + 19  # missing_synthetic_symbol"
            )
        second = _edit(root, environment, edits)
        alternate = tmp_path / "different.git"
        compat.execution._run(
            ["git", "init", "--bare", str(alternate)], cwd=tmp_path, env=environment
        )
        # The normal comparison and native preview/subprocess must all use
        # the toolkit-owned Git view, even when the caller points Git elsewhere.
        with monkeypatch.context() as override:
            override.setenv("GIT_DIR", str(alternate))
            with check_launches():
                narrowed, markdown = run("narrowed", second, expected_exit=1 if drop else 0)
        if source_reads and not qualifying_candidate:
            assert narrowed["toolkit_analysis_advice"]["mode"] == "advice"
            assert "Keeping eligible reuse" in markdown
            assert "toolkit_analysis" not in narrowed
        # Every group reported a finding. If proof fails the file must go
        # back to the model even when its own diff is unchanged.
        expected_fresh = changed_now.copy()
        if source_reads and not mixed:
            expected_fresh.update({direct_affected, broad})
        if diagram:
            expected_fresh.update({diagram_owner, paths[-1]})
        if bounded_tools:
            expected_fresh.update({changed_read, changed_search})
            assert compat.peer._StubHandler.request_stages.count("filter") == (
                len(paths) + len(narrowed["groups"])
            )
            assert set(bounded_responses) == {changed_read, changed_search}
        if (
            qualifying_candidate
            and narrowed["status"] == "complete"
            and narrowed["toolkit_incremental"]["reused_count"] == 0
            and seen == Counter(dict.fromkeys(paths, 1))
        ):
            pytest.xfail(compat.settings.UNSUPPORTED_LOCAL_HANDOFF + "local_review_incremental")
        assert seen == Counter(dict.fromkeys(expected_fresh, 1)), narrowed["toolkit_incremental"]
        assert narrowed["manifest"]["input"]["resolved_head"] == second
        assert narrowed["manifest"]["coverage"]["reused"] == []
        assert {
            item["path"] for item in narrowed["manifest"]["coverage"]["completed"]
        } == expected_fresh
        carry = narrowed["toolkit_incremental"]
        assert "toolkit_analysis" not in narrowed
        if drop:
            assert carry["status"] == "incomplete" and carry["dropped_findings"] == 1
            assert carry["unconfirmed"][0]["path"] == corrupted_path
            assert "Review incomplete" in markdown and "requires fresh review" in markdown
            updated_cache = read_cache(baseline_path)
            assert updated_cache is not None and updated_cache.files[corrupted_path].scope is None
            return
        expected_carried = set(paths) - expected_fresh
        assert not carry.get("skipped_files")
        # The synthetic peer comments on the first file in each native group.
        assert {item["path"] for item in narrowed["comments"]} == {
            group["files"][0] for group in narrowed["groups"]
        }
        assert carry["reused_count"] == len(expected_carried)
        assert carry["dropped_findings"] == 0
        assert {item["path"] for item in carry["reused"]} == expected_carried
        assert all(
            item["source_head"] == first
            and item["source_run"] == old_run
            and len(item["findings"]) == 1
            for item in carry["reused"]
        )
        assert f"files reused {len(expected_carried)}." in markdown
        assert f"Reused from `{first}`" in markdown
        assert (
            f"Native Coverage: selected {len(expected_fresh)}; completed {len(expected_fresh)}; reused 0"
            in markdown
        )
        if diagram:
            assert "```mermaid" not in markdown
            assert len(observed_backgrounds[True]) == 1
            assert observed_backgrounds[True] == observed_backgrounds[False]
            return
        if bounded_tools:
            assert {bounded_read, bounded_search} <= {item["path"] for item in carry["reused"]}
            return
        if mixed:
            assert carry["reused_count"] == 21
            groups = {cache.files[item["path"]].scope.members for item in carry["reused"]}
            fresh_groups = len(narrowed["groups"])
            assert carry["baseline_groups"] == {
                "total": fresh_groups + len(groups),
                "qualified": len(groups),
                "reasons": {"narrowed_context": fresh_groups},
            }
            # The prior narrowed run never showed the first two groups all selected files.
            # The unchanged Markdown link is also affected by the new JSON edit.
            changed_now.add(paths[6])
            third = _edit(root, environment, {paths[6]: edited_texts[paths[6]]})
            followup, _ = run("linked", third)
            # The last group reviewed both edited files but reported only
            # the first. Its clean sibling remains eligible for a plain skip.
            assert {item["path"] for item in narrowed["comments"]} == {paths[0]}
            assert seen == Counter(dict.fromkeys([paths[0], paths[6], paths[7], paths[9]], 1))
            assert [item["path"] for item in followup["toolkit_incremental"]["skipped_files"]] == [
                paths[1]
            ]
            assert followup["toolkit_incremental"]["reused_count"] == 18
            return
        if advanced:
            return

        # The project layer comes from the working directory and need not change the Git diff.
        rule = root / ".opencodereview" / "rule.json"
        rule.parent.mkdir(exist_ok=True)
        rule.write_text('{"rules":[{"path":"**/*.py","rule":"Review scalar assignments."}]}')
        changed_now.add(paths[2])
        third = _edit(root, environment, {paths[2]: edited_texts[paths[2]]})
        result, _ = run("invalidated", third)
        assert seen == Counter(dict.fromkeys(paths, 1))
        assert result["toolkit_incremental"]["reused_count"] == 0
        assert "rules" in result["toolkit_incremental"]["full_reason"]
        result, _ = run("ordinary", third, reuse=False)
        assert seen == Counter(dict.fromkeys(paths, 1))
        assert "toolkit_incremental" not in result


@pytest.mark.parametrize(
    "reason",
    ["publication", "unstable", "private", "unverified", "no_preview", "empty", "write_failure"],
)
def test_file_history_before_and_after_delivery(tmp_path, monkeypatch, capsys, reason):
    from ocr_toolkit.local_reuse_files import FileReuseHistory
    from tests.test_dlp_v2_producer import _payload

    slot = tmp_path / "slot"
    reuse = FileReuseHistory(slot, b"k", "a" * 64)
    reuse.completed = set() if reason == "empty" else {"src/example.py"}
    session = local_reuse_session.ReuseSession(
        tmp_path,
        slot,
        ReviewRange("1" * 40, "2" * 40),
        [],
        "c" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        reuse=reuse,
        rule_inputs_stable=reason != "unstable",
        native_run="" if reason == "no_preview" else "a" * 32,
    )
    native = _payload(public_fields=2)
    if reason != "publication":
        native["comments"] = []
    projected, publication, _ = review_runner._publication_projection(
        native, forbidden=(), allowed_tools=frozenset()
    )
    report = replace(
        failed_report("result-validation"),
        failure_stage=None,
        outcome=ReviewOutcome("complete", "clean", False),
        publication=None if reason == "unverified" else publication,
    )
    result, delivered = session.admit(projected, report, forbidden=())
    expected = "eligible" if reason in {"private", "write_failure"} else reason
    if reason == "no_preview":
        assert session.full is None and not session.verify_native(native)
        expected = "unverified"
    history = {"reason": expected, "eligible": int(expected == "eligible")}
    assert result[RESULT_KEY]["file_history"] == history
    assert delivered.reuse.compact_payload()["file_history"] == history
    summary = local_summary(delivered)
    assert "withheld findings" not in summary and "Private local file history" not in summary
    writes = []

    def store(self, fresh, **kwargs):
        writes.append(set(fresh))
        if reason == "write_failure":
            raise OSError("private failure text")

    monkeypatch.setattr(FileReuseHistory, "persist", store)
    assert session.save() == {
        "write_failure": "write_failed",
        "private": "files_saved",
        "empty": "files_saved",
    }.get(reason, "not_saved")
    err = capsys.readouterr().err
    assert writes == ([reuse.completed] if expected in {"eligible", "empty"} else [])
    assert ("could not retain private review state" in err) == (reason == "write_failure")
    assert ("Private local file history" in err) == (reason in {"private", "empty"})
    assert "private failure text" not in err


@pytest.mark.parametrize(
    "case",
    [
        "independent",
        "no-trace",
        "unknown",
        "broken-group",
        "no-completion",
        "invalid-index",
        "replay",
        "all",
        "stale",
    ],
)
def test_filtered_history_excludes_whole_groups_and_transitive_readers(tmp_path, case):
    from ocr_toolkit.local_reuse_dependencies import NativeDependencies
    from ocr_toolkit.local_reuse_files import FileReuseHistory

    slot = tmp_path / "slot"
    review = ReviewRange("1" * 40, "2" * 40)
    reuse = FileReuseHistory(slot, b"k", "a" * 64)
    group = DependencyScope(("a", "b"), ())
    scopes = {
        "a": group,
        "b": group,
        "c": DependencyScope(("c",), (dependency_path("b"),)),
        "d": DependencyScope(("d",), (dependency_path("c"),)),
        "e": DependencyScope(("e",), ()),
    }
    reuse.completed = set(scopes)
    session = local_reuse_session.ReuseSession(
        tmp_path,
        slot,
        review,
        [],
        "c" * 64,
        (),
        (),
        ForbiddenMatcher.compile(()),
        None,
        reuse=reuse,
        rule_inputs_stable=case != "stale",
        fresh_scopes=scopes,
        observed_dependencies=None if case == "no-trace" else NativeDependencies(review),
    )
    if case == "no-completion":
        reuse.completed.remove("a")
    if case == "broken-group":
        del scopes["b"]
    if case == "replay":
        scopes["e"] = DependencyScope(("e",), (), (ToolReplay("file_find", "{}", "0" * 64),))
    payload = {"comments": [{"path": "a"}, {"path": "unknown" if case == "unknown" else "e"}]}
    session.qualify_filtered_files(
        payload, {0, 1} if case == "all" else {9} if case == "invalid-index" else {0}
    )
    assert session.filtered_files == ({"e"} if case == "independent" else set())
    assert session.pending is None and session.pending_checkpoint is None


@pytest.mark.parametrize("global_loss", ["warning", "message", "none"])
def test_only_attributed_publication_losses_reach_history(global_loss):
    secret = "Contact synthetic@example.invalid."
    payload = {
        "status": "success",
        "comments": [{"path": "one.py", "content": "Safe."}, {"path": "two.py", "content": secret}],
    }
    if global_loss == "warning":
        payload["warnings"] = [secret]
    elif global_loss == "message":
        payload["message"] = secret
    observed = []
    projected, _, filtered = review_runner._publication_projection(
        payload, forbidden=(), allowed_tools=frozenset(), finding_losses=observed.append
    )
    assert filtered and secret not in json.dumps(projected)
    assert observed == ([{1}] if global_loss == "none" else [])


def test_narrowed_renewal_requires_both_scopes_and_exact_origin(tmp_path):
    from ocr_toolkit.local_reuse_files import FileReuseHistory

    refs = ReviewRange("1" * 40, "2" * 40)
    paths = {
        "clean",
        "read",
        "finding",
        "previous",
        "changed",
        "unknown",
        "missing",
        "new_blob",
        "unfinished",
        "restored",
        "incomplete",
    }
    scopes = {p: DependencyScope((p,), ()) for p in paths}
    files = {
        p: CachedFile("100644", "3" * 40, refs.head, _RUN, (), scopes[p])
        for p in paths - {"missing", "restored", "incomplete"}
    }
    files["unknown"] = replace(files["unknown"], scope=None)
    files["previous"] = replace(files["previous"], findings=({"path": "previous"},))
    scopes["read"] = DependencyScope(("read",), ("input",))
    cache = ReviewCache(refs, "settings", "rules", files)
    tracker = FileReuseHistory(tmp_path / "slot", b"key", "scope")
    tracker.matching = dict.fromkeys(paths, (refs.head, _RUN))
    tracker.matching["changed"] = (refs.base, _RUN)
    session = local_reuse_session.ReuseSession(
        tmp_path,
        tmp_path / "cache",
        refs,
        [],
        "settings",
        (),
        (),
        ForbiddenMatcher.compile(()),
        cache,
        reuse=tracker,
        fresh_scopes=scopes,
    )
    for path in ("new_blob", "unfinished"):
        del tracker.matching[path]
    session.restored = {"restored", "incomplete"}
    session.read_free = session.restored
    tracker.completed = {"new_blob", "restored"}
    session.current = {
        p: local_reuse_session.RepositoryObject(p, "100644", "blob", "4" * 40)
        for p in ("new_blob", "unfinished")
    }
    session._restrict_renewal({"finding"})
    assert session.fresh_scopes.keys() == {"clean", "new_blob", "restored"}
