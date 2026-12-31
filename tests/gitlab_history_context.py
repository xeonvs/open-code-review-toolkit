"""Check the admitted inputs of the synthetic enriched GitLab history sequence."""

from __future__ import annotations

import json
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from ocr_toolkit import gitlab_history
from ocr_toolkit.context.mcp import GET_TOOL, LIST_TOOL, call_context_tool
from ocr_toolkit.context.store import ContextStore
from ocr_toolkit.evidence.artifacts import EvidenceArtifacts
from ocr_toolkit.evidence.review_context import (
    CONTEXT_KIND,
    merge_request_context_record,
    normalize_merge_request_context,
)
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.posting.markers import has_summary_run_marker
from ocr_toolkit.providers import gitlab_discussions

if TYPE_CHECKING:
    from ocr_toolkit.review_range import ReviewRange
    from ocr_toolkit.review_runner import ReviewRefs

DISCUSSIONS = "forge:gitlab_discussions"
REMEDIATION = "forge:gitlab_remediation_threads"
CI = "forge:ci_outcomes"
HUMAN_TEXT = "Keep the operator defaults during this rollout."


@contextmanager
def check_omissions(monkeypatch, *, summaries: int, raw_digest: str):
    """Verify that only the expected standalone summaries caused generic omissions."""

    raw_snapshots = []
    projections = []
    read_raw = gitlab_discussions._read_raw_snapshot
    project = gitlab_discussions._project_discussions

    def observe_raw(*args, **kwargs):
        snapshot = read_raw(*args, **kwargs)
        assert gitlab_history._mac("probe-raw", snapshot.threads) == raw_digest
        raw_snapshots.append(snapshot)
        return snapshot

    def observe_projection(*args, **kwargs):
        snapshot = project(*args, **kwargs)
        projections.append(snapshot)
        return snapshot

    with monkeypatch.context() as patch:
        patch.setattr(gitlab_discussions, "_read_raw_snapshot", observe_raw)
        patch.setattr(gitlab_discussions, "_project_discussions", observe_projection)
        yield

    first, second = raw_snapshots
    assert first.digest == second.digest
    assert second.pagination_omitted == 0
    (discussion,) = projections
    assert discussion.omitted == summaries and discussion.dlp_rejected == 0
    (human,) = discussion.records
    assert human.body == HUMAN_TEXT and human.author_class == "user"
    standalone = [thread for thread in second.threads if thread["individual_note"]]
    assert len(standalone) == summaries + 1
    human_notes = []
    summary_ids = set()
    for thread in standalone:
        (note,) = thread["notes"]
        assert not note.get("system") and note.get("position") is None
        if note["author"]["id"] == second.identity.user_id:
            assert has_summary_run_marker(note["body"])
            summary_ids.add(note["id"])
        else:
            human_notes.append((note["author"]["id"], note["body"]))
    assert len(summary_ids) == summaries
    assert human_notes == [(41, HUMAN_TEXT)]


def _context_payload(
    store: ContextStore, tool: str, arguments: dict[str, object], now: int
) -> dict[str, Any]:
    return json.loads(call_context_tool(store, tool, arguments, now=now)["content"][0]["text"])


def context_proof(
    artifacts: EvidenceArtifacts, refs: ReviewRange | ReviewRefs, *, summaries: int
) -> str:
    """Bind admitted context for groups that do not read context handles or completeness."""

    now = int(time.time())
    raw = json.loads(artifacts.context_store.read_bytes())
    context = ContextStore.read(
        artifacts.context_store,
        expected_run_id=raw["run_id"],
        expected_policy_digest=raw["policy_digest"],
        now=now,
    )
    listing = _context_payload(context, LIST_TOOL, {}, now)
    assert (
        listing["completeness"]
        == context.completeness
        == {
            DISCUSSIONS: "partial" if summaries else "complete",
            REMEDIATION: "complete",
            CI: "complete",
        }
    )
    assert listing["next_cursor"] is None
    human, functional, package = listing["records"]
    assert [
        (r["source"], r["resource_class"], r["descriptor"], r["mutable"])
        for r in (human, functional, package)
    ] == [
        (DISCUSSIONS, "issue", "discussion", True),
        (CI, "ci_outcome", "ci_outcome", False),
        (CI, "ci_outcome", "ci_outcome", False),
    ]
    records = [
        _context_payload(context, GET_TOOL, {"handle": row["handle"]}, now)["record"]
        for row in (human, functional, package)
    ]
    assert records[0] == {"descriptor": "discussion", "state": "open", "text": HUMAN_TEXT}
    for record, (check, prefixes) in zip(
        records[1:],
        (("functional-tests", ["src/", "tests/"]), ("package", ["pyproject.toml", "src/"])),
        strict=True,
    ):
        completed_at = record["ci_outcome"]["completed_at"]
        assert type(completed_at) is int and completed_at >= 0
        assert -300 <= now - completed_at <= 86_400
        assert record == {
            "descriptor": "ci_outcome",
            "ci_outcome": {
                "check": check,
                "revision": "reviewed_head",
                "status": "passed",
                "requirement": "required",
                "scope": {"mode": "declared", "path_prefixes": prefixes},
                "origin": "current_pipeline",
                "completed_at": completed_at,
            },
        }
        # A different pipeline finishes at a different instant. Verify its
        # original dated record above. Only groups without list/get requests
        # participate in this comparison. Never edit the actual store.
        del record["ci_outcome"]["completed_at"]

    evidence = EvidenceStore.read(artifacts.store)
    assert evidence.base is not None and evidence.base.commit_sha == refs.base
    assert evidence.head is not None and evidence.head.commit_sha == refs.head
    (intent,) = (record for record in evidence.records if record.kind == CONTEXT_KIND)
    expected_intent = merge_request_context_record(
        normalize_merge_request_context(
            provider="gitlab",
            project_id="7",
            merge_request_iid="9",
            source_sha=refs.head,
            title="Deploy synthetic service",
            description="The broad rollout is intentional.",
            labels=["rollout", "reviewed"],
            source_branch="feature/synthetic-rollout",
        )
    )
    payload = intent.to_dict()
    assert payload == expected_intent.to_dict()
    bootstrap = artifacts.bootstrap.read_text(encoding="utf-8")
    assert bootstrap.count(f"- head: `{refs.head}`\n") == 1
    assert bootstrap.count(f'action=get, id="{intent.id}"') == 1
    assert "Protected same-revision CI outcomes: required_passed=2;" in bootstrap
    value = payload["value"]
    assert isinstance(value, dict)
    payload.update(id="<intent>", commit_sha="<head>", value={**value, "source_sha": "<head>"})
    return gitlab_history._mac(
        "probe-context",
        {"policy": context.policy_digest, "intent": payload, "records": records},
    )
