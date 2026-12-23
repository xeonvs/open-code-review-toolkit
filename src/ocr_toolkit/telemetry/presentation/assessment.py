"""Private, offline human assessment of a bounded telemetry sample."""

import hashlib
import heapq
import json
from collections import defaultdict, deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import islice
from typing import Any

from ocr_toolkit.telemetry.links import web_location

from .markup import ReportMarkup

FINDING_LIMIT = 24
NO_FINDINGS_LIMIT = 12
FINDING_CHOICES = ("unknown", "useful", "valid-low-value", "false-positive", "duplicate")
MR_CHOICES = ("unknown", "manual-issue", "none-found")


@dataclass(frozen=True, slots=True)
class _SampleItem:
    project_id: int
    mr: int
    project: str
    mr_url: str | None
    sample_scope: str | None
    note_id: int | None = None
    note_url: str | None = None
    severity: str | None = None
    category: str | None = None

    @property
    def identity(self) -> tuple[int, int, int]:
        return self.project_id, self.mr, self.note_id or 0

    @property
    def stratum(self) -> tuple[str | None, str | None]:
        return self.severity, self.category


def _digest(*parts: object) -> str:
    payload = json.dumps(parts, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _positive_id(value: object) -> int | None:
    return value if type(value) is int and 0 < value < 10**19 else None


def _dimension(value: object) -> str | None:
    return value if isinstance(value, str) and 0 < len(value) <= 128 else None


def _items(details: list[dict[str, Any]]) -> Iterator[_SampleItem]:
    for row in details:
        project_id, mr = _positive_id(row.get("project_id")), _positive_id(row.get("mr"))
        project = row.get("project")
        if project_id is None or mr is None or not isinstance(project, str):
            continue
        candidate_url = row.get("url")
        location = web_location(candidate_url)
        mr_url: str | None = (
            candidate_url if location and location[1].endswith(f"/-/merge_requests/{mr}") else None
        )
        sample_scope = _dimension(row.get("sample_scope"))
        if row.get("no_findings") is True:
            yield _SampleItem(project_id, mr, project, mr_url, sample_scope)
        findings = row.get("findings")
        if not isinstance(findings, list):
            continue
        for finding in findings:
            if (
                not isinstance(finding, dict)
                or (note_id := _positive_id(finding.get("note_id"))) is None
            ):
                continue
            note_url = f"{mr_url}#note_{note_id}" if mr_url else None
            yield _SampleItem(
                project_id,
                mr,
                project,
                mr_url,
                sample_scope,
                note_id,
                note_url if finding.get("url") == note_url else None,
                _dimension(finding.get("severity")),
                _dimension(finding.get("category")),
            )


def _round_robin(groups: Iterable[Iterable[_SampleItem]]) -> Iterator[_SampleItem]:
    active = deque(iter(group) for group in groups)
    while active:
        group = active.popleft()
        if (item := next(group, None)) is not None:
            yield item
            active.append(group)


def _project_sample(
    project: int, strata: dict[tuple[str | None, str | None], list[_SampleItem]], limit: int
) -> Iterator[_SampleItem]:
    selected = heapq.nsmallest(limit, strata, key=lambda key: _digest("stratum", project, key))
    return _round_robin(
        heapq.nsmallest(limit, strata[key], key=lambda item: _digest("item", item.identity))
        for key in selected
    )


def _sample(pool: dict[tuple[int, int, int], _SampleItem], limit: int) -> list[_SampleItem]:
    projects: dict[int, dict[tuple[str | None, str | None], list[_SampleItem]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for item in pool.values():
        projects[item.project_id][item.stratum].append(item)
    selected = heapq.nsmallest(
        limit, projects.items(), key=lambda pair: _digest("project", pair[0])
    )
    balanced = _round_robin(_project_sample(project, strata, limit) for project, strata in selected)
    return list(islice(balanced, limit))


def _sample_items(details: list[dict[str, Any]]) -> tuple[list[_SampleItem], list[_SampleItem]]:
    # Ambiguous duplicates are discarded before stratification.
    findings: dict[tuple[int, int, int], _SampleItem] = {}
    merge_requests: dict[tuple[int, int, int], _SampleItem] = {}
    ambiguous: set[tuple[int, int, int]] = set()
    for item in _items(details):
        population = merge_requests if item.note_id is None else findings
        key = item.identity
        before = population.setdefault(key, item)
        if item != before:
            ambiguous.add(key)
    for project_id, mr, note_id in ambiguous:
        population = findings if note_id else merge_requests
        del population[project_id, mr, note_id]
    return _sample(findings, FINDING_LIMIT), _sample(merge_requests, NO_FINDINGS_LIMIT)


def _choice_label(ui: ReportMarkup, choice: str) -> str:
    return ui.label("assess_" + choice.replace("-", "_"))


def _sample_row(ui: ReportMarkup, group: str, item: _SampleItem, choices: tuple[str, ...]) -> str:
    name = f"{ui.scalar(item.project)} !{item.mr}"
    if item.note_id is not None:
        name += f" · #{item.note_id}"
    url = item.note_url or item.mr_url
    link_label = ui.label("assess_open_note" if item.note_url else "assess_open_mr")
    link = (
        f'<a href="{ui.scalar(url)}" rel="noreferrer" aria-label="{link_label} · {name}">{link_label}</a>'
        if url
        else ""
    )
    strata = (
        f'<span class="assess-stratum">{ui.label(item.severity or "assess_unknown_severity")}'
        f" · {ui.label(item.category or 'assess_unknown_category')}</span>"
        if item.note_id is not None
        else ""
    )
    options = "".join(
        f'<option value="{choice}">{_choice_label(ui, choice)}</option>' for choice in choices
    )
    return (
        f'<li class="assess-row" data-assess-mr="{item.project_id}:{item.mr}" data-assess-label="{ui.scalar(item.project)} !{item.mr}">'
        f"<div><strong>{name}</strong>{strata}{link}</div>"
        f'<label><span class="assess-sr">{ui.label("assess_judgment")} · {name}</span>'
        f'<select data-assess-group="{group}" autocomplete="off" disabled>{options}</select></label>'
        "</li>"
    )


def _sample_group(
    ui: ReportMarkup,
    group: str,
    items: list[_SampleItem],
    choices: tuple[str, ...],
    *,
    title: str,
    guidance: str,
) -> str:
    heading = f"<h4>{ui.label(title)}</h4>"
    if not items:
        return heading + ui.note("assess_empty_group")
    tally = "".join(
        f'<div><dt>{_choice_label(ui, choice)}</dt><dd><span data-assess-count="{choice}">'
        f"{len(items) if choice == 'unknown' else 0}</span><span data-assess-ratio></span></dd></div>"
        for choice in (*choices[1:], choices[0])
    )
    body = "".join(_sample_row(ui, group, item, choices) for item in items)
    return (
        heading
        + ui.note(guidance)
        + f'<div class="assess-tally" data-assess-tally="{group}">'
        + f"<p>{ui.label('assess_classified')} <span data-assess-classified>0</span> / {len(items)}</p>"
        + f"<dl>{tally}</dl>"
        + (
            f'<div hidden data-mr-breakdown data-unknown="{ui.label("assess_unknown")}">'
            f"<h5>{ui.label('assess_by_mr')}</h5><ul></ul></div>"
            if group == "findings"
            else ""
        )
        + "</div>"
        + f'<ul class="assess-rows">{body}</ul>'
    )


def assessment_section(
    ui: ReportMarkup, report: dict[str, Any], details: list[dict[str, Any]]
) -> str:
    """Render the assessment only for a named report, with no machine-report payload."""
    scope = report.get("scope", {})
    if ui.anonymous or scope.get("anonymized") is True:
        return ""
    findings, merge_requests = _sample_items(details)
    if not findings and not merge_requests:
        return ""
    binding = _digest(
        "ocr.telemetry.assessment/v1",
        tuple(scope.get(key) for key in ("start", "end", "captured_at")),
        [
            [
                (
                    item.identity,
                    item.project,
                    item.sample_scope,
                    item.mr_url,
                    item.note_url,
                    item.stratum,
                )
                for item in sample
            ]
            for sample in (findings, merge_requests)
        ],
    )
    groups = _sample_group(
        ui,
        "findings",
        findings,
        FINDING_CHOICES,
        title="assess_findings",
        guidance="assess_finding_guidance",
    ) + _sample_group(
        ui,
        "no-findings",
        merge_requests,
        MR_CHOICES,
        title="assess_no_findings",
        guidance="assess_mr_guidance",
    )
    return (
        f'<details id="assessment" class="assess-panel" data-assess-sample="{binding}">'
        f"<summary>{ui.label('assess_title')}</summary>"
        + ui.note("assess_method")
        + groups
        + '<div class="assess-actions">'
        + f'<button type="button" data-assess-export disabled>{ui.label("assess_export")}</button>'
        + f'<button type="button" data-assess-import disabled>{ui.label("assess_import")}</button>'
        + '<input type="file" accept=".json,application/json" data-assess-file hidden>'
        + "</div>"
        + '<p class="assess-status" role="status" data-assess-status'
        + f' data-saved="{ui.label("assess_saved")}" data-loaded="{ui.label("assess_loaded")}"'
        + f' data-invalid="{ui.label("assess_invalid")}"></p>'
        + ui.note("assess_file_note")
        + f"<noscript>{ui.note('assess_javascript')}</noscript></details>"
    )


STYLE = """
.assess-panel{padding:.8rem 1rem;margin:1.3rem 0;border:1px solid var(--line);border-radius:8px}
.assess-panel h4{margin:1rem 0 .25rem}.assess-panel summary{color:var(--ink)}
.assess-tally{background:var(--fill);padding:.6rem .8rem;border-radius:6px;margin:.7rem 0}
.assess-tally p{margin:0}.assess-tally dl{display:flex;flex-wrap:wrap;gap:.45rem 1.15rem;margin:.5rem 0 0}
.assess-tally dt{color:var(--muted);font-size:.875rem}.assess-tally dd{margin:0;font-variant-numeric:tabular-nums}
.assess-rows{padding:0;list-style:none;margin:.25rem 0 1rem}
.assess-row{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:.45rem 1rem;
  padding:.55rem 0;border-bottom:1px solid var(--line)}
.assess-row>div{min-width:0;overflow-wrap:anywhere}.assess-row a,.assess-stratum{display:block;font-size:.875rem}
.assess-stratum,.assess-status{color:var(--muted)}.assess-actions{display:flex;gap:.55rem;flex-wrap:wrap}
.assess-panel :is(button,select){font:inherit;color:var(--ink);border:1px solid var(--muted);
  border-radius:5px;padding:.3rem .55rem;background:white;max-width:100%}
.assess-panel label{max-width:100%}.assess-panel button:not(:disabled){cursor:pointer}
.assess-panel :is(summary,button,select,a):focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.assess-status:empty{margin:0}
.assess-sr{position:absolute;width:1px;height:1px;padding:0;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
@media print{.assess-actions,.assess-status{display:none}}
"""


SCRIPT = """
;(() => {
  const panel = document.querySelector('#assessment');
  if (!panel) return;
  const schema = 'ocr.telemetry.assessment/v1';
  const binding = panel.dataset.assessSample;
  const exportButton = panel.querySelector('[data-assess-export]');
  const importButton = panel.querySelector('[data-assess-import]');
  const input = panel.querySelector('[data-assess-file]');
  const status = panel.querySelector('[data-assess-status]');
  const percent = new Intl.NumberFormat(document.documentElement.lang, {
    style: 'percent', maximumFractionDigits: 1
  });
  const groups = ['findings', 'no-findings'].map(name => ({
    selects: [...panel.querySelectorAll(`[data-assess-group="${name}"]`)],
    tally: panel.querySelector(`[data-assess-tally="${name}"]`)
  }));
  function refresh({selects, tally}) {
    if (!tally) return;
    const counts = new Map();
    for (const {value} of selects) counts.set(value, (counts.get(value) ?? 0) + 1);
    const classified = selects.length - (counts.get('unknown') ?? 0);
    tally.querySelector('[data-assess-classified]').textContent = classified;
    const breakdown = tally.querySelector('[data-mr-breakdown]');
    if (breakdown) {
      const byMR = new Map();
      for (const select of selects) {
        const {assessMr, assessLabel} = select.closest('[data-assess-mr]').dataset;
        if (!byMR.has(assessMr)) byMR.set(assessMr, {label: assessLabel, total: 0, errors: 0, unknown: 0});
        const row = byMR.get(assessMr);
        if (select.value === 'unknown') {
          row.unknown++;
          continue;
        }
        row.total++;
        if (select.value === 'false-positive') row.errors++;
      }
      breakdown.hidden = !classified;
      const reviewed = [...byMR.values()].filter(row => row.total);
      breakdown.querySelector('ul').replaceChildren(...reviewed.map(row => {
        const li = document.createElement('li');
        li.textContent = row.label + ' · ' + row.errors + ' / ' + row.total +
          ' (' + percent.format(row.errors / row.total) + ') · ' +
          breakdown.dataset.unknown + ' ' + row.unknown;
        return li;
      }));
    }
    for (const count of tally.querySelectorAll('[data-assess-count]')) {
      const choice = count.dataset.assessCount;
      const n = counts.get(choice) ?? 0;
      count.textContent = n;
      count.nextElementSibling.textContent = classified && choice !== 'unknown'
        ? ` (${percent.format(n / classified)})` : '';
    }
  }
  for (const group of groups) {
    for (const select of group.selects) {
      select.value = 'unknown';
      select.disabled = false;
      select.addEventListener('change', () => {
        status.textContent = '';
        refresh(group);
      });
    }
  }
  exportButton.disabled = importButton.disabled = false;
  exportButton.addEventListener('click', () => {
    const data = [schema, binding, ...groups.map(({selects}) => selects.map(({value}) => value))];
    const blob = new Blob([JSON.stringify(data, null, 2) + '\\n'], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'ocr-assessment.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    status.textContent = status.dataset.saved;
  });
  function matches(choices, {selects}) {
    return Array.isArray(choices) && choices.length === selects.length
      && choices.every((choice, i) => typeof choice === 'string'
        && [...selects[i].options].some(option => option.value === choice));
  }
  importButton.addEventListener('click', () => input.click());
  input.addEventListener('change', async () => {
    const file = input.files[0];
    input.value = '';
    if (!file) return;
    const controls = [importButton, exportButton, ...groups.flatMap(group => group.selects)];
    controls.forEach(control => { control.disabled = true; });
    try {
      if (file.size > 16384) throw new Error();
      const data = JSON.parse(await file.text());
      if (!Array.isArray(data) || data.length !== 4 || data[0] !== schema || data[1] !== binding
        || !groups.every((group, i) => matches(data[i + 2], group))) throw new Error();
      groups.forEach((group, i) => {
        group.selects.forEach((select, j) => { select.value = data[i + 2][j]; });
        refresh(group);
      });
      status.textContent = status.dataset.loaded;
    } catch {
      status.textContent = status.dataset.invalid;
    } finally {
      controls.forEach(control => { control.disabled = false; });
    }
  });
})();
"""
