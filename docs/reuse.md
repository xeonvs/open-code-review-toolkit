# Reuse across fixes and pushes

Use `--reuse` from the first review. **Saving history and skipping work are
separate decisions.** A full review can save work for a later run. A saved
record alone never authorizes a skip.

[Local review](#local-review) · [GitLab CI](#gitlab-ci) · [Adding files](#adding-files) · [Four pushes](#four-pushes) · [Verify the result](#verify-the-result)

✅ Supported when normal checks pass · ⚠️ Subject to the conditions shown ·
❌ Disabled or blocked · ➖ Not applicable yet or nothing new to save.

Apply all matching rows. On the first pass, ➖ means there is no previous
result to skip. On later passes, ❌ can still require a full review.
“Save” means write history for a later review, not publish a report.

## Updating OCR between reviews

In Toolkit 0.20.1 development, updating OCR alone preserves eligibility
for completed work. Each run verifies its own installation. Keep Toolkit,
rules, provider and other settings stable. History written with the former
executable fingerprint can require one new full baseline. To reassess
everything under the new engine, omit `--reuse`.

### Changes without edited lines

Local ranges and all GitLab context modes follow the installed OCR preview.
Earlier OCR versions can select a pure rename, a permission change or an empty
new file for review. When [OCR 1.15.7](compatibility.md#ocr-1157) reports
`unchanged` for a patch without hunks, the path stays in
the review context. It counts as excluded, never as reviewed or reused.
An exclusion still prevents automatic approval. A range containing only
`unchanged` paths returns `skipped` without model requests or new completions.

If OCR previously selected a path and now reports `unchanged` for the
same Git content and mode, independent groups remain eligible for reuse.
When an empty file gains code and OCR selects it again, Toolkit reviews
that code and affected groups while retaining independent results. A
verified clean single-file review can then supply the result for later
pushes. The earlier `unchanged` entry records only why no review was due.
A file excluded by a new rule does not qualify for this transition.

## Local review

Keep the base commit, physical worktree, provider and review settings
stable. These rows assume a qualified executable and a committed
range with `--reuse`, unless stated otherwise.

| Scenario | Skip now | Save | What to expect |
| --- | :---: | :---: | --- |
| First pass, no history | ➖ | ✅ | Full review of the selected files. |
| Local `OCR_DLP_ENABLED=false` | ✅ | ⚠️ | Same history. [The current report may contain sensitive text](local.md#review-a-fix-after-an-earlier-review). History still checks findings and diagrams. Native continuation is unavailable. |
| [Add a file](#adding-files) | ⚠️ | ✅ | Review the new file and keep eligible independent work. Check the fresh count with `--reuse --preview`. |
| Fix against the same base | ✅ | ✅ | Changed files and affected groups run again. |
| OCR upgrade between commits | ✅ | ✅ | Current OCR must confirm the exclusions. Resuming an interrupted native session still requires the original OCR version. |
| Explicit Analysis | ❌ | ✅ | Full Review and a separate investigation. |
| `--analysis=advice` or `--analysis=auto` with reuse | ✅ | ✅ | Advice adds no model calls. Auto skips the investigation. |
| Edited file checked again in a partial review | ⚠️ | ✅ | A clean independent completion can become the new origin for the next run. [Renewal conditions](local.md#review-a-fix-after-an-earlier-review) apply. |
| Local diagram, exact repeat with a verified diagram snapshot | ✅ | ➖ | Reuse the diagram, admitted findings and all files without model requests. The original signed history stays in place. |
| Local diagram, changed inputs or no verified snapshot | ⚠️ | ⚠️ | The first fresh group regenerates the diagram. Recheck cited groups and diagram reads. Verified clean groups can carry when their recorded inputs still match. |
| Governed external MCP | ⚠️ | ⚠️ | Recheck external callers. Verified built-in reads and replayable searches can carry with a clean group. Zero fresh tasks are possible without a diagram or on an exact diagram replay. The gateway still starts. |
| Unused external MCP, all groups qualify, no diagram | ✅ | ➖ | No fresh tasks. Existing origins remain available. No new completions are saved. |
| Workspace review or no `--reuse` | ❌ | ❌ | Workspace review does not accept the flag. |

### Run Analysis on the first and final revisions

For a series of fixes, keep the same base commit and worktree. Run each
command at the indicated revision. Replace `origin/main` with your target.

```sh
base=$(git merge-base origin/main HEAD)
# First pass. Review the full range and save eligible work.
ocr-ci local range "$base" HEAD --reuse --analysis=on
# After each intermediate fix commit. Check the selection before spending.
ocr-ci local range "$base" HEAD --reuse --analysis=off --preview
ocr-ci local range "$base" HEAD --reuse --analysis=off
# Final revision. Review the entire range again with impact analysis.
ocr-ci local range "$base" HEAD --reuse --analysis=on
```

Check the [history write outcome](local.md#review-a-fix-after-an-earlier-review)
after the first pass. Explicit
`off` overrides a configured `OCR_ANALYSIS=true`. On the first and last
passes the full-review diagnostic is expected even with `--reuse`.
Budget for both reviews and their separate investigations. Intermediate
passes can still require full review. See the [GitLab sequence](#four-pushes)
for the different history rules on disposable runners.

If OCR reports a failed `code_comment` or moves a finding between files
during partial review, Toolkit stops before delivery in both local and
GitLab mode, including when diagrams are off. Run a full review without
`--reuse`. Toolkit does not retry automatically.

## GitLab CI

GitLab reuse is experimental. Start with the [protected job requirements](gitlab.md#experimental-file-reuse)
and the [disposable runner example](../examples/gitlab/README.md#reuse-across-disposable-runners).
These rows assume `review --reuse`, strict posting and a successful same-job
`post`. Only the sole direct parent can supply a signed artifact.
The enriched and Analysis rows below describe Toolkit 0.20.1 development
with a supported OCR installation. Do not expect this behavior from 0.20.0.

GitLab uses signed job artifacts across pushes. OCR previews the full
selection and confirms the reduced selection with `--exclude`. The runner
needs no local session or local recovery capability. Changes to exclusion
rules require full review. See [changes without edited lines](#changes-without-edited-lines)
and [adding files](#adding-files) for supported selection changes.

| Scenario | Skip now | Save | What to expect |
| --- | :---: | :---: | --- |
| First pass, no history | ➖ | ✅ | Review the full selection and establish a baseline after verified posting. |
| GitLab `OCR_DLP_ENABLED=false` | ❌ | ❌ | GitLab history and automatic approval require DLP. The local override for reuse applies only to local ranges. |
| [Exact repeat in a new pipeline](gitlab.md#repeating-a-review-on-the-same-sha), all context modes | ✅ | ✅ | Keep the published diagram and findings without model requests or GitLab writes. Save a signed reference to the original job. |
| Required parent artifact missing or invalid | ❌ | ⚠️ | A full review can establish a new baseline if the current mode permits it. |
| OCR upgrade between pushes | ✅ | ⚠️ | All three context modes can use compatible signed history. A partial job must verify every link back to its full baseline. |
| [Add a file](#adding-files) in any context mode | ⚠️ | ⚠️ | The parent selection may grow. New paths need fresh review. Check the signed history after posting. |
| Context off | ✅ | ✅ | Carry clean independent files reviewed alone. A partial job can retain or renew eligible files after posting. |
| Stable rules exclusions, all contexts | ✅ | ✅ | Keep excluded paths outside the assignments. The exclusion partition must match and changes must stay within the selected files. |
| `enriched` context | ✅ | ✅ | A protected v4 policy and stable inputs allow reuse of verified whole groups across partial jobs. |
| Rejected `code_comment` during narrowed enriched review | ❌ | ❌ | Review stops before posting. Rerun without `--reuse`. No automatic second run. |
| Enriched edit changes line counts | ⚠️ | ✅ | Counts alone no longer reset history. The edited group and affected consumers run again. |
| Enriched edit replaces calls or adds helpers | ⚠️ | ✅ | [Both revisions](gitlab.md#experimental-file-reuse) contribute possible dependencies. Runtime-only links can escape detection. |
| Fresh group from a partial enriched job | ⚠️ | ⚠️ | A verified clean singleton without extra reads or searches can renew an eligible result or record its first completion after `unchanged`. |
| Enriched read outside the diff or literal search | ⚠️ | ⚠️ | A verified full-run singleton may qualify even with a gateway. A possible change in search results requires a fresh check. |
| `metadata` context | ✅ | ✅ | Carry clean independent singletons. The author and complete MR metadata must match across pushes and at posting. |
| Diagram `on` (default) or `spoiler` | ⚠️ | ⚠️ | On a changed push the first fresh group regenerates the diagram. The previous owner can carry if independent. [Editing the first file](engineering/review_reuse_evidence.md#editing-the-first-file) can also leave unrelated groups reusable. Both settings save eligible history and differ only in presentation. |
| Governed HTTPS MCP | ⚠️ | ⚠️ | Context and diagram restrictions still apply. Recheck callers. Failed or unverifiable calls prevent export. |
| Active Analysis, including a fresh label request | ❌ | ⚠️ | Full Review and Analysis. Verified primary work can seed the next push. Adding a plan disables history. |
| Label mode, no pending request and no recovery | ✅ | ✅ | No Analysis is triggered. Ordinary review and history rules apply. |
| No `--reuse` | ❌ | ❌ | No history lookup or export. |

## Why reuse stops

OCR identifies group members with a comma-separated path list. A comma in a
selected path prevents unambiguous group attribution. A file already excluded
by Rules does not enter that list. Local file-only matching is a separate check.

| What changed or could not be verified | What the check protects |
| --- | --- |
| Workspace, base revision, worktree or registration identity | A saved local result belongs to a specific committed comparison and provider identity. A credential refresh can be indistinguishable from an account switch. |
| GitLab parent, origin job, signature or permissions | A disposable runner must be able to authenticate the work it inherits. Signed relay copies can replace intermediate forwarding artifacts. |
| Rules, model, protected settings or admitted MR context | Earlier work answered a different review request. Metadata checks MR fields and author. Enriched also checks discussion, policy and CI inputs. |
| Renames, deletions, mode changes, unsupported gitlinks or mismatched previews | File identity or the exact work assigned to OCR is uncertain. A change in line counts is harmless when traced to the edited files. |
| Changed reads, searches, citations or linked files | Recheck affected groups together. If the affected set cannot be established, keep the full selection. A stable Git read outside the diff can carry in every mode. |
| External tool response | A live service can return different data for the same arguments. Recheck callers. Merely configuring the gateway supplies no response to a group. |
| Incomplete trace, missing origin or unverifiable finding position | A completion count cannot restore a finding, renew an unverified group or locate a discussion. A partial job cannot invent evidence for omitted work. |
| Analysis, plan or interrupted session | An investigation needs the complete selection. Resuming native tasks also needs the original session contract. Completed reviews can survive OCR upgrades. |
| Preview, argument, read, replay or history budget exhausted | Bound runner memory, command size, API traffic and time. Never use a truncated result as proof. See [review limits](review-limits.md) and [GitLab diagnostics](gitlab.md#diagnose-a-full-review). |

With context off or metadata, the signed file list tracks independent
singletons. A verified read of the same file or an existing file outside
the diff is covered by file identity and the check on every intervening
edit. Reads of other diff paths and search results need dependency records
that this file list does not contain. Enriched jobs can retain those records.
A partial review never grants automatic approval.

## Large files and links outside the diff

Editing a file over 64,000 bytes no longer forces a full pass in local
range or any GitLab context mode. The edit and affected groups run again.
An independent file can skip review even if it is also large.

If either version exceeds the syntax parser's budget, Toolkit compares
both complete texts for references, including removed names and links
on the last line. The usual history and group checks still apply.
If the file shares a group with an affected consumer, the group runs again.
A large file outside the diff never becomes a review assignment just
because another file links to it.

For example, if an edit adds or removes a link to an unchanged index
that points back to a second selected file, both ends return to review.
An independent group can still skip. Toolkit uses the Git trees and
follows relative and encoded links without fetching remote pages.
These checks use the existing `--reuse` option in local range and GitLab.

An unresolved target, insufficient dependency evidence or an incomplete scan can still
require full review. The dependency reader admits up to 5,000,000 bytes
per file. Both link and impact scans read up to 10,000 entries per batch
and share a limit of 32,000,000 bytes across batches of a snapshot or
revision delta per scan. The repository reader limits trees to 20,000
entries. Token and time budgets also apply. The checks
estimate dependencies from text and recorded activity. They cannot prove
what a program will load at runtime.

## Adding files

Keep using `--reuse`. No new setting or CI job is required. When a regular
file enters the diff, Toolkit checks that Git and the OCR preview agree on
the new paths. It compares the earlier selection separately, checks links
through unchanged repository files and confirms the proposed exclusions
with OCR. A change to an existing file outside the previous selection is
not an addition. A rename, removal, changed rules or incomplete scan can
still require a full pass.

In this comparison, new files always run. To retain an older group,
Toolkit looks for a clean single-file completion without extra reads or
searches. It checks for stable names in calls and assignments and looks for
an unchanged file that mentions both the path and a separate identifier
for each selected file it mentions, even if another check already returned
that file to review. A filename fragment, a filename alias or a name shared
by several targets is insufficient.
Diagram reads and external tool calls can still require fresh review.

After several partial reviews, GitLab uses the signed parent job. Local
range without diagrams or external MCP can also use its latest signed file
selection when the group baseline is older. Toolkit checks the previous
selection with the new paths removed and rechecks dependencies. For a pure
addition of simple assignments, it can skip the entire previous selection
if every file still matches, has no finding, extra read or search and
passes the impact checks. Mixed changes still need the independent
references described above. These file skips preserve original run IDs
in `skipped_files` and carry no comments. If the selection cannot be
verified, the preview can still report `reuse_preview`.

**A skipped file can contain a defect exposed by a new caller.** For
example, documentation listing both filenames and their functions can look
like a working connection. A program can also choose a file at runtime.
Toolkit selects groups before OCR starts. Reading a skipped file during
review does not automatically reopen its group. A partial GitLab review
cannot approve the MR. For a final check of every selected group, omit
`--reuse` or request a full pass with Analysis.

The [eight-push comparison](engineering/review_reuse_evidence.md#single-pass-selection-for-added-files)
shows the effect of fixing a reported defect and then reintroducing it.
Every mode kept at least one independent group on both revisions.

When filenames stay stable, Toolkit can discount a bare filename in a
plain sentence outside the review selection. The text must be unchanged
and have no incoming file reference. Another shared term can keep the
link active, including one seen in an older revision. This estimate uses
no file extension or language list. A program that consumes prose as data
can still hide a dependency. Recorded reads and discussion checks still
apply.

### Fixing a file with an open discussion

The affected file returns to review. Other groups can still qualify.
In enriched diagram reviews, when the normal caller check would be
blocked by an open thread on an edited path, Toolkit can retain a clean
single-file group that remained separate throughout the signed history.
A correction can disappear from the report while its GitLab thread stays open.

If group A read file B, changing B can bring A back into review. Changing A
alone can leave B reusable when B has a clean independent history and A
recorded just that one input. Joint reads, diff inspection, diagram reads,
multi-file groups, unresolved findings and repository links can still
require another review. The [eight-push experiment](engineering/review_reuse_evidence.md#direction-of-an-individual-read)
checks this distinction when a second file changes on the same push.
A recorded read alone cannot establish how the program uses B at runtime.

In the [eight-push comparison](engineering/review_reuse_evidence.md#counting-changes-from-the-last-completed-review),
all four modes kept the same six groups on push six. Three results came
from the first push and three from the fifth. The next edit reopened the
affected chain. Other MRs can differ when a mode has additional context,
tool calls or discussion evidence.

## Four pushes

For two investigations in a series of pushes, use the [serialized
`OCR_ANALYSIS=label` job](gitlab.md#one-shot-analysis). Add `ocr-analysis` before the first
eligible job. After confirming the published report, the bot removes
only that label, including when the report records a partial result or
failure. Leave it off during fixes. Add it again before the final job.
Adding a label does not start a pipeline. If delivery is uncertain,
[recover the existing attempt](operations.md#recover-a-label-request)
before requesting another investigation.

To attempt reuse between those investigations, also apply the
[protected history settings](../examples/gitlab/README.md#reuse-across-disposable-runners).
Keep `review --reuse` and `post --include-analysis` in the same job
on every push. The label example alone does not enable reuse.
Keep the job name stable. Do not pass an explicit `--analysis` flag in
label mode.

The table assumes no previous history, one commit per push, no plan, successful history
export from each full review and eligible independent groups. Local
runs use the commands above. Both GitLab jobs use the
same label schedule. The symbols indicate whether work can be skipped.

| Revision | GitLab label | Local range | GitLab, context and diagrams off | GitLab, enriched |
| --- | --- | --- | --- | --- |
| 1 | Add | ➖ Full + Analysis | ➖ Full + Analysis | ➖ Full + Analysis |
| 2 | Absent | ✅ Reuse eligible groups | ✅ Reuse eligible files | ✅ Reuse eligible groups |
| 3 | Absent | ✅ Reuse eligible groups | ✅ Retain verified files from push 1 | ✅ Retain verified origins from push 1 |
| 4 | Add again | ❌ Full + Analysis | ❌ Full + Analysis | ❌ Full + Analysis |

Analysis always runs fresh. Only the primary review contributes group
completions. In every GitLab history mode the next job verifies every signed
link back to the full baseline. A missing required artifact, unexpected change
to a discussion or an unverified report can break the chain. Budget
for a full pass whenever the [reuse checks](gitlab.md#experimental-file-reuse)
cannot establish eligibility.

### Four pushes without Analysis

In the [upgrade comparison](engineering/review_reuse_evidence.md#ocr-upgrades-between-pushes),
each full pass reviewed nine groups. The table counts groups sent to OCR
with `--reuse`, including a real call to a test HTTPS MCP server on each pass.

| Mode | Diagram | Push 1 | Push 2 | Push 3 | Push 4 |
| --- | --- | ---: | ---: | ---: | ---: |
| Local range | Off or local | 9 | 7 | 7 | 7 |
| GitLab, context off | Off or on | 9 | 7 | 7 | 7 |
| GitLab, metadata (OCR 1.15.5 throughout) | On | 9 | 7 | 7 | 7 |
| GitLab, enriched | On or spoiler | 9 | 7 | 7 | 7 |

Without external MCP the local and context-off comparisons gave the
same counts. The two independent groups kept their original work.

In the [independent owner comparison](engineering/review_reuse_evidence.md#first-fresh-group),
all four modes assigned 10, 7, 7 and 7 groups. The previous diagram owner
was among the three groups reused on each subsequent push. The new owner
generated the diagram from current inputs without receiving a draft.

A new diagram reference to an omitted file stops delivery. Run a full
review without `--reuse` to include that file. No automatic retry runs.

### Longer GitLab histories

With diagrams and external MCP enabled, [ten consecutive pushes](engineering/review_reuse_evidence.md#ten-pushes)
assigned 72 groups instead of 90 with context off and with enriched context. Keep the original
full job, direct parent and result producers available. A signed copy
can replace the download of a [forwarding job](gitlab.md#which-history-artifacts-must-remain-available).
On push 10 this reduced job and artifact requests from 38 to 10 across
review and posting. GitLab history can span multiple pages of pipelines
and jobs. The [lookup limits](gitlab.md#which-history-artifacts-must-remain-available)
apply to the whole chain. A failed check before review restores full dispatch.

## Verify the result

- **Local.** Compare the [preview](review-limits.md#estimate-the-selection-without-reviewing)
  with the [final coverage and origins](local.md#review-a-fix-after-an-earlier-review).
  Offline preview cannot verify a live MCP session.
- **GitLab.** Check the [selection reason](gitlab.md#diagnose-a-full-review)
  before dispatch, the MR summary after posting and the successful job's
  `.ocr-ci-history.json` separately. A published report can exist without
  a history artifact. Do not retry publication just to recreate history.
- **Mixed groups.** If the invoice and an unrelated panel share a review
  task, a change affecting the invoice can send both back to OCR. Count
  fresh groups as well as files. A clean panel is not proof that its
  entire group can be skipped.

The [engineering comparisons](engineering/review_reuse_evidence.md#an-invoice-and-an-unrelated-panel-in-one-ocr-group)
use a scripted reviewer and disposable GitLab fixtures. They measure
selection and delivery, not model accuracy or cost.
