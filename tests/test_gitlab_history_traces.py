"""Measure protected GitLab producer groups while the qualified native trace exists."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, gitlab_history, local_reuse_session, provider_config, review_runner
from ocr_toolkit.context.dlp import ForbiddenMatcher, ForbiddenValue
from ocr_toolkit.context.mcp import GET_TOOL, LIST_TOOL
from ocr_toolkit.evidence.actions import read_execution_receipt
from ocr_toolkit.evidence.gitlink_projection import manifest_item_id
from ocr_toolkit.evidence.mcp import TOOL_NAME, evidence_summary
from ocr_toolkit.evidence.review_context import CONTEXT_KIND
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.local_reuse_dependencies import NativeDependencies, dependency_path
from ocr_toolkit.ocr_result import load_ocr_result
from ocr_toolkit.review_coverage import parse_review_coverage
from ocr_toolkit.review_range import ReviewRange
from tests.test_gitlab_discussions import note
from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab
from tests.test_local_reuse_session import _edit
from tests.test_ocr_compat import load_script

_MR = "/api/v4/projects/7/merge_requests/9"
_PATHS = tuple(f"src/module_{index:02}.py" for index in range(17))
_EXCLUDED = "docs/guide.md"
_RULES = "rules.json"
_BEFORE = "".join(f"def value_{index}():\n    return 1 + {index}\n" for index in range(20))
_AFTER = _BEFORE.replace("return 1 +", "return 2 +")
_FINDING = {
    "path": _PATHS[7],
    "content": "Check the updated value.",
    "existing_code": "    return 2 + 0",
    "category": "maintainability",
    "severity": "low",
}
_SEARCH_TOOLS = {"file_find", "code_search"}
_F_SHARP = "src/totals.fs"
_PYTHON = "src/reconcile.py"
_C_SHARP = "src/ReportValues.cs"
_SHELL = "src/check-results.sh"


def _prompt_blocks(messages, tag):
    return [
        block
        for message in messages
        for block in re.findall(rf"<{tag}>(.*?)</{tag}>", message.get("content") or "", re.S)
    ]


def _main_group(messages):
    (block,) = _prompt_blocks(messages, "review_files")
    return tuple(sorted(re.findall(r'<file path="([^"\r\n]+)">', block)))


def _protected_context_policy():
    examples = Path(__file__).parents[1] / "examples/gitlab/context"
    policy = json.loads((examples / "policy-discussions.json").read_bytes())
    policy["ci_outcomes"] = json.loads((examples / "policy-ci-outcomes.json").read_bytes())[
        "ci_outcomes"
    ]
    return {".opencodereview/review-context-policy.json": json.dumps(policy)}


def _protected_repository(tmp_path, environment, execution, *, rule_exclusion):
    context = _protected_context_policy()
    changes = dict.fromkeys(_PATHS[1:], _AFTER)
    if rule_exclusion:
        context.update(
            {
                _EXCLUDED: "# Example Guide\n\nThe original content.\n",
                _RULES: json.dumps({"include": ["*.md"], "exclude": [_EXCLUDED]}),
            }
        )
        changes[_EXCLUDED] = "# Example Guide\n\nThe updated content.\n"
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=_PATHS[0],
        baseline=_BEFORE,
        changed=_AFTER,
        context_files={
            **dict.fromkeys(_PATHS[1:], _BEFORE),
            **context,
        },
    )
    return root, base, _edit(root, environment, changes)


def _gitlab_endpoints(monkeypatch, head, pipeline):
    original_get = _GitLabHandler.do_GET
    now = datetime.now(timezone.utc).isoformat()
    notes = [
        {**note(1, "The updated values should be reviewed."), "created_at": now, "updated_at": now}
    ]
    read_paths = []

    def get(peer):
        path = urlsplit(peer.path).path
        read_paths.append(path)
        assert peer.headers["PRIVATE-TOKEN"] == "synthetic-gitlab-token"
        if path == "/api/v4/user":
            value = {"id": 99, "username": "OCR_Bot"}
        elif path == f"{_MR}/discussions":
            value = [{"id": f"{1:040x}", "individual_note": True, "notes": notes}]
        elif path == "/api/v4/projects/7/pipelines":
            value = [{"id": pipeline, "sha": head}]
        elif path == f"/api/v4/projects/7/pipelines/{pipeline}/jobs":
            value = [
                {
                    "id": job_id,
                    "name": check,
                    "status": "success",
                    "allow_failure": False,
                    "finished_at": now,
                    "pipeline": {"id": pipeline, "sha": head},
                }
                for job_id, check in ((110, "functional-tests"), (111, "package"))
            ]
        else:
            return original_get(peer)
        body = json.dumps(value).encode()
        peer.send_response(200)
        peer.send_header("Content-Type", "application/json")
        peer.send_header("Content-Length", str(len(body)))
        peer.end_headers()
        peer.wfile.write(body)

    monkeypatch.setattr(_GitLabHandler, "do_GET", get)
    return read_paths


@dataclass
class _PeerReview:
    """Return scripted calls and independently count the groups on the model wire."""

    mode: str
    grouping: str
    intent_id: str | None = None
    case_evidence_id: str | None = None
    dispatch: Counter[tuple[str, ...]] = field(default_factory=Counter)

    def reply(self, request):
        messages = request["messages"]
        steps = sum(len(message.get("tool_calls") or ()) for message in messages)
        members = _main_group(messages)
        assert members and set(members) <= set(_PATHS)
        if steps == 0:
            self.dispatch[members] += 1
        first = members[0]
        summary = (TOOL_NAME, {"action": "summary"})
        calls = [summary]
        if self.grouping == "singletons":
            controls = {
                _PATHS[1]: [("file_read", {"file_path": _PATHS[-1], "side": "old"})],
                _PATHS[2]: [("file_read", {"file_path": _PATHS[-1]})],
                _PATHS[3]: [("file_find", {"query_name": _PATHS[-1]})],
                _PATHS[4]: [(TOOL_NAME, {"action": "list", "kind": "repository.file"})],
                _PATHS[8]: [(TOOL_NAME, {"action": "get", "id": self.case_evidence_id})],
            }
            if self.mode == "enriched":
                assert self.intent_id is not None
                controls[_PATHS[5]] = [(TOOL_NAME, {"action": "get", "id": self.intent_id})]
                controls[_PATHS[6]] = [(LIST_TOOL, {})]
                if first == _PATHS[6]:
                    calls = []  # Independent missing summary and unsupported context reasons.
            calls.extend(controls.get(first, ()))
        if _FINDING["path"] in members:
            calls.append(("code_comment", {"comments": [_FINDING]}))
        name, args = ([*calls, ("task_done", {})])[steps]
        return {"name": name, "arguments": json.dumps(args)}, f"synthetic-{steps}"


@dataclass
class _TraceInventory(NativeDependencies):
    """Count trace traffic by group with the real dependency observer attached."""

    calls: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    detail_calls: dict[str, set[tuple[str, str | None]]] = field(
        default_factory=lambda: defaultdict(set)
    )
    context_sources: set[str] = field(default_factory=set)

    def observe(self, record):
        super().observe(record)
        if record["type"] == "tool_call" and record["ok"]:
            tool = record["tool_name"]
            key = record["filePath"]
            self.calls[key][tool] += 1
            if tool == LIST_TOOL:
                self.context_sources.update(
                    item["source"] for item in json.loads(record["result"])["records"]
                )
            elif tool == TOOL_NAME:
                args = json.loads(record["arguments"])
                if args["action"] != "summary":
                    self.detail_calls[key].add((args["action"], args.get("id")))


def _measure(native, result, store, actions, selected, excluded, secrets, intent_id):
    coverage = result["manifest"]["coverage"]
    done = local_reuse_session._manifest_paths(coverage, "completed")
    assert done == local_reuse_session._manifest_paths(coverage, "selected")
    assert set(done) == selected
    assert coverage["excluded"] == [
        {
            "item_id": manifest_item_id(exclusion.entry),
            "path": exclusion.entry.path,
            "exclude_reason": exclusion.reason,
        }
        for exclusion in excluded
    ]
    assert not any(coverage[key] for key in ("waived", "failed", "reused"))
    assert native.verifies_terminal_items(done, {})
    matcher = ForbiddenMatcher.compile(
        tuple(ForbiddenValue(value, "operator_secret") for value in secrets)
    )
    checked = native.scopes(
        Path.cwd(),
        result,
        selected,
        actions,
        path_admitted=lambda value: local_reuse_session._path_admitted(value, matcher),
        argument_admitted=lambda value: local_reuse_session._replay_text_admitted(value, matcher),
        store=store,
        file_summary=evidence_summary(store),
    )
    groups = {tuple(sorted(group["files"])) for group in result["groups"]}
    scopes = {scope.members: scope for scope in checked.scopes.values()}
    findings = {comment["path"] for comment in result["comments"]}
    counts = dict.fromkeys(
        (
            "singletons",
            "shared",
            "verified",
            "rejected",
            "intent_only",
            "other_evidence",
            "verified_other_evidence",
            "context",
            "file_reads",
            "verified_file_reads",
            "verified_head_reads",
            "search",
            "verified_search",
            "replays",
            "findings",
            "current_producer_rule",
            "with_intent_binding",
            "with_whole_groups",
            "with_verified_head_reads",
        ),
        0,
    )
    blocked = Counter[str]()
    for members in groups:
        key = ",".join(members)
        traffic = native.calls.get(key, Counter())
        detail_calls = native.detail_calls.get(key, ())
        other_evidence = any(
            intent_id is None or call != ("get", intent_id) for call in detail_calls
        )
        found = not findings.isdisjoint(members)
        counts["findings"] += found
        counts["file_reads"] += bool(traffic["file_read"])
        counts["search"] += bool(traffic.keys() & _SEARCH_TOOLS)
        counts["context"] += bool(traffic.keys() & {LIST_TOOL, GET_TOOL})
        counts["other_evidence"] += other_evidence
        singleton = len(members) == 1
        counts["singletons" if singleton else "shared"] += 1
        if (scope := scopes.get(members)) is None:
            counts["rejected"] += 1
            continue
        counts["verified"] += 1
        counts["verified_file_reads"] += bool(native.groups[key].reads)
        counts["verified_head_reads"] += bool(scope.head_paths)
        counts["verified_search"] += any(replay.tool in _SEARCH_TOOLS for replay in scope.replays)
        counts["replays"] += bool(scope.replays)
        intent = tuple(
            replay
            for replay in scope.replays
            if replay.tool == TOOL_NAME
            and json.loads(replay.arguments) == {"action": "get", "id": intent_id}
        )
        counts["intent_only"] += (
            bool(intent)
            and intent == scope.replays
            and not other_evidence
            and not traffic["file_read"]
        )
        counts["verified_other_evidence"] += any(
            replay.tool == TOOL_NAME and replay not in intent for replay in scope.replays
        )
        empty_replay = not scope.replays
        no_head_reads = not scope.head_paths
        blocked.update(
            reason
            for reason, active in (
                ("shared", not singleton),
                ("head_read", not no_head_reads),
                ("replay", not empty_replay),
                ("finding", found),
            )
            if active
        )
        counts["current_producer_rule"] += (
            not found and singleton and empty_replay and no_head_reads
        )
        counts["with_intent_binding"] += (
            not found and singleton and scope.replays == intent and no_head_reads
        )
        counts["with_whole_groups"] += not found and empty_replay and no_head_reads
        counts["with_verified_head_reads"] += not found and singleton and empty_replay
    assert checked.groups is not None
    assert checked.groups.total == len(groups)
    assert checked.groups.qualified == len(scopes)
    assert native.trace_observation is not None
    return (
        groups,
        scopes,
        {
            **counts,
            "trace_rejections": dict(checked.groups.reasons),
            "verified_group_rejections": dict(blocked),
            "trace_records": native.trace_observation.records_observed,
            "trace_bytes": native.trace_observation.source_bytes_read,
        },
    )


@pytest.mark.parametrize(
    ("mode", "grouping"),
    [("off", "singletons"), ("enriched", "singletons"), ("enriched", "combined")],
)
def test_full_protected_gitlab_producer_groups(
    tmp_path, monkeypatch, qualified_native_ocr, capsys, mode, grouping
):
    """Observe candidate shapes before cleanup without altering the selected review."""
    compat, _, root, base, head = _prepare_producer(tmp_path, monkeypatch, qualified_native_ocr)
    _assert_producer(tmp_path, monkeypatch, capsys, compat, root, base, head, mode, grouping)


@pytest.mark.parametrize("mode", ["off", "metadata", "enriched"])
def test_stable_gitlab_rule_exclusion_preserves_selected_proof(
    tmp_path, monkeypatch, qualified_native_ocr, capsys, mode
):
    """Compare two protected jobs after editing one selected file on the same diff base."""
    compat, environment, root, base, head = _prepare_producer(
        tmp_path, monkeypatch, qualified_native_ocr, rule_exclusion=True
    )
    outputs = []
    for job in (11, 12):
        if job == 12:
            head = _edit(root, environment, {_PATHS[-1]: _AFTER + "\n# Follow-up.\n"})
        run = tmp_path / f"job-{job}"
        run.mkdir(mode=0o700)
        with monkeypatch.context() as invocation:
            outputs.append(
                _assert_producer(
                    run,
                    invocation,
                    capsys,
                    compat,
                    root,
                    base,
                    head,
                    mode,
                    "singletons",
                    rule_exclusion=True,
                    job=job,
                )
            )
    first, second = (output["manifest"]["coverage"] for output in outputs)
    assert first["excluded"] == second["excluded"]
    first_completed = local_reuse_session._manifest_paths(first, "completed")
    second_completed = local_reuse_session._manifest_paths(second, "completed")
    assert {
        path for path in first_completed if first_completed[path] != second_completed[path]
    } == {_PATHS[-1]}


def _prepare_producer(tmp_path, monkeypatch, qualified_native_ocr, *, rule_exclusion=False):
    compat, environment = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, base, head = _protected_repository(
        tmp_path, environment, compat.execution, rule_exclusion=rule_exclusion
    )
    monkeypatch.chdir(root)
    return compat, environment, root, base, head


def _prepare_native(tmp_path, monkeypatch, qualified_native_ocr):
    binary, _ = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
    compat = load_script()
    environment = compat.execution._isolated_probe_environment(tmp_path / "home")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ocr").symlink_to(binary)
    environment["PATH"] = os.pathsep.join((str(bin_dir), environment["PATH"]))
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_", "GITLAB_", "CI_")) or name.lower().endswith("_proxy"):
            monkeypatch.delenv(name)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(tempfile, "tempdir", environment["TMPDIR"])
    return compat, environment


def _assert_producer(
    tmp_path,
    monkeypatch,
    capsys,
    compat,
    root,
    base,
    head,
    mode,
    grouping,
    *,
    rule_exclusion=False,
    job=11,
):
    runner = review_runner._run_background_qualified_review
    peer = _PeerReview(mode, grouping)
    measurements = []

    def inspect(result_path, stderr, args, **kwargs):
        identity = kwargs["identity"]
        assert identity.context_mode == mode and identity.target_protection == "protected"
        assert identity.has_protected_policy
        assert "--exclude" not in args
        artifacts = kwargs["artifacts"]
        if rule_exclusion:
            assert args[args.index("--rule") + 1] == str(artifacts.policy_rules)
        store = EvidenceStore.read(artifacts.store)
        state = kwargs.get("state")
        assert state is not None and state.history is not None
        assert (state.history.groups is not None) == (mode == "enriched")
        intent_ids = [record.id for record in store.records if record.kind == CONTEXT_KIND]
        assert len(intent_ids) == (mode != "off")
        peer.intent_id = next(iter(intent_ids), None)
        peer.case_evidence_id = next(
            record.id for record in store.records if record.kind == "repository.file"
        )
        exit_code, qualification = runner(result_path, stderr, args, **kwargs)
        assert exit_code == 0
        selected = {entry.path for entry in qualification.selected_diff}
        assert selected == set(_PATHS)
        assert {item.entry.path: item.reason for item in qualification.excluded_diff} == (
            {_EXCLUDED: "user_exclude"} if rule_exclusion else {}
        )
        home = kwargs["session_home"]
        native, traced = _TraceInventory.inspect(home, root, ReviewRange(base, head))
        assert native is not None, traced.status
        if mode == "enriched" and grouping == "singletons":
            assert {"forge:gitlab_discussions", "forge:ci_outcomes"} <= native.context_sources
        actions, _ = read_execution_receipt(artifacts.action_receipt)
        groups, _, counts = _measure(
            native,
            load_ocr_result(result_path),
            store,
            actions,
            selected,
            qualification.excluded_diff,
            kwargs["composition"].secret_values,
            peer.intent_id,
        )
        measurements.append((home, groups, counts))
        return exit_code, qualification

    monkeypatch.setattr(review_runner, "_run_background_qualified_review", inspect)
    admitted, endpoints, stages, inventories = _run_review(
        tmp_path,
        monkeypatch,
        compat,
        ReviewRange(base, head),
        peer,
        rule_exclusion=rule_exclusion,
        job=job,
    )
    (grouping_inventory,) = inventories
    assert {entry.path for entry in grouping_inventory} == set(_PATHS)
    ((home, groups, counts),) = measurements
    assert not home.exists()
    assert all(value == 1 for value in peer.dispatch.values())
    assert set(peer.dispatch) == groups
    assert {item["path"] for item in admitted["comments"]} == {_FINDING["path"]}
    assert admitted["summary"]["files_reviewed"] == len(_PATHS)
    assert gitlab_history.KEY in admitted
    reason = "parent_unavailable"
    _assert_history_message(capsys, reason)
    assert not gitlab_history.ARTIFACT.exists()
    assert stages["grouping"] == 1
    if grouping == "combined":
        assert counts["shared"] >= 1
        assert counts["verified"] == counts["shared"] == len(groups)
        assert counts["current_producer_rule"] == 0
        assert counts["findings"] == 1
        assert counts["with_whole_groups"] == len(groups) - 1
    else:
        assert len(groups) == counts["singletons"] == len(_PATHS)
        assert counts["file_reads"] == counts["verified_file_reads"] == 2
        assert counts["verified_head_reads"] == 1
        assert counts["search"] == counts["verified_search"] == 1
        assert counts["other_evidence"] == 2 and counts["verified_other_evidence"] == 1
        assert counts["findings"] == 1
        assert counts["with_verified_head_reads"] == counts["current_producer_rule"] + 1
        if mode == "enriched":
            assert counts["context"] == counts["intent_only"] == 1
            assert counts["with_intent_binding"] == counts["current_producer_rule"] + 1
            assert counts["rejected"] == 2
            assert counts["trace_rejections"] == {
                "evidence_action": 1,
                "no_evidence_summary": 1,
                "unsupported_tool": 1,
            }
        else:
            assert counts["context"] == counts["intent_only"] == 0
            assert counts["rejected"] == 1
            assert counts["trace_rejections"] == {"evidence_action": 1}
            assert counts["current_producer_rule"] == 12
    parent_lookup = f"/api/v4/projects/7/repository/commits/{head}"
    assert endpoints.count(parent_lookup) == 1
    proof = gitlab_history.verify(admitted)
    if mode == "enriched":
        body = proof["body"]
        assert body["version"] == 2 and body["eligible"] and proof["export"]
        assert len(body["groups"]) == len(groups)
        assert sum(g["findings"] for g in body["groups"]) == 1
        sealed = sum(len(g["members"]) for g in body["groups"])
        assert sealed == len(_PATHS)
    else:
        sealed = len(proof["body"]["clean"])
        assert sealed == counts["current_producer_rule"]
    if mode == "enriched":
        assert endpoints.count(f"{_MR}/discussions") >= 2
        assert f"/api/v4/projects/7/pipelines/{job - 1}/jobs" in endpoints
    summary = parse_review_coverage(admitted["_ocr_toolkit"]["review_coverage"])
    assert summary.changed == len(_PATHS) + int(rule_exclusion)
    assert summary.selected == len(_PATHS)
    assert summary.excluded == summary.exclusion_reasons["user_exclude"] == int(rule_exclusion)
    assert summary.state == ("partial" if rule_exclusion else "complete")
    print(
        json.dumps(
            {
                "mode": mode,
                "job": job,
                "files": len(_PATHS),
                "rule_excluded_files": summary.excluded,
                "groups": len(groups),
                "stages": stages,
                "full_review_reason": reason,
                "sealed_inventory_files": sealed,
                "reused_files": 0,
                "child_survivors": None,
                "open_finding_groups": None,
                "withheld_finding_groups": counts["findings"] - 1,
                **counts,
            }
        )
    )
    return admitted


def _assert_history_message(capsys, reason):
    history_messages = [
        line
        for line in capsys.readouterr().err.splitlines()
        if line.startswith("GitLab history: full review,")
    ]
    assert history_messages == [f"GitLab history: full review, reason={reason}"]


def _job_environment(api, refs, job):
    return {
        "CI_API_V4_URL": api,
        "CI_COMMIT_SHA": refs.head,
        "CI_JOB_ID": str(job),
        "CI_JOB_NAME": "review",
        "CI_MERGE_REQUEST_DIFF_BASE_SHA": refs.base,
        "CI_MERGE_REQUEST_EVENT_TYPE": "detached",
        "CI_MERGE_REQUEST_IID": "9",
        "CI_MERGE_REQUEST_PROJECT_ID": "7",
        "CI_MERGE_REQUEST_SOURCE_PROJECT_ID": "7",
        "CI_PIPELINE_ID": str(job - 1),
        "CI_PIPELINE_SOURCE": "merge_request_event",
        "CI_PROJECT_ID": "7",
        "CI_SERVER_URL": api.removesuffix("/api/v4"),
        "GITLAB_API_TOKEN": "synthetic-gitlab-token",
        "GITLAB_CI": "true",
        "OCR_GITLAB_TARGET_PROTECTION_MODE": "required",
        "OCR_STRICT_POSTING": "true",
        "OCR_TELEMETRY_ENABLED": "false",
    }


def _run_review(
    tmp_path,
    monkeypatch,
    compat,
    refs,
    peer,
    *,
    rule_exclusion=False,
    job=11,
    exclude: str | None = None,
    forge=None,
    gateway=None,
    reuse=True,
    diagram_mode="off",
    expect_rejection=False,
):
    """Enter the GitLab CLI against disposable loopback forge and inference peers."""
    base, head = refs.base, refs.head
    if forge is None:
        endpoints = _gitlab_endpoints(monkeypatch, head, job - 1)
    else:
        start = len(forge.events)
    original_url_parser = provider_config._parse_https_url
    result = tmp_path / "result.json"
    stderr = tmp_path / "stderr"
    with (
        nullcontext(forge.api)
        if forge
        else _https_gitlab(
            tmp_path / "tls",
            source_sha=head,
            target_sha=base,
            diff_base_sha=base,
            diff_start_sha=base,
        ) as api,
        nullcontext(gateway)
        if gateway
        else compat.peer._stub_gateway(
            grouping_mode=peer.grouping, tool_script=peer.reply
        ) as model,
    ):
        handler = compat.peer._StubHandler
        stages_before = len(handler.request_stages)
        inventories_before = len(handler.grouping_inventories)
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda value, name: (
                urlsplit(value) if value == model else original_url_parser(value, name)
            ),
        )
        for name, value in {
            **_job_environment(api, refs, job),
            "OCR_LLM_MODEL": "openai/synthetic-model",
            "OCR_LLM_PROTOCOL": "openai",
            "OCR_LLM_TIMEOUT": "5",
            "OCR_LLM_TOKEN": "synthetic-provider-token",
            "OCR_LLM_URL": model,
            "OCR_REVIEW_CONTEXT_MODE": peer.mode,
            "OCR_REVIEW_DIAGRAM_MODE": diagram_mode,
            "OCR_REVIEW_EFFORT": "low",
            "OCR_REVIEW_PROGRESS": "false" if peer.grouping == "combined" else "true",
        }.items():
            monkeypatch.setenv(name, value)
        code = cli.main(
            [
                "review",
                *(["--reuse"] if reuse else []),
                "--result",
                str(result),
                "--stderr",
                str(stderr),
                "--",
                "--from",
                base,
                "--to",
                head,
                "--no-filter",
                "--format",
                "json",
                "--audience",
                "agent",
                "--concurrency",
                "1",
                "--timeout",
                "1",
                *(["--rule", _RULES] if rule_exclusion else ()),
                *(["--exclude", exclude] if exclude is not None else ()),
            ]
        )
        assert code == (2 if expect_rejection else 0)
        stages = Counter(handler.request_stages[stages_before:])
        inventories = tuple(handler.grouping_inventories[inventories_before:])
    if forge is not None:
        endpoints = [url for _, url in forge.events[start:]]
    if expect_rejection:
        assert not result.exists()
        return None, endpoints, stages, inventories
    return load_ocr_result(result), endpoints, stages, inventories


@dataclass
class _MixedPeer:
    """Record inputs to real native main requests and exercise one cross-file read."""

    paths: set[str]
    mode: str = "enriched"
    grouping: str = "singletons"
    other_files: dict[tuple[str, ...], set[str]] = field(default_factory=dict)
    diff_inputs: dict[tuple[str, ...], tuple[str, str]] = field(default_factory=dict)
    read_values: list[str] = field(default_factory=list)

    def reply(self, request):
        messages = request["messages"]
        steps = sum(len(message.get("tool_calls") or ()) for message in messages)
        members = _main_group(messages)
        assert members and set(members) <= self.paths
        if steps == 0:
            assert members not in self.other_files
            (others,) = _prompt_blocks(messages, "other_changed_files")
            (patch,) = _prompt_blocks(messages, "review_files")
            self.diff_inputs[members] = patch, others
            rows = others.strip().splitlines()
            other = set()
            for row in rows:
                (path,) = (path for path in self.paths if path in row)
                assert path not in other
                other.add(path)
            self.other_files[members] = other
            name, args, call_id = TOOL_NAME, {"action": "summary"}, "mixed-summary"
        elif _PYTHON in members and steps == 1:
            name, args, call_id = (
                "file_read",
                {"file_path": _F_SHARP, "start_line": 1, "end_line": 2},
                "mixed-head-read",
            )
        else:
            if _PYTHON in members:
                (response,) = (
                    message["content"]
                    for message in messages
                    if message.get("tool_call_id") == "mixed-head-read"
                )
                (value,) = re.findall(r"let amount0 = ([23])", response)
                self.read_values.append(value)
            name, args, call_id = "task_done", {}, "mixed-done"
        return {"name": name, "arguments": json.dumps(args)}, call_id


def _mixed_repository(tmp_path, environment, execution):
    """Make the first MR head and return single-commit follow-ups in push order."""
    fsharp = "module Totals\n" + "".join(f"let amount{i} = 1\n" for i in range(100))
    python = "".join(f"amount_{i} = 1\n" for i in range(100))
    csharp = (
        "public static class ReportValues {\n"
        + "".join(f"    public const int Rows{i} = 1;\n" for i in range(100))
        + "}\n"
    )
    fsharp_head = fsharp.replace(" = 1", " = 2")
    python_head = python.replace(" = 1", " = 2")
    root, base, _ = execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=_F_SHARP,
        baseline=fsharp,
        changed=fsharp_head,
        context_files={_PYTHON: python, _C_SHARP: csharp, **_protected_context_policy()},
    )
    head = _edit(
        root, environment, {_PYTHON: python_head, _C_SHARP: csharp.replace(" = 1", " = 2")}
    )
    return (
        root,
        ReviewRange(base, head),
        (
            (_F_SHARP, fsharp_head.replace("amount0 = 2", "amount0 = 3")),
            (_PYTHON, python_head.replace("amount_0 = 2", "amount_0 = 3")),
            (_SHELL, "#!/bin/sh\nprintf '%s\\n' 'ready'\n"),
            (_SHELL, "#!/bin/sh\nprintf '%s\\n' 'done'\n"),
        ),
    )


def test_enriched_gitlab_mixed_language_pushes(tmp_path, monkeypatch, qualified_native_ocr, capsys):
    """Distinguish adding a new path from editing it in the enriched GitLab profile."""
    compat, environment = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    root, refs, edits = _mixed_repository(tmp_path, environment, compat.execution)
    monkeypatch.chdir(root)
    review = review_runner._run_background_qualified_review
    expected = {_F_SHARP, _PYTHON, _C_SHARP}
    previous_items = {}
    previous_intent = None
    previous_prompts = None
    origins = {}
    surviving = []
    grouping_requests = []
    for job, (path, content) in enumerate(((None, None), *edits), start=11):
        adding = path is not None and path not in expected
        if path is not None:
            refs = ReviewRange(refs.base, _edit(root, environment, {path: content}))
            expected.add(path)
        peer = _MixedPeer(expected.copy())
        observed = []

        def inspect(result_path, stderr, args, **kwargs):
            identity = kwargs["identity"]
            assert identity.context_mode == "enriched" and identity.target_protection == "protected"
            assert identity.has_protected_policy
            assert "--exclude" not in args
            state = kwargs.get("state")
            assert state is not None and state.history is not None
            assert state.history.groups is not None
            artifacts = kwargs["artifacts"]
            store = EvidenceStore.read(artifacts.store)
            (intent,) = (record for record in store.records if record.kind == CONTEXT_KIND)
            assert intent.value["source_sha"] == refs.head
            exit_code, qualification = review(result_path, stderr, args, **kwargs)
            assert exit_code == 0 and not qualification.excluded_diff
            selected = {entry.path for entry in qualification.selected_diff}
            assert selected == expected
            native, trace = _TraceInventory.inspect(kwargs["session_home"], root, refs)
            assert native is not None, trace.status
            actions, _ = read_execution_receipt(artifacts.action_receipt)
            groups, scopes, counts = _measure(
                native,
                load_ocr_result(result_path),
                store,
                actions,
                selected,
                qualification.excluded_diff,
                kwargs["composition"].secret_values,
                intent.id,
            )
            assert set(scopes) == groups
            assert counts["verified_file_reads"] == counts["verified_head_reads"] == 1
            fields = intent.value["fields"]
            assert fields["title"]["status"] == fields["description"]["status"] == "admitted"
            observed.append((scopes, intent.id, fields["title"], fields["description"]))
            return exit_code, qualification

        run = tmp_path / f"mixed-job-{job}"
        run.mkdir(mode=0o700)
        with monkeypatch.context() as invocation:
            invocation.setattr(review_runner, "_run_background_qualified_review", inspect)
            result, endpoints, stages, inventories = _run_review(
                run,
                invocation,
                compat,
                refs,
                peer,
                job=job,
            )
            proof = gitlab_history.verify(result)
            assert proof["body"]["version"] == 2 and proof["export"]
            assert len(proof["body"]["groups"]) == len(expected)
        _assert_history_message(capsys, "parent_unavailable")
        assert not gitlab_history.ARTIFACT.exists()
        assert f"/api/v4/projects/7/repository/commits/{refs.head}" in endpoints
        assert f"/api/v4/projects/7/pipelines/{job - 1}/jobs" in endpoints
        assert endpoints.count(f"{_MR}/discussions") >= 2
        assert result["summary"]["files_reviewed"] == len(expected)
        assert not result["comments"]
        coverage = parse_review_coverage(result["_ocr_toolkit"]["review_coverage"])
        assert coverage.changed == coverage.selected == len(expected)
        assert coverage.excluded == 0 and coverage.state == "complete"
        items = local_reuse_session._manifest_paths(result["manifest"]["coverage"], "completed")
        common = previous_items.keys() & items.keys()
        assert all(previous_items[name][0] == items[name][0] for name in common)
        unchanged = {name for name in common if previous_items[name] == items[name]}
        if path is not None:
            assert unchanged == expected - {path}
            assert expected - common == ({path} if adding else set())
        previous_items = items
        ((scopes, intent_id, title, description),) = observed
        groups = set(scopes)
        assert scopes[(_PYTHON,)].head_paths == (dependency_path(_F_SHARP),)
        assert set(peer.other_files) == groups == {(name,) for name in expected}
        assert peer.read_values == ["2" if path is None else "3"]
        assert stages["main"] == 2 * len(groups) + 1
        assert stages["grouping"] == len(inventories)
        grouping_requests.append(stages["grouping"])
        for inventory in inventories:
            assert {entry.path for entry in inventory} == expected
        for members, other_files in peer.other_files.items():
            assert other_files == expected - set(members)
        # Compare with the last full baseline until no original group survives.
        # This measures only diff blocks and witnessed reads, never permission to skip.
        assert all(not scope.replays for scope in scopes.values())
        if path is not None:
            changed = {dependency_path(name) for name in expected - unchanged}
            origins = {
                members: (scope, blocks)
                for members, (scope, blocks) in origins.items()
                if unchanged.issuperset(members)
                and changed.isdisjoint(scope.head_paths)
                and scopes.get(members) == scope
                and peer.diff_inputs.get(members) == blocks
            }
            surviving.append(set(origins))
        if not origins:
            origins = {
                members: (scope, peer.diff_inputs[members]) for members, scope in scopes.items()
            }
        if previous_intent is not None:
            prior_id, prior_title, prior_description = previous_intent
            assert intent_id != prior_id
            assert (title, description) == (prior_title, prior_description)
            if adding:
                assert all(
                    peer.other_files[members] == paths | {path}
                    for members, paths in previous_prompts.items()
                )
            else:
                assert peer.other_files == previous_prompts
        previous_intent = intent_id, title, description
        previous_prompts = peer.other_files
    assert surviving == [
        {(_C_SHARP,)},
        {(_C_SHARP,)},
        set(),
        {(_F_SHARP,), (_PYTHON,), (_C_SHARP,)},
    ]
    # Only the four-file heads asked the scripted peer to choose the partition.
    assert grouping_requests == [0, 0, 0, 1, 1]
