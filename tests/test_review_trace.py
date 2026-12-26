"""Private native traces are bounded projections, never replay or review authority."""

from __future__ import annotations

import json
import os
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from ocr_toolkit import local_incremental_dependencies, review_trace
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.local_incremental_dependencies import NativeDependencies, unqualified_groups
from ocr_toolkit.review_debug import DebugBundle
from ocr_toolkit.review_range import ReviewRange
from ocr_toolkit.review_trace import NativeTraceError, NativeTraceSource

RANGE = ReviewRange("a" * 40, "b" * 40)
SESSION = "00000000-0000-4000-8000-000000000001"
SENTINEL = "synthetic-private-replay-sentinel"


@pytest.mark.parametrize("index", [2, 3, 4])
@pytest.mark.parametrize("value", [0, 1250, (1 << 63) - 1])
def test_native_duration_is_preserved_as_reported(index, value):
    row = records(Path("/synthetic/repository"))[index]
    row["duration_ms"] = value
    projected = review_trace.project_record(row)
    assert projected["duration_ms"] == value
    assert "request_no" not in projected if index != 4 else projected["request_no"] == 2


def test_usage_keeps_only_available_known_fields_and_no_replay():
    row = records(Path("/synthetic/repository"))[2]
    assert "usage" not in review_trace.project_record(row)
    row["usage"] = {
        "prompt_tokens": 1000,
        "completion_tokens": 40,
        "cache_read_tokens": 800,
        "native_payload": SENTINEL,
    }
    projected = review_trace.project_record(row)
    assert projected["usage"] == {
        "prompt_tokens": 1000,
        "completion_tokens": 40,
        "cache_read_tokens": 800,
    }
    assert "cache_write_tokens" not in projected["usage"]
    assert SENTINEL not in json.dumps(projected)


@pytest.mark.parametrize("value", [True, -1, 1.25, float("nan"), float("inf"), 1 << 63, {}, "1250"])
@pytest.mark.parametrize("field", ["duration_ms", "usage"])
def test_invalid_metric_is_not_reinterpreted_or_reflected(value, field):
    row = records(Path("/synthetic/repository"))[2]
    row[field] = {"prompt_tokens": value} if field == "usage" else value
    with pytest.raises(NativeTraceError, match="numeric metadata"):
        review_trace.project_record(row)


def test_metric_failure_marks_capture_degraded_without_rewriting_other_records(native):
    home, repository, path, rows = native
    rows[2]["usage"] = {"prompt_tokens": True}
    write_rows(path, rows)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        capture = source.capture()
    assert capture.facts["status"] == "degraded"
    assert capture.facts["records_omitted"] == 1
    assert b'"type":"tool_call"' in capture.content


@pytest.mark.parametrize("value", [0, 1.125])
def test_session_duration_preserves_native_units(value):
    row = records(Path("/synthetic/repository"))[6]
    row["duration_seconds"] = value
    assert review_trace.project_record(row)["duration_seconds"] == value


def test_private_schema_snapshot_is_definition_evidence_not_wire_proof(tmp_path):
    import hashlib

    from ocr_toolkit.diagrams.contracts import bounded_json

    bundle = DebugBundle(tmp_path / "debug", other_outputs=())
    try:
        bundle.capture_diagram_definition()
        payload = json.loads((tmp_path / "debug/mcp-tools.json").read_bytes())
        assert payload["origin"] == "toolkit-mcp-definition"
        assert payload["provider_wire_observed"] is False
        definition = payload["tools"][0]
        assert (
            definition["schema_sha256"]
            == hashlib.sha256(bounded_json(definition["inputSchema"])).hexdigest()
        )
        assert bundle.artifacts["mcp-tools.json"]["status"] == "passed"
    finally:
        bundle.close()


def test_optional_schema_capture_failure_has_no_review_authority(tmp_path, monkeypatch):
    from ocr_toolkit.diagrams import mcp

    def fail():
        raise RuntimeError(SENTINEL)

    monkeypatch.setattr(mcp, "diagram_tool_definition", fail)
    bundle = DebugBundle(tmp_path / "debug", other_outputs=())
    try:
        bundle.capture_diagram_definition()
        assert bundle.artifacts["mcp-tools.json"]["status"] == "unavailable"
        assert not (tmp_path / "debug/mcp-tools.json").exists()
    finally:
        bundle.close()


