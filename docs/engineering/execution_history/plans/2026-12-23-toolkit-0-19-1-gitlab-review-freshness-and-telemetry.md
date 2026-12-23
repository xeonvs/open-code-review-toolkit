# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.19.1 — GitLab review freshness and telemetry

Status: done
Owner: root
Last Updated: 2026-12-23
Release classification: release-required
Target release: 0.19.1

### Goal

Stop spending on obsolete GitLab reviews, allow selective recovery and explain costs and finding quality. Deliver the approved patch through stable publication.

### Plan Origin

plan_mode_approved

### Requested Scope

Deliver all three parts of #471, the rating and severity views in #472 and qualified OCR 1.15.1. The owner approved full accelerated publication including protected promotion and guarded alignment.

### Requirement Traceability

| Requirement | Outcome | Queue | State |
| --- | --- | --- | --- |
| REQ-001 | qualify the new recommendation without dropping 1.15.0. | WQ-01 | done |
| REQ-002 | supervise GitLab review and Analysis, distinguish retryable refusals. | WQ-02 | done |
| REQ-003 | report refused usage and aggregate verified job traces. | WQ-03 | done |
| REQ-004 | collect and present partial and disputed verdicts. | WQ-04 | done |
| REQ-005 | validate integrated behavior and deliver 0.19.1. | WQ-05 | done |
| REQ-006 | incorporate release-related website drafts and production checks into every full release. | WQ-06 | done |
| REQ-007 | retire the superseded 0.18.5 branch and clean up temporary and obsolete artifacts after delivery. | WQ-07 | done |

### Explicit Non-Goals

No automatic retry loop, relaxed publication checks, new local provider reads, inferred token totals, stored voter identities, arbitrary partial credit or forced historical migration.

### Constraints

Preserve authorization, private cleanup and existing approval rules. Keep independent required checks and reuse only qualified identical inputs. No scope reduction on failed acceptance.

### Inputs And Sources

GitHub #471 and #472, upstream v1.15.0 to v1.15.1 comparison, docs/compatibility.md, docs/telemetry.md, docs/review-decision-flow.md and docs/release.md.

### User Decisions And Answers

Default to 60 seconds with override and disable. Keep the 1.15.0 floor and promote 1.15.1 after proof. Include both issues in one stable release. The sample of six refused reviews measured 21 of 40 minutes after drift, not measured token savings.

### Completed Baseline State

Stable v0.19.0, main and dev agree at ebb4eadb. No open PR or matching milestone at intake. Stable and proposed rejected_before both 1.15.0, so choose patch 0.19.1.

### Current Work Queue

- WQ-01 `done` — REQ-001 establish release intake and qualify assets, flags, limits, search, telemetry, handoffs and examples.
- WQ-02 `done` — REQ-002 implement lifecycle supervision and pre-write retry classification.
- WQ-03 `done` — REQ-003 thread closed reason and known consumption through logs and offline reporting.
- WQ-04 `done` — REQ-004 extend observations, metrics and localized reports.
- WQ-05 `done` — REQ-005 review the combined range, qualify installed builds and hand off stable publication.
- WQ-06 `done` — REQ-006 document the recurring website rule and check draft inventory at handoff.
- WQ-07 `done` — REQ-007 verify branch retirement, identify disposable test environments and review Actions retention.

### Locked Decisions

Read bounded GitLab snapshots during execution. Unavailable reads continue. Stop the process tree on proven drift or terminal MR. Final checks remain authoritative. Only isolated same-target SHA movement before any attempted write or label reservation can use a distinct exit through review, OCR_EXIT_CODE and post. Document a single opt-in GitLab retry.

Emit a single safe reason and usage line or explicit unknown. Collect with --job-timings without raw traces or double counting. Keep retry attempts distinct.

Count each non-bot account once. Both thumbs on one account mean partial unless any down-only vote disagrees. Up-only and down-only together are disputed. Unanimous single directions mean confirmed or wrong. Count accepted risk as confirmed. Store only an optional bounded intersection, preserve legacy JSON and include historical mixed in rated denominators alone with lower-bound labels. Explain reader-first upgrade and rollback copy.

### Verification

The approved acceptance cases apply to both OCR patches for #471. Each enabled poll normally uses three to five GETs. Prove unchanged results and codes without drift, no periodic calls when disabled, and continued work on uncertain reads. Check retargeting, close and merge separately. Special retry must exclude 1, 2, 75 and 76 and native collisions. Exercise a new job ID with a fresh target and stable publication, with the extra model cost explicitly opted into. Never print paths, names, hashes or findings in spend records.

For #472 preserve positive_rating, rated_coverage and ratings.mixed. Add fractions for fully confirmed, at least partly confirmed (including fully confirmed), and disputed among all rated findings. The old 9/10 clear ratio is not the 9/13 full share. Empty denominators are unavailable. Sum severity totals including unknown and preserve project and weekly metrics. No extra API calls. Validate integer both in [0, min(positive, negative)]. For 1/1 test both=1 partial, both=0 disputed and absent historical mixed as a separate count. Test two dual votes, each single direction combined with a dual vote and unavailable 403/404. Refresh by note ID only on actual reread via collect --update, including --quiet-after skips. Older 0.19.0 readers reject new snapshots. Document upgrading readers first. Run installed collect --job-timings plus update and offline report, ensuring a retry adds an attempt without duplicating an existing finding.

