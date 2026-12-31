# Local GitLab review reports

Use `ocr-ci telemetry` on a workstation to measure delivery and the surrounding merge request process. An authorized collector reads GitLab with `glab`. Anyone authorized to hold the private snapshot can later generate the HTML report and aggregate JSON offline with the toolkit alone.

## Try the offline demo

From a Toolkit source checkout with uv and the CLI installed, generate a fictional
five-project history in a fresh directory outside your checkout. The generator
uses only the Python standard library. The report needs no GitLab or provider
access. All links point to an example domain.

```sh
demo=$(mktemp -d "$HOME/ocr-demo.XXXXXXXX") && demo=$(cd "$demo" && pwd -P) || exit 1
(umask 077 && uv run --frozen python scripts/telemetry_demo.py > "$demo/snapshot.json")
ocr-ci telemetry report --state-dir "$demo" --lang en
ocr-ci telemetry report --state-dir "$demo" --lang ru
```

Open `report.html` in the printed directory. Compare projects in **Impact**,
then select a linked cell in **Review quality** to inspect the matching
findings in **Review results**. Switch to **Operations** to investigate
the failed jobs. When there are more than 400 findings, totals cover all
findings and direct links are disabled to avoid opening partial lists. Try `--anonymize --no-costs` for the aggregate view.

## Collect and refresh

Older v1 demo snapshots without review note IDs still support offline reports.
Refresh needs stable IDs to match publications. For these snapshots, collect
into a new state directory and keep the original snapshot for comparison.

Run the first collection from a directory where `glab` selects the intended GitLab instance. Check that context with `glab auth status`. Collection requires an HTTPS instance URL in the authenticated user's profile. For an update, select the same instance recorded in the snapshot. Use a project ID or namespace/path to select a project. Repeat `--project` for more than one.

```sh
ocr-ci telemetry collect --project example/service --from 2026-11-01
ocr-ci telemetry collect --update
```

Without `--project`, discovery uses projects with observed contributions by `mr.bot` visible to the signed-in user. This population can miss projects with no bot activity. An explicit selection includes accessible projects with zero events. Each selected project's MR population includes MRs created during the period, including MRs with no observed review. `--bot` changes the exact bot username. `--job-name` replaces the default `open_code_review` job used to count attempts and can be repeated. The default excludes the sample self-test. Explicitly selecting `--job-name open_code_review_self_test` includes qualifying attempts from that job. A published Toolkit result can still be observed if job history is unavailable.

The first collection defaults to November 1, 2026 through today in UTC, inclusive. `--from` and `--to` accept ISO dates. Updates retain the original scope and job selection. A moving end date advances to today. An explicit end date stays fixed until extended with `--update --to`. Use another state directory for a different population or a fresh observation history. Updated snapshots retain previously observed publications. A message already deleted before the first collection is unknown.

Use `collect --job-timings` to read traces from verified completed review
jobs. For an existing snapshot, `collect --update --job-timings` also
checks unchanged MRs whose eligible jobs have not yet been sampled. Ordinary collection and
offline reporting make zero trace requests. Updates keep previously
verified trace observations for the same attempt, including when trace collection is
disabled. Resume an interrupted collection with its original trace setting.
Each trace has a separate bounded read with no retry. Inaccessible,
expired or oversized traces leave timing coverage incomplete. After a read,
even an empty one, the job identity prevents another attempt on update.
Jobs skipped for lack of budget remain eligible for the next update.
Use a fresh collection to retry earlier failures. The parser accepts complete
job lines with or without the Runner UTC timestamp and `01O` or `01E` prefix.
Only closed outcomes, numeric signals and the job identity required to match the same verified
attempt are kept in private state. Raw trace text never enters the snapshot,
checkpoint or report.

The period selects MRs by creation date. Cohort totals include observations of those MRs available at collection, which may include a review published after the period. Calendar charts count publications and other events by their own dates inside the period. The fourteen-day completion comparison uses the earlier of the period end and collection time.

