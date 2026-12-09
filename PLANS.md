# Execution Plans

## Active Plan: Toolkit 0.16.5 — preserve exact repeated GitLab findings

plan_schema_version: 2
Status: active
Release classification: release-required
Target release: 0.16.5

### Goal

Across two publications in one GitLab MR, keep the original open discussion when
the new head reports the exact same finding at a proved corresponding location.
On 0.16.4 a synthetic MR in draft mode published two discussion IDs even when
the file and finding were unchanged. The within-run duplicate fix already shipped.
See [#385](https://github.com/xeonvs/open-code-review-toolkit/issues/385).

### Plan Origin

direct_execution

### Requested Scope

Open one draft into dev, publish the decision in #385, add two-pass acceptance
tests and review the root README as part of this release.

### Requirement Traceability

| Requirement | Outcome | Work | Status |
| --- | --- | --- | --- |
| REQ-001 | One original discussion for an exact repeat across heads | WQ-01, WQ-02 | done |
| REQ-002 | Different finding, severity or suggestion remains visible | WQ-01, WQ-03 | done |
| REQ-003 | README guides a new operator through local and GitLab setup and accurately describes shipped behavior | WQ-04 | done |

### Explicit Non-Goals

Semantic similarity, bulk thread replacement and automatic resolution are deferred.

### Constraints

Use synthetic MR data. Keep evidence of the original note and its replies.
Treat uncertain matches as new findings.

### Inputs And Sources

- [Contributor report and maintainer reproduction](https://github.com/xeonvs/open-code-review-toolkit/issues/385)
- [Accepted release scope](https://github.com/xeonvs/open-code-review-toolkit/issues/385#issuecomment-7560341068)
- README.md, docs/local.md, docs/operations.md, docs/gitlab.md, and examples/gitlab/ocr-review.gitlab-ci.yml.

### User Decisions And Answers

Target 0.16.5. Include the root README review in this release plan.

### Completed Baseline State

0.16.4 collapses exact duplicates within a single run. On that tag the first
open discussion survives a new push and an exact repeat creates a second one.

### Current Work Queue

- [x] WQ-01 (REQ-001, REQ-002) Reproduce through draft creation, publication, snapshot collection and the
   second publication. Track both the discussion ID and the root note ID.
   Check the visible body and position when text, severity or suggestion changes.
- [x] WQ-02 (REQ-001) Implement conservative matching of published bot-owned inline discussions
   within this MR. Require exact finding fields and unambiguous source position
   across revisions. Preserve the original thread. A normalized fingerprint alone
   cannot prove equality of severity, whitespace-sensitive code or location.
   Missing history, ambiguous anchors or unavailable identity must allow publication.
- [x] WQ-03 (REQ-002) Exercise a line shift, repeated code, same head with a new diff version,
   human replies, resolved threads and a failed second publication.
   Check posting limits, summary counts and approval against the full findings.
   Exclude semantic paraphrase matching, historical thread deletion and automatic
   resolution when a later review omits the finding.
- [x] WQ-04 (REQ-003) Revise the README from the perspective of a new operator. Put the
   local and GitLab quick starts next to each other, link credential setup before
   the first local review, and replace the literal ellipsis in the GitLab command
   with the example pipeline's range and Rules arguments. Distinguish same-revision
   reruns from new pushes and human-touched threads. Keep the approval default
   visible and link its detailed conditions to operations. Check repository and
   PyPI rendering of documentation links; the package uses README.md as its
   long description. Verify examples with CLI help and documentation contracts.
- [ ] WQ-05 (REQ-001, REQ-002, REQ-003) Before ready, require all acceptance cases to pass on product behavior,
   review the aggregate diff and run the applicable posting and release gates.

### Locked Decisions

Preserve the original GitLab discussion ID, its root note ID and human history.

### Verification

Run the posting regression on two real Git commits with simulated draft and
discussion endpoints. Compare the posted bodies and positions. Check the README
examples against the distributed CLI and the version-matched GitLab pipeline.

### Latest Validation Results

All four two-push acceptance cases pass without an expected failure. Seventeen
additional cases cover line shifts, ambiguous anchors, version-only changes,
legacy and malformed markers or note identities, reviewer decisions, edits, timestamps and re-anchored GitLab positions, previously omitted suggestions,
multiple historical roots, the posting cap, remapped findings, current suggestion eligibility, missing timestamps and failed publication. In the exact case
the second summary counts one retained finding. The two quick starts and the
publication lifecycle now precede the architecture details in README.md.

### Risks And Recovery

An ambiguous match could hide a second defect. If source or ownership proof
is unavailable, publish. Keep the original discussion when publication fails.

### Resume Point

Finish WQ-05 on the candidate commit and hand off the ready PR for review.

### Plan Fidelity Check

REQ-001 through REQ-003 have scoped work and observable acceptance criteria.

### Reconciliation Check

The production matcher handles exact identity and bounded location proof.
Notes from older versions lack the new digest and can be published again.

### Closure Gate

Require all four acceptance cases passing without expected failures, the
remaining controls, reviewed README examples and protected checks.

### Post-Close Delivery

Promote through the standard protected release path after review.

### Handoff Notes

This draft targets dev. Stable publication requires separate authorization.

## Recently Completed

- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](docs/engineering/execution_history/plans/2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](docs/engineering/execution_history/plans/2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](docs/engineering/execution_history/plans/2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](docs/engineering/execution_history/plans/2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](docs/engineering/execution_history/plans/2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
- [x] 2026-11-16: Completed Toolkit 0.15.0 — complete evidence, .NET and numeric DLP; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-0-complete-evidence-net-and-numeric-dlp.md).
- [x] 2026-11-12: Completed Toolkit 0.14.8 — OCR 1.13.8, provider HTTP and first integration; [full archived plan](docs/engineering/execution_history/plans/2026-11-12-toolkit-0-14-8-ocr-1-13-8-provider-http-and-first-integration.md).
