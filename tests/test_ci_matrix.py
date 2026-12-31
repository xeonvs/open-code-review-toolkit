"""Protected PR routing against real Git trees and synthetic Actions metadata."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

SPEC = importlib.util.spec_from_file_location(
    "ci_matrix", Path(__file__).resolve().parents[1] / "scripts/ci_matrix.py"
)
assert SPEC and SPEC.loader
ci = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ci)
REPO = "example/toolkit"


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def commit(files):
    for name, value in files.items():
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    git("add", ".")
    git("commit", "--allow-empty", "-qm", "fixture")
    return git("rev-parse", "HEAD")


def pr(base, head, branch, target):
    return {
        "draft": False,
        "title": "Release v1.2.3",
        "base": {"sha": base, "ref": target, "repo": {"full_name": REPO}},
        "head": {"sha": head, "ref": branch, "repo": {"full_name": REPO}},
    }


@pytest.fixture
def cycle(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    git("init", "-q")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "test")
    pins = (
        '  OCR_TOOLKIT_VERSION: "1.2.2"\n  OCR_VERSION: "v1.0.0"\n  OCR_SHA256: "'
        + "a" * 64
        + '"\n'
    )
    base = commit({".release-version": "1.2.2\n", ci.EXAMPLE: pins})
    feature = commit({"product": "changed", "scripts/quality.sh": "new native test"})
    integrated = commit({})
    promoted = commit({})
    release = commit({".release-version": "1.2.3\n", ci.EXAMPLE: pins.replace("1.2.2", "1.2.3")})
    digest = "f" * 64
    marker = f"Matrix v2 10 {ci.tree(feature)} {digest}."
    jobs = [
        {
            "name": f"test-ubuntu-latest-py{v}",
            "conclusion": "success",
            "steps": [
                {"name": marker + (digest if v == "3.14" else "none"), "conclusion": "success"},
                {
                    "name": "Install qualified OCR for native coverage",
                    "conclusion": "success" if v == "3.14" else "skipped",
                },
                {
                    "name": "Test with boundary coverage gates" if v == "3.14" else "Test",
                    "conclusion": "success",
                },
            ],
        }
        for v in ci.VERSIONS
    ]
    run = {
        "head_sha": feature,
        "node_id": "WFR_test",
        "head_branch": "feature",
        "display_title": f"CI refs/pull/10/merge dev {integrated}",
        "head_repository": {"full_name": REPO},
        "conclusion": "success",
        "status": "completed",
        "path": ci.POLICY[0],
        "event": "pull_request",
        "id": 123,
        "run_attempt": 2,
    }
    source_pr = dict(
        pr(base, feature, "feature", "dev"),
        merged_at="today",
        merge_commit_sha=integrated,
        number=10,
    )
    promotion = dict(
        pr(base, integrated, "dev", "main"), merged_at="today", merge_commit_sha=promoted, number=11
    )
    responses = {
        f"commits/{promoted}/pulls?per_page=100": [promotion],
        f"commits/{integrated}/pulls?per_page=100": [source_pr],
        f"git/commits/{integrated}": {
            "tree": {"sha": ci.tree(feature)},
            "parents": [{"sha": base}, {"sha": feature}],
        },
        f"git/commits/{feature}": {"tree": {"sha": ci.tree(feature)}},
        f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={feature}&per_page=1": {
            "workflow_runs": [run]
        },
        "actions/runs/123/attempts/2/jobs?per_page=100": {"jobs": jobs, "total_count": 4},
    }
    monkeypatch.setattr(ci, "api", lambda repo, endpoint: responses[endpoint])
    monkeypatch.setattr(
        ci,
        "workflow_file",
        lambda node_id: f"https://github.com/{REPO}/blob/{feature}/{ci.POLICY[0]}",
    )
    return promotion, pr(promoted, release, "release/v1.2.3", "main"), jobs, run


@pytest.mark.parametrize("release", [False, True])
def test_full_source_is_reused_through_squashes(cycle, release):
    current = cycle[int(release)]
    result = ci.lookup({"pull_request": current}, REPO, current["head"]["sha"])
    assert result == {
        "mode": "release" if release else "promotion",
        "run": 123,
        "proofs": {
            f"ubuntu-{v}": "f" * 64 + "." + ("f" * 64 if v == "3.14" else "none")
            for v in ci.VERSIONS
        },
        "attempt": 2,
    }


@pytest.mark.parametrize(
    "problem",
    ["capacity", "linux", "quality", "unknown", "duplicate", "cancelled", "manual", "missing"],
)
def test_advisory_failure_cannot_mask_missing_linux_evidence(cycle, monkeypatch, problem):
    current, _, jobs, run = cycle
    run["conclusion"] = "cancelled" if problem == "cancelled" else "failure"
    jobs.extend(
        [
            {"name": "quality", "conclusion": "success"},
            {"name": "classify-documentation", "conclusion": "success"},
            {"name": "test-macos-latest-py3.12", "conclusion": "cancelled", "steps": []},
            {"name": "test-macos-latest-py3.14", "conclusion": "success", "steps": []},
            {"name": "manual-extended-reuse", "conclusion": "skipped", "steps": []},
            {"name": "manual-extended-reuse-rules", "conclusion": "skipped", "steps": []},
        ]
    )
    if problem == "linux":
        jobs[0]["steps"][-1]["conclusion"] = "skipped"
    elif problem == "quality":
        jobs[4]["conclusion"] = "failure"
    elif problem == "unknown":
        jobs[6]["name"] = "unexpected"
    elif problem == "duplicate":
        jobs.append(jobs[6])
    elif problem == "manual":
        jobs[-1]["conclusion"] = "success"
    elif problem == "missing":
        jobs.pop()
    api = ci.api

    def inventory(repo, endpoint):
        if endpoint.endswith("/jobs?per_page=100"):
            return {"total_count": len(jobs), "jobs": jobs}
        return api(repo, endpoint)

    monkeypatch.setattr(ci, "api", inventory)
    evidence = ci.lookup({"pull_request": current}, REPO, current["head"]["sha"])
    if problem == "capacity":
        assert set(evidence["proofs"]) == {f"ubuntu-{v}" for v in ci.VERSIONS}
    else:
        assert not evidence


@pytest.mark.parametrize(
    "case",
    [
        "fork",
        "draft",
        "wrong-title",
        "failed",
        "pending",
        "skipped",
        "wrong-tree",
        "wrong-pr",
        "partial",
        "mixed",
        "example-command",
        "checkout",
    ],
)
def test_uncertain_evidence_runs_full_matrix(cycle, case):
    _, current, jobs, run = cycle
    sha = current["head"]["sha"]
    if case == "fork":
        current["head"]["repo"]["full_name"] = "fork/toolkit"
    elif case == "draft":
        current["draft"] = True
    elif case == "wrong-title":
        current["title"] = "other"
    elif case in {"failed", "pending"}:
        run["conclusion"] = "failure" if case == "failed" else None
    elif case == "skipped":
        jobs[0]["steps"][-1]["conclusion"] = "skipped"
    elif case in {"wrong-tree", "wrong-pr"}:
        jobs[0]["steps"][0]["name"] = jobs[0]["steps"][0]["name"].replace(
            "Matrix v2 10 ", "Matrix v2 99 " if case == "wrong-pr" else "Matrix v2 10 f"
        )
    elif case == "partial":
        jobs.pop()
    elif case in {"mixed", "example-command"}:
        files = (
            {"src/change.py": "updated"}
            if case == "mixed"
            else {ci.EXAMPLE: Path(ci.EXAMPLE).read_text() + "script: echo changed\n"}
        )
        sha = current["head"]["sha"] = commit(files)
    else:
        sha = current["base"]["sha"]
    assert not ci.lookup({"pull_request": current}, REPO, sha)


def test_other_workflow_revision_cannot_supply_proof(cycle, monkeypatch):
    promotion = cycle[0]
    monkeypatch.setattr(
        ci,
        "workflow_file",
        lambda _: "https://github.com/example/toolkit/blob/main/.github/workflows/ci.yml",
    )
    assert not ci.lookup({"pull_request": promotion}, REPO, promotion["head"]["sha"])


def test_different_pr_on_same_head_cannot_supply_proof(cycle):
    promotion, _, _, run = cycle
    run["display_title"] = run["display_title"].replace("pull/10/", "pull/99/")
    assert not ci.lookup({"pull_request": promotion}, REPO, promotion["head"]["sha"])


@pytest.mark.parametrize(
    "case", ["duplicate", "legacy", "asset", "skipped-install", "reused", "failed"]
)
def test_linux_requires_unique_full_execution(cycle, case):
    source, _, jobs, _ = cycle
    job = jobs[2]
    marker, install, test = job["steps"]
    if case == "duplicate":
        jobs.append(job.copy())
    elif case == "legacy":
        marker["name"] = marker["name"].replace("v2 ", "")
    elif case == "asset":
        marker["name"] = marker["name"].split(".")[0] + ".none"
    elif case == "skipped-install":
        install["conclusion"] = "skipped"
    elif case == "reused":
        test["conclusion"] = marker["conclusion"] = "skipped"
    else:
        job["conclusion"] = "failure"
    assert not ci.job_proofs(jobs, ci.tree(source["head"]["sha"]), 10)


@pytest.mark.parametrize("launch", ["success", "skipped", "failure"])
def test_mac_proof_needs_its_own_launch_check(cycle, launch):
    source, _, jobs, _ = cycle
    marker, install, _ = jobs[2]["steps"]
    jobs.append(
        {
            "name": "test-macos-latest-py3.14",
            "conclusion": "success",
            "steps": [
                marker,
                install,
                {"name": "Test", "conclusion": "success"},
                {"name": "Verify the installed macOS launch requirement", "conclusion": launch},
            ],
        }
    )
    proofs = ci.job_proofs(jobs, ci.tree(source["head"]["sha"]), 10)
    assert ("macos-3.14" in proofs) == (launch == "success")
    assert "macos-3.12" not in proofs
    assert "ubuntu-3.14" in proofs


def runner(monkeypatch, version, platform="Linux"):
    for name, value in {
        "RUNNER_OS": platform,
        "RUNNER_ARCH": "X64",
        "ImageVersion": "20261214",
        "ImageOS": "test-image",
        "UV_PYTHON": version,
        "VERIFIED_OCR": "1.14.15:" + "a" * 64 + ":1024" if version == "3.14" else "",
    }.items():
        monkeypatch.setenv(name, value)


@pytest.mark.parametrize("version", ci.VERSIONS)
def test_base_manifest_only_invalidates_the_selected_asset(monkeypatch, version):
    """Reuse base-independent proofs unless the runner's selected native asset changes."""

    runner(monkeypatch, version)
    monkeypatch.setattr(
        ci.sys, "version_info", type("Python", (), {"major": 3, "minor": int(version[2:])})
    )
    monkeypatch.setattr(ci.subprocess, "check_output", lambda *a, **k: "uv 0.13.17")
    monkeypatch.setenv("PR_BASE", "a" * 40)
    key, digest = ci.identity()
    evidence = {"proofs": {key: digest}}
    monkeypatch.setenv("PR_BASE", "b" * 40)
    assert ci.decide(*ci.identity(), evidence)[0]
    if version == "3.14":
        for pin in (
            "1.14.16:" + "a" * 64 + ":1024",
            "1.14.15:" + "b" * 64 + ":1024",
            "1.14.15:" + "a" * 64 + ":1025",
        ):
            monkeypatch.setenv("VERIFIED_OCR", pin)
            assert ci.decide(*ci.identity(), evidence) == (False, "verified OCR asset changed")
        monkeypatch.setenv("VERIFIED_OCR", "")
        with pytest.raises(ValueError):
            ci.identity()
    runner(monkeypatch, version)
    monkeypatch.setenv("ImageVersion", "updated")
    assert not ci.decide(*ci.identity(), evidence)[0]
    monkeypatch.delenv("RUNNER_ARCH")
    with pytest.raises(KeyError):
        ci.identity()


