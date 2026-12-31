"""Project group dependencies from a complete, run-bound private OCR trace."""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from subprocess import TimeoutExpired
from time import monotonic
from typing import Any, TypeVar

from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.actions import UNATTRIBUTED_ACTION, validate_action_counts
from ocr_toolkit.evidence.mcp import COVERAGE_TOOL_NAME, SEARCH_TOOL_NAME, TOOL_NAME
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.evidence.text_contracts import (
    MAX_SOURCE_BYTES,
    MAX_TOTAL_SOURCE_BYTES,
    SOURCE_SECONDS,
)
from ocr_toolkit.local_reuse_replay import ReplayVerifier, observed_replay
from ocr_toolkit.local_reuse_state import (
    REPLAY_TOOLS,
    RUN_ID,
    SHA_256,
    DependencyScope,
    ReuseError,
    ReuseSearchError,
    ToolReplay,
    canonical_json,
    literal_path,
    unique_json,
)
from ocr_toolkit.reporting.reuse import BaselineGroups
from ocr_toolkit.review_limits import MAX_FILES, MAX_GROUP_MEMBERS, MAX_GROUP_REPLAYS
from ocr_toolkit.review_range import ReviewRange
from ocr_toolkit.review_trace import (
    NativeTraceObservationLimit,
    NativeTraceSource,
    TraceObservation,
)

_MAX_READ_LINES = 500
_MAX_READ_LINE_BYTES = 2048
_MAX_READ_BODY_BYTES = 256 * 1024
_MAX_READ_METADATA_BYTES = 512  # Header and notes, excluding the file path.
_READ_RANGE = re.compile(r"LINE_RANGE: ([0-9]{1,10})-([0-9]{1,10})\Z")
_READ_LINE_NOTE = (
    f"\nNote: Lines longer than {_MAX_READ_LINE_BYTES} bytes were cut mid-line and the omitted "
    "bytes are not part of this result. Reason about the visible part only.\n"
).encode()
_READ_BODY_NOTE = (
    f"\nNote: Output truncated at {_MAX_READ_BODY_BYTES} bytes. "
    "Re-read the remaining lines with a narrower start_line/end_line range.\n"
).encode()
_READ_RANGE_NOTE = (
    f"\nNote: Results truncated to {_MAX_READ_LINES} lines. Please narrow your line range.\n"
).encode()
_GROUP_TASKS = {"main_task", "plan_task", "review_filter_task", "memory_compression_task"}
_GROUP_CALLS = REPLAY_TOOLS | {"file_read", "code_comment", "task_done", DIAGRAM_TOOL_NAME}
_MAX_RESPONSE_CALLS = 128
_MAX_TOOL_NAME_CHARS = 128
_MAX_TOOL_NAMES = 128
_MAX_RETAINED_OBSERVATIONS = 4_096
_Observation = TypeVar("_Observation")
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
    "review_item_failed",
}


def dependency_path(path: str) -> str:
    """Keep paths comparable without retaining names read from tool arguments."""

    return hashlib.sha256(path.encode()).hexdigest()


def _replay_reason(tool: str) -> str:
    if tool in {"code_search", "file_find"}:
        return "search_tool"
    if tool == "file_read_diff":
        return "diff_read"
    return "evidence_action"


def _digest(value: object) -> bytes:
    return hashlib.sha256(canonical_json(value)).digest()


@dataclass(frozen=True, slots=True)
class _ReadObservation:
    path: str
    revision: str
    start: int
    requested_end: int | None
    total: int
    result_digest: bytes | None = field(repr=False)
    result_size: int = 0
    truncated: bool = False


