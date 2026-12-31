"""Integration tests for immutable ref-aware repository evidence reads."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from ocr_toolkit.common.git import isolated_git_environment, read_only_git_prefix
from ocr_toolkit.evidence import (
    EvidenceRecord,
    EvidenceStore,
    EvidenceStoreError,
    EvidenceStoreLimits,
    RefRole,
    TrustClass,
)
from ocr_toolkit.evidence import repository as evidence_repository
from ocr_toolkit.evidence.artifacts import (
    ReviewRunBusy,
    locked_review_run,
    prepare_artifact_directory,
    repository_artifacts,
    write_private_text,
)
from ocr_toolkit.evidence.collect import collect_repository_evidence
from ocr_toolkit.evidence.project import (
    DEFAULT_BOOTSTRAP_MAX_CHARS,
    MANDATORY_EVIDENCE_INSTRUCTION,
    render_bootstrap,
    render_json,
)
from ocr_toolkit.evidence.repository import (
    GitRepositoryReader,
    RepositoryEvidenceBudgetError,
    RepositoryEvidenceError,
    RepositoryObject,
    build_file_snapshot,
    file_deltas,
    normalize_repo_path,
)
from tests.support import patched_attr


def git(root: Path, *args: str) -> str:
    """Run one deterministic Git command in a synthetic repository."""

    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(
        {
            "GIT_AUTHOR_NAME": "Synthetic Author",
            "GIT_AUTHOR_EMAIL": "author@example.invalid",
            "GIT_COMMITTER_NAME": "Synthetic Committer",
            "GIT_COMMITTER_EMAIL": "committer@example.invalid",
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "commit.gpgsign",
            "GIT_CONFIG_VALUE_0": "false",
            "GIT_CONFIG_KEY_1": "core.hooksPath",
            "GIT_CONFIG_VALUE_1": str(root / "disabled-hooks"),
        }
    )
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        check=True,
        env=environment,
        text=True,
    )
    return result.stdout.strip()


def synthetic_repository(tmp_path: Path) -> tuple[Path, str, str]:
    """Build two commits containing add, delete, rename, and symlink cases."""

    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    (root / "removed.txt").write_text("removed\n", encoding="utf-8")
    (root / "renamed.txt").write_text("renamed\n", encoding="utf-8")
    (root / "changed.txt").write_text("before\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")

    (root / "removed.txt").unlink()
    (root / "changed.txt").write_text("after\n", encoding="utf-8")
    git(root, "mv", "renamed.txt", "moved.txt")
    (root / "added.txt").write_text("added\n", encoding="utf-8")
    (root / "outside-link").symlink_to("/etc/passwd")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "head")
    head = git(root, "rev-parse", "HEAD")
    return root, base, head


def test_reader_preserves_utf8_paths_and_rejects_control_paths(tmp_path: Path) -> None:
    """Parse UTF-8 records atomically and reject control-bearing paths explicitly."""

    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    old_path = "old\tname.txt"
    renamed_path = "renamed\nname.txt"
    added_path = "café.txt"
    (root / old_path).write_text("before\n", encoding="utf-8")
    git(root, "add", "--", old_path)
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")

    git(root, "mv", "--", old_path, renamed_path)
    (root / added_path).write_text("added\n", encoding="utf-8")
    git(root, "add", "--", added_path)
    git(root, "commit", "-qm", "head")
    head = git(root, "rev-parse", "HEAD")

    reader = GitRepositoryReader(root)
    with pytest.raises(RepositoryEvidenceError, match="control syntax"):
        reader.changed_paths(base, head)
    with pytest.raises(RepositoryEvidenceError, match="control syntax"):
        reader.list_objects(head)
    with pytest.raises(RepositoryEvidenceError, match="control syntax"):
        reader.object_at(head, renamed_path)

    assert reader.object_at(head, added_path) is not None
    assert reader.read_blob(head, added_path) == b"added\n"


@pytest.mark.parametrize("scope", ["tree", "diff"])
def test_reader_rejects_bad_path_before_reporting_entry_overflow(
    tmp_path: Path, scope: str
) -> None:
    git(tmp_path, "init", "-q")
    (tmp_path / "first.txt").write_text("First\n", encoding="utf-8")
    (tmp_path / "renamed-from.txt").write_text("Rename me\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "first.txt").write_text("Changed\n", encoding="utf-8")
    git(tmp_path, "mv", "--", "renamed-from.txt", "renamed\tto.txt")
    git(tmp_path, "commit", "-qam", "head")
    head = git(tmp_path, "rev-parse", "HEAD")

    if scope == "diff":
        status = git(tmp_path, "diff", "--name-status", "--find-renames", base, head)
        assert [line.split("\t")[0] for line in status.splitlines()] == ["M", "R100"]
    reader = GitRepositoryReader(tmp_path)
    with pytest.raises(RepositoryEvidenceError, match="control syntax") as error:
        if scope == "tree":
            reader.list_objects(head, max_entries=1)
        else:
            reader.changed_paths(base, head, max_paths=1)
    assert type(error.value) is RepositoryEvidenceError


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/etc/passwd",
        "../escape",
        "safe/../escape",
        "./file",
        "-option",
        "a\\b",
        "tab\tname",
        "delete\x7fname",
    ],
)
def test_normalize_repo_path_rejects_unsafe_values(path: str) -> None:
    """Keep model-controlled paths outside Git option and traversal syntax."""

    with pytest.raises(RepositoryEvidenceError):
        normalize_repo_path(path)


def test_reader_builds_immutable_snapshots_and_explicit_deltas(tmp_path: Path) -> None:
    """Read both commits without checking either commit out or mutating the worktree."""

    root, base_sha, head_sha = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    changed = reader.changed_paths(base_sha, head_sha)

    assert changed == (
        "added.txt",
        "changed.txt",
        "moved.txt",
        "outside-link",
        "removed.txt",
        "renamed.txt",
    )
    base = build_file_snapshot(reader, base_sha, RefRole.BASE, paths=changed)
    head = build_file_snapshot(reader, head_sha, RefRole.HEAD, paths=changed)
    deltas = file_deltas(base, head)

    assert base.commit_sha == base_sha
    assert head.commit_sha == head_sha
    assert {(item.identity, item.change) for item in deltas} == {
        ("added.txt", "added"),
        ("changed.txt", "changed"),
        ("moved.txt", "added"),
        ("outside-link", "added"),
        ("removed.txt", "removed"),
        ("renamed.txt", "removed"),
    }
    assert head.diagnostics == ("symlink not followed: outside-link",)
    assert (root / "changed.txt").read_text(encoding="utf-8") == "after\n"


def test_reader_refuses_symlink_content_and_reads_old_regular_blob(tmp_path: Path) -> None:
    """Allow commit-addressed regular files while never following repository links."""

    root, base_sha, head_sha = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)

    assert reader.read_blob(base_sha, "changed.txt") == b"before\n"
    assert reader.read_blob(head_sha, "changed.txt") == b"after\n"
    assert reader.read_blob(head_sha, "missing.txt") is None
    with pytest.raises(RepositoryEvidenceError, match="symlink"):
        reader.read_blob(head_sha, "outside-link")


def test_list_objects_pins_one_local_only_resolution(tmp_path: Path, monkeypatch) -> None:
    root, base, head = synthetic_repository(tmp_path)
    ref = "refs/heads/scope"
    git(root, "update-ref", ref, base)
    reader = GitRepositoryReader(root)
    run = reader._run
    calls = []

    def move_ref_after_resolution(args, **kwargs):
        calls.append((args, kwargs["local_only"]))
        result = run(args, **kwargs)
        if args[0] == "rev-parse":
            git(root, "update-ref", ref, head)
        return result

    monkeypatch.setattr(reader, "_run", move_ref_after_resolution)
    objects = reader.list_objects(ref, local_only=True)
    assert calls == [
        (["rev-parse", "--verify", f"{ref}^{{commit}}"], True),
        (["ls-tree", "-z", "-r", "--full-tree", base], True),
    ]
    assert {entry.path for entry in objects} == {"changed.txt", "removed.txt", "renamed.txt"}


def test_sole_parent_disables_lazy_fetch_throughout(tmp_path: Path, monkeypatch) -> None:
    root, base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    run = reader._run

    def local_read(args, **kwargs):
        assert kwargs["local_only"]
        return run(args, **kwargs)

    monkeypatch.setattr(reader, "_run", local_read)
    assert reader.is_sole_parent(base, head)


def test_reader_reports_missing_objects_without_fetching(tmp_path: Path) -> None:
    """Treat unavailable shallow-clone objects as explicit local errors."""

    root, _base_sha, _head_sha = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)

    with pytest.raises(RepositoryEvidenceError, match="unavailable locally"):
        reader.resolve_commit("f" * 40)


def test_reader_distinguishes_real_ancestry_from_rewrite(tmp_path: Path) -> None:
    """Use immutable Git commit ancestry, including an unrelated branch tip."""

    root, base_sha, head_sha = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    assert reader.is_ancestor(base_sha, head_sha)
    assert reader.is_ancestor(head_sha, head_sha)
    assert reader.is_sole_parent(base_sha, head_sha)
    assert not reader.is_sole_parent(head_sha, head_sha)

    git(root, "checkout", "-qb", "rewritten", base_sha)
    (root / "unrelated.txt").write_text("rewritten\n", encoding="utf-8")
    git(root, "add", "unrelated.txt")
    git(root, "commit", "-qm", "rewrite")
    rewritten_sha = git(root, "rev-parse", "HEAD")
    assert not reader.is_ancestor(head_sha, rewritten_sha)
    with pytest.raises(RepositoryEvidenceError, match="lowercase SHA-1"):
        reader.is_ancestor("HEAD", rewritten_sha)

    graft_path = Path(git(root, "rev-parse", "--git-path", "info/grafts"))
    if not graft_path.is_absolute():
        graft_path = root / graft_path
    graft_path.parent.mkdir(parents=True, exist_ok=True)
    graft_path.write_text(f"{rewritten_sha} {head_sha}\n", encoding="ascii")
    with pytest.raises(RepositoryEvidenceError, match="grafts"):
        reader.is_ancestor(head_sha, rewritten_sha)
    with pytest.raises(RepositoryEvidenceError, match="grafts"):
        reader.is_sole_parent(head_sha, rewritten_sha)


def test_reader_rejects_unknown_shallow_ancestry(tmp_path: Path) -> None:
    """Separate shallow history uncertainty from a proven non-ancestor."""

    origin, base_sha, head_sha = synthetic_repository(tmp_path)
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth=1", f"file://{origin}", str(shallow))
    reader = GitRepositoryReader(shallow)
    assert reader.resolve_commit(head_sha) == head_sha
    reader.fetch_commit(base_sha)
    assert not reader.is_sole_parent(base_sha, head_sha)
    with pytest.raises(RepositoryEvidenceError, match="shallow repository"):
        reader.is_ancestor(base_sha, head_sha)


def test_reader_enforces_blob_and_tree_bounds(tmp_path: Path) -> None:
    """Reject over-limit content before loading it into memory."""

    root, _base_sha, head_sha = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root, max_file_bytes=4)

    with pytest.raises(RepositoryEvidenceError, match="exceeds 4 bytes"):
        reader.read_blob(head_sha, "changed.txt")
    with pytest.raises(RepositoryEvidenceError, match="entry limit"):
        reader.list_objects(head_sha, max_entries=1)


def test_collector_and_projections_keep_typed_facts_queryable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep typed facts queryable while the compact bootstrap remains small."""

    root, base_sha, head_sha = synthetic_repository(tmp_path)
    monkeypatch.setenv("CI_MERGE_REQUEST_DIFF_BASE_SHA", base_sha)
    monkeypatch.setenv("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA", head_sha)
    monkeypatch.chdir(root)

    store = collect_repository_evidence(root)
    bootstrap = render_bootstrap(store)
    serialized = render_json(store)

    assert store.base and store.base.commit_sha == base_sha
    assert store.head and store.head.commit_sha == head_sha
    assert any(record.kind == "repository.change_category" for record in store.records)
    assert bootstrap.startswith(MANDATORY_EVIDENCE_INSTRUCTION)
    instruction = bootstrap.index("ocr_toolkit_evidence(action=summary)")
    assert instruction < bootstrap.index(base_sha)
    assert "Prior/filter-surviving findings remain unverified" in bootstrap
    assert "preflight excluded" in bootstrap
    assert "Treat code_comment as final" in bootstrap
    assert "zero model calls fail" in bootstrap
    assert "# Repository evidence bootstrap" in bootstrap
    assert "Untrusted repository data" in bootstrap
    assert f"- base: `{base_sha}`" in bootstrap
    assert f"- head: `{head_sha}`" in bootstrap
    assert "ocr_toolkit_evidence" in bootstrap
    assert "action=summary" in bootstrap
    assert "action=list" in bootstrap
    assert "action=get" in bootstrap
    assert "changed.txt" not in bootstrap
    assert DEFAULT_BOOTSTRAP_MAX_CHARS == 3_000
    assert len(bootstrap) <= DEFAULT_BOOTSTRAP_MAX_CHARS
    assert serialized == store.to_json()


