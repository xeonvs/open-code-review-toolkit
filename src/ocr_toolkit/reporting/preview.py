"""Path-free local work estimates. These never represent a review result."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.reporting.reuse_decision import ReuseDecision, Workload

UNCHECKED = ("authentication", "provider", "mcp_startup", "execution", "delivery")


@dataclass(frozen=True, slots=True)
class Preview:
    """Describe planned review work before authentication or execution."""

    work: Workload
    effort: str
    review_budget: int | None
    analysis_mode: Literal["on", "off", "auto", "advice"]
    analysis_enabled: bool
    analysis_budget: int
    plan: bool

    def payload(self) -> dict[str, object]:
        """Expose counts and known exclusion reasons without paths or native messages."""

        return {
            "schema": "ocr-preview/v1",
            "decision": self.work.decision,
            "reason": self.work.reason,
            "files": self.work.counts(),
            **(
                {"exclusion_reasons": dict(self.work.exclusion_reasons)}
                if self.work.exclusion_reasons
                else {}
            ),
            "review": {"effort": self.effort, "soft_token_budget": self.review_budget},
            "analysis": {
                "mode": self.analysis_mode,
                "enabled": self.analysis_enabled,
                "soft_token_budget": self.analysis_budget,
                "plan": self.plan,
            },
            "unchecked": list(UNCHECKED),
        }

    def render(self, *, machine: bool) -> str:
        if machine:
            return json.dumps(self.payload(), sort_keys=True)
        labels = report_labels()

        def budget(value: int | None) -> str:
            if value is None:
                return labels["preview_unknown"]
            return str(value) if value else labels["preview_unlimited"]

        return "\n".join(
            (
                self.work.render(labels),
                labels["preview_review"].format(
                    effort=self.effort, budget=budget(self.review_budget)
                ),
                labels["preview_analysis"].format(
                    mode=self.analysis_mode,
                    budget=budget(self.analysis_budget)
                    if self.analysis_enabled
                    else labels["preview_off"],
                    plan=labels["preview_on" if self.plan else "preview_off"],
                ),
                labels["preview_unchecked"],
            )
        )


def failure(
    *,
    machine: bool,
    reason: Literal["invalid", "busy", "unverified"] = "unverified",
    refusal: ReuseDecision | None = None,
) -> str:
    labels = report_labels()
    if not machine:
        return refusal.render(labels) if refusal else labels["preview_" + reason]
    return json.dumps(
        {
            "schema": "ocr-preview/v1",
            "decision": "refused" if refusal or reason == "invalid" else "unknown",
            "reason": "reuse_" + refusal.code if refusal else reason,
            **(
                {"actual": refusal.actual, "limit": refusal.limit}
                if refusal and refusal.actual is not None
                else {}
            ),
            "files": None,
            "review": None,
            "analysis": None,
            "unchecked": list(UNCHECKED),
        },
        sort_keys=True,
    )
