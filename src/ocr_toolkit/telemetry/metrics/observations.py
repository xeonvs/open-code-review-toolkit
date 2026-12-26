"""Validate private per-note observations before aggregating or rendering them."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, TypedDict

from ocr_toolkit.reporting.metadata import OCR_FINDING_CATEGORIES, OCR_FINDING_SEVERITIES
from ocr_toolkit.telemetry.collection.discussions import MAX_NOTES
from ocr_toolkit.telemetry.collection.facts import identity, instant
from ocr_toolkit.telemetry.collection.scope import BOT
from ocr_toolkit.telemetry.publications.analysis import ANALYSIS_OUTCOMES, ANALYSIS_REASONS
from ocr_toolkit.telemetry.publications.grammar import model_publication

from .common import closed, count, data, review_rows, revision_rows, rows

SOURCE_STATES = ("complete", "partial", "unavailable")


class Finding(TypedDict):
    """Project only bounded, individual finding facts."""

    note_id: int
    severity: str | None
    category: str | None
    resolved: bool | None
    author_reply: bool | None
    positive: int | None
    negative: int | None
    both: int | None
    proposals: int | None
    proposals_known: int | None
    applied: int | None
    created_at: datetime | None
    repeated: bool | None


class Analysis(TypedDict):
    """Project the independent published outcome and usage of one Analysis."""

    note_id: int
    outcome: str
    reason: str | None
    tokens: int | None
    published_at: datetime | None


@dataclass(frozen=True, slots=True)
class Observations[Note]:
    """Keep the latest source coverage beside retained historical observations."""

    items: list[Note]
    source: str


def _known_bool(value: object) -> bool | None:
    """Retain Boolean provider evidence without coercing numbers or strings."""

    return value if isinstance(value, bool) else None


def _allowed(value: object, choices: set[str] | frozenset[str] | tuple[str, ...]) -> str | None:
    """Allow only canonical metadata with an existing schema meaning."""

    return value if isinstance(value, str) and value in choices else None


def _finding(raw: dict[str, Any], note_id: int) -> Finding:
    """Treat contradictory or unobserved note evidence as unknown."""

    proposals, applied = count(raw.get("proposals")), count(raw.get("applied"))
    # Older snapshots wrote the applied count only if every state was known.
    known = count(raw.get("proposals_known", proposals if applied is not None else None))
    if (
        proposals is None
        or known is None
        or known > proposals
        or (applied is None and known > 0)
        or (applied is not None and applied > known)
    ):
        known = applied = None
    positive, negative, both = (count(raw.get(key)) for key in ("positive", "negative", "both"))
    if (
        positive is None
        or negative is None
        or (both is not None and both > min(positive, negative))
    ):
        both = None
    return {
        "note_id": note_id,
        "severity": _allowed(raw.get("severity"), OCR_FINDING_SEVERITIES),
        "category": _allowed(raw.get("category"), OCR_FINDING_CATEGORIES),
        "resolved": _known_bool(raw.get("resolved")),
        "author_reply": _known_bool(raw.get("author_reply")),
        "positive": positive,
        "negative": negative,
        "both": both,
        "proposals": proposals,
        "proposals_known": known,
        "applied": applied,
        "created_at": instant(raw.get("created_at")),
        "repeated": _known_bool(raw.get("repeated")),
    }


def _analysis(raw: dict[str, Any], note_id: int) -> Analysis:
    """Allowlist Analysis facts and date them by the current note version."""

    created = instant(raw.get("created_at"))
    updated = instant(raw.get("updated_at"))
    return {
        "note_id": note_id,
        "outcome": closed(raw.get("outcome"), ANALYSIS_OUTCOMES),
        "reason": _allowed(raw.get("reason"), ANALYSIS_REASONS),
        "tokens": count(raw.get("tokens")),
        "published_at": updated
        if updated is not None and (created is None or updated >= created)
        else created,
    }


def _read_notes[Note](
    record: dict[str, Any],
    field: str,
    normalize: Callable[[dict[str, Any], int], Note],
) -> Observations[Note]:
    """Deduplicate equal rows and exclude conflicting note identities."""

    raw = record.get(field)
    if not isinstance(raw, list) or len(raw) > MAX_NOTES:
        return Observations([], "unavailable")
    source = _allowed(data(record.get("completeness")).get(field), SOURCE_STATES) or "unavailable"
    notes: dict[int, Note] = {}
    conflicts: set[int] = set()
    malformed = False
    for row in raw:
        if not isinstance(row, dict) or (note_id := identity(row.get("note_id"))) is None:
            malformed = True
            continue
        note = normalize(row, note_id)
        if note_id in notes and note != notes[note_id]:
            conflicts.add(note_id)
        else:
            notes[note_id] = note
    if source == "complete" and (malformed or conflicts):
        source = "partial"
    return Observations([note for key, note in notes.items() if key not in conflicts], source)


def finding_observations(record: dict[str, Any]) -> Observations[Finding]:
    """Read verified findings and their independently recorded source coverage."""

    findings = _read_notes(record, "findings", _finding)
    for finding in findings.items:
        # A missing matching predecessor establishes absence only across a
        # complete observation in which the current note can be placed in order.
        if finding["repeated"] is False and (
            findings.source != "complete" or finding["created_at"] is None
        ):
            finding["repeated"] = None
    return findings


def analysis_observations(record: dict[str, Any]) -> Observations[Analysis]:
    """Read published Analysis observations and their latest source coverage."""

    return _read_notes(record, "analyses", _analysis)


def named_findings(findings: list[Finding], mr_url: str | None) -> list[dict[str, Any]]:
    """Attach note fragments only to an MR link already admitted by the report."""

    return [
        {
            **item,
            "created_at": item["created_at"].isoformat() if item["created_at"] else None,
            "url": f"{mr_url}#note_{item['note_id']}" if mr_url else None,
        }
        for item in findings
    ]


def named_author(record: dict[str, Any]) -> str | None:
    """Use the one collected MR author profile when its account name is safe."""

    people = data(data(record.get("process")).get("participants")).get("author")
    if not isinstance(people, list) or len(people) != 1:
        return None
    author = data(people[0])
    name = author.get("username")
    return (
        name
        if identity(author.get("id")) and isinstance(name, str) and BOT.fullmatch(name)
        else None
    )


def _fully_covered(coverage: object) -> bool:
    """Preserve older summaries without counters but reject incomplete declared coverage."""

    if not isinstance(coverage, dict):
        return False
    if not coverage:
        return True
    selected, completed, reused = (
        count(coverage.get(key)) for key in ("selected", "completed", "reused")
    )
    return (
        selected is not None
        and selected > 0
        and completed is not None
        and reused is not None
        and selected == completed + reused
        and count(coverage.get("failed")) == count(coverage.get("waived")) == 0
        and count(coverage.get("excluded", 0)) == 0
    )


def confirmed_no_findings(record: dict[str, Any], findings: Observations[Finding]) -> bool:
    """Admit a zero-finding sample only with one complete and unfiltered publication."""

    reviews = review_rows(record)
    if findings.source != "complete" or findings.items or len(reviews) != 1:
        return False
    review = reviews[0]
    posting = data(review.get("posting"))
    return (
        record.get("review_on_current_head") is True
        and _changed_since_review(record) is False
        and model_publication(review)
        and review.get("recognized") is True
        and review.get("outcome") == "complete"
        and review.get("findings_reported") is True
        and all(
            count(review.get(key)) == 0
            for key in ("findings", "retained_findings", "reviewer_suppressed_findings")
        )
        and all(count(posting.get(key)) == 0 for key in ("inline", "fallback", "omitted"))
        and review.get("publication_filter")
        in (None, {"state": "disabled"}, {"version": "v4", "state": "disabled"})
        and review.get("repository_coverage") is None
        and all(
            review.get(key) is None or review.get(key) is False
            for key in (
                "retained_findings_invalid",
                "previous_open",
                "coverage_invalid",
                "repository_coverage_invalid",
                "limited_comment_only",
                "review_mode_invalid",
            )
        )
        and _fully_covered(review.get("coverage", {}))
        and all(isinstance(review.get(key, {}), dict) for key in ("severity", "categories"))
        and all(
            count(value) == 0
            for key in ("severity", "categories")
            for value in data(review.get(key)).values()
        )
    )


def _changed_since_review(record: dict[str, Any]) -> bool | None:
    """Require a comparable first-parent interval after the last checked revision."""

    completeness = data(record.get("completeness"))
    source = completeness.get("revisions")
    if source == "partial" and completeness.get("versions") != "complete":
        return None
    if source not in ("complete", "partial") or not rows(record.get("checkpoints")):
        return None
    tails = [interval for interval in revision_rows(record) if interval.get("final_tail") is True]
    if len(tails) != 1 or tails[0].get("comparable") is not True:
        return None
    commits = count(tails[0].get("commits"))
    if commits:
        return True
    return False if source == "complete" and commits == 0 else None


def needs_recheck(record: dict[str, Any]) -> bool | None:
    """Only open merge requests can enter the developer follow-up queue."""

    return _changed_since_review(record) if record.get("state") == "opened" else None
