"""Review delivery and comparable project populations."""

from math import ceil
from typing import Any

from .chart import trend
from .markup import ReportMarkup
from .quality import RATING_SHARES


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


def _time(ui: ReportMarkup, seconds: float | None) -> str:
    if seconds is None:
        return "—"
    if 0 < seconds < 60:
        return ui.label("brief_mins")
    if seconds >= 86400:
        days, hours = divmod(int(seconds // 3600), 24)
        return f"{days} {ui.label('unit_days')}" + (
            f" {hours} {ui.label('unit_hours')}" if hours else ""
        )
    return ui.elapsed(seconds)


def _headline(ui: ReportMarkup, report: dict[str, Any]) -> str:
    comparison = report["adoption"]
    effect = comparison["effect"]
    state = comparison["conclusion"]
    bars = ""
    if not report["overview"]["merge_requests"]:
        title, note = "brief_empty", ui.label("brief_empty_note")
    elif not comparison["projects"]:
        title, note = "brief_insufficient_history", ui.label("brief_history")
    else:
        delta = effect["pooled_delta"]
        unstable = any(
            delta * other <= 0 and other != delta
            for other in (
                effect["project_equal_delta"],
                *[v["pooled_delta"] for v in effect["leave_one_project_out"]],
            )
        )
        title = "brief_" + state
        note = ui.label("brief_cohorts").format(
            projects=ui.scalar(comparison["eligible_projects"]),
        )
        if unstable:
            note += " " + ui.label("brief_directions") + "."
        bars = f'<div class="summary-bars"><b>{ui.label("brief_comparison")}</b>'
        for phase, label in (("before", "brief_old"), ("after", "brief_new")):
            rate = effect[phase]
            bars += (
                f'<div class="summary-rate"><span>{ui.label(label)}</span>'
                f"<strong>{ui.value(rate)}</strong></div>"
                f'<span class="rail" aria-hidden="true"><i style="width:{rate["value"]:.3%}"></i></span>'
            )
        bars += "</div>"
    return (
        f'<div class="brief"><div><div class="eyebrow">{ui.label("report_summary")}</div>'
        f"<h2>{ui.label(title)}</h2><p>{note}</p></div>{bars}</div>"
    )


def _highlights(ui: ReportMarkup, report: dict[str, Any], costs: bool) -> str:
    delivery = report["delivery"]
    n, total = delivery["mrs_with_delivered_review"], report["overview"]["merge_requests"]
    application = report["quality"]["proposal_application"]
    timing = report["process"]["calendar_durations"]["opening_to_merge"]
    points = [
        (
            "brief_coverage",
            f"{n / total:.0%}" if total else "—",
            ui.label("brief_fraction").format(n=ui.scalar(n), total=ui.scalar(total))
            if total
            else ui.label("brief_unavailable"),
        ),
        (
            "brief_applied",
            ui.scalar(application["numerator"]) if application["denominator"] else "—",
            ui.label("brief_edits").format(n=ui.scalar(application["denominator"]))
            if application["denominator"]
            else ui.label("brief_no_edits"),
        ),
        (
            "brief_time",
            _time(ui, timing["p50_seconds"]),
            ui.label("brief_half").format(n=ui.scalar(timing["count"]))
            if timing["count"]
            else ui.label("brief_no_time"),
        ),
    ]
    if costs:
        cost = report["technical"]["cost"]
        priced = cost["pricing_coverage"]
        coverage = (
            ui.label("brief_price").format(
                n=ui.scalar(priced["numerator"]),
                total=ui.scalar(priced["denominator"]),
                missing=ui.scalar(cost["cache_unknown"]),
                unpriced=ui.scalar(cost["unpriced_results"]),
            )
            if priced["numerator"]
            else ui.label("brief_unknown_price")
        )
        points.append(
            (
                "brief_cost",
                ui.money(cost["estimated_usd"]),
                coverage + " " + ui.price_capture(report["scope"]),
            )
        )
    return (
        '<dl class="highlights">'
        + "".join(
            f"<div><dt>{ui.label(key)}</dt><dd>{value}</dd><dd>{note}</dd></div>"
            for key, value, note in points
        )
        + "</dl>"
    )


def _preview(ui: ReportMarkup, items: list[str]) -> str:
    visible = "".join(items[:6])
    if len(items) <= 6:
        return visible
    label = ui.label("brief_extra").format(n=ui.scalar(len(items) - 6))
    return (
        visible
        + ui.folded(label, "".join(items[6:]))
        + f'<small class="print-only">{label}</small>'
    )


def _reach(ui: ReportMarkup, projects: list[dict[str, Any]]) -> str:
    covered = sum(bool(p["delivery"]["mrs_with_delivered_review"]) for p in projects)
    labels = ui.label("brief_part").format(n=covered, total=len(projects))
    items = []
    for p in sorted(projects, key=lambda row: -row["merge_requests"]):
        size = p["merge_requests"]
        n = p["delivery"]["mrs_with_delivered_review"]
        marker = (
            f'<span class="rail"><i style="width:{n / size:.3%}"></i></span>'
            if size
            else "<span>—</span>"
        )
        name = ui.scalar(p["project"], field="project")
        if p["access"] != "complete":
            name += f" · {ui.label(p['access'])}"
        items.append(
            f'<div class="reach"><span>{name}</span>{marker}<b>{ui.scalar(n)} / {ui.scalar(size)}</b></div>'
        )
    return (
        f'<article class="panel"><h3>{ui.label("brief_reach")}</h3>'
        f'<p class="muted">{ui.label("brief_projects")} · {labels}</p>'
        + _preview(ui, items)
        + ui.note("brief_project_caption")
        + "</article>"
    )


def _attention(ui: ReportMarkup, report: dict[str, Any]) -> str:
    d = report["delivery"]
    threads = d["completed_with_open_discussion"]
    stalled = sum(
        row["merge_requests"]
        for row in report["attention"]
        if row["population"] == "attention_ready"
    )
    facts = [
        ("brief_partial", ui.scalar(d["mrs_with_partial_model_delivery"])),
        ("brief_threads", ui.scalar(threads["numerator"]) if threads["denominator"] else "—"),
        (
            "brief_wait",
            ui.scalar(stalled)
            if stalled or not report["process"]["open_inactivity"].get("unknown")
            else "—",
        ),
    ]
    return (
        f'<article class="panel focus"><h3>{ui.label("brief_attention")}</h3>'
        + "".join(
            f'<div class="fact"><span>{ui.label(key)}</span><b>{value}</b></div>'
            for key, value in facts
        )
        + f'<a class="jump" href="#results">{ui.label("brief_check")} →</a></article>'
    )


def _comparison(ui: ReportMarkup, report: dict[str, Any]) -> str:
    rows = report["adoption"]["projects"]
    if not rows:
        return ""
    items = []
    for row in rows:
        a, b = (row[phase]["merged_within_14_days"]["value"] for phase in ("before", "after"))
        first, last = (
            _time(ui, row[phase]["calendar_durations"]["opening_to_merge"]["p50_seconds"])
            for phase in ("before", "after")
        )
        items.append(
            f'<div class="pair"><div><b>{ui.scalar(row["project"], field="project")}</b>'
            f"<small>{ui.label('brief_volume').format(n=ui.scalar(row['sample_per_period']))}</small></div>"
            f'<div class="paired"><span>{a:.1%}</span>'
            f'<div class="rail" aria-hidden="true"><i style="left:{min(a, b):.3%};width:{abs(b - a):.3%}"></i>'
            f'<em style="left:{a:.3%}"></em><strong style="left:{b:.3%}"></strong></div>'
            f'<b>{b:.1%}</b></div><div data-caption="{ui.label("brief_speed")}">{first} → {last}</div></div>'
        )
    legend = f"○ {ui.label('brief_old')}　● {ui.label('brief_new')}"
    return (
        f'<article class="panel comparison"><h3>{ui.label("brief_business")}</h3>'
        f'<div class="pair captions"><span>{legend}</span><b>{ui.label("brief_comparison")}</b>'
        f"<b>{ui.label('brief_speed')}</b></div>"
        + _preview(ui, items)
        + ui.note("brief_comparison_note")
        + f'<a class="jump" href="#history">{ui.label("brief_limits")} →</a></article>'
    )


def _feedback(ui: ReportMarkup, report: dict[str, Any]) -> str:
    q = report["quality"]
    rows = [
        ("brief_proposals", q["proposal_application"]),
        ("brief_rated", q["rated_coverage"]),
        *((key, q[key]) for key in RATING_SHARES),
        ("brief_response", report["process"]["interaction_scenarios"]["author_action_with_output"]),
    ]
    legacy = q["verdicts"]["legacy_mixed"]
    if legacy:
        rows.insert(-1, ("team_rating_legacy_mixed", legacy))
    return (
        f'<article class="panel"><h3>{ui.label("brief_impact")}</h3>'
        + "".join(
            f'<div class="fact"><span>{ui.label(label)}</span><b>{ui.value(rate)}</b></div>'
            for label, rate in rows
        )
        + ui.note(
            "brief_disclaimer"
            if q["rating_observation_coverage"]["numerator"]
            else "brief_no_feedback"
        )
        + (ui.note("team_rating_lower_bounds") if legacy else "")
        + f'<a class="jump" href="#process">{ui.label("brief_go_quality")} →</a></article>'
    )


def _spend(ui: ReportMarkup, report: dict[str, Any]) -> str:
    costs = report["quality"]["cost"]
    weekly = report["trends"]["weekly"]
    scale = ceil(max((row.get("estimated_usd") or 0 for row in weekly), default=0)) or 1
    units = (
        ("per_successful_result", "brief_unit"),
        ("per_change", "brief_change"),
        ("failed_result_spend", "brief_failed"),
    )
    sources = ui.note("brief_source") + "".join(
        ui.breakdown(title, costs[key]["by_source"]) for key, title in units
    )
    return (
        '<article class="panel spend">'
        + trend(ui, "brief_price_detail", weekly, ["estimated_usd"], ceiling=scale)
        + "".join(
            f'<div class="fact"><span>{ui.label(title)}</span><b>{ui.money(costs[key]["estimated_usd"])}</b></div>'
            for key, title in units
        )
        + ui.note("brief_spend_caption")
        + ui.folded(ui.label("brief_pricing"), sources + ui.note("brief_unlinked"))
        + "</article>"
    )


def overview_section(ui: ReportMarkup, report: dict[str, Any], *, costs: bool) -> str:
    method = (
        ui.note("brief_observed")
        + ui.note("brief_scope")
        + ui.note("cohort_note")
        + ui.mapping(
            {key: value for key, value in report["scope"].items() if key != "prices_at_status"}
        )
    )
    if costs:
        method += ui.note("cost_note") + ui.breakdown(
            "by_source", report["technical"]["cost"]["by_source"]
        )
    return (
        '<div class="panel lead">'
        + _headline(ui, report)
        + _highlights(ui, report, costs)
        + "</div>"
        + '<div class="duo">'
        + _reach(ui, report["projects"])
        + _attention(ui, report)
        + "</div>"
        + _comparison(ui, report)
        + (
            '<div class="duo">' + _feedback(ui, report) + _spend(ui, report) + "</div>"
            if costs
            else _feedback(ui, report)
        )
        + ui.folded(
            ui.label("brief_details"),
            _projects(ui, report["projects"]) + ui.value(report["attention"]),
        )
        + ui.folded(ui.label("brief_basis"), method)
    )
