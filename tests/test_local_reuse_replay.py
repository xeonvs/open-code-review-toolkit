"""Verify local dependency observations against immutable Git and evidence."""

import json
from collections import Counter
from pathlib import Path

import pytest

from ocr_toolkit import local_reuse_dependencies, local_reuse_replay
from ocr_toolkit.evidence import CoverageRecord, CoverageState, EvidenceStore, RefRole, repository
from ocr_toolkit.evidence.actions import ACTION_RECEIPT_BUCKETS, EVIDENCE_ACTIONS
from ocr_toolkit.evidence.mcp import (
    COVERAGE_TOOL_NAME,
    SEARCH_TOOL_NAME,
    TOOL_NAME,
    call_named_tool,
    evidence_summary,
)
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.local_reuse_dependencies import NativeDependencies, dependency_path
from ocr_toolkit.local_reuse_replay import ReplayVerifier, observed_replay
from ocr_toolkit.local_reuse_state import ReuseError, ReuseSearchError, ToolReplay
from ocr_toolkit.result_contract import parse_result_outcome
from ocr_toolkit.review_range import ReviewRange
from tests.test_evidence_repository import git
from tests.test_ocr_compat import load_script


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


@pytest.mark.parametrize("old", [False, True])
@pytest.mark.parametrize("regex", [False, True])
def test_search_miss_replay_requires_the_observed_mode(review_revisions, old, regex):
    root, base, _reviewed, head = review_revisions
    arguments = {"search_text": "ABSENT", "use_perl_regexp": regex, "side": "old" if old else "new"}
    prefix = f"SIDE: old\nREVISION: {base}\n" if old else ""
    modes = [
        "literal. If you intended a regex search, set use_perl_regexp: true.",
        "regex (use_perl_regexp: true).",
    ]
    verifier = ReplayVerifier(
        GitRepositoryReader(root), ReviewRange(base, head), None, lambda _: True
    )
    for mode in modes:
        result = f"{prefix}No matches found\nSearch mode: {mode}"
        assert verifier.verifies(observed_replay("code_search", arguments, result)) is (
            mode == modes[regex]
        )


def _search_block(path, lines):
    return (
        f"File: {path}\nMatch lines: {len(lines)}\n"
        + "".join(f"{number}|{line}\n" for number, line in enumerate(lines, start=1))
        + "\n"
    )


def _search_note(files):
    return (
        f"Note: Showing the first 100 matches across {files} matching files. "
        "Some files are partially shown or omitted entirely. Narrow file_patterns to see the rest.\n"
    )


