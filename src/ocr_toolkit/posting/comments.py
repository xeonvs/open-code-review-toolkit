"""Finding content checks and shared report value normalization for posting."""

import re

from ocr_toolkit.reporting.text import (
    clean_text,
    code_text,
    comment_line,
    compact_control_text,
    compact_escaped_text,
    compact_text,
    line_number,
)

__all__ = [
    "clean_text",
    "code_text",
    "comment_line",
    "compact_control_text",
    "compact_escaped_text",
    "compact_text",
    "line_number",
    "stub_content",
]


def stub_content(value: object) -> bool:
    """Reject only whole stubs or text without any Unicode letters."""

    return (
        not isinstance(value, str)
        or not any(map(str.isalpha, value))
        or re.fullmatch(r"[\W_]*(?:placeholder|todo|tbd|n/a)[\W_]*", value, re.IGNORECASE)
        is not None
    )
