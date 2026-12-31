# Open Code Review Toolkit

[![Version](https://img.shields.io/pypi/v/open-code-review-toolkit?label=version&color=0A66C2)](https://pypi.org/project/open-code-review-toolkit/)
[![Python](https://img.shields.io/pypi/pyversions/open-code-review-toolkit?logo=python&logoColor=white&label=python)](https://pypi.org/project/open-code-review-toolkit/)
[![License](https://img.shields.io/pypi/l/open-code-review-toolkit?color=0A66C2)](https://github.com/xeonvs/open-code-review-toolkit/blob/main/LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/13906/badge)](https://www.bestpractices.dev/projects/13906)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/xeonvs/open-code-review-toolkit/badge)](https://securityscorecards.dev/viewer/?uri=github.com/xeonvs/open-code-review-toolkit)
[![CodeQL](https://github.com/xeonvs/open-code-review-toolkit/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/xeonvs/open-code-review-toolkit/actions/workflows/codeql.yml)

**AI wrote the code? Get a second opinion.**

Review your agent’s edits locally before you commit or check a GitLab merge
request before you merge. The toolkit starts a separate
[Alibaba Open Code Review](https://github.com/alibaba/open-code-review) (OCR)
run with your Git changes, project rules and repository context.

> **The retry test passed. Could the customer still pay twice?**
>
> Your agent tested a request that never reached the payment provider.
> A reviewer asks what happens if the payment went through and only the
> reply got lost. Simulate that timeout and count the charges after retrying.
> [Follow the example from finding to regression test](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/ai-assisted-development.md#turn-a-finding-into-a-test).

[Watch the demo](https://open-code-review-toolkit.pages.dev/) · [Install](#install) · [Local review](#standalone-local-quick-start) · [Compare GitLab options](#compare-gitlab-options) · [GitLab CI](#gitlab-ci-quick-start) · [Documentation](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/README.md)

## Choosing a review model

**Nine of the author model’s ten review comments were correct. It missed
both serious defects.** A model reviewing its own code may repeat the
assumptions that led to a bug. In this [seven-model case study](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/model-study.md),
another model caught both. Across code and scripts, the author found 3 of
16 reported defects and the other model found 15. Both finished all 28 selected
files. The study cannot tell us why the author missed both serious defects.

Test an approved model on a change with known defects. For high-risk changes,
prefer a different model and ask a person to verify disputed findings.
[Choose a model](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/ai-assisted-development.md#choose-the-reviewer)
or copy the [instructions for a coding agent](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/ai-assisted-development.md#instructions-for-a-coding-agent).

## What did the review buy?

In that same case, two completed reviews cost an estimated **$1.55 and $1.85**¹.
They found **3 and 28 distinct defects** across code, tests and documentation.
A different pairing produced 32 comments each, yet only 14 were judged correct in one
report and 30 in the other.

¹ *Estimates use one provider’s rates for one merge request. Costs vary by provider.
Both cost and findings depend on the code, model and settings.*

[Budget for a complete review](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/model-study.md#for-budget-owners) · [Check feedback quality](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/model-study.md#for-review-leads) · [Verify a finding](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/model-study.md#for-developers)

## What you can do with the Toolkit

| Your next step | What you get |
| --- | --- |
| 💻 Review local changes | Freeze tracked edits, choose extra files explicitly or compare committed revisions. Read private Markdown, JSON and terminal results. |
| 🔁 Check a fix | [Reuse eligible work](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#review-a-fix-after-an-earlier-review) and see which files needed a fresh review. |
| 🔎 Trace the impact | Ask [Analysis](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#optional-behaviorimpact-analysis) about affected callers or add a [change diagram](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/diagrams.md). |
| 💬 Review a merge request | Line-level discussions, a coverage summary and continuity across pushes. |
| 🔁 Review a follow-up push | [Reuse eligible groups across disposable GitLab runners](#reuse-across-gitlab-pushes) while keeping open discussions visible. Experimental and off by default. |
| 📊 Follow team reviews | [Private HTML reports](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/telemetry.md) show reach, applied suggestions, turnaround, estimated cost and delivery failures. [Try the offline demo](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/telemetry.md#try-the-offline-demo). |

This unofficial integration ships the `ocr-ci` command. Install the upstream
`ocr` binary separately using the version and checksum below.

> [!NOTE]
> The project is under active development. CLI options, environment variables,
> APIs and generated schemas may change before 1.0.

## Install

Python 3.12 through 3.15 is supported. Install the toolkit CLI in an isolated tool
environment.

```console
uv tool install open-code-review-toolkit
```

If `uv` is unavailable, use `pip` only inside an activated virtual environment. Do not
install the toolkit into a global Python environment.

```console
python -m venv .venv
. .venv/bin/activate
python -m pip install open-code-review-toolkit
```

Run `ocr-ci --version` and select the matching `v<toolkit-version>` on the
[toolkit release page](https://github.com/xeonvs/open-code-review-toolkit/releases).
Open the source tree at that tag. Use `recommended_version` in
`compatibility/ocr-support.json` for this toolkit revision to select the exact
[upstream release](https://github.com/alibaba/open-code-review/releases).
Download its platform asset, verify it against that release entry's asset SHA-256,
and place the verified binary on `PATH`. Do not substitute the latest upstream
release or use another toolkit revision's manifest. For an upgrade, follow
`docs/compatibility.md` in the same tag and install the matching wheel and OCR binary.
The [compatibility policy](docs/compatibility.md) lists the minimum OCR version
(`runtime_support.rejected_before`) and explains how new patches qualify.

Verify the installation without contacting an LLM provider.

```console
ocr --version
ocr-ci --version
ocr-ci --help
```

For a fresh install following these steps, `ocr --version` should report the
manifest's exact `recommended_version`. Existing installations can keep a
[supported patch](docs/compatibility.md) for their toolkit release. Check that
`ocr-ci --version` reports the intended toolkit release and that `ocr-ci --help`
exits successfully. `ocr-ci preflight` is an operational configuration check, not the installation
smoke test.

## Standalone local quick start

Choose [API or native ChatGPT authentication](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#llm-authentication).
The report stays on your machine. The selected model provider can receive
reviewed code and context. From the worktree root, check setup once and
review your tracked edits against `HEAD`.

```sh
ocr-ci preflight --local
ocr-ci local workspace
```

Open the printed `review.md` path. Each run gets a private folder under
`~/.ocr-toolkit/reports/` with the report, JSON and diagnostics. Check
coverage first. A review with unfinished files can have zero findings.
If the agent created a new test, check that it was included. Reproduce
the finding, run the test after the fix and review the updated change.

| What to review | Command |
| --- | --- |
| Tracked edits plus one new file | `ocr-ci local workspace --include-untracked src/new.py` |
| The latest commit | `ocr-ci local commit HEAD` |
| A fresh review of the branch | `ocr-ci local range BASE HEAD` |
| Successive fixes against the same ancestor | `ocr-ci local range BASE HEAD --reuse` |
| Whether a deeper investigation would help | `ocr-ci local workspace --analysis=advice` |
| Investigate only when recommended | `ocr-ci local range BASE HEAD --analysis=auto` |
| Impact on callers | `ocr-ci local commit HEAD --analysis` |
| Implementation against a Markdown plan | `ocr-ci local workspace --analysis --plan PLANS.md` |
| Skip configured Analysis for one run | `ocr-ci local commit HEAD --analysis=off` |

Use the branch point as `BASE`. Keep `--reuse` from the first review to
[continue unfinished work](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#continue-an-interrupted-review-on-the-same-commit).
Across commits, keep the same worktree and base. If DLP hides a finding,
independent files can still qualify for [local reuse](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#review-a-fix-after-an-earlier-review).
Analysis requests the full range. GitLab has a separate [opt-in workflow](#reuse-across-gitlab-pushes).
See the [reuse tables and first-to-final review examples](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/reuse.md) for both modes.
Before a large review, use `ocr-ci local range main HEAD --reuse --preview` to [count files without calling the model](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/review-limits.md).
Local history accepts up to 512 files including exclusions. If the toolkit
cannot prepare that history, `--reuse` stops before model work.

Analysis is off by default. When enabled, it has a separate soft budget
of 100,000 tokens. Advice adds no model requests. Plan comparison
requires API authentication and sends the admitted plan to that provider.
Use a plan outside the reviewed changes if it should reach only Analysis.
A tracked edit to `PLANS.md` is also part of a normal workspace review.

See the [local guide](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md)
for full commands, report examples and troubleshooting.

## Compare GitLab options

Both integrations use the same OCR engine, post inline discussions and
summarize the review. The [official GitLab example](https://github.com/alibaba/open-code-review/blob/v1.15.7/examples/gitlab_ci/README.md)
has fewer moving parts. The toolkit adds checks for teams that review the
same MR across several pushes or use review results for approval.

| What matters to your team | Official OCR example | Open Code Review Toolkit |
| --- | --- | --- |
| Setup | Copy the job and posting script. Install OCR via npm. | Pin a compatible wheel and OCR binary. Configure a bot and a trusted rules branch. |
| Review scope | Compare the fetched target branch with the source commit. | Check the MR diff base and source SHA. Load rules from a protected revision. |
| Review work across pushes | The example filters repeat comments. | [Reuse eligible work](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/reuse.md) across disposable runners, including compatible OCR upgrades. |
| Repeat findings | Optionally skip comments on overlapping lines with `OCR_INCREMENTAL`. | Match the finding and its location across pushes. Keep human replies and resolutions. |
| Publishing | Post discussions directly and update a summary note. | Stage drafts by default, publish them in sequence and verify delivery. |
| Team policy | Route by category or severity and optionally fail CI at a severity threshold. | Check coverage, evidence and target protection before allowing automatic approval. |
| Impact analysis | The [sample job](https://github.com/alibaba/open-code-review/blob/v1.15.7/examples/gitlab_ci/.gitlab-ci.yml) runs a standard review. | With [`OCR_ANALYSIS=label`](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/gitlab.md#one-shot-analysis) configured, add `ocr-analysis` for a separate report on the next eligible run. |

Need a bot that also writes MR descriptions or runs commands from comments?
[PR-Agent for GitLab](https://github.com/The-PR-Agent/pr-agent/blob/4cde855327df6ae430543c3a4f69e126844d9325/docs/docs/installation/gitlab.md)
offers a pipeline for commands such as `describe` and a webhook server for interactive use.

## GitLab CI quick start

Start with the [example pipeline](https://github.com/xeonvs/open-code-review-toolkit/blob/main/examples/gitlab/README.md)
from the **same release tag** as your wheel. Use a trusted detached merge-request
job and keep bot and provider credentials protected.

1. **Merge the rules first.** Commit `examples/gitlab/rules.json` or your own
   Rules file to the policy branch. The example excludes `tests/**`. Adjust
   coverage for your project. The review reads rules from the protected target
   or, for an eligible unprotected target in `auto`, the protected default branch.
2. **Configure the bot.** Protect and mask `GITLAB_API_TOKEN` and provider secrets.
   Set `OCR_AUTO_APPROVE=false` for a comment-only bot. Auto-approval is enabled
   by default for eligible reviews. GitLab controls access to protected variables
   and runners.
3. **Enable the job in a second MR.** Pin the toolkit package and verify the
   matching OCR asset. Use these four stages in the job script.

```sh
ocr-ci preflight
ocr-ci configure
review_result="/tmp/ocr-result-${CI_JOB_ID}.json"
review_stderr="/tmp/ocr-stderr-${CI_JOB_ID}.log"
ocr-ci review --result "$review_result" --stderr "$review_stderr" -- \
  --from "${CI_MERGE_REQUEST_DIFF_BASE_SHA}" --to "${CI_COMMIT_SHA}" \
  --rule examples/gitlab/rules.json --format json || export OCR_EXIT_CODE=$?
ocr-ci post --result "$review_result" --stderr "$review_stderr"
```

Check the MR summary for the reviewed revision, coverage and outcome. An
advisory job can pass even when the model never ran. For setup-pending jobs,
target protection and first-run checks, see the [GitLab setup guide](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/gitlab.md#first-integration-sequence).

### 🔎 Request an impact report

Configure the [one-shot Analysis job](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/gitlab.md#one-shot-analysis)
once. Add `ocr-analysis` to an MR to request an investigation on its next
review. The review summary links to a separate note with collapsible evidence,
risks and token totals. The bot removes the label after it confirms delivery.
A confirmed partial or failure report also consumes the request.
For a report on every run, set `OCR_ANALYSIS=true` and keep
`ocr-ci post --include-analysis` in the review job. Omitting that flag
keeps continuous Analysis private.

### Reuse across GitLab pushes

**Experimental · off by default.** A fresh runner can use
the previous job’s verified list of clean files. For example, in a six-file
review, the next push changes one file. OCR checks that file, two files
that depend on it and a fourth with a previous finding. Two independent
files qualify to skip. The summary shows partial coverage, earlier threads
stay open and automatic approval is blocked.

Use the [trusted job example](https://github.com/xeonvs/open-code-review-toolkit/blob/main/examples/gitlab/README.md#reuse-across-disposable-runners)
only when you control the pipeline on a protected ref and can isolate
the bot token. Use this review command from the first run.

```sh
ocr-ci review --reuse --result "$review_result" --stderr "$review_stderr" -- \
  --from "$CI_MERGE_REQUEST_DIFF_BASE_SHA" --to "$CI_COMMIT_SHA" \
  --rule examples/gitlab/rules.json --format json || export OCR_EXIT_CODE=$?
```

Keep `ocr-ci post` in the same job. With protected enriched history,
partial jobs can forward verified groups from the
original full review. Budget for full review if history cannot be verified.
See [requirements and recovery](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/gitlab.md#experimental-file-reuse).

## How GitLab reviews evolve

Suppose the bot flags an immediate retry after a payment timeout. You push
a logging change that moves the retry to another line. If the toolkit can
verify the same finding and location, the original discussion stays open
and the summary counts it once. A changed suggestion or an ambiguous match
can start a new discussion.

A human reply or resolution preserves the conversation. Reply in the thread with
`/ocr suppress` to suppress matching findings and keep the thread open, or
`/ocr resolve` to request resolution after successful posting.
[Review operations](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/operations.md)
covers matching, posting limits, partial coverage and approval checks.

## Configuration and safety

- **Tune the review.** English and two rounds are the defaults. Set
  `OCR_REVIEW_LANGUAGE=Russian` to change the language or choose
  `OCR_REVIEW_EFFORT=low` for one round. See [settings and budgets](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md).
- **Control publication.** Analysis stays private by default. GitLab publication
  requires `ocr-ci post --include-analysis`. Check the
  [security model](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/security.md)
  before granting write access.
- **Check sensitive content offline.** Use [`ocr-ci dlp-audit`](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/dlp-audit.md)
  to investigate data loss prevention decisions without OCR or model credentials.

## Project architecture

The toolkit reads bounded evidence from immutable Git objects. OCR can query
that evidence through a built-in read-only MCP server. The toolkit validates
the results before writing a local report or posting to GitLab. Changes in a
merge request cannot authorize their own review policy.

[Review context](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/review-context.md) · [Accepted project decisions](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md#accepted-project-decisions) · [External MCP tools](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md#governed-mcp-federation-and-trust-boundary) · [Decision flow](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/review-decision-flow.md)

## Development and release

[Roadmap](https://github.com/xeonvs/open-code-review-toolkit/blob/main/ROADMAP.md) · [Contributing](https://github.com/xeonvs/open-code-review-toolkit/blob/main/CONTRIBUTING.md) · [Development guide](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/development.md) · [Code of Conduct](https://github.com/xeonvs/open-code-review-toolkit/blob/main/CODE_OF_CONDUCT.md) · [Security policy](https://github.com/xeonvs/open-code-review-toolkit/blob/main/SECURITY.md)

Stable releases are available on [PyPI](https://pypi.org/project/open-code-review-toolkit/)
and as [GitHub release assets](https://github.com/xeonvs/open-code-review-toolkit/releases)
with checksums and provenance. See the [changelog](https://github.com/xeonvs/open-code-review-toolkit/blob/main/CHANGELOG.md)
and [release process](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/release.md).

Licensed under Apache-2.0.
