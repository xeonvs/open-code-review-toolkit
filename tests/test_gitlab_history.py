"""Cross-job history must never turn unverified exclusions into completed work."""

from __future__ import annotations

import http.client
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from ocr_toolkit import cli, review_runner
from ocr_toolkit import gitlab_history as history
from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.local_incremental import PreviewFile
from ocr_toolkit.providers import gitlab_ci
from ocr_toolkit.review_range import ReviewRange

PARENT = "a" * 40
HEAD = "b" * 40
BASE = "c" * 40


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, str]:
    """Describe a detached MR job without using actual runner credentials."""
    env = dict(
        CI_API_V4_URL="https://gitlab.example.invalid/api/v4",
        CI_PROJECT_ID="7",
        CI_MERGE_REQUEST_SOURCE_PROJECT_ID="7",
        CI_MERGE_REQUEST_PROJECT_ID="7",
        CI_MERGE_REQUEST_IID="9",
        CI_JOB_ID="22",
        CI_PIPELINE_ID="12",
        CI_JOB_NAME="review",
        CI_PIPELINE_SOURCE="merge_request_event",
        CI_MERGE_REQUEST_EVENT_TYPE="detached",
        CI_COMMIT_SHA=HEAD,
        CI_MERGE_REQUEST_DIFF_BASE_SHA=BASE,
        GITLAB_API_TOKEN="synthetic-bot",
    )
    monkeypatch.chdir(tmp_path)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return env


def test_reuse_is_explicit_and_needs_a_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same CLI option is opt-in for both invocation types."""
    parser = cli.build_parser()
    args = ["review", "--result", "out", "--stderr", "errors"]
    assert not parser.parse_args(args).reuse
    assert parser.parse_args([*args, "--reuse"]).reuse
    monkeypatch.delenv("CI_MERGE_REQUEST_IID", raising=False)
    with pytest.raises(review_runner.ReviewRunnerError, match="requires"):
        review_runner.run_evidence_review(Path("out"), Path("errors"), [], reuse=True)


def test_only_active_parent_job(job: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse ambiguous pipelines, replaced jobs and erased or incomplete producers."""
    pipeline = dict(id=11, sha=PARENT, project_id=7, status="success", source="merge_request_event")
    producer = dict(
        id=21, name="review", status="success", commit=dict(id=PARENT), pipeline=pipeline
    )
    pages: dict[str, Any] = {
        f"repository/commits/{HEAD}": dict(id=HEAD, parent_ids=[PARENT]),
        "merge_requests/9/pipelines?per_page=100": [dict(id=11, sha=PARENT, status="success")],
        "pipelines/11": pipeline,
        "pipelines/11/jobs?per_page=100": [producer],
        "jobs/21/artifacts/.ocr-ci-history.json": {"payload": "sample"},
    }

    def read(url: str, token: str, **kwargs: Any) -> tuple[object, bool]:
        assert token == job["GITLAB_API_TOKEN"]
        return pages[url.split("/projects/7/")[1]], False

    monkeypatch.setattr(gitlab_ci, "_read_page", read)
    assert gitlab_ci.previous_inventory(HEAD, job) == (PARENT, 11, 21, {"payload": "sample"})
    for key, value in list(pages.items()):
        if isinstance(value, list):
            for replacement in ([], value * 2, [dict(value[0], status="running")]):
                pages[key] = replacement
                with pytest.raises(ValueError):
                    gitlab_ci.previous_inventory(HEAD, job)
            pages[key] = value
    for mismatch in (
        dict(id=12),
        dict(project_id=8),
        dict(sha=HEAD),
        dict(source="push"),
        dict(status="running"),
    ):
        pages["pipelines/11"] = {**pipeline, **mismatch}
        with pytest.raises(gitlab_ci.GitLabProviderError):
            gitlab_ci.previous_inventory(HEAD, job)
    pages["pipelines/11"] = pipeline
    producer["erased_at"] = "today"
    with pytest.raises(ValueError):
        gitlab_ci.previous_inventory(HEAD, job)


def test_history_is_job_bound_and_rechecked(
    job: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither an edited clean list nor a valid receipt for a replaced job suffices."""
    body = dict(
        job={**history._job(), "head": PARENT, "pipeline": 11, "job": 21},
        scope="scope",
        paths=history._paths({"a.py", "b.py"}),
        clean=history._paths({"a.py"}),
    )
    history.publish(body)
    raw = json.loads(history.ARTIFACT.read_bytes())
    assert "a.py" not in history.ARTIFACT.read_text()
    assert job["GITLAB_API_TOKEN"] not in history.ARTIFACT.read_text()
    monkeypatch.setattr(history, "previous_inventory", lambda *_: (PARENT, 11, 21, raw))
    prior = history._previous("scope")
    with pytest.raises(ValueError):
        history._previous("other")
    run = history.History(
        ReviewRange(BASE, HEAD),
        "scope",
        ForbiddenMatcher.compile(()),
        previous=prior,
        skipped={"a.py"},
    )
    result: dict[str, Any] = {
        "_ocr_toolkit": {
            "review_coverage": {"excluded": 1, "exclusion_reasons": {"user_exclude": 1}}
        }
    }
    run.seal(result)
    assert history.verify(result.copy())["skipped"] == body["clean"]
    with pytest.raises(ValueError):
        history.verify({**result, "comments": []})
    raw["body"]["clean"] = []
    assert not history.producer_available(history.verify(result.copy()))
    monkeypatch.setattr(
        history,
        "previous_inventory",
        lambda *_: (PARENT, 11, 23, json.loads(history.ARTIFACT.read_bytes())),
    )
    assert not history.producer_available(history.verify(result.copy()))
    monkeypatch.setenv("GITLAB_API_TOKEN", "rotated")
    with pytest.raises(ValueError):
        history.verify(result.copy())


def test_finding_and_dlp_exclusions(job: dict[str, str]) -> None:
    """Omit all files with findings and never export filtered results."""
    full = {p: PreviewFile("added", 1, 0, True, "") for p in ("a.py", "b.py")}
    run = history.History(
        ReviewRange(BASE, HEAD), "scope", ForbiddenMatcher.compile(()), full=full, clean=set(full)
    )
    metadata = {
        "review_coverage": {"excluded": 0},
        "publication": {"state": "publication-filtered"},
    }
    result: dict[str, Any] = {"_ocr_toolkit": metadata, "comments": [{"path": "b.py"}]}
    run.seal(result)
    assert history.KEY not in result
    metadata["publication"]["state"] = "passed"
    run.seal(result)
    assert history.verify(result)["body"]["clean"] == history._paths({"a.py"})


def test_interrupted_inventory_is_unavailable(
    job: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Map interrupted transfer to the same fallback as a denied artifact."""
    opener = MagicMock()
    response = opener.open.return_value.__enter__.return_value
    response.headers.get_content_type.return_value = "application/json"
    response.read.side_effect = http.client.IncompleteRead(b"partial")
    monkeypatch.setattr(gitlab_ci.urllib.request, "build_opener", lambda *_: opener)
    with pytest.raises(gitlab_ci.GitLabProviderError) as failure:
        gitlab_ci.previous_inventory(HEAD, job)
    assert isinstance(failure.value.__cause__, http.client.IncompleteRead)
