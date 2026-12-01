#!/usr/bin/env python3
"""Evaluate contributor intake using bounded GitHub metadata and immutable diffs."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

REPOSITORY = "xeonvs/open-code-review-toolkit"
REPOSITORY_ID = 1303814119
API_ORIGIN = "https://api.github.com"
API_URL = f"{API_ORIGIN}/repos/{REPOSITORY}/"
CI_WORKFLOW_ID = 315030197
CI_WORKFLOW_PATH = ".github/workflows/ci.yml"
MAX_RESPONSE_BYTES = 4_194_304
MAX_COMPARE_FILES = 300  # GitHub truncates the compare result here.
MAX_BOT_COMMITS = 25
DEPENDABOT = (49699333, "dependabot[bot]", "Bot")
DEPENDABOT_APP_ID = 29110
GITHUB_WEB_FLOW = (19864447, "web-flow", "User")
SHA_RE = re.compile(r"[0-9a-f]{40}")
LOGIN_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
RELEASE_REF_RE = re.compile(r"release/v([0-9]+\.[0-9]+\.[0-9]+)")
ACTION_PIN_RE = re.compile(
    r"( *(?:- +)?uses: +[\w.-]+/[\w.-]+(?:/[\w./-]+)?@)([0-9a-f]{40})(?: +#[^\r\n]*)? *"
)
HUNK_HEADER_RE = re.compile(
    r"@@ -([0-9]{1,10})(?:,([0-9]{1,10}))? \+([0-9]{1,10})(?:,([0-9]{1,10}))? @@(?: .*)?"
)
SUPPLY_LINE_RE = re.compile(
    r"(?:^\s*(?:-\s+)?(?:uses|image|include|index[-_]url|extra[-_]index[-_]url)\s*:"
    r"|^\s*(?-i:FROM)\s+|(?:@|\b)sha256:[0-9a-f]{64}\b"
    r"|\bgit\+https?://|\s@\s+https?://|/releases/download/"
    r"|--(?:extra-)?index-url\b|--find-links\b|--(?:require-)?hash(?:es)?\b"
    r"|\b(?:curl|wget|uvx|pipx)\s|\b(?:pip[0-9.]*|uv\s+pip|npm|pnpm|yarn|apt(?:-get)?|brew)"
    r"\s+(?:install|add|ci|sync)\b|\buv\s+(?:sync|tool\s+install)\b"
    r"|\b(?:docker|podman)\s+(?:pull|build)\b)",
    re.IGNORECASE,
)
CONTROL_FILES = frozenset(
    {
        ".gitmodules",
        ".python-version",
        ".tool-versions",
        "codeowners",
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "pip.conf",
        "pip.ini",
        "pipfile",
        "uv.toml",
        "tox.ini",
        "makefile",
        "mise.toml",
        "justfile",
        "package.json",
        "npm-shrinkwrap.json",
        ".npmrc",
        "gemfile",
        "go.mod",
        "go.sum",
        "cargo.toml",
        "composer.json",
        "pom.xml",
        "nuget.config",
        "global.json",
        "packages.config",
    }
)


class IntakeError(ValueError):
    """GitHub state could not establish an admission result."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class GitHub:
    def __init__(self, token: str) -> None:
        if not token:
            raise IntakeError("GitHub API credentials are unavailable")
        self.token = token
        self.opener = urllib.request.build_opener(NoRedirect())

    def request(
        self, endpoint: str, *, method: str = "GET", body: dict[str, Any] | None = None
    ) -> Any:
        url = API_ORIGIN + endpoint if endpoint.startswith("/apps/") else API_URL + endpoint
        request = urllib.request.Request(
            url,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2026-03-10",
            },
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise IntakeError("GitHub API response exceeds the intake byte limit")
            return json.loads(raw)
        except urllib.error.HTTPError as error:
            raise IntakeError(f"GitHub API returned HTTP {error.code}") from None
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            raise IntakeError("GitHub API response is unavailable or malformed") from None


