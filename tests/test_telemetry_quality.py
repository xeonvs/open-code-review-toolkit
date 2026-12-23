"""Check the team report's populations, links and historical fallback."""

import json
from html.parser import HTMLParser
from urllib.parse import parse_qs

import pytest

from ocr_toolkit.telemetry.metrics import aggregate_report
from ocr_toolkit.telemetry.metrics.common import ratio
from ocr_toolkit.telemetry.presentation.markup import ReportMarkup
from ocr_toolkit.telemetry.presentation.workflow import workflow_section

_PROJECT = "synthetic/team & partner<qa>"


class _Markup(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.links = []
        self.ids = []
        self.trends = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a":
            self.links.append(values["href"])
        if "id" in values:
            self.ids.append(values["id"])
        if "data-points" in values:
            self.trends.append(json.loads(values["data-points"]))


def _snapshot():
    return {
        "scope": {
            "host": "gitlab.example.test",
            "start": "2026-03-02",
            "end": "2026-03-31",
            "updated_at": "2026-04-01T10:00:00Z",
        },
        "projects": [{"id": 1, "path": _PROJECT}],
        "records": [
            {
                "project_id": 1,
                "iid": 101,
                "created_at": "2026-03-02T10:00:00Z",
                "merged_at": "2026-03-08T10:00:00Z",
                "state": "merged",
                "completeness": {"findings": "complete"},
                "findings": [
                    {
                        "note_id": 789,
                        "severity": "high",
                        "category": "bug",
                        "negative": 2,
                        "positive": 0,
                        "proposals": 2,
                        "applied": 1,
                        "resolved": True,
                        "author_reply": False,
                        "repeated": False,
                        "created_at": "2026-03-03T11:00:00Z",
                    },
                    {
                        "note_id": 790,
                        "severity": "high",
                        "category": "bug",
                        "negative": 1,
                        "positive": 1,
                        "proposals": 1,
                        "applied": None,
                        "author_reply": True,
                        "repeated": True,
                        "created_at": "2026-03-16T11:00:00Z",
                    },
                    {"note_id": 791, "created_at": "2026-03-17T11:00:00Z"},
                ],
            }
        ],
    }


def _quality_html(snapshot, lang="en", *, anonymize=False):
    ui = ReportMarkup(lang, anonymize=anonymize)
    report, _ = aggregate_report(snapshot, anonymize=anonymize, costs=False)
    return workflow_section(ui, report), report


def test_team_signals_link_observed_cells_and_projects_and_keep_population_specific_rates():
    rendered, report = _quality_html(_snapshot())
    quality = report["quality"]
    assert quality["severity_category"] == {"high": {"bug": 2}, "unknown": {"unknown": 1}}
    assert quality["proposal_application"] == ratio(1, 2)
    assert quality["proposal_outcome_coverage"] == ratio(2, 3)
    assert quality["ratings"] == {
        "positive": 0,
        "negative": 1,
        "mixed": 1,
        "unrated": 0,
        "unknown": 1,
    }
    parsed = _Markup(rendered)
    filters = [
        parse_qs(link.split("?", 1)[1]) for link in parsed.links if link.startswith("#results?")
    ]
    assert filters == [
        {"severity": ["high"], "category": ["bug"]},
        {"severity": ["unknown"], "category": ["unknown"]},
        {"project": [_PROJECT]},
    ]
    assert parsed.ids.count("history") == 1
    assert "synthetic/team &amp; partner&lt;qa&gt;" in rendered
    assert "50.0% (1/2)" in rendered
    assert "66.7% (2/3)" in rendered
    assert "4\u20137 days" in rendered
    merge_note = ReportMarkup("en", anonymize=False).label("team_time_to_merge_note")
    assert merge_note.format(count="1") in rendered
    weeks, counts = parsed.trends[0]
    assert weeks[:3] == ["2026-03-02", "2026-03-09", "2026-03-16"]
    assert counts[1][:3] == [1, None, 1]
    assert counts[-1][:3] == [0, None, 1]


def test_anonymous_russian_team_view_keeps_aggregates_without_drill_down_identifiers():
    source = _snapshot()
    english, en_report = _quality_html(source, anonymize=True)
    russian, ru_report = _quality_html(source, lang="ru", anonymize=True)
    assert not _Markup(english).links
    assert not _Markup(russian).links
    assert "Находки по критичности и категориям" in russian
    assert "Только отрицательная" in russian
    assert "Проект 01" in russian
    assert en_report == ru_report
    for private in (_PROJECT, "synthetic/team", "partner", "#results?", "#note_", "789"):
        assert private not in english + russian


@pytest.mark.parametrize("with_aggregate_quality", [True, False])
def test_legacy_snapshot_without_finding_data_preserves_workflow(with_aggregate_quality):
    snapshot = _snapshot()
    old_record = snapshot["records"][0]
    old_record.pop("findings")
    old_record.pop("completeness")
    ui = ReportMarkup("en", anonymize=False)
    report, _ = aggregate_report(snapshot, anonymize=False, costs=False)
    assert report["quality"]["source_coverage"] == ratio(0, 1)
    if not with_aggregate_quality:
        report.pop("quality")
        report["projects"][0].pop("quality")
    rendered = workflow_section(ui, report)
    assert "No individual findings observed." in rendered
    assert "No dated findings observed in this period." in rendered
    assert "4\u20137 days" in rendered
    assert "Review and merge timeline" in rendered
    assert "Review activity and revisions" in rendered
    assert not any("severity=" in link for link in _Markup(rendered).links)


def test_empty_project_population_has_no_drill_down_or_merge_distribution():
    source = _snapshot()
    source["projects"] = []
    source["records"] = []
    rendered, report = _quality_html(source)
    assert report["process"]["time_to_merge_bands"] == {}
    assert report["projects"] == []
    assert not _Markup(rendered).links
    merge_note = ReportMarkup("en", anonymize=False).label("team_time_to_merge_note")
    assert merge_note.format(count="0") not in rendered


def test_adoption_sensitivity_preserves_project_rows_inside_details():
    ui = ReportMarkup("en", anonymize=False)
    report, _ = aggregate_report(_snapshot(), anonymize=False, costs=False)
    period = {"merged_within_14_days": ratio(5, 10)}
    report["adoption"]["projects"] = [
        {
            "project": "team/balanced",
            "adoption_at": "2026-03-10T09:00:00+00:00",
            "sample_per_period": 10,
            "before": period,
            "after": period,
        }
    ]
    report["adoption"]["effect"]["leave_one_project_out"] = [
        {"project": "team/sensitivity", "pooled_delta": 0.125}
    ]

    rendered = workflow_section(ui, report)
    assert "team/balanced" in rendered
    details = rendered.split("<summary>Sensitivity to change size and project mix</summary>", 1)[1]
    assert "team/sensitivity" in details and ">12.5 pp<" in details


def test_no_dead_links_for_truncated_or_empty_worklists():
    source = _snapshot()
    item = source["records"][0]["findings"][0]
    source["records"][0]["findings"] = [{**item, "note_id": n + 1} for n in range(401)]
    rendered, _ = _quality_html(source)
    assert ReportMarkup("en", anonymize=False).label("team_truncated") in rendered
    assert "#results?" not in rendered
    source["records"][0]["findings"] = []
    assert "#results?" not in _quality_html(source)[0]
