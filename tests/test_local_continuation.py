"""Exercise private normalized checkpoints and the real native continuation handoff."""

import hmac
import http.server
import io
import json
import os
import threading
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, local_continuation, provider_config
from ocr_toolkit.review_range import ReviewRange
from tests.test_ocr_compat import load_script

RANGE = ReviewRange("a" * 40, "b" * 40)
FIRST = {"path": "one.py", "item_id": "1" * 64, "fingerprint": "a" * 64}
SECOND = {"path": "two.py", "item_id": "2" * 64, "fingerprint": "b" * 64}
FINDING = {
    "path": "one.py",
    "content": "Preserve the return contract.",
    "start_line": 1,
    "end_line": 1,
    "category": "maintainability",
    "severity": "low",
}


def _payload(*, status="partial", findings=None):
    completed = [FIRST, SECOND] if status == "complete" else [FIRST]
    failed = [] if status == "complete" else [{**SECOND, "classification": "provider"}]
    return {
        "status": status,
        "manifest": {
            "operation": "review",
            "schema_version": "ocr.run-manifest/v1",
            "terminal_state": status,
            "input": {"source_artifact_sha256": "e" * 64},
            "repository": {},
            "execution": {
                "ocr_version": "v1.14.5",
                "rule_config_sha256": "f" * 64,
                "model": "synthetic-model",
            },
            "coverage": {
                "selected": [FIRST, SECOND],
                "completed": completed,
                "reused": [],
                "failed": failed,
                "waived": [],
            },
        },
        "comments": [FINDING] if findings is None else findings,
    }


def _prepare(tmp_path, **changes):
    for name in ("home", "checkout"):
        (tmp_path / name).mkdir(exist_ok=True)
    return local_continuation.Continuation.prepare(
        **{
            "home": tmp_path / "home",
            "checkout": tmp_path / "checkout",
            "review_range": RANGE,
            "native_version": "1.14.5",
            "args": [],
            "bootstrap": "Synthetic bootstrap",
            "runtime": {"llm": {"auth_token": "synthetic-placeholder"}},
            "auth_scope": None,
            "child_environment": {},
            **changes,
        }
    )


def test_checkpoint_reconstructs_only_admitted_work(tmp_path, capsys):
    session = _prepare(tmp_path)
    assert not session.save()
    partial = _payload(findings=[{**FINDING, "thinking": "Private reasoning."}])
    session.admit(partial, forbidden=())
    assert session.save()
    state = session.path.read_text()
    assert "Private reasoning." not in state and "synthetic-placeholder" not in state
    assert stat_mode(session.path) == 0o600
    assert stat_mode(session.path.parent) == 0o700

    for changed_input in (
        {"bootstrap": "Another input"},
        {"auth_scope": [17]},
        {"review_range": ReviewRange(RANGE.base, "c" * 40)},
        {"native_version": "1.14.6"},
        {"runtime": {"llm": {"model": "another-model"}}},
        {"args": ["--exclude", "three.py"]},
    ):
        assert _prepare(tmp_path, **changed_input).prior is None

    reloaded = _prepare(tmp_path)
    assert reloaded.prior is not None and reloaded.prior.findings == (FINDING,)
    native_home = tmp_path / "native"
    assert reloaded.native_session(native_home)
    [bridge] = list(native_home.rglob("*.jsonl"))
    assert stat_mode(bridge) == 0o600
    start, checkpoint, end = [json.loads(line) for line in bridge.read_text().splitlines()]
    assert start["reviewMode"] == "range"
    assert checkpoint["comments"] == [FINDING]
    assert end["run_manifest"]["coverage"]["selected"] == [FIRST, SECOND]
    with pytest.raises(local_continuation.ContinuationError, match="expected continuation"):
        reloaded.verify_native(partial)
    completed = _payload(status="complete")
    completed["manifest"]["parent_run_id"] = start["sessionId"]
    coverage = completed["manifest"]["coverage"]
    coverage["completed"], coverage["reused"] = [SECOND], [FIRST]
    reloaded.verify_native(completed)
    reloaded.admit(completed, forbidden=())
    assert not reloaded.save() and not reloaded.path.exists()
    assert capsys.readouterr().err == ""