def test_capped_search_binds_visible_matches_and_omitted_file_count(tmp_path, monkeypatch):
    git(tmp_path, "init", "-q")
    first = tmp_path / "first.md"
    middle = tmp_path / "middle.md"
    last = tmp_path / "z-last.md"
    first.write_text("searchable line\n" * 99)
    middle.write_text("searchable middle\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    last.write_text("searchable initially omitted\n")
    git(tmp_path, "add", last.name)
    git(tmp_path, "commit", "-qm", "first cap")
    capped_head = git(tmp_path, "rev-parse", "HEAD")
    arguments = {"search_text": "searchable"}
    first_block = _search_block(first.name, ["searchable line"] * 99)
    full_prefix = first_block + _search_block(middle.name, ["searchable middle"])
    capped = observed_replay("code_search", arguments, _search_note(3) + full_prefix)
    uncapped = observed_replay("code_search", arguments, full_prefix)
    reader = GitRepositoryReader(tmp_path)

    def verifier(head):
        return ReplayVerifier(reader, ReviewRange(base, head), None, lambda _: True)

    assert verifier(capped_head).verifies(capped)
    assert not verifier(capped_head).verifies(uncapped)
    with monkeypatch.context() as global_limits:
        global_limits.setattr(repository, "MAX_GIT_GREP_BYTES", 60)
        limited = verifier(capped_head)
        assert not limited.verifies(capped)
        assert limited.failure_reason(capped) == "search_capped"

    old_arguments = {**arguments, "side": "old"}
    assert verifier(capped_head).verifies(
        observed_replay("code_search", old_arguments, f"SIDE: old\nREVISION: {base}\n{full_prefix}")
    )

    last.write_text("searchable changed but omitted\n" * 2)
    git(tmp_path, "commit", "-qam", "edit invisible matches")
    assert verifier(git(tmp_path, "rev-parse", "HEAD")).verifies(capped)

    last.write_text("no hits remain\n")
    git(tmp_path, "commit", "-qam", "remove the cap")
    current = verifier(git(tmp_path, "rev-parse", "HEAD"))
    assert not current.verifies(capped)
    assert current.failure_reason(capped) == "search_capped"
    assert current.verifies(uncapped)

    (tmp_path / "z-extra.md").write_text("searchable extra\n")
    last.write_text("searchable last\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "add another matching file")
    count_change = verifier(git(tmp_path, "rev-parse", "HEAD"))
    assert not count_change.verifies(capped)
    assert count_change.verifies(
        observed_replay("code_search", arguments, _search_note(4) + full_prefix)
    )


def test_capped_search_rejects_unrepresentable_rows_even_after_the_prefix(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "first.md").write_text("searchable line\n" * 100)
    (tmp_path / "z:7:ambiguous.md").write_text("searchable ambiguous line\n")
    git(tmp_path, "add", "first.md")
    git(tmp_path, "commit", "-qm", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "ambiguous matching path")
    head = git(tmp_path, "rev-parse", "HEAD")
    verifier = ReplayVerifier(
        GitRepositoryReader(tmp_path), ReviewRange(base, head), None, lambda _: True
    )
    witnessed = _search_note(2) + _search_block("first.md", ["searchable line"] * 100)
    assert not verifier.verifies(
        observed_replay("code_search", {"search_text": "searchable"}, witnessed)
    )


def test_search_unsupported_regex_and_pathspec_keep_a_private_reason(review_revisions):
    root, base, _, head = review_revisions
    verifier = ReplayVerifier(
        GitRepositoryReader(root), ReviewRange(base, head), None, lambda _: True
    )
    invalid = observed_replay(
        "code_search", {"search_text": "(", "use_perl_regexp": True}, "No matches found"
    )
    assert not verifier.verifies(invalid)
    assert verifier.failure_reason(invalid) == "search_regex"
    with pytest.raises(ReuseSearchError) as error:
        observed_replay(
            "code_search",
            {"search_text": "example", "file_patterns": [":(attr:worktree)*"]},
            "No matches found",
        )
    assert error.value.reason == "search_pathspec"


def test_search_pcre_match_limit_fails_closed(tmp_path):
    git(tmp_path, "init", "-q")
    source = tmp_path / "sample.md"
    source.write_text("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa!\n")
    git(tmp_path, "add", source.name)
    git(tmp_path, "commit", "-qm", "base")
    base = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "commit", "--allow-empty", "-qm", "head")
    head = git(tmp_path, "rev-parse", "HEAD")
    reader = GitRepositoryReader(tmp_path)
    query = r"(*LIMIT_MATCH=1)(*NO_JIT)^(a+)+$"
    failed = reader._run(["grep", "-P", "-e", query, head, "--", source.name])
    if "not compiled with USE_LIBPCRE" in failed.stderr:
        pytest.skip("installed Git does not provide PCRE search")
    assert failed.returncode == 128 and "match limit" in failed.stderr.casefold()

    verifier = ReplayVerifier(reader, ReviewRange(base, head), None, lambda _: True)
    observed = observed_replay(
        "code_search",
        {"search_text": query, "use_perl_regexp": True, "file_patterns": [source.name]},
        "No matches found",
    )
    assert not verifier.verifies(observed)
    assert verifier.failure_reason(observed) == "search_regex"


def test_native_search_boundaries_match_saved_replay(tmp_path, qualified_native_ocr):
    binary, version = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
    compat = load_script()
    native_version = compat.core._version(version)
    if native_version < (1, 14, 6):
        pytest.skip("search replay uses the OCR 1.14.6 boundary")
    from ocr_qualification.comparison import ComparisonConversation, ToolCase

    git_env = compat.execution._isolated_probe_environment(tmp_path / "git-home")
    review_env = compat.execution._isolated_probe_environment(tmp_path / "review-home")
    lines = ["release-note7: Résumé\r"] + ["release-note7"] * 98
    contents = {
        "docs/a.md": "".join(f"{line}\n" for line in lines),
        "docs/b.md": "release-note8\n",
        "docs/c.md": "release-note9\n",
        "docs/excluded/manual.md": "release-note10\n",
    }
    if native_version >= (1, 14, 11):
        contents["docs/window.md"] = "界" * 100 + "needle" + "界" * 100 + "\n"
    root, base, before_binary = compat.execution._synthetic_repo(
        tmp_path, git_env, context_files=contents
    )
    (root / "docs/opaque.bin").write_bytes(b"\0binary-only release-note13\n")
    compat.execution._run(["git", "add", "docs/opaque.bin"], cwd=root, env=git_env)
    compat.execution._run(["git", "commit", "-qm", "add binary search hit"], cwd=root, env=git_env)
    head = compat.execution._run(["git", "rev-parse", "HEAD"], cwd=root, env=git_env).strip()
    reader = GitRepositoryReader(root)
    binary_hit = reader._run(["grep", "-F", "-e", "binary-only", head, "--", "docs/opaque.bin"])
    assert binary_hit.returncode == 0
    assert binary_hit.stdout == f"Binary file {head}:docs/opaque.bin matches\n"
    (root / "docs/a.md").write_text("worktree only release-note11\n", encoding="utf-8")
    (root / "docs/untracked.md").write_text("untracked release-note12\n", encoding="utf-8")
    a_block = _search_block("docs/a.md", lines)
    b_block = _search_block("docs/b.md", ["release-note8"])
    literal = {"search_text": "release-note"}
    literal_miss = regex_miss = "No matches found"
    if native_version >= (1, 14, 8):
        literal_miss += (
            "\nSearch mode: literal. If you intended a regex search, set use_perl_regexp: true."
        )
        regex_miss += "\nSearch mode: regex (use_perl_regexp: true)."
    cases = (
        ({**literal, "file_patterns": ["docs/a.md"]}, a_block),
        ({**literal, "file_patterns": ["docs/a.md", "docs/b.md"]}, a_block + b_block),
        ({**literal, "file_patterns": ["docs/b.md", "docs/opaque.bin"]}, b_block),
        ({"search_text": "binary-only"}, literal_miss),
        ({"search_text": "binary-only", "file_patterns": ["docs/b.md"]}, literal_miss),
        ({"search_text": "binary-o[n]ly", "use_perl_regexp": True}, regex_miss),
        (
            {
                "search_text": r"(?<=release-)note[0-9]+",
                "use_perl_regexp": True,
                "file_patterns": ["docs/", ":(exclude)docs/excluded/"],
            },
            _search_note(3) + a_block + b_block,
        ),
        (
            {
                "search_text": r"(?<=return )1$",
                "use_perl_regexp": True,
                "file_patterns": [":(exclude)docs/"],
                "side": "old",
            },
            f"SIDE: old\nREVISION: {base}\nFile: example.py\nMatch lines: 1\n2|    return 1\n\n",
        ),
    )
    if native_version >= (1, 14, 11):
        hint = (
            "Matching lines over 512 bytes show only a window around the first match. "
            "To see another part of a long line, search for text there."
        )
        for regex in (False, True):
            args = {
                "search_text": "needle",
                "use_perl_regexp": regex,
                "file_patterns": ["docs/window.md"],
            }
            cases += ((args, ""),)
    conversation = ComparisonConversation(
        [ToolCase("code_search", arguments, ()) for arguments, _ in cases]
    )
    witnessed = {}

    def script(request):
        response = conversation(request)
        for message in request["messages"]:
            if message.get("role") == "tool":
                witnessed[message["tool_call_id"]] = message["content"]
        return response

    with compat.peer._stub_gateway(tool_script=script) as url:
        review_env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        output = compat.execution._run(
            [
                str(Path(binary).resolve()),
                "review",
                "--from",
                base,
                "--to",
                head,
                "--effort",
                "low",
                "--concurrency",
                "1",
                "--no-filter",
                "--format",
                "json",
                "--audience",
                "agent",
            ],
            cwd=root,
            env=review_env,
        )

    assert conversation.complete
    result = parse_result_outcome(json.loads(output))
    assert result.kind == "clean" and result.completed_count == 1
    assert (root / "docs/a.md").read_text(encoding="utf-8") == "worktree only release-note11\n"
    assert (root / "docs/untracked.md").read_text(encoding="utf-8") == "untracked release-note12\n"
    prior = ReplayVerifier(reader, ReviewRange(base, before_binary), None, lambda _: True)
    verifier = ReplayVerifier(reader, ReviewRange(base, head), None, lambda _: True)
    for index, (arguments, expected) in enumerate(cases):
        actual = witnessed[f"comparison-{index}"]
        if arguments.get("file_patterns") == ["docs/window.md"]:
            assert "needle" in actual and hint in actual
            assert contents["docs/window.md"].strip() not in actual
            observed = observed_replay("code_search", arguments, actual)
            assert not verifier.verifies(observed)
            continue
        assert actual == expected
        observed = observed_replay("code_search", arguments, actual)
        assert prior.verifies(observed)
        assert verifier.verifies(observed)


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
    monkeypatch.setattr(local_reuse_replay, "_MAX_RESULT_BYTES", len(rendered.encode()))
    assert verifier._execute("file_read_diff", one_path) == rendered
    with pytest.raises(ReuseError, match="native diff exceeds the replay result budget"):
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
    with pytest.raises(ReuseError, match="Git submodules"):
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
        ("code_search", '{"search_text":"[a-z]","use_perl_regexp":"true"}'),
        ("code_search", '{"search_text":"text","case_sensitive":"true"}'),
        ("code_search", '{"search_text":"text","file_patterns":["../outside"]}'),
        ("code_search", '{"search_text":"text","file_patterns":[":(exclude)../outside"]}'),
        ("code_search", '{"search_text":"text","file_patterns":[":(exclude)/absolute"]}'),
        ("code_search", '{"search_text":"text","file_patterns":[":(attr:worktree)*"]}'),
        ("code_search", '{"search_text":"text","file_patterns":[":(exclude,attr:worktree)*"]}'),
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
    with pytest.raises(ReuseError, match="incomplete"):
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
    with pytest.raises(ReuseError, match=r"budget|incomplete"):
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
        ("filter_keep_all", None),
        ("filter_wrong_task", "unsupported_tool"),
        ("filter_wrong_arguments", "invalid_arguments"),
        ("filter_remove", "unsupported_tool"),
        ("filter_dispatched", "unsupported_tool"),
        ("failed_tool", "failed_tool_call"),
        ("model_failure", "llm_error"),
        ("invalid_args", "invalid_arguments"),
        ("foreign_comment", "comment_attribution"),
        ("manifest_drift", "native_trace_corrupt"),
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
        case "filter_keep_all" | "filter_wrong_task" | "filter_wrong_arguments" | "filter_remove":
            calls = [
                {
                    "id": "filter-approve",
                    "name": "approve_all_comments",
                    "arguments": "[]" if observation == "filter_wrong_arguments" else "{}",
                }
            ]
            if observation == "filter_remove":
                calls.append(
                    {
                        "id": "filter-remove",
                        "name": "report_incorrect_comments",
                        "arguments": '{"analysis":"Synthetic contradiction","comment_ids":["c-0"]}',
                    }
                )
            observe(
                "llm_response",
                taskType="main_task"
                if observation == "filter_wrong_task"
                else "review_filter_task",
                tool_calls=calls,
            )
        case "filter_dispatched":
            tool_call("approve_all_comments", {}, "Unexpected executable tool observation")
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


def _assess_observed_groups(
    root,
    review_range,
    groups,
    warnings=(),
    *,
    completed=None,
    summary_count=None,
    diagram_owner=None,
):
    store = EvidenceStore()
    summary = evidence_summary(store)
    run = "00000000-0000-4000-8000-000000000001"
    manifest = {"run_id": run, "terminal_state": "complete" if completed is None else "partial"}
    deps = NativeDependencies(review_range, diagram=diagram_owner is not None)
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
    members = [key.split(",") for key in groups]
    selected = {path for group in members for path in group}
    for path in selected - (selected if completed is None else completed):
        deps.observe({"type": "review_item_failed", "filePath": path, "fingerprint": "a" * 64})
    deps.observe({"type": "session_end", "run_manifest": manifest})
    if summary_count is None:
        summary_count = len(groups)
    return deps.scopes(
        root,
        {
            "manifest": manifest,
            "groups": [{"files": group} for group in members],
            "tool_calls": {"by_tool": dict(deps.tools), "total": deps.tools.total()},
            "warnings": list(warnings),
        },
        selected,
        {
            "attempted": dict.fromkeys(ACTION_RECEIPT_BUCKETS, 0) | {"summary": summary_count},
            "completed": dict.fromkeys(EVIDENCE_ACTIONS, 0) | {"summary": summary_count},
        },
        path_admitted=lambda _: True,
        argument_admitted=lambda _: True,
        store=store,
        file_summary=summary,
        completed=completed,
        diagram_owner=diagram_owner,
        retain_diagram_reads=True,
    )


@pytest.mark.parametrize("caller,ok", [("first", True), ("second", True), ("first", False)])
def test_diagram_submission_alone_is_not_a_dependency(review_revisions, caller, ok):
    root, base, _, head = review_revisions
    first, second = "notes/release.md", "status.md"
    call = dict(type="tool_call", tool_name=local_reuse_dependencies.DIAGRAM_TOOL_NAME, ok=ok)
    result = _assess_observed_groups(
        root,
        ReviewRange(base, head),
        {first: [call] if caller == "first" else [], second: [call] if caller == "second" else []},
        diagram_owner=first,
    )
    if caller == "second":
        assert not result.scopes
    else:
        assert set(result.scopes) == ({first, second} if ok else {second})


@pytest.mark.parametrize("line", ["Active", "Forged"])
def test_diagram_reads_never_qualify_the_owner(review_revisions, line):
    root, base, _, head = review_revisions
    read = dict(
        type="tool_call",
        tool_name="file_read",
        ok=True,
        arguments=json.dumps(dict(file_path="status.md", start_line=1, end_line=1)),
        result=f"File: status.md (Total lines: 2)\nIS_TRUNCATED: false\nLINE_RANGE: 1-1\n1|{line} status\n",
    )
    owner = "notes/release.md"
    result = _assess_observed_groups(
        root, ReviewRange(base, head), {owner: [read], "status.md": []}, diagram_owner=owner
    )
    assert set(result.scopes) == {"status.md"}
    assert result.diagram_reads == ({"status.md"} if line == "Active" else set())


@pytest.mark.parametrize("kind", ["replay", "summary"])
def test_saturated_group_leaves_proof_capacity_for_independent_group(
    review_revisions, monkeypatch, kind
):
    """Continue reconciling rejected groups' calls without retaining unused proof."""

    root, base, _, head = review_revisions
    monkeypatch.setattr(local_reuse_dependencies, "_MAX_RETAINED_OBSERVATIONS", 2)
    if kind == "replay":
        monkeypatch.setattr(local_reuse_dependencies, "MAX_GROUP_REPLAYS", 1)
        tool, reason, summary_count = "file_find", "search_tool", 2
        arguments = ({"query_name": f"missing{index}"} for index in range(3))
        outputs = ["// The file was not found"] * 3
    else:
        tool, reason, summary_count = TOOL_NAME, "evidence_action", 5
        arguments = [{"action": "summary"}] * 3
        outputs = [json.dumps({"state": index}) for index in range(3)]
    calls = [
        {
            "type": "tool_call",
            "tool_name": tool,
            "arguments": json.dumps(args, separators=(",", ":")),
            "result": output,
            "ok": True,
        }
        for args, output in zip(arguments, outputs, strict=True)
    ]
    result = _assess_observed_groups(
        root,
        ReviewRange(base, head),
        {"status.md": calls, "notes/release.md": []},
        summary_count=summary_count,
    )
    assert set(result.scopes) == {"notes/release.md"}
    assert result.groups is not None
    assert result.groups.qualified == 1
    assert result.groups.reasons == ((reason, 1),)


@pytest.mark.parametrize("with_completed_group", (False, True))
def test_partial_dependencies_require_every_group_member_completed(
    review_revisions, with_completed_group
):
    root, base, _, head = review_revisions
    result = _assess_observed_groups(
        root,
        ReviewRange(base, head),
        {"notes/release.md,status.md": [], "sample.py": []},
        completed={"notes/release.md", "sample.py"}
        if with_completed_group
        else {"notes/release.md"},
    )
    assert set(result.scopes) == ({"sample.py"} if with_completed_group else set())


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
