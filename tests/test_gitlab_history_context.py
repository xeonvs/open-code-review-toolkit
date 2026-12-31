"""Exercise enrichment history inputs through actual adapter projection and stores."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.context.policy import parse_policy
from ocr_toolkit.evidence import EvidenceSnapshot, EvidenceStore, RefRole
from ocr_toolkit.evidence.artifacts import repository_artifacts, write_private_text
from ocr_toolkit.evidence.mcp import TOOL_NAME, evidence_summary
from ocr_toolkit.evidence.project import render_bootstrap
from ocr_toolkit.evidence.review_context import (
    merge_request_context_record,
    normalize_merge_request_context,
)
from ocr_toolkit.gitlab_history_context import capture
from ocr_toolkit.local_reuse_state import canonical_json
from ocr_toolkit.mcp_config import MCPCapability
from ocr_toolkit.posting.markers import build_marker, build_summary_run_marker
from ocr_toolkit.providers import gitlab_ci, gitlab_discussions
from ocr_toolkit.providers.gitlab_context import RawGitLabSnapshot
from ocr_toolkit.providers.gitlab_identity import GitLabUserIdentity
from tests.test_gitlab_discussions import note

BASE = "a" * 40
HEAD = "b" * 40
NEXT = "c" * 40
NOW = 1_787_220_000
CHECKS = ("functional-tests", "package")
CAPABILITIES = (MCPCapability(TOOL_NAME, (TOOL_NAME, "context_list", "context_get"), builtin=True),)


def thread(identifier, body, *, author=41):
    at = datetime.fromtimestamp(NOW - 90, timezone.utc).isoformat()
    return {
        "id": f"{identifier:040x}",
        "individual_note": True,
        "notes": [
            {
                **note(identifier, body, author={"id": author, "state": "active"}),
                "created_at": at,
                "updated_at": at,
            }
        ],
    }


@pytest.fixture
def enriched_capture(tmp_path, monkeypatch):
    examples = Path(__file__).parents[1] / "examples/gitlab/context"
    policy_input = json.loads((examples / "policy-discussions.json").read_bytes())
    policy_input["ci_outcomes"] = json.loads((examples / "policy-ci-outcomes.json").read_bytes())[
        "ci_outcomes"
    ]
    run_numbers = count(1)
    monkeypatch.setattr(review_runner.time, "time", lambda: NOW)
    monkeypatch.setenv("CI_API_V4_URL", "https://gitlab.example.invalid/api/v4")
    monkeypatch.setenv("GITLAB_API_TOKEN", "synthetic-gitlab-token")
    monkeypatch.setenv("CI_PROJECT_ID", "7")
    monkeypatch.setenv("CI_MERGE_REQUEST_IID", "9")
    monkeypatch.setenv("CI_PIPELINE_ID", "10")
    monkeypatch.delenv("OCR_REVIEW_CONTEXT_ADAPTERS_JSON", raising=False)

    def observe(
        *,
        mode="enriched",
        head=HEAD,
        description="Keep output in bytes.",
        human="The current percentage is used by a second caller.",
        extra_threads=(),
        check_time=NOW - 30,
        pipeline=10,
        foreign_pipeline=False,
        check_names=CHECKS,
        status="success",
        max_records=24,
        pagination_omitted=0,
    ):
        root = tmp_path / str(next(run_numbers))
        root.mkdir()
        artifacts = repository_artifacts(root)
        artifacts.directory.mkdir(mode=0o700)
        policy_input["budgets"]["max_records"] = max_records
        policy = parse_policy(canonical_json(policy_input))
        threads = (thread(1, human), *extra_threads)
        raw = RawGitLabSnapshot(
            identity=GitLabUserIdentity(99, "OCR_Bot"),
            threads=threads,
            pagination_omitted=pagination_omitted,
            digest=hashlib.sha256(canonical_json(threads)).hexdigest(),
        )

        def ci_page(url, *_args, **_kwargs):
            path = urlsplit(url).path
            data = {"id": pipeline, "sha": head}
            if path == "/api/v4/projects/7/pipelines":
                return [data], False
            assert path == f"/api/v4/projects/7/pipelines/{pipeline}/jobs"
            return [
                {
                    "id": number + 100,
                    "name": name,
                    "status": status,
                    "allow_failure": False,
                    "finished_at": datetime.fromtimestamp(check_time, timezone.utc).isoformat(),
                    "pipeline": {**data, "id": pipeline + int(foreign_pipeline)},
                }
                for number, name in enumerate(check_names)
            ], False

        monkeypatch.setattr(review_runner, "load_protected_policy", lambda *_a, **_k: policy)
        monkeypatch.setattr(gitlab_discussions, "_read_raw_snapshot", lambda *_a, **_k: raw)
        monkeypatch.setattr(gitlab_ci, "_read_page", ci_page)
        context = normalize_merge_request_context(
            provider="gitlab",
            project_id="7",
            merge_request_iid="9",
            source_sha=head,
            title="Validate the report",
            description=description,
            labels=["review"],
            source_branch="feature/report",
        )
        identity = review_runner.ReviewIdentity(
            source_sha=head,
            policy_sha=BASE,
            mr_author_id=41,
            context_mode=mode,
            context=context,
            target_sha=BASE,
            target_protection="protected",
            project_id="7",
            merge_request_iid="9",
        )
        store = EvidenceStore(
            base=EvidenceSnapshot(RefRole.BASE, BASE, ()),
            head=EvidenceSnapshot(RefRole.HEAD, head, ()),
            policy=EvidenceSnapshot(RefRole.POLICY, BASE, ()),
            target=EvidenceSnapshot(RefRole.TARGET, BASE, ()),
        )
        assert store.add(merge_request_context_record(context))
        store.write(artifacts.store)
        reader = SimpleNamespace(read_blob=lambda *_args: None)
        config, enrichment = review_runner._prepare_enrichment(
            identity, artifacts, reader, capture_history=True
        )
        assert (config is not None) == (enrichment is not None) == (mode == "enriched")
        bootstrap = render_bootstrap(
            store,
            capabilities=CAPABILITIES,
            context_hints=enrichment.bootstrap_hints if enrichment else (),
        )
        write_private_text(artifacts.bootstrap, bootstrap)
        proof = capture(identity, enrichment, artifacts, store, bootstrap, evidence_summary(store))
        assert artifacts.bootstrap.read_text(encoding="utf-8") == bootstrap
        return proof

    return observe


def test_metadata_binds_intent_without_admitting_discussions_or_ci(enriched_capture):
    baseline = enriched_capture(mode="metadata")
    child = enriched_capture(mode="metadata", head=NEXT, human="Changed", status="failed")
    assert baseline.eligible and child == baseline and child.threads is None
    assert baseline.scope != enriched_capture().scope
    assert baseline.scope != enriched_capture(mode="metadata", description="New task").scope
    assert not enriched_capture(mode="metadata", description="x" * 100_000).eligible


def test_context_history_preserves_actual_intent_and_ordered_discussions(enriched_capture):
    parent = enriched_capture()
    summary = thread(
        2, f"{build_marker(None)}\n{build_summary_run_marker('2' * 32)}\nSummary.", author=99
    )
    child = enriched_capture(head=NEXT, check_time=NOW - 10, extra_threads=(summary,))

    assert parent.eligible and child.eligible
    assert parent.scope == child.scope and parent.evidence == child.evidence
    assert parent.bootstrap == child.bootstrap and parent.summary == child.summary
    assert len(parent.threads) == 1 and len(child.threads) == 2
    assert "Summary." not in repr(child)
    changed_intent = enriched_capture(head=NEXT, description="Check percentages in the report.")
    changed_discussion = enriched_capture(head=NEXT, human="Use output as a signed delta.")
    assert changed_intent.eligible and changed_intent.scope != parent.scope
    assert changed_discussion.eligible and changed_discussion.scope != parent.scope


@pytest.mark.parametrize(
    "kwargs",
    [
        {"check_names": ("functional-tests",)},
        {"status": "failed"},
        {"pipeline": 11},
        {"foreign_pipeline": True},
        {"check_time": NOW - 86_401},
        {"max_records": 2},
        {"pagination_omitted": 1},
        {"extra_threads": (thread(2, "Bot note without a summary marker.", author=99),)},
    ],
)
def test_unproven_context_blocks_reuse_without_discarding_full_settings(enriched_capture, kwargs):
    proof = enriched_capture(**kwargs)
    assert not proof.eligible
    assert proof.scope and proof.evidence and proof.summary["head"] == "<head>"
    if kwargs.get("pagination_omitted"):
        assert proof.threads is None


@pytest.mark.parametrize("clipped", [False, True])
def test_addition_comparison_preserves_actual_summary_and_other_facts(clipped):
    from ocr_toolkit.addition_inputs import comparison
    from ocr_toolkit.evidence.model import EvidenceDelta, EvidenceRecord

    store = EvidenceStore(head=EvidenceSnapshot(RefRole.HEAD, BASE, ()))
    for kind, provenance in (
        ("repository.file", "git.ls_tree"),
        ("repository.change_category", "evidence.categorize"),
        ("repository.change_category", "other.source"),
    ):
        assert store.add(
            EvidenceRecord(
                kind, {"path": "fresh"}, "fresh", RefRole.HEAD, BASE, provenance=provenance
            )
        )
    store.deltas = (
        EvidenceDelta("repository.file", "repository", "fresh", "added", None, "fresh"),
    )
    summary = evidence_summary(store)
    bootstrap = (
        "short" if clipped else "Overview\n## Evidence coverage\n\n- records: 3; scoped coverage: 0"
    )
    text, view = comparison(store, bootstrap, summary)
    assert text == bootstrap.replace("records: 3", "records: 1")
    assert view["records"] == 1
    assert view["kinds"] == {"repository.change_category": 1}
    assert view["deltas"] == {}
    assert summary == evidence_summary(store) and summary["records"] == 3
    invalid = dict(summary, components={})
    assert comparison(store, bootstrap, invalid) == (bootstrap, invalid)
