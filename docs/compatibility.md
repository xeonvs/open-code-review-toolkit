# Open Code Review compatibility

The [support manifest](../compatibility/ocr-support.json) identifies the recommended
OCR version, qualified patches, asset hashes and evidence for this toolkit revision.
Preflight accepts only tested patches in the recommended major/minor line.
The monitoring floor determines what discovery inspects. A newly published tag
requires its own qualification before installation.

## Upgrading the toolkit and OCR

Upgrade the wheel in the toolkit virtual environment and check its installed
version. Use the support manifest from that toolkit release to select the
matching OCR binary.

```sh
python -m pip install --upgrade --only-binary=:all: open-code-review-toolkit
ocr-ci --version
```

When the installed toolkit release recommends OCR 1.14.11, verify the Linux
amd64 download in a private directory before installing the executable.

```sh
(
  set -eu
  cd "$(mktemp -d)"
  mkdir -p "$HOME/.local/bin"
  curl --fail --location --proto '=https' --proto-redir '=https' \
    -o ocr https://github.com/alibaba/open-code-review/releases/download/v1.14.11/opencodereview-linux-amd64
  echo 'e8548a703915a0cb71411984a252e500b71c4d6713899fc6356b94043f7aec0b  ocr' | sha256sum --check --strict
  install -m 0755 ocr "$HOME/.local/bin/ocr"
)
```

