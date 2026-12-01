# Execution Plans

## Active Plan: Toolkit 0.16.1 — contributor intake and incremental review

plan_schema_version: 2
Status: done
Release classification: release-required
Target release: 0.16.1
Next development marker: 0.17.0
Last Updated: 2026-12-01

### Goal

Deliver the full selected patch release through protected external intake on `dev`, maintainer promotion to `main`, and the existing signed release and receipt process.

### Plan Origin

direct_execution

### Requested Scope

Review the new contributor's entire repository history, fix incremental qualification and extend safe reuse, integrate the pending dependency and OCR updates, harden contributor CI, update contribution rules for agent-assisted submissions and credit accepted work in the release.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-001 | Inspect external submissions and observed GitHub disclosure surfaces | WQ-01 | done |
| REQ-002 | Protect dev intake and isolate privileged publication | WQ-02 | done |
| REQ-003 | Qualify #351/#354 and implement #352–353 | WQ-03 | done |
| REQ-004 | Review #346–350 and qualify #355 | WQ-04 | done |
| REQ-005 | Document contribution rules and conditional release credit | WQ-02, WQ-05 | done |
| REQ-006 | Complete the repository handoff for 0.16.1 and identify the required external delivery | WQ-06, WQ-08 | done |
| REQ-007 | Retain proven technical literals during publication and increase default test coverage (#358) | WQ-07 | done |

### Explicit Non-Goals

Keep the contributor’s changes and attribution in the original #354. Use issue links for reusable synthetic cases and the private reporting route for suspected vulnerabilities.

### Constraints

Inspect fork revisions as data locally. Keep private evidence, credentials, operator inputs and unredacted logs outside public artifacts. Preserve contributor attribution and the stable release authorizer. Review real effective permissions after changes. Keep security reports on the private reporting route.

### Inputs And Sources

Use the live [contributor PR](https://github.com/xeonvs/open-code-review-toolkit/pull/354), [CI failure](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/46632932603/job/142597665154), [qualification issue](https://github.com/xeonvs/open-code-review-toolkit/issues/355), all eleven workflows, GitHub Actions settings, rulesets, environments and the repository's development, local review, compatibility and release guides.

For AI-assisted intake, the September policy study documents substantial variation in disclosure requirements. The October Linux Foundation survey identifies disclosure and contributor responsibility as common practices. GitHub's July workflow holds illustrate why maintainers inspect proposed execution before approval. Adopt a short disclosure and actual verification evidence, with the same security review for all authors. [Policy study](https://arxiv.org/abs/2609.07542), [Linux Foundation research](https://www.linuxfoundation.org/hubfs/Research%20Reports/Navigating-Open-Source-Software-Development-in-the-Generative-AI-Era.pdf), [GitHub July update](https://github.blog/changelog/2026-07-28-github-actions-holds-potentially-malicious-workflows-for-approval/).

### User Decisions And Answers

Prepare the full maintainer-owned implementation on `maintainer/0.16.1-intake`, review successive changes incrementally and open a draft. Use an existing issue when available; the issue owns the synthetic case and the PR links it and reports actual validation. Keep suspected vulnerabilities on the private reporting route.

The owner selected protected `dev → main`, the full release composition, revised contributor rules and a conditional acknowledgment section. Include all currently open maintenance PRs, independently of the human contributor's work.

REQ-002/004 include the external contribution supply-chain threat model, Docker Hub consumption, mandatory pre-push freshness review and maintainer/Dependabot ownership. At merge the maintainer checks the author and source branch in GitHub and reviews every dependency-related change, including additions, renames/deletions, lock sources, action references and installers. Exercise an ordinary fork PR, a fork changing a pin, a spoofed bot label/name, genuine Dependabot and maintainer updates. WQ-04 includes qualifying and pinning the official Python manifest used by the GitLab example and verifying the supported Linux image and installed toolkit in that environment. Keep monthly refresh ownership explicit; the configured uv and github-actions ecosystems do not update a GitLab YAML image digest.

The contributor guide and PR template now request material AI disclosure, human verification, existing-PR checks and source attribution. Keep intake open. If overlapping submissions become a problem here, GitHub supports a per-user limit on simultaneous external PRs without granting write access to bypass it. [GitHub June update](https://github.blog/changelog/2026-06-17-limit-open-pull-requests-for-users-without-write-access/).

### Completed Baseline State

At baseline, protected `main` was `c5750fd`, the v0.16.0 release merge. GitHub reported that release immutable. Remote dev and the new milestone did not exist at inspection. The contributor authored one repository PR (#354) and zero issues across all states. #351–353 belong to the maintainer, #355 to Actions and #346–350 to Dependabot.

At b93ec7d the three changed files cover local opt-in qualification, its tests and the bugfix fragment. The change accepts two editor settings, still falls back for other unsupported settings and prints their names to stderr. Values are omitted, but arbitrary inherited names can contain private text or control characters and the output has no count or byte bound. Use a closed vocabulary of useful known names plus a generic bounded fallback. Verify the two editor commands never run during qualification or review; prefer removing the unnecessary editor values from the incremental child environment. The follow-up 4b395cbe changes only the unused test binding.

### Current Work Queue

| Item | Work and exit evidence | Requirements | Status |
| --- | --- | --- | --- |
| WQ-01 | Inventory submissions, review immutable diff, logs, token permissions, artifacts, CI triggers and settings. Record limits below. | REQ-001 | done |
| WQ-02 | Target the maintainer bootstrap and external PR at protected dev; promote reviewed dev to main. Restrict both publishing environments to branch main only and verify the external Trusted Publishers. Scope site dispatch credentials to the trusted main workflow/environment. Configure approval for all outside collaborators. Set up native GitHub protections and required Build/CodeQL checks on dev. At merge the maintainer verifies external PRs target dev and main receives repository-owned promotions and release PRs. Account explicitly for maintenance bots and bootstrap. Verify the intended review and retargeting paths before retargeting #354. Synchronize contribution guide and template with rollout. | REQ-002, REQ-005 | done |
| WQ-03 | Retarget and review #354 at the new merge base, retain author credit, replace premature issue closing keywords, address diagnostic bounds. #352 uses closed per-group reason counts with overlapping reasons and no paths/arguments. #353 extends file-level reuse to unchanged non-Python blobs and replays bounded deterministic searches on immutable inputs; qualify only complete equivalent observations including dependencies, result order, truncation and failures. Recheck uncertain groups. | REQ-003 | done |
| WQ-04 | Integrate development tooling #346, certifi #347, regex #348, httpx2 #349 and six action updates #350. Check upstream commit identities, permissions, cache defaults and artifact changes before updating action pins. Reconcile overlapping lock changes and test the combined tree. For #355 inspect upstream gitignore/preview semantics, verify exact assets, Linux and applicable native handoffs and consumer behavior before promotion to OCR 1.14.6. | REQ-004 | done |
| WQ-05 | Add conditional Towncrier Contributors category, maintainer-reviewed public handle and accepted PR link once per contributor. Verify populated and empty releases, canonical changelog section and final comparison link. | REQ-005 | done |
| WQ-06 | Merge the reviewed protected promotion after WQ-08, verify the resulting development build on TestPyPI, and prepare the signed release/v0.16.1 pull request and checked archive. Stable publication and external reconciliation are Post-Close Delivery. | REQ-006 | done |
| WQ-07 | Qualify publication-only DLP handling for date ranges, dated headings and size assignments, retain phone and credential rejection, and integrate #359 through the twelve protected checks. | REQ-007 | done |
| WQ-08 | Complete corrective review, verify native OCR and installed-wheel behavior, and run quality and secret gates on the final development range. Preserve the private review evidence through the coordinated disclosure boundary. | REQ-006 | done |

### Locked Decisions

The maintainer retained #354 against its original fork head and posted [two requested adjustments](https://github.com/xeonvs/open-code-review-toolkit/pull/354#issuecomment-7310075633). After protected dev was ready, the maintainer retargeted the existing PR, required fresh checks, and retained authorship through the dev squash merge. The repository-owned dev-to-main promotion used non-closing issue references.

Exercise the base-change event in CI. Default pull_request activity types omit edited. Require observed runs bound to the new dev base and head; a rerun of an old main-target event cannot establish this. [GitHub base change behavior](https://docs.github.com/en/pull-requests/how-tos/create-pull-requests/changing-the-base-branch-of-a-pull-request).

Protect the long-lived dev ref from automatic deletion. Repository merge commits are enabled. Main retains signed linear history, strict checks and squash/rebase restrictions. Create a maintainer sync branch at the current dev tip, merge main into it with a signed commit, and merge its reviewed PR into dev with a merge commit so the latest main becomes its ancestor after a squash promotion and release-marker changes. Test two consecutive promotion cycles and verify that the second contains only its intended tree changes. Keep this configuration decision in the bootstrap review.

Fork validation uses GitHub-hosted pull_request jobs with SHA-pinned actions, read-only effective tokens, no environment, no publisher secrets or OIDC. Allow classification, tests, lint/types, SAST, dependency review/audit, CodeQL PR analysis and distribution build/install smoke after head review. Read the Gitleaks policy and version selector from the protected base. Keep package build local to the job for external PRs; disable unnecessary fork artifact uploads, including scanner reports, or validate and redact any retained public output. Rebuild reviewed source for publication. Reserve Release, TestPyPI, site dispatch, Scorecard publication, maintenance and qualification writes for trusted triggers. No privileged execution of fork code through pull_request_target or workflow_run.

### Verification

Verify a bare dev push starts no publisher. With a dev-to-main promotion open, push a fresh reviewed commit to dev and inspect the resulting PR synchronization jobs for effective permissions and exclusion of publishing OIDC and site credentials. Use a fork PR to verify dev CI and actual runner permission banners, maintainer retargeting of external main-targeted PRs, eligible dev promotion, changed-head reapproval, and dev exclusion from both registry environments. Check release authorization on its existing protected path. Verify the actual current PR target, source repository and revision in GitHub before merge. Verify admin bypass is limited and auditable. Allow the sole maintainer to promote via a reviewed PR without creating an impossible self-approval requirement. Require maintainer review of external changes, especially workflows, runnable build/test scripts, dependencies and CODEOWNERS.

For #351–353 exercise installed incremental review across successive heads, an editor setting, a disallowed key, bounded diagnostics, changed and unchanged search results, deleted and newly matching files, failed/incomplete calls, changed policy and the issue's 23-file/two-change case. Compare findings with fresh full review. Run focused tests, quality, Gitleaks, dependency audit, aggregate security and own-tool review, installed package smoke and the release contracts named in docs/release.md. Versioned dependency CI and hosted ruleset checks must cover the exact promotion tree.

### Latest Validation Results

The maintainer intake work is tracked in [#356](https://github.com/xeonvs/open-code-review-toolkit/issues/356). The external contribution stays in #354. The contribution guide and forms now put reusable synthetic evidence on the issue; the PR records implementation, verification and attribution. Maintainers own the shared release plan and credit accepted work through Towncrier.

The maintainer branch integrates #346–350, qualifies OCR 1.14.6 with official assets and exercises the installed wheel on Linux amd64 using the pinned GitLab Python image. Empty and populated Towncrier previews verified conditional contributor credit. This baseline preceded the hosted intake transition and the protected promotion. A real self-review of c5750fd..d37c88d completed all 21 selected files and identified documentation corrections. Two incremental attempts on the first commit failed before a model response when using the staged executable. With governed MCP enabled, official OCR 1.14.6 exercised a complete fresh review and recorded the reason, with one completed gateway call and no reused files.

The managed worktree scan rejected the resolvable maintainer checkout before allocating a scan ID or SARIF. Independent reviewers inspected contributor intake, publisher recovery, site notification, secrets, cache and artifact permissions, and traced incremental playback against OCR 1.14.6. The owner accepted this limitation for the draft only. Review findings on partial observations, native input ordering, narrowed groups, private argument storage and dependency selection are tracked through implementation and regression checks.

The owner selected native GitHub branch rules and a maintainer decision at merge. Both branch protections and isolation of publication credentials preceded external intake on `dev`.

The contributor replied and updated #354 to 26080da. Static review on that revision confirmed both editor keys are removed from the incremental child environment and the diagnostic uses a bounded fixed vocabulary. The existing PR remained open at that stage for protected dev intake.

All eleven main-required checks passed on 26080da. The maintainer [acknowledged both corrections](https://github.com/xeonvs/open-code-review-toolkit/pull/354#issuecomment-7311647605) and retained the PR for protected dev intake.

After updating the installed Darwin OCR to 1.14.6 and granting outbound access, two actual ChatGPT incremental reviews completed in a disposable repository. The first saved one qualified file. After editing that file the second correctly performed fresh review and saved its new baseline. The local development firewall binds its allowance to an executable path and subsequently blocked another session copy. Maintainer self-review on this host uses the installed OCR path. A controlled provider exercised reuse of 21 of 23 files in a separate official-binary test.

The approved 4b395cbe rerun completed with all 17 checks successful, including quality and both platform matrices. All five revised workflow log archives, the revised unpacked wheel/sdist and the SARIF artifact passed the redacted signature scan. Revised job banners again showed only read permissions. The SARIF contained zero results. These observations supersede the initial approval state below. The maintainer's public comment preceded the later protection changes and retargeting.

At b93ec7d all five workflows ran on pull_request, attempt 2. Attempt 1 lists zero jobs. Six test jobs, build, scanners and dependency review passed. Quality stopped on Ruff RUF059 before mypy. At 4b395cbe Ruff passes on the exact revised test file; all five new workflows initially returned action_required. Local diff whitespace validation passed. A manual static review covered the changed files and supporting environment handoff. The managed diff scan rejected the resolvable worktree before creating a scan ID. This attempt produced no managed scan evidence.

All five observed job-log archives showed read-only token permissions, including SecurityEvents read for CodeQL. Redacted Gitleaks scans found no matches in the downloaded logs, SARIF and unpacked wheel/sdist streams. SARIF contained zero results. These observations cover recorded output and known detectors. Runner network traffic and private cache contents were not observed.

Before rollout, live metadata showed a public repository, no registered repository runners, default read token, Actions PR approvals disabled, mandatory SHA pinning, verified creators broadly allowed and approval only for first-time contributors. No repository Actions variables or environment secrets/variables were listed. A repository-level site dispatch secret existed. Main caches include setup-uv and Gitleaks; assume fork jobs can read base caches. No #354 merge cache was listed. Inspect cache producers and inputs, disable fork restore/save where unnecessary, and keep private packages, home directories and credentials out of every base cache. Review implicit setup-uv defaults in quality, build and security jobs. [GitHub cache scopes](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching).

Before rollout, the main ruleset required PRs, signatures, strict checks and thread resolution, with zero approving reviews, no mandatory CODEOWNERS and a PR-only admin bypass. Its check list omitted the Ubuntu 3.13 matrix job documented as blocking. Only the owner appeared in the collaborator inventory. Both publication environments allowed all protected branches. The notifier reads trusted metadata and a public receipt without checking out triggering source; strengthen the match between receipt run/attempt and publication, with the documented recovery path covered. Open secret-scanning and Dependabot alerts were zero. Four open Scorecard alerts concern CI tests, SAST, code review and branch protection; reconcile against live configuration after rollout.

On 2026-12-01, the maintainer bootstrap merged into protected `dev` at `ef5f376`. GitHub readback showed a PR gate and required status checks on `dev`. The branch policy for each of the TestPyPI, PyPI and site-notification environments selects only `main`. The site dispatch credential is environment-scoped, the repository Actions secret list is empty, and fork workflows require maintainer approval. [Maintainer bootstrap #357](https://github.com/xeonvs/open-code-review-toolkit/pull/357).

The retargeted contributor PR passed all twelve required checks at `75bedaf` against `ef5f376`. GitHub attributed verified squash commit `feafbf7` to @ahmedpdf445-stack. The #358 regression fix reached protected `dev` at `f65053e` through #359. [Contributor PR #354](https://github.com/xeonvs/open-code-review-toolkit/pull/354), [DLP correction #359](https://github.com/xeonvs/open-code-review-toolkit/pull/359).

The corrective PR passed protected checks at `ba80c66` and merged into `dev` as `4e82db1`. Its recorded local gate passed 6,809 tests and 364 subtests, with 11 optional skips and 90.03% coverage. Both distribution formats passed isolated installation and runtime MCP smoke. Gitleaks passed on the patch range and tree, and the locked dependency audit reported no known vulnerabilities. [Corrective PR #360](https://github.com/xeonvs/open-code-review-toolkit/pull/360).

The test-only OCR follow-up passed protected checks at `d2ce8ee` and merged into `dev` as `65ed3d0`. It verifies rejection when the protected base's OCR 1.14.5 preview omits a tracked ignored file and checks the explicit gitignore exclusion and production manifest with qualified OCR 1.14.6. Its recorded local validation passed all 78 gitlink tests with the qualified OCR executable, plus Ruff, Gitleaks and dependency audit. [Trusted-base OCR checks #362](https://github.com/xeonvs/open-code-review-toolkit/pull/362).

All seventeen hosted PR checks passed on #360, #362 and #361. Protected promotion #361 used `65ed3d0` and merged as `a2ca5b4` on top of `c5750fd`. The promoted tree matched `65ed3d0` exactly as `d3631431dcecd4f200a7a8355a8e66e94289eae2`. [Promotion PR #361](https://github.com/xeonvs/open-code-review-toolkit/pull/361).

The TestPyPI development workflow on `a2ca5b4` completed all four jobs, including Trusted Publishing and verification of the exact published wheel and source distribution. TestPyPI readback listed both files for `0.17.0.dev154`. [Development build 154](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/46745358005).

The extracted release notes credit the accepted contributor once under Contributors and end with the v0.16.0 to v0.16.1 comparison. The authorization metadata lists all six open release issues. The candidate uses the protected promotion commit timestamp as its deterministic source epoch and retains the existing next development line.

### Risks And Recovery

Protect dev before admitting any external code. A PR from dev in the same repository has a different trust context from a fork and may reference repository secrets. Restrict sensitive credentials first. Retain the protected-main path for bootstrap and recovery. If dev filters, scope isolation or branch protections fail, keep intake pending, correct trusted policy, and repeat affected checks. Never copy a fork build artifact into a privileged publishing job. Re-read PR heads and settings on resume.

### Resume Point

No repository implementation remains. This archive records the prepublication handoff.

### Plan Fidelity Check

REQ-001 through REQ-007 cover the selected inputs, release preparation, contributor guidance and attribution, CI isolation, incremental qualification, DLP and corrective review. Their queue items and validation evidence identify the relevant boundary and revision. Stable publication and external verification retain an explicit delivery stage.

### Reconciliation Check

Protected intake, contributor attribution and the exact dev-to-main promotion agree with the recorded GitHub evidence. The release issue set is #351, #352, #353, #355, #356 and #358. Tracked issues and the milestone remain open for receipt-backed closure.

### Closure Gate

The protected promotion and verified TestPyPI development build cover the accepted implementation. The release PR carries the stable and next development markers, reproducible build epoch, tracked issue authorization, generated notes, qualified GitLab example and checked archive.

### Post-Close Delivery

Protected release-PR checks and signed squash merge, stable publication and independent external reconciliation are outside the closed repository plan. The Release workflow verifies the stable TestPyPI and PyPI artifacts, supported Python installs, provenance, annotated tag, immutable GitHub Release and receipt before issue closure. The operator reads back exact external delivery, verifies issue and milestone closure, and reconciles protected branches and temporary resources.

### Handoff Notes

No in-scope work remains. The contributor attribution is preserved in #354 and the generated changelog.

## Recently Completed

- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](docs/engineering/execution_history/plans/2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
- [x] 2026-11-16: Completed Toolkit 0.15.0 — complete evidence, .NET and numeric DLP; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-0-complete-evidence-net-and-numeric-dlp.md).
- [x] 2026-11-12: Completed Toolkit 0.14.8 — OCR 1.13.8, provider HTTP and first integration; [full archived plan](docs/engineering/execution_history/plans/2026-11-12-toolkit-0-14-8-ocr-1-13-8-provider-http-and-first-integration.md).
- [x] 2026-11-10: Completed Toolkit 0.14.7 — OCR 1.13.7, recoverable diagrams and private diagnostics; [full archived plan](docs/engineering/execution_history/plans/2026-11-10-toolkit-0-14-7-ocr-1-13-7-recoverable-diagrams-and-private-diagnostics.md).
- [x] 2026-11-06: Completed Internal engineering cycle corrections; [full archived plan](docs/engineering/execution_history/plans/2026-11-06-internal-engineering-cycle-corrections.md).
- [x] 2026-11-06: Completed Toolkit 0.14.6 — OCR 1.13.6, DLP precision and efficient delivery; [full archived plan](docs/engineering/execution_history/plans/2026-11-06-toolkit-0-14-6-ocr-1-13-6-dlp-precision-and-efficient-delivery.md).
- [x] 2026-11-04: Completed Toolkit 0.14.5 — DLP precision, OCR qualification and maintenance quality; [full archived plan](docs/engineering/execution_history/plans/2026-11-04-toolkit-0-14-5-dlp-precision-ocr-qualification-and-maintenance-quality.md).
- [x] 2026-10-31: Completed Toolkit 0.14.4 systematic DLP corrections and diagram source validation; [full archived plan](docs/engineering/execution_history/plans/2026-10-31-toolkit-0-14-4-systematic-dlp-corrections-and-diagram-source-validation.md).
