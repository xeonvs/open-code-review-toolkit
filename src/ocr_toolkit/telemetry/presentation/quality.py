"""Render observable team signals with direct paths to named review results."""

from html import escape
from typing import Any
from urllib.parse import urlencode

from ocr_toolkit.reporting.metadata import OCR_FINDING_CATEGORY_ORDER, OCR_FINDING_SEVERITY_ORDER
from ocr_toolkit.telemetry.metrics.common import count, data
from ocr_toolkit.telemetry.metrics.insights import VERDICTS

from .chart import bars, trend
from .markup import ReportMarkup
from .results import MAX_RESULT_ROWS

STYLE = """
.quality-grid{margin-bottom:1rem}
.quality-panel{min-width:0;margin-bottom:1rem}
.quality-grid>.quality-panel{margin-bottom:0}
.quality-panel figure{margin:.75rem 0 0}
.quality-panel h3{margin-bottom:.55rem}
.quality-panel p{margin-block:.5rem .85rem}
.table-wrap.quality-matrix :is(td,th){white-space:nowrap;min-width:0;font-size:.81rem}
.quality-matrix table{border-collapse:separate;border-spacing:.18rem}
.quality-matrix th,.quality-matrix td{padding:.33rem;border:0;vertical-align:middle}
.quality-matrix thead th{padding:0;background:transparent;text-align:center}
.quality-matrix thead th:first-child{text-align:left}
.quality-matrix tbody th{width:auto}
.quality-matrix td{text-align:center;border-radius:.35rem;background:transparent;padding:0}
.quality-matrix td>span,.quality-matrix td>a{display:block;padding:.36rem .18rem}
.quality-matrix td>a{text-decoration:none;font-weight:650;color:inherit;border-radius:inherit}
.quality-matrix td>a:focus-visible,.quality-matrix td>a:hover{
  outline:2px solid var(--accent);outline-offset:-2px;text-decoration:underline}
:root{--critical:#b42336;--high:#d9730d;--medium:#2256b8;--low:#7a8797}
.quality-matrix td[data-level]{background:color-mix(in srgb,var(--severity) var(--heat),white);
 color:#101923;border-bottom:3px solid var(--severity)}
.quality-matrix td[data-level=unknown]{background:transparent;border:1px dashed var(--low)}
.quality-signals{margin:.5rem 0;font-size:.92rem}
.quality-signals>div{display:grid;grid-template-columns:1fr auto;gap:.6rem;
  padding:.42rem 0;border-bottom:1px solid var(--line);align-items:baseline}
.quality-signals dd{margin:0;text-align:right;font-weight:650;font-variant-numeric:tabular-nums}
.quality-panel .s0{--severity:var(--critical)}.quality-panel .s1{--severity:var(--high)}
.quality-panel .s2{--severity:var(--medium)}.quality-panel .s3{--severity:var(--low)}
.quality-panel .s4{--severity:var(--low)}
.quality-panel .series{color:var(--severity)}
.quality-panel .legend span{color:var(--ink)}
.quality-panel .legend span:before,.res-tags>.res-badge:first-child:before{
 content:"";display:inline-block;width:.7em;height:.7em;margin-inline-end:.4em;
 border-radius:50%;background:var(--severity)}
.quality-panel .legend .s4:before,.res-finding[data-severity=unknown] .res-badge:first-child:before{
 background:none;border:1px dashed var(--low)}
.quality-panel .series.s4{stroke-dasharray:12 4}
.quality-labels{display:flex;flex-wrap:wrap;gap:.35rem .85rem;margin:.75rem 0;padding:0;list-style:none}
.quality-labels li{border:1px solid var(--line);padding:.25rem .4rem;border-radius:.35rem;font-size:.85rem}
.quality-labels b{margin-inline-end:.28rem}
.quality-projects td:first-child{min-width:11ch}
@media (max-width:560px){
  .quality-matrix th,.quality-matrix td{font-size:.78rem}
  .quality-matrix table{border-spacing:.1rem}
}
"""

_SEVERITIES = (*OCR_FINDING_SEVERITY_ORDER, "unknown")
_CATEGORIES = (*OCR_FINDING_CATEGORY_ORDER, "unknown")
RATING_SHARES = ("fully_confirmed_rating", "at_least_partly_confirmed_rating", "disputed_rating")
_MERGE_BANDS = ("same_day", "days_1_3", "days_4_7", "days_8_14", "days_15_plus")


def _link(**filters: str) -> str:
    return escape("#results?" + urlencode(filters), quote=True)


def _panel(ui: ReportMarkup, title: str, content: str, *, extra_class: str = "") -> str:
    return (
        f'<div class="panel quality-panel {extra_class}"><h3>{ui.label(title)}</h3>{content}</div>'
    )


