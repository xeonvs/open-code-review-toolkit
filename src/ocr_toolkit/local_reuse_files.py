"""Signed file history for --reuse. Group selection lives in local_reuse_session."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.evidence.gitlink_projection import (
    header_only_paths,
    immutable_raw_diff,
    manifest_item_id,
    patch_fingerprints,
)
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.local_reuse_state import (
    RUN_ID,
    SHA_1,
    SHA_256,
    ReuseError,
    canonical_json,
    read_reuse_record,
    write_reuse_record,
)
from ocr_toolkit.reporting.reuse_decision import ReuseRefused, WorkReason
from ocr_toolkit.review_limits import (
    EXCLUSION_ARGUMENT_BYTES,
    MAX_FILES,
    MAX_PREVIEW_ROWS,
    MAX_STATE_BYTES,
)
from ocr_toolkit.review_range import ReviewRange


class PreviewRow(Protocol):
    """Native preview fields that determine the selection and comparison inventory."""

    status: str
    selected: bool
    reason: str
    insertions: int
    deletions: int


def _digest(value: object) -> str:
    """Keep local paths and Git endpoint tuples out of the completion record."""
    return hashlib.sha256(canonical_json(value)).hexdigest()


class ExclusionError(ReuseError):
    def __init__(self, code: WorkReason) -> None:
        self.code = code
        super().__init__(report_labels()[code])


def exclusion_patterns(preview: Collection[str], matches: set[str], previous: str | None) -> str:
    """Encode literal candidate paths for the subsequent exact native preview."""
    occurrences = Counter(path.casefold() for path in preview)
    if any("," in path or occurrences[path.casefold()] != 1 for path in matches):
        raise ExclusionError("reuse_patterns")
    escaped = [re.sub(r"([][*?{}])", r"\\\1", path) for path in sorted(matches)]
    patterns = ",".join(([previous] if previous else []) + escaped)
    if len(patterns.encode()) > EXCLUSION_ARGUMENT_BYTES:
        raise ExclusionError("reuse_exclusion_limit")
    return patterns


@dataclass(slots=True)
class FileReuseHistory:
    """Match completed native file tasks and preserve their last actual run."""

    path: Path
    key: bytes = field(repr=False)
    scope: str
    known: dict[str, tuple[str, str]] = field(default_factory=dict)
    requires_proof: set[str] = field(default_factory=set)
    prior_paths: dict[str, str] = field(default_factory=dict)
    keys: dict[str, str] = field(default_factory=dict)
    manifest_items: dict[str, tuple[str, str]] = field(default_factory=dict)
    old_paths: dict[str, str] = field(default_factory=dict)
    matching: dict[str, tuple[str, str]] = field(default_factory=dict)
    retained: dict[str, tuple[str, str]] = field(default_factory=dict)
    completed: set[str] = field(default_factory=set)
    diagram_snapshot: dict[str, object] | None = field(default=None, repr=False)
    previous_shape: str = ""
    previous_preview: str = ""
    file_head: str = ""
    file_inputs: str = ""
    read_free: set[str] = field(default_factory=set)
    preview: str = ""
    shape: str = ""
    prior_counts: dict[str, str] = field(default_factory=dict)
    counts: dict[str, str] = field(default_factory=dict)
    checkpoint_digest: str = ""
    settings_changed: bool = False

    @classmethod
    def load(cls, slot: Path, key: bytes, scope: str) -> FileReuseHistory:
        """Start cold when the slot is absent, belongs to other inputs or cannot be verified."""
        state = cls(slot.with_suffix(".reuse.json"), key, scope)
        try:
            record = read_reuse_record(state.path, key)
            # V1 completions cannot distinguish silence from a reported finding.
            if record.get("schema") != "ocr.local-reuse/v2":
                return state
            if record.get("scope") != scope:
                state.settings_changed = True
                return state
            files = record["files"]
            counts = record["counts"]
            if (
                not isinstance(files, dict)
                or len(files) > MAX_FILES
                or not isinstance(counts, dict)
                or len(counts) > MAX_PREVIEW_ROWS
                or not SHA_256.fullmatch(record["shape"])
                or any(
                    not SHA_256.fullmatch(k) or not SHA_256.fullmatch(v) for k, v in counts.items()
                )
            ):
                return state
            known = {}
            requires_proof = set()
            for identity, origin in files.items():
                if (
                    not SHA_256.fullmatch(identity)
                    or not isinstance(origin, list)
                    or len(origin) != 3
                    or not isinstance(origin[2], bool)
                ):
                    return state
                head, run, has_findings = origin
                if not SHA_1.fullmatch(head) or not RUN_ID.fullmatch(run):
                    return state
                known[identity] = (head, run)
                if has_findings:
                    requires_proof.add(identity)
            paths = record.get("paths", {})
            if not isinstance(paths, dict) or len(paths) > MAX_FILES:
                return state
            if "paths" in record and (
                len(paths) != len(known)
                or set(paths.values()) != known.keys()
                or not all(SHA_256.fullmatch(path) for path in paths)
            ):
                return state
            state.prior_paths = paths
            state.known = known
            state.requires_proof = requires_proof
            if "file_snapshot" in record:
                snapshot = record["file_snapshot"]
                if (
                    not isinstance(snapshot, dict)
                    or not SHA_1.fullmatch(snapshot["head"])
                    or not SHA_256.fullmatch(snapshot["inputs"])
                    or not isinstance(snapshot["clean"], list)
                    or len(snapshot["clean"]) > len(known)
                    or not set(snapshot["clean"]) <= known.keys() - requires_proof
                ):
                    raise ReuseError("invalid file snapshot")
                state.file_head = snapshot["head"]
                state.file_inputs = snapshot["inputs"]
                state.read_free = set(snapshot["clean"])
            if isinstance(diagram := record.get("diagram"), dict):
                state.diagram_snapshot = diagram
            state.previous_shape = record["shape"]
            if isinstance(previous := record.get("preview"), str) and SHA_256.fullmatch(previous):
                state.previous_preview = previous
            state.prior_counts = counts
            digest = record.get("checkpoint_digest")
            if isinstance(digest, str) and SHA_256.fullmatch(digest):
                state.checkpoint_digest = digest
        except (ValueError, KeyError, TypeError, OSError, RecursionError):
            return cls(state.path, key, scope)
        return state

    def inspect(
        self,
        root: Path,
        revisions: ReviewRange,
        environment: dict[str, str],
        preview: Mapping[str, PreviewRow],
    ) -> None:
        """Bind file keys to both raw Git endpoints and the actual full preview."""
        if not GitRepositoryReader(root, local_only=True).is_ancestor(
            revisions.base, revisions.head
        ):
            raise ReuseError("native merge-base does not match the supplied comparison base")
        environment = {**environment, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}
        entries = immutable_raw_diff(
            root,
            revisions.base,
            revisions.head,
            environment,
            reveal_gitlinks=True,
        )
        by_path = {entry.path: entry for entry in entries}
        if set(by_path) != set(preview) or len(by_path) != len(entries):
            raise ReuseError("native preview differs from the immutable range")
        self.shape = _digest(
            [(path, row.status, row.selected, row.reason) for path, row in preview.items()]
        )
        self.counts = {
            _digest(path): _digest([row.insertions, row.deletions]) for path, row in preview.items()
        }
        for path, row in preview.items():
            entry = by_path[path]
            if row.reason == "unchanged" and entry.preview_status != row.status:
                raise ReuseError("native unchanged status differs from the immutable range")
            if entry.status == "R" and entry.old_path:
                self.old_paths[path] = entry.old_path
            if not row.selected:
                continue
            if (
                entry.status not in {"A", "M", "D", "R"}
                or entry.preview_status != row.status
                or entry.is_gitlink
                or any(
                    mode not in {"000000", "100644", "100755"}
                    for mode in (entry.old_mode, entry.new_mode)
                )
            ):
                raise ReuseError("unsupported local review file identity")
            self.keys[path] = _digest(
                [
                    entry.old_path,
                    entry.old_mode,
                    entry.old_oid,
                    entry.new_path,
                    entry.new_mode,
                    entry.new_oid,
                ]
            )
        hashes, counts, binary = patch_fingerprints(
            root, revisions.base, revisions.head, environment, entries
        )
        context = {path for path, row in preview.items() if row.reason == "unchanged"}
        if context and not context <= header_only_paths(entries, counts, binary):
            raise ReuseError("native unchanged exclusion differs from the immutable range")
        fingerprints = dict(hashes)
        self.manifest_items = {
            entry.path: (identity, fingerprints[identity])
            for entry in entries
            if (identity := manifest_item_id(entry)) in fingerprints
        }
        self.matching = {
            path: self.known[key] for path, key in self.keys.items() if key in self.known
        }

    def extends(
        self, prior_preview: str | None, preview: Mapping[str, PreviewRow], added: set[str]
    ) -> bool:
        """Confirm the old signed preview after removing exactly the new paths."""
        return self.previous_preview == prior_preview and self.matches_selection(preview, added)

    def matches_selection(self, preview: Mapping[str, PreviewRow], added: set[str]) -> bool:
        """Check the last signed file selection, independent of the group baseline."""
        old = {p: row for p, row in preview.items() if p not in added}
        return (
            bool(self.previous_preview)
            and self.previous_shape
            == _digest([(p, r.status, r.selected, r.reason) for p, r in old.items()])
            and self.prior_counts.keys() == {_digest(p) for p in old}
            and all(
                self.counts[_digest(p)] == self.prior_counts[_digest(p)]
                for p in old
                if p not in self.keys or p in self.matching
            )
        )

    def counts_only(self, prior_preview: str | None) -> bool:
        """Identify count changes restricted to newly assigned selected files."""
        changed = {path for path, v in self.counts.items() if self.prior_counts.get(path) != v}
        return bool(
            self.matching
            and prior_preview
            and self.previous_preview == prior_preview
            and self.shape == self.previous_shape
            and self.counts.keys() == self.prior_counts.keys()
            and changed
            and changed <= {_digest(path) for path in self.keys.keys() - self.matching.keys()}
        )

    def check_capacity(self) -> None:
        """Check the largest possible result without invalidating existing history."""
        # Reserve the longer JSON boolean even for identities with findings.
        # Size a complete result before replacing even one prior completion.
        all_files = dict.fromkeys(self.keys.values(), ("0" * 40, "0" * 36))
        record = self._record(all_files, "0" * 64, reserve=True)
        size = len(canonical_json({"record": record, "mac": "0" * 64}))
        if size > MAX_STATE_BYTES:
            raise ReuseRefused("state_bytes", size, MAX_STATE_BYTES)

    def begin(self, excluded: set[str], *, resuming: bool = False) -> None:
        """Mark assigned work unfinished before dispatch, including on abrupt interruption."""
        self.check_capacity()
        self.retained = {path: self.matching[path] for path in excluded}
        self.persist({}, checkpoint_digest=self.checkpoint_digest if resuming else "")

    def persist(
        self,
        fresh: Mapping[str, tuple[str, str]],
        *,
        checkpoint_digest: str = "",
        snapshot: tuple[str, str, set[str]] | None = None,
        diagram_snapshot: dict[str, object] | None = None,
    ) -> None:
        """Persist only confirmed completions, retaining unreviewed files' original runs."""
        files = {self.keys[path]: origin for path, origin in (self.retained | dict(fresh)).items()}
        record = self._record(files, checkpoint_digest)
        # A no-work replay has no fresh completion. Preserve the existing
        # binding without advancing its head, including during begin().
        if (
            snapshot is None
            and not fresh
            and not checkpoint_digest
            and self.file_head
            and self.previous_preview == self.preview
            and self.retained.keys() == self.keys.keys()
        ):
            snapshot = (self.file_head, self.file_inputs, set())
        if snapshot is not None:
            head, inputs, clean = snapshot
            eligible = {self.keys[p] for p in clean if p in fresh}
            if self.file_inputs == inputs:
                eligible.update(self.read_free & {self.keys[p] for p in self.retained})
            eligible -= self.requires_proof
            if eligible:
                record["file_snapshot"] = {
                    "head": head,
                    "inputs": inputs,
                    "clean": sorted(eligible),
                }
                # Optional evidence must not displace ordinary completion history.
                if len(canonical_json({"record": record, "mac": "0" * 64})) > MAX_STATE_BYTES:
                    del record["file_snapshot"]
        if diagram_snapshot and not checkpoint_digest:
            record["diagram"] = diagram_snapshot
            if len(canonical_json({"record": record, "mac": "0" * 64})) > MAX_STATE_BYTES:
                del record["diagram"]
        write_reuse_record(self.path, self.key, record)

    def _record(
        self, files: dict[str, tuple[str, str]], checkpoint_digest: str, *, reserve: bool = False
    ) -> dict[str, object]:
        """Bind each origin to finding presence without copying private comments."""
        if len(files) > MAX_FILES or len(self.counts) > MAX_PREVIEW_ROWS:
            raise ReuseError("file history exceeds the readback limits")
        paths = {_digest(path): key for path, key in self.keys.items() if key in files}
        # Reserve capacity even for unfinished assignments. Never revive a touched
        # path on interruption, exclusion, rename or withheld publication.
        touched = self.counts.keys() | {_digest(path) for path in self.old_paths.values()}
        touched.update(_digest(path) for path in self.keys)
        assigned = set(self.keys.values())
        remaining = MAX_FILES - len(self.keys)
        for path, key in self.prior_paths.items():
            if remaining <= 0:
                break
            if path not in touched and key not in assigned:
                paths[path] = key
                files[key] = self.known[key]
                remaining -= 1
        return {
            "schema": "ocr.local-reuse/v2",
            "scope": self.scope,
            "files": {
                key: (*origin, not reserve and key in self.requires_proof)
                for key, origin in files.items()
            },
            "paths": paths,
            "shape": self.shape or _digest([]),
            **({"preview": self.preview} if self.preview else {}),
            "counts": self.counts,
            "checkpoint_digest": checkpoint_digest,
        }
