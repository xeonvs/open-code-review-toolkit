"""Qualify the current combined GitLab context through the model-facing MCP boundary."""

from __future__ import annotations

import hmac
import json
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.context.policy import POLICY_PATH
from ocr_toolkit.evidence import EvidenceSnapshot, EvidenceStore, RefRole
from ocr_toolkit.evidence.artifacts import repository_artifacts
from ocr_toolkit.evidence.mcp import TOOL_NAME, serve
from ocr_toolkit.evidence.project import render_bootstrap
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.evidence.review_context import (
    merge_request_context_record,
    normalize_merge_request_context,
)
from ocr_toolkit.local_reuse_state import canonical_json
from ocr_toolkit.mcp_config import MCPCapability, MCPContextConfig
from ocr_toolkit.posting.markers import build_marker, build_summary_run_marker
from ocr_toolkit.providers import gitlab_discussions
from ocr_toolkit.providers.gitlab_context import RawGitLabSnapshot
from tests.test_evidence_repository import git
from tests.test_gitlab_ci import _job
from tests.test_gitlab_discussions import DiscussionHandler, environment, gitlab_peer, note

NOW = 1_787_220_000
EARLY = "2026-08-20T08:00:00Z"
LATE = "2026-08-20T09:00:00Z"
DISCUSSIONS = "forge:gitlab_discussions"
REMEDIATION = "forge:gitlab_remediation_threads"
CI = "forge:ci_outcomes"
BOTH_CHECKS = {"required_failed": 1, "required_passed": 1}
BOT = {"id": 99, "state": "active"}
HUMAN_TEXT = "Keep validating values from neighboring files."
FINDING_TEXT = "Finding: validate the supplied value."
REPLY_TEXT = "The proposed correction still needs a check."
SYSTEM_REPLY = "System event inside the finding thread."
USER_PATH = "/api/v4/user"
DISCUSSION_PATH = "/api/v4/projects/7/merge_requests/9/discussions"
PIPELINE_PATH = "/api/v4/projects/7/pipelines"
CAPABILITIES = (MCPCapability(TOOL_NAME, (TOOL_NAME, "context_list", "context_get"), builtin=True),)


def discussion(*notes: dict[str, object], individual: bool = True) -> dict[str, object]:
    return {"individual_note": individual, "notes": list(notes)}


def finding(head: str, *, resolved: bool = False) -> dict[str, object]:
    return note(
        2,
        build_marker("a" * 32) + "\n" + FINDING_TEXT,
        author=BOT,
        resolved=resolved,
        position={
            "position_type": "text",
            "new_path": "src/example.py",
            "new_line": 2,
            "head_sha": head,
        },
    )


def checks(*jobs: dict[str, object]) -> list[dict[str, object]]:
    return list(jobs) or [
        _job("functional-tests", pipeline_id=10, job_id=1001, finished_at=EARLY),
        _job("package", pipeline_id=10, status="failed", finished_at=EARLY),
    ]


def _wire_results(
    evidence_path: Path,
    config: MCPContextConfig,
    calls: list[tuple[str, dict[str, object]]],
) -> list[dict[str, Any]]:
    requests = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        *(
            {"id": index, "method": "tools/call", "params": {"name": name, "arguments": args}}
            for index, (name, args) in enumerate(calls, start=3)
        ),
    ]
    stdout = StringIO()
    assert (
        serve(
            evidence_path,
            StringIO(
                "".join(json.dumps({"jsonrpc": "2.0", **request}) + "\n" for request in requests)
            ),
            stdout,
            context_path=Path(config.store_path),
            context_run_id=config.run_id,
            context_policy_digest=config.policy_digest,
        )
        == 0
    )
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [reply["id"] for reply in replies] == list(range(1, len(calls) + 3))
    assert {tool["name"] for tool in replies[1]["result"]["tools"]} >= {
        "context_list",
        "context_get",
    }
    return [reply["result"] for reply in replies[2:]]


def _payload(result: dict[str, Any]) -> Any:
    assert result.get("isError", False) is False
    return json.loads(result["content"][0]["text"])


@dataclass(frozen=True)
class EnrichedContext:
    listed: dict[str, Any]
    fetched: list[dict[str, Any]]
    intent: dict[str, Any]
    summary: dict[str, Any]
    receipt: review_runner.EnrichmentReceipt
    bootstrap: str
    previous_handle_rejected: bool | None

    def records(self, resource_class: str) -> list[dict[str, Any]]:
        return [
            entry["record"] for entry in self.fetched if entry["resource_class"] == resource_class
        ]


