# Execution Plans

## Active Plan: Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive

plan_schema_version: 2
Status: done
Last Updated: 2026-12-13
Release classification: release-required
Target release: 0.17.1

### Goal

Keep the text portion of a mixed GitLab MR reviewable while excluding binary content from model context. Make future OCR qualification exercise the preview contract that the toolkit consumes.

### Plan Origin

plan_mode_approved

### Requested Scope

The maintainer resumed draft #413 after the signed plan-only intake. Implement and verify the hotfix, push the reviewed changes and bring #413 to merge readiness in dev. The maintainer subsequently authorized the complete release and post-publication dev alignment. The maintainer added [#414](https://github.com/xeonvs/open-code-review-toolkit/issues/414) to this release after qualification.

### Requirement Traceability

| Requirement | Outcome | Status |
| --- | --- | --- |
| REQ-001 | Track #412 in milestone v0.17.1 and publish only PLANS.md for intake | done |
| REQ-002 | Qualify binary preview exclusions against immutable Git and preserve their identities through posting | done |
| REQ-003 | Exclude binary content and derived facts across evidence and model inputs | done |
| REQ-004 | Separate active OCR support from historical qualification while preserving evidence | done |
| REQ-005 | Exercise the consumed preview vocabulary during upstream qualification | done |
| REQ-006 | Verify installed review, posting, reporting and reuse on mixed and binary-only ranges | done |
| REQ-007 | Check available library and Action upgrades independently of hotfix pins | done |
| REQ-008 | Qualify OCR 1.14.12 and align runtime, packaged handoffs, support metadata and documentation | done |
| REQ-009 | Isolate immutable attribute checks from local info/attributes overrides identified on #417 | done |

### Explicit Non-Goals

Dating the introduction of the upstream binary status and running legacy OCR binaries are outside this hotfix. No new public flags or telemetry schema changes. Workspace review and Analysis selection belong to #415.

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

Completed work for REQ-001 through REQ-006 follows. REQ-007, REQ-008 and REQ-009 were completed during intake and verification as recorded below.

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

Protected #413 and #418 passed. The full local gate passed 7,118 tests with 19 skips and 366 subtests. The initial #417 reused all four Linux jobs. After #418, the base OCR catalogs differed and the final promotion ran the full matrix successfully. The [development workflow](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/49142471177) verified the wheel and sdist for 0.18.0.dev167 on TestPyPI at 913bdd2.

The #417 attribute override correction passed 161 repository, collector, framework and installed GitLab peer checks with OCR 1.14.12. Local overrides could previously expose a nested dependency or hide a text alias.

Local aggregate run with both native probe variables passed 7,116 tests with 19 skips and 89.98% coverage. Its only failure involved random synthetic input in the real Gitleaks history test. The complete 14-test wrapper suite passed after switching to fixed synthetic digests. All 53 module coverage checks passed against the aggregate data. No scanner policy changed.

Dependency intake found 27 resolver-compatible lock updates. An isolated Python 3.14 environment installed their binary distributions, passed pip-audit and ran 218 focused tests with four opt-in skips. setup-uv 10.4.2 and codeql-action 4.39.6 are available. Keep ordinary pin changes in dedicated PRs under the development guide.

The shared Git environment suppresses system attributes and inherited attribute-source overrides. The first aggregate review exposed a fallback because local reuse did not recognize the fixed GIT_ATTR_NOSYSTEM=1. The exact restriction now passes the existing environment gate. The 131-test native recovery, reuse and installed subset passed after correction. Keep the aggregate security review tied to fd393ed..02edaa1 and the subsequent restriction change tied to this focused verification.

The installed wheel with official OCR 1.14.11 and local GitLab and provider peers posted the selected text finding and preserved the binary exclusion through telemetry. The binary-only range returned skipped with zero provider requests. The installed test allows only its loopback endpoint in the HTTPS parser. The evidence list for ci.image was empty and the binary marker was absent from provider requests. The local reuse sequence passed with an extensionless binary.

