"""Read a bounded, run-bound projection of native OCR task and tool records."""

from __future__ import annotations

import json
import math
import os
import re
import stat
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, BinaryIO, Literal

from ocr_toolkit.common.filesystem import same_file_identity
from ocr_toolkit.review_range import ReviewRange

TRACE_SCHEMA = "ocr.native-trace/v2"
MAX_REPORTED_METRIC = (1 << 63) - 1
_USAGE_FIELDS = ("prompt_tokens", "completion_tokens", "cache_read_tokens", "cache_write_tokens")
MAX_TRACE_BYTES = 20_000_000
MAX_SOURCE_BYTES = 32_000_000
# Dependency observation discards each full request history after inspecting its record.
MAX_OBSERVED_SOURCE_BYTES = 128_000_000
MAX_RECORD_BYTES = 4_000_000
MAX_RECORDS = 10_000
MAX_DIRECTORY_ENTRIES = 8
_UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
_TASKS = frozenset(
    {
        "grouping_task",
        "plan_task",
        "main_task",
        "review_filter_task",
        "re_location_task",
        "memory_compression_task",
    }
)
_ROLES = frozenset({"system", "user", "assistant", "tool", "developer"})


class NativeTraceError(ValueError):
    """The native trace cannot be bound or safely projected."""


class _NativeTraceUnavailable(NativeTraceError):
    """A private, unambiguous trace source could not be opened."""


class NativeTraceObservationLimit(NativeTraceError):
    """The visitor reached its independent retained-state limit."""


@dataclass(frozen=True, slots=True)
class TraceObservation:
    """Carry only the outcome and value-free counters of dependency observation."""

    status: Literal["passed", "truncated", "unavailable", "corrupt"]
    source_bytes_read: int | None = None
    records_observed: int | None = None
    limit: (
        Literal["source bytes", "record bytes", "record count", "output bytes", "observer state"]
        | None
    ) = None

    def summary(self) -> str:
        """Render only fixed labels and observed sizes."""

        if self.records_observed is None or self.source_bytes_read is None:
            return "observation counts unavailable"
        counts = (
            f"{self.records_observed} records observed, {self.source_bytes_read} source bytes read"
        )
        return f"{counts}, {self.limit} limit reached" if self.limit else counts


@dataclass(frozen=True, slots=True)
class TraceCapture:
    """Keep projected bytes and value-free capture completeness separate."""

    content: bytes
    facts: dict[str, object]
    observation: TraceObservation


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise NativeTraceError("duplicate native record field")
        result[key] = value
    return result


def _invalid_constant(_value: str) -> None:
    raise NativeTraceError("non-finite native record")


def _private(metadata: os.stat_result, *, directory: bool) -> None:
    valid_type = stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode)
    if (
        not valid_type
        or metadata.st_uid != os.getuid()
        or stat.S_IMODE(metadata.st_mode) & 0o077
        or (not directory and metadata.st_nlink != 1)
    ):
        raise _NativeTraceUnavailable("unsafe native trace source")


def _same_snapshot(before: os.stat_result, current: os.stat_result) -> bool:
    """Compare file identity and mutation metadata from two snapshots."""

    return same_file_identity(before, current) and (
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) == (current.st_size, current.st_mtime_ns, current.st_ctime_ns)


def _calls(value: object, *, response: bool = False) -> list[dict[str, object]]:
    """Drop opaque provider replay/extensions; keep public tool arguments."""

    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 128:
        raise NativeTraceError("invalid native tool call list")
    result = []
    for call in value:
        if not isinstance(call, dict):
            raise NativeTraceError("invalid native tool call")
        # OCR persists response calls flattened, unlike calls inside messages.
        function = call if response else call.get("function")
        if (
            not isinstance(function, dict)
            or not isinstance(call.get("id"), str)
            or any(not isinstance(function.get(key), str) for key in ("name", "arguments"))
        ):
            raise NativeTraceError("invalid native tool call fields")
        if not response and call.get("type") != "function":
            raise NativeTraceError("unsupported native tool call type")
        result.append(
            {
                "id": call["id"],
                "type": "function",
                "function": {"name": function["name"], "arguments": function["arguments"]},
            }
        )
    return result