def test_constrained_collection_omits_structured_target_policy_records(
    tmp_path: Path,
) -> None:
    """Keep immutable review evidence while removing target guidance and decisions."""

    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    (root / "AGENTS.md").write_text("Target guidance.\n", encoding="utf-8")
    (root / ".opencodereview").mkdir()
    (root / ".opencodereview/accepted-decisions.md").write_text(
        "## Synthetic choice\n\nRationale: bounded choice.\n",
        encoding="utf-8",
    )
    (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "target")
    target = git(root, "rev-parse", "HEAD")
    (root / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    git(root, "commit", "-qam", "source")
    source = git(root, "rev-parse", "HEAD")

    store = collect_repository_evidence(
        root,
        base_ref=target,
        head_ref=source,
        policy_ref=target,
        include_policy_records=False,
    )

    assert store.policy is not None and store.policy.commit_sha == target
    assert store.policy.records == ()
    assert not any(
        record.kind in {"repository.accepted_decision", "repository.guidance"}
        for record in store.records
    )
    assert any(record.kind == "repository.file" for record in store.records)
    bootstrap = render_bootstrap(store, unprotected_target=True)
    assert "Unprotected target boundary" in bootstrap
    assert "bounded untrusted review guidance only" in bootstrap
    assert "Applicable accepted decisions" not in bootstrap
    assert "Applicable target guidance" not in bootstrap


def test_collection_keeps_snapshots_atomic_when_store_rejects_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail clearly instead of persisting snapshots that reference rejected records."""

    root, base, head = synthetic_repository(tmp_path)
    original_add = EvidenceStore.add

    def reject_one_file(store: EvidenceStore, record: EvidenceRecord) -> bool:
        if record.kind == "repository.file" and record.source_path == "added.txt":
            return False
        return original_add(store, record)

    monkeypatch.setattr(EvidenceStore, "add", reject_one_file)

    with pytest.raises(EvidenceStoreError, match="snapshot records"):
        collect_repository_evidence(root, base_ref=base, head_ref=head)


def test_collection_never_keeps_deltas_for_rejected_typed_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Build typed deltas only from facts accepted into the common store."""

    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    manifest = root / "requirements.txt"
    manifest.write_text("demo==1\n", encoding="utf-8")
    git(root, "add", "requirements.txt")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    manifest.write_text("demo==2\n", encoding="utf-8")
    git(root, "commit", "-qam", "head")
    head = git(root, "rev-parse", "HEAD")
    original_add = EvidenceStore.add

    def reject_dependency(store: EvidenceStore, item: EvidenceRecord) -> bool:
        if item.kind == "dependency.declared":
            return False
        return original_add(store, item)

    monkeypatch.setattr(EvidenceStore, "add", reject_dependency)
    store = collect_repository_evidence(root, base_ref=base, head_ref=head)

    assert not any(record.kind == "dependency.declared" for record in store.records)
    assert not any(delta.kind == "dependency.declared" for delta in store.deltas)
    assert store.diagnostics == [
        "typed dependency.declared comparison incomplete; unsafe semantic deltas omitted"
    ]


def test_collection_continues_after_a_real_per_kind_store_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep later evidence domains after one kind exhausts its real budget."""

    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    (root / "requirements.txt").write_text("alpha==1\nbeta==1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[project]\nrequires-python = ">=3.12"\n', encoding="utf-8"
    )
    (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    (root / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    git(root, "commit", "-qam", "head")
    head = git(root, "rev-parse", "HEAD")

    class ConstrainedStore(EvidenceStore):
        """Use a small genuine per-kind budget through the production store."""

        def __init__(self, **kwargs: object) -> None:
            """Apply the controlled fixture ceiling after adaptive production limits are supplied."""
            kwargs.pop("limits", None)
            kwargs["reserved_bytes"] = 0
            super().__init__(
                limits=EvidenceStoreLimits(max_records=64, max_records_per_kind=2),
                **kwargs,
            )

    monkeypatch.setattr("ocr_toolkit.evidence.collect.EvidenceStore", ConstrainedStore)

    store = collect_repository_evidence(root, base_ref=base, head_ref=head)

    assert len([record for record in store.records if record.kind == "dependency.declared"]) == 2
    assert len([record for record in store.records if record.kind == "runtime.declared"]) == 2
    assert "per-kind evidence record limit reached for dependency.declared" in store.diagnostics
    assert (
        "typed dependency.declared comparison incomplete; unsafe semantic deltas omitted"
        in store.diagnostics
    )
    assert not any(delta.kind == "dependency.declared" for delta in store.deltas)


def test_collection_builds_deltas_from_canonical_redacted_store_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Do not retain a typed change that differs only by redacted secret values."""

    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    (root / "README.md").write_text("base\n", encoding="utf-8")
    git(root, "add", "README.md")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    (root / "README.md").write_text("head\n", encoding="utf-8")
    git(root, "commit", "-qam", "head")
    head = git(root, "rev-parse", "HEAD")

    def synthetic_facts(
        _reader: object, commit_sha: str, ref: RefRole, **_kwargs: object
    ) -> tuple[list[EvidenceRecord], list[str]]:
        secret = "first-sensitive-value" if ref is RefRole.BASE else "second-sensitive-value"
        return (
            [
                EvidenceRecord(
                    kind="dependency.declared",
                    value={
                        "identity": "requirements.txt:requirements:demo",
                        "fact": {"name": "demo", "token": secret},
                    },
                    source_path="requirements.txt",
                    ref=ref,
                    commit_sha=commit_sha,
                    component="python",
                    provenance="synthetic parser",
                    trust=(
                        TrustClass.TARGET_REPOSITORY
                        if ref is RefRole.BASE
                        else TrustClass.SOURCE_REPOSITORY
                    ),
                )
            ],
            [],
        )

    monkeypatch.setattr("ocr_toolkit.evidence.collect.collect_ref_facts", synthetic_facts)
    store = collect_repository_evidence(root, base_ref=base, head_ref=head)

    facts = [record for record in store.records if record.kind == "dependency.declared"]
    assert len(facts) == 2
    assert all(record.value["fact"]["token"] == "[REDACTED]" for record in facts)
    assert not any(delta.kind == "dependency.declared" for delta in store.deltas)


def test_deleted_path_keeps_a_base_trust_change_category(tmp_path: Path) -> None:
    """Represent deleted-path categories without inventing a head-tree source."""

    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    (root / "removed.py").write_text("print('synthetic')\n", encoding="utf-8")
    git(root, "add", "removed.py")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    git(root, "rm", "-q", "removed.py")
    git(root, "commit", "-qm", "head")
    head = git(root, "rev-parse", "HEAD")

    store = collect_repository_evidence(root, base_ref=base, head_ref=head)
    category = next(
        record for record in store.records if record.kind == "repository.change_category"
    )

    assert category.value == {"category": "python", "path": "removed.py"}
    assert category.ref == RefRole.BASE
    assert category.commit_sha == base
    assert category.trust == TrustClass.TARGET_REPOSITORY


def test_bootstrap_truncation_is_explicit() -> None:
    """Never make compact-output clipping indistinguishable from complete coverage."""

    store = EvidenceStore(diagnostics=["x" * 900])
    bootstrap = render_bootstrap(store, max_chars=1000, max_bytes=1400)

    assert len(bootstrap) <= 1000
    assert len(bootstrap.encode("utf-8")) <= 1400
    assert "Optional " in bootstrap and "truncated" in bootstrap
    assert bootstrap.startswith(MANDATORY_EVIDENCE_INSTRUCTION)
    assert "ocr_toolkit_evidence(action=summary)" in bootstrap
    assert "zero model calls fail" in bootstrap
    assert "Prior/filter-surviving findings remain unverified" in bootstrap
    assert "re-check against current code/tests/trusted evidence" in bootstrap


def test_bootstrap_neutralizes_untrusted_diagnostic_markdown() -> None:
    """Do not let repository-derived diagnostics escape their list item."""

    store = EvidenceStore(diagnostics=["notice\n# injected\n```tool\ncall\n```"])

    rendered = render_bootstrap(store)

    assert "\n# injected" not in rendered
    assert "\n```tool" not in rendered
    assert "- ```` notice # injected ```tool call ``` ````" in rendered


def test_internal_artifacts_are_private_regular_files(tmp_path: Path) -> None:
    artifacts = repository_artifacts(tmp_path)
    prepare_artifact_directory(artifacts)
    write_private_text(artifacts.bootstrap, "synthetic bootstrap")

    assert stat.S_IMODE(artifacts.directory.stat().st_mode) == 0o700
    assert stat.S_IMODE(artifacts.bootstrap.stat().st_mode) == 0o600
    assert artifacts.bootstrap.read_text(encoding="utf-8") == "synthetic bootstrap"


@pytest.mark.parametrize("layout", ("standard", "linked", "separate"))
def test_git_checkout_private_artifacts_stay_out_of_staging(tmp_path: Path, layout: str) -> None:
    if layout == "separate":
        root = tmp_path / "checkout"
        root.mkdir()
        git(root, "init", "--separate-git-dir", str(tmp_path / "administration"))
    else:
        root, _base, head = synthetic_repository(tmp_path)
        if layout == "linked":
            primary = root
            root = tmp_path / "linked"
            git(primary, "worktree", "add", "--detach", str(root), head)
            assert repository_artifacts(primary).directory != repository_artifacts(root).directory
    expected_admin = Path(git(root, "rev-parse", "--absolute-git-dir")).resolve(strict=True)
    artifacts = repository_artifacts(root)
    assert artifacts.root == root.resolve(strict=True)
    assert artifacts.private_root == expected_admin / "ocr-toolkit"
    if layout == "separate":
        assert artifacts.directory.parent == artifacts.private_root
    else:
        assert artifacts.directory == artifacts.private_root
    with locked_review_run(artifacts):
        write_private_text(artifacts.bootstrap, "synthetic private bootstrap")
        git(root, "add", "-A")
        assert git(root, "diff", "--cached", "--name-only") == ""
        assert stat.S_IMODE(artifacts.directory.stat().st_mode) == 0o700
        assert stat.S_IMODE(artifacts.review_run_lock.stat().st_mode) == 0o600
        with pytest.raises(ReviewRunBusy):
            with locked_review_run(repository_artifacts(root)):
                pytest.fail("another review claimed this worktree lock")
        if layout == "linked":
            with locked_review_run(repository_artifacts(primary)):
                assert artifacts.review_run_lock.is_file()
    assert not (root / ".review-context").exists()
    assert not (artifacts.directory / ".gitignore").exists()


def test_linked_worktree_uses_its_registered_gitfile(tmp_path: Path) -> None:
    primary, _base, head = synthetic_repository(tmp_path)
    linked = tmp_path / "linked"
    git(primary, "worktree", "add", "--detach", str(linked), head)
    copied = shutil.copytree(linked, tmp_path / "copied")
    artifacts = repository_artifacts(linked)
    with pytest.raises(OSError, match="backlink belongs to another checkout"):
        repository_artifacts(copied)
    assert not artifacts.private_root.exists()


def test_separate_gitdir_copies_have_distinct_review_locks_and_handoffs(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    root.mkdir()
    git(root, "init", "--separate-git-dir", str(tmp_path / "administration"))
    copied = shutil.copytree(root, tmp_path / "copied")
    assert git(root, "rev-parse", "--absolute-git-dir") == git(
        copied, "rev-parse", "--absolute-git-dir"
    )
    first, second = repository_artifacts(root), repository_artifacts(copied)
    assert first.private_root == second.private_root
    assert first.directory != second.directory
    with locked_review_run(first), locked_review_run(second):
        write_private_text(first.store, "first evidence")
        write_private_text(first.pre_execution_status, "first handoff")
        assert not second.store.exists()
        assert not second.pre_execution_status.exists()
        assert stat.S_IMODE(first.private_root.stat().st_mode) == 0o700


def test_artifact_discovery_rejects_worktree_subdirectory(tmp_path: Path) -> None:
    root, _base, _head = synthetic_repository(tmp_path)
    nested = root / "nested-checkout-path"
    nested.mkdir()
    with pytest.raises(OSError, match="require the Git worktree root"):
        repository_artifacts(nested)
    assert list(nested.iterdir()) == []


def test_private_text_writer_does_not_reclose_transferred_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Close only raw descriptors still owned after ``fdopen`` fails."""

    closed: list[int] = []
    real_close = os.close

    class FailingStream:
        def __init__(self, descriptor: int) -> None:
            self.descriptor = descriptor

        def __enter__(self) -> FailingStream:
            return self

        def __exit__(self, *_args: object) -> None:
            real_close(self.descriptor)

        def write(self, _content: str) -> None:
            raise OSError("synthetic write failure")

    monkeypatch.setattr(
        os, "fdopen", lambda descriptor, *_args, **_kwargs: FailingStream(descriptor)
    )
    monkeypatch.setattr(os, "close", lambda descriptor: closed.append(descriptor))

    with pytest.raises(OSError, match="synthetic write failure"):
        write_private_text(tmp_path / "private.txt", "content")

    assert closed == []


def test_internal_artifacts_reject_symlink_directory(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    (tmp_path / ".review-context").symlink_to(target, target_is_directory=True)

    with pytest.raises(OSError, match="directory symlink"):
        prepare_artifact_directory(repository_artifacts(tmp_path))


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFO support is unavailable")
def test_internal_artifacts_reject_fifo_without_blocking(tmp_path: Path) -> None:
    artifacts = repository_artifacts(tmp_path)
    prepare_artifact_directory(artifacts)
    os.mkfifo(artifacts.bootstrap)

    with pytest.raises(OSError):
        write_private_text(artifacts.bootstrap, "synthetic bootstrap")


def test_internal_artifacts_reject_existing_hard_links(tmp_path: Path) -> None:
    """Never overwrite another file through a repository-controlled hard link."""

    artifacts = repository_artifacts(tmp_path)
    prepare_artifact_directory(artifacts)
    target = tmp_path / "runner-owned.txt"
    target.write_text("preserve me", encoding="utf-8")
    os.link(target, artifacts.bootstrap)

    with pytest.raises(OSError, match="hard link"):
        write_private_text(artifacts.bootstrap, "replacement")

    assert target.read_text(encoding="utf-8") == "preserve me"


def test_reader_batches_multiple_blob_reads(tmp_path: Path) -> None:
    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    entries = tuple(
        entry for entry in reader.list_objects(head) if entry.path in {"changed.txt", "moved.txt"}
    )
    original_run = evidence_repository.subprocess.run
    batch_calls: list[str] = []

    def counting_run(*args: object, **kwargs: object) -> object:
        command = args[0]
        if isinstance(command, list) and command[-1] in {"--batch-check", "--batch"}:
            batch_calls.append(command[-1])
        return original_run(*args, **kwargs)

    with patched_attr(evidence_repository.subprocess, "run", counting_run):
        blobs = reader.read_blobs(entries)

    assert batch_calls == ["--batch-check", "--batch"]
    assert blobs == {"changed.txt": b"after\n", "moved.txt": b"renamed\n"}


@pytest.mark.parametrize("stage,limit", [("sizes", 30), ("contents", 30), ("fetch", 60)])
@pytest.mark.parametrize("bounded", [False, True])
def test_reader_deadline_covers_all_process_paths(
    tmp_path, monkeypatch, stage, limit, bounded
) -> None:
    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    entries = tuple(entry for entry in reader.list_objects(head) if entry.path == "changed.txt")
    if bounded:
        reader.deadline = time.monotonic() + 1
    timeouts = []

    def timeout(command, **kwargs):
        timeouts.append(kwargs["timeout"])
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    with monkeypatch.context() as patch:
        patch.setattr(evidence_repository.subprocess, "run", timeout)
        with pytest.raises((RepositoryEvidenceError, subprocess.TimeoutExpired)):
            if stage == "sizes":
                reader._batch_sizes(entries)
            elif stage == "contents":
                reader._batch_contents(entries, (6,))
            else:
                reader._fetch_commit(head, depth=1)
    assert len(timeouts) == 1
    assert 0 < timeouts[0] <= 1 if bounded else timeouts[0] == limit
    assert git(root, "status", "--porcelain") == ""


def test_deadline_reader_still_reads_exact_immutable_blobs(tmp_path) -> None:
    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root, deadline=time.monotonic() + 5)
    entries = tuple(entry for entry in reader.list_objects(head) if entry.path == "changed.txt")
    assert reader.read_blobs(entries) == {"changed.txt": b"after\n"}
    reader.deadline = time.monotonic() - 1
    with pytest.raises(RepositoryEvidenceError, match="deadline"):
        reader.read_blobs(entries)
    assert git(root, "status", "--porcelain") == ""


@pytest.mark.parametrize("deadline", [float("nan"), float("inf"), float("-inf")])
def test_repository_deadline_must_be_finite(tmp_path, deadline) -> None:
    with pytest.raises(RepositoryEvidenceError, match="finite"):
        GitRepositoryReader(tmp_path, deadline=deadline)


def test_git_environment_removes_object_store_and_replacement_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep object identity bound to the validated repository root."""

    names = (
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_ATTR_SOURCE",
        "GIT_COMMON_DIR",
        "GIT_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_REPLACE_REF_BASE",
        "GIT_WORK_TREE",
    )
    for name in names:
        monkeypatch.setenv(name, "/synthetic/untrusted")

    environment = evidence_repository._git_environment()

    assert all(name not in environment for name in names)
    assert environment["GIT_NO_REPLACE_OBJECTS"] == "1"
    assert environment["GIT_CONFIG_GLOBAL"] == os.devnull
    assert environment["GIT_CONFIG_SYSTEM"] == os.devnull
    assert environment["GIT_ATTR_NOSYSTEM"] == "1"
    assert environment == isolated_git_environment()
    assert evidence_repository._git_prefix(Path("/synthetic/repository")) == (
        read_only_git_prefix(Path("/synthetic/repository"))
    )


def test_reader_ignores_repository_replacement_refs(tmp_path: Path) -> None:
    """Bind immutable evidence to object ids, not mutable refs/replace state."""

    root, base, head = synthetic_repository(tmp_path)
    git(root, "replace", base, head)

    reader = GitRepositoryReader(root)

    assert reader.read_blob(base, "changed.txt") == b"before\n"
    assert reader.read_blob(head, "changed.txt") == b"after\n"


def test_candidate_batch_omits_only_over_limit_blobs(tmp_path: Path) -> None:
    """Preserve useful facts when a different candidate exceeds the file budget."""

    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root, max_file_bytes=7)
    entries = tuple(
        entry for entry in reader.list_objects(head) if entry.path in {"added.txt", "moved.txt"}
    )

    result = reader.read_candidate_blobs(entries)

    assert result.blobs == {"added.txt": b"added\n"}
    assert result.diagnostics == ("omitted moved.txt: blob exceeds 7 bytes",)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b"not-a-header\n", "invalid batch header"),
        (b"f" * 40 + b" blob 6\nadded\n\n", "unexpected batch object"),
        (None, "truncated batch blob"),
    ],
)
def test_reader_rejects_malformed_batch_content(
    tmp_path: Path, payload: bytes | None, message: str
) -> None:
    """Reject malformed, mismatched, and truncated Git batch response frames."""

    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    entry = next(item for item in reader.list_objects(head) if item.path == "added.txt")
    original_run = evidence_repository.subprocess.run

    def corrupting_run(*args: object, **kwargs: object) -> object:
        command = args[0]
        if isinstance(command, list) and command[-1] == "--batch":
            content = f"{entry.object_sha} blob 6\nadded".encode() if payload is None else payload
            return subprocess.CompletedProcess(command, 0, content, b"")
        return original_run(*args, **kwargs)

    with patched_attr(evidence_repository.subprocess, "run", corrupting_run):
        with pytest.raises(RepositoryEvidenceError, match=message):
            reader.read_blobs((entry,))


