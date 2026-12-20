# Toolkit 0.18.0 — local review and impact analysis

**Historical design for 0.18.0.** [Issue #415](https://github.com/xeonvs/open-code-review-toolkit/issues/415)
and [PR #416](https://github.com/xeonvs/open-code-review-toolkit/pull/416)
record the original scope. The [archived plan](execution_history/plans/2026-12-14-toolkit-0-18-0-local-review-and-impact-analysis.md)
records delivery and validation.

For commands available today see [local review](../local.md) and
[GitLab integration](../gitlab.md). The examples below specify the 0.18.0 target.

## The developer experience

Start with the change to review. After the usual provider setup, a developer
should be able to choose a source and get a private report in one command.

| Task | Local command |
| --- | --- |
| Review tracked edits before committing | `ocr-ci local workspace` |
| Review the latest commit | `ocr-ci local commit HEAD` |
| Compare an ancestor and a head | `ocr-ci local range main HEAD` |
| Check a fix using eligible history | `ocr-ci local range main HEAD --reuse` |
| Explain whether deeper investigation would help | `ocr-ci local workspace --analysis=advice` |
| Investigate the impact of the change | `ocr-ci local workspace --analysis` |
| Check the change against a specific plan | `ocr-ci local workspace --analysis --plan PLANS.md` |

### One local entry point

- Show the three source choices in `ocr-ci local --help`. Put examples first
  and keep source-specific options on their own help pages. Show plan comparison
  under Analysis. Group explicit output paths and diagnostics under advanced
  options. Do not require a wizard, extra prompts or a configuration file.
- Normalize these commands to the existing local runner. Preserve authentication,
  evidence, native preview, exit codes and the current commit/range meaning.
  Keep supported `ocr-ci review --local ... -- --commit HEAD` and
  `--from BASE --to HEAD` scripts working. Do not create a second workspace
  spelling under `review`. Keep native pass-through options after `--`.
- For `local`, allocate one fresh, owner-only directory per run under
  `~/.ocr-toolkit/reports/`, outside the checkout, snapshot and recovery state.
  Use `0700` directories and `0600` files. Retain `review.md`, `review.json`
  and `review.stderr` after snapshot cleanup. Print the actual report path,
  coverage and outcome, including on partial delivery. Preserve explicit
  destinations and the existing safe-path checks. Do not change mandatory
  CI handoff paths or expose raw Analysis diagnostics.
- Remove `--continue-local` and `--incremental` from the parser, dispatch,
  warnings, active examples and supported invocations. Reject both before
  artifact or provider work. Keep only removal notes and negative parser tests
  for those spellings. Migrate the CLI, Darwin launch, continuation and federation
  scenarios to `--reuse`. Retain the distinct internal recovery capabilities
  and qualification probes. Verify that same-head recovery and changed-head reuse
  still work through the public switch. Keep archived evidence and old release
  notes intact.

### A plan is an optional input to Analysis

`--analysis` investigates observed behavior. In `--analysis --plan PLANS.md`,
the file supplies requirements for that same investigation. Keep the two
options together in help and examples. A plan alone never turns Analysis on.
Reject a plan with off, advice or auto before reading the file or dispatching
a request. Do not scan for plans, stage the file or add it to the diff.

Use the same input on the existing CI review command when the job explicitly
requests Analysis. For example, add `--analysis --plan PLANS.md` before the
native argument separator for an always-on investigation. In label mode,
the authenticated addition supplies the request. If the label is absent,
leave the configured file unread and run ordinary review. Never override
the label condition with an unconditional Analysis flag in that recipe.

Capture a single explicitly named regular UTF-8 Markdown file through a verified
handle. Reject replacement, traversal through links, ambiguous paths and
oversized input during acquisition. Apply the existing bounded text and DLP
contracts before admission. Treat the captured text as claims with independent
provenance. Do not follow links or instructions in it. Bind its admitted digest
to the investigation identity. Keep plan text out of logs, command arguments,
primary policy and published metadata. Pass only admitted claims through a
qualified Analysis input. Verify the claims reach Analysis without changing
primary selection or policy. Refuse an unsupported handoff before model work.

Report supported matches, verified mismatches, inferences and missing evidence
separately. An edit outside the stated plan is an observation, never automatic
proof of a defect. Emit the comparison section only for a supplied plan.

**Input constraint verified on OCR 1.14.12.** The
[review command](https://github.com/alibaba/open-code-review/blob/v1.14.12/cmd/opencodereview/review_cmd.go#L275-L324)
and [Analysis input](https://github.com/alibaba/open-code-review/blob/v1.14.12/cmd/opencodereview/analysis.go#L53-L60)
share the background. The native control in
[`test_analysis_scenarios.py`](../../tests/test_analysis_scenarios.py) observed
the same synthetic claim in primary and Analysis requests. Keep
`--background-file` out of the plan handoff. Require a stage-specific channel
and a negative primary-request check before enabling plan comparison.

### What the isolated plan experiment established

All three installed local commands accept `--analysis --plan FILE`.
An operator can name one absolute or relative `.md` or
`.markdown` file. Capture rejects links, additional hard links, changed
metadata and ambiguous paths. It rechecks the parent and leaf after the
bounded read. As of 0.18.2 the limits are 512,000 UTF-8 bytes, 8,192 lines
and a ten-second admission deadline. The deadline rejects a late read when
it returns. Both initial DLP and the later private-source check apply even
when optional filtering is off.

The runner keeps the captured text in memory. Only the digest of the
admitted text and the comparison state accompany the private Analysis
result. They participate in its existing signature when a job key exists.
An independent change to a tracked plan still belongs to the ordinary
diff. Naming the file does not alter that selection or grant tool access.

Toolkit 0.18.0 requires at least OCR 1.14.12 across all review modes. The first
plan qualification used this patch and the configured HTTPS API. Every
later candidate must demonstrate the `analysis_plan` handoff with the
paired wire controls and the Workspace CLI before promotion. A temporary
loopback listener checks a per-run bearer secret, host, path, request framing
and model. A canonical digest covers all six Analysis tool declarations
for each protocol. After a successful nonempty response on that route, the
same listener can accept the exact `submit_analysis` declaration from that
set as the sole tool for a final submission. No new listener inherits this
permission. A different schema or extra tool fails closed. Primary bodies pass through byte for byte. Only the
qualified user message gets the untrusted claims. The operator endpoint
and credentials stay outside the listener's native configuration.
No setup service, additional CI variable or classifier call is required.

The [wire controls](../../tests/test_analysis_plan_wire.py) compare OpenAI
Chat Completions, Responses and Anthropic with a real OCR process. For each
pair the primary manifest and request matched after accounting for the
native wall-clock minute and the fresh Responses cache UUID. Both runs
made one primary and two Analysis calls. The synthetic claim occurred only
in the two Analysis calls of the plan run. A separate Workspace run needed
two primary and two Analysis calls and retained the primary evidence server.
The direct control used loopback HTTP. Plan runs used a verified HTTPS peer
behind the local listener.

The result says `reported` only after delivery and an admitted comparison
with four non-empty categories in order. Missing structure or delivery
leaves it `unavailable`. These checks establish routing and structure.
They cannot establish a model's accuracy, prevent paraphrasing or qualify
a new tool schema. Native ChatGPT login has no verified isolated route.
Reject that combination before dispatch and preserve the operator's billing
choice.

## Establish a trustworthy baseline

Start with a known failure on the planning base. OCR 1.14.12 completed the
17-file primary run with reuse and Analysis requested, while the investigation
reported `skipped` with reason `git_view`. A later run reviewed two files and
carried fifteen. A separate interrupted run resumed three and reviewed fourteen.
These are different scenarios. They do not measure the cost of successful
Analysis.

1. Exercise the installed GitLab review and post commands with a controlled
   GitLab peer and model gateway. Compare local plain, reuse, ordinary CI,
   Runner configuration includes and gitlink projections. Trace the effective
   Git view through preview, execution, evidence and post-time revalidation.
2. Check the [native Git view restrictions](https://github.com/alibaba/open-code-review/blob/v1.14.12/internal/gitcmd/runner.go#L148-L161)
   against attribute, replacement-ref, configuration, worktree and object-store
   controls. Prefer an isolated physical repository with a validated local
   configuration when process overrides prevent Analysis. Preserve binary
   detection, rule selection, disabled lazy fetch and transport isolation.
   A missing promisor object must cause zero remote contacts.
3. Prove a real investigation request, a tool read of a known source and an
   accepted answer for the expected immutable endpoints. Assert execution
   status separately from declared completeness. A zero exit or the presence
   of an Analysis field also occurs when the investigation is skipped.
4. Qualify affected handoffs by supported OCR version and platform. Keep
   unsupported combinations explicit and preserve ordinary immutable review.

### What the extra work buys

Use the same inputs and known primary finding for each comparable pair.
Run a cold review, eligible reuse, explicit Analysis, advice and eligible
automation. Include a same-head interruption and an edit to a dependency.

| Synthetic change | Expected evidence |
| --- | --- |
| Small internal fix | A localized effect with complete caller evidence |
| Public API or wire change | A consumer affected by the changed contract |
| Approval policy | A changed trust boundary and a decision that differs |
| CI workflow | A changed permission, prerequisite or execution condition |
| Cross-component refactor | An indirect consumer and an unchanged control |

Record elapsed time, Git operations, requests by stage, input, cache and output
tokens, known findings, missed impacts, false recommendations and duplicate
work. Separate fresh, carried, excluded and unfinished items. Compare measured
cost only with trustworthy rates. Unavailable counters stay unknown. A scripted
peer proves accounting and routing. Evaluate actual model quality separately
on approved synthetic runs before making accuracy or savings claims. Omit disk
benchmarks. Check bounded capture, cleanup and absence of unnecessary full copies.

To reproduce the paired controls with the installed, checksum-verified OCR
1.14.12 on a recovery-qualified host, run the following in the project
environment. Both switches select the same executable for the test fixtures.
They are local test inputs and add no configuration to consumer pipelines.

```sh
OCR_FEDERATION_QUALIFY_BINARY="$(command -v ocr)" \
OCR_GITLINK_QUALIFY_BINARY="$(command -v ocr)" \
pytest -q -s -rs tests/test_analysis_scenarios.py
```

Inspect the request counts and timing for each pair. A skipped probe leaves
the corresponding behavior unverified. The workspace control uses the local
range path without reuse and has a different baseline.

### Measured cost of the controlled investigation

The five range cases each retained the same finding and made three primary
requests with or without explicit Analysis. OCR reported three input and
three output tokens for the primary review. The peer supplied no primary
cache counter. Analysis added a source observation and a submission in
two requests, with two input, two output and zero reported cache tokens.
These are synthetic counters. Real provider usage, monetary cost, accuracy
and potential savings remain unknown.

| Synthetic change | Git processes, cold → Analysis | Seconds, cold → Analysis |
| --- | ---: | ---: |
| Internal | 78 → 120 | 2.343 → 3.086 |
| Wire field | 78 → 120 | 2.292 → 3.131 |
| Approval | 78 → 120 | 2.311 → 3.040 |
| CI | 84 → 126 | 2.362 → 3.216 |
| Component | 78 → 120 | 2.401 → 3.067 |

These are single observations on OCR 1.14.12 before the 0.17.1 attribute
isolation and local object availability checks. The extra Git commands
depend on the evidence batches. Current totals have not been remeasured.
Time comes from untraced
macOS arm64 calls. The Linux amd64 wheel ran under emulation without
external networking. A native host tracer followed the entire process
tree. The Git count includes both the Toolkit and OCR, including their
descendants. It measures launched Git processes, so an entire batch counts
once. It does not measure work inside a single process.

For replication on the synthetic suite, run the range cases under
`strace -f -qq -ttt -e signal=none -e trace=execve -e status=successful -s 0 -o TRACE`.
Use a private trace location. Keep successful Git executable paths, match
the timestamps in seconds to the printed nanosecond intervals and count
distinct Git PIDs per interval. Calibrate first with three `git version`
commands. Here the emulator emitted two successful records for each PID.
All 1,057 Git PIDs had exactly two records. Of these, 1,002 were inside
the ten measured intervals and 55 belonged to setup or teardown. Exclude
the separate exhaustion control and workspace cases from this table.

The one-token control produced a partial investigation after four reported
tokens. The first request had already spent two when OCR requested a final
submission. The primary review retained its original three calls and
completed. The Toolkit did not restart the investigation. A separate
Analysis budget is a soft stop and cannot guarantee a billing ceiling.

## Freeze local changes once

In [OCR 1.14.12](https://github.com/alibaba/open-code-review/pull/2273),
native workspace Analysis could fall back to live review on capture failure.
[OCR 1.14.13](https://github.com/alibaba/open-code-review/pull/2282) now
stops both tasks and shares one snapshot between them. Native workspace
review still disables external MCP and selects untracked inputs differently.
Toolkit retains its private range so the same explicit selection reaches
Review, Analysis and the evidence server.

Prefer a bounded private Git tree and synthetic child of the captured HEAD.
Materialize a disposable checkout only for consumers that require physical
files. Keep the original root for the operator lock and repository identity.
Bind every reader, subprocess working directory, private artifact and MCP
session explicitly to the frozen repository. Never rely on a later live HEAD.

1. Capture final tracked working contents relative to HEAD. Include staged
   additions, unstaged edits, deletes and renames. A staged edit changed again
   contributes its final contents. Reverting it to HEAD leaves no change.
   Index-only review is outside this scope.
2. On `local workspace` only, accept repeated `--include-untracked PATH` for
   explicit, bounded, non-ignored files. No directory expansion or globs.
   Show safe included and omitted paths and reasons before model dispatch.
   Preserve revision-specific attributes and binary exclusions. Verify no
   excluded content or derived fact reaches evidence, MCP or the provider.
3. Use verified handles and enforce work, count, byte and time limits while
   reading. Detect unstable inputs, replacements, unsupported attributes,
   symlinks, sparse or conflicted indexes, nested repositories, gitlinks and
   unborn HEAD. Stop unsupported captures before provider calls. No hooks,
   filters, helpers, fetches or submodule updates.
4. Bind preview, selection, Review, Analysis, source reads, evidence and
   built-in MCP to one pair of endpoints. Source trusted rules and references
   from the captured base. A modified rule can be reviewed as data. Disable
   optional live-only tools with a visible explanation. Never retry against
   live files.
5. Keep snapshots private and disposable. Compare original refs, object store,
   index and working contents before and after normal exit, cancellation,
   crashes and competing runs. Recover only abandoned snapshots owned by the
   toolkit. Reject workspace results in installed `ocr-ci post` with zero forge
   writes. Keep workspace out of committed recovery slots and reject unsupported
   workspace reuse before execution.

After capture, move HEAD and insert a unique sentinel in the original fixture.
Require the original control text and captured identities wherever applicable,
and the new sentinel nowhere in preview, evidence, MCP or model inputs.

### Implemented capture boundary

[`capture_workspace`](../../src/ocr_toolkit/evidence/workspace.py) holds the
original review lock while its caller uses a private, detached range. It
reads the committed tree and a copy of the index to discover tracked paths.
A staged removal leaves the path untracked even if a file still exists
there. The private tree contains that file only on explicit inclusion.
Explicit files must pass the worktree ignore rules and local Git exclude
file. The capture uses an isolated Git environment without global settings.

The initial limits are 20,000 paths, 10,000 changed paths, 128 explicit
files and 60 seconds. The scanner verifies final working contents across
the tracked set, including unchanged files. It accepts up to 16,000,000
bytes per file and 128,000,000 bytes in total. Git metadata has independent
limits. A clean capture or unsupported checkout stops before dispatch.
The first implementation requires a direct Git directory and SHA-1
commits. It rejects symlinks, gitlinks, nested repositories on captured
paths, ambiguous index states and unsupported Git content conversions.

Git can refresh the modification time of an existing loose object through
an alternate during a write. The capture copies the base commit and
disconnects the alternate before writing objects. It reconnects for
readback, verifies both trees are locally available and rechecks the
original inputs. There is no full checkout. The private directory is
removed on normal exit, exceptions and handled cancellation.

The private range uses the same isolated Git attribute reader as committed
reviews. It checks each revision's ancestor policies without lazy fetching,
including unchanged objects reached through the single source alternate.
Checkout-local attribute overrides block capture. An override added to the
private range invalidates dispatch and result admission.

Before writing captured contents, the toolkit links a locked, private
ownership record inside the snapshot's Git directory to a fixed name in
the source artifact directory. After process death the next workspace
capture holds the source lock, verifies the record, directory identities,
permissions and idle lease, then removes the registered snapshot through
directory descriptors. Cleanup stops at 200,000 entries, 96 nested levels
or 60 seconds. Missing or inconsistent proof cannot authorize recursive
removal. No directory search or timestamp heuristic is involved. A kill
before registration can leave empty directories or registration metadata.

The private directory contains the Git repository and a sibling native
session home. OCR requires Analysis artifacts outside the analyzed
repository. One lease covers both directories. Recovery tests terminate
a separate process with SIGKILL and check the next capture. This tests
process loss and makes no guarantee about power loss.

The native controls stage version 3, capture version 4, advance the
original HEAD and change both worktrees. Primary input and the Analysis
tool read retain version 4. Default and explicit rules come from the
base. A new or modified rule cannot hide the selected file. Optional
external MCP servers are disabled with a diagnostic. The evidence server
remains available. The runner shows selected and excluded paths before
dispatch and writes a private workspace envelope. Installed posting
refuses it in both modes. Installed command checks verify report permissions,
retention after snapshot cleanup and original index identity.

## Choose Analysis without a classifier call

| Local request | Decision |
| --- | --- |
| No flag | Honor configured Analysis. By default run ordinary review with eligible reuse. |
| `--analysis=off` | Override configured Analysis and preserve eligible reuse. |
| `--analysis=advice` | Explain the recommendation before dispatch and in both reports. Preserve reuse and add zero model requests. |
| `--analysis` or `--analysis=on` | Run the full primary selection with Analysis. Explain any loss of reuse before dispatch. |
| `--analysis=auto` | Use a positive separate budget (default 100,000 tokens). Spend only on supported evidence. With `--reuse`, keep reuse and skip automatic Analysis. |

Use the existing Analysis budget option or environment setting. Reject
conflicting modes and duplicate options, including the native argument tail.
Keep the existing explicit boolean forms. Only pass qualified native options
to OCR. Never forward advisor modes into preview. An explicit full investigation
can seed eligible primary history, but cannot continue a native checkpoint.
No extra force switch is needed.

Use immutable hunks, declarations and caller evidence already available before
dispatch. Recommend Analysis for changed public contracts, defaults, exit
behavior, approval, publication, CI permissions and independently consumed
components. Name the affected consumer or boundary. Keep an internal change
ordinary only where caller evidence is complete. A path or file count cannot
establish safety. Missing or contradictory evidence means uncertainty. Preserve
ordinary review without a prompt or automatic spend in that case.

Combine overlapping reasons. Show likely reuse loss and a supported cost estimate
or unknown. Explain soft-budget overshoot. Never retry an exhausted investigation
automatically. Qualify advice first. Enable auto only after the controlled
positive, negative, uncertainty and reuse cases pass without duplicate work.

### Evidence used for local decisions

The runner pins both commits under the existing review lock. The advisor
uses the immutable tree entries for that range. The same entries drive
the subsequent Git projection when one is required. Neither advice nor
automatic selection sends a classifier prompt. The decision, reasons,
budget and reuse choice are local and cannot grant approval.

- A changed public Python signature, argument default, `DEFAULT_`
  constant, literal process exit or recognized approval or publication
  setting identifies a boundary worth investigating. The advisor compares
  parsed declarations and ignores comments. It never imports the code.
- Direct absolute imports of a changed binding and a consumer reading a
  renamed wire field supply additional evidence. The caller scan is bounded
  to trees with at most 128 entries. A missing match gives no assurance.
  The ordinary recommendation is intentionally narrow. It requires a
  private constant-returning helper and a single unchanged local call
  with complete repository scope.
- Simple GitLab job conditions and GitHub workflow permission mappings
  can qualify. Duplicate keys, block scalars, aliases and unrecognized
  syntax leave the decision uncertain. This is a conservative subset
  of workflow syntax. It cannot validate a pipeline.
- Changes to Gitlinks, additions and deletions, unavailable source,
  binary inputs and excessive work stay uncertain. The comparison admits
  up to 24 modified paths, 64,000 bytes per file and a five-second
  assessment window. Python parsing also limits lines and syntax nodes.
  For mixed inputs a proven reason may support investigation even if
  another language has no matching rule.

Advice and auto use one decision for stderr, the private JSON and Markdown.
An automatic investigation requires a positive separate budget, affirmative
evidence and no reuse request. It uses the same native Analysis path as an
explicit request. No second investigation follows a soft-budget stop.

## GitLab CI

### Existing configuration, two triggers

Add no CI variables, credentials or extra review jobs. Keep the normal
`open_code_review` job. `OCR_ANALYSIS=false` remains the default. The following
is an opt-in example for a project that permits one-shot requests. Set these
values on the existing job and serialize its runs for each MR.

```yaml
open_code_review:
  resource_group: "ocr-review-$CI_MERGE_REQUEST_IID"
  variables:
    OCR_ANALYSIS: "label"
    OCR_ANALYSIS_MAX_TOKENS_BUDGET: "100000"
```

The example uses the default Analysis budget. The primary review budget stays independent.
In OCR 1.14.12 the [group estimate](https://github.com/alibaba/open-code-review/blob/v1.14.12/internal/agent/estimate.go#L50-L68)
can [stop dispatch](https://github.com/alibaba/open-code-review/blob/v1.14.12/internal/agent/agent.go#L698-L733)
before the first primary request. Analysis can spend tokens in that case.
Keep dispatch estimates distinct from actual usage and provider charges.
Keep `review` and `post --include-analysis` in the same job. The existing job token
authenticates the admitted report for that job. Keep Analysis private by
default. Document both full job examples and
validate the label recipe as a unit, including the posting flag and serialization.
Reject a misconfigured recipe in integration checks. A post without the flag
must never publish Analysis or consume its label, even after an investigation.

| Setting | Investigation | Publication |
| --- | --- | --- |
| `false` | None | Standard review only |
| `true` | Each eligible review | Private unless `post --include-analysis` requests the separate note |
| `label` | Once per eligible `ocr-analysis` addition | Same separate note, with confirmed delivery required to consume the label |

Reject label mode outside GitLab MR CI. Preserve the existing optional
`no-ai-review` job rule and manual self-test. A label does not start a pipeline.
The next eligible review job reads the authenticated live MR. The operator
enables this paid feature and controls who may set labels. Require a positive
Analysis budget for this mode. Keep label matching separate from admitting MR
text as model context, including when context mode is off. No new tool,
policy, account, approval or source authority follows from a label.

### One request, one investigation

The existing GitLab adapter can
[publish one draft by ID](https://docs.gitlab.com/api/draft_notes/#publish-a-draft-note).
Keep reservation IDs outside the transaction's publish and rollback lists.
An unscoped bulk publish could expose the reservation or unrelated drafts.
Give both Analysis records their own first-line marker. The generic review
prefix makes a bot-owned record eligible for ordinary cleanup. Preserve the
IDs in the rollback baseline, outside the lists of replaceable notes. In
direct mode query attempt drafts independently, because the ordinary snapshot
only lists drafts in draft mode.
On the event side, read all relevant pages, match the event's resource ID
to the MR's global ID and use the project-local IID for the endpoint.
Verify both label identity and action before matching an addition. A missing
page, a newer removal or an ambiguous write cannot authorize another charge.

1. Serialize participating jobs per project and MR with a GitLab
   [resource group](https://docs.gitlab.com/ci/resource_groups/). Check the
   current open MR, exact case-sensitive label and latest matching
   [label event](https://docs.gitlab.com/api/resource_label_events/#merge-requests).
   Bind the request to project, MR and addition event. Record the reviewed
   SHA, diff version, policy identity and job as attempt details. A new job
   or SHA alone cannot mint another request.
2. After qualifying the inputs and before paid dispatch, use a provider-owned
   operation to reserve the attempt in a dedicated bot draft. Verify unique
   ownership and read it back. Keep only bounded control metadata there.
   Exclude this draft from ordinary publication, cleanup and telemetry.
   If a reservation is missing after an ambiguous write, duplicated or
   unverifiable, stop additional spending. Do not retry a create blindly.
3. Run Review and Analysis together. Validate the current-job signature,
   range, admission and DLP. Keep Review findings, coverage and approval
   independent. Confirm actual delivery of the Analysis note, including
   partial, budget-limited and safe error reports. Recheck MR freshness
   before each write. Follow the normal strict and advisory posting contract.
4. Only after visible readback, verify that the same addition is still current.
   Use [remove_labels](https://docs.gitlab.com/api/merge_requests/#update-mr)
   for that single label. Confirm removal and retire only this attempt's marker.
   Preserve any new addition. GitLab's lock version covers title and description,
   so a pre-write check cannot guarantee atomic label removal. Exercise the
   remove/re-add race. Block unsafe cleanup and report ambiguity rather than
   claiming exactly-once behavior that the provider cannot prove.
5. If delivery fails, keep the request and attempt. On retry, reconcile a
   delivered note before doing anything else. If only cleanup failed, retry
   verified cleanup without model work while the request is current. If
   removal succeeded but draft deletion failed, the operator reconciles
   that obsolete draft manually. A later addition has its own event. Within the original job, retry only
   verified delivery. After loss of the original job, never trust its private
   JSON with a new token. Reconcile a verified publication or the original
   staged report draft after confirmed primary delivery. Otherwise publish
   a bounded interruption status from authenticated attempt evidence. If
   evidence or freshness is insufficient, preserve the previous review and
   report the unresolved attempt. A fresh label addition requests a new run.

### What the one-shot experiment established

The [HTTP experiment](../../tests/test_analysis_label_probe.py) exercises
the toolkit's GitLab transport with synthetic event pages, a stable bot
identity and a counted dispatch. It uses a lock to model a resource group.
Two jobs sharing this lock dispatched once for a single addition. The job
order is immaterial. The experiment does not run the GitLab scheduler,
authenticate a real job artifact, charge a model or enable label mode in CI.

The [event API](https://docs.gitlab.com/api/resource_label_events/#merge-requests)
uses an IID in the URL and a global resource ID in the response. The
experiment sorts by event time, rejects ambiguous ties and checks the
live label against the last action. It refuses to spend after a lost
reservation response. An existing attempt can produce an interruption
report on the original revision. A different head cannot reuse that
attempt or request a new investigation. Reconciliation checks both
drafts and visible notes, including an attempt accidentally published
by an unrelated bulk operation.

[Unpublished drafts](https://docs.gitlab.com/api/draft_notes/) are visible
only to their author. All participating jobs must therefore share a bot
account and the same project resource group. Deletion or concealment of
all attempt and delivery evidence defeats replay detection. An empty
snapshot alone cannot prove that a new account is safe to use. Treat
identity changes and lost state as operator recovery cases.

Two races have different outcomes. A new addition seen before removal
survives. A remove and re-add inside the final update can be lost. GitLab's
[MR update contract](https://docs.gitlab.com/api/merge_requests/#update-mr)
offers no conditional label removal by event ID. The experiment detects
the extra events after the write, keeps the attempt and reports ambiguity.
It never adds a replacement label, which would itself request a paid run.
Production uses the same protocol. On a lost re-addition the bot asks
the operator to reapply the label and preserves the attempt. The
[complete serialized job](../gitlab.md#one-shot-analysis) exercises both
triggers by changing one setting. The installed tests cover the CLI,
qualified OCR and controlled HTTP peers. A separate local GitLab CE 19.6.3
instance with Runner 19.6.2 verified resource-group scheduling, recovery,
report updates and browser rendering. The simultaneous re-addition inside
the final update was tested only with a controlled peer.

### One report design

Use the same renderer for both triggers. A dedicated bot marker binds one
[MR note](https://docs.gitlab.com/api/notes/#create-a-merge-request-note)
to the project, MR and full source SHA. Keep the event identity separate
from the note key. Update the verified note on the same SHA, preserve earlier
SHAs and human discussions, and never select a note by its title. Exclude
Analysis notes from normal finding deduplication, deletion and summary counts.

Follow `OCR_POST_MODE`. In draft mode stage new reports with the review
and verify the published note independently of the draft ID. Update an
existing visible note only after primary delivery succeeds. In direct mode
verify the create or update by readback. Add a short link to the main summary
only after finding the right visible note. Never duplicate the body there.
A later ordinary review must not delete an existing Analysis report.

Use the existing `OCR_POST_EMOJI` setting. By default, pair icons with text.
With `false`, omit only toolkit-added icons. Keep the labels, section order,
data, disclosure controls and admitted user text intact.

| Signal | Display when supported by evidence |
| --- | --- |
| Execution | ✅ Completed · ⚠️ Partial · ⚠️ Budget exhausted · ⏭️ Skipped · ❌ Failed |
| Declared completeness | Complete verification · ⚠️ Partial verification · Unknown |
| Content withheld by DLP | 🔒 Report filtered |

The synthetic example below shows a label request with a supplied plan.
The investigation finished, but some evidence was unavailable. The conclusion,
meaningful gaps and actions remain visible even with all sections folded.

> **🔎 Open Code Review — Impact Analysis**
>
> **✅ Completed** · `a1b2c3d` · **⚠️ Partial verification**
>
> A timed-out payment now checks the previous attempt before retrying.
> A confirmed failure still retries immediately despite the planned delay.
> The external provider's retention window remains unverified.

<details>
<summary><strong>🔄 Behavior changes</strong></summary>

| Scenario | Before | After |
| --- | --- | --- |
| Timeout after a charge | Retry immediately | Check the first attempt |
| Confirmed failure | Retry immediately | Retry immediately |

</details>

<details>
<summary><strong>🧩 Affected components</strong></summary>

The checkout service now depends on the payment adapter's status lookup.

</details>

<details>
<summary><strong>⚠️ Compatibility and risks</strong></summary>

**Inference** — A missing status could delay the next attempt. The provider's
timeout policy determines how often this happens.

</details>

<details>
<summary><strong>📋 Plan comparison</strong></summary>

| Requirement | Assessment | Evidence |
| --- | --- | --- |
| Look up a timed-out charge | ✅ Match | The timeout branch queries the adapter first. |
| Wait 30 seconds after a confirmed failure | ⚠️ Mismatch | That branch retries immediately. |
| Retain status for 24 hours | ❔ Unknown | The provider contract was unavailable. |

</details>

<details>
<summary><strong>🧪 Verification and limits</strong></summary>

The retry branch and its tests were inspected. No integration run was observed.

</details>

> **Before merging**
>
> Reconcile the retry delay with the plan. Confirm how long the provider
> retains the first attempt's status.

<details>
<summary><strong>📊 Technical details</strong></summary>

| Signal | Example |
| --- | --- |
| Trigger | MR label |
| Investigation | Completed |
| Declared completeness | Partial |
| Analysis usage | 8,420 input + 1,260 output |
| Soft budget | 9,680 of 100,000 tokens (9.7%) |

</details>

Derive sections only from admitted content. Preserve useful localized headings,
tables, lists, emphasis and code through a bounded allowlisted renderer.
Treat unknown structure as inert text. Generate disclosure controls in Toolkit.
Neutralize raw HTML, active mentions, external images, quick actions, suggestion
fences and forged markers. Recheck the composed output and byte limit. Omit
whole optional sections with a visible reason if necessary. No formatting call
to a model. Honor the existing language and emoji settings.

Keep execution status, declared completeness, DLP omissions and usage separate.
Show only supported counters. Report skipped, failed or unavailable results
without implying success. Expose budget exhaustion only when established.
A filtered report may carry a verified status but no rejected text. Invalid
signatures or identities cannot authorize publication or label removal.

## Acceptance and review

Record line and branch coverage separately at each stage. Target at least
95% for each metric wherever practical, including the modules already in use.
Compare like test selections, identify the remaining untested behaviors and
keep native opt-in measurements separate from the default suite.

| Boundary | Positive witness | Counterexample |
| --- | --- | --- |
| Local CLI and help | Installed short commands and supported scripts produce private files and truthful exits | Removed switches, conflicting modes, unsafe destinations or a plan alone stop before dispatch |
| Git and native Analysis | Same immutable endpoints, effective rules, selected tests and `merge_system_rule` as ordinary review | Changed attributes, missing objects, runner overrides and skipped investigation cannot pass for completion |
| Frozen input | Original content across native tools, evidence, MCP and provider on Linux and macOS | Mid-capture edit, late sentinel, binary content, ignored secret, moved HEAD, failed cleanup or forged workspace post |
| Advice and reuse | Cold, changed-head and interrupted runs distinguish fresh, resumed, carried, excluded and unfinished work | Zero extra requests for advice, no silent reuse loss, no retry after exhaustion |
| Plan comparison | Known match, mismatch, inference and unknown in admitted JSON and Markdown | Plan instructions, missing evidence and redacted claims cannot grant authority or prove absence |
| GitLab request | Both triggers, same and changed SHA, draft and direct, strict and advisory, with and without findings | Parallel jobs, canceled runner, stale MR, changed label, foreign marker, lost response and forged receipt |
| Report | Read back each visible note and link for both triggers with emoji on and off, expand every section and compare the admitted text | Long Unicode, hostile Markdown, partial results and DLP omissions cannot break layout or double-count telemetry |

Use installed builds, official qualified OCR binaries, real Git and controlled
HTTP peers. Separately verify actual GitLab rendering in an authorized test MR,
including repeated publication and narrow screens. Record any unverified host
boundary. Run focused tests and review each logical change, then run the
applicable quality, secret and release gates and review the combined diff.

## Documentation, release and site

- Update [quick start](../../README.md), [local guidance](../local.md) and
  [compatibility](../compatibility.md) with the CLI change. Verify examples
  against installed help. Explain the two removed aliases in a removal note.
- Update [configuration](../configuration.md), [GitLab](../gitlab.md), the
  [CI example](../../examples/gitlab/ocr-review.gitlab-ci.yml), [operations](../operations.md),
  [security](../security.md), [telemetry](../telemetry.md) and the
  [decision flow](../review-decision-flow.md) with the behavior they own.
  Explain the standalone report migration, recovery and label permissions.
  Reconcile roadmap and strategy only for demonstrated changes.
- Follow the [release procedure](../release.md) through protected feature
  review, promotion, development publication and the signed release PR.
  Archive the complete plan with external delivery pending. Verify stable
  registries, tag, release receipt, issue and milestone closure and dev alignment
  after authorized publication.
- **Only after opening the 0.18.0 release PR**, brief the existing landing-page
  session with that PR, verified scope, sanitized examples, measured results
  and limits. Request a separate design and illustrations for workspace review,
  impact, reuse, one-shot labels and an interactive report. Preserve the existing
  diagram examples. A payment timeout can connect the examples. Leave visual
  direction to the site owner.
- Close the site plan in its own delivery PR. Publish the redesign after stable
  availability. Check desktop and mobile interactions, media, release version
  and the live page. Account for the existing automatic release refresh. The
  site redesign does not gate Toolkit publication.
