"""Read delivery, errors, duration and source coverage from offline report aggregates."""

import html
from typing import Any

from ocr_toolkit.telemetry.collection.timings import INTERVALS, POST_PHASES

from .calendar import activity_calendar
from .chart import bars, segments, trend
from .markup import ReportMarkup
from .usage import spend_charts, version_charts

STYLE = """
.ops{display:grid;gap:1rem;min-width:0}.ops .panel{min-width:0;margin:0}.ops .duo{row-gap:1rem}
.ops .panel>h3,.ops .panel>figure:first-child>figcaption{margin-top:0}
.ops .panel p{font-size:.92rem}.ops p.muted{margin:.5rem 0 0}
.ops .panel figure{border:0;padding:0}.ops .panel figure+figure{margin-top:1rem}
.ops .panel .legend{margin:.3rem 0 .75rem}.ops .panel .trend svg{height:clamp(6rem,10vw,9rem)}
.ops .s0{color:var(--accent)}.ops .s1{color:var(--good)}.ops .s2{color:var(--warn)}
.ops-usage .s1{color:var(--muted)}
.ops-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,10rem),1fr));
 gap:.65rem;margin:.9rem 0 .75rem}.ops-kpis>div{background:var(--fill);min-width:0;padding:.65rem .75rem;
 border-radius:10px;border-block-start:2px solid var(--line);display:flex;flex-direction:column}
.ops-kpis>div[data-tone=good]{border-color:var(--good)}.ops-kpis>div[data-tone=warn]{border-color:var(--warn)}
.ops-kpis>div[data-tone=bad]{border-color:var(--bad)}.ops-kpis dd{order:-1;margin:0;
 color:var(--ink);font-weight:700;font-size:clamp(1rem,1.6vw,1.4rem);white-space:nowrap;
 font-variant-numeric:tabular-nums}.ops-kpis dt{color:var(--muted);font-size:.82rem;line-height:1.35}
.ops-kpis [data-sort]{font-size:.9em}.ops-kpis+.muted{margin-top:.75rem}
.ops-trend-grid{margin-top:1rem}.ops .ops-trend-grid figure+figure{margin-top:0}
.ops-calendar .level0{fill:var(--fill);stroke:var(--line)}.ops-calendar .level1{fill:#c4d8f4}
.ops-calendar .level2{fill:#8aafe4}.ops-calendar .level3{fill:#487aca}
.ops-calendar .level4{fill:var(--accent)}.ops .activity-grid{margin-top:.65rem}
.ops-pareto{list-style:none;padding:0;margin:.85rem 0 0}.ops-pareto li{margin:.65rem 0}
.ops-pareto-label{display:flex;justify-content:space-between;align-items:baseline;gap:.45rem 1rem;
 flex-wrap:wrap;font-size:.86rem}.ops-pareto-label code{display:block;color:var(--muted);font-size:.76rem;
 overflow-wrap:anywhere}.ops-pareto-count{font-variant-numeric:tabular-nums}.ops-track{
 display:block;width:100%;height:.38rem;background:var(--fill);border-radius:1rem;margin-top:.32rem}
.ops-track path{stroke:var(--bad);stroke-width:1;stroke-linecap:round}
.ops-track path.ops-unknown{stroke:var(--muted)}.ops-track path.ops-warning{stroke:var(--warn)}
.ops-latency .ops-track path{stroke:var(--accent)}
.ops-latency .ops-track circle{fill:var(--accent)}.ops-latency{margin-top:.9rem}
.ops-latency-row{border-top:1px solid var(--line);padding:.6rem 0}.ops-latency-row:first-child{border:0}
.ops-latency-label,.ops-latency-values{display:flex;align-items:baseline;justify-content:space-between;
 gap:.25rem .75rem;flex-wrap:wrap}.ops-latency-values{margin-top:.35rem;color:var(--muted);font-size:.82rem}
.ops-latency-label small{color:var(--muted);font-size:.8rem}
.ops-source-table td:nth-child(1){min-width:7rem}.ops-source-table td:nth-child(n+2){text-align:right}
.ops-source-table th:nth-child(n+2){text-align:right}.ops .ops-folds details{background:transparent}
.ops .ops-technical-bars .distribution{grid-template-columns:minmax(5rem,1fr) minmax(2rem,2fr) auto}
.ops .ops-technical-bars .distribution svg{background:var(--fill)}
.ops .ops-technical-bars .distribution rect{fill:var(--accent)}
.ops-stage-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,12rem),1fr));
 gap:.5rem 1rem;margin:.6rem 0 1rem;padding:0;list-style:none;font-size:.86rem}
.ops-stage-list span{white-space:nowrap}.ops-stage-list b{display:block}
.ops-cost-total{font-weight:730;font-size:clamp(1.7rem,4vw,2.7rem);white-space:nowrap}
.cost-columns{display:block;width:100%;height:8rem;border-bottom:1px solid var(--line)}
.cost-models{display:flex;flex-wrap:wrap;gap:.45rem 1rem;margin:.5rem 0 1rem;font-size:.83rem}
.swatch{display:inline-block;width:.7rem;height:.7rem;margin-inline-end:.3rem;
 background:var(--segment);border-radius:.13rem}
"""