- REQ-001 compare adjacent tags and checksums, qualify Linux and local binaries and verify both supported patches including --max-tools.
- REQ-002 exercise installed direct/draft review then post during and after target drift, terminal, diff, source, protection, authority, reserved Analysis, partial writes, timeout, normal completion, disabled and local modes. Check interval plus read timeout, races, MCP descendants, private cleanup, no stale writes and fresh retry.
- REQ-003 verify known, zero and unknown usage, repeated collection and retry, closed safe logs and retained previous review.
- REQ-004 check bots, duplicates, malformed counters, inaccessible votes, legacy update and quiet history. Verify 9/13, 12/13 and 0/13 in overview, quality, category and severity including unknown. Compare installed JSON, English and Russian HTML on narrow and wide screens with the combined spend data.
- REQ-005 run focused and full checks, native and installed cases, security and dependency gates, protected CI, TestPyPI and registry readback.
- REQ-006 verify the release notification, related draft scope, checks and merged revision, deployment and live user-visible behavior. Do not merge unrelated drafts.
- REQ-007 verify both refs absent and review cleanup candidates, preserving essential evidence, unrelated work and release assets.

### Latest Validation Results

2026-12-23: Corrected head e39509c passed local quality (8857 passed, 201 skipped, 91% coverage) and 30 installed GitLab cases on each supported OCR patch. All 12 required checks passed on #474 and #475. Hosted advisory macOS jobs on #474 were never assigned due to capacity. Promotion 8f90ab8 retained tree 2d4acfd. TestPyPI run 51358995964 verified 0.19.1.dev184 wheel and sdist. No site PR was open at handoff.

2026-12-23: Ready PR #474 exposed two test contract mismatches. Script one missing-file call per job and reset only for an explicit new job. Check that filtered results retain reported totals only while display can still calculate the sum.

2026-12-23: Each verified Darwin patch passed 19 installed freshness cases on a controlled HTTPS GitLab peer. Plain review used the installed loopback provider adapter, Plan review and post used the installed executable. Cases verified direct and draft target drift, a new job on the new target, other refusals, previous notes, reservation, partial writes, 503 and timeout. Separate Linux and macOS process tests verified inherited-group cleanup. Review caught a final pre-create race, HTTP interruption handling and the distinction between reported and derived totals. The combined gate must cover these final edits.

Installed wheel and sdist telemetry checks passed against the controlled GitLab peer. Offline report checks covered 15 browser combinations and a snapshot generated at v0.19.0. Rating checks passed 190 cases. Spend collection passed 80 cases plus 104 report checks. Producer and consumer share the same closed reason and usage vocabulary.

Milestone 43 holds #471 and #472. Qualification-only run 51343710032 targets v1.15.1. The owner additionally requested website delivery and cleanup. The closed #466 tip is an ancestor of merged #467's head. Both obsolete 0.18.5 branch refs were removed with exact expected SHA and verified absent. Site PR #19 already merged. Draft #474 targets dev at milestone 43 with #471, #472 and qualification issue #473. Run 51343710032 passed. Reviewed 75 changed paths from b4f617a6 to a4057fb8. Scan changed its tool cap and session recovery, Review retained 0 to 100 and 75 to 75. Both patches allowed the fourth search. The new exporter switch affected enabled telemetry only. No rule or selection change. Linux and Darwin read-miss controls, Darwin recovery and installed patch floor passed.

### Risks And Recovery

On failed qualification preserve the minimum and stop promotion. Keep the prior snapshot for older readers. Resume publication only after checking existing runs, tags and immutable files. Stop alignment on changed tips or open dev PRs and restore any scoped exception immediately.

### Resume Point

No in-scope work remains. See Post-Close Delivery for external verification.

### Plan Fidelity Check

Compared all 22 approved brief blocks with this plan. REQ-001 through REQ-005 cover the original decisions including independent and integrated acceptance. REQ-006 and REQ-007 track follow-up instructions separately.

### Reconciliation Check

- [x] Milestone 43 has exactly #471, #472 and #473 open. Promotion #475 preserved the reviewed tree. No competing active plan.

### Closure Gate

- [x] Repository review and development distribution verification complete. This archive records the prepublication handoff for 0.19.1.

### Post-Close Delivery

Required outside the closed repository plan: verify final focused checks, signed release PR identity and protected checks. After merge verify stable TestPyPI and PyPI, tag, provenance, immutable GitHub receipt, issue and milestone closure, then leased dev alignment and restored protection. Check the website notification, related drafts and production version and links. Clean temporary environments and eligible Actions artifacts while retaining release evidence.

### Handoff Notes

No in-scope work remains. This prepublication snapshot records repository work only. External receipts are tracked separately under Post-Close Delivery.

## Recently Completed

- [x] 2026-12-23: Completed Recover stable authorization after duplicate checks.
- [x] 2026-12-23: Completed Toolkit 0.19.0 — OCR compatibility, telemetry, local workload and Actions evidence; [full archived plan](2026-12-23-toolkit-0-19-0-ocr-compatibility-telemetry-local-workload-and-actions-evidence.md).
- [x] 2026-12-20: Completed Align dev after owner-requested maintenance.
- [x] 2026-12-20: Completed Verified CI reuse across protected PRs.
- [x] 2026-12-20: Completed Toolkit 0.18.4 — Review limits, cost warnings and reliable local history; [full archived plan](2026-12-20-toolkit-0-18-4-review-limits-cost-warnings-and-reliable-local-history.md).
- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
