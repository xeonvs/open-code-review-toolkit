"""Bounded exact and excerpt matching for already size-checked external JSON."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from .admission import (
    MIN_EXACT_EXCERPT_CHARS,
    _display_normalize,
    _source_normalize,
    normalize_text,
)


def _representations(values: Iterable[str]) -> Iterator[str]:
    for value in values:
        candidate = normalize_text(value, allow_horizontal_tabs=True)
        if candidate:
            for view in (_display_normalize(candidate), _source_normalize(candidate)):
                if view:
                    yield value if view == value else view


def _excerpts(value: str) -> Iterator[str]:
    length = MIN_EXACT_EXCERPT_CHARS
    for index in range(len(value) - length + 1):
        yield value[index : index + length]


@dataclass(slots=True)
class ResultProvenance:
    """Keep raw result strings, including those without a normalized representation."""

    raw: set[str] = field(default_factory=set)
    normalized: set[str] = field(default_factory=set)

    @classmethod
    def compile(cls, values: Iterable[str]) -> ResultProvenance:
        raw = set(values)
        return cls(raw, set(_representations(raw)))

    def update(self, other: ResultProvenance) -> None:
        self.raw.update(other.raw)
        self.normalized.update(other.normalized)

    @staticmethod
    def matches(values: set[str], sources: tuple[ResultProvenance, ...]) -> bool:
        if not values or not sources:
            return False
        if any(not values.isdisjoint(source.raw) for source in sources):
            return True
        views = set(_representations(values))
        if any(not views.isdisjoint(source.normalized) for source in sources):
            return True
        # Index just the size-checked argument windows. Scan each source once,
        # with storage bounded by argument size and work linear in source text.
        excerpts = {
            excerpt
            for view in views | values
            for excerpt in _excerpts(view)
            if not excerpt.isspace()
        }
        return bool(excerpts) and any(
            excerpt in excerpts
            for source in sources
            for view in source.raw | source.normalized
            for excerpt in _excerpts(view)
        )
