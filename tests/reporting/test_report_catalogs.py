"""Follow packaged translations through real local and GitLab renderers and readers."""

from dataclasses import replace
from string import Formatter

import pytest
from tests.diagrams.support import flow_submission
from tests.diagrams.test_admission_reporting import admitted
from tests.reporting.test_local import execution_facts
from tests.test_result_contract import manifest_result

from ocr_toolkit.common.catalogs import LANGUAGES, catalog, report_labels
from ocr_toolkit.posting.analysis_report import render
from ocr_toolkit.posting.formatting import summarize_result
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.providers.local import local_summary
from ocr_toolkit.reporting.analysis_failure import AnalysisFailure, DispatchStop, PrimaryFailure
from ocr_toolkit.reporting.diagram import diagram_section
from ocr_toolkit.reporting.incremental import IncrementalReport
from ocr_toolkit.reporting.model import report_from_result
from ocr_toolkit.result_contract import parse_result_outcome
from ocr_toolkit.review_analysis import markdown_section
from ocr_toolkit.telemetry.publications import parse_publication


def templates(labels):
    return {
        key: sorted(
            (name, spec, conversion)
            for _, name, spec, conversion in Formatter().parse(text)
            if name is not None
        )
        for key, text in labels.items()
    }


def test_catalogs_translate_complete_templates_including_diagnostics():
    english = catalog("reporting", "en")
    for code in LANGUAGES:
        labels = catalog("reporting", code)
        assert templates(labels) == templates(english)
        assert all(text.strip() and "<!--" not in text for text in labels.values())
        assert all(reason.value in labels for reason in PrimaryFailure)
    with pytest.raises(ValueError):
        catalog("reporting", "../en")


@pytest.mark.parametrize(
    ("language", "code"), [("Russian", "ru"), ("ru-RU", "ru"), ("english (UK)", "en"), ("de", "en")]
)
def test_local_and_gitlab_projection_follow_the_same_catalog(monkeypatch, language, code):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    labels = catalog("reporting", code)
    assert report_labels() == labels
    value = {
        "status": "partial",
        "stop_reason": "token_budget",
        "markdown": "Model text stays intact.",
    }
    local = markdown_section(value, budget=0)
    public = render(value, "a" * 40, emoji=False)
    assert labels["analysis_title"] in public and labels["local_title"] in local
    for report in (local, public):
        assert labels["stop_token_budget"] in report and value["markdown"] in report
    result = manifest_result(
        "partial", selected=["one", "two"], completed=["one"], failed=[("two", "timeout")]
    )
    outcome = parse_result_outcome(result)
    summary = summarize_result(
        0,
        0,
        0,
        0,
        carried_forward_count=2,
        outcome_status="partial",
        coverage_outcome=outcome,
        coverage_summary=outcome.coverage_summary,
    )
    assert labels["selected_coverage"].format(covered=1, selected=2) in summary
    assert labels["retained_label"] in summary
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English" if code == "ru" else "Russian")
    parsed = parse_publication(build_marked_note_body(summary))
    assert parsed and parsed["retained_findings"] == 2 and parsed["coverage"]["completed"] == 1


def test_reuse_diagram_and_dispatch_cost_survive_translation(monkeypatch):
    result = admitted(flow_submission())
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
    english = diagram_section(result, collapsed=True)
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    russian = diagram_section(result, collapsed=True)
    assert "Схема изменений" in russian and "Change flow" not in russian
    assert english.split("```mermaid")[1] == russian.split("```mermaid")[1]
    diagnostic = AnalysisFailure(1, DispatchStop(300, 26000, 25000)).summary()
    assert "Код выхода 1" in diagnostic and "26,000" in diagnostic and "25,000" in diagnostic
    assert "оценк" in diagnostic and "--max-tokens-budget" in diagnostic
    report = report_from_result(
        manifest_result("complete", selected=["one"], completed=["one"]),
        execution=execution_facts(),
    )
    reuse = IncrementalReport(
        (), 0, skipped_files=(("src/main.py", "a" * 40, "unit"),), reviewed_now=1, unfinished=0
    )
    text = local_summary(replace(report, incremental=reuse))
    assert "Проверено сейчас — 1" in text and "Пропущено — 1" in text
    assert "последняя проверка" in text and "`src/main.py`" in text and "`unit`" in text


def test_advice_translates_only_the_explanation(monkeypatch):
    from ocr_toolkit.analysis_advice import Advice, Decision

    decision = Decision(Advice("recommend", ("api", "default")), "auto", 5000, False)
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
    english = decision.payload()
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    russian = decision.payload()
    assert "Analysis recommended" in english.pop("explanation")
    explanation = russian.pop("explanation")
    assert "Рекомендуется анализ" in explanation and "5,000" in explanation
    assert russian == english


def test_render_does_not_repeat_configuration_warnings(monkeypatch, capsys):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "unknown invalid language")
    assert "Impact Analysis" in render({"status": "completed"}, "a" * 40, emoji=False)
    assert "Matching previous findings retained" in summarize_result(0, 0, 0, 0)
    assert capsys.readouterr().err == ""


def test_translated_explicit_zero_is_observable_and_conflicts_are_rejected(monkeypatch):
    from ocr_toolkit.telemetry.publications.metrics import retained_findings

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "Russian")
    summary = summarize_result(0, 0, 0, 0)
    label = report_labels()["retained_label"]
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "English")
    row = parse_publication(build_marked_note_body(summary))
    assert row and row["retained_findings"] == 0
    assert retained_findings("", f"- {label}: 0\n- Matching previous findings retained: 0") == (
        None,
        True,
    )
    assert retained_findings(
        "**Complete; 2 matching previous findings retained**", f"- {label}: 1"
    ) == (None, True)
