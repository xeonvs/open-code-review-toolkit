"""Exercise collection and offline rendering through the installed telemetry CLI."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

HOST = "synthetic-gitlab.invalid"
PROJECT = 872937
IID = 43862
PROJECT_PATH = "telemetry-fixture/isolated-project"
PROJECT_URL = f"https://{HOST}/{PROJECT_PATH}"
MR_URL = f"{PROJECT_URL}/-/merge_requests/{IID}"
SHA = "fc" * 20
CREATED = "2020-11-03T09:00:00Z"
PUBLISHED = "2020-11-03T10:00:00Z"
MERGED = "2020-11-04T10:00:00Z"
PRIVATE_TEXT = "synthetic-fixture-private-conversation"
PROJECT_MODEL = "openai/synthetic-model"
RUN_MODEL = "openai/synthetic-run-model"
MASKED_MODEL = "private-fixture-model-canary"
AUTHOR = {"id": 9773, "username": "synthetic-mr-author"}
BOT = {"id": 3692, "username": "mr.bot"}
FIXTURE_RUNTIME = {
    "toolkit": "0.19.2",
    "ocr": "1.15.1",
    "instructions_bytes": 2048,
    "context_bytes": 0,
    "tool_reply_bytes": 512,
}


class ReportLinks(HTMLParser):
    """Extract navigable links independently of prose and serialized JSON."""

    def __init__(self) -> None:
        super().__init__()
        self.destinations: list[str] = []
        self.rows: list[tuple[str, ...]] = []
        self.current_row: list[str] | None = None
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.current_row = []
        if tag == "title":
            self.in_title = True
        if tag == "a" and (href := dict(attrs).get("href")):
            self.destinations.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "tr" and self.current_row is not None:
            self.rows.append(tuple(self.current_row))
            self.current_row = None
        if tag == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.current_row is not None and data.strip():
            self.current_row.append(data.strip())
        if self.in_title:
            self.title += data


def publisher_note(model: str | None = None) -> str:
    """Use the same summary and control markers as the installed GitLab publisher."""

    from ocr_toolkit.posting.formatting import summarize_result
    from ocr_toolkit.posting.payloads import build_marked_note_body
    from ocr_toolkit.posting.workflow import summary_with_run_marker
    from ocr_toolkit.reporting.metadata import format_token_usage_summary
    from ocr_toolkit.result_contract import parse_result_outcome

    item = {"item_id": "reviewed-module"}
    result = {
        "status": "complete",
        "manifest": {
            "operation": "review",
            "schema_version": "ocr.run-manifest/v1",
            "terminal_state": "complete",
            "coverage": {
                "selected": [item],
                "completed": [item],
                "reused": [],
                "failed": [],
                "waived": [],
            },
        },
        "token_usage": {"input_tokens": 134, "output_tokens": 17, "total_tokens": 151},
    }
    usage = format_token_usage_summary(result)
    assert "151 total" in usage
    summary = summarize_result(
        0,
        0,
        0,
        0,
        token_usage_summary=usage,
        review_model=model,
        review_runtime=FIXTURE_RUNTIME,
        reviewed_sha=SHA,
        outcome_status="complete",
        coverage_summary=parse_result_outcome(result).coverage_summary,
        emoji=False,
    )
    return build_marked_note_body(summary_with_run_marker(summary, "a" * 32), write_id="b" * 32)


def partial_note() -> str:
    """Render a partial review with private and public DLP decisions from the real producer."""

    from ocr_toolkit.context.dlp import ForbiddenValue
    from ocr_toolkit.posting.formatting import (
        format_publication_dlp_details,
        publication_dlp_signal,
        summarize_result,
    )
    from ocr_toolkit.posting.payloads import build_marked_note_body
    from ocr_toolkit.result_contract import parse_result_outcome
    from ocr_toolkit.review_runner import _publication_projection

    safe = {"path": "src/module.py", "line": 2, "content": "Check the boundary before indexing."}
    first, second = {"item_id": "reviewed"}, {"item_id": "unfinished"}
    payload = {
        "status": "partial",
        "warnings": [],
        "private_context": PRIVATE_TEXT,
        "comments": [safe, {**safe, "content": PRIVATE_TEXT}],
        "manifest": {
            "schema_version": "ocr.run-manifest/v1",
            "operation": "review",
            "terminal_state": "partial",
            "coverage": {
                "selected": [first, second],
                "completed": [first],
                "reused": [],
                "failed": [{**second, "classification": "timeout"}],
                "waived": [],
            },
        },
    }
    projected, receipt, filtered = _publication_projection(
        payload,
        forbidden=(ForbiddenValue(PRIVATE_TEXT, "forge_discussions"),),
        allowed_tools=frozenset(),
    )
    assert filtered and projected["comments"] == [safe]
    summary = summarize_result(
        1,
        0,
        1,
        0,
        fallback_reasons={"missing_published_note": 1},
        comments=[safe],
        suppressed_count=2,
        carried_forward_count=1,
        coverage_outcome=parse_result_outcome(payload),
        outcome_status="partial",
        coverage_summary=parse_result_outcome(payload).coverage_summary,
        publication_dlp_details=format_publication_dlp_details(
            publication_dlp_signal(receipt, carried_forward_comments=1)
        ),
        emoji=False,
    )
    assert "Selected review coverage: 1 of 2 items covered." in summary.split("<details>")[0]
    assert PRIVATE_TEXT not in summary
    return build_marked_note_body(summary)


def fixture_responses(updated: bool) -> dict[str, Any]:
    from ocr_toolkit.posting.formatting import summarize_result
    from ocr_toolkit.posting.payloads import build_marked_note_body

    failed = summarize_result(0, 0, 0, 0, outcome_status="failed")
    assert "Selected review coverage is unknown." in failed.split("<details>")[0]
    failed_note = build_marked_note_body(
        failed.replace("- Matching previous findings retained: 0\n", "")
    )
    canonical = publisher_note()
    publications = (canonical, partial_note(), failed_note, None)
    project_api = f"projects/{PROJECT}"
    mrs: list[dict[str, Any]] = []
    pipelines: list[dict[str, Any]] = []
    responses: dict[str, Any] = {
        "user": {"id": 12895, "username": "operator", "web_url": f"https://{HOST}/operator"},
        "users": [BOT],
        f"users/{BOT['id']}/events": [
            {"id": i + 1, "created_at": "2020-11-01T09:00:00Z", "action_name": "approved"}
            for i in range(2 if updated else 1)
        ],
        project_api: {"id": PROJECT, "path_with_namespace": PROJECT_PATH, "archived": False},
        f"{project_api}/merge_requests": mrs,
        f"{project_api}/ci/lint": {"valid": True, "jobs": [{"name": "open_code_review"}]},
        f"{project_api}/pipelines": pipelines,
    }
    for index, body in enumerate(publications):
        iid, pipeline_id, note_id = IID + index, 1981 + index, 17533 + index
        merged = updated and index == 0
        mr = {
            "iid": iid,
            "project_id": PROJECT,
            "sha": SHA,
            "source_branch": "synthetic-review",
            "created_at": CREATED,
            "updated_at": MERGED if merged else PUBLISHED,
            "merged_at": MERGED if merged else None,
            "closed_at": None,
            "state": "merged" if merged else "opened",
            "draft": False,
            "changes_count": "1",
            "author": AUTHOR,
            "reviewers": [],
        }
        mrs.append(mr)
        mr_api = f"{project_api}/merge_requests/{iid}"
        pipeline = {
            "id": pipeline_id,
            "sha": SHA,
            "ref": f"refs/merge-requests/{iid}/head",
            "source": "merge_request_event",
            "created_at": CREATED,
            "updated_at": PUBLISHED,
        }
        pipelines.append(pipeline)
        threads = []
        if body is not None:
            note = {
                "id": note_id,
                "author": BOT,
                "created_at": PUBLISHED,
                "updated_at": PUBLISHED,
                "body": body,
                "system": False,
                "resolvable": False,
            }
            threads.append({"id": f"bot-{iid}", "notes": [note]})
            responses[f"{mr_api}/notes/{note_id}/award_emoji"] = (
                [{"id": 871, "user": AUTHOR, "name": "thumbsup"}] if index == 0 else []
            )
        if index == 0 or body is None:
            human_copy = {
                "id": 25742 + index,
                "author": AUTHOR,
                "created_at": PUBLISHED,
                "updated_at": PUBLISHED,
                "body": canonical + "\n" + PRIVATE_TEXT,
                "system": False,
                "resolvable": False,
            }
            threads.append({"id": f"human-{iid}", "notes": [human_copy]})
        job = {
            "id": 77633 + index,
            "name": "open_code_review",
            "status": "success" if body else "failed",
            "pipeline": pipeline,
            "created_at": CREATED,
            "started_at": CREATED,
            "finished_at": PUBLISHED,
            "allow_failure": False,
        }
        if body is None:
            job["failure_reason"] = "script_failure"
        responses.update(
            {
                mr_api: mr,
                f"{mr_api}/discussions": threads,
                f"{mr_api}/versions": [
                    {"id": 82744 + index, "head_commit_sha": SHA, "created_at": CREATED}
                ],
                f"{mr_api}/pipelines": [pipeline],
                f"{mr_api}/approvals": {"approved_by": []},
                f"{project_api}/pipelines/{pipeline_id}/jobs": [job],
                f"{project_api}/pipelines/{pipeline_id}/bridges": [],
            }
        )
    return responses


def fake_glab(args: list[str]) -> None:
    if "graphql" in args:
        assert args[:4] == ["api", "--method", "POST", "graphql"]
        fields = dict(value.split("=", 1) for value in args[5::2])
        assert (
            set(fields) == {"query", "fullPath", "iid"}
            and "mutation" not in fields["query"].lower()
        )
        assert fields["fullPath"] == PROJECT_PATH and IID <= int(fields["iid"]) < IID + 4
        print(
            json.dumps(
                {
                    "data": {
                        "project": {
                            "fullPath": PROJECT_PATH,
                            "mergeRequest": {
                                "iid": fields["iid"],
                                "diffStatsSummary": {
                                    "additions": 2,
                                    "deletions": 1,
                                    "fileCount": 1,
                                },
                                "commitCount": 1,
                                "commitsWithoutMergeCommits": {
                                    "pageInfo": {"hasNextPage": False},
                                    "nodes": [{"author": AUTHOR, "committedDate": CREATED}],
                                },
                            },
                        }
                    }
                }
            )
        )
        return
    assert args[:3] == ["api", "--method", "GET"], args
    url = urlsplit(args[-1])
    endpoint = url.path
    assert args[3:-1] in ([], ["--paginate"]), args
    if url.path.endswith("/ci/lint"):
        assert not args[3:-1] and parse_qs(url.query) == {"include_jobs": ["true"]}
    if url.path.endswith("/events"):
        query = parse_qs(url.query)
        assert (
            "--paginate" in args
            and query["after"] == ["2020-10-31"]
            and query["before"] == ["2020-11-21"]
        )
    if endpoint == f"projects/{PROJECT}/variables/OCR_LLM_MODEL":
        assert args[3:-1] == [] and parse_qs(url.query) == {"filter[environment_scope]": ["*"]}
        with Path("project-variable-reads").open("a") as requests:
            requests.write("OCR_LLM_MODEL\n")
    responses = json.loads(Path("gitlab-responses.json").read_text(encoding="utf-8"))
    if endpoint not in responses:
        Path("unexpected-request.txt").write_text(endpoint, encoding="utf-8")
        raise AssertionError(endpoint)
    if endpoint.endswith("/trace"):
        with Path("trace-reads").open("a") as requests:
            requests.write(endpoint + "\n")
        print(responses[endpoint])
        return
    print(json.dumps(responses[endpoint]))
    if (
        endpoint == f"projects/{PROJECT}/pipelines/1981/jobs"
        and "--paginate" in args
        and parse_qs(url.query).get("include_retried") == ["true"]
    ):
        prior = dict(
            responses[endpoint][0],
            id=77300,
            status="failed",
            failure_reason="script_failure",
            finished_at=CREATED,
        )
        print(json.dumps([prior]))


def guard_offline_cli(environment: dict[str, str]) -> tuple[Path, Path]:
    hook = Path.cwd() / "offline-site"
    hook.mkdir()
    (hook / "sitecustomize.py").write_text(
        """import sys
