# Open Code Review compatibility

For local and GitLab reviews, use the [support manifest](../compatibility/ocr-support.json)
for your installed Toolkit release. It lists the recommended OCR version,
qualified patches, asset hashes and evidence.
Preflight accepts only tested patches in the recommended major/minor line.
The monitoring floor determines what discovery inspects. A newly published tag
requires its own qualification before installation.

For [changes without edited lines](reuse.md#changes-without-edited-lines),
Toolkit follows the preview and checks the final manifest against Git.
An `unchanged` patch contributes to the range input digest even though
OCR dispatches no work for it. Earlier receipts without this counter remain
readable. Support for this response does not qualify a new binary.

Upgrade the wheel and binary together before running preflight.
Keep the published GitLab example paired with its matching wheel.

The runtime minimum is `runtime_support.rejected_before`. Discovery has its
own lower bound. When raising the runtime minimum, apply the [Toolkit release selection rule](release.md#choose-a-release-branch-and-milestone) before assigning work.
Earlier results remain available in the manifest and the
[historical index](../compatibility/archive/README.md).

## Upgrading the toolkit and OCR

Upgrade the wheel in the toolkit virtual environment and check its installed
version. Use the support manifest from that toolkit release to select the
matching OCR binary.

```sh
python -m pip install --upgrade --only-binary=:all: open-code-review-toolkit
ocr-ci --version
```

For an older wheel, open this guide at the Git tag matching `ocr-ci --version`.
Use the download below only if its version and checksum match that release's manifest.
Verify the Linux amd64 download in a private directory
before installing the executable.

```sh
(
  set -eu
  cd "$(mktemp -d)"
  mkdir -p "$HOME/.local/bin"
  curl --fail --location --proto '=https' --proto-redir '=https' \
    -o ocr https://github.com/alibaba/open-code-review/releases/download/v1.15.7/opencodereview-linux-amd64
  echo 'd801d1dedf2193e8653ec9611310373dc264dfd023580d3bf4de9cb7027d4309  ocr' | sha256sum --check --strict
  install -m 0755 ocr "$HOME/.local/bin/ocr"
)
```

Put `$HOME/.local/bin` on `PATH`. For another platform use the matching asset and
SHA-256 in the same release entry. Check `ocr --version` and run
`ocr-ci preflight --local` in the configured local environment or
`ocr-ci preflight` in GitLab CI. Use the GitLab example from the same toolkit
release tag to verify the downloads in CI. [OCR 1.15.7 release assets](https://github.com/alibaba/open-code-review/releases/tag/v1.15.7)

The [qualification registry](../src/ocr_toolkit/_qualified_handoffs.json)
lists verified Linux amd64 and Darwin arm64 executables used by
[`--reuse`](local.md#review-a-fix-after-an-earlier-review). On Apple Silicon,
a registered launch requirement alone cannot authorize file history. Protected recovery requires macOS
14.4 or newer and confirmed host enforcement. A runner that permits the mismatched control qualifies only the refusal path. An unrecognized image cannot start a protected launch. Use an
explicit full review to use the ordinary local execution policy. A Git-ignored omission that needs a protected preview also requires confirmed host enforcement.

The terminal Review JSON from the supported OCR patches reports two qualified
`file_read` misses for the default and new sides. The toolkit checks the
requested path in the call arguments, the admitted head for a missing file,
and the requested integer bounds for a range starting past the last line.
The diagnostic's separate file field identifies the review group context.
The read checks identify the controlled native results on exact Linux amd64 and Darwin arm64 release assets. [OCR 1.15.0](../compatibility/evidence/ocr-1.15.0-file-read-misses.json) · [OCR 1.15.1](../compatibility/evidence/ocr-1.15.1-file-read-misses.json) · [OCR 1.15.2](../compatibility/evidence/ocr-1.15.2-file-read-misses.json) · [OCR 1.15.3](../compatibility/evidence/ocr-1.15.3-file-read-misses.json) · [OCR 1.15.4](../compatibility/evidence/ocr-1.15.4-file-read-misses.json) · [OCR 1.15.5](../compatibility/evidence/ocr-1.15.5-file-read-misses.json) · [OCR 1.15.6](../compatibility/evidence/ocr-1.15.6-file-read-misses.json) · [OCR 1.15.7](../compatibility/evidence/ocr-1.15.7-file-read-misses.json)

### Analysis plan comparison

[`--analysis --plan FILE`](local.md#optional-behaviorimpact-analysis) requires API
authentication. OCR 1.14.12 passed the
[initial plan qualification](../compatibility/evidence/ocr-1.14.12-analysis-plan.json)
on Darwin arm64. Plan comparison is an exact-version protocol capability.
The receipt identifies the measured asset. It does not certify a separate
native run on every supported platform. For every new candidate the toolkit compares requests
with and without a plan on OpenAI
Chat Completions, OpenAI Responses and Anthropic. The plan must reach only
Analysis and the primary review must stay unchanged. Each pair also runs
with a one-token Analysis budget to verify the restricted final request
and a submitted partial report. Earlier receipts do not prove this additional
case. A separate Workspace
run must report the comparison and preserve primary evidence. Missing,
skipped or failed checks block promotion.

### OCR 1.15.7

Toolkit 0.20.1 recommends OCR 1.15.7. The minimum remains 1.15.0.
Upgrade Toolkit first. The preview parser shipped in 0.20.0 rejects the
new `unchanged` reason, as recorded in [#499](https://github.com/xeonvs/open-code-review-toolkit/issues/499).

The [upstream changes](https://github.com/alibaba/open-code-review/compare/v1.15.6...v1.15.7)
let preview select files from patches without loading full file contents.
Review keeps header-only changes in context and omits them from grouping,
estimates and completion counts. Toolkit checks the [transition back to
reviewable content](reuse.md#changes-without-edited-lines) against Git.
The session viewer cache, Gerrit example and documentation catalog do
not change Toolkit history, GitLab posting or provider authentication.

See the [Linux amd64 qualification](../compatibility/evidence/ocr-1.15.7.json),
[Darwin arm64 recovery](../compatibility/evidence/ocr-1.15.7-local-review.json)
and [Darwin preview](../compatibility/evidence/ocr-1.15.7-gitignore-preview.json).

### OCR 1.15.6

The [upstream changes](https://github.com/alibaba/open-code-review/compare/v1.15.5...v1.15.6)
share planning between review and scan. Group prompts now show both paths
for renames and include mode changes. Toolkit uses the preview and completed
groups for selection. It does not derive file identities from prompt text.
The new empty-file exclusion applies to scan. Review still checks finding
positions after OCR resolves excerpts. Tool durations are diagnostic.

See the [Linux amd64 qualification](../compatibility/evidence/ocr-1.15.6.json),
[Darwin arm64 recovery](../compatibility/evidence/ocr-1.15.6-local-review.json)
and [Darwin preview](../compatibility/evidence/ocr-1.15.6-gitignore-preview.json).
The minimum remains 1.15.0.

### OCR 1.15.5

The [upstream changes](https://github.com/alibaba/open-code-review/compare/v1.15.4...v1.15.5)
add Analysis tracing, bound oversized lines in `file_read_diff` and
disambiguate commit names from paths. The minimum remains 1.15.0.
The [Linux amd64 checks](../compatibility/evidence/ocr-1.15.5.json)
and [Darwin arm64 checks](../compatibility/evidence/ocr-1.15.5-local-review.json)
confirmed 15 reused files after two edits in a 17-file review.
The [Darwin preview](../compatibility/evidence/ocr-1.15.5-gitignore-preview.json)
also verified Git-ignore omissions.

### OCR 1.15.4

OCR resolves review groups locally using file relationships and model
suggestions. The final groups can differ from the suggestions. Toolkit
uses completed native groups when checking history. A matching line in
another file still needs independent location checks before publication.

The [Linux checks](../compatibility/evidence/ocr-1.15.4.json) cover all
three Analysis protocols and local recovery. Linux amd64 and
[Darwin arm64](../compatibility/evidence/ocr-1.15.4-local-review.json)
both reused 15 of 17 files after two edits and recovered three completed
files after interruption. Rule changes required a full review.
[Darwin Git-ignore preview](../compatibility/evidence/ocr-1.15.4-gitignore-preview.json)
· [Upstream changes](https://github.com/alibaba/open-code-review/compare/v1.15.3...v1.15.4)

### OCR 1.15.3

OCR now pairs overlapping responses with requests in its session viewer
and avoids marking findings resolved while a review is running. The new
response number does not establish file independence. Toolkit still checks
the review history before skipping files. Its GitLab publisher matches
findings independently of the upstream example's optional line overlap mode.

The [Linux checks](../compatibility/evidence/ocr-1.15.3.json) covered all three
Analysis protocols. Both Linux amd64 and [Darwin arm64](../compatibility/evidence/ocr-1.15.3-local-review.json)
reused 15 of 17 files after two isolated edits and recovered three completed
files after interruption. A rule change required a full review in both cases.
[Darwin Git-ignore preview](../compatibility/evidence/ocr-1.15.3-gitignore-preview.json)
· [Upstream changes](https://github.com/alibaba/open-code-review/compare/v1.15.2...v1.15.3)

### OCR 1.15.2

Review checks the token budget again after waiting for a worker slot. A queued
task can stop before sending another request. In the controlled budget check,
one file completed and kept its finding. The two remaining files were reported
as budget failures. [Linux qualification](../compatibility/evidence/ocr-1.15.2.json)

OCR adds a configurable SDK retry limit. The default remains five retries.
Toolkit leaves this setting to OCR. The ChatGPT provider still makes one
attempt. The changes to Scan, model suggestions and upstream CI leave Review
selection and the three Analysis plan protocols unchanged.
[Adjacent source comparison](https://github.com/alibaba/open-code-review/compare/v1.15.1...v1.15.2)

On Darwin arm64, continuation reused 3 of 17 files and incremental review
reused 15 of 17. Changing the rules required a full review in both cases.
[Darwin recovery](../compatibility/evidence/ocr-1.15.2-local-review.json) · [Darwin Git-ignore preview](../compatibility/evidence/ocr-1.15.2-gitignore-preview.json)

### OCR 1.15.1

Regular Review asks for submission after three eligible code-search rounds and allows further searches when a missing fact could reverse the verdict. The loopback check observed a fourth search and a completed review on both supported patches. The prompt change can affect model usage.

Review still uses the template default when `--max-tools` is omitted or `0`. It normalizes positive values below `50` to `50` and applies an explicit cap of `50` or more. The upstream fix applies this behavior to standalone Scan, which also releases its session after setup errors. Toolkit runs Review. [Adjacent source comparison](https://github.com/alibaba/open-code-review/compare/v1.15.0...v1.15.1)

For enabled native OpenTelemetry, `OTEL_METRICS_EXPORTER=none` retains traces and disables metrics. The console exporter passed both cases on the verified Darwin arm64 binary. Toolkit's offline GitLab telemetry derives its data from GitLab records and job traces.

Linux amd64 passed all three Analysis plan protocols, immutable tool reads and the two local recovery paths. Darwin arm64 separately passed continuation, incremental reuse and Git-ignore omission reconciliation. [Linux qualification](../compatibility/evidence/ocr-1.15.1.json) · [Darwin recovery](../compatibility/evidence/ocr-1.15.1-local-review.json) · [Darwin Git-ignore preview](../compatibility/evidence/ocr-1.15.1-gitignore-preview.json)

### OCR 1.15.0 and the intermediate 1.14.17 patch

[1.14.17](../compatibility/evidence/ocr-1.14.17.json) made the optional native review planning pass opt-in. Toolkit keeps the native default. Its own `--analysis --plan FILE` sends the document only to Analysis over a supported API connection. It never turns on native review planning.

[1.15.0](../compatibility/evidence/ocr-1.15.0.json) asks regular Review to reassess evidence after three eligible code-search rounds. Model usage can change. Linux and Apple Silicon have separate [recovery](../compatibility/evidence/ocr-1.15.0-local-review.json) and [Git-ignore](../compatibility/evidence/ocr-1.15.0-gitignore-preview.json) checks. Historical qualifications below do not authorize older binaries.

### OCR 1.14.16

The [upstream changes](https://github.com/alibaba/open-code-review/compare/v1.14.15...v1.14.16)
use relationships between files and changes in the diff to group review work.
OCR can keep a local partition or request a partition through
`submit_review_groups`. A failed grouping request falls back to local groups.
The same selection can therefore produce different group sizes and model usage.
The new `plan_omitted` warning concerns generated review guidance when a
group approaches the prompt limit. Operator input to `--analysis --plan`
has a separate contract. The GitLab multiline fix affects the upstream
example. Toolkit continues to post single-line positions.

The [Linux amd64 checks](../compatibility/evidence/ocr-1.14.16.json) include
all three plan protocols. Apple Silicon has separate
[recovery](../compatibility/evidence/ocr-1.14.16-local-review.json) and
[Git-ignore preview](../compatibility/evidence/ocr-1.14.16-gitignore-preview.json)
results. No additional CI variable is required.

### OCR 1.14.15

The [upstream fix](https://github.com/alibaba/open-code-review/pull/1900)
lets Review and Analysis read the requested lines when a model sends
`start_line` or `end_line` as an integer string. Fractional values fail
the tool call. Use JSON integers for compatibility across patches.
For incremental reuse, the toolkit still requires unambiguous integer
bounds in the trace. A group with string bounds needs a fresh review.

The [Linux amd64 checks](../compatibility/evidence/ocr-1.14.15.json) include
all three plan protocols. Apple Silicon has separate
[recovery](../compatibility/evidence/ocr-1.14.15-local-review.json) and
[Git-ignore preview](../compatibility/evidence/ocr-1.14.15-gitignore-preview.json)
results. The update requires no new CI variables.

### OCR 1.14.14

The [upstream changes](https://github.com/alibaba/open-code-review/compare/v1.14.13...v1.14.14)
add Tera template selection and escaping rules. Review and scan prompts
preserve literal placeholders in inserted text. Native code search accepts
a single string as well as an array for `file_patterns`. Keep using arrays
for compatibility with earlier patches. Windows glob warnings and GitHub
Action comment handling require no GitLab configuration changes.

The [Linux qualification](../compatibility/evidence/ocr-1.14.14.json)
includes the three plan protocols. A separate
[native preview test](../tests/test_ocr_qualification_selection.py)
checks selection of a Tera page and exclusion of its fixture. The escaping
guidance comes from the [upstream rules](https://github.com/alibaba/open-code-review/blob/v1.14.14/internal/config/rules/rule_docs/tera.md).
The preview test makes no claim about finding quality. Darwin arm64 also passed the
[recovery](../compatibility/evidence/ocr-1.14.14-local-review.json) and
[Git-ignore](../compatibility/evidence/ocr-1.14.14-gitignore-preview.json)
checks. Use this binary with a wheel whose support manifest includes it.
Toolkit 0.18.0 still recommends OCR 1.14.13.

### OCR 1.14.13

The [Linux amd64 qualification](../compatibility/evidence/ocr-1.14.13.json)
includes the three plan protocols, a workspace comparison and both reuse
paths. The [native workspace command](https://github.com/alibaba/open-code-review/pull/2282)
now shares a snapshot between Review and Analysis and stops if capture fails.
Toolkit keeps its own private range so external evidence tools see the same
inputs and untracked files still require explicit selection.

[Native commit preview](https://github.com/alibaba/open-code-review/pull/2281)
now rejects a missing or hidden first parent. For `ocr-ci local commit`,
deepen a shallow clone until Git can traverse the parent. Downloading its
object alone can leave the history boundary in place.

### OCR 1.14.12

The [Linux qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48995730287)
and the installed Darwin arm64 probes verified continuation and changed-commit reuse.
Both platforms passed the mixed binary and text preview checks. The upstream
[release build](https://github.com/alibaba/open-code-review/pull/2274) updates Go and x/net.
The [toolkit workspace command](local.md#review-the-workspace) freezes
edits as a private Git range before invoking OCR. Native workspace Analysis
disables external MCP during snapshot review and may continue Review on
live files if capture fails. The toolkit stops on capture failure.

### OCR 1.14.11

Linux amd64 and Darwin arm64 passed the native contracts. Long-line literal and
regex searches return a window around the first match. If the saved response
differs from toolkit replay, the affected group receives a fresh review.
The released native `file_read` interface accepts line ranges. The upstream
GitHub Actions suggestion change does not affect toolkit GitLab publication.
[Qualification run](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48563106354)

### OCR 1.14.10

The official Linux amd64 executable passed the native contracts. Three consecutive main-task responses without a tool call stopped the affected group in a two-group loopback review. OCR retained the completed group's finding, reported partial coverage and exited with status 1; toolkit blocked automatic approval. The official Darwin arm64 image passed the two continuation and three incremental scenarios on the isolated macOS runner. Toolkit owns its GitLab posting path. Upstream example publication, editor integrations, translations and the Qwen provider preset require no toolkit configuration changes. [Linux qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48330175763) · [Darwin qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48339141035)

## Changes in OCR 1.14.0 through 1.14.9

| OCR | Effect on toolkit users | Other upstream changes |
| --- | --- | --- |
| [1.14.0](https://github.com/alibaba/open-code-review/releases/tag/v1.14.0) | Adds optional Behavior/Impact Analysis, rules for SQL, Dhall and Ruby, TypeScript modules (`.mts` and `.cts`), CUDA and HIP file selection, and Cargo test/benchmark exclusions. Native reports group findings by severity; references to findings should use their identities. Native MCP discovery matches the advertised tool schema to the registered server. | The upstream GitLab CI script, viewer, Pages and translations have separate delivery paths. Toolkit posts with `ocr-ci post`. |
| [1.14.1](https://github.com/alibaba/open-code-review/releases/tag/v1.14.1) | Analysis reports include token usage. Native workspace tools reject named pipes before opening them. | Skill guidance and GitFlic/Gerrit example scripts concern upstream integrations. |
| [1.14.2](https://github.com/alibaba/open-code-review/releases/tag/v1.14.2) | A byte-order mark is accepted when detecting Objective-C source, improving native rule selection. | Turkish documentation and editor localization and Go standard-library refactoring add no toolkit configuration. |
| [1.14.3](https://github.com/alibaba/open-code-review/releases/tag/v1.14.3) | Native `code_search` gives the model a recovery hint for an invalid Perl regular expression. The model can correct it or retry with literal matching. | OCR updates its embedded OpenTelemetry dependency. Upstream documents the extension override for rule includes and its own GitHub Actions trigger, and adds a French README. |
| [1.14.4](https://github.com/alibaba/open-code-review/releases/tag/v1.14.4) | Default selection excludes common C and C++ test and benchmark paths, including `src/parser_test.cpp` and headers under `tests/`. Native repository code search excludes binary files with `git grep -I`. OCR trims and validates the configured LLM URL. | Retry reports are stored in the private native session. The upstream GitHub review skill and Vietnamese translation do not change toolkit commands. |
| [1.14.5](https://github.com/alibaba/open-code-review/releases/tag/v1.14.5) | Native OCR supports an absolute `OCR_HOME` for persistent storage. Local ChatGPT preflight checks the selected auth store. ChatGPT requests gain session affinity for cache routing. | Delegated execution belongs to the OpenCode plugin. Upstream CI reports include file coverage. Toolkit publishes its own MR summary. |
| [1.14.6](https://github.com/alibaba/open-code-review/releases/tag/v1.14.6) | Native previews retain tracked paths excluded by the committed root `.gitignore` and honor negated directory patterns. The production manifest can omit these previewed exclusions. For GitLab and qualified local gitlink review, the toolkit reconciles these exclusions against the preview. Ordinary GitLab posting requires a selection proof when the production manifest omits them. The partial gitlink route independently verifies its effective coverage. The affected review can publish comments and remains ineligible for automatic approval. | The native session viewer distinguishes running sessions from aborted sessions. The upstream `OCR_LANGUAGE` fallback applies when native config leaves the language empty. The toolkit writes its configured review language explicitly. |
| [1.14.7](https://github.com/alibaba/open-code-review/releases/tag/v1.14.7) | Native Analysis can fetch missing objects in a partial clone. The toolkit explicitly disables those fetches and disables unowned raw capture, which now includes Analysis attempts. The qualified Linux amd64 executable can reconcile Git-ignore omissions against the immutable preview. | The Antigravity plugin is a separate integration. Native commit-message background omits Git signature output. The toolkit resolves its commit selection to an immutable range and supplies its own background. |
| [1.14.8](https://github.com/alibaba/open-code-review/releases/tag/v1.14.8) | Incremental replay recognizes the exact literal and regex forms of an empty native search result after checking the actual immutable Git result. Directory and missing-file read errors still require fresh review for affected groups. Analysis heading changes pass through to the admitted report. | OpenCode's dependency change applies to its own plugin. |
| [1.14.9](https://github.com/alibaba/open-code-review/releases/tag/v1.14.9) | Native applies context limits when retrying without tools. Analysis identifies its OCR build and narrows captured context reads. The toolkit supplies background, consumes the existing Analysis outcome and usage, and verifies that the immutable primary review still completes. | The standalone provider catalog, built-in model refresh, binary sniff optimization in `scan`, and upstream Node 24 Actions changes require no toolkit configuration. |

## Qualification lanes

The adjacent OCR 1.14.7–1.14.9 releases passed the production qualification
suite in Linux amd64 Docker using verified release assets and the locked
toolkit dependencies. OCR 1.14.6 was the tested baseline for all three.
The [support manifest](../compatibility/ocr-support.json) records the adjacent
comparison for each candidate and its reviewed consumer impact.

The live suite exercises the interfaces used by the toolkit on a verified
candidate binary. The evidence records which sampled fixture paths were
selected. Review upstream changes to rule text, glob spellings and supported
extensions using the release and source comparison. A demonstrated
incompatibility carries a closed phase and reason code. New qualifications use
schema 5 with immutable comparison-side checks and observations for each
recorded native handoff. Archived schema-4 receipts remain readable. [Qualification maintenance](development.md#maintaining-ocr-qualification)

Toolkit file history uses the verified current executable, native selection
and confirmed exclusions. The optional native continuation handoff applies
only to resuming an interrupted session. Completed work can survive an OCR
upgrade even when that handoff is unavailable.

The **OCR compatibility** workflow checks stable upstream releases every Monday
at 07:15 UTC and qualifies candidates newer than the manifest monitoring floor.
To run the same discovery now, open [OCR compatibility](https://github.com/xeonvs/open-code-review-toolkit/actions/workflows/ocr-compatibility.yml),
choose **Run workflow**, keep `main` and leave all inputs at their defaults.
From the repository, `gh workflow run ocr-compatibility.yml` does the same.
Start a new run to discover new tags. **Re-run jobs** repeats the original
inputs and revision. Check the `qualify-<tag>` job names before looking
for issues. The workflow updates an existing issue for a known candidate.

Exact-tag manual dispatch is the single-candidate path. A manual
`through_tag` instead qualifies the complete contiguous unseen
chain only through that exact stable release, preventing a scoped maintenance
run from absorbing a newer upstream release. The two inputs are mutually
exclusive. Drafts, prereleases, non-semantic tags, missing ceilings, unexpected
asset sets, oversized metadata or downloads, redirects outside the reviewed
GitHub origins, and checksum disagreement fail closed. Every binary digest must
agree with both GitHub release metadata and the upstream `sha256sum.txt`.

Candidate execution uses the verified Linux amd64 binary on an Ubuntu runner. The harness checks the reported version, the CLI flags consumed by the GitLab integration, range preview behavior, an actual JSON review through a deterministic local gateway, an aggregate-budget review that must preserve completed findings and emit budget-attributed partial coverage, and the additive JSON fields consumed by posting. Toolkit-managed numeric OCR options are also exercised at omitted/default, sentinel, invalid-below-boundary, minimum minus one, minimum, representative, and maximum edges when bounded. The evidence records closed outcomes, recognized diagnostics, normalization, ownership, and effective values observed through real loop behavior; CLI help text is not accepted as runtime evidence. The harness also requires JSON preview without a session-store side effect and proves that additive comment `thinking` is accepted but not published to GitLab. Upstream source review separately verifies how OCR derives that field; the toolkit probe does not claim to reproduce a provider's private reasoning channel. Evidence permits unknown new fields but requires the fields the toolkit reads. Legacy result statuses and the versioned `ocr.run-manifest/v1` outcome are normalized through one shared toolkit contract; manifest coverage sets, failure classifications, terminal state, and budget attribution must agree before a result can be published.

Built-in MCP qualification follows the protocol revisions supported by the recommended OCR release's exact MCP SDK. The current recommended release uses Go MCP SDK v1.7.0 and initiates revision `2025-11-25`; the evidence server also retains `2025-06-18`, `2025-03-26`, and `2024-11-05` for qualified older clients. For an unknown client revision the server follows MCP negotiation semantics by returning its current supported revision, leaving acceptance or termination to the client. Qualification exercises initialize, the initialized notification, ping, tool discovery, and bounded summary/list/get calls through the exact SDK rather than relying only on handcrafted JSON-RPC fixtures.

The built-in stdio entry uses the toolkit's current absolute Python executable in isolated mode. OCR therefore does not depend on `PATH` lookup, and untrusted repository modules cannot shadow the installed toolkit when the MCP subprocess starts.

Compatible candidates enter one of two promotion lanes.

For each new OCR release, use the previously assessed and candidate tag commits
to inventory the changed paths as well as reading the complete release notes.
For a release series, inspect adjacent tags so an intermediate addition or
revert stays visible. Include GitLab CI examples, shared publishing code,
Actions, CLI/config defaults, docs and tests when they changed. Follow renamed
paths and the merged PRs behind them. A release title or keyword search can
miss a change in a wrapper the toolkit implements independently.

For each relevant integration change, identify the operator-visible outcome,
the toolkit entry point and the downstream reader. Compare the actual upstream
diff and tests with toolkit behavior. Record the disposition in the existing
candidate issue comments or release plan (workflow reruns replace the issue body): already covered (name the check), adopt (name
the missing behavior and its acceptance case), defer (give the activation
condition), or outside the supported integration (explain why). For example,
upstream [#2107](https://github.com/alibaba/open-code-review/pull/2107) changed
visible coverage in a shared PR/MR summary; examining the GitLab posting path
exposes the opportunity even when the binary contract is unchanged. For a
summary change, inspect its rendered note, the telemetry parser and the offline
report. Binary qualification and product adoption have separate outcomes.
If the compare response is capped or incomplete, inspect a local upstream
tag-to-tag diff before declaring the inventory complete.

Before selecting a lane, classify every upstream changelog item as a toolkit-consumed contract change, a demonstrated future-backlog impact, or release-note-only context. For each added capability, record whether the toolkit consumes it, which runtime or CI boundary it can affect, whether adaptation is required, and which source/probe supports that conclusion. Only consumed contracts justify toolkit code or release scope; a new upstream capability does not create roadmap work unless the toolkit has a demonstrated need for it. If qualification requires a CI behavior change beyond version and checksum pins, record that impact in its own Towncrier fragment rather than hiding it inside the compatibility-version entry.

Classify a pin-only promotion and its machine or human qualification evidence as Maintenance. If the qualification exposes an existing toolkit incompatibility and the delivery corrects it, classify that outcome as a Bug Fix. If the toolkit begins exposing or consuming an upstream capability, classify that outcome as a Feature. Effective built-in rule or reviewable-file changes remain Rules even when they arrive with an otherwise maintenance-only OCR promotion.

- `automatic-safe`: only an adjacent patch in the already-tested major/minor line, with every probe passing and maintenance-only release notes containing no material compatibility signal. When several releases are discovered together, each keeps the manifest recommendation as its tested baseline but is classified against its adjacent predecessor. The aggregation job prepares one cumulative compatibility patch when every candidate job succeeds, the complete chain is contiguous and automatic-safe, and `qualification_only` is off. The patch covers the manifest, evidence and runtime preflight version. GitLab example version/checksum pins move together in the release PR. It never writes directly to `main`.
- `human-review-required`: every minor/major release, skipped or non-increasing patch, changed contract requiring operator review, feature-bearing release, material/security/deprecation/config/provider signal, or ambiguous release notes. The workflow creates or refreshes one qualification issue with machine evidence, a bounded plain-text release-change excerpt, and a human checklist.

Check `ocr-chain-assessment.json` and `ocr-chain-update.patch` in the
`ocr-compatibility-chain` artifact before preparing a maintainer-owned
compatibility PR. The `assess-complete-chain` job summary records the aggregate
classification, qualification mode, patch generation and artifact upload
outcomes. A `qualification_only` run uploads the assessment when available and
skips patch generation. Investigate failed, missing or human-review-required
chain results through their qualification evidence.

To regenerate a missing or expired patch, first confirm the chain was eligible
and its final release is still unseen above the current `monitoring_floor`.
Dispatch from `main` with `tag` and `after_tag` empty and `qualification_only`
off. Set `through_tag` to that final release. Review the new chain assessment
and artifact before applying the patch.

For local attempts that request `--status-output`, choose a fresh output directory for each run. Each directory preserves one candidate outcome and its matching evidence.

Discovery qualifies up to ten releases per run. To continue a longer queue, dispatch
with `after_tag` set to the last classified tag. Each candidate retains its adjacent
comparison and tested baseline. To requalify recorded behavioral candidates on a new checkout, set both
bounds with `qualification_only=true`. For the OCR 1.14.0–1.14.2 window use
`after_tag=v1.13.13` (exclusive) and `through_tag=v1.14.2` (inclusive).
Earlier schema-3 releases retain their original tested baseline for archive
readback. Keep those releases outside the rerun window.
Continuations require human review before promotion.
For a fix following incompatible releases, pass the compatible evidence and a
`--human-conclusion VERSION=TEXT` for the fix and each skipped release. Supply
each skipped candidate's `--incompatible-status PATH/status.json` alongside its
original `incompatibility.json` in the same directory. Promotion checks the
recorded executable size and SHA-256 against the currently published asset.
A replacement under the same tag requires a fresh qualification. Candidate jobs
use read-only repository permissions. A separate aggregation job validates
the artifacts before updating their issues.

Each OCR version owns one stable HTML marker and one qualification issue. The workflow performs a single upsert through bounded direct issue listing rather than GitHub's eventually consistent search index. Reuse requires the exact marker on the first line and a GitHub-reported author matching the repository's individual owner or the verified GitHub Actions bot identity. Marker copies, quoted mentions and membership associations confer no write authority. Other manually created issues require operator reconciliation. Historical issues closed with the `duplicate` label remain as incident evidence but do not compete for canonical identity. Any other duplicate among eligible issues fails closed instead of creating another issue; after operators select and reconcile the canonical issue, reruns update it in place.

Qualification reports a compatible candidate with its evidence, or a demonstrated
incompatibility with a closed reason identifying the failed consumer check.
Both outcomes complete candidate classification. An incompatible candidate blocks
automatic promotion. Setup, integrity, harness and incomplete-matrix failures
leave the run red. The issue and artifact retain the available bounded status.
Raw process output stays out of the issue and status projection.

## Promotion and rollback

Preparation validates all generated destinations before writing. Existing evidence
or changelog fragments must contain identical bytes; different content, symlinks
and non-regular destinations are rejected before checkout changes. New generated
files are created exclusively before mutable pins are updated. This protects
existing work without claiming a transaction across files or isolation from
another process controlled by the same operator.

Before applying a promotion patch, the maintainer records the adjacent-tag integration inventory, including for `automatic-safe` candidates. Reclassify material wrapper changes before promotion.

Promotion changes `recommended_version`, advances `monitoring_floor`, adds the tested release and evidence, and updates runtime qualification pins together. The GitLab example retains its compatible published toolkit/OCR pair until the release PR advances the toolkit version, OCR version and asset checksum together; qualification alone cannot make an older installed wheel accept the new OCR binary. Human-qualified candidates must record the compatibility conclusion and release-note impact; an automatic-safe candidate may also record a reviewed conclusion when it is delivered with a human-reviewed chain instead of using the generic machine conclusion. Conclusions may name only versions present in that promotion. A reviewed promotion may cross only one adjacent semantic-version boundary at a time: the next patch, the next minor at `.0`, or the next major at `.0.0`; minor and major transitions always require an explicit human conclusion. Automatic-safe preparation remains limited to adjacent patches in the already-tested major/minor line and retains the same protected review boundary even though the patch itself is mechanical.

For rollback, select a tested patch supported by the installed toolkit.
To return below its minimum, restore the matching earlier wheel and GitLab
example together with OCR. Follow the same release-required path and retain
historical evidence so qualification can distinguish a rollback from an
unseen release.
