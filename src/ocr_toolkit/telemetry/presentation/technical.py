"""Technical delivery, cost coverage and actionable MR references."""

import html
from typing import Any

from .calendar import activity_calendar
from .chart import bars, trend
from .markup import ReportMarkup


def _details(self: ReportMarkup, rows: list[dict[str, Any]]) -> str:
    groups: dict[int, tuple[str, list[list[str]]]] = {}
    for row in rows:
        mr = html.escape(str(row["mr"]))
        url = row["url"]
        identity = (
            f'<a href="{html.escape(url, quote=True)}" rel="noreferrer">!{mr}</a>'
            if url
            else f"!{mr}"
        )
        _, entries = groups.setdefault(row["project_id"], (row["project"], []))
        entries.append(
            [
                identity,
                *[
                    self.scalar(row[key], field=key)
                    for key in (
                        "state",
                        "opened",
                        "draft",
                        "attempts",
                        "reviewed_revisions",
                        "delivered",
                        "successful_ci_jobs",
                        "latest_outcome",
                        "open_bot_discussion",
                        "inactivity_since",
                        "inactive_days",
                    )
                ],
            ]
        )
    headers = [
        "MR",
        *[
            self.label(key)
            for key in (
                "state",
                "opened",
                "draft",
                "attempts",
                "reviewed_revisions",
                "delivered",
                "successful_ci_jobs",
                "latest_outcome",
                "open_bot_discussion",
                "inactivity_since",
                "inactive_days",
            )
        ],
    ]
    return "".join(
        self.folded(html.escape(project), self.table(headers, values))
        for project, values in groups.values()
    )


def technical_section(
    ui: ReportMarkup, report: dict[str, Any], details: list[dict[str, Any]], *, costs: bool
) -> str:
    delivery, technical = report["delivery"], report["technical"]
    daily, weekly = report["trends"]["daily"], report["trends"]["weekly"]
    ops = ui.cards(
        {
            key: delivery[key]
            for key in ("attempts", "reviewed_revisions", "mrs_with_partial_model_delivery")
        }
    )
    ops += ui.note("delivery_note") + ui.note("calendar_note")
    ops += '<div class="report-grid">'
    ops += trend(ui, "daily_flow", daily, ["opened", "merged", "closed"])
    ops += trend(
        ui, "daily_delivery", daily, ["attempts", "successful_attempts", "delivered_reviews"]
    )
    ops += trend(ui, "daily_results", daily, ["model_results", "results_with_tokens"])
    ops += trend(ui, "daily_tokens", daily, ["tokens"])
    if costs:
        ops += trend(ui, "cost_chart", weekly, ["estimated_usd"])
    ops += "</div>" + activity_calendar(ui, report)
    comparison = report["trends"]["four_week_comparison"]
    if comparison is not None:
        fields = [
            "start",
            "end",
            "attempts",
            "successful_attempts",
            "model_results",
            "results_with_tokens",
            "tokens",
        ]
        if costs:
            fields.extend(("priced_results", "estimated_usd"))
        ops += f"<h3>{ui.label('four_week_comparison')}</h3>" + ui.table(
            [ui.label(key) for key in ("chart_period", *fields)],
            [
                [ui.label(period), *[ui.scalar(stats[field]) for field in fields]]
                for period, stats in comparison.items()
            ],
        )
    ops += ui.breakdown(
        "delivery",
        {
            key: delivery[key]
            for key in (
                "mrs_with_successful_job_and_latest_failed_result",
                "failed_started_attempts",
                "attempt_kinds",
                "statuses",
                "failure_reasons",
                "discussion_snapshot",
                "reaction_snapshot",
            )
        },
    )
    ops += ui.breakdown(
        "technical",
        {
            key: technical[key]
            for key in (
                "model_results",
                "successful_model_results",
                "partial_model_results",
                "clean_model_results",
                "recognized_publication_coverage",
            )
        },
    )
    ops += ui.breakdown("summary", technical["summary"])
    ops += bars(ui, "review_output_matrix", delivery["review_output_matrix"])
    ops += bars(ui, "revision_depth", delivery["revision_depth"])
    ops += ui.cards({"completed_with_open_discussion": delivery["completed_with_open_discussion"]})
    ops += ui.breakdown("pre_model_correlation", delivery["pre_model_correlation"])
    ops += ui.breakdown("field_coverage", technical["field_coverage"])
    ops += ui.breakdown("latency", delivery["latency"])
    for key, values in technical["counts"].items():
        if key in {
            "severity",
            "categories",
            "coverage",
            "tool_calls_by_name",
            "completed_evidence_actions",
        }:
            ops += bars(ui, key, values)
        else:
            ops += ui.breakdown(key, values)
    ops += ui.breakdown("publication_dlp", technical["publication_dlp"])
    ops += f"<h3>{ui.label('models')}</h3>" + ui.value(technical["models"])
    ops += ui.breakdown("source_coverage", report["source_coverage"])
    if details:
        ops += f'<h3 id="details">{ui.label("details")}</h3>' + _details(ui, details)
    ops += ui.folded(ui.label("invariants"), ui.mapping(report["invariants"]))
    return ops
