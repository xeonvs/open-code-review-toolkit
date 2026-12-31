"""Private workspace range discovery and immutable acquisition with real Git."""

import os
import subprocess

import pytest

from ocr_toolkit.evidence import RefRole, repository, workspace, workspace_files
from ocr_toolkit.evidence.artifacts import ReviewRunBusy, repository_artifacts
from ocr_toolkit.evidence.collectors import collect_ref_facts
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.evidence.source_reader import SourceReadSession
from ocr_toolkit.evidence.workspace import WorkspaceError, capture_workspace
from tests.test_gitlinks import _git


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    root = tmp_path / "source"
    root.mkdir()
    _git(root, "init", "--template=", "-b", "main")
    _git(root, "config", "user.name", "Fixture")
    _git(root, "config", "user.email", "test@example.invalid")
    (root / "nested").mkdir()
    for name in ("app.py", "run.sh", "nested/original.py", "gone.py", "same.py"):
        (root / name).write_text("value = 1\n")
    (root / ".gitignore").write_text("private*\n")
    _git(root, "add", ".")
    # A detached maintenance job can remove its lock between source snapshots.
    # Keep every file in the comparison and isolate only the fixture commit.
    _git(root, "-c", "maintenance.auto=false", "commit", "-qm", "base")
    (root / "app.py").write_text("value = 2\n")
    return root


def _source_state(repo):
    return {
        p.relative_to(repo): (p.read_bytes(), p.stat().st_mode, p.stat().st_mtime_ns)
        for p in repo.rglob("*")
        if "ocr-toolkit" not in p.parts and p.is_file()
    }


def _clean(repo):
    assert not list(repository_artifacts(repo).directory.glob("workspace-*"))


@pytest.mark.parametrize("kind", ["loose", "packed", "detached"])
def test_final_worktree_and_explicit_files_only(repo, kind):
    if kind == "packed":
        _git(repo, "pack-refs", "--all")
    if kind == "detached":
        _git(repo, "checkout", "--detach")
    (repo / "same.py").write_text("intermediate")
    (repo / "new.py").write_text("staged")
    _git(repo, "add", ".")
    (repo / "new.py").write_text("final")
    (repo / "app.py").write_text("value = 3\n")
    (repo / "same.py").write_text("value = 1\n")
    (repo / "gone.py").unlink()
    _git(repo, "mv", "nested/original.py", "nested/new name.py")
    (repo / "run.sh").chmod(0o755)
    (repo / "nested/extra.py").write_text("explicit")
    (repo / "nested/.gitignore").write_text("secret\n")
    (repo / "nested/secret").write_text("omitted")
    (repo / "private.txt").write_text("omitted")
    (repo / "unselected").write_text("omitted")
    before = _source_state(repo)
    with capture_workspace(repo, include_untracked=("nested/extra.py",)) as snapshot:
        assert snapshot.root.stat().st_mode & 0o777 == 0o700
        assert snapshot.included == ("nested/extra.py",)
        assert set(snapshot.changed) == {
            "app.py",
            "new.py",
            "nested/extra.py",
            "nested/new name.py",
            "nested/original.py",
            "run.sh",
            "gone.py",
        }
        assert _git(snapshot.root, "rev-parse", "HEAD") == snapshot.head
        assert (
            _git(snapshot.root, "rev-parse", "HEAD^")
            == snapshot.base
            == _git(repo, "rev-parse", "HEAD")
        )
        assert _git(snapshot.root, "show", "HEAD:new.py") == "final"
        assert _git(snapshot.root, "show", "HEAD:app.py") == "value = 3"
        assert _git(snapshot.root, "show", "HEAD:nested/extra.py") == "explicit"
        assert _git(snapshot.root, "ls-tree", "HEAD", "run.sh").startswith("100755 ")
        assert not (snapshot.root / "nested/.gitignore").exists()
        assert _git(snapshot.root, "ls-tree", "-r", "--name-only", "HEAD").splitlines() == [
            ".gitignore",
            "app.py",
            "nested/extra.py",
            "nested/new name.py",
            "new.py",
            "run.sh",
            "same.py",
        ]
        with pytest.raises(ReviewRunBusy), capture_workspace(repo):
            pytest.fail("overlapping snapshot")
    assert _source_state(repo) == before
    assert not snapshot.root.exists()
    _clean(repo)


