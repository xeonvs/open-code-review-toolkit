"""Acquire stable bounded same-revision GitLab CI outcomes without logs."""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from dataclasses import field as data_field
from typing import Any

from ocr_toolkit.common.posting_timing import count_gitlab_attempt
from ocr_toolkit.common.provider_http import (
    DEFAULT_FORGE_API_USER_AGENT,
    FORGE_API_USER_AGENT_VARIABLE,
    resolve_forge_api_user_agent,
)
from ocr_toolkit.context.ci_outcomes import CIOutcome, CIOutcomeSnapshot
from ocr_toolkit.context.contracts import CIOutcomePolicy
from ocr_toolkit.providers.gitlab import (
    GitLabProviderError,
    _api_root,
    _close_http_error,
    _numeric_identifier,
    _read_bounded_response,
)
from ocr_toolkit.providers.gitlab_context import SHA_RE, timestamp

MAX_PAGE_BYTES = 512 * 1024
MAX_PIPELINES = 20
MAX_JOBS_PER_PIPELINE = 100
_HISTORY_PAGE_SIZE = 100
_LINK_TARGET = re.compile(r"[ \t]*<[^<>\x00-\x20\x7f]*>[ \t]*")
_LINK_TOKEN = r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+"
_LINK_PARAMETER = re.compile(
    rf';[ \t]*({_LINK_TOKEN})(?:[ \t]*=[ \t]*(?:"((?:[^"\\\r\n]|\\[^\r\n])*)"|({_LINK_TOKEN})))?[ \t]*'
)
_INVALID_PAGINATION = "GitLab CI outcome pagination is invalid"


class InvalidHistoryArtifact(GitLabProviderError):
    """GitLab returned a bounded history artifact that is not valid UTF-8 JSON."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevent provider credentials from crossing redirects."""

    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise GitLabProviderError("GitLab CI response contains a duplicate JSON key")
        result[key] = value
    return result


def _has_next_link(fields: list[str]) -> bool:
    """Read Link relation parameters without interpreting or following targets."""

    next_links = 0
    for field in fields:
        index = 0
        while index < len(field):
            if field[index] in ", \t":
                index += 1
                continue
            target = _LINK_TARGET.match(field, index)
            if target is None:
                raise GitLabProviderError(_INVALID_PAGINATION)
            index = target.end()
            relations = None
            while index < len(field) and field[index] == ";":
                parameter = _LINK_PARAMETER.match(field, index)
                if parameter is None:
                    raise GitLabProviderError(_INVALID_PAGINATION)
                index = parameter.end()
                name, quoted, token = parameter.groups()
                if name.lower() == "rel":
                    value = re.sub(r"\\(.)", r"\1", quoted) if quoted is not None else token
                    if relations is not None or not value or not value.strip():
                        raise GitLabProviderError(_INVALID_PAGINATION)
                    relations = value.lower().split()
            if not relations:
                raise GitLabProviderError(_INVALID_PAGINATION)
            next_links += relations.count("next")
            if next_links > 1:
                raise GitLabProviderError(_INVALID_PAGINATION)
            if index == len(field):
                break
            if field[index] != ",":
                raise GitLabProviderError(_INVALID_PAGINATION)
            index += 1
    return bool(next_links)


@dataclass(frozen=True, slots=True)
class _PagePagination:
    """Keep the continuation signals needed to verify the rest of the snapshot."""

    more: bool
    total_pages: int | None
    explicit_end: bool


@dataclass
class PageSequence:
    """Remember advertised totals even when later responses omit headers."""

    page: int = 0
    total: int | None = None

    def advance(self, current: _PagePagination, payload: object) -> bool:
        self.page += 1
        if current.total_pages is not None:
            if self.total not in (None, current.total_pages):
                raise GitLabProviderError(_INVALID_PAGINATION)
            self.total = current.total_pages
        if self.total is None:
            return current.more
        if self.page > self.total and (self.page != 1 or payload):
            raise GitLabProviderError(_INVALID_PAGINATION)
        more = self.page < self.total
        if (more and current.explicit_end) or (not more and current.more):
            raise GitLabProviderError(_INVALID_PAGINATION)
        return more


