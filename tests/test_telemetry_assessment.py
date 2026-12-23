"""The private report samples observed populations and binds local judgments."""

import re
from typing import Any

from ocr_toolkit.telemetry.presentation.assessment import assessment_section
from ocr_toolkit.telemetry.presentation.markup import ReportMarkup

_REPORT = {
    "scope": {
        "start": "2026-11-01",
        "end": "2026-11-30",
        "captured_at": "2026-12-01T12:15:01+00:00",
        "anonymized": False,
    }
}
_CANDIDATES = re.compile(r'<li class="assess-row"[^>]*><div><strong>([^<]+)</strong>')
_BINDING = re.compile(r'data-assess-sample="([0-9a-f]{64})"')


def _mr(project: int, mr: int, *, no_findings: Any = None) -> dict[str, Any]:
    return {
        "project_id": project,
        "project": f"example/project-{project}",
        "mr": mr,
        "url": f"https://forge.example/example/project-{project}/-/merge_requests/{mr}",
        "sample_scope": "synthetic-instance-binding",
        "no_findings": no_findings,
        "findings": [],
    }


def _note(row: dict[str, Any], note_id: int, severity: str, category: str) -> dict[str, Any]:
    return {
        "note_id": note_id,
        "severity": severity,
        "category": category,
        "url": f"{row['url']}#note_{note_id}",
    }


def _binding(markup: str) -> str:
    match = _BINDING.search(markup)
    assert match
    return match[1]


def test_sample_is_bounded_stratified_and_repeatable_across_order_and_locales() -> None:
    majority, minority, sparse = (_mr(project, 1) for project in (1, 2, 3))
    strata = (("high", "bug"), ("high", "security"), ("low", "bug"), ("low", "security"))
    majority["findings"] = [
        _note(majority, note_id + index * 100, severity, category)
        for index, (severity, category) in enumerate(strata)
        for note_id in range(1, 33)
    ]
    minority["findings"] = [_note(minority, 2001, "low", "bug")]
    sparse["findings"] = [_note(sparse, 3001, "high", "security")]
    clean = [_mr(1, iid, no_findings=True) for iid in range(2, 26)]
    minority_clean = _mr(2, 26, no_findings=True)
    records = [majority, minority, sparse, *clean, minority_clean]
    en = assessment_section(ReportMarkup("en", anonymize=False), _REPORT, records)
    reordered = [{**row, "findings": list(reversed(row["findings"]))} for row in reversed(records)]
    ru = assessment_section(ReportMarkup("ru", anonymize=False), _REPORT, reordered)

    en_items, ru_items = _CANDIDATES.findall(en), _CANDIDATES.findall(ru)
    finding_items = en_items[:24]
    no_finding_items = en_items[24:]
    assert len(set(finding_items)) == 24
    assert len(set(no_finding_items)) == 12
    assert {item.split(" !", 1)[0] for item in finding_items[:3]} == {
        "example/project-1",
        "example/project-2",
        "example/project-3",
    }
    majority_notes = [
        int(item.split("#", 1)[1]) for item in finding_items if "example/project-1 " in item
    ]
    assert {note_id // 100 for note_id in majority_notes[:4]} == set(range(4))
    assert "example/project-2 !26" in no_finding_items[:2]
    assert en_items == ru_items
    assert "Высокая · Безопасность" in ru
    missing = _mr(1, 33)
    missing["findings"] = [{"note_id": 7}]
    assert "Важность неизвестна · Категория неизвестна" in assessment_section(
        ReportMarkup("ru", anonymize=False), _REPORT, [missing]
    )
    assert _binding(en) == _binding(ru)


def test_absent_or_ambiguous_evidence_does_not_create_sample_rows() -> None:
    ui = ReportMarkup("en", anonymize=False)
    clean = _mr(1, 26, no_findings=True)
    unknown = _mr(1, 27, no_findings=None)
    unknown["findings"] = None
    false = _mr(1, 28, no_findings=False)
    numeric = _mr(1, 29, no_findings=1)
    malformed = _mr(1, 30)
    malformed["project_id"] = True
    malformed["findings"] = [_note(malformed, 444, "low", "bug")]
    duplicate = _mr(1, 31)
    first, conflicting = _note(duplicate, 5, "high", "bug"), _note(duplicate, 5, "low", "bug")
    stable = _note(duplicate, 6, "low", "bug")
    duplicate["findings"] = [first, conflicting, stable, stable, {"note_id": True}, None]
    assert assessment_section(ui, _REPORT, [unknown, false, numeric, malformed]) == ""
    html = assessment_section(ui, _REPORT, [clean, unknown, false, numeric, malformed, duplicate])
    assert _CANDIDATES.findall(html) == ["example/project-1 !31 · #6", "example/project-1 !26"]
    assert "#note_5" not in html


def test_private_markup_admits_only_safe_links_and_escapes_provider_text() -> None:
    unsafe = _mr(1, 1, no_findings=True)
    unsafe["project"] = '<img data-private="synthetic">'
    unsafe["url"] = "data:text/plain,synthetic"
    note = _mr(2, 2)
    note["findings"] = [
        {**_note(note, 50, "low", "<script>"), "url": "https://another.example/#note_50"},
        _note(note, 51, "high", "security"),
    ]
    rows = [unsafe, note]
    private = ReportMarkup("en", anonymize=False)
    html = assessment_section(private, _REPORT, rows)
    assert "<img" not in html and "<script" not in html
    assert "data:text/" not in html and "another.example" not in html
    assert "&lt;img data-private=&quot;synthetic&quot;&gt; !1" in html and "&lt;script&gt;" in html
    links = set(re.findall(r'href="([^"]+)"', html))
    assert links == {
        "https://forge.example/example/project-2/-/merge_requests/2",
        "https://forge.example/example/project-2/-/merge_requests/2#note_51",
    }
    assert assessment_section(ReportMarkup("en", anonymize=True), _REPORT, rows) == ""
    anonymized_scope = {"scope": {**_REPORT["scope"], "anonymized": True}}
    assert assessment_section(private, anonymized_scope, rows) == ""


def test_binding_changes_with_snapshot_sample_or_forge_even_without_links() -> None:
    ui = ReportMarkup("en", anonymize=False)
    row = {**_mr(1, 1, no_findings=True), "url": None}
    initial_markup = assessment_section(ui, _REPORT, [row])
    initial = _binding(initial_markup)
    assert "synthetic-instance-binding" not in initial_markup
    other_forge = {**row, "sample_scope": "other-synthetic-binding"}
    other_mr = {**row, "mr": 2}
    refreshed = {"scope": {**_REPORT["scope"], "captured_at": "2026-12-02T12:15:01+00:00"}}
    for changed in (other_forge, other_mr):
        assert _binding(assessment_section(ui, _REPORT, [changed])) != initial
    assert _binding(assessment_section(ui, refreshed, [row])) != initial
