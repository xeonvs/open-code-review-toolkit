"""Build the three reader-facing sections in navigation order."""

from typing import Any

from .markup import ReportMarkup
from .overview import overview_section
from .technical import technical_section
from .workflow import workflow_section


def report_sections(
    ui: ReportMarkup, report: dict[str, Any], details: list[dict[str, Any]], *, costs: bool
) -> dict[str, str]:
    return {
        "overview": overview_section(ui, report, costs=costs),
        "process": workflow_section(ui, report),
        "technical": technical_section(ui, report, details, costs=costs),
    }
