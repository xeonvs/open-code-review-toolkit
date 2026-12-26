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
from ocr_toolkit.reporting.incremental import BaselineGroups, CheckpointReport, IncrementalReport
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
        previous_open=True,
        outcome_status="partial",
        coverage_outcome=outcome,
        coverage_summary=outcome.coverage_summary,
    )
    assert labels["selected_coverage"].format(covered=1, selected=2) in summary
    assert labels["retained_label"] in summary
    assert labels["outcome_text_previous_open"] in summary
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


@pytest.mark.parametrize(("code", "ambient"), [("ru", "en"), ("en", "ru")])
def test_nested_report_sections_keep_the_catalog_selected_at_render_start(
    monkeypatch, code, ambient
):
    from ocr_toolkit.posting import formatting

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", ambient)
    labels = catalog("reporting", code)
    monkeypatch.setattr(formatting, "report_labels", lambda: labels)
    diagram = admitted(flow_submission())
    report = report_from_result(
        manifest_result("complete", selected=["one", "two"], completed=["one", "two"]),
        execution=replace(execution_facts(), diagram=diagram),
    )
    assessment = BaselineGroups(2, 1, (("read_truncated", 1),))
    groups = (("one.py",),)
    reuse = IncrementalReport(
        (),
        0,
        baseline_groups=assessment,
        baseline_members=groups,
        checkpoint=CheckpointReport(groups, 2, 0, assessment),
    )
    local = local_summary(replace(report, incremental=reuse), labels=labels)
    public = summarize_result(0, 0, 0, 0, diagram=diagram)
    for text in (local, public):
        assert labels["diagram_title"] in text and labels["diagram_notice"] in text
        assert labels["diagram_status"] + ": `generated`" in text
        assert labels["range_unknown"] in text
    assert labels["reuse_baseline"].format(total=2, qualified=1) in local
    assert local.count(labels["reuse_reasons"].format(reasons="read_truncated 1")) == 2
    assert labels["reuse_eligible"] + "\n- `one.py`" in local


@pytest.mark.parametrize(
    ("filtered", "narrowed", "eligible", "reason"),
    [
        (True, True, (), "reuse_filtered"),
        (False, True, (), "reuse_narrowed"),
        (False, False, (), "reuse_refusal"),
        (False, False, (("one.py",),), None),
    ],
)
def test_local_checkpoint_explains_only_the_applicable_refusal(
    monkeypatch, filtered, narrowed, eligible, reason
):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    report = report_from_result(
        manifest_result("complete", selected=["one"], completed=["one"]),
        execution=execution_facts(),
    )
    reuse = IncrementalReport(
        (),
        0,
        checkpoint=CheckpointReport(eligible, 1, 0, None, narrowed=narrowed, filtered=filtered),
        resumed_files=(("one.py", "a" * 40, "unit"),),
        reviewed_now=1,
        unfinished=0,
    )
    text = local_summary(replace(report, incremental=reuse))
    assert "Продолжена проверка `one.py`" in text
    for key in ("reuse_filtered", "reuse_narrowed", "reuse_refusal"):
        assert (report_labels()[key] in text) is (key == reason)


