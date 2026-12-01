from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "contributor_intake", ROOT / "scripts/contributor_intake.py"
)
assert SPEC is not None and SPEC.loader is not None
gate = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = gate
SPEC.loader.exec_module(gate)

BASE = "a" * 40
HEAD = "b" * 40
POLICY = "c" * 40


class Api:
    def __init__(self, responses: dict[str, Any]) -> None:
        self.responses = responses

    def request(self, endpoint: str, **kwargs: Any) -> Any:
        response = self.responses[endpoint]
        return response(**kwargs) if callable(response) else response


def user(account: tuple[int, str, str]) -> dict[str, Any]:
    account_id, login, account_type = account
    return {"id": account_id, "login": login, "type": account_type}


def candidate() -> Any:
    return gate.PullRequest(
        number=1,
        target="dev",
        base=BASE,
        source="contribution",
        source_repo=456,
        head=HEAD,
        author=(123, "contributor", "User"),
        base_owner=(987, "owner", "User"),
        source_app=None,
        release_title_matches=False,
        draft=False,
        changed_files=1,
        commits=1,
    )


def change(
    filename: str,
    *,
    status: str = "modified",
    old: str = "existing_text",
    new: str = "revised_text",
    **metadata: Any,
) -> dict[str, Any]:
    patch = "@@ -1 +1 @@"
    if old:
        patch += f"\n-{old}"
    if new:
        patch += f"\n+{new}"
    return {
        "filename": filename,
        "status": status,
        "additions": int(bool(new)),
        "deletions": int(bool(old)),
        "patch": patch,
        **metadata,
    }


def comparison(file: dict[str, Any], *, commits: list[Any] | None = None) -> Api:
    data = {
        "base_commit": {"sha": BASE},
        "merge_base_commit": {"sha": BASE},
        "total_commits": 1,
        "files": [file],
        "commits": commits,
    }
    return Api({f"compare/{BASE}...{HEAD}?per_page={gate.MAX_BOT_COMMITS if commits else 1}": data})


def test_fork_routes_depend_on_repository_identity_and_exact_target() -> None:
    fork = candidate()
    ordinary = change("src/ocr_toolkit/feature.py", new="from pathlib import Path")
    assert gate.admission(comparison(ordinary), fork)[0]
    # A maintainer account and reserved ref on a fork confer no promotion authority.
    wrong_repo = replace(fork, source="dev", target="main", author=(789, "maintainer", "User"))
    assert not gate.admission(Api({}), wrong_repo)[0]
    assert not gate.admission(Api({}), replace(fork, draft=True))[0]


@pytest.mark.parametrize(
    "file",
    [
        change("uv.lock", status="added", old=""),
        change("pyproject.toml", status="removed", new=""),
        change("src/ocr_toolkit/_qualified_handoffs.json", old='"size": 1', new='"size": 2'),
        change(".python-version", old="3.14", new="3.15"),
        change(".tool-versions", old="uv 0.13.8", new="uv 0.13.10"),
        change("new-file.txt", status="renamed", old="", new="", previous_filename="uv.lock"),
        change("scripts/setup.sh", status="renamed", previous_filename="src/feature.py"),
        change("examples/gitlab/ocr-review.gitlab-ci.yml"),
        change(".github/WORKFLOWS/added.yml", status="added", old=""),
        change("nested/action.yaml", old="    uses: org/action@reference"),
        change("misc/unknown.txt", new="wget https://downloads.example.invalid/app"),
        change("misc/unknown.txt", old="git+https://git.example.invalid/project", new=""),
        change("misc/file.txt", new="    index-url: https://pypi.example.invalid"),
        change("misc/file.txt", new="    --extra-index-url https://pypi.example.invalid"),
        change("misc/file.txt", new=" FROM python:3.13"),
        {"filename": "file.bin", "status": "modified", "additions": 0, "deletions": 0},
        {**change("file.txt"), "additions": 2},
    ],
)
def test_fork_governed_or_incomplete_change_is_rejected(file: dict[str, Any]) -> None:
    assert not gate.admission(comparison(file), candidate())[0]


def test_incomplete_or_wrong_comparison_cannot_allow_intake() -> None:
    api = comparison(change("file.txt"))
    with pytest.raises(gate.IntakeError, match="disagrees"):
        gate.admission(api, replace(candidate(), changed_files=2))
    with pytest.raises(gate.IntakeError, match="limit"):
        gate.admission(api, replace(candidate(), changed_files=gate.MAX_COMPARE_FILES))


