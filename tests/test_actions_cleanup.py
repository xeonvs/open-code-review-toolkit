"""Policy tests for bounded GitHub Actions storage cleanup."""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import urllib.error
from datetime import UTC, datetime
from types import ModuleType

import pytest
import yaml

from tests.support import PROJECT_ROOT, patched_attr

SCRIPT = PROJECT_ROOT / "scripts" / "actions_cleanup.py"
WORKFLOW = PROJECT_ROOT / ".github" / "workflows" / "actions-storage.yml"


def load_script() -> ModuleType:
    """Load the standalone cleanup script as a test module."""

    spec = importlib.util.spec_from_file_location("actions_cleanup_test_module", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def cache(
    cache_id: int,
    key: str,
    *,
    ref: str = "refs/heads/main",
    accessed: str = "2026-08-01T00:00:00Z",
    size: int = 10,
) -> dict[str, object]:
    """Build a synthetic Actions cache record."""

    return {
        "id": cache_id,
        "key": key,
        "ref": ref,
        "last_accessed_at": accessed,
        "size_in_bytes": size,
    }


def test_cache_plan_keeps_only_current_main_uv_platforms_and_gitleaks() -> None:
    module = load_script()
    caches = [
        cache(1, "setup-uv-linux-current", accessed="2026-08-03T00:00:00Z"),
        cache(2, "setup-uv-linux-old", accessed="2026-08-01T00:00:00Z"),
        cache(3, "setup-uv-darwin-current", accessed="2026-08-02T00:00:00Z"),
        cache(4, "setup-uv-linux-pr", ref="refs/pull/42/merge"),
        cache(5, "codeql-overlay-base-database-python"),
        cache(6, "gitleaks-cache-current", accessed="2026-08-03T00:00:00Z"),
        cache(7, "gitleaks-cache-old", accessed="2026-07-31T00:00:00Z"),
        cache(8, "unowned-cache"),
    ]

    plan = module.plan_cache_cleanup(caches)

    assert {candidate.object_id for candidate in plan} == {2, 4, 5, 7}
    assert sum(candidate.size_bytes for candidate in plan) == 40


def test_artifact_plan_uses_two_day_handoff_window() -> None:
    module = load_script()
    now = datetime(2026, 8, 3, tzinfo=UTC)
    artifacts = [
        {
            "id": 10,
            "name": "old",
            "created_at": "2026-07-20T00:00:00Z",
            "expired": False,
            "size_in_bytes": 100,
        },
        {
            "id": 11,
            "name": "fresh",
            "created_at": "2026-08-02T00:00:00Z",
            "expired": False,
            "size_in_bytes": 200,
        },
        {
            "id": 12,
            "name": "expired",
            "created_at": "2026-08-02T00:00:00Z",
            "expired": True,
            "size_in_bytes": 300,
        },
        {
            "id": 13,
            "name": "at cutoff",
            "created_at": "2026-08-01T00:00:00Z",
            "expired": False,
            "size_in_bytes": 400,
        },
    ]

    plan = module.plan_artifact_cleanup(artifacts, now)

    assert [candidate.object_id for candidate in plan] == [10, 12, 13]


def test_log_plan_uses_two_days_for_every_run_and_bounds_retries() -> None:
    module = load_script()
    now = datetime(2026, 8, 3, tzinfo=UTC)
    runs = [
        {
            "id": 20,
            "name": "CI",
            "status": "completed",
            "updated_at": "2026-07-10T00:00:00Z",
        },
        {
            "id": 21,
            "name": "Release",
            "status": "completed",
            "updated_at": "2026-07-10T00:00:00Z",
        },
        {
            "id": 22,
            "name": "Release",
            "status": "completed",
            "updated_at": "2026-06-01T00:00:00Z",
        },
        {
            "id": 23,
            "name": "CI",
            "status": "in_progress",
            "updated_at": "2026-06-01T00:00:00Z",
        },
        {
            "id": 24,
            "name": "TestPyPI preview",
            "status": "completed",
            "updated_at": "2026-07-27T00:00:00Z",
        },
        {
            "id": 25,
            "name": "TestPyPI development build",
            "status": "completed",
            "updated_at": "2026-07-20T00:00:00Z",
        },
        {
            "id": 26,
            "name": "Release",
            "status": "completed",
            "updated_at": "2026-08-01T00:00:00Z",
        },
        {
            "id": 27,
            "name": "TestPyPI preview",
            "status": "completed",
            "updated_at": "2026-08-01T00:00:00Z",
        },
        {
            "id": 28,
            "name": "CI",
            "status": "completed",
            "updated_at": "2026-08-01T00:00:01Z",
        },
    ]

    plan = module.plan_log_cleanup(runs, now, include_all_old=True)
    scheduled_plan = module.plan_log_cleanup(runs, now)

    assert [candidate.object_id for candidate in plan] == [20, 21, 22, 24, 25, 26, 27]
    assert [candidate.object_id for candidate in scheduled_plan] == [26, 27]
    assert all(candidate.kind == "log" and candidate.size_bytes == 0 for candidate in plan)
    assert module.cleanup_url("synthetic/repository", plan[0]).endswith("/actions/runs/20/logs")


def test_recent_run_listing_shards_more_than_ten_aggregate_pages_by_utc_day() -> None:
    module = load_script()
    calls: list[str] = []

    def listed(_repository: str, endpoint: str, field: str, _token: str) -> list[dict[str, object]]:
        assert field == "workflow_runs"
        shard = len(calls)
        calls.append(endpoint)
        return [{"id": shard * 100 + index + 1} for index in range(100)]

    with patched_attr(module, "_list_paginated", listed):
        runs = module._list_recent_completed_runs(
            "synthetic/repository",
            "synthetic-token",
            start=datetime(2026, 8, 1, tzinfo=UTC),
            end=datetime(2026, 8, 11, tzinfo=UTC),
        )

    assert len(runs) == 1_100
    assert calls[0].endswith("created=2026-08-01")
    assert calls[-1].endswith("created=2026-08-11")


def test_each_run_day_retains_the_ten_page_fail_closed_bound() -> None:
    module = load_script()

    with patched_attr(
        module,
        "_api_json",
        lambda _url, _token: {"workflow_runs": [{"id": index} for index in range(100)]},
    ):
        with pytest.raises(module.CleanupError, match="exceeded 10 pages"):
            module._list_paginated(
                "synthetic/repository",
                "actions/runs?status=completed&created=2026-08-23",
                "workflow_runs",
                "synthetic-token",
            )


def test_recent_run_listing_rejects_overlap_and_oversized_windows() -> None:
    module = load_script()

    with patched_attr(module, "_list_paginated", lambda *_args: [{"id": 1}]):
        with pytest.raises(module.CleanupError, match="shards overlap"):
            module._list_recent_completed_runs(
                "synthetic/repository",
                "synthetic-token",
                start=datetime(2026, 8, 1, tzinfo=UTC),
                end=datetime(2026, 8, 2, tzinfo=UTC),
            )

    with pytest.raises(module.CleanupError, match="window is invalid or oversized"):
        module._list_recent_completed_runs(
            "synthetic/repository",
            "synthetic-token",
            start=datetime(2026, 1, 1, tzinfo=UTC),
            end=datetime(2026, 8, 23, tzinfo=UTC),
        )


@pytest.mark.parametrize("logs_only", [True, False])
@pytest.mark.parametrize("catch_up", [True, False])
def test_collect_plan_protects_recent_reruns_and_preserves_history(logs_only, catch_up):
    module = load_script()
    now = datetime(2026, 8, 23, tzinfo=UTC)
    run = {"name": "CI", "status": "completed", "created_at": "2026-07-20T00:00:00Z"}
    calls = []

    def listed(_repository, endpoint, field, _token):
        calls.append(endpoint)
        if field == "workflow_runs":
            if not endpoint.endswith("created=2026-07-20"):
                return []
            return [
                dict(run, id=40, updated_at="2026-08-21T00:00:01Z"),
                dict(run, id=41, updated_at="2026-08-21T00:00:00Z"),
                dict(run, id=42, updated_at="2026-08-18T00:00:00Z"),
                dict(run, id=43, updated_at="2026-08-18T00:00:01Z"),
            ]
        assert not logs_only
        if field == "actions_caches":
            return [cache(3, "codeql-overlay-base-database-python")]
        assert field == "artifacts"
        return [
            dict(id=4, name="wheel", size_in_bytes=8, expired=False, created_at=run["created_at"])
        ]

    with patched_attr(module, "_list_paginated", listed):
        plan = module.collect_plan(
            "synthetic/repository",
            "synthetic-token",
            now,
            logs_only=logs_only,
            include_all_old_logs=catch_up,
        )
    assert calls[0].endswith("created=2026-06-24")
    assert calls[58].endswith("created=2026-08-21")
    expected = [("log", i) for i in ([41, 42, 43] if catch_up else [41, 43])]
    if not logs_only:
        expected += [("cache", 3), ("artifact", 4)]
    assert [(candidate.kind, candidate.object_id) for candidate in plan] == expected


def test_run_deletion_is_unsupported_and_unknown_log_age_fails_closed():
    module = load_script()
    with pytest.raises(module.CleanupError, match="unsupported cleanup kind"):
        module.cleanup_url("synthetic/repository", module.CleanupCandidate("run", 42, "CI", 0, ""))
    with pytest.raises(module.CleanupError, match="updated_at"):
        module.plan_log_cleanup(
            [{"status": "completed", "created_at": "2026-07-20T00:00:00Z"}],
            datetime(2026, 8, 23, tzinfo=UTC),
            include_all_old=True,
        )


@pytest.mark.parametrize("execute", [True, False])
def test_catch_up_cli_can_only_delete_log_archives(monkeypatch, execute):
    module = load_script()
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-token")
    requests = []
    runs = [dict(id=44, name="CI", status="completed", updated_at="2020-01-01T00:00:00Z")]
    monkeypatch.setattr(module, "_list_recent_completed_runs", lambda *args, **kwargs: runs)

    def respond(request, timeout):
        requests.append((request.get_method(), request.full_url))
        response = io.BytesIO(
            json.dumps(runs[0]).encode() if request.get_method() == "GET" else b""
        )
        response.headers = {}
        response.status = 200 if request.get_method() == "GET" else 204
        return response

    monkeypatch.setattr(module.API_OPENER, "open", respond)
    monkeypatch.setattr(
        module, "_list_paginated", lambda *args: pytest.fail("unexpected inventory")
    )
    args = ["--repository", "synthetic/repository", "--logs-only", "--include-all-old-logs"]
    assert module.main(args + (["--execute"] if execute else [])) == 0
    expected = "https://api.github.com/repos/synthetic/repository/actions/runs/44/logs"
    assert requests == (
        [("GET", expected.removesuffix("/logs")), ("DELETE", expected)] if execute else []
    )


@pytest.mark.parametrize(
    ("change", "exit_code"),
    [
        ({"status": "in_progress"}, 0),
        ({"updated_at": "2099-01-01T00:00:00Z"}, 0),
        ({"id": 45}, 1),
        ({"updated_at": None}, 1),
    ],
)
def test_log_deletion_rechecks_latest_attempt(monkeypatch, change, exit_code):
    module = load_script()
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-token")
    run = dict(id=44, name="CI", status="completed", updated_at="2020-01-01T00:00:00Z")
    monkeypatch.setattr(module, "_list_recent_completed_runs", lambda *args, **kwargs: [run])
    checked = []

    def read(url, _token):
        checked.append(url)
        return {**run, **change}

    monkeypatch.setattr(module, "_api_json", read)
    monkeypatch.setattr(module, "_delete", lambda *_args: pytest.fail("stale deletion"))
    args = ["--repository", "synthetic/repository", "--logs-only", "--include-all-old-logs"]
    assert module.main([*args, "--execute"]) == exit_code
    assert checked == ["https://api.github.com/repos/synthetic/repository/actions/runs/44"]


@pytest.mark.parametrize("status", [404, 403, 500])
def test_log_recheck_skips_only_a_vanished_run(monkeypatch, status):
    module = load_script()
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic-token")
    runs = [
        dict(id=i, name="CI", status="completed", updated_at="2020-01-01T00:00:00Z")
        for i in (44, 45)
    ]
    monkeypatch.setattr(module, "_list_recent_completed_runs", lambda *args, **kwargs: runs)
    deleted = []
    monkeypatch.setattr(module, "_delete", lambda url, _token: deleted.append(url) or True)
    read = module._api_json

    class AbsentRun:
        def open(self, request, *, timeout):
            raise urllib.error.HTTPError(request.full_url, status, "unavailable", {}, None)

    monkeypatch.setattr(module, "API_OPENER", AbsentRun())
    with pytest.raises(module.CleanupError):
        read("https://api.github.com/repos/synthetic/repository/actions/runs", "synthetic-token")
    monkeypatch.setattr(
        module, "_api_json", lambda url, token: read(url, token) if url.endswith("/44") else runs[1]
    )
    args = ["--repository", "synthetic/repository", "--logs-only", "--include-all-old-logs"]
    assert module.main([*args, "--execute"]) == (0 if status == 404 else 1)
    assert deleted == (
        ["https://api.github.com/repos/synthetic/repository/actions/runs/45/logs"]
        if status == 404
        else []
    )


def test_log_recovery_does_not_repeat_a_full_batch_or_skip_a_throttled_run(monkeypatch, capsys):
    module = load_script()
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic")
    monkeypatch.setattr(module, "LOG_BATCH_SIZE", 2)
    runs = {
        i: dict(id=i, name="CI", status="completed", updated_at="2020-01-01T00:00:00Z")
        for i in (45, 42, 43, 46)
    }
    monkeypatch.setattr(module, "_list_recent_completed_runs", lambda *a, **kw: list(runs.values()))
    monkeypatch.setattr(module, "_api_json", lambda url, token: runs[int(url.split("/")[-1])])
    visited = []

    def delete(url, token):
        visited.append(int(url.split("/")[-2]))
        if len(visited) == 4:
            raise module.CleanupError("throttled")
        return False

    monkeypatch.setattr(module, "_delete", delete)
    args = [
        "--repository",
        "synthetic/repository",
        "--logs-only",
        "--include-all-old-logs",
        "--execute",
    ]
    assert module.main(args[:-1]) == 0
    preview = capsys.readouterr().out
    assert "original cursor" in preview and "after_run_id=" not in preview and not visited
    assert module.main(args) == 1
    assert "after_run_id=43" in capsys.readouterr().out
    assert module.main([*args, "--after-run-id", "43"]) == 1
    assert "after_run_id=45" in capsys.readouterr().err
    assert module.main([*args, "--after-run-id", "45"]) == 0
    assert visited == [42, 43, 45, 46, 46]


def test_daily_pass_includes_the_tail_even_if_earlier_archives_are_gone(monkeypatch, capsys):
    module = load_script()
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic")
    monkeypatch.setattr(module, "LOG_BATCH_SIZE", 2)
    date = (module.datetime.now(module.UTC) - module.timedelta(days=3)).isoformat()
    runs = {i: dict(id=i, name="CI", status="completed", updated_at=date) for i in range(1, 5)}
    args = ["--repository", "synthetic/repository", "--logs-only", "--execute"]

    def failed(*args):
        raise module.CleanupError("listing limit")

    monkeypatch.setattr(module, "_list_paginated", failed)
    assert module.main(args) == 1
    error = capsys.readouterr().err
    assert "Run inventory for" in error and "after_run_id=" not in error
    monkeypatch.setattr(module, "_list_recent_completed_runs", lambda *a, **kw: list(runs.values()))
    monkeypatch.setattr(module, "_api_json", lambda url, token: runs[int(url.split("/")[-1])])
    visited = []
    monkeypatch.setattr(
        module, "_delete", lambda url, token: visited.append(int(url.split("/")[-2])) or False
    )
    assert module.main(args) == 0
    assert module.main(args) == 0
    assert visited == [1, 2, 3, 4] * 2


def test_delete_is_idempotent_when_log_archive_is_already_absent() -> None:
    module = load_script()

    class MissingOpener:
        def open(self, request: object, *, timeout: int) -> object:
            raise urllib.error.HTTPError(
                "https://api.github.com/synthetic",
                404,
                "not found",
                {},
                None,
            )

    with patched_attr(module, "API_OPENER", MissingOpener()):
        assert not module._delete(
            "https://api.github.com/repos/synthetic/repository/actions/runs/20/logs",
            "synthetic-token",
        )


def test_cleanup_rejects_control_characters_before_logging_or_deletion() -> None:
    module = load_script()

    with pytest.raises(module.CleanupError, match="control-free"):
        module.plan_cache_cleanup([cache(1, "setup-uv-main\x1b[2J")])


def test_workflow_scopes_actions_write_to_the_cleanup_job() -> None:
    """Keep destructive Actions permission out of the workflow-wide default."""

    workflow = WORKFLOW.read_text(encoding="utf-8")
    top_level, jobs = workflow.split("jobs:\n", 1)
    cleanup_header = jobs.split("    steps:\n", 1)[0]

    assert "permissions:\n  contents: read" in top_level
    assert "actions: write" not in top_level
    assert "permissions:\n      actions: write" in cleanup_header
    assert "contents: read" in cleanup_header


@pytest.mark.parametrize(
    ("catch_up", "daily", "execute", "expected"),
    [
        (False, False, False, []),
        (False, False, True, ["--execute"]),
        (False, True, True, ["--logs-only", "--execute"]),
        (True, False, False, ["--logs-only", "--include-all-old-logs"]),
        (True, False, True, ["--logs-only", "--include-all-old-logs", "--execute"]),
    ],
)
def test_workflow_routes_daily_weekly_and_catch_up(catch_up, daily, execute, expected):
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    events = workflow["on"]
    assert events["push"] == {
        "branches": ["main"],
        "paths": [".github/workflows/actions-storage.yml"],
    }
    assert {item["cron"] for item in events["schedule"]} == {"23 6 * * 1-6", "23 6 * * 0"}
    assert events["workflow_dispatch"]["inputs"]["execute"]["default"] == "false"
    job = workflow["jobs"]["cleanup"]
    assert job["if"] == "github.ref == 'refs/heads/main'"
    step = job["steps"][-1]
    assert events["workflow_dispatch"]["inputs"]["catch_up"]["default"] == "false"
    assert step["env"]["DAILY_LOGS"] == "${{ github.event_name == 'schedule' }}"
    assert step["env"]["CATCH_UP"] == "${{ github.event_name == 'push' || inputs.catch_up }}"
    assert (
        step["env"]["EXECUTE_CLEANUP"]
        == "${{ github.event_name == 'schedule' || github.event_name == 'push' || inputs.execute }}"
    )
    result = subprocess.run(
        ["bash", "-eu", "-c", 'python() { printf "%s\\n" "$@"; }\n' + step["run"]],
        env={
            "CATCH_UP": str(catch_up).lower(),
            "DAILY_LOGS": str(daily).lower(),
            "EXECUTE_CLEANUP": str(execute).lower(),
        },
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.stdout.splitlines() == ["scripts/actions_cleanup.py", *expected]


@pytest.mark.parametrize("catch_up", ["true", "false"])
def test_workflow_resume_never_falls_through_to_cache_cleanup(catch_up):
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    step = workflow["jobs"]["cleanup"]["steps"][-1]
    result = subprocess.run(
        ["bash", "-eu", "-c", 'python() { printf "%s\\n" "$@"; }\n' + step["run"]],
        env={
            "CATCH_UP": catch_up,
            "DAILY_LOGS": "false",
            "EXECUTE_CLEANUP": "true",
            "AFTER_RUN_ID": "42",
        },
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if catch_up == "false":
        assert result.returncode == 2 and not result.stdout
    else:
        assert result.returncode == 0
        assert result.stdout.splitlines()[1:] == [
            "--logs-only",
            "--include-all-old-logs",
            "--after-run-id",
            "42",
            "--execute",
        ]


def test_every_workflow_artifact_sets_two_day_expiry():
    for path in WORKFLOW.parent.glob("*.yml"):
        for job in yaml.safe_load(path.read_text())["jobs"].values():
            for step in job.get("steps", []):
                if step.get("uses", "").startswith("actions/upload-artifact@"):
                    assert step["with"]["retention-days"] == 2, path.name


def test_weekly_cleanup_survives_log_inventory_failure(monkeypatch):
    workflow = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
    cleanup, storage = workflow["jobs"]["cleanup"], workflow["jobs"]["weekly"]
    logs, weekly = cleanup["steps"][-1], storage["steps"][-1]
    assert logs["id"] == "cleanup"
    assert "needs" not in storage and "concurrency" not in workflow
    assert storage["concurrency"]["group"] != cleanup["concurrency"]["group"]
    assert storage["concurrency"]["group"] in cleanup["concurrency"]["group"]
    assert (
        "github.event_name == 'workflow_dispatch' && !inputs.catch_up"
        in cleanup["concurrency"]["group"]
    )
    assert storage["timeout-minutes"] == "10"
    assert "github.ref == 'refs/heads/main'" in storage["if"]
    assert "github.event.schedule == '23 6 * * 0'" in storage["if"]
    assert weekly["run"] == "python scripts/actions_cleanup.py --skip-logs --execute"
    module = load_script()
    monkeypatch.setenv("GITHUB_REPOSITORY", "synthetic/repository")
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic")
    deleted = []

    def listing(_repo, _endpoint, field, _token):
        if field == "workflow_runs":
            raise module.CleanupError("log inventory failed")
        if field == "actions_caches":
            return [cache(3, "codeql-overlay-base-database-python")]
        assert field == "artifacts"
        return []

    monkeypatch.setattr(module, "_list_paginated", listing)
    monkeypatch.setattr(module, "_delete", lambda url, token: deleted.append(url) or True)
    assert module.main(["--execute", "--logs-only"]) == 1
    assert not deleted
    assert module.main(weekly["run"].split()[2:]) == 0
    assert len(deleted) == 1 and deleted[0].endswith("/caches/3")