def stat_mode(path):
    return path.stat().st_mode & 0o777


@pytest.mark.parametrize(
    "problem",
    [
        "duplicate",
        "forged_fields",
        "wrong_partition",
        "edited_finding",
        "symlink",
        "wide_mode",
        "size",
    ],
)
def test_hostile_snapshot_starts_fresh(tmp_path, capsys, problem):
    session = _prepare(tmp_path)
    session.admit(_payload(), forbidden=())
    assert session.save()
    data = session.path.read_text()
    if problem == "duplicate":
        session.path.write_text(data.replace('{"completed":', '{"completed":[],"completed":', 1))
    elif problem in {"forged_fields", "wrong_partition", "edited_finding"}:
        envelope = json.loads(data)
        document = envelope["checkpoint"]
        if problem == "edited_finding":
            document["findings"][0]["content"] = "An altered finding."
        else:
            if problem == "forged_fields":
                document["findings"][0]["thinking"] = "Private reasoning"
            else:
                document["completed"][0]["fingerprint"] = "3" * 64
            raw = json.dumps(
                document, ensure_ascii=True, sort_keys=True, separators=(",", ":")
            ).encode()
            envelope["mac"] = hmac.digest(
                session.path.with_suffix(".key").read_bytes(), raw, "sha256"
            ).hex()
        session.path.write_text(json.dumps(envelope))
    elif problem == "symlink":
        target = session.path.with_suffix(".other")
        session.path.rename(target)
        session.path.symlink_to(target)
    elif problem == "wide_mode":
        session.path.chmod(0o644)
    else:
        session.path.write_bytes(b"x" * (local_continuation.MAX_BYTES + 1))
    assert _prepare(tmp_path).prior is None
    assert "checkpoint could not be verified" in capsys.readouterr().err


def test_local_continuation_rejects_an_operator_home_inside_checkout(tmp_path):
    checkout = tmp_path / "checkout"
    home = checkout / "home"
    home.mkdir(parents=True)
    with pytest.raises(local_continuation.ContinuationError, match="outside the checkout"):
        _prepare(tmp_path, home=home)


