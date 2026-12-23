"""Offline developer results, restricted to the report's admitted observations."""

import html
import re
from collections.abc import Iterator
from heapq import nsmallest
from typing import Any, NamedTuple

from ocr_toolkit.reporting.metadata import OCR_FINDING_CATEGORY_ORDER, OCR_FINDING_SEVERITY_ORDER
from ocr_toolkit.telemetry.collection.merge_request import MR_STATES
from ocr_toolkit.telemetry.links import web_location
from ocr_toolkit.telemetry.metrics.common import closed, count, data, rows, timestamp
from ocr_toolkit.telemetry.metrics.delivery import OUTCOMES, PARTIAL_OUTCOMES

from .markup import ReportMarkup

MAX_RESULT_ROWS = 400
_MAX_ACTIONS = 100
_SEVERITIES = (*OCR_FINDING_SEVERITY_ORDER, "unknown")
_CATEGORIES = (*OCR_FINDING_CATEGORY_ORDER, "unknown")
_ANONYMOUS_PROJECT = re.compile(r"Project [0-9]{2,12}")
_AUTHOR = re.compile(r"[A-Za-z0-9_.-]{1,255}")
_INCOMPLETE_RESULTS = PARTIAL_OUTCOMES | {
    "background_rejected",
    "background_character_limit",
    "background_file_size_limit",
    "evidence_budget_exceeded",
    "gitlink_preview_unsupported",
    "gitlink_no_reviewable_files",
    "gitlink_projection_unqualified",
    "preview_unclassified",
    "unclassified_preview_diagnostics",
    "failed",
    "failed_result",
    "preview_rejected",
    "provider_failure",
    "review_rejected",
    "setup_failed",
    "setup_pending",
    "setup_unavailable",
}
_FIELDS = {
    "project": "project",
    "author": "author",
    "mrState": "res_mr_state",
    "status": "res_discussion_status",
    "severity": "severity",
    "category": "res_category",
    "outcome": "latest_outcome",
}

STYLE = """
.res-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,11rem),1fr));gap:.75rem;margin:1.2rem 0}
.res-stats div{padding:.75rem 1rem;background:var(--fill);border-radius:.6rem}
.res-stats dt,.res-signals dt{color:var(--muted);font-size:.84rem}
.res-stats dd{margin:0;font-size:1.6rem;font-weight:700;font-variant-numeric:tabular-nums}
.res-heading{display:flex;align-items:baseline;justify-content:space-between;gap:.5rem 1rem;flex-wrap:wrap;margin:1.5rem 0 .6rem}
.res-heading h3{margin:0}.res-count{color:var(--muted);font-size:.9rem}
.res-tools{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));align-items:end;gap:.75rem;
  padding:.9rem;margin:.75rem 0;background:var(--fill);border-radius:.6rem}
.res-tools label{display:grid;align-content:start;gap:.25rem;font-weight:600;font-size:.84rem;min-width:0}
.res-tools select,.res-button{width:100%;min-height:2.6rem;padding:.4rem .55rem;background:#fff;color:var(--ink);
  border:1px solid var(--line);border-radius:.4rem;font:inherit}
.res-button{width:auto;color:var(--accent);font-weight:600;cursor:pointer}
.res-tools .res-button{align-self:end;min-width:0}.res-more{margin-top:.8rem}
.res-tools :focus-visible,.res-button:focus-visible,#results a:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.res-list{display:grid;gap:.65rem;list-style:none;padding:0;margin:0}
.res-finding{display:grid;gap:.65rem;padding:1rem;background:#fff;border:1px solid var(--line);border-inline-start-width:4px;
  border-radius:.6rem;overflow-wrap:anywhere;break-inside:avoid}
.res-finding[data-severity=critical]{--severity:var(--critical)}
.res-finding[data-severity=high]{--severity:var(--high)}
.res-finding[data-severity=medium]{--severity:var(--medium)}
.res-finding[data-severity=low]{--severity:var(--low)}
.res-finding[data-severity]{border-inline-start-color:var(--severity,var(--low))}
.res-finding[data-severity=unknown]{border-inline-start-style:dashed}
.res-item-head,.res-tags{display:flex;align-items:baseline;flex-wrap:wrap;gap:.4rem .7rem}
.res-item-head{justify-content:space-between}.res-item-head h4,.res-finding p{margin:0}
.res-item-head h4{font-size:1rem}.res-item-head>a{font-weight:600;font-size:.9rem}
.res-tags{font-size:.84rem;color:var(--muted)}
.res-badge{border:1px solid currentColor;border-radius:.35rem;padding:.02rem .4rem;font-weight:600;line-height:1.5}
.res-badge[data-tone=open]{color:var(--warn)}.res-badge[data-tone=resolved]{color:var(--good)}
.res-tags>.res-badge:first-child{color:var(--ink);border-color:var(--severity,var(--low))}
.res-signals{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,7.3rem),1fr));gap:.45rem 1rem;
  margin:0;padding:.6rem 0 0;border-top:1px solid var(--line)}
.res-signals dd{margin:0;font-weight:600;font-variant-numeric:tabular-nums}
.res-meta{color:var(--muted);font-size:.86rem}
.res-actions{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:.65rem}
.res-actions>details{align-self:start;margin:0;background:#fff}
.res-action-list{display:grid;gap:.45rem;list-style:none;padding:0}
.res-action-list li{display:flex;justify-content:space-between;flex-wrap:wrap;gap:.2rem .65rem;overflow-wrap:anywhere}
.res-aggregate td:last-child{text-align:right;font-variant-numeric:tabular-nums}
#results [hidden]{display:none}
@media (max-width:760px){.res-tools{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:490px){.res-tools select,.res-tools .res-button{font-size:1rem}.res-finding{padding:.75rem}}
@media print{.res-tools,.res-more{display:none!important}.res-finding{padding:.5rem}}
"""

