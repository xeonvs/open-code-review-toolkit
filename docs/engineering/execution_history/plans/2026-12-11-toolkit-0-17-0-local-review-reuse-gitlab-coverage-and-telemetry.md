# Execution Plans

## Active Plan: Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry

plan_schema_version: 2
Status: done
Last Updated: 2026-12-11
Release classification: release-required
Target release: 0.17.0

### Goal

Deliver the opt-in local repeat-review workflow and accurate GitLab delivery reports through stable publication. The release includes the maintainer's upstream qualification instruction correction.

### Plan Origin

plan_mode_approved

Approved 0.17.0 release plan, clarification on OCR release intake, and the 0.16 release sequence in docs/release.md. Start from protected dev at 83b0cba. Milestone v0.17.0 is number 34.

### Requested Scope

Track [#403](https://github.com/xeonvs/open-code-review-toolkit/issues/403), [#404](https://github.com/xeonvs/open-code-review-toolkit/issues/404), [#405](https://github.com/xeonvs/open-code-review-toolkit/issues/405), [#406](https://github.com/xeonvs/open-code-review-toolkit/issues/406), [#407](https://github.com/xeonvs/open-code-review-toolkit/issues/407) and [#408](https://github.com/xeonvs/open-code-review-toolkit/issues/408). Maintain continuity for the CI observation from #402. Include the documentation, agent instructions and backlog corrections in the product draft.

### Requirement Traceability

| Requirement | Acceptance | Evidence | Status |
| --- | --- | --- | --- |
| REQ-001 / #404 | Unrelated head edits preserve bounded base/head and target fact selection, multi-value projections and strict qualification. Real dependency changes remain detectable. | verified with real Git and qualified OCR | done |
| REQ-002 / #405 | First --reuse runs full; per-file decisions and origin survive head changes, merge, rename, interrupted attempts and removed reports. Successful intentional skips return zero. | verified with qualified OCR | done |
| REQ-003 / #405 | Existing strict group proof governs carry. Exact verified preview governs all new exclusions. Safe full fallback for unmatched patterns, commas, case collisions and byte overflow. | verified | done |
| REQ-004 / #403 | Document count-only preview changes, merge-base choices and new-commit review. Explain them separately from intentional skips and preserve exact native coverage. | documented and tested | done |
| REQ-005 / #406 | Show validated partial GitLab coverage next to the outcome. Count retained findings separately across collect/update/offline report in English/Russian HTML and stable aggregate JSON. | verified with installed distributions | done |
| REQ-006 / maintenance | Reconcile current guides, CLI, flow, evidence matrix, backlog BL-025 and agent routes. Improve OCR release intake to catch integration changes outside keyword-matched release notes. | reviewed and updated | done |
| REQ-008 / #407 | Verify draft coordinates and delivery counts for the configured GitLab bot, including missing inline and fallback readback. | current GitLab and controlled publication checked | done |
| REQ-009 / #408 | Distinguish evidence server availability, tool registration and skipped calls with closed diagnostics. Preserve the evidence admission rule and propagate a selective CI retry outcome. | four review/post exit-76 CLI scenarios and optional CI graph verified; retry policy is operator opt-in | done |
| REQ-007 / delivery | Pre-push plan fidelity, protected dev/main PRs, verified development and stable publication, issue/milestone receipts and dev alignment. Observe #402 across promotion and release. | repository work complete; publication and alignment assigned to Post-Close Delivery | done |

### Explicit Non-Goals

No new telemetry exporter, local result posting or approval authority, new OCR pin, related-MR runtime, pricing estimates for unobserved work or new model routing. Retire the deprecated aliases in the following release.

### Constraints

One engineer; ordinary native CLI execution. Self-review each logical slice. Keep release issues open until immutable readback. Full stateless review is the default. DLP, federated inputs, gitlink handling, qualified binary, output delivery and physical-worktree guards continue to apply.

### Inputs And Sources

[Release milestone and six issue acceptance cases](https://github.com/xeonvs/open-code-review-toolkit/milestone/34), current dev code, docs/local.md, docs/telemetry.md, docs/operations.md, docs/development.md, project principles, release and compatibility guides. OCR 1.14.11 is already recommended. Upstream #2107 supplies the fraction for partial review; #1999 and #2002 provide outcome and publication failure cases. #1293 overlaps existing language configuration. #264 shipped in 0.13.0; #265 closed planning.

### User Decisions And Answers

Exit zero when the selected local reuse work succeeds, even when everything is intentionally skipped. Report native work, skipped coverage and last actual run separately. Include both GitLab changes in one new issue. Include upstream qualification instruction improvements in the same draft. No delegation. Group logical commits and exercise two consecutive real self-reviews with --reuse on the toolkit, keeping the base and worktree fixed. Compare native work and retained run provenance.

### Completed Baseline State

Milestone 34 created and issues #403–406 assigned. The synthetic #404 reproduction changed 127 of 512 admitted dependency facts; repeating the original head restored them. Native preview experimentally handled escaped brackets but not escaped braces. The #406 producer/parser reproduction lost one retained finding while recording zero newly posted. The three existing telemetry/posting suites passed 133 tests. CI implementation #402 is already on dev. Its ready run passed 12 checks and confirmed the full 3.12–3.15 Linux matrix.

### Current Work Queue

Evidence admission covers REQ-001. Local review and its documentation cover REQ-002, REQ-003 and REQ-004. GitLab reporting, instructions and publication cover REQ-005, REQ-006 and REQ-008. Evidence rejection covers REQ-009. The repository delivery handoff covers REQ-007.

Steps 1–6 completed in #409. Step 7 separates protected promotion and release preparation from the external operations listed under Post-Close Delivery.

1. Stabilize evidence admission and projections; exercise record/byte caps, target cap, whole digest and real changes.
2. Integrate a single local reuse session. Bind immutable base and head path/blob/mode pairs, settings and checkout; save atomically under the existing lock. Review unfinished or changed files; carry only proven groups; report unproven skips with original run ID. Same-input native continuation is eligible. Old unverifiable state starts full.
3. Exercise terminal, Markdown and bounded JSON, zero fresh work, partial/retry on both heads, provenance across three runs, new/deleted paths, merge-base change and narrowing. Verify native partition before model dispatch. Preserve legacy flag warnings, full Analysis/diagram and stateless CI.
4. Implement #406 with separate posted/retained/suppressed counts, missing vs zero, historical data and current/legacy summaries; validate repeated update, anonymization and offline HTML/JSON.
5. Update current docs and qualification instructions. Trace upstream tag-to-tag integration paths and behavior to toolkit owners; assess full release notes and merged PRs even if titles lack GitLab/posting keywords. Correct stale BL-025 dependencies; leave conditional products inactive.
6. Reconcile this plan, live milestone, scope, complete range and observations before pushing. Run final security and own-tool checks. Push then open the draft against dev with the admitted diagram. Review draft and ready CI before promotion.
7. Promote dev to main, verify TestPyPI dev wheel/sdist, prepare signed release/v0.17.0 PR, next version 0.18.0, .release-metadata.json version 0.17.0 and issue IDs [403, 404, 405, 406, 407, 408], epoch, notes, pins, archived plan. Reference all six issues without closure keywords. Run focused release contracts and protected release workflow at the reviewed identities.

### Additional intake — evidence diagnostics and selective retry (#408)

1. Trace the upstream 1.14.11 startup and registration warnings and distinguish the builtin server and its evidence tools from unrelated integrations. Export only closed facts; incomplete stderr or unavailable receipt must preserve uncertainty.
2. Count initialize and tools/list separately from attempted/completed actions under the private receipt lock. Preserve the existing admission and publication rules for every outcome.
3. Carry the specific rejection through review, post and the GitLab job with a dedicated retry code. Check other rejection reasons, provider failures, no-handoff and successful runs.
4. Exercise the reported enriched-policy shape with optional test/static-analysis absent and an unrelated extra job. Their correlation with the rejection does not establish a cause. Document diagnostics, selective retry and the limits of historical telemetry.
5. Verify the four diagnostic outcomes, privacy, CLI exit handoff and release checks before opening the draft.

### Additional intake — GitLab draft delivery (#407)

The initial import (9fdc8fa, present in v0.1.0) already sent only new_line, counted a created inline draft immediately and accepted a successful publish response. In GitLab 17.11.7-ee a validation failure can return an unsaved note that the publish service discards with the draft. The incident reports 29 counted versus 25 visible. The four original positions and the specific reason for their disappearance are unknown.

On 2026-12-11 a disposable GitLab EE 19.6.3 project access token (confirmed bot account) reproduced the silent loss. A draft with only the new coordinate on an unchanged line was created and its individual publish succeeded, but its write marker was absent from the MR discussions. In the same MR three corrected drafts appeared on an added line, context inside a hunk and context outside it. The HTTP peer integration exercises fallback recovery and compares the MR, log, summary and parsed telemetry. The installed offline collector and renderer are tested separately. The 17.11 instance is outside routine patch maintenance and was not run. The temporary current instance, its volumes, image and credential were removed.

1. Resolve each proposed draft position against the reviewed MR diff version and original paths. Added lines use the new coordinate. Unchanged lines inside and outside hunks require the old and new coordinates, accounting for preceding insertions and deletions. Route unresolved positions to fallback.
2. Before reporting counts, approving or retiring earlier discussions, reconcile this run's published inline markers against the authenticated author and reviewed MR. On confirmed absence deliver fallback once. An incomplete read or ambiguous write must leave delivery unconfirmed and preserve the previous review.
3. Exercise added, context, outside-hunk, unresolvable and silently discarded cases through posting. Check actual visible discussions and fallback contents against the summary, job output and offline telemetry. Include readback failure and duplicate prevention.

### Locked Decisions

Rules/model/runtime/version/identity changes force a full local run. A changed base influences the per-file key; full base/evidence/preview qualification is still mandatory for proven carry. Old/invalid checkpoints do not authorize a skip. Files completed in a narrowed run do not acquire a new whole-range proof. Confirm exclusions even when none remain to review. Use measured model calls for cost comparisons; no fixed savings target. Public MR partial coverage uses completed plus native reused over selected with failed/waived included and excluded outside. Unknown historical observations stay unknown.

### Verification

Run the qualified native 17-file proof and a three-round mixed C#/TypeScript/shell review with a controlled provider. Compare expected changed/unfinished files with actual provider work, reports and original runs. Cover line-count edits, merges, paths, concurrent access, deleted report files, aliases, full fallback, corrupt state and interruption. Verify local-only metadata cannot enter posting. For #406 compare actual two-publication summaries and snapshot/report values and run existing posting failure tests. Verify Rules, DLP, incomplete findings and required auxiliary reads in final acceptance. Check dependency audit, Gitleaks, runtime quality, aggregate Codex Security diff and one full own-tool review with admitted diagram before first push.

### Latest Validation Results

On 2026-12-11, #409 merged the verified feature tree at 4c3309e into dev. All 12 required checks and both advisory macOS jobs passed. The CodeQL manifest-pattern alert was verified fixed. Protected promotion #410 merged the same tree into main at a7e0af4. Its four full Linux matrix jobs consumed 32m26s in aggregate; ready CI completed in 13m04s. The protected base still had the previous classifier. TestPyPI workflow 48780567182 verified the wheel, sdist and provenance for 0.17.0.dev165 after a transient Rekor HTTP 500 on the first signing attempt.

The intake instruction and upstream checklist at 28802d2 passed instruction-contract and the qualification suites. The collector regression `pytest -q tests/test_evidence_collectors.py -k bounded_dependency_selection_survives` passed both the 512-kind and 64-target cases at d9e890c.

Real self-reviews used the worktree implementation of the new CLI, with committed Git input and the same base (28802d2), worktree, Rules, gpt-6.2-sol and unlimited budget. The first review of 34c7aec completed four selected files and surfaced two findings. The next review of b8c8667 ran all five selected files. On 45f400d native OCR again ran a full review. Repeating from the completed 45f400d baseline at d9e890c reviewed two files and intentionally skipped fourteen with the original native run ID. No skipped file contributed a finding. Review feedback exposed unequal base/head byte admission and missing telemetry assertions.

For iterative reviews, keep diagrams disabled. Use one explicit full diagram run when the complete change is ready for human review. The controlled native checks in `tests/test_local_incremental.py -k 'test_native_diagram_and_analysis_seed or test_native_diagram_baseline_reuses'` exercised 17→0 and 17→2 fresh file reviews after disabling the diagram, and 0→17 on re-enabling it. Set OCR_FEDERATION_QUALIFY_BINARY for both diagram/reuse tests in test_local_incremental.py and OCR_GITLINK_QUALIFY_BINARY for the separate diagram tests in tests/diagrams/test_native.py to the checksum-qualified native asset. Native sequence and repair-sequence delivery in `tests/diagrams/test_native.py -k sequence` passed with OCR 1.14.11.

The maintained native proof fixture includes an unchanged 650-dependency manifest and verifies strict carry across an unrelated head edit. The mixed C#/TypeScript/shell series covers changed line counts, original run IDs across three rounds, deleted reports, merge-base choices and rename. An edited-head retry after a real native partial checks the two prior completed files that can be skipped. Installed wheel and sdist-derived telemetry checks cover retained, missing and explicit zero counts in both languages.

### Risks And Recovery

The full own-tool review of 83b0cba..4ede425 completed all 39 selected files.
The nine default test exclusions remain visible in the report. DLP passed.
The model submitted one admitted flowchart covering file reuse, evidence
admission and GitLab reporting. One auxiliary read named a nonexistent
collector module; the admission and projection implementations were checked
directly. The review produced 30 comments, including duplicate observations.
Follow-up commits test byte-bounded deltas and both installed report locales,
keep Git inventory offline, verify final native exclusions, protect local
history before dispatch and preserve native results at the JSON byte limit.
The changes committed in a2fef8c and 2c754d3 passed 134 checks with
`pytest -q tests/test_evidence_optional_bytes.py tests/test_telemetry_metrics.py tests/test_telemetry_publications.py tests/test_installed_policy_e2e.py -k 'not test_installed_policy or installed_telemetry_cli'`.

The first full quality run passed 7,004 tests, then missed the runtime coverage
floor with only one native test binary variable set. With both qualified assets the subsequent run passed 7,076 tests and all coverage floors before #407. Run final gates including #407 and #408. The Codex Security diff scan for 83b0cba..e73bde4 covered all 60 changed paths with zero reportable findings. The release 0.16 workaround also succeeded here: run the installed workbench CLI with an explicit Git executable and owning thread ID against a fresh local clone when the recorded target history conflicts. Read the resulting sealed report through the native scan interface.

The complete native review at 20a9b0d covered all 54 selected files with an admitted diagram and no native tool failures. A later review at f0d6867 completed 33 of 56 selected files before provider streaming failures. The release owner accepted the verified reuse evidence and ended additional model runs. Use the complete review's diagram with its revision identified, and verify subsequent repairs through focused tests, source review, the security scan and protected CI.

Keep the last delivered state until replacement is verified. For missing input identities or unsupported paths use a full run. For an unresolved strict finding keep incomplete status. Preserve existing source/test proof gates and signed release authorization. Use exact external state to resume publication. No prior release authorization substitutes for permission to force-update refs.

### Resume Point

No repository implementation remains. The four controlled review/post rejection scenarios and the installed collector's EN/RU reports passed. The complete native review and scoped follow-up results are recorded above.

### Plan Fidelity Check

The six issue acceptance rows, local diagram guidance and upstream qualification instructions were checked against the final feature diff, the published draft and protected feature CI.

### Reconciliation Check

The release metadata lists exactly the six issues in milestone 34. Promotion #410 contains the protected #409 and #402 trees. The promotion and release CI observations belong to #402.

### Closure Gate

This archive records the prepublication handoff. The signed release PR owns stable and next-version markers, deterministic source epoch, the example toolkit pin and the generated Towncrier notes.

### Post-Close Delivery

Stable publication is outside the closed repository plan. The protected release PR checks and squash authorize it. The release workflow must verify both registries, Python 3.12–3.15 installations, provenance, attestations, annotated tag, immutable Release, receipt and issue comments. The maintainer then closes the empty milestone, aligns dev using its authorized lease and verifies main/dev divergence of 0/0.

### Handoff Notes

No in-scope repository implementation remains. External receipts are the authority for publication and issue closure.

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
