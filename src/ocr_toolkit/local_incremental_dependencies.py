"""Project group dependencies from a complete, run-bound private OCR trace."""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from subprocess import TimeoutExpired
from time import monotonic
from typing import Any

from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.actions import validate_action_counts
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.evidence.text_contracts import (
    MAX_SOURCE_BYTES,
    MAX_TOTAL_SOURCE_BYTES,
    SOURCE_SECONDS,
)
from ocr_toolkit.local_incremental_state import (
    MAX_FILES,
    RUN_ID,
    DependencyScope,
    IncrementalError,
    canonical_json,
    literal_path,
    unique_json,
)
from ocr_toolkit.review_range import ReviewRange
from ocr_toolkit.review_trace import NativeTraceSource

_READ_RANGE = re.compile(r"LINE_RANGE: ([0-9]{1,10})-([0-9]{1,10})\Z")
_GROUP_TASKS = {"main_task", "plan_task", "review_filter_task", "memory_compression_task"}
_DIAGRAM_SUMMARY_STATES = {
    "pending",
    "received",
    "retryable-invalid",
    "omitted-invalid",
    "unavailable",
}
_EVENTS = {
    "session_start",
    "session_end",
    "llm_request",
    "llm_response",
    "llm_error",
    "tool_call",
    "review_item_done",
}


def dependency_path(path: str) -> str:
    """Keep paths comparable without retaining names read from tool arguments."""

    return hashlib.sha256(path.encode()).hexdigest()


def _digest(value: object) -> bytes:
    return hashlib.sha256(canonical_json(value)).digest()


@dataclass(frozen=True, slots=True)
class _ReadObservation:
    path: str
    revision: str
    start: int
    end: int
    total: int
    content: bytes = field(repr=False)


def _read_observation(
    args: dict[str, Any], response: str, review_range: ReviewRange
) -> _ReadObservation:
    if not args.keys() <= {"file_path", "start_line", "end_line", "side"}:
        raise IncrementalError("native read has unsupported arguments")
    path = args.get("file_path")
    side = args.get("side", "new")
    requested_start, requested_end = args.get("start_line", 1), args.get("end_line")
    if (
        not isinstance(path, str)
        or not literal_path(path)
        or side not in ("old", "new")
        or type(requested_start) is not int
        or not 1 <= requested_start <= 1_000_000_000
        or (
            requested_end is not None
            and (
                type(requested_end) is not int
                or not requested_start <= requested_end <= 1_000_000_000
            )
        )
    ):
        raise IncrementalError("native read has ambiguous path, side or range")
    revision = review_range.head
    if side == "old":
        revision = review_range.base
        prefix = f"SIDE: old\nREVISION: {revision}\n"
        if not response.startswith(prefix):
            raise IncrementalError("native read old-side revision is unavailable")
        response = response.removeprefix(prefix)
    header, truncated, source_range, body = response.split("\n", 3)
    total_match = re.fullmatch(rf"File: {re.escape(path)} \(Total lines: ([0-9]{{1,10}})\)", header)
    range_match = _READ_RANGE.fullmatch(source_range)
    if total_match is None or range_match is None or truncated != "IS_TRUNCATED: false":
        raise IncrementalError("native read has no complete matching file response")
    total = int(total_match[1])
    start, end = map(int, range_match.groups())
    if not 1 <= start == requested_start <= end == min(
        total, requested_end or total
    ) <= 1_000_000_000 or not body.endswith("\n"):
        raise IncrementalError("native read response range does not match its inputs")
    lines = body[:-1].split("\n")
    if len(lines) != end - start + 1:
        raise IncrementalError("native read response has incomplete source lines")
    contents = []
    for number, line in enumerate(lines, start):
        prefix = f"{number}|"
        if not line.startswith(prefix):
            raise IncrementalError("native read response has invalid line addresses")
        contents.append(line.removeprefix(prefix))
    return _ReadObservation(path, revision, start, end, total, _digest(contents))


def _verified_windows(observations: set[_ReadObservation], blob: bytes) -> set[_ReadObservation]:
    if b"\0" in blob:
        return set()
    try:
        lines = blob.decode("utf-8").split("\n") if blob else []
    except UnicodeError:
        return set()
    return {
        observation
        for observation in observations
        if len(lines) == observation.total
        and _digest(
            [line.removesuffix("\r") for line in lines[observation.start - 1 : observation.end]]
        )
        == observation.content
    }