def test_staged_removal_does_not_read_recreated_untracked_bytes(repo):
    _git(repo, "rm", "--cached", "gone.py")
    (repo / "gone.py").write_text("untracked")
    with capture_workspace(repo) as snapshot:
        assert "gone.py" in snapshot.changed
        assert not _git(snapshot.root, "ls-tree", "HEAD", "gone.py")
    with capture_workspace(repo, include_untracked=("gone.py",)) as snapshot:
        assert _git(snapshot.root, "show", "HEAD:gone.py") == "untracked"


@pytest.mark.parametrize("name", ["private.py", "nested/private.py", "nested/local.py", "info.txt"])
def test_ignored_input_rejected_before_body_read(repo, monkeypatch, name):
    (repo / name).write_text("excluded")
    (repo / "nested/.gitignore").write_text("local.py\n")
    (repo / ".git/info").mkdir(exist_ok=True)
    (repo / ".git/info/exclude").write_text("info.txt\n")
    original = workspace_files._read_input

    def observe(directory, path, **kwargs):
        assert str(path) != name
        return original(directory, path, **kwargs)

    monkeypatch.setattr(workspace_files, "_read_input", observe)
    with (
        pytest.raises(WorkspaceError, match="ignored"),
        capture_workspace(repo, include_untracked=(name,)),
    ):
        pytest.fail("ignored path admitted")
    _clean(repo)


@pytest.mark.parametrize(
    "names",
    [
        ("app.py",),
        ("absent",),
        ("nested",),
        ("*.py",),
        (":glob",),
        ("../bad",),
        ("/tmp/bad",),
        ("path//file",),
        ("nested/./file",),
        (".GiT/config",),
        ("a", "a"),
        ("a",) * 129,
        (os.fsdecode(b"bad\xff"),),
        ("a/" * 65 + "b",),
    ],
)
def test_explicit_input_rejection(repo, names):
    with pytest.raises(RepositoryEvidenceError), capture_workspace(repo, include_untracked=names):
        pytest.fail("invalid path admitted")
    _clean(repo)


@pytest.mark.parametrize(
    "case",
    [
        "symlink",
        "ancestor",
        "nested",
        "fifo",
        "conflict",
        "skip",
        "submodule",
        "lock",
        "sparse",
        "alternate",
        "include",
        "autocrlf",
        "missing-index",
        "invalid-head",
        "unborn",
    ],
)
def test_unsupported_checkout_fails_closed(repo, case):
    target = repo / "app.py"
    if case == "symlink":
        target.unlink()
        target.symlink_to("run.sh")
    elif case == "ancestor":
        (repo / "nested").rename(repo / "elsewhere")
        (repo / "nested").symlink_to("elsewhere")
    elif case == "nested":
        _git(repo / "nested", "init", "--template=")
    elif case == "fifo":
        target.unlink()
        os.mkfifo(target)
    elif case == "conflict":
        oid = _git(repo, "rev-parse", "HEAD:app.py")
        _git(repo, "update-index", "--force-remove", "app.py")
        subprocess.run(
            ["git", "-C", str(repo), "update-index", "--index-info"],
            input=f"100644 {oid} 2\tapp.py\n".encode(),
            check=True,
            timeout=10,
        )
    elif case == "skip":
        _git(repo, "update-index", "--skip-worktree", "same.py")
    elif case == "submodule":
        _git(repo, "update-index", "--add", "--cacheinfo", "160000," + "1" * 40 + ",module")
    elif case == "lock":
        (repo / ".git/index.lock").touch()
    elif case == "sparse":
        (repo / ".git/info").mkdir(exist_ok=True)
        (repo / ".git/info/sparse-checkout").touch()
    elif case == "alternate":
        (repo / ".git/objects/info/alternates").write_text("/unused\n")
    elif case == "include":
        _git(repo, "config", "include.path", "other")
    elif case == "autocrlf":
        _git(repo, "config", "core.autocrlf", "true")
    elif case == "missing-index":
        (repo / ".git/index").unlink()
    elif case == "invalid-head":
        (repo / ".git/HEAD").write_text("broken\n")
    elif case == "unborn":
        (repo / ".git/HEAD").write_text("ref: refs/heads/unborn\n")
    with pytest.raises(RepositoryEvidenceError), capture_workspace(repo):
        pytest.fail("unsupported checkout admitted")
    _clean(repo)