Collection retries a timed-out or transient API read once, including a failed `glab` read without an HTTP status. On interruption, repeat the same command with the same GitLab account and state directory. Completed MR observations are saved privately between reads. Continuation checks the original host, account, bot, projects, options and dates. An interrupted rolling collection keeps its original end date. The last complete snapshot remains usable until the update commits. A resumed collection can combine observations made at different times. After repeated interruptions, an MR already refreshed during that collection can retain the discussions and reactions observed on the earlier attempt. Run `collect --update` to check updated MRs, reviewed MRs and incomplete sources. For a fresh observation of every selected MR, collect into a new private state directory.

For faster routine updates, run `ocr-ci telemetry collect --update --quiet-after 14`.
This keeps the previous discussion observations for unchanged, fully observed
merged or closed MRs whose last update and terminal event were both more
than 14 days old at the previous collection. New pipeline activity, missing
sources and required timing reads still trigger work. Use the same option
to resume. The report indicates how many optional refreshes were skipped.
Late reactions can be invisible until the next ordinary `collect --update`.
Run an ordinary update before using feedback to evaluate review quality.

Toolkit 0.19.1 can report from a 0.19.0 snapshot. Install the new reader
before updating a shared snapshot. When `collect --update` rereads an MR
and observes its reactions, it records the number of accounts that gave
both thumbs, including zero. Older findings can be reported as they are.
Keep a private copy of the old snapshot before updating if you may need
to roll back to 0.19.0, which rejects snapshots containing `both`.

On MRs with several candidate notes, collection can check empty reaction
lists together via GitLab GraphQL for ordinary notes, discussions and inline
diff comments. Notes with reactions or missing from the response still use
the individual API. An unknown note type or a duplicate note number makes
the collector retry the whole lookup through REST. No extra setup is required.

## Generate the report

```sh
ocr-ci telemetry report --lang en
ocr-ci telemetry report --lang ru --anonymize
```

Each command prints a fresh local directory containing `report.html` and `report.json`. Open the HTML locally. The command can run with an empty network environment, without the OCR executable, a model key or `glab`. `--lang` overrides `OCR_REVIEW_LANGUAGE`; English is the default. The JSON uses stable English field names in both languages.

## Read the report

### Which projects and MRs need attention?

Start in **Impact**. The first screen shows reach, confirmed suggestion
applications, typical time to merge and estimated spending alongside the share of results with known costs.
The share of total spending covered is unknown. A change with several delivered checks contributes once to
reach. A partial result still counts as delivery. For the typical time,
half of the merged changes with known dates took this long or less.

**Print current section** prints the open view and any expanded details.
Open **Impact** to print the summary with the first six projects in each list.
Blue marks activity, green marks confirmed success, amber marks constraints
and red marks failures. Text, counts and line styles also carry meaning.

Compare projects with themselves before and after the first observed job.
The summary uses the share merged within two weeks. Each eligible project
contributes the same number of changes on either side. The report flags
a conclusion that changes when projects are weighted equally or one is
removed. Check the per-project comparisons and the more detailed timing
and change-size breakdown in Review quality. Selection, staffing and
other changes can affect timing. This comparison cannot prove causality,
hours saved or a financial return.

Compare the number of MRs opened in each project with the number that received a review. The project table also shows whether the default branch currently defines one of the selected CI jobs. A dash means GitLab could not confirm the configuration. Historical attempts come from the jobs observed during collection.

The inactivity table groups open MRs after 15 full days without an observed human action or revision. It separates ready MRs, drafts and archived projects, and highlights MR counts at 90 days. Open the MR details in the named report to follow a link to the MR. Missing discussion or revision history leaves inactivity unknown.

### What happens after a review?

In **Review quality**, read the fraction next to each outcome. The share of checked MRs with confirmed code changes is a lower bound when some revision histories are missing. Repeat checks are counted among MRs with observed changes. For MRs with visible bot output, the report shows how often the author replied, reacted or resolved a thread. MRs with an unknown response have their own count. A later commit alone cannot establish what prompted a change.

For merged MRs, compare time to the first assigned reviewer's action with time from that action to merge. Each interval shows how many comparable MRs supplied its timestamps. The timing comparison appears at 70% coverage for both intervals and excludes confirmed author-only completions. Participant rows require five comparable MRs in a role. A project's before/after comparison requires ten comparable MRs on each side.

### Which feedback was useful?

