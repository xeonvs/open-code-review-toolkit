"""Measure request routing on representative changes with the actual local CLI."""

import json
import os
from contextlib import ExitStack
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli, provider_config
from ocr_toolkit.evidence.workspace import capture_workspace
from tests.analysis_peer import source_probe
from tests.test_ocr_compat import load_script


@pytest.fixture
def workspace_session():
    with ExitStack() as session:
        yield session


def _workspace_control(session, compat, env, original, base):
    """Consume the production capture and change both live HEAD and file afterwards."""
    run = compat.execution._run
    objects = original / ".git/objects"
    target = original / "workspace.py"
    target.write_text("value = 3\n")
    run(["git", "add", "workspace.py"], cwd=original, env=env)
    target.write_text("value = 4\n")
    (original / "rules.json").write_text('{"exclude":["workspace.py"]}\n')
    (original / "untracked.py").write_text("unselected_workspace_sentinel = True\n")
    index = (original / ".git/index").read_bytes()
    before = set(objects.rglob("*"))
    captured = session.enter_context(capture_workspace(original))
    assert captured.base == base and captured.changed == ("rules.json", "workspace.py")
    assert (original / ".git/index").read_bytes() == index
    assert set(objects.rglob("*")) == before
    assert run(["git", "rev-parse", "HEAD"], cwd=original, env=env).strip() == base
    run(["git", "commit", "-m", "Move source HEAD"], cwd=original, env=env)
    target.write_text("late_source_sentinel = True\n")
    return captured.root, captured.base, captured.head


@pytest.mark.parametrize(
    "source,before,after,caller,usage",
    [
        ("counter.py", "limit = 3", "limit = 4", "counter.py", "limit = 4"),
        ("api.py", "field = 'id'", "field = 'uid'", "client.py", "read_field('id')"),
        (
            "policy.py",
            "approve = False",
            "approve = True",
            "merge.py",
            "if policy.approve: merge()",
        ),
        (".gitlab-ci.yml", "deploy: manual", "deploy: always", "release.sh", "run_release_job"),
        ("cache.py", "ttl = 60", "ttl = 5", "worker.py", "from cache import ttl"),
        ("workspace.py", "value = 1", "value = 2", "workspace.py", "value = 4"),
    ],
    ids=["internal", "api", "approval", "ci", "component", "workspace-control"],
)
def test_native_analysis_request_delta(
    tmp_path,
    monkeypatch,
    qualified_native_ocr,
    workspace_session,
    source,
    before,
    after,
    caller,
    usage,
):
    """Use the same known finding and change only the investigation switch."""
    workspace = source == "workspace.py"
    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff=None if workspace else "local_review_incremental"
    )
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "home")
    context = {} if caller == source else {caller: usage + "\n"}
    if workspace:
        context["rules.json"] = (
            json.dumps(
                {
                    "rules": [
                        {
                            "path": "workspace.py",
                            "rule": "Verify the captured limit.",
                            "merge_system_rule": True,
                        }
                    ],
                    "exclude": ["rules.json"],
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
    if workspace:
        repo, base, head = _workspace_control(workspace_session, compat, env, repo, head)
        after = usage
    monkeypatch.chdir(repo)
    for name in tuple(os.environ):
        if name.startswith(("OCR_", "GIT_")):
            monkeypatch.delenv(name)
    (tmp_path / "ocr").symlink_to(Path(binary).resolve())
    monkeypatch.setenv("HOME", env["HOME"])
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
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
        "existing_code": after,
        "category": "maintainability",
        "severity": "low",
    }

    primary_requests = []

    def primary(request):
        primary_requests.append(json.dumps(request["messages"]))
        calls = {m.get("tool_call_id") for m in request["messages"]}
        if "summary" not in calls:
            return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"
        if "comment" not in calls:
            return {
                "name": "code_comment",
                "arguments": json.dumps({"comments": [finding]}),
            }, "comment"
        return {"name": "task_done", "arguments": "{}"}, "done"

    probe = source_probe(caller, observations, "Check the affected consumer.")
    (repo / caller).write_text("live sentinel\n")
    with compat.peer._stub_gateway(tool_script=primary, analysis_script=probe) as url:
        monkeypatch.setattr(
            provider_config,
            "_parse_https_url",
            lambda value, name: urlsplit(value) if value == url else original(value, name),
        )
        monkeypatch.setenv("OCR_LLM_URL", url)
        stages = compat.peer._StubHandler.request_stages
        for mode in ("cold", "analysis"):
            stages.clear()
            primary_requests.clear()
            result = tmp_path / f"{mode}.json"
            flags = (
                ["--analysis", "--analysis-max-tokens-budget", "20000"]
                if mode == "analysis"
                else []
            )
            started = perf_counter()
            assert (
                cli.main(
                    [
                        "review",
                        "--local",
                        *([] if workspace else ["--reuse"]),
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
                        *(["--rule", "rules.json"] if workspace else []),
                        "--no-filter",
                    ]
                )
                == 0
            )
            elapsed = perf_counter() - started
            payload = json.loads(result.read_text())
            assert payload["status"] == "complete"
            assert [item["content"] for item in payload["comments"]] == [finding["content"]]
            assert stages.count("main") == 3
            assert after in primary_requests[0]
            if workspace:
                assert "Verify the captured limit." in primary_requests[0]
                assert all(
                    "unselected_workspace_sentinel" not in request for request in primary_requests
                )
            assert all(
                "live sentinel" not in request and "late_source_sentinel" not in request
                for request in primary_requests
            )
            if mode == "cold":
                assert (
                    not observations
                    and "analysis" not in stages
                    and "toolkit_analysis" not in payload
                )
            else:
                assert stages.count("analysis") == 2
                (read,) = observations
                assert usage in read and "live sentinel" not in read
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
            print(f"Analysis control {source} {mode} {elapsed:.3f}s requests={len(stages)}")


def test_native_background_reaches_both_stages(tmp_path, qualified_native_ocr):
    """The native background channel cannot carry Analysis-only plan claims."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    if version != "1.14.12":
        pytest.skip("This research control describes OCR 1.14.12")
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "home")
    repo, base, head = compat.execution._synthetic_repo(tmp_path, env)
    marker = "synthetic-claim-892734"
    background = tmp_path / "background.md"
    background.write_text(marker)
    seen = set()
    observations = []
    probe = source_probe("example.py", observations, "Check the change.")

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