@pytest.mark.parametrize("role, approved", [("admin", True), ("maintain", True), ("write", False)])
def test_same_repo_dependency_updates_require_current_maintainer_role(
    role: str, approved: bool
) -> None:
    author = (789, "maintainer", "User")
    pull = replace(candidate(), source_repo=gate.REPOSITORY_ID, author=author)
    permission = {"role_name": role, "user": user(author)}
    assert (
        gate.admission(Api({"collaborators/maintainer/permission": permission}), pull)[0]
        is approved
    )
    bad_id = {**permission, "user": user((790, "maintainer", "User"))}
    assert not gate.admission(Api({"collaborators/maintainer/permission": bad_id}), pull)[0]


def test_maintainer_main_routes_require_promotion_or_exact_release() -> None:
    author = (789, "maintainer", "User")
    api = Api({"collaborators/maintainer/permission": {"role_name": "admin", "user": user(author)}})
    pull = replace(candidate(), target="main", source_repo=gate.REPOSITORY_ID, author=author)
    assert gate.admission(api, replace(pull, source="dev"))[0]
    assert gate.admission(api, replace(pull, source="release/v0.16.1", release_title_matches=True))[
        0
    ]
    assert not gate.admission(api, replace(pull, source="release/v0.16.1"))[0]
    assert not gate.admission(api, replace(pull, source="maintainer/0.16.1-intake"))[0]
    assert not gate.admission(api, replace(pull, source="maintainer/other"))[0]


def test_repo_owner_is_admitted_from_authenticated_base_metadata_without_collaborator_lookup() -> (
    None
):
    pull = replace(candidate(), source_repo=gate.REPOSITORY_ID, target="main", source="dev")
    assert gate.admission(Api({}), replace(pull, author=pull.base_owner))[0]
    assert not gate.admission(Api({}), replace(pull, author=pull.base_owner, source_repo=9876))[0]


def signed_bot_commit() -> dict[str, Any]:
    return {
        "sha": HEAD,
        "author": user(gate.DEPENDABOT),
        "committer": user(gate.GITHUB_WEB_FLOW),
        "parents": [{"sha": BASE}],
        "commit": {"verification": {"verified": True, "reason": "valid", "signature": "signature"}},
    }


def bot_pr() -> Any:
    return replace(
        candidate(),
        source_repo=gate.REPOSITORY_ID,
        source="dependabot/uv/update",
        author=gate.DEPENDABOT,
    )


def test_dependabot_requires_authenticated_author_and_verified_exact_head() -> None:
    pull = bot_pr()
    lock = change("uv.lock")
    signed = signed_bot_commit()
    api = comparison(lock, commits=[signed])
    assert gate.admission(api, pull)[0]
    assert gate.admission(api, replace(pull, source_app=gate.DEPENDABOT_APP_ID))[0]
    assert not gate.admission(Api({}), replace(pull, source_app=999))[0]
    assert not gate.admission(Api({}), replace(pull, target="main"))[0]
    assert not gate.admission(Api({}), replace(pull, author=(1234, "dependabot[bot]", "Bot")))[0]
    assert not gate.admission(comparison(lock), replace(pull, source_repo=1234))[0]
    assert not gate.admission(comparison(lock, commits=[{**signed, "sha": POLICY}]), pull)[0]
    assert not gate.admission(
        comparison(lock, commits=[{**signed, "commit": {"verification": {"verified": False}}}]),
        pull,
    )[0]
    assert not gate.admission(
        comparison(lock, commits=[{**signed, "parents": [{"sha": POLICY}]}]), pull
    )[0]


def test_dependabot_action_changes_are_same_action_pin_updates() -> None:
    pull = replace(bot_pr(), source="dependabot/github_actions/update")
    workflow = ".github/workflows/ci.yml"
    old = f"    - uses: org/action@{BASE} # v1"
    new = f"    - uses: org/action@{HEAD} # v2"
    files = [
        change(workflow, old=old, new=new),
        change(workflow, old=old, new=new.replace("org/", "other/")),
    ]
    for file, approved in zip(files, (True, False), strict=True):
        assert gate.admission(comparison(file, commits=[signed_bot_commit()]), pull)[0] is approved
    assert not gate.admission(
        comparison(
            change(workflow, old=old, new="    - run: echo check"), commits=[signed_bot_commit()]
        ),
        pull,
    )[0]


