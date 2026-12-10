"""Protected PR routing against real Git trees and synthetic Actions metadata."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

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
    git("init", "-q")
    git("config", "user.email", "test@example.invalid")
    git("config", "user.name", "test")
    pins = (
        '  OCR_TOOLKIT_VERSION: "1.2.2"\n  OCR_VERSION: "v1.0.0"\n  OCR_SHA256: "'
        + "a" * 64
        + '"\n'
    )
    base = commit({".release-version": "1.2.2\n", ci.EXAMPLE: pins})
    feature = commit({"product": "changed"})
    integrated = commit({})
    promoted = commit({})
    release = commit({".release-version": "1.2.3\n", ci.EXAMPLE: pins.replace("1.2.2", "1.2.3")})
    digest = "f" * 64
    marker = f"Matrix 10 {ci.tree(feature)} {digest}"
    jobs = [
        {
            "name": f"test-ubuntu-latest-py{v}",
            "conclusion": "success",
            "steps": [
                {"name": marker, "conclusion": "success"},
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
        "proofs": dict.fromkeys(ci.VERSIONS, "f" * 64),
    }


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
        jobs[0]["steps"][1]["conclusion"] = "skipped"
    elif case in {"wrong-tree", "wrong-pr"}:
        jobs[0]["steps"][0]["name"] = jobs[0]["steps"][0]["name"].replace(
            "Matrix 10 ", "Matrix 99 " if case == "wrong-pr" else "Matrix 10 f"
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