@pytest.mark.parametrize("change_rules", [False, True])
def test_native_local_continuation_reuses_three_and_requests_fourteen(
    tmp_path, monkeypatch, capsys, qualified_native_ocr, change_rules
):
    """The selected provider peer sees the actual native per-item requests."""

    binary, _version = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_continuation"
    )
    compat = load_script()
    home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(home)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ocr").symlink_to(binary)
    environment["PATH"] = f"{bin_dir}{os.pathsep}{environment['PATH']}"
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_", "CI_")):
            monkeypatch.delenv(name)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    paths = {f"module_{index:02}.py" for index in range(17)}
    succeeds = set(sorted(paths)[:3])
    baseline = "".join(f"value_{index} = 1\n" for index in range(20))
    changed = baseline.replace("= 1", "= 2")
    first, *others = sorted(paths)
    repo, base, _ = compat.execution._synthetic_repo(
        tmp_path,
        environment,
        source_path=first,
        baseline=baseline,
        changed=changed,
        context_files=dict.fromkeys(others, baseline),
    )
    for path in others:
        (repo / path).write_text(changed)
    compat.execution._run(["git", "add", *others], cwd=repo, env=environment)
    compat.execution._run(
        ["git", "commit", "-m", "change the other examples"], cwd=repo, env=environment
    )
    head = compat.execution._run(["git", "rev-parse", "HEAD"], cwd=repo, env=environment).strip()
    monkeypatch.chdir(repo)

    class Peer(compat.peer._StubHandler):
        limited = True
        seen: set[str] = set()
        request_lock = threading.Lock()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            assert 0 < length <= 2_000_000
            body = self.rfile.read(length)
            request = json.loads(body)
            tool_names = {tool["function"]["name"] for tool in request.get("tools") or ()}
            if "ocr_toolkit_evidence" in tool_names and "task_done" in tool_names:
                messages = request["messages"]
                path = self._review_path(messages)
                assert path in paths
                with self.request_lock:
                    self.seen.add(path)
                if self.limited and path not in succeeds:
                    self.send_response(429)
                    self.send_header("Content-Length", "0")
                    self.send_header("x-should-retry", "false")
                    self.end_headers()
                    return
            self.rfile = io.BytesIO(body)
            super().do_POST()

        @staticmethod
        def tool_script(request):
            messages = request["messages"]
            calls = [
                call["function"]["name"]
                for message in messages
                for call in message.get("tool_calls") or []
            ]
            if not calls:
                name, arguments = "ocr_toolkit_evidence", {"action": "summary"}
            elif "code_comment" not in calls:
                path = Peer._review_path(messages)
                name, arguments = (
                    "code_comment",
                    {
                        "comments": [
                            {
                                **FINDING,
                                "path": path,
                                "thinking": "Synthetic private reasoning.",
                                "existing_code": "value_0 = 2",
                            }
                        ]
                    },
                )
            else:
                name, arguments = "task_done", {}
            return {"name": name, "arguments": json.dumps(arguments)}, f"local-{len(calls)}"

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    local_url = f"http://127.0.0.1:{server.server_port}/v1"
    original_url_parser = provider_config._parse_https_url

    def loopback_only(value, option):
        return urlsplit(value) if value == local_url else original_url_parser(value, option)

    monkeypatch.setattr(provider_config, "_parse_https_url", loopback_only)
    for name, value in {
        "OCR_LLM_URL": local_url,
        "OCR_LLM_MODEL": "synthetic-model",
        "OCR_LLM_TOKEN": "synthetic-token",
        "OCR_LLM_PROTOCOL": "openai",
        "OCR_TELEMETRY_ENABLED": "false",
    }.items():
        monkeypatch.setenv(name, value)

    def run(label):
        result, stderr, report = (tmp_path / f"{label}.{ext}" for ext in ("json", "stderr", "md"))
        code = cli.main(
            [
                "review",
                "--local",
                "--continue-local",
                "--result",
                str(result),
                "--stderr",
                str(stderr),
                "--report",
                str(report),
                "--",
                "--from",
                base,
                "--to",
                head,
                "--concurrency",
                "2",
                "--no-filter",
            ]
        )
        return code, result, report

    try:
        code, result, report = run("initial")
        initial = capsys.readouterr()
        assert code == 1, initial.err
        assert "selected 17; completed 3; reused 0; failed 14" in report.read_text()
        assert "--continue-local" in initial.err and "http-rate-limited" in initial.err
        assert Peer.seen == paths
        [checkpoint] = list((home / ".ocr-toolkit-state" / "continuation").glob("*.json"))
        document = json.loads(checkpoint.read_text())["checkpoint"]
        assert {value["path"] for value in document["completed"]} == succeeds
        assert {value["path"] for value in document["findings"]} == succeeds
        assert "Synthetic private reasoning." not in checkpoint.read_text()
        assert not (home / ".opencodereview").exists()
        Peer.seen.clear()
        Peer.limited = False
        if change_rules:
            rules = repo / ".opencodereview" / "rule.json"
            rules.parent.mkdir()
            rules.write_text('{"exclude":["unused-example.py"]}')
        code, result, report = run("retry")
        retried = capsys.readouterr()
        assert code == 0, retried.err
        expected = set() if change_rules else succeeds
        assert (
            f"selected 17; completed {17 - len(expected)}; reused {len(expected)}; failed 0"
            in report.read_text()
        )
        assert Peer.seen == paths - expected
        if change_rules:
            assert "Local continuation inputs changed. Starting a full review." in retried.err
        payload = json.loads(result.read_text())
        assert {finding["path"] for finding in payload["comments"]} == paths
        assert {item["path"] for item in payload["manifest"]["coverage"]["reused"]} == expected
        assert not checkpoint.exists()
        assert not (home / ".opencodereview").exists()
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