def _groups(value: object, selected: set[str]) -> dict[str, tuple[str, ...]]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_FILES:
        raise IncrementalError("native group partition is unavailable")
    groups = {}
    seen = set()
    for group in value:
        files = group.get("files") if isinstance(group, dict) else None
        if (
            not isinstance(files, list)
            or not 1 <= len(files) <= len(selected)
            or any(
                not isinstance(path, str)
                or not literal_path(path)
                or path not in selected
                or path in seen
                for path in files
            )
            or len(set(files)) != len(files)
        ):
            raise IncrementalError("native group partition is ambiguous")
        members = tuple(sorted(files))
        groups[",".join(members)] = members
        seen.update(members)
    if seen != selected:
        raise IncrementalError("native groups do not cover selected files")
    return groups


@dataclass(slots=True)
class _GroupObservation:
    main_request: bool = False
    unknown: bool = False
    summaries: int = 0
    summary_digests: set[bytes] = field(default_factory=set)
    diagram_called: bool = False
    comment_paths: set[str] = field(default_factory=set)
    reads: set[_ReadObservation] = field(default_factory=set)


@dataclass(slots=True)
class NativeDependencies:
    """Keep only identities, counts and read digests while inspecting the native stream."""

    review_range: ReviewRange
    diagram: bool = False
    session_id: str = ""
    manifest_digest: bytes | None = None
    tools: Counter[str] = field(default_factory=Counter)
    groups: dict[str, _GroupObservation] = field(default_factory=dict)

    @classmethod
    def inspect(
        cls, home: Path, root: Path, review_range: ReviewRange, *, diagram: bool = False
    ) -> NativeDependencies | None:
        source = None
        try:
            source = NativeTraceSource(home, root, review_range)
            dependencies = cls(review_range, diagram=diagram)
            return dependencies if source.inspect(dependencies.observe) else None
        except (OSError, ValueError, RecursionError):
            return None
        finally:
            if source is not None:
                source.close()

    def observe(self, record: dict[str, Any]) -> None:
        kind = record.get("type")
        if not isinstance(kind, str) or kind not in _EVENTS:
            raise IncrementalError("unsupported native dependency record")
        if kind == "session_start":
            session_id = record.get("sessionId")
            if not isinstance(session_id, str) or not RUN_ID.fullmatch(session_id):
                raise IncrementalError("native session identity is unavailable")
            self.session_id = session_id
        elif kind == "session_end":
            manifest = record.get("run_manifest")
            if not isinstance(manifest, dict):
                raise IncrementalError("native dependency terminal manifest is unavailable")
            self.manifest_digest = _digest(manifest)
        elif kind in {"llm_request", "tool_call", "llm_error"}:
            self._group_record(record, kind)

    def _group_record(self, record: dict[str, Any], kind: str) -> None:
        task, key = record.get("taskType"), record.get("filePath")
        if not isinstance(task, str) or not isinstance(key, str):
            raise IncrementalError("native dependency group identity is unavailable")
        if task not in _GROUP_TASKS:
            if task not in {"grouping_task", "re_location_task"} or kind == "tool_call":
                raise IncrementalError("native source dependencies have no attributable group")
            return
        parts = key.split(",", MAX_FILES)
        if (
            len(parts) > MAX_FILES
            or parts != sorted(set(parts))
            or any(not literal_path(path) for path in parts)
        ):
            raise IncrementalError("native dependency group paths are ambiguous")
        group = self.groups.setdefault(key, _GroupObservation())
        if kind == "llm_request":
            group.main_request |= task == "main_task"
        elif kind == "llm_error":
            group.unknown = True
        else:
            self._tool(record, group)

    def _tool(self, record: dict[str, Any], group: _GroupObservation) -> None:
        tool = record.get("tool_name")
        if not isinstance(tool, str):
            raise IncrementalError("native dependency tool identity is unavailable")
        self.tools[tool] += 1
        if tool == DIAGRAM_TOOL_NAME:
            group.diagram_called = True
            group.unknown = True
            return
        if record.get("ok") is not True:
            group.unknown = True
            return
        try:
            if tool not in {TOOL_NAME, "file_read", "code_comment"}:
                # Even a successful search can miss newly matching material at the next head.
                raise IncrementalError("unqualified native dependency tool")
            raw_args = record.get("arguments")
            if not isinstance(raw_args, str) or not isinstance(
                args := unique_json(raw_args.encode()), dict
            ):
                raise IncrementalError("native dependency arguments are unavailable")
            if tool == TOOL_NAME:
                if args != {"action": "summary"}:
                    raise IncrementalError("unqualified evidence arguments")
                group.summaries += 1
                if self.diagram:
                    response = record.get("result")
                    if not isinstance(response, str) or not isinstance(
                        summary := unique_json(response.encode()), dict
                    ):
                        raise IncrementalError("diagram evidence summary is unavailable")
                    status = summary.pop("diagram_output", None)
                    if status is not None and (
                        not isinstance(status, dict)
                        or status.keys() != {"state"}
                        or not isinstance(status["state"], str)
                        or status["state"] not in _DIAGRAM_SUMMARY_STATES
                    ):
                        raise IncrementalError("diagram evidence summary is ambiguous")
                    group.summary_digests.add(_digest(summary))
            elif tool == "file_read":
                if not isinstance(response := record.get("result"), str):
                    raise IncrementalError("native read response is unavailable")
                group.reads.add(_read_observation(args, response, self.review_range))
            else:
                comments = args.get("comments")
                if not isinstance(comments, list) or not comments:
                    raise IncrementalError("native comment origin is unavailable")
                for comment in comments:
                    path = comment.get("path") if isinstance(comment, dict) else None
                    if not isinstance(path, str) or not literal_path(path):
                        raise IncrementalError("native comment origin is unavailable")
                    group.comment_paths.add(path)
        except (TypeError, ValueError, RecursionError):
            group.unknown = True
            if tool == "code_comment":
                # An ambiguously authored finding can be filed against a different group.
                raise IncrementalError("native comment attribution is unavailable") from None

    def scopes(
        self,
        root: Path,
        payload: dict[str, object],
        selected: set[str],
        evidence_actions: object,
        *,
        path_admitted: Callable[[str], bool],
        diagram_owner: str | None = None,
        file_summary: dict[str, object] | None = None,
    ) -> dict[str, DependencyScope]:
        """Join exact native groups to validated reads, leaving uncertain groups unknown."""

        actions = validate_action_counts(evidence_actions)
        tool_calls = payload.get("tool_calls")
        manifest = payload.get("manifest")
        if (
            actions is None
            or not isinstance(tool_calls, dict)
            or not isinstance(manifest, dict)
            or self.session_id != manifest.get("run_id")
            or self.manifest_digest != _digest(manifest)
            or tool_calls.get("by_tool") != self.tools
            or tool_calls.get("total") != self.tools.total()
        ):
            return {}
        try:
            groups = _groups(payload.get("groups"), selected)
            if groups.keys() != self.groups.keys():
                return {}
            if self.diagram and (
                diagram_owner not in selected
                or file_summary is None
                or any(
                    group.diagram_called and diagram_owner not in groups[key]
                    for key, group in self.groups.items()
                )
            ):
                return {}
            for key, group in self.groups.items():
                if not group.comment_paths <= set(groups[key]):
                    return {}
            warnings = payload.get("warnings", [])
            if not isinstance(warnings, list) or any(
                not isinstance(warning, dict) or "comment_refiled" in warning.values()
                for warning in warnings
            ):
                return {}
            # The action receipt has no group identity. Require a complete aggregate
            # match for all summaries claimed by candidate groups.
            if actions["completed"]["summary"] != sum(
                group.summaries for group in self.groups.values()
            ):
                return {}
            expected_summaries = {_digest(file_summary)} if self.diagram else set()
            candidates = {
                key: group
                for key, group in self.groups.items()
                if group.main_request
                and group.summaries
                and not group.unknown
                and (
                    not self.diagram
                    or (
                        diagram_owner not in groups[key]
                        and group.summary_digests == expected_summaries
                    )
                )
                and all(path_admitted(item.path) for item in group.reads)
            }
            reads = {item for group in candidates.values() for item in group.reads}
            verified = self._verify_reads(root, reads)
            scopes = {}
            for key, group in candidates.items():
                if group.reads <= verified:
                    paths = {
                        dependency_path(item.path)
                        for item in group.reads
                        if item.revision == self.review_range.head
                    }
                    scope = DependencyScope(groups[key], tuple(sorted(paths)))
                    scopes.update(dict.fromkeys(groups[key], scope))
            return scopes
        except (ValueError, OSError, TimeoutExpired, RecursionError):
            return {}

    def _verify_reads(self, root: Path, reads: set[_ReadObservation]) -> set[_ReadObservation]:
        if not reads:
            return set()
        reader = GitRepositoryReader(
            root,
            max_file_bytes=MAX_SOURCE_BYTES,
            deadline=monotonic() + SOURCE_SECONDS,
        )
        remaining = MAX_TOTAL_SOURCE_BYTES
        verified = set()
        for revision in (self.review_range.base, self.review_range.head):
            input_reads: dict[str, set[_ReadObservation]] = defaultdict(set)
            for item in reads:
                if item.revision == revision:
                    input_reads[item.path].add(item)
            if not input_reads:
                continue
            entries = tuple(
                item
                for item in reader.list_objects(revision)
                if item.path in input_reads
                and item.object_type == "blob"
                and item.mode in {"100644", "100755"}
            )
            blobs = reader.read_candidate_blobs(entries, max_total_bytes=remaining).blobs
            remaining -= sum(map(len, blobs.values()))
            for path, blob in blobs.items():
                verified.update(_verified_windows(input_reads[path], blob))
        return verified
