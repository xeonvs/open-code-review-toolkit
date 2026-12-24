"""Accessible offline SVG trends with shared coordinates and explicit missing observations."""

import html
import json
from collections.abc import Sequence
from math import ceil, log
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
    """Render a keyboard-readable trend with gaps and a shaded partial period."""
    labels = [ui.label(field) for field in fields]
    units = [
        "usd"
        if field.endswith("_usd")
        else "seconds"
        if field == "opening_to_completion_median" or field.endswith("_seconds")
        else "number"
        for field in fields
    ]
    dates = [row.get("date") or row["week_start"] for row in periods]
    shown_dates = [
        day + (" · " + ui.label("partial_week") if row.get("complete_week") is False else "")
        for day, row in zip(dates, periods, strict=True)
    ]
    values = [[row.get(field) for row in periods] for field in fields]
    known = [v for series in values for v in series if isinstance(v, (int, float))]
    if not known:
        return f"<figure><figcaption>{ui.label(title)}</figcaption>{ui.note('no_data')}</figure>"
    ceiling = ceiling or max(known) or 1
    width, height = 640, 150
    step = width / max(1, len(periods) - 1)
    partial = []
    for index, row in enumerate(periods):
        if row.get("complete_week") is False:
            left = max(0, index * step - step / 2)
            right = min(width, index * step + step / 2)
            partial.append(
                f'<rect class="partial-period" x="{left:.2f}" width="{right - left:.2f}" '
                f'height="{height}"/>'
            )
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
            [
                ui.scalar(day),
                *[
                    ui.scalar(series[i], field=field)
                    for field, series in zip(fields, values, strict=True)
                ],
            ]
            for i, day in enumerate(shown_dates)
        ],
    )
    interval = max(1, ceil(len(dates) / 28))
    ticks = []
    for index, day in enumerate(dates):
        endpoint = index in {0, len(dates) - 1}
        if not endpoint and index % interval:
            continue
        classes = []
        if not endpoint and index % (interval * 2):
            classes.append("extra-tick")
        if not endpoint and index % (interval * 4):
            classes.append("mobile-extra-tick")
        ticks.append(
            f'<time class="{" ".join(classes)}" '
            f'style="left:{100 * index / max(1, len(dates) - 1):.2f}%" '
            f'datetime="{ui.scalar(day)}" title="{ui.scalar(day)}">{ui.scalar(day[5:])}</time>'
        )
    return (
        f'<figure class="trend" data-points="{points}"><figcaption>{ui.label(title)}</figcaption>'
        f'<p class="legend" data-units="{html.escape(json.dumps(units), quote=True)}">{legend}</p><small>{ui.scalar(ceiling, field=fields[0])}</small>'
        f'<svg tabindex="0" role="img" data-plot-width="{width}" aria-label="{ui.label(title)}" viewBox="-2 -3 644 156" preserveAspectRatio="none">'
        + "".join(partial + paths)
        + f'</svg><small class="origin">0</small><div class="trend-ticks">{"".join(ticks)}</div>'
        + (ui.note("partial_period_note") if partial else "")
        + '<output aria-live="polite" hidden></output>'
        + ui.folded(ui.label("chart_data"), table)
        + "</figure>"
    )


def segments(values: Sequence[float | None], labels: Sequence[str], *, counts: bool = False) -> str:
    """Draw proportional positive segments with text supplied by the caller."""
    total = sum(value or 0 for value in values)
    if not total:
        return ""
    entries = []
    for index, (value, label) in enumerate(zip(values, labels, strict=True)):
        if value is not None and value > 0:
            width = 100 * value / total
            text = str(int(value)) if counts and width >= 11 else ""
            entries.append(
                f'<span class="segment tone-{index % 8}" style="width:{width:.6f}%" '
                f'title="{label}">{text}</span>'
            )
    return f'<div class="segments" aria-hidden="true">{"".join(entries)}</div>'


def dot_strip(
    points: Sequence[tuple[float, int, str]],
    domain: tuple[float, float],
    *,
    marker: float | None = None,
    logarithmic: bool = False,
) -> str:
    """Draw all values within a shared domain, with a separate position for zero prices."""
    low, high = domain
    axis_left = 48 if logarithmic else 6
    if logarithmic:
        low, high = log(low), log(high)

    def position(value: float) -> float:
        """Map one observation to the inset plot or the explicit zero lane."""
        if logarithmic and value == 0:
            return 6
        axis_value = log(value) if logarithmic else value
        ratio = (axis_value - low) / (high - low) if high > low else 0.5
        return axis_left + (634 - axis_left) * ratio

    marks = []
    for index, (value, tone, label) in enumerate(points):
        x, y = position(value), 9 + index * 7 % 33
        marks.append(
            f'<circle class="plot-mark tone-{tone % 8}" cx="{x:.2f}" cy="{y}" r="2.8">'
            f"<title>{label}</title></circle>"
        )
    line = ""
    if marker is not None:
        x = f"{position(marker):.2f}"
        line = f'<path class="dot-marker" d="M{x} 2V48"/>'
    return (
        '<svg class="dot-strip" aria-hidden="true" viewBox="0 0 640 50" preserveAspectRatio="none">'
        + line
        + "".join(marks)
        + "</svg>"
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