@pytest.mark.parametrize(
    "case", ["match", "changed", "missing", "no-image", "conflict", "empty-attempt"]
)
def test_workflow_step_emits_reuse_only_on_verified_match(tmp_path, monkeypatch, case):
    """Run the actual shell block including its output and Actions summary."""
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / ".github/workflows/ci.yml").read_text())
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    job = workflow["jobs"]["test-python312" if version == "3.12" else "test-matrix"]
    step = next(s for s in job["steps"] if s.get("id") == "identity")
    runner(monkeypatch, version)
    key, digest = ci.identity()
    summary = tmp_path / "summary"
    output = tmp_path / "output"
    evidence = {"mode": "release", "proofs": {key: digest}, "run": 123, "attempt": 2}
    env = dict(
        os.environ,
        GITHUB_STEP_SUMMARY=str(summary),
        GITHUB_OUTPUT=str(output),
        GITHUB_REPOSITORY=REPO,
        EXPECTED=digest,
        MATRIX_EVIDENCE=json.dumps(evidence),
    )
    # Pin uv to the executing interpreter through the virtual environment.
    env["UV_PROJECT_ENVIRONMENT"] = sys.prefix
    if case == "changed":
        env["RUNNER_ARCH"] = "ARM64"
    elif case == "missing":
        env.update(EXPECTED="", MATRIX_EVIDENCE="")
    elif case == "no-image":
        del env["ImageOS"]
    elif case == "conflict":
        env["MATRIX_EVIDENCE"] = "{}"
    elif case == "empty-attempt":
        env["MATRIX_EVIDENCE"] = json.dumps(dict(evidence, attempt=0))
    subprocess.run(
        ["bash", "-eo", "pipefail", "-c", step["run"]], cwd=root, env=env, timeout=30, check=True
    )
    outputs = output.read_text().splitlines() if output.exists() else []
    assert ("reuse=true" in outputs) == (case == "match")
    assert ("· Reuse" in summary.read_text()) == (case == "match")
    if case == "match":
        assert "actions/runs/123/attempts/2" in summary.read_text()
        assert "digest=" + digest in outputs
    if case in {"no-image", "conflict", "empty-attempt"}:
        assert not outputs


