"""Synthetic developer Results rendering, link safety and privacy contracts."""

from html.parser import HTMLParser
from typing import Any

from ocr_toolkit.telemetry.presentation.markup import ReportMarkup
from ocr_toolkit.telemetry.presentation.results import results_section

_MR_URL = "https://gitlab.example.test/core/widget/-/merge_requests/12"


class _Markup(HTMLParser):
    def __init__(self, source: str) -> None:
        super().__init__()
        self.items: list[dict[str, str | None]] = []
        self.options: dict[str, list[str | None]] = {}
        self.hrefs: list[str | None] = []
        self.select: str | None = None
        self.feed(source)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if "data-res-item" in attributes:
            self.items.append(attributes)
        if tag == "a":
            self.hrefs.append(attributes.get("href"))
        elif tag == "select" and (name := attributes.get("name")):
            self.select = name
            self.options[name] = []
        elif tag == "option" and self.select:
            self.options[self.select].append(attributes.get("value"))

    def handle_endtag(self, tag: str) -> None:
        if tag == "select":
            self.select = None


def _finding(note_id: int, **overrides: Any) -> dict[str, Any]:
    return {
        "note_id": note_id,
        "severity": "medium",
        "category": "bug",
        "resolved": False,
        "author_reply": True,
        "positive": None,
        "negative": 0,
        "proposals": 2,
        "applied": 1,
        "repeated": True,
        "created_at": "2026-12-01T10:00:00Z",
        "url": f"{_MR_URL}#note_{note_id}",
        **overrides,
    }


def _mr(findings: list[dict[str, Any]], **overrides: Any) -> dict[str, Any]:
    return {
        "project": "core/widget",
        "mr": 12,
        "author": "example-author",
        "state": "opened",
        "draft": False,
        "latest_outcome": "complete_with_warnings",
        "url": _MR_URL,
        "findings": findings,
        **overrides,
    }


def test_results_prioritize_actionable_findings_and_preserve_distinct_signals() -> None:
    ui = ReportMarkup("en", anonymize=False)
    pages = [
        _mr([_finding(1, severity="critical")], state="merged", draft=True),
        _mr(
            [
                _finding(2, severity="critical", resolved=True, positive=1),
                _finding(3, severity="high", category="security"),
                _finding(4, severity=None, resolved=None),
                _finding(5, severity="low", category="test"),
            ],
            needs_recheck=True,
        ),
        _mr([], needs_recheck=None, project="core/unknown-check"),
        _mr([], needs_recheck=False, project="core/no-new-commits"),
    ]
    document = results_section(ui, {}, pages)
    markup = _Markup(document)
    assert ui.label("draft") in document

    assert [row["data-severity"] for row in markup.items] == [
        "high",
        "low",
        "unknown",
        "critical",
        "critical",
    ]
    assert [row["data-status"] for row in markup.items] == [
        "open",
        "open",
        "unknown",
        "resolved",
        "open",
    ]
    assert [href for href in markup.hrefs if href and "#note_" in href] == [
        f"{_MR_URL}#note_{index}" for index in (3, 5, 4, 2, 1)
    ]
    assert markup.options == {
        "project": ["", "core/widget"],
        "author": ["", "@example-author"],
        "mrState": ["", "merged", "opened"],
        "status": ["", "open", "resolved", "unknown"],
        "severity": ["", "critical", "high", "low", "unknown"],
        "category": ["", "security", "bug", "test"],
        "outcome": ["", "complete_with_warnings"],
    }
    assert all("hidden" not in row for row in markup.items)
    for key, observed in [
        ("author_reply", ui.label("yes")),
        ("positive", "1"),
        ("negative", "0"),
        ("applied", "1"),
        ("proposals", "2"),
    ]:
        assert f"<dt>{ui.label(f'res_{key}')}</dt><dd>{observed}</dd>" in document
    assert f"<summary>{ui.label('res_rechecks')} · 1</summary>" in document
    assert "core/unknown-check" not in document and "core/no-new-commits" not in document


def test_results_reject_unsafe_links_and_escape_project_and_metadata() -> None:
    ui = ReportMarkup("en", anonymize=False)
    details = [
        _mr(
            [
                _finding(
                    12,
                    url="https://gitlab.example.test/not-this-mr#note_12",
                    severity='<svg onload="unexpected">',
                )
            ],
            project='core/<input id="hidden">',
            author='"><script>bad author</script>',
            latest_outcome="<script>bad outcome</script>",
        ),
        _mr([_finding(13, url="javascript:alert(1)#note_13")], url="javascript:alert(1)"),
        _mr([_finding(0), _finding(True)]),
    ]
    source = results_section(ui, {}, details)
    markup = _Markup(source)
    assert markup.hrefs == [_MR_URL]
    assert "<input" not in source and "<script" not in source and "<svg" not in source
    assert "javascript:" not in source and "not-this-mr" not in source
    assert markup.items[0]["data-project"] == "core/widget"
    assert markup.items[1]["data-project"] == 'core/<input id="hidden">'
    assert markup.items[1]["data-author"] == markup.items[1]["data-outcome"] == "unknown"


