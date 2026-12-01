"""Recognize complete literal binary-size assignments for phone interpretation."""

from __future__ import annotations

import re

from ocr_toolkit.context.dlp.contact_labels import _explicit_context
from ocr_toolkit.context.dlp.decoding import _technical_decode, bounded_nfkc
from ocr_toolkit.context.dlp.markup import interpret_markdown, strip_format_markers

_INTEGER = r"[1-9][0-9]{0,4}"
_OPERATOR = r"[ \t]{1,8}\*\*?[ \t]{1,8}"
_ASSIGNMENT = re.compile(
    rf"[A-Za-z_][A-Za-z0-9_]{{0,63}}[ \t]{{0,8}}=[ \t]{{0,8}}"
    rf"(?P<expression>{_INTEGER}(?:{_OPERATOR}{_INTEGER}){{1,3}})"
)
_OPERATORS = re.compile(_OPERATOR)


def _assignment_phone_view(value: str) -> str:
    assignment = _ASSIGNMENT.fullmatch(value)
    if assignment is None or _explicit_context(value, assignment.start("expression")):
        return value
    expression = assignment["expression"]
    operands = [int(token) for token in _OPERATORS.split(expression)]
    # Require two four-digit-or-larger scale factors so short telephone groups
    # cannot gain authority merely from ASCII stars in an assignment.
    if sum(operand >= 1024 for operand in operands) < 2 or any(
        operand & (operand - 1) for operand in operands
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
