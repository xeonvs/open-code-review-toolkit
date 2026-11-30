"""Render a self-contained, localized telemetry report and its aggregate JSON."""

from typing import Any

from ocr_toolkit.telemetry.metrics import aggregate_report

from .interactions import SCRIPT, STYLE
from .markup import REPORT_CSS, ReportMarkup
from .sections import report_sections


def build_report(
    snapshot: dict[str, Any],
    *,
    anonymize: bool,
    costs: bool,
    lang: str,
) -> tuple[str, dict[str, Any]]:
    """Render solely from the normalized snapshot with no subprocess or network I/O."""

    ui = ReportMarkup(lang, anonymize=anonymize)
    participant_names: dict[str, str] = {}
    report, details = aggregate_report(
        snapshot, anonymize=anonymize, costs=costs, participant_names=participant_names
    )
    process = report["process"]
    named_participants = [
        {**row, "person": participant_names.get(row["person"], row["person"])}
        for row in process["participants"]
    ]
    panels = report_sections(
        ui,
        {**report, "process": {**process, "participants": named_participants}},
        details,
        costs=costs,
    )
    navigation = "".join(f'<a href="#{key}">{ui.label(key)}</a>' for key in panels)
    scope = report["scope"]
    span = ui.scalar(scope["start"]) + " \u2013 " + ui.scalar(scope["end"])
    privacy = ui.note("privacy_note") if anonymize else ""
    document = (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{ui.label('title')}</title><style>{REPORT_CSS}{STYLE}</style></head><body><main>"
        f'<header><h1>{ui.label("title")}</h1><p class="muted">{span}</p>{privacy}</header><nav>{navigation}</nav>'
        + "".join(ui.panel(key, body) for key, body in panels.items())
        + f"<footer>{ui.note('method_note')}</footer></main><script>{SCRIPT}</script></body></html>\n"
    )
    return document, report
