# Agent Execution Pitfalls

incident_schema_version: 1

This is a diagnostic catalogue of recurring incident classes. Current requirements live with each linked canonical owner; routes make them reachable and guards identify the control. Entry fields and lifecycle follow the installed `engineering-workflow` instruction lifecycle.

### INC-016 Broad acceptance preceded stable contract qualification

- Symptom: Shared semantics changed repeatedly between full corpus/model runs; old consumers and documentation contracts failed late despite green focused producer tests.
- Cause: unguarded_rule
- Invariant: development.boundary-validation
- Owner: docs/development.md#local-validation
- Route: development-validation
- Guard: manual_review:map changed producer-consumer handoffs and failure cleanup
- Evidence: [0.14.6 implementation](../engineering/execution_history/plans/2026-11-06-toolkit-0-14-6-ocr-1-13-6-dlp-precision-and-efficient-delivery.md); `tests/test_quality_script.py` now observes executed local/CI coverage and fail-stop behavior, while `tests/test_operations_docs.py` validates archive identity independently of index wording. Existing general efficiency guidance was available; the missing control was a concrete stage transition, not another copy of that guidance.
- Status: guarded
- Retirement: Retire when the stage transition and behavioral guards remain established and this historical class no longer improves diagnosis.

### INC-001 Delivery closed at readiness

- Symptom: A feature merge or development package was treated as delivery while stable users still received the old contract.
- Cause: missing_rule
- Invariant: release.delivery-lifecycle
- Owner: docs/release.md#release-required-changes
- Route: release-lifecycle
- Guard: release_gate:.github/workflows/release.yml
- Evidence: [0.2.0 process correction](../engineering/execution_history/releases.md#plan-toolkit-0-2-0). Prior control: release authorization, receipt, immutable-release, registry, provenance, install, and issue-closure checks in `.github/workflows/release.yml` and their release test suites. Historical cause: implementation and stable delivery were modelled as separate objectives.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-002 Candidate supplied its own release authorizer

- Symptom: Candidate code could decide whether its own tree, metadata, and checks authorized publication.
- Cause: unguarded_rule
- Invariant: release.protected-authorization
- Owner: docs/release.md#stable-release
- Route: release-lifecycle
- Guard: release_gate:.github/workflows/release.yml
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7). Prior control: `.github/workflows/release.yml` checks out the protected reviewed base for authorization; `tests/test_release_authorization.py` binds that checkout separately from candidate inspection. Historical cause: exact-tree validation did not establish the trust source of the validator.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-003 Status representations drifted from current state

- Symptom: Implemented scope remained in the backlog or status tables, diagrams, and narrative current-state prose disagreed.
- Cause: unreachable_rule
- Invariant: development.status-reconciliation
- Owner: docs/development.md#planning-and-documentation-lifecycle
- Route: development-validation
- Guard: manual_review:compare status documents with current implementation
- Evidence: [execution-history index](../engineering/execution_history/README.md). Prior control: logical-commit and release-PR self-review reconcile current code, roadmap table and diagram, backlog, strategy, and README before changing milestone state. Historical cause: the implementation changed without selecting every status-bearing representation owned by the milestone.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-004 A completed plan remained in the active registry

- Symptom: `PLANS.md` retained an externally reconciled release cycle and became a second release-history database.
- Cause: conflicting_rule
- Invariant: release.external-reconciliation
- Owner: docs/release.md#external-reconciliation-and-plan-archiving
- Route: release-lifecycle
- Guard: manual_review:reconcile current archive and external receipts
- Evidence: [M2 archive correction](../engineering/execution_history/releases.md#plan-toolkit-0-5-0). Prior control: ordinary release-PR documentation review follows the canonical lifecycle; no archive-specific executable gate is needed. Historical cause: active-state and archive lifecycle descriptions prescribed different retention points.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-005 Unpublished history reached the remote secret scan first

- Symptom: Tip validation passed, but a secret-shaped synthetic value in an intermediate commit failed the hosted feature-range scan after push.
- Cause: unguarded_rule
- Invariant: boundary.public-source-disclosure
- Owner: docs/engineering/project_principles.md#public-source-and-disclosure
- Route: trust-boundary
- Guard: lint:scripts/gitleaks.sh
- Evidence: [M2 rewritten-range gate](../engineering/execution_history/releases.md#plan-toolkit-0-5-0). Prior control: `scripts/gitleaks.sh` fails closed on the pinned engine and complete unpublished feature range; `tests/test_quality_script.py` protects that range construction. Historical cause: local validation did not reproduce the pinned scanner and complete first-parent range.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-006 A post-hoc limit was called bounded I/O

- Symptom: A complete subprocess, Git, HTTP, configuration, or protocol payload was captured before its byte, line, record, or time limit was checked.
- Cause: unguarded_rule
- Invariant: boundary.bounded-data-lifecycle
- Owner: docs/engineering/project_principles.md#bounded-data-lifecycle
- Route: trust-boundary
- Guard: test:scripts/quality.sh check
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7). Prior control: boundary-specific tests exercise over-limit producers, multibyte units, missing terminators, descriptor growth, timeout/termination, and retained prior state. Historical cause: ordinary fixtures tested the final value rather than acquisition at the boundary.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-007 Persisted state bypassed hostile readback

- Symptom: A toolkit-created artifact bypassed exact schema, redaction, size, or cross-reference checks when loaded again.
- Cause: unguarded_rule
- Invariant: boundary.persisted-atomic-state
- Owner: docs/engineering/project_principles.md#persisted-and-atomic-state
- Route: trust-boundary
- Guard: test:scripts/quality.sh check
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7). Prior control: hostile reload tests reject unknown nested fields, replaced or linked artifacts, oversized values, invalid references, and partial state. Historical cause: file ownership was mistaken for future content integrity.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-008 A bounded HTTP response became trusted too early

