# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.18.3 — explain filtered Analysis reports and verify shared identifiers

Status: active
Owner: root
Last Updated: 2026-12-18
Release classification: release-deferred
Target release: 0.18.3

### Goal

Preserve usable Analysis findings when a report quotes the plan. Explain any omissions and let reviewers cite technical identifiers confirmed by another reviewed file. This draft proposes the work for [#441](https://github.com/xeonvs/open-code-review-toolkit/issues/441). Implementation still awaits approval.

### Plan Origin

direct_execution

### Requested Scope

- Separate Analysis execution, report admission, plan comparison and GitLab publication. A completed investigation can have no shareable body. Primary Review DLP can pass independently.
- Cover local range, commit and workspace reviews plus GitLab explicit and label requests. Explain decisions through existing outputs without another model call.
- Limit the exception to individual technical identifiers confirmed by another reviewed file. Preserve protection for copied prose, including prose around a shared identifier.

### Requirement Traceability

| Requirement | Outcome | Source | Work queue | Acceptance | Status |
| --- | --- | --- | --- | --- | --- |
| REQ-001 | Establish cause and policy boundary | Owner and #441 | WQ-01 | Synthetic cases distinguish the two filters and reproduce the reported collision | pending |
| REQ-002 | Explain omissions consistently | #441 | WQ-02, WQ-04 | Private JSON, console, local Markdown and authenticated MR output distinguish edits, full withholding and publication checks | pending |
| REQ-003 | Diagnose without copying rejected content | #441 | WQ-02 | Owner-only debug evidence distinguishes admitted, filtered and unexecuted checks | pending |
| REQ-004 | Exempt only technical identifiers confirmed by another reviewed file | Owner | WQ-03, WQ-04 | A shared assignment alone passes. Private quotes and unproven matches retain protection | pending |
| REQ-005 | Document and verify compatibility | #441 | WQ-05 | Installed clients, catalogs, historical artifacts and operator instructions agree | pending |
| REQ-006 | Preserve independently safe findings when the report quotes the plan | Owner | WQ-01, WQ-04, WQ-05 | Verify fragment, block and section removal separately. No protected match survives assembly | pending |

### Explicit Non-Goals

The planning PR changes no runtime, schemas, release pins or package versions. It does not publish a release or authorize a paid run.

### Constraints

- Keep mandatory DLP for plan input, private source checks, Analysis admission and the final GitLab note, including when `OCR_DLP_ENABLED=false`. Never use the identifier exception to reverse a DLP decision.
- Keep approved reports bounded and reject unsupported evidence conservatively. No extra network access, lazy Git fetch, arbitrary paths from the model, repository-wide scan or read from a changing checkout.
- Preserve review coverage, token accounting, execution status, existing opt-in, label consumption, retry and draft visibility. Keep user-facing text in packaged catalogs.

### Inputs And Sources

- [Issue and observations](https://github.com/xeonvs/open-code-review-toolkit/issues/441), [current privacy guarantee](docs/security.md), [local client](docs/local.md) and [GitLab plan triggers](docs/gitlab.md#compare-a-plan-in-ci).
- [Selection and finalization](src/ocr_toolkit/review_runner.py), [plan binding](src/ocr_toolkit/analysis_plan.py), [Analysis projection](src/ocr_toolkit/review_analysis.py), [debug bundle](src/ocr_toolkit/review_debug.py) and [MR rendering](src/ocr_toolkit/posting/analysis_report.py).
- [Signal ownership](docs/engineering/review_signal_ownership.md), [decision flow](docs/review-decision-flow.md) and [release policy](docs/release.md).

### User Decisions And Answers

The owner requested a thorough investigation and a draft plan. Two decisions refine the acceptance criteria in #441. The issue's blanket token substitution and optional raw debug report are outside this plan.

**Agreed identifier rule.** Only a technical identifier independently confirmed in another selected changed file at the reviewed head can qualify. Neither the supplied plan nor an identical copy can establish independent origin. Ordinary long words do not qualify. If proof is missing, keep the current quote check.

**Agreed removal order.** Fragment → block → section. Preserve independent findings that pass the checks. Withhold the body if no useful text survives or safety cannot be established. Explain omissions separately from execution status.

**Implementation proposal.** Start at 16 characters after stripping only paired code delimiters and unambiguous external punctuation. Require an exact, case-sensitive token with recognizable technical syntax, including the complete configuration assignment in the regression case. Preserve internal punctuation and values. A key alone cannot prove a different value. Reject substrings, ambiguous forms and multi-word commands. Specify and test the accepted grammar before enabling any exception.

### Handling plan quotes

After mandatory Analysis DLP, find protected matches across the entire report. Preserve the whole-plan check even for a short plan or one consisting of a single identifier. Map normalized positions to original Markdown. Exempt only matches confined to a proven token and its formatting. Check for surrounding prose before merging overlapping protected spans. Account for repeated occurrences separately.

1. **Fragment.** Replace an explicitly delimited, self-contained quote with a localized notice only when the independent observation remains intact. Keep its wording verbatim. Never splice a condition, negation, conclusion, command or link.
2. **Block.** If the fragment is unsafe to isolate, omit the paragraph, list item with its children or entire fenced block. Remove a row only when the table remains valid and its headers still apply. Otherwise omit the table.
3. **Section.** If a heading or ambiguous structure makes blocks dependent, omit the affected section through its descendants. Preserve independent siblings. Cover both sides of a match spanning units.

Recheck the assembled body, including all joins, for plan matches and DLP before storage and signing. Each retry must remove more original content within a fixed work bound. On exhaustion withhold the body and distinguish incomplete verification from a confirmed quote. Never ask the model to rewrite text.

Use the same verified body for local and GitLab output. Check transformations of model content while plan evidence is available, including escaping, headings, fences and truncation. Verify output parity for each supported rendering. Posting must not reopen the plan. Retain independent checks on the publication body and complete note.

### Completed Baseline State

**Reporter evidence from #441.** Toolkit 0.18.2 with OCR 1.14.15 reviewed a local merge range. All 31 changed files were selected, including the plan and a README. Keep these observations separate.

| Run | What it establishes |
| --- | --- |
| Original with plan | Analysis completed, text filtered, comparison unavailable. Primary Review DLP passed. The cause of the Analysis decision is unknown. |
| Without plan | A budget-limited partial report was admitted. Offline matching found seven distinct 32-character windows at 13 positions across two mentions of one 35-character assignment. The changed README used bare text. |
| Instrumented repeat with plan | Analysis DLP passed. The same seven windows matched one inline assignment in a table outside the four-part comparison. The plan check withheld the report. This was a new model response. |

**Source review at `f544283` on aligned dev and main.** These observations come from code and existing tests. No private input is needed for reproduction.

- [x] WQ-00 — [The matcher](src/ocr_toolkit/analysis_plan.py) normalizes whitespace and rejects the whole plan, a complete line of 16–31 characters or any 32-character window. Markdown delimiters and nearby spaces count. Both filters can remove Markdown and set `report_state: filtered`. The MR fallback can attribute either decision to publication.
- [x] [Finalization](src/ocr_toolkit/review_runner.py) invokes `admit_analysis` and `AnalysisPlan.bind` before validating the native range and selection. Ordinary local ranges without gitlink changes can lack a projection and a populated `selected_diff`. The admitted plan holds text only. Neither that field nor the plan digest alone identifies a changed plan file whose checkout and reviewed blob differ.
- [x] [Local descriptions](src/ocr_toolkit/review_analysis.py) use the same filtered label. The primary Review decision excludes the extracted Analysis. The [debug journal](src/ocr_toolkit/review_debug.py) can fingerprint supplied strings. Raw Analysis output, stderr and trace are deliberately omitted from the bundle.
- [x] [GitLab delivery](src/ocr_toolkit/posting/analysis_job.py) renders after job authentication. The [renderer](src/ocr_toolkit/posting/analysis_report.py) checks the body and assembled note separately. Size truncation and the final labels-only fallback are distinct from review-time withholding.

### Current Work Queue

- [ ] WQ-01 — For REQ-001 and REQ-006, reproduce the shared identifier, genuine quote and independent DLP cases using synthetic Git history and controlled OCR responses after approval. Capture the old outputs first. `pending`
- [ ] WQ-02 — For REQ-002 and REQ-003, record each executed check separately. Sign the reason for the final body decision. A later DLP rejection takes priority over an earlier edit. Render localized labels and test legacy and malformed results. This step works independently of any exception. `pending`
- [ ] WQ-03 — For REQ-004, prove the exact selection for ordinary local reviews first. Reconcile preview, native range, excluded paths and omissions before any exception. Keep private plan identity in memory from capture to finalization. Exclude its repository path, aliases and identical content even across different paths. Reuse verified head objects for workspace snapshots, gitlink projections and GitLab. Measure bounded reads and fallback behavior. `pending`
- [ ] WQ-04 — For REQ-002, REQ-004 and REQ-006, apply the identifier rule only with verified evidence. Follow the three removal levels, recompute comparison from surviving evidence and sign only the checked result and its omission facts. `pending`
- [ ] WQ-05 — For REQ-005, trace the final result through installed local and GitLab clients, posting and historical readers. Update the operator contracts, release fragment and test evidence. Review the aggregate diff and remaining risks before requesting readiness. `pending`

### Locked Decisions

No inferred cause for historical `filtered` results. A matching identifier proves shared content at most. It cannot establish where the model learned it. The model cannot supply its own proof or authorize disclosure.

### Verification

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
- **Existing regression to revise.** In [the native workspace echo test](tests/test_analysis_plan_wire.py), `test_native_plan_echo_stays_out_of_artifacts` currently requires an intact comparison to disappear along with the quote preceding it. Preserve all leak assertions across JSON, Markdown, stderr and console. Require the independent observation and comparison to survive. Keep a separate all-unsafe test for full withholding.
- **REQ-003.** Check `--debug-dir` with and without a plan, DLP enabled and disabled, and a full decision journal. Propose fixed stage outcomes, allowlisted detector/reason codes and bounded match counts or lengths. Do not send rejected text to the general fingerprinting helper. Assert absence of plan/report snippets, rejected-value digests, paths and raw trace data in the new diagnostics. Test that diagnostic failure cannot change admission.
- **REQ-005.** Reconcile security, configuration, local, operations, GitLab, decision flow and signal ownership documentation. Explain mandatory Analysis DLP with either setting of `OCR_DLP_ENABLED`. Check the installed CLI, serialized MR flow, historical telemetry parsing, focused branch coverage and applicable quality gates. Record actual percentages and skipped native cases separately. Test explicit `--analysis --plan FILE` and label-triggered `--plan FILE` with and without a fresh request. Confirm no plan read or extra spend on an inactive label.

### Latest Validation Results

2026-12-18 — Compared #441 with the runner, filter order, debug bundle, localized outputs, comparison parser and existing tests. The three run observations belong to the reporter. Reproduction and runtime acceptance remain pending.

### Risks And Recovery

Treat proof and disclosure as separate decisions. Confirm plan identity without exposing its path. Reject ambiguous source membership, unavailable snapshots and incomplete checks. If the proposed exception weakens the agreed protection, retain strict filtering and the independent diagnostics, document the failing synthetic case and return to the owner before expanding scope.

### Resume Point

WQ-01 — Await implementation approval. Then reproduce the collision in a plain local merge range without gitlinks, with the plan and README both selected.

### Plan Fidelity Check

- [x] All issue acceptance cases have a queue item and observable outcome. Owner decisions narrow the identifier exception and replace blanket withholding with three levels of removal. Implementation still requires approval.

### Reconciliation Check

- [x] The patch target follows v0.18.2. The planning branch starts at aligned dev. Existing release history stays intact.

### Closure Gate

- [ ] Complete the queue, review failures and verify the agreed privacy boundary and installed delivery before closing the plan.

### Post-Close Delivery

Stable publication is deferred. No release or merge is requested by this planning draft. Reconcile the target and delivery authorization before any release preparation.

### Handoff Notes

Keep the issue and the draft linked. Preserve the distinction between an observed rejection and an inferred cause when reporting progress.

## Recently Completed

- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](docs/engineering/execution_history/plans/2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](docs/engineering/execution_history/plans/2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](docs/engineering/execution_history/plans/2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](docs/engineering/execution_history/plans/2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](docs/engineering/execution_history/plans/2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](docs/engineering/execution_history/plans/2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
