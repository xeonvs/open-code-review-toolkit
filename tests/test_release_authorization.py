"""Tests for stable release pull-request authorization."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

SCRIPT = Path(__file__).parents[1] / "scripts" / "release_authorization.py"
WORKFLOW = Path(__file__).parents[1] / ".github" / "workflows" / "release.yml"
BOUNDED_API = Path(__file__).parents[1] / "scripts" / "bounded_github_api.sh"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_authorization_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = load_script()


def release_pr() -> dict[str, Any]:
    return {
        "number": 5,
        "merged": True,
        "merged_at": "2026-07-20T10:00:00Z",
        "merge_commit_sha": "a" * 40,
        "title": "Release v0.1.0",
        "base": {"ref": "main", "sha": "b" * 40},
        "head": {
            "ref": "release/v0.1.0",
            "sha": "c" * 40,
            "repo": {"full_name": "example/open-code-review-toolkit"},
        },
    }


def commit_payload(sha: str, tree: str, parents: list[str]) -> dict[str, Any]:
    return {
        "sha": sha,
        "commit": {"tree": {"sha": tree}},
        "parents": [{"sha": parent} for parent in parents],
    }


def ruleset() -> dict[str, Any]:
    return {
        "rules": [
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "required_status_checks": [
                        {"context": "quality", "integration_id": 15368},
                        {"context": "CodeQL", "integration_id": 57789},
                    ],
                },
            }
        ],
    }


def check_runs() -> dict[str, Any]:
    return {
        "total_count": 2,
        "check_runs": [
            {
                "name": "quality",
                "conclusion": "success",
                "status": "completed",
                "head_sha": "c" * 40,
                "completed_at": "2026-08-10T10:00:00Z",
                "app": {"id": 15368},
            },
            {
                "name": "CodeQL",
                "conclusion": "success",
                "status": "completed",
                "head_sha": "c" * 40,
                "completed_at": "2026-08-10T10:01:00Z",
                "app": {"id": 57789},
            },
        ],
    }


def release_metadata() -> dict[str, Any]:
    return {
        "schema_version": "ocr-toolkit.release-authorization/v1",
        "version": "0.1.0",
        "issues": [70, 71],
    }


def release_metadata_contents(metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return one bounded GitHub Contents API response."""

    raw = json.dumps(release_metadata() if metadata is None else metadata).encode()
    return {
        "type": "file",
        "name": ".release-metadata.json",
        "path": ".release-metadata.json",
        "encoding": "base64",
        "size": len(raw),
        "content": base64.b64encode(raw).decode(),
    }


def authorize(
    payload: dict[str, Any] | None = None,
    *,
    head: dict[str, Any] | None = None,
    merge: dict[str, Any] | None = None,
    checks: dict[str, Any] | None = None,
    protection: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    requested_version: str = "",
    requested_commit: str = "",
    requested_head: str = "",
    requested_base: str = "",
) -> dict[str, str]:
    """Call authorization with fully valid synthetic GitHub evidence by default."""

    return release.authorize_release(
        payload or release_pr(),
        "example/open-code-review-toolkit",
        head or commit_payload("c" * 40, "d" * 40, ["e" * 40]),
        merge or commit_payload("a" * 40, "d" * 40, ["b" * 40]),
        checks or check_runs(),
        protection or ruleset(),
        release_metadata_contents(metadata),
        requested_version,
        requested_commit,
        requested_head,
        requested_base,
    )


