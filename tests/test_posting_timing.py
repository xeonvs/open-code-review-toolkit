"""Verify post timing across real posting and freshness HTTPS requests."""

from __future__ import annotations

import json
import re
import subprocess
import time
from collections import Counter
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from ocr_toolkit import cli
from ocr_toolkit.common import posting_timing
from ocr_toolkit.evidence.gitlink_projection import (
    make_gitlink_projection,
    receipted_manifest_selection,
    selected_artifact_digest,
)
from ocr_toolkit.evidence.gitlinks import plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.posting.settings import auto_approve
from ocr_toolkit.preflight import RECOMMENDED_OCR_VERSION
from ocr_toolkit.review_coverage import coverage_from_selection
from ocr_toolkit.review_range import ReviewRange, range_payload
from tests.support import native_range_input
from tests.test_gitlab_provider import _GitLabHandler, _https_gitlab
from tests.test_posting_approval import publishable_receipt_current

PREFIX = "OCR posting timing: "
STAGES = ["snapshot", "drafts", "publish", "readback", "summary", "approval", "other"]
DURATIONS = ["total", *STAGES, "retry_sleep"]
COUNTS = ["requests", "retries", *(f"{stage}_requests" for stage in STAGES)]
MR = "/api/v4/projects/7/merge_requests/9"
BOT = {"id": 99, "username": "review-bot"}


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        [
            "git",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Synthetic",
            "-c",
            "user.email=synthetic@example.invalid",
            *args,
        ],
        cwd=root,
        text=True,
    ).strip()


