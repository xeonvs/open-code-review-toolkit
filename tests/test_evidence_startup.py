"""Real server discovery, lazy data access and value-free startup diagnosis."""

import io
import json
import os
import subprocess
import sys
import time

import pytest

from ocr_toolkit import mcp_config, review_runner
from ocr_toolkit.evidence import actions, mcp, startup
from ocr_toolkit.evidence.artifacts import prepare_artifact_directory, repository_artifacts
from ocr_toolkit.result_diagnostics import evidence_start_cause, evidence_warnings
from tests.test_evidence_mcp import _store


def _frame(method, number, **params):
    return json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}) + "\n"


HELLO = _frame("initialize", 1) + _frame("tools/list", 2)
SUMMARY = _frame("tools/call", 3, name=mcp.TOOL_NAME, arguments={"action": "summary"})
WARNING = b'[ocr] WARNING: failed to start MCP server "ocr_toolkit_evidence": '


@pytest.fixture
def launch(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_config, "read_ocr_config", lambda: {})
    artifacts = repository_artifacts(tmp_path)
    prepare_artifact_directory(artifacts)
    return mcp_config.compose_mcp_servers([]), artifacts


@pytest.mark.parametrize("detached", [False, True])
def test_probe_uses_real_builtin_without_loading_stores_or_claiming_ocr_actions(
    launch, tmp_path, detached, monkeypatch
):
    _, artifacts = launch
    cwd = tmp_path
    if detached:
        cwd = tmp_path / "detached"
        cwd.mkdir()
    context = mcp_config.MCPContextConfig(str(artifacts.context_store), "a" * 32, "b" * 64)
    composition = mcp_config.compose_mcp_servers(
        [],
        context=context,
        diagram_run_id="a" * 32,
        artifact_root=str(tmp_path) if detached else "",
    )
    builtin = composition.payload[mcp_config.BUILTIN_EVIDENCE_SERVER]
    composition.payload["unrelated"] = {"command": "must-not-run"}
    original = subprocess.Popen
    launches = []

    def observe(argv, **kwargs):
        launches.append((argv, kwargs["cwd"]))
        return original(argv, **kwargs)

    monkeypatch.setattr(startup.subprocess, "Popen", observe)
    assert not artifacts.store.exists() and not artifacts.context_store.exists()
    assert 0 <= startup.verify_startup(composition, artifacts, cwd, {"PATH": ""}) < 25000
    assert launches == [([builtin["command"], *builtin["args"]], cwd)]
    assert not artifacts.action_receipt.exists() and not artifacts.action_receipt_lock.exists()
    assert not artifacts.diagram.exists()
    assert not repository_artifacts(cwd).action_receipt.exists()


def test_discovery_precedes_read_and_first_call_loads_once(tmp_path, monkeypatch):
    """Count only the serialized tool replies, independently of action proof."""
    output = io.StringIO()
    path = tmp_path / "receipt"
    reads = []
    store = _store()

    def read(_path):
        assert [json.loads(row)["id"] for row in output.getvalue().splitlines()] == [1, 2]
        facts = actions.read_receipt_snapshot(path)["startup"]
        assert facts["process_started"] == 1 and facts["store_loaded"] == 0
        reads.append(_path)
        return store

    monkeypatch.setattr(mcp.EvidenceStore, "read", read)
    ticks = iter([0, 1, 3, 100, 109, 200])
    monkeypatch.setattr(mcp.time, "monotonic_ns", lambda: next(ticks) * 1_000_000)
    source = tmp_path / "store"
    data = io.StringIO(HELLO + SUMMARY + SUMMARY + _frame("tools/list", 4))
    assert mcp.serve(source, data, output, action_receipt_path=path) == 0
    assert reads == [source]
    snapshot = actions.read_receipt_snapshot(path)
    replies = output.getvalue().split("\n")[2:4]
    assert snapshot["usage"]["tool_reply_bytes"] == sum(
        len(reply.encode("utf-8")) for reply in replies
    )
    assert snapshot["startup"] == {
        "process_started": 1,
        "store_loaded": 1,
        "tools_list_ms": 3,
        "store_ready_ms": 109,
        "store_read_ms": 9,
        "evidence-io": 0,
        "evidence-invalid": 0,
        "context-io": 0,
        "context-invalid": 0,
    }
    counts, protocol = actions.read_execution_receipt(path)
    assert protocol["tools/list"] == 2 and not protocol["closed_without_calls"]
    assert counts == actions.read_action_receipt(path)
    assert counts["completed"]["summary"] == 2
    assert set(counts) == {"attempted", "completed"}