**Review quality** shows individual observations by severity and category.
Darker cells mean more observations. A verified inline finding or a
single identifiable fallback finding contributes one observation. Summary
counts can include other findings. A multi-finding note cannot establish
which item received a reaction.

- A rating answers whether the finding is right. An accepted risk is a
  confirmed finding even when the team leaves the code unchanged. Under
  this reporting convention, one account confirms with thumbs-up alone,
  rates a finding wrong with thumbs-down alone, or partly confirms it
  with both thumbs. Repeated reactions in one direction count once per
  account. Known bots are excluded, and the snapshot stores only counts.
- A finding is fully confirmed when all verdicts confirm it, partly
  confirmed when at least one account gives both thumbs and none gives
  thumbs-down alone, wrong when all accounts give only thumbs-down, and
  disputed when a thumbs-down-only verdict accompanies a different verdict.
- The Overview and Review quality show `fully_confirmed_rating`,
  `at_least_partly_confirmed_rating` and `disputed_rating`. The second
  share combines fully and partly confirmed findings. All three use every
  rated finding as the denominator. The older `positive_rating` in JSON
  measures positives among single-direction ratings, `ratings.mixed`
  counts findings with both directions and `rated_coverage` measures the
  rated share of all observed findings. `verdicts.legacy_mixed` identifies
  earlier findings with both directions and unknown overlap. They enter
  the denominator alone, making the three new shares lower bounds.
