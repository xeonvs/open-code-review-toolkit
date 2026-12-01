"""Verify local dependency observations against immutable Git and evidence."""

import json
from collections import Counter

import pytest

from ocr_toolkit import local_incremental_replay
from ocr_toolkit.evidence import CoverageRecord, CoverageState, EvidenceStore, RefRole
from ocr_toolkit.evidence.actions import ACTION_RECEIPT_BUCKETS, EVIDENCE_ACTIONS
from ocr_toolkit.evidence.mcp import (
    COVERAGE_TOOL_NAME,
    SEARCH_TOOL_NAME,
    TOOL_NAME,
    call_named_tool,
    evidence_summary,
)
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.local_incremental_dependencies import NativeDependencies, dependency_path
from ocr_toolkit.local_incremental_replay import ReplayVerifier, observed_replay
from ocr_toolkit.local_incremental_state import IncrementalError, ToolReplay
from ocr_toolkit.review_range import ReviewRange
from tests.test_evidence_repository import git


@pytest.fixture(scope="module")
def review_revisions(tmp_path_factory):
    root = tmp_path_factory.mktemp("dependency-replay")
    git(root, "init", "-q")
    (root / "notes").mkdir()
    (root / "notes" / "release.md").write_text("A steady detail\n")
    (root / "notes" / "README.md").write_text("An independent document\n")
    status = root / "status.md"
    status.write_text("Original status\n")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    status.write_text("Ready status\n")
    git(root, "commit", "-qam", "reviewed")
    reviewed = git(root, "rev-parse", "HEAD")
    status.write_text("Active status\n")
    git(root, "commit", "-qam", "follow-up")
    return root, base, reviewed, git(root, "rev-parse", "HEAD")


@pytest.mark.parametrize(
    ("tool", "arguments", "output", "remains_valid"),
    (
        (
            "code_search",
            {"search_text": "READY", "file_patterns": ["*.md"]},
            "File: status.md\nMatch lines: 1\n1|Ready status\n\n",
            False,
        ),
        (
            "code_search",
            {"search_text": "READY", "case_sensitive": True},
            "No matches found",
            True,
        ),
        (
            "code_search",
            {"search_text": "steady", "file_patterns": ["notes/*.md"]},
            "File: notes/release.md\nMatch lines: 1\n1|A steady detail\n\n",
            True,
        ),
        (
            "code_search",
            {"search_text": "Original", "side": "old"},
            "File: status.md\nMatch lines: 1\n1|Original status\n\n",
            True,
        ),
        ("file_find", {"query_name": "readme"}, "notes/README.md", True),
        ("file_find", {"query_name": r"notes\release"}, "notes/release.md", True),
        (
            "file_find",
            {"query_name": "README", "case_sensitive": True, "side": "old"},
            "notes/README.md",
            True,
        ),
        ("file_find", {"query_name": "nonexistent"}, "// The file was not found", True),
        (
            "file_read_diff",
            {"path_array": ["status.md"]},
            "==== FILE: status.md ====\n"
            "diff --git a/status.md b/status.md\n"
            "--- a/status.md\n+++ b/status.md\n@@ -1 +1 @@\n-Original status\n"
            "+Ready status\n\n",
            False,
        ),
    ),
)
def test_replay_reproduces_immutable_native_output_and_detects_changes(
    review_revisions, tool, arguments, output, remains_valid
):
    root, base, reviewed, head = review_revisions
    reader = GitRepositoryReader(root)
    if arguments.get("side") == "old":
        output = f"SIDE: old\nREVISION: {base}\n{output}"
    observed = observed_replay(tool, arguments, output)
    prior = ReplayVerifier(reader, ReviewRange(base, reviewed), None, lambda _: True)
    current = ReplayVerifier(reader, ReviewRange(base, head), None, lambda _: True)
    assert prior.verifies(observed)
    assert current.verifies(observed) is remains_valid


