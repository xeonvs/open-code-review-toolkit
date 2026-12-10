# Execution Plans

## Active Plan: Reuse the Python matrix on protected promotions and release preparation

plan_schema_version: 2
Status: active
Last Updated: 2026-12-10
Release classification: no-release

### Goal

Run the expensive source matrix once for the integrated product. Retain the protected check names, release preparation contracts, build smoke tests, security checks and independent registry/provenance checks.

### Inputs And Sources

The [0.16.5 promotion](https://github.com/xeonvs/open-code-review-toolkit/pull/400) repeated four Linux jobs on the product tree tested in #396 (29m58s runner time). Its [release PR](https://github.com/xeonvs/open-code-review-toolkit/pull/401) used another 30m34s. [#364](https://github.com/xeonvs/open-code-review-toolkit/issues/364) documents the existing event and fork controls.

### Current Work Queue

- [x] Bind successful full Linux jobs to the actual checked-out tree, trusted workflow, environment and current attempt. Use read-only provider metadata. Missing or ambiguous evidence takes the full route.
- [x] Limit reuse to first-party dev → main and release/vX.Y.Z → main. Require release-only changes, with focused contracts covering markers, generated notes, archive and example pins. Exercise invalid evidence, mixed changes and fork inputs.
- [x] Document change-scoped local validation. Run affected classifier, workflow and release contracts. Preserve publication checks on TestPyPI, PyPI, the immutable Release and attestations.
- [ ] Observe the first eligible protected promotion and release in their normal cycle. Compare runner minutes and time to the last required status with 0.16.5. This infrastructure PR has no version bump, release dispatch or test publication.

### Latest Validation Results

168 focused CI, release, documentation and classifier tests passed. Actionlint accepted the workflow. The 0.16.5 release diff qualifies for the release-only file policy. Its historical jobs have no matrix evidence and correctly take the full route. The internal-only main-push classifier accepts this change set.

The single local OCR review completed all six selected files and excluded three under native policy. Its five observations led to tighter source-run binding, retained advisory macOS coverage, a focused manifest-pin check and corrections to the fallback documentation. No release workflow or registry smoke check changed.

### Resume Point

Draft implementation and scoped contract tests are in #402. Confirm the hosted step markers on the first full ready run. Compare actual reuse during the next protected promotion and release.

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