SCRIPT = """
(() => {
  const section = document.getElementById('results');
  if (!section) return;
  const tools = section.querySelector('.res-tools');
  function goToResults() {
    section.querySelector('.res-heading h3')?.focus({preventScroll: true});
    section.scrollIntoView();
  }
  if (!tools) {
    function readEmptyHash() { if (window.location.hash.startsWith('#results?')) goToResults(); }
    window.addEventListener('hashchange', readEmptyHash);
    readEmptyHash();
    return;
  }
  const selects = [...tools.querySelectorAll('select')];
  const items = () => [...section.querySelectorAll('[data-res-item]')];
  const count = section.querySelector('.res-count');
  const more = section.querySelector('.res-more');
  const empty = section.querySelector('.res-no-matches');
  const pageSize = 40;
  let limit = pageSize;
  let filters = {};
  const number = new Intl.NumberFormat(document.documentElement.lang);
  function update() {
    let matched = 0;
    for (const item of items()) {
      const matches = selects.every(({name}) => !filters[name] || filters[name] === item.dataset[name]);
      if (matches) matched++;
      item.hidden = !matches || matched > limit;
    }
    count.textContent = count.dataset.pattern
      .replace('{shown}', number.format(Math.min(limit, matched)))
      .replace('{matched}', number.format(matched));
    empty.hidden = matched !== 0;
    more.hidden = limit >= matched;
    return matched;
  }
  function choose(values) {
    filters = Object.fromEntries(selects.map(select => {
      const value = typeof values[select.name] === 'string' ? values[select.name] : '';
      select.value = value;
      if (select.selectedIndex < 0) select.value = '';
      return [select.name, select.value];
    }));
    limit = pageSize;
    update();
  }
  function readHash() {
    if (window.location.hash !== '#results' && !window.location.hash.startsWith('#results?')) return;
    choose(Object.fromEntries(new URLSearchParams(window.location.hash.slice(9))));
    goToResults();
  }
  function resultsHash() {
    const values = Object.entries(filters).filter(([, value]) => value);
    return values.length ? '#results?' + new URLSearchParams(values) : '#results';
  }
  function rememberFilters() {
    window.history.replaceState(null, '', resultsHash());
  }
  section.addEventListener('ocr-sorted', update);
  tools.addEventListener('change', () => {
    choose(Object.fromEntries(selects.map(select => [select.name, select.value])));
    rememberFilters();
  });
  tools.querySelector('.res-reset').addEventListener('click', () => {
    choose({});
    rememberFilters();
  });
  more.addEventListener('click', () => {
    const previous = limit;
    limit += pageSize;
    update();
    const next = items().filter(item => !item.hidden)[previous];
    if (next) {
      next.tabIndex = -1;
      next.focus();
    }
  });
  window.addEventListener('hashchange', readHash);
  document.addEventListener('click', event => {
    const link = event.target instanceof Element && event.target.closest('a[href^="#results?"]');
    if (link?.hash === window.location.hash) readHash();
  });
  tools.hidden = false;
  update();
  readHash();
})();
"""


