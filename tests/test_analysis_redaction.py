"""Selective plan omission preserves the surrounding Markdown and final delivery checks."""

import html

import pytest

from ocr_toolkit import review_analysis
from ocr_toolkit.analysis_plan import AnalysisPlan, comparison_state
from ocr_toolkit.analysis_quotes import PlanQuotes
from ocr_toolkit.analysis_redaction import omit_quotes
from ocr_toolkit.common.catalogs import catalog
from ocr_toolkit.context.dlp import DLPResult
from ocr_toolkit.posting.analysis_report import projected_notes, render
from tests.test_analysis_plan_wire import COMPARISON
from tests.test_review_analysis import _combined

CLAIM = "Keep the private quartz orchard sequence in the designated release folder."
FINDING = "The retry records the last attempt."
OTHER = "Verify the exported manifest separately."
MARKER = catalog("reporting", "en")["report_quote_omission"]
SHA = "b" * 40


@pytest.mark.parametrize(
    ("with_quote", "preserved"),
    [
        (f"{FINDING} “{CLAIM}”", f"{FINDING} {MARKER}"),
        (f"Only retry if “{CLAIM}” holds.", None),
        (
            f"Acknowledge before [merging](https://example.invalid/{CLAIM.replace(' ', '-')}).\n{CLAIM}",
            None,
        ),
        (f"- {CLAIM}\n  - Required substep\n- {FINDING}", f"- {FINDING}"),
        (f"```text\n{CLAIM}\n## Ignored heading\n```", None),
        (
            f"| A | B |\n| --- | --- |\n| Omit | {CLAIM} |\n| Keep | {FINDING} |",
            f"| Keep | {FINDING} |",
        ),
        (f"| {CLAIM} | Other |\n| --- | --- |\n| Omit | Dependent row |", None),
        (f"## {CLAIM}\n\n### Dependent heading\n\nDependent conclusion.", None),
        ("## Private scope\n\n" + CLAIM.replace(" sequence ", "\n\nsequence "), None),
        (f"{CLAIM}\n=================\n\n## Dependent\n\nConclusion.", None),
    ],
)
def test_matching_material_is_removed_at_the_smallest_intact_unit(with_quote, preserved):
    body = f"{with_quote}\n\n## Standalone verification\n\n{OTHER}"
    # The final sibling is at the same level as the deepest protected section.
    if "==" in body:
        body = body.replace("## Standalone", "# Standalone")
    plan = AnalysisPlan("# Review plan\n\n" + CLAIM)
    quotes = PlanQuotes(plan.text)
    edit = omit_quotes(body, quotes, MARKER)
    assert edit.text and OTHER in edit.text
    assert CLAIM not in edit.text and not quotes.matches(edit.text)
    assert edit.omissions == 1 and not edit.incomplete
    for rejected in (
        "Required substep",
        "Dependent conclusion",
        "Dependent row",
        "Ignored heading",
    ):
        assert rejected not in edit.text
    if preserved:
        assert preserved in edit.text
    else:
        assert MARKER not in edit.text


def test_omitting_a_middle_block_rechecks_and_removes_a_new_match_across_the_join():
    left = "Confirm pending tree"
    right = "state at release gate"
    plan = f"# Review plan\n\n{CLAIM}\n{left} {right}"
    body = f"{left}\n\n{CLAIM}\n\n{right}\n\n{OTHER}"
    quotes = PlanQuotes(plan)
    edit = omit_quotes(body, quotes, MARKER)
    assert edit.text == OTHER and edit.omissions == 3
    assert not quotes.matches(edit.text)


def test_report_with_only_plan_material_is_fully_withheld():
    result = {"status": "completed", "markdown": CLAIM}
    AnalysisPlan(CLAIM).bind(result, delivered=True, head=SHA)
    assert result["report_state"] == "filtered" and "markdown" not in result
    assert result["report_filter"] == {"action": "withheld", "reason": "plan_quote"}
    assert result["plan"]["comparison"] == "unavailable"


def test_exhausted_omission_bound_reports_incomplete_verification():
    report = "\n\n".join(f"{CLAIM}\n\nClear unrelated note {index}." for index in range(129))
    result = {"status": "completed", "markdown": report}
    checks = review_analysis.AnalysisChecks()
    AnalysisPlan(CLAIM).bind(result, delivered=True, head=SHA, checks=checks)
    assert checks.plan_quote == "incomplete" and checks.final_dlp == "not_run"
    assert result["report_filter"]["reason"] == "verification_incomplete"
    assert "markdown" not in result


