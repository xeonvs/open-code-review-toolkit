# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry

Status: done
Owner: root
Last Updated: 2026-12-19
Release classification: release-required
Target release: 0.18.3

### Goal

Deliver the eleven issues in [v0.18.3](https://github.com/xeonvs/open-code-review-toolkit/milestone/40) through [#442](https://github.com/xeonvs/open-code-review-toolkit/pull/442). Preserve usable Analysis findings, support isolated Analysis in linked worktrees, reduce evidence startup work, explain GitLab review and approval outcomes, and show where time and cost go. The receipt change in #447 requires a coordinated release. The owner approved implementation and stable delivery on 2026-12-19.

### Plan Origin

direct_execution

### Requested Scope

- Include #443–#452 alongside [#441](https://github.com/xeonvs/open-code-review-toolkit/issues/441). Reuse the active patch branch, milestone and draft. Keep review presentation, approval policy and historical measurements distinct.
- For #450, support standard linked worktrees when the local Git layout can be verified. Explain the applicable alternatives on refusal. Preserve existing workspace and GitLab boundaries.
- For #451 and #452, separate numeric interpretation, publication, file completion and the next reuse decision. Make both lost findings and repeated work observable without retaining rejected text.
- Start with a historical DLP baseline. The owner requires shared technical interpretation, independent decisions, safe producer-owned explanations, multi-run qualification and mandatory engineering checks across the release.
- For #441, preserve independent findings when a report quotes the plan and explain any omissions.
- Separate Analysis execution, report admission, plan comparison and GitLab publication. A completed investigation can have no shareable body. Primary Review DLP can pass independently.
- Cover local range, commit and workspace reviews plus GitLab explicit and label requests. Explain decisions through existing outputs without another model call.
- Limit the exception to individual technical identifiers confirmed by another reviewed file. Preserve protection for copied prose, including prose around a shared identifier.

### Requirement Traceability

| Requirement | Outcome | Source | Work queue | Acceptance | Status |
| --- | --- | --- | --- | --- | --- |
| REQ-001 | Establish cause and policy boundary | Owner and #441 | WQ-01 | Synthetic cases distinguish the two filters and reproduce the reported collision | done |
| REQ-002 | Explain omissions consistently | #441 | WQ-02, WQ-04 | Private JSON, console, local Markdown and authenticated MR output distinguish edits, full withholding and publication checks | done |
| REQ-003 | Diagnose without copying rejected content | #441 | WQ-02 | Owner-only debug evidence distinguishes admitted, filtered and unexecuted checks | done |
| REQ-004 | Exempt only technical identifiers confirmed by another reviewed file | Owner | WQ-03, WQ-04 | A shared assignment alone passes. Private quotes and unproven matches retain protection | done |
| REQ-005 | Document and verify compatibility | #441 | WQ-05 | Installed clients, catalogs, historical artifacts and operator instructions agree | done |
| REQ-006 | Preserve independently safe findings when the report quotes the plan | Owner | WQ-01, WQ-04, WQ-05 | Verify fragment, block and section removal separately. No protected match survives assembly | done |
| REQ-007 | Reduce evidence store read cost | [#443](https://github.com/xeonvs/open-code-review-toolkit/issues/443) | WQ-06 | One environment snapshot per populated read, identical redaction and no discovery delay | done |
| REQ-008 | Measure GitLab posting | [#444](https://github.com/xeonvs/open-code-review-toolkit/issues/444) | WQ-07, WQ-12 | One bounded timing line on success or late failure, reconciled times and request counts | done |
| REQ-009 | Describe binary exclusions accurately | [#445](https://github.com/xeonvs/open-code-review-toolkit/issues/445) | WQ-09, WQ-12 | Both languages distinguish completed text review from incomplete coverage without granting approval | done |
| REQ-010 | Explain concurrent approval blockers | [#446](https://github.com/xeonvs/open-code-review-toolkit/issues/446) | WQ-11, WQ-12 | Stable primary reason, deduplicated other causes and unchanged decisions for the same policy | done |
| REQ-011 | Distinguish qualified file read misses | [#447](https://github.com/xeonvs/open-code-review-toolkit/issues/447) | WQ-10, WQ-11 | Versioned receipt, validated totals and no relaxation for unknown failures | done |
| REQ-012 | Localize the GitLab reviewer guide | [#448](https://github.com/xeonvs/open-code-review-toolkit/issues/448) | WQ-08, WQ-09 | Russian guide, security and focus sections, stable default English and parser compatibility | done |
| REQ-013 | Explain refusals, phase time, pre-start delays and estimated costs | [#449](https://github.com/xeonvs/open-code-review-toolkit/issues/449) | WQ-12, WQ-13 | All four measures verified from collection through offline HTML and JSON, including old snapshots | done |
| REQ-014 | Review and push each ready logical change promptly | Owner | WQ-01 through WQ-19 | Each commit has matching tests and review evidence, a verified remote head and a scoped response to findings | done |
| REQ-015 | Isolate local Analysis in linked Git worktrees | [#450](https://github.com/xeonvs/open-code-review-toolkit/issues/450) | WQ-14, WQ-13 | Verified full review can seed reuse. Changed submodule pointers remain isolated without reuse. Unsupported layouts give accurate recovery advice. | done |
| REQ-016 | Explain file history decisions and avoid redundant work when independently safe | [#451](https://github.com/xeonvs/open-code-review-toolkit/issues/451) | WQ-15, WQ-16 | Both reports explain withheld history. The next selection agrees with verified completions. A suppressed finding never qualifies its file for a skip. | done |
| REQ-017 | Interpret a complete ISO day adjacent to a short count | [#452](https://github.com/xeonvs/open-code-review-toolkit/issues/452) | WQ-17, WQ-13 | Admit all six reported forms in prose and code. Verify inverse controls, audit, publication and reuse | done |
| REQ-018 | Qualify shared DLP interpretation against historical families | Owner | WQ-18, WQ-17, WQ-19 | Compare identical labeled samples before and after. Separate false blocks, missed protection and unresolved cases by family and role | done |
| REQ-019 | Isolate effects and explain each decision where it occurs | Owner | WQ-02, WQ-09–11, WQ-15–16 | Execution, disclosure, history, carry and approval remain independently verifiable. Each explanation matches its deciding evidence | done |
| REQ-020 | Enforce multi-run and privacy checks in maintenance | Owner | WQ-15–19, WQ-13 | Required routes reach executable regressions. Confirm actual next-run assignments and independent native and installed results before readiness | done |
| REQ-021 | Restore ordinary local Analysis under transport-only Git settings | Owner follow-up to #450 | WQ-20, WQ-13 | Real native dispatch for a plain range with the host's transport settings. Preserve source-affecting overrides and checkout protections. | done |
| REQ-022 | Reconcile engineering and user documentation with this release | Owner follow-up | WQ-21 | Check navigation, CLI and CI contracts, lifecycle status and maintenance guidance. Explain the scope of local reuse. Preserve historical evidence. | done |
| REQ-023 | Prioritize recurring DLP false positives | Owner follow-up to #452 | WQ-22 | Explain changed admissions by role across the frozen corpus. Keep neighboring contacts and secrets blocked. | done |
| REQ-024 | Upgrade the locked libraries in this draft | Owner override | WQ-23, WQ-13 | Dedicated commit in #442, locked sync, dependency audit and compatibility checks. | done |
| REQ-025 | Resolve the Python HTTP finalization warning | Owner follow-up | WQ-24, WQ-13 | Identify allocation and failing path, exercise closure and repeat the full local gate without suppression. | done |
| REQ-026 | Triage the remaining 3,256 DLP observations for this release | Owner follow-up to #452 | WQ-25 | Reconcile every observation by role, separate known protection, ambiguity and false blocks, test confirmed improvements with independent controls. | done |

### Explicit Non-Goals

Keep release pins and package versions unchanged until release preparation. Preserve the qualified OCR version and digest. The owner delegated local review and budget selection for implementation.

### Constraints

- Keep mandatory DLP for plan input, private source checks, Analysis admission and the final GitLab note, including when `OCR_DLP_ENABLED=false`. Never use the identifier exception to reverse a DLP decision.
- For #441, keep approved reports bounded and reject unsupported evidence conservatively. No extra network access, lazy Git fetch, arbitrary paths from the model, repository-wide scan or read from a changing checkout.
- Preserve review coverage, token accounting, execution status, existing opt-in, label consumption, retry and draft visibility. Keep user-facing text in packaged catalogs.

### Inputs And Sources

- [Issue and observations](https://github.com/xeonvs/open-code-review-toolkit/issues/441), [current privacy guarantee](../../../security.md), [local client](../../../local.md) and [GitLab plan triggers](../../../gitlab.md#compare-a-plan-in-ci).
- [Selection and finalization](../../../../src/ocr_toolkit/review_runner.py), [plan binding](../../../../src/ocr_toolkit/analysis_plan.py), [Analysis projection](../../../../src/ocr_toolkit/review_analysis.py), [debug bundle](../../../../src/ocr_toolkit/review_debug.py) and [MR rendering](../../../../src/ocr_toolkit/posting/analysis_report.py).
- [Signal ownership](../../review_signal_ownership.md), [decision flow](../../../review-decision-flow.md) and [release policy](../../../release.md).

### User Decisions And Answers

The owner requested the additional issues in this release and flagged #450, #451 and #452 during review. GitHub lists no explicit blocking edges for these eleven issues. The dependencies below come from the current producers and readers. The owner confirmed the #452 policy and the five quality requirements below. Implementation merged through #442.

The owner authorized publication of 0.18.3 without the separate Codex Security scan and approved post-publication alignment of dev to main with an explicit lease and immediate restoration of branch protection. This exception applies only to this release. Keep all protected GitHub checks.

The owner requested separate commits by logical change, immediate review and prompt pushes to #442. Keep the existing planning history. The sequence below applies to implementation.

### Analysis decisions for #441

The owner requested a thorough investigation and a draft plan. Two decisions refine the acceptance criteria in #441. The issue's blanket token substitution and optional raw debug report are outside this plan.

**Agreed identifier rule.** Only a technical identifier independently confirmed in another selected changed file at the reviewed head can qualify. Neither the supplied plan nor an identical copy can establish independent origin. Ordinary long words do not qualify. If proof is missing, keep the current quote check.

**Agreed removal order.** Fragment → block → section. Preserve independent findings that pass the checks. Withhold the body if no useful text survives or safety cannot be established. Explain omissions separately from execution status.

**Implementation proposal.** Start at 16 characters after stripping only paired code delimiters and unambiguous external punctuation. Require an exact, case-sensitive token with recognizable technical syntax, including the complete configuration assignment in the regression case. Preserve internal punctuation and values. A key alone cannot prove a different value. Reject substrings, ambiguous forms and multi-word commands. Specify and test the accepted grammar before enabling any exception.

### Handling plan quotes

After mandatory Analysis DLP, find protected matches across the entire report. Check the entire document supplied through `--plan` even if it is brief or contains only a single identifier. Map normalized positions to original Markdown. Exempt only matches confined to a proven token and its formatting. Check for surrounding prose before merging overlapping protected spans. Account for repeated occurrences separately.

1. **Fragment.** Replace an explicitly delimited, self-contained quote with a localized notice only when the independent observation remains intact. Keep its wording verbatim. Never splice a condition, negation, conclusion, command or link.
2. **Block.** If the fragment is unsafe to isolate, omit the paragraph, list item with its children or entire fenced block. Remove a row only when the table remains valid and its headers still apply. Otherwise omit the table.
3. **Section.** If a heading or ambiguous structure makes blocks dependent, omit the affected section through its descendants. Preserve independent siblings. Cover both sides of a match spanning units.

Recheck the assembled body, including all joins, for plan matches and DLP before storage and signing. Each retry must remove more original content within a fixed work bound. On exhaustion withhold the body and distinguish incomplete verification from a confirmed quote. Never ask the model to rewrite text.

Use the same verified body for local and GitLab output. Share the transformation of model content between validation and rendering. At review time, account for the final request and budget fields before signing. Test both languages, emoji settings, escaping, headings, fences and UTF-8 truncation close to the note limit. Verify that every supported posting variant stays within the checked projection. Posting must not reopen the plan. Retain independent checks on the publication body and complete note.

### Completed Baseline State

**Reporter evidence from #441.** Toolkit 0.18.2 with OCR 1.14.15 reviewed a local merge range. All 31 changed files were selected, including the plan and a README. Keep these observations separate.

| Run | What it establishes |
| --- | --- |
| Original with plan | Analysis completed, text filtered, comparison unavailable. Primary Review DLP passed. The cause of the Analysis decision is unknown. |
| Without plan | A budget-limited partial report was admitted. Offline matching found seven distinct 32-character windows at 13 positions across two mentions of one 35-character assignment. The changed README used bare text. |
| Instrumented repeat with plan | Analysis DLP passed. The same seven windows matched one inline assignment in a table outside the four-part comparison. The plan check withheld the report. This was a new model response. |

**Source review at `f544283` on aligned dev and main.** These observations come from code and existing tests. No private input is needed for reproduction.

- [x] WQ-00 — [The matcher](../../../../src/ocr_toolkit/analysis_plan.py) normalizes whitespace and rejects the whole plan, a complete line of 16–31 characters or any 32-character window. Markdown delimiters and nearby spaces count. Both filters can remove Markdown and set `report_state: filtered`. The MR fallback can attribute either decision to publication.
- [x] [Finalization](../../../../src/ocr_toolkit/review_runner.py) invokes `admit_analysis` and `AnalysisPlan.bind` before validating the native range and selection. Ordinary local ranges without gitlink changes can lack a projection and a populated `selected_diff`. The admitted plan holds text only. Neither that field nor the plan digest alone identifies a changed plan file whose checkout and reviewed blob differ.
- [x] [Local descriptions](../../../../src/ocr_toolkit/review_analysis.py) use the same filtered label. The primary Review decision excludes the extracted Analysis. The [debug journal](../../../../src/ocr_toolkit/review_debug.py) can fingerprint supplied strings. Raw Analysis output, stderr and trace are deliberately omitted from the bundle.
- [x] [GitLab delivery](../../../../src/ocr_toolkit/posting/analysis_job.py) renders after job authentication. The [renderer](../../../../src/ocr_toolkit/posting/analysis_report.py) checks the body and assembled note separately. Size truncation and the final labels-only fallback are distinct from review-time withholding.

### Additional baseline and dependencies

| Topic | Verified in the checkout | Consequence for delivery |
| --- | --- | --- |
| #443 | [EvidenceStore.read](../../../../src/ocr_toolkit/evidence/store/core.py) calls the reader without the [scoped snapshot](../../../../src/ocr_toolkit/evidence/store/values.py). [MCP](../../../../src/ocr_toolkit/evidence/mcp.py) measures both evidence and optional context in one interval. | Measure the two stores separately. The reporter's CI timings do not establish the context share or a speedup here. Preserve #422 discovery before loading. |
| #444 → #449 | [Posting](../../../../src/ocr_toolkit/posting/workflow.py) starts before the transaction. [GitLab transport](../../../../src/ocr_toolkit/posting/gitlab.py) retries GETs and uses separate single-attempt writes. [Progress](../../../../src/ocr_toolkit/review_progress.py) announces selected milestones and emits periodic waits. | Measure the whole post command. Freeze a log fixture before consuming timings. A heartbeat is an observation within a phase. |
| #448 → #445 | [Guide text](../../../../src/ocr_toolkit/posting/formatting.py) is literal English. The workflow revalidates [ordinary coverage](../../../../src/ocr_toolkit/review_coverage.py) against Git and sets partial status for any exclusion before both summary branches. | Establish shared localized rendering first. Use the verified reason counts, including preview-only exclusions. Never infer binary status from extensions. |
| #447 → #446 | [The runner](../../../../src/ocr_toolkit/review_runner.py) validates additive failure details. [Receipt validation](../../../../src/ocr_toolkit/review_receipt.py) requires exactly state and failed. [Approval](../../../../src/ocr_toolkit/posting/approval.py) returns at the first blocker. | Version the receipt and settle which failures block approval before enumerating reasons. Retest #441 signing and same-job recovery on the new ordinary receipt. |
| #445, #446, #448 → #449 | [Title parsing](../../../../src/ocr_toolkit/telemetry/publications/summary.py) infers outcome from displayed text. [Metrics](../../../../src/ocr_toolkit/telemetry/publications/metrics.py) require one coverage declaration and retain only approval state. | Test each new rendered summary against the reader in the same change. A completed title cannot upgrade technical coverage. Count each primary refusal once. |
| #449 independent parts | [Attempts](../../../../src/ocr_toolkit/telemetry/collection/attempts.py) omit queued duration. [Delivery](../../../../src/ocr_toolkit/telemetry/metrics/delivery.py) calls the whole pre-start interval queue. [Pricing](../../../../src/ocr_toolkit/telemetry/metrics/cost.py) prefers recorded models and rejects unsafe fallback. | Queue and pricing can start independently. Preserve older estimates, source labels and unknown values. |
| #441 → #450 | The [runner](../../../../src/ocr_toolkit/review_runner.py) builds a [projection](../../../../src/ocr_toolkit/evidence/gitlink_projection.py) early for a changed submodule pointer and during Analysis isolation for an ordinary range with eligible reuse. The [private view](../../../../src/ocr_toolkit/evidence/analysis_view.py) separately assumes a direct Git directory. [Artifact routing](../../../../src/ocr_toolkit/evidence/artifacts.py) already reads worktree pointers for locks. | Retest #441 selection proof against the isolated view. A valid lock directory alone cannot establish the common object store. No dependency on telemetry or the approval policy. |
| #450 → #451 | [LocalReuse.begin](../../../../src/ocr_toolkit/local_reuse_files.py) invalidates newly assigned work before dispatch. [Incremental admission](../../../../src/ocr_toolkit/local_reuse_session.py) withholds all fresh completions on filtered output. Worktree support makes the same transition reachable in a second layout. | Use the direct checkout first and repeat the eligible case in a linked tree. Keep changed gitlinks outside reuse. |
| #451 ↔ #452 | The [numeric detector](../../../../src/ocr_toolkit/context/dlp/numeric.py) consumes the date and adjacent digits as one candidate. [Publication](../../../../src/ocr_toolkit/review_runner.py) can omit a finding and leave only aggregate counts. | Test #451 with a genuine synthetic rejection first. A date fix must not hide a broken history transition. Repeat with an admitted date and with an independent rejection after #452. |

### Current Work Queue

- [x] WQ-18 — For REQ-018, start before WQ-01. Freeze the historical cases and inverse controls, identify coverage gaps and establish the baseline before changing behavior. `done`
- [x] WQ-01 — For REQ-001 and REQ-006, reproduce the shared identifier, genuine quote and independent DLP cases using synthetic Git history and controlled OCR responses. Capture the old outputs first. `done`
- [x] WQ-02 — For REQ-002, REQ-003 and REQ-019, record each executed check separately. Sign the reason for the final body decision. A later DLP rejection takes priority over an earlier edit. Render localized labels and test legacy and malformed results. This step works independently of any exception. `done`
- [x] WQ-03 — For REQ-004, prove the exact selection for ordinary local reviews first. Reconcile preview, native range, excluded paths and omissions before any exception. Keep private plan identity in memory from capture to finalization. Exclude its repository path, aliases and identical content even across different paths. Reuse verified head objects for workspace snapshots, gitlink projections and GitLab. Measure bounded reads and fallback behavior. `done`
- [x] WQ-04 — For REQ-002, REQ-004 and REQ-006, apply the identifier rule only with verified evidence. Follow the three removal levels, recompute comparison from surviving evidence and sign only the checked result and its omission facts. `done`
- [x] WQ-05 — For REQ-005, trace the Analysis result through installed local and GitLab clients, posting and historical readers. Update the operator contracts, release fragment and test evidence. Repeat the signed handoff check after WQ-10. `done`
- [x] WQ-06 — For REQ-007, profile synthetic reads, scope redaction to one read and compare redacted output. Independent of #441. `done`
- [x] WQ-07 — For REQ-008, instrument the CLI and transport, verify totals and freeze the timing format. Independent of #443. `done`
- [x] WQ-08 — For REQ-012, move all guide templates into packaged catalogs. Test both languages and legacy parsing. `done`
- [x] WQ-09 — For REQ-009, use the localized guide from WQ-08 and verified exclusion counts in both GitLab summary branches. Preserve technical outcomes in telemetry. `done`
- [x] WQ-10 — For REQ-011, qualify the two native error forms, version the ordinary receipt and test failure accounting, historical readers and approval authority. `done`
- [x] WQ-11 — For REQ-010, collect grouped policy reasons using WQ-10. Test the interaction with WQ-09 and both posting branches. `done`
- [x] WQ-12 — For REQ-013, add queue and pricing data independently. Integrate the WQ-07 timing format, WQ-09 coverage and WQ-11 reasons into collection, updates, offline reports and the browser demo. `done`
- [x] WQ-14 — For REQ-015, reproduce both linked worktree paths, make refusals actionable, then verify the common store and private Analysis view end to end. Run before the existing WQ-13 integration check. `done`
- [x] WQ-15 — For REQ-016, REQ-019 and REQ-020, reproduce two consecutive runs. Explain fresh history eligibility and distinguish the next selection from finding carry. Verify both languages, actual outputs and docs. `done`
- [x] WQ-16 — For REQ-016, qualify selective file completion before projection loses attribution. Keep the conservative outcome wherever independent completion cannot be proved. `done`
- [x] WQ-17 — For REQ-017 and REQ-018, admit all six #452 forms and revise the bare-date expectation from #358. Exercise real omission and admission across audit, publication and a subsequent review. `done`
- [x] WQ-19 — For REQ-018, REQ-019 and REQ-020, verify the decision contracts, enforce route selection and reconcile the corpus, installed clients and multi-run evidence before WQ-13. `done`
- [x] WQ-20 — For REQ-021, reproduce transport-only Git override refusal on the ordinary local path. Bind the same child settings to preview, startup and execution. Check the installed client and a bounded live range. `done`
- [x] WQ-22 — For REQ-023, classify repeated publication rejections and verify bounded package-version evidence with labeled controls and a frozen-tree replay. `done`
- [x] WQ-21 — For REQ-022, audit the active guides and examples against current commands, operator settings, runtime decisions and workflows. Verify corrections with documentation tests and link checks. `done`
- [x] WQ-24 — For REQ-025, trace HTTP response ownership on Python 3.14 and verify the actual failure and cleanup paths. `done`
- [x] WQ-25 — For REQ-026, reconcile the historical observations on the pinned tree, fix demonstrated recurring false positives and verify changes in both roles. `done`
- [x] WQ-23 — For REQ-024, inspect resolved changes and update dependencies in a dedicated commit after the DLP regressions found during the upgrade are covered. Verify imports, packaging, audit and quality on the locked set. `done`
- [x] WQ-13 — For REQ-014 and REQ-020, verify each implementation commit was reviewed and pushed as it became ready. Review the combined range, verify installed delivery, reconcile documentation, Towncrier fragments and the milestone, and resolve outstanding findings before requesting readiness. `done`

### Commit and review sequence

Each row is a proposed independently passing commit. Include the relevant tests, translations, documentation and release fragment with the behavior they describe. Keep a producer and the readers it changes together. Split further if a smaller change is independently useful and testable. Do not accumulate completed rows locally. Test names below refer to modules under `tests/` and supplement the applicable [repository routes](../../../../AGENTS.md).

| Order | Work and boundary | Focused checks before push |
| --- | --- | --- |
| 1 | WQ-18. Establish historical DLP expectations and pair benign cases with protected neighbors before any product change. | Existing DLP, audit, publication and property suites. Record baseline discrepancies separately from intended outcomes. |
| 2 | #441 WQ-01/02. Capture the old collision, distinguish rejection stages and add safe diagnostics across all outputs. Keep strict filtering. | `test_review_analysis`, `test_analysis_report`, `test_review_runner_publication_boundaries`. Reject fabricated reasons and preserve legacy results. |
| 3 | #441 WQ-03/04. Bind independent evidence to the exact selection and admit only proven technical tokens. Keep residual quotes protected. | `test_analysis_plan`, `test_review_coverage`, `test_workspace_review`. Compare a plain range with excluded and copied sources. |
| 4 | #441 WQ-04/05. Remove quotes selectively, recheck rendered variants and sign the surviving result. | `test_analysis_plan_wire`, `test_analysis_report`, `test_installed_policy_e2e`. Check joins, marker-only comparisons, actual note readback and retries. |
| 5 | #443 WQ-06. Scope one secret snapshot to the full evidence read. | `test_evidence_store`, `test_evidence_mcp`. Compare cold reads, rejection, environment changes and first versus second call. |
| 6 | #444 WQ-07. Time the command and count transport attempts. Freeze a synthetic log fixture. | `test_posting_freshness`, `test_gitlab_provider`, `test_posting_v11_flow`. Compare counters with the HTTPS peer on success and failure. |
| 7 | #448 WQ-08. Localize the reviewer guide and embedded coverage. | `reporting/test_report_catalogs`, `test_posting_helpers`, `test_telemetry_publications`. Compare English output and Russian rendered text. |
| 8 | #445 WQ-09. Present verified binary exclusions and preserve the technical outcome in the reader. | `test_review_coverage`, `test_posting_v11_flow`, `test_telemetry_publications`. Check mixed exclusions, retained discussions and zero approval writes. |
| 9 | #447 WQ-10. Qualify the two native failure forms and record exact-version support without changing approval. | `test_ocr_compat`, `test_ocr_qualification_boundaries`, `test_native_capabilities`. Verify actual result details and negative forms. |
| 10 | #447 WQ-10. Switch the ordinary receipt producer, validation, readback, policy and presentation together. | `test_review_runner`, `test_ocr_result_contract`, `test_posting_approval`, `test_installed_policy_e2e`. Recheck #441 on the new receipt and #445 with a miss. |
| 11 | #446 WQ-11. Explain secondary blockers without changing the decision. | `test_posting_approval`, `test_posting_v11_flow`, `test_telemetry_publications`. Compare decisions, provisional and final notes. |
| 12 | #449 WQ-12. Carry closed primary refusal codes from publication to both reports. | `test_telemetry_publications`, `test_telemetry_operations`. Cover unknown and duplicate lines, including old notes. |
| 13 | #449 WQ-12. Split runner queue and other pre-start wait per attempt. | `test_telemetry_collection`, `test_telemetry_metrics`. Verify missing, inconsistent, fractional and retried jobs. |
| 14 | #449 WQ-12. Add dated model assumptions and separate pricing provenance. | `test_telemetry_metrics`, `test_telemetry_results`, `test_installed_policy_e2e`. Verify precedence, dates, lookup and offline totals. |
| 15 | #449 WQ-12. Add opt-in job timing collection, recovery and Operations distributions. | `test_telemetry_collection`, `test_telemetry_operations`, `test_telemetry_demo`. Verify consent transitions, zero trace calls by default and no raw text retained. |
| 16 | #450 WQ-14. Reproduce the two projection paths, explain linked worktree refusals in the CLI and report and correct the guide. | `test_local_cli`, `test_gitlinks`, `test_installed_policy_e2e`. Check preview failure separately from the early gitlink stop and test which alternatives apply. |
| 17 | #450 WQ-14. Share verified Git layout resolution across projection and private view. Update success cases, refusal tests and docs together. | `test_analysis_view`, `test_gitlinks`, `test_local_reuse`, `test_analysis_plan_wire`, `test_installed_policy_e2e`. Verify a real linked checkout, input drift, baseline readback and workspace isolation. |
| 18 | #451 WQ-15. Explain history eligibility in the current run independently of checkpoints. | `test_local_incremental`, `providers/test_local_artifact`, `reporting/test_report_catalogs`. Compare console, Markdown and private result before and after delivery failure. |
| 19 | #451 WQ-15. Derive full-review and finding-carry reasons from their actual decisions. | `test_local_reuse`, `test_local_incremental`. Contrast zero matches after filtering with a real count change against the same prior review. |
| 20 | #451 WQ-16. Save only independently proven fresh file completions after filtering. | `test_local_reuse`, `test_local_continuation`, `test_installed_policy_e2e`. Inspect actual model assignments on the next run, including retained origins, ambiguous attribution and interrupted writes. |
| 21 | #452 WQ-17. Share bounded date interpretation across publication views and offline replay. | `test_dlp_date_ranges`, `test_dlp_publication_edges`, `test_dlp_audit`, `test_review_runner`, `test_local_reuse`. Verify both sides of the privacy boundary and rerun the two-review scenario. |
| 22 | WQ-19. Enforce the cross-cutting regressions in repository instructions and validation. | `test_instruction_routes`, instruction contract, applicable quality and workflow tests. Verify the actual cases executed and reconcile the final evidence matrix. |

For rows 12–15, deliver snapshot compatibility, both localized outputs and the corresponding demo/browser checks in each row. WQ-13 is an integration check. Any correction gets its own scoped commit with regression coverage as soon as it is ready.

**Per commit.** Follow [qualification stages](../../../development.md#qualification-stages). Inspect the staged diff and generated result, including one valid case and a distinct failure at the changed boundary. Run affected tests, static checks and repository-wide Ruff format verification for Python. Fix findings and recheck before committing. Inspect the resulting commit against its parent. Apply the [pre-push checks](../../../development.md#dependency-audit-before-push), including dependency and Actions freshness, dependency audit and redacted secret scanning. Push the ready commit immediately to #442, verify the remote SHA and inspect the checks for that SHA. Keep CI failures visible and address them promptly. A draft check that skips source jobs cannot establish runtime acceptance.

**Review after integration.** Reconcile each issue against the full PR diff and actual outputs. Inspect the approval and telemetry paths together. Review new and corrected code in context, record the disposition of each finding and test the original failure. Run the aggregate quality gate on the final runtime head. Keep exact reviewed revisions, relevant results and outstanding gaps in this plan or the PR without private artifacts or per-command logs.

### Local Toolkit review budget

Use semantic review and focused tests on every commit. For targeted OCR follow-up on fixes, use a fixed base and eligible `--reuse` with Analysis and diagrams off. Budget for possible full selection before invocation because reuse can fall back automatically. If that would repeat expensive unchanged work, narrow the review to the correction. Check newly reviewed, carried, skipped and unfinished files.

The single WQ-13 full-range invocation below is historical. It ran on f544283..79e256c with native ChatGPT, no plan, low effort and `OCR_REVIEW_DIAGRAM_MODE=local`. The [repository Rules](../../review-rules.json) preview and separate test disposition are recorded below. Do not schedule another full pass. The separate WQ-20 check covered e219d60..982546f only.

- Use `--analysis --analysis-max-tokens-budget 1300000` before the separator and `--max-tokens-budget 0` after it. Zero leaves the primary Review uncapped. This is a run-specific decision and leaves the product defaults intact.
- [0.18.1](2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md) completed Analysis at 621,405 tokens. The larger completed run in #441 used 1,008,644. The initial Analysis estimate allows about 29% above the latter. It is a soft limit. The final request can overshoot. Reassess the estimate against the actual selected range before dispatch.
- [0.18.2](2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md) used 17,010,452 primary tokens for 86 selected files. Use the actual preview to estimate scale separately from Analysis. File count alone cannot guarantee spend. No automatic full rerun.
- Inspect the terminal result, real diagram, admitted findings, auxiliary reads, stop reasons, delivery and comparison evidence separately. Record supported claims, conflicts, inferences and unknowns by manual review. Only controlled API runs with plan input can demonstrate the comparison field here. Preserve explicit gaps if Analysis privacy controls limit diagnosis. Verify fixes with focused regressions and scoped review. Record any material gap before repeating a full pass.

### Locked Decisions

The owner approved all six #452 examples with additional protection, including a bare hyphenated count and date. The owner also requires the following five quality controls. Implement each behavioral check alongside its change. Row 22 verifies their combined enforcement.

No inferred cause for historical `filtered` results. A matching identifier proves shared content at most. It cannot establish where the model learned it. The model cannot supply its own proof or authorize disclosure.

### Required quality controls

1. **Shared DLP interpretation.** Reuse the production numeric, calendar, markup and source-proof owners across publication and offline audit. Interpret complete technical values with the authority available to that field. Do not grant a code-only exception to prose. Extend the [causal review](../../dlp_causal_review.md) with the issue, expected outcome, proof and nearest protected counterexample for each family. Keep fixtures and annotations out of runtime policy.
2. **Independent outcomes.** For #441 and #445–#452 where applicable, vary execution, coverage, disclosure, local history, strict finding carry, continuation and approval independently. For example, an Analysis omission cannot invalidate a safe primary result. A filtered primary result cannot grant approval. A finding withheld from one file must not invalidate an unrelated proven completion. Verify the conservative fallback for unknown attribution.
3. **Reasons at the decision point.** Define the owner, closed code, precedence, minimal safe facts and consumers in [signal ownership](../../review_signal_ownership.md). Propagate those facts to applicable JSON, localized console, Markdown, GitLab and telemetry readers. Exercise concurrent causes, unexecuted checks and absent legacy fields. Never reconstruct a cause from presentation, persist rejected content or treat a decision to attempt a write as proof of success.
4. **Successive runs.** Use a controlled peer to compare the eligible full selection with the exact files actually submitted after an edit. Reconcile reviewed, skipped, carried, resumed and unfinished work without double counting. Record avoided file reviews against the same selection, with no inferred token savings. Check interruption, real filtering, repeat filtering and recovery. Keep an always-running deterministic test and a separate installed CLI case with qualified OCR.
5. **Mandatory checks.** Update [AGENTS.md](../../../../AGENTS.md), [development](../../../development.md), [decision flow](../../../review-decision-flow.md) and [test evidence](../../test_evidence_matrix.md). In [route tests](../../../../tests/test_instruction_routes.py), prove that changes to DLP, publication, local history and reporting each select their actual behavior tests. Verify local and hosted execution separately. Missing mandatory results block acceptance.

**Historical DLP qualification.** Inventory the existing regressions before adding fixtures. Include numeric formats, versions, addresses and dates (#248, #292, #314, #338, #358, #452), credential references and source identifiers (#251, #282, #337), presentation and encoded material (#253, #286, #297), publication accounting (#250, #339) and MCP vocabulary (#427, #429). Deduplicate by expected behavior while retaining distinct roles and issue links. Use synthetic data only in the repository. Add minimized regressions for newly confirmed failures and correct their shared cause in independently reviewed commits.

- Establish expected outcomes independently of the current detector. Separate known defects such as #452 from intended protections. For each family, vary boundaries, punctuation, formatting, Unicode, truncation and adjacent material in both orders. Exercise whole units and lines, source proof present and absent, rendered output, code and prose. Verify unaffected siblings, final delivered contents and rejection reasons. Include bounded work and limit failures.
- Use the existing [property campaign](../../../development.md#property-and-corpus-checks) with 100 examples per property in CI and the 1,000-example local profile with independent seeds for affected DLP properties. Retain minimized synthetic failures as ordinary regression tests. Do not count generated variants as independent real incidents.
- Run [offline replay](../../../dlp-audit.md#replay-and-compare) against the same authenticated inputs, profile and secret set before and after, including previous passes. Use the toolkit and controlled fixture corpora. Keep any separately authorized private replay local. Review every changed admission, rejection, reason and proof. Incomplete or incomparable runs cannot pass. Record unavailable historical evidence separately.
- Exercise the installed `ocr-ci dlp-audit` commands end to end. Scan, classify exact rejected roles with `annotate`, rescan the snapshot and `compare`. Keep both clear controls and an independent phone on separate lines. For the ten-line #452 fixture require all six previously rejected benign lines to pass in both roles, all three clear lines to stay admitted, and the phone line and whole file to remain protected in both roles. Expect 12 newly admitted role observations, four remaining rejections, no rejected benign cases, no untriaged changes or lost protections and exit 0. Check positive protection controls directly as well. A sensitive input missed by both versions cannot be discovered by comparing rejection sets alone.
- For each labeled family and role report benign cases rejected / benign cases tested and protected cases admitted / protected cases tested, both counts and percentages. Report unresolved cases separately and empty samples as unavailable. Require zero unexpected losses of protection, zero false blocks on required benign cases and no unexplained transitions. Keep line and branch coverage separate, with the existing floors and 95% goal.
- Verify the required native source and installed wheel and sdist scenarios on the candidate revision with the qualified binary and controlled peers. Check explicit passing selectors for local reuse and GitLab publication. The current [coverage job](../../../../.github/workflows/ci.yml) excludes the installed module and draft checks defer runtime jobs. Require actual installed runs before readiness. A skipped case, mocked-only run or successful collection cannot establish native behavior.

### Verification

The owner requested a single dependency commit in this PR instead of the usual separate upgrade PR. Keep runtime constraints and Actions pins unless evidence requires a change. Isolate the warning reproduction on 239c64f from the dependency update. Trace allocation without logging arguments, bodies or credentials. Verify the corrected client against a controlled peer and the ordinary test suite. For DLP use the retained private reports and the exact 982546f source. Verify identity before joining lines, review changed decisions independently and keep ambiguity protected. Do not equate synthetic sensitive fixtures or whole-document limits with false positives. Compare the same baseline with dependencies and rule changes distinguished. Revert a failing layer independently and preserve all previous decisions.

**WQ-22 — DLP follow-up.** Snapshot the committed public tree at 982546f in separate test and non-test runs. Compare every changed decision using the same snapshot. The largest non-test line cluster is the normalized phone detector in package artifact URLs and specifiers. Require a complete typed entry and a validated calendar version before interpreting that exact candidate as technical. Do not exempt a file, registry, single bare version, arbitrary URL or general dotted sequence. Preserve source, markup, contact and independent secret checks. Exercise positive, near-miss and neighboring sensitive values in both roles. Retain the strict decision if the evidence is ambiguous. A second live investigation is optional and cannot establish the false-positive rate.

**WQ-20 — ordinary local range and commit.** The previous no-plan run used native ChatGPT and skipped Analysis with `git_view`. Ordinary runs bypass the private view for reuse and changed gitlinks. Test a complete indexed batch of HTTPS credential and HTTP settings with transports and lazy fetch disabled. Only omit a fully recognized batch inside the child. Keep unknown, mixed, malformed and source-affecting settings intact for native refusal. Do not clear the host environment, change repository configuration, broaden the approval rules or retry the full PR. Compare actual provider stages, committed contents, local output and the original environment. Verify plan transport separately and rerun the six-job matrix. Revert the narrow child change if it changes source selection.

**Acceptance cases.** Use synthetic inputs in the existing plan, runner and posting tests.

| Case | Expected observation |
| --- | --- |
| Plan and report use `EXAMPLE_REVIEW_TIMEOUT_SECONDS=1200` in backticks. A selected README contains the bare assignment. | Preserve the report unchanged, including in a table and next to punctuation. Test one and two mentions, overlapping windows and a shorter token reaching 32 characters only with formatting. |
| An ordinary long word appears in the plan, report and another selected file. | Keep the original quote check even when the word is formatted as inline code. |
| Only the plan qualifies by content. Another occurrence is excluded, omitted, deleted, unchanged, binary, a symlink or present only in the live checkout outside the reviewed snapshot. | No independent proof. Keep strict matching. Cover a tracked plan edited since the reviewed head, copied blobs, aliases and missing, stale or over-budget evidence. |
| A report repeats the whole plan, a protected line or surrounding prose as well as a shared token. | Remove the protected material while retaining unrelated observations. Exercise 15/16/31/32 boundaries, whitespace, Unicode, multiple tokens, substrings and a second independent quote. Protect even a short whole plan. |
| Fragment. A delimited quote follows a separate observation in the same paragraph. | Replace only the quote. Preserve the observation verbatim and count the omission once even if many windows overlap. |
| Block. Removing a quote could invert a condition or leave a broken link, list, table or code fence. | Remove the smallest intact block that preserves meaning. Check nested items, table headers, code fences and untouched adjacent blocks. |
| Section. The quote is in a heading or spans dependent blocks with ambiguous boundaries. | Remove the affected section and descendants. Keep the next independent sibling. |
| Removal creates a new match across a join or the report contains only protected text. | Recheck every join and rendered variant. If nothing useful passes, omit Markdown and show only safe status, reason and accounting. |
| A comparison category contains only an omission notice, or the plan was never delivered. | Set `plan.comparison` to `unavailable`. Require delivery, one comparison heading and substantive content in Supported, Conflicts, Inferences and Unknown in order. Preserve `reported` for an intact comparison after an unrelated omission. |
| Analysis DLP rejects text that also overlaps the plan. | DLP wins. The plan check did not run. Keep status, declared completion, stop reason and usage independent. No Markdown and comparison unavailable. |
| No plan was supplied, the report is missing, or a later DLP check rejects an edited body. | Record which checks actually ran. Do not invent a quote rejection for an absent input. Withhold a rejected edit even after successful quote removal. |
| DLP admits the body but the plan rule removes content. | Show a distinct plan reason and count actual omissions, not matching windows. Primary Review admission, execution outcome and stop reason stay unchanged. |
| The body passes locally but GitLab rejects the body or assembled note. | Identify publication only for a rejection there. Keep ordinary truncation distinct. Legacy filtered results use a neutral fallback. Tampering with signed facts fails verification. |

- **REQ-001 and REQ-004.** Extend `tests/test_analysis_plan.py`, `tests/test_analysis_plan_wire.py` and range/workspace coverage. Verify both bare and formatted tokens, wrapped prose, a plan supplied from outside the repository and a plan changed alongside a README. Compare old and new decisions on a synthetic corpus. Include repeated prefixes, ordinary words, distinct values for one key and prose interrupted by several shared identifiers. Reject broad substring masking and collisions from a shared placeholder.
- **Resource limits.** Test repetitive input at the existing plan limits (512,000 bytes, 8,192 lines) and Analysis limits (64,000 characters, 256,000 bytes, 4,096 lines). Bound object reads, candidate count, matching and rechecks. Missing identifier proof keeps strict matching. An unfinished safety check withholds the body.
- **REQ-002 and REQ-006.** Propose an optional Toolkit-owned `report_filter` for confirmed `dlp` or `plan_quote` decisions. Keep incomplete verification distinct. Distinguish a redacted body from a withheld body and from an execution stop. Bind the facts under the existing job HMAC. Verify `tests/test_review_analysis.py`, `tests/test_analysis_report.py`, catalog parity, installed output in both languages and same-job draft/public delivery. Exercise complete, partial, missing, failed, old and unknown states, a fresh label, retries and final-note DLP. Keep telemetry compatible with the placement of the stop reason and accounting. Do not copy native reason strings into output.
- **Existing regression to revise.** In [the native workspace echo test](../../../../tests/test_analysis_plan_wire.py), `test_native_plan_echo_stays_out_of_artifacts` currently requires an intact comparison to disappear along with the quote preceding it. Preserve all leak assertions across JSON, Markdown, stderr and console. Require the independent observation and comparison to survive. Keep a separate all-unsafe test for full withholding.
- **REQ-003.** Check `--debug-dir` with and without a plan, DLP enabled and disabled, and a full decision journal. Propose fixed stage outcomes, allowlisted detector/reason codes and bounded match counts or lengths. Do not send rejected text to the general fingerprinting helper. Assert absence of plan/report snippets, rejected-value digests, paths and raw trace data in the new diagnostics. Test that diagnostic failure cannot change admission.
- **REQ-005.** Reconcile security, configuration, local, operations, GitLab, decision flow and signal ownership documentation. Explain mandatory Analysis DLP with either setting of `OCR_DLP_ENABLED`. Check the installed CLI, serialized MR flow, historical telemetry parsing, focused branch coverage and applicable quality gates. Record actual percentages and skipped native cases separately. Test explicit `--analysis --plan FILE` and label-triggered `--plan FILE` with and without a fresh request. Confirm no plan read or extra spend on an inactive label.

### Release acceptance beyond Analysis

**#443 — Evidence read performance.** Profile a synthetic store of about 1,000 records under small and 200-variable environments. Measure cold reads outside the collection and write scopes. Count one snapshot per populated read across records, keys, diagnostics and deltas. Compare redacted JSON, environment-secret matches and rejection of unsafe records against the baseline. Change the environment between reads and exercise exceptions to detect stale state.

Measure context separately before sharing a snapshot there. Verify the MCP transition from initialize and listing without a load to one validated load at the first valid call and reuse at the second. Keep lazy loading unless a separate experiment proves a remaining benefit and preserves fast discovery, single validation, first-call ordering and cleanup on failure. No wall-clock threshold in unit tests.

**#444 — Posting measurements.** Start a monotonic timer at the post entry point before configuration. Include cleanup, Analysis delivery and recovery. Emit one fixed-format line even on late failure. Partition snapshot, drafts, publishing, readback, summary, approval and remaining work without overlapping time. Sum exclusive durations within rounding tolerance. Timing output failure must leave the exit code and publication unchanged.

Count outbound HTTP attempts by stage and in total, including GET redirect follow-ups, detailed writes and the separate [freshness](../../../../src/ocr_toolkit/posting/freshness.py) → [provider](../../../../src/ocr_toolkit/providers/gitlab.py) requests. A rejected redirect adds no follow-up. GET retries and sleep are subsets. Approval polling is separate. Preserve write-once behavior. Compare an HTTPS peer's observations with a controlled clock and delayed responses. Cover rate limits, server failures, zero comments, both delivery modes and unsuccessful exit. Exclude URLs, bodies, identifiers, paths and raw errors.

**#448 and #445 — GitLab presentation.** Route every guide, security, visibility and focus template through EN/RU catalogs. Reuse localized coverage, preserve default English, ranking, escaping, snippets, model prose and machine fields. Check long Russian output against note limits. Test no findings and multiple findings, a security signal, omissions and retained findings. Keep exactly one technical coverage declaration.

Show completed text review with a separate binary count only when selected work is nonempty and fully completed, verified exclusions are nonempty and entirely binary, and no other limitation applies. Test two completed items plus one binary exclusion in both languages. Add localized reason totals to Technical details without changing the coverage line. Preserve skip, mixed or unknown exclusions, Git links, warnings, reuse, failures, waivers, budget stops and filtered publication. Keep the underlying partial coverage, previous discussion retention and approval refusal. Round-trip new and historical summaries through telemetry without counting binary exclusions as reviewed.

**#447 — Approval policy boundary.** First reproduce missing-file and past-EOF responses with controlled native probes per qualified OCR version. [Comparison probes](../../../../scripts/ocr_qualification/comparison.py) check tool responses. They do not prove the exact failure details in the final result. Test classification before those details are discarded. Require verified additive telemetry, `file_read`, an exact qualified form and consistent path, revision and range evidence. Reject similar text, a different tool, version drift and mixed or inconsistent failures. Never persist raw paths or errors in new fields.

Propose ordinary receipt v16 with a verified integer `read_misses` between zero and `failed`, null otherwise. Carry validated missing-file and past-end subtotals together so posting can explain the total after raw details are discarded. Reject booleans, bad bounds, contradictory subtotals and non-null unverified counts. Preserve total failures and check diagram failures against the original total. Require disjoint counts and `read_misses + diagram.failed_calls <= failed`. Report the two miss kinds in the console and Technical details.

Freeze the v9–15 shapes, retain partial v14 and check v15 integrity, DLP, migration and historical readback separately from current posting authority. A historical v15 result must never authorize a current write. Test a mismatched producer and reader, including the refusal before any mutation. Exercise [result loading](../../../../src/ocr_toolkit/ocr_result.py), receipt validation, Analysis, freshness and the final GitLab approval write.

For an otherwise eligible review with automatic approval enabled, the proposal discounts only verified read misses. A single genuine failure beyond the diagram allowance still blocks approval. A missed reference may hide relevant context. Compare both outcomes on an otherwise clean review and verify zero approval writes for every remaining blocker.

**#446 — Refusal explanations.** Keep exactly one primary approval line and its current ordering. On valid, protected, ordinary reviews with authoritative coverage and approval enabled, collect remaining causes from the same policy and original findings before suppression or caps. Group exclusions with their dependent partial outcome and group finding checks by count, severity and category. Omit the primary group from the additional line. Preserve independent causes, including budget, degraded context, omissions and warnings. Separate valid blocking values from malformed inputs. No extra reasons for disabled, unprotected, invalid, noncurrent or missing-manifest cases.

Test a genuine tool failure first, followed by exclusion and two above-low findings. Replace that failure with a qualified read miss and verify exclusion becomes primary. One medium finding alone must report its count without claiming malformed data. Test three versus four otherwise eligible findings, invalid severity and category, and an invalid receipt. Compare provisional and final notes and assert identical eligibility with and without the explanation layer.

**#449 — Telemetry.** Extend [collection](../../../../src/ocr_toolkit/telemetry/collection/attempts.py), snapshot and report readers, both offline outputs and the Operations view together. Test each dimension independently.

1. Keep only allowlisted primary refusal codes. Two known reasons and an unknown one yield three counts of one, including `other`. Ignore guide text and reject duplicate declarations. Keep additional blockers separate from the primary denominator.
2. Make job trace reads an explicit collection opt-in. Default and offline modes make zero trace requests. Limit reads to verified review jobs on the bound host. Bound bytes, time, attempts and parsing. Keep only fixed counters and timings, never trace content in files, diagnostics or resume state. Handle missing permissions, expired logs, conflicting samples and truncation without failing unrelated metrics. Separate elapsed milestones from repeated waits, and store read from time to readiness. Show median, p90 and sample coverage only for supported intervals. Never sum cumulative timers or invent the duration of an unseen final phase.
3. Keep total pre-start wait. Use a valid `queued_duration` for the runner and subtract it per job before aggregation. A 600-second wait with a 3-second queue leaves 597 seconds of other pre-start wait. Earlier stages are one possible cause. Missing or inconsistent timing leaves the split unavailable.
4. Support a validated operator model with optional inclusive UTC date bounds for otherwise unrecorded models. Prefer a recorded model, then an in-range explicit assumption, then current project configuration. Never override rejected identities. Distinguish unavailable model, usage and rates without inferring why permissions failed. Label assumptions separately, include them in catalog lookup and respect `--no-costs`. Test both date edges, out-of-range results, updates and resumed collection.

Use bounded text handling for traces alongside the [JSON transport](../../../../src/ocr_toolkit/telemetry/collection/transport.py). Bind job identity before reading. Treat trace lines as untrusted observations. Never infer successful startup from an elapsed counter alone. Existing startup values are maxima across events, and the read can include both stores. Confirm the success event for readiness and keep missing values distinct from measured zero.

Bind opt-in and pricing assumptions to [checkpoint identity](../../../../src/ocr_toolkit/telemetry/checkpoint.py). An old checkpoint can resume only with equivalent defaults. Reject conflicting settings before reading any trace. On an explicitly opted-in update, backfill missing observations even for [unchanged MRs](../../../../src/ocr_toolkit/telemetry/collection/merge_request.py) that normally reuse saved attempts. On a subsequent update without opt-in, retain verified prior measurements without fetching logs. Exercise opt-out → opt-in → opt-out and an interruption at each transition.

**Combined checks.** Exercise synthetic job → publication → collection → private snapshot → offline JSON and interactive HTML in both languages. Verify historical snapshots, scope changes, interrupted updates, anonymization, absent sources and duplicate data. Check operator docs, CI examples, compatibility policy, signal ownership, decision flow and release fragments. Run the relevant route tests, installed CLI and browser checks, then the aggregate quality gate. Report line and branch percentages against the 95% goal and existing floors. Separate skipped native coverage from passing tests.

**#450 — Local Analysis in linked worktrees.** The reporter observed exit 2 at preview, an empty result file and an unavailable Analysis report for `ocr-ci local range BASE HEAD --reuse --analysis` on macOS with Toolkit 0.18.2 and OCR 1.14.15. The same range succeeded without reuse and the main checkout saved a baseline with reuse. Capture these controls before changing behavior. Exercise the early changed-pointer path independently because its generic qualification stop can hide the cause.

1. Use a real `git worktree add` fixture with branch and detached heads. Resolve the checkout, its administrative directory and the common directory once per verified snapshot. Check bounded regular pointers, ownership, the reciprocal backlink, relative and absolute paths, and directory identities. Handle Git's relative `commondir` safely. Reject ambiguous layouts, symlink traversal, mismatched pointers and replacement during reads. Keep locks, state and outputs scoped to the physical worktree. Document separate Git directories and bare common repositories as outside the initial support target.
2. Read common `config`, `info/attributes`, `info/exclude`, `shallow` and objects separately from per-worktree `config.worktree` and checkout inputs. Bind all relevant inputs to projection verification and view readback. Preserve local include and conditional include refusals, object store checks for both kinds of alternates, transport restrictions and disabled lazy fetch. Keep the existing GitLab config exception scoped to its current path. Generate minimal private config, HEAD and index with a single verified alternate to the common objects. Never modify source refs, config or index.
3. Compare original and isolated preview bytes, immutable endpoints, selected files and binary exclusions. Verify before dispatch and after execution. Keep tracked attribute proof isolated from local overrides. Test conflicting metadata, stale objects, config and pointer changes between checks, and private view tampering. Stop before model execution on failed prechecks. Reject stale results after execution. Keep the last valid strict baseline, preserve pre-dispatch invalidation of assigned files and clean up private temporary state on failure.
4. Exercise the installed command with a qualified native binary and controlled provider on a supported host. Check full Analysis with eligible reuse, with and without `--plan`, then demonstrate reuse of the saved baseline on a subsequent eligible primary review. Test ordinary Analysis, reuse alone, ineligible reuse, eligible commit reviews, mixed changes with a changed submodule pointer with and without reuse, and the pointer-only no-model case. Mixed reviews must retain partial coverage without reading or fetching the submodule. Retain the direct checkout, GitLab and workspace controls. Report host-specific skips explicitly.
5. In localized output and [local guidance](../../../local.md), identify an unverifiable linked layout without leaking paths. Suggest a direct checkout at the same head. Offer omitting `--reuse` only when reuse was the sole reason for isolation and explain the lost baseline opportunity. Never retry automatically or silently drop Analysis. Update the linked worktree and reuse paragraphs, [operations](../../../operations.md#how-analysis-reads-git), [security](../../../security.md) and [decision flow](../../../review-decision-flow.md) together.

**Avoid false passes.** From WQ-03 onward, keep plain linked Analysis with a plan working without requiring a new projection. In WQ-14, prove that the eligible run really entered isolation with an incremental session and fresh selection. A fallback full run without that session cannot demonstrate reuse support. Test enabled worktree config overriding common `core.ignoreCase` and the disabled case against Git's effective selection. Reject unsupported routing instead of copying ambient config.

**#451 — From publication to the next review.** Keep separate decisions for native execution, disclosure, file history, strict finding carry and native continuation. Capture closed reasons at each decision and render them through the existing catalogs. Use [signal ownership](../../review_signal_ownership.md) to map each reason to its producer and consumers. Never infer the cause from a missing line, an empty finding list or an unrelated preview.

- Before dispatch, preserve invalidation of assigned work and the original identities of genuinely retained entries. An interruption must not bring obsolete work back. Distinguish no new completions from no history at all. In [local guidance](../../../local.md) explain filtered results, disabled or ineligible reuse, unstable inputs and recovery options.
- In the console and private Markdown, identify when publication withheld findings and prevented saving fresh history. Distinguish omitted warnings or fields from findings, private sanitization from publication loss, and filtered Analysis from filtered primary Review. Report eligibility before delivery. Only confirm a write after it succeeds. Exercise write failure separately without changing delivery order or misreporting a saved checkpoint.
- On the next run, show the actual full-selection reason. The preview shape and counts in the file record can outlive every usable match. Require evidence against the same prior review for a causal line-count explanation. Keep the valid mixed-file carry explanation and suppress it when no earlier file matched or another condition decided. With no trustworthy previous cause, say that no compatible history is available.
- **Proposed selective saving.** Before projection discards the original manifest, verify immutable selected and completed identities and the mapping of all affected findings to files and groups. Pass only bounded, in-memory eligibility to the local history writer. A failed proof and a valid partial run can both return false from native verification. Require explicit evidence for each completion. Do not retain rejected material, new sensitive identifiers or raw diagnostics. Withhold affected files and dependent groups. Unknown attribution, global losses or inconsistent proof block fresh reuse. Never grant strict finding carry, resume, approval or complete coverage from this file-only decision.
- Use a controlled installed CLI sequence with independent groups. First complete a review with one real omission. Edit an unrelated file and check actual next-run model inputs, console, Markdown, bounded JSON and retained origins. The affected file must return to OCR. Only proven independent unchanged files may be skipped. Repeat with all files affected, missing proof, stale state, interrupted dispatch, repeated filtering and a clean recovery. Preserve legacy history compatibility. Compare counts of fresh and skipped files without extrapolating token savings.

**#452 — Dates next to numbers.** The [#358](https://github.com/xeonvs/open-code-review-toolkit/issues/358) fix covered date ranges and dated local anchors. Change the bare `8-2026-11-30` expectation in both [admission tests](../../../../tests/test_dlp_date_ranges.py) and [audit tests](../../../../tests/test_dlp_audit.py). Keep the link-fragment and explicit-contact refusals distinct.

- For publication only, recognize a whole bounded pair of a calendar-valid ISO day and a separate one- or two-digit count. Allow a space on either side or a single hyphen before the date. Admit all six examples without requiring a context word. Reuse [calendar validation](../../../../src/ocr_toolkit/context/dlp/datetimes.py). Never strip dates globally or accept a substring of a longer candidate. Keep explicit contact context, plus prefixes, adjoining phones, credentials and independent DLP checks authoritative.
- Pair each accepted family with inverse controls. Cover valid and invalid leap days, truncation, longer numeric continuations, contact labels, nearby phones and secrets, Unicode and markup transformations, prose and code, and bounded work on repeated candidates. Preserve the existing bare numeric link-fragment refusal and non-publication behavior. Check original and rendered representations, offline replay, local reports, GitLab readback and the subsequent reuse decision. Document the boundary in [security](../../../security.md) and [audit guidance](../../../dlp-audit.md).
- Make these examples a shared synthetic regression set. Require both the expected disclosure and the next operation for changes to DLP or reuse. Update the applicable repository routes and decision flow with those checks. Count valid examples withheld and protected examples admitted separately. A pass in one direction cannot offset a failure in the other.

### Latest Validation Results

2026-12-19 — After development build 176, the release branch updated the Starlette lock from 1.11.1 to [1.11.2](https://github.com/Kludex/starlette/releases/tag/1.11.2) in bf4d23f. It remains one of the 34 packages updated since 0.18.2. The frozen sync, lock, installed dependencies and dependency audit passed. Federation, MCP and Analysis transport checks passed 370 tests with one SDK v1 case reserved for its separate environment. The changed lock requires the full protected release PR matrix.

2026-12-19 — WQ-13. The full local gate on ffe9d3c passed 8,775 tests and 366 subtests with 19 skips, no warnings and 91.77% combined coverage. The numeric DLP and arithmetic modules reached 98.70% and 100%. The [six-job matrix](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50493899516) passed. The [ready PR](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50502865377) verified 14 installed cases and 8,755 source tests with 17 skips on Ubuntu 3.14. Codex Code Review reported no findings. The separate Codex Security scan did not run.

Compared the 0.18.2 runtime and locked dependencies at f544283 against ffe9d3c on the same 846 files and 234,748 units. Reviewed all 317 newly admitted observations, including 218 lockfile observations. Three retained refusals changed detector. Both labeled comparisons passed without new blocks or lost protections. The extended campaign at seed 1832619 passed 437 tests. This is a corpus result, not a production error rate.

Both #442 and [promotion #453](https://github.com/xeonvs/open-code-review-toolkit/pull/453) passed all twelve mandatory checks. The dev squash 8b00096 and main squash 776e616 match the reviewed tree. [TestPyPI development build 176](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50507118466) published 0.18.3.dev176 and verified provenance and installation. This handoff uses the promotion commit time, the eleven milestone issues and 13 Towncrier fragments. The next development line is 0.18.4.

2026-12-19 — WQ-23. Updated 34 of 107 locked dependencies without changing package names, public constraints or the Python range. All 1,485 distribution entries retain SHA-256 hashes and the same registry host. The frozen sync, lock and environment checks passed. The refreshed set passed 913 focused tests with one separate SDK v1 environment case skipped. Hypothesis 6.177.1 warned that the deterministic profile ignored the command-line seed. Enable seeded variation only in the extended local profile. Keep the 100-example CI profile deterministic. Towncrier rendered 13 fragments for 0.18.3.

2026-12-19 — WQ-25. [Classified all 3,256 historical observations](../../dlp_causal_review.md#follow-up-on-the-3256-remaining-observations). Verified 63 newly admitted observations, 881 expected protections and 2,312 conservative refusals across 234,256 units. Two retained refusals changed detector. Both comparisons returned 0 after review. Removed both raw audit snapshots. The original lock passed 2,514 focused tests. The refreshed candidate passed 437 extended DLP tests at seed 1832502 after correcting terminal port handling and checking the renderer's exact exclamation mark escape.

2026-12-19 — WQ-24. Tracing open responses on 239c64f identified two unclosed 403 responses in the User-Agent test's direct urllib control requests. The later route test triggered garbage collection. Close the HTTPError in the test and assert closure. Repeating the trace on both suites found no open responses, with 22 tests passing and unraisable warnings promoted to errors. Three unrelated workflow cases in the diagnostic subset lacked a bare python command on PATH. All 12 classifier cases passed in the project environment. Repeat the ordinary full gate in WQ-13.

2026-12-19 — WQ-13. Python 3.14 again reported an HTTP response finalization warning on 982546f. Three controlled TLS tests reproduced an open 503 response after metadata, CI and discussion reads raised their provider errors. An HTTP failure can happen before the response context manager starts. Close that response before propagating the original error, including on refused redirects. The historical warning contains no allocation trace, so the exact earlier source remains uncertain.

2026-12-19 — WQ-21. Checked paths, option references and operator variables across 36 active Markdown files. Reviewed the local, GitLab, security and engineering instructions affected by this release. Corrected the intake branch, historical design status, private diagnostics, approval evidence and the scope of local reuse. Navigation reported no warnings or errors. The documentation, configuration and route checks passed 131 tests. Archived release evidence was preserved.

2026-12-19 — WQ-22. The [frozen replay](../../dlp_causal_review.md#dated-package-versions) covered 234,256 units on 982546f. All 218 newly admitted observations matched verified dated package entries. No other decisions changed. The 3,256 unchanged unclassified rejections kept the broad comparisons at exit 1. The labeled audit returned 0 and all three snapshots reported raw data removed. The focused run passed 521 tests. DLP properties passed 436 tests at seed 183109 and the extended numeric run passed 18 at seed 183218.

2026-12-19 — WQ-20. The [six-job matrix](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50483165154) passed on 982546f. Ubuntu 3.14 passed 14 installed cases and 8,709 source tests with 17 skips and 91.72% combined coverage. Commit 857af3e added paired Git controls and required direct Linux evidence for the two findings. Verify the reinforced tests on the next source run.

2026-12-19 — WQ-20. The installed client on e219d60 reproduced zero Analysis requests under a synthetic transport-only batch. On 982546f the same test passed with OCR 1.14.15. The native source and runner checks passed 453 tests, followed by 131 documentation and instruction checks.

The bounded ChatGPT diagnostic on e219d60..982546f used OCR 1.14.12, low effort, no plan and soft limits of 350,000 tokens each under the delegated budget decision. The repository Rules preview selected eight files and excluded three tests reviewed manually. Review finished eight files in its grace round at 494,312 tokens. Its budget warnings preclude using it as full acceptance. Analysis completed, declared complete and delivered the admitted report at 395,218 tokens. Both findings concern Linux evidence and historical run instructions. Compare the unfiltered and filtered child environments on the same frozen range in `test_native_analysis_distinguishes_local_config_from_process_overrides`. Verify evidence startup separately and require actual installed Linux no-plan cases.

2026-12-19 — WQ-13. All eleven issues have release fragments and belong to milestone 40. The [manual matrix](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50476412891) passed on c9447c7 across all six Linux and macOS combinations. Ubuntu 3.14 passed the 14 required installed cases, including the corrected automatic Analysis budget, then 8,695 source tests with 17 skips and 91.71% combined coverage. The v14 and v15 fixture failures on 79e256c were corrected alongside the exact executable bindings for findings 4, 11 and 19 in 0011c2d.

Local `scripts/quality.sh check` passed on c9447c7 with OCR 1.14.15, 8,715 passed tests, 366 passed subtests and 19 skips. Coverage was 93.55% of statements, 87.50% of branches and 91.78% combined. Across the 60 measured runtime modules touched by this patch, statement and branch coverage were 92.91% and 87.26%. All enforced floors passed. The 95% goal remains open.

Both local full suites reported one Python 3.14 warning during HTTP response finalization. A focused run of 191 forge, GitLab and route tests passed with that warning promoted to an error. The source remains unresolved.

The original ChatGPT Review used OCR 1.14.12, low effort, no plan and 11,925,795 tokens. The 36 paths excluded by the primary preview were tests. The test-specific preview selected all 38 changed test paths for separate manual inspection. The admitted change diagram is in #442. Analysis used zero tokens. A controlled native test reproduced the Git process override refusal and successful dispatch with repository-local settings. The installed plan tests and manual comparison below remain independent evidence.

2026-12-19 — Findings 23–28. Count refusals across recognized publications, bind timings to distinct jobs, validate stored groups and parse timestamped Runner output. Updates advance past inaccessible traces without consuming the next job's turn. All 138 focused and installed telemetry checks passed. Another 142 history and reuse checks passed with the native binary.

2026-12-19 — Manual comparison for finding 18, separate from the no-plan ChatGPT run and controlled plan tests.

- Supported — All eleven issues have implementation and regression coverage. Controlled installed clients demonstrated plan delivery and file-level reuse after filtering.
- Conflicts — The Linux auto case lost the local Analysis budget and approval initially trusted a version more broadly than the tested assets. Both have corrections and passing regression tests.
- Inferences — Fewer model inputs and fewer repeated reads can reduce work. Neither observation quantifies monetary savings.
- Unknowns — The live Analysis result remains unknown. Git process overrides prevented its isolated view before any Analysis request. The controlled GitLab tests do not establish production latency.

2026-12-19 — Findings 2, 3, 5, 6, 15, 16 and 22. Fixed exclusive cleanup and readback accounting, a full diagnostic pipe and binary coverage with a nonfailure budget message. Clarified release notes. The posting, progress and operator checks passed 400 tests and 96 subtests.

2026-12-19 — Findings 1, 7–10 and 17. Require a verified native run before reporting even an empty file completion set. Extend next-run checks to shared DLP helpers. Clarify setup constraints, MCP loading and matrix evidence.

2026-12-19 — Findings 12–14 and 20–21. Rechecked complete assignment boundaries, Setext and table-only sections, list siblings and the final allowed join. All 144 focused tests passed, including the native plan wire.

2026-12-19 — Aggregate review on f544283..79e256c completed 99 selected files with 28 findings. No tool call failed. Analysis skipped for Git process overrides. The full local gate exposed a v14 fixture carrying v16 fields. Regression tests now exercise v14, v15 and v16 independently.

2026-12-19 — WQ-13 uncovered a missing local Analysis budget in the installed Linux auto case on 79e256c. A cross-platform CLI check reproduced it with an explicit override. Commit 610935c binds the effective limit before plan processing for both local and GitLab results and keeps one-shot job metadata exclusive to GitLab.

2026-12-19 — WQ-19 added route checks for paired privacy controls, signed signals, store loading and repeated local delivery. The Ubuntu 3.14 coverage step now supplies the qualified binary for read misses and runs the native installed cases that lack a binary in the general Ubuntu 3.12 suite. Hosted execution remains to be verified on a source run.

2026-12-19 — WQ-17 compared the same authenticated snapshots. All 12 expected role admissions changed, four protections held and the labeled comparison returned 0. Six changed observations on the public corpus were confirmed benign. The 3,370 unchanged unclassified observations kept that comparison at exit 1. DLP properties passed 435 cases with the CI profile (seed 183452), and 99 calendar, numeric, rendered and representation cases with the extended profile (seed 451183).

2026-12-19 — WQ-16 exercised installed wheel and sdist-derived wheel with OCR 1.14.15 and a synthetic loopback gateway. The test adapter permits that one HTTP URL. A hidden finding in 17 independent groups left 16 eligible files. After an unrelated edit only two went to OCR. The 15 skipped files retained their original run. Missing proof, a shared group, transitive reads and global losses have separate negative controls.

2026-12-19 — WQ-15 exercised the three-file case in both languages on OCR 1.14.15. After a hidden synthetic finding and an unrelated edit, all three files went back to OCR. The next report no longer attributed the full run to line counts. A clean baseline still explained changed counts for the one-file assignment with two unchanged files. File write failure was tested independently.

2026-12-19 — WQ-14 reproduced both linked failures with OCR 1.14.15 on macOS. Installed range Analysis with a plan reviewed one file, refused an unsafe include before dispatch, then reused the file without a model request. The controlled native matrix covered detached HEAD, commit, mixed pointers, pointer-only refusal and both languages. The installed no-plan HTTPS variant is Linux-only.

2026-12-19 — WQ-12 verified interrupted trace consent transitions, installed telemetry and 15 browser cases. Two stale expectations treated a size omission as DLP. Both fallback paths now have distinct English and Russian assertions and the focused 69 tests passed. No live job logs were requested.

2026-12-19 — WQ-03–05 verified fragment, block and dependent section removal, joins, final DLP precedence, signed variants and old reports. On receipt v16, 488 focused tests and all 12 installed local and GitLab cases passed with OCR 1.14.15. Another 64 checks passed after extending source proof and reporting tests. GitLab and model responses used local controlled peers.

2026-12-19 — WQ-10/11 rechecked v16 after integration. The 736-test run with 303 subtests and all nine installed native GitLab cases passed. Approval explanations retained a single primary line and separate localized secondary causes across provisional and final delivery.

2026-12-19 — WQ-10 qualified both terminal read misses on 1.14.14 and 1.14.15 with controlled Darwin arm64 and Linux amd64 peers. The requested path came from arguments, not the group file. Local qualification passed 409 tests and the initially skipped native probe passed separately. Receipt v16 retains total failures and validates the disjoint subtotals.

2026-12-19 — WQ-08/09 verified both languages and both posting paths. With two completed files and one verified binary exclusion, technical coverage and telemetry remained incomplete. No approval or deletion of prior findings occurred. Mixed exclusions and other limitations retained the incomplete title.

2026-12-19 — WQ-07 exercised the post command with a synthetic HTTPS peer. Request counts included freshness checks and allowed redirects. Draft delivery, direct rollback, zero-finding approval, two GET retries and an independent approval poll matched the exclusive timing stages. The fixed output fixture is available for WQ-12.

2026-12-19 — WQ-01/03 ran the same synthetic native plain range on 94342c5 and the candidate. Both files completed on OCR 1.14.15. The baseline omitted Markdown and the candidate retained the exact table. The focused run passed 307 tests. All 23 source-proof cases passed after expanding symlink, copied plan, identifier length and resource coverage.

2026-12-19 — WQ-06 reduced 4,000 environment scans to one per 1,000-record cold evidence read. Median synthetic times with 5 and 200 variables went from 181 and 828 ms to 108 ms each, with identical redacted JSON. Context showed 301 scans for 100 records and now shares a separate read-local snapshot. All 181 focused tests passed, including rejection, refresh after failure and lazy MCP loading.

2026-12-19 — WQ-01/02 reproduced the shared assignment at the admission boundary. Initial DLP allowed the assignment, then plan matching withheld it. A forbidden value stopped processing before plan matching. After fixing contradictory private Markdown, 400 focused tests passed with OCR 1.14.15, including signed diagnostics and historical readers.

2026-12-19 — WQ-18 captured both halves of the clean 94342c5 tree. The 258 test files yielded 92,904 units and 2,595 rejected role observations. The other 557 files yielded 134,986 units and 781 rejected role observations. Both scans were complete and returned 1 for untriaged observations. Compare the same snapshots after implementation. The focused historical, audit, schema and publication run passed 586 tests, including 40 new cases. Calendar-style package versions need separate examination before changing admission.

2026-12-18 — On the unchanged implementation, 2,046 existing DLP and related property tests passed. A separate synthetic CLI audit of the six #452 examples, three clear controls and a fictional phone evaluated ten lines plus the whole file in two roles. All 16 rejections initially required classification. After annotation and identical replay, 12 benign role observations remained rejected, four were expected protections and no decisions changed. Both replay and comparison returned 1 as expected for unresolved false positives. Candidate acceptance is pending.

2026-12-18 — Compared #441 with the runner, filter order, debug bundle, localized outputs, comparison parser and existing tests. The three run observations belong to the reporter. Reproduction and runtime acceptance remain pending.

2026-12-18 — Checked #443–#449 against their producer and consumer paths. Added #450 after tracing both projection paths and the separate private view. The linked worktree outcomes are reporter observations. Native qualification and live CI trace collection remain outside planning.

2026-12-18 — Confirmed milestone 40 on all eleven issues and draft #442 against dev. Replayed #452 directly through publication admission in prose and literal code. All six examples in each mode returned `phone:normalized`. The three safe controls passed and the phone control was rejected in both modes. Traced #451 through dispatch, admission, reporting and persistence. The original omitted text is unavailable. Neither its cause nor the cost attributable to a date is established. The two-run CLI reproduction is pending.

### Risks And Recovery

Treat proof and disclosure as separate decisions. Confirm plan identity without exposing its path. Reject ambiguous source membership, unavailable snapshots and incomplete checks. If the proposed exception weakens the agreed protection, retain strict filtering and the independent diagnostics, document the failing synthetic case and return to the owner before expanding scope.

Keep the current approval rule for any unqualified error. Revert receipt producer and consumers together if compatibility fails. Preserve the last complete telemetry snapshot on failed updates. The proposed opt-in trace reader changes the collection boundary from [#430](https://github.com/xeonvs/open-code-review-toolkit/issues/430). Without explicit operator selection, including on a later update, do not fetch logs. No new access to live repositories is needed for synthetic acceptance.

If common Git inputs cannot be verified, keep the actionable refusal from commit 16. Do not bypass isolation. Record any unsupported standard layout as an acceptance gap before declaring #450 complete.

### Resume Point

No unfinished in-scope repository work remains.

### Plan Fidelity Check

- [x] The owner requested diagnosis and correction of the skipped Analysis. WQ-20 covers ordinary runs separately from the verified linked projection and retains the native refusal for source overrides.

- [x] All issue acceptance cases have a queue item and observable outcome. Owner decisions narrow the identifier exception and replace blanket withholding with three levels of removal. Implementation was approved on 2026-12-19.
- [x] Each additional issue has a source, requirement, work item and acceptance checks. Only #447 proposes a change in approval eligibility. #445 changes presentation and #446 explains the policy.
- [x] Compared all eleven current issue bodies with the planned acceptance cases. Added rendering after budget binding, freshness and redirect accounting, receipt migration, trace consent across updates, both linked worktree paths, date interpretation and history across runs. Each proposed commit names its focused checks.

### Reconciliation Check

- [x] The patch target follows v0.18.2. The planning branch starts at aligned dev. Existing release history stays intact.

### Closure Gate

- [x] The queue, privacy checks and installed delivery verification are complete. This archive is the prepublication handoff for 0.18.3.

### Post-Close Delivery

Required outside the closed repository plan. Run the focused release contracts and complete the signed release PR under the [release sequence](../../../release.md#release-required-changes). Verify stable publication, provenance, immutable receipt, annotated tag, package installs, issue closure and milestone reconciliation. Verify the site notification separately. Confirm dev still points to the promotion head and main to the released tag before the authorized lease update. Restore and verify protection immediately. Stop on any unexpected branch change.

### Handoff Notes

No in-scope repository work remains. The protected workflow owns stable publication and external reconciliation.

## Recently Completed

- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
