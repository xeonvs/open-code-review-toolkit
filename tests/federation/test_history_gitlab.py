"""Exercise protected GitLab history with a real governed HTTPS MCP peer."""

import hashlib
import json
from contextlib import nullcontext
from dataclasses import dataclass, field

import pytest

from ocr_toolkit import cli, gitlab_history, gitlab_history_groups
from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.evidence.mcp import TOOL_NAME
from ocr_toolkit.posting.markers import has_summary_run_marker, note_review_revision
from ocr_toolkit.posting.settings import auto_approve
from ocr_toolkit.review_range import ReviewRange
from tests.federation.test_https import registry, tls_peer
from tests.gitlab_history_jobs import start_runner, without_parent
from tests.gitlab_history_peer import PROJECT, history_peer
from tests.test_gitlab_history_traces import (
    _main_group,
    _prepare_native,
    _protected_context_policy,
    _run_review,
)
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import MR, _git

_CHANGED = "src/packet.py"
_DISPLAY = "src/display.py"
_CALLER = "src/library.py"
_BRIDGE = "src/bridge.py"
_PATHS = {_CHANGED, _DISPLAY, _CALLER}
_DOC_TOOL = "docctx__echo"
_DOC_TEXT = "Synthetic reference response for the library group."
_TOKEN = "synthetic-docctx-original-token"
_ROTATED = "synthetic-docctx-rotated-token"


def _source(label, value, *, first=None):
    return "".join(
        f"def {label}_{index}():\n    return {first if index == 0 and first is not None else value}\n\n"
        for index in range(100)
    )


@dataclass
class _ReviewPeer:
    configured: bool
    used: bool
    mode: str = "enriched"
    grouping: str = "singletons"
    diagram: bool = False
    deny: bool = False
    shared_query: bool = False
    builtin_read: bool = False
    groups: set[str] = field(default_factory=set)
    responses: list[str] = field(default_factory=list)

    def reply(self, request):
        messages = request["messages"]
        (path,) = _main_group(messages)
        assert path in _PATHS
        tools = {tool["function"]["name"] for tool in request["tools"]}
        assert (_DOC_TOOL in tools) is self.configured
        assert (DIAGRAM_TOOL_NAME in tools) is self.diagram
        replies = {
            message["tool_call_id"]: message["content"]
            for message in messages
            if message.get("role") == "tool"
        }
        if not replies:
            assert path not in self.groups
            if self.mode == "enriched":
                assert any(
                    "Protected same-revision CI outcomes:" in (m.get("content") or "")
                    for m in messages
                )
            self.groups.add(path)
            return {"name": TOOL_NAME, "arguments": '{"action":"summary"}'}, "summary"

        summary = json.loads(replies["summary"])
        assert summary["merge_request_context"]["records"] == int(self.mode != "off")
        if self.diagram:
            assert summary["diagram_output"] == {"state": "pending"}
        if self.builtin_read and path == _DISPLAY:
            if "read" not in replies:
                return {
                    "name": "file_read",
                    "arguments": json.dumps(
                        {"file_path": "reference", "start_line": 1, "end_line": 1}
                    ),
                }, "read"
            assert "stable information" in replies["read"]
        if (self.used and path == _CALLER) or (self.shared_query and path == _CHANGED):
            if "docs" not in replies:
                arguments = json.dumps({"text": 42 if self.deny else _DOC_TEXT})
                return {"name": _DOC_TOOL, "arguments": arguments}, "docs"
            expected = "federation_unavailable" if self.deny else _DOC_TEXT
            assert expected in replies["docs"]
            self.responses.append(path)
        return {"name": "task_done", "arguments": "{}"}, "done"


