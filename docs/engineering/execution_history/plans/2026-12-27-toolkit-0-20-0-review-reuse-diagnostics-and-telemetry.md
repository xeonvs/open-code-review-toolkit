# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.20.0 — review reuse, diagnostics and telemetry

Status: done
Owner: root
Last Updated: 2026-12-27
Release classification: release-required
Target release: 0.20.0

### Goal

Explain what OCR reviewed, excluded or left unfinished. Preserve usable diagnostics
through publication filtering. Make telemetry easier to read and compare across versions.

### Plan Origin

direct_execution

### Requested Scope

Carry the former 0.19.2 scope into 0.20.0. Recommend OCR 1.15.3 and
retain 1.15.0 as the minimum. Ship without waiting for OCR #2498 or #2503.
Keep registration binding gated by executable evidence and experimental
GitLab history off by default. Update Toolkit draft #483 and site draft #20.
Stable publication and site deployment remain separate decisions.

Prevent file-only reuse from silently omitting earlier findings. Assess
whether the disposable GitLab runner experiment can preserve that guarantee
and authenticate the producer in normal CI.

Include a second opinion on agent-written code as the central message of
the README, practical guide and companion landing. Keep the #484 calculations intact.

Keep the original issue set and draft #483 together in milestone 44 for 0.20.0.
Update and clean the local OCR installation. Submit the plan for review before
implementation and stable delivery. Open the plan-only draft against dev.

### Requirement Traceability

