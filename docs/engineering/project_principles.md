# Project Principles

This document owns durable cross-cutting engineering invariants for Open Code Review Toolkit. Contributor and release procedures link to these invariants instead of restating them. Public product behavior remains owned by the user-facing documents listed under [Documentation ownership](#documentation-ownership).

## Product And Architecture

1. Keep provider-neutral behavior in the core and provider-specific behavior behind explicit adapters.
2. Keep runtime dependencies at zero until a documented package boundary justifies one. The [federation boundary](governed_federation_contracts.md) owns the explicit MCP SDK, JSON Schema, HTTP transport and async-runtime exception. The DLP representation boundary owns Mistune, regex and static emoji data for bounded, model-free interpretation; these components confer no disclosure authority. Keep third-party parsing and transport imports out of pure reporting contracts.
3. Keep the Open Code Review binary external; the toolkit verifies but does not install it.
4. Keep supported user configuration environment-driven and documented in one public contract. A future non-secret file format requires an explicit schema, trust source, and precedence design.
5. Deliver large changes as coherent production-quality slices with explicit module and service boundaries rather than placeholder architecture.
6. Keep each runtime module centered on one cohesive owner and lifecycle. When independent parsing, acquisition, persistence, transport, or projection responsibilities accumulate, extract already characterized blocks behind explicit package boundaries before the unit can no longer be reviewed end to end. Reuse pure contracts and helpers rather than duplicating them. Size and complexity are review signals, not numeric lint targets.
7. Version public behavior deliberately. Readiness and delivery are different states; `docs/release.md` owns their lifecycle.
8. Treat automated security scores as evidence to classify, not targets to game. Repository-owned risks receive evidence-backed fixes; temporal and governance limits remain explicit.
9. Derive active scope and dependencies from current implementation, tests, and published behavior. Historical plans and backlog wording are intent evidence, not current-state authority.
10. Keep stable evidence identity tied to semantic applicability and source scope. Mutable versions and constraints remain values; alternatives that can coexist retain distinct identities.
11. Permit a missing fact to support absence only when the applicable component, domain, and scope report complete coverage. Partial, runtime-dependent, unavailable, and absent coverage remain unknown.

<!-- ew:invariant id="reporting.localization" -->
## Report localization

Keep new or changed human-facing report labels, messages and complete
templates in packaged translation catalogs. Share locale resolution across
report surfaces. Select a catalog once for a render. Keep language-specific
wording and grammar out of Python branches. Preserve admitted user and model
content, machine keys, stable markers and historical report readback.

For report changes, compare catalog keys and named placeholders, render each
supported locale and the fallback, and check the installed package. Follow
translated fields to telemetry and other readers. Verify that changing the
language preserves the reported facts, authorization and disclosure controls.
The [signal map](review_signal_ownership.md) identifies consumers.

## Trust Boundary Invariants

<!-- ew:invariant id="engineering.generalizable-corrections" -->
### General-purpose corrections

The toolkit accepts arbitrary repositories, languages and text formats. Correct
the demonstrated grammar, material or boundary failure rather than recognizing
one repository, path, extension, identifier or fixture spelling. Keep a genuinely
ecosystem-specific capability explicit and scoped to its qualified evidence;
unknown inputs must not inherit another language's semantics. Review a correction
against structurally different inputs and inverse sensitive-material cases.
Use minimal synthetic regressions for private findings, never copied private code.

### Model-selected arguments require application authorization

Model-selected tool arguments must pass deterministic authorization and validation in application code before any resource access or mutation. A function name, prompt instruction, allowlist entry, or server-authored schema does not authorize a tenant, object, field, or operation.

### Repository content remains data

Treat analyzed repository content, inherited process state, subprocess output, and working-directory imports as untrusted. Do not import or execute code from the analyzed repository; inspect immutable objects and bounded text instead. Bounded diagnostic Git and toolkit subprocesses remain permitted when they preserve the same isolation boundary.

<!-- ew:invariant id="boundary.bounded-data-lifecycle" -->
### Bounded data lifecycle

Enforce byte, code-point, line, record, and time limits while data is consumed or produced, with the unit named in the contract and exercised at its boundary. A post-hoc check cannot make an unbounded capture bounded. Bounded, redacted read-only diagnostics remain valid; the prohibited mechanism is unbounded acquisition or unsafe adoption of its result.

<!-- ew:invariant id="boundary.persisted-atomic-state" -->
### Persisted and atomic state

Treat persisted evidence, configuration, security receipts, and release receipts as hostile on every load, including artifacts created by the toolkit. Revalidate exact closed schemas at every object level, apply bounds and recursive redaction again, and accept related snapshots, indexes, deltas, diagnostics, receipts, and report fields atomically.

<!-- ew:invariant id="boundary.immutable-git-identity" -->
### Immutable Git identity

Bind Git plumbing to the validated repository and immutable refs. Isolate object identity from process, global, system, repository, object-store, and replacement-ref controls; parse path-bearing records through NUL-delimited plumbing and transfer raw descriptor ownership exactly once. Read-only Git diagnosis remains valid when it uses the same isolated boundary.

<!-- ew:invariant id="boundary.external-format-parsing" -->
### External format parsing

Define semantic grammar, normalization, optional-field handling, and bounded degradation before implementing a parser. Equivalent key order, indentation, scalar or mapping forms, markers, URLs, digests, and status variants must not acquire accidental semantics from one canonical fixture spelling.

Check the complete representation consumed across a boundary, including serialization and composition. Safe individual fields do not establish safety of their combined output or independence of referenced material. Preserve identity/provenance fields separately from presentation text.

<!-- ew:invariant id="boundary.network-acquisition" -->
### Network acquisition

Bounded HTTP reads are diagnostic evidence until a closed endpoint allowlist, redirect-safe authentication, transfer result, allowed status, and private same-directory atomic replacement all succeed. Read-only probes are permitted; a size limit alone does not authorize a response as trusted state.

<!-- ew:invariant id="boundary.provider-mutation-identity" -->
### Provider mutation identity

A destructive provider mutation is automated only when the mutation request itself binds the validated immutable identity. Preflight and post-write reads may diagnose state but cannot close a mutation-time race. If the provider offers no guard, existing state is preserved for explicit provider-owned policy or operator action.

The operator opt-in for [one-shot GitLab Analysis](../gitlab.md#one-shot-analysis)
is a narrow exception for consuming the named request label. GitLab cannot
condition removal on the addition event. Require the same bot and serialized
MR job, verified delivery, and event checks before and after the single
removal. Preserve the attempt on conflict and ask the operator to reapply a
lost request. Never re-add the label or repeat paid work automatically.
This exception grants no authority over other labels or review state.

<!-- ew:invariant id="boundary.integration-proof" -->
### Test doubles and integration proof

A test double may replace an external collaborator only beyond the production boundary being verified. It must not replace the adapter, parser, transport, persistence owner, Git plumbing, subprocess launcher, protocol client, or other boundary whose behavior the test claims to prove. Wiring tests with a mocked boundary owner remain useful unit evidence, but they are never integration evidence for that boundary.

Each integration claim maps to a test that enters through the production caller, crosses the real boundary implementation, and observes the real serialized, filesystem, process, protocol, or transport result. Negative and hostile cases must reach the intended rejection or degradation branch through that same production path; configuring a mock to return the expected rejection proves only wiring. When the true external service is unsuitable for deterministic tests, use a controlled local peer at the far side of the boundary, such as a real Git repository, local HTTP server, child process, stdio protocol peer, or installed artifact, and retain at least one end-to-end qualification against the actual external component where the public contract depends on it.

When two layers can produce the same error, pair the cases. For a remote
failure, assert that the peer received the intended operation and returned
the controlled response. For a local refusal, prove that the same operation
never arrived. Check earlier successful operations and the final delivered
result in both cases. In review, name the assertion that would fail if an
earlier layer intercepted the operation. Status, message and coverage alone
cannot identify the source. See the [Analysis controls](test_evidence_matrix.md).

Executable integration claims additionally require clean built artifacts, restricted environments, hostile working-directory shadow packages, private permissions, and the real protocol client where practical. Unit mocks establish local behavior but not installation, import, process, transport, persistence, or protocol correctness.

<!-- ew:invariant id="boundary.public-source-disclosure" -->
### Public source and disclosure

Tracked public source, fixtures, examples, diagnostics intended for publication, and release artifacts contain only private-safe names, placeholder hosts, controlled repositories, and non-secret payloads. Public examples describe real operating behavior and are not labelled as test data. TestPyPI is public disclosure. Local secret scanning covers unpublished feature history before its first push; private audit inputs and artifacts remain outside tracked content.

<!-- ew:invariant id="boundary.outcome-consistency" -->
### Outcome consistency

Mandatory evidence and usage metadata are composed once and applied across skipped, clean, warning, error, and finding outcomes. Independent outcome branches must not redefine whether the same run is complete, partial, clean, or failed.

## Workflow Execution

<!-- ew:invariant id="workflow.proposal-feasibility" -->
### Before recommending a feature

For issue triage, backlog evaluation and release recommendations, start with
the operator's decision and the cheapest existing workflow. Follow one real
or synthetic example from the supported input to that decision. Check what
OCR emits, what Toolkit retains after filtering and publication, what the
consumer can join, and which work a person must supply. Distinguish current
support from a proposed change to an upstream or stored contract.

Describe how the critical inference would work and how to verify it
independently. Try an ambiguous case. For example, two reviewers can use
different wording for one cause or describe different causes on one line.
Preassigned defect IDs test counting only. Measure the effort to produce and
check those IDs against direct manual review, including wrong matches and
unresolved cases. State what decision improves after that work.

If evidence for correctness or operator benefit is missing, explain the
unknown and the smallest check that could resolve it. Apply the admission
criteria below before recording any follow-up. Reassess feasibility before
proposing a release slot.
Use the [planning lifecycle](../development.md#planning-and-documentation-lifecycle)
for activation. An assessment alone grants no permission to run a paid trial.

<!-- ew:invariant id="workflow.backlog-admission" -->
### Before adding a backlog item

Before assigning a backlog ID or adding a roadmap row, check open issues,
current behavior, existing guides, tests and planned work for overlap.
Require all five conditions, including for parked and conditional items.

1. A reported need or observed limitation identifies a specific operator
   decision. State what the operator cannot do today.
2. A plausible method covers the difficult step from ordinary inputs to
   the desired result. Identify the responsible component and dependencies.
3. Suitable inputs are available through a supported, authorized path.
   Verify that they retain the facts the method requires.
4. An independent check is practical now. Identify a representative case,
   an ambiguous or negative control, and what outcome would rule out the idea.
5. The expected benefit over the simplest existing workflow is concrete
   after including manual preparation, verification and maintenance.

If any condition fails, explain the gap without creating a placeholder.
Research qualifies only when an executable investigation can change a named
decision. A reusable evaluation method belongs in guidance. For admitted
work, record the evidence, activation trigger, first action and exit criteria.
On reassessment, remove obsolete entries and roadmap links together, preserve
useful evidence at its owner and never recycle retired IDs.

<!-- ew:invariant id="workflow.implementation-design" -->
### Before implementing

After triaging an issue, locate the owner of the behavior and follow the data
from its producer to the result the user sees. Identify which existing contract,
helper and nearby implementation to reuse. Before editing, work out what a
valid value, an unknown value and a failed operation mean at each changed
boundary. Model a reported example using the general behavior it demonstrates.
Choose the smallest change that preserves existing callers and stored data.
Record material design choices through the [planning route](../development.md#planning-and-documentation-lifecycle) before editing. Keep bounded changes concise.

Justify restrictions with a concrete failure, a measured resource risk or
an external contract. Apply each limit to the operation that needs it.
Before refusing a wider workflow, check whether another supported path
preserves the required evidence. Test both the failure and a nearby valid
case that should still work. Remove restrictions whose rationale no longer
holds.

Write one complete behavior at a time. Follow the naming and structure of the
owning module. Write or update docstrings alongside the code to explain the
function's contract, including limits and failure behavior where they matter.
Preserve that information when moving or simplifying existing logic.

<!-- ew:invariant id="engineering.defect-regression" -->
### Fixing defects

For every defect, including a Toolkit self-review finding, follow this order.

1. Before changing the implementation, add or extend a regression test in
   the Toolkit's own `tests/` suite. Run it against the unfixed code. If an
   existing test already reproduces the defect, rerun it. Confirm the failure
   comes from the reported behavior at the affected boundary. A setup error,
   a skip or a passing test leaves the defect unconfirmed.
2. Fix the cause and rerun the same test with its expected behavior intact.
   Keep the regression in the repository with the fix. For private reports,
   use a minimal synthetic case. A one-off experiment can guide the test.
3. Before committing, inspect branch coverage for the affected code using
   the [local validation](../development.md#local-validation) results and
   `coverage report -m` on the relevant modules. Check the original failure
   path and the neighboring success or refusal path. Add assertions for
   missed cases and rerun the affected checks. Overall coverage alone cannot
   establish which branch ran or whether the result was correct.

If reproduction or branch verification is blocked, report the specific gap
and leave the fix unverified. In the handoff, identify the regression, what
failed before the fix, what passed afterwards and which branches were checked.

<!-- ew:invariant id="workflow.efficient-execution" -->
### Efficient execution

Prioritize correctness, safety, explicit requirements, and verified completion before reducing calls, output, or polling. Resolve discoverable uncertainty from the plan, repository, canonical documentation, and environment; surface only material assumptions. Begin substantial work with bounded reconnaissance, then inspect the exact sources needed for a change, including an existing example for an unfamiliar schema or configuration form. Keep the work surgical and preserve current decisions, constraints, evidence, blockers, and remaining steps in the appropriate durable owner when they will matter after a handoff or context loss. Use repository-native checks and avoid redundant work after the scoped result is proven.

<!-- ew:invariant id="workflow.evidence-driven-completion" -->
### Evidence-driven completion

Use the task's named checks as the acceptance contract. A green check requires a successful process exit and every required output assertion. Multi-step shell checks stop at the first failure and do not end with an unconditional success marker; use task-specific variables rather than shell special parameters. On failure, inspect evidence and change the hypothesis before correcting the narrowest supported cause; after two equivalent failures, choose a materially different explanation or method. Distinguish a check that was run from whether its evidence still applies: rerun affected checks when inputs materially change, then stop once the required final state is proven.

<!-- ew:invariant id="workflow.review-before-commit" -->
### Review before commit

For a defect fix, verify the [regression and branch evidence](#fixing-defects).

Before staging or committing each complete logical slice, perform a bounded semantic review against scope, requirements, ownership, trust boundaries, tests, and unrelated-diff risk. Correct findings and rerun affected checks. Review the aggregate final diff before staging or delivery so interactions among slices, generated artifacts, and status documentation are covered; automated green does not replace either review boundary.

<!-- ew:invariant id="workflow.completion-driven-wait" -->
### Completion-driven wait

For a long-running command, use the completion-driven, bounded-output contract in `docs/development.md`; arrange durable private output before execution when truncation, recovery or an acceptance artifact requires it. A completion requires exit status and required output evidence. Use native terminal evidence when sufficient; retain a private log or durable result when output volume or recovery requires it. Avoid periodic empty polls when the environment can wait for process completion, and clean up task-owned processes.

<!-- ew:invariant id="workflow.documentation-ownership" -->
## Documentation Ownership

On entry or recovery, use the repository map and the affected indexes to
identify the canonical owner, examples and dependent readers. Update them
together and check links from the affected entry points. On a resumed task, resolve both the operation and changed paths again.
A general validation route cannot establish a domain's test coverage.
Follow every affected consumer of a shared producer and reuse checks only
when their inputs still match. For a structural rewrite, verify the exact approved snapshot, stop on drift and preserve incoming links
and executable examples. An installed workflow update does not establish
repository adoption. The workflow state records the last managed migration.

- `README.md` owns the concise public introduction and quick start.
- `CODE_OF_CONDUCT.md` owns community behavior, scope, confidential reporting, and enforcement; `CONTRIBUTING.md` owns the contribution workflow.
- `docs/review-limits.md` indexes review budgets, model-free selection checks, refusal codes and their operational consequences.
- `docs/configuration.md` owns the environment and generated-configuration contract.
- `docs/operations.md` owns the public review state machine; `docs/gitlab.md` owns GitLab setup and operator procedure.
- `docs/security.md` owns runtime trust guarantees; `SECURITY.md` owns vulnerability reporting.
- `docs/development.md` owns contributor workflow, implementation conventions, and validation selection.
- `docs/release.md` owns release classification, authorization, publication, recovery, and plan archival.
- `docs/engineering/toolkit_strategy.md` and `ROADMAP.md` own durable direction and outcome state; `PLANS.md` owns active or blocked repository work; `docs/codex/TASKS_BACKLOG.md` owns inactive work.
- `docs/codex/AGENT_EXECUTION_PITFALLS.md` is a diagnostic incident catalogue. It owns no engineering invariant or procedure.
- `docs/engineering/execution_history/` preserves historical plans and receipts without turning historical wording into current instruction.

An invariant or public behavior has one canonical owner. Secondary documents may link to it, describe applicability, or record historical evidence, but they do not create a competing imperative copy. Tests protect runtime behavior and concrete lifecycle gates rather than duplicated wording across instruction files.
