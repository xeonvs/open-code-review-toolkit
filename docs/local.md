# Standalone local review

Run `ocr-ci local` from the root of your Git worktree. Choose a source below.
Read the findings in the Markdown report. You can review any local Git checkout without a GitLab or GitHub connection.
Install the toolkit and its [qualified OCR binary](../compatibility/ocr-support.json),
then configure the LLM environment described in [configuration.md](configuration.md).

| What you want to do | Where to start |
| --- | --- |
| Check a coding agent’s changes | [Get a second opinion and verify a finding](ai-assisted-development.md) |
| Check edits before committing | [Review the workspace](#review-the-workspace) |
| Check a commit or compare two revisions | [Prepare the review](#review-preparation) |
| Check a fix without repeating eligible work | [Use `--reuse` from the first review](#review-a-fix-after-an-earlier-review) |
| Finish an interrupted review | [Repeat the reuse command with fresh output paths](#continue-an-interrupted-review-on-the-same-commit) |
| Investigate affected callers | [Request Analysis](#optional-behaviorimpact-analysis) |
| Find the result and check coverage | [Read the local report](#where-do-the-results-appear) |

| Source | Command | What enters the review |
| --- | --- | --- |
| Workspace | `ocr-ci local workspace` | Final tracked edits against the captured HEAD |
| Commit | `ocr-ci local commit HEAD` | One commit against its first parent |
| Range | `ocr-ci local range BASE HEAD` | A verified ancestor and head, both resolved to immutable commits |

The command prints the report location. By default, each invocation creates
an owner-only directory under `~/.ocr-toolkit/reports/`. It holds
`review.md`, `review.json` and `review.stderr`. You can override individual
destinations with `--report`, `--result` and `--stderr`. Use fresh, separate
physical paths outside the checkout and recovery state. Avoid names
that differ only in case or Unicode normalization. See
`ocr-ci local workspace --help` or the corresponding source page for
options. Put native OCR options such as `--no-filter` after `--`.

During a long review, look for [progress updates](configuration.md#review-progress)
on the terminal every 30 seconds. With `--reuse`, file checkpoints cover
only the work sent to OCR. The final report also accounts for files carried
from local history. To silence progress for one run, use
`OCR_REVIEW_PROGRESS=false ocr-ci local workspace`. The report still goes
to its usual destination.

## Review the workspace

```sh
ocr-ci local workspace --include-untracked src/new.py
```

The snapshot records the final working copy of tracked files, including
staged additions, subsequent edits, deletes and renames. Staging one version
and then editing it again reviews the latter version. A file restored to
HEAD contributes no change. Repeat `--include-untracked PATH` for each
new, non-ignored file. Directories, globs and ignored files are refused.
An untracked `.gitignore` can determine selection. Stage it first to include
it in the review.

Workspace capture requires a direct Git checkout and a local object store.
Put path rules in tracked `.gitattributes` files. Workspace refuses
checkout-local `.git/info/attributes` and additional object stores.
Unsupported links, conflicted or sparse inputs, content transformations and
concurrent changes can stop capture. The runner never falls back to live
files. It uses rules from the base revision and disables external MCP
servers that could read the live checkout. Commit or range reviews remain
available in linked worktrees. Analysis with eligible reuse or changed
submodule pointers also requires a verified private Git view.

The snapshot is temporary. The private JSON wraps the admitted result in
`review` and identifies the original base in `_ocr_toolkit_workspace`.
Capture leaves tracked files, the user index, HEAD and refs unchanged.
It writes private lock and lease state under `.git/ocr-toolkit/`.
The next workspace capture can remove an interrupted snapshot after
proving ownership and an idle lease. Workspace output cannot be posted
to GitLab.

## Optional Behavior/Impact Analysis

[Choose a mode and check limits](review-limits.md) before committing a budget.
Advice still runs Review. For a model-free estimate append `--preview` or
`--preview=json` to the same local source command before the native separator.
For example, `ocr-ci local range main HEAD --reuse --preview` checks history
and shows the expected split. Remove only the preview switch to run the review.
The estimate never authorizes reuse by itself.

To investigate how a change affects callers, add `--analysis` to a local review.
The investigation uses the same immutable range and runs alongside the main review. It can make
multiple model requests as it reads evidence. The same modes apply to
`workspace`, `commit`, `range` and scripted `review --local` runs.

| Local option | What happens |
| --- | --- |
| `--analysis=advice` | Explain whether an investigation would help. Run the primary review with eligible reuse and no extra model requests. |
| `--analysis=auto` | Investigate only a supported change and only with a positive separate budget. Adding `--reuse` always skips automatic Analysis. |
| `--analysis` or `--analysis=on` | Investigate the entire range. A full review can seed future reuse. |
| `--analysis=off` | Override configured Analysis for this run. |

Omitting the flag honors `OCR_ANALYSIS`, which defaults to `false`.
The [one-shot `label` setting](gitlab.md#one-shot-analysis) is for GitLab MR CI only.
Set `OCR_REVIEW_LANGUAGE=Russian` or `ru-RU` for Russian Analysis labels
and diagnostics. Other languages without a catalog use English labels.
The toolkit preserves the model's admitted text.
The explicit forms `--analysis=true` and `--analysis=false` also work.
The separate Analysis budget defaults to **100,000 tokens**.
`--analysis-max-tokens-budget` overrides `OCR_ANALYSIS_MAX_TOKENS_BUDGET`.
Setting a budget alone leaves Analysis off. Explicit `0` keeps unlimited
Analysis with `--analysis` or `OCR_ANALYSIS=true`. Auto rejects zero.
An omitted budget lets auto run when recommended. The final request can
exceed the budget. The report distinguishes observed usage from the
configured limit. Missing provider prices stay unknown.

The primary limit after `--` works independently. Before starting a group,
OCR compares tokens already used plus the estimated group cost with
`--max-tokens-budget`. Even a single file can exceed a small limit.
Analysis can still make requests when no review group fits. The toolkit
warns before a local run with both Analysis and a positive primary limit.

Advice and auto print the decision before model work and include it in
Markdown and in `toolkit_analysis_advice` in the local JSON result.
The [decision rules](engineering/workspace-analysis-plan.md#evidence-used-for-local-decisions)
recognize a bounded set of Python declarations, direct consumers and CI
settings. Unsupported or ambiguous evidence can leave an important change
unrecognized. Choose explicit Analysis when you need an investigation.

```console
ocr-ci local workspace --analysis=advice
ocr-ci local commit HEAD --analysis --analysis-max-tokens-budget 100000
ocr-ci local range BASE HEAD --analysis=auto
ocr-ci local commit HEAD --analysis=off
ocr-ci local workspace --analysis --plan PLANS.md
ocr-ci local range BASE HEAD --analysis --plan PLANS.md -- --max-tokens-budget 0
```

Open `review.md` and scroll to **Behavior/Impact Analysis**. When the analysis text passes the data loss prevention (DLP) check, you can read it there. The main review has its own findings and coverage. In `review.json`, read `review.toolkit_analysis` for workspace reviews or `toolkit_analysis` for commits and ranges. Advice follows the same nesting.

The `budget` field records the effective Analysis token limit, including
an explicit zero for unlimited Analysis. Older local results may omit it.
Compare this limit with `usage.total_tokens` when usage is available.

If Analysis finishes but the report is withheld, check `report_filter` in
that object. The reason distinguishes a DLP rejection (`dlp`), a quotation
from the supplied plan (`plan_quote`) and an unfinished safety check
(`verification_incomplete`). Older results can lack a reason. The private
`--debug-dir` journal records which checks ran without copying rejected text.
For a filtered report, look in `journal.json` under `analysis_checks` for
`initial_dlp_reason` or `final_dlp_reason`. A category such as `secret`
describes the filter decision. It does not confirm a credential leak.

Read the status before relying on the conclusions. For example, `partial,
Analysis token budget reached` means OCR stopped the investigation at its
soft limit. OCR can still request a final submission with only the report
tool, including when you supplied a plan. Check the actual usage before
raising the limit. A status of
`completed, declared partial` means OCR finished and the model reported
gaps in what it verified. Increasing the budget may leave those gaps unchanged.
If Analysis fails, check whether the model submitted a report and whether
OCR rejected it. This can happen even when Review succeeded. For example,
`failed, round limit reached · OCR rejected the submitted report` means
increasing the token budget alone may not help. If the console says
`stop reason unavailable`, usage alone cannot tell you why Analysis stopped.

For a failed local Analysis, open `toolkit_analysis.diagnostics` in the
private JSON. Older results may lack this object.

| Field | How to interpret it |
| --- | --- |
| `native_stop` | OCR's loop or preparation signal. `none` means OCR indicated no loop stop. `unknown` means the signal was missing or unrecognized. |
| `errors` | Up to two error categories. `generic` carries no specific cause. `unknown` replaces unrecognized text. Missing or malformed lists and lists longer than two are omitted. |
| `budget_reached` | Whether validated Analysis usage reached or exceeded its positive soft limit. Omitted for unlimited Analysis or unavailable total usage. |

For example, OCR can reach the token limit and then give the model one
last chance to submit. If that request fails, you may see `token_budget`
and `provider_request` together. Check the provider failure before spending
more. With `not_submitted` there is no report to recover. A plan comparison
can be unavailable even after a successful Review. Keep the Review result.
These OCR versions provide no round number in the combined report.
The diagnostic never includes native error text or the session trace.

Use `--analysis --plan FILE` with API authentication and an
[OCR release qualified for plan comparison](compatibility.md#analysis-plan-comparison).
Only supply a plan you can share with your configured provider. The
[isolated input](security.md#security-and-trust-model) checks a single
UTF-8 Markdown file and treats it as untrusted claims. It accepts a direct
`.md` or `.markdown` file up to **512,000 bytes and 8,192 lines**.
Input checks also bound Markdown complexity to 32,768 parser tokens.
Long formatted checklists can exhaust that limit even below the file size
limit. Simplify the formatting or shorten the plan if this happens.
The byte limit includes the original line endings and any UTF-8 BOM.
The complete admitted plan goes into each Analysis request. A large plan
can exhaust the provider's context window or increase token costs even
when the file fits. The toolkit rejects oversized files without truncation.
It refuses links, ambiguous paths and sensitive input. The plan
cannot enable Analysis implicitly. Advice, auto, disabled Analysis and
native ChatGPT login cannot be combined with a plan.

The comparison separates supported claims, conflicts, inferences and
unknowns. The private JSON includes the admitted digest and comparison
state under `toolkit_analysis.plan`. A reported comparison still requires
human verification. Naming a plan does not add it to the diff. If the file
is itself a tracked change, ordinary review can still see that change.

Analysis can retain a shared technical identifier when its complete spelling
also appears in an independently reviewed file at the selected head. A copy
of the plan, an excluded file or a change only in your checkout cannot supply
that proof. If verification is unavailable, the strict quotation check applies.

When a report quotes the plan, the toolkit can omit the quote and retain
independent observations. The comparison remains available only when all
four categories still contain substantive text. The console and Markdown
explain edits or withholding separately from the execution status and token
usage. JSON includes these facts in `toolkit_analysis.report_filter`.

When `--reuse` is eligible, requesting Analysis reviews the full range. That
review can still supply findings for your next fix. The toolkit checks a
[private Git view](operations.md#how-analysis-reads-git) before model execution
for this combination and for reviews with a changed submodule pointer.
Both branch and detached checkouts created by `git worktree add` can use
this path. Repeat the primary review with `--reuse` in the same worktree
to use confirmed work. A separate Git directory or a bare common repository
cannot supply the private view.

If the toolkit cannot verify a linked worktree, use a direct checkout at
the same head. For a range without changed submodule pointers, you can
omit `--reuse` to forgo saving a baseline. This does not resolve a
submodule projection failure. The toolkit does not retry automatically.

Some hosts inject Git credentials and HTTP policy for their HTTPS remotes.
Plain local commit and range Analysis can run under these settings without
changing your shell or checkout. The toolkit omits a [recognized transport-only
batch](security.md#local-analysis-git-settings) from its offline Git reads.
This also applies when automatic selection enables Analysis.

If a plain local run still reports `skipped` because of Git environment overrides,
check the checkout and its intended Git settings. If isolation fails, preserve
the repository protections. For a primary review alone, omit `--analysis`, set
`OCR_ANALYSIS=false` and use fresh output paths.

With Analysis enabled, `review.stderr` stays empty. The private debug journal
records which Analysis admission checks ran, whether each admitted or filtered
the report, and a count of omitted units. It excludes rejected text, its
fingerprints, raw OCR output and traces. If you need to diagnose a source read,
review the same range again with Analysis disabled, choose fresh output paths,
and inspect the new stderr file.

## Offline DLP audits

For local DLP diagnosis, use [the `ocr-ci dlp-audit` commands](dlp-audit.md).
They scan selected files or immutable Git blobs, produce private reports and
compare exact runs. They require only the toolkit, without OCR or an LLM, and
operate independently of the local review/provider configuration.

If publication reports a secret in a sentence about test results, use the
private DLP audit or the [debug journal](#read-capture-and-dlp-metadata) to
check the detector. A credential name in a code span followed by a colon and
a count can be interpreted as a credential assignment after Markdown is
rendered. For a test summary, write the count as a complete sentence. For
example, use "12 tests passed without the `EXAMPLE_TOKEN` variable." Keep DLP
enabled. If the text contains credential material, remove that material before
sharing the finding.

<!-- ew:invariant id="local-review.preparation" -->
## Review preparation

Choose the authentication mode before preflight. API mode requires an exact
`OCR_LLM_MODEL` and its endpoint/token configuration; native ChatGPT mode uses
the [setup below](#native-chatgpt-setup) and `OCR_LLM_AUTH_MODE=chatgpt` without
API-only variables. Check that `ocr` on the review command's `PATH` is the
checksum-verified version in the [compatibility manifest](../compatibility/ocr-support.json).
For native ChatGPT mode, run `ocr llm models` with that same executable before a
long review: toolkit preflight checks local store metadata but does not test
model reachability, account eligibility, or a host firewall rule.

Use only arguments accepted by the standalone local path after `--`. In
particular, `--background` and `--background-file` are unsupported for local
review and are rejected before OCR runs. Check `ocr-ci review --help`, the
[local input contract](#inputs-and-isolation), and the exact invocation before
starting the model.

`ocr-ci local` and `ocr-ci review --local` read the same
[Review limits](configuration.md#token-controls) as GitLab. Check inherited
`OCR_MAX_TOKENS_BUDGET` and `OCR_MAX_TOOLS` with `--preview` before running.
Explicit `--max-tokens-budget` and `--max-tools` after `--` take precedence.
Switching between a variable and the same explicit value preserves the
limit inputs to `--reuse`. Changing a requested limit can require fresh work.

For example, `ocr-ci local commit HEAD -- --max-tokens-budget 0` runs the
primary review without a token cap. For scripts that choose all three
output paths explicitly, the existing invocation remains supported.

```console
ocr-ci preflight --local
review_dir=$(mktemp -d)
review_dir=$(cd "$review_dir" && pwd -P)
ocr-ci review --local --result "$review_dir/review.json" --stderr "$review_dir/review.stderr" --report "$review_dir/review.md" -- --commit HEAD --max-tokens-budget 0
```

Keep all three output paths in that new private directory. Resolve its physical
path before launch. `/tmp` can be a symlink on macOS or Linux, while a mounted
directory can have no symlink at all. The runner checks the actual path
components and rejects symlinks and parent-opening errors before OCR starts.
It reopens the destination directory when publishing the report. Check the
report path is fresh and wait for the `ocr-ci` exit status;
an OCR JSON file alone does not establish successful local delivery. After a
zero exit, read the complete private Markdown and JSON: require `status=complete`,
compare selected/completed/reused/failed/waived coverage, inspect DLP admission and
every admitted finding, and inspect stderr for failed auxiliary tool reads that
could limit the conclusion. For each failed `file_read`, compare its path and
range with the reviewed tree and decide whether the missed context bears on
the changed code or a finding. Review and Analysis accept one exact
repository-relative path per `file_read` call. If the model supplied several
paths in one string, retry them one at a time. A comma can be part of a valid
filename, so treat the original argument as a literal path when checking it.
A native complete manifest proves selected-file
completion, not that every auxiliary read succeeded; resolve a material gap
before accepting the local review. Native tools can also return an error as
ordinary text without incrementing the failed-call counter, so inspect the
actual response when a required source read is uncertain. Preserve these
artifacts until findings are fixed and the corrected head has been reviewed.

For engineering or release acceptance, use `--max-tokens-budget 0` to avoid an
operator-imposed aggregate ceiling. A budget-exhaustion warning makes that
acceptance check unsuccessful even if OCR's grace round leaves a native
`complete` manifest. A deliberately capped exploratory run may retain useful
findings; its zero-finding result is not a substitute for accepted qualification.
This is an engineering acceptance rule, not a change to the CLI's native status
or the product's partial-result handling.

When a task requires positive diagram qualification, inspect an actual
model-generated, admitted Mermaid diagram and its source context.
`not-generated`, `not-applicable` and synthetic model responses do not prove
that positive capability. Ordinary user reviews still continue without a
diagram. The [development acceptance procedure](development.md#local-validation)
owns the required distinction between those claims.

For scripts using `ocr-ci review --local`, replace `--commit HEAD` with
`--from BASE --to HEAD` for a range. Both ends are resolved to immutable
commits before execution. To compare a plan, insert `--analysis --plan PLANS.md`
before the `--` separator. Keep the primary budget after it. Use
`ocr-ci local workspace` for uncommitted edits.
Repository scans, native `--resume` and competing repository/background inputs are unsupported.
The toolkit owns JSON output and agent audience; contradictory `--format` or
`--audience` options fail before execution.

Native options follow `--`. For example, `--concurrency 2` limits concurrent
review groups; OCR defaults to eight. This bounds parallel groups and does not
shorten a serial chain within one group. Inline group hunks already reach OCR;
the model can read missing full-source, dependency and cross-group context.

Run the review from the worktree root. The toolkit holds a private nonblocking
lock for the entire review. Each linked worktree has its own lock and can run
independently.
The second run exits with code `75` and does not claim the first run's report path.

## Inputs and isolation

Local mode is explicit. It may run in a CI test job, but inherited CI identity does
not select a forge provider, acquire change-request data or authorize publication.
`preflight --local` checks the OCR binary and configured LLM, not forge access.
Set `OCR_REVIEW_CONTEXT_MODE` to `off` or leave it unset; other context modes and
legacy adapter configuration are rejected before input acquisition.
Local mode has no discussion, command, suppression or approval channel.

## Review a fix after an earlier review

See the [local reuse table](reuse.md#local-review),
[large files and links outside the diff](reuse.md#large-files-and-links-outside-the-diff) and
[first and final Analysis example](reuse.md#run-analysis-on-the-first-and-final-revisions).

Use `ocr-ci local range BASE HEAD --reuse` from the same physical worktree across
fix rounds. The first run reviews the full selection. Saving file history
requires a verified OCR executable. Look for
`Private local file history` after delivery. On macOS, every invocation
with `--reuse` requires a launch-recognized Apple Silicon executable, macOS 14.4+
and the launch-verification dependencies. Failed or inconclusive enforcement
stops before OCR receives the review. Only native session continuation needs
the separate recovery handoff.

After the command exits, check **Local reuse history** at the end of the
private Markdown report or `toolkit_incremental.history_save` in JSON.
`file_history.eligible` counts candidates before delivery. A successful
review and a completed Analysis do not confirm a history write. Analysis
text can be withheld independently of the primary review.

| JSON value | What was confirmed |
| --- | --- |
| `saved` | File history and the group baseline. |
| `files_saved`, `baseline_saved` | Only the named record. |
| `files_checkpoint_saved`, `checkpoint_saved` | A group checkpoint with or without file history, respectively. |
| `baseline_failed` | File history was written but additional group state could not be confirmed. |
| `auth_changed`, `registration_changed`, `auth_unverified` | No new history. Registration metadata changed, the active registration changed, or the account binding could not be verified. A metadata change alone cannot distinguish refresh from an account switch. |
| `not_saved`, `write_failed` | Nothing was staged for persistence or the write could not be confirmed. |
| `awaiting_delivery_confirmation` or missing | This artifact cannot confirm persistence. Check the other report and stderr. Older or size-limited results can lack the field. |

Both records belong to `--reuse`. The JSON key `toolkit_incremental` keeps
its historical name for report readers. The state directory and schema
identifiers also retain their original names. Leave existing files in
place. The usual checks on settings, runtime identity and review inputs
still apply. Native
continuation checkpoints have their own diagnostics. Even a confirmed
write does not guarantee a skip on the next revision.

Check the [preview and refusal guide](review-limits.md#before-the-first-model-request).
The limit is **512 rows including excluded files**. If history cannot be
prepared, the command exits 2 before model requests. An external `--rule`
copy triggers this stop even if its contents match repository Rules.
Use an equivalent file already in BASE or deliberately choose a full
review with the original copy and no `--reuse`. Avoid automatic retries.
A run without the flag reviews the full selection without saving reuse state.

```sh
base=$(git merge-base origin/main HEAD)
ocr-ci local range "$base" HEAD --reuse
# Commit a fix in the same worktree, then repeat the command.
ocr-ci local range "$base" HEAD --reuse
```

Read the terminal or Markdown for coverage. When space and review qualification permit, private JSON also includes `toolkit_incremental`. If it contains `details_in_report`, use the private
Markdown for the complete admitted findings and file origins. **Reviewed now** counts completed fresh tasks.
**Carried with proof** means the whole group passed input and dependency
checks, and the toolkit revalidated its findings against current source and
disclosure rules. **Not reviewed again** identifies unchanged files with their
last head and OCR run recorded by an eligible reuse review. A
file with a reported finding cannot enter this category. If the finding
cannot be carried with proof or restored by exact native continuation,
OCR reviews the file again. **Unfinished** identifies outstanding native work. A cross-file edit
can introduce a defect in a skipped file; opt for a full review to inspect it.

For example, suppose OCR flags a defect in `a.py` and you edit only `b.py`.
If group proof is unavailable, the next review sends both files to OCR.
An unchanged `c.py` with a clean completion can still be skipped. A reviewer
can miss a defect on a second pass. Keep the previous report and check the
original finding against the code before treating it as resolved.

With eligible `--reuse`, the terminal and Markdown explain which fresh
completions qualify for file history. The same decision appears in
`toolkit_incremental.file_history` when the result fits. A hidden finding,
other publication loss or changed inputs can prevent new entries. Filtering
only private fields or the separate Analysis report does not by itself
invalidate primary findings. The eligibility count precedes delivery. Check
the final Markdown outcome, `toolkit_incremental.history_save` or stderr
for confirmation of the subsequent write. Before saving, the toolkit
rechecks the native account binding. If it changed during review or cannot
be verified, stderr explains why new results and checkpoints were not saved.
When Toolkit relies on registration metadata, even an identical replacement of the
registration file changes its metadata.
An automatic credential refresh and an account switch can both replace the
file. Toolkit checks metadata only and cannot tell which occurred. The
warning concerns saving history. It does not invalidate a completed review.
The baseline group counts separately describe whether dependencies were
verified for carrying findings. A group can have multiple rejection reasons.
A replacement after saving can invalidate reuse on the next run.
A write failure leaves the delivered report available. Keep that report.
Before paying for another review, preview the intended range with the same
settings and `--reuse --preview`. Check the fresh file count.
Previously retained entries and an interruption checkpoint have separate
checks. If no compatible history remains, expect a full review.

**Upgrading file history.** The old `ocr.local-reuse/v1` file history
does not say whether each file had findings. Toolkit requires
`ocr.local-reuse/v2` for file skips. An authenticated v1 record can
therefore produce `reuse_no_prior` even when its file still exists. Keep
the previous report. Run `ocr-ci local range BASE HEAD --reuse --preview`
and check the fresh count before deciding whether to pay for a new baseline.
Use the same command without `--preview` to establish eligible history.
Changing the schema label cannot recover the missing finding information.

For v2 records, `reuse_settings` means the combined fingerprint changed.
Preview and review cannot identify which input changed from that value
alone. Compare rules, flags, model and provider settings, Toolkit version,
checkout and registration. An OCR upgrade alone preserves eligibility
for completed work. An interrupted native session still requires the
original OCR version.

A rebuilt isolated wheel environment (for example with `uvx`)
can reuse local file history and checkpoints at a different path. Keep the
same base Python installation and the same Toolkit and dependency contents.
Changing the Toolkit version, even for a patch release, requires a fresh
baseline. A preview preserves the previous history. A new review can replace
it, so check the fresh count before running. For a series of edits, use a
fixed, trusted reviewer installation separate from the checkout being edited.
Editable installs,
extra startup hooks and environments that cannot be compared keep their
original path requirement. Try the original trusted installation with
`--reuse --preview` before starting another paid run. Never edit a stored
fingerprint to force a match. See the [runtime checks](security.md#local-python-environments).

A warning **during**
review concerns a separate binding check before saving. Zero qualified
groups rules out carrying their findings but can still leave clean files
eligible for skipping.

For binaries separately qualified for ChatGPT registration binding, Toolkit
asks OCR for a private registration ID during local history preparation,
including preview. A refresh or sign-in under the same registration can
preserve history. OCR checks the requested registration during review.
Toolkit verifies the run-specific proof and keeps the original proof with
an interrupted review. A different registration starts fresh. If the ID
cannot be verified before dispatch, restore access or run without reuse.
No currently recommended binary has this capability.

For a long ChatGPT review that already needs fresh work, the optional
`ocr llm models` check in [review preparation](#review-preparation) can
let OCR refresh credentials before Toolkit binds the run. It contacts
the provider and may invalidate earlier history, so repeat the preview
afterwards. OCR refreshes credentials only when due. This cannot force a refresh
or prevent one later in the review. Matching `ocr auth status` output
before and after does not establish which registration handled the run.

When [adding files](reuse.md#adding-files), run `ocr-ci local range BASE HEAD --reuse --preview`
to check how many files still need review. The dependency estimate can miss
a runtime link. Omit `--reuse` to reassess every selected file.

The line-count explanation requires matching completed files and the same
prior preview used for finding carry. The private file history now records
one boolean per completion alongside its origin. Records from before this
change lack that evidence and require a fresh review after upgrade.

When publication hides a finding, the toolkit can retain the history of
independently verified files. It checks the original completed items and
group membership against Git and the native trace. The affected group and
groups that depend on it must run again. A global omission or uncertain
attribution prevents selective saving. The next review shows which earlier
files it skipped. This file history cannot restore findings, create a
continuation checkpoint or establish full coverage.

For example, consider 17 files in independent groups. One finding is
withheld and you edit one other file in the next commit. If all checks
pass, the next `ocr-ci local range "$base" HEAD --reuse` sends those two
files to OCR and skips 15. Check the skipped file count in the report.
The number of model requests and the token cost can still vary.

The file identity includes both paths, modes and blobs at the base and head.
A narrower range can retain completions for files outside its
diff. Returning to a wider range can skip those files with their original
run IDs if they have no recorded findings. Current selections take
priority within the 512-file limit. Reassigned files, excluded paths and
rename sources lose their previous entries before review. Without a path
index, the current format supports direct matches only.

After a partial review, signed file history can be newer than the group
baseline. For [added files](reuse.md#adding-files), a completed local review
can record its head, input digest and eligible file identities. A repeat
with no work preserves that evidence. Interrupted assignments lose their
matches before OCR starts. Older records and records without enough space
for this optional evidence still support ordinary file matches.

With matching settings, changed or unfinished files go to OCR. Only an exact
second native preview authorizes exclusions. A comma in a path to skip,
a case collision involving that path, an oversized argument or an unexpected
glob match can require full review. OCR separates group members with commas.
A selected filename containing a comma therefore prevents group proof, even
when the file stays fresh. A path already excluded by Rules is outside the group.
When the selected paths match the group baseline, references through
unchanged repository files can bring consumers back into review even
if their own file identities match. This check can miss runtime links.
A different effective model, Rules or runtime settings selects a full run. Explicit Analysis also selects the full range.
After a generated diagram, verified independent groups outside
the cited groups can carry over, including the previous owner. If OCR moves a finding between files
during a narrowed review, Toolkit stops with `comment_refiled`. Run
without `--reuse` to restore all selected targets. For changed gitlinks,
request an ordinary review by leaving out `--reuse`.

With governed external MCP, keep the same `--reuse` command. The gateway
starts on every run. Only independent, fully verified groups
with no findings or external requests can be
carried. Built-in reads and searches must still verify. A documentation reader goes back to OCR even when its file is
unchanged. Check `carried_with_proof` in the local result. This mode does
not use bare file matches or resume a previous gateway. If all groups qualify and no
diagram is requested, OCR can confirm the exclusions with zero model calls.
The assignment reads `no_fresh_work`. The report shows the original runs
and `history_save: not_saved` because no new results were added. Existing
history remains available for the next edit.

The registry, tool definitions and credential values must still match.
The history comparison uses keyed digests and keeps external replies out
of history. A changed head also requires a bounded scan for file references
through unchanged repository files. A non-text input, oversized file or
incomplete scan can require full work. A gateway timeout, denied call or
incomplete response cannot seed fresh history. Offline `--preview` cannot
verify an external MCP session.

The local result records the last dispatch under
`toolkit_incremental.assignment`. Compare its original selection with
`reviewed_now` (new completions), `unfinished` (failed or waived),
`native_resumed`, `carried_with_proof`, `unconfirmed` and
`not_reviewed_again`. Compact results give `unconfirmed_file_count` when
any carried files lack confirmation. For example, a continuation of 17 files may finish
14 new files and restore three. A file belongs to only one group. The
native manifest covers the OCR batch after exclusions.

`reconciled` indicates whether those groups account for the original
assignment. It can be true even with unfinished files or withheld findings.
Missing proof leaves the comparison unavailable. Check the execution status,
publication omissions and final history write separately. A compact result
keeps the assignment whenever the local metadata fits. If it does not fit,
consult the Markdown report. Token usage describes the observed run only.

Strict finding carry additionally depends on the base, selected paths, shared
evidence and complete native comparison inventory. Line counts can change
on freshly assigned files when the signed preview confirms the same ordered
selection and exclusions. Changes on matching files invalidate group carry.
The toolkit checks edits on both revisions and replays
observed dependencies; groups first reviewed with exclusions received a
narrower comparison inventory. An unchanged file from such a run can still
be skipped with its run ID only if it had no findings.

With diagrams or governed MCP, a narrowed review can renew a file that
ran again. Both completions must be clean single-file groups without extra
reads or searches. Unchanged content must match the signed origin. If the
content changed, OCR must complete the new file version and its identity
must match the immutable Git input. A fresh finding, tool dependency or
missing trace prevents renewal. The report links a renewed file to its
latest successful run. If the signed preview previously recorded
`unchanged`, the first verified clean singleton after the file gains code
can establish an origin without an earlier completion.

Dependency observation accepts the private native session within 128,000,000
source bytes, 10,000 records and 4,000,000 bytes per record. The report can
show `native_trace_truncated` for exceeded limits, `native_trace_unavailable`
when a stable source could not be read, or `native_trace_corrupt` for a
malformed or mismatched session. The [debug bundle](#private-debug-bundle)
has separate capture limits. Direct reads are checked against immutable
blobs. Bounded searches are replayed with their original arguments and
compared in order, including native result limits. See the [earlier measured
request series](https://github.com/xeonvs/open-code-review-toolkit/issues/375#issuecomment-7408235034)
for an example of comparing model requests with a cold run.

### Continue an interrupted review on the same commit

Repeat the command with fresh output paths. An admitted partial run retains
confirmed completed files. Failed or unconfirmed files need fresh review on
the same or a later head. If an assigned review is interrupted before delivery,
those files stay unfinished. The command exits zero when all assigned work
succeeded, including a repeat with nothing to review. Inspect coverage even
after a zero exit. A token-budget stop can exit zero with unfinished work.
An operational failure or an unconfirmed carried finding
retains a nonzero outcome. Token and tool counts describe actual work in this
run; avoided model calls require a comparable cold run to measure.

The private slot is under `~/.ocr-toolkit-state/incremental/`. Run from a
local branch or detached worktree whose HEAD equals `--to`; for another
commit use `git worktree add --detach <new-directory> <reviewed-commit>`.
A different checkout, incompatible old state or an unverified state record
requires a full run. Each worktree has one slot bound to its branch ref or detached state. Saving on another branch replaces the prior history. Use separate worktrees to retain both. Removing generated
report files leaves the saved file identities intact. Wait for the process
to finish before removing its printed state files.

An eligible same-input retry can use OCR's native continuation checkpoint in
`~/.ocr-toolkit-state/continuation/`. Native coverage identifies the resumed
items. See the [qualified platforms and executables](compatibility.md). Each worktree
has its own checkpoint directory, printed after a successful save.

### Merging the target between local reviews

| Comparison choice | Effect on the next review |
| --- | --- |
| Keep the saved base | Target changes since that base enter the local range. New or modified file keys require review. New selection, shared evidence or count changes can invalidate strict carry, including changes to excluded preview rows. |
| Recompute the merge-base | Target-only files leave the range. A changed base blob in a branch file or a conflict resolution that changes its head requires review. Unchanged keys can still be skipped; strict carry requires the original base. |
| Review only the latest commits | Without reuse, pass `--from <previous-reviewed-head> --to HEAD`. Earlier findings are neither carried nor rechecked. A merge inside that range brings target changes into it. Starting at the merge commit excludes its conflict resolutions. |

For a fresh review matching the MR range, finish the current fix rounds,
merge the target, recompute the merge-base and omit `--reuse` to review the full selection.
A merge commit by itself does not change a file key.

For toolkit pre-push acceptance, run a full local review with the diagram
requested for that invocation. Enable Analysis when you need an impact
assessment. Local artifacts do not authorize GitLab posting or approval.

## LLM authentication

Local review uses the configured API provider by default, including custom
OpenAI-compatible or Anthropic endpoints. `OCR_LLM_AUTH_MODE=api-key` is the
default for both local and GitLab execution; the existing endpoint, token,
protocol and model configuration continues to apply.

### Native ChatGPT setup

With the native-auth version listed in the [compatibility policy](compatibility.md),
local review can instead use OCR's optional native ChatGPT-plan authentication.
This option requires POSIX ownership and permission checks (Linux or macOS).
Use it on a trusted personal host; do not mount personal ChatGPT credentials in
shared CI. GitLab and shared automation should use API authentication.
Install the toolkit and checksum-verified OCR as described in the
[installation guide](../README.md#install). OCR remains a separate executable.
Authorize OCR from your normal user session:

```console
ocr auth login --provider chatgpt
ocr llm models
```

Complete OCR's browser authorization, including any requested plan consent.
Available models and account eligibility are determined by OCR and OpenAI.
If OCR retains the account but reports that plan usage is disabled, request
consent for that same registration with
`ocr auth login --provider chatgpt --enable-plan`; this does not require a new
account or host registration.
Then select the mode in an environment without API-only configuration:

```console
unset OCR_LLM_URL OCR_LLM_TOKEN OCR_LLM_PROTOCOL OCR_LLM_AUTH_HEADER \
  OCR_LLM_EXTRA_HEADERS OCR_LLM_EXTRA_BODY OCR_LLM_MODELS_URL \
  OCR_LLM_ALLOWED_MODELS OCR_LLM_VALIDATE_MODEL OCR_LLM_MAX_COMPLETION_TOKENS \
  OCR_ANTHROPIC_DISABLE_THINKING OCR_USE_ANTHROPIC OCR_LLM_MODEL OCR_LLM_REASONING_EFFORT
export OCR_LLM_AUTH_MODE=chatgpt
# Optional: set OCR_LLM_MODEL to an exact model available to this account.
ocr-ci preflight --local
ocr-ci local commit HEAD
```

The existing local preflight checks the qualified binary and the native store's
filesystem safety. It does not make a model request or prove consent, token
freshness, account eligibility or quota; OCR checks these on actual use. API URL,
token, protocol, header, model-validation and completion-cap settings cannot be
combined with ChatGPT mode. Optional reasoning configuration uses the native
Responses shape; only `reasoning`, `text` and `prompt_cache_key` body overlays
are accepted. Provider selection cannot be overridden through review arguments.

`OCR_LLM_MODEL` is optional in this mode: unset uses OCR's native default.
Use `ocr llm models` to discover account-specific choices before selecting a
model. `OCR_LLM_REASONING_EFFORT` is also optional and uses the same explicit
values described in [configuration](configuration.md#provider-endpoint-and-completion-cap-contract);
the selected model must support the requested effort. The toolkit does not
silently substitute another model or effort after a provider rejection.

### What connects and what persists

Ordinary preflight and review never start login. OCR reuses its persistent
`~/.opencodereview/auth/chatgpt` account/host store (or `$OCR_HOME/auth/chatgpt` when configured) and owns refresh and locking.
The active native OCR registration selects the account; manage account switching
and sign-out through OCR, rather than editing or copying its authentication files.
The toolkit links only that validated private directory into its temporary
runtime HOME; it does not copy credentials or inherit the operator's OCR config.
Session cleanup removes the private link and runtime config, preserving native
registration and refresh state for the next run. Do not use OCR's
`--new-account` option for routine repeated reviews.

ChatGPT mode requires `ocr-ci local` or explicit `review --local`. GitLab execution rejects it before
opening the auth store and continues to use API providers. Failed ChatGPT auth
does not switch providers or fall back to API billing. To return to an API
provider locally, unset `OCR_LLM_AUTH_MODE` or set it to `api-key`, then supply
the usual API configuration.

OCR sends the admitted review inputs to OpenAI through its native ChatGPT
provider and the public Responses API, using the operator-authorized account.
Local execution describes Git input and report delivery; it does not mean
offline inference. OpenAI determines subscription eligibility, available models
and usage limits. The toolkit does not import ChatGPT conversations or use a
Codex credential cache. It keeps the same mandatory evidence, validation and
DLP pipeline; a subscription does not bypass repository/service egress rules.
See the [OCR native-provider guide](https://github.com/alibaba/open-code-review/blob/main/pages/src/content/docs/en/chatgpt-preview.md)
and [OpenAI's token-sharing overview](https://developers.openai.com/siwc/token-sharing-open-source).

```mermaid
sequenceDiagram
    participant User as Operator
    participant CLI as ocr-ci
    participant Native as OCR
    participant API as OpenAI
    User->>Native: Complete browser login once
    User->>CLI: Start local review
    CLI->>Native: Launch with private auth store linked
    Native->>API: Send review request
    API-->>Native: Return model response
    Native-->>CLI: Return review result
    CLI-->>User: Deliver validated private report
```

### Authentication troubleshooting

| Observation | Operator action |
| --- | --- |
| Explicit local mode required | Use `ocr-ci preflight --local` and `ocr-ci local commit HEAD`, or configure an API provider for GitLab. |
| API settings conflict | Clear the API-only settings shown above; do not combine a custom endpoint or token with ChatGPT mode. |
| Native registration missing or unsafe | Run native login in the normal user session and keep its store operator-owned and private. Do not copy token files into the repository or weaken checks. |
| Account retained but plan usage disabled | Run `ocr auth login --provider chatgpt --enable-plan` for the retained registration and complete consent. |
| Model, grant, expiry or quota rejected | Follow OCR's native diagnostic; use the account's model catalog or restore account access/limits. There is no automatic API fallback. |
| A newly installed OCR binary times out at `/v1/models` | Check the local firewall rule for that exact executable and run `ocr llm models` before a long review. A successful toolkit preflight checks store metadata but does not test network access. |
| Preflight passes but review fails | Start with the failure stage in the private report. For a run with Analysis, use the [failure guidance](#output-and-failures) below. For ordinary review, also inspect private stderr. |

### Provider spending limits and throttling

For a failed local review, `detail=spending-exhausted` means the private OCR
session recorded a spending or quota error for a request whose final HTTP
status was `429`. If the provider supplied a valid reset time, the diagnostic
includes `reset_at` in UTC for the requests with a known reset. Check the
account balance or limit for spending failures without a reported reset. A
`429` with unknown cause keeps `detail=http-rate-limited`
and includes a bounded `retry_after_seconds` when the response supplied one.
The provider SDK owns retries during execution. Some SDKs omit details from
flat error bodies, which leaves only the HTTP status available for diagnosis.
A gateway that confirms an exhausted spending limit can send
`x-should-retry: false`. SDKs that honor the directive suppress retries for
that request.

### Evidence and external tools

Set `OCR_REVIEW_DIAGRAM_MODE=local` to request one optional flowchart or sequence
summary in the private report. Unset/`on`, `spoiler` and `off` do not request a
standalone diagram. [Diagram modes, bounds and failure behavior](diagrams.md)
also describe Mermaid output and retained private candidate data. Diagram errors
leave the review and findings usable.

Keep the same base and pass `--reuse` from the first review. With
`OCR_REVIEW_DIAGRAM_MODE=local`, an [exact repeat](diagrams.md#exact-local-repeats)
can restore the diagram and findings without model requests. The JSON
keeps carried findings under `toolkit_incremental.reused[].findings`
with their original positions. Look for `reused` in the
Markdown diagram status and zero fresh files in the assignment.
When regenerating, the first fresh group sees omitted files in the background. Only clean
groups with verified independent inputs can carry over.
A diagram that cites an omitted file stops delivery. Repeat without
`--reuse` to include all selected files. See the [scenario table](reuse.md).

The mandatory repository-evidence MCP remains enabled. Registry validation and
the toolkit's self-query do not substitute for the review's completed evidence
summary call: the result's claimed usage must reconcile with the real action
record. Operator-configured registered upstreams remain optional and cannot
replace mandatory evidence. Commit and range reviews permit reviewed HTTPS
and explicit stdio transports. Workspace review disables both external
transports. See the trust boundaries in
[governed MCP federation](configuration.md#governed-mcp-federation-and-trust-boundary).

## Output and failures

### Which files can I delete after a review?

After the command exits you can delete the Markdown report, result JSON,
stderr file and any requested debug bundle without affecting reuse or a
retry. By default, `ocr-ci local` keeps those three files together in the
printed report directory under `~/.ocr-toolkit/reports/`. The script example
uses `$review_dir`. Check the contents before removing a directory.

The toolkit cleans up its temporary OCR session when the command exits normally. A full review without recovery options creates no recovery checkpoint. A review started with `--reuse` can retain state for the next run. Leave an active review's files in place until it exits.

The toolkit keeps working artifacts in `ocr-toolkit/` under the worktree's Git
administrative directory. Use `git rev-parse --absolute-git-dir` to see that
directory. Ordinary `git add -A` leaves those artifacts outside the index.
Choose result, stderr, report and debug paths outside `ocr-toolkit/`.
For older checkouts, use `git ls-files -- .review-context/` to check whether
any files from the older location are tracked.

Before retiring a worktree, remove its saved reuse baseline, checkpoint or abandoned continuation directory if you no longer need them. Use the exact paths printed when the toolkit saved them. These paths live outside the checkout, so `git worktree remove` leaves them in place. If you already removed the worktree, the same printed paths still identify its saved state.

### Where do the results appear?

Standard output contains shared review health, coverage, warnings, tool/token and
verified MCP facts, DLP admission status, and every admitted finding. It has no
posting caps, remote badges, HTML disclosures or platform publication claims.
Admitted finding prose uses the shared safe Markdown presentation; source code
stays in literal fences. This presentation also applies with semantic DLP disabled. Unprepared finding text uses a literal fence.
Diagnostics use standard error; JSON stays in the private `--result` artifact.

The same complete Markdown is published to `--report PATH`. The short commands
default to the private run folder. Existing `review --local` scripts default to
the `--result` path plus `.md`. The report target must be fresh and distinct from
JSON/stderr; existing files and symlinks are never overwritten. Publication is
atomic with owner-only (`0600`) permissions. This is the same OCR/LLM/tool-use,
validation and DLP pipeline as CI, with local filesystem delivery instead of
forge API publication. It does not replace OCR with another local review engine.
The private report parent is opened descriptor-relative without following any
pathname symlink, then the temporary and final entries are created through that
pinned directory. A same-user replacement of a parent path cannot redirect
report delivery.

Successful execution still requires result validation and cleanup. DLP is enabled
by default. The
admitted JSON has no fabricated forge receipt. Filtered findings stay absent from
the console and safe JSON; omissions and original coverage remain explicit.
When native analysis is complete but admission or publication omits output, the
heading says `Analysis complete; output incomplete`, even if every finding
survives and only an optional code field is removed. Native partial, failed or
budget-limited analysis retains its own status. Diagram-only omission remains
optional and does not make finding publication incomplete.
Legacy results without coverage counts remain unknown, not a fabricated complete
coverage manifest. A blocked run returns nonzero and prints a closed failure
summary naming its stage without presenting untrusted findings. An unavailable
output stream cannot guarantee delivery of that summary. Failures after the
report destination has been accepted also publish the closed failure report;
configuration or unsafe-destination failures print only to the console. A failed
artifact or console delivery returns nonzero; a completed artifact remains
available if the console fails afterward.

If OCR exits unsuccessfully with Analysis enabled, check the exit code and
diagnostic in the console or `review.md`. When OCR skips a review group
before dispatch, the report can show the estimated group cost, the primary
tokens used at that point and the requested limit. The estimate does not
measure spend. An unavailable estimate leaves only the failure category.
Try a smaller range first. To change the primary limit, pass
`--max-tokens-budget` after `--`. Increasing `--analysis-max-tokens-budget`
only affects the separate investigation. A new run can spend tokens again.

The report uses validated failure categories only. A missing or contradictory
result can leave the reason unknown. Neither a token limit nor an exit code
establishes actual usage. A failed review cannot release unverified Analysis
text, even if the investigation finished before the failure.

With capability-qualified OCR, a changed Git submodule pointer can be excluded
automatically while selected ordinary files are reviewed. Local Markdown
states the effective repository coverage separately from the native OCR
manifest; the changed pointer and submodule contents remain unreviewed. A
gitlink-only or fully excluded ordinary diff stops before the model with exit
2 and a closed no-model coverage statement. An unsafe or unqualified pointer
shape stops without a coverage claim. The toolkit never initializes or fetches
submodules, and MCP context cannot turn a skipped pointer into a reviewed file.

Before disabling DLP to diagnose a suspected false positive, add
`--debug-dir PATH` to the local command, before any native options.
The bounded bundle preserves available inputs and actual DLP decisions.
With Analysis enabled, raw JSON, stderr and the native trace stay out of the
bundle. The private stderr file can be empty. The normal successful result and local
report still contain admitted findings. Inspect the bundle only on the trusted
host, keep it out of commits and shared artifacts, and remove it after diagnosis.

`OCR_DLP_ENABLED=false` is a strict per-run escape hatch. It disables
context/federation and publication DLP, emits a prominent Markdown and console
warning, and makes the result approval-ineligible. Bounded inert-Markdown
projection, destination validation, and unsafe-presentation rejection remain
mandatory. Local Markdown may then
contain sensitive repository, service, model, or credential-adjacent data. The
same setting in GitLab can publish such data, and re-enabling DLP cannot retract
anything already sent or written. Invalid non-boolean values fail before OCR;
schema, size, origin, cross-server result provenance, evidence, cleanup and output-safety gates remain active.

Local `--reuse` uses one history with either DLP setting. Disabling DLP
for the current report leaves history checks active. Findings and diagrams
must still pass those checks before storage and on replay. A rejected
finding stays out of history and its file needs fresh review. Independent
files can still carry over. Native session continuation requires DLP.

## Private debug bundle

Add `--debug-dir PATH` to retain diagnostics from the same review execution.
The directory must be fresh, must not traverse symlinks, and must not contain
the normal result, stderr or report destinations. It is created with mode `0700`;
its files use `0600`. This option requires local review. It does not bypass
validation, DLP or ordinary session cleanup. Native HOME and authentication/config
stores are not retained; diagnostics use this one bounded interface.
Its parent directory is pinned before the bundle is created, and every later
write is descriptor-relative; replacing a visible ancestor path cannot redirect
diagnostics to a different directory.

| Artifact | Contents | Maximum retained bytes |
| --- | --- | --- |
| `raw-result.json` | Original OCR output before finalization, when execution reached OCR | 20,000,000 |
| `raw-stderr.log` | Original OCR diagnostic stream | 2,000,000 |
| `safe-result.json` | Successfully finalized JSON, if available | 20,000,000 |
| `summary.md` | Admitted report or closed failure summary | 20,000,000 |
| `bootstrap.md` | Exact toolkit background supplied to OCR | 65,536 |
| `evidence.json` | Immutable repository evidence store before cleanup | 20,000,000 |
| `context.json` | Context store, when acquired for this run | 4,000,000 |
| `policy-rules.json` | Generated Rules supplied to native review, when present | 2,000,000 |
| `evidence-actions.json` | Actual evidence action receipt, when created | 1,000,000 |
| `diagram.json` | Run collector state and private submitted candidate before cleanup | 20,000 |
| `mcp-tools.json` | Toolkit diagram tool definition and schema hash; not provider wire capture | 16,384 |
| `native-trace.jsonl` | Projected native task messages, model text/tool calls, tool responses and completion checkpoints | 20,000,000 |
| `journal.json` | Stage checkpoints, separate Review and Analysis outcomes, plan transport observations and value-free DLP decisions | 1,000,000 |

An early evidence-budget refusal records its closed reason, unit and actual/limit
in the evidence phase. Missing, unavailable and truncated captures are explicit;
they do not become successfully acquired inputs. `safe-result.json` is written
only after successful admission and atomic replacement of the normal result.

Raw files, bootstrap, candidates and trace text can contain confidential content
or values rejected by DLP. Do not upload the bundle as a public CI artifact.
The toolkit does not copy the environment, authentication store, runtime
configuration, opaque provider replay or native reasoning fields. This is a
selected diagnostic projection, not a complete OCR session export or a resumable
session. Configuration observations name
the selected protocol, language, review effort and logging flags; the model
selection is represented by a SHA-256 fingerprint, not provider acceptance.

Journal schema `ocr.toolkit-debug/v3` records these artifacts. The schema snapshot
has origin `toolkit-mcp-definition` and `provider_wire_observed: false`: it records
the definition used by the MCP factory, not a gateway's accepted request.
The trace uses `ocr.native-trace/v2` and reads only this run's isolated session HOME. Before
retaining records it checks the private file, session identity, immutable range,
repository and record chain. It accepts one unambiguous native session, reads at
most 32,000,000 source bytes, 10,000 records and 4,000,000 bytes per record, and
retains only whole JSONL records within its output limit. Unsupported or malformed
records, interrupted sessions, limits and changing sources produce explicit
degraded/unavailable capture metadata. Diagnostic failure does not change the
admitted review or stop cleanup.

Use task type and group path to follow grouping, each fresh main-review round,
cross-group reads and optional diagram submission. A native `ok: true` tool
record may contain an error in its text response; inspect both. The trace does
not include request tool schemas or prove that a model used all available context.
Available native response/error/tool durations retain milliseconds; session
duration retains seconds. Known prompt/completion/cache-read/cache-write token
counts are preserved when reported, including zero. Missing fields remain absent.
Invalid numeric metadata degrades capture without affecting review. Native
timestamps have second precision; record-chain order is not request causality,
and group keys are opaque. Do not sum parallel durations into wall time, count
usage twice, or infer billing or cache savings from these reported values.
Ordinary native session files and the isolated authentication link are still
removed after capture. Keep only the requested private bundle until diagnosis
finishes; never use its raw records as posting or approval input.

### Reproduce a failed Analysis

For a planned local run, put `--debug-dir "$debug_dir"` before the native
`--` separator. Use a fresh private destination. Start with the existing
journal before considering another paid run. With `jq` installed, inspect it locally.

```sh
jq '{complete, active_stage, elapsed_ms, checkpoint_failures, case, transitions}' "$debug_dir/journal.json"
```

1. Check the last saved stage. The toolkit replaces the journal at entry to
   evidence collection, native execution, result validation and reporting.
   Times are milliseconds since debug setup. A killed process may leave an older
   checkpoint. Later successful writes count failed checkpoints. `complete`
   means the journal was finalized. A failed operation can have a complete journal.
2. Read `case.review` and `case.analysis` separately. A completed file count
   does not establish that Analysis submitted a report. Look for
   `submission_status`, `native_stop`, `errors`, `report_state` and budget use.
   A missing observation is unknown. A reached budget can coexist with a failed
   final submission. A refusal before dispatch can record `case.reuse_refusal`.
3. With `--plan`, inspect `case.plan_transport.exchanges` after the relay closes.
   A submission with `request_limit` stopped locally. A `provider_error` with
   `upstream_status: 400` reached the upstream HTTP endpoint. A
   `transport_failed` entry alone cannot establish whether the endpoint received
   the request. Mixed or missing evidence can leave the origin unknown.
   `delivered` means at least one qualified Analysis request received a nonempty
   successful response. It says nothing about acceptance of the final report.
   Only the last 32 completed exchanges survive, in completion order.
   Check `omitted` before drawing conclusions about missing requests.

To reproduce the two refusal paths and the successful soft-limit submission
from a [development checkout](development.md#local-validation), use a verified
OCR executable. These tests run native OCR with synthetic Git repositories and
local HTTP peers. They use no real provider credentials or billable requests.

```sh
OCR_GITLINK_QUALIFY_BINARY="$(command -v ocr)" uv run --frozen pytest -q -rs \
  tests/test_analysis_plan_wire.py \
  -k 'direct-no-submission or direct-local-rejection or native_plan_only_reaches_analysis'
```

Expect five passes and no skips. Compare the [expected traffic](engineering/test_evidence_matrix.md)
with the failing run. This checks a mechanism, without replaying private prompts
or proving the cause of an earlier incident. Keep the bundle private.

### Read capture and DLP metadata

The journal records passed, failed, degraded and not-run checks at their execution
owners. Passing a collection phase does not imply complete repository coverage;
coverage remains a separate review fact. DLP entries describe real detection,
omission or redaction branches, with bounded locations, sizes and value digests.
They are not the results of a second DLP scan and do not authorize publication.
At most 1,000 DLP decisions and 128 phase transitions are retained; omitted counts
remain explicit. Unknown field names are fingerprinted rather than copied.

Capture metadata distinguishes missing, unavailable and not-run artifacts.
Truncation and source changes are explicit. `sha256_captured` covers only the
retained bytes, never an implied complete source. A truncated Markdown/JSON copy
may end inside a UTF-8 character or JSON value; use the normal artifact for the
complete admitted output.

Initial snapshots have `complete: false`. An unsafe initial
directory fails before review. Later diagnostic write failures do not replace the
review outcome or suppress cleanup: unavailable captures are marked in the journal,
and a journal write failure emits a bounded stderr warning. An earlier incomplete
snapshot can remain when the final journal cannot be written.

## Configured external qualification

Deterministic installed tests and real-OCR no-LLM probes do not establish model
quality, live GitLab behavior or provider reasoning support. Before promoting a
Draft, the external owner should record the exact Draft head, installed artifact
digest, OCR asset identity and provider/model/protocol for these checks. Do not
install the older stable toolkit pin from the GitLab example for this exercise;
use the wheel built by the exact Draft's Build artifacts workflow in an isolated
environment. Keep the example's stable toolkit pin unchanged until release.

- GitLab: run the configured review and inspect admitted findings, mandatory
  evidence use, receipt identity and the intended discussion/approval behavior
  in an authorized test project. A green advisory job is not proof of model use.
- Local: review the same immutable change with `--local`, confirm no forge
  acquisition/publication, and compare admitted JSON, the complete private
  Markdown artifact and console output. Include a clean case and a finding case.
- Debug: repeat with a fresh `--debug-dir`, compare normalized outcomes with
  ordinary local execution, and inspect actual journal phases, DLP decisions,
  raw/safe separation, truncation and cleanup. Never publish raw private files.
- Compare outcomes and artifacts with progress enabled and disabled.
  Only bounded [progress updates](configuration.md#review-progress) should
  be added to stderr.
- Federation: qualify each registered upstream through the toolkit gateway.
  Local may use explicit HTTPS or stdio; GitLab uses HTTPS only. Verify SDK v1/v2
  peers and negotiated wire revisions independently, bounded cleanup, and
  content-free receipt accounting. The mandatory internal evidence MCP remains
  present and cannot be replaced by the registry.
- Reasoning: test unset, explicit `none` and the intended nonempty effort for
  each selected provider/model/protocol. Record correct wire shape, explicit
  provider acceptance/rejection and documented or server-observable application.
  HTTP 200 and model prose alone do not prove the gateway applied the parameter.
  Mark unprovable application as unverified; do not silently substitute a model,
  effort value or weaker validation. Unset remains the no-overlay option.

Record the outcome or explicit limitation for each scenario in the tracking
issues and Draft. This checklist is a handoff, not a claim that those external
checks have run or authorization to merge, release or close issues.
