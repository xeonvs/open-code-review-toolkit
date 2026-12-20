"""Read only the toolkit-owned scope, status and accounting of GitLab Analysis."""

from __future__ import annotations

import hashlib
import re
from functools import cache
from typing import Any

from ocr_toolkit.common.catalogs import LANGUAGES, catalog
from ocr_toolkit.posting.analysis import ATTEMPT, REPORT
from ocr_toolkit.posting.settings import MAX_NOTE_CHARS

ANALYSIS_REASONS = frozenset(
    {
        "token_budget",
        "max_rounds",
        "empty_rounds",
        "compression",
        "timeout",
        "cancelled",
        "context_limit",
        "git_read",
        "preparation",
        "artifact_location",
        "result_write",
        "provider_access",
        "provider_limit",
        "provider_request",
        "plan_transport",
        "provider_server",
        "git_view",
    }
)
_STATUS = {
    "completed": ("✅", "complete"),
    "partial": ("⚠️", "partial"),
    "failed": ("❌", "failed"),
    "skipped": ("⏭️", "skipped"),
    "interrupted": ("⚠️", "interrupted"),
    "unavailable": ("❔", "unavailable"),
}
ANALYSIS_OUTCOMES = frozenset({"unknown", *(outcome for _, outcome in _STATUS.values())})
_ID = r"[1-9][0-9]{0,18}"
_MARKER = re.compile(
    rf"(?P<key>{re.escape(REPORT)}(?P<project>{_ID})/(?P<iid>{_ID})/(?P<mr>{_ID}) "
    rf"sha=(?P<sha>[a-f0-9]{{40}}) event=(?P<event>0|{_ID}) version=(?P<version>{_ID}) "
    r"policy=[a-f0-9]{40} )digest=(?P<digest>[a-f0-9]{64}) -->"
)
_COUNT = r"(?:0|[1-9][0-9]{0,2}(?:,[0-9]{3}){0,6})"


def analysis_namespace(body: str) -> bool:
    """Reserve the leading Analysis namespaces exclusively for Analysis."""

    return body.startswith((REPORT, ATTEMPT))


def parse_analysis(
    body: str, *, project_id: int, iid: int, mr_id: int | None
) -> dict[str, Any] | None:
    """Verify one published Analysis body against the exact MR and discard its prose."""

    if len(body) > MAX_NOTE_CHARS or "\x00" in body or mr_id is None:
        return None
    marker, _, content = body.partition("\n")
    match = _MARKER.fullmatch(marker)
    if not match or not content:
        return None
    if (int(match["project"]), int(match["iid"]), int(match["mr"])) != (project_id, iid, mr_id):
        return None
    if max(int(match["version"]), int(match["event"])) >= 2**63:
        return None
    try:
        if len(body.encode()) > MAX_NOTE_CHARS:
            return None
        material = (match["key"] + content).encode()
    except UnicodeEncodeError:
        return None
    if hashlib.sha256(material).hexdigest() != match["digest"]:
        return None
    return _report(content, match["sha"][:7])


@cache
def _status_patterns(code: str) -> dict[str, re.Pattern[str]]:
    labels = catalog("reporting", code)
    declarations = "|".join(
        re.escape(labels[f"verification_{value}"]) for value in ("complete", "partial", "unknown")
    )
    return {
        name: re.compile(
            rf"\*\*(?:{re.escape(icon)} )?{re.escape(labels[name])}\*\* · `([a-f0-9]{{7}})`"
            rf"(?: · (?:⚠️ )?(?:{declarations}))?"
        )
        for name, (icon, _outcome) in _STATUS.items()
    }


def _report(content: str, head: str) -> dict[str, Any]:
    heading, _, remaining = content.partition("\n\n")
    status_line, _, prose = remaining.partition("\n\n")
    result: dict[str, Any] = {"outcome": "unknown", "reason": None, "tokens": None}
    for code in LANGUAGES:
        labels = catalog("reporting", code)
        title = labels["analysis_heading"].format(title=labels["analysis_title"])
        if heading == title:
            # The producer's bounded fallback emits plain title, status and a fixed notice.
            if prose in {labels["filtered"], f"🔒 {labels['filtered']}", labels["omitted"]}:
                for name, (_, outcome) in _STATUS.items():
                    if status_line == labels[name]:
                        result["outcome"] = outcome
                        break
            return result
        if heading not in {f"### {title}", f"### 🔎 {title}"}:
            continue
        for name, pattern in _status_patterns(code).items():
            status_match = pattern.fullmatch(status_line)
            if not status_match or status_match[1] != head:
                continue
            result["outcome"] = _STATUS[name][1]
            result["reason"] = _reason(prose.partition("\n\n")[0], name, labels)
            result["tokens"] = _tokens(content, labels)
            break
        break
    return result


def _reason(line: str, status: str, labels: dict[str, str]) -> str | None:
    if status == "skipped":
        return "git_view" if line == labels["stop_git_view"] else None
    if status not in {"partial", "failed"}:
        return None
    for code in ANALYSIS_REASONS - {"git_view"}:
        reason = labels[f"stop_{code}"]
        if line == reason or (
            status == "failed"
            and any(
                line == labels["stop_submission"].format(reason=reason, submission=labels[key])
                for key in ("submission_rejected", "submission_not_submitted")
            )
        ):
            return code
    return None


def _tokens(content: str, labels: dict[str, str]) -> int | None:
    # The producer writes this trusted disclosure last and escapes user HTML.
    _, separator, details = content.rpartition("\n\n<details>\n")
    if not separator:
        return None
    details_title = re.escape(labels["details"])
    triggers = "|".join(re.escape(labels[key]) for key in ("trigger_label", "trigger_explicit"))
    usage = re.escape(labels["usage"])
    for placeholder in ("{inputs:,}", "{outputs:,}"):
        usage = usage.replace(re.escape(placeholder), _COUNT)
    total = re.escape(labels["total"]).replace(re.escape("{total:,}"), f"({_COUNT})")
    budget = re.escape(labels["budget"]).replace(
        re.escape("{limit}"), f"(?:{_COUNT}|{re.escape(labels['unlimited'])})"
    )
    percentage = re.escape(labels["percentage"]).replace(
        re.escape("{ratio:.1%}"), r"[0-9]{1,22}\.[0-9]%"
    )
    match = re.fullmatch(
        rf"<summary><strong>(?:📊 )?{details_title}</strong></summary>\n\n"
        rf"- (?:{triggers})(?:\n- {usage})?\n- {total}"
        rf"(?:\n- {budget}(?:\n- {percentage})?)?\n\n</details>",
        details,
    )
    if match:
        count = int(match[1].replace(",", ""))
        return count if count < 2**63 else None
    return None
