"""Observed workflow, process timing and within-project comparisons."""

from typing import Any

from .chart import bars, trend
from .markup import ReportMarkup


def workflow_section(ui: ReportMarkup, report: dict[str, Any]) -> str:
    process, adoption = report["process"], report["adoption"]
    weekly, effect = report["trends"]["weekly"], adoption["effect"]
    durations = process["calendar_durations"]
    stages = ["count", "mean_seconds", "p50_seconds", "p75_seconds", "p90_seconds"]
    workflow = ui.table(
        [ui.label(key.removesuffix("_seconds")) for key in ["stage", *stages]],
        [
            [
                ui.label(name),
                *[
                    ui.elapsed(values.get(field))
                    if field.endswith("_seconds")
                    else ui.scalar(values.get(field))
                    for field in stages
                ],
            ]
            for name, values in durations.items()
            if name not in process["stage_timing"]["stages"]
        ],
    )
    workflow += (
        f"<h3>{ui.label('stage_timing')}</h3>"
        + ui.note("stage_observed" if process["stage_timing"]["ready"] else "stage_low_coverage")
        + ui.table(
            [ui.label(key) for key in ("stage", "coverage", "mean", "p90")],
            [
                [
                    ui.label(stage),
                    ui.value(stats["coverage"]),
                    ui.elapsed(stats["mean_seconds"]) if process["stage_timing"]["ready"] else "—",
                    ui.elapsed(stats["p90_seconds"]) if process["stage_timing"]["ready"] else "—",
                ]
                for stage, stats in process["stage_timing"]["stages"].items()
            ],
        )
    )
    workflow += (
        '<div class="report-grid">'
        + "".join(bars(ui, key, process[key]) for key in ("time_to_merge_bands", "open_inactivity"))
        + "</div>"
    )
    for key in (
        "reviewer_intensity",
        "feedback_evidence",
        "revision_flow",
        "change_size",
        "process_counts",
        "process_field_coverage",
    ):
        workflow += ui.breakdown(key, process[key])
    workflow += (
        f"<h3>{ui.label('participants')}</h3>"
        + ui.note("participant_population")
        + ui.value(process["participants"])
    )
    rolling = [
        {"date": row["date"], "completion_percent": rate * 100 if rate is not None else None}
        for row in report["trends"]["rolling_14_days"]
        for rate in (row.get("merge_completion_rate", {}).get("value"),)
    ]
    workflow += trend(ui, "completion_rate_chart", rolling, ["completion_percent"], ceiling=100)
    workflow += ui.table(
        [ui.label(key) for key in ("by_delivery", "merged_within_14_days", "awaiting_window")],
        [
            [
                ui.label(key),
                ui.value(group["merged_within_14_days"]),
                ui.scalar(group["awaiting_window"]),
            ]
            for key, group in process["by_delivery"].items()
        ],
    )
    scenarios = process["interaction_scenarios"]
    workflow += f"<h3>{ui.label('interaction_scenarios')}</h3>" + ui.cards(scenarios)
    workflow += ui.table(
        [ui.label(key) for key in ("project", *scenarios)],
        [
            [
                ui.scalar(project["project"], field="project"),
                *[ui.value(project["process"]["interaction_scenarios"][key]) for key in scenarios],
            ]
            for project in report["projects"]
        ],
    )
    workflow += ui.folded(
        ui.label("rolling_14_days"),
        ui.table(
            [ui.label("date"), ui.label("merge_completion_rate")],
            [
                [ui.scalar(row["date"]), ui.value(row.get("merge_completion_rate"))]
                for row in report["trends"]["rolling_14_days"]
            ],
        ),
    )
    workflow += trend(
        ui,
        "duration_chart",
        [
            {
                "week_start": row["week_start"],
                "opening_to_completion_median": row["opening_to_completion"]["p50_seconds"],
            }
            for row in weekly
        ],
        ["opening_to_completion_median"],
    )
    workflow += f'<h3 id="history">{ui.label("adoption")}</h3>' + ui.note("adoption_note")
    if adoption["projects"]:
        workflow += ui.cards(
            {key: effect[key] for key in ("before", "after", "pooled_delta", "project_equal_delta")}
        )
        workflow += ui.table(
            [
                ui.label(key)
                for key in ("project", "adoption_at", "sample_per_period", "before", "after")
            ],
            [
                [
                    ui.scalar(row["project"], field="project"),
                    ui.scalar(row["adoption_at"][:10]),
                    ui.scalar(row["sample_per_period"]),
                    ui.value(row["before"]["merged_within_14_days"]),
                    ui.value(row["after"]["merged_within_14_days"]),
                ]
                for row in adoption["projects"]
            ],
        )
        workflow += ui.breakdown("by_change_size", adoption["by_change_size"])
        workflow += ui.breakdown("confidence_interval_95", effect["confidence_interval_95"])
        workflow += ui.folded(
            ui.label("leave_one_project_out"), ui.value(effect["leave_one_project_out"])
        )
    else:
        workflow += ui.note("insufficient_history")
    workflow += ui.folded(ui.label("exclusions"), ui.mapping(adoption["exclusions"]))

    return workflow
