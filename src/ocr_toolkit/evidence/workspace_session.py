"""Recover only the registered private workspace under the source review lock."""

from __future__ import annotations

import os
import re
import secrets
import stat
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path

from ocr_toolkit.common.filesystem import open_private_parent_directory, same_file_identity
from ocr_toolkit.evidence.artifacts import ReviewRunBusy
from ocr_toolkit.evidence.workspace_files import WorkspaceError
from ocr_toolkit.review_signals import (
    _block_termination_signals,
    _install_termination_handlers,
    _restore_signal_mask,
    _restore_termination_handlers,
)

_LEASE = ".workspace-lease"
_MARKER = ".owner"
_ADMIN = ".git"
_MAX_ENTRIES = 200_000
_MAX_DEPTH = 96
_DIRECTORY = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
_RECORD = re.compile(rb"workspace-v1 (workspace-[a-f0-9]{32}) ([0-9: ]{1,160})\n")
_INVALID = "Cannot verify private workspace ownership"


def _identity(fd: int) -> str:
    info = os.fstat(fd)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise WorkspaceError(_INVALID)
    return f"{info.st_dev}:{info.st_ino}"


def _check_name(parent: int, name: str, fd: int) -> None:
    if not same_file_identity(os.fstat(fd), os.stat(name, dir_fd=parent, follow_symlinks=False)):
        raise WorkspaceError(_INVALID)


def _lock(fd: int) -> None:
    try:
        flock(fd, LOCK_EX | LOCK_NB)
    except BlockingIOError as exc:
        raise ReviewRunBusy("A private workspace is still in use") from exc


def _discard_empty(parent: int, name: str, fd: int) -> None:
    _check_name(parent, name, fd)
    os.rmdir(name, dir_fd=parent)


def _discard_marker(container: int, lease: int) -> None:
    _check_name(container, _MARKER, lease)
    os.unlink(_MARKER, dir_fd=container)


def _register(parent: int, name: str, stack: ExitStack, rollback: ExitStack) -> int:
    # Publish one hard link after writing the entire lease. No workspace data
    # is written until this succeeds. Both names must identify the same inode.
    os.mkdir(name, 0o700, dir_fd=parent)
    container = os.open(name, _DIRECTORY, dir_fd=parent)
    stack.callback(os.close, container)
    rollback.callback(_discard_empty, parent, name, container)
    os.mkdir(_ADMIN, 0o700, dir_fd=container)
    admin = os.open(_ADMIN, _DIRECTORY, dir_fd=container)
    stack.callback(os.close, admin)
    rollback.callback(_discard_empty, container, _ADMIN, admin)
    lease = os.open(_MARKER, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600, dir_fd=admin)
    stack.callback(os.close, lease)
    rollback.callback(_discard_marker, admin, lease)
    _lock(lease)
    record = f"workspace-v1 {name} {_identity(parent)} {_identity(container)} {_identity(admin)}\n"
    if os.write(lease, record.encode("ascii")) != len(record):
        raise WorkspaceError("Cannot register private workspace")
    os.link(_MARKER, _LEASE, src_dir_fd=admin, dst_dir_fd=parent, follow_symlinks=False)
    rollback.pop_all()
    return lease


def _remove(parent: int, lease: int) -> None:
    info = os.fstat(lease)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o600
        or info.st_nlink not in (1, 2)
        or info.st_size > 256
    ):
        raise WorkspaceError(_INVALID)
    _check_name(parent, _LEASE, lease)
    match = _RECORD.fullmatch(os.pread(lease, 257, 0))
    if not match:
        raise WorkspaceError(_INVALID)
    name = match[1].decode("ascii")
    identities = match[2].decode("ascii").split(" ")
    if len(identities) != 3 or identities[0] != _identity(parent):
        raise WorkspaceError(_INVALID)
    try:
        container = os.open(name, _DIRECTORY, dir_fd=parent)
    except FileNotFoundError:
        # A kill between rmdir and unlink leaves just the registration.
        if info.st_nlink != 1:
            raise WorkspaceError(_INVALID) from None
    else:
        try:
            if _identity(container) != identities[1]:
                raise WorkspaceError(_INVALID)
            _remove_view(container, identities[2], lease, info.st_nlink == 2)
            # If interrupted after marker removal, only an empty, still
            # matching container can be removed. Never recurse here.
            _discard_empty(parent, name, container)
        finally:
            os.close(container)
    _check_name(parent, _LEASE, lease)
    os.unlink(_LEASE, dir_fd=parent)


def _remove_view(container: int, identity: str, lease: int, registered: bool) -> None:
    try:
        admin = os.open(_ADMIN, _DIRECTORY, dir_fd=container)
    except FileNotFoundError:
        if registered:
            raise WorkspaceError(_INVALID) from None
        return
    try:
        if _identity(admin) != identity:
            raise WorkspaceError(_INVALID)
        if registered:
            _check_name(admin, _MARKER, lease)
            _clear_contents(container, admin)
            _discard_marker(admin, lease)
        _discard_empty(container, _ADMIN, admin)
    finally:
        os.close(admin)


def _clear_contents(container: int, admin: int) -> None:
    # Pin every directory before descending. Keep the two lease names
    # until all captured files are gone, even after interrupted recovery.
    device = os.fstat(container).st_dev
    deadline = time.monotonic() + 60
    remaining = _MAX_ENTRIES

    def clear(parent: int, depth: int, keep: str | None = None) -> None:
        nonlocal remaining
        if depth > _MAX_DEPTH or os.fstat(parent).st_dev != device:
            raise WorkspaceError(_INVALID)
        with os.scandir(parent) as entries:
            for entry in entries:
                if entry.name == keep:
                    continue
                if not remaining or time.monotonic() >= deadline:
                    raise WorkspaceError("Workspace cleanup limit exceeded")
                remaining -= 1
                if not entry.is_dir(follow_symlinks=False):
                    os.unlink(entry.name, dir_fd=parent)
                    continue
                child = os.open(entry.name, _DIRECTORY, dir_fd=parent)
                try:
                    clear(child, depth + 1)
                    _discard_empty(parent, entry.name, child)
                finally:
                    os.close(child)

    clear(container, 0, _ADMIN)
    clear(admin, 0, _MARKER)


def _recover(parent: int) -> None:
    try:
        previous = os.open(_LEASE, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
    except FileNotFoundError:
        return
    try:
        _lock(previous)
        _remove(parent, previous)
    finally:
        os.close(previous)


@contextmanager
def workspace_session(directory: Path) -> Iterator[Path]:
    """Own a single checkout from registration through normal or crash cleanup."""
    handlers = _install_termination_handlers()
    mask = None
    try:
        with ExitStack() as stack:
            parent, _ = open_private_parent_directory(directory / _LEASE, create=False)
            stack.callback(os.close, parent)
            _recover(parent)
            name = "workspace-" + secrets.token_hex(16)
            with ExitStack() as rollback:
                lease = _register(parent, name, stack, rollback)
            try:
                yield directory / name
            finally:
                mask = _block_termination_signals()
                _remove(parent, lease)
    finally:
        _restore_termination_handlers(handlers)
        _restore_signal_mask(mask)
