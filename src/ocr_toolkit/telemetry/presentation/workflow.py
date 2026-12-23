"""Team quality signals and the surrounding merge request process."""

from typing import Any

from .chart import bars, trend
from .markup import ReportMarkup
from .quality import STYLE as QUALITY_STYLE
from .quality import quality_panels

STYLE = (
    QUALITY_STYLE
    + """
.quality-process>summary{padding-block:.25rem}
.quality-process h3:first-child,.quality-panel h3:first-child{margin-top:0}
.quality-history{margin-top:1rem}
.quality-process .s0{color:var(--accent)}
.quality-panel .distribution{grid-template-columns:minmax(5rem,1fr) 2fr max-content;gap:.65rem}
.quality-panel .distribution>:last-child{white-space:nowrap}
.quality-panel .distribution svg{background:var(--fill)}
.quality-panel .distribution rect{fill:var(--accent)}
"""
)


def _process_timeline(ui: ReportMarkup, report: dict[str, Any]) -> str:
    process = report["process"]
    trends = report["trends"]
    ready = process["stage_timing"]["ready"]
    fields = ("count", "mean_seconds", "p50_seconds", "p75_seconds", "p90_seconds")
    measured = process["stage_timing"]["stages"]
    durations = ui.table(
        [ui.label("stage"), *[ui.label(key.removesuffix("_seconds")) for key in fields]],
        [
            [
                ui.label(name),
                ui.scalar(values.get("count")),
                *[ui.elapsed(values.get(field)) for field in fields[1:]],
            ]
            for name, values in process["calendar_durations"].items()
            if name not in measured
        ],
    )
    durations += (
        f"<h3>{ui.label('stage_timing')}</h3>"
        + ui.note("stage_observed" if ready else "stage_low_coverage")
        + ui.table(
            [ui.label(key) for key in ("stage", "coverage", "mean", "p90")],
            [
                [
                    ui.label(stage),
                    ui.value(stats["coverage"]),
                    ui.elapsed(stats["mean_seconds"]) if ready else "—",
                    ui.elapsed(stats["p90_seconds"]) if ready else "—",
                ]
                for stage, stats in measured.items()
            ],
        )
    )
    rolling = trends["rolling_14_days"]
    completion = trend(
        ui,
        "completion_rate_chart",
        [
            {"date": row["date"], "completion_percent": rate * 100 if rate is not None else None}
            for row in rolling
            for rate in (row.get("merge_completion_rate", {}).get("value"),)
        ],
        ["completion_percent"],
        ceiling=100,
    )
    completion += ui.table(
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
    completion += ui.folded(
        ui.label("rolling_14_days"),
        ui.table(
            [ui.label("date"), ui.label("merge_completion_rate")],
            [
                [
                    ui.scalar(row["date"]),
                    ui.value(row["merge_completion_rate"])
                    if "merge_completion_rate" in row
                    else ui.label("immature"),
                ]
                for row in rolling
            ],
        ),
    )
    elapsed = trend(
        ui,
        "duration_chart",
        [
            {
                "week_start": row["week_start"],
                "complete_week": row["complete_week"],
                "opening_to_completion_median": row["opening_to_completion"]["p50_seconds"],
            }
            for row in trends["weekly"]
        ],
        ["opening_to_completion_median"],
    )
    return durations + f'<div class="duo"><div>{completion}</div><div>{elapsed}</div></div>'


def _process_activity(ui: ReportMarkup, report: dict[str, Any]) -> str:
    process = report["process"]
    scenarios = process["interaction_scenarios"]
    activity = f"<h3>{ui.label('interaction_scenarios')}</h3>" + ui.cards(scenarios)
    activity += ui.table(
        [ui.label(key) for key in ("project", *scenarios)],
        [
            [
                ui.scalar(project["project"], field="project"),
                *[ui.value(project["process"]["interaction_scenarios"][key]) for key in scenarios],
            ]
            for project in report["projects"]
        ],
    )
    activity += bars(ui, "open_inactivity", process["open_inactivity"])
    participation = process["reviewer_intensity"].get("assigned_reviewer_participation", {})
    activity += ui.folded(
        ui.label("reviewer_intensity"),
        ui.table(
            [ui.label("assigned_reviewer_participation"), ui.label("merge_requests")],
            [
                [ui.label(key), ui.scalar(participation.get(key, 0))]
                for key in ("none", "one", "multiple")
            ],
        )
        if participation
        else ui.note("no_data"),
    )
    sizes = process["change_size"]
    activity += ui.folded(
        ui.label("change_size"),
        "".join(
            ui.table(
                [ui.label(unit), ui.label("merge_requests")],
                [
                    [ui.label(f"size_{unit}_{key}"), ui.scalar(sizes[unit].get(key, 0))]
                    for key in ("small", "medium", "large")
                ],
            )
            for unit in ("lines", "files")
            if sizes.get(unit)
        )
        or ui.note("no_data"),
    )
    for key in (
        "feedback_evidence",
        "revision_flow",
        "process_counts",
        "process_field_coverage",
    ):
        activity += ui.folded(ui.label(key), ui.mapping(process[key]))
    activity += ui.folded(
        ui.label("participants"),
        ui.note("participant_population") + ui.value(process["participants"]),
    )
    return activity


def _adoption_comparison(ui: ReportMarkup, adoption: dict[str, Any]) -> str:
    effect = adoption["effect"]
    if adoption["projects"]:
        comparison = ui.cards(
            {key: effect[key] for key in ("before", "after", "pooled_delta", "project_equal_delta")}
        )
        comparison += ui.table(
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
        comparison += ui.breakdown("confidence_interval_95", effect["confidence_interval_95"])
        comparison += ui.folded(
            ui.label("team_sensitivity"),
            ui.breakdown("by_change_size", adoption["by_change_size"])
            + f"<h3>{ui.label('leave_one_project_out')}</h3>"
            + ui.value(effect["leave_one_project_out"]),
        )
    else:
        comparison = ui.note("insufficient_history")
    return comparison + ui.folded(ui.label("exclusions"), ui.mapping(adoption["exclusions"]))


def _details(ui: ReportMarkup, key: str, content: str) -> str:
    return f'<details class="quality-process"><summary>{ui.label(key)}</summary>{content}</details>'


def workflow_section(ui: ReportMarkup, report: dict[str, Any]) -> str:
    return (
        quality_panels(ui, report)
        + _details(ui, "team_process_timeline", _process_timeline(ui, report))
        + _details(ui, "team_process_activity", _process_activity(ui, report))
        + f'<h3 id="history" class="quality-history">{ui.label("adoption")}</h3>'
        + ui.note("adoption_note")
        + _details(ui, "team_adoption_details", _adoption_comparison(ui, report["adoption"]))
    )
