"""Exercise private normalized checkpoints and the real native continuation handoff."""

import hmac
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, local_continuation, provider_config, review_runner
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
    assert stat_mode(bridge.parent.parent) == 0o700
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


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("identity", {}),
        ("identity", {"model": "invalid\nmodel"}),
        ("identity", {"source_digest": "bad digest"}),
        ("selected", None),
        ("selected", [FIRST, FIRST]),
        ("selected", [FIRST, {**SECOND, "path": "x" * 1025}]),
        ("selected", [FIRST, {**SECOND, "unexpected": True}]),
        ("completed", []),
        ("completed", [FIRST, SECOND]),
        ("findings", None),
        ("findings", [{**FINDING, "path": SECOND["path"]}]),
        ("findings", [{**FINDING, "start_line": True}]),
        ("findings", [{**FINDING, "start_line": 2}]),
        ("findings", [{**FINDING, "content": "unsafe\x00text"}]),
        ("findings", [{**FINDING, "severity": "invalid"}]),
    ],
)
def test_authenticated_checkpoint_still_requires_valid_coverage_and_findings(
    tmp_path, capsys, field, replacement
):
    session = _prepare(tmp_path)
    session.admit(_payload(), forbidden=())
    assert session.save()
    envelope = json.loads(session.path.read_bytes())
    document = envelope["checkpoint"]
    if field == "identity" and replacement:
        document[field].update(replacement)
    else:
        document[field] = replacement
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    envelope["mac"] = hmac.digest(
        session.path.with_suffix(".key").read_bytes(), raw, "sha256"
    ).hex()
    session.path.write_text(json.dumps(envelope))
    reloaded = _prepare(tmp_path)
    assert reloaded.prior is None and not reloaded.native_session(tmp_path / "native")
    assert "checkpoint could not be verified" in capsys.readouterr().err


@pytest.mark.parametrize("problem", ["lost-key", "short-key", "open-parent", "linked-file"])
def test_retry_cannot_trust_or_overwrite_unsafe_state(tmp_path, capsys, problem):
    session = _prepare(tmp_path)
    session.admit(_payload(), forbidden=())
    assert session.save()
    key = session.path.with_suffix(".key")
    if problem == "lost-key":
        key.unlink()
    elif problem == "short-key":
        key.write_bytes(b"short")
    elif problem == "open-parent":
        session.path.parent.chmod(0o755)
    else:
        (tmp_path / "alias").hardlink_to(session.path)
    retry = _prepare(tmp_path)
    assert retry.prior is None
    assert "checkpoint could not be verified" in capsys.readouterr().err
    if problem != "lost-key":
        original = session.path.read_bytes()
        retry.admit(_payload(), forbidden=())
        assert not retry.save() and session.path.read_bytes() == original
        assert "could not be updated safely" in capsys.readouterr().err


def test_renamed_item_preserves_origin_and_limits_native_reconstruction(tmp_path, monkeypatch):
    renamed = {**FIRST, "old_path": "prior.py"}
    payload = _payload(
        findings=[{"path": "one.py", "content": "Check.", "start_line": 1, "end_line": 1}]
    )
    coverage = payload["manifest"]["coverage"]
    coverage["selected"] = [renamed, SECOND]
    coverage["completed"] = [renamed]
    session = _prepare(tmp_path)
    session.admit(payload, forbidden=())
    assert session.save()
    retry = _prepare(tmp_path)
    assert retry.prior.reusable[FIRST["item_id"]].payload() == renamed
    with pytest.raises(local_continuation.ContinuationError, match="native coverage"):
        retry.verify_native({})
    with pytest.raises(local_continuation.ContinuationError, match="native identity"):
        retry.verify_native({"manifest": {}})
    monkeypatch.setattr(local_continuation, "MAX_BYTES", 100)
    native = tmp_path / "native"
    with pytest.raises(local_continuation.ContinuationError, match="reconstruction"):
        retry.native_session(native)
    assert not list(native.rglob("*.jsonl"))
    session = _prepare(tmp_path, bootstrap="fresh")
    session.admit(payload, forbidden=())
    assert not session.pending and not session.save()