def test_authorizes_exact_same_repository_release_merge() -> None:
    outputs = authorize(
        requested_version="0.1.0",
        requested_commit="a" * 40,
        requested_head="c" * 40,
        requested_base="b" * 40,
    )

    assert outputs == {
        "approved": "true",
        "branch": "release/v0.1.0",
        "commit": "a" * 40,
        "base": "b" * 40,
        "head": "c" * 40,
        "tree": "d" * 40,
        "issues": "70,71",
        "merged-at": "2026-07-20T10:00:00Z",
        "pr-number": "5",
        "title": "Release v0.1.0",
        "version": "0.1.0",
    }


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("merged",), False),
        (("base", "ref"), "develop"),
        (("head", "ref"), "feature/release"),
        (("head", "repo", "full_name"), "attacker/fork"),
        (("title",), "Release v9.9.9"),
        (("merge_commit_sha",), "not-a-sha"),
    ],
)
def test_rejects_mismatched_release_metadata(path: tuple[str, ...], value: object) -> None:
    payload = deepcopy(release_pr())
    target = payload
    for part in path[:-1]:
        target = target[part]  # type: ignore[assignment,index]
    target[path[-1]] = value  # type: ignore[index]

    with pytest.raises(release.AuthorizationError):
        authorize(payload)


def test_recovery_inputs_must_match_the_merged_pr() -> None:
    with pytest.raises(release.AuthorizationError, match="requested version"):
        authorize(requested_version="0.2.0")
    with pytest.raises(release.AuthorizationError, match="requested commit"):
        authorize(requested_commit="b" * 40)
    with pytest.raises(release.AuthorizationError, match="requested head"):
        authorize(requested_head="b" * 40)
    with pytest.raises(release.AuthorizationError, match="requested base"):
        authorize(requested_base="c" * 40)


def test_rejects_tree_parent_and_commit_identity_mismatches() -> None:
    with pytest.raises(release.AuthorizationError, match="merge tree"):
        authorize(merge=commit_payload("a" * 40, "f" * 40, ["b" * 40]))
    with pytest.raises(release.AuthorizationError, match="merge parent"):
        authorize(merge=commit_payload("a" * 40, "d" * 40, ["e" * 40]))
    with pytest.raises(release.AuthorizationError, match="head commit response"):
        authorize(head=commit_payload("f" * 40, "d" * 40, []))


@pytest.mark.parametrize("issues", [[], [71, 70], [70, 70], [70, "71"], [0, 71]])
def test_release_issue_set_is_tracked_unique_and_sorted(issues: list[object]) -> None:
    metadata = release_metadata()
    metadata["issues"] = issues

    with pytest.raises(release.AuthorizationError, match="issues"):
        authorize(metadata=metadata)


def test_release_metadata_must_come_from_one_exact_bounded_contents_response() -> None:
    contents = release_metadata_contents()
    contents["size"] = contents["size"] + 1
    with pytest.raises(release.AuthorizationError, match="size does not match"):
        release.authorize_release(
            release_pr(),
            "example/open-code-review-toolkit",
            commit_payload("c" * 40, "d" * 40, ["e" * 40]),
            commit_payload("a" * 40, "d" * 40, ["b" * 40]),
            check_runs(),
            ruleset(),
            contents,
        )

    contents = release_metadata_contents()
    content = contents["content"]
    contents["content"] = f"{content[:8]}\n{content[8:]}"
    release.authorize_release(
        release_pr(),
        "example/open-code-review-toolkit",
        commit_payload("c" * 40, "d" * 40, ["e" * 40]),
        commit_payload("a" * 40, "d" * 40, ["b" * 40]),
        check_runs(),
        ruleset(),
        contents,
    )

    contents = release_metadata_contents()
    contents["content"] = "not-base64"
    with pytest.raises(release.AuthorizationError, match="contents response is malformed"):
        release.authorize_release(
            release_pr(),
            "example/open-code-review-toolkit",
            commit_payload("c" * 40, "d" * 40, ["e" * 40]),
            commit_payload("a" * 40, "d" * 40, ["b" * 40]),
            check_runs(),
            ruleset(),
            contents,
        )


def test_required_checks_must_succeed_from_the_exact_ruleset_app() -> None:
    missing = check_runs()
    missing["check_runs"] = list(missing["check_runs"])[:1]
    missing["total_count"] = 1
    with pytest.raises(release.AuthorizationError, match="missing required checks"):
        authorize(checks=missing)

    failed = check_runs()
    failed["check_runs"][0]["conclusion"] = "failure"
    with pytest.raises(release.AuthorizationError, match="unsuccessful required check"):
        authorize(checks=failed)

    wrong_app = check_runs()
    wrong_app["check_runs"][0]["app"]["id"] = 999
    with pytest.raises(release.AuthorizationError, match="missing required checks"):
        authorize(checks=wrong_app)


