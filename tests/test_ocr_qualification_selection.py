"""New native exclusion and tool-declaration proof must fail on inconsistent observations."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from ocr_toolkit.preflight import SUPPORTED_OCR_VERSIONS
from tests.test_ocr_compat import load_script
from tests.test_result_contract import manifest_result

_CHECKPOINT_PATCHES = set(SUPPORTED_OCR_VERSIONS)
_GROUPING_PATCHES = {"1.14.15", "1.14.16", "1.14.17", *_CHECKPOINT_PATCHES}
_TERA_PATCHES = {"1.14.14", *_GROUPING_PATCHES}


@pytest.fixture
def excluded_result():
    """Build one selected file and a separate non-dispatched exclusion."""
    value = manifest_result("complete", selected=["selected"], completed=["selected"])
    value["manifest"]["coverage"]["selected"][0]["path"] = "example.py"
    value["manifest"]["coverage"]["excluded"] = [
        {"item_id": "excluded", "path": "unknown.data", "exclude_reason": "unsupported_ext"}
    ]
    return value


@pytest.mark.parametrize(
    "defect",
    [
        None,
        "missing",
        "duplicate",
        "overlap",
        "path-overlap",
        "missing-selected-path",
        "wrong-path",
        "wrong-reason",
        "fingerprint",
        "terminal",
        "substituted-selection",
        "extra-selection",
        "reused-selection",
    ],
)
def test_exclusions_do_not_widen_or_repair_selected_coverage(excluded_result, defect):
    """Reject inconsistent exclusion identity and terminal partition independently."""
    module = load_script()
    value = deepcopy(excluded_result)
    coverage = value["manifest"]["coverage"]
    item = coverage["excluded"][0]
    if defect == "missing":
        coverage.pop("excluded")
    elif defect == "duplicate":
        coverage["excluded"].append(dict(item))
    elif defect == "overlap":
        item["item_id"] = "selected"
    elif defect == "path-overlap":
        coverage["selected"][0]["path"] = item["path"]
    elif defect == "missing-selected-path":
        coverage["selected"][0].pop("path")
    elif defect == "wrong-path":
        item["path"] = "other.data"
    elif defect == "wrong-reason":
        item["exclude_reason"] = "none"
    elif defect == "fingerprint":
        item["fingerprint"] = "unexpected-source-digest"
    elif defect == "terminal":
        coverage["completed"] = []
    elif defect == "substituted-selection":
        coverage["selected"][0]["path"] = "unrelated.py"
    elif defect == "extra-selection":
        coverage["selected"].append({"item_id": "extra", "path": "other.py"})
        coverage["completed"].append({"item_id": "extra"})
    elif defect == "reused-selection":
        coverage["reused"] = coverage["completed"]
        coverage["completed"] = []
    if defect is None:
        module.contracts.exclusions.validate_exclusions(
            value, {"unknown.data": "unsupported_ext"}, expected_selected=frozenset({"example.py"})
        )
    else:
        with pytest.raises(module.core.CompatibilityError):
            module.contracts.exclusions.validate_exclusions(
                value,
                {"unknown.data": "unsupported_ext"},
                expected_selected=frozenset({"example.py"}),
            )


@pytest.mark.parametrize(
    "history",
    [
        None,
        [],
        [{"role": "assistant", "tool_calls": [{"id": "declaration-3"}]}],
        [{"role": "tool", "tool_call_id": "declaration-3", "content": "done"}],
        [{"role": "system", "content": "only instructions"}],
    ],
)
def test_same_round_history_cannot_prove_fresh_round_capabilities(history):
    """Reject a continuation even when its tool declarations are unchanged."""
    module = load_script()
    conversation = module.contracts.declarations.DeclarationConversation()
    request = {
        "tools": [
            {"function": {"name": name}} for name in ("file_read", "code_comment", "task_done")
        ]
    }
    conversation(request)
    conversation.index = 4
    request["messages"] = history
    with pytest.raises(module.core.CompatibilityError, match="fresh message history"):
        conversation(request)


def test_fresh_round_keeps_capabilities_without_previous_tool_messages():
    """Admit the observed initial-style history at the controlled second round."""
    module = load_script()
    conversation = module.contracts.declarations.DeclarationConversation()
    request = {
        "tools": [
            {"function": {"name": name}} for name in ("file_read", "code_comment", "task_done")
        ]
    }
    conversation(request)
    conversation.index = 4
    request["messages"] = [
        {"role": "system", "content": "instructions"},
        {"role": "user", "content": "review again"},
    ]
    _call, identity = conversation(request)
    assert identity == "declaration-4"


def test_native_declarations_cross_a_fresh_round(tmp_path, qualified_native_ocr):
    """Prove refreshed history through real OCR rather than a request index alone."""
    binary, _version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    module = load_script()
    assert (
        module.contracts.declarations.declaration_probe(Path(binary), tmp_path)
        == module.contracts.declarations.EXPECTED
    )


@pytest.mark.parametrize("field", ["excluded_coverage_probe", "tool_declarations_probe"])
def test_live_promotion_requires_each_new_consumed_proof(field):
    """Missing new proof cannot inherit admission from a successful older epoch."""
    from tests.test_ocr_compat import current_contracts

    module = load_script()
    value = current_contracts(module, "1.13.9")
    value.pop(field)
    with pytest.raises(module.core.CompatibilityError, match=field):
        module.contracts._validate_contracts_for_version("1.13.9", value)


def test_native_exclusions_keep_selected_effective_paths_disjoint(tmp_path, qualified_native_ocr):
    """Cross the path/ID partition validator with an actual qualified native result."""
    binary, _version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    module = load_script()
    observed = module.contracts.exclusions.exclusion_probe(Path(binary), tmp_path)
    assert observed == module.contracts.exclusions.EXPECTED


def test_later_round_must_retain_the_same_tool_declarations():
    """A fresh message history does not justify losing previously consumed tools."""
    module = load_script()
    conversation = module.contracts.declarations.DeclarationConversation()
    request = {
        "tools": [
            {"function": {"name": name}} for name in ("file_read", "code_comment", "task_done")
        ]
    }
    conversation(request)
    conversation.index = 4
    request["tools"].append({"function": {"name": "unexpected"}})
    with pytest.raises(module.core.CompatibilityError, match="second review round"):
        conversation(request)


@pytest.mark.parametrize("option", ["--repo", "--resume"])
@pytest.mark.parametrize("attached", [False, True])
def test_native_conveniences_cannot_replace_toolkit_execution_ownership(option, attached):
    """Reject competing repository/session inputs in the shared provider path."""
    from ocr_toolkit import review_runner

    args = [option + "=operator-value"] if attached else [option, "operator-value"]
    with pytest.raises(review_runner.ReviewRunnerError, match="managed by ocr-ci review"):
        review_runner._reject_owned_review_options(args)


def test_registered_reader_cannot_execute_in_restricted_native_grace(
    tmp_path, qualified_native_ocr
):
    """Measure actual execution counts for a registered but unadvertised native read."""
    binary, _version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    module = load_script()
    environment = module.execution._isolated_probe_environment(tmp_path / "git-home")
    repository, base, head = module.execution._synthetic_repo(tmp_path, environment)
    rounds, verdict = module.probes.numeric._effective_max_tools_probe(
        Path(binary),
        repository,
        base,
        head,
        tmp_path,
        value=50,
        expected_diagnostic=None,
        grace_task_done=False,
    )
    assert rounds == 50
    assert verdict == {"completed": False, "limit_warning": True}


def test_mixed_preview_partition(tmp_path, qualified_native_ocr):
    binary, _version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    module = load_script()
    module.contracts.exclusions.mixed_preview(
        Path(binary), tmp_path, early_patch=module.core._version(_version) < (1, 14, 6)
    )


def test_header_only_range(tmp_path, qualified_native_ocr):
    """Keep legacy dispatch or prove a skipped range without any model traffic."""
    from ocr_toolkit.evidence.gitlink_projection import (
        make_gitlink_projection,
        plan_review_input,
        qualify_review_manifest,
        qualify_review_preview,
    )
    from ocr_toolkit.evidence.repository import GitRepositoryReader
    from ocr_toolkit.result_contract import parse_result_outcome

    binary, _ = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    module = load_script()
    run = module.execution._run
    env = module.execution._isolated_probe_environment(tmp_path / "home")
    root, _, base = module.execution._synthetic_repo(
        tmp_path, env, context_files={"mode.py": "keep = True\n"}
    )
    (root / "mode.py").chmod(0o755)
    (root / "example.py").rename(root / "renamed.py")
    (root / "empty.py").touch()
    run(["git", "add", "-A"], cwd=root, env=env)
    run(["git", "commit", "-m", "header changes"], cwd=root, env=env)
    head = run(["git", "rev-parse", "HEAD"], cwd=root, env=env).strip()
    args = [binary, "review", "--from", base, "--to", head, "--format", "json"]
    raw = run([*args, "--preview"], cwd=root, env=env)
    reader = GitRepositoryReader(root)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    selection = qualify_review_preview(projection, raw.encode())
    preview = json.loads(raw)
    paths = {"mode.py", "renamed.py", "empty.py"}
    assert {row["path"] for row in preview["files"]} == paths
    selected = preview["reviewable_count"]
    assert selected in (0, len(paths))
    with module.peer._stub_gateway() as url:
        env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic",
            OCR_LLM_MODEL="synthetic",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        result = json.loads(
            run([*args, "--audience", "agent", "--concurrency", "1"], cwd=root, env=env)
        )
    outcome = parse_result_outcome(result)
    qualify_review_manifest(projection, selection, result)
    assert outcome.selected_count == outcome.completed_count == selected
    assert bool(module.peer._StubHandler.request_stages) == bool(selected)
    if not selected:
        assert outcome.kind == "skipped"
        assert {
            r["path"]: r["exclude_reason"] for r in result["manifest"]["coverage"]["excluded"]
        } == dict.fromkeys(paths, "unchanged")


def test_native_search_checkpoint_keeps_the_review_open(tmp_path, qualified_native_ocr):
    """The third search adds guidance and a subsequent material search can still complete."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if version not in _CHECKPOINT_PATCHES:
        pytest.skip("This control compares the adjacent evidence checkpoint prompts")
    module = load_script()
    env = module.execution._isolated_probe_environment(tmp_path / "home")
    repo, base, head = module.execution._synthetic_repo(tmp_path, env)
    queries = ("value", "return", "def", "return 2")
    checkpoints = []

    def respond(request):
        messages = request["messages"]
        index = len(checkpoints)
        assert index <= len(queries)
        assert sum(message["role"] == "tool" for message in messages) == index
        checkpoints.append(
            [
                message["content"]
                for message in messages
                if message["role"] == "user" and "Evidence checkpoint." in message["content"]
            ]
        )
        if index == len(queries):
            assert "return 2" in messages[-1]["content"]
            return {"name": "task_done", "arguments": "{}"}, "review-done"
        arguments = json.dumps({"search_text": queries[index], "file_patterns": ["example.py"]})
        return {"name": "code_search", "arguments": arguments}, f"search-{index}"

    with module.peer._stub_gateway(tool_script=respond) as url:
        env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        result = json.loads(
            module.execution._run(
                [
                    binary,
                    "review",
                    "--from",
                    base,
                    "--to",
                    head,
                    "--format",
                    "json",
                    "--audience",
                    "agent",
                    "--effort",
                    "low",
                    "--concurrency",
                    "1",
                ],
                cwd=repo,
                env=env,
            )
        )
    assert [len(messages) for messages in checkpoints] == [0, 0, 0, 1, 1]
    assert checkpoints[3] == checkpoints[4]
    guidance = "could reverse your verdict" if version != "1.15.0" else "materially affect"
    assert guidance in checkpoints[3][0]
    assert result["status"] == "complete"
    assert result["tool_calls"]["by_tool"]["code_search"] == len(queries)
    assert not result["tool_calls"].get("failure_by_tool")


