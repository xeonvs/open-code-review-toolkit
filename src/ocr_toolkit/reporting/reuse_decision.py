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
