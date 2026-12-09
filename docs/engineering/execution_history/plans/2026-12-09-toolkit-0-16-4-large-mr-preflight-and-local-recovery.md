# Execution Plans

## Active Plan: Toolkit 0.16.4 — large MR preflight and local recovery

plan_schema_version: 2
Status: done
Release classification: release-required
Target release: 0.16.4
Last Updated: 2026-12-09

### Goal

Complete a large eligible MR review with bounded preparation, preserve useful diagnostics on rejected ranges, and support reliable local recovery through the installed OCR executable on macOS.

### Plan Origin

plan_mode_approved

### Requested Scope

Deliver Toolkit 0.16.4 through the existing contributor-retest and product PRs. Verify the hosted retest bundle and public development distributions before preparing the signed release PR.

### Requirement Traceability

| Requirement | Outcome | Work | Status |
| --- | --- | --- | --- |
| REQ-001 | GitLab receipt and exact within-run duplicates | WQ-01 | done |
| REQ-002 | Protected dev retest and clean installation | WQ-02 | done |
| REQ-003 | Large-range projection, redaction and bounded GitLab budget status | WQ-03 | done |
| REQ-004 | Separate local recovery modes and constrained Darwin launch | WQ-03 | done |
| REQ-005 | Qualify OCR 1.14.10 and test provider retry behavior | WQ-03 | done |
| REQ-006 | Protected promotion, development publication and signed release preparation | WQ-04 | done |

### Explicit Non-Goals

Cross-push discussion reconciliation remains tracked in #385. The previously closed CI and provider retry decisions in #364 and #375 stand.

### Constraints

Use one agent and the installed OCR path for local Mac reviews. Keep bounded resource use, exact image identity, private diagnostics and protected branch checks.

### Inputs And Sources

