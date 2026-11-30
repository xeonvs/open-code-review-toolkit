"""Accessible offline SVG trends with shared coordinates and explicit missing observations."""

import html
import json
from collections.abc import Sequence
from typing import Any

from .markup import ReportMarkup


def trend(
    ui: ReportMarkup,
    title: str,
    periods: list[dict[str, Any]],
    fields: Sequence[str],
    *,
    ceiling: float | None = None,
) -> str:
    labels = [ui.label(field) for field in fields]
    dates = [row.get("date") or row["week_start"] for row in periods]
    values = [[row.get(field) for row in periods] for field in fields]
    known = [v for series in values for v in series if isinstance(v, (int, float))]
    if not known:
        return f"<figure><figcaption>{ui.label(title)}</figcaption>{ui.note('no_data')}</figure>"
    ceiling = ceiling or max(known) or 1
    width, height = 640, 150
    paths = []
    for index, series in enumerate(values):
        segments = []
        previous = False
        for ordinal, value in enumerate(series):
            if value is None:
                previous = False
                continue
            x = ordinal * width / max(1, len(periods) - 1)
            y = height - height * value / ceiling
            segments.append(f"{'L' if previous else 'M'}{x:.2f},{y:.2f}")
            if not previous:
                segments.append("l0.01,0")
            previous = True
        paths.append(f'<path class="series s{index}" d="{" ".join(segments)}"/>')
    legend = " · ".join(f'<span class="s{i}">{label}</span>' for i, label in enumerate(labels))
    points = html.escape(json.dumps([dates, values], separators=(",", ":")), quote=True)
    table = ui.table(
        [ui.label("date"), *labels],
        [
            [ui.scalar(day), *[ui.scalar(series[i]) for series in values]]
            for i, day in enumerate(dates)
        ],
    )
    return (
        f'<figure class="trend" data-points="{points}"><figcaption>{ui.label(title)}</figcaption>'
        f'<p class="legend">{legend}</p><small>{ui.scalar(ceiling)}</small>'
        f'<svg tabindex="0" role="img" data-plot-width="{width}" aria-label="{ui.label(title)}" viewBox="-2 -3 644 156" preserveAspectRatio="none">'
        + "".join(paths)
        + '</svg><div class="limits"><span>0</span>'
        + f"<time>{ui.scalar(dates[0])}</time><time>{ui.scalar(dates[-1])}</time></div>"
        + '<output aria-live="polite" hidden></output>'
        + ui.folded(ui.label("chart_data"), table)
        + "</figure>"
    )


def bars(ui: ReportMarkup, title: str, values: dict[str, int]) -> str:
    """Show the full distribution, with counts readable without interaction."""
    if not values:
        return f"<h3>{ui.label(title)}</h3>" + ui.note("no_data")
    high = max(max(values.values()), 1)
    body = "".join(
        f'<div class="distribution"><span>{ui.label(key)}</span>'
        f'<svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">'
        f'<rect width="{100 * value / high:.3f}" height="10" rx="1"/></svg>'
        f"<b>{ui.scalar(value)}</b></div>"
        for key, value in values.items()
    )
    return f"<figure><figcaption>{ui.label(title)}</figcaption>{body}</figure>"
