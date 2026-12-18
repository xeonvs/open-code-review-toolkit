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
| REQ-001 | Establish cause and policy boundary | Owner and #441 | WQ-01 | Synthetic cases distinguish the two filters and reproduce the reported collision | in_progress |
| REQ-002 | Explain omissions consistently | #441 | WQ-02, WQ-04 | Private JSON, console, local Markdown and authenticated MR output distinguish edits, full withholding and publication checks | pending |
| REQ-003 | Diagnose without copying rejected content | #441 | WQ-02 | Owner-only debug evidence distinguishes admitted, filtered and unexecuted checks | pending |
| REQ-004 | Exempt only technical identifiers confirmed by another reviewed file | Owner | WQ-03, WQ-04 | A shared assignment alone passes. Private quotes and unproven matches retain protection | pending |
| REQ-005 | Document and verify compatibility | #441 | WQ-05 | Installed clients, catalogs, historical artifacts and operator instructions agree | pending |
| REQ-006 | Preserve independently safe findings when the report quotes the plan | Owner | WQ-01, WQ-04, WQ-05 | An isolated quote cannot suppress unrelated safe sections. No protected quote survives assembly | in_progress |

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

The owner requested a thorough investigation and a draft plan. The issue's proposed algorithm remains open for review.

**Agreed identifier rule.** Only a technical identifier independently confirmed in another selected file at the reviewed head can qualify. Neither the supplied plan nor an identical copy can establish independent origin. Ordinary long words do not qualify. If proof is missing, keep the current quote check. The proposed minimum of 16 characters follows the existing line threshold. Length alone never proves that a token is technical.

**Agreed outcome.** A plan quote alone must not automatically suppress the entire report. Preserve independent findings that pass the checks. The owner requested a comparison of ways to combine targeted removal with section fallback.

**Open decision.** How small a unit may the filter remove? The recommended option replaces an isolated, explicitly delimited quotation when it is separate from the conclusion. A simpler option always removes a complete block. Both expand to the affected section when smaller edits would be ambiguous.

### Proposed handling of plan quotes

1. After mandatory Analysis DLP, find all protected matches across the entire report. Map normalized text back to the original Markdown, merge overlapping matches and account for every occurrence. Keep the existing whole-plan test. An independently verified identifier cannot authorize surrounding prose.
2. Replace a clearly bounded standalone quote with a localized notice. Preserve a separate observation verbatim. Never splice a conclusion, condition, negation, command or link. When uncertain, remove the paragraph, list item or entire fenced block. Retain unaffected rows only in a well-formed table with intact headers and an unambiguous row boundary.
3. If a heading, nested structure or cross-boundary match prevents safe isolation, omit all affected blocks or sections, including dependent content. Keep independent sections. Never infer a new conclusion or ask the model to rewrite text.
4. Recheck the assembled text and joins for plan matches and DLP before storage and signing. Bound the work and expand removal only when it makes progress. If no meaningful text passes, show status, reason and safe accounting. A DLP rejection still takes precedence.
5. Share the verified body between local and GitLab outputs. Verify transformations such as headings, fences, escaping and truncation while plan evidence is available. The posting step has no plan and must not reopen it. Keep the separate final-note DLP check.

### Completed Baseline State

- [x] WQ-00 — Inspected the released behavior on aligned dev and main at `f544283`. The original artifact cannot identify the filter. The reporter's separate instrumented run passed Analysis DLP and hit seven overlapping windows on a shared assignment outside the comparison section. No private artifact is needed to build a synthetic case.
- [x] The current matcher normalizes whitespace and rejects the whole plan, a complete line of 16–31 characters or any 32-character window. Markdown delimiters and nearby spaces count. Both filters remove Markdown and write the same `report_state`. The MR fallback can incorrectly attribute an earlier decision to publication.
- [x] The runner currently binds the plan before checking the native range and selection. Ordinary local ranges without gitlink changes can have no projection and no populated `selected_diff`. A fix using only that field would miss the reported path.

### Current Work Queue

- [ ] WQ-01 — Choose the smallest removal unit for REQ-001 and REQ-006. After approval, reproduce the shared identifier, genuine quote and independent DLP cases using synthetic Git history and controlled OCR responses. Capture the old outputs first. `in_progress`
- [ ] WQ-02 — For REQ-002 and REQ-003, carry a closed reason from the first rejecting check before signing. Render it through shared localized labels. Record separate bounded debug facts at each check and test legacy and malformed results. This step works independently of any exception. `pending`
- [ ] WQ-03 — For REQ-004, prove the exact selection for ordinary local reviews first. Reconcile preview, native range, excluded paths and omissions before any exception. Reuse verified head objects for workspace snapshots, gitlink projections and GitLab. Measure bounded reads and fallback behavior. `pending`
- [ ] WQ-04 — For REQ-002, REQ-004 and REQ-006, apply the identifier rule only with verified evidence. Remove protected quotations at the agreed granularity. Preserve unaffected text and sign only the checked result and its omission facts. `pending`
- [ ] WQ-05 — For REQ-005, trace the final result through installed local and GitLab clients, posting and historical readers. Update the operator contracts, release fragment and test evidence. Review the aggregate diff and remaining risks before requesting readiness. `pending`

