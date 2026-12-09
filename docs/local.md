# Standalone local review

Run `ocr-ci review --local` to review a commit or a range of commits on your machine.
Read the findings in the Markdown report. You can review any local Git checkout without a GitLab or GitHub connection.
Install the toolkit and its [qualified OCR binary](../compatibility/ocr-support.json),
then configure the LLM environment described in [configuration.md](configuration.md).

## Optional Behavior/Impact Analysis

To investigate how a change affects callers, add `--analysis` to a local review.
The investigation uses the same immutable range and runs alongside the main review. It can make
multiple model requests as it reads evidence. Set a separate soft token budget
when you want to limit investigation costs.

```console
review_dir=$(mktemp -d)
review_dir=$(cd "$review_dir" && pwd -P)
ocr-ci review --local --analysis --analysis-max-tokens-budget 20000 --result "$review_dir/review.json" --stderr "$review_dir/review.stderr" --report "$review_dir/review.md" -- --commit HEAD
```

Open `review.md` and scroll to **Behavior/Impact Analysis**. When the analysis text passes the data loss prevention (DLP) check, you can read it there. Check whether OCR marked the investigation complete before relying on its conclusions. The main review has its own findings and coverage. For scripts, read the analysis status from `toolkit_analysis` in `review.json`.

If the status is `skipped` and the report mentions the Git view, rerun from an ordinary checkout with its intended Git configuration. OCR can skip Analysis when environment overrides change how Git sees the repository.

With Analysis enabled, `review.stderr` stays empty and the debug bundle excludes raw OCR output and traces. If you need to diagnose a source read, review the same range again with Analysis disabled, choose fresh output paths, and inspect the new stderr file.

## Offline DLP audits

For local DLP diagnosis, use [the `ocr-ci dlp-audit` commands](dlp-audit.md).
They scan selected files or immutable Git blobs, produce private reports and
compare exact runs. They require only the toolkit, without OCR or an LLM, and
operate independently of the local review/provider configuration.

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
the changed code or a finding. A native complete manifest proves selected-file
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

For a range, replace `--commit HEAD` with `--from BASE --to HEAD`. Both ends are
resolved to immutable commits before execution. Working-tree snapshots, repository
scans, native `--resume` arguments and competing repository/background inputs are unsupported.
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

### Continue an interrupted review on the same commit

Use `--continue-local` when you expect to retry the same review, for example after a provider rate limit. Include the flag on the first run. Keep the same checkout, base, head, rules and model on the retry. Give the second run new output paths so you can compare the reports.

```sh
review_dir=$(mktemp -d)
review_dir=$(cd "$review_dir" && pwd -P)
base=$(git merge-base origin/main HEAD)
head=$(git rev-parse HEAD)
ocr-ci review --local --continue-local --report "$review_dir/first.md" \
  --result "$review_dir/first.json" --stderr "$review_dir/first.stderr" \
  -- --from "$base" --to "$head"
```

After the limit clears, repeat the command with `retry.md`, `retry.json` and `retry.stderr`. The coverage summary shows completed and reused files. Continuation requires DLP and a qualified OCR executable.

On macOS 14.4 and later, both recovery modes use the installed OCR path for
preview and model calls, so the host can apply its existing firewall rule.
Recovery requires a host that enforces launch constraints. The toolkit checks this before review preparation and before each guarded launch. A host that permits the control image or gives an inconclusive result stops recovery before OCR receives review data. Install the toolkit with its macOS dependencies. The release's [compatibility
guide](compatibility.md) identifies the recovery-qualified OCR asset. If the
installed image is replaced during review, the OS enforces the original code
identity. Retry after installing the qualified version. An explicit full
review uses the ordinary local policy. Validating a Git-ignored omission against the installed image also requires host enforcement.

Each worktree has its own owner-only checkpoint directory under
`~/.ocr-toolkit-state/continuation/`. Switching branches in the same worktree
can reuse the checkpoint only if the immutable base, head and other inputs
still match. An eligible partial review replaces that worktree's checkpoint.
A completed eligible review removes the saved review data.

The CLI prints the exact checkpoint directory after saving. To discard an
abandoned or outdated checkpoint and its integrity key, wait for the worktree's
review process to end, then remove only that printed directory. Other
worktrees keep their checkpoints.