@dataclass(frozen=True)
class EnrichedGitLab:
    root: Path
    policy_sha: str
    pages: dict[str, object]
    handler: type[DiscussionHandler]
    monkeypatch: pytest.MonkeyPatch

    def advance_head(self, value: int) -> str:
        source = self.root / "src/example.py"
        source.parent.mkdir(exist_ok=True)
        source.write_text(f"def example():\n    return {value}\n", encoding="utf-8")
        git(self.root, "add", "--", POLICY_PATH, "src/example.py")
        git(self.root, "commit", "-qm", f"Implementation {value}")
        return git(self.root, "rev-parse", "HEAD")

    def observe(
        self,
        head: str,
        *,
        discussions: list[dict[str, object]],
        ci_jobs: dict[int, list[dict[str, object]]] | None = None,
        current_pipeline: int = 10,
        previous_handle: str | None = None,
        description: str = "A synthetic merge request.",
        now: int = NOW,
    ) -> EnrichedContext:
        job_pages = ci_jobs or {10: checks()}
        self.pages.clear()
        self.pages.update(
            {
                USER_PATH: {"id": 99, "username": "OCR_Bot"},
                DISCUSSION_PATH: discussions,
                PIPELINE_PATH: [{"id": pipeline, "sha": head} for pipeline in job_pages],
                **{
                    f"{PIPELINE_PATH}/{pipeline}/jobs": [
                        {**job, "pipeline": {"id": pipeline, "sha": head}} for job in rows
                    ]
                    for pipeline, rows in job_pages.items()
                },
            }
        )
        self.handler.requests.clear()
        self.monkeypatch.setenv("CI_PIPELINE_ID", str(current_pipeline))
        self.monkeypatch.setattr(review_runner.time, "time", lambda: now)
        context = normalize_merge_request_context(
            provider="gitlab",
            project_id="7",
            merge_request_iid="9",
            source_sha=head,
            title="Validate the reviewed implementation",
            description=description,
            labels=[],
            source_branch="feature/context",
        )
        identity = review_runner.ReviewIdentity(
            source_sha=head,
            policy_sha=self.policy_sha,
            mr_author_id=41,
            context_mode="enriched",
            context=context,
            target_sha=self.policy_sha,
            target_protection="protected",
        )
        artifacts = repository_artifacts(self.root)
        artifacts.directory.mkdir(mode=0o700, exist_ok=True)
        config, receipt = review_runner._prepare_enrichment(
            identity, artifacts, GitRepositoryReader(self.root, local_only=True)
        )
        assert config is not None and receipt is not None
        expected_paths = [USER_PATH, DISCUSSION_PATH] * 2 + [
            PIPELINE_PATH,
            *(f"{PIPELINE_PATH}/{pipeline}/jobs" for pipeline in job_pages),
        ] * 2
        requests = [urlsplit(request) for request in self.handler.requests]
        assert [request.path for request in requests] == expected_paths
        assert [
            parse_qs(request.query)["sha"] for request in requests if request.path == PIPELINE_PATH
        ] == [[head], [head]]

        evidence = EvidenceStore(
            base=EvidenceSnapshot(RefRole.BASE, self.policy_sha, ()),
            head=EvidenceSnapshot(RefRole.HEAD, head, ()),
            policy=EvidenceSnapshot(RefRole.POLICY, self.policy_sha, ()),
            target=EvidenceSnapshot(RefRole.TARGET, self.policy_sha, ()),
        )
        intent = merge_request_context_record(context)
        assert evidence.add(intent)
        evidence.write(artifacts.store)
        summary_result, intent_result, listed_result = _wire_results(
            artifacts.store,
            config,
            [
                (TOOL_NAME, {"action": "summary"}),
                (TOOL_NAME, {"action": "get", "id": intent.id}),
                ("context_list", {}),
            ],
        )
        summary = _payload(summary_result)
        assert summary["head"] == head and summary["merge_request_context"]["records"] == 1
        intent_response = _payload(intent_result)["record"]
        assert intent_response == intent.to_dict()
        listed = _payload(listed_result)
        assert listed["next_cursor"] is None
        calls = [("context_get", {"handle": row["handle"]}) for row in listed["records"]]
        if previous_handle is not None:
            calls.append(("context_get", {"handle": previous_handle}))
        replies = _wire_results(artifacts.store, config, calls)
        previous_handle_rejected = (
            replies.pop().get("isError") is True if previous_handle is not None else None
        )
        fetched = [_payload(result) for result in replies]
        assert [entry["handle"] for entry in fetched] == [
            row["handle"] for row in listed["records"]
        ]
        bootstrap = render_bootstrap(
            evidence, capabilities=CAPABILITIES, context_hints=receipt.bootstrap_hints
        )
        return EnrichedContext(
            listed, fetched, intent_response, summary, receipt, bootstrap, previous_handle_rejected
        )


