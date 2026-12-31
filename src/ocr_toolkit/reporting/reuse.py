"""Toolkit-owned local reuse provenance kept apart from native coverage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.reporting.reuse_decision import Workload

if TYPE_CHECKING:
    from ocr_toolkit.review_trace import TraceObservation

RESULT_KEY = "toolkit_incremental"
PENDING_SAVE = "awaiting_delivery_confirmation"
BASELINE_REASONS = frozenset(
    {
        "comment_attribution",
        "diagram",
        "diff_read",
        "evidence_action",
        "evidence_counters",
        "failed_tool_call",
        "federation_scope",
        "finding_admission",
        "group_partition",
        "invalid_arguments",
        "llm_error",
        "missing_main_request",
        "narrowed_context",
        "native_counters",
        "native_trace",
        "native_trace_corrupt",
        "native_trace_truncated",
        "native_trace_unavailable",
        "no_evidence_summary",
        "read_truncated",
        "read_verification",
        "search_capped",
        "search_pathspec",
        "search_regex",
        "search_tool",
        "unsupported_tool",
    }
)


@dataclass(frozen=True, slots=True)
class BaselineGroups:
    """Count each reason once per affected group."""

    total: int
    qualified: int
    reasons: tuple[tuple[str, int], ...]
    trace_observation: TraceObservation | None = None

    def payload(self) -> dict[str, object]:
        return {
            "total": self.total,
            "qualified": self.qualified,
            "reasons": dict(self.reasons),
        }

    def lines(self, *, labels: dict[str, str] | None = None) -> tuple[str, ...]:
        labels = labels or report_labels()
        summary = labels["reuse_baseline"].format(total=self.total, qualified=self.qualified)
        reason = self.reason_line(labels=labels)
        return (summary, reason) if reason else (summary,)

    def reason_line(self, *, labels: dict[str, str] | None = None) -> str:
        if not self.reasons:
            return ""
        reasons = ", ".join(f"{reason} {count}" for reason, count in self.reasons)
        if self.trace_observation is not None:
            reasons += f" ({self.trace_observation.summary()})"
        labels = labels or report_labels()
        return labels["reuse_reasons"].format(reasons=reasons)


@dataclass(frozen=True, slots=True)
class ReusedFile:
    path: str
    source_head: str
    source_run: str
    findings: tuple[dict[str, Any], ...]

    def payload(self) -> dict[str, object]:
        return {
            "path": self.path,
            "source_head": self.source_head,
            "source_run": self.source_run,
            "findings": list(self.findings),
        }


@dataclass(frozen=True, slots=True)
class CheckpointReport:
    """Keep local checkpoint eligibility apart from durable state or review coverage."""

    groups: tuple[tuple[str, ...], ...]
    completed_files: int
    unfinished_files: int
    assessment: BaselineGroups | None
    narrowed: bool = False
    filtered: bool = False

    @property
    def eligible_files(self) -> int:
        return sum(map(len, self.groups))


@dataclass(frozen=True, slots=True)
class ReuseReport:
    """Separate work completed now from reused findings and future history eligibility."""

    files: tuple[ReusedFile, ...]
    dropped_findings: int
    full_reason: str = ""
    baseline_qualified_files: int | None = None
    unconfirmed_files: tuple[ReusedFile, ...] = ()
    baseline_groups: BaselineGroups | None = None
    reused_groups: tuple[tuple[str, ...], ...] | None = None
    baseline_members: tuple[tuple[str, ...], ...] = ()
    checkpoint: CheckpointReport | None = None

    skipped_files: tuple[tuple[str, str, str], ...] = ()
    resumed_files: tuple[tuple[str, str, str], ...] = ()
    reviewed_now: int | None = None
    unfinished: int | None = None
    skip_reason: str = ""
    carry_reason: str = ""
    history_reason: str = ""
    history_eligible: int = 0
    history_constraint: str = ""
    assignment: Workload | None = None

    def assignment_counts(self) -> dict[str, object]:
        """Never convert candidate counts into confirmed native coverage."""
        work = self.assignment
        if work is None:
            return {}
        return {
            "assignment": {
                "decision": work.decision,
                "reason": work.reason,
                "files": work.counts(),
            },
            "reconciled": (
                self.reviewed_now is not None
                and self.unfinished is not None
                and self.reviewed_now + self.unfinished == work.fresh
                and len(self.files) + len(self.unconfirmed_files) == work.carried
                and len(self.skipped_files) == work.skipped
                and len(self.resumed_files) == work.resumed
            ),
        }

    def work_counts(self) -> dict[str, object]:
        """Keep local work and unverified skips distinct from native coverage."""
        if self.reviewed_now is None and not self.skipped_files:
            return {}
        return {
            "reviewed_now": self.reviewed_now,
            "carried_with_proof": len(self.files),
            "not_reviewed_again": len(self.skipped_files),
            "unfinished": self.unfinished,
            **({"native_resumed": len(self.resumed_files)} if self.resumed_files else {}),
        }

    @property
    def incomplete(self) -> bool:
        return self.dropped_findings > 0

    def _history(self) -> dict[str, object]:
        """Include a constraint only when the history decision supplies one."""

        if not self.history_reason:
            return {}
        return {
            "file_history": {"reason": self.history_reason, "eligible": self.history_eligible},
            "history_save": PENDING_SAVE,
            **(
                {"file_history_constraint": self.history_constraint}
                if self.history_constraint
                else {}
            ),
        }

    def compact_payload(self, *, native_findings_omitted: int = 0) -> dict[str, object]:
        return {
            "schema": "ocr.local-incremental-result/v1",
            **self.work_counts(),
            **self.assignment_counts(),
            **self._history(),
            "reused_count": len(self.files),
            "dropped_findings": self.dropped_findings,
            "details_in_report": True,
            **({"full_reason": self.full_reason} if self.full_reason else {}),
            **({"status": "incomplete"} if self.incomplete or native_findings_omitted else {}),
            **(
                {"native_findings_omitted": native_findings_omitted}
                if native_findings_omitted
                else {}
            ),
            **(
                {"unconfirmed_file_count": len(self.unconfirmed_files)}
                if self.unconfirmed_files
                else {}
            ),
        }

    def payload(self) -> dict[str, object]:
        return {
            "schema": "ocr.local-incremental-result/v1",
            **self.work_counts(),
            **self.assignment_counts(),
            **self._history(),
            "reused_count": len(self.files),
            "dropped_findings": self.dropped_findings,
            "full_reason": self.full_reason or None,
            "baseline_qualified_files": self.baseline_qualified_files,
            **(
                {"baseline_groups": self.baseline_groups.payload()}
                if self.baseline_groups is not None
                else {}
            ),
            "reused": [file.payload() for file in self.files],
            **(
                {
                    "native_resumed_files": [
                        {"path": path, "source_head": head, "source_run": run}
                        for path, head, run in self.resumed_files
                    ]
                }
                if self.resumed_files
                else {}
            ),
            **(
                {
                    "skipped_files": [
                        {"path": p, "source_head": h, "source_run": r}
                        for p, h, r in self.skipped_files
                    ],
                    "skip_reason": self.skip_reason,
                    **({"carry_reason": self.carry_reason} if self.carry_reason else {}),
                }
                if self.skipped_files
                else {}
            ),
            **(
                {
                    "status": "incomplete",
                    "unconfirmed": [file.payload() for file in self.unconfirmed_files],
                }
                if self.incomplete
                else {}
            ),
        }
