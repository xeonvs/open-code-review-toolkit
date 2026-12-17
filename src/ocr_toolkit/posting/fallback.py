"""GitLab fallback note wording and its historical readback contract."""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import cache

from ocr_toolkit.common.catalogs import LANGUAGES, catalog

DIFF_REASONS = ("outside_gitlab_diff", "collapsed", "too_large", "deleted_file")
FALLBACK_REASONS = (
    "missing_diff_refs",
    "missing_path",
    "missing_line",
    "unknown",
    "invalid_position",
    "missing_published_note",
    *DIFF_REASONS,
)


def fallback_intro(labels: Mapping[str, str], counts: Mapping[str, int]) -> str:
    """Explain review-wide counts once per chunk, independently of its findings."""

    details = [
        labels[f"fallback_{reason}"].format(count=counts[reason])
        for reason in DIFF_REASONS
        if counts.get(reason)
    ]
    if not details:
        return labels["fallback_intro"]
    return "\n".join([labels["fallback_scope"], *details])


@cache
def fallback_title_pattern() -> re.Pattern[str]:
    """Recognize translated titles even when reading an older English note."""

    return re.compile(
        "(?:"
        + "|".join(
            re.escape(catalog("reporting", code)["fallback_title"])
            .replace(re.escape("{index}"), r"[1-9][0-9]{0,3}")
            .replace(re.escape("{total}"), r"[1-9][0-9]{0,3}")
            for code in LANGUAGES
        )
        + r")(?=\n|$)"
    )


@cache
def fallback_start_pattern() -> re.Pattern[str]:
    """Only accept a known introduction before reading singleton finding tags."""

    intros = []
    for code in LANGUAGES:
        labels = catalog("reporting", code)
        intros.append(re.escape(labels["fallback_intro"]))
        reasons = [
            re.escape(labels[f"fallback_{reason}"]).replace(
                re.escape("{count}"), r"[1-9][0-9]{0,3}"
            )
            for reason in DIFF_REASONS
        ]
        intros.append(
            re.escape(labels["fallback_scope"]) + r"(?:\n(?:" + "|".join(reasons) + r")){1,4}"
        )
    return re.compile(
        fallback_title_pattern().pattern + r"\n\n(?:" + "|".join(intros) + r")\n\n### [^\n]+\n\n"
    )