def _read_observation(
    args: dict[str, Any], response: str, review_range: ReviewRange, *, ok: bool
) -> _ReadObservation:
    if not args.keys() <= {"file_path", "start_line", "end_line", "side"}:
        raise ReuseError("native read has unsupported arguments")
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
        raise ReuseError("native read has ambiguous path, side or range")
    revision = review_range.head
    if side == "old":
        revision = review_range.base
        prefix = f"SIDE: old\nREVISION: {revision}\n"
        if not response.startswith(prefix):
            raise ReuseError("native read old-side revision is unavailable")
        response = response.removeprefix(prefix)
    if not ok:
        failure = re.fullmatch(
            rf'file "{re.escape(path)}" has only ([0-9]{{1,10}}) lines, requested range '
            rf"{requested_start}-{requested_end or 0}",
            response,
        )
        if failure is None or not 1 <= (total := int(failure[1])) < requested_start:
            raise ReuseError("native read failure has no deterministic range outcome")
        return _ReadObservation(path, revision, requested_start, requested_end, total, None)
    header, truncation, source_range, _ = response.split("\n", 3)
    total_match = re.fullmatch(rf"File: {re.escape(path)} \(Total lines: ([0-9]{{1,10}})\)", header)
    range_match = _READ_RANGE.fullmatch(source_range)
    if (
        total_match is None
        or range_match is None
        or truncation not in {"IS_TRUNCATED: true", "IS_TRUNCATED: false"}
    ):
        raise ReuseError("native read has no matching file response")
    total = int(total_match[1])
    start, shown_end = map(int, range_match.groups())
    end = min(total, requested_end or total)
    if not start == requested_start <= shown_end <= end <= 1_000_000_000:
        raise ReuseError("native read response range does not match its inputs")
    raw = response.encode()
    if len(raw) > _MAX_READ_BODY_BYTES + _MAX_READ_METADATA_BYTES + len(path):
        raise ReuseError("native read exceeds its result budget")
    truncated = truncation == "IS_TRUNCATED: true"
    if truncated and not raw.endswith((_READ_LINE_NOTE, _READ_BODY_NOTE, _READ_RANGE_NOTE)):
        raise ReuseError("native read has an unrecognized truncation notice")
    return _ReadObservation(
        path,
        revision,
        requested_start,
        requested_end,
        total,
        hashlib.sha256(raw).digest(),
        len(raw),
        truncated,
    )


def _read_line(line: bytes) -> tuple[bytes, bool]:
    size = len(line) - int(line.endswith(b"\r"))
    if size <= _MAX_READ_LINE_BYTES:
        return line[:size], False
    cut = _MAX_READ_LINE_BYTES
    # The source has already been validated as UTF-8. Back off over continuation bytes.
    while (line[cut] & 0xC0) == 0x80:
        cut -= 1
    return line[:cut] + f" …[line truncated, {size - cut} more bytes omitted]".encode(), True


def _matches_read(observation: _ReadObservation, lines: list[bytes]) -> bool:
    if observation.total != len(lines):
        return False
    if observation.result_digest is None:
        return observation.start > len(lines)

    start = observation.start
    end = min(observation.requested_end or len(lines), len(lines))
    capped_end = min(end, start + _MAX_READ_LINES - 1)
    line_cut = body_cut = False
    body = bytearray()
    shown_end = start - 1
    for number in range(start, capped_end + 1):
        text, cut = _read_line(lines[number - 1])
        row = f"{number}|".encode() + text + b"\n"
        size = len(body) + len(row)
        if size > _MAX_READ_BODY_BYTES:
            body_cut = True
            break
        # An impossible short trace result cannot drive reconstruction of a larger body.
        if size > observation.result_size:
            return False
        body.extend(row)
        shown_end = number
        line_cut |= cut

    range_cut = capped_end < end
    truncated = "true" if line_cut or body_cut or range_cut else "false"
    header = (
        f"File: {observation.path} (Total lines: {observation.total})\n"
        f"IS_TRUNCATED: {truncated}\nLINE_RANGE: {start}-{shown_end}\n"
    ).encode()
    response = bytearray(header)
    response.extend(body)
    if line_cut:
        response.extend(_READ_LINE_NOTE)
    if body_cut:
        response.extend(_READ_BODY_NOTE)
    if range_cut:
        response.extend(_READ_RANGE_NOTE)
    return (
        len(response) == observation.result_size
        and hashlib.sha256(response).digest() == observation.result_digest
    )


