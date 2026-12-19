"""Recognize complete literal binary-size assignments for phone interpretation."""

from __future__ import annotations

import re

from ocr_toolkit.context.dlp.contact_labels import _contact_context, _explicit_context
from ocr_toolkit.context.dlp.decoding import _technical_decode, bounded_nfkc
from ocr_toolkit.context.dlp.markup import interpret_markdown, strip_format_markers

_INTEGER = r"[1-9][0-9]{0,4}"
_OPERATOR = r"[ \t]{1,8}\*\*?[ \t]{1,8}"
_ASSIGNMENT = re.compile(
    rf"(?P<name>[A-Za-z_][A-Za-z0-9_]{{0,63}})[ \t]{{0,8}}=[ \t]{{0,8}}"
    rf"(?P<expression>{_INTEGER}(?:{_OPERATOR}{_INTEGER}){{1,3}})"
)
_OPERATORS = re.compile(_OPERATOR)


def _assignment_phone_view(value: str) -> str:
    assignment = _ASSIGNMENT.fullmatch(value)
    if assignment is None or _explicit_context(value, assignment.start("expression")):
        return value
    expression = assignment["expression"]
    operands = [int(token) for token in _OPERATORS.split(expression)]
    name = assignment["name"]
    # A byte constant can use a short binary coefficient with one KiB scale
    # or a short decimal coefficient with two explicit scales (MiB).
    byte_limit = (
        name.isupper()
        and name.endswith("_BYTES")
        and not any(_contact_context(part) for part in name.split("_"))
        and "**" not in expression
        and operands[0] < 1000
        and (
            (operands[1:] == [1024] and operands[0] & (operands[0] - 1) == 0)
            or operands[1:] == [1024, 1024]
        )
    )
    if not byte_limit and (
        sum(operand >= 1024 for operand in operands) < 2
        or any(operand & (operand - 1) for operand in operands)
    ):
        return value
    return value[: assignment.start("expression")] + expression.replace("*", "\u00d7")


def binary_size_phone_view(value: str, *, prose: bool) -> str:
    """Keep operators in complete standalone or exact inline code assignments."""
    whole = _assignment_phone_view(value)
    if whole != value or not prose or "`" not in value or "*" not in value:
        return whole
    parts = []
    cursor = 0
    for opening, start, end in interpret_markdown(value).exact_code_bodies:
        if start < cursor or _explicit_context(value, opening):
            continue
        # Decode and normalize only the adjacent label window. Exact original
        # delimiters and assignment bytes still supply the arithmetic proof.
        prefix = value[max(0, opening - 256) : opening]
        canonical = strip_format_markers(bounded_nfkc(_technical_decode(prefix), original=prefix))
        if _explicit_context(canonical, len(canonical)):
            continue
        fragment = value[start:end]
        candidate = _assignment_phone_view(fragment)
        if candidate != fragment:
            parts.extend((value[cursor:start], candidate))
            cursor = end
    if not parts:
        return value
    parts.append(value[cursor:])
    return "".join(parts)
