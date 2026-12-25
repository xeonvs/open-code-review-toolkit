"""Measure request routing on representative changes with the actual local CLI."""

import json
import os
import shutil
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter, time_ns
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, provider_config, review_runner
from ocr_toolkit.evidence.artifacts import repository_artifacts
from ocr_toolkit.evidence.workspace import capture_workspace
from ocr_toolkit.result_usage import normalize_token_usage
from tests.analysis_peer import source_probe
from tests.test_ocr_compat import load_script


@pytest.fixture
def workspace_session():
    with ExitStack() as session:
        yield session


def _workspace_control(session, compat, env, original, base, rules, new_rule):
    """Consume the production capture and change both live HEAD and file afterwards."""
    run = compat.execution._run
    objects = original / ".git/objects"
    target = original / "workspace.py"
    target.write_text("value = 3\n")
    run(["git", "add", "workspace.py"], cwd=original, env=env)
    target.write_text("value = 4\n")
    (original / rules).parent.mkdir(exist_ok=True)
    (original / rules).write_text('{"exclude":["workspace.py"]}\n')
    if new_rule:
        run(["git", "add", rules], cwd=original, env=env)
    (original / "opaque.py").write_bytes(b"\0private_workspace_binary\n")
    (original / "untracked.py").write_text("unselected_workspace_sentinel = True\n")
    index = (original / ".git/index").read_bytes()
    before = set(objects.rglob("*"))
    captured = session.enter_context(capture_workspace(original, include_untracked=("opaque.py",)))
    assert captured.base == base and captured.changed == tuple(
        sorted((rules, "opaque.py", "workspace.py"))
    )
    assert (original / ".git/index").read_bytes() == index
    assert set(objects.rglob("*")) == before
    assert run(["git", "rev-parse", "HEAD"], cwd=original, env=env).strip() == base
    run(["git", "commit", "-m", "Move source HEAD"], cwd=original, env=env)
    target.write_text("late_source_sentinel = True\n")
    return captured


