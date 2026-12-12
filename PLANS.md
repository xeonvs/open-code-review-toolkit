# Execution Plans

## Active Plan: Toolkit 0.18.0 — local review and impact analysis

plan_schema_version: 2
Status: active
Last Updated: 2026-12-13
Release classification: release-required
Target release: 0.18.0

### Goal

Review a developer's uncommitted changes safely, explain when a deeper
investigation is worth its cost and publish one readable Analysis report per
reviewed GitLab revision. Keep a single review engine and a short local CLI.

### Plan Origin

plan_mode_approved

### Requested Scope

The [0.18.0 design and acceptance plan](docs/engineering/workspace-analysis-plan.md)
defines the user journeys, execution boundaries, comparison matrix and delivery
criteria for this queue. Keep the planning draft separate from implementation.
Replay only #415 onto the published 0.17.1 base. Retain the immutable
release history, GitLab pins and the isolated attribute checks from #418.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-101 | Review the design, restore report emoji and refresh the root README and guides | WQ-01 | done |
| REQ-102 | Integrate the staged work on the published, aligned base | WQ-02 | in_progress |
| REQ-103 | Demonstrate actual Analysis under isolated Git and measure incremental cost | WQ-03 | in_progress |
| REQ-104 | Provide short local commands, private outputs and a single reuse switch | WQ-04 | pending |
| REQ-105 | Freeze and prove the same working contents throughout review | WQ-05 | pending |
| REQ-106 | Explain impact, qualify automation and compare explicitly supplied plans | WQ-06 | pending |
| REQ-107 | Consume a GitLab request once and recover delivery without duplicate spend | WQ-07 | pending |
| REQ-108 | Deliver the same separate, collapsible report for both GitLab triggers | WQ-08 | pending |
| REQ-109 | Verify installed behavior, migration guidance and release readiness | WQ-09 | pending |
| REQ-110 | Prepare the signed release PR and the final site handoff | WQ-10 | pending |

### Explicit Non-Goals

No product changes in the hotfix, index-only review, live workspace fallback,
workspace posting, classifier model, new CI variables, second review job or
automatic spending by default. No site work during feature development.

### Constraints

Preserve immutable commit/range review, independent policy authority, bounded
reads and writes, DLP, provider identity, current-job publication proof and
approval semantics. Protect operator data and credentials. Do not publish
private fixtures. Keep unrelated release work and historical evidence intact.

### Inputs And Sources

