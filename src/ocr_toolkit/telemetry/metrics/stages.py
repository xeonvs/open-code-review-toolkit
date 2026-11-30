"""Timing for comparable merged MRs and the population observed at each stage."""

from collections.abc import Iterable
from typing import Any

from .common import count, data, distribution, duration, ratio


def self_service(record: dict[str, Any]) -> bool:
    process, sources = data(record.get("process")), data(record.get("completeness"))
    return (
        record.get("state") in ("merged", "closed")
        and process.get("terminal_actor_is_author") is True
        and count(process.get("involved_reviewer_count")) == 0
        and sources.get("discussions") == sources.get("approvals") == "complete"
    )


def stage_timing(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    intervals: dict[str, list[float]] = {
        "opening_to_assigned_action": [],
        "assigned_action_to_merge": [],
    }
    population = 0
    for row in records:
        if row.get("state") != "merged" or self_service(row):
            continue
        population += 1
        sources = data(row.get("completeness"))
        if sources.get("discussions") != "complete" or sources.get("approvals") != "complete":
            continue
        action = data(row.get("process")).get("first_assigned_reviewer_action_at")
        before = duration(row.get("created_at"), action)
        after = duration(action, row.get("merged_at"))
        if before is not None and after is not None:
            intervals["opening_to_assigned_action"].append(before)
            intervals["assigned_action_to_merge"].append(after)
    return {
        "population": population,
        "ready": population > 0
        and all(len(samples) * 10 >= population * 7 for samples in intervals.values()),
        "stages": {
            stage: {**distribution(samples), "coverage": ratio(len(samples), population)}
            for stage, samples in intervals.items()
        },
    }
