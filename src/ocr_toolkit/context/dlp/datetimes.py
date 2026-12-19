"""Bounded complete calendar timestamps, without source or disclosure authority."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from urllib.parse import unquote

_ISO_DAY = r"\d{4}-\d{2}-\d{2}"
_COUNT_DAY = re.compile(
    rf"(?:\d{{1,2}}(?: {{1,16}}|-)(?P<after>{_ISO_DAY})|(?P<before>{_ISO_DAY}) {{1,16}}\d{{1,2}})"
)
CALENDAR_DAY_PATTERN = rf"(?:{_ISO_DAY}|\d{{2}}\.\d{{2}}\.\d{{4}})"
_DATE_RANGE = re.compile(
    rf"(?P<first>{_ISO_DAY})[ \t]{{0,16}}(?:\.\.\.?|\u2026|\u2013)[ \t]{{0,16}}"
    rf"(?P<last>{_ISO_DAY})"
)
_LOCAL_MARKDOWN_PATH = re.compile(
    r"/?(?:(?:\.{1,2}|[A-Za-z0-9_-][A-Za-z0-9._-]{0,127})/)*"
    r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}\.(?:md|markdown)\Z",
    re.IGNORECASE | re.ASCII,
)
_HIGH_PERCENT_BYTE = re.compile(r"%(?:[89a-fA-F][0-9a-fA-F])")
_DATETIME = re.compile(
    rf"(?P<day>{CALENDAR_DAY_PATTERN})(?:T|[ \t]+)"
    r"(?P<clock>\d{2}:\d{2}(?::\d{2}(?:[.,]\d{1,9})?)?)"
    r"(?P<zone>Z|[ \t]+UTC|[+-]\d{2}:?\d{2})?",
    re.IGNORECASE,
)
_CONTINUED_ZONE = re.compile(r"(?:UTC|Z(?:$|[^a-z]))", re.IGNORECASE)
_WINDOW = 128


def calendar_day(value: str) -> str:
    """Validate ISO or dotted day/month/year with one calendar implementation."""

    value = "".join(str(int(char)) if char.isdecimal() else char for char in value)
    if "." in value:
        value = f"{value[6:10]}-{value[3:5]}-{value[:2]}"
    return date.fromisoformat(value).isoformat()


def _word_part(char: str) -> bool:
    """Recognize Unicode word continuations at numeric token boundaries."""
    return char.isalnum() or unicodedata.category(char).startswith("M")


def complete_count_day(value: str, start: int, end: int) -> bool:
    """Require the entire numeric candidate to be one ISO day and one short count."""
    pair = _COUNT_DAY.fullmatch(value, start, end)
    if pair is None:
        return False
    left = value[start - 1] if start else ""
    tail = value[end : end + 2]
    if left and (_word_part(left) or left in "#%_.:+/-"):
        return False
    if tail and (_word_part(tail[0]) or tail[0] in "_+/-"):
        return False
    if len(tail) == 2 and tail[0] in ".:" and (_word_part(tail[1]) or tail[1] in "_.:+/-"):
        return False
    try:
        calendar_day(pair["before"] or pair["after"])
    except ValueError:
        return False
    return True


def complete_date_range(value: str, start: int, end: int) -> bool:
    """Prove both ISO days within one closed range around the phone candidate."""

    for block in _DATE_RANGE.finditer(
        value, max(0, start - _WINDOW), min(len(value), end + _WINDOW)
    ):
        if not block.start() <= start < end <= block.end():
            continue
        left = value[block.start() - 1] if block.start() else ""
        tail = value[block.end() : block.end() + 2]
        right = tail[:1]
        if left and (_word_part(left) or left in "_.:+/-"):
            continue
        if right and (_word_part(right) or right in "_:+/-\u2026\u2013"):
            continue
        if right == "." and len(tail) == 2 and (_word_part(tail[1]) or tail[1] in "_.:+/-"):
            continue
        try:
            calendar_day(block["first"])
            calendar_day(block["last"])
        except ValueError:
            continue
        return True
    return False


def dated_anchor_phone_view(value: str) -> str:
    """Undo UTF-8 letter escaping in a parsed local Markdown date anchor only."""

    if len(value) > 1024 or "%" not in value:
        return value
    path, separator, fragment = value.partition("#")
    if not separator or (path and not _LOCAL_MARKDOWN_PATH.fullmatch(path)):
        return value
    # The date and any heading ordinal must be present in their literal form.
    # Only the preceding word slug can contribute percent-encoded material.
    raw_date = fragment[-10:]
    if fragment[-11:-10] != "-" or not re.fullmatch(_ISO_DAY, raw_date):
        return value
    raw_slug = fragment[:-11]
    if "%" in _HIGH_PERCENT_BYTE.sub("", raw_slug):
        return value
    try:
        slug = unquote(raw_slug, errors="strict")
        calendar_day(raw_date)
    except ValueError:
        return value
    words = slug.split("-")
    if re.fullmatch(r"[0-9]{1,3}", words[0]):
        words = words[1:]
    if not words or any(
        not word
        or not word[0].isalpha()
        or any(
            not char.isalpha() and not unicodedata.category(char).startswith("M") for char in word
        )
        or word.casefold() in {"contact", "phone", "telephone", "tel", "call"}
        for word in words
    ):
        return value
    return f"{path}#{slug}-{raw_date}"


def complete_datetime(value: str, start: int, end: int) -> bool:
    """Recognize a whole parsed timestamp containing this entire numeric candidate."""

    for block in _DATETIME.finditer(value, max(0, start - _WINDOW), min(len(value), end + _WINDOW)):
        if not block.start() <= start < end <= block.end():
            continue
        left = value[block.start() - 1] if block.start() else ""
        tail = value[block.end() : block.end() + _WINDOW]
        if block.end() + len(tail) < len(value) and "utc".startswith(tail.lstrip(" \t").casefold()):
            # Empty or partial zone tokens at the read boundary remain unknown.
            continue
        right = tail[:1]
        if left and (_word_part(left) or left in "_.:+/-"):
            continue
        if right and (_word_part(right) or right in "_+/-"):
            continue
        if right == ":":
            remainder = tail[1:]
            separated = bool(remainder) and (
                remainder[0].isspace()
                or (remainder.startswith("\\") and remainder[1:2] in {"n", "r", "t"})
            )
            # Prose punctuation may precede real or escaped whitespace. Do not
            # decode material or extend the proof span over that separator.
            if not separated and (remainder or not block["zone"]):
                continue
        if right == "." and len(tail) > 1 and (_word_part(tail[1]) or tail[1] in "_.:+/-"):
            continue
        if _CONTINUED_ZONE.match(tail.lstrip(" \t")):
            continue
        if int(block["clock"][:2]) > 23:
            # Some supported stdlib versions normalize 24:00 to the next day.
            # This grammar qualifies only an explicit same-day wall clock.
            continue
        zone = (block["zone"] or "").strip().upper()
        if zone in {"Z", "UTC"}:
            zone = "+00:00"
        elif zone:
            digits = zone[1:].replace(":", "")
            # fromisoformat normalizes offset minute overflow; reject it instead.
            if int(digits[:2]) > 23 or int(digits[2:]) > 59:
                continue
        try:
            token = f"{calendar_day(block['day'])}T{block['clock']}{zone}"
            # PHONE_RE recognizes every Unicode decimal digit. Preserve that
            # semantic domain while feeding the ASCII-only calendar parser;
            # no code-point positions are changed for containment checks.
            token = "".join(str(int(char)) if char.isdecimal() else char for char in token)
            datetime.fromisoformat(token)
        except ValueError:
            continue
        return True
    return False
