# Execution Plans

## Active Plan: Toolkit 0.18.0 — local review and impact analysis

plan_schema_version: 2
Status: done
Last Updated: 2026-12-14
Release classification: release-required
Target release: 0.18.0

### Goal

Review a developer's uncommitted changes safely, explain when a deeper
investigation is worth its cost and publish one readable Analysis report per
reviewed GitLab revision. Keep a single review engine and a short local CLI.

### Plan Origin

plan_mode_approved

### Requested Scope

The [0.18.0 design and acceptance plan](../../../engineering/workspace-analysis-plan.md)
defines the user journeys, execution boundaries, comparison matrix and delivery
criteria for this queue. Keep the planning draft separate from implementation.
Replay only #415 onto the published 0.17.1 base. Retain the immutable
release history, GitLab pins and the isolated attribute checks from #418.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-101 | Review the design, restore report emoji and refresh the root README and guides | WQ-01 | done |
| REQ-102 | Integrate the staged work on the published, aligned base | WQ-02 | done |
| REQ-103 | Demonstrate actual Analysis under isolated Git and measure incremental cost | WQ-03 | done |
| REQ-104 | Provide short local commands, private outputs and a single reuse switch | WQ-04 | done |
| REQ-105 | Freeze and prove the same working contents throughout review | WQ-05 | done |
| REQ-106 | Explain impact, qualify automation and compare explicitly supplied plans | WQ-06 | done |
| REQ-107 | Consume a GitLab request once and recover delivery without duplicate spend | WQ-07 | done |
| REQ-108 | Deliver the same separate, collapsible report for both GitLab triggers | WQ-08 | done |
| REQ-109 | Verify installed behavior, migration guidance and release readiness | WQ-09 | done |
| REQ-110 | Prepare the signed release PR and the final site handoff | WQ-10 | done |
| REQ-111 | Require OCR 1.14.12 or newer and qualify plan comparison on each candidate | WQ-11 | done |
| REQ-112 | Explain failed local Analysis safely and verify a bounded real run | WQ-12 | done |
| REQ-113 | Explain partial Analysis and repeat the isolated measurement after commit | WQ-13 | done |
| REQ-114 | Assess new upstream OCR releases before feature review and qualify compatible patches | WQ-14 | done |

### Explicit Non-Goals

No product changes in the hotfix, index-only review, live workspace fallback,
workspace posting, classifier model, new CI variables, second review job or
automatic spending by default. No site work during feature development.

### Constraints

Preserve immutable commit/range review, independent policy authority, bounded
reads and writes, DLP, provider identity, current-job publication proof and
approval semantics. Protect operator data and credentials. Do not publish
private fixtures. Keep unrelated release work and historical evidence intact.

### Inputs And Sources