- `quality.proposal_application` divides applied suggestions by distinct
  suggestions with a known outcome on each note. For example, one applied,
  one unapplied and one unknown give 1/2 applied and 2/3 outcome coverage.
  Only a confirmed GitLab [suggestion state](https://docs.gitlab.com/api/discussions/)
  counts. Replies, resolution, positive ratings and later commits do not
  establish that a specific suggestion was applied or a defect prevented.
- `quality.by_category`, `quality.by_severity` and per-project results use
  the same definitions. Findings with unknown category or severity have
  their own row in the corresponding breakdown.
  A repeated identity signals a matching earlier finding on that MR.
  Repetitions alone cannot show whether a defect persisted. Unknown source
  history or ordering limits the comparison. A dash means unavailable.
  Check source coverage before comparing teams.

**Review results** starts with open work. Inspect unfinished checks and
changes since the last comparable review. Filter by project, MR author,
MR state, discussion state, severity, category or latest outcome. Follow
a validated MR or note link to read the original discussion in GitLab.
The list shows 40 items at a time and includes up to 400 prioritized
findings. Each separate action list includes up to 100 MRs. Filters apply
to the included list. Aggregates use the full observed population.
Anonymized reports show groups without discussion links or author filters.
Sorting applies before pagination. If a link names a filter value absent
from this report, that filter resets to all values. A comparable final
interval with new commits can place an MR in the recheck list even if an
earlier interval was unavailable.

### Check the findings independently

In a named report, open **Private sample assessment** in Review quality.
The deterministic sample alternates projects and severity/category groups
for up to 24 individual findings. Check each against the original change.
Classify useful feedback, valid but low-value observations, false positives
and duplicates separately. Independently inspect up to 12 other changes
with a verified complete review reporting zero findings. The sample requires
a published revision marker matching the MR head at collection and a
comparable revision history. Older unlinked summaries are ineligible.
Contradictory coverage counters disqualify an otherwise empty sample.
A disabled DLP filter indicates only that this filter omitted nothing.
Other publication steps can still discard a finding.
Check for later pushes before judging a live MR. Record whether
you found an issue. Leave inconclusive checks unknown.

Percentages use only classified items in each sample. Consider the number
of false positives alongside the classified and unknown counts for each MR.
The breakdown covers only sampled comments. A single MR can contribute
several comments, and a single classified comment can yield 100%.
These samples help decide what to investigate.
They cannot establish overall precision, recall or the number of missed bugs.
The assessment has no effect on GitLab, approvals, the snapshot or report JSON.

Export the choices before closing or reloading. The private JSON contains
a schema identifier, a sample digest and ordered choices. Import validates
the whole file against this sample before replacing your choices. A different
collection can change the sample. JavaScript enables filters, navigation
and assessments. With scripts disabled the sections and links remain readable.

### Did the job deliver a review?

A separate Analysis note and its link do not count as another review or
finding. The summary reader accepts both historical English and translated
retained-finding counts independently of the current report language.
Analysis totals belong to that note. Do not add them to primary review
usage from the summary. The separate `analysis` aggregate reports complete,
partial, failed, skipped, interrupted, unavailable and unknown outcomes,
recognized reasons and token coverage. Each note contributes once. Weekly
counts use its latest verified edit time, falling back to creation time.
Older snapshots can lack both the individual `findings` and `analyses` lists.
Run `collect --update` to refresh accessible discussions. Retained evidence
can outlive access to the original note. Inspect source coverage for gaps.

In **Operations**, compare the job outcome, publication status and available usage. A successful CI job can publish a partial review. Look at the revision/output matrix to find checked MRs with no visible bot output. The calendar counts the bot account's visible GitLab actions across projects. Each square is one UTC day. Its shade shows activity relative to the busiest day.

Pre-start wait includes the time from job creation to start across observed
attempts. Where GitLab supplies a valid runner queue duration, the report
subtracts it from each attempt's wait before aggregation. For example, a
600-second wait with a 3-second runner queue leaves 597 seconds of other
pre-start wait. Earlier pipeline stages are one possible cause. Older
snapshots can supply the total without a split. The JSON key
`delivery.latency.queue` preserves the historical successful-job metric.

Automatic approval refusals count one primary reason per recognized publication,
including skipped reviews. The reason comes from its Technical details.
Unknown published reasons count as Other.
Older snapshots without that field contribute to the coverage denominator.
Guide text and additional blockers do not contribute primary reasons.

The Operations job trace panel shows median, p90 and sample coverage per
observed timing. Review phase times are differences between observed
milestones, and an unobserved endpoint leaves the interval unavailable.
The timing reader ignores separate `OCR file checkpoints:` lines. Only
final coverage contributes file outcomes.
Periodic waits show the longest observed elapsed wait for that phase per
job. They are separate from milestone intervals. Evidence MCP store read
can include both stores, and time to readiness requires a successful store
load event. Both values are maxima from the evidence receipt. Posting
times use the toolkit's exclusive phase partitions. Request counts and
retry counters are available in aggregate JSON.

Operations also groups observed stopped reviews and refusals to publish by
reason. Each verified job trace contributes at most one spend observation,
and a retry with a different job ID contributes separately. The table shows
the number of attempts with known usage and sums their reported tokens. Zero
is a reported count, and a dash means usage was unavailable for every attempt
in the row. These observations are also available as `delivery.review_spend`
in the aggregate JSON. They are separate from the cost estimates for published
reviews.

The technical summary counts current findings retained from earlier inline discussions or verified fallback notes separately
from new inline or fallback publications and reviewer suppression. Current
summaries state the count, including zero. Older summaries with an explicit
positive retained count contribute that observation; a snapshot without the
field supplies no observation. Field coverage shows the denominator. The
collector reads GitLab publications; local review skips and their original
run identifiers appear in the private local review outputs. Draft summaries record `missing_published_note` when a complete discussion readback found no matching inline note and the finding was delivered in fallback.

The aggregate `fallback_reasons` also distinguishes `outside_gitlab_diff`,
`collapsed`, `too_large` and `deleted_file` in current draft summaries.
These are comment counts. Older `invalid_position` counts stay unchanged.
See [fallback diagnostics](operations.md#reruns-failures-and-fallback-notes).

Select a table heading to sort. Hover over a chart or focus it and use the arrow keys to inspect observations. In the calendar, left and right move by week, up and down by day. On a time series, Home and End select the endpoints. Escape closes the readout.

| Data in GitLab | What the report can observe |
| --- | --- |
| Toolkit status and summary notes | Pre-model stops, review outcomes, partial findings, terminal lifecycle and status-note classifications. Some failures end after a CI attempt without publishing a note. |
| Findings and technical details | Finding counts, severity and category, posting placement, suppression, review mode, selected/completed/reused/failed/waived coverage, and repository coverage when published. |
| Publication DLP and federation signals | Validated counts by stage and reason, including source classes where present. A source can contribute to several counts. Neither a matched value nor an argument to a tool is part of the report. |
| Usage lines | Token buckets, OCR tool attempts, MCP use and completed evidence actions. A missing line provides no observed zero. |
| Jobs and project-scoped MR data | Attempts, retries, snapshots of discussions and reactions, approvals, dates and comparable first-parent changes. Restricted or incomplete sources limit the observations available. |

The collector verifies the configured bot's identity before interpreting its messages. A human quoting an entire Toolkit summary contributes no bot publication. Review and posting modes can expose different fields; the report records what GitLab actually received.

A complete rerun with no new findings can still have open findings on the
current revision. When the status reports this, the result does not count
as clean, even if automatic approval is disabled.

### GitLab file reuse

The Operations panel and `technical.counts.gitlab_history` cover only
[shortened MR reviews](gitlab.md#experimental-file-reuse) with an explicit
history statement, matching file counts and blocked approval. They show
fresh completions, skipped files with verified evidence and skipped files
whose evidence could no longer be verified at publication. The last case
also increments the count of reviews with lost proof. Counts are per
observed summary. A file can appear in more than one review.

Skipped files are already included in exclusions. When a group history
statement reports fewer skips than total exclusions, the localized reason
counts must add up and include at least that many user exclusions. The
explicit history statement identifies the skipped subset. Legacy file
history statements still require an exact match to total exclusions.
Do not add skipped files to native
OCR reuse or count them as completed. Ordinary full reviews, including
fallbacks before dispatch, cannot establish how often reuse was requested.
Older notes without these signals supply no observation. The report cannot
infer savings from skipped files or recover results that never reached GitLab.

### Cost and model coverage

Collection uses the configured provider's model catalog and headers, including
`OCR_LLM_MODELS_URL` or the catalog derived from `OCR_LLM_URL`, and
`OCR_LLM_TOKEN`. Catalogs can publish per-token `prompt`, `completion`,
`input_cache_read` and `input_cache_write` prices. The private snapshot stores
the whole rate set and its capture time for each model. When an update
returns a valid rate set for a model, it replaces the previous set. When the
catalog is unavailable, omits a usable set or lists conflicting valid sets
for the same model, a valid saved
set keeps its original capture time. The CLI warns with counts of retained
sets and models without rates.

The offline report shows the common capture time only when all saved rate
sets share that known instant. It marks mixed or unknown dates alongside the
estimate and pricing coverage. JSON exposes these facts as `scope.prices_at`
and `scope.prices_at_status`. Per-model capture times remain in the private
snapshot. Legacy snapshots can still supply a common capture time. The
snapshot has no provider identity, so rates matched by model ID give a
last-known estimate for the recorded usage. Actual billing can differ.

New GitLab review summaries can include the model selected for that run alongside token usage in Technical details. The toolkit publishes the model name when the native result agrees with the run's configured model and the field passes DLP. Some legitimate IDs, including certain dated identifiers, can resemble protected values. In that case the review continues with the model field omitted. A provider may route a model alias internally. The report uses the published name for pricing and preserves it in the private snapshot.

Older messages can lack the model name. Use `collect --assume-model <id>`
to supply a model for those results. Add `--assume-model-since YYYY-MM-DD`
or `--assume-model-until YYYY-MM-DD` for inclusive UTC bounds on the
publication date. A recorded model takes precedence and an explicitly
rejected model identity is ineligible for fallback. The assumption stays
in the private snapshot and applies to subsequent updates until replaced
or cleared by a collection with `--no-costs`. Resume an interrupted
collection with the same effective assumption and dates.

Otherwise, collection can read the project's `OCR_LLM_MODEL` variable for
the default environment scope. Its value and observation time stay in the
private snapshot. Earlier jobs may have used a different model. The report
labels the model recorded in the publication, the operator assumption and
the current project setting separately. It counts missing model, priceable
usage and catalog rates as separate reasons for unavailable estimates.

Reading a project variable can require more access than reading MRs. If the
variable is inaccessible, protected, masked, hidden or scoped to another
environment, collection continues. Missing usage or prices reduce cost
coverage. The report shows the denominator for priced results. A catalog is
requested only when a model is available. `collect --no-costs` skips both
the project-variable and pricing requests and clears the saved rates and
capture times. `report --no-costs` hides pricing in the outputs while keeping
the snapshot available for later reports.

The `quality.cost` estimates separate cost per priced successful result,
cost per change with all published model results priced and total priced
spend on failed results. Each has a pricing fraction and counts by source.
A change counts under current project settings if any estimate needed
that fallback. It counts under the operator assumption if at least one of
its estimates uses that assumption and none use the project setting.
Unpriced results and separate Analysis usage are excluded.
Cost per applied proposal and retry spend stay unknown because the
publication cannot reliably associate those events with a priced run.

**Cache and spend.** Separate cache reads and writes use the catalog's
`input_cache_read` and `input_cache_write` rates. Only the remaining input
uses the standard prompt price. If a positive cache count lacks its rate,
the result stays unpriced. Old summaries without cache counters may
overestimate costs because all unclassified input uses the prompt price.
Check the coverage alongside daily totals and the most expensive reviews.
An estimate excludes unpriced results.

### How caching affects estimated spend

In the cost panel, first check how many priced reviews report reads, writes
or either counter. The comparison uses only reviews reporting at least one.
For example, if 12 reviews have prices and eight report cache activity, both
amounts cover the same eight. The total above the panel still covers all 12.

- **Full price** charges every input token at the standard rate.
- **With cache** applies the recorded read and write rates to those tokens.
  Both estimates charge the same output. Unclassified input uses the standard rate.
- **Estimated savings** subtracts the second amount from the first. A write
  premium can make this negative. The percentage uses the full price as its
  denominator and stays blank when that price is zero.

The cached input share divides reported reads by all input tokens on reviews
with a read counter. It measures tokens, not the share of requests hitting
the cache. See the [six-run example](model-study.md#how-much-did-caching-change-the-estimate).

In loopback checks with OCR 1.15.1, the native summary omitted both absent
and zero cache counters for Chat Completions, Responses and Anthropic Messages.
An omitted counter cannot confirm zero usage. An explicit zero in a stored
summary counts as reported. If neither counter is available anywhere, the
report leaves savings unknown. Use `technical.cost.cache_effect` in the
offline JSON. The calculation uses existing snapshots and needs no provider calls.

### Compare review versions

New review summaries record the running toolkit release and the verified OCR
version. They also report UTF-8 bytes for the prepared instructions, the
prepared context store and the serialized built-in evidence MCP tool replies.
The last counter excludes line delimiters and is kept separately from the
size of the static inputs. These measurements do not measure how many tokens
the provider receives. Unknown sizes remain distinct from observed zeros.
Older snapshots remain readable. Optional job-trace collection recovers
historical versions when one authenticated job with matching setup lines and
revision covers the creation time of an unchanged review summary.

Upgrade Review and Post together. The Post command from 0.19.1 rejects
receipts containing the new runtime observation. Use the updated collector
for summaries with grouped warning counts.

The version comparison groups complete reviews by observed model and version
pair. It fits log tokens against log completed files with a common slope
within each model and reports the estimate for five files. It resamples merge
requests for the 90% interval. A group needs five distinct merge requests and
observations covering the reference size. Tool calls use the same reference
size with a log-plus-one transform. The change estimate describes the selected
reviews. A controlled comparison requires the same changes reviewed by both
versions.

When any priced review lacks cache-read counts, comparison totals by day,
model and version use full input prices for every priced review. The observed
cost estimate and its coverage remain available separately.

## Private files and access

The default directory is `$XDG_STATE_HOME/ocr-toolkit/telemetry` or `~/.local/state/ocr-toolkit/telemetry`. Supply the same `--state-dir` after `collect` or `report` to use another physical directory outside Git worktrees. A snapshot contains private project and MR data required for updates. Keep it, every HTML/JSON output and their directories out of repositories and CI artifacts. Directories require mode `0700` and files `0600`. For offline use, copy `snapshot.json` through an approved private channel, preserving permissions, to a private state directory on the recipient's machine.

An ordinary HTML report can contain project labels, participant usernames and MR links. The aggregate JSON uses report-local participant labels. `--anonymize` also replaces names in the HTML and removes MR links. Both forms remain private. Note bodies, code, diffs, credentials and provider error responses do not belong in the resulting files or collection diagnostics.