def _pagination(headers: http.client.HTTPMessage, url: str) -> _PagePagination:
    """Treat continuation signals as incomplete and reject ambiguous fields."""

    def number(name: str) -> int | None:
        fields = headers.get_all(name, [])
        if not fields:
            return None
        if len(fields) != 1:
            raise GitLabProviderError(_INVALID_PAGINATION)
        value = fields[0].strip(" \t")
        if name == "X-Next-Page" and not value:
            return 0
        if not value.isascii() or not value.isdecimal() or len(value) > 4:
            raise GitLabProviderError(_INVALID_PAGINATION)
        if int(value) == 0 and name != "X-Total-Pages":
            raise GitLabProviderError(_INVALID_PAGINATION)
        return int(value)

    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    requested = int(query.get("page", ["1"])[0])
    current, total, following = number("X-Page"), number("X-Total-Pages"), number("X-Next-Page")
    if current is not None and current != requested:
        raise GitLabProviderError(_INVALID_PAGINATION)
    link_next = _has_next_link(headers.get_all("Link", []))
    if following and following != requested + 1:
        raise GitLabProviderError(_INVALID_PAGINATION)
    if total is not None and following and following > total:
        raise GitLabProviderError(_INVALID_PAGINATION)
    more = link_next or bool(following) or (total is not None and total > requested)
    if more and (following == 0 or (total is not None and total <= requested)):
        raise GitLabProviderError(_INVALID_PAGINATION)
    return _PagePagination(more, total, following == 0)


def _read_page(
    url: str,
    token: str,
    *,
    deadline: float,
    user_agent: str = DEFAULT_FORGE_API_USER_AGENT,
    artifact: bool = False,
    sequence: PageSequence | None = None,
) -> tuple[object, bool]:
    """Read one bounded JSON page and report whether another page exists."""

    try:
        user_agent = resolve_forge_api_user_agent({FORGE_API_USER_AGENT_VARIABLE: user_agent})
    except ValueError as exc:
        raise GitLabProviderError(str(exc)) from exc
    if not token or "\r" in token or "\n" in token or len(token) > 16_384:
        raise GitLabProviderError("GITLAB_API_TOKEN is missing or malformed")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise GitLabProviderError("GitLab CI outcome acquisition timed out")
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "PRIVATE-TOKEN": token,
            "User-Agent": user_agent,
        },
        method="GET",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler)
    try:
        count_gitlab_attempt()
        with opener.open(request, timeout=remaining) as response:
            if response.status != 200:
                raise GitLabProviderError("GitLab CI outcome request failed")
            if not artifact and response.headers.get_content_type() != "application/json":
                raise GitLabProviderError("GitLab CI outcome content type is invalid")
            raw = _read_bounded_response(
                response, deadline=deadline, limit=MAX_PAGE_BYTES, label="GitLab CI outcome page"
            )
            pagination = _pagination(response.headers, url)
            if artifact and pagination.more:
                raise GitLabProviderError("ambiguous history download")
    except urllib.error.HTTPError as exc:
        _close_http_error(exc)
        raise GitLabProviderError("GitLab CI outcomes are unavailable") from exc
    except (http.client.HTTPException, OSError) as exc:
        raise GitLabProviderError("GitLab CI outcome request failed") from exc
    try:
        payload = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_pairs)
        return payload, sequence.advance(pagination, payload) if sequence else pagination.more
    except (ValueError, RecursionError) as exc:
        if artifact:
            raise InvalidHistoryArtifact(
                "GitLab history artifact is not valid bounded JSON"
            ) from None
        if isinstance(exc, GitLabProviderError):
            raise
        raise GitLabProviderError("GitLab CI outcomes are not valid bounded JSON") from exc


def _positive_id(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise GitLabProviderError("GitLab CI outcome identity is invalid")
    return value


def _bounded_name(value: object) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 128
        or len(value.encode("utf-8")) > 512
        or any(character == "\x7f" or ord(character) < 32 for character in value)
    ):
        raise GitLabProviderError("GitLab CI check name is invalid")
    return value


