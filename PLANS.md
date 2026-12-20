# Execution Plans

plan_schema_version: 2

## Active Plan: Verified CI reuse across protected PRs

Status: active
Owner: root
Last Updated: 2026-12-20
Release classification: no-release
Target release: none

### Goal

Run one full source matrix for a tested product tree. Recheck changed inputs and prove each reused result on the current PR. Keep protection, coverage and publication checks intact.

### Plan Origin

direct_execution

### Requested Scope

Track [#459](https://github.com/xeonvs/open-code-review-toolkit/issues/459), open a planning draft from `codex/ci-matrix-reuse` to dev, implement in reviewed slices, and deliver through protected dev and main as internal maintenance.

### Requirement Traceability

| Requirement | Outcome | Source | Work queue | Acceptance | Status |
| --- | --- | --- | --- | --- | --- |
| REQ-001 | Public plan and baseline | Owner | WQ-01 | Issue and draft linked, measured costs separated | done |
| REQ-002 | Reuse only equivalent work | #459 | WQ-02, WQ-03 | Current full proof and matching environment per job | done |
| REQ-003 | Preserve coverage and native tests | #459 | WQ-02, WQ-04 | Same tests and thresholds, changed OCR rechecked | in_progress |
| REQ-004 | Explain and validate decisions | #459 | WQ-03, WQ-04 | Positive and negative controls and Actions summaries | pending |
| REQ-005 | Internal delivery | Owner | WQ-05 | Protected checks, internal range, no publication | pending |

### Explicit Non-Goals

No product changes, paid OCR reviews, release milestones, version updates, tags, publishing, changes to branch rules or weaker checks. No speculative reuse for forks or arbitrary branches.

### Constraints

Use the protected base for eligibility, preserve distinct draft and manual checks, and keep all 12 required contexts and their app identities. Keep the final release build, installed artifacts, security, registry, provenance and receipt gates independent. Do not edit measured inputs during coverage.

### Inputs And Sources

- [CI](.github/workflows/ci.yml), [proof lookup](scripts/ci_matrix.py), [push classifier](scripts/docs_only.py), [development](docs/development.md) and [release policy](docs/release.md#reuse-of-source-tests).
- [Feature](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50638078900), [promotion](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50639868954) and [release](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50642573931) on v0.18.4.

### User Decisions And Answers

The owner requested a draft first and then implementation and rollout without a new release. Preserve the three protected PR stages of future product releases.

### Completed Baseline State

Both branches started at 3c4c8cb. CI start to last required success took 16m16s, 19m37s and 17m38s. The separate merge delays were 29s, 26s and 56s. #455 and #457 shared tree 877a73b and all four Linux fingerprints. One additional installed case changed workflow policy. #458 found #455 but a new base OCR manifest invalidated all fingerprints. In v0.18.3 the manifest changed with identical recommended Linux bytes.

### Current Work Queue

- [x] WQ-01 — REQ-001. Verified [draft #460](https://github.com/xeonvs/open-code-review-toolkit/pull/460) against dev with #459 and no milestone. `done`
- [x] WQ-02 — REQ-002, REQ-003. Separate stable workflow decisions from evolving native case selection and coverage inventories. Compare the existing suite, fixtures, installed checks and local thresholds. `done`
- [x] WQ-03 — REQ-002, REQ-004. Bind native identity to the selected verified platform asset. Keep the remaining environment and tree checks. Add explicit decisions and source links. `done`
- [ ] WQ-04 — REQ-003, REQ-004. Compare proposed decisions against full executions and replay protected promotions and release deltas. Preserve full execution for unproven combinations. Update the two guides. `pending`
- [ ] WQ-05 — REQ-005. Review the aggregate diff, qualify the internal range and complete repository closure. Deliver and verify the external state under Post-Close Delivery. `pending`

### Locked Decisions

- The authority for reuse must come from a full successful attempt on the exact tested tree. Reject stale, chained, skipped, incomplete or ambiguous evidence. Never take a candidate's own assertion as approval.
- On a new OCR asset rerun the native consumer with all its coverage gates until equivalent partitioning is demonstrated. Do not infer native coverage from test filenames. Keep platform-specific evidence separate.
- Only the existing closed release delta may reuse product results. Validate final markers, example pins, notes and packaging independently. Unknown changes run the full suite.

### Verification

1. Compare test selection and all coverage floors against the original commands. Exercise missing binaries, changed checksums, unrelated metadata, changed interpreter or runner, skips and failed reports.
2. Use real Git trees and controlled Actions evidence for direct promotion and release. Mutate parents, repository, workflow revision, attempt, step identities, title, pins, archive and product paths. Compare predictions with prior full runs before granting new skips.
3. Run focused CI, instruction, publication classifier and release tests, local quality and pre-push guards. Check hosted ready jobs and actual steps. Record runner time separately from wall and merge delays.
4. Require the complete proposed main range to classify as internal. A mixed product control must still request a build. Verify the main push skipped development publication.

### Latest Validation Results

The existing lookup returned no evidence for #457 and selected run 50638078900 for #458. The first slice passed 127 tests covering the shared 55 boundary reports, native scenario routing, failure propagation and the two distinct publication and PR classifiers.

The combined CI slice passed 168 tests and actionlint. Promotion and release fixtures exercise the exact source marker, per-runner identity, latest attempt and actual job shell. The new policy takes effect after the protected bootstrap promotion.

### Risks And Recovery

Keep the old full execution path on uncertain evidence. A policy change can require a full bootstrap promotion. If a comparison disagrees, stop enabling that optimization, retain full tests and investigate. Revert via a protected PR if necessary. Stop promotion on branch drift or unexpected publication eligibility.

### Resume Point

WQ-04 — Update the guides, verify release routing and compare the rollout with full hosted runs.

### Plan Fidelity Check

- [x] Owner scope, sources, constraints, alternatives, evidence and recovery map to the ordered queue and first action.

### Reconciliation Check

- [x] No open competing PR or version milestone applies. The workflow pointer follows this active plan.

### Closure Gate

- [ ] Reconcile the implemented scope, limitations, final checks, issue and documentation before compact closure.

### Post-Close Delivery

Complete protected PR checks and squash merges to dev and main. Verify trees, check the TestPyPI classification and reconcile #459. Do not dispatch Release.

### Handoff Notes

The draft is the first checkpoint. Keep the delivery scope separate from the next product version.

## Recently Completed

- [x] 2026-12-20: Completed Toolkit 0.18.4 — Review limits, cost warnings and reliable local history; [full archived plan](docs/engineering/execution_history/plans/2026-12-20-toolkit-0-18-4-review-limits-cost-warnings-and-reliable-local-history.md).
- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](docs/engineering/execution_history/plans/2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](docs/engineering/execution_history/plans/2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](docs/engineering/execution_history/plans/2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](docs/engineering/execution_history/plans/2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](docs/engineering/execution_history/plans/2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
