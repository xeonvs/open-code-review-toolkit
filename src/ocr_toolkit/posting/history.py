"""Bind a stable GitLab discussion snapshot to confirmed posting changes."""

from __future__ import annotations

import hmac
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic
from typing import Any, cast

from ocr_toolkit.context.policy import load_protected_policy
from ocr_toolkit.evidence.repository import GitRepositoryReader
from ocr_toolkit.evidence.review_context import normalize_merge_request_context
from ocr_toolkit.local_reuse_state import canonical_json, literal_path
from ocr_toolkit.posting.gitlab import GitLabConfig
from ocr_toolkit.posting.markers import (
    SUMMARY_RUN_MARKER_RE,
    fingerprint_from_marker,
    has_summary_run_marker,
    is_own_bot_note,
    note_review_revision,
    write_id_from_body,
)
from ocr_toolkit.providers.gitlab import (
    GitLabProviderError,
    _api_root,
    _numeric_identifier,
    parse_merge_request_lifecycle,
)
from ocr_toolkit.providers.gitlab_ci import (
    MAX_PAGE_BYTES,
    PageSequence,
    _read_page,
    acquire_gitlab_ci_outcomes,
)
from ocr_toolkit.providers.gitlab_context import timestamp
from ocr_toolkit.providers.gitlab_identity import valid_discussion_id
from ocr_toolkit.review_identity import full_sha
from ocr_toolkit.review_limits import MAX_FINDINGS

_PAGE_SIZE = 100
_MAX_SNAPSHOT_BYTES = MAX_PAGE_BYTES + 1024
_POSITION_FIELDS = frozenset(
    {"position_type", "old_path", "new_path", "new_line", "base_sha", "start_sha", "head_sha"}
)


@dataclass(frozen=True, slots=True)
class Readback:
    """Keep the verified raw snapshot in memory for exactly one post."""

    digest: str
    threads: tuple[dict[str, Any], ...] = field(repr=False)
    head: str
    base: str


@dataclass(slots=True)
class SummaryChange:
    """Keep the replacement body and confirmed summary deletions within one post."""

    body: str | None = field(default=None, repr=False)
    removed: list[int] = field(default_factory=list)
    analysis: tuple[int, str] | None = field(default=None, repr=False)


def _positive_id(value: object) -> bool:
    return type(value) is int and 0 < value < 2**63


def _encoded(value: object) -> bytes:
    try:
        raw = canonical_json(value)
    except (TypeError, ValueError, RecursionError):
        raise ValueError("GitLab history contains an invalid JSON value") from None
    if len(raw) > _MAX_SNAPSHOT_BYTES:
        raise ValueError("GitLab history snapshot exceeds its byte limit")
    return raw


def _position(value: object, base: str) -> dict[str, Any]:
    """Admit only the native single-line text position contract."""

    if (
        not isinstance(value, dict)
        or not _POSITION_FIELDS <= value.keys() <= _POSITION_FIELDS | {"old_line"}
        or value["position_type"] != "text"
        or not literal_path(value["old_path"])
        or not literal_path(value["new_path"])
        or not _positive_id(value["new_line"])
        or (value.get("old_line") is not None and not _positive_id(value["old_line"]))
        or value["base_sha"] != base
        or not full_sha(value["start_sha"])
        or not full_sha(value["head_sha"])
    ):
        raise ValueError("GitLab history contains an unsupported diff position")
    return {"old_line": None, **value}


def _normalized_note(note: object, *, head: str, base: str, allow_position: bool) -> dict[str, Any]:
    if (
        not isinstance(note, dict)
        or not _positive_id(note.get("id"))
        or not isinstance(author := note.get("author"), dict)
        or not _positive_id(author.get("id"))
        or not isinstance(body := note.get("body"), str)
        or note.get("type") not in (None, "DiscussionNote", "DiffNote")
        or any(
            type(note[key]) is not bool
            for key in ("system", "resolved", "resolvable")
            if key in note
        )
    ):
        raise ValueError("GitLab history contains an invalid note")
    try:
        created = timestamp(note.get("created_at"))
        updated = timestamp(note.get("updated_at"))
        if (
            created is None
            or updated is None
            or updated < created
            or len(body.encode()) > MAX_PAGE_BYTES
        ):
            raise ValueError
    except (ValueError, OverflowError, OSError):
        raise ValueError("GitLab history contains invalid note metadata") from None
    position = note.get("position")
    original = note.get("original_position")
    if position is None:
        if original is not None or (allow_position and note.get("type") == "DiffNote"):
            raise ValueError("GitLab history has no usable diff position")
        return note
    if not allow_position or note.get("type") != "DiffNote":
        raise ValueError("GitLab history position is outside an inline root")
    if type(note.get("resolved")) is not bool or type(note.get("resolvable")) is not bool:
        raise ValueError("GitLab history inline state is unavailable")
    current = _position(position, base)
    if current["head_sha"] != head:
        raise ValueError("GitLab history inline position is stale")
    if original is None:
        return {**note, "position": current}
    origin = _position(original, base)
    if origin != {**current, "head_sha": origin["head_sha"]}:
        raise ValueError("GitLab history inline position changed coordinates")
    normalized = {**note, "position": origin}
    del normalized["original_position"]
    return normalized


