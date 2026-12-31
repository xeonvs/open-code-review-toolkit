"""Installed wheel and sdist-to-wheel policy/MCP integration contracts."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import ssl
import stat
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import pytest

from ocr_toolkit.native_capabilities import supports_native_capability
from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
from ocr_toolkit.telemetry.publications import parse_publication
from tests.analysis_peer import source_probe
from tests.providers.installed_gitlab_freshness import FreshnessCase
from tests.support import PROJECT_ROOT, native_range_input, plain_draft_fields
from tests.test_context_policy import policy_value
from tests.test_gitlab_discussions import note
from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab

HELPER = PROJECT_ROOT / "tests" / "installed_policy_e2e.py"
RUNTIME_SMOKE = PROJECT_ROOT / "scripts" / "installed_runtime_smoke.py"
ARTIFACT_VERSION = "0.0.dev0"
_PLAN_QUOTE = "Keep the private quartz orchard sequence in the designated release folder."


_LOOPBACK_ENTRY = """
import io
import os
from urllib.parse import urlsplit
from ocr_toolkit import cli, provider_config, review_runner
original = provider_config._parse_https_url
provider_config._parse_https_url = lambda value, name: (
    urlsplit(value) if value == os.environ["OCR_LLM_URL"] else original(value, name)
)
if os.environ.get("CHECK_FILE_PROGRESS"):
    sink = io.StringIO()
    class SampledProgress(review_runner.ReviewProgress):
        '''Sample the installed observer before the disposable CI home is removed.'''

        def phase(self, stage, *, native=None):
            '''Make short synthetic jobs observable without a timer race.'''
            if stage == "cleanup":
                self._tick()
            super().phase(stage, native=native)

    review_runner.ReviewProgress = lambda stream: SampledProgress(sink)
status = cli.main()
if os.environ.get("CHECK_FILE_PROGRESS"):
    assert "OCR file checkpoints: selected=1 done=1 reused=0 failed=0" in sink.getvalue(), sink.getvalue()
raise SystemExit(status)
"""


def _check_installed_ci_selector_dlp(
    root: Path,
    python: Path,
    cli: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    native: tuple[str, str] | None = None,
    only_binary: bool = False,
    analysis: bool | str = False,
    runner_include: bool = False,
    read_miss_expected: bool = False,
    freshness: FreshnessCase | None = None,
    freshness_mode: str = "direct",
    provider_404: bool = False,
) -> None:
    """Compare the delivered GitLab review on one range with and without CI context."""

    root.mkdir(mode=0o700)
    repository = root / "repository"
    repository.mkdir()

    def git(*args: str) -> str:
        return _run(["git", *args], cwd=repository).strip()

    git("init", "-q")
    git("config", "user.name", "Synthetic")
    git("config", "user.email", "synthetic@example.invalid")
    (repository / "src").mkdir()
    source = repository / "src" / "sample.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    policy_directory = repository / ".opencodereview"
    policy_directory.mkdir()
    policy = policy_value()
    policy["schema_version"] = "ocr.review-context-policy/v4"
    del policy["references"]
    policy["ci_outcomes"] = {"checks": [{"name": "test", "path_prefixes": ["src/"]}]}
    (policy_directory / "review-context-policy.json").write_text(
        json.dumps(policy), encoding="utf-8"
    )
    if native:
        (repository / "rules.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "path": "src/*.py",
                            "rule": "Check the protected value contract.",
                            "merge_system_rule": True,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
    git("add", ".")
    git("-c", "commit.gpgsign=false", "commit", "-qm", "protected policy")
    base = git("rev-parse", "HEAD")
    asset = ".gitlab-ci.yml"
    (repository / asset).write_bytes(b"image: example.invalid/binary-sentinel:1\n#\0tail")
    git("add", asset)
    if not only_binary:
        source.write_text("VALUE = 2\n", encoding="utf-8")
    git("-c", "commit.gpgsign=false", "commit", "-qam", "source change")
    head = git("rev-parse", "HEAD")
    if freshness:
        catalog_tree = git("rev-parse", f"{base}^{{tree}}")
        freshness.target_base = base
        freshness.next_target = git(
            "commit-tree", catalog_tree, "-p", base, "-m", "target advanced"
        )
    if native:
        (repository / "rules.json").write_text('{"exclude":["src/**"]}', encoding="utf-8")
        (policy_directory / "rule.json").write_text(
            json.dumps(
                {
                    "rules": [
                        {
                            "path": "src/*.py",
                            "rule": "Untrusted live rule marker.",
                            "merge_system_rule": True,
                        }
                    ]
                }
            )
        )
        source.write_text("VALUE = 99999\n", encoding="utf-8")
    if runner_include:
        from tests.test_gitlinks import _include_runner_config

        _include_runner_config(repository)

    from tests.test_dlp_historical_replay import DATE_COUNTS

    safe_finding = "Add a test for this value in src/. " + " · ".join(DATE_COUNTS)
    private_diagnostic = "The test covers src/."
    discussion_text = "The private discussion calls for a synthetic audit of this assignment."
    findings = [
        {"path": "src/sample.py", "line": 1, "content": message}
        for message in (safe_finding, discussion_text)
    ]
    # Native peer records for the one known committed patch. The installed
    # toolkit independently calculates and verifies each identity with Git.
    path = "src/sample.py"
    diff = "\n".join(
        (
            f"diff --git a/{path} b/{path}",
            f"--- a/{path}",
            f"+++ b/{path}",
            "@@ -1 +1 @@",
            "-VALUE = 1",
            "+VALUE = 2",
        )
    )
    item_id = sha256("\0".join(("review", "range", path, path)).encode()).hexdigest()
    fingerprint = sha256("\0".join(("range", path, path, diff)).encode()).hexdigest()
    source_digest = sha256()
    for value in (item_id, fingerprint):
        encoded = value.encode()
        source_digest.update(len(encoded).to_bytes(8, "big"))
        source_digest.update(encoded)
    item = {"item_id": item_id, "path": path, "fingerprint": fingerprint}
    preview = {
        "files": [
            {
                "path": path,
                "status": "modified",
                "insertions": 1,
                "deletions": 1,
                "will_review": True,
            },
            {
                "path": asset,
                "status": "binary",
                "will_review": False,
                "exclude_reason": "binary",
                "insertions": 0,
                "deletions": 0,
            },
        ],
        "total_insertions": 1,
        "total_deletions": 1,
        "total_files": 2,
        "reviewable_count": 1,
        "excluded_count": 1,
    }
    model_result = root / "model-result.json"
    payload = {
        "status": "complete",
        "comments": findings,
        "warnings": [],
        "summary": {"test_diagnostic": private_diagnostic},
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "input": {
                **native_range_input(base, head),
                "source_artifact_sha256": source_digest.hexdigest(),
            },
            "execution": {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"},
            "coverage": {
                "selected": [item],
                "completed": [item],
                "excluded": [
                    {
                        "path": asset,
                        "item_id": sha256(
                            "\0".join(("review", "range", asset, asset)).encode()
                        ).hexdigest(),
                        "exclude_reason": "binary",
                    }
                ],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }
    ocr = root / "ocr"
    ocr.write_text(
        f"#!/bin/sh\nexec {shlex.quote(str(python))} -I - "
        f"{shlex.quote(str(model_result))} \"$@\" <<'PY'\n"
        """import json
import subprocess
import sys
from pathlib import Path

fixture = json.loads(Path(sys.argv[1]).read_text())
payload = fixture["payload"]
if sys.argv[2:] == ["--version"]:
    print("ocr", payload["manifest"]["execution"]["ocr_version"])
    raise SystemExit(0)
for option, key in (("--from", "resolved_base"), ("--to", "resolved_head")):
    assert sys.argv[sys.argv.index(option) + 1] == payload["manifest"]["input"][key]
if "--preview" in sys.argv:
    print(json.dumps(fixture["preview"]))
    raise SystemExit(0)
from ocr_toolkit import __version__

assert __version__ == "0.0.dev0"
config = json.loads((Path.home() / ".opencodereview" / "config.json").read_text())
server = config["mcp_servers"]["ocr_toolkit_evidence"]
def exchange(calls):
    requests = [{"id": 1, "method": "initialize", "params": {
        "protocolVersion": "2024-11-05", "capabilities": {},
        "clientInfo": {"name": "synthetic-ci-dlp-peer", "version": "1"},
    }}]
    for index, (name, arguments) in enumerate(calls, 2):
        requests.append({"id": index, "method": "tools/call", "params": {
            "name": name, "arguments": arguments,
        }})
    completed = subprocess.run(
        [server["command"], *server["args"]],
        input="".join(json.dumps({"jsonrpc":"2.0", **request}) + "\\n" for request in requests),
        capture_output=True, text=True, check=True, timeout=15,
    )
    assert "binary-sentinel" not in completed.stdout
    outputs = [json.loads(line)["result"] for line in completed.stdout.splitlines()][1:]
    assert len(outputs) == len(calls) and all(not item.get("isError") for item in outputs)
    return [json.loads(item["content"][0]["text"]) for item in outputs]

summary, listed = exchange([
    ("ocr_toolkit_evidence", {"action":"summary"}),
    ("context_list", {"resource_class":"ci_outcome"}),
])
assert summary["head"] == sys.argv[sys.argv.index("--to") + 1]
records = listed["records"]
if fixture["expected_ci"]:
    record, = records
    fetched, = exchange([("context_get", {"handle": record["handle"]})])
    ci = fetched["record"]["ci_outcome"]
    assert (ci["check"], ci["status"], ci["revision"]) == ("test", "passed", "reviewed_head")
    assert ci["scope"] == {"mode":"declared", "path_prefixes":["src/"]}
else:
    assert records == []
tools = {"ocr_toolkit_evidence": 1, "context_list": 1}
if records:
    tools["context_get"] = 1
