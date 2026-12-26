"""Private same-input continuation for the qualified native range review."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ocr_toolkit import __version__, local_registration
from ocr_toolkit.common.filesystem import fsync_directory, open_private_parent_directory
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue, check_text
from ocr_toolkit.evidence.artifacts import write_private_bytes
from ocr_toolkit.evidence.repository import normalize_repo_path
from ocr_toolkit.local_incremental_runtime import history_runtime
from ocr_toolkit.result_contract import MANIFEST_SCHEMA, MAX_COVERAGE_RECORDS, parse_result_outcome
from ocr_toolkit.review_limits import MAX_CONTINUATION_BYTES as MAX_BYTES
from ocr_toolkit.review_range import ReviewRange

SCHEMA = "ocr.toolkit-local-continuation/v1"
STATE_DIRECTORY = Path(".ocr-toolkit-state") / "continuation"
FINDING_TEXT = {"content", "existing_code", "suggestion_code"}
FINDING_LINES = {"start_line", "end_line"}
FINDING_LABELS = {
    "category": {
        "bug",
        "security",
        "performance",
        "maintainability",
        "test",
        "style",
        "documentation",
        "other",
    },
    "severity": {"critical", "high", "medium", "low"},
}
MATCH_BUDGET = TextBudgets(max_chars=1024, max_bytes=4096, max_lines=1)
# Qualified native OCR rejects resume identity before creating a session or dispatching.
NATIVE_REFUSAL = b"Error: resume rejected: "


class ContinuationError(ValueError):
    """The continuation snapshot or returned native continuation was inconsistent."""


def _digest(value: object, *, empty: bool = False) -> str:
    if isinstance(value, str) and ((empty and not value) or re.fullmatch(r"[0-9a-f]{64}", value)):
        return value
    raise ContinuationError("invalid continuation digest")


def _label(value: object) -> str:
    if not isinstance(value, str) or len(value) > 512 or any(not c.isprintable() for c in value):
        raise ContinuationError("invalid continuation model metadata")
    return value


def _path(value: object) -> str:
    if not isinstance(value, str) or len(value) > 1024:
        raise ContinuationError("invalid continuation path")
    value.encode("utf-8")
    return normalize_repo_path(value)


def _fields(value: object, keys: str) -> dict[str, Any]:
    if not isinstance(value, dict) or value.keys() != set(keys.split()):
        raise ContinuationError("invalid continuation fields")
    return value


def _json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode(
        "ascii"
    )


def _hash(value: object) -> str:
    return hashlib.sha256(_json(value)).hexdigest()


def _scope_tag(key: bytes, fingerprint: str) -> str:
    return hmac.digest(
        key, b"ocr.continuation.scope\0" + bytes.fromhex(fingerprint), "sha256"
    ).hex()


def _unique_fields(fields: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(fields)
    if len(result) != len(fields):
        raise ContinuationError("duplicate continuation field")
    return result


def _private_file(metadata: os.stat_result) -> bool:
    return (
        stat.S_ISREG(metadata.st_mode)
        and metadata.st_uid == os.getuid()
        and metadata.st_nlink == 1
        and stat.S_IMODE(metadata.st_mode) == 0o600
    )


def _read(parent: int, name: str, limit: int) -> bytes:
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(descriptor, "rb") as source:
        metadata = os.fstat(source.fileno())
        if not _private_file(metadata) or metadata.st_size > limit:
            raise ContinuationError("unsafe checkpoint file")
        raw = source.read(limit + 1)
        after = os.fstat(source.fileno())
    if len(raw) > limit or (metadata.st_mtime_ns, metadata.st_ctime_ns) != (
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ContinuationError("checkpoint changed or exceeded its size limit")
    return raw


def _write(parent: int, name: str, data: bytes, *, replace: bool = True) -> None:
    temporary = ".checkpoint-" + secrets.token_hex(16)
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600,
        dir_fd=parent,
    )
    try:
        with os.fdopen(descriptor, "wb") as destination:
            destination.write(data)
            destination.flush()
            os.fsync(destination.fileno())
        if replace:
            os.replace(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
        else:
            os.link(temporary, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
            os.unlink(temporary, dir_fd=parent)
        fsync_directory(parent)
    finally:
        try:
            os.unlink(temporary, dir_fd=parent)
        except FileNotFoundError:
            pass


def _key(parent: int, name: str, *, create: bool) -> bytes:
    name = name.removesuffix(".json") + ".key"
    try:
        key = _read(parent, name, 32)
    except FileNotFoundError:
        if not create:
            raise ContinuationError("checkpoint integrity key is unavailable") from None
        _write(parent, name, secrets.token_bytes(32), replace=False)
        key = _read(parent, name, 32)
    if len(key) != 32:
        raise ContinuationError("invalid checkpoint integrity key")
    return key


@dataclass(frozen=True, slots=True)
class WorkItem:
    """The native fingerprint and paths of one selected review item."""

    item_id: str
    path: str
    old_path: str
    fingerprint: str

    @classmethod
    def parse(cls, value: object) -> WorkItem:
        if not isinstance(value, dict) or value.keys() - {
            "item_id",
            "path",
            "old_path",
            "fingerprint",
        }:
            raise ContinuationError("invalid continuation item")
        path = _path(value.get("path"))
        old = value.get("old_path", "")
        if old != "":
            old = _path(old)
        return cls(_digest(value.get("item_id")), path, old, _digest(value.get("fingerprint")))

    def payload(self) -> dict[str, str]:
        result = {"item_id": self.item_id, "path": self.path, "fingerprint": self.fingerprint}
        if self.old_path:
            result["old_path"] = self.old_path
        return result


def _items(value: object) -> dict[str, WorkItem]:
    if not isinstance(value, list) or len(value) > MAX_COVERAGE_RECORDS:
        raise ContinuationError("invalid continuation item list")
    items = [WorkItem.parse(item) for item in value]
    if (
        len({item.item_id for item in items}) != len(items)
        or len({item.path for item in items}) != len(items)
        or len({item.fingerprint for item in items}) != len(items)
    ):
        raise ContinuationError("ambiguous continuation item identity")
    return {item.item_id: item for item in items}


def _finding(value: object) -> dict[str, str | int]:
    if not isinstance(value, dict) or value.keys() - (
        FINDING_TEXT | FINDING_LINES | FINDING_LABELS.keys() | {"path"}
    ):
        raise ContinuationError("invalid continuation finding fields")
    path = _path(value.get("path"))
    result: dict[str, str | int] = {"path": path}
    for key in FINDING_LINES:
        line = value.get(key)
        if type(line) is not int or not 0 <= line <= 2**31 - 1:
            raise ContinuationError("invalid continuation finding location")
        result[key] = line
    if int(result["end_line"]) < int(result["start_line"]):
        raise ContinuationError("reversed continuation finding location")
    for key in FINDING_TEXT:
        text = value.get(key) if key == "content" else value.get(key, "")
        if (
            not isinstance(text, str)
            or len(text) > 65_536
            or any((ord(c) < 32 and c not in "\r\n\t") or ord(c) == 127 for c in text)
        ):
            raise ContinuationError("invalid continuation finding text")
        text.encode("utf-8")
        if key == "content" or text:
            result[key] = text
    for key, labels in FINDING_LABELS.items():
        label = value.get(key)
        if isinstance(label, str) and label in labels:
            result[key] = label
        elif label != "" and label is not None:
            raise ContinuationError("invalid continuation finding label")
    return result


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Retain admitted native work and the minimal input proof for rehydration."""

    repository_digest: str
    source_digest: str
    rule_digest: str
    provider: str
    model: str
    selected: dict[str, WorkItem]
    reusable: dict[str, WorkItem]
    findings: tuple[dict[str, str | int], ...]
    binding: dict[str, str] | None = None

    @classmethod
    def build(
        cls,
        *,
        identity: Mapping[str, object],
        selected: dict[str, WorkItem],
        reusable: dict[str, WorkItem],
        findings: object,
        binding: dict[str, str] | None = None,
    ) -> Snapshot:
        if not selected or not reusable or reusable.keys() >= selected.keys():
            raise ContinuationError("checkpoint requires both completed and outstanding items")
        if any(selected.get(key) != item for key, item in reusable.items()):
            raise ContinuationError("checkpoint items disagree with native selection")
        if not isinstance(findings, list) or len(findings) > MAX_COVERAGE_RECORDS:
            raise ContinuationError("invalid continuation findings")
        normalized = tuple(_finding(finding) for finding in findings)
        paths = {item.path for item in reusable.values()}
        if any(finding["path"] not in paths for finding in normalized):
            raise ContinuationError("checkpoint finding is outside completed coverage")
        return cls(
            _digest(identity.get("repository_digest"), empty=True),
            _digest(identity.get("source_digest")),
            _digest(identity.get("rule_digest")),
            _label(identity.get("provider")),
            _label(identity.get("model")),
            selected,
            reusable,
            normalized,
            binding,
        )

    def identity(self) -> dict[str, str]:
        return {
            "repository_digest": self.repository_digest,
            "rule_digest": self.rule_digest,
            "source_digest": self.source_digest,
            "provider": self.provider,
            "model": self.model,
        }

    def document(self, scope: str) -> dict[str, object]:
        return {
            "schema": SCHEMA,
            "scope": scope,
            "identity": self.identity(),
            "selected": [item.payload() for item in self.selected.values()],
            "completed": [item.payload() for item in self.reusable.values()],
            "findings": self.findings,
            **({"chatgpt_binding": self.binding} if self.binding is not None else {}),
        }

    def digest(self, scope: str) -> str:
        """Bind the file history to this exact private native checkpoint."""
        return _hash(self.document(scope))