The accepted release plan, [#382](https://github.com/xeonvs/open-code-review-toolkit/issues/382), [#385](https://github.com/xeonvs/open-code-review-toolkit/issues/385), [#388](https://github.com/xeonvs/open-code-review-toolkit/issues/388), [#390](https://github.com/xeonvs/open-code-review-toolkit/issues/390), [#392](https://github.com/xeonvs/open-code-review-toolkit/issues/392), [#393](https://github.com/xeonvs/open-code-review-toolkit/issues/393), and the upstream [OCR 1.14.10 release](https://github.com/alibaba/open-code-review/releases/tag/v1.14.10).

### User Decisions And Answers

Merge the retest PR first, include the protected Mac launch and credit the external contributor. Stop before stable publication for separate authorization.

### Completed Baseline State

[#386](https://github.com/xeonvs/open-code-review-toolkit/pull/386) merged into `dev`.

- [x] [#385](https://github.com/xeonvs/open-code-review-toolkit/issues/385): collapse exact duplicates within a single GitLab publication before the posting cap. Preserve distinct findings on one line and the original findings for approval. Verify inline writes and publication limits on synthetic results. Cross-push reconciliation remains open.
- [x] [#382](https://github.com/xeonvs/open-code-review-toolkit/issues/382): verified the receipt fix on a Git-backed review and merged [#383](https://github.com/xeonvs/open-code-review-toolkit/pull/383) into `dev`.
- [x] The contributor [verified the development wheel in GitLab](https://github.com/xeonvs/open-code-review-toolkit/issues/382#issuecomment-7513601553) with the original OCR and DLP settings. Exit 0, receipt accepted and draft findings posted. The contributor fragment credits @zulufoxtrot for #383.
- [x] [#390](https://github.com/xeonvs/open-code-review-toolkit/issues/390): diagnose checkout mismatch before full review, preserve checkout-bound state, and verify recovery at the reviewed HEAD.
- [x] Protect local recovery on macOS 14.4+ with an Apple launch requirement for the exact recovery-qualified OCR asset. Use its installed path for preview, native resume and model requests. Verify a working launch and rejection of a substituted image before it produces output. The release includes the Darwin-only Cocoa binding and packaged launch requirements.
- [x] Keep `--continue-local` for the same immutable range and native session. Keep `--incremental` for revalidating individual groups across commits and for partial checkpoints with verified dependencies. Each mode retains its own qualification.
### Current Work Queue

- [x] WQ-01 Preserve merged contributor, dependency and deduplication changes. REQ-001.
- [x] WQ-02 Exercise the hosted retest bundle once on protected main. REQ-002.
- [x] WQ-03 Implement and exercise the product and native qualification changes. REQ-003, REQ-004, REQ-005.
- [x] WQ-04 Promote the reviewed tree, verify TestPyPI and prepare the signed release PR. REQ-006.

### Locked Decisions

The published GitLab example retains the shipped toolkit/OCR pair until the release PR. GitHub Actions uses verified platform assets. The Darwin qualification runner is isolated from the developer host.

### Verification

#### Approved implementation and release sequence

Record verification once for each tree, policy and environment. Before commit and push compare this plan with the accepted issue scope, acceptance cases, merge order and publication boundary.

1. Preserve merged work. #384 documents post-release ancestry alignment; #387 brings filelock 4.3.0. #382/#383 has the contributor's successful GitLab verification; check one contributor credit each in the generated changelog and release body. #385/#386 covers only identical findings in one run and retains distinct same-line findings. Leave cross-push reconciliation open. Earlier #364 and #375 decisions stand.
2. Assign #388, #389, #392 and #393 to v0.16.4. Use the existing #389 and #391 drafts. Review #389's read-only protected-dev retest bundle, preserving its clean installation, branch selection and modified-requirements rejection evidence. Verify ready checks and merge it first. Synchronize dev into #391 and retain both plans. The first hosted manual bundle test requires the workflow on protected main.
3. For #392 profile a small control and a synthetic immutable Git range of about 750 files and 11.8 MB, including a large excluded file. Compare small and CI-sized synthetic environments on fixed revisions. Measure Git projection, evidence collection, serialization, MCP preparation, peak memory and secret snapshot calls. The reported 240 and 509 seconds are the author's GitLab measurements.
4. Qualify immutable Git projection before evidence collection, GitLab enrichment and MCP startup. Reuse the projection and preserve subsequent identity checks. Rejected ranges must invoke no collector, MCP or OCR. Emit a closed safe cause in CI and private diagnostics and preserve the previous MR result.
5. Stream patch fingerprints against the verified Git inventory with bounded memory, time, total work and file count. Document limits. Verify fingerprint bytes and counts for CRLF, missing final LF, rename, binary, gitlink and excluded paths. Exercise 8,000,000 bytes and both neighbors, long lines and failed Git. The 11.8 MB range must reach OCR with correct coverage.
6. Build one secret snapshot per operation on a fixed environment; propagate it through collection, serialization and summary. A new operation observes a changed environment. Prove equivalent sanitized output and absence of synthetic secrets across supported representations. Optimize additional serialization only on profile evidence. Repeat local and synthetic GitLab entry points, publish anonymized before/after results in #392, and demonstrate early rejection and reduced preparation with unchanged evidence.
7. For #391 verify interruption during signal handler installation, leader exit before process group discovery and numeric group reuse. Address confirmed cases; verify signal restoration, child cleanup and unrelated group survival. Required recovery CI must fail when either continuation or incremental qualification disappears. Use the installed OCR path for real local execution. The Mac gate on ee7f61a passed 6,996 tests, 364 subtests, 12 skipped, coverage 90.17%. Recheck four earlier Linux failures (workflow contract and three deadline/cleanup tests) on the current tree.
8. For #393 retain Linux run 48330175763 against baseline 1.14.9: seven native handoffs; continuation reused 3/17, incremental 15/17. Exercise 1.14.10 empty-tool rounds with a simulator, bounded requests, completed findings, partial coverage and approval decision. Compare upstream GitLab publication with toolkit post. Verify official Darwin arm64 asset, signature and supported recovery on an isolated runner. Promote manifest, preflight, installer, examples and docs only after acceptance; otherwise ship toolkit with 1.14.9 and document the outstanding criterion in #393.
9. After each logical fix run focused checks and local incremental review. Review the final range and changed Git, secret-handling and Darwin trust boundaries before ready. Verify protected checks on the reviewed heads. Merge #391, reconcile main..dev, and promote protected dev to main. Verify TestPyPI dev SHA, distributions, provenance and installation. Dispatch #389 once on main and install the exact dev bundle using its instructions.
10. Prepare signed Release v0.16.4; verify metadata, pins, release notes, contributor credit and protected checks. Stop before squash merge for separate stable publication authorization. After authorization verify tag, PyPI wheel/sdist and attestations, immutable GitHub Release and receipt. Close completed issues, retaining cross-push #385 and any remaining #393 criterion. Apply #384 with audited branch protections, verify main...dev at 0/0 and remove merged temporary branches and task worktrees.

### Latest Validation Results

2026-12-09. #389 merged at b667e16 after all required checks passed. Both advisory macOS jobs expired without acquiring a runner. #392 passed the synthetic GitLab full review with an 11.8 MB patch, early rejection before collection/MCP/OCR, and actual local OCR review with a large excluded path. On a fixed 750-file, 11,800,931-byte range with 300 synthetic variables, collection/serialization/MCP summary fell from 4.646/1.984/1.966 seconds to 0.506/0.156/0.127 seconds. Each operation built one snapshot versus 13,500/6,000/6,000. The 1,500-record serialized result was byte-identical. Git qualification took 0.415 s; previously the 8 MB failure took 0.183 s. Process peak RSS was 49,217,536 vs 62,160,896 bytes. The one-file control produced identical evidence at both environment sizes. Incremental review found three issues; fixed mixed-range limit reporting, native path rebinding and eager secret snapshot construction. Real Darwin continuation and incremental recovery passed, and the four prior Linux failures passed on the updated source. OCR 1.14.10 passed its Linux qualification and five native Darwin recovery cases on the isolated macOS runner. Empty-tool control produced exactly three empty rounds, one retained finding, partial coverage and blocked approval. Preserve evidence and referenced workflow artifacts until their acceptance checks are complete.

#### On-demand contributor retests

- [x] [#388](https://github.com/xeonvs/open-code-review-toolkit/issues/388): [manual bundle](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48355608044) built by protected main from dev commit `7b769e9b4a488e768dbf49d870357a7b6c34e7d2`. The downloaded artifact matched GitHub's SHA-256. Every file passed its checksum. Installation in a clean Linux environment with the supplied hash-locked requirements passed pip check and reported `0.17.0.dev394+g7b769e9b4a488e768dbf49d870357a7b6c34e7d2`.

The earlier hosted macOS 26.7.2 check exposed a missing host enforcement gate. The approved fix checks AMFI policy and a bounded control before native handoff. On the final implementation head the five local recovery cases passed on the enforcing Mac. The hosted runner passed the refusal contract in [macOS validation](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48350463508/job/148469613194). Both [implementation #391](https://github.com/xeonvs/open-code-review-toolkit/pull/391) and [promotion #394](https://github.com/xeonvs/open-code-review-toolkit/pull/394) passed all 12 required checks. Their merged trees match. The [TestPyPI development workflow](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48354993265) verified the provenance, published bytes and installed wheel and sdist for `0.17.0.dev161` from protected main `0abf6d7`. Generated stable notes and changelog each credit @zulufoxtrot once for #383.

### Risks And Recovery

A rejected preflight must preserve the previous review. On macOS an unqualified image cannot use native recovery. Require clean checks at the current base and head before promotion.

### Resume Point

No in-scope repository work remains.

### Plan Fidelity Check

The ten approved steps above retain the original acceptance data, separate hosted and local boundaries, merge order and publication gate.

### Reconciliation Check

The signed release preparation uses the promoted tree, the qualified OCR 1.14.10 example pin, and receipt-backed issue metadata for #382, #388, #390, #392 and #393. Cross-push reconciliation remains open in #385.

### Closure Gate

The reviewed implementation and verified development distributions are on protected main and TestPyPI. This archive records the prepublication handoff. Stable authorization and external reconciliation remain pending.

### Post-Close Delivery

Explicit authorization, protected release-PR squash, stable publication and external receipt verification are outside the closed repository plan. Verify the annotated tag, attestations, immutable GitHub Release, issue receipts and post-publication alignment of main and dev.

### Handoff Notes

No further in-scope repository work remains. The owner retains stable authorization.

## Recently Completed

- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](docs/engineering/execution_history/plans/2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](docs/engineering/execution_history/plans/2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](docs/engineering/execution_history/plans/2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](docs/engineering/execution_history/plans/2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
- [x] 2026-11-16: Completed Toolkit 0.15.0 — complete evidence, .NET and numeric DLP; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-0-complete-evidence-net-and-numeric-dlp.md).
- [x] 2026-11-12: Completed Toolkit 0.14.8 — OCR 1.13.8, provider HTTP and first integration; [full archived plan](docs/engineering/execution_history/plans/2026-11-12-toolkit-0-14-8-ocr-1-13-8-provider-http-and-first-integration.md).
- [x] 2026-11-10: Completed Toolkit 0.14.7 — OCR 1.13.7, recoverable diagrams and private diagnostics; [full archived plan](docs/engineering/execution_history/plans/2026-11-10-toolkit-0-14-7-ocr-1-13-7-recoverable-diagrams-and-private-diagnostics.md).