def records(repository: Path) -> list[dict[str, Any]]:
    """Use OCR 1.13.3's distinct response/message call and completion shapes."""

    call = {"id": "call", "name": "file_read_diff", "arguments": '{"paths":["b.py"]}'}
    rows = [
        {
            "type": "session_start",
            "reviewMode": "range",
            "diffFrom": RANGE.base,
            "diffTo": RANGE.head,
            "model": "synthetic-model",
            "cwd": str(repository.resolve()),
            "config": SENTINEL,
        },
        {
            "type": "llm_request",
            "filePath": "a.py",
            "taskType": "main_task",
            "request_no": 1,
            "messages": [
                {"role": "user", "content": "Review frozen diffs", "native_payload": SENTINEL},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call",
                            "type": "function",
                            "function": {"name": call["name"], "arguments": call["arguments"]},
                            "extra_content": SENTINEL,
                        }
                    ],
                    "reasoning_content": SENTINEL,
                },
                {"role": "tool", "tool_call_id": "call", "content": "Frozen cross-group diff"},
            ],
        },
        {
            "type": "llm_response",
            "filePath": "a.py",
            "taskType": "main_task",
            "content": "",
            "tool_calls": [{**call, "extra_content": SENTINEL}],
            "native_payload": SENTINEL,
            "reasoning_content": SENTINEL,
        },
        {
            "type": "tool_call",
            "filePath": "a.py",
            "taskType": "main_task",
            "tool_name": "file_read_diff",
            "arguments": call["arguments"],
            "result": "Error: diff not found",
            "ok": True,
        },
        {
            "type": "llm_error",
            "filePath": "a.py",
            "taskType": "main_task",
            "request_no": 2,
            "error": "Synthetic provider failure",
        },
        {"type": "review_item_failed", "filePath": "a.py", "error": "Synthetic failure"},
        {"type": "session_end", "files_reviewed": ["a.py"], "llm_failures": 1},
    ]
    for index, row in enumerate(rows):
        row.update(
            sessionId=SESSION,
            uuid=f"10000000-0000-4000-8000-{index:012x}",
            parentUuid=rows[index - 1]["uuid"] if index else None,
            timestamp="2026-10-29T12:00:00Z",
        )
    return rows


