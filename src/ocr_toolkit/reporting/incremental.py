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


@dataclass(frozen=True, slots=True)
class IncrementalReport:
    files: tuple[ReusedFile, ...]
    dropped_findings: int
    full_reason: str = ""
    baseline_qualified_files: int | None = None

    def compact_payload(self) -> dict[str, object]:
        return {
            "schema": "ocr.local-incremental-result/v1",
            "reused_count": len(self.files),
            "dropped_findings": self.dropped_findings,
            "details_in_report": True,
        }

    def payload(self) -> dict[str, object]:
        return {
            "schema": "ocr.local-incremental-result/v1",
            "reused_count": len(self.files),
            "dropped_findings": self.dropped_findings,
            "full_reason": self.full_reason or None,
            "baseline_qualified_files": self.baseline_qualified_files,
            "reused": [
                {
                    "path": file.path,
                    "source_head": file.source_head,
                    "source_run": file.source_run,
                    "findings": list(file.findings),
                }
                for file in self.files
            ],
        }
