"""Capture final working contents into a disposable, detached Git range."""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from ocr_toolkit.common.git import read_only_git_prefix
from ocr_toolkit.evidence.artifacts import (
    locked_review_run,
    repository_artifacts,
    write_private_bytes,
)
from ocr_toolkit.evidence.budgets import MAX_CHANGED_PATHS, MAX_TREE_ENTRIES
from ocr_toolkit.evidence.gitlink_projection import (
    _direct_git_input,
    _direct_ignore_case,
    _read_git_output,
    _read_input,
    _validate_direct_git_store,
)
from ocr_toolkit.evidence.workspace_files import (
    WorkspaceError,
    WorkspaceFiles,
    checked_path,
    explicit_paths,
    remaining,
)
from ocr_toolkit.evidence.workspace_session import workspace_session

_CAPTURE_SECONDS = 60
_METADATA_LIMIT = 16_000_000
_OID = re.compile(rb"[0-9a-f]{40}")
_INDEX = re.compile(rb"H (100644|100755) [0-9a-f]{40} 0")
_TREE = re.compile(rb"(100644|100755) blob ([0-9a-f]{40})")
_CONFIG = b"""[core]
    bare = false
    hooksPath = /dev/null
    attributesFile = /dev/null
    excludesFile = /dev/null
    useReplaceRefs = false
    autocrlf = false
"""


@dataclass(frozen=True, slots=True)
class WorkspaceRange:
    root: Path
    base: str
    head: str
    changed: tuple[str, ...]
    included: tuple[str, ...]
    source: Path
    object_store: tuple[int, int]
    config: bytes
    index_digest: bytes
    search_path: str

    def verify(self) -> None:
        """Check the private range and its sole read-only object source."""
        with _direct_git_input(self.source) as (_, source):
            objects = _validate_direct_git_store(source)
            if (objects.st_dev, objects.st_ino) != self.object_store:
                raise WorkspaceError("Workspace object store changed")
        with _direct_git_input(self.root) as (directory, git):
            index = _read_input(git, Path("index"), limit=_METADATA_LIMIT)
            if (
                not index
                or hashlib.sha256(index).digest() != self.index_digest
                or _read_input(git, Path("HEAD")) != (self.head + "\n").encode()
                or _read_input(git, Path("config")) != self.config
                or _read_input(git, Path("objects/info/alternates"))
                != os.fsencode(self.source / ".git/objects") + b"\n"
                or any(
                    _read_input(git, Path(path)) is not None
                    for path in (
                        "commondir",
                        "config.worktree",
                        "info/attributes",
                        "objects/info/http-alternates",
                    )
                )
                or _read_input(directory, Path(".opencodereview/rule.json")) is not None
            ):
                raise WorkspaceError("Workspace Git inputs changed")


def _identity(fd: int) -> tuple[int, int]:
    info = os.fstat(fd)
    return info.st_dev, info.st_ino


def _named_identity(git: int, name: str) -> tuple[int, int]:
    info = os.stat(name, dir_fd=git, follow_symlinks=False)
    return info.st_dev, info.st_ino


@dataclass(frozen=True, slots=True, repr=False)
class _Source:
    identities: tuple[tuple[int, int], ...]
    object_store: tuple[int, int]
    base: bytes
    index: bytes
    config: bytes
    exclude: bytes | None
    head: bytes


