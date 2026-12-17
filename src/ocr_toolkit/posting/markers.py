"""OCR bot note markers, fingerprints, and ownership checks."""

from __future__ import annotations

import hashlib
import json
import re
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from ocr_toolkit.ocr_result import PUBLIC_FINDING_FIELDS
from ocr_toolkit.posting.comments import clean_text, code_text, comment_line, line_number
from ocr_toolkit.posting.fallback import fallback_title_pattern

if TYPE_CHECKING:
    from ocr_toolkit.posting.gitlab import GitLabConfig

REVIEW_REVISION: ContextVar[tuple[str, int] | None] = ContextVar("review_revision", default=None)

MARKER = "<!-- open-code-review-bot -->"
WRITE_ID_RE = re.compile(r"[0-9a-f]{32}")
WRITE_MARKER_RE = re.compile(
    r"<!-- open-code-review-write id=([0-9a-f]{32})(?: repeat=([0-9a-f]{64}))? -->"
)


MARKER_WITH_FINGERPRINT_RE = re.compile(
    r"^<!-- open-code-review-bot(?:[ \t]+fp=([0-9a-f]{8,64}))?(?: head=(?P<head>[0-9a-f]{40}) version=(?P<version>[1-9][0-9]{0,18}))?[ \t]*-->(?=\r?\n|\Z)"
)
SUMMARY_RUN_MARKER_RE = re.compile(r"(?m)^<!-- open-code-review-summary run=[0-9a-f]{32} -->$")
SETUP_PENDING_MARKER = "<!-- open-code-review-setup-pending -->"
TERMINAL_MR_MARKER = "<!-- open-code-review-terminal-merge-request -->"


OCR_REPLY_COMMAND_RE = re.compile(
    r"(?i)\A[ \t]*/ocr[ \t]+(suppress|resolve)[ \t]*(?:\r?\n[ \t]*)*\Z"
)


FINGERPRINT_LEN = 32  # hex characters (= 16 raw bytes from blake2b)


def reviewer_command_from_body(body: object, *, bot_username: str | None) -> str | None:
    """Parse one exact slash or live-bot mention lifecycle command."""

    if not isinstance(body, str):
        return None
    slash = OCR_REPLY_COMMAND_RE.fullmatch(body)
    if slash is not None:
        return slash.group(1).lower()
    if bot_username is None:
        return None
    mention = re.fullmatch(
        rf"(?i)[ \t]*@{re.escape(bot_username)}[ \t]+(suppress|resolve)"
        rf"[ \t]*(?:\r?\n[ \t]*)*",
        body,
    )
    return mention.group(1).lower() if mention is not None else None


def build_write_marker(write_id: str, repeat: str | None = None) -> str:
    """Render one independent create-attempt correlation marker."""

    if WRITE_ID_RE.fullmatch(write_id) is None:
        raise ValueError("write id must be 32 lowercase hexadecimal characters")
    if repeat is not None and not re.fullmatch(r"[a-f0-9]{64}", repeat):
        raise ValueError("invalid repeat digest")
    suffix = f" repeat={repeat}" if repeat is not None else ""
    return f"<!-- open-code-review-write id={write_id}{suffix} -->"


def write_id_from_body(body: str) -> str | None:
    """Parse the exact write marker from one toolkit-owned marker preamble.

    Finding text is untrusted visible content and may quote marker-like syntax;
    only the line immediately after the ownership marker carries write identity.
    """

    if not note_starts_with_marker(body):
        return None
    lines = body.splitlines()
    if len(lines) < 2:
        return None
    match = WRITE_MARKER_RE.fullmatch(lines[1])
    return match.group(1) if match is not None else None


def fallback_manifest(identities: tuple[str, ...], content: str) -> str:
    """Bind the generated per-finding retry identities to this exact fallback body."""
    digest = hashlib.sha256(content.encode()).hexdigest()
    return f"<!-- open-code-review-fallback sha256={digest} findings={' '.join(identities)} -->"