- Symptom: A size-limited response crossed into trusted state before endpoint, redirects, authentication, transfer status, and atomic replacement all committed.
- Cause: unguarded_rule
- Invariant: boundary.network-acquisition
- Owner: docs/engineering/project_principles.md#network-acquisition
- Route: trust-boundary
- Guard: test:scripts/quality.sh check
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7). Prior control: bounded HTTP tests reject unknown endpoints, unsafe authentication redirects, failed status or transfer, partial output, and non-atomic replacement. Historical cause: a byte limit was treated as the complete trust decision.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-009 Git identity was isolated in only one caller

- Symptom: A sibling Git helper, repository configuration, object-store override, or replacement ref changed which object a reviewed SHA named.
- Cause: unguarded_rule
- Invariant: boundary.immutable-git-identity
- Owner: docs/engineering/project_principles.md#immutable-git-identity
- Route: trust-boundary
- Guard: test:scripts/quality.sh check
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7). Prior control: real-repository tests cover process, global/system, repository, object-store, replacement-ref, path-record, and sibling-caller behavior. Historical cause: isolation was implemented as a local environment checklist rather than one object-identity invariant.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-010 Destructive provider write lacked a mutation-time guard

- Symptom: Automation read an expected SHA, then deleted, reset, withdrew, or invalidated state through an endpoint that could not bind that SHA.
- Cause: unguarded_rule
- Invariant: boundary.provider-mutation-identity
- Owner: docs/engineering/project_principles.md#provider-mutation-identity
- Route: trust-boundary
- Guard: test:scripts/quality.sh check
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7). Prior control: provider transaction tests assert exact-SHA guarded write endpoints and absence of unsupported destructive operations. Historical cause: preflight and readback were treated as a substitute for mutation-time identity.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-011 One fixture spelling stood in for a parser contract

