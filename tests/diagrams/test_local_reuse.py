"""Exercise local diagram mode transitions with qualified OCR and a deterministic peer."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, provider_config, review_runner
from ocr_toolkit.diagrams.contracts import DIAGRAM_TOOL_NAME
from ocr_toolkit.federation.contracts import REGISTRY_VERSION
from ocr_toolkit.local_reuse_state import cache_path_for, read_cache
from tests.diagrams.support import flow_submission, references
from tests.federation.test_gateway import tool_policy
from tests.test_gitlab_history_traces import _main_group, _prepare_native
from tests.test_local_reuse_session import _edit
from tests.test_posting_timing import _git


@pytest.mark.parametrize(
    ("federated", "file_only_mode", "next_push_mode"),
    [(False, "off", "on"), (True, "spoiler", None)],
    ids=("file-only", "external-mcp"),
)
def test_native_local_diagram_reuse_transitions(
    tmp_path, monkeypatch, qualified_native_ocr, capsys, federated, file_only_mode, next_push_mode
):
    compat, environment = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    owner, edited, quiet = "app.py", "meter.py", "panel.py"
    cited = "limits.py"
    paths = {owner, edited, quiet, cited}

    def module(stem, value, *, first=None):
        return "".join(
            f"def {stem}_{index}():\n    return {first if index == 0 and first is not None else value}\n\n"
            for index in range(100)
        )

    root, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=owner,
        baseline=module("dispatch", 101),
        changed=module("dispatch", 202),
        context_files={
            edited: module("measure", 101),
            quiet: module("display", 101),
            cited: module("capacity", 101),
        },
    )
    parent = _edit(
        root,
        environment,
        {
            edited: module("measure", 202),
            quiet: module("display", 202),
            cited: module("capacity", 202),
        },
    )
    child = _edit(root, environment, {edited: module("measure", 202, first=303)})
    grandchild = _edit(root, environment, {edited: module("measure", 202, first=404)})
    assert _git(root, "diff", "--name-only", parent, grandchild) == edited
    assert _git(root, "diff", "--numstat", base, parent) == _git(
        root, "diff", "--numstat", base, grandchild
    )
    monkeypatch.chdir(root)

    alias, response_text = "tracker__echo", "Synthetic tracker response unique to this review."
    if federated:
        sdk_peer = Path(__file__).parents[1] / "federation" / "sdk_peer.py"
        registry = {
            "version": REGISTRY_VERSION,
            "servers": {
                "tracker": {
                    "transport": {
                        "type": "stdio",
                        "command": sys.executable,
                        "args": ["-I", str(sdk_peer.resolve())],
                    },
                    "tools": {"echo": tool_policy("echo")},
                }
            },
        }
        monkeypatch.setenv("OCR_MCP_SERVERS_JSON", json.dumps(registry))

    assigned, diagram_replies, external_replies = [], [], []
    candidate = flow_submission()
    use_external = federated
    diagram = False

    prior_work = review_runner._prior_work
    backgrounds = []

    def observe_background(full, omitted, bootstrap):
        backgrounds.append(set(omitted))
        return prior_work(full, omitted, bootstrap)

    monkeypatch.setattr(review_runner, "_prior_work", observe_background)

    def tool_script(request):
        messages = request["messages"]
        (path,) = _main_group(messages)
        names = {tool["function"]["name"] for tool in request["tools"]}
        responses = {
            message["tool_call_id"]: message["content"]
            for message in messages
            if message.get("role") == "tool"
        }
        if not responses:
            assigned.append(path)
            assert (DIAGRAM_TOOL_NAME in names) == diagram
            assert (alias in names) == federated
            return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"
        if diagram and path == owner:
            if "diagram" not in responses:
                return {"name": DIAGRAM_TOOL_NAME, "arguments": json.dumps(candidate)}, "diagram"
            assert json.loads(responses["diagram"])["state"] == "received"
            diagram_replies.append(path)
        if federated and path == edited and use_external:
            if "echo" not in responses:
                return {"name": alias, "arguments": json.dumps({"text": response_text})}, "echo"
            assert response_text in responses["echo"]
            external_replies.append(path)
        return {"name": "task_done", "arguments": "{}"}, "done"

    with compat.peer._stub_gateway(grouping_mode="singletons", tool_script=tool_script) as url:
        parse_url = provider_config._parse_https_url
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda value, name: urlsplit(value) if value == url else parse_url(value, name),
        )
        for name, value in {
            "OCR_ANALYSIS": "false",
            "OCR_LLM_URL": url,
            "OCR_LLM_MODEL": "synthetic-model",
            "OCR_LLM_TOKEN": "synthetic-token",
            "OCR_LLM_PROTOCOL": "openai",
            "OCR_TELEMETRY_ENABLED": "false",
            "OCR_REVIEW_EFFORT": "low",
        }.items():
            monkeypatch.setenv(name, value)

        def run(label, head, mode, fresh, *, conflict=False):
            nonlocal diagram
            diagram = mode == "local"
            if mode is None:
                monkeypatch.delenv("OCR_REVIEW_DIAGRAM_MODE", raising=False)
            else:
                monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", mode)
            _git(root, "checkout", "--detach", head)
            candidate.update(base_sha=base, head_sha=head)
            backgrounds.clear()
            assigned.clear()
            diagram_replies.clear()
            external_replies.clear()
            requests = compat.peer._StubHandler.request_stages
            before = len(requests)
            report, result = (tmp_path / f"{label}.{extension}" for extension in ("md", "json"))
            code = cli.main(
                [
                    "local",
                    "range",
                    base,
                    head,
                    "--reuse",
                    "--report",
                    str(report),
                    "--result",
                    str(result),
                    "--",
                    "--no-filter",
                    "--concurrency",
                    "1",
                ]
            )
            output = capsys.readouterr()
            if conflict:
                assert code == 2, output.err
                assert "Run a full review without --reuse" in output.err, output.err
                assert not result.exists()
                assert set(assigned) == fresh and diagram_replies == [owner]
                return None
            assert code == 0, (label, output.err, output.out)
            assert backgrounds == ([paths - fresh] if diagram and fresh and fresh != paths else [])
            assert len(assigned) == len(fresh) and set(assigned) == fresh
            assert diagram_replies == ([owner] if diagram and fresh else [])
            assert external_replies == ([edited] if use_external and edited in fresh else [])
            grouping = ["grouping"] if fresh == paths else []
            assert requests[before:] == grouping + ["main"] * (
                2 * len(fresh) + len(diagram_replies) + len(external_replies)
            )
            payload = json.loads(result.read_text())
            coverage = payload["manifest"]["coverage"]
            assert {item["path"] for item in coverage["completed"]} == fresh
            assert {item["path"] for item in coverage["excluded"]} == paths - fresh
            assert not coverage["reused"]
            assert ("```mermaid" in report.read_text()) == diagram
            reuse_payload = payload["toolkit_incremental"]
            assert reuse_payload["reconciled"]
            assert {item["path"] for item in reuse_payload["reused"]} == paths - fresh
            assert not reuse_payload.get("skipped_files")
            if diagram and not fresh:
                assert reuse_payload["assignment"]["decision"] == "no_fresh_work"
                assert reuse_payload["reviewed_now"] == 0
                assert not payload["tool_calls"]["total"]
                assert "`reused`" in report.read_text()
                assert "Toolkit coverage: reused 4." in report.read_text()
                assert (
                    report.read_text().split("```mermaid")[1].split("```")[0]
                    == (
                        (tmp_path / "diagram-baseline.md")
                        .read_text()
                        .split("```mermaid")[1]
                        .split("```")[0]
                    )
                )
            elif diagram:
                assert reuse_payload["assignment"]["decision"] == (
                    "full" if fresh == paths else "narrowed"
                )
                cache = read_cache(cache_path_for(Path(environment["HOME"]), root))
                assert cache is not None and cache.review_range.head == head
                eligible = {quiet} if use_external else {edited, quiet}
                if head == parent:
                    eligible.add(cited)
                assert {path for path, file in cache.files.items() if file.scope} == eligible
                assert reuse_payload["baseline_qualified_files"] == len(eligible)
            return payload

        baseline = run("diagram-baseline", parent, "local", paths)
        state = cache_path_for(Path(environment["HOME"]), root).with_suffix(".reuse.json")
        original = state.read_bytes()
        repeat = run("diagram-repeat", parent, "local", {owner, edited} if federated else set())
        if not federated:
            for label in ("diagram-repeat", "diagram-repeat-again"):
                if label != "diagram-repeat":
                    repeat = run(label, parent, "local", set())
                assert state.read_bytes() == original
                assert {r["source_run"] for r in repeat["toolkit_incremental"]["reused"]} == {
                    baseline["manifest"]["run_id"]
                }
            # A different ordinary baseline cannot borrow this signed diagram.
            saved = cache_path_for(Path(environment["HOME"]), root)
            good = saved.read_bytes()
            mismatch = json.loads(good)
            mismatch["files"][owner]["source_run"] = "df265b5b-8357-4033-ac68-3bd3e573a16d"
            saved.write_text(json.dumps(mismatch))
            run("mismatched-baseline", parent, "local", {owner})
            saved.write_bytes(good)
            state.write_bytes(original)
        narrowed = run(
            "file-only-same-head",
            parent,
            file_only_mode,
            {owner, edited} if federated else {owner},
        )
        assert all(
            item["source_run"] == baseline["manifest"]["run_id"]
            for item in narrowed["toolkit_incremental"]["reused"]
        )
        candidate["diagram"]["edges"][0]["references"] = references(cited, 2, 2)
        cache = cache_path_for(Path(environment["HOME"]), root)
        prior = cache.read_bytes()
        run("diagram-new-reference", child, "local", {owner, edited}, conflict=True)
        assert cache.read_bytes() == prior
        # A separate full baseline after the conflict retains the original
        # transition test without an implicit retry in the CLI.
        monkeypatch.setenv("OCR_LLM_MODEL", "synthetic-fresh-review")
        enabled = run("diagram-reenabled-after-push", child, "local", paths)
        narrowed = run(
            "file-only-next-push",
            grandchild,
            next_push_mode,
            {owner, edited, cited},
        )
        (retained,) = narrowed["toolkit_incremental"]["reused"]
        assert (retained["path"], retained["source_head"], retained["source_run"]) == (
            quiet,
            child,
            enabled["manifest"]["run_id"],
        )
        if federated:
            use_external = False
            monkeypatch.setenv("OCR_LLM_MODEL", "synthetic-idle-mcp")
            candidate["diagram"]["edges"][0]["references"] = references(owner, 2, 2)
            run("idle-baseline", parent, "local", paths)
            run("idle-repeat", parent, "local", set())