def action_patch(patch: str) -> dict[str, Any]:
    lines = patch.split("\n")
    return {
        "filename": ".github/workflows/ci.yml",
        "status": "modified",
        "patch": patch,
        "additions": sum(line.startswith("+") for line in lines),
        "deletions": sum(line.startswith("-") for line in lines),
    }


def test_dependabot_can_update_several_pins_in_place() -> None:
    old = f"    - uses: org/first@{BASE} # v1"
    new = f"    - uses: org/first@{HEAD} # v2"
    old_second = old.replace("first", "second")
    new_second = new.replace("first", "second")
    patch = (
        f"@@ -2,2 +2,2 @@\n-{old}\n-{old_second}\n+{new}\n+{new_second}\n"
        f"@@ -17 +17 @@ another job\n-{old_second}\n+{new_second}"
    )
    pull = replace(bot_pr(), source="dependabot/github_actions/update")
    assert gate.admission(comparison(action_patch(patch), commits=[signed_bot_commit()]), pull)[0]


@pytest.mark.parametrize("movement", ["reorder", "relocate", "different-hunk", "indent", "old-pin"])
def test_dependabot_rejects_non_in_place_action_updates(movement: str) -> None:
    old = f"    - uses: org/first@{BASE} # v1"
    new = f"    - uses: org/first@{HEAD} # v2"
    old_second = old.replace("first", "second")
    new_second = new.replace("first", "second")
    patches = {
        "reorder": f"@@ -2,2 +2,2 @@\n-{old}\n-{old_second}\n+{new_second}\n+{new}",
        "relocate": f"@@ -2,2 +2,2 @@\n-{old}\n     - run: echo check\n+{new}",
        "different-hunk": f"@@ -2 +1,0 @@\n-{old}\n@@ -13,0 +13 @@\n+{new}",
        "indent": f"@@ -2 +2 @@\n-{old}\n+  {new}",
        "old-pin": f"@@ -2 +2 @@\n-{old}\n+{old.replace('# v1', '# v2')}",
    }
    pull = replace(bot_pr(), source="dependabot/github_actions/update")
    assert not gate.admission(
        comparison(action_patch(patches[movement]), commits=[signed_bot_commit()]), pull
    )[0]


@pytest.mark.parametrize(
    "app_id,client_id,private_key,exit_code,enabled",
    [
        ("", "", "", 0, False),
        ("123", "client-id", "private-key", 0, True),
        ("123", "", "", 1, False),
        ("", "client-id", "private-key", 1, False),
        ("", "", "private-key", 1, False),
        ("123", "client-id", "", 1, False),
        ("invalid-id", "client-id", "private-key", 1, False),
    ],
)
def test_publisher_configuration_is_validated_before_requesting_a_token(
    tmp_path: Path, app_id: str, client_id: str, private_key: str, exit_code: int, enabled: bool
) -> None:
    workflow = ROOT / ".github/workflows/contributor-intake.yml"
    steps = yaml.load(workflow.read_text(), Loader=yaml.BaseLoader)["jobs"]["evaluate"]["steps"]
    validation, publisher = (
        next(step for step in steps if step.get("id") == target)
        for target in (
            "publisher-config",
            "publisher",
        )
    )
    assert steps.index(validation) < steps.index(publisher)
    assert publisher["if"] == "steps.publisher-config.outputs.enabled == 'true'"
    output = tmp_path / "output"
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", validation["run"]],
        env={
            **os.environ,
            "GITHUB_OUTPUT": str(output),
            "INTAKE_APP_ID": app_id,
            "INTAKE_APP_CLIENT_ID": client_id,
            "INTAKE_APP_PRIVATE_KEY": private_key,
        },
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )
    assert result.returncode == exit_code
    if enabled:
        assert output.read_text() == "enabled=true\n"
    else:
        assert not output.exists()
    if exit_code:
        assert "or clear all three for advisory mode" in result.stderr
        assert "private-key" not in result.stderr + result.stdout


