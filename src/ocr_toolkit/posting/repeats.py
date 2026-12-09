"""Conservative cross-revision carry-forward for previously published inline roots."""

import time
from pathlib import Path
from subprocess import TimeoutExpired
from typing import Any

from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.posting.comments import comment_line
from ocr_toolkit.posting.markers import repeat_digest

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

    kept = []
    attempts = 0
    for comment in comments:
        digest = repeat_digest(comment)
        anchors = history.get(digest) if digest else None
        if not anchors or attempts >= MAX_MATCHES or time.monotonic() >= deadline:
            kept.append(comment)
            continue
        attempts += 1
        line = comment_line(comment)
        current_path = comment.get("path")
        if isinstance(current_path, str) and (head, current_path, line) in anchors:
            continue
        if len(anchors) != 1:
            kept.append(comment)
            continue
        revision, path, old_line = next(iter(anchors))
        if path == comment.get("path"):
            old, new = source(revision, path), source(head, path)
            span = max(comment.get("line", line), comment.get("end_line", line), line) - line + 1
            if old is not None and new is not None and _same_anchor(old, new, old_line, line, span):
                continue
        kept.append(comment)
    return kept, len(comments) - len(kept)