from pathlib import Path
root = Path(__file__).parent
unrelated = {
    "mcp", "ocr_toolkit.configure", "ocr_toolkit.dlp_audit.scanner",
    "ocr_toolkit.federation", "ocr_toolkit.local_cli", "ocr_toolkit.mcp_config",
    "ocr_toolkit.posting.workflow", "ocr_toolkit.preflight", "ocr_toolkit.review_runner",
    "ocr_toolkit.telemetry.prices",
}
class OfflineImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname in unrelated:
            (root / "denied").write_text(fullname)
            raise RuntimeError("unrelated CLI dependency: " + fullname)
        return None
sys.meta_path.insert(0, OfflineImports())
def guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
                 "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg"}:
        (root / "denied").write_text(event)
        raise RuntimeError("telemetry offline network guard")
sys.addaudithook(guard)
(root / "active").touch()
""",
        encoding="utf-8",
    )
    environment["PYTHONPATH"] = str(hook)
    active, denied = hook / "active", hook / "denied"
    probe = subprocess.run(
        [sys.executable, "-c", "import socket; socket.socket().connect(('127.0.0.1', 9))"],
        env=environment,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert probe.returncode != 0 and "telemetry offline network guard" in probe.stderr
    assert active.is_file() and denied.read_text() == "socket.connect"
    denied.unlink()
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "import importlib; importlib.import_module('ocr_toolkit.telemetry.prices')",
        ],
        env=environment,
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert probe.returncode != 0 and "unrelated CLI dependency" in probe.stderr
    assert denied.read_text() == "ocr_toolkit.telemetry.prices"
    denied.unlink()
    return active, denied


def price_fixture(name: str, snapshot: dict[str, Any]) -> Path:
    state = Path.cwd() / name
    state.mkdir(mode=0o700)
    file = state / "snapshot.json"
    file.write_text(json.dumps(snapshot), encoding="utf-8")
    file.chmod(0o600)
    return state


def check_price_updates(invoke: Callable[..., str], state: Path) -> tuple[Path, Path, Path]:
    """Follow partial, unavailable and restored catalog responses through installed collection."""

    file = state / "snapshot.json"
    initial = json.loads(file.read_text())
    initial_capture = initial["prices_at"]
    assert initial["prices_at_by_model"] == dict.fromkeys(
        (PROJECT_MODEL, RUN_MODEL), initial_capture
    )
    legacy = initial.copy()
    del legacy["prices_at_by_model"]
    legacy_state = price_fixture("legacy-price-state", legacy)
    invoke(
        "collect",
        "--update",
        costs=True,
        state_dir=state,
        catalog_stage="partial",
        warning="Price catalog refresh incomplete. Retained rate sets: 1. Models without rates: 0.",
    )
    mixed = json.loads(file.read_text())
    fresh_capture = mixed["prices_at_by_model"][RUN_MODEL]
    assert datetime.fromisoformat(fresh_capture) > datetime.fromisoformat(initial_capture)
    assert mixed["prices_at_by_model"] == {PROJECT_MODEL: initial_capture, RUN_MODEL: fresh_capture}
    assert mixed["prices_at"] is None
    assert mixed["prices"] == {
        PROJECT_MODEL: {"prompt": "0.001", "completion": "0.002"},
        RUN_MODEL: {"prompt": "0.004", "completion": "0.006"},
    }
    for stage in ("outage", "empty"):
        invoke(
            "collect",
            "--update",
            costs=True,
            state_dir=state,
            catalog_stage=stage,
            warning="Price catalog unavailable. Retained rate sets: 2. Models without rates: 0.",
        )
        saved = json.loads(file.read_text())
        for field in ("prices", "prices_at", "prices_at_by_model"):
            assert saved[field] == mixed[field], (stage, field)
    reappeared_state = price_fixture("reappeared-price-state", saved)
    invoke(
        "collect", "--update", costs=True, state_dir=reappeared_state, catalog_stage="reappeared"
    )
    reappeared = json.loads((reappeared_state / "snapshot.json").read_text())
    restored_capture = reappeared["prices_at"]
    assert datetime.fromisoformat(restored_capture) > datetime.fromisoformat(fresh_capture)
    assert reappeared["prices_at_by_model"] == dict.fromkeys(
        (PROJECT_MODEL, RUN_MODEL), restored_capture
    )
    assert reappeared["prices"] == {
        PROJECT_MODEL: {"prompt": "0.003", "completion": "0.005"},
        RUN_MODEL: mixed["prices"][RUN_MODEL],
    }
    cleared_state = price_fixture("cleared-price-state", reappeared)
    invoke("collect", "--update", state_dir=cleared_state)
    cleared = json.loads((cleared_state / "snapshot.json").read_text())
    assert cleared["costs_enabled"] is False
    assert cleared["prices"] is cleared["prices_at"] is None
    assert cleared["prices_at_by_model"] == {}
    return legacy_state, reappeared_state, cleared_state


def main(cli: Path) -> None:
    """Exercise installed collection and offline reporting against synthetic GitLab data."""

    state = Path.cwd() / "telemetry-state"
    launcher = Path.cwd() / "glab"
    launcher.write_text(
        f"#!/bin/sh\nexec {shlex.quote(sys.executable)} -I "
        f'{shlex.quote(str(Path(__file__).resolve()))} --fake-glab "$@"\n',
        encoding="utf-8",
    )
    launcher.chmod(0o700)
    environment = {**os.environ, "PATH": str(Path.cwd())}

    def invoke(
        action: str,
        *options: str,
        state_dir: Path = state,
        costs: bool = False,
        catalog_stage: str | None = None,
        warning: str | None = None,
    ) -> str:
        flags = [] if costs else ["--no-costs"]
        settings = environment.copy()
        if catalog_stage is not None:
            settings["OCR_LLM_MODELS_URL"] += f"/{catalog_stage}"
        result = subprocess.run(
            [str(cli), "telemetry", action, "--state-dir", str(state_dir), *flags, *options],
            env=settings,
            capture_output=True,
            text=True,
            timeout=45,
        )
        error = Path("unexpected-request.txt")
        assert not error.exists(), error.read_text(encoding="utf-8")
        assert result.returncode == 0, (action, result.stderr)
        assert MASKED_MODEL not in result.stdout + result.stderr
        if warning is not None:
            assert warning in result.stderr, result.stderr
            for value in (
                PROJECT_MODEL,
                RUN_MODEL,
                settings["OCR_LLM_MODELS_URL"],
                settings["OCR_LLM_TOKEN"],
            ):
                assert value not in result.stderr
        return result.stdout.strip()

    for updated in (False, True):
        responses = Path("gitlab-responses.json")
        responses.write_text(json.dumps(fixture_responses(updated)), encoding="utf-8")
        if updated:
            invoke("collect", "--update")
        else:
            invoke(
                "collect", "--from", "2020-11-01", "--to", "2020-11-20", "--project", str(PROJECT)
            )
        snapshot = json.loads((state / "snapshot.json").read_text(encoding="utf-8"))
        assert snapshot["prices"] is None and snapshot["costs_enabled"] is False
        assert snapshot["account_activity"] == {"2020-11-01": {"approvals": 2 if updated else 1}}
        record, partial, failed, no_note = sorted(snapshot["records"], key=lambda r: r["iid"])
        assert record["state"] == ("merged" if updated else "opened")
        assert len(record["runs"]) == 2
        assert [len(r["reviews"]) for r in (record, partial, failed, no_note)] == [1, 1, 1, 0]
        assert record["reviews"][0]["review_runtime"] == FIXTURE_RUNTIME
        assert "review_runtime" not in partial["reviews"][0]
        assert partial["reviews"][0]["outcome"] == "incomplete"
        assert failed["reviews"][0]["outcome"] == "failed"
    reads = Path("project-variable-reads")
    assert not reads.exists()
    trace_reads = Path("trace-reads")
    assert not trace_reads.exists()
    timing_payload = fixture_responses(True)
    for duration, job in enumerate((77300, *range(77633, 77637)), 23):
        timing_payload[f"projects/{PROJECT}/jobs/{job}/trace"] = (
            f"{PRIVATE_TEXT}\nOCR progress: phase=configuration elapsed=0s\n"
            "OCR progress: phase=evidence elapsed=1s\n"
            "OCR evidence MCP startup: process_started=1 store_loaded=1 "
            f"store_ready_ms=28000 store_read_ms={duration}000"
        )
    timing_payload[f"projects/{PROJECT}/jobs/77300/trace"] += (
        "\n[ocr-ci] review-spend outcome=refused reason=target_changed tokens=123"
    )
    responses.write_text(json.dumps(timing_payload), encoding="utf-8")
    invoke("collect", "--update", "--job-timings")
    measured = json.loads((state / "snapshot.json").read_text())
    assert {
        (row["iid"], job["timing_job_id"]): job["timings"]["store_read"]
        for row in measured["records"]
        for job in row["runs"]
    } == {(IID, 77300): 23, **{(IID + i, 77633 + i): 24 + i for i in range(4)}}
    assert [
        (job["timing_job_id"], job["review_spend"])
        for row in measured["records"]
        for job in row["runs"]
        if "review_spend" in job
    ] == [(77300, {"outcome": "refused", "reason": "target_changed", "tokens": 123})]
    verified_reads = trace_reads.read_text().splitlines()
    assert len(verified_reads) == len(set(verified_reads)) == 5
    invoke("collect", "--update")
    latest = json.loads((state / "snapshot.json").read_text())
    assert trace_reads.read_text().splitlines() == verified_reads
    assert [row["runs"] for row in latest["records"]] == [
        row["runs"] for row in measured["records"]
    ]
    priced_state = Path.cwd() / "priced-state"
    for cost_state, value, masked in (
        (priced_state, PROJECT_MODEL, False),
        (Path.cwd() / "masked-state", MASKED_MODEL, True),
        (Path.cwd() / "unsafe-state", f"invalid model\n{MASKED_MODEL}", False),
    ):
        admitted = cost_state == priced_state
        payload = fixture_responses(False)
        project = f"projects/{PROJECT}"
        count = 2 if admitted else 1
        payload[f"{project}/merge_requests"] = payload[f"{project}/merge_requests"][:count]
        if admitted:
            discussions = payload[f"{project}/merge_requests/{IID + 1}/discussions"]
            discussions[0]["notes"][0]["body"] = publisher_note(RUN_MODEL)
        payload[f"{project}/variables/OCR_LLM_MODEL"] = {
            "key": "OCR_LLM_MODEL",
            "environment_scope": "*",
            "variable_type": "env_var",
            "protected": False,
            "hidden": False,
            "masked": masked,
            "value": value,
        }
        responses.write_text(json.dumps(payload), encoding="utf-8")
        invoke(
            "collect",
            "--from",
            "2020-11-01",
            "--to",
            "2020-11-20",
            "--project",
            str(PROJECT),
            costs=True,
            state_dir=cost_state,
        )
        raw = (cost_state / "snapshot.json").read_text()
        assert MASKED_MODEL not in raw and environment["OCR_LLM_TOKEN"] not in raw
        snapshot = json.loads(raw)
        (observed,) = snapshot["projects"]
        assert observed.get("cost_model") == (PROJECT_MODEL if admitted else None)
        assert bool(observed.get("cost_model_observed_at")) == admitted
        assert bool(snapshot["prices"]) == admitted
        models = [mr["reviews"][0].get("model") for mr in snapshot["records"]]
        assert models == ([None, RUN_MODEL] if admitted else [None])
        if admitted:
            legacy_state, reappeared_state, cleared_state = check_price_updates(
                invoke, priced_state
            )
    assert reads.read_text().splitlines() == ["OCR_LLM_MODEL"] * 7
    assumed_state = Path.cwd() / "assumed-state"
    payload = fixture_responses(False)
    project = f"projects/{PROJECT}"
    payload[f"{project}/merge_requests"] = payload[f"{project}/merge_requests"][:1]
    responses.write_text(json.dumps(payload), encoding="utf-8")
    invoke(
        "collect",
        "--from",
        "2020-11-01",
        "--to",
        "2020-11-20",
        "--project",
        str(PROJECT),
        "--assume-model",
        PROJECT_MODEL,
        "--assume-model-since",
        "2020-11-03",
        "--assume-model-until",
        "2020-11-03",
        costs=True,
        state_dir=assumed_state,
    )
    invoke("collect", "--update", costs=True, state_dir=assumed_state)
    assumed = json.loads((assumed_state / "snapshot.json").read_text())
    assert assumed["assumed_model"] == {
        "model": PROJECT_MODEL,
        "since": "2020-11-03",
        "until": "2020-11-03",
    }
    assert set(assumed["prices"]) == {PROJECT_MODEL}
    assert reads.read_text().splitlines() == ["OCR_LLM_MODEL"] * 7
    launcher.unlink()
    responses.unlink()
    sealed_snapshot = (state / "snapshot.json").read_bytes()
    assert PRIVATE_TEXT.encode() not in sealed_snapshot
    reports = []
    active, denied = guard_offline_cli(environment)
    active.unlink()
    help_result = subprocess.run(
        [str(cli), "--help"], env=environment, capture_output=True, text=True, timeout=10
    )
    assert help_result.returncode == 0 and "telemetry" in help_result.stdout, help_result.stderr
    assert active.is_file() and not denied.exists()
    for lang in ("en", "ru"):
        for anonymous in (False, True):
            flags = ("--anonymize",) if anonymous else ()
            active.unlink()
            path = Path(invoke("report", "--lang", lang, *flags))
            assert active.is_file() and not denied.exists()
            assert path.parent == state and re.fullmatch(f"report-{lang}-[a-f0-9]{{32}}", path.name)
            html = (path / "report.html").read_text(encoding="utf-8")
            raw = (path / "report.json").read_text(encoding="utf-8")
            assert PRIVATE_TEXT not in html + raw
            assert f'lang="{lang}"' in html
            links = ReportLinks()
            links.feed(html)
            labels = (
                (
                    "MR с успешной задачей и последним ошибочным результатом",  # noqa: RUF001
                    "Находки, скрытые ревьюером",
                    "Совпавшие находки, сохранённые в прежних обсуждениях",
                )
                if lang == "ru"
                else (
                    "Mrs with successful job and latest failed result",
                    "Reviewer suppressed findings",
                    "Matching findings retained in earlier discussions",
                )
            )
            assert (labels[0], "1") in links.rows
            assert (labels[1], "2") in links.rows
            assert (labels[2], "1") in links.rows
            assert links.title.strip() and bool(re.search(r"[\u0400-\u04ff]", links.title)) == (
                lang == "ru"
            )
            if anonymous:
                for value in (
                    HOST,
                    PROJECT_PATH,
                    MR_URL,
                    SHA,
                    str(PROJECT),
                    *(str(IID + index) for index in range(4)),
                    AUTHOR["username"],
                ):
                    assert str(value) not in html + raw, value
                assert all(not urlsplit(href).netloc for href in links.destinations)
            else:
                assert all(
                    f"{PROJECT_URL}/-/merge_requests/{IID + i}" in links.destinations
                    for i in range(4)
                )
            reports.append(json.loads(raw))
            samples = reports[-1]["version_usage"]["input_sizes"]
            assert samples == [
                {
                    "toolkit": FIXTURE_RUNTIME["toolkit"],
                    "ocr": FIXTURE_RUNTIME["ocr"],
                    "samples": [
                        {
                            key: value
                            for key, value in FIXTURE_RUNTIME.items()
                            if key.endswith("_bytes")
                        }
                    ],
                }
            ]
            assert (
                reports[-1]["delivery"]["job_timings"]["durations"]["store_read"]["p50_seconds"]
                == 25
            )
            assert reports[-1]["delivery"]["review_spend"] == [
                dict(
                    outcome="refused",
                    reason="target_changed",
                    attempts=1,
                    attempts_with_tokens=1,
                    tokens=123,
                )
            ]
            reason = "Изменилась цель слияния" if lang == "ru" else "Target changed"
            assert reason in html and "timing_job_id" not in html + raw
    assert len(list(state.glob("report-*"))) == 4
    assert (state / "snapshot.json").read_bytes() == sealed_snapshot
    check_aggregates(reports)
    rating_state = Path.cwd() / "rating-state"
    rating_state.mkdir(mode=0o700)
    rating_file = rating_state / "snapshot.json"
    rating_snapshot = json.loads(sealed_snapshot)
    rated = rating_snapshot["records"][0]
    rated["completeness"]["findings"] = "complete"
    rated["findings"] = [
        {
            "note_id": 6401 + index,
            "created_at": PUBLISHED,
            "severity": None if index == 12 else "high",
            "category": "bug",
            "author_reply": False,
            "resolved": False,
            "repeated": False,
            "positive": positive,
            "negative": negative,
            "both": both,
            "proposals": 0,
            "applied": 0,
        }
        for index, (positive, negative, both) in enumerate(
            [(1, 0, 0)] * 9 + [(1, 1, 1)] * 3 + [(0, 1, 0)]
        )
    ]
    for legacy, lang in ((False, "en"), (True, "ru")):
        if legacy:
            for finding in rated["findings"]:
                del finding["both"]
        rating_file.write_text(json.dumps(rating_snapshot), encoding="utf-8")
        rating_file.chmod(0o600)
        active.unlink()
        path = Path(invoke("report", "--lang", lang, state_dir=rating_state))
        assert active.is_file() and not denied.exists()
        quality = json.loads((path / "report.json").read_text())["quality"]
        assert quality["verdicts"]["legacy_mixed"] == (3 if legacy else 0)
        assert quality["rated_coverage"]["numerator"] == 13
        assert quality["by_severity"]["unknown"]["rated_coverage"]["numerator"] == 1
        html = (path / "report.html").read_text()
        for key, numerator in (
            ("fully_confirmed_rating", 9),
            ("at_least_partly_confirmed_rating", 9 if legacy else 12),
            ("disputed_rating", 0),
        ):
            assert (quality[key]["numerator"], quality[key]["denominator"]) == (numerator, 13)
            assert html.count(f"({numerator}/13)") >= 3
    for lang in ("en", "ru"):
        for anonymous in (False, True):
            active.unlink()
            flags = ("--anonymize",) if anonymous else ()
            priced = Path(
                invoke("report", "--lang", lang, *flags, costs=True, state_dir=priced_state)
            )
            assert active.is_file() and not denied.exists()
            check_priced_report(priced, lang, anonymous)
    for cost_state, expected in ((legacy_state, "0.504"), (reappeared_state, "1.125")):
        active.unlink()
        path = Path(invoke("report", "--lang", "en", costs=True, state_dir=cost_state))
        assert active.is_file() and not denied.exists()
        report = json.loads((path / "report.json").read_text())
        scope, cost = report["scope"], report["technical"]["cost"]
        saved = json.loads((cost_state / "snapshot.json").read_text())
        assert scope["prices_at_status"] == "common" and scope["prices_at"] == saved["prices_at"]
        assert 'class="price-capture">Rates captured ' in (path / "report.html").read_text()
        assert Decimal(str(cost["estimated_usd"])) == Decimal(expected)
        assert cost["pricing_coverage"] == {"numerator": 2, "denominator": 2, "value": 1.0}
    for cost_state, costs in ((reappeared_state, False), (cleared_state, True)):
        active.unlink()
        snapshot_file = cost_state / "snapshot.json"
        before_report = snapshot_file.read_bytes()
        path = Path(invoke("report", "--lang", "en", costs=costs, state_dir=cost_state))
        assert active.is_file() and not denied.exists()
        assert snapshot_file.read_bytes() == before_report
        report = json.loads((path / "report.json").read_text())
        assert "cost" not in report["technical"]
        assert {"prices_at", "prices_at_status"}.isdisjoint(report["scope"])
        assert 'class="price-capture"' not in (path / "report.html").read_text()
    path = Path(invoke("report", "--lang", "ru", costs=True, state_dir=assumed_state))
    data = json.loads((path / "report.json").read_text())
    assert Decimal(
        str(data["technical"]["cost"]["by_source"]["operator_assumed_model"]["estimated_usd"])
    ) == Decimal("0.168")
    document = (path / "report.html").read_text()
    assert "Оценка по модели, указанной оператором" in document
    assert PROJECT_MODEL not in document and not denied.exists()


def check_priced_report(path: Path, lang: str, anonymous: bool) -> None:
    raw = (path / "report.json").read_text(encoding="utf-8")
    html = (path / "report.html").read_text(encoding="utf-8")
    assert PROJECT_MODEL not in html + raw and MASKED_MODEL not in html + raw
    basis = (
        "Оценка по текущей настройке проекта"
        if lang == "ru"
        else "Estimate based on current project configuration"
    )
    capture = (
        "Даты получения цен различаются по моделям."
        if lang == "ru"
        else "Rate capture dates vary by model."
    )
    assert f'lang="{lang}"' in html and basis in html and capture in html
    report = json.loads(raw)
    assert report["scope"]["anonymized"] == anonymous
    assert report["scope"]["prices_at"] is None and report["scope"]["prices_at_status"] == "mixed"
    assert "prices_at_by_model" not in raw
    technical = report["technical"]
    model_labels = {item["model"] for item in technical["models"]}
    assert len(model_labels) == 2 and "unknown" in model_labels
    assert (RUN_MODEL in html + raw) == (not anonymous)
    assert (RUN_MODEL in model_labels) == (not anonymous)
    cost = technical["cost"]
    sourced = cost["by_source"]["current_project_configuration"]
    assert sourced["model_results"] == 1
    assert (
        sourced["pricing_coverage"]
        == sourced["usage_coverage"]
        == {
            "numerator": 1,
            "denominator": 1,
            "value": 1.0,
        }
    )
    assert Decimal(str(sourced["estimated_usd"])) == Decimal("0.168")
    recorded = cost["by_source"]["publication_model"]
    assert recorded["model_results"] == 1
    # Each publication has 134 input and 17 output tokens.
    assert Decimal(str(recorded["estimated_usd"])) == Decimal("0.638")
    assert Decimal(str(cost["estimated_usd"])) == Decimal("0.806")
    assert cost["pricing_coverage"] == {"numerator": 2, "denominator": 2, "value": 1.0}
    assert report["projects"][0]["technical"]["cost"]["cost_model_observed_at"]


def check_aggregates(reports: list[dict[str, Any]]) -> None:
    expected = {"input": 134, "output": 17, "total": 151}
    for report in reports:
        technical = report["technical"]
        assert technical["observed_publications"] == 3
        assert technical["recognized_publications"] == 3
        assert technical["model_results"] == 3
        assert technical["successful_model_results"] == 1
        assert technical["counts"]["tokens"] == expected
        assert technical["counts"]["coverage"] == {
            "selected": 3,
            "completed": 2,
            "reused": 0,
            "failed": 1,
            "waived": 0,
        }
        assert report["account_activity"] == {"2020-11-01": {"approvals": 2}}
        assert report["projects"][0]["configured_job"] is True
        assert report["delivery"]["attempts"] == 5
        assert report["delivery"]["successful_attempts"] == 3
        assert report["delivery"]["mrs_with_delivered_review"] == 2
        assert report["delivery"]["mrs_with_successful_job_and_latest_failed_result"] == 1
        assert report["delivery"]["failed_created_attempts"]["numerator"] == 2
        assert report["delivery"]["latest_observed_outcomes"] == {
            "complete": 1,
            "incomplete": 1,
            "failed": 1,
        }
        assert technical["summary"]["reviewer_suppressed_findings"] == 2
        assert technical["counts"]["fallback_reasons"]["missing_published_note"] == 1
        assert technical["summary"]["retained_findings"] == 1
        assert technical["field_coverage"]["retained_findings"]["numerator"] == 2
        assert technical["field_coverage"]["retained_findings"]["denominator"] == 3
        dlp = technical["publication_dlp"]
        assert dlp["states"] == {"publication-filtered": 1}
        assert dlp["retained"]["carried_forward_comments"] == 1
        assert dlp["omitted"]["comments"] == 1
        assert dlp["reasons"]["forbidden"] == 1
        assert dlp["private_sanitization"]["forbidden"] == 1
        assert dlp["sources"]["forge_discussions"] > 0
        assert report["delivery"]["reaction_snapshot"]["author_reactions"] == 1
        for source in ("discussions", "pipelines", "reactions", "approvals", "process"):
            assert report["source_coverage"][source] == {"complete": 4}, source
        assert report["process"]["change_size"]["lines"]["small"] == 4
        assert "cost" not in technical and "prices_at" not in report["scope"]
        assert report["overview"]["lifecycle"] == {
            "opened": 3,
            "merged": 1,
            "closed": 0,
            "locked": 0,
        }
        for section in (
            "overview",
            "technical",
            "delivery",
            "process",
            "trends",
            "adoption",
            "source_coverage",
        ):
            assert report[section] == reports[0][section], section
        (project,) = report["projects"]
        (reference,) = reports[0]["projects"]
        assert {k: v for k, v in project.items() if k != "project"} == {
            k: v for k, v in reference.items() if k != "project"
        }


if __name__ == "__main__":
    if sys.argv[1] == "--fake-glab":
        fake_glab(sys.argv[2:])
    else:
        main(Path(sys.argv[1]))