def _native(
    payload: Mapping[str, object], native_version: str
) -> tuple[dict[str, object], dict[str, Any]]:
    manifest = payload.get("manifest")
    if not isinstance(manifest, dict):
        raise ContinuationError("continuation requires native coverage")
    repository, native_input, execution, coverage = (
        manifest.get(field) for field in ("repository", "input", "execution", "coverage")
    )
    if not (
        isinstance(repository, dict)
        and isinstance(native_input, dict)
        and isinstance(execution, dict)
        and execution.get("ocr_version") == "v" + native_version
        and isinstance(coverage, dict)
    ):
        raise ContinuationError("continuation requires native identity")
    return {
        "repository_digest": repository.get("identity_sha256", ""),
        "source_digest": native_input.get("source_artifact_sha256"),
        "rule_digest": execution.get("rule_config_sha256"),
        "provider": execution.get("provider", ""),
        "model": execution.get("model", ""),
    }, coverage


def operator_auth_scope(native_store: Path | None) -> object:
    """Observe native account file metadata without handling its credential contents."""

    if native_store is None:
        return None
    account = (native_store / "accounts.json").stat(follow_symlinks=False)
    if not _private_file(account):
        raise ContinuationError("native registration changed while preparing continuation")
    return [
        str(native_store),
        account.st_dev,
        account.st_ino,
        account.st_size,
        account.st_mtime_ns,
        account.st_ctime_ns,
    ]