def _matrix_count(matrix: dict[str, Any], severity: str, category: str) -> int:
    return count(data(matrix.get(severity)).get(category)) or 0


def _heatmap(ui: ReportMarkup, quality: dict[str, Any], *, link_results: bool) -> str:
    matrix = data(quality.get("severity_category"))
    peak = max(_matrix_count(matrix, level, kind) for level in _SEVERITIES for kind in _CATEGORIES)
    if not peak:
        return ui.note("team_no_findings")
    severities = list(OCR_FINDING_SEVERITY_ORDER)
    if any(_matrix_count(matrix, "unknown", kind) for kind in _CATEGORIES):
        severities.append("unknown")
    categories = [
        kind
        for kind in _CATEGORIES
        if any(_matrix_count(matrix, level, kind) for level in severities)
    ]
    headings = "".join(f'<th scope="col">{ui.label(level)}</th>' for level in severities)
    matrix_rows = []
    for kind in categories:
        cells = []
        for level in severities:
            total = _matrix_count(matrix, level, kind)
            intensity = 10 + 42 * (total / peak) ** 0.5
            heat = (
                f' data-level="{level}" style="--severity:var(--{level});--heat:{intensity:.2f}%"'
                if total
                else ""
            )
            content = ui.scalar(total)
            if total and link_results:
                target = _link(severity=level, category=kind)
                label = ui.label("team_cell_link").format(
                    category=ui.label(kind), severity=ui.label(level), count=content
                )
                cell = f'<a href="{target}" aria-label="{label}">{content}</a>'
            else:
                cell = f"<span>{content}</span>"
            cells.append(f"<td{heat}>{cell}</td>")
        matrix_rows.append(f'<tr><th scope="row">{ui.label(kind)}</th>{"".join(cells)}</tr>')
    table = (
        '<div class="table-wrap quality-matrix"><table>'
        f'<thead><tr><th scope="col">{ui.label("team_category")}</th>{headings}</tr></thead>'
        f"<tbody>{''.join(matrix_rows)}</tbody></table></div>"
    )
    note = ui.label("team_matrix_note").format(count=ui.scalar(quality["findings"]))
    return f'<p class="muted">{note}</p>' + table


def _outcomes(
    ui: ReportMarkup,
    quality: dict[str, Any],
    title: str,
    heading: str,
    groups: dict[str, Any],
    order: tuple[str, ...],
) -> str:
    columns = ["brief_rated", *RATING_SHARES]
    show_legacy = quality["verdicts"]["legacy_mixed"]
    if show_legacy:
        columns.append("team_rating_legacy_mixed")
    columns.append("team_proposal_application")
    rows = []
    for key in order:
        if (group := groups.get(key)) is not None:
            row = [
                ui.label(key),
                ui.value(group["rated_coverage"]),
                *(ui.value(group[rate]) for rate in RATING_SHARES),
            ]
            if show_legacy:
                row.append(ui.scalar(group["verdicts"]["legacy_mixed"]))
            row.append(ui.value(group["proposal_application"]))
            rows.append(row)
    table = ui.table([ui.label(key) for key in (heading, *columns)], rows)
    return ui.folded(ui.label(title), table)


def _signals(ui: ReportMarkup, quality: dict[str, Any]) -> str:
    if not quality.get("findings"):
        return ui.note("team_no_findings")
    rating_counts = quality["verdicts"]
    ratings = "".join(
        f"<li><b>{ui.scalar(rating_counts.get(key))}</b>{ui.label('team_rating_' + key)}</li>"
        for key in VERDICTS
        if key != "legacy_mixed" or rating_counts[key]
    )
    signals = {
        **{key: quality[key] for key in RATING_SHARES},
        "team_rating_observation_coverage": quality.get("rating_observation_coverage"),
        "team_proposal_application": quality.get("proposal_application"),
        "team_author_reply": quality.get("author_reply"),
        "team_resolution": quality.get("resolution"),
        "team_repeated": quality.get("repeated"),
    }
    descriptions = "".join(
        f"<div><dt>{ui.label(key)}</dt><dd>{ui.value(value)}</dd></div>"
        for key, value in signals.items()
    )
    coverage = ui.mapping(
        {
            "team_source_coverage": quality.get("source_coverage"),
            "team_rating_coverage": quality.get("rated_coverage"),
            "team_proposals_observed": quality.get("proposals_observed"),
            "team_proposal_outcome_coverage": quality.get("proposal_outcome_coverage"),
        }
    )
    rated = quality["rated_coverage"]["numerator"]
    feedback = (
        f'<ul class="quality-labels" aria-label="{ui.label("team_rating_counts")}">{ratings}</ul>'
        + ui.note("team_rating_method")
        if rated
        else ui.note("no_ratings" if rating_counts.get("unrated") else "no_rating_data")
    )
    if rating_counts["legacy_mixed"]:
        feedback += ui.note("team_rating_lower_bounds")
    if not quality["proposal_application"]["denominator"]:
        if quality["proposals_observed"]:
            feedback += ui.note("no_suggestion_results")
        if not rated:
            feedback += ui.note("quality_insufficient")
    return (
        feedback
        + f'<dl class="quality-signals">{descriptions}</dl>'
        + ui.note("team_signals_note")
        + ui.folded(ui.label("coverage"), coverage)
    )


