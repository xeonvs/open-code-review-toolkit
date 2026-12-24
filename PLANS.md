# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.19.2 — review diagnostics and telemetry

Status: active
Owner: root
Last Updated: 2026-12-24
Release classification: release-required
Target release: 0.19.2

### Goal

Explain what OCR reviewed, excluded or left unfinished. Preserve usable diagnostics
through publication filtering. Make telemetry easier to read and compare across versions.

### Plan Origin

direct_execution

### Requested Scope

Reconcile all open issues for 0.19.2 and put them in the matching milestone.
Update and clean the local OCR installation. Submit the plan for review before
implementation and stable delivery.

### Requirement Traceability

| Requirement | Outcome | Queue | State |
| --- | --- | --- | --- |
| REQ-001 | Verify scope, release lineage, milestone and local OCR. | WQ-01 | done |
| REQ-002 | Report truthful local completion and explain selection exclusions (#481). | WQ-02 | pending |
| REQ-003 | Group warnings and preserve admitted unfinished-file diagnostics (#477). | WQ-02 | pending |
| REQ-004 | Clarify single-path reads in Review and Analysis (#482). | WQ-02 | pending |
| REQ-005 | Resolve the DLP false-positive report within the existing trust boundary (#478). | WQ-03 | pending |
| REQ-006 | Record version and input-size provenance and compare comparable token use (#480). | WQ-04 | pending |
| REQ-007 | Improve report layout and add accessible offline charts (#479). | WQ-05 | pending |
| REQ-008 | Deliver through protected PRs, stable publication, site checks and verified cleanup. | WQ-06 | pending |

### Explicit Non-Goals

Exclude broader credential exceptions, ambiguous path splitting, inferred historical
versions and token counts, and causal estimates from observational telemetry.
Treat reuse eligibility diagnostics as a narrow follow-up to #451. Any expansion
of reuse eligibility needs separate native proof and review.

### Constraints

Preserve DLP admission, publication eligibility, receipt verification, local
history proof, snapshot readback and machine-readable coverage. Publish only
approved paths and closed diagnostic classifications. Keep reports offline.

### Inputs And Sources

Open issues #477–#482, related #445, #447 and #451, the v0.19.1 immutable tag,
the compatibility manifest, docs/release.md, docs/local.md, docs/security.md,
docs/review-decision-flow.md and docs/telemetry.md.

### User Decisions And Answers

Plan Toolkit 0.19.2 and assign its open issues to the milestone now. Replace
the outdated local OCR and remove stale local binaries. Full release closure
includes the previously requested site rollout and repository cleanup.

### Completed Baseline State

Stable v0.19.1 and upstream toolkit main and dev agree at 1575d32. No open
toolkit or site PR. Open older milestones v0.16.2 and v0.16.3 are unrelated.
Upstream's latest published OCR is 1.15.1, already recommended and qualified
in v0.19.1. Stable and proposed rejected_before are both 1.15.0, so 0.19.2
is a patch release. Local cleanup process commit e6c2951 remains on its own
branch. Bring it into the delivery after approval or verify it has landed.

### Current Work Queue

- WQ-01 `done` — REQ-001 confirm live refs and issues, assign milestone 44 and update the local OCR.
- WQ-02 `pending` — REQ-002, REQ-003 and REQ-004 align completion, coverage and read diagnostics in shared reports while preserving adapter-specific admission and publication behavior.
- WQ-03 `pending` — REQ-005 reproduce the prose false positive and review source-bound handling. Retain the current denial if the required fact cannot be proved.
- WQ-04 `pending` — REQ-006 establish version and byte-count sources, historical parsing, normalized estimates and compatibility checks.
- WQ-05 `pending` — REQ-007 fix layout first, then render charts against verified report metrics.
- WQ-06 `pending` — REQ-008 review each logical change and the full diff, run protected delivery and verify cleanup, site and receipts.

### Locked Decisions

Separate selection exclusions, unfinished selected work and filtered publication.
Keep the path-free preview contract and add only closed reason counts if verified.
For #477 group equivalent warnings before display limits and maintain original
counts for telemetry. Preserve only separately admitted paths from a verified
coverage source. Use bounded diagnostics and report truncated or rejected counts.

For #482 clarify one exact path per read. A comma can be in a filename. Where
the diagnostic is native-owned, document or coordinate the upstream wording
and preserve compatibility with the qualified read-miss classification.

For #478 decline the proposed shape-only exception. Numeric prose and possible
credential values can share that syntax. Evaluate a trusted context distinction
or a safer presentation of the diagnostic. Confirm the approved scope if no
safe implementation meets the issue's original acceptance checks.

For #480 record versions from verified execution sources and actual byte counts
at defined toolkit boundaries. Record tool replies separately, keep unknowns,
and define a common price basis for comparisons. Estimate within a model and
toolkit/OCR pair with reproducible uncertainty, sample counts and conservative
handling of sparse or unsupported comparisons. Preserve old snapshot reads and
review new-reader/old-reader behavior before changing any persisted schema.

### Verification

- WQ-01 compare upstream and stable manifest digests, verify arm64 binary
  identity, launch and a model-free smoke on synthetic changes. Confirm only
  the intended active OCR remains and read back milestone membership.
- WQ-02 verify actual installed local Review, Analysis and preview on both
  supported OCR patches. Exercise exclusions-only completion, real partial
  coverage, read misses, a literal comma path and a joined request. Test
  localized GitLab/local reports, budget-limited delivery, DLP-denied paths,
  grouping counts before and after projection, and legacy telemetry parsing.
  Distinguish withheld findings, missing attribution and missing proof in
  reuse diagnostics without broadening eligibility.
- WQ-03 test harmless and ambiguous lookalikes independently in prose and
  literal-code sinks. Cover known credentials, contextual provenance, mixed
  inputs, localized counts and the delivered publication/approval result.
- WQ-04 run installed collection, optional verified log recovery and offline
  report together. Check missing versions versus known sources, byte accounting
  without source text, old snapshots, excluded runs, sparse data, seeded
  grouped uncertainty and synthetic equal/spend-doubled cohorts with common
  size support. Verify pricing with and without cache coverage.
- WQ-05 validate rendering in English and Russian at 1440, 1024 and 375 px.
  Verify actual offline HTML, keyboard and print access, no page overflow,
  scrolling tables, missing versus zero, and chart totals against report JSON.
- WQ-06 required CI, dependency and secret gates, TestPyPI dev, stable
  TestPyPI/PyPI readback and immutable release asset verification. Close issues
  on evidence, restore aligned protected branches, verify site drafts and
  production, then apply bounded cleanup and recheck.

### Latest Validation Results

2026-12-24: Milestone 44 contains exactly #477–#482, all open. Installed the
qualified OCR 1.15.1 arm64 asset at `/opt/homebrew/bin/ocr`. Its SHA-256
matched upstream and the stable manifest. Signature verification, native
preview of one selected synthetic file and the macOS launch contract test
passed. The launch test covers execution or safe refusal according to host
enforcement. Moved the replaced OCR 1.15.0 backup, two stale 1.15.0 downloads
and an unused 1.14.13 binary to Trash. Historical evidence files remain.

2026-12-24: #481 and #482 have installed synthetic reproductions on OCR 1.15.0.
The #451 follow-up reproduced with eight synthetic cases and 12 focused tests.
The scope and attribution failures report the same history reason today.
No new upstream OCR patch and no active competing release PR at intake.

### Risks And Recovery

#477 crosses DLP and historical telemetry readers. Prefer a separately
validated diagnostic projection and keep global or unproven loss conservative.
#478 can weaken detection if accepted by shape alone. Keep existing admission
until the proposed proof and adverse cases pass. #479 depends on validated
metrics, and #480's comparisons can be biased by sparse or nonoverlapping
cohorts. Mark unavailable results explicitly. Revalidate exact refs before
protected writes. Resume failed cleanup or site rollout without republishing.

### Resume Point

WQ-02 after scope review, resolve the independent work against the protected
dev baseline and start the review and coverage diagnostics.

### Plan Fidelity Check

Each open issue has a requirement and acceptance checks. Local installation,
full delivery and the prior site and cleanup requirements have explicit steps.
The milestone is a target, with #478 subject to a safe resolution.

### Reconciliation Check

Compare this plan against live issue and milestone membership before opening
an implementation PR. Keep the cleanup-only commit separate until delivery.

### Closure Gate

Archive in the signed release PR after source gates and development package proof.
Keep external release, website and cleanup outcomes pending until observed.

### Post-Close Delivery

Verify stable registry artifacts, immutable receipt, issue closure and restored
branch protection. Complete website rollout and verify release cleanup.

### Handoff Notes

The owner requested planning and milestone assignment. Review the release scope
and validation sequence before starting implementation.

## Recently Completed

- [x] 2026-12-23: Completed Toolkit 0.19.1 — GitLab review freshness and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-23-toolkit-0-19-1-gitlab-review-freshness-and-telemetry.md).
- [x] 2026-12-23: Completed Recover stable authorization after duplicate checks.
- [x] 2026-12-23: Completed Toolkit 0.19.0 — OCR compatibility, telemetry, local workload and Actions evidence; [full archived plan](docs/engineering/execution_history/plans/2026-12-23-toolkit-0-19-0-ocr-compatibility-telemetry-local-workload-and-actions-evidence.md).
- [x] 2026-12-20: Completed Align dev after owner-requested maintenance.
- [x] 2026-12-20: Completed Verified CI reuse across protected PRs.
- [x] 2026-12-20: Completed Toolkit 0.18.4 — Review limits, cost warnings and reliable local history; [full archived plan](docs/engineering/execution_history/plans/2026-12-20-toolkit-0-18-4-review-limits-cost-warnings-and-reliable-local-history.md).
- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](docs/engineering/execution_history/plans/2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
