# Execution Plans

## Active Plan: Toolkit 0.16.3 — resilient incremental reviews and OCR qualification

plan_schema_version: 2
Status: done
Release classification: release-required
Target release: 0.16.3
Next development marker: 0.17.0
Last Updated: 2026-12-04

### Goal

Reduce repeated model work on large or interrupted local reviews. Show which groups were saved, why other groups need a fresh review and the measured model requests avoided. Qualify upstream OCR releases through 1.14.9. The starting recommendation was 1.14.6.

### Plan Origin

plan_mode_approved

### Requested Scope

Open one draft implementation PR to dev. Include the released main history in its branch, starting from the current protected dev. Before adding this plan, compare the synchronized tree with the 0.16.2 tag. Preserve ancestry when merging the draft into dev and verify the released main is an ancestor afterward. Include ordinary links to #373–378 and the ongoing #364 in the initial body. Assign the implementation PR and #373–378 to v0.16.3. Keep #364 on its existing milestone unless its remaining acceptance criteria are taken into this release. Use comments for status until ready.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-001 | Signed synchronized plan, ancestry-preserving implementation PR and milestone | WQ-01 | done |
| REQ-002 | Diagram bootstrap preserves independently provable file inputs | WQ-02 | done |
| REQ-003 | Bound large trace observation and report specific proof failures | WQ-03 | done |
| REQ-004 | Safely retain completed groups after provider failure | WQ-04 | done |
| REQ-005 | Distinguish spending-limit 429 from temporary rate limiting and verify actual retries | WQ-04 | done |
| REQ-006 | Diagnose the shared candidate failure and evaluate three adjacent releases | WQ-05 | done |
| REQ-007 | Reconcile CI resource usage and clean up obsolete repository resources | WQ-06 | done |
| REQ-008 | Self-review each change, verify the integrated series and protected release | WQ-07 | done |

### Explicit Non-Goals

Stable publication has a separate authorization boundary. Private material stays out of issues, commits, fixtures and diagnostic output. The site repository has a separate owner and lifecycle. No disposable hosted test repository is required for CI experimentation.

### Constraints

Use the installed primary OCR executable for local Mac review, with version and integrity verification. Candidate Linux executables run in isolation. Keep existing private-state, resource, source-identity, DLP, evidence and publication protections. Reuse earlier checks only for matching tree, policy and environment. Preserve a usable previous complete baseline across interruption or a failed write.

### Inputs And Sources