def write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write synthetic upstream JSONL with private permissions."""

    path.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
    path.chmod(0o600)


@pytest.fixture
def native(tmp_path: Path) -> tuple[Path, Path, Path, list[dict[str, Any]]]:
    repository = tmp_path / "repository"
    repository.mkdir()
    home = tmp_path / "session-home"
    home.mkdir(mode=0o700)
    parent = home
    for name in (
        ".opencodereview",
        "sessions",
        str(repository.resolve()).lstrip("/").replace("/", "-"),
    ):
        parent = parent / name
        parent.mkdir(mode=0o700)
    path = parent / f"{SESSION}.jsonl"
    rows = records(repository)
    write_rows(path, rows)
    return home, repository, path, rows


def test_projection_retains_actual_context_without_replay_or_auth(native) -> None:
    home, repository, path, rows = native
    # The source owner has no reason to open native authentication/config files.
    (home / ".opencodereview" / "credentials.json").write_text(SENTINEL)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        capture = source.capture()
    assert capture.facts["status"] == "passed"
    assert capture.facts["session_complete"] is True
    assert capture.facts["records_retained"] == len(rows)
    assert SENTINEL.encode() not in capture.content
    projected = [json.loads(line) for line in capture.content.splitlines()]
    assert projected[0]["schema_version"] == review_trace.TRACE_SCHEMA
    assert projected[2]["tool_calls"] == projected[1]["messages"][1]["tool_calls"]
    assert projected[3]["result"] == "Error: diff not found" and projected[3]["ok"] is True
    assert projected[4]["error"] == "Synthetic provider failure"
    assert projected[-1]["files_reviewed"] == ["a.py"]
    assert capture.facts["source_bytes_observed"] == path.stat().st_size
    assert capture.facts["source_changed"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("diffFrom", "c" * 40),
        ("diffTo", "c" * 40),
        ("cwd", "/other"),
        ("reviewMode", "workspace"),
        ("type", "llm_request"),
        ("sessionId", "00000000-0000-4000-8000-000000000002"),
        ("uuid", "invalid"),
        ("parentUuid", SESSION),
        ("model", {}),
    ],
)
def test_unproven_native_identity_rejected(native, field, value) -> None:
    home, repository, path, rows = native
    rows[0][field] = value
    write_rows(path, rows)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        with pytest.raises(NativeTraceError):
            source.capture()


@pytest.mark.parametrize("kind", ["foreign", "chain", "duplicate", "restart", "after-end"])
def test_session_chain_and_order_rejected(native, kind) -> None:
    home, repository, path, rows = native
    if kind == "foreign":
        rows[1]["sessionId"] = "other"
    elif kind == "chain":
        rows[1]["parentUuid"] = None
    elif kind == "duplicate":
        rows[1]["uuid"] = rows[0]["uuid"]
    elif kind == "restart":
        rows[1]["type"] = "session_start"
    else:
        rows[-2]["type"] = "session_end"
    write_rows(path, rows)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        with pytest.raises(NativeTraceError):
            source.capture()
        assert source.inspect(lambda _: None).status == "corrupt"


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo", "directory", "public"])
def test_hostile_native_files_rejected_without_blocking(native, kind) -> None:
    home, repository, path, _ = native
    original = path.with_suffix(".saved")
    path.rename(original)
    if kind == "symlink":
        path.symlink_to(original)
    elif kind == "hardlink":
        path.hardlink_to(original)
    elif kind == "fifo":
        os.mkfifo(path, mode=0o600)
    elif kind == "directory":
        path.mkdir(mode=0o700)
    else:
        path.write_text("public")
        path.chmod(0o644)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        with pytest.raises((OSError, NativeTraceError)):
            source.capture()
        assert source.inspect(lambda _: None).status == "unavailable"


@pytest.mark.parametrize("level", [0, 1, 2])
def test_symlink_source_ancestors_rejected(native, level) -> None:
    home, repository, path, _ = native
    ancestor = path.parents[level]
    moved = ancestor.with_name(ancestor.name + "-moved")
    ancestor.rename(moved)
    ancestor.symlink_to(moved, target_is_directory=True)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        with pytest.raises(OSError):
            source.capture()


@pytest.mark.parametrize("kind", ["missing", "ambiguous", "inventory"])
def test_native_inventory_must_be_bounded_and_unambiguous(native, kind) -> None:
    home, repository, path, _ = native
    if kind == "missing":
        path.unlink()
    elif kind == "ambiguous":
        (path.parent / "00000000-0000-4000-8000-000000000002.jsonl").write_text("")
    else:
        for index in range(review_trace.MAX_DIRECTORY_ENTRIES):
            (path.parent / f"other-{index}").touch()
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        with pytest.raises((FileNotFoundError, NativeTraceError)):
            source.capture()


@pytest.mark.parametrize(
    "tail",
    [b'{"duplicate":1,"duplicate":2}\n', b'{"value":NaN}\n', b"\xff\n", b"{broken\n"],
)
def test_malformed_tail_retains_only_valid_prefix(native, tail) -> None:
    home, repository, path, rows = native
    write_rows(path, rows[:1])
    with path.open("ab") as stream:
        stream.write(tail)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        capture = source.capture()
        observation = source.inspect(lambda _: None)
    assert capture.facts["status"] == "degraded"
    assert capture.facts["session_complete"] is False
    assert len(capture.content.splitlines()) == 1
    assert observation.status == "corrupt"
    assert observation.records_observed == 2
    assert observation.source_bytes_read == path.stat().st_size


@pytest.mark.parametrize("kind", ["unknown", "type", "surrogate", "end", "no-newline"])
def test_unsupported_records_and_incomplete_session_are_explicit(native, kind) -> None:
    home, repository, path, rows = native
    if kind == "unknown":
        rows[1]["type"] = "future-event"
    elif kind == "type":
        rows[1]["messages"][0]["role"] = []
    elif kind == "surrogate":
        rows[1]["messages"][0]["content"] = "\ud800"
    elif kind == "end":
        rows[-1]["files_reviewed"] = 1
    write_rows(path, rows)
    if kind == "no-newline":
        path.write_bytes(path.read_bytes()[:-1])
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        capture = source.capture()
    assert capture.facts["status"] == "degraded"
    assert all(isinstance(json.loads(line), dict) for line in capture.content.splitlines())
    if kind == "end":
        assert capture.facts["session_complete"] is False
    else:
        assert capture.facts["session_complete"] is True


@pytest.mark.parametrize("bound", ["output", "source", "record", "count"])
def test_streaming_limits_retain_complete_json_records(native, monkeypatch, bound) -> None:
    home, repository, path, _rows = native
    header_size = len(path.read_bytes().splitlines(keepends=True)[0])
    if bound == "source":
        monkeypatch.setattr(review_trace, "MAX_SOURCE_BYTES", header_size + 1)
    elif bound == "record":
        monkeypatch.setattr(review_trace, "MAX_RECORD_BYTES", header_size + 1)
    elif bound == "count":
        monkeypatch.setattr(review_trace, "MAX_RECORDS", 1)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        capture = source.capture(max_output_bytes=header_size if bound == "output" else 20_000_000)
    assert capture.facts["status"] == "degraded"
    assert capture.facts["truncated"] is True
    assert capture.facts["session_complete"] is False
    assert len(capture.content.splitlines()) == 1


@pytest.mark.parametrize(
    ("name", "limit"),
    [
        ("MAX_OBSERVED_SOURCE_BYTES", "source bytes"),
        ("MAX_RECORD_BYTES", "record bytes"),
        ("MAX_RECORDS", "record count"),
    ],
)
def test_dependency_observation_accepts_exact_bounds_and_rejects_overflow(
    native, monkeypatch, name, limit
) -> None:
    """Prove exact EOF and a one-unit overflow for each observation bound."""

    home, repository, path, rows = native
    exact = {
        "MAX_OBSERVED_SOURCE_BYTES": path.stat().st_size,
        "MAX_RECORD_BYTES": max(map(len, path.read_bytes().splitlines(keepends=True))),
        "MAX_RECORDS": len(rows),
    }[name]
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        monkeypatch.setattr(review_trace, name, exact)
        observation = source.inspect(lambda _: None)
        assert observation == review_trace.TraceObservation(
            "passed", path.stat().st_size, len(rows)
        )
        monkeypatch.setattr(review_trace, name, exact - 1)
        observation = source.inspect(lambda _: None)
        assert observation.status == "truncated"
        assert observation.limit == limit


@pytest.mark.parametrize("extra_bytes", [0, 1])
def test_large_dependency_observation_is_independent_of_diagnostic_caps(
    native, extra_bytes, monkeypatch
) -> None:
    """Stream real JSONL past the old bound and preserve individual group decisions."""

    home, repository, path, original = native
    manifest = {"run_id": SESSION, "terminal_state": "complete"}
    rows = [
        original[0],
        *(
            {**original[1], "filePath": "a.py" if index % 2 else "b.py", "messages": []}
            for index in range(10)
        ),
        original[4],  # a.py had an LLM failure.
        {
            **original[2],
            "filePath": "b.py",
            "tool_calls": [
                {"id": "unsupported", "name": "unregistered_review_tool", "arguments": "{}"}
            ],
        },
        {**original[-1], "files_reviewed": ["a.py", "b.py"], "run_manifest": manifest},
    ]
    for index, row in enumerate(rows):
        row["uuid"] = f"10000000-0000-4000-8000-{index:012x}"
        row["parentUuid"] = rows[index - 1]["uuid"] if index else None
    empty_message = {"role": "user", "content": ""}
    for row in rows[1:11]:
        row["messages"] = [empty_message]
    overhead = sum(len(json.dumps(row)) + 1 for row in rows)
    target_bytes = review_trace.MAX_SOURCE_BYTES + extra_bytes
    chunk, remainder = divmod(target_bytes - overhead, 10)
    history = "x" * chunk
    for index, row in enumerate(rows[1:11]):
        row["messages"] = [
            {"role": "user", "content": history + ("x" if index < remainder else "")}
        ]
    with path.open("wb") as stream:
        for row in rows:
            stream.write(json.dumps(row).encode() + b"\n")
    assert path.stat().st_size == target_bytes

    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        capture = source.capture()
        with monkeypatch.context() as legacy:
            legacy.setattr(review_trace, "MAX_OBSERVED_SOURCE_BYTES", review_trace.MAX_SOURCE_BYTES)
            smaller = source.inspect(lambda _: None)
            assert smaller.status == ("truncated" if extra_bytes else "passed")
            assert smaller.limit == ("source bytes" if extra_bytes else None)
    assert capture.facts["truncated"] is True
    assert capture.facts["session_complete"] is False
    assert len(capture.content) <= review_trace.MAX_TRACE_BYTES
    assert len(capture.content) > review_trace.MAX_TRACE_BYTES - review_trace.MAX_RECORD_BYTES

    dependencies, observation = NativeDependencies.inspect(home, repository, RANGE)
    assert observation == review_trace.TraceObservation("passed", target_bytes, len(rows))
    assert dependencies is not None
    assert dependencies.groups["a.py"].reasons == {"llm_error"}
    assert dependencies.groups["b.py"].reasons == {"unsupported_tool"}
    assessment = dependencies.scopes(
        repository,
        {
            "tool_calls": {"by_tool": {}, "total": 0},
            "manifest": manifest,
            "groups": [{"files": ["a.py"]}, {"files": ["b.py"]}],
        },
        {"a.py", "b.py"},
        None,
        path_admitted=lambda _: True,
        argument_admitted=lambda _: True,
        store=None,
    )
    assert assessment.groups is not None
    assert dict(assessment.groups.reasons) == {
        "llm_error": 1,
        "no_evidence_summary": 2,
        "unsupported_tool": 1,
    }


@pytest.mark.parametrize(
    ("kind", "status"),
    [
        ("missing", "unavailable"),
        ("interrupted", "corrupt"),
        ("missing-terminal", "corrupt"),
        ("oversized", "truncated"),
    ],
)
def test_failed_dependency_observation_reports_only_fixed_reason_and_counts(
    native, monkeypatch, kind, status
) -> None:
    """Keep source text out of the incremental baseline reason line."""

    home, repository, path, rows = native
    rows[-1].update(run_manifest={"run_id": SESSION}, parentUuid=rows[1]["uuid"])
    terminal = [] if kind in {"interrupted", "missing-terminal"} else rows[-1:]
    write_rows(path, [*rows[:2], *terminal])
    if kind == "missing":
        path.unlink()
    elif kind == "interrupted":
        with path.open("ab") as stream:
            stream.write(SENTINEL.encode())
    elif kind == "oversized":
        monkeypatch.setattr(review_trace, "MAX_RECORD_BYTES", 512)
    dependencies, observation = NativeDependencies.inspect(home, repository, RANGE)
    assert dependencies is None
    assert observation.status == status
    reason = f"native_trace_{status}"
    assessment = unqualified_groups(
        {"groups": [{"files": ["a.py"]}]}, {"a.py"}, reason, trace_observation=observation
    )
    assert assessment.groups is not None
    assert assessment.groups.payload()["reasons"] == {reason: 1}
    _, line = assessment.groups.lines()
    assert f"{reason} 1" in line
    if kind == "missing":
        assert "observation counts unavailable" in line
    else:
        assert f"{observation.records_observed} records observed" in line
        assert f"{observation.source_bytes_read} source bytes read" in line
    assert SENTINEL not in line


@pytest.mark.parametrize(
    ("kind", "bound"),
    [
        ("paths", "MAX_FILES"),
        ("tool count", "_MAX_TOOL_NAMES"),
        ("tool length", "_MAX_TOOL_NAME_CHARS"),
        ("proof entries", "_MAX_RETAINED_OBSERVATIONS"),
    ],
)
def test_dependency_observer_bounds_retained_identities_and_proofs(
    native, monkeypatch, kind, bound
) -> None:
    """Keep retained dependency state bounded independently of source bytes."""

    home, repository, path, rows = native
    for row in rows[2:4]:
        row.update(
            type="tool_call",
            tool_name=TOOL_NAME,
            arguments='{"action":"summary"}',
            result="{}",
            ok=True,
        )
    rows[4].update(type="session_end", run_manifest={"run_id": SESSION})
    exact = 2
    if kind == "paths":
        rows[3]["filePath"] = "b.py"
    elif kind == "tool count":
        rows[3]["tool_name"] = "task_done"
    elif kind == "tool length":
        exact = len(TOOL_NAME)
    else:
        rows[3]["filePath"] = "b.py"
    write_rows(path, rows[:5])

    monkeypatch.setattr(local_incremental_dependencies, bound, exact)
    dependencies, observation = NativeDependencies.inspect(home, repository, RANGE)
    assert dependencies is not None
    assert observation.status == "passed"

    monkeypatch.setattr(local_incremental_dependencies, bound, exact - 1)
    dependencies, observation = NativeDependencies.inspect(home, repository, RANGE)
    assert dependencies is None
    assert observation.status == "truncated"
    assert observation.limit == "observer state"
    assert observation.records_observed in {3, 4}


def test_dependency_observer_reports_overlap_at_exact_membership_limit(native, monkeypatch) -> None:
    """Distinguish overlapping groups from valid membership beyond the budget."""

    home, repository, path, rows = native
    rows[2].update(type="llm_request", filePath="b.py", messages=[])
    rows[3].update(type="llm_request", filePath="a.py,b.py", messages=[])
    rows[4].update(type="session_end", run_manifest={"run_id": SESSION})
    write_rows(path, rows[:5])
    monkeypatch.setattr(local_incremental_dependencies, "MAX_FILES", 2)

    dependencies, observation = NativeDependencies.inspect(home, repository, RANGE)
    assert dependencies is None
    assert observation.status == "corrupt"
    assert observation.limit is None
    assert observation.records_observed == 4


def test_partition_fallback_keeps_independent_trace_counts() -> None:
    """An invalid partition can still report independently measured trace limits."""

    observation = review_trace.TraceObservation("truncated", 42, 3, "record bytes")
    assessment = unqualified_groups(
        {"groups": [{"files": ["a.py", "a.py"]}]},
        {"a.py", "b.py"},
        "native_trace_truncated",
        trace_observation=observation,
    )
    assert assessment.groups is not None
    assert assessment.groups.payload()["reasons"] == {"group_partition": 1}
    assert assessment.groups.lines()[1] == (
        "Unqualified groups by reason: group_partition 1 "
        "(3 records observed, 42 source bytes read, record bytes limit reached)."
    )


def test_pinned_session_home_survives_path_replacement_and_closes(native) -> None:
    home, repository, _, _ = native
    source = NativeTraceSource(home, repository, RANGE)
    home.rename(home.with_name("original-home"))
    home.mkdir(mode=0o700)
    try:
        assert source.capture().facts["status"] == "passed"
        assert list(home.iterdir()) == []
    finally:
        source.close()
        source.close()
    with pytest.raises(NativeTraceError, match="closed"):
        source.capture()


def test_debug_capture_failure_is_advisory(native, tmp_path) -> None:
    home, repository, path, _ = native
    bundle = DebugBundle(tmp_path / "debug", other_outputs=())
    try:
        bundle.bind_native_session(home, repository, RANGE)
        path.chmod(0o644)
        bundle.capture_native_trace()
        bundle.flush(complete=True)
        journal = json.loads((bundle.directory / "journal.json").read_bytes())
        assert journal["complete"] is True
        assert journal["artifacts"]["native-trace.jsonl"]["status"] == "unavailable"
        assert not (bundle.directory / "native-trace.jsonl").exists()
    finally:
        bundle.close()


@pytest.mark.parametrize("bind", [False, True])
def test_failed_or_absent_binding_keeps_its_diagnostic_state(native, tmp_path, bind) -> None:
    home, repository, _, _ = native
    bundle = DebugBundle(tmp_path / "debug", other_outputs=())
    try:
        if bind:
            home.chmod(0o755)
            bundle.bind_native_session(home, repository, RANGE)
        bundle.capture_native_trace()
        assert bundle.artifacts["native-trace.jsonl"]["status"] == (
            "unavailable" if bind else "not-run"
        )
    finally:
        bundle.close()


@pytest.mark.parametrize("change", ["append", "replace", "unlink"])
@pytest.mark.parametrize("inspect", [False, True])
def test_source_changes_cannot_be_reported_as_complete_capture(
    native, monkeypatch, change, inspect
) -> None:
    home, repository, path, rows = native
    size = path.stat().st_size
    project = NativeTraceSource._project

    def change_after_read(self, stream, session_id, max_output_bytes, observe=None):
        result = project(self, stream, session_id, max_output_bytes, observe)
        if change == "replace":
            path.rename(path.with_suffix(".original"))
            path.write_text(SENTINEL)
            path.chmod(0o600)
        elif change == "unlink":
            path.unlink()
        else:
            with path.open("ab") as output:
                output.write(SENTINEL.encode())
        return result

    monkeypatch.setattr(NativeTraceSource, "_project", change_after_read)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        if inspect:
            observed = []
            observation = source.inspect(lambda record: observed.append(record["type"]))
            assert observation == review_trace.TraceObservation("unavailable", size, len(rows))
            assert observed[0] == "session_start" and observed[-1] == "session_end"
            return
        if change == "unlink":
            with pytest.raises((OSError, NativeTraceError)):
                source.capture()
            return
        capture = source.capture()
    assert capture.facts["source_changed"] is True
    assert capture.facts["status"] == "degraded"
    assert SENTINEL.encode() not in capture.content


@pytest.mark.parametrize("attribute", ["st_size", "st_mtime_ns", "st_ctime_ns"])
@pytest.mark.parametrize("snapshot", ["descriptor", "name"])
def test_last_snapshots_must_match_opened_source(native, monkeypatch, attribute, snapshot) -> None:
    """A later metadata observation can independently demonstrate source drift."""

    home, repository, path, rows = native
    metadata = path.stat()
    changed_snapshot = SimpleNamespace(
        **{
            name: getattr(metadata, name) + int(name == attribute)
            for name in (
                "st_dev",
                "st_ino",
                "st_size",
                "st_mtime_ns",
                "st_ctime_ns",
                "st_mode",
                "st_uid",
                "st_nlink",
            )
        }
    )
    stat_source = os.stat
    fstat_source = os.fstat
    descriptor_reads = 0

    def observe_last_metadata(candidate, *args, **kwargs):
        """Replace only the final directory-relative metadata observation."""

        if candidate == path.name and kwargs.get("dir_fd") is not None:
            return changed_snapshot
        return stat_source(candidate, *args, **kwargs)

    def observe_last_descriptor(descriptor):
        """Replace only the second snapshot of the opened source descriptor."""

        nonlocal descriptor_reads
        current = fstat_source(descriptor)
        if os.path.samestat(current, metadata):
            descriptor_reads += 1
            if descriptor_reads == 2:
                return changed_snapshot
        return current

    if snapshot == "name":
        monkeypatch.setattr(os, "stat", observe_last_metadata)
    else:
        monkeypatch.setattr(os, "fstat", observe_last_descriptor)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        observation = source.inspect(lambda _: None)
    assert observation == review_trace.TraceObservation("unavailable", metadata.st_size, len(rows))


@pytest.mark.parametrize(
    ("message_field", "value"),
    [
        ("content", {"image_url": "https://example.invalid/private"}),
        ("tool_call_id", 1),
        ("tool_calls", {}),
        ("tool_calls", [None]),
        ("tool_calls", [{"id": "call", "function": {}}]),
        (
            "tool_calls",
            [{"id": "call", "type": "unknown", "function": {"name": "tool", "arguments": "{}"}}],
        ),
    ],
)
def test_message_shape_does_not_copy_unknown_provider_payloads(
    native, message_field, value
) -> None:
    home, repository, path, rows = native
    rows[1]["messages"][0][message_field] = value
    write_rows(path, rows)
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        capture = source.capture()
    assert capture.facts["status"] == "degraded"
    assert capture.facts["records_omitted"] == 1
    assert b"image_url" not in capture.content


def test_live_checkpoints_preserve_timing_and_terminal_authority(native, monkeypatch) -> None:
    """Follow a growing session through a partial write and independent Analysis wait."""

    import io

    from ocr_toolkit import review_progress
    from ocr_toolkit.telemetry.collection.timings import parse_trace

    home, repository, path, rows = native
    selected = frozenset({"a.py", "b.py", "c.py"})
    files = review_progress.FileProgress(home, repository, RANGE, selected)
    for index, kind in enumerate(("done", "reused", "failed"), start=1):
        rows[index].update(
            type=f"review_item_{kind}",
            filePath=chr(96 + index) + ".py",
            fingerprint=str(index) * 64,
        )
    sink = io.StringIO()
    now = 0
    monkeypatch.setattr(review_progress, "time", SimpleNamespace(monotonic=lambda: now))
    progress = review_progress.ReviewProgress(sink)
    progress.phase("configuration")
    now = 4
    progress.phase(
        "subprocess", native=review_progress.NativeProgress(home / "receipt", 3, True, files)
    )
    now = 30
    write_rows(path, rows[:1])
    progress._tick()
    assert "OCR file checkpoints:" not in sink.getvalue()
    for size in (2, 3, 4):
        write_rows(path, rows[:size])
        with path.open("ab") as stream:
            stream.write(b'{"unfinished":')
        assert files.snapshot() is None
        write_rows(path, rows[:size])
        progress._tick()
        progress._tick()
    with closing(NativeTraceSource(home, repository, RANGE)) as source:
        assert source.inspect(lambda _: None).status == "corrupt"
    progress.phase("cleanup")
    progress.close()
    output = sink.getvalue()
    assert [line for line in output.splitlines() if line.startswith("OCR file")] == [
        "OCR file checkpoints: selected=3 done=1 reused=0 failed=0",
        "OCR file checkpoints: selected=3 done=1 reused=1 failed=0",
        "OCR file checkpoints: selected=3 done=1 reused=1 failed=1",
    ]
    assert "task=review+analysis" in output
    assert all(value not in output for value in (*selected, SENTINEL, SESSION, str(home)))
    legacy = "".join(line for line in output.splitlines(True) if line.startswith("OCR progress:"))
    parsed = parse_trace(output.encode())
    assert parsed == parse_trace(legacy.encode())
    assert parsed["timings"]["wait_subprocess"] == 26


@pytest.mark.parametrize("fault", ["range", "path", "duplicate", "fingerprint", "limit", "chain"])
def test_ambiguous_live_checkpoint_suppresses_whole_sample(native, monkeypatch, fault) -> None:
    """One valid record cannot hide a later contradiction or a broken binding."""

    from ocr_toolkit.review_progress import FileProgress

    home, repository, path, rows = native
    for index in (1, 2):
        rows[index].update(type="review_item_done", filePath=f"{index}.py", fingerprint="a" * 64)
    if fault == "range":
        rows[0]["diffFrom"] = RANGE.head
    elif fault == "path":
        rows[2]["filePath"] = "elsewhere.py"
    elif fault == "duplicate":
        rows[2].update(type="review_item_failed", filePath="1.py")
    elif fault == "fingerprint":
        rows[2]["fingerprint"] = None
    elif fault == "limit":
        monkeypatch.setattr(review_trace, "MAX_SOURCE_BYTES", 1)
    else:
        rows[2]["parentUuid"] = None
    write_rows(path, rows[:3])
    assert FileProgress(home, repository, RANGE, frozenset({"1.py", "2.py"})).snapshot() is None
