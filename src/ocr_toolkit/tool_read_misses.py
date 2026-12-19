"""Classify the two exact terminal file-read diagnostics qualified for native OCR."""

from __future__ import annotations

import json
import re
from typing import Literal

from ocr_toolkit.native_capabilities import supports_native_capability
from ocr_toolkit.review_range import ReviewRange

ReadMissKind = Literal["missing_file", "past_end"]

_PAST_END = re.compile(
    r'file "([^"\r\n]+)" has only (0|[1-9][0-9]{0,18}) lines, requested range ([1-9][0-9]{0,18})-([1-9][0-9]{0,18})'
)
_MAX_LINE_NUMBER = (1 << 63) - 1


def _unique_arguments(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate native file read arguments")
    return result


def _line_number(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= _MAX_LINE_NUMBER:
        return value
    return None


def classify_read_miss(
    *,
    native_version: str | None,
    review_range: ReviewRange | None,
    tool: str,
    arguments: object,
    error: str,
) -> ReadMissKind | None:
    """Bind the final diagnostic to the actual request and admitted head range."""

    if (
        tool != "file_read"
        or review_range is None
        or not supports_native_capability(native_version, "file_read_misses")
        or not isinstance(arguments, str)
    ):
        return None
    try:
        request = json.loads(arguments, object_pairs_hook=_unique_arguments)
    except (ValueError, RecursionError):
        return None
    if (
        not isinstance(request, dict)
        or request.keys() - {"file_path", "side", "start_line", "end_line"}
        or request.get("side", "new") != "new"
    ):
        return None
    path = request.get("file_path")
    if (
        not isinstance(path, str)
        or any(part in {"", ".", ".."} for part in path.split("/"))
        or any(c in '"\\' or ord(c) < 32 or ord(c) == 127 for c in path)
    ):
        return None
    start, end = (_line_number(request.get(name)) for name in ("start_line", "end_line"))
    if ("start_line" in request and start is None) or ("end_line" in request and end is None):
        return None
    if start is not None and end is not None and start > end:
        return None
    if error == f'file "{path}" does not exist in revision {review_range.head}.':
        return "missing_file"
    match = _PAST_END.fullmatch(error)
    if (
        match is not None
        and match[1] == path
        and start is not None
        and end is not None
        and (int(match[3]), int(match[4])) == (start, end)
        and int(match[2]) < start
    ):
        return "past_end"
    return None
