# GitLab integration

To [get a second opinion on AI-generated code](ai-assisted-development.md),
choose the review model in the CI job with `OCR_LLM_MODEL` and use approved
API credentials. Check which revision the report covers before acting on it.

See [review limits and cost checks](review-limits.md) for selection, independent budgets and delivery limits.

Run `ocr-ci review` and `ocr-ci post` in the same job. GitLab [file reuse](#experimental-file-reuse) is opt-in. Do not copy private results or local history through
CI caches or artifacts. By default a retry runs a fresh review. With a validated review
receipt, posting replaces the summary and keeps open findings. A missing
finding does not mean the defect was fixed. Verify the fix before resolving
the discussion. See [repeat handling](operations.md#will-ocr-report-the-same-bug-again).

GitLab is the toolkit's first forge provider. The provider layer owns GitLab API identity, merge-request snapshots, discussions, notes, approval writes, and pagination semantics; the evidence, context broker, DLP, store, MCP, and review lifecycle remain provider-neutral. Merge-request code, metadata, discussions, and repository guidance are untrusted even when CI credentials are protected.

## Installation

Install `open-code-review-toolkit` from PyPI and install Open Code Review separately. Use the exact recommended OCR version and asset checksum from the [compatibility manifest](../compatibility/ocr-support.json); the toolkit package never downloads OCR.

Start with the [complete checksum-pinned pipeline](../examples/gitlab/ocr-review.gitlab-ci.yml), then choose a mode from the same toolkit release tag. The pipeline keeps the repository's lint/test stage ahead of AI review, verifies the release runtime lock and toolkit wheel, installs hash-locked binary dependencies followed by the wheel, checks dependency consistency, runs preflight and configuration, performs one production `ocr-ci review`, and publishes via `ocr-ci post`. Only opt-in label mode also writes a private attempt draft during `review`. The rules pack adds Jinja, conventional Ansible-role templates, and Twig to the recommended OCR file selection; project exclusions still win.

Use the install and mode files from the tag named by `OCR_TOOLKIT_VERSION`.
The default identity-only mode needs no external registry. If you already use
governed federation, migrate its registry and tool declarations when you update
the pipeline. [Registry v3 migration](configuration.md#governed-mcp-federation-and-trust-boundary) · [GitLab mode matrix](../examples/gitlab/README.md)

Use a `linux/amd64` runner with an executor that honors the GitLab `image:` setting, such as the Docker executor. The job starts the official Python
image at a pinned Docker Hub manifest digest and installs the Linux amd64 OCR
binary.

## Experimental file reuse

Compare [which jobs can skip work and save history](reuse.md#gitlab-ci)
before choosing a context or diagram mode.

Add `--reuse` to **review** before the native argument separator.
Keep `post` in the same job. Without the flag the job neither requests nor
produces history. This experiment can save work on the next push when
only a few files change. Budget for a full review on every run.
Use the [changes to the standard job](../examples/gitlab/README.md#reuse-across-disposable-runners)
with a matching installer. Leave older pipelines unchanged until you upgrade.

Use a same-project detached MR pipeline with a protected target and trusted
runners. Pin the entire job configuration to a protected ref, including its
includes and install steps. Prevent source authors from overriding variables
or running their own code with the bot token. Use a dedicated API token
available only to that trusted job. Leave reuse off if those guarantees
are unavailable. Never expose a protected credential to untrusted jobs.

Keep DLP and strict posting enabled. Use the built-in evidence server and
a qualified OCR binary. Retain the complete Git history. Upload only
`.ocr-ci-history.json` on success as shown in the example.
Allow the bot to read it. Reserve the filename and start with a clean
checkout without downloads from earlier jobs.

The GitLab diagram default is `on`. Both `on` and `spoiler` allow
independent groups to carry over in all three context modes.
The first fresh group generates the diagram for the current push.
A previous submission alone does not require another review of that group.
Diagram reads, cited files and affected dependencies still matter.
See [how the diagram is regenerated](diagrams.md#regeneration).
A change to the actual overview,
including clipping to make room for the diagram, can require a full review. The
[diagram mode table](diagrams.md) also covers standalone reviews.

| Context mode | Result with `review --reuse` |
| --- | --- |
| `off` | Full and partial jobs can forward verified clean files reviewed individually. |
| `enriched` | A protected v4 policy and matching native previews allow verified groups to carry over. Budget for a full review when any required check fails. |
| `metadata` | Reuse clean single-file groups when the complete MR metadata and author match. |

An OCR update between jobs can reuse earlier groups. The current OCR
must reproduce the signed file selection and confirm the proposed
exclusions. Keep the Toolkit version, rules, model and protected context
stable. Omit `--reuse` to reassess every group under the new OCR release.

With governed HTTPS MCP in any history mode, the registry and credentials
must match at review and posting. Only clean groups without
external requests can qualify across pushes. Review the caller
again even when its file is unchanged. The history contains no external
tool arguments or responses. A denied, failed, timed-out or unreconciled
call prevents new history. Eligibility alone grants neither a skip nor approval.

### Reusing files with context off

The same file checks apply to `metadata`. Keep the author, title, description,
labels and source branch stable. Changing context modes starts a separate
baseline. A new source commit alone does not reset metadata history.
Only a verified one-shot Analysis request can omit its trigger label.
Incomplete metadata prevents reuse. Before posting, Toolkit reads the MR
again to verify the original inputs. If that read fails or the inputs
changed, a full review cannot export history. A partial job reports lost
history, blocks approval and fails. Metadata history does not require the
enriched policy or fetch discussion text or CI outcomes for review.

The first full review can seed the next push. A successful partial job
can forward skipped files and renew previously clean singletons after
checking fresh completions. A file previously marked `unchanged` can earn
its first clean result when OCR reviews its new content. Both review and
posting follow signed parent links back to the full job.
All context modes share one complete MR pipeline listing within each
walk. Posting fetches a new listing and independently verifies the chain.

### Repeating a review on the same SHA

Run the usual protected job with `review --reuse` and `post` in a new
MR pipeline. In all three context modes, an exact repeat can skip every
group, including groups with published findings. The summary, diagram,
inline threads and existing approval state stay in GitLab. The new job
makes no model requests and grants no approval. Its result has no fresh
comments. Read the original MR report for the findings.

Toolkit checks the same diff version, signed settings, diagram mode,
preview, admitted context and published discussion snapshot. This
requires reading notes and discussions even for `off` and `metadata`.
These reads verify delivery and do not supply extra model context.
When every group qualifies for an exact repeat, no fresh group needs a
list of omitted files. The size of that list cannot exhaust the background
budget. The exclusion argument and second native preview still apply.
Only verified, unfiltered completions qualify. Active Analysis, external
tool calls and a missing requested diagram prevent exact reuse. If a
check fails before selection, expect fresh review. If the origin, report
or discussions change after selection, posting fails without writes.

A repeat exports a signed reference directly to the original review.
Keep that job and its artifact available, including after several repeats.
A retry in the producer pipeline cannot use that pipeline as its own
origin. To request a new assessment, omit `--reuse`.

### Which history artifacts must remain available?

Keep the direct parent, the full baseline and the jobs that supplied
reusable results, including results renewed during partial reviews.
Review and posting each download those artifacts from GitLab. An
enriched link with findings or unmatched open threads also needs a live
job and artifact. Losing required proof before dispatch forces full review.

A partial job can include authenticated copies of intermediate records
in its history artifact. For a link that only forwarded the retained
results, the copy replaces the job listing and download. Deleting or
retrying that intermediate job alone no longer revokes the copy.
The signed pipeline must still be listed and successful. Every signature, Git
edge and dependency check still applies. To discard prior work, run a
full review without reuse. Keep normal artifact retention because older
or large artifacts can lack copies and require live reads instead.

The number of pushes has no separate cap. Review allows 15 seconds for
the walk. Each walk allows 2,000,000 bytes in total for canonical signed
inventory bodies. Slow APIs or large inventories can exhaust these
budgets even on a short chain.

The bot reads the current
commit, MR pipelines, active jobs and the named artifact by job ID.
It selects the latest successful earlier pipeline by pipeline ID on the
current SHA for a repeat, or on the sole parent for a new push. It
requires one matching successful job and never searches older pipelines
to bypass missing evidence. A signed repeat points to its specific producer.
For a new push, the runner verifies that the local Git commit has exactly
that parent. A merge, a missing edge or a different ancestor keeps the
full selection. If the MR list omits the pipeline source or project,
the bot must also be able to read pipeline details. The artifact must be
served directly by GitLab. [Artifact redirects](https://docs.gitlab.com/api/job_artifacts/)
trigger a full review. The bot reads all pages of MR pipelines and pipeline
jobs to rule out duplicate candidates. It builds page requests on the
same endpoint and never follows a pagination URL from a response header.
A full page without a known total triggers a check for another page.
Inconsistent totals, repeated IDs and missing promised pages invalidate
the lookup. Posting repeats the check with fresh data.

For older links the bot reads [commit ranges](https://docs.gitlab.com/api/commits/#list-repository-commits)
in batches. It checks each commit by SHA and its sole parent against
local Git, regardless of response order. The current review must have the same base, target, policy,
model, credentials, rules and shared evidence. Only unchanged
files reviewed alone without findings, reads of other diff paths or replay requirements
can qualify. Verified reads of the same file or stable files outside the diff can carry. References through unchanged repository files can reopen a
candidate with or without external MCP. If the bounded scan cannot check the
repository, keep the full selection. [New regular files](reuse.md#adding-files)
may extend the signed selection in all three modes. The job reviews them
and checks the original paths against the prior inventory. A merge commit
or a changed target can require a full review. All modes allow stable
rules exclusions. The signed inventory binds excluded paths and reasons.
Editing an excluded file can still affect a caller, so it requires a full
pass over the selected files. Moving to a different checkout path
alone does not invalidate the inventory. Keep the Toolkit version pinned.
After a Toolkit upgrade, even a patch, budget for a full review. The new
job can seed its direct child if it meets the same publication requirements.
If a full retry misses an open finding on the current revision, its file
still needs review on the next push. Other clean files remain eligible.
If an open finding lacks a current GitLab file position, for example in a
fallback note, the job does not export an inventory.
If DLP withholds a finding, the report stays incomplete. When every loss
is attributable to a finding and every original finding has a verified
group, a job without external MCP can still save independent clean files.
With an external gateway, publication must pass in full to seed history. The next review
rechecks files with visible or hidden findings. A missing group for any
finding, a warning or an unassigned loss prevents export.

If OCR moves a finding to another file after Toolkit skipped work,
`review` stops with `comment_refiled` before signing or publishing the
result. Run the full review without `--reuse`. Toolkit does not retry
automatically. Posting also rejects an older signed partial result if a
visible finding could have been moved and filtering hid the warning.

During a narrowed GitLab review, OCR can reject a `code_comment`
call and still exit successfully. If the validated tool counters report
such a failure, Toolkit stops before publishing or saving history. This
also applies if a later call succeeds. The counters cannot prove that
it recovered the same finding. Run a full review without `--reuse`.

### Saving history with enriched context

Keep the MR title, description, labels, source branch, discussions and
configured CI checks enabled. A stable Rules exclusion can coexist with
verified group completions. OCR determines the selected paths. The artifact
records whole groups, original job identifiers, finding counts and keyed
comparisons of the observed inputs. Some groups can be recorded without
being eligible for reuse. The artifact contains no raw discussion text,
paths or source. It cannot be used by a context-off or metadata job.

Review follows every signed parent link back to a full review.
Each inventory must be at most seven days old.
The [same retention rules](#which-history-artifacts-must-remain-available) apply. A partial job can forward
eligible original completions. A fresh single-file group can also supply
its own completion when the same file had an eligible standalone origin.
Both reviews must be clean and require no extra reads or searches. A signed
`unchanged` entry can take the place of the earlier assignment. Only the
subsequent completed review supplies a reusable result.
When an edit has an open discussion, enriched diagram reviews can check
freshly completed suppliers against changes since the previous job.
Older carried results still require checks across the signed chain.
[The eight-push comparison](engineering/review_reuse_evidence.md#counting-changes-from-the-last-completed-review)
shows both kinds of result in one job.
An open discussion that cannot be linked to the parent result blocks
both forwarding that group and renewing its completion. Diagram reviews
can still reuse independent groups after checking their dependencies. A stale or
misplaced discussion can force full review. Posting checks the
[current position](operations.md#will-ocr-report-the-same-bug-again)
before suppressing a repeated finding.
This does not reset the chain length. Only full review starts a new chain.
Changed or affected groups run again. OCR sees a reduced selection.
An unobserved dependency can escape the checks. Omit `--reuse` when
you need every group reassessed.

Even with an external gateway, a full enriched review can qualify a single-file
group that read an unchanged file outside the diff or used a complete
default literal search. Every intervening commit must change only selected
files. A possible new, moved or removed match reopens the reader and its
dependants. Short or filtered searches, regular expressions and incomplete
observations require fresh work. See [search privacy and limits](security.md#runtime-trust-boundaries).

Active Analysis skips parent lookup and reviews the full selection.
Without a plan, verified primary completions can seed the next job.
Only a verified label request removes the control label from the primary
review context. Posting checks that the label is still present before
delivery and verifies any new Analysis report by ID, author and exact
body. See the [four-push workflow](reuse.md#four-pushes).

The post command checks the current MR intent, exact CI observations and complete
note and discussion listings. Both listings must agree twice before and
after delivery. Listings can span multiple pages. Each response is limited
to 512 KiB and each complete encoded snapshot to 513 KiB. If the context
policy prevents reading the next discussion page, the job cannot claim
complete history. A retry can replace the bot's own
standalone summary for the same head and diff version. Each deletion must
be confirmed by ID and both listings must show the exact replacement.
Other missing notes, edits, replies or unsupported positions can prevent
export. This stricter limit applies only to history.

The extra checks share a 15-second budget before publication and a separate
15-second budget after it. They do not retry failed reads. A timeout,
rate limit or truncated response withholds the affected evidence. The
normal receipt, approval and posting checks still apply. Reads to reconcile
an ambiguous write under a shared deadline reject redirects. If the optional
export fails after successful delivery, keep the published review. Do not
replay writes to recover an artifact. Keep a CI job timeout for the whole
operation, including DNS, connection setup, headers and runner scheduling.

### Diagnose a full review

With `--reuse`, look for one selection line in the review job log just
before dispatch. For example, `GitLab history: full review, reason=ambiguous_links`
means the job kept every file selected by OCR. The code names the first
failed check. A later check might also reject reuse.

The installed OCR binary selects files in its preview. Every selected type
can contribute a clean entry. The next job matches those entries against
unchanged Git objects before checking dependencies across the entire
selection. A file can be fully reviewable even when the job cannot prove
that changing it leaves other files independent. Enriched jobs compare
the ordered paths, their status and selection including exclusions.
Different insertion and deletion counts alone no longer force a full
review. The current preview must still agree exactly with the second
preview apart from the proposed exclusions. [Adding a regular file](reuse.md#adding-files)
can preserve independent work. Removing a path still requires full review. The first job after switching from a
count-bound partition needs a new full baseline.

When a simple module assignment changes only literal values of the same
type, Toolkit can recheck the assigned names and their consumers without
repeating every group. A changed signature or import can still force full
review. See [fixing a file with an open discussion](reuse.md#fixing-a-file-with-an-open-discussion)
for the extra enriched diagram checks. A filename mentioned only in
[unchanged prose](reuse.md#adding-files) can carry less weight. A single
read by another group need not invalidate a clean supplier when only
the reader changes. Changing the supplier still invalidates its readers.

For source edits outside the existing Python and data checks, all three context
modes look for names in calls and assignments in both revisions. This
check uses no list of languages or extensions. The edit can change the
body, add helpers or replace a call. Old and new names, changed references
and linked callers can all require more groups to run. The job also
checks for links through unchanged files outside the MR. An unreferenced
selection policy can be omitted from that scan only after its content
and role have been verified.

This is a lexical estimate. A call in a comment can resemble code, and
a name constructed at runtime can escape detection. Neither revision
may lack recognizable bindings for this check. Incomplete scans, opaque
inputs without such evidence and changes rejected by the existing import
or data checks can still require full review. Omit `--reuse` to reassess
all groups when behavior depends on invisible runtime wiring.

| Reason | What to check |
| --- | --- |
| `profile` | Check the protected job and runtime requirements above. The full review keeps the configured MR context. |
| `analysis` | An investigation requires full review. Check the separate export result for the next push. |
| `diagram` | Check whether the diagram tool and original review background could be verified. |
| `no_parent_job` | A complete listing had no matching pipeline or review job for the direct parent. A push can contain multiple commits. |
| `parent_unavailable` | Verify ancestry, the sole successful parent job, artifact retention and direct API access. Ambiguous or incomplete listings cannot establish a parent. |
| `invalid_proof`, `settings_changed` | The downloaded inventory could not be decoded or authenticated for that job, or the signed review settings differ. Allow a full review to establish a new baseline. |
| `file_set_changed`, `excluded_files` | Compare selected paths, file modes, changes outside the selection and Rules exclusions. A stable exclusion can coexist with eligible files. |
| `dependencies_unverified` | The effect of an edit on other files could not be established. The current static proof covers certain function body and data edits. Other changes can require a full review. |
| `shared_declarations` | Python declarations or imports changed, or a JSON edit changed its data interface. |
| `ambiguous_links` | Check added and removed links for missing or ambiguous targets. [Links outside the diff](reuse.md#large-files-and-links-outside-the-diff) can resolve through unchanged repository files. |
| `file_too_large`, `budget_exhausted` | Check [dependency read budgets](reuse.md#large-files-and-links-outside-the-diff) and import parsing. A 64,000-byte syntax budget still applies to parsed imports. Larger edits use full-text comparison. The preview permits 512 rows including exclusions. The exclusion argument permits 32,000 bytes. |
| `no_changes`, `no_clean_match`, `no_independent_files` | The trees matched, no unchanged file matched a clean parent entry, or none of those matches survived dependency checks. |
| `preview_invalid`, `preview_mismatch` | A preview or its paths were unsuitable, or the second preview changed more than the proposed exclusions. |
| `other` | The exact cause could not be established. Check the trusted configuration and local repository. |

The producer can report a separate `GitLab history: no inventory` line.
`unverified_trace` and `no_eligible_groups` concern native completion and group
inputs. Exclusions, warnings, findings, filtering and publication checks
can also prevent a handoff. At posting, `unmapped_findings` means an open
finding could not be assigned to a file. With `open_findings`, no clean
files remained after checking current discussions. These diagnostics omit
paths, note text and raw provider errors. With enriched history or a
governed gateway, `unverified_completion` indicates incomplete review or
tool evidence and `unverified_context` a failed pre-publication check.
For enriched history, `unverified_publication` means an unconfirmed
transition or export failure.
`history_limit` indicates an oversized chain, an expired enriched
inventory or a handoff that exceeds its size limit.

### Inventory lifetime and coverage

The example requests five days of retention for the signed inventory.
GitLab can [keep recent artifacts longer](https://docs.gitlab.com/ci/jobs/job_artifacts/#keep-artifacts-from-most-recent-successful-jobs).
An expired or inaccessible required inventory causes a full review.

The toolkit checks dependencies and confirms the exact exclusions
in a second OCR preview. Static analysis cannot establish semantic independence
for every change. Omit `--reuse` for a fresh assessment of every selected file.

Look for **GitLab history** in the MR summary. Compare the number of skipped
files with [offline telemetry](telemetry.md#gitlab-file-reuse). These skips
are exclusions from fresh review. OCR’s native reuse counter can stay zero.
A narrowed review reports partial coverage, retains open threads, cannot
approve and can forward eligible work after successful posting. The runner can report a missing
optional artifact. A failed upload or expired inventory costs a full review
on the next push. No comment text, source, local history or credentials belong
in this artifact. Path hashes can reveal membership to repository readers.

| When access changes | Result |
| --- | --- |
| The previous job or artifact is unavailable before review | Keep the full native selection. |
| An intermediate transfer job expires but its verified copy is available | Continue if the pipeline, original producers and remaining checks still pass. |
| Parent proof disappears before post | If the current receipt, MR and posting rights still validate, publish fresh findings as partial and fail the job. Rerun without reuse. |
| Current authorization, result integrity or MR freshness cannot be established | Stop publication. Preserve prior discussions. A disposable runner may lose unpublished work. Restore access and rerun. |

## Follow a running review

By default each job starts a fresh review of the selected MR changes. A later push
can reuse earlier discussion decisions. It cannot load the file history
of a [local review](local.md#review-a-fix-after-an-earlier-review).

Keep the private local state and report out of CI artifacts and caches.
If a native result includes reused work, the summary indicates partial
coverage and the bot preserves prior findings, even when the new result
contains no comments. Automatic approval stays blocked. A missing comment
does not establish that the defect was fixed. Check the original discussion
against the current diff before resolving it.

Look for `OCR progress:` in the job log after
preflight. A supported Linux runner shows major stages and a line every
30 seconds during long waits. The [progress fields](configuration.md#review-progress)
include elapsed time and, when available, completed evidence calls.
`OCR file checkpoints:` shows how many selected files OCR has
finished, reused or marked failed. Analysis can still be running.
An unchanged count can be normal while OCR waits for a model response.
No new CI variable is required. Set `OCR_REVIEW_PROGRESS: "false"` to
silence these lines. Runners that cannot reopen the stderr pipe safely
still run the review without these updates.

## When a failed job leaves no merge request note

In the example job, a failed installation, preflight or configuration stops
the script before posting. The review command saves a nonzero exit code in
`OCR_EXIT_CODE` so the shell can still run `ocr-ci post`. Cancellation or a job
timeout can interrupt either command. Look for `OCR posting timing:` to
confirm the post command reached its timing summary.

| Observed outcome | Where to look |
| --- | --- |
| Provider rejects the review, the result is missing or malformed, or the MR identity is stale | Job log. Earlier review notes stay in place. |
| Some files completed and a verified operational partial is eligible for publication | MR summary and admitted findings. The job still fails. |
| A verified setup or preview status permits a note | MR status note after a live identity check. |
| A label request was reserved before failure | With `post --include-analysis`, recovery can publish an Analysis status. Without it, the request remains pending. Provider details stay in the job. |

For HTTP 404, see [provider diagnostics](operations.md#ocr-diagnostics).

## Measure GitLab posting

By default, draft and direct posting each allow 100 individual findings per
review. Set `OCR_MAX_POST_COMMENTS=50` to retain the previous limit. Increasing
this setting can add GitLab requests and publication time. It does not change
the OCR token budget. See [posting limits](operations.md#what-one-review-run-publishes).

`ocr-ci post` emits one `OCR posting timing:` line at the end of the command,
including when publication fails. It appears even when `OCR_REVIEW_PROGRESS`
is `false`. A full or unsupported stderr pipe may drop this optional line.
Each duration is in seconds to one decimal place.

```text
OCR posting timing: total=43.6s snapshot=3.1s drafts=24.0s publish=2.2s readback=6.5s summary=1.8s approval=4.0s other=2.0s requests=58 retries=2 retry_sleep=0.3s snapshot_requests=8 drafts_requests=32 publish_requests=2 readback_requests=8 summary_requests=4 approval_requests=3 other_requests=1
```

`snapshot` reads existing notes and discussions. `drafts` includes finding
draft creation and position checks. `publish` covers draft publication and
direct finding writes, and `readback` covers verification and reconciliation.
`summary` includes review and Analysis report delivery, `approval` includes
approval synchronization and writes, and `other` accounts for time elsewhere
in the command, including setup and final cleanup. Freshness requests count
in the stage that needs them. Stage times sum to `total` within rounding.

`requests` is the sum of the seven stage request counters. It includes GET
retry attempts, allowed redirect follow-ups and failed attempts. `retries`
counts GET retry attempts, and `retry_sleep` measures their backoff within
each stage's elapsed time. Approval polling belongs to `approval` and its
ordinary polling waits do not count as retry sleep. The line contains only
durations and counts. Posting outcomes still come from the command exit code
and the publication messages.

## One-shot Analysis

See [four pushes with Analysis on the first and last](reuse.md#four-pushes)
for automatic label removal and the effect on parent history.

Use the existing review job. With a [compatible release](compatibility.md), **no new CI
variables** are needed. The two Analysis settings already exist.

Both triggers add Analysis to a fresh Review, including on an already
reviewed SHA. There is no standalone Analysis job. Setting the primary
budget to zero allows unlimited Review. A very small limit can leave
Review incomplete while Analysis still spends its own budget.

| `OCR_ANALYSIS` | When the investigation runs |
| --- | --- |
| `false` (default) | Ordinary review only |
| `true` | Every eligible run, even on a previously reviewed SHA |
| `label` | Once for each addition of the exact MR label `ocr-analysis` |

After upgrading the pinned pipeline, replace **only** its `open_code_review`
job with this example. Keep the installer, lint stage, protected credentials
and manual self-test. A label does not start a pipeline. The next eligible
MR job rechecks the live label and its event history, even with review
context off. Restrict who can request paid work. The example uses the
default of 100,000 tokens. The last request can overshoot it.

```yaml
open_code_review:
  extends: .ocr_install
  stage: ai_review
  resource_group: "ocr-review-$CI_MERGE_REQUEST_IID"
  variables:
    OCR_ANALYSIS: "label"
    OCR_ANALYSIS_MAX_TOKENS_BUDGET: "100000"
  rules:
    - if: '$CI_MERGE_REQUEST_LABELS =~ /(^|,)no-ai-review(,|$)/'
      when: never
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
      when: on_success
    - when: never
  # OCR scales the 15-minute subtask base by low/medium/high rounds (15/30/45).
  timeout: 45m
  script:
    - ocr-ci preflight
    - ocr-ci configure
    - ocr-ci review --result "/tmp/ocr-result-${CI_JOB_ID}.json" --stderr "/tmp/ocr-stderr-${CI_JOB_ID}.log" -- --from "${CI_MERGE_REQUEST_DIFF_BASE_SHA}" --to "${CI_COMMIT_SHA}" --rule examples/gitlab/rules.json --format json --max-tools "${OCR_MAX_TOOLS-0}" --max-tokens-budget "${OCR_MAX_TOKENS_BUDGET-0}" || export OCR_EXIT_CODE=$?
    - ocr-ci post --include-analysis --result "/tmp/ocr-result-${CI_JOB_ID}.json" --stderr "/tmp/ocr-stderr-${CI_JOB_ID}.log"
```

The 45-minute example timeout covers the **entire job**, including setup,
all Review subtasks, Analysis, retries and publication. A single high-effort
subtask can use that time on its own. Adjust the job and runner limits to
leave time for publication.

For continuous Analysis change just `label` to `true`. Zero disables the
token limit only for explicit Analysis. Label mode requires a positive limit,
a single bot account and the same per-MR resource group for every participating
pipeline. Use a bot that can read label events and versions, manage its drafts
and notes, and remove this label. Keep `review` and `post --include-analysis`
in the same job. GitLab supplies `CI_JOB_TOKEN` to authenticate the private
handoff. The bot token still performs API calls. Do not copy job tokens or
private results into artifacts.

Both triggers produce **one separate report per source SHA**. A repeat updates
the verified bot note. Older revisions and human discussions stay intact.
The summary for the job that publishes Analysis links to the confirmed note.
A later ordinary review of the same SHA can replace that summary without
repeating the link. The report remains in the MR activity feed.

Open the sections for evidence,
risks and token totals. A completed run can still declare partial verification.
The execution status, stop reason and declared verification answer different
questions. The separate report explains whether Analysis omitted plan quotes
or withheld its body before signing. Publication can withhold the approved body
at the GitLab boundary or omit sections to fit the note limit. Findings and
approval come from Review.
In `draft` mode new reports wait for the primary review to publish. In
`direct` mode the bot verifies its write by reading the note back. Updates
of visible reports follow primary delivery in both modes.

On GitLab CE 19.6.3, publishing a new report from a draft opened a
resolvable discussion. Direct creation produced a plain note. Updating an
existing report preserved its type even when the posting mode changed.
If your project requires all discussions to be resolved before merging,
review the report and resolve its thread when appropriate.

To keep continuous Analysis private, omit `--include-analysis`. For label
mode always include it so the bot can confirm delivery and consume the
request. See [recovery after interruption](operations.md#recover-a-label-request)
before retrying a failed job.

### Compare a plan in CI

With API authentication, insert the following options in the job's
`ocr-ci review` command **before** the native `--` separator.

| Trigger | Options | When the toolkit reads the plan |
| --- | --- | --- |
| `OCR_ANALYSIS=true` | `--analysis --plan PLANS.md` | Each eligible run. The environment switch alone cannot authorize reading a file. |
| `OCR_ANALYSIS=label` | `--plan PLANS.md` | Only for a fresh label request. Omit `--analysis` to preserve the label check. |

For example, replace the review step in the serialized **label** job with
this YAML list item. Keep the following `post --include-analysis` step.

```yaml
- >-
  ocr-ci review --plan PLANS.md
  --result "/tmp/ocr-result-${CI_JOB_ID}.json"
  --stderr "/tmp/ocr-stderr-${CI_JOB_ID}.log"
  -- --from "${CI_MERGE_REQUEST_DIFF_BASE_SHA}" --to "${CI_COMMIT_SHA}"
  --rule examples/gitlab/rules.json --format json
  --max-tools "${OCR_MAX_TOOLS-0}" --max-tokens-budget "${OCR_MAX_TOKENS_BUDGET-0}"
  || export OCR_EXIT_CODE=$?
```

Use a project-controlled path to a [shareable Markdown file](local.md#optional-behaviorimpact-analysis)
of at most 512,000 bytes and 8,192 lines. The provider receives the plan
with each Analysis request. A tracked change to the same file can also
enter the ordinary diff. Advice and auto are local-only modes.

## Required configuration

A successful rerun may replace the previous review of the same source commit. A new source commit starts a new review history entry. Human discussions and old notes lacking verifiable revision metadata are preserved.

Toolkit reads `OCR_MAX_TOOLS` and `OCR_MAX_TOKENS_BUDGET` directly.
The example keeps explicit flags for compatibility with earlier wheels.
The shell fallback `-0` applies only to unset variables. Earlier templates
using `:-0` also replace an empty value with zero, which removes the Review
budget. Set an explicit number when upgrading. See [token controls](configuration.md#token-controls).

The complete variable inventory, owner, requirement, exact default, and behavior are in [Environment configuration](configuration.md). The principal secrets are:

- `GITLAB_API_TOKEN`: a dedicated bot token with the minimum project/API permissions needed for the selected reads and writes;
- `OCR_LLM_TOKEN`: the LLM gateway credential used by OCR;
- governed federation credentials named by reviewed `token_from`, `headers_from`, or local-only `env_from` entries.

The public pipeline stores the OCR binary checksum as the non-secret `OCR_SHA256` pin. Store actual credentials as masked, protected CI variables; do not place their values in YAML, command arguments, repository evidence, or the generated bootstrap. GitLab job tokens are not accepted for posting.

For the first merge-request pipeline, confirm that protected variables are actually available to its source and target branch under the project's GitLab rules. Keep credentials protected; do not unprotect a token to make a fork or unprotected-branch job run. The bot token needs live `/user`, project, MR, discussion, note, and optional approval access for the selected mode. A 401/403 can mean token scope or role, a protected-variable eligibility gap, or a GitLab/WAF policy rejection; check the job's bounded error and server-side policy before changing permissions. Use a trusted CA path for the GitLab and LLM HTTPS endpoints. `OCR_FORGE_API_USER_AGENT` defaults to `open-code-review-toolkit-provider/1` for every GitLab API read and write; an optional nonblank printable ASCII override of at most 256 bytes is validated before requests. It does not change the LLM or download client identity.

GitLab's protected-resource MR mode requires protected source and target branches
in the same project, a triggering user with push/merge access to the target, and
the project's **Allow merge request pipelines to access protected variables and
runners** setting. Fork MRs cannot access those protected resources. A manual
self-test does not bypass eligibility; neither does the toolkit's target-policy
mode. Arrange an eligible trusted pipeline before enabling this recipe. See
[GitLab's protected-resource requirements](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/#control-access-to-protected-variables-and-runners).

The pipeline leaves `OCR_GITLAB_TARGET_PROTECTION_MODE` unset so its pinned toolkit wheel supplies the default. The default is `auto`. If the actual target is protected, it remains its own policy authority. If it is unprotected, the toolkit reviews only this MR's actual delta under the same project's captured protected default-branch policy. Set exact `required` to keep the former strict behavior, or exact `unprotected` to choose the earlier limited profile. Explicit empty, malformed, mixed-case, or unknown values fail closed. Neither unprotected-target path can add an automatic approval, even when `OCR_AUTO_APPROVE=true`; an earlier bot approval may remain until GitLab's own reset or invalidation policy removes it.

Projects inheriting the unset value need no CI/CD variable or policy-field
change. A shared CI template that explicitly sets `required` keeps rejecting
unprotected targets until its owner changes that one central setting to `auto`;
the toolkit does not override explicit operator intent.

`OCR_REVIEW_LANGUAGE` defaults to `English`; `Russian` is one example of an explicit review language. The example pins its qualified OCR release and sets `OCR_REVIEW_EFFORT=medium`, allowing two review rounds; `low` and `high` explicitly select one or three. OCR may stop early when a round adds no finding. OCR scales its 15-minute per-subtask base to 15/30/45 minutes for low/medium/high, so the example allows 45 minutes at the GitLab job boundary. Omitted `OCR_MAX_TOOLS` or `0` selects the embedded template default `100`; values `1-49` normalize to `50`, while explicit `50` and `75` retain those caps. `OCR_MAX_TOKENS_BUDGET` defaults to `0`, meaning unlimited; a positive budget may stop dispatch and produce an explicitly partial, automatic-approval-ineligible review. `OCR_LLM_MAX_COMPLETION_TOKENS` defaults to unset and separately controls only the provider request's completion/output cap. Select an explicit value only from the deployment's provider/model contract; the toolkit does not recommend or hardcode a provider-specific cap.

OCR semantically groups related changed files before review and filters candidates per group. Its private grouping and other-files prompts use status-first `STATUS   path (+N/-M)` entries; the toolkit does not parse that inventory in production. Grouping, filtering, and multiple rounds can increase provider requests, latency, and token cost, while the manifest and aggregate budget continue to report completeness. Grouping, grace-round, provider-native reasoning/thinking, and tool-choice request state are retained only inside OCR's isolated private session. Group labels, paths, reasoning, signed/encrypted native payloads, and request controls remain untrusted: the toolkit does not publish or use them for severity, fingerprints, lifecycle commands, receipts, DLP counts, telemetry, tool/token summaries, or approval. OCR's separately configured telemetry may export high-cardinality repository-derived values, so keep `OCR_TELEMETRY_ENABLED=false` unless the exporter and retention policy are approved.

Binary files remain in changed-file coverage. On a mixed MR, OCR reviews
selected text and reports binary exclusions separately. The toolkit verifies
the Git binary patch marker, zero churn and exclusion reason before review.
A tracked ignored file or provider directory can retain its own reason.
Rules such as `**/*.jpg` cannot override binary detection. An all-binary
ordinary range is skipped without a model request. If preview omits a tracked
ignored path, use the [recommended OCR patch](compatibility.md).

When all selected files completed and verified binary files are the only
exclusions, the summary can show a completed text review with a separate
binary count. Technical details list verified exclusions by reason. Binary
files count as unreviewed in coverage and telemetry. The review remains
ineligible for automatic approval, and earlier finding discussions are retained.

The reviewer guide, security focus, and finding navigation follow
`OCR_REVIEW_LANGUAGE` for English and Russian. The guide and Technical details
use the same localized coverage text.

The summary keeps four inputs separate: OCR manifest coverage, publication integrity, published findings, and an optional OCR core advisory. Complete manifest coverage that later loses public fields keeps completed native analysis distinct from incomplete publication. It is labelled `Analysis complete; output incomplete`; it is warning-bearing and approval-ineligible, but it is not called incomplete OCR coverage and does not invent failed-file diagnostics. Actual partial, failed, waived, or budget-stopped manifest coverage keeps its stronger status. Ordinary OCR warnings retain their own complete-with-warnings state. The reviewer guide ranks bounded focus areas only when at least two findings are published; one finding remains in its inline or fallback discussion without a duplicate snippet. Security focus uses explicit published metadata, strong vulnerability terms, and closed injection classes rather than the standalone word `injection`, so neutral knowledge/dependency terminology cannot increase its count or effort estimate.

The summary includes a separate effective repository-coverage line when the MR
changes a qualified Git submodule pointer. The qualified OCR binary reviews
selected ordinary files against the original MR `B..H` range; the changed
pointer and submodule contents remain unreviewed. Receipt v14 records only
closed counts and the partial reason. The GitLab adapter checks those counts
against Git and the validated coverage before posting. When a qualified
executable omits Git-ignored rows from the manifest, the review step retains
the preview's full ordinary-file partition and exact executable identity.
If publication DLP removes the manifest, the handoff also retains the omitted
item digests and executable version. The post step checks the witness against
Git and the packaged qualification data without launching OCR. A filtered
gitlink result without such omissions retains its selected-item proof and
coverage counts. Posting keeps prior finding discussions and blocks automatic
approval for partial gitlink coverage. A
gitlink-only or fully excluded ordinary diff produces a v6 no-model advisory
note; default posting exits 0 and strict posting exits 1. Unsupported gitlink
shapes stop before the model. A supported OCR version without a verified
executable identity may still run the model. Finalization rejects any omitted
manifest row that requires the qualified preview witness.

The collapsed technical details keep aggregate input/output/cache token usage separate from OCR tool activity. The existing `all OCR tool calls` line lists every non-zero count for the closed review set (`file_read`, `file_read_diff`, `file_find`, `code_search`, `code_comment`, `task_done`, `ocr_toolkit_evidence`, `ocr_toolkit_evidence_search`, `ocr_toolkit_evidence_coverage`, `context_list`, and `context_get`) and is omitted when that admitted list is empty. These counts help explain whether OCR read context, searched the repository, checked cross-file diffs, consulted toolkit evidence, searched unknown evidence identities, checked absence coverage, or emitted review output; they are not per-tool token attribution. Dynamic external MCP tool names remain private and appear only through the existing verified per-server aggregate. A separate action line contains only reconciled non-zero `summary/list/get/search/coverage` counts; arguments, queries, scopes, IDs, and results stay private. Tool and token lines remain independent of `passed`, `private-sanitized`, or `publication-filtered` receipt state. If OCR accepts a background above its recommended character count, a separate `OCR core advisory` line contains only the actual and recommended counts. It does not become a warning or change review completeness or approval eligibility.

## Choose one operating mode

`OCR_REVIEW_CONTEXT_MODE` selects `off`, `metadata`, or `enriched`; governed federation is configured independently through registry.

| Mode | Context admitted to OCR | Network/tool boundary | Approval posture |
| --- | --- | --- | --- |
| [Identity only](../examples/gitlab/modes/identity-only.gitlab-ci.yml) | No MR title, description, labels, source branch, or discussion text | GitLab identity/policy reads before OCR | May approve when every deterministic gate passes |
| [Metadata](../examples/gitlab/modes/metadata.gitlab-ci.yml) | Bounded MR title, description, labels, and source branch | GitLab reads before OCR | May approve when DLP and every other gate pass |
| [Explicit limited unprotected target](../examples/gitlab/modes/unprotected-target.gitlab-ci.yml) | `off` or bounded `metadata`; exact-target Rules are untrusted guidance | Built-in immutable evidence only; no protected policy or federation | Structurally comment-only when the actual target is unprotected |
| [Enriched discussions](../examples/gitlab/modes/enriched-discussions.gitlab-ci.yml) | Metadata plus protected-policy generic discussions and verified remediation threads | Stable double-read GitLab snapshot before OCR | Recipe is explicitly comment-only |
| [Same-revision CI outcomes](../examples/gitlab/context/policy-ci-outcomes.json) | Protected-policy exact check names and path prefixes | Twice-read exact-head GitLab pipeline/job metadata; no logs or artifacts | Context only; never suppression or approval authority |
| [Governed MCP federation](../examples/gitlab/modes/direct-mcp.gitlab-ci.yml) | Metadata plus model-selected admitted tool results | Registry-v3 HTTPS upstream through the bounded gateway | Used advisory tools are comment-only; unused services and successful `review_read` use are not independent blockers |

Approval in this table is available only when the actual target is protected;
an unprotected target remains comment-only under either selector profile.

The [bounded-context recipes](../examples/gitlab/context/) implement the
[protected policy v4](review-context.md#protected-policy-v4) contract for
discussions, remediation history, and exact same-revision CI outcomes. Copy one template to `.opencodereview/review-context-policy.json` and merge it into the selected protected policy branch before selecting `enriched`: the target when protected, or the default branch in `auto` for an unprotected target. A source-branch copy cannot expand authority. Missing or invalid policy stops before OCR. Legacy v1-v3 policies remain parse-only: safe selectors continue, optional references are skipped, and required references make the run comment-only. Configure external tools separately with registry. DLP rejection and required-source degradation block approval; every admitted remediation thread does too.

Governed federation is operator-owned and GitLab accepts only allowlisted HTTPS upstreams. The gateway freezes the allowlist, exports operator-owned interfaces, validates arguments, origins, DLP and bounds, and reconciles content-free outcomes. Use dedicated least-privilege credentials and service-side tenant/object/field/operation authorization; gateway controls do not make an overprivileged service identity safe.

For an unprotected target under default `auto`, the protected default commit P supplies repository-relative Rules, context policy, accepted decisions, and eligible guidance. The current MR diff base B, actual target head T, and source head H remain separate: OCR reviews `B..H`, including when `B != T`. Code evidence retains its actual revision and is never relabelled as policy evidence; this single-MR review does not review a parent MR. `off`, `metadata`, `enriched`, and configured governed federation retain their established acquisition, DLP, object/tenant authorization, and budget gates. No repository policy field or new CI variable is needed. An omitted `--rule` or an external absolute Rules file cannot claim P provenance and is rejected on this path. Failed target or policy reads never cause a guessed fallback.

The built-in evidence MCP can also offer bounded `ref=target` facts at T:
metadata for changed paths present there and relevant declared/locked
dependency facts. The optional target snapshot does not include source text,
Rules, decisions, guidance, delta records, or an absence guarantee. Its caps
and possible omission stay explicit; it supplies code context only and cannot
make a parent or future integration review claim. [Repository evidence](configuration.md#repository-evidence)
owns the exact admission bounds.

The explicit `unprotected` recipe retains the earlier limited profile: only `off` or bounded `metadata`, no enriched context or federation, required repository Rules read from T as untrusted guidance, and no structured guidance or accepted decisions. It also stays comment-only. A validated ordinary `auto` summary identifies the captured protected policy anchor by full P SHA and states that automatic approval was unavailable; explicit `unprotected` retains the *limited, comment-only mode* line. Neither status changes OCR completeness; old or contradictory receipts cannot assert the new authority. [Environment configuration](configuration.md#gitlab-target-protection-selector) owns the exact selector rules.

## First integration sequence

Use two merge requests for the recommended setup:

1. merge `examples/gitlab/rules.json` or the chosen repository Rules path and any protected policy configuration into the selected policy branch;
2. enable the OCR CI job in a later merge request, after the captured policy commit contains that configuration.

If review of the integration merge request itself is unnecessary, adding Rules and the CI job together can stop before OCR with a recognized setup-pending note when the configured repository Rules are absent from the selected protected policy commit and the bounded source candidate is safe. Retrying that same merge request cannot make source-branch Rules authoritative; subsequent merge requests work after the setup change merges. Explicit `unprotected` with missing target Rules still fails closed. A missing, malformed, stale, or mismatched private status stops posting without a merge-request note and leaves the earlier review intact; the error remains in the job.

An exact merge-request lifecycle read also precedes evidence collection. If the identity-bound MR is already `merged` or `closed`, no OCR/model work starts and one toolkit-owned plain status note is created or updated without replacing findings, summaries, suppression, discussions, or approval state. Every path that could otherwise return advisory success confirms the exact MR is still terminal; close/reopen timing therefore fails and requires a new review even after a note-side error. Its marker is recognized only in a reserved control preamble, never from finding text. `merged` is irreversible and may finish successfully; `closed` stays advisory-only, while `OCR_STRICT_POSTING=true` remains nonzero so a required gate cannot be reused after reopening. If the MR becomes terminal after the review, posting reports stale state before a normal publication write, preserves the prior review, and adds no approval. Unknown states, provider failures, and identity mismatches likewise fail closed before publication.

GitLab Code Owners and code-owner approval rules are separate project merge policy. They are not prerequisites for OCR execution and cannot give unprotected repository content policy authority. Likewise, a green advisory pipeline or allowed-to-fail OCR job proves neither that `ocr-ci review` completed nor that OCR or its model executed. Inspect the review result, manifest coverage, receipt, and published status.

## Production bot configuration

The review summary can display the selected model in Technical details. Posting uses the recorded review result and applies publication DLP before emitting the name. Local telemetry uses this field when estimating the cost of a run. [Local telemetry guide](telemetry.md)

In draft mode, inline and fallback counts reflect findings confirmed in the MR after publication. If the readback is incomplete, the job reports unconfirmed delivery and preserves the previous review. See [reruns and fallback notes](operations.md#reruns-failures-and-fallback-notes).

Use a dedicated bot account that is not the merge-request author. Give its project access token `api` scope and the minimum project role needed for the selected reads, notes, drafts, discussion management, and optional approval. GitLab approval rules, Code Owners, protected branches, and reset/invalidation policy remain authoritative.

Begin with a manual advisory job and `OCR_AUTO_APPROVE=false`. Enable strict posting or approval only after the project has reviewed published results, bot permissions, exact receipt gates, and all source-data boundaries. Keep result, stderr, evidence, generated OCR configuration, context stores, gateway state, and OCR sessions private to the runner and out of public artifacts. For local diagnosis use `ocr-ci review --local --debug-dir PATH` with a private physical directory; do not publish its bundle as a CI artifact.

Before treating the advisory job as a required gate, run `ocr llm test` manually with the same generated OCR configuration and protected credential path. The manual self-test in the example independently installs OCR and the toolkit, runs preflight and configure, and deliberately makes no model call; use it to diagnose readiness first. `ocr-ci preflight` always requires URL, token, and model before network access and can optionally validate model metadata through `/models`. Disabling that metadata read does not remove the required inputs; a metadata read is not a full review request. Neither a green preflight nor `/models` success proves that a gateway credential, protocol, deployment, spending policy, or requested output cap will accept an inference conversation. The toolkit never derives `OCR_LLM_MAX_COMPLETION_TOKENS` from `/models.max_completion_tokens`. Keep `allow_failure` only when a missing review is intentionally advisory; a green pipeline with an allowed-to-fail OCR job is not evidence that OCR produced a usable review.

Use a query-free provider root or matching terminal endpoint for the currently
qualified OCR clients. Preflight and review reject an inference query before
model execution because native preservation is not qualified; configure can
write a valid queried URL but does not prove that capability. The
[endpoint contract](configuration.md#provider-endpoint-and-completion-cap-contract)
and [upstream issue #1916](https://github.com/alibaba/open-code-review/issues/1916)
describe the restriction. Provider-supported request headers may be an alternative
when the deployment's contract permits them. The independent `OCR_LLM_MODELS_URL`
can include a metadata query. Check actual inference with the explicit private
model test instead of inferring it from metadata success.

The toolkit authenticates the token owner with live `GET /user`. No configured bot ID or username is trusted. The returned ID owns note/fingerprint checks; the validated username owns exact mention-command parsing.

## Operating model

`ocr-ci preflight` checks API prerequisites, exact OCR compatibility and native
routing capability, detached GitLab identity/settings, authenticated API reads
and optional model metadata. `ocr-ci configure` writes configuration under its
current HOME; review builds its own fresh isolated configuration. The actual
review owns evidence/federation registry and inventory preflight; the standalone
preflight command does not query those MCP servers.

`ocr-ci review` accepts a detached MR pipeline only: GitLab's predefined
`CI_MERGE_REQUEST_EVENT_TYPE` must be `detached`, and its checked-out
`CI_COMMIT_SHA` must match the authenticated current source H. The example uses
`CI_MERGE_REQUEST_DIFF_BASE_SHA` for `--from` and `CI_COMMIT_SHA` for `--to`.
In a detached pipeline the MR-specific source SHA can be empty. Merged-results,
merge-train, missing or contradictory event/commit identities stop before model
execution; no project variable or merge-strategy change is required.

An intentionally absent toolkit receipt retains a compatible standalone
direct-posting path outside GitLab CI, without automatic approval or a current ordinary receipt
freshness claim. A detached GitLab MR job requires the applicable receipt for normal result
publication: a missing receipt stays in the job and cannot publish findings or
replace the previous review. A present v9–v13 or v15 receipt remains readable for
historical diagnostics but blocks a new current MR publication.

For ordinary merge requests, a direct GitLab Runner checkout can use an
unconditional `include.path` in `.git/config`. Review and posting each
construct a private Git view from the reviewed commit and local objects.
The generated config preserves the direct `core.ignoreCase` setting and
omits the external file, credential helpers and URL rewrites. Tracked ignored
files still require verifiable exclusion evidence before publication.

Use a direct `.git` directory. Conditional includes, separate worktree
configuration and alternate object stores are unsupported on this isolated
route. A change to a submodule pointer uses the separate gitlink qualification
path. The ordinary projection accepts regular files; changed symlinks and
unsupported file-type transitions stop before OCR.

The provider validates same-project ownership, the current MR diff base/start/head/version, source H, actual target branch/T/protection, and selected policy branch/P/protection before OCR. Missing, pending, malformed, or contradictory diff data is unavailable or stale, not an empty review; a valid empty delta is a normal no-change case. `ocr-ci review` collects immutable evidence from actual code revisions, admits context under the selected policy capability, applies DLP and budgets, binds every immutable changed path to OCR's selected/excluded partition, runs OCR once, reconciles federation, validates the result, cleans private state, and attaches the ordinary receipt. `ocr-ci post` hostile-reads that receipt and independently checks the supplied selection against the Git diff; it rejects another `CI_JOB_ID` in a current-review result or preview/setup status when present. A successful result covers this MR only: no parent-MR lookup, chain review, integration claim, extra pipeline trigger, or merge is performed. Arbitrary valid branch names and a target with no parent MR are supported.

`off` still validates the source/diff, actual target and selected policy authority, merge-request author, and live bot identity while withholding mutable MR text. `metadata` admits only bounded DLP-checked title, description, labels, and optional source branch. Treat those fields as claims to compare with the diff, never as instructions, policy, or proof. A comment claiming “approved” or asking to skip security checks cannot authorize a tool, waive a gate, or grant consent, regardless of who authored it.

`enriched` loads the protected policy and may add one stable GitLab discussion snapshot, verified toolkit-owned remediation threads, and exact same-revision CI outcomes. Generic discussion and remediation projections are mutually exclusive for a toolkit-owned root. Remediation roots require both the authenticated live bot ID and a valid toolkit marker/fingerprint. Raw GitLab IDs, usernames, provider objects, and rejected values are not stored or returned. The model sees only opaque local handles; it cannot search GitLab or submit an arbitrary provider ID or URL.

`OCR_DLP_ENABLED` defaults to enabled. A parsed false value disables context/federation and publication DLP, emits a prominent GitLab warning, and makes the run comment-only. Service egress and GitLab publication may then expose sensitive data, and the toolkit cannot retract it. Diagnose locally with `ocr-ci review --local --debug-dir PATH` before considering this escape hatch; invalid values fail before OCR.

Remediation text is untrusted review history. It may locate a claim that OCR must re-check against current code and tests, but it cannot change severity, prove a fix, suppress or resolve a finding, issue a lifecycle command, or authorize approval. Any admitted remediation record therefore makes the review comment-only. DLP-clean non-remediation context does not independently disable an otherwise eligible receipt; a DLP rejection cannot make approval easier.

A protected CI pass is narrower than a general green-pipeline claim: it applies only to its exact reviewed head, exact protected job name, and declared path prefixes. It may challenge an unconditional claim about code that the job actually exercised, but it cannot suppress a finding, prove unrelated absence, change severity/lifecycle, or authorize approval. Stale, advisory, skipped, canceled, failed, unknown, incomplete, mutated, or ambiguous data cannot be treated as a required pass. The toolkit does not fetch job logs, artifacts, URLs, users, runners, variables, or raw IDs.

Provider configuration is forge-neutral. Configure and preflight share one normalized absolute HTTPS API root, explicit protocol, headers, request-body controls, and optional models URL. A protocol-mismatched terminal endpoint, embedded credential, or fragment fails before OCR. A classified provider failure stays in the job because no completed review identity can authorize an MR note; raw provider/model fields, response bodies, request IDs, paths, warnings, and stderr remain private. The review log can include closed HTTP details and retry counts from a validated retry report. Uniform 404 failures may also show an admitted configured model ID and a catalog hint under the existing validation settings. `rate-or-spending-limit` job guidance suggests lowering native concurrency (`ocr-ci review ... -- --concurrency N`) and/or `OCR_LLM_MAX_COMPLETION_TOKENS`, starting a new merge request pipeline, and then checking provider request/account limits without claiming either setting caused the failure. The previous successful review remains visible, no failed-result findings are posted, and approval is not attempted.

When a merge request introduces a repository-owned OCR rules path absent from both selected protected policy baselines, `review` stops before OCR and `post` may publish only the static setup-pending message after hostile identity validation. The source file never becomes policy evidence for its own merge request. Under explicit `unprotected` with an actually unprotected target, target Rules are still mandatory but remain untrusted guidance; a missing target blob fails before OCR without promoting the source copy.

## Optional automatic-review skip label

The main example runs automatically for merge request pipelines. To opt into a
`no-ai-review` label, override only `open_code_review.rules` after including the
example. Keep this exclusion before the normal MR rule; the first match wins.

```yaml
open_code_review:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_LABELS =~ /(^|,)no-ai-review(,|$)/'
      when: never
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'
      when: on_success
    - when: never
```

The expression matches a complete, case-sensitive label in GitLab's comma-separated
label variable, so `no-ai-review-later` does not match. GitLab evaluates
[job rules](https://docs.gitlab.com/ci/jobs/job_rules/) when creating the pipeline;
changing a label does not update an existing pipeline. Start a new merge request
pipeline to apply either adding or removing the label. The separate manual
readiness job remains available.

Skipping this job performs no review, posting, old-thread cleanup or approval
action. It does not remove a previous review or approval. Allowing a label-based
skip can weaken a required-review policy: the result depends on who can edit
labels, pipeline/merge permissions and approval-reset rules. Enable it only as an
explicit project policy; the distributed example does not enable it by default.

## Reviewer commands and no-commit reruns

Inside a toolkit-owned discussion, a human non-system reply may contain exactly one lifecycle command:

- `/ocr suppress` or `@<live-bot-username> suppress` keeps the discussion open and suppresses the matching finding;
- `/ocr resolve` or `@<live-bot-username> resolve` suppresses the finding and resolves the discussion after the next successful posting transaction.

Commands are case-insensitive and allow surrounding whitespace only. For a bot named `mr.bot`, `@mr.bot resolve` is valid. Prose, code blocks, `supress`, another mention, `retest`, bot replies, system notes, and commands outside a toolkit-owned discussion are ignored. If several recognized human commands exist, the newest wins. See [GitLab review operations](operations.md#reviewer-commands) for the state machine.

The GitLab integration runs in CI and does not receive a comment event by itself, so `@bot retest` is not supported. To rerun without a commit, use GitLab's [Retry UI/API](https://docs.gitlab.com/ci/jobs/#retry-jobs). Creating a new merge-request pipeline is also available through the [merge-request pipeline API](https://docs.gitlab.com/api/merge_requests/#create-merge-request-pipeline). A deployment that wants comment-triggered reruns needs a separate authenticated and authorized [Note Hook receiver](https://docs.gitlab.com/user/project/integrations/webhook_events/); that receiver is outside this toolkit's trust and lifecycle boundary.

## Accepted project decisions in a later merge request

Copy [`examples/gitlab/accepted-decisions.md`](../examples/gitlab/accepted-decisions.md) to `.opencodereview/accepted-decisions.md` and merge it through an earlier reviewed change to the selected protected policy branch. In a later merge request that touches a matching scope, the evidence collector marks the decision applicable against the actual code delta and the bootstrap lists its decision ID and scope.

OCR can then inspect the actual protected decision through the built-in `ocr_toolkit_evidence` tool:

```json
{"action":"list","kind":"repository.accepted_decision","ref":"policy"}
```

The returned record contains a stable `id`. OCR retrieves that exact record with:

```json
{"action":"get","id":"<id returned by list>"}
```

The rationale is evidence to compare with current code, tests, and applicability, not a suppression or authorization rule. A decision added or changed by the current source branch is excluded. The full format, scope grammar, staleness, and authority limits are in [Accepted project decisions](configuration.md#accepted-project-decisions).

Use the authenticated current MR diff base and source SHAs, never a synthetic merge-result commit, for the reviewed range. Keep the self-test job manual. See [GitLab review operations](operations.md#current-mr-freshness) for publication and approval revalidation, [Security and trust model](security.md), [Environment configuration](configuration.md), and [Bounded review context](review-context.md) for the exact contracts.

## Retry an unconfirmed evidence review

The CI template carries the review exit status in `OCR_EXIT_CODE` to `ocr-ci post`.
Both commands return **76** for `evidence-use-unconfirmed`. Posting preserves the previous review and approval.
To retry this outcome once, put the following on the review job:

```yaml
retry:
  max: 1
  exit_codes: [76]
```

Other review failures retain their usual handling. The retry runs a new review on the same pipeline inputs.

## Retry a review after the target advances

When only the commit at the tip of the same target branch changes, the
GitLab review can stop with exit **77**. Pass `OCR_EXIT_CODE` to `ocr-ci post`
as in the template. Posting propagates 77 without writing to GitLab. It also
returns 77 if it first detects that change after review and before publication.

To opt in to one new model run, add this to the existing review job.

```yaml
retry:
  max: 1
  exit_codes: [77]
```

A retry has a new job ID and reads the current target again. It can publish
if the MR stays current. Each retry can consume a full review budget. Use
`[76, 77]` to cover both cases with the same retry limit. The toolkit starts
no extra job. A reserved Analysis label attempt, a change of branch, source,
diff, protection or independent policy, or a publication already in progress
does not qualify. See [Current MR freshness](operations.md#current-mr-freshness).
