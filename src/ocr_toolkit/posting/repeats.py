"""Conservative cross-revision carry-forward for previously published inline roots."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.posting.comments import comment_line
from ocr_toolkit.posting.markers import repeat_digest
from ocr_toolkit.posting.suggestions import SuggestionState, evaluate_suggestion

# Optional proof has a single deadline and a finite read/retention budget per post.
MAX_SOURCE_FILES = 32
MAX_FILE_BYTES = 128 * 1024
MAX_MATCHES = 256


@dataclass(frozen=True)
class ProjectedAnchor:
    """Require the current GitLab position and, when provided, prove its original line."""

    original_head: str
    path: str
    line: int
    original_line: int | None = None


Anchor = tuple[str, str, int] | ProjectedAnchor


def _same_anchor(old: bytes, new: bytes, before: int, after: int, span: int) -> bool:
    """Locate the entire range in an unchanged prefix or suffix of the two blobs."""
    if span < 1 or b"\x00" in old or b"\x00" in new:
        return False
    if old == new:
        return before == after and after + span - 1 <= old.count(b"\n") + int(
            bool(old) and not old.endswith(b"\n")
        )

    # Include the terminator so a missing final LF remains distinguishable.
    def lines(blob: bytes) -> list[bytes]:
        parts = blob.split(b"\n")
        return [part + b"\n" for part in parts[:-1]] + ([parts[-1]] if parts[-1] else [])

    left, right = lines(old), lines(new)
    if before + span - 1 > len(left) or after + span - 1 > len(right):
        return False
    anchor = left[before - 1]
    if (
        not anchor.strip()
        or anchor != right[after - 1]
        or left.count(anchor) != 1
        or right.count(anchor) != 1
    ):
        return False
    if before == after and left[: before + span - 1] == right[: after + span - 1]:
        return True
    return left[before - 1 :] == right[after - 1 :]


def filter_cross_revision_repeats(
    comments: list[dict[str, Any]],
    history: dict[str, set[Anchor]],
    head: str,
    *,
    matched_roots: set[tuple[str, Anchor]] | None = None,
    locate_missing: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Retain exact repeats only with a proven position and a valid suggestion."""
    if not history:
        return comments, 0
    files: dict[tuple[str, str], bytes | None] = {}
    reader: GitRepositoryReader | None = None
    deadline = time.monotonic() + 3

    def source(revision: str, path: str) -> bytes | None:
        nonlocal reader
        key = (revision, path)
        if key not in files and len(files) < MAX_SOURCE_FILES:
            files[key] = None
            try:
                if reader is None:
                    reader = GitRepositoryReader(
                        Path.cwd(),
                        max_file_bytes=MAX_FILE_BYTES,
                        deadline=deadline,
                        local_only=True,
                    )
                files[key] = reader.read_blob(revision, path)
            except (RepositoryEvidenceError, TimeoutExpired, OSError, ValueError):
                pass
        return files.get(key)

    kept = []
    attempts = 0
    for index, comment in enumerate(comments):
        if attempts >= MAX_MATCHES or time.monotonic() >= deadline:
            kept.extend(comments[index:])
            break
        original = comment
        if locate_missing and comment_line(comment) <= 0:
            # Keep the original coordinates for fallback matching and publication.
            attempts += 1
            comment = locate_missing(comment.copy())
        digest = repeat_digest(comment)
        anchors = history.get(digest) if digest else None
        matched = False
        path = comment.get("path")
        line = comment_line(comment)
        if digest and anchors and isinstance(path, str) and line > 0:
            if (head, path, line) in anchors and not comment.get("suggestion_code"):
                if matched_roots is not None:
                    matched_roots.add((digest, (head, path, line)))
                continue
            for anchor in anchors:
                if attempts >= MAX_MATCHES or time.monotonic() >= deadline:
                    break
                attempts += 1
                if isinstance(anchor, ProjectedAnchor):
                    if (path, line) != (anchor.path, anchor.line):
                        continue
                    revision, previous_path, old_line = (
                        anchor.original_head,
                        path,
                        anchor.original_line or line,
                    )
                else:
                    revision, previous_path, old_line = anchor
                if path != previous_path:
                    continue
                if revision != head or line != old_line:
                    old, new = source(revision, path), source(head, path)
                    if old is None or new is None:
                        continue
                    if (
                        isinstance(anchor, ProjectedAnchor)
                        and anchor.original_line is None
                        and old != new
                    ):
                        continue
                    span = (
                        max(
                            comment.get("line", line),
                            comment.get("end_line", line),
                            line,
                        )
                        - line
                        + 1
                    )
                    if not _same_anchor(old, new, old_line, line, span):
                        continue
                if comment.get("suggestion_code"):
                    blob = source(head, path)
                    if blob is None or b"\x00" in blob:
                        continue
                    try:
                        text = blob.decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                    if (
                        evaluate_suggestion(comment, path, lambda _: text).state
                        != SuggestionState.ACTIONABLE
                    ):
                        continue
                if matched_roots is not None:
                    matched_roots.add((digest, anchor))
                matched = True
                break
        if not matched:
            kept.append(original)
    return kept, len(comments) - len(kept)