def test_reader_rejects_duplicate_and_untrusted_batch_entries(tmp_path: Path) -> None:
    """Keep direct batch callers from injecting paths or object expressions."""

    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    entry = next(item for item in reader.list_objects(head) if item.path == "added.txt")

    with pytest.raises(RepositoryEvidenceError, match="duplicate"):
        reader.read_blobs((entry, entry))
    injected = RepositoryObject("../outside", "100644", "blob", entry.object_sha)
    with pytest.raises(RepositoryEvidenceError, match="normalized"):
        reader.read_blobs((injected,))


def test_bootstrap_summarizes_only_applicable_structured_target_decisions() -> None:
    """Keep rationale out of bootstrap while exposing bounded target orientation."""

    store = EvidenceStore()
    assert store.add(
        EvidenceRecord(
            kind="repository.accepted_decision",
            value={
                "identity": "synthetic-choice",
                "fact": {
                    "schema_version": "repository.accepted-decision/v2",
                    "decision_id": "synthetic-choice",
                    "title": "Synthetic choice",
                    "rationale": "PRIVATE RATIONALE MUST STAY IN MCP",
                    "scopes": ["src/**"],
                    "category": None,
                    "owner": None,
                    "review_after": "2026-08-13",
                    "stale": True,
                    "applicability": "applicable",
                    "matched_paths": ["src/app.py"],
                },
            },
            source_path=".opencodereview/accepted-decisions.md",
            ref=RefRole.POLICY,
            commit_sha="a" * 40,
            component="repository",
            provenance="policy:accepted-decisions",
            trust=TrustClass.TARGET_REPOSITORY,
        )
    )

    bootstrap = render_bootstrap(store)

    assert "Applicable accepted decisions" in bootstrap
    assert "synthetic-choice" in bootstrap
    assert "src/**" in bootstrap
    assert "stale review requested" in bootstrap
    assert "PRIVATE RATIONALE" not in bootstrap


