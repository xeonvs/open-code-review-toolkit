"""Closed private state for an opt-in local review with reuse."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import stat
from dataclasses import dataclass, field
from enum import StrEnum
from fcntl import LOCK_EX, flock
from pathlib import Path
from typing import Any

from ocr_toolkit.common.filesystem import fsync_directory, open_private_parent_directory
from ocr_toolkit.evidence.repository import normalize_repo_path
from ocr_toolkit.reporting.reuse import BASELINE_REASONS, BaselineGroups
from ocr_toolkit.review_limits import (
    MAX_FILES,
    MAX_FINDING_TEXT,
    MAX_FINDINGS,
    MAX_GROUP_MEMBERS,
    MAX_GROUP_REPLAYS,
    MAX_PREVIEW_PATH_CHARS,
    MAX_REPLAY_ARGUMENT_BYTES,
    MAX_REPLAY_PATHS,
    MAX_STATE_BYTES,
)
from ocr_toolkit.review_range import ReviewRange

CACHE_NAME = "incremental.json"
STATE_DIRECTORY = Path(".ocr-toolkit-state/incremental")
_KEY_NAME = ".identity-key"
_KEY_BYTES = 32
STATE_SCHEMA = "ocr.local-incremental-state/v3"
_CHECKPOINT_SCHEMA = "ocr.local-incremental-checkpoint/v1"
PREVIOUS_STATE_SCHEMA = "ocr.local-incremental-state/v2"
_ORIGINAL_STATE_SCHEMA = "ocr.local-incremental-state/v1"
REPLAY_TOOLS = frozenset(
    {
        "code_search",
        "file_find",
        "file_read_diff",
        "ocr_toolkit_evidence",
        "ocr_toolkit_evidence_search",
        "ocr_toolkit_evidence_coverage",
    }
)
_SEARCH_PATTERN = re.compile(r"[A-Za-z0-9._/*?-]{1,256}\Z")
_EVIDENCE_REPLAY_FIELDS = {
    "ocr_toolkit_evidence": {
        "action",
        "kind",
        "delta_kind",
        "component",
        "ref",
        "page_size",
        "cursor",
        "id",
    },
    "ocr_toolkit_evidence_search": {
        "query",
        "kind",
        "delta_kind",
        "component",
        "ref",
        "max_results",
    },
    "ocr_toolkit_evidence_coverage": {"kind", "ref", "component", "path"},
}
PATH_RE = re.compile(rf"[A-Za-z0-9._/-]{{1,{MAX_PREVIEW_PATH_CHARS}}}\Z")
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


class ReuseError(ValueError):
    """Review reuse inputs or coverage could not be proved."""


class DependencyReason(StrEnum):
    """Path-free causes shared by dependency checks and review diagnostics."""

    UNVERIFIED = "dependencies_unverified"
    FILE_TOO_LARGE = "file_too_large"
    AMBIGUOUS_LINKS = "ambiguous_links"
    SHARED_DECLARATIONS = "shared_declarations"
    BUDGET = "budget_exhausted"


class DependencyRefusal(ReuseError):
    """Preserve the local explanation separately from the public job code."""

    def __init__(self, reason: DependencyReason, message: str) -> None:
        super().__init__(message)
        self.reason = reason


class ReuseSearchError(ReuseError):
    """Carry a bounded diagnostic for an unverified native search."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class ToolReplay:
    """Hold bounded admitted arguments and the digest of the witnessed result."""

    tool: str
    arguments: str = field(repr=False)
    result: str
    capped_search: bool = field(default=False, compare=False, repr=False)

    def payload(self) -> dict[str, str]:
        return {"tool": self.tool, "arguments": self.arguments, "result": self.result}


@dataclass(frozen=True, slots=True)
class DependencyScope:
    """Group membership, hashed head paths and reproducible tool observations."""

    members: tuple[str, ...]
    head_paths: tuple[str, ...]
    replays: tuple[ToolReplay, ...] = ()

    def payload(self) -> dict[str, object]:
        return {
            "members": list(self.members),
            "head_paths": list(self.head_paths),
            "replays": [replay.payload() for replay in self.replays],
        }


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
    baseline_groups: BaselineGroups | None = None


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def unique_json(raw: bytes) -> Any:
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ReuseError("reuse input contains duplicate keys")
            result[key] = value
        return result

    return json.loads(raw, object_pairs_hook=object_pairs)