@pytest.mark.parametrize("problem", ["no-manifest", "invalid-comments", "private-model"])
def test_unqualified_partial_cannot_replace_a_prior_checkpoint(tmp_path, problem):
    initial = _prepare(tmp_path)
    initial.admit(_payload(), forbidden=())
    assert initial.save()
    before = initial.path.read_bytes()
    other = _prepare(tmp_path, bootstrap="different instructions")
    assert other.prior is None
    payload = _payload()
    if problem == "no-manifest":
        payload = {"status": "success"}
    elif problem == "invalid-comments":
        payload["comments"] = [None]
    other.verify_native(payload)
    other.admit(payload, forbidden=("synthetic-model",) if problem == "private-model" else ())
    assert not other.pending and not other.settled and not other.save()
    assert initial.path.read_bytes() == before and _prepare(tmp_path).prior is not None


def test_account_replacement_changes_recovery_scope_and_rejects_symlinks(tmp_path):
    assert local_continuation.operator_auth_scope(None) is None
    account = tmp_path / "accounts.json"
    account.write_bytes(b"private account")
    account.chmod(0o600)
    before = local_continuation.operator_auth_scope(tmp_path)
    original = tmp_path / "old"
    account.rename(original)
    account.write_bytes(original.read_bytes())
    account.chmod(0o600)
    assert before != local_continuation.operator_auth_scope(tmp_path)
    account.unlink()
    account.symlink_to(original)
    with pytest.raises(local_continuation.ContinuationError, match="registration changed"):
        local_continuation.operator_auth_scope(tmp_path)


def test_history_preparation_cannot_rebind_between_consumers(tmp_path):
    """Continuation and incremental history must keep the original registration."""

    account = tmp_path / "accounts.json"
    account.write_bytes(b"synthetic-original")
    account.chmod(0o600)
    state = review_runner.ReviewRunState(local=True, reuse=True)
    original = state.bind_history(tmp_path)
    assert state.bind_history(tmp_path) == original
    replacement = tmp_path / "replacement"
    replacement.write_bytes(account.read_bytes())
    replacement.chmod(0o600)
    replacement.replace(account)
    with pytest.raises(local_continuation.ContinuationError, match="registration changed"):
        state.bind_history(tmp_path)
    assert state.history_binding == (tmp_path, original)


@pytest.mark.parametrize("change", ["stable", "same", "refresh", "other", "missing", "unsafe"])
def test_history_rechecks_account_before_saving(tmp_path, change, capsys, monkeypatch):
    """Only a verified original binding may save a retry checkpoint and file history."""

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
    account = tmp_path / "accounts.json"
    account.write_bytes(b'{"registration":"synthetic-a","generation":1}')
    account.chmod(0o600)
    state = review_runner.ReviewRunState(local=True, reuse=True)
    scope = state.bind_history(tmp_path)
    checkpoint = _prepare(tmp_path, auth_scope=scope)
    checkpoint.admit(_payload(), forbidden=())
    state.continuation = checkpoint
    writes = []

    class History:
        """Record whether the incremental writer received a checkpoint digest."""

        def save(self, *, checkpoint_digest):
            """Observe only the commit boundary."""

            writes.append(checkpoint_digest)

    state.incremental_session = History()
    if change in {"same", "refresh", "other"}:
        replacement = tmp_path / "replacement"
        registration = {
            "same": account.read_bytes(),
            "refresh": b'{"registration":"synthetic-a","generation":2}',
            "other": b'{"registration":"synthetic-b","generation":2}',
        }
        replacement.write_bytes(registration[change])
        replacement.chmod(0o600)
        replacement.replace(account)
    elif change == "missing":
        account.unlink()
    elif change == "unsafe":
        account.chmod(0o644)

    saved = review_runner._save_local_history(state, 1)
    stderr = capsys.readouterr().err
    if change == "stable":
        assert saved and checkpoint.path.exists()
        assert writes == [checkpoint.pending.digest(checkpoint.scope)]
        assert "Local continuation checkpoint directory" in stderr
        assert "No new review results" not in stderr
        return
    assert not saved and not checkpoint.path.exists() and not writes
    if change in {"same", "refresh", "other"}:
        assert "registration file metadata changed" in stderr
        assert "credential refresh" in stderr and "account switch" in stderr
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
        assert not review_runner._save_local_history(state, 1)
        localized = capsys.readouterr().err
        assert "обновление авторизации" in localized and "смену аккаунта" in localized
        assert "не сохранены" in localized and not checkpoint.path.exists() and not writes
        assert str(tmp_path) not in localized and "synthetic-" not in localized
    else:
        assert "Could not verify the OCR account binding" in stderr
    assert "No new review results or checkpoints were saved" in stderr
    assert str(tmp_path) not in stderr and "synthetic-" not in stderr


