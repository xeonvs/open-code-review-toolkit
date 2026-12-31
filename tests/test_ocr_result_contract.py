"""Pin the structured OCR v1.8.0 result contract used by posting."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from ocr_toolkit.common import redaction
from ocr_toolkit.ocr_result import TOOLKIT_RESULT_KEY, OcrResultMalformed, load_ocr_result
from tests.test_posting_approval import publishable_receipt_current

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "ocr-1.8.0"
SEVERITIES = {"critical", "high", "medium", "low"}
CATEGORIES = {
    "bug",
    "security",
    "performance",
    "maintainability",
    "test",
    "style",
    "documentation",
    "other",
}


def load_fixture(name: str) -> dict[str, Any]:
    """Load one synthetic payload copied from the OCR v1.8.0 JSON shape."""

    value = json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_result_redaction_snapshots_once_and_refreshes_between_reads(monkeypatch) -> None:
    collect = redaction.environment_secret_values
    reads = 0

    def snapshot():
        nonlocal reads
        reads += 1
        return collect()

    monkeypatch.setattr(redaction, "environment_secret_values", snapshot)
    for index in (1, 2):
        token = f"synthetic value {index}"
        monkeypatch.setenv("OCR_LLM_TOKEN", token)
        payload = {"items": [{token: [token.replace(" ", "%20"), token, None]}]}
        assert redaction.sanitize_ocr_value(payload) == {"items": [{"***": ["***", "***", None]}]}
        assert reads == index


def test_no_supported_files_is_a_structured_skip() -> None:
    """Keep an upstream skip distinct from a completed clean review."""

    result = load_fixture("no-supported-files.json")
    assert result["status"] == "skipped"
    assert result["message"] == "No supported files changed."
    assert result["comments"] == []
    assert result["tool_calls"] == {"total": 0, "by_tool": {}}


def test_no_findings_is_a_successful_review() -> None:
    """Pin OCR's positive result rather than inferring it from free text."""

    result = load_fixture("no-findings.json")
    assert result["status"] == "success"
    assert result["message"] == "No comments generated. Looks good to me."
    assert result["comments"] == []


def test_subtask_errors_are_not_clean_results() -> None:
    """Prevent a zero-comment partial failure from receiving a positive status."""

    result = load_fixture("completed-with-errors.json")
    assert result["status"] == "completed_with_errors"
    assert result["comments"] == []
    assert {item["type"] for item in result["warnings"]} == {"subtask_error"}


def test_finding_metadata_uses_the_upstream_closed_sets() -> None:
    """Keep severity and category presentation aligned with OCR v1.8.0."""

    comments = load_fixture("findings.json")["comments"]
    assert {item["severity"] for item in comments} <= SEVERITIES
    assert {item["category"] for item in comments} <= CATEGORIES


@pytest.mark.parametrize("field", ("comments", "selected", "toolkit_analysis"))
@pytest.mark.parametrize("replacement_count", (0, 1))
def test_result_readback_rejects_ambiguous_keys_at_any_depth(
    tmp_path: Path, field: str, replacement_count: int
) -> None:
    """Reject ambiguous required keys, including the root key of optional Analysis."""

    receipt = publishable_receipt_current()
    receipt["dlp"]["enabled"] = False
    receipt["publication"]["state"] = "disabled"
    coverage = {"selected": [{"item_id": "record", "path": "src/app.py"}]}
    payload = {
        TOOLKIT_RESULT_KEY: receipt,
        "status": "complete",
        "comments": [{"path": "src/app.py", "content": "Handle the empty input."}],
        "manifest": {"coverage": coverage},
    }
    if field == "toolkit_analysis":
        receipt["analysis_hmac_sha256"] = "a" * 64
        payload[field] = {"status": "unavailable"}
    result = tmp_path / "result.json"
    result.write_text(json.dumps(payload), encoding="utf-8")
    assert load_ocr_result(result) == payload

    container = coverage if field == "selected" else payload
    distinct_key = field[0] + "\u200b" + field[1:]
    container[distinct_key] = [{}] * replacement_count
    result.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(OcrResultMalformed, match="keys collide during redaction"):
        load_ocr_result(result)


def test_result_readback_omits_analysis_at_redaction_recursion_limit(tmp_path: Path) -> None:
    """Keep the primary review when the decoded Analysis exceeds Python's call depth."""

    receipt = publishable_receipt_current()
    receipt["analysis_hmac_sha256"] = "a" * 64
    expected = {TOOLKIT_RESULT_KEY: receipt, "status": "complete", "comments": []}
    recursion_limit = 200
    nested: object = None
    for _ in range(recursion_limit):
        nested = [nested]
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps({**expected, "toolkit_analysis": {"usage": nested}}), encoding="utf-8"
    )

    previous_limit = sys.getrecursionlimit()
    try:
        sys.setrecursionlimit(recursion_limit)
        loaded = load_ocr_result(result)
    finally:
        sys.setrecursionlimit(previous_limit)
    assert loaded == expected