def test_skipped_files_do_not_count_as_fresh_or_carried_review(monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    labels = report_labels()
    report = report_from_result(
        manifest_result("skipped", selected=[]), execution=execution_facts()
    )
    reuse = IncrementalReport(
        (),
        0,
        skipped_files=(("prior.py", "b" * 40, "previous"),),
        skip_reason=labels["reuse_match"],
        carry_reason=labels["reuse_unverified"],
        reviewed_now=0,
        unfinished=0,
    )
    text = local_summary(replace(report, incremental=reuse))
    assert labels["reuse_no_fresh"].format(skipped=1, carried=0) in text
    assert (
        labels["reuse_match"] in text
        and labels["reuse_carry"].format(reason=labels["reuse_unverified"]) in text
    )
    assert "`prior.py`" in text and "`previous`" in text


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


@pytest.mark.parametrize("emoji", [False, True])
@pytest.mark.parametrize(
    "status",
    ["skipped", "failed", "budget_exceeded", "partial", "admission-filtered", "warning", "success"],
)
@pytest.mark.parametrize("count", [0, 1, 3])
def test_localized_summary_round_trips_without_changing_review_facts(
    monkeypatch, emoji, status, count
):
    summaries = {}
    for language in ("en", "ru"):
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
        summary = summarize_result(
            count,
            count,
            0,
            0,
            outcome_status=status,
            emoji=emoji,
            comments=[{"severity": "high", "category": "security"}] * count,
            carried_forward_count=2,
            suppressed_count=3,
            omitted_count=1,
            warnings=["Model warning"] * 12,
        )
        labels = report_labels()
        assert "### " + labels["section_warnings"] in summary
        assert "<summary>" + labels["details"] + "</summary>" in summary
        if count:
            assert "### " + labels["section_findings"] in summary
        if language == "ru":
            assert "Review complete" not in summary and "findings published" not in summary
            assert "Ревью" in summary or "Анализ завершён" in summary
        summaries[language] = build_marked_note_body(summary)
    for language in ("ru", "en"):
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
        parsed = parse_publication(summaries["ru"])
        assert parsed and parsed["recognized"] and parsed["retained_findings"] == 2
        assert parsed == parse_publication(summaries["en"])
        assert parsed["warning_count"] == 12


@pytest.mark.parametrize("count", [0, 1, 4])
def test_localized_publication_keeps_zero_and_rejects_mismatched_retention(monkeypatch, count):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    body = summarize_result(count, count, 0, 0, carried_forward_count=2)
    assert "сохранено прежних замечаний — 2" in body
    mixed = body.replace("сохранено прежних замечаний — 2", "сохранено прежних замечаний — 3")
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
    parsed = parse_publication(build_marked_note_body(body))
    assert parsed and parsed["findings"] == count
    conflict = parse_publication(build_marked_note_body(mixed))
    assert (
        conflict and conflict["retained_findings_invalid"] and conflict["retained_findings"] is None
    )


def test_corrupt_localized_counter_does_not_inherit_technical_totals(monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    body = summarize_result(0, 0, 0, 0, carried_forward_count=2)
    edited = body.replace("сохранено прежних замечаний — 2", "сохранено прежних замечаний — 2x")
    row = parse_publication(build_marked_note_body(edited))
    assert row and not row["recognized"] and "retained_findings" not in row


def test_local_finding_ownership_and_code_survive_translation(monkeypatch):
    from ocr_toolkit.providers.local import local_report_parts
    from ocr_toolkit.reporting.incremental import ReusedFile

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    comments = [
        {
            "path": path,
            "start_line": 7,
            "content": "Unchanged model text",
            "existing_code": "old()",
            "suggestion_code": "new()",
        }
        for path in ("app.py", "worker.py")
    ]
    report = report_from_result(
        {"status": "success", "comments": comments, "warnings": []}, execution=execution_facts()
    )
    reuse = IncrementalReport(
        (ReusedFile("app.py", "a" * 40, "unit", ()),),
        0,
        unconfirmed_files=(ReusedFile("worker.py", "b" * 40, "unit", ()),),
    )
    text = "".join(local_report_parts(replace(report, incremental=reuse)))
    assert "### Замечание 1 — `app.py:L7` — Перенесено из" in text
    assert "### Замечание 2 — `worker.py:L7` — Прежнее замечание из" in text
    assert text.count("Unchanged model text") == 2
    assert "#### Исходный код" in text and "#### Предложенный код" in text
    assert "old()" in text and "new()" in text and "Output: local Markdown" not in text


def test_diagnostics_distinguish_omitted_files_invalid_paths_and_empty_warnings():
    from ocr_toolkit.reporting.result import CoverageDiagnostics
    from ocr_toolkit.reporting.sections import report_sections

    diagnostics = CoverageDiagnostics((), omitted=2, invalid=1, failed_total=3, unique_file_count=0)
    labels = catalog("reporting", "ru")
    lines = report_sections((), diagnostics, ["", "Visible"], labels=labels)
    assert "- " + labels["section_invalid"].format(count=1) in lines
    assert "- " + labels["section_omitted"].format(count=2) in lines
    assert lines[-2:] == ["- Visible", "- Другие предупреждения — 1"]
    assert "- " not in lines


@pytest.mark.parametrize("language", LANGUAGES)
def test_grouped_budget_warnings_preserve_telemetry_and_distinct_messages(language):
    """Group identical warnings without changing their count in telemetry."""
    from ocr_toolkit.reporting.result import CoverageDiagnostics
    from ocr_toolkit.reporting.sections import report_sections
    from ocr_toolkit.telemetry.publications.metrics import presentation_signals

    labels = catalog("reporting", language)
    prefix = "reached the aggregate token budget before finishing; the grace round "
    warnings = [
        {
            "type": "review_limit_reached",
            "message": prefix + "completed the task",
            "file": f"file-{i}.py",
        }
        for i in range(12)
    ]
    warnings.append(
        {
            "type": "review_limit_reached",
            "message": prefix + "did not complete the task",
            "file": "other.py",
        }
    )
    lines = report_sections((), CoverageDiagnostics((), 0, 0, 0, 0), warnings, labels=labels)
    assert len([line for line in lines if line.startswith("- ")]) == 2
    assert "\\n" not in "\n".join(lines)
    assert presentation_signals("", "\n".join(lines))["warning_count"] == 13


def test_translated_and_legacy_metrics_ignore_unknown_finding_tags():
    from ocr_toolkit.telemetry.publications.metrics import finding_counts

    visible = "\n### Замечания\n- `foreign`: 13\n- `high`: 2"
    legacy = "- Severity tags: `foreign`: 13, `high`: 2"
    assert finding_counts("", visible, "") == finding_counts("", "", legacy) == (None, {"high": 2})


def test_localized_counts_reject_duplicate_observations_across_languages():
    from ocr_toolkit.telemetry.publications.metrics import posting_counts

    values = dict(selected=7, completed=2, reused=1, failed=3, waived=1, excluded=4)
    lines = [
        "- " + catalog("reporting", code)["review_exclusions"].format(**values)
        for code in LANGUAGES
    ]
    for line in lines:
        assert posting_counts(line, canonical_status=True)[1] == values
    assert posting_counts("\n".join(lines), canonical_status=True)[1] == {}


def test_assignment_remains_separate_from_admitted_counts_in_compact_results():
    from ocr_toolkit.reporting.incremental import ReusedFile
    from ocr_toolkit.reporting.reuse_decision import Workload

    prior = ReusedFile("prior.py", "a" * 40, "previous", ())
    item = IncrementalReport(
        (),
        1,
        unconfirmed_files=(prior,),
        reviewed_now=2,
        unfinished=1,
        assignment=Workload(6, 4, 1, 0, 0, "reuse_match"),
    )
    for report in (item, replace(item, reviewed_now=None), replace(item, unfinished=0)):
        for observed in (report.payload(), report.compact_payload()):
            assert observed["assignment"]["files"]["fresh"] == 3
            assert observed["assignment"]["files"]["carried"] == 1
            assert observed["reused_count"] == 0
            assert observed["reconciled"] is (report is item)
            assert observed["status"] == "incomplete"
        for lang in ("ru", "en"):
            labels = catalog("reporting", lang)
            result = report_from_result(
                manifest_result("skipped", selected=[]), execution=execution_facts()
            )
            text = local_summary(replace(result, incremental=report), labels=labels)
            assert labels["reuse_assigned"].format(**item.assignment.counts()) in text
            assert (labels["reuse_unreconciled"] in text) is (report is not item)
