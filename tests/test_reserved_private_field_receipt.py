"""Reserved provider-private fields are dropped without DLP accounting."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from ocr_toolkit import preflight, review_runner
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp.admission import ForbiddenMatcher
from ocr_toolkit.evidence.gitlink_projection import (
    gitlink_selection_proof,
    make_gitlink_projection,
)
from ocr_toolkit.evidence.gitlinks import plan_gitlink_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.mcp_config import MCPCapability, MCPComposition
from ocr_toolkit.posting import approval
from tests.test_gitlinks import _fixture
from tests.test_review_runner import (
    BUILTIN_EVIDENCE_TOOLS,
    DEFAULT_IDENTITY,
    SUMMARY_ACTION_COUNTS,
    complete_review_payload,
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

    sanitized, reasons, redacted, reserved_removed = review_runner._sanitize_nonpublication_fields(
        payload,
        budgets=TextBudgets(10_000, 40_000, 100),
        matcher=ForbiddenMatcher.compile(()),
    )

    assert redacted == 0
    assert reserved_removed is True
    assert not reasons
    assert sanitized["groups"] == [{}, {}]


def _git_backed_review(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    include_secret: bool = False,
) -> tuple[Path, object, tuple[object, ...]]:
    """Return a qualified Gitlink-backed review carrying a reserved marker."""

    base, head = _fixture(tmp_path, "updated")
    monkeypatch.chdir(tmp_path)
    reader = GitRepositoryReader(tmp_path)
    plan = plan_gitlink_input(reader, base, head)
    assert plan is not None
    projection = make_gitlink_projection(reader, plan)
    selected = projection.ordinary_diff
    proof = gitlink_selection_proof(projection, selected)
    item_id, fingerprint = projection.fingerprints[0]
    item = {"item_id": item_id, "path": "main.php", "fingerprint": fingerprint}
    payload = complete_review_payload(
        tool_calls={"total": 1, "by_tool": {"ocr_toolkit_evidence": 1}}
    )
    payload["comments"] = [
        {
            "path": "main.php",
            "line": 2,
            "content": "Safe actionable finding.",
            "severity": "medium",
            "category": "bug",
        }
    ]
    if include_secret:
        payload["comments"].append(
            {
                "path": "main.php",
                "line": 2,
                "content": "synthetic-secret-token must not be published",
                "severity": "medium",
                "category": "bug",
            }
        )
    payload["groups"] = [
        {
            "thinking": "private reasoning projection",
            "redacted_thinking": "private reasoning projection",
        }
    ]
    manifest = payload["manifest"]
    assert isinstance(manifest, dict)
    manifest["input"] = {
        "mode": "range",
        "requested_from": base,
        "requested_head": head,
        "resolved_base": base,
        "resolved_head": head,
        "exact_range": f"{base}..{head}",
        "source_artifact_sha256": proof["source_artifact_sha256"],
    }
    manifest["execution"] = {"ocr_version": f"v{preflight.RECOMMENDED_OCR_VERSION}"}
    manifest["coverage"] = {
        "selected": [item],
        "excluded": [],
        "completed": [item],
        "reused": [],
        "failed": [],
        "waived": [],
    }
    result_path = tmp_path / "result.json"
    result_path.write_text(json.dumps(payload), encoding="utf-8")
    identity = replace(
        DEFAULT_IDENTITY,
        source_sha=head,
        policy_sha=base,
        target_sha=base,
        diff_base_sha=base,
        diff_start_sha=base,
        diff_head_sha=head,
    )
    return result_path, identity, (projection, selected)


def _finalize(
    result_path: Path,
    identity: object,
    projection_and_selection: tuple[object, ...],
    *,
    forbidden: tuple[str, ...],
    runtime: dict | None = None,
) -> tuple[bool, dict[str, object]]:
    """Finalize the native result with a controlled runtime and private field set."""

    projection, selected = projection_and_selection
    composition = MCPComposition(
        payload={},
        capabilities=(MCPCapability("ocr_toolkit_evidence", BUILTIN_EVIDENCE_TOOLS, True),),
        external_servers=(),
        secret_values=(),
    )
    _usage, filtered, publication = review_runner._finalize_ocr_result(
        result_path,
        composition,
        identity,
        None,
        SUMMARY_ACTION_COUNTS,
        forbidden=forbidden,
        projection=projection,
        selected_diff=selected,
        review_runtime=runtime,
    )
    return filtered, publication


def test_filtered_gitlink_review_removes_reserved_marker_and_keeps_a_valid_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep projected output and the runtime observation valid on a v14 receipt."""
    result_path, identity, projection = _git_backed_review(
        tmp_path, monkeypatch, include_secret=True
    )
    runtime = {
        "toolkit": "0.19.2",
        "ocr": "1.15.1",
        "instructions_bytes": 2048,
        "context_bytes": 0,
        "tool_reply_bytes": None,
    }
    filtered, publication = _finalize(
        result_path, identity, projection, forbidden=("synthetic-secret-token",), runtime=runtime
    )

    persisted = json.loads(result_path.read_text(encoding="utf-8"))
    assert filtered is True
    assert publication["state"] == "publication-filtered"
    assert persisted["status"] == "completed_with_errors"
    assert len(persisted["comments"]) == 1
    assert persisted["comments"][0]["content"] == "Safe actionable finding."
    serialized = result_path.read_text(encoding="utf-8")
    assert "synthetic-secret-token" not in serialized
    assert "thinking" not in serialized
    assert publication["private_sanitization"]["fields"] == 0
    receipt = persisted[review_runner.TOOLKIT_RESULT_KEY]
    assert receipt["schema_version"] == 14 and receipt["review_runtime"] == runtime
    assert approval.toolkit_receipt_is_valid(receipt)
    assert "publication DLP filtered" in approval.automatic_approval_metadata_reason(receipt)


def test_reserved_only_cleanup_passes_with_an_equivalent_gitlink_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result_path, identity, projection = _git_backed_review(tmp_path, monkeypatch)
    filtered, publication = _finalize(result_path, identity, projection, forbidden=())

    persisted = json.loads(result_path.read_text(encoding="utf-8"))
    assert filtered is False
    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
    assert persisted["status"] == "complete"
    assert len(persisted["comments"]) == 1
    assert persisted["comments"][0]["content"] == "Safe actionable finding."
    assert "thinking" not in result_path.read_text(encoding="utf-8")
    receipt = persisted[review_runner.TOOLKIT_RESULT_KEY]
    assert approval.toolkit_receipt_is_valid(receipt)
    assert "DLP" not in approval.automatic_approval_metadata_reason(receipt)


def test_reserved_only_cleanup_fails_closed_when_the_proof_rejects_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result_path, identity, projection = _git_backed_review(tmp_path, monkeypatch)
    real_check = review_runner.review_manifest_omissions

    def reject_cleanup(candidate_projection, selection, candidate, **kwargs):
        if "thinking" not in json.dumps(candidate):
            raise RepositoryEvidenceError("synthetic post-cleanup proof rejection")
        return real_check(candidate_projection, selection, candidate, **kwargs)

    monkeypatch.setattr(review_runner, "review_manifest_omissions", reject_cleanup)

    with pytest.raises(review_runner.ReviewRunnerError, match="reserved provider-private fields"):
        _finalize(result_path, identity, projection, forbidden=())

    assert not result_path.exists()
