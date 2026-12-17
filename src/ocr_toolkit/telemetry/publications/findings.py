"""Identify individual Toolkit roots without keeping their text or marker metadata."""

from __future__ import annotations

import re
from typing import Any

from ocr_toolkit.posting.fallback import fallback_start_pattern, fallback_title_pattern
from ocr_toolkit.posting.formatting import format_finding_tags
from ocr_toolkit.posting.markers import (
    WRITE_MARKER_RE,
    published_fallback_identities,
)
from ocr_toolkit.posting.settings import TRUNCATION_NOTICE
from ocr_toolkit.reporting.metadata import OCR_FINDING_CATEGORIES

_FALLBACK_MANIFEST = re.compile(
    r"<!-- open-code-review-fallback sha256=[0-9a-f]{64} findings=[0-9a-f]{64}:[a-z]* -->"
)
_PLAIN_TAGS = re.compile(
    r"(?:\*\*Severity:\*\* `([a-z]+)`(?: · )?)?(?:\*\*Category:\*\* `([a-z]+)`)?"
)
_SHIELDS_TAGS = re.compile(r"!\[(?:([a-z]+) · )?([a-z]+)\]\(")


def _tags(line: str) -> tuple[str | None, str | None]:
    # Use the exact producer rendering to accept only closed normalized values.
    if text := _PLAIN_TAGS.fullmatch(line):
        severity, category = text.groups()
        mode = "plain"
    elif badge := _SHIELDS_TAGS.match(line):
        category, severity = badge.groups()
        if category is None and severity in OCR_FINDING_CATEGORIES:
            category, severity = severity, None
        mode = "shields"
    else:
        return None, None
    if line == format_finding_tags({"severity": severity, "category": category}, badge_mode=mode):
        return severity, category
    return None, None


def finding_details(
    note: dict[str, Any], fingerprint: str | None
) -> tuple[str | None, str | None, str | None]:
    """Read inline or unambiguously singleton fallback metadata and a transient repeat key."""

    body = note["body"].replace("\r\n", "\n")
    _, _, rendered = body.partition("\n")
    position = note.get("position")
    inline = isinstance(position, dict) and position.get("position_type") == "text"
    if fingerprint and (inline or note.get("resolvable") is True):
        first, _, rest = rendered.partition("\n")
        if WRITE_MARKER_RE.fullmatch(first):
            rendered = rest
        severity, category = _tags(rendered.partition("\n")[0])
        return fingerprint, severity, category
    _, _, manifest_and_report = rendered.partition("\n")
    manifest, _, report = manifest_and_report.partition("\n")
    # A chunk may omit identities for some items. Every additional rendered
    # item has this separator, so ambiguous prose also stays grouped.
    if (
        _FALLBACK_MANIFEST.fullmatch(manifest)
        and "\n\n---\n\n### " not in report
        and "\n\n---\n\n" + TRUNCATION_NOTICE not in report
        and (start := fallback_start_pattern().match(report))
    ):
        identities = published_fallback_identities(body)
        if len(identities) == 1:
            digest, severity = identities[0]
            tagged_severity, category = _tags(report[start.end() :].partition("\n")[0])
            return (
                f"fallback:{digest}",
                severity or None,
                (category if tagged_severity == (severity or None) else None),
            )
    return None, None, None


def fallback_publication(body: str) -> bool:
    """Recognize grouped or historical fallback headings as a coverage limitation."""

    return any(
        fallback_title_pattern().fullmatch(line.rstrip("\r")) for line in body.split("\n", 4)[:4]
    )
