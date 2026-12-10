# Execution Plans

## Active Plan: Toolkit 0.16.5 — preserve exact repeated GitLab findings

plan_schema_version: 2
Status: done
Last Updated: 2026-12-10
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
- [x] WQ-05 (REQ-001, REQ-002, REQ-003) Before ready, require all acceptance cases to pass on product behavior,
   review the aggregate diff and run the applicable posting and release gates.

### Locked Decisions

Preserve the original GitLab discussion ID, its root note ID and human history.

### Release intake after PR #396 became ready

The maintainer accepted #397 for 0.16.5 and declined #398. The ready
posting change can be reviewed independently.

- [#397](https://github.com/xeonvs/open-code-review-toolkit/issues/397):
  prioritize a bounded diagnostic for a missing Rules file. The current
  setup classifier returns false when the path exists at the MR base. With
  no Rules at the protected policy commit, review then raises a generic
  error and post has no pre-execution receipt to publish. Reproduce through
  review and post for a protected target and for auto with an unprotected
  target. Give proved absence a closed reason and static text, retain the
  nonzero job status and earlier review, and withhold approval. Preserve
  setup-pending for an introducing MR. Distinguish an unavailable object,
  unsafe path or stale policy from proved absence. Check note ownership,
  same-head retries and removal of the diagnostic after Rules reach the
  authority. Update operations and the decision flow with those outcomes.
- [#398](https://github.com/xeonvs/open-code-review-toolkit/issues/398):
  decline the proposed environment-based policy branch selector. A same-project protected branch can have weaker Rules or broader
  context policy than the intended authority. The authenticated branch lookup
  proves protection and SHA, but cannot prove who chose that branch. Keep authority selection unchanged.
- [Ready CI](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48374139056):
  all 12 required checks passed on 64ef8a5. The two advisory macOS jobs
  acquired no runner and executed zero steps. Retain the current gates.
  If Darwin evidence is needed, request the specific platform check and
  measure queue and execution separately.
- [#399](https://github.com/xeonvs/open-code-review-toolkit/issues/399):
  the [qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48563106354)
  of 1.14.11 against 1.14.10 passed Linux amd64 probes and asset digest
  verification. Classification is human-review-required. Keep the existing
  recommendation during acceptance. Test literal and regex excerpts on a long
  UTF-8 line, byte-offset reads at character boundaries and after a changed
  byte. Compare what OCR saw with incremental replay and require fresh review
  for unknown arguments or response shapes. Check Darwin before promoting a
  pin. Upstream GitHub Actions suggestion filtering has a different publisher
  from toolkit's GitLab post.

### Verification

Run the posting regression on two real Git commits with simulated draft and
discussion endpoints. Compare the posted bodies and positions. Check the README
examples against the distributed CLI and the version-matched GitLab pipeline.

### Latest Validation Results

All four two-push acceptance cases pass without an expected failure. Eighteen
additional cases cover line shifts, ambiguous anchors, version-only changes,
legacy and malformed markers or note identities, reviewer decisions, edits, timestamps and re-anchored GitLab positions, previously omitted suggestions,
multiple historical roots, the posting cap, remapped findings, current suggestion eligibility, missing timestamps and failed publication. In the exact case
the second summary counts one retained finding. The two quick starts and the
publication lifecycle now precede the architecture details in README.md.

The #397 review and post paths now record and render a bound missing-Rules
status with a nonzero exit. Both policy authorities are covered. #398 is
closed as not planned. For #399 the recommended pin is 1.14.11: Linux and
Darwin passed, including signed-image enforcement and the local recovery
contracts. The native file_read schema uses line ranges. A long-line search
window that replay cannot reproduce returns the group to fresh review.
The diff scan at 64ef8a5 reviewed all 14 changed files. The follow-up limits
the public repeat marker to publication fields. One incremental toolkit review
on 29308bd completed all 17 selected files, with 13 excluded by native policy.
Its four findings led to explicit failures for unreadable Git trees and status
writes, CRLF repeat-marker parsing, and telemetry attribution for both Rules
authorities.

On 2026-12-10 the corrected head 16fde79 passed 7,049 local tests with 19 skips, 364 subtests and 90.02% coverage. All twelve required checks passed before #396 merged into dev. The owner accepted the previous local diagram for this review.

[Promotion #400](https://github.com/xeonvs/open-code-review-toolkit/pull/400) retained the dev tree on main at 0555ab1. The [development workflow](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48583341641) verified the wheel and sdist for 0.17.0.dev163 on TestPyPI.

### Risks And Recovery

An ambiguous match could hide a second defect. If source or ownership proof
is unavailable, publish. Keep the original discussion when publication fails.

### Resume Point

No in-scope repository work remains.

### Plan Fidelity Check

REQ-001 through REQ-003 have scoped work and observable acceptance criteria.

### Reconciliation Check

The production matcher handles exact identity and bounded location proof.
Notes from older versions lack the new digest and can be published again.

### Closure Gate

Require all four acceptance cases passing without expected failures, the
remaining controls, reviewed README examples and protected checks.

### Post-Close Delivery

The remaining delivery is outside the closed repository plan. The authorized stable workflow verifies registry packages, attestations, the immutable GitHub Release and receipt, then reconciles the three issues and milestone. Align dev with the verified release using the approved explicit lease.

### Handoff Notes

No in-scope repository work remains.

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
