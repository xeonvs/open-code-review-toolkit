"""Verify exact native read observations against bounded immutable Git content."""

import json
from time import monotonic

import pytest

from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.evidence.text_contracts import MAX_SOURCE_BYTES, MAX_TOTAL_SOURCE_BYTES
from ocr_toolkit.local_reuse_dependencies import (
    NativeDependencies,
    _read_observation,
    _verified_windows,
)
from ocr_toolkit.review_range import ReviewRange
from tests.test_ocr_compat import load_script

_UTF8_NOTICE = (
    "\nNote: Lines longer than 2048 bytes were cut mid-line and the omitted bytes are not part "
    "of this result. Reason about the visible part only.\n"
)


def test_truncated_read_requires_exact_visible_source_and_omission_count():
    review_range = ReviewRange("1" * 40, "2" * 40)
    args = {"file_path": "example.txt"}
    content = "x" * 2045
    source = (content + "🧪beyond\r\n").encode()
    result = (
        "File: example.txt (Total lines: 2)\nIS_TRUNCATED: true\nLINE_RANGE: 1-2\n"
        f"1|{content} …[line truncated, 10 more bytes omitted]\n2|\n{_UTF8_NOTICE}"
    )
    valid = _read_observation(args, result, review_range, ok=True)
    wrong_count = _read_observation(
        args, result.replace("10 more", "11 more"), review_range, ok=True
    )
    wrong_visible_source = _read_observation(
        args, result.replace("1|x", "1|y"), review_range, ok=True
    )
    wrong_range = _read_observation(
        args, result.replace("LINE_RANGE: 1-2", "LINE_RANGE: 1-1"), review_range, ok=True
    )
    assert valid.truncated and valid.revision == review_range.head
    assert _verified_windows({valid, wrong_count, wrong_visible_source, wrong_range}, source) == {
        valid
    }
    assert not _verified_windows({valid}, source.replace(b"beyond", b"beyon\0"))
    assert not _verified_windows({valid}, source.replace(b"beyond", b"beyon\xff"))


def _read_body_at_size(total):
    rows = ["a" * 2040] * 128
    current = sum(len(f"{number}|{line}\n") for number, line in enumerate(rows, 1))
    return "\n".join([*rows, "b" * (total - current - len("129|\n"))])


def test_qualified_native_read_limits_match_immutable_git(tmp_path, qualified_native_ocr):
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    compat = load_script()
    home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(home)
    tail = "x" * 2040 + "🧪beyond\r\n"
    root, base, head = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        baseline="BASE " + tail,
        changed="HEAD " + tail,
        context_files={
            "lines.txt": "\n".join(f"line{number}" for number in range(1, 502)),
            "exact.txt": _read_body_at_size(262_144),
            "over.txt": _read_body_at_size(262_145),
            "combined.txt": "a" * 10 + _read_body_at_size(262_145) + "\n" * 400,
        },
    )
    cases = [
        ({"file_path": "lines.txt"}, "true", "1-500", "Results truncated to 500 lines."),
        (
            {"file_path": "lines.txt", "start_line": 2, "end_line": 501},
            "false",
            "2-501",
            "501|line501\n",
        ),
        (
            {"file_path": "example.py", "start_line": 1, "end_line": 1, "side": "old"},
            "true",
            "1-1",
            "1|BASE ",
        ),
        ({"file_path": "example.py", "end_line": 1, "side": "new"}, "true", "1-1", "1|HEAD "),
        ({"file_path": "exact.txt"}, "false", "1-129", "129|b"),
        ({"file_path": "over.txt"}, "true", "1-128", "Output truncated at 262144 bytes."),
        ({"file_path": "combined.txt"}, "true", "1-128", "Results truncated to 500 lines."),
    ]
    results, _ = _native_reads(
        compat, binary, root, base, head, environment, [case[0] for case in cases]
    )
    review_range = ReviewRange(base, head)
    observations = set()
    for index, (args, truncated, expected_range, marker) in enumerate(cases):
        result = results[index]
        assert f"IS_TRUNCATED: {truncated}\nLINE_RANGE: {expected_range}\n" in result
        assert marker in result
        if args["file_path"] == "example.py":
            assert "🧪" not in result and "10 more bytes omitted" in result
        observations.add(_read_observation(args, result, review_range, ok=True))
    assert results[2].startswith(f"SIDE: old\nREVISION: {base}\n")
    assert len(results[4].split("\n", 3)[-1].encode()) == 262_144
    assert results[6].index(_UTF8_NOTICE) < results[6].index("Output truncated at 262144 bytes.")
    dependencies, observation = NativeDependencies.inspect(home, root, review_range)
    assert observation.status == "passed"
    assert dependencies is not None
    assert dependencies.groups["example.py"].reads == observations
    reader = GitRepositoryReader(
        root, max_file_bytes=MAX_SOURCE_BYTES, deadline=monotonic() + 10, local_only=True
    )
    verified, remaining = dependencies._verify_reads(reader, observations, MAX_TOTAL_SOURCE_BYTES)
    assert verified == observations
    assert 0 < remaining < MAX_TOTAL_SOURCE_BYTES


@pytest.mark.parametrize("decimal", [False, True])
def test_native_string_ranges_do_not_authorize_reuse(tmp_path, qualified_native_ocr, decimal):
    binary, version = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    compat = load_script()
    home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(home)
    root, base, head = compat.execution._synthetic_repo(
        tmp_path, environment, context_files={"lines.txt": "first\nsecond\nthird"}
    )
    results, calls = _native_reads(
        compat,
        binary,
        root,
        base,
        head,
        environment,
        [
            {"file_path": "lines.txt", "start_line": "2.5"}
            if decimal
            else {"file_path": "lines.txt", "start_line": " 2 ", "end_line": "2"}
        ],
    )
    qualified = compat.core._version(version) >= (1, 14, 15)
    if qualified and not decimal:
        assert results[0].endswith("LINE_RANGE: 2-2\n2|second\n")
    elif qualified:
        assert "start_line must be an integer" in results[0]
        assert "LINE_RANGE:" not in results[0]
        assert calls["failure_by_tool"]["file_read"] == 1
    else:
        assert all("LINE_RANGE: 1-3\n" in result for result in results.values())
    dependencies, observation = NativeDependencies.inspect(home, root, ReviewRange(base, head))
    assert observation.status == "passed"
    assert dependencies is not None
    group = dependencies.groups["example.py"]
    assert not group.reads
    assert ("failed_tool_call" if decimal and qualified else "read_verification") in group.reasons


def _native_reads(compat, binary, root, base, head, environment, cases):
    results = {}

    def tool_script(request):
        for message in request["messages"]:
            identity = message.get("tool_call_id", "")
            if message["role"] == "tool" and identity.startswith("read-"):
                results[int(identity.removeprefix("read-"))] = message["content"]
        index = len(results)
        if index < len(cases):
            return {"name": "file_read", "arguments": json.dumps(cases[index])}, f"read-{index}"
        return {"name": "task_done", "arguments": "{}"}, "done"

    with compat.peer._stub_gateway(tool_script=tool_script) as url:
        environment.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        output = compat.execution._run(
            [
                binary,
                "review",
                "--from",
                base,
                "--to",
                head,
                "--effort",
                "low",
                "--concurrency",
                "1",
                "--format",
                "json",
                "--audience",
                "agent",
            ],
            cwd=root,
            env=environment,
        )
    calls = json.loads(output)["tool_calls"]
    assert calls["by_tool"]["file_read"] == len(cases)
    assert len(results) == len(cases)
    return results, calls
