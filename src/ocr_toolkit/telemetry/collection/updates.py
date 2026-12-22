"""Resolve bounded observation work across MR, pipeline, and discussion changes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from .attempts import ANCESTRY_UNAVAILABLE, TERMINAL_JOB_STATES
from .facts import instant, timestamp
from .merge_request import mr_identity
from .transport import CollectionError, GitLabClient, RequestError

MAX_RECORDS = 10_000
MR_PIPELINE_REF = re.compile(r"refs/merge-requests/([1-9][0-9]{0,18})/(?:head|merge)")


def _list_mrs(
    client: GitLabClient, project_id: int, *, start: str, end: str, updated: str | None = None
) -> dict[int, dict[str, Any]]:
    """Read period or incremental MR membership through the scoped project endpoint."""

    rows = client.pages(
        f"projects/{project_id}/merge_requests",
        query={
            "state": "all",
            "scope": "all",
            "created_before": end,
            "created_after": start,
            **({"updated_after": updated} if updated else {}),
        },
    )
    result: dict[int, dict[str, Any]] = {}
    for row in rows:
        iid = mr_identity(row, project_id)
        created_at = timestamp(row["created_at"])
        assert created_at is not None
        if start <= created_at < end:
            current = result.get(iid)
            if current is None or (timestamp(current["updated_at"]) or "") <= (
                timestamp(row["updated_at"]) or ""
            ):
                result[iid] = row
    return result


def _pipeline_updates(
    client: GitLabClient,
    project_id: int,
    watermark: str,
    known: dict[int, dict[str, Any]],
    *,
    since_observation: bool = False,
) -> set[int]:
    """Detect job-only changes and conservatively refresh unbound project pipelines."""

    rows = client.pages(
        f"projects/{project_id}/pipelines",
        query={"source": "merge_request_event", "updated_after": watermark},
    )
    latest: dict[int | None, str | None] = {}
    for row in rows:
        if row.get("source", "merge_request_event") != "merge_request_event":
            continue
        ref = row.get("ref")
        match = MR_PIPELINE_REF.fullmatch(ref) if isinstance(ref, str) else None
        updated = timestamp(row.get("updated_at"))
        bound_iid = int(match[1]) if match else None
        if bound_iid not in latest or updated is None:
            latest[bound_iid] = updated
        elif latest[bound_iid] is not None:
            latest[bound_iid] = max(latest[bound_iid] or "", updated)
    changed: set[int] = set()
    for iid, record in known.items():
        cutoff = timestamp(record.get("lifecycle_observed_at")) if since_observation else None
        # A branch ref without an MR IID may correspond to any MR in the project.
        for candidate in (None, iid):
            if candidate in latest:
                when = latest[candidate]
                if not cutoff or not when or when >= cutoff:
                    changed.add(iid)
                    break
    changed.update(
        iid
        for iid, record in known.items()
        if record["completeness"].get("pipelines") != "complete"
        or record["completeness"].get("versions") != "complete"
        or any(
            interval.get("change_kind") == ANCESTRY_UNAVAILABLE for interval in record["revisions"]
        )
        or any(run["status"] not in TERMINAL_JOB_STATES for run in record["runs"])
    )
    return changed


def changed_checkpoint_pipelines(
    client: GitLabClient,
    projects: list[dict[str, Any]],
    records: dict[tuple[int, int], dict[str, Any]],
    started: str,
) -> set[tuple[int, int]]:
    changed: set[tuple[int, int]] = set()
    for project in projects:
        pid = project["id"]
        known = {iid: record for (project_id, iid), record in records.items() if project_id == pid}
        if not known or project["access"] == "unavailable":
            continue
        try:
            updates = _pipeline_updates(client, pid, started, known, since_observation=True)
        except RequestError as exc:
            if exc.status not in {403, 404}:
                raise
            updates = set(known)
        changed.update((pid, iid) for iid in updates)
    return changed


@dataclass
class QuietRefresh:
    """Track only optional re-reads avoided in this update."""

    previous: datetime
    days: int
    kept: int = 0

    def eligible(self, record: dict[str, Any]) -> bool:
        updated = instant(record.get("updated_at"))
        terminal = instant(
            record.get("merged_at" if record.get("state") == "merged" else "closed_at")
        )
        return (
            record.get("state") in ("merged", "closed")
            and updated is not None
            and terminal is not None
            and self.previous - max(updated, terminal) > timedelta(days=self.days)
            and isinstance(record["process"].get("participants"), dict)
        )


def observation_work(
    client: GitLabClient,
    projects: list[dict[str, Any]],
    existing: dict[tuple[int, int], dict[str, Any]],
    *,
    first: str,
    last: str,
    previous_end: str,
    watermark: str | None,
    retry_projects: set[int],
    collect_timings: bool = False,
    quiet: QuietRefresh | None = None,
) -> list[tuple[dict[str, Any], int, bool]]:
    """Combine MR, pipeline and discussion refresh work under one fixed bound."""

    from .timings import needs_trace

    work: list[tuple[dict[str, Any], int, bool]] = []
    for project in projects:
        if project["access"] == "unavailable":
            continue
        project_id = project["id"]
        try:
            updated = None if project_id in retry_projects else watermark
            observed = _list_mrs(client, project_id, start=first, end=last, updated=updated)
            if updated and previous_end < last:
                observed.update(_list_mrs(client, project_id, start=previous_end, end=last))
        except RequestError as exc:
            if exc.status not in {403, 404} or watermark is None:
                raise
            project["access"] = "unavailable"
            continue
        known = {iid: record for (pid, iid), record in existing.items() if pid == project_id}
        changed = set(observed)
        if project_id in retry_projects:
            changed.update(known)
        elif watermark:
            try:
                changed |= _pipeline_updates(client, project_id, watermark, known)
            except RequestError as exc:
                if exc.status not in {403, 404}:
                    raise
                changed.update(known)
                project["access"] = "partial"
        refresh = set()
        for iid, record in known.items():
            if iid in changed:
                continue
            if (
                (collect_timings and needs_trace(record["runs"]))
                or "participants" not in record["process"]
                or any(
                    record["completeness"].get(source) != "complete"
                    for source in (
                        "discussions",
                        "graphql",
                        "approvals",
                        "reactions",
                        "findings",
                        "analyses",
                    )
                )
            ):
                refresh.add(iid)
                continue
            if not (
                record["reviews"]
                or record["discussions"]
                or record.get("findings")
                or record.get("analyses")
                or record["process"].get("assigned_review_threads")
            ):
                continue
            if quiet and watermark and project["access"] == "complete" and quiet.eligible(record):
                quiet.kept += 1
            else:
                refresh.add(iid)
        work.extend((project, iid, iid in changed) for iid in sorted(changed | refresh))
        if len(work) > MAX_RECORDS:
            raise CollectionError("The selected GitLab period exceeded the merge-request limit.")
    return work


def unavailable_sources(record: dict[str, Any]) -> dict[str, Any]:
    """Keep saved observations while exposing the loss of fresh source access."""

    return {
        **record,
        "process": {**record["process"], "latest_meaningful_activity_at": None},
        "completeness": dict.fromkeys(record["completeness"], "unavailable"),
    }