class _Finding(NamedTuple):
    mr: dict[str, Any]
    finding: dict[str, Any]
    severity: str
    category: str
    status: str


class _Group(NamedTuple):
    project: str
    severity: str
    category: str
    findings: int


def _finding_rows(details: list[dict[str, Any]]) -> Iterator[_Finding]:
    for mr in details:
        for finding in rows(mr.get("findings")):
            if not count(finding.get("note_id")):
                continue
            resolved = finding.get("resolved")
            yield _Finding(
                mr,
                finding,
                closed(finding.get("severity"), _SEVERITIES),
                closed(finding.get("category"), _CATEGORIES),
                "open" if resolved is False else "resolved" if resolved is True else "unknown",
            )


def _priority(entry: _Finding) -> tuple[bool, int, int, bool]:
    return (
        entry.mr.get("state") != "opened",
        ("open", "unknown", "resolved").index(entry.status),
        _SEVERITIES.index(entry.severity),
        entry.mr.get("draft") is True,
    )


def _project(mr: dict[str, Any]) -> str:
    project = mr.get("project")
    return project if isinstance(project, str) and 0 < len(project) <= 640 else ""


def _state(mr: dict[str, Any]) -> str:
    return closed(mr.get("state"), MR_STATES)


def _fields(entry: _Finding) -> dict[str, str]:
    author = entry.mr.get("author")
    return {
        "project": _project(entry.mr),
        "author": f"@{author}"
        if isinstance(author, str) and _AUTHOR.fullmatch(author)
        else "unknown",
        "mrState": _state(entry.mr),
        "status": entry.status,
        "severity": entry.severity,
        "category": entry.category,
        "outcome": closed(entry.mr.get("latest_outcome"), OUTCOMES),
    }


def _display(ui: ReportMarkup, field: str, value: str) -> str:
    if field == "project" and value:
        return ui.scalar(value, field="project")
    if field == "author" and value.startswith("@"):
        return ui.scalar(value)
    if field == "status" and value != "unknown":
        return ui.label(f"res_{value}")
    return ui.label(value or "unknown")


def _attrs(values: dict[str, str]) -> str:
    return " ".join(
        f'data-{key.replace("mrState", "mr-state")}="{html.escape(value, quote=True)}"'
        for key, value in values.items()
    )


def _controls(ui: ReportMarkup, items: list[dict[str, str]]) -> str:
    fields = []
    for field in items[0]:
        values = {row[field] for row in items if row[field]}
        order = {"severity": _SEVERITIES, "category": _CATEGORIES}.get(field)
        ordered = [value for value in order if value in values] if order else sorted(values)
        options = f'<option value="">{ui.label("res_all")}</option>' + "".join(
            f'<option value="{html.escape(value, quote=True)}">{_display(ui, field, value)}</option>'
            for value in ordered
        )
        fields.append(
            f'<label>{ui.label(_FIELDS[field])}<select name="{field}">{options}</select></label>'
        )
    return (
        f'<div class="res-tools" hidden>{"".join(fields)}'
        f'<button type="button" class="res-button res-reset">{ui.label("res_reset")}</button></div>'
    )


def _mr_link(ui: ReportMarkup, mr: dict[str, Any]) -> tuple[str | None, str]:
    iid, url = count(mr.get("mr")), mr.get("url")
    name = f"!{iid}" if iid else ui.label("res_merge_request")
    where = web_location(url)
    if iid and where is not None and where[1].endswith(f"/-/merge_requests/{iid}"):
        return url, f'<a href="{html.escape(url, quote=True)}" rel="noreferrer">{name}</a>'
    return None, name


def _badge(text: str, tone: str) -> str:
    return f'<span class="res-badge" data-tone="{tone}">{text}</span>'


def _metric(ui: ReportMarkup, key: str, value: str) -> str:
    return f"<div><dt>{ui.label(key)}</dt><dd>{value}</dd></div>"


