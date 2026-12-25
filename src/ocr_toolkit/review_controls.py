"""Resolve operator-controlled Review limits before native selection and dispatch."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from ocr_toolkit.review_signals import ReviewRunnerError


class InvalidReviewLimit(ReviewRunnerError):
    """Identify invalid Review controls without exposing the supplied value."""


REVIEW_LIMIT_OPTIONS: Final = {
    "--max-tools": "OCR_MAX_TOOLS",
    "--max-tokens-budget": "OCR_MAX_TOKENS_BUDGET",
}


@dataclass(frozen=True, slots=True)
class ReviewLimit:
    """Preserve the requested number and its origin without retaining raw input."""

    value: int | None = None
    source: Literal["native", "environment", "cli"] = "native"
    overrides_environment: bool = False


@dataclass(frozen=True, slots=True)
class ReviewLimits:
    """Keep provenance outside the arguments that determine reusable review scope."""

    tools: ReviewLimit = ReviewLimit()
    budget: ReviewLimit = ReviewLimit()

    @property
    def expected_max_tools(self) -> int | None:
        """Predict the qualified OCR minimum while leaving template selection to OCR."""
        return max(50, self.tools.value) if self.tools.value else None


def resolve_review_limits(
    args: list[str], environment: Mapping[str, str]
) -> tuple[list[str], ReviewLimits]:
    """Resolve each Review flag once, preserving omitted defaults and explicit zero.

    Put canonical flags first so an unrelated trailing argument cannot consume
    a budget. A second separator could hide flags from the native parser.
    """
    explicit: dict[str, str] = {}
    remaining = []
    tokens = iter(args)
    for token in tokens:
        if token == "--":
            raise ValueError("Unexpected second OCR argument separator")
        name, equals, attached = token.partition("=")
        if name not in REVIEW_LIMIT_OPTIONS:
            remaining.append(token)
            continue
        if name in explicit:
            raise InvalidReviewLimit(f"{name} must be provided at most once")
        explicit[name] = attached if equals else next(tokens, "")

    resolved = {}
    flags = []
    for name, variable in REVIEW_LIMIT_OPTIONS.items():
        inherited = environment.get(variable)
        raw = explicit.get(name, inherited)
        if raw is None:
            resolved[name] = ReviewLimit()
            continue
        # Native integer flags can interpret a leading zero as octal.
        if not re.fullmatch(r"0|[1-9][0-9]{0,18}", raw) or int(raw) > 2**63 - 1:
            origin = name if name in explicit else variable
            raise InvalidReviewLimit(f"{origin} requires a non-negative decimal 64-bit integer")
        flags.extend((name, raw))
        resolved[name] = ReviewLimit(
            int(raw),
            "cli" if name in explicit else "environment",
            inherited is not None and inherited != raw,
        )
    return flags + remaining, ReviewLimits(resolved["--max-tools"], resolved["--max-tokens-budget"])