def test_bootstrap_lists_guidance_hints_without_repository_text() -> None:
    """Expose target paths and applicability while keeping full text MCP-only."""

    store = EvidenceStore()
    assert store.add(
        EvidenceRecord(
            kind="repository.guidance",
            value={
                "identity": "services/AGENTS.md",
                "fact": {
                    "schema_version": "repository.guidance/v2",
                    "path": "services/AGENTS.md",
                    "document_type": "AGENTS.md",
                    "scope": "services/**",
                    "text": "REPOSITORY TEXT MUST STAY IN MCP",
                    "applicability": "applicable",
                    "matched_paths": ["services/api/app.py"],
                    "precedence": {
                        "depth": 1,
                        "path": "services/AGENTS.md",
                        "document_order": 0,
                    },
                },
            },
            source_path="services/AGENTS.md",
            ref=RefRole.POLICY,
            commit_sha="a" * 40,
            component="repository",
            provenance="policy:project-guidance",
            trust=TrustClass.TARGET_REPOSITORY,
        )
    )

    bootstrap = render_bootstrap(store)

    assert "Applicable target guidance" in bootstrap
    assert "services/AGENTS.md" in bootstrap
    assert "services/**" in bootstrap
    assert "applies to 1 changed path(s)" in bootstrap
    assert "REPOSITORY TEXT" not in bootstrap