def published_fallback_identities(body: str) -> list[tuple[str, str]]:
    """Read only the owned fallback preamble; edits invalidate the whole chunk."""
    if not write_id_from_body(body):
        return []
    parts = body.replace("\r\n", "\n").split("\n", 3)
    if len(parts) != 4 or not fallback_title_pattern().match(parts[3]):
        return []
    match = re.fullmatch(
        r"<!-- open-code-review-fallback sha256=([0-9a-f]{64}) findings=([a-z0-9: ]*) -->",
        parts[2],
    )
    if not match or hashlib.sha256(parts[3].encode()).hexdigest() != match[1]:
        return []
    pairs = []
    for item in match[2].split():
        key, _, severity = item.partition(":")
        if not re.fullmatch(r"[a-f0-9]{64}", key) or severity not in {
            "",
            "low",
            "medium",
            "high",
            "critical",
        }:
            return []
        pairs.append((key, severity))
    return pairs


def fallback_digest(comment: dict[str, Any]) -> str | None:
    """Identify an exact fallback finding including absolute coordinates and code whitespace."""
    fields = {key: value for key, value in comment.items() if key in PUBLIC_FINDING_FIELDS}
    if not fields or any(type(value) not in (str, int) for value in fields.values()):
        return None
    payload = json.dumps(fields, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def repeat_digest(comment: dict[str, Any]) -> str | None:
    """Bind public finding fields exactly, expressing line coordinates relative to the anchor."""
    anchor = comment_line(comment)
    if anchor <= 0:
        return None
    fields = {key: value for key, value in comment.items() if key in PUBLIC_FINDING_FIELDS}
    if any(type(value) not in (str, int) for value in fields.values()):
        return None
    for key in ("line", "start_line", "end_line"):
        if key in fields:
            if type(fields[key]) is not int or fields[key] < anchor:
                return None
            fields[key] -= anchor
    payload = json.dumps(fields, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def published_repeat_digest(body: str) -> str | None:
    """Accept the write preamble only, never marker-like text in a finding."""
    lines = body.split("\n", 2)
    if len(lines) < 3 or not fingerprint_from_marker(lines[0].removesuffix("\r")):
        return None
    match = WRITE_MARKER_RE.fullmatch(lines[1].removesuffix("\r"))
    return match.group(2) if match else None


def build_summary_run_marker(run_id: str) -> str:
    """Render a unique bounded marker used to find the current summary note."""

    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("summary run id must be 32 lowercase hexadecimal characters")
    return f"<!-- open-code-review-summary run={run_id} -->"


def has_terminal_mr_marker(body: str) -> bool:
    """Parse terminal control metadata only from its reserved preamble line."""

    if not note_starts_with_marker(body):
        return False
    lines = body.splitlines()
    return len(lines) >= 2 and lines[1] == TERMINAL_MR_MARKER


def _digest_payload(parts: list[str], digest_size: int = FINGERPRINT_LEN // 2) -> str:
    """Return a blake2b digest for normalized fingerprint fields."""

    return hashlib.blake2b("\n".join(parts).encode("utf-8"), digest_size=digest_size).hexdigest()


def _normalized_payload_parts(
    comment: dict[str, Any], *, line_based: bool = False
) -> list[str] | None:
    """Build shared canonical fingerprint fields, or None for invalid input."""

    path = clean_text(comment.get("path"))
    if not path:
        return None

    content = clean_text(comment.get("content"))
    suggestion = code_text(comment.get("suggestion_code"))
    existing = code_text(comment.get("existing_code"))
    category = clean_text(comment.get("category"))
    rule_id = clean_text(comment.get("rule_id"))
    line = comment_line(comment)
    if line_based:
        start_line = line_number(comment.get("start_line") or comment.get("line"))
        return [
            path.strip(),
            str(start_line),
            rule_id.lower(),
            category.lower(),
            " ".join(content.lower().split()),
            " ".join(suggestion.split()),
        ]

    parts = [
        path.strip(),
        rule_id.lower(),
        category.lower(),
        " ".join(content.lower().split()),
        " ".join(existing.split()),
        " ".join(suggestion.split()),
    ]
    if not existing.strip():
        parts.append(str(line))

    return parts


def _fingerprint_payload(comment: dict[str, Any]) -> bytes | None:
    """Build the canonical payload bytes for a fingerprint, or None."""

    parts = _normalized_payload_parts(comment)
    if parts is None:
        return None
    return "\n".join(parts).encode("utf-8")


def _line_based_fingerprint_payload(comment: dict[str, Any]) -> bytes | None:
    """Build the previous line-based payload for compatibility checks."""

    parts = _normalized_payload_parts(comment, line_based=True)
    if parts is None:
        return None
    return "\n".join(parts).encode("utf-8")


def comment_fingerprint(comment: dict[str, Any]) -> str | None:
    """Return a stable short hash describing one OCR finding.

    The hash combines path, normalized review text, and the commented code
    fragment (`existing_code`) when OCR provides it. It omits the anchor line
    only when that code anchor exists, so resolved findings and `/ocr suppress`
    survive ordinary line shifts without broadening generic no-code comments
    across a whole file. Returns None for comments missing a usable path.

    Uses 16 raw bytes (32 hex chars) to keep birthday-collision risk
    well below MR sizes the bot is likely to see. The marker regex
    accepts 8–64 hex chars, so the wider hash is forward-compatible.
    Older markers used a line-based payload; filter code checks those
    compatibility hashes alongside this value.
    """

    payload = _fingerprint_payload(comment)
    if payload is None:
        return None
    return hashlib.blake2b(payload, digest_size=FINGERPRINT_LEN // 2).hexdigest()


def line_based_comment_fingerprint(comment: dict[str, Any]) -> str | None:
    """Return the previous 32-hex line-based fingerprint for compatibility."""

    payload = _line_based_fingerprint_payload(comment)
    if payload is None:
        return None
    return hashlib.blake2b(payload, digest_size=FINGERPRINT_LEN // 2).hexdigest()


def occurrence_comment_fingerprint(comment: dict[str, Any], occurrence_index: int) -> str | None:
    """Return a fingerprint that separates repeated identical findings."""

    base = comment_fingerprint(comment)
    if base is None or occurrence_index <= 0:
        return base

    return _digest_payload([base, f"occurrence:{occurrence_index}"])


def annotate_comment_fingerprints(
    comments: list[dict[str, Any]], existing_key: str = "_ocr_fingerprint"
) -> None:
    """Attach occurrence-aware fingerprints to OCR comments in posting order."""

    grouped: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for index, comment in enumerate(comments):
        base = comment_fingerprint(comment)
        if base is None:
            comment.pop(existing_key, None)
            continue
        grouped.setdefault(base, []).append((index, comment))

    for base, indexed_comments in grouped.items():
        ordered_comments = sorted(
            indexed_comments,
            key=lambda item: (
                comment_line(item[1]),
                clean_text(item[1].get("path")),
                code_text(item[1].get("existing_code")),
                code_text(item[1].get("suggestion_code")),
                item[0],
            ),
        )
        for occurrence, (_index, comment) in enumerate(ordered_comments):
            comment[existing_key] = occurrence_comment_fingerprint(comment, occurrence)


def unique_publication_comments(
    original: list[dict[str, Any]], unsuppressed: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Publish one copy unless a reviewer suppressed any occurrence of that exact finding."""
    eligible_ids = {id(comment) for comment in unsuppressed}
    by_finding: dict[str, dict[str, Any] | None] = {}
    for comment in original:
        fields = {k: v for k, v in comment.items() if k != "_ocr_fingerprint"}
        key = json.dumps(fields, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        if id(comment) in eligible_ids:
            by_finding.setdefault(key, comment)
        else:
            by_finding[key] = None
    return [comment for comment in by_finding.values() if comment is not None]


def legacy_comment_fingerprint(comment: dict[str, Any]) -> str | None:
    """Return the pre-migration 16-hex fingerprint for one OCR finding.

    Why: markers produced before the 8→16 byte digest migration are still
    stored in resolved or suppressed discussions. Without this companion,
    `/ocr suppress` decisions made under the old length would silently stop
    suppressing their findings after the migration. Same line-based
    payload as the previous fingerprint implementation, narrower digest.
    """

    payload = _line_based_fingerprint_payload(comment)
    if payload is None:
        return None
    return hashlib.blake2b(payload, digest_size=8).hexdigest()


def comment_fingerprint_candidates(comment: dict[str, Any]) -> set[str]:
    """Return current and backward-compatible fingerprints for a comment."""

    annotated = comment.get("_ocr_fingerprint")
    if isinstance(annotated, str) and annotated:
        # For duplicate findings, the annotated marker is the current run's
        # identity. Do not also include the base hash: suppressing the first
        # duplicate would suppress every later duplicate in the same file.
        candidates = {annotated}
        if line_number(comment.get("start_line") or comment.get("line")) > 0:
            line_fingerprint = line_based_comment_fingerprint(comment)
            legacy_fingerprint = legacy_comment_fingerprint(comment)
            if line_fingerprint:
                candidates.add(line_fingerprint)
            if legacy_fingerprint:
                candidates.add(legacy_fingerprint)
        return {fingerprint for fingerprint in candidates if fingerprint}

    candidates = set(
        filter(
            None,
            (
                comment_fingerprint(comment),
                line_based_comment_fingerprint(comment),
                legacy_comment_fingerprint(comment),
            ),
        )
    )
    return {fingerprint for fingerprint in candidates if fingerprint}


def build_marker(fingerprint: str | None) -> str:
    """Render the OCR marker, embedding the fingerprint when available."""

    revision = REVIEW_REVISION.get()
    return (
        "<!-- open-code-review-bot"
        + (f" fp={fingerprint}" if fingerprint else "")
        + (f" head={revision[0]} version={revision[1]}" if revision else "")
        + " -->"
    )


def note_review_revision(body: str) -> tuple[str, int] | None:
    match = MARKER_WITH_FINGERPRINT_RE.match(body)
    if not match or not match["head"]:
        return None
    return match["head"], int(match["version"])


def note_starts_with_marker(body: str) -> bool:
    """Return whether a note body is owned by this script format."""

    return bool(MARKER_WITH_FINGERPRINT_RE.match(body))


def fingerprint_from_marker(body: str) -> str | None:
    """Return the fingerprint embedded in a bot marker, if any."""

    match = MARKER_WITH_FINGERPRINT_RE.match(body)
    if not match:
        return None
    return match.group(1)


def finding_fingerprints_from_marked_body(body: str) -> set[str]:
    """Return finding markers only from one already author-validated bot body."""

    fingerprint = fingerprint_from_marker(body)
    return {fingerprint} if fingerprint is not None else set()


def has_summary_run_marker(body: str) -> bool:
    """Return whether one author-validated bot body contains a summary identity."""

    if not note_starts_with_marker(body):
        return False
    lines = body.splitlines()
    start = 2 if len(lines) > 1 and WRITE_MARKER_RE.fullmatch(lines[1]) else 1
    return len(lines) > start and SUMMARY_RUN_MARKER_RE.fullmatch(lines[start]) is not None


def has_setup_pending_marker(body: str) -> bool:
    """Return whether the protected preamble identifies one setup-pending note."""

    if not note_starts_with_marker(body):
        return False
    lines = body.splitlines()
    start = 2 if len(lines) > 1 and WRITE_MARKER_RE.fullmatch(lines[1]) else 1
    if lines[start : start + 1] == [SETUP_PENDING_MARKER]:
        return True
    headings = {"**Open Code Review setup is pending**", "**⏳ Open Code Review setup is pending**"}
    return (
        len(lines) > start
        and lines[start] in headings
        and lines[start + 1 : start + 3] == ["", SETUP_PENDING_MARKER]
    )


def author_id_from_note(note: dict[str, Any]) -> int | None:
    """Extract author id from a published note or draft note object."""

    raw_author_id = note.get("author_id")

    if raw_author_id is None:
        author = note.get("author")
        if isinstance(author, dict):
            raw_author_id = author.get("id")

    if isinstance(raw_author_id, int) and not isinstance(raw_author_id, bool) and raw_author_id > 0:
        return raw_author_id
    return None


def is_diff_note(note: dict[str, Any]) -> bool:
    """Return True if a note belongs to an inline (diff) discussion.

    Such notes are owned by the /discussions cycle and must NOT be
    deleted via DELETE /notes/{id}, otherwise a reviewer-preserved
    thread (resolved, /ocr suppress, /ocr resolve) gets destroyed despite our
    decision to preserve it.
    """

    if note.get("type") == "DiffNote":
        return True
    if isinstance(note.get("position"), dict):
        return True
    return False


def is_own_bot_note(config: GitLabConfig, note: dict[str, Any], body_field: str) -> bool:
    """Return whether a note belongs to this bot and this script.

    Authorship must be positively verifiable. If `current_user_id` could
    not be resolved (see `print_user_id_failure_banner`) or the note has
    no author id, refuse to claim ownership — otherwise this bot might
    delete notes written by other users whose body happens to start with
    the same MARKER.
    """

    body = str(note.get(body_field) or "")
    if not note_starts_with_marker(body):
        return False

    if config.current_user_id is None:
        return False

    actual_author_id = author_id_from_note(note)
    if actual_author_id is None:
        return False

    return actual_author_id == config.current_user_id