@pytest.fixture
def enriched_gitlab(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[EnrichedGitLab]:
    root = tmp_path / "repository"
    root.mkdir()
    git(root, "init", "-q")
    examples = Path(__file__).parents[1] / "examples/gitlab/context"
    policy = json.loads((examples / "policy-discussions.json").read_bytes())
    ci_policy = json.loads((examples / "policy-ci-outcomes.json").read_bytes())
    policy["ci_outcomes"] = ci_policy["ci_outcomes"]
    if hasattr(request, "param"):
        policy["budgets"]["max_records"] = request.param
    policy_file = root / POLICY_PATH
    policy_file.parent.mkdir()
    policy_file.write_text(json.dumps(policy), encoding="utf-8")
    git(root, "add", POLICY_PATH)
    git(root, "commit", "-qm", "Protected combined v4 policy")
    policy_sha = git(root, "rev-parse", "HEAD")
    # The source branch supplies a valid CI-only policy. Discussions require the protected commit.
    policy_file.write_text(json.dumps(ci_policy), encoding="utf-8")
    pages: dict[str, object] = {}

    class CombinedPeer(DiscussionHandler):
        def do_GET(self) -> None:
            type(self).requests.append(self.path)
            path = urlsplit(self.path).path
            if self.headers.get("PRIVATE-TOKEN") != "synthetic-token" or path not in pages:
                self.send_error(404)
                return
            body = json.dumps(pages[path]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    monkeypatch.delenv("OCR_REVIEW_CONTEXT_ADAPTERS_JSON", raising=False)
    with gitlab_peer(tmp_path / "peer", handler=CombinedPeer) as api_root:
        for key, value in environment(api_root).items():
            monkeypatch.setenv(key, value)
        yield EnrichedGitLab(root, policy_sha, pages, CombinedPeer, monkeypatch)


def _ci_view(
    check: str, paths: list[str], status: str, origin: str, completed_at: int
) -> dict[str, object]:
    return {
        "descriptor": "ci_outcome",
        "ci_outcome": {
            "check": check,
            "revision": "reviewed_head",
            "status": status,
            "requirement": "required",
            "scope": {"mode": "declared", "path_prefixes": paths},
            "origin": origin,
            "completed_at": completed_at,
        },
    }


def _stable_enriched_scope(key: bytes, result: EnrichedContext, raw: RawGitLabSnapshot) -> bytes:
    """Compare this complete, unpositioned fixture for groups without context reads."""

    assert raw.pagination_omitted == 0
    assert (
        result.listed["completeness"]
        == result.receipt.completeness
        == {DISCUSSIONS: "complete", REMEDIATION: "complete", CI: "complete"}
    )
    assert not any(result.receipt.degradation_counts.values())
    assert not result.receipt.legacy_policy
    head = result.summary["head"]
    intent = result.intent
    value = intent["value"]
    assert head == intent["commit_sha"] == value["source_sha"]
    assert intent["trust"] == "invocation"
    assert (
        value["provider"] == "gitlab"
        and value["project_id"] == "7"
        and value["merge_request_iid"] == "9"
    )
    assert value["authoritative_for_actions"] is False
    assert all(field["status"] in {"absent", "admitted"} for field in value["fields"].values())
    head_line = f"- head: `{head}`\n"
    intent_call = f'action=get, id="{intent["id"]}"'
    assert result.bootstrap.count(head_line) == result.bootstrap.count(intent_call) == 1

    checks = [row["ci_outcome"] for row in result.records("ci_outcome")]
    assert [row["check"] for row in checks] == ["functional-tests", "package"]
    assert all(row["status"] == "passed" and row["origin"] == "current_pipeline" for row in checks)
    scope = {
        "policy": result.receipt.policy_digest,
        "complete": result.listed["completeness"],
        "inventory": [
            [row["source"], row["resource_class"], row["descriptor"], row["mutable"]]
            for row in result.listed["records"]
        ],
        "intent": {
            **intent,
            "id": "<intent>",
            "commit_sha": "<head>",
            "value": {**value, "source_sha": "<head>"},
        },
        "summary": {**result.summary, "head": "<head>"},
        "bootstrap": result.bootstrap.replace(head_line, "- head: <head>\n", 1).replace(
            intent_call, "action=get, id=<intent>", 1
        ),
        "discussions": raw.threads,
        "models": result.records("issue"),
        "publication": result.receipt.forbidden_publication,
        # Acquisition validates each timestamp against the captured policy and run clock.
        "ci": [
            {name: value for name, value in row.items() if name != "completed_at"} for row in checks
        ],
    }
    return hmac.digest(key, b"test-enriched-context\0" + canonical_json(scope), "sha256")


def test_combined_context_compares_stable_heads_without_hiding_actor_or_intent_changes(
    enriched_gitlab: EnrichedGitLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use recorded TLS inputs and verified model views before allowing drift in run identifiers."""

    snapshots = []
    read_raw = gitlab_discussions._read_raw_snapshot

    def observe_raw(*args: Any, **kwargs: Any) -> RawGitLabSnapshot:
        snapshot = read_raw(*args, **kwargs)
        snapshots.append(snapshot)
        return snapshot

    monkeypatch.setattr(gitlab_discussions, "_read_raw_snapshot", observe_raw)
    parent = enriched_gitlab.advance_head(1)
    child = enriched_gitlab.advance_head(2)
    original_description = f"Preserve behavior from commit {parent}."
    changed_description = f"Preserve behavior from commit {child}."
    key = secrets.token_bytes(32)

    def observe(
        head: str, description: str, *, author_id: int = 41, previous_handle: str | None = None
    ) -> tuple[EnrichedContext, RawGitLabSnapshot, bytes]:
        snapshots.clear()
        pipeline, finished, now = (10, EARLY, NOW) if head == parent else (20, LATE, NOW + 1800)
        result = enriched_gitlab.observe(
            head,
            discussions=[
                discussion(note(1, HUMAN_TEXT, author={"id": author_id, "state": "active"}))
            ],
            ci_jobs={
                pipeline: [
                    _job(
                        "functional-tests",
                        pipeline_id=pipeline,
                        job_id=pipeline * 100 + 1,
                        finished_at=finished,
                    ),
                    _job("package", pipeline_id=pipeline, finished_at=finished),
                ]
            },
            current_pipeline=pipeline,
            previous_handle=previous_handle,
            description=description,
            now=now,
        )
        first, admitted = snapshots
        assert first == admitted
        assert result.intent["value"]["fields"]["description"] == {
            "status": "admitted",
            "value": description,
        }
        assert result.records("issue") == [
            {"descriptor": "discussion", "state": "open", "text": HUMAN_TEXT}
        ]
        assert result.records("remediation_thread") == []
        assert result.receipt.bootstrap_hints == {"required_passed": 2}
        completed_at = 1_787_212_800 if head == parent else 1_787_216_400
        assert result.records("ci_outcome") == [
            _ci_view(
                "functional-tests", ["src/", "tests/"], "passed", "current_pipeline", completed_at
            ),
            _ci_view(
                "package", ["pyproject.toml", "src/"], "passed", "current_pipeline", completed_at
            ),
        ]
        return result, admitted, _stable_enriched_scope(key, result, admitted)

    before, _, before_scope = observe(parent, original_description)
    after, raw, after_scope = observe(
        child, original_description, previous_handle=before.listed["records"][0]["handle"]
    )
    substituted, changed_raw, substituted_scope = observe(child, original_description, author_id=42)
    edited, _, edited_scope = observe(child, changed_description)

    assert before.intent["id"] != after.intent["id"]
    assert before.listed["records"][0]["handle"] != after.listed["records"][0]["handle"]
    assert after.previous_handle_rejected is True
    assert before.listed["records"][0]["expiry"] < after.listed["records"][0]["expiry"]
    assert before.records("ci_outcome") != after.records("ci_outcome")
    assert before_scope == after_scope

    assert (
        substituted.records("issue") == after.records("issue")
        and raw.threads != changed_raw.threads
    )
    assert substituted_scope != after_scope
    assert edited_scope != before_scope
    assert edited.intent["value"]["fields"]["description"]["value"].replace(child, "<head>") == (
        before.intent["value"]["fields"]["description"]["value"].replace(parent, "<head>")
    )


def test_combined_context_keeps_ci_origin_and_check_identity_when_bootstrap_counts_match(
    enriched_gitlab: EnrichedGitLab,
) -> None:
    head = enriched_gitlab.advance_head(1)
    human = discussion(note(1, HUMAN_TEXT))
    initial = enriched_gitlab.observe(head, discussions=[human])
    concurrent_jobs = {
        10: checks(),
        11: checks(
            _job(
                "functional-tests", pipeline_id=11, status="failed", job_id=1101, finished_at=LATE
            ),
            _job("package", pipeline_id=11, finished_at=LATE),
        ),
    }
    concurrent = enriched_gitlab.observe(
        head,
        discussions=[human],
        ci_jobs=concurrent_jobs,
        previous_handle=initial.listed["records"][0]["handle"],
    )
    next_job = enriched_gitlab.observe(
        head, discussions=[human], ci_jobs=concurrent_jobs, current_pipeline=11
    )

    assert initial.bootstrap == concurrent.bootstrap == next_job.bootstrap
    assert "required_failed=1, required_passed=1" in initial.bootstrap
    for result in (initial, concurrent, next_job):
        assert result.receipt.bootstrap_hints == BOTH_CHECKS
        assert result.listed["completeness"] == {
            DISCUSSIONS: "complete",
            REMEDIATION: "complete",
            CI: "complete",
        }
        assert result.records("issue") == [
            {"descriptor": "discussion", "state": "open", "text": HUMAN_TEXT}
        ]
        assert result.receipt.forbidden_publication == (HUMAN_TEXT,)
    assert concurrent.previous_handle_rejected is True
    assert initial.listed["records"][0]["handle"] != concurrent.listed["records"][0]["handle"]
    assert initial.records("ci_outcome") == [
        _ci_view(
            "functional-tests", ["src/", "tests/"], "passed", "current_pipeline", 1_787_212_800
        ),
        _ci_view(
            "package", ["pyproject.toml", "src/"], "failed", "current_pipeline", 1_787_212_800
        ),
    ]
    assert concurrent.records("ci_outcome") == [
        _ci_view(
            "functional-tests",
            ["src/", "tests/"],
            "failed",
            "same_revision_pipeline",
            1_787_216_400,
        ),
        _ci_view(
            "package", ["pyproject.toml", "src/"], "passed", "same_revision_pipeline", 1_787_216_400
        ),
    ]
    assert next_job.records("ci_outcome") == [
        _ci_view(
            "functional-tests", ["src/", "tests/"], "failed", "current_pipeline", 1_787_216_400
        ),
        _ci_view(
            "package", ["pyproject.toml", "src/"], "passed", "current_pipeline", 1_787_216_400
        ),
    ]


def test_combined_context_tracks_remediation_across_reply_resolution_and_new_head(
    enriched_gitlab: EnrichedGitLab,
) -> None:
    head = enriched_gitlab.advance_head(1)
    human = discussion(note(1, HUMAN_TEXT))
    root = finding(head)
    without_reply = enriched_gitlab.observe(
        head, discussions=[human, discussion(root, individual=False)]
    )
    assert without_reply.listed["completeness"][REMEDIATION] == "complete"
    assert without_reply.records("remediation_thread") == []

    reply = note(3, REPLY_TEXT)
    system_reply = note(4, SYSTEM_REPLY, system=True)
    reopened_thread = discussion(root, reply, system_reply, individual=False)
    with_reply = enriched_gitlab.observe(head, discussions=[human, reopened_thread])
    resolved = enriched_gitlab.observe(
        head,
        discussions=[
            human,
            discussion(finding(head, resolved=True), reply, system_reply, individual=False),
        ],
    )
    reopened = enriched_gitlab.observe(head, discussions=[human, reopened_thread])
    new_head = enriched_gitlab.advance_head(2)
    outdated = enriched_gitlab.observe(new_head, discussions=[human, reopened_thread])
    reanchored = enriched_gitlab.observe(
        new_head,
        discussions=[human, discussion(finding(new_head), reply, system_reply, individual=False)],
    )

    actor_ids = []
    for result in (with_reply, reopened, reanchored):
        assert result.listed["completeness"][REMEDIATION] == "complete"
        assert result.receipt.mutable_admitted is True
        (record,) = result.records("remediation_thread")
        view = record["remediation_thread"]
        assert view["root"]["text"] == FINDING_TEXT
        assert view["anchor_state"] == "current"
        assert view["completeness"] == "complete"
        assert view["counts"] == {"outdated": 0, "replies": 2, "resolved": 0}
        assert [
            (entry["order"], entry["author_class"], entry["text"]) for entry in view["replies"]
        ] == [(0, "user", REPLY_TEXT), (1, "system", SYSTEM_REPLY)]
        assert {FINDING_TEXT, REPLY_TEXT, SYSTEM_REPLY} <= set(result.receipt.forbidden_publication)
        ids = {
            view["root"]["author_pseudonym"],
            *(reply["author_pseudonym"] for reply in view["replies"]),
        }
        assert len(ids) == 3
        actor_ids.append(ids)
    assert actor_ids[0].isdisjoint(actor_ids[1])
    for result in (resolved, outdated):
        assert result.listed["completeness"][REMEDIATION] == "partial"
        assert result.records("remediation_thread") == []
        assert result.receipt.mutable_admitted is False
        assert not {FINDING_TEXT, REPLY_TEXT, SYSTEM_REPLY} & set(
            result.receipt.forbidden_publication
        )
    for result in (without_reply, with_reply, resolved, reopened, outdated, reanchored):
        assert result.listed["completeness"][DISCUSSIONS] == "complete"
        assert result.records("issue") == without_reply.records("issue")
        assert result.records("ci_outcome") == without_reply.records("ci_outcome")
        assert "must-not-survive" not in json.dumps(result.fetched)
        assert "src/example.py" not in json.dumps(result.fetched)


def test_combined_context_surfaces_standalone_summary_and_system_omissions(
    enriched_gitlab: EnrichedGitLab,
) -> None:
    head = enriched_gitlab.advance_head(1)
    human = discussion(note(1, HUMAN_TEXT))
    complete = enriched_gitlab.observe(head, discussions=[human])
    for omitted in (
        note(5, build_summary_run_marker("2" * 32) + "\nPosted review summary.", author=BOT),
        note(6, "Standalone system event.", system=True),
    ):
        snapshot = enriched_gitlab.observe(head, discussions=[discussion(omitted), human])
        assert snapshot.listed["completeness"] == {
            DISCUSSIONS: "partial",
            REMEDIATION: "complete",
            CI: "complete",
        }
        assert snapshot.listed["completeness"] == snapshot.receipt.completeness
        assert snapshot.receipt.degradation_counts == {"invalid": 0, "limit": 1, "unavailable": 0}
        assert snapshot.receipt.required_degraded is False
        assert snapshot.records("issue") == complete.records("issue")
        assert snapshot.records("ci_outcome") == complete.records("ci_outcome")
        assert snapshot.receipt.forbidden_publication == complete.receipt.forbidden_publication


@pytest.mark.parametrize("enriched_gitlab", [4], indirect=True)
def test_combined_context_counts_budget_displacement_in_tool_inventory_and_bootstrap(
    enriched_gitlab: EnrichedGitLab,
) -> None:
    head = enriched_gitlab.advance_head(1)
    human = discussion(note(1, HUMAN_TEXT))
    thread = discussion(finding(head), note(3, REPLY_TEXT), individual=False)
    complete = enriched_gitlab.observe(head, discussions=[human, thread])
    extra_text = "Also check behavior of the caller."
    limited = enriched_gitlab.observe(
        head, discussions=[human, thread, discussion(note(5, extra_text))]
    )

    assert complete.listed["completeness"] == {
        DISCUSSIONS: "complete",
        REMEDIATION: "complete",
        CI: "complete",
    }
    assert limited.listed["completeness"] == {
        DISCUSSIONS: "complete",
        REMEDIATION: "complete",
        CI: "partial",
    }
    assert limited.receipt.completeness == limited.listed["completeness"]
    assert limited.receipt.degradation_counts == {"invalid": 0, "limit": 1, "unavailable": 0}
    assert limited.receipt.required_degraded is False
    assert [row["source"] for row in complete.listed["records"]] == [
        DISCUSSIONS,
        REMEDIATION,
        CI,
        CI,
    ]
    assert [row["source"] for row in limited.listed["records"]] == [
        DISCUSSIONS,
        DISCUSSIONS,
        REMEDIATION,
        CI,
    ]
    assert limited.records("issue") == [
        *complete.records("issue"),
        {"descriptor": "discussion", "state": "open", "text": extra_text},
    ]
    assert [entry["ci_outcome"]["check"] for entry in complete.records("ci_outcome")] == [
        "functional-tests",
        "package",
    ]
    assert limited.records("ci_outcome") == complete.records("ci_outcome")[:1]
    assert "required_failed=1, required_passed=1" in complete.bootstrap
    assert "required_failed" not in limited.bootstrap
    assert "required_passed=1" in limited.bootstrap
