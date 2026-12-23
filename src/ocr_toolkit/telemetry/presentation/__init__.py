"""Render a self-contained, localized telemetry report and its aggregate JSON."""

from typing import Any

from ocr_toolkit.telemetry.metrics import aggregate_report

from . import assessment, layout, results, technical, workflow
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
    scope = report["scope"]
    span = ui.scalar(scope["start"]) + " \u2013 " + ui.scalar(scope["end"])
    captured = ui.scalar((scope["captured_at"] or "")[:16].replace("T", " "))
    privacy = ui.note("privacy_note") if anonymize else ""
    if "quiet_after" in scope:
        privacy += ui.note("quiet_warning").format(
            days=ui.scalar(scope["quiet_after"]), count=ui.scalar(scope["quiet_kept"])
        )
    styles = REPORT_CSS + STYLE + layout.STYLE + workflow.STYLE + technical.STYLE + results.STYLE
    scripts = SCRIPT + layout.SCRIPT + results.SCRIPT
    if not anonymize:
        styles += assessment.STYLE
        scripts += assessment.SCRIPT
    sections = "".join(
        f'<section id="{key}" aria-label="{ui.label("nav_" + key)}">'
        + ("" if key == "overview" else f"<h2>{ui.label('nav_' + key)}</h2>")
        + body
        + "</section>"
        for key, body in panels.items()
    )
    document = (
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{ui.label('title')}</title><style>{styles}</style></head><body><main>"
        + layout.navigation(ui, panels, span, captured)
        + privacy
        + sections
        + f"<footer>{ui.note('method_note')}</footer></main><script>{scripts}</script></body></html>\n"
    )
    return document, report