def _raw_snapshot(
    environment: Mapping[str, str],
    *,
    project_id: str,
    source_sha: str,
    policy: CIOutcomePolicy,
    now: int,
    deadline: float,
) -> tuple[CIOutcomeSnapshot, str]:
    """Normalize one bounded provider read without retaining raw identities."""

    token = environment.get("GITLAB_API_TOKEN", "").strip()
    try:
        user_agent = resolve_forge_api_user_agent(environment)
    except ValueError as exc:
        raise GitLabProviderError(str(exc)) from exc
    api_root = _api_root(environment)
    project = urllib.parse.quote(project_id, safe="")
    query = urllib.parse.urlencode(
        {
            "sha": source_sha,
            "order_by": "updated_at",
            "sort": "desc",
            "per_page": str(MAX_PIPELINES),
            "page": "1",
        }
    )
    pipelines, pipeline_more = _read_page(
        f"{api_root}/projects/{project}/pipelines?{query}",
        token,
        deadline=deadline,
        user_agent=user_agent,
    )
    if not isinstance(pipelines, list) or len(pipelines) > MAX_PIPELINES:
        raise GitLabProviderError("GitLab CI pipeline list is invalid")
    requested = {check.name: check.path_prefixes for check in policy.checks}
    candidates: dict[str, list[tuple[int, int, int, str, bool]]] = {name: [] for name in requested}
    invalid_names: set[str] = set()
    structural: list[object] = []
    current_pipeline = int(_numeric_identifier(environment, "CI_PIPELINE_ID"))
    omitted = int(pipeline_more)
    invalid = 0
    for pipeline in pipelines:
        if not isinstance(pipeline, Mapping):
            raise GitLabProviderError("GitLab CI pipeline is invalid")
        pipeline_id = _positive_id(pipeline.get("id"))
        pipeline_sha = pipeline.get("sha")
        if not isinstance(pipeline_sha, str) or SHA_RE.fullmatch(pipeline_sha) is None:
            raise GitLabProviderError("GitLab CI pipeline revision is invalid")
        if pipeline_sha != source_sha:
            raise GitLabProviderError("GitLab CI pipeline revision does not match reviewed head")
        jobs, jobs_more = _read_page(
            f"{api_root}/projects/{project}/pipelines/{pipeline_id}/jobs"
            f"?include_retried=true&per_page={MAX_JOBS_PER_PIPELINE}&page=1",
            token,
            deadline=deadline,
            user_agent=user_agent,
        )
        if not isinstance(jobs, list) or len(jobs) > MAX_JOBS_PER_PIPELINE:
            raise GitLabProviderError("GitLab CI job list is invalid")
        omitted += int(jobs_more)
        for job in jobs:
            if not isinstance(job, Mapping):
                raise GitLabProviderError("GitLab CI job is invalid")
            raw_name = job.get("name")
            if not isinstance(raw_name, str) or raw_name not in requested:
                continue
            name = _bounded_name(raw_name)
            nested = job.get("pipeline")
            if (
                not isinstance(nested, Mapping)
                or _positive_id(nested.get("id")) != pipeline_id
                or nested.get("sha") != source_sha
            ):
                invalid_names.add(name)
                continue
            job_id = _positive_id(job.get("id"))
            status = job.get("status")
            allow_failure = job.get("allow_failure")
            completed_at = timestamp(job.get("finished_at"))
            if (
                not isinstance(status, str)
                or not status
                or len(status) > 64
                or not status.isascii()
                or not isinstance(allow_failure, bool)
                or completed_at is None
                or completed_at < 0
                or completed_at > now + 300
            ):
                invalid_names.add(name)
                continue
            candidates[name].append((completed_at, job_id, pipeline_id, status, allow_failure))
            structural.append([pipeline_id, job_id, name, status, allow_failure, completed_at])
    records: list[CIOutcome] = []
    for name, path_prefixes in requested.items():
        selected = sorted(candidates[name], reverse=True)
        if name in invalid_names or not selected:
            invalid += 1
            continue
        newest = selected[0]
        if len(selected) > 1 and selected[1][:2] == newest[:2]:
            invalid += 1
            continue
        completed_at, _job_id, pipeline_id, raw_status, allow_failure = newest
        if now - completed_at > policy.max_age_seconds:
            invalid += 1
            continue
        status = {
            "success": "passed",
            "failed": "failed",
            "canceled": "canceled",
            "skipped": "skipped",
        }.get(raw_status, "unknown")
        normalized = {
            "check": name,
            "status": status,
            "requirement": "advisory" if allow_failure else "required",
            "path_prefixes": list(path_prefixes),
            "origin": (
                "current_pipeline" if pipeline_id == current_pipeline else "same_revision_pipeline"
            ),
            "completed_at": completed_at,
        }
        digest = hashlib.sha256(
            json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        records.append(
            CIOutcome(
                check=name,
                status=status,
                requirement="advisory" if allow_failure else "required",
                path_prefixes=tuple(path_prefixes),
                origin=(
                    "current_pipeline"
                    if pipeline_id == current_pipeline
                    else "same_revision_pipeline"
                ),
                completed_at=completed_at,
                version=str(completed_at),
                digest=digest,
            )
        )
    omitted += len(requested) - len(records) - invalid
    state = "complete" if not omitted and not invalid else "partial"
    snapshot_digest = hashlib.sha256(
        json.dumps(
            {
                "pipelines": sorted(structural),
                "records": sorted(record.digest for record in records),
                "state": state,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    return (
        CIOutcomeSnapshot(
            state=state,
            records=tuple(sorted(records, key=lambda record: record.check)),
            omitted=omitted,
            invalid=invalid,
        ),
        snapshot_digest,
    )


def acquire_gitlab_ci_outcomes(
    environment: Mapping[str, str],
    *,
    project_id: str,
    source_sha: str,
    policy: CIOutcomePolicy,
    now: int,
    deadline: float | None = None,
) -> CIOutcomeSnapshot:
    """Return one twice-read exact-revision snapshot or a mutated state."""

    if (
        project_id != _numeric_identifier(environment, "CI_PROJECT_ID")
        or SHA_RE.fullmatch(source_sha) is None
    ):
        raise GitLabProviderError("GitLab CI outcome identity is invalid")
    acquisition_deadline = time.monotonic() + 30.0 if deadline is None else deadline
    _first, first_digest = _raw_snapshot(
        environment,
        project_id=project_id,
        source_sha=source_sha,
        policy=policy,
        now=now,
        deadline=acquisition_deadline,
    )
    second, second_digest = _raw_snapshot(
        environment,
        project_id=project_id,
        source_sha=source_sha,
        policy=policy,
        now=now,
        deadline=acquisition_deadline,
    )
    if first_digest != second_digest:
        return CIOutcomeSnapshot(state="mutated", records=(), omitted=0, invalid=1)
    return second


class NoParentJob(GitLabProviderError):
    """A complete listing contains no job for the sole parent of this push."""


@dataclass
class HistoryPages:
    """Short-lived data for a single MR walk under one credential."""

    pipelines: dict[str, list[dict[str, Any]]] | None = None
    parents: dict[str, object] = data_field(default_factory=dict)


def previous_inventory(
    head: str,
    environment: Mapping[str, str],
    *,
    deadline: float | None = None,
    listings: HistoryPages | None = None,
    relay_job_id: int | None = None,
    relay_pipeline: int | None = None,
    prefer_current: bool = False,
    origin: int | None = None,
) -> tuple[str, int, int, object]:
    """Choose the latest successful earlier pipeline or verify a pinned origin."""
    project = _numeric_identifier(environment, "CI_PROJECT_ID")
    mr = _numeric_identifier(environment, "CI_MERGE_REQUEST_IID")
    root = f"{_api_root(environment)}/projects/{project}"
    limit = time.monotonic() + 15
    limit = min(limit, deadline) if deadline is not None else limit
    token = environment["GITLAB_API_TOKEN"]
    agent = resolve_forge_api_user_agent(environment)

    def fetch(path: str, *, artifact: bool = False) -> Any:
        value, more = _read_page(
            root + path, token, deadline=limit, user_agent=agent, artifact=artifact
        )
        if more:
            raise GitLabProviderError("ambiguous history page")
        return value

    def listing(path: str) -> Iterator[dict[str, Any]]:
        # Construct offsets locally. Never send the token to a Link target.
        seen: set[int] = set()
        page = 1
        sequence = PageSequence()
        promised = False
        while True:
            suffix = f"&page={page}" if page > 1 else ""
            rows, more = _read_page(
                f"{root}{path}?per_page={_HISTORY_PAGE_SIZE}{suffix}",
                token,
                deadline=limit,
                user_agent=agent,
                artifact=False,
                sequence=sequence,
            )
            if (
                not isinstance(rows, list)
                or len(rows) > _HISTORY_PAGE_SIZE
                or (not rows and (more or promised))
            ):
                raise GitLabProviderError("ambiguous history page")
            for row in rows:
                if not isinstance(row, dict) or (key := _positive_id(row.get("id"))) in seen:
                    raise GitLabProviderError("ambiguous history row")
                seen.add(key)
                yield row
            if not more and (len(rows) < _HISTORY_PAGE_SIZE or sequence.total is not None):
                return
            promised = more
            page += 1

    cache = listings if listings is not None else HistoryPages()
    if origin is not None:
        parents = [head]
    elif cache.pipelines is None:
        commit = fetch(f"/repository/commits/{head}")
        if not isinstance(commit, dict) or commit.get("id") != head:
            raise GitLabProviderError("missing history parent")
        parents = commit.get("parent_ids")
    else:
        # Only partial inventories require older edges. Fetch a window by
        # immutable revision range and follow exact IDs, never response order.
        if head not in cache.parents:
            base = environment["CI_MERGE_REQUEST_DIFF_BASE_SHA"]
            if not SHA_RE.fullmatch(base) or not SHA_RE.fullmatch(head):
                raise GitLabProviderError("invalid history range")
            rows, _ = _read_page(
                f"{root}/repository/commits?ref_name={base}..{head}"
                f"&first_parent=true&per_page={_HISTORY_PAGE_SIZE}",
                token,
                deadline=limit,
                user_agent=agent,
                artifact=False,
            )
            if not isinstance(rows, list) or len(rows) > _HISTORY_PAGE_SIZE:
                raise GitLabProviderError("invalid history range")
            cache.parents.clear()
            for row in rows:
                if (
                    not isinstance(row, dict)
                    or not isinstance(sha := row.get("id"), str)
                    or (not SHA_RE.fullmatch(sha) or sha in cache.parents)
                ):
                    raise GitLabProviderError("invalid history commit")
                cache.parents[sha] = row.get("parent_ids")
        parents = cache.parents.get(head)
    if cache.pipelines is None:
        index: dict[str, list[dict[str, Any]]] = {}
        for row in listing(f"/merge_requests/{mr}/pipelines"):
            if not isinstance(sha := row.get("sha"), str) or not SHA_RE.fullmatch(sha):
                raise GitLabProviderError("invalid history pipelines")
            index.setdefault(sha, []).append(row)
        cache.pipelines = index
    ceiling = int(_numeric_identifier(environment, "CI_PIPELINE_ID"))
    if prefer_current and any(
        row["id"] < ceiling and row.get("status") == "success"
        for row in cache.pipelines.get(head, [])
    ):
        parent = head
    else:
        if not isinstance(parents, list) or len(parents) != 1:
            raise GitLabProviderError("missing history parent")
        (parent,) = parents
        if not isinstance(parent, str) or not SHA_RE.fullmatch(parent):
            raise GitLabProviderError("invalid history parent")
    matches = cache.pipelines.get(parent, [])
    pinned = origin if origin is not None else relay_pipeline
    if pinned is not None:
        matches = [row for row in matches if row["id"] == pinned]
    elif len(matches) > 1:
        # Never search backwards past an unavailable latest successful publication.
        candidates = [
            row for row in matches if row["id"] < ceiling and row.get("status") == "success"
        ]
        if candidates:
            matches = [max(candidates, key=lambda row: row["id"])]
    if not matches:
        raise NoParentJob("no pipeline for the direct parent")
    (pipeline,) = matches
    pid = _positive_id(pipeline["id"])
    if (
        pipeline.get("status") != "success"
        or ("source" in pipeline and pipeline["source"] != "merge_request_event")
        or ("project_id" in pipeline and pipeline["project_id"] != int(project))
        or pid >= int(_numeric_identifier(environment, "CI_PIPELINE_ID"))
    ):
        raise GitLabProviderError("ineligible history pipeline")
    if "source" not in pipeline or "project_id" not in pipeline:
        detail = fetch(f"/pipelines/{pid}")
        if (
            not isinstance(detail, dict)
            or _positive_id(detail.get("id")) != pid
            or detail.get("sha") != parent
            or detail.get("status") != "success"
            or detail.get("source") != "merge_request_event"
            or detail.get("project_id") != int(project)
        ):
            raise GitLabProviderError("unverified history pipeline")
    if relay_job_id is not None:
        # The caller binds the historical job to this exact commit and pipeline.
        return parent, pid, _positive_id(relay_job_id), None
    matches = []
    for row in listing(f"/pipelines/{pid}/jobs"):
        if not isinstance(row.get("name"), str) or not row["name"]:
            raise GitLabProviderError("invalid history jobs")
        if row["name"] == environment["CI_JOB_NAME"]:
            matches.append(row)
    if not matches:
        raise NoParentJob("no matching job for the direct parent")
    (job,) = matches
    jid = _positive_id(job["id"])
    if (
        job.get("status") != "success"
        or job.get("erased_at") is not None
        or job["commit"]["id"] != parent
        or job["pipeline"]["id"] != pid
    ):
        raise GitLabProviderError("ineligible history job")
    return parent, pid, jid, fetch(f"/jobs/{jid}/artifacts/.ocr-ci-history.json", artifact=True)
