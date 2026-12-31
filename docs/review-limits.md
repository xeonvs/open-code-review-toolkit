# Review limits and cost checks

Use this checklist before starting a large local review or scheduling CI.
Keep raw previews, paths, reports and state private.

## Decide what to run

| Goal | Choice | What can consume model tokens |
| --- | --- | --- |
| Check configuration and count files | Local preflight and native preview below | Neither command reviews code. Preflight can contact a service for metadata. |
| Check fixes across commits | `ocr-ci local range BASE HEAD --reuse` from the first review | First run normally reviews all selected files. Later runs may skip unchanged files. Changing settings can require a full pass. |
| Review uncommitted changes | `ocr-ci local workspace` | Fresh review of a private snapshot. File reuse is unavailable. |
| Ask whether Analysis would help | Add `--analysis=advice` | Primary Review still runs. Advice adds no model calls. |
| Investigate callers only when recommended | Add `--analysis=auto` | Review plus possible Analysis. Auto requires a positive Analysis budget and skips Analysis with `--reuse`. |
| Require impact analysis | Add `--analysis` | Full selected Review **and** Analysis. With `--reuse`, verified primary work can seed later reviews. See the [reuse tables](reuse.md). |
| Compare implementation with a plan | Add `--analysis --plan PLANS.md` | Full Review and Analysis using configured API authentication. Local ChatGPT and per-run model/provider overrides cannot carry the plan. Use one UTF-8 Markdown file up to 512,000 bytes and 8,192 lines. |
| Review a GitLab MR | Use the [serialized job](gitlab.md#one-shot-analysis) | Each fresh review covers the MR. `OCR_ANALYSIS=true` or a qualifying `label` request adds Analysis. The label alone starts no pipeline. There is no shared local history or Analysis-only mode. |
| Recheck a GitLab push | [Trusted job with `ocr-ci review --reuse`](gitlab.md#experimental-file-reuse) | Experimental and off by default. A verified parent can reduce fresh work. Allow for full cost when settings change or history is unavailable. |

## Estimate the selection without reviewing

Run the estimate from the checkout you intend to review. Keep the resolved
base fixed across fix rounds. Supply the same exclusions, Rules, authentication
mode and budgets you intend to use for the actual review.

```sh
base=$(git merge-base origin/main HEAD) &&
head=$(git rev-parse --verify HEAD) &&
ocr-ci local range "$base" "$head" --reuse --preview
```

For example, if the preview selects 30 files and reports 8 fresh, 5 carry
candidates and 17 skipped, OCR would receive 8 files for new work. The
five candidates still need validation before their findings can appear.
The other 17 have matching history without a guarantee about current findings.
The fresh percentage measures files. It cannot predict token use or cost.

- `ocr-ci local workspace --preview` checks the current tracked changes.
  Include the same explicit untracked paths. Workspace does not accept reuse.
- `ocr-ci local commit HEAD --analysis --preview` shows the separate Analysis
  budget. Analysis and diagrams can require a full pass. Advice alone still
  runs Review unless you include the preview switch.
- `ocr-ci local range BASE HEAD --reuse --preview=json -- --exclude 'docs/**'`
  prints one path-free `ocr-preview/v1` object. When some files are excluded,
  `exclusion_reasons` counts them by known reason, with unknown reasons counted
  under `other`. Inspect the individual paths privately with native
  `ocr review --from BASE --to HEAD --preview --format json` using the matching
  selection options. Use exit 0 only for a verified
  selection. Read `files.total`, `excluded`, `selected`, `fresh`, `carried`,
  `skipped` and `resumed` within `files`. A `resume` decision identifies
  candidates that native execution can still reject. `no_fresh_work` means
  no files were assigned new work. `full` and `narrowed` describe the scope
  of fresh work. Zero token budget means unlimited. A null budget means
  the native setting is unknown. Check `analysis.enabled` before using its budget.
  In `review`, `soft_token_budget_source` and `max_tools_source` identify
  `cli`, `environment` or `native`. The corresponding `_override` fields flag
  conflicting CLI and environment values. `max_tools` is the request and
  `expected_max_tools` accounts for the native minimum. A null expectation
  leaves the cap to the OCR template.
- Exit 2 means invalid inputs, a refusal or unverified selection. Check
  `reason` (`invalid_limits` for invalid Review controls) and any `actual` and `limit` values before retrying. Exit 75 means
  the checkout is busy. Never automatically convert a failure to a paid run.

Preview takes the review lock and uses temporary storage. It leaves prior
reports and history intact. It cannot confirm provider access, MCP startup,
actual work or delivery. Run it without external MCP or telemetry export.
Omit report and debug destinations. Put the preview switch before `--`.
The scripted `review --local` command still produces a review.

A repository-relative `--rule` uses **BASE**. A direct native OCR preview
can read different Rules and cannot verify Toolkit history. Use native
output only for an additional private inspection of selected paths with
the same verified Rules bytes. Keep raw paths out of shared logs.

For **400 total, 200 selected and 200 excluded**, all 400 count toward the
inventory. Up to **512 total** can qualify, even when all 512 are selected.
At **513 total**, adding exclusions alone cannot help. Split at reviewed
commit boundaries and record each range. A split can miss cross-range
interactions. Keep one deliberate full pass if the combined change matters.

## Before the first model request

Both `ocr-ci local range` and `ocr-ci review --local` enforce the same
`--reuse` contract. Check stderr for total and selected files, fresh work,
findings carried with proof, unchanged files skipped and resumed work.
A cold start or an unconfirmed narrowing can still send the entire selection.
The preview does not predict tokens or guarantee that history will be saved.

| Diagnostic | Action |
| --- | --- |
| `reuse_rows`, `reuse_selected`, `reuse_path`, `reuse_bytes`, `reuse_state_bytes` | Compare the observed size and limit. Split the range or shorten paths. The preview byte limit also applies to ordinary review. |
| `reuse_empty` | No selected files. Check exclusions and revisions. A verified repeat that narrows to zero fresh files is a successful skip. |
| `reuse_external_rule` | An external `--rule` copy cannot establish immutable provenance. Keep the copy for an intentional full review without `--reuse`, or use an equivalent repository file already in BASE. Automatic discovery of `.opencodereview/rule.json` is tracked separately. |
| `reuse_checkout`, `reuse_git`, `reuse_inputs`, `reuse_comparison` | Verify HEAD, ancestry, file types, inherited Git settings and unchanged Rules. Use a clean checkout at the intended head. |
| `reuse_executable` | Check the current [qualified installation](compatibility.md). Compatible OCR upgrades can retain completed work. |
| `reuse_settings` | Compare [local inputs](local.md#review-a-fix-after-an-earlier-review), including Toolkit version and registration. |
| `reuse_storage` | Check private state permissions and space. Preserve existing history. |
| `reuse_preview`, `reuse_paths` | Check the local preview and DLP admission privately. Keep DLP and mandatory checks enabled. |
| `reuse_gitlink` | Use ordinary review for changed submodule pointers. |
| `reuse_federation` | Offline preview cannot start an external gateway. For an actual local range review keep `--reuse` and check the governed registry and credentials. |

These refusals return **2** before model work. Avoid scripts that automatically
retry without `--reuse`. A deliberate full review omits the flag and forgoes
file history. All normal safety and input checks still apply.

## Limits by stage

The [local limits module](../src/ocr_toolkit/review_limits.py) owns these
values. [Boundary tests](../tests/test_review_limits.py) check the index.
[Installed tests](../tests/test_installed_policy_e2e.py) verify actual model
assignments across fresh processes.

| Identifier | Limit | Unit | Enforcement and consequence |
| --- | ---: | --- | --- |
| `MAX_PREVIEW_BYTES` | 2,000,000 | bytes | Native stdout capture and reuse parsing. Reduce the comparison if too large. |
| `MAX_PREVIEW_ROWS` | 512 | rows | All native rows, including exclusions, and saved count map. Split before reuse. |
| `MAX_FILES` | 512 | files | Selected identities, saved completions, baseline and total group membership. Reduce selected work if exceeded. |
| `MAX_PREVIEW_PATH_CHARS` | 512 | characters | Each preview path for reuse. Shorten it. Strict carry has additional syntax constraints. |
| `EXCLUSION_ARGUMENT_BYTES` | 32,000 | UTF-8 bytes | Combined escaped exclusions. An oversized argument can expand review to all selected files. |
| `MAX_STATE_BYTES` | 2,000,000 | bytes per record and per GitLab history walk (sum of canonical inventory bodies) | Check worst-case file history before assignment. A later oversized baseline or checkpoint can lose carry or recovery. |
| `MAX_CONTINUATION_BYTES` | 2,000,000 | bytes | Native continuation record. A missing usable checkpoint can require fresh work. |
| `MAX_FINDINGS` | 512 | findings | Cached baseline. Excess findings prevent reliable carry. Check the delivered report separately. |
| `MAX_FINDING_TEXT` | 24,000 | characters per text field | Oversized cached finding text prevents carry. |
| `MAX_GROUP_MEMBERS` | 256 | files per group | Dependency proof. Large groups may lose finding carry. |
| `MAX_REPLAY_PATHS` | 256 | paths per replay | Dependency replay. Unverifiable dependencies lose carry. |
| `MAX_GROUP_REPLAYS` | 32 | replays per group | Excess tool observations cannot support carry. |
| `MAX_REPLAY_ARGUMENT_BYTES` | 2,048 | bytes | Encoded arguments per replay. Excess arguments cannot support carry. |

Other stages retain their own limits. Raising one cannot override another.

- [Immutable Git](../src/ocr_toolkit/evidence/gitlink_projection.py) bounds raw changes at 20,000 entries. [Evidence construction](../src/ocr_toolkit/evidence/budgets.py) bounds tree entries at 20,000, changed paths at 10,000, records at 100,000 and storage at 20,000,000 bytes. Reduce scope on mandatory failure. [Optional context](review-context.md) can omit evidence and reports its coverage.
- [Review budgets](configuration.md) apply independently. Both local and GitLab runs accept `OCR_MAX_TOKENS_BUDGET`. An explicit `--max-tokens-budget` after `--` takes precedence. Zero means unlimited. OCR can decline a group based on estimated cost and still exit zero. The example's `OCR_MAX_TOOLS=0` means 100 calls per subtask, with 1–49 raised to 50. Per-request completion caps and provider limits remain independent.
- [Analysis](local.md#optional-behaviorimpact-analysis) has a separate soft budget of 100,000 tokens. Set `--analysis-max-tokens-budget` before `--` or use `OCR_ANALYSIS_MAX_TOKENS_BUDGET`. Explicit zero is unlimited. The last request can overshoot. Review budget exhaustion does not prevent Analysis spending.
- [Runtime](../examples/gitlab/ocr-review.gitlab-ci.yml) allows 45 minutes for the example job. The 15/30/45 minute subtask windows for low/medium/high effort leave different time for posting. Provider retries, tool time and queueing make completion time uncertain. Reserve time for delivery.
- [Result admission](../src/ocr_toolkit/ocr_result.py) defaults to 2,000,000 bytes, configurable through `OCR_MAX_RESULT_BYTES` up to 20,000,000. [Coverage](../src/ocr_toolkit/result_contract.py) allows 10,000 records per array. Check failure diagnostics before repeating a run. [Dependency observation](local.md#review-a-fix-after-an-earlier-review) and debug capture use independent byte and record limits.
- [GitLab posting](gitlab.md) defaults to 100 eligible findings, capped at 200. Zero disables individual findings. Check the summary for omissions. Analysis, summaries, page sizes and approval gates are separate. Verify uncertain writes before another attempt.

## After execution

1. Inspect selected, completed, reused, failed and waived files and the budget stop. A zero exit or empty comment list alone cannot establish completeness.
2. Check the [Analysis outcome](local.md#optional-behaviorimpact-analysis) and [DLP result](security.md) separately. A filtered finding can affect history for its group while independent files remain eligible.
   For a failed local Analysis with `not_submitted`, inspect `toolkit_analysis.diagnostics` before retrying. Reaching the soft budget cannot identify the cause of a missing report or plan comparison. The last submission request can itself fail.
3. Check `toolkit_incremental.file_history` when present. It describes **eligibility**. Only the terminal write confirmation after report delivery confirms the file history was saved. A later failure saving group proof can still leave file history usable.
4. Keep a delivered report if saving fails. Correct storage or configuration first. Do not repeat paid work merely to diagnose the previous run. A skipped file has an earlier review origin. Only verified carry brings previous findings into this report.
