# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.19.0 — OCR compatibility, telemetry, local workload and Actions evidence

Status: done
Owner: root
Last Updated: 2026-12-23
Release classification: release-required
Target release: 0.19.0

### Goal

Qualify both new OCR releases, fix lost cache accounting, make offline results interpretable and reduce redundant GitLab requests. Let an operator preview local work and reconcile it with execution and subsequent reuse. Include Actions evidence only if the bounded trial adds information beyond changed lines.

### Plan Origin

direct_execution

### Requested Scope

Research the three original directions and all four open issues, prepare and self-review the complete patch plan locally and present it for owner approval. The owner approved implementation and local installation of OCR 1.15.0 with a matching minimum. The owner authorized logical commits, push, a draft PR and validation through merge readiness. The owner subsequently authorized full stable delivery on December 23, including guarded alignment after publication.

### Requirement Traceability

| ID | Outcome and source | Queue | Acceptance evidence | State |
| --- | --- | --- | --- | --- |
| REQ-001 | Owner request for research, a full plan and self-review without commits | WQ-01, WQ-02 | Three baselines, competing approaches, reviewed scope and local handoff | done |
| REQ-002 | Avoid an unexpected paid full pass after a local selection or reuse change | WQ-03, WQ-04, WQ-05, WQ-08 | V1–V3 show the planned partition, refusal or uncertainty without inference or persistent changes | done |
| REQ-003 | Explain incremental effectiveness and its limits to users and agents | WQ-03, WQ-04, WQ-06, WQ-08 | V2–V4 reconcile dispatch, delivery, prior eligibility, measured usage and subsequent reuse | done |
| REQ-004 | Assess BL-010 against an actual workflow change and qualify one narrow slice | WQ-01, WQ-03, WQ-07, WQ-08 | V5 proves added value and bounded behavior or records an explicit deferral with evidence | done |
| REQ-005 | Retain maintenance alignment guidance, verify dependencies and prepare a reliable minor release | WQ-03, WQ-08, WQ-09, WQ-10 | V6–V7, separate internal CI reuse measurement and delivery gates | done |
| REQ-006 | [#462](https://github.com/xeonvs/open-code-review-toolkit/issues/462) and [#463](https://github.com/xeonvs/open-code-review-toolkit/issues/463) adjacent OCR qualification | WQ-11, WQ-08 | V8 and separate support decisions for both tags | done |
| REQ-007 | [#464](https://github.com/xeonvs/open-code-review-toolkit/issues/464) cache accounting and spend | WQ-12, WQ-13, WQ-08 | V9–V10 from native counters through legacy readers and offline HTML | done |
| REQ-008 | [#465](https://github.com/xeonvs/open-code-review-toolkit/issues/465) parts 1–2, severity and interpretation | WQ-13, WQ-14, WQ-08 | V10–V11 including accessibility, missing observations and both locales | done |
| REQ-009 | #465 part 3, reduce redundant collection without silently losing observations | WQ-15, WQ-16, WQ-08 | V12–V13, exact transport counts, equivalence and explicit freshness limits | done |

### Explicit Non-Goals

- No merge, paid runs or release operations during draft preparation. No changes to upstream OCR.
- No shared GitLab history, Analysis-only mode, automatic retries, model profiles, profile routing, settings file, second forge, MR traversal or new CI variable. No modification of approved budget defaults or weakening of DLP and history checks.
- No token, time or currency prediction from file counts. No telemetry service, raw prompt logging or cross-project run database. No import of private project data.
- No workflow execution, dependency updates by the evidence pack, network ref resolution, version inference from comments, automatic findings or change to Analysis auto-selection.

### Constraints

- Preserve the local changes to the agent route, contributor intake, release procedure and recent completion record. The current minor release follows 0.18.4. Keep published pins and markers until release preparation.
- Keep review decisions with the current source, Rules, Analysis, history and evidence owners. One preparation path must serve simulation and dispatch. A preview never approves a later invocation. Revalidate under the existing lock before real work.
- Keep terminal text and Markdown in the report catalogs, including Russian and English. Machine codes are stable and locale-independent. Keep current result readers, status semantics and private output protections intact.
- Protect storage and execution separately. Transient, owner-only work and coordination locks may be necessary. Never modify earlier reports, history, keys, checkpoints, live credentials or pending publication artifacts in preview.

### Inputs And Sources

- [Roadmap](../../../../ROADMAP.md), [BL-010](https://github.com/xeonvs/open-code-review-toolkit/blob/ebb4eadb678eec529a7b6bb559e7cb2b9eb311dc/docs/codex/TASKS_BACKLOG.md#bl-010-add-evidence-packs-from-demonstrated-use-cases), [activation and cost criteria](../../../development.md#planning-and-documentation-lifecycle), [project principles](../../project_principles.md).
- [Local review](../../../local.md), [current cost checks](../../../review-limits.md), [decision flow](../../../review-decision-flow.md), [signal ownership](../../review_signal_ownership.md), [security](../../../security.md), [limits](../../../../src/ocr_toolkit/review_limits.py).
- [Evidence contracts](../../../review-context.md), [ecosystem extension rules](../../../development.md#extending-ecosystem-evidence), [GitHub workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax), [existing dependency updates](../../../../.github/dependabot.yml).
- [Release procedure](../../../release.md), [compatibility](../../../compatibility.md), [validation stages](../../../development.md#qualification-stages) and [current CI reuse policy](../../../release.md#reuse-of-source-tests).
- [Qualification run](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/50850784564), [patch diff](https://github.com/alibaba/open-code-review/compare/v1.14.16...v1.14.17), [minor diff](https://github.com/alibaba/open-code-review/compare/v1.14.17...v1.15.0), [usage resolver](https://github.com/alibaba/open-code-review/blob/v1.15.0/internal/llm/usage_resolver.go) and [support window](../../../../scripts/ocr_qualification/contracts.py).
- [Telemetry guide](../../../telemetry.md), [usage](../../../../src/ocr_toolkit/result_usage.py), [publication reader](../../../../src/ocr_toolkit/telemetry/publications/usage.py), [cost](../../../../src/ocr_toolkit/telemetry/metrics/cost.py), [snapshot](../../../../src/ocr_toolkit/telemetry/snapshot.py), [refresh selection](../../../../src/ocr_toolkit/telemetry/collection/updates.py) and [GitLab GraphQL](https://docs.gitlab.com/api/graphql/).

### User Decisions And Answers

- The owner explicitly raised the patch target to 0.19.0 because the OCR 1.15.0 floor drops all 1.14.x versions. The owner requested all three investigations and approval before implementation. The initial local-only hold was lifted for PR delivery. Preserve the earlier agreement to include local maintenance instructions in the next release.
- The owner added incoming issues to planning. All four were open without milestones on December 22. Include both qualification decisions, the pricing correction and all parts of #465. Keep the OCR minor upgrade separate from the Toolkit patch decision.
- Favor a small CLI, clear human and agent instructions, tests at actual boundaries and about 95% coverage where practical. Existing enforced gates still apply. The product plan is approved. Release actions remain outside local implementation.

### Completed Baseline State

**Local preview.** At b2beda8 the installed OCR identifies as 1.14.16 on Darwin arm64. Local preflight checks prerequisites. The documented native preview counts selection with separately supplied Rules. Repository-relative Toolkit Rules come from BASE, so native counts can differ. The [runner](../../../../src/ocr_toolkit/review_runner.py) rejects raw preview forwarding. Its own first preview, [selection](../../../../src/ocr_toolkit/local_reuse_session.py), exact second preview and checkpoint reconstruction can change the eventual workload. A failed second preview or continuation setup can restore a full pass. Explicit Analysis or a requested diagram can also require the full range.

The current path prepares deliverables in [local_cli](../../../../src/ocr_toolkit/local_cli.py), removes prior status and ephemeral evidence, can link native auth storage, and creates a signing key through [identity_key](../../../../src/ocr_toolkit/local_reuse_state.py). [LocalReuse.begin](../../../../src/ocr_toolkit/local_reuse_files.py) both checks record size and invalidates assigned work. A return just before the model subprocess would already be too late.

**Reuse.** The current dispatcher knows planned counts. [IncrementalReport](../../../../src/ocr_toolkit/reporting/reuse.py) already carries fresh completions, proven carry, skips, native resume, unfinished work, groups and file eligibility, including compact JSON. [Local Markdown](../../../../src/ocr_toolkit/providers/local.py) already prints counts and usage. Reasons are partly translated strings and the final persistence outcome arrives after report publication. A scope mismatch proves only a settings mismatch. A previous completion can come from an older run. History has no equivalent full-review cost baseline. Reuse these facts rather than constructing another ledger.

**Actions.** A structural read of the 11 workflow files found 70 external step uses, 12 action targets across 10 repositories, all at full 40-hex refs, no mixed refs per target and no job-level calls. Current [YAML selection](../../../../src/ocr_toolkit/evidence/collectors/sources.py) recognized all 11, with zero image facts and no matching manifest or infrastructure adapter. Existing CI advice checks permissions. Monthly Dependabot and selected project tests cover updates and specific pins. Historical b35a482 changed nine setup-uv references and three CodeQL step references. Today setup-uv occurs nine times across six workflows. A reviewer still needs to know whether a change left another workflow on a different ref. Present inventory alone establishes no defect.

### Current Work Queue

Work in dependency order. Each implementation item is a reviewable slice with its own tests and documentation. Keep the approved feature branch separate from protected branches.

- [x] WQ-01 — REQ-001, REQ-004. Trace actual entry points, preparation writes, existing reports, workflow references and the cheaper controls. `done`
- [x] WQ-02 — REQ-001. Validate plan and conduct adversarial self-review. Prepare proposed decisions for owner review. `done`
- [x] WQ-03 — REQ-002, REQ-003, REQ-004, REQ-005. Stable v0.18.4, aligned dev and main at b2beda8, no open PR or matching milestone, issues #462–465 included locally. Preserve dirty changes. Reuse applicable baseline tests and check dependencies. Use the existing draft or a fresh `codex/0.19.0-review-preview` branch from aligned dev when authorized. Confirm the Actions trial scope before promoting a slice of BL-010. `done`
- [x] WQ-04 — REQ-002, REQ-003. Characterize both local dispatch entry points. Extract a pure workload decision and typed reasons before state mutation. Split record sizing and revalidation from invalidation. Retain the real execution order. Run V1–V2. `done`
- [x] WQ-05 — REQ-002. Add the isolated preparation path, CLI, safe human and JSON views, error handling and installed checks. Run V1–V3 including real no-dispatch witnesses. `done`
- [x] WQ-06 — REQ-003. Reconcile planned, completed, omitted and saved work in existing local results. Run V2–V4 on multi-run cases and document the meaning of each count. `done`
- [x] WQ-07 — REQ-004. Independently after WQ-03, compare a historical update and a synthetic missed pin with existing evidence. Apply V5 before integrating the bounded pack. Recheck WQ-04–06 with any new evidence present. `done`
- [x] WQ-11 — REQ-006. Start after WQ-03. Reconcile adjacent evidence, strengthen classification and run V8 before finalizing runtime selection and preview parity. `done`
- [x] WQ-12 — REQ-007. After WQ-03, reproduce the accounting failure across the delivered handoff, fix normalization, compatibility and rates. Confirm candidate semantics with WQ-11 before sign-off. Run V9 before WQ-06 consumes the new counters. `done`
- [x] WQ-13 — REQ-007, REQ-008. After WQ-12, add priced cohorts and spend views with shared localized units. Run V10. `done`
- [x] WQ-14 — REQ-008. After WQ-03, fix observations and denominators before presentation. Integrate the shared WQ-13 formatters and severity system, then run V11. `done`
- [x] WQ-15 — REQ-009. After WQ-14 observation fixtures, add the paginated reaction lookup and measure REST equivalence with V12. `done`
- [x] WQ-16 — REQ-009. Isolate opt-in refresh selection from WQ-15. Qualify checkpoint, snapshot and recovery behavior with V13 both with and without GraphQL. `done`
- [x] WQ-08 — REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009. Review the combined change, docs, instructions, shipped examples, limits, dependency and OCR decisions. Run V1–V6 and V8–V13 and triage every finding. Keep maintenance, upgrades and product slices separable. `done`
- [x] WQ-09 — REQ-005. Reviewed #467 and verified the protected promotion #468. Track the remaining release validation under WQ-10. `done`
- [x] WQ-10 — REQ-005. Removed the temporary OCR selector and transition tests, retained permanent Linux and macOS pin checks, reconciled examples, markers, notes and the handoff. `done`

### Locked Decisions

Full release delivery is authorized. The following product choices are approved for implementation.

#### A. One preview switch

Propose `ocr-ci local range BASE HEAD --reuse --preview` and `--preview=json` for agents. Apply the same switch to local commit and workspace sources, preserving workspace exclusions and the prohibition on workspace reuse. A bare switch must never consume a revision. Keep the lower-level `review --local` output contract intact and exercise it as a dispatch parity check. Reject forwarded preview, duplicate or invalid modes, output and debug destinations in preview. Keep `--plan` exclusively for Analysis input. Ordinary invocations remain unchanged.

1. Use the same argument interpretation, immutable sources, staged policy bytes, DLP, capability checks, effective options, snapshot limits and selection proof as dispatch. Select preview before report allocation, cleanup or credential setup. Use isolated temporary artifacts and the original checkout identity. Disable network discovery, lazy fetch, telemetry, token refresh, provider checks, external MCP calls and publication. Allow only qualified local preparation and native selection. Unknown execution requirements must fail safely or be explicitly unverified.
2. Read existing private history under its usual checks. An absent slot can yield a cold plan without creating a key. Never treat unreadable, malformed or conflicting state as proven reuse. Validate continuation input in disposable storage. Recheck narrowed selection, record capacity and authority before reporting. Show a full fallback with its cause when that is what the runner would do. Preserve hard refusals. Never save a trial or use it as an execution receipt.
3. Print totals, exclusions, selected files, planned fresh files, carry candidates, skips, resume candidates, decision and reason, effective Review and Analysis settings and any unverified checks. Include disabled, conditional and unlimited states. Use unknown for unverified defaults. The default Analysis budget is 100,000, explicit zero means unlimited and auto rejects zero. Advice still implies a primary review on real execution. No guarantee about future writes, reachability, model groups, token use or final finding admission.
4. Version a bounded, path-free JSON result on stdout, with safe diagnostics on stderr. Propose `ocr-preview/v1` with `decision` (full, narrowed, resume, no_fresh_work, refused, unknown), `reason`, `files`, `review`, `analysis` and `unchecked`. Preserve the existing refusal code and measured value/limit when available. Use exit 0 only for a proven work decision, 2 for invalid or unverified selection and the existing temporary-failure convention for contention. Keep parse failures safe. Neither JSON nor text may resemble a delivered review or unblock an approval.

#### B. Explain work once

Use the same decision object for preview and the actual dispatch notice. Capture safe reason codes where the decisions occur. Keep refusal, full-pass reason, narrowing failure, lost finding carry and later history eligibility distinct. Never reconstruct specific causes from a digest mismatch or translated message.

- Require total = excluded + selected. At dispatch, selected = fresh + candidate carry + skipped + resume candidates, counted as disjoint files. Show how many selected files were assigned fresh work with numerator and denominator. For zero or unknown denominators omit the percentage. Separate soft budgets from observed usage.
- After execution, reconcile fresh completed, unfinished, native reused, confirmed carry, unconfirmed carry and skips against the actual manifest and original selection. A skipped file has no current findings guarantee. Preserve dropped findings and partial or missing coverage. Never count the same resumed file twice. Preserve the independent native coverage display.
- Use the existing incremental JSON and compact fallback, console and Markdown. Assess additive reader compatibility before extending v1 and version incompatible layouts. Keep admission before delivery and the write confirmation on the terminal after save. Verify the next run can actually read it. No report rewrite after publication.
- Show observed usage only when validated by existing normalization, with Analysis identified separately where supported. Never add nested or overlapping usage twice. Compare file origins and eligibility with the verified prior scope when available. Without comparable history say so. Use paired controlled runs for cost evaluation. Do not retain new per-run token histories or calculate money saved from a skip ratio.

#### C. One conditional GitHub Actions pack

Test a precise question. When a patch changes an action ref in one workflow, can the reviewer see the same target still at another ref in an unchanged workflow, with BASE and HEAD provenance and explicit limits? A raw changed-line parser, Dependabot update schedule and a blanket pin check cannot answer that question together on arbitrary reviewed repositories.

- Trial only direct `.github/workflows/*.yml` and `*.yaml` changes. Use existing bounded immutable reads and compare other admitted workflows only for relevant targets. Keep unrelated changes free of new facts and bootstrap growth. Include external step actions with subpaths and job-level reusable workflows as distinct kinds. Recognize local `./`, `$/`, Docker and unsupported forms separately without remote resolution.
- Use structural YAML events with bounded bytes, documents, depth, events, scalars and occurrences before construction. Reject ambiguous mappings, duplicate keys, aliases, merges, unsupported tags and malformed inputs conservatively. PyYAML is present in the development lock and absent from direct production requirements. If used, declare and qualify it explicitly, including runtime wheels and lock. No regex-only fallback or implicit development dependency.
- Preserve source, role, job, target and occurrence multiplicity. Keep ref values outside semantic identity. Distinguish full SHA syntax from other refs without promising existence, safety or tag vs branch resolution. Handle repeated uses, moved steps and different subpaths without spurious changes. Do not collect secrets, environment, commands, inputs, comments or raw parser errors.
- Route typed facts through collectors, coverage, [deltas](../../../../src/ocr_toolkit/evidence/collectors/projections.py), store and existing MCP reads. Preserve image and other facts on the same path. Missing sources or admission loss must prevent false removal, uniqueness or consistency claims. A mixed ref is context for review, never a defect by itself. Keep existing execution and approval policy independent.
- Ship only with V5 evidence. If safe parsing, resource bounds, packaging, added value or reuse isolation fails, retain BL-010 as conditional and report the decision. No unrelated integration or framework expansion.

#### D. Self-review corrections

| Plausible but misleading result | Correction and proof required |
| --- | --- |
| Preview appears cheaper because the preview flag or temporary Rules path changed the reuse key. | Remove the mode before native argument binding. Keep the production logical identity for staged Rules and bootstrap while reading verified bytes from the isolated copy. Verify a warm history with explicit BASE Rules, unchanged fixed inputs and a fresh scratch directory twice. Mutate the Rules as the negative control. |
| A successful preview gets treated as permission to spend or a frozen estimate. | Repeat selection on real execution. Change checkout, history and options between calls. Print the actual decision every time. Never use a preview as a ticket. Document that a subsequent run can still expand. |
| Zero files is reported as successful reuse even when the initial selection was empty. | Exercise `reuse_empty` separately from verified all-retained selection. Count only candidates before admission. A resume staging failure must replace the proposed partition with the real fallback or an explicit unknown. |
| A high retained percentage hides missing findings or appears to quantify savings. | Show fresh assignment share plus separate carry, skip, resume and unfinished counts. Use the original selected denominator. Test compact fallback all the way to native-only and report-only output, including missing metadata. Omit comparisons when prior evidence is insufficient. |
| A workflow parser turns strings inside scripts into dependencies or drops image coverage. | Feed decoys, real image keys and repeated uses into the same file. Compare the full set of prior records. Keep per-source multiplicity as a bounded multiset of refs so reordering alone has no effect. Count affected and peer sources, including omissions. |
| Adding a parser to a development environment silently changes the installed package or its cost. | Measure the control, new and unrelated cases. Use the existing per-kind and total limits in [evidence budgets](../../../../src/ocr_toolkit/evidence/budgets.py), stop before displacing required evidence, and test the packaged runtime without developer dependencies. Defer the pack if it cannot meet the contract. |

#### E. Implementation and review order

Queue IDs are stable references. Execute WQ-03 → WQ-11 → WQ-12 → WQ-13 → WQ-14 → WQ-15 → WQ-16 → WQ-04 → WQ-05 → WQ-06 → WQ-07 → WQ-08 → WQ-09 → WQ-10. Run the cheap Actions feasibility trial after intake and defer integration until the end. Separate the two tag decisions. Pending OCR approval need not delay independent work on the published baseline. Repeat affected checks against the final qualified selection. Review each logical diff with tests and docs before any permitted commit, then review the entire range after fixes.

#### F. Adjacent OCR decisions (#462, #463)

The issues report successful Linux machine checks, with automatic-safe for 1.14.17 and human review for 1.15.0. Preserve run evidence and inspect each full adjacent diff, wrappers, tests, release notes, artifact digests and qualification results before promotion. Recover missing evidence through the documented qualification path. Record conclusions outside replaceable bot text.

- 1.14.16 → 1.14.17. The native review command now clears PlanTask by default and adds a boolean `--plan`. Treat this as a behavioral change despite the automatic label. Add a classification regression for opt-in planning. Keep native default planning off and refuse raw forwarding. Toolkit `--analysis --plan FILE` stays an API-only Analysis relay. Verify GitLab label selection, local, workspace and advice paths. Check the session-list summary cache against disposable homes, preview and checkpoint restoration. Compare documented exclusions with actual selection.
- 1.14.17 → 1.15.0. The loop appends a checkpoint once after three eligible code-search rounds in a regular review. Exercise multiple results in one round, unavailable results, early completion, further rounds, other tools, full scan and Analysis. Confirm evidence, request budgets, tool counts, final output and usage. Check CI examples and background-file path handling against our own wrappers. Do not promise token savings.
- [Promotion](../../../../scripts/ocr_qualification/promotion.py) derives exact support from the recommended line. Owner explicitly chose 1.15.0 as local binary, minimum and recommendation. Reject all 1.14.x binaries, retain historical evidence and explain upgrade order. Advance manifest, runtime constants, evidence and qualified handoffs together only for accepted versions. Leave published example pins until release preparation.

**Planning value trial.** [Upstream #2379](https://github.com/alibaba/open-code-review/pull/2379) reports lower latency and output usage without planning but lower strict F1 under imperfectly matched conditions. Characterize in 1.14.17 and repeat on any proposed recommendation. Compare default and native boolean opt-in directly on the same small control and multi-module change with known cross-file defects, fixed model, Rules, inputs, effort, budgets and cold history. Observe actual plan requests and guidance entering primary review, group membership, retries, completion, latency and input, output and cache usage. Record skipped planning separately even when requested. A stub proves wiring only. For separately authorized model evaluation, repeat matched pairs, adjudicate true, missed and false findings against the reference set, report strict precision, recall and F1, and isolate changed grouping. Recommend a distinct Toolkit control only if a repeatable gain justifies added time and measured cost. Otherwise keep the native default and document the limitation. No new switch or paid run in this trial without further agreement.

#### G. Correct usage and spend (#464)

1. Trace raw OCR JSON through reduced and filtered results, local output, [metadata](../../../../src/ocr_toolkit/reporting/metadata.py), GitLab technical details, both telemetry summary paths, offline reload and all cost consumers. Accept `cache_read_tokens` as cached and preserve `cache_write_tokens` separately. Reject conflicts, booleans, negatives, overflow and impossible partitions. Count aliases once. Distinguish omitted from explicit zero. Keep the legacy token line intact and emit a separate bounded versioned numeric write line in the same trusted section. Duplicate, malformed or orphan extensions cannot authorize a price. Check size truncation never silently loses a known charge.
2. Verify final OCR summary semantics with controlled OpenAI and Anthropic responses. The upstream resolver handles inclusive and separately reported cache tokens differently. Apply `(input - read - write) × prompt + read × input_cache_read + write × input_cache_write + output × completion` only with proven inclusive input. Normalize disjoint counters once only when proven. Preserve independently valid usage and withhold ambiguous estimates. Missing counters receive no inferred discount or write surcharge. Positive counts without corresponding rates remain unpriced. Keep Decimal per-token rates through aggregation. Carry the optional write rate through catalog ingestion, storage, assumptions, per-model, technical and executive totals.
3. Use a single cohort of eligible published Review results. Show priced/eligible, unpriced by reason, how many priced without read data at full input rate and write uncertainty. Never backfill legacy history, bill Analysis twice or label estimates as invoices. Show budget stops and incomplete results across the entire cohort, including unpriced ones. Count only eligible missing-model results with complete usage for the `--assume-model` hint, subject to valid rates. Preserve explicit and rejected model precedence.
4. Show mean, median, interpolated 90th percentile in plain language, top ten with deterministic ties and verified MR links, and UTC spend by publication creation day. Keep undated observations separate and reconcile totals before rounding. Keep dates distinct from collection time or the provider's billing day. Preserve costs-off behavior, offline operation and old snapshots.

#### H. Telemetry interpretation (#465 parts 1–2)

- Share one keyed palette across lines, matrix, badges and cards. Critical #b42336, high #d9730d, medium #2256b8, low #7a8797, unknown outlined and dashed. Use dark labels with markers, text counts and distinct line patterns. Use bounded square-root intensity relative to the global peak with an unfilled zero, readable numbers and existing drill-down links. Keep operational status colors independent.
- In [delivery](../../../../src/ocr_toolkit/telemetry/metrics/delivery.py) separate failed without reason, canceled before start, canceled after start and indeterminate start. Preserve existing job denominators and avoid double counting. In [finding observations](../../../../src/ocr_toolkit/telemetry/collection/observations.py) prefer structured suggestions, including an explicit empty list. When absent, count only complete supported suggestion fences in bounded verified bot findings. Never store text. Preserve unknown application with zero known proposals and null applied count. Distinguish absent outcomes in observed GitLab responses from partial collection. Avoid blanket refresh advice.
- Add independent size labels for 0–100, 101–500, 501+ lines and 0–3, 4–10, 11+ files. Order ascending with unknown last. Flatten a single disclosure child and order assigned participation as none, one, multiple with MR units. Format displayed durations via elapsed, money with two decimals, timestamps to UTC minutes, consistent locale grouping and decimal separators in tables, charts, cards, tooltips and accessible text. Preserve exact machine values and sort keys.
- Align dates to actual axis endpoints and zero to the vertical axis. Mark clipped last weeks and immature 14-day cohorts using the observation cutoff, preserving known early outcomes. Keep overall timing coverage and a second denominator of started jobs from the first observed timing sample with date. Avoid inferring deployment dates. Collapse genuinely empty reaction sections to one line, omit empty card fields and distinguish complete zero, unavailable and partial observations.

#### I. Faster collection (#465 part 3)

1. Keep process GraphQL independent. Add a fixed paginated notes query via [transport](../../../../src/ocr_toolkit/telemetry/collection/transport.py) on the bound host and project/MR. Request only note IDs, pagination and first award presence. Only a proven empty list for a unique validated note ID can replace REST with an empty awards list in the existing reducer. Read present, missing or ambiguous notes via REST. Discard invalid pages on errors, unsupported schema, duplicate identities or cursor loops and use REST within existing transport bounds. Respect access loss and hard resource limits. Do not persist IDs beyond existing note identity, names or response bodies. Count the same first 600 eligible notes even when no REST calls are needed. Skip lookup for zero candidates and cap pagination so sparse cases can fall back cheaply.
2. Add only `telemetry collect --update --quiet-after DAYS`, a positive whole number bounded by the supported observation span. Reject invalid or non-update use before network access. Default selection remains unchanged. Keep project discovery, extended periods, updated lists, one-minute overlap and pipeline checks. Use the previous saved UTC observation time for strict age comparison. Only suppress otherwise scheduled discretionary refresh of a merged/closed MR older than the threshold with complete access, no changes, complete sources, participant data, resolved ancestry, terminal runs and no required trace backfill. Missing metadata, retries, uncertain pipeline attribution or incomplete data force normal reads.
3. Keep the original record and its observation timestamps. Count only actual avoided refreshes. Include the option in checkpoint compatibility, recompute on resume and validate optional snapshot metadata for days and count. Show these on stderr and offline with a warning that late replies and reactions may be stale. Clear stale counts on normal update. Verify an ordinary refresh catches late events, including records that would otherwise leave the refresh set. Preserve atomic recovery, scope checks and timing consent. Document a full recollection for any remaining gaps.

### Verification

| ID | Boundary and positive witness | Counterexample and failure requirement |
| --- | --- | --- |
| V1 | Extend local CLI, review limits, workspace, Analysis and installed suites. Compare fixed BASE/HEAD, Rules and settings in preview and actual dispatch through both local review entry points. Inspect selected identities in private fixtures, not just totals. | Swap equal-sized selections, change Rules or move HEAD, use external Rules, linked checkout, submodule, federation, dirty state, unknown native options, 511/512/513 rows including exclusions and byte boundaries. Reject or replan truthfully. |
| V2 | Exercise local reuse, continuation and incremental tests with the qualified binary and a controlled HTTP peer. Compare exact requested files on cold, unchanged, edited, filtered and interrupted rounds. Include 17 files with 15 retained and 2 fresh, plus 3 resumed and 14 fresh. | Changed counts, mismatched second preview, commas, case collisions, overlong exclusions, stale or damaged checkpoint, lost key, changed model and changed policy. No partial proof may silently exclude work. |
| V3 | Installed CLI with isolated home, actual preview subprocess, process and transport observation, pre-existing sentinel files and private state comparisons. Confirm zero inference, auth refresh, metadata or forge traffic. Repeat on empty and populated state. | Exercise signal, timeout, busy run, cleanup failure, untrusted output option, Analysis on/off/auto/advice, plan with API vs ChatGPT, diagram, cold start and disabled DLP. No report, cache, key, checkpoint or auth change. An attempted forbidden operation fails the test even if it would have errored. |
| V4 | Extend result, local artifact, incremental, catalog and installed filtered-history tests. Compare terminal, both language catalogs, Markdown, full and compact JSON, storage confirmation and next run. Observe actual usage and file partitions. | Test unknown vs zero usage, contradictory totals, no fresh files, partial native delivery, hidden findings, failed write and retry. Compare same-scope full vs reuse runs for completion, missed and false findings, retries and observed usage. Controlled peers prove behavior only. |
| V5 | Reproduce repeated action updates with safe fixtures and one deliberately missed update outside the diff. Verify action vs reusable workflow, ref changes, multiplicity, BASE/HEAD and immutable source via store reload and real MCP. Compare existing facts, record/byte counts and reuse for unaffected inputs. | Try quoted and flow syntax, comment or script decoys, anchors, duplicates, local references, truncated or withheld sources, private values and oversized documents. No invented change, disclosed secret, lost existing fact, false complete coverage or network request. Recheck dependency and installed distributions. |
| V6 | Verify CLI help, root README, local guide, limits, context, decision flow, signal map, security, agent routes and Towncrier fragments against delivered behavior. Use focused tests, existing quality and secret gates, applicable native and installed tests and aggregate review. | Report coverage by affected module and branch, native skips separately and outstanding risks. Keep inputs stable through the final coverage report. Test changed claims with counterexamples. Review dependency and Action updates separately. Qualify new OCR per policy, including reuse and Analysis with plan, before any recommendation change. |
| V7 | Compare actual full vs reused CI steps by OS and Python, runner minutes and wall time, on feature, promotion and release PRs. Verify every required guard and the development install. | Changed inputs or absent evidence must trigger the appropriate full tests. Separate CI savings from OCR reuse. Do not infer publication from a green build. |
| V8 | Reconcile both adjacent tags with frozen evidence and controlled native qualification on Linux and Darwin where supported. Verify exact accepted and rejected binaries, default vs opt-in planning, session reuse, preview, three Analysis plan protocols and eligible checkpoint rounds. | Check missing artifacts, raw flag collision, no-plan control, ChatGPT refusal for file input, absent plan bytes in primary prompts, mismatched scopes and unexpected extra requests. Record skips and separate machine compatibility from promotion. |
| V9 | Round-trip #464 through local, GitLab draft and published summaries, frozen 0.18.4 reader, new reader, saved snapshot and report. Expect cached 905630 and USD 1.062041 vs 2.782738 without the counter. Verify positive writes, free rates and disjoint provider controls. | Try missing vs zero, conflicting nested aliases, cache sum over input, unknown residuals, missing rates, duplicate extension, truncation and filtered output. Preserve legacy counters. No unjustified price or reconstructed history. |
| V10 | For USD 1, 2 and 9 across two UTC days require mean 4, median 2, interpolated p90 7.60, 9 first, daily sums matching 12. Verify priced, cache-unknown, unpriced, one budget stop and one incomplete result. Three missing models with two eligible rows yield hint count two. | Test no costs, mixed sources, rejected model, missing dates, duplicate notes, ties and unsafe links. Compare old/new snapshots, technical and executive totals, both catalogs and offline demo. |
| V11 | Run collection, observation, quality, insights, results, metrics, dashboard and installed demo tests. Inspect both locales in browser at narrow and desktop widths and grayscale print. Verify 0/1/27/204 shades, labels, links, one-click disclosure, size boundaries, aligned dates, clipped weeks, 13/14/15-day maturity and first timing sample. | One unknown failure and two distinct cancellations, ambiguous start, missing suggestions with one real fence, quoted decoy, partial outcomes, missing vs empty reactions and positive feedback. Check durations above 60 s, money, dates, tooltip text, contrast, keyboard access and no raw note retention. |
| V12 | Through the installed collector and a recorded synthetic GitLab peer compare REST-only and optimized records, polarity, completeness and request counts. Thirty empty notes require zero award REST reads. Over 100 notes across pages include human positive and bot negative. Test 599/600/601 notes. | Omit a reacted note, deny the field, inject nulls, invalid IDs, repeated cursors, page errors and REST denial. No lost interactions or widened scope. Preserve partial beyond 600. Measure calls and elapsed time separately for sparse and dense cases. |
| V13 | Collect, update with 14 days, interrupt, resume, render offline and refresh normally. An unchanged complete 30-day merged MR incurs zero per-MR calls, retains findings and shows one kept at 14 days. Confirm late feedback on refresh. | Test threshold equality, open/reopened MR, updated or unbound pipeline, incomplete source, lost access, pending job, missing participant data, ancestry gap, unsampled timing, option change, old snapshot and default mode. No stale checkpoint reuse or silent data loss. |

### Latest Validation Results

- The development workflow [51277028913](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/51277028913) verified TestPyPI provenance and installation for 0.19.0.dev181. Both distribution filenames were independently read back. The normal selector passed Linux and macOS cases against the promoted base and rejected a missing base with a valid candidate. GitLab now pins the qualified Linux asset and Toolkit 0.19.0. Stable delivery is pending.

- The owner authorized full delivery on 2026-12-23. OCR 1.15.0 remained current. #467 at ae2ef1f passed all twelve mandatory checks and local validation (8,840 passed, 181 skipped, 366 subtests, 90.98% coverage). Code review had no open findings. The two advisory macOS jobs never received runners. Linux 3.12 through 3.15 ran full suites in 17m53s, 8m13s, 22m05s and 9m17s (57m28s total, 22m06s elapsed).
- Promotion #468 at a1c8011 passed all twelve checks. The workflow change required full Linux suites (17m09s, 6m16s, 15m46s and 7m01s, 46m12s total, 17m10s elapsed). Promotion omitted advisory macOS by policy. The main squash 9e99772 has the reviewed tree and sole parent b2beda8.

- WQ-09. On 3cb0133 the last required check finished at 23:33:07 UTC on December 22. The advisory macOS 3.12 job finished at 00:13:45 UTC after two attempts without a runner. Waiting for it added 40 min 38 s after required success. The final local gate took about 19 minutes of pytest time and overlapped hosted checks. Do not add these durations together.

- WQ-09. PR #466 CI first selected the old target-base OCR below the new minimum. The reviewed transition passed 204 focused workflow tests. Review also exposed English grouped counts sorting as text. Chrome reproduced 1,000 before 2 and 999. Raw numeric keys restored both locale orders and distinguished sub-cent amounts. All 480 telemetry and catalog tests and 15 offline browser combinations passed.

- WQ-11. In disposable homes on Darwin, two code searches per round triggered a single checkpoint after the third round, still present once at the fourth. The same eight calls in a full-file scan of the synthetic fixture produced no checkpoint. Both reported 100 synthetic tokens. Session listings remained stable across repeated reads and previews before and after the run. No model quality or spend estimate follows from these controls.
- WQ-08. Linux amd64 under local emulation with Python 3.14 and the qualified OCR binary passed 30 wire and read-miss cases. The first package setup lacked Git metadata. Supplying the existing baseline commit and tree fixed the setup. All 14 installed cases then passed, including explicit and automatic Analysis, filtered history and GitLab posting. After the reaction fix, 22 telemetry cases and a clean distribution rerun of telemetry and reuse capacity passed. Both wheel paths declared PyYAML. These are local results, not hosted CI.
- WQ-05 and WQ-07. Native preview with both explicit rule syntaxes agreed with dispatch on two changed files including a workflow. Two estimates per run preserved private state. Unchanged Rules needed zero fresh files. Switching Rules restored both. Against 0.18.4, two controls had identical record identities, byte counts and bootstrap text. The workflow update retained all 510 earlier records and increased serialized evidence from 310,847 to 377,322 bytes.
- WQ-14 and WQ-15. Chrome screen and print styles matched across line, key, matrix, badge and card in both languages. Counts 1, 27 and 204 had distinct fills and zero was transparent. Public GitLab GraphQL pages exposed DiscussionNote and DiffNote global IDs that previously forced full REST fallback. Their numeric IDs matched note links. The corrected lookup recognized all 151 and 35 empty connections on two public examples. Anonymous REST returned 401, so REST equivalence was checked with controlled fixtures. Unknown types and conflicting numbers still require individual reads. No private collection time was measured.
- At local handoff the latest upstream release was v1.15.0. Open items remained #462 through #465 and both protected tips matched b2beda8. No commits, pushes or hosted changes.

- WQ-08. Final local quality gate passed on stable inputs. 8,819 passed, 181 skipped, 366 subtests passed. Branch-aware project coverage 91%, posting 89%, runner and context group 85.73% against 85%. Preview, reuse decisions, award lookup and assessment Python modules reached 100%, workflow collector 92.21%, runner alone 82.71%. No thresholds were changed. The 181 skips are not passes. Native targeted runs above or below are separate evidence.
- A stale refusal test used a translated string after dispatch moved to a reason code. Corrected the peer and verified both locales. A previous 84.47% boundary result led to tests for preserved private artifacts across four Analysis modes, rejected controls, staged rules and provider restoration after interruption. All 32 runtime boundary cases passed. Dependency audit passed for published dependencies, excluding the unpublished checkout. The secret gate passed.
- WQ-12. The frozen v0.18.4 reader retained total, input, output and cached counts from a synthetic new marked note, ignoring the separate cache-write field. The current reader also preserved the write count. The local HTTP peer received identical marked summary text through draft and published GitLab routes, byte-for-byte equal to the frozen reader fixture. No production report or project data were used.

- WQ-07. The historical workflow update at b35a482 yielded 94 BASE and HEAD facts and 18 changes. The setup-uv update covered nine jobs across six files. A synthetic missed update preserved both refs. Real stdio MCP readback, unavailable peer, omitted fact, duplicate key, reorder and unrelated change fixtures passed. The combined CLI, workflow, limits and docs rerun passed 172 cases.

- WQ-04. The assignment now verifies the file partition before invalidation. The native reuse, continuation, limits, catalog and installed capacity run passed 269 tests on OCR 1.15.0 before CLI integration.
- WQ-05. A separate CLI trial matched fresh counts for cold, warm, changed, renamed and changed-base cases with zero preview requests to the synthetic provider and stable private history. The final integrated CLI, reuse and installed capacity run passed 269 cases on OCR 1.15.0, including the 512 and 513 row boundaries.
- WQ-12–16. Telemetry and usage tests including installed CLI passed 414 cases. Installed reports passed 12 offline language, width and anonymization combinations.

- Installed and verified the qualified Darwin arm64 OCR 1.15.0. Active runtime support begins at 1.15.0. Keep adjacent 1.14.17 and older receipts for offline qualification provenance only. Native handoff and read-miss probes passed. On both versions a small patch skipped native planning even with the flag. On a two-module change with 600 added declarations, opt-in made one plan request for the larger group and inserted its response only into that group. Default made none. OCR 1.15.0 inserted one checkpoint per regular group after three searches, including empty results. Early completion, ordinary file reads and Analysis did not trigger it. Controlled peers establish wiring only.
- Synthetic update with 30 empty notes used one grouped lookup and zero individual award reads. An ordinary update recovered a late reaction after the optional quiet update.
- Offline Chrome passed 15 demo combinations including Russian, English, anonymous output and five widths. Manual assessment now groups by project ID and MR number, excludes unknowns from the denominator and recomputes after import. A human classification describes only the sampled comments.

- On the 0.18.4 product baseline with OCR 1.14.16 on Darwin arm64, 104 focused cases passed with no skips. This included [native continuation](../../../../tests/test_local_continuation.py), the native two-fresh-files case, exact narrowing and before/after delivery checks in [incremental tests](../../../../tests/test_local_reuse_session.py), [local reuse](../../../../tests/test_local_reuse_files.py), operations docs, integration contracts and instruction routes. Real OCR used controlled local provider responses. These tests establish the baseline only.
- December 22 issue review. 364 existing telemetry tests passed without skips across eleven suites. The current formatter dropped the reported read counter. Feeding the legacy reader a valid cached field changed the estimate from 2.782738 to 1.062041 USD. Adding an unknown write field inline erased all parsed usage. The proposed four solid markers have calculated contrast from 3.27 to 6.79 against white. These checks do not qualify new binaries, prove collection speedups or replace browser acceptance.
- An in-memory comparison of two synthetic workflow files showed one distinct ref before updating, two after changing only one file and one after both changed. A script containing a decoy use did not affect the structural inventory. The current collector predicates returned no matching manifest, infrastructure or image facts. This establishes a missing structured signal, without claiming improved model quality.
- The baseline CLI help and parser confirmed the gap between native preview and Toolkit selection. The plan was checked against the current workflow contract. No paid model evaluation was performed.
- Plan lifecycle, instruction contract and whitespace checks passed. After revising the proposed schema name, the workflow privacy scan reported zero matches across the five modified files. The full public-tree check still exits 1 with 884 matches confined to unchanged files. Before publication reconcile these with prior reviewed evidence under the applicable privacy rules. This plan does not classify the matches as leaks or approve them.

### Risks And Recovery

- Self-review of #462–#465 identified three release traps. A green native probe can still change review defaults or drop an entire supported line. An apparently valid cache discount can double-subtract separately reported tokens. A quiet update can silently freeze feedback. Gate these independently on V8, V9 and V12–V13. On failure retain the qualified baseline, withhold ambiguous prices or restore full REST and normal refresh respectively. Never require deletion of a saved snapshot to recover.

- If preview needs an unverified external operation, stop with an actionable limitation. Never fall through to execution. On mismatch, preserve prior state and fall back to the documented separate checks pending repair.
- If a counter cannot be reconciled, withhold the derived ratio and retain native evidence. On storage failure preserve delivered reports, distinguish failure from eligibility and verify recovery on a subsequent invocation.
- If Actions evidence expands unrelated work or causes ambiguous deltas, isolate or defer that slice and recheck other evidence. Keep old history readable under current validation without weakening invalidation.
- Reconcile new issues or upstream releases before changing scope. Stop on competing work, partial publication or moved protected refs. Resume at the last verified boundary under the release guide.

### Resume Point

No in-scope work remains. See Post-Close Delivery for external verification.

### Plan Fidelity Check

- [x] Each direction has current evidence, a proposed outcome, owner boundaries, alternatives and a decision condition.
- [x] The queue maps user scope to acceptance checks, independent dependencies, risks, recovery and release boundaries.
- [x] Preserve existing work. The owner authorized feature PR delivery after local validation.

### Reconciliation Check

- [x] The minor release follows 0.18.4. The active plan and workflow pointer belong together. Research alone leaves backlog and roadmap status unchanged.
- [x] Reconciled all four tracked issues with the open milestone and the reviewed promotion. External evidence remains pending.

### Closure Gate

- [x] Repository work and aggregate review are complete. This archive records the prepublication handoff for 0.19.0.

### Post-Close Delivery

Required outside the closed repository plan: verify final focused checks, release PR identity, required checks and actual matrix timings before merge. Then follow the protected release procedure. Verify stable distributions, independent installations, provenance, annotated tag, GitHub Release, immutable receipt, tracked issues and milestone. Apply exact dev alignment only after verification, under the existing lease and protection rules. External delivery is outside the closed repository plan.

### Handoff Notes

The owner authorized full delivery. The archive is a prepublication snapshot. No in-scope repository work remains.

## Recently Completed

- [x] 2026-12-20: Completed Align dev after owner-requested maintenance.
- [x] 2026-12-20: Completed Verified CI reuse across protected PRs.
- [x] 2026-12-20: Completed Toolkit 0.18.4 — Review limits, cost warnings and reliable local history; [full archived plan](2026-12-20-toolkit-0-18-4-review-limits-cost-warnings-and-reliable-local-history.md).
- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
- [x] 2026-12-16: Completed Toolkit 0.18.1 — evidence startup and OCR 1.14.14; [full archived plan](2026-12-16-toolkit-0-18-1-evidence-startup-and-ocr-1-14-14.md).
- [x] 2026-12-14: Completed Toolkit 0.18.0 — local review and impact analysis; [full archived plan](2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md).
- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
