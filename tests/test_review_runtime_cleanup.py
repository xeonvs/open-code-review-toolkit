"""Verify cleanup and guarded retry at the local review process boundary."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.evidence.artifacts import repository_artifacts
from tests.test_evidence_repository import git
from tests.test_review_runner import LOCAL_IDENTITY


@dataclass(frozen=True)
class _ReviewPeer:
    root: Path
    binary: Path
    base: str
    head: str
    result: Path
    stderr: Path
    report: Path
    events: Path
    home: Path
    native_home: Path

    @property
    def args(self) -> list[str]:
        return ["--from", self.base, "--to", self.head]

    def run(self, **options) -> int:
        return review_runner.run_evidence_review(
            self.result, self.stderr, self.args, local=True, report_path=self.report, **options
        )

    def invocations(self) -> list[dict]:
        return [json.loads(line) for line in self.events.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def review_peer(tmp_path, monkeypatch) -> _ReviewPeer:
    root = tmp_path / "checkout"
    root.mkdir()
    git(root, "init", "-q")
    (root / "ordinary.unknown").write_text("baseline\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    (root / "ordinary.unknown").write_text("next\n", encoding="utf-8")
    git(root, "commit", "-qam", "head")
    head = git(root, "rev-parse", "HEAD")

    home = tmp_path / "operator-home"
    native_home = tmp_path / "operator-native-home"
    for path in (home, native_home):
        path.mkdir(mode=0o700)
        (path / "untouched").write_text("operator state", encoding="utf-8")
    for name in tuple(os.environ):
        if name.startswith(("CI_", "GIT_", "OCR_")):
            monkeypatch.delenv(name)
    for name, value in {
        "HOME": str(home),
        "OCR_HOME": str(native_home),
        "OCR_LLM_URL": "https://inference.example.invalid/v1",
        "OCR_LLM_TOKEN": "synthetic-token",
        "OCR_LLM_MODEL": "synthetic-model",
        "OCR_LLM_PROTOCOL": "openai",
        "OCR_TELEMETRY_ENABLED": "false",
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(root)
    events = tmp_path / "calls.jsonl"
    binary = tmp_path / "ocr"
    binary.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "if sys.argv[1:] == ['--version']:\n"
        f"    print('ocr {review_runner.preflight.RECOMMENDED_OCR_VERSION}')\n"
        "    raise SystemExit(0)\n"
        "args = sys.argv[2:]\n"
        f"with open({str(events)!r}, 'a', encoding='utf-8') as calls:\n"
        "    print(json.dumps({'args': args, 'home': os.environ['HOME'], "
        "'native_home': os.environ.get('OCR_HOME')}), file=calls)\n"
        "if '--preview' in args:\n"
        "    excluded = '--exclude' in args\n"
        "    if excluded and os.environ.get('SYNTHETIC_OCR_PREVIEW') == 'refused':\n"
        "        print('Error: background content is 81 characters, exceeding the hard "
        "limit of 80 (aborting)', file=sys.stderr)\n"
        "        raise SystemExit(2)\n"
        "    print(os.environ.get('SYNTHETIC_OCR_FILES') or json.dumps({'files': [], 'excluded': excluded}))\n"
        "    raise SystemExit(0)\n"
        "scenario = os.environ.get('SYNTHETIC_OCR_RESUME', '')\n"
        "if '--resume' in args and scenario in {'refused', 'partial', 'other'}:\n"
        "    if scenario == 'partial':\n"
        "        print('{\"status\":')\n"
        "    print('Error: resume rejected: incompatible inputs' if scenario != 'other' "
        "else 'Error: provider unavailable', file=sys.stderr)\n"
        "    raise SystemExit(1)\n"
        "if '--background-file' in args:\n"
        "    bootstrap = Path(args[args.index('--background-file') + 1])\n"
        "    assert bootstrap.is_file()\n"
        "    bootstrap.with_name('diagram.json').write_text('{}', encoding='utf-8')\n"
        "print(json.dumps({'status': 'skipped', 'comments': [], 'warnings': [], "
        "'message': 'No supported files changed.', 'tool_calls': {'total': 0, 'by_tool': {}}}))\n",
        encoding="utf-8",
    )
    binary.chmod(0o700)
    return _ReviewPeer(
        root,
        binary,
        base,
        head,
        tmp_path / "result.json",
        tmp_path / "stderr.log",
        tmp_path / "report.md",
        events,
        home,
        native_home,
    )


@pytest.mark.parametrize("case", ["unqualified-plan", "old-patch"])
def test_direct_review_refuses_unqualified_dispatch(review_peer, monkeypatch, case):
    from ocr_toolkit import native_capabilities

    peer = review_peer
    version = review_runner.preflight.RECOMMENDED_OCR_VERSION
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")
    args = peer.args
    plan = None
    if case == "unqualified-plan":
        monkeypatch.setitem(
            native_capabilities._QUALIFIED_HANDOFFS, version, frozenset({"analysis"})
        )
        plan = "PLAN.md"
        (peer.root / plan).write_text("Compare the public interface.")
        args.append("--analysis")
        expected = "plan-qualified OCR"
    else:
        peer.binary.write_text(peer.binary.read_text().replace(version, "1.14.11"))
        expected = "unqualified Open Code Review version 1.14.11"
    with pytest.raises(review_runner.ReviewRunnerError, match=expected):
        review_runner.run_evidence_review(
            peer.result, peer.stderr, args, local=True, plan_path=plan, report_path=peer.report
        )
    assert not peer.events.exists()
    assert "Review failed" in peer.report.read_text()
    if plan:
        assert peer.result.read_bytes() == peer.stderr.read_bytes() == b""
        assert "Compare the public interface." not in peer.report.read_text()
    else:
        assert not peer.result.exists()


@pytest.mark.parametrize("failure", ["evidence", "session", "optional-diagram"])
def test_cleanup_failure_keeps_required_and_optional_ownership_distinct(
    review_peer, monkeypatch, capsys, failure
):
    peer = review_peer
    artifacts = repository_artifacts(peer.root)
    remove_artifact = review_runner.remove_private_artifact
    remove_tree = review_runner.shutil.rmtree
    injected = []

    def remove(path):
        removed = path.is_file()
        remove_artifact(path)
        if removed and (failure, path) in {
            ("evidence", artifacts.store),
            ("optional-diagram", artifacts.diagram),
        }:
            injected.append(path)
            raise OSError("synthetic artifact cleanup error")

    def remove_directory(path, *args, **kwargs):
        remove_tree(path, *args, **kwargs)
        if failure == "session" and Path(path).name.startswith("ocr-toolkit-session-"):
            injected.append(Path(path))
            raise OSError("synthetic session cleanup error")

    monkeypatch.setattr(review_runner, "remove_private_artifact", remove)
    monkeypatch.setattr(review_runner.shutil, "rmtree", remove_directory)
    peer.result.write_text("stale result", encoding="utf-8")
    if failure == "optional-diagram":
        assert peer.run() == 0
        assert json.loads(peer.result.read_text(encoding="utf-8"))["status"] == "skipped"
        assert "Stopped at" not in peer.report.read_text(encoding="utf-8")
        assert "diagram" in capsys.readouterr().err.lower()
        assert injected == [artifacts.diagram]
    else:
        with pytest.raises(review_runner.ReviewRunnerError, match="private session cleanup failed"):
            peer.run()
        assert not peer.result.exists()
        assert "Stopped at: `cleanup`." in peer.report.read_text(encoding="utf-8")
        assert len(injected) == 1
    preview, execution = peer.invocations()
    assert "--preview" in preview["args"] and "--preview" not in execution["args"]
    assert preview["home"] == execution["home"] and not Path(execution["home"]).exists()
    assert preview["native_home"] is None and execution["native_home"] is None
    assert os.environ["HOME"] == str(peer.home) and os.environ["OCR_HOME"] == str(peer.native_home)
    assert (peer.home / "untouched").read_text(encoding="utf-8") == "operator state"
    assert (peer.native_home / "untouched").read_text(encoding="utf-8") == "operator state"
    assert not artifacts.store.exists() and not artifacts.bootstrap.exists()
    assert not artifacts.diagram.exists()
    with review_runner.locked_review_run(artifacts):
        assert artifacts.review_run_lock.is_file()


@pytest.mark.parametrize("destination", ["artifact", "console", "journal"])
def test_reporting_fault_preserves_other_owner_outputs_and_releases_lock(
    review_peer, tmp_path, monkeypatch, capsys, destination
):
    peer = review_peer
    debug = tmp_path / "debug"
    if destination == "artifact":

        def fail_artifact(report, path, *_args):
            assert report.failure_stage is None and path == peer.report
            raise OSError("synthetic filesystem error")

        monkeypatch.setattr(review_runner, "publish_local_report", fail_artifact)
        with pytest.raises(review_runner.ReviewRunnerError, match="report artifact output failed"):
            peer.run(debug_dir=debug)
    elif destination == "console":

        def fail_console(report, _stream):
            assert report.failure_stage is None
            raise BrokenPipeError("synthetic closed local consumer")

        monkeypatch.setattr(review_runner, "write_local_report", fail_console)
        with pytest.raises(review_runner.ReviewRunnerError, match="local report output failed"):
            peer.run(debug_dir=debug)
    else:
        flush = review_runner.DebugBundle.flush

        def fail_final_journal(bundle, *, complete=False):
            if complete:
                raise OSError("synthetic journal write error")
            return flush(bundle, complete=complete)

        monkeypatch.setattr(review_runner.DebugBundle, "flush", fail_final_journal)
        assert peer.run(debug_dir=debug) == 0

    captured = capsys.readouterr()
    journal = json.loads((debug / "journal.json").read_text(encoding="utf-8"))
    assert journal["complete"] is (destination != "journal")
    assert json.loads(peer.result.read_text(encoding="utf-8"))["status"] == "skipped"
    assert (debug / "safe-result.json").read_bytes() == peer.result.read_bytes()
    if destination == "artifact":
        assert not peer.report.exists()
        assert "Stopped at: `reporting`." in captured.out
        assert "Stopped at: `reporting`." in (debug / "summary.md").read_text(encoding="utf-8")
    else:
        assert "Stopped at" not in peer.report.read_text(encoding="utf-8")
        assert (debug / "summary.md").read_bytes() == peer.report.read_bytes()
    if destination == "journal":
        assert "Local debug journal output failed." in captured.err
    with review_runner.locked_review_run(repository_artifacts(peer.root)):
        assert all(not Path(call["home"]).exists() for call in peer.invocations())


@pytest.mark.parametrize(
    ("scenario", "expected_code", "attempts", "clear_prior"),
    [
        ("refused", 0, [True, False], True),
        ("partial", 1, [True], False),
        ("other", 1, [True], False),
        ("accepted", 0, [True], False),
        ("checkpoint-read-error", 0, [False], True),
    ],
)
def test_continuation_only_retries_after_proved_predispatch_refusal(
    review_peer, tmp_path, monkeypatch, capsys, scenario, expected_code, attempts, clear_prior
):
    peer = review_peer
    monkeypatch.setenv("SYNTHETIC_OCR_RESUME", scenario)
    session_home = tmp_path / "session"
    session_home.mkdir(mode=0o700)
    prior = object()
    session_id = "00000000-0000-4000-8000-000000000001"

    def native_session(home):
        assert home == session_home
        if scenario == "checkpoint-read-error":
            raise OSError("checkpoint became unreadable")
        return session_id

    continuation = SimpleNamespace(prior=prior, native_session=native_session)
    state = review_runner.ReviewRunState(local=True, continuation=continuation)
    code, _preview = review_runner._run_background_qualified_review(
        peer.result,
        peer.stderr,
        peer.args,
        ocr_binary=str(peer.binary),
        session_home=session_home,
        artifacts=repository_artifacts(peer.root),
        refs=review_runner.ReviewRefs(peer.base, peer.head),
        identity=replace(LOCAL_IDENTITY, source_sha=peer.head, policy_sha=peer.base),
        state=state,
    )
    assert code == expected_code
    preview, *executions = peer.invocations()
    assert preview["args"] == [*peer.args, "--preview"]
    assert [entry["args"] for entry in executions] == [
        [*peer.args, "--resume", session_id] if resume else peer.args for resume in attempts
    ]
    assert (continuation.prior is None) is clear_prior
    assert ("Starting a full review" in capsys.readouterr().err) is clear_prior
    if expected_code == 0:
        assert json.loads(peer.result.read_text(encoding="utf-8"))["status"] == "skipped"
        assert peer.stderr.read_bytes() == b""
    else:
        assert bool(peer.result.read_bytes()) is (scenario == "partial")


@pytest.mark.parametrize("selection", ["confirmed", "mismatch", "refused", "history-failed"])
def test_reuse_model_executes_only_the_confirmed_selection(
    review_peer, tmp_path, monkeypatch, selection
):
    peer = review_peer
    session_home = tmp_path / "session"
    session_home.mkdir(mode=0o700)
    if selection == "refused":
        monkeypatch.setenv("SYNTHETIC_OCR_PREVIEW", "refused")
    narrowed = [*peer.args, "--exclude", "ordinary.unknown"]
    confirmed = []

    def select(stdout):
        assert json.loads(stdout) == {"files": [], "excluded": False}
        return narrowed

    def confirm(stdout):
        confirmed.append(json.loads(stdout))
        return selection == "confirmed"

    def begin():
        assert len(peer.invocations()) == 2  # Both previews precede the durable write.
        if selection == "history-failed":
            raise review_runner.ReuseError("could not mark assigned files unfinished")

    session = SimpleNamespace(
        diagram_observed=False,
        reason_code="reuse_no_prior",
        child_environment=dict(os.environ),
        select=select,
        confirm=confirm,
        begin_review=begin,
    )
    options = dict(
        ocr_binary=str(peer.binary),
        session_home=session_home,
        artifacts=repository_artifacts(peer.root),
        refs=review_runner.ReviewRefs(peer.base, peer.head),
        identity=replace(LOCAL_IDENTITY, source_sha=peer.head, policy_sha=peer.base),
        state=review_runner.ReviewRunState(local=True, reuse_session=session),
    )
    if selection == "history-failed":
        with pytest.raises(review_runner.ReviewRunnerError, match="could not mark assigned"):
            review_runner._run_background_qualified_review(
                peer.result, peer.stderr, peer.args, **options
            )
        assert len(peer.invocations()) == 2
        return
    code, preview = review_runner._run_background_qualified_review(
        peer.result, peer.stderr, peer.args, **options
    )
    assert code == 0
    model_args = narrowed if selection == "confirmed" else peer.args
    assert [entry["args"] for entry in peer.invocations()] == [
        [*peer.args, "--preview"],
        [*narrowed, "--preview"],
        model_args,
    ]
    assert json.loads(preview.preview_stdout)["excluded"] is (selection == "confirmed")
    assert confirmed == ([] if selection == "refused" else [{"files": [], "excluded": True}])
    assert session.reason_code == (
        "reuse_preview_rejected" if selection == "refused" else "reuse_no_prior"
    )
    assert not list(session_home.iterdir())


def test_real_evidence_deadline_stops_review_before_dispatch(review_peer, monkeypatch):
    from ocr_toolkit.evidence import startup

    monkeypatch.setattr(startup, "HANDSHAKE_SECONDS", 0.000001)
    with pytest.raises(
        review_runner.ReviewRunnerError, match=r"cause=init-deadline elapsed_ms=\d+"
    ):
        review_peer.run()
    assert [("--preview" in call["args"]) for call in review_peer.invocations()] == [True]
    assert "mcp-preflight" in review_peer.report.read_text()
    artifacts = review_runner.repository_artifacts(review_peer.root)
    assert not artifacts.action_receipt.exists() and not artifacts.action_receipt_lock.exists()


def test_native_start_warning_survives_failed_review_without_raw_detail(review_peer, capsys):
    peer = review_peer
    peer.binary.write_text(
        peer.binary.read_text().replace(
            "scenario = os.environ.get",
            """print('[ocr] WARNING: failed to start MCP server "ocr_toolkit_evidence": connect to MCP server "ocr_toolkit_evidence": context deadline exceeded', file=sys.stderr)