def test_checkpoint_cannot_be_saved_inside_another_worktree(tmp_path):
    (tmp_path / "home" / ".git").mkdir(parents=True)
    with pytest.raises(local_continuation.ContinuationError, match="outside Git worktrees"):
        _prepare(tmp_path)


def test_local_continuation_rejects_an_operator_home_inside_checkout(tmp_path):
    checkout = tmp_path / "checkout"
    home = checkout / "home"
    home.mkdir(parents=True)
    with pytest.raises(local_continuation.ContinuationError, match="outside the checkout"):
        _prepare(tmp_path, home=home)


def test_checkpoint_isolates_git_worktrees_and_clears_only_its_owner(tmp_path):
    compat = load_script()
    home = tmp_path / "operator-home"
    environment = compat.execution._isolated_probe_environment(home)
    checkout, base, head = compat.execution._synthetic_repo(tmp_path, environment)
    parallel = tmp_path / "parallel"
    compat.execution._run(
        ["git", "worktree", "add", "--detach", str(parallel), head],
        cwd=checkout,
        env=environment,
    )
    arguments = {"home": home, "review_range": ReviewRange(base, head)}
    active = _prepare(tmp_path, checkout=checkout, **arguments)
    active.admit(_payload(), forbidden=())
    assert active.save()

    other = _prepare(tmp_path, checkout=parallel, **arguments)
    assert other.path.parent != active.path.parent
    assert other.prior is None
    other.admit(_payload(), forbidden=())
    assert other.save()

    # A different branch name at the exact same endpoints shares this worktree's checkpoint.
    compat.execution._run(["git", "switch", "-c", "another"], cwd=checkout, env=environment)
    assert _prepare(tmp_path, checkout=checkout, **arguments).prior is not None
    changed = _prepare(tmp_path, checkout=checkout, home=home, review_range=ReviewRange(base, base))
    assert changed.path == active.path and changed.prior is None
    changed.admit(_payload(status="complete"), forbidden=())
    assert not changed.save() and not active.path.exists()
    assert _prepare(tmp_path, checkout=parallel, **arguments).prior is not None

    active.admit(_payload(), forbidden=())
    assert active.save()
    shutil.rmtree(active.path.parent)
    assert not active.path.parent.exists()
    assert _prepare(tmp_path, checkout=parallel, **arguments).prior is not None


@pytest.mark.parametrize("legacy", (False, True))
def test_rejected_private_debug_destination_is_not_created(
    tmp_path, monkeypatch, capsys, isolated_review_workspace, legacy
):
    subprocess.run(["git", "init", "-q"], check=True)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    if legacy:
        debug = Path.cwd() / ".review-context" / "incremental.json" / "debug"
    else:
        debug = home / ".ocr-toolkit-state" / "continuation" / "debug"
    assert (
        cli.main(
            [
                "review",
                "--local",
                "--result",
                str(tmp_path / "result.json"),
                "--stderr",
                str(tmp_path / "stderr"),
                "--debug-dir",
                str(debug),
                "--",
                "--from",
                "base",
                "--to",
                "head",
            ]
        )
        == 2
    )
    assert "local outputs must be" in capsys.readouterr().err
    assert not debug.exists()


@pytest.mark.parametrize("change_rules", [False, True])
def test_native_local_continuation_reuses_three_and_requests_fourteen(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    change_rules,
    check_darwin_recovery_launches,
    checkpoint_output,
):
    _native_partial_retry(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        "rules" if change_rules else "same",
        check_darwin_recovery_launches,
    )
    if not os.environ.get("OCR_QUALIFY_CANDIDATE"):
        expected = 0 if change_rules else 3
        assert "OCR file checkpoints: selected=17 done=3 reused=0 failed=14" in checkpoint_output
        assert checkpoint_output[-1:] == [
            f"OCR file checkpoints: selected=17 done={17 - expected} reused={expected} failed=0"
        ]