def literal_path(value: object) -> bool:
    return (
        isinstance(value, str)
        and PATH_RE.fullmatch(value) is not None
        and normalize_repo_path(value) == value
    )


def _query_text(value: object) -> bool:
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 512
        and bool(value.strip())
        and all(character.isprintable() for character in value)
    )


def _search_pathspec(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 256:
        return False
    pattern = value.removeprefix(":(exclude)")
    return (
        _SEARCH_PATTERN.fullmatch(pattern) is not None
        and not pattern.startswith("/")
        and ".." not in pattern.split("/")
    )


def validated_replay_arguments(tool: str, raw: bytes) -> dict[str, Any]:
    """Revalidate the closed argument families before any repository or MCP read."""

    if (
        not isinstance(tool, str)
        or tool not in REPLAY_TOOLS
        or len(raw) > MAX_REPLAY_ARGUMENT_BYTES
    ):
        raise ReuseError("reuse tool replay exceeds its argument contract")
    args = unique_json(raw)
    if not isinstance(args, dict):
        raise ReuseError("reuse tool replay requires an argument object")
    if tool == "file_read_diff":
        paths = args.get("path_array")
        valid = (
            args.keys() == {"path_array"}
            and isinstance(paths, list)
            and 1 <= len(paths) <= MAX_REPLAY_PATHS
            and all(literal_path(path) for path in paths)
        )
    elif tool in {"code_search", "file_find"}:
        search = tool == "code_search"
        key = "search_text" if search else "query_name"
        options = {"file_patterns", "use_perl_regexp"} if search else set()
        valid = (
            args.keys() <= {"side", "case_sensitive", key} | options
            and _query_text(args.get(key))
            and (search or args[key].isascii())
            and args.get("side", "new") in ("old", "new")
            and type(args.get("case_sensitive", False)) is bool
        )
        if valid and search:
            patterns = args.get("file_patterns", [])
            if not (
                isinstance(patterns, list)
                and len(patterns) <= 16
                and all(_search_pathspec(pattern) for pattern in patterns)
            ):
                raise ReuseSearchError("search_pathspec", "reuse search pathspec is unsupported")
            if type(args.get("use_perl_regexp", False)) is not bool:
                raise ReuseSearchError("search_regex", "reuse search regex mode must be a boolean")
    else:
        valid = (
            args.keys() <= _EVIDENCE_REPLAY_FIELDS[tool]
            and (tool != "ocr_toolkit_evidence" or args.get("action") in ("list", "get"))
            and all(
                item is None
                or (type(item) is int and 0 <= item <= 1_000_000_000)
                or _query_text(item)
                for item in args.values()
            )
        )
    if not valid:
        raise ReuseError("reuse tool replay arguments are unsupported")
    return args


def closed_finding(value: object, path: str) -> dict[str, Any] | None:
    if (
        not isinstance(value, dict)
        or not value.keys() <= FINDING_FIELDS
        or value.get("path") != path
        or not isinstance(value.get("content"), str)
        or not value["content"].strip()
    ):
        return None
    for key, item in value.items():
        if isinstance(item, str):
            if len(item) > MAX_FINDING_TEXT or (key in LINE_FIELDS and len(item) > 12):
                return None
        elif key not in LINE_FIELDS or type(item) is not int or not 1 <= item <= 1_000_000_000:
            return None
    return dict(value)


def _cache_from_payload(raw: object) -> ReviewCache:
    if not isinstance(raw, dict):
        raise ReuseError("reuse state has an unsupported shape")
    schema = raw.get("schema")
    legacy = schema == _ORIGINAL_STATE_SCHEMA
    keys = {"schema", "base_sha", "head_sha", "inputs", "rules", "files"}
    if not legacy:
        keys.add("preview")
    if schema == STATE_SCHEMA:
        keys.update({"baseline_groups", "scopes"})
    if (
        raw.keys() != keys
        or schema not in (STATE_SCHEMA, PREVIOUS_STATE_SCHEMA, _ORIGINAL_STATE_SCHEMA)
        or (not legacy and not _sha256(raw["preview"]))
        or any(
            not isinstance(raw[key], str) or not SHA_256.fullmatch(raw[key])
            for key in ("inputs", "rules")
        )
        or not isinstance(raw["files"], dict)
        or not 1 <= len(raw["files"]) <= MAX_FILES
    ):
        raise ReuseError("reuse state has an unsupported shape")
    files = {}
    scopes = _stored_scopes(raw["scopes"]) if schema == STATE_SCHEMA else {}
    scope_refs = set()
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
            raise ReuseError("reuse state file has an unsupported shape")
        count += len(file["findings"])
        if count > MAX_FINDINGS:
            raise ReuseError("reuse state has too many findings")
        findings = []
        for value in file["findings"]:
            finding = closed_finding(value, path)
            if finding is None:
                raise ReuseError("reuse state finding has an unsupported shape")
            findings.append(finding)
        scope_value = file.get("scope")
        if schema == STATE_SCHEMA and scope_value is not None:
            if not isinstance(scope_value, str) or scope_value not in scopes:
                raise ReuseError("reuse file scope reference is invalid")
            scope_refs.add(scope_value)
            scope = scopes[scope_value]
            if path not in scope.members:
                raise ReuseError("reuse file scope reference disagrees with membership")
        else:
            scope = _dependency_scope(scope_value, path, replays=False)
        files[path] = CachedFile(
            file["mode"],
            file["blob"],
            file["source_head"],
            file["source_run"],
            tuple(findings),
            scope,
        )
    if scope_refs != scopes.keys():
        raise ReuseError("reuse state contains unreferenced group scopes")
    for item in files.values():
        if item.scope is not None and any(
            member not in files
            or files[member].scope != item.scope
            or files[member].source_run != item.source_run
            or files[member].source_head != item.source_head
            for member in item.scope.members
        ):
            raise ReuseError("reuse group dependency scope is inconsistent")
    return ReviewCache(
        ReviewRange(raw["base_sha"], raw["head_sha"]),
        raw["inputs"],
        raw["rules"],
        files,
        raw.get("preview"),
        _baseline_groups(raw.get("baseline_groups"), files),
    )


def _sha256(value: object) -> bool:
    return isinstance(value, str) and SHA_256.fullmatch(value) is not None


def _baseline_groups(value: object, files: dict[str, CachedFile]) -> BaselineGroups | None:
    if value is None:
        return None
    if (
        not isinstance(value, dict)
        or value.keys() != {"total", "qualified", "reasons"}
        or type(total := value["total"]) is not int
        or not 1 <= total <= len(files)
        or type(qualified := value["qualified"]) is not int
        or qualified != len({item.scope.members for item in files.values() if item.scope})
        or qualified > total
        or not isinstance(reasons := value["reasons"], dict)
        or not reasons.keys() <= BASELINE_REASONS
        or any(
            type(count) is not int or not 1 <= count <= total - qualified
            for count in reasons.values()
        )
        or sum(reasons.values()) < total - qualified
    ):
        raise ReuseError("reuse baseline group diagnostics are invalid")
    return BaselineGroups(total, qualified, tuple(sorted(reasons.items())))


def _tool_replays(value: object) -> tuple[ToolReplay, ...]:
    if not isinstance(value, list) or len(value) > MAX_GROUP_REPLAYS:
        raise ReuseError("reuse group replay list is invalid")
    replays = []
    seen = set()
    for item in value:
        if (
            not isinstance(item, dict)
            or item.keys() != {"tool", "arguments", "result"}
            or not isinstance(tool := item["tool"], str)
            or tool not in REPLAY_TOOLS
            or not isinstance(arguments := item["arguments"], str)
            or len(raw := arguments.encode()) > MAX_REPLAY_ARGUMENT_BYTES
            or not isinstance(args := validated_replay_arguments(tool, raw), dict)
            or canonical_json(args) != raw
            or not _sha256(item["result"])
            or (tool, arguments) in seen
        ):
            raise ReuseError("reuse tool replay is invalid")
        seen.add((tool, arguments))
        replays.append(ToolReplay(tool, arguments, item["result"]))
    return tuple(replays)


def _stored_scopes(value: object) -> dict[str, DependencyScope]:
    if not isinstance(value, dict) or len(value) > MAX_FILES:
        raise ReuseError("reuse group scope map is invalid")
    scopes = {}
    for path, item in value.items():
        if (
            not literal_path(path)
            or (scope := _dependency_scope(item, path, replays=True)) is None
            or scope.members[0] != path
        ):
            raise ReuseError("reuse group scope key disagrees with membership")
        scopes[path] = scope
    return scopes


def _dependency_scope(value: object, path: str, *, replays: bool) -> DependencyScope | None:
    if value is None:
        return None
    if (
        not isinstance(value, dict)
        or value.keys()
        != ({"members", "head_paths", "replays"} if replays else {"members", "head_paths"})
        or not isinstance(members := value["members"], list)
        or not 1 <= len(members) <= MAX_GROUP_MEMBERS
        or any(not literal_path(member) for member in members)
        or sorted(set(members)) != members
        or path not in members
        or not isinstance(head_paths := value["head_paths"], list)
        or any(not _sha256(dependency) for dependency in head_paths)
        or sorted(set(head_paths)) != head_paths
    ):
        raise ReuseError("reuse file dependency scope is invalid")
    return DependencyScope(
        tuple(members), tuple(head_paths), _tool_replays(value["replays"]) if replays else ()
    )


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
        raise ReuseError("reuse state must be outside Git worktrees")
    return path


def _private_cache_parent(path: Path, *, create: bool = False) -> tuple[int, str]:
    directory, name = open_private_parent_directory(path, create=create)
    info = os.fstat(directory)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        os.close(directory)
        raise OSError("reuse state directory is not owner-only")
    return directory, name


def identity_key(cache_path: Path, *, read_only: bool = False) -> bytes:
    """Load or atomically establish the private HMAC key shared by this operator's slots."""

    if read_only:
        # A cold preview must not create even the operator's state directories.
        for parent in (cache_path.parent.parent, cache_path.parent):
            try:
                info = parent.lstat()
            except FileNotFoundError:
                return secrets.token_bytes(_KEY_BYTES)
            if not stat.S_ISDIR(info.st_mode):
                raise ReuseError("reuse state requires physical directories")
    directory, name = _private_cache_parent(cache_path.with_name(_KEY_NAME), create=not read_only)
    temporary = None
    try:
        flock(directory, LOCK_EX)
        raw = _read_regular(directory, name, private=True, limit=_KEY_BYTES)
        if raw is None and read_only:
            for slot in (
                cache_path,
                checkpoint_path_for(cache_path),
                cache_path.with_suffix(".reuse.json"),
            ):
                try:
                    os.stat(slot.name, dir_fd=directory, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise ReuseError("reuse history has no identity key")
            return secrets.token_bytes(_KEY_BYTES)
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
            raise ReuseError("reuse identity key is unavailable")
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
            raise OSError("reuse input is not a bounded regular file")
        raw = stream.read(limit + 1)
        if len(raw) > limit or len(raw) != info.st_size:
            raise OSError("reuse input changed during acquisition")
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


def checkpoint_path_for(cache_path: Path) -> Path:
    return cache_path.with_suffix(".checkpoint.json")


def _checkpoint_mac(path: Path, key: bytes, payload: object) -> str:
    if len(key) != _KEY_BYTES:
        raise ReuseError("reuse checkpoint identity key is unavailable")
    return hmac.digest(
        key, canonical_json([_CHECKPOINT_SCHEMA, path.name, payload]), "sha256"
    ).hex()


def _baseline_digest(baseline: ReviewCache | None) -> str | None:
    if baseline is None:
        return None
    return hashlib.sha256(canonical_json(_cache_payload(baseline))).hexdigest()


def _checked_checkpoint(payload: object) -> ReviewCache:
    if not isinstance(payload, dict) or payload.get("schema") != STATE_SCHEMA:
        raise ReuseError("reuse checkpoint has an unsupported cache schema")
    cache = _cache_from_payload(payload)
    if (
        cache.baseline_groups is not None
        or len({item.source_run for item in cache.files.values()}) != 1
        or any(
            item.scope is None or item.source_head != cache.review_range.head
            for item in cache.files.values()
        )
    ):
        raise ReuseError("reuse checkpoint lacks independently qualified groups")
    return cache


def read_checkpoint(path: Path, key: bytes, baseline: ReviewCache | None) -> ReviewCache | None:
    directory, name = _private_cache_parent(path)
    try:
        raw = _read_regular(directory, name, private=True)
    finally:
        os.close(directory)
    if raw is None:
        return None
    envelope = unique_json(raw)
    if (
        not isinstance(envelope, dict)
        or envelope.keys() != {"schema", "record", "mac"}
        or envelope["schema"] != _CHECKPOINT_SCHEMA
        or not _sha256(envelope["mac"])
        or not isinstance(record := envelope["record"], dict)
        or record.keys() != {"baseline", "snapshot"}
        or (record["baseline"] is not None and not _sha256(record["baseline"]))
        or not hmac.compare_digest(envelope["mac"], _checkpoint_mac(path, key, record))
    ):
        raise ReuseError("reuse checkpoint could not be authenticated")
    if record["baseline"] != _baseline_digest(baseline):
        return None
    return _checked_checkpoint(record["snapshot"])


def write_checkpoint(
    path: Path, cache: ReviewCache, key: bytes, baseline: ReviewCache | None
) -> None:
    snapshot = _cache_payload(cache)
    _checked_checkpoint(snapshot)
    record = {"baseline": _baseline_digest(baseline), "snapshot": snapshot}
    _write_state(
        path,
        {"schema": _CHECKPOINT_SCHEMA, "record": record, "mac": _checkpoint_mac(path, key, record)},
    )


def _cache_payload(cache: ReviewCache) -> dict[str, object]:
    files = {}
    scopes: dict[str, DependencyScope] = {}
    for member, item in cache.files.items():
        scope_ref = None
        if item.scope is not None:
            if not item.scope.members:
                raise ReuseError("reuse group scope lacks members")
            scope_ref = item.scope.members[0]
            if scopes.setdefault(scope_ref, item.scope) != item.scope:
                raise ReuseError("reuse group scope is inconsistent")
        files[member] = {
            "mode": item.mode,
            "blob": item.blob,
            "source_head": item.source_head,
            "source_run": item.source_run,
            "findings": list(item.findings),
            "scope": scope_ref,
        }
    return {
        "schema": STATE_SCHEMA,
        "base_sha": cache.review_range.base,
        "head_sha": cache.review_range.head,
        "inputs": cache.inputs_digest,
        "rules": cache.native_rules_digest,
        "files": files,
        "scopes": {anchor: scope.payload() for anchor, scope in scopes.items()},
        "preview": cache.preview_digest,
        "baseline_groups": cache.baseline_groups.payload() if cache.baseline_groups else None,
    }


def write_cache(path: Path, cache: ReviewCache, *, retire_checkpoint: bool = False) -> None:
    payload = _cache_payload(cache)
    _cache_from_payload(payload)
    _write_state(path, payload, retire_checkpoint=retire_checkpoint)


def _write_state(
    path: Path, payload: dict[str, object], *, retire_checkpoint: bool = False
) -> None:
    raw = canonical_json(payload)
    if len(raw) > MAX_STATE_BYTES:
        raise ReuseError("reuse state exceeds its byte limit")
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
        if retire_checkpoint:
            # Retire only after the replacement is ready, but before it can become visible.
            try:
                os.unlink(checkpoint_path_for(path).name, dir_fd=directory)
            except FileNotFoundError:
                pass
            else:
                fsync_directory(directory)
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        created = False
        fsync_directory(directory)
    finally:
        try:
            if created:
                os.unlink(temporary, dir_fd=directory)
        finally:
            os.close(directory)


def read_reuse_record(path: Path, key: bytes) -> dict[str, Any]:
    """Read an authenticated, slot-bound local file-completion record."""

    directory, name = _private_cache_parent(path)
    try:
        raw = _read_regular(directory, name, private=True)
    finally:
        os.close(directory)
    if raw is None:
        return {}
    envelope = unique_json(raw)
    if (
        not isinstance(envelope, dict)
        or set(envelope) != {"record", "mac"}
        or not isinstance(record := envelope["record"], dict)
        or not _sha256(envelope["mac"])
        or not hmac.compare_digest(_checkpoint_mac(path, key, record), envelope["mac"])
    ):
        raise ReuseError("invalid local reuse record")
    return record


def write_reuse_record(path: Path, key: bytes, record: dict[str, object]) -> None:
    """Atomically replace the last known completions under the existing worktree lock."""

    _write_state(path, {"record": record, "mac": _checkpoint_mac(path, key, record)})