def _messages(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list) or len(value) > 2_048:
        raise NativeTraceError("invalid native message list")
    result = []
    for message in value:
        if (
            not isinstance(message, dict)
            or not isinstance(message.get("role"), str)
            or message["role"] not in _ROLES
        ):
            raise NativeTraceError("invalid native message")
        content = message.get("content")
        if content is not None and not isinstance(content, str):
            # The qualified text-review path uses text messages. Do not copy
            # image URLs, provider-specific objects or unknown replay formats.
            raise NativeTraceError("unsupported native message content")
        item: dict[str, object] = {"role": message["role"], "content": content}
        if "tool_call_id" in message:
            if not isinstance(message["tool_call_id"], str):
                raise NativeTraceError("invalid native tool response identity")
            item["tool_call_id"] = message["tool_call_id"]
        if "tool_calls" in message:
            item["tool_calls"] = _calls(message["tool_calls"])
        result.append(item)
    return result


def project_record(value: dict[str, Any]) -> dict[str, object] | None:
    """Select diagnostic task fields without config, credentials or reasoning payloads."""

    kind = value.get("type")
    if not isinstance(kind, str):
        raise NativeTraceError("invalid native record type")
    if any(not isinstance(value.get(key), str) for key in ("sessionId", "uuid", "timestamp")):
        raise NativeTraceError("invalid native record identity")
    common = ("type", "sessionId", "uuid", "parentUuid", "timestamp")
    result: dict[str, object] = {key: value[key] for key in common if key in value}
    if kind == "session_start":
        if any(
            not isinstance(value.get(key), str)
            for key in ("reviewMode", "diffFrom", "diffTo", "model")
        ):
            raise NativeTraceError("invalid native session header")
        result.update(
            {
                key: value[key]
                for key in ("reviewMode", "diffFrom", "diffTo", "model")
                if key in value
            }
        )
        result["schema_version"] = TRACE_SCHEMA
        return result
    if kind in {"llm_request", "llm_response", "llm_error", "tool_call"}:
        if (
            not isinstance(value.get("taskType"), str)
            or value["taskType"] not in _TASKS
            or not isinstance(value.get("filePath"), str)
        ):
            raise NativeTraceError("invalid native task identity")
        result.update(filePath=value["filePath"], taskType=value["taskType"])
        if kind in {"llm_request", "llm_error"}:
            if type(value.get("request_no")) is not int or value["request_no"] < 0:
                raise NativeTraceError("invalid native request number")
            result["request_no"] = value["request_no"]
            if kind == "llm_request":
                result["messages"] = _messages(value.get("messages"))
            elif not isinstance(value.get("error"), str):
                raise NativeTraceError("invalid native task error")
            else:
                result["error"] = value["error"]
        elif kind == "llm_response":
            if not isinstance(value.get("content"), str):
                raise NativeTraceError("invalid native response text")
            result.update(
                content=value["content"], tool_calls=_calls(value.get("tool_calls"), response=True)
            )
            if "usage" in value:
                if not isinstance(value["usage"], dict):
                    raise NativeTraceError("invalid native usage metadata")
                result["usage"] = {
                    key: _reported_number(value["usage"][key])
                    for key in _USAGE_FIELDS
                    if key in value["usage"]
                }
        else:
            if (
                any(
                    not isinstance(value.get(key), str)
                    for key in ("tool_name", "arguments", "result")
                )
                or type(value.get("ok")) is not bool
            ):
                raise NativeTraceError("invalid native tool result")
            result.update({key: value[key] for key in ("tool_name", "arguments", "result", "ok")})
        if kind in {"llm_response", "llm_error", "tool_call"} and "duration_ms" in value:
            result["duration_ms"] = _reported_number(value["duration_ms"])
        return result
    if kind == "session_end":
        paths = value.get("files_reviewed")
        if not isinstance(paths, list) or any(not isinstance(path, str) for path in paths):
            raise NativeTraceError("invalid native completion paths")
        if type(value.get("llm_failures")) is not int or value["llm_failures"] < 0:
            raise NativeTraceError("invalid native failure count")
        result.update(files_reviewed=paths, llm_failures=value["llm_failures"])
        if "duration_seconds" in value:
            result["duration_seconds"] = _reported_number(
                value["duration_seconds"], fractional=True
            )
        return result
    if kind in {"review_item_done", "review_item_failed", "review_item_reused"}:
        for key in ("filePath", "oldPath", "newPath", "fingerprint", "error"):
            if key in value:
                if not isinstance(value[key], str):
                    raise NativeTraceError("invalid native file checkpoint")
                result[key] = value[key]
        return result
    return None


def _reported_number(value: object, *, fractional: bool = False) -> int | float:
    """Keep bounded native-reported metrics; absent metadata is never invented."""

    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise NativeTraceError("invalid native numeric metadata")
    if (
        (not fractional and not isinstance(value, int))
        or not 0 <= value <= MAX_REPORTED_METRIC
        or not math.isfinite(value)
    ):
        raise NativeTraceError("invalid native numeric metadata")
    return value