@pytest.mark.parametrize(
    "source,before,after,caller,usage,policy",
    [
        ("counter.py", "limit = 3", "limit = 4", "counter.py", "limit = 4", None),
        (
            "api.py",
            "field = 'id'",
            "field = 'uid'",
            "client.py",
            "from api import field\nread_field('id')",
            None,
        ),
        (
            "policy.py",
            "approve = False",
            "approve = True",
            "merge.py",
            "if policy.approve: merge()",
            None,
        ),
        (
            ".gitlab-ci.yml",
            "deploy: manual",
            "deploy: always",
            "release.sh",
            "run_release_job",
            None,
        ),
        ("cache.py", "ttl = 60", "ttl = 5", "worker.py", "from cache import ttl", None),
        (
            "limit.py",
            "def _limit(): return 1\nvalue = _limit()",
            "def _limit(): return 2\nvalue = _limit()",
            "limit.py",
            "return 2",
            None,
        ),
        (
            ".github/workflows/release.yml",
            "permissions: read-all",
            "permissions: write-all",
            ".github/workflows/release.yml",
            "permissions: write-all",
            None,
        ),
        ("workspace.py", "value = 1", "value = 2", "workspace.py", "value = 4", "explicit"),
        ("workspace.py", "value = 1", "value = 2", "workspace.py", "value = 4", "default"),
        ("workspace.py", "value = 1", "value = 2", "workspace.py", "value = 4", "new"),
    ],
    ids=[
        "internal",
        "api",
        "approval",
        "ci",
        "component",
        "local-callers",
        "ci-permissions",
        "workspace-control",
        "workspace-default",
        "workspace-new-rule",
    ],
)
def test_native_analysis_request_delta(
    tmp_path,
    monkeypatch,
    qualified_native_ocr,
    capsys,
    workspace_session,
    checkpoint_output,
    source,
    before,
    after,
    caller,
    usage,
    policy,
):
    """Use the same known finding and change only the investigation switch."""
    workspace = policy is not None
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff=None if workspace else "local_review_incremental"
    )
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "home")
    context = {} if caller == source else {caller: usage + "\n"}
    rule = "rules.json" if policy == "explicit" else ".opencodereview/rule.json"
    if workspace and policy != "new":
        context[rule] = (
            json.dumps(
                {
                    "rules": [
                        {
                            "path": "workspace.py",
                            "rule": "Verify the captured limit.",
                            "merge_system_rule": True,
                        }
                    ],
                    "exclude": [rule],
                }
            )
            + "\n"
        )
    repo, base, head = compat.execution._synthetic_repo(
        tmp_path,
        env,
        source_path=source,
        baseline=before + "\n",
        changed=after + "\n",
        context_files=context,
    )
    (tmp_path / "ocr").symlink_to(Path(binary).resolve())
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    if workspace:
        captured = _workspace_control(
            workspace_session, compat, env, repo, head, rule, policy == "new"
        )
        selected = shutil.which("ocr", path=captured.search_path)
        assert selected and Path(selected).samefile(binary)
        after = usage
    monkeypatch.chdir(repo)
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", env["HOME"])
    monkeypatch.setenv("OCR_REVIEW_DIAGRAM_MODE", "off")
    monkeypatch.setenv("OCR_TELEMETRY_ENABLED", "false")
    monkeypatch.setenv("OCR_LLM_MODEL", "synthetic-model")
    monkeypatch.setenv("OCR_LLM_TOKEN", "synthetic-token")
    monkeypatch.setenv("OCR_LLM_PROTOCOL", "openai")
    monkeypatch.setenv("OCR_REVIEW_EFFORT", "low")
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1")
    original = provider_config._parse_https_url
    observations = []
    finding = {
        "path": source,
        "content": "Check this change.",
        "existing_code": after.splitlines()[0],
        "category": "maintainability",
        "severity": "low",
    }

    primary_requests = []
    analysis_requests = []
    evidence_seen = []

    def primary(request):
        primary_requests.append(json.dumps(request["messages"]))
        if workspace and len(primary_requests) == 1:
            evidence_seen.append(repository_artifacts(captured.root).store.read_text())
        calls = {m.get("tool_call_id") for m in request["messages"]}
        if "summary" not in calls:
            return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"
        if "comment" not in calls:
            return {
                "name": "code_comment",
                "arguments": json.dumps({"comments": [finding]}),
            }, "comment"
        return {"name": "task_done", "arguments": "{}"}, "done"

    inspect_source = source_probe(caller, observations, "Check the affected consumer.")

    def probe(request):
        analysis_requests.append(json.dumps(request["messages"]))
        if mode == "rejected" and len(analysis_requests) > 1:
            return {"name": "submit_analysis", "arguments": '{"private_marker":1}'}, "rejected"
        return inspect_source(request)

    if workspace:
        monkeypatch.setenv("OCR_MCP_SERVERS_JSON", "unavailable-live-server")
        (captured.root / caller).write_text("live sentinel\n")
    else:
        (repo / caller).write_text("live sentinel\n")
    with compat.peer._stub_gateway(tool_script=primary, analysis_script=probe) as url:
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda value, name: urlsplit(value) if value == url else original(value, name),
        )
        monkeypatch.setenv("OCR_LLM_URL", url)
        stages = compat.peer._StubHandler.request_stages
        modes = ["cold", "analysis"]
        if source == "counter.py":
            modes.extend(["rejected", "exhausted"])
        if source == "policy.py":
            modes.append("auto-exhausted")
        if not workspace:
            modes.extend(["advice", "auto", "reuse-advice", "reuse-auto"])
        for mode in modes:
            checkpoint_output.clear()
            capsys.readouterr()
            stages.clear()
            observations.clear()
            primary_requests.clear()
            analysis_requests.clear()
            evidence_seen.clear()
            result = tmp_path / f"{mode}.json"
            flags = []
            policy_mode = mode.removeprefix("reuse-").removesuffix("-exhausted")
            advised = policy_mode in {"advice", "auto"}
            supported = source in {
                "api.py",
                "policy.py",
                "cache.py",
                ".github/workflows/release.yml",
            }
            if advised:
                flags = [
                    "--analysis=" + policy_mode,
                    "--analysis-max-tokens-budget",
                    "1" if mode == "auto-exhausted" else "20000",
                ]
            elif mode != "cold":
                budget = "1" if mode in {"exhausted", "rejected"} else "20000"
                flags = ["--analysis", "--analysis-max-tokens-budget", budget]
            # Match the exact CLI interval against a separate strace -ttt
            # capture. Exclude fixture setup, peer initialization and assertions.
            wall_start = time_ns()
            started = perf_counter()
            if workspace:
                status = review_runner.run_evidence_review(
                    result,
                    tmp_path / f"{mode}.log",
                    [
                        *flags,
                        *(["--rule", rule] if policy == "explicit" else []),
                        *(["--exclude", rule] if policy == "new" else []),
                        "--no-filter",
                    ],
                    local=True,
                    workspace=captured,
                )
                assert (
                    Path.cwd() == repo
                    and os.environ["OCR_MCP_SERVERS_JSON"] == "unavailable-live-server"
                )
                output = capsys.readouterr()
                assert "disabled external MCP" in output.err
                assert "workspace.py" in output.err and "1 selected, 2 excluded" in output.err
                assert "binary: 'opaque.py' (explicit untracked)" in output.err
                assert "Private workspace snapshot based on" in output.out
                assert captured.base in result.with_suffix(".json.md").read_text()
                assert not list(captured.root.parent.glob("ocr-toolkit-session-*"))
                assert not (Path(env["HOME"]) / ".ocr-toolkit-state").exists()
            else:
                status = cli.main(
                    [
                        "review",
                        "--local",
                        *(["--reuse"] if not advised or mode.startswith("reuse-") else []),
                        *flags,
                        "--result",
                        str(result),
                        "--stderr",
                        str(tmp_path / f"{mode}.log"),
                        "--",
                        "--from",
                        base,
                        "--to",
                        head,
                        "--no-filter",
                    ]
                )
            elapsed = perf_counter() - started
            wall_end = time_ns()
            assert status == 0, mode
            if mode.startswith("reuse-"):
                assert not checkpoint_output
            else:
                assert checkpoint_output[-1:] == [
                    "OCR file checkpoints: selected=1 done=1 reused=0 failed=0"
                ], mode
            output = capsys.readouterr()
            payload = json.loads(result.read_text())
            if workspace:
                assert payload["_ocr_toolkit_workspace"] == {
                    "base": captured.base,
                    "head": captured.head,
                    "explicit_files": 1,
                }
                assert "comments" not in payload and "_ocr_toolkit" not in payload
                payload = payload["review"]
            if advised:
                decision = payload["toolkit_analysis_advice"]
                expected = (
                    "recommend"
                    if supported
                    else "ordinary"
                    if source == "limit.py"
                    else "uncertain"
                )
                assert decision["decision"] == expected
                assert decision["analysis_requested"] is (supported and mode.startswith("auto"))
                assert decision["estimated_cost"] is None
                text = decision["explanation"]
                assert text in result.with_suffix(".json.md").read_text()
                assert text in output.err
                if mode.startswith("reuse-"):
                    assert not stages and not observations and "toolkit_analysis" not in payload
                    assert payload["toolkit_incremental"]["reviewed_now"] == 0
                    continue
                assert output.err.index(text) < output.err.index("OCR evidence preflight")
            assert payload["status"] == "complete"
            assert [item["content"] for item in payload["comments"]] == [finding["content"]]
            assert stages.count("main") == 3
            assert normalize_token_usage(payload) == {"input": 3, "output": 3, "total": 6}
            assert after.splitlines()[0] in primary_requests[0]
            if workspace:
                assert ("Verify the captured limit." in primary_requests[0]) == (policy != "new")
                assert len(evidence_seen) == 1
                assert captured.base in evidence_seen[0] and captured.head in evidence_seen[0]
                assert all(
                    "unselected_workspace_sentinel" not in request
                    and "private_workspace_binary" not in request
                    and "late_source_sentinel" not in request
                    and "live sentinel" not in request
                    for request in (*primary_requests, *analysis_requests, *evidence_seen)
                )
            assert all(
                "live sentinel" not in request and "late_source_sentinel" not in request
                for request in primary_requests
            )
            if mode in {"cold", "advice"} or (mode == "auto" and not supported):
                assert (
                    not observations
                    and "analysis" not in stages
                    and "toolkit_analysis" not in payload
                )
            elif mode == "rejected":
                analysis = payload["toolkit_analysis"]
                assert analysis["status"] == "failed"
                assert analysis["submission_status"] == "rejected"
                assert analysis["stop_reason"] == "token_budget"
                report = result.with_suffix(".json.md").read_text()
                for text in (output.out, report):
                    assert (
                        "failed, Analysis token budget reached · OCR rejected the submitted report"
                        in text
                    )
                assert "private_marker" not in result.read_text() + report + output.out + output.err
            elif mode in {"exhausted", "auto-exhausted"}:
                analysis = payload["toolkit_analysis"]
                # The native soft stop allows one final submission after
                # the source request has already exceeded the one-token cap.
                assert stages.count("analysis") == 2
                assert len(observations) == 1
                assert analysis["status"] == "partial", analysis
                assert analysis.get("stop_reason") == "token_budget", analysis
                assert analysis["usage"]["total_tokens"] == 4
                assert "budget" in analysis_requests[-1].lower()
                report = result.with_suffix(".json.md").read_text()
                assert "partial, Analysis token budget reached" in report
                assert "partial, Analysis token budget reached" in output.out
                assert "Analysis token usage is 4. The soft budget is 1." in report
                assert "Usage exceeded the soft budget." in report
            else:
                assert stages.count("analysis") == 2
                (read,) = observations
                assert (
                    all(line in read for line in usage.splitlines()) and "live sentinel" not in read
                )
                assert "late_source_sentinel" not in read
                analysis = payload["toolkit_analysis"]
                assert analysis["status"] == "completed"
                assert analysis["usage"] == {
                    "input_tokens": 2,
                    "output_tokens": 2,
                    "total_tokens": 4,
                    "cache_read_tokens": 0,
                    "cache_write_tokens": 0,
                }
            # Report controlled timings only. Host load and loopback latency vary.
            with capsys.disabled():
                print(
                    f"\nAnalysis control {source} {mode} {elapsed:.3f}s requests={len(stages)} "
                    f"interval={wall_start}..{wall_end} usage={normalize_token_usage(payload)}"
                )

        if source == "counter.py":
            monkeypatch.setenv("OCR_MAX_TOKENS_BUDGET", "1")
            # The dispatch estimate can stop review before its first request.
            capsys.readouterr()
            stages.clear()
            result = tmp_path / "primary-stop.json"
            stderr = tmp_path / "primary-stop.log"
            report_path = tmp_path / "primary-stop.md"
            status = cli.main(
                [
                    "local",
                    "range",
                    base,
                    head,
                    "--analysis",
                    "--analysis-max-tokens-budget",
                    "20000",
                    "--result",
                    str(result),
                    "--stderr",
                    str(stderr),
                    "--report",
                    str(report_path),
                    "--",
                    "--no-filter",
                ]
            )
            output = capsys.readouterr()
            assert status == 1, output.err
            assert stages == ["analysis", "analysis"]
            assert "even if no review group fits" in output.err
            assert result.read_bytes() == stderr.read_bytes() == b""
            for text in (output.out, report_path.read_text()):
                assert "0 primary tokens already used" in text
                assert "exceed the review limit of 1 " in text
                assert "Check the affected consumer." not in text
                assert "Check this change." not in text