print('private continuation', file=sys.stderr)
raise SystemExit(1)
scenario = os.environ.get""",
        )
    )
    assert peer.run() == 1
    log = capsys.readouterr().err
    assert "server-start-failed cause=init-deadline" in log
    assert "private continuation" not in log + peer.report.read_text()
    assert "OCR evidence MCP startup:" not in log


@pytest.mark.parametrize("mode", ["off", "auto", "advice", "on"])
def test_local_preview_preserves_live_artifacts(review_peer, monkeypatch, capsys, mode):
    from ocr_toolkit import cli
    from tests.test_local_reuse_session import _review_preview

    peer = review_peer
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")
    raw = _review_preview({"ordinary.unknown": True}).decode()
    monkeypatch.setenv("SYNTHETIC_OCR_FILES", raw)
    artifacts = repository_artifacts(peer.root)
    artifacts.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    protected = (
        artifacts.store,
        artifacts.pre_execution_status,
        artifacts.bootstrap,
        artifacts.policy_rules,
        artifacts.action_receipt,
        artifacts.diagram,
    )
    for path in protected:
        path.write_text("original")
        path.chmod(0o600)
    before = [(p.stat().st_ino, p.stat().st_ctime_ns) for p in protected]
    flags = [] if mode == "off" else [f"--analysis={mode}"]
    code = cli.main(
        [
            "local",
            "range",
            peer.base,
            peer.head,
            "--preview=json",
            *flags,
            "--",
            "--max-tokens-budget=12345",
            "--effort=low",
        ]
    )
    output = capsys.readouterr()
    assert code == 0, output
    info = json.loads(output.out)
    assert not output.err and info["files"]["fresh"] == 1
    assert info["review"] == {
        "effort": "low",
        "soft_token_budget": 12345,
        "soft_token_budget_source": "cli",
        "soft_token_budget_override": False,
        "max_tools": None,
        "max_tools_source": "native",
        "max_tools_override": False,
        "expected_max_tools": None,
    }
    assert info["analysis"]["mode"] == mode
    assert len(peer.invocations()) == 1 and peer.invocations()[0]["args"][-1] == "--preview"
    assert all(p.read_text() == "original" for p in protected)
    assert [(p.stat().st_ino, p.stat().st_ctime_ns) for p in protected] == before
    for home in (peer.home, peer.native_home):
        assert [p.name for p in home.iterdir()] == ["untouched"]
    assert not any(p.exists() for p in (peer.report, peer.result, peer.stderr))


@pytest.mark.parametrize("fault", ["none", "failed", "changed"])
def test_plan_config_restored_and_credentials_isolated(review_peer, fault):
    from ocr_toolkit.analysis_plan import capture_plan

    path = review_peer.root / "plan.md"
    path.write_text("Verify the change to the public interface.")
    state = review_runner.ReviewRunState(
        local=True,
        plan=capture_plan(str(path), explicit_analysis=True),
        plan_version=review_runner.preflight.RECOMMENDED_OCR_VERSION,
        debug=SimpleNamespace(case={}),
    )
    settings = review_runner.configure.api_settings(
        review_runner.provider_config_from_environment()
    )
    original = {"provider": "", "llm": settings}
    if fault == "changed":
        original["provider"] = "other"
    review_runner.write_ocr_config(original)
    options = {}
    if fault == "changed":
        with pytest.raises(review_runner.ReviewRunnerError, match="isolated Analysis"):
            with review_runner._plan_execution(state, options):
                pytest.fail("changed provider opened relay")
        assert not options and not state.debug.case
    else:

        def execute():
            with review_runner._plan_execution(state, options):
                assert review_runner.read_ocr_config()["llm"] != settings
                assert not {"OCR_LLM_URL", "OCR_LLM_TOKEN"} & options["child_environment"].keys()
                if fault == "failed":
                    raise RuntimeError("interrupted")

        if fault == "failed":
            with pytest.raises(RuntimeError, match="interrupted"):
                execute()
        else:
            execute()
        assert state.debug.case["plan_transport"]["exchanges"] == []
        assert not state.plan_delivered
    assert review_runner.read_ocr_config() == original


@pytest.mark.parametrize("arg", ["--rule", "--rule="])
def test_preview_history_binds_only_staged_inputs(review_peer, tmp_path, arg):
    peer = review_peer
    original = repository_artifacts(peer.root)
    scratch = replace(repository_artifacts(tmp_path), root=peer.root)

    def args_for(artifacts, rule):
        rules = [arg, str(rule)] if arg == "--rule" else [arg + str(rule)]
        return [*peer.args, *rules, "--background-file", str(artifacts.bootstrap)]

    args = args_for(scratch, scratch.policy_rules)
    assert review_runner._history_arguments(scratch, args) == args_for(
        original, original.policy_rules
    )
    assert args == args_for(scratch, scratch.policy_rules)
    external = tmp_path / "external.json"
    assert review_runner._history_arguments(scratch, args_for(scratch, external)) == args_for(
        original, external
    )
    with pytest.raises(review_runner.ReviewRunnerError, match="background differs"):
        review_runner._history_arguments(scratch, args_for(original, original.policy_rules))


@pytest.mark.parametrize(
    "flags,expected",
    [
        (["--effort=low", "--effort=high"], "effort"),
        (["--effort=unknown"], "effort"),
        (["--max-tokens-budget=-1"], "budget"),
        (["--max-tools", "10", "--max-tools=50"], "max-tools"),
        (["--max-tools"], "max-tools"),
        (["--", "--max-tokens-budget=0"], "separator"),
        (["--max-tokens-budget=0", "--max-tokens-budget=1"], "budget"),
    ],
)
def test_preview_ambiguous_controls_never_dispatch(review_peer, monkeypatch, flags, expected):
    from tests.test_local_reuse_session import _review_preview

    peer = review_peer
    monkeypatch.setenv("SYNTHETIC_OCR_FILES", _review_preview({"ordinary.unknown": True}).decode())
    projected = []
    with pytest.raises(review_runner.ReviewRunnerError, match=expected):
        review_runner.run_evidence_review(
            peer.result, peer.stderr, [*peer.args, *flags], local=True, preview=projected
        )
    assert not projected and not peer.report.exists()
    assert not peer.events.exists() or all(
        call["args"][-1] == "--preview" for call in peer.invocations()
    )


@pytest.mark.parametrize("source", ["commit", "range", "workspace"])
def test_preview_limit_overrides_are_visible_before_dispatch(
    review_peer, monkeypatch, capsys, source
):
    """Explicit zero wins visibly without disclosing inherited values."""
    from ocr_toolkit import cli
    from tests.test_local_reuse_session import _review_preview

    peer = review_peer
    monkeypatch.setenv("SYNTHETIC_OCR_FILES", _review_preview({"ordinary.unknown": True}).decode())
    monkeypatch.setenv("OCR_MAX_TOOLS", "17")
    monkeypatch.setenv("OCR_MAX_TOKENS_BUDGET", "12345")
    monkeypatch.setenv("OCR_ANALYSIS_MAX_TOKENS_BUDGET", "65432")
    refs = {"commit": ["HEAD"], "range": [peer.base, peer.head], "workspace": []}
    if source == "workspace":
        (peer.root / "ordinary.unknown").write_text("workspace edit\n")
    code = cli.main(
        ["local", source, *refs[source], "--preview=json", "--", "--max-tokens-budget=0"]
    )
    output = capsys.readouterr()
    assert code == 0, output
    info = json.loads(output.out)
    assert not output.err and "12345" not in output.out
    assert info["analysis"]["soft_token_budget"] == 65432
    review = info["review"]
    assert review["soft_token_budget"] == 0 and review["soft_token_budget_override"]
    assert review["max_tools_source"] == "environment"
    assert review["max_tools"] == 17 and review["expected_max_tools"] == 50
    (call,) = peer.invocations()
    assert call["args"][4:8] == ["--max-tools", "17", "--max-tokens-budget", "0"]


@pytest.mark.parametrize("local", [False, True])
def test_invalid_review_limits_stop_before_ocr(review_peer, monkeypatch, local):
    """Invalid inherited limits must block CI and local runs before any model work."""
    peer = review_peer
    monkeypatch.setenv("OCR_MAX_TOOLS", "private-invalid-value")
    with pytest.raises(review_runner.ReviewRunnerError, match="OCR_MAX_TOOLS") as error:
        review_runner.run_evidence_review(peer.result, peer.stderr, peer.args, local=local)
    assert "private-invalid-value" not in str(error.value)
    assert not peer.events.exists()


def test_explicit_zero_overrides_inherited_budget_once(review_peer, monkeypatch, capsys):
    """Warn without echoing inherited data and forward exactly one zero to each phase."""
    peer = review_peer
    monkeypatch.setenv("OCR_MAX_TOKENS_BUDGET", "987654321")
    assert (
        review_runner.run_evidence_review(
            peer.result, peer.stderr, [*peer.args, "--max-tokens-budget=0"], local=True
        )
        == 0
    )
    warning = capsys.readouterr().err
    assert warning.count("--max-tokens-budget overrides OCR_MAX_TOKENS_BUDGET") == 1
    assert "987654321" not in warning
    preview, dispatch = peer.invocations()
    for call in (preview, dispatch):
        args = call["args"]
        assert args.count("--max-tokens-budget") == 1
        assert args[args.index("--max-tokens-budget") + 1] == "0"


def test_invalid_preview_budget_gives_safe_reason(review_peer, monkeypatch, capsys):
    """Report the control failure without echoing environment text in preview."""
    from ocr_toolkit import cli

    monkeypatch.setenv("OCR_MAX_TOKENS_BUDGET", "private-bad-limit")
    assert cli.main(["local", "commit", "HEAD", "--preview=json"]) == 2
    output = capsys.readouterr()
    assert not output.err and "private-bad-limit" not in output.out
    info = json.loads(output.out)
    assert info["decision"] == "refused" and info["reason"] == "invalid_limits"
    assert not review_peer.events.exists()


def test_federation_deadline_preserves_verified_output(review_peer, monkeypatch, capsys):
    """Expiry ends external access without rerunning OCR or discarding valid output."""
    from ocr_toolkit.federation import runtime
    from tests.federation.test_gateway import registry_value

    monkeypatch.setenv("OCR_MCP_SERVERS_JSON", json.dumps(registry_value()))
    prepare = runtime.Gateway.prepare

    async def expire_after_discovery(gateway, stack):
        """Move the run clock past its limit with the upstream already open."""
        await prepare(gateway, stack)
        gateway.budget.started -= runtime.RUN_SECONDS

    monkeypatch.setattr(runtime.Gateway, "prepare", expire_after_discovery)
    assert review_peer.run() == 0
    assert "300-second limit" in capsys.readouterr().err
    assert sum("--preview" not in call["args"] for call in review_peer.invocations()) == 1
    assert all(not Path(call["home"]).exists() for call in review_peer.invocations())
    assert json.loads(review_peer.result.read_text())["status"] == "skipped"
