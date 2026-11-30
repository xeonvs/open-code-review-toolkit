"""Review delivery and comparable project populations."""

from typing import Any

from .markup import ReportMarkup


def _projects(ui: ReportMarkup, rows: list[dict[str, Any]]) -> str:
    keys = (
        "project",
        "configured_job",
        "merge_requests",
        "mrs_with_attempts",
        "mrs_with_delivered_review",
        "merged_within_14_days",
        "time_to_merge_median",
        "tokens",
    )
    values = [
        [
            ui.scalar(row["project"], field="project")
            + (" · " + ui.label("archive_label") if row["archived"] else "")
            + " · "
            + ui.label(row["access"]),
            ui.scalar(row["configured_job"]),
            ui.scalar(row["merge_requests"]),
            ui.scalar(row["delivery"]["mrs_with_attempts"]),
            ui.scalar(row["delivery"]["mrs_with_delivered_review"]),
            ui.value(row["process"]["merged_within_14_days"]),
            ui.elapsed(row["process"]["calendar_durations"]["opening_to_merge"]["p50_seconds"]),
            ui.scalar(row["technical"]["counts"].get("tokens", {}).get("total")),
        ]
        for row in rows
    ]
    return ui.table([ui.label(key) for key in keys], values)


def _project_coverage(ui: ReportMarkup, projects: list[dict[str, Any]]) -> str:
    entries = []
    for row in projects:
        total = row["merge_requests"]
        delivered = row["delivery"]["mrs_with_delivered_review"]
        width = 100 * delivered / total if total else 0
        entries.append(
            '<div class="distribution"><span>'
            + ui.scalar(row["project"], field="project")
            + (" · " + ui.label(row["access"]) if row["access"] != "complete" else "")
            + '</span><svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">'
            + f'<rect width="{width:.3f}" height="10" rx="1"/></svg>'
            + f"<b>{ui.scalar(delivered)} / {ui.scalar(total)}</b></div>"
        )
    return f"<figure><figcaption>{ui.label('project_coverage_chart')}</figcaption>{''.join(entries)}</figure>"


def overview_section(ui: ReportMarkup, report: dict[str, Any], *, costs: bool) -> str:
    delivery, process = report["delivery"], report["process"]
    adoption, technical = report["adoption"], report["technical"]
    effect = adoption["effect"]
    overview = (
        ui.cards(
            {
                "project_count": report["overview"]["projects"],
                "merge_requests": report["overview"]["merge_requests"],
                "mrs_with_delivered_review": delivery["mrs_with_delivered_review"],
                "merged_within_14_days": process["merged_within_14_days"],
            }
        )
        + ui.note("cohort_note")
        + ui.folded(ui.label("scope"), ui.mapping(report["scope"]))
    )
    overview += f'<p><a href="#project-results">{ui.label("projects")}</a> · <a href="#history">{ui.label("adoption")}</a></p>'
    overview += f'<h3 id="project-results">{ui.label("projects")}</h3>'
    overview += _project_coverage(ui, report["projects"])
    overview += _projects(ui, report["projects"])
    overview += f"<h3>{ui.label('attention')}</h3>" + ui.note("attention_population")
    overview += ui.value(report["attention"])
    if adoption["projects"]:
        overview += ui.note(adoption["conclusion"])
        overview += f"<h3>{ui.label('adoption')}</h3>" + ui.cards(
            {
                "before": effect["before"],
                "after": effect["after"],
                "eligible_projects": adoption["eligible_projects"],
            }
        )
    else:
        overview += ui.note("insufficient_history")
    if costs:
        overview += ui.note("cost_note") + ui.cards(
            {
                "estimated_usd": technical["cost"]["estimated_usd"],
                "pricing_coverage": technical["cost"]["pricing_coverage"],
                "estimated_cost_per_100_priced_successful_results": technical["cost"][
                    "estimated_cost_per_100_priced_successful_results"
                ],
            }
        )
        overview += ui.breakdown("by_source", technical["cost"]["by_source"])

    return overview
