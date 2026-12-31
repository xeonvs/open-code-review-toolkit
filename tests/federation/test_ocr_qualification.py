"""Opt-in qualification of the real verified OCR binary against the production gateway."""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import threading
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, provider_config, review_runner
from ocr_toolkit.config_writer import write_ocr_config
from ocr_toolkit.evidence.actions import read_action_receipt
from ocr_toolkit.evidence.artifacts import (
    prepare_artifact_directory,
    repository_artifacts,
    write_private_text,
)
from ocr_toolkit.evidence.project import render_bootstrap
from ocr_toolkit.evidence.review_context import (
    merge_request_context_record,
    normalize_merge_request_context,
)
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.federation import parse_registry, runtime, start_gateway
from ocr_toolkit.federation.contracts import REGISTRY_VERSION
from ocr_toolkit.local_reuse_state import cache_path_for
from ocr_toolkit.mcp_config import MCPCapability
from tests.federation.test_gateway import tool_policy
from tests.test_gitlab_history_traces import _main_group, _prepare_native
from tests.test_local_reuse_session import _edit
from tests.test_ocr_compat import load_script
from tests.test_posting_timing import _git


def test_native_federation_reuses_only_proven_clean_singleton(
    tmp_path, monkeypatch, qualified_native_ocr, capsys
) -> None:
    """Keep the gateway live for each job and reuse only a complete noncaller group."""

    compat, env = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    changed, caller, quiet = "meter.py", "tracker.py", "panel.py"
    paths = {changed, caller, quiet}

    def module(stem, value, *, first=None):
        return "".join(
            f"def {stem}_{index}():\n    return {first if index == 0 and first is not None else value}\n\n"
            for index in range(100)
        )

    repo, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=changed,
        baseline=module("measure", 101),
        changed=module("measure", 202),
        context_files={
            caller: module("ticket", 101),
            quiet: module("display", 101),
            "reference": "stable information\n",
        },
    )
    parent = _edit(repo, env, {caller: module("ticket", 202), quiet: module("display", 202)})
    child = _edit(repo, env, {changed: module("measure", 202, first=303)})
    assert _git(repo, "diff", "--name-only", parent, child) == changed
    assert _git(repo, "diff", "--numstat", base, parent) == _git(
        repo, "diff", "--numstat", base, child
    )
    monkeypatch.chdir(repo)

    tool, echo_text = "tracker__echo", "Synthetic tracker response unique to this review."
    credential_var = "OCR_TEST_TRACKER_CREDENTIAL"
    credentials = ("synthetic-private-tracker-first", "synthetic-private-tracker-rotated")
    description = tool_policy("echo")["description"]
    revised_description = "Use the revised synthetic tracker interface."
    denied_description = "Use the synthetic tracker validation interface."
    unused_description = "Use the synthetic tracker when needed."
    tool_config = tool_policy("echo")
    tools = {"echo": tool_config}
    registry = {
        "version": REGISTRY_VERSION,
        "servers": {
            "tracker": {
                "transport": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": ["-I", str(Path(__file__).with_name("sdk_peer.py").resolve())],
                    "env_from": {"TRACKER_CREDENTIAL": credential_var},
                },
                "tools": tools,
            }
        },
    }
    assigned, replies, gateways = [], [], []
    echo_argument: str | int | None = echo_text

    def observe_gateway(*args, **kwargs):
        gateway = start_gateway(*args, **kwargs)
        gateways.append(gateway)
        return gateway

    monkeypatch.setattr(review_runner, "start_gateway", observe_gateway)

    def tool_script(request):
        messages = request["messages"]
        (path,) = _main_group(messages)
        responses = {
            message["tool_call_id"]: message["content"]
            for message in messages
            if message.get("role") == "tool"
        }
        if not responses:
            assigned.append(path)
            assert tool in {entry["function"]["name"] for entry in request["tools"]}
            return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"
        if path == quiet and "read" not in responses:
            return {
                "name": "file_read",
                "arguments": json.dumps({"file_path": "reference", "start_line": 1, "end_line": 1}),
            }, "read"
        if path == quiet:
            assert "stable information" in responses["read"]
        if path == caller and echo_argument is not None:
            if "echo" not in responses:
                return {"name": tool, "arguments": json.dumps({"text": echo_argument})}, "echo"
            expected = echo_text if isinstance(echo_argument, str) else "federation_unavailable"
            assert expected in responses["echo"]
            replies.append(path)
        return {"name": "task_done", "arguments": "{}"}, "done"

    with compat.peer._stub_gateway(grouping_mode="singletons", tool_script=tool_script) as url:
        original_url_parser = provider_config._parse_https_url
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda value, name: (
                urlsplit(value) if value == url else original_url_parser(value, name)
            ),
        )
        for name, value in {
            "OCR_LLM_URL": url,
            "OCR_LLM_MODEL": "synthetic-model",
            "OCR_LLM_TOKEN": "synthetic-token",
            "OCR_LLM_PROTOCOL": "openai",
            "OCR_TELEMETRY_ENABLED": "false",
            "OCR_REVIEW_EFFORT": "low",
            "OCR_REVIEW_DIAGRAM_MODE": "off",
            credential_var: credentials[0],
        }.items():
            monkeypatch.setenv(name, value)

        def run(label, head, fresh, *, echo=echo_text):
            nonlocal echo_argument
            echo_argument = echo
            monkeypatch.setenv("OCR_MCP_SERVERS_JSON", json.dumps(registry))
            report, result, stderr = (
                tmp_path / f"{label}.{ext}" for ext in ("md", "json", "stderr")
            )
            peer = compat.peer._StubHandler
            before, gateway_count = len(peer.request_stages), len(gateways)
            assigned.clear()
            replies.clear()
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
                    "--stderr",
                    str(stderr),
                    "--",
                    "--no-filter",
                    "--concurrency",
                    "1",
                ]
            )
            output = capsys.readouterr()
            stages = peer.request_stages[before:]
            assert code == 0, (output.err, output.out, stages)
            assert len(gateways) == gateway_count + 1
            assert len(assigned) == len(fresh) and set(assigned) == fresh
            assert replies == ([caller] if echo is not None else [])
            assert stages == ["main"] * (2 * len(fresh) + len(replies) + int(quiet in fresh))
            payload = json.loads(result.read_text())
            coverage = payload["manifest"]["coverage"]
            assert {item["path"] for item in coverage["completed"]} == fresh
            assert {item["path"] for item in coverage["excluded"]} == paths - fresh
            assert not coverage["reused"] and not payload["comments"]
            recovery = payload["toolkit_incremental"]
            assert recovery["reconciled"]
            assert recovery["carried_with_proof"] == len(paths - fresh)
            assert recovery["not_reviewed_again"] == 0
            markdown = report.read_text()
            if echo is None:
                assert "- Federation v2: complete; unused" in markdown
            else:
                prefix = f"- Federation v2: degraded; {tool}[advisory;ocr_attempts=1;attempted=1,"
                (summary,) = [line for line in markdown.splitlines() if line.startswith(prefix)]
                denied = int(not isinstance(echo, str))
                assert f"completed={1 - denied},denied={denied}," in summary
            assert echo_text not in markdown and echo_text not in result.read_text()
            return payload

        _git(repo, "checkout", "--detach", parent)
        original = run("parent", parent, paths)
        _git(repo, "checkout", "--detach", child)
        followup = run("child", child, {changed, caller})
        (carried,) = followup["toolkit_incremental"]["reused"]
        assert (carried["path"], carried["source_head"], carried["source_run"]) == (
            quiet,
            parent,
            original["manifest"]["run_id"],
        )

        monkeypatch.setenv(credential_var, credentials[1])
        run("credential-change", child, paths)
        run("same-credential", child, {caller})
        tool_config["description"] = revised_description
        run("description-change", child, paths)
        tools["environment_probe"] = tool_policy("environment_probe")
        run("registry-change", child, paths)

        baseline_path = cache_path_for(Path(env["HOME"]), repo)
        previous_baseline = baseline_path.read_bytes()
        tool_config["description"] = denied_description
        denied = run("denied-after-settings-change", child, paths, echo=42)["toolkit_incremental"]
        assert denied["file_history"] == {"reason": "unverified", "eligible": 0}
        assert baseline_path.read_bytes() == previous_baseline
        run("after-denial", child, paths)

        tool_config["description"] = unused_description
        unused = run("unused-gateway", child, paths, echo=None)
        assert unused["toolkit_incremental"]["baseline_qualified_files"] == len(paths)
        saved = baseline_path.read_bytes()
        for label in ("same-head-unused-gateway", "repeat-unused-gateway"):
            repeat = run(label, child, set(), echo=None)["toolkit_incremental"]
            assert repeat["assignment"]["decision"] == "no_fresh_work"
            assert repeat["reviewed_now"] == 0
            assert repeat["file_history"] == {"reason": "empty", "eligible": 0}
            assert repeat["history_save"] == "not_saved"
            assert {f["source_run"] for f in repeat["reused"]} == {unused["manifest"]["run_id"]}
            assert baseline_path.read_bytes() == saved
        edited = _edit(repo, env, {changed: module("measure", 202, first=404)})
        run("edited-after-unused", edited, {changed}, echo=None)

    assert len({gateway.ocr_server["args"][-1] for gateway in gateways}) == len(gateways) == 12
    history = list((Path(env["HOME"]) / ".ocr-toolkit-state" / "incremental").glob("*.json"))
    assert history
    for path in history:
        text = path.read_text()
        assert all(
            value not in text
            for value in (
                echo_text,
                description,
                revised_description,
                denied_description,
                unused_description,
                *credentials,
            )
        )