def pull_json(pull: Any, *, title: str = "Change") -> dict[str, Any]:
    return {
        "number": pull.number,
        "state": "open",
        "draft": pull.draft,
        "title": title,
        "user": user(pull.author),
        "base": {
            "ref": pull.target,
            "sha": pull.base,
            "repo": {"id": gate.REPOSITORY_ID, "owner": user(pull.base_owner)},
        },
        "head": {"ref": pull.source, "sha": pull.head, "repo": {"id": pull.source_repo}},
        "changed_files": pull.changed_files,
        "commits": pull.commits,
        "performed_via_github_app": {"id": pull.source_app}
        if pull.source_app is not None
        else None,
    }


def test_release_title_must_match_branch_version_exactly() -> None:
    pull = replace(candidate(), target="main", source="release/v0.16.1")
    assert gate.PullRequest.from_api(pull_json(pull, title="Release v0.16.1")).release_title_matches
    assert not gate.PullRequest.from_api(
        pull_json(pull, title="Release v0.16.2")
    ).release_title_matches


def test_app_published_result_names_target_and_identifies_pr_base_head_and_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pull = candidate()
    monkeypatch.setenv("INTAKE_APP_ID", "888")
    monkeypatch.setenv("INTAKE_APP_SLUG", "intake-publisher")

    def post(*, method: str, body: dict[str, Any]) -> dict[str, Any]:
        assert method == "POST"
        assert body["name"] == "Trusted admission / dev"
        assert body["external_id"] == f"1:dev:{BASE}:{HEAD}:{POLICY}"
        assert body["conclusion"] == "failure"
        return {**body, "app": {"id": 888}}

    api = Api(
        {
            "/apps/intake-publisher": {"slug": "intake-publisher", "id": 888},
            f"commits/{HEAD}/check-runs?check_name=Trusted+admission+%2F+dev&filter=latest&per_page=100&app_id=888": {
                "total_count": 0,
                "check_runs": [],
            },
            "check-runs": post,
        }
    )
    gate.publish(api, pull, POLICY, False, "Denied.")


def test_app_refresh_updates_the_existing_same_revision_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pull = replace(candidate(), target="main", source_repo=gate.REPOSITORY_ID, source="dev")
    monkeypatch.setenv("INTAKE_APP_ID", "888")
    monkeypatch.setenv("INTAKE_APP_SLUG", "intake-publisher")
    existing = {"id": 17, "name": "Trusted admission / main", "head_sha": HEAD, "app": {"id": 888}}

    def update(*, method: str, body: dict[str, Any]) -> dict[str, Any]:
        assert method == "PATCH"
        assert body["external_id"] == f"1:main:{BASE}:{HEAD}:{POLICY}"
        assert body["conclusion"] == "success"
        return {**existing, **body}

    api = Api(
        {
            "/apps/intake-publisher": {"slug": "intake-publisher", "id": 888},
            f"commits/{HEAD}/check-runs?check_name=Trusted+admission+%2F+main&filter=latest&per_page=100&app_id=888": {
                "total_count": 1,
                "check_runs": [existing],
            },
            "check-runs/17": update,
        }
    )
    gate.publish(api, pull, POLICY, True, "Approved.")
    existing["app"] = {"id": 999}
    with pytest.raises(gate.IntakeError, match="previous check did not match"):
        gate.publish(api, pull, POLICY, True, "Approved.")


def test_publish_rejects_mismatched_app_identity_before_check_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("INTAKE_APP_ID", "888")
    monkeypatch.setenv("INTAKE_APP_SLUG", "different-app")
    api = Api({"/apps/different-app": {"slug": "different-app", "id": 999}})
    with pytest.raises(gate.IntakeError, match="identity does not match INTAKE_APP_ID"):
        gate.publish(api, candidate(), POLICY, True, "Approved.")
    monkeypatch.setenv("INTAKE_APP_SLUG", "../untrusted")
    with pytest.raises(gate.IntakeError, match="slug is missing or malformed"):
        gate.publish(Api({}), candidate(), POLICY, True, "Approved.")


def run_json(pull: Any) -> dict[str, Any]:
    data = pull_json(pull)
    return {
        "id": 8,
        "run_attempt": 3,
        "workflow_id": gate.CI_WORKFLOW_ID,
        "path": gate.CI_WORKFLOW_PATH,
        "event": "pull_request",
        "status": "completed",
        "repository": {"id": gate.REPOSITORY_ID},
        "head_repository": {"id": pull.source_repo},
        "head_branch": pull.source,
        "head_sha": pull.head,
        "pull_requests": [{key: data[key] for key in ("number", "base", "head")}],
    }


