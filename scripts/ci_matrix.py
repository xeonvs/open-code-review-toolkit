"""Find prior full Linux test results for a protected promotion or release PR."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SHA = re.compile(r"[0-9a-f]{40}")
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
PINS = re.compile(
    rb'^  (OCR_TOOLKIT_VERSION: ")\d+\.\d+\.\d+"$'
    rb'|^  (OCR_VERSION: ")v\d+\.\d+\.\d+"$'
    rb'|^  (OCR_SHA256: ")[0-9a-f]{64}"$',
    re.MULTILINE,
)
EXAMPLE = "examples/gitlab/ocr-review.gitlab-ci.yml"
STATE = "docs/codex/ENGINEERING_WORKFLOW_STATE.yaml"
VERSIONS = ("3.12", "3.13", "3.14", "3.15")
POLICY = (".github/workflows/ci.yml", "scripts/ci_matrix.py")


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "--no-replace-objects", *args], timeout=15)


def tree(sha: str) -> str:
    if not SHA.fullmatch(sha):
        raise ValueError("invalid commit")
    return git("rev-parse", "--verify", sha + "^{tree}").decode().strip()


def normalize_pins(data: bytes) -> bytes:
    names = [m.lastindex for m in PINS.finditer(data)]
    if sorted(names) != [1, 2, 3]:
        raise ValueError("unexpected example pins")
    return PINS.sub(lambda m: m.group(m.lastindex), data)


def release_delta(base: str, head: str, version: str) -> bool:
    """Admit regular-file release bookkeeping and literal substitutions only."""
    data = git("diff", "--raw", "-z", "--find-renames", base, head, "--").split(b"\0")
    fields = iter(data[:-1])
    seen = set()
    for header, raw_name in zip(fields, fields, strict=True):
        old, new, _, _, change = header.decode().split()
        if old not in {":100644", ":000000"} or new not in {"100644", "000000"}:
            return False
        if change not in {"A", "D", "M"}:
            return False
        name = raw_name.decode()
        seen.add(name)
        if name == EXAMPLE and change == "M":
            if normalize_pins(git("show", f"{base}:{name}")) == normalize_pins(
                git("show", f"{head}:{name}")
            ):
                continue
        elif name == STATE and change == "M":
            old_state = git("show", f"{base}:{name}")
            if old_state.replace(b"\nactive_plan: PLANS.md\n", b"\nactive_plan: null\n") == git(
                "show", f"{head}:{name}"
            ):
                continue
        elif (
            (
                change == "M"
                and name
                in {
                    ".release-version",
                    ".release-source-date-epoch",
                    ".release-metadata.json",
                    ".next-version",
                    "CHANGELOG.md",
                    "PLANS.md",
                    "docs/engineering/execution_history/README.md",
                    "docs/engineering/execution_history/plans/README.md",
                }
            )
            or (
                change == "A"
                and re.fullmatch(r"docs/engineering/execution_history/plans/[0-9a-z-]+\.md", name)
            )
            or (change == "D" and re.fullmatch(r"changelog\.d/[0-9]+\.[a-z]+\.md", name))
        ):
            continue
        return False
    return (
        ".release-version" in seen
        and git("show", head + ":.release-version") == (version + "\n").encode()
    )


def api(repo: str, endpoint: str):
    return json.loads(
        subprocess.check_output(
            ["gh", "api", f"repos/{repo}/{endpoint}"], timeout=10, stderr=subprocess.DEVNULL
        )
    )


def merged_pr(repo: str, commit: str, branch: str):
    matches = [
        pr
        for pr in api(repo, f"commits/{commit}/pulls?per_page=100")
        if pr["merged_at"]
        and pr["merge_commit_sha"] == commit
        and pr["base"]["ref"] == branch
        and all(pr[side]["repo"]["full_name"] == repo for side in ("base", "head"))
    ]
    if len(matches) != 1:
        raise ValueError("ambiguous integration")
    return matches[0]


def workflow_file(node_id: str) -> str:
    query = "query($id:ID!){node(id:$id){... on WorkflowRun{file{repositoryFileUrl}}}}"
    response = subprocess.check_output(
        ["gh", "api", "graphql", "-f", f"query={query}", "-f", f"id={node_id}"],
        timeout=10,
        stderr=subprocess.DEVNULL,
    )
    return json.loads(response)["data"]["node"]["file"]["repositoryFileUrl"]


def source_execution(repo: str, review: dict, run: dict, expected_tree: str) -> bool:
    # GitHub can clear pull_requests on a merged run. Its workflow file URL
    # identifies the code that defined the provider-rendered run name.
    number, source = review["number"], review["head"]["sha"]
    marker = re.fullmatch(
        rf"CI refs/pull/{int(number)}/merge dev ([0-9a-f]{{40}})", run["display_title"]
    )
    if not marker or run["head_branch"] != review["head"]["ref"]:
        return False
    merge = marker[1]
    file_url = workflow_file(run["node_id"])
    if file_url not in {
        f"https://github.com/{repo}/blob/{sha}/{POLICY[0]}" for sha in (source, merge)
    }:
        return False
    tested = api(repo, f"git/commits/{merge}")
    return tested["tree"]["sha"] == expected_tree and [p["sha"] for p in tested["parents"]] == [
        review["base"]["sha"],
        source,
    ]


def job_proofs(jobs: list, source_tree: str, number: int) -> dict[str, str]:
    proofs = {}
    for version in VERSIONS:
        (job,) = [j for j in jobs if j["name"] == f"test-ubuntu-latest-py{version}"]
        if job["conclusion"] != "success":
            return {}
        steps = [s["name"] for s in job["steps"] if s["conclusion"] == "success"]
        expected = "Test with boundary coverage gates" if version == "3.14" else "Test"
        markers = [
            s for s in steps if re.fullmatch(f"Matrix {number} {source_tree} [0-9a-f]{{64}}", s)
        ]
        if expected not in steps or len(markers) != 1:
            return {}
        proofs[version] = markers[0].split()[-1]
    return proofs


def lookup(event: dict, repo: str, checkout: str) -> dict:
    pr = event["pull_request"]
    if (
        pr["draft"]
        or pr["base"]["ref"] != "main"
        or any(pr[side]["repo"]["full_name"] != repo for side in ("base", "head"))
    ):
        return {}
    base, head = (pr[side]["sha"] for side in ("base", "head"))
    base_tree, head_tree = tree(base), tree(head)
    if tree(checkout) != head_tree or git("merge-base", base, head).decode().strip() != base:
        return {}
    branch = pr["head"]["ref"]
    mode = "promotion"
    if branch == "dev":
        integrated, source_tree = head, head_tree
    else:
        match = re.fullmatch(f"release/v({VERSION})", branch)
        if (
            not match
            or pr["title"] != f"Release v{match[1]}"
            or not release_delta(base, head, match[1])
        ):
            return {}
        promotion = merged_pr(repo, base, "main")
        integrated = promotion["head"]["sha"]
        if promotion["head"]["ref"] != "dev" or tree(integrated) != base_tree:
            return {}
        mode, source_tree = "release", base_tree
    review = merged_pr(repo, integrated, "dev")
    source = review["head"]["sha"]
    if (
        not SHA.fullmatch(source)
        or api(repo, f"git/commits/{source}")["tree"]["sha"] != source_tree
    ):
        return {}
    if git("diff", "--name-only", base, integrated, "--", *POLICY):
        return {}
    result = api(
        repo, f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={source}&per_page=1"
    )
    run = result["workflow_runs"][0]
    if (
        run["head_sha"] != source
        or run["head_repository"]["full_name"] != repo
        or run["conclusion"] != "success"
        or run["status"] != "completed"
        or run["path"] != POLICY[0]
        or run["event"] != "pull_request"
        or not source_execution(repo, review, run, source_tree)
    ):
        return {}
    run_id, attempt = int(run["id"]), int(run["run_attempt"])
    response = api(repo, f"actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100")
    if len(response["jobs"]) != response["total_count"]:
        return {}
    proofs = job_proofs(response["jobs"], source_tree, int(review["number"]))
    return {"mode": mode, "proofs": proofs, "run": run_id} if proofs else {}


def identity() -> str:
    fields = [os.environ[key] for key in ("ImageOS", "ImageVersion", "RUNNER_OS", "RUNNER_ARCH")]
    if not all(fields):
        raise ValueError("unknown hosted runner")
    base = os.environ["PR_BASE"]
    if not SHA.fullmatch(base):
        raise ValueError("unknown base")
    fields.extend(
        [
            sys.version,
            subprocess.check_output(["uv", "--version"], text=True).strip(),
            git("rev-parse", base + ":compatibility/ocr-support.json").decode().strip(),
        ]
    )
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


if __name__ == "__main__" and sys.argv[1:] == ["identity"]:
    print(identity())
elif __name__ == "__main__":
    try:
        decision = lookup(
            json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()),
            os.environ["GITHUB_REPOSITORY"],
            os.environ["GITHUB_SHA"],
        )
    except (OSError, ValueError, TypeError, IndexError, KeyError, subprocess.SubprocessError):
        decision = {}
        print("Prior full matrix could not be verified.", file=sys.stderr)
    print(json.dumps(decision, separators=(",", ":")))
