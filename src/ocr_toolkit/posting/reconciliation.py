"""Author-bound one-shot reconciliation for ambiguous GitLab inline creates."""

from __future__ import annotations

import sys
import time
from typing import Any

from ocr_toolkit.common.posting_timing import posting_stage
from ocr_toolkit.posting import gitlab
from ocr_toolkit.posting.markers import author_id_from_note, write_id_from_body
from ocr_toolkit.posting.settings import DEFAULT_HTTP_TIMEOUT_SECONDS

MAX_RECONCILIATION_PAGES = 50


def _verify_content(result: gitlab.GitLabWriteResult, body: str, position: Any) -> None:
    expected = result.expected_position
    if (
        body != result.expected_body
        or not expected
        or not isinstance(position, dict)
        or any(
            type(position.get(key)) is not type(expected.get(key))
            or position.get(key) != expected.get(key)
            for key in (*expected, "old_line", "line_range")
        )
    ):
        raise ValueError("write marker differs from the intended inline content or position")


def _draft_match(
    note: Any, result: gitlab.GitLabWriteResult, expected_author_id: int
) -> int | None:
    if not isinstance(note, dict):
        return None
    body = note.get("note")
    if not isinstance(body, str):
        return None
    parsed = write_id_from_body(body)
    if parsed != result.write_id:
        return None
    if author_id_from_note(note) != expected_author_id:
        raise ValueError("draft write marker matched a foreign or malformed author")
    _verify_content(result, body, note.get("position"))
    note_id = gitlab.draft_note_id(note)
    if note_id is None:
        raise ValueError("draft write marker matched an unusable draft identity")
    return note_id


def _discussion_match(
    discussion: Any, result: gitlab.GitLabWriteResult, expected_author_id: int
) -> tuple[str, int] | None:
    if not isinstance(discussion, dict):
        return None
    notes = discussion.get("notes")
    if not isinstance(notes, list):
        return None
    matched: list[tuple[str, int]] = []
    for index, note in enumerate(notes):
        if not isinstance(note, dict):
            continue
        body = note.get("body")
        if not isinstance(body, str):
            continue
        parsed = write_id_from_body(body)
        if parsed != result.write_id:
            continue
        if author_id_from_note(note) != expected_author_id:
            raise ValueError("discussion write marker matched a foreign or malformed author")
        _verify_content(result, body, note.get("position"))
        if (
            index != 0
            or discussion.get("individual_note") is not False
            or note.get("type") != "DiffNote"
            or note.get("system") is not False
        ):
            raise ValueError("discussion write marker differs from the intended inline root")
        parsed_discussion = gitlab.created_discussion_note(
            {"id": discussion.get("id"), "notes": [note]}
        )
        if parsed_discussion is None:
            raise ValueError("discussion write marker matched an unusable identity")
        matched.append((parsed_discussion.discussion_id, parsed_discussion.note_id))
    if len(matched) > 1:
        raise ValueError("discussion contains multiple matching write markers")
    return matched[0] if matched else None


@posting_stage("readback")
def reconcile_ambiguous_inline_create(
    config: gitlab.GitLabConfig, result: gitlab.GitLabWriteResult
) -> gitlab.GitLabWriteResult:
    """Recover exactly one complete author-bound match without another create."""

    if not result.ambiguous_create or result.write_id is None:
        return result
    expected_author_id = config.current_user_id
    if expected_author_id is None:
        return result

    create_kind = result.create_kind
    if create_kind not in {"draft", "discussion"}:
        return result
    endpoint = "/draft_notes" if create_kind == "draft" else "/discussions"
    deadline = time.monotonic() + DEFAULT_HTTP_TIMEOUT_SECONDS
    items = gitlab.api_get_paginated(
        config, endpoint, max_pages=MAX_RECONCILIATION_PAGES, read_deadline=deadline
    )
    if items is None or time.monotonic() >= deadline:
        return result

    try:
        if create_kind == "draft":
            matches = [
                match
                for item in items
                if (match := _draft_match(item, result, expected_author_id)) is not None
            ]
            if len(matches) == 1:
                return gitlab.GitLabWriteResult(
                    "posted",
                    write_id=result.write_id,
                    create_kind="draft",
                    draft_note_id=matches[0],
                )
        else:
            discussion_matches = [
                match
                for item in items
                if (match := _discussion_match(item, result, expected_author_id)) is not None
            ]
            if len(discussion_matches) == 1:
                discussion_id, note_id = discussion_matches[0]
                return gitlab.GitLabWriteResult(
                    "posted",
                    write_id=result.write_id,
                    create_kind="discussion",
                    discussion_id=discussion_id,
                    discussion_note_id=note_id,
                )
    except ValueError as exc:
        print(f"GitLab inline create reconciliation failed: {exc}.", file=sys.stderr)
        return result

    print(
        "GitLab inline create reconciliation did not find exactly one valid match; "
        "no retry or fallback was attempted.",
        file=sys.stderr,
    )
    return result


@posting_stage("readback")
def published_writes(
    config: gitlab.GitLabConfig,
    expected: set[str],
    *,
    inline: bool,
    bodies: dict[str, str],
    positions: dict[str, dict[str, Any]] | None = None,
) -> set[str] | None:
    """Return markers observed once in a complete snapshot of published MR notes."""

    items = gitlab.api_get_paginated(
        config, "/discussions" if inline else "/notes", max_pages=MAX_RECONCILIATION_PAGES
    )
    if items is None or config.current_user_id is None:
        return None
    seen: set[str] = set()
    for item in items:
        if inline:
            if (
                not isinstance(item, dict)
                or not isinstance(notes := item.get("notes"), list)
                or not notes
            ):
                return None
            for reply in notes[1:]:
                if not isinstance(reply, dict) or not isinstance(text := reply.get("body"), str):
                    return None
                if write_id_from_body(text) in expected:
                    return None
            note = notes[0]
        else:
            note = item
        if not isinstance(note, dict) or not isinstance(body := note.get("body"), str):
            return None
        marker = write_id_from_body(body)
        if marker is None or marker not in expected:
            continue
        if (
            marker in seen
            or body != bodies.get(marker)
            or author_id_from_note(note) != config.current_user_id
            or gitlab.plain_note_id(note) is None
            or (note.get("type") == "DiffNote") != inline
        ):
            return None
        if positions is not None:
            position = note.get("original_position") or note.get("position")
            wanted = positions.get(marker)
            if (
                not isinstance(position, dict)
                or wanted is None
                or any(position.get(key) != wanted.get(key) for key in (*wanted, "old_line"))
            ):
                return None
        seen.add(marker)
    # Offset pages are not a snapshot. Concurrent deletions can skip a live
    # marker between pages. Positive sightings remain usable, absence does not.
    if len(items) >= 100 and seen != expected:
        return None
    return seen