def test_reverted_staging_and_disappeared_additions_are_clean(repo):
    (repo / "added.py").write_text("temporary")
    _git(repo, "add", ".")
    (repo / "added.py").unlink()
    (repo / "app.py").write_text("value = 1\n")
    with pytest.raises(WorkspaceError, match="No workspace changes"), capture_workspace(repo):
        pytest.fail("clean workspace admitted")


@pytest.mark.parametrize(
    "change", ["replace", "modified", "head", "index", "config", "object-store"]
)
def test_drift_between_capture_and_handoff(repo, change, monkeypatch):
    original = workspace._capture

    def race(*args):
        result = original(*args)
        if change == "replace":
            copy = repo / "replacement"
            copy.write_bytes((repo / "app.py").read_bytes())
            copy.replace(repo / "app.py")
        elif change == "modified":
            (repo / "app.py").write_text("changed")
        elif change == "head":
            _git(repo, "commit", "--allow-empty", "-qm", "move HEAD")
        elif change == "index":
            _git(repo, "add", "app.py")
        elif change == "config":
            _git(repo, "config", "user.name", "Other")
        else:
            (repo / ".git/objects").rename(repo / ".git/original")
            (repo / ".git/objects").mkdir()
        return result

    monkeypatch.setattr(workspace, "_capture", race)
    with pytest.raises(WorkspaceError, match="changed during capture"), capture_workspace(repo):
        pytest.fail("unstable range admitted")
    _clean(repo)


@pytest.mark.parametrize(
    "module,limit",
    [
        (workspace_files, "MAX_TOTAL_BYTES"),
        (workspace_files, "MAX_FILE_BYTES"),
        (workspace_files, "MAX_TREE_ENTRIES"),
        (workspace, "MAX_TREE_ENTRIES"),
        (workspace, "MAX_CHANGED_PATHS"),
        (workspace, "_CAPTURE_SECONDS"),
    ],
)
def test_capture_bounds(repo, monkeypatch, module, limit):
    monkeypatch.setattr(module, limit, 0)
    with pytest.raises(RepositoryEvidenceError), capture_workspace(repo):
        pytest.fail("over-budget capture")
    _clean(repo)


def test_no_source_filter_hook_or_caller_injection(repo, monkeypatch):
    marker = repo / "invoked"
    _git(repo, "config", "filter.custom.clean", f"touch '{marker}'")
    _git(repo, "config", "core.fsmonitor", str(repo / "forbidden"))
    (repo / ".gitattributes").write_text("*.py filter=custom\n")
    monkeypatch.setenv("GIT_DIR", "/does-not-exist")
    monkeypatch.setenv("GIT_INDEX_FILE", str(repo / "foreign-index"))
    monkeypatch.setenv("GIT_TRACE", str(marker))
    with (
        pytest.raises(WorkspaceError, match="transformations"),
        capture_workspace(repo, include_untracked=(".gitattributes",)),
    ):
        pytest.fail("filter-dependent content admitted")
    assert not marker.exists() and not (repo / "foreign-index").exists()
    _clean(repo)


def test_binary_attributes_are_revision_specific(repo):
    (repo / ".gitattributes").write_text("app.py binary\n")
    with capture_workspace(repo, include_untracked=(".gitattributes",)) as snapshot:
        reader = GitRepositoryReader(snapshot.root, local_only=True)
        assert reader.binary_attributes(snapshot.base, ("app.py",)) == set()
        assert reader.binary_attributes(snapshot.head, ("app.py",)) == {"app.py"}


@pytest.mark.parametrize("override", ["diff", "-diff"])
def test_workspace_refuses_checkout_attribute_overrides(repo, override):
    info = repo / ".git/info"
    info.mkdir(exist_ok=True)
    (info / "attributes").write_text(f"app.py {override}\n")
    with pytest.raises(WorkspaceError, match="metadata"), capture_workspace(repo):
        pytest.fail("checkout attribute override admitted")
    _clean(repo)


