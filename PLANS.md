# Execution Plans

plan_schema_version: 2

## Active Plan: Toolkit 0.19.2 — review diagnostics and telemetry

Status: active
Owner: root
Last Updated: 2026-12-25
Release classification: release-required
Target release: 0.19.2

### Goal

Explain what OCR reviewed, excluded or left unfinished. Preserve usable diagnostics
through publication filtering. Make telemetry easier to read and compare across versions.

### Plan Origin

direct_execution

### Requested Scope

Include a second opinion on agent-written code as the central message of
the README, practical guide and companion landing. Keep the experiment in BL-026.

Reconcile all open issues for 0.19.2 and put them in the matching milestone.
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
| REQ-011 | Lead with a second opinion on AI-assisted changes in the guide, README and companion site. Park the comparison in BL-026. | WQ-07 | done |
| REQ-012 | Verify the original registration before saving local recovery state and warn on changes or failed verification. | WQ-08 | done |
| REQ-013 | Explain model selection using the reported case in #484, with limits and a repeatable local recipe. | WQ-09 | done |
| REQ-014 | Verify OCR cache counters, compare matched review costs and coverage, extend #484 and coordinate site navigation. | WQ-10 | done |
| REQ-015 | Qualify OCR 1.15.2 as recommended in #485, preserve minimum 1.15.0 and replace the local 1.15.1 executable. | WQ-11 | done |
| REQ-008 | Deliver through protected PRs, stable publication, site checks and verified cleanup. | WQ-06 | pending |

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