def test_native_grouping_accepts_the_controlled_partition(tmp_path, qualified_native_ocr):
    """Local fallback must not masquerade as an accepted model response."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if version not in _GROUPING_PATCHES:
        pytest.skip("This control compares the two adjacent grouping protocols")
    module = load_script()
    result = module.selection._semantic_grouping_probe(Path(binary), tmp_path)
    assert result["grouping_requests"] == 1 and result["files"] == 4
    local = module.selection._small_change_grouping_probe(Path(binary), tmp_path)
    assert local["grouping_requests"] == 0


def test_tera_selection_on_reviewed_patches(tmp_path, qualified_native_ocr):
    """Distinguish a real Tera page from its fixture without changing frozen evidence."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if version not in {
        "1.14.12",
        "1.14.13",
        *_TERA_PATCHES,
    }:
        pytest.skip("New selections need adjacent release review")
    observed = load_script().selection._language_rule_probe(Path(binary), tmp_path)
    assert {"views/page.html.tera", "test/fixtures/page.html.tera"} <= set(
        observed["fixture_paths"]
    )
    assert "src/core.clj" in observed["selected"]
    assert ("views/page.html.tera" in observed["selected"]) == (version in _TERA_PATCHES)
    assert "test/fixtures/page.html.tera" not in observed["selected"]


