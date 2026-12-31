"""Protect publication boundaries when input changes after decoding."""

from urllib.parse import quote

import pytest

from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import ForbiddenValue, admission, check_text
from ocr_toolkit.context.dlp.admission import TextSink
from ocr_toolkit.context.dlp.projection import decoded_markup_material

_BUDGETS = TextBudgets(10_000, 40_000, 100)


@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
@pytest.mark.parametrize(
    ("text", "admitted"),
    [
        ("12 tests passed without the `EXAMPLE_TOKEN` variable.", True),
        ("Без переменной `EXAMPLE_TOKEN` прошло 12 тестов.", True),
        ("Run without `EXAMPLE_TOKEN`: 12 tests passed.", False),
        ("`EXAMPLE_TOKEN`: 12 тестов пройдено", False),
        ("`EXAMPLE_TOKEN`: 12", False),
        ("12 tests passed without `EXAMPLE_TOKEN`. PASSWORD=synthetic-value", False),
    ],
)
def test_test_counts_remain_publishable_without_ambiguous_value_bindings(sink, text, admitted):
    """Exercise the recommended wording and its credential-shaped controls."""
    result = check_text(text, budgets=_BUDGETS, publication=True, sink=sink, enabled=True)
    assert result.admitted is admitted
    assert result.text == (text if admitted else None)
    if not admitted:
        assert result.reason == "secret"


@pytest.mark.parametrize(
    ("value", "max_lines", "context", "publication"),
    (
        ("first&#10;second", 1, ("admitted", None), ("limit", "lines")),
        ("first#10;second", 1, ("limit", "lines"), ("limit", "lines")),
        ("first#0;second", 2, ("invalid_text", "mermaid"), ("invalid_text", "mermaid")),
        ("phase#65039;", 2, ("admitted", None), ("laundering", "display_control")),
        ("flight \u2708#65039; ready", 2, ("admitted", None), ("admitted", None)),
    ),
)
def test_decoded_controls_and_line_budgets_are_checked_at_their_sink(
    value, max_lines, context, publication
):
    budgets = TextBudgets(100, 400, max_lines)
    for publishing, expected in ((False, context), (True, publication)):
        result = check_text(value, budgets=budgets, publication=publishing, enabled=True)
        assert (result.reason, result.detector) == expected
        assert result.text == (value if result.admitted else None)


def test_forbidden_attribution_includes_independently_decoded_destinations():
    value = "[Guide](./covered%20private%20details) and #79;perator blind reference"
    forbidden = (
        ForbiddenValue("covered private details", "forge_discussions"),
        ForbiddenValue("Operator blind reference", "external_context"),
    )
    for publication, sources in (
        (False, ("external_context",)),
        (True, ("external_context", "forge_discussions")),
    ):
        result = check_text(
            value, budgets=_BUDGETS, publication=publication, forbidden=forbidden, enabled=True
        )
        assert (result.admitted, result.reason, result.detector, result.text) == (
            False,
            "forbidden",
            "forbidden_matcher",
            None,
        )
        assert result.source_classes == sources


def test_percent_decoding_and_unicode_compatibility_cannot_hide_a_credential():
    encoded = quote(
        "\uff50\uff41\uff53\uff53\uff57\uff4f\uff52\uff44\uff1dmeridian-synthetic-value"
    )
    value = f"[Guide](./{encoded})"
    result = check_text(value, budgets=_BUDGETS, publication=True, enabled=True)
    assert (result.admitted, result.reason, result.detector, result.text) == (
        False,
        "secret",
        "compatible_markup",
        None,
    )


@pytest.mark.parametrize("sink", ("publication", "model_egress"))
@pytest.mark.parametrize(
    "value",
    (
        "('https://one.invalid/?%70assword=','https://two.invalid/?%74oken=')",
        "['https://one.invalid/?%70assword=','https://two.invalid/?%74oken=']",
        "'https://one.invalid/?%70assword=';'mailto:guide%252520name'",
    ),
)
def test_adjacent_quoted_urls_are_decoded_independently(value, sink):
    checked = check_text(value, budgets=_BUDGETS, enabled=True, **{sink: True})
    assert checked.admitted and checked.text == value


def test_adjacent_quoted_url_material_retains_apostrophes_inside_each_destination():
    value = "('https://one.invalid/reader's%20guide','https://two.invalid/editor's%20guide')"
    individual, joined = decoded_markup_material(value, value)
    assert individual == (
        "https://one.invalid/reader's guide",
        "https://two.invalid/editor's guide",
    )
    assert joined == ("https://one.invalid/reader's guide','https://two.invalid/editor's guide",)


def test_adjacent_quoted_urls_keep_whole_view_for_forbidden_attribution():
    value = "('https://one.invalid/sample-%65nd','https://two.invalid/guide%20name')"
    checked = check_text(
        value,
        budgets=_BUDGETS,
        publication=True,
        forbidden=(
            ForbiddenValue("end','https://two", "external_context"),
            ForbiddenValue("guide name", "forge_discussions"),
        ),
        enabled=True,
    )
    assert (checked.admitted, checked.reason, checked.detector, checked.source_classes) == (
        False,
        "forbidden",
        "forbidden_matcher",
        ("external_context", "forge_discussions"),
    )