- [Issue #415](https://github.com/xeonvs/open-code-review-toolkit/issues/415),
  [planning PR #416](https://github.com/xeonvs/open-code-review-toolkit/pull/416)
  and its original base [#413](https://github.com/xeonvs/open-code-review-toolkit/pull/413).
- [Attribute isolation #418](https://github.com/xeonvs/open-code-review-toolkit/pull/418)
  and the [0.17.1 release](https://github.com/xeonvs/open-code-review-toolkit/releases/tag/v0.17.1).
- [Design](../../../engineering/workspace-analysis-plan.md), [development](../../../development.md),
  [release procedure](../../../release.md) and [decision flow](../../../review-decision-flow.md).

### User Decisions And Answers

Use the short local command family with automatic report paths. Remove deprecated
interfaces completely. Keep the plan file an optional input to explicit Analysis.
Use one label request on the next MR review. Remove it only after verified report
delivery, including partial and error reports. Update the same SHA's note and
retain prior revisions. Both triggers follow the configured posting mode.
Preserve textual labels when report emoji are disabled. Keep the README focused
on shipping commands. Defer the site brief until the release PR opens.

The maintainer requested Analysis alone for budget calibration, followed
by one WQ-09 full review with explicit Analysis and no token limit for
either stage. Both experiments are complete. Do not retry the model run. Budgeted auto still requires a
positive Analysis limit.

The maintainer approved consolidating the last four local commits into
two signed changes, pairing each diagnostic with its measurement. Preserve
the original tip for the measured revisions and check both trees. Continue
through WQ-09 for draft readiness. The maintainer then requested WQ-10.
Treat 95% coverage as a target. Keep the enforced CI floors unchanged.
The maintainer authorized rewriting the existing draft and requested intake
of newly published OCR versions. Keep the feature PR open for review.

If GitLab removes a concurrent re-addition inside the label update, report
the conflict, retain the attempt and tell the operator to reapply the label.
Do not restore the label automatically or dispatch another investigation.

Keep Analysis translations in packaged catalogs. Share locale resolution
with telemetry, preserve model text and verify key and placeholder parity
as well as installed report output.
Audit 0.17.x report additions against the same rule, including reuse,
coverage and the retained-findings telemetry reader. Keep historical note
readback. Route report changes to the localization owner and its tests.

The maintainer raised the 0.18.0 OCR runtime minimum to 1.14.12.
Apply it to all review modes. Preserve exact patch qualification and the
separate plan input requirement. Retain historical evidence for 0.17.x.
Qualify `--analysis --plan` for every new OCR release. Compare primary
requests with and without a plan on all three supported API protocols.
Require an actual workspace CLI comparison and refuse missing, skipped
or contradictory observations before promotion.

### Completed Baseline State

The original draft #416 used 324cf5c, tree-identical to squash deaeccd.
Release #419, annotated v0.17.1, main and dev agree at 4d2f51d.
The [release workflow](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/49144164650)
passed. The receipt matches the commit and tree. #415 remains open in
v0.18.0. GitHub retargeted #416 to dev. Its original head remains on
the old history at the start of WQ-10.
The local native reuse experiment completed primary review while Analysis
reported a skipped Git view. Installed GitLab reproduction is recorded below.

### Current Work Queue

- WQ-01 / REQ-101 — `done` Reviewed the design, restored report emoji, revised the root README and verified the documentation contracts.
- WQ-02 / REQ-102 — `done` Aligned both local branches with published dev, verified the archive, pins, installed behavior and qualification, and hardened the private attribute checks. Retained the original draft at 6222614 for recovery.
- WQ-03 / REQ-103 — `done` Verified the detached view on macOS arm64 and Linux amd64, installed delivery, Git processes and provider counters on five pairs. Billing and model quality remain unknown.
- WQ-04 / REQ-104 — `done` Verified installed local commands, private reports, plan comparisons and recovery. Removed both obsolete switches and migrated callers and examples.
- WQ-05 / REQ-105 — `done` Verified bounded capture, recovery after process death, base rules, restricted tools, private delivery and installed posting refusal. WQ-04 owns the public entry point.
- WQ-06 / REQ-106 — `done` Verified API plan isolation, conservative advice, budgeted auto and reuse preservation. WQ-04 owns the installed command checks.
- WQ-07 / REQ-107 — `done` Verified serialized jobs, label consumption and interrupted delivery without repeat spend on isolated GitLab.
- WQ-08 / REQ-108 — `done` Verified both triggers and posting modes, per-SHA updates and narrow-screen rendering on GitLab.
- WQ-09 / REQ-109 — `done` Reviewed migration, installed behavior, coverage, admitted findings and model limitations for the local draft.
- WQ-10 / REQ-110 — `done` Verified protected feature integration, promotion and development publication. Prepared the stable release changes and site brief. External actions are recorded under Post-Close Delivery.
- WQ-11 / REQ-111 — `done` Enforced OCR 1.14.12 as the release minimum. Verified installed refusal, migration and the mandatory plan comparison for each new candidate.
- WQ-12 / REQ-112 — `done` Verified failed-process diagnostics and independent Analysis failures after successful primary execution.
- WQ-13 / REQ-113 — `done` Verified partial stop diagnostics. The isolated 100,000-token run confirmed a native budget stop with zero primary tokens. WQ-09 recorded both stages without token limits.
- WQ-14 / REQ-114 — `done` Qualified OCR 1.14.13 on Linux amd64 and Darwin arm64. Verified the installed minimum of 1.14.12 and the new recommendation in #416.

#### WQ-13 — distinguish execution stops from declared completeness

OCR 1.14.12 reports [loop stops](https://github.com/alibaba/open-code-review/blob/v1.14.12/internal/llmloop/loop.go#L244-L258)
separately from [timeout and cancellation](https://github.com/alibaba/open-code-review/blob/v1.14.12/internal/behaviortask/runner.go#L283-L308).
Only a partial execution can supply a recognized stop. An overshoot,
conflicting signals or declared partial verification alone cannot explain it.
The original private result has no recoverable stop reason.

The explicit and automatic native controls reached the one-token limit
and exposed `token_budget` in JSON with the same explanation in the console
and Markdown. The primary review completed. Tests covered filtered report
text, hostile metadata, authenticated GitLab rendering and rejection after
the reason was removed. The Python 3.14 quality gate passed with 7,580 tests,
147 skips and 366 subtests. Line and branch coverage reached 100% each in
`review_analysis.py` and 91.93% and 84.83% across the package (89.85% combined).

The installed wheel from 787f84a repeated the pinned WQ-09 sample once.
The console, owner-only Markdown and JSON agreed on the stop. DLP admitted
the report. Its migration checks map to the installed version and removed
alias tests. Its warning about reapplying a label during removal remains
open in WQ-07. The report did not inspect the runtime changes or prove live
GitLab behavior. No report was published.

#### WQ-12 — failed local Analysis

1. Reproduce the loss of the primary budget reason. Distinguish a validated
   terminal failure from a partial result, a provider failure and unreadable
   output. Keep unknown causes explicit. Do not infer spend from a limit.
2. Carry only closed explanations into local console and private Markdown.
   Preserve failure status, raw data removal, DLP, posting and reuse gates.
   Reject copying stderr, admitting unverified findings or automatic retries.
3. Exercise contradictory and private inputs, the real OCR budget stop on
   a local peer and one small installed review on the current implementation.
   Inspect the actual report and cleanup. Keep failed or private results out
   of the planning PR. Update guidance and measure line and branch coverage.
   On failure preserve the original exit and safely discard native material.

#### Execution target through the local CLI

The maintainer selected the following order on the isolated child branch.
The five steps ended at the installed CLI. WQ-02 covers the subsequent
alignment with the release.

1. WQ-05. Register the private snapshot under the source lock before
   writing content. Recover it after SIGKILL only with matching ownership
   and an idle lease. Test replacement, unrelated directories, live locks
   and interruption during cleanup. Verify base rules, restricted tools,
   private results and installed posting refusal with zero writes.
2. WQ-07 research. Exercise authenticated label events, serialized jobs,
   ambiguous reservation, retry, cancellation, SHA drift and confirmation
   in both posting modes. Prove a single spend per request.
3. WQ-06 research. Prove explicit plan input reaches only Analysis and
   cannot change primary review, including when input is rejected.
4. WQ-03/WQ-06. Count Git operations and provider usage. Exercise advice,
   uncertainty, explicit budgets and reuse. Keep unknown prices explicit.
5. WQ-04. Verify installed workspace, commit and range commands, automatic
   private reports, Analysis options and reuse. Remove both aliases and
   migrate examples, guides and callers. Review the combined changes.

Leave final GitLab delivery, release acceptance and the site handoff for
WQ-08 through WQ-10. Preserve the existing coverage and verification gates.

#### WQ-05 first stage — discovery and immutable capture (implemented)

1. Hold the source review lock. Pin a direct local object store, HEAD and
   the index. Enumerate the captured tree and private index with bounded
   Git plumbing. Reject sparse, conflicted and unsafe inputs.
2. Read final tracked files through verified handles. Require explicit
   untracked paths, check ignores before reading them, preserve executable
   bits and bound counts, bytes and time. Reject unsupported conversions.
3. Write only to a private Git repository. Recheck source identity and
   file stability before yielding a synthetic child. Clean up on ordinary
   exit, exceptions and cancellation. Never fall back to the live checkout.
4. Replace the hand-built range fixture with this capture in the native
   test. Verify immutable reads after a later edit and HEAD change, source
   integrity, exclusions, competing runs and rejection before dispatch.
   Record line and branch coverage, failures and remaining host boundaries.

The first stage ended at the tested range handoff. The source lock and
lease now cover the captured repository and the sibling native session.
The installed command is covered by WQ-04 below.

#### WQ-05 second stage — private execution and delivery (implemented)

Use the captured range for the existing runner, full preview partition,
mandatory evidence and source reads. Resolve the default or explicitly
named repository rule at the base. Show selected and excluded paths safely
before dispatch. Disable optional external servers with a visible reason.
Test a modified rule, later edits, unrequested inputs and conflicting
selectors against the native peer. Retain private JSON with both Git
identities and an explicit workspace marker, including failed runs. Verify
that installed posting rejects success, failure and forged mixed payloads
without writes in direct and draft modes, even with prior status present.

#### WQ-07 and WQ-08 implementation — one request, delivery and recovery

1. Promote the experiment to a GitLab adapter. Validate paginated events,
   bot ownership, reviewed version and policy. Reserve by exact draft ID
   immediately before dispatch under the existing job's MR resource group.
   Reuse the peer matrix against the production adapter. Never repeat an
   ambiguous write or infer successful removal from an absent label alone.
2. Select label mode only for authenticated MR jobs with positive budgets.
   Defer plan acquisition until a fresh request is confirmed. Bind the
   event to the current job's admitted result. Recover an existing attempt
   without model requests, primary approval or reuse of the lost job's JSON.
3. Use a single revision-keyed renderer for both triggers. Verify separate
   direct and draft notes, same-SHA updates, previous SHA retention, link
   readback, DLP, hostile Markdown and absence from ordinary cleanup. Exercise
   interrupted delivery and provider response loss before label cleanup.
4. Verify the complete serialized example, installed CLI and documentation.
   Preserve the published asset pins. Distinguish peer results from live
   GitLab acceptance. Reconcile residual risks before WQ-09.

#### WQ-09 aggregate review — 2026-12-14

The installed f7fb129 wheel reviewed 4d2f51d..f7fb129 once with OCR 1.14.12,
the repository rules extended to all 36 changed test paths, one effort round,
a local diagram and both token limits zero. The exit code was 0. Review
reported `completed_with_errors`, a round limit, 102 completed of 107
selected, five failed and one excluded. Review usage was 24,298,398 input
and 132,018 output (24,430,416 total). Analysis failed without admitted
prose or a safe reason after 4,808,043 input and 40,416 output (4,848,459
total). These counters do not establish provider charges. Do not retry.
One generated diagram was admitted. Of 52 findings, DLP withheld one
normalized phone match. No raw material was retained to classify it.

1. Reconcile the 51 admitted observations against the source. Start with
   report staging, revision binding, link-only failure, re-added labels,
   failed-stop diagnostics, presentation checks and telemetry readback.
2. Check local output ownership, selection and capture, provider and plan
   boundaries, qualification evidence, and conservative advice decisions.
3. Reconcile user-facing contracts and test evidence. Record residual
   limits and verify the corrections without another model run.

#### WQ-09 follow-up — localized reuse decisions

Trace the previous release's reuse explanations back to their producers.
Move the remaining selection, carry and continuation explanations into
the shared catalogs. Keep decisions independent of displayed language.
Verify both languages with native file skips, stable provenance and report
readback, and keep the already running full comparison pinned to f7fb129.

#### WQ-07 research — one request per label addition (verified on a peer)

1. Use the existing GitLab transport against a controlled HTTP peer.
   Verify the authenticated account, current open MR, global resource ID,
   event history across pages and exact label. Reject stale or ambiguous
   inputs. Serialize two competing jobs for the same project and MR.
2. Read back the unique bot draft before counting dispatch. Inject lost
   responses, canceled jobs and changed revisions. Reconcile existing
   reservations and notes before any provider work.
3. Check draft publication by ID and direct note readback, failure and
   partial reports, retry without new spend and label removal races.
   Record which properties need a real GitLab host. Keep this experiment
   separate from the WQ-08 production posting path.

#### WQ-06 research — explicit plan isolation (verified)

1. Compare the pinned native inputs with actual primary and Analysis
   requests. Keep the shared-background negative control. Identify a
   stage-specific handoff that preserves the configured endpoint and
   requires no additional model call.
2. Admit one bounded Markdown file through a verified handle. Exercise
   replacement, links, unsafe content, invalid modes and unsupported
   transports before dispatch. Keep claims outside policy and tool
   authorization. Bind the admitted digest to Analysis only.
3. Use a unique claim to compare primary selection, policy and actual
   request bodies with and without the file. Verify the admitted report
   distinguishes supported, conflicting, inferred and unknown claims.

#### WQ-03 and WQ-06 — measured cost, advice and automatic decisions

1. Count successful Git launches around each real review, including native
   descendants. Calibrate process accounting with a known control. Compare
   request counts, provider counters and elapsed time on the same fixtures.
   Keep tracing overhead separate from uninstrumented timing and never infer
   a price from a request count.
2. Derive a bounded recommendation from the immutable change and its
   available evidence. Exercise five change types, an unchanged control
   and missing or contradictory evidence. Show the decision before
   dispatch and in both private outputs. Prove advice adds no model work.
3. Check retained work on a changed head, same-head interruption and
   dependency edit. Exercise explicit Analysis, advice and automatic
   decisions with and without reuse. Verify a separate positive budget,
   an exhausted budget and refusal to spend again. Preserve uncertainty
   when caller coverage, usage or prices cannot be established.

#### WQ-04 — installed local commands and migration (verified)

1. Route workspace, commit and range through the existing runner.
   Validate options before creating files. Keep source selectors and
   explicit untracked paths separate. Reject the two obsolete switches
   on both sides of the argument separator. Preserve qualified internal
   recovery and supported scripts.
2. Allocate fresh private reports outside the checkout and recovery state.
   Verify permissions, refusal of unsafe paths, explicit overrides and
   retained Markdown, JSON and diagnostics after cleanup.
3. Use an installed wheel with actual OCR and a controlled peer. Exercise
   all sources, Analysis, plan comparison, advice, auto, partial work
   and reuse. Migrate active documentation, examples and callers. Review
   the complete range and run the final standard and native checks.

### Locked Decisions

Prefer one private immutable range over native workspace capture because a live
fallback or loss of the evidence server invalidates the review. Do not remove
Git restrictions simply to obtain a completed status. Preserve existing explicit
output scripts. Reject hidden aliases, silent reuse loss and disk benchmarks.

For WQ-03, compare native selection on the original projection and a private
physical repository under the existing session home. Pin the source object
directory, reject nested alternates and unknown system attributes, generate
only closed Git settings, detach HEAD and load its index without checkout.
Bound and pin rule, attribute and ignore inputs. Keep network transports and
lazy fetching disabled. Verify the endpoints and private inputs before and
after dispatch. Do not retry a model call following drift or a skipped result.
Test a changed live file, hostile Git settings, drift, excluded paths, a source
tool read, cleanup and current-job delivery. Keep cost observations from
scripted peers separate from paid model quality.

### Verification

Each queue item uses the [acceptance matrix](../../../engineering/workspace-analysis-plan.md#acceptance-and-review).
Aim for at least 95% line and 95% branch coverage wherever practical across
the project. Start with each module touched by a stage. Report both percentages
before and after on comparable test selections and track the full suite
separately. Explain remaining gaps and add success, failure and recovery cases
that reach the intended boundary. Preserve the existing enforced floors.
Check actual provider requests, Git identities, admitted Markdown and JSON,
visible GitLab notes and unchanged user state. Review each logical diff before
commit and the entire feature before delivery. Record untested host boundaries.

### Latest Validation Results

**WQ-10 protected promotion, 2026-12-14.** The maintainer approved the
release, including OCR 1.14.13, and authorized leased dev alignment after
immutable publication and protection restoration. The final product
quality run passed 7,781 tests and 366 subtests with 154 skips, 92.06%
line and 85.11% branch coverage. Analysis admission reached 100% on both.
The native test corrections were checked separately and then in ready CI.
All six [feature jobs](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/49301395502)
passed at b795bd3. [#416](https://github.com/xeonvs/open-code-review-toolkit/pull/416)
landed on dev as f3ff3897517c5ad11813b5980ca2de866577e9ef.
[Promotion #420](https://github.com/xeonvs/open-code-review-toolkit/pull/420)
carried only that change onto main as abb1f0f479992224ae1091e03516af8c4e3602b2.
Both squashes retained tree e7a60bacd32de62c33b2c68b525703ca88c17c35.
[TestPyPI 0.18.0.dev169](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/49306765575)
passed publication, provenance readback and installation checks.

**WQ-10 ready checks, 2026-12-14.** Ubuntu 3.14 on 6dd69ce
[reported four native test failures](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/49296453995/job/151677235883).
All four reproduced locally without an ambient OCR command. The workspace
controls now install and verify the selected binary before freezing PATH.
The diagram test checks that failed runtime qualification blocks dispatch
and that missing diagram capability alone preserves the review. Five
targeted cases passed on 1.14.12 and seven including flow controls passed
on 1.14.13 in that environment. No product gate changed.

**WQ-12 follow-up, 2026-12-14.** The maintainer authorized protected
delivery and requested a fix for missing Analysis failure diagnostics
before merging #416. On OCR 1.14.12 and 1.14.13 a synthetic provider
submitted an invalid final report after a one-token soft limit. The CLI
returned zero with the primary finding intact. JSON recorded the token
stop and rejected submission separately. Console and Markdown showed both
facts without the invalid argument. Localized GitLab rendering and proof
tests covered absent submissions and closed provider classes. The 1.14.13
probe exposed a changed Git override message. Both forms now produce the
same explanation. The corrected 1.14.13 selection passed 299 tests.

On the same three reporting test files with OCR 1.14.12, review_analysis.py
line coverage rose from 96.63% to 96.91% and branch coverage from 93.33%
to 94.00% relative to 6dd69ce. Label mode and plan rendering need the broader
suite. The historical unlimited run lacks the discarded native metadata.
Its cause remains unknown. No additional paid model run was made.

**WQ-10 draft update, 2026-12-14.** Updated #416 from 6222614 to f4a7e11
with an explicit lease. GitHub reported a clean merge against dev at
4d2f51d. Draft quality, dependency review and secrets passed.

**WQ-14 intake, 2026-12-14.** Reviewed the [80 changed paths](https://github.com/alibaba/open-code-review/compare/v1.14.12...v1.14.13)
and both items in the [release notes](https://github.com/alibaba/open-code-review/releases/tag/v1.14.13).
The candidate is compatible and requires maintainer review in #416.

- [Shared workspace capture](https://github.com/alibaba/open-code-review/pull/2282)
  stops both native tasks on failure. Native preview marked an oversized
  untracked addition with `snapshot_size_limit`. Toolkit retains its private
  Git range for explicit selection, frozen evidence and external MCP. The
  native workspace resume format, rule loading and omitted-file reporting
  stay outside that path. The sampled built-in selections were unchanged.
- [Commit preview](https://github.com/alibaba/open-code-review/pull/2281)
  rejected both missing and hidden first parents in an isolated Linux clone.
  After deepening it showed only the changed file. Toolkit already normalizes
  commits to immutable ranges. Added both boundary cases and recovery to
  `test_review_range.py`. No new provider or GitLab setting is needed.
- The [Linux amd64 receipt](../../../../compatibility/evidence/ocr-1.14.13.json)
  comes from the local Docker qualification on f4a7e11 with controlled
  responses. All nine checks passed, including numeric and provider controls.
  All three protocols kept the plan out of primary review. The workspace
  comparison was reported. Linux and Darwin also passed the missing-object
  control. No paid model run was repeated.
- The Darwin arm64 [reuse](../../../../compatibility/evidence/ocr-1.14.13-local-review.json)
  and [Git-ignore](../../../../compatibility/evidence/ocr-1.14.13-gitignore-preview.json)
  checks used the verified release image. The host enforced launch identity
  and rejected a substitution. Fixed the local qualification command to
  install its temporary copy as `ocr` while retaining the upstream asset
  name in evidence. Both platforms reused 3 of 17 groups after interruption
  and 15 of 17 after edits. Keep OCR 1.14.12 as the floor and advance the
  GitLab example to 1.14.13 with the toolkit wheel in the release PR.
- The full quality run passed 7,762 tests and 366 subtests with 154 skips.
  Coverage stayed at 92.06% of statements, 85.10% of branches and 90.02%
  combined. The focused run with OCR 1.14.13 passed 520 tests, including
  installed wheel and rebuilt distribution checks. Its single skipped
  background experiment was extended and passed separately on both patches.
  The plan controls also passed again on the minimum patch.

**WQ-10 feature handoff, 2026-12-14.** The original #416 head 6222614
still targeted dev at 4d2f51d. Main and dev matched the released base.
The implementation descends from that base and retains the original
draft in a recovery ref. The last 156 documentation, CI and instruction
checks passed on the WQ-09 documentation changes. The model-generated
diagram in the private report covers the aggregate review through f7fb129.
Keep that scope explicit when presenting it alongside later corrections.

**WQ-07–09 local GitLab acceptance, 2026-12-14.** Two synthetic MRs on
isolated GitLab CE 19.6.3 exercised the installed wheel from 6025b83 with
verified OCR 1.14.12 and controlled model responses. No production project
or paid provider was involved.

- Runner 19.6.2 ran five successful shell jobs using a local checkout,
  preinstalled tools and GitLab job tokens. Two overlapping pipelines shared
  the MR resource group. The second job waited for the first, then ran only
  Review. Both triggers worked with both posting modes. Reapplying the
  label requested a new investigation. Final readback showed a single
  report for that SHA, its linked summary and no drafts or pending label.
- In a separate CLI run against the same server, interrupted delivery left
  a reservation. The next job published an interrupted status without
  approval or another model request. The earlier SHA's notes were unchanged.
  The race inside the final label update remains a controlled-peer test.
- Chrome displayed four report variants across English and Russian, both
  emoji settings and both triggers. All 32 section open/close checks passed
  at 360 and 1280 pixels without horizontal overflow. Draft publication
  created a resolvable discussion. An ordinary rerun preserved the report
  while replacing the linked summary. See the [operator guide](../../../gitlab.md#one-shot-analysis).

The local draft is ready for owner review. The single unlimited model run
remains incomplete. Review finished with errors, Analysis failed without a
safe reason and all 51 admitted findings were triaged. No retry was made.
Hosted checks and protected delivery remain separate.

**WQ-07–09 follow-up, 2026-12-14.** The full quality matrix on 4d1097e
passed with 7,758 tests, 154 skips and 366 passing subtests. Coverage is
92.06% of statements, 85.10% of branches and 90.02% combined. The local
provider now reaches 97.96% / 97.62%. The Analysis channel, its job binding
and the diagram renderer each reach 100% / 100%. The Analysis renderer
reaches 98.18% / 96.00%. Shared posting and review orchestration remain
below the 95% target.

- Two regressions reproduced mixed-language reports when nested sections
  selected the environment language again. Both adapters now pass the
  selected catalog through diagram and range rendering. Local checkpoints
  and baseline explanations share that selection. The separate native
  reporting selection passed 824 tests and 207 subtests with controlled
  providers. Its incremental reporting coverage was 100% / 100% compared
  with 98.65% / 83.33% in the default suite.
- Reproduced a blocked reservation in both modes with the empty text
  position shown in the [GitLab draft list](https://docs.gitlab.com/api/draft_notes/#list-all-merge-request-draft-notes).
  Recognize that exact placeholder only for drafts. Reject replies,
  position changes and ambiguous fields. A staged update invalidates an
  earlier delivery. Nine installed GitLab cases passed on the updated peer.
- Running direct delivery before draft delivery exposed a cached mode
  crossing simulated jobs. Isolate that setting and assert the actual
  endpoint for each mode. All 145 selected posting tests passed. Real
  scheduling, server readback and UI acceptance were still open at this checkpoint.

**WQ-09 local checks, 2026-12-14.** The full quality matrix on 97567be
passed with 7,718 tests, 154 skips and 366 passing subtests. Coverage was
91.99% of statements, 84.94% of branches and 89.93% combined. A prior
worker EOF in the U+2029 audit case did not recur in the focused check or
the clean full run. Its cause is unknown. DLP policy was unchanged.

The subsequent 140 focused checks include four new cases for brief echoes of plan
input, publication size limits, omitted diagnostics and unknown tags.
Combining coverage on unchanged runtime code yields 92.00% of statements,
84.98% of branches and 89.95% overall. The Analysis report reaches
98.18% / 96.00% and delivery reaches 98.05% / 98.61% (statements / branches).
Catalogs, shared sections, plan binding and translation readback reach
100% on both measures. The 95% target remains open in the shared review
runner (84.37% / 78.82%), posting workflow (86.66% / 78.88%) and local
provider (92.24% / 86.51%). These checks do not establish that the real
model run completed successfully.

**WQ-09 corrections, 2026-12-14.** Reviewed the 51 admitted observations
from the one model run. The local action counters agree for all 45 attributed
evidence requests. They do not explain the extra attempt in native accounting.
The single diagram submission was admitted. No missing runtime observation
was reconstructed from the sanitized report.

- Confirm primary publication before staging a new report. Preserve the
  primary review on a link-only failure. Bind recovery to the event, SHA,
  version and policy. A later addition ignores abandoned drafts.
- Refuse ambiguous automatic triggers and plan comparisons inside code fences.
  Withhold literal plan passages before signing and preserve bounded retry
  controls. Fresh qualification and promotion require the plan probe even
  at the minimum patch. The archived receipt stays readable. Plan support
  remains a version-level protocol qualification. The measured baseline
  executable was Darwin arm64. Other assets have no independent plan receipt.
- Pin fresh output directories and original file identities. Check the full
  tree before creating a detached index and verify its actual size afterwards.
  Git's transient writes have no independent byte quota. An untracked
  ignore file must be staged to become a review candidate. Keep refusing
  symlink attributes. Real Git interpreted the target bytes as rules in a
  control. Directories with that name are inert. Missing policy blobs still
  stop admission. The isolated GitLab view uses the captured policy revision.
- Route qualification and installed checks to their native prerequisites.
  The checked-in explorer and reviewer use the current Sol profile. The
  162 native and focused reuse, plan and API checks passed on controlled
  peers. The installed patch-floor check exposed a search-order regression
  during development. Preserving absolute PATH order fixed the selection.
- Translate shared review outcomes, findings, file origins, coverage and
  section titles. Read historical and translated summaries independently
  of the observer language. Preserve closed machine statuses and technical
  protocols. Both catalogs now have identical named template fields.
  The installed wheel and rebuilt distribution passed 22 selected checks
  with native OCR and controlled peers, including a Russian local report.
  All 57 catalog cases and 53 documentation, route and environment checks
  passed. The 22 routes reference 44 repository test entries.

**WQ-09 follow-up, 2026-12-14.** The installed and native selection on
f7fb129 passed 300 checks including plan isolation, publication, reuse and
telemetry. Four synthetic notes from the installed wheel passed a local
Chromium check. All 24 disclosures opened and closed at both 360 and 1280
pixels. Four tables were visible on expansion and actions stayed visible
on collapse. This used local Markdown rendering without GitLab styling.

Migrated 33 further explanation templates, including messages introduced
with file reuse. The selection logic uses a preview-change flag independent
of displayed text. All 260 focused tests passed with qualified native OCR
and controlled model responses. Both languages retained the same file
origins and showed the line-count explanation in Markdown and JSON. The
new instruction-route test checks concrete paths and selectors alongside
the workflow schema. It passed against all 22 routes.

**WQ-07–09, 2026-12-14.** Consolidated four local commits into 7074248 and
f39fcc6 and retained the previous tip. The production GitLab adapter now
reserves and verifies the live request, checks a same-job signature, stages
new drafts independently and confirms the visible SHA-specific report and
link before normal cleanup. A recovery handoff cannot authorize a review.
The conflict path preserves the attempt and asks for manual reapplication.

Nine installed OCR 1.14.12 cases passed with controlled GitLab and model
peers, including a Russian draft, direct delivery, an absent label and a
second job with no further model calls. The reporting selection passed 864
tests and 207 subtests with 24 optional skips. An initial five-module
coverage selection passed 310 tests with two skips. The four fully covered
modules were Analysis admission, GitLab requests, job proof and catalogs.
The renderer had three uncovered statements and five missing branches,
including unclosed fences and missing usage. Added regressions for these.
All 96 documentation, example, distribution and rendering checks passed.
The instruction and lifecycle checks passed. Verified 22 routes and 42 test
references against the checkout, including the new workspace, Analysis,
GitLab and localization routes. The 0.17.x audit covered reuse, diagram
labels, selected coverage and retained finding readback.


On the planning base, 38 local and Analysis tests, 10 GitLab posting, metadata
and Git projection tests and 7 environment contracts passed. These checks cover
existing behavior only. The skipped investigation is a negative observation.

On 2026-12-13, 147 documentation, integration, environment, Python support and
CI classification tests passed in the activated project environment, including
the seven environment checks above. Local Markdown rendering preserved six
disclosures and three tables in the sample report. The README shell examples
passed syntax checks. GitLab rendering was unverified at that point. The lifecycle
check passed after restoring the two missing hotfix queue mappings and both
missing documentation index entries. Navigation warnings were outside the
changed documents. These were planning-only checks.

WQ-03 baseline, macOS arm64 with verified OCR 1.14.12 and loopback peers. All four
installed wheel cases passed. With Analysis requested on the mixed range,
both ordinary and Runner-include jobs posted the primary finding and a
signed-result skip explanation. Both recorded `skipped/git_view` and zero
Analysis requests. The installed review entry allowed the peer URL only.
Posting used the installed CLI. No live GitLab or paid model was involved.

On the same two commits the native control accepted a report after two
Analysis requests. A tool read returned the committed value despite a later
workspace edit. Passing the same local `diff.ignoreSubmodules` and
`core.attributesFile` settings again via `GIT_CONFIG_COUNT` reproduced the
skip. Declared verification remained partial in the successful control.
Twelve Git projection checks also passed. In the focused Analysis and v11
posting suites, 130 cases grew to 142. Line coverage in `review_analysis.py`
rose from 120/129 (93.0%) to 129/129 (100%) and branch coverage from
50/60 (83.3%) to 60/60 (100%).

Local `scripts/quality.sh check` passed on Python 3.14 with 7,021 tests
passed, 130 skipped and 366 subtests passed. The standard run measured
29,426/32,250 lines (91.24%) and 11,249/13,426 branches (83.79%), combined
89.05%. The separate opt-in OCR probes are excluded from these totals.
Use these branch baselines to prioritize work toward 95% in each stage.

| Stage | Module | Lines | Branches | Next cases |
| --- | --- | ---: | ---: | --- |
| WQ-03 | `evidence/gitlink_projection.py` | 89.21% | 78.27% | Config drift and private view cleanup |
| WQ-03 | `review_runner.py` | 85.87% | 80.40% | Interrupted execution and readback |
| WQ-04 | `cli.py` | 95.45% | 83.33% | Invalid options before dispatch |
| WQ-04 | `local_incremental.py` | 77.77% | 64.36% | Changed dependencies and invalidation |
| WQ-04 | `local_continuation.py` | 86.17% | 66.07% | Interrupted and stale checkpoints |
| WQ-04 | `local_reuse.py` | 84.40% | 66.67% | Recovery selection and full-review fallback |
| WQ-07–08 | `posting/workflow.py` | 86.67% | 78.73% | Failed delivery and repeat jobs |

**Detached view and research follow-up, 2026-12-13.** The opt-in suite
passed 82 checks with OCR 1.14.12 on macOS arm64. Both installed GitLab
Analysis cases now reached the model peer, read committed source and posted
the admitted text with partial verification. A later local fix reviewed
two files and carried fifteen. Negative controls kept the override refusal,
zero remote contacts for a missing object and rejection of changed inputs.

One paired local run per fixture with a loopback model, low effort, filtering
off and reuse enabled produced these elapsed seconds for the CLI call.

| Change | Cold | With Analysis | Extra requests |
| --- | ---: | ---: | ---: |
| Internal | 2.376 | 3.035 | 2 |
| API | 2.299 | 3.026 | 2 |
| Approval | 2.314 | 3.014 | 2 |
| CI | 2.339 | 3.074 | 2 |
| Component | 2.315 | 3.050 | 2 |

Each run retained one known finding and three primary requests. Analysis
added one source read and four synthetic tokens (two input, two output,
zero cache). No claims about real model quality, latency or price follow.
Native Git operation counts remain unknown. No production GitLab host or
paid provider was involved.

The standard Python 3.14 check passed with 7,044 tests, 136 skips and 366
subtests. It measured 91.27% lines, 83.83% branches and 89.09% combined.
Additional boundary tests landed after collection. Combining the standard
run with 172 focused checks on the same runtime gives 29,618/32,411 lines
(91.38%) and 11,318/13,488 branches (83.91%), 89.19% combined. Native opt-in
probes are separate. The 95% target remains open for the larger modules.

| Module | Lines | Branches | Next coverage work |
| --- | ---: | ---: | --- |
| `evidence/analysis_view.py` | 100% | 100% | Keep drift and unsafe-path controls |
| `evidence/__main__.py` | 100% | 100% | Preserve receipt and context bindings |
| `review_analysis.py` | 100% | 100% | Maintain partial and withheld report cases |
| `mcp_config.py` | 100% | 96.55% | Retain gateway ownership and redaction cases |
| `evidence/gitlink_projection.py` | 89.71% | 78.57% | Transport failure and Git limits |
| `review_runner.py` | 85.98% | 80.59% | Recovery and provider failure paths |
| `local_incremental.py` | 77.77% | 64.36% | Dependency invalidation and checkpoint recovery |

On Linux amd64 under Docker emulation, 38 controls passed against the
installed wheel and checksum-verified OCR 1.14.12 with external networking
disabled. These included the workspace range, five request pairs, shared
background, submodule exclusions, no-fetch control and changed-head reuse.
On Linux arm64 with Git 2.47.3 and the official OCR 1.14.12 executable,
the ordinary and Analysis gitlink probes both refused missing Git-ignore
rows. This asset has no omission or reuse qualification. The plain gitlink
Analysis path and workspace range passed. Keep the executable registry
unchanged and test the refusal independently of registered platforms.

The [research controls](../../../engineering/workspace-analysis-plan.md) also
verified a private workspace range after source HEAD advanced, found the
same background marker in both stages, and kept independent Analysis IDs
outside ordinary cleanup lists on a GitLab HTTP peer. At the WQ-04 checkpoint, workspace acquisition,
plan comparison, label consumption and the new report were still pending.

**WQ-05 capture, 2026-12-13.** The private range replaced the hand-built
workspace in the native control. All 67 focused checks passed on macOS
arm64 from the rebuilt source distribution and on Linux amd64 under Docker
emulation from the wheel. Both used Python 3.14 and official OCR 1.14.12
with local synthetic peers. The extended control also verified that a
modified rule could not suppress review of the captured file. The focused
macOS run covered 339/339 lines and 110/110 branches across the two new
modules, 100% for each metric.

The standard Python 3.14 check passed with 7,118 tests, 139 skips and 366
subtests. It confirmed 100% for both new modules and measured 29,963/32,752
lines (91.48%) and 11,430/13,600 branches (84.04%) overall, 89.30% combined.
The shared `gitlink_projection.py` reached 90.24% lines and 78.70% branches.
Transport and timeout failures remain priorities toward 95%.

Tests initially detected changed timestamps on source Git objects. Removing
the alternate during object creation preserved bytes, modes and modification
times for loose and packed references and detached HEAD. A concurrent review
was refused. Acquisition drift, missing blobs and unsupported inputs failed
closed. Keyboard interruption and SIGTERM released the private range.

**WQ-05 recovery, 2026-12-13.** A spawned macOS process held the source
lock through capture. A competing run stopped. After SIGKILL the next
capture removed the registered checkout and preserved its sibling and
the source files. A separate live lease survived replacement of the
source lock. Changed identities, missing ownership proof, a symlink and
extra hard links stopped recovery. An interrupted cleanup resumed at the
next acquisition. The focused run grew from 67 to 90 passing checks,
including the OCR 1.14.12 workspace control. Coverage remained 100% for
both capture modules and reached 100% for the new session module
(479/479 lines and 142/142 branches combined). This run covers process
termination on macOS, with no power-loss guarantee.

**WQ-05 delivery, 2026-12-13.** All 137 workspace checks passed on
macOS arm64 and from the installed wheel on Linux amd64 under Docker
emulation with external networking disabled. Both ran OCR 1.14.12 against
local peers. An initial Linux simulation left a private cache directory
behind. The tests now interrupt real cleanup at five boundaries and
exercise the next acquisition. A missing marker still forbids recursive
removal. The focused run reached 598/598 lines and 188/188 branches (100%
each) across the four workspace modules.

The native tests verified the selected source through primary requests,
Analysis reads and evidence after later edits, an excluded binary, an
unrequested file, default and explicit base rules and a newly added rule.
Keeping native HOME beside the private repository fixed an observed
Analysis refusal. The installed macOS posting client made only the account
lookup on a TLS peer in all six direct/draft success, failure and mixed
receipt cases. A separate control kept prior CI status from authorizing
a write. Of 770 related regression checks, 768 passed initially. Both
remaining native trace tests passed after their observer forwarded the
detached root. No live forge or paid provider was used.

The standard Python 3.14 check passed with 7,187 tests, 141 skips and 366
subtests. Compared with the capture baseline, project lines rose from
91.48% to 91.53% (30,272/33,074) and branches from 84.04% to 84.12%
(11,534/13,712). Combined coverage reached 89.36%. The new native paths
in the shared runner need more non-optional failure and delivery tests
in WQ-04. The standard suite omits the opt-in native probes.

| Module | Lines before → after | Branches before → after |
| --- | --- | --- |
| Workspace capture, file reads and Analysis view | 100% → 100% | 100% → 100% |
| Workspace session | New → 100% | New → 100% |
| Workspace review | New → 100% | New → 97.22% |
| OCR result | 90.26% → 90.40% | 82.81% → 83.08% |
| Posting workflow | 86.67% → 86.74% | 78.73% → 78.89% |
| Local provider | 86.17% → 86.60% | 77.45% → 77.88% |
| Report model | 97.30% → 97.33% | 85.71% → 85.71% |
| Review runner | 85.98% → 85.65% | 80.59% → 80.31% |

**WQ-07 research, 2026-12-13.** All 51 one-shot scenarios and 16 related
draft controls passed. The new test-only protocol covered 143/143 lines
and 34/34 branches (100% each). The production adapter was unchanged.
Two serialized jobs made one counted dispatch. Lost reservation responses
made none. Visible delivery survived a lost response and prevented another
dispatch after a failed cleanup. Cancellation, changed SHA or diff version,
unreadable event pages, forged or edited state, same-SHA updates, direct
delivery, draft staging and publication by ID were exercised over HTTP.

An addition before cleanup survived. A second addition during the actual
removal was lost and detected on readback. The experiment preserved the
attempt and returned an unresolved outcome. The
[provider limits](../../../engineering/workspace-analysis-plan.md#what-the-one-shot-experiment-established)
require a stable bot identity and retained attempt evidence. The lock
models a CI resource group. Real scheduling, authorization, signed job
handoffs and rendered notes remain integration checks. No CI variable,
paid provider call or live project write was added.

**WQ-06 plan isolation, 2026-12-13.** The
[controlled experiment](../../../engineering/workspace-analysis-plan.md#what-the-isolated-plan-experiment-established)
passed 102 checks on macOS arm64 and the installed Linux amd64 wheel
under emulation with external networking disabled. Both used OCR 1.14.12.
On each protocol, primary selection, policy and request content matched
after normalizing the native clock and Responses cache UUID. Both controls
made one primary and two Analysis calls. The claim reached only the two
Analysis calls with a supplied plan. The Workspace runner retained primary
evidence access. The shared background control still reached both stages.

Negative cases covered input replacement, DLP, provider drift, authentication,
malformed requests, unsupported tools, interrupted transport and cleanup.
Self-review added a second provider comparison before replacing the isolated
settings and verified restoration after interruption. The controlled model
returned all four comparison categories. Accuracy and real provider billing
remain unmeasured. Native ChatGPT login with a plan is unsupported. Public
CLI behavior is covered by WQ-04 below.

With native controls enabled, the three new modules reached 294/295 lines
(99.66%) and 91/92 branches (98.91%). The remaining paths concern a late
listener startup and an unexpected failure after successful startup.

The standard Python 3.14 check passed 7,335 tests and 366 subtests with
145 skips. Project coverage rose from 91.53% to 91.58% of lines
(30,615/33,429) and from 84.12% to 84.17% of branches (11,641/13,830),
89.41% combined. The separate native and reporting regression run passed
552 tests and 207 subtests. The standard job skips the actual OCR wire
tests. Cover the remaining shared runner paths for unsupported versions,
source rejection and report delivery in the installed command work.

| Module | Standard lines before → after | Standard branches before → after |
| --- | --- | --- |
| Plan capture and request selection | New → 100% | New → 100% |
| Plan relay | New → 97.99% | New → 91.18% |
| Configure | 100% → 100% | 92.86% → 92.86% |
| Review Analysis | 100% → 100% | 100% → 100% |
| Review runner | 85.65% → 85.59% | 80.31% → 80.02% |

**WQ-03 controlled cost, 2026-12-13.** The
[five paired measurements](../../../engineering/workspace-analysis-plan.md#measured-cost-of-the-controlled-investigation)
used an installed Linux amd64 wheel for process counts and an independent
macOS arm64 run for elapsed time. All five traced pairs and all nine native
scenario tests passed. Each investigation added 42 Git processes and two
API calls. All retained the primary finding and six synthetic primary
tokens. The separate investigation reported four tokens, including when
the soft budget was one. An initial expectation of immediate termination
was incorrect. The native peer observed a final submission and partial
status with no repeat investigation. Production code did not change in
this measurement. The preceding full-suite coverage remains applicable.

**WQ-06 local decisions, 2026-12-13.** Eleven native scenarios passed.
All seven range fixtures made three primary requests with advice. Four
supported cases made two additional requests with auto. The private
calculation and two uncertain cases made none beyond primary review.
Both same-head reuse modes made zero requests across all seven ranges.
An automatic one-token control produced a partial investigation after
four tokens. The admitted report showed overshoot and unknown cost.
No second investigation ran.

All 19 recovery checks passed, including three resumed items and fourteen
fresh items after interruption, a later edit and dependency invalidation.
The [decision rules](../../../engineering/workspace-analysis-plan.md#evidence-used-for-local-decisions)
are conservative. No general accuracy or paid savings claim follows.
Self-review isolated the console capture for each run, removed duplicate
head source reads and rejected contradictory token totals. The 230 focused
checks passed. Both Analysis modules reached 100% of lines and branches.
The CLI reached 98.86% and 96.67% respectively after adding dispatch and
failure cases. Recheck the shared runner and project on the combined
standard suite with WQ-04.

**WQ-04 installed commands, 2026-12-13.** Built the wheel and invoked
`ocr-ci local workspace`, `ocr-ci local commit REV` and
`ocr-ci local range BASE HEAD` against
real Git and OCR 1.14.12 with a controlled HTTPS provider. The three
plan comparisons kept the claim out of primary requests. The tracked
file contained three different values in the base, commit and workspace.
Readback checked the selected value, original index, cleanup and retained
Markdown, JSON and stderr with file mode 0600 in 0700 directories.

All 230 checks passed on Linux amd64 under Docker emulation without
external networking. The installed scenarios included six invalid
commands with zero requests, direct reviews, advice, automatic Analysis,
budget exhaustion and same-head reuse. An included new file correctly
left advice uncertain. An all-carried review correctly returned
`skipped` with one reused file, no new work and zero requests. On macOS
the native Go client does not trust the synthetic CA directly. Installed
plan comparisons use the verified local listener. The wider macOS run
used controlled peers for native handoffs and reporting. It passed
1,199 tests and 207 subtests before the final path changes.

Self-review moved the printed report location after directory identity
verification and snapshot cleanup. A replaced directory cannot advertise
its replacement report. Reject ambiguous case and Unicode aliases across
destinations. An interrupted range now exercises the short command and
its retry guidance. The first run saved three completed files, the next
requested fourteen, and editing a completed file caused a fresh review.
The root quick start runs through the public parser in a documentation
test. Existing explicit-output scripts remain supported. Both obsolete
switches fail on either side of the separator.

After path hardening, 283 macOS checks passed with the native executable,
including the installed entry points. Another 298 documentation, environment
and compatibility checks passed. These selections overlap. The subsequent
recovery tests cover invalid records even with a valid MAC, missing keys,
changed account identity, unsafe destinations, renamed files and incomplete
previews. With native probes off, 46 recovery tests passed and four required
the qualified binary. The same selection also passed with OCR enabled.
Across the two focused native selections, `local_cli.py` and
`local_reuse.py` reached 100% of lines and branches, `local_continuation.py`
reached 99.42% and 98.21%, and `local_incremental.py` reached 89.15% and
82.67%. The remaining gaps include a read-time checkpoint race and
failure handling during incremental history updates.

The final Python 3.14 standard gate passed with 7,470 tests, 147 skips
and 366 subtests. Compared with the plan isolation baseline, line coverage
rose from 91.58% to 91.65% (31,022/33,850) and branch coverage from
84.17% to 84.38% (11,826/14,016), 89.52% combined. The 31 new recovery
cases landed after collection. Combining the standard data with the
46-test focused run on identical runtime sources gives 31,084/33,850
lines (91.83%) and 11,872/14,016 branches (84.70%), 89.74% combined.
These figures exclude native opt-in runs. No coverage threshold changed.

| Module | Lines before → after | Branches before → after |
| --- | ---: | ---: |
| Local CLI | New → 100% | New → 100% |
| CLI dispatch | 95.45% → 98.86% | 83.33% → 96.67% |
| Analysis advice | New → 100% | New → 100% |
| Local reuse | 84.40% → 100% | 66.67% → 100% |
| Local continuation | 86.17% → 99.14% | 66.07% → 98.21% |
| Local incremental | 77.77% → 77.77% | 64.36% → 64.36% |
| Review runner | 85.59% → 85.10% | 80.02% → 79.75% |

The shared runner gained branches exercised by the optional native runs.
Keep the 95% target open for ordinary regression coverage of provider
failures, detached execution and dependency invalidation. Aggregate review
traced capture through source selection, Analysis request isolation, reuse,
private output and posting refusal. Label experiments remain test-only.

The temporary base included #412 and #414. Both shipped with 0.17.1
and are absent from the aligned 0.18.0 Towncrier draft.

#### WQ-11 — release minimum and Analysis plan qualification

The installed wheel rejected genuine OCR 1.14.11 at local preflight,
commit and workspace entry points. OCR 1.14.12 passed local preflight.
Both wheel and rebuilt sdist tests refused 1.14.11 and an unknown higher
patch before dispatch, including direct ranges with diagrams off and
GitLab preflight. Unknown or substituted assets cannot stage recovery.
The published GitLab example stays paired with its released wheel.

On Darwin arm64, checksum-matched OCR 1.14.12 passed paired requests
on all three API protocols and the Workspace CLI comparison against
controlled peers. The [supplement](../../../../compatibility/evidence/ocr-1.14.12-analysis-plan.json)
keeps the original qualification intact. Historical 1.14.11 probes still
run without granting runtime support. New candidates require the same
four cases in their own evidence. A synthetic next patch preserved the
minimum on promotion. Missing Analysis, skipped or duplicate cases,
partial or contradictory evidence and a substituted receipt failed closed.
No new upstream release, hosted workflow or paid provider was used.

Self-review replaced a runtime exception for the baseline with verified
registry data. A direct review with Analysis but no plan qualification
stopped before preview and kept plan claims out of the failure report.
The final focused checks passed 202 tests. The qualification tests and
both native probes covered all 39 changed executable lines and all 22
branches in the qualification scripts. Whole-module coverage remains
lower, including 88.38% of lines and 80.08% of branches in contracts,
71.68% and 63.89% in handoffs, and 84.62% and 62.50% in probes.

The first full run exposed two publication cases pinned to the retired
1.14.6 asset. Both now exercise the recommended patch and continue to
verify partial coverage on readback. All 20 publication boundary cases
passed. The final Python 3.14 gate passed with 7,516 tests, 147 skips
and 366 subtests. Runtime coverage rose from 91.83% to 91.91% of lines
(31,114/33,852) and from 84.70% to 84.78% of branches (11,883/14,016),
89.82% combined. No thresholds changed.

| Runtime module | Lines before → after | Branches before → after |
| --- | ---: | ---: |
| Native capabilities | 96.55% → 100% | 75% → 100% |
| Plan requests | 100% → 100% | 100% → 100% |
| Preflight | 87.43% → 93.44% | 79.17% → 85% |
| Review runner | 85.10% → 85.30% | 79.75% → 80.02% |

The standard gate covered all 11 changed runtime statements and five
of six branches. The native Workspace comparison exercised the remaining
successful plan path. With the qualification checks above, changed code
reached 50/50 lines and 28/28 branches. The 95% whole-module target
remains open for preflight, the runner and shared qualification helpers.

#### WQ-02 — alignment with v0.17.1

The original draft and execution heads reported three and nine conflicting
paths respectively against dev. The 324cf5c and deaeccd trees match.
Replaying only #415 onto 4d2f51d preserved #418, the release archive and
its indexes. The signed planning commit c9295a8 passed 78 checks before
the twelve implementation commits were replayed. A range comparison
confirmed that all twelve retained their code, tests, scripts and
qualification data. The sole active plan is 0.18.0. The GitLab example
retains the released 0.17.1 wheel and matching OCR 1.14.12 digest.

Real Git fixtures exposed two failures. A private `info/attributes`
override passed snapshot verification, and missing trees or attribute
blobs could look like unspecified attributes. Workspace now refuses the
override before dispatch and at admission. In the isolated bare view,
the reader checks ancestor policies and their local object sizes before
accepting attribute results. The new tests cover both override directions,
frozen base and head policy changes, a shared object under two names,
nested dependency files, a disconnected alternate and missing policy
objects. Git 2.56.1 passed the focused suite. Eight cases also passed
with Apple Git 2.54.0.

The verified Darwin arm64 OCR 1.14.12 passed local qualification. Its
three paired API controls and Workspace comparison matched the original
plan supplement. All 290 opt-in checks passed, including installed local
and controlled GitLab flows, reuse and Analysis. The previous Git process
counts predate the added attribute checks. No new totals are claimed.

The final Python 3.14 gate passed with 7,525 tests, 147 skips and 366
subtests. Line coverage held at 91.91% and branch coverage at 84.78%.
Combined coverage rose from 89.82% to 89.83%. The changes after replay
covered all 19 new executable lines and all 10 branches. Workspace kept
100% line and branch coverage. The repository reader rose from 88.93%
to 89.12% of lines and from 77.94% to 78.47% of branches. Its full
module remains below the 95% target.

#### WQ-12 — local Analysis failure diagnostics

The original range returned exit 1 without an admitted result. Its cause
and usage cannot be reconstructed. A bounded installed run on one selected
file in fcab616 then confirmed a primary budget stop in the local report.
The configured limits were 25,000 for review and 12,000 for Analysis.
There was no evidence tool call or admitted investigation. Actual usage
and cost remain unknown. No retry or PR update followed that failure.

On the same file and rules, OCR 1.14.12 with a loopback peer estimated
26,556 primary tokens both with and without Analysis. At 26,555 it
returned exit 1 before any primary request. At 26,556 it dispatched
the group and returned exit 0. Both controls made two Analysis requests.
The estimate is specific to the group and does not guarantee completion.
An installed CLI check with a local HTTPS peer and plan input reproduced
the failure at 25,000, then admitted one completed file and a partially
verified investigation at 26,556. These are synthetic provider outcomes.

The console, Markdown and debug summary now share a closed diagnostic.
Only one bounded, arithmetically consistent dispatch warning matching
the supplied limit can identify the estimate. The warning text, file names,
unverified findings and native Analysis stay private. A missing cause
does not authorize a retry. The full suite and the native probe cover
separate boundaries.

The final Python 3.14 quality gate passed 7,560 tests and 366 subtests
with 147 skips. Line coverage rose from 91.91% to 91.93% and branch
coverage from 84.78% to 84.82% (89.85% combined). Changed code reached
96/98 lines and 41/42 branches. The 198 focused checks, including the
installed command and real OCR with a controlled peer, also exercised
the positive primary limit notice omitted by the standard suite.
The new diagnostic module covered 70/70 lines and 28/28 branches.
The shared runner and local renderer remain below the 95% target.

| Module | Standard lines before → after | Standard branches before → after |
| --- | ---: | ---: |
| Review runner | 85.30% → 85.32% | 80.02% → 80.07% |
| Local report | 86.60% → 86.80% | 77.88% → 78.30% |
| Report model | 97.33% → 97.40% | 85.71% → 85.71% |
| Result contract | 99.44% → 99.44% | 98.68% → 98.68% |
| Review Analysis | 100% → 100% | 100% → 100% |

#### WQ-09 — Analysis calibration before final review

The installed wheel at b774e7a and OCR 1.14.12 compared 4d2f51d with
b774e7a. OCR has no standalone Analysis switch. For this experiment
only, preview identified 39 normally selected paths. Excluding them
left no primary files and 46 changed documentation and test files in
scope for Analysis. A local peer observed only Analysis requests and
confirmed a changed test was readable. This selection omits the changed
implementation and cannot qualify the feature.

Inherited Git configuration overrides caused a skipped investigation
with zero tokens. A clean process environment produced the same preview.
The real run reported zero primary tokens, 78,245 Analysis input tokens
and 1,475 output tokens. The admitted private report was partial.
The total of 79,720 includes cached input. The 20,000 soft limit did
not cap actual usage. OCR checks [accumulated usage before requests](https://github.com/alibaba/open-code-review/blob/v1.14.12/internal/behaviortask/budget.go#L50-L100)
and allows final submission after a stop. Provider cost is unknown.

The WQ-13 repeat used the same range and identical primary coverage.
Primary review was skipped with zero tokens. At a soft limit of 100,000,
Analysis reported 197,546 input tokens (including 44,288 cached) and 2,255
output tokens, totaling 199,801. OCR reported `partial` with `token_budget`.
The model also declared partial verification. The previous 120,000 proposal
extrapolated from a partial run and has no support as a sufficient budget.

The single full-range attempt used `--analysis --analysis-max-tokens-budget 0`
before the separator and `--max-tokens-budget 0` after it. Review effort was
low. Repository rules and the diagram were restored and the calibration
exclusions removed. See the [aggregate review](#wq-09-aggregate-review--2026-12-14)
for actual usage, incomplete coverage and the failed Analysis. There is
no demonstrated sufficient token cap for either stage. Do not retry automatically.

### Risks And Recovery

If Git identity, cleanup or costs cannot be proved, keep the affected opt-in
path disabled. Preserve ordinary review and existing valid notes. A lost job
cannot authenticate a previous job's private JSON. Recover only verified delivery
or a bounded failure status. Do not start a second investigation automatically.
Local recovery refs `refs/recovery/0.18.0-draft-6222614` and
`refs/recovery/0.18.0-execution-43d921e` retain the original histories.
The calibration commits b774e7a and 787f84a remain reachable through
`refs/recovery/0.18.0-execution-6cc2336` after consolidation.

### Resume Point

No unfinished in-scope repository work remains.

### Plan Fidelity Check

REQ-101 through REQ-114 are reconciled with the installed behavior, migration,
GitLab checks and release handoff. The earlier unlimited run produced no
Analysis report. Subsequent controlled failure tests document the diagnostic
fix without claiming a successful rerun.

### Reconciliation Check

Milestone 36 and the stable metadata cover only #415. The release branch
from abb1f0f advances the GitLab example to Toolkit 0.18.0, OCR 1.14.13 and
its verified Linux amd64 digest. The next development line is 0.19.0.

### Closure Gate

This prepublication snapshot closes repository preparation for the 0.18.0
release PR. The stable markers, Towncrier notes, GitLab pins and archive
belong to that PR. No stable publication is asserted here.

### Post-Close Delivery

Required [delivery](../../../release.md) outside the closed repository plan includes focused release
checks, signing, push, protected release PR checks and squash, workflow
dispatch, registry and installation verification, immutable receipt and tag
readback, issue and milestone reconciliation and authorized dev alignment.
After the release PR opens, send the landing-page session a brief on workspace
review, explicit plan comparison and the collapsible GitLab report with
synthetic examples. Site publication follows stable delivery. Preserve the
promotion head as the dev recovery point and stop on ref drift.

### Handoff Notes

No in-scope repository work remains. The protected workflow
owns external reconciliation and recovery.

## Recently Completed

- [x] 2026-12-13: Completed Toolkit 0.17.1 — binary review exclusions, context admission and OCR compatibility archive; [full archived plan](2026-12-13-toolkit-0-17-1-binary-review-exclusions-context-admission-and-ocr-compatibility-.md).
- [x] 2026-12-11: Completed Toolkit 0.17.0 — local review reuse, GitLab coverage and telemetry; [full archived plan](2026-12-11-toolkit-0-17-0-local-review-reuse-gitlab-coverage-and-telemetry.md).
- [x] 2026-12-10: Completed Toolkit 0.16.5 — preserve exact repeated GitLab findings; [full archived plan](2026-12-10-toolkit-0-16-5-preserve-exact-repeated-gitlab-findings.md).
- [x] 2026-12-09: Completed Toolkit 0.16.4 — large MR preflight and local recovery; [full archived plan](2026-12-09-toolkit-0-16-4-large-mr-preflight-and-local-recovery.md).
- [x] 2026-12-04: Completed Post-release dev alignment.
- [x] 2026-12-04: Completed Toolkit 0.16.3 — resilient incremental reviews and OCR qualification; [full archived plan](2026-12-04-toolkit-0-16-3-resilient-incremental-reviews-and-ocr-qualification.md).
- [x] 2026-12-02: Completed Toolkit 0.16.2 — incremental review efficiency, Runner compatibility and CI deduplication; [full archived plan](2026-12-02-toolkit-0-16-2-incremental-review-efficiency-runner-compatibility-and-ci-dedupli.md).
- [x] 2026-12-01: Completed Toolkit 0.16.1 — contributor intake and incremental review; [full archived plan](2026-12-01-toolkit-0-16-1-contributor-intake-and-incremental-review.md).
- [x] 2026-11-30: Completed Toolkit 0.16.0 — GitLab telemetry and local review recovery; [full archived plan](2026-11-30-toolkit-0-16-0-gitlab-telemetry-and-local-review-recovery.md).
- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
