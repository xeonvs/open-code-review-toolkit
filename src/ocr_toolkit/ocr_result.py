"""Own bounded OCR result loading and toolkit-authored result metadata."""

from __future__ import annotations

import json
import os
import re
import secrets
import stat
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ocr_toolkit.common.filesystem import fsync_directory, same_file_identity
from ocr_toolkit.common.redaction import RedactedKeyCollision, sanitize_ocr_value

PUBLIC_FINDING_FIELDS = frozenset(
    {
        "category",
        "content",
        "end_line",
        "existing_code",
        "line",
        "old_path",
        "path",
        "priority",
        "rule_id",
        "severity",
        "start_line",
        "suggestion_code",
    }
)

DEFAULT_MAX_RESULT_BYTES = 2_000_000
MAX_RESULT_BYTES_HARD_LIMIT = 20_000_000
ANALYSIS_INPUT_HEADROOM_BYTES = 2_000_000
TOOLKIT_RESULT_KEY = "_ocr_toolkit"
WORKSPACE_RESULT_KEY = "_ocr_toolkit_workspace"
WORKSPACE_RESULT_SCHEMA = "ocr.workspace/v1"
TOOLKIT_PRIVATE_DIAGNOSTIC_KEY = "_ocr_toolkit_private_diagnostic"
TOOLKIT_GITLINK_SELECTION_KEY = "_ocr_toolkit_gitlink_selection"
TOOLKIT_REVIEW_SELECTION_KEY = "_ocr_toolkit_review_selection"
TOOLKIT_RESULT_SCHEMA_VERSION = 16
PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION = 14
HISTORICAL_TOOLKIT_RESULT_SCHEMA_VERSIONS = frozenset({9, 10, 11, 12, 13, 15})
_COVERAGE_RECEIPT_SCHEMA_VERSIONS = frozenset(
    {PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION, 15, TOOLKIT_RESULT_SCHEMA_VERSION}
)
SUPPORTED_TOOLKIT_RESULT_SCHEMA_VERSIONS = HISTORICAL_TOOLKIT_RESULT_SCHEMA_VERSIONS | {
    TOOLKIT_RESULT_SCHEMA_VERSION,
    PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION,
}
TOOLKIT_ADVISORY_KEY = "_ocr_toolkit_advisory"
TOOLKIT_ADVISORY_SCHEMA_VERSION = "ocr.toolkit-advisory/v1"
TOOLKIT_ADVISORY_KIND = "background_recommended_limit"
TOOLKIT_ADVISORY_UNIT = "characters"
MAX_TOOLKIT_ADVISORY_VALUE = 999_999_999_999
# The receipt can name the 16 configured external servers plus the mandatory built-in.
MAX_TOOLKIT_MCP_USAGE_SERVERS = 17
MAX_TOOLKIT_MCP_TOOLS_PER_SERVER = 128
MAX_TOOLKIT_MCP_TOOL_NAME_CHARS = 4_096
MAX_TOOLKIT_MCP_USAGE_COUNT = 1_000_000_000
TOOLKIT_MCP_SERVER_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# Closed names whose numeric call counts may appear in the public review summary.
# Dynamic external MCP tools remain represented by the receipt's verified
# per-server aggregate so provider-controlled names do not cross into GitLab.
PUBLIC_REVIEW_TOOL_CALL_NAMES = frozenset(
    {
        "code_comment",
        "code_search",
        "context_get",
        "context_list",
        "file_find",
        "file_read",
        "file_read_diff",
        "ocr_toolkit_evidence",
        "ocr_toolkit_evidence_coverage",
        "ocr_toolkit_evidence_search",
        "ocr_toolkit_review_diagram",
        "task_done",
    }
)


def is_workspace_result(result: object) -> bool:
    """Even an incomplete or conflicting workspace envelope is private."""
    return isinstance(result, dict) and (
        WORKSPACE_RESULT_KEY in result or result.get("schema_version") == WORKSPACE_RESULT_SCHEMA
    )


class OcrResultMissing(Exception):
    """The OCR result artifact is missing or unreadable on disk."""


class OcrResultMalformed(Exception):
    """The OCR result artifact exists but is not valid JSON."""


class OcrResultTooLarge(Exception):
    """The OCR result artifact exceeds the configured safety limit."""


@dataclass(frozen=True, slots=True)
class OcrToolkitAdvisory:
    """Carry one validated toolkit-authored numeric OCR advisory."""

    actual: int
    recommended: int