def _verified_windows(observations: set[_ReadObservation], blob: bytes) -> set[_ReadObservation]:
    if b"\0" in blob:
        return set()
    try:
        blob.decode("utf-8")
    except UnicodeError:
        return set()
    lines = blob.split(b"\n") if blob else []
    return {observation for observation in observations if _matches_read(observation, lines)}


def _groups(value: object, selected: set[str]) -> dict[str, tuple[str, ...]]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_FILES:
        raise ReuseError("native group partition is unavailable")
    groups = {}
    seen = set()
    for group in value:
        files = group.get("files") if isinstance(group, dict) else None
        if (
            not isinstance(files, list)
            or not 1 <= len(files) <= min(MAX_GROUP_MEMBERS, len(selected))
            or any(
                not isinstance(path, str)
                or not literal_path(path)
                or path not in selected
                or path in seen
                for path in files
            )
            or len(set(files)) != len(files)
        ):
            raise ReuseError("native group partition is ambiguous")
        members = tuple(sorted(files))
        groups[",".join(members)] = members
        seen.update(members)
    if seen != selected:
        raise ReuseError("native groups do not cover selected files")
    return groups


@dataclass(slots=True)
class _GroupObservation:
    members: frozenset[str]
    main_request: bool = False
    reasons: set[str] = field(default_factory=set)
    summary_digest: bytes | None = None
    summary_conflict: bool = False
    diagram_called: bool = False
    requested_comments: int = 0
    observed_comments: int = 0
    reads: set[_ReadObservation] = field(default_factory=set)
    replays: set[ToolReplay] = field(default_factory=set)
    replay_overflow: bool = False


@dataclass(frozen=True, slots=True)
class DependencyAssessment:
    scopes: dict[str, DependencyScope]
    groups: BaselineGroups | None
    diagram_reads: frozenset[str] = field(default_factory=frozenset, repr=False)


def unqualified_groups(
    payload: dict[str, object],
    selected: set[str],
    reason: str,
    *,
    trace_observation: TraceObservation | None = None,
    completed: set[str] | None = None,
) -> DependencyAssessment:
    try:
        groups = _groups(payload.get("groups"), selected)
    except ValueError:
        raw = payload.get("groups")
        if completed is not None or not isinstance(raw, list) or not 1 <= len(raw) <= len(selected):
            return DependencyAssessment({}, None)
        total, reason = len(raw), "group_partition"
    else:
        total = (
            len(groups)
            if completed is None
            else sum(completed.issuperset(members) for members in groups.values())
        )
    reasons = ((reason, total),) if total else ()
    return DependencyAssessment({}, BaselineGroups(total, 0, reasons, trace_observation))


