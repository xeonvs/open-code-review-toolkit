# Execution Plans

## Active Plan: Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics

plan_schema_version: 2
Status: done
Last Updated: 2026-12-17
Release classification: release-required
Target release: 0.18.2

### Goal

Keep unrelated review prose when it shares an ordinary word with an
operator-defined MCP input property. Preserve independent protection.

Help leaders decide whether to expand review, teams assess quality,
developers find work and operators diagnose delivery. Deliver 0.18.2
through protected review, publication and independent verification.

### Plan Origin

plan_mode_approved

### Requested Scope

Investigate and correct #427, look for related false positives, test the
publication boundary and open a draft PR to dev for 0.18.2. Include
outstanding GitHub Actions updates and triage open code scanning alerts.
Keep Actions history for 60 days and logs and artifacts for two days.
Deliver the retention change in a separate commit on draft #428.
Share the reviewed MCP vocabulary with a private audit diagnostic in #429.
Self-review the complete draft and resolve discrepancies before handoff.

Open an enhancement issue, implement four views in the offline report,
collect minimal additional evidence, measure usefulness, offer private
sample assessment, deliver a synthetic demo and review the complete draft.

Review the full draft again, improve behavioral coverage, commit fixes,
then profile a local Toolkit self-review of the committed range against dev.
Apply the measured startup optimization to offline reporting and CLI help
while preserving the shared parser and command behavior.
Raise the explicit Analysis plan limit to 512,000 UTF-8 bytes and
8,192 lines, with room for an ASCII document up to the byte limit.
Default the separate Analysis budget to 100,000 tokens. Check help,
examples and documentation across local sources, scripted review and CI.
Show low-cost progress during native review in terminals and GitLab job
logs by default. Keep a single opt-out and no extra model requests.
Triage the three new GitLab posting issues, move confirmed work to
In progress for v0.18.2 and correct publication, notes and diagnostics.
Qualify OCR 1.14.15 and include it in the current patch on draft #428.
Investigate token use on disposable GitLab runners, incremental state and
standalone Analysis. Adopt only measured, compatible savings for 0.18.2.
Complete #428, promote dev to main, prepare the release and verify delivery.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-001 | Reproduce the reported pair and classify related collisions | WQ-01 | done |
| REQ-002 | Separate generic schema names from protected material | WQ-02 | done |
| REQ-003 | Verify publication, independent provenance, limits and recovery | WQ-03 | done |
| REQ-004 | Update public contracts and open a draft PR | WQ-04 | done |
| REQ-005 | Refresh CI actions and assess existing code scanning alerts | WQ-05 | done |
| REQ-006 | Preserve check history and separate log and artifact cleanup | WQ-06 | done |
| REQ-007 | Verify the new schedule on main at promotion | WQ-07 | done |
| REQ-008 | Package a versioned vocabulary and report offline schema overlaps | WQ-08 | done |
| REQ-009 | Review the aggregate patch, audit parity and Actions recovery | WQ-09 | done |
| REQ-010 | Research, issue and baseline inventory | WQ-10 | done |
| REQ-011 | Business summary, semantic palette, print and prototype | WQ-11 | done |
| REQ-012 | Bounded GitLab observations and compatible history | WQ-12 | done |
| REQ-013 | Quality, process and cost measures with explicit populations | WQ-13 | done |
| REQ-014 | Team quality and developer action views | WQ-14 | done |
| REQ-015 | Operations, diagnostics and independent Analysis | WQ-15 | done |
| REQ-016 | Optional private sampling and assessment | WQ-16 | done |
| REQ-017 | Installed, browser, privacy and numerical acceptance | WQ-17 | done |
| REQ-018 | Synthetic demo, docs, aggregate review and draft | WQ-18 | done |
| REQ-019 | Default to the active patch milestone, check upstream OCR | WQ-19 | done |
| REQ-020 | Review the draft, reproduce gaps and increase coverage | WQ-20 | done |
| REQ-021 | Profile the committed Toolkit review and assess its findings | WQ-21 | done |
| REQ-022 | Defer unrelated runtime imports for offline reports and help | WQ-22 | done |
| REQ-023 | Admit larger Markdown plans without relaxing disclosure controls | WQ-23 | done |
| REQ-024 | Align Analysis budget defaults, examples and command guidance | WQ-24 | done |
| REQ-025 | Provide safe default progress for long reviews in #431 | WQ-25 | done |
| REQ-026 | Exclude stub findings before counting or capping comments (#432) | WQ-26 | done |
| REQ-027 | Publish a single localized omitted-comments heading (#433) | WQ-27 | done |
| REQ-028 | Explain missing and restricted GitLab diff entries (#434) | WQ-28 | done |
| REQ-029 | Qualify OCR 1.14.15 and promote the verified patch for 0.18.2 (#435) | WQ-29 | done |
| REQ-030 | Assess stateless savings, CI reuse and Analysis isolation | WQ-30 | done |
| REQ-031 | Reduce repeated input where safe and verify draft readiness | WQ-31 | done |
| REQ-032 | Review and integrate #428, promote to main and verify development publication | WQ-32 | done |
| REQ-033 | Prepare signed release inputs, archive and validate the handoff | WQ-33 | done |
| REQ-034 | Triage the final native Review and correct confirmed publication and reporting defects before promotion | WQ-34 | done |
| REQ-035 | Check separate test review, CI recipes and repository instructions against current workflow guidance | WQ-35 | done |

### Explicit Non-Goals

No live forge publication from the toolkit, weakening of real tool-result
isolation or expansion of approval eligibility. A discarded stub blocks
automatic approval under the existing omission policy.

No automatic inference of prevented incidents, money saved or causal
improvement. No employee rankings, universal quality score, model use for telemetry,
CI log acquisition for telemetry or manual site publication.

### Constraints

Keep DLP on. Keep secret detection, source counts, input bounds, data
inside schemas and independent registrations. Use synthetic fixtures only.

Preserve collect, update, report, language, anonymization, cost opt-out,
v1 snapshots and additive v2 aggregates. Keep rendering offline, bounded
and dependency-free. No private inputs, excerpts or derived organization
data in public examples, tests, issues, commits or external services.

### Inputs And Sources

[Release lifecycle](docs/release.md) and [PR review](docs/contributor-intake.md#review-and-merge-a-pr).

[GitLab cache availability](https://docs.gitlab.com/ci/caching/#availability-of-the-cache),
[job artifact access](https://docs.gitlab.com/ci/jobs/job_artifacts/#download-job-artifacts),
[one-shot Analysis](docs/gitlab.md#one-shot-analysis),
[local reuse](docs/local.md#review-a-fix-after-an-earlier-review)
and [evidence navigation](docs/review-context.md).

[#427](https://github.com/xeonvs/open-code-review-toolkit/issues/427),
[#429](https://github.com/xeonvs/open-code-review-toolkit/issues/429),
[#430](https://github.com/xeonvs/open-code-review-toolkit/issues/430),
[#431](https://github.com/xeonvs/open-code-review-toolkit/issues/431),
[#432](https://github.com/xeonvs/open-code-review-toolkit/issues/432),
[#433](https://github.com/xeonvs/open-code-review-toolkit/issues/433),
[#434](https://github.com/xeonvs/open-code-review-toolkit/issues/434),
[#435](https://github.com/xeonvs/open-code-review-toolkit/issues/435),
[OCR release](https://github.com/alibaba/open-code-review/releases/tag/v1.14.15),
[adjacent comparison](https://github.com/alibaba/open-code-review/compare/v1.14.14...v1.14.15),
[qualification run](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50113800501),
[private audits](docs/dlp-audit.md),
[federation](docs/engineering/governed_federation_contracts.md),
[security](docs/security.md), [development](docs/development.md),
[GitHub retention](https://docs.github.com/en/rest/actions/permissions),
[log deletion](https://docs.github.com/en/rest/actions/workflow-runs#delete-workflow-run-logs),
[CodeQL Action](https://github.com/github/codeql-action/releases/tag/v4.39.7)
and [setup-uv](https://github.com/astral-sh/setup-uv/releases/tag/v10.4.2).

Use the [current contract](docs/telemetry.md), [signal ownership](docs/engineering/review_signal_ownership.md),
[GitLab discussions](https://docs.gitlab.com/api/discussions/),
[GitHub feedback outcomes](https://docs.github.com/en/copilot/reference/copilot-usage-metrics/repository-insights-metrics),
[DORA measurement](https://dora.dev/insights/measurement-frameworks/),
[Linear](https://linear.app/docs/insights), [GitLab flow](https://docs.gitlab.com/user/group/value_stream_analytics/),
[Grafana](https://grafana.com/docs/learning-hub/build-a-dashboard/03-measurement-methods/02-the-red-method/),
[Datawrapper](https://www.datawrapper.de/blog/new-arrow-and-range-plots)
and [WCAG](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html).

### User Decisions And Answers

The owner requested full 0.18.2 publication after the draft checkpoint.
The owner authorized OCR and requested correction of confirmed findings,
root-cause analysis and stronger mandatory agent routes and tests.
After verified delivery the owner approved aligning dev by explicit lease
with a maintainer-only exception and immediate restoration. Stop for
unexpected ref changes or open work targeting dev.

Leave effort, both budgets, tool limits and concurrency unchanged. No
upstream work. Treat CI jobs as disposable. Never persist private review
state in caches, artifacts or MR comments to avoid another review.

The owner requested qualification and adoption in 0.18.2. Keep the
1.14.12 minimum. The published GitLab pair advances at release preparation.

The owner requested all applicable new issues in the current patch.
GitHub confirmed #432–434 in progress on v0.18.2. Keep the original
approval input. Never infer a withdrawal from surrounding prose or
infer a GitLab limit from a line number or missing listing alone.

The owner requested console and GitLab progress in this patch with
logging enabled by default. Reuse OCR_REVIEW_PROGRESS. Keep native agent
output private. Avoid parsing human stderr or estimating completion.
The owner accepted phases, elapsed time and observed evidence calls.
Total work and provider latency are unknown. Omit percentages and ETA.

The owner assigned #427 to milestone 38 after 0.18.1 and requested a
fix, related investigation and a draft for the next patch.
The owner also requested routine CI updates in the same patch.
Use 60 days for new history and daily cleanup for logs after 48 hours.
Each workflow artifact keeps its explicit two-day expiry.
Wait for main to collect overdue logs. Do not schedule local cleanup.
Track #429 separately and implement both the vocabulary and audit in #428.

Use plain business language, no purple, accessible semantic color and
different layouts by audience. Treat historical examples as private
research material only. Include #430 in the current draft #428 for 0.18.2.

Use the open patch release and its draft. Increment only the patch after
publication unless the owner explicitly requests a different line.

The owner requested a profiled Toolkit review after the coverage commit.
Use the [local review procedure](docs/local.md#review-preparation). Keep
model outputs and raw performance data private and separate from the PR.

### Completed Baseline State

Both protected branches and v0.18.1 start at d370d93. The schema walk
registers property names and required entries before a single tool call.
The same structural token rule applies to returned keys.

dev starts at d370d93. The collector reads bot discussions, responses,
jobs, summaries, revisions, prices and process history. Reaction polarity
and applied suggestions are lost. Three long sections obscure decisions.
Existing adoption comparisons already account for project mix, change
size, maturity, confidence and sensitivity to individual projects.

### Current Work Queue

- WQ-01 / REQ-001 — `done` Reproduce the issue and inspect adjacent schema and output roles.
- WQ-02 / REQ-002 — `done` Narrowed schema-only matches at their source.
- WQ-03 / REQ-003 — `done` Verified gateway, projection and full quality checks.
- WQ-04 / REQ-004 — `done` Opened draft #428 against dev for v0.18.2.
- WQ-05 / REQ-005 — `done` Verified action pins and workflow contracts and triaged open alerts.
- WQ-06 / REQ-006 — `done` Replaced run deletion, verified cleanup and updated GitHub retention.
- WQ-08 / REQ-008 — `done` Shared the vocabulary and verified private audit, replay and installation.
- WQ-09 / REQ-009 — `done` Fixed audit parity and cleanup recovery, checked release notes and draft status.
- WQ-10 / REQ-010 — `done` Created [#430](https://github.com/xeonvs/open-code-review-toolkit/issues/430) for v0.18.2.
- WQ-19 / REQ-019 — `done` Route new work to the current milestone, then the next patch. Verified upstream OCR.
- WQ-11 / REQ-011 — `done` Validate a synthetic leadership screen before scaling its design.
- WQ-12 / REQ-012 — `done` Retain allowlisted per-note evidence, missing states and separate Analysis counts.
- WQ-13 / REQ-013 — `done` Derive ratios, reach, uncertainty, costs and independent outcomes.
- WQ-14 / REQ-014 — `done` Link quality and timelines to filterable MR and discussion work.
- WQ-15 / REQ-015 — `done` Separate jobs, delivery, errors, resources, DLP, MCP and source completeness.
- WQ-16 / REQ-016 — `done` Sample by project, severity and category plus reviews without findings. Verify import and export.
- WQ-17 / REQ-017 — `done` Exercise installed packages, browser, calculations, access and privacy.
- WQ-18 / REQ-018 — `done` Include the demo, documentation, release fragment and reviewed analytics in draft #428.
- WQ-20 / REQ-020 — `done` Check draft behavior and add regression and recovery coverage before committing.
- WQ-21 / REQ-021 — `done` Profile the committed range, inspect coverage and findings, distinguish CPU work from waits.
- WQ-22 / REQ-022 — `done` Separate parser registration from execution and verify fresh-process imports.
- WQ-23 / REQ-023 — `done` Raise the file limit and test large plan delivery and filtering.
- WQ-24 / REQ-024 — `done` Verify opt-in, overrides, automatic modes and documented examples.
- WQ-25 / REQ-025 — `done` Check bounded progress, Linux pipes, native wait signals and opt-out.
- WQ-26 / REQ-026 — `done` Filter whole stubs, block approval on discard and preserve valid prose.
- WQ-27 / REQ-027 — `done` Give the bounded note one title and check both languages.
- WQ-28 / REQ-028 — `done` Reuse version and Git evidence, aggregate logs and verify telemetry.
- WQ-29 / REQ-029 — `done` Check upstream consumers, Linux receipts, Darwin launch, reuse, Analysis and published guidance.
- WQ-30 / REQ-030 — `done` Check native request routing, repeated prompt content and job boundaries.
- WQ-31 / REQ-031 — `done` Compare compact tool guidance on the same fixtures, document limits and validate.
- WQ-32 / REQ-032 — `done` Check the final range and protected integrations through TestPyPI.
- WQ-07 / REQ-007 — `done` At promotion verify the new main workflow and its log-only catch-up.
- WQ-33 / REQ-033 — `done` Prepare markers, pins, notes and archive, then check release contracts.
- WQ-34 / REQ-034 — `done` Check schema prose, stub cleanup, telemetry evidence and offline views on the protected development tree.
- WQ-35 / REQ-035 — `done` Check test quality, CI examples, route selection and the unchanged source coverage run. Preserve this release plan during the workflow adoption audit.

### Locked Decisions

Classify the occurrence by its source before merging registrations. Never
delete a protected value globally by spelling or by gateway call count.
The implementation limits ordinary prose treatment to a closed vocabulary
of public review and query terms. Exact spelling and schema position are
required. Unknown names, sensitive keys, literal code, quoted names and
independently delivered data retain strict checks.
Only GitHub expires run metadata. Keep manual cleanup dry by default,
the existing weekly cache policy and main-only write access. The old
scheduled deletion must stay disabled.
Use reviewed package data only. Private audit observations are aggregate
diagnostics under a synthetic schema. They cannot modify a completed scan’s hit set,
annotations or publication authority. They share the scan deadline. No corpus-derived additions.

Put the decision, scale, received value, costs and caveats first.
Explain elapsed time in words. Reserve statistics for detail. Use blue
for activity, neutral for money and unavailable evidence, emerald for
confirmed success, amber for constraints and red for confirmed failures.
Pair color with text and shape. Keep separate populations for proposals,
findings, discussions, attempts and changes. Show direct action separately
from author response, resolution and subsequent edits. Preserve unknown,
contradictory and unobserved evidence. Only human assessment can identify
false positives in the sample. Never infer recall without independent truth.

### Verification

Verify scoped pre-push checks, live PR heads, bases, required checks and
squash trees. Check development artifacts and the main-only cleanup.
Validate the focused release contracts against the final archive and pins.

Count Review and Analysis requests through the qualified executable with
a loopback peer. Compare identical synthetic tool sequences before and
after with the same tokenizer. Check schema parity, direct intent access,
unknown coverage, DLP, installed clients and full quality gates. Distinguish
measured prompt reductions from production usage and invoice estimates.

Validate the exact-tag workflow and checksums, compare source and tests,
inspect line-range handling in native file reads, and verify all three
plan protocols. Exercise the installed macOS asset and substitution control,
continuation, incremental review and Git-ignore preview. Validate the
manifest, packaged capabilities, installed clients and full quality gate.

Exercise mixed and all-stub results, Unicode text, the cap, actual note
composition, approval and summary counts. Test absent, flagged, ambiguous
and empty listings, valid lines, direct mode, bounded logs, localized
fallback delivery and historical telemetry. Check the full gate.

Exercise a real Linux blocking pipe, terminal, unavailable and stalled
destinations. Observe the 30-second heartbeat during review, the message
cap, missing and malformed counters, safe cleanup and output parity.
Verify installed commands, CI examples and the complete quality gate.

Compare fresh CLI processes on one synthetic snapshot, byte-compare
localized HTML, JSON and help, and guard against unrelated runtime imports
in a fresh interpreter. Exercise installed commands and the full gate.

Check exact and excessive plan sizes, line counts, multibyte input,
private material near the end and quote filtering. Verify complete
Analysis-only relay delivery with a controlled provider and qualified OCR.
Check the independent primary limit, default-disabled Analysis, default
and overridden soft limits, explicit unlimited mode and refusals in auto
and label modes. Parse documented commands through the real CLI.

Exercise the literal issue pair with zero calls, optional and required
nested fields, explicit references, sensitive names, defaults, examples,
returned keys and values, and independently registered secrets. Check
retained findings, omission attribution and unaffected siblings. Run
focused tests, the full quality gate, secret checks and dependency audit.
Verify pinned commits, action inputs and routing behavior. Compare existing
alerts with the checks still available on the corresponding PR heads.
Test the 48-hour boundary, retries, reruns, manual and scheduled cleanup,
and absence of run deletion. Read back repository settings and inspect
a live dry run without deleting any data during validation.
Test all vocabulary entries, invalid resources, installed artifacts,
localized reports, private replay, older runs and bounded worker results.
Compare overlap counts with actual synthetic publication, including original
and prepared prose, encoded destinations and punctuation. Verify source-free
output, independent rejections and the final changed range.
Simulate a run disappearing during cleanup and distinguish it from
inventory, authorization and server failures.

Check source extraction and old and incomplete snapshots, duplicate and
contradictory feedback, unavailable APIs, repeated attempts, mixed projects,
opposite trends, small samples, pricing gaps and costly failures. Compare
HTML with aggregate JSON in English and Russian. Exercise wheel and rebuilt
sdist, anonymized and no-cost outputs including hidden markup and scripts.
Check keyboard, filtering, print, offline requests and widths 390, 768,
1280, 1440 and 1920. Use synthetic long and sparse data. Privately check
real rendering if an authorized source snapshot is available. Aim for 95%
on new code and review uncovered branches. Run quality, secrets, dependency
and action freshness checks and inspect the complete changed range.

Compare matching focused coverage runs. Verify the profiled command uses
the qualified binary and the committed toolkit. Check terminal status,
model output, admitted findings, auxiliary failures and profile readability.
If interrupted, preserve the private evidence and report actual coverage.

### Latest Validation Results

2026-12-17. The final correction head f89d2eb passed the full local gate on unchanged
sources with OCR 1.14.15. It passed 8,367 tests and 366 subtests with 19
skips, 91.67% overall and 88% on posting transactions. The earlier mixed
revision coverage result was discarded. Linux Python 3.14 reported 91.60%
overall and 88% for the same group. All twelve required checks passed on
#437 and on the updated #436. The latter promoted 23b2c36 to b35a482
with an identical tree after #428 and #437.

Development run 50155613853 verified provenance and installation on
TestPyPI. Both distributions for 0.19.0.dev173 were present under the old
development marker. The release inputs set 0.18.2 and next patch 0.18.3.
Cleanup run 50155612359 completed the log-only sweep with zero eligible
objects. The oldest run was under 48 hours old. Hosted retention is 60
days and uploads request two days.

The profiled OCR 1.14.15 Review of d370d93..06bb6a9 completed 86 of 86
selected files. Native policy excluded 40 paths and 29 unsupported types.
Publication admission passed. The single failed auxiliary read began
at line 170 of a 144-line cost module. The cost implementation was
checked directly through its last line. The run used 17,010,452 tokens.
Native execution accounted for 466.6 of 473.5 seconds.

The original protected squash of #428 produced 76b29b2 with the reviewed
tree. All twelve required checks passed on #428 and on that initial head
of #436. The final review led to a second development PR and fresh
promotion checks. The local gate before these corrections passed 8,330
tests and 366 subtests with 19 skips and 91.63% combined coverage.

#### Review dispositions for 06bb6a9

| Observations | Cause and disposition | Regression evidence |
| --- | --- | --- |
| 1 | The public install pins stay on the last stable pair until the release PR. Verify both together there. | Environment contracts |
| 2, 3, 4, 19, 20 | Raw labels and cached UI state diverged from the rendered controls. Translate strata, remove the unused global, scope the import test to one file and paginate the current sorted rows with valid filters. | Assessment tests and 15 synthetic browser scenarios |
| 5, 28, 36, 37 | Demo records had drifted from collector semantics. Match reaction totals, observation time, model failure shape and summary discussions. | Demo snapshot and aggregation tests |
| 6 | GitHub deletes logs by run ID and offers no conditional attempt selector. The last-update cutoff is best effort. Preserve the final eligibility check and disclose the residual rerun race. | Latest-attempt and missing-run tests |
| 7, 8, 14 | A repeated prefix could consume the API allowance and the weekly pass shared the log job's failure domain. Bound log batches, expose an explicit recovery cursor and isolate weekly scheduling, timeout and concurrency. | Interrupted batch and independent workflow tests |
| 9, 18, 15 | The fast path overlooked indentation and normalization could erase the first line's code context. Check both raw and normalized Markdown. Recognize standalone short prose asides while keeping calls strict. | Federation publication tests |
| 10, 11, 12, 29 | Platform, locale and import-event assumptions missed real process capabilities. Probe pipe access, bind stdio to UTF-8, bound heartbeat shutdown and test dynamic imports in installed output. | Context MCP, progress and installed package tests |
| 13 | Byte limits and parser construction bounds are independent. Retain the structural protection and give actionable guidance for dense plans. | Formatted and full-size plan tests |
| 16 | Approval knew about omissions while cleanup did not. Preserve earlier findings for mixed and all-stub replacements. | Prior-note deletion and resolution checks |
| 17, 34, 23, 24, 35 | Inconsistent validation let malformed or ambiguous notes reach a stricter consumer. Reject invalid encoding and require review IDs on refresh, separate untagged prose and recognize truncated fallback batches. | Observation, snapshot and refresh tests |
| 21, 22, 30, 31 | Rejected and absent coverage, disabled filtering, unpriced failures and comparable tails need distinct evidence. Preserve those distinctions through sample selection, costs and rechecks. | Publication and insight tests |
| 25, 26, 27, 32, 33 | Empty buckets masked incomplete projects or fields and known pre-model blockers disappeared. Check the full population before showing zero and retain actionable outcomes. | Operations and Results tests |

INC-017 records the shared gap. Component tests could pass without testing
the next consumer. Four new routes connect changed producers to concrete
checks and a route-selection test guards those connections. No private
report, model transcript or sample data is part of the public evidence.

#### Review dispositions for 76b29b2..8e1107b

The second native review covered all 50 files including tests. These
observations refer to the first corrections. Later edits have separate checks.

| Observations | Cause and correction | Regression evidence |
| --- | --- | --- |
| 1, 5, 6, 8, 13 | Mocks or derived expectations hid drift. Send real UTF-8, assert literal cells and translations, align the demo and truncate an actual fallback batch. | MCP, Operations, assessment, demo and collector tests |
| 2, 3, 10, 30 | Tag isolation and stub retention affected other publication paths. Quote ambiguous prose, exercise the actual finalizer and preserve explicit resolution requests. | Fallback rendering and repeat posting tests |
| 4, 7, 12 | Narrow the filter claim and incident scope, specify the resume action. | Documentation review and instruction checks |
| 9, 11, 31 | Visibility alone missed incorrect order and dropped filters. Check both numeric directions, page two, focus and a mixed stale link. | 15 Chrome scenarios |
| 14, 27 | Count malformed and duplicate declarations and carry rejection through the clean total. | Localized publication to technical summary |
| 15, 16, 28 | Tighten prose context around expressions and detect code under list markers. | Federation tests |
| 17, 20, 21, 35 | Keep legacy offline reading separate from refresh. Use one encoding limit and isolate affected note types. | Old demo report and rejected update, collection tests |
| 18, 19, 22, 23, 24, 29 | Separate daily sweeps from batch recovery and serialize competing full jobs. Advance the cursor only on execution. | Workflow, preview, inventory and interruption tests |
| 25, 26, 32, 33, 34 | Include setup and Gitlink blockers. Require dated observations for measured calendar zeros and complete versions for a partial revision tail. | Results, Operations and insight tests |

The qualified executable rejected --analysis-only and the combination
of --analysis and --preview. The Workspace plan control sent two Review
and two Analysis calls. Both Review requests repeated all three evidence
definitions. The get description incorrectly required list even for IDs
from the bootstrap or search. Local reuse depends on checkout identity
and private keyed state. Neither a disposable checkout nor an MR summary
can restore it. Do not rely on a GitLab cache hit or move session data
between jobs. A separate trusted state service would need its own design.

On the synthetic Workspace plan control, the three evidence tool definitions
in each Review request fell from 786 to 640 tokens in total, summing the
individually serialized definitions with sorted keys, compact JSON and
o200k_base. The entire tools array fell from 2,852 to 2,706. Both stages
kept their request counts and all schemas matched outside descriptions.
A synthetic Russian and Chinese context_get response fell from 143 to 84
tokens with identical decoded JSON. Nonprintable data retained escapes.
This measures repeated input only. Provider billing, cache hits, model
decisions and the cause of an individual costly run remain unverified.

The 94 focused tests passed. Context MCP coverage increased from 87% to
100% on the focused files. The full gate with OCR 1.14.15 passed 8,330
tests and 366 subtests with 19 skips and 91.63% combined coverage.
Context MCP covered 97/97 statements and 34/34 branches, evidence MCP
458/492 and 194/218 respectively. The manifest and draft changelog passed
review. The dependency audit found no known issues in audited packages
and skipped the unpublished local distribution. At this checkpoint draft
#428 pointed to e7574ea. Hosted checks on that range were pending at the time.

On the baseline, the unchanged comment survived with revision and was
removed with version. Substituting other property names also reproduced
the omission, including path, line, query and limit. A status property
also collided with the result envelope. The previous full gate covered
191/217 statements and 103/124 branches in federation admission and
329/339 statements and 143/150 branches in shared DLP admission.

The zero-call SDK regression failed before the change for version,
comments and status, while the revision control passed. All four passed
afterward. The focused run passed 198 tests with OCR 1.14.14, a controlled
provider and both SDK generations. A separate SDK test retained unrelated
prose, then suppressed it after an exact matching result and a cache hit.

A clean wheel installation passed the installed runtime smoke and the
original issue pair. A synthetic sweep of 52 common property names retained
ordinary prose in every case. Quoted references, result keys and independent
secrets still filtered the affected unit. Separate envelope and finding
matches can legitimately count more than once.

Before #430 the full quality gate passed with 7,979 tests, 366 passing subtests and
156 skips. Overall coverage was 90.20%. Statement and branch coverage
reached 96.85% and 97.62% in federation admission, 97.30% and 96.02%
in shared DLP admission, and 84.06% and 67.50% in federation runtime.

Two of ten actions needed updates. All three CodeQL Action references
now use v4.39.7 and all nine setup-uv references use v10.4.2. The eight
workflow files differ only in pinned commits and version comments.
Permissions, triggers, uv checksums and runner policy are unchanged.
All 574 focused tests passed under uv, including workflow routing,
release contracts and controlled native Analysis scenarios.

No open CodeQL alerts were present. Scorecard CI-Tests and SAST see
successful checks on four of the last 30 PR heads merged into main.
The other 26 have no visible successful checks under two-day retention.
Missing historical evidence cannot establish whether those checks ran.
The Code-Review and Branch-Protection alerts concern independent approvals
and repository settings. Keep all four alerts open for automatic assessment.

GitHub confirmed the old actions-maintenance.yml workflow was disabled
and new history retention was set to 60 days. All five artifact uploads
explicitly request two days. The initial retention checks passed 147 tests.
No log archive was deleted during validation.
During self-review a missing run stopped the entire cleanup queue.
The final recheck now skips only that run on HTTP 404. The next eligible
log is still processed. Failed inventories and HTTP 403 or 500 abort
the operation. The live dry run selected only 26 log archives.

The vocabulary matches the original 52 names exactly. Every entry passed
prose, reference, returned data and independent secret controls. Both
the direct wheel and the wheel rebuilt from the sdist passed scan, replay,
comparison and cleanup with English and Russian reports. The three-line
fixture with an encoded link yielded one plain and
three reference units including the whole file, with zero rejections or
changed decisions.
The loader and audit report each reached 100% combined coverage.
Audit scanner coverage reached 93.67% and audit CLI coverage reached 95.98%.

Self-review reproduced three disagreements between the audit and publication
on encoded destinations and renderer-specific text. Replaying the original
unit under the synthetic schema now preserves strict matches in those views.
Ordinary prose and a neutral link remain distinct. All 334 focused tests
passed. The installed English and Russian reports exclude the source URL.
Both changelog fragments rendered and all ten upstream Action pins matched.

At the analytics checkpoint, upstream latest and the release list showed OCR 1.14.14.
The active milestone, draft and release plan agree on v0.18.2.
The private collector and the offline reader now preserve confirmed
applications when other suggestions lack an outcome. A multi-finding
fallback note cannot receive a per-finding vote. Same-note Analysis updates
contribute one current result. Skipped, interrupted and unavailable outcomes
are separate from unrecognized status. Source coverage distinguishes a
missing history from an observed empty list.

The direct wheel and a wheel rebuilt from the sdist passed the installed
collect, update and offline report fixture and dependency checks. The demo
covers 270 invented changes in five projects. Aggregate JSON was identical
across languages. The two-page print check kept comparison headings with
their rows. Chrome verified the four views at 390, 768, 1280, 1440 and
1920 pixels, including keyboard navigation, selection, filter reset,
private assessment round trips and rejection of a mismatched sample.
Anonymous HTML had no MR links or assessment controls. No live GitLab
instance or private snapshot was used for acceptance.

The root README links to the demo. Towncrier rendered all three entries.
All ten action pins matched their upstream releases. No open Dependabot
alerts or PRs. The dependency audit found no known vulnerabilities in
audited packages and excluded the unpublished local build.

Before WQ-20, the full local gate passed 8,062 tests and 366 subtests with 156 skips
and 90.38% combined coverage. Follow-up checks covered the final print
layout, all translated outcomes, README link and malformed input cases.
A focused telemetry run plus two additional boundary tests passed 278
cases. The nine new runtime modules covered 809/814 statements (99.39%)
and 274/284 branches (96.48%). The full telemetry package reached 88.90%
combined in those checks. The earlier full-suite baseline was 86.00%
for telemetry. The targeted native local reuse cases passed with the
qualified 1.14.14 executable and a controlled gateway.

The second review reproduced stale filters in Chrome, changed revisions in
the zero-finding sample, ambiguous review note IDs and calendar overflow.
The fixes passed 15 offline browser scenarios. The same telemetry suite
grew from 278 to 308 tests and from 88.90% to 89.91% combined coverage.
The nine new modules covered 817/822 statements and 278/288 branches.
The recovery checks exercise missing access, transient failures, checkpoint
selection and preservation of the prior snapshot.

The profiled local Review on d370d93..64ef29c completed all 84 changed
files with OCR 1.14.14. The main cost was waiting for native review.
One auxiliary code search failed and the bounded trace omitted the
request. This run does not establish release acceptance or cover later
corrections. The private triage covers all 37 observations.

Follow-up commits a3f5851, 2839b56 and b3a3d0a tightened schema references,
separated scheduled cleanup steps, bound sampling to the published head
and corrected reporting and recovery behavior. The final gate, including
the shared-directory fixture fix tested under both umasks, passed 8,119
tests and 366 subtests with 156 skips. Combined coverage reached 90.67%
overall and 90.75% for telemetry. The focused telemetry run passed 320
tests at 90.33%, covering 1,252/1,255 changed statements and 404/412
changed branches. The nine new modules reached 99.37% combined coverage.
All 15 offline browser checks passed on the updated demo.

On one synthetic 270-MR snapshot, 12 fresh processes per measurement
averaged 815 ms before and 297 ms after for the Russian offline report.
Help went from 690 ms to 46 ms. These are local timings. Russian and
anonymous English HTML and JSON matched byte for byte, as did top-level,
local workspace and audit scan help.
The full gate with OCR 1.14.14 passed 8,256 tests and 366 subtests with
19 skips and 91.52% combined coverage. Both installed package paths
exercised offline import and network guards.

OCR 1.14.14 with controlled OpenAI Chat Completions, Responses and
Anthropic endpoints delivered the complete 512,000-byte plan only to
Analysis. Boundary tests covered multibyte content, 8,192 lines, excess
input, private material at the end and large-plan quote filtering. The
installed commands and GitLab reports exercised the 100,000-token default.
The final full gate passed 8,267 tests and 366 subtests with 19 skips and
91.52% combined coverage. Plan admission and Analysis option handling
both reached 100%. Provider context capacity remains model-dependent.

For #431 the installed wheel passed 42 offline Linux scenarios. With
a delayed synthetic OCR peer, the job log showed one completed evidence
call at 30 seconds before the review finished at 38 seconds. Tests also
covered a real PTY and blocked pipes. Hosted GitLab remains unverified.
The full gate with OCR 1.14.14 passed 8,277 tests and 366 subtests with
19 skips. Combined coverage reached 91.53% overall and 96.83% for
review_progress. Its 27 focused Linux tests reached 96%.

For #432–434 the synthetic GitLab HTTP peer received one localized cap
heading, no stub and eight fallback findings on seven changed paths
missing from one version read. The log grouped those paths once.
Empty listings and unrelated paths kept invalid_position. The English
reader recovered Russian reason counts and verified the fallback digest.
Both installed package paths kept the context fixture within its original
2,300-character bound at 2,287 characters. The final gate with OCR 1.14.14
passed 8,322 tests and 366 subtests with 19 skips and 91.61% combined
coverage. Posting comments, draft positions and fallback wording reached
100%. No live GitLab review was published.

For #435, workflow 50113800501 on main returned compatible and required
human review. All seven asset identities match the upstream release.
The complete 1.14.14 to 1.14.15 comparison (9cb5ae13 to 814bc272,
six commits and 42 paths) changes two production files. Adopt #1900
through the verified executable. Native Review and Analysis now honor
integer strings in file_read bounds. The schema still advertises integers.
Earlier Review ignored string bounds. Keep the existing fresh review for
groups with non-integer JSON bounds in the trace. Tool response text alone
cannot establish the input semantics of an older run.

The CLI guidance in #2320 clarifies that complete runs can contain rejected
code_comment calls. The existing failure telemetry checks failure_by_tool
and failure_details separately from completion and removes private arguments.
Only admitted findings reach posting. Turn-level thinking stays private.
The relative rule file cases in #2056 add tests only. Indonesian guides
(#2314, #2315) and screenshots (#2321) have no runtime consumer.
No change to the GitLab job, Actions, CLI flags, defaults, rule selection,
provider resolution, native store ownership, locking, refresh, request
controls or MCP SDK. The offline login-required and store checks passed.

Preview is unchanged. diffStatus prioritizes binary, added, deleted,
renamed (including path changes), then modified. Git resolves
provider_directory before gitignore. whyExcluded checks snapshot_size_limit,
binary, secret_exclude on either path, user_exclude, explicit inclusion,
unsupported_ext and default_path. Survivors face deleted before too_large.
Only an empty reason selects a file. Deletions remain in context. Each
entry contributes once to selected or excluded counts. The mixed preview
and immutable side probes preserve rename identity and Git projection.
Manifest readback, reuse, posting and telemetry keep their existing
partitions. No new rule or CI setting is needed.

Linux amd64 and Darwin arm64 passed plan isolation for all three protocols,
Workspace reporting, Git-ignore omission, continuation (3 reused of 17)
and incremental review (15 reused of 17). Both recovery paths invalidated
reuse on rule changes. The macOS launch control rejected a substituted
image. On 1.14.14 the string-range control returned all three lines.
On 1.14.15 Review and Analysis returned only the requested second line.
Review rejected a fractional string and counted the failed call.
All 81 focused cases passed without skips, including installed wheel and
sdist checks. The full gate passed 8,324 tests and 366 subtests with 19
skips and 91.61% combined coverage. The manifest and packaged handoffs
validate. Keep the published GitLab pair at 0.18.1 and 1.14.14 until
the release PR updates both pins and the checksum.

### Risks And Recovery

Do not bypass required checks. Reconcile partial publication against
the release receipt before retrying. Restore dev protection even if the
leased update fails. Retain the promotion head as the recovery point.

Revert any reduction that weakens trust instructions or changes admitted
content, completeness or tool routing. Never simulate a completed Review
by suppressing model calls. Missing private state requires fresh work.

Retain 1.14.14 if the exact candidate fails a blocking contract. Do not
copy recovery claims across platforms or change the minimum on promotion.

Keep unknown positions generic on incomplete proof. Never move a finding
between inline and fallback delivery based on a diagnostic. Check bounded
notes and readback before cleanup. Revert a faulty projection independently.

An unresponsive job log must never stall OCR. Use only a verified
nonblocking writer. Disable progress on transport failure. Keep the
status and result independent of optional counters. Operators may
disable observation with OCR_REVIEW_PROGRESS=false.

Missing observations must never look like measured zeros. Treat snapshot
values and imported judgments as untrusted. Omit unsafe links and unknown
metadata. Keep the last complete snapshot on failed updates. Revert an
affected view independently if parity or isolation fails.

Unknown or sensitive names must stay protected. Avoid a blanket exemption
for short keys or all schemas. Revert the scoped change if a protected
control is disclosed. Do not disable DLP to recover a missing finding.
Never resume the old run-deleting workflow with extended retention.
Use log-only recovery for a missed schedule. Earlier history cannot
be recovered by extending retention.
Invalid vocabulary data must never grant an exception. Preserve historical
reports without inventing observations for them.

#### Focused test review for d370d93..6db2d85

The preview and manifest agree on 38 test files. Of the 48 changed
test files, 26 had no prior review and 12 changed after review. The
other ten retained their reviewed content. All 38 completed. A code
excerpt was withheld and all 30 test observations were retained.

| Observations | Disposition |
| --- | --- |
| 1, 4, 8–12, 16, 17 | Distinguish a search hit from a decoy, exercise each schema word, compare the transmitted plan with the original fixture, bound both ends of a real read, split native sessions, enforce adverse locale and check Analysis flags through installed commands. |
| 2, 13–15, 20 | Assert literal localized counters, real worker evidence, bounded matcher behavior, current replay population and survival of the unrelated finding. |
| 5–7 | Inspect HTTP methods and endpoints, check exact schedule expressions and resume after progress inside a failed batch. |
| 18, 21, 22, 25–27 | Exercise legacy refresh through the CLI, compare approval execution with a positive control, verify multibyte batches and their manifests, resume two-project collection and use matching note digests. |
| 3, 19, 24, 28–30 | Verify the page cap on the larger named population and numeric ordering on anonymous groups. Check exact exports, cross-language import, distinct rows, project filters and both calendar periods. Unknown labels and encoded project names have separate parser fixtures. |
| 23 | The original note already ended with a newline. Make the separator explicit to avoid depending on fixture whitespace. |

The marketplace and installed workflow match 1.0.15 and 0.12.0 respectively.
The installed version and the last automated target adoption are independent.
Instruction, navigation and GitLab example checks passed. The separate
managed workflow migration requires its own plan and privacy review.

### Resume Point

No unfinished in-scope repository work remains.

### Plan Fidelity Check

All thirty-five outcomes have owners, verification and explicit limits.

### Reconciliation Check

The owner explicitly placed analytics in #428. No separate release or PR.
0.18.1 remains archived. The new patch starts from the aligned release tag.

### Closure Gate

This prepublication snapshot closes repository preparation for 0.18.2.
Stable publication and independent readback remain pending.

### Post-Close Delivery

Required outside the closed repository plan. Run focused release contracts,
sign the release commit and verify the protected release checks,
squash, workflow, both registries, provenance, installs, annotated tag,
immutable release, receipt and issue comments. Reconcile the milestone,
site notification and dev alignment against the published main commit.

Use only synthetic illustrations for the site.

### Handoff Notes

No in-scope repository work remains. The protected workflow owns stable publication and external reconciliation.

## Recently Completed

- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](docs/engineering/execution_history/plans/2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](docs/engineering/execution_history/plans/2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](docs/engineering/execution_history/plans/2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](docs/engineering/execution_history/plans/2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](docs/engineering/execution_history/plans/2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](docs/engineering/execution_history/plans/2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](docs/engineering/execution_history/plans/2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](docs/engineering/execution_history/plans/2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