def parse_toolkit_advisory(value: Any) -> OcrToolkitAdvisory:
    """Parse the exact private toolkit advisory without accepting extensions."""

    if not isinstance(value, dict) or set(value) != {
        "schema_version",
        "kind",
        "actual",
        "recommended",
        "unit",
    }:
        raise OcrResultMalformed("OCR toolkit advisory has an unsupported schema")
    actual = value.get("actual")
    recommended = value.get("recommended")
    if (
        value.get("schema_version") != TOOLKIT_ADVISORY_SCHEMA_VERSION
        or value.get("kind") != TOOLKIT_ADVISORY_KIND
        or value.get("unit") != TOOLKIT_ADVISORY_UNIT
        or not isinstance(actual, int)
        or isinstance(actual, bool)
        or not isinstance(recommended, int)
        or isinstance(recommended, bool)
        or not 0 < recommended < actual <= MAX_TOOLKIT_ADVISORY_VALUE
    ):
        raise OcrResultMalformed("OCR toolkit advisory has invalid closed values")
    return OcrToolkitAdvisory(actual=actual, recommended=recommended)


def background_recommended_advisory(*, actual: int, recommended: int) -> OcrToolkitAdvisory:
    """Construct one validated background recommendation advisory."""

    return parse_toolkit_advisory(
        {
            "schema_version": TOOLKIT_ADVISORY_SCHEMA_VERSION,
            "kind": TOOLKIT_ADVISORY_KIND,
            "actual": actual,
            "recommended": recommended,
            "unit": TOOLKIT_ADVISORY_UNIT,
        }
    )


def toolkit_advisory_payload(advisory: OcrToolkitAdvisory) -> dict[str, object]:
    """Serialize a validated advisory into its exact private result shape."""

    payload: dict[str, object] = {
        "schema_version": TOOLKIT_ADVISORY_SCHEMA_VERSION,
        "kind": TOOLKIT_ADVISORY_KIND,
        "actual": advisory.actual,
        "recommended": advisory.recommended,
        "unit": TOOLKIT_ADVISORY_UNIT,
    }
    parse_toolkit_advisory(payload)
    return payload


def max_result_bytes() -> int:
    """Return the maximum OCR JSON artifact size to read into memory."""

    raw = os.getenv("OCR_MAX_RESULT_BYTES", str(DEFAULT_MAX_RESULT_BYTES)).strip()
    try:
        parsed = int(raw)
    except ValueError:
        print(
            f"OCR_MAX_RESULT_BYTES is not an integer; using default {DEFAULT_MAX_RESULT_BYTES}.",
            file=sys.stderr,
        )
        return DEFAULT_MAX_RESULT_BYTES

    if parsed <= 0:
        print(
            f"OCR_MAX_RESULT_BYTES must be positive; using default {DEFAULT_MAX_RESULT_BYTES}.",
            file=sys.stderr,
        )
        return DEFAULT_MAX_RESULT_BYTES

    if parsed > MAX_RESULT_BYTES_HARD_LIMIT:
        print(
            f"OCR_MAX_RESULT_BYTES exceeds hard limit {MAX_RESULT_BYTES_HARD_LIMIT}; "
            f"using {MAX_RESULT_BYTES_HARD_LIMIT}.",
            file=sys.stderr,
        )
        return MAX_RESULT_BYTES_HARD_LIMIT

    return parsed


def _open_result(path: Path) -> int:
    """Open one result artifact without following a final symlink."""

    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise OcrResultMissing(str(exc)) from exc
    metadata = os.fstat(descriptor)
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink > 1:
        os.close(descriptor)
        raise OcrResultMissing(f"OCR result is not a private regular file: {path}")
    return descriptor


def _open_result_parent(path: Path) -> int:
    """Open the result parent directory for descriptor-relative replacement."""

    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path.parent, flags)
    except OSError as exc:
        raise OcrResultMissing(str(exc)) from exc
    metadata = os.fstat(descriptor)
    if not stat.S_ISDIR(metadata.st_mode):
        os.close(descriptor)
        raise OcrResultMissing(f"OCR result parent is not a directory: {path.parent}")
    return descriptor


def _open_result_at(parent_descriptor: int, path: Path) -> int:
    """Open the result relative to its pinned parent without following a symlink."""

    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    try:
        descriptor = os.open(path.name, flags, dir_fd=parent_descriptor)
    except OSError as exc:
        raise OcrResultMissing(str(exc)) from exc
    metadata = os.fstat(descriptor)
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink > 1:
        os.close(descriptor)
        raise OcrResultMissing(f"OCR result is not a private regular file: {path}")
    return descriptor


