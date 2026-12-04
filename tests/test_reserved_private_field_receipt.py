"""Reserved provider-private fields are dropped without DLP accounting."""

from __future__ import annotations

import json
from pathlib import Path

from ocr_toolkit import ocr_result, review_runner
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp.admission import ForbiddenMatcher
from ocr_toolkit.mcp_config import MCPCapability, MCPComposition
from ocr_toolkit.posting import approval
from tests.test_review_runner import (
    BUILTIN_EVIDENCE_TOOLS,
    DEFAULT_IDENTITY,
    SUMMARY_ACTION_COUNTS,
)


def test_reserved_private_fields_are_not_counted_as_private_sanitization() -> None:
    payload = {
        "status": "complete",
        "comments": [],
        "groups": [
            {"thinking": "private reasoning"},
            {"redacted_thinking": "private reasoning"},
        ],
    }

    sanitized, reasons, redacted = review_runner._sanitize_nonpublication_fields(
        payload,
        budgets=TextBudgets(10_000, 40_000, 100),
        matcher=ForbiddenMatcher.compile(()),
    )

    assert redacted == 0
    assert not reasons
    assert sanitized["groups"] == [{}, {}]


def test_publication_filtered_reserved_private_fields_keep_a_valid_receipt(
    tmp_path: Path,
) -> None:
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "status": "complete",
                "comments": [
                    {
                        "path": "src/safe.py",
                        "content": "Remove the hard-coded credential.",
                        "existing_code": "login_password: 'synthetic-secret-value'",
                    }
                ],
                "warnings": [],
                "groups": [{"thinking": "private reasoning projection"}],
                "tool_calls": {"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}},
                "manifest": {
                    "schema_version": "ocr.run-manifest/v1",
                    "operation": "review",
                    "terminal_state": "complete",
                    "coverage": {
                        "selected": [{"item_id": "safe-a"}],
                        "completed": [{"item_id": "safe-a"}],
                        "reused": [],
                        "failed": [],
                        "waived": [],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )

    _, _, publication = review_runner._finalize_ocr_result(
        result,
        composition,
        DEFAULT_IDENTITY,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=(),
    )

    persisted = json.loads(result.read_text(encoding="utf-8"))
    metadata = persisted[ocr_result.TOOLKIT_RESULT_KEY]
    assert publication["state"] == "publication-filtered"
    assert publication["private_sanitization"]["fields"] == 0
    assert approval.toolkit_receipt_is_valid(metadata)