@pytest.mark.parametrize("failure", ["invalid", "rejected"])
def test_grouping_failure_preserves_native_coverage(
    tmp_path, monkeypatch, qualified_native_ocr, failure
):
    """The provider's suggested partition cannot replace terminal coverage proof."""
    from tests.test_local_reuse_session import _edit

    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if version not in _GROUPING_PATCHES:
        pytest.skip("This control compares the two adjacent grouping protocols")
    module = load_script()
    env = module.execution._isolated_probe_environment(tmp_path / "home")
    changed = {f"m{index}.py": "x = 2\n" for index in range(3)}
    root, base, _ = module.execution._synthetic_repo(
        tmp_path, env, context_files=dict.fromkeys(changed, "x = 1\n")
    )
    head = _edit(root, env, changed)
    handler = module.peer._StubHandler
    original = handler._grouping_files
    observed = []

    def damaged(cls, messages, *, tool):
        indices = original(messages, tool=tool)
        observed.append(indices)
        if failure == "rejected":
            raise module.core.CompatibilityError("synthetic grouping refusal")
        return [indices[0], indices[0]]

    monkeypatch.setattr(handler, "_grouping_files", classmethod(damaged))
    with module.peer._stub_gateway(grouping_mode="combined") as url:
        env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        result = json.loads(
            module.execution._run(
                [
                    binary,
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
                cwd=root,
                env=env,
            )
        )
    assert observed and all(len(indices) == 4 for indices in observed)
    expected = {*changed, "example.py"}
    module.contracts._validate_file_groups(result["groups"], expected)
    coverage = result["manifest"]["coverage"]
    assert result["status"] == "complete"
    assert {item["path"] for item in coverage["selected"]} == expected
    assert {item["path"] for item in coverage["completed"]} == expected
    assert not coverage["failed"] and not coverage["waived"]