def _result(root: Path, *, finding: bool) -> tuple[Path, str, str]:
    _git(root, "init", "-q")
    source = root / "module.py"
    source.write_text("value = 1\n")
    _git(root, "add", "module.py")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    source.write_text("value = 2\n")
    _git(root, "commit", "-qam", "head")
    head = _git(root, "rev-parse", "HEAD")

    reader = GitRepositoryReader(root, local_only=True)
    projection = make_gitlink_projection(reader, plan_review_input(reader, base, head))
    ((item_id, fingerprint),) = projection.fingerprints
    item = {"item_id": item_id, "path": "module.py", "fingerprint": fingerprint}
    result = {
        "status": "complete",
        "comments": [{"path": "module.py", "line": 1, "content": "Check the updated value."}]
        if finding
        else [],
        "warnings": [],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "complete",
            "input": {
                **native_range_input(base, head),
                "source_artifact_sha256": selected_artifact_digest(dict(projection.fingerprints)),
            },
            "execution": {"ocr_version": f"v{RECOMMENDED_OCR_VERSION}"},
            "coverage": {
                "selected": [item],
                "completed": [item],
                "excluded": [],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
    }
    selection = receipted_manifest_selection(projection, result)
    receipt = publishable_receipt_current()
    receipt["range"] = range_payload(ReviewRange(base, head))
    receipt["review"].update(
        source_sha=head,
        diff_base_sha=base,
        diff_start_sha=base,
        diff_head_sha=head,
        diff_version_id=17,
        project_id="7",
        merge_request_iid="9",
        policy_project_id="7",
        policy_sha=base,
        target_sha=base,
        ci_job_id="10",
    )
    receipt["review_coverage"] = coverage_from_selection(projection, selection).payload()
    result["_ocr_toolkit"] = receipt
    path = root / "result.json"
    path.write_text(json.dumps(result))
    return path, base, head


def _timing_line(stderr: str) -> tuple[str, dict[str, float], dict[str, int]]:
    (line,) = [line for line in stderr.splitlines() if line.startswith(PREFIX)]
    fields = dict(piece.split("=", 1) for piece in line.removeprefix(PREFIX).split())
    assert list(fields) == [*DURATIONS[:-1], *COUNTS[:2], DURATIONS[-1], *COUNTS[2:]]
    assert all(re.fullmatch(r"[0-9]+\.[0-9]s", fields[key]) for key in DURATIONS)
    assert all(re.fullmatch(r"[0-9]+", fields[key]) for key in COUNTS)
    seconds = {key: float(fields[key][:-1]) for key in DURATIONS}
    counts = {key: int(fields[key]) for key in COUNTS}
    assert seconds["total"] == pytest.approx(sum(seconds[stage] for stage in STAGES), abs=0.4)
    assert counts["requests"] == sum(counts[f"{stage}_requests"] for stage in STAGES)
    return line, seconds, counts


@pytest.mark.parametrize(
    ("mode", "finding", "fail_summary"),
    [("draft", True, False), ("direct", True, True), ("direct", False, False)],
)
def test_cli_timing_matches_real_https_peer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    set_post_mode: Callable[[str], None],
    request: pytest.FixtureRequest,
    mode: str,
    finding: bool,
    fail_summary: bool,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    result, base, head = _result(root, finding=finding)
    monkeypatch.chdir(root)
    calls: Counter[tuple[str, str]] = Counter()
    drafts: dict[int, dict] = {}
    notes: dict[int, dict] = {}
    discussions: list[dict] = []
    approved = False
    approval_polls = 0
    peer_get = _GitLabHandler.do_GET
    version = {
        "id": 17,
        "base_commit_sha": base,
        "start_commit_sha": base,
        "head_commit_sha": head,
        "patch_id_sha": base,
    }

    def reply(peer: BaseHTTPRequestHandler, body: object, status: int = 200) -> None:
        raw = json.dumps(body).encode()
        peer.send_response(status)
        peer.send_header("Content-Type", "application/json")
        peer.send_header("Content-Length", str(len(raw)))
        peer.end_headers()
        peer.wfile.write(raw)

    def serve(peer: BaseHTTPRequestHandler) -> None:
        nonlocal approved, approval_polls
        path = urlsplit(peer.path).path
        method = peer.command
        raw_body = peer.rfile.read(int(peer.headers.get("Content-Length", "0")))
        calls[method, path] += 1
        time.sleep(0.01)
        if path == "/api/v4/user":
            peer.send_response(302)
            peer.send_header("Location", "/api/v4/current-user")
            peer.end_headers()
        elif path == "/api/v4/current-user":
            attempt = calls[method, path]
            if attempt <= 2:
                peer.send_response(429 if attempt == 1 else 503)
                peer.send_header("Retry-After", "0.1")
                peer.end_headers()
            else:
                reply(peer, BOT)
        elif path == MR:
            reply(
                peer,
                {
                    "id": 80,
                    "project_id": 7,
                    "iid": 9,
                    "state": "opened",
                    "sha": head,
                    "target_project_id": 7,
                    "source_project_id": 7,
                    "target_branch": "main",
                    "diff_refs": {"base_sha": base, "start_sha": base, "head_sha": head},
                    "author": {"id": 41},
                    "detailed_merge_status": "mergeable",
                },
            )
        elif path == f"{MR}/versions":
            if "per_page=100" in peer.path:
                approval_polls += 1
            ready = approval_polls != 1 or "per_page=100" not in peer.path
            reply(peer, [version if ready else {**version, "patch_id_sha": None}])
        elif path == f"{MR}/versions/17":
            reply(
                peer,
                {
                    **version,
                    "diffs": [
                        {
                            "new_path": "module.py",
                            "old_path": "module.py",
                            "diff": "@@ -1 +1 @@\n-value = 1\n+value = 2\n",
                        }
                    ],
                },
            )
        elif path == f"{MR}/approvals":
            reply(peer, {"approved_by": [{"user": BOT}] if approved else []})
        elif method == "GET" and path == f"{MR}/notes":
            reply(peer, list(notes.values()))
        elif method == "GET" and path == f"{MR}/discussions":
            reply(peer, discussions)
        elif method == "GET" and path == f"{MR}/draft_notes":
            reply(peer, list(drafts.values()))
        elif method == "GET" and path.startswith(f"{MR}/notes/"):
            reply(peer, notes[int(path.rsplit("/", 1)[-1])])
        elif method == "POST" and path == f"{MR}/approve":
            approved = True
            reply(peer, {}, 201)
        elif method == "POST" and path == f"{MR}/draft_notes":
            body = json.loads(raw_body)
            note_id = 100 + calls[method, path]
            drafts[note_id] = {"id": note_id, "author": BOT, **body}
            reply(peer, drafts[note_id], 201)
        elif method == "PUT" and path.endswith("/publish"):
            draft = drafts.pop(int(path.split("/")[-2]))
            note = {"id": draft["id"], "body": draft["note"], "author": BOT}
            if "position" in draft:
                discussions.append(
                    {
                        "id": "a" * 40,
                        "notes": [
                            {
                                **note,
                                "position": draft["position"],
                                "type": "DiffNote",
                            }
                        ],
                    }
                )
            else:
                notes[note["id"]] = note
            reply(peer, {})
        elif method == "POST" and path == f"{MR}/discussions":
            body = json.loads(raw_body)
            discussion = {"id": "a" * 40, "notes": [{"id": 201, "author": BOT, **body}]}
            discussions.append(discussion)
            reply(peer, discussion, 201)
        elif method == "POST" and path == f"{MR}/notes" and fail_summary:
            peer.send_response(302)
            peer.send_header("Location", "/api/v4/must-not-follow")
            peer.send_header("Content-Length", "0")
            peer.end_headers()
        elif method in {"POST", "PUT"} and "/notes" in path:
            body = json.loads(raw_body)
            notes[301] = {"id": 301, "author": BOT, **body}
            reply(peer, notes[301], 201 if method == "POST" else 200)
        elif method == "DELETE" and path.endswith("/notes/201"):
            discussions.clear()
            reply(peer, {})
        else:
            peer_get(peer)

    for method in ("GET", "POST", "PUT", "DELETE"):
        monkeypatch.setattr(_GitLabHandler, f"do_{method}", serve, raising=False)
    for key, value in {
        "NO_PROXY": "localhost,127.0.0.1",
        "CI_PROJECT_ID": "7",
        "CI_MERGE_REQUEST_IID": "9",
        "CI_JOB_ID": "10",
        "CI_PIPELINE_SOURCE": "merge_request_event",
        "CI_MERGE_REQUEST_EVENT_TYPE": "detached",
        "CI_COMMIT_SHA": head,
        "CI_MERGE_REQUEST_DIFF_BASE_SHA": base,
        "GITLAB_API_TOKEN": "synthetic-token",
        "OCR_STRICT_POSTING": "true",
        "OCR_EXIT_CODE": "0",
        "OCR_AUTO_APPROVE": "false" if finding else "true",
        "OCR_REVIEW_PROGRESS": "false",
        "OCR_REVIEW_DIAGRAM_MODE": "off",
        "OCR_GITLAB_TARGET_PROTECTION_MODE": "auto",
    }.items():
        monkeypatch.setenv(key, value)
    set_post_mode(mode)
    auto_approve.cache_clear()
    request.addfinalizer(auto_approve.cache_clear)
    monkeypatch.delenv("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA", raising=False)

    with _https_gitlab(tmp_path / "tls", source_sha=head, target_sha=base) as api_root:
        monkeypatch.setenv("CI_SERVER_URL", api_root.removesuffix("/api/v4"))
        monkeypatch.setenv("CI_API_V4_URL", api_root)
        started = time.monotonic()
        code = cli.main(["post", "--result", str(result)])
        elapsed = time.monotonic() - started

    captured = capsys.readouterr()
    assert code == int(fail_summary), captured.err
    line, seconds, counts = _timing_line(captured.err)
    assert line == captured.err.splitlines()[-1]
    assert seconds["total"] == pytest.approx(elapsed, abs=0.25)
    assert seconds["retry_sleep"] >= 0.2
    assert counts["requests"] == calls.total()
    assert calls["GET", "/api/v4/user"] == calls["GET", "/api/v4/current-user"] == 3
    assert counts["retries"] == 2
    assert calls["GET", "/api/v4/projects/7/repository/branches/main"] > 0
    assert counts["snapshot_requests"] == (3 if mode == "draft" else 2)
    if fail_summary:
        assert calls["GET", "/api/v4/must-not-follow"] == 0
        assert calls["POST", f"{MR}/notes"] == 1
        assert calls["DELETE", f"{MR}/discussions/{'a' * 40}/notes/201"] == 1
        assert counts["publish_requests"] == 4
        assert not notes and not discussions
    elif finding:
        assert len(discussions) == len(notes) == 1 and not drafts
        assert counts["drafts_requests"] == 5
        assert counts["readback_requests"] >= 2
        assert "inline=1" in captured.out
    else:
        assert approved and len(notes) == 1 and not discussions
        assert counts["approval_requests"] > 0
        assert approval_polls == 3 and seconds["approval"] >= 2.0
        assert seconds["retry_sleep"] < seconds["approval"]
        assert calls["POST", f"{MR}/approve"] == 1


def test_frozen_console_line_partitions_nested_stages_and_retry_sleep(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    now = 0.0
    monkeypatch.setattr(posting_timing, "monotonic", lambda: now)

    def requests(count: int) -> None:
        for _ in range(count):
            posting_timing.count_gitlab_attempt()

    with posting_timing.measure_posting():
        now += 2.0
        requests(1)
        with posting_timing.posting_stage("snapshot"):
            now += 3.1
            requests(8)
        with posting_timing.posting_stage("drafts"):
            now += 20.7
            requests(30)
            with posting_timing.measure_retry_sleep():
                now += 0.3
            posting_timing.count_gitlab_attempt(retry=True)
            posting_timing.count_gitlab_attempt(retry=True)
            with posting_timing.posting_stage("readback"):
                now += 1.5
                requests(2)
            now += 3.0
        with posting_timing.posting_stage("publish"):
            now += 2.2
            requests(2)
        with posting_timing.posting_stage("readback"):
            now += 5.0
            requests(6)
        with posting_timing.posting_stage("summary"):
            now += 1.8
            requests(4)
        with posting_timing.posting_stage("approval"):
            now += 4.0
            requests(3)

    assert (
        capsys.readouterr().err
        == (Path(__file__).parent / "fixtures" / "posting" / "timing.txt").read_text()
    )


@pytest.mark.parametrize("code", (0, 1))
def test_timing_sink_failure_preserves_the_cli_result(
    code: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from io import StringIO
    from types import SimpleNamespace

    from ocr_toolkit.posting import workflow

    class BrokenOutput(StringIO):
        def write(self, text: str) -> int:
            assert text.startswith(PREFIX)
            raise BrokenPipeError

    command_calls = []

    def post(args: list[str], **_kwargs: object) -> int:
        command_calls.append(args[0])
        return code

    monkeypatch.setattr(posting_timing, "sys", SimpleNamespace(stderr=BrokenOutput()))
    monkeypatch.setattr(workflow, "main", post)
    assert cli.main(["post", "--result", "synthetic-result.json"]) == code
    assert command_calls == ["synthetic-result.json"]


def test_full_blocking_pipe_does_not_hold_up_the_post_command(monkeypatch):
    import os
    from threading import Thread
    from types import SimpleNamespace

    reader, writer = os.pipe()
    try:
        os.set_blocking(writer, False)
        with pytest.raises(BlockingIOError):
            while True:
                os.write(writer, b"x" * 4096)
        os.set_blocking(writer, True)
        monkeypatch.setattr(
            posting_timing, "sys", SimpleNamespace(stderr=SimpleNamespace(fileno=lambda: writer))
        )

        def emit():
            with posting_timing.measure_posting():
                posting_timing.count_gitlab_attempt()

        worker = Thread(target=emit)
        worker.start()
        worker.join(timeout=3)
        assert not worker.is_alive()
        assert os.get_blocking(writer)
    finally:
        os.close(reader)
        os.close(writer)


@pytest.mark.parametrize("draft", [True, False])
def test_analysis_delivery_separates_verification_from_summary_writes(draft, monkeypatch, capsys):
    from types import SimpleNamespace

    from ocr_toolkit.posting import analysis

    note = analysis.Note(4, "body", 1)
    before = analysis.Records(draft=note if draft else None)
    replies = iter([before, analysis.Records(visible=note)])

    def records():
        posting_timing.count_gitlab_attempt()
        return next(replies)

    channel = SimpleNamespace(config=None, records=records, _fresh=lambda: None)
    monkeypatch.setattr(analysis.gitlab, "publish_draft_note", lambda *args: None)
    monkeypatch.setattr(analysis.gitlab, "api_request", lambda *args: None)
    with posting_timing.measure_posting(), posting_timing.posting_stage("summary"):
        assert analysis.Delivery(channel, before, note.text).publish() == note
    _, _, counts = _timing_line(capsys.readouterr().err)
    assert counts["readback_requests"] == counts["summary_requests"] == 1
