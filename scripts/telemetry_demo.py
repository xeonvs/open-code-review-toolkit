"""Write an invented, deterministic GitLab telemetry snapshot to stdout."""

import argparse
import json
import random
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

HOST = "gitlab.example.test"
START = datetime(2026, 6, 1, 9, tzinfo=UTC)
CAPTURED = datetime(2026, 10, 19, 9, tzinfo=UTC)
MODELS = ("example/amber", "example/ochre")
# Slug, MR count, first eligible day, review reach, failed-attempt rate, model.
PROJECTS = (
    ("bramble", 68, 61, 0.96, 0.05, 0),
    ("marl", 63, 66, 0.87, 0.08, 0),
    ("wicket", 57, 75, 0.93, 0.23, 1),
    ("thimble", 49, 83, 0.69, 0.11, 0),
    ("hedge", 33, None, 0.0, 0.0, 0),
)


def _stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def _attempt(
    rng: random.Random, pipeline: datetime, status: str, kind: str, *, slow: bool
) -> tuple[dict[str, Any], datetime]:
    created = pipeline + timedelta(minutes=rng.randint(2, 8))
    started = created + timedelta(minutes=rng.randint(1, 28 if slow else 8))
    finished = started + timedelta(seconds=rng.randint(38, 330 if slow else 180))
    return {
        "pipeline_created_at": _stamp(pipeline),
        "created_at": _stamp(created),
        "queued_duration": 2.5 if slow else 0.9,
        "started_at": _stamp(started),
        "finished_at": _stamp(finished),
        "review_finished_at": _stamp(finished),
        "started": True,
        "detached": True,
        "success": status == "success",
        "allow_failure": True,
        "attempt_kind": kind,
        "status": status,
        "failure_reason": (
            rng.choice(("script_failure", "runner_system_failure")) if status == "failed" else None
        ),
    }, finished


def _findings(
    rng: random.Random, count: int, note_base: int, finished: datetime, *, observe_votes: bool
) -> list[dict[str, Any]]:
    findings = []
    for index in range(count):
        severity = rng.choices(("low", "medium", "high", "critical"), (45, 37, 16, 2))[0]
        category = rng.choices(
            ("bug", "test", "maintainability", "security", "performance", "documentation"),
            (30, 25, 21, 12, 8, 4),
        )[0]
        proposals = rng.choices((0, 1, 2), (43, 53, 4))[0]
        applied = sum(rng.random() < 0.55 for _ in range(proposals))
        findings.append(
            {
                "note_id": note_base + index,
                "created_at": _stamp(finished),
                "severity": severity,
                "category": category,
                "proposals": proposals,
                "applied": applied,
                "author_reply": rng.random() < 0.27,
                "resolved": bool(applied or rng.random() < 0.32),
                "repeated": False,
                "positive": rng.choices((0, 1, 2), (72, 25, 3))[0] if observe_votes else None,
                "negative": int(rng.random() < 0.11) if observe_votes else None,
            }
        )
        if observe_votes:
            finding = findings[-1]
            overlap = min(finding["positive"], finding["negative"])
            # Use the synthetic MR identity to vary the examples and keep the sample stable.
            variant = finding["note_id"] // 1000 % 3
            if not overlap or variant:
                finding["both"] = overlap if variant == 1 else 0
    return findings


def _review(
    rng: random.Random,
    finished: datetime,
    outcome: str,
    model: str,
    lines: int,
    findings: list[dict[str, Any]],
    *,
    cached: bool,
    retained: int = 0,
) -> dict[str, Any]:
    incoming = 4_000 + 23 * lines + rng.randint(2_000, 18_000)
    outgoing = rng.randint(410, 3_900)
    skipped = int(outcome == "partial")
    return {
        "created_at": _stamp(finished),
        "recognized": True,
        "outcome": outcome,
        "result_kind": "model",
        "model": model,
        "tokens": {
            "input": incoming,
            "cached": incoming * rng.randint(28, 79) // 100 if cached else 0,
            "output": outgoing,
            "total": incoming + outgoing,
        },
        "tool_calls": rng.randint(3, 32),
        "findings": len(findings),
        "findings_reported": True,
        "retained_findings": retained,
        "reviewer_suppressed_findings": 0,
        "severity": dict(Counter(item["severity"] for item in findings)),
        "categories": dict(Counter(item["category"] for item in findings)),
        "posting": {"inline": len(findings), "fallback": 0, "omitted": 0},
        "coverage": {
            "selected": 3,
            "completed": 3 - skipped,
            "failed": skipped,
            "reused": 0,
            "waived": 0,
        },
    }


