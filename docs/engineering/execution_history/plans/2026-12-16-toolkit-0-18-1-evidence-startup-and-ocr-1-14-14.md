# Execution Plans

## Active Plan: Toolkit 0.18.1 — evidence startup and OCR 1.14.14

plan_schema_version: 2
Status: done
Last Updated: 2026-12-16
Release classification: release-required
Target release: 0.18.1

### Goal

Detect evidence startup failures before spending review tokens and give
operators enough safe information to distinguish startup from first use.

### Plan Origin

direct_execution

### Requested Scope

Qualify OCR 1.14.14, resolve #422 locally, then exercise unlimited Analysis
once on the checked patch, review the impact and deliver 0.18.1.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-001 | Review upstream changes and verify exact OCR capabilities (#423) | WQ-01 | done |
| REQ-002 | Lazy stores, launch check, closed causes and startup receipts (#422) | WQ-02 | done |
| REQ-003 | Regression, installed and quality checks | WQ-03 | done |
| REQ-004 | One real Analysis and safe diagnosis | WQ-04 | done |
| REQ-005 | Compare the GitLab workflows in the root README | WQ-05 | done |
| REQ-006 | Reconcile review findings and verify corrections locally | WQ-06 | done |
| REQ-007 | Review impact, verify protected PRs and prepare the release | WQ-07 | done |

### Explicit Non-Goals

No threshold reduction, additional model run or automatic paid retry.

### Constraints

Keep the 1.14.12 minimum, published image pins, evidence admission and exit
76. Keep raw diagnostics, private inputs and model responses out of Git.

### Inputs And Sources

[Startup incident](https://github.com/xeonvs/open-code-review-toolkit/issues/422),
[qualification](https://github.com/xeonvs/open-code-review-toolkit/issues/423),
[compatibility](../../../compatibility.md) and [release policy](../../../release.md).

### User Decisions And Answers

The owner requested local fixes and verification for 0.18.1 followed by
one unlimited Analysis on the new OCR before release. Run the entire patch
from v0.18.0 once with both token budgets zero and low review effort.
The owner also requested a brief comparison with the official GitLab
example and suggested considering other projects.
The owner subsequently requested a draft PR, security review and full
release, including protected dev alignment after verified publication.

### Completed Baseline State

Published 0.18.0 at 3a665d4 with OCR 1.14.13. The earlier failed Analysis
did not retain a cause. Its failure remains unexplained.

### Current Work Queue

- WQ-01 / REQ-001 — `done` Review the qualification and platform assets.
- WQ-02 / REQ-002 — `done` Separate handshake and data loading, check the real command and classify failures.
- WQ-03 / REQ-003 — `done` Check installed behavior, failure cases and the aggregate diff.
- WQ-04 / REQ-004 — `done` Run Analysis once and review its result privately.
- WQ-05 / REQ-005 — `done` Compare the shipped GitLab workflows and link the PR-Agent alternative.
- WQ-06 / REQ-006 — `done` Verify changes from the review without another model run.
- WQ-07 / REQ-007 — `done` Verified protected integration, promotion and development publication. Prepared the stable release changes.

### Locked Decisions

Keep startup observations separate from proof of tool use. Treat the CI
timeout hypothesis as unconfirmed until measured in that environment.

### Verification

Exercise the native plan wire and runtime handoffs, real stdio startup,
delayed and failed reads, early abort and sanitized diagnostics. Run the
repository quality and secret gates before the paid run.

### Latest Validation Results

2026-12-16 — hosted qualification 49779441938 passed on the published base.
Linux amd64 and Darwin arm64 assets matched the published checksums.
The adjacent tag diff changes Tera selection and rules, prompt substitution,
string search patterns, Windows warnings and GitHub Action delivery. Preview
status and reason precedence, provider auth, native MCP startup and GitLab
delivery are unchanged. The live Tera sample selected a normal page and
excluded its fixture. Frozen receipts remain unchanged. The native suite
passed 419 checks and six plan and Gitlink checks. The Darwin candidate
reported omitted Git-ignore rows, reused 3/17 then 15/17 groups, and passed
the matched and mismatched launch controls. See the [compatibility guide](../../../compatibility.md).

The server now defers both stores until the first tool call. A 25-second
probe follows the final working directory selection and precedes model
dispatch. The [startup tests](../../../../tests/test_evidence_startup.py) observed both
responses with missing stores, verified read order and checked that a
malformed, incomplete or timed-out exchange fails without contributing to
native action counts. The [runner checks](../../../../tests/test_review_runtime_cleanup.py)
observed only preview on timeout and a closed cause on failed OCR exit.
The focused server and cleanup suite passed 129 tests. The original CI
scheduling conditions have not been reproduced.

The full quality gate on 57e570e passed 7,816 tests and 366 subtests,
with 156 skips. Coverage was 92.12% of statements, 85.17% of branches
and 90.09% combined. Startup reached 96.04% of statements and 87.50%
of branches. Result diagnostics reached 100% of both. The separate
native suite passed 435 cases plus three continuation cases rerun after
installing the same Darwin binary under its required physical name.
The public tree and commit range passed the secret checks.

A synthetic Linux amd64 run with 0.25 CPU, Python 3.14 and 2,904 records
returned the tool list 77 ms after entering the server loop. First use
spent 8,125 ms reading the store and returned the expected summary.
One discovery-only comparison including container launch and shutdown
took 13.97 s with the 0.18.0 sources and 5.23 s with the new wheel.
These emulated timings illustrate the ordering change. No Kubernetes
latency or failure rate is inferred.

The [README comparison](../../../../README.md#compare-gitlab-options) follows the
upstream example and posting script at v1.14.14. The PR-Agent reference
distinguishes pipeline commands from webhook delivery. The package
Markdown renderer preserved all six rows. Documentation checks passed
69 tests. A defensive review traced the runtime callers, private receipt
and platform selection. This review did not include a full Codex Security scan.

#### One authorized run, 2026-12-16

The installed wheel from 32b15a3 used the verified OCR 1.14.14 Darwin
arm64 executable with native ChatGPT authentication. The preview matched
all 28 changed paths. The invocation used `ocr-ci review --local` with
fresh private outputs, a debug directory, the repository review Rules
extended to include all five changed test paths, local diagram output and
`OCR_REVIEW_EFFORT=low`. The two independent limits were
`--analysis --analysis-max-tokens-budget 0` before the separator and
`--from 3a665d400a21f4813a80d4e2370dc9ac4455d310 --to 32b15a3235e7a8ae06f8596741347ad3c367acd2 --max-tokens-budget 0`
after it. This records the completed run. The one authorized attempt is spent.

Exit 0. Review completed all 28 files with no reuse, exclusions, failed
files or waivers. All 13 findings passed DLP. OCR reported 216 tool
calls with zero failures and generated a diagram. The primary review
used 2,417,978 tokens. Analysis completed and declared complete with
617,775 input tokens including 516,859 cached, and 3,630 output tokens
(621,405 total). No stop reason was expected on success. This smaller
range cannot explain the earlier failure or establish a universal budget.
The 2,266-character background exceeded the 2,000-character recommendation
and was accepted. The probe took 139 ms. The native process listed tools
in 2 ms and spent 63 ms reading stores on demand. Five summaries completed.
Raw auxiliary reads are unavailable under the Analysis privacy policy.

The follow-up addresses five runtime findings, one test gap and seven
documentation comments. Tests cover exit before reply, interrupted writes,
context I/O, invalid calls and diagnostics before a multiline warning.
The Tera control requires a supported language on earlier OCR patches.
Documentation distinguishes CI setup from label requests, preview from
rule behavior, and resume reconstruction from native refusal.

2026-12-16 — All 13 corrections were reviewed locally. The focused suite
passed 247 tests including installed CLI checks with OCR 1.14.14. The
Tera selection control also passed on 1.14.12 and 1.14.13. The full gate
passed 7,826 tests and 366 subtests with 156 skips. Coverage reached
92.12% of statements, 85.17% of branches and 90.09% combined. Startup
reached 93.75% of statements and 88.24% of branches. No model retry ran.

The impact review confirmed that a successful probe cannot guarantee a
successful first call. The native process still opens its own session.
The [operator check](../../../operations.md) separates startup, store loading
and admitted results on an affected runner. The change to stderr handling
in 0ff145a preserves safe preceding diagnostics. The probe still precedes
label reservation. The updated reader accepts older formats, while
rollback requires a matching wheel and OCR pair in a fresh job.

The [implementation PR](https://github.com/xeonvs/open-code-review-toolkit/pull/424)
passed all 12 required checks and both macOS jobs at 593f95f. The
[promotion](https://github.com/xeonvs/open-code-review-toolkit/pull/425)
passed all 12 required checks at 69dd195. The reviewed head, dev squash
and main squash 6ba4a84 share tree 1359d83. The
[development build](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/49804799397)
published and verified `0.19.0.dev171` on TestPyPI.

### Risks And Recovery

The first tool can still time out. Keep the sanitized preflight diagnostic.
Only a private `--debug-dir` requested before launch can retain the native
receipt when one exists. The probe always removes its own receipt directory.
The private report describes 32b15a3 and predates the follow-up fixes.

### Resume Point

No unfinished in-scope repository work remains. Do not repeat the model run.

### Plan Fidelity Check

All seven requirements are reconciled with the patch and release handoff.

### Reconciliation Check

Milestone 37 and the tracked metadata cover #422 and #423. The example
uses Toolkit 0.18.1, OCR 1.14.14 and its verified Linux amd64 digest.
The next development line stays at 0.19.0.

### Closure Gate

This prepublication snapshot closes repository preparation for the
0.18.1 release PR. Stable publication remains pending.

### Post-Close Delivery

Required outside the closed repository plan — verify focused release
contracts, sign the release commit, verify protected checks and squash.
Dispatch the release workflow and confirm registry installation, provenance,
the annotated tag, immutable assets, receipt and issue and milestone closure.
Preserve promotion head 69dd195 as the recovery point for authorized dev
alignment. Stop on branch drift and verify restoration of protection.

### Handoff Notes

No in-scope repository work remains. The protected workflow owns external reconciliation and recovery.

## Recently Completed

- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