def _source(directory: int, git: int) -> _Source:
    objects = _validate_direct_git_store(git)
    for name in (
        "commondir",
        "config.worktree",
        "info/sparse-checkout",
        "info/attributes",
        "index.lock",
    ):
        if _read_input(git, Path(name)) is not None:
            raise WorkspaceError("Unsupported Git metadata or active index update")
    head = _read_input(git, Path("HEAD")) or b""
    base = head.rstrip(b"\n")
    if base.startswith(b"ref: refs/heads/"):
        ref = base[5:]
        raw = _read_input(git, checked_path(ref))
        if raw is None:
            packed = _read_input(git, Path("packed-refs"), limit=_METADATA_LIMIT) or b""
            for line in io.BytesIO(packed):
                if line[40:].rstrip(b"\n") == b" " + ref:
                    if raw is not None:
                        raise WorkspaceError("Ambiguous workspace HEAD")
                    raw = line[:40]
            if raw is None:
                raise WorkspaceError("Workspace requires a committed HEAD")
        base = raw.rstrip(b"\n")
    if not _OID.fullmatch(base):
        raise WorkspaceError("Unsupported workspace HEAD")
    index = _read_input(git, Path("index"), limit=_METADATA_LIMIT)
    if not index:
        raise WorkspaceError("Workspace requires a Git index")
    return _Source(
        (
            _identity(directory),
            _identity(git),
            _named_identity(git, "HEAD"),
            _named_identity(git, "index"),
        ),
        (objects.st_dev, objects.st_ino),
        base,
        index,
        _read_input(git, Path("config")) or b"",
        _read_input(git, Path("info/exclude")),
        head,
    )