Put `$HOME/.local/bin` on `PATH`. For another platform use the matching asset and
SHA-256 in the same release entry. Check `ocr --version` and run
`ocr-ci preflight --local` in the configured local environment or
`ocr-ci preflight` in GitLab CI. Use the GitLab example from the same toolkit
release tag to verify the downloads in CI. [OCR 1.14.11 release assets](https://github.com/alibaba/open-code-review/releases/tag/v1.14.11)

The continuation, incremental review and Git-ignore omission handoffs for
OCR 1.14.7 through 1.14.9 are qualified on the official Linux amd64
executables. Other official binaries may pass version preflight. If their
manifest omits a Git-ignored row when the toolkit verifies projected coverage,
the handoff fails. The registered Linux amd64 and Darwin arm64 executables listed in the [qualification registry](../src/ocr_toolkit/_qualified_handoffs.json) under both local recovery capabilities support the local recovery handoffs used by `--reuse`
and its deprecated aliases `--continue-local` and `--incremental`. Newer Darwin
Apple Silicon executables with a registered launch requirement start a full review
for these options until recovery is qualified. Protected recovery requires macOS
14.4 or newer and confirmed host enforcement. A runner that permits the mismatched control qualifies only the refusal path. An unrecognized image cannot start a protected launch. Use an
explicit full review to use the ordinary local execution policy. A Git-ignored omission that needs a protected preview also requires confirmed host enforcement.

### OCR 1.14.11

Linux amd64 and Darwin arm64 passed the native contracts. Long-line literal and
regex searches return a window around the first match. If the saved response
differs from toolkit replay, the affected group receives a fresh review.
The released native `file_read` interface accepts line ranges. The upstream
GitHub Actions suggestion change does not affect toolkit GitLab publication.
[Qualification run](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48563106354)

### OCR 1.14.10

The official Linux amd64 executable passed the native contracts. Three consecutive main-task responses without a tool call stopped the affected group in a two-group loopback review. OCR retained the completed group's finding, reported partial coverage and exited with status 1; toolkit blocked automatic approval. The official Darwin arm64 image passed the two continuation and three incremental scenarios on the isolated macOS runner. Toolkit owns its GitLab posting path. Upstream example publication, editor integrations, translations and the Qwen provider preset require no toolkit configuration changes. [Linux qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48330175763) · [Darwin qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/48339141035)

## Changes in OCR 1.13.11 through 1.14.9

| OCR | Effect on toolkit users | Other upstream changes |
| --- | --- | --- |
| [1.13.11](https://github.com/alibaba/open-code-review/releases/tag/v1.13.11) | Move gains built-in review rules. | Branch-filtered session listing and path spelling affect native session management. Dotted names in native configuration editing, viewer path rendering, scan summaries, ACP diagnostics, VS Code status and onboarding are specific to those interfaces. |
| [1.13.12](https://github.com/alibaba/open-code-review/releases/tag/v1.13.12) | An operational failure within a partial review returns a nonzero native exit after writing completed findings. A budget-only partial review still exits zero. Native tool reads are byte-bounded. | Separate session identity fields, telemetry initialization and bounded Git cancellation affect the native implementation. The Windows launcher test and site footer are upstream-only. |
| [1.13.13](https://github.com/alibaba/open-code-review/releases/tag/v1.13.13) | Context compression reserves the full input budget. The native OAuth callback drains its response before closing, relevant to local ChatGPT sign-in. | Leaderboard, website loading and examples concern upstream documentation. |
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

Same-head continuation and changed-head incremental review each require their
own native handoff. Supported OCR versions without the corresponding handoff
start a full review. The support manifest identifies the exact official assets
that passed each loopback handoff probe.

The **OCR compatibility** workflow checks stable upstream releases every Monday
at 07:15 UTC and qualifies candidates newer than the manifest monitoring floor.
Select the `main` branch when dispatching **OCR compatibility** manually.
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

Evidence records optional capabilities separately from required compatibility. OCR 1.8.7 and later expose per-run provider/model overrides and additive `llm` result identity; older tested releases remain valid without these fields. OCR 1.9.4 additionally prints its session ID only in human-readable terminal summaries; JSON output and the toolkit-consumed result contract are unchanged. OCR 1.9.5 makes the existing aggregate budget flag visible in `scan` JSON, while the toolkit remains on `review` and separately qualifies that review's partial manifest, completed findings, and budget-attributed coverage. OCR 1.9.8 adds Bedrock as an upstream provider, moves human-audience JSON/SARIF progress to stderr, and changes only upstream skill guidance to consume native severity. The toolkit configures none of the Bedrock credential boundary, invokes review with agent audience, and already consumes the same tolerant structured severity/category result fields. Session identity and scan-only output remain OCR-owned signals rather than toolkit metrics. Profile or telemetry work must require the capability it consumes rather than treating the recommended version alone as proof.

### OCR 1.9.9 — inherited predecessor

OCR 1.9.9 was adopted and qualified for toolkit 0.7.1. It makes file background override inline background and names each static main-loop stop trigger in the failed-item reason. The toolkit therefore rejects caller `--background` and `--background-file` inputs and supplies only its own evidence bootstrap file. The new reason literals remain bounded data inside the existing `ocr.run-manifest/v1` failed-item contract: retention, publication projection, DLP, and posting diagnostics already preserve or redact that field without deriving authority from its prose. Expanded upstream provider `tool_choice` tests do not change a consumed wire contract. Its evidence remains historical and does not require an intermediate 1.9.9 installation when deploying toolkit 0.8.0.

### OCR 1.9.10 — toolkit 0.8.0 target and 0.8.2 predecessor

OCR 1.9.10 is the historical exact toolkit 0.8.0 and 0.8.1 dependency. Its terminal retry summary groups noteworthy requests by review stage, but JSON retains the unchanged structured `ocr.llm-retry-report/v1`; the OCR result and `ocr.run-manifest/v1` contracts are unchanged. The report remains private OCR diagnostics and is not toolkit telemetry, a DLP or receipt input, finding evidence, a severity input, an outcome signal, or an automatic-approval signal. The upstream background-compression join and safe resume-checkpoint changes apply to `ocr scan`; the toolkit invokes `ocr review`. The VS Code merge-file change is outside the toolkit contract. With no toolkit completion-cap override, the qualified OpenAI wire request used `max_completion_tokens=58888`.

Deploy toolkit 0.8.0 or 0.8.1 directly with OCR 1.9.10. The historical public Linux amd64 example verified SHA-256 `359e5bafda1438a47ef389399f4994350e1016371eac1dc17a2c428acb228e6c`; its manifest entry and evidence remain unchanged.

### OCR 1.10.0 — toolkit 0.8.2 and 0.8.3 target

OCR 1.10.0 was the only version accepted by toolkit 0.8.2 and 0.8.3 preflight and pinned by their published GitLab example. It groups related changed files before review, uses path-aware findings, and supports one, two, or three review rounds through `effort=low|medium|high`. The toolkit writes an explicit `medium` default, so a normal run permits two rounds; operators may select `low` for one round or `high` for three. Grouping, filtering, and additional rounds can add provider requests, latency, and token cost. Aggregate budget and manifest completeness remain authoritative, and incomplete or budget-stopped reviews remain ineligible for automatic approval.

Group labels are model-produced and group keys contain sorted changed paths. Additive group/round result fields remain untrusted private diagnostics: the toolkit sanitizes them when needed but excludes them from findings, GitLab text, receipt v5, fingerprints, severity, lifecycle commands, toolkit telemetry, and approval. OCR's own opt-in telemetry can include these repository-derived high-cardinality values; see the [signal-ownership audit](engineering/review_signal_ownership.md).

OCR 1.10.0 also adds `--output`; `ocr-ci review` rejects `--output`, `--output=...`, `-o`, and attached short forms before preview because the toolkit retains sole ownership of the private result descriptor and atomic validation/cleanup. Improved upstream git errors remain private OCR stderr and do not widen GitLab diagnostics. With no toolkit completion-cap override, the qualified OpenAI wire request now uses `max_completion_tokens=16384`, down from 58,888 in OCR 1.9.10. Qualification also proved that an explicit positive override reaches the wire; operators must select its value from their provider/model contract rather than a toolkit recommendation.

Its max-tools CLI reports a minimum and normalization target of `50`, while the embedded review template owns `100` rounds and the CLI only raises that value. Exact-binary behavioral probes therefore observe effective `100` for omitted, sentinel `0`, `49`, and `50`, and effective `101` for explicit `101`; `--max-tools 49` still prints the `50` normalization target. Toolkit preview accepts only that exact diagnostic shape and emits a closed operator notice. It does not copy raw stderr into the OCR result or derive finding, receipt, DLP, telemetry, lifecycle, or approval authority from the notice. The public example now passes sentinel `0` instead of a stale release-specific positive value.

Deploy toolkit 0.8.2 or 0.8.3 directly with OCR 1.10.0; do not install OCR 1.9.10 as an intermediate step. The public Linux amd64 example verifies SHA-256 `f8f99ea071bed77dbcaa15fdd2083287bb8ae408d5928b3943ebe0788d191b6b`; the manifest records the complete hosted asset set and qualification evidence.

### OCR 1.10.1 — toolkit 0.8.4 target

OCR 1.10.1 is the historical version accepted by toolkit 0.8.4 preflight and pinned by its published GitLab example. Hosted Linux and independent Darwin arm64 qualification preserve the OCR result and `ocr.run-manifest/v1` contracts, inherited OpenAI completion cap `16384`, explicit `4096` override, default-medium two-round behavior, and effective max-tools values from 1.10.0. The `--max-tools` help text advertises a lower minimum, but actual CLI behavior still normalizes `49` to `50`, the embedded template keeps effective `100`, and explicit `101` raises it; the toolkit uses those behaviorally observed values and keeps the example on sentinel `0`.

Toolkit 0.8.4 reduces an exact accepted soft background diagnostic to the private numeric `ocr.toolkit-advisory/v1` projection after publication DLP. It is rendered only with a valid receipt v5 in GitLab Technical details and does not enter OCR warnings, coverage, DLP counts, telemetry, or automatic-approval inputs. Raw OCR output cannot supply the reserved field; duplicate, extended, unknown, malformed, or unbound forms fail closed.

The release bounds private session task/cache keys to 64 characters. Those values remain OCR-owned private routing data and do not enter toolkit telemetry, receipt v5, findings, fingerprints, lifecycle commands, or approval. OCR also adds `.m` to its reviewable allowlist and resolves MATLAB versus Objective-C from file content so the corresponding built-in rules can be selected. The upstream repository-local `providers.go` rule is not part of the toolkit-wide rules contract.

The upstream GitHub Action, delegate skill, npm launcher, and built-in provider preset are not consumed. The toolkit downloads the native binary in its GitLab example and writes an explicit protocol and provider configuration, so these changes add no implicit provider selection or CI execution path.

Deploy toolkit 0.8.4 directly with OCR 1.10.1. The public Linux amd64 example verifies SHA-256 `8b806c221d409727a21611b4a7952d8e15edadbbc25f5affccaeb8f677e4055c`; the local Darwin arm64 artifact verifies `8fc24bd825c9d918b894be05c0cf27fac8d30bc549257c812d87337167c7563c`, and the upstream `sha256sum.txt` verifies `ec72bda51f1227f412ee00602d952868efc57d847cce0ae1586fb97069d4139d`.

### OCR 1.10.2 — toolkit 0.8.5 target

OCR 1.10.2 is the historical version accepted by toolkit 0.8.5 preflight and pinned by its published GitLab example. Hosted run `33055459209`, canonical issue #151, adjacent source review, and checksum-verified isolated Darwin checks preserve the OCR result, `ocr.run-manifest/v1`, default-medium two-round review, effective max-tools, completion-cap override, DLP, receipt v5, telemetry ownership, and approval contracts.

OCR now records grouping tasks and grace-round requests in its private session/retry state. The grouping request uses the review template's inherited OpenAI completion cap `16384` instead of the separate `4096` used by the predecessor; an explicit positive `OCR_LLM_MAX_COMPLETION_TOKENS` still overlays every protocol request. Its value remains deployment-owned. These private task records and group/path values do not enter toolkit findings, GitLab text, receipts, DLP signals, telemetry, or approval inputs.

Solidity (`.sol`) and Vyper (`.vy`) join the effective built-in Rules and reviewable-file contract. The upstream session-comparison command is not invoked by the toolkit. Upstream reusable GitHub Action checkpoint ranges cover only that Action's range selection; the GitLab toolkit keeps its own immutable range/snapshot and publication lifecycle, so the change only partially overlaps BL-021 and does not activate or complete a second forge adapter.

The hosted qualification initially labelled the patch `automatic-safe` because maintenance keywords masked the `Features` section. Human review overrode that result, and the classifier now treats feature-bearing patch notes as material so they require the human lane.

Deploy toolkit 0.8.5 directly with OCR 1.10.2. The public Linux amd64 example verifies SHA-256 `e9205614f80e009ee7b1f444c9da08486fb9ff6db022954fe9203d923ab720b2`; the independently checked Darwin arm64 artifact verifies `74fc7bcc0e6d0790c5ca033fd82a5474b6f05d443ed51a26a6f61c0cac6589fd`, and the upstream `sha256sum.txt` verifies `b5176aaa04a7f00bd84dd61556ca29e6cbdfcfe64cc50af6653163d9be4e7654`.

### OCR 1.11.0 — toolkit 0.8.6 target

OCR 1.11.0 is the only runtime version accepted by toolkit 0.8.6 preflight and pinned by its GitLab example. OCR 1.10.2 remains a strict comparison baseline for the grouping-inventory transition and is not a supported fallback. Hosted run `33158664020`, canonical issue #155, adjacent source review, and checksum-verified evidence preserve the OCR result, `ocr.run-manifest/v1`, inherited OpenAI completion cap `16384`, support for an operator-selected positive completion-cap override, default-medium two-round review, receipt v5, DLP, toolkit telemetry, summary, and approval contracts. The toolkit leaves that override unset and does not recommend a provider-specific value.

The private grouping and other-files prompts now use status-first `STATUS   path (+N/-M)` inventory entries. Repeatable qualification accepts the old `path (STATUS, +N/-M)` shape only for historical OCR 1.10.0 through 1.10.2 and the new shape from OCR 1.11.0 onward; the 1.11.0 promotion compares the adjacent 1.10.2 and 1.11.0 evidence. Mixed, duplicate, reordered, malformed, status-inconsistent, truncated, or churn-losing evidence fails closed. Production toolkit code consumes neither format. `file_find` now supports repository-relative subpaths and both slash styles. The built-in allowlist and Rules add Handlebars (`.hbs`) and Mustache (`.mustache`). OCR's base subtask timeout is now 15 minutes and scales linearly with low/medium/high review rounds to 15/30/45 minutes, so the GitLab job allows 45 minutes.

OCR 1.11.0 preserves provider-native reasoning across assistant turns, removes the filter's forced `tool_choice`, and retains readable reasoning plus signed or encrypted native replay payloads inside the OCR session. The toolkit does not consume that state: its isolated session home is removed before publication, and reasoning, native payloads, and request controls cannot enter findings, GitLab notes, receipt v5, DLP counters, toolkit telemetry, tool/token summary, or approval inputs. Explicit operator-owned `OCR_LLM_EXTRA_BODY.tool_choice` remains distinct from OCR's removed forced filter value and is not published.

The release corrects stale `--max-tools` help text; max-tools runtime behavior is unchanged from the behaviorally qualified 1.10.2 baseline. Omitted and sentinel `0` select template default `100`; `1-49` reports normalization to `50`, while normalized `50` and explicit `50` remain effectively `100`; only a value above `100` raises the effective cap. The toolkit's closed normalization notice remains diagnostics-only and cannot affect findings, completeness, receipt, DLP, telemetry, lifecycle, or approval.

Upstream GitHub Action, OpenCode plugin, npm launcher, Korean documentation, built-in provider presets, and interactive provider-validation changes are not toolkit execution paths and are not claimed as toolkit behavior.

Deploy toolkit 0.8.6 directly with OCR 1.11.0; do not install 1.10.2 as an intermediate version. The public Linux amd64 example verifies SHA-256 `13f68cc2eca1a36d42140e9d37797b68fea5cbbf4b6345ec01ec1b06910fab60`; the independently verified Darwin arm64 artifact uses `ac8bf5a0fcd176bb9dcc15b169e90f4b52bf32787adef17a850489dbed97fb78`, and the upstream `sha256sum.txt` verifies `9dff050ec859882bef26037415b8bd9e5db70c5a7d960e5eb3989385372311ee`.

### OCR 1.11.1 — toolkit 0.8.7 target

OCR 1.11.1 is the only runtime version accepted by toolkit 0.8.7 preflight and pinned by its GitLab example. OCR 1.11.0 is an adjacent historical comparison, not a supported fallback. Hosted run `33400677367`, issues #158/#163, strict schema-v3 evidence, source review, and an independent checksum-verified Darwin no-LLM probe preserve the OCR result and manifest, inherited completion cap `16384`, explicit positive completion-cap transport, default `medium` effort, effective max-tools, private reasoning/session boundary, DLP, receipts, summary, and approval authority. The toolkit default remains unset; qualification does not recommend a provider-specific cap.

Small change sets now skip the grouping LLM. A single file stays per-file; two below-threshold low-churn files use one local `small change set` group; two files above the 200-line aggregate threshold stay per-file. Four files cross the default file threshold and retain the status-first grouping inventory and semantic grouping request. Qualification proves these paths separately so a local bundle cannot silently weaken the three-item partial-budget test. The local grouping decision is OCR telemetry only; path-derived group keys and model labels do not become toolkit telemetry or public data.

OCR still labels review-filter survivors as `Previously Confirmed Findings` in a later round even though survival is not independent validation. Toolkit 0.8.7 therefore states in its mandatory, unclippable background prefix that prior/filter-surviving findings remain unverified and must be re-checked against current code, tests, and trusted evidence. Exact-binary qualification proves that instruction is present in every main request across the two default rounds. The toolkit does not parse finding prose, invent a validation status, or let survival change severity, suppression, lifecycle, or approval; external configured qualification remains responsible for demonstrating model correction when trusted evidence contradicts an earlier report.

The project `rule.json` layer now confines the file itself and referenced rule files to the canonical repository root after symlink resolution. Operator-supplied global or explicit rule files keep their existing trusted boundary. Built-in review coverage adds Pug (`.pug`), Verilog/SystemVerilog (`.v`, `.vh`, `.sv`), and VHDL (`.vhd`, `.vhdl`) allowlist and Rules behavior. OCR 1.11.1 does not select `.svh`; qualification records that boundary explicitly. Selected session files now come from immutable manifest coverage rather than internal pseudo-sessions. Viewer, upstream Action/skills/site documentation, and presentation-only telemetry documentation changes do not create toolkit runtime behavior.

Deploy toolkit 0.8.7 directly with OCR 1.11.1. The public Linux amd64 example verifies SHA-256 `1cdc7d1f776f1cdb69850130b930e40f64accc86ecaf09600573b3600456322f`; Darwin arm64 verifies `5fdf72e51aae021ac7bf43d7b9dcb160f04880f623c66e8ada5e6ae5a92e172c`; and upstream `sha256sum.txt` verifies `8760d31184c12f947c182fcb00114730707892524ddf1beac78fc415cb61b37b`.

### OCR 1.11.2 — toolkit 0.9.0 qualification predecessor

OCR 1.11.2 was the initial runtime qualified during toolkit 0.9.0 development and is the adjacent predecessor for final 1.11.3 qualification. It is not accepted by the final 0.9.0 preflight. Hosted workflow `33508349494`, issue #170, strict schema-v3 evidence, direct adjacent source review, and an independent checksum-verified Darwin arm64 no-LLM probe preserved the then-current OCR result and manifest schemas, inherited completion cap `16384`, explicit positive completion-cap transport, default `medium` effort, effective max-tools, private reasoning/session boundary, receipt v7, DLP, toolkit telemetry ownership, and approval authority. The toolkit default remained unset; qualification did not recommend a provider-specific cap.

Built-in language selection now routes JavaScript modules (`.mjs`, `.cjs`) through exact pattern `**/*.{ts,js,tsx,jsx,mjs,cjs}` and C++ sources and headers (`.cxx`, `.hxx`) through exact pattern `**/*.{cpp,cc,cxx,hpp,hxx}`. Qualification proves all four files are selected, resolves their Rules from `System built-in`, and preserves the established Pug, Verilog/SystemVerilog, and VHDL coverage. `.svh` remains excluded as `unsupported_ext` rather than being inferred from the SystemVerilog name.

The viewer URL-opening change is outside the toolkit execution path. Remote-MCP setup and localization changes are documentation-only, and the nested `pages/go.mod` boundary only excludes documentation-site `node_modules` from upstream Go package enumeration. None changes the toolkit's MCP composition, provider transport, publication, receipt, or approval contract.

The historical 1.11.2 Linux amd64 evidence verifies SHA-256 `fad3c62314478822c1e90f858f3e06b3f8dc5ff0034933927c3ecd7faa5d3731`; Darwin arm64 verifies `8c1a58cacca6d82d4616f121e07bd7c586a2e6c88d5b6688e3bfedf135d17ff4`; and upstream `sha256sum.txt` verifies `1d997d5ced335750e50df8af0d8a0ec8b9978937d1f26047b0a2114b7a8fa9e1`. Use the final 1.11.3 section below for toolkit 0.9.0 deployment.

The contiguous 1.9.7 through 1.9.8 promotion combines the repository-owned hosted Linux qualification with adjacent upstream source review. It also repeats the required 1.9.8 contract probes through the checksum-verified Darwin arm64 artifact. Multi-tool MCP initialization, fixed tool discovery and dispatch, and owner-only session persistence remain compatible with the M5 design: the toolkit may expose several fixed tools from its one built-in process, while an isolated `HOME` contains OCR's `.opencodereview/sessions` state for deterministic cleanup. Gemini and Bedrock are optional upstream provider capabilities that the toolkit neither selects nor configures; mirror-aware installation is outside the toolkit-owned download path; native severity retains the structured result fields already consumed; and human-audience progress routing does not affect the toolkit's agent-audience invocation. Therefore this promotion requires no toolkit CI behavior adaptation beyond version and checksum pins. These source observations establish capability only; the M5 production-path tests remain responsible for proving the toolkit's composition and containment.

For a complete automatic-safe chain with successful candidate jobs and
`qualification_only` off, the workflow publishes the exact patch as an
artifact and records the next step on the issue. A maintainer reviews the patch
and opens the compatibility PR through protected intake. Stable publication
requires a separate signed release PR.

### OCR 1.11.3 — toolkit 0.9.0 target

OCR 1.11.3 supersedes 1.11.2 as the sole runtime accepted by toolkit 0.9.0 preflight and pinned by its GitLab example. Hosted workflow `33725971286`, issue #172, checksum-verified schema-v3 evidence, adjacent `v1.11.2...v1.11.3` source review, independent Darwin arm64 checksum/version readback, and deterministic toolkit boundary tests preserve the qualified result, manifest, language-selection, inherited completion cap `16384`, explicit positive completion-cap transport, effort, max-tools, and immutable-range contracts. The toolkit default remains unset and qualification does not recommend a provider-specific cap. No additional semantic OCR run was used for this promotion.

The new opt-in upstream raw-traffic capture is never inherited by a toolkit-owned OCR preview or review child: `OCR_RAW_LOGGING` is removed while the remaining validated provider environment is preserved. OCR's new `failure`, `failure_by_tool`, and `failure_details` fields are additive diagnostics rather than review authority. The toolkit validates their complete bounded shape, renders valid details only to credential-redacted control-safe local/CI stderr, and never persists dynamic details or per-tool failure maps in the finalized result, receipt, GitLab comments, or toolkit telemetry. Absent, malformed, non-zero, hostile, or action-receipt-conflicting diagnostics cannot discard a valid manifest, findings, summary, or posting transaction. Receipt v8 retains only a closed `absent|verified|invalid|conflicting` state plus a bounded aggregate count for `verified`; action receipt v3 remains authoritative for completed evidence. Uncertain or non-zero diagnostics can block a separate later action without suppressing publication. The canonical branches are shown in the [review decision flow](review-decision-flow.md).

Upstream SIGTERM handling is compatible with the toolkit's termination masking and cleanup boundary. Untracked-file listing error propagation affects OCR workspace discovery, while the production GitLab path supplies immutable explicit `--from`/`--to` refs. VS Code dependency updates are not consumed. Built-in language routing remains the exact ten-extension set qualified for 1.11.2, with `.svh` still excluded.

Deploy toolkit 0.9.0 directly with OCR 1.11.3. The public Linux amd64 example verifies SHA-256 `9726204ac81baee153fd65b1ff357c380f73e9d8091c4a73c3c9fb541b5164cb`; Darwin arm64 verifies `515cd92ce300b62dea2bcaf53e910cdf57b681e1d58bbd0a9e8e49617bca52fa`; and upstream `sha256sum.txt` verifies `472a3ce64834f4909bc9fac50e6de08a3c8ef5c0489b755dd1d2b19c14c8792e`.

### OCR 1.11.4 — toolkit 0.9.1 qualification predecessor

OCR 1.11.4 adds raw `arguments` to failed-tool details. The toolkit accepts that
optional field only as an opaque string up to 32768 characters and 131072 UTF-8
bytes, then omits it from normalized diagnostics before publication DLP. It cannot
enter toolkit console output, finalized results, receipts, GitLab notes, or toolkit
telemetry. Raw OCR stderr remains a private artifact. Invalid diagnostic shape or
bounds preserve a valid review publication and only affect the independent
later-action decision under existing receipt v8 rules.

The native `code_comment` parser can recover serialized batches with damaged
escaping. Controlled real-binary probes verify native arrays, serialized arrays,
intact repaired comments/anchors/suggestions, rejection of suspect truncation,
and the ordinary `comment_args_repaired` warning. The toolkit does not implement
another repair parser or treat a repair as independent finding validation.
Objective-C++ `.mm` files use Objective-C rules; `.m` retains content-dependent
MATLAB/Objective-C routing. Documentation-site headings and plugin distribution
guardrails are upstream-only changes.

### OCR 1.11.5 — toolkit 0.9.1 target

Deploy toolkit 0.9.1 directly with exact OCR 1.11.5; an intermediate 1.11.4
installation is unnecessary. The two releases retain separate adjacent source
audits and evidence. Assets were verified by hosted run `33962853525`; expanded
contract evidence explicitly identifies checksum-verified Darwin arm64 probes.
Final hosted qualification and configured external model qualification remain
distinct proofs.

The grouped-review refactor preserves runtime behavior: concurrency counts groups,
the conversation prompt ceiling applies per group, and large-diff preselection
still checks each file separately. A diagnostic `file_path` may be a group key;
it is not a validated GitLab file location. The inherited completion cap remains
`16384`, an explicit positive override is still supported, default effort stays
`medium`, and max-tools retains template-default semantics. No public environment,
receipt v8, action receipt v3, summary, or approval contract is added.

The binary updates grpc to 1.83.1; fast-uri and browserslist changes belong to the
upstream VS Code extension. Viewer fixed/ignored marks are browser-local state and
do not resolve or suppress GitLab findings. No viewer state is consumed by toolkit.

Linux amd64 SHA-256: `53a4ab7c8ce6dc07d5362c7c4984bf8d98b55e4e8d4c01b9399d488a2a983d95`.
Darwin arm64: `c041b03cc840957b52df28514e8dbb51f798e6cb1259d97555a41a2e3e3ccaf9`.
Upstream checksum file: `0519c13b03d69dd6c4aa5470a8eb52727f5e3fd2ce43e5887d8a67cdf107aa1a`.

### OCR 1.11.6 — toolkit 0.10.0 target

Toolkit 0.10.0 recommends exact OCR 1.11.6. Hosted qualification
[34218232310](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/34218232310)
verified every platform asset and the upstream checksum file, then passed the
complete current Linux amd64 suite. Independent checksum-verified Darwin arm64
probes passed the same consumed contracts. The committed evidence adds reasoning
wire checks for unset, explicit `none` and `high` in both OpenAI protocols,
including preserved Responses siblings. The capture peer rejects requests without
model execution: provider acceptance and actual application remain untested.

The adjacent eight-commit review identifies consumed OCaml/ReasonML allowlist and
built-in Rules additions plus Kotlin script routing and default test exclusions.
They are separately classified as Rules. Native HTTP header timeout changes retain
the request timeout plus upstream margin without a new toolkit API. The toolkit
does not execute the upstream Action, Node/editor launcher or viewer; its reasoning
and progress controls are owned by the shared toolkit execution path.

Historical 1.11.4/1.11.5 evidence remains unchanged. New promotions require the
complete version-selected contract even when historical evidence is still readable.
This qualification does not establish stable toolkit delivery or configured
GitLab/local/debug model quality; those remain separate gates.

The qualification validator freezes the unchanged OCR 1.11.6/1.11.7 contract as
one historical epoch. From OCR 1.11.8 onward, the live language/Rules probe also
requires a representative `policies/authz.rego` file to select exact built-in
pattern `**/*.rego`. Both manifest validation and cumulative promotion use this
version-selected owner, so missing Rego proof fails before any evidence or pin is
written. The historical live probe also keeps the next-epoch Rego path as an
explicit unsupported control, so the frozen projection cannot hide unexpected
early admission.

### OCR 1.11.7–1.11.9 — toolkit 0.10.1 target

Toolkit 0.10.1 recommends exact OCR 1.11.9. Bounded hosted run
[34710401633](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/34710401633)
qualified the adjacent 1.11.7, 1.11.8 and 1.11.9 chain from the exact feature
head. Every platform asset and upstream checksum file matched; Linux amd64 passed
the complete no-model deterministic suite. OCR 1.11.7 retained the frozen
pre-Rego contract, including an explicit unsupported Rego control. OCR 1.11.8
and 1.11.9 selected `policies/authz.rego` through exact built-in pattern
`**/*.rego` and passed the current 17-language contract.

OCR 1.11.7 atomic output, bounded MCP shutdown, second-signal exit and
`timeout_sec` changes do not alter toolkit-owned output, subprocess or
configuration boundaries. OCR 1.11.8 adds the consumed Rego rule; its stream
usage override remains operator-owned, while `scan` preview is outside the
toolkit `review` path. OCR 1.11.9 aligns review preview with execution selection;
the DeepSeek model and viewer comparison page are not consumed. The result,
manifest, budget, reasoning, comment, DLP, posting, receipt and approval
contracts remain compatible. Stable toolkit delivery and configured model
quality remain separate release gates.

### OCR 1.12.0–1.12.7 — toolkit 0.11.0 target

Toolkit 0.11.0 recommends exact OCR 1.12.7. The complete adjacent chain from
1.12.0 through 1.12.7 has checksum-verified manifest entries and current
version-selected evidence. OCR 1.12.0 changed semantic-grouping exchange from
paths to integer file indices; the toolkit qualification parser and deterministic
gateway validate those indices and preserve final path/group membership. Later
patches retain the consumed range, preview, manifest, suggestion, provider,
language and result contracts recorded in their evidence. OCR 1.12.7 adds the
default `**/test_*.py` exclusion; qualification proves the exact pytest-style
path is excluded while neighboring `contest_*.py` and `test_*.go` controls remain
reviewable.

### OCR 1.12.8–1.12.9 — toolkit 0.11.1 target

Toolkit 0.11.1 recommends exact OCR 1.12.9. Bounded hosted run
[35831453766](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/35831453766)
qualified the adjacent 1.12.8–1.12.9 chain with verified upstream assets and
deterministic Linux probes. OCR 1.12.8 adds built-in F# Rules for `.fs`, `.fsi`,
and `.fsx`; its default selection excludes paths matching `*Test.fs` and more
dependency and generated-output paths. The qualification probes cover those
selection contracts. OCR 1.12.9 retains the toolkit-consumed invocation,
selection, result, and manifest contracts. Source review and hosted probes do
not establish configured provider/model finding quality.

At toolkit 0.11.1, runtime support was rolling and exact-patch-only. Qualified 1.11.x and 1.12.x
entries are supported, qualified 1.10.x entries are accepted with a deprecation
warning, and earlier or unqualified patches fail preflight. Historical evidence
remains readable without widening current execution support. For toolkit 0.11.1, the manifest's
`monitoring_floor: 1.12.9` made release discovery start above that tag; it is
not a minimum accepted runtime and cannot silently admit an unseen patch.

The toolkit 0.11.1 GitLab example pinned `v1.12.9` and its Linux amd64 SHA-256. Deployments
must still verify the exact platform asset against the matching manifest entry.
The compatibility chain establishes deterministic toolkit boundaries, not
configured provider/model quality or stable toolkit delivery.

### OCR 1.12.10–1.12.11 — toolkit 0.11.2 target

Toolkit 0.11.2 recommends OCR 1.12.11 and advances discovery above that
qualified tag. The GitLab example pins its exact Linux amd64 checksum. Qualified
runtime lines and the deprecation window remain unchanged.

The adjacent 1.12.10 evidence reuses successful hosted qualification. OCR 1.12.11
passed deterministic Linux amd64 qualification and independent Darwin arm64
probes. Its consumed change adds Jinja `.jinja2` and `.j2` file selection and the
built-in Rules pattern; qualification checks both. Earlier evidence remains
unchanged. OCR 1.12.10's removal of its legacy configuration-path environment
override does not change the toolkit integration, which does not set it. These checks establish deterministic toolkit
contracts rather than configured provider/model finding quality.

### OCR 1.12.12–1.12.13 — toolkit 0.11.3 target

Toolkit 0.11.3 recommended OCR 1.12.13 after the bounded hosted
[qualification chain](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/37899087743)
passed for both adjacent patches. Source review found provider/model and timeout
signals that the earlier classifier missed. The corrected classifier marks both
candidates `human-review-required`; their hosted probe observations are unchanged
and the manifest records explicit reviewed conclusions. These signals now block
automatic patch preparation until reviewed. Verified assets, required runtime contracts,
MCP, language selection and Rules remain compatible; the rolling support window
and historical evidence are unchanged.

OCR 1.12.12 allows unlisted per-run models for built-in providers, with a warning,
while preserving custom-provider constraints. The toolkit supplies an isolated
explicit `llm` configuration and retains its own model preflight, so this does
not relax toolkit configuration or model admission.

OCR 1.12.13 distinguishes request timeouts from task deadlines in diagnostic
reasons; both retain the structured `timeout` failure class. The toolkit preserves
these reasons as data, keeps partial/failed coverage semantics, and never treats
the prose as publication or approval authority. Focused regression cases verify
that neither reason implies clean or aggregate-budget completion. Scan-path
normalization and the README badge change are outside toolkit review execution.
No CI behavior, MCP SDK, public API or Rules adaptation is required. Hosted
qualification establishes deterministic contracts, not configured model quality.

### OCR 1.13.0–1.13.2 — toolkit 0.12.0 target

Toolkit 0.12.0 recommends OCR 1.13.2 after one local Linux amd64 Docker
qualification of each adjacent candidate, with verified upstream assets and the
reviewed locked runtime graph. All three candidates require human review;
the manifest records their source conclusions. Qualified 1.12.x and 1.13.x
patches are supported, 1.11.x patches warn, and older or unqualified patches fail
preflight. Historical evidence remains unchanged.

The shared max-tools probe observes the incomplete grace verdict in 1.13.0.
From 1.13.1, a successful grace-round `task_done` completes coverage and retains
the `review_limit_reached` warning; a no-`task_done` negative control stays
incomplete. OCR 1.13.2 adds PowerShell, Nushell, shader and OpenTofu selection
and built-in Rules, including exact extension/pattern checks. Earlier candidates
retain the previously allowed PowerShell script with the default rule.

The toolkit retains isolated explicit provider configuration. Optional native
ChatGPT authentication is separately enabled only for local review with OCR
1.13.2; the default local and GitLab API paths remain unchanged. See
[local authentication](local.md#llm-authentication). ACP is not adopted.
Deleted-file diff lookup remains bound
to the reviewed path. Scan-only prompt overflow, token-budget state and path
changes do not alter the toolkit's consumed `review` path.

A separate checksum-verified OCR 1.13.2 test reads synthetic MR intent through
the production internal evidence MCP before using the real federation gateway
to read a controlled tracker. Its deterministic model peer derives the lookup
argument from returned MR data. This proves availability and routing, not natural
model selection, private deployment behavior or configured model finding quality.

### OCR 1.13.3 — toolkit 0.12.1 target

Hosted [qualification run 39773385483](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/39773385483)
verified every upstream asset against its checksum list and passed the consumed
Linux amd64 preview, review, JSON result, budget, MCP, provider and numeric probes.
The adjacent source review confirms that OCR now follows all `tools/list` pages
for built-in and remote MCP discovery and reports an empty `code_comment` batch
as a tool failure so the model can retry. The toolkit still freezes its own
allowlists, admits tool use through its gateway, and validates the resulting
receipt; neither upstream fix grants a new toolkit authority or changes the
published result format. NixPkgs `pkgs/` provider-directory detection affects
upstream selection only; the PR checkout policy fix affects upstream CI only.
There is no toolkit CI adaptation beyond version and checksum pins. The hosted
probe does not claim configured-model review quality. Native ChatGPT remains
local-only; final release review uses the checksum-verified Darwin arm64 binary.

Toolkit 0.13.1 uses this same qualified OCR 1.13.3 as a narrower changed-gitlink
boundary. It verifies process-local Git projection, the full preview selection,
and native manifest/source-artifact fingerprints against the original immutable
range. This does not extend OCR review to submodule contents or qualify a later
OCR version for partial repository coverage; other versions retain the
no-model stop until separately proven.

### OCR 1.13.4–1.13.5 — toolkit 0.14.5 qualification

Both adjacent releases passed the complete consumed CLI/result suite on verified
Linux amd64 and Darwin arm64 binaries. OCR 1.13.4 preserves available content in
mixed `file_read_diff` responses and names missing paths with recovery guidance.
OCR 1.13.5 honors positive `--max-tools` overrides below the template default:
omitted and zero use 100, 49 normalizes to 50, and 50/75/100/125 are applied
exactly. Counted main rounds agree with the native manifest's effective limit;
grace completion and the incomplete negative control retain their coverage
semantics. JSONC, Scala, EJS/Liquid/Nunjucks and HAML/Slim/ERB selection and
built-in Rules are qualified too.

Real controlled-peer consumers exercised both diagram variants, grouped and
repeated review rounds, optional output failures, actual evidence/federation MCP
and partial gitlink projection for both patches. Additional real Git/OCR checks
cover ambiguous ` b/` paths, rename/copy output paths and new-side blank-line
anchors. Copy review can select the destination as a new file; qualification
does not require OCR to represent it as a copy. These probes establish transport
and consumer behavior, not configured-model diagram or finding quality.

The shared pure `native_capabilities` owner records exact diagram and gitlink
qualifications separately from supported runtime versions. The adjacent source
diff changes none of the native authentication-store, refresh or provider
resolution boundaries, so the existing same-line local ChatGPT contract remains
applicable. Workspace-only ignored-file handling, the upstream GitHub Action and
session display changes do not change toolkit immutable-range authority.
Issue [#294](https://github.com/xeonvs/open-code-review-toolkit/issues/294) owns
this qualification chain; hosted verification remains part of release acceptance.

### OCR 1.13.6 — toolkit 0.14.6 qualification

Verified Linux amd64 and Darwin arm64 binaries pass identical consumed contract
probes. C# source remains selectable and now receives the actual built-in C#
Rules, including nullability, ownership, async and cancellation guidance. A real
native main request carries those Rules and reads unchanged csproj,
Directory.Build.props and global.json context for target framework, nullable,
language version and SDK settings through the existing bounded file tools.

Starlark adds `.bzl`, `.bazel`, `.star`, `BUILD` and `WORKSPACE`, including nested
paths. The inventory records 48 qualified paths and 44 extension suffixes;
extensionless filenames do not create empty extension entries. Similar ordinary
extensionless names retain generic Rules, and unsupported-extension controls
remain rejected.

Real wire capture qualifies explicit boolean `stream: false` on OpenAI Chat
Completions, Responses and Anthropic requests. Unset and nonboolean values do
not request streaming. Provider-owned mandatory streaming remains separate.
The adjacent diff preserves native provider resolution, auth-store and refresh
ownership. Upstream GitHub Action comment ownership and site-provider presentation
are not toolkit execution paths.

Actual controlled consumers qualify both diagram variants, grouped context,
evidence/federation MCP, partial gitlinks and complex diff/anchor paths while
preserving staged, unstaged and untracked work. These are protocol and consumer
proofs; configured-model acceptance remains part of the release's own-tool review.
Issue [#298](https://github.com/xeonvs/open-code-review-toolkit/issues/298) owns
qualification and the final exact-tag hosted check. Published GitLab examples
advance their toolkit/OCR/checksum pair together in the stable release PR.

### OCR 1.13.7 — toolkit 0.14.7 qualification

Verified official Linux amd64 and Darwin arm64 assets pass the same current
contract suite. Clojure `.clj`, ClojureScript `.cljs`, shared `.cljc` and EDN
`.edn` receive their built-in Rules. Real native main requests carry the Rules
and read unchanged `deps.edn`; selection also verifies test and generated-output
exclusions. The qualified inventory now contains 52 paths.

The review-loop extraction preserves range/manifest, rounds, coverage, MCP,
federation and gitlink consumers. Controlled consumers additionally prove corrected
diagram submissions and the actual schema serialization on OpenAI Chat
Completions, Responses and Anthropic. These prove protocol handoffs, not arbitrary
gateway acceptance or model quality.

Native `session show` can discover a saved session outside its repository;
`--repo` restricts lookup, and missing, invalid or ambiguous IDs fail without
changing saved bytes. Toolkit trace capture remains confined to its run-owned
HOME. Existing native concurrency defaults to eight; controlled independent
groups prove that default and explicit one/two bounds with complete coverage.
Native auth resolution, refresh/store ownership and request controls retain their
previous contract. No new toolkit authentication entry is required.

The scan-only 200-line PLAN_TASK threshold does not change toolkit `review`.
Telemetry span scoping, test HOME isolation, npm installation and upstream
Action/site changes do not add toolkit execution paths. No second diagram model
pass, custom scheduler or cache layer is introduced. Qualification tracker
[#304](https://github.com/xeonvs/open-code-review-toolkit/issues/304) retains the
reviewed evidence; #302 owns the consumer fixes. Configured-model acceptance is
recorded in the own-tool review and accepted diagram of PR #303.

### OCR 1.13.8 — toolkit 0.14.8 qualification

Verified official Linux amd64 and Darwin arm64 assets pass the current contract
suite. New `side=old|new` selectors on `file_read`, `file_find` and `code_search`
read immutable base/head objects, default to head, and retain side-relative
renamed/deleted paths. Actual call/result identities, invalid selectors, a
different checked-out target, staged/unstaged/untracked files and unchanged
checkout state are checked. The 1.13.7 readback epoch is frozen without rewriting
published evidence; fresh probes start at 1.13.8.

Actual toolkit consumers preserve both diagram variants, grouping, federation,
partial gitlinks and native concurrency. The removed `--tools` option is not
consumed. Copilot/plugin, ACP, viewer, MiniMax suggestions and upstream Action/site
changes do not add toolkit execution paths or change model defaults. Native auth
resolution and store/refresh ownership are unchanged in the adjacent source diff.

Protocol-aware toolkit normalization and the real Linux native TLS client agree
on query-free roots, explicit terminal paths and custom prefixes. An actual
Responses request silently lost its query; query preservation is therefore not
a qualified native capability. Valid query syntax remains the parser's concern,
while preflight/review stop unsupported native routing before inference. The
[upstream correction proposal](https://github.com/alibaba/open-code-review/issues/1916)
covers parsed URL components and SDK query options without gateway-specific keys.
Toolkit-owned metadata queries remain supported. Configured-model acceptance is
a separate release gate; deterministic peers establish protocol behavior only.

Hosted exact-tag baseline run 43215747102 created canonical qualification tracker
[#308](https://github.com/xeonvs/open-code-review-toolkit/issues/308). Final
current-contract hosted qualification is reconciled with feature delivery.

### OCR 1.13.9–1.13.10 — toolkit 0.15.0 qualification

Official Linux amd64 and Darwin arm64 assets pass the current controlled-peer
contracts. OCR 1.13.9 adds `coverage.excluded`: reasons and unique item identities
remain separate from selected files and their completed/reused/failed/waived
partition. Exclusions have no source fingerprint and do not turn a complete
selected review into a partial native result.

Request-scoped tool declarations preserve normal evidence, diagram and federation
calls. An undeclared tool is rejected; a registered read absent from the restricted
grace declaration must not execute or complete the task. Later review rounds
retain the consumed capabilities. The existing MCP SDK and local native auth
ownership are unchanged in the adjacent source changes. Actual controlled peers
exercise both diagram variants, grouping, federation, concurrency and gitlinks.

OCR 1.13.10 adds native workspace, default-HEAD and resume conveniences. Toolkit
review continues to resolve explicit immutable base/head before evidence;
caller-selected `--repo` and `--resume` are rejected. No workspace review or
resume ownership is exposed. Evidence through 1.13.8 remains frozen readback;
fresh probes start at 1.13.9. Historical evidence bytes are unchanged.

Canonical Actions trackers are [#318](https://github.com/xeonvs/open-code-review-toolkit/issues/318)
and [#319](https://github.com/xeonvs/open-code-review-toolkit/issues/319). Baseline
hosted qualification created both; current-contract hosted reconciliation remains
part of feature delivery. The weekly discovery schedule is unchanged.

## Promotion and rollback

Preparation validates all generated destinations before writing. Existing evidence
or changelog fragments must contain identical bytes; different content, symlinks
and non-regular destinations are rejected before checkout changes. New generated
files are created exclusively before mutable pins are updated. This protects
existing work without claiming a transaction across files or isolation from
another process controlled by the same operator.

Before applying a promotion patch, the maintainer records the adjacent-tag integration inventory, including for `automatic-safe` candidates. Reclassify material wrapper changes before promotion.

Promotion changes `recommended_version`, advances `monitoring_floor`, adds the tested release and evidence, and updates runtime qualification pins together. The GitLab example retains its compatible published toolkit/OCR pair until the release PR advances the toolkit version, OCR version and asset checksum together; qualification alone cannot make an older installed wheel accept the new OCR binary. Human-qualified candidates must record the compatibility conclusion and release-note impact; an automatic-safe candidate may also record a reviewed conclusion when it is delivered with a human-reviewed chain instead of using the generic machine conclusion. Conclusions may name only versions present in that promotion. A reviewed promotion may cross only one adjacent semantic-version boundary at a time: the next patch, the next minor at `.0`, or the next major at `.0.0`; minor and major transitions always require an explicit human conclusion. Automatic-safe preparation remains limited to adjacent patches in the already-tested major/minor line and retains the same protected review boundary even though the patch itself is mechanical.

Rollback selects a previously tested manifest entry, restores its runtime and executable-example pins, and travels through the same release-required path. Do not delete historical evidence: it explains the prior support decision and lets future qualification distinguish a rollback from an unseen release.