@pytest.mark.parametrize("conclusion", ["skipped", "neutral"])
def test_draft_or_skipped_checks_are_not_release_authorization(conclusion: str) -> None:
    checks = check_runs()
    checks["check_runs"][0]["conclusion"] = conclusion
    with pytest.raises(release.AuthorizationError, match="unsuccessful required check"):
        authorize(checks=checks)

    checks["check_runs"][0].update(name="draft-quality", conclusion="success")
    with pytest.raises(release.AuthorizationError, match="missing required checks"):
        authorize(checks=checks)


def test_duplicate_or_incomplete_latest_check_response_fails_closed() -> None:
    checks = check_runs()
    checks["check_runs"].append(
        {
            "name": "quality",
            "conclusion": "success",
            "status": "completed",
            "head_sha": "c" * 40,
            "completed_at": "2026-08-10T10:02:00Z",
            "app": {"id": 15368},
        }
    )
    checks["total_count"] = 3
    with pytest.raises(release.AuthorizationError, match="duplicate required check"):
        authorize(checks=checks)

    checks = check_runs()
    checks["total_count"] = 101
    with pytest.raises(release.AuthorizationError, match="response is malformed"):
        authorize(checks=checks)


def test_required_check_and_ruleset_synchronization_are_exact() -> None:
    checks = check_runs()
    checks["check_runs"][0]["head_sha"] = "f" * 40
    with pytest.raises(release.AuthorizationError, match="not bound"):
        authorize(checks=checks)

    checks = check_runs()
    checks["check_runs"][0]["status"] = "in_progress"
    with pytest.raises(release.AuthorizationError, match="unsuccessful"):
        authorize(checks=checks)

    protection = ruleset()
    protection["rules"][0]["parameters"]["strict_required_status_checks_policy"] = False
    with pytest.raises(release.AuthorizationError, match="strict base"):
        authorize(protection=protection)


def test_release_workflow_accepts_only_main_dispatches_with_explicit_identities() -> None:
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    assert {name: (field["required"], field["type"]) for name, field in inputs.items()} == {
        "pull-request-number": ("true", "number"),
        "version": ("true", "string"),
        "merge-commit": ("true", "string"),
        "reviewed-head": ("true", "string"),
        "reviewed-base": ("true", "string"),
    }

    jobs = workflow["jobs"]
    assert {name for name, job in jobs.items() if "needs" not in job} == {"authorize"}
    gate = jobs["authorize"]["if"]
    assert gate == (
        "github.event_name == 'workflow_dispatch' && github.event.repository.private == false && "
        "github.ref == 'refs/heads/main'"
    )
    concurrency = workflow["concurrency"]
    assert " ".join(concurrency["group"].split()) == (
        f"${{{{ {gate} && 'production-release' || format('release-ignored-{{0}}', github.run_id) }}}}"
    )
    assert concurrency["cancel-in-progress"] == "false"
    assert jobs["build"]["needs"] == "authorize"
    assert jobs["build"]["if"] == "needs.authorize.outputs.approved == 'true'"
    for publisher in ("publish-testpypi", "publish-pypi", "github-release"):
        assert "github.ref == 'refs/heads/main'" in jobs[publisher]["if"]


