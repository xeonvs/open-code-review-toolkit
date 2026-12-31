"""Previous OCR note snapshot, suppression, cleanup, and rollback."""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ocr_toolkit.common.posting_timing import posting_stage
from ocr_toolkit.posting.comments import comment_line, line_number
from ocr_toolkit.posting.fallback import fallback_title_pattern
from ocr_toolkit.posting.formatting import rendered_finding_severity
from ocr_toolkit.posting.gitlab import (
    GitLabConfig,
    api_get_paginated,
    delete_discussion_note,
    delete_draft_note,
    delete_plain_note,
    draft_note_id,
)
from ocr_toolkit.posting.gitlab import (
    discussion_id as parse_discussion_id,
)
from ocr_toolkit.posting.markers import (
    REVIEW_REVISION,
    author_id_from_note,
    comment_fingerprint,
    comment_fingerprint_candidates,
    fallback_digest,
    fingerprint_from_marker,
    has_setup_pending_marker,
    has_summary_run_marker,
    has_terminal_mr_marker,
    is_diff_note,
    is_own_bot_note,
    legacy_comment_fingerprint,
    line_based_comment_fingerprint,
    note_review_revision,
    published_fallback_identities,
    published_repeat_digest,
    reviewer_command_from_body,
    write_id_from_body,
)
from ocr_toolkit.posting.repeats import Anchor, ProjectedAnchor
from ocr_toolkit.posting.settings import post_mode, strict_posting
from ocr_toolkit.posting.transaction import PostingTransaction
from ocr_toolkit.reporting.metadata import finding_metadata


@dataclass
class BotCommentRefs:
    """References to previous bot-created notes that can be deleted after success."""

    plain_note_ids: list[int] = field(default_factory=list)
    discussion_note_refs: list[tuple[str, int]] = field(default_factory=list)
    draft_note_ids: list[int] = field(default_factory=list)
    # Complete pre-run id baseline, including human-touched discussions.
    # Explicit current-run rollback treats these identities as a deletion guard.
    all_plain_note_ids: list[int] = field(default_factory=list)
    all_discussion_note_refs: list[tuple[str, int]] = field(default_factory=list)
    all_draft_note_ids: list[int] = field(default_factory=list)
    # (path, new_line) pairs the reviewer marked as resolved or asked to
    # suppress via a reply command. New OCR comments hitting these locations
    # are dropped before posting.
    suppressed_inline_keys: set[tuple[str, int]] = field(default_factory=set)
    # Fingerprints from past resolved, human-touched, or explicitly suppressed
    # comments. Matching findings are dropped regardless of ordinary line shifts.
    suppressed_fingerprints: set[str] = field(default_factory=set)
    # Carry-forward requires the same rendered severity as well as the stable finding identity.
    published_finding_counts: dict[tuple[str, str], int] = field(default_factory=dict)
    current_inline_roots: dict[str, set[Anchor]] = field(default_factory=dict)
    current_findings: int = 0
    # None means at least one open finding cannot be mapped to a current file.
    open_finding_paths: set[str] | None = field(default_factory=set)
    previous_inline_roots: dict[str, set[Anchor]] = field(default_factory=dict)
    summary_plain_note_ids: list[int] = field(default_factory=list)
    summary_draft_note_ids: list[int] = field(default_factory=list)
    setup_plain_note_ids: list[int] = field(default_factory=list)
    setup_draft_note_ids: list[int] = field(default_factory=list)
    terminal_plain_note_ids: list[int] = field(default_factory=list)
    # Discussions that the bot should resolve after successful posting.
    discussions_to_resolve: list[str] = field(default_factory=list)


def cleanup_drafts_created_by_this_run(
    config: GitLabConfig, transaction: PostingTransaction
) -> None:
    """Delete explicit current-run draft identities after a creation failure."""

    for note_id in transaction.draft_note_ids:
        delete_draft_note(config, note_id)


