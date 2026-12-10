"""Closed private transport for one identity-bound pre-execution outcome."""

from __future__ import annotations

import json
import os
import re
import secrets
import stat
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ocr_toolkit.evidence.budgets import MAX_EVIDENCE_BYTES, MAX_EVIDENCE_RECORDS, MAX_TREE_ENTRIES
from ocr_toolkit.repository_coverage import RepositoryCoverageError, parse_repository_coverage
from ocr_toolkit.review_receipt import ReceiptReviewIdentity, _parse_review_identity

STATUS_SCHEMA = "ocr.pre-execution-status/v5"
RULE_MISSING_STATUS_SCHEMA = "ocr.pre-execution-status/v8"
PROTECTED_RULE_PATH_MISSING = "protected_rule_path_missing"
GITLINK_STATUS_SCHEMA = "ocr.pre-execution-status/v6"
EVIDENCE_BUDGET_STATUS_SCHEMA = "ocr.pre-execution-status/v7"
EVIDENCE_BUDGET_EXCEEDED = "evidence_budget_exceeded"
# v5/v6 freeze their reasons and v11/v12 review tuples. The v7 budget outcome
# adds a reason without changing v11; independent result fields stay separate.
STATUS_REVIEW_RECEIPT_VERSION = 11
GITLINK_STATUS_REVIEW_RECEIPT_VERSION = 12
PROTECTED_TARGET_RULE_PATH_PENDING = "protected_target_rule_path_pending"
PROTECTED_POLICY_RULE_PATH_PENDING = "protected_policy_rule_path_pending"
GITLAB_MERGE_REQUEST_TERMINAL = "gitlab_merge_request_terminal"
REVIEWED_REVISION_NO_LONGER_CURRENT = "reviewed_revision_no_longer_current"
REVIEW_IDENTITY_UNAVAILABLE = "review_identity_unavailable"
BACKGROUND_CHARACTER_LIMIT_REASON = "ocr_background_character_limit"
BACKGROUND_FILE_SIZE_LIMIT_REASON = "ocr_background_file_size_limit"
UNCLASSIFIED_PREVIEW_DIAGNOSTICS = "unclassified_preview_diagnostics"
GITLINK_PREVIEW_UNSUPPORTED = "gitlink_preview_unsupported"
GITLINK_NO_REVIEWABLE_FILES = "gitlink_no_reviewable_files"
GITLINK_PROJECTION_UNQUALIFIED = "gitlink_projection_unqualified"
EVIDENCE_PREFLIGHT_STAGE = "evidence_preflight"
OCR_PREVIEW_STAGE = "ocr_preview"
MODEL_NOT_STARTED = "not_started"
MAX_DIAGNOSTIC_COUNT = 1_024
BACKGROUND_REASONS = {
    BACKGROUND_CHARACTER_LIMIT_REASON: "characters",
    BACKGROUND_FILE_SIZE_LIMIT_REASON: "bytes",
}
NOTE_REASONS = frozenset(
    {
        PROTECTED_TARGET_RULE_PATH_PENDING,
        PROTECTED_POLICY_RULE_PATH_PENDING,
        UNCLASSIFIED_PREVIEW_DIAGNOSTICS,
        GITLINK_PREVIEW_UNSUPPORTED,
        *BACKGROUND_REASONS,
    }
)
MAX_STATUS_BYTES = 8_192
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")


class PreExecutionStatusError(ValueError):
    """The closed pre-execution status could not be trusted."""


@dataclass(frozen=True, slots=True)
class PreExecutionStatus:
    """Carry only closed numeric facts and immutable review identities."""

    schema_version: str
    reason: str
    diff_base_sha: str
    source_sha: str
    policy_sha: str | None
    review: dict[str, object] | None = None
    stage: str = EVIDENCE_PREFLIGHT_STAGE
    model_execution: str = MODEL_NOT_STARTED
    diagnostic_count: int | None = None
    actual: int | None = None
    limit: int | None = None
    unit: str | None = None
    provider: str | None = None
    project_id: str | None = None
    change_id: str | None = None
    terminal_state: str | None = None
    repository_coverage: dict[str, object] | None = None


def _sha(value: str) -> bool:
    return SHA_RE.fullmatch(value) is not None and not value.startswith("0" * 40)