def test_native_background_reaches_both_stages(tmp_path, qualified_native_ocr):
    """The native background channel cannot carry Analysis-only plan claims."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if version not in {"1.14.12", "1.14.13", "1.14.14", "1.14.15", "1.14.16", "1.14.17", "1.15.0"}:
        pytest.skip("This research control describes OCR 1.14.12 through 1.15.0")
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "home")
    repo, base, head = compat.execution._synthetic_repo(
        tmp_path, env, changed="def value():\n    return 2\n# third line sentinel\n"
    )
    marker = "synthetic-claim-892734"
    background = tmp_path / "background.md"
    background.write_text(marker)
    seen = set()
    observations = []
    bounds = (
        {"start_line": "2", "end_line": "2"}
        if version in {"1.14.15", "1.14.16", "1.14.17", "1.15.0"}
        else {}
    )
    probe = source_probe("example.py", observations, "Check the change.", **bounds)

    def primary(request):
        if marker in json.dumps(request["messages"]):
            seen.add("main")
        return {"name": "task_done", "arguments": "{}"}, "done"

    def analysis(request):
        if marker in json.dumps(request["messages"]):
            seen.add("analysis")
        return probe(request)

    with compat.peer._stub_gateway(tool_script=primary, analysis_script=analysis) as url:
        env.update(
            OCR_LLM_URL=url,
            OCR_LLM_TOKEN="synthetic-token",
            OCR_LLM_MODEL="synthetic-model",
            OCR_LLM_PROTOCOL="openai",
            OCR_TELEMETRY_ENABLED="false",
        )
        result = compat.execution._run(
            [
                str(Path(binary).resolve(strict=True)),
                "review",
                "--from",
                base,
                "--to",
                head,
                "--analysis",
                "--background-file",
                str(background),
                "--format",
                "json",
                "--no-filter",
            ],
            cwd=repo,
            env=env,
        )
    assert json.loads(result)["status"] == "complete"
    assert observations and seen == {"main", "analysis"}
    if bounds:
        assert "LINE_RANGE: 2-2" in observations[0]
        assert "third line sentinel" not in observations[0]
        assert "return 2" in observations[0] and "def value" not in observations[0]