def set_event(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, payload: dict[str, Any]
) -> Path:
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps({"repository": {"id": gate.REPOSITORY_ID}, **payload}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setenv("GITHUB_EVENT_NAME", name)
    return event_path


def test_workflow_rechecks_exact_event_and_live_revision_before_publishing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pull = candidate()
    run = run_json(pull)
    set_event(monkeypatch, tmp_path, "workflow_run", {"action": "completed", "workflow_run": run})
    monkeypatch.setenv("GITHUB_REPOSITORY", gate.REPOSITORY)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_SHA", POLICY)
    monkeypatch.setenv("INTAKE_CHECK_TOKEN", "install-token")
    api = comparison(change("src/feature.py"))
    api.responses.update(
        {
            "git/ref/heads/main": {"ref": "refs/heads/main", "object": {"sha": POLICY}},
            "git/ref/heads/dev": {"ref": "refs/heads/dev", "object": {"sha": BASE}},
            "actions/runs/8": run,
            "pulls/1": lambda: next(snapshots),
        }
    )
    snapshots = iter([pull_json(pull), pull_json(replace(pull, head=POLICY))])
    monkeypatch.setattr(gate, "GitHub", lambda _token: api)
    assert gate.main() == 1
    assert "changed while being checked" in capsys.readouterr().err

    api.responses["pulls/1"] = pull_json(replace(pull, target="main"))
    assert gate.main() == 1
    assert "changed after the event" in capsys.readouterr().err

    api.responses["git/ref/heads/dev"]["object"]["sha"] = HEAD
    assert gate.main() == 1
    assert "protected base moved" in capsys.readouterr().err

    api.responses["git/ref/heads/main"]["object"]["sha"] = BASE
    assert gate.main() == 1
    assert "policy is stale" in capsys.readouterr().err


@pytest.mark.parametrize(
    "field,value",
    [
        ("workflow_id", 999),
        ("path", ".github/workflows/other.yml"),
        ("event", "pull_request_target"),
        ("status", "queued"),
        ("head_repository", {"id": 9999}),
        ("head_branch", "different"),
        ("head_sha", POLICY),
        ("pull_requests", []),
    ],
)
def test_ci_requires_exact_workflow_and_immutable_pr_association(field: str, value: Any) -> None:
    run = run_json(candidate())
    with pytest.raises(gate.IntakeError):
        gate.ci_subject({**run, field: value})
    with pytest.raises(gate.IntakeError, match="no unique PR association"):
        gate.ci_subject({**run, "pull_requests": run["pull_requests"] * 2})


def test_no_fork_association_can_be_refreshed_by_exact_manual_dispatch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pull = candidate()
    run = {**run_json(pull), "pull_requests": []}
    set_event(monkeypatch, tmp_path, "workflow_run", {"action": "completed", "workflow_run": run})
    with pytest.raises(gate.IntakeError, match="no unique PR association"):
        gate.requested_pull(Api({}))

    run["pull_requests"] = run_json(pull)["pull_requests"]
    set_event(monkeypatch, tmp_path, "workflow_run", {"action": "completed", "workflow_run": run})
    with pytest.raises(gate.IntakeError, match="attempt or PR association changed"):
        gate.requested_pull(Api({"actions/runs/8": {**run, "run_attempt": 4}}))

    set_event(
        monkeypatch,
        tmp_path,
        "workflow_dispatch",
        {"inputs": {"pull-request-number": "1", "target": "dev", "base": BASE, "head": HEAD}},
    )
    monkeypatch.setenv("GITHUB_REPOSITORY", gate.REPOSITORY)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_SHA", POLICY)
    monkeypatch.delenv("INTAKE_APP_ID", raising=False)
    monkeypatch.delenv("INTAKE_CHECK_TOKEN", raising=False)
    api = comparison(change("src/feature.py"))
    api.responses.update(
        {
            "git/ref/heads/main": {"ref": "refs/heads/main", "object": {"sha": POLICY}},
            "git/ref/heads/dev": {"ref": "refs/heads/dev", "object": {"sha": BASE}},
            "pulls/1": pull_json(pull),
        }
    )
    monkeypatch.setattr(gate, "GitHub", lambda _token: api)
    assert gate.main() == 0
    assert "eligible for maintainer review on dev" in capsys.readouterr().out
