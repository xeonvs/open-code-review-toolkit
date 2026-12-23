"""Prove incremental collection keeps previous evidence on access loss and failure."""

from unittest.mock import Mock

import pytest

from ocr_toolkit.telemetry.collection import updates
from ocr_toolkit.telemetry.collection.transport import CollectionError, GitLabClient, RequestError

START = "2026-01-01T00:00:00.000000Z"
OBSERVED = "2026-01-05T00:00:00.000000Z"
END = "2026-01-08T00:00:00.000000Z"


def _saved(**changes):
    return {
        "lifecycle_observed_at": OBSERVED,
        "reviews": [],
        "discussions": [],
        "process": {"participants": {}},
        "revisions": [],
        "runs": [],
        "completeness": dict.fromkeys(
            (
                "pipelines",
                "versions",
                "discussions",
                "graphql",
                "approvals",
                "reactions",
                "findings",
                "analyses",
            ),
            "complete",
        ),
        **changes,
    }


@pytest.mark.parametrize("status", [403, 404, 500, None])
def test_checkpoint_access_loss_refreshes_only_visible_projects(status):
    client = Mock(spec=GitLabClient)
    client.pages.side_effect = RequestError(status)
    projects = [
        {"id": pid, "access": access}
        for pid, access in [(1, "unavailable"), (2, "complete"), (3, "complete")]
    ]
    saved = {(1, 1): _saved(), (2, 1): _saved(), (2, 2): _saved()}
    if status in {403, 404}:
        assert updates.changed_checkpoint_pipelines(client, projects, saved, START) == {
            (2, 1),
            (2, 2),
        }
    else:
        with pytest.raises(RequestError):
            updates.changed_checkpoint_pipelines(client, projects, saved, START)
    client.pages.assert_called_once_with(
        "projects/2/pipelines", query={"source": "merge_request_event", "updated_after": START}
    )


def test_checkpoint_retries_uncertain_and_newer_attempts_only():
    client = Mock(spec=GitLabClient)
    projects = [{"id": 1, "access": "complete"}]
    saved = {
        (1, 1): _saved(),
        (1, 2): _saved(),
        (1, 3): _saved(runs=[{"status": "running"}]),
        (1, 4): _saved(revisions=[{"change_kind": updates.ANCESTRY_UNAVAILABLE}]),
        (1, 5): _saved(),
    }
    client.pages.return_value = [
        {"ref": "refs/merge-requests/1/head", "updated_at": START},
        {"ref": "refs/merge-requests/1/merge", "updated_at": OBSERVED},
        {"ref": "refs/merge-requests/2/head", "updated_at": START},
        {"ref": "refs/merge-requests/5/head", "updated_at": None},
        {"ref": "refs/merge-requests/5/head", "updated_at": START},
        {"source": "push", "updated_at": END},
    ]
    assert updates.changed_checkpoint_pipelines(client, projects, saved, START) == set(saved) - {
        (1, 2)
    }
    client.pages.return_value = [{"ref": "feature", "updated_at": END}]
    assert updates.changed_checkpoint_pipelines(client, projects, saved, START) == set(saved)


def _work(client, project, saved, *, retry=False, watermark=OBSERVED):
    return updates.observation_work(
        client,
        [project],
        saved,
        first=START,
        last=END,
        previous_end=END,
        watermark=watermark,
        retry_projects={1} if retry else set(),
    )


@pytest.mark.parametrize("stage", ["mrs", "pipelines"])
@pytest.mark.parametrize("status", [403, 404, 503])
def test_incremental_access_loss_does_not_mask_transient_failures(stage, status):
    client = Mock(spec=GitLabClient)
    project = {"id": 1, "access": "complete"}
    saved = {(1, 6): _saved()}
    client.pages.side_effect = (
        [RequestError(status)] if stage == "mrs" else [[], RequestError(status)]
    )
    if status == 503:
        with pytest.raises(RequestError):
            _work(client, project, saved)
        assert project["access"] == "complete"
    elif stage == "mrs":
        assert _work(client, project, saved) == []
        assert project["access"] == "unavailable"
        assert _work(client, project, saved) == []
        client.pages.assert_called_once()
    else:
        assert _work(client, project, saved) == [(project, 6, True)]
        assert project["access"] == "partial"


def test_recheck_disappeared_notes_without_losing_saved_feedback(monkeypatch):
    client = Mock(spec=GitLabClient)
    client.pages.return_value = []
    project = {"id": 1, "access": "complete"}
    saved = {
        (1, 1): _saved(analyses=[{"note_id": 18}]),
        (1, 2): _saved(findings=[{"note_id": 19}]),
        (1, 3): _saved(),
    }
    assert _work(client, project, saved) == [(project, 1, False), (project, 2, False)]
    unavailable = updates.unavailable_sources(saved[1, 1])
    assert unavailable["analyses"] == [{"note_id": 18}]
    assert set(unavailable["completeness"].values()) == {"unavailable"}
    assert saved[1, 1]["completeness"]["analyses"] == "complete"
    assert _work(client, project, saved, retry=True) == [(project, i, True) for i in (1, 2, 3)]
    assert "updated_after" not in client.pages.call_args.kwargs["query"]
    monkeypatch.setattr(updates, "MAX_RECORDS", 2)
    with pytest.raises(CollectionError, match="limit"):
        _work(client, project, saved, retry=True)


@pytest.mark.parametrize(
    "reason",
    [
        "merged",
        "closed",
        "open",
        "boundary",
        "pipeline",
        "unbound",
        "incomplete",
        "participants",
        "ancestry",
        "running",
        "retry",
        "default",
        "timings",
        "recent-merge",
        "unknown",
    ],
)
def test_quiet_refresh_only_skips_verified_inactive_mrs(reason):
    from datetime import UTC, datetime

    client = Mock(spec=GitLabClient)
    project = {"id": 1, "access": "complete"}
    record = _saved(state="merged", merged_at=START, updated_at=START, reviews=[{}])
    quiet = updates.QuietRefresh(datetime(2026, 1, 31, tzinfo=UTC), 14)
    pipelines = []
    if reason == "closed":
        record.update(state="closed", closed_at=START)
    if reason == "open":
        record["state"] = "opened"
    if reason == "boundary":
        record["updated_at"] = "2026-01-17T00:00:00Z"
    if reason == "recent-merge":
        record["merged_at"] = "2026-01-30T00:00:00Z"
    if reason == "unknown":
        record["updated_at"] = None
    if reason in ("pipeline", "unbound"):
        pipelines = [{"ref": "refs/merge-requests/1/head" if reason == "pipeline" else "ambiguous"}]
    if reason == "incomplete":
        record["completeness"]["findings"] = "partial"
    if reason == "participants":
        record["process"] = {}
    if reason == "ancestry":
        record["revisions"] = [{"change_kind": updates.ANCESTRY_UNAVAILABLE}]
    if reason == "running":
        record["runs"] = [{"status": "running"}]
    if reason == "timings":
        record["runs"] = [
            {"status": "success", "id": 9, "started_at": START, "finished_at": OBSERVED}
        ]
    client.pages.side_effect = [[], pipelines]
    work = updates.observation_work(
        client,
        [project],
        {(1, 1): record},
        first=START,
        last=END,
        previous_end=END,
        watermark=OBSERVED,
        retry_projects={1} if reason == "retry" else set(),
        collect_timings=reason == "timings",
        quiet=None if reason == "default" else quiet,
    )
    assert (not work) == (reason in ("merged", "closed"))
    assert quiet.kept == int(not work)