def test_bootstrap_orders_same_directory_agents_before_claude() -> None:
    """Present one directory's guidance in its documented deterministic order."""

    store = EvidenceStore()
    for name, order in (("CLAUDE.md", 1), ("AGENTS.md", 0)):
        path = f"services/{name}"
        assert store.add(
            EvidenceRecord(
                kind="repository.guidance",
                value={
                    "identity": path,
                    "fact": {
                        "schema_version": "repository.guidance/v2",
                        "path": path,
                        "document_type": name,
                        "scope": "services/**",
                        "text": f"Synthetic {name} guidance.",
                        "applicability": "applicable",
                        "matched_paths": ["services/app.py"],
                        "precedence": {"depth": 1, "path": path, "document_order": order},
                    },
                },
                source_path=path,
                ref=RefRole.POLICY,
                commit_sha="a" * 40,
                component="repository",
                provenance="policy:project-guidance",
                trust=TrustClass.TARGET_REPOSITORY,
            )
        )

    bootstrap = render_bootstrap(store)

    assert bootstrap.index("services/AGENTS.md") < bootstrap.index("services/CLAUDE.md")


def test_bootstrap_applies_guidance_cap_after_precedence_ordering() -> None:
    """Never let source-path order evict higher-precedence root guidance."""

    store = EvidenceStore()
    for index in range(21):
        path = f"{index:02d}/AGENTS.md"
        assert store.add(
            EvidenceRecord(
                kind="repository.guidance",
                value={
                    "identity": path,
                    "fact": {
                        "schema_version": "repository.guidance/v2",
                        "path": path,
                        "document_type": "AGENTS.md",
                        "scope": f"{index:02d}/**",
                        "text": "Synthetic directory guidance.",
                        "applicability": "applicable",
                        "matched_paths": [f"{index:02d}/app.py"],
                        "precedence": {"depth": 1, "path": path, "document_order": 0},
                    },
                },
                source_path=path,
                ref=RefRole.POLICY,
                commit_sha="a" * 40,
                component="repository",
                provenance="policy:project-guidance",
                trust=TrustClass.TARGET_REPOSITORY,
            )
        )
    assert store.add(
        EvidenceRecord(
            kind="repository.guidance",
            value={
                "identity": "AGENTS.md",
                "fact": {
                    "schema_version": "repository.guidance/v2",
                    "path": "AGENTS.md",
                    "document_type": "AGENTS.md",
                    "scope": "**",
                    "text": "Synthetic root guidance.",
                    "applicability": "applicable",
                    "matched_paths": ["00/app.py"],
                    "precedence": {"depth": 0, "path": "AGENTS.md", "document_order": 0},
                },
            },
            source_path="AGENTS.md",
            ref=RefRole.POLICY,
            commit_sha="a" * 40,
            component="repository",
            provenance="policy:project-guidance",
            trust=TrustClass.TARGET_REPOSITORY,
        )
    )

    bootstrap = render_bootstrap(store, max_chars=4_000)

    assert "`AGENTS.md`" in bootstrap
    assert "`18/AGENTS.md`" in bootstrap
    assert "`19/AGENTS.md`" not in bootstrap
    assert "`20/AGENTS.md`" not in bootstrap