### Locked Decisions

No inferred cause for historical `filtered` results. A matching identifier proves shared content at most. It cannot establish where the model learned it. The model cannot supply its own proof or authorize disclosure.

### Verification

**Proposed decision table.** Use synthetic inputs in the existing plan, runner and posting tests.

| Case | Expected observation |
| --- | --- |
| Plan and report use `EXAMPLE_REVIEW_TIMEOUT_SECONDS=120` in backticks. A selected README contains the bare assignment. | The identifier alone does not suppress the report, with or without adjacent punctuation. Verify repeated mentions and overlapping windows. |
| An ordinary long word appears in the plan, report and another selected file. | Keep the original quote check even when the word is formatted as inline code. |
| Only the plan contains the token, even when the plan is in the diff. Another occurrence is excluded, deleted, unchanged, binary, a symlink or present only in the working tree. | No independent proof. Preserve the original quote decision. Cover copied plan blobs and missing, stale or over-budget evidence. |
| A report repeats the whole plan, a protected line or surrounding prose as well as a shared token. | Remove the protected material while retaining unrelated observations. Exercise 15/16/31/32 boundaries, whitespace, Unicode, multiple tokens, substrings and a second independent quote. Protect even a short whole plan. |
| A quote changes a condition, spans two blocks, appears in a heading, or leaves a new match across a join. | Expand the omission to cover the unsafe units. Verify intact table structure, fenced code, independent sibling sections and the status-only case when nothing safe remains. |
| The only content under a comparison heading is an omission notice. | Never count a notice as evidence. Flag the incomplete comparison separately from execution status. An omission outside an intact comparison does not invalidate it. |
| Analysis DLP rejects text that also overlaps the plan. | DLP wins. The plan check did not run. Keep status, declared completion, stop reason and usage independent. No Markdown and comparison unavailable. |
| DLP admits the body but the plan rule removes content. | Show a distinct plan reason and count actual omissions, not matching windows. Primary Review admission, execution outcome and stop reason stay unchanged. |
| The body passes locally but GitLab rejects the rendered note. | State the publication stage only here. Legacy filtered results use a neutral fallback. Tampering with signed facts fails verification. |

- **REQ-001 and REQ-004.** Extend `tests/test_analysis_plan.py`, `tests/test_analysis_plan_wire.py` and range/workspace coverage. Verify both bare and formatted tokens, wrapped prose, a plan supplied from outside the repository and a plan changed alongside a README. Compare old and new decisions on a synthetic corpus. Reject broad substring masking and a single shared placeholder if they hide prose, create collisions or join unrelated fragments. Bound bytes, candidate count and work at maximum supported input sizes.
- **REQ-002 and REQ-006.** Propose an optional Toolkit-owned `report_filter` with `dlp` or `plan_quote`. Distinguish a redacted body from a withheld body and from an execution stop. Bind the facts under the existing job HMAC. Verify `tests/test_review_analysis.py`, `tests/test_analysis_report.py`, catalog parity, installed output in both languages and same-job draft/public delivery. Exercise complete, partial, missing, failed, old and unknown states, a fresh label, retries and final-note DLP. Keep telemetry compatible with the placement of the stop reason and accounting. Do not copy native reason strings into output.
- **REQ-003.** Check `--debug-dir` with and without a plan, DLP enabled and disabled, and a full decision journal. Propose fixed stage outcomes, allowlisted detector/reason codes and bounded match counts or lengths. Do not send rejected text to the general fingerprinting helper. Assert absence of plan/report snippets, rejected-value digests, paths and raw trace data in the new diagnostics. Test that diagnostic failure cannot change admission.
- **REQ-005.** Reconcile security, configuration, local, operations, GitLab, decision flow and signal ownership documentation. Include an operator example that does not advise disabling DLP. Check the installed CLI, serialized MR flow, historical telemetry parsing, focused branch coverage and applicable quality gates. Record actual percentages and skipped native cases separately.

### Latest Validation Results

2026-12-18 — Source and existing-test inspection support the failure paths above. The evidence from separate runs belongs to the issue reporter. No implementation tests or paid reruns are claimed by this draft.

### Risks And Recovery

Treat proof and disclosure as separate decisions. Confirm plan identity without exposing its path. Reject ambiguous source membership, unavailable snapshots and incomplete checks. If the proposed exception weakens the agreed protection, retain strict filtering and the independent diagnostics, document the failing synthetic case and return to the owner before expanding scope.

### Resume Point

WQ-01 — Choose whether an isolated quote can be removed within an otherwise safe paragraph. After implementation approval, reproduce the collision in a plain local range with no gitlinks.

### Plan Fidelity Check

- [x] All issue acceptance cases have an owner, queue item and observable outcome. Alternatives and open choices are distinguished from authorization.

### Reconciliation Check

- [x] The patch target follows v0.18.2. The planning branch starts at aligned dev. Existing release history stays intact.

### Closure Gate

- [ ] Agree the privacy boundary, complete the queue, review failures and verify installed delivery before closing the plan.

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
