"""Draw GitLab-style week columns using UTC account-event dates."""

from datetime import date, timedelta
from typing import Any

from ..activity import FIELDS
from .markup import ReportMarkup


def activity_calendar(ui: ReportMarkup, report: dict[str, Any]) -> str:
    days = report["account_activity"]
    title = f"<h3>{ui.label('activity')}</h3>"
    if days is None:
        return title + ui.note("activity_unavailable")
    first = date.fromisoformat(report["scope"]["start"])
    last = date.fromisoformat(report["scope"]["observed_through"][:10])
    if first > last:
        return title + ui.note("no_data")
    maximum = max((sum(counts.values()) for counts in days.values()), default=0)
    cells = []
    months = []
    last_caption_x = -100
    for index in range((last - first).days + 1):
        day = first + timedelta(days=index)
        week, weekday = divmod(index + first.weekday(), 7)
        x, y = 32 + week * 17, 21 + weekday * 17
        if day.day == 1 and months and x - last_caption_x < 34:
            months.pop()
            last_caption_x = -100
        if (day.day == 1 or index == 0) and x - last_caption_x >= 34:
            months.append(f'<text x="{x}" y="14">{day:%m.%y}</text>')
            last_caption_x = x
        counts = days.get(day.isoformat(), {})
        total = sum(counts.values())
        level = (total * 4 + maximum - 1) // maximum if total else 0
        detail = " · ".join(f"{ui.label(field)} {counts.get(field, 0)}" for field in FIELDS)
        label = f"{day.isoformat()} · {ui.label('total')} {total} · {detail}"
        cells.append(
            f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" class="level{level}" '
            f'tabindex="{0 if index == 0 else -1}" aria-label="{label}"><title>{label}</title></rect>'
        )
    width = 75 + ((last - first).days + first.weekday()) // 7 * 17
    weekdays = "".join(
        f'<text x="0" y="{32 + i * 17}">{ui.label(key)}</text>'
        for i, key in ((0, "mon"), (2, "wed"), (4, "fri"))
    )
    svg = (
        f'<svg width="{width}" height="145" role="group" aria-label="{ui.label("activity")}">'
        + weekdays
        + "".join(months + cells)
        + "</svg>"
    )
    return (
        title
        + ui.note("account_scope")
        + '<div class="activity-grid">'
        + svg
        + '</div><output class="activity-readout" aria-live="polite" hidden></output>'
    )
