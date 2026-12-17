"""Resolve GitLab draft coordinates from the immutable MR version patch."""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import cached_property
from typing import Any

from ocr_toolkit.posting import gitlab

_HEADER = re.compile(r"@@ -(\d{1,10})(?:,(\d{1,10}))? \+(\d{1,10})(?:,(\d{1,10}))? @@.*")


def patch_coordinate(
    patch: str, line: int, *, new_file: bool, file_lines: int | None
) -> tuple[bool, int | None]:
    """Map new lines including gaps between hunks. Reject incomplete hunk bodies."""

    old = new = 1
    old_end = new_end = 1
    found: tuple[bool, int | None] = (False, None)
    started = False
    for row in patch.removesuffix("\n").split("\n"):
        header = _HEADER.fullmatch(row)
        if header:
            if old != old_end or new != new_end:
                return False, None
            old_start, old_length, new_start, new_length = header.groups()
            old_size, new_size = int(old_length or 1), int(new_length or 1)
            next_old = int(old_start) + (old_size == 0)
            next_new = int(new_start) + (new_size == 0)
            if next_new < new or next_old - old != next_new - new:
                return False, None
            if new <= line < next_new and not new_file:
                found = True, old + line - new
            old, new = next_old, next_new
            old_end, new_end = old + old_size, new + new_size
            started = True
        elif started and row.startswith((" ", "+", "-")):
            if new == line and row[0] != "-":
                found = True, old if row[0] == " " else None
            old += row[0] != "+"
            new += row[0] != "-"
            if old > old_end or new > new_end:
                return False, None
        elif row != r"\ No newline at end of file":
            return False, None
    if not started or old != old_end or new != new_end or line < 1:
        return False, None
    if file_lines is not None and line > file_lines:
        return False, None
    if new <= line and not new_file and file_lines is not None:
        return True, old + line - new
    return found


class DraftPositions:
    """Load one version per publication and use its original paths for renamed files."""

    def __init__(
        self,
        config: gitlab.GitLabConfig,
        refs: dict[str, str],
        version_id: int | None,
        line_counts: dict[str, int],
        changed_paths: Callable[[], list[str]],
    ):
        self.config = config
        self.refs = refs
        self.version_id = version_id
        self.line_counts = line_counts
        self._changed_paths = changed_paths

    def _matches(self, version: Any) -> bool:
        return isinstance(version, dict) and all(
            version.get(f"{side}_commit_sha") == self.refs[f"{side}_sha"]
            for side in ("base", "head", "start")
        )

    @cached_property
    def files(self) -> dict[str, Any]:
        version_id = self.version_id
        if version_id is None:
            versions = gitlab.api_get_paginated(self.config, "/versions", max_pages=20)
            matches = [v for v in versions or [] if self._matches(v)]
            if len(matches) != 1:
                return {}
            version_id = matches[0].get("id")
        if type(version_id) is not int or version_id <= 0:
            return {}
        version = gitlab.api_request(self.config, f"/versions/{version_id}", method="GET")
        if (
            not self._matches(version)
            or type(version.get("id")) is not int
            or version["id"] != version_id
            or not isinstance(version.get("diffs"), list)
        ):
            return {}
        files: dict[str, Any] = {}
        for entry in version["diffs"]:
            if isinstance(entry, dict) and isinstance(path := entry.get("new_path"), str) and path:
                files[path] = None if path in files else entry
        return files

    @cached_property
    def _changed(self) -> set[str]:
        return set(self._changed_paths())

    def rejection_reason(self, path: str) -> str:
        """Explain a rejected position using the same cached version as resolve()."""

        if self.files and path not in self.files and path in self._changed:
            return "outside_gitlab_diff"
        entry = self.files.get(path)
        if entry:
            for flag in ("deleted_file", "too_large", "collapsed"):
                if entry.get(flag) is True:
                    return flag
        return "invalid_position"

    def resolve(self, path: str, line: int) -> dict[str, Any] | None:
        entry = self.files.get(path)
        if not entry or any(entry.get(key) for key in ("deleted_file", "collapsed", "too_large")):
            return None
        patch, old_path = entry.get("diff"), entry.get("old_path")
        if not isinstance(patch, str) or not isinstance(old_path, str) or not old_path:
            return None
        resolved, old_line = patch_coordinate(
            patch,
            line,
            new_file=entry.get("new_file") is True,
            file_lines=self.line_counts.get(path),
        )
        if not resolved:
            return None
        position = gitlab.build_text_position(path, line, self.refs, old_path)
        if old_line is not None:
            position["old_line"] = old_line
        return position