@pytest.mark.parametrize(
    "scenario",
    [
        "matched",
        "current",
        "wrong_ref",
        "wrong_base",
        "wrong_parent",
        "missing_merge",
        "fork",
        "retired",
        "side_parent",
    ],
)
def test_dispatch_verifies_protected_policy_before_checkout(tmp_path: Path, scenario: str) -> None:
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["authorize"]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    trusted_checkout, gate, checkout = job["steps"][:3]
    assert "if" not in trusted_checkout
    assert trusted_checkout["with"] == {
        "ref": "${{ github.sha }}",
        "path": "dispatch-main",
        "fetch-depth": 0,
        "persist-credentials": False,
    }
    assert "if" not in gate
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {
        "ref": "${{ inputs['reviewed-base'] }}",
        "persist-credentials": False,
    }

    history = tmp_path / "dispatch-main"
    history.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=history, text=True).strip()

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Synthetic User")
    git("config", "user.email", "synthetic@example.invalid")
    git("commit", "--allow-empty", "-qm", "historical policy")
    base = git("rev-parse", "HEAD")
    git("commit", "--allow-empty", "-qm", "squash release")
    merge = git("rev-parse", "HEAD")
    if scenario in {"retired", "side_parent"}:
        git("switch", "-qc", "restored-main", base)
    if scenario != "current":
        git("commit", "--allow-empty", "-qm", "current policy")
    if scenario == "side_parent":
        git("merge", "--no-ff", "-qm", "merge old history as a side parent", merge)
        git("merge-base", "--is-ancestor", merge, "HEAD")
    dispatch_sha = git("rev-parse", "HEAD")

    repository = "example/open-code-review-toolkit"
    pr = release_pr()
    pr["base"]["repo"] = {"full_name": repository}
    pr["base"]["sha"] = base
    pr["merge_commit_sha"] = merge
    if scenario == "missing_merge":
        del pr["merge_commit_sha"]
    if scenario == "fork":
        pr["head"]["repo"]["full_name"] = "fork/open-code-review-toolkit"
    parent = dispatch_sha if scenario == "wrong_parent" else base
    (tmp_path / "pr.json").write_text(json.dumps(pr))
    (tmp_path / "merge.json").write_text(json.dumps(commit_payload(merge, "e" * 40, [parent])))
    fake_curl = tmp_path / "curl"
    fake_curl.write_text(
        "#!/bin/sh\n"
        'case " $* " in\n'
        '  *" --max-time 30 --max-filesize 1048576 "*) ;;\n'
        "  *) exit 1 ;;\n"
        "esac\n"
        "for url do :; done\n"
        'case "$url" in\n'
        '  "https://api.github.com/repos/$GITHUB_REPOSITORY/pulls/$PR_NUMBER")\n'
        '    case " $* " in\n'
        '      *" X-GitHub-Api-Version: 2022-11-28 "*) cat pr.json ;;\n'
        "      *) jq 'del(.merge_commit_sha)' pr.json ;;\n"
        "    esac ;;\n"
        '  "https://api.github.com/repos/$GITHUB_REPOSITORY/git/commits/$MERGE")\n'
        '    case " $* " in\n'
        '      *" X-GitHub-Api-Version: 2026-03-10 "*) cat merge.json ;;\n'
        "      *) exit 1 ;;\n"
        "    esac ;;\n"
        "  *) exit 1 ;;\n"
        "esac\n"
    )
    fake_curl.chmod(0o700)
    environment = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "GITHUB_REPOSITORY": repository,
        "GITHUB_REF": "refs/heads/Main" if scenario == "wrong_ref" else "refs/heads/main",
        "GITHUB_SHA": dispatch_sha,
        "GH_TOKEN": "synthetic-token",
        "PR_NUMBER": "5",
        "VERSION": "0.1.0",
        "HEAD": "c" * 40,
        "MERGE": merge,
        "BASE": dispatch_sha if scenario == "wrong_base" else base,
    }
    completed = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", gate["run"]],
        cwd=tmp_path,
        env=environment,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert (completed.returncode == 0) is (scenario in {"matched", "current"}), completed.stderr
    if scenario in {"retired", "side_parent"}:
        assert "outside the dispatch main first-parent history" in completed.stderr
    elif scenario == "wrong_ref":
        assert "release dispatch must run from refs/heads/main" in completed.stderr
    elif scenario in {"wrong_base", "fork", "missing_merge"}:
        assert "release pull request does not match the requested identities" in completed.stderr
    elif scenario == "wrong_parent":
        assert "release merge is not a squash of the requested protected base" in completed.stderr


