"""Remove protected Analysis quotes without rewriting surviving observations."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass

from ocr_toolkit.analysis_quotes import PlanQuotes
from ocr_toolkit.common.markdown import markdown_fence_transition
from ocr_toolkit.review_analysis import MAX_REPORT_OMISSIONS

_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]|$)")
_UNDERLINE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_ITEM = re.compile(r"^( {0,3})(?:[-+*]|[0-9]{1,9}[.)])[ \t]+\S")
_TABLE_DELIMITER = re.compile(r"^\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)+\|?$")
_FRAGMENT = re.compile(
    r"(?P<prefix>[^`“”\u2018\u2019\"<>\[\]\\|:#\n]+[.!?] +)"
    r"(?P<quote>“[^“”\n]+”|\u2018[^\u2018\u2019\n]+\u2019|\"[^\"\n]+\"|`[^`\n]+`)[.!?]?"
)
_DEPENDENCY = re.compile(
    r"\b(?:if|unless|except|only|provided|because|therefore|hence|not|never"
    r"|если|кроме|только|поэтому|поскольку|не|никогда)\b",
    re.I,
)
_NOTICE_MARKUP = re.compile(r"^\s*(?:[-+*>]|[0-9]{1,9}[.)])\s+")


@dataclass(frozen=True, slots=True)
class _Block:
    start: int
    end: int
    heading_level: int = 0
    can_split_quote: bool = False
    rows: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True, slots=True)
class QuoteEdit:
    """Fixed result facts with the surviving text only when useful content exists."""

    text: str | None
    omissions: int = 0
    incomplete: bool = False


def omit_quotes(text: str, quotes: PlanQuotes, marker: str) -> QuoteEdit:
    """Try fragment, block, then section removal with bounded retries across joins."""
    omissions = 0
    for _ in range(4):
        spans = _original_spans(text, quotes)
        if not spans:
            return QuoteEdit(
                text if not omissions or substantive(text, (marker,)) else None, omissions
            )
        blocks = tuple(_blocks(text))
        if not blocks:
            return QuoteEdit(None, omissions, incomplete=True)
        edits = _edits(text, blocks, spans, marker)
        omissions += len(edits)
        if not edits or omissions > MAX_REPORT_OMISSIONS:
            return QuoteEdit(None, incomplete=True)
        parts = []
        previous = 0
        for start, end, replacement in edits:
            parts.extend((text[previous:start], replacement))
            previous = end
        parts.append(text[previous:])
        text = "".join(parts).strip()
    if not quotes.matches(text):
        return QuoteEdit(text if substantive(text, (marker,)) else None, omissions)
    return QuoteEdit(None, omissions, incomplete=True)


def substantive(text: str, markers: tuple[str, ...]) -> bool:
    """Require prose or code beyond structural Markdown and omission notices."""
    for block in _blocks(text):
        if block.heading_level:
            continue
        lines = text[block.start : block.end].splitlines()
        if len(lines) >= 2 and "|" in lines[0] and _TABLE_DELIMITER.fullmatch(lines[1]):
            lines = lines[2:]
        if _useful_lines(lines, markers):
            return True
    return False


def _useful_lines(lines: list[str], markers: tuple[str, ...]) -> bool:
    fence = None
    for line in lines:
        fence, boundary = markdown_fence_transition(line, fence)
        candidate = _NOTICE_MARKUP.sub("", line).strip(" *`_[]\t")
        if boundary or candidate in markers or _HEADING.match(line) or _UNDERLINE.fullmatch(line):
            continue
        if any(character.isalnum() for character in line):
            return True
    return False


def _original_spans(text: str, quotes: PlanQuotes) -> list[tuple[int, int]]:
    # Retain just the furthest end per normalized start. Repeated matches at
    # the same position should not allocate or count as separate omissions.
    normalized_ends: dict[int, int] = {}
    for start, end in quotes.spans(text):
        normalized_ends[start] = max(normalized_ends.get(start, 0), end)
    if not normalized_ends:
        return []
    offsets = []
    for word in re.finditer(r"\S+", text):
        if offsets:
            offsets.append(offsets[-1] + 1)
        offsets.extend(range(*word.span()))
    spans: list[tuple[int, int]] = []
    for start, end in sorted(normalized_ends.items()):
        # A matched window may begin or end with a collapsed separator. A
        # separator alone does not implicate the adjacent Markdown unit.
        if text[offsets[start]].isspace():
            start += 1
        if text[offsets[end - 1]].isspace():
            end -= 1
        low, high = offsets[start], offsets[end - 1] + 1
        if spans and low < spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], high))
        else:
            spans.append((low, high))
    return spans


def _blocks(text: str) -> Iterator[_Block]:
    lines = text.splitlines(keepends=True)
    positions = [0]
    for line in lines:
        positions.append(positions[-1] + len(line))
    index = 0
    while index < len(lines):
        start = index
        line = lines[index].rstrip("\r\n")
        index += 1
        if not line.strip():
            continue
        fence, boundary = markdown_fence_transition(line, None)
        if boundary:
            while fence is not None and index < len(lines):
                fence, _ = markdown_fence_transition(lines[index].rstrip("\r\n"), fence)
                index += 1
            yield _Block(positions[start], positions[index])
            continue
        if heading := _HEADING.match(line):
            yield _Block(positions[start], positions[index], len(heading[1]))
            continue
        if index < len(lines) and (underline := _UNDERLINE.fullmatch(lines[index].rstrip("\r\n"))):
            index += 1
            yield _Block(positions[start], positions[index], 1 if underline[1][0] == "=" else 2)
            continue
        if (
            index < len(lines)
            and "|" in line
            and _TABLE_DELIMITER.fullmatch(lines[index].rstrip("\r\n"))
        ):
            width = _table_width(line)
            simple = width > 1 and _table_width(lines[index].strip()) == width
            index += 1
            rows = []
            while index < len(lines) and lines[index].strip() and "|" in lines[index]:
                simple = simple and _table_width(lines[index].strip()) == width
                rows.append((positions[index], positions[index + 1]))
                index += 1
            yield _Block(positions[start], positions[index], rows=tuple(rows) if simple else ())
            continue
        item = _ITEM.match(line)
        while index < len(lines):
            following = lines[index].rstrip("\r\n")
            next_item = _ITEM.match(following)
            if item and next_item and len(next_item[1]) <= len(item[1]):
                break
            if item and following[:1].isspace() and following.strip():
                index += 1
                continue
            if not following.strip():
                if item and index + 1 < len(lines) and lines[index + 1].startswith("  "):
                    index += 1
                    continue
                break
            if (
                _HEADING.match(following)
                or markdown_fence_transition(following, None)[1]
                or next_item
            ):
                break
            index += 1
        yield _Block(
            positions[start],
            positions[index],
            can_split_quote=item is None and index == start + 1,
        )


def _table_width(line: str) -> int:
    if not line or any(marker in line for marker in ("\\", "`", "<", ">")):
        # A literal carrier can contain a pipe or escape. Require simple cells
        # before deleting a row. The wider table remains a valid removal unit.
        if len(re.findall(r"(?<!\\)\|", line)) != line.count("|") or line.count("`") % 2:
            return 0
        if "<" in line or ">" in line or re.search(r"`[^`]*\|[^`]*`", line):
            return 0
    return len(line.strip("|").split("|"))


def _edits(
    text: str, blocks: tuple[_Block, ...], spans: list[tuple[int, int]], marker: str
) -> list[tuple[int, int, str]]:
    starts = [block.start for block in blocks]
    affected: dict[int, list[tuple[int, int]]] = {}
    parents: list[int | None] = []
    parent = None
    for index, block in enumerate(blocks):
        if block.heading_level:
            parent = index
        parents.append(parent)
    for low, high in spans:
        first = max(0, bisect_right(starts, low) - 1)
        last = max(0, bisect_right(starts, high - 1) - 1)
        heading = parents[first]
        if first != last and heading is not None and heading == parents[last]:
            # A shared claim across blocks under one heading has dependent
            # structure. Omit the heading and descendants as a unit.
            first = heading
        for index in range(first, last + 1):
            affected.setdefault(index, []).append((low, high))
    edits: list[tuple[int, int, str]] = []
    omitted_section_end = 0
    for index, matches in sorted(affected.items()):
        block = blocks[index]
        if block.start < omitted_section_end:
            continue
        if block.heading_level:
            # Include descendant sections only. Preserve the next sibling.
            end = next(
                (
                    candidate.start
                    for candidate in blocks[index + 1 :]
                    if 0 < candidate.heading_level <= block.heading_level
                ),
                len(text),
            )
            edits.append((block.start, end, ""))
            omitted_section_end = end
            continue
        if block.can_split_quote and (fragment := _fragment_edit(text, block, matches, marker)):
            edits.append(fragment)
            continue
        if block.rows:
            rows = {row for row in block.rows if any(row[0] <= low < row[1] for low, _ in matches)}
            if (
                rows
                and len(rows) < len(block.rows)
                and all(
                    any(start <= low and high <= end for start, end in rows)
                    for low, high in matches
                )
            ):
                edits.extend((start, end, "") for start, end in sorted(rows))
                continue
        edits.append((block.start, block.end, ""))
    merged: list[tuple[int, int, str]] = []
    for start, end, replacement in sorted(edits):
        if merged and start < merged[-1][1]:
            previous, prior_end, _ = merged[-1]
            merged[-1] = (previous, max(prior_end, end), "")
        else:
            merged.append((start, end, replacement))
    return merged


def _fragment_edit(
    text: str, block: _Block, matches: list[tuple[int, int]], marker: str
) -> tuple[int, int, str] | None:
    line = text[block.start : block.end].rstrip("\r\n")
    match = _FRAGMENT.fullmatch(line)
    if not match or _DEPENDENCY.search(match["prefix"]) or not substantive(match["prefix"], ()):
        return None
    start = block.start + match.start("quote")
    end = block.start + len(line)
    if all(start <= low and high <= end for low, high in matches):
        return start, end, marker
    return None