A change to the review inputs can require a full review. An explicit continuation request with Analysis stops before contacting the model. For a new commit, follow [Review a fix after an earlier review](#review-a-fix-after-an-earlier-review).

## Review a fix after an earlier review

Use this workflow when reviewing a branch, making a fix, and reviewing it again. Run both commands from the same worktree. Save the base commit before the first review so both reviews compare against the same starting point. These examples assume the target branch is `origin/main`.

```sh
base=$(git merge-base origin/main HEAD)
review_dir=$(mktemp -d)
review_dir=$(cd "$review_dir" && pwd -P)
ocr-ci review --local --incremental --analysis \
  --report "$review_dir/first.md" --result "$review_dir/first.json" \
  --stderr "$review_dir/first.stderr" -- --from "$base" --to HEAD
```

Open `first.md` for the findings and the status of Behavior/Impact Analysis. This first command reviews the full selected range. After the report is written, look for `OCR incremental baseline saved` in the terminal. The terminal and report show how many groups qualified and count the reasons each unqualified group needs fresh review. One group can count toward several reasons. Zero qualified groups means the next run must review every file again. The impact assessment describes this commit.

Dependency observation accepts this run's private native session within 128,000,000
source bytes, 10,000 records and 4,000,000 bytes per record. A one-byte probe can
distinguish exact EOF from overflow. The observer separately limits retained
group membership, tool identities and dependency proofs.
When baseline diagnostics report a trace failure, the terminal and Markdown
report include byte and record counts when available. `native_trace_truncated`
indicates an exceeded intake or retained-state limit. `native_trace_unavailable`
indicates the toolkit could not select, read or verify a stable private source.
`native_trace_corrupt` indicates a malformed, incomplete or mismatched session.
The [debug bundle](#private-debug-bundle) uses its own smaller capture limits.

After committing your fix, run the second command in the same shell:

```sh
ocr-ci review --local --incremental \
  --report "$review_dir/after-fix.md" --result "$review_dir/after-fix.json" \
  --stderr "$review_dir/after-fix.stderr" -- --from "$base" --to HEAD
```

In `after-fix.md`, **Incremental review** shows reused groups and files, with
the earlier commit and OCR run for each group. The native coverage summary
describes work performed in the new run. For example, if two files need fresh
review and fifteen can be reused, those counts appear separately. The toolkit
rechecks carried findings against the current source and disclosure rules.

If the toolkit cannot revalidate a carried finding, the result is incomplete.
The report names the groups that require fresh review and the command exits
with status 1 after writing the available findings.

Groups can qualify for file-level reuse across the file types OCR selects,
including Markdown and JSON. Every file in a reused group must have the same
blob and mode. The toolkit follows file references across formats and
resolves supported local Markdown links and reference definitions. It
checks Python dependencies around edited function bodies and can narrow a
review after independent Markdown edits or JSON value edits that preserve
the data shape. JSON edits also recheck selected executable consumers and
files that refer to affected keys. An unresolved or out-of-selection link in unchanged Markdown requires fresh
review for connected groups. When edited Markdown contains such a link in
either revision, the toolkit selects a full review. Unsupported
source semantics or changes to shared selection, context, rules or model
can require a full review.

A direct source read can qualify when the toolkit verifies its result against
an immutable file and the file remains unchanged. This covers reads past EOF
and native reads limited by line count, line length or rendered bytes. The
verification includes the visible UTF-8 text, range, line addresses and
omission notices. An edit in a hidden part of the read file requires fresh
review of the dependent group.

The toolkit repeats bounded `code_search`, `file_find`, `file_read_diff` and
built-in evidence queries on the new inputs. For a capped native code search it
compares the first 100 matches, their order and the matching-file count.
Supported searches include literal and PCRE patterns and bounded
`:(exclude)` file patterns. A changed visible result, an unsupported pathspec,
a search that exceeds resource limits, or an incomplete evidence page calls
for fresh review of that group. Groups newly reviewed in a narrowed run need fresh review again
because OCR gave them a shorter comparison inventory.
Dependency verification uses locally available Git objects before OCR runs.
The report's native tool counters describe calls made by the fresh OCR
execution. The report explains why a full review was selected. Request fresh Analysis
with `--analysis` to review the full range again. If you enabled Analysis via
`OCR_ANALYSIS`, unset it for a file-only follow-up.

The number of model requests avoided is unknown without a comparable cold
run measured at the model endpoint. A file or group can require several
requests, and OCR can make shared requests for grouping or other tasks. In
the controlled 17-file series, the matching cold reviews took 53 requests.
The same-head repeat, interruption recovery and dependency edit took 3, 31
and 5 requests respectively, reductions of 50, 22 and 48 requests.
[Measured request series in #375](https://github.com/xeonvs/open-code-review-toolkit/issues/375#issuecomment-7408235034).

The terminal prints the private baseline path after each successful save. Each
physical worktree uses one owner-only baseline slot under
`~/.ocr-toolkit-state/incremental/` outside Git. The slot belongs to the active
branch, or to the detached state when HEAD is detached. A full review on a
different branch replaces the slot after successful delivery. Switching back
then starts with a full review. A separate linked worktree has its own slot.
The slot retains the reason counts, the tool arguments that passed disclosure
checks and digests of the verified responses. Diagnostic summaries contain
reason names and counts.

An admitted partial review after a provider failure can save a checkpoint
alongside the baseline. The report keeps its partial status and the command
exits with status 1. The toolkit keeps groups only when every file in the
group completed, the full selection was available to OCR, and the trace
proves the group's dependencies. The private report lists eligible groups
and separates completed files outside those groups from unfinished files. It
shows reasons when a dependency assessment is available. The terminal
confirms the saved group and file counts and prints the checkpoint path after
persistence succeeds.

When the provider is available again, rerun `--incremental` as a file-only
review. Omit `--analysis`, unset `OCR_ANALYSIS` if enabled, and turn off
diagram mode. Keep the same checkout, base, head, rules, model and selection,
and choose new output paths.
A matching checkpoint takes priority over an earlier baseline. The toolkit
replays the retained dependencies, verifies its exclusions with OCR and
revalidates carried findings. Failed groups and completed groups with
unverified dependencies need fresh review. A change to the admitted baseline or
the review inputs makes the checkpoint ineligible.

If a narrowed retry fails again, the toolkit keeps the original checkpoint.
Groups first completed during that retry still need fresh review.

When the retry produces an eligible replacement baseline, the toolkit
validates it and flushes it to a private temporary file before retiring the
checkpoint. If preparation fails, the previous state stays available.
Once the checkpoint is retired, the toolkit installs the new baseline
atomically. If replacement itself fails, the previous baseline stays in
place. State errors appear in the terminal. The review report and exit
status still reflect the delivered review.

Groups first reviewed in the narrower retry need the full comparison
inventory to qualify for reuse on a later commit. Run the file-only review
again at the same head after a successful retry to give all groups that
inventory.

For incremental reuse, run from a local branch or detached worktree whose HEAD
equals `--to`. To review a temporary commit, create a worktree with
`git worktree add --detach <new-directory> <reviewed-commit>` and run the
review there. Use that same worktree for subsequent reviews. A review from a
different HEAD still produces findings, but cannot save a baseline. Repeating
it from that checkout will run the full review again.

Copy the printed
paths if you want to delete the baseline or checkpoint later, including after
removing the worktree. With no review running there, use `rm -i -- "$state_path"`
for each path you want to remove. An earlier development build put its cache at
`.review-context/incremental.json`. Inspect and remove that older toolkit
cache before staging changes if it is still present.

To generate a diagram on the first run, set `OCR_REVIEW_DIAGRAM_MODE=local`
for that invocation. With `--incremental`, the full run can save its primary
file-review baseline even when it also runs Analysis. A later file-only review
can reuse groups on the same committed head or after eligible edits when the
file-review instructions, evidence and dependencies match. The group responsible
for the full-change diagram requires fresh review.
With a governed external MCP registry, `--incremental` runs the full review with
the configured tools and skips reuse and baseline creation. The reason appears
in the terminal, the Markdown report, and `toolkit_incremental.full_reason` in
the JSON when it fits the result size limit. The federation line in Markdown
reports OCR attempts and gateway outcomes from that run. An ordinary full
review without `--incremental` does not save an incremental baseline.

For pre-push acceptance, run a full local review with the intended diagram and
Analysis. Incremental reports are for local use. When the result-size limit
requires compact JSON, Markdown still contains all admitted findings and their
provenance.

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
review_dir=$(mktemp -d)
review_dir=$(cd "$review_dir" && pwd -P)
ocr-ci preflight --local
ocr-ci review --local --result "$review_dir/review.json" --stderr "$review_dir/review.stderr" --report "$review_dir/review.md" -- --commit HEAD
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

ChatGPT mode requires explicit `--local`. GitLab execution rejects it before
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
flowchart LR
    login[Operator completes native OCR browser login] --> store[Persistent private OCR auth store]
    store --> binding[Local toolkit session links only native auth directory]
    binding --> inference[OCR uses ChatGPT provider and owns refresh]
    inference --> result[Shared evidence, validation and DLP; private local report]
```

### Authentication troubleshooting

| Observation | Operator action |
| --- | --- |
| Explicit local mode required | Use `preflight --local` and `review --local`, or configure an API provider for GitLab. |
| API settings conflict | Clear the API-only settings shown above; do not combine a custom endpoint or token with ChatGPT mode. |
| Native registration missing or unsafe | Run native login in the normal user session and keep its store operator-owned and private. Do not copy token files into the repository or weaken checks. |
| Account retained but plan usage disabled | Run `ocr auth login --provider chatgpt --enable-plan` for the retained registration and complete consent. |
| Model, grant, expiry or quota rejected | Follow OCR's native diagnostic; use the account's model catalog or restore account access/limits. There is no automatic API fallback. |
| A newly installed OCR binary times out at `/v1/models` | Check the local firewall rule for that exact executable and run `ocr llm models` before a long review. A successful toolkit preflight checks store metadata but does not test network access. |
| Preflight passes but review fails | Preflight proves structural readiness only. Inspect the normal private stderr or an authorized debug bundle; a failed or rejected review is not a successful report. |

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

The mandatory repository-evidence MCP remains enabled. Registry validation and
the toolkit's self-query do not substitute for the review's completed evidence
summary call: the result's claimed usage must reconcile with the real action
record. Operator-configured registered upstreams remain optional and cannot
replace mandatory evidence. Local permits reviewed HTTPS and explicit stdio
transports; their trust boundaries are described in
[governed MCP federation](configuration.md#governed-mcp-federation-and-trust-boundary).

## Output and failures

### Which files can I delete after a review?

The Markdown report, result JSON and stderr file at the paths you chose are yours to keep or delete. The same applies to a debug bundle you explicitly requested. Once the command exits, you can delete those outputs without affecting a later incremental review or a retry. If you used the examples above, the outputs for that session are together in `$review_dir`. Check the directory contents before removing it.

The toolkit cleans up its temporary OCR session when the command exits normally. A full review without recovery options creates no recovery checkpoint. An incremental review or a review started with `--continue-local` can retain state for the next run. Leave an active review's files in place until it exits.

The toolkit keeps working artifacts in `ocr-toolkit/` under the worktree's Git
administrative directory. Use `git rev-parse --absolute-git-dir` to see that
directory. Ordinary `git add -A` leaves those artifacts outside the index.
Choose result, stderr, report and debug paths outside `ocr-toolkit/`.
For older checkouts, use `git ls-files -- .review-context/` to check whether
any files from the older location are tracked.

Before retiring a worktree, remove its saved incremental baseline, checkpoint or abandoned continuation directory if you no longer need them. Use the exact paths printed when the toolkit saved them. These paths live outside the checkout, so `git worktree remove` leaves them in place. If you already removed the worktree, the same printed paths still identify its saved state.

### Where do the results appear?

Standard output contains shared review health, coverage, warnings, tool/token and
verified MCP facts, DLP admission status, and every admitted finding. It has no
posting caps, remote badges, HTML disclosures or platform publication claims.
Admitted finding prose uses the shared safe Markdown presentation; source code
stays in literal fences. This presentation also applies with semantic DLP disabled. Unprepared finding text uses a literal fence.
Diagnostics use standard error; JSON stays in the private `--result` artifact.

The same complete Markdown is published to `--report PATH`, defaulting to the
`--result` path plus `.md`. The report target must be fresh and distinct from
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

With capability-qualified OCR, a changed Git submodule pointer can be excluded
automatically while selected ordinary files are reviewed. Local Markdown
states the effective repository coverage separately from the native OCR
manifest; the changed pointer and submodule contents remain unreviewed. A
gitlink-only or fully excluded ordinary diff stops before the model with exit
2 and a closed no-model coverage statement. An unsafe or unqualified pointer
shape stops without a coverage claim. The toolkit never initializes or fetches
submodules, and MCP context cannot turn a skipped pointer into a reviewed file.

Before disabling DLP to diagnose a suspected false positive, use
`ocr-ci review --local --debug-dir PATH` with the normal private result, stderr
and report paths. The bounded bundle preserves raw output, inputs and actual
DLP decisions before ordinary cleanup. The normal successful result and local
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

## Private debug bundle

Add `--debug-dir PATH` to retain diagnostics from the same review execution.
The directory must be fresh, must not traverse symlinks, and must not contain
the normal result, stderr or report destinations. It is created with mode `0700`;
its files use `0600`. This option requires `--local`. It does not bypass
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
| `journal.json` | Actual phase observations and value-free DLP decisions | 1,000,000 |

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

`complete: true` means the journal's observation lifecycle finished, not that the
review succeeded. Initial snapshots have `complete: false`. An unsafe initial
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
- Progress: compare enabled/disabled outcomes and artifact contents. Only bounded
  toolkit phases and heartbeats should be added to stderr.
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
