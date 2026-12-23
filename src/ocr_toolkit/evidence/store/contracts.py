"""Closed evidence-store versions, kinds, limits, and public errors."""

from __future__ import annotations

from dataclasses import dataclass

from ocr_toolkit.evidence.budgets import (
    MAX_EVIDENCE_BYTES,
    MAX_EVIDENCE_RECORDS,
    EvidenceBudgetExceeded,
)

SCHEMA_VERSION = 5
SUPPORTED_SCHEMA_VERSIONS = {1, 2, 3, 4, SCHEMA_VERSION}
POLICY_KINDS = frozenset({"repository.accepted_decision", "repository.guidance"})
TARGET_CONTEXT_KINDS = frozenset({"repository.file", "dependency.declared", "dependency.locked"})
MAX_SERIALIZED_BYTES = MAX_EVIDENCE_BYTES
KNOWN_KINDS = frozenset(
    {
        "repository.file",
        "repository.guidance",
        "repository.accepted_decision",
        "repository.manifest",
        "repository.change_category",
        "ansible.playbook",
        "ansible.role_metadata",
        "ansible.role_defaults",
        "ansible.role_vars",
        "ansible.inventory",
        "ansible.inventory_group",
        "review.ci_context",
        "review.merge_request_context",
        "dependency.declared",
        "dependency.locked",
        "dotnet.source",
        "dotnet.property",
        "dotnet.sdk",
        "dotnet.package_version",
        "dotnet.central_version",
        "runtime.declared",
        "runtime.detected",
        "container.image",
        "ci.image",
        "ci.action",
        "application.version",
        "diagnostic.coverage",
        "framework.detected",
        "template.file",
    }
)


class EvidenceStoreError(ValueError):
    """Report an invalid, unsafe, or over-limit evidence store operation."""


class EvidenceStoreBudgetError(EvidenceStoreError, EvidenceBudgetExceeded):
    """Preserve the store-error API and provide a closed budget diagnostic."""


@dataclass(frozen=True, slots=True)
class EvidenceStoreLimits:
    """Declare deterministic record, per-kind, and serialized byte budgets."""

    max_records: int = 4096
    max_records_per_kind: int = 512
    max_bytes: int = 2_000_000
    max_value_chars: int = 64_000

    def __post_init__(self) -> None:
        """Reject unusable or unbounded limit configurations."""

        if not all(
            isinstance(value, int) and not isinstance(value, bool)
            for value in (
                self.max_records,
                self.max_records_per_kind,
                self.max_bytes,
                self.max_value_chars,
            )
        ):
            raise EvidenceStoreError("evidence store limits must be integers")
        if not 1 <= self.max_records <= MAX_EVIDENCE_RECORDS:
            raise EvidenceStoreError("max_records must be between 1 and 100000")
        if not 1 <= self.max_records_per_kind <= self.max_records:
            raise EvidenceStoreError(
                "max_records_per_kind must be positive and no greater than max_records"
            )
        if not 1024 <= self.max_bytes <= MAX_SERIALIZED_BYTES:
            raise EvidenceStoreError(f"max_bytes must be between 1024 and {MAX_SERIALIZED_BYTES}")
        if not 1 <= self.max_value_chars <= 1_000_000:
            raise EvidenceStoreError("max_value_chars must be between 1 and 1000000")