@dataclass(frozen=True, slots=True)
class FileCheckpoints:
    """Observed native outcomes only, without authority over final coverage."""

    done: int
    reused: int
    failed: int


class NativeTraceSource:
    """Pin only this run's private HOME; never search the user's native registration."""

    def __init__(self, home: Path, repository: Path, review_range: ReviewRange) -> None:
        self._descriptor = -1
        self.repository = str(repository.resolve(strict=True))
        self.review_range = review_range
        descriptor = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            _private(os.fstat(descriptor), directory=True)
        except BaseException:
            os.close(descriptor)
            raise
        self._descriptor = descriptor

    def close(self) -> None:
        if self._descriptor >= 0:
            os.close(self._descriptor)
            self._descriptor = -1

    def capture(self, *, max_output_bytes: int = MAX_TRACE_BYTES) -> TraceCapture:
        """Read one unambiguous native session with hard input/output/record caps."""

        return self._capture(max_output_bytes=max_output_bytes)

    def inspect(self, observe: Callable[[dict[str, Any]], None]) -> TraceObservation:
        """Visit bound native records without retaining their serialized content."""

        try:
            return self._capture(max_output_bytes=None, observe=observe).observation
        except (OSError, _NativeTraceUnavailable):
            return TraceObservation("unavailable")

    def file_checkpoints(self, selected: frozenset[str]) -> FileCheckpoints | None:
        """Count a stable prefix without accepting it as a complete dependency trace."""

        outcomes: dict[str, str] = {}

        def observe(record: dict[str, Any]) -> None:
            """Reject conflicting or unbound checkpoints before exposing any counts."""

            kind = record.get("type")
            if not isinstance(kind, str):
                raise NativeTraceError("invalid native record type")
            if not kind.startswith("review_item_"):
                return
            item = project_record(record)
            path = item.get("filePath") if item else None
            fingerprint = item.get("fingerprint") if item else None
            if not isinstance(fingerprint, str) or not re.fullmatch("[0-9a-f]{64}", fingerprint):
                raise NativeTraceError("invalid native checkpoint identity")
            if not isinstance(path, str) or path not in selected or path in outcomes:
                raise NativeTraceError("unbound native checkpoint")
            outcomes[path] = kind

        facts = self._capture(max_output_bytes=None, observe=observe, live=True).facts
        if (
            not outcomes
            or facts["source_changed"]
            or facts["truncated"]
            or facts["records_omitted"]
        ):
            return None
        kinds = list(outcomes.values())
        return FileCheckpoints(
            kinds.count("review_item_done"),
            kinds.count("review_item_reused"),
            kinds.count("review_item_failed"),
        )

    def _capture(
        self,
        *,
        max_output_bytes: int | None,
        observe: Callable[[dict[str, Any]], None] | None = None,
        live: bool = False,
    ) -> TraceCapture:
        """Open this run's private session and revalidate the file after reading."""

        if self._descriptor < 0:
            raise _NativeTraceUnavailable("native trace source is closed")
        if max_output_bytes is not None and not 1 <= max_output_bytes <= MAX_TRACE_BYTES:
            raise NativeTraceError("invalid native trace output bound")
        with ExitStack() as stack:
            parent = self._descriptor
            encoded = self.repository.lstrip("/\\").replace("/", "-").replace("\\", "-")
            for part in (".opencodereview", "sessions", encoded):
                descriptor = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
                )
                stack.callback(os.close, descriptor)
                _private(os.fstat(descriptor), directory=True)
                parent = descriptor
            names = []
            with os.scandir(parent) as entries:
                for index, entry in enumerate(entries):
                    if index >= MAX_DIRECTORY_ENTRIES:
                        raise _NativeTraceUnavailable("native session inventory exceeds its bound")
                    if entry.name.endswith(".jsonl") and _UUID.fullmatch(entry.name[:-6]):
                        names.append(entry.name)
                        if len(names) > 1:
                            raise _NativeTraceUnavailable("native session identity is ambiguous")
            if not names:
                raise FileNotFoundError("native session is unavailable")
            descriptor = os.open(
                names[0], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
            )
            with os.fdopen(descriptor, "rb") as stream:
                before = os.fstat(stream.fileno())
                _private(before, directory=False)
                if live and before.st_size > MAX_SOURCE_BYTES:
                    raise _NativeTraceUnavailable("live trace exceeds its bound")
                capture = self._project(stream, names[0][:-6], max_output_bytes, observe)
                try:
                    after = os.fstat(stream.fileno())
                    _private(after, directory=False)
                    named = os.stat(names[0], dir_fd=parent, follow_symlinks=False)
                    changed = not (_same_snapshot(before, after) and _same_snapshot(before, named))
                except (OSError, _NativeTraceUnavailable):
                    if observe is None:
                        raise
                    changed = True
                facts = {
                    **capture.facts,
                    "source_bytes_observed": before.st_size,
                    "source_changed": changed,
                }
                observation = capture.observation
                if changed:
                    facts["status"] = "degraded"
                    observation = replace(observation, status="unavailable", limit=None)
                return TraceCapture(capture.content, facts, observation)

    def _project(
        self,
        stream: BinaryIO,
        session_id: str,
        max_output_bytes: int | None,
        observe: Callable[[dict[str, Any]], None] | None = None,
    ) -> TraceCapture:
        """Inspect one bounded record at a time and optionally retain diagnostic JSONL."""

        output = bytearray()
        read_bytes = records = retained = 0
        ended = complete = truncated = False
        limit = None
        max_source_bytes = MAX_OBSERVED_SOURCE_BYTES if observe is not None else MAX_SOURCE_BYTES
        previous: str | None = None
        identifiers: set[str] = set()
        while records < MAX_RECORDS:
            remaining = max_source_bytes - read_bytes
            line_limit = min(MAX_RECORD_BYTES, remaining)
            # One trailing byte distinguishes exact EOF from a larger source or record.
            line = stream.readline(line_limit + 1)
            if not line:
                break
            read_bytes += len(line)
            if len(line) > line_limit:
                limit = "source bytes" if remaining <= MAX_RECORD_BYTES else "record bytes"
                truncated = True
                break
            records += 1
            if not line.endswith(b"\n"):
                truncated = True
                if observe is not None:
                    break
            try:
                value = json.loads(
                    line.decode("utf-8"),
                    object_pairs_hook=_unique,
                    parse_constant=_invalid_constant,
                )
            except (ValueError, UnicodeError, RecursionError) as exc:
                if records == 1 and observe is None:
                    raise NativeTraceError("native trace header is unavailable") from exc
                break
            try:
                identifier = self._record_identity(
                    value, session_id, previous, identifiers, ended=ended
                )
                if observe is not None:
                    observe(value)
            except NativeTraceObservationLimit:
                limit = "observer state"
                truncated = True
                break
            except (ValueError, RecursionError):
                if observe is None:
                    raise
                break
            previous = identifier
            identifiers.add(identifier)
            ended = value.get("type") == "session_end"
            if observe is not None:
                retained += 1
                complete = ended
                continue
            try:
                projected = project_record(value)
                if projected is None:
                    continue
                encoded = (
                    json.dumps(
                        projected, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                    ).encode("utf-8")
                    + b"\n"
                )
            except (ValueError, TypeError, UnicodeError, RecursionError):
                if records == 1:
                    raise NativeTraceError("native trace header cannot be projected") from None
                continue
            assert max_output_bytes is not None
            if len(output) + len(encoded) > max_output_bytes:
                limit = "output bytes"
                truncated = True
                break
            output.extend(encoded)
            retained += 1
            complete = ended
        else:
            if stream.read(1):
                read_bytes += 1
                limit = "record count"
                truncated = True
        passed = complete and not truncated and records == retained
        status = "passed" if passed else "truncated" if limit else "corrupt"
        return TraceCapture(
            bytes(output),
            {
                "status": "passed" if passed else "degraded",
                "records_observed": records,
                "records_retained": retained,
                "records_omitted": records - retained,
                "session_complete": complete,
                "source_bytes_read": read_bytes,
                "truncated": truncated,
            },
            TraceObservation(status, read_bytes, records, limit),
        )

    def _record_identity(
        self,
        value: Any,
        session_id: str,
        previous: str | None,
        identifiers: set[str],
        *,
        ended: bool,
    ) -> str:
        """Bind the first record to this run and require each unique successor."""

        if not isinstance(value, dict) or value.get("sessionId") != session_id:
            raise NativeTraceError("native record belongs to another run")
        if previous is None:
            if (
                value.get("type"),
                value.get("reviewMode"),
                value.get("diffFrom"),
                value.get("diffTo"),
                value.get("cwd"),
            ) != (
                "session_start",
                "range",
                self.review_range.base,
                self.review_range.head,
                self.repository,
            ):
                raise NativeTraceError("native session is not bound to the requested range")
        elif value.get("type") == "session_start" or ended:
            raise NativeTraceError("native session ordering is invalid")
        identifier = value.get("uuid")
        if (
            not isinstance(identifier, str)
            or _UUID.fullmatch(identifier) is None
            or identifier in identifiers
            or value.get("parentUuid") != previous
        ):
            raise NativeTraceError("native session record chain is invalid")
        return identifier
