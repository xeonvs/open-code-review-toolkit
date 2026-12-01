# Open Code Review Toolkit

[![Version](https://img.shields.io/pypi/v/open-code-review-toolkit?label=version&color=0A66C2)](https://pypi.org/project/open-code-review-toolkit/)
[![Python](https://img.shields.io/pypi/pyversions/open-code-review-toolkit?logo=python&logoColor=white&label=python)](https://pypi.org/project/open-code-review-toolkit/)
[![License](https://img.shields.io/pypi/l/open-code-review-toolkit?color=0A66C2)](https://github.com/xeonvs/open-code-review-toolkit/blob/main/LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/13906/badge)](https://www.bestpractices.dev/projects/13906)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/xeonvs/open-code-review-toolkit/badge)](https://securityscorecards.dev/viewer/?uri=github.com/xeonvs/open-code-review-toolkit)
[![CodeQL](https://github.com/xeonvs/open-code-review-toolkit/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/xeonvs/open-code-review-toolkit/actions/workflows/codeql.yml)

Open Code Review Toolkit is an unofficial review control and integration layer for [Alibaba Open Code Review](https://github.com/alibaba/open-code-review), with GitLab CI and standalone local providers. It provides bounded repository evidence, immutable review ranges, a compact review bootstrap, built-in evidence MCP, environment-driven OCR configuration, preflight validation, local Markdown reports, [optional change diagrams](docs/diagrams.md), and safe GitLab merge-request posting. It does **not** bundle or download the `ocr` binary.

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

The toolkit does not bundle OCR. Use `recommended_version` in the
[compatibility manifest](compatibility/ocr-support.json) for this toolkit revision
to select the exact [upstream release](https://github.com/alibaba/open-code-review/releases).
Download its platform asset, verify it against that release entry's asset SHA-256,
and place the verified binary on `PATH`. Do not substitute the latest upstream
release or use another toolkit revision's manifest.

When upgrading, install the wheel and its matching OCR binary together.
See the [migration instructions and platform checksum](docs/compatibility.md#upgrading-the-toolkit-and-ocr).

Verify the installation without contacting an LLM provider:

```console
ocr --version
ocr-ci --version
ocr-ci --help
```

`ocr --version` must report the manifest's exact `recommended_version`. Check that `ocr-ci --version` reports the intended toolkit release and that `ocr-ci --help` exits
successfully. `ocr-ci preflight` is an operational configuration check, not the installation
smoke test.

The exact recommended OCR release and its verified asset checksums live in the [versioned compatibility manifest](compatibility/ocr-support.json). CI should pin that release and checksum before execution.
The [versioned compatibility policy](docs/compatibility.md) records tested assets and evidence and describes the conservative Dependabot-like qualification workflow for later upstream releases.
Review output defaults to English. `OCR_REVIEW_LANGUAGE` accepts another explicit language name when a project needs localized review output; for example, `OCR_REVIEW_LANGUAGE=Russian`.
The toolkit defaults `OCR_REVIEW_EFFORT` to `medium` for two review rounds. `low` and `high` are explicit one- and three-round alternatives; see the [configuration reference](docs/configuration.md#review-effort) for cost, budget, and precedence boundaries.

Stable distributions are published to [PyPI](https://pypi.org/project/open-code-review-toolkit/) and mirrored as checksum-listed, provenance-attested assets in the corresponding [GitHub Release](https://github.com/xeonvs/open-code-review-toolkit/releases). Development snapshots are published only to TestPyPI.

## Standalone local quick start

With the qualified OCR binary and LLM environment configured, review an immutable
commit without forge credentials:

```console
ocr-ci preflight --local
review_dir=$(mktemp -d)
review_dir=$(cd "$review_dir" && pwd -P)
ocr-ci review --local --result "$review_dir/review.json" --stderr "$review_dir/review.stderr" --report "$review_dir/review.md" -- --commit HEAD
```

Local execution uses the same OCR, mandatory evidence MCP, validation and DLP
pipeline as CI. It publishes every admitted finding to a fresh private Markdown
file and the console, without GitLab acquisition, suppression, approval or a
fabricated publication receipt. See [local review](docs/local.md) for ranges,
failure behavior and optional private `--debug-dir` bundles. If a provider interrupts a review, [retry on the same commit](docs/local.md#continue-an-interrupted-review-on-the-same-commit). After committing a fix, [run an incremental follow-up](docs/local.md#review-a-fix-after-an-earlier-review).
Local reviews keep custom API providers as the default and can optionally use
[OCR's native ChatGPT authentication](docs/local.md#llm-authentication).

For offline DLP diagnosis of this or another project, use the local
[`ocr-ci dlp-audit` commands](docs/dlp-audit.md). They provide private reports,
exact classifications and baseline comparisons using the production scanner.
OCR and LLM configuration are unnecessary for these commands.

Optional [reasoning and progress controls](docs/configuration.md#provider-endpoint-and-completion-cap-contract)
do not change review rounds or budgets. Reasoning is unset by default; explicit
`none` is a wire value whose support depends on the provider/model. Progress is
off by default and emits only bounded toolkit phases to an interactive terminal
or an explicitly nonblocking embedding stream; a conventional CI stderr pipe is
intentionally not used because it can block a review.

## How GitLab reviews evolve

Collect GitLab review delivery and process metrics on a workstation for a single project with `ocr-ci telemetry collect --project example/service --no-costs`. Replace `example/service` with the project path. This skips the provider pricing request. Generate a private HTML report and aggregate JSON offline with `ocr-ci telemetry report`. See [local GitLab reports](docs/telemetry.md).

On a successful rerun, the toolkit replaces untouched OCR-only notes instead of accumulating stale reviews. A human reply transfers that discussion to the team: the conversation is preserved and a matching finding is suppressed. Reply with `/ocr suppress` or `@<live-bot-username> suppress` to keep a discussion open without future repeats; use the corresponding `resolve` command to resolve it after the next successful posting transaction. For example, a bot named `mr.bot` accepts the exact reply `@mr.bot resolve`.

Suppression uses both the GitLab diff position and a stable finding fingerprint, so ordinary line shifts do not normally bring the same bug back. A materially changed finding can still receive a new discussion. See [GitLab review operations](docs/operations.md) for the complete lifecycle, posting modes, permissions, failure behavior, and Mermaid state diagram.

For a safely separable changed Git submodule pointer with a qualified OCR binary, the toolkit reviews selected ordinary files and labels repository
coverage partial. It leaves the pointer and submodule contents unreviewed,
preserves prior finding threads and cannot automatically approve. A diff with
no selected ordinary files starts no model review and posts an advisory status.

After every current review note publishes, the GitLab adapter can add a conservative approval bound to the current receipt's exact reviewed diff, actual target, policy authority, merge-request author, DLP mode, and reconciled federation use. This write is enabled by default; set `OCR_AUTO_APPROVE=false` when the bot must remain comment-only. DLP-clean metadata, generic discussions, protected same-revision CI outcomes, unused governed services, and successful `review_read` tool use do not independently block approval. An unprotected target, disabled DLP, degraded metadata, a DLP rejection, required context degradation, admitted remediation history, older receipts, publication filtering, used advisory tools, uncertain federation accounting, author movement, or bot self-authorship prevents an approval write. A CI status is review context, never approval authority. GitLab approval rules, Code Owners, and protected-branch policy remain authoritative merge policy. They are not prerequisites for OCR execution. The toolkit only adds an eligible approval; it never removes an existing approval when a later review is ineligible or disabled.

An intentionally absent toolkit receipt retains compatible direct posting outside
GitLab CI without automatic approval. A present v9/v10 receipt can be read for historical
diagnostics, but cannot publish a new current MR review.

Accepted tradeoffs can be recorded in `.opencodereview/accepted-decisions.md`; the evidence collector supplies only applicable decisions from the selected policy commit and never lets a source change self-authorize its review. Root and nested policy `AGENTS.md`/`CLAUDE.md` guidance is similarly exposed through the existing evidence MCP with deterministic scope and precedence, while any guidance touched by the merge request is excluded. See [Accepted project decisions](docs/configuration.md#accepted-project-decisions) and [Target project guidance](docs/configuration.md#target-project-guidance) for formats and trust boundaries.

## Project architecture

The shipped Repository Evidence Engine reads immutable base/head Git objects, stores bounded typed facts and deltas, creates the compact bootstrap used by OCR, and exposes detailed facts, literal search, scoped absence checks, and base/head changes through the mandatory built-in read-only MCP server. GitLab reviews can also expose a bounded, separately labelled actual-target snapshot for relevant code context; it does not become policy or another reviewed delta. The internal server is always present and cannot be removed or replaced by operator configuration. Protected-policy enriched reviews can also acquire stable GitLab discussions, verified remediation history, and protected same-revision CI outcomes before OCR. Optional external tools use the governed federation gateway: the toolkit freezes explicit allowlists, exposes only operator-authored closed descriptions and input schemas, validates arguments, origins, DLP and budgets, and reconciles content-free usage receipts while OCR remains the only model loop. Local review permits explicit HTTPS or stdio upstreams; GitLab permits HTTPS only.

Existing registry v2 configurations require an operator-authored description and closed input schema for each tool before upgrading to v3. [Registry migration and example](docs/configuration.md#governed-mcp-federation-and-trust-boundary).

- [Toolkit strategy](docs/engineering/toolkit_strategy.md) - durable product boundaries, architecture, invariants, and non-goals.
- [Bounded review context](docs/review-context.md) - protected policy, GitLab discussions and same-revision CI outcomes, legacy reference migration, opaque handles, DLP, receipt, and cleanup contracts.
- [Static .NET evidence](docs/review-context.md#static-net-evidence) - project SDK/framework settings, declared and locked packages, and source-scoped central-version provenance through the same evidence MCP.
- [Roadmap](ROADMAP.md) - nearest and conditional outcomes with activation signals.
- [Backlog](docs/codex/TASKS_BACKLOG.md) - inactive implementation-ready work; active execution remains in `PLANS.md`.

## GitLab CI quick start

1. Configure protected/masked `GITLAB_API_TOKEN` and LLM variables in GitLab.
2. Pin and checksum the OCR binary.
3. Leave `OCR_GITLAB_TARGET_PROTECTION_MODE` unset to use its `auto` default for a single MR targeting an unprotected branch under the same project's protected default-branch policy. Select explicit `required` to reject unprotected targets, or `unprotected` for the earlier limited profile.
4. Merge repository review configuration, including the Rules path, into the protected policy branch before relying on it.
5. Enable the CI review job in a later merge request and install this package.
6. Run the four public helper stages around `ocr review`:

```console
ocr-ci preflight
ocr-ci configure
review_result="/tmp/ocr-result-${CI_JOB_ID}.json"
review_stderr="/tmp/ocr-stderr-${CI_JOB_ID}.log"
ocr-ci review --result "$review_result" --stderr "$review_stderr" -- ... --format json || export OCR_EXIT_CODE=$?
ocr-ci post --result "$review_result" --stderr "$review_stderr"
```

See the [GitLab mode matrix](examples/gitlab/README.md), the complete [`ocr-review.gitlab-ci.yml`](examples/gitlab/ocr-review.gitlab-ci.yml) pipeline, the [GitLab setup guide](docs/gitlab.md), and [GitLab review operations](docs/operations.md).

The two-merge-request setup is recommended because repository Rules must already exist on the captured policy commit. For a protected target that is its own authority; for an unprotected target in `auto`, it is the protected default branch. The integration MR can add Rules and CI together when it need not be reviewed: its first run may stop with setup-pending, and later MRs work after the policy change merges. Retrying the same MR cannot promote its source Rules. An unprotected target in explicit `unprotected` mode with missing target Rules fails closed. A green advisory job or pipeline does not prove that OCR or its model executed. See the [GitLab setup guide](docs/gitlab.md#first-integration-sequence) for the exact boundary.

## Configuration and safety

Configuration is environment-driven. The [configuration reference](docs/configuration.md) documents supported `OCR_*`, `CI_*`, `GITLAB_*`, and MCP inputs. Posting requires `GITLAB_API_TOKEN`; job tokens and legacy aliases are deliberately unsupported.

Repository content, OCR output, and provider responses are untrusted inputs. The toolkit applies bounded reads and writes, secret redaction, Unicode normalization, Markdown/quick-action neutralization, fingerprinted comments, ownership boundaries for human replies, and rollback controls. Review the [security and trust model](docs/security.md) before enabling write access.

## Development and release

- [Documentation index](docs/README.md)
- [Contributing](CONTRIBUTING.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- [Development guide](docs/development.md)
- [Security policy](SECURITY.md)
- [Release process](docs/release.md)
- [Changelog](CHANGELOG.md)

Licensed under Apache-2.0.