def _finding_card(ui: ReportMarkup, entry: _Finding, values: dict[str, str]) -> str:
    mr, finding, severity, category, status = entry
    mr_url, mr_link = _mr_link(ui, mr)
    project = _display(ui, "project", values["project"])
    author = _display(ui, "author", values["author"])
    link = ""
    if mr_url and finding.get("url") == f"{mr_url}#note_{finding['note_id']}":
        href = html.escape(finding["url"], quote=True)
        link = f'<a href="{href}" rel="noreferrer">{ui.label("res_open_discussion")}</a>'
    badges = _badge(ui.label(severity), severity) + f"<span>{ui.label(category)}</span>"
    status_label = "res_not_observed" if status == "unknown" else f"res_{status}"
    badges += _badge(ui.label(status_label), status)
    if finding.get("repeated") is True:
        badges += _badge(ui.label("res_repeated"), "repeated")
    mr_state = ui.label(values["mrState"])
    if mr.get("draft") is True:
        mr_state += f" · {ui.label('draft')}"
    created = finding.get("created_at")
    dt = timestamp(created) if isinstance(created, str) and len(created) <= 40 else None
    date = f' · <time datetime="{dt.isoformat()}">{dt.date().isoformat()}</time>' if dt else ""
    reply = finding.get("author_reply")
    stats = _metric(ui, "res_author_reply", ui.scalar(reply if type(reply) is bool else None))
    stats += "".join(
        _metric(ui, f"res_{key}", ui.scalar(count(finding.get(key))))
        for key in ("positive", "negative", "proposals", "proposals_known", "applied")
        if key not in {"positive", "negative"} or finding.get("positive") or finding.get("negative")
    )
    return (
        f'<li class="res-finding" data-res-item {_attrs(values)}><div class="res-item-head">'
        f"<h4>{project} · {mr_link}</h4>{link}</div>"
        f'<p class="res-meta">{author} · {mr_state}{date} · {ui.label(values["outcome"])}</p>'
        f'<div class="res-tags">{badges}</div><dl class="res-signals">{stats}</dl></li>'
    )


def _action_list(
    ui: ReportMarkup, key: str, note: str, items: list[tuple[dict[str, Any], str | None]]
) -> str:
    if not items:
        return ""
    contributions = []
    for mr, outcome in items[:_MAX_ACTIONS]:
        name = f"{_display(ui, 'project', _project(mr))} · {_mr_link(ui, mr)[1]}"
        signal = f'<span class="res-meta">{ui.label(outcome)}</span>' if outcome else ""
        contributions.append(f"<li><span>{name}</span>{signal}</li>")
    shown = ui.scalar(min(len(items), _MAX_ACTIONS))
    quantity = f"{shown}/{ui.scalar(len(items))}" if len(items) > _MAX_ACTIONS else shown
    title = f"{ui.label(key)} · {quantity}"
    return ui.folded(
        title, ui.note(note) + f'<ul class="res-action-list">{"".join(contributions)}</ul>'
    )


def _actions(ui: ReportMarkup, details: list[dict[str, Any]]) -> str:
    rechecks: list[tuple[dict[str, Any], str | None]] = []
    unfinished: list[tuple[dict[str, Any], str | None]] = []
    for mr in details:
        if mr.get("state") != "opened":
            continue
        if mr.get("needs_recheck") is True:
            rechecks.append((mr, None))
        outcome = closed(mr.get("latest_outcome"), OUTCOMES)
        if outcome in _INCOMPLETE_RESULTS:
            unfinished.append((mr, outcome))
        elif outcome == "unknown" and mr.get("delivered") is False and count(mr.get("attempts")):
            unfinished.append((mr, "res_no_review_result"))
    content = _action_list(ui, "res_unfinished", "res_unfinished_note", unfinished)
    content += _action_list(ui, "res_rechecks", "res_recheck_note", rechecks)
    return f'<div class="res-actions">{content}</div>' if content else ""


def _heading(ui: ReportMarkup, key: str) -> str:
    return (
        f'<div class="res-heading"><h3 tabindex="-1">{ui.label(key)}</h3>'
        f'<span class="res-count" aria-live="polite" data-pattern="{ui.label("res_count")}"></span></div>'
    )