def test_bootstrap_uses_safe_inline_code_and_clips_only_at_line_boundaries() -> None:
    """Keep repository delimiters inside complete generated Markdown lines."""

    path = "services/`review text`/AGENTS.md"
    scope = "services/`review text`/**"
    store = EvidenceStore()
    assert store.add(
        EvidenceRecord(
            kind="repository.guidance",
            value={
                "identity": path,
                "fact": {
                    "schema_version": "repository.guidance/v2",
                    "path": path,
                    "document_type": "AGENTS.md",
                    "scope": scope,
                    "text": "Synthetic guidance.",
                    "applicability": "applicable",
                    "matched_paths": ["services/`review text`/app.py"],
                    "precedence": {"depth": 2, "path": path, "document_order": 0},
                },
            },
            source_path=path,
            ref=RefRole.POLICY,
            commit_sha="a" * 40,
            component="repository",
            provenance="policy:project-guidance",
            trust=TrustClass.TARGET_REPOSITORY,
        )
    )

    bootstrap = render_bootstrap(store, max_chars=1_600)

    assert "`` services/`review text`/AGENTS.md ``" in bootstrap
    assert "`` services/`review text`/** ``" in bootstrap
    clipped = render_bootstrap(store, max_chars=1000)
    assert clipped.startswith(MANDATORY_EVIDENCE_INSTRUCTION)
    assert "truncated" in clipped
    assert len(clipped) <= 1000
    assert len(clipped.encode("utf-8")) <= 1024
    assert not any(line.count("``") == 1 for line in clipped.splitlines())
    with pytest.raises(ValueError, match="preserve required evidence navigation"):
        render_bootstrap(store, max_chars=256)


