"""Toolkit-owned local reuse provenance kept apart from native coverage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

RESULT_KEY = "toolkit_incremental"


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
class IncrementalReport:
    files: tuple[ReusedFile, ...]
    dropped_findings: int
    full_reason: str = ""
    baseline_qualified_files: int | None = None
    unconfirmed_files: tuple[ReusedFile, ...] = ()

    @property
    def incomplete(self) -> bool:
        return self.dropped_findings > 0

    def compact_payload(self, *, native_findings_omitted: int = 0) -> dict[str, object]:
        return {
            "schema": "ocr.local-incremental-result/v1",
            "reused_count": len(self.files),
            "dropped_findings": self.dropped_findings,
            "details_in_report": True,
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
            "reused_count": len(self.files),
            "dropped_findings": self.dropped_findings,
            "full_reason": self.full_reason or None,
            "baseline_qualified_files": self.baseline_qualified_files,
            "reused": [file.payload() for file in self.files],
            **(
                {
                    "status": "incomplete",
                    "unconfirmed": [file.payload() for file in self.unconfirmed_files],
                }
                if self.incomplete
                else {}
            ),
        }
