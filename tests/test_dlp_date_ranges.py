"""Verify date ranges and dated destinations through publication admission."""

import pytest

from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import check_text
from ocr_toolkit.context.dlp.datetimes import dated_anchor_phone_view

_BUDGETS = TextBudgets(20_000, 80_000, 300)
_SINKS = (TextSink.PROSE, TextSink.LITERAL_CODE)


@pytest.mark.parametrize("sink", _SINKS)
@pytest.mark.parametrize(
    "value",
    (
        "8-2026-11-30",
        "99 2024-02-29",
        "2024-02-29 1.",
        "§\uff17 \uff12\uff10\uff12\uff16-\uff10\uff11-\uff11\uff15",
    ),
)
def test_count_and_complete_day(value, sink):
    assert check_text(value, budgets=_BUDGETS, publication=True, sink=sink).admitted


@pytest.mark.parametrize("sink", _SINKS)
@pytest.mark.parametrize(
    "value",
    (
        "7 2025-02-29",
        "2024-02-30 1",
        "8-2026-13-31",
        "8-2026-11-3",
        "8-2026-11-301",
        "2026-11-30 122",
        "122 2026-11-30",
        "2026-11-30-8",
        "7 2026-01-15 3",
        "7 2026-01-15.8",
        "7 2026-01-15/2",
        "7 2026-01-15:9",
        "7 2026-01-15 555 0114",
        "+8-2026-11-30",
        "phone: 7 2026-01-15",
        "tel: 2026-01-15 12",
        "contact **7 2026-01-15**",
        "phone: \uff17 \uff12\uff10\uff12\uff16-\uff10\uff11-\uff11\uff15",
        "#8-2026-11-30",
        "%80-2026-11-30",
    ),
)
def test_date_pair_refuses_contact_continuation_and_incomplete_day(value, sink):
    decision = check_text(value, budgets=_BUDGETS, publication=True, sink=sink)
    assert not decision.admitted and decision.reason == "pii"


def test_repeated_count_day_keeps_last_contact_protected():
    repeated = "7 2026-01-15; " * 900
    assert check_text(repeated, budgets=_BUDGETS, publication=True).admitted
    assert not check_text(
        repeated + "phone: 7 2026-01-15", budgets=_BUDGETS, publication=True
    ).admitted


@pytest.mark.parametrize("sink", _SINKS)
@pytest.mark.parametrize(
    "value",
    (
        "| Period | 2026-11-03…2026-11-30 |",
        "2026-11-03..2026-11-30",
        "(2026-11-03 ... 2026-11-30).",
        "2026-11-03 \u2013 2026-11-30",
        "2024-02-29 &hellip; 2024-03-01",
        "\uff12\uff10\uff12\uff16-\uff11\uff11-\uff10\uff13.."
        "\uff12\uff10\uff12\uff16-\uff11\uff11-\uff13\uff10",
        "\u0662\u0660\u0662\u0666-\u0661\u0661-\u0660\u0663.."
        "\u0662\u0660\u0662\u0666-\u0661\u0661-\u0663\u0660",
    ),
)
def test_complete_iso_date_ranges_survive_publication(value, sink):
    assert check_text(value, budgets=_BUDGETS, publication=True, sink=sink).admitted


@pytest.mark.parametrize("sink", _SINKS)
@pytest.mark.parametrize(
    "value",
    (
        "2026-02-29..2026-11-30",
        "2026-11-03…2026-13-30",
        "2026-11-03....2026-11-30",
        "2026-11-03..2026-11-30-555",
        "2026-11-03..2026-11-30.555",
        "12026-11-03..2026-11-30",
        "phone: 2026-11-03..2026-11-30",
        "telephone number 2026-11-03…2026-11-30",
        "contact = '2026-11-03 ... 2026-11-30'",
        "2026-11-03..2026-11-30, +7 912 345-67-89",
        "2026-11-03..2026-11-30 912-345-6789",
        "phone: 8-2026-11-30",
    ),
)
def test_date_range_proof_preserves_ambiguous_values_and_contact_intent(value, sink):
    result = check_text(value, budgets=_BUDGETS, publication=True, sink=sink)
    assert (result.admitted, result.reason) == (False, "pii")