@pytest.mark.parametrize("command_timeout", [float("nan"), float("inf"), 0, -1])
def test_repository_command_timeout_rejects_invalid_value(tmp_path, command_timeout) -> None:
    with pytest.raises(RepositoryEvidenceError, match="timeout"):
        GitRepositoryReader(tmp_path, command_timeout=command_timeout)


def test_opt_in_slow_host_timeout_covers_git_batches_without_changing_defaults(
    tmp_path, monkeypatch
) -> None:
    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root, command_timeout=120)
    assert reader._timeout(15) == 120
    reader.deadline = time.monotonic() + 1
    assert 0 < reader._timeout(60) <= 1
    reader.deadline = None
    timeouts = []
    native_run = evidence_repository.subprocess.run

    def recording(*args, **kwargs):
        timeouts.append(kwargs["timeout"])
        return native_run(*args, **kwargs)

    monkeypatch.setattr(evidence_repository.subprocess, "run", recording)
    entries = reader.list_objects(head)
    regular = tuple(entry for entry in entries if entry.mode in {"100644", "100755"})
    result = reader.read_candidate_blobs(regular, max_total_bytes=1)
    assert result.blobs == {} and result.diagnostics
    result = reader.read_candidate_blobs(regular, max_total_bytes=100)
    assert result.blobs and all(timeout == 120 for timeout in timeouts)
    for value in (-1, True, 32_000_001):
        with pytest.raises(RepositoryEvidenceError, match="budget"):
            reader.read_candidate_blobs(regular, max_total_bytes=value)