def test_changed_policy_requires_full_promotion(cycle, monkeypatch, tmp_path):
    promotion = cycle[0]
    monkeypatch.setattr(ci, "POLICY", (*ci.POLICY, "scripts/quality.sh"))
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert not ci.lookup({"pull_request": promotion}, REPO, promotion["head"]["sha"])
    assert "policy changed" in summary.read_text()


@pytest.mark.parametrize("case", ["attempt", "parents", "event", "repository", "workflow"])
def test_full_job_names_alone_never_authorize_reuse(cycle, case, monkeypatch):
    promotion, _, _, run = cycle
    if case == "attempt":
        run["run_attempt"] += 1
        # The new attempt has no job data. The previous attempt must stay unused.
        original = ci.api
        monkeypatch.setattr(
            ci,
            "api",
            lambda repo, endpoint: (
                {"jobs": [], "total_count": 0}
                if "/attempts/3/" in endpoint
                else original(repo, endpoint)
            ),
        )
    elif case == "parents":
        ci.api(REPO, "git/commits/" + promotion["head"]["sha"])["parents"].reverse()
    elif case == "event":
        run["event"] = "workflow_dispatch"
    elif case == "repository":
        run["head_repository"]["full_name"] = "fork/toolkit"
    else:
        run["path"] = "another.yml"
    assert not ci.lookup({"pull_request": promotion}, REPO, promotion["head"]["sha"])
