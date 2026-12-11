# Open Code Review Toolkit

[![Version](https://img.shields.io/pypi/v/open-code-review-toolkit?label=version&color=0A66C2)](https://pypi.org/project/open-code-review-toolkit/)
[![Python](https://img.shields.io/pypi/pyversions/open-code-review-toolkit?logo=python&logoColor=white&label=python)](https://pypi.org/project/open-code-review-toolkit/)
[![License](https://img.shields.io/pypi/l/open-code-review-toolkit?color=0A66C2)](https://github.com/xeonvs/open-code-review-toolkit/blob/main/LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/13906/badge)](https://www.bestpractices.dev/projects/13906)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/xeonvs/open-code-review-toolkit/badge)](https://securityscorecards.dev/viewer/?uri=github.com/xeonvs/open-code-review-toolkit)
[![CodeQL](https://github.com/xeonvs/open-code-review-toolkit/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/xeonvs/open-code-review-toolkit/actions/workflows/codeql.yml)

Open Code Review Toolkit is an unofficial review control and integration layer for [Alibaba Open Code Review](https://github.com/alibaba/open-code-review), with GitLab CI and standalone local providers. It provides bounded repository evidence, immutable review ranges, a compact review bootstrap, built-in evidence MCP, environment-driven OCR configuration, preflight validation, local Markdown reports, [optional change diagrams](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/diagrams.md), and safe GitLab merge-request posting. It does **not** bundle or download the `ocr` binary.

[Explore the toolkit site](https://open-code-review-toolkit.pages.dev/) for a quick overview, demo video, and latest release notes.

> [!NOTE]
> The project is under active development; the public API, CLI, environment contract, and generated schemas may evolve before 1.0.

## Install

Python 3.12 through 3.15 is supported. Install the toolkit CLI in an isolated tool
environment:

```console
uv tool install open-code-review-toolkit
```

If `uv` is unavailable, use `pip` only inside an activated virtual environment; do not
install the toolkit into a global Python environment:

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

Verify the installation without contacting an LLM provider:

```console
ocr --version
ocr-ci --version
ocr-ci --help
```

`ocr --version` must report the manifest's exact `recommended_version`. Check that `ocr-ci --version` reports the intended toolkit release and that `ocr-ci --help` exits
successfully. `ocr-ci preflight` is an operational configuration check, not the installation
smoke test.

Review output defaults to English. `OCR_REVIEW_LANGUAGE` accepts another explicit language name when a project needs localized review output; for example, `OCR_REVIEW_LANGUAGE=Russian`.
The toolkit defaults `OCR_REVIEW_EFFORT` to `medium` for two review rounds. `low` and `high` are explicit one- and three-round alternatives; see the [configuration reference](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md#review-effort) for cost, budget, and precedence boundaries.

Stable distributions are published to [PyPI](https://pypi.org/project/open-code-review-toolkit/) and mirrored as checksum-listed, provenance-attested assets in the corresponding [GitHub Release](https://github.com/xeonvs/open-code-review-toolkit/releases). Development snapshots are published only to TestPyPI.

## Standalone local quick start

Choose [API or native ChatGPT authentication](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#llm-authentication)
and configure it before running preflight. In the Git repository you want to
review, run the following to review the current commit and write a private report:

```console
ocr-ci preflight --local
review_dir=$(mktemp -d)
review_dir=$(cd "$review_dir" && pwd -P)
ocr-ci review --local --result "$review_dir/review.json" --stderr "$review_dir/review.stderr" --report "$review_dir/review.md" -- --commit HEAD
```

Local execution uses the same OCR, mandatory evidence MCP, validation and DLP
pipeline as CI. It publishes every admitted finding to a fresh private Markdown
file and the console, without GitLab acquisition, suppression, approval or a
fabricated publication receipt. See [local review](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md) for ranges,
failure behavior and optional private `--debug-dir` bundles. If a provider interrupts a review started with `--reuse`, [retry on the same commit](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#continue-an-interrupted-review-on-the-same-commit). After committing a fix, [run an incremental follow-up](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#review-a-fix-after-an-earlier-review).


With toolkit 0.17.0 or later, for repeated fix rounds, use the fixed-base commands in the local guide and include `--reuse` from the first review. With DLP enabled and a qualified OCR executable, the report identifies fresh reviews, proven findings carried forward, skipped files and unfinished work. See the [local review guide](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/local.md#review-a-fix-after-an-earlier-review).

## GitLab CI quick start

Use the full pipeline from the **same toolkit release tag** as your wheel.
The commands below are the script for a trusted, eligible detached merge-request
job. GitLab controls which pipelines receive protected credentials and runners.
Keep those credentials protected. The toolkit's target-policy setting grants
no access to them.

1. Configure protected/masked `GITLAB_API_TOKEN` and LLM variables in GitLab.
2. Pin the toolkit package to the selected release and checksum its matching OCR binary.
3. Leave `OCR_GITLAB_TARGET_PROTECTION_MODE` unset to use its `auto` default for a single MR targeting an unprotected branch under the same project's protected default-branch policy. Select explicit `required` to reject unprotected targets, or `unprotected` for the earlier limited profile.
4. Commit the Rules file to the protected policy branch. The command below uses `examples/gitlab/rules.json`; copy that file from the selected tag or use your own committed path. The example excludes `tests/**`, so choose test coverage for your project explicitly.
5. Enable the CI review job in a later merge request and install this package.
6. Run the four public helper stages around `ocr review`:

```console
ocr-ci preflight
ocr-ci configure
review_result="/tmp/ocr-result-${CI_JOB_ID}.json"
review_stderr="/tmp/ocr-stderr-${CI_JOB_ID}.log"
ocr-ci review --result "$review_result" --stderr "$review_stderr" -- \
  --from "${CI_MERGE_REQUEST_DIFF_BASE_SHA}" --to "${CI_COMMIT_SHA}" \
  --rule examples/gitlab/rules.json --format json \
  --max-tools "${OCR_MAX_TOOLS:-0}" --max-tokens-budget "${OCR_MAX_TOKENS_BUDGET:-0}" || export OCR_EXIT_CODE=$?
ocr-ci post --result "$review_result" --stderr "$review_stderr"
```

See the [GitLab mode matrix](https://github.com/xeonvs/open-code-review-toolkit/blob/main/examples/gitlab/README.md), `examples/gitlab/ocr-review.gitlab-ci.yml` in your selected release tag, the [GitLab setup guide](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/gitlab.md), and [GitLab review operations](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/operations.md).

The two-merge-request setup is recommended because repository Rules must already exist on the captured policy commit. For a protected target that is its own authority; for an unprotected target in `auto`, it is the protected default branch. The integration MR can add Rules and CI together when it need not be reviewed: its first run may stop with setup-pending, and later MRs work after the policy change merges. Retrying the same MR cannot promote its source Rules. An unprotected target in explicit `unprotected` mode with missing target Rules fails closed. A green advisory job or pipeline does not prove that OCR or its model executed. See the [GitLab setup guide](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/gitlab.md#first-integration-sequence) for the exact boundary.

## Local diagnostics and progress

For offline DLP diagnosis of this or another project, use the local
[`ocr-ci dlp-audit` commands](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/dlp-audit.md). They provide private reports,
exact classifications and baseline comparisons using the production scanner.
OCR and LLM configuration are unnecessary for these commands.

Optional [reasoning and progress controls](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md#provider-endpoint-and-completion-cap-contract)
do not change review rounds or budgets. Reasoning is unset by default; explicit
`none` is a wire value whose support depends on the provider/model. Progress is
off by default and emits only bounded toolkit phases to an interactive terminal
or an explicitly nonblocking embedding stream; a conventional CI stderr pipe is
intentionally not used because it can block a review.

## How GitLab reviews evolve

Collect GitLab review delivery and process metrics on a workstation for a single project with `ocr-ci telemetry collect --project example/service --no-costs`. Replace `example/service` with the project path. This skips the provider pricing request. Generate a private HTML report and aggregate JSON offline with `ocr-ci telemetry report`. See [local GitLab reports](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/telemetry.md).

On a complete rerun of the same GitLab diff version, the toolkit can replace
untouched bot notes after publication succeeds. After a new push, a review with a validated receipt can retain an exact
repeat. It stays in its original open discussion when the toolkit can verify the
finding and its source location. The summary counts the retained finding.
A different finding, severity or suggestion remains eligible for posting under the
normal reviewer rules and posting limit. Older notes
without exact-match metadata, missing lines and ambiguous locations can produce a new thread.

A human reply or resolution preserves the conversation. Reply with
`/ocr suppress` to keep it open and suppress matching findings, or `/ocr resolve`
to request resolution after successful posting. The bot also accepts
`@<live-bot-username> suppress` and `@<live-bot-username> resolve`.
See [GitLab review operations](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/operations.md) for reviewer commands,
matching rules and failure behavior.

For a safely separable changed Git submodule pointer with a qualified OCR binary, the toolkit reviews selected ordinary files and labels repository
coverage partial. It leaves the pointer and submodule contents unreviewed,
preserves prior finding threads and cannot automatically approve. A diff with
no selected ordinary files starts no model review and posts an advisory status.

GitLab auto-approval is enabled by default. Set `OCR_AUTO_APPROVE=false`
for a comment-only bot. The adapter checks the exact reviewed diff, target
and policy before adding an eligible approval. GitLab approval rules, Code
Owners and branch protection govern merging. See the [approval conditions](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/operations.md).

An intentionally absent toolkit receipt retains compatible direct posting outside
GitLab CI without automatic approval. A present v9/v10 receipt can be read for historical
diagnostics, but cannot publish a new current MR review.

Accepted tradeoffs can be recorded in `.opencodereview/accepted-decisions.md`; the evidence collector supplies only applicable decisions from the selected policy commit and never lets a source change self-authorize its review. Root and nested policy `AGENTS.md`/`CLAUDE.md` guidance is similarly exposed through the existing evidence MCP with deterministic scope and precedence, while any guidance touched by the merge request is excluded. See [Accepted project decisions](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md#accepted-project-decisions) and [Target project guidance](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md#target-project-guidance) for formats and trust boundaries.

## Project architecture

The shipped Repository Evidence Engine reads immutable base/head Git objects, stores bounded typed facts and deltas, creates the compact bootstrap used by OCR, and exposes detailed facts, literal search, scoped absence checks, and base/head changes through the mandatory built-in read-only MCP server. GitLab reviews can also expose a bounded, separately labelled actual-target snapshot for relevant code context; it does not become policy or another reviewed delta. The internal server is always present and cannot be removed or replaced by operator configuration. Protected-policy enriched reviews can also acquire stable GitLab discussions, verified remediation history, and protected same-revision CI outcomes before OCR. Optional external tools use the governed federation gateway: the toolkit freezes explicit allowlists, exposes only operator-authored closed descriptions and input schemas, validates arguments, origins, DLP and budgets, and reconciles content-free usage receipts while OCR remains the only model loop. Local review permits explicit HTTPS or stdio upstreams; GitLab permits HTTPS only.

Existing registry v2 configurations require an operator-authored description and closed input schema for each tool before upgrading to v3. [Registry migration and example](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md#governed-mcp-federation-and-trust-boundary).

- [Toolkit strategy](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/engineering/toolkit_strategy.md) - durable product boundaries, architecture, invariants, and non-goals.
- [Bounded review context](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/review-context.md) - protected policy, GitLab discussions and same-revision CI outcomes, legacy reference migration, opaque handles, DLP, receipt, and cleanup contracts.
- [Static .NET evidence](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/review-context.md#static-net-evidence) - project SDK/framework settings, declared and locked packages, and source-scoped central-version provenance through the same evidence MCP.
- [Roadmap](https://github.com/xeonvs/open-code-review-toolkit/blob/main/ROADMAP.md) - nearest and conditional outcomes with activation signals.
- [Backlog](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/codex/TASKS_BACKLOG.md) - inactive implementation-ready work; active execution remains in `PLANS.md`.

## Configuration and safety

Configuration is environment-driven. The [configuration reference](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/configuration.md) documents supported `OCR_*`, `CI_*`, `GITLAB_*`, and MCP inputs. Posting requires `GITLAB_API_TOKEN`; job tokens and legacy aliases are deliberately unsupported.

Repository content, OCR output, and provider responses are untrusted inputs. The toolkit applies bounded reads and writes, secret redaction, Unicode normalization, Markdown/quick-action neutralization, fingerprinted comments, ownership boundaries for human replies, and rollback controls. Review the [security and trust model](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/security.md) before enabling write access.

## Development and release

- [Documentation index](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/README.md)
- [Contributing](https://github.com/xeonvs/open-code-review-toolkit/blob/main/CONTRIBUTING.md)
- [Code of Conduct](https://github.com/xeonvs/open-code-review-toolkit/blob/main/CODE_OF_CONDUCT.md)
- [Development guide](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/development.md)
- [Security policy](https://github.com/xeonvs/open-code-review-toolkit/blob/main/SECURITY.md)
- [Release process](https://github.com/xeonvs/open-code-review-toolkit/blob/main/docs/release.md)
- [Changelog](https://github.com/xeonvs/open-code-review-toolkit/blob/main/CHANGELOG.md)

Licensed under Apache-2.0.