def test_default_reader_reaps_git_on_metadata_byte_overflow(tmp_path, monkeypatch) -> None:
    """Stop and reap default-reader metadata processes at the stdout byte ceiling."""

    root, _base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    native_popen = evidence_repository.subprocess.Popen
    processes = []

    def peer(command, **kwargs):
        """Keep producing after the byte ceiling unless the default reader stops the peer."""

        if "ls-tree" not in command:
            return native_popen(command, **kwargs)
        process = native_popen(
            [
                sys.executable,
                "-c",
                "import sys,time; sys.stdout.write('x' * 101); sys.stdout.flush(); time.sleep(60)",
            ],
            **kwargs,
        )
        processes.append(process)
        return process

    monkeypatch.setattr(evidence_repository, "MAX_GIT_TEXT_BYTES", 100)
    monkeypatch.setattr(evidence_repository.subprocess, "Popen", peer)
    with pytest.raises(RepositoryEvidenceError, match="byte limit"):
        reader.list_objects(head)
    assert len(processes) == 1 and processes[0].poll() is not None
    assert git(root, "status", "--porcelain") == ""


@pytest.mark.parametrize(
    "scope,payload,message",
    [
        (
            "tree",
            b"100644 blob "
            + b"0" * 40
            + b"\tfirst\0"
            + b"100644 blob "
            + b"1" * 40
            + b"\tsecond\0",
            "entry limit",
        ),
        ("diff", b"A\0first\0A\0second\0", "changed path count"),
    ],
)
def test_default_reader_reaps_git_on_metadata_record_overflow(
    tmp_path, monkeypatch, scope, payload, message
) -> None:
    """Stop and reap default-reader Git processes at tree-entry or changed-path overflow."""

    root, base, head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    native_popen = evidence_repository.subprocess.Popen
    processes = []

    def peer(command, **kwargs):
        """Replace only the repository-sized command with a slow streaming peer."""

        target = "ls-tree" if scope == "tree" else "diff"
        if target not in command:
            return native_popen(command, **kwargs)
        process = native_popen(
            [
                sys.executable,
                "-c",
                "import sys,time; "
                "sys.stdout.buffer.write(bytes.fromhex(sys.argv[1])); "
                "sys.stdout.flush(); time.sleep(60)",
                payload.hex(),
            ],
            **kwargs,
        )
        processes.append(process)
        return process

    monkeypatch.setattr(evidence_repository.subprocess, "Popen", peer)
    with pytest.raises(RepositoryEvidenceBudgetError, match=message) as error:
        if scope == "tree":
            reader.list_objects(head, max_entries=1)
        else:
            reader.changed_paths(base, head, max_paths=1)
    assert (error.value.actual, error.value.limit, error.value.unit) == (2, 1, "entries")
    assert len(processes) == 1 and processes[0].poll() is not None


@pytest.mark.parametrize("close_pipes", [False, True])
def test_default_streamed_git_metadata_timeout_stderr_and_cleanup(
    tmp_path, monkeypatch, close_pipes
) -> None:
    root, _base, _head = synthetic_repository(tmp_path)
    reader = GitRepositoryReader(root)
    native_popen = evidence_repository.subprocess.Popen
    processes = []

    def peer(_command, **kwargs):
        """Emit stderr and remain alive until the default reader enforces its deadline."""

        script = "import os,time; os.write(2, b'x'); "
        if close_pipes:
            script += "os.close(1); os.close(2); "
        process = native_popen(
            [sys.executable, "-I", "-S", "-c", script + "time.sleep(60)"], **kwargs
        )
        processes.append(process)
        return process

    monkeypatch.setattr(evidence_repository.subprocess, "Popen", peer)
    with pytest.raises(evidence_repository.RepositoryReadTimeout, match="deadline") as error:
        reader._run(["ls-tree"], timeout=1 if close_pipes else 0.1, text=False)
    if close_pipes:
        assert isinstance(error.value.__cause__, subprocess.TimeoutExpired)
    assert len(processes) == 1 and processes[0].poll() is not None