payload["tool_calls"] = {"total":sum(tools.values()), "by_tool":tools}
print(json.dumps(payload))
PY
""",
        encoding="utf-8",
    )
    ocr.chmod(0o700)

    finish = datetime.now(UTC).isoformat()
    mr = "/api/v4/projects/7/merge_requests/9"
    original_get = _GitLabHandler.do_GET
    delivered: list[tuple[str, dict]] = []
    plan_requested = analysis in ("plan", "label-plan-draft")
    draft_mode = analysis in ("draft", "label-draft", "label-plan-draft")
    russian = analysis in ("label-draft", "label-plan-draft")
    link_title = "Анализ влияния" if russian else "Impact Analysis"
    one_shot = analysis in ("label", "label-draft", "label-plan-draft", "no-label", "recovery")
    investigate = analysis and analysis != "no-label"
    labels = ["ocr-analysis"] if one_shot and investigate else []
    events = (
        [
            {
                "id": 1,
                "resource_type": "MergeRequest",
                "resource_id": 80,
                "label": {"name": "ocr-analysis", "id": 13},
                "action": "add",
                "user": {"id": 51},
                "created_at": "2026-01-01T10:00:00Z",
            }
        ]
        if labels
        else []
    )
    notes: dict[int, dict] = {}
    drafts: dict[int, dict] = {}
    if freshness:
        notes[800] = {
            "id": 800,
            "author": {"id": 99},
            "body": "<!-- open-code-review-bot -->\nPrevious verified review.",
            "created_at": finish,
            "updated_at": finish,
        }
    with_ci = with_discussion = False

    def respond(peer: _GitLabHandler, payload: object, status: int = 200) -> None:
        data = json.dumps(payload).encode()
        peer.send_response(status)
        peer.send_header("Content-Type", "application/json")
        peer.send_header("Content-Length", str(len(data)))
        peer.end_headers()
        peer.wfile.write(data)

    model_requests: list[str] = []

    def get(peer: _GitLabHandler) -> None:
        url = urlsplit(peer.path)
        if provider_404 and url.path == "/api/v4/models":
            model_requests.append(peer.path)
            assert peer.headers["Authorization"] == "Bearer synthetic-provider-token"
            return respond(peer, {"data": [{"id": "openai/synthetic-model"}]})
        assert peer.headers["PRIVATE-TOKEN"] == "synthetic-gitlab-test-token"
        if freshness and freshness.record_read(peer, url.path):
            return
        if freshness and url.path == mr:
            active = freshness.change if freshness.changed else ""
            target_branch = (
                "other-target"
                if active == "retargeted"
                else "topic-target"
                if freshness.change == "authority"
                else "main"
            )
            source = freshness.next_target if active == "source" else head
            return respond(
                peer,
                {
                    "id": 80,
                    "project_id": 7,
                    "iid": 9,
                    "sha": source,
                    "state": active if active in {"merged", "closed"} else "opened",
                    "source_project_id": 7,
                    "target_project_id": 7,
                    "target_branch": target_branch,
                    "diff_refs": {"base_sha": base, "start_sha": base, "head_sha": source},
                    "author": {"id": 41},
                    "labels": labels,
                    "source_branch": "topic",
                },
            )
        if freshness and peer.path == f"{mr}/versions?per_page=1":
            latest = 18 if freshness.changed and freshness.change == "diff" else 17
            return respond(
                peer,
                [
                    {
                        "id": latest,
                        "head_commit_sha": head,
                        "base_commit_sha": base,
                        "start_commit_sha": base,
                    }
                ],
            )
        if freshness and url.path.startswith("/api/v4/projects/7/repository/branches/"):
            name = url.path.rsplit("/", 1)[1]
            active = freshness.change if freshness.changed else ""
            advance = active in {"target", "reserved", "after", "after-reserved", "partial-write"}
            return respond(
                peer,
                {
                    "name": name,
                    "protected": name != "topic-target"
                    and (name != "main" or active != "protection"),
                    "commit": {"id": freshness.next_target if advance else base},
                },
            )
        if freshness and url.path == "/api/v4/projects/7":
            default = (
                "policy-next"
                if freshness.change == "protection"
                or (freshness.changed and freshness.change == "authority")
                else "main"
            )
            return respond(peer, {"id": 7, "default_branch": default})
        if url.path == "/api/v4/projects/7/pipelines":
            assert parse_qs(url.query)["sha"] == [head]
            respond(peer, [{"id": 10, "sha": head}] if with_ci else [])
        elif url.path == "/api/v4/projects/7/pipelines/10/jobs":
            assert with_ci
            respond(
                peer,
                [
                    {
                        "id": 110,
                        "name": "test",
                        "status": "success",
                        "allow_failure": False,
                        "finished_at": finish,
                        "pipeline": {"id": 10, "sha": head},
                    }
                ],
            )
        elif url.path == "/api/v4/user":
            respond(peer, {"id": 99, "username": "OCR_Bot"})
        elif url.path == f"{mr}/notes":
            respond(peer, list(notes.values()))
        elif url.path.startswith(f"{mr}/notes/"):
            respond(peer, notes[int(url.path.rsplit("/", 1)[1])])
        elif url.path == f"{mr}/draft_notes":
            respond(peer, [{**plain_draft_fields(), **draft} for draft in drafts.values()])
        elif url.path == f"{mr}/resource_label_events":
            respond(peer, events)
        elif url.path == f"{mr}/versions" and "page" in parse_qs(url.query):
            respond(peer, [{"id": 17, "head_commit_sha": head}])
        elif url.path == f"{mr}/discussions":
            respond(
                peer,
                [
                    {
                        "id": "synthetic-thread",
                        "notes": [
                            {**note(1, discussion_text), "created_at": finish, "updated_at": finish}
                        ],
                    }
                ]
                if with_discussion
                else [],
            )
        else:
            original_get(peer)

    def post(peer: _GitLabHandler) -> None:
        if (
            (plan_requested or freshness)
            and native is not None
            and peer.path == "/v1/chat/completions"
        ):
            length = int(peer.headers["Content-Length"])
            assert 0 < length < 2_000_000
            data = peer.rfile.read(length)
            request = json.loads(data)
            analysis_tools = any(
                item["function"]["name"] == "submit_analysis" for item in request["tools"]
            )
            assert (_PLAN_QUOTE in data.decode()) is analysis_tools
            upstream = Request(
                native[1] + "/chat/completions",
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": peer.headers["Authorization"],
                },
            )
            with urlopen(upstream, timeout=45 if freshness else 10) as response:
                try:
                    return respond(peer, json.load(response), 200)
                except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
                    if not freshness:
                        raise
                    return
        assert peer.headers["PRIVATE-TOKEN"] == "synthetic-gitlab-test-token"
        if freshness:
            freshness.record_write(peer)
        assert peer.path in {f"{mr}/discussions", f"{mr}/notes", f"{mr}/draft_notes"}
        payload = json.loads(peer.rfile.read(int(peer.headers["Content-Length"])))
        delivered.append((peer.path, payload))
        new_id = len(delivered) + 1
        if (analysis or freshness) and peer.path == f"{mr}/notes":
            notes[new_id] = {"id": new_id, "author": {"id": 99}, **payload}
        if peer.path == f"{mr}/draft_notes":
            drafts[new_id] = {"id": new_id, "author_id": 99, "merge_request_id": 80, **payload}
            return respond(peer, drafts[new_id], 201)
        respond(
            peer,
            {"id": f"synthetic-discussion-{new_id}", "notes": [{"id": new_id}]}
            if peer.path.endswith("/discussions")
            else {"id": new_id},
            status=201,
        )

    def update(peer: _GitLabHandler) -> None:
        assert peer.headers["PRIVATE-TOKEN"] == "synthetic-gitlab-test-token"
        if freshness:
            freshness.record_write(peer)
        data = json.loads(peer.rfile.read(int(peer.headers.get("Content-Length", "0"))) or b"{}")
        if peer.path == mr:
            assert data == {"remove_labels": "ocr-analysis"}
            if analysis != "recovery" and not provider_404:
                assert any(f"[{link_title}](#note_" in n["body"] for n in notes.values())
            labels.remove("ocr-analysis")
            events.append(
                {
                    **events[0],
                    "id": 2,
                    "action": "remove",
                    "user": {"id": 99},
                    "created_at": "2026-01-01T11:00:00Z",
                }
            )
            return respond(peer, {})
        if peer.path.endswith("/publish"):
            uid = int(peer.path.split("/")[-2])
            draft = drafts.pop(uid)
            assert "open-code-review-analysis-attempt" not in draft["note"]
            visible_id = uid + 100
            notes[visible_id] = {
                "id": visible_id,
                "body": draft["note"],
                "author": {"id": 99},
                "type": "DiffNote" if "position" in draft else None,
                "position": draft.get("position"),
                "created_at": finish,
                "updated_at": finish,
            }
            return respond(peer, {})
        uid = int(peer.path.rsplit("/", 1)[1])
        if peer.command == "DELETE":
            if freshness and peer.path == f"{mr}/notes/{uid}":
                return respond(peer, notes.pop(uid))
            assert peer.path == f"{mr}/draft_notes/{uid}" and not labels
            return respond(peer, drafts.pop(uid))
        assert peer.path == f"{mr}/notes/{uid}"
        notes[uid].update(data)
        respond(peer, notes[uid])

    with monkeypatch.context() as patch:
        if analysis or freshness:
            patch.setattr(_GitLabHandler, "mr_labels", labels, raising=False)
            patch.setattr(_GitLabHandler, "do_PUT", update, raising=False)
            patch.setattr(_GitLabHandler, "do_DELETE", update, raising=False)
        patch.setattr(_GitLabHandler, "do_GET", get)
        patch.setattr(_GitLabHandler, "do_POST", post, raising=False)
        with _https_gitlab(
            root / "tls",
            source_sha=head,
            target_sha=base,
            diff_base_sha=base,
            diff_start_sha=base,
        ) as api_url:
            environment = {
                "HOME": str(root),
                "PATH": os.pathsep.join((str(root), os.environ["PATH"])),
                "NO_PROXY": "localhost,127.0.0.1",
                "SSL_CERT_FILE": os.environ["SSL_CERT_FILE"],
                "GITLAB_CI": "true",
                "GITLAB_API_TOKEN": "synthetic-gitlab-test-token",
                "CI_API_V4_URL": api_url,
                "CI_SERVER_URL": api_url.removesuffix("/api/v4"),
                "CI_PROJECT_ID": "7",
                "CI_MERGE_REQUEST_IID": "9",
                "CI_MERGE_REQUEST_EVENT_TYPE": "detached",
                "CI_MERGE_REQUEST_DIFF_BASE_SHA": base,
                "CI_COMMIT_SHA": head,
                "CI_JOB_ID": "11",
                "CI_PIPELINE_ID": "10",
                "OCR_LLM_MODEL": "openai/synthetic-model",
                "OCR_LLM_PROTOCOL": "openai",
                "OCR_LLM_TOKEN": "synthetic-provider-token",
                "OCR_LLM_URL": "https://provider.example.invalid/v1",
                "OCR_POST_MODE": "direct",
                "OCR_REVIEW_CONTEXT_MODE": "enriched",
                "OCR_REVIEW_DIAGRAM_MODE": "off",
                "OCR_STRICT_POSTING": "true",
            }
            if native:
                binary, gateway = native
                ocr.unlink()
                ocr.symlink_to(binary)
                environment["OCR_LLM_URL"] = gateway
                # Allow just the loopback fixture in the installed URL parser,
                # as in the local reuse probe. Native execution is unchanged.

                environment["OCR_TELEMETRY_ENABLED"] = "false"
                if (
                    not only_binary
                    and not freshness
                    and not provider_404
                    and analysis in (False, True)
                ):
                    environment["CHECK_FILE_PROGRESS"] = "1"
                environment["OCR_STRICT_POSTING"] = "false"
                if analysis:
                    environment.update(
                        OCR_ANALYSIS="label" if one_shot else "true",
                        OCR_REVIEW_LANGUAGE="Russian" if russian else "English",
                        OCR_POST_MODE="draft" if draft_mode else "direct",
                        CI_JOB_TOKEN="synthetic-current-job-token",
                    )
                if freshness:
                    temporary = root / "tmp"
                    temporary.mkdir(mode=0o700)
                    environment.update(
                        OCR_POST_MODE=freshness_mode,
                        OCR_REVIEW_FRESHNESS_SECONDS="0" if freshness.change == "disabled" else "1",
                        OCR_GITLAB_TARGET_PROTECTION_MODE="auto",
                        TMPDIR=str(temporary),
                    )
                result = root / "native.json"
                outputs = ["--result", str(result), "--stderr", str(root / "native.stderr")]
                plan_flags = []
                entry_point = [str(python), "-I", "-c", _LOOPBACK_ENTRY]
                if plan_requested:
                    environment["OCR_LLM_URL"] = api_url.removesuffix("/api/v4") + "/v1"
                    entry_point = [str(cli)]
                if plan_requested:
                    plan = root / "PLAN.md"
                    plan.write_text(_PLAN_QUOTE)
                    plan_flags = (
                        ["--plan", str(plan)] if one_shot else ["--analysis", "--plan", str(plan)]
                    )
                elif analysis == "no-label":
                    plan_flags = ["--plan", "unread-missing.md"]
                review_command = [
                    *entry_point,
                    "review",
                    *outputs,
                    *plan_flags,
                    "--",
                    "--from",
                    base,
                    "--to",
                    head,
                    "--rule",
                    "rules.json",
                    "--format",
                    "json",
                    "--audience",
                    "agent",
                ]
                if freshness:
                    review = freshness.review(review_command, repository, environment)
                    post_args = [str(cli), "post", *outputs]
                    if investigate:
                        post_args.append("--include-analysis")
                    freshness.check_delivery(
                        review, post_args, repository, environment, result, delivered, notes, drafts
                    )
                    assert not list(temporary.glob("ocr-*"))
                    if freshness.change in {"target", "after"}:
                        retry = {**environment, "CI_JOB_ID": "12"}
                        freshness.model_calls = 0
                        _run(review_command, cwd=repository, env=retry)
                        fresh = json.loads(result.read_text())
                        assert (
                            fresh["_ocr_toolkit"]["review"]["target_sha"] == freshness.next_target
                        )
                        assert fresh["status"] == "complete"
                        _run(post_args, cwd=repository, env={**retry, "OCR_EXIT_CODE": "0"})
                        freshness.check_publication(delivered, retry)
                    return
                if provider_404:
                    check_catalog = analysis in ("label", "label-draft")
                    environment.update(
                        OCR_LLM_VALIDATE_MODEL="true" if check_catalog else "false",
                        OCR_LLM_MODELS_URL=api_url + "/models",
                    )
                    failed = subprocess.run(
                        review_command,
                        cwd=repository,
                        env=environment,
                        capture_output=True,
                        timeout=60,
                    )
                    assert failed.returncode == 1, failed.stderr
                    assert b"summary=endpoint-or-model-not-found" in failed.stderr, failed.stderr
                    if check_catalog:
                        assert b"model=openai/synthetic-model model_listed=yes" in failed.stderr, (
                            failed.stderr
                        )
                    else:
                        assert b"model_listed=" not in failed.stderr
                    assert b"model_listed" not in result.read_bytes()
                    if one_shot:
                        assert b"retry_report" not in result.read_bytes()
                        assert b"private-404-marker" not in result.read_bytes()
                    if analysis == "label":
                        # The standard recipe omits Analysis publication. A diagnostic
                        # must not consume the label or touch the reserved draft.
                        reservation = dict(drafts)
                        assert len(reservation) == 1
                        private = subprocess.run(
                            [str(cli), "post", *outputs],
                            cwd=repository,
                            env={**environment, "OCR_EXIT_CODE": "1"},
                            capture_output=True,
                            timeout=60,
                        )
                        assert private.returncode == 1
                        assert b"provider failure (endpoint-or-model-not-found)" in private.stderr
                        assert not notes and labels == ["ocr-analysis"] and drafts == reservation
                    posted = subprocess.run(
                        [str(cli), "post", *outputs, "--include-analysis"],
                        cwd=repository,
                        env={**environment, "OCR_EXIT_CODE": "1"},
                        capture_output=True,
                        timeout=60,
                    )
                    assert posted.returncode == 1, posted.stderr
                    assert b"provider failure (endpoint-or-model-not-found)" in posted.stderr, (
                        posted.stderr
                    )
                    assert b"private-404-marker" not in failed.stderr + posted.stderr
                    assert model_requests == (["/api/v4/models"] if check_catalog else [])
                    assert b"model_listed=" not in posted.stderr
                    assert not drafts and not labels
                    assert len(notes) == int(bool(one_shot and investigate))
                    assert "endpoint-or-model-not-found" not in str(notes)
                    return
                _run(review_command, cwd=repository, env=environment)
                artifact = json.loads(result.read_text())
                coverage = artifact["_ocr_toolkit"]["review_coverage"]
                assert coverage["changed"] == (1 if only_binary else 2)
                assert coverage["exclusion_reasons"]["binary"] == 1
                assert artifact["status"] == ("skipped" if only_binary else "complete")
                assert "binary-sentinel" not in result.read_text()
                if native and not only_binary:
                    runtime = artifact["_ocr_toolkit"]["review_runtime"]
                    assert runtime["instructions_bytes"] > 0
                    assert runtime["tool_reply_bytes"] > 0
                if read_miss_expected and not only_binary:
                    execution = artifact["_ocr_toolkit"]["tool_execution"]
                    assert execution == {
                        "state": "verified",
                        "failed": 1,
                        "read_misses": 1,
                        "read_miss_breakdown": {"missing_file": 1, "past_end": 0},
                    }
                    assert "terminal-missing.py" not in result.read_text()
                post_args = [str(cli), "post", *outputs]
                if investigate:
                    admitted = artifact["toolkit_analysis"]
                    assert admitted["budget"] == 100_000
                    assert admitted["status"] == "completed"
                    assert admitted["declared_completion"] == "partial"
                    assert "The configured value increased." in admitted["markdown"]
                    if plan_requested:
                        assert admitted["report_filter"] == {
                            "action": "edited",
                            "reason": "plan_quote",
                            "omissions": 1,
                        }
                        assert _PLAN_QUOTE not in result.read_text()
                    assert "analysis_raw" not in artifact and "analysis_meta" not in artifact
                    post_args.append("--include-analysis")
                else:
                    assert "toolkit_analysis" not in artifact
                if analysis == "recovery":
                    from ocr_qualification.peer import _StubHandler

                    before_recovery = tuple(_StubHandler.request_stages)
                    assert len(drafts) == 1 and not notes
                    retry = {**environment, "CI_JOB_ID": "12", "CI_JOB_TOKEN": "synthetic-next-job"}
                    repeated = subprocess.run(
                        review_command, cwd=repository, env=retry, capture_output=True, timeout=60
                    )
                    assert repeated.returncode == 1, repeated.stderr
                    recovered = json.loads(result.read_text())
                    assert (
                        recovered["toolkit_analysis_recovery"]["analysis"]["status"]
                        == "interrupted"
                    )
                    status = subprocess.run(
                        post_args,
                        cwd=repository,
                        env={**retry, "OCR_EXIT_CODE": "1"},
                        capture_output=True,
                        timeout=60,
                    )
                    assert status.returncode == 1 and not drafts and not labels, status.stderr
                    assert tuple(_StubHandler.request_stages) == before_recovery
                    (notice,) = notes.values()
                    assert (
                        "Interrupted" in notice["body"] and "configured value" not in notice["body"]
                    )
                    return
                _run(post_args, cwd=repository, env=environment)
                assert "binary-sentinel" not in str(delivered)
                if not only_binary:
                    (summary,) = (
                        [row["body"] for row in notes.values() if "#note_" in row["body"]]
                        if investigate
                        else [item["body"] for route, item in delivered if route == f"{mr}/notes"]
                    )
                    parsed = parse_publication(summary)
                    assert parsed and parsed["coverage"]["excluded"] == 1
                    assert parsed["coverage"]["completed"] == 1
                    if native:
                        assert parsed["review_runtime"] == runtime
                    if read_miss_expected:
                        assert (
                            "- Пропуски чтения OCR: 1" if russian else "- OCR read misses: 1"
                        ) in summary
                        assert "terminal-missing.py" not in summary
                    if investigate:
                        assert len(notes) == (3 if draft_mode else 2) and not labels and not drafts
                        (report,) = [
                            row
                            for row in notes.values()
                            if row["body"].startswith("<!-- open-code-review-analysis ")
                        ]
                        assert f"[{link_title}](#note_{report['id']})" in summary
                        assert "The configured value increased." not in summary
                        assert "The configured value increased." in report["body"]
                        if plan_requested:
                            from ocr_toolkit.common.catalogs import catalog

                            notice = catalog("reporting", "ru" if russian else "en")[
                                "report_edited_plan_quote"
                            ]
                            assert notice.format(count=1) in report["body"]
                            assert _PLAN_QUOTE not in report["body"]
                        assert "100,000" in report["body"]
                        assert (
                            "Частичная проверка" if russian else "Partial verification"
                        ) in report["body"]
                        assert "GIT_CONFIG_COUNT" not in report["body"]
                        trigger = "Метка MR" if russian else "MR label"
                        assert (trigger in report["body"]) == one_shot
                    else:
                        assert "Behavior/Impact Analysis" not in summary
                    assert any(
                        "Check the updated value." in item.get("body", item.get("note", ""))
                        for route, item in delivered
                        if route in {f"{mr}/discussions", f"{mr}/draft_notes"}
                    )
                return
            for scenario in ("without-ci", "with-ci", "with-protected-discussion"):
                with_ci = scenario != "without-ci"
                with_discussion = scenario == "with-protected-discussion"
                model_matches = scenario != "without-ci"
                payload["llm"] = {
                    "model": environment["OCR_LLM_MODEL"]
                    if model_matches
                    else "openai/another-model"
                }
                model_result.write_text(
                    json.dumps({"payload": payload, "preview": preview, "expected_ci": with_ci}),
                    encoding="utf-8",
                )
                delivered.clear()
                result = root / f"{scenario}.json"
                stderr = root / f"{scenario}.stderr"
                output_args = ["--result", str(result), "--stderr", str(stderr)]
                _run(
                    [
                        str(cli),
                        "review",
                        *output_args,
                        "--",
                        "--from",
                        base,
                        "--to",
                        head,
                        "--format",
                        "json",
                    ],
                    cwd=repository,
                    env=environment,
                )
                raw = result.read_text(encoding="utf-8")
                artifact = json.loads(raw)
                assert stat.S_IMODE(result.stat().st_mode) == 0o600
                metadata = artifact["_ocr_toolkit"]
                assert metadata.get("review_model") == (
                    environment["OCR_LLM_MODEL"] if model_matches else None
                )
                assert metadata["review"]["diff_base_sha"] == base
                assert metadata["review"]["source_sha"] == head
                assert metadata["schema_version"] == 16
                coverage = metadata["review_coverage"]
                assert (coverage["state"], coverage["changed"], coverage["excluded"]) == (
                    "partial",
                    2,
                    1,
                )
                assert coverage["exclusion_reasons"]["binary"] == 1
                assert "binary-sentinel" not in raw
                assert metadata["context"]["per_source"]["forge:ci_outcomes"] == (
                    "complete" if with_ci else "partial"
                )
                publication = metadata["publication"]
                _run([str(cli), "post", *output_args], cwd=repository, env=environment)
                inline_bodies = [
                    item["body"] for path, item in delivered if path == f"{mr}/discussions"
                ]
                summary_bodies = [item["body"] for path, item in delivered if path == f"{mr}/notes"]
                assert len(summary_bodies) == 1
                parsed = parse_publication(summary_bodies[0])
                assert parsed and parsed["coverage"]["excluded"] == 1
                assert parsed["coverage"]["selected"] == parsed["coverage"]["completed"] == 1
                assert (
                    "- Review model v1: `openai/synthetic-model`" in summary_bodies[0]
                ) == model_matches
                assert "openai/another-model" not in summary_bodies[0]
                assert len(inline_bodies) == (1 if with_discussion else 2)
                assert safe_finding in inline_bodies[0]
                if with_discussion:
                    assert artifact["comments"] == findings[:1]
                    assert discussion_text not in raw
                    assert discussion_text not in json.dumps(delivered)
                    assert publication["state"] == "publication-filtered"
                    assert publication["retained"] == {"comments": 1, "warnings": 0}
                    assert publication["omitted"] == {"comments": 1, "warnings": 0, "fields": 1}
                    assert publication["reason_counts"]["forbidden"] == 1
                    assert publication["source_attribution"]["counts"]["forge_discussions"] == 1
                    assert publication["source_attribution"]["counts"]["ci_outcomes"] == 0
                    assert (
                        "DLP-admitted subset: 1 finding(s) and 0 warning(s). "
                        "Omitted before posting: 1 finding(s)" in summary_bodies[0]
                    )
                else:
                    assert artifact["comments"] == findings
                    assert artifact["summary"]["test_diagnostic"] == private_diagnostic
                    assert publication == {"schema": "ocr.publication/v2", "state": "passed"}
                    assert "ocr-toolkit-signal" not in summary_bodies[0]
                    assert discussion_text in inline_bodies[1]


def _run(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    timeout: int = 120,
) -> str:
    """Run one bounded integration command and return its standard output."""

    completed = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        check=False,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    assert completed.returncode == 0, (
        f"command failed ({completed.returncode}): {command!r}\n"
        f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
    )
    return completed.stdout


@pytest.fixture(scope="module")
def installed_artifacts(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path]:
    """Build a direct wheel and a wheel rebuilt from the local source distribution."""

    root = tmp_path_factory.mktemp("installed-policy-artifacts")
    direct = root / "direct"
    source = root / "source"
    rebuilt = root / "rebuilt"
    direct.mkdir()
    source.mkdir()
    rebuilt.mkdir()
    runtime_requirements = root / "runtime-requirements.txt"
    uv_binary = shutil.which("uv")
    assert uv_binary is not None
    _run(
        [
            uv_binary,
            "export",
            "--frozen",
            "--no-default-groups",
            "--no-emit-project",
            "--format",
            "requirements-txt",
            "--output-file",
            str(runtime_requirements),
        ],
        cwd=PROJECT_ROOT,
    )
    # Hatch writes the synthetic version into its source tree. Never change
    # the active editable CLI's history identity while testing distributions.
    staging = root / "source-inputs"
    shutil.copytree(
        PROJECT_ROOT / "src",
        staging / "src",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "_version.py"),
        symlinks=True,
    )
    for name in ("pyproject.toml", "README.md", "LICENSE", ".gitignore"):
        shutil.copy2(PROJECT_ROOT / name, staging / name)
    environment = dict(os.environ)
    environment.update(
        {
            "SETUPTOOLS_SCM_PRETEND_VERSION": ARTIFACT_VERSION,
            "SOURCE_DATE_EPOCH": _run(
                ["git", "show", "-s", "--format=%ct", "HEAD"], cwd=PROJECT_ROOT
            ).strip(),
        }
    )
    _run(
        [
            sys.executable,
            "-m",
            "build",
            "--no-isolation",
            "--wheel",
            "--outdir",
            str(direct),
        ],
        cwd=staging,
        env=environment,
    )
    _run(
        [
            sys.executable,
            "-m",
            "build",
            "--no-isolation",
            "--sdist",
            "--outdir",
            str(source),
        ],
        cwd=staging,
        env=environment,
    )
    sdist = next(source.glob("*.tar.gz"))
    extracted = root / "extracted"
    with tarfile.open(sdist, "r:gz") as archive:
        archive.extractall(extracted, filter="data")
    source_root = next(path for path in extracted.iterdir() if path.is_dir())
    _run(
        [
            sys.executable,
            "-m",
            "build",
            "--no-isolation",
            "--wheel",
            "--outdir",
            str(rebuilt),
        ],
        cwd=source_root,
        env=environment,
    )
    return next(direct.glob("*.whl")), next(rebuilt.glob("*.whl")), runtime_requirements


@pytest.fixture(scope="module")
def installed_without_dependencies(
    installed_artifacts: tuple[Path, Path, Path], tmp_path_factory: pytest.TempPathFactory
) -> Path:
    """Share one wheel-only interpreter between read-only missing-dependency probes."""

    uv_binary = shutil.which("uv")
    assert uv_binary is not None
    root = tmp_path_factory.mktemp("missing-runtime-dependencies")
    environment = root / "venv"
    _run(
        [uv_binary, "venv", "--python", sys.executable, "--no-project", str(environment)],
        cwd=root,
    )
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    _run(
        [
            uv_binary,
            "pip",
            "install",
            "--python",
            str(python),
            "--no-deps",
            str(installed_artifacts[0]),
        ],
        cwd=root,
    )
    return python


def test_installation_without_runtime_lock_fails_functional_mcp_probe(
    installed_without_dependencies: Path, tmp_path: Path
) -> None:
    """The historical wheel-only recipe must fail in a clean interpreter."""

    python = installed_without_dependencies
    probe = subprocess.run(
        [str(python), "-I", str(PROJECT_ROOT / "scripts" / "installed_runtime_smoke.py")],
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PATH": ""},
        check=False,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert probe.returncode != 0
    assert "No module named 'mcp'" in probe.stderr


def _install_artifact(artifact: Path, requirements: Path, root: Path) -> tuple[Path, Path]:
    """Install a wheel without inheriting shared Linux interpreter permissions."""
    uv = shutil.which("uv")
    assert uv is not None
    environment = root / "venv"
    _run([uv, "venv", "--python", sys.executable, "--no-project", str(environment)], cwd=root)
    binary_directory = environment / ("Scripts" if os.name == "nt" else "bin")
    python = binary_directory / ("python.exe" if os.name == "nt" else "python")
    if sys.platform == "linux":
        # uv links to the host tool cache. Never chmod the shared target.
        private_python = binary_directory / "private-python"
        shutil.copyfile(python, private_python)
        private_python.chmod(0o700)
        private_python.replace(python)
    cli = binary_directory / ("ocr-ci.exe" if os.name == "nt" else "ocr-ci")
    _run(
        [
            uv,
            "pip",
            "install",
            "--python",
            str(python),
            "--require-hashes",
            "--only-binary",
            ":all:",
            "--index-url",
            "https://pypi.org/simple",
            "--requirement",
            str(requirements),
        ],
        cwd=root,
    )
    _run([uv, "pip", "install", "--python", str(python), "--no-deps", str(artifact)], cwd=root)
    _run([uv, "pip", "check", "--python", str(python)], cwd=root)
    return python, cli


@pytest.fixture(scope="module")
def installed_wheel(
    installed_artifacts: tuple[Path, Path, Path], tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, Path]:
    wheel, _, requirements = installed_artifacts
    return _install_artifact(wheel, requirements, tmp_path_factory.mktemp("installed-wheel"))


@pytest.fixture(scope="module")
def installed_rebuilt_wheel(
    installed_artifacts: tuple[Path, Path, Path], tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, Path]:
    _, rebuilt, requirements = installed_artifacts
    return _install_artifact(
        rebuilt, requirements, tmp_path_factory.mktemp("installed-rebuilt-wheel")
    )


def test_installed_ocr_patch_floor(installed_wheel, installed_rebuilt_wheel, tmp_path):
    """Both distributions enforce the same floor with no separate setup step."""
    from tests.test_evidence_repository import git

    root = tmp_path / "work"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "commit", "--allow-empty", "-m", "base")
    (root / "app.py").write_text("value = 1\n")
    git(root, "add", "app.py")
    git(root, "commit", "-m", "add module")
    (root / "app.py").write_text("value = 2\n")
    env = {
        "HOME": str(tmp_path),
        "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
        "OCR_LLM_URL": "https://model.example.invalid/v1",
        "OCR_LLM_TOKEN": "synthetic-token",
        "OCR_LLM_PROTOCOL": "openai",
        "OCR_LLM_MODEL": "synthetic-model",
        "OCR_REVIEW_DIAGRAM_MODE": "off",
    }
    binary = tmp_path / "ocr"
    binary.write_text(
        '#!/bin/sh\nif [ "$1" = "--version" ]; then echo "ocr $TEST_PATCH"; exit 0; fi\n'
        f'touch "{tmp_path}/unexpected-dispatch"\nexit 1\n'
    )
    binary.chmod(0o700)
    for _, cli in (installed_wheel, installed_rebuilt_wheel):
        for patch in ("1.14.11", "1.14.17", "1.15.999"):
            for args in (
                ["preflight"],
                ["preflight", "--local"],
                ["local", "commit", "HEAD"],
                ["local", "range", "HEAD^", "HEAD"],
                ["local", "workspace"],
            ):
                run = subprocess.run(
                    [str(cli), *args],
                    env={**env, "TEST_PATCH": patch},
                    cwd=root,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                assert run.returncode == (1 if args[0] == "preflight" else 2), run.stderr
                assert f"unqualified Open Code Review version {patch}" in run.stderr, run.stderr
                assert "1.15.0" in run.stderr
                assert not (tmp_path / "unexpected-dispatch").exists()
        for patch in dict.fromkeys(("1.15.0", RECOMMENDED_OCR_VERSION)):
            accepted = _run(
                [str(cli), "preflight", "--local"], env={**env, "TEST_PATCH": patch}, cwd=root
            )
            assert f"binary validated: {patch}" in accepted


def test_installed_telemetry_cli(
    installed_wheel: tuple[Path, Path],
    installed_rebuilt_wheel: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collect, update and render offline with both published package forms."""

    calls: list[str] = []
    project_model, publication_model = "openai/synthetic-model", "openai/synthetic-run-model"
    initial = {
        project_model: {"prompt": "0.001", "completion": "0.002"},
        publication_model: {"prompt": "0.002", "completion": "0.004"},
    }
    refreshed = {
        project_model: {"prompt": "0.003", "completion": "0.005"},
        publication_model: {"prompt": "0.004", "completion": "0.006"},
    }
    catalogs = {
        "/api/v4/models": initial,
        "/api/v4/models/partial": {publication_model: refreshed[publication_model]},
        "/api/v4/models/outage": None,
        "/api/v4/models/empty": {},
        "/api/v4/models/reappeared": refreshed,
    }

    def catalog(handler: _GitLabHandler) -> None:
        calls.append(handler.path)
        rates = catalogs[handler.path]
        if rates is None:
            handler.send_error(503)
            return
        body = json.dumps(
            {"data": [{"id": model, "pricing": pricing} for model, pricing in rates.items()]}
        ).encode()
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    monkeypatch.setattr(_GitLabHandler, "do_GET", catalog)
    with _https_gitlab(tmp_path / "prices-tls") as api_root:
        for name, (python, cli) in (("wheel", installed_wheel), ("sdist", installed_rebuilt_wheel)):
            root = tmp_path / name
            root.mkdir(mode=0o700)
            _run(
                [
                    str(python),
                    "-I",
                    str(PROJECT_ROOT / "tests/providers/installed_telemetry.py"),
                    str(cli),
                ],
                cwd=root,
                env={
                    "HOME": str(root),
                    "PATH": "",
                    "SSL_CERT_FILE": os.environ["SSL_CERT_FILE"],
                    "OCR_LLM_MODELS_URL": f"{api_root}/models",
                    "OCR_LLM_TOKEN": "synthetic-catalog-test",
                },
            )
            assert calls == [
                "/api/v4/models",
                "/api/v4/models/partial",
                "/api/v4/models/outage",
                "/api/v4/models/outage",
                "/api/v4/models/outage",
                "/api/v4/models/empty",
                "/api/v4/models/reappeared",
                "/api/v4/models",
                "/api/v4/models",
            ]
            calls.clear()


