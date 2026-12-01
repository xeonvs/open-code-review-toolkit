"""Verify narrow arithmetic interpretation and unchanged material checks."""

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.context.code_text import TextSink
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import check_text
from ocr_toolkit.evidence.opaque_code import prove_opaque_code

BUDGETS = TextBudgets(20_000, 80_000, 300)


@pytest.mark.parametrize(
    "value",
    [
        "MAX_SCAN_BYTES = 16 * 1024 * 1024",
        "x = 1024 * 1024",
        "x = 1024 ** 1024",
        "cache_size=8 * 2 * 2048 * 4096",
    ],
)
@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
def test_complete_binary_size_assignment_preserves_published_text(value, sink):
    result = check_text(value, budgets=BUDGETS, publication=True, sink=sink)
    assert result.admitted
    assert result.text == value


@pytest.mark.parametrize(
    "value",
    [
        "phone = 16 * 1024 * 1024",
        "officePhoneNumber = 1024 * 1024",
        "value = 202 * 555 * 1114",
        "value = 256 * 512 * 1024",
        "value = 1024 *555-0114",
        "value = 1024 * 1024; +7 912 345-67-89",
        "Contact 202 555-0114.\nvalue = 1024 * 1024",
        "value = 1024 * 1024\n202 555-0114",
        'value = "1024 * 1024"',
        "value: 1024 * 1024",
        "1024 * 1024",
        "value = 01024 * 1024",
        "value = 1001 * 2001",
        "value = 2 * 2 * 2 * 1024 * 1024",
    ],
)
@pytest.mark.parametrize("sink", [TextSink.PROSE, TextSink.LITERAL_CODE])
def test_ambiguous_numbers_and_separate_contacts_remain_phone_candidates(value, sink):
    result = check_text(value, budgets=BUDGETS, publication=True, sink=sink)
    assert (result.admitted, result.reason) == (False, "pii")
    assert result.detector is not None and result.detector.startswith("phone:")


def test_binary_size_syntax_does_not_change_configured_value_checks(monkeypatch):
    value = "MAX_SCAN_BYTES = 16 * 1024 * 1024"
    monkeypatch.setenv("OCR_LLM_TOKEN", value)
    result = check_text(value, budgets=BUDGETS, publication=True)
    assert (result.admitted, result.reason) == (False, "secret")


@pytest.mark.parametrize(
    "value",
    [
        "Preserve the limit when changing `MAX_SCAN_BYTES = 16 * 1024 * 1024`.",
        "Use `x = 1024 * 1024` and `y = 1024 ** 1024`.",
        "The value uses **`x = 1024 * 1024`**.",
    ],
)
def test_complete_inline_assignment_in_review_prose(value):
    result = check_text(value, budgets=BUDGETS, publication=True)
    assert result.admitted
    assert result.text == value


@pytest.mark.parametrize(
    "value",
    [
        "Preserve the limit when changing `MAX_SCAN_BYTES = 16 * 1024 * 1024.",
        "`x = 1024 *\n1024`",
        "Phone: `x = 1024 * 1024`",
        "Call **`x = 1024 * 1024`**",
        "**Phone:** `x = 1024 * 1024`",
        "`x = 1024 * 1024` and Contact 202 555-0114.",
        "`x = 1024 * 1024` and `202 *555-0114`.",
    ],
)
def test_inline_qualification_preserves_other_contacts_and_requires_exact_body(value):
    result = check_text(value, budgets=BUDGETS, publication=True)
    assert (result.admitted, result.reason) == (False, "pii")


@pytest.mark.parametrize(
    "label",
    [
        "Ph&#111;ne:",
        "Phone&#58;",
        "\uff30\uff48\uff4f\uff4e\uff45\uff1a",
        "**Ph&amp;#111;ne\uff1a**",
    ],
)
def test_inline_qualification_respects_canonical_contact_labels(label):
    result = check_text(f"{label} `x = 1024 * 1024`", budgets=BUDGETS, publication=True)
    assert (result.admitted, result.reason) == (False, "pii")
    assert result.detector is not None and result.detector.startswith("phone:")


def test_canonical_noncontact_prose_keeps_exact_inline_assignment():
    value = "Size&#58; `x = 1024 * 1024`"
    result = check_text(value, budgets=BUDGETS, publication=True)
    assert result.admitted
    assert result.text == value


def test_finding_preserves_prose_and_separate_proven_multiline_code():
    excerpt = "    size = 16 * 1024 * 1024\n    return size + 8"
    source = f"def scan():\n{excerpt}\n"
    finding = {
        "path": "example.py",
        "start_line": 2,
        "end_line": 3,
        "content": "Preserve the limit when changing `size = 16 * 1024 * 1024`.",
        "existing_code": excerpt,
    }
    proof = prove_opaque_code(finding, "example.py", lambda _path: source)
    assert proof.existing_context is not None and proof.existing_context.operator_spans
    result, publication, filtered = review_runner._publication_projection(
        {"status": "success", "warnings": [], "comments": [finding]},
        forbidden=(),
        allowed_tools=frozenset(),
        code_proof=lambda _finding: proof,
    )
    assert not filtered and publication["state"] == "passed"
    assert result["comments"] == [finding]


def test_diagram_label_has_no_literal_assignment_role():
    result = check_text(
        "value = 1024 * 1024",
        budgets=BUDGETS,
        publication=True,
        sink=TextSink.DIAGRAM_LABEL,
    )
    assert (result.admitted, result.reason) == (False, "pii")
