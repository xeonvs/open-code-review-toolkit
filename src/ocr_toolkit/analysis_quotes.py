"""Bounded verbatim-plan matching with exact, independently proven technical tokens."""

from __future__ import annotations

import re
from collections.abc import Iterator

_WIDTH = 32
_MAX_TOKENS = 128
# A token has a closed ASCII grammar. Keep complete assignment values, and
# require more structure than natural-language letters or a hyphenated word.
_TECHNICAL = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*=[A-Za-z0-9_./:+-]+"
    r"|[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+"
    r"|[A-Za-z_][A-Za-z0-9_]*(?:(?:\.|::)[A-Za-z_][A-Za-z0-9_]*)+"
    r"|--[a-z][a-z0-9]*(?:-[a-z0-9]+)+"
)
_ATOM = re.compile(r"[A-Za-z0-9_./:=+-]+")


def technical_tokens(text: str) -> frozenset[str]:
    """Accept only exact complete tokens, without relying on inline Markdown."""
    tokens: set[str] = set()
    for value, _, _ in _occurrences(text):
        tokens.add(value)
        if len(tokens) > _MAX_TOKENS:
            return frozenset()
    return frozenset(tokens)


def _occurrences(text: str) -> Iterator[tuple[str, int, int]]:
    for match in _ATOM.finditer(text):
        start, end = match.span()
        if (start and text[start - 1].isalnum()) or (end < len(text) and text[end].isalnum()):
            continue
        value = match[0]
        # A delimiter inside a compound value cannot prove a standalone assignment.
        if "=" in value and (
            (start and not text[start - 1].isspace() and text[start - 1] != "`")
            or (end < len(text) and not text[end].isspace() and text[end] != "`")
        ):
            continue
        if "=" not in value and value.endswith(".") and not value.endswith(".."):
            value = value[:-1]
        if 16 <= len(value) <= 256 and _TECHNICAL.fullmatch(value):
            yield value, start, start + len(value)


def _point_ends(text: str, tokens: frozenset[str]) -> list[int]:
    """Index allowed token spans including paired ticks and adjacent punctuation."""
    ends = [0] * len(text)
    if not tokens:
        return ends
    for value, start, end in _occurrences(text):
        if value not in tokens:
            continue
        left, right = start, end
        while left > 0 and text[left - 1] == "`":
            left -= 1
        while right < len(text) and text[right] == "`":
            right += 1
        if start - left != right - end:
            # Unbalanced delimiters cannot enlarge the exemption.
            left, right = start, end
        if left > 0 and text[left - 1] in " ([{,;|":
            left -= 1
        if right < len(text) and text[right] in " )]}.,;|":
            right += 1
        for index in range(left, right):
            ends[index] = max(ends[index], right)
    return ends


class PlanQuotes:
    """Index one bounded plan, retaining strict whole-plan semantics."""

    def __init__(self, plan: str, tokens: frozenset[str] = frozenset()) -> None:
        self.source = " ".join(plan.split())
        self.tokens = tokens
        self.short: dict[int, set[str]] = {}
        self.exempt_short = set()
        for line in plan.splitlines():
            claim = " ".join(line.split())
            width = len(claim)
            if 16 <= width < _WIDTH:
                self.short.setdefault(width, set()).add(claim)
                if tokens and _point_ends(claim, tokens)[0] == width:
                    self.exempt_short.add(claim)
        self.source_ends = _point_ends(self.source, tokens)

    def spans(self, report: str) -> Iterator[tuple[int, int]]:
        """Yield protected offsets in normalized Markdown, including repetitions."""
        text = " ".join(report.split())
        ends = _point_ends(text, self.tokens)
        if self.source:
            offset = text.find(self.source)
            while offset != -1:
                yield offset, offset + len(self.source)
                # Overlapping whole matches share material already marked for
                # removal. The remaining assembled text is checked again.
                offset = text.find(self.source, offset + len(self.source))
        for width, claims in self.short.items():
            for i in range(len(text) - width + 1):
                end = i + width
                claim = text[i:end]
                if claim in claims and (ends[i] < end or claim not in self.exempt_short):
                    yield i, end
        if min(len(text), len(self.source)) < _WIDTH:
            return
        # Index output windows, keeping memory proportional to the bounded
        # report rather than the input plan.
        windows = {text[i : i + _WIDTH] for i in range(len(text) - _WIDTH + 1)}
        protected: set[str] = set()
        matching = set()
        for i in range(len(self.source) - _WIDTH + 1):
            end = i + _WIDTH
            window = self.source[i:end]
            if window in windows:
                matching.add(window)
                if self.source_ends[i] < end:
                    protected.add(window)
        for i in range(len(text) - _WIDTH + 1):
            end = i + _WIDTH
            window = text[i:end]
            if window in protected or (window in matching and ends[i] < end):
                yield i, end

    def matches(self, report: str) -> bool:
        return next(self.spans(report), None) is not None
