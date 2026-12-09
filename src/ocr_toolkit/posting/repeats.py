"""Conservative cross-revision carry-forward for previously published inline roots."""

import time
from collections.abc import Callable
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.posting.comments import comment_line
from ocr_toolkit.posting.markers import repeat_digest
from ocr_toolkit.posting.source_suggestions import SuggestionSourceReader
from ocr_toolkit.posting.suggestions import SuggestionState

# Optional proof has a single deadline and a finite read/retention budget per post.
MAX_SOURCE_FILES = 32
MAX_FILE_BYTES = 128 * 1024
MAX_MATCHES = 256
Anchor = tuple[str, str, int]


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
    locate: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], int]:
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

    # Prepare only plausible candidates. A location-less finding may have been
    # published at an inferred line; the digest uses relative coordinates.
    candidates = {}
    remaps = 0
    for original in comments:
        if len(candidates) >= MAX_MATCHES or time.monotonic() >= deadline:
            break
        comment = original
        if comment_line(original) <= 0 and locate and remaps < 8 and original.get("path"):
            provisional = {**original, "line": 1}
            provisional.pop("old_path", None)
            if repeat_digest(provisional) in history:
                remaps += 1
                comment = locate(original.copy())
        digest = repeat_digest(comment)
        if digest and digest in history:
            candidates[id(original)] = (comment, history[digest])
    suggestions = SuggestionSourceReader(
        Path.cwd(), head, [value[0] for value in candidates.values()], local_only=True
    )
    retained = set()
    attempts = 0
    for key, (comment, anchors) in candidates.items():
        path = comment.get("path")
        if not isinstance(path, str) or time.monotonic() >= deadline:
            continue
        line = comment_line(comment)
        if suggestions.evaluate(comment, path).state not in {
            SuggestionState.ABSENT,
            SuggestionState.ACTIONABLE,
        }:
            continue
        if (head, path, line) in anchors:
            retained.add(key)
            continue
        span = max(comment.get("line", line), comment.get("end_line", line), line) - line + 1
        for revision, previous_path, old_line in anchors:
            if attempts >= MAX_MATCHES or time.monotonic() >= deadline:
                break
            attempts += 1
            if previous_path == path:
                old, new = source(revision, path), source(head, path)
                if (
                    old is not None
                    and new is not None
                    and _same_anchor(old, new, old_line, line, span)
                ):
                    retained.add(key)
                    break
    return [comment for comment in comments if id(comment) not in retained], len(retained)