All twelve checksum-verified Darwin arm64 executables passed the model-free mixed preview matrix. OCR 1.14.0 through 1.14.5 omit tracked ignored files, so that case was checked separately and remains fail-closed. Patches 1.14.6 through 1.14.11 report gitignore. The active and archived manifest validators passed separately. The exclusive predecessor 1.13.13 remains comparison metadata for 1.14.0 only.

Planning probes on 2026-12-11 verified that OCR 1.14.11 emits five preview statuses and Toolkit recognizes all nine nonempty exclusion reasons. Native preview reproduced the three binary reason combinations above, including binaries without extensions. Edited binary renames could be binary while a pure rename remained selected as renamed. In a separate synthetic repository Git reported a binary diff for a NUL-containing .gitlab-ci.yml, yet the production collector emitted its ci.image fact. The installed acceptance above checks the repaired path through the provider.

### Additional OCR acceptance for #414

The [hosted Linux amd64 run](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48995730287) compared 1.14.11 with 1.14.12 on main. The [Linux result](../../../../compatibility/evidence/ocr-1.14.12.json) predates the mixed preview gate on #413. Separate local Linux amd64 and Darwin arm64 checks covered mixed preview, exclusions and missing partial-clone objects. Those checks were outside the hosted run. The [Darwin omission](../../../../compatibility/evidence/ocr-1.14.12-gitignore-preview.json) and [recovery](../../../../compatibility/evidence/ocr-1.14.12-local-review.json) records identify the tested asset. Continuation reused 3 of 17 groups and changed-commit review reused 15 of 17.

On Darwin arm64 at 84da858, the following checks passed with the official OCR 1.14.12 executable on PATH. The independent host check confirmed enforcement before the substitution test. The verified image ran and the replacement could not write its marker.

```sh
OCR_GITLINK_QUALIFY_BINARY="$(command -v ocr)" python -m pytest -q \
  tests/test_ocr_qualification_selection.py::test_mixed_preview_partition \
  tests/test_ocr_qualification_selection.py::test_native_exclusions_keep_selected_effective_paths_disjoint \
  tests/test_review_analysis.py::test_native_analysis_keeps_a_missing_promisor_blob_local
python -c 'import shutil; from ocr_toolkit.darwin_launch import DarwinOCR; DarwinOCR.identify(shutil.which("ocr")).verify_host()'
OCR_DARWIN_LAUNCH_BINARY="$(command -v ocr)" python -m pytest -q \
  tests/test_darwin_launch.py::test_macos_rejects_replacement_before_it_can_write
```

The catalog now contains thirteen patches. The release PR must advance the GitLab example's wheel, OCR tag and Linux digest together. Keep the old wheel paired with its accepted OCR until then.

### Risks And Recovery

Keep unknown preview states fail-closed. Qualify each side of a transition independently so a textual side remains usable. Check for broken archive references and hidden consumers of older evidence before removing active entries. Retain published tags as the historical source of truth.

### Resume Point

The two local override regressions failed at deaeccd and passed after #418. Protected promotion #417 transferred the reviewed tree to main. No in-scope repository implementation remains.

### Plan Fidelity Check

#413 targets dev with signed plan commit a8f7207. Scope rechecked against REQ-001 through REQ-009, including the follow-up dependency check.

### Reconciliation Check

Milestone 35 and the release metadata cover exactly #412 and #414. The #416 draft and other 0.18.0 work are outside the release.

### Closure Gate

This prepublication snapshot records completion of the repository work. The release PR owns stable markers, GitLab example pins, Towncrier notes and the archive.

### Post-Close Delivery

Stable publication remains pending outside the closed repository plan. Verify protected release checks and squash, registry publication and Python 3.12–3.15 installs, provenance, tag, immutable GitHub Release, receipt and issue comments. Close milestone 35 and align dev under the authorized lease after verification.

### Handoff Notes

The protected workflow owns stable publication and issue closure. No in-scope repository work remains.

## Recently Completed

- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