def test_failed_reply_measurement_keeps_verified_protocol_and_counts(tmp_path, monkeypatch):
    """Keep usage unknown when its write fails after a valid evidence action."""
    write_receipt = actions._write_receipt

    def fail_usage_only(path, counts):
        """Fail only the diagnostic write after the completed tool reply."""
        if "usage" in counts:
            raise OSError("synthetic usage write failure")
        write_receipt(path, counts)

    monkeypatch.setattr(actions, "_write_receipt", fail_usage_only)
    monkeypatch.setattr(mcp.EvidenceStore, "read", lambda _: _store())
    receipt = tmp_path / "receipt"
    output = io.StringIO()
    assert (
        mcp.serve(
            tmp_path / "store", io.StringIO(HELLO + SUMMARY), output, action_receipt_path=receipt
        )
        == 0
    )
    counts, protocol = actions.read_execution_receipt(receipt)
    assert protocol is not None and counts["completed"]["summary"] == 1
    assert (
        actions.measured_tool_reply_bytes(actions.read_receipt_snapshot(receipt), protocol) is None
    )


@pytest.mark.parametrize("kind", ["evidence", "context"])
@pytest.mark.parametrize("failure", ["io", "invalid"])
def test_failed_first_read_is_closed_and_cannot_prove_use(
    tmp_path, monkeypatch, capsys, kind, failure
):
    store = tmp_path / "store"
    receipt = tmp_path / "receipt"
    _store().write(store)

    def fail(*args, **kwargs):
        raise (OSError if failure == "io" else ValueError)("private store detail")

    owner = mcp.EvidenceStore if kind == "evidence" else mcp.ContextStore
    monkeypatch.setattr(owner, "read", fail)
    output = io.StringIO()
    assert (
        mcp.serve(
            store,
            io.StringIO(HELLO + SUMMARY),
            output,
            action_receipt_path=receipt,
            context_path=tmp_path / "context",
        )
        == 2
    )
    replies = [json.loads(line) for line in output.getvalue().splitlines()]
    assert len(replies) == 2
    assert "context_get" in {item["name"] for item in replies[1]["result"]["tools"]}
    assert (
        "private store detail"
        not in output.getvalue() + receipt.read_text() + capsys.readouterr().err
    )
    facts = actions.read_receipt_snapshot(receipt)["startup"]
    assert facts[f"{kind}-{failure}"] == 1 and facts["store_loaded"] == 0
    counts, protocol = actions.read_execution_receipt(receipt)
    assert not protocol["closed_without_calls"] and not any(counts["completed"].values())


@pytest.mark.parametrize("bad", [True, -1, 1_000_000_001, "private", None])
def test_hostile_startup_data_cannot_reach_readers(tmp_path, bad):
    path = tmp_path / "receipt"
    actions.record_action(path, "sessions_started")
    payload = json.loads(path.read_text())
    payload["startup"]["tools_list_ms"] = bad
    path.write_text(json.dumps(payload))
    assert actions.read_execution_receipt(path) == (None, None)
    with pytest.raises(ValueError):
        actions.record_action(path, "summary")


@pytest.mark.parametrize(
    ("detail", "cause"),
    [
        (
            b'connect to MCP server "ocr_toolkit_evidence": context deadline exceeded',
            "init-deadline",
        ),
        (
            b'list tools from MCP server "ocr_toolkit_evidence": calling "tools/list": EOF',
            "stdout-closed",
        ),
        (b"exit status 2", "process-exited exit_code=2"),
        (b"exit status 256", "unknown"),
        (b"exit status 1 private", "unknown"),
        (b"signal: killed", "process-exited"),
        (b'calling "initialize": JSON-RPC error -32600: private', "protocol-error"),
        (b'unsupported protocol version: "private"', "protocol-error"),
        (b"private path: context deadline exceeded", "unknown"),
        (b"EOF\n" + WARNING + b"exit status 2", "unknown"),
    ],
)
def test_closed_native_cause_and_multiline_privacy(tmp_path, detail, cause):
    stderr = WARNING + detail + b"\r\nprivate continuation\n"
    assert evidence_warnings(stderr) == {"server-start-failed"}
    assert evidence_start_cause(stderr) == cause
    path = tmp_path / "stderr"
    path.write_bytes(stderr)
    assert review_runner.read_stderr_excerpt(path) == ""
    other = stderr.replace(b"ocr_toolkit_evidence", b"unrelated")
    assert not evidence_warnings(other) and evidence_start_cause(other) == "unknown"


