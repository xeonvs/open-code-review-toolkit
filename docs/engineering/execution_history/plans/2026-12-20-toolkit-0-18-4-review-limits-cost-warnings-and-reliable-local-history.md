# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.18.4 — Review limits, cost warnings and reliable local history

Status: done
Owner: root
Last Updated: 2026-12-20
Release classification: release-required
Target release: 0.18.4

### Goal

Before any paid review, explain what work the toolkit can perform and whether it can retain file history. Support a large comparison with many excluded files. After execution, distinguish actual coverage, delivered findings, history saved and work still needed. Prove the result on the next invocation.

### Plan Origin

direct_execution

### Requested Scope

Prepare the plan and open a draft against dev for [v0.18.4](https://github.com/xeonvs/open-code-review-toolkit/milestone/41). [Implementation #455](https://github.com/xeonvs/open-code-review-toolkit/pull/455) was merged into dev. Follow-up work includes local OCR qualification and upgrade, the GitLab posting default, a 512-row history limit, fixes found in review and a design assessment of BL-020 and BL-016. The owner subsequently requested full delivery.

Audit limits along the review path from local and CI selection through execution, admission, reporting, delivery and recovery. Correct the confirmed local reuse failures first. Inventory other ways to spend the budget without obtaining the requested result, with a specific test and disposition for each. Keep release pins unchanged at intake.

### Requirement Traceability

| Requirement | Outcome | Source | Work queue | Acceptance | Status |
| --- | --- | --- | --- | --- | --- |
| REQ-001 | Identify the failing checks and affected guarantees | Reported large comparison and external Rules fallback | WQ-01, WQ-02 | Reproduce both without paid calls and classify adjacent failure paths | done |
| REQ-002 | Put related limits in one importable module and audit documentation | Owner request | WQ-02, WQ-03, WQ-07 | One owner per quantity, tested units, linked documentation and no silent drift | done |
| REQ-003 | Allow large inventories with a bounded selected set | Preview and history readback failures | WQ-03, WQ-05, WQ-08 | New process consumes saved history, validates every row and avoids proven repeat work | done |
| REQ-004 | Prevent avoidable spend and disclose fallback before a model request | Owner cost concern and Rules recipe | WQ-04, WQ-05, WQ-08 | Controlled provider and event order prove the decision, count and recovery instructions | done |
| REQ-005 | Explain incomplete work, delivery and persistence independently | Owner outcome concern | WQ-06, WQ-07, WQ-08, WQ-15 | Published facts match terminal status, verified writes and follow-up inputs | done |
| REQ-006 | Preserve trust boundaries and ship a reviewable change | Repository contracts | WQ-02 through WQ-09 | Privacy, resource, compatibility, installation and review gates pass before promotion | done |
| REQ-007 | Qualify the new OCR release and update the local executable | Owner follow-up on 2026-12-20 | WQ-10, WQ-11, WQ-08, WQ-09 | Verify binaries, protocol changes, installed behavior and compatibility before delivery | done |
| REQ-008 | Raise the GitLab finding default to 100 | Owner follow-up on 2026-12-20 | WQ-12 | Test direct and draft delivery, explicit limits, readback and omissions | done |
| REQ-009 | Assess file settings and explicit model profiles against actual usage | Owner follow-up on 2026-12-20 | WQ-13 | Document viable scope, evidence needed and release implications without adding a speculative interface | done |
| REQ-010 | Diagnose recurring rule omissions and prevent mixed-source validation | Owner retrospective | WQ-14, WQ-08 | Resolve real triggers and section links, detect missing domain routes and reject edits during coverage | done |
| REQ-011 | Reproduce missing reports and identify the failing boundary without private prompts | Owner debug follow-up | WQ-16, WQ-17 | A controlled final submission reaches the provider, local and remote refusals differ, and an interrupted journal contains a useful checkpoint | done |

### Explicit Non-Goals

No paid model calls. No upstream OCR changes, new service, shared CI cache, change of model, token budget defaults, automatic approval or DLP policy. Avoid a new switch for each limit. No implicit range splitting, silent truncation, automatic paid retry or reconstruction of trusted history from a report.

### Constraints

- Keep all untrusted reads, serialization, replay and private state bounded. Preserve isolated Git identity, no lazy fetch, worktree locking, key and slot binding, atomic writes, permissions, cleanup, qualified binaries and exact second preview.
- Keep excluded rows in the immutable comparison. An exclusion is neither a reviewed file nor proof that a later change is safe. Uncertain history must never authorize a skip, carry or continuation.
- Keep reasons stable and path-free. Use allowlisted codes, counts and units. Do not copy native errors, file names, Rules contents, provider data or private inputs to public diagnostics, tests or PRs.
- Local reuse is opt-in. Preserve ordinary full reviews, read-only preview, workspace restrictions and GitLab policy authority. Share limit definitions only when meaning, unit and enforcement agree.

### Inputs And Sources

- Owner request and two local observations on [v0.18.3](https://github.com/xeonvs/open-code-review-toolkit/releases/tag/v0.18.3). Only synthetic examples belong in this plan.
- [OCR 1.14.16](https://github.com/alibaba/open-code-review/releases/tag/v1.14.16), [adjacent source comparison](https://github.com/alibaba/open-code-review/compare/v1.14.15...v1.14.16), [qualification lanes](../../../compatibility.md#qualification-lanes) and [maintenance procedure](../../../development.md#maintaining-ocr-qualification).
- Code owners in `src/ocr_toolkit/` include `review_runner.py`, `local_incremental.py`, `local_incremental_state.py`, `local_reuse.py`, `local_continuation.py`, `local_incremental_dependencies.py`, `local_incremental_replay.py`, `result_contract.py`, `evidence/gitlink_projection.py` and `reporting/`.
- [Local review](../../../local.md#review-a-fix-after-an-earlier-review), [development](../../../development.md), [decision flow](../../../review-decision-flow.md), [signal ownership](../../review_signal_ownership.md), [project principles](../../project_principles.md), [security](../../../security.md) and [release process](../../../release.md).

### User Decisions And Answers

The owner requested qualification and replacement of the local OCR executable. Preserve the supported patch floor for other installations. Raise only the GitLab finding default, retaining explicit limits. The initial push hold ended with the full release request. Use the repository probes and synthetic peers without paid provider calls.

The owner requested a plan and draft, a common home for limits, documentation checks and protection against wasted review spend. Keep the existing CLI small. Proceed with the pre-dispatch policy below and support 512 total rows including up to 512 selected files. Keep the 0.18.4 target. The owner asked for a design and a critical reassessment of the two parked items. No minor bump was requested. No new paid run is needed to reproduce these failures.

The owner authorized full delivery of 0.18.4 with OCR 1.14.16 after review of the grouping change, its possible impact on usage and the native controls. The minimum remains 1.14.12. The owner included verified post-publication alignment in the [full release procedure](../../../release.md#align-dev-after-publication). Stop on drift or conflicting work.

### Completed Baseline State

The latest stable tag, main and dev agreed at `885e804`. The branch is `codex/0.18.4-review-limits`. No open issue or competing dev draft was present at intake.

1. Successful completion of all selected work can coexist with missing file history. The supplied summary is consistent with the preview bound. Private project data and the exact native preview were unavailable. Independent synthetic evidence establishes the failure mechanism.
2. Both passes through `_preview` apply `MAX_FILES = 256` to selected **plus excluded** rows. The extended path collapses failures into `reuse_comparison`, clears the comparison and prevents verification of fresh history. Missing history on a first run has a different cause and should still allow seeding.
3. `LocalReuse.inspect` builds counts for all paths and keys for selected paths. `LocalReuse.load` bounds both maps at 256. Increasing only the preview limit can produce a record that the next run silently rejects. Other consumers use the same constant for group members, coverage, dependency observations and checkpoint data.
4. An external operator `--rule` bypasses repository staging. Incremental preparation accepts only the toolkit-staged custom Rules path and reports a generic configuration fallback otherwise. A repository-relative file comes from the immutable base. An absolute path inside the checkout can still be repository-owned. Automatic discovery uses separate validated rule layers. The development guide mentions omitting reuse earlier, away from the copy recipe.
5. Delivery precedes history persistence. `begin_review` can invalidate prior completions before dispatch. A refusal must occur before this mutation. Preserve invalidation once work is assigned, even if execution is interrupted.

### Current Work Queue

- [x] WQ-01 — REQ-001. Characterize the preview and readback boundary on the released code. Trace the external Rules branch, publication order and existing advice. `done`
- [x] WQ-10 — REQ-007. Qualify the official Linux amd64 and Darwin arm64 executables for OCR 1.14.16 against 1.14.15 locally. Review the adjacent changes and isolate the grouping probe failure. See the [candidate results](#ocr-11416-candidate). `done`
- [x] WQ-12 — REQ-008. Raise the default in the posting settings owner. Verify explicit zero, previous limit, upper bound and fallback. Test 99, 100 and 101 findings including paginated readback. Update operator guidance and migration note. `done`
- [x] WQ-11 — REQ-007. Repair and exercise grouping qualification and prepare the local 1.14.16 update. Verify read diagnostics, combined handoffs, grouping costs and actual history reuse. Keep the 1.14.12 minimum and defer released GitLab pins to the release PR. `done`
- [x] WQ-13 — REQ-009. Evaluate configuration parity, profile economics and dependencies in the [backlog assessment](#backlog-assessment). `done`
- [x] WQ-02 — REQ-001, REQ-002, REQ-006. Convert findings into failing synthetic regression tests. Complete the limit and consequence inventory below, including controls for genuinely incomplete review. Review the proposed policy before changing CLI behavior. `done`
- [x] WQ-03 — REQ-002, REQ-003, REQ-006. Extract typed, unit-specific bounds into `src/ocr_toolkit/review_limits.py` without changing values first. Separate comparison rows, file keys, group and replay work, serialized bytes and argument bytes. Measure headroom before selecting increased bounds. `done`
- [x] WQ-04 — REQ-004, REQ-006. Return a structured eligibility decision from preparation, selection and confirmation. Apply it in the runner before assignment and provider dispatch. Cover external Rules, comparison failures and every existing full-run fallback. `done`
- [x] WQ-05 — REQ-003, REQ-004, REQ-006. Change preview, exact Git comparison, sizing, persistence and reload together. Prove repeated invocations and interrupted recovery. Keep independent file history available when only strict finding carry is unavailable. `done`
- [x] WQ-06 — REQ-005, REQ-006. Project actual coverage, disposition of findings, eligibility, write outcome and repair guidance through localized output and existing readers. Verify late failures and partial runs. `done`
- [x] WQ-07 — REQ-002, REQ-005, REQ-006. Publish the limits reference, update both CLI recipes, architecture and agent routes, check documentation against code and add the appropriate Towncrier entry. `done`
- [x] WQ-14 — REQ-010. Review repeated incident classes, make applicable instructions reachable and exercise changed-input and route guards on a separate copy. `done`
- [x] WQ-08 — REQ-010, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007. Exercise installed commands across multiple processes with a controlled provider and both adjacent verified OCR executables. Measure resource use, group assignment, observable model requests and coverage, then review the aggregate range. `done`
- [x] WQ-15 — REQ-005. Reproduce the [failed Analysis with a plan](https://github.com/xeonvs/open-code-review-toolkit/pull/455#issuecomment-7883200281) with synthetic data. Preserve bounded local evidence for a missing submission and an unknown cause. Verify console, Markdown, private JSON, plan privacy, independent Review status and unchanged GitLab output. `done`
- [x] WQ-16 — REQ-011, REQ-007. Qualify the submission-only Analysis request after a full declaration. Verify real request delivery and partial reports on all three protocols and refuse lookalikes. `done`
- [x] WQ-17 — REQ-011. Record bounded, private stage checkpoints, separate Review and Analysis outcomes and the plan transport boundary. Verify live observations, failure isolation and a synthetic reproduction without real providers. `done`
- [x] WQ-09 — REQ-006, REQ-007. Reconcile remaining findings, compatibility, user guidance and release checks. Verify the approved recommendation and protected promotion before archiving. `done`

Commit each coherent layer with its tests and current plan state. Self-review before staging. Continue delivery through the same PR. Keep behavior changes distinct from mechanical extraction. Do not enable a larger writer before readers and the pre-dispatch gate agree.

### Locked Decisions

#### Retrospective and prevention

- The source stability requirement already existed. Broad validation began before implementation settled and overlapping edits made the first result unusable. The [local gate](../../../development.md#local-validation) now checks an in-memory fingerprint at the test and reporting boundaries. The [wait procedure](../../../development.md#long-running-command-waits) applies on resume and concurrent work. Additional edits use a separate checkout.
- A generic owner path could hide the required decision in a long document. The previous selector test rejected section fragments, validated declared selectors only and did not inventory missing producers. The [router](../../../../AGENTS.md) now leads with the current operation, resolves exact sections and guarded tests, and routes every runtime module to a domain. A shared producer still requires semantic review of affected consumers. The [incident catalogue](../../../codex/AGENT_EXECUTION_PITFALLS.md) records INC-018 and INC-019.
- A platform mismatch and isolated candidate capabilities can look like missing OCR support. Separate interpreter and executable architecture, exact receipt checks, the isolated probe and combined installed behavior. Use the existing [qualification procedure](../../../development.md#maintaining-ocr-qualification).
- A green process or producer test alone previously left review coverage, delivery, DLP filtering and history ambiguous. Keep the existing paired DLP controls, catalog tests, release rules and installed next-run tests. The new cost and history decision is checked across both entry points. Treat suggestions as hypotheses and preserve the operator's scope when evaluating backlog work.

#### Backlog assessment

**BL-020, non-secret settings.** The current GitLab example expands review limits into native arguments. Local users pass those arguments after `--`. Analysis and effort already have environment settings. The history failures arose from row limits and Rules provenance. A shared file cannot make an external Rules copy immutable. Keep this design parked unless repeated local/CI drift survives the [common checklist](../../../review-limits.md).

If activated, start with one opt-in UTF-8 JSON object with an explicit version, Review effort, tool limit, Review token budget and separate Analysis token budget. Read one bounded, owner-controlled regular file outside the checkout or a protected CI file variable. Never discover it from an MR. Exclude credentials, arbitrary headers, URLs, Rules, MCP, DLP, approval, posting and Analysis activation. Reject duplicate or unknown keys, invalid types, ambiguous options and unreadable inputs before dispatch. Preserve existing behavior without a file. Resolve explicit CLI options, operator environment, file and defaults in that order. Distinguish zero from absence. Remove unconditional sample-job overrides in the opt-in recipe. Reuse existing validators and record only effective safe values and their source. Bind execution and history to the resolved values. Compare local, scripted and serialized CI argv, conflicting sources, malicious inputs and rollback to environment-only operation before adoption. No public variable or flag is reserved.

**BL-016, explicit model profiles.** Aliases alone save no tokens. Review cost can change through price per token, actual input/output volume, retries and required follow-up work. Existing configured model selection is sufficient to test those effects. A cheaper model can increase total cost or miss important findings. The ChatGPT and API contracts differ and plan comparison already requires the configured API model. Keep BL-016 parked and BL-018 conditional. Revisit only when operators need repeated, validated combinations. Preserve explicit budgets, allowlists and one model per run.

A future comparison needs approved representative changes, independently adjudicated findings and comparable cold runs with the same range, selection, Rules, evidence, tooling, effort and budgets. Compare completed coverage, important misses, false positives and total priced work including retries. Treat missing prices or incomplete coverage as unknown savings. Require acceptable quality and cost thresholds before any routing decision. This assessment authorizes no paid benchmark. A future configuration surface or routing policy needs its own design review. The [release rule](../../../release.md#choose-a-release-branch-and-milestone) keeps the patch line unless the owner explicitly requests a minor change.

#### Limit ownership and audit

Use one pure module for review limits owned by the toolkit. Keep separate constants for independent contracts even at equal values. Reference canonical Git, evidence, DLP, provider and protocol owners without duplicating their numbers or guessing upstream limits. Build one operator index in `docs/review-limits.md`. Bind each row to its identifier, unit, value or configuration source, scope, enforcement stage, affected outcome, remedy, code owner and boundary test. Check parity in CI, including missing rows, stale values and conflicting examples.

| Current boundary to verify | Observed value or source | Required distinction |
| --- | --- | --- |
| Preview capture and incremental parser | 2,000,000 bytes, 512 rows, 512 path characters | Capture versus parse, total versus selected, supported paths versus unsafe ones |
| Immutable diff and native coverage | 20,000 raw diff entries, 10,000 records per coverage array | Different contracts, no inference that either size is safe for history |
| Reuse and baseline | 512 file and count entries, 2,000,000 state bytes | Selected identities versus complete count map, serialized envelope versus logical entries |
| Replay and findings | 32 replays per group, 2,048 argument bytes, 512 findings, 24,000 characters per bounded text field | Lost carry proof versus lost file completion |
| Continuation, trace and exclusions | 2,000,000 continuation bytes, 32,000 exclusion argument bytes, separate source and debug trace budgets | Checkpoint versus history, encoded argument size versus number of paths |
| GitLab publication | `OCR_MAX_POST_COMMENTS` defaults to 100, maximum 200 | Count eligible findings after suppression. Summary, omission notice, Analysis report, API page size and approval thresholds have separate contracts. |
| Remaining review path | CLI defaults, native preview, evidence, context, provider, Analysis, report, DLP and posting owners | Record every applicable ceiling, timeout, retry, token or tool budget, omission and hard failure. Mark runtime-only uncertainties explicitly. |
| Explicit Analysis with a plan and no submission | Native v2 execution, submission, stop, errors and admitted token usage | A complete Review can accompany failed Analysis, an unavailable comparison and usage at or above the soft budget. Report the threshold separately from the cause. Never copy unknown native strings or infer a round number. |

Keep the full inventory and selected identities independently bounded at 512. Retain the 256-member dependency group and replay path limits. Test 400/200 and 512/512, then reject 513 before assignment. Compare encoded size, CPU and peak memory without authorizing larger inventories. See the [limits index](../../../review-limits.md).

#### Decision before spending

Use the existing model-free preview with the effective refs, options, Rules and qualified binary. Validate the complete comparison and predictable state size before `begin_review`, checkpoint invalidation or model execution. Verify the same decision after narrowing or continuation preparation. Keep preflight and native preview distinct from a paid invocation. Check early returns in the runner as well as the incremental session. A missing session must retain the reason for its absence.

| Condition | Action and observable result |
| --- | --- |
| Mandatory safety or input check failed | Preserve the hard stop. Never suggest omitting reuse to bypass that failure. |
| Nothing is selected | Explain the empty selection and exclusions. Avoid a charge or replacement of valid history with a claimed new completion. |
| First run, changed settings or no matching history, but a new record can be saved | Explain the full selection and reason before launch. Permit seeding. Never promise that a write will succeed. |
| Valid history with reusable paths | Verify exact exclusions. Explain fresh, carried, skipped and resumed counts before dispatch. If no work remains, prove zero paid requests. |
| Explicit reuse cannot record any history for a predictable reason | Stop before spending, preserve valid state, return a documented nonzero outcome and explain how to opt into an ordinary full review by omitting `--reuse`. No interactive prompt or new flag. |
| Only carry or narrowing is unavailable | Explain what can still be saved, any expanded full workload and why. Preserve launch safeguards and independent history. |
| Explicit Analysis or diagram requires a full selection | State that choice and whether history can still be seeded. Keep auto Analysis, advice, plan and non-reuse behavior distinct. |
| Only execution can reveal the failure | Preserve verified work and any deliverable result. Report incomplete coverage, lost eligibility or failed persistence independently, with the next safe action. |
| Analysis failed without a submission | Retain verified reasons and closed local observations independently. Explain missing or conflicting evidence without guessing why execution stopped or recommending a paid retry. |

For external Rules, explicitly explain that the copy is outside the immutable base. Offer a deliberate full run without reuse or a repository-owned Rules file already present in the base when equivalent. Do not silently drop Rules, use HEAD as a trusted substitute or accept arbitrary external content by hash alone. Assess immutable capture, mutation and provenance separately before considering support.

For each known failure name the stage and safe reason, observed count, bound and unit when known, affected guarantee, likely repeat work and remedy. Keep unknown values unknown. Derive machine codes at the point of decision. Use packaged English and Russian catalogs with fallback. Persist only bounded, validated fields where the existing result contract permits. A late write failure needs a separate terminal outcome because an earlier report can only assert eligibility. Never relabel a delivered review as missing or show success for unverified persistence.

#### Review of the decision

- An early stop changes unattended scripts. Warning and continuing preserves the old exit behavior but can still incur an unexpected charge. The approved plan stops explicit reuse when no file history can be prepared. Do not equate an ordinary cold start with inability to save.
- A smaller selection can still exceed an inventory limit. Tell operators when extra exclude patterns cannot help. Provide a model-free preview recipe showing total, selected and excluded counts. A changed base sacrifices earlier coverage and must never be selected automatically.
- A later inability to save may leave the review entirely useful. Do not ask for a new paid pass to diagnose it. Show how to inspect the existing result and the final write confirmation. Verify that every supported writer output passes the actual loader, including the authenticated envelope and byte limits.
- Separate locally enforceable limits from provider estimates. No prediction of completion, tokens saved or review quality can be inferred from path counts alone.
- The default now lands exactly on a GitLab pagination boundary. Read past a full page, verify each identity and keep uncertain writes ineligible for automatic retry or approval. Track delivery time and request counts separately from OCR token use. Check zero, 50 and 200 as explicit overrides. Do not silently clamp a valid override to the new default.
- Candidate qualification and limit fixes can proceed independently. Keep grouping and launch checks in WQ-11, then use both adjacent OCR versions for the large-range acceptance in WQ-08. WQ-09 owns final review and pin reconciliation. A missing optional diagnostic must not turn a verified completion into a failed review.

### Verification

1. **Boundary and regression** — Test below, equal and above each limit, including 255/256/257 all-selected and mixed inventories, 400/200, zero selection, excluded-only growth, multibyte and long paths, renames, gitlinks, binary and gitignore exclusions, duplicate rows, stale totals and changed excluded entries. Exercise both preview passes, hostile state, authenticated round trips, old versions, record corruption and a valid cold start.
2. **Cost and integrity** — Cover both `ocr-ci local range` and `ocr-ci review --local`. Count actual controlled model requests and check event order, exit code and state snapshots. Verify omitted, auto-discovered, staged and external Rules in split and equals forms, a missing base file, modified Rules, denied DLP, unsupported binary, proxy or Git settings, workspace and linked checkout cases. No paid calls, state destruction or path leaks on early refusal.
3. **Multiple runs** — Seed with fixed base and a clean head. Read the record in a fresh process, repeat unchanged, change one independent file, then alter shared evidence and one excluded row. Inspect exact model inputs, preview confirmation, file origins, retained findings and honest coverage at every step. Compare to a controlled cold run. Test interruption before and after assignment, resume, partial DLP filtering and stale or replaced state.
4. **Late failures** — Inject budget exhaustion with exit zero, missing completion, failed or waived tasks, provider rejection, unavailable trace, oversized result, report write failure, disk-full and atomic replace failure. Check actual retained artifacts and next-run behavior. Verify successful full review without history separately from a review with unfinished files. Ensure no automatic paid retry.
5. **Contracts and docs** — Check both locales and fallback, private JSON, console, Markdown, compatibility and redaction. Update README entry points, `docs/local.md`, the absolute copy recipe in `docs/development.md`, decision flow, signal ownership, operations, configuration and security references where applicable. Audit GitLab examples against actual CI behavior. Cross-link the limits table and add a drift test and agent route for limit changes.
6. **Gates** — Run focused incremental, reuse, continuation, artifact, CLI, report catalog, DLP history, integration, instructions and documentation tests. Run installed filtered-history and native reuse scenarios with `OCR_FEDERATION_QUALIFY_BINARY` and the relevant gitlink checks with `OCR_GITLINK_QUALIFY_BINARY`. Record skipped host cases separately. Exercise installed distributions outside the checkout. Compare line and branch coverage per changed module against the baseline, aiming for 95% where practical. Run `scripts/quality.sh check` at implementation handoff, secret and dependency checks before pushes and the protected ready matrix before merge.
7. **OCR adoption** — Complete the candidate checks below. Repeat the qualification matrix on the proposed code, verify both installed platforms and frozen evidence readback, and reconcile support metadata, launch identity, handoffs, preflight, compatibility notes and examples. If any capability lacks proof, retain the previous recommendation and record the affected scope.

### Latest Validation Results

2026-12-20 — On the 0.18.3 source, synthetic previews with 200 selected rows passed at 255 and 256 total rows and failed at 257 and 400. A separate private temporary record with valid authentication, empty file map and a synthetic counts map round-tripped through the low-level writer and reader at all four sizes. The application loader adopted 255, 256, zero and zero count entries respectively. The experiment isolates the reader's bound. It does not prove complete CLI behavior. No provider was invoked.

#### Local reuse and delivery

The installed wheel with OCR 1.14.15 and 1.14.16 on Darwin arm64 exercised both CLI entry points against real temporary Git repositories and a loopback model. Each accepted 400 rows with 200 selected, made zero model requests on repeat, sent only one edited file after changes to one selected and one excluded file, then completed 512 selected files. The 1.14.16 file record occupied 146,306 bytes. Both external Rules spellings, empty selection and 513 rows with and without exclusions stopped before model requests and preserved the prior record. A repeat with 512 unchanged files made no model requests. These measurements do not establish production costs.

The Linux loopback case also passed with emulated amd64 OCR. Native checks for history, continuation, federation, launch and gitlinks passed 291 cases. Fourteen local boundary cases including parsing and signed persistence used 1.35 user CPU seconds and 153,354,240 peak resident bytes for the whole pytest process on this host. These figures include interpreter and fixture overhead. Both adjacent cores retained the complete four-file partition after invalid grouping and HTTP rejection. The peer does not model production costs.

Private state sizing, mutation, interrupted writes, localized decisions, documentation, routing, CLI and qualification checks passed in focused tests. The first aggregate coverage measurement spanned source edits and was discarded. On stable inputs the local gate passed 8,661 tests. With the new routing and stability controls the isolated gate passed 8,669 tests with 179 skips and 90.90% coverage. All configured floors passed. Source, scripts and tests matched the local checkout before WQ-15. The wrapper tests independently rejected edits during pytest and during reporting.

#### Failed Analysis after a complete Review

The [PR observation](https://github.com/xeonvs/open-code-review-toolkit/pull/455#issuecomment-7883200281) cannot establish the historical cause. On Darwin arm64 with OCR 1.14.15 and 1.14.16 the initial control produced a token stop and HTTP rejection. It failed to verify that the peer actually received the final request. On 1.14.16 inspection of both sides showed that the local plan relay rejected the submission-only tool set. All three native protocols delivered partial reports without a plan and failed with one. Both success and failure had eleven passing debug phases. The journal on disk during requests still contained no transitions.

The native suite also exposed a stale expectation for a linked checkout with changed submodule pointers. Explicit reuse stopped before dispatch. Ordinary Review with Analysis still covered the ordinary files. The limits route now requires both outcomes. After correction, 693 focused tests passed without skips on 1.14.16. The stable gate before WQ-16 passed 8,682 tests with 180 skips and 90.91% coverage, including 99% for `review_analysis.py`. All configured floors passed. The native run supplements the default gate and uses no paid provider.

After the repair, the verified Darwin 1.14.15 and 1.14.16 binaries each completed the paired ordinary and restricted controls for all three protocols. The HTTPS peer saw the exact single submission declaration. The positive control returned a partial report with plan comparison. The separate HTTP 400 control verified peer receipt before checking the failure. The focused 1.14.16 plan, relay and qualification suite passed 195 tests.

#### Boundary checks and private diagnostics

The original test mistook earlier traffic for proof of the final operation.
Running the new protocol controls on the pre-fix implementation reproduced
`failed / not_submitted` instead of a partial report on all three protocols.
The [five reproduction cases](../../../local.md#reproduce-a-failed-analysis)
passed on both adjacent Darwin binaries after the fix. For the two HTTP 400
cases the server observed two primary requests and either one or two Analysis
requests in total. The checks coordinate the parallel tasks so the local
limit affects only the final submission. They inspect the on-disk checkpoint
during requests, the closed exchange history, CLI output, JSON and Markdown.
New candidate probes require both refusal cases as well as the three protocol
controls and workspace run. Previous receipts retain their original scope.

The focused Darwin run passed 666 checks with 14 skips. Seven retry checks
had excluded recent OCR versions. They now follow the recommendation and
passed separately on both adjacent versions. Seven TLS endpoint checks require
Linux. A source-only Linux setup failed to start isolated MCP. With the wheel
installed, all 31 plan, retry and endpoint tests passed using emulated Linux
amd64 OCR 1.14.16 and local peers. The stable local gate passed 8,690 tests
with 181 skips and 90.91% coverage. No paid provider was used.

#### OCR 1.14.16 candidate

2026-12-20 — Discovery found one new stable release. The local matrix for 1.14.15 → 1.14.16 returned `compatible` and `human-review-required`. The working tree stages 1.14.16 as the recommendation for review. The released GitLab example retains 1.14.15. No remote workflow or publication ran.

- Verified official checksums. The first emulated Linux attempt stopped with an OS error. The full retry passed with native arm64 Python and Git in Linux Docker, the same emulated amd64 OCR and unchanged timeouts. Darwin arm64 used a temporary verified launch entry. Both produced identical results for nine checks and eight native handoffs. This is local evidence only.
- Controlled peers verified plan isolation on Anthropic, OpenAI and OpenAI Responses. Changed-head review reused 15 of 17 files and requested two. Same-head continuation reused three and requested 14. A Rules change required the full range. These counts describe the fixtures only.
- [Grouping change](https://github.com/alibaba/open-code-review/pull/2316) — OCR now uses diff evidence and file relationships. The standard matrix omits the separate four-file semantic grouping probe. With the existing peer that probe passed on 1.14.15 and failed on 1.14.16. It saw no recognized grouping request and four separate reviews. A temporary peer handling `submit_review_groups` restored one verified four-file inventory and one accepted group with three main requests and one filter request. The small-change controls still passed without a grouping request.
- [GitLab change](https://github.com/alibaba/open-code-review/pull/2299) — Upstream corrected `old_line` for unchanged multiline range endpoints in its example. Toolkit posts single-line positions and already maps unchanged draft coordinates. The two posting and draft suites passed 129 tests. Retain the unchanged-line control and require endpoint tests before introducing multiline positions.
- The unregistered candidate correctly lacked read-miss classification on both platforms. Enabling only the exact candidate capability in disposable copies passed the live read-miss case on both. Seven additional Darwin cases initially failed without full candidate registration. All 13 selected launch, linked and workspace cases passed with a trial inventory. Two version-gated Tera and Analysis background controls also passed after extending their test scope there. These trials do not grant runtime support.

Installed qualification on the draft registry passed 107 Darwin checks and 26 Linux checks (amd64 OCR under emulation). These included installed local Analysis and GitLab handoffs with synthetic peers. No paid model or live forge writes were used.

**Local changes and remaining checks**

1. WQ-11 adds both protocols to the controlled peer and a supplemental native test. It checks inventory, bounded hint rows, accepted grouping and local small changes. Preserve historical readers. The live test distinguishes successful grouping from fallback. The original matrix by itself cannot establish that distinction.
2. Both full probes passed again with the updated peer. The installed Darwin executable matched the release digest. Local ChatGPT preflight with the draft registry accepted it without a model request. The override used for one candidate handoff at a time masks other capabilities. Run combined package checks with the normal registry. Keep separate file-read evidence, an unregistered negative control and the expanded Tera and background cases.
3. WQ-08 verified native assignment and terminal coverage on both versions, including grouping fallback, mixed inventory and external Rules. Native `plan_omitted` concerns generated guidance. It cannot establish a missing operator plan or a skipped file. Synthetic usage does not qualify production costs.

#### GitLab publication

The HTTP peer received 50 individual draft positions with the old default. The identical 101-finding case now delivers 100 verified inline discussions, a separate omission notice and a summary reporting one omission. Both discussions and notes reached page two. Direct mode covered 99, 100 and 101 findings plus explicit 50 and zero. The configuration contract covers malformed, negative, 101, 200 and 201 inputs. No live GitLab writes were made.

#### Protected promotion

The owner accepted OCR 1.14.16 with the existing minimum of 1.14.12.
All 12 required checks passed on [#455](https://github.com/xeonvs/open-code-review-toolkit/pull/455)
and [#457](https://github.com/xeonvs/open-code-review-toolkit/pull/457).
The tested feature head, protected dev squash and promotion to main have the
same tree. The [development workflow](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50642036153)
published and verified `0.18.4.dev178`. Both distribution hashes matched the
TestPyPI index. These checks cover development delivery only.

### Risks And Recovery

- An increased row bound can overwhelm byte caps or amplify replay. Keep independent caps, benchmark adversarial inputs and reject before unbounded allocation. If sizing fails, retain the previous safe cap and specific diagnostic until the target is proven.
- A new state shape can invalidate older readers. Keep compatible records readable, version incompatible changes explicitly and fail closed on unknown versions. Never downgrade by editing signed files. Check upgrades and rollback with synthetic slots.
- A late failure cannot be predicted in full. Retain the admitted report, acknowledge only confirmed writes, and avoid encouraging repeat spending. Preserve previous valid state on refusal and prevent stale completion after an interrupted assignment.
- A changed exit contract can affect scripts. Document the migration and test the explicit full-review path. Preserve independent hard refusals even when reuse is omitted.

### Resume Point

No unfinished in-scope repository work remains.

### Plan Fidelity Check

- [x] Both reported failures, the additional reader constraint, cost protection and documentation audit have owners and observable checks.
- [x] Local candidate results, trial-only checks and outstanding adoption work are recorded separately.
- [x] Goals, constraints, rejected shortcuts, staged changes, safety controls and recovery are mapped to the queue.
- [x] The first unfinished step is independent of private data, approval for paid work and stable publication.

### Reconciliation Check

- [x] The target follows the latest stable patch. No competing draft or assigned issue was found. Keep the active plan and workflow pointer together and verify the draft base, head and milestone on GitHub.

### Closure Gate

- [x] The implementation queue, aggregate review, protected promotion and installed checks are complete. This archive records the 0.18.4 prepublication handoff.

### Post-Close Delivery

Required outside the closed repository plan. Run the focused release contracts and complete the signed release PR. Follow the [release sequence](../../../release.md#release-required-changes) under the full release request. Verify publication, receipt, tag, artifact hashes, supported installations, issue and milestone closure, and branch alignment under the applicable protection rules.

### Handoff Notes

No in-scope repository work remains. The protected workflow owns publication. Verify delivery through the receipt on [#456](https://github.com/xeonvs/open-code-review-toolkit/issues/456), close milestone 41 and reconcile both branches. BL-020 and BL-016 remain design decisions only.

## Recently Completed

- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