@pytest.mark.parametrize("expire", [False, True])
def test_local_reuse_revisits_every_federated_task(
    tmp_path: Path, qualified_native_ocr, monkeypatch, capsys, expire
) -> None:
    """Keep every calling task fresh, including after a gateway timeout."""
    compat, environment = _prepare_native(tmp_path, monkeypatch, qualified_native_ocr)
    repo, base, head = compat.execution._synthetic_repo(tmp_path, environment)
    monkeypatch.chdir(repo)
    # OCR must start the installed internal evidence tool from the real checkout.
    (repo / "ocr_toolkit.py").write_text("raise RuntimeError('repository shadow')\n")

    registry = {
        "version": REGISTRY_VERSION,
        "servers": {
            "tracker": {
                "transport": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": ["-I", str(Path(__file__).with_name("sdk_peer.py").resolve())],
                },
                "tools": {"echo": {**tool_policy("echo"), "assurance": "review_read"}},
            }
        },
    }
    tool = "tracker__echo"
    external_text = "synthetic external review context"
    answered: list[str] = []
    gateways = []

    def observe_gateway(*args, **kwargs):
        """Expose the real gateway only to advance its clock during inference."""
        gateway = start_gateway(*args, **kwargs)
        gateways.append(gateway)
        return gateway

    monkeypatch.setattr(review_runner, "start_gateway", observe_gateway)

    def tool_script(request):
        messages = request["messages"]
        names = [
            call["function"]["name"]
            for message in messages
            for call in message.get("tool_calls") or ()
        ]
        if not names:
            name, arguments = "ocr_toolkit_evidence", {"action": "summary"}
        elif names == ["ocr_toolkit_evidence"]:
            name, arguments = tool, {"text": external_text}
        else:
            if names == ["ocr_toolkit_evidence", tool, "code_comment"]:
                return {"name": "task_done", "arguments": "{}"}, "finished"
            assert names == ["ocr_toolkit_evidence", tool]
            assert any(
                external_text in message.get("content", "")
                for message in messages
                if message.get("role") == "tool"
            )
            answered.append(tool)
            if expire:
                gateway = gateways[-1]
                gateway._gateway.budget.started -= runtime.RUN_SECONDS
                gateway._request_stop()
                name = "code_comment"
                arguments = {
                    "comments": [
                        {
                            "path": "example.py",
                            "existing_code": "    return 2",
                            "content": content,
                            "severity": "high",
                            "category": "bug",
                        }
                        for content in ("Check the returned value.", external_text)
                    ]
                }
                return {"name": name, "arguments": json.dumps(arguments)}, "submit"
            name, arguments = "task_done", {}
        return {"name": name, "arguments": json.dumps(arguments)}, f"federation-{len(names)}"

    with compat.peer._stub_gateway(tool_script=tool_script) as url:
        original_url_parser = provider_config._parse_https_url
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda candidate, option: (
                urlsplit(candidate) if candidate == url else original_url_parser(candidate, option)
            ),
        )
        for name, value in {
            "OCR_LLM_URL": url,
            "OCR_LLM_MODEL": "synthetic-model",
            "OCR_LLM_TOKEN": "synthetic-token",
            "OCR_LLM_PROTOCOL": "openai",
            "OCR_TELEMETRY_ENABLED": "false",
            "OCR_REVIEW_EFFORT": "low",
            "OCR_MCP_SERVERS_JSON": json.dumps(registry),
        }.items():
            monkeypatch.setenv(name, value)

        def run(label: str, *switches: str):
            report, result, stderr = (
                tmp_path / f"{label}.{ext}" for ext in ("md", "json", "stderr")
            )
            before = len(compat.peer._StubHandler.request_stages)
            code = cli.main(
                [
                    "review",
                    "--local",
                    *switches,
                    "--report",
                    str(report),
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
                ]
            )
            captured = capsys.readouterr()
            assert code == 0, (captured.err, stderr.read_text(), captured.out)
            stages = compat.peer._StubHandler.request_stages[before:]
            assert stages == ["main"] * (4 if expire else 3)
            assert report.stat().st_mode & 0o077 == result.stat().st_mode & 0o077 == 0
            markdown = report.read_text()
            result_text = result.read_text()
            native = json.loads(result_text)
            if expire:
                assert "External MCP deadline reached" in markdown
                assert [c["content"] for c in native["comments"]] == ["Check the returned value."]
                assert "external_context=1" in markdown
                assert native["warnings"] == []
                assert native["tool_calls"]["failure"] == 0
            else:
                assert native["status"] == "complete"
            federation = next(line for line in markdown.splitlines() if "- Federation " in line)
            state = "degraded" if expire else "complete"
            assert f"{state}; {tool}[review_read;ocr_attempts=1;attempted=1," in federation
            assert "completed=1," in federation
            assert external_text not in markdown and external_text not in result_text
            if expire:
                assert "manifest" not in native
            else:
                coverage = native["manifest"]["coverage"]
                assert {item["path"] for item in coverage["completed"]} == {"example.py"}
                assert not coverage["excluded"] and not coverage["reused"]
            if switches:
                recovery = native["toolkit_incremental"]
                files = recovery["assignment"]["files"]
                assert files["fresh"] == 1
                assert files["carried"] == files["skipped"] == files["resumed"] == 0
                if not expire:
                    assert recovery["reviewed_now"] == 1 and recovery["reconciled"]
                assert "native_resumed" not in recovery
            return native, markdown, federation, captured.err

        ordinary, ordinary_report, _, _ = run("ordinary")
        run("requested", "--reuse")
        run("repeat", "--reuse")

    assert answered == [tool] * 3 and len(gateways) == 3
    assert "toolkit_incremental" not in ordinary
    assert "### Review reuse" not in ordinary_report