- Incremental review reports: [diagram #373](https://github.com/xeonvs/open-code-review-toolkit/issues/373), [trace #374](https://github.com/xeonvs/open-code-review-toolkit/issues/374), [interruption and limits #375](https://github.com/xeonvs/open-code-review-toolkit/issues/375).
- Qualification issues [#376](https://github.com/xeonvs/open-code-review-toolkit/issues/376), [#377](https://github.com/xeonvs/open-code-review-toolkit/issues/377), [#378](https://github.com/xeonvs/open-code-review-toolkit/issues/378) and the [failed chain](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/47307927513).
- [Upstream 1.14.7](https://github.com/alibaba/open-code-review/releases/tag/v1.14.7), [1.14.8](https://github.com/alibaba/open-code-review/releases/tag/v1.14.8), [1.14.9](https://github.com/alibaba/open-code-review/releases/tag/v1.14.9), the support manifest, compatibility, development, local review and release guides.
- [CI workload and acceptance #364](https://github.com/xeonvs/open-code-review-toolkit/issues/364), previous release measurements and [Actions storage accounting](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

### User Decisions And Answers

Deliver as a compatible patch release. Use one working PR, separate protected promotion and a signed release PR. Parallelize independent implementation. Keep the existing primary binary path on developer Macs. Operational cleanup covers obsolete artifacts, logs, caches and a redundant private workspace while preserving its parent draft record. Private identifiers and contents stay out of public release material.

### Completed Baseline State

Main points at released 0.16.2. The common ancestor of main and dev precedes the last promotion. The published release tree differs from dev in 13 release files. The last qualification run reached native-handoffs and reported process-exit for all three candidates after discovery. Four qualification artifacts were uploaded. This identifies the failed phase only. Before cleanup the main repository reported six artifacts (2.47 MiB) and seven caches (282 MiB). Account-wide billing was unavailable to the current credential.

### Current Work Queue

| Item | Work and exit evidence | Requirements | Status |
| --- | --- | --- | --- |
| WQ-01 | Compare synchronized tree to tag, review plan against approval before first commit and before push, open linked draft and apply milestone. | REQ-001 | done |
| WQ-02 | Reserve diagram-specific guidance space and render a shared byte-identical file navigation portion. Decide equivalence from bytes OCR actually saw. | REQ-002 | done |
| WQ-03 | Reproduce the 32,000,000-byte source cap. Separate diagnostic copy and dependency observation bounds, stream records and check identity, ordering, completion and stable source. | REQ-003 | done |
| WQ-04 | Persist fully proven complete groups to a separate private, atomic checkpoint after a confirmed provider failure. Preserve incomplete report, prior complete baseline, dependencies and findings. Classify spending and rate limiting in toolkit diagnostics, and measure retries owned by the native SDK. Native suppression remains tracked in #375. | REQ-004, REQ-005 | done |
| WQ-05 | Compare control 1.14.6 and first failing candidate in the same environment, identify the exact handoff and safe failure class. Classify each upstream change against real toolkit consumers; requalify the bounded chain. | REQ-006 | done |
| WQ-06 | Use observed draft, ready, promotion and release events to compare CI with 0.16.2. Dry-run cleanup, preserve evidence and report actual storage changes. | REQ-007 | done |
| WQ-07 | Check each logical change and the final range, run the common synthetic series, promote through dev/main, verify TestPyPI and prepare signed stable PR. | REQ-008 | done |

### Locked Decisions

- A clipped overview cannot establish reuse unless the file-review input is equivalent. Incomplete, unavailable, malformed and resource-limited trace sources cannot confer unproven reuse. Record the original large-run truncation as probable until comparable evidence confirms it.
- A partial checkpoint never changes report completeness. An uncertain provider body or a reset timestamp alone cannot establish a spending limit. Show only a validated reset time. If native retries cannot be controlled, leave that criterion open and identify its upstream owner.
- Promote a candidate only after all applicable native and consumer contracts are qualified. Keep the last proven recommendation and unresolved candidate issues if required. New upstream interfaces alone do not add product scope.
- For #364 keep required triggers unless actual evidence covers metadata edits on failed/pending checks, base changes and forks. Keep the issue open where proof is unavailable.

### Verification

1. For #373 compare short, just-below/above clipping, multibyte and large inputs. On repeat, reuse independent groups, refresh diagram-dependent work and invalidate a changed visible dependency.
2. For #374 exercise the exact source boundary and just above, oversized record, interrupted stream, foreign session and file replacement during observation. A valid large source yields group-specific decisions. Capture elapsed time, peak memory and retained diagnostic size; distinguish limit, unavailable and corrupt outcomes.
3. For #375 interrupt a synthetic provider after several groups. Inspect the work actually submitted on restart, verify a known finding survives, and refresh unfinished groups and any changed dependency. Cover legacy state, corrupt state, interrupted writes, a restart between writing a newer complete baseline and removing its superseded checkpoint, and a result proving zero complete groups. Count real HTTP requests for spending-limit, temporary 429 with Retry-After, ambiguous response and malformed reset time, through process exit.
4. Use one comparable corpus and settings for baseline, unchanged repeat, controlled failure, recovery and dependency mutation. Record group counts, actual model requests and available token counters. Mark unavailable counters explicitly. The issue's production token observations are motivation rather than acceptance targets.
5. For 1.14.7 evaluate Analysis in partial clones with a required object missing; observe zero promisor contacts and a safe incomplete or skipped outcome under local-read policy. Check signature output in commit context, and expanded raw capture. Classify Antigravity separately. For 1.14.8 compare native zero-match search mode, directory versus missing-file reads and Analysis headings. Verify replay or safe fresh review for unfamiliar output. For 1.14.9 inspect context budgeting on tool-less retries, narrower Analysis reads, provider catalog/model refresh and binary detection against actual consumers.
6. Rerun through v1.14.9, update existing per-tag issues and compare individual artifacts with aggregate assessment. Coordinate manifest, preflight, recommendation and installer pins for proven versions. Report only closed diagnostic identifiers externally.
7. For #364 compare full matrices on the same tested tree, allocated runner time, time to last required status and advisory macOS queue separately. Avoid duplicate full validation for equivalent verified inputs. Reconcile plan, final diff, issue evidence and remaining open criteria before promotion.

### Latest Validation Results

On 2026-12-04 the signed synchronization commit `bcad968` and tag `v0.16.2` have the same tree `1eafff5148120bdffeb66d6624b2069040e0d3fe`. [Implementation #379](https://github.com/xeonvs/open-code-review-toolkit/pull/379) started as a draft and shared the milestone with #373–378. Its first draft CI used 27 allocated job-seconds and ran no full matrix. The protected dev merge `ff64159` preserves released main and implementation tip `ef6badc` in its ancestry and has exact reviewed tree `c11dd910ac77075ba6f684f09405180f6d549be2`. GitHub displayed 58 commits on [promotion #380](https://github.com/xeonvs/open-code-review-toolkit/pull/380), including historic dev commits outside main's squash history. The verified 65-file diff starts at v0.16.2.

Cleanup removed five old cache entries (239,784,511 bytes), a superseded PR distribution artifact (1,286,042 bytes), and logs for five completed release-branch validation runs while preserving their run records. External readback showed two caches totaling 56,076,470 bytes and five artifacts totaling 1,306,920 bytes, including the stable recovery distribution and all four qualification artifacts. The private duplicate PR was reconciled and closed. Repository deletion remains an independent operator step requiring provider permissions; the draft parent record is preserved.

A comparable installed-OCR series with one synthetic 17-file corpus measured 53 cold file-only requests. The same-head repeat after a 55-request diagram baseline sent three requests and carried 16 files. Following seven completed files and ten provider failures, recovery sent 31 requests and carried seven. A dependency mutation sent five requests and carried 14. All successful runs retained 17 expected findings. Request reductions against their matching cold controls were 50, 22 and 48. Tokens in this controlled model were synthetic; see #375 for the per-phase table. The spending-limit response produced six sends with no provider retry directive and one send when explicitly terminal. Native retry suppression remains open in #375.

Three isolated Linux qualifications completed with compatible human-review-required results. In the controlled reproduction, the 1.14.6 control accepted the gitlink handoff. On 1.14.7 its ordinary coverage check rejected Git-ignored rows omitted from the native manifest. After that handoff was corrected, the immutable missing-file check exposed a second diagnostic-format difference on 1.14.8 and 1.14.9. See [the control and candidate comparison](https://github.com/xeonvs/open-code-review-toolkit/issues/376#issuecomment-7408555110). Missing-object partial-clone Analysis contacted no promisor and the control demonstrated an observable transport. Official Linux OCR 1.14.9 also passed diagram, large trace, interrupted group and provider-retry controls. The [protected retained-window qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/47323340583) repeated all three candidates on promoted main. The aggregate passed and the canonical issue for each tag records its compatible result. The release PR pairs the 1.14.9 Linux amd64 executable checksum with toolkit 0.16.3. Qualified macOS arm64 incremental review remains available on the measured 1.14.6 executable.

Scoped self-review identified corrections in checkpoint readback, trace retention, provider error classification and the native selection receipt. A rejected trace group now releases its retained evidence capacity for independent groups. A missing native manifest item requires its own preview evidence and the measured executable identity before it can count as excluded. Native binary searches were checked on the installed 1.14.6 macOS asset and isolated Linux 1.14.7–1.14.9 assets. Their search responses exclude binary content in the same cases as incremental replay.

On a 37,805,972-byte synthetic trace, the observer validated 18 records in 0.054 seconds, with peak process RSS of 53,837,824 bytes. The separately bounded diagnostic exporter retained 18,902,801 bytes. The original trace was unavailable. [Large-trace measurement and limits](https://github.com/xeonvs/open-code-review-toolkit/issues/374#issuecomment-7408126955).

End-to-exit HTTP tests on the installed 1.14.6 macOS asset and isolated 1.14.9 Linux asset counted two requests for a temporary 429 with standard Retry-After, six for an ambiguous 429 and six for an explicit spending limit with a malformed reset. The last case omitted the reset time. A provider-supplied negative retry directive reduced the count to one. The native SDK owns the other five retry attempts.

Two defensive scans covered the 61-file range through `46e1592` and the 35-file correction through `0a5768f`. Both returned zero reportable findings. The aggregate functional review completed all 61 selected files. The scoped correction review completed all 25 selected files. The final repairs addressed receipt readback, qualification controls and durable checkpoint replacement. A separate exact-tree check exercised the rendered GitLab message, all ten replacement failure/success cases, current and historical receipt behavior, and diagnostic revision binding. The clean full local gate on `ef6badc` passed 6,869 tests and 364 subtests, skipped 117 tests and measured 89.44% total coverage against an 88% floor. GitLab posting coverage was 87% against its 85% floor.

The protected promotion squash `bf19f70e368c6f100be1f1124824ea6dd825f99e` has the same tree as the dev merge and reviewed head. Both PRs passed all 12 required contexts from their configured apps. For the previous 0.16.2 release PR #372, CI allocated 52m46s and required results took 11m06s. Advisory macOS 3.12 queued for 5m05s. Workloads differ across releases. Ready CI allocated 59m26s on #379 and 33m05s on #380. The promotion omitted both advisory macOS jobs. The required results arrived in 12m37s and 9m35s respectively. On the draft, a body edit while lightweight checks were pending started another lightweight cohort on the same merge tree. The first used 35 runner-seconds and its replacement used 42 across workflows. Failed ready checks, same-head retargeting and fork behavior remain open in [#364](https://github.com/xeonvs/open-code-review-toolkit/issues/364#issuecomment-7409820177).

The [development publishing workflow](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/47323280906) verified registry hashes, provenance and installations of the wheel and sdist for [0.17.0.dev159 on TestPyPI](https://test.pypi.org/project/open-code-review-toolkit/0.17.0.dev159/). Both distributions came from promoted main `bf19f70`.

### Risks And Recovery

Take storage inventory before executing cleanup. Use the cleaner for dry-run inventory, preserve bounded qualification artifacts before expiry, and delete only previously reviewed object IDs. For log-only cleanup use the logs endpoint. Reserve current qualification and release recovery evidence, immutable Releases, and run metadata referenced by issues or receipts. Remove only obsolete duplicate artifacts, unused caches and old completed-run logs. Reread counts and bytes afterward; GitHub accounts for cache storage separately and excludes build logs from artifact storage quota. For private workspace cleanup check every branch for unique work, verify the shipped fix, then close the duplicate private PR. Remove only the redundant workspace if the draft record can be preserved; stop that operation if permissions or provider coupling prevent this. Maintain sensitive identities solely outside the public tree.

### Resume Point

No repository implementation remains. Protected promotion is complete. The annotated tag and stable delivery require explicit authorization for the release PR. Native retry suppression remains tracked in #375, additional hosted CI cases in #364, and deletion of the redundant private workspace requires provider permissions.

### Plan Fidelity Check

Checked the five approved sections before the initial commit and push, and reconciled them against the final implementation, measurements, cleanup receipts and publication boundary.

### Reconciliation Check

The protected implementation and promotion agree on the source tree. Release metadata lists #373, #374 and #376–378 for receipt-backed closure. The measured provider behavior and uncertain CI events leave #375 and #364 open. Local and hosted verification, issue links and asset-specific qualifications are recorded above.

### Closure Gate

The reviewed source is on protected main and the installed development distributions passed TestPyPI readback. This prepublication snapshot belongs to the signed release PR. Stable authorization, publication and external reconciliation remain pending.

### Post-Close Delivery

Protected release-PR checks, signed squash merge and stable publication are outside the closed repository plan. Upon authorization verify the annotated tag, wheel and sdist on both registries, provenance, immutable GitHub Release and receipt. Close only issues whose acceptance criteria passed, remove merged temporary branches/worktrees and verify main and dev remain as the two permanent branches.

### Handoff Notes

No in-scope work remains. Keep public evidence synthetic or aggregated. Use comments for intermediate PR status. Preserve current qualification artifacts until diagnostic and replacement evidence is available.

## Recently Completed

- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
- [x] 2026-11-16: Completed Toolkit 0.15.0 — complete evidence, .NET and numeric DLP; [full archived plan](2026-11-16-toolkit-0-15-0-complete-evidence-net-and-numeric-dlp.md).
- [x] 2026-11-12: Completed Toolkit 0.14.8 — OCR 1.13.8, provider HTTP and first integration; [full archived plan](2026-11-12-toolkit-0-14-8-ocr-1-13-8-provider-http-and-first-integration.md).
- [x] 2026-11-10: Completed Toolkit 0.14.7 — OCR 1.13.7, recoverable diagrams and private diagnostics; [full archived plan](2026-11-10-toolkit-0-14-7-ocr-1-13-7-recoverable-diagrams-and-private-diagnostics.md).
- [x] 2026-11-06: Completed Internal engineering cycle corrections; [full archived plan](2026-11-06-internal-engineering-cycle-corrections.md).
- [x] 2026-11-06: Completed Toolkit 0.14.6 — OCR 1.13.6, DLP precision and efficient delivery; [full archived plan](2026-11-06-toolkit-0-14-6-ocr-1-13-6-dlp-precision-and-efficient-delivery.md).