def _panel(ui: ReportMarkup, title: str, body: str, *, kind: str = "") -> str:
    classes = f"panel {kind}" if kind else "panel"
    return f'<div class="{classes}"><h3>{ui.label(title)}</h3>{body}</div>'


def _cards(ui: ReportMarkup, values: dict[str, Any], *, tones: dict[str, str] | None = None) -> str:
    tones = tones or {}
    entries = "".join(
        f'<div data-tone="{tones.get(key, "neutral")}">'
        f"<dt>{ui.label(key)}</dt><dd>{ui.value(value, field=key)}</dd></div>"
        for key, value in values.items()
    )
    return f'<dl class="ops-kpis">{entries}</dl>'


def _known_count(value: int, observed: bool) -> int | None:
    return value if value or observed else None


def _complete(source: dict[str, int]) -> bool:
    return bool(source.get("complete")) and not (source.get("partial") or source.get("unavailable"))


def _projects_complete(report: dict[str, Any]) -> bool:
    return all(project.get("access") == "complete" for project in report["projects"])


def _observed_sources(report: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Missing projects can have no MR rows to flag the gap in source counts."""
    sources: dict[str, dict[str, int]] = report["source_coverage"]
    return sources if _projects_complete(report) else {}


def _activity_totals(ui: ReportMarkup, report: dict[str, Any]) -> str:
    delivery, technical, sources = (
        report["delivery"],
        report["technical"],
        _observed_sources(report),
    )
    job_history = _complete(sources.get("pipelines", {}))
    publication_history = _complete(sources.get("discussions", {}))
    jobs = _cards(
        ui,
        {
            "ops_attempts": _known_count(delivery["attempts"], job_history),
            "ops_started_attempts": _known_count(
                delivery["started_attempts"],
                job_history
                and delivery["started_field_coverage"]["numerator"] == delivery["attempts"],
            ),
            "ops_successful_jobs": _known_count(
                delivery["gitlab_successful_attempts"], job_history
            ),
        },
        tones={"ops_successful_jobs": "good"},
    ) + ui.note("ops_jobs_note")
    failed = sum(
        technical["summary"].get(f"outcomes.{outcome}", 0)
        for outcome in ("failed", "failed_result", "provider_failure", "review_rejected")
    )
    publications = _cards(
        ui,
        {
            "mrs_with_delivered_review": _known_count(
                delivery["mrs_with_delivered_review"], publication_history
            ),
            "ops_complete_results": _known_count(
                technical["successful_model_results"], publication_history
            ),
            "partial_model_results": _known_count(
                technical["partial_model_results"], publication_history
            ),
            "ops_failure_publications": _known_count(failed, publication_history),
        },
        tones={
            "ops_complete_results": "good",
            "partial_model_results": "warn",
            "ops_failure_publications": "bad",
        },
    ) + ui.note("ops_publication_note")
    return (
        '<div class="duo">'
        + _panel(ui, "ops_ci_jobs", jobs)
        + _panel(ui, "ops_review_publications", publications)
        + "</div>"
    )


def _ranked(ui: ReportMarkup, title: str, counts: dict[str, int], *, warning: bool = False) -> str:
    ranked = sorted(
        ((key, count) for key, count in counts.items() if count > 0),
        key=lambda item: (-item[1], item[0]),
    )
    heading = f"<h4>{ui.label(title)}</h4>"
    if not ranked:
        return heading + ui.note("no_data")
    total = sum(count for _, count in ranked)
    high = ranked[0][1]
    running = 0
    items = []
    for key, count in ranked:
        running += count
        label = f"ops_code_{key}"
        code = ui.scalar(key)
        name = (
            f"{ui.label(label)}<code>{code}</code>"
            if label in ui.labels
            else f"<code>{code}</code>"
        )
        tone = ""
        if key in {"unknown", "unknown_failure"}:
            tone = ' class="ops-unknown"'
        elif warning or key in {"cancelled", "rate-or-spending-limit", "overloaded"}:
            tone = ' class="ops-warning"'
        items.append(
            f'<li><div class="ops-pareto-label"><span>{name}</span>'
            f'<strong class="ops-pareto-count">{ui.scalar(count)} · '
            f"{ui.label('ops_cumulative')} {running / total:.0%}</strong></div>"
            '<svg class="ops-track" viewBox="0 0 100 1" preserveAspectRatio="none" aria-hidden="true">'
            f'<path{tone} d="M0,.5 H{count / high * 100:.2f}"/></svg></li>'
        )
    return f'{heading}<ol class="ops-pareto">{"".join(items)}</ol>'


def _errors(ui: ReportMarkup, delivery: dict[str, Any], technical: dict[str, Any]) -> str:
    summary = technical["summary"]
    by_source = []
    for field in ("provider_failure_reason", "status_type", "review_rejection"):
        values = {
            key.removeprefix(field + "."): count
            for key, count in summary.items()
            if key.startswith(field + ".")
        }
        if values:
            by_source.append(_ranked(ui, field, values))
    refusal = technical["approval_refusals"]
    return (
        _cards(ui, {"ops_job_error_rate": delivery["failed_started_attempts"]})
        + ui.note("ops_job_errors_note")
        + _ranked(ui, "failure_reasons", delivery["failure_reasons"])
        + ui.folded(ui.label("ops_publication_errors"), "".join(by_source) or ui.note("no_data"))
        + _cards(ui, {"approval_primary_reason_coverage": refusal["primary_reason_coverage"]})
        + _ranked(ui, "approval_refusals_by_primary_reason", refusal["by_primary_reason"])
    )


def _elapsed(ui: ReportMarkup, seconds: float | None) -> str:
    if seconds is None or seconds >= 60:
        return ui.elapsed(seconds)
    return f"{ui.scalar(seconds)} {ui.label('ops_seconds')}"


def _shown_latency(delivery: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in delivery["latency"].items() if key != "queue"}


def _latency(ui: ReportMarkup, delivery: dict[str, Any]) -> str:
    stats = _shown_latency(delivery)
    ceiling = max((value["p90_seconds"] or 0 for value in stats.values()), default=0) or 1
    entries = []
    for key, value in stats.items():
        cohort = "successful_attempts" if key in {"execution", "pipeline_to_result"} else "attempts"
        median, high = value["p50_seconds"], value["p90_seconds"]
        graphic = ""
        if median is not None and high is not None:
            left, right = 1 + 98 * median / ceiling, 1 + 98 * high / ceiling
            graphic = (
                '<svg class="ops-track" viewBox="0 0 100 1" preserveAspectRatio="none" aria-hidden="true">'
                f'<path d="M{left:.2f},.5 H{right:.2f}"/>'
                f'<circle cx="{left:.2f}" cy=".5" r=".65"/></svg>'
            )
        entries.append(
            '<div class="ops-latency-row"><div class="ops-latency-label">'
            f"<strong>{ui.label(key)}</strong><small>{ui.label('ops_known_timings')} "
            f"{ui.scalar(value['count'])} / {ui.scalar(delivery[cohort])}</small></div>"
            + graphic
            + '<div class="ops-latency-values">'
            f"<span>{ui.label('ops_median')} {_elapsed(ui, median)}</span>"
            f"<span>{ui.label('ops_p90')} {_elapsed(ui, high)}</span></div></div>"
        )
    return ui.note("ops_latency_note") + f'<div class="ops-latency">{"".join(entries)}</div>'


def _stage_timings(
    ui: ReportMarkup, title: str, keys: tuple[str, ...], durations: dict[str, Any]
) -> str:
    """Draw known median durations and list every segment's observed percentiles."""
    medians = [durations.get(key, {}).get("p50_seconds") for key in keys]
    labels = [ui.label(key) for key in keys]
    entries = []
    for key, label in zip(keys, labels, strict=True):
        data = durations.get(key, {})
        values = " · ".join(
            f"{ui.label(name)} {_elapsed(ui, data.get(field))}"
            for name, field in (("ops_median", "p50_seconds"), ("ops_p90", "p90_seconds"))
        )
        entries.append(f"<li><b>{label}</b>{values}</li>")
    return (
        f"<figure><figcaption>{ui.label(title)}</figcaption>"
        + segments(medians, labels)
        + f'<ul class="ops-stage-list">{"".join(entries)}</ul></figure>'
    )


def _job_timings(ui: ReportMarkup, timings: dict[str, Any]) -> str:
    """Display exclusive stages separately from waits and overlapping diagnostics."""
    population = timings["coverage"]["denominator"]
    return (
        ui.note("ops_job_timings_note")
        + _cards(
            ui,
            {
                "ops_job_timing_coverage": timings["coverage"],
                **{
                    key: timings[key]
                    for key in ("first_timing", "since_first_timing")
                    if key in timings
                },
            },
        )
        + _stage_timings(
            ui, "job_stage_medians", (*INTERVALS.values(), "post_total"), timings["durations"]
        )
        + _stage_timings(
            ui,
            "posting_stage_medians",
            tuple("post_" + key for key in POST_PHASES),
            timings["durations"],
        )
        + ui.note("stage_medians_note")
        + ui.folded(
            ui.label("job_timing_details"),
            ui.table(
                [
                    ui.label(key)
                    for key in ("ops_job_interval", "ops_known_timings", "ops_median", "ops_p90")
                ],
                [
                    [
                        ui.label(key),
                        f"{ui.scalar(values['count'])} / {ui.scalar(population)}",
                        _elapsed(ui, values["p50_seconds"]),
                        _elapsed(ui, values["p90_seconds"]),
                    ]
                    for key, values in timings["durations"].items()
                ],
            ),
        )
    )


def _review_spend(ui: ReportMarkup, groups: list[dict[str, Any]]) -> str:
    if not groups:
        return ""
    return _panel(
        ui,
        "ops_review_spend",
        ui.note("ops_review_spend_note")
        + ui.table(
            [
                ui.label(key)
                for key in (
                    "ops_spend_outcome",
                    "ops_spend_reason",
                    "attempts",
                    "ops_spend_attempts_with_tokens",
                    "tokens",
                )
            ],
            [
                [
                    ui.label("ops_spend_" + group["outcome"]),
                    ui.label("ops_spend_" + group["reason"]),
                    ui.scalar(group["attempts"]),
                    ui.scalar(group["attempts_with_tokens"]),
                    ui.scalar(group["tokens"]),
                ]
                for group in groups
            ],
        ),
        kind="ops-review-spend",
    )


def _calendar_series(
    periods: list[dict[str, Any]], fields: tuple[str, ...], source: dict[str, int]
) -> list[dict[str, Any]]:
    if _complete(source):
        return periods
    # An empty bucket says nothing about an incompletely observed source.
    return [
        {**period, **{field: period.get(field) or None for field in fields}} for period in periods
    ]


def _weekly(ui: ReportMarkup, report: dict[str, Any], *, costs: bool) -> str:
    trends, source = report["trends"], _observed_sources(report)
    if not trends["review_dates_complete"]:
        source = {**source, "discussions": {}}
    weekly, daily = trends["weekly"], trends["daily"]
    jobs = ("attempts", "ops_successful_jobs", "ops_calendar_job_errors")
    publications = ("publications", "delivered_reviews")
    job_periods = [
        {
            **week,
            "ops_successful_jobs": week["gitlab_successful_attempts"],
            "ops_calendar_job_errors": week["failed_attempts"],
        }
        for week in weekly
    ]
    weekly_jobs = _calendar_series(job_periods, jobs, source.get("pipelines", {}))
    weekly_publications = _calendar_series(weekly, publications, source.get("discussions", {}))
    charts = (
        '<div class="duo ops-trend-grid">'
        + trend(ui, "ops_weekly_jobs", weekly_jobs, jobs)
        + trend(ui, "ops_weekly_publications", weekly_publications, publications)
        + "</div>"
    )
    daily_jobs = ("attempts", "gitlab_successful_attempts", "delivered_reviews")
    daily_counts = ("model_results", "results_with_tokens")
    daily_delivery = _calendar_series(
        _calendar_series(daily, daily_jobs[:2], source.get("pipelines", {})),
        daily_jobs[2:],
        source.get("discussions", {}),
    )
    daily_results = _calendar_series(daily, daily_counts, source.get("discussions", {}))
    history = (
        '<div class="duo ops-trend-grid">'
        + trend(ui, "daily_flow", daily, ["opened", "merged", "closed"])
        + trend(ui, "daily_delivery", daily_delivery, daily_jobs)
        + trend(ui, "daily_results", daily_results, daily_counts)
        + trend(ui, "daily_tokens", daily, ["tokens"])
        + "</div>"
    )
    if (comparison := trends["four_week_comparison"]) is not None:
        fields = [
            "start",
            "end",
            "attempts",
            "gitlab_successful_attempts",
            "model_results",
            "results_with_tokens",
            "tokens",
        ]
        if costs:
            fields.extend(("priced_results", "estimated_usd"))
        comparison_rows = _calendar_series(
            _calendar_series(
                list(comparison.values()), daily_jobs[:2], source.get("pipelines", {})
            ),
            (*daily_counts, "priced_results") if costs else daily_counts,
            source.get("discussions", {}),
        )
        history += f"<h4>{ui.label('four_week_comparison')}</h4>" + ui.table(
            [ui.label(key) for key in ("chart_period", *fields)],
            [
                [ui.label(period), *[ui.scalar(stats[field]) for field in fields]]
                for period, stats in zip(comparison, comparison_rows, strict=True)
            ],
        )
    return ui.note("ops_event_window") + charts + ui.folded(ui.label("ops_more_trends"), history)


def _usage(ui: ReportMarkup, technical: dict[str, Any], weekly: list[dict[str, Any]]) -> str:
    return (
        _cards(ui, {"ops_review_tokens": technical["counts"].get("tokens", {}).get("total")})
        + ui.note("ops_review_usage_note")
        + '<div class="ops-trend-grid">'
        + trend(ui, "token_chart", weekly, ["tokens"])
        + "</div>"
        + ui.folded(ui.label("tokens"), ui.mapping(technical["counts"].get("tokens", {})))
        + ui.folded(ui.label("models"), ui.value(technical["models"]))
    )


def _cache_effect(ui: ReportMarkup, effect: dict[str, Any]) -> str:
    """Show the matched subset beside its coverage, separate from total spend."""

    title = f"<h4>{ui.label('cache_effect')}</h4>"
    if not effect["cache_coverage"]["numerator"]:
        return title + ui.note("cache_no_data")
    return title + ui.mapping(effect) + ui.note("cache_effect_note")


def _cost(
    ui: ReportMarkup,
    cost: dict[str, Any],
    details: list[dict[str, Any]],
    scope: dict[str, Any],
) -> str:
    """Keep pricing coverage and large examples available beneath the comparison."""
    candidates = [
        (amount, date, row) for row in details for amount, date in row.get("priced_reviews", ())
    ]
    top = sorted(
        candidates, key=lambda item: (-item[0], item[2]["project"], item[2]["mr"], str(item[1]))
    )[:10]
    entries = []
    for amount, date, row in top:
        identity = ui.scalar(f"{row['project']} !{row['mr']}")
        if row["url"]:
            identity = (
                f'<a href="{html.escape(row["url"], quote=True)}" rel="noreferrer">{identity}</a>'
            )
        entries.append([identity, ui.scalar(date), ui.money(amount)])
    ranking = (
        ui.folded(
            ui.label("highest_spend"),
            ui.table([ui.label(key) for key in ("ops_mr", "date", "estimated_usd")], entries),
        )
        if entries
        else ""
    )
    hint = (
        ui.note("assume_hint").format(count=ui.scalar(cost["assumable_results"]))
        if cost["assumable_results"]
        else ""
    )
    coverage = cost["pricing_coverage"]
    explanation = ui.label("cost_summary").format(
        priced=ui.scalar(coverage["numerator"]),
        total=ui.scalar(coverage["denominator"]),
        unknown=ui.scalar(cost["cache_unknown"]),
    )
    return (
        f'<strong class="ops-cost-total">{ui.money(cost["estimated_usd"])}</strong>'
        f'<p class="muted">{explanation} {ui.price_capture(scope)}</p>'
        + hint
        + _cache_effect(ui, cost["cache_effect"])
        + spend_charts(ui, cost["comparison"])
        + ui.folded(
            ui.label("ops_cost_details"),
            ui.note("cost_note")
            + ui.mapping(
                {
                    key: value
                    for key, value in cost.items()
                    if key not in {"comparison", "cache_effect"}
                }
            ),
        )
        + ranking
    )


def _analysis(ui: ReportMarkup, analysis: dict[str, Any], *, projects_complete: bool) -> str:
    observed = projects_complete and _complete(analysis["sources"])
    weekly_observed = observed and analysis["date_coverage"]["numerator"] == analysis["messages"]
    counts = {
        f"ops_analysis_{outcome}": _known_count(count, observed)
        for outcome, count in analysis["outcomes"].items()
    }
    fields = ["week_start", "messages", *analysis["outcomes"], "tokens"]
    weekly = analysis["weekly"]
    table = (
        ui.table(
            [ui.label(key) for key in fields],
            [
                [
                    ui.scalar(row["week_start"]),
                    ui.scalar(row["messages"]),
                    *[
                        ui.scalar(_known_count(row["outcomes"].get(key, 0), weekly_observed))
                        for key in fields[2:-1]
                    ],
                    ui.scalar(row.get("tokens")),
                ]
                for row in weekly
            ],
        )
        if weekly
        else ui.note("no_data")
    )
    evidence = ui.mapping(
        {
            "source_coverage": analysis["source_coverage"],
            "usage_coverage": analysis["token_coverage"],
            "ops_analysis_reason_coverage": analysis["reason_coverage"],
            "ops_analysis_date_coverage": analysis["date_coverage"],
            "sources": analysis["sources"],
        }
    )
    return (
        ui.note("ops_analysis_note")
        + _cards(
            ui,
            {
                "ops_analysis_messages": _known_count(analysis["messages"], observed),
                **counts,
                "ops_analysis_tokens": analysis["tokens"],
            },
            tones={
                "ops_analysis_complete": "good",
                "ops_analysis_partial": "warn",
                "ops_analysis_failed": "bad",
            },
        )
        + ui.folded(ui.label("ops_analysis_observation"), evidence)
        + ui.folded(ui.label("ops_analysis_weekly"), table)
        + ui.folded(
            ui.label("ops_analysis_reasons"),
            _ranked(ui, "reasons", analysis["reasons"], warning=True),
        )
    )


def _tools(ui: ReportMarkup, technical: dict[str, Any]) -> str:
    counts, fields = technical["counts"], technical["field_coverage"]
    return (
        _cards(
            ui,
            {
                "ops_ocr_calls": technical["summary"].get("tool_calls"),
                "ops_mcp_calls": counts.get("mcp", {}).get("calls"),
                "ops_dlp_coverage": fields["publication_filter"],
                "ops_dlp_omitted_comments": technical["publication_dlp"]
                .get("omitted", {})
                .get("comments"),
            },
            tones={"ops_dlp_omitted_comments": "warn"},
        )
        + '<div class="ops-technical-bars ops-trend-grid">'
        + bars(ui, "tool_calls_by_name", counts.get("tool_calls_by_name", {}))
        + "</div>"
        + ui.folded(ui.label("publication_dlp"), ui.mapping(technical["publication_dlp"]))
        + ui.folded(
            ui.label("ops_tool_evidence"),
            ui.mapping(
                {
                    "tool_call_distribution": technical["tool_call_distribution"],
                    **{
                        name: values
                        for name, values in counts.items()
                        if name.startswith(("mcp", "federation", "completed_evidence_actions"))
                    },
                }
            ),
        )
    )


def _sources(ui: ReportMarkup, sources: dict[str, dict[str, int]]) -> str:
    fields = ("complete", "partial", "unavailable")
    table = (
        ui.table(
            [ui.label(key) for key in ("ops_source", *fields)],
            [
                [
                    ui.label(source),
                    *[ui.scalar(states.get(field, 0) if states else None) for field in fields],
                ]
                for source, states in sources.items()
            ],
        )
        if sources
        else ui.note("no_data")
    )
    return ui.note("ops_source_note") + f'<div class="ops-source-table">{table}</div>'


def _details(ui: ReportMarkup, rows: list[dict[str, Any]]) -> str:
    groups: dict[int, tuple[str, list[list[str]]]] = {}
    fields = (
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
    for row in rows:
        mr = html.escape(str(row["mr"]))
        url = row["url"]
        identity = (
            f'<a href="{html.escape(url, quote=True)}" rel="noreferrer">!{mr}</a>'
            if url
            else f"!{mr}"
        )
        _, entries = groups.setdefault(row["project_id"], (row["project"], []))
        entries.append([identity, *[ui.scalar(row[key], field=key) for key in fields]])
    headers = [ui.label("ops_mr"), *[ui.label(key) for key in fields]]
    return "".join(
        ui.folded(html.escape(project), ui.table(headers, values))
        for project, values in groups.values()
    )


def _technical_details(ui: ReportMarkup, report: dict[str, Any]) -> str:
    technical, delivery = report["technical"], report["delivery"]
    delivery_counts = {
        key: delivery[key]
        for key in (
            "mrs_with_successful_job_and_latest_failed_result",
            "mrs_with_partial_model_delivery",
            "reviewed_revisions",
            "failed_created_attempts",
            "failed_started_attempts",
            "attempt_kinds",
            "statuses",
            "latest_observed_outcomes",
            "discussion_snapshot",
            "reaction_snapshot",
            "completed_with_open_discussion",
            "pre_model_correlation",
        )
    }
    folded = {
        "delivery": ui.mapping(delivery_counts)
        + '<div class="ops-technical-bars ops-trend-grid duo">'
        + bars(ui, "review_output_matrix", delivery["review_output_matrix"])
        + bars(ui, "revision_depth", delivery["revision_depth"])
        + "</div>",
        "ops_result_evidence": ui.mapping(
            {
                **{
                    key: technical[key]
                    for key in (
                        "model_results",
                        "successful_model_results",
                        "partial_model_results",
                        "clean_model_results",
                        "recognized_publication_coverage",
                    )
                },
                "summary": technical["summary"],
                **technical["counts"],
            }
        ),
        "field_coverage": ui.mapping(technical["field_coverage"]),
        "latency": ui.mapping(_shown_latency(delivery)),
        "invariants": ui.mapping(report["invariants"]),
    }
    return "".join(ui.folded(ui.label(title), body) for title, body in folded.items())


def technical_section(
    ui: ReportMarkup, report: dict[str, Any], details: list[dict[str, Any]], *, costs: bool
) -> str:
    """Render operations and usage panels, omitting all pricing when disabled."""

    delivery, technical = report["delivery"], report["technical"]
    weekly = report["trends"]["weekly"]
    history = technical["counts"].get("gitlab_history")
    history_panel = (
        _panel(ui, "gitlab_history", _cards(ui, history) + ui.note("history_note"))
        if history
        else ""
    )
    resources = _panel(ui, "ops_review_usage", _usage(ui, technical, weekly), kind="ops-usage")
    if costs:
        resources = (
            '<div class="duo">'
            + resources
            + _panel(ui, "ops_review_cost", _cost(ui, technical["cost"], details, report["scope"]))
            + "</div>"
        )
    diagnostics = _technical_details(ui, report)
    if details:
        diagnostics += f'<h3 id="details">{ui.label("details")}</h3>' + _details(ui, details)
    return (
        '<div class="ops">'
        + ui.note("cohort_note")
        + _activity_totals(ui, report)
        + '<div class="duo">'
        + _panel(ui, "ops_errors", _errors(ui, delivery, technical))
        + _panel(ui, "ops_latency", _latency(ui, delivery))
        + "</div>"
        + _panel(
            ui,
            "ops_job_timings",
            _job_timings(ui, delivery["job_timings"]),
            kind="ops-trace-timings",
        )
        + _review_spend(ui, delivery["review_spend"])
        + _panel(ui, "ops_weekly", _weekly(ui, report, costs=costs))
        + '<div class="panel ops-calendar">'
        + activity_calendar(ui, report)
        + "</div>"
        + history_panel
        + resources
        + _panel(
            ui,
            "version_usage",
            version_charts(
                ui, report["version_usage"], technical.get("cost", {}).get("comparison", {})
            ),
        )
        + _panel(
            ui,
            "ops_analysis",
            _analysis(
                ui,
                report["analysis"],
                projects_complete=_projects_complete(report),
            ),
        )
        + '<div class="duo">'
        + _panel(ui, "ops_tooling", _tools(ui, technical))
        + _panel(ui, "source_coverage", _sources(ui, report["source_coverage"]))
        + "</div>"
        + _panel(ui, "ops_diagnostics", diagnostics, kind="ops-folds")
        + "</div>"
    )
