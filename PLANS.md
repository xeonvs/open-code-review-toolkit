# Execution Plans

## Active Plan: Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive

plan_schema_version: 2
Status: blocked
Last Updated: 2026-12-11
Release classification: release-required
Target release: 0.17.1

### Goal

Keep the text portion of a mixed GitLab MR reviewable while excluding binary content from model context. Make future OCR qualification exercise the preview contract that the toolkit consumes.

### Plan Origin

plan_mode_approved

### Requested Scope

The current delivery is one signed plan-only commit and a draft PR to dev. Pause there for further issue intake. The implementation and acceptance work below belongs to the stage after the maintainer resumes the draft.

### Requirement Traceability

| Requirement | Outcome | Status |
| --- | --- | --- |
| REQ-001 | Track #412 in milestone v0.17.1 and publish only PLANS.md for intake | in_progress |
| REQ-002 | Qualify binary preview exclusions against immutable Git and preserve their identities through posting | pending |
| REQ-003 | Exclude binary content and derived facts across evidence and model inputs | pending |
| REQ-004 | Separate active OCR support from historical qualification while preserving evidence | pending |
| REQ-005 | Exercise the consumed preview vocabulary during upstream qualification | pending |
| REQ-006 | Verify installed review, posting, reporting and reuse on mixed and binary-only ranges | pending |

### Explicit Non-Goals

Dating the introduction of the upstream binary status and running legacy OCR binaries are outside this hotfix. The plan introduces no public flags, telemetry schema change or new recommended OCR pin.

### Constraints

Use the immutable Git range, bounded reads and revision-specific attributes. Preserve Git operations, path identities, fingerprints, exact partitions and the existing qualified gitignore omission rules. Keep the next toolkit development line at 0.18.0.

### Inputs And Sources