@pytest.mark.parametrize(
    ("body", "cause"),
    [
        ("import time; time.sleep(20)", "init-deadline"),
        ("import sys; sys.stdin.readline()", "stdout-closed"),
        ("print('private invalid frame', flush=True)", "protocol-error"),
        ("print('x' * 65000, flush=True)", "protocol-error"),
        ("print('{}', flush=True)", "protocol-error"),
        ('print(\'{"jsonrpc":"2.0","id":1,"result":{}}\', flush=True)', "protocol-error"),
    ],
)
def test_failed_handshake_is_bounded_and_child_reaped(launch, tmp_path, monkeypatch, body, cause):
    composition, artifacts = launch
    original = subprocess.Popen
    children = []

    def broken_server(argv, **kwargs):
        child = original([sys.executable, "-I", "-c", body], **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(startup.subprocess, "Popen", broken_server)
    monkeypatch.setattr(startup, "HANDSHAKE_SECONDS", 0.75)
    started = time.monotonic()
    with pytest.raises(
        startup.StartupError, match=rf"^server-start-failed cause={cause} elapsed_ms=\d+$"
    ):
        startup.verify_startup(composition, artifacts, tmp_path, dict(os.environ))
    assert time.monotonic() - started < 5
    assert len(children) == 1 and children[0].poll() is not None


def test_wrong_inventory_is_rejected_and_prior_counts_are_never_removed(launch, tmp_path):
    composition, artifacts = launch
    composition.payload[mcp_config.BUILTIN_EVIDENCE_SERVER]["tools"].append("missing")
    with pytest.raises(startup.StartupError, match="protocol-error"):
        startup.verify_startup(composition, artifacts, tmp_path, {})
    assert not artifacts.action_receipt.exists() and not artifacts.action_receipt_lock.exists()
    actions.record_action(artifacts.action_receipt, "summary")
    before = artifacts.action_receipt.read_bytes()
    with pytest.raises(startup.StartupError, match="protocol-error"):
        startup.verify_startup(composition, artifacts, tmp_path, {})
    assert artifacts.action_receipt.read_bytes() == before


def test_legacy_protocol_and_multi_session_durations_remain_separate(tmp_path):
    path = tmp_path / "receipt"
    actions.record_action(path, "sessions_started")
    actions.record_action(path, "initialize")
    legacy = json.loads(path.read_text())
    legacy.pop("startup")
    legacy["schema_version"] = "ocr.evidence-action-receipt/v4"
    path.write_text(json.dumps(legacy))
    assert actions.read_execution_receipt(path)[1]["initialize"] == 1
    actions.record_action(path, "sessions_started")
    actions.record_action(path, "tools/list", elapsed_ms=110)
    actions.record_action(path, "evidence-io", read_ms=40)
    actions.record_action(path, "sessions_started")
    actions.record_action(path, "tools/list", elapsed_ms=9)
    actions.record_action(path, "store_loaded", elapsed_ms=120, read_ms=25)
    snapshot = actions.read_receipt_snapshot(path)
    assert snapshot["protocol"]["sessions_started"] == snapshot["startup"]["process_started"] == 3
    assert snapshot["startup"]["tools_list_ms"] == 110
    assert snapshot["startup"]["store_read_ms"] == 40
    assert snapshot["startup"]["store_ready_ms"] == 120
    assert snapshot["startup"]["evidence-io"] == 1
    assert snapshot["startup"]["store_loaded"] == 1
    with pytest.raises(ValueError):
        actions.record_action(path, "tools/list", elapsed_ms=-1)


def test_refuse_substitution_and_invalid_directory(launch, tmp_path):
    composition, artifacts = launch
    with pytest.raises(startup.StartupError, match="cause=unknown"):
        startup.verify_startup(composition, artifacts, tmp_path / "absent", {})
    composition.payload[mcp_config.BUILTIN_EVIDENCE_SERVER]["command"] = "/another/python"
    with pytest.raises(startup.StartupError, match="protocol-error"):
        startup.verify_startup(composition, artifacts, tmp_path, {})
    assert not artifacts.action_receipt.exists()


def test_interrupted_probe_cannot_count_as_no_model_use(launch, tmp_path, monkeypatch):
    composition, artifacts = launch
    monkeypatch.setattr(startup, "read_execution_receipt", lambda _: (None, None))
    with pytest.raises(startup.StartupError, match="protocol-error"):
        startup.verify_startup(composition, artifacts, tmp_path, {})
    assert not artifacts.action_receipt.exists() and not artifacts.action_receipt_lock.exists()


def test_real_probe_exit_status_is_distinct_from_closed_stdout(launch, tmp_path):
    composition, artifacts = launch
    composition.payload[mcp_config.BUILTIN_EVIDENCE_SERVER]["args"].append("--invalid-probe-option")
    with pytest.raises(startup.StartupError, match=r"cause=process-exited exit_code=2 elapsed_ms="):
        startup.verify_startup(composition, artifacts, tmp_path, {})
    assert not list(artifacts.directory.glob(".probe-*"))


def test_aborted_probe_reclaims_only_its_own_interrupted_write(launch, tmp_path, monkeypatch):
    composition, artifacts = launch
    other = artifacts.directory / ".evidence-actions.json.unrelated"
    other.write_text("keep")
    original = subprocess.Popen
    interrupted = []

    def interrupted_server(argv, **kwargs):
        directory = artifacts.directory / kwargs["env"][actions.PROBE_DIRECTORY_ENV]
        interrupted.append(directory)
        (directory / ".evidence-actions.json.partial").write_text("unfinished")
        return original([sys.executable, "-I", "-c", "import time; time.sleep(20)"], **kwargs)

    monkeypatch.setattr(startup.subprocess, "Popen", interrupted_server)
    monkeypatch.setattr(startup, "HANDSHAKE_SECONDS", 0.25)
    with pytest.raises(startup.StartupError, match="init-deadline"):
        startup.verify_startup(composition, artifacts, tmp_path, {})
    assert len(interrupted) == 1 and not interrupted[0].exists()
    assert other.read_text() == "keep"
    assert actions.PROBE_DIRECTORY_ENV not in review_runner._ocr_child_environment(
        {actions.PROBE_DIRECTORY_ENV: ".probe-inherited"}
    )


@pytest.mark.parametrize("missing", [True, False])
def test_real_context_error_cause_remains_distinct(tmp_path, missing):
    store = tmp_path / "store"
    _store().write(store)
    context = tmp_path / "context"
    if not missing:
        context.write_text("invalid")
        context.chmod(0o600)
    receipt = tmp_path / "receipt"
    assert (
        mcp.serve(
            store,
            io.StringIO(HELLO + SUMMARY),
            io.StringIO(),
            action_receipt_path=receipt,
            context_path=context,
        )
        == 2
    )
    facts = actions.read_receipt_snapshot(receipt)["startup"]
    assert facts["context-io"] == int(missing)
    assert facts["context-invalid"] == int(not missing)


def test_invalid_calls_do_not_load_or_terminate_missing_store_session(tmp_path):
    invalid = _frame("tools/call", True, name=mcp.TOOL_NAME)
    invalid += _frame("tools/call", 4, name="unknown")
    invalid += _frame("tools/call", 5, name="context_get")
    invalid += '{"jsonrpc":"2.0","id":6,"method":"tools/call","params":false}\n'
    output = io.StringIO()
    receipt = tmp_path / "receipt"
    assert (
        mcp.serve(
            tmp_path / "absent",
            io.StringIO(HELLO + invalid + _frame("ping", 7)),
            output,
            action_receipt_path=receipt,
        )
        == 0
    )
    replies = [json.loads(row) for row in output.getvalue().splitlines()]
    assert [row["error"]["code"] for row in replies[2:-1]] == [-32600, -32602, -32602, -32602]
    assert replies[-1]["result"] == {}
    assert actions.read_receipt_snapshot(receipt)["startup"]["evidence-io"] == 0


def test_start_warning_retains_earlier_safe_diagnostic(tmp_path):
    path = tmp_path / "stderr"
    path.write_bytes(b"Provider timed out\n" + WARNING + b"EOF\nprivate continuation\n")
    assert review_runner.read_stderr_excerpt(path) == "Provider timed out"


@pytest.mark.parametrize(
    "name", ["../other", ".probe-missing", ".probe-nested/child", ".probe-link"]
)
def test_probe_receipt_directory_cannot_escape_private_root(
    launch, tmp_path, monkeypatch, capsys, name
):
    from ocr_toolkit.evidence import __main__ as server

    _, artifacts = launch
    (artifacts.directory / ".probe-link").symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["evidence"])
    monkeypatch.setenv(actions.PROBE_DIRECTORY_ENV, name)
    with pytest.raises(SystemExit) as failure:
        server.main()
    assert failure.value.code == 2
    assert name not in capsys.readouterr().err
    assert not (tmp_path / artifacts.action_receipt.name).exists()