def test_installed_wheel_passes_release_federation_smoke(installed_wheel, tmp_path):
    python, _ = installed_wheel
    result = _run([str(python), "-I", str(RUNTIME_SMOKE)], cwd=tmp_path)
    assert json.loads(result) == {"installed_runtime_smoke": "ok"}


def test_installed_ci_selectors_preserve_gitlab_findings_and_private_result(
    installed_wheel: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _check_installed_ci_selector_dlp(tmp_path / "ci-selector-dlp", *installed_wheel, monkeypatch)


def test_installed_wheel_and_sdist_expose_target_policy_through_real_mcp(
    installed_wheel: tuple[Path, Path],
    installed_rebuilt_wheel: tuple[Path, Path],
    tmp_path: Path,
) -> None:
    """Prove both package paths under hostile imports, private state, and stdio MCP."""

    git_binary = shutil.which("git")
    assert git_binary is not None

    def check_installation(label: str) -> None:
        """Keep each distribution's HOME, executable, checkout and evidence private."""
        root = tmp_path / label
        root.mkdir(mode=0o700)
        python, cli = installed_wheel if label == "wheel" else installed_rebuilt_wheel
        binary_directory = python.parent
        installed_version = _run(
            [str(python), "-I", "-c", "import ocr_toolkit; print(ocr_toolkit.__version__)"],
            cwd=root,
            env={"HOME": str(root), "PATH": ""},
        ).strip()
        assert installed_version == ARTIFACT_VERSION
        version_text = _run(
            [str(cli), "--version"],
            cwd=root,
            env={"HOME": str(root), "PATH": str(binary_directory)},
        )
        assert version_text.strip() == f"ocr-ci {ARTIFACT_VERSION}"
        help_text = _run(
            [str(cli), "--help"],
            cwd=root,
            env={"HOME": str(root), "PATH": str(binary_directory)},
        )
        assert "review" in help_text and "post" in help_text
        assert "dlp-audit" in help_text
        audit_output = _run(
            [
                str(python),
                "-I",
                str(PROJECT_ROOT / "tests" / "installed_dlp_audit.py"),
                str(cli),
                str(root / "audit"),
            ],
            cwd=root,
            env={"HOME": str(root), "PATH": ""},
            timeout=120,
        )
        assert json.loads(audit_output) == {
            "installed_audit": True,
            "private": True,
            "raw_removed": True,
        }
        config_home = root / "config-home"
        config_environment = {
            "HOME": str(config_home),
            "OCR_LLM_MAX_COMPLETION_TOKENS": "4096",
            "OCR_LLM_MODEL": "openai/gpt-test",
            "OCR_LLM_PROTOCOL": "openai",
            "OCR_LLM_TOKEN": "installed-test-token",
            "OCR_LLM_URL": "https://gateway.example/v1/chat/completions",
            "PATH": str(binary_directory),
        }
        _run([str(cli), "configure"], cwd=root, env=config_environment)
        generated_config = json.loads(
            (config_home / ".opencodereview" / "config.json").read_text(encoding="utf-8")
        )
        assert generated_config["effort"] == "medium"
        assert generated_config["llm"]["url"] == "https://gateway.example/v1"
        assert generated_config["llm"]["extra_body"] == {"max_completion_tokens": 4096}
        protocol_environment = {
            "HOME": str(root / "home"),
            "PATH": os.pathsep.join(
                dict.fromkeys((str(Path(git_binary).parent), "/usr/bin", "/bin"))
            ),
        }
        output = _run(
            [
                str(python),
                "-I",
                str(HELPER),
                str(root / "synthetic-repository"),
                installed_version,
            ],
            cwd=root,
            env=protocol_environment,
        )
        receipt = json.loads(output)
        assert receipt["installed_version"] == ARTIFACT_VERSION
        assert 0 < receipt["bootstrap_chars"] <= 2_300
        assert receipt["bootstrap_truncated"] is False
        assert receipt["base"] != receipt["policy_sha"] != receipt["head"]
        assert receipt["merge_request_context"] == {
            "contract": "review.merge-request-context/v1",
            "records": 1,
            "trust": "invocation",
            "content_role": "untrusted_data",
            "authoritative_for_actions": False,
        }
        assert receipt["policy"] == {
            "accepted_decisions": 1,
            "guidance_documents": 3,
            "structured_target_records": 4,
            "legacy_text_records": 0,
            "target_only": True,
            "authoritative_for_actions": False,
        }
        assert receipt["prioritized_template"] == {
            "component": "late/templates",
            "detection": "jinja-extension",
            "engine": "jinja2",
            "provenance": "framework plugin:jinja2",
            "rendered_extension": ".conf",
        }
        assert receipt["private_modes"] is True
        assert receipt["read_only"] is True
        assert receipt["repository_clean"] is True
        local_output = _run(
            [
                str(python),
                "-I",
                str(PROJECT_ROOT / "tests" / "providers" / "installed_local_review.py"),
                str(root / "local-review"),
                str(cli),
            ],
            cwd=root,
            env=protocol_environment,
            timeout=300,
        )
        assert json.loads(local_output) == {
            "verified": True,
            "forged_usage_rejected": True,
            "ci_identity_ignored": True,
            "debug_parity": True,
            "progress_parity": True,
            "diagrams": True,
        }

    with ThreadPoolExecutor(max_workers=2) as pool:
        for future in [pool.submit(check_installation, label) for label in ("wheel", "sdist")]:
            future.result()


def test_installed_runtime_smoke_fails_without_runtime_dependencies(
    installed_without_dependencies: Path, tmp_path: Path
) -> None:
    """Prove the functional smoke detects a wheel installed without its runtime lock."""

    root = tmp_path / "missing-runtime-dependencies"
    root.mkdir(mode=0o700)
    python = installed_without_dependencies
    binary_directory = python.parent
    completed = subprocess.run(
        [str(python), "-I", str(RUNTIME_SMOKE)],
        cwd=root,
        env={"HOME": str(root), "PATH": str(binary_directory)},
        check=False,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert completed.returncode != 0
    assert "No module named 'mcp'" in completed.stderr
    assert "installed_runtime_smoke" not in completed.stdout


@pytest.mark.parametrize(
    ("only_binary", "analysis", "runner_include", "change", "mode"),
    [
        pytest.param(True, False, False, None, "direct", id="binary-only"),
        pytest.param(False, False, False, None, "direct", id="mixed"),
        pytest.param(False, True, False, None, "direct", id="analysis"),
        pytest.param(False, True, True, None, "direct", id="analysis-runner-include"),
        pytest.param(False, "label", False, None, "direct", id="analysis-label"),
        pytest.param(False, "draft", False, None, "draft", id="analysis-draft"),
        pytest.param(False, "label-draft", False, None, "draft", id="analysis-label-draft"),
        pytest.param(False, "plan", False, None, "direct", id="analysis-plan"),
        pytest.param(
            False, "label-plan-draft", False, None, "draft", id="analysis-label-plan-draft"
        ),
        pytest.param(False, "no-label", False, None, "direct", id="analysis-no-label"),
        pytest.param(False, "recovery", False, None, "direct", id="analysis-recovery"),
        *(
            pytest.param(False, False, False, change, mode, id=f"freshness-{change}-{mode}")
            for change, mode in (
                ("target", "direct"),
                ("target", "draft"),
                ("after", "direct"),
                ("after", "draft"),
                ("retargeted", "direct"),
                ("diff", "direct"),
                ("source", "draft"),
                ("protection", "draft"),
                ("authority", "direct"),
                ("merged", "direct"),
                ("closed", "draft"),
                ("unchanged", "direct"),
                ("disabled", "draft"),
                ("unavailable", "direct"),
                ("timeout", "direct"),
                ("partial-write", "draft"),
            )
        ),
        pytest.param(False, "plan", False, "target", "direct", id="freshness-plan-target"),
        pytest.param(
            False, "label-plan-draft", False, "reserved", "draft", id="freshness-label-reserved"
        ),
        pytest.param(
            False,
            "label-plan-draft",
            False,
            "after-reserved",
            "draft",
            id="freshness-label-after-reserved",
        ),
    ],
)
def test_installed_native_binary_gitlab(
    tmp_path,
    installed_wheel,
    monkeypatch,
    qualified_native_ocr,
    only_binary,
    analysis,
    runner_include,
    change,
    mode,
):
    """Distinguish a complete primary review from a skipped native investigation."""
    binary, version = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    read_miss_expected = supports_native_capability(version, "file_read_misses")
    monkeypatch.syspath_prepend(str(PROJECT_ROOT / "scripts"))
    from ocr_qualification import peer

    requests = []
    freshness = FreshnessCase(change) if change else None

    def reply(request):
        requests.append(json.dumps(request))
        step = len(requests)
        if freshness:
            freshness.model_calls += 1
            step = freshness.model_calls
        if step == 1:
            return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"
        if step == 2:
            return {
                "name": "ocr_toolkit_evidence",
                "arguments": '{"action":"list","kind":"ci.image","ref":"head"}',
            }, "images"
        if step == 3:
            response = next(
                item for item in request["messages"] if item.get("tool_call_id") == "images"
            )
            assert json.loads(response["content"])["records"] == []
            if freshness and not analysis:
                freshness.hold_model()
            finding = {
                "path": "src/sample.py",
                "content": "Check the updated value.",
                "existing_code": "VALUE = 2",
                "category": "maintainability",
                "severity": "low",
            }
            return {
                "name": "code_comment",
                "arguments": json.dumps({"comments": [finding]}),
            }, "comment"
        if read_miss_expected and step == 4:
            return {
                "name": "file_read",
                "arguments": '{"file_path":"terminal-missing.py"}',
            }, "read-miss"
        return {"name": "task_done", "arguments": "{}"}, "done"

    observations = []
    report = "The configured value increased."
    if analysis in ("plan", "label-plan-draft"):
        report = _PLAN_QUOTE + "\n\n" + report
    inspect_source = source_probe("src/sample.py", observations, report)

    def inspect_analysis(request):
        if freshness:
            freshness.hold_model()
        return inspect_source(request)

    with peer._stub_gateway(tool_script=reply, analysis_script=inspect_analysis) as gateway:
        _check_installed_ci_selector_dlp(
            tmp_path / "binary",
            *installed_wheel,
            monkeypatch,
            native=(binary, gateway),
            only_binary=only_binary,
            analysis=analysis,
            runner_include=runner_include,
            read_miss_expected=read_miss_expected,
            freshness=freshness,
            freshness_mode=mode,
        )
        assert (peer._StubHandler.request_count == 0) == only_binary
        if freshness:
            assert freshness.model_waiting.is_set()
            return
        assert peer._StubHandler.request_stages.count("analysis") == (
            2 if analysis and analysis != "no-label" else 0
        )
    if analysis and analysis != "no-label":
        (observed,) = observations
        assert "VALUE = 2" in observed and "binary-sentinel" not in observed
    assert "binary-sentinel" not in str(requests)
    if not only_binary:
        assert "VALUE = 2" in str(requests)
        assert "VALUE = 99999" not in str(requests)
        assert "Untrusted live rule marker." not in str(requests)
        assert "Check the protected value contract." in str(requests)


@pytest.mark.parametrize("analysis", [False, True, "no-label", "label", "label-draft"])
def test_installed_provider_failure_reaches_post(
    tmp_path, installed_wheel, monkeypatch, qualified_native_ocr, analysis
):
    """Keep 404 guidance in the job through native failure and signed label recovery."""

    binary, _ = qualified_native_ocr("OCR_GITLINK_QUALIFY_BINARY")
    monkeypatch.syspath_prepend(str(PROJECT_ROOT / "scripts"))
    from ocr_qualification import peer

    def reject(handler):
        """Return a synthetic terminal provider failure without an inference result."""

        handler.send_error(404, "private-404-marker")

    monkeypatch.setattr(peer._StubHandler, "do_POST", reject)
    with peer._stub_gateway() as gateway:
        _check_installed_ci_selector_dlp(
            tmp_path / "failure",
            *installed_wheel,
            monkeypatch,
            native=(binary, gateway),
            analysis=analysis,
            provider_404=True,
        )


def test_installed_post_refuses_workspace_without_mr_access(installed_wheel, tmp_path, monkeypatch):
    """The authenticated posting client must stop after GET /user in either mode."""
    from ocr_toolkit.evidence.workspace import capture_workspace
    from ocr_toolkit.workspace_review import publish_result
    from tests.test_ocr_compat import load_script

    _, cli = installed_wheel
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "home")
    repo, _, _ = compat.execution._synthetic_repo(tmp_path, env)
    (repo / "example.py").write_text("value = 3\n")
    success = tmp_path / "review.json"
    failure = tmp_path / "failure.json"
    mixed = tmp_path / "mixed.json"
    with capture_workspace(repo) as snapshot:
        publish_result(
            success, snapshot, {"status": "complete", "comments": [{"content": "private finding"}]}
        )
        publish_result(failure, snapshot, None)
        mixed.write_text(
            json.dumps(
                {
                    **json.loads(success.read_text()),
                    "_ocr_toolkit": {"schema_version": 15},
                    "comments": [{"content": "private finding"}],
                }
            )
        )
    calls = []

    def serve(peer):
        calls.append((peer.command, peer.path))
        body = b'{"id":99,"username":"review-bot"}'
        peer.send_response(200)
        peer.send_header("Content-Type", "application/json")
        peer.send_header("Content-Length", str(len(body)))
        peer.end_headers()
        peer.wfile.write(body)

    for method in ("GET", "POST", "PUT", "DELETE", "PATCH"):
        monkeypatch.setattr(_GitLabHandler, f"do_{method}", serve, raising=False)

    with _https_gitlab(tmp_path / "tls") as api:
        environment = dict(
            env,
            SSL_CERT_FILE=os.environ["SSL_CERT_FILE"],
            NO_PROXY="localhost,127.0.0.1",
            CI_SERVER_URL=api.removesuffix("/api/v4"),
            CI_PROJECT_ID="7",
            CI_MERGE_REQUEST_IID="9",
            CI_MERGE_REQUEST_EVENT_TYPE="detached",
            CI_COMMIT_SHA=snapshot.head,
            CI_MERGE_REQUEST_DIFF_BASE_SHA=snapshot.base,
            GITLAB_API_TOKEN="synthetic-gitlab-test-token",
        )
        for mode in ("draft", "direct"):
            for result, code in ((success, "0"), (failure, "2"), (mixed, "1")):
                calls.clear()
                run = subprocess.run(
                    [str(cli), "post", "--result", str(result), "--include-analysis"],
                    cwd=repo,
                    env={**environment, "OCR_POST_MODE": mode, "OCR_EXIT_CODE": code},
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                assert run.returncode == 1 and "workspace review is private" in run.stderr, (
                    run.stderr
                )
                assert "private finding" not in run.stdout + run.stderr
                assert calls == [("GET", "/api/v4/user")]


def test_installed_local_sources_and_analysis(request, tmp_path, monkeypatch, qualified_native_ocr):
    """Use the installed command and a verified local HTTPS provider, with no runtime patches."""
    import re
    import sysconfig

    from tests.test_analysis_plan_wire import CLAIM, COMPARISON, MODEL, _answer
    from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab
    from tests.test_ocr_compat import load_script

    binary, version = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    from ocr_toolkit.providers.plan_requests import supports_plan

    assert supports_plan(version)
    if (PROJECT_ROOT / "src" / "ocr_toolkit").is_dir():
        _, cli = request.getfixturevalue("installed_wheel")
    else:
        # Offline, tests-only container with the built wheel already installed.
        cli = Path(sysconfig.get_path("scripts")) / "ocr-ci"
    assert cli.is_file()
    compat = load_script()
    home = tmp_path / "home"
    env = compat.execution._isolated_probe_environment(home)
    repo, base, head = compat.execution._synthetic_repo(
        tmp_path, env, baseline="def value(n=1): return n\n", changed="def value(n=2): return n\n"
    )
    for key in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        env.pop(key)
    (repo / "example.py").write_text("def value(n=3): return n\n")
    (repo / "new.py").write_text("additional = True\n")
    (repo / "PLAN.md").write_text(CLAIM)
    (tmp_path / "ocr").symlink_to(Path(binary).resolve())
    env.update(
        PATH=str(tmp_path) + os.pathsep + str(cli.parent) + os.pathsep + env["PATH"],
        OCR_LLM_MODEL=MODEL,
        OCR_LLM_TOKEN="synthetic-token",
        OCR_LLM_PROTOCOL="openai",
        OCR_REVIEW_EFFORT="low",
        OCR_REVIEW_DIAGRAM_MODE="off",
        OCR_TELEMETRY_ENABLED="false",
    )
    input_index = (repo / ".git/index").read_bytes()
    reports = home / ".ocr-toolkit" / "reports"
    events = []

    def serve(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        body = json.loads(raw)
        tools = {t["function"]["name"] for t in body["tools"]}
        messages = body["messages"]
        analysis = "submit_analysis" in tools
        events.append(
            (
                analysis,
                CLAIM in raw.decode(),
                self.headers.get("Authorization"),
                json.dumps(messages),
            )
        )
        called = [m for m in messages if m["role"] == "tool"]
        if analysis and not called:
            name, args = "file_read", {"side": "new", "file_path": "example.py", "start_line": 1}
        elif analysis:
            obs = re.search(r"\bobs-\d+\b", json.dumps(called))
            assert obs
            name, args = (
                "submit_analysis",
                {
                    "declared_completion": "partial",
                    "markdown": f"Observed value change. [[{obs.group()}]]\n\n"
                    + (CLAIM + "\n\n" if CLAIM in raw.decode() else "")
                    + COMPARISON,
                },
            )
        elif not called:
            name, args = "ocr_toolkit_evidence", {"action": "summary"}
        else:
            name, args = "task_done", {}
        answer = json.dumps(_answer("openai", name, args, len(events))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)

    monkeypatch.setattr(_GitLabHandler, "do_POST", serve, raising=False)
    with _https_gitlab(tmp_path / "tls") as api:
        env.update(OCR_LLM_URL=api + "/v1", SSL_CERT_FILE=os.environ["SSL_CERT_FILE"])
        for invalid in (
            ["workspace", "--plan", "PLAN.md"],
            ["workspace", "--reuse"],
            ["commit", "HEAD", "--analysis=auto", "--analysis-max-tokens-budget", "0"],
            ["range", base, head, "--", "--from", "HEAD"],
            ["commit", "HEAD", "--continue-local"],
            ["range", base, head, "--", "--incremental"],
        ):
            process = subprocess.run(
                [str(cli), "local", *invalid], cwd=repo, env=env, capture_output=True, timeout=15
            )
            assert process.returncode == 2 and not events and not reports.exists()
            if "--analysis=auto" in invalid:
                assert (
                    b"--analysis=auto requires a positive separate Analysis token budget"
                    in process.stderr
                )
        workspace = ["workspace", "--include-untracked", "new.py"]
        commit = ["commit", "HEAD"]
        comparison = ["range", base, "HEAD"]
        plan = ["--analysis", "--plan", "PLAN.md"]
        # A host may inject transport settings for each forge. The indexed
        # variables alone used to make native Analysis skip an ordinary range.
        transport = {"GIT_CONFIG_COUNT": "10"}
        for offset, scope in ((0, "one"), (5, "two")):
            url = f"https://forge.example.invalid/{scope}"
            for index, (key, value) in enumerate(
                [
                    (f"credential.{url}.helper", ""),
                    (f"credential.{url}.helper", "synthetic-transport-only"),
                    (f"credential.{url}.useHttpPath", "true"),
                    (f"http.{url}.proactiveAuth", "basic"),
                    (f"http.{url}.followRedirects", "false"),
                ],
                offset,
            ):
                transport[f"GIT_CONFIG_KEY_{index}"] = key
                transport[f"GIT_CONFIG_VALUE_{index}"] = value
        cases = [[*workspace, *plan], [*commit, *plan], [*comparison, *plan]]
        # Darwin Go cannot trust our private test CA directly. The plan path
        # exercises real native OCR over the authenticated loopback listener.
        if sys.platform == "linux":
            cases.extend(
                [
                    workspace,
                    commit,
                    comparison,
                    [*workspace, "--analysis=advice"],
                    ["workspace", "--analysis=advice"],
                    ["workspace", "--analysis=auto", "--analysis-max-tokens-budget", "1"],
                    [*comparison, "--analysis=auto"],
                    [*comparison, "--analysis"],
                    [*comparison, "--analysis=off"],
                    [*comparison, "--reuse"],
                    [*comparison, "--reuse", "--analysis=advice"],
                ]
            )
        for flags in cases:
            russian = flags == [*commit, *plan]
            use_transport = flags[0] != "workspace" and (
                "--analysis" in flags or "--analysis=auto" in flags
            )
            if "--analysis=off" in flags:
                env["OCR_ANALYSIS"] = "true"
            else:
                env.pop("OCR_ANALYSIS", None)
            env["OCR_REVIEW_LANGUAGE"] = "ru" if russian else "English"
            events.clear()
            before = set(reports.iterdir()) if reports.exists() else set()
            process = subprocess.run(
                [str(cli), "local", *flags, "--", "--no-filter"],
                cwd=repo,
                env=env | transport if use_transport else env,
                text=True,
                capture_output=True,
                timeout=70,
            )
            assert process.returncode == 0, (flags, process.stdout, process.stderr)
            (directory,) = set(reports.iterdir()) - before
            for folder in (directory, reports, reports.parent):
                assert stat.S_IMODE(folder.stat().st_mode) == 0o700
            assert {p.name for p in directory.iterdir()} == {
                "review.json",
                "review.md",
                "review.stderr",
            }
            for file in directory.iterdir():
                assert (
                    file.is_file()
                    and not file.is_symlink()
                    and stat.S_IMODE(file.stat().st_mode) == 0o600
                )
                assert CLAIM not in file.read_text()
            report = directory / "review.md"
            assert str(report) in process.stderr
            heading = "Ревью завершено" if russian else "Review complete"
            assert heading in process.stdout and heading in report.read_text()
            if russian:
                assert (
                    "Анализ поведения и влияния изменений" in process.stdout
                    and "Анализ поведения и влияния изменений" in report.read_text()
                )
                assert "Review complete" not in process.stdout + report.read_text()
            assert CLAIM not in process.stdout + process.stderr
            if use_transport:
                assert sum(event[0] for event in events) == 2, flags
                assert "synthetic-transport-only" not in process.stdout + process.stderr
                assert all(
                    "synthetic-transport-only" not in file.read_text()
                    for file in directory.iterdir()
                )
            result = json.loads((directory / "review.json").read_text())
            if flags[0] == "workspace":
                assert result["_ocr_toolkit_workspace"]["base"] == head
                assert result["_ocr_toolkit_workspace"]["explicit_files"] == int(
                    "--include-untracked" in flags
                )
                result = result["review"]
                assert not list((repo / ".git").rglob("workspace-*"))
            reused = "--reuse" in flags and "--analysis=advice" in flags
            assert result["status"] == ("skipped" if reused else "complete"), flags
            if "--analysis=advice" in flags:
                expected = "uncertain" if "--include-untracked" in flags else "recommend"
                assert result["toolkit_analysis_advice"]["decision"] == expected, flags
                assert "Advice only" in report.read_text()
            if reused:
                assert not events and result["toolkit_incremental"]["reviewed_now"] == 0
                assert result["toolkit_incremental"]["reused_count"] == 1
                continue
            assert events and all(key == "Bearer synthetic-token" for _, _, key, _ in events)
            assert any(
                ("n=3" if flags[0] == "workspace" else "n=2") in messages
                for stage, _, _, messages in events
                if not stage
            )
            if "--plan" in flags:
                assert all(stage == claim for stage, claim, _, _ in events)
                assert "100,000" in report.read_text()
                assert result["toolkit_analysis"]["budget"] == 100_000
                assert result["toolkit_analysis"]["plan"]["comparison"] == "reported"
                assert result["toolkit_analysis"]["report_filter"] == {
                    "action": "edited",
                    "reason": "plan_quote",
                    "omissions": 1,
                }
                assert COMPARISON in report.read_text()
            if "--analysis=auto" in flags:
                assert result["toolkit_analysis_advice"]["analysis_requested"]
                assert result["toolkit_analysis"]["budget"] == (1 if "1" in flags else 100_000)
                if "1" in flags:
                    assert result["toolkit_analysis"]["status"] == "partial"
                    assert "Usage exceeded the soft budget" in report.read_text()
            if "--analysis=off" in flags:
                assert "toolkit_analysis" not in result
            assert sum(event[0] for event in events) == (
                2 if "--analysis" in flags or "--analysis=auto" in flags else 0
            )
        linked = tmp_path / "linked"
        subprocess.run(
            ["git", "worktree", "add", "-b", "linked-review", str(linked), head],
            cwd=repo,
            env=env,
            check=True,
            capture_output=True,
            timeout=15,
        )
        (linked / "PLAN.md").write_text(CLAIM)
        # Check actual dispatch and the next invocation against the same physical
        # branch. A successful full fallback without a reusable session must fail.
        runs = [plan, []]
        if sys.platform == "linux":
            runs.extend([["--analysis"], []])
        for options in runs:
            events.clear()
            if not options:
                # A refusal before dispatch must leave the preceding baseline usable.
                config = repo / ".git/config"
                previous = config.read_bytes()
                config.write_bytes(previous + b"\n[include]\npath = missing.conf\n")
                try:
                    refusal = subprocess.run(
                        [str(cli), "local", *comparison, "--reuse", *plan, "--", "--no-filter"],
                        cwd=linked,
                        env=env,
                        text=True,
                        capture_output=True,
                        timeout=70,
                    )
                    assert refusal.returncode == 2 and not events
                    assert "linked Git worktree" in refusal.stdout
                finally:
                    config.write_bytes(previous)
            before = set(reports.iterdir())
            process = subprocess.run(
                [str(cli), "local", *comparison, "--reuse", *options, "--", "--no-filter"],
                cwd=linked,
                env=env,
                text=True,
                capture_output=True,
                timeout=70,
            )
            assert process.returncode == 0, (options, process.stdout, process.stderr)
            (directory,) = set(reports.iterdir()) - before
            result = json.loads((directory / "review.json").read_text())
            progress = result["toolkit_incremental"]
            if options:
                assert {event[0] for event in events} == {True, False}
                assert progress["reviewed_now"] == 1
                assert result["toolkit_analysis"]["status"] == "completed"
            else:
                assert not events and progress["reviewed_now"] == 0
                assert progress["reused_count"] == 1
    assert (repo / ".git/index").read_bytes() == input_index
    assert (repo / "example.py").read_text() == "def value(n=3): return n\n"


@pytest.mark.parametrize("distribution", ["installed_wheel", "installed_rebuilt_wheel"])
def test_installed_filtered_history(request, tmp_path, qualified_native_ocr, distribution):
    """Observe real OCR assignments across a filtered run, edit and clean recovery."""
    import re

    from tests.test_dlp_historical_replay import DATE_COUNTS
    from tests.test_local_reuse_session import _edit, _fixture, load_script

    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    python, cli = request.getfixturevalue(distribution)
    compat = load_script()
    home = tmp_path / "home"
    env = compat.execution._isolated_probe_environment(home)
    repo, base, head, paths, changed = _fixture(tmp_path, env)
    for key in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        env.pop(key)
    (tmp_path / "ocr").symlink_to(Path(binary).resolve())
    env.update(
        PATH=str(tmp_path) + os.pathsep + str(cli.parent) + os.pathsep + env["PATH"],
        OCR_LLM_MODEL="synthetic-model",
        OCR_LLM_TOKEN="synthetic-token",
        OCR_LLM_PROTOCOL="openai",
        OCR_REVIEW_DIAGRAM_MODE="off",
        OCR_TELEMETRY_ENABLED="false",
    )
    seen = set()
    affected, edited = paths[:2]
    withhold = True

    def reply(body):
        messages = body["messages"]
        for message in messages:
            for block in re.findall(
                r"<review_files>(.*?)</review_files>", message.get("content") or "", re.S
            ):
                seen.update(re.findall(r'<file path="([^"]+)">', block))
        calls = [call["function"]["name"] for m in messages for call in m.get("tool_calls") or []]
        if not calls:
            name, args = "ocr_toolkit_evidence", {"action": "summary"}
        elif (
            "code_comment" not in calls
            and compat.peer._StubHandler._review_path(messages) == affected
        ):
            name, args = (
                "code_comment",
                {
                    "comments": [
                        {
                            "path": affected,
                            "existing_code": "    return 2 + 0",
                            "content": "Contact synthetic@example.invalid."
                            if withhold
                            else " · ".join(DATE_COUNTS),
                            "category": "bug",
                            "severity": "low",
                        }
                    ]
                },
            )
        else:
            name, args = "task_done", {}
        return {"name": name, "arguments": json.dumps(args)}, f"review-{len(calls)}"

    def run(revision, *, preview=False):
        """Check predictions against real assignments in the selected installation."""
        seen.clear()
        reports = home / ".ocr-toolkit/reports"
        before = set(reports.iterdir()) if reports.exists() else set()
        process = subprocess.run(
            [
                str(python),
                "-I",
                "-c",
                _LOOPBACK_ENTRY,
                "local",
                "range",
                base,
                revision,
                "--reuse",
                *(["--preview=json"] if preview else []),
                "--",
                "--no-filter",
                "--concurrency",
                "2",
            ],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=100,
        )
        assert process.returncode == 0, (process.stdout, process.stderr)
        if preview:
            assert not seen and set(reports.iterdir()) == before
            return json.loads(process.stdout)["files"]["fresh"]
        (directory,) = set(reports.iterdir()) - before
        payload = json.loads((directory / "review.json").read_text())
        for text in (process.stdout, (directory / "review.md").read_text(), json.dumps(payload)):
            assert "synthetic@example.invalid" not in text
        if not withhold and seen:
            assert payload["comments"][0]["content"] == " · ".join(DATE_COUNTS)
            for value in DATE_COUNTS:
                assert value in (directory / "review.md").read_text()
        if revision == first_head:
            for text in (process.stdout, (directory / "review.md").read_text()):
                assert "Only independent file completions qualify for history — 16." in text
        return payload["toolkit_incremental"]

    with compat.peer._stub_gateway(tool_script=reply) as url:
        env["OCR_LLM_URL"] = url
        first_head = head
        first = run(head)
        assert seen == set(paths)
        assert first["file_history"] == {"reason": "independent", "eligible": len(paths) - 1}
        assert first["baseline_qualified_files"] is None
        head = _edit(repo, env, {edited: changed.replace("return 2 +", "return 3 +")})
        if distribution == "installed_wheel" and os.name == "posix":
            # Use the independent sdist installation for both preview and execution.
            python, _ = request.getfixturevalue("installed_rebuilt_wheel")
            assert run(head, preview=True) == 2
            # Confine the negative control to a private copy of that installation.
            clone = tmp_path / "relocated"
            shutil.copytree(python.parent.parent, clone, symlinks=True)
            installed = python
            python = clone / "bin" / "python"
            assert run(head, preview=True) == 2
            if sys.platform == "linux":
                assert not python.is_symlink()
                python.chmod(0o775)
                try:
                    assert run(head, preview=True) == len(paths)
                finally:
                    python.chmod(0o700)
                assert run(head, preview=True) == 2
            module = next(clone.glob("lib/python*/site-packages/ocr_toolkit/evidence/__init__.py"))
            original = module.read_bytes()
            module.write_bytes(original + b"\n# different build at the same version\n")
            assert run(head, preview=True) == len(paths)
            python = installed
        repeated = run(head)
        assert seen == {affected, edited}
        assert repeated["file_history"] == {"reason": "findings", "eligible": 0}
        withhold = False
        second = run(head)
        assert seen == {affected, edited}
        assert second["reviewed_now"] == 2
        assert {file["source_head"] for file in second["skipped_files"]} == {first_head}
        assert second["not_reviewed_again"] == len(paths) - 2
        assert second["reused_count"] == 0
        assert second["skipped_files"] == repeated["skipped_files"]
        third = run(head)
        # The second review returned a visible finding without group proof.
        assert seen == {affected} and third["reviewed_now"] == 1
        assert {file["path"] for file in third["skipped_files"]} == set(paths) - {affected}


def test_installed_local_selection_only_exclusions(tmp_path, installed_wheel, qualified_native_ocr):
    """Keep local completion and path-free preview aligned with the real selector."""
    from tests.test_ocr_compat import load_script

    binary, version = qualified_native_ocr("OCR_READ_MISS_QUALIFY_BINARY")
    python, cli = installed_wheel
    compat = load_script()
    env = compat.execution._isolated_probe_environment(tmp_path / "home")
    repo, base, _ = compat.execution._synthetic_repo(tmp_path, env)
    sample = repo / "sample.unknown"
    sample.write_text("synthetic\n")
    compat.execution._run(["git", "add", sample.name], cwd=repo, env=env)
    compat.execution._run(["git", "commit", "-m", "Add unsupported file"], cwd=repo, env=env)
    (tmp_path / "ocr").symlink_to(Path(binary).resolve())
    env.update(
        PATH=os.pathsep.join((str(tmp_path), str(cli.parent), env["PATH"])),
        OCR_LLM_MODEL="synthetic-model",
        OCR_LLM_TOKEN="synthetic-token",
        OCR_LLM_PROTOCOL="openai",
        OCR_REVIEW_LANGUAGE="ru-RU",
        OCR_REVIEW_DIAGRAM_MODE="off",
        OCR_TELEMETRY_ENABLED="false",
    )

    def finish(request):
        """Use the mandatory evidence summary before returning a clean review."""
        if not any(item.get("tool_calls") for item in request["messages"]):
            return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"
        return {"name": "task_done", "arguments": "{}"}, "done"

    result, report, stderr = (
        tmp_path / name for name in ("review.json", "review.md", "review.stderr")
    )
    command = [str(python), "-I", "-c", _LOOPBACK_ENTRY, "local", "range", base, "HEAD"]
    with compat.peer._stub_gateway(tool_script=finish) as url:
        env["OCR_LLM_URL"] = url
        preview = json.loads(compat.execution._run([*command, "--preview=json"], cwd=repo, env=env))
        assert preview["exclusion_reasons"] == {"unsupported_ext": 1}
        assert "sample.unknown" not in json.dumps(preview)
        assert compat.peer._StubHandler.request_count == 0
        compat.execution._run(
            [
                *command,
                "--result",
                str(result),
                "--report",
                str(report),
                "--stderr",
                str(stderr),
                "--",
                "--no-filter",
                "--concurrency",
                "1",
            ],
            cwd=repo,
            env=env,
        )
    reviewed = json.loads(result.read_text())
    assert reviewed["status"] == "complete"
    assert len(reviewed["manifest"]["coverage"]["completed"]) == 1
    assert reviewed["manifest"]["execution"]["ocr_version"] == f"v{version}"
    assert report.read_text().splitlines()[2].startswith("**Ревью завершено")
    assert "исключён при отборе 1 файл" in report.read_text()


def test_installed_reuse_capacity(tmp_path, installed_wheel, qualified_native_ocr):
    """Observe the cost boundary in separate installed processes with a loopback model."""
    import re

    from tests.test_local_reuse_session import _edit, load_script

    binary, _ = qualified_native_ocr(
        "OCR_FEDERATION_QUALIFY_BINARY", handoff="local_review_incremental"
    )
    python, cli = installed_wheel
    compat = load_script()
    home = tmp_path / "home"
    env = compat.execution._isolated_probe_environment(home)
    repo, base, _ = compat.execution._synthetic_repo(tmp_path, env)
    for key in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
        env.pop(key)
    (tmp_path / "ocr").symlink_to(Path(binary).resolve())
    env.update(
        PATH=str(tmp_path) + os.pathsep + str(cli.parent) + os.pathsep + env["PATH"],
        OCR_LLM_MODEL="synthetic-model",
        OCR_LLM_TOKEN="synthetic-token",
        OCR_LLM_PROTOCOL="openai",
        OCR_REVIEW_DIAGRAM_MODE="off",
        OCR_TELEMETRY_ENABLED="false",
    )
    seen = set()

    def reply(body):
        messages = body["messages"]
        for message in messages:
            for block in re.findall(
                r"<review_files>(.*?)</review_files>", message.get("content") or "", re.S
            ):
                seen.update(re.findall(r'<file path="([^"]+)">', block))
        if any(m.get("tool_calls") for m in messages):
            return {"name": "task_done", "arguments": "{}"}, "done"
        return {"name": "ocr_toolkit_evidence", "arguments": '{"action":"summary"}'}, "summary"

    def run(*extra, refusal="", scripted=False):
        seen.clear()
        before = compat.peer._StubHandler.request_count
        output = tmp_path / f"case-{len(list(tmp_path.glob('case-*')))}"
        output.mkdir(mode=0o700)
        files = [
            "--report",
            str(output / "report.md"),
            "--result",
            str(output / "result.json"),
            "--stderr",
            str(output / "stderr"),
        ]
        args = (
            ["review", "--local", "--reuse", *files, "--", "--from", base, "--to", head]
            if scripted
            else ["local", "range", base, head, "--reuse", *files, "--"]
        )
        state = home / ".ocr-toolkit-state"
        saved = {path: path.read_bytes() for path in state.rglob("*") if path.is_file()}
        estimate = subprocess.run(
            [
                str(python),
                "-I",
                "-c",
                _LOOPBACK_ENTRY,
                "local",
                "range",
                base,
                head,
                "--reuse",
                "--preview=json",
                "--",
                "--no-filter",
                "--concurrency",
                "4",
                *extra,
            ],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert estimate.returncode == (2 if refusal else 0), (estimate.stdout, estimate.stderr)
        assert not estimate.stderr
        assert not seen and compat.peer._StubHandler.request_count == before
        assert saved == {path: path.read_bytes() for path in state.rglob("*") if path.is_file()}
        assert not list(output.iterdir())
        for forbidden in ("private-copy.json", str(repo), "example.py", str(home)):
            assert forbidden not in estimate.stdout
        projected = json.loads(estimate.stdout)
        assert projected["schema"] == "ocr-preview/v1"
        if refusal:
            assert projected["decision"] == "refused" and projected["reason"] == refusal
            if refusal == "reuse_rows":
                assert (projected["actual"], projected["limit"]) == (513, 512)
        else:
            counts = projected["files"]
            assert counts["total"] == counts["selected"] + counts["excluded"]
            assert counts["selected"] == sum(
                counts[name] for name in ("fresh", "carried", "skipped", "resumed")
            )
        proc = subprocess.run(
            [
                str(python),
                "-I",
                "-c",
                _LOOPBACK_ENTRY,
                *args,
                "--no-filter",
                "--concurrency",
                "4",
                *extra,
            ],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert proc.returncode == (2 if refusal else 0), (proc.stdout[:800], proc.stderr[-1200:])
        if refusal:
            assert compat.peer._StubHandler.request_count == before and not seen
            for text in (proc.stdout, proc.stderr, (output / "report.md").read_text()):
                assert refusal in text and "private-copy.json" not in text, text[:900]
            return proc.stderr
        assert projected["files"]["fresh"] == len(seen)
        assert "Local preview" in proc.stderr, proc.stderr[-900:]
        assert "Private local file history" in proc.stderr or not seen
        if not seen:
            assert compat.peer._StubHandler.request_count == before
        actual = json.loads((output / "result.json").read_text())["toolkit_incremental"]
        assert actual["assignment"]["files"] == projected["files"]
        assert actual["assignment"]["decision"] == projected["decision"]
        assert actual["assignment"]["reason"] == projected["reason"]
        assert actual["reconciled"] is True
        assert (
            f"Assigned fresh work on {len(seen)} of {counts['selected']}"
            in (output / "report.md").read_text()
        )
        return actual

    with compat.peer._stub_gateway(tool_script=reply) as url:
        env["OCR_LLM_URL"] = url
        selected = {f"m{i}.py": f"x = {i}\n" for i in range(199)}
        ignored = {f"g{i}.py": f"y = {i}\n" for i in range(200)}
        head = _edit(repo, env, selected | ignored)
        exclusion = ["--exclude", "g*.py"]
        assert run(*exclusion)["file_history"]["eligible"] == 200
        assert seen == {*selected, "example.py"}
        assert run(*exclusion, scripted=True)["reviewed_now"] == 0 and not seen
        head = _edit(repo, env, {"m0.py": "x = 900\n", "g0.py": "y = 900\n"})
        assert run(*exclusion)["reviewed_now"] == 1 and seen == {"m0.py"}
        extra = {f"z{i}.py": f"z = {i}\n" for i in range(112)}
        head = _edit(repo, env, extra)
        assert run()["file_history"]["eligible"] == 512
        assert seen == {*selected, *ignored, *extra, "example.py"}
        (slot,) = (home / ".ocr-toolkit-state").rglob("*.reuse.json")
        saved = slot.read_bytes()
        rule = tmp_path / "private-copy.json"
        rule.write_text("{}")
        for options in (["--rule", str(rule)], [f"--rule={rule}"]):
            run(*options, refusal="reuse_external_rule", scripted=True)
        run("--exclude", "*.py", refusal="reuse_empty")
        assert slot.read_bytes() == saved
        assert run()["reviewed_now"] == 0 and not seen
        saved = slot.read_bytes()
        head = _edit(repo, env, {"next.py": "new_value = 1\n"})
        for options in ([], exclusion):
            error = run(*options, refusal="reuse_rows")
            assert "513" in error and "512" in error and slot.read_bytes() == saved