@pytest.mark.parametrize(
    "value",
    (
        "[§8](../../BUDGET.md#8-замер-2026-11-30)",
        "[§8](../../BUDGET.md#8-measured-2026-11-30)",
        "[Section](#замер-2024-02-29)",
        "[Section][measurement]\n\n[measurement]: ./guide.markdown#8-замер-2026-11-30",
    ),
)
def test_local_markdown_dates_survive_phone_views(value):
    assert check_text(value, budgets=_BUDGETS, publication=True).admitted


@pytest.mark.parametrize(
    ("value", "sink"),
    (
        ("2026-11-03…2026-11-30", TextSink.PROSE),
        ("2026-11-03..2026-11-30", TextSink.LITERAL_CODE),
        ("[§8](../../BUDGET.md#8-замер-2026-11-30)", TextSink.PROSE),
        (
            "[Section][measurement]\n\n[measurement]: ./guide.markdown#8-замер-2026-11-30",
            TextSink.PROSE,
        ),
        ("[measurement]: ./guide.markdown#8-замер-2026-11-30", TextSink.PROSE),
    ),
)
def test_new_date_interpretation_applies_only_to_publication(value, sink):
    context = check_text(value, budgets=_BUDGETS, publication=False, sink=sink)
    assert (context.admitted, context.reason) == (False, "pii")
    assert check_text(value, budgets=_BUDGETS, publication=True, sink=sink).admitted


@pytest.mark.parametrize(
    "value",
    (
        "[§8](../../BUDGET.md#8-замер-2026-11-30) <b>Details</b>",
        "[Section][measurement] <b>Details</b>\n\n"
        "[measurement]: ./guide.markdown#8-замер-2026-11-30",
    ),
)
def test_dated_destinations_survive_rewritten_prose_and_its_material_recheck(value):
    result = check_text(value, budgets=_BUDGETS, publication=True)
    assert result.admitted and result.text is not None
    assert "<b>" not in result.text
    assert "#8-замер-2026-11-30" in result.text


@pytest.mark.parametrize(
    "value",
    (
        "[§8](#8-2026-11-30)",
        "[§8](#8-замер-2026-13-30)",
        "[Section](https://example.invalid/guide.md#8-замер-2026-11-30)",
        '[Section](#8-замер-2026-11-30 "+7 912 345-67-89")',
        "[Section](#8-замер-2026-11-30); phone: 8-2026-11-30",
        "[Section](#8-%D0%B7%D0%B0%D0%BC%D0%B5%D1%80-2026-11-30)",
        "[Section](#8-%D0%B7%D0%B0%D0%BC%D0%B5%D1%80-%31-812-555-0114)",
    ),
)
def test_markdown_dates_do_not_admit_other_contact_material(value):
    result = check_text(value, budgets=_BUDGETS, publication=True)
    assert (result.admitted, result.reason) == (False, "pii")


@pytest.mark.parametrize(
    "value",
    (
        "//example.invalid/guide.md#%D1%80-2026-11-30",
        "guide.txt#%D1%80-2026-11-30",
        "guide.md?q=lookup#%D1%80-2026-11-30",
        "guide.md#%D1%80-%32%30%32%36-11-30",
        "guide.md#%D1%80-2026-02-29",
        "guide.md#%D1%80-2026-11-30-1",
        "guide.md#%D1%80-phone-2026-11-30",
        "guide.md#%FF-2026-11-30",
        "guide.md#%E2%80%8B-2026-11-30",
        "guide.md#%D1%80-555-2026-11-30",
    ),
)
def test_date_anchor_phone_view_requires_a_closed_local_destination(value):
    assert dated_anchor_phone_view(value) == value