def _durable_payload(value: object) -> bytes:
    data = _json(value)
    if len(data) > MAX_BYTES:
        raise ContinuationError("checkpoint exceeds its size limit")
    return data


def checkpoint_path(home: Path, checkout: Path) -> Path:
    """Name one generated checkpoint outside Git and its owning checkout."""

    checkout = checkout.resolve(strict=True)
    home = home.resolve(strict=True)
    if not home.is_dir() or home.stat().st_uid != os.getuid() or home.is_relative_to(checkout):
        raise ContinuationError("continuation home must be operator-owned and outside the checkout")
    checkout_stat = checkout.stat()
    key = _hash([str(checkout), checkout_stat.st_dev, checkout_stat.st_ino])
    path = home / STATE_DIRECTORY / key / "checkpoint.json"
    if any(os.path.lexists(parent / ".git") for parent in path.parents):
        raise ContinuationError("continuation home must be outside Git worktrees")
    return path


@dataclass(slots=True)
class Continuation:
    """Load, reconstruct and replace one private same-checkout snapshot."""

    path: Path
    checkout: Path
    review_range: ReviewRange
    native_version: str
    scope: str
    prior: Snapshot | None = None
    pending: Snapshot | None = None
    settled: bool = False
    bridge_id: str | None = None
    registration: str | None = field(default=None, repr=False)

    @classmethod
    def prepare(
        cls,
        *,
        home: Path,
        checkout: Path,
        review_range: ReviewRange,
        native_version: str,
        args: list[str],
        bootstrap: str,
        runtime: Mapping[str, object],
        auth_scope: object,
        child_environment: Mapping[str, str],
        registration: str | None = None,
    ) -> Continuation:
        checkout = checkout.resolve(strict=True)
        path = checkpoint_path(home, checkout)
        environment = {
            name: value
            for name, value in child_environment.items()
            if name.startswith(("OCR_", "OPENAI_", "ANTHROPIC_", "AWS_"))
            or name.lower() in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}
        }
        scope = _hash(
            [
                str(path),
                os.getuid(),
                __version__,
                native_version,
                review_range.exact_range,
                args,
                bootstrap,
                history_runtime(runtime),
                auth_scope,
                environment,
                "dlp-enabled",
            ]
        )
        session = cls(
            path, checkout, review_range, native_version, scope, registration=registration
        )
        session.load()
        return session

    def _parent(self, *, create: bool) -> tuple[int, str]:
        parent, name = open_private_parent_directory(self.path, create=create)
        try:
            owner = os.fstat(parent)
            if owner.st_uid != os.getuid() or stat.S_IMODE(owner.st_mode) != 0o700:
                raise ContinuationError("continuation directory is unsafe")
        except BaseException:
            os.close(parent)
            raise
        return parent, name

    def load(self) -> None:
        try:
            if not self.path.parent.exists():
                return
            parent, name = self._parent(create=False)
            try:
                envelope = _fields(
                    json.loads(_read(parent, name, MAX_BYTES), object_pairs_hook=_unique_fields),
                    "checkpoint mac",
                )
                document = envelope["checkpoint"]
                key = _key(parent, name, create=False)
                signature = _digest(envelope["mac"])
                if not hmac.compare_digest(
                    signature, hmac.digest(key, _json(document), "sha256").hex()
                ):
                    raise ContinuationError("checkpoint authentication failed")
            finally:
                os.close(parent)
            keys = "schema scope identity selected completed findings"
            data = _fields(document, keys + (" chatgpt_binding" if self.registration else ""))
            if data["schema"] != SCHEMA or _digest(data["scope"]) != _scope_tag(key, self.scope):
                return
            binding = None
            if self.registration:
                proof = _fields(data["chatgpt_binding"], "run_id sha256")
                binding = local_registration.verified_binding(
                    self.registration, proof, proof["run_id"]
                )
            self.prior = Snapshot.build(
                binding=binding,
                identity=_fields(
                    data["identity"], "repository_digest source_digest rule_digest provider model"
                ),
                selected=_items(data["selected"]),
                reusable=_items(data["completed"]),
                findings=data["findings"],
            )
        except FileNotFoundError:
            return
        except (OSError, ValueError, RecursionError):
            print(
                "Local continuation checkpoint could not be verified. Starting a full review.",
                file=sys.stderr,
            )

    def native_session(self, home: Path) -> str | None:
        """Build only the closed records qualified native OCR needs in its disposable home."""

        if self.prior is None:
            return None
        snapshot = self.prior
        identifier = "toolkit-" + secrets.token_hex(16)
        # The qualified POSIX native session path encoding replaces separators with hyphens.
        encoded = str(self.checkout).lstrip("/\\").replace("/", "-").replace("\\", "-")
        # mkdir(parents=True) applies its mode only to the leaf. The trace
        # reader requires each session directory to be private on resume too.
        home.mkdir(mode=0o700, exist_ok=True)
        parent = home
        for component in (".opencodereview", "sessions", encoded):
            parent = parent / component
            parent.mkdir(mode=0o700, exist_ok=True)
            if parent.is_symlink() or parent.stat().st_mode & 0o077:
                raise ContinuationError("unsafe native session directory")
        records: list[dict[str, object]] = [
            {
                "type": "session_start",
                "sessionId": identifier,
                "reviewMode": "range",
                "model": snapshot.model,
            }
        ]
        by_path: dict[str, list[dict[str, str | int]]] = {}
        for finding in snapshot.findings:
            by_path.setdefault(str(finding["path"]), []).append(finding)
        for item in snapshot.reusable.values():
            records.append(
                {
                    "type": "review_item_done",
                    "filePath": item.path,
                    "fingerprint": item.fingerprint,
                    "comments": by_path.get(item.path, []),
                }
            )
        records.append(
            {
                "type": "session_end",
                "run_manifest": {
                    "schema_version": MANIFEST_SCHEMA,
                    "run_id": identifier,
                    "operation": "review",
                    "repository": {"identity_sha256": snapshot.repository_digest},
                    "input": {
                        "mode": "range",
                        "resolved_base": self.review_range.base,
                        "resolved_head": self.review_range.head,
                        "source_artifact_sha256": snapshot.source_digest,
                    },
                    "execution": {
                        **({"chatgpt_binding": snapshot.binding} if snapshot.binding else {}),
                        "rule_config_sha256": snapshot.rule_digest,
                        "provider": snapshot.provider,
                        "model": snapshot.model,
                    },
                    "coverage": {
                        "selected": [v.payload() for v in snapshot.selected.values()],
                        "completed": [v.payload() for v in snapshot.reusable.values()],
                    },
                },
            }
        )
        content = b"\n".join(_json(record) for record in records) + b"\n"
        if len(content) > MAX_BYTES * 2:
            raise ContinuationError("native reconstruction exceeds its size limit")
        write_private_bytes(parent / f"{identifier}.jsonl", content)
        self.bridge_id = identifier
        return identifier

    def verify_native(self, payload: Mapping[str, object]) -> None:
        """Compare the exact reusable partition and input proof after native dispatch."""

        if self.prior is None:
            return
        manifest = payload.get("manifest")
        identity, coverage = _native(payload, self.native_version)
        if (
            self.bridge_id is None
            or not isinstance(manifest, dict)
            or manifest.get("parent_run_id") != self.bridge_id
            or identity != self.prior.identity()
            or _items(coverage.get("selected")) != self.prior.selected
            or _items(coverage.get("reused")) != self.prior.reusable
        ):
            raise ContinuationError("native review did not prove the expected continuation")

    def admit(
        self,
        payload: dict[str, object],
        *,
        forbidden: tuple[str | ForbiddenValue, ...],
    ) -> None:
        """Stage a normalized checkpoint only from non-filtered DLP-admitted output."""

        try:
            outcome = parse_result_outcome(payload)
            if not outcome.manifest_present:
                return
            if outcome.kind != "partial":
                self.settled = True
                return
            identity, coverage = _native(payload, self.native_version)
            selected = _items(coverage.get("selected"))
            reusable = _items(coverage.get("completed")) | _items(coverage.get("reused"))
            comments = payload.get("comments")
            if not isinstance(comments, list) or any(
                not isinstance(item, dict) for item in comments
            ):
                return
            paths = {item.path for item in reusable.values()}
            findings = [
                {
                    key: value
                    for key, value in item.items()
                    if key in (FINDING_TEXT | FINDING_LINES | FINDING_LABELS.keys() | {"path"})
                }
                for item in comments
                if isinstance(item.get("path"), str) and item["path"] in paths
            ]
            snapshot = Snapshot.build(
                binding=local_registration.manifest_binding(self.registration, payload["manifest"])
                if self.registration
                else None,
                identity=identity,
                selected=selected,
                reusable=reusable,
                findings=findings,
            )
            matcher = ForbiddenMatcher.compile(forbidden)
            labels = {snapshot.provider, snapshot.model}
            for item in selected.values():
                labels.update((item.path, item.old_path))
            for label in labels - {""}:
                if not check_text(
                    label, budgets=MATCH_BUDGET, publication=True, forbidden_matcher=matcher
                ).admitted:
                    return
            _durable_payload(snapshot.document(self.scope))
            self.pending = snapshot
            self.settled = True
        except (ValueError, RecursionError):
            print("Local continuation checkpoint could not be prepared.", file=sys.stderr)

    def save(self) -> bool:
        """Update the checkpoint after report delivery, while the checkout lock is held."""

        if not self.settled or (self.pending is None and not self.path.parent.exists()):
            return False
        try:
            parent, name = self._parent(create=self.pending is not None)
            try:
                try:
                    before = os.stat(name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    before = None
                if before is not None and not _private_file(before):
                    raise ContinuationError("unsafe checkpoint destination")
                if self.pending is None:
                    if before is not None:
                        os.unlink(name, dir_fd=parent)
                        fsync_directory(parent)
                    return False
                key = _key(parent, name, create=True)
                checkpoint = self.pending.document(_scope_tag(key, self.scope))
                data = _durable_payload(
                    {
                        "checkpoint": checkpoint,
                        "mac": hmac.digest(key, _json(checkpoint), "sha256").hex(),
                    }
                )
                _write(parent, name, data)
            finally:
                os.close(parent)
        except (OSError, ValueError, RecursionError):
            print("Local continuation checkpoint could not be updated safely.", file=sys.stderr)
            return False
        return True