def _telemetry(
    rng: random.Random,
    record: dict[str, Any],
    created: datetime,
    action: datetime,
    age: int,
    rate: float,
    model: str,
) -> None:
    pipeline = created + timedelta(minutes=4)
    failed = rng.random() < rate or (rate > 0.15 and record["iid"] % 5 == 0)
    run, finished = _attempt(
        rng, pipeline, "failed" if failed else "success", "first_for_revision", slow=rate > 0.15
    )
    record["runs"].append(run)
    if failed:
        if rng.random() < 0.49:
            return
        run, finished = _attempt(
            rng, pipeline + timedelta(hours=1), "success", "repeat_same_pipeline", slow=rate > 0.15
        )
        run["pipeline_created_at"] = _stamp(pipeline)
        record["runs"].append(run)

    note_base = record["project_id"] * 100_000 + record["iid"] * 100
    lines = record["process"]["changed_lines"]
    record["checkpoints"].append(
        {
            "pipeline_created_at": _stamp(pipeline),
            "started_at": run["started_at"],
            "finished_at": _stamp(finished),
        }
    )
    if rate > 0.15 and record["iid"] % 6 == 0:
        record["reviews"].append(
            _review(rng, finished, "failed", model, lines * 3, [], cached=False)
        )
        return
    complete_votes = record["completeness"]["reactions"] == "complete"
    findings = _findings(
        rng,
        rng.choices((0, 1, 2, 3, 4, 5), (37, 22, 16, 13, 9, 3))[0],
        note_base,
        finished,
        observe_votes=complete_votes,
    )
    outcome = "partial" if rng.random() < rate * 0.7 else "complete"
    record["findings"].extend(findings)
    publication_model = "example/unlisted" if record["iid"] % 17 == 0 else model
    record["reviews"].append(
        _review(
            rng, finished, outcome, publication_model, lines, findings, cached=rng.random() < 0.8
        )
    )
    for finding in findings:
        record["discussions"].append(
            {
                "bot_note_count": 1,
                "has_author_reply": finding["author_reply"],
                "has_non_bot_reply": finding["author_reply"],
                "resolvable_count": 1,
                "resolved_count": int(finding["resolved"]),
                "inline_count": 1,
                "general_count": 0,
                "resolved_by_author": bool(
                    finding["applied"] or (finding["author_reply"] and finding["resolved"])
                ),
            }
        )
    if complete_votes:
        record["reactions"] = {
            "reacted_bot_notes": sum(
                bool(item["positive"] or item["negative"]) for item in findings
            ),
            "author_reactions": sum(int(item["positive"] > 0) for item in findings),
            "reactions_from_others": sum(item["positive"] + item["negative"] for item in findings),
        }
    observed_revision = any(item["applied"] for item in findings)
    if observed_revision or (action + timedelta(hours=3) < CAPTURED and rng.random() < 0.56):
        revised = action + timedelta(hours=2)
        repeat = age >= 3 and rng.random() < 0.52
        edits = sum(item["applied"] for item in findings) + rng.randint(1, 4)
        record["revisions"].append(
            {
                "comparable": True,
                "commits": edits,
                "non_merge_commits": edits,
                "followup_review": repeat,
                "final_tail": not repeat,
            }
        )
        if repeat:
            run, last = _attempt(rng, revised, "success", "first_for_revision", slow=False)
            record["runs"].append(run)
            record["checkpoints"].append(
                {
                    "pipeline_created_at": _stamp(revised),
                    "started_at": run["started_at"],
                    "finished_at": _stamp(last),
                }
            )
            record["reviews"].append(
                _review(
                    rng, last, "complete", model, lines, [], cached=True, retained=len(findings)
                )
            )
            record["revisions"].append(
                {
                    "comparable": True,
                    "commits": 0,
                    "non_merge_commits": 0,
                    "final_tail": True,
                }
            )
    else:
        record["revisions"].append(
            {
                "comparable": True,
                "commits": 0,
                "non_merge_commits": 0,
                "final_tail": True,
            }
        )
    record["review_on_current_head"] = (
        len(record["reviews"]) == 1
        and not observed_revision
        and not record["revisions"][-1]["commits"]
    )
    if age >= 2 and rng.random() < 0.18:
        analysis = rng.choices(("complete", "partial", "failed"), (79, 14, 7))[0]
        tokens = rng.randint(14_000, 111_000) if analysis != "failed" else None
        if record["iid"] % 29 == 0:
            analysis, tokens = "failed", None
        record["analyses"].append(
            {
                "note_id": note_base + 30,
                "created_at": _stamp(finished + timedelta(hours=2)),
                "outcome": analysis,
                "reason": {"partial": "token_budget", "failed": "provider_server"}.get(analysis),
                "tokens": tokens,
            }
        )


