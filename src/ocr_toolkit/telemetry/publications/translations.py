"""Recognize translated report fields independently of the observer's locale."""

from __future__ import annotations

import re
from functools import cache

from ocr_toolkit.common.catalogs import DEFAULT_LANGUAGE, LANGUAGES, catalog
from ocr_toolkit.result_contract import EXCLUSION_REASONS


@cache
def alternatives(key: str) -> str:
    values = {catalog("reporting", code)[key] for code in LANGUAGES}
    return "(?:" + "|".join(sorted(map(re.escape, values))) + ")"


@cache
def _titles() -> dict[str, tuple[str, str]]:
    default = catalog("reporting", DEFAULT_LANGUAGE)
    return {
        label: (code, default[key])
        for code in LANGUAGES
        for key, label in catalog("reporting", code).items()
        if key.startswith("outcome_title_")
    }


@cache
def title_pattern() -> str:
    return "|".join(map(re.escape, _titles()))


@cache
def _template(label: str) -> re.Pattern[str]:
    return re.compile(re.escape(label).replace(re.escape("{count}"), r"([0-9]{1,12})"))


def binary_exclusion_count(status_text: str) -> int | None:
    """Read the binary count from the final canonical producer phrase."""
    labels = catalog("reporting", DEFAULT_LANGUAGE)
    status = status_text.removesuffix("\n").removesuffix("**")
    ending = status.removesuffix(f"; {labels['outcome_text_previous_open']}").rsplit("; ", 1)
    if len(ending) == 2:
        for key in ("outcome_text_binary_excluded_one", "outcome_text_binary_excluded_many"):
            if match := _template(labels[key]).fullmatch(ending[-1]):
                return int(match[1])
    return None


def warning_overflow(line: str) -> int | None:
    for code in LANGUAGES:
        pattern = _template("- " + catalog("reporting", code)["section_more"])
        if match := pattern.fullmatch(line):
            return int(match[1])
    return None


def warning_multiplicity(line: str) -> int:
    """Read an explicit producer count or count one historical warning bullet."""
    for code in LANGUAGES:
        prefix, _, _ = catalog("reporting", code)["section_warning_group"].partition("{warning}")
        if match := _template("- " + prefix).match(line):
            return int(match[1])
    return 1


@cache
def _phrases(code: str) -> tuple[tuple[re.Pattern[str], str], ...]:
    default = catalog("reporting", DEFAULT_LANGUAGE)
    return tuple(
        (_template(label), default[key])
        for key, label in catalog("reporting", code).items()
        if key.startswith("outcome_text_")
    )


def canonical_outcome_line(header: str) -> str:
    """Map only complete, bounded producer phrases in the leading status line."""
    before, _, line = header.partition("**")
    title, separator, body = line.removesuffix("\n").removesuffix("**").partition(" — ")
    if not separator or title not in _titles():
        return header
    code, original = _titles()[title]
    if code == DEFAULT_LANGUAGE:
        return header
    parts = body.split("; ", 7)
    for index, phrase in enumerate(parts):
        for pattern, template in _phrases(code):
            if match := pattern.fullmatch(phrase):
                parts[index] = template.format(count=match[1] if match.lastindex else None)
                break
        else:
            # Unknown or edited counts must not fall through to historical
            # English heuristics or be silently replaced by technical totals.
            return ""
    return before + "**" + original + " — " + "; ".join(parts) + "**"


@cache
def coverage_prefixes() -> tuple[str, ...]:
    return tuple(
        {
            catalog("reporting", code)[key].partition("{")[0]
            for code in LANGUAGES
            for key in ("review_exclusions", "review_coverage")
        }
    )


@cache
def coverage_patterns() -> tuple[re.Pattern[str], ...]:
    """Bind localized counts by name even when a translator changes field order."""
    patterns = []
    for code in LANGUAGES:
        if code == DEFAULT_LANGUAGE:
            continue
        for key in ("review_exclusions", "review_coverage"):
            template = re.escape(catalog("reporting", code)[key])
            for name in ("selected", "completed", "reused", "failed", "waived", "excluded"):
                template = template.replace(
                    re.escape("{" + name + "}"), rf"(?P<{name}>[0-9]{{1,12}})"
                )
            patterns.append(re.compile(r"^(?:- )?" + template + r"$", re.M))
    return tuple(patterns)


def _group_exclusions_agree(technical: str, code: str, excluded: int, files: int) -> bool:
    """Verify a producer breakdown without treating other exclusions as history skips."""

    prefixes = tuple(
        catalog("reporting", language)["exclusion_reasons"].partition("{reasons}")[0]
        for language in LANGUAGES
    )
    declarations = [
        line for line in technical.splitlines() if line.removeprefix("- ").startswith(prefixes)
    ]
    if not declarations:
        return files == excluded
    if len(declarations) != 1:
        return False
    labels = catalog("reporting", code)
    prefix, _, suffix = labels["exclusion_reasons"].partition("{reasons}")
    line = declarations[0]
    if not line.startswith("- " + prefix) or not line.endswith(suffix):
        return False
    entries = line.removeprefix("- " + prefix).removesuffix(suffix)
    counts: dict[str, int] = {}
    for entry in entries.split(", ", len(EXCLUSION_REASONS)):
        for reason in EXCLUSION_REASONS:
            phrase = labels["exclusion_reason_count"].replace(
                "{reason}", labels[f"exclusion_reason_{reason}"]
            )
            if match := _template(phrase).fullmatch(entry):
                count = int(match[1])
                if reason in counts or not 0 < count <= excluded:
                    return False
                counts[reason] = count
                break
        else:
            return False
    return sum(counts.values()) == excluded and files <= counts.get("user_exclude", 0)


def gitlab_history_counts(visible: str, technical: str, coverage: dict[str, int]) -> dict[str, int]:
    """Accept one localized history statement corroborated by coverage and approval."""
    excluded = coverage.get("excluded", 0)
    if not excluded or coverage.get("reused") or not coverage.get("selected"):
        return {}
    matches = []
    for code in LANGUAGES:
        labels = catalog("reporting", code)
        for key in (
            "gitlab_history",
            "gitlab_history_lost",
            "gitlab_history_groups",
            "gitlab_history_groups_lost",
        ):
            pattern = _template(labels[key])
            for line in visible.splitlines():
                if match := pattern.fullmatch(line):
                    matches.append((code, key, int(match[1])))
    if len(matches) != 1:
        return {}
    code, phrase, files = matches[0]
    reason = catalog("reporting", code)["gitlab_partial_approval"]
    approvals = [
        line for line in technical.splitlines() if line.startswith("- Automatic approval:")
    ]
    if not 0 < files <= excluded or approvals != [
        f"- Automatic approval: `not eligible` — {reason}."
    ]:
        return {}
    if phrase in {"gitlab_history", "gitlab_history_lost"}:
        if files != excluded:
            return {}
    elif not _group_exclusions_agree(technical, code, excluded, files):
        return {}
    verified = phrase in {"gitlab_history", "gitlab_history_groups"}
    return {
        "history_reviews": 1,
        "history_fresh": coverage["completed"],
        "history_verified": files if verified else 0,
        "history_unverified": 0 if verified else files,
        "history_lost_reviews": int(not verified),
    }