def _normalized_threads(
    threads: tuple[object, ...], *, head: str, base: str
) -> tuple[dict[str, Any], ...]:
    if not full_sha(head) or not full_sha(base):
        raise ValueError("GitLab discussion history has an unsupported range or size")
    seen_threads: set[str] = set()
    seen_notes: set[int] = set()
    normalized = []
    for thread in threads:
        if (
            not isinstance(thread, dict)
            or not valid_discussion_id(thread_id := thread.get("id"))
            or thread_id in seen_threads
            or type(individual := thread.get("individual_note")) is not bool
            or not isinstance(notes := thread.get("notes"), list)
            or not notes
            or (individual and len(notes) != 1)
        ):
            raise ValueError("GitLab history contains an ambiguous discussion")
        seen_threads.add(thread_id)
        normalized_notes = []
        for index, note in enumerate(notes):
            row = _normalized_note(
                note, head=head, base=base, allow_position=not individual and index == 0
            )
            if row["id"] in seen_notes or (individual and row.get("type") == "DiffNote"):
                raise ValueError("GitLab history contains an ambiguous note identity")
            seen_notes.add(row["id"])
            normalized_notes.append(row)
        normalized.append({**thread, "notes": normalized_notes})
    return tuple(normalized)


def snapshot(threads: tuple[object, ...], *, head: str, base: str) -> str:
    """Sign the ordered snapshot, normalizing only a proven position projection."""

    from ocr_toolkit.gitlab_history import _mac

    payload = {"base": base, "threads": _normalized_threads(threads, head=head, base=base)}
    _encoded(payload)
    try:
        return _mac("post-discussions", payload)
    except KeyError:
        raise ValueError("GitLab history authentication is unavailable") from None


def _listing(config: GitLabConfig, endpoint: str, deadline: float) -> tuple[object, ...]:
    separator = "&" if "?" in endpoint else "?"
    sequence = PageSequence()
    items: list[object] = []
    remaining = _MAX_SNAPSHOT_BYTES
    page = 1
    promised = False
    while True:
        try:
            rows, more = _read_page(
                f"{config.api_base}{endpoint}{separator}per_page={_PAGE_SIZE}&page={page}",
                config.api_token,
                deadline=deadline,
                user_agent=config.forge_api_user_agent,
                sequence=sequence,
            )
        except GitLabProviderError:
            raise ValueError("GitLab history readback is unavailable") from None
        if (
            not isinstance(rows, list)
            or len(rows) > _PAGE_SIZE
            or (not rows and (more or promised))
        ):
            raise ValueError("GitLab history readback is incomplete")
        if rows:
            # Joining two JSON arrays replaces the adjacent brackets with a comma.
            remaining -= len(_encoded(rows)) - int(bool(items))
            if remaining < 0:
                raise ValueError("GitLab history snapshot exceeds its byte limit")
            items.extend(rows)
        if not more and (len(rows) < _PAGE_SIZE or sequence.total is not None):
            return tuple(items)
        promised = more
        page += 1


def verify_gateway(proof: dict[str, Any]) -> None:
    """Recheck the review's gateway binding without contacting external tools."""
    from ocr_toolkit.federation.history import private_settings
    from ocr_toolkit.gitlab_history import _mac

    live = proof.get("live", {})
    if "federation" in live and live["federation"] != _mac(
        "mcp-settings-v1", private_settings(profile="gitlab_mr")
    ):
        raise ValueError("MCP settings changed after review")