def test_results_anonymous_renders_only_aggregate_groups_even_with_named_details() -> None:
    ui = ReportMarkup("ru", anonymize=True)
    quality = {
        "findings": 5,
        "merge_requests_with_findings": 3,
        "severity_category": {"high": {"bug": 2}, "unknown": {"unknown": 3}},
        "resolution": {"numerator": 1, "denominator": 4},
    }
    report = {
        "quality": quality,
        "projects": [
            {"project": "organization/private", "quality": quality},
            {"project": "Project 01", "quality": quality},
        ],
    }
    source = results_section(ui, report, [_mr([_finding(12)], needs_recheck=True)])
    markup = _Markup(source)
    assert f"<dt>{ui.label('res_observed_open')}</dt><dd>3</dd>" in source
    assert ui.scalar("Project 01", field="project") in source
    assert markup.options == {
        "project": ["", "Project 01"],
        "severity": ["", "high", "unknown"],
        "category": ["", "bug", "unknown"],
    }
    assert not markup.hrefs
    for private_text in (
        "organization/private",
        "core/widget",
        "example-author",
        _MR_URL,
        "#note_12",
        "data-author",
        "data-mr-state",
    ):
        assert private_text not in source

    aggregate_only = results_section(ui, {"quality": quality}, [])
    assert "data-project" not in aggregate_only
    assert len(_Markup(aggregate_only).items) == 2


def test_results_bounds_findings_before_markup_and_keeps_high_priority() -> None:
    ui = ReportMarkup("en", anonymize=False)
    details = [
        _mr([_finding(i, severity="low") for i in range(3, 423)]),
        _mr([_finding(2, severity="critical")], project="core/urgent"),
    ]
    document = results_section(ui, {}, details)
    markup = _Markup(document)

    assert len(markup.items) == 400
    assert len({link for link in markup.hrefs if "#note_" in link}) == 400
    assert markup.items[0]["data-project"] == "core/urgent"
    assert ui.label("res_limit").replace("{limit}", "400") in document
    assert f"{_MR_URL}#note_2" in markup.hrefs


def test_results_older_snapshots_have_no_invented_observations() -> None:
    ui = ReportMarkup("en", anonymize=False)
    document = results_section(ui, {}, [{"mr": 17, "state": "opened"}])
    assert document == ui.note("res_no_findings")
    ui = ReportMarkup("en", anonymize=True)
    anonymous = results_section(ui, {}, [])
    assert f"<dt>{ui.label('res_observed_open')}</dt><dd>—</dd>" in anonymous
    assert not _Markup(anonymous).items


def test_results_surfaces_unfinished_merge_requests_without_finding_rows() -> None:
    ui = ReportMarkup("en", anonymize=False)
    evidence = [
        _mr([], project="example/partial-result", latest_outcome="incomplete", delivered=True),
        _mr([], project="example/failed-result", latest_outcome="provider_failure"),
        _mr([], project="example/rejected", latest_outcome="background_rejected"),
        _mr([], project="example/setup", latest_outcome="setup_pending"),
        _mr([], project="example/pointers", latest_outcome="gitlink_no_reviewable_files"),
        _mr([], project="example/budget", latest_outcome="evidence_budget_exceeded"),
        _mr([], project="example/no-result", latest_outcome=None, attempts=2, delivered=False),
        _mr(
            [],
            project="example/no-observation",
            latest_outcome=None,
            attempts=None,
            delivered=False,
        ),
        _mr(
            [],
            project="example/no-supported-files",
            latest_outcome="no_supported_files",
            attempts=2,
            delivered=False,
        ),
        _mr([], project="example/merged", latest_outcome="incomplete", state="merged"),
    ]
    document = results_section(ui, {}, evidence)
    assert f"<summary>{ui.label('res_unfinished')} · 7</summary>" in document
    assert (
        ui.label("setup_pending") in document
        and ui.label("gitlink_no_reviewable_files") in document
    )
    assert ui.label("background_rejected") in document
    assert ui.label("evidence_budget_exceeded") in document
    assert ui.label("res_no_review_result") in document
    assert ui.label("incomplete") in document and ui.label("provider_failure") in document
    assert all(
        f"example/{name}" in document for name in ("partial-result", "failed-result", "no-result")
    )
    assert all(
        f"example/{name}" not in document
        for name in ("no-observation", "no-supported-files", "merged")
    )
    assert not _Markup(document).items
