"""Reproduce bounded observations from the qualified OCR read-only tool family."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from subprocess import TimeoutExpired
from typing import Any

from ocr_toolkit.evidence.mcp import (
    COVERAGE_TOOL_NAME,
    SEARCH_TOOL_NAME,
    TOOL_NAME,
    call_named_tool,
)
from ocr_toolkit.evidence.repository import (
    GitRepositoryReader,
    RepositoryEvidenceError,
    RepositoryObject,
)
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.local_incremental_state import (
    IncrementalError,
    IncrementalSearchError,
    ToolReplay,
    canonical_json,
    literal_path,
    unique_json,
    validated_replay_arguments,
)
from ocr_toolkit.review_range import ReviewRange

_EVIDENCE_TOOLS = {TOOL_NAME, SEARCH_TOOL_NAME, COVERAGE_TOOL_NAME}
_SIMPLE_DIFF = re.compile(r"diff --git a/([^ ]+) b/([^ ]+)\Z")
_EXTENSIONLESS = {
    "Makefile",
    "Dockerfile",
    "LICENSE",
    "Vagrantfile",
    "Containerfile",
    "BUILD",
    "WORKSPACE",
}
_MAX_MATCHES = 100
_MAX_RESULT_BYTES = 256 * 1024
_MAX_REPLAY_CALLS = 64
_SEARCH_CAP_PREFIX = f"Note: Showing the first {_MAX_MATCHES} matches across "


def _complete_evidence_result(tool: str, args: dict[str, Any], payload: dict[str, Any]) -> bool:
    if tool == SEARCH_TOOL_NAME:
        return (
            payload.get("schema_version") == "ocr.evidence-search/v1"
            and payload.get("truncated") is False
            and isinstance(matches := payload.get("matches"), list)
            and type(payload.get("returned")) is int
            and type(payload.get("total_matches")) is int
            and len(matches) == payload["returned"] == payload["total_matches"]
        )
    if tool == COVERAGE_TOOL_NAME:
        return (
            payload.get("schema_version") == "ocr.evidence-coverage-query/v1"
            and payload.get("state") == "complete"
            and payload.get("truncated") is False
        )
    if args.get("action") == "get":
        return (
            isinstance(record := payload.get("record"), dict)
            and isinstance(args.get("id"), str)
            and record.get("id") == args["id"]
        )
    return (
        args.get("cursor") in ("", None)
        and "next_cursor" in payload
        and payload["next_cursor"] is None
        and isinstance(records := payload.get("records"), list)
        and type(payload.get("returned")) is int
        and len(records) == payload["returned"]
    )


def _result_digest(tool: str, args: dict[str, Any], result: str) -> str:
    raw = result.encode()
    if not raw or len(raw) > _MAX_RESULT_BYTES:
        if tool == "code_search" and _capped_search(args, result):
            raise IncrementalSearchError("search_capped", "native capped search exceeds its budget")
        raise IncrementalError("incremental tool result exceeds its replay budget")
    if tool in _EVIDENCE_TOOLS:
        payload = unique_json(raw)
        if not isinstance(payload, dict) or not _complete_evidence_result(tool, args, payload):
            raise IncrementalError("incremental evidence result is incomplete or unstructured")
        raw = canonical_json(payload)
    return hashlib.sha256(raw).hexdigest()


def observed_replay(tool: str, args: dict[str, Any], result: str) -> ToolReplay:
    raw = canonical_json(args)
    validated_replay_arguments(tool, raw)
    return ToolReplay(
        tool,
        raw.decode(),
        _result_digest(tool, args, result),
        capped_search=tool == "code_search" and _capped_search(args, result),
    )


def _arg_texts(args: dict[str, Any]) -> Iterator[str]:
    for value in args.values():
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            yield from value


def _capped_search(args: dict[str, Any], result: str) -> bool:
    if args.get("side") == "old":
        return result.startswith("SIDE: old\nREVISION: ") and result.split("\n", 2)[-1].startswith(
            _SEARCH_CAP_PREFIX
        )
    return result.startswith(_SEARCH_CAP_PREFIX)


def _render_search(raw: bytes, revision: str) -> str:
    if not raw:
        return "No matches found"
    if not raw.endswith(b"\n"):
        raise IncrementalError("native search output is incomplete")
    prefix = f"{revision}:".encode()
    rows = raw[:-1].split(b"\n")
    matches: dict[str, list[str]] = {}
    for index, row in enumerate(rows):
        name, number, value = row.split(b"\0", 2)
        path = name.removeprefix(prefix).decode()
        if (
            not name.startswith(prefix)
            or not literal_path(path)
            or not number.isdigit()
            or b"\0" in value
        ):
            raise IncrementalError("native search match is ambiguous")
        lines = matches.setdefault(path, [])
        if index < _MAX_MATCHES:
            lines.append(f"{int(number)}|{value.decode()}\n")
    note = ""
    if len(rows) > _MAX_MATCHES:
        note = (
            f"{_SEARCH_CAP_PREFIX}{len(matches)} matching files. Some files are partially shown "
            "or omitted entirely. Narrow file_patterns to see the rest.\n"
        )
    return note + "".join(
        f"File: {path}\nMatch lines: {len(lines)}\n{''.join(lines)}\n"
        for path, lines in matches.items()
        if lines
    )


def _replayed_result_digests(tool: str, args: dict[str, Any], result: str) -> tuple[str, ...]:
    digest = _result_digest(tool, args, result)
    body = result.split("\n", 2)[-1] if args.get("side") == "old" else result
    if tool != "code_search" or body != "No matches found":
        return (digest,)
    # OCR can explain the search mode after an empty result. Reconstruct the
    # exact mode-specific text from the verified arguments, including old-side
    # framing, while retaining the legacy spelling.
    mode = (
        "regex (use_perl_regexp: true)."
        if args.get("use_perl_regexp", False)
        else "literal. If you intended a regex search, set use_perl_regexp: true."
    )
    return (digest, _result_digest(tool, args, f"{result}\nSearch mode: {mode}"))


def _find_files(tree: tuple[RepositoryObject, ...], query: str, case_sensitive: bool) -> str:
    query = query.replace("\\", "/")
    if not all(literal_path(entry.path) for entry in tree):
        raise IncrementalError("native file inventory cannot be rendered unambiguously")
    paths = [
        entry.path
        for entry in tree
        if "." in (name := PurePosixPath(entry.path).name) or name in _EXTENSIONLESS
    ]
    compare = str if case_sensitive else str.lower
    needle = compare(query)
    matches = [path for path in paths if needle in compare(PurePosixPath(path).name)]
    if not matches:
        matches = [path for path in paths if needle in compare(path)]
    if len(matches) > _MAX_MATCHES:
        raise IncrementalError("native file search exceeds the complete match limit")
    return "\n".join(matches) or "// The file was not found"


def _diff_blocks(raw: bytes) -> dict[str, str]:
    """Keep normal one-path blocks and the qualified native line projection."""

    blocks: dict[str, list[str]] = {}
    block: list[str] | None = None
    in_hunk = False
    for line in raw.decode().split("\n"):
        line = line.removesuffix("\r")
        if line.startswith("diff --git "):
            names = _SIMPLE_DIFF.fullmatch(line)
            block = None
            if names and names[1] == names[2] and literal_path(names[1]):
                block = blocks.setdefault(names[1], [])
                if block:
                    raise IncrementalError("native diff path is ambiguous")
            in_hunk = False
        if block is not None:
            in_hunk |= line.startswith("@@")
            if in_hunk or not line.startswith("index "):
                block.append(line)
    return {path: "\n".join(lines) for path, lines in blocks.items()}


@dataclass(slots=True)
class ReplayVerifier:
    """Match actual observations and re-evaluate them at the next immutable head."""

    reader: GitRepositoryReader
    review_range: ReviewRange
    store: EvidenceStore | None
    authorize_text: Callable[[str], bool]
    trees: dict[str, tuple[RepositoryObject, ...]] = field(default_factory=dict)
    _observed: dict[tuple[str, str], tuple[str, ...]] = field(default_factory=dict)
    _failures: dict[tuple[str, str], str | None] = field(default_factory=dict)
    _diffs: dict[str, str] | None = None

    def verifies(self, replay: ToolReplay) -> bool:
        key = (replay.tool, replay.arguments)
        if key not in self._observed:
            if len(self._observed) >= _MAX_REPLAY_CALLS:
                return False
            self._observed[key] = ()
            try:
                args = validated_replay_arguments(replay.tool, replay.arguments.encode())
                if all(self.authorize_text(value) for value in _arg_texts(args)):
                    self._failures[key] = None
                    self._observed[key] = _replayed_result_digests(
                        replay.tool, args, self._execute(replay.tool, args)
                    )
            except IncrementalSearchError as exc:
                self._failures[key] = exc.reason
            except (ValueError, OSError, TimeoutExpired, RecursionError):
                pass
        return replay.result in self._observed[key]

    def failure_reason(self, replay: ToolReplay) -> str | None:
        """Explain a failed search comparison without including its inputs or output."""

        key = (replay.tool, replay.arguments)
        if replay.result in self._observed.get(key, ()):
            return None
        reason = self._failures.get(key)
        if reason is None and replay.capped_search and key in self._failures:
            return "search_capped"
        return reason

    def _tree(self, revision: str) -> tuple[RepositoryObject, ...]:
        if revision not in self.trees:
            self.trees[revision] = self.reader.list_objects(revision, local_only=True)
        return self.trees[revision]

    def _execute(self, tool: str, args: dict[str, Any]) -> str:
        if tool in _EVIDENCE_TOOLS:
            if self.store is None:
                raise IncrementalError("incremental evidence store is unavailable")
            content = call_named_tool(self.store, tool, args).get("content")
            if (
                not isinstance(content, list)
                or len(content) != 1
                or not isinstance(content[0], dict)
                or not isinstance(text := content[0].get("text"), str)
            ):
                raise IncrementalError("incremental evidence replay has an unsupported result")
            return text
        if tool == "file_read_diff":
            if self._diffs is None:
                self._diffs = _diff_blocks(
                    self.reader.review_patch(self.review_range.base, self.review_range.head)
                )
            parts = []
            remaining = _MAX_RESULT_BYTES
            for path in args["path_array"]:
                if path not in self._diffs:
                    raise IncrementalError("native diff has a missing or ambiguous path")
                header = f"==== FILE: {path} ====\n"
                block = self._diffs[path]
                remaining -= len(header) + 1
                if len(block) > remaining:
                    raise IncrementalError("native diff exceeds the replay result budget")
                remaining -= len(block.encode())
                if remaining < 0:
                    raise IncrementalError("native diff exceeds the replay result budget")
                parts.extend((header, block, "\n"))
            return "".join(parts)
        old = args.get("side") == "old"
        revision = self.review_range.base if old else self.review_range.head
        tree = self._tree(revision)
        if tool == "file_find":
            result = _find_files(tree, args["query_name"], args.get("case_sensitive", False))
        else:
            if any(entry.is_submodule for entry in tree):
                raise IncrementalError("native search scope may follow Git submodules")
            regex = args.get("use_perl_regexp", False)
            try:
                raw_matches = self.reader.grep_tree(
                    revision,
                    args["search_text"],
                    tuple(args.get("file_patterns", ())),
                    case_sensitive=args.get("case_sensitive", False),
                    use_perl_regexp=regex,
                )
            except (RepositoryEvidenceError, TimeoutExpired) as exc:
                if regex:
                    raise IncrementalSearchError(
                        "search_regex", "native search regex could not be replayed completely"
                    ) from exc
                raise
            result = _render_search(raw_matches, revision)
        return f"SIDE: old\nREVISION: {revision}\n{result}" if old else result