def filter_suppressed_comments(
    comments: Sequence[dict[str, Any]],
    previous_refs: BotCommentRefs | None,
) -> tuple[list[dict[str, Any]], int]:
    """Drop OCR comments that should not be published again."""

    if previous_refs is None:
        return list(comments), 0

    suppressed_keys = previous_refs.suppressed_inline_keys
    suppressed_fingerprints = previous_refs.suppressed_fingerprints
    if not suppressed_keys and not suppressed_fingerprints:
        return list(comments), 0

    kept: list[dict[str, Any]] = []
    dropped = 0
    consumed_base_fingerprints: set[str] = set()
    for comment in comments:
        path = str(comment.get("path") or "").strip()
        line = comment_line(comment)
        if path and line > 0 and (path, line) in suppressed_keys:
            dropped += 1
            continue
        if suppressed_fingerprints:
            fingerprints = comment_fingerprint_candidates(comment)
            matched = fingerprints.intersection(suppressed_fingerprints)
            base_fingerprint = comment_fingerprint(comment)
            if base_fingerprint in matched:
                if base_fingerprint in consumed_base_fingerprints:
                    matched.remove(base_fingerprint)
                else:
                    consumed_base_fingerprints.add(base_fingerprint)
            if matched:
                dropped += 1
                continue
        kept.append(comment)

    return kept, dropped


