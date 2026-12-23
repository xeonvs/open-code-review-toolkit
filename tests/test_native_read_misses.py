"""Controlled native review with failed file reads in terminal JSON."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from scripts.ocr_qualification import comparison, execution, peer

from ocr_toolkit import native_capabilities
from ocr_toolkit.result_contract import parse_result_outcome
from ocr_toolkit.review_range import ReviewRange, admit_native_range
from ocr_toolkit.tool_read_misses import classify_read_miss


def test_native_read_miss_details(tmp_path: Path, native_candidate_inventory, monkeypatch) -> None:
    candidate = native_candidate_inventory("OCR_READ_MISS_QUALIFY_BINARY")
    if candidate is None:
        pytest.skip("set OCR_READ_MISS_QUALIFY_BINARY to a verified released OCR executable")
    configured, version = candidate
    binary = Path(configured).resolve(strict=True)
    if os.environ.get("OCR_QUALIFY_CANDIDATE"):
        # Probe the exact candidate before recording its read-miss capability.
        monkeypatch.setitem(
            native_capabilities._QUALIFIED_HANDOFFS, version, frozenset({"file_read_misses"})
        )
    env = execution._isolated_probe_environment(tmp_path / "home")
    repo, base, head = execution._synthetic_repo(tmp_path, env)
    cases = [
        comparison.ToolCase(
            "file_read",
            {"file_path": "missing.py"},
            (),
            missing_at=head,
        ),
        comparison.ToolCase(
            "file_read",
            {"file_path": "example.py", "side": "new", "start_line": 8, "end_line": 9},
            ("has only", "requested range 8-9"),
        ),
        comparison.ToolCase(
            "file_read",
            {"file_path": "example.py", "start_line": 9, "end_line": 8},
            (),
        ),
        comparison.ToolCase(
            "file_read",
            {"file_path": "missing.py", "side": "old"},
            (),
            missing_at=base,
        ),
        comparison.ToolCase(
            "file_read",
            {"file_path": "example.py", "start_line": 1, "end_line": 2},
            ("return 2",),
        ),
    ]
    script = comparison.ComparisonConversation(cases)
    with peer._stub_gateway(tool_script=script) as url:
        env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        result = json.loads(
            execution._run(
                [
                    str(binary),
                    "review",
                    "--from",
                    base,
                    "--to",
                    head,
                    "--format",
                    "json",
                    "--audience",
                    "agent",
                    "--concurrency",
                    "1",
                ],
                cwd=repo,
                env=env,
            )
        )
    admit_native_range(result, ReviewRange(base, head))
    assert script.complete and parse_result_outcome(result).kind == "clean"
    assert result["tool_calls"]["failure_by_tool"] == {"file_read": 4}
    details = result["tool_calls"]["failure_details"]
    assert [(item["tool_call_number"], item["file_path"]) for item in details] == [
        (1, "example.py"),
        (2, "example.py"),
        (3, "example.py"),
        (4, "example.py"),
    ]
    assert [item["error"] for item in details] == [
        f'file "missing.py" does not exist in revision {head}.',
        'file "example.py" has only 3 lines, requested range 8-9',
        "invalid line range: start_line 9 is greater than end_line 8",
        f'SIDE: old\nREVISION: {base}\nfile "missing.py" does not exist in revision {base}.',
    ]
    reported_version = execution._run([str(binary), "--version"], cwd=repo, env=env)
    assert reported_version.split(maxsplit=2)[1] == f"v{version}"
    assert [
        classify_read_miss(
            native_version=version,
            review_range=ReviewRange(base, head),
            tool=item["tool_name"],
            arguments=item["arguments"],
            error=item["error"],
        )
        for item in details
    ] == ["missing_file", "past_end", None, None]


_HEAD = "2" * 40
_MISSING = f'file "missing.py" does not exist in revision {_HEAD}.'
_PAST_END = 'file "missing.py" has only 3 lines, requested range 8-9'


@pytest.mark.parametrize(
    ("version", "tool", "arguments", "error"),
    [
        ("99.99.99", "file_read", '{"file_path":"missing.py"}', _MISSING),
        ("1.15.0", "file_read_diff", '{"file_path":"missing.py"}', _MISSING),
        ("1.15.0", "file_read", '{"file_path":"other.py"}', _MISSING),
        ("1.15.0", "file_read", '{"file_path":"missing.py","file_path":"missing.py"}', _MISSING),
        ("1.15.0", "file_read", '{"file_path":"missing.py","side":"old"}', _MISSING),
        ("1.15.0", "file_read", '{"file_path":"missing.py"}', _MISSING.removesuffix(".")),
        ("1.15.0", "file_read", '{"file_path":"missing.py"}', _MISSING.replace(_HEAD, "1" * 40)),
        (
            "1.15.0",
            "file_read",
            '{"file_path":"missing.py","start_line":8,"end_line":10}',
            _PAST_END,
        ),
        (
            "1.15.0",
            "file_read",
            '{"file_path":"missing.py","start_line":8,"end_line":9}',
            _PAST_END.replace("3 lines", "8 lines"),
        ),
        (
            "1.15.0",
            "file_read",
            '{"file_path":"missing.py","start_line":true,"end_line":9}',
            _PAST_END,
        ),
        (
            "1.15.0",
            "file_read",
            '{"file_path":"missing.py","start_line":"8","end_line":9}',
            _PAST_END,
        ),
        ("1.15.0", "file_read", None, _MISSING),
    ],
)
def test_read_miss_fails_closed_for_unqualified_diagnostic(version, tool, arguments, error):
    assert (
        classify_read_miss(
            native_version=version,
            review_range=ReviewRange("1" * 40, _HEAD),
            tool=tool,
            arguments=arguments,
            error=error,
        )
        is None
    )
