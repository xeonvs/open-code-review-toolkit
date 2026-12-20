# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.18.4 — Review limits, cost warnings and reliable local history

Status: active
Owner: root
Last Updated: 2026-12-20
Release classification: release-required
Target release: 0.18.4

### Goal

Before any paid review, explain what work the toolkit can perform and whether it can retain file history. Support a large comparison with many excluded files. After execution, distinguish actual coverage, delivered findings, history saved and work still needed. Prove the result on the next invocation.

### Plan Origin

direct_execution

### Requested Scope

Prepare the plan and open a draft against dev for [v0.18.4](https://github.com/xeonvs/open-code-review-toolkit/milestone/41). The current handoff ends at the draft. The queue below describes proposed implementation and verification after review of this plan.

Audit limits along the review path from local and CI selection through execution, admission, reporting, delivery and recovery. Correct the confirmed local reuse failures first. Inventory other ways to spend the budget without obtaining the requested result, with a specific test and disposition for each. Keep release pins unchanged at intake.

### Requirement Traceability

| Requirement | Outcome | Source | Work queue | Acceptance | Status |
| --- | --- | --- | --- | --- | --- |
| REQ-001 | Identify the failing checks and affected guarantees | Reported large comparison and external Rules fallback | WQ-01, WQ-02 | Reproduce both without paid calls and classify adjacent failure paths | in_progress |
| REQ-002 | Put related limits in one importable module and audit documentation | Owner request | WQ-02, WQ-03, WQ-07 | One owner per quantity, tested units, linked documentation and no silent drift | pending |
| REQ-003 | Allow large inventories with a bounded selected set | Preview and history readback failures | WQ-03, WQ-05, WQ-08 | New process consumes saved history, validates every row and avoids proven repeat work | pending |
| REQ-004 | Prevent avoidable spend and disclose fallback before a model request | Owner cost concern and Rules recipe | WQ-04, WQ-05, WQ-08 | Controlled provider and event order prove the decision, count and recovery instructions | pending |
| REQ-005 | Explain incomplete work, delivery and persistence independently | Owner outcome concern | WQ-06, WQ-07, WQ-08 | Published facts match terminal status, verified writes and follow-up inputs | pending |
| REQ-006 | Preserve trust boundaries and ship a reviewable change | Repository contracts | WQ-02 through WQ-09 | Privacy, resource, compatibility, installation and review gates pass before promotion | pending |

### Explicit Non-Goals

No product changes, paid model calls, merge or publication in this draft preparation. No upstream OCR changes, new service, shared CI cache, change of model, budget defaults, automatic approval or DLP policy. Avoid a new switch for each limit. No implicit range splitting, silent truncation, automatic paid retry or reconstruction of trusted history from a report.

### Constraints

- Keep all untrusted reads, serialization, replay and private state bounded. Preserve isolated Git identity, no lazy fetch, worktree locking, key and slot binding, atomic writes, permissions, cleanup, qualified binaries and exact second preview.
- Keep excluded rows in the immutable comparison. An exclusion is neither a reviewed file nor proof that a later change is safe. Uncertain history must never authorize a skip, carry or continuation.
- Keep reasons stable and path-free. Use allowlisted codes, counts and units. Do not copy native errors, file names, Rules contents, provider data or private inputs to public diagnostics, tests or PRs.
- Local reuse is opt-in. Preserve ordinary full reviews, read-only preview, workspace restrictions and GitLab policy authority. Share limit definitions only when meaning, unit and enforcement agree.

### Inputs And Sources

- Owner request and two local observations on [v0.18.3](https://github.com/xeonvs/open-code-review-toolkit/releases/tag/v0.18.3). Only synthetic examples belong in this plan.
- Code owners in `src/ocr_toolkit/` include `review_runner.py`, `local_incremental.py`, `local_incremental_state.py`, `local_reuse.py`, `local_continuation.py`, `local_incremental_dependencies.py`, `local_incremental_replay.py`, `result_contract.py`, `evidence/gitlink_projection.py` and `reporting/`.
- [Local review](docs/local.md#review-a-fix-after-an-earlier-review), [development](docs/development.md), [decision flow](docs/review-decision-flow.md), [signal ownership](docs/engineering/review_signal_ownership.md), [project principles](docs/engineering/project_principles.md), [security](docs/security.md) and [release process](docs/release.md).

### User Decisions And Answers

The owner requested a plan and draft, a common home for limits, documentation checks and protection against wasted review spend. Keep the existing CLI small. Treat the policy below as a proposal until agreed. No new paid run is needed to reproduce these failures.

### Completed Baseline State

The latest stable tag, main and dev agreed at `885e804`. The branch is `codex/0.18.4-review-limits`. No open issue or competing dev draft was present at intake.

1. Successful completion of all selected work can coexist with missing file history. The supplied summary is consistent with the preview bound. Private project data and the exact native preview were unavailable. Independent synthetic evidence establishes the failure mechanism.
2. Both passes through `_preview` apply `MAX_FILES = 256` to selected **plus excluded** rows. The extended path collapses failures into `reuse_comparison`, clears the comparison and prevents verification of fresh history. Missing history on a first run has a different cause and should still allow seeding.
3. `LocalReuse.inspect` builds counts for all paths and keys for selected paths. `LocalReuse.load` bounds both maps at 256. Increasing only the preview limit can produce a record that the next run silently rejects. Other consumers use the same constant for group members, coverage, dependency observations and checkpoint data.
4. An external operator `--rule` bypasses repository staging. Incremental preparation accepts only the toolkit-staged custom Rules path and reports a generic configuration fallback otherwise. A repository-relative file comes from the immutable base. An absolute path inside the checkout can still be repository-owned. Automatic discovery uses separate validated rule layers. The development guide mentions omitting reuse earlier, away from the copy recipe.
5. Delivery precedes history persistence. `begin_review` can invalidate prior completions before dispatch. A refusal must occur before this mutation. Preserve invalidation once work is assigned, even if execution is interrupted.

### Current Work Queue

- [x] WQ-01 — REQ-001. Characterize the preview and readback boundary on the released code. Trace the external Rules branch, publication order and existing advice. `done`
- [ ] WQ-02 — REQ-001, REQ-002, REQ-006. Convert findings into failing synthetic regression tests. Complete the limit and consequence inventory below, including controls for genuinely incomplete review. Review the proposed policy before changing CLI behavior. `pending`
- [ ] WQ-03 — REQ-002, REQ-003, REQ-006. Extract typed, unit-specific bounds into `src/ocr_toolkit/review_limits.py` without changing values first. Separate comparison rows, file keys, group and replay work, serialized bytes and argument bytes. Measure headroom before selecting increased bounds. `pending`
- [ ] WQ-04 — REQ-004, REQ-006. Return a structured eligibility decision from preparation, selection and confirmation. Apply it in the runner before assignment and provider dispatch. Cover external Rules, comparison failures and every existing full-run fallback. `pending`
- [ ] WQ-05 — REQ-003, REQ-004, REQ-006. Change preview, exact Git comparison, sizing, persistence and reload together. Prove repeated invocations and interrupted recovery. Keep independent file history available when only strict finding carry is unavailable. `pending`
- [ ] WQ-06 — REQ-005, REQ-006. Project actual coverage, disposition of findings, eligibility, write outcome and repair guidance through localized output and existing readers. Verify late failures and partial runs. `pending`
- [ ] WQ-07 — REQ-002, REQ-005, REQ-006. Publish the limits reference, update both CLI recipes, architecture and agent routes, check documentation against code and add the appropriate Towncrier entry. `pending`
- [ ] WQ-08 — REQ-003, REQ-004, REQ-005, REQ-006. Exercise installed commands across multiple processes with a controlled provider and qualified native executable. Measure resource use, observable model requests and coverage, then review the aggregate range. `pending`
- [ ] WQ-09 — REQ-006. Reconcile remaining findings, compatibility, user guidance and release checks. Keep release delivery subject to owner authorization. `pending`

Commit each coherent layer with its tests and current plan state. Self-review before staging, push each verified slice to the same draft and inspect its checks. Keep behavior changes distinct from mechanical extraction. Do not enable a larger writer before readers and the pre-dispatch gate agree.

### Locked Decisions

#### Limit ownership and audit

Use one pure module for review limits owned by the toolkit. Keep separate constants for independent contracts even at equal values. Reference canonical Git, evidence, DLP, provider and protocol owners without duplicating their numbers or guessing upstream limits. Build one operator index in `docs/review-limits.md`. Bind each row to its identifier, unit, value or configuration source, scope, enforcement stage, affected outcome, remedy, code owner and boundary test. Check parity in CI, including missing rows, stale values and conflicting examples.

| Current boundary to verify | Observed value or source | Required distinction |
| --- | --- | --- |
| Preview capture and incremental parser | 2,000,000 bytes, 256 rows, 512 path characters | Capture versus parse, total versus selected, supported paths versus unsafe ones |
| Immutable diff and native coverage | 20,000 raw diff entries, 10,000 records per coverage array | Different contracts, no inference that either size is safe for history |
| Reuse and baseline | 256 file and count entries today, 2,000,000 state bytes | Selected identities versus complete count map, serialized envelope versus logical entries |
| Replay and findings | 32 replays per group, 2,048 argument bytes, 512 findings, 24,000 characters per bounded text field | Lost carry proof versus lost file completion |
| Continuation, trace and exclusions | 2,000,000 continuation bytes, 32,000 exclusion argument bytes, separate source and debug trace budgets | Checkpoint versus history, encoded argument size versus number of paths |
| Remaining review path | CLI defaults, native preview, evidence, context, provider, Analysis, report, DLP and posting owners | Record every applicable ceiling, timeout, retry, token or tool budget, omission and hard failure. Mark runtime-only uncertainties explicitly. |

Start with a synthetic 400-row inventory containing 200 selected paths. Evaluate 512, 1,024 and larger inventories under existing byte and work bounds. Pick a documented total-row ceiling from measured encoded size, CPU, peak memory, bounded Git work and worst-case reload. Test selected capacity separately, including more than 256 selected. Preserve the existing selected bound until evidence supports increasing it. Guarantee the 400/200 case for ordinary supported short paths. Never solve the issue by globally raising `MAX_FILES` or discarding excluded rows.

#### Proposed decision before spending

Use the existing model-free preview with the effective refs, options, Rules and qualified binary. Validate the complete comparison and predictable state size before `begin_review`, checkpoint invalidation or model execution. Verify the same decision after narrowing or continuation preparation. Keep preflight and native preview distinct from a paid invocation. Check early returns in the runner as well as the incremental session. A missing session must retain the reason for its absence.

| Condition | Proposed action and observable result |
| --- | --- |
| Mandatory safety or input check failed | Preserve the hard stop. Never suggest omitting reuse to bypass that failure. |
| Nothing is selected | Explain the empty selection and exclusions. Avoid a charge or replacement of valid history with a claimed new completion. |
| First run, changed settings or no matching history, but a new record can be saved | Explain the full selection and reason before launch. Permit seeding. Never promise that a write will succeed. |
| Valid history with reusable paths | Verify exact exclusions. Explain fresh, carried, skipped and resumed counts before dispatch. If no work remains, prove zero paid requests. |
| Explicit reuse cannot record any history for a predictable reason | Stop before spending, preserve valid state, return a documented nonzero outcome and explain how to opt into an ordinary full review by omitting `--reuse`. No interactive prompt or new flag. |
| Only carry or narrowing is unavailable | Explain what can still be saved, any expanded full workload and why. Preserve launch safeguards and independent history. |
| Explicit Analysis or diagram requires a full selection | State that choice and whether history can still be seeded. Keep auto Analysis, advice, plan and non-reuse behavior distinct. |
| Only execution can reveal the failure | Preserve verified work and any deliverable result. Report incomplete coverage, lost eligibility or failed persistence independently, with the next safe action. |

For external Rules, explicitly explain that the copy is outside the immutable base. Offer a deliberate full run without reuse or a repository-owned Rules file already present in the base when equivalent. Do not silently drop Rules, use HEAD as a trusted substitute or accept arbitrary external content by hash alone. Assess immutable capture, mutation and provenance separately before considering support.

For each known failure name the stage and safe reason, observed count, bound and unit when known, affected guarantee, likely repeat work and remedy. Keep unknown values unknown. Derive machine codes at the point of decision. Use packaged English and Russian catalogs with fallback. Persist only bounded, validated fields where the existing result contract permits. A late write failure needs a separate terminal outcome because an earlier report can only assert eligibility. Never relabel a delivered review as missing or show success for unverified persistence.

#### Review of the proposal

- An early stop changes unattended scripts. Warning and continuing preserves the old exit behavior but can still incur an unexpected charge. Decide this policy before WQ-04. Do not equate an ordinary cold start with inability to save.
- A smaller selection can still exceed an inventory limit. Tell operators when extra exclude patterns cannot help. Provide a model-free preview recipe showing total, selected and excluded counts. A changed base sacrifices earlier coverage and must never be selected automatically.
- A later inability to save may leave the review entirely useful. Do not ask for a new paid pass to diagnose it. Show how to inspect the existing result and the final write confirmation. Verify that every supported writer output passes the actual loader, including the authenticated envelope and byte limits.
- Separate locally enforceable limits from provider estimates. No prediction of completion, tokens saved or review quality can be inferred from path counts alone.

### Verification

1. **Boundary and regression** — Test below, equal and above each limit, including 255/256/257 all-selected and mixed inventories, 400/200, zero selection, excluded-only growth, multibyte and long paths, renames, gitlinks, binary and gitignore exclusions, duplicate rows, stale totals and changed excluded entries. Exercise both preview passes, hostile state, authenticated round trips, old versions, record corruption and a valid cold start.
2. **Cost and integrity** — Cover both `ocr-ci local range` and `ocr-ci review --local`. Count actual controlled model requests and check event order, exit code and state snapshots. Verify omitted, auto-discovered, staged and external Rules in split and equals forms, a missing base file, modified Rules, denied DLP, unsupported binary, proxy or Git settings, workspace and linked checkout cases. No paid calls, state destruction or path leaks on early refusal.
3. **Multiple runs** — Seed with fixed base and a clean head. Read the record in a fresh process, repeat unchanged, change one independent file, then alter shared evidence and one excluded row. Inspect exact model inputs, preview confirmation, file origins, retained findings and honest coverage at every step. Compare to a controlled cold run. Test interruption before and after assignment, resume, partial DLP filtering and stale or replaced state.
4. **Late failures** — Inject budget exhaustion with exit zero, missing completion, failed or waived tasks, provider rejection, unavailable trace, oversized result, report write failure, disk-full and atomic replace failure. Check actual retained artifacts and next-run behavior. Verify successful full review without history separately from a review with unfinished files. Ensure no automatic paid retry.
5. **Contracts and docs** — Check both locales and fallback, private JSON, console, Markdown, compatibility and redaction. Update README entry points, `docs/local.md`, the absolute copy recipe in `docs/development.md`, decision flow, signal ownership, operations, configuration and security references where applicable. Audit GitLab examples against actual CI behavior. Cross-link the limits table and add a drift test and agent route for limit changes.
6. **Gates** — Run focused incremental, reuse, continuation, artifact, CLI, report catalog, DLP history, integration, instructions and documentation tests. Run installed filtered-history and native reuse scenarios with `OCR_FEDERATION_QUALIFY_BINARY` and the relevant gitlink checks with `OCR_GITLINK_QUALIFY_BINARY`. Record skipped host cases separately. Exercise installed distributions outside the checkout. Compare line and branch coverage per changed module against the baseline, aiming for 95% where practical. Run `scripts/quality.sh check` at implementation handoff, secret and dependency checks before pushes and the protected ready matrix before merge.

### Latest Validation Results

2026-12-20 — On the 0.18.3 source, synthetic previews with 200 selected rows passed at 255 and 256 total rows and failed at 257 and 400. A separate private temporary record with valid authentication, empty file map and a synthetic counts map round-tripped through the low-level writer and reader at all four sizes. The application loader adopted 255, 256, zero and zero count entries respectively. The experiment isolates the reader's bound. It does not prove complete CLI behavior. No provider was invoked.

### Risks And Recovery

- An increased row bound can overwhelm byte caps or amplify replay. Keep independent caps, benchmark adversarial inputs and reject before unbounded allocation. If sizing fails, retain the previous safe cap and specific diagnostic until the target is proven.
- A new state shape can invalidate older readers. Keep compatible records readable, version incompatible changes explicitly and fail closed on unknown versions. Never downgrade by editing signed files. Check upgrades and rollback with synthetic slots.
- A late failure cannot be predicted in full. Retain the admitted report, acknowledge only confirmed writes, and avoid encouraging repeat spending. Preserve previous valid state on refusal and prevent stale completion after an interrupted assignment.
- A changed exit contract can affect scripts. Document the migration and test the explicit full-review path. Preserve independent hard refusals even when reuse is omitted.

### Resume Point

WQ-02 — After plan review, add synthetic boundary tests for full preview, fresh-process readback and external Rules. Trace each predictable failure through the last pre-dispatch decision before changing any cap. No live provider is required.

### Plan Fidelity Check

- [x] Both reported failures, the additional reader constraint, cost protection and documentation audit have owners and observable checks.
- [x] Goals, constraints, rejected shortcuts, staged changes, safety controls and recovery are mapped to the queue.
- [x] The first unfinished step is independent of private data, approval for paid work and stable publication.

### Reconciliation Check

- [x] The target follows the latest stable patch. No competing draft or assigned issue was found. Keep the active plan and workflow pointer together and verify the draft base, head and milestone on GitHub.

### Closure Gate

- [ ] Complete the queue, review the final diff and resolve each audited limit or explicitly record its remaining impact. Confirm installed behavior and the protected checks. Archive the full plan during authorized release preparation.

### Post-Close Delivery

Pending outside the closed repository plan. Follow the [release sequence](docs/release.md#release-required-changes) with fresh authorization. Verify publication, receipt, tag, artifact hashes, supported installations, issue and milestone closure, and branch alignment under the applicable protection rules.

### Handoff Notes

Keep the PR in draft. The product behavior and limits described as proposed remain unimplemented. Use synthetic data for all public evidence.

## Recently Completed

- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](docs/engineering/execution_history/plans/2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](docs/engineering/execution_history/plans/2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](docs/engineering/execution_history/plans/2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](docs/engineering/execution_history/plans/2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](docs/engineering/execution_history/plans/2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](docs/engineering/execution_history/plans/2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