@pytest.mark.parametrize("private_override", [False, True])
def test_workspace_evidence_resolves_attributes_from_each_frozen_tree(repo, private_override):
    """Unchanged blobs use the source alternate. Path policy must still follow each tree."""
    (repo / "requirements.txt").write_text("-r nested/first.in\n-r nested/second.in\n")
    (repo / "nested/first.in").write_text("firstsentinel==1.0\n")
    (repo / "nested/second.in").write_text("secondsentinel==1.0\n")
    attributes = repo / "nested/.gitattributes"
    attributes.write_text("first.in -diff\nopaque.py binary\n")
    for name in ("opaque.py", "visible.py"):
        (repo / "nested" / name).write_text("value = 42\n")
    _git(repo, "add", "requirements.txt", "nested")
    _git(repo, "commit", "-qm", "base path policy")
    attributes.write_text("second.in -diff\nvisible.py binary\n")
    with capture_workspace(repo) as snapshot:
        reader = GitRepositoryReader(snapshot.root, local_only=True)
        visible, opaque = "nested/visible.py", "nested/opaque.py"
        paths = (visible, opaque)
        blob = _git(repo, "rev-parse", "HEAD:nested/visible.py")
        assert blob == _git(repo, "rev-parse", "HEAD:nested/opaque.py")
        assert not (snapshot.root / ".git/objects" / blob[:2] / blob[2:]).exists()
        info = (snapshot.root if private_override else repo) / ".git/info"
        info.mkdir(exist_ok=True)
        (info / "attributes").write_text("nested/*.in diff\nnested/*.py -diff\n")
        attributes.write_text("*.in diff\n*.py -diff\n")
        for ref, role, allowed, denied, included, excluded in (
            (snapshot.base, RefRole.BASE, visible, opaque, "secondsentinel", "firstsentinel"),
            (snapshot.head, RefRole.HEAD, opaque, visible, "firstsentinel", "secondsentinel"),
        ):
            assert reader.binary_attributes(ref, paths) == {denied}
            records, diagnostics = collect_ref_facts(reader, ref, role, changed_paths=[])
            assert included in str(records) and excluded not in str(records)
            assert "binary source" in str(diagnostics)
            session = SourceReadSession(snapshot.root, ref, {p: ((1, 1),) for p in paths})
            assert session.read(allowed).metadata is not None
            assert session.read(denied).reason == "invalid-source"
        if private_override:
            with pytest.raises(WorkspaceError, match="inputs changed"):
                snapshot.verify()
        else:
            snapshot.verify()
    _clean(repo)


def test_workspace_attributes_cannot_fetch_a_missing_alternate_tree(repo, monkeypatch):
    with capture_workspace(repo) as snapshot:
        reader = GitRepositoryReader(snapshot.root)
        git_environment = repository._git_environment
        monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "https")
        monkeypatch.setenv("GIT_NO_LAZY_FETCH", "0")

        def offline(*, local_only=False):
            env = git_environment(local_only=local_only)
            assert env["GIT_ALLOW_PROTOCOL"] == "" and env["GIT_NO_LAZY_FETCH"] == "1"
            return env

        monkeypatch.setattr(repository, "_git_environment", offline)
        assert not reader.binary_attributes(snapshot.base, ("app.py",))
        (snapshot.root / ".git/objects/info/alternates").unlink()
        with pytest.raises(RepositoryEvidenceError, match="immutable Git attributes"):
            reader.binary_attributes(snapshot.base, ("app.py",))
    _clean(repo)


def test_attribute_arguments_count_shared_ancestors_once_in_bytes(repo, monkeypatch):
    reader = GitRepositoryReader(repo)
    ref = _git(repo, "rev-parse", "HEAD")
    paths = ("nested/é/a.py", "nested/é/b.py")
    limit = len(".gitattributes\0nested/.gitattributes\0nested/é/.gitattributes\0".encode())
    monkeypatch.setattr(repository, "_MAX_ATTRIBUTE_ARGUMENT_BYTES", limit)
    assert reader.binary_attributes(ref, paths) == set()
    monkeypatch.setattr(repository, "_MAX_ATTRIBUTE_ARGUMENT_BYTES", limit - 1)
    with pytest.raises(RepositoryEvidenceError, match="argument limit"):
        reader.binary_attributes(ref, paths)