@pytest.mark.parametrize(
    ("encoded", "detector"), (("%65nd", "decoded_markup"), ("%EF%BD%85nd", "compatible_markup"))
)
def test_adjacent_quoted_urls_keep_whole_view_for_known_secrets(monkeypatch, encoded, detector):
    monkeypatch.setenv("OCR_LLM_TOKEN", "end','https://two")
    value = f"('https://one.invalid/sample-{encoded}','https://two.invalid/guide%20name')"
    checked = check_text(value, budgets=_BUDGETS, model_egress=True, enabled=True)
    assert (checked.admitted, checked.reason, checked.detector, checked.text) == (
        False,
        "secret",
        detector,
        None,
    )
    harmless = "('https://one.invalid/?%70assword=','https://two.invalid/?%74oken=')"
    admitted = check_text(harmless, budgets=_BUDGETS, model_egress=True, enabled=True)
    assert admitted.admitted and admitted.text == harmless


@pytest.mark.parametrize(
    ("first", "second", "reason", "detector"),
    (
        ("contact%40example.invalid", "guide%20name", "pii", "email:decoded_markup"),
        ("guide%20name", "contact%40example.invalid", "pii", "email:decoded_markup"),
        ("guide%20name", "guide%25252520name", "limit", "representation"),
    ),
)
def test_adjacent_quoted_urls_keep_each_decoded_material_check(first, second, reason, detector):
    value = f"('https://one.invalid/{first}','https://two.invalid/{second}')"
    checked = check_text(value, budgets=_BUDGETS, publication=True, enabled=True)
    assert (checked.admitted, checked.reason, checked.detector, checked.text) == (
        False,
        reason,
        detector,
        None,
    )


@pytest.mark.parametrize(
    "value",
    (
        "('https://one.invalid/?%70assword=','not-a-url')",
        "('https://one.invalid/?%70assword=','https://two.invalid/guide%20name','not-a-url')",
        "('https://one.invalid/?%70assword=\\','https://two.invalid/guide%20name')",
        "('https://one.invalid/?%70assword=''https://two.invalid/guide%20name')",
        "('https://one.invalid/?%70assword=','https://two.invalid/guide%20name)[0]",
        "('https://one.invalid/?%70assword=','https://two.invalid/guide%20name' + tail)",
    ),
)
def test_ambiguous_adjacent_url_material_remains_conservatively_checked(value):
    checked = check_text(value, budgets=_BUDGETS, publication=True, enabled=True)
    assert (checked.admitted, checked.reason, checked.text) == (False, "secret", None)


def test_forbidden_comparison_budget_fails_closed_before_publication(monkeypatch):
    candidate = "a" * 8000
    forbidden = ("b" * 8000,)
    admitted = check_text(
        candidate, budgets=_BUDGETS, publication=True, forbidden=forbidden, enabled=True
    )
    assert admitted.admitted and admitted.text == candidate

    monkeypatch.setattr(admission, "MAX_FORBIDDEN_MATCH_WORK", 100)
    result = check_text(
        candidate, budgets=_BUDGETS, publication=True, forbidden=forbidden, enabled=True
    )
    assert (result.admitted, result.reason, result.detector, result.text) == (
        False,
        "limit",
        "forbidden_matcher",
        None,
    )


def test_malformed_url_escape_does_not_inherit_the_literal_percent_exception():
    malformed = "[Guide](reference%ZZ.md)"
    literal = "[Guide](reference%25.md)"
    result = check_text(malformed, budgets=_BUDGETS, publication=True, enabled=True)
    assert (result.admitted, result.reason, result.detector) == (
        False,
        "laundering",
        "markdown_destination",
    )
    assert check_text(literal, budgets=_BUDGETS, publication=True, enabled=True).text == literal


def test_dated_link_projection_still_budgets_the_escaped_html_token():
    url = "#8-замер-2026-11-30"
    value = f"[Guide]({url}) <!-- " + "<>" * 16 + " -->"
    tight = TextBudgets(len(value), _BUDGETS.max_bytes, _BUDGETS.max_lines)
    rejected = check_text(value, budgets=tight, publication=True, enabled=True)
    assert (rejected.admitted, rejected.reason, rejected.detector, rejected.text) == (
        False,
        "limit",
        "representation",
        None,
    )
    admitted = check_text(value, budgets=_BUDGETS, publication=True, enabled=True)
    assert admitted.admitted and admitted.text is not None
    assert url in admitted.text and "<!--" not in admitted.text


@pytest.mark.parametrize(
    "value",
    (
        "path/2026-11-03..2026-11-30",
        "2026-11-03..2026-11-30-",
        "2026-11-03..2026-11-30.:tail",
        "Read [guide](<#8 measure-замер-2026-11-30>)",
    ),
)
def test_date_proofs_do_not_extend_to_adjacent_url_or_numeric_syntax(value):
    result = check_text(value, budgets=_BUDGETS, publication=True, enabled=True)
    assert (result.admitted, result.reason, result.detector) == (False, "pii", "phone:normalized")


def test_markdown_interpretation_does_not_consume_email_search_timeout(monkeypatch):
    from ocr_toolkit.context.dlp import email

    pattern = email.EMAIL_RE
    interpret = email.interpret_markdown
    parsing = False

    class TimedSearch:
        @staticmethod
        def finditer(value, *, timeout):
            assert timeout == 0.05
            for match in pattern.finditer(value, timeout=timeout):
                if parsing:
                    raise TimeoutError
                yield match

    def parse(value):
        nonlocal parsing
        parsing = True
        return interpret(value)

    monkeypatch.setattr(email, "EMAIL_RE", TimedSearch)
    monkeypatch.setattr(email, "interpret_markdown", parse)
    text = "中中Ω " + " &amp; ".join(["`@mr.bot resolve`"] * 8)
    assert not email.contains_email(text, markdown=True)
    parsing = False
    assert email.contains_email(text + " author@example.invalid", markdown=True)
    # A timeout in the search itself must still withhold the entire input.
    parsing = True
    result = check_text(text, budgets=_BUDGETS, publication=True)
    assert not result.admitted and result.reason == "limit" and result.text is None