def _weekly_severity(ui: ReportMarkup, report: dict[str, Any], quality: dict[str, Any]) -> str:
    observations = {row["week_start"]: row for row in quality.get("weekly", [])}
    if not observations:
        return ui.note("team_no_weekly")
    weeks = sorted(observations.keys() | {row["week_start"] for row in report["trends"]["weekly"]})
    complete = {row["week_start"]: row["complete_week"] for row in report["trends"]["weekly"]}
    values = []
    for week in weeks:
        matrix = data(observations.get(week, {}).get("severity_category"))
        values.append(
            {
                "week_start": week,
                "complete_week": complete.get(week),
                **{
                    level: sum(_matrix_count(matrix, level, kind) for kind in _CATEGORIES)
                    if matrix
                    else None
                    for level in _SEVERITIES
                },
            }
        )
    levels = _SEVERITIES if any(row["unknown"] for row in values) else OCR_FINDING_SEVERITY_ORDER
    return ui.note("team_weekly_note") + trend(ui, "team_weekly_chart", values, levels)


def _time_to_merge(ui: ReportMarkup, process: dict[str, Any]) -> str:
    bands = process["time_to_merge_bands"]
    if not bands:
        return ui.note("no_data")
    note = ui.label("team_time_to_merge_note").format(count=ui.scalar(sum(bands.values())))
    ranges = {f"team_merge_{key}": bands.get(key, 0) for key in _MERGE_BANDS}
    return f'<p class="muted">{note}</p>' + bars(ui, "team_time_to_merge_chart", ranges)


def _project_row(ui: ReportMarkup, project: dict[str, Any], *, link_results: bool) -> list[str]:
    label = ui.scalar(project["project"], field="project")
    if link_results and data(project.get("quality")).get("findings"):
        label = f'<a href="{_link(project=project["project"])}">{label}</a>'
    quality = data(project.get("quality"))
    return [
        label,
        ui.scalar(project["merge_requests"]),
        ui.value(quality.get("findings")),
        ui.value(quality.get("source_coverage")),
        ui.value(quality.get("rating_observation_coverage")),
        ui.value(quality.get("proposal_application")),
        ui.value(quality.get("repeated")),
    ]


def _projects(ui: ReportMarkup, report: dict[str, Any], *, link_results: bool) -> str:
    if not report["projects"]:
        return ui.note("no_data")
    headings = (
        "project",
        "merge_requests",
        "team_observed_findings",
        "team_source_coverage",
        "team_rating_observation_coverage",
        "team_proposal_application",
        "team_repeated",
    )
    return ui.table(
        [ui.label(key) for key in headings],
        [_project_row(ui, row, link_results=link_results) for row in report["projects"]],
    )


def quality_panels(ui: ReportMarkup, report: dict[str, Any]) -> str:
    quality = data(report.get("quality"))
    truncated = (count(quality.get("findings")) or 0) > MAX_RESULT_ROWS
    link_results = not ui.anonymous and not truncated
    hint = ui.note("team_truncated") if truncated and not ui.anonymous else ""
    breakdowns = ""
    if quality.get("findings") and (
        quality["rated_coverage"]["numerator"] or quality["proposal_application"]["denominator"]
    ):
        breakdowns = _outcomes(
            ui,
            quality,
            "team_category_outcomes",
            "team_category",
            quality["by_category"],
            _CATEGORIES,
        ) + _outcomes(
            ui, quality, "team_severity_outcomes", "severity", quality["by_severity"], _SEVERITIES
        )
    return (
        hint
        + '<div class="duo quality-grid">'
        + _panel(ui, "team_finding_mix", _heatmap(ui, quality, link_results=link_results))
        + _panel(ui, "team_feedback", _signals(ui, quality))
        + "</div>"
        + breakdowns
        + '<div class="duo quality-grid">'
        + _panel(ui, "team_weekly", _weekly_severity(ui, report, quality))
        + _panel(ui, "team_time_to_merge", _time_to_merge(ui, report["process"]))
        + "</div>"
        + _panel(
            ui,
            "team_projects",
            _projects(ui, report, link_results=link_results),
            extra_class="quality-projects",
        )
    )
