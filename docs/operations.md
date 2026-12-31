# GitLab review operations

See [review limits and cost checks](review-limits.md) for selection, independent budgets and delivery limits.

For local Markdown artifacts and console output without forge acquisition or publication, use the
[standalone local review](local.md) provider. After confirming delivery, `ocr-ci local` prints
the saved report path. If automatic output setup fails, check that
`~/.ocr-toolkit/` and its `reports/` directory are physical, owned by your
account and mode `0700`. Keep reports outside the worktree and recovery
state. Workspace results are private and cannot be passed to `ocr-ci post`.

This guide is for developers and CI operators who connect Open Code Review Toolkit to a GitLab merge-request pipeline and need to understand what happens after the first review. Installation and the [production bot recipes](gitlab.md#production-bot-configuration) remain in `gitlab.md`; the complete environment contract is in [configuration.md](configuration.md), and enriched acquisition is in [bounded review context](review-context.md).

OCR behavior below refers to the exact recommended release in the
[compatibility manifest](../compatibility/ocr-support.json) for this toolkit revision.

## How Analysis reads Git

With explicit or label-triggered Analysis, a GitLab job compares the original review preview
with a second preview in a disposable repository. Both must select the same
files and exclusions. The toolkit verifies the commit range, patch and binary
classification before starting the model. The extra preview makes no model
request. Analysis itself can make several requests and has its own soft
`OCR_ANALYSIS_MAX_TOKENS_BUDGET`. Even if the primary token budget stops
OCR from scheduling the first review group, Analysis can still use tokens.
Check the primary limit before retrying a failed review.

The private repository reads local Git objects through a single verified
alternate. It has a detached HEAD, its own index and a generated configuration.
It copies bounded selection metadata and leaves the source checkout untouched.
The built-in evidence server continues to use the original review's private
store. The toolkit disables lazy fetching and Git transports. It removes the
private repository with the review session.

Local commit and range reviews support a direct checkout or a linked
worktree with a verified backlink and a common non-bare checkout. Keep the
common checkout accessible for the entire run. Linked worktrees with `include` or
`includeIf` in the common or per-worktree Git configuration cannot use this
isolation. The private view reads
common attributes, exclusions and shallow boundaries, and uses the effective
`core.ignoreCase` when Git enables per-worktree configuration. For a separate
Git directory, use a direct checkout of the same revision. A shared
object store with its own alternates, a system attributes file or an unknown
`git var GIT_ATTR_SYSTEM` location prevents isolation. A changed private view
invalidates the result. Inspect the job diagnostic before retrying. Running
the ordinary job with `OCR_ANALYSIS=false` keeps the standard review path.

Check `toolkit_analysis.status` separately from primary coverage. The report
is private unless the same job runs `ocr-ci post --include-analysis` with
its job token. A completed investigation can declare partial verification.

For partial or failed Analysis, `toolkit_analysis.stop_reason` can identify a
token limit (`token_budget`), a round limit (`max_rounds`), repeated empty
rounds (`empty_rounds`), a context compression limit (`compression`),
a timeout (`timeout`) or cancellation (`cancelled`). It can also identify
input or storage problems (`context_limit`, `git_read`, `preparation`,
`artifact_location`, `result_write`) and provider responses (`provider_access`
for 401/403, `provider_limit` for 429, `provider_request` for other 4xx,
`provider_server` for 5xx). Check access, provider limits or service health
before spending more tokens. On failure, `submission_status` separately
distinguishes `not_submitted` from `rejected` when OCR confirms either state.
The console, local report and separate GitLab note show the same explanation. Missing,
unrecognized or conflicting signals leave the field absent and the reason
unavailable. The diagnostic never includes native error text.

`toolkit_analysis.report_filter` explains a review-time body decision. An
`edited` report includes the number of quoted plan units omitted. A
`withheld` report identifies data protection (`dlp`), a protected plan match
(`plan_quote`) or unfinished verification (`verification_incomplete`). Older
handoffs with only `report_state: filtered` show a neutral notice. If GitLab
publication rejects the checked report or the assembled note, the note uses
a publication notice. An ordinary note size limit has a separate notice.

## Recover a label request

The [serialized job](gitlab.md#one-shot-analysis) reserves an addition with
a private bot draft before dispatch. Do not bulk-publish or delete these
drafts. Keep the same bot identity. Even direct posting needs draft access.

- If publication fails, leave the label and attempt in place. Retry posting
  in the original job while the signed result is available. A later job can
  reconcile a visible note, publish the verified draft staged after primary
  delivery, or report an interruption without running the model again. It cannot certify the lost review or approve the MR.
- After confirming a visible report, including a partial or failure status,
  the bot checks the event again and removes only `ocr-analysis`. A changed
  SHA, unclear ownership or uncertain event history stops recovery. Check
  the MR, job output and bot drafts before requesting another run.
- A re-addition detected before removal survives. GitLab removes labels by
  name, so a concurrent re-addition during that write can be lost. On a
  conflict the attempt stays and the job asks you to reapply the label.
  **Reapply only if you want another paid run.** The bot never restores it.
- If the label is gone but deleting a draft failed, the next job has no
  active request to clean up. Verify the event, SHA and visible note first.
  Remove only the confirmed obsolete bot draft. A new addition ignores
  abandoned drafts from earlier events.
- Changing bots or losing all attempt and note evidence defeats replay
  detection. Stop the job and reconcile provider state before resuming.

## What one review run publishes

The summary can also include one optional flowchart or sequence diagram.
`OCR_REVIEW_DIAGRAM_MODE=on` requests expanded output by default; `spoiler`
collapses it and `off` suppresses it. A missing, invalid or failed diagram does
not change findings, coverage or approval. See [the diagram contract](diagrams.md).
Technical details show its explicit state and the independently admitted
immutable base-to-head range once, with a separate reviewed commit only when
the range is unverified or the identities differ.

The toolkit reads the previous OCR-owned notes and discussions before it writes anything. It fingerprints new findings, removes findings already owned or suppressed by reviewers, and publishes:

- inline GitLab discussions when a finding has a valid diff position;
- bounded fallback notes when GitLab cannot accept a position, for example after relevant lines moved outside the current diff;
- one `## Open Code Review` note whose single bold outcome line combines review health with the published, omitted, or reviewer-suppressed finding state; incomplete coverage and warnings remain explicit below it, with operational posting, commit, token/tool, and used-MCP metadata under a collapsed technical-details disclosure.

Category and severity belong to each individual finding, not to the review
outcome line. They use private-safe text labels by default. Operators may opt in
to static Shields.io images with `OCR_POST_BADGES=shields`; only closed,
normalized OCR enums enter the fixed-host URL and the same label remains as alt
text. If only one field is present, the image path uses an explicit `category`
or `severity` label rather than an ambiguous value-only badge. Unknown metadata never becomes a URL. Because rendering can contact an
external image service directly or through a GitLab proxy, keep text mode for
installations that must avoid that disclosure or dependency.

An actionable GitLab suggestion is stricter than an ordinary finding. The
toolkit reads the exact reviewed head blob and requires `existing_code` to
match the stated inclusive line range before it renders a replacement fence.
Publication DLP admits horizontal tab only in the `existing_code` and
`suggestion_code` fields; all other control/format characters remain blocking.
When the public projection is incomplete, posting preserves prior review state
and reports publication filtering separately from the original OCR coverage.
For this comparison CRLF and CR are normalized to LF and one optional terminal
newline is ignored. The replacement must describe one contiguous edit: a
fabricated ellipsis bridge, unified-diff-prefixed text, unsafe Markdown fence,
quick action, invalid range, or unavailable source suppresses only the
actionable fence. The explanatory finding remains visible with a bounded reason
that does not reproduce repository content. Exact no-op suggestions are also
suppressed.

Before applying `OCR_MAX_POST_COMMENTS`, GitLab posting discards empty
comments, text without a Unicode letter and standalone `placeholder`,
`TODO`, `TBD` or `N/A` markers, ignoring case and surrounding punctuation.
An explanation mentioning one of these words stays intact. The job logs
`reason=stub_content` and a count. The summary warns about discarded
comments separately from severity totals and limit omissions. Any such
discard blocks automatic approval and preserves previous findings, including
on a rerun that returns only placeholders.

`OCR_MAX_POST_COMMENTS` defaults to 100 individual findings per GitLab
review in both draft and direct mode. Set it to `50` to keep the previous
limit or `0` to omit all individual findings. Values above 200 are capped
at 200. Negative or malformed values produce a warning and use the default.
The summary and the separate omission notice do not consume finding slots.
For 101 eligible findings at the default, the first 100 proceed to delivery
and the summary records one omission. The notice reports the eligible
count, limit and excess. Omissions block automatic approval.

Publication reporting keeps three stages separate: OCR manifest coverage,
publication-DLP projection, and GitLab posting outcomes. A complete OCR run stays
complete when DLP omits a finding or field, while the shared heading becomes
`Analysis complete; output incomplete`. Native partial, failed and budget-limited
states take precedence; omission of the optional diagram alone does not change
publication health. Posting counts describe admitted
findings; DLP omission totals and their bounded overlapping source-class counts
are shown separately. Previous comments are preserved with the actual incomplete
stage reason instead of being replaced by a falsely clean review.

When a changed Git submodule pointer is safely separable under the qualified
OCR executable, the toolkit reviews only the selected ordinary files.
The summary labels effective repository coverage **partial** and gives path-free
ordinary-file and changed-pointer counts. OCR's native `complete` manifest then
means only that its selected ordinary work completed. The pointer and submodule
contents remain unreviewed; the toolkit does not initialize or fetch a
submodule. No setting or MCP tool has to opt into this behavior. A partial
repository review cannot automatically approve, delete previous finding
threads, or resolve `/ocr resolve` discussions. Findings on skipped pointers
or files outside the selected ordinary set are rejected before publication.
If preview selects no ordinary files, `ocr-ci review` exits 2 without starting
the model; `ocr-ci post` publishes an advisory note with the same closed
coverage counts and exits 0, or 1 with `OCR_STRICT_POSTING=true`. Unsafe or
unqualified gitlink forms also stop before the model and never claim coverage.

`OCR_DLP_ENABLED` defaults to strict `true`. Exact `false` disables context,
federation and publication DLP for that run, emits a prominent warning in the
summary and Technical details, and makes automatic approval unreachable. It can
expose sensitive content through service/model egress or GitLab publication, and
the toolkit cannot retract prior egress or writes. Diagnose locally with
`ocr-ci review --local --debug-dir PATH` before using it. Invalid values fail before
OCR; unset, empty and whitespace-only values keep DLP enabled. Non-DLP bounds,
identity, evidence, cleanup and posting transaction gates remain active.

### Investigate high token use

Start with one job and one source SHA. Compare the Review summary's
input, cached input, output and coverage with the separate Analysis
report. Cached input is a subset of input. A missing cache count leaves
cache savings unknown. Check the provider's usage and rates before
estimating charges. The [offline report](telemetry.md#cost-and-model-coverage)
aggregates published results and cannot reconstruct every retry.

Use the tool counts to identify repeated reads and searches. They do
not measure tokens per call. Follow-up requests may repeat earlier
messages, tool responses and definitions. Compare similar changes and
check unreviewed files and missed findings alongside costs.

Each fresh GitLab review checks the MR range again. A disposable runner
cannot carry [local reuse](local.md#review-a-fix-after-an-earlier-review)
to a new checkout. Keep private sessions, results and identity keys out
of GitLab caches, artifacts and comments. An existing bot summary cannot
establish dependency coverage for a new job.

`OCR_MAX_TOKENS_BUDGET` can set an aggregate input-plus-output token ceiling for the OCR diff review. The default `0` is unlimited. A positive ceiling is approximate rather than a hard billing cutoff because already-running work may complete; when it stops further dispatch, completed findings remain publishable and unreviewed files stay explicit as budget-attributed failed coverage. Such a run is partial and cannot automatically approve.

Analysis stays off by default. Starting with 0.18.2, omitting
`OCR_ANALYSIS_MAX_TOKENS_BUDGET` gives an enabled investigation a soft
budget of 100,000 tokens. Earlier releases defaulted to unlimited. An
existing explicit `0` keeps unlimited explicit Analysis. Remove that
override to use the new default. Local auto and GitLab label mode
accept the default and reject zero. The primary review limit is unchanged.
The investigation can add one concurrent model request. Check its own usage
and status in the private result JSON. A completed investigation provides no
evidence that the main review covered every file.

This aggregate budget is separate from both OCR's prompt/context `max_tokens` ceiling and the provider request's completion/output cap. The toolkit does not add an environment alias for OCR's prompt/context control. `OCR_LLM_MAX_COMPLETION_TOKENS` defaults to unset and, when set, overlays only the protocol-specific output field. The qualified inherited OpenAI value is 16,384, including grouping requests; [compatibility history](compatibility.md) records earlier values and their exact versions; an explicit toolkit override applies to all requests. A gateway may reserve cost against that requested maximum before generation even when the eventual response would be short. The `/models` capability value does not reveal an account spending limit or reservation policy, so the toolkit never selects the cap from it automatically. Set an explicit cap only from the deployment's provider/model contract when that deployment must not change with the qualified OCR version; the toolkit does not recommend or hardcode a provider-specific value.

`OCR_REVIEW_EFFORT=medium` is the toolkit default for the qualified OCR release and permits two review rounds; `low` permits one and `high` permits three. OCR multiplies its 15-minute subtask base by those rounds, yielding 15/30/45-minute limits; the GitLab example's 45-minute job timeout accommodates the largest preset. This is a review-depth choice, not one of the three token controls. OCR first groups related changed files and may make group-filter requests; additional rounds can add requests, latency, and cost, but may stop early when they add no finding. OCR can group related files locally or request a partition from the model. File relationships, size and prompt limits can change the final groups even at the same file count. The published GitLab example separately passes `OCR_MAX_TOOLS=0`, selecting the embedded template default `100`. Omitted and zero use `100`; `1-49` normalizes to `50`, and explicit `50`, `75`, `100` and `125` are applied as requested. Exhausting the effective limit, an aggregate budget stop, or incomplete manifest coverage remains explicit and approval-ineligible; increasing either effort or tools is never a way to hide partial coverage.

When GitLab publishes a summary for incomplete native review coverage, it shows covered items over selected items near the outcome. The numerator includes native completed and reused items. Failed and waived items stay in the denominator, excluded files remain outside it, and missing validated coverage is shown as unknown. Posting and repository coverage retain their separate meanings.

The outcome wording distinguishes skipped, complete, complete-with-warnings, incomplete, token-budget, and failed reviews while preserving the finding state in that same line. A complete clean review is visibly positive; a complete review with findings or only reviewer-suppressed findings is neutral; warning, partial, budget, and failed states never look clean. Findings withheld by the posting limit remain counted even when the limit allows no individual finding note. Recommended focus areas ranks only its copy of already-published findings by the closed severity, category, safe repository location, and stable-identity order before its existing display cap; inline and fallback discussion order, suppression, counts, security focus, and approval policy remain unchanged. OCR manifest failures provide the canonical failed-file receipt; legacy warnings are a bounded fallback, and `summary.files_reviewed` is never treated as proof of successful coverage. Technical details label the aggregate as all OCR tool calls and retain the existing inline format while listing every admitted non-zero count for the closed native/context/evidence review set. An empty admitted list produces no tool-call line. The counts describe review activity, not per-tool token consumption: one read or search can return a different amount of context from another. Dynamic external tool names remain private; reconciled MCP-server attempt totals stay in their separate aggregate, and completed built-in evidence `summary`/`list`/`get` plus dedicated `search`/`coverage` counts appear only after action-receipt v3 accounts for every MCP-received or OCR-preparse attempted call. Failed and malformed attempts remain private, cannot appear as completed evidence, and cannot satisfy the mandatory summary. Zero completed action counters, unattributed attempts, queries, scopes, IDs, token counters, and configured-but-unused MCP servers are omitted. A present but incomplete or invalid receipt is rejected before prior comments are inspected or normal findings are published; an absent receipt selects the compatible direct-posting path only outside GitLab CI. Token usage renders only validated input/output/cached/reasoning/total/derived-other buckets; malformed or contradictory counters are unavailable and unknown provider keys are not published. Status and aggregate semantic-category emoji are enabled by default and can be disabled together with `OCR_POST_EMOJI=false`; finding labels remain text unless their separate badge mode is enabled.

When a fully validated current receipt records an actually unprotected target, the summary identifies its selected profile after the primary status line. `auto` says the target was unprotected, shows the captured protected policy anchor's full P SHA, and states that automatic approval was unavailable (comment-only); explicit `unprotected` retains *The target branch was not protected in GitLab. This review ran in limited, comment-only mode.* It appears without replacing or reclassifying clean, findings, warnings, partial, budget-stopped, failed-result, or publication-filtered outcomes. The limitation is a trust and approval boundary, not a coverage result. A protected target has no unprotected-target line; old, malformed, or contradictory receipts cannot assert the new protected authority.

## Current MR freshness

During GitLab model execution, the toolkit checks the MR every 60 seconds
by default. Set `OCR_REVIEW_FRESHNESS_SECONDS` to an integer from 1 to 86400
or to 0 to disable these reads. Each check normally uses three GETs, or five
with a separate default policy branch, under one 30-second deadline. Local
reviews make no such requests. A failed read leaves the review running.
Only the publication gate checks the ancestry of a moving separate policy.

Confirmed drift, closure or merge stops OCR, its Analysis and MCP children.
The job keeps the previous review. A completed review can still become stale
before posting. Both paths log a single `[ocr-ci] review-spend` line with
the outcome, reason and token total or `unavailable`. A missing total does
not imply zero cost. For selective recovery see [exit 77](gitlab.md#retry-a-review-after-the-target-advances).

The ordinary receipt keeps source H, current MR diff base/start/head/version, actual
target branch/T/protection, and selected policy project/branch/P/protection/mode
separate. Posting checks the authenticated current tuple before each current
result write, draft publication, old-note cleanup, and eligible approval. A
source move, retarget, changed target head or protection, or changed diff
identity makes the captured code review stale. It does not replace the earlier
valid review or reconcile its notes as though the old result described the new
MR tuple. Missing or contradictory provider data fails closed with an
unavailable/stale outcome; a valid empty diff is different from missing diff
data.

For `auto` with an unprotected actual target, the same still-protected default
policy branch may advance normally after P was captured, if bounded isolated Git
proves P is an ancestor of its new head. A shallow graph gets one bounded
depth-128 history fetch before the proof is retried. The completed review
remains bound to captured P and does not claim that P is latest. A changed
default selection, lost protection, replaced authority, non-fast-forward
rewrite, or ancestry that still cannot be proved stops publication.
A protected actual target is also its own code target, so its advancement makes
the code tuple stale. These pre-write reads cannot eliminate a provider-side
race between validation and mutation.
After GitLab publishes a draft, its draft ID does not prove the identity of the
visible note for rollback. A change detected mid-publication stops later writes
and returns a visible failure, but already published current-run notes may remain
beside the preserved previous review. GitLab's current state and its approval
reset policy remain authoritative.

## Automatic approval lifecycle

`OCR_AUTO_APPROVE=true` is the default. Approval is a separate transaction only
after every current review note publishes. A review is eligible only with a valid ordinary receipt for a protected actual target, enabled DLP, a supported complete manifest, no excluded immutable changed paths, reused work, warnings, failures, waivers, token-budget stop, or omitted findings, no used advisory federation tool or uncertain federation accounting, no degraded metadata, no DLP-rejected selected source, no required context degradation, no admitted remediation context, and at most three findings. Receipts v9–v13 and v15 retain their historical readback contracts and cannot publish or approve a new current review; v1-v8 remains unsupported. The ordinary receipt binds the current MR diff and source H, the complete selected/excluded ordinary-diff partition, actual target T/protection, selected policy authority P/protection, merge-request author ID, context mode/state, DLP mode, per-source completeness/degradation, admitted-mutable state, fixed context-tool use, mandatory evidence state, content-free federation reconciliation, stage-aware publication DLP, and cleanup. An actually unprotected target is structurally ineligible: orchestration does not call the approval executor, regardless of `OCR_AUTO_APPROVE` or whether the policy authority is protected. Unused federation services and successful `review_read` use do not independently block approval for protected targets. `private-sanitized` remains eligible only when its canonical publication/approval projection is byte-equivalent; `publication-filtered` is partial and ineligible. Complete `metadata` context, complete non-remediation enrichment, and the built-in evidence/context MCP do not independently block approval on a protected target. Every finding must have
severity exactly `low` and category exactly `style`, `documentation`, or
`maintainability`. A complete zero-finding review is eligible. Four findings,
malformed metadata, or any other severity/category are not eligible.

Ordinary receipt v16 keeps the original failed-call count. GitLab Technical
details and the job log also report qualified missing-file and past-end reads.
For automatic approval, only executable bytes matched to the release asset
tested for this behavior qualify. A different build of the same version
retains the failure.
Only these verified read misses and verified optional diagram failures are
deducted from tool failures for approval. A read miss can leave relevant context
unexamined. Review and post must use the same toolkit version.

The summary keeps one automatic approval state and its first applicable
reason. An otherwise authoritative protected review with automatic approval
enabled may also list other blocking conditions. Exclusions and their effect
on coverage appear together. The findings entry uses the original findings
before reviewer suppression and the posting limit.

Before writing, the toolkit repeats the [current-MR freshness check](#current-mr-freshness) for source H, target branch/T/protection, diff base/start/head/version, and policy branch/P/protection. It also requires an open MR, the same positive author ID, `detailed_merge_status` outside `checking` and `approvals_syncing`, and a non-null `patch_id_sha`. If the authenticated toolkit user is that author, self-approval is skipped without a write. Otherwise it passes the exact reviewed H to GitLab's approve API and confirms the authenticated user, exact SHA, and unchanged non-bot author in post-write approval readback. A moved or unverifiable identity before the write skips approval; a post-write mismatch fails closed and leaves GitLab's existing approval state untouched.

Approve and summary-update writes are not retried after timeout, connection
loss, 5xx, or another ambiguous response. GitLab remains
authoritative for eligible approvers, required groups, Code Owners,
protected-branch rules, and password or SAML reauthentication. A provider
rejection or ordinary approval-management failure does not retract an already
published advisory review. A stale or unverifiable identity before the approval
write stops the current publication, preserves the previous review, and returns
nonzero; published draft notes may remain visible because the draft publication
response does not establish their visible-note IDs.

The summary records exactly one bounded state: `approved`, `not eligible`,
`disabled`, `skipped`, or `failed`. With advisory `OCR_STRICT_POSTING=false`, an
ordinary approval-management failure leaves the published review successful but
visibly failed; with `OCR_STRICT_POSTING=true`, it also returns a nonzero exit
code. Identity drift and uncertain current publication return nonzero in either
mode.

The transaction is deliberately add-only because GitLab's unapprove endpoint
cannot bind removal to an immutable reviewed SHA at mutation time. The toolkit
therefore never removes an existing approval, even when the authenticated bot
user approved earlier. An unprotected-target or retargeted MR receives no new
approval from that run, but a prior approval can remain visible depending on
GitLab's reset settings; it does not authorize the new tuple. Ineligible,
partial, skipped, older-receipt, and disabled runs do not make an approval write.
Configure GitLab's project-owned reset or invalidation policy when approvals
must be withdrawn after commits or retargeting. Human discussion replies remain
ownership boundaries for notes but do not independently block approval.

## Discussion lifecycle

```mermaid
flowchart LR
    finding[OCR finding] --> position{Valid diff position?}
    position -- No --> fallback[Fallback MR note]
    position -- Yes --> open[Open OCR discussion]

    open --> action{Reviewer action before rerun}
    action -- Same revision and no action --> replace[Replace after successful complete rerun]
    action -- New revision and no action --> proof{Exact finding and location verified?}
    proof -- Yes --> retain[Keep prior thread and count repeat]
    proof -- No --> eligible[Keep prior thread and apply posting limit to current finding]
    eligible -- Within limit --> position
    replace --> open
    action -- Human reply --> owned[Human-owned and suppressed]
    action -- Resolve in GitLab --> resolved[Resolved and suppressed]
    action -- OCR command --> command{Command}
    command -- suppress --> suppressed[Open and suppressed]
    command -- resolve --> pending[Resolve requested]
    pending -- Publish succeeds --> resolved
```

If posting fails, the transition does not complete: the previous review and every human-owned, suppressed, or resolve-requested discussion keep their prior state. Matching findings remain suppressed on later runs.

An untouched open OCR discussion is bot-owned. With a validated review receipt, a successful rerun replaces the summary and keeps published findings, even when the new review misses them. The summary flags unmatched bot findings on this revision, including discussions GitLab has moved to the current head. They block automatic approval for this run. Check the code before resolving a discussion. Earlier-version discussions stay in the MR. Once a person replies, the discussion becomes human-owned: the toolkit preserves the complete conversation and suppresses a finding at the recorded inline position on the same diff version or with a compatible fingerprint across revisions.

A discussion resolved with GitLab's normal Resolve action is also preserved and suppresses a matching future finding. The toolkit never reopens a discussion.

## Reviewer commands

Reply inside an OCR-created discussion with exactly one command. Commands are case-insensitive, but the whole reply must contain only the command and optional surrounding whitespace. A command inside prose or a code block is ignored. If reviewers post several recognized commands, the newest one wins. Bot and GitLab system notes cannot issue commands.

| Command | Discussion after the command | Matching finding on future runs |
| --- | --- | --- |
| `/ocr suppress` or `@<live-bot-username> suppress` | Remains open | Suppressed |
| `/ocr resolve` or `@<live-bot-username> resolve` | Resolved after the next successful posting transaction | Suppressed |
| Ordinary human reply | Remains in its current state and becomes human-owned | Same-version position or compatible fingerprint suppressed |
| GitLab Resolve action | Resolved | Suppressed |

The mention form uses the username returned by authenticated `GET /user`; no configured username is trusted. A GitLab username may contain punctuation, so a bot named `mr.bot` accepts the exact reply `@mr.bot resolve`. A typo such as `supress`, a different mention, or `@mr.bot retest` is not a lifecycle command.

The command is applied when the next pipeline reads the discussion. `/ocr resolve` and its mention equivalent wait until all notes created for the current review have published successfully before resolving the old discussion. A failed run therefore does not close it prematurely. The toolkit does not receive comment events, so use GitLab's retry UI/API for a no-commit rerun; a comment-triggered rerun requires a separately deployed Note Hook receiver.

`/ocr keep` and `/ocr skip` are no longer supported. An existing reply containing an old command still counts as an ordinary human reply: its conversation is preserved and matching future findings remain suppressed, but it does not request automatic resolution.

## Will OCR report the same bug again?

Every OCR note contains an invisible toolkit marker and a stable finding fingerprint. The current fingerprint combines the repository path, normalized finding text, and the existing-code fragment when OCR supplies one. This lets suppression survive an ordinary line shift. Backward-compatible fingerprints keep review decisions made by earlier toolkit versions usable.

When posting with a validated review receipt, for an untouched published inline root from an earlier diff version, the toolkit
compares its exact finding digest (including severity, suggestion and code whitespace)
and its position. The same head, path and line can qualify after a version-only
change. Across distinct heads, both regular files must be available locally
within the per-file 128 KiB and shared lookup budgets; missing objects are
never fetched for this proof. An unchanged file at the same line qualifies.
When GitLab supplies an original position, its current projection must also
point to the current head, the same path and the line of the new finding.
A stale head or a different projected line leaves the original discussion
intact and lets the current finding appear.
If GitLab returns only the current position, the toolkit requires identical
old and new file contents at the same path and an exact match at the
reported line. A new finding on that line can still be published.
On a retry, fallback notes with verified exact identities can also match.
Legacy fallback notes without those identities are preserved but can repeat. In a changed file the anchor must be unique in both
blobs and its entire range must belong to a matching prefix or suffix. If OCR omits the line, an exact retry on the same revision can match after
location remapping. A later push can still produce another note. A suggested edit must still be actionable at the current location. Old notes
without an exact digest, ambiguous or unavailable source, and changed findings
remain eligible for publication. The summary counts retained findings before the
posting limit. Existing threads remain visible if the new run fails.

An ordinary reply keeps an unresolved current finding open and blocks
automatic approval even if the retry misses it. A resolved thread or an
explicit suppression has different semantics. For a shortened review,
[check the parent evidence](gitlab.md#experimental-file-reuse) before retrying.

For reviewer-touched threads, suppression checks the inline position on the same
diff version and compatible fingerprints across revisions. Within the same diff version a new finding anchored to the same recorded path and line is suppressed even if its text changes; elsewhere, the fingerprint prevents ordinary line movement from bypassing the decision. Suppression is intentionally not a permanent rule for an entire file: a materially different explanation, code fragment, path, or duplicate occurrence at another location can become a new finding and receive a new discussion. When identical findings occur more than once, occurrence-aware fingerprints prevent suppressing every occurrence after a reviewer acts on only one of them.

## Posting modes and blocking behavior

`OCR_POST_MODE=draft` is the safe default. Every position-bearing inline create receives a separate cryptographically random write marker before `POST /draft_notes`. A valid success records the returned positive draft ID. If the one create is ambiguous, the toolkit performs one complete bounded author-bound `/draft_notes` read and recovers a single matching draft ID only when the marker, author, submitted body and position agree. Missing, duplicate, foreign, edited or incomplete results cause no retry and no fallback. Current-run draft IDs are published exactly once, and replaceable notes from the previous successful review are removed only after every publish succeeds. Draft mode avoids exposing an incomplete review during creation, but GitLab does not provide atomic bulk publication.

`OCR_POST_MODE=direct` is an emergency compatibility override. Position-bearing `POST /discussions` uses the same independent marker and one complete bounded reconciliation read after ambiguity. Recovery requires exactly one toolkit-owned inline root with the expected author, body and position, a positive note ID and a bounded discussion ID. A reply or edited note cannot confirm delivery. Explicit current-run discussion identities participate in rollback. Direct mode remains non-atomic, so prefer `draft` for normal CI.

If GitLab accepts an inline create but its response is lost, truncated or
undecodable, the bot checks the appropriate listing once without another
create. All pages and GET retry delays in this reconciliation share a
25-second budget. A longer `Retry-After` leaves delivery unconfirmed.
The bot applies the remaining budget to each read of the status line,
headers, body and chunk trailers. A retryable response is closed before
the next attempt without waiting for its body. The bot rejects late
responses when control returns from the transport. DNS and connection
setup can still outlast the remaining budget.
Keep the runner's overall job timeout and check visible notes before
restarting a job that lost its connection.

`OCR_STRICT_POSTING=false` is the advisory default for eligible posting outcomes and authenticated static statuses. Errors without a provably current review identity, invalid results, stale identities, and ambiguous draft publication return nonzero even in advisory mode and remain visible in the job log. Set `OCR_STRICT_POSTING=true` when OCR review is a required merge gate so eligible posting or approval-management failures also make the job fail.

## OCR diagnostics

Before dispatching a review, Toolkit launches the built-in evidence server
with the configured interpreter, arguments and native working directory.
The `OCR evidence preflight: ready` line reports `handshake_ms` through
the first tool listing. The probe allows 25 seconds for launch, initialization
and discovery, leaving five seconds of margin against OCR's 30-second limit.
Failure stops dispatch before model work or one-shot label reservation.
The probe makes no tool calls. Its private receipt is discarded before OCR starts.

The server loads evidence and any configured context on the first tool call.
An unavailable or invalid store still prevents tool execution. For a native
`server-start-failed` warning, check the adjacent `cause` field.

| Cause | What to check |
| --- | --- |
| `init-deadline` | Compare the probe time with runner CPU contention and cold start latency. |
| `process-exited` | Check the interpreter, installed package and runner termination events. An explicit native exit status also yields `exit_code` (1–255). |
| `stdout-closed` | The response stream ended early. Check process lifetime. |
| `protocol-error` | Check the installed server version and tool inventory. |
| `unknown` | The error was unrecognized or observations conflicted. |

When available, `OCR evidence MCP startup` summarizes the native server's
private action receipt v5. `process_started` counts entries into the serve
loop. `store_loaded` counts successful loads of all required stores.
`evidence-io`, `evidence-invalid`, `context-io` and `context-invalid` count
failures by source and class. Timings are maxima across sessions.
`tools_list_ms` and `store_ready_ms` run from server entry to the first
flushed list and successful load respectively. The latter includes waiting
for the first call. Use `store_read_ms` for the read and validation alone,
including failed attempts. Without the matching event, zero means unobserved.
These diagnostics never establish that a model used evidence.

On the first planned GitLab review after an upgrade, use a representative
large MR on the affected runner. Check three observations from that same job.

1. The preflight reports `handshake_ms` below 25,000. A failed probe stops
   the review with exit 2 before reserving a one-shot Analysis request.
2. The native startup line shows a positive `store_loaded`. Compare
   `tools_list_ms` with `store_read_ms` separately. Fast discovery can
   still be followed by a slow or failed first call.
3. Confirm that Toolkit admitted the review with a completed evidence
   summary. If you requested Analysis, check its own completion status in
   the separate report. An advisory green job alone proves neither outcome.

Keep the server and runner on the same wheel. The updated reader accepts
older private action receipts, but the previous reader cannot read v5.
When rolling back, restore the previous toolkit and OCR pins together
and start a fresh job.

When required evidence use is not confirmed, the review is rejected before publication or automatic approval. Valid aggregate telemetry with no `ocr_toolkit_evidence` entry or an explicit zero emits `Review rejected:` with reason `evidence-use-unconfirmed`, zero reported primary evidence calls, and validated outcome/manifest coverage counts where present. The total can still be positive because native or other tools ran. A missing `tool_calls` field in an evidence-required result is an `unexpected-result-contract` error with detail `missing-tool-calls`; explicit null or malformed telemetry remains a separate integrity error. A positive primary count with unconfirmed completed summary attribution uses `evidence-action-attribution-invalid`. These facts do not establish whether the model omitted a call or OCR omitted attribution; successful MCP preflight establishes readiness and never supplies model-use evidence.

For `evidence-use-unconfirmed`, inspect `OCR evidence diagnosis` in the job log. A complete stderr observation requires a readable private artifact of at most 1 MiB.
A native startup warning for the built-in server gives **evidence server not available to OCR**.
A native conflict or missing-tool warning for its evidence tools gives **tools listed but not registered or not confirmed by OCR**.
With a complete stderr observation, a flushed initialize and tools/list response in every observed session followed by EOF with zero observed evidence calls, the diagnosis is **tools listed but not called**.
Otherwise the diagnosis is **unknown**. The server records each handshake response after flushing stdout. Discarded frames, unsuccessful receipt writes and incomplete sessions leave the observation uncertain.
They do not count as evidence use. Warning output uses fixed labels and keeps native error details private.

An enriched policy can list optional test and static-analysis jobs which path-based CI rules omit.
An unrelated job running in their place supplies no evidence about MCP registration or model calls.
For historical jobs with missing receipts and stderr, the cause remains unknown.
When posting receives exit 76, this rejection produces job diagnostics and no new publication for offline GitLab telemetry.


Rejected object results also emit `OCR result diagnostics:` from the exact document inspected by atomic finalization, including when manifest validation fails first. This bounded line contains a recognized status or `unknown`, sorted known top-level field names, the count of unknown field names, manifest presence, telemetry state, actual OCR exit code when available, and validated total/primary evidence counters. A closed `telemetry_detail` distinguishes a missing field, explicit null, non-object telemetry, invalid total, non-object per-tool map, invalid/excessive evidence count, absent evidence entry, explicit zero and positive evidence. It also reports whether the independent count-only action receipt is available and its attempted/completed summary counters. Unavailable counters are not zero. Receipt observations diagnose disagreements without authorizing acceptance. Unknown names and all result values, source paths and raw diagnostics remain private. Failure to write this diagnostic does not replace the original error or skip result disposal.

Earlier `reported calls: unavailable` wording was ambiguous: both absent telemetry and positive native-only calls without a primary evidence entry produced that same message, including with complete coverage. The log alone therefore cannot establish that OCR lost a field. Ordinary qualified OCR JSON retains `tool_calls` even without findings or calls. Diagnosis of an older run requires its original private result or equivalent execution evidence.

Safe rejection facts appear before result cleanup in local and CI execution. An advisory green job does not mean the review was accepted. Local `--debug-dir PATH` captures bounded raw diagnostics separately from any admitted result and report; it does not bypass evidence, DLP or result admission. Ephemeral evidence and native HOME are cleaned up even in debug mode. Raw diagnostics are not admitted posting input. The bundle’s `safe-result.json` is an ordinary admitted receipt-less result: explicitly configured standalone posting can consume it, while it supplies neither GitLab CI receipt authority nor automatic-approval eligibility. The reader still refuses hostile historical private-diagnostic markers. Inspect the owner-only bundle locally and do not upload it as a public CI artifact.


OCR's optional failed-tool `arguments` are validated only for type and bounds and
discarded before normalized diagnostics and publication DLP. Private arguments
alone do not change the GitLab summary or DLP counters. Malformed diagnostics
preserve valid review signal; genuine DLP failures in public fields still filter
those fields and leave a safe summary. Raw OCR stderr remains private. See the
[diagnostic decision flow](review-decision-flow.md#additive-failed-tool-diagnostic-states).

The ordinary receipt is emitted only for a validated GitLab merge-request profile with a real `protected|unprotected` target observation. Ordinary local review checks the native result, evidence, federation and publication DLP. The independent ordinary-diff partition check belongs to GitLab. Local Git cannot establish GitLab target protection. Standalone receipt-less posting outside GitLab CI remains approval-ineligible. To publish a normal result, a detached GitLab MR job requires a valid current ordinary or partial gitlink receipt. A pre-execution status has its own restricted advisory-note route. The partial gitlink route publishes comments and preserves prior finding threads. Missing or invalid receipts stop before prior state is read.

Run OCR through `ocr-ci review --result PATH --stderr PATH -- ...`. The wrapper owns preview, immutable changed-path partitioning, one OCR model loop, mandatory evidence, governed federation lifecycle, result validation, stage-aware DLP, cleanup and ordinary receipt. It does not post to GitLab. A recognized soft background diagnostic is attached after publication DLP and rendered only with an exact receipt; hard rejection stops before the model. Mandatory-artifact cleanup or federation-receipt uncertainty blocks normal publication. DLP-filtered findings and fields are omitted without relabelling original OCR coverage; previous comments remain and the `ocr.publication-dlp-signal/v4` marker reports only closed public omission, private sanitization and source-class counts. Posting never reconstructs or republishes rejected values. Historical v3 signals contain aggregate fields whose public/private split cannot be recovered.

HTML-like syntax in optional `existing_code` or `suggestion_code` is admitted
only when the exact code is proved against the immutable reviewed head and
safe code rendering applies. Secret, PII, forbidden-value and other DLP
checks still apply. Unproved code keeps the stricter literal-source rule;
ordinary prose instead receives the shared bounded safe presentation: HTML and
comments become visible inert text, safe Markdown links remain links and images
become ordinary links. Original/hidden material is checked before projection and
the prepared model is checked again. A rejected optional code field can be
omitted while safe findings survive; harmless escaping is not a filtered review.

OCR may add group labels, file membership, grouping-task records, round diagnostics, readable reasoning, and provider-native replay payloads to private session data. They remain outside the canonical finding/posting projection, ordinary receipt, DLP counts, toolkit telemetry, tool/token summary, and approval inputs. If they appear inside ordinary receipt, validation fails closed. Caller `--output`/`-o` is rejected before preview because the wrapper owns the result descriptor and posting handoff.

With `OCR_ANALYSIS=label`, `ocr-ci post` prints provider guidance even when
the label is absent. A reserved Analysis request carries the closed reason
in the signed same-job recovery record. Only the status reaches the MR.

When OCR exits nonzero with a valid bounded `ocr.llm-retry-report/v1`, the toolkit reads only its closed error class, failure phase, terminal outcome, HTTP status, bounded retry delay, and schema counters. It maps those facts to `authentication`, `authorization`, `rate-or-spending-limit`, `overloaded`, `timeout`, `network`, `endpoint-or-model-not-found`, `request-rejected`, `provider-unavailable`, `invalid-response`, `cancelled`, `mixed`, or `unknown`, then reports the classification in the job. Provider diagnostics alone keep the failure in the job. With exit code 1, the runner must verify the native manifest shows an operational partial before publication DLP. Posting requires a current toolkit receipt and live MR freshness checks. If DLP removes the manifest, posting also requires valid evidence of that verified operational partial in the filtered handoff before it can deliver admitted findings. The job still exits 1 and previous findings remain visible. A runtime `404` remains `endpoint-or-model-not-found` because safely distinguishing the endpoint from the model would require trusting the raw response body.

When every terminal request failure is HTTP 404, the review log adds one
guidance line. The default `OCR_LLM_VALIDATE_MODEL=false` keeps catalog
access off. With `true` or `auto`, the runner can make one authenticated
GET to the configured models endpoint, with a five-second timeout and no
retries, redirects or inference probe. It checks a single `--model` override
when present. The endpoint and 404 lines can show a screened configured
model ID when validation is enabled or the offline allowlist matches.
Overrides stay private.

- `model_listed=yes` means the catalog lists the ID. Check the inference
  endpoint and access for this credential.
- `model_listed=no` means the returned list omitted the ID. Check spelling
  first. Providers can serve unlisted models.
- `model_listed=unknown` covers ambiguous overrides, unavailable endpoints,
  incomplete lists and lookup failures. Check both the endpoint and ID.

The catalog hint stays in the job log and cannot change the exit status.

The review step emits at most one closed line beginning `OCR provider diagnostics:`. It distinguishes HTTP `402` as `http-payment-required` and `429` as `http-rate-limited`, includes a shared bounded status only when every terminal failure has that status, and includes only non-zero failed, cancelled, retried, total-retry, and recovered request counters. Mixed terminal details are sorted and count-aggregated rather than emitted per request. These protocol facts do not prove ordinary throttling, a spending policy, or cost reservation from the requested output cap. The line is local operator feedback, not toolkit telemetry, a receipt field, a DLP input, a GitLab summary field, or an approval signal.

A terminal HTTP 429 can include `retry_after_seconds`. This is the longest observed provider delay among terminal `http-rate-limited` attempts, rounded up to whole seconds. The toolkit accepts positive numeric hints of up to one day. Treat the value as a suggested interval before retrying. The native client owns retries during the run.

Standalone local review can refine a terminal `429` to `spending-exhausted` when
the bound native session's failed request carries an explicit spending or quota
error. The local diagnostic adds the latest valid provider `reset_at` in UTC
for spending-limited requests that supply it, rounding finer precision up to
the next microsecond when needed. The original HTTP detail and retry
hint remain the fallback when the native SDK omits the body or the session or
error cannot be verified. See [local troubleshooting](local.md#provider-spending-limits-and-throttling).

The `rate-or-spending-limit` job guidance keeps that intentionally broad reason and suggests lowering native concurrency (`ocr-ci review ... -- --concurrency N`) and/or `OCR_LLM_MAX_COMPLETION_TOKENS`, starting a new merge request pipeline, and then checking provider request/account limits if the failure persists. Neither setting is presented as the proven cause.

Raw provider/model identities, response bodies, error codes and messages, request IDs, paths, warnings, and stderr remain in owner-only private artifacts for a classified provider failure. Normal findings from the failed result are ignored, the previous successful review is preserved, and automatic approval is not attempted. Missing, oversized, malformed, or internally contradictory retry reports keep the generic job-local failure path instead of guessing a classification.

For a local diagnosis, use `ocr-ci review --local --debug-dir PATH`, placing toolkit options before the `--` separator. The command captures bounded owner-only diagnostics; ordinary local review remains receipt-less. Inspect it locally before considering `OCR_DLP_ENABLED=false`, keep it out of commits and shared artifacts, and remove it afterward. The escape hatch can expose sensitive content through service/model egress, local Markdown or GitLab and cannot retract prior disclosure. It leaves bounded inert-Markdown projection and unsafe-destination rejection active for every publication sink.

The next admitted review in a checkout clears an earlier private status before
runtime configuration validation, so an early failure cannot hand the previous
run's status to `post`. A private nonblocking lock prevents concurrent reviews
in one checkout from sharing or deleting each other's fixed artifacts. If a
review cannot claim that lock or safely clear prior status, it returns code
`75`. The paired `post` step then stops before reading private state or GitLab
configuration, preserving any status owned by the concurrent or earlier run.
The ordinary receipt and note-capable status also carry GitLab's `CI_JOB_ID` when supplied.
`post` rejects another job's result or status even if B/H/T/P are unchanged.

Workspace results are private. Either the `ocr.workspace/v1` schema or the
`_ocr_toolkit_workspace` field makes `post` refuse the result, including
on a failed run with a pre-existing CI status.

The public GitLab example uses job-specific result and stderr paths. Run one
review/post pair per CI job; separate checkout and output paths are required for
independent pairs in a shared workspace.

The `ocr.pre-execution-status/v5` records a closed stage and `model_execution=not_started` for recognized stops. A changed gitlink stops preview qualification before model review; ordinary files are not reviewed in that run. Unclassified preview diagnostics retain only a bounded count, never raw stderr or content. Statuses that can post a note carry the authenticated review identity; posting revalidates the exact MR diff, target and policy before each write. Setup-pending additionally requires the captured policy SHA because a newer policy may already contain the missing rule. Unproven identity remains in the job only. A stale reviewed revision is reported only in the old job and never posts a note to the newer revision.

Mandatory repository evidence uses adaptive structural capacity for the actual
B/H/P file snapshots, indexes, categories and coverage. Optional typed-fact budgets
remain separate. Typed records, semantic deltas and omission notices share the
remaining byte pool after mandatory validation and invocation headroom. A typed
overflow preserves B/H/P, omits unsafe comparisons and lowers affected complete
coverage to partial, independently of diagnostic redaction. Atomic Ansible
topology is the exception: incomplete facts or comparisons stop review with a
store error, without a v7 hard-budget note. The absolute 100,000-record and 20 MB serialized-store limits,
plus bounded Git tree/blob acquisition, still apply. Genuine hard-limit refusal
stops before the model and emits `ocr.pre-execution-status/v7` with the closed
`evidence_budget_exceeded` reason, `records`/`bytes`/`entries` unit and actual/limit.
GitLab posts only a fresh identity-bound safe diagnosis; previous findings remain,
and approval and old-thread cleanup do not run. Local stderr and debug expose the
same resource reason. Unknown exceptions and Git identity errors do not become
this allowed diagnostic. v5/v6 readback remains unchanged.

Pre-execution outcomes have narrower static reporting. When the merge request introduces the configured repository-owned OCR rules path and that exact path is absent from both immutable policy-side baselines, `review` verifies only that the source object is a bounded regular blob, writes a closed private status, and stops before OCR. When installed OCR rejects the generated background during preview, the status instead carries the closed character/file-size reason plus actual, limit, and unit. When the exact identity-bound GitLab merge request is already `merged` or `closed`, the toolkit stops before evidence collection and OCR, then upserts one toolkit-owned plain status note. `post` hostile-validates the v5 status against the current source and diff-base identities; note-capable statuses also carry the full authenticated MR review tuple for live B/H/T/P revalidation, while the terminal variant checks the exact provider/project/MR target. Every non-strict success path re-reads that exact lifecycle before returning; a reopened, unavailable, unknown, or mismatched MR fails and requires a new review even when note collection or verification also failed. A `merged` MR is irreversible and may return success after exact note readback. A `closed` MR remains reopenable: advisory mode may report the expected skip successfully, but `OCR_STRICT_POSTING=true` keeps the required gate nonzero so reopening cannot reuse a green no-review result. The terminal note states that no model ran, no findings were produced, approval was not attempted, and prior review/reviewer state remains intact. Duplicate jobs update the same note; an ambiguous or multiply matched note fails closed. The terminal marker is control metadata only in its reserved preamble line, so marker-like finding text cannot select, overwrite, or delete a review note. A successful ordinary result removes a stale terminal note only after publication succeeds, including safe partial publication.

For an admitted ordinary review result with a validated receipt, `post` re-reads the exact current MR identity and lifecycle before each current-result write and cleanup step. `opened` keeps ordinary behavior. If that MR became `merged` or `closed` after review, receipt-bound posting stops further normal publication and approval while preserving the previous valid review. The separate pre-execution terminal-status path can still emit its own static note when review began on a terminal MR. Malformed, unknown, unavailable, or identity-mismatched lifecycle data stops publication. Already visible notes from an interrupted transaction may require operator cleanup because GitLab does not offer an atomic multi-note commit or a draft-ID-to-visible-note rollback guarantee.

A successful retry replaces only an earlier toolkit-owned setup-pending note; background rejection and job-local generic failures never replace previous review findings or summaries. Static outcomes include no rules/background path or raw stderr and trust no repository/provider display text. A present malformed, stale, unsafe, unknown, or identity-mismatched private status stops posting without a new note. `OCR_POST_EMOJI=false` removes the heading emoji.

The setup-pending case is the supported one-merge-request installation path, not a completed review. Retrying the same merge request does not help because the captured protected policy commit still lacks Rules; start a new pipeline after valid Rules reach the branch that supplies policy. For a merge request that does not introduce the path, a missing Rules file at that protected commit produces a static setup note and a nonzero job status even in advisory mode. In auto mode with an unprotected target, add Rules to the protected default branch or protect the target and provide Rules there. Operators choosing explicit limited mode must use a supported context mode. Successful publication replaces the stale setup note. In detached pipelines, the recognized note uses the same validated source H as execution: `CI_COMMIT_SHA` must match the authenticated current MR source, and any populated MR-specific source SHA must agree. Synthetic merge-result, merge-train, missing, and contradictory event identities cannot supply H. An identity or status mismatch stays in the job and preserves the previous review. A green advisory job still does not prove OCR/model execution; require a valid result, complete manifest coverage where expected, reconciled receipt/action counts, and the published review state.

## GitLab identity and permissions

Use a dedicated project access token with `api` scope and at least the Developer role. Store it in `GITLAB_API_TOKEN`. The toolkit needs to read merge-request notes, discussions, diff refs, approval state, and the current token identity; create and delete its own notes or drafts; publish drafts; resolve discussions requested by reviewers; and, unless opted out, approve as that dedicated identity. GitLab must separately consider the identity eligible under the project's approval rules.

The toolkit calls `GET /user` before posting and refuses to write if it cannot identify the token owner. It treats a note as bot-owned only when both the invisible OCR marker and the actual GitLab author ID match, and uses the same validated live identity's username for mention commands. Text that merely imitates an OCR marker is not enough to claim or delete another user's note.

## Reruns, failures, and fallback notes

Before a rerun, the toolkit takes a complete bounded snapshot of OCR-owned notes, discussions, and drafts. If it cannot collect that state reliably, it refuses to publish a replacement so resolved, suppressed, and human-owned decisions are not lost. Reads and writes have bounded response sizes and timeouts; non-idempotent creates are never blindly retried.

Inline creation returns `posted`, `invalid_position`, `definite_failure`, or `ambiguous_create`. Of these create outcomes, only a definite invalid position enters fallback. An unresolved ambiguous create permits no retry and no fallback.

For rejected draft positions, check **Fallback reasons** in the technical
details. The fallback note explains the diff conditions across the review.

| Reason | Evidence |
| --- | --- |
| `outside_gitlab_diff` | Git lists the changed path in the reviewed range but the nonempty GitLab version omits it. A diff limit is one possible explanation. The job logs one aggregate with comment and path counts and up to five example paths. |
| `collapsed`, `too_large`, `deleted_file` | GitLab explicitly flagged that entry in the reviewed version. |
| `invalid_position` | The line could not be anchored or the listing was empty, unavailable or inconclusive. Direct mode also uses this reason for position rejections. |

These details reuse the version fetched for draft positioning. They do
not trigger additional GitLab requests or change where a comment goes.

Draft mode reads the reviewed GitLab diff version once. Added lines use the new coordinate. Unchanged lines use both coordinates, including lines between hunks and verified source lines after the last hunk. Unresolvable positions enter bounded fallback. After publishing inline drafts, the toolkit reads the MR discussions and checks each write marker and author. A successful publish followed by confirmed absence sends the finding to fallback once. When a missing marker could have moved between offset-paginated pages, delivery remains unconfirmed. A published marker must match the submitted body and reviewed position. The toolkit verifies fallback notes before publishing counts, and reads back the summary before retiring prior notes. Exact unchanged fallback chunks can retain their individual findings on a partial retry. An incomplete publication readback, conflicting identity or unresolved ambiguous write stops the transaction and preserves the previous review. Direct mode retains its invalid-position fallback. An ambiguous inline create in either mode receives one endpoint-specific marker and author check.

Only notes from a repeated review of the same source revision are eligible for replacement. Earlier revisions remain visible. A reviewer can resolve an earlier open discussion after confirming its finding was addressed. If notes or discussions exceed the complete snapshot limit of 5,000 records, posting stops before replacement. Eligible notes are deleted only after the new review has been created and, in draft mode, published. Explicit provider-returned or reconciled current-run identities drive rollback, guarded by the complete pre-run ID baseline; the toolkit never infers rollback ownership from a marker-only global rescan. An ambiguous draft-publish failure still does not delete possibly published notes because the runner cannot prove which drafts became visible. After a partial or unconfirmed draft publication, it attempts to remove only current-run drafts whose publish request was never attempted; an unconfirmed cleanup is reported, and pending drafts never count as already published findings on the next filtered run.

Before old-review cleanup begins, a stale current identity stops publication and preserves the old review; direct current-run notes can then be rolled back. After any old-note deletion or resolution is attempted, a later stale identity or unconfirmed provider response stops further cleanup with a nonzero outcome and keeps current-run comments. This also applies to setup-pending replacement notes. The old state may be partial, so this path reports partial cleanup rather than claiming the previous review was preserved.

Source and base merge-request SHAs define the reviewed range. A merge-result commit is not treated as the source branch head. The summary records the reviewed SHA and warns when the current MR head has moved, so reviewers can distinguish a current review from a stale pipeline result.

### Large Git ranges during evidence preflight

For a GitLab MR, toolkit checks the immutable Git range before collecting repository
evidence and starting MCP. The patch includes excluded paths so the coverage receipt can
account for them. Fingerprinting streams up to 256,000,000 bytes per patch and
16,000,000 bytes per line; each Git inventory command has a 30-second deadline.
A limit failure stops the job before model review. Consult the CI error and the private
stderr artifact. The previous MR review is preserved.