def _record(
    rng: random.Random,
    project: dict[str, Any],
    iid: int,
    day: int,
    adopted: bool,
    reach: float,
    failure: float,
    model: str,
) -> dict[str, Any]:
    created = START + timedelta(days=day, hours=rng.randint(0, 7))
    age = (CAPTURED - created).days
    action_wait = rng.randint(8, 76 if adopted and failure > 0.15 else 38 if adopted else 64)
    action = created + timedelta(hours=action_wait)
    closed = action + timedelta(hours=rng.randint(13, 102))
    if rng.random() < (0.08 if adopted and failure < 0.15 else 0.19):
        closed += timedelta(days=rng.randint(11, 21))
    state = (
        "opened"
        if closed >= CAPTURED or rng.random() < 0.08
        else rng.choices(("merged", "closed"), (95, 5))[0]
    )
    draft = state == "opened" and rng.random() < 0.4
    reacted = rng.random() > 0.065
    lines = rng.choice((35, 185, 660)) + rng.randint(0, 55)
    reviewer_id = rng.randint(1, 7)
    author_id = rng.choice([n for n in range(1, 8) if n != reviewer_id])
    participated = action < CAPTURED and not draft
    people = {
        role: [{"id": number, "username": f"example-dev-{number:02}"}]
        for role, number in (("author", author_id), ("reviewer", reviewer_id))
        if role == "author" or participated
    }
    process = {
        "participants": people,
        "changed_lines": lines,
        "changed_files": max(1, lines // rng.randint(21, 83)),
        "human_comments": rng.randint(1, 7) if participated else 0,
        "human_reactions_comparable": reacted,
        "author_reactions_to_assigned_review": int(iid % 4 == 0 and participated)
        if reacted
        else None,
        "assigned_reviewer_count": 1,
        "involved_reviewer_count": int(participated),
        "assigned_involved_reviewer_count": int(participated),
        "required_approvals": 1,
        "approvals_from_assigned_reviewers": int(state == "merged"),
        "approval_count": int(state == "merged"),
        "ready_at": None if draft else _stamp(created),
        "first_reviewer_assignment_at": _stamp(created + timedelta(hours=1)),
        "first_human_action_at": _stamp(action) if participated else None,
        "first_assigned_reviewer_action_at": _stamp(action) if participated else None,
        "first_approval_at": _stamp(closed - timedelta(hours=1)) if state == "merged" else None,
        "latest_meaningful_activity_at": _stamp(action if participated else created),
    }
    record: dict[str, Any] = {
        "project_id": project["id"],
        "iid": iid,
        "state": state,
        "created_at": _stamp(created),
        "draft": draft,
        "lifecycle_observed_at": _stamp(CAPTURED),
        "web_url": f"https://{HOST}/{project['path']}/-/merge_requests/{iid}",
        "merged_at": _stamp(closed) if state == "merged" else None,
        "closed_at": _stamp(closed) if state == "closed" else None,
        "runs": [],
        "reviews": [],
        "checkpoints": [],
        "revisions": [],
        "findings": [],
        "analyses": [],
        "discussions": [],
        "reactions": {},
        "correlation": {},
        "process": process,
        "completeness": dict.fromkeys(
            (
                "pipelines",
                "discussions",
                "revisions",
                "approvals",
                "versions",
                "reactions",
                "findings",
                "analyses",
            ),
            "complete",
        ),
    }
    if not reacted:
        record["completeness"]["reactions"] = "partial"
    if adopted and not draft and age >= 2 and rng.random() < reach:
        _telemetry(rng, record, created, action, age, failure, model)
    for index, review in enumerate(record["reviews"], start=50):
        review["source_note_id"] = project["id"] * 100_000 + iid * 100 + index
        record["discussions"].append(
            {
                "bot_note_count": 1,
                "has_author_reply": False,
                "has_non_bot_reply": False,
                "resolvable_count": 0,
                "resolved_count": 0,
                "inline_count": 0,
                "general_count": 0,
                "resolved_by_author": False,
            }
        )
    return record


def snapshot() -> dict[str, Any]:
    """Build fresh data with a fixed scope, fictitious actors, and no external inputs."""
    rng = random.Random(430)
    projects = []
    records = []
    activity: Counter[str] = Counter()
    for pid, (slug, volume, adoption, reach, failure, model) in enumerate(PROJECTS, start=1):
        project = {
            "id": pid,
            "path": f"example/{slug}",
            "access": "complete",
            "configured_job": adoption is not None,
            "archived": False,
        }
        projects.append(project)
        for iid, day in enumerate(sorted(rng.choices(range(139), k=volume)), start=101):
            record = _record(
                rng,
                project,
                iid,
                day,
                adoption is not None and day >= adoption,
                reach,
                failure,
                MODELS[model],
            )
            for index, run in enumerate(record["runs"]):
                if (iid + index) % 4:
                    run.update(
                        timing_job_id=pid * 10_000 + iid * 10 + index,
                        timings={
                            "review_configuration_to_evidence": 1,
                            "review_evidence_to_subprocess": 2 + iid % 15,
                            "wait_subprocess": 20 + iid % 4 * 5,
                            "store_read": 4.5 + iid % 17,
                            "store_ready": 5.2 + iid % 17,
                        },
                    )
                    if run["status"] == "failed":
                        if iid % 2:
                            run["review_spend"] = dict(
                                outcome="refused", reason="target_changed", tokens=900 + iid
                            )
                        else:
                            run["review_spend"] = dict(
                                outcome="stopped", reason="diff_changed", tokens=None
                            )
            for review in record["reviews"]:
                if review["outcome"] == "partial":
                    review.update(
                        approval_state="not eligible", approval_primary_reason="coverage_incomplete"
                    )
                if iid % 11 == 0:
                    review.pop("model", None)
            for note in (*record["reviews"], *record["findings"], *record["analyses"]):
                activity[note["created_at"][:10]] += 1
            records.append(record)
    return {
        "schema": "ocr.gitlab-telemetry/v1",
        "rolling_end": False,
        "costs_enabled": True,
        "projects": projects,
        "records": records,
        "scope": {
            "start": START.date().isoformat(),
            "end": (CAPTURED - timedelta(days=1)).date().isoformat(),
            "updated_at": _stamp(CAPTURED),
            "discovery": "explicit",
            "host": HOST,
            "base_path": "",
            "bot": "example-bot",
            "bot_id": 9001,
            "job_names": ["open_code_review"],
        },
        "prices": {
            MODELS[0]: {
                "prompt": "0.000003",
                "completion": "0.000018",
                "input_cache_read": "0.0000006",
            },
            MODELS[1]: {
                "prompt": "0.000011",
                "completion": "0.000055",
                "input_cache_read": "0.0000022",
            },
        },
        "prices_at": _stamp(CAPTURED),
        "assumed_model": {"model": MODELS[0], "since": None, "until": None},
        "account_activity": {day: {"comments": activity[day]} for day in sorted(activity)},
    }


def main() -> None:
    """Emit the synthetic snapshot for an offline ocr-ci telemetry report."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    json.dump(snapshot(), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
