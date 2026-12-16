# Execution Plans

## Active Plan: Toolkit 0.18.2 — MCP schema names in publication DLP

plan_schema_version: 2
Status: active
Last Updated: 2026-12-16
Release classification: release-required
Target release: 0.18.2

### Goal

Keep unrelated review prose when it shares an ordinary word with an
operator-defined MCP input property. Preserve independent protection.

### Plan Origin

direct_execution

### Requested Scope

Investigate and correct #427, look for related false positives, test the
publication boundary and open a draft PR to dev for 0.18.2. Include
outstanding GitHub Actions updates and triage open code scanning alerts.
Keep Actions history for 60 days and logs and artifacts for two days.
Deliver the retention change in a separate commit on draft #428.
Share the reviewed MCP vocabulary with a private audit diagnostic in #429.
Self-review the complete draft and resolve discrepancies before handoff.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-001 | Reproduce the reported pair and classify related collisions | WQ-01 | done |
| REQ-002 | Separate generic schema names from protected material | WQ-02 | done |
| REQ-003 | Verify publication, independent provenance, limits and recovery | WQ-03 | done |
| REQ-004 | Update public contracts and open a draft PR | WQ-04 | done |
| REQ-005 | Refresh CI actions and assess existing code scanning alerts | WQ-05 | done |
| REQ-006 | Preserve check history and separate log and artifact cleanup | WQ-06 | done |
| REQ-007 | Verify the new schedule on main at promotion | WQ-07 | pending |
| REQ-008 | Package a versioned vocabulary and report offline schema overlaps | WQ-08 | done |
| REQ-009 | Review the aggregate patch, audit parity and Actions recovery | WQ-09 | done |

### Explicit Non-Goals

No live model invocation, publication to a forge from the toolkit, weakening
of real tool-result isolation, approval changes, release dispatch or merge.

### Constraints

Keep DLP on. Keep secret detection, source counts, input bounds, data
inside schemas and independent registrations. Use synthetic fixtures only.

### Inputs And Sources

[#427](https://github.com/xeonvs/open-code-review-toolkit/issues/427),
[#429](https://github.com/xeonvs/open-code-review-toolkit/issues/429),
[private audits](docs/dlp-audit.md),
[federation](docs/engineering/governed_federation_contracts.md),
[security](docs/security.md), [development](docs/development.md),
[GitHub retention](https://docs.github.com/en/rest/actions/permissions),
[log deletion](https://docs.github.com/en/rest/actions/workflow-runs#delete-workflow-run-logs),
[CodeQL Action](https://github.com/github/codeql-action/releases/tag/v4.39.7)
and [setup-uv](https://github.com/astral-sh/setup-uv/releases/tag/v10.4.2).

### User Decisions And Answers

The owner assigned #427 to milestone 38 after 0.18.1 and requested a
fix, related investigation and a draft for the next patch.
The owner also requested routine CI updates in the same patch.
Use 60 days for new history and daily cleanup for logs after 48 hours.
Each workflow artifact keeps its explicit two-day expiry.
Wait for main to collect overdue logs. Do not schedule local cleanup.
Track #429 separately and implement both the vocabulary and audit in #428.

### Completed Baseline State

Both protected branches and v0.18.1 start at d370d93. The schema walk
registers property names and required entries before a single tool call.
The same structural token rule applies to returned keys.

### Current Work Queue

- WQ-01 / REQ-001 — `done` Reproduce the issue and inspect adjacent schema and output roles.
- WQ-02 / REQ-002 — `done` Narrowed schema-only matches at their source.
- WQ-03 / REQ-003 — `done` Verified gateway, projection and full quality checks.
- WQ-04 / REQ-004 — `done` Opened draft #428 against dev for v0.18.2.
- WQ-05 / REQ-005 — `done` Verified action pins and workflow contracts and triaged open alerts.
- WQ-06 / REQ-006 — `done` Replaced run deletion, verified cleanup and updated GitHub retention.
- WQ-08 / REQ-008 — `done` Shared the vocabulary and verified private audit, replay and installation.
- WQ-09 / REQ-009 — `done` Fixed audit parity and cleanup recovery, checked release notes and draft status.
- WQ-07 / REQ-007 — `pending` At promotion verify the new main workflow and its log-only catch-up.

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
diagnostics under a synthetic schema. They cannot modify the real hit set,
annotations, exit status or publication authority. No corpus-derived additions.

### Verification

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

### Latest Validation Results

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

The full quality gate passed with 7,979 tests, 366 passing subtests and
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

### Risks And Recovery

Unknown or sensitive names must stay protected. Avoid a blanket exemption
for short keys or all schemas. Revert the scoped change if a protected
control is disclosed. Do not disable DLP to recover a missing finding.
Never resume the old run-deleting workflow with extended retention.
Use log-only recovery for a missed schedule. Earlier history cannot
be recovered by extending retention.
Invalid vocabulary data must never grant an exception. Preserve historical
reports without inventing observations for them.

### Resume Point

WQ-07 — when actions-storage.yml lands on main, verify its active state,
log-only catch-up and preservation of check records on older PR heads.
Use manual catch-up on main if the first automatic pass was missed.

### Plan Fidelity Check

All nine outcomes have owners, verification and explicit limits.

### Reconciliation Check

0.18.1 remains archived. The new patch starts from the aligned release tag.

### Closure Gate

Keep the plan active at draft handoff. Archive during release preparation.

### Post-Close Delivery

Stable delivery and branch reconciliation remain outside this draft.

### Handoff Notes

Work on codex/0.18.2-schema-publication against dev.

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
