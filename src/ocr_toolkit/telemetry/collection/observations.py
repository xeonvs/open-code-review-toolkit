"""Reduce authenticated GitLab notes to private, content-free observations."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from ocr_toolkit.posting.analysis import REPORT
from ocr_toolkit.posting.markers import fingerprint_from_marker, note_starts_with_marker

from ..publications.analysis import analysis_namespace, parse_analysis
from ..publications.findings import fallback_publication, finding_details
from ..publications.status import is_ocr_summary
from .facts import actor, identity, timestamp
from .transport import CollectionError

MAX_SUGGESTIONS = 100


def bounded_note(body: str, maximum: int) -> bool:
    """Apply the same byte and encoding contract to all publication readers."""
    try:
        return len(body) <= maximum and len(body.encode()) <= maximum
    except UnicodeEncodeError:
        return False


@dataclass(frozen=True)
class NoteObservations:
    findings: list[dict[str, Any]]
    analyses: list[dict[str, Any]]
    findings_state: str
    analyses_state: str


def _note_was_edited_by_bot(note: dict[str, Any], bot_id: int) -> bool:
    editor = note.get("last_edited_by")
    return editor is None or actor(editor) == bot_id


def _author_reply(notes: list[dict[str, Any]], author: int | None) -> bool | None:
    if author is None:
        return None
    known = True
    for note in notes:
        if note.get("system") is True:
            continue
        account = actor(note.get("author"))
        if note.get("system") is False and account == author:
            return True
        known &= note.get("system") is False and account is not None
    return False if known else None


def _fenced_proposals(body: str) -> dict[str, int | None]:
    """Count complete top-level suggestion blocks without retaining their contents."""
    fence = ""
    candidate = False
    proposals = 0
    for line in body.split("\n"):
        line = line.rstrip(" \t\r")
        if fence:
            if len(line) >= len(fence) and not line.strip(fence[0]):
                proposals += candidate
                fence = ""
            continue
        if match := re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line):
            fence = match[1]
            candidate = fence.startswith("`") and bool(
                re.fullmatch(r"suggestion(?::-\d{1,3}\+\d{1,3})?", match[2].strip())
            )
    if 0 < proposals <= MAX_SUGGESTIONS:
        return {"proposals": proposals, "proposals_known": 0, "applied": None}
    return {"proposals": None, "applied": None}


def _suggestion_counts(value: object) -> dict[str, int | None]:
    if not isinstance(value, list) or len(value) > MAX_SUGGESTIONS:
        return {"proposals": None, "applied": None}
    suggestions: dict[int, bool | None] = {}
    for row in value:
        suggestion = identity(row.get("id")) if isinstance(row, dict) else None
        if suggestion is None:
            return {"proposals": None, "applied": None}
        applied = row.get("applied")
        observed = applied if type(applied) is bool else None
        if suggestion in suggestions and suggestions[suggestion] != observed:
            observed = None
        suggestions[suggestion] = observed
    known = [applied for applied in suggestions.values() if applied is not None]
    return {
        "proposals": len(suggestions),
        "applied": sum(known) if known or not suggestions else None,
        **({"proposals_known": len(known)} if len(known) < len(suggestions) else {}),
    }


def polarity(awards: list[dict[str, Any]], bot_id: int) -> tuple[int, int, int] | None:
    """Deduplicate individual thumbs without saving reaction or account identities."""

    seen: dict[int, tuple[int | None, str, bool]] = {}
    thumbs: dict[str, set[int]] = {"thumbsup": set(), "thumbsdown": set()}
    for award in awards:
        name, user = award.get("name"), award.get("user")
        if not isinstance(name, str) or not name:
            return None
        award_id, account = identity(award.get("id")), actor(user)
        bot = account == bot_id or (isinstance(user, dict) and user.get("bot") is True)
        evidence = (account, name, bot)
        if award_id is not None:
            if award_id in seen and seen[award_id] != evidence:
                return None
            seen[award_id] = evidence
        if name in thumbs and not bot:
            if account is None or award_id is None:
                return None
            thumbs[name].add(account)
    positive, negative = thumbs["thumbsup"], thumbs["thumbsdown"]
    return len(positive), len(negative), len(positive & negative)


def read_note_observations(
    threads: list[list[dict[str, Any]]], mr: dict[str, Any], bot_id: int, *, max_note_bytes: int
) -> NoteObservations:
    """Verify root-note authority and mark unavailable portions of each population."""

    findings_state = analyses_state = "complete"
    candidates: list[tuple[str, dict[str, Any]]] = []
    analyses: list[dict[str, Any]] = []
    author = actor(mr.get("author"))
    for notes in threads:
        note = notes[0]
        if note.get("system") is not False or actor(note.get("author")) != bot_id:
            continue
        body = note.get("body")
        if not isinstance(body, str):
            findings_state = analyses_state = "partial"
            continue
        bounded = bounded_note(body, max_note_bytes)
        controlled = bounded and _note_was_edited_by_bot(note, bot_id)
        created = timestamp(note.get("created_at"))
        if analysis_namespace(body):
            if body.startswith(REPORT):
                analysis = (
                    parse_analysis(
                        body,
                        project_id=mr["project_id"],
                        iid=mr["iid"],
                        mr_id=identity(mr.get("id")),
                    )
                    if controlled
                    and note.get("position") is None
                    and note.get("resolvable") is not True
                    else None
                )
                if analysis is None:
                    analyses_state = "partial"
                else:
                    updated = timestamp(note.get("updated_at"))
                    if updated and created and updated < created:
                        updated = None
                    analyses.append(
                        {
                            **analysis,
                            "created_at": created,
                            "updated_at": updated,
                            "note_id": note["id"],
                        }
                    )
            continue
        if not note_starts_with_marker(body):
            continue
        if not controlled:
            findings_state = "partial"
            continue
        if is_ocr_summary(body):
            continue
        fingerprint = fingerprint_from_marker(body)
        key, severity, category = finding_details(note, fingerprint)
        if key is None:
            if fingerprint or fallback_publication(body):
                findings_state = "partial"
            continue
        resolved = note.get("resolved")
        candidates.append(
            (
                key,
                {
                    "note_id": note["id"],
                    "severity": severity,
                    "category": category,
                    "resolved": resolved
                    if note.get("resolvable") is True and type(resolved) is bool
                    else None,
                    "author_reply": _author_reply(notes[1:], author),
                    "positive": None,
                    "negative": None,
                    **(
                        _suggestion_counts(note["suggestions"])
                        if "suggestions" in note
                        else _fenced_proposals(body)
                    ),
                    "created_at": created,
                    "repeated": None,
                },
            )
        )
    seen: set[str] = set()
    peer_counts = Counter(key for key, finding in candidates)
    undated = Counter(key for key, finding in candidates if finding["created_at"] is None)
    findings = []
    for key, finding in sorted(candidates, key=lambda item: _ordered(item[1])):
        dated = finding["created_at"] is not None
        if dated and key in seen:
            finding["repeated"] = True
        elif findings_state == "complete" and (
            peer_counts[key] == 1 or (dated and not undated[key])
        ):
            finding["repeated"] = False
        if dated:
            seen.add(key)
        findings.append(finding)
    return NoteObservations(
        findings, sorted(analyses, key=_ordered), findings_state, analyses_state
    )


def _ordered(row: dict[str, Any]) -> tuple[str, int]:
    return timestamp(row["created_at"]) or "", row["note_id"]


def merge_note_history(
    previous: list[dict[str, Any]], current: list[dict[str, Any]], *, maximum: int
) -> list[dict[str, Any]]:
    """Refresh mutable feedback in place and preserve earlier visible notes by ID."""

    history = {row["note_id"]: row for row in previous}
    disappeared = not history.keys() <= {row["note_id"] for row in current}
    for row in current:
        note_id = row["note_id"]
        prior = history.get(note_id)
        if prior:
            before, after = timestamp(prior["created_at"]), timestamp(row["created_at"])
            if before and after and before != after:
                raise CollectionError("GitLab changed the creation identity of a saved note.")
            if "updated_at" in row and (timestamp(prior.get("updated_at")) or before or "") > (
                timestamp(row["updated_at"]) or after or ""
            ):
                continue
            row = {**row, "created_at": after or before}
            # A bot edit can replace the finding key in place. Only the
            # current comparison can establish that the edited note repeats.
        if disappeared and row.get("repeated") is False:
            # We no longer have all visible repeat keys for the retained notes.
            row = {**row, "repeated": None}
        history[note_id] = row
        if len(history) > maximum:
            raise CollectionError(
                "A GitLab merge request exceeded the note observation history limit."
            )
    return sorted(history.values(), key=_ordered)
