"""Reconcile MR outcomes with observed discussion output and review history."""

from collections import Counter, defaultdict
from typing import Any

from ..collection.facts import identity
from ..collection.scope import BOT
from ..snapshot import TelemetryError
from .common import count, data, distribution, duration, ratio, rows
from .stages import self_service


def mr_signals(record: dict[str, Any]) -> tuple[bool, bool]:
    threads = rows(record.get("discussions"))
    output = any((count(thread.get("bot_note_count")) or 0) > 0 for thread in threads)
    open_thread = any(
        (count(thread.get("resolvable_count")) or 0) > (count(thread.get("resolved_count")) or 0)
        for thread in threads
    )
    return output, open_thread


def delivery_diagnostics(records: list[dict[str, Any]]) -> dict[str, Any]:
    matrix: Counter[str] = Counter(
        dict.fromkeys(
            (
                "checked_with_output",
                "checked_without_output",
                "output_without_checkpoint",
                "without_check_or_output",
            ),
            0,
        )
    )
    depth: Counter[str] = Counter(dict.fromkeys(("1", "2", "3-5", "6-10", "11+"), 0))
    maximum = open_completed = comparable = 0
    for record in records:
        output, open_thread = mr_signals(record)
        checked = bool(rows(record.get("checkpoints")))
        cell = (
            ("checked_with_output" if output else "checked_without_output")
            if checked
            else ("output_without_checkpoint" if output else "without_check_or_output")
        )
        sources = data(record.get("completeness"))
        if sources.get("discussions") != "complete" or (
            not checked and sources.get("pipelines") != "complete"
        ):
            cell = "unknown"
        matrix[cell] += 1
        n = len(rows(record.get("checkpoints")))
        maximum = max(maximum, n)
        if n:
            depth[str(n) if n <= 2 else "3-5" if n <= 5 else "6-10" if n <= 10 else "11+"] += 1
        if (
            record.get("state") in {"merged", "closed"}
            and data(record.get("completeness")).get("discussions") == "complete"
        ):
            comparable += 1
            open_completed += open_thread
    return {
        "review_output_matrix": dict(matrix),
        "revision_depth": dict(depth),
        "maximum_reviewed_revisions_per_mr": maximum,
        "completed_with_open_discussion": ratio(open_completed, comparable),
    }


def participants(
    records: list[dict[str, Any]], *, display_names: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    samples: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    names: dict[int, str] = {}
    for record in records:
        process = data(record.get("process"))
        sources = data(record.get("completeness"))
        if (
            self_service(record)
            or sources.get("discussions") != "complete"
            or sources.get("approvals") != "complete"
        ):
            continue
        for role, members in data(process.get("participants")).items():
            if role not in {"author", "reviewer"}:
                continue
            seen: set[int] = set()
            for person in rows(members):
                user = identity(person.get("id"))
                if user is None or user in seen:
                    continue
                seen.add(user)
                samples[(role, user)].append(record)
                name = person.get("username")
                if isinstance(name, str) and BOT.fullmatch(name):
                    names[user] = name
    ids = sorted({user for (_, user), group in samples.items() if len(group) >= 5})
    labels = {user: f"Participant {index:02d}" for index, user in enumerate(ids, 1)}
    if display_names is not None:
        display_names.update((labels[user], names[user]) for user in ids if user in names)
    result = []
    for (role, user), group in sorted(samples.items()):
        if len(group) < 5:
            continue
        merged = [row for row in group if row.get("state") == "merged"]
        elapsed = distribution(
            duration(row.get("created_at"), row.get("merged_at")) for row in merged
        )
        result.append(
            {
                "role": role,
                "person": labels[user],
                "merge_requests": len(group),
                "merged": len(merged),
                "p50_seconds": elapsed["p50_seconds"],
                "p90_seconds": elapsed["p90_seconds"],
            }
        )
    return result


def reconcile(report: dict[str, Any]) -> dict[str, bool]:
    overview, delivery, technical = report["overview"], report["delivery"], report["technical"]
    population = overview["merge_requests"]
    checks = {
        "mr_states": sum(overview["lifecycle"].values()) == population,
        "project_population": sum(row["merge_requests"] for row in report["projects"])
        == population,
        "review_output_matrix": sum(delivery["review_output_matrix"].values()) == population,
        "attempt_statuses": sum(delivery["statuses"].values()) == delivery["attempts"],
        "project_attempts": sum(row["delivery"]["attempts"] for row in report["projects"])
        == delivery["attempts"],
        "clean_population": technical["clean_model_results"]
        <= technical["successful_model_results"]
        <= technical["model_results"],
    }
    if not all(checks.values()):
        raise TelemetryError("Inconsistent review report populations.")
    return checks