| Requirement | Outcome | Queue | State |
| --- | --- | --- | --- |
| REQ-001 | Verify scope, release lineage, milestone and local OCR. | WQ-01 | done |
| REQ-005 | Assess the DLP false positive and document a safe way to report test counts (#478). | WQ-02 | done |
| REQ-009 | Recognize a typed measurement interval in the supplied network-output fixture. | WQ-02 | done |
| REQ-002 | Report truthful local completion and explain selection exclusions (#481). | WQ-03 | done |
| REQ-003 | Group warnings and preserve admitted unfinished-file diagnostics (#477). | WQ-03 | done |
| REQ-004 | Clarify single-path reads in Review and Analysis (#482). | WQ-03 | done |
| REQ-006 | Record version and input-size provenance and compare comparable token use (#480). | WQ-04 | done |
| REQ-007 | Improve report layout and add accessible offline charts (#479). | WQ-05 | done |
| REQ-010 | Audit library and Actions versions and keep dependency and CI pins consistent. | WQ-05 | done |
| REQ-011 | Lead with a second opinion on AI-assisted changes in the guide, README and companion site. | WQ-07 | done |
| REQ-012 | Verify the original registration before saving local recovery state and warn on changes or failed verification. | WQ-08 | done |
| REQ-013 | Explain model selection using the reported case in #484, with limits and a repeatable local recipe. | WQ-09 | done |
| REQ-014 | Verify OCR cache counters, compare matched review costs and coverage, extend #484 and coordinate site navigation. | WQ-10 | done |
| REQ-015 | Qualify OCR 1.15.2 (#485) and 1.15.3 (#488), recommend and install 1.15.3, preserve minimum 1.15.0. | WQ-11 | done |
| REQ-016 | Bound the additional findings and cost in #484, update the site and guide, and scope three inactive analytics proposals. | WQ-12 | done |
| REQ-017 | Require feasibility evidence before recommending work and reassess BL-027 to BL-029. | WQ-13 | done |
| REQ-018 | Remove BL-027 through BL-029, reassess BL-026 and require evidence before backlog admission. | WQ-14 | done |
| REQ-019 | Investigate the four retired questions and assess the seven remaining items against the admission criteria. | WQ-15 | done |
| REQ-020 | Retire six proposals, narrow BL-025 to a declared nested stack and assess consistent local and CI limits for 0.19.2. | WQ-16 | done |
| REQ-021 | Apply shared Review limits locally and in CI, including older templates. | WQ-17 | done |
| REQ-022 | Define how AI agents submit issues and PRs, including human authorization, evidence, privacy and disclosure. | WQ-18 | done |
| REQ-023 | Show observed file checkpoints during local and CI reviews, without ETA. | WQ-19 | done |
| REQ-024 | Preserve provider failure guidance through GitLab Analysis label recovery (#486). | WQ-20 | done |
| REQ-026 | Distinguish reproduced steps from code inspection, link prior decisions and require feature safety notes. | WQ-22 | done |
| REQ-025 | Help operators investigate inference 404s without leaking model identifiers or silently changing network behavior (#487). | WQ-21 | done |
| REQ-008 | Deliver through protected PRs, stable publication, site checks and verified cleanup. | WQ-06 | done |
| REQ-027 | Preserve visibility of prior findings during local reuse. | WQ-23 | done |
| REQ-028 | Assess secure GitLab history and findings continuity before a version decision. | WQ-24 | done |
| REQ-029 | Preserve local history across refresh with native registration proof. | WQ-25 | done |
| REQ-030 | Qualify experimental cross-runner GitLab reuse before opt-in delivery. | WQ-26 | done |
| REQ-031 | Reuse work across equivalent Python environments without weakening isolation. | WQ-27 | done |
| REQ-032 | Shorten HTTP teardown and parallelize independent test work without relaxing assertions. | WQ-28 | done |

### Explicit Non-Goals

Exclude broader credential exceptions, ambiguous path splitting, inferred historical
versions and token counts, and causal estimates from observational telemetry.
Treat reuse eligibility diagnostics as a narrow follow-up to #451. Any expansion
of reuse eligibility needs separate native proof and review.

### Constraints

Preserve DLP admission, publication eligibility, receipt verification, local
history proof, snapshot readback and machine-readable coverage. Publish only
approved paths and closed diagnostic classifications. Keep reports offline.

### Inputs And Sources

Upstream [issue #2497](https://github.com/alibaba/open-code-review/issues/2497)
and [PR #2498](https://github.com/alibaba/open-code-review/pull/2498)
define the proposed local registration contract. Check the merged protocol
and release binaries before enabling any packaged asset.
Open issues #477–#482 and #484–#487, related #129, #149, #307, #445, #447 and #451, the v0.19.1 immutable tag,
the compatibility manifest, docs/release.md, docs/local.md, docs/security.md,
docs/review-decision-flow.md and docs/telemetry.md. See the [hosted qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/51817289921) and [OCR changes](https://github.com/alibaba/open-code-review/compare/v1.15.1...v1.15.2).
The preliminary assessment also used [OCR 1.15.2 session comparison](https://github.com/alibaba/open-code-review/blob/v1.15.2/internal/session/compare.go),
[related changes #265](https://github.com/xeonvs/open-code-review-toolkit/issues/265),
[telemetry #430](https://github.com/xeonvs/open-code-review-toolkit/issues/430)
and the [reviewer study](../../../model-study.md).
Limit assessment used the GitLab review recipe and OCR 1.15.2
[flag validation](https://github.com/alibaba/open-code-review/blob/v1.15.2/cmd/opencodereview/shared_flags.go)
and [review defaults](https://github.com/alibaba/open-code-review/blob/v1.15.2/cmd/opencodereview/review_cmd.go).

### User Decisions And Answers

On 2026-12-27 the owner approved OCR 1.15.3 and both draft updates.
This supersedes earlier local-only checkpoints below. Reassess the two
upstream changes independently at 0.20.1 intake using the
[qualification steps](../../../development.md#rechecking-ocr-registration-and-resume).
Neither upstream merge enables a capability by itself.

The owner proposed rechecking files with findings and a conditional 0.20.0
experiment, disabled by default, with possible activation in 0.20.1. Keep
the experiment disabled pending CI proof. The owner subsequently selected
0.20.0. Earlier references to 0.19.2 record the intake and draft history.

Plan Toolkit 0.19.2 and assign its open issues to the milestone now. Replace
the outdated local OCR and remove stale local binaries. Full release closure
includes the previously requested site rollout and repository cleanup.
Use priority 2 → 1 → 3 from the intake summary. Start with #478, continue
with review diagnostics (#477, #481, #482), then telemetry (#480, #479).
Push checkpoints to the same draft after each stage. Run a private self-review
using this toolkit for the #478 stage and one final aggregate self-review
before pushing the complete draft. Codex Security is deferred pending owner
confirmation. Keep the existing dependency, secret and protected CI gates.
Include the additional DLP cases supplied during this release, including the
network benchmark false positive. Give each a synthetic reproduction and
negative control before adjusting admission.

### Completed Baseline State

Stable v0.19.1 and upstream toolkit main and dev agree at 1575d32.
There was no open toolkit or site PR at intake. Open older milestones
v0.16.2 and v0.16.3 are unrelated.
At intake the latest published OCR was 1.15.1, already recommended and qualified
in v0.19.1. Stable and proposed rejected_before are both 1.15.0.
The owner's explicit 0.20.0 target overrides the default 0.19.2 patch.
The cleanup procedure from e6c2951 is included in #483 for full delivery.

### Current Work Queue

- WQ-26 filtered history `done` — REQ-030. Use the existing DLP loss
  callback before projection removes findings. Require verified scopes for
  all original comments. Export only independent clean singletons after
  successful post. Reject global loss, missing attribution and chaining.
  On GitLab CE 19.7.0 two registered runners used isolated shell
  environments and the runner API with OCR 1.15.2 and a loopback model.
  The first job reviewed six files, withheld findings on one and posted
  a thread on another. Its five-day artifact listed four clean files.
  After one edit the next job reviewed the edited file and both finding
  files. Three verified skips left two open threads without duplicates
  and no child inventory. Both pipelines succeeded.
- WQ-27 `done` — REQ-031. For the built-in evidence command only, keep
  the absolute isolated launch and bind local history to the base interpreter
  and installed package contents. Keep the existing path for unsupported
  environments. Exercise two wheel installs, changed code at the same version,
  preview, actual reuse and checkpoint isolation. Preserve all other inputs.
  A test wheel build also changed the editable version in the live checkout.
  Stage its declared inputs separately and confirm the working version is
  untouched. Check that the GitLab parent scope ignores job and installation
  paths while still binding version, rules, model and protected target.
- WQ-28 `done` — REQ-032. Measure the same loopback tests before and
  after reducing idle shutdown polling. Preserve socket deadlines, real
  requests, assertions, shutdown and thread joins. The same eight modules took
  93.33s before, 47.57s with shorter polling and 42.41s after recording
  both retry delays in two simulated error tests. All runs had 601 passes,
  5 skips and 254 passing subtests. These timings apply to this subset only.
  Running the two isolated MCP installations concurrently and distributing
  local coverage by file across four workers reduced pytest time here from
  1221.54s to 428.00s. Both runs passed 9064 tests and 366 subtests,
  skipped 218 tests and reached 90.75% coverage with all floors intact.
  Hosted scheduling stays unchanged. Local coverage prints the 20 slowest
  durations. The test mode keeps serial pytest scheduling for diagnosis.

- WQ-25 `done` — REQ-029. Use only a qualified executable with native
  registration support. Pin the original registration before reviewing,
  require the run-specific proof, preserve it in authenticated checkpoints
  and check the active registration again before saving. Keep the metadata
  path for released OCR versions and leave API authentication unchanged.
- WQ-26 posting follow-up `done` — Preserve open findings independently of summary cleanup.
  Keep exact matches visible once. An unmatched finding on the current diff
  must prevent automatic approval. When CE only supplies a moved position,
  require the current head, matching path and line and identical source blobs.
  Verify retries, unrelated pushes and changed findings through review and post
  before reconsidering the separate history transport gate.
- WQ-26 experiment `done` — Compare a Developer-readable clean-file inventory
  with the same input plus local dependency checks and a cold control.
  Use the installed review and post commands on disposable CE runners.
  Measure actual dispatch, signed coverage and live discussions. Treat
  user exclusions as partial coverage only. Keep the fixture outside
  production and stop if identical histories permit different decisions.
- WQ-26 `done` — REQ-030. Trust project CI administrators and their
  runners for the pinned configuration profile. Test history transfer
  under Developer permissions and require the current diff, findings
  and approval checks in WQ-24 before shipping an opt-in.
  Keep CI history disabled if the checks cannot be demonstrated.

- WQ-23 `done` — REQ-027. Bind finding presence to authenticated
  completion identities. Require proven carry or native review. Preserve
  exact continuation and clean file skips. Older ambiguous history starts cold.
- WQ-24 `done` — REQ-028. Compare the synthetic GitLab transfer with
  production review, posting and approval. Document blockers and conditions
  for opt-in without granting publication rights to a local result. Check
  direct native posting without a CI profile too. Preserve previous findings
  and show partial coverage whenever a native result includes reused work.

- WQ-01 `done` — REQ-001 confirm live refs and issues, assign milestone 44 and update the local OCR.
- WQ-02 `done` — REQ-005 and REQ-009 verified publishable test-count wording and corrected the network benchmark interval. Ambiguous credential input remains denied and the #478 admission request was declined with guidance. Toolkit self-review passed on the original stage. The aggregate review included the measurement change.
- WQ-03 `done` — REQ-002, REQ-003 and REQ-004 verified local completion, warning counts, filtered coverage display and read diagnostics.
- WQ-04 `done` — REQ-006 record verified version and byte counts, recover attributable historical versions, and compute normalized estimates and common-basis prices.
- WQ-05 `done` — REQ-007 and REQ-010 verified offline charts and dependency pins. Completed the single final Toolkit self-review and checked the corrected draft.
- WQ-07 `done` — REQ-011 prepare the guide and companion site for separate draft review. No experiment.
- WQ-08 `done` — REQ-012 protect history and checkpoint updates after report delivery.
- WQ-09 `done` — REQ-013 document #484 and link the case from the README and companion site.
- WQ-10 `done` — REQ-014 verified native usage and delivered local cache comparisons, #484 estimates and companion llms.txt.
- WQ-11 `done` — REQ-015 qualified OCR through 1.15.3, verified the unchanged floor and replaced the local executable.
- WQ-12 `done` — REQ-016 verify both endpoints against category and unique counts. Check measurement boundaries against current telemetry and BL-026.
- WQ-13 `done` — REQ-017 route proposals to feasibility review, check current data and explicit stop conditions, and reconcile the roadmap.
- WQ-14 `done` — REQ-018 retire unsupported entries, reconcile references and verify the admission rule. Preserve #484 and the site.
- WQ-15 `done` — REQ-019 tested existing capabilities and ambiguous cases with synthetic inputs. Recorded evidence and recommendations only.
- WQ-16 `done` — REQ-020 reconciled backlog, roadmap, strategy, signal audit and documentation checks. Evaluated limit precedence without changing runtime behavior.
- WQ-17 `done` — REQ-021 unified Review limits and verified the legacy GitLab flag forms locally.
- WQ-18 `done` — REQ-022 aligned contributor guidance, agent routing, PR template and both public issue forms for 0.19.2.
- WQ-19 `done` — REQ-023 uses the verified dispatch preview and a bounded snapshot of this run's private native session. Count distinct done, reused and failed checkpoints separately. Skip ambiguous input. Preserve the existing timing grammar, output cap and opt-out. Neither Analysis completion nor final coverage follows from checkpoints.
- WQ-22 `done` — REQ-026. Updated contribution rules, both issue forms and PR guidance in 3c39b8f. Six focused tests and instruction contract passed.
- WQ-20 `done` — REQ-024. Without a matching label, include label mode in the closed failure path. For a reserved label, bind an optional closed reason inside the signed recovery envelope. Verify it before printing guidance in post even without publication permission. Keep old envelopes readable and preserve recovery, previous findings and exit status.
- WQ-21 `done` — REQ-025. Keep the 404 classification and distinguish list membership from inference access. Verify an explicit opt-in for one bounded metadata GET after uniform terminal 404s. Keep validation off free of implicit traffic. Use existing validation and allowlist settings for safe model display. Resolve overrides or return unknown. Keep metadata out of post, notes and telemetry.
- WQ-06 `done` — REQ-008 prepared the repository handoff. External verification is mandatory under Post-Close Delivery.

### Locked Decisions

Use the native host, issuer, issued client and verified subject binding.
Reauthorization with the same binding preserves history. A separate local
registration UUID would invalidate valid work. Never synthesize proof for
an old parent from the current login. A missing or malformed proof on the
new path cannot authorize reuse. Do not promote a development build.

Deliver WQ-19 through WQ-22 to draft #483 after Toolkit review and fixes.
For #487 reuse the existing
OCR_LLM_VALIDATE_MODEL setting. Keep false offline. Limit displayed IDs to
admitted configured names under validation or a matching allowlist. Inspect
an override for membership without disclosing it. Keep the neutral 404 category.
Exercise the installed review and post commands with a synthetic GitLab
and a rejecting provider before relying on the transfer of diagnostics.

CONTRIBUTING.md owns the AI submission policy. Apply it to drafts and
CLI/API submissions as well as web forms. Distinguish permission to post
from human verification. Keep ordinary submissions free of mandatory AI
fields. This work authorizes no GitHub writes.

Only a declared nested MR stack stays in the backlog. Preserve historical
IDs. Consider local and CI limit consistency separately from file configuration.
WQ-17 authorizes the shared Review limits for 0.19.2. No publication or push.

Apply the feasibility check before advice, including release selection.
Keep the general rule in personal instructions and Toolkit evidence requirements
in project principles. No new analytics, model calls or publication.

Keep the #484 comparison retrospective. Only the documentation is in scope
for 0.19.2. Leave evaluation work inactive and both repositories local.

The owner requested OCR 1.15.2 as the recommendation without changing the
1.15.0 minimum. Retain all supported patch evidence. Keep the GitLab example
paired with its published wheel until the release PR. Native ChatGPT login
already works. Leave host delegation to upstream OCR.

Keep OCR prompt construction, scheduling and read policy upstream. Reuse the
existing pricing path. Distinguish missing counters from measured zero and
compare the same usage at catalog rates. Update draft #483 only. Stable promotion needs separate approval.

Retire BL-026 through BL-029 without reusing their IDs. No specific Toolkit
change currently needs a matched experiment. Keep the method in the guide.
The case study already supports model selection guidance. Omit project stack
and implementation language from the study and landing page.

Treat #484 as the Toolkit maintainer’s experiment with a pooled reference set. Separate
comment accuracy, defect discovery and coverage. Do not infer causation or
run a new experiment.

Lead with a separate review of Git changes. Reuse the payment retry illustration
to explain a missed assumption, a concrete test and human verification. Model
choice is optional. Recommend another model for high-risk changes without promising independence. Keep new benchmark runs
out of this release and require a separate owner request.

For the local 0.19.2 follow-up, bind recovery and incremental history to the
same initial native registration metadata. Recheck it after report delivery,
before any history update. On change or failed verification, preserve the
report, skip final history writes and explain the outcome on stderr.
Keep the pre-delivery eligibility count separate from write confirmation.
For WQ-08, distinguish observed registration metadata changes from a proven
account switch. Preserve same-scope file origins outside a narrower range
within the existing 512-file limit. Current assignments take priority.
Invalidate touched paths before dispatch and never restore findings from
file history. Check a narrow then wide range, interruption, scope changes,
legacy records and capacity with synthetic inputs.

Separate selection exclusions, unfinished selected work and filtered publication.
Keep the path-free preview contract and add only closed reason counts if verified.
For #477 group equivalent warnings before display limits and preserve their
original multiplicity for telemetry, which currently counts rendered bullets
plus the overflow line. Read both summary formats. Keep the two known
grace-round outcomes distinct and preserve dynamic budget figures. Use bounded
diagnostics and report admitted, rejected and unlisted counts with a separate
classification for budget stops. Bind each eligible failed path and closed
reason to admitted coverage before the filtered projection drops the manifest.
Apply independent path admission and bind the safe handoff to the verified
result. Preserve the existing publication state and approval decision.

For #482 clarify one exact path per read. A comma can be in a filename.
Native Review reports the literal-path miss, and Analysis supplies a separate
authorized-scope response. Improve toolkit-owned guidance where available on
the qualified patches. Record any native diagnostic change as upstream work
and preserve compatibility with the qualified read-miss classification.

For #478 decline the proposed shape-only exception. Numeric prose and possible
credential values can share that syntax. The current detector sees the collision
in the transformed `displayed` and `literal_displayed` representations. Evaluate
a distinction supported by trusted provenance, and keep known-secret and other
material checks over original and transformed text. Verify the delivered
finding and approval outcome. A presentation-only improvement does not fulfill
the issue's admission criteria. Reconcile #478's disposition before the release
if a safe proof is unavailable.

For #480 record versions from verified execution sources and actual byte counts
at defined toolkit boundaries. Record tool replies separately, keep unknowns,
and use a common full-input-price basis across comparable spend series when
any cache data is missing. Keep the actual estimates and their coverage
separate. Estimate tokens at a declared common file count by model and
toolkit/OCR pair. Use reproducible MR-level uncertainty, separate included
and excluded counts, and report insufficient data below five distinct MRs.
Require support for the comparison size and an interval for the ratio before
claiming a change. Preserve old snapshot reads and review new-reader/old-reader
behavior before changing any persisted schema.

### Verification

- WQ-26 run unmodified review and post on an isolated GitLab CE project.
  Compare an original discussion with the state after an unrelated edit.
  Test foreign job and modified inputs, verify actual comments and approval
  state, and distinguish rejection of all history from safe reuse.
- WQ-09 compare four preprints in the guide and landing page. Separate
  answer scoring, defect detection and test results after edits from #484.

- WQ-25 test a real local range after a synthetic refresh, including 3/17
  completed files, 14 fresh files, retained findings, reconstructed
  parent, clean file reuse, preview, different clients with the same subject,
  invalid proof and unchanged legacy behavior. Verify privacy at delivery.

- WQ-23 exercise real preview and dispatch after a different file changes,
  group replay failures, exact resume, state tampering and interrupted writes.
- WQ-24 compare same-project artifact selection, stale and foreign controls,
  previous findings, missing evidence and the production posting boundary.

- WQ-19 check live transitions, privacy, invalid snapshots and unchanged telemetry parsing. Exercise local and CI dispatch with Analysis and narrowed local reuse against synthetic peers.
- WQ-20 drive both review and post with a synthetic GitLab job and supported OCR. Cover off, on, label absent and label matched, including direct and draft recovery. Check closed reasons, tampered signatures, missing and legacy reasons, operational partials, label consumption, no new approval, no private text and unchanged failure exits. The issue's local stub stops at reading the artifact.
- WQ-21 use a counting synthetic peer. Test validation off, on and auto, allowlists, preflight refusal, exact model override, provider override, ambiguous models, missing URL, unsupported auth, mixed failures, pagination, redirects, malformed or oversized responses, timeout and hostile identifiers. Assert zero extra inference calls and at most one opted-in metadata request. Only a complete valid list can support a negative hint. Keep unknown on ambiguity and verify job log redaction and unchanged post behavior. Check the existing validation setting and ID disclosure conditions.
- WQ-18 parse both YAML forms and check required fields, private reporting,
  optional AI disclosure and links to the shared policy. Walk through an
  unverified bug, a proposal, a human-authorized draft awaiting review and
  an unauthorized batch. Check agent routing and rendered release notes.

- WQ-17 resolve Review limits after Analysis option extraction, before work
  selection. Keep the current recipe compatible with its pinned 0.19.1 wheel.
  Test explicit GitLab defaults (including legacy 30), overrides, environment
  alone, invalid inputs before dispatch and identical preview and review argv
  in test_review_runner and test_review_runtime_cleanup. Verify the canonical
  arguments used by reuse, localized preview and environment ownership.
  Preserve native minimum handling and separate Analysis budgets.

- WQ-16 check roadmap references against backlog headings, including stale
  and missing links. Compare local preview, native arguments, GitLab job
  expansion and reuse inputs for absent, explicit and conflicting limits.

- WQ-15 compare current issues and implementation, native session matching,
  per-note telemetry and actual range selection. Use isolated synthetic data,
  no personal sessions, model traffic or publication. Keep the study intact.

- WQ-14 compare remaining entries with the roadmap, exercise the backlog
  intake route, validate links and check that site and study content is unchanged.

- WQ-13 check instruction ownership, proposal and backlog routes, existing
  telemetry tests, and decisions on ambiguous inputs and manual baselines.
  Keep unproven outcomes in research even when arithmetic is reproducible.

- WQ-12 check the defect sets and price independently, verify documentation
  links and rendered mobile and desktop copy. Drop the estimate if the
  published marginal counts conflict. No model calls or new collection.

- WQ-11 compare both tags and the Linux qualification evidence. Verify
  read misses, macOS recovery, Git-ignore preview, launch requirements,
  retry defaults, budget outcomes, supported versions and installed CLI.

- WQ-01 compare upstream and stable manifest digests, verify arm64 binary
  identity, launch and a model-free smoke on synthetic changes. Confirm only
  the intended active OCR remains and read back milestone membership.
- WQ-02 test harmless and ambiguous lookalikes independently in prose and
  literal-code sinks. Cover known credentials, contextual provenance, mixed
  inputs, localized counts and the delivered publication/approval result.
  Run toolkit self-review on the committed #478 range with the installed stable
  toolkit and a qualified binary. Validate the approved provider and cost
  limits first. Keep reports private and verify status, coverage and admission.
- WQ-03 verify actual installed local Review, Analysis and preview on both
  supported OCR patches. Exercise exclusions-only completion, real partial
  coverage, read misses, a literal comma path and a joined request. Test
  localized GitLab/local reports, budget-limited delivery, DLP-denied paths,
  grouping counts before and after projection, and legacy telemetry parsing.
  Distinguish withheld findings, missing attribution and missing proof in
  reuse diagnostics without broadening eligibility.
- WQ-04 run installed collection, optional verified log recovery and offline
  report together. Check missing versions versus known sources, byte accounting
  without source text, old snapshots, excluded runs, sparse data, seeded
  grouped uncertainty and synthetic equal/spend-doubled cohorts with common
  size support. Verify pricing with and without cache coverage.
- WQ-05 validate rendering in English and Russian at 1440, 1024 and 375 px.
  Verify actual offline HTML, keyboard and print access, no page overflow,
  scrolling tables, missing versus zero, and chart totals against report JSON.
  Include unrated and legacy mixed reactions, stage medians and p90 measured
  separately, common-basis spend per model/day, bounded price-dot scale and
  anonymized mode. Run one final private toolkit self-review with the installed
  stable toolkit over the full dev-to-draft range before pushing it. Verify the
  same status, coverage and admission conditions.
- WQ-05 compare published release tags and commits for all external Actions,
  check the locked dependency tree against its registry, and verify the
  same-series uv update with official per-platform archive digests. Audit the
  resolved dependencies and exercise installed packages with the updated lock.
- WQ-07 check documented options, navigation and examples against the CLI. Inspect the companion landing at desktop and 375 px. Publish its guide link only after the guide reaches main.
- WQ-08 compare unchanged, replaced and unverifiable registration metadata at save time. Verify replacement after delivery still invalidates later reuse.
- WQ-09 check table totals, conditions, local command syntax and both links to the study. Hold the site until both guides reach main.
- WQ-10 test native reads, writes, zero and omission through three protocols. Compare JSON and localized reports with mixed coverage, missing rates and write premiums. Check #484 calculations and built agent links.
- WQ-06 required CI, dependency and secret gates, TestPyPI dev, stable
  TestPyPI/PyPI readback and immutable release asset verification. Close issues
  on evidence, restore aligned protected branches, verify site drafts and
  production, then apply bounded cleanup and recheck.

### Latest Validation Results

On 2026-12-27 the full local gate passed with 9,118 tests, 366 subtests
and 219 skips. The isolated Linux interpreter test exercised both trusted
and group-writable permissions. All required checks passed for #483 and
#489. GitHub cancelled the advisory #483 macOS 3.14 job before assignment.
The #483 squash a12b5fce1816d86627bef1bbc3620ee9c2126b82 and promotion
568406a0ac9c6b477a11099d45908cb0baf32132 have identical trees.
[Development publication](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52099242146)
verified 0.20.0.dev186 on TestPyPI.

#### Earlier validation

#### WQ-11 follow-up — OCR 1.15.3

[Hosted qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52089242243)
opened #488 against the published 1.15.1 baseline. Its contract observations
and asset digests match the local adjacent qualification against 1.15.2.
Default discovery found both patches on main and none in the draft.
Keep default inputs for routine runs. The form now explains how to select
main and discover releases. General guides refer to behavior and the
release manifest. The site links to the stable tag at build time.

The [adjacent diff](https://github.com/alibaba/open-code-review/compare/v1.15.2...v1.15.3)
leaves preview status, provider filters, exclusion priority, size and deletion
gates, rename handling, rules and reviewable extensions unchanged. Session
responses add `request_no` for concurrent viewer requests. Toolkit reads the
response tool calls and still requires independent proof for history.
Upstream viewer comparison of running sessions, Windows summary caching,
ACP, DeepSeek Harness, Pages and documentation changes require no adaptation.
The optional inclusive line overlap in the upstream GitLab example cannot
prove finding identity. Keep Toolkit's cross-push matching and readback.

Local Linux amd64 Docker qualification and the installed Darwin arm64
probes passed. Both reused 15 of 17 files after two edits and recovered
three completed files after interruption. Rule changes required a full
review. The owner selected 1.15.3 with the 1.15.0 floor. Update the
example with its wheel in WQ-06. All 36 Linux provider, cache and read
checks passed. The focused Darwin suite passed 769 tests.
[OCR #2498](https://github.com/alibaba/open-code-review/pull/2498) and
[OCR #2503](https://github.com/alibaba/open-code-review/pull/2503) are
absent from this tag. Retain the registration metadata check and the external
MCP restrictions. Revisit each capability on a released, verified binary.

2026-12-26 — WQ-25. Six local CLI scenarios passed on a disposable
copy with only the test executable admitted for the new capability.
On the synthetic ChatGPT transport, refresh and reauthorization preserved
three completed files and their findings. Preview and actual dispatch
agreed on 14 fresh files. A different issued client with the same subject,
a different host or a missing parent proof required all 17 files. A clean
repeat reused 17 files without inference. No provider credentials or real
requests were used. This does not qualify a published executable.

The separate recovery and provider suite passed 360 tests with installed
OCR 1.15.2. Inventory checks kept 1.15.0 and 1.15.1 on the legacy path.
The source gate passed 9,033 tests and 366 subtests with 218 skips and
90.98% coverage. Its only failure was the missing route for the new module.
After correcting AGENTS.md all five route tests and the instruction contract
passed. The coverage gate reused the measured source data and passed all
module thresholds. No runtime or test sources changed during this repair.

2026-12-26 — The combined local gate passed 9,017 tests and 366 subtests,
with 218 skips and 91.03% coverage. Separate OCR 1.15.2 loopback checks
covered fresh dispatch, mixed clean and marked files, exact continuation,
edited heads, invalidated dependency proof and both installed distributions.
With a visible finding after filtered review, each distribution dispatched
one file and skipped 16. All 30 installed native GitLab scenarios passed.
These checks do not qualify cross-runner reuse for CI.

2026-12-26 — WQ-23 and WQ-24. The baseline disposable GitLab CE 19.7
experiment used a local-mode adapter inside isolated jobs. A second run
reviewed one file of five. After an unrelated edit it missed the earlier
defect while a cold run still found it. The adapter compared two downloads
of one artifact, rejected another MR and a stale generation, and required a
specific parent and synthetic provider. That proves transport under those
conditions only. A Developer could download the metadata. The experiment
did not establish trusted production, CI posting or automatic approval.

The local fix binds finding presence to each completed file before filtering.
An unproven match with findings stays in the fresh selection. Exact native
resume and proven group carry keep their own validation. Direct native
posting without a CI profile previously called full cleanup for a complete
manifest with reused work. A regression observed that deletion before the
fix. The posting, freshness and approval suites passed 471 tests afterward.

At WQ-24 the target remained 0.19.2. Neither a shared local key nor a runner re-signing
downloaded state supplies producer proof. The observed job-list access is
outside the documented [job token contract](https://docs.gitlab.com/ci/jobs/ci_job_token/).
Before considering CI opt-in, demonstrate independent producer verification
and a current receipt covering the original diff and each omitted file in
the normal review and post commands. Include competing and retried jobs,
changed policy and credentials, a concurrent push, an unresolved finding
on an unchanged file, and a missing artifact. Untrusted history must give
no coverage credit. A narrowed run must preserve earlier threads and never
approve. The private local result remains ineligible for posting.

#### WQ-26 — GitLab CE qualification

On 2026-12-26, two disposable runners with different checkouts ran the
101393d wheel, OCR 1.15.2 and a synthetic HTTPS model on GitLab CE 19.7.0.
The project selected its CI file from protected main. Changes on an
unprotected source branch triggered MR pipelines despite a different CI
file in that branch. Each review job ran review and direct post together. The
fixture mounted a test bot credential. Credential delivery, draft mode
and automatic approval were outside this test.

The review and a competing job in the same pipeline both published a
synthetic inventory under the same name. The API distinguished producers
by job ID. No production code consumes these inventories. Post refused
the competing inventory, a changed receipt and a different job's result
after a push and on a same-SHA retry. Discussions and approvals matched
their pre-operation state after each refusal. CI review rejected
`--reuse` with exit 2. Every normal review completed all six files.

After only b.py changed, the original a.py discussion stayed open and
the same finding appeared again. GitLab returned the new head in
`position` without `original_position`, so the old anchor could not be
proven. After only c.py changed, the model omitted the defect. Both
discussions remained open while the new summary reported no findings.
Fresh disposable runners on that same head first reported the defect and then
omitted it. The second full post deleted the untouched inline note from
the first retry (note 9), leaving only the earlier revisions' discussions.
This replacement behavior cannot guarantee retention across retries.

#### WQ-26 — Posting follow-up

With GitLab CE 19.7.0 and OCR 1.15.2, a synthetic HTTPS model first
published a finding through the previous wheel. The initial peer omitted
the required evidence call and review refused it with exit 76. The peer
then called the real evidence tool. No admission setting was relaxed.

On fresh runners the new direct post kept note 1 when a retry missed it,
matched it once after unrelated edits, and flagged it as open after a
further miss at the new head. A different finding at the same line created
note 9. A final same-head retry completed all six files without findings.
The MR still had both original open notes, a replacement summary reporting
open findings and zero approvals. Live automatic approval was disabled.
Focused tests covered draft posting, approval refusal, fallback notes,
changed files, localization and telemetry (983 tests and 311 subtests).
These changes concern publication only.

#### WQ-26 — Producer checks after the posting fix

The test bot on CE 19.7.0 could intersect the MR pipeline list with
the default pipeline jobs list. After a successful retry, that list
contained only the replacement. With `include_retried=true` both jobs
still reported success. A lookup by the old job ID alone missed this
distinction. Use the active job list to exclude superseded attempts.

In the disposable project an administrator temporarily selected another
configuration on protected main, created a pipeline for the same MR head
and restored the original setting before execution. The control job had
no bot credential. It published a synthetic inventory. Both jobs had the
same name, ref, SHA, pipeline source and success status. Pipeline and
runner IDs differed. The inspected job and pipeline responses did not
bind either job to a configuration revision. The current project setting
therefore cannot authenticate a past producer. This control used an
administrator. The role check below narrows the actual permission needed.

On fresh runners post rejected both another job's result and a copy
with its comments removed. CI review still rejected `--reuse`. Neither
test admitted a baseline or saved model work. REQ-030 remained blocked at this stage.

#### WQ-26 — Developer boundary on GitLab CE 19.7.0

Two non-admin accounts had project roles Developer and Maintainer.
Maintainer could select the same project's review YAML on protected main.
Developer could edit both CI files in the unprotected source branch, but
the automatic MR pipeline ran the main configuration. Writing to main,
changing the CI path or variable permissions, creating a project variable
and registering a project runner returned 403. Developer could start
another MR pipeline, retry and cancel jobs. These were synthetic permission
checks with no checkout, model or bot secrets.

The test project's initial pipeline variable minimum was Developer.
The MR-only workflow refused an API pipeline. The MR pipeline endpoint
ignored the test variable. With API pipelines separately enabled,
Developer could supply it. Raising the minimum to Maintainer prevented
that override and preserved automatic MR pipelines. A protected marker
was absent in the unprotected MR job.

Developer could download ordinary artifacts. With
`artifacts:access: maintainer`, Developer received 403 and Maintainer received 200. A
declared same-pipeline dependency received the restricted test file.
On the next MR push, its job token received 403 for the restricted file
and 200 for the ordinary file by job ID. Direct artifact deletion returned
403, but erasing the Developer's own completed job returned 201 and the
file subsequently returned 404 even for Maintainer.

For this profile, trust those who control project settings, protected
configuration and runners. Start with empty history on enrollment or a
change of trust. Keep review execution independent of branch-controlled
scripts and includes. Do not require detection of a dishonest Maintainer.
Only consider non-sensitive inventory from an active successful review
job bound to this MR and its expected prior head. Never rely on author-
supplied job IDs or grant coverage for missing or unverified data.

#### WQ-26 — Minimal history across disposable runners

GitLab CE 19.7.0 ran detached MR pipelines from protected main for an
unprotected branch owned by a non-admin Developer. Each job had a fresh
runner registration, checkout and home. A test bot with Developer access
read job metadata and posted directly. The consumer downloaded the artifact
by job ID with its job token. Both jobs ran the installed review and post
commands with OCR 1.15.2 and a deterministic HTTPS peer. Only the producer
of the qualified inventory used a temporary instrumented Toolkit build.
The test fixture selected exclusions outside the CLI. No CI reuse switch
or production exporter was added.

The six files were count.py (existing finding), price.py (return value
changed from two to three), receipt.py (imports price), ticket.py (no
import), double.py and square.py. The peer read price.py through OCR when
reviewing either receipt or ticket. Both still expected two. The peer
handled every file in a batch after an initial single-file stub missed
a grouped item. Discard that initial static run.

| Selection | Fresh files | Distinct findings in current result | Coverage |
| --- | ---: | ---: | --- |
| Unchanged clean paths only | 2 | 1 | Partial |
| Also check static dependencies | 3 | 2 | Partial |
| Full control on the same head | 6 | 3 | Complete |
| Qualify before export, then check static dependencies | 4 | 3 | Partial |
| Erase the producer job's artifact and retry the same head | 6 | 3 | Complete |

The 501-byte inventory contained schema, project, MR, job, base, head and
hashes of completed paths without comments. Neither those hashes nor the
aggregate file_read count identified ticket.py as a reader. The regression
in test_local_incremental.py swaps two groups' reads with the same clean
files and counts. Their safe selections differ.

The second pair repeated the edit after a fresh baseline. Before removing
the private session, the producer called NativeDependencies.inspect,
verified terminal items and used scopes with the manifest, tool and
evidence counts, summary, store and DLP checks. Only independent singleton
groups without head reads or replay requirements could qualify. After
successful full review, passed publication filtering and post, the fixture
removed paths with findings. Three hashes remained in 365 bytes. These
hashes are enumerable by project readers. They do not conceal membership.
No code, comment text, credentials, native session or local signing key
was transferred.

The consumer required a unique successful prior MR pipeline on the sole
parent, an active successful review job, matching project, MR, job, base
and head, ancestry and the same ordinary path set. It removed changed
paths and used the existing static dependency check before passing
literal exclusions. Only double.py and square.py were skipped. After the
Developer erased the baseline, the fixture performed a full review.
Both results matched on paths, line ranges, content, existing code,
category and severity. The MR retained three open threads without
duplicates. Live automatic approval was disabled.

All narrowed receipts reported user exclusions and zero native reuse.
This confirms selection in a fixed fixture only. It does not qualify
cross-job reuse, configuration changes, hostile history, real credential
delivery or savings with a live model. REQ-030 remained blocked at this stage.

#### WQ-26 — Opt-in implementation and permission changes

The owner authorized local integration and commits for 0.20.0. Use the same
`--reuse` flag on review. Keep local history separate. Authenticate the
current private result, review settings and parent inventory separately
using the dedicated job bot credential. Match job and pipeline IDs against
GitLab independently of shared evidence. Only a full published job can
seed its direct child. Require strict posting and preserve partial coverage.
Keep default templates unchanged.

On isolated GitLab CE 19.7.0, Developer pushes triggered a pinned protected
configuration. Two disposable Linux amd64 runners installed the same wheel
at different checkout paths with OCR 1.15.2 and a synthetic model endpoint.
The full six-file review admitted three clean files. Editing one of them
left two reusable. Four fresh files included the prior finding and both
readers. The MR retained three distinct open threads. Changing the model
reran all six. Corrupting the MAC before upload also reran all six under
unchanged settings. Earlier development runs caught invocation IDs in the
settings digest and a CLI edit error, both corrected before these checks.

A restricted artifact returned HTTP 403 to a Developer before review.
All six files ran and publication succeeded. On a separate MR the same
account could read the parent during review. Reducing its role before
post revoked that access. The current job retained the original thread,
added two new findings, reported the two missing files, blocked approval
and exited nonzero. A read-only API token produced a write refusal with
unchanged prior notes. Unpublished private results expire with the job.
No real model savings, alternate storage backends or production credential
delivery were tested. Earlier CE probes and regression tests cover erased
and competing jobs and stale MR publication.


#### WQ-08 range retention and registration follow-up

On OCR 1.15.2, returning to a wider synthetic range required two fresh
files instead of three. Both skipped files retained their original run IDs.
The native reuse and limits suite passed 59 tests. Additional checks covered
legacy records, invalid indexes, interruptions and capacity. The private
Toolkit review completed three selected files with no findings. Six excluded
files received manual review.

The same active registration appeared before and after a synthetic A to B
to A switch. Keep the metadata check until OCR can bind the actual review
to a registration. Follow [upstream #2497](https://github.com/alibaba/open-code-review/issues/2497).

#### Draft checkpoint follow-up

One Toolkit review with --reuse on e558323..f02b10b completed all 11
selected files fresh and saved their history. OCR excluded 25 paths.
Both catalog findings reproduced against a synthetic HTTPS peer. Repeated
pagination headers and non-JSON numeric constants now yield unknown.
Four regression cases failed before the fix. The focused run passed 502
tests with seven Linux-only skips on macOS. Ruff and mypy passed.

#### WQ-21 catalog checks and posting behavior

Reused OCR_LLM_VALIDATE_MODEL with its false default. A synthetic TLS peer
verified catalog request counts. The focused run passed 737 tests and 47
subtests. Seven separate native checks require Linux and skipped on macOS.
The installed OCR 1.15.2 and posting checks passed 443 tests and 207 subtests
including overlapping cases. Without --include-analysis the reserved draft
and label remained intact. With it, confirmed status delivery allowed label
removal. No production GitLab writes or changes to publication authority.
The full gate remains due before promotion.

#### WQ-20 provider failure recovery

Both label cases lost guidance in installed post before the change. With OCR
1.15.2 and synthetic GitLab and provider peers, all five installed failure
cases preserved exit 1 and showed the closed reason, including draft recovery.
The focused group passed 497 tests. WQ-22 also treats incoming content as
untrusted and routes suspected vulnerabilities to private reporting.

#### WQ-19 file progress and incoming provider issues

OCR 1.15.2 with synthetic peers recorded 3 done and 14 failed on a partial
run, then 14 done and 3 reused on continuation. Creating each disposable
session directory privately fixed the missing resume sample. Local mixed
files and Analysis scenarios passed (2 tests with multiple runs), including
narrowed selection and zero fresh work. The installed GitLab mixed and
Analysis jobs ran with simulated peers in the 195-test CI, cleanup and
telemetry group. Short jobs forced a heartbeat before cleanup. Growing
sessions, malformed tails, legacy timing parity, workspace, continuation,
Analysis, limits, environment and documentation passed in the final
474-test group. Hosted checks on earlier commits do not cover WQ-19.


#### WQ-18 contribution policy and local review

Checked the contribution route for issue and PR creation. Both parsed forms
retain their required fields and private reporting guidance. Material AI
assistance has an optional field. The policy requires a synthetic reproducer
for bugs, explicit assumptions for proposals and permission before posting.
A draft can disclose pending human checks. Batch submissions require prior
scope agreement. No live submissions or automatic enforcement were added.

Reviewed the uncommitted changes locally, including new files, shared
argument handling, the study calculation and the site handoff. Clarified
preview helper contracts and removed a stale site backlog reference. The
site changes are local at 2f35ac5. The documentation and instruction checks
passed. The focused run passed 343 tests with two native cases skipped.
Repeating the affected Analysis and progress suites with the qualified
binary passed all 206 tests. The release-wide model review was not repeated.

#### WQ-17 shared Review limits

Local and GitLab commands resolve both controls once before preview, history
and dispatch. The older 0.18.4 and 0.19.1 templates expand both flags with
zero fallbacks. The 0.8.0 tool fallback was 30. Checked these argument forms
against the tagged recipes. The new example retains explicit flags for its
pinned wheel and uses an unset-only default. With an empty budget the old
shell expansion yielded explicit zero and the new one refused before review.
This check covers the limit arguments, not deployment of historical jobs.

Verified synthetic previews with checksum-checked OCR 1.15.0, 1.15.1 and
1.15.2. The 1.15.2 loopback tests confirmed that a one-token Review budget
blocked primary requests while Analysis ran separately. Equivalent flag and
environment inputs kept reuse eligible. Changing the budget on the same
revision returned reuse_settings. CLI tests captured matching native preview
and dispatch arguments in simulated GitLab jobs. Two focused runs passed
(64 and 725 tests, overlapping). Ruff, mypy, Bandit, Gitleaks and navigation
checks passed. No hosted pipeline, paid inference, push or release.


#### WQ-16 backlog decision and limit assessment

Retired BL-010, BL-012, BL-016, BL-018, BL-020 and BL-021. Only BL-025
remains conditional, limited to checking a declared, pinned stack against
independent revision and review evidence. M6 remains partly delivered.
The roadmap check rejected both a wrong item anchor and a missing row in
temporary copies. All 126 focused tests passed, including documentation,
environment, cleanup, instruction routes and review limits. Ruff passed.

**Observed behavior.** With OCR 1.15.2 and a synthetic range, local preview
read the Analysis budget of 65432 from the environment. The Review budget
was null despite OCR_MAX_TOKENS_BUDGET=12345, including with reuse enabled.
Passing the GitLab recipe's explicit flags yielded 12345. Explicit zero
yielded zero. Duplicate budgets failed preview. Preview did not report
the tool limit. Analysis forced full review with reuse enabled. Without
Analysis the clean fixture had no prior history. No model or hosted job ran.

**Approved design for 0.19.2.** Resolve the two Review options
once in the shared runner before preview, Analysis, history or dispatch.
Use one explicit native flag after `--`, then OCR_MAX_TOKENS_BUDGET or
OCR_MAX_TOOLS, then omit the flag for native defaults. Show the source and
warn on conflicting overrides, especially zero. Reject duplicate flags,
empty supplied values, negatives, malformed numbers and overflow before
spending. Preserve separate Analysis and completion controls. Review zero
removes the soft token budget. Tool zero selects the template. OCR 1.15.2
raises 1–49 to 50. Distinguish requested values from verified native effects.

Use the same canonical arguments for preview, history and execution.
Remove duplicate shell expansion in the matching GitLab recipe only once
the installed Toolkit reads both variables. Older recipes passing flags
must still work. Document the behavior change for inherited variables.
Before shipping, compare captured native arguments with preview on local
commit, range, workspace, review --local and GitLab paths. Check both flag
spellings, conflicts, absence, zero, invalid inputs with no requests, tool
boundaries on supported OCR versions and history reuse across equivalent
inputs versus changed limits. No configuration file or new backlog item.

#### WQ-15 preliminary assessment

Reviewed the titles of 250 open and closed issues, relevant issue bodies,
current contracts and synthetic controls. Absence of a reported need here
does not establish that no operator has one. WQ-16 records the subsequent
decision on the seven entries assessed here.

**Retired questions**

- **BL-026, matched experiments.** The native plan tests sent paired requests
  with and without a plan through three protocols to controlled peers, under
  ordinary and restricted budgets. This verifies which stage received the
  plan. Scripted answers cannot measure defect detection. All seven #484
  reviewers used Toolkit. No specific change, independent acceptance set
  and decision threshold currently require another experiment. Keep this
  method in the guide and apply it to a concrete change when warranted.
- **BL-027, cost per defect.** Rendered two inline notes and passed them
  through the real observation reader and feedback aggregation with synthetic
  positive votes. A paraphrase of a duplicate charge and a different currency
  error produced identical retained observations when paired with the original
  charge warning. Both cases counted two confirmed comments. Exact repetition
  set the repeat flag but still counted two votes on two notes. With $2 of
  spend the first pair implies $2 per distinct defect and the second $1.
  Neither result follows from these rows. The finding projection lacks a run
  or defect ID. A summary run marker alone cannot attribute a note. Even
  perfect attribution would leave verification and deduplication to people.
  Use the existing priced-result totals and report rating coverage separately.
- **BL-028, misses and authorship.** A synthetic complete zero-finding
  publication qualified for private sampling. Adding an exclusion removed
  eligibility. Holding the publication fixed while substituting addition for
  multiplication changed an independent arithmetic test from pass to fail,
  with no change to the sample decision. This tests the information boundary,
  not model behavior. In the second contributed change three complete reports
  had no visible detections among eight later-confirmed defects. Filtering
  limits attribution. The MR account cannot establish model authorship.
  Use independently verified regression cases for a specific risk. A causal
  comparison needs multiple authors and reviewers crossed on matched changes.
- **BL-029, overlap.** Ran the actual upstream v1.15.2 Go Compare function
  on five synthetic pairs, with unchanged paths and no manifest. Rewording
  a finding with the same snippet and category matched. Changing both cause
  and anchor separated the pair. Two independent problems on charge(order)
  matched incorrectly. Expanding the snippet or changing category split
  the same problem into resolved and new. These deliberately adversarial
  examples establish failure modes, not an accuracy estimate. Toolkit's
  posting fingerprint also splits paraphrases. Native comparison can suggest
  candidates for inspection. It cannot certify fixes, distinct causes or
  independent reviewer value. The bounds in #484 rely on adjudicated counts.

**Review of the seven existing entries**

| Item | Current option and evidence | Missing evidence and recommendation |
| --- | --- | --- |
| BL-010 | Actions fixtures exercise changed pins, unchanged peers, unsupported input and MCP readback. The delivered slice has a reusable test method. | No specific missing fact with a supported source and consumer was identified. Retire the umbrella task. Keep the extension criteria in the collector guide. |
| BL-012 | The registry accepts operator-supplied bearer credentials and headers. TLS, gateway and mixed SDK controls exercise the existing boundary. | No named upstream requires managed interactive authorization. Callback ownership, refresh and revocation remain untested. Retire until a real integration demonstrates why existing credentials fail. |
| BL-021 | Local range review already works on Git commits. GitLab CI and discussion tests exercise revision checks and publication assumptions specific to that host. | No named second host with required write permissions, representative payloads and an unmet workflow. A local diff cannot validate discussion parity. Retire the generic adapter proposal. |
| BL-025 | Issue #265 identifies a real distinction between a stack and a single MR. A three-commit preview selected service and temporary files in the parent, caller only in the child with one deletion, and service plus caller from base to tip. | Retain only the narrow question of verifying a declared nested stack against pinned MR heads and reporting omitted layers. Test stale heads, reordered parents and sibling branches. Local range already covers the net delta. No automatic discovery, synthetic merges or posting is justified. |
| BL-020 | With effort high and OCR_MAX_TOKENS_BUDGET=12345, local preview showed high and an unknown budget. Passing the explicit native flag showed 12345. The GitLab example performs that expansion, as documented. | A difference in input ownership is reproducible. No evidence that a new file format solves it better than current explicit settings. Retire the schema proposal. First establish actual operator confusion before adding diagnostics. |
| BL-016 | API settings and native ChatGPT selection already accept direct model settings with different validation rules. Checked selection and rejected caller overrides. | No recurring named combination was shown to reduce errors or operator effort. An alias alone changes no requests or rates. Retire the profile proposal. |
| BL-018 | The existing offline comparison normalizes workload within a model. #484 contains a lower priced complete run with three defects versus 28 for another 30 cents. | The same input size can hide very different risks. Historical runs lack the other model's outcome on the same change. Without paired, held-out results, an explicit objective and acceptable serious misses, routing cannot demonstrate safe savings. Retire independently of profile support. |

BL-025 merits preliminary investigation only for a supplied, immutable chain.
Git ancestry checks accepted the ordered chain and rejected reversed and
sibling tips. They also accepted a skipped layer and duplicate head. A count
of commits cannot substitute for an expected list of MRs. Compare the explicit
list, unique identities and pinned heads with observed per-layer ranges,
then verify freshness again. Without an independent list, claim only coverage
of the declared set. A person can check ancestry and run several ranges now.
The potential gain is catching omitted or replaced layers in that process.
No live forge or time saving was verified. The broad design does not pass as a unit.

Focused checks passed in two groups of 185 and 52. The initially skipped
mixed SDK case passed separately with an isolated v1 peer. No paid models,
private OCR sessions, external writes or changes to the site were involved.

WQ-14 checked the seven retained items against the roadmap. The open issues
identified no specific Toolkit decision requiring a paired trial. The intake
route and instruction contract passed along with 50 focused tests. The
study and companion site files were unchanged.

WQ-13 verified that issue triage, feature proposals, release scope and the
backlog route to the feasibility check. The instruction contract and 50
route and operations tests passed. The assessment found that
attribution, reference coverage and defect matching need independent proof
and a demonstrated improvement over manual work.

WQ-12 reproduced seven and eight shared defects with two synthetic assignments
matching the seven category rows, exclusive counts and serious findings.
Repricing the published usage gave $1.8528. The 20 and 21 additional defects
both yield about $0.09 each. Checked the collection, aggregation, pricing
and private assessment boundaries for BL-027 through BL-029. No model runs.

With a synthetic store and
OCR 1.15.1, unchanged registration reused both files. Identical and different
replacements during review warned and skipped both writes. Replacement after
saving invalidated reuse on the next preview. Focused checks passed.

2026-12-25: WQ-11 completed #485 qualification for 1.15.2.
Compared v1.15.1 and v1.15.2. The worker budget recheck preserves partial
findings. SDK retry defaults, ChatGPT authentication, file selection,
exclusions and all three Analysis plan protocols remain compatible.
The hosted qualification passed. Linux amd64 passed all 36 provider, cache and read checks with the
installed package and final registry. The verified Darwin arm64 executable
replaced 1.15.1 and passed preflight, recovery and preview checks.
551 focused tests passed on macOS. One historical control ends at 1.15.0.

Earlier draft reconciliation covered the first 14 requirements and their companion site
work. Added missing contracts to changed definitions. All 155 changed Python
functions and classes have docstrings. Passed 1042 focused tests with the
qualified OCR 1.15.1 and nine additional loopback cases through native JSON,
GitLab note rendering, readback and pricing. No live model call was needed.
The full release gate remains due before promotion.

WQ-10 passed 503 tests including nine native cases and installed wheel and
rebuilt sdist checks. Offline demo reports passed 15 browser configurations.
After refining negative sub-cent formatting, 97 focused tests passed, including
three premium cases. Six runs from #484 priced at $59.19 versus $25.22
using reported reads. The difference is a rate comparison on identical usage.

Loopback OCR 1.15.1 preserved 4096 input and 503 output on all three protocols.
Anthropic input included 1800 reads and 248 writes. Missing and zero cache
counts produced the same absent fields. Keep native normalization unchanged.
Compare priced reviews reporting reads or writes against their own full input
price, disclose separate counter coverage and preserve negative differences.

Reconciled the historical M0–M8 definitions against the release index,
current implementation and the backlog at the time. Compared
whole-run spend, unique defects and review workload for three audiences.

2026-12-25: #484 assigned to milestone 44. Checked the seven category sums,
leave-one-out totals and local CLI against the contributed report and current
parser. The 45 documentation tests passed. No independent model trial ran.

2026-12-25: Draft follow-up checks covered 402 passing cases. Of 25 optional
native cases skipped in that run, eight targeted continuation, reuse and
Analysis cases passed separately with verified OCR 1.15.1. The other 17
were not rerun. Updated Hypothesis and rpds-py within the lock constraints.
The ten Toolkit Action pins still matched upstream stable releases.

2026-12-25: WQ-07 guide, README and companion site prepared locally. Checked
navigation, workspace options and the strict site build at 1440 and 375 px.
Publish the guide before the companion landing.
The fresh branch command is covered by CLI parsing tests. All 60 focused
documentation and environment checks passed. Site command highlighting,
clipboard and saved theme checks passed locally.

2026-12-24: The aggregate check at 4cf2d80 ran 9,120 cases (8,913 passed,
202 skipped, five failed) and measured 91.01% coverage. The five failures
were old expectations for the runtime receipt and the cost total's HTML.
Updated those tests, reran 22 focused cases with coverage appended from the
unchanged runtime tree, and passed all boundary coverage thresholds.
The installed GitLab pipeline confirmed actual instruction, context and
tool reply sizes through publication. The instruction contract and route
tests passed, and the changed Python declarations have docstrings.

2026-12-24: Ran the one final Toolkit self-review with maximum token budget
disabled on 1575d32..9110f4e. Toolkit 0.19.1 with qualified OCR 1.15.1
completed all 76 selected paths with no tool failures or warnings and DLP
admission passed. Triaged 30 observations. Applied confirmed corrections
to runtime receipt compatibility and byte accounting, historical trace
recovery, filtered coverage bounds and counts, continuation and history
rendering, contact context and offline charts. The installed mixed selection
fixture intentionally includes a supported Python change and an unsupported
extension. Preserve that scenario and assert its native completed count.
The fixes use focused regression and installed checks. The final model
review runs once under the owner's instruction.

2026-12-24: The final report and dependency candidate passed 172 focused
tests on the refreshed lock, including both installed package forms and CI
workflow contracts. Chrome passed the wheel report checks in English and
Russian at 375, 1024 and 1440 px, with named and anonymous data. Additional
priced and rated fixtures checked plotted counts, spend totals and scale.
The synthetic demo also passed navigation, assessment and print at five
widths across three report variants.

2026-12-24: Verified the tag and commit of all ten external Actions against
their official repositories. Updated ten locked packages within current
constraints and checked that the registry shows no remaining updates.
Updated uv to 0.13.17 across hosted jobs and the local dependency audit with
official SHA-256 digests for every selected platform. The audit passed.
Defer uv 0.14 because it changes cache and TLS defaults.

2026-12-24: The telemetry collection and metrics stage passed 984 scoped
tests, including collection, refresh and report generation from the wheel and
rebuilt sdist. Verified UTF-8 reply counts independently of action receipts,
version note readback, provenance of historical versions, equal and doubled
synthetic token cohorts, sparse cohorts and a common cache-free price basis.
Ruff and mypy passed. The candidate corrects the draft job's mypy failure
in the filtered coverage path.

2026-12-24: The diagnostics stage passed 715 scoped tests with 18 optional
native skips, followed by 106 focused assertions. The installed mixed
selection and native read-miss controls passed on OCR 1.15.0 and 1.15.1.
The controlled GitLab posting flow retained verified unfinished paths through
filtering and rejected an injected path outside selection. The publication
remained filtered and could not approve. Reuse now explains the missing proof
without changing eligibility.

2026-12-24: The owner included the supplied network benchmark DLP case in this
release. The stable audit found four phone rejections in five synthetic units.
The changed toolkit audit completed the same five units with no rejections.
The owner asked for a general interpretation. Qualify an elapsed interval
with complete units and two typed measurements regardless of the emitting
command or optional row identifier. Preserve explicit contact labels.

2026-12-24: Approved scope and draft #483 confirmed. In #478 the original
sentence is ambiguous even with authentic source text. The narrower change
documents publishable wording and tests both sinks and the real projection,
including an independently verified source excerpt. 510 focused tests passed.
This does not fulfill the issue's original request to admit the ambiguous
shape. Keep the issue open unless the owner accepts the revised disposition.
The installed Toolkit 0.19.1 with OCR 1.15.1 reviewed the five changed
paths in 2d6afdf. With explicit include rules, all five were selected and
completed, zero findings, zero failed tool calls, and DLP admission passed.

2026-12-24: Reconciled all six milestone issues with the active code paths.
The synthetic #478 count is rejected in both English and Russian in both
sinks. The punctuation control passes and the credential-shaped control is
still rejected. The #477 synthetic pair renders two identical warnings with
literal newline escapes, and the parser derives warning counts from visible
lines. Checked branch lineage and found no product changes in the plan branch.

2026-12-24: Milestone 44 contains exactly #477–#482, all open. Installed the
qualified OCR 1.15.1 arm64 asset at `/opt/homebrew/bin/ocr`. Its SHA-256
matched upstream and the stable manifest. Signature verification, native
preview of one selected synthetic file and the macOS launch contract test
passed. The launch test covers execution or safe refusal according to host
enforcement. Moved the replaced OCR 1.15.0 backup, two stale 1.15.0 downloads
and an unused 1.14.13 binary to Trash. Historical evidence files remain.

2026-12-24: #481 and #482 have installed synthetic reproductions on OCR 1.15.0.
The #451 follow-up reproduced with eight synthetic cases and 12 focused tests.
The scope and attribution failures report the same history reason today.
No new upstream OCR patch and no active competing release PR at intake.

#### WQ-27 — Installation identity and test isolation

On OCR 1.15.2, moving an installed review to another environment previously
assigned 17/17 files again. The direct wheel and the independent wheel built
from sdist now agree on two fresh files after an edit. OCR requested those
two files. Changing a module in a private copy restored 17/17 in preview.
Two independent uvx installations also produced matching package digests.
Synthetic checkpoints retained the original account and argument boundaries.

The test build had been writing its synthetic version into the working CLI.
Moving assembly to a temporary source tree preserved the generated version
file across both builds. A prior history created under that synthetic version
cannot establish compatibility with the actual development build. Do not
force a match. GitLab already ignores the built-in server path and binds
job IDs separately. A regression checks different job paths, IDs and heads
against changed version, model and rules. Existing native exclusions still
prevent GitLab seeding and narrowing. No change to that trust boundary.

#### WQ-27 — Cross-version experiment and decision

Keep exact Toolkit version checks in 0.20.0. The isolated prototype relaxed
only file skips within a stable minor series. It compared installed content
after normalizing generated version literals, wheel metadata paths, the
version header and the README body. Group carry and interrupted reviews
kept their original checks.

Two independent synthetic wheels with different patch numbers and READMEs
ran with OCR 1.15.2 and a loopback model. After one edit, local review
assigned 2 of 17 files, including the file with a withheld finding. On
GitLab CE 19.7.0 two isolated shell environments took real MR jobs through
the runner API. Review and post assigned 2 of 6 files on the child and
left one open thread. Adding the finding file to the uploaded clean list
without a valid signature forced all 6 files to run on another MR.

Changing the DLP module, dependency tracking, review execution, report
rendering, catalog bytes or generated version source restored full selection
in local preview and GitLab review. A third wheel changing one coverage
label also changed both identities. Even a publication-only numeric fix
changed admission of a synthetic measurement in a replay argument. The
stored clean flag cannot establish which earlier decisions would change.

Every same-series patch transition since file reuse shipped (0.18.2 to
0.18.3, 0.18.3 to 0.18.4 and 0.19.0 to 0.19.1) changed runtime code.
The prototype would have saved no reviews across those upgrades. Do not
ship extra installation scanning or exempt entire reporting or DLP modules.

### Risks And Recovery

Re-review can cost more and can miss a previous finding. Never infer
resolution from omission. Reject unsupported state and keep CI reuse off
when producer identity or current coverage cannot be established.

#477 crosses DLP and historical telemetry readers. Prefer a separately
validated diagnostic projection and keep global or unproven loss conservative.
#478 can weaken detection if accepted by shape alone. Keep existing admission
until the proposed proof and adverse cases pass. #479 depends on validated
metrics, and #480's comparisons can be biased by sparse or nonoverlapping
cohorts. Mark unavailable results explicitly. Revalidate exact refs before
protected writes. Resume failed cleanup or site rollout without republishing.

### Earlier delivery checkpoints

The owner approved full delivery with OCR 1.15.3. Both draft suites passed.
Issue #478 was declined with guidance and is outside receipt tracking.
Verify protected CI on #483 after isolating the installed test interpreter.
On Linux a group-writable Python reproduced the full 17-file review.
The private copy admitted reuse with two fresh files and the negative
control restored the full review. Keep the published example paired with
its existing wheel until the release PR. Revisit OCR #2498 and #2503 independently
at the next intake using the [recorded procedure](../../../development.md#rechecking-ocr-registration-and-resume).
Neither blocks 0.20.0. The full local gate passed 9,118 tests and 366
subtests with 219 skips and 90.83% coverage. The site passed a clean
installation, audit, Astro check, four tests and a strict build. The
release-specific compatibility link and GitLab disclosure were checked
at 375 and 1440 px.

#### Earlier draft checkpoints

Toolkit self-review of b545b0b..f432719 with `--reuse` reviewed six of six
selected files fresh. Reviewed the excluded HTTPS tests separately. Both
findings reproduced before correction. An unread relay buffer blocked
shutdown, and serial session deletion prevented overlapping retry delays.
After correction, two HTTPS sessions each requested 20 seconds of delay
and completed both retries in 20.02 seconds total. The blocked relay
test verified session deletion before the reader disconnected.

WQ-26 cleanup follow-up completed for 0.20.0. Retry an empty session DELETE once
after a fully read 429 or 503 with a valid Retry-After within the remaining
deadline. Without a hint, retry only 503. Keep the same
endpoint, session, credentials and total budgets. Require 200 or 204
on retry. On GitLab CE 19.7.0 two disposable Runner 19.7.0 containers
reviewed the same MR revision with OCR 1.15.2 and synthetic HTTPS peers.
Both recovered from 503 followed by 204, each with a single model review
and one external tool call. Direct posting retained the original open
discussion by ID and added one new inline finding. DLP withheld the
copied external text on both runs. Neither job approved the MR.

A second pair of disposable runners verified Retry-After with the installed
wheel. The first received 429 with a two-second delay. The second received
503 with an HTTP date. Each retry arrived 7 ms after the requested time
and received 204. Both jobs completed on the same revision, with one
external call per review, no duplicate discussions and no approval.

Do not ship the separate recovery artifact. After two 503 responses an
isolated prototype projected synthetic findings through DLP, omitted the
external marker and saved one note without a valid receipt. Developer
download returned 403 and Maintainer download succeeded. A dependent
job still read the note through `needs` despite `artifacts:access: maintainer`.
Posting rejected the file and preserved the original discussion. The
access restriction alone cannot guarantee a private recovery channel.

Toolkit self-review of d3029b8..b545b0b with `--reuse` completed all nine
selected files fresh. Reviewed the five excluded test files separately.
Two TLS regressions reproduced both findings before the fix and passed
afterwards. Disconnect the active relay before waiting for listener shutdown.
Bound each session DELETE to 30 seconds including the response body.
Unverified deletion still blocks publication.

WQ-26 external MCP experiment completed. For 0.20.0, local `--reuse`
with external MCP stops before inference. GitLab performs a full review.
[OCR #2500](https://github.com/alibaba/open-code-review/issues/2500)
proposes preserving review groups on retries of the same revisions.
That alone cannot establish independence across pushes.

On a fixed synthetic range, OCR 1.15.2 and a scripted model reviewed four
files separately. Excluding one file with no findings or external calls
put the other three in one conversation. A comment on `prior.py` then
reflected a tool reply for `example.py`. Restoring all four files restored
the original separation. This tested `--exclude`. Native preview reports
selection but cannot predict the final groups. Even when reducing five
files to four, two valid grouping policies gave different results.

The real gateway also changed publication and second-server admission
after a first-server reply. One native comment call produced two findings.
A cross-group batch correctly invalidated attribution. In synthetic traces
equal call counts did not establish equality of requested and executed
paths. A safe skip needs a verified partition before dispatch, complete
per-group tool and finding attribution, and no reuse of run-wide context.

Verified the production 300-second deadline on local GitLab CE 19.7.0
with two disposable GitLab Runner 19.7.0 containers, the working-tree wheel,
OCR 1.15.2 and synthetic HTTPS model and MCP services. The control job
published one finding. A manual retry on the same MR head finished review
in 310 seconds. The gateway deleted its session before the model submitted
findings. Post retained the open discussion, added one new inline finding
and withheld the protected text again. The MR summary parsed as degraded.
The receipt recorded verified cleanup and an independent MCP approval
blocker alongside the DLP blocker. Neither job approved the MR.

WQ-26 federation prototype on GitLab CE 19.7.0 and OCR 1.15.2. Two runner
registrations used the jobs API, disposable checkouts and real artifacts.
An isolated prototype bound the HTTPS registry and credential digest to the
existing private scope and checked gateway counts against native tool calls.
With a scripted model, the second run reviewed four of six files after an edit.
Both external searches (zero and one hit) ran again. Changing a tool
description restored 6/6. The open discussion survived without a duplicate.

In the prototype, an external call disqualified its group from reuse. Requiring that same
qualification to attribute a withheld finding initially lost the whole
inventory. In a separate singleton probe, matching one observed comment
call per finding owner to the original paths allowed attribution only.
Two copied passages stayed withheld, including one in a different group.
The next runner repeated 5/7 files and kept one open discussion. No
external result or finding text crossed jobs in the history.

Publication checks use material from the whole run. In fresh
synthetic model runs a normalized 24-character overlap with the manual
blocked one finding while a paraphrase passed. Earlier omitted wording
was unavailable.

WQ-26 follow-up verified on isolated GitLab CE 19.7.0. Two registered
runners took real MR jobs through the runner API. Each job used a fresh
container, a synthetic model and OCR 1.15.2. With 6310844, a full retry
missed an open finding, signed its path as clean and skipped it after
the next push. Post now removes current open paths before signing and
withholds export when a current finding lacks a reliable position.

With the fix, the parent exported three clean files out of six. After
one edit the child reviewed the changed file and all three open paths.
Two independent files were skipped. Deleting the parent artifact on the
original build and injecting HTTP 403 at the test proxy on the fixed
build both preserved fresh findings and failed post. A simultaneous
summary refusal failed even with non-strict post. A 403 before selection
restored all six files. All four distinct threads stayed open with their
original IDs, and the new artifact contained only the two clean paths.

The Toolkit-only checkpoint included WQ-23 through WQ-28. GitLab reuse
remained off by default.

Toolkit self-review with `--reuse` from d584d8b to 5ce83a4 covered all
33 selected files across 21 commits. No prior history matched. OCR excluded
56 paths. The seven corrections cover distinct inline roots, mixed fallback
batches, the combined binary and open status, partial handoffs, lost parent
evidence on posting errors, staged OCR and stale Python bytecode. The CE
experiments above predate these corrections. Regression tests exercise
these cases locally. The follow-up above covers live CE posting and
history. Production rollout remains pending.

WQ-25 and WQ-26 are complete locally. The CE permission-loss and successful
retry summaries each reported four completions and two exclusions. Offline
telemetry separated the two verified skips from the two unverified skips,
with zero native reuse. The retry preserved three open threads. Only
observed narrowed summaries count. Full fallback frequency and cost savings
remain unknown. Shared limits and progress retain their existing preview
and job-log surfaces. Private local account state stays out of GitLab.
Reconcile branch, milestone, draft and release metadata before promotion.

WQ-12 through WQ-18 reached drafts #483 and site #20. WQ-19 through WQ-22
and their review corrections are part of the Toolkit draft checkpoint.
Resume WQ-06 after draft #483 approval. Verify the guide
anchor on main before the site goes live. Run a fresh full gate before
promotion. Advance the GitLab example with its matching wheel in WQ-06.

Then proceed with protected delivery, website verification and release cleanup.

### Resume Point

No in-scope work remains. See Post-Close Delivery for external verification.

### Plan Fidelity Check

The approved scope includes experimental GitLab reuse, off by default.
OCR 1.15.3 is recommended and the minimum remains 1.15.0. Recheck upstream
#2498 and #2503 independently using the [qualification procedure](../../../development.md#rechecking-ocr-registration-and-resume).

### Reconciliation Check

Milestone 44 includes merged #483 and declined #478. The receipt tracks
#477, #479–#482 and #484–#488. The GitLab example pairs the release
wheel with the qualified Linux digest.

### Closure Gate

- [x] Repository review and development distribution verification complete. This archive records the prepublication handoff for 0.20.0.

### Post-Close Delivery

Required outside the closed repository plan are the focused release checks,
signed PR and protected checks, stable TestPyPI and PyPI publication, tag,
provenance, installation, immutable receipt readback, issue and milestone
closure, leased dev alignment and restored protection. Verify the website
notification, merge site #20 and check production links and layouts.
Verify cleanup of merged branches, temporary files and eligible Actions
artifacts while preserving release evidence.

### Handoff Notes

No in-scope work remains. External receipts are tracked separately under Post-Close Delivery.

## Recently Completed

- [x] 2026-12-23: Completed Toolkit 0.19.1 — GitLab review freshness and telemetry; [full archived plan](2026-12-23-toolkit-0-19-1-gitlab-review-freshness-and-telemetry.md).
- [x] 2026-12-23: Completed Recover stable authorization after duplicate checks.
- [x] 2026-12-23: Completed Toolkit 0.19.0 — OCR compatibility, telemetry, local workload and Actions evidence; [full archived plan](2026-12-23-toolkit-0-19-0-ocr-compatibility-telemetry-local-workload-and-actions-evidence.md).
- [x] 2026-12-20: Completed Align dev after owner-requested maintenance.
- [x] 2026-12-20: Completed Verified CI reuse across protected PRs.
- [x] 2026-12-20: Completed Toolkit 0.18.4 — Review limits, cost warnings and reliable local history; [full archived plan](2026-12-20-toolkit-0-18-4-review-limits-cost-warnings-and-reliable-local-history.md).
- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