def _validate(status: PreExecutionStatus) -> None:
    """Check versioned pre-execution identities and closed diagnostic payloads."""
    if status.schema_version not in {
        STATUS_SCHEMA,
        GITLINK_STATUS_SCHEMA,
        EVIDENCE_BUDGET_STATUS_SCHEMA,
        RULE_MISSING_STATUS_SCHEMA,
    } or any(not _sha(value) for value in (status.diff_base_sha, status.source_sha)):
        raise PreExecutionStatusError("pre-execution status fields are invalid")
    if status.model_execution != MODEL_NOT_STARTED:
        raise PreExecutionStatusError("pre-execution status fields are invalid")
    if status.schema_version == EVIDENCE_BUDGET_STATUS_SCHEMA:
        _validate_evidence_budget_status(status)
        return
    if status.schema_version == GITLINK_STATUS_SCHEMA:
        _validate_gitlink_status(status)
        return
    if status.repository_coverage is not None:
        raise PreExecutionStatusError("pre-execution status fields are invalid")
    missing = status.reason == PROTECTED_RULE_PATH_MISSING
    if missing != (status.schema_version == RULE_MISSING_STATUS_SCHEMA):
        raise PreExecutionStatusError("pre-execution status reason and version disagree")
    if status.reason in NOTE_REASONS or missing:
        review = _parse_review_identity(status.review, STATUS_REVIEW_RECEIPT_VERSION)
        if (
            review is None
            or review.diff_base_sha != status.diff_base_sha
            or review.source_sha != status.source_sha
            or (missing and review.policy_protection != "protected")
            or review.policy_sha != status.policy_sha
        ):
            raise PreExecutionStatusError("pre-execution status review identity is invalid")
    elif status.review is not None:
        raise PreExecutionStatusError("pre-execution status review identity is invalid")
    if status.reason == UNCLASSIFIED_PREVIEW_DIAGNOSTICS:
        if (
            status.stage != OCR_PREVIEW_STAGE
            or not isinstance(status.policy_sha, str)
            or not _sha(status.policy_sha)
            or any(value is not None for value in (status.actual, status.limit, status.unit))
            or any(
                value is not None
                for value in (
                    status.provider,
                    status.project_id,
                    status.change_id,
                    status.terminal_state,
                )
            )
            or not isinstance(status.diagnostic_count, int)
            or isinstance(status.diagnostic_count, bool)
            or not 1 <= status.diagnostic_count <= MAX_DIAGNOSTIC_COUNT
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        return
    if status.reason == GITLINK_PREVIEW_UNSUPPORTED:
        if (
            status.stage != OCR_PREVIEW_STAGE
            or not isinstance(status.policy_sha, str)
            or not _sha(status.policy_sha)
            or any(
                value is not None
                for value in (
                    status.diagnostic_count,
                    status.actual,
                    status.limit,
                    status.unit,
                    status.provider,
                    status.project_id,
                    status.change_id,
                    status.terminal_state,
                )
            )
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        return
    if status.diagnostic_count is not None:
        raise PreExecutionStatusError("pre-execution status fields are invalid")
    if status.reason == REVIEW_IDENTITY_UNAVAILABLE:
        if (
            status.stage != EVIDENCE_PREFLIGHT_STAGE
            or status.policy_sha is not None
            or any(
                value is not None
                for value in (
                    status.actual,
                    status.limit,
                    status.unit,
                    status.provider,
                    status.project_id,
                    status.change_id,
                    status.terminal_state,
                )
            )
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        return
    if status.reason == REVIEWED_REVISION_NO_LONGER_CURRENT:
        if (
            status.stage != EVIDENCE_PREFLIGHT_STAGE
            or status.policy_sha is not None
            or any(
                value is not None
                for value in (status.actual, status.limit, status.unit, status.terminal_state)
            )
            or status.provider != "gitlab"
            or not _valid_provider_ids(status.project_id, status.change_id)
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        return
    if status.reason == GITLAB_MERGE_REQUEST_TERMINAL:
        if (
            status.stage != EVIDENCE_PREFLIGHT_STAGE
            or status.policy_sha is not None
            or any(value is not None for value in (status.actual, status.limit, status.unit))
            or status.provider != "gitlab"
            or status.terminal_state not in {"merged", "closed"}
            or not _valid_provider_ids(status.project_id, status.change_id)
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        return
    if (
        not isinstance(status.policy_sha, str)
        or not _sha(status.policy_sha)
        or any(
            value is not None
            for value in (
                status.provider,
                status.project_id,
                status.change_id,
                status.terminal_state,
            )
        )
    ):
        raise PreExecutionStatusError("pre-execution status fields are invalid")
    if status.reason in {
        PROTECTED_RULE_PATH_MISSING,
        PROTECTED_TARGET_RULE_PATH_PENDING,
        PROTECTED_POLICY_RULE_PATH_PENDING,
    }:
        if status.stage != EVIDENCE_PREFLIGHT_STAGE or any(
            value is not None for value in (status.actual, status.limit, status.unit)
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        return
    expected_unit = BACKGROUND_REASONS.get(status.reason)
    if (
        expected_unit is None
        or status.stage != OCR_PREVIEW_STAGE
        or status.unit != expected_unit
        or not isinstance(status.actual, int)
        or isinstance(status.actual, bool)
        or not isinstance(status.limit, int)
        or isinstance(status.limit, bool)
        or not 0 < status.limit < status.actual
    ):
        raise PreExecutionStatusError("pre-execution status fields are invalid")


def _validate_evidence_budget_status(status: PreExecutionStatus) -> None:
    """Bind content-free hard-limit facts to the existing frozen review tuple."""

    review = _parse_review_identity(status.review, STATUS_REVIEW_RECEIPT_VERSION)
    ceilings = {
        "records": MAX_EVIDENCE_RECORDS,
        "bytes": MAX_EVIDENCE_BYTES,
        "entries": MAX_TREE_ENTRIES,
    }
    if (
        status.reason != EVIDENCE_BUDGET_EXCEEDED
        or status.stage != EVIDENCE_PREFLIGHT_STAGE
        or type(status.actual) is not int
        or type(status.limit) is not int
        or not isinstance(status.unit, str)
        or status.unit not in ceilings
        or not 0 < status.limit < status.actual <= 100_000_000
        or status.limit > ceilings[status.unit]
        or any(
            value is not None
            for value in (
                status.diagnostic_count,
                status.provider,
                status.project_id,
                status.change_id,
                status.terminal_state,
                status.repository_coverage,
            )
        )
        or review is None
        or review.diff_base_sha != status.diff_base_sha
        or review.source_sha != status.source_sha
        or review.policy_sha != status.policy_sha
    ):
        raise PreExecutionStatusError("pre-execution evidence budget status is invalid")


def _validate_gitlink_status(status: PreExecutionStatus) -> None:
    if (
        status.reason not in {GITLINK_NO_REVIEWABLE_FILES, GITLINK_PROJECTION_UNQUALIFIED}
        or status.stage != OCR_PREVIEW_STAGE
        or not isinstance(status.policy_sha, str)
        or not _sha(status.policy_sha)
        or any(
            value is not None
            for value in (
                status.diagnostic_count,
                status.actual,
                status.limit,
                status.unit,
                status.provider,
                status.project_id,
                status.change_id,
                status.terminal_state,
            )
        )
    ):
        raise PreExecutionStatusError("pre-execution status fields are invalid")
    review = _parse_review_identity(status.review, GITLINK_STATUS_REVIEW_RECEIPT_VERSION)
    if (
        review is None
        or review.diff_base_sha != status.diff_base_sha
        or review.source_sha != status.source_sha
        or review.policy_sha != status.policy_sha
    ):
        raise PreExecutionStatusError("pre-execution status review identity is invalid")
    if status.reason == GITLINK_NO_REVIEWABLE_FILES:
        try:
            parse_repository_coverage(status.repository_coverage, required_state="not_started")
        except RepositoryCoverageError as exc:
            raise PreExecutionStatusError("pre-execution gitlink coverage is invalid") from exc
    elif status.repository_coverage is not None:
        raise PreExecutionStatusError("pre-execution gitlink coverage is invalid")


def _valid_provider_ids(*values: str | None) -> bool:
    return all(
        isinstance(value, str)
        and value.isascii()
        and value.isdecimal()
        and 1 <= len(value) <= 32
        and int(value) > 0
        and str(int(value)) == value
        for value in values
    )


def pre_execution_review_identity(status: PreExecutionStatus) -> ReceiptReviewIdentity | None:
    """Return the status-versioned identity only from a valid private envelope."""

    _validate(status)
    version = (
        GITLINK_STATUS_REVIEW_RECEIPT_VERSION
        if status.schema_version == GITLINK_STATUS_SCHEMA
        else STATUS_REVIEW_RECEIPT_VERSION
    )
    return _parse_review_identity(status.review, version)


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PreExecutionStatusError("pre-execution status contains a duplicate key")
        result[key] = value
    return result


def _safe_directory(path: Path) -> tuple[int, os.stat_result]:
    descriptor = -1
    try:
        metadata = path.lstat()
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        opened = os.fstat(descriptor)
    except OSError as exc:
        if descriptor >= 0:
            os.close(descriptor)
        raise PreExecutionStatusError("pre-execution status directory is unsafe") from exc
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_dev != opened.st_dev
        or metadata.st_ino != opened.st_ino
        or stat.S_IMODE(opened.st_mode) & 0o077
    ):
        os.close(descriptor)
        raise PreExecutionStatusError("pre-execution status directory is unsafe")
    return descriptor, opened


def write_pre_execution_status(path: Path, status: PreExecutionStatus) -> None:
    """Atomically create an owner-only exact envelope without following links."""

    _validate(status)
    fields = asdict(status)
    if status.schema_version != GITLINK_STATUS_SCHEMA:
        fields.pop("repository_coverage")
    payload = (
        json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")
    if len(payload) > MAX_STATUS_BYTES:
        raise PreExecutionStatusError("pre-execution status exceeds its byte limit")
    directory, _metadata = _safe_directory(path.parent)
    temporary = f".{path.name}.{secrets.token_hex(16)}"
    file_descriptor = -1
    try:
        try:
            existing = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None and (
            not stat.S_ISREG(existing.st_mode)
            or existing.st_nlink != 1
            or stat.S_IMODE(existing.st_mode) & 0o077
        ):
            raise PreExecutionStatusError("existing pre-execution status is unsafe")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        file_descriptor = os.open(temporary, flags, 0o600, dir_fd=directory)
        os.fchmod(file_descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(file_descriptor, payload[offset:])
            if written <= 0:
                raise OSError("short pre-execution status write")
            offset += written
        os.fsync(file_descriptor)
        os.close(file_descriptor)
        file_descriptor = -1
        os.replace(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    except OSError as exc:
        raise PreExecutionStatusError("pre-execution status write failed") from exc
    finally:
        if file_descriptor >= 0:
            os.close(file_descriptor)
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass
        os.close(directory)


def read_pre_execution_status(
    path: Path, *, expected_diff_base_sha: str, expected_source_sha: str
) -> PreExecutionStatus:
    """Hostile-read one status and bind it to current source/diff-base identities."""

    if not _sha(expected_diff_base_sha) or not _sha(expected_source_sha):
        raise PreExecutionStatusError("current pre-execution identity is invalid")
    directory, _metadata = _safe_directory(path.parent)
    descriptor = -1
    try:
        try:
            metadata = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        except OSError as exc:
            raise PreExecutionStatusError("pre-execution status is unavailable") from exc
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or stat.S_IMODE(metadata.st_mode) & 0o077
            or not 0 < metadata.st_size <= MAX_STATUS_BYTES
        ):
            raise PreExecutionStatusError("pre-execution status metadata is unsafe")
        descriptor = os.open(
            path.name,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
            dir_fd=directory,
        )
        opened = os.fstat(descriptor)
        if (
            opened.st_dev != metadata.st_dev
            or opened.st_ino != metadata.st_ino
            or opened.st_size != metadata.st_size
        ):
            raise PreExecutionStatusError("pre-execution status changed during read")
        chunks: list[bytes] = []
        remaining = opened.st_size
        while remaining:
            chunk = os.read(descriptor, remaining)
            if not chunk:
                raise PreExecutionStatusError("pre-execution status is partial")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(descriptor, 1):
            raise PreExecutionStatusError("pre-execution status changed during read")
        raw = b"".join(chunks)
        try:
            value = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=_pairs)
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
            raise PreExecutionStatusError("pre-execution status is malformed") from exc
        legacy_fields = {
            "schema_version",
            "reason",
            "diff_base_sha",
            "source_sha",
            "policy_sha",
            "review",
            "stage",
            "model_execution",
            "diagnostic_count",
            "actual",
            "limit",
            "unit",
            "provider",
            "project_id",
            "change_id",
            "terminal_state",
        }
        if (
            not isinstance(value, dict)
            or not isinstance(value.get("schema_version"), str)
            or value["schema_version"]
            not in {
                STATUS_SCHEMA,
                GITLINK_STATUS_SCHEMA,
                EVIDENCE_BUDGET_STATUS_SCHEMA,
                RULE_MISSING_STATUS_SCHEMA,
            }
            or set(value)
            != (
                legacy_fields | {"repository_coverage"}
                if value.get("schema_version") == GITLINK_STATUS_SCHEMA
                else legacy_fields
            )
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        if any(
            not isinstance(value.get(key), str)
            for key in (
                "schema_version",
                "reason",
                "diff_base_sha",
                "source_sha",
                "stage",
                "model_execution",
            )
        ):
            raise PreExecutionStatusError("pre-execution status fields are invalid")
        status = PreExecutionStatus(**value)
        _validate(status)
        if (
            status.diff_base_sha != expected_diff_base_sha
            or status.source_sha != expected_source_sha
        ):
            raise PreExecutionStatusError("pre-execution status identity does not match")
        return status
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        os.close(directory)
