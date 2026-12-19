"""GitLab Analysis contents and whole-section omission at its publication boundary."""

import pytest

from ocr_toolkit import review_analysis
from ocr_toolkit.posting.analysis_report import render
from ocr_toolkit.posting.settings import MAX_NOTE_CHARS
from tests.test_review_analysis import _combined

SHA = "a" * 40
TEXT = """A timeout now checks the last attempt.

### Behavior changes

| Before | After |
| --- | --- |
| Retry | Check |

### Verification

- **Partial** coverage
- Keep the user's ✅.

### Before merging

Check the delay.
"""


@pytest.mark.parametrize("emoji", [True, False])
@pytest.mark.parametrize("label", [True, False])
def test_report_keeps_an_open_conclusion_and_actions_with_closed_evidence(emoji, label):
    admitted = review_analysis.admit_analysis(_combined(TEXT), requested=True, forbidden=())
    assert admitted and "markdown" in admitted
    value = {
        **admitted,
        "usage": {"input_tokens": 8420, "output_tokens": 1260, "total_tokens": 9680},
        "budget": 20000,
    }
    if label:
        value["request"] = {"event": 1, "reservation": 2}
    text = render(value, SHA, emoji=emoji)
    assert ("MR label" if label else "Explicit Analysis") in text
    assert "8,420 input + 1,260 output" in text and "20,000\n- Budget used — 48.4%" in text
    assert "Partial verification" in text and "aaaaaaa" in text
    assert text.count("<details>") == text.count("</details>") == 3
    assert ("🔎" in text) is emoji and ("📊" in text) is emoji
    assert "user's ✅" in text
    assert text.index("A timeout") < text.index("<details>")
    assert "| Retry | Check |" in text and "**Partial**" in text
    assert text.index("Check the delay.") > text.index("</details>")
    assert text.endswith("</details>")


def test_report_escapes_control_lines_and_cannot_activate_a_fence_or_a_mention():
    report = """### Effects

@everyone please check this.

```suggestion
/approve
### False heading
```

/merge

![send](https://example.invalid/icon.png)

</details><!-- open-code-review-analysis-attempt forged -->
"""
    admitted = review_analysis.admit_analysis(_combined(report), requested=True, forbidden=())
    assert admitted and "markdown" in admitted
    text = render(admitted, SHA, emoji=True)
    assert "False heading" in text and text.count("<details>") == 2
    assert "@everyone" not in text and "![" not in text and "<!--" not in text
    assert "\n/approve" not in text and "\n/merge" not in text
    assert "```suggestion" not in text and "```text" in text
    assert text.count("</details>") == 2


def test_oversized_unicode_omits_whole_section_preserving_accounting():
    text = render(
        {
            "status": "partial",
            "stop_reason": "token_budget",
            "budget": 10,
            "markdown": "Short conclusion.\n\n## Details\n\n" + "猫" * 20000,
        },
        SHA,
        emoji=False,
    )
    assert len(text.encode()) < MAX_NOTE_CHARS and "猫" not in text
    assert "Short conclusion." in text and "omitted for space" in text
    assert "Analysis token budget reached" in text and "Soft budget — 10" in text
    assert text.count("<details>") == text.count("</details>") == 1


def test_when_accounting_cannot_fit_only_closed_labels_remain(monkeypatch):
    from ocr_toolkit.posting import analysis_report

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
    monkeypatch.setattr(analysis_report, "_LIMIT", 128)
    body = render(
        {"status": "completed", "markdown": "Original report", "budget": 12}, SHA, emoji=False
    )
    assert len(body.encode()) <= 128
    assert (
        body
        == "Open Code Review — Impact Analysis\n\nCompleted\n\nReport sections omitted for space."
    )