def _after_list(ui: ReportMarkup) -> str:
    return (
        f'<p class="res-no-matches muted" hidden>{ui.label("res_no_matches")}</p>'
        f'<button type="button" class="res-more res-button" hidden>{ui.label("res_more")}</button>'
    )


def _limit(ui: ReportMarkup, maximum: int) -> str:
    return f'<p class="muted">{ui.label("res_limit").replace("{limit}", ui.scalar(maximum))}</p>'


def _group_rows(report: dict[str, Any]) -> Iterator[_Group]:
    for row in rows(report.get("projects")):
        project = row.get("project")
        if isinstance(project, str) and _ANONYMOUS_PROJECT.fullmatch(project):
            yield from _matrix_groups(project, data(row.get("quality")))


def _matrix_groups(project: str, quality: dict[str, Any]) -> Iterator[_Group]:
    matrix = data(quality.get("severity_category"))
    for severity in _SEVERITIES:
        categories = data(matrix.get(severity))
        for category in _CATEGORIES:
            if number := count(categories.get(category)):
                yield _Group(project, severity, category, number)


def _anonymous(ui: ReportMarkup, report: dict[str, Any]) -> str:
    quality = data(report.get("quality"))
    resolution = data(quality.get("resolution"))
    observed, resolved = count(resolution.get("denominator")), count(resolution.get("numerator"))
    open_findings = (
        observed - resolved if observed and resolved is not None and resolved <= observed else None
    )
    stats = {
        "res_verified_findings": count(quality.get("findings")),
        "res_mrs_with_findings": count(quality.get("merge_requests_with_findings")),
        "res_observed_open": open_findings,
    }
    cards = "".join(_metric(ui, key, ui.scalar(value)) for key, value in stats.items())
    summary = ui.note("res_anonymous_note") + f'<dl class="res-stats">{cards}</dl>'
    groups = nsmallest(
        MAX_RESULT_ROWS + 1, _group_rows(report), key=lambda row: _SEVERITIES.index(row.severity)
    )
    if not groups:
        groups = list(_matrix_groups("", quality))
    if not groups:
        return summary + ui.note("res_no_findings")
    fields = [
        {"project": group.project, "severity": group.severity, "category": group.category}
        if group.project
        else {"severity": group.severity, "category": group.category}
        for group in groups[:MAX_RESULT_ROWS]
    ]
    headers = "".join(f'<th scope="col">{ui.label(_FIELDS[key])}</th>' for key in fields[0])
    content = []
    for values, group in zip(fields, groups, strict=False):
        cells = "".join(f"<td>{_display(ui, key, value)}</td>" for key, value in values.items())
        content.append(
            f"<tr data-res-item {_attrs(values)}>{cells}{ui.cell(ui.scalar(group.findings))}</tr>"
        )
    limited = _limit(ui, MAX_RESULT_ROWS) if len(groups) > MAX_RESULT_ROWS else ""
    return (
        summary
        + _heading(ui, "res_finding_groups")
        + limited
        + _controls(ui, fields)
        + f'<div class="table-wrap res-aggregate"><table><thead><tr>{headers}'
        f'<th scope="col">{ui.label("findings")}</th></tr></thead><tbody>{"".join(content)}</tbody></table></div>'
        + _after_list(ui)
    )


def results_section(ui: ReportMarkup, report: dict[str, Any], details: list[dict[str, Any]]) -> str:
    """Return Results panel content. The report shell provides the `results` anchor."""

    if ui.anonymous:
        return _anonymous(ui, report)
    findings = nsmallest(MAX_RESULT_ROWS + 1, _finding_rows(details), key=_priority)
    actions = _actions(ui, details)
    if not findings:
        return actions + ui.note("res_no_findings")
    displayed = findings[:MAX_RESULT_ROWS]
    fields = [_fields(entry) for entry in displayed]
    cards = "".join(
        _finding_card(ui, entry, values) for entry, values in zip(displayed, fields, strict=True)
    )
    limited = _limit(ui, MAX_RESULT_ROWS) if len(findings) > MAX_RESULT_ROWS else ""
    return (
        actions
        + _heading(ui, "res_worklist")
        + ui.note("res_priority_note")
        + limited
        + _controls(ui, fields)
        + f'<ol class="res-list">{cards}</ol>'
        + _after_list(ui)
    )