- Symptom: Equivalent valid key order, indentation, scalar/mapping, marker, URL, digest, or status forms failed despite one canonical fixture passing.
- Cause: unguarded_rule
- Invariant: boundary.external-format-parsing
- Owner: docs/engineering/project_principles.md#external-format-parsing
- Route: trust-boundary
- Guard: test:scripts/quality.sh check
- Evidence: [M2 framework parser corrections](../engineering/execution_history/releases.md#plan-toolkit-0-5-0). Prior control: semantic-variant matrices exercise equivalent forms, malformed optional values, and bounded degradation that preserves unrelated facts. Historical cause: tests mirrored implementation structure instead of the external grammar.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-012 Mocks stood in for installed integration

- Symptom: Unit tests passed while the built artifact failed under the real protocol client, restricted `PATH`, permissions, or hostile working directory.
- Cause: unguarded_rule
- Invariant: boundary.integration-proof
- Owner: docs/engineering/project_principles.md#test-doubles-and-integration-proof
- Route: trust-boundary
- Guard: manual_review:verify clean built artifacts and real external boundary evidence
- Evidence: [M2 release-grade installed-artifact checkpoint](../engineering/execution_history/releases.md#plan-toolkit-0-5-0). Prior control: clean wheel/sdist, hostile-shadow, restricted-environment, private-permission, and real-protocol E2E tests. Historical cause: function behavior was mistaken for installation and process-lifecycle proof.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-013 A relevant boundary rule lived only in secondary context

- Symptom: A typical parser, provider, or subprocess change passed routine checks but repeated a known failure class that was described only in a long incident document not selected for the change.
- Cause: unreachable_rule
- Invariant: development.boundary-validation
- Owner: docs/development.md#local-validation
- Route: development-validation
- Guard: test:scripts/quality.sh check
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7). Prior control: the active plan identifies changed boundaries and focused behavioral tests before the complete quality gate; the incident catalogue is consulted only to diagnose a matching failure. Historical cause: applicability depended on an agent remembering to reread an accumulating secondary rule set.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-014 Outcome branches disagreed about the same run

- Symptom: Clean, skipped, warning, or error branches omitted mandatory evidence or described inconsistent completion state.
- Cause: unguarded_rule
- Invariant: boundary.outcome-consistency
- Owner: docs/engineering/project_principles.md#outcome-consistency
- Route: trust-boundary
- Guard: test:scripts/quality.sh check
- Evidence: [0.4.7 final OCR correction](../engineering/execution_history/releases.md#plan-toolkit-0-4-7) and the v0.13.1 gitlink review's safe-plus-filtered finding case in `tests/test_repository_coverage.py`. Prior control: table-driven result and posting tests cover skipped, clean, warning, error, finding, partial, and zero-value cases through shared contracts. Historical cause: outcomes were assembled independently and tests asserted prose rather than one result invariant; the v0.13.1 first review found that producer and consumer tests still missed a transformed handoff.
- Status: guarded
- Retirement: Retire when this historical class no longer improves diagnosis and its owner, route, and guard remain established.

### INC-015 Local OCR review began with unresolved launch prerequisites

- Symptom: A local review attempt stopped before model work because its authentication mode lacked a required model, or because a GitLab-only background flag was passed to the standalone path; a prior run reached model work but could not publish its report through a symlinked temporary path.
- Cause: unguarded_rule
- Invariant: local-review.preparation
- Owner: docs/local.md#review-preparation
- Route: local-ocr-review
- Guard: manual_review:verify selected auth mode qualified executable native model reachability supported local flags physical private paths terminal status report and admitted findings
- Evidence: The 2026-10-23 v0.13.0 local review attempts rejected absent `OCR_LLM_MODEL` and `--background-file` before model execution; the corrected OCR 1.13.3 invocation completed with 29/29 selected items and an admitted finding. The [v0.12.1 review](../engineering/execution_history/releases.md#plan-toolkit-0-12-1) and v0.13.1 review both exposed symlinked-path report failures. The v0.13.1 runner now validates the report parent before model execution and the publisher checks again after execution; `docs/local.md` shows physical-path preparation.
- Status: guarded
- Retirement: Retire when the owner, route, and guard remain established and the historical class no longer improves launch diagnosis.

### INC-017 Green component checks missed changes at the next consumer

- Symptom: A replacement review could delete earlier findings after dropping placeholders.
- Cause: unguarded_rule
- Invariant: development.boundary-validation
- Owner: docs/development.md#local-validation
- Route: publication-integrity
- Guard: test:tests/test_posting_content.py
- Evidence: The final Review of #428 exposed gaps between normalization, publication, cleanup and telemetry. The route checks now exercise producer selection, including demo, runtime and maintenance paths.
- Status: guarded
- Retirement: Retire when these handoffs no longer exist or the regression suite fully captures their replacements.

### INC-018 Coverage was calculated against different source lines

- Symptom: Tests passed but coverage mapped execution to files edited after collection, producing an unusable aggregate.
- Cause: unguarded_rule
- Invariant: development.boundary-validation
- Owner: docs/development.md#local-validation
- Route: quality-gates
- Guard: test:tests/test_quality_script.py
- Evidence: The first 0.18.4 local gate spanned edits to Review and history. The wrapper regression injects source changes during pytest and test changes during reporting. It distinguishes generated metadata from measured inputs.
- Status: guarded
- Retirement: Retire when the gate always runs against immutable inputs or the covered lifecycle is replaced.

### INC-019 A valid route table omitted active producers

- Symptom: Changing authentication or trace readers reached only generic checks. Selecting a regression test did not lead back to its owner's integration contract.
- Cause: unreachable_rule
- Invariant: workflow.documentation-ownership
- Owner: docs/engineering/project_principles.md#documentation-ownership
- Route: workflow-instructions
- Guard: test:tests/test_instruction_routes.py
- Evidence: The 0.18.4 route audit found 61 ordinary modules without a domain trigger. The route tests now exercise actual file matching, specific consumer checks, reverse test lookup and section resolution.
- Status: guarded
- Retirement: Retire when navigation no longer depends on the route inventory or equivalent coverage is intrinsic to the replacement.

### INC-020 An earlier rejection satisfied a provider failure test

- Symptom: A green HTTP 400 test attributed an unsent Analysis submission to the provider.
- Cause: unguarded_rule
- Invariant: boundary.integration-proof
- Owner: docs/engineering/project_principles.md#test-doubles-and-integration-proof
- Route: analysis-execution
- Guard: test:tests/test_analysis_plan_wire.py
- Evidence: The original test accepted an earlier request as proof of the final one. The paired range controls count both tasks at the peer and compare the final request, journal, JSON and Markdown. The qualification selector requires both outcomes.
- Status: guarded
- Retirement: Retire when the shared relay is removed or the transport independently verifies every attributed submission.

### INC-021 A calculation assumed the operator had solved the hard part

- Symptom: A comparison tool was recommended before showing how it could tell whether differently worded findings referred to the same defect.
- Cause: missing_rule
- Invariant: workflow.proposal-feasibility
- Owner: docs/engineering/project_principles.md#before-recommending-a-feature
- Route: planning
- Guard: manual_review:verify critical inference and operator benefit before recommendation
- Evidence: The [worked comparison](../model-study.md#what-would-a-second-review-add) starts with adjudicated counts. It cannot show how to match ordinary reports or how much manual work that would save. Earlier design checks started after feature selection.
- Status: guarded
- Retirement: Retire when proposal reviews reliably expose missing inputs and operator effort without this example.
