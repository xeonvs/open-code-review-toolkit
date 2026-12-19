"""Find independent technical tokens only in qualified, completed head objects."""

from __future__ import annotations

import subprocess
import time
import unicodedata
from pathlib import Path

from ocr_toolkit.analysis_plan import AnalysisPlan
from ocr_toolkit.analysis_quotes import technical_tokens
from ocr_toolkit.evidence.gitlink_projection import (
    GitlinkProjection,
    ReviewSelection,
    manifest_item_id,
    review_manifest_omissions,
)
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError

_MAX_FILES = 128
_MAX_FILE_BYTES = 128_000
_MAX_TOTAL_BYTES = 2_000_000


def independent_tokens(
    plan: AnalysisPlan,
    report: str,
    *,
    source_root: Path,
    object_root: Path,
    projection: GitlinkProjection,
    selection: ReviewSelection,
    native_result: dict[str, object],
) -> frozenset[str]:
    """Return no exemption whenever reviewed selection or file identity is unproven."""
    targets = technical_tokens(plan.text) & technical_tokens(report)
    if not targets or plan.path is None:
        return frozenset()
    try:
        review_manifest_omissions(projection, selection, native_result)
    except RepositoryEvidenceError:
        return frozenset()
    completed = {record["item_id"] for record in native_result["manifest"]["coverage"]["completed"]}
    relative = (
        plan.path.relative_to(source_root).as_posix()
        if plan.path.is_relative_to(source_root)
        else None
    )
    plan_path = _path_key(relative) if relative is not None else None

    # Include the historical contents along a rename as possible copies of the
    # supplied plan. A live plan can differ from either reviewed endpoint.
    objects = {change.path: change.after for change in projection.plan.ordinary}
    alias_oids = set()
    for entry in projection.original_diff:
        if plan_path is not None and any(
            name is not None and _path_key(name) == plan_path
            for name in (entry.old_path, entry.new_path)
        ):
            alias_oids.update((entry.old_oid, entry.new_oid))
    if relative is not None and not alias_oids:
        try:
            reader = GitRepositoryReader(
                object_root, local_only=True, deadline=time.monotonic() + 2
            )
            # An unchanged plan may also have been copied to another changed file.
            for ref in (projection.plan.base_sha, projection.plan.head_sha):
                plan_object = reader.object_at(ref, relative)
                if plan_object is not None:
                    alias_oids.add(plan_object.object_sha)
        except (OSError, RepositoryEvidenceError, subprocess.TimeoutExpired):
            return frozenset()
        if not alias_oids:
            # A path absent at both endpoints might be an untracked plan or a
            # differently spelled alias. Neither proves which blobs to exclude.
            return frozenset()

    entries = []
    for entry in selection.selected:
        if (
            manifest_item_id(entry) in completed
            and entry.new_path is not None
            and entry.new_mode in ("100644", "100755")
            and entry.new_oid not in alias_oids
            and entry.new_path not in projection.binary_paths
            and (source := objects.get(entry.new_path)) is not None
            and source.object_sha == entry.new_oid
        ):
            entries.append(source)
    if not entries or len(entries) > _MAX_FILES:
        return frozenset()
    try:
        reader = GitRepositoryReader(
            object_root,
            max_file_bytes=_MAX_FILE_BYTES,
            local_only=True,
            deadline=time.monotonic() + 3,
        )
        blobs = reader.read_candidate_blobs(tuple(entries), max_total_bytes=_MAX_TOTAL_BYTES).blobs
        excluded = reader.binary_attributes(projection.plan.head_sha, tuple(blobs))
    except (OSError, RepositoryEvidenceError, subprocess.TimeoutExpired):
        return frozenset()
    matched: set[str] = set()
    plan_text = _normalized_content(plan.text)
    for name, raw in blobs.items():
        if name in excluded or b"\0" in raw:
            continue
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
        if _normalized_content(text) == plan_text:
            continue
        matched.update(targets & technical_tokens(text))
    return frozenset(matched)


def _path_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def _normalized_content(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())