def verify_inputs(config: GitLabConfig, proof: dict[str, Any], *, deadline: float) -> None:
    """Recheck mutable MR intent and exact CI observations for this job before posting."""
    from ocr_toolkit.gitlab_history import _mac

    job = proof["body"]["job"]
    live = proof["live"]
    verify_gateway(proof)
    policy = None
    if "metadata" not in live:
        reader = GitRepositoryReader(
            Path.cwd(), local_only=True, deadline=deadline, command_timeout=5
        )
        policy = load_protected_policy(reader.read_blob, policy_sha=live["policy"])
    checks: tuple[str, ...] = ()
    if policy is not None and policy.ci_outcomes is not None:
        ci = acquire_gitlab_ci_outcomes(
            os.environ,
            project_id=job["project"],
            source_sha=job["head"],
            policy=policy.ci_outcomes,
            now=int(time.time()),
            deadline=deadline,
        )
        if ci.state != "complete":
            raise ValueError("GitLab checks are no longer complete")
        checks = tuple(record.digest for record in ci.records)
    mr, more = _read_page(
        config.api_base, config.api_token, deadline=deadline, user_agent=config.forge_api_user_agent
    )
    if more or not isinstance(mr, dict) or not isinstance(mr.get("author"), dict):
        raise ValueError("GitLab intent is unavailable")
    lifecycle = parse_merge_request_lifecycle(
        mr,
        expected_project_id=job["project"],
        expected_merge_request_iid=job["mr"],
        expected_head=job["head"],
    )
    intent = normalize_merge_request_context(
        provider="gitlab",
        project_id=job["project"],
        merge_request_iid=job["mr"],
        source_sha=job["head"],
        title=mr.get("title"),
        description=mr.get("description"),
        labels=mr.get("labels"),
        source_branch=mr.get("source_branch"),
    )
    if live.get("analysis_label") == "requested":
        from ocr_toolkit.gitlab_history_context import review_intent

        primary = review_intent(intent)
        if primary == intent:
            raise ValueError("Analysis trigger changed before posting")
        intent = primary
    if policy is None:
        observed = _mac("post-metadata", [intent.evidence_value(), mr["author"]["id"]])
        expected = live["metadata"]
    else:
        observed = _mac(
            "post-inputs-v2", [intent.evidence_value(), mr["author"]["id"], policy.digest, checks]
        )
        expected = live["inputs"]
    if lifecycle.state != "opened" or observed != expected or monotonic() >= deadline:
        raise ValueError("GitLab review inputs changed or expired")


def readback(
    config: GitLabConfig, *, head: str, base: str, deadline: float | None = None
) -> Readback:
    """Read both complete listings twice and bind their identical visible notes."""

    root = _api_root(os.environ)
    project = _numeric_identifier(os.environ, "CI_PROJECT_ID")
    mr = _numeric_identifier(os.environ, "CI_MERGE_REQUEST_IID")
    if (
        config.api_base != f"{root}/projects/{project}/merge_requests/{mr}"
        or config.auth_header != "PRIVATE-TOKEN"
        or config.api_token != os.environ.get("GITLAB_API_TOKEN")
        or not _positive_id(config.current_user_id)
    ):
        raise ValueError("GitLab history readback identity differs from the review")
    if deadline is None:
        deadline = monotonic() + 15
    notes_endpoint = "/notes?sort=desc&order_by=created_at"
    threads = _listing(config, "/discussions", deadline)
    notes = _listing(config, notes_endpoint, deadline)
    if _encoded(threads) != _encoded(_listing(config, "/discussions", deadline)) or _encoded(
        notes
    ) != _encoded(_listing(config, notes_endpoint, deadline)):
        raise ValueError("GitLab history changed during readback")
    digest = snapshot(threads, head=head, base=base)
    validated = cast(tuple[dict[str, Any], ...], threads)
    discussion_notes = {note["id"]: note for thread in validated for note in thread["notes"]}
    visible = {}
    for note in notes:
        if (
            not isinstance(note, dict)
            or not _positive_id(note_id := note.get("id"))
            or note_id in visible
        ):
            raise ValueError("GitLab history notes listing is ambiguous")
        visible[note_id] = note
    if _encoded(visible) != _encoded(discussion_notes) or monotonic() >= deadline:
        raise ValueError("GitLab history note and discussion listings disagree")
    return Readback(digest, validated, head, base)


def _summary_marker(body: str) -> str | None:
    if not has_summary_run_marker(body):
        return None
    return next(
        (line for line in body.splitlines()[:3] if SUMMARY_RUN_MARKER_RE.fullmatch(line)), None
    )


def _expected_findings(
    comments: list[dict[str, Any]], *, head: str, base: str, version: int
) -> dict[str, dict[str, Any]]:
    by_body = {}
    write_ids: set[str] = set()
    if len(comments) > MAX_FINDINGS:
        raise ValueError("GitLab history posting witness exceeds its limit")
    for comment in comments:
        if (
            not isinstance(comment, dict)
            or not {"body", "position"}
            <= comment.keys()
            <= {"body", "position", "id", "discussion_id"}
            or not isinstance(body := comment["body"], str)
            or note_review_revision(body) != (head, version)
            or fingerprint_from_marker(body) is None
            or (write_id := write_id_from_body(body)) is None
            or write_id in write_ids
            or ("id" in comment and not _positive_id(comment["id"]))
            or ("discussion_id" in comment and not valid_discussion_id(comment["discussion_id"]))
            or _position(comment["position"], base)["head_sha"] != head
        ):
            raise ValueError("GitLab history inline write witness is invalid")
        write_ids.add(write_id)
        by_body[body] = comment
    return by_body


