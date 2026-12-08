# Execution Plans

## Active — Toolkit 0.16.4

Release-required. [#386](https://github.com/xeonvs/open-code-review-toolkit/pull/386) merged into `dev`.

- [x] [#385](https://github.com/xeonvs/open-code-review-toolkit/issues/385): collapse exact duplicates within a single GitLab publication before the posting cap. Preserve distinct findings on one line and the original findings for approval. Verify inline writes and publication limits on synthetic results. Cross-push reconciliation remains open.
- [x] [#382](https://github.com/xeonvs/open-code-review-toolkit/issues/382): verified the receipt fix on a Git-backed review and merged [#383](https://github.com/xeonvs/open-code-review-toolkit/pull/383) into `dev`.
- [x] The contributor [verified the development wheel in GitLab](https://github.com/xeonvs/open-code-review-toolkit/issues/382#issuecomment-7513601553) with the original OCR and DLP settings. Exit 0, receipt accepted and draft findings posted. The contributor fragment credits @zulufoxtrot for #383.
- [x] [#390](https://github.com/xeonvs/open-code-review-toolkit/issues/390): diagnose checkout mismatch before full review, preserve checkout-bound state, and verify recovery at the reviewed HEAD.
- [ ] Qualify a firewall-compatible installed OCR launch for local recovery. A native macOS review reached the model using the installed path, but checks before and after a pathname launch cannot bind the launched image atomically. Keep private staging until a replacement preserves the existing launch guarantee. Acceptance requires a real run under the existing firewall permission and rejection of an unqualified image before it receives the review environment, including replacement during launch.
- [x] Keep `--continue-local` for the same immutable range and native session. Keep `--incremental` for revalidating individual groups across commits and for partial checkpoints with verified dependencies. Each mode retains its own qualification.
- [ ] Reconcile the release scope before promotion. Stable publication requires separate authorization.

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