def _create_private_temporary(parent_descriptor: int, path: Path) -> tuple[int, str]:
    """Create an owner-only sibling used for one atomic result replacement."""

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    for _attempt in range(128):
        name = f".{path.name}.{secrets.token_hex(8)}.tmp"
        try:
            descriptor = os.open(name, flags, 0o600, dir_fd=parent_descriptor)
        except FileExistsError:
            continue
        except OSError as exc:
            raise OcrResultMissing(
                f"could not create private OCR result replacement: {exc}"
            ) from exc
        try:
            os.fchmod(descriptor, 0o600)
        except OSError:
            os.close(descriptor)
            try:
                os.unlink(name, dir_fd=parent_descriptor)
            except OSError:
                pass
            raise
        return descriptor, name
    raise OcrResultMissing("could not allocate a private OCR result replacement")


def _write_all(descriptor: int, payload: bytes) -> None:
    """Write a complete encoded result or fail without replacing the original."""

    written = 0
    while written < len(payload):
        try:
            count = os.write(descriptor, payload[written:])
        except InterruptedError:
            continue
        if count <= 0:
            raise OSError("short write while preparing OCR result replacement")
        written += count


def _same_result_entry(parent_descriptor: int, path: Path, opened: os.stat_result) -> bool:
    """Return whether the directory entry still names the inspected result inode."""

    try:
        current = os.stat(path.name, dir_fd=parent_descriptor, follow_symlinks=False)
    except OSError:
        return False
    return (
        stat.S_ISREG(current.st_mode)
        and current.st_nlink == 1
        and current.st_dev == opened.st_dev
        and current.st_ino == opened.st_ino
    )


def _read_descriptor(descriptor: int, *, limit: int) -> bytes:
    """Read a bounded result payload from an already validated descriptor."""

    metadata = os.fstat(descriptor)
    if metadata.st_size > limit:
        raise OcrResultTooLarge(
            f"OCR result JSON is {metadata.st_size} bytes, above OCR_MAX_RESULT_BYTES={limit}"
        )
    os.lseek(descriptor, 0, os.SEEK_SET)
    chunks: list[bytes] = []
    remaining = limit + 1
    while remaining:
        chunk = os.read(descriptor, min(64 * 1024, remaining))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    data = b"".join(chunks)
    if len(data) > limit:
        raise OcrResultTooLarge(f"OCR result JSON grew above OCR_MAX_RESULT_BYTES={limit}")
    return data