def test_excess_search_matches_do_not_confirm_a_partial_observation(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "status.md").write_text("ordinary text\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "status.md").write_text("searchable line\n" * 101)
    git(tmp_path, "commit", "-qam", "head")
    head = git(tmp_path, "rev-parse", "HEAD")
    verifier = ReplayVerifier(
        GitRepositoryReader(tmp_path), ReviewRange(base, head), None, lambda _: True
    )
    arguments = {"search_text": "searchable"}
    partial_output = (
        "File: status.md\nMatch lines: 100\n"
        + "".join(f"{line}|searchable line\n" for line in range(1, 101))
        + "\n"
    )
    with pytest.raises(IncrementalError, match="complete match limit"):
        verifier._execute("code_search", arguments)
    assert not verifier.verifies(observed_replay("code_search", arguments, partial_output))


def test_duplicate_diff_paths_are_counted_against_the_aggregate_budget(
    review_revisions, monkeypatch
):
    root, base, _, head = review_revisions
    verifier = ReplayVerifier(
        GitRepositoryReader(root), ReviewRange(base, head), None, lambda _: True
    )
    one_path = {"path_array": ["status.md"]}
    two_paths = {"path_array": ["status.md", "status.md"]}
    rendered = verifier._execute("file_read_diff", one_path)
    assert verifier._execute("file_read_diff", two_paths) == rendered * 2
    monkeypatch.setattr(local_incremental_replay, "_MAX_RESULT_BYTES", len(rendered.encode()))
    assert verifier._execute("file_read_diff", one_path) == rendered
    with pytest.raises(IncrementalError, match="native diff exceeds the replay result budget"):
        verifier._execute("file_read_diff", two_paths)


def test_search_cannot_prove_absence_when_gitlinks_are_present(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "status.md").write_text("ordinary text\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "update-index", "--add", "--cacheinfo", f"160000,{base},vendor")
    git(tmp_path, "commit", "-qm", "add immutable pointer")
    head = git(tmp_path, "rev-parse", "HEAD")
    verifier = ReplayVerifier(
        GitRepositoryReader(tmp_path), ReviewRange(base, head), None, lambda _: True
    )
    arguments = {"search_text": "missing"}
    with pytest.raises(IncrementalError, match="Git submodules"):
        verifier._execute("code_search", arguments)
    assert not verifier.verifies(observed_replay("code_search", arguments, "No matches found"))
    assert not (tmp_path / "vendor").exists()


def test_replay_budget_counts_distinct_queries_and_keeps_verified_results(review_revisions):
    root, base, _, head = review_revisions
    verifier = ReplayVerifier(
        GitRepositoryReader(root), ReviewRange(base, head), None, lambda _: True
    )
    queries = [
        observed_replay(
            "file_find", {"query_name": f"missing-{index}"}, "// The file was not found"
        )
        for index in range(65)
    ]
    assert all(verifier.verifies(query) for query in queries[:-1])
    assert not verifier.verifies(queries[-1])
    assert verifier.verifies(queries[0])


@pytest.mark.parametrize(
    ("tool", "arguments"),
    (
        ("tracker__echo", '{"text":"external"}'),
        ("future_native_tool", "{}"),
        ("code_search", '{"search_text":"[a-z]","use_perl_regexp":true}'),
        ("code_search", '{"search_text":"text","case_sensitive":"true"}'),
        ("code_search", '{"search_text":"text","file_patterns":["../outside"]}'),
        ("code_search", '{"search_text":"text","search_text":"other"}'),
        ("file_find", '{"query_name":"private word"}'),
        ("file_read_diff", '{"path_array":["notes/release.md","status.md"]}'),
        ("file_read_diff", '{"path_array":["../outside"]}'),
        (TOOL_NAME, '{"action":"summary"}'),
    ),
)
def test_replay_revalidates_saved_interactions_before_access(
    review_revisions, tool, arguments, monkeypatch
):
    def unexpected_call(*_args):
        pytest.fail("unvalidated interaction reached replay dispatch")

    monkeypatch.setattr(ReplayVerifier, "_execute", unexpected_call)
    root, base, _, head = review_revisions
    verifier = ReplayVerifier(
        GitRepositoryReader(root),
        ReviewRange(base, head),
        EvidenceStore(),
        lambda value: value not in {"status.md", "private word"},
    )
    saved = ToolReplay(tool, arguments, "a" * 64)
    assert not verifier.verifies(saved)


def test_evidence_replay_requires_complete_query_results_and_the_same_current_store(
    review_revisions,
):
    root, base, _, head = review_revisions
    store = EvidenceStore()
    coverage = CoverageRecord(
        component="python",
        domain="dependency.declared",
        scope="requirements.txt",
        state=CoverageState.COMPLETE,
        reasons=("bounded-source-complete",),
        ref=RefRole.HEAD,
        commit_sha=head,
    )
    assert store.add_coverage(coverage)
    reader = GitRepositoryReader(root)
    review_range = ReviewRange(base, head)
    previous = ReplayVerifier(reader, review_range, store, lambda _: True)
    empty = ReplayVerifier(reader, review_range, EvidenceStore(), lambda _: True)
    missing = ReplayVerifier(reader, review_range, None, lambda _: True)
    arguments = (
        (TOOL_NAME, {"action": "get", "id": coverage.id}),
        (TOOL_NAME, {"action": "list", "kind": "repository.evidence_coverage"}),
        (SEARCH_TOOL_NAME, {"query": "unrecorded dependency"}),
        (
            COVERAGE_TOOL_NAME,
            {
                "kind": "dependency.declared",
                "component": "python",
                "path": "requirements.txt",
                "ref": "head",
            },
        ),
    )
    for tool, args in arguments:
        response = call_named_tool(store, tool, args)["content"][0]["text"]
        replay = observed_replay(tool, args, json.dumps(json.loads(response), indent=2))
        assert previous.verifies(replay)
        assert not missing.verifies(replay)
        assert empty.verifies(replay) is (tool == SEARCH_TOOL_NAME)
    incomplete = call_named_tool(EvidenceStore(), COVERAGE_TOOL_NAME, arguments[-1][1])
    with pytest.raises(IncrementalError, match="incomplete"):
        observed_replay(COVERAGE_TOOL_NAME, arguments[-1][1], incomplete["content"][0]["text"])


@pytest.mark.parametrize(
    ("tool", "arguments", "response"),
    (
        ("code_search", {"search_text": "synthetic"}, ""),
        ("code_search", {"search_text": "synthetic"}, "x" * (256 * 1024 + 1)),
        (TOOL_NAME, {"action": "get", "id": "expected"}, '{"record":{"id":"different"}}'),
        (TOOL_NAME, {"action": "list"}, '{"records":[],"returned":0,"next_cursor":"pending"}'),
        (
            SEARCH_TOOL_NAME,
            {"query": "missing"},
            '{"schema_version":"ocr.evidence-search/v1","matches":[],"returned":0,'
            '"total_matches":1,"truncated":true}',
        ),
        (
            SEARCH_TOOL_NAME,
            {"query": "missing"},
            '{"schema_version":"ocr.evidence-search/v1","matches":[],"returned":false,'
            '"total_matches":0,"truncated":false}',
        ),
    ),
)
def test_incomplete_or_unbound_observation_cannot_create_replay(tool, arguments, response):
    with pytest.raises(IncrementalError, match=r"budget|incomplete"):
        observed_replay(tool, arguments, response)


@pytest.mark.parametrize(
    ("observation", "rejection"),
    (
        ("new_read", None),
        ("old_read", None),
        ("past_end", None),
        ("bad_read", "read_verification"),
        ("truncated_read", "read_verification"),
        ("path_denied", "read_verification"),
        ("search", None),
        ("changed_search", "search_tool"),
        ("unexecuted_call", "unsupported_tool"),
        ("unknown_call", "unsupported_tool"),
        ("failed_tool", "failed_tool_call"),
        ("model_failure", "llm_error"),
        ("invalid_args", "invalid_arguments"),
        ("foreign_comment", "comment_attribution"),
        ("manifest_drift", "native_trace"),
        ("missing_counter", "native_counters"),
        ("counter_conflict", "evidence_counters"),
        ("partition_conflict", "group_partition"),
        ("no_main_request", "missing_main_request"),
        ("summary_drift", "evidence_action"),
    ),
)
def test_group_scope_uses_only_bound_and_reproducible_observations(
    review_revisions, observation, rejection
):
    root, base, _, head = review_revisions
    store = EvidenceStore()
    summary = evidence_summary(store)
    dependencies = NativeDependencies(ReviewRange(base, head))
    run = "00000000-0000-4000-8000-000000000001"
    manifest = {"run_id": run, "terminal_state": "complete"}
    dependencies.observe({"type": "session_start", "sessionId": run})
    tool_counts = Counter()
    path = "status.md"

    def observe(kind, **fields):
        dependencies.observe({"type": kind, "taskType": "main_task", "filePath": path, **fields})

    def tool_call(tool, args, result, *, ok=True):
        tool_counts[tool] += 1
        observe("tool_call", tool_name=tool, arguments=json.dumps(args), result=result, ok=ok)

    observe(
        "llm_request", taskType="plan_task" if observation == "no_main_request" else "main_task"
    )
    tool_call(TOOL_NAME, {"action": "summary"}, json.dumps(summary))
    match observation:
        case "new_read" | "old_read" | "bad_read" | "truncated_read" | "path_denied":
            args = {"file_path": path, "start_line": 1, "end_line": 1}
            status = "Changed" if observation == "bad_read" else "Active"
            prefix = ""
            if observation == "old_read":
                args["side"] = "old"
                prefix = f"SIDE: old\nREVISION: {base}\n"
                status = "Original"
            truncated = "true" if observation == "truncated_read" else "false"
            tool_call(
                "file_read",
                args,
                f"{prefix}File: status.md (Total lines: 2)\nIS_TRUNCATED: {truncated}\n"
                f"LINE_RANGE: 1-1\n1|{status} status\n",
            )
        case "past_end":
            tool_call(
                "file_read",
                {"file_path": path, "start_line": 999, "end_line": 999},
                'file "status.md" has only 2 lines, requested range 999-999',
                ok=False,
            )
        case "search" | "changed_search":
            status = "Ready" if observation == "changed_search" else "Active"
            tool_call(
                "code_search",
                {"search_text": "status"},
                f"File: status.md\nMatch lines: 1\n1|{status} status\n\n",
            )
        case "unexecuted_call":
            observe("llm_response", tool_calls=[{"name": "future_native_tool"}])
        case "unknown_call":
            tool_call("future_native_tool", {}, "Native returned an observation")
        case "failed_tool":
            tool_call("file_find", {"query_name": "readme"}, "Tool failed", ok=False)
        case "invalid_args":
            observe("llm_response", tool_calls=[{"name": 1}])
        case "model_failure":
            observe("llm_error")
        case "foreign_comment":
            tool_call("code_comment", {"comments": [{"path": "notes/release.md"}]}, "Accepted")
    dependencies.observe({"type": "session_end", "run_manifest": manifest})
    if observation == "manifest_drift":
        manifest = {**manifest, "terminal_state": "partial"}
    if observation == "missing_counter":
        tool_counts.clear()
    actions = {
        "attempted": dict.fromkeys(ACTION_RECEIPT_BUCKETS, 0) | {"summary": 1},
        "completed": dict.fromkeys(EVIDENCE_ACTIONS, 0) | {"summary": 1},
    }
    if observation == "counter_conflict":
        actions["attempted"]["summary"] = 2
    assessment = dependencies.scopes(
        root,
        {
            "manifest": manifest,
            "groups": [
                {"files": ["notes/release.md" if observation == "partition_conflict" else path]}
            ],
            "tool_calls": {"by_tool": dict(tool_counts), "total": tool_counts.total()},
        },
        {path},
        actions,
        path_admitted=lambda _: observation != "path_denied",
        argument_admitted=lambda _: True,
        store=store,
        file_summary={} if observation == "summary_drift" else summary,
    )
    assert assessment.groups is not None
    assert assessment.groups.payload() == {
        "total": 1,
        "qualified": 0 if rejection else 1,
        "reasons": {rejection: 1} if rejection is not None else {},
    }
    if rejection:
        assert not assessment.scopes
    else:
        (scope,) = assessment.scopes.values()
        assert scope.members == (path,)
        expected_paths = (dependency_path(path),) if observation in {"new_read", "past_end"} else ()
        assert scope.head_paths == expected_paths
        assert [replay.tool for replay in scope.replays] == (
            ["code_search"] if observation == "search" else []
        )


def _assess_observed_groups(root, review_range, groups, warnings=()):
    store = EvidenceStore()
    summary = evidence_summary(store)
    run = "00000000-0000-4000-8000-000000000001"
    manifest = {"run_id": run, "terminal_state": "complete"}
    deps = NativeDependencies(review_range)
    deps.observe({"type": "session_start", "sessionId": run})
    for path, records in groups.items():
        common = {"taskType": "main_task", "filePath": path}
        deps.observe({**common, "type": "llm_request"})
        deps.observe(
            {
                **common,
                "type": "tool_call",
                "tool_name": TOOL_NAME,
                "arguments": '{"action":"summary"}',
                "result": json.dumps(summary),
                "ok": True,
            }
        )
        for record in records:
            deps.observe({**common, **record})
    deps.observe({"type": "session_end", "run_manifest": manifest})
    return deps.scopes(
        root,
        {
            "manifest": manifest,
            "groups": [{"files": [path]} for path in groups],
            "tool_calls": {"by_tool": dict(deps.tools), "total": deps.tools.total()},
            "warnings": list(warnings),
        },
        set(groups),
        {
            "attempted": dict.fromkeys(ACTION_RECEIPT_BUCKETS, 0) | {"summary": len(groups)},
            "completed": dict.fromkeys(EVIDENCE_ACTIONS, 0) | {"summary": len(groups)},
        },
        path_admitted=lambda _: True,
        argument_admitted=lambda _: True,
        store=store,
        file_summary=summary,
    )


@pytest.mark.parametrize("outcome", ("confirmed", "failed", "interrupted", "repaired"))
def test_unproven_comment_submission_disqualifies_every_group(review_revisions, outcome):
    root, base, _, head = review_revisions
    records = [{"type": "llm_response", "tool_calls": [{"name": "code_comment"}]}]
    if outcome != "interrupted":
        records.append(
            {
                "type": "tool_call",
                "tool_name": "code_comment",
                "arguments": '{"comments":[{"path":"status.md"}]}',
                "result": "Accepted" if outcome != "failed" else "Native comment submission halted",
                "ok": outcome != "failed",
            }
        )
    groups = {"status.md": records, "notes/release.md": []}
    warnings = ({"type": "comment_args_repaired"},) if outcome == "repaired" else ()
    result = _assess_observed_groups(root, ReviewRange(base, head), groups, warnings)
    assert result.groups is not None
    if outcome == "confirmed":
        assert result.scopes.keys() == groups.keys()
        assert result.groups.qualified == 2
    else:
        assert not result.scopes
        assert result.groups.qualified == 0
        assert result.groups.reasons == (("comment_attribution", 2),)


def test_direct_read_leaves_missing_promisor_blob_unverified(tmp_path, monkeypatch):
    remote = tmp_path / "promisor"
    remote.mkdir()
    git(remote, "init", "-q")
    git(remote, "config", "uploadpack.allowFilter", "true")
    git(remote, "config", "uploadpack.allowAnySHA1InWant", "true")
    source = remote / "source.md"
    source.write_text("Original\n")
    git(remote, "add", ".")
    git(remote, "commit", "-qm", "base")
    base = git(remote, "rev-parse", "HEAD")
    source.write_text("Changed\n")
    git(remote, "commit", "-qam", "head")
    head = git(remote, "rev-parse", "HEAD")
    blob = git(remote, "rev-parse", f"{head}:source.md")
    partial = tmp_path / "partial"
    git(
        tmp_path,
        "clone",
        "-q",
        "--no-checkout",
        "--filter=blob:none",
        remote.as_uri(),
        str(partial),
    )
    missing = git(partial, "rev-list", "--all", "--objects", "--missing=print")
    assert f"?{blob}" in missing.splitlines()
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.delenv("GIT_NO_LAZY_FETCH", raising=False)
    result = _assess_observed_groups(
        partial,
        ReviewRange(base, head),
        {
            "source.md": [
                {
                    "type": "tool_call",
                    "tool_name": "file_read",
                    "arguments": '{"file_path":"source.md","start_line":1,"end_line":1}',
                    "result": "File: source.md (Total lines: 2)\nIS_TRUNCATED: false\nLINE_RANGE: 1-1\n1|Changed\n",
                    "ok": True,
                }
            ]
        },
    )
    assert not result.scopes
    assert result.groups is not None and result.groups.reasons == (("read_verification", 1),)
    assert git(partial, "rev-list", "--all", "--objects", "--missing=print") == missing
    assert GitRepositoryReader(partial).read_blob(head, "source.md") == b"Changed\n"
