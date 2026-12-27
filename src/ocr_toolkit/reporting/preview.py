"""Path-free local work estimates. These never represent a review result."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.reporting.reuse_decision import ReuseDecision, Workload
from ocr_toolkit.review_controls import ReviewLimit, ReviewLimits

UNCHECKED = ("authentication", "provider", "mcp_startup", "execution", "delivery")


@dataclass(frozen=True, slots=True)
class Preview:
    """Describe planned review work before authentication or execution."""

    work: Workload
    effort: str
    limits: ReviewLimits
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
            "review": {
                "effort": self.effort,
                "soft_token_budget": self.limits.budget.value,
                "soft_token_budget_source": self.limits.budget.source,
                "soft_token_budget_override": self.limits.budget.overrides_environment,
                "max_tools": self.limits.tools.value,
                "max_tools_source": self.limits.tools.source,
                "max_tools_override": self.limits.tools.overrides_environment,
                "expected_max_tools": self.limits.expected_max_tools,
            },
            "analysis": {
                "mode": self.analysis_mode,
                "enabled": self.analysis_enabled,
                "soft_token_budget": self.analysis_budget,
                "plan": self.plan,
            },
            "unchecked": list(UNCHECKED),
        }

    def render(self, *, machine: bool) -> str:
        """Display requested limits separately from the expected native tool cap."""
        if machine:
            return json.dumps(self.payload(), sort_keys=True)
        labels = report_labels()

        def budget(value: int | None) -> str:
            """Keep an unknown native setting distinct from explicit unlimited use."""
            if value is None:
                return labels["preview_unknown"]
            return str(value) if value else labels["preview_unlimited"]

        def source(limit: ReviewLimit) -> str:
            """Explain overrides without disclosing the inherited value."""
            if limit.overrides_environment:
                return labels["preview_source_override"]
            return labels["preview_source_" + limit.source]

        tools = self.limits.tools
        expected = self.limits.expected_max_tools
        tool_text = str(expected) if expected else labels["preview_template"]
        if tools.value and tools.value != expected:
            tool_text = labels["preview_normalized"].format(
                requested=tools.value, expected=expected
            )

        return "\n".join(
            (
                self.work.render(labels),
                labels["preview_review"].format(
                    effort=self.effort,
                    budget=budget(self.limits.budget.value),
                    source=source(self.limits.budget),
                ),
                labels["preview_tools"].format(tools=tool_text, source=source(tools)),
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
    reason: Literal["invalid", "invalid_limits", "busy", "unverified"] = "unverified",
    refusal: ReuseDecision | None = None,
) -> str:
    labels = report_labels()
    if not machine:
        return refusal.render(labels) if refusal else labels["preview_" + reason]
    return json.dumps(
        {
            "schema": "ocr-preview/v1",
            "decision": "refused"
            if refusal or reason in {"invalid", "invalid_limits"}
            else "unknown",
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