def decode_ocr_json(data: bytes) -> Any:
    """Decode bounded native OCR JSON with unique keys and controlled errors."""

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise OcrResultMalformed(str(exc)) from exc
    try:

        def reject_duplicate_advisory(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key == TOOLKIT_ADVISORY_KEY and key in result:
                    raise OcrResultMalformed("OCR result repeats the reserved toolkit advisory")
                if key in result:
                    raise OcrResultMalformed("OCR result repeats a JSON field")
                result[key] = value
            return result

        return json.loads(text, object_pairs_hook=reject_duplicate_advisory)
    except (ValueError, RecursionError) as exc:
        raise OcrResultMalformed(str(exc)) from exc


class _RedactedPathResult(dict[str, Any]):
    """Keep loader-owned omission accounting outside the artifact schema."""

    def __init__(self, value: dict[str, Any], omitted_findings: int) -> None:
        super().__init__(value)
        self.omitted_findings = omitted_findings


def readback_omitted_findings(result: object) -> int:
    """Return the number of findings whose native path was redacted on readback."""

    return result.omitted_findings if isinstance(result, _RedactedPathResult) else 0


def _disabled_coverage_readback(
    original: dict[str, Any], sanitized: dict[str, Any]
) -> dict[str, Any]:
    """Keep only private Git identity exact and omit any finding whose path changed."""

    manifest = original.get("manifest")
    safe_manifest = sanitized.get("manifest")
    selected_paths: set[str] = set()
    if isinstance(manifest, dict) and isinstance(safe_manifest, dict):
        coverage = manifest.get("coverage")
        safe_coverage = safe_manifest.get("coverage")
        if isinstance(coverage, dict) and isinstance(safe_coverage, dict):
            for kind in ("selected", "completed", "excluded", "reused", "failed", "waived"):
                records = coverage.get(kind)
                sanitized_records = safe_coverage.get(kind)
                if not isinstance(records, list) or not isinstance(sanitized_records, list):
                    continue
                fields = (
                    ("item_id", "path", "old_path", "fingerprint")
                    if kind in {"selected", "completed", "excluded"}
                    else ("item_id",)
                )
                for record, safe_record in zip(records, sanitized_records, strict=True):
                    if isinstance(record, dict) and isinstance(safe_record, dict):
                        for field in fields:
                            value = record.get(field)
                            if isinstance(value, str):
                                safe_record[field] = value
                        if kind == "selected" and isinstance(path := record.get("path"), str):
                            selected_paths.add(path)

    comments = original.get("comments")
    safe_comments = sanitized.get("comments")
    if not isinstance(comments, list) or not isinstance(safe_comments, list):
        return sanitized
    retained: list[object] = []
    for comment, safe_comment in zip(comments, safe_comments, strict=True):
        if (
            isinstance(comment, dict)
            and isinstance(safe_comment, dict)
            and any(comment.get(field) != safe_comment.get(field) for field in ("path", "old_path"))
        ):
            path = comment.get("path")
            if not isinstance(path, str) or path not in selected_paths:
                raise OcrResultMalformed("OCR redacted finding is outside native selected coverage")
            continue
        retained.append(safe_comment)
    if len(retained) == len(comments):
        return sanitized
    sanitized["comments"] = retained
    return _RedactedPathResult(sanitized, len(comments) - len(retained))


def _sanitize_receipted_result(raw: dict[str, Any], metadata: dict[str, Any]) -> dict[str, Any]:
    """Keep optional Analysis redaction failures separate from required review data."""

    from ocr_toolkit.review_analysis import PRIVATE_RESULT_KEY

    if "analysis_hmac_sha256" not in metadata or PRIVATE_RESULT_KEY not in raw:
        return sanitize_ocr_value(raw)
    # Keep the canonical top-level key in collision detection while handling
    # the optional subtree independently of the primary review.
    placeholder = object()
    sanitized = sanitize_ocr_value({**raw, PRIVATE_RESULT_KEY: placeholder})
    # A configured secret can redact the key itself, so locate it by identity.
    del sanitized[next(key for key, value in sanitized.items() if value is placeholder)]
    analysis = raw[PRIVATE_RESULT_KEY]
    try:
        sanitize_ocr_value(analysis)
    except (RecursionError, RedactedKeyCollision):
        return sanitized
    # Posting verifies the exact candidate by HMAC and rechecks publication DLP.
    sanitized[PRIVATE_RESULT_KEY] = analysis
    return sanitized


def load_ocr_result(path: Path) -> Any:
    """Load and sanitize one bounded OCR JSON result from disk."""

    descriptor = _open_result(path)
    try:
        try:
            raw = decode_ocr_json(_read_descriptor(descriptor, limit=max_result_bytes()))
            if is_workspace_result(raw):
                # Expose only the refusal signal to posting, even for an
                # envelope combined with an invalid or copied CI receipt.
                return {WORKSPACE_RESULT_KEY: None}
            metadata = raw.get(TOOLKIT_RESULT_KEY) if isinstance(raw, dict) else None
            if (
                isinstance(metadata, dict)
                and type(metadata.get("schema_version")) is int
                and metadata["schema_version"] in ({13} | _COVERAGE_RECEIPT_SCHEMA_VERSIONS)
            ):
                from ocr_toolkit.review_receipt import toolkit_receipt_is_valid

                if not toolkit_receipt_is_valid(metadata):
                    raise OcrResultMalformed("OCR toolkit receipt is invalid")
                # Posting rechecks the two optional publication channels separately.
                scalar_metadata = {
                    key: value
                    for key, value in metadata.items()
                    if key not in {"diagram", "review_model", "analysis_hmac_sha256"}
                }
                if scalar_metadata != sanitize_ocr_value(scalar_metadata):
                    raise OcrResultMalformed("OCR toolkit receipt changed during redaction")
                # A current receipt claims a prepared publication model. Do
                # not let a hostile reload substitute raw active markup or
                # protected material, even if generic redaction could mask it.
                from ocr_toolkit.context.contracts import TextBudgets
                from ocr_toolkit.context.dlp import check_text
                from ocr_toolkit.context.dlp.decoding import RepresentationLimit
                from ocr_toolkit.context.dlp.result_prose import (
                    bounded_prose_text,
                    prose_slots,
                    prose_values,
                )
                from ocr_toolkit.reporting.warnings import ocr_warning_text

                dlp = metadata.get("dlp")
                enabled = not isinstance(dlp, dict) or dlp.get("enabled") is not False
                if enabled or metadata["schema_version"] in _COVERAGE_RECEIPT_SCHEMA_VERSIONS:
                    prose_budgets = TextBudgets(2_000_000, 8_000_000, 100_000)
                    # Bound complete consumer slots before leaf admission or
                    # generic recursive sanitization traverses their contents.
                    for _, value in prose_slots(raw):
                        try:
                            bounded_prose_text(value, prose_budgets)
                        except (RepresentationLimit, UnicodeError, ValueError) as exc:
                            raise OcrResultMalformed(
                                "OCR rendered prose exceeds its bounds"
                            ) from exc
                    for prose_path, text in prose_values(raw, include_keys=True):
                        checked = check_text(
                            text,
                            publication=True,
                            enabled=enabled,
                            budgets=prose_budgets,
                        )
                        if not checked.admitted or (
                            prose_path[0] != "warnings" and checked.text != text
                        ):
                            raise OcrResultMalformed("OCR publication prose is not prepared")
                    for prose_path, value in prose_slots(raw):
                        try:
                            text = bounded_prose_text(value, prose_budgets)
                            warning = prose_path[0] == "warnings"
                            if warning:
                                text = ocr_warning_text(value)
                        except (RepresentationLimit, UnicodeError, ValueError) as exc:
                            raise OcrResultMalformed(
                                "OCR rendered prose exceeds its bounds"
                            ) from exc
                        if not text:
                            continue
                        checked = check_text(
                            text, publication=True, enabled=enabled, budgets=prose_budgets
                        )
                        if not checked.admitted or (not warning and checked.text != text):
                            raise OcrResultMalformed("OCR publication prose is not prepared")
                sanitized = _sanitize_receipted_result(raw, metadata)
                # Preserve exact diagram conditions for source-proof and DLP
                # validation by the publication owner.
                sanitized[TOOLKIT_RESULT_KEY] = metadata
                if not enabled and metadata["schema_version"] in _COVERAGE_RECEIPT_SCHEMA_VERSIONS:
                    sanitized = _disabled_coverage_readback(raw, sanitized)
            else:
                sanitized = sanitize_ocr_value(raw)
            return sanitized
        except (RecursionError, RedactedKeyCollision) as exc:
            raise OcrResultMalformed(str(exc)) from exc
    finally:
        os.close(descriptor)


def _analysis_input_limit(handoff_limit: int) -> int:
    """Bound the transient native report, its raw duplicate and metadata independently."""
    return handoff_limit + ANALYSIS_INPUT_HEADROOM_BYTES


def inspect_ocr_result(path: Path, *, analysis_input: bool = False) -> Any:
    """Load bounded raw OCR JSON for a pre-publication policy owner."""

    descriptor = _open_result(path)
    try:
        limit = max_result_bytes()
        return decode_ocr_json(
            _read_descriptor(
                descriptor, limit=_analysis_input_limit(limit) if analysis_input else limit
            )
        )
    finally:
        os.close(descriptor)


def encode_ocr_result(result: Mapping[str, Any]) -> bytes:
    """Serialize one result using the same byte representation as the handoff."""

    return json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


@dataclass(slots=True)
class ResultReplacement:
    """Bind a post-delivery update to the original and replacement file identities."""

    original: os.stat_result
    replacement: os.stat_result | None = None


def transform_ocr_result(
    path: Path,
    transformer: Callable[[dict[str, Any]], Mapping[str, Any]],
    *,
    optional_field: str | None = None,
    identity: ResultReplacement | None = None,
) -> dict[str, Any]:
    """Atomically replace one hostile OCR result with a validated transformation.

    The transformer observes the same inode that is replaced. This lets policy
    owners inspect, project, and attach metadata without a check/use gap in
    which another process could swap an unchecked result into the publication
    path.
    """

    limit = max_result_bytes()
    parent_descriptor = _open_result_parent(path)
    descriptor = -1
    temporary_descriptor = -1
    temporary_name = ""
    try:
        descriptor = _open_result_at(parent_descriptor, path)
        opened = os.fstat(descriptor)
        if identity is not None and (
            not same_file_identity(identity.original, opened)
            or identity.original.st_size != opened.st_size
            or identity.original.st_mtime_ns != opened.st_mtime_ns
        ):
            raise OcrResultMissing("delivered result changed before update")
        input_limit = _analysis_input_limit(limit) if optional_field is not None else limit
        result = decode_ocr_json(_read_descriptor(descriptor, limit=input_limit))
        if not isinstance(result, dict):
            raise OcrResultMalformed("OCR result JSON must be an object")
        try:
            transformed = dict(transformer(result))
        except RecursionError as exc:
            raise OcrResultMalformed(str(exc)) from exc

        encoded = encode_ocr_result(transformed)
        if len(encoded) > limit:
            with_model = transformed.copy()
            receipt = transformed.get(TOOLKIT_RESULT_KEY)
            if isinstance(receipt, dict) and "review_model" in receipt:
                publication = receipt.get("publication")
                if (
                    isinstance(publication, dict)
                    and publication.get("state") == "publication-filtered"
                    and transformed.get("llm") == {"model": receipt["review_model"]}
                ):
                    del transformed["llm"]
                transformed[TOOLKIT_RESULT_KEY] = {
                    k: v for k, v in receipt.items() if k != "review_model"
                }
                encoded = encode_ocr_result(transformed)
        if len(encoded) > limit and optional_field is not None and optional_field in transformed:
            without_model = transformed
            transformed = with_model
            del transformed[optional_field]
            receipt = transformed.get(TOOLKIT_RESULT_KEY)
            if isinstance(receipt, dict):
                transformed[TOOLKIT_RESULT_KEY] = {
                    k: v for k, v in receipt.items() if k != "analysis_hmac_sha256"
                }
            encoded = encode_ocr_result(transformed)
            if len(encoded) > limit and "review_model" in with_model.get(TOOLKIT_RESULT_KEY, {}):
                transformed = without_model
                transformed.pop(optional_field, None)
                transformed[TOOLKIT_RESULT_KEY].pop("analysis_hmac_sha256", None)
                encoded = encode_ocr_result(transformed)
        if len(encoded) > limit:
            raise OcrResultTooLarge(
                f"transformed OCR result JSON exceeds OCR_MAX_RESULT_BYTES={limit}"
            )
        temporary_descriptor, temporary_name = _create_private_temporary(parent_descriptor, path)
        try:
            _write_all(temporary_descriptor, encoded)
            os.fsync(temporary_descriptor)
            replacement = os.fstat(temporary_descriptor)
        except OSError as exc:
            raise OcrResultMissing(
                f"could not write private OCR result replacement: {exc}"
            ) from exc
        finally:
            os.close(temporary_descriptor)
            temporary_descriptor = -1
        if not _same_result_entry(parent_descriptor, path, opened):
            raise OcrResultMissing("OCR result changed while toolkit policy was applied")
        try:
            os.replace(
                temporary_name,
                path.name,
                src_dir_fd=parent_descriptor,
                dst_dir_fd=parent_descriptor,
            )
        except OSError as exc:
            raise OcrResultMissing(f"could not replace private OCR result: {exc}") from exc
        temporary_name = ""
        if identity is not None:
            identity.replacement = replacement
        fsync_directory(parent_descriptor)
        return transformed
    finally:
        if temporary_descriptor >= 0:
            os.close(temporary_descriptor)
        if temporary_name:
            try:
                os.unlink(temporary_name, dir_fd=parent_descriptor)
            except FileNotFoundError:
                pass
        if descriptor >= 0:
            os.close(descriptor)
        os.close(parent_descriptor)


def attach_toolkit_metadata(
    path: Path, metadata_factory: Callable[[dict[str, Any]], Mapping[str, Any]]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Inspect one OCR result and attach toolkit metadata through the same descriptor.

    Existing toolkit metadata is rejected so provider-controlled output cannot
    impersonate the review-time receipt. The private result artifact is opened
    without following symlinks and restricted to its owner after the rewrite.
    """

    metadata: dict[str, Any] = {}

    def attach(result: dict[str, Any]) -> dict[str, Any]:
        if TOOLKIT_RESULT_KEY in result:
            raise OcrResultMalformed(f"OCR result contains reserved field {TOOLKIT_RESULT_KEY!r}")
        metadata.update(metadata_factory(result))
        # Schema ownership remains with the toolkit even if a future internal
        # producer accidentally returns a conflicting key.
        metadata["schema_version"] = TOOLKIT_RESULT_SCHEMA_VERSION
        return {**result, TOOLKIT_RESULT_KEY: metadata}

    transformed = transform_ocr_result(path, attach)
    return transformed, metadata