@pytest.mark.parametrize("language", ["en", "ru"])
@pytest.mark.parametrize("emoji", [True, False])
def test_signed_edited_comparison_matches_the_later_gitlab_projection(monkeypatch, language, emoji):
    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    monkeypatch.setenv("CI_JOB_TOKEN", "synthetic-job-material")
    body = f"{FINDING} “{CLAIM}”\n\n{COMPARISON}"
    result = review_analysis.admit_analysis(_combined(body), requested=True, forbidden=())
    assert result is not None
    result.update(budget=80, request={"event": 1, "reservation": 2})
    plan = AnalysisPlan("# Review plan\n\n" + CLAIM)
    plan.bind(result, delivered=True, head=SHA)
    assert result["plan"]["comparison"] == "reported"
    assert result["report_filter"]["omissions"] == 1
    variants = tuple(projected_notes(result, SHA))
    assert len(variants) == 4
    output = render(result, SHA, emoji=emoji)
    assert output in variants
    assert all(not PlanQuotes(plan.text).matches(html.unescape(note)) for note in variants)
    assert FINDING in output and CLAIM not in output
    assert catalog("reporting", language)["report_edited_plan_quote"].format(count=1) in output
    local = review_analysis.markdown_section(result)
    assert FINDING in local and COMPARISON in local and CLAIM not in local
    signature = review_analysis.publication_digest(result, {"id": 8})
    forged = {
        **result,
        "report_filter": {"action": "edited", "reason": "plan_quote", "omissions": 2},
    }
    assert review_analysis.publication_verified(result, signature, {"id": 8})
    assert not review_analysis.publication_verified(forged, signature, {"id": 8})


def test_later_dlp_verdict_replaces_quote_reason_without_changing_execution(monkeypatch):
    checks = review_analysis.AnalysisChecks()
    result = review_analysis.admit_analysis(
        _combined(f"{CLAIM}\n\n{FINDING}"), requested=True, forbidden=(), checks=checks
    )
    assert result is not None
    seen = []

    def reject_joined(text, forbidden):
        seen.append((text, forbidden))
        return DLPResult(False, None, "forbidden", "forbidden_matcher")

    monkeypatch.setattr(review_analysis, "check_report_markdown", reject_joined)
    AnalysisPlan(CLAIM).bind(result, delivered=True, checks=checks, forbidden=("private-value",))
    assert seen == [(FINDING, ("private-value",))]
    assert result["status"] == "completed" and "markdown" not in result
    assert result["report_filter"] == {"action": "withheld", "reason": "dlp"}
    assert (checks.initial_dlp, checks.plan_quote, checks.final_dlp) == (
        "admitted",
        "filtered",
        "filtered",
    )
    assert checks.final_dlp_reason == "forbidden" and checks.omitted_units == 1


def test_comparison_requires_substantive_evidence_in_every_category():
    assert comparison_state(COMPARISON) == "reported"
    for language in ("en", "ru"):
        marker = catalog("reporting", language)["report_quote_omission"]
        assert (
            comparison_state(COMPARISON.replace("The function now returns two.", marker))
            == "unavailable"
        )
        assert (
            comparison_state(
                COMPARISON.replace("The function now returns two.", "- **" + marker + "**")
            )
            == "unavailable"
        )


@pytest.mark.parametrize(
    "heading", ["Summary\n=======", "Summary\n-------", "| A | B |\n|---|---|"]
)
def test_structure_alone_cannot_keep_a_report_or_a_comparison(heading):
    edit = omit_quotes(f"{heading}\n\n{CLAIM}", PlanQuotes(CLAIM), MARKER)
    assert edit.text is None and not edit.incomplete
    assert (
        comparison_state(COMPARISON.replace("The function now returns two.", heading))
        == "unavailable"
    )


def test_indented_sibling_survives_without_inheriting_dependent_children():
    body = f"  - {CLAIM}\n    - Nested material\n  - {OTHER}"
    assert omit_quotes(body, PlanQuotes(CLAIM), MARKER).text == f"- {OTHER}"


@pytest.mark.parametrize("joins", [3, 4])
def test_last_allowed_edit_is_verified_before_failing_closed(joins):
    text = CLAIM
    plan = [CLAIM]
    for i in range(joins):
        left, right = f"Verify stage number {i}", f"before milestone {i}"
        plan.append(f"{left} {right}")
        text = f"{left}\n\n{text}\n\n{right}"
    edit = omit_quotes(f"{text}\n\n{OTHER}", PlanQuotes("\n\n".join(plan)), MARKER)
    assert edit.incomplete is (joins == 4)
    assert edit.text == (OTHER if joins == 3 else None)