@pytest.mark.parametrize("directory", ["", "nested/"])
def test_missing_attribute_blob_cannot_reclassify_frozen_source(repo, directory):
    name = "nested/original.py"
    policy = directory + ".gitattributes"
    (repo / policy).write_text("*.py -diff\n")
    _git(repo, "add", policy)
    _git(repo, "commit", "-qm", "restrict source")
    oid = _git(repo, "rev-parse", "HEAD:" + policy)
    with capture_workspace(repo) as snapshot:
        reader = GitRepositoryReader(snapshot.root, local_only=True)
        assert reader.binary_attributes(snapshot.head, (name,)) == {name}
        (repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
        with pytest.raises(RepositoryEvidenceError, match="immutable Git attributes"):
            reader.binary_attributes(snapshot.head, (name,))
        session = SourceReadSession(snapshot.root, snapshot.head, {name: ((1, 1),)})
        assert session.read(name).reason == "unavailable"
    _clean(repo)


def test_consumer_interruption_releases_lock_and_removes_private_files(repo):
    with pytest.raises(KeyboardInterrupt), capture_workspace(repo) as snapshot:
        raise KeyboardInterrupt
    assert not snapshot.root.exists()
    with capture_workspace(repo) as retry:
        assert retry.changed == ("app.py",)
    _clean(repo)


def test_rejects_non_repository_before_creating_a_lock(tmp_path):
    with (
        pytest.raises(RepositoryEvidenceError, match="direct Git directory"),
        capture_workspace(tmp_path),
    ):
        pytest.fail("not a Git repository")
    assert not list(tmp_path.iterdir())


def test_workspace_ignore_case_matches_direct_config(repo):
    _git(repo, "config", "core.ignorecase", "true")
    (repo / "Private.py").write_text("omitted")
    with (
        pytest.raises(WorkspaceError, match="ignored"),
        capture_workspace(repo, include_untracked=("Private.py",)),
    ):
        pytest.fail("case-insensitive ignore was lost")


def test_missing_blob_cannot_be_repaired_from_live_source(repo):
    oid = _git(repo, "rev-parse", "HEAD:app.py")
    (repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
    with pytest.raises(WorkspaceError, match="available locally"), capture_workspace(repo):
        pytest.fail("incomplete object store")
    _clean(repo)


def test_same_content_index_replacement_aborts_capture(repo, monkeypatch):
    original = workspace._capture

    def race(*args):
        snapshot = original(*args)
        index = repo / ".git/index"
        replacement = index.with_suffix(".new")
        replacement.write_bytes(index.read_bytes())
        replacement.replace(index)
        return snapshot

    monkeypatch.setattr(workspace, "_capture", race)
    with pytest.raises(WorkspaceError, match="Git inputs changed"), capture_workspace(repo):
        pytest.fail("index replacement")
    _clean(repo)


def test_captured_content_limits_include_deleted_and_empty_paths(repo, monkeypatch):
    (repo / "empty").touch()
    (repo / "run.sh").unlink()
    (repo / ".gitignore").unlink()
    _git(repo, "config", "core.autocrlf", "false")
    with capture_workspace(repo, include_untracked=("empty",)) as snapshot:
        assert _git(snapshot.root, "cat-file", "-s", "HEAD:empty") == "0"
    (repo / "app.py").write_text("value = 1\n")
    monkeypatch.setattr(workspace, "MAX_CHANGED_PATHS", 1)
    with pytest.raises(WorkspaceError, match="changed path"), capture_workspace(repo):
        pytest.fail("deletion-only bound")


def test_duplicate_inventory_and_malformed_paths_are_rejected():
    record = b"H 100644 " + b"1" * 40 + b" 0\tapp.py\0"
    with pytest.raises(WorkspaceError, match="Duplicate"):
        workspace._inventory(record * 2, workspace._INDEX)
    with pytest.raises(WorkspaceError, match="conflict-free"):
        workspace._inventory(record[:-1], workspace._INDEX)


def test_alternate_path_cannot_contain_a_second_object_store(repo):
    invalid = repo.rename(repo.with_name("source\nsecond"))
    with pytest.raises(WorkspaceError, match="object directory"), capture_workspace(invalid):
        pytest.fail("ambiguous alternate")
    _clean(invalid)


def test_termination_unwinds_the_private_range_and_restores_handlers(repo):
    import signal

    from ocr_toolkit.review_signals import ReviewRunnerError

    previous = signal.getsignal(signal.SIGTERM)
    if previous != signal.SIG_DFL:
        pytest.skip("The host owns SIGTERM")
    with pytest.raises(ReviewRunnerError, match="interrupted"), capture_workspace(repo) as snapshot:
        signal.raise_signal(signal.SIGTERM)
    assert signal.getsignal(signal.SIGTERM) == previous
    assert not snapshot.root.exists()
    _clean(repo)


def test_packed_branch_cannot_resolve_to_two_commits(repo):
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "pack-refs", "--all")
    with (repo / ".git/packed-refs").open("a") as stream:
        stream.write(f"{base} refs/heads/main\n")
    with pytest.raises(WorkspaceError, match="Ambiguous"), capture_workspace(repo):
        pytest.fail("duplicate branch admitted")
    _clean(repo)


@pytest.mark.parametrize("command", ["check-attr", "commit-tree"])
def test_malformed_private_git_response_not_handed_off(repo, monkeypatch, command):
    original = workspace._Git.output

    def incomplete(self, *args):
        data = original(self, *args)
        if args[0] == command:
            return data[:2]
        return data

    monkeypatch.setattr(workspace._Git, "output", incomplete)
    with pytest.raises(WorkspaceError, match=r"attributes|commit"), capture_workspace(repo):
        pytest.fail("malformed response")
    _clean(repo)


def test_detects_transient_disappearance_between_file_checks(repo, monkeypatch):
    original = workspace_files._read_input

    def disappear(directory, path, **kwargs):
        if path.name == "app.py":
            return None
        return original(directory, path, **kwargs)

    monkeypatch.setattr(workspace_files, "_read_input", disappear)
    with pytest.raises(WorkspaceError, match="disappeared"), capture_workspace(repo):
        pytest.fail("missing file became a deletion")
    _clean(repo)


def test_replaced_admin_directory_during_lock_acquisition(repo, monkeypatch):
    from contextlib import contextmanager

    lock = workspace.locked_review_run

    @contextmanager
    def race(artifacts):
        with lock(artifacts):
            (repo / ".git").rename(repo / "original")
            (repo / ".git/ocr-toolkit").mkdir(parents=True, mode=0o700)
            yield

    monkeypatch.setattr(workspace, "locked_review_run", race)
    with pytest.raises(WorkspaceError, match="lock acquisition"), capture_workspace(repo):
        pytest.fail("replaced admin directory accepted")
    assert not list((repo / ".git/ocr-toolkit").iterdir())


def _hold_workspace(root, connection):
    with capture_workspace(root) as snapshot:
        connection.send(snapshot.root)
        connection.poll(30)


def test_killed_workspace_recovered_only_under_lock(repo):
    import multiprocessing
    import signal

    ctx = multiprocessing.get_context("spawn")
    reader, writer = ctx.Pipe()
    process = ctx.Process(target=_hold_workspace, args=(repo, writer))
    before = _source_state(repo)
    with reader, writer:
        process.start()
        try:
            assert reader.poll(15)
            view = reader.recv()
            assert (view / ".git/index").is_file()
            with pytest.raises(ReviewRunBusy), capture_workspace(repo):
                pytest.fail("active workspace reclaimed")
        finally:
            process.kill()
            process.join(10)
        assert process.exitcode == -signal.SIGKILL
        process.close()
    assert view.exists()
    artifacts = repository_artifacts(repo).directory
    unrelated = artifacts / ("workspace-" + "0" * 32)
    unrelated.mkdir(mode=0o700)
    (unrelated / "keep").write_text("mine")
    private_home = view.parent / "ocr-toolkit-session-fixture"
    private_home.mkdir()
    (private_home / "outside").symlink_to(unrelated, target_is_directory=True)
    with capture_workspace(repo) as retry:
        assert retry.root != view and not view.parent.exists()
        assert _git(retry.root, "show", "HEAD:app.py") == "value = 2"
    assert (unrelated / "keep").read_text() == "mine"
    assert not (artifacts / ".workspace-lease").exists()
    assert _source_state(repo) == before


def test_live_lease_survives_review_lock_replacement(repo):
    with capture_workspace(repo) as active:
        repository_artifacts(repo).review_run_lock.unlink()
        with pytest.raises(ReviewRunBusy, match="still in use"), capture_workspace(repo):
            pytest.fail("active snapshot removed")
        assert _git(active.root, "rev-parse", "HEAD") == active.head
    _clean(repo)


@pytest.fixture
def abandoned(repo, monkeypatch):
    from ocr_toolkit.evidence import workspace_session

    with monkeypatch.context() as patch:
        patch.setattr(workspace_session, "_remove", lambda *_: None)
        with capture_workspace(repo) as snapshot:
            view = snapshot.root
    return view


@pytest.mark.parametrize(
    "change",
    [
        "lease",
        "marker",
        "hardlink",
        "permissions",
        "malformed",
        "parent",
        "moved",
        "replaced",
        "admin",
        "missing",
        "symlink",
        "unregistered",
        "size",
    ],
)
def test_ambiguous_workspace_preserved(repo, abandoned, change):
    container = abandoned
    lease = container.parent.parent / ".workspace-lease"
    admin = container / ".git"
    marker = admin / ".owner"
    protected = abandoned / "keep"
    protected.write_text("unrelated")
    if change == "lease":
        lease.unlink()
        lease.symlink_to(marker)
    elif change == "marker":
        marker.rename(container / "old")
        marker.write_bytes(lease.read_bytes())
    elif change == "hardlink":
        (container / "other").hardlink_to(lease)
    elif change == "permissions":
        lease.chmod(0o644)
    elif change == "malformed":
        lease.write_bytes(b"workspace-v2 ../other 1:2 2:3 3:4 4:5\n")
    elif change == "parent":
        fields = lease.read_bytes().split()
        fields[2] = b"0:0"
        lease.write_bytes(b" ".join(fields) + b"\n")
    elif change == "moved":
        protected = container.rename(container.parent / "moved") / "keep"
    elif change == "replaced":
        protected = container.rename(container.parent / "moved") / "keep"
        container.mkdir(mode=0o700)
    elif change in ("admin", "missing"):
        admin.rename(container / "other")
        if change == "admin":
            admin.mkdir(mode=0o700)
    elif change == "symlink":
        admin.rename(container / "other")
        admin.symlink_to(container / "other", target_is_directory=True)
    elif change == "unregistered":
        marker.unlink()
    elif change == "size":
        lease.write_bytes(b"x" * 257)
    with pytest.raises((WorkspaceError, OSError)), capture_workspace(repo):
        pytest.fail("ownership failure ignored")
    assert protected.read_text() == "unrelated"
    assert os.path.lexists(lease)


@pytest.mark.parametrize("stage", ["tree", "marker", "view", "container", "registration"])
def test_resume_interrupted_workspace_cleanup(repo, abandoned, stage, monkeypatch):
    from ocr_toolkit.evidence import workspace_session

    # Interrupt the real deletion sequence. Git and the host may also have
    # written private HOME files before the ownership marker is removed.
    stop_after = {
        "tree": "refs",
        "marker": ".owner",
        "view": ".git",
        "container": "repository",
        "registration": abandoned.parent.name,
    }[stage]
    discard = workspace_session._discard_empty
    marker = workspace_session._discard_marker

    def remove_directory(parent, name, fd):
        discard(parent, name, fd)
        if name == stop_after:
            raise InterruptedError

    def remove_marker(parent, fd):
        marker(parent, fd)
        if stop_after == ".owner":
            raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(workspace_session, "_discard_empty", remove_directory)
        patch.setattr(workspace_session, "_discard_marker", remove_marker)
        with pytest.raises(InterruptedError), capture_workspace(repo):
            pytest.fail("cleanup was not interrupted")
    assert (abandoned.parent.parent / ".workspace-lease").exists()
    with capture_workspace(repo) as retry:
        assert retry.root.exists() and not abandoned.exists()
    _clean(repo)


def test_shared_workspace_directory_blocks_recovery(repo, abandoned):
    abandoned.chmod(0o755)
    with pytest.raises(WorkspaceError, match="ownership"), capture_workspace(repo):
        pytest.fail("unprotected directory accepted")
    assert (abandoned / ".git/index").is_file()


def test_short_workspace_registration_rolls_back_empty_directories(repo, monkeypatch):
    from ocr_toolkit.evidence import workspace_session

    original = workspace_session.os.write

    def short(fd, data):
        if data.startswith(b"workspace-v2 "):
            return original(fd, data[:3])
        return original(fd, data)

    monkeypatch.setattr(workspace_session.os, "write", short)
    with pytest.raises(WorkspaceError, match="register"), capture_workspace(repo):
        pytest.fail("partial ownership record used")
    _clean(repo)
    assert not (repository_artifacts(repo).directory / ".workspace-lease").exists()


@pytest.mark.parametrize("limit", ["_MAX_DEPTH", "_MAX_ENTRIES"])
def test_bounded_cleanup_keeps_lease_for_retry(repo, abandoned, monkeypatch, limit):
    from ocr_toolkit.evidence import workspace_session

    with monkeypatch.context() as patch:
        patch.setattr(workspace_session, limit, 0)
        with pytest.raises(WorkspaceError), capture_workspace(repo):
            pytest.fail("unbounded cleanup")
    assert (abandoned / ".git/.owner").samefile(abandoned.parent.parent / ".workspace-lease")
    with capture_workspace(repo):
        assert not abandoned.exists()
    _clean(repo)


def test_missing_private_index_refuses_capture(repo, monkeypatch):
    original = workspace._read_input

    def missing(directory, name, **kwargs):
        if name.name == "index" and os.path.samefile(directory, repo / ".git") is False:
            return None
        return original(directory, name, **kwargs)

    monkeypatch.setattr(workspace, "_read_input", missing)
    with pytest.raises(WorkspaceError, match="Missing workspace index"), capture_workspace(repo):
        pytest.fail("missing private index accepted")
    _clean(repo)


def test_explicit_ignore_policy_is_not_read_as_a_candidate(repo, monkeypatch):
    (repo / "nested/.gitignore").write_text(".gitignore\n")
    monkeypatch.setattr(
        workspace_files, "_read_input", lambda *a, **k: pytest.fail("read before selection")
    )
    with (
        pytest.raises(WorkspaceError, match="ignore rules"),
        capture_workspace(repo, include_untracked=("nested/.gitignore",)),
    ):
        pytest.fail("self-excluding candidate")


def test_capture_checks_original_pin_inside_descriptor(repo, monkeypatch):
    original = workspace_files._read_input

    def transient(directory, path, **options):
        if path.name != "app.py":
            return original(directory, path, **options)
        # Present another regular file of the same size between the name checks.
        return original(directory, path.with_name("same.py"), **options)

    monkeypatch.setattr(workspace_files, "_read_input", transient)
    with pytest.raises(RepositoryEvidenceError, match="changed"), capture_workspace(repo):
        pytest.fail("substituted file")


@pytest.mark.parametrize("kind", ["symlink", "directory"])
def test_nonregular_attribute_entry_does_not_replace_root_policy(repo, kind):
    (repo / ".gitattributes").write_text("*.py -diff\n")
    policy = repo / "nested/.gitattributes"
    if kind == "symlink":
        policy.symlink_to("*.py diff")
    else:
        policy.mkdir()
        (policy / "other").write_text("*.py diff\n")
    _git(repo, "add", ".gitattributes", "nested/.gitattributes")
    _git(repo, "commit", "-qm", "nonregular nested attribute entry")
    reader = GitRepositoryReader(repo, local_only=True)
    ref = _git(repo, "rev-parse", "HEAD")
    if kind == "symlink":
        with pytest.raises(RepositoryEvidenceError, match="immutable Git attributes"):
            reader.binary_attributes(ref, ("nested/original.py",))
    else:
        assert reader.binary_attributes(ref, ("nested/original.py",)) == {"nested/original.py"}