- [Issue #415](https://github.com/xeonvs/open-code-review-toolkit/issues/415),
  [planning PR #416](https://github.com/xeonvs/open-code-review-toolkit/pull/416)
  and its temporary base [#413](https://github.com/xeonvs/open-code-review-toolkit/pull/413).
- [Design](docs/engineering/workspace-analysis-plan.md), [development](docs/development.md),
  [release procedure](docs/release.md) and [decision flow](docs/review-decision-flow.md).

### User Decisions And Answers

Use the short local command family with automatic report paths. Remove deprecated
interfaces completely. Keep the plan file an optional input to explicit Analysis.
Use one label request on the next MR review. Remove it only after verified report
delivery, including partial and error reports. Update the same SHA's note and
retain prior revisions. Both triggers follow the configured posting mode.
Preserve textual labels when report emoji are disabled. Keep the README focused
on shipping commands. Defer the site brief until the release PR opens.

### Completed Baseline State

The original draft #416 used 324cf5c, tree-identical to squash deaeccd.
Release #419, annotated v0.17.1, main and dev agree at 4d2f51d.
The [release workflow](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/49144164650)
passed. The receipt matches the commit and tree. #415 remains open in
v0.18.0. GitHub retargeted #416 to dev. Its original head remains on
the old history until a separately authorized update.
The local native reuse experiment completed primary review while Analysis
reported a skipped Git view. Installed GitLab reproduction is recorded below.

### Current Work Queue

- WQ-01 / REQ-101 — `done` Reviewed the design, restored report emoji, revised the root README and verified the documentation contracts.
- WQ-02 / REQ-102 — `in_progress` Verify the separate local draft and implementation on dev. Check the archive and indexes, isolated Git attributes on frozen and alternate objects, OCR minimum and plan qualification, installed behavior and the full test suite.
- WQ-03 / REQ-103 — `in_progress` Reproduced the skip in installed review and post with and without a Runner include. Next qualify a private Git view through preview, execution and readback, then compare the five controlled cases.
- WQ-04 / REQ-104 — `pending` Implement local command parsing and output ownership, remove both obsolete switches and migrate all active callers and examples.
- WQ-05 / REQ-105 — `pending` Qualify capture and endpoint isolation independently, then connect the workspace command to the immutable range path.
- WQ-06 / REQ-106 — `pending` Validate advice, plan comparison and reuse preservation before qualifying budgeted automation.
- WQ-07 / REQ-107 — `pending` Bind label requests, serialize jobs and exercise cancellation, interruption, replay and MR drift.
- WQ-08 / REQ-108 — `pending` Integrate the common report, link, delivery readback and label cleanup across both posting modes.
- WQ-09 / REQ-109 — `pending` Run the combined acceptance matrix, reconcile user guides, examples, diagrams, telemetry and changelog, then review the aggregate change.
- WQ-10 / REQ-110 — `pending` Prepare protected delivery and archive the complete reconciled plan in the release PR. Carry the site notification and publication checks into post-close delivery.

### Locked Decisions

Prefer one private immutable range over native workspace capture because a live
fallback or loss of the evidence server invalidates the review. Do not remove
Git restrictions simply to obtain a completed status. Preserve existing explicit
output scripts. Reject hidden aliases, silent reuse loss and disk benchmarks.

### Verification

Each queue item uses the [acceptance matrix](docs/engineering/workspace-analysis-plan.md#acceptance-and-review).
Aim for at least 95% line and 95% branch coverage wherever practical across
the project. Start with each module touched by a stage. Report both percentages
before and after on comparable test selections and track the full suite
separately. Explain remaining gaps and add success, failure and recovery cases
that reach the intended boundary. Preserve the existing enforced floors.
Check actual provider requests, Git identities, admitted Markdown and JSON,
visible GitLab notes and unchanged user state. Review each logical diff before
commit and the entire feature before delivery. Record untested host boundaries.

### Latest Validation Results

On the planning base, 38 local and Analysis tests, 10 GitLab posting, metadata
and Git projection tests and 7 environment contracts passed. These checks cover
existing behavior only. The skipped investigation is a negative observation.

On 2026-12-13, 147 documentation, integration, environment, Python support and
CI classification tests passed in the activated project environment, including
the seven environment checks above. Local Markdown rendering preserved six
disclosures and three tables in the sample report. The README shell examples
passed syntax checks. Actual GitLab rendering remains unverified. The lifecycle
check passed after restoring the two missing hotfix queue mappings and both
missing documentation index entries. Navigation warnings were outside the
changed documents. No 0.18.0 runtime behavior is claimed.

WQ-03, macOS arm64 with verified OCR 1.14.12 and loopback peers. All four
installed wheel cases passed. With Analysis requested on the mixed range,
both ordinary and Runner-include jobs posted the primary finding and a
signed-result skip explanation. Both recorded `skipped/git_view` and zero
Analysis requests. The installed review entry allowed the peer URL only.
Posting used the installed CLI. No live GitLab or paid model was involved.

On the same two commits the native control accepted a report after two
Analysis requests. A tool read returned the committed value despite a later
workspace edit. Passing the same local `diff.ignoreSubmodules` and
`core.attributesFile` settings again via `GIT_CONFIG_COUNT` reproduced the
skip. Declared verification remained partial in the successful control.
Production isolation still needs independent verification.
Twelve Git projection checks also passed. In the focused Analysis and v11
posting suites, 130 cases grew to 142. Line coverage in `review_analysis.py`
rose from 120/129 (93.0%) to 129/129 (100%) and branch coverage from
50/60 (83.3%) to 60/60 (100%).

Local `scripts/quality.sh check` passed on Python 3.14 with 7,021 tests
passed, 130 skipped and 366 subtests passed. The standard run measured
29,426/32,250 lines (91.24%) and 11,249/13,426 branches (83.79%), combined
89.05%. The separate opt-in OCR probes are excluded from these totals.
Use these branch baselines to prioritize work toward 95% in each stage.

| Stage | Module | Lines | Branches | Next cases |
| --- | --- | ---: | ---: | --- |
| WQ-03 | `evidence/gitlink_projection.py` | 89.21% | 78.27% | Config drift and private view cleanup |
| WQ-03 | `review_runner.py` | 85.87% | 80.40% | Interrupted execution and readback |
| WQ-04 | `cli.py` | 95.45% | 83.33% | Invalid options before dispatch |
| WQ-04 | `local_incremental.py` | 77.77% | 64.36% | Changed dependencies and invalidation |
| WQ-04 | `local_continuation.py` | 86.17% | 66.07% | Interrupted and stale checkpoints |
| WQ-04 | `local_reuse.py` | 84.40% | 66.67% | Recovery selection and full-review fallback |
| WQ-07–08 | `posting/workflow.py` | 86.67% | 78.73% | Failed delivery and repeat jobs |

### Risks And Recovery

If Git identity, cleanup or costs cannot be proved, keep the affected opt-in
path disabled. Preserve ordinary review and existing valid notes. A lost job
cannot authenticate a previous job's private JSON. Recover only verified delivery
or a bounded failure status. Do not start a second investigation automatically.

### Resume Point

Continue WQ-02. Replay the signed implementation stages on the local draft, then compare
the two resulting trees against their originals and the release.
The recovery branches retain draft 6222614 and implementation 43d921e.

### Plan Fidelity Check

REQ-101 through REQ-110 cover the approved local, CI, report, documentation,
release and site outcomes. The design includes the rejected alternatives,
cost controls, negative tests and the split between current and proposed behavior.

### Reconciliation Check

Keep #415 independent of #412 and #414. Recheck #415, its milestone, #416,
the release baseline, qualified OCR assets and all changed consumers at activation.
Preserve the released 0.17.1 archive and its index when moving the plan to dev.

### Closure Gate

Require installed acceptance, reviewed migration, protected checks and reconciled
release scope. Use the checked archive lifecycle in the signed 0.18.0 release PR.
Do not archive or close the hotfix from this draft.

### Post-Close Delivery

After the release PR opens, send its reviewed scope and sanitized examples to
the existing landing-page session. Stable publication, receipt verification,
issue and milestone reconciliation, dev alignment and site delivery remain
outside the closed repository plan. The site redesign follows stable delivery.

### Handoff Notes

Keep both branches local during alignment. This work excludes remote
updates, merge, publication and early site notification.
The [release guide](docs/release.md) owns authorization and recovery.

## Recently Completed

- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](docs/engineering/execution_history/plans/2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](docs/engineering/execution_history/plans/2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](docs/engineering/execution_history/plans/2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](docs/engineering/execution_history/plans/2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](docs/engineering/execution_history/plans/2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](docs/engineering/execution_history/plans/2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](docs/engineering/execution_history/plans/2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
