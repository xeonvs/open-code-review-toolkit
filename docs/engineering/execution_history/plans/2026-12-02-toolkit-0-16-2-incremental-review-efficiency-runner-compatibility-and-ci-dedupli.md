# Execution Plans

## Active Plan: Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication

plan_schema_version: 2
Status: done
Release classification: release-required
Target release: 0.16.2
Next development marker: 0.17.0
Last Updated: 2026-12-02

### Goal

Reduce repeated native OCR model work with verifiable incremental reuse, measure preparation and MCP costs, and qualify CI deduplication on protected PRs.

### Plan Origin

plan_mode_approved

### Requested Scope

Deliver [#368](https://github.com/xeonvs/open-code-review-toolkit/issues/368), [#364](https://github.com/xeonvs/open-code-review-toolkit/issues/364) and [#370](https://github.com/xeonvs/open-code-review-toolkit/issues/370) through one implementation draft targeting dev, then prepare the signed release PR.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-001 | One linked implementation draft and milestone | WQ-01 | done |
| REQ-002 | Exact immutable read/search replay and native token measurements | WQ-02 | done |
| REQ-003 | Separate preflight, preparation and MCP measurements | WQ-03 | done |
| REQ-004 | Hosted CI qualification and resource cleanup | WQ-04 | done |
| REQ-006 | Restore review and posting for ordinary GitLab Runner checkouts with externalized Git configuration | WQ-06 | done |
| REQ-005 | Verified promotion, TestPyPI preview and signed release candidate | WQ-05 | done |

### Explicit Non-Goals

Stable publication requires separate authorization. Workflow credentials and private review material stay outside test fixtures.

### Constraints

Reuse evidence for identical inputs and environments. Publish only synthetic cases and anonymous aggregates. Preserve existing replay budgets, DLP, attestation, fork isolation and required check identities.

### Inputs And Sources

[#368](https://github.com/xeonvs/open-code-review-toolkit/issues/368), [#364](https://github.com/xeonvs/open-code-review-toolkit/issues/364), [#370](https://github.com/xeonvs/open-code-review-toolkit/issues/370), the native qualification manifest, development and release guides, existing telemetry, provider check rules and [#366](https://github.com/xeonvs/open-code-review-toolkit/pull/366).

### User Decisions And Answers

Patch release 0.16.2, one draft to dev, and final cleanup. The maintainer subsequently waived the disposable hosted repository and fork exercise. Preserve the current required triggers and track the outstanding hosted proof in #364. Use the existing native executable for local qualification.

### Completed Baseline State

Protected dev incorporates the preceding release workflow repair. The reported token count is an observation from one review. Milestone v0.16.2 tracks the original two issues and the urgent Runner compatibility report.

### Current Work Queue

| Item | Work and exit evidence | Requirements | Status |
| --- | --- | --- | --- |
| WQ-01 | Push signed plan and create the linked draft. | REQ-001 | done |
| WQ-02 | Qualify UTF-8/line/body truncation and 99/100/101 matches, PCRE and exclusions. Compare baseline, repeat and control for usage, groups and expected finding. | REQ-002 | done |
| WQ-03 | Measure cold/warm preflight, preparation through first request, evidence construction and repeated query. Attribute time, RSS, Git work and bytes; optimize only measured costs. | REQ-003 | done |
| WQ-04 | Verify existing route evidence for fork, draft and advisory intervals. The maintainer waived the new remote fixture. Keep unqualified trigger changes pending in #364. | REQ-004 | done |
| WQ-06 | Qualify ordinary Runner-managed config includes in GitLab review and posting while retaining immutable coverage, ignored-path and credential boundaries. | REQ-006 | done |
| WQ-05 | Review the implementation and aggregate diff, merge the protected PRs, verify TestPyPI development publication and prepare the signed release candidate. | REQ-005 | `done` |

### Locked Decisions

Observed native bytes and immutable dependencies determine reuse. Unknown outputs or unavailable proof cause a fresh review of the affected group. Gate changes to protected check behavior on hosted proof.

### Verification

Compare equivalent synthetic reviews with one controlled change. Report measured input/output/cached tokens and tool activity when available. Compare first and repeated requests on the same revision and verify evidence identity after optimization. Verify hosted merge eligibility and clean up before handoff.

### Latest Validation Results

2026-12-02: #369 opened as a draft with both issue links. Synthetic follow-up against the same revisions and model with filtering disabled used 41,390 input plus output tokens compared with 83,606 on the previous release, and retained the known finding. Default-filter candidate baseline and follow-up qualified and carried the same finding. Installed-path measurements used a local development adapter; released executable binding remains unchanged. The collector reduced full tree listings from five to two with identical evidence and bootstrap bytes. The local preflight and MCP measurements are reported separately in #368.

On the same synthetic MR range, review and post succeeded with and without a Runner include on 0.16.0. On 0.16.1 only the include case failed before OCR. With the correction, installed OCR reviewed the selected change and posting reported the tracked ignored file as incomplete coverage. The checkout config was unchanged. This used a local HTTPS forge fixture.

Existing protected fork and draft runs corroborate distinct Actions and CodeQL app checks. After required checks passed, two prior merges took 17 s and 23 s, including cases with pending advisory runners. Required workflow triggers remain unchanged. No remote test infrastructure was created.

2026-12-02: All 12 required checks passed on implementation head `d05b76f` for [#369](https://github.com/xeonvs/open-code-review-toolkit/pull/369) and protected `dev` head `834c495` for [#371](https://github.com/xeonvs/open-code-review-toolkit/pull/371). The signed promotion `6d6501e` on `main` has the same tree. The [TestPyPI development build](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/46852074563) published `0.17.0.dev157` and verified provenance and installation of the published wheel and source distribution.

### Risks And Recovery

Keep broad checks for uncertain CI events. Continue independent work when hosted access is unavailable. Use existing data first, isolate new model runs to synthetic fixtures, and remove temporary materials after retaining sanitized results.

### Resume Point

No repository implementation remains. This archive records the prepublication handoff.

### Plan Fidelity Check

REQ-001 through REQ-006 cover the three issues, native and hosted acceptance, measurements, cleanup, promotion and the authorization boundary.

### Reconciliation Check

The checked development and promotion trees match. The release metadata tracks #368 and #370 for receipt-backed closure. #364 remains open for its hosted proof.

### Closure Gate

Protected implementation checks, qualification and TestPyPI development verification are complete. The release candidate carries the stable marker, source epoch from the signed promotion, issue authorization, generated changelog, checked example pin and plan archive.

### Post-Close Delivery

Protected release-PR checks and signed squash merge, stable publication, the annotated tag, immutable GitHub Release, registry verification and issue reconciliation are outside the closed repository plan. The owner must explicitly authorize the stable delivery. After receipt readback the workflow reconciles #368 and #370. The operator reads back exact external delivery and keeps #364 open pending its hosted proof.

### Handoff Notes

No in-scope work remains. The hosted check-trigger exercise stays in #364.

## Recently Completed

- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](docs/engineering/execution_history/plans/2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](docs/engineering/execution_history/plans/2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
- [x] 2026-11-16: Completed Toolkit 0.15.0 — complete evidence, .NET and numeric DLP; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-0-complete-evidence-net-and-numeric-dlp.md).
- [x] 2026-11-12: Completed Toolkit 0.14.8 — OCR 1.13.8, provider HTTP and first integration; [full archived plan](docs/engineering/execution_history/plans/2026-11-12-toolkit-0-14-8-ocr-1-13-8-provider-http-and-first-integration.md).
- [x] 2026-11-10: Completed Toolkit 0.14.7 — OCR 1.13.7, recoverable diagrams and private diagnostics; [full archived plan](docs/engineering/execution_history/plans/2026-11-10-toolkit-0-14-7-ocr-1-13-7-recoverable-diagrams-and-private-diagnostics.md).
- [x] 2026-11-06: Completed Internal engineering cycle corrections; [full archived plan](docs/engineering/execution_history/plans/2026-11-06-internal-engineering-cycle-corrections.md).
- [x] 2026-11-06: Completed Toolkit 0.14.6 — OCR 1.13.6, DLP precision and efficient delivery; [full archived plan](docs/engineering/execution_history/plans/2026-11-06-toolkit-0-14-6-ocr-1-13-6-dlp-precision-and-efficient-delivery.md).
- [x] 2026-11-04: Completed Toolkit 0.14.5 — DLP precision, OCR qualification and maintenance quality; [full archived plan](docs/engineering/execution_history/plans/2026-11-04-toolkit-0-14-5-dlp-precision-ocr-qualification-and-maintenance-quality.md).
