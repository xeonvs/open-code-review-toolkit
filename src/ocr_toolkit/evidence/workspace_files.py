"""Bounded acquisition of a fixed set of worktree paths."""

from __future__ import annotations

import os
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path

from ocr_toolkit.evidence.budgets import MAX_TREE_ENTRIES
from ocr_toolkit.evidence.gitlink_projection import _read_input
from ocr_toolkit.evidence.repository import RepositoryEvidenceError, normalize_repo_path

MAX_FILE_BYTES = 16_000_000
MAX_TOTAL_BYTES = 128_000_000
MAX_EXPLICIT = 128


class WorkspaceError(RepositoryEvidenceError):
    """The worktree cannot be represented as a stable private Git range."""


def checked_path(raw: bytes) -> Path:
    try:
        name = normalize_repo_path(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise WorkspaceError("Workspace paths must be UTF-8") from exc
    path = Path(name)
    if (
        len(raw) > 4096
        or len(path.parts) > 64
        or any(part.casefold() == ".git" for part in path.parts)
    ):
        raise WorkspaceError("Unsupported workspace path")
    return path


def explicit_paths(names: tuple[str, ...]) -> set[Path]:
    if len(names) > MAX_EXPLICIT:
        raise WorkspaceError("Too many explicit workspace files")
    paths = set()
    for name in names:
        if name.startswith(":") or any(c in name for c in "*?[]"):
            raise WorkspaceError("Explicit workspace paths must be literal files")
        path = checked_path(os.fsencode(name))
        if path in paths:
            raise WorkspaceError("Duplicate explicit workspace path")
        paths.add(path)
    return paths


def remaining(deadline: float) -> float:
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise WorkspaceError("Workspace capture deadline exceeded")
    return seconds


@dataclass(frozen=True, slots=True)
class Stamp:
    device: int
    inode: int
    mode: int
    size: int
    modified: int
    changed: int

    @classmethod
    def from_stat(cls, info: os.stat_result) -> Stamp:
        return cls(
            info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns
        )


def _stamp(directory: int, path: Path) -> Stamp | None:
    parent = os.dup(directory)
    try:
        try:
            for part in path.parts[:-1]:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                os.close(parent)
                parent = child
                try:
                    os.stat(".git", dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise WorkspaceError("Nested Git repositories cannot be captured")
            info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode):
            raise WorkspaceError("Workspace capture requires regular files")
        return Stamp.from_stat(info)
    finally:
        os.close(parent)


@dataclass(slots=True)
class WorkspaceFiles:
    """Pin all names before reading content and check them again after Git writes."""

    directory: int
    deadline: float
    stamps: dict[Path, Stamp | None] = field(default_factory=dict)
    total: int = 0

    def pin(self, path: Path) -> None:
        remaining(self.deadline)
        if path in self.stamps:
            return
        if len(self.stamps) >= MAX_TREE_ENTRIES:
            raise WorkspaceError("Workspace path limit exceeded")
        stamp = _stamp(self.directory, path)
        if stamp is not None:
            self.total += stamp.size
            if stamp.size > MAX_FILE_BYTES or self.total > MAX_TOTAL_BYTES:
                raise WorkspaceError("Workspace byte limit exceeded")
        self.stamps[path] = stamp

    def check(self, path: Path) -> None:
        remaining(self.deadline)
        if _stamp(self.directory, path) != self.stamps[path]:
            raise WorkspaceError("Workspace input changed during capture")

    def read(self, path: Path) -> bytes | None:
        stamp = self.stamps[path]
        if stamp is None:
            return None
        self.check(path)
        data = _read_input(
            self.directory,
            path,
            limit=stamp.size,
            matches=lambda info: Stamp.from_stat(info) == stamp,
        )
        self.check(path)
        if data is None or len(data) != stamp.size:
            raise WorkspaceError("Workspace input disappeared during capture")
        return data

    def verify(self) -> None:
        for path in self.stamps:
            self.check(path)
