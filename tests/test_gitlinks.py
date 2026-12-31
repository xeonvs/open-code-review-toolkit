"""Immutable Git evidence for changed submodule pointers."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import native_capabilities, preflight, review_runner
from ocr_toolkit.evidence import gitlink_projection
from ocr_toolkit.evidence.artifacts import prepare_artifact_directory, repository_artifacts
from ocr_toolkit.evidence.gitlink_projection import (
    PreviewExclusion,
    ReviewSelection,
    gitlink_selection_proof,
    make_gitlink_projection,
    qualify_gitlink_manifest,
    qualify_gitlink_preview,
    qualify_review_manifest,
    qualify_review_preview,
    review_selection_proof,
    selection_from_review_proof,
    verify_gitlink_projection,
)
from ocr_toolkit.evidence.gitlinks import changed_gitlinks, plan_gitlink_input, plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.ocr_result import (
    TOOLKIT_RESULT_KEY,
    TOOLKIT_RESULT_SCHEMA_VERSION,
    TOOLKIT_REVIEW_SELECTION_KEY,
)
from ocr_toolkit.posting.workflow import verified_review_coverage
from ocr_toolkit.pre_execution import (
    GITLINK_PROJECTION_UNQUALIFIED,
    GITLINK_STATUS_SCHEMA,
    read_pre_execution_status,
)
from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION, SUPPORTED_OCR_VERSIONS
from ocr_toolkit.review_coverage import coverage_from_selection
from ocr_toolkit.review_receipt import ReceiptReviewIdentity

OLD_OID = "1" * 40
NEW_OID = "2" * 40


def _verified_gitignore_probe_asset(
    binary: str, version: str, monkeypatch
) -> tuple[int, str] | None:
    if candidate := os.environ.get("OCR_QUALIFY_CANDIDATE"):
        # qualified_native_ocr already verifies these bytes against the candidate receipt.
        identity = json.loads(candidate)
        capabilities = native_capabilities._QUALIFIED_LOCAL_ASSETS.get(version, {})
        monkeypatch.setitem(
            native_capabilities._QUALIFIED_LOCAL_ASSETS,
            version,
            {
                **capabilities,
                "gitignore_preview_exclusions": frozenset({(identity["size"], identity["sha256"])}),
            },
        )
    return preflight.qualified_local_executable_identity(
        str(Path(binary).resolve(strict=True)), version, "gitignore_preview_exclusions"
    )


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    return completed.stdout.strip()


def _fixture(root: Path, kind: str) -> tuple[str, str]:
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "Synthetic Reviewer")
    _git(root, "config", "user.email", "reviewer@example.invalid")
    (root / "main.php").write_text("<?php\n$limit = 1;\n", encoding="utf-8")
    _git(root, "add", "main.php")
    if kind != "added":
        _git(root, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    (root / "main.php").write_text("<?php\n$limit = 2;\n", encoding="utf-8")
    _git(root, "add", "main.php")
    if kind == "deleted":
        _git(root, "update-index", "--force-remove", "schema")
    else:
        _git(root, "update-index", "--add", "--cacheinfo", f"160000,{NEW_OID},schema")
    _git(root, "commit", "-qm", "head")
    return base, _git(root, "rev-parse", "HEAD")


def _gitignore_fixture(root: Path) -> tuple[str, str]:
    base, _ = _fixture(root, "updated")
    (root / ".gitignore").write_text(
        "nested/\n!nested/\nnested/ignored.php\nlocked/\n!locked/ignored.php\n", encoding="utf-8"
    )
    for folder in ("nested", "locked"):
        (root / folder).mkdir()
    paths = ("nested/kept.php", "nested/ignored.php", "locked/ignored.php")
    for path in paths:
        (root / path).write_text("<?php\n$limit = 3;\n", encoding="utf-8")
    _git(root, "add", "-f", ".gitignore", *paths)
    _git(root, "commit", "--amend", "--no-edit", "-q")
    return base, _git(root, "rev-parse", "HEAD")


def _mixed_fixture(root: Path) -> tuple[str, str]:
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "Synthetic Reviewer")
    _git(root, "config", "user.email", "reviewer@example.invalid")
    (root / "main.py").write_text("value = 1\n", encoding="utf-8")
    (root / "old.py").write_text("old = True\n", encoding="utf-8")
    (root / "gone.py").write_text("gone = True\n", encoding="utf-8")
    _git(root, "add", "main.py", "old.py", "gone.py")
    _git(root, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    (root / "main.py").write_text("value = 2\n", encoding="utf-8")
    (root / "new.py").write_text("new = True\n", encoding="utf-8")
    _git(root, "mv", "old.py", "renamed.py")
    _git(root, "rm", "gone.py")
    _git(root, "add", "main.py", "new.py")
    _git(root, "update-index", "--add", "--cacheinfo", f"160000,{NEW_OID},schema")
    _git(root, "commit", "-qm", "head")
    return base, _git(root, "rev-parse", "HEAD")


def _gitlink_only_fixture(root: Path) -> tuple[str, str]:
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "Synthetic Reviewer")
    _git(root, "config", "user.email", "reviewer@example.invalid")
    _git(root, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    _git(root, "update-index", "--add", "--cacheinfo", f"160000,{NEW_OID},schema")
    _git(root, "commit", "-qm", "head")
    return base, _git(root, "rev-parse", "HEAD")


def _ordinary_exclusion_fixture(root: Path) -> tuple[str, str]:
    """Create an immutable range where a tracked ignored file changes."""

    _git(root, "init", "-q")
    _git(root, "config", "user.name", "Synthetic Reviewer")
    _git(root, "config", "user.email", "reviewer@example.invalid")
    (root / ".gitignore").write_text("hidden.py\n", encoding="utf-8")
    (root / "selected.py").write_text("value = 1\n", encoding="utf-8")
    (root / "hidden.py").write_text("hidden = 1\n", encoding="utf-8")
    _git(root, "add", ".gitignore", "selected.py")
    _git(root, "add", "-f", "hidden.py")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    (root / "selected.py").write_text("value = 2\n", encoding="utf-8")
    (root / "hidden.py").write_text("hidden = 2\n", encoding="utf-8")
    _git(root, "add", "selected.py", "hidden.py")
    _git(root, "commit", "-qm", "head")
    return base, _git(root, "rev-parse", "HEAD")


def _include_runner_config(root: Path) -> Path:
    directory = root.with_name(root.name + ".tmp")
    directory.mkdir()
    runner_config = directory / ".gitlab-runner.ext.conf"
    runner_config.write_text(
        '[credential "https://gitlab.example.invalid"]\n'
        "\thelper = store\n"
        '[url "https://job-token@example.invalid/"]\n'
        "\tinsteadOf = https://gitlab.example.invalid/\n",
        encoding="utf-8",
    )
    _git(root, "config", "include.path", str(runner_config))
    return runner_config


@pytest.mark.parametrize("kind", ["added", "updated", "deleted"])
def test_changed_gitlinks_use_immutable_tree_modes_with_ordinary_file(
    tmp_path: Path, kind: str
) -> None:
    base, head = _fixture(tmp_path, kind)
    changes = changed_gitlinks(GitRepositoryReader(tmp_path), base, head)
    assert len(changes) == 1
    assert changes[0].path == "schema"
    assert changes[0].kind == kind
    assert changes[0].before_oid == (None if kind == "added" else OLD_OID)
    assert changes[0].after_oid == (None if kind == "deleted" else NEW_OID)
    assert _git(tmp_path, "cat-file", "-t", f"{head}:main.php") == "blob"
    for oid in (OLD_OID, NEW_OID):
        assert (
            subprocess.run(
                ["git", "-C", str(tmp_path), "cat-file", "-e", oid],
                check=False,
                capture_output=True,
                timeout=15,
            ).returncode
            != 0
        )


def test_unchanged_gitlink_is_not_reported(tmp_path: Path) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    assert changed_gitlinks(reader, head, head) == ()
    with pytest.raises(RepositoryEvidenceError, match="immutable commit IDs"):
        changed_gitlinks(reader, "HEAD~1", head)
    assert changed_gitlinks(reader, base, head)[0].kind == "updated"


@pytest.mark.parametrize("kind", ["added", "updated", "deleted"])
def test_private_input_plan_retains_original_ordinary_delta(tmp_path: Path, kind: str) -> None:
    base, head = _fixture(tmp_path, kind)
    plan = plan_gitlink_input(GitRepositoryReader(tmp_path), base, head)
    assert plan is not None
    assert plan.base_sha == base and plan.head_sha == head
    assert plan.counts[kind] == 1
    assert plan.config_names == ()
    assert [change.path for change in plan.ordinary] == ["main.php"]
    assert plan.ordinary[0].before is not None
    assert plan.ordinary[0].after is not None


@pytest.mark.parametrize("kind", ["added", "updated", "deleted"])
def test_projection_preserves_original_ordinary_diff(tmp_path: Path, kind: str) -> None:
    base, head = _fixture(tmp_path, kind)
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    assert len(projection.original_diff) == 2
    assert [entry.path for entry in projection.ordinary_diff] == ["main.php"]
    assert [entry.path for entry in projection.gitlink_diff] == ["schema"]
    assert projection.child_environment()["GIT_CONFIG_KEY_0"] == "diff.ignoreSubmodules"
    verify_gitlink_projection(reader, projection)


def _ordinary_nested_base(root: Path) -> tuple[Path, str]:
    _ordinary_exclusion_fixture(root)
    directory = root / "source" / "nested"
    directory.mkdir(parents=True)
    (directory / "old.py").write_text("value = 1\n", encoding="utf-8")
    _git(root, "add", "source")
    _git(root, "commit", "--amend", "--no-edit", "-q")
    return directory, _git(root, "rev-parse", "HEAD")


def test_ordinary_projection_accepts_directory_replaced_by_file(tmp_path: Path) -> None:
    directory, base = _ordinary_nested_base(tmp_path)
    _git(tmp_path, "rm", "source/nested/old.py")
    directory.parent.mkdir(exist_ok=True)
    directory.write_text("replacement\n", encoding="utf-8")
    _git(tmp_path, "add", "source")
    _git(tmp_path, "commit", "-qm", "Replace directory with file")
    head = _git(tmp_path, "rev-parse", "HEAD")

    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    assert not projection.gitlink_diff
    assert [(entry.path, entry.status) for entry in projection.ordinary_diff] == [
        ("source/nested", "A"),
        ("source/nested/old.py", "D"),
    ]
    verify_gitlink_projection(reader, projection)


def test_ordinary_projection_rejects_symlinked_input_ancestor(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    directory, base = _ordinary_nested_base(repo)
    (directory / "old.py").write_text("value = 2\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "Edit nested file")
    head = _git(repo, "rev-parse", "HEAD")

    reader = GitRepositoryReader(repo)
    plan = plan_review_input(reader, base, head)
    projection = make_gitlink_projection(reader, plan)
    directory.rename(tmp_path / "saved-directory")
    empty_directory = tmp_path / "empty-directory"
    empty_directory.mkdir()
    directory.symlink_to(empty_directory, target_is_directory=True)
    with pytest.raises(RepositoryEvidenceError, match="Git input is unavailable or unsafe"):
        verify_gitlink_projection(reader, projection)
    with pytest.raises(RepositoryEvidenceError, match="Git input is unavailable or unsafe"):
        make_gitlink_projection(reader, plan)


def _ordinary_quoted_fixture(root: Path) -> tuple[str, str]:
    _ordinary_exclusion_fixture(root)
    quoted_path = 'notes/"draft" café.py'
    renamed_from = 'notes/"archive".md'
    renamed_to = "notes b/archive.md"
    (root / "notes").mkdir()
    (root / "notes b").mkdir()
    (root / quoted_path).write_text("value = 1\n", encoding="utf-8")
    (root / renamed_from).write_text("Archive\n", encoding="utf-8")
    _git(root, "add", "notes")
    _git(root, "commit", "--amend", "--no-edit", "-q")
    base = _git(root, "rev-parse", "HEAD")

    (root / quoted_path).write_text("value = 2\n", encoding="utf-8")
    _git(root, "mv", "--", renamed_from, renamed_to)
    _git(root, "commit", "-qam", "Update ordinary filenames")
    return base, _git(root, "rev-parse", "HEAD")


def test_ordinary_projection_preserves_quoted_and_mixed_patch_paths(tmp_path: Path) -> None:
    base, head = _ordinary_quoted_fixture(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    assert not projection.gitlink_diff
    assert {
        (entry.old_path, entry.new_path, entry.status) for entry in projection.ordinary_diff
    } == {
        ('notes/"archive".md', "notes b/archive.md", "R"),
        ('notes/"draft" café.py', 'notes/"draft" café.py', "M"),
    }
    assert set(projection.line_counts) == {
        ('notes/"draft" café.py', 1, 1),
        ("notes b/archive.md", 0, 0),
    }
    assert len(projection.fingerprints) == 2
    verify_gitlink_projection(reader, projection)


def _ordinary_non_utf8_fixture(root: Path) -> tuple[str, str]:
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "Synthetic Reviewer")
    _git(root, "config", "user.email", "reviewer@example.invalid")
    legacy = root / "legacy.py"
    selected = root / "selected.py"
    legacy.write_bytes(b"# coding: cp1252\nkind = 'caf\xe9'\n")
    selected.write_text("value = 1\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    legacy.write_bytes(b"# coding: cp1252\nkind = 'cr\xe8me'\n")
    selected.write_text("value = 2\n", encoding="utf-8")
    _git(root, "commit", "-qam", "head")
    return base, _git(root, "rev-parse", "HEAD")


def test_ordinary_projection_keeps_non_utf8_hunks_in_the_inventory(tmp_path: Path) -> None:
    base, head = _ordinary_non_utf8_fixture(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    assert projection.line_counts == (("legacy.py", 1, 1), ("selected.py", 1, 1))
    assert len(projection.fingerprints) == 2
    verify_gitlink_projection(reader, projection)


def _preview(path: str = "main.php", *, reason: str = "") -> bytes:
    selected = not reason
    item: dict[str, object] = {
        "path": path,
        "status": "modified",
        "insertions": 1,
        "deletions": 1,
        "will_review": selected,
    }
    if not selected:
        item["exclude_reason"] = reason
    return json.dumps(
        {
            "files": [item],
            "total_insertions": 1,
            "total_deletions": 1,
            "total_files": 1,
            "reviewable_count": int(selected),
            "excluded_count": int(not selected),
        }
    ).encode()


def test_projection_qualifies_exact_preview_and_zero_selection(tmp_path: Path) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    assert qualify_gitlink_preview(projection, _preview()) == projection.ordinary_diff
    assert qualify_gitlink_preview(projection, _preview(reason="user_exclude")) == ()
    assert qualify_gitlink_preview(projection, _preview(reason="gitignore")) == ()
    with pytest.raises(RepositoryEvidenceError, match="unchanged"):
        qualify_gitlink_preview(projection, _preview(reason="unchanged"))


def test_ordinary_projection_binds_exclusion_to_manifest(tmp_path: Path) -> None:
    """A tracked ignored path remains in the immutable partition and native manifest."""

    base, head = _ordinary_exclusion_fixture(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    plan = plan_review_input(reader, base, head)
    assert not plan.changes
    projection = make_gitlink_projection(reader, plan)
    preview = {
        "files": [
            {
                "path": "hidden.py",
                "status": "modified",
                "insertions": 1,
                "deletions": 1,
                "will_review": False,
                "exclude_reason": "default_path",
            },
            {
                "path": "selected.py",
                "status": "modified",
                "insertions": 1,
                "deletions": 1,
                "will_review": True,
            },
        ],
        "total_insertions": 2,
        "total_deletions": 2,
        "total_files": 2,
        "reviewable_count": 1,
        "excluded_count": 1,
    }
    selection = qualify_review_preview(projection, json.dumps(preview).encode())
    assert [entry.path for entry in selection.selected] == ["selected.py"]
    assert [(item.entry.path, item.reason) for item in selection.excluded] == [
        ("hidden.py", "default_path")
    ]
    fingerprints = dict(projection.fingerprints)
    selected_id = next(
        item_id
        for item_id, entry in zip(fingerprints, projection.ordinary_diff, strict=True)
        if entry.path == "selected.py"
    )
    excluded_id = next(
        item_id
        for item_id, entry in zip(fingerprints, projection.ordinary_diff, strict=True)
        if entry.path == "hidden.py"
    )
    selected_record = {
        "item_id": selected_id,
        "path": "selected.py",
        "fingerprint": fingerprints[selected_id],
    }
    payload: dict[str, object] = {
        "status": "complete",
        "comments": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "input": {
                "mode": "range",
                "requested_from": base,
                "requested_head": head,
                "resolved_base": base,
                "resolved_head": head,
                "exact_range": f"{base}..{head}",
                "source_artifact_sha256": gitlink_selection_proof(projection, selection.selected)[
                    "source_artifact_sha256"
                ],
            },
            "execution": {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"},
            "coverage": {
                "selected": [selected_record],
                "excluded": [
                    {
                        "item_id": excluded_id,
                        "path": "hidden.py",
                        "exclude_reason": "default_path",
                    }
                ],
                "completed": [selected_record],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }
    qualify_review_manifest(projection, selection, payload)
    manifest = payload["manifest"]
    assert isinstance(manifest, dict)
    manifest["coverage"]["excluded"] = []
    with pytest.raises(RepositoryEvidenceError, match="omitted excluded"):
        qualify_review_manifest(projection, selection, payload)
    asset = next(
        iter(
            native_capabilities.qualified_local_review_assets(
                RECOMMENDED_OCR_VERSION, "gitignore_preview_exclusions"
            )
        )
    )
    gitignored = ReviewSelection(
        selection.selected, (PreviewExclusion(selection.excluded[0].entry, "gitignore"),), asset
    )
    assert qualify_review_manifest(projection, gitignored, payload) is True
    unbound = ReviewSelection(gitignored.selected, gitignored.excluded, (1, "0" * 64))
    with pytest.raises(RepositoryEvidenceError, match="omitted excluded"):
        qualify_review_manifest(projection, unbound, payload)
    manifest["execution"]["ocr_version"] = "v1.14.11"
    with pytest.raises(RepositoryEvidenceError, match="unsupported binary"):
        qualify_review_manifest(projection, gitignored, payload)
    manifest["execution"]["ocr_version"] = "v99.99.99"
    with pytest.raises(RepositoryEvidenceError, match="unsupported binary"):
        qualify_review_manifest(projection, gitignored, payload)
    manifest["execution"]["ocr_version"] = f"v{RECOMMENDED_OCR_VERSION}"
    payload["status"] = manifest["terminal_state"] = "skipped"
    manifest["coverage"].update(selected=[], completed=[])
    with pytest.raises(RepositoryEvidenceError, match="omitted selected"):
        qualify_review_manifest(projection, gitignored, payload)


def test_filtered_ordinary_proof_rejects_non_string_exclusion_reason(tmp_path: Path) -> None:
    base, head = _ordinary_exclusion_fixture(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    hidden, reviewed = projection.ordinary_diff
    selection = ReviewSelection((reviewed,), (PreviewExclusion(hidden, "gitignore"),))
    proof = review_selection_proof(projection, selection)
    result = {
        "status": "completed_with_errors",
        "comments": [],
        TOOLKIT_REVIEW_SELECTION_KEY: proof,
        TOOLKIT_RESULT_KEY: {
            "publication": {
                "state": "publication-filtered",
                "original": {"selected": 1, "excluded": 1},
            },
        },
    }
    assert selection_from_review_proof(projection, result) == selection
    for reason in ([], {}, None):
        proof["excluded"][0]["exclude_reason"] = reason  # type: ignore[index]
        with pytest.raises(RepositoryEvidenceError, match="excluded identities are invalid"):
            selection_from_review_proof(projection, result)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda payload: payload["files"].append(dict(payload["files"][0])),
        lambda payload: payload["files"][0].update(path="schema"),
        lambda payload: payload["files"][0].update(status="added"),
        lambda payload: payload.update(reviewable_count=0),
        lambda payload: payload["files"][0].update(
            exclude_reason="future_reason", will_review=False
        ),
    ],
)
def test_projection_rejects_wrong_preview(tmp_path: Path, mutate: object) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    payload = json.loads(_preview())
    mutate(payload)  # type: ignore[operator]
    with pytest.raises(RepositoryEvidenceError, match="preview"):
        qualify_gitlink_preview(projection, json.dumps(payload).encode())


@pytest.mark.parametrize(
    ("damage", "message"),
    (
        (
            lambda view: view.replace(
                b'"will_review": true', b'"will_review": false, "will_review": true'
            ),
            "is not valid JSON",
        ),
        (
            lambda view: view.replace(
                b'"excluded_count": 0', b'"excluded_count": 1, "excluded_count": 0'
            ),
            "is not valid JSON",
        ),
        (
            lambda _: b"[" * 5000 + b"0" + b"]" * 5000,
            r"(?:is not valid JSON|has an unsupported schema)",
        ),
        (lambda _: b"9" * 10_000, r"(?:is not valid JSON|has an unsupported schema)"),
        (lambda _: b"\xff", "is not valid JSON"),
    ),
    ids=("duplicate-decision", "duplicate-total", "nesting", "integer", "encoding"),
)
def test_preview_rejects_duplicate_fields_and_decoder_failures(
    tmp_path: Path, damage, message
) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    raw = _preview()
    assert qualify_review_preview(projection, raw).selected
    with pytest.raises(RepositoryEvidenceError, match=f"preview {message}"):
        qualify_review_preview(projection, damage(raw))


def test_ordinary_projection_limits_combined_entries_before_preview(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, head = _ordinary_exclusion_fixture(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    plan = plan_review_input(reader, base, head)
    monkeypatch.setattr(gitlink_projection, "MAX_COVERAGE_RECORDS", 2)
    assert len(make_gitlink_projection(reader, plan).ordinary_diff) == 2
    monkeypatch.setattr(gitlink_projection, "MAX_COVERAGE_RECORDS", 1)
    with pytest.raises(RepositoryEvidenceError, match="ordinary diff exceeds the review coverage"):
        make_gitlink_projection(reader, plan)


def test_projection_detects_local_git_input_drift(tmp_path: Path) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    (tmp_path / ".gitignore").write_text("main.php\n", encoding="utf-8")
    with pytest.raises(RepositoryEvidenceError, match="drifted"):
        verify_gitlink_projection(reader, projection)


def test_projection_scrubs_inherited_git_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, head = _fixture(tmp_path, "updated")
    _git(tmp_path, "config", "diff.ignoreSubmodules", "none")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "diff.ignoreSubmodules")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "none")
    monkeypatch.setenv("GIT_WORK_TREE", "/outside")
    monkeypatch.setenv("GIT_EXTERNAL_DIFF", "/outside/diff")
    projection = make_gitlink_projection(reader, plan)
    env = projection.child_environment()
    assert env["GIT_CONFIG_COUNT"] == "2"
    assert env["GIT_CONFIG_KEY_0"] == "diff.ignoreSubmodules"
    assert env["GIT_CONFIG_VALUE_0"] == "all"
    assert env["GIT_CONFIG_KEY_1"] == "core.attributesFile"
    assert env["GIT_CONFIG_VALUE_1"] == os.devnull
    assert "GIT_WORK_TREE" not in env and "GIT_EXTERNAL_DIFF" not in env
    assert [entry.path for entry in projection.ordinary_diff] == ["main.php"]


def test_projection_ignores_user_attributes_when_home_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    review_home = tmp_path / "review-home"
    review_home.mkdir()
    posting_home = tmp_path / "posting-home"
    attributes = posting_home / ".config" / "git" / "attributes"
    attributes.parent.mkdir(parents=True)
    attributes.write_text("*.php -diff\n", encoding="utf-8")
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", str(posting_home))
    observed = subprocess.run(
        ["git", "check-attr", "diff", "--", "main.php"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
    )
    assert observed.stdout.strip() == b"main.php: diff: unset"

    monkeypatch.setenv("HOME", str(review_home))
    projection = make_gitlink_projection(reader, plan)
    monkeypatch.setenv("HOME", str(posting_home))
    rebuilt = make_gitlink_projection(reader, plan)
    assert rebuilt.fingerprints == projection.fingerprints
    assert rebuilt.line_counts == projection.line_counts
    verify_gitlink_projection(reader, projection)


def test_projection_uses_exact_slash_qualified_gitmodules_name(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Reviewer")
    _git(tmp_path, "config", "user.email", "reviewer@example.invalid")
    (tmp_path / "main.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / ".gitmodules").write_text(
        '[submodule "vendor/schema"]\npath = schema\nurl = https://example.invalid/repo\n',
        encoding="utf-8",
    )
    _git(tmp_path, "add", "main.py", ".gitmodules")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema")
    _git(tmp_path, "commit", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "main.py").write_text("value = 2\n", encoding="utf-8")
    _git(tmp_path, "add", "main.py")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{NEW_OID},schema")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None and plan.config_names == ("vendor/schema",)
    projection = make_gitlink_projection(reader, plan)
    assert projection.child_environment()["GIT_CONFIG_KEY_2"] == "submodule.vendor/schema.ignore"


def test_gitlink_only_projection_has_no_selected_work(tmp_path: Path) -> None:
    base, head = _gitlink_only_fixture(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    assert projection.ordinary_diff == ()
    assert len(projection.gitlink_diff) == 1
    empty_preview = {
        "files": [],
        "total_insertions": 0,
        "total_deletions": 0,
        "total_files": 0,
        "reviewable_count": 0,
        "excluded_count": 0,
    }
    assert qualify_gitlink_preview(projection, json.dumps(empty_preview).encode()) == ()


def test_runner_uses_one_projected_environment_and_skips_empty_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    base, head = _gitlink_only_fixture(repo)
    reader = GitRepositoryReader(repo)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    artifacts = repository_artifacts(repo)
    prepare_artifact_directory(artifacts)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    preview = {
        "files": [],
        "total_insertions": 0,
        "total_deletions": 0,
        "total_files": 0,
        "reviewable_count": 0,
        "excluded_count": 0,
    }
    calls: list[list[str]] = []

    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        calls.append(argv)
        assert kwargs["env"] == projection.child_environment()
        kwargs["stdout"].write(json.dumps(preview).encode())  # type: ignore[union-attr]
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(review_runner.subprocess, "run", fake_run)
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_args, **_kwargs: pytest.fail("model must not run for gitlink-only input"),
    )
    identity = review_runner.ReviewIdentity(
        source_sha=head,
        policy_sha="a" * 40,
        mr_author_id=None,
        context_mode="off",
        context=None,
        target_sha=base,
        target_protection="local",
    )
    args = ["--from", base, "--to", head, "--format", "json"]
    code, qualification = review_runner._run_background_qualified_review(
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        args,
        ocr_binary="/synthetic/ocr",
        session_home=home,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs(base, head),
        identity=identity,
        projection=projection,
    )
    assert code == 2 and qualification.selected_diff == ()
    assert calls == [["/synthetic/ocr", "review", *args, "--preview"]]
    assert list(home.iterdir()) == []


@pytest.mark.parametrize(
    "failure",
    [
        None,
        RepositoryEvidenceError("synthetic drift"),
        OSError("synthetic local input failure"),
        subprocess.TimeoutExpired(["git", "diff"], 30),
    ],
)
def test_runner_rechecks_projection_before_using_frozen_child_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: Exception | None
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    base, head = _fixture(repo, "updated")
    reader = GitRepositoryReader(repo)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    artifacts = repository_artifacts(repo)
    prepare_artifact_directory(artifacts)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    calls: list[tuple[str, object]] = []

    def qualify(*_args: object, **_kwargs: object) -> review_runner.BackgroundQualification:
        calls.append(("preview", _kwargs.get("projection")))
        return review_runner.BackgroundQualification(selected_diff=projection.ordinary_diff)

    def verify(*_args: object) -> None:
        calls.append(("recheck", projection))
        if failure is not None:
            raise failure

    def production(*_args: object, **kwargs: object) -> int:
        calls.append(("production", kwargs.get("child_environment")))
        return 0

    monkeypatch.setattr(review_runner, "_qualify_review_background", qualify)
    monkeypatch.setattr(review_runner, "verify_gitlink_projection", verify)
    monkeypatch.setattr(review_runner, "run_review", production)
    identity = review_runner.ReviewIdentity(
        source_sha=head,
        policy_sha="a" * 40,
        mr_author_id=None,
        context_mode="off",
        context=None,
        target_sha=base,
        target_protection="local",
    )
    monkeypatch.chdir(repo)
    args = ["--from", base, "--to", head, "--format", "json"]
    if failure is not None:
        with pytest.raises(review_runner.ReviewRunnerError, match="drifted before"):
            review_runner._run_background_qualified_review(
                tmp_path / "result.json",
                tmp_path / "stderr.log",
                args,
                ocr_binary="/synthetic/ocr",
                session_home=home,
                artifacts=artifacts,
                refs=review_runner.ReviewRefs(base, head),
                identity=identity,
                projection=projection,
            )
        assert [call[0] for call in calls] == ["preview", "recheck"]
    else:
        code, qualification = review_runner._run_background_qualified_review(
            tmp_path / "result.json",
            tmp_path / "stderr.log",
            args,
            ocr_binary="/synthetic/ocr",
            session_home=home,
            artifacts=artifacts,
            refs=review_runner.ReviewRefs(base, head),
            identity=identity,
            projection=projection,
        )
        assert code == 0 and qualification.selected_diff == projection.ordinary_diff
        assert calls == [
            ("preview", projection),
            ("recheck", projection),
            ("production", projection.child_environment()),
        ]


@pytest.mark.parametrize(
    "failure",
    [
        RepositoryEvidenceError("synthetic post-model drift"),
        OSError("synthetic local input failure"),
        subprocess.TimeoutExpired(["git", "diff"], 30),
    ],
)
def test_post_model_gitlink_drift_disposes_of_unadmitted_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: Exception,
) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    result = tmp_path / "result.json"
    result.write_text('{"status":"complete","message":"private model output"}')
    monkeypatch.chdir(tmp_path)

    def drift(*_args: object) -> None:
        raise failure

    monkeypatch.setattr(review_runner, "verify_gitlink_projection", drift)
    with pytest.raises(review_runner.ReviewRunnerError, match="drifted during"):
        review_runner._verify_projection_after_execution(result, projection)
    assert not result.exists()


def test_git_inventory_kills_stream_when_byte_budget_is_exceeded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = "import os; os.write(1, b'x' * 131072)"
    monkeypatch.setattr(gitlink_projection, "_DIFF_OUTPUT_LIMIT", 1024)
    monkeypatch.setattr(
        gitlink_projection,
        "read_only_git_prefix",
        lambda _root: [sys.executable, "-c", script],
    )
    with pytest.raises(RepositoryEvidenceError, match="exceeded its output limit"):
        gitlink_projection._git_output(tmp_path, ["ignored"], os.environ.copy())


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        ("import os; os.write(1, b'bounded-result')", b"bounded-result"),
        ("import os; os.write(2, b'diagnostic')", None),
        ("import sys; sys.exit(2)", None),
    ],
)
def test_git_inventory_requires_clean_exit_and_no_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    script: str,
    expected: bytes | None,
) -> None:
    monkeypatch.setattr(
        gitlink_projection,
        "read_only_git_prefix",
        lambda _root: [sys.executable, "-c", script],
    )
    if expected is None:
        with pytest.raises(RepositoryEvidenceError, match="diagnostics"):
            gitlink_projection._git_output(tmp_path, [], os.environ.copy())
    else:
        assert gitlink_projection._git_output(tmp_path, [], os.environ.copy()) == expected


def test_git_inventory_times_out_without_unbounded_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gitlink_projection, "_GIT_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(
        gitlink_projection,
        "read_only_git_prefix",
        lambda _root: [sys.executable, "-c", "import time; time.sleep(5)"],
    )
    with pytest.raises(RepositoryEvidenceError, match="could not complete"):
        gitlink_projection._git_output(tmp_path, [], os.environ.copy())


def test_projection_rejects_local_git_config_include(tmp_path: Path) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    _git(tmp_path, "config", "include.path", "/tmp/unused-config")
    home = tmp_path / "private"
    home.mkdir(mode=0o700)
    with pytest.raises(RepositoryEvidenceError, match="includes"):
        make_gitlink_projection(reader, plan, ordinary_config_home=home)
    assert not list(home.iterdir())


def test_ordinary_gitlab_projection_isolates_runner_include(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    base, head = _ordinary_exclusion_fixture(root)
    _git(root, "config", "core.ignoreCase", "true")
    reader = GitRepositoryReader(root, local_only=True)
    plan = plan_review_input(reader, base, head)
    original = make_gitlink_projection(reader, plan)
    runner_config = _include_runner_config(root)
    home = tmp_path / "private"
    home.mkdir(mode=0o700)
    directory = root / ".git"
    config = (directory / "config").read_bytes()
    index = (directory / "index").read_bytes()

    with pytest.raises(RepositoryEvidenceError, match="includes are unsupported"):
        make_gitlink_projection(reader, plan)
    projection = make_gitlink_projection(reader, plan, ordinary_config_home=home)

    assert projection.original_diff == original.original_diff
    assert projection.fingerprints == original.fingerprints
    assert projection.line_counts == original.line_counts
    env = projection.child_environment()
    assert env["GIT_OBJECT_DIRECTORY"] == str(directory / "objects")
    assert env["GIT_WORK_TREE"] == str(root)
    sanitized = Path(env["GIT_DIR"]) / "config"
    assert b"ignoreCase = true" in sanitized.read_bytes()
    assert b"credential" not in sanitized.read_bytes() and b"include" not in sanitized.read_bytes()
    assert b"job-token" not in sanitized.read_bytes()
    assert (directory / "config").read_bytes() == config
    assert (directory / "index").read_bytes() == index

    # Runner may remove the external include after checkout. The file is not
    # a Git input to the isolated projection.
    runner_config.unlink()
    verify_gitlink_projection(reader, projection)
    sanitized.write_text("[core]\n\tbare = false\n", encoding="utf-8")
    with pytest.raises(RepositoryEvidenceError, match="isolated Git config changed"):
        verify_gitlink_projection(reader, projection)


def test_ordinary_gitlab_projection_rejects_conditional_include(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    base, head = _ordinary_exclusion_fixture(root)
    reader = GitRepositoryReader(root, local_only=True)
    plan = plan_review_input(reader, base, head)
    home = tmp_path / "private"
    home.mkdir(mode=0o700)
    _git(root, "config", "includeIf.onbranch:*.path", "/unused/synthetic-config")
    with pytest.raises(RepositoryEvidenceError, match="includes are unsupported"):
        make_gitlink_projection(reader, plan, ordinary_config_home=home)
    assert not list(home.iterdir())


def test_projection_rejects_bom_prefixed_local_git_config_include(tmp_path: Path) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    git_dir = tmp_path / ".git"
    original = (git_dir / "config").read_bytes()
    (git_dir / "included.conf").write_text("[core]\n  abbrev = 7\n", encoding="utf-8")
    (git_dir / "config").write_bytes(b"\xef\xbb\xbf[include]\n  path = included.conf\n" + original)
    assert _git(tmp_path, "config", "--local", "--includes", "--get", "core.abbrev") == "7"
    with pytest.raises(RepositoryEvidenceError, match="includes"):
        make_gitlink_projection(reader, plan)


def test_projection_pins_and_rejects_worktree_config(tmp_path: Path) -> None:
    base, head = _fixture(tmp_path, "updated")
    _git(tmp_path, "config", "extensions.worktreeConfig", "true")
    worktree_config = tmp_path / ".git" / "config.worktree"
    worktree_config.write_text("[core]\n  abbrev = 7\n", encoding="utf-8")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    assert _git(tmp_path, "config", "--worktree", "--get", "core.abbrev") == "7"
    projection = make_gitlink_projection(reader, plan)
    worktree_config.write_text("[core]\n  abbrev = 8\n", encoding="utf-8")
    with pytest.raises(RepositoryEvidenceError, match="drifted"):
        verify_gitlink_projection(reader, projection)
    worktree_config.write_text("[include]\n  path = missing.conf\n", encoding="utf-8")
    with pytest.raises(RepositoryEvidenceError, match="includes"):
        make_gitlink_projection(reader, plan)


def test_projection_rejects_changed_symlink_with_gitlink(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Reviewer")
    _git(tmp_path, "config", "user.email", "reviewer@example.invalid")
    (tmp_path / "alias.py").symlink_to("first.py")
    _git(tmp_path, "add", "alias.py")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema")
    _git(tmp_path, "commit", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "alias.py").unlink()
    (tmp_path / "alias.py").symlink_to("second.py")
    _git(tmp_path, "add", "alias.py")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{NEW_OID},schema")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    with pytest.raises(RepositoryEvidenceError, match="non-regular"):
        make_gitlink_projection(reader, plan)


def test_projection_rejects_wrong_manifest_identity_or_reuse(tmp_path: Path) -> None:
    base, head = _fixture(tmp_path, "updated")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    item_id, fingerprint = projection.fingerprints[0]
    item = {"item_id": item_id, "path": "main.php", "fingerprint": fingerprint}
    import hashlib

    source = hashlib.sha256()
    for field in (item_id, fingerprint):
        raw = field.encode()
        source.update(len(raw).to_bytes(8, "big"))
        source.update(raw)
    payload: dict[str, object] = {
        "status": "complete",
        "comments": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "input": {
                "mode": "range",
                "requested_from": base,
                "requested_head": head,
                "resolved_base": base,
                "resolved_head": head,
                "exact_range": f"{base}..{head}",
                "source_artifact_sha256": source.hexdigest(),
            },
            "execution": {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"},
            "coverage": {
                "selected": [item],
                "excluded": [],
                "completed": [item],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }
    qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)
    manifest = payload["manifest"]
    assert isinstance(manifest, dict)
    for patch in SUPPORTED_OCR_VERSIONS:
        version = f"v{patch}"
        manifest["execution"]["ocr_version"] = version
        qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)
    for version in (None, [], RECOMMENDED_OCR_VERSION, "v1.13.11", f"v{RECOMMENDED_OCR_VERSION} "):
        manifest["execution"]["ocr_version"] = version
        with pytest.raises(RepositoryEvidenceError, match="unsupported binary"):
            qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)
    manifest["execution"]["ocr_version"] = f"v{RECOMMENDED_OCR_VERSION}"
    native_input = manifest["input"]
    assert isinstance(native_input, dict)
    native_input["resolved_head"] = base
    with pytest.raises(RepositoryEvidenceError, match="identity"):
        qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)
    native_input["resolved_head"] = head
    native_input["source_artifact_sha256"] = "0" * 64
    with pytest.raises(RepositoryEvidenceError, match="source artifact"):
        qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)
    native_input["source_artifact_sha256"] = source.hexdigest()
    coverage = manifest["coverage"]
    assert isinstance(coverage, dict)
    bad_item = dict(item, fingerprint="0" * 64)
    coverage["completed"] = [bad_item]
    with pytest.raises(RepositoryEvidenceError, match="disagrees with Git"):
        qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)
    coverage["completed"] = [item]
    coverage["reused"] = [item]
    with pytest.raises(RepositoryEvidenceError, match="invalid contract"):
        qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)
    coverage["reused"] = []
    payload["comments"] = [{"path": []}]
    with pytest.raises(RepositoryEvidenceError, match="outside selected"):
        qualify_gitlink_manifest(projection, projection.ordinary_diff, payload)


def _move_fixture(tmp_path: Path) -> tuple[str, str]:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Reviewer")
    _git(tmp_path, "config", "user.email", "reviewer@example.invalid")
    (tmp_path / "main.php").write_text("<?php\n$limit = 1;\n", encoding="utf-8")
    (tmp_path / ".gitmodules").write_text(
        '[submodule "example"]\npath = schema-old\nurl = https://example.invalid/repo\nignore = none\n',
        encoding="utf-8",
    )
    _git(tmp_path, "add", "main.php", ".gitmodules")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema-old")
    _git(tmp_path, "commit", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "main.php").write_text("<?php\n$limit = 2;\n", encoding="utf-8")
    (tmp_path / ".gitmodules").write_text(
        '[submodule "example"]\npath = schema-new\nurl = https://example.invalid/repo\nignore = none\n',
        encoding="utf-8",
    )
    _git(tmp_path, "add", "main.php", ".gitmodules")
    _git(tmp_path, "update-index", "--force-remove", "schema-old")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema-new")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    return base, head


def test_unique_gitlink_move_keeps_changed_gitmodules_reviewable(tmp_path: Path) -> None:
    base, head = _move_fixture(tmp_path)

    plan = plan_gitlink_input(GitRepositoryReader(tmp_path), base, head)
    assert plan is not None
    assert plan.moves == (("schema-old", "schema-new"),)
    assert plan.counts == {"added": 0, "updated": 0, "deleted": 0, "moved": 1}
    assert plan.config_names == ("example",)
    assert [change.path for change in plan.ordinary] == [".gitmodules", "main.php"]


@pytest.mark.parametrize("to_gitlink", [True, False])
def test_same_path_type_transition_is_not_a_pure_pointer(tmp_path: Path, to_gitlink: bool) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Reviewer")
    _git(tmp_path, "config", "user.email", "reviewer@example.invalid")
    if to_gitlink:
        (tmp_path / "schema").write_text("ordinary\n", encoding="utf-8")
        _git(tmp_path, "add", "schema")
    else:
        _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema")
    _git(tmp_path, "commit", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    if to_gitlink:
        _git(tmp_path, "update-index", "--cacheinfo", f"160000,{NEW_OID},schema")
    else:
        (tmp_path / "schema").write_text("ordinary\n", encoding="utf-8")
        _git(tmp_path, "add", "schema")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")

    change = changed_gitlinks(GitRepositoryReader(tmp_path), base, head)[0]
    assert change.kind == "transition"
    assert change.before_entry is not None and change.after_entry is not None
    assert {change.before_entry.mode, change.after_entry.mode} == {"100644", "160000"}
    with pytest.raises(RepositoryEvidenceError, match="type transition"):
        plan_gitlink_input(GitRepositoryReader(tmp_path), base, head)


def test_directory_to_gitlink_transition_is_rejected(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Reviewer")
    _git(tmp_path, "config", "user.email", "reviewer@example.invalid")
    (tmp_path / "schema").mkdir()
    (tmp_path / "schema" / "part.py").write_text("value = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "schema/part.py")
    _git(tmp_path, "commit", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "rm", "-q", "--cached", "schema/part.py")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{NEW_OID},schema")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    with pytest.raises(RepositoryEvidenceError, match="directory transition"):
        plan_gitlink_input(GitRepositoryReader(tmp_path), base, head)


def test_gitlink_to_directory_transition_is_rejected(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Reviewer")
    _git(tmp_path, "config", "user.email", "reviewer@example.invalid")
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},schema")
    _git(tmp_path, "commit", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    _git(tmp_path, "update-index", "--force-remove", "schema")
    (tmp_path / "schema").mkdir()
    (tmp_path / "schema" / "part.py").write_text("value = 2\n", encoding="utf-8")
    _git(tmp_path, "add", "schema/part.py")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    with pytest.raises(RepositoryEvidenceError, match="directory transition"):
        plan_gitlink_input(GitRepositoryReader(tmp_path), base, head)


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (
            '[submodule "one"]\npath = schema\n[submodule "two"]\npath = schema\n',
            "path is ambiguous",
        ),
        ("[include]\npath = ../ignored.conf\n", "includes are unsupported"),
        ('[submodule "one"]\npath = ../outside\n', "normalized and relative"),
    ],
)
def test_untrusted_gitmodules_cannot_authorize_projection(
    tmp_path: Path, content: str, error: str
) -> None:
    base, _head = _fixture(tmp_path, "updated")
    (tmp_path / ".gitmodules").write_text(content, encoding="utf-8")
    _git(tmp_path, "add", ".gitmodules")
    _git(tmp_path, "commit", "-qm", "untrusted mapping")
    head = _git(tmp_path, "rev-parse", "HEAD")
    with pytest.raises(RepositoryEvidenceError, match=error):
        plan_gitlink_input(GitRepositoryReader(tmp_path), base, head)


def test_ambiguous_gitlink_move_pairing_is_rejected(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic Reviewer")
    _git(tmp_path, "config", "user.email", "reviewer@example.invalid")
    for path in ("old-a", "old-b"):
        _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},{path}")
    _git(tmp_path, "commit", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    for path in ("old-a", "old-b"):
        _git(tmp_path, "update-index", "--force-remove", path)
    for path in ("new-a", "new-b"):
        _git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{OLD_OID},{path}")
    _git(tmp_path, "commit", "-qm", "head")
    head = _git(tmp_path, "rev-parse", "HEAD")
    with pytest.raises(RepositoryEvidenceError, match="ambiguous"):
        plan_gitlink_input(GitRepositoryReader(tmp_path), base, head)


@pytest.mark.parametrize("kind", ["added", "updated", "deleted"])
def test_changed_gitlink_closes_preview_before_model(
    tmp_path: Path, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    base, head = _fixture(repo, kind)
    artifacts = repository_artifacts(repo)
    prepare_artifact_directory(artifacts)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    calls: list[str] = []
    monkeypatch.setattr(
        review_runner,
        "_qualify_review_background",
        lambda *_args, **_kwargs: calls.append("preview"),
    )
    monkeypatch.setattr(
        review_runner,
        "run_review",
        lambda *_args, **_kwargs: calls.append("model"),
    )
    identity = review_runner.ReviewIdentity(head, base, None, "off", None, base, "local")
    code, _qualification = review_runner._run_background_qualified_review(
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        [],
        ocr_binary="/private/ocr",
        session_home=home,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs(base, head),
        identity=identity,
        gitlink_detected=bool(changed_gitlinks(GitRepositoryReader(repo), base, head)),
    )
    assert code == 2 and calls == []
    assert not artifacts.pre_execution_status.exists()


def test_unqualified_gitlink_writes_versioned_no_model_status(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    base, head = _fixture(repo, "updated")
    artifacts = repository_artifacts(repo)
    prepare_artifact_directory(artifacts)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    identity = review_runner.ReviewIdentity(
        source_sha=head,
        policy_sha=base,
        mr_author_id=41,
        context_mode="off",
        context=None,
        target_sha=base,
        target_protection="protected",
        project_id="1",
        merge_request_iid="2",
        diff_base_sha=base,
        diff_start_sha=base,
        diff_head_sha=head,
        diff_version_id=7,
        target_branch="main",
        policy_project_id="1",
        policy_branch="main",
        policy_protection="protected",
        protection_mode="auto",
    )
    code, _qualification = review_runner._run_background_qualified_review(
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        [],
        ocr_binary="/private/ocr",
        session_home=home,
        artifacts=artifacts,
        refs=review_runner.ReviewRefs(base, head),
        identity=identity,
        gitlink_detected=True,
    )
    assert code == 2
    status = read_pre_execution_status(
        artifacts.pre_execution_status,
        expected_diff_base_sha=base,
        expected_source_sha=head,
    )
    assert status.schema_version == GITLINK_STATUS_SCHEMA
    assert status.reason == GITLINK_PROJECTION_UNQUALIFIED
    assert status.repository_coverage is None


@pytest.mark.parametrize("kind", ["added", "updated", "deleted"])
def test_installed_ocr_gitlink_preview_qualification(
    tmp_path: Path, kind: str, monkeypatch: pytest.MonkeyPatch, qualified_native_ocr
) -> None:
    """Opt-in real-binary probe; CI may not have a verified installed OCR."""

    binary, _version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    repo = tmp_path / "repo"
    repo.mkdir()
    base, head = _fixture(repo, kind)
    private_home = tmp_path / "ocr-home"
    private_home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(private_home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    completed = subprocess.run(
        [
            binary,
            "review",
            "--from",
            base,
            "--to",
            head,
            "--format",
            "json",
            "--audience",
            "agent",
            "--preview",
        ],
        cwd=repo,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert completed.returncode == 0
    assert len(completed.stdout) <= 2_000_000
    assert len(completed.stderr) <= 100_000
    payload = json.loads(completed.stdout)
    assert isinstance(payload, dict)
    records = payload.get("files")
    assert isinstance(records, list)
    assert sum(isinstance(item, dict) and item.get("path") == "main.php" for item in records) == 1
    assert sum(isinstance(item, dict) and item.get("path") == "schema" for item in records) == 1
    ordinary = next(item for item in records if item["path"] == "main.php")
    gitlink = next(item for item in records if item["path"] == "schema")
    assert ordinary["will_review"] is True
    assert gitlink["will_review"] is (kind != "deleted")
    if kind == "deleted":
        assert gitlink["exclude_reason"] == "deleted"
        assert completed.stderr == b""
    elif completed.stderr:
        # Older previews loaded file contents and warned on the submodule.
        # A patch-only preview has no reason to read the gitlink as a blob.
        assert completed.stderr.startswith(b"[ocr] WARNING: cannot read file schema at ref ")
        assert completed.stderr.endswith(b": exit status 128\n")
    assert changed_gitlinks(GitRepositoryReader(repo), base, head)[0].kind == kind


@pytest.mark.parametrize(
    "kind",
    [
        "added",
        "updated",
        "deleted",
        "mixed",
        "excluded-rename",
        "move",
        "ordinary",
        "ordinary-runner",
        "ordinary-quoted",
        "ordinary-non-utf8",
    ],
)
def test_installed_ocr_projected_review_matches_native_manifest(
    tmp_path: Path, kind: str, monkeypatch: pytest.MonkeyPatch, qualified_native_ocr
) -> None:
    """Opt-in production proof against the official binary and local fake provider."""

    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from ocr_qualification.peer import _stub_gateway

    repo = tmp_path / "repo"
    repo.mkdir()
    fixtures = {
        "mixed": _mixed_fixture,
        "excluded-rename": _mixed_fixture,
        "move": _move_fixture,
        "ordinary": _ordinary_exclusion_fixture,
        "ordinary-runner": _ordinary_exclusion_fixture,
        "ordinary-quoted": _ordinary_quoted_fixture,
        "ordinary-non-utf8": _ordinary_non_utf8_fixture,
    }
    base, head = fixtures[kind](repo) if kind in fixtures else _fixture(repo, kind)
    home = tmp_path / "ocr-home"
    home.mkdir(mode=0o700)
    if kind == "ordinary-runner":
        # A tracked, ignored log still contributes to the immutable range patch.
        (repo / "hidden.py").write_bytes((b"x" * 511 + b"\n") * 23_000)
        _git(repo, "commit", "-qam", "include large ignored input")
        head = _git(repo, "rev-parse", "HEAD")
        _include_runner_config(repo)
    reader = GitRepositoryReader(repo)
    plan = plan_review_input(reader, base, head)
    projection = make_gitlink_projection(
        reader, plan, ordinary_config_home=home if kind == "ordinary-runner" else None
    )
    env = projection.child_environment()
    env["HOME"] = str(home)
    args = [
        binary,
        "review",
        "--from",
        base,
        "--to",
        head,
        "--format",
        "json",
        "--audience",
        "agent",
        "--concurrency",
        "1",
    ]
    if kind == "excluded-rename":
        args.extend(["--exclude", "renamed.py"])
    elif kind == "ordinary-non-utf8":
        args.extend(["--exclude", "legacy.py"])
    preview = subprocess.run(
        [*args, "--preview"],
        cwd=repo,
        env=env,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert preview.returncode == 0 and preview.stderr == b""
    has_gitignore = kind in {"ordinary", "ordinary-runner"}
    if has_gitignore and version == "1.14.5":
        # This qualified binary omits tracked gitignored files from preview.
        assert {entry.path for entry in projection.ordinary_diff} == {"hidden.py", "selected.py"}
        assert [item["path"] for item in json.loads(preview.stdout)["files"]] == ["selected.py"]
        with pytest.raises(RepositoryEvidenceError, match="omitted or added diff records"):
            qualify_review_preview(projection, preview.stdout)
        return
    selection = qualify_review_preview(projection, preview.stdout)
    if has_gitignore:
        asset = _verified_gitignore_probe_asset(binary, version, monkeypatch)
        selection = ReviewSelection(selection.selected, selection.excluded, asset)
    selected = selection.selected
    assert selected
    assert all(entry.status != "D" for entry in selected)
    if kind in {"added", "updated", "deleted"}:
        assert selected == projection.ordinary_diff
    elif has_gitignore:
        assert [entry.path for entry in selected] == ["selected.py"]
        assert [(item.entry.path, item.reason) for item in selection.excluded] == [
            ("hidden.py", "gitignore")
        ]
    elif kind == "ordinary-non-utf8":
        assert [entry.path for entry in selected] == ["selected.py"]
        assert [(item.entry.path, item.reason) for item in selection.excluded] == [
            ("legacy.py", "user_exclude")
        ]

    def finish_review(_request):
        return {"name": "task_done", "arguments": "{}"}, "call-done"

    # The default stub extracts an XML-attribute path to generate a finding.
    # A clean response here tests native coverage without that fixture parser.
    with _stub_gateway(tool_script=finish_review if kind == "ordinary-quoted" else None) as gateway:
        env.update(
            {
                "OCR_LLM_URL": gateway,
                "OCR_LLM_TOKEN": "synthetic-token",
                "OCR_LLM_MODEL": "synthetic-model",
                "OCR_LLM_PROTOCOL": "openai",
                "OCR_TELEMETRY_ENABLED": "false",
            }
        )
        production = subprocess.run(
            args,
            cwd=repo,
            env=env,
            capture_output=True,
            check=False,
            timeout=90,
        )
    assert production.returncode == 0 and production.stderr == b""
    payload = json.loads(production.stdout)
    uses_proof = qualify_review_manifest(
        projection, selection, payload, require_fresh_complete=not has_gitignore
    )
    if kind == "ordinary-runner":
        assert uses_proof
        expected = coverage_from_selection(projection, selection)
        payload[TOOLKIT_RESULT_KEY] = {
            "review_coverage": expected.payload(),
            "publication": {"state": "passed"},
        }
        payload[TOOLKIT_REVIEW_SELECTION_KEY] = review_selection_proof(projection, selection)
        identity = ReceiptReviewIdentity(
            source_sha=head,
            target_sha=base,
            target_protection="protected",
            mr_author_id=42,
            schema_version=TOOLKIT_RESULT_SCHEMA_VERSION,
            policy_sha=base,
            diff_base_sha=base,
        )
        monkeypatch.chdir(repo)
        assert verified_review_coverage(payload, identity) == expected
        del payload[TOOLKIT_REVIEW_SELECTION_KEY]
        with pytest.raises(RepositoryEvidenceError, match="omitted"):
            verified_review_coverage(payload, identity)
    if kind == "excluded-rename":
        (renamed,) = (
            record
            for record in payload["manifest"]["coverage"]["excluded"]
            if record["path"] == "renamed.py"
        )
        assert renamed["old_path"] == "old.py"
        renamed["old_path"] = "wrong.py"
        with pytest.raises(RepositoryEvidenceError, match="excluded item disagrees"):
            qualify_review_manifest(projection, selection, payload, require_fresh_complete=True)
    verify_gitlink_projection(reader, projection)


@pytest.mark.parametrize("kind", ["updated", "only", "analysis", "analysis-basic"])
def test_installed_ocr_toolkit_local_gitlink_route(
    tmp_path: Path,
    kind: str,
    monkeypatch: pytest.MonkeyPatch,
    qualified_native_ocr,
    record_property,
    capsys,
) -> None:
    """Exercise the toolkit and real OCR together without a paid model or forge."""

    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import http.server
    import threading

    from ocr_qualification.peer import _StubHandler

    from ocr_toolkit import cli, provider_config
    from tests.analysis_peer import source_probe

    class EvidenceStub(_StubHandler):
        request_count = 0
        request_stages: list[str] = []
        issued_evidence = False

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            request = json.loads(raw)
            tools = request.get("tools", [])
            names = {
                function["name"]
                for tool in tools
                if isinstance(tool, dict)
                if isinstance((function := tool.get("function")), dict)
                if isinstance(function.get("name"), str)
            }
            if "ocr_toolkit_evidence" not in names or "approve_all_comments" in names:
                self.rfile = BytesIO(raw)
                super().do_POST()
                return
            cls = type(self)
            cls.request_count += 1
            if not cls.issued_evidence:
                cls.issued_evidence = True
                cls.request_stages.append("evidence")
                function = {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}
                call_id = "call-evidence"
            else:
                cls.request_stages.append("done")
                function = {"name": "task_done", "arguments": "{}"}
                call_id = "call-done"
            payload = json.dumps(
                {
                    "id": "toolkit-gitlink-proof",
                    "object": "chat.completion",
                    "model": "synthetic-model",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": call_id,
                                        "type": "function",
                                        "function": function,
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            self.wfile.flush()
            self.close_connection = True

    repo = tmp_path / "repo"
    repo.mkdir()
    observations = []
    analysis = kind in {"analysis", "analysis-basic"}
    if analysis:
        if not native_capabilities.supports_native_capability(version, "analysis"):
            pytest.skip("This binary has no qualified Analysis handoff")
        EvidenceStub.analysis_script = source_probe(
            "main.php", observations, "The limit increased."
        )
    reports_gitignore = kind in {"updated", "analysis"} and tuple(map(int, version.split("."))) >= (
        1,
        14,
        6,
    )
    if reports_gitignore:
        omission_asset = _verified_gitignore_probe_asset(binary, version, monkeypatch)
        base, head = _gitignore_fixture(repo)
        (repo / "nested/ignored.php").write_bytes((b"x" * 511 + b"\n") * 23_000)
        _git(repo, "commit", "-qam", "exercise local review with large excluded patch")
        head = _git(repo, "rev-parse", "HEAD")
    elif kind == "only":
        base, head = _gitlink_only_fixture(repo)
    else:
        base, head = _fixture(repo, "updated" if analysis else kind)
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ocr").symlink_to(binary)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("OCR_LLM_TOKEN", "synthetic-token")
    monkeypatch.setenv("OCR_LLM_MODEL", "synthetic-model")
    monkeypatch.setenv("OCR_LLM_PROTOCOL", "openai")
    monkeypatch.setenv("OCR_TELEMETRY_ENABLED", "false")
    monkeypatch.setenv("OCR_REVIEW_CONTEXT_MODE", "off")
    monkeypatch.setenv("OCR_REVIEW_PROGRESS", "false")
    # The product continues to require HTTPS. This disposable in-process fixture
    # admits only its own loopback server so OCR can use an HTTP fake provider.
    original_url_parser = provider_config._parse_https_url

    def local_url_parser(value: str, name: str):  # type: ignore[no-untyped-def]
        if value == local_url:
            return urlsplit(value)
        return original_url_parser(value, name)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), EvidenceStub)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    local_url = f"http://127.0.0.1:{server.server_port}/v1"
    monkeypatch.setenv("OCR_LLM_URL", local_url)
    monkeypatch.setattr(provider_config, "_parse_https_url", local_url_parser)
    monkeypatch.chdir(repo)
    result = tmp_path / "review.json"
    stderr = tmp_path / "review.stderr"
    report = tmp_path / "review.md"
    try:
        code = cli.main(
            [
                "review",
                "--local",
                "--result",
                str(result),
                "--stderr",
                str(stderr),
                "--report",
                str(report),
                *(["--analysis"] if analysis else []),
                "--",
                "--from",
                base,
                "--to",
                head,
                "--concurrency",
                "1",
            ]
        )
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
    if kind == "only":
        assert code == 2
        assert EvidenceStub.request_count == 0
        assert "no ordinary files" in report.read_text(encoding="utf-8").lower()
    elif (
        reports_gitignore
        and omission_asset is None
        and native_capabilities.supports_native_capability(version, "gitignore_preview_exclusions")
    ):
        # A version can be supported while this platform has no proof for
        # omitted Git-ignore rows. Never admit a successful partial partition.
        assert not os.environ.get("OCR_QUALIFY_CANDIDATE")
        assert code == 2 and EvidenceStub.issued_evidence
        assert (
            "manifest did not prove the immutable selected/excluded partition"
            in capsys.readouterr().err
        )
        assert "result-validation" in report.read_text(encoding="utf-8")
        assert "The limit increased." not in report.read_text(encoding="utf-8")
    else:
        assert code == 0, stderr.read_text(encoding="utf-8")[:2000]
        assert EvidenceStub.issued_evidence
        assert "evidence" in EvidenceStub.request_stages
        markdown = report.read_text(encoding="utf-8")
        assert "partial" in markdown.lower()
        payload = json.loads(result.read_text(encoding="utf-8"))
        assert payload["status"] == "complete"
        if analysis:
            (observed,) = observations
            assert "$limit = 2" in observed
            assert payload["toolkit_analysis"]["status"] == "completed"
            assert "The limit increased." in markdown
        if reports_gitignore:
            coverage = payload["manifest"]["coverage"]
            assert {item["path"] for item in coverage["completed"]} == {
                ".gitignore",
                "main.php",
                "nested/kept.php",
            }
            ignored = {"nested/ignored.php", "locked/ignored.php"}
            native_excluded = {
                item["path"]
                for item in coverage["excluded"]
                if item["exclude_reason"] == "gitignore"
            }
            assert native_excluded <= ignored
            record_property(
                "gitignore_preview_exclusions",
                "omitted" if ignored - native_excluded else "present",
            )
            assert "3 of 5 ordinary diff record(s) completed" in markdown
        elif kind == "updated":
            record_property("gitignore_preview_exclusions", "not-exercised")


@pytest.mark.parametrize("patch_bytes", [7_999_999, 8_000_000, 8_000_001])
def test_streamed_patch_matches_native_bytes_across_previous_limit(tmp_path, patch_bytes):
    import hashlib

    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Synthetic")
    _git(tmp_path, "config", "user.email", "synthetic@example.invalid")
    _git(tmp_path, "commit", "--allow-empty", "-qm", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    relative = "example.py"
    source = tmp_path / relative
    source.write_bytes(b"first\r\nlast")
    _git(tmp_path, "add", relative)
    args = ["git", "-C", str(tmp_path), "diff", "--cached", "--abbrev=7", base]
    reference = subprocess.check_output(args)
    source.write_bytes(b"first\r\n" + b"x" * (patch_bytes - len(reference)) + b"last")
    _git(tmp_path, "add", relative)
    raw = subprocess.check_output(args)
    assert len(raw) == patch_bytes
    section = b"\n".join(
        line.removesuffix(b"\r") for line in raw.split(b"\n") if not line.startswith(b"index ")
    ).rstrip(b"\r\n")
    expected = hashlib.sha256(b"range\0example.py\0example.py\0" + section).hexdigest()
    _git(tmp_path, "commit", "-qm", "head")
    reader = GitRepositoryReader(tmp_path)
    plan = plan_review_input(reader, base, _git(tmp_path, "rev-parse", "HEAD"))
    projection = make_gitlink_projection(reader, plan)
    assert [digest for _, digest in projection.fingerprints] == [expected]
    assert projection.line_counts == ((relative, 2, 0),)


def test_binary_preview_requires_a_git_marker_and_closed_exclusion(tmp_path: Path) -> None:
    _, base = _ordinary_exclusion_fixture(tmp_path)
    (tmp_path / "asset").write_bytes(b"binary\0payload")
    (tmp_path / "empty").touch()
    (tmp_path / "selected.py").chmod(0o755)
    (tmp_path / "marker.py").write_text("Binary files a/marker.py and b/marker.py differ\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "binary and zero-count controls")
    reader = GitRepositoryReader(tmp_path)
    projection = make_gitlink_projection(
        reader, plan_review_input(reader, base, _git(tmp_path, "rev-parse", "HEAD"))
    )
    assert projection.binary_paths == {"asset"}
    counts = {path: (added, removed) for path, added, removed in projection.line_counts}
    files = [
        {
            "path": entry.path,
            "status": entry.preview_status,
            "insertions": counts[entry.path][0],
            "deletions": counts[entry.path][1],
            "will_review": True,
        }
        for entry in projection.ordinary_diff
    ]
    preview = {
        "files": files,
        "total_insertions": 1,
        "total_deletions": 0,
        "total_files": 4,
        "reviewable_count": 3,
        "excluded_count": 1,
    }
    asset = next(item for item in files if item["path"] == "asset")
    asset.update(status="binary", will_review=False, exclude_reason="binary")
    for reason in ("binary", "gitignore", "provider_directory"):
        asset["exclude_reason"] = reason
        selection = qualify_review_preview(projection, json.dumps(preview).encode())
        assert selection.excluded[0].reason == reason
    for changes in (
        {"will_review": True},
        {"insertions": 1},
        {"deletions": False},
        {"status": "added"},
        {"exclude_reason": "user_exclude"},
    ):
        with pytest.raises(RepositoryEvidenceError):
            qualify_review_preview(
                projection,
                json.dumps(
                    {
                        **preview,
                        "files": [{**item, **changes} if item is asset else item for item in files],
                    }
                ).encode(),
            )
    for item in files:
        if item is not asset:
            with pytest.raises(RepositoryEvidenceError, match="Git status"):
                qualify_review_preview(
                    projection,
                    json.dumps(
                        {
                            **preview,
                            "files": [
                                {**other, "status": "binary"} if other is item else other
                                for other in files
                            ],
                        }
                    ).encode(),
                )


@pytest.mark.parametrize("mixed", [False, True])
def test_native_binary_manifest_and_provider_calls(
    tmp_path, monkeypatch, qualified_native_ocr, mixed
):
    binary, _ = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from ocr_qualification import peer

    repo = tmp_path / "repo"
    repo.mkdir()
    _, base = _ordinary_exclusion_fixture(repo)
    (repo / "asset").write_bytes(b"binary-sentinel\0tail")
    if mixed:
        (repo / "selected.py").write_text("value = 42\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "binary selection")
    head = _git(repo, "rev-parse", "HEAD")
    reader = GitRepositoryReader(repo)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    env = projection.child_environment()
    env["HOME"] = str(tmp_path)
    args = [
        binary,
        "review",
        "--from",
        base,
        "--to",
        head,
        "--format",
        "json",
        "--audience",
        "agent",
    ]
    raw = subprocess.run(
        [*args, "--preview"], cwd=repo, env=env, capture_output=True, check=True, timeout=30
    )
    selection = qualify_review_preview(projection, raw.stdout)
    assert [(row.entry.path, row.reason) for row in selection.excluded] == [("asset", "binary")]
    requests = []

    def reply(request):
        requests.append(json.dumps(request))
        return {"name": "task_done", "arguments": "{}"}, "done"

    with peer._stub_gateway(tool_script=reply) as gateway:
        env.update(
            OCR_LLM_URL=gateway,
            OCR_LLM_MODEL="synthetic",
            OCR_LLM_TOKEN="synthetic",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        run = subprocess.run(args, cwd=repo, env=env, capture_output=True, check=True, timeout=60)
        assert (peer._StubHandler.request_count > 0) == mixed
    result = json.loads(run.stdout)
    assert result["status"] == ("complete" if mixed else "skipped")
    assert not qualify_review_manifest(projection, selection, result)
    assert "binary-sentinel" not in str(requests)
    if mixed:
        assert "value = 42" in str(requests)