- [Issue #412 and maintainer follow-up](https://github.com/xeonvs/open-code-review-toolkit/issues/412#issuecomment-7623467909) and [milestone v0.17.1](https://github.com/xeonvs/open-code-review-toolkit/milestone/35).
- [Upstream preview](https://github.com/alibaba/open-code-review/blob/v1.14.11/internal/agent/preview.go), [selection](https://github.com/alibaba/open-code-review/blob/v1.14.11/internal/agent/selection.go) and [exclusion reasons](https://github.com/alibaba/open-code-review/blob/v1.14.11/internal/model/preview.go).
- [Published toolkit preflight](https://github.com/xeonvs/open-code-review-toolkit/blob/v0.17.0/src/ocr_toolkit/preflight.py) and [support manifest](https://github.com/xeonvs/open-code-review-toolkit/blob/v0.17.0/compatibility/ocr-support.json).

### User Decisions And Answers

Publish only the plan, then pause. Use OCR 1.14.0 as the minimum for Toolkit 0.17.x, as already enforced in 0.17.0. Archive older qualification history. Use native preview without a model for the supported-patch matrix.

### Completed Baseline State

At intake, dev and v0.17.0 identify fd393ed. The reporter observed the pre-model failure on 0.16.5 and 0.17.0 with 30 selected paths and six added JPEGs. Excluding JPEGs in Rules did not bypass the mismatch. A local binary-only skip did not exercise the failing CI path.

### Current Work Queue

1. **REQ-001.** Reconcile open issues and milestone membership. Check the signed one-commit diff locally and on the draft. Pause for intake.
2. **REQ-002.** Record the binary marker in the bounded Git patch reader, tied to the ordinary entry's header before its hunks. Recheck it with the projection. Accept preview status `binary` only with Git proof, boolean false, integer counts 0/0 and reason `binary`, `gitignore` or `provider_directory`. Preserve the exact reason, old/new paths and Git operation through manifest and post readback. A pure rename can retain `renamed`.
3. **REQ-003.** Before parsing manifests, nested sources or excerpts, qualify the full bounded candidate for its path and revision. Respect binary Git attributes including `-diff`, NUL and invalid UTF-8. Retain structural identity and the omission reason. Cover base, head and other consulted revisions, including candidates outside the changed diff.
4. **REQ-004.** Retain the twelve qualified 1.14.x entries in the active catalog. Move the 64 earlier entries, historical instructions and legacy-format checks behind an archive index. Preserve original evidence bytes, hashes and resolvable links. Preflight, capability generation and new qualification consume active entries; historical verification explicitly reads the archive. Keep readers needed by supported entries. Check generated output and adjacent-tag comparisons after the split.
5. **REQ-005.** Extend the release-intake instructions and executable qualification to compare upstream statuses, exclusion reasons, reachable combinations and precedence with toolkit consumers. Run a mixed binary/text native preview on each supported patch from 1.14.0 to 1.14.11 and for each new candidate. An unknown value or changed precedence requires review before promotion.
6. **REQ-006.** Exercise the installed GitLab review-to-post flow using a qualified OCR executable, controlled provider and GitLab HTTP peer. Compare visible findings, manifest, summary and telemetry. Update the GitLab and compatibility guidance and add the hotfix changelog fragment during implementation.

### Locked Decisions

The 0.17.0 recommendation and monitoring floor are both 1.14.11. The floor controls discovery. Runtime admission remains restricted to explicitly qualified patches. File extensions and zero line counts alone cannot establish binary content.

### Verification

- Mixed MR: text is reviewed and posted, arbitrary binaries are excluded with the exact reason, and coverage agrees through telemetry. Binary-only MR: normal zero-selection outcome and zero model calls. Compare both outcomes with the reported GitLab entry point.
- Cover extensionless binaries, source-like names, attribute-marked files, ignored paths, provider directories, rule-excluded images, adds, edits, deletes, pure and edited renames, text/binary transitions, gitlinks and a subsequent local reuse run.
- Reject forged binary status, selected binary entries, incompatible reasons or counts, duplicate or omitted paths. Empty text, mode-only changes and a marker-like line inside a text hunk cannot prove a binary diff.
- Put synthetic sentinels in a binary CI manifest, an included manifest and an excerpt candidate. Check both raw content and derived facts in the store, MCP response and controlled provider request. Require a neighboring text control to reach the provider.
- Verify minimum, recommended, below-minimum and unqualified patch preflight behavior. Validate archived digests, links, generators and supported-format readers.

### Latest Validation Results

Planning probes on 2026-12-11 verified that OCR 1.14.11 emits five preview statuses and Toolkit recognizes all nine nonempty exclusion reasons. Native preview reproduced the three binary reason combinations above, including binaries without extensions. Edited binary renames could be binary while a pure rename remained selected as renamed. In a separate synthetic repository Git reported a binary diff for a NUL-containing .gitlab-ci.yml, yet the production collector emitted its ci.image fact. This demonstrates admission to the evidence store; provider delivery remains an implementation-stage test.

### Risks And Recovery

Keep unknown preview states fail-closed. Qualify each side of a transition independently so a textual side remains usable. Check for broken archive references and hidden consumers of older evidence before removing active entries. Retain published tags as the historical source of truth.

### Resume Point

Pause after the plan-only draft. When the maintainer resumes, reread #412, comments, new issues and milestone scope, then reconcile this plan before changing runtime or qualification code.

### Plan Fidelity Check

The draft must target dev and contain exactly one signed commit changing PLANS.md. Review scope against REQ-001 through REQ-006 before implementation.

### Reconciliation Check

Milestone 35 tracks #412. Recheck membership after new intake and keep the repository plan aligned with approved additions.

### Closure Gate

Keep the plan active through implementation, installed acceptance and protected feature review. Archive the reconciled plan in the eventual signed release PR according to docs/release.md.

### Post-Close Delivery

After authorization, verify promotion CI reuse, development publication, stable registry and GitHub receipts, tracked issue and milestone closure, and branch alignment under the release procedure.

### Handoff Notes

The plan-only draft is the stopping point for this stage. Product code, tests, release markers and compatibility data belong to subsequent work.

## Recently Completed

- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](docs/engineering/execution_history/plans/2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](docs/engineering/execution_history/plans/2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](docs/engineering/execution_history/plans/2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](docs/engineering/execution_history/plans/2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](docs/engineering/execution_history/plans/2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](docs/engineering/execution_history/plans/2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
