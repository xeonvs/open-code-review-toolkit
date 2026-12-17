"""Cross installed CLI, immutable Git and real stdio MCP with a synthetic OCR peer."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
from itertools import chain, product
from pathlib import Path
from typing import Any


def pipe_progress_supported() -> bool:
    """Probe the actual procfs reopen capability independently of the observer."""
    if sys.platform != "linux":
        return False
    reader, writer = os.pipe()
    try:
        duplicate = os.open(f"/proc/self/fd/{writer}", os.O_WRONLY | os.O_NONBLOCK)
        os.close(duplicate)
    except OSError:
        return False
    finally:
        os.close(reader)
        os.close(writer)
    return True


def rpc(process: subprocess.Popen[str], request: dict[str, Any]) -> dict[str, Any]:
    """Exchange a single request with the real installed evidence server."""

    assert process.stdin is not None and process.stdout is not None
    process.stdin.write(json.dumps(request) + "\n")
    process.stdin.flush()
    response = json.loads(process.stdout.readline())
    assert response.get("id") == request["id"] and "error" not in response, response
    return response["result"]


def peer(mode: str) -> int:
    """Stand in for OCR only; evidence and action attribution remain real."""

    if "--version" in sys.argv:
        from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION

        print(f"open-code-review {RECOMMENDED_OCR_VERSION}")
        return 0
    if "--preview" in sys.argv:
        return 0
    config = json.loads((Path.home() / ".opencodereview" / "config.json").read_text())
    assert config["llm"]["extra_body"]["reasoning_effort"] == "none"
    server = config["mcp_servers"]["ocr_toolkit_evidence"]
    if mode != "forged":
        process = subprocess.Popen(
            [server["command"], *server["args"]],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            rpc(
                process,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {"name": "synthetic-review-peer", "version": "1"},
                    },
                },
            )
            registry = rpc(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            assert "ocr_toolkit_evidence" in {tool["name"] for tool in registry["tools"]}
            summary = rpc(
                process,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "ocr_toolkit_evidence", "arguments": {"action": "summary"}},
                },
            )
            assert summary.get("isError") is not True
            if mode.startswith("diagram-"):
                facts = json.loads(summary["content"][0]["text"])
                reference = [{"path": "app.py", "start_line": 1, "end_line": 1}]
                graph = (
                    {
                        "kind": "flowchart",
                        "nodes": [
                            {
                                "id": "read",
                                "kind": "step",
                                "label": "Read request",
                                "references": reference,
                            }
                        ],
                        "edges": [],
                    }
                    if mode == "diagram-flow"
                    else {
                        "kind": "sequence",
                        "participants": [{"id": "api", "label": "API", "references": reference}],
                        "steps": [
                            {
                                "kind": "message",
                                "source": "api",
                                "target": "api",
                                "message_type": "call",
                                "label": "Read request",
                                "references": reference,
                            }
                        ],
                    }
                )
                output = rpc(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {
                            "name": "ocr_toolkit_review_diagram",
                            "arguments": {
                                "state": "generated",
                                "base_sha": facts["base"],
                                "head_sha": facts["head"],
                                "diagram": graph,
                            },
                        },
                    },
                )
                assert output.get("isError") is not True
                assert json.loads(output["content"][0]["text"]) == {"state": "received"}
        finally:
            process.communicate(timeout=10)
            assert process.returncode == 0
    external = config["mcp_servers"]["ocr_toolkit_federation"]
    process = subprocess.Popen(
        [external["command"], *external["args"]],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        rpc(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "synthetic-review-peer", "version": "1"},
                },
            },
        )
        registry = rpc(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert "synthetic_context__echo" in {tool["name"] for tool in registry["tools"]}
        response = rpc(
            process,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "synthetic_context__echo",
                    "arguments": {"text": "Synthetic context."},
                },
            },
        )
        assert response.get("isError") is not True, response
        assert response["content"] == [{"type": "text", "text": "Synthetic context."}]
    finally:
        process.communicate(timeout=10)
        assert process.returncode == 0
    payload = {
        "status": {
            "warning": "completed_with_warnings",
            "partial": "completed_with_errors",
            "budget": "budget_exceeded",
        }.get(mode, "success"),
        "comments": []
        if mode in {"clean", "warning"}
        else [
            {"path": "app.py", "line": 1, "content": "Check the boundary."},
            *(
                [
                    {
                        "path": "app.py",
                        "line": 1,
                        "content": "Contact synthetic@example.invalid",
                    }
                ]
                if mode == "filtered"
                else []
            ),
        ],
        "warnings": ["Some context was unavailable."] if mode == "warning" else [],
        "summary": {"budget_exceeded": mode == "budget"},
        "tool_calls": {
            "total": 3 if mode.startswith("diagram-") else 2,
            "by_tool": {
                "ocr_toolkit_evidence": 1,
                "synthetic_context__echo": 1,
                **({"ocr_toolkit_review_diagram": 1} if mode.startswith("diagram-") else {}),
            },
        },
    }
    if mode.startswith("diagram-"):
        base, head = facts["base"], facts["head"]
        payload.update(
            status="complete",
            manifest={
                "schema_version": "ocr.run-manifest/v1",
                "operation": "review",
                "terminal_state": "complete",
                "input": {
                    "mode": "range",
                    "requested_from": base,
                    "requested_head": head,
                    "resolved_base": base,
                    "resolved_head": head,
                    "exact_range": f"{base}..{head}",
                },
                "coverage": {
                    "selected": [{"item_id": "app.py"}],
                    "completed": [{"item_id": "app.py"}],
                    "reused": [],
                    "failed": [],
                    "waived": [],
                },
            },
        )
    print(json.dumps(payload))
    if mode == "process-signaled":
        sys.stdout.flush()
        os.kill(os.getpid(), signal.SIGTERM)
    if mode == "parent-signaled":
        sys.stdout.flush()
        os.kill(os.getppid(), signal.SIGTERM)
    return 2 if mode == "process-failed" else 0


def external_server() -> int:
    """Serve one optional operator-owned synthetic context tool over stdio."""

    for line in sys.stdin:
        request = json.loads(line)
        if request["method"] == "notifications/initialized":
            continue
        if request["method"] == "server/discover":
            response = {
                "jsonrpc": "2.0",
                "id": request["id"],
                "error": {"code": -32601, "message": "unsupported"},
            }
            print(json.dumps(response), flush=True)
            continue
        if request["method"] == "initialize":
            result = {
                "protocolVersion": "2025-11-25",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "synthetic-context", "version": "1"},
            }
        elif request["method"] == "tools/list":
            result = {
                "tools": [
                    {
                        "name": "synthetic_lookup",
                        "description": "Return synthetic review context.",
                        "inputSchema": {"type": "object", "additionalProperties": False},
                    }
                ]
            }
        else:
            assert request["method"] == "tools/call"
            assert request["params"] == {"name": "synthetic_lookup", "arguments": {}}
            result = {"content": [{"type": "text", "text": "Synthetic context."}]}
        print(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": request["id"],
                    "result": result,
                }
            ),
            flush=True,
        )
    return 0


def main(root: Path, cli: Path) -> int:
    """Exercise admission and forged-usage rejection without a live model call."""

    root.mkdir(mode=0o700)
    repository = root / "repository"
    repository.mkdir()
    binary_directory = root / "bin"
    binary_directory.mkdir()
    git = shutil.which("git")
    assert git is not None

    def git_run(*args: str) -> str:
        return subprocess.run(
            [git, *args], cwd=repository, check=True, capture_output=True, text=True, timeout=20
        ).stdout.strip()

    git_run("init", "-q")
    git_run("config", "user.name", "Synthetic")
    git_run("config", "user.email", "synthetic@example.invalid")
    shadow = repository / "ocr_toolkit"
    shadow.mkdir()
    (shadow / "__init__.py").write_text("raise RuntimeError('repository shadow imported')\n")
    (repository / "app.py").write_text("VALUE = 1\n")
    git_run("add", "app.py", "ocr_toolkit/__init__.py")
    git_run("-c", "commit.gpgsign=false", "commit", "-qm", "base")
    (repository / "app.py").write_text("VALUE = 2\n")
    git_run("-c", "commit.gpgsign=false", "commit", "-qam", "head")
    head = git_run("rev-parse", "HEAD")
    environment = {
        **os.environ,
        "HOME": str(root / "operator-home"),
        "PATH": os.pathsep.join((str(binary_directory), os.environ["PATH"])),
        "CI": "true",
        "GITHUB_ACTIONS": "true",
        "CI_PROJECT_ID": "41",
        "CI_MERGE_REQUEST_IID": "12",
        "CI_API_V4_URL": "https://forge.example.invalid/api/v4",
        "OCR_LLM_MODEL": "openai/synthetic-model",
        "OCR_LLM_PROTOCOL": "openai",
        "OCR_LLM_REASONING_EFFORT": "none",
        "OCR_REVIEW_LANGUAGE": "English (UK)",
        "OCR_LLM_TOKEN": "synthetic-provider-token",
        "OCR_LLM_URL": "https://provider.example.invalid/v1",
        "OCR_MCP_SERVERS_JSON": json.dumps(
            {
                "version": 3,
                "servers": {
                    "synthetic_context": {
                        "transport": {
                            "type": "stdio",
                            "command": sys.executable,
                            "args": [
                                "-I",
                                str(Path(__file__).parents[1] / "federation" / "sdk_peer.py"),
                            ],
                        },
                        "tools": {
                            "echo": {
                                "assurance": "advisory",
                                "description": "Echo one operator-authorized synthetic value.",
                                "input_schema": {
                                    "type": "object",
                                    "properties": {
                                        "text": {"type": "string"},
                                        "delay": {"type": "number"},
                                    },
                                    "required": ["text"],
                                    "additionalProperties": False,
                                },
                            }
                        },
                    }
                },
            }
        ),
    }
    baselines: dict[str, tuple[int, str, bytes | None]] = {}
    for mode, (debug, progress) in chain(
        product(
            (
                "verified",
                "clean",
                "warning",
                "partial",
                "budget",
                "forged",
                "filtered",
                "process-failed",
                "process-signaled",
                "parent-signaled",
            ),
            ((False, False), (False, True), (True, False), (True, True)),
        ),
        (("diagram-flow", (False, False)), ("diagram-sequence", (False, False))),
    ):
        launcher = binary_directory / "ocr"
        launcher.write_text(
            "#!/bin/sh\nexec "
            + " ".join(
                shlex.quote(value) for value in (sys.executable, "-I", __file__, "--peer", mode)
            )
            + ' "$@"\n'
        )
        launcher.chmod(0o700)
        scenario = mode + ("-debug" if debug else "") + ("-progress" if progress else "")
        print(f"installed-local-review: start {scenario}", file=sys.stderr, flush=True)
        result = root / f"{scenario}.json"
        stderr = root / f"{scenario}.stderr"
        debug_directory = root / f"{scenario}-bundle"
        completed = subprocess.run(
            [
                str(cli),
                "review",
                "--local",
                "--result",
                str(result),
                "--stderr",
                str(stderr),
                *(["--debug-dir", str(debug_directory)] if debug else []),
                "--",
                "--commit",
                head,
            ],
            cwd=repository,
            env={
                **environment,
                "OCR_REVIEW_PROGRESS": str(progress).lower(),
                "OCR_REVIEW_DIAGRAM_MODE": "local" if mode.startswith("diagram-") else "on",
            },
            capture_output=True,
            text=True,
            timeout=45,
        )
        if mode not in {"forged", "process-failed", "process-signaled", "parent-signaled"}:
            assert completed.returncode == 0, completed.stderr
            payload = json.loads(result.read_text())
            assert "_ocr_toolkit" not in payload
            assert ("Check the boundary." in completed.stdout) == (mode not in {"clean", "warning"})
            assert "ocr_toolkit_evidence" in completed.stdout
            assert "synthetic_context" in completed.stdout
            assert head in completed.stdout
            assert result.stat().st_mode & 0o777 == 0o600
            if mode.startswith("diagram-"):
                assert "Change diagram: `generated`" in completed.stdout
                assert "```mermaid" in completed.stdout
                assert "Text equivalent:" not in completed.stdout
                assert payload["manifest"]["input"]["resolved_head"] == head
        else:
            assert completed.returncode == (
                256 - signal.SIGTERM if mode == "process-signaled" else 2
            ), completed.stderr
            assert "Review failed" in completed.stdout
            stage = "mcp-use" if mode == "forged" else "subprocess"
            assert f"Stopped at: `{stage}`" in completed.stdout
            assert "Check the boundary." not in completed.stdout
            if mode == "forged":
                assert not result.exists()
        assert "Traceback" not in completed.stderr
        progress_lines = [
            line for line in completed.stderr.splitlines() if line.startswith("OCR progress:")
        ]
        # capture_output supplies the same blocking pipe as a Linux job log.
        if progress and pipe_progress_supported():
            assert progress_lines
            assert progress_lines[0].startswith("OCR progress: phase=configuration elapsed=")
            assert any(
                "phase=subprocess" in line and "task=review" in line for line in progress_lines
            )
        else:
            assert not progress_lines
        assert len(progress_lines) <= 120
        assert "synthetic@example.invalid" not in "\n".join(progress_lines)
        assert "OCR progress:" not in stderr.read_text()
        assert "OCR progress:" not in completed.stdout
        markdown = Path(str(result) + ".md")
        assert markdown.read_text() == completed.stdout
        assert markdown.stat().st_mode & 0o777 == 0o600
        observed = (
            completed.returncode,
            completed.stdout,
            result.read_bytes() if result.exists() else None,
        )
        if not debug and not progress:
            baselines[mode] = observed
        else:
            assert observed == baselines[mode]
        if debug:
            journal_text = (debug_directory / "journal.json").read_text()
            journal = json.loads(journal_text)
            assert journal["schema_version"] == "ocr.toolkit-debug/v3"
            assert journal["complete"] is True
            assert journal["phases"]["configuration"]["facts"]["llm_protocol"] == "openai"
            assert journal["phases"]["configuration"]["facts"]["language"] == "English (UK)"
            assert journal["phases"]["configuration"]["facts"]["reasoning_effort"] == "none"
            assert journal["phases"]["cleanup"]["status"] == "passed"
            assert journal["phases"]["reporting"]["status"] == "passed"
            assert (debug_directory / "summary.md").read_text() == completed.stdout
            assert (debug_directory / "bootstrap.md").is_file()
            assert journal["artifacts"]["evidence.json"]["status"] == "passed"
            assert json.loads((debug_directory / "evidence.json").read_text())
            # This synthetic native peer does not create session history. Its
            # missing diagnostic trace must preserve normal/debug parity.
            assert journal["artifacts"]["native-trace.jsonl"]["status"] == "missing"
            if mode in {"forged", "process-failed", "process-signaled", "parent-signaled"}:
                stage = "mcp-use" if mode == "forged" else "subprocess"
                assert journal["phases"][stage]["status"] == "failed"
                assert journal["phases"]["dlp"]["status"] == "not-run"
                assert not (debug_directory / "safe-result.json").exists()
            else:
                assert (debug_directory / "safe-result.json").read_bytes() == result.read_bytes()
                assert journal["phases"]["mcp-use"]["status"] == "passed"
                assert journal["phases"]["result-validation"]["status"] == "passed"
            if mode == "filtered":
                assert (
                    "synthetic@example.invalid" in (debug_directory / "raw-result.json").read_text()
                )
                assert "synthetic@example.invalid" not in completed.stdout + journal_text
                assert journal["phases"]["dlp"]["status"] == "degraded"
                assert "omit-finding" in {item["action"] for item in journal["dlp_decisions"]}
            assert {item.name for item in debug_directory.iterdir()} <= {
                "raw-result.json",
                "raw-stderr.log",
                "safe-result.json",
                "summary.md",
                "bootstrap.md",
                "diagram.json",
                "native-trace.jsonl",
                "journal.json",
                "evidence.json",
                "context.json",
                "policy-rules.json",
                "evidence-actions.json",
            }
            assert debug_directory.stat().st_mode & 0o777 == 0o700
            assert all(item.stat().st_mode & 0o777 == 0o600 for item in debug_directory.iterdir())
        artifact_directory = repository / ".git" / "ocr-toolkit"
        assert {file.name for file in artifact_directory.iterdir()} == {".review-run.lock"}
        assert not (repository / ".review-context").exists()
        print(f"installed-local-review: complete {scenario}", file=sys.stderr, flush=True)
    print(
        json.dumps(
            {
                "verified": True,
                "forged_usage_rejected": True,
                "ci_identity_ignored": True,
                "debug_parity": True,
                "progress_parity": True,
                "diagrams": True,
            }
        )
    )
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "--external":
        raise SystemExit(external_server())
    if sys.argv[1] == "--peer":
        raise SystemExit(peer(sys.argv[2]))
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