def as_object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise IntakeError("GitHub metadata is missing or malformed")
    return value


def as_count(value: Any, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise IntakeError("GitHub metadata contains an invalid count or ID")
    return value


def as_sha(value: Any) -> str:
    if not isinstance(value, str) or not SHA_RE.fullmatch(value):
        raise IntakeError("GitHub metadata contains an invalid revision")
    return value


def identity(value: Any) -> tuple[Any, Any, Any]:
    user = as_object(value)
    return (user.get("id"), user.get("login"), user.get("type"))


@dataclass(frozen=True)
class PullRequest:
    number: int
    target: str
    base: str
    source: str
    source_repo: int
    head: str
    author: tuple[Any, Any, Any]
    base_owner: tuple[Any, Any, Any]
    source_app: int | None
    release_title_matches: bool
    draft: bool
    changed_files: int
    commits: int

    @classmethod
    def from_api(cls, data: Any) -> PullRequest:
        pull = as_object(data)
        base = as_object(pull.get("base"))
        base_repo = as_object(base.get("repo"))
        head = as_object(pull.get("head"))
        target = base.get("ref")
        source = head.get("ref")
        if (
            pull.get("state") != "open"
            or base_repo.get("id") != REPOSITORY_ID
            or target not in {"main", "dev"}
            or not isinstance(source, str)
            or not 1 <= len(source) <= 255
            or type(pull.get("draft")) is not bool
        ):
            raise IntakeError("pull request has no open protected intake route")
        app = pull.get("performed_via_github_app")
        release = RELEASE_REF_RE.fullmatch(source)
        return cls(
            number=as_count(pull.get("number"), minimum=1),
            target=target,
            base=as_sha(base.get("sha")),
            source=source,
            source_repo=as_count(as_object(head.get("repo")).get("id"), minimum=1),
            head=as_sha(head.get("sha")),
            author=identity(pull.get("user")),
            base_owner=identity(base_repo.get("owner")),
            source_app=as_count(as_object(app).get("id"), minimum=1) if app is not None else None,
            release_title_matches=bool(release and pull.get("title") == f"Release v{release[1]}"),
            draft=pull["draft"],
            changed_files=as_count(pull.get("changed_files")),
            commits=as_count(pull.get("commits")),
        )

    @property
    def proof(self) -> str:
        return (
            f"PR #{self.number} into {self.target}, base {self.base}, "
            f"head {self.head}, source repository ID {self.source_repo}"
        )


def is_maintainer(api: GitHub, pull: PullRequest) -> bool:
    account_id, login, account_type = pull.author
    if (
        type(account_id) is not int
        or account_id < 1
        or account_type != "User"
        or not isinstance(login, str)
        or not LOGIN_RE.fullmatch(login)
    ):
        return False
    # GitHub's authenticated base-repository owner record establishes ownership
    # independently of the collaborator endpoint for this user-owned repository.
    if pull.author == pull.base_owner:
        return True
    permission = as_object(api.request(f"collaborators/{login}/permission"))
    # GitHub calls both maintain and write the `write` permission value.
    user = as_object(permission.get("user")) if permission.get("user") is not None else {}
    return user.get("id") == account_id and permission.get("role_name") in {"admin", "maintain"}


def is_control_path(path: str) -> bool:
    path = path.casefold()
    name = PurePosixPath(path).name
    return (
        path.startswith((".github/", "scripts/", "compatibility/", "examples/gitlab/", ".codex/"))
        or path.startswith(".release-")
        or path
        in {
            "src/ocr_toolkit/_qualified_handoffs.json",
            "src/ocr_toolkit/_version.py",
            "src/ocr_toolkit/preflight.py",
        }
        or name in CONTROL_FILES
        or name.startswith(("dockerfile", "containerfile", "requirements", "constraints"))
        or name.endswith((".lock", "-lock.json", "-lock.yaml", "-lock.yml", ".lock.json"))
        or name.endswith((".sh", ".bash", ".zsh", ".ps1", ".cmd", ".bat", ".csproj", ".props"))
        or name.endswith((".gradle", ".gradle.kts", ".gitlab-ci.yml", ".gitlab-ci.yaml"))
        or re.search(r"(?:^|[-_.])(?:install|bootstrap)(?:[-_.]|$)", name) is not None
    )


def patch_lines(file: dict[str, Any]) -> tuple[list[str], list[str]] | None:
    added = as_count(file.get("additions"))
    deleted = as_count(file.get("deletions"))
    if added == deleted == 0 and file.get("status") == "renamed":
        return ([], [])
    patch = file.get("patch")
    if not isinstance(patch, str) or not patch.startswith("@@ "):
        return None
    lines = patch.split("\n")
    additions = [line[1:] for line in lines if line.startswith("+")]
    deletions = [line[1:] for line in lines if line.startswith("-")]
    if (len(additions), len(deletions)) != (added, deleted) or added + deleted == 0:
        return None
    return additions, deletions


def path_from(file: dict[str, Any], key: str) -> str:
    path = file.get(key)
    if not isinstance(path, str) or not path or len(path) > 4096:
        raise IntakeError("GitHub comparison contains an invalid path")
    return path


def compare(api: GitHub, pull: PullRequest, *, accept_bot_commits: bool = False) -> dict[str, Any]:
    if not 0 < pull.changed_files < MAX_COMPARE_FILES:
        raise IntakeError("GitHub cannot prove the complete nonempty comparison within its limit")
    per_page = MAX_BOT_COMMITS if accept_bot_commits else 1
    data = as_object(api.request(f"compare/{pull.base}...{pull.head}?per_page={per_page}"))
    files = data.get("files")
    if (
        as_object(data.get("base_commit")).get("sha") != pull.base
        or not isinstance(files, list)
        or len(files) != pull.changed_files
        or as_count(data.get("total_commits")) != pull.commits
    ):
        raise IntakeError("GitHub immutable comparison disagrees with the pull request")
    as_sha(as_object(data.get("merge_base_commit")).get("sha"))
    names = {path_from(as_object(file), "filename") for file in files}
    if len(names) != len(files):
        raise IntakeError("GitHub comparison has duplicated paths")
    return data


def ordinary_fork_change(files: list[Any]) -> bool:
    for raw in files:
        file = as_object(raw)
        status = file.get("status")
        if status not in {"added", "modified", "removed", "renamed", "copied"}:
            return False
        paths = [path_from(file, "filename")]
        if status in {"renamed", "copied"} or "previous_filename" in file:
            paths.append(path_from(file, "previous_filename"))
        if any(is_control_path(path) for path in paths):
            return False
        changes = patch_lines(file)
        if changes is None or any(SUPPLY_LINE_RE.search(line) for part in changes for line in part):
            return False
    return True


def only_action_pin_updates(file: dict[str, Any]) -> bool:
    patch = file.get("patch")
    if not isinstance(patch, str) or patch_lines(file) is None:
        return False
    next_line = 1
    for hunk in re.split(r"\n(?=@@ )", patch.removesuffix("\n")):
        header, *body = hunk.split("\n")
        ranges = HUNK_HEADER_RE.fullmatch(header)
        if not ranges:
            return False
        old_start, old_length, new_start, new_length = ranges.groups()
        if old_start != new_start or (old_length or "1") != (new_length or "1"):
            return False
        if int(old_start) < next_line:
            return False
        count = int(old_length or "1")
        next_line = int(old_start) + count
        # Keep context positions on both sides so a moved pin cannot pair across them.
        previous: list[tuple[str, str] | None] = []
        updated: list[tuple[str, str] | None] = []
        for line in body:
            prefix = line[:1]
            if prefix == " ":
                previous.append(None)
                updated.append(None)
            elif prefix in {"-", "+"}:
                pin = ACTION_PIN_RE.fullmatch(line[1:])
                if not pin:
                    return False
                (previous if prefix == "-" else updated).append((pin[1], pin[2]))
            else:
                return False
        if len(previous) != count or len(updated) != count:
            return False
        for old, new in zip(previous, updated, strict=True):
            if old is None and new is None:
                continue
            if old is None or new is None or old[0] != new[0] or old[1] == new[1]:
                return False
    return True


def genuine_dependabot(api: GitHub, pull: PullRequest) -> bool:
    ecology = pull.source.split("/", 2)
    if (
        pull.source_app not in {None, DEPENDABOT_APP_ID}
        or len(ecology) != 3
        or ecology[0] != "dependabot"
        or ecology[1] not in {"uv", "github_actions"}
        or not 0 < pull.commits <= MAX_BOT_COMMITS
    ):
        return False
    data = compare(api, pull, accept_bot_commits=True)
    commits = data.get("commits")
    if not isinstance(commits, list) or len(commits) != pull.commits:
        return False
    parent = as_sha(as_object(data.get("merge_base_commit")).get("sha"))
    for raw in commits:
        commit = as_object(raw)
        verification = as_object(as_object(commit.get("commit")).get("verification"))
        parents = commit.get("parents")
        if (
            identity(commit.get("author")) != DEPENDABOT
            or identity(commit.get("committer")) != GITHUB_WEB_FLOW
            or verification.get("verified") is not True
            or verification.get("reason") != "valid"
            or not verification.get("signature")
            or not isinstance(parents, list)
            or len(parents) != 1
            or as_object(parents[0]).get("sha") != parent
        ):
            return False
        parent = as_sha(commit.get("sha"))
    if parent != pull.head:
        return False
    for raw in data["files"]:
        file = as_object(raw)
        name = path_from(file, "filename")
        if file.get("status") != "modified" or "previous_filename" in file:
            return False
        if ecology[1] == "uv":
            if name not in {"pyproject.toml", "uv.lock"}:
                return False
        elif (
            not name.startswith((".github/workflows/", ".github/actions/"))
            or not name.endswith((".yml", ".yaml"))
            or not only_action_pin_updates(file)
        ):
            return False
    return True


def admission(api: GitHub, pull: PullRequest) -> tuple[bool, str]:
    if pull.draft:
        return False, "Mark the pull request ready for review and run full checks."
    if pull.source_repo != REPOSITORY_ID:
        if pull.target == "main":
            return False, "Fork pull requests target dev."
        if not ordinary_fork_change(compare(api, pull)["files"]):
            return (
                False,
                "A maintainer must submit governed changes or resolve incomplete diff evidence.",
            )
        return True, "Ordinary fork change eligible for maintainer review on dev."

    if pull.target == "dev" and pull.author == DEPENDABOT:
        if genuine_dependabot(api, pull):
            return True, "Verified Dependabot update eligible for maintainer review on dev."
        return False, "Dependabot source or revision evidence did not match the repository policy."
    if not is_maintainer(api, pull):
        return (
            False,
            "Repository-owned intake requires a current maintainer or verified Dependabot.",
        )
    if pull.target == "dev":
        return True, "Maintainer branch eligible for review on dev."
    if pull.source == "dev":
        return True, "Repository dev promotion eligible for review on main."
    if pull.release_title_matches:
        return True, "Repository release PR eligible for review on main."
    return False, "Main accepts the repository dev branch and the version-matched release route."


def branch_sha(api: GitHub, target: str) -> str:
    if target not in {"main", "dev"}:
        raise IntakeError("intake base must be main or dev")
    ref = f"refs/heads/{target}"
    live = as_object(api.request(f"git/ref/heads/{target}"))
    if live.get("ref") != ref:
        raise IntakeError("GitHub returned an unexpected base branch")
    return as_sha(as_object(live.get("object")).get("sha"))


def verify_policy(api: GitHub) -> str:
    policy = as_sha(os.environ.get("GITHUB_SHA"))
    if (
        os.environ.get("GITHUB_REPOSITORY") != REPOSITORY
        or os.environ.get("GITHUB_REF") != "refs/heads/main"
        or branch_sha(api, "main") != policy
    ):
        raise IntakeError("intake policy is stale or outside protected main; dispatch a fresh run")
    return policy


@dataclass(frozen=True)
class ExpectedPull:
    number: int
    target: str
    base: str
    head: str
    source: str | None = None
    source_repo: int | None = None

    def matches(self, pull: PullRequest) -> bool:
        return (
            (pull.number, pull.target, pull.base, pull.head)
            == (self.number, self.target, self.base, self.head)
            and (self.source is None or self.source == pull.source)
            and (self.source_repo is None or self.source_repo == pull.source_repo)
        )

    def verify_base(self, api: GitHub, policy: str) -> None:
        live = policy if self.target == "main" else branch_sha(api, self.target)
        if self.base != live:
            raise IntakeError("protected base moved; dispatch a fresh exact-revision run")


def ci_subject(data: Any) -> tuple[int, int, ExpectedPull]:
    run = as_object(data)
    if (
        run.get("workflow_id") != CI_WORKFLOW_ID
        or run.get("path") != CI_WORKFLOW_PATH
        or run.get("event") != "pull_request"
        or run.get("status") != "completed"
        or as_object(run.get("repository")).get("id") != REPOSITORY_ID
    ):
        raise IntakeError("completed run is outside the configured pull-request CI workflow")
    associations = run.get("pull_requests")
    if not isinstance(associations, list) or len(associations) != 1:
        raise IntakeError("CI has no unique PR association; dispatch a fresh exact-revision run")
    pull = as_object(associations[0])
    base = as_object(pull.get("base"))
    head = as_object(pull.get("head"))
    source = head.get("ref")
    target = base.get("ref")
    head_sha = as_sha(head.get("sha"))
    source_repo = as_count(as_object(head.get("repo")).get("id"), minimum=1)
    if (
        as_object(base.get("repo")).get("id") != REPOSITORY_ID
        or target not in {"dev", "main"}
        or not isinstance(source, str)
        or not 1 <= len(source) <= 255
        or run.get("head_sha") != head_sha
        or run.get("head_branch") != source
        or as_object(run.get("head_repository")).get("id") != source_repo
    ):
        raise IntakeError("CI run and PR metadata disagree; dispatch a fresh exact-revision run")
    expected = ExpectedPull(
        as_count(pull.get("number"), minimum=1),
        target,
        as_sha(base.get("sha")),
        head_sha,
        source,
        source_repo,
    )
    return as_count(run.get("id"), minimum=1), as_count(run.get("run_attempt"), minimum=1), expected


def requested_pull(api: GitHub) -> ExpectedPull:
    event_path = Path(os.environ["GITHUB_EVENT_PATH"])
    with event_path.open("rb") as payload:
        raw = payload.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise IntakeError("GitHub event exceeds the intake byte limit")
    event = as_object(json.loads(raw))
    if as_object(event.get("repository")).get("id") != REPOSITORY_ID:
        raise IntakeError("GitHub event is from a different repository")
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_run" and event.get("action") == "completed":
        subject = ci_subject(event.get("workflow_run"))
        run_id, _, expected = subject
        if ci_subject(api.request(f"actions/runs/{run_id}")) != subject:
            raise IntakeError(
                "CI attempt or PR association changed; dispatch a fresh exact-revision run"
            )
        return expected
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        inputs = as_object(event.get("inputs"))
        number = inputs.get("pull-request-number")
        target = inputs.get("target")
        if (
            not isinstance(number, str)
            or not re.fullmatch(r"[1-9][0-9]{0,9}", number)
            or target not in {"dev", "main"}
        ):
            raise IntakeError("manual refresh requires an exact PR and protected target")
        return ExpectedPull(
            int(number), target, as_sha(inputs.get("base")), as_sha(inputs.get("head"))
        )
    raise IntakeError("unsupported contributor intake event")


def publish(api: GitHub, pull: PullRequest, policy: str, approved: bool, message: str) -> None:
    name = f"Trusted admission / {pull.target}"
    external_id = f"{pull.number}:{pull.target}:{pull.base}:{pull.head}:{policy}"
    output = {"title": message, "summary": f"{pull.proof}\n\nProtected main policy {policy}"}
    query = urllib.parse.urlencode({"check_name": name, "filter": "latest", "per_page": 100})
    app_id = os.environ.get("INTAKE_APP_ID", "")
    if not re.fullmatch(r"[1-9][0-9]{0,11}", app_id):
        raise IntakeError("check publisher numeric app ID is missing or malformed")
    app_slug = os.environ.get("INTAKE_APP_SLUG", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}", app_slug):
        raise IntakeError("check publisher app slug is missing or malformed")
    app = as_object(api.request(f"/apps/{app_slug}"))
    if app.get("slug") != app_slug or as_count(app.get("id"), minimum=1) != int(app_id):
        raise IntakeError("check publisher app identity does not match INTAKE_APP_ID")
    checks = as_object(api.request(f"commits/{pull.head}/check-runs?{query}&app_id={app_id}"))
    runs = checks.get("check_runs")
    if not isinstance(runs, list) or checks.get("total_count") != len(runs) or len(runs) > 1:
        raise IntakeError("check publisher could not identify an unambiguous previous result")
    data = {
        "name": name,
        "status": "completed",
        "conclusion": "success" if approved else "failure",
        "completed_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "external_id": external_id,
        "output": output,
    }
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    if re.fullmatch(r"[1-9][0-9]{0,15}", run_id):
        data["details_url"] = f"https://github.com/{REPOSITORY}/actions/runs/{run_id}"
    if runs:
        run = as_object(runs[0])
        if (
            run.get("head_sha") != pull.head
            or run.get("name") != name
            or as_object(run.get("app")).get("id") != int(app_id)
        ):
            raise IntakeError("previous check did not match the revision or publisher")
        check_id = as_count(run.get("id"), minimum=1)
        result = api.request(f"check-runs/{check_id}", method="PATCH", body=data)
    else:
        result = api.request("check-runs", method="POST", body={**data, "head_sha": pull.head})
    published = as_object(result)
    if (
        published.get("name") != name
        or published.get("head_sha") != pull.head
        or published.get("external_id") != external_id
        or published.get("status") != "completed"
        or published.get("conclusion") != data["conclusion"]
        or as_object(published.get("app")).get("id") != int(app_id)
    ):
        raise IntakeError("published check did not match the intake decision")


def main() -> int:
    try:
        api = GitHub(os.environ.get("GH_TOKEN", ""))
        policy = verify_policy(api)
        expected = requested_pull(api)
        expected.verify_base(api, policy)
        endpoint = f"pulls/{expected.number}"
        pull = PullRequest.from_api(api.request(endpoint))
        if not expected.matches(pull):
            raise IntakeError("pull request changed after the event; dispatch a fresh run")
        try:
            approved, message = admission(api, pull)
        except IntakeError as error:
            approved, message = False, str(error)
        if PullRequest.from_api(api.request(endpoint)) != pull:
            raise IntakeError("pull request changed while being checked; dispatch a fresh run")
        policy = verify_policy(api)
        expected.verify_base(api, policy)
        check_token = os.environ.get("INTAKE_CHECK_TOKEN", "")
        if check_token or os.environ.get("INTAKE_APP_ID"):
            publish(GitHub(check_token), pull, policy, approved, message)
        print(f"{pull.proof}\nProtected main policy {policy}\n{message}")
        return 0 if approved else 1
    except (
        IntakeError,
        KeyError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        RecursionError,
    ) as error:
        message = (
            str(error)
            if isinstance(error, IntakeError)
            else "GitHub event is unavailable or malformed"
        )
        print(f"Contributor intake could not establish admission. {message}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
