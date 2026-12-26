"""Path-free decisions for a requested local review that cannot seed history."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, get_args

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.review_signals import ReviewRunnerError

Reason = Literal[
    "rows",
    "selected",
    "bytes",
    "state_bytes",
    "path",
    "empty",
    "preview",
    "comparison",
    "external_rule",
    "checkout",
    "git",
    "storage",
    "settings",
    "inputs",
    "executable",
    "federation",
    "dlp",
    "paths",
    "gitlink",
]


@dataclass(frozen=True)
class ReuseDecision:
    code: Reason
    actual: int | None = None
    limit: int | None = None

    def __post_init__(self) -> None:
        if self.code not in get_args(Reason):
            raise ValueError("unsupported reuse decision")
        bounded = self.code in {"rows", "selected", "bytes", "state_bytes", "path"}
        for n in (self.actual, self.limit):
            if (bounded and (type(n) is not int or n < 0)) or (not bounded and n is not None):
                raise ValueError("invalid reuse measurement")

    def render(self, labels: Mapping[str, str]) -> str:
        detail = labels[f"reuse_stop_{self.code}"].format(actual=self.actual, limit=self.limit)
        action = (
            ""
            if self.code in {"empty", "paths", "inputs", "preview", "bytes"}
            else labels["reuse_stop_full"]
        )
        return (
            labels["reuse_stop"]
            .format(code=f"reuse_{self.code}", detail=detail, action=action)
            .rstrip()
        )


class ReuseRefused(ReviewRunnerError):
    def __init__(self, code: Reason, actual: int | None = None, limit: int | None = None) -> None:
        self.decision = ReuseDecision(code, actual, limit)
        super().__init__(self.decision.render(report_labels()))


WorkReason = Literal[
    "reuse_no_prior",
    "reuse_settings",
    "reuse_line_counts",
    "reuse_arguments",
    "reuse_patterns",
    "reuse_exclusion_limit",
    "reuse_paths",
    "reuse_inputs",
    "reuse_unverified",
    "reuse_preview",
    "reuse_same_head",
    "reuse_identities",
    "reuse_partial",
    "reuse_ancestry",
    "reuse_outside_change",
    "reuse_dependent",
    "reuse_groups_changed",
    "reuse_dependencies",
    "reuse_selection",
    "reuse_match",
    "reuse_diagram",
    "reuse_analysis",
    "reuse_continuation",
    "reuse_preview_rejected",
    "reuse_continuation_input",
    "reuse_continuation_changed",
]


@dataclass(frozen=True, slots=True)
class Workload:
    """Path-free partition of the original selection before any model calls."""

    total: int
    selected: int
    carried: int
    skipped: int
    resumed: int
    reason: WorkReason | None
    exclusion_reasons: tuple[tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        if self.reason is not None and self.reason not in get_args(WorkReason):
            raise ValueError("unsupported workload reason")
        if (
            not 0 <= self.selected <= self.total
            or min(self.fresh, self.carried, self.skipped, self.resumed) < 0
        ):
            raise ValueError("invalid workload partition")

    @property
    def fresh(self) -> int:
        return self.selected - self.carried - self.skipped - self.resumed

    @property
    def decision(self) -> str:
        if self.resumed:
            return "resume"
        if not self.fresh:
            return "no_fresh_work"
        return "full" if self.fresh == self.selected else "narrowed"

    def counts(self) -> dict[str, int]:
        return {
            "total": self.total,
            "excluded": self.total - self.selected,
            "selected": self.selected,
            "fresh": self.fresh,
            "carried": self.carried,
            "skipped": self.skipped,
            "resumed": self.resumed,
        }

    def render(self, labels: Mapping[str, str]) -> str:
        reason = labels[self.reason] if self.reason else ""
        if self.decision == "full":
            reason = labels["reuse_full"].format(reason=reason)
        share = ""
        if self.selected:
            percent = f"{100 * self.fresh / self.selected:.1f}".removesuffix(".0")
            share = f" ({percent}%)"
        return labels["reuse_dispatch"].format(**self.counts(), share=share, reason=reason).rstrip()