def test_release_workflow_keeps_strict_release_authorization() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")

    assert "python scripts/release_authorization.py" in workflow
    assert "Candidate head and merge commits are inspected only as data" in workflow
    assert (
        "GITHUB_API_VERSION=2022-11-28 scripts/bounded_github_api.sh \\\n"
        '            "repos/${REPOSITORY}/pulls/${PR_NUMBER}" /tmp/release-pr.json'
    ) in workflow
    assert 'test "${RELEASE_BRANCH}" = "release/v${VERSION}"' in workflow
    assert "repos/${REPOSITORY}/rules/branches/main" in workflow
    assert "commits/${HEAD_SHA}/check-runs?filter=latest&per_page=100" in workflow
    assert "scripts/bounded_github_api.sh" in workflow
    assert "max_bytes=${5:-1048576}" in BOUNDED_API.read_text(encoding="utf-8")
    assert '--max-filesize "${max_bytes}"' in BOUNDED_API.read_text(encoding="utf-8")
    assert "application/octet-stream" in BOUNDED_API.read_text(encoding="utf-8")
    assert "--proto-redir '=https'" in BOUNDED_API.read_text(encoding="utf-8")
    assert "Reading them\n          # anonymously" in workflow
    assert "--head-commit-json" in workflow
    assert "--merge-commit-json" in workflow
    assert "--check-runs-json" in workflow
    assert "--ruleset-json" in workflow
    assert "contents/.release-metadata.json?ref=${MERGE_SHA}" in workflow
    assert "--release-metadata-contents-json /tmp/release-metadata-contents.json" in workflow
    assert "--requested-head" in workflow
    assert "--requested-base" in workflow
    assert "Validate tracked release issues before publication" in workflow
    assert "--validate-issue-only" in workflow
    assert 'test "$(git rev-parse HEAD^{tree})" = "${EXPECTED_TREE}"' in workflow
    assert 'test "$(git rev-parse FETCH_HEAD^{tree})" = "${EXPECTED_TREE}"' in workflow


def test_bounded_github_helper_rejects_unknown_endpoints_and_writes_atomically(
    tmp_path: Path,
) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    curl = fake_bin / "curl"
    curl.write_text(
        "#!/bin/sh\n"
        "output=\n"
        "previous=\n"
        'for argument in "$@"; do\n'
        '  if [ "${previous}" = --output ]; then output=${argument}; fi\n'
        "  previous=${argument}\n"
        "done\n"
        "printf 'partial' > \"${output}\"\n"
        "printf '500'\n"
        "exit 0\n",
        encoding="utf-8",
    )
    curl.chmod(0o700)
    output = tmp_path / "response.json"
    output.write_text("original", encoding="utf-8")
    environment = dict(os.environ)
    environment.update(
        {
            "PATH": f"{fake_bin}:{Path(sys.executable).parent}:/usr/bin:/bin",
            "GH_TOKEN": "synthetic-token",
        }
    )

    rejected = subprocess.run(
        [str(BOUNDED_API), "repos/synthetic/project/unknown", str(output)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )
    assert rejected.returncode == 1
    assert output.read_text(encoding="utf-8") == "original"

    failed = subprocess.run(
        [str(BOUNDED_API), "repos/synthetic/project/issues/7", str(output)],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )
    assert failed.returncode == 1
    assert output.read_text(encoding="utf-8") == "original"
    assert not list(tmp_path.glob(".bounded-github-api.*"))


def test_bounded_github_helper_uses_redirect_safe_bearer_auth(tmp_path: Path) -> None:
    helper = BOUNDED_API.read_text(encoding="utf-8")
    assert '--oauth2-bearer "${GH_TOKEN:?GH_TOKEN is required}"' in helper
    assert 'header "Authorization:' not in helper
    assert 'mktemp "${output_directory}/.bounded-github-api.XXXXXX"' in helper