def filter_previously_published_comments(
    comments: Sequence[dict[str, Any]],
    previous_refs: BotCommentRefs | None,
    *,
    review_comments: Sequence[dict[str, Any]] | None = None,
    fallback_only: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    """Match exact fallback identities. Only partial reviews also use legacy fingerprints."""

    if previous_refs is None or not previous_refs.published_finding_counts:
        return list(comments), 0
    # Occurrence ordinals can move when the current review adds an anchor.
    # Count before reviewer suppression so it cannot make a repeat look unique.
    occurrences = Counter(
        comment_fingerprint(comment)
        for comment in (comments if review_comments is None else review_comments)
    )
    available = Counter(previous_refs.published_finding_counts)
    kept: list[dict[str, Any]] = []
    dropped = 0
    for comment in comments:
        base = comment_fingerprint(comment)
        severity, _ = finding_metadata(comment)
        exact = fallback_digest(comment)
        if exact and available[exact, severity] > 0:
            available[exact, severity] -= 1
            dropped += 1
            continue
        if fallback_only or occurrences[base] > 1:
            kept.append(comment)
            continue
        current = comment.get("_ocr_fingerprint") or base
        ordered_candidates = [current]
        if line_number(comment.get("start_line") or comment.get("line")) > 0:
            ordered_candidates.extend(
                (line_based_comment_fingerprint(comment), legacy_comment_fingerprint(comment))
            )
        matched = next(
            (
                (fingerprint, severity)
                for fingerprint in ordered_candidates
                if isinstance(fingerprint, str) and available[fingerprint, severity] > 0
            ),
            None,
        )
        if matched is not None:
            available[matched] -= 1
            dropped += 1
        else:
            kept.append(comment)
    return kept, dropped


def _record_published_finding(refs: BotCommentRefs, fingerprint: str, body: str) -> None:
    """Record carry-forward only when the owned note has recognizable visible metadata."""

    lines = body.split("\n", 4)
    start = 2 if write_id_from_body(body) is not None else 1
    if len(lines) > start + 1 and not lines[start + 1].rstrip("\r"):
        severity = rendered_finding_severity(lines[start].rstrip("\r"))
        if severity is not None:
            identity = (fingerprint, severity)
            refs.published_finding_counts[identity] = (
                refs.published_finding_counts.get(identity, 0) + 1
            )


def discussion_inline_key(discussion: dict[str, Any]) -> tuple[str, int] | None:
    """Return (path, new_line) for an inline discussion, if available.

    GitLab inline discussions store the diff position on the first note.
    For non-inline (general) discussions the position is missing — those
    are not tracked in the suppression set because they have no anchor line.
    """

    notes = discussion.get("notes")
    if not isinstance(notes, list) or not notes:
        return None

    first = notes[0]
    if not isinstance(first, dict):
        return None

    position = first.get("position")
    if not isinstance(position, dict):
        return None

    path = position.get("new_path") or position.get("old_path")
    line = line_number(position.get("new_line"))
    if not isinstance(path, str) or not path or line <= 0:
        return None
    return (path, line)


def reviewer_command_in_thread(config: GitLabConfig, notes: Sequence[Any]) -> str | None:
    """Return the last reviewer-issued lifecycle command, or None.

    Looks only at notes whose author is NOT the bot, so the bot's own
    follow-ups cannot change lifecycle state. The newest matching command wins.
    """

    bot_user_id = config.current_user_id
    found: str | None = None

    for note in notes:
        if not isinstance(note, dict):
            continue

        author_id = author_id_from_note(note)
        if bot_user_id is not None and author_id == bot_user_id:
            continue
        if note.get("system"):
            continue

        command = reviewer_command_from_body(note.get("body"), bot_username=config.current_username)
        if command is not None:
            found = command

    return found


def _unedited_root(note: dict[str, Any]) -> bool:
    created = note.get("created_at")
    if not isinstance(created, str) or len(created) > 40 or note.get("updated_at") != created:
        return False
    try:
        return datetime.fromisoformat(created).tzinfo is not None
    except ValueError:
        return False


def _fallback_note(body: str) -> bool:
    """Preserve even legacy or truncated fallback notes without granting repeat credit."""
    lines = body.split("\n", 4)
    title = 3 if write_id_from_body(body) else 1
    return len(lines) > title and bool(fallback_title_pattern().match(lines[title].rstrip("\r")))


def _published_anchor(note: dict[str, Any], original: str, current: str) -> Anchor | None:
    """Check both positions when GitLab provides a projection of the original root."""
    position = note.get("original_position")
    projected = position is None
    if projected:
        position = note.get("position")
    if not isinstance(position, dict) or position.get("position_type") != "text":
        return None
    path, line = position.get("new_path"), position.get("new_line")
    if not isinstance(path, str) or not path or type(line) is not int or line <= 0:
        return None
    if position.get("head_sha") == original:
        if not projected:
            live = note.get("position")
            if (
                not isinstance(live, dict)
                or live.get("position_type") != "text"
                or live.get("head_sha") != current
                or live.get("new_path") != path
                or type(live_line := live.get("new_line")) is not int
                or live_line <= 0
            ):
                return None
            if original == current and live_line != line:
                return None
            return ProjectedAnchor(original, path, live_line, line)
        return original, path, line
    if projected and position.get("head_sha") == current:
        return ProjectedAnchor(original, path, line)
    return None


def process_discussion_for_refs(
    config: GitLabConfig,
    refs: BotCommentRefs,
    discussion_id: str,
    notes: Sequence[Any],
    *,
    preserve_human_touched: bool = True,
    scope_review: bool = False,
) -> None:
    """Classify a discussion into cleanup, suppression, and resolve buckets.

    Behavior:
    - resolved discussions: preserve them and suppress matching findings;
    - unresolved discussions with `/ocr suppress`: preserve them open and
      suppress matching findings;
    - unresolved discussions with `/ocr resolve`: suppress matching findings
      and schedule resolution after a successful posting transaction;
    - unresolved threads with any human reply: preserve the full discussion
      and suppress duplicates, because reviewer-visible context now belongs
      to that conversation even without an explicit `/ocr` command;
    - keep published findings on a retry even if the new review misses them;
    - leave non-finding cleanup and unscoped legacy callers unchanged.
    """

    bot_notes: list[dict[str, Any]] = []
    fingerprints: list[str] = []
    is_resolved = False
    human_reply = False
    bot_user_id = config.current_user_id

    for note in notes:
        if not isinstance(note, dict):
            continue

        if note.get("resolved"):
            is_resolved = True

        if not note.get("system"):
            author_id = author_id_from_note(note)
            if bot_user_id is None or author_id != bot_user_id:
                human_reply = True

        if not is_own_bot_note(config, note, body_field="body"):
            continue

        bot_notes.append(note)
        body = str(note.get("body") or "")
        fingerprint = fingerprint_from_marker(body)
        if fingerprint:
            fingerprints.append(fingerprint)
            if not scope_review or (
                REVIEW_REVISION.get() is not None
                and note_review_revision(note["body"]) == REVIEW_REVISION.get()
            ):
                _record_published_finding(refs, fingerprint, body)

    if not bot_notes:
        return

    reviewer_command = reviewer_command_in_thread(config, notes)
    inline_key = None
    first_note = bot_notes[0]
    if isinstance(first_note, dict):
        # discussion_inline_key needs the discussion-level shape, so
        # synthesize one with the bot note as the leading element.
        inline_key = discussion_inline_key({"notes": [first_note]})

    current = REVIEW_REVISION.get() if scope_review else None
    body = first_note["body"]
    revision = note_review_revision(body)
    active = False
    finding = fingerprint_from_marker(body) if current and revision else None
    if current and revision and finding:
        # GitLab may keep a thread attached to the new head without exposing
        # its original position. Its open state is not proof of an exact repeat.
        position = first_note.get("position")
        active = revision == current or (
            isinstance(position, dict) and position.get("head_sha") == current[0]
        )
        if active and not is_resolved and reviewer_command not in {"suppress", "resolve"}:
            refs.current_findings += 1
            if refs.open_finding_paths is not None:
                path = position.get("new_path") if isinstance(position, dict) else None
                if isinstance(path, str) and path and position.get("head_sha") == current[0]:
                    refs.open_finding_paths.add(path)
                else:
                    refs.open_finding_paths = None

    if preserve_human_touched and (
        is_resolved or reviewer_command in {"suppress", "resolve"} or human_reply
    ):
        if inline_key is not None and (not scope_review or (current and revision == current)):
            refs.suppressed_inline_keys.add(inline_key)
        refs.suppressed_fingerprints.update(fingerprints)
        if reviewer_command == "resolve" and not is_resolved:
            refs.discussions_to_resolve.append(discussion_id)
        return

    if current and revision and finding:
        if (
            len(notes) == 1
            and type(first_note.get("id")) is int
            and first_note["id"] > 0
            and not first_note.get("last_edited_at")
            and not first_note.get("last_edited_by")
            and _unedited_root(first_note)
            and (digest := published_repeat_digest(body))
        ):
            roots = refs.current_inline_roots if active else refs.previous_inline_roots
            anchor = _published_anchor(first_note, revision[0], current[0])
            if anchor:
                roots.setdefault(digest, set()).add(anchor)
        return

    for note in bot_notes:
        note_id = note.get("id")
        if isinstance(note_id, int) and not isinstance(note_id, bool) and note_id > 0:
            refs.discussion_note_refs.append((discussion_id, note_id))


def collect_review_refs(config: GitLabConfig) -> BotCommentRefs | None:
    return collect_previous_bot_comment_refs(config, scope_review=True)


@posting_stage("snapshot")
def collect_previous_bot_comment_refs(
    config: GitLabConfig, *, preserve_human_touched: bool = True, scope_review: bool = False
) -> BotCommentRefs | None:
    """Collect previous OCR bot notes without deleting them.

    Old bot notes are deleted only after the new OCR review is successfully
    created and published. This prevents a failed rerun from erasing the last
    valid review.
    """

    refs = BotCommentRefs()
    discussion_bot_note_ids: set[int] = set()

    plain_notes = api_get_paginated(config, "/notes?sort=desc&order_by=created_at", max_pages=50)
    if plain_notes is None:
        return None

    revision = REVIEW_REVISION.get()

    def replaceable(note: dict[str, Any], field: str) -> bool:
        return not scope_review or (
            revision is not None and note_review_revision(str(note.get(field) or "")) == revision
        )

    discussions = api_get_paginated(config, "/discussions", max_pages=50)
    if discussions is None:
        return None

    for discussion in discussions:
        if not isinstance(discussion, dict):
            continue

        if discussion.get("individual_note") is True:
            continue
        parsed_discussion_id = parse_discussion_id(discussion.get("id"))
        notes = discussion.get("notes")
        if parsed_discussion_id is None or not isinstance(notes, list):
            continue

        for note in notes:
            if not isinstance(note, dict):
                continue
            note_id = note.get("id")
            if isinstance(note_id, int) and not isinstance(note_id, bool) and note_id > 0:
                refs.all_discussion_note_refs.append((parsed_discussion_id, note_id))
                # GET /notes may return the same diff note. Keep every discussion
                # note out of the plain-note baseline and cleanup path.
                discussion_bot_note_ids.add(note_id)

        start = len(refs.discussion_note_refs)
        process_discussion_for_refs(
            config,
            refs,
            parsed_discussion_id,
            notes,
            preserve_human_touched=preserve_human_touched,
            scope_review=scope_review,
        )

        if scope_review:
            keep = {
                note["id"]
                for note in notes
                if isinstance(note, dict)
                and type(note.get("id")) is int
                and note["id"] > 0
                and replaceable(note, "body")
            }
            refs.discussion_note_refs[start:] = [
                item for item in refs.discussion_note_refs[start:] if item[1] in keep
            ]

    for note in plain_notes:
        if not isinstance(note, dict):
            continue
        note_id = note.get("id")
        if isinstance(note_id, bool) or not isinstance(note_id, int) or note_id <= 0:
            continue
        if note_id in discussion_bot_note_ids or is_diff_note(note):
            continue

        refs.all_plain_note_ids.append(note_id)
        if is_own_bot_note(config, note, body_field="body"):
            body = str(note.get("body") or "")
            same_revision = replaceable(note, "body")
            if same_revision:
                fallback = published_fallback_identities(body)
                if (
                    scope_review
                    and revision
                    and (fallback or fingerprint_from_marker(body) or _fallback_note(body))
                ):
                    # The manifest omits unverifiable suggestions. Count all
                    # sections, but grant repeat credit only for verified IDs.
                    sections = body.replace("\r\n", "\n").count("\n\n---\n\n") + 1
                    refs.current_findings += max(len(fallback), sections)
                    # A fallback digest does not establish a GitLab file position.
                    refs.open_finding_paths = None
                else:
                    refs.plain_note_ids.append(note_id)
            if same_revision and has_summary_run_marker(body):
                refs.summary_plain_note_ids.append(note_id)
            if has_setup_pending_marker(str(note.get("body") or "")):
                refs.setup_plain_note_ids.append(note_id)
            if has_terminal_mr_marker(str(note.get("body") or "")):
                refs.terminal_plain_note_ids.append(note_id)
            if not same_revision:
                continue
            if (
                _unedited_root(note)
                and not note.get("last_edited_at")
                and not note.get("last_edited_by")
            ):
                for identity in fallback:
                    refs.published_finding_counts[identity] = (
                        refs.published_finding_counts.get(identity, 0) + 1
                    )
            if fingerprint := fingerprint_from_marker(body):
                _record_published_finding(refs, fingerprint, body)

    draft_notes: list[Any] = []
    if post_mode() == "draft":
        fetched_draft_notes = api_get_paginated(config, "/draft_notes", max_pages=50)
        if fetched_draft_notes is None:
            return None
        draft_notes = fetched_draft_notes

    for note in draft_notes:
        if not isinstance(note, dict):
            continue
        note_id = draft_note_id(note)
        if note_id is None:
            continue
        refs.all_draft_note_ids.append(note_id)
        if is_own_bot_note(config, note, body_field="note"):
            if replaceable(note, "note"):
                refs.draft_note_ids.append(note_id)
            if replaceable(note, "note") and has_summary_run_marker(str(note.get("note") or "")):
                refs.summary_draft_note_ids.append(note_id)
            if has_setup_pending_marker(str(note.get("note") or "")):
                refs.setup_draft_note_ids.append(note_id)
            # A pending draft is not visible as a published finding. In
            # particular, an interrupted publication must not suppress a
            # later retry merely because an unattempted draft remained.

    return refs


@posting_stage("snapshot")
def collect_terminal_status_note_ids(config: GitLabConfig) -> list[int] | None:
    """Collect only owned plain terminal-status notes for an idempotent status upsert."""

    notes = api_get_paginated(config, "/notes?sort=desc&order_by=created_at", max_pages=50)
    if notes is None:
        return None
    result: list[int] = []
    for note in notes:
        if not isinstance(note, dict) or not is_own_bot_note(config, note, body_field="body"):
            continue
        note_id = note.get("id")
        if (
            isinstance(note_id, int)
            and not isinstance(note_id, bool)
            and note_id > 0
            and has_terminal_mr_marker(str(note.get("body") or ""))
        ):
            result.append(note_id)
    return result


def delete_collected_bot_comments(config: GitLabConfig, refs: BotCommentRefs) -> None:
    """Delete collected OCR bot notes."""

    deleted = 0

    for note_id in refs.plain_note_ids:
        if delete_plain_note(config, note_id):
            deleted += 1

    for discussion_id, note_id in refs.discussion_note_refs:
        if delete_discussion_note(config, discussion_id, note_id):
            deleted += 1

    for note_id in refs.draft_note_ids:
        if delete_draft_note(config, note_id):
            deleted += 1

    if deleted:
        print(f"Deleted {deleted} OCR bot note(s).")


def delete_previous_bot_comments_if_collected(
    config: GitLabConfig,
    refs: BotCommentRefs | None,
) -> None:
    """Delete previous OCR bot notes only when the pre-posting snapshot is reliable."""

    if refs is None:
        print(
            "Skipping previous OCR bot note cleanup because previous comments were not collected safely.",
            file=sys.stderr,
        )
        return

    delete_collected_bot_comments(config, refs)


def delete_previous_summary_notes(config: GitLabConfig, refs: BotCommentRefs) -> None:
    """Replace stale summaries after partial publication while retaining findings."""

    deleted = 0
    for note_id in refs.summary_plain_note_ids:
        if delete_plain_note(config, note_id):
            deleted += 1
    for note_id in refs.summary_draft_note_ids:
        if delete_draft_note(config, note_id):
            deleted += 1
    if deleted:
        print(f"Deleted {deleted} previous OCR summary note(s).")


def delete_previous_setup_notes(config: GitLabConfig, refs: BotCommentRefs) -> None:
    """Replace only stale setup-pending notes while preserving prior reviews."""

    deleted = 0
    for note_id in refs.setup_plain_note_ids:
        if delete_plain_note(config, note_id):
            deleted += 1
    for note_id in refs.setup_draft_note_ids:
        if delete_draft_note(config, note_id):
            deleted += 1
    if deleted:
        print(f"Deleted {deleted} previous OCR setup-pending note(s).")


def delete_previous_terminal_notes(config: GitLabConfig, refs: BotCommentRefs) -> None:
    """Remove a stale no-model terminal note after a result was published successfully."""

    deleted = sum(delete_plain_note(config, note_id) for note_id in refs.terminal_plain_note_ids)
    if deleted:
        print(f"Deleted {deleted} previous terminal merge-request note(s).")


@posting_stage("other")
def rollback_current_run_comments(
    config: GitLabConfig,
    previous_bot_comment_refs: BotCommentRefs | None,
    transaction: PostingTransaction,
) -> None:
    """Delete only explicit identities recorded by this posting transaction."""

    baseline = previous_bot_comment_refs
    if baseline is None:
        # Pending draft IDs are explicit provider-returned current-run identities
        # and cannot denote a published pre-run note. Clean them without a
        # baseline, but retain the baseline guard for every visible identity.
        cleanup_drafts_created_by_this_run(config, transaction)
        print(
            "Skipping OCR published-note rollback because the complete pre-run "
            "snapshot is unavailable.",
            file=sys.stderr,
        )
        return

    baseline_drafts = set(baseline.all_draft_note_ids or baseline.draft_note_ids)
    baseline_plain = set(baseline.all_plain_note_ids or baseline.plain_note_ids)
    baseline_discussions = set(baseline.all_discussion_note_refs or baseline.discussion_note_refs)
    skipped = False
    for note_id in transaction.draft_note_ids:
        if note_id in baseline_drafts:
            skipped = True
        else:
            delete_draft_note(config, note_id)
    for note_id in transaction.plain_note_ids:
        if note_id in baseline_plain:
            skipped = True
        else:
            delete_plain_note(config, note_id)
    for discussion_id, note_id in transaction.discussion_note_refs:
        if (discussion_id, note_id) in baseline_discussions:
            skipped = True
        else:
            delete_discussion_note(config, discussion_id, note_id)
    if skipped:
        print(
            "Skipped rollback identity that was already present in the pre-run snapshot.",
            file=sys.stderr,
        )


def print_posting_failure_banner() -> None:
    """Print a visible banner so non-strict posting failures stay noticeable."""

    banner = (
        "==================================================================\n"
        "  OCR POSTING FAILED. Review comments may be missing from the MR.\n"
        "  Check the GitLab token, /user reachability, and rate limits.\n"
        "  Some unsafe states fail the posting script even when\n"
        "  OCR_STRICT_POSTING=false; otherwise set OCR_STRICT_POSTING=true\n"
        "  to fail CI on all posting errors.\n"
        "=================================================================="
    )
    print(banner, file=sys.stderr)


def posting_failure_exit(
    config: GitLabConfig,
    previous_bot_comment_refs: BotCommentRefs | None,
    transaction: PostingTransaction,
) -> int:
    """Rollback current-run GitLab comments and return the configured failure code."""

    rollback_current_run_comments(config, previous_bot_comment_refs, transaction)
    print_posting_failure_banner()
    return 1 if strict_posting() else 0


def publish_failure_exit(config: GitLabConfig, transaction: PostingTransaction) -> int:
    """Handle ambiguous draft publish failures without deleting published notes.

    A draft publish timeout/5xx can mean GitLab already made part of this run
    visible. Treat that mixed state as CI-visible even in non-strict mode so an
    operator reruns the job instead of silently accepting two overlapping OCR
    reviews on the MR.
    """

    cleanup_drafts_created_by_this_run(config, transaction)
    print(
        "Skipping OCR published-note rollback after draft publish failure; "
        "some draft notes may already be visible on the MR.",
        file=sys.stderr,
    )
    print_posting_failure_banner()
    return 1