Open issues #477–#482, #484 and #485, related #445, #447 and #451, the v0.19.1 immutable tag,
the compatibility manifest, docs/release.md, docs/local.md, docs/security.md,
docs/review-decision-flow.md and docs/telemetry.md. See the [hosted qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/51817289921) and [OCR changes](https://github.com/alibaba/open-code-review/compare/v1.15.1...v1.15.2).

### User Decisions And Answers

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
in v0.19.1. Stable and proposed rejected_before are both 1.15.0, so 0.19.2
is a patch release. Local cleanup process commit e6c2951 remains on its own
branch. Bring it into the delivery after approval or verify it has landed.

### Current Work Queue

- WQ-01 `done` — REQ-001 confirm live refs and issues, assign milestone 44 and update the local OCR.
- WQ-02 `done` — REQ-005 and REQ-009 verified publishable test-count wording and corrected the network benchmark interval. Ambiguous credential input remains denied and the #478 admission request remains open. Toolkit self-review passed on the original stage. The aggregate review included the measurement change.
- WQ-03 `done` — REQ-002, REQ-003 and REQ-004 verified local completion, warning counts, filtered coverage display and read diagnostics.
- WQ-04 `done` — REQ-006 record verified version and byte counts, recover attributable historical versions, and compute normalized estimates and common-basis prices.
- WQ-05 `done` — REQ-007 and REQ-010 verified offline charts and dependency pins. Completed the single final Toolkit self-review and checked the corrected draft.
- WQ-07 `done` — REQ-011 prepare the guide and companion site for separate draft review. No experiment.
- WQ-08 `done` — REQ-012 protect history and checkpoint updates after report delivery.
- WQ-09 `done` — REQ-013 document #484 and link the case from the README and companion site.
- WQ-10 `done` — REQ-014 verified native usage and delivered local cache comparisons, #484 estimates and companion llms.txt.
- WQ-11 `done` — REQ-015 qualified OCR 1.15.2, verified the unchanged floor and replaced the local executable.
- WQ-06 `pending` — REQ-008 run protected delivery and verify cleanup, site and receipts.

### Locked Decisions

The owner requested OCR 1.15.2 as the recommendation without changing the
1.15.0 minimum. Retain all supported patch evidence. Keep the GitLab example
paired with its published wheel until the release PR. Native ChatGPT login
already works. Leave host delegation to upstream OCR.

Keep OCR prompt construction, scheduling and read policy upstream. Reuse the
existing pricing path. Distinguish missing counters from measured zero and
compare the same usage at catalog rates. Update draft #483 only. Stable promotion needs separate approval.

BL-026 stays parked for a specific Toolkit decision that needs matched runs.
The case study already supports model selection guidance. Omit project stack
and implementation language from the study and landing page.

Treat #484 as a contributed case study with a pooled reference set. Separate
comment accuracy, defect discovery and coverage. Do not infer causation or
run the independent BL-026 experiment.

Lead with a separate review of Git changes. Reuse the payment retry illustration
to explain a missed assumption, a concrete test and human verification. Model
choice is optional. Recommend another model for high-risk changes without promising independence. Keep new benchmark runs
out of this release and require a separate owner request.

For the local 0.19.2 follow-up, bind recovery and incremental history to the
same initial native registration metadata. Recheck it after report delivery,
before any history update. On change or failed verification, preserve the
report, skip final history writes and explain the outcome on stderr.
Keep the pre-delivery eligibility count separate from write confirmation.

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

Draft reconciliation covered all 14 requirements and their companion site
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
current implementation and eight remaining backlog entries. Compared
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
BL-026 remains parked. Publish the guide before the companion landing.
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

### Risks And Recovery

#477 crosses DLP and historical telemetry readers. Prefer a separately
validated diagnostic projection and keep global or unproven loss conservative.
#478 can weaken detection if accepted by shape alone. Keep existing admission
until the proposed proof and adverse cases pass. #479 depends on validated
metrics, and #480's comparisons can be biased by sparse or nonoverlapping
cohorts. Mark unavailable results explicitly. Revalidate exact refs before
protected writes. Resume failed cleanup or site rollout without republishing.

### Resume Point

The owner authorized updating both drafts after a range and style review.
Keep both in draft. With a synthetic store and
OCR 1.15.1, unchanged registration reused both files. Identical and different
replacements during review warned and skipped both writes. Replacement after
saving invalidated reuse on the next preview. Focused checks passed.
Run a fresh full gate before promotion. Earlier aggregate coverage and the
single final model review predate the follow-up.

2026-12-25: WQ-11 completed #485 qualification for 1.15.2.
Compared v1.15.1 and v1.15.2. The worker budget recheck preserves partial
findings. SDK retry defaults, ChatGPT authentication, file selection,
exclusions and all three Analysis plan protocols remain compatible.
The hosted qualification
passed. Linux amd64 passed all 36 provider, cache and read checks with the
installed package and final registry. The verified Darwin arm64 executable
replaced 1.15.1 and passed preflight, recovery and preview checks.
551 focused tests passed on macOS. One historical control ends at 1.15.0.
Advance the GitLab example with the matching release wheel in WQ-06.

WQ-06 after draft #483 is accepted for promotion, proceed with protected
delivery, website verification and release cleanup.

### Plan Fidelity Check

Each open issue has a requirement and acceptance checks. The queue follows
the owner priority 2 → 1 → 3. The #478 stage and the complete draft have
separate toolkit self-reviews. Local installation, full delivery, site
rollout and cleanup have explicit steps.

### Reconciliation Check

Milestone 44 contains #477–#482, #484 and #485. Draft #483 targets dev from the checked
release branch and carries the same milestone. Keep the cleanup-only commit
separate until delivery.

### Closure Gate

Archive in the signed release PR after source gates and development package proof.
Keep external release, website and cleanup outcomes pending until observed.

### Post-Close Delivery

Verify stable registry artifacts, immutable receipt, issue closure and restored
branch protection. Complete website rollout and verify release cleanup.

### Handoff Notes

Keep #483 in draft with WQ-10
and the companion site PR. Stable release, site rollout and cleanup are
delivery steps in WQ-06.

## Recently Completed

- [x] 2026-12-23: Completed Toolkit 0.19.1 — GitLab review freshness and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-23-toolkit-0-19-1-gitlab-review-freshness-and-telemetry.md).
- [x] 2026-12-23: Completed Recover stable authorization after duplicate checks.
- [x] 2026-12-23: Completed Toolkit 0.19.0 — OCR compatibility, telemetry, local workload and Actions evidence; [full archived plan](docs/engineering/execution_history/plans/2026-12-23-toolkit-0-19-0-ocr-compatibility-telemetry-local-workload-and-actions-evidence.md).
- [x] 2026-12-20: Completed Align dev after owner-requested maintenance.
- [x] 2026-12-20: Completed Verified CI reuse across protected PRs.
- [x] 2026-12-20: Completed Toolkit 0.18.4 — Review limits, cost warnings and reliable local history; [full archived plan](docs/engineering/execution_history/plans/2026-12-20-toolkit-0-18-4-review-limits-cost-warnings-and-reliable-local-history.md).
- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
- [x] 2026-12-17: Completed Toolkit 0.18.2 — MCP publication, Actions history and AI review analytics; [full archived plan](docs/engineering/execution_history/plans/2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md).