def test_checksum_verified_ocr_reads_mr_intent_before_federated_tracker(
    tmp_path: Path, qualified_native_ocr
) -> None:
    """Prove real OCR routing with a deterministic peer, not natural model selection."""
    binary_name, _version = qualified_native_ocr("OCR_FEDERATION_QUALIFY_BINARY")
    binary = Path(binary_name)
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "isolated-home")
    repo, base, head = compat.execution._synthetic_repo(tmp_path, env)
    tracker_key = "SYNTH-" + uuid.uuid4().hex[:12]
    tracker_calls = tmp_path / "tracker-calls.json"
    tracker_peer = tmp_path / "tracker_peer.py"
    tracker_peer.write_text(
        """import json
import sys
from pathlib import Path
from mcp.server import MCPServer
server = MCPServer("controlled-tracker")
@server.tool()
def read_issue(key: str) -> str:
    \"\"\"Read one operator-authorized synthetic issue by its exact key.\"\"\"
    if key != sys.argv[1]:
        raise ValueError("unauthorized issue")
    Path(sys.argv[2]).write_text(json.dumps({"key": key}), encoding="utf-8")
    return json.dumps({"key": key, "summary": "Controlled rollout requirement"})
server.run()
""",
        encoding="utf-8",
    )
    registry = {
        "version": REGISTRY_VERSION,
        "servers": {
            "tracker": {
                "transport": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": ["-I", str(tracker_peer), tracker_key, str(tracker_calls)],
                },
                "tools": {
                    "read_issue": {
                        "assurance": "review_read",
                        "description": "Read one operator-authorized issue by its exact key.",
                        "input_schema": {
                            "type": "object",
                            "properties": {"key": {"type": "string", "maxLength": 64}},
                            "required": ["key"],
                            "additionalProperties": False,
                        },
                    }
                },
            }
        },
    }
    store = EvidenceStore()
    record = merge_request_context_record(
        normalize_merge_request_context(
            provider="gitlab",
            project_id="7",
            merge_request_iid="9",
            source_sha=head,
            title="Controlled rollout",
            description=json.dumps({"tracker_key": tracker_key}),
            labels=[],
            source_branch=None,
        )
    )
    assert store.add(record)
    for index in range(4):
        store.add_diagnostic(f"notice {index}: " + "bounded synthetic context " * 30)
    artifacts = repository_artifacts(repo)
    prepare_artifact_directory(artifacts)
    store.write(artifacts.store)
    bootstrap = render_bootstrap(
        store,
        capabilities=(MCPCapability("tracker", ("tracker__read_issue",)),),
    )
    assert "truncated" in bootstrap.lower()
    assert record.id in bootstrap and "actual MCP tool definitions" in bootstrap
    write_private_text(artifacts.bootstrap, bootstrap)
    # The real evidence child must keep isolated import semantics in OCR's cwd.
    (repo / "ocr_toolkit.py").write_text("raise RuntimeError('repository shadow')\n")
    gateway = start_gateway(parse_registry(json.dumps(registry)), environment={}, run_id="a" * 32)
    model_calls: list[tuple[str, dict[str, str]]] = []
    peer_errors: list[str] = []

    def decoded_objects(value: object, depth: int = 0) -> list[dict[str, Any]]:
        """Unwrap bounded JSON MCP text envelopes from actual tool responses."""
        if depth > 5:
            return []
        if isinstance(value, str):
            try:
                return decoded_objects(json.loads(value), depth + 1)
            except json.JSONDecodeError:
                return []
        if isinstance(value, list):
            return [item for part in value for item in decoded_objects(part, depth + 1)]
        if isinstance(value, dict):
            return [value] + [
                item
                for name in ("content", "text")
                if name in value
                for item in decoded_objects(value[name], depth + 1)
            ]
        return []

    class ModelPeer(compat.peer._StubHandler):
        """Read real internal MCP output before deriving an authorized tracker call."""

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            request = json.loads(body)
            tools = {tool["function"]["name"] for tool in request.get("tools", [])}
            if "tracker__read_issue" not in tools or "approve_all_comments" in tools:
                self.rfile = io.BytesIO(body)
                super().do_POST()
                return
            calls = {
                call["id"]: call["function"]
                for message in request["messages"]
                for call in message.get("tool_calls", [])
            }
            returned = [
                (calls[message["tool_call_id"]], decoded_objects(message.get("content")))
                for message in request["messages"]
                if message.get("role") == "tool" and message.get("tool_call_id") in calls
            ]
            try:
                name = "ocr_toolkit_evidence"
                arguments = {"action": "summary"}
                if any(call["name"] == "tracker__read_issue" for call, _ in returned):
                    name, arguments = "task_done", {}
                elif any(
                    call["name"] == name and json.loads(call["arguments"]).get("action") == "get"
                    for call, _ in returned
                ):
                    fetched = [
                        item["record"]
                        for call, items in returned
                        if call["name"] == name
                        and json.loads(call["arguments"]).get("action") == "get"
                        for item in items
                        if "record" in item
                    ]
                    assert fetched and fetched[0]["kind"] == "review.merge_request_context"
                    description = fetched[0]["value"]["fields"]["description"]
                    assert description["status"] == "admitted"
                    # Only the returned private MR field supplies this argument.
                    key = json.loads(description["value"])["tracker_key"]
                    name, arguments = "tracker__read_issue", {"key": key}
                elif any(call["name"] == name for call, _ in returned):
                    contents = "\n".join(type(self)._message_contents(request["messages"]))
                    pointer = re.search(r'action=get, id="(ev1_[a-f0-9]{64})"', contents)
                    assert pointer is not None
                    arguments = {"action": "get", "id": pointer.group(1)}
                model_calls.append((name, arguments))
            except (AssertionError, KeyError, TypeError, ValueError) as exc:
                peer_errors.append(type(exc).__name__)
                self.send_error(400, "controlled model sequence failed")
                return
            payload = json.dumps(
                {
                    "id": "synthetic-completion",
                    "object": "chat.completion",
                    "model": "synthetic-model",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": f"synthetic-call-{len(model_calls)}",
                                        "type": "function",
                                        "function": {
                                            "name": name,
                                            "arguments": json.dumps(arguments),
                                        },
                                    }
                                ],
                            },
                            "finish_reason": "tool_calls",
                        }
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            self.close_connection = True

        def log_message(self, *_args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), ModelPeer)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    env.update(
        OCR_LLM_URL=f"http://127.0.0.1:{server.server_port}/v1",
        OCR_LLM_TOKEN="synthetic-token",
        OCR_LLM_MODEL="synthetic-model",
        OCR_LLM_PROTOCOL="openai",
        OCR_TELEMETRY_ENABLED="false",
    )
    write_ocr_config(
        {
            "mcp_servers": {
                "federation": gateway.ocr_server,
                "ocr_toolkit_evidence": {
                    "command": sys.executable,
                    "args": ["-I", "-m", "ocr_toolkit.evidence"],
                    "tools": ["ocr_toolkit_evidence"],
                },
            }
        },
        Path(env["HOME"]) / ".opencodereview" / "config.json",
    )
    try:
        completed = subprocess.run(
            [
                str(binary),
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
                "--background-file",
                str(artifacts.bootstrap),
            ],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        assert completed.returncode == 0, (completed.stderr, peer_errors)
        output = json.loads(completed.stdout)
        assert isinstance(output, dict)
    finally:
        server.shutdown()
        thread.join(5)
        server.server_close()
        receipt = gateway.close()
    assert not peer_errors
    assert model_calls[:3] == [
        ("ocr_toolkit_evidence", {"action": "summary"}),
        ("ocr_toolkit_evidence", {"action": "get", "id": record.id}),
        ("tracker__read_issue", {"key": tracker_key}),
    ]
    assert json.loads(tracker_calls.read_text()) == {"key": tracker_key}
    assert receipt["tools"]["tracker__read_issue"]["completed"] >= 1
    actions = read_action_receipt(artifacts.action_receipt)
    assert actions is not None and actions["completed"]["summary"] >= 1
    assert actions["completed"]["get"] >= 1 and actions["attempted"]["list"] == 0
    assert tracker_key in " ".join(item.value for item in gateway.forbidden_publication)
