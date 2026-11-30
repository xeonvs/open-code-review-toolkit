"""Closed private state for an opt-in local incremental review."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
from dataclasses import dataclass
from fcntl import LOCK_EX, flock
from pathlib import Path
from typing import Any

from ocr_toolkit.common.filesystem import fsync_directory, open_private_parent_directory
from ocr_toolkit.evidence.repository import normalize_repo_path
from ocr_toolkit.review_range import ReviewRange

CACHE_NAME = "incremental.json"
STATE_DIRECTORY = Path(".ocr-toolkit-state/incremental")
_KEY_NAME = ".identity-key"
_KEY_BYTES = 32
MAX_FILES = 256
MAX_STATE_BYTES = 2_000_000
MAX_FINDINGS = 512
MAX_FINDING_TEXT = 24_000
STATE_SCHEMA = "ocr.local-incremental-state/v2"
PREVIOUS_STATE_SCHEMA = "ocr.local-incremental-state/v1"
PATH_RE = re.compile(r"[A-Za-z0-9._/-]{1,512}\Z")
SHA_1 = re.compile(r"[a-f0-9]{40}\Z")
SHA_256 = re.compile(r"[a-f0-9]{64}\Z")
RUN_ID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z")
FINDING_FIELDS = frozenset(
    {
        "category",
        "content",
        "end_line",
        "existing_code",
        "line",
        "old_path",
        "path",
        "priority",
        "rule_id",
        "severity",
        "start_line",
        "suggestion_code",
    }
)
LINE_FIELDS = {"start_line", "end_line", "line"}


class IncrementalError(ValueError):
    """Incremental review inputs or coverage could not be proved."""


@dataclass(frozen=True, slots=True)
class DependencyScope:
    """Group membership and hashed current-side path dependencies."""

    members: tuple[str, ...]
    head_paths: tuple[str, ...]

    def payload(self) -> dict[str, object]:
        return {"members": list(self.members), "head_paths": list(self.head_paths)}


@dataclass(frozen=True, slots=True)
class CachedFile:
    """Retain one completed file with immutable content and original provenance."""

    mode: str
    blob: str
    source_head: str
    source_run: str
    findings: tuple[dict[str, Any], ...]
    scope: DependencyScope | None = None


@dataclass(frozen=True, slots=True)
class ReviewCache:
    review_range: ReviewRange
    inputs_digest: str
    native_rules_digest: str
    files: dict[str, CachedFile]
    preview_digest: str | None = None


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def unique_json(raw: bytes) -> Any:
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise IncrementalError("incremental input contains duplicate keys")
            result[key] = value
        return result

    return json.loads(raw, object_pairs_hook=object_pairs)


def literal_path(value: object) -> bool:
    return (
        isinstance(value, str)
        and PATH_RE.fullmatch(value) is not None
        and normalize_repo_path(value) == value
    )


def closed_finding(value: object, path: str) -> dict[str, Any] | None:
    if (
        not isinstance(value, dict)
        or not value.keys() <= FINDING_FIELDS
        or value.get("path") != path
        or not isinstance(value.get("content"), str)
        or not value["content"].strip()
    ):
        return None
    for key, field in value.items():
        if isinstance(field, str):
            if len(field) > MAX_FINDING_TEXT or (key in LINE_FIELDS and len(field) > 12):
                return None
        elif key not in LINE_FIELDS or type(field) is not int or not 1 <= field <= 1_000_000_000:
            return None
    return dict(value)


def _cache_from_payload(raw: object) -> ReviewCache:
    if not isinstance(raw, dict):
        raise IncrementalError("incremental state has an unsupported shape")
    legacy = raw.get("schema") == PREVIOUS_STATE_SCHEMA
    keys = {"schema", "base_sha", "head_sha", "inputs", "rules", "files"}
    if not legacy:
        keys.add("preview")
    if (
        raw.keys() != keys
        or raw["schema"] not in (STATE_SCHEMA, PREVIOUS_STATE_SCHEMA)
        or (not legacy and not _sha256(raw["preview"]))
        or any(
            not isinstance(raw[key], str) or not SHA_256.fullmatch(raw[key])
            for key in ("inputs", "rules")
        )
        or not isinstance(raw["files"], dict)
        or not 1 <= len(raw["files"]) <= MAX_FILES
    ):
        raise IncrementalError("incremental state has an unsupported shape")
    files = {}
    count = 0
    file_keys = {"mode", "blob", "source_head", "source_run", "findings"}
    if not legacy:
        file_keys.add("scope")
    for path, file in raw["files"].items():
        if (
            not literal_path(path)
            or not isinstance(file, dict)
            or file.keys() != file_keys
            or file["mode"] not in ("100644", "100755")
            or any(
                not isinstance(file[key], str) or not SHA_1.fullmatch(file[key])
                for key in ("blob", "source_head")
            )
            or not isinstance(file["source_run"], str)
            or not RUN_ID.fullmatch(file["source_run"])
            or not isinstance(file["findings"], list)
        ):
            raise IncrementalError("incremental state file has an unsupported shape")
        count += len(file["findings"])
        if count > MAX_FINDINGS:
            raise IncrementalError("incremental state has too many findings")
        findings = []
        for value in file["findings"]:
            finding = closed_finding(value, path)
            if finding is None:
                raise IncrementalError("incremental state finding has an unsupported shape")
            findings.append(finding)
        files[path] = CachedFile(
            file["mode"],
            file["blob"],
            file["source_head"],
            file["source_run"],
            tuple(findings),
            _dependency_scope(file.get("scope"), path),
        )
    for item in files.values():
        if item.scope is not None and any(
            member not in files
            or files[member].scope != item.scope
            or files[member].source_run != item.source_run
            or files[member].source_head != item.source_head
            for member in item.scope.members
        ):
            raise IncrementalError("incremental group dependency scope is inconsistent")
    return ReviewCache(
        ReviewRange(raw["base_sha"], raw["head_sha"]),
        raw["inputs"],
        raw["rules"],
        files,
        raw.get("preview"),
    )


def _sha256(value: object) -> bool:
    return isinstance(value, str) and SHA_256.fullmatch(value) is not None


def _dependency_scope(value: object, path: str) -> DependencyScope | None:
    if value is None:
        return None
    if (
        not isinstance(value, dict)
        or value.keys() != {"members", "head_paths"}
        or not isinstance(members := value["members"], list)
        or not 1 <= len(members) <= MAX_FILES
        or any(not literal_path(member) for member in members)
        or sorted(set(members)) != members
        or path not in members
        or not isinstance(head_paths := value["head_paths"], list)
        or any(not _sha256(dependency) for dependency in head_paths)
        or sorted(set(head_paths)) != head_paths
    ):
        raise IncrementalError("incremental file dependency scope is invalid")
    return DependencyScope(tuple(members), tuple(head_paths))


def cache_path_for(home: Path, checkout: Path) -> Path:
    """Name the sole private snapshot slot for one physical checkout."""

    home = home.resolve(strict=True)
    checkout = checkout.resolve(strict=True)
    info = checkout.stat()
    identity = hashlib.sha256(canonical_json([str(checkout), info.st_dev, info.st_ino])).hexdigest()
    path = home / STATE_DIRECTORY / f"{identity}.json"
    if (
        not home.is_dir()
        or home.stat().st_uid != os.getuid()
        or home.is_relative_to(checkout)
        or any(os.path.lexists(parent / ".git") for parent in path.parents)
    ):
        raise IncrementalError("incremental state must be outside Git worktrees")
    return path


def _private_cache_parent(path: Path, *, create: bool = False) -> tuple[int, str]:
    directory, name = open_private_parent_directory(path, create=create)
    info = os.fstat(directory)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        os.close(directory)
        raise OSError("incremental state directory is not owner-only")
    return directory, name


def identity_key(cache_path: Path) -> bytes:
    """Load or atomically establish the private HMAC key shared by this operator's slots."""

    directory, name = _private_cache_parent(cache_path.with_name(_KEY_NAME), create=True)
    temporary = None
    try:
        flock(directory, LOCK_EX)
        raw = _read_regular(directory, name, private=True, limit=_KEY_BYTES)
        if raw is None:
            temporary = f".{name}.{secrets.token_hex(12)}.tmp"
            key = secrets.token_bytes(_KEY_BYTES)
            descriptor = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=directory,
            )
            with os.fdopen(descriptor, "wb") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(key)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
            temporary = None
            fsync_directory(directory)
            raw = key
        if raw is None or len(raw) != _KEY_BYTES:
            raise IncrementalError("incremental identity key is unavailable")
        return raw
    finally:
        try:
            if temporary is not None:
                try:
                    os.unlink(temporary, dir_fd=directory)
                except FileNotFoundError:
                    pass
        finally:
            os.close(directory)