@pytest.mark.parametrize(
    ("mode", "case"),
    [
        ("enriched", "used"),
        ("enriched", "shared_query"),
        ("enriched", "unused"),
        ("enriched", "token_changed"),
        ("enriched", "indirect"),
        ("enriched", "no_mcp"),
        ("enriched", "record_only"),
        ("enriched", "diagram_transition"),
        ("enriched", "post_rotation"),
        ("off", "used"),
        ("metadata", "used"),
        ("off", "unused"),
        ("off", "post_rotation"),
        ("off", "denied"),
        ("off", "diagram_transition"),
    ],
)
def test_native_gitlab_history_with_configured_mcp(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    fresh_auto_approve,
    set_post_mode,
    mode,
    case,
):
    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    context = {
        _DISPLAY: _source("display", 101),
        _CALLER: _source("library", 101),
        **_protected_context_policy(),
    }
    if case == "used":
        context["reference"] = "stable information\n"
    if case == "indirect":
        context[_BRIDGE] = (
            "from packet import packet_0\n"
            "from display import display_0\n\n"
            "def assemble():\n"
            "    return packet_0() + display_0()\n"
        )
    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=_CHANGED,
        baseline=_source("packet", 101),
        changed=_source("packet", 202),
        context_files=context,
    )
    parent = _edit(root, env, {_DISPLAY: _source("display", 202), _CALLER: _source("library", 202)})
    change_owner = mode == "off" and case == "diagram_transition"
    changed_path, changed_name = (_DISPLAY, "display") if change_owner else (_CHANGED, "packet")
    child = _edit(root, env, {changed_path: _source(changed_name, 202, first=303)})
    assert set(_git(root, "diff", "--name-only", base, parent).splitlines()) == _PATHS
    assert _git(root, "diff", "--name-only", parent, child) == changed_path
    assert _git(root, "diff", "--numstat", base, parent) == _git(
        root, "diff", "--numstat", base, child
    )
    set_post_mode("direct")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    monkeypatch.setenv("OCR_EXIT_CODE", "0")
    enriched = mode == "enriched"
    record_only = enriched and case in {"record_only", "diagram_transition"}
    peer = _ReviewPeer(
        configured=case != "no_mcp",
        builtin_read="reference" in context,
        used=case in {"used", "shared_query", "token_changed", "denied", "diagram_transition"}
        or (not enriched and case == "post_rotation"),
        mode=mode,
    )
    v1_paths = {path: hashlib.sha256(path.encode()).hexdigest() for path in _PATHS}
    docctx = tls_peer(tmp_path / "docctx", "legacy") if peer.configured else nullcontext((None, []))

    with (
        docctx as (url, requests),
        history_peer(tmp_path / "forge", monkeypatch, base, parent) as forge,
        compat.peer._stub_gateway(grouping_mode=peer.grouping, tool_script=peer.reply) as model,
    ):
        if url is not None:
            config = json.loads(registry(url))
            config["servers"]["docctx"] = config["servers"].pop("synthetic")
            monkeypatch.setenv("OCR_MCP_SERVERS_JSON", json.dumps(config))
        parent_artifact = f"{PROJECT}/jobs/10/artifacts/.ocr-ci-history.json"

        def run(job, head, token, expected):
            refs = ReviewRange(base, head)
            runner, output = tmp_path / f"runner-{job}", tmp_path / f"output-{job}"
            output.mkdir(mode=0o700)
            diffs = []
            for path in sorted(_PATHS):
                patch = _git(root, "diff", base, head, "--", path)
                diffs.append(
                    dict(old_path=path, new_path=path, diff=patch[patch.index("@@") :] + "\n")
                )
            forge.advance(head, _git(root, "rev-parse", f"{head}^"), job, diffs)
            peer.groups.clear()
            peer.responses.clear()
            peer.diagram = case == "diagram_transition" and job == 10
            peer.deny = case == "denied" and job == 10
            peer.shared_query = case == "shared_query" and job == 10
            start = len(requests)
            with monkeypatch.context() as invocation:
                start_runner(invocation, compat, root, runner, head)
                if peer.configured:
                    invocation.setenv("SYNTHETIC_TOKEN", token)
                if record_only:
                    without_parent(invocation)
                invocation.setenv("OCR_AUTO_APPROVE", "true" if expected != _PATHS else "false")
                auto_approve.cache_clear()
                result, endpoints, stages, _ = _run_review(
                    output,
                    invocation,
                    compat,
                    refs,
                    peer,
                    job=job,
                    forge=forge,
                    gateway=model,
                    diagram_mode="on" if peer.diagram else "off",
                )
                if case == "diagram_transition":
                    diagram = result["_ocr_toolkit"]["diagram"]
                    assert diagram["mode"] == ("on" if peer.diagram else "off")
                    assert diagram["state"] == ("not-generated" if peer.diagram else "disabled")
                    assert diagram["calls"] == diagram["failed_calls"] == 0
                if enriched:
                    assert endpoints.count(f"{MR}/discussions") >= 2
                    assert f"{PROJECT}/pipelines/{forge.pipeline_id}/jobs" in endpoints
                assert peer.groups == expected
                called = peer.used and _CALLER in expected
                callers = {_CALLER} if called else set()
                if peer.shared_query:
                    callers.add(_CHANGED)
                assert sorted(peer.responses) == sorted(callers)
                assert stages["main"] == 2 * len(expected) + len(callers) + int(
                    peer.builtin_read and _DISPLAY in expected
                )
                assert any(row["method"] == "tools/list" for row in requests[start:]) is (
                    peer.configured
                )
                delivered_call = called and not peer.deny
                assert [
                    row["auth"] for row in requests[start:] if row["method"] == "tools/call"
                ] == ([f"Bearer {token}"] if delivered_call else [])
                if peer.configured:
                    federation = result["_ocr_toolkit"]["mcp"]["federation"]
                    counters = federation["receipt"]["tools"][_DOC_TOOL]
                    assert (
                        federation["ocr_attempts"][_DOC_TOOL]
                        == counters["attempted"]
                        == len(callers)
                    )
                    assert counters["completed"] == len(callers) - int(peer.deny)
                    assert counters["cache_hits"] == int(peer.shared_query)
                    assert counters["denied"] == int(peer.deny)
                coverage = result["manifest"]["coverage"]
                assert {row["path"] for row in coverage["completed"]} == expected
                assert {row["path"] for row in coverage["excluded"]} == _PATHS - expected
                assert not coverage["reused"] and not result["comments"]
                assert not gitlab_history.ARTIFACT.exists()
                if not enriched and expected != _PATHS:
                    proof = result[gitlab_history.KEY]["proof"]
                    assert set(proof["skipped"]) == {v1_paths[path] for path in _PATHS - expected}
                    assert proof["producer"] == json.loads(forge.artifacts[10])["mac"]
                if peer.deny:
                    assert gitlab_history.KEY not in result
                rotate = job == 11 and case == "post_rotation"
                if rotate:
                    invocation.setenv("SYNTHETIC_TOKEN", _ROTATED)
                post_start = len(forge.events)
                assert cli.main(["post", "--result", str(output / "result.json")]) == int(rotate)
                if expected != _PATHS:
                    (summary,) = [
                        note["body"]
                        for note in forge.notes.values()
                        if has_summary_run_marker(note["body"])
                        and note_review_revision(note["body"]) == (head, forge.version_id)
                    ]
                    assert "Automatic approval: `not eligible`" in summary
                    if rotate:
                        assert "Run a full review" in summary
                if rotate:
                    assert not gitlab_history.ARTIFACT.exists()
                    return None, {}, endpoints
                if peer.deny:
                    assert not gitlab_history.ARTIFACT.exists()
                    forge.finish(None)
                    return None, {}, endpoints
                assert gitlab_history.ARTIFACT.is_file(), capsys.readouterr().err
                raw = gitlab_history.ARTIFACT.read_bytes()
                signed = json.loads(raw)
                body = signed["body"]
                domain = gitlab_history_groups.DOMAIN if enriched else "inventory"
                assert signed["mac"] == gitlab_history._mac(domain, body)
                assert body["job"] == gitlab_history._job()
                assert all(
                    value.encode() not in raw for value in (*_PATHS, _DOC_TEXT, _TOKEN, _ROTATED)
                )
                if enriched:
                    groups = {tuple(group["members"]): group for group in body["groups"]}
                    members = {path: (gitlab_history_groups._tag(path),) for path in _PATHS}
                    assert set(groups) == set(members.values())
                    by_path = {path: groups[member] for path, member in members.items()}
                else:
                    if expected != _PATHS:
                        assert ("GET", parent_artifact) in forge.events[post_start:]
                        assert body["parent"] == json.loads(forge.artifacts[10])["mac"]
                        assert set(body["carried"]) == {
                            v1_paths[path] for path in _PATHS - expected
                        }
                    else:
                        fields = {"job", "scope", "paths", "clean"}
                        if case == "unused":
                            fields.add("published")
                            assert set(body["published"]) == {"inputs", "discussion"}
                        assert set(body) == fields
                    assert set(body["paths"]) == set(v1_paths.values())
                    clean = _PATHS - ({_CALLER} if called else set())
                    allowed = {v1_paths[path] for path in clean}
                    if expected != _PATHS:
                        allowed &= set(json.loads(forge.artifacts[10])["body"]["clean"])
                    assert set(body["clean"]) == allowed
                    by_path = {}
                forge.finish(raw)
                return signed, by_path, endpoints

        baseline, old_groups, _ = run(10, parent, _TOKEN, _PATHS)
        if enriched:
            # Diagram ownership alone does not invalidate an independent group.
            assert old_groups[_DISPLAY]["eligible"] is True
            assert old_groups[_CALLER]["eligible"] is (not peer.used)
            # One upstream response still gives two groups an external input.
            assert old_groups[_CHANGED]["eligible"] is (case != "shared_query")
        expected = {
            "used": {_CHANGED, _CALLER},
            "shared_query": {_CHANGED, _CALLER},
            "unused": {_CHANGED},
            "token_changed": _PATHS,
            "indirect": {_CHANGED, _DISPLAY},
            "no_mcp": {_CHANGED},
            "record_only": _PATHS,
            "diagram_transition": {_DISPLAY, _CALLER} if change_owner else _PATHS,
            "post_rotation": {_CHANGED, _CALLER} if peer.used else {_CHANGED},
            "denied": _PATHS,
        }[case]
        current, new_groups, endpoints = run(
            11, child, _ROTATED if case == "token_changed" else _TOKEN, expected
        )
        assert not any(path.endswith("/approve") for _, path in forge.events)
        if record_only:
            assert ("GET", parent_artifact) not in forge.events
        else:
            assert parent_artifact in endpoints
        if case == "denied":
            assert baseline is None and current is not None and set(forge.artifacts) == {11}
            return
        if not enriched and case != "post_rotation":
            assert current is not None and set(forge.artifacts) == {10, 11}
            return
        if case == "post_rotation":
            assert current is None and set(forge.artifacts) == {10}
            return
        assert baseline is not None and current is not None
        assert all(new_groups[path]["job"] == 11 for path in expected)
        if case == "token_changed":
            assert current["body"]["parent"] is None
            assert current["body"]["scope"] != baseline["body"]["scope"]
        elif record_only:
            assert current["body"]["parent"] is baseline["body"]["parent"] is None
            # With all three features the diagram truncates optional details.
            # Compare the actual overviews even when both retain the CI hint.
            assert (current["body"]["scope"] == baseline["body"]["scope"]) is (
                case != "diagram_transition"
            )
            assert current["body"]["eligible"] and baseline["body"]["eligible"]
            expected_eligible = _PATHS - ({_CALLER} if peer.used else set())
            assert {
                path for path, group in new_groups.items() if group["eligible"]
            } == expected_eligible
        else:
            assert current["body"]["parent"] == baseline["mac"]
            for path in _PATHS - expected:
                assert new_groups[path] == old_groups[path]
        if peer.used:
            assert not new_groups[_CALLER]["eligible"]
