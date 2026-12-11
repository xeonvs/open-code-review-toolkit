# Execution Plans

## Active Plan: Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry

plan_schema_version: 2
Status: active
Last Updated: 2026-12-11
Release classification: release-required
Target release: 0.17.0

### Goal

Deliver the opt-in local repeat-review workflow and accurate GitLab delivery reports through stable publication. The release includes the maintainer's upstream qualification instruction correction.

### Plan Origin

Approved 0.17.0 release plan, clarification on OCR release intake, and the 0.16 release sequence in docs/release.md. Start from protected dev at 83b0cba. Milestone v0.17.0 is number 34.

### Requested Scope

Track [#403](https://github.com/xeonvs/open-code-review-toolkit/issues/403), [#404](https://github.com/xeonvs/open-code-review-toolkit/issues/404), [#405](https://github.com/xeonvs/open-code-review-toolkit/issues/405) and [#406](https://github.com/xeonvs/open-code-review-toolkit/issues/406). Maintain continuity for the CI observation from #402. Include the documentation, agent instructions and backlog corrections in the product draft.

### Requirement Traceability

| Requirement | Acceptance | Status |
| --- | --- | --- |
| R1 / #404 | Unrelated head edits preserve bounded base/head and target fact selection, multi-value projections and strict qualification. Real dependency changes remain detectable. | pending |
| R2 / #405 | First --reuse runs full; per-file decisions and origin survive head changes, merge, rename, interrupted attempts and removed reports. Successful intentional skips return zero. | pending |
| R3 / #405 | Existing strict group proof governs carry. Exact verified preview governs all new exclusions. Safe full fallback for unmatched patterns, commas, case collisions and byte overflow. | pending |
| R4 / #403 | Document count-only preview changes, merge-base choices and new-commit review. Explain them separately from intentional skips and preserve exact native coverage. | pending |
| R5 / #406 | Show validated partial GitLab coverage next to the outcome. Count retained findings separately across collect/update/offline report in English/Russian HTML and stable aggregate JSON. | pending |
| R6 / maintenance | Reconcile current guides, CLI, flow, evidence matrix, backlog BL-025 and agent routes. Improve OCR release intake to catch integration changes outside keyword-matched release notes. | pending |
| R7 / delivery | Pre-push plan fidelity, protected dev/main PRs, verified development and stable publication, issue/milestone receipts and dev alignment. Observe #402 across promotion and release. | pending |

### Explicit Non-Goals

No new telemetry exporter, local result posting or approval authority, new OCR pin, related-MR runtime, pricing estimates for unobserved work or new model routing. Retire the deprecated aliases in the following release.

### Constraints

One engineer; ordinary native CLI execution. Self-review each logical slice. Keep release issues open until immutable readback. Full stateless review is the default. DLP, federated inputs, gitlink handling, qualified binary, output delivery and physical-worktree guards continue to apply.

### Inputs And Sources

Current dev code, issue acceptance cases, docs/local.md, docs/telemetry.md, docs/operations.md, docs/development.md, project principles, release and compatibility guides. OCR 1.14.11 is already recommended. Upstream #2107 supplies the fraction for partial review; #1999 and #2002 provide outcome and publication failure cases. #1293 overlaps existing language configuration. #264 shipped in 0.13.0; #265 closed planning.

### User Decisions And Answers

Exit zero when the selected local reuse work succeeds, even when everything is intentionally skipped. Report native work, skipped coverage and last actual run separately. Include both GitLab changes in one new issue. Include upstream qualification instruction improvements in the same draft. No delegation. Group logical commits and exercise two consecutive real self-reviews with --reuse on the toolkit, keeping the base and worktree fixed. Compare native work and retained run provenance.

### Completed Baseline State

Milestone 34 created and issues #403–406 assigned. The synthetic #404 reproduction changed 127 of 512 admitted dependency facts; repeating the original head restored them. Native preview experimentally handled escaped brackets but not escaped braces. The #406 producer/parser reproduction lost one retained finding while recording zero newly posted. The three existing telemetry/posting suites passed 133 tests. CI implementation #402 is already on dev. Its ready run passed 12 checks and confirmed the full 3.12–3.15 Linux matrix.

### Current Work Queue

1. Stabilize evidence admission and projections; exercise record/byte caps, target cap, whole digest and real changes.
2. Integrate a single local reuse session. Bind immutable base and head path/blob/mode pairs, settings and checkout; save atomically under the existing lock. Review unfinished or changed files; carry only proven groups; report unproven skips with original run ID. Same-input native continuation is eligible. Old unverifiable state starts full.
3. Exercise terminal, Markdown and bounded JSON, zero fresh work, partial/retry on both heads, provenance across three runs, new/deleted paths, merge-base change and narrowing. Verify native partition before model dispatch. Preserve legacy flag warnings, full Analysis/diagram and stateless CI.
4. Implement #406 with separate posted/retained/suppressed counts, missing vs zero, historical data and current/legacy summaries; validate repeated update, anonymization and offline HTML/JSON.
5. Update current docs and qualification instructions. Trace upstream tag-to-tag integration paths and behavior to toolkit owners; assess full release notes and merged PRs even if titles lack GitLab/posting keywords. Correct stale BL-025 dependencies; leave conditional products inactive.
6. Reconcile this plan, live milestone, scope, complete range and observations before pushing. Run final security and own-tool checks. Push then open the draft against dev with the admitted diagram. Review draft and ready CI before promotion.
7. Promote dev to main, verify TestPyPI dev wheel/sdist, prepare signed release/v0.17.0 PR, next version 0.18.0, epoch, notes, pins, archived plan. Reference all four issues without closure keywords. Run focused release contracts and protected release workflow at the reviewed identities.

### Locked Decisions

Rules/model/runtime/version/identity changes force a full local run. A changed base influences the per-file key; full base/evidence/preview qualification is still mandatory for proven carry. Old/invalid checkpoints do not authorize a skip. Files completed in a narrowed run do not acquire a new whole-range proof. Confirm exclusions even when none remain to review. Use measured model calls for cost comparisons; no fixed savings target. Public MR partial coverage uses completed plus native reused over selected with failed/waived included and excluded outside. Unknown historical observations stay unknown.

### Verification

Run the qualified native 17-file proof and a three-round mixed C#/TypeScript/shell review with a controlled provider. Compare expected changed/unfinished files with actual provider work, reports and original runs. Cover line-count edits, merges, paths, concurrent access, deleted report files, aliases, full fallback, corrupt state and interruption. Verify local-only metadata cannot enter posting. For #406 compare actual two-publication summaries and snapshot/report values and run existing posting failure tests. Verify Rules, DLP, incomplete findings and required auxiliary reads in final acceptance. Check dependency audit, Gitleaks, runtime quality, aggregate Codex Security diff and one full own-tool review with admitted diagram before first push.

### Latest Validation Results

Intake instructions, upstream checklist and BL-025 correction passed instruction-contract plus 321 qualification tests (3 optional skips). The bounded collector regression exercised the 512-kind and 64-target limits. The first real local --reuse review used base 28802d2 and head 34c7aec: native OCR completed all four selected files, excluded one, made 59 tool calls with zero failures, and qualified no strict group due to a search tool. Its two findings led to a same-source projection regression and more precise release wording. The next run uses the same base and worktree.

### Risks And Recovery

Keep the last delivered state until replacement is verified. For missing input identities or unsupported paths use a full run. For an unresolved strict finding keep incomplete status. Preserve existing source/test proof gates and signed release authorization. Use exact external state to resume publication. No prior release authorization substitutes for permission to force-update refs.

### Resume Point

Verify the next --reuse review after the R1 follow-up. Complete R2–R6 and reconcile the handoff before the first push.

### Plan Fidelity Check

Compare every issue acceptance row and the approved additional instruction request with this file, final diff, user-visible artifacts and tests before pushing. Verify the four-item milestone again. Reconcile any material new scope before the draft.

### Reconciliation Check

The first promotion has the old classifier on main and is expected to require the full matrix. Measure actual runner minutes and time to last required status against 0.16.5 (promotion 29m58s, release 30m34s Linux runner time); if promotion reuse is still ineligible, preserve its next observation separately.

### Closure Gate

Archive the complete plan only in the signed release PR with external publication pending. Verify source epoch, notes, markers, pins and release contracts at the final release head.

### Post-Close Delivery

Verify both registries, Python 3.12–3.15 installations, provenance, attestations, annotated tag, immutable Release, receipt and issue comments. Close the empty milestone. Verify and align dev through the protected owner procedure, then check main/dev divergence 0/0.

### Handoff Notes

No external draft or release has been created. Use current PLANS.md and live Git/GitHub state for recovery.

## Recently Completed

- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](docs/engineering/execution_history/plans/2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](docs/engineering/execution_history/plans/2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](docs/engineering/execution_history/plans/2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](docs/engineering/execution_history/plans/2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](docs/engineering/execution_history/plans/2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](docs/engineering/execution_history/plans/2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
- [x] 2026-11-16: Completed Toolkit 0.15.0 — complete evidence, .NET and numeric DLP; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-0-complete-evidence-net-and-numeric-dlp.md).