def _read_regular(
    directory: int, name: str, *, private: bool, limit: int = MAX_STATE_BYTES
) -> bytes | None:
    try:
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size > limit
            or (private and (info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077))
        ):
            raise OSError("incremental input is not a bounded regular file")
        raw = stream.read(limit + 1)
        if len(raw) > limit or len(raw) != info.st_size:
            raise OSError("incremental input changed during acquisition")
        return raw


def read_input(path: Path) -> bytes | None:
    """Read an optional current rule layer without traversing symlinks."""

    if not os.path.lexists(path.parent):
        return None
    directory, name = open_private_parent_directory(path, create=False)
    try:
        return _read_regular(directory, name, private=False)
    finally:
        os.close(directory)


def read_cache(path: Path) -> ReviewCache | None:
    directory, name = _private_cache_parent(path)
    try:
        raw = _read_regular(directory, name, private=True)
        return None if raw is None else _cache_from_payload(unique_json(raw))
    finally:
        os.close(directory)


def write_cache(path: Path, cache: ReviewCache) -> None:
    files = {
        path: {
            "mode": item.mode,
            "blob": item.blob,
            "source_head": item.source_head,
            "source_run": item.source_run,
            "findings": list(item.findings),
            "scope": item.scope.payload() if item.scope is not None else None,
        }
        for path, item in cache.files.items()
    }
    payload = {
        "schema": STATE_SCHEMA,
        "base_sha": cache.review_range.base,
        "head_sha": cache.review_range.head,
        "inputs": cache.inputs_digest,
        "rules": cache.native_rules_digest,
        "files": files,
        "preview": cache.preview_digest,
    }
    _cache_from_payload(payload)
    raw = canonical_json(payload)
    if len(raw) > MAX_STATE_BYTES:
        raise IncrementalError("incremental state exceeds its byte limit")
    directory, name = _private_cache_parent(path)
    temporary = f".{name}.{secrets.token_hex(12)}.tmp"
    created = False
    try:
        descriptor = os.open(
            temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory
        )
        created = True
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        created = False
        fsync_directory(directory)
    finally:
        try:
            if created:
                os.unlink(temporary, dir_fd=directory)
        finally:
            os.close(directory)