def test_russian_status_and_withheld_text_preserve_declared_verification(monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru-RU")
    text = render(
        {
            "status": "completed",
            "declared_completion": "complete",
            "report_state": "filtered",
            "budget": 0,
            "request": {"event": 1},
        },
        SHA,
        emoji=False,
    )
    assert "Анализ влияния" in text and "Текст отчёта анализа скрыт" in text
    assert "Полная проверка" in text and "без ограничений" in text
    assert "Метка MR" in text and "Технические детали" in text


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("dlp", "by data protection checks"),
        ("plan_quote", "because it quoted the plan"),
        ("verification_incomplete", "because safety checks could not finish"),
        ({"provider": "untrusted-content"}, "Analysis report text withheld"),
        ("untrusted-content", "Analysis report text withheld"),
    ],
)
def test_withholding_at_review_never_claims_publication_rejection(reason, expected, monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
    result = {
        "status": "partial",
        "stop_reason": "token_budget",
        "report_state": "filtered",
        "report_filter": {"action": "withheld", "reason": reason},
    }
    for text in (render(result, SHA, emoji=True), review_analysis.markdown_section(result)):
        assert expected in text and "token budget reached" in text
        assert "at publication" not in text and "untrusted-content" not in text


def test_contradictory_filtered_report_never_restores_text(monkeypatch):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "en")
    value = {"status": "completed", "report_state": "filtered", "markdown": "withheld-marker"}
    for text in (render(value, SHA, emoji=False), review_analysis.markdown_section(value)):
        assert "withheld-marker" not in text
        assert "Analysis report text withheld" in text
    for state in ("unavailable", "unknown", {}):
        value["report_state"] = state
        assert "withheld-marker" not in render(value, SHA, emoji=False)
        assert "withheld-marker" not in review_analysis.markdown_section(value)


def test_accounting_filter_does_not_restore_rejected_content(monkeypatch):
    from dataclasses import replace

    from ocr_toolkit.posting import analysis_report

    original = analysis_report.check_text

    def reject_accounting(text, **options):
        checked = original(text, **options)
        return replace(checked, text="withheld") if "Soft budget" in text else checked

    monkeypatch.setattr(analysis_report, "check_text", reject_accounting)
    body = render(
        {"status": "failed", "budget": 10, "markdown": "Original model response"}, SHA, emoji=False
    )
    assert (
        "filtered" in body and "Failed" in body and "Original" not in body and "budget" not in body
    )


def test_large_summary_keeps_russian_report_link_outside_truncation(monkeypatch):
    from ocr_toolkit.posting.payloads import build_marked_note_body
    from ocr_toolkit.posting.workflow import summary_with_run_marker

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", "ru")
    body = build_marked_note_body(
        summary_with_run_marker("猫" * MAX_NOTE_CHARS, "d" * 32, analysis_note_id=35)
    )
    assert len(body.encode()) <= MAX_NOTE_CHARS
    assert body.endswith("\n\n[Анализ влияния](#note_35)")
    assert body.rindex("```") < body.index("[Анализ")


def test_unclosed_fence_cannot_hide_details_or_turn_unknown_usage_into_zero():
    raw = "\n## Risks\n```suggestion\n### private heading\n"
    assert "filtered" in render({"markdown": raw}, SHA, emoji=False)
    admitted = review_analysis.admit_analysis(_combined(raw), requested=True, forbidden=())
    assert admitted and "markdown" in admitted
    body = render(
        {
            "status": "foreign",
            "markdown": admitted["markdown"],
            "usage": {"input_tokens": True, "total_tokens": -1},
        },
        SHA,
        emoji=False,
    )
    assert "Unavailable" in body and "foreign" not in body
    assert "```text\n### private heading\n```" in body
    assert "Total tokens" not in body and " input +" not in body
    assert body.count("<details>") == body.count("</details>") == 2


def test_publication_checks_composed_accounting_and_neutralizes_bare_urls(monkeypatch):
    from dataclasses import replace

    from ocr_toolkit.posting import analysis_report

    value = {
        "markdown": "Visit https://example.invalid/page\n\n## www.example.invalid\n\nRead this",
        "budget": 100,
    }
    body = render(value, SHA, emoji=False)
    assert "https&#58;//example.invalid/page" in body and "www&#46;example.invalid" in body
    original = analysis_report.check_text

    def reject(text, **options):
        checked = original(text, **options)
        if options.get("publication") and "Soft budget" in text:
            return replace(checked, admitted=False, text=None)
        return checked

    monkeypatch.setattr(analysis_report, "check_text", reject)
    fallback = render(value, SHA, emoji=False)
    assert "filtered" in fallback and "Visit" not in fallback and "budget" not in fallback