@dataclass(slots=True)
class NativeDependencies:
    """Keep only identities, counts and read digests while inspecting the native stream."""

    review_range: ReviewRange
    diagram: bool = False
    session_id: str = ""
    manifest_digest: bytes | None = None
    tools: Counter[str] = field(default_factory=Counter)
    evidence_attempted: Counter[str] = field(default_factory=Counter)
    evidence_completed: Counter[str] = field(default_factory=Counter)
    groups: dict[str, _GroupObservation] = field(default_factory=dict)
    trace_observation: TraceObservation | None = None
    done_items: dict[str, str] = field(default_factory=dict)
    failed_items: dict[str, str] = field(default_factory=dict)
    _group_members: set[str] = field(default_factory=set)
    _retained_observations: int = 0

    @classmethod
    def inspect(
        cls, home: Path, root: Path, review_range: ReviewRange, *, diagram: bool = False
    ) -> tuple[NativeDependencies | None, TraceObservation]:
        try:
            source = NativeTraceSource(home, root, review_range)
        except (OSError, ValueError, RecursionError):
            return None, TraceObservation("unavailable")
        with closing(source):
            dependencies = cls(review_range, diagram=diagram)
            observation = source.inspect(dependencies.observe)
        if observation.status != "passed":
            return None, observation
        dependencies.trace_observation = observation
        return dependencies, observation

    def observe(self, record: dict[str, Any]) -> None:
        kind = record.get("type")
        if not isinstance(kind, str) or kind not in _EVENTS:
            raise ReuseError("unsupported native dependency record")
        if kind == "session_start":
            session_id = record.get("sessionId")
            if not isinstance(session_id, str) or not RUN_ID.fullmatch(session_id):
                raise ReuseError("native session identity is unavailable")
            self.session_id = session_id
        elif kind == "session_end":
            manifest = record.get("run_manifest")
            if not isinstance(manifest, dict):
                raise ReuseError("native dependency terminal manifest is unavailable")
            self.manifest_digest = _digest(manifest)
        elif kind in {"llm_request", "llm_response", "tool_call", "llm_error"}:
            self._group_record(record, kind)
        else:
            path, fingerprint = record.get("filePath"), record.get("fingerprint")
            if (
                not isinstance(path, str)
                or not literal_path(path)
                or not isinstance(fingerprint, str)
                or not SHA_256.fullmatch(fingerprint)
                or path in self.done_items
                or path in self.failed_items
            ):
                raise ReuseError("native terminal item is ambiguous")
            if len(self.done_items) + len(self.failed_items) >= MAX_FILES:
                raise NativeTraceObservationLimit("native terminal items exceed their bound")
            items = self.done_items if kind == "review_item_done" else self.failed_items
            items[path] = fingerprint

    def verifies_terminal_items(
        self, completed: dict[str, tuple[str, str]], failed: dict[str, tuple[str, str]]
    ) -> bool:
        return self.done_items == {
            path: fingerprint for path, (_, fingerprint) in completed.items()
        } and self.failed_items == {path: fingerprint for path, (_, fingerprint) in failed.items()}

    def _group_record(self, record: dict[str, Any], kind: str) -> None:
        task, key = record.get("taskType"), record.get("filePath")
        if not isinstance(task, str) or not isinstance(key, str):
            raise ReuseError("native dependency group identity is unavailable")
        if task not in _GROUP_TASKS:
            if task not in {"grouping_task", "re_location_task"} or kind == "tool_call":
                raise ReuseError("native source dependencies have no attributable group")
            return
        group = self.groups.get(key)
        if group is None:
            parts = key.split(",", MAX_GROUP_MEMBERS)
            if len(parts) > min(MAX_GROUP_MEMBERS, MAX_FILES):
                raise NativeTraceObservationLimit("native group membership exceeds its bound")
            members = frozenset(parts)
            if (
                parts != sorted(members)
                or not self._group_members.isdisjoint(members)
                or any(not literal_path(path) for path in parts)
            ):
                raise ReuseError("native dependency group paths are ambiguous")
            if len(self._group_members) + len(members) > MAX_FILES:
                raise NativeTraceObservationLimit("native group membership exceeds its bound")
            self._group_members.update(members)
            group = self.groups[key] = _GroupObservation(members)
        if kind == "llm_request":
            group.main_request |= task == "main_task"
        elif kind == "llm_response":
            self._requested_tools(record.get("tool_calls"), group, task=task)
        elif kind == "llm_error":
            group.reasons.add("llm_error")
        else:
            self._tool(record, group)

    @staticmethod
    def _requested_tools(value: object, group: _GroupObservation, *, task: str) -> None:
        """Check model requests that native may reject before recording execution."""

        if value is None:
            return
        if not isinstance(value, list) or len(value) > _MAX_RESPONSE_CALLS:
            group.reasons.add("invalid_arguments")
            return
        for item in value:
            if not isinstance(item, dict) or not isinstance(name := item.get("name"), str):
                group.reasons.add("invalid_arguments")
            elif name == "approve_all_comments" and task == "review_filter_task":
                # Native recognizes this response without dispatching a tool or removing a finding.
                if item.get("arguments") != "{}":
                    group.reasons.add("invalid_arguments")
            elif name == "code_comment":
                group.requested_comments += 1
            elif name not in _GROUP_CALLS:
                group.reasons.add("unsupported_tool")

    def _tool(self, record: dict[str, Any], group: _GroupObservation) -> None:
        tool = record.get("tool_name")
        if not isinstance(tool, str):
            raise ReuseError("native dependency tool identity is unavailable")
        if len(tool) > _MAX_TOOL_NAME_CHARS or (
            tool not in self.tools and len(self.tools) >= _MAX_TOOL_NAMES
        ):
            raise NativeTraceObservationLimit("native tool identities exceed their bound")
        self.tools[tool] += 1
        ok = record.get("ok") is True
        if tool == "code_comment":
            group.observed_comments += 1
            if not ok:
                # The trace does not prove that an interrupted batch left every group untouched.
                group.reasons.add("comment_attribution")
                return
        if tool == DIAGRAM_TOOL_NAME:
            group.diagram_called = True
            if not self.diagram or not ok:
                group.reasons.add("failed_tool_call")
            return
        reason = "invalid_arguments"
        try:
            raw_args = record.get("arguments")
            if not isinstance(raw_args, str) or not isinstance(
                args := unique_json(raw_args.encode()), dict
            ):
                raise ReuseError("native dependency arguments are unavailable")
            action = self._evidence_action(tool, args, ok=ok)
            if not ok and tool != "file_read":
                group.reasons.add("failed_tool_call")
                return
            response = record.get("result")
            if not isinstance(response, str):
                raise ReuseError("native dependency response is unavailable")
            if action == "summary":
                reason = "evidence_action"
                if args != {"action": "summary"}:
                    raise ReuseError("unqualified evidence summary arguments")
                self._observe_summary(group, response)
            elif tool == "file_read":
                reason = "read_verification" if ok else "failed_tool_call"
                self._retain(
                    group.reads, _read_observation(args, response, self.review_range, ok=ok)
                )
            elif tool == "code_comment":
                reason = "comment_attribution"
                comments = args.get("comments")
                if not isinstance(comments, list) or not comments:
                    raise ReuseError("native comment origin is unavailable")
                for comment in comments:
                    path = comment.get("path") if isinstance(comment, dict) else None
                    if not isinstance(path, str) or path not in group.members:
                        raise ReuseError("native comment origin is unavailable")
            elif tool in REPLAY_TOOLS:
                if group.replay_overflow:
                    return
                reason = _replay_reason(tool)
                replay = observed_replay(tool, args, response)
                if len(group.replays) >= MAX_GROUP_REPLAYS and replay not in group.replays:
                    self._retained_observations -= len(group.replays)
                    group.replays.clear()
                    group.replay_overflow = True
                    group.reasons.add(reason)
                else:
                    self._retain(group.replays, replay)
            else:
                group.reasons.add("unsupported_tool")
        except ReuseSearchError as exc:
            group.reasons.add(exc.reason)
        except NativeTraceObservationLimit:
            raise
        except (TypeError, ValueError, RecursionError):
            if tool == "code_comment" and ok:
                # An ambiguously authored finding can be filed against a different group.
                reason = "comment_attribution"
            group.reasons.add(reason if ok else "failed_tool_call")

    def _observe_summary(self, group: _GroupObservation, response: str) -> None:
        """Retain one matching candidate and release it permanently on conflict."""

        if group.summary_conflict:
            return
        summary_digest = self._summary(response)
        if group.summary_digest is None:
            self._charge_observation()
            group.summary_digest = summary_digest
        elif group.summary_digest != summary_digest:
            group.summary_digest = None
            group.summary_conflict = True
            self._retained_observations -= 1

    def _charge_observation(self) -> None:
        """Charge a proof entry before retaining it across records."""

        if self._retained_observations >= _MAX_RETAINED_OBSERVATIONS:
            raise NativeTraceObservationLimit("native dependency observations exceed their bound")
        self._retained_observations += 1

    def _retain(self, entries: set[_Observation], value: _Observation) -> None:
        """Retain a distinct proof entry under the shared observation limit."""

        if value not in entries:
            self._charge_observation()
            entries.add(value)

    def _evidence_action(self, tool: str, args: dict[str, Any], *, ok: bool) -> str | None:
        if tool == TOOL_NAME:
            raw = args.get("action")
            action = (
                raw
                if isinstance(raw, str) and raw in ("summary", "list", "get")
                else UNATTRIBUTED_ACTION
            )
        elif tool == SEARCH_TOOL_NAME:
            action = "search"
        elif tool == COVERAGE_TOOL_NAME:
            action = "coverage"
        else:
            return None
        self.evidence_attempted[action] += 1
        if ok:
            self.evidence_completed[action] += 1
        return action

    def _summary(self, response: str) -> bytes:
        summary = unique_json(response.encode())
        if not isinstance(summary, dict):
            raise ReuseError("evidence summary is unavailable")
        if self.diagram and "diagram_output" in summary:
            status = summary.pop("diagram_output")
            if (
                not isinstance(status, dict)
                or status.keys() != {"state"}
                or not isinstance(status["state"], str)
                or status["state"] not in _DIAGRAM_SUMMARY_STATES
            ):
                raise ReuseError("diagram evidence summary is ambiguous")
        return _digest(summary)

    def scopes(
        self,
        root: Path,
        payload: dict[str, object],
        selected: set[str],
        evidence_actions: object,
        *,
        path_admitted: Callable[[str], bool],
        argument_admitted: Callable[[str], bool],
        store: EvidenceStore | None,
        diagram_owner: str | None = None,
        retain_diagram_reads: bool = False,
        file_summary: dict[str, object] | None = None,
        completed: set[str] | None = None,
    ) -> DependencyAssessment:
        """Join exact native groups to validated reads, leaving uncertain groups unknown."""

        try:
            groups = _groups(payload.get("groups"), selected)
        except ValueError:
            return unqualified_groups(payload, selected, "group_partition", completed=completed)

        complete_groups = (
            set(groups)
            if completed is None
            else {key for key, members in groups.items() if completed.issuperset(members)}
        )

        def all_unqualified(reason: str) -> DependencyAssessment:
            total = len(complete_groups)
            return DependencyAssessment(
                {}, BaselineGroups(total, 0, ((reason, total),) if total else ())
            )

        tool_calls = payload.get("tool_calls")
        manifest = payload.get("manifest")
        if (
            not isinstance(manifest, dict)
            or self.session_id != manifest.get("run_id")
            or self.manifest_digest != _digest(manifest)
            or (completed is None and self.failed_items)
        ):
            return unqualified_groups(
                payload,
                selected,
                "native_trace_corrupt",
                trace_observation=self.trace_observation,
                completed=completed,
            )
        if (
            not isinstance(tool_calls, dict)
            or not isinstance(by_tool := tool_calls.get("by_tool"), dict)
            or any(type(count) is not int for count in by_tool.values())
            or type(tool_calls.get("total")) is not int
            or tool_calls.get("by_tool") != self.tools
            or tool_calls.get("total") != self.tools.total()
        ):
            return all_unqualified("native_counters")
        if not complete_groups <= self.groups.keys() <= groups.keys():
            return all_unqualified("group_partition")
        if self.diagram and (
            diagram_owner not in selected
            or file_summary is None
            or any(
                group.diagram_called and diagram_owner not in groups[key]
                for key, group in self.groups.items()
            )
        ):
            return all_unqualified("diagram")
        warnings = payload.get("warnings", [])
        if (
            any(
                "comment_attribution" in group.reasons
                or group.requested_comments != group.observed_comments
                for group in self.groups.values()
            )
            or not isinstance(warnings, list)
            or any(
                not isinstance(warning, dict)
                or any(
                    name in warning.values()
                    for name in ("comment_refiled", "comment_args_repaired")
                )
                for warning in warnings
            )
        ):
            return all_unqualified("comment_attribution")
        actions = validate_action_counts(evidence_actions)
        if actions is None:
            if evidence_actions is not None or any(
                self.tools[tool] for tool in (TOOL_NAME, SEARCH_TOOL_NAME, COVERAGE_TOOL_NAME)
            ):
                return all_unqualified("evidence_counters")
        elif (
            Counter(actions["attempted"]) != self.evidence_attempted
            or Counter(actions["completed"]) != self.evidence_completed
        ):
            return all_unqualified("evidence_counters")
        expected_summary = _digest(file_summary) if file_summary is not None else None
        reasons = Counter[str]()
        candidates = {}
        owner_reads: set[_ReadObservation] = set()
        for key, group in self.groups.items():
            if key not in complete_groups:
                continue
            rejected = set(group.reasons)
            if not group.main_request:
                rejected.add("missing_main_request")
            if self.diagram and diagram_owner in groups[key]:
                # Submitting output alone adds no input dependency. Keep the
                # existing veto when diagram work also consumed other inputs.
                if group.reads or group.replays:
                    rejected.add("diagram")
                if retain_diagram_reads and group.main_request:
                    owner_reads = {
                        item
                        for item in group.reads
                        if item.revision == self.review_range.head
                        and not item.truncated
                        and item.path in selected
                        and item.path not in groups[key]
                        and path_admitted(item.path)
                    }
            if group.summary_conflict:
                rejected.add("evidence_action")
            elif group.summary_digest is None:
                rejected.add("no_evidence_summary")
            elif group.summary_digest != expected_summary:
                rejected.add("evidence_action")
            if any(not path_admitted(item.path) for item in group.reads):
                rejected.add("read_verification")
            if rejected:
                reasons.update(rejected)
            else:
                candidates[key] = group
        if not candidates and not owner_reads:
            return DependencyAssessment(
                {}, BaselineGroups(len(complete_groups), 0, tuple(sorted(reasons.items())))
            )
        try:
            reader = GitRepositoryReader(
                root,
                max_file_bytes=MAX_SOURCE_BYTES,
                deadline=monotonic() + SOURCE_SECONDS,
                command_timeout=5,
                local_only=True,
            )
        except (ValueError, OSError, TimeoutExpired, RecursionError):
            return all_unqualified("read_verification")
        try:
            reads = {item for group in candidates.values() for item in group.reads}
            verified, remaining = self._verify_reads(reader, reads, MAX_TOTAL_SOURCE_BYTES)
        except (ValueError, OSError, TimeoutExpired, RecursionError):
            verified, remaining = set(), 0
        replay_verifier = ReplayVerifier(reader, self.review_range, store, argument_admitted)
        scopes: dict[str, DependencyScope] = {}
        qualified = 0
        for key in sorted(candidates):
            group = candidates[key]
            rejected = set()
            rejected.update(
                "read_truncated" if item.truncated else "read_verification"
                for item in group.reads - verified
            )
            replays = tuple(
                sorted(group.replays, key=lambda item: (item.tool, item.arguments, item.result))
            )
            for replay in replays:
                if not replay_verifier.verifies(replay):
                    rejected.add(
                        replay_verifier.failure_reason(replay) or _replay_reason(replay.tool)
                    )
            if rejected:
                reasons.update(rejected)
                continue
            paths = {
                dependency_path(item.path)
                for item in group.reads
                if item.revision == self.review_range.head
            }
            scope = DependencyScope(groups[key], tuple(sorted(paths)), replays)
            scopes.update(dict.fromkeys(groups[key], scope))
            qualified += 1
        # Optional evidence must not consume the verification budget of eligible groups.
        diagram_reads: frozenset[str] = frozenset()
        if owner_reads and remaining:
            try:
                confirmed, _ = self._verify_reads(reader, owner_reads, remaining)
                diagram_reads = frozenset(item.path for item in confirmed)
            except (ValueError, OSError, TimeoutExpired, RecursionError):
                pass
        return DependencyAssessment(
            scopes,
            BaselineGroups(len(complete_groups), qualified, tuple(sorted(reasons.items()))),
            diagram_reads,
        )

    def _verify_reads(
        self, reader: GitRepositoryReader, reads: set[_ReadObservation], remaining: int
    ) -> tuple[set[_ReadObservation], int]:
        if not reads:
            return set(), remaining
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
        return verified, remaining
