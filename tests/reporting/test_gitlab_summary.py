"""GitLab report output and its historical telemetry reader."""

# ruff: noqa: RUF001

import pytest
from tests.test_result_contract import manifest_result

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.posting.formatting import format_reviewer_guide, summarize_result
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.posting.settings import MAX_NOTE_CHARS, MAX_REVIEWER_GUIDE_COMMENTS
from ocr_toolkit.reporting.sections import coverage_description
from ocr_toolkit.result_contract import parse_result_outcome
from ocr_toolkit.telemetry.publications import parse_publication


@pytest.mark.parametrize("language", [None, "ru"])
def test_summary_localizes_guide_with_matching_technical_coverage(monkeypatch, language):
    if language is None:
        monkeypatch.delenv("OCR_REVIEW_LANGUAGE", raising=False)
    else:
        monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    outcome = parse_result_outcome(
        manifest_result(
            "partial", selected=["one", "two"], completed=["one"], failed=[("two", "timeout")]
        )
    )
    coverage = coverage_description(outcome, report_labels())
    comments = [
        {
            "category": "security" if index == 0 else "bug",
            "severity": "high" if index == 0 else "low",
            "path": f"src/{'д' * 210}-{index}.py",
            "line": index + 1,
            "content": "Проверьте входные параметры. " * 100,
        }
        for index in range(MAX_REVIEWER_GUIDE_COMMENTS + 1)
    ]
    guide = format_reviewer_guide(
        comments,
        2,
        outcome_status="partial",
        coverage_summary=coverage,
        carried_forward_count=1,
    )
    rendered = summarize_result(
        len(comments),
        len(comments),
        0,
        0,
        comments=comments,
        omitted_count=2,
        carried_forward_count=1,
        outcome_status="partial",
        reviewer_guide=guide,
        coverage_outcome=outcome,
        coverage_summary=outcome.coverage_summary,
    )
    body = build_marked_note_body(rendered)
    assert rendered in body and len(body.encode("utf-8")) <= MAX_NOTE_CHARS
    technical = rendered.split("<details>", 1)[1]
    assert technical.splitlines().count(f"- {coverage}") == 1
    assert coverage in guide
    assert "`high, security`" in guide and "Проверьте входные параметры." in guide
    if language == "ru":
        assert "## Замечания по безопасности" in guide
        assert "## Рекомендации для ревьюера" in guide
        assert "### Что проверить в первую очередь" in guide
        assert "Остальные опубликованные замечания — 1." in guide
        assert "Не опубликовано замечаний — 2." in guide
        assert "В более ранних обсуждениях OCR сохранены замечания" in guide
        assert "Покрытие ревью — Покрытие. Выбрано — 2" in guide
        assert not any(term in guide for term in ("Review", "Security", "affected path", "snippet"))
    else:
        assert "## Security review focus" in guide
        assert "## Reviewer guide" in guide
        assert "### Recommended focus areas" in guide
        assert "- ... and 1 more published finding(s)." in guide
        assert "- Review coverage: Coverage: selected 2; completed 1;" in guide
        assert "- Visibility: 2 finding(s) omitted by `OCR_MAX_POST_COMMENTS`;" in guide
        assert "; affected path: " in guide and "; snippet: " in guide

    current = parse_publication(body)
    assert current == parse_publication(build_marked_note_body(rendered.replace(guide.strip(), "")))
    assert current is not None
    assert current["outcome"] == "incomplete"
    assert current["coverage"]["completed"] == 1
    assert current["coverage"]["failed"] == 1
    assert current["retained_findings"] == 1


def test_russian_reviewer_guide_when_no_findings_can_be_shown(monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    assert format_reviewer_guide([], 0) == ""
    guide = format_reviewer_guide([], 3)
    assert "Риски безопасности среди показанных новых замечаний OCR не выявлены." in guide
    assert "Не опубликовано замечаний — 3." in guide
    assert "Что проверить в первую очередь" not in guide