def test_native_reuse_retries_unfinished_work_after_an_edit(
    tmp_path, monkeypatch, capsys, qualified_native_ocr, check_darwin_recovery_launches
):
    _native_partial_retry(
        tmp_path,
        monkeypatch,
        capsys,
        qualified_native_ocr,
        "edited",
        check_darwin_recovery_launches,
    )


def _native_partial_retry(
    tmp_path,
    monkeypatch,
    capsys,
    qualified_native_ocr,
    retry,
    check_darwin_recovery_launches,
):
    """The selected provider peer sees the actual native per-item requests."""

    qualifying_candidate = bool(os.environ.get("OCR_QUALIFY_CANDIDATE"))
    change_rules = retry == "rules"
    if qualifying_candidate and retry == "edited":
        pytest.skip("combined changed-head recovery uses the promoted file-reuse asset")
    binary, _version = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_continuation"
    )
    compat = load_script()
    home = tmp_path / "home"
    environment = compat.execution._isolated_probe_environment(home)
    if sys.platform == "darwin":
        installed = Path(binary).resolve(strict=True)
        bin_dir = installed.parent
        assert installed.name == "ocr", "qualify the installed macOS OCR at its normal path"
    else:
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        installed = bin_dir / "ocr"
        shutil.copyfile(binary, installed)
        installed.chmod(0o700)
    environment["PATH"] = f"{bin_dir}{os.pathsep}{environment['PATH']}"
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_", "CI_")):
            monkeypatch.delenv(name)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    paths = {f"module_{index:02}.py" for index in range(17)}
    succeeds = set(sorted(paths)[:3])
    baseline = "".join(f"value_{index} = 1\n" for index in range(20))
    if not qualifying_candidate:
        # Without reuse this changed public default recommends Analysis.
        baseline += "def invoke(limit=1): return limit\n"
    changed = baseline.replace("= 1", "= 2").replace("limit=1", "limit=2")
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
        if qualifying_candidate:
            # Candidate promotion qualifies the native handoffs independently.
            code = review_runner.run_evidence_review(
                result,
                stderr,
                ["--from", base, "--to", head, "--concurrency", "2", "--no-filter"],
                local=True,
                continue_local=True,
                report_path=report,
            )
            return code, result, report
        code = cli.main(
            [
                "local",
                "range",
                base,
                head,
                "--reuse",
                *(
                    ["--analysis=auto", "--analysis-max-tokens-budget", "100"]
                    if label == "retry"
                    else []
                ),
                *(["--analysis=advice"] if label == "changed-head" else []),
                "--result",
                str(result),
                "--stderr",
                str(stderr),
                "--report",
                str(report),
                "--",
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
        initial_run = json.loads(result.read_text())["manifest"]["run_id"]
        assert "selected 17; completed 3; reused 0; failed 14" in report.read_text()
        assert "http-rate-limited" in initial.err
        if not qualifying_candidate:
            assert "repeat the same command with --reuse" in initial.err
            assert f"Local report saved to {str(report)!r}" in initial.err
        assert Peer.seen == paths
        [checkpoint] = list(
            (home / ".ocr-toolkit-state" / "continuation").glob("*/checkpoint.json")
        )
        assert f"Local continuation checkpoint directory: {str(checkpoint.parent)!a}" in initial.err
        document = json.loads(checkpoint.read_text())["checkpoint"]
        assert {value["path"] for value in document["completed"]} == succeeds
        assert {value["path"] for value in document["findings"]} == succeeds
        assert "Synthetic private reasoning." not in checkpoint.read_text()
        assert not (home / ".opencodereview").exists()
        Peer.seen.clear()
        Peer.limited = False
        if retry == "edited":
            (repo / first).write_text(changed + "# follow-up\n")
            compat.execution._run(
                ["git", "commit", "-am", "edit completed file"], cwd=repo, env=environment
            )
            head = compat.execution._run(
                ["git", "rev-parse", "HEAD"], cwd=repo, env=environment
            ).strip()
            with check_darwin_recovery_launches():
                code, result, report = run("changed-head")
            assert code == 0
            payload = json.loads(result.read_text())
            assert payload["toolkit_analysis_advice"]["mode"] == "advice"
            assert "toolkit_analysis" not in payload
            expected_skips = succeeds - {first}
            assert Peer.seen == paths - expected_skips
            assert {
                item["path"] for item in payload["manifest"]["coverage"]["completed"]
            } == Peer.seen
            assert {
                item["path"]: item["source_run"]
                for item in payload["toolkit_incremental"]["skipped_files"]
            } == dict.fromkeys(expected_skips, initial_run)
            assert all(item["path"] not in expected_skips for item in payload["comments"])
            return
        if change_rules:
            rules = repo / ".opencodereview" / "rule.json"
            rules.parent.mkdir()
            rules.write_text('{"exclude":["unused-example.py"]}')
        if not qualifying_candidate:
            snapshot = checkpoint.read_bytes()
            assert (
                cli.main(
                    [
                        "local",
                        "range",
                        base,
                        head,
                        "--reuse",
                        "--preview=json",
                        "--analysis=auto",
                        "--analysis-max-tokens-budget",
                        "100",
                        "--",
                        "--concurrency",
                        "2",
                        "--no-filter",
                    ]
                )
                == 0
            )
            estimate = json.loads(capsys.readouterr().out)
            assert estimate["decision"] == ("full" if change_rules else "resume")
            assert estimate["files"]["resumed"] == (0 if change_rules else 3)
            assert estimate["files"]["fresh"] == (17 if change_rules else 14)
            assert not estimate["analysis"]["enabled"]
            assert checkpoint.read_bytes() == snapshot and not Peer.seen
        observed_executables = []
        preview = review_runner._qualify_review_background

        def replace_installed_after_preview(*args, **kwargs):
            qualified = preview(*args, **kwargs)
            observed_executables.append(Path(kwargs["ocr_binary"]))
            if sys.platform != "darwin":
                replacement = bin_dir / "replacement"
                replacement.write_text("#!/bin/sh\nexit 97\n")
                replacement.chmod(0o700)
                replacement.replace(installed)
            return qualified

        with monkeypatch.context() as patch:
            if not change_rules:
                patch.setattr(
                    review_runner, "_qualify_review_background", replace_installed_after_preview
                )
            with check_darwin_recovery_launches(resume=not change_rules):
                code, result, report = run("retry")
        retried = capsys.readouterr()
        assert code == 0, retried.err
        expected = set() if change_rules else succeeds
        payload = json.loads(result.read_text())
        if not qualifying_candidate:
            assert payload["toolkit_analysis_advice"]["mode"] == "auto"
            assert payload["toolkit_analysis_advice"]["decision"] == "recommend"
            assert payload["toolkit_analysis_advice"]["reuse_requested"]
            assert "Automatic Analysis skipped." in report.read_text()
            assert "toolkit_analysis" not in payload
        actual_reused = {item["path"] for item in payload["manifest"]["coverage"]["reused"]}
        if (
            qualifying_candidate
            and payload["status"] == "complete"
            and actual_reused == (succeeds if change_rules else set())
            and Peer.seen == paths - actual_reused
        ):
            pytest.xfail(compat.settings.UNSUPPORTED_LOCAL_HANDOFF + "local_review_continuation")
        assert (
            f"selected 17; completed {17 - len(expected)}; reused {len(expected)}; failed 0"
            in report.read_text()
        )
        assert Peer.seen == paths - expected
        if not qualifying_candidate:
            counts = payload["toolkit_incremental"]
            assert counts["assignment"]["files"] == estimate["files"]
            assert counts["reconciled"] is True
            assert counts["reviewed_now"] + counts.get("native_resumed", 0) == 17
        if change_rules and not qualifying_candidate:
            assert payload["toolkit_incremental"]["not_reviewed_again"] == 0
            assert not payload["manifest"].get("parent_run_id")
        elif not change_rules and not qualifying_candidate:
            assert {
                item["source_run"]
                for item in payload["toolkit_incremental"]["native_resumed_files"]
            } == {initial_run}
        assert {finding["path"] for finding in payload["comments"]} == paths
        assert actual_reused == expected
        if not change_rules and sys.platform == "darwin":
            assert observed_executables == [installed]
        elif not change_rules:
            [staged] = observed_executables
            assert staged != installed
            assert not staged.exists()
            assert installed.read_text() == "#!/bin/sh\nexit 97\n"
        assert not checkpoint.exists()
        assert not (home / ".opencodereview").exists()
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
