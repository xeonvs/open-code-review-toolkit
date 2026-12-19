"""Render admitted Analysis in a separate, bounded GitLab note."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from ocr_toolkit.common.catalogs import LANGUAGES, catalog, report_labels
from ocr_toolkit.common.markdown import (
    markdown_code_block,
    markdown_fence_transition,
    neutralize_quick_actions,
)
from ocr_toolkit.context.contracts import TextBudgets
from ocr_toolkit.context.dlp import check_text
from ocr_toolkit.posting.settings import MAX_NOTE_CHARS
from ocr_toolkit.review_analysis import report_filter_label, stop_label

_LIMIT = MAX_NOTE_CHARS - 512
_BOUNDS = TextBudgets(max_chars=64_000, max_bytes=256_000, max_lines=4096)
_HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.{1,160})$")
_LITERAL = str.maketrans({"<": "&lt;", ">": "&gt;", "@": "&#64;", "[": "&#91;", "]": "&#93;"})
_SECTIONS = {
    "headings_behavior": "🔄",
    "headings_components": "🧩",
    "headings_risk": "⚠️",
    "headings_plan": "📋",
    "headings_verification": "🧪",
}
_STATUS = {
    "completed": "✅",
    "partial": "⚠️",
    "skipped": "⏭️",
    "failed": "❌",
    "interrupted": "⚠️",
    "unavailable": "❔",
}


def _literal(text: str) -> str:
    # GitLab also autolinks bare addresses, even without Markdown brackets.
    return re.sub(
        r"(?i)\b(?:[a-z][a-z0-9+.-]{0,31}://|www\.)",
        lambda m: m[0].replace(":", "&#58;").replace(".", "&#46;"),
        text.translate(_LITERAL),
    )


def _parts(text: str) -> Iterator[tuple[str, str]]:
    """Only original headings open a disclosure. Rewrite every fence as inert text."""
    title = ""
    lines: list[str] = []
    code: list[str] = []
    fence = None
    for line in text.splitlines():
        previous = fence
        fence, boundary = markdown_fence_transition(line, previous)
        if boundary:
            if previous:
                lines.append(markdown_code_block("text", "\n".join(code)))
                code.clear()
        elif fence:
            code.append(line)
        elif match := _HEADING.fullmatch(line):
            if title or lines:
                yield title, "\n".join(lines).strip()
            title, lines = match[1].strip(), []
        else:
            # Keep tables, lists, emphasis and inline code. No model-controlled
            # HTML, active GitLab mentions, links or images cross this boundary.
            lines.append(_literal(line))
    if fence:
        lines.append(markdown_code_block("text", "\n".join(code)))
    yield title, "\n".join(lines).strip()


def _fold(title: str, content: str) -> str:
    return f"<details>\n<summary><strong>{title}</strong></summary>\n\n{content}\n\n</details>"


def _count(value: object) -> bool:
    return type(value) is int and 0 <= value < 2**63


def _accounting(value: dict[str, Any], labels: dict[str, str]) -> str:
    usage = value.get("usage")
    budget = value.get("budget")
    rows = []
    if isinstance(usage, dict):
        inputs, outputs, total = (
            usage.get(key) for key in ("input_tokens", "output_tokens", "total_tokens")
        )
        if _count(inputs) and _count(outputs):
            rows.append(labels["usage"].format(inputs=inputs, outputs=outputs))
        if _count(total):
            rows.append(labels["total"].format(total=total))
    if _count(budget):
        limit = f"{budget:,}" if budget else labels["unlimited"]
        rows.append(labels["budget"].format(limit=limit))
        if isinstance(usage, dict) and budget and _count(usage.get("total_tokens")):
            rows.append(labels["percentage"].format(ratio=usage["total_tokens"] / budget))
    return "".join(f"\n- {row}" for row in rows)


def _status(value: dict[str, Any]) -> str:
    status = value.get("status")
    return status if isinstance(status, str) and status in _STATUS else "unavailable"


def _frame(
    value: dict[str, Any], head: str, labels: dict[str, str], *, emoji: bool
) -> tuple[str, str, str]:

    def icon(symbol: str) -> str:
        return symbol + " " if emoji else ""

    status = _status(value)
    title = labels["analysis_heading"].format(title=labels["analysis_title"])
    header = (
        f"### {icon('🔎')}{title}\n\n**{icon(_STATUS[status])}{labels[status]}** · `{head[:7]}`"
    )
    declaration = value.get("declared_completion")
    if declaration in ("partial", "complete", "unknown"):
        header += (
            " · "
            + (icon("⚠️") if declaration == "partial" else "")
            + labels["verification_" + declaration]
        )
    if reason := stop_label(value, labels):
        header += "\n\n" + reason
    trigger = labels["trigger_label" if "request" in value else "trigger_explicit"]
    details = _fold(
        icon("📊") + labels["details"],
        "- " + trigger + _accounting(value, labels),
    )
    return title, header, details


def _sections(
    text: str, header: str, details: str, labels: dict[str, str], *, emoji: bool
) -> list[str]:
    def icon(symbol: str) -> str:
        return symbol + " " if emoji else ""

    omitted = labels["omitted"]
    remaining = _LIMIT - len((header + details + omitted).encode()) - 8
    sections = [header]
    for heading, content in _parts(text):
        if not content and not heading:
            continue
        if heading:
            label = _literal(heading)
            lower = heading.casefold()
            if lower.startswith(tuple(labels["headings_action"].split("|"))):
                content = f"**{label}**\n\n{content}"
            else:
                symbol = next(
                    (
                        symbol
                        for key, symbol in _SECTIONS.items()
                        if any(k in lower for k in labels[key].split("|"))
                    ),
                    "📄",
                )
                content = _fold(icon(symbol) + label, content)
        content = neutralize_quick_actions(content)
        remaining -= len(content.encode()) + 2
        if remaining < 0:
            sections.append(omitted)
            break
        sections.append(content)
    return sections


def projected_notes(value: dict[str, Any], head: str) -> Iterator[str]:
    """Preview the actual bounded model-bearing projection in every posting locale."""
    text = value.get("markdown")
    if not isinstance(text, str) or not text:
        return
    for language in LANGUAGES:
        labels = catalog("reporting", language)
        for emoji in (False, True):
            _, header, details = _frame(value, head, labels, emoji=emoji)
            if notice := report_filter_label(value, labels):
                header += "\n\n" + notice
            sections = _sections(text, header, details, labels, emoji=emoji)
            yield "\n\n".join([*sections, details])


def render(value: dict[str, Any], head: str, *, emoji: bool) -> str:
    """Only toolkit labels are translated. Preserve the admitted report's language."""
    labels = report_labels()
    title, header, details = _frame(value, head, labels, emoji=emoji)
    status_header = header
    text = value.get("markdown")
    filtered = ("🔒 " if emoji else "") + labels["filtered"]
    notice = report_filter_label(value, labels)
    if value.get("report_state") is not None or not isinstance(text, str) or not text:
        text = (("🔒 " if emoji else "") + notice) if notice else labels["missing"]
    else:
        checked = check_text(text, publication=True, enabled=True, budgets=_BOUNDS)
        if not checked.admitted or checked.text != text:
            text = filtered
        elif notice:
            header += "\n\n" + notice
    sections = _sections(text, header, details, labels, emoji=emoji)
    result = "\n\n".join([*sections, details])
    fallback = filtered if len(result.encode()) <= _LIMIT else labels["omitted"]
    for candidate in (result, "\n\n".join((status_header, fallback, details))):
        if len(candidate.encode()) > _LIMIT:
            continue
        admitted = check_text(candidate, enabled=True, budgets=_BOUNDS)
        # Publication interprets the entire note, including generated fields.
        # Its prose projection escapes the trusted disclosure tags, so use the
        # verdict only after checking that the underlying text is unchanged.
        if (
            admitted.admitted
            and admitted.text == candidate
            and check_text(candidate, publication=True, enabled=True, budgets=_BOUNDS).admitted
        ):
            return candidate
        fallback = filtered
    # Accounting can itself trigger a filter or exceed the space available.
    return f"{title}\n\n{labels[_status(value)]}\n\n{fallback}"