def _retained_threads(
    config: GitLabConfig, before: Readback, version: int, removed: tuple[int, ...]
) -> tuple[dict[str, Any], ...]:
    """Only confirmed cleanup of this bot's standalone same-version summaries is expected."""
    pending = set(removed)
    if len(pending) != len(removed) or not all(map(_positive_id, removed)):
        raise ValueError("Invalid GitLab summary cleanup witness")
    retained = []
    for thread in before.threads:
        note = thread["notes"][0]
        if note["id"] not in pending:
            retained.append(thread)
            continue
        if (
            not thread["individual_note"]
            or not is_own_bot_note(config, note, "body")
            or note.get("type") is not None
            or note.get("system")
            or note.get("resolved")
            or note.get("resolvable")
            or _summary_marker(note["body"]) is None
            or note_review_revision(note["body"]) != (before.head, version)
        ):
            raise ValueError("Unverified GitLab summary cleanup")
        pending.remove(note["id"])
    if pending:
        raise ValueError("Unknown GitLab summary cleanup witness")
    return tuple(retained)


def after_post(
    config: GitLabConfig,
    before: Readback,
    *,
    head: str,
    base: str,
    version: int,
    summary: str,
    comments: list[dict[str, Any]],
    removed_summaries: tuple[int, ...] = (),
    analysis: tuple[int, str] | None = None,
) -> str:
    """Sign only an exact current summary and the independently witnessed inline roots."""

    if (
        (before.head, before.base) != (head, base)
        or not hmac.compare_digest(before.digest, snapshot(before.threads, head=head, base=base))
        or not _positive_id(version)
        or not isinstance(summary, str)
        or note_review_revision(summary) != (head, version)
        or (summary_marker := _summary_marker(summary)) is None
    ):
        raise ValueError("GitLab history summary write witness is invalid")
    wanted = _expected_findings(comments, head=head, base=base, version=version)
    old_threads = {thread["id"] for thread in before.threads}
    old_bodies = [note["body"] for thread in before.threads for note in thread["notes"]]
    old_writes = {write_id_from_body(body) for body in old_bodies}
    if any(_summary_marker(body) == summary_marker for body in old_bodies) or any(
        write_id_from_body(body) in old_writes for body in wanted
    ):
        raise ValueError("GitLab history posting witness already exists")

    expected_threads = _retained_threads(config, before, version, removed_summaries)
    after = readback(config, head=head, base=base)
    retained = tuple(thread for thread in after.threads if thread["id"] in old_threads)
    if _encoded(expected_threads) != _encoded(retained) or any(
        note["id"] in removed_summaries for thread in after.threads for note in thread["notes"]
    ):
        raise ValueError("GitLab history changed an existing discussion")
    summary_seen = False
    for thread in after.threads:
        if thread["id"] in old_threads:
            continue
        notes = thread["notes"]
        if len(notes) != 1 or notes[0].get("system"):
            raise ValueError("GitLab history readback has an unexpected discussion")
        note = notes[0]
        body = note["body"]
        if (
            analysis == (note["id"], body)
            and note["author"]["id"] == config.current_user_id
            and note.get("position") is None
            and note.get("type") in (None, "DiscussionNote")
        ):
            analysis = None
            continue
        if not is_own_bot_note(config, note, "body"):
            raise ValueError("GitLab history readback has an unexpected discussion")
        if (
            body == summary
            and not summary_seen
            and thread["individual_note"]
            and note.get("type") is None
            and not note.get("resolved")
            and not note.get("resolvable")
        ):
            summary_seen = True
            continue
        expected = wanted.pop(body, None)
        if (
            expected is None
            or thread["individual_note"]
            or note.get("type") != "DiffNote"
            or note.get("resolved") is not False
            or note.get("resolvable") is not True
            or _position(note["position"], base) != _position(expected["position"], base)
            or ("id" in expected and note["id"] != expected["id"])
            or ("discussion_id" in expected and thread["id"] != expected["discussion_id"])
        ):
            raise ValueError("GitLab history readback differs from the authorized writes")
    if not summary_seen or wanted or analysis is not None:
        raise ValueError("GitLab history readback is missing an authorized write")
    return after.digest
