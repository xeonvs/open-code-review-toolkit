"""Exercise the privileged site-notification gate with synthetic GitHub reads."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).parents[1] / ".github/workflows/site-release-notify.yml"


def _verification_step() -> str:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    steps = jobs["verify"]["steps"]
    return next(step["run"] for step in steps if step.get("id") == "release")


def test_site_dispatch_occurs_once_after_read_only_verification() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert workflow[True]["workflow_run"]["branches"] == ["main"]
    jobs = workflow["jobs"]
    assert "workflow_dispatch" in jobs["verify"]["if"]
    steps = jobs["notify"]["steps"]
    assert "--method POST" not in _verification_step()
    assert "OCR_SITE_DISPATCH_TOKEN" not in str(jobs["verify"])
    assert not any("uses" in step for job in jobs.values() for step in job["steps"])
    assert jobs["notify"]["environment"] == "site-release-notification"
    assert jobs["notify"]["needs"] == "verify"
    assert "needs.verify.outputs.release_tag != ''" in jobs["notify"]["if"]
    dispatch = next(step for step in steps if step.get("name") == "Request site refresh")
    assert dispatch["run"].count("--method POST") == 1


@pytest.mark.parametrize(
    ("states", "overrides", "expected_code", "expected_error", "expected_reads", "published"),
    [
        (["in_progress", "success"], {}, 0, "", 2, True),
        (["in_progress"] * 6, {}, 1, "remained unfinished", 6, False),
        (["failure"], {}, 1, "was not successful", 1, False),
        (["skipped"], {}, 0, "", 1, False),
        (["invalid"], {}, 1, "invalid status", 1, False),
        (["success"], {"duplicate": True}, 1, "", 1, False),
        (["success"], {"job_attempt": 1}, 1, "", 1, False),
        (["success"], {"omit_marker": True}, 1, "", 1, False),
        (
            ["success"],
            {"latest_tag": "v0.12.2"},
            1,
            "does not match the publication job tag",
            1,
            False,
        ),
        (["success"], {"receipt_digest": "0" * 64}, 1, "digest does not match", 1, False),
        (["success"], {"receipt_attempt": 1}, 1, "", 1, False),
        (["success"], {"receipt_attempt": 1, "receipt_mode": "reused"}, 0, "", 1, True),
        (["success"], {"receipt_attempt": 3, "receipt_mode": "reused"}, 1, "", 1, False),
        (
            ["success"],
            {"receipt_run": 39784500000, "receipt_attempt": 1},
            1,
            "",
            1,
            False,
        ),
        (
            ["success"],
            {
                "event": "workflow_dispatch",
                "branch": "main",
                "receipt_run": 39784500000,
                "receipt_attempt": 1,
                "receipt_mode": "reused",
            },
            0,
            "",
            1,
            True,
        ),
        (
            ["success"],
            {"event": "workflow_dispatch", "branch": "dev"},
            1,
            "",
            1,
            False,
        ),
        (["success"], {"event": "pull_request", "branch": "release/v0.12.1"}, 1, "", 1, False),
    ],
)
def test_release_job_readback_is_bounded_and_fail_closed(
    tmp_path: Path,
    states: list[str],
    overrides: dict[str, object],
    expected_code: int,
    expected_error: str,
    expected_reads: int,
    published: bool,
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    source_sha = "1" * 40
    merge_sha = "2" * 40
    run_id = 39784597413
    run_attempt = 2
    receipt = {
        "schema_version": "ocr-toolkit.release-receipt/v2",
        "tag": "v0.12.1",
        "version": "0.12.1",
        "workflow": {
            "run_id": overrides.get("receipt_run", run_id),
            "run_attempt": overrides.get("receipt_attempt", run_attempt),
        },
        "reviewed": {"head": overrides.get("reviewed_head", source_sha), "merge": merge_sha},
        "github": {"annotated_tag_target": merge_sha},
    }
    receipt_bytes = (json.dumps(receipt) + "\n").encode()
    digest = overrides.get("receipt_digest", hashlib.sha256(receipt_bytes).hexdigest())
    mode = overrides.get("receipt_mode", "created")
    marker = {
        "name": f"Site release receipt v0.12.1 {digest} {mode}",
        "status": "completed",
        "conclusion": "success",
    }
    job = {
        "name": "publish-github-release",
        "run_id": run_id,
        "run_attempt": overrides.get("job_attempt", run_attempt),
        "head_sha": source_sha,
        "steps": [] if overrides.get("omit_marker") else [marker],
    }
    latest = {
        "immutable": True,
        "draft": False,
        "prerelease": False,
        "published_at": "2026-10-22T13:21:49Z",
        "tag_name": overrides.get("latest_tag", "v0.12.1"),
        "assets": [
            {
                "id": 123,
                "name": "release-receipt.json",
                "state": "uploaded",
                "size": len(receipt_bytes),
            }
        ],
    }
    (tmp_path / "latest.json").write_text(json.dumps(latest))
    (tmp_path / "receipt.json").write_bytes(receipt_bytes)
    fake_gh = bin_dir / "gh"
    fake_gh.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "root = Path(os.environ['FAKE_STATE_DIR'])\n"
        "request = sys.argv[-1]\n"
        "if request.endswith('/actions/workflows/release.yml'):\n"
        "  value = {'id': 315030204, 'path': '.github/workflows/release.yml', 'state': 'active'}\n"
        "elif '/attempts/2/jobs?' in request:\n"
        "  count_file = root / 'job-reads'\n"
        "  count = int(count_file.read_text()) if count_file.exists() else 0\n"
        "  count_file.write_text(str(count + 1))\n"
        "  states = json.loads(os.environ['FAKE_JOB_STATES'])\n"
        "  state = states[min(count, len(states) - 1)]\n"
        "  status = 'completed' if state in ('success', 'failure', 'skipped') else state\n"
        "  conclusion = state if status == 'completed' else None\n"
        "  job = json.loads(os.environ['FAKE_JOB'])\n"
        "  job.update(status=status, conclusion=conclusion)\n"
        "  value = {'total_count': 1, 'jobs': [job]}\n"
        "  if os.environ['FAKE_DUPLICATE_JOB'] == '1':\n"
        "    value['jobs'].append(value['jobs'][0].copy())\n"
        "    value['total_count'] = 2\n"
        "elif request.endswith('/releases/latest'):\n"
        "  value = json.loads((root / 'latest.json').read_text())\n"
        "elif request.endswith('/releases/assets/123'):\n"
        "  sys.stdout.buffer.write((root / 'receipt.json').read_bytes())\n"
        "  raise SystemExit(0)\n"
        "else:\n"
        "  raise SystemExit('unexpected GitHub request')\n"
        "print(json.dumps(value))\n",
        encoding="utf-8",
    )
    fake_gh.chmod(0o700)
    fake_sleep = bin_dir / "sleep"
    fake_sleep.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_sleep.chmod(0o700)
    output = tmp_path / "github-output"
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_STATE_DIR": str(tmp_path),
        "FAKE_JOB_STATES": json.dumps(states),
        "FAKE_JOB": json.dumps(job),
        "FAKE_DUPLICATE_JOB": "1" if overrides.get("duplicate") else "0",
        "GH_TOKEN": "synthetic-token",
        "GITHUB_REPOSITORY": "xeonvs/open-code-review-toolkit",
        "SOURCE_RUN_ID": str(run_id),
        "SOURCE_RUN_ATTEMPT": str(run_attempt),
        "SOURCE_WORKFLOW_ID": "315030204",
        "SOURCE_HEAD_SHA": source_sha,
        "SOURCE_EVENT": str(overrides.get("event", "workflow_dispatch")),
        "SOURCE_HEAD_BRANCH": str(overrides.get("branch", "main")),
        "RUNNER_TEMP": str(tmp_path),
        "GITHUB_OUTPUT": str(output),
    }
    completed = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", _verification_step()],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert completed.returncode == expected_code, completed.stderr
    assert expected_error in completed.stderr
    assert int((tmp_path / "job-reads").read_text()) == expected_reads
    assert output.exists() is published
    if published:
        assert output.read_text() == "release_tag=v0.12.1\n"