@dataclass(slots=True)
class _Git:
    root: Path
    env: dict[str, str]
    deadline: float
    alternate: bytes
    source: Path
    config: bytes

    def output(self, *args: str) -> bytes:
        remaining(self.deadline)
        result = bytearray()
        _read_git_output(
            self.root,
            list(args),
            self.env,
            result.extend,
            _METADATA_LIMIT,
            acquisition_deadline=self.deadline,
        )
        return bytes(result)

    def silent(
        self,
        *args: str,
        data: bytes = b"",
        expected: int = 0,
        failure: str = "Git could not build the workspace range",
    ) -> None:
        result = subprocess.run(
            [*read_only_git_prefix(self.root), *args],
            env=self.env,
            input=data,
            timeout=remaining(self.deadline),
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if result.returncode != expected:
            raise WorkspaceError(failure)


def _prepare(root: Path, source: Path, pinned: _Source, deadline: float, search_path: str) -> _Git:
    store = os.fsencode(source / ".git/objects")
    if b"\n" in store or b"\r" in store:
        raise WorkspaceError("Unsupported workspace object directory")
    env = dict(
        PATH=search_path,
        HOME=str(root),
        GIT_CONFIG_SYSTEM=os.devnull,
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ATTR_NOSYSTEM="1",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        GIT_OPTIONAL_LOCKS="0",
        GIT_AUTHOR_NAME="Workspace",
        GIT_AUTHOR_EMAIL="workspace@example.invalid",
        GIT_COMMITTER_NAME="Workspace",
        GIT_COMMITTER_EMAIL="workspace@example.invalid",
        LC_ALL="C",
    )
    admin = root / ".git"
    (admin / "objects/info").mkdir(parents=True)
    (admin / "refs").mkdir()
    ignore_case = _direct_ignore_case(pinned.config, root, env, timeout=remaining(deadline))
    config = _CONFIG + b"    ignoreCase = " + ignore_case + b"\n"
    private = _Git(root, env, deadline, store + b"\n", source, config)
    write_private_bytes(admin / "config", config)
    write_private_bytes(admin / "objects/info/alternates", private.alternate)
    write_private_bytes(admin / "HEAD", pinned.base + b"\n")
    write_private_bytes(admin / "index", pinned.index)
    if pinned.exclude is not None:
        (admin / "info").mkdir()
        write_private_bytes(admin / "info/exclude", pinned.exclude)
    # Parse only the pinned bytes. Never load repository includes or filters.
    private.silent(
        "config",
        "--no-includes",
        "--file",
        "-",
        "--get-regexp",
        r"^(include(if)?\.|extensions\.|core\.(attributesfile|excludesfile|worktree|sparsecheckout)$)",
        data=pinned.config,
        expected=1,
        failure="Unsupported workspace Git configuration",
    )
    private.silent(
        "config",
        "--no-includes",
        "--file",
        "-",
        "--get-regexp",
        r"^core\.autocrlf$",
        r"!^(0|[Ff][Aa][Ll][Ss][Ee]|[Nn][Oo]|[Oo][Ff][Ff])$",
        data=pinned.config,
        expected=1,
        failure="Workspace Git line ending conversions are unsupported",
    )
    return private


def _inventory(data: bytes, pattern: re.Pattern[bytes]) -> dict[Path, tuple[bytes, ...]]:
    entries = {}
    start = 0
    while start < len(data):
        end = data.find(b"\0", start)
        info, _, raw = data[start:end].partition(b"\t")
        match = pattern.fullmatch(info)
        if end < 0 or not match or len(entries) >= MAX_TREE_ENTRIES:
            raise WorkspaceError(
                "Workspace requires a bounded, ordinary, conflict-free Git index and tree"
            )
        path = checked_path(raw)
        if path in entries:
            raise WorkspaceError("Duplicate workspace entry")
        entries[path] = match.groups()
        start = end + 1
    return entries


def _selection(
    private: _Git, files: WorkspaceFiles, explicit: set[Path]
) -> dict[Path, tuple[bytes, ...]]:
    indexed = _inventory(private.output("ls-files", "-v", "--stage", "--sparse", "-z"), _INDEX)
    # An untracked ignore file supplies its own exclusion policy. It cannot
    # also be a candidate whose contents must stay unread until selection.
    if any(path.name.casefold() == ".gitignore" for path in explicit):
        raise WorkspaceError("Explicit workspace paths cannot supply ignore rules")
    if explicit.intersection(indexed):
        raise WorkspaceError("Explicit workspace paths must be untracked")
    for path in indexed.keys() | explicit:
        files.pin(path)
    ignores = {parent / ".gitignore" for path in explicit for parent in path.parents}
    for path in ignores:
        files.pin(path)
        data = files.read(path)
        if data is not None:
            target = private.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            write_private_bytes(target, data)
    for path in explicit:
        if files.stamps[path] is None:
            raise WorkspaceError("Explicit workspace file is missing")
        private.silent(
            "check-ignore",
            "--no-index",
            "--quiet",
            "--",
            str(path),
            expected=1,
            failure="Explicit workspace file is ignored or its ignore status is unknown",
        )
    for path in ignores - indexed.keys() - explicit:
        (private.root / path).unlink(missing_ok=True)
    return indexed


def _check_attributes(private: _Git, ref: str, changed: tuple[str, ...]) -> None:
    attributes = ("filter", "working-tree-encoding", "ident", "text", "eol", "crlf")
    for start in range(0, len(changed), 16):
        batch = changed[start : start + 16]
        fields = private.output(
            "check-attr", f"--source={ref}", "-z", *attributes, "--", *batch
        ).split(b"\0")
        if len(fields) != 3 * len(batch) * len(attributes) + 1 or fields[-1]:
            raise WorkspaceError("Incomplete workspace attributes")
        for value in fields[2::3]:
            if value not in (b"unspecified", b"unset"):
                raise WorkspaceError("Workspace Git content transformations are unsupported")


def _capture(
    private: _Git, files: WorkspaceFiles, source: _Source, explicit: set[Path]
) -> WorkspaceRange:
    base = source.base.decode("ascii")
    original = _inventory(private.output("ls-tree", "-r", "-z", base), _TREE)
    indexed = _selection(private, files, explicit)
    admin = private.root / ".git"
    # Git can freshen the mtime of an existing loose object in an alternate
    # during a write. Disconnect it for *all* object creation, including
    # unchanged subtrees and mode-only changes. commit-tree needs the parent.
    parent = private.output("cat-file", "commit", base)
    alternate = admin / "objects/info/alternates"
    alternate.unlink()
    private.silent("hash-object", "-t", "commit", "-w", "--stdin", data=parent)
    # Discard the copied index, including its extensions and cached tree.
    (admin / "index").unlink()
    records = bytearray()
    changed = set(original) - indexed.keys() - explicit
    for path in sorted(indexed.keys() | explicit):
        data = files.read(path)
        stamp = files.stamps[path]
        if data is None or stamp is None:
            if path in original:
                changed.add(path)
            continue
        mode = b"100755" if stamp.mode & stat.S_IXUSR else b"100644"
        digest = hashlib.sha1(f"blob {len(data)}\0".encode(), usedforsecurity=False)
        digest.update(data)
        oid = digest.hexdigest().encode()
        if original.get(path) != (mode, oid):
            changed.add(path)
            if len(changed) > MAX_CHANGED_PATHS:
                raise WorkspaceError("Workspace changed path limit exceeded")
            private.silent("hash-object", "-w", "--no-filters", "--stdin", data=data)
        if path.name in (".gitignore", ".gitattributes"):
            target = private.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            write_private_bytes(target, data)
        records.extend(mode + b" " + oid + b"\t" + os.fsencode(path) + b"\0")
    if len(changed) > MAX_CHANGED_PATHS:
        raise WorkspaceError("Workspace changed path limit exceeded")
    if not changed:
        raise WorkspaceError("No workspace changes to review")
    private.silent("update-index", "-z", "--index-info", data=bytes(records))
    tree = private.output("write-tree", "--missing-ok").strip().decode("ascii")
    head = private.output("commit-tree", tree, "-p", base, "-m", "Workspace snapshot").strip()
    if not _OID.fullmatch(head):
        raise WorkspaceError("Invalid workspace commit")
    write_private_bytes(alternate, private.alternate)
    # Unchanged blobs reside in the original store. Prove local availability
    # of both trees before exposing the range, without walking commit history.
    private.silent(
        "rev-list",
        "--objects",
        "--missing=error",
        f"{base}^{{tree}}",
        tree,
        failure="Workspace Git objects must be available locally",
    )
    write_private_bytes(admin / "HEAD", head + b"\n")
    paths = tuple(sorted(map(str, changed)))
    for ref in (base, head.decode("ascii")):
        _check_attributes(private, ref, paths)
    with _direct_git_input(private.root) as (_, git):
        index = _read_input(git, Path("index"), limit=_METADATA_LIMIT)
    if not index:
        raise WorkspaceError("Missing workspace index")
    return WorkspaceRange(
        private.root,
        base,
        head.decode("ascii"),
        paths,
        tuple(sorted(map(str, explicit))),
        private.source,
        source.object_store,
        private.config,
        hashlib.sha256(index).digest(),
        private.env["PATH"],
    )


@contextmanager
def capture_workspace(
    root: Path, *, include_untracked: tuple[str, ...] = ()
) -> Iterator[WorkspaceRange]:
    """Hold the original review lock until the consumer releases the private range."""
    explicit = explicit_paths(include_untracked)
    git_path = shutil.which("git")
    if (
        not git_path
        or not os.path.isabs(git_path)
        or Path(git_path).resolve().is_relative_to(root.resolve())
    ):
        raise WorkspaceError("Workspace Git executable must be outside the source repository")
    # Relative search entries change meaning after chdir into the private view.
    # Keep absolute entries in operator order: Git and OCR can live in
    # different prefixes, both of which may also ship another OCR version.
    search_path = os.pathsep.join(
        entry
        for entry in os.environ.get("PATH", os.defpath).split(os.pathsep)
        if os.path.isabs(entry)
    )
    deadline = time.monotonic() + _CAPTURE_SECONDS
    with _direct_git_input(root) as (_, original):
        authority = _identity(original)
        artifacts = repository_artifacts(root)
    with locked_review_run(artifacts), _direct_git_input(artifacts.root) as (directory, git):
        if _identity(git) != authority:
            raise WorkspaceError("Workspace repository changed during lock acquisition")
        with workspace_session(artifacts.directory) as temporary:
            try:
                source = _source(directory, git)
                private = _prepare(temporary, artifacts.root, source, deadline, search_path)
                files = WorkspaceFiles(directory, deadline)
                snapshot = _capture(private, files, source, explicit)
                files.verify()
                with _direct_git_input(artifacts.root) as (current, admin):
                    if _source(current, admin) != source:
                        raise WorkspaceError("Workspace Git inputs changed during capture")
                remaining(deadline)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise WorkspaceError("Workspace capture could not finish safely") from exc
            yield snapshot
