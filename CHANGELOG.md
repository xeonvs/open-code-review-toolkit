## 0.20.0 - 2026-12-27

### 🚀 Features

- Group repeated review warnings and preserve their counts in the updated telemetry collector. Budget-limited summaries retain independently admitted unfinished-file diagnostics after publication filtering and list additional files in a bounded expandable section. ([#477](https://github.com/xeonvs/open-code-review-toolkit/issues/477))
- Improve responsive telemetry reports with reaction and stage charts, clearer weekly labels, and comparable spend views that work offline.
  Compare full input prices with reported cache charges on the same reviews, including read and write coverage and any extra cost. ([#479](https://github.com/xeonvs/open-code-review-toolkit/issues/479))
- Record verified Toolkit and OCR versions and input sizes in review telemetry, and compare token use for a common workload within each model. ([#480](https://github.com/xeonvs/open-code-review-toolkit/issues/480))
- Local and GitLab reviews now read `OCR_MAX_TOKENS_BUDGET` and `OCR_MAX_TOOLS` directly. After upgrading, check inherited values with `ocr-ci local commit HEAD --preview` before running a review. Explicit flags still win, including zero. The updated GitLab example rejects empty limits where older templates substituted zero.

  Long local and GitLab reviews now show file counts as OCR records completions, native reuse and failures. With `--reuse`, the counts cover the current OCR selection. Analysis may still be running after all selected files finish.

  Local ChatGPT reviews now warn when the account binding changes before history is saved. With OCR 1.15.0 through 1.15.3, a token refresh can still invalidate history. The completed report remains available.

  GitLab MR jobs can opt into experimental file reuse with `ocr-ci review --reuse` and same-job `post`. Only independent clean files from a verified parent job can be skipped. If DLP withholds an attributable finding, unrelated files can still qualify. Narrowed reviews retain partial coverage and block approval. See the GitLab guide for trusted configuration and artifact requirements.

  Local `--reuse` can recognize the same installed Toolkit and dependencies after a virtual environment moves. Check `--reuse --preview` before paying for another full review. ([#483](https://github.com/xeonvs/open-code-review-toolkit/issues/483))
- After HTTP 404 failures, review logs help distinguish model ID checks from endpoint and access checks. With `OCR_LLM_VALIDATE_MODEL=true` or `auto`, review can query the provider catalog once. The default remains `false` and sends no catalog request. ([#487](https://github.com/xeonvs/open-code-review-toolkit/issues/487))

### 🐛 Bug Fixes

- Mark local review complete when OCR completed all selected files, with selection exclusions shown separately. Local JSON previews include path-free exclusion counts by reason. ([#481](https://github.com/xeonvs/open-code-review-toolkit/issues/481))
- Recognize elapsed intervals alongside typed measurements during publication DLP. The same check applies across network benchmarks and other structured measurement output.

  Skip local history and checkpoint updates with a warning if the OCR account binding changes during review or cannot be verified before saving.

  Keep eligible file completions outside a narrower local review range so a later wider review can skip unchanged work. Explain why a ChatGPT credential refresh can prevent saving history.

  Recheck files with earlier findings when local `--reuse` cannot restore them with proof. The first review after upgrading from the old file history runs fresh.

  Preserve previous GitLab findings and report partial coverage when directly posting a native result with reused work outside CI.

  Keep published GitLab findings when a repeat review misses them. Avoid duplicate inline comments when GitLab moves the same discussion to an unchanged file after a push.

  Keep unresolved findings with ordinary replies out of automatic approval and clean telemetry counts. Match inline retries after recovering a missing line. Handle incomplete GitLab pipeline listings and interrupted history transfers.

  Keep files with open GitLab findings out of the next reuse inventory even if a full retry misses them. Withhold the inventory when a current open finding has no GitLab file position.

  Keep verified review findings when the external MCP deadline expires. Report degraded context and disable automatic GitLab approval without retrying the model.

  Honor Retry-After on HTTP 429 and 503 when deleting an MCP session. Retry at most once within the original deadline and require confirmation before publishing findings.

  Close MCP sessions in parallel and discard unread relay output during shutdown so slow peers do not delay cleanup of other sessions. ([#483](https://github.com/xeonvs/open-code-review-toolkit/issues/483))
- GitLab jobs using `OCR_ANALYSIS=label` now retain provider failure guidance in `ocr-ci post` with or without a matching label. Analysis recovery keeps the reason out of merge request notes. ([#486](https://github.com/xeonvs/open-code-review-toolkit/issues/486))

### 🛠 Maintenance

- Refresh compatible Python dependencies and pin uv 0.13.17 across CI and local dependency auditing. ([#483](https://github.com/xeonvs/open-code-review-toolkit/issues/483))
- Qualify Open Code Review 1.15.2 and 1.15.3. We recommend 1.15.3 for its session tracking fixes. The minimum remains 1.15.0. ([#485](https://github.com/xeonvs/open-code-review-toolkit/issues/485))

### 📖 Documentation

- Explain how to report test counts near credential names without creating an ambiguous assignment. Existing DLP checks still apply. ([#478](https://github.com/xeonvs/open-code-review-toolkit/issues/478))
- Clarify that each OCR file read takes one exact repository-relative path. Verified missing-file diagnostics suggest separate calls when multiple files were intended. ([#482](https://github.com/xeonvs/open-code-review-toolkit/issues/482))
- Get a second opinion on agent-written code with the new guide to choosing a reviewer, checking coverage and turning a finding into a regression test.

  The contributor guide and GitHub templates explain when AI agents may post issues and PRs and how to distinguish agent checks from human verification. ([#483](https://github.com/xeonvs/open-code-review-toolkit/issues/483))
- Compare review models using the Toolkit maintainer’s experiment and a local procedure for testing against known defects.
  See how provider rates affected the estimated cost of six reviews with reported cache reads. ([#484](https://github.com/xeonvs/open-code-review-toolkit/issues/484))


## 0.19.1 - 2026-12-23

### 🚀 Features

- GitLab reviews now check every 60 seconds whether they can still be published. Set `OCR_REVIEW_FRESHNESS_SECONDS` to change the interval or use zero to disable polling. Exit 77 allows an optional GitLab retry when only the target head moved before publication. Logs and offline telemetry report stopped and refused work with token totals when available. ([#471](https://github.com/xeonvs/open-code-review-toolkit/issues/471))
- `ocr-ci telemetry` distinguishes partly confirmed findings from disputed findings and shows fully confirmed, at least partly confirmed and disputed shares overall and by category and severity. Older snapshots still load. Keep a private copy before updating if you need to reopen the snapshot with Toolkit 0.19.0. ([#472](https://github.com/xeonvs/open-code-review-toolkit/issues/472))

### 🛠 Maintenance

- Recommend checksum-verified Open Code Review 1.15.1. Open Code Review 1.15.0 remains supported. ([#473](https://github.com/xeonvs/open-code-review-toolkit/issues/473))


## 0.19.0 - 2026-12-23

### 🚀 Features

- The telemetry report shows daily spend and the average, median and 90th percentile cost of priced reviews. Check the number of unpriced results alongside these estimates. Named reports also list the most expensive reviews. ([#464](https://github.com/xeonvs/open-code-review-toolkit/issues/464))
- Telemetry now groups manually assessed false positives by MR and distinguishes severity, missing feedback and canceled jobs. Collection batches empty reaction checks. Use `ocr-ci telemetry collect --update --quiet-after 14` to skip optional refreshes for older closed or merged changes. Omit the option to refresh late feedback. ([#465](https://github.com/xeonvs/open-code-review-toolkit/issues/465))
- Inspect review scope and workflow changes before acting on findings.

  - Added `ocr-ci local range main HEAD --reuse --preview` and `--preview=json` to estimate fresh work without calling the model. The resulting review reports how much work was actually reused.
  - Added `ci.action` evidence to compare changed external GitHub Actions references with other workflows in the same revision.

  ([#467](https://github.com/xeonvs/open-code-review-toolkit/issues/467))

### 🐛 Bug Fixes

- GitLab review summaries retain separate cache read and write counts for telemetry. The report applies their respective rates and excludes results with missing required rates from estimated spend. ([#464](https://github.com/xeonvs/open-code-review-toolkit/issues/464))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.15.0 after qualifying 1.14.17 through 1.15.0. ([#463](https://github.com/xeonvs/open-code-review-toolkit/issues/463))

### Removals

- Toolkit 0.19.0 raises the minimum Open Code Review version from 1.14.12 to 1.15.0. Local and GitLab reviews reject all 1.14.x binaries, including runs without Analysis. Upgrade the Toolkit wheel and OCR binary together before running preflight. ([#463](https://github.com/xeonvs/open-code-review-toolkit/issues/463))


## 0.18.4 - 2026-12-20

### 🚀 Features

- Changed the default `OCR_MAX_POST_COMMENTS` from 50 to 100 individual findings per GitLab review in draft and direct mode. Set it to `50` to retain the previous limit. The maximum remains 200. ([#455](https://github.com/xeonvs/open-code-review-toolkit/issues/455))

### 🐛 Bug Fixes

- Local reviews explain when requested work cannot be delivered.

  - `--reuse` now accepts up to 512 files including exclusions. When file history cannot be prepared, the command exits 2 before model work and explains why. For an intentional full review with an external Rules copy, keep `--rule` and omit `--reuse`. A cold start can still review the full selection.
  - With `--analysis --plan`, OCR can now submit a partial report during its restricted final round after reaching a soft limit.
  - Local `--debug-dir` saves progress during execution and separates Review coverage, Analysis submission and plan delivery. A local relay refusal no longer appears as a confirmed provider refusal.
  - Failed Analysis now preserves safe stop and error codes in the private JSON under `toolkit_analysis.diagnostics`. The console and Markdown distinguish a missing report at the budget threshold from a confirmed budget stop.

  ([#455](https://github.com/xeonvs/open-code-review-toolkit/issues/455))

### 🛠 Maintenance

- The recommended Open Code Review version moves from 1.14.15 to 1.14.16. Grouping now uses relationships between files and evidence from the diff, which can change model usage. The minimum stays at 1.14.12. ([#455](https://github.com/xeonvs/open-code-review-toolkit/issues/455))


## 0.18.3 - 2026-12-19

### 🚀 Features

- `ocr-ci post` now logs elapsed time and GitLab request counts by stage, plus command-wide GET retry counts and backoff time, on successful and failed runs. ([#444](https://github.com/xeonvs/open-code-review-toolkit/issues/444))
- Show the GitLab review as complete for selected text when verified binary files are the only exclusions, and show exclusion counts by reason in Technical details. Binary files still count as unreviewed for coverage and automatic approval. ([#445](https://github.com/xeonvs/open-code-review-toolkit/issues/445))
- Explain other automatic approval blockers in GitLab Technical details while preserving the original policy and primary reason order. Group finding and exclusion causes and distinguish valid blocking findings from malformed metadata in the secondary explanation. ([#446](https://github.com/xeonvs/open-code-review-toolkit/issues/446))
- A failed file read alone no longer blocks automatic approval when a qualified OCR executable proves a missing file or a request beyond the last line. GitLab automatic approval still requires every other approval check to pass. Review and post must use the same toolkit version for the new ordinary receipt. ([#447](https://github.com/xeonvs/open-code-review-toolkit/issues/447))
- Render the GitLab reviewer guide, security focus, and finding navigation in English or Russian according to `OCR_REVIEW_LANGUAGE`, with English as the fallback. ([#448](https://github.com/xeonvs/open-code-review-toolkit/issues/448))
- Telemetry reports show primary approval refusal reasons, distinguish runner queue from the rest of pre-start wait, support dated model assumptions, and can collect numeric toolkit timings from verified GitLab job traces on request. ([#449](https://github.com/xeonvs/open-code-review-toolkit/issues/449))

### 🐛 Bug Fixes

- Analysis retains independent findings when it omits plan quotes. A shared technical token can survive when another selected and completed file proves it at the reviewed Git head. Local and GitLab reports explain report edits and withholding separately from execution status and token usage.
  Local JSON also records the effective Analysis token limit. ([#441](https://github.com/xeonvs/open-code-review-toolkit/issues/441))
- GitLab metadata, CI and discussion reads now close failed HTTP responses immediately while preserving the original request error. ([#442](https://github.com/xeonvs/open-code-review-toolkit/issues/442))
- Reduce the first evidence MCP call’s validation time by taking one environment secret snapshot per populated evidence or context store read. ([#443](https://github.com/xeonvs/open-code-review-toolkit/issues/443))
- Run local Analysis with reuse or changed submodule pointers in verified linked Git worktrees. Explain when isolation fails and when omitting reuse is a valid alternative.
  Plain local Analysis also works when the host injects supported HTTPS credential and HTTP settings through Git's indexed environment. ([#450](https://github.com/xeonvs/open-code-review-toolkit/issues/450))
- With eligible `--reuse`, keep independent file completions when publication loss is confined to findings in known review groups. Explain history eligibility and distinguish actual selection changes from finding carry and checkpoint decisions. ([#451](https://github.com/xeonvs/open-code-review-toolkit/issues/451))
- Reduce false phone detections in published findings and DLP audit replay for ISO dates next to short counts, dated dependency versions, byte constants, loopback URL templates and IPv4 ports next to escaped punctuation or closing tags. Contact numbers and ambiguous numeric link fragments remain protected. ([#452](https://github.com/xeonvs/open-code-review-toolkit/issues/452))

### 🛠 Maintenance

- Refresh 34 locked Python dependencies, including MCP 2.4.0, httpx2 2.18.1, cryptography 51.0.1, sse-starlette 4.0.1 and Starlette 1.11.2. The supported Python range and public installation requirements stay unchanged. ([#442](https://github.com/xeonvs/open-code-review-toolkit/issues/442))


## 0.18.2 - 2026-12-17

### 🚀 Features

- Analysis remains opt-in and keeps the primary review budget independent.

  - Changed the default for `OCR_ANALYSIS_MAX_TOKENS_BUDGET` from unlimited to 100,000 tokens. Set `0` for unlimited explicit Analysis. Local `auto` and GitLab `label` accept the new default and reject zero.
  - Raised the `--plan` limit from 128,000 bytes, 64,000 characters and 2,048 lines to 512,000 UTF-8 bytes and 8,192 lines. The provider receives the complete admitted plan on each Analysis request.

  ([#428](https://github.com/xeonvs/open-code-review-toolkit/issues/428))
- Private `ocr-ci dlp-audit scan` reports now distinguish ordinary mentions of common MCP field names from field references and strict matches, including decoded links. The simulation uses the same packaged vocabulary as publication DLP and does not change the verdict of a completed scan. It shares the scan time limits. Markdown follows `OCR_REVIEW_LANGUAGE` in English and Russian. ([#429](https://github.com/xeonvs/open-code-review-toolkit/issues/429))
- Explore GitLab review impact, feedback, findings and bot operations in four offline views.

  - Compare delivery and costs, follow applied suggestions and inspect separate Analysis outcomes.
  - Check a private sample of reviews with and without findings. The report supports English, Russian and a printable summary.
  - `ocr-ci telemetry report` and `ocr-ci --help` start faster by skipping review engine and MCP initialization.

  ([#430](https://github.com/xeonvs/open-code-review-toolkit/issues/430))
- Local reviews and supported Linux GitLab Runner jobs now show progress by default. Long waits include elapsed time and available evidence call counts every 30 seconds. Set `OCR_REVIEW_PROGRESS=false` to silence progress. ([#431](https://github.com/xeonvs/open-code-review-toolkit/issues/431))
- Draft reviews explain when GitLab omits, collapses or limits a changed file or marks it deleted. The job groups missing paths in one message and telemetry preserves the reason counts. ([#434](https://github.com/xeonvs/open-code-review-toolkit/issues/434))

### 🐛 Bug Fixes

- Keep unrelated review comments when a common word such as `version` also names an MCP input field. Explicit field references, returned tool data and independently registered secrets remain protected. ([#427](https://github.com/xeonvs/open-code-review-toolkit/issues/427))
- GitLab posting discards empty comments and standalone placeholders before counting findings or applying the posting limit. The summary warns about discarded comments, preserves earlier findings and blocks automatic approval. ([#432](https://github.com/xeonvs/open-code-review-toolkit/issues/432))
- The GitLab notice about comments omitted by the posting limit now has a single localized heading. ([#433](https://github.com/xeonvs/open-code-review-toolkit/issues/433))

### 🛠 Maintenance

- Reduce repeated Review input with shorter evidence tool descriptions, direct reads of known record IDs and compact UTF-8 for printable text in `context_get` results. ([#428](https://github.com/xeonvs/open-code-review-toolkit/issues/428))
- Recommend Open Code Review 1.14.15, which honors line numbers sent as integer strings in Review and Analysis. The minimum remains 1.14.12. ([#435](https://github.com/xeonvs/open-code-review-toolkit/issues/435))


## 0.18.1 - 2026-12-16

### 🐛 Bug Fixes

- Start the built-in evidence server before loading review data, check its real handshake before model dispatch and report safe startup causes and timings when diagnosing exit 76. ([#422](https://github.com/xeonvs/open-code-review-toolkit/issues/422))

### 🛠 Maintenance

- Recommend checksum-verified OCR 1.14.14 for the updated toolkit and retain the OCR 1.14.12 minimum. ([#423](https://github.com/xeonvs/open-code-review-toolkit/issues/423))

### 🧩 Rules

- OCR 1.14.14 adds `.tera` templates to its built-in review allowlist and checks Tera escaping rules. ([#423](https://github.com/xeonvs/open-code-review-toolkit/issues/423))


## 0.18.0 - 2026-12-14

### 🚀 Features

- Review local changes with a private report in `~/.ocr-toolkit/reports/`.

  - **Added** `ocr-ci local workspace` to review tracked edits before committing. Repeat `--include-untracked PATH` to include specific new files.
  - **Added** `ocr-ci local commit REV` and `ocr-ci local range BASE HEAD`. Add `--reuse` from the first review to resume eligible work.
  - **Added** local `--analysis=advice` and `--analysis=auto`. Auto requires a positive Analysis budget and preserves requested reuse.
  - **Added** `--analysis --plan FILE` to compare the change with a Markdown plan using API authentication. Each new OCR release must pass the plan isolation checks before qualification. The configured provider receives the admitted plan during Analysis.
  - **Added** one-shot GitLab Analysis with `OCR_ANALYSIS=label`. Set a positive `OCR_ANALYSIS_MAX_TOKENS_BUDGET`, serialize review jobs per MR and use `post --include-analysis` in the same job. A verified attempt prevents automatic repeat spending.
  - **Changed** GitLab Analysis publication for both triggers. The summary links to a separate collapsible report per SHA. The same SHA updates its existing note. Russian and English catalogs supply Analysis labels and diagnostics.

  ([#415](https://github.com/xeonvs/open-code-review-toolkit/issues/415))

### 🐛 Bug Fixes

- Review and Analysis now preserve the evidence boundary and explain failed local runs.

  - **Fixed** requested Behavior/Impact Analysis for GitLab reviews, local reviews with `--reuse` and changed submodule pointers. Explicit Analysis runs a full primary review and can seed later reuse.
  - **Fixed** text admission when Git cannot read an applicable `.gitattributes` file or its tree. Workspace also stops if local attribute overrides appear inside a private snapshot.
  - **Fixed** missing local diagnostics when OCR fails with Analysis enabled. The console and private report distinguish a confirmed primary token budget stop from provider failures without exposing raw output.
  - **Fixed** missing explanations for partial and failed Analysis. The console, local report and separate GitLab note show recognized stop reasons and distinguish a rejected report from a missing submission when OCR provides that information.

  ([#415](https://github.com/xeonvs/open-code-review-toolkit/issues/415))

### 🛠 Maintenance

- Recommend Open Code Review 1.14.13 after verifying plan isolation, workspace review and reuse. OCR 1.14.12 remains supported. ([#416](https://github.com/xeonvs/open-code-review-toolkit/issues/416))

### Removals

- **Removed** support for OCR 1.14.0 through 1.14.11. Upgrade local and GitLab installations to OCR 1.14.12 or a later qualified patch before using Toolkit 0.18.0, even when Analysis is disabled.

  **Removed** the deprecated `--continue-local` and `--incremental` switches. Replace either with `--reuse` in local commit and range reviews, including existing `ocr-ci review --local` scripts. ([#415](https://github.com/xeonvs/open-code-review-toolkit/issues/415))


## 0.17.1 - 2026-12-13

### 🐛 Bug Fixes

- GitLab reviews now keep selected text files reviewable when a merge request also changes binary files. Binary exclusions remain visible in coverage, and binary manifests, nested includes and source excerpts no longer supply review context. ([#412](https://github.com/xeonvs/open-code-review-toolkit/issues/412))

### 🛠 Maintenance

- Recommend Open Code Review 1.14.12 with updated Go and x/net dependencies. Local review continues to require a commit or commit range. ([#414](https://github.com/xeonvs/open-code-review-toolkit/issues/414))


## 0.17.0 - 2026-12-11

### 🚀 Features

- Use `ocr-ci review --local --reuse` to review changed or unfinished files, carry proven groups and see the original review run for unchanged files skipped using verified file identity. Both previous local flags now select this behavior. Both `--continue-local` and `--incremental` can skip unchanged files on a later commit and omit earlier findings lacking carry proof. Omit the flag for a full review. ([#405](https://github.com/xeonvs/open-code-review-toolkit/issues/405))
- Show selected coverage beside an incomplete GitLab review outcome. Offline GitLab reports count findings retained in prior discussions or verified fallback notes separately from newly posted findings and reviewer suppression. ([#406](https://github.com/xeonvs/open-code-review-toolkit/issues/406))
- Diagnose unconfirmed evidence use with closed MCP startup, registration and handshake facts. GitLab CI can opt into selective retry for exit code 76 using the nested retry configuration in the GitLab guide. ([#408](https://github.com/xeonvs/open-code-review-toolkit/issues/408))

### 🐛 Bug Fixes

- Use fact content before commit-derived IDs when selecting bounded repository and target dependency evidence. Alternate candidates from base and head within their existing shared limits. ([#404](https://github.com/xeonvs/open-code-review-toolkit/issues/404))
- Resolve draft inline positions against the reviewed GitLab diff version. In draft mode, confirm published findings in the merge request before counting them or replacing the previous review. Confirmed absence of an inline finding triggers fallback once. A missing fallback note stops posting. Inconclusive readback preserves the previous review. ([#407](https://github.com/xeonvs/open-code-review-toolkit/issues/407))

### 📖 Documentation

- Explain how native preview line counts and merging the target affect proven finding carry, local file skips and review of only the latest commits. ([#403](https://github.com/xeonvs/open-code-review-toolkit/issues/403))

### Deprecations

- Migrate scripts from `--continue-local` and `--incremental` to `--reuse`. Both aliases are scheduled for removal in the next release. ([#405](https://github.com/xeonvs/open-code-review-toolkit/issues/405))


## 0.16.5 - 2026-12-10

### 🐛 Bug Fixes

- The toolkit keeps the original open GitLab discussion when a receipt-bound review verifies an exact repeat after a push. Different findings, severities and suggestions remain eligible for posting. Findings from older discussions without exact-match metadata can produce a new discussion. ([#385](https://github.com/xeonvs/open-code-review-toolkit/issues/385))
- GitLab posts a setup note when the protected branch supplying review policy lacks the configured Rules file. The job still reports failure and preserves earlier review discussions. ([#397](https://github.com/xeonvs/open-code-review-toolkit/issues/397))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.14.11 after qualifying 1.14.11. ([#399](https://github.com/xeonvs/open-code-review-toolkit/issues/399))


## 0.16.4 - 2026-12-09

### 🐛 Bug Fixes

- Keep review receipts valid when reserved provider-private fields are removed without a DLP redaction, and fail closed when that cleanup invalidates the review proof. ([#382](https://github.com/xeonvs/open-code-review-toolkit/issues/382))
- GitLab posts an exact duplicate finding only once per review, leaving room under `OCR_MAX_POST_COMMENTS` for other findings, including distinct findings on the same line. ([#385](https://github.com/xeonvs/open-code-review-toolkit/issues/385))
- Local incremental review explains why an unbound checkout runs a full review without saving a baseline, and how to enable reuse from a branch or detached worktree. On macOS, recovery uses the installed OCR path with an OS-enforced launch requirement, preserving the host firewall rule across reviews. Hosts that cannot confirm enforcement stop before launching OCR for recovery. ([#390](https://github.com/xeonvs/open-code-review-toolkit/issues/390))
- Stream large immutable range patches before evidence collection and reuse redaction snapshots within each evidence operation. ([#392](https://github.com/xeonvs/open-code-review-toolkit/issues/392))

### 🛠 Maintenance

- Maintainers can request a short-lived GitLab retest bundle for protected `dev` with the `dev_retest` option in Build artifacts. The bundle includes hash-locked installation inputs and the source commit. ([#388](https://github.com/xeonvs/open-code-review-toolkit/issues/388))
- Target checksum-verified Open Code Review 1.14.10 after qualifying 1.14.10. ([#393](https://github.com/xeonvs/open-code-review-toolkit/issues/393))

### Contributors

- Thanks to @zulufoxtrot for reproducing the GitLab review receipt failure and fixing the handling of reserved provider-private fields in [PR #383](https://github.com/xeonvs/open-code-review-toolkit/pull/383). ([#383](https://github.com/xeonvs/open-code-review-toolkit/issues/383))


## 0.16.3 - 2026-12-04

### 🚀 Features

- After a provider failure during a full-selection local incremental review, keep independently verified groups in a private checkpoint for a matching retry. If a narrowed retry fails again, it keeps the original checkpoint. ([#375](https://github.com/xeonvs/open-code-review-toolkit/issues/375))

### 🐛 Bug Fixes

- Local incremental reviews can reuse groups independent of the diagram on a file-only follow-up, including on the same commit and when the background is clipped. ([#373](https://github.com/xeonvs/open-code-review-toolkit/issues/373))
- Inspect larger native traces when qualifying incremental review groups. Report trace limits, unavailable traces and invalid sessions separately with value-free trace counters. ([#374](https://github.com/xeonvs/open-code-review-toolkit/issues/374))
- Identify spending-limit HTTP 429s in private local review diagnostics when OCR retains the provider error, and show a verified reset timestamp in UTC when available. The native provider SDK continues to own in-run retries. ([#375](https://github.com/xeonvs/open-code-review-toolkit/issues/375))
- Preserve GitLab review coverage checks when a checksum-qualified OCR executable omits tracked Git-ignored paths from its result manifest. Keep Behavior/Impact Analysis Git reads local in partial clones. ([#376](https://github.com/xeonvs/open-code-review-toolkit/issues/376))
- Reuse eligible incremental review groups after OCR reports the search mode for a verified zero-match result. ([#377](https://github.com/xeonvs/open-code-review-toolkit/issues/377))

### 🛠 Maintenance

- Recommend checksum-verified Open Code Review 1.14.9 after Linux amd64 qualification of 1.14.7 through 1.14.9. On Apple Silicon, use the qualified 1.14.6 executable for local incremental review and continuation. ([#378](https://github.com/xeonvs/open-code-review-toolkit/issues/378))


## 0.16.2 - 2026-12-02

### 🐛 Bug Fixes

- Qualify bounded truncated reads, capped searches, PCRE and supported exclusion pathspecs for local incremental review. Reuse unchanged groups after verifying the native-visible result against immutable Git inputs. ([#368](https://github.com/xeonvs/open-code-review-toolkit/issues/368))
- Restore ordinary GitLab merge request reviews and posting on Runner checkouts with an external Git configuration include. Qualify the immutable diff using a private Git view that omits the external configuration and preserves tracked-file exclusion checks. ([#370](https://github.com/xeonvs/open-code-review-toolkit/issues/370))

### 🛠 Maintenance

- Start stable publication on protected main and verify historical rebuilds against the original source attestations before registry upload. Group scheduled minor and patch runtime dependency updates on dev. Skip advisory macOS jobs on internal documentation-only PRs and direct dev-to-main promotions. ([#364](https://github.com/xeonvs/open-code-review-toolkit/issues/364))


## 0.16.1 - 2026-12-01

### 🚀 Features

- `ocr-ci review --local --incremental` now shows how many groups qualified for reuse and counts why other groups need fresh review in the terminal and local report. ([#352](https://github.com/xeonvs/open-code-review-toolkit/issues/352))
- After independent Markdown or JSON edits, `ocr-ci review --local --incremental` can reuse unchanged groups. It verifies source reads and repeats supported searches, diff reads and built-in evidence queries before reusing a group. ([#353](https://github.com/xeonvs/open-code-review-toolkit/issues/353))

### 🐛 Bug Fixes

- Accept `GIT_EDITOR` and `GIT_SEQUENCE_EDITOR` in incremental local review qualification, and name any rejected Git setting in the fallback message. ([#351](https://github.com/xeonvs/open-code-review-toolkit/issues/351))
- Keep mixed GitLab and local reviews running when OCR reports tracked paths excluded by `.gitignore` alongside a changed submodule pointer. Only eligible files count as completed review work, and the repository summary still reports partial coverage. ([#355](https://github.com/xeonvs/open-code-review-toolkit/issues/355))
- Publication DLP keeps findings that quote supported ISO date ranges, dated local Markdown anchors and power-of-two size assignments. Phone numbers and sensitive material elsewhere in the finding still prevent publication. ([#358](https://github.com/xeonvs/open-code-review-toolkit/issues/358))

### 🛠 Maintenance

- Update the locked Hypothesis, Ruff, regex stubs, certifi, regex, httpx2, and httpcore2 versions from the reviewed Dependabot updates in PRs #346–349. ([#346](https://github.com/xeonvs/open-code-review-toolkit/issues/346))
- Recommend checksum-verified Open Code Review 1.14.6 for local and GitLab reviews. ([#355](https://github.com/xeonvs/open-code-review-toolkit/issues/355))
- Separate draft and ready pull-request checks and prepare protected `dev` intake, with reduced fork CI storage and release notification bound to the verified publication attempt. ([#356](https://github.com/xeonvs/open-code-review-toolkit/issues/356))

### Security

- Update the pinned GitHub Actions, including Scorecard's upstream security fixes. Require SHA-256 verification of the uv release archive in CI and use uv 0.13.10 for CI and the local dependency audit. [GHSA-vjvj-3m3f-fgmm](https://github.com/astral-sh/uv/security/advisories/GHSA-vjvj-3m3f-fgmm) ([#350](https://github.com/xeonvs/open-code-review-toolkit/issues/350))
- Pin the GitLab example’s official Python 3.12 slim image to a reviewed Docker Hub manifest digest. The example requires a `linux/amd64` runner for its OCR binary.

  - Require fresh, verified coverage before GitLab auto-approval and preserve earlier findings during incomplete reviews. Check external tool data before model delivery and review text before publication.
  - **Migration for federated installations** — For each tool in `OCR_MCP_SERVERS_JSON`, review and supply an operator-authored `description` and closed `input_schema`, then change the registry’s `version` from 2 to 3. Identity-only installations need no external registry.

  ([#356](https://github.com/xeonvs/open-code-review-toolkit/issues/356))

### Contributors

- Thanks to @ahmedpdf445-stack for [fixing incremental local review when Git editor settings are present](https://github.com/xeonvs/open-code-review-toolkit/pull/354). ([#354](https://github.com/xeonvs/open-code-review-toolkit/issues/354))


## 0.16.0 - 2026-11-30

### 🚀 Features

- Explore observed GitLab review outcomes in a bilingual offline report with an account activity calendar, sortable project comparisons, process distributions and interactive daily trends. ([#335](https://github.com/xeonvs/open-code-review-toolkit/issues/335))
- Local ChatGPT review reads the account registration under an absolute `OCR_HOME` when configured. Review configuration and generated native sessions use the toolkit's isolated runtime home. ([#336](https://github.com/xeonvs/open-code-review-toolkit/issues/336))
- Add opt-in local continuation that reuses admitted completed files from a matching partial review and sends the outstanding files to OCR.

  Temporary review files and the review lock live in each worktree's Git administrative directory. Projects can keep their own ignore rules without affecting review startup. ([#341](https://github.com/xeonvs/open-code-review-toolkit/issues/341))
- Add opt-in local incremental re-review for qualified Python fix rounds, with exact fresh-file selection and source-checked provenance for carried findings. ([#342](https://github.com/xeonvs/open-code-review-toolkit/issues/342))
- Show the provider's bounded retry delay for terminal HTTP 429 responses in operator diagnostics. ([#343](https://github.com/xeonvs/open-code-review-toolkit/issues/343))

### 🐛 Bug Fixes

- Resume an interrupted GitLab telemetry collection from completed merge requests. Transient transport errors and timeouts receive a bounded retry with a private-safe diagnostic.

  Use complete GitLab system actions when calculating reviewer assignment, readiness and thread resolution times in the report. ([#335](https://github.com/xeonvs/open-code-review-toolkit/issues/335))
- Keep literal-code lambda parameters in review excerpts while checking the call body for sensitive material. ([#337](https://github.com/xeonvs/open-code-review-toolkit/issues/337))
- Recognize complete IPv4 literals in HTTP URLs, Markdown and indented network configuration values during publication DLP. Review comments can quote documentation-only IPv4 examples. Explicit contact details still undergo phone detection. ([#338](https://github.com/xeonvs/open-code-review-toolkit/issues/338))
- Keep validated token counters in partial DLP publications so telemetry can account for observed usage. ([#339](https://github.com/xeonvs/open-code-review-toolkit/issues/339))
- Allow slow OCR binary downloads on GitLab runners and show curl retry diagnostics. ([#340](https://github.com/xeonvs/open-code-review-toolkit/issues/340))
- Keep GitLab review context available when its generated run identifier begins with a hyphen. ([#344](https://github.com/xeonvs/open-code-review-toolkit/issues/344))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.14.5 after qualifying 1.14.5. ([#336](https://github.com/xeonvs/open-code-review-toolkit/issues/336))


## 0.15.2 - 2026-11-28

### 🚀 Features

- Local and GitLab reviews can request a private Behavior/Impact report with `ocr-ci review --analysis`. Set `--analysis-max-tokens-budget` to give its additional model work a separate soft token budget. Zero is unlimited.

  Include impact analysis in private local Markdown and optionally in the GitLab summary with `ocr-ci post --include-analysis`. Keep reviews of previous source revisions visible. ([#328](https://github.com/xeonvs/open-code-review-toolkit/issues/328))
- Added local GitLab collection and offline reports with English or Russian HTML and language-independent aggregate JSON through `ocr-ci telemetry collect` and `ocr-ci telemetry report`, with private snapshots and optional anonymization.
  GitLab review summaries can record the selected model. Cost estimates distinguish that run's model from the current project setting used for older messages. ([#331](https://github.com/xeonvs/open-code-review-toolkit/issues/331))

### 🐛 Bug Fixes

- GitLab review publication preserves findings and private result fields that mention CI job names or paths from the repository's context policy. Protected content from other sources continues to be filtered. ([#324](https://github.com/xeonvs/open-code-review-toolkit/issues/324))
- GitLab review posting can retain completed findings when OCR exits with status 1 for an operationally partial review. The runner verifies the native manifest before publication DLP. If DLP removes the manifest, the filtered toolkit handoff must still prove the operational partial and current MR identity before posting the admitted findings. The job still reports failure and preserves previous findings. ([#325](https://github.com/xeonvs/open-code-review-toolkit/issues/325))
- OCR qualification records which sampled fixture paths the binary selects. Candidate issues report a closed phase and reason for incompatibility. Integrity and infrastructure failures keep the GitHub Actions run red. ([#329](https://github.com/xeonvs/open-code-review-toolkit/issues/329))

### 🛠 Maintenance

- Qualified eight stable OCR releases and recommend the checksum-verified 1.14.4 binary. Native code search now gives recovery guidance for invalid regular expressions and preserves binary matches. ([#330](https://github.com/xeonvs/open-code-review-toolkit/issues/330), [#332](https://github.com/xeonvs/open-code-review-toolkit/issues/332), [#333](https://github.com/xeonvs/open-code-review-toolkit/issues/333))

### 🧩 Rules

- The recommended OCR line adds Move, SQL, Dhall and Ruby rules, selects TypeScript module, CUDA and HIP sources, and excludes Cargo test and benchmark paths by default. BOM-prefixed Objective-C sources use the native Objective-C rule. ([#328](https://github.com/xeonvs/open-code-review-toolkit/issues/328))
- Default OCR selection now excludes common C and C++ test and benchmark paths, including GoogleTest and Google Benchmark filename conventions. ([#333](https://github.com/xeonvs/open-code-review-toolkit/issues/333))

### Removals

- Toolkit 0.15.2 preflight requires a tested patch on the OCR 1.14 line. Upgrade the wheel and checksum-verified OCR binary together when migrating from 0.15.1. ([#330](https://github.com/xeonvs/open-code-review-toolkit/issues/330))


## 0.15.1 - 2026-11-16

### 🐛 Bug Fixes

- Distinguish missing OCR telemetry from zero reported evidence use, expose safe result and summary-action facts in CI, and preserve rejection cleanup when diagnostic output fails. ([#321](https://github.com/xeonvs/open-code-review-toolkit/issues/321))


## 0.15.0 - 2026-11-16

### 🚀 Features

- Collect bounded static .NET project, shared-build, central-package, NuGet lock and SDK evidence through the existing immutable Git/MCP pipeline, including inline SDK versions, documented SDK JSON comments and NuGet central-transitive scopes. Preserve conditions and partial evaluation, case-safe central declaration links and project-scoped ASP.NET Core signals without running MSBuild or inferring a runtime from the target framework. ([#312](https://github.com/xeonvs/open-code-review-toolkit/issues/312))

### 🐛 Bug Fixes

- Replace ineffective concurrency-variable recommendations with the supported native `--concurrency N` option after `ocr-ci review ... --`, preserving the OCR default and independent completion-token controls. ([#311](https://github.com/xeonvs/open-code-review-toolkit/issues/311))
- Use one Dockerfile/Containerfile naming grammar across change categorization, immutable acquisition and image parsing, including named prefixes and variants. ([#313](https://github.com/xeonvs/open-code-review-toolkit/issues/313))
- Recognize complete decimals, grouped fractional amounts, independent fractions and dotted calendar dates/datetimes without inventing phone numbers. Preserve contact-key assignments across closed selectors without borrowing intent from unrelated comparisons, and check adjacent sensitive material independently. Qualify parser supplements and extend structural fuzzing and authenticated corpus replay. ([#314](https://github.com/xeonvs/open-code-review-toolkit/issues/314))
- Review changes beyond 256 modified files with an adaptive, atomic evidence budget. Optional records and composed deltas share remaining bytes without consuming invocation reserves or creating false completeness. Mandatory snapshot hard-limit failures stop before model execution and provide an identity-bound, content-free diagnostic while preserving previous review comments. ([#315](https://github.com/xeonvs/open-code-review-toolkit/issues/315))
- Consolidate local diagnostics under the bounded `--debug-dir` bundle: preserve evidence, Rules and action inputs before cleanup, retain early budget facts, and keep successful output on ordinary admission. Replace `--preserve-private-artifacts` with explicit local `--debug-dir PATH` and remove the duplicate DLP sidecar; ephemeral inputs and isolated native HOME require verified cleanup before ordinary admission, and authentication/configuration stores are not copied into debug artifacts. ([#317](https://github.com/xeonvs/open-code-review-toolkit/issues/317))
- Reject caller-selected native repository and resume state in every review mode, preserving the toolkit's immutable repository/range and current execution ownership. ([#319](https://github.com/xeonvs/open-code-review-toolkit/issues/319))

### 🛠 Maintenance

- Refresh compatible runtime and development dependencies, including regex 2026.11.9, SSE-Starlette 3.7.0 and Hypothesis 6.170.15, and use uv 0.13.8 consistently in CI and the local dependency audit. ([#317](https://github.com/xeonvs/open-code-review-toolkit/issues/317))
- Target checksum-verified Open Code Review 1.13.10 after qualifying 1.13.9 through 1.13.10. ([#319](https://github.com/xeonvs/open-code-review-toolkit/issues/319))

### 📖 Documentation

- Document an opt-in exact `no-ai-review` merge-request label rule, pipeline-time evaluation, unchanged manual readiness and the implications for prior reviews, approvals and merge policy. Automatic review remains enabled in the distributed example. ([#316](https://github.com/xeonvs/open-code-review-toolkit/issues/316))

### Security

- Bound expanded XML tree storage and constructed .NET fact identities/payloads before collector retention. A non-expanding XML prepass checks attribute, depth and element limits before namespace fanout, while preserving namespace and entity rejection. Exhausted sources remain explicitly incomplete and cannot establish central-version uniqueness or framework absence. ([#317](https://github.com/xeonvs/open-code-review-toolkit/issues/317))


## 0.14.8 - 2026-11-12

### 🚀 Features

- Use immutable base/head reads through native `file_read`, `file_find` and `code_search` with qualified OCR 1.13.8, preserving side-relative renamed/deleted paths and dirty worktrees. ([#308](https://github.com/xeonvs/open-code-review-toolkit/issues/308))

### 🐛 Bug Fixes

- Use one bounded, configurable User-Agent for GitLab API requests, including review publication. ([#306](https://github.com/xeonvs/open-code-review-toolkit/issues/306))
- Normalize LLM endpoints by the selected protocol, default pathless OpenAI roots to `/v1` with a notice, and require complete API settings during preflight even when metadata validation is disabled. Preserve explicit endpoint paths and gate inference URL queries against the qualified native client's capabilities instead of silently dropping parameters. ([#307](https://github.com/xeonvs/open-code-review-toolkit/issues/307))
- Make the manual GitLab readiness job independently install the same checksum-pinned OCR and toolkit as review; clarify protected-variable access, endpoint contracts, preflight limits and current tool-call budgets. ([#309](https://github.com/xeonvs/open-code-review-toolkit/issues/309))

### 🛠 Maintenance

- Recommend checksum-verified Open Code Review 1.13.8 and preserve the preceding qualification epoch as frozen readback. ([#308](https://github.com/xeonvs/open-code-review-toolkit/issues/308))


## 0.14.7 - 2026-11-10

### 🚀 Features

- Private local debug bundles now retain the toolkit MCP diagram definition and available native duration/token/cache metrics, with explicit provenance and incomplete-capture status. Definition snapshots do not claim provider acceptance, and missing metrics remain absent. ([#303](https://github.com/xeonvs/open-code-review-toolkit/issues/303))

### 🐛 Bug Fixes

- Optional diagrams now return safe canonical validation feedback and accept corrective submissions within the existing run budgets. A later invalid attempt preserves a valid candidate; conflicting valid candidates still omit the diagram. Provider-friendly schemas, a bounded bootstrap example and local-mode help make the output contract explicit without changing findings or review outcomes. ([#302](https://github.com/xeonvs/open-code-review-toolkit/issues/302))

### 🛠 Maintenance

- Advance recommended Open Code Review to checksum-verified 1.13.7, preserving qualified range, coverage, MCP, native authentication and request-control contracts. ([#304](https://github.com/xeonvs/open-code-review-toolkit/issues/304))

### 🧩 Rules

- Recommended OCR adds Clojure, ClojureScript, shared Clojure and EDN selection and built-in Rules, with qualified test and generated-output exclusions. ([#304](https://github.com/xeonvs/open-code-review-toolkit/issues/304))


## 0.14.6 - 2026-11-06

### 🐛 Bug Fixes

- Improve DLP admission and safe presentation without weakening contact or credential checks.

  - Preserve safe Markdown links, render HTML and comments visibly as inert text, and replace images with ordinary links; hidden and decoded material is checked independently.
  - Recognize repeated Markdown command spans by their original delimiter positions, while continuing to protect real email addresses inside code.
  - Apply the same prepared prose to local and GitLab findings and revalidate it on receipt readback. Literal source and optional diagrams retain their separate contracts.
  - Check complete structured finding text before presentation and keep warning provenance intact. Separately admitted findings cannot combine into remote images or leave code delimiters open across the report.
  - Bound unique hidden reference material and validate each distinct destination once, preventing repeated references from multiplying work.
  - Treat complete raw and encoded credential-reference carriers consistently, and reject absence claims when neighboring literals can participate in an unqualified computation.
  - Enforce complete prose structure limits before recursive admission or sanitization, and reject encoded leading-whitespace URL authorities.

  ([#297](https://github.com/xeonvs/open-code-review-toolkit/issues/297))
- Preserve an explicit boolean `stream: false` when the qualified OCR API clients
  send non-streaming requests to OpenAI Chat Completions, Responses or Anthropic
  gateways. Native provider-owned mandatory streaming remains unchanged. ([#298](https://github.com/xeonvs/open-code-review-toolkit/issues/298))

### 🛠 Maintenance

- Refresh compatible runtime and development dependencies, including Hypothesis
  6.170.14, Pydantic 2.14.3, AnyIO 4.16.0, Starlette 1.10.0, coverage 7.17.2 and
  Ruff 0.17.4. Use uv 0.13.7 consistently for locked CI installation and dependency
  audits, and update the SHA-pinned CodeQL Action to 4.39.3. Preserve the supported
  Python range and hash-locked binary-only runtime installation. ([#296](https://github.com/xeonvs/open-code-review-toolkit/issues/296))
- Target checksum-verified Open Code Review 1.13.6 after qualifying 1.13.6. ([#298](https://github.com/xeonvs/open-code-review-toolkit/issues/298))

### 🧩 Rules

- Extend the repository's self-review Rules to shared common helpers, preserving native system rules and explicit operator selection of relevant tests. ([#297](https://github.com/xeonvs/open-code-review-toolkit/issues/297))
- Apply the newly qualified built-in C# review rules to `.cs` files, including
  nullability, resource ownership, async and cancellation checks informed by the
  project context. Qualify Starlark rules and selection for `.bzl`, `.bazel`, `.star`,
  `BUILD` and `WORKSPACE`, including nested paths. ([#298](https://github.com/xeonvs/open-code-review-toolkit/issues/298))

### Security

- Protect credential-bearing URI userinfo with percent-encoded delimiters, including internal hostnames, and avoid quadratic scheme-prefix searches on long unrelated text. Preserve PII checks across composed URL decoding and Unicode normalization, and reject computed credential carriers whose neighboring operands lack closed-data proof. ([#297](https://github.com/xeonvs/open-code-review-toolkit/issues/297))


## 0.14.5 - 2026-11-04

### 🐛 Bug Fixes

- Recognize complete validated calendar timestamps without misclassifying their date/hour fragment as a phone, while preserving explicit contact priority and independent secret/PII checks across material representations. Incomplete timezone prefixes at a bounded read boundary remain unqualified.

  Preserve short source-bound code fields in large immutable files, sharing bounded Git reads across findings and optional diagram references. Make excerpt allocation independent of pipe chunk boundaries. Revalidate remapped GitLab suggestions through the same excerpt contract, without granting syntax authority to captured fragments.

  Keep local audit source proofs aligned with Git LF addresses after Unicode or other line separators, preserving historical diagnostic unit identities. ([#292](https://github.com/xeonvs/open-code-review-toolkit/issues/292))
- Preserve diagram generation and partial gitlink review when using newly qualified OCR 1.13.4 or 1.13.5, with one exact-version capability owner for preparation and manifest admission.

  Keep the published GitLab example's toolkit/OCR pair compatible during qualification; advance both versions and the binary checksum together in the toolkit release PR.

  Reject conflicting generated evidence or changelog destinations before qualification promotion changes the checkout, preserving identical preplaced outputs. ([#294](https://github.com/xeonvs/open-code-review-toolkit/issues/294))

### 🛠 Maintenance

- Update development tooling to mypy 2.4.1, pytest 9.2.0 and Ruff 0.17.3, including mypy's ast-serialize dependency. ([#289](https://github.com/xeonvs/open-code-review-toolkit/issues/289))
- Refresh the hash-locked certifi trust bundle to 2026.10.23 while preserving the binary-only runtime installation path. ([#290](https://github.com/xeonvs/open-code-review-toolkit/issues/290))
- Update SHA-pinned setup-python to 7.1.0, setup-uv to 10.3.3 and CodeQL Action to 4.39.1 across current workflows, preserving workflow permissions and release authorization. ([#291](https://github.com/xeonvs/open-code-review-toolkit/issues/291))
- Target checksum-verified Open Code Review 1.13.5 after qualifying 1.13.4 through 1.13.5.
  Restore automatic compatibility checks every Monday at 07:15 UTC without the expired date gate. ([#294](https://github.com/xeonvs/open-code-review-toolkit/issues/294))

### 🔧 Refactoring

- Separate pure text bounds from Git I/O and extend streamed text validation with bounded LF-addressed excerpts and complete object-identity verification, preserving existing publication limits.

  Add closed source/syntax diagnoses to private audit runs while preserving frozen historical readback and independent DLP checks. Retain model-free parser counterexamples and explicit conservative causal dispositions. ([#292](https://github.com/xeonvs/open-code-review-toolkit/issues/292))
- Separate repository-only OCR qualification into explicit contract, acquisition, controlled-probe and promotion owners while preserving its CLI and frozen evidence validation. ([#294](https://github.com/xeonvs/open-code-review-toolkit/issues/294))

### 🧩 Rules

- Qualify OCR's JSONC, Scala, EJS/Liquid/Nunjucks and HAML/Slim/ERB selection and built-in Rules in the recommended release. ([#294](https://github.com/xeonvs/open-code-review-toolkit/issues/294))

### Security

- Bind canonical qualification-issue reuse to GitHub-controlled owner or Actions-bot authorship and an exact first-line marker, so copied markers cannot authorize edits, reopen unrelated issues or preempt the canonical issue. ([#294](https://github.com/xeonvs/open-code-review-toolkit/issues/294))


## 0.14.4 - 2026-10-31

### 🚀 Features

- Flowcharts automatically choose a horizontal or vertical layout from their topology and label widths; sequence diagrams keep their standard orientation. ([#287](https://github.com/xeonvs/open-code-review-toolkit/issues/287))

### 🐛 Bug Fixes

- Diagram source references now validate complete immutable UTF-8 blobs independently of the smaller evidence-reader limit, with bounded streaming and explicit omission reasons in local and GitLab technical details. ([#285](https://github.com/xeonvs/open-code-review-toolkit/issues/285))
- Correct representation-sensitive DLP false positives for complete technical tokens, empty/masked credentials and symbolic references, while protecting internationalized email, formatted contacts and complete credential values across query separators and quoted carriers. Handle malformed HTML without aborting review. Use bounded model-free Markdown/Unicode interpretation, preserve independent original-material checks, and improve private audit grouping and dependency-bound scanner identity. ([#286](https://github.com/xeonvs/open-code-review-toolkit/issues/286))


## 0.14.3 - 2026-10-30

### 🚀 Features

- Add local `ocr-ci dlp-audit` commands for private offline DLP corpus scans, exact classifications, complete-population comparisons and verified cleanup of owned source snapshots. ([#283](https://github.com/xeonvs/open-code-review-toolkit/issues/283))

### 🐛 Bug Fixes

- Preserve nonsecret references and numeric operators when exact full-source proof establishes their roles; arbitrary data and unknown syntax keep conservative decisions. Keep independent secret and contact checks, including unmatched markup and configured passphrases after decoding, and distinguish complete analysis from incomplete published output. ([#282](https://github.com/xeonvs/open-code-review-toolkit/issues/282))
- Clarify the requested diagram handoff across review groups: its owner inspects the full reviewed change and submits independently of finding count. Align the advertised conditional-edge schema with parser reference requirements. Unavailable optional output still preserves the review result. ([#283](https://github.com/xeonvs/open-code-review-toolkit/issues/283))


## 0.14.2 - 2026-10-30

### 🐛 Bug Fixes

- Show diagram-only summaries in local and GitLab reports, without the unsolicited textual node and edge listing. Consolidate duplicate immutable SHA text in bootstrap and human report details. Preserve provider-neutral navigation to framework, dependency/version, policy and federated context when optional bootstrap hints are clipped, without changing machine identities or source validation.

  Keep technical Mermaid version/date/Decimal values, including Unicode spacing, and valid IPv6-with-IPv4 CIDRs or long dotted masks from being mistaken for phone numbers. Check one complete decimal Mermaid representation for contacts, secrets, controls and forbidden data while preserving the original text; retain parsed-token limits and explicit contact-context priority. Strengthen generated/malformed address, mask and port cases, actual-renderer properties and independent condition assertions.

  Preserve network values next to prose punctuation and check contact context before the complete IPv6 token. Reject partial-network fallbacks, retain nonnumeric path suffixes, and prevent long numeric entities from aborting DLP or bypassing decoded line limits. ([#279](https://github.com/xeonvs/open-code-review-toolkit/issues/279))

### 📖 Documentation

- Require an actual admitted diagram during the normal own-tool development review and include its Mermaid in the feature PR at final push. Add toolkit-specific Rules that retain native system checks, with selective test review and documented local base/operator-overlay behavior. Keep raw debug artifacts private. ([#279](https://github.com/xeonvs/open-code-review-toolkit/issues/279))


## 0.14.1 - 2026-10-29

### 🚀 Features

- Extend `ocr-ci review --local --debug-dir` with private bootstrap, diagram collector and bounded native task/tool trace capture before cleanup. The journal advances to `ocr.toolkit-debug/v2`; `native-trace.jsonl` uses `ocr.native-trace/v1` and excludes authentication stores, runtime configuration, opaque provider replay and native reasoning fields. ([#277](https://github.com/xeonvs/open-code-review-toolkit/issues/277))

### 🐛 Bug Fixes

- Make the optional diagram request explicit during grouped native review, with one output coordinator, relevant cross-group source reads and shared submission state across fresh rounds; missing or failed diagrams still leave findings usable. ([#277](https://github.com/xeonvs/open-code-review-toolkit/issues/277))

### 📖 Documentation

- Require `--max-tokens-budget 0` for local engineering acceptance and reject budget-exhaustion warnings even with a complete native manifest; positive diagram qualification also requires an actual model submission and inspection of its source context and private Mermaid/text. ([#277](https://github.com/xeonvs/open-code-review-toolkit/issues/277))


## 0.14.0 - 2026-10-29

### 🚀 Features

- Reviews can include one optional, bounded flowchart or sequence diagram with checked source locations and a complete text equivalent. `OCR_REVIEW_DIAGRAM_MODE` controls GitLab expanded/collapsed delivery and explicit private local generation. Diagram failures omit only that optional output, preserving findings, coverage and approval decisions. ([#273](https://github.com/xeonvs/open-code-review-toolkit/issues/273))
- Support Python 3.15 with a required Linux test lane and release installation checks, retaining Python 3.14 coverage ownership. Derive release verification lanes from the authorized package's Python bounds so historical recovery keeps its original support range. Complete the bounded dev-only Hypothesis campaign across DLP, evidence/result/range contracts, policy/diagrams, MCP/context, GitLab CI, federation and registry metadata, and enforce individual coverage floors for previously weak runtime modules. ([#274](https://github.com/xeonvs/open-code-review-toolkit/issues/274))

### 🐛 Bug Fixes

- Review execution proves the supported immutable ancestor range before evidence collection and rejects native manifests whose input identity differs from that range, independently of reported file coverage. ([#272](https://github.com/xeonvs/open-code-review-toolkit/issues/272))
- Technical release-version and date comparisons, including encoded comparison operators and nonbreaking spaces, remain visible through DLP while mixed contact values and credentials still receive whole-unit checks. Truncated quoted credentials remain redacted when the closing quote is missing. Entity-encoded credential names are checked before Markdown normalization, preserving exact empty/template references. ([#273](https://github.com/xeonvs/open-code-review-toolkit/issues/273))
- Malformed native result and structured-policy enum values now produce bounded contract errors instead of uncaught parser exceptions.

  Reject malformed CI/lifecycle states, non-finite or invalid-Unicode context stores and ambiguous duplicate evidence fields through their closed parser errors. Bind context handles to their creation time, keep MCP errors within response byte limits and recover after invalid request IDs, and reject malformed distribution registry metadata without incidental type errors.

  Isolate optional diagram source-read failures from finding code proof, and reject malformed persisted receipt states through the normal invalid-artifact path.

  Keep range-preflight errors free of private Git diagnostics while distinguishing insufficient shallow history. ([#274](https://github.com/xeonvs/open-code-review-toolkit/issues/274))


## 0.13.1 - 2026-10-23

### 🚀 Features

- GitLab and local reviews can now cover selected ordinary files alongside safely separable changed Git submodule pointers with qualified OCR 1.13.3. Reports identify the unreviewed pointers as partial repository coverage; these runs cannot automatically approve or clear earlier finding discussions. A change with no selected ordinary files stops before the model and posts an advisory GitLab status. ([#268](https://github.com/xeonvs/open-code-review-toolkit/issues/268))


## 0.13.0 - 2026-10-23

### 🚀 Features

- GitLab MR reviews now default `OCR_GITLAB_TARGET_PROTECTION_MODE` from `required` to `auto`: when the actual target is unprotected, the toolkit can use the same project's protected default branch for review rules and governed context while keeping the result comment-only.

  - Changed: current MR reviews require a detached pipeline and bind the checked-out source, GitLab diff version, actual target, and policy commit in receipt v11; stale or unverifiable results stop before publication and approval.
  - Migration: use `required` to retain protected-target-only admission, or `unprotected` for the previous limited comment-only path. Existing `--local` reviews remain standalone and do not require GitLab MR variables.

  ([#264](https://github.com/xeonvs/open-code-review-toolkit/issues/264))

### Security

- Require OpenTelemetry API 1.45.1 or newer to exclude vulnerable tracestate parsing in MCP’s dependency graph. ([#266](https://github.com/xeonvs/open-code-review-toolkit/issues/266))


## 0.12.1 - 2026-10-22

### 🐛 Bug Fixes

- Technical decimal, IPv4/CIDR, contextual date, and release-version literals no longer disappear as phone-like values from review findings or external-context admission; real contact values remain protected. ([#248](https://github.com/xeonvs/open-code-review-toolkit/issues/248))
- `ocr-ci review` now reports a changed Git submodule pointer as an unsupported preview-stage outcome before model execution, while preserving the previous review and avoiding claims that ordinary files were reviewed in that run. ([#249](https://github.com/xeonvs/open-code-review-toolkit/issues/249))
- Review diagnostics now distinguish stale merge-request revisions and unclassified OCR preview failures from completed reviews. Versioned receipts separate public finding or code-field omissions, private result cleanup, and external MCP admission outcomes without exposing rejected content. ([#250](https://github.com/xeonvs/open-code-review-toolkit/issues/250))
- Publication and external-context DLP now accept proven unexpanded `{{ identifier }}` credential references and quoted empty YAML values without accepting literal or compound credential assignments. ([#251](https://github.com/xeonvs/open-code-review-toolkit/issues/251))
- Review-context registration no longer treats fixed remediation state labels as protected human text, so unrelated findings containing those labels remain publishable. ([#252](https://github.com/xeonvs/open-code-review-toolkit/issues/252))
- Optional finding code with generic, regex, or markup syntax can now be published when it matches the exact reviewed source and passes the existing replacement and output checks; unsupported code and mandatory prose retain conservative filtering. ([#253](https://github.com/xeonvs/open-code-review-toolkit/issues/253))

### 🛠 Maintenance

- Documentation-only pull requests now skip redundant Python, build, Bandit, and dependency-audit work only when a classifier from the trusted base proves the exact changed paths; all other changes keep full checks. Protected-main documentation pushes skip an unnecessary TestPyPI development build. ([#257](https://github.com/xeonvs/open-code-review-toolkit/issues/257))
- Recommend checksum-verified Open Code Review 1.13.3 after compatibility qualification, including MCP tool pagination and empty code-comment handling. ([#258](https://github.com/xeonvs/open-code-review-toolkit/issues/258))


## 0.12.0 - 2026-10-21

### 🚀 Features

- Allow standalone local reviews to opt into OCR's native ChatGPT-plan authentication while preserving custom API providers as the default. Reuse OCR's private persistent login state through an isolated runtime home, reject ChatGPT mode in GitLab, and check local structural readiness without automatic login or API billing fallback. ([#245](https://github.com/xeonvs/open-code-review-toolkit/issues/245))

### 🐛 Bug Fixes

- Keep direct navigation to admitted merge-request intent and external-tool availability visible in the compact evidence bootstrap, including when detailed context is clipped. External tools remain optional and governed by the existing registry, DLP and approval controls. ([#239](https://github.com/xeonvs/open-code-review-toolkit/issues/239))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.13.2 after qualifying 1.13.0 through 1.13.2. ([#242](https://github.com/xeonvs/open-code-review-toolkit/issues/242))
- Refresh compatible MCP SDK 2.x, HTTPX2, development-tool and pinned GitHub Action versions while preserving locked installation, mandatory evidence, governed federation and release authorization boundaries. ([#243](https://github.com/xeonvs/open-code-review-toolkit/issues/243))

### 🧩 Rules

- The recommended OCR adds built-in review selection and Rules for PowerShell (`.ps1`, `.psm1`, `.psd1`), Nushell (`.nu`), shaders (`.glsl`, `.hlsl`, `.wgsl`, `.metal`) and OpenTofu (`.tofu`). Qualification verifies the exact extension and built-in pattern contracts. ([#242](https://github.com/xeonvs/open-code-review-toolkit/issues/242))

### Security

- Raise the certifi minimum to 2026.10.19 and update the locked trust store to remove compromised CA trust. Update CI to uv 0.13.4 and PyPI publishing action 1.14.3 for their security fixes. Rebuild existing installed environments to receive the corrected trust store; supported Python versions remain unchanged. ([#243](https://github.com/xeonvs/open-code-review-toolkit/issues/243))

### Deprecations

- Qualified OCR 1.11.x versions now emit a deprecation warning as the rolling window advances to supported 1.12.x and 1.13.x lines. Upgrade to the recommended qualified OCR 1.13.2. ([#242](https://github.com/xeonvs/open-code-review-toolkit/issues/242))

### Removals

- OCR 1.10.x is no longer accepted by preflight under the documented rolling support policy. Replace older pins with a checksum-verified qualified patch from the current support window; OCR 1.13.2 is recommended. ([#242](https://github.com/xeonvs/open-code-review-toolkit/issues/242))


## 0.11.3 - 2026-10-09

### 🐛 Bug Fixes

- Require human compatibility review for provider/model and LLM timeout or deadline release-note signals, even when deterministic OCR probes pass. Such candidates no longer authorize an automatic compatibility patch without a reviewed conclusion. ([#235](https://github.com/xeonvs/open-code-review-toolkit/issues/235))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.12.13 after qualifying 1.12.12 through 1.12.13. ([#235](https://github.com/xeonvs/open-code-review-toolkit/issues/235))


## 0.11.2 - 2026-10-01

### 🐛 Bug Fixes

- `ocr-ci review` now reports bounded mandatory-evidence rejection facts with distinct zero, unavailable, and action-attribution reasons before cleanup. Authorized `--preserve-private-artifacts` retains rejected results only as owner-only diagnostics; all retained diagnostic results are refused by posting, including the receipt-less path. Advisory CI success and failure-note delivery do not imply review acceptance. ([#227](https://github.com/xeonvs/open-code-review-toolkit/issues/227))
- Keep dependency updates consistent with the committed uv lockfile, reject stale graphs before CI work, and accept reviewed full-SHA action updates without stale test constants. Raise the runtime PyJWT security floor and refresh vulnerable runtime and tooling dependencies. ([#228](https://github.com/xeonvs/open-code-review-toolkit/issues/228))

### 🛠 Maintenance

- Refresh the locked HTTP transport stack to httpx2/httpcore2 2.13.1 and Ruff to 0.16.9. ([#230](https://github.com/xeonvs/open-code-review-toolkit/pull/230), [#231](https://github.com/xeonvs/open-code-review-toolkit/pull/231))
- Recommend checksum-verified Open Code Review 1.12.11 after qualifying the adjacent 1.12.10–1.12.11 releases. ([#224](https://github.com/xeonvs/open-code-review-toolkit/issues/224))

### 🧩 Rules

- The recommended OCR release now selects Jinja `.jinja2` and `.j2` templates and includes their built-in review rule. Compatibility evidence verifies both file selection and the rule pattern. ([#224](https://github.com/xeonvs/open-code-review-toolkit/issues/224))


## 0.11.1 - 2026-09-23

### 🐛 Bug Fixes

- Install the verified runtime dependency lock before the toolkit wheel in the GitLab example, and verify dependency consistency plus real installed MCP behavior in packaging CI. Publish the lock as an attested release asset bound to release receipt v2, including recovery and immutable readback checks. ([#214](https://github.com/xeonvs/open-code-review-toolkit/issues/214))

### 🛠 Maintenance

- Install the frozen runtime dependency set before OCR qualification and retain a closed status on unexpected probe errors. ([#214](https://github.com/xeonvs/open-code-review-toolkit/issues/214))
- Target checksum-verified Open Code Review 1.12.9 after qualifying 1.12.8 through 1.12.9. ([#217](https://github.com/xeonvs/open-code-review-toolkit/issues/217))

### 🧩 Rules

- The recommended OCR 1.12.9 now reviews F# source, signature, and script files with built-in F# Rules. OCR also excludes F# files matching `*Test.fs` and more dependency and generated-output paths by default; review coverage follows those upstream selections. ([#218](https://github.com/xeonvs/open-code-review-toolkit/issues/218))


## 0.11.0 - 2026-09-19

### 🚀 Features

- Add governed MCP registry v2 federation through a bounded toolkit gateway while
  keeping the internal repository-evidence MCP mandatory. External SDK v1/v2 peers
  negotiate independently, legacy policy references no longer execute, and receipt
  v9 records content-free actual-use and cleanup evidence for publication and
  approval decisions. ([#188](https://github.com/xeonvs/open-code-review-toolkit/issues/188))
- Make DLP diagnostics stage-aware and source-attributed. `OCR_DLP_ENABLED=false`
  is an explicit comment-only escape hatch with prominent local and GitLab risk
  warnings; DLP stays enabled by default and all non-DLP bounds and identity gates
  remain active. ([#203](https://github.com/xeonvs/open-code-review-toolkit/issues/203))

### 🛠 Maintenance

- Update the qualified OCR rolling window, dependency lock, pinned Actions and local
  privacy gates used before commits and pushes.

  Use a 7/14/30-day Actions retention window for TestPyPI previews, ordinary and
  TestPyPI development runs, and stable Release runs respectively. ([#188](https://github.com/xeonvs/open-code-review-toolkit/issues/188))

### 🧩 Rules

- Qualify OCR 1.12.7's built-in `**/test_*.py` exclusion while preserving review
  of neighboring Python names and non-Python `test_*` files. ([#188](https://github.com/xeonvs/open-code-review-toolkit/issues/188))


## 0.10.1 - 2026-09-12

### 🐛 Bug Fixes

- Handle merge requests that become merged or closed without reporting a false review failure: skip OCR before admission, preserve prior review state, and publish already-admitted results without attempting approval. ([#194](https://github.com/xeonvs/open-code-review-toolkit/issues/194))
- Select the frozen or current OCR qualification contract by candidate version, retain next-epoch language rules as negative controls, and let manual compatibility chains stop at an exact stable release ceiling. ([#195](https://github.com/xeonvs/open-code-review-toolkit/issues/195))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.11.9 after qualifying 1.11.7 through 1.11.9. ([#196](https://github.com/xeonvs/open-code-review-toolkit/issues/196))

### 🧩 Rules

- Review Rego policy files through the OCR 1.11.8 and later built-in `**/*.rego` rule contract. ([#195](https://github.com/xeonvs/open-code-review-toolkit/issues/195))


## 0.10.0 - 2026-09-09

### 🚀 Features

- Add explicit standalone local preflight and immutable-diff review with shared
  private Markdown artifacts and console summaries, every DLP-admitted finding, and verified evidence usage,
  independently of inherited CI identity or forge publication.
  Add a private local debug bundle with bounded original and finalized artifacts,
  actual check outcomes and value-free DLP decisions, without bypassing the shared
  review pipeline or retaining its temporary runtime session.
  Expose explicit protocol-specific reasoning effort and bounded, opt-in review
  progress that remains independent of OCR output and result admission. ([#182](https://github.com/xeonvs/open-code-review-toolkit/issues/182))

### 🐛 Bug Fixes

- Keep standalone local review delivery truthful and available: pin private report
  and debug parents against replacement races, retain independent warnings beside
  incomplete coverage, preserve interruption semantics, and skip optional progress
  when its output stream cannot be written safely. ([#182](https://github.com/xeonvs/open-code-review-toolkit/issues/182))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.11.6 after qualifying 1.11.6. ([#181](https://github.com/xeonvs/open-code-review-toolkit/issues/181))

### 🔧 Refactoring

- Separate common review outcome, coverage, finding metadata, usage and DLP reporting from GitLab publication, preserving existing GitLab summaries and approval behavior. ([#182](https://github.com/xeonvs/open-code-review-toolkit/issues/182))

### 🧩 Rules

- Review OCaml and ReasonML files with the recommended OCR release's built-in rules, and route Kotlin script files to Kotlin rules while preserving its default test-file exclusions. ([#181](https://github.com/xeonvs/open-code-review-toolkit/issues/181))


## 0.9.1 - 2026-09-07

### 🐛 Bug Fixes

- Accept bounded private `failure_details.arguments` from OCR without treating otherwise valid failed-tool diagnostics as malformed. Arguments are omitted before normalized console output and publication DLP; they never enter finalized results, receipts, GitLab notes, or toolkit telemetry. Invalid diagnostics still preserve valid review findings and summary publication. Existing DLP checks on public findings, warnings, and suggestions and independent later-action restrictions remain in effect.

  Fail OCR qualification probes through the closed compatibility-status path when a review emits malformed JSON or invalid result, tool-call, failure-detail, or comment shapes. Private diagnostics remain available on stderr for CI troubleshooting without leaking into the public status artifact. ([#176](https://github.com/xeonvs/open-code-review-toolkit/issues/176))

### 🛠 Maintenance

- Qualify OCR 1.11.4 as the separately recorded predecessor to the final 1.11.5 target. Verify native comment-batch recovery and its repair warning through a deterministic gateway, while preserving finding fields, anchors, suggestions and rejection of suspect truncation. Upstream site and plugin-distribution changes do not add toolkit capabilities. See the separate diagnostic-parser fix and Objective-C++ Rules entries. ([#176](https://github.com/xeonvs/open-code-review-toolkit/issues/176))
- Target checksum-verified OCR 1.11.5 as the only supported runtime for toolkit 0.9.1; install it directly without an intermediate OCR release. Separately qualify the 1.11.4 and 1.11.5 changes. Grouped-review naming now describes concurrency and prompt ceilings per group; per-file large-diff filtering, default medium effort, inherited completion cap, max-tools, result/manifest and receipt contracts remain unchanged. The OCR binary includes the grpc update; VS Code dependency updates and browser-only viewer fixed/ignored marks add no toolkit behavior or GitLab lifecycle authority. ([#177](https://github.com/xeonvs/open-code-review-toolkit/issues/177))

### 🔧 Refactoring

- Separate forward-only live OCR qualification from frozen historical evidence validation. Every candidate now runs the same current behavioral suite; legacy grouping/preview execution fallbacks are removed, promotion validates current contract evidence before writing, and generic promotion tests no longer track the latest runtime pin. Existing recorded evidence remains readable and unchanged. This changes repository qualification tooling, not the toolkit runtime API. ([#176](https://github.com/xeonvs/open-code-review-toolkit/issues/176))

### 📖 Documentation

- Document group-scoped concurrency and prompt ceilings, the separate per-file large-diff filter, and the diagnostic-argument discard step in the canonical review decision flow. Distinguish private OCR artifacts from published GitLab summaries and identify the built toolkit artifact required for pre-release qualification.

  Keep current operator guidance version-neutral and point installation and pin lookup to the same toolkit revision's compatibility manifest; preserve exact executable pins and historical qualification evidence. ([#177](https://github.com/xeonvs/open-code-review-toolkit/issues/177))

### 🧩 Rules

- Route Objective-C++ `.mm` files through OCR's built-in Objective-C rules. Content-dependent MATLAB/Objective-C routing for `.m` remains qualified. ([#176](https://github.com/xeonvs/open-code-review-toolkit/issues/176))


## 0.9.0 - 2026-09-03

### 🚀 Features

- Add `OCR_GITLAB_TARGET_PROTECTION_MODE=unprotected` as an explicit limited review path for an actually unprotected GitLab target. The secure `required` default is unchanged; limited runs retain normal result and finding publication but are always comment-only, reject privileged context and external MCP before OCR, omit protected-policy inputs, and bind immutable source, target, and actual protection state in receipt v8. ([#168](https://github.com/xeonvs/open-code-review-toolkit/issues/168))

### 🐛 Bug Fixes

- Use one strict effective reviewed-source SHA across review execution, pre-execution status diagnostics, posting, and later actions. Detached merge-request pipelines now use a valid `CI_COMMIT_SHA` only when the merge-request source SHA is absent or all zero, while malformed, conflicting, stale, and mismatched identities still fail closed. ([#167](https://github.com/xeonvs/open-code-review-toolkit/issues/167))
- Reconcile OCR 1.11.2's attempted built-in evidence tool counts with private action receipt v3 while retaining completed actions as the only source of successful evidence use and approval authority; failed or malformed calls cannot satisfy the mandatory summary. Local reviews remain receipt-less instead of emitting receipt v8 with a non-GitLab protection state, while every present invalid receipt still fails closed. ([#169](https://github.com/xeonvs/open-code-review-toolkit/issues/169))

### 🛠 Maintenance

- Qualify checksum-verified Open Code Review 1.11.2 as the adjacent compatibility baseline for toolkit 0.9.0.

  Changed: built-in language routing admits `.mjs` and `.cjs` under JavaScript Rules and `.cxx` and `.hxx` under C++ Rules; `.svh` remains excluded. Hosted Linux and independent Darwin qualification use checksum-verified release artifacts.

  Unchanged: result and manifest schemas, inherited completion cap `16384`, explicit positive completion-cap transport, default `medium` effort, effective max-tools, private reasoning/session data, receipt v8, DLP, telemetry ownership, and approval authority.

  Deployment: OCR 1.11.2 is qualification evidence, not a runtime fallback; install the final recommended OCR 1.11.3 directly. ([#170](https://github.com/xeonvs/open-code-review-toolkit/issues/170))
- Promote checksum-verified Open Code Review 1.11.3 as the sole accepted runtime for toolkit 0.9.0, prevent inherited raw-provider capture, and preserve valid findings and summaries when additive failed-tool diagnostics are absent, malformed, non-zero, or contradictory. Install OCR 1.11.3 directly and verify the platform checksum from the compatibility manifest. ([#172](https://github.com/xeonvs/open-code-review-toolkit/issues/172))

### 📖 Documentation

- Document protected and limited unprotected-target setup, capability and failure boundaries, two-merge-request and supported one-merge-request rollout, and the complete review/publication decision process. The new canonical Mermaid maps distinguish error, warning, success, decision, and auxiliary states and are linked from the root agent instructions, documentation index, and toolkit strategy. ([#168](https://github.com/xeonvs/open-code-review-toolkit/issues/168))

### 🧩 Rules

- Route `.mjs` and `.cjs` through OCR 1.11.2's built-in JavaScript Rules and `.cxx` and `.hxx` through its C++ Rules; `.svh` remains excluded. ([#170](https://github.com/xeonvs/open-code-review-toolkit/issues/170))


## 0.8.7 - 2026-09-01

### 🚀 Features

- Add two fixed read-only built-in MCP tools for bounded literal evidence search and exact scoped coverage checks. OCR now receives concise summary/list/search/get/coverage routing, while action receipt v2 and toolkit receipt v6 reconcile all five actions to OCR's per-tool counts. Search applies the same public delta-kind semantics as list, rejects compatibility-normalized operators, and authoritative absence requires an exact component/path scope with no evidence-store admission limit, ambiguous or oversized omission, or incomplete semantic comparison. Evidence admission performs one live secret-value scan per scalar instead of repeating the same scan within a redaction pass. Only non-zero numeric counts may reach GitLab; queries, scopes, matched values, IDs, and results remain private, and incomplete coverage can never prove absence or authorize automatic approval. ([#160](https://github.com/xeonvs/open-code-review-toolkit/issues/160))
- Add protected review-context policy v3 for bounded same-revision CI outcomes. Operators may map exact GitLab job names to protected path prefixes; the toolkit twice reads exact-head pipeline/job metadata, ignores unrelated jobs, treats provider response ordering as non-semantic, selects the unambiguously newest requested retry, and exposes only closed status, required/advisory classification, current-or-same-revision provenance, scope, and completion time through the existing private context MCP. Hostile persisted scopes are revalidated against the protected repository-relative path grammar, and optional record rejection does not become required-source degradation. Logs, artifacts, URLs, provider IDs, identities, variables, and raw payloads remain private and unpersisted. CI outcomes provide review context only: they cannot suppress findings, prove unrelated absence, change severity/lifecycle, or authorize approval. Policies v1/v2 remain valid without `ci_outcomes`. ([#161](https://github.com/xeonvs/open-code-review-toolkit/issues/161))

### 🐛 Bug Fixes

- Prevent incomplete base/head evidence admission from manufacturing dependency deltas. Once admission for a fact kind is incomplete, all semantic deltas for that kind are omitted with an explicit diagnostic because the missing value cannot be attributed safely to one identity. ([#159](https://github.com/xeonvs/open-code-review-toolkit/issues/159))
- Keep OCR review-filter survivors unverified across multiple review rounds. The mandatory evidence guidance now requires every prior claim to be checked again against current code, tests, and trusted evidence without changing finding, DLP, receipt, or approval schemas. ([#162](https://github.com/xeonvs/open-code-review-toolkit/issues/162))

### 🛠 Maintenance

- Target checksum-verified Open Code Review 1.11.1 as the sole supported runtime for toolkit 0.8.7.

  Changed: small change sets use OCR-owned local grouping below four files, while threshold-crossing changes retain semantic grouping; project `rule.json` file references are confined to the canonical repository root; selected session files follow manifest coverage.

  Unchanged: result and manifest schemas, inherited completion cap `16384`, explicit positive completion-cap transport, default `medium` effort, effective max-tools, private reasoning/session data, DLP, receipts, telemetry ownership, and approval authority.

  Deployment: install OCR 1.11.1 directly and verify the platform checksum from the compatibility manifest; OCR 1.11.0 is historical comparison evidence, not a runtime fallback. ([#158](https://github.com/xeonvs/open-code-review-toolkit/issues/158))
- Update the pinned CI, CodeQL, TestPyPI, release, and build-provenance actions used by protected workflows. ([#165](https://github.com/xeonvs/open-code-review-toolkit/issues/165))

### 📖 Documentation

- Add dynamic stable PyPI version, supported-Python, and Apache-2.0 license badges to the root README. The badges derive product metadata from the supported distribution instead of a hardcoded release or the development-only TestPyPI index. ([#157](https://github.com/xeonvs/open-code-review-toolkit/issues/157))

### 🧩 Rules

- Review Pug (`.pug`), Verilog/SystemVerilog (`.v`, `.vh`, `.sv`), and VHDL (`.vhd`, `.vhdl`) through the built-in OCR 1.11.1 allowlist and language-specific Rules. The upstream allowlist does not include `.svh`. ([#158](https://github.com/xeonvs/open-code-review-toolkit/issues/158))


## 0.8.6 - 2026-08-28

### 🐛 Bug Fixes

- Correct reviewer-guide security classification:

  - **Fixed:** command/shell, SQL/NoSQL, code, template, prompt, LDAP, XPath, CRLF/header, log, HTML/script, and expression injection require explicit vulnerability context; the standalone word `injection` is no longer promoted.
  - **Changed:** neutral phrases such as knowledge or dependency injection no longer inflate the published security count or estimated review effort.
  - **Unchanged:** finding severity, lifecycle, suppression, and approval behavior.

  ([#153](https://github.com/xeonvs/open-code-review-toolkit/issues/153))
- Contain provider-private OCR state at the publication boundary:

  - **Fixed:** reasoning, encrypted/native replay payloads, and request `tool_choice` fields are removed before the canonical OCR result is persisted or receipt v5 is bound.
  - **Changed:** private-only removal preserves a byte-equivalent review projection and approval eligibility; the same fields laundered through findings or warnings become `publication-filtered`.
  - **Unchanged:** receipt v5, public tool-call and reasoning-token counters, DLP reason counts for private-only state, and approval rules.

  ([#155](https://github.com/xeonvs/open-code-review-toolkit/issues/155))

### 🛠 Maintenance

- Qualify the toolkit 0.8.6 OCR dependency:

  - **Changed:** Open Code Review 1.11.0 is the sole accepted runtime; grouping inventory is status-first with churn and the GitLab job timeout is 45 minutes for the default-medium/highest supported round envelope.
  - **Added:** checksum-verified Linux and Darwin evidence plus strict historical-1.10.x-old/1.11.0-new qualification fixtures.
  - **Migration:** deploy toolkit 0.8.6 directly with OCR 1.11.0. OCR 1.10.2 is comparison evidence only, not a supported fallback.
  - **Unchanged:** result/manifest, inherited completion cap `16384`, support for an operator-selected positive completion-cap override, default effort `medium`, receipt v5, DLP, telemetry, summary, and approval contracts. The toolkit leaves that override unset by default and does not recommend a provider-specific value. OCR 1.11.0 corrects max-tools help text only: effective omitted/`0`/`49`/`50` remains `100`, while `101` raises the cap to `101`.

  ([#155](https://github.com/xeonvs/open-code-review-toolkit/issues/155))

### 📖 Documentation

- Refresh installation and operating guidance:

  - **Changed:** Python 3.12–3.14 uses `uv tool install` by default or `pip` only in an activated virtual environment; OCR is installed separately as checksum-verified 1.11.0 and verified with `ocr --version` plus `ocr-ci --help`.
  - **Clarified:** max-tools runtime is unchanged despite corrected help text; reasoning and `tool_choice` stay private; reviewer-guide injection matching is contextual; Ruff formatting is applied and checked before each Python commit.

  ([#155](https://github.com/xeonvs/open-code-review-toolkit/issues/155))

### 🧩 Rules

- **Added:** review Handlebars (`.hbs`) and Mustache (`.mustache`) files through OCR 1.11.0's built-in allowlist and language-specific Rules. Toolkit evidence and publication authority are unchanged. ([#155](https://github.com/xeonvs/open-code-review-toolkit/issues/155))


## 0.8.5 - 2026-08-27

### 🚀 Features

- Classified LLM-provider failures now emit at most one toolkit-authored CI diagnostic line with closed HTTP detail and non-zero aggregate retry counts from a fully validated `ocr.llm-retry-report/v1`.

  - **Added:** HTTP `402` is shown as `http-payment-required`, HTTP `429` as `http-rate-limited`, a uniform status is shown only when all terminal failures share it, and mixed details are deterministically count-aggregated.
  - **Changed:** The `rate-or-spending-limit` GitLab remediation now recommends lowering `OCR_REVIEW_CONCURRENCY` and/or `OCR_LLM_MAX_COMPLETION_TOKENS`, starting a new merge request pipeline, and checking provider request/account limits without claiming either setting caused the failure.
  - **Unchanged:** The GitLab summary/reason, previous-review preservation, DLP, receipt v5, toolkit telemetry, and automatic-approval contracts are unchanged; raw provider-controlled fields and stderr remain private.

  ([#149](https://github.com/xeonvs/open-code-review-toolkit/issues/149))

### 🐛 Bug Fixes

- OCR compatibility classification now sends feature-bearing patch releases to human review instead of allowing adjacent maintenance keywords to misclassify them as `automatic-safe`. ([#151](https://github.com/xeonvs/open-code-review-toolkit/issues/151))

### 🛠 Maintenance

- Open Code Review 1.10.2 is the checksum-pinned runtime dependency for toolkit 0.8.5.

  - **Changed:** The current GitLab example, runtime preflight, compatibility manifest, and qualification evidence move from OCR 1.10.1 to 1.10.2. The inherited OpenAI completion cap remains `16384`, but OCR grouping requests now use that template-owned cap instead of a separate `4096`; an explicit `OCR_LLM_MAX_COMPLETION_TOKENS` continues to override every request.
  - **Changed:** Daily OCR compatibility discovery moves from `05:41 UTC` to `07:15 UTC`; exact-tag manual dispatch remains the recovery path when GitHub delays or omits a scheduled run.
  - **Unchanged:** OCR result and manifest schemas, default `medium` effort, effective max-tools behavior, DLP, receipt v5, toolkit telemetry ownership, and approval contracts are unchanged.

  ([#151](https://github.com/xeonvs/open-code-review-toolkit/issues/151))

### 🧩 Rules

- The recommended OCR 1.10.2 built-in Rules and reviewable-file allowlist now cover Solidity (`.sol`) and Vyper (`.vy`). ([#151](https://github.com/xeonvs/open-code-review-toolkit/issues/151))


## 0.8.4 - 2026-08-26

### 🐛 Bug Fixes

- Correct GitLab review summaries by keeping OCR coverage, publication integrity, findings, and OCR core advisories as independent signals.

  - **Added:** accepted OCR background recommendations are projected as a receipt-bound numeric `ocr.toolkit-advisory/v1` line under Technical details, including failed-result summaries; they no longer become OCR warnings or approval blockers.
  - **Fixed:** complete OCR coverage followed by publication filtering now renders `Review complete with publication filtering`, preserves only exhaustively validated original outcome/count combinations, and does not invent partial-coverage or pathless failed-item diagnostics.
  - **Changed:** horizontal tabs are retained only in `existing_code` and `suggestion_code` after the unchanged value passes all secret, PII, forbidden-value, laundering, and budget checks, and Recommended focus areas are shown only for two or more published findings.
  - **Unchanged:** publication filtering remains warning-bearing and automatic-approval-ineligible; receipt v5, publication-DLP signal v2, manifest/result schemas, secret/PII/laundering/budget checks, ordinary OCR warnings, real partial/budget outcomes, and the existing non-zero tool-call/token summary format remain authoritative.

  ([#145](https://github.com/xeonvs/open-code-review-toolkit/issues/145))

### 🛠 Maintenance

- Qualify and promote checksum-pinned Open Code Review 1.10.1 for toolkit 0.8.4.

  - **Added:** canonical qualification evidence records the hosted OCR 1.10.1 result, completion-cap, medium-effort, and max-tools probes.
  - **Changed:** preflight, the compatibility manifest, and the GitLab example now require OCR 1.10.1. SHA-256 pins are Linux AMD64 `8b806c221d409727a21611b4a7952d8e15edadbbc25f5affccaeb8f677e4055c`, Darwin ARM64 `8fc24bd825c9d918b894be05c0cf27fac8d30bc549257c812d87337167c7563c`, and upstream `sha256sum.txt` `ec72bda51f1227f412ee00602d952868efc57d847cce0ae1586fb97069d4139d`.
  - **Consumed:** bounded private session-cache keys reduce upstream cache-key risk without adding a toolkit receipt or telemetry field.
  - **Unchanged:** result and manifest schemas, inherited OpenAI completion cap `16384`, explicit `4096` override, default `medium` effort, and behaviorally qualified max-tools semantics remain unchanged.
  - **Not consumed:** the upstream GitHub Action, delegate skill, npm launcher, provider preset, and repository-local `providers.go` rule do not alter the toolkit's native-binary, explicit-protocol integration.
  - **Deployment:** update directly from OCR 1.10.0 to 1.10.1; no intermediate OCR version is required.

  ([#146](https://github.com/xeonvs/open-code-review-toolkit/issues/146))

### 🧩 Rules

- OCR 1.10.1 adds `.m` files to its review allowlist and selects MATLAB or Objective-C built-in rules from file content. The upstream repository-local `providers.go` rule is not a toolkit-wide rule. ([#146](https://github.com/xeonvs/open-code-review-toolkit/issues/146))


## 0.8.3 - 2026-08-26

### 🚀 Features

- GitLab technical details now make OCR review activity easier to explain without implying unsupported token attribution.

  - **Added:** the existing inline `all OCR tool calls` line shows every non-zero counter from the closed OCR inspection, review-output, and toolkit context/evidence set instead of collapsing entries after the six most frequent tools.
  - **Unchanged:** aggregate input/output/cache token usage remains separate because OCR does not report per-tool token consumption; raw call arguments, results, dynamic external MCP tool names, receipt v5, DLP, findings, severity, and automatic approval are unchanged.

  ([#142](https://github.com/xeonvs/open-code-review-toolkit/issues/142))

### 🐛 Bug Fixes

- Made OCR compatibility failure publication authoritative and recoverable. The workflow now selects closed status or evidence from the actual qualification outcome, atomically replaces output handoffs, and can publish a failure status without loading unrelated support metadata. It still publishes the bounded issue and diagnostic artifact before returning a red job, while aggregate promotion remains blocked and raw diagnostics remain private. ([#139](https://github.com/xeonvs/open-code-review-toolkit/issues/139))
- Fixed the GitLab example's stale positive `OCR_MAX_TOOLS` default by delegating with sentinel `0`. Added exact parsing for OCR's supported max-tools normalization notice and behavior-based compatibility evidence for numeric CLI boundaries, including the effective template-owned tool-loop value. The notice remains operator-only: raw OCR stderr, findings, result warnings, receipts, DLP, telemetry, lifecycle commands, and automatic-approval semantics are unchanged. ([#140](https://github.com/xeonvs/open-code-review-toolkit/issues/140))

### 🛠 Maintenance

- Keep both macOS endpoint CI jobs as visible best-effort compatibility diagnostics while retaining Linux, coverage, quality, security, dependency, package, and CodeQL checks as release-blocking gates. ([#143](https://github.com/xeonvs/open-code-review-toolkit/issues/143))


## 0.8.2 - 2026-08-25

### 🚀 Features

- Expose OCR 1.10.0 review depth and grouping with explicit operator ownership.

  - **Added:** `OCR_REVIEW_EFFORT` is a closed `low|medium|high` setting written to OCR's root `effort` key. Its exact default is `medium`, selecting up to two review rounds; `low` selects one and `high` selects three. A caller-supplied OCR `--effort` remains the per-run override, and merge-request text cannot select it.
  - **Changed:** OCR may semantically group related changed files and filter findings per group before additional rounds. Group labels, path-derived keys, membership, and round diagnostics remain untrusted private result data and cannot change findings, severity, fingerprints, lifecycle commands, receipt v5, toolkit telemetry, posting, or automatic approval.

  ([#135](https://github.com/xeonvs/open-code-review-toolkit/issues/135))

### 🐛 Bug Fixes

- **Fixed:** Reject caller-owned OCR `--output`, `--output=...`, `-o`, and attached short forms before preview so the new upstream output flag cannot bypass the toolkit-owned result descriptor, atomic validation, DLP, cleanup, or posting handoff. Also make successful compatibility promotion report a caller-supplied relative manifest path without crashing after the update was written. ([#135](https://github.com/xeonvs/open-code-review-toolkit/issues/135))
- **Fixed:** A failed OCR compatibility qualification now still updates the canonical version issue and uploads a bounded `ocr-toolkit.compatibility-status/v1` artifact before the job returns red. Public coordination receives only closed phase, reason, version, and run identity; raw exceptions remain in the private job log, and aggregate promotion stays blocked. ([#136](https://github.com/xeonvs/open-code-review-toolkit/issues/136))

### 🛠 Maintenance

- Qualify and promote the next OCR runtime without losing predecessor or deployment context.

  - **OCR 1.9.10 — inherited predecessor:** Toolkit 0.8.0 and 0.8.1 used exact OCR 1.9.10, whose unset OpenAI completion cap was observed as `max_completion_tokens=58888`. Its checksum-pinned evidence remains unchanged; toolkit 0.8.2 does not require installing or requalifying it.
  - **OCR 1.10.0 — changed target:** Toolkit 0.8.2 preflight and the GitLab example now require checksum-verified OCR 1.10.0. Qualification covers semantic file grouping, path-aware comments, group filtering, one/two/three review rounds, partial-budget reporting, tool/token accounting, the new `--output` flag, private git diagnostics, and the new inherited OpenAI completion cap `max_completion_tokens=16384`. Linux amd64 SHA-256 is `f8f99ea071bed77dbcaa15fdd2083287bb8ae408d5928b3943ebe0788d191b6b`.
  - **Telemetry:** OCR remains authoritative for provider, request, latency, cost, grouping, round, and tool telemetry. OCR 1.10.0 group spans can contain sorted changed paths and model-produced labels; the toolkit defaults OCR telemetry off, does not ingest those values, and adds no exporter or approval/routing signal.
  - **Deployment/Migration:** Deploy toolkit 0.8.2 directly with OCR 1.10.0; do not install OCR 1.9.10 as an intermediate step. Unset `OCR_LLM_MAX_COMPLETION_TOKENS` inherits `16384`; set an explicit value such as `4096` when a gateway-specific invariant is required. Caller `--output`/`-o` remains unsupported because `ocr-ci review --result` owns the private result lifecycle.

  ([#135](https://github.com/xeonvs/open-code-review-toolkit/issues/135))
- **Changed:** Complete the BL-017 review-signal ownership audit with a `no-new-layer` result. OCR retains provider/review telemetry ownership; toolkit receipt, context, DLP, posting, and approval projections retain deterministic lifecycle ownership. No exporter, automatic routing, developer scoring, or duplicate group/round metric schema is added. ([#137](https://github.com/xeonvs/open-code-review-toolkit/issues/137))


## 0.8.1 - 2026-08-24

### 🚀 Features

- Operators can now control the LLM request's completion/output cap independently of OCR context and aggregate review budgets:

  - **Added:** optional `OCR_LLM_MAX_COMPLETION_TOKENS`, accepting decimal integers from `1` through `1000000`. Its exact default is unset, so toolkit 0.8.1 inherits the qualified OCR behavior.
  - **Protocol mapping:** `openai` writes `llm.extra_body.max_completion_tokens`, `openai-responses` writes `max_output_tokens`, and `anthropic` writes `max_tokens`.
  - **Migration:** an equal JSON integer already owned by `OCR_LLM_EXTRA_BODY` is deduplicated; a different or non-integer value fails configuration. Remove the duplicate field or keep the same integer in both inputs.
  - **Deployment:** toolkit 0.8.1 remains on OCR 1.9.10. For a gateway that accepts short probes but rejects a full review before generation, try an explicit value such as `4096`; the toolkit does not derive it from `/models.max_completion_tokens`.
  - **Unchanged:** `OCR_MAX_TOKENS_BUDGET`, OCR prompt/context `max_tokens`, receipt v5, DLP, telemetry, review outcomes, severity, findings, and approval policy are unaffected.

  ([#130](https://github.com/xeonvs/open-code-review-toolkit/issues/130))

### 🐛 Bug Fixes

- Provider configuration and failed-review diagnostics now share one safe boundary:

  - **Fixed:** `ocr-ci configure` and `ocr-ci preflight` now use the same explicit `OCR_LLM_PROTOCOL`, normalized credential-free HTTPS API root, headers, request controls, and auxiliary models URL. Protocol-mismatched terminal endpoints, embedded credentials, fragments, and ambiguous queried `/models` derivation fail closed.
  - **Changed:** a non-zero OCR result with a valid bounded `ocr.llm-retry-report/v1` now produces a toolkit-authored provider-neutral GitLab reason and remediation hint. Runtime `404` remains `endpoint-or-model-not-found`; `429` lists throttling, spending limits, and requested-output cost reservation as possibilities without claiming which occurred.
  - **Privacy:** classified failures ignore normal findings and raw provider/model identities, response bodies, codes/messages, request IDs, paths, warnings, and stderr. `OCR_POST_ERROR_DETAILS=1` does not override this boundary.
  - **Unchanged:** the previous successful review is preserved, automatic approval is not attempted, and receipt v5, DLP, telemetry, severity, finding, and posting-transaction contracts do not change.

  ([#129](https://github.com/xeonvs/open-code-review-toolkit/issues/129))

### 🛠 Maintenance

- Protected validation now assigns each repeated check to one explicit owner:

  - **Changed:** all five supported OS/Python pull-request jobs still run the complete functional suite, while Ubuntu on the newest supported Python is the single owner of combined and risk-group coverage floors.
  - **Removed:** generic `main`-push reruns of CI, package build, Security, and CodeQL; duplicate wheel/sdist construction inside the CI quality job; and duplicate source quality and dependency-audit runs inside the TestPyPI development workflow.
  - **Unchanged:** pull-request Security, CodeQL, Dependency Review, and `Build artifacts` gates; scheduled security analysis; TestPyPI artifact publication, provenance, bounded registry readback, and clean installs; release-pull-request checks; and the complete post-merge stable-release validation.

  ([#132](https://github.com/xeonvs/open-code-review-toolkit/issues/132))


## 0.8.0 - 2026-08-24

### 🚀 Features

- Extends bounded review context while preserving existing policy documents:

  - **Added:** `ocr.review-context-policy/v2` accepts optional `remediation_threads`; `context_list`/`context_get` expose admitted records as opaque `remediation_thread` resources from the ephemeral `ocr.context-store/v2`.
  - **Added:** the checksum-pinned GitLab example exposes `OCR_MAX_TOOLS` with default `30`, matching OCR 1.9.10, and passes it explicitly to each review so integrations can raise the per-file tool-round bound deliberately.
  - **Changed:** rollout guidance separates optional `/models` metadata validation from `ocr llm test` connectivity and from a completed review, and warns that an allowed-to-fail OCR job can leave a pipeline green without usable review evidence.
  - **Changed:** a remediation root now requires the authenticated live bot ID plus a valid toolkit marker/fingerprint, is excluded from generic discussion and reference projections, and always makes the review comment-only. DLP-clean metadata, generic discussions, and adapter records do not independently block automatic approval; DLP rejection and required-source degradation remain blocking.
  - **Migration:** existing `ocr.review-context-policy/v1` documents remain accepted for generic discussions and references. Use policy v2 only when selecting `remediation_threads`; ephemeral stores are rebuilt per run and have no migration step.

  ([#120](https://github.com/xeonvs/open-code-review-toolkit/issues/120))
- Adds live-username lifecycle commands without changing slash-command semantics:

  - **Added:** reviewer lifecycle commands accept exact whole replies `@<live-bot-username> suppress` and `@<live-bot-username> resolve`, using the username returned by authenticated GitLab `GET /user`.
  - **Changed:** existing `/ocr suppress` and `/ocr resolve` behavior is unchanged; typo, prose, code-block, wrong-user, bot/system, `retest`, and non-toolkit-discussion replies remain non-commands, and the newest recognized human command wins.

  ([#125](https://github.com/xeonvs/open-code-review-toolkit/issues/125))

### 🐛 Bug Fixes

- Malformed context policies, provider projections, and persisted remediation counts now fail closed at their owned contract boundaries; exclusive GitLab discussion/remediation limits and omitted reply counts now reflect only the applicable records. Operator adapters cannot request the internal remediation resource class, publishable discussion/reference text gets publication-specific DLP, and per-record text limits remain budget omissions rather than invalid-content failures.
  Toolkit-generated OCR background is now qualified by the installed, preflight-supported OCR executable under `review --preview` before model execution, with the exact production refs, rules, and selection inputs. OCR remains the sole owner of its current thresholds: a recognized soft warning enters the CI log and finalized result summary, while a recognized hard character/file-size rejection produces only an identity-bound closed numeric failure summary. Unknown preview failures remain generic and fail closed; detailed evidence stays available through the built-in MCP, and explicit truncation preserves the mandatory evidence-call instruction.
  Ordinary reviews now remove toolkit-generated evidence, bootstrap, protected rules, context, action receipts, and local DLP diagnostics after both OCR success and failure; only the closed static pre-execution status remains available for the posting handoff when OCR rejects input before model execution.
  If OCR rejects a generated background and preview cleanup also fails, the closed OCR rejection now remains available to the static posting handoff; a cleanup-only failure still blocks model execution and publication. Provider compatibility entry points also convert impossible missing projections into explicit closed errors instead of relying on runtime assertions.
  Repeated `scripts/quality.sh coverage|check` invocations now replace their own log before running, so a current result cannot include stale output from an earlier interrupted or failed invocation. ([#120](https://github.com/xeonvs/open-code-review-toolkit/issues/120))

### 🛠 Maintenance

- **Changed:** Actions storage maintenance now shards its bounded completed-run lookup by UTC day, retaining the ten-page fail-closed limit per shard. It removes completed TestPyPI preview runs after 14 days, TestPyPI development and ordinary runs after 30 days, and stable `Release` runs after 60 days; active and newer runs remain untouched. A run is no longer removed before the longer log-retention promise for its workflow. No operator migration is required. ([#120](https://github.com/xeonvs/open-code-review-toolkit/issues/120))
- Removes obsolete environment and example-only configuration surface:

  - **Removed:** `OCR_GITLAB_BOT_USER_ID`; bot ID and username now come only from authenticated GitLab `GET /user`, with no replacement variable.
  - **Removed:** compatibility alias `OCR_USE_ANTHROPIC`; set `OCR_LLM_PROTOCOL=anthropic`. Any presence of the removed alias now fails configuration instead of silently falling back to the default `openai` protocol.
  - **Removed:** example-only `OCR_RUN_HELPER_TESTS`; run repository tests in the normal lint/test job, not the production review job.
  - **Removed:** documentation-only `OCR_LLM_SUPPORTS_FUNCTION_CALLING`, `OCR_LLM_SUPPORTS_REASONING`, and `OCR_CONFIG_PATH`; these had no supported runtime semantics and have no replacement.

  ([#124](https://github.com/xeonvs/open-code-review-toolkit/issues/124))
- **OCR 1.9.9 — inherited**

  Toolkit 0.7.1 already qualified OCR 1.9.9. Its background-ownership and bounded main-loop diagnostic contracts remain inherited evidence; toolkit 0.8.0 does not require installing or requalifying this predecessor.

  **OCR 1.9.10 — changed**

  - **Changed:** toolkit preflight and `examples/gitlab/ocr-review.gitlab-ci.yml` now accept/pin only OCR 1.9.10 instead of 1.9.9. The Linux amd64 binary is pinned to SHA-256 `359e5bafda1438a47ef389399f4994350e1016371eac1dc17a2c428acb228e6c`.
  - **Changed:** OCR terminal retry diagnostics are grouped by review stage. Structured `ocr.llm-retry-report/v1`, the review result, and `ocr.run-manifest/v1` remain unchanged; `ocr scan` background-wait/resume fixes and the VS Code merge-file change do not affect the toolkit's `ocr review` path.

  **Telemetry**

  The retry report remains private OCR diagnostics. Toolkit 0.8.0 does not ingest it as telemetry or use it for DLP admission, receipts, finding severity, review outcome, or automatic approval.

  **Deployment/Migration**

  Install OCR 1.9.10 directly for toolkit 0.8.0 and update the verified binary checksum. Do not install OCR 1.9.9 as an intermediate step. Any other OCR version fails toolkit preflight.

  ([#126](https://github.com/xeonvs/open-code-review-toolkit/issues/126))
- **Coverage and boundary gates**

  - **Changed:** the combined branch-aware coverage floor increases from 70% to 85%.
  - **Added:** CI and `scripts/quality.sh coverage`/`check` enforce four risk-group floors after the same test run: result/preflight and GitLab posting transactions at 80%; review/context/DLP/approval and MCP/provider/policy/result contracts at 85%.
  - **Added:** fault tests cover bounded result and HTTP parsing, atomic replacement, GitLab read/write retry separation, exact publication and rollback identities, context admission/DLP/approval independence, and provider-neutral discussion contracts.

  No new coverage configuration format or standalone parser is introduced. Deployment agents should run the existing quality wrapper; a group failure identifies the trust boundary that needs regression coverage rather than permitting the combined percentage to mask it.

  ([#127](https://github.com/xeonvs/open-code-review-toolkit/issues/127))

### 📖 Documentation

- **Added:** navigation-only indexes at `docs/README.md`, `docs/codex/README.md`, and `docs/engineering/README.md` route users and maintainers to existing canonical contracts without changing their ownership. ([#123](https://github.com/xeonvs/open-code-review-toolkit/issues/123))
- Reworks the GitLab operator documentation for direct deployment:

  - **Added:** `examples/gitlab/README.md` selects identity-only, metadata, enriched-discussion, enriched-adapter, or direct-MCP operation and documents automatic-approval posture.
  - **Added:** the environment reference lists every supported variable with owner, requirement, exact default, and behavior; the discussion-policy guide explains when to select generic discussions, verified remediation history, both, or adapters.
  - **Added:** `examples/gitlab/accepted-decisions.md` and the later-merge-request `ocr_toolkit_evidence` `list`/`get` walkthrough show both creation and use of accepted decisions.
  - **Migration:** context recipes moved from `examples/context/` to `examples/gitlab/context/` and split into `policy-discussions.json` and `policy-adapters.json`; the runtime protected-target path remains `.opencodereview/review-context-policy.json`.

  ([#124](https://github.com/xeonvs/open-code-review-toolkit/issues/124))

### Security

- `ocr-ci review --preserve-private-artifacts` can retain owner-only OCR session/context state for local diagnosis without creating a posting receipt. It also writes a bounded, value-free `ocr.private-dlp-decisions/v1` sidecar with JSON path, detector subtype, size units, SHA-256, and explicit truncation counts so operators can diagnose conservative false-positive classes locally. Ordinary and validated GitLab merge-request execution never retain this attribution; the latter rejects the flag before OCR starts and keeps deterministic cleanup mandatory. ([#120](https://github.com/xeonvs/open-code-review-toolkit/issues/120))


## 0.7.1 - 2026-08-21

### 🚀 Features

- Expose semantically distinct all-OCR tool totals, verified MCP-server calls, reconciled count-only `summary`/`list`/`get` evidence actions, and closed provider-neutral token buckets without publishing arguments or provider payloads. ([#116](https://github.com/xeonvs/open-code-review-toolkit/issues/116))
- Recommended focus areas now ranks already-published findings deterministically by severity, category, safe repository location, and stable identity before applying its existing display cap. ([#117](https://github.com/xeonvs/open-code-review-toolkit/issues/117))
- Target checksum-verified Open Code Review 1.9.9 after adapting toolkit-owned background handling and qualifying named main-loop failure reasons. ([#118](https://github.com/xeonvs/open-code-review-toolkit/issues/118))

### 📖 Documentation

- Correct the v0.7.0 release-note classification and document how qualified OCR maintenance, compatibility-driven fixes, adopted upstream capabilities, rules changes, and CI impact receive distinct changelog categories. ([#114](https://github.com/xeonvs/open-code-review-toolkit/issues/114))

### Security

- Introduce receipt v5 with distinct `passed`, `private-sanitized`, and `publication-filtered` states. Private-only redaction may continue through existing approval gates only when the canonical publication and approval projection is byte-equivalent; changed, malformed, or incomparable projections remain partial and ineligible. ([#115](https://github.com/xeonvs/open-code-review-toolkit/issues/115))


## 0.7.0 - 2026-08-20

### 🚀 Features

- Add protected-policy bounded review enrichment with stable GitLab discussions, authorized stdio or HTTPS adapter records, opaque local context handles, publication DLP, isolated OCR sessions, receipt v4, and conservative approval gates. DLP atomically destroys rejected values: unsafe publication sinks yield an explicit safe partial review, while private-only fields are sanitized without losing a still-valid manifest or safe findings. Filtered runs preserve prior findings, match duplicates one-for-one, block approval, and emit closed summary/log signals for optional alerting. ([#112](https://github.com/xeonvs/open-code-review-toolkit/issues/112))

### 🐛 Bug Fixes

- Publish a closed protected-target setup-pending result when a merge request safely introduces the configured repository-owned OCR rules path, without trusting source contents or exposing private diagnostics. ([#107](https://github.com/xeonvs/open-code-review-toolkit/issues/107))
- Reject completed non-skipped reviews unless OCR recorded an `ocr_toolkit_evidence(action=summary)` call, fixing the bootstrap and acceptance path that could otherwise finish without model evidence use. A toolkit self-query does not count. ([#111](https://github.com/xeonvs/open-code-review-toolkit/issues/111))
- Preserve useful review output when DLP rejects only part of an OCR result: unsafe publication units become an explicit safe partial review, while unsafe private-only fields are atomically sanitized without discarding the original manifest or safe findings. Retain prior findings without duplicate reposting, count repeated fingerprints correctly, replace repeated setup-pending notes, avoid PII false positives for SHA/build identifiers, and bind DLP inspection, projection, receipt attachment, and result replacement to one inode-checked operation.

  Harden the new bounded-context boundaries found during final real-OCR review: reject malformed URL authorities, cursors, mixed-type adapter configuration, recursive stores, hidden HTML/entity output, changed duplicate objects, and repository-owned OCR executables; cover stdio request delivery with the adapter deadline; apply admission budgets after authorization and deduplication; stop GitLab pagination at the protected thread bound; and preserve the mandatory evidence instruction under the smallest supported bootstrap budget. ([#112](https://github.com/xeonvs/open-code-review-toolkit/issues/112))

### 🛠 Maintenance

- Qualify Open Code Review 1.9.7 as the adjacent compatibility baseline after verifying review, result, manifest, MCP, and session contracts and confirming that no toolkit runtime or CI adaptation was required. ([#109](https://github.com/xeonvs/open-code-review-toolkit/issues/109))
- Promote the recommended OCR release to checksum-verified 1.9.8 after qualifying its Bedrock provider addition, human-audience progress routing to stderr, and native-severity skill guidance as compatible changes that the toolkit does not consume. The OCR promotion required only version and checksum pin changes in toolkit CI. ([#108](https://github.com/xeonvs/open-code-review-toolkit/issues/108))

### 📖 Documentation

- Document context modes, policy and proxy schemas, adapter authorization, completeness, handles, publication and retention boundaries, cleanup, migration, and synthetic deployment recipes. ([#112](https://github.com/xeonvs/open-code-review-toolkit/issues/112))

### 🧩 Rules

- Preserve unknown GitLab CI effective values across unresolved `extends` and includes unless an explicit local override or bounded compiled fact proves them. ([#110](https://github.com/xeonvs/open-code-review-toolkit/issues/110))

### Security

- Close publication-source laundering and local execution paths in M5 by scanning decoded HTML source before rendered-text stripping, accepting marker identities only in toolkit-owned note preambles, bounding stdio request delivery, and refusing relative or repository-owned OCR executable resolution. Unsafe private-only OCR fields are redacted in the atomic result transform and emit the same closed receipt, summary, and log signal without retaining rejected values or locations. ([#112](https://github.com/xeonvs/open-code-review-toolkit/issues/112))


## 0.6.3 - 2026-08-18

### 🚀 Features

- Add bounded GitLab merge-request context selection and receipt-v3 approval controls: identity-only mode is the default, optional complete metadata remains eligible, degraded context or external MCP stays comment-only, and source/author movement or self-approval performs no approval write. ([#100](https://github.com/xeonvs/open-code-review-toolkit/issues/100))
- Recover an ambiguous GitLab inline create only from one complete author-bound marker match, without retrying or falling back, and track recovered draft/discussion identities for exactly-once publication and baseline-guarded rollback. ([#101](https://github.com/xeonvs/open-code-review-toolkit/issues/101))

### 🧩 Rules

- Target checksum-verified Open Code Review 1.9.6 after qualifying 1.9.6. ([#105](https://github.com/xeonvs/open-code-review-toolkit/issues/105))


## 0.6.2 - 2026-08-17

### 🚀 Features

- Target checksum-verified Open Code Review 1.9.5 and expose its aggregate review-token budget as an explicit synthetic GitLab CI setting while preserving partial findings and incomplete-coverage reporting. ([#93](https://github.com/xeonvs/open-code-review-toolkit/issues/93))

### 🐛 Bug Fixes

- Verify development TestPyPI PEP 740 attestations against the exact `testpypi.yml` publisher and artifact subjects, and isolate repeated registry verification by version so stale artifacts cannot enter install evidence. ([#93](https://github.com/xeonvs/open-code-review-toolkit/issues/93))

### 🧩 Rules

- The recommended OCR built-in rules now add Swift-specific review guidance and exclude conventional Swift test files by default. ([#93](https://github.com/xeonvs/open-code-review-toolkit/issues/93))


## 0.6.1 - 2026-08-15

### 🚀 Features

- Add top-level `ocr-ci --version` reporting from the installed package version metadata. ([#88](https://github.com/xeonvs/open-code-review-toolkit/issues/88))
- Expose bounded redacted merge-request title, description, labels, and source-branch context as untrusted invocation evidence while blocking automatic approval for runs that admit mutable author-controlled intent. ([#89](https://github.com/xeonvs/open-code-review-toolkit/issues/89))
- Target checksum-verified Open Code Review 1.9.4 after human qualification of its unchanged JSON result contract and terminal-only session correlation output. ([#90](https://github.com/xeonvs/open-code-review-toolkit/issues/90))

### 🐛 Bug Fixes

- Derive every release URL and wheel path in the synthetic GitLab example from its single toolkit version pin. ([#86](https://github.com/xeonvs/open-code-review-toolkit/issues/86))
- Use the current protected GitLab target commit for repository-owned OCR rules, accepted decisions, and project guidance without changing the forge-defined review range. ([#87](https://github.com/xeonvs/open-code-review-toolkit/issues/87))
- Prioritize changed templates on both immutable review refs before unchanged inventory, preserving typed template evidence under the existing bounded fact limits. ([#88](https://github.com/xeonvs/open-code-review-toolkit/issues/88))

### 📖 Documentation

- Adopt Contributor Covenant 2.1 with a confidential conduct-reporting route and links from the public contributor documentation. ([#86](https://github.com/xeonvs/open-code-review-toolkit/issues/86))
- Add repository-specific OpenSSF Scorecard and CodeQL status badges to the README. ([#91](https://github.com/xeonvs/open-code-review-toolkit/issues/91))


## 0.6.0 - 2026-08-14

### 🚀 Features

- Improve repository-aware reviews and their GitLab result presentation:

  - Add target-branch structured accepted decisions and nested project guidance through the existing read-only evidence MCP, with deterministic scopes, applicability, staleness, precedence, and self-authorization safeguards.
  - Isolate malformed or oversized policy entries, preserve global root guidance when changed-path identity is empty, and keep complete multibyte or redaction-expanded policy values within persistence and MCP budgets.
  - Separate collection and persistence responsibilities into explicit internal packages while retaining the supported evidence API and one collector/store/MCP lifecycle.
  - Preserve source provenance when semantic facts collide, reject ambiguous post-redaction mappings, validate snapshot indexes before serialization, and make atomic store replacement durable where the platform supports directory synchronization.
  - Combine review health and finding publication into one clear outcome line while preserving warning, incomplete-coverage, posting-limit, suppression, and failure states, and add opt-in closed-enum Shields badges for individual GitLab findings with a private-safe text fallback.

  ([#81](https://github.com/xeonvs/open-code-review-toolkit/issues/81))
- Target checksum-verified Open Code Review 1.9.3 after adjacent compatibility qualification. ([#82](https://github.com/xeonvs/open-code-review-toolkit/issues/82))

### 📖 Documentation

- Document the repository threat model and security-review calibration so contributors, researchers, and automated security scans share the same assets, attacker capabilities, trust boundaries, and reportability context. ([#81](https://github.com/xeonvs/open-code-review-toolkit/issues/81))

### Security

- Scope the destructive GitHub Actions storage permission to the cleanup job, and harden repository policy evidence against Markdown delimiter injection, irrelevant-guidance saturation, forged schema-v3 provenance/applicability, and legacy trust-label confusion. ([#81](https://github.com/xeonvs/open-code-review-toolkit/issues/81))


## 0.5.0 - 2026-08-12

### 🚀 Features

- Add a bounded ecosystem-adapter layer plus framework and template evidence plugins for Jinja2, Go web frameworks, Symfony/PHP, and React/TypeScript, including unambiguous root components, applicability-aware Go replacements, include-graph completeness, fail-closed provider isolation, scoped coverage, and first-class redacted delta queries through the built-in evidence MCP. ([#77](https://github.com/xeonvs/open-code-review-toolkit/issues/77))
- Target checksum-verified Open Code Review 1.9.2 after adjacent compatibility qualification. ([#78](https://github.com/xeonvs/open-code-review-toolkit/issues/78))

### 🐛 Bug Fixes

- Make stable release recovery idempotent across private draft Releases, already-published registry artifacts, and exact issue-receipt comment readback, while binding release notes, assets, and issue evidence to their validated file descriptors. ([#76](https://github.com/xeonvs/open-code-review-toolkit/issues/76))

### 🧩 Rules

- Make Jinja and Twig templates reviewable through explicit additive includes and template-specific rules in the synthetic GitLab rules pack. ([#77](https://github.com/xeonvs/open-code-review-toolkit/issues/77))


## 0.4.7 - 2026-08-11

### 🚀 Features

- Add default-on `OCR_AUTO_APPROVE` for conservative, exact-SHA GitLab approval after every current review note publishes, with an explicit fail-closed opt-out and bounded status readback.
  Limit eligibility to complete manifest-backed reviews with at most three low-severity style, documentation, or maintainability findings, while preserving every existing approval when a later review is ineligible or disabled. ([#71](https://github.com/xeonvs/open-code-review-toolkit/issues/71))
- Target checksum-verified Open Code Review 1.9.1 after qualifying 1.9.0 through 1.9.1. ([#72](https://github.com/xeonvs/open-code-review-toolkit/issues/72))

### 🐛 Bug Fixes

- Publish an actionable GitLab suggestion only when `existing_code` proves that the replacement applies to one contiguous range in the immutable reviewed head.
  Retain the explanatory finding, with a bounded non-sensitive omission reason, when a replacement is stale, malformed, multi-region, diff-prefixed, or otherwise unverifiable. ([#70](https://github.com/xeonvs/open-code-review-toolkit/issues/70))

### 📖 Documentation

- Document the established evidence and MCP architecture, reconcile the completed 0.4.6 lifecycle and remaining backlog with current code, and index archived execution history by stable release tag.
  Make the release pull request the final repository mutation while exact-tree authorization, registry and provenance verification, an immutable machine-readable receipt, and idempotent issue closure prove external delivery after merge. ([#69](https://github.com/xeonvs/open-code-review-toolkit/issues/69))

### 🧩 Rules

- The recommended OCR built-in rules and reviewable-file allowlist now include Nim source, script, and package files. ([#73](https://github.com/xeonvs/open-code-review-toolkit/issues/73))


## 0.4.6 - 2026-08-08

### 🚀 Features

- Target checksum-verified Open Code Review 1.8.10 after reviewing the complete 1.8.9 through 1.8.10 compatibility chain; valid toolkit CLI, result, MCP, configuration, and GitLab contracts remain compatible. ([#66](https://github.com/xeonvs/open-code-review-toolkit/issues/66))


## 0.4.5 - 2026-08-05

### 🚀 Features

- Target checksum-verified Open Code Review 1.8.8 after reviewing the complete 1.8.7 through 1.8.8 compatibility chain and recording per-run provider/model and result-identity capabilities. ([#61](https://github.com/xeonvs/open-code-review-toolkit/issues/61))

### 🔧 Refactoring

- Qualify consecutive OCR patch releases as one ordered chain, keeping adjacent release comparisons separate from the currently tested baseline and preparing an automatic update only when every release is safe. ([#60](https://github.com/xeonvs/open-code-review-toolkit/issues/60))

### 🧩 Rules

- Accept OCR 1.8.8's Nix and Haskell allowlist and built-in rule support as an effective review-scope expansion; toolkit evidence-pack backlog items remain separate and unfinished. ([#61](https://github.com/xeonvs/open-code-review-toolkit/issues/61))


## 0.4.4 - 2026-08-03

### 🚀 Features

- Redesign GitLab summaries around independent review health, published findings, and bounded failed-file coverage diagnostics, with aggregate finding emoji and operational metadata under technical details. ([#42](https://github.com/xeonvs/open-code-review-toolkit/issues/42))

### 🐛 Bug Fixes

- Represent scoped evidence completeness explicitly, distinguish static, dynamic, and executable Ansible inventory sources, collect supported recursive role defaults and vars without execution, and omit exact no-op suggestions while retaining their findings. ([#41](https://github.com/xeonvs/open-code-review-toolkit/issues/41))


## 0.4.3 - 2026-08-03

### 🚀 Features

- Target checksum-verified Open Code Review 1.8.6, support its versioned run manifest, keep one compatibility issue per upstream version with release-change context and bounded transient download retries, and bound GitHub Actions cache, artifact, and log retention. ([#49](https://github.com/xeonvs/open-code-review-toolkit/issues/49))

### 🧩 Rules

- Adopt OCR 1.8.6 default review exclusions for snapshots, testdata, fixtures, and generated files. ([#49](https://github.com/xeonvs/open-code-review-toolkit/issues/49))


## 0.4.2 - 2026-07-31

### 🚀 Features

- Qualify OCR 1.8.3 after its per-file terminal-state and Cobra CLI changes, recommend it with exact checksums, and retain the existing toolkit result, command, and rules contracts. ([#38](https://github.com/xeonvs/open-code-review-toolkit/issues/38))


## 0.4.1 - 2026-07-31

### 🚀 Features

- Qualify OCR 1.8.1 and 1.8.2, recommend OCR 1.8.2 with exact checksums, and preserve findings and usage metadata when OCR returns a token-budget-limited partial review. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))

### 🐛 Bug Fixes

- Authenticate scheduled GitHub release-metadata checks without forwarding credentials to public asset downloads, preventing anonymous API rate limits from interrupting compatibility monitoring. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))

### 📖 Documentation

- Use conditional emoji headings in changelogs and append an exact comparison link to GitHub Release notes. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))

### 🧩 Rules

- **OCR allowlist:** Add Prisma schema review support from OCR 1.8.1. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))
- **OCR built-in rules:** Add PHP and Composer review guidance from OCR 1.8.2. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))
- **Toolkit rules:** `examples/gitlab/rules.json` is unchanged; integrations receive these additions by updating OCR rather than copying a new toolkit rules file. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))
- **OCR built-in rules:** Add comprehensive Go review guidance from OCR 1.8.1. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))
- **OCR allowlist:** Add Protocol Buffers (`.proto`) review support from OCR 1.8.2. ([#35](https://github.com/xeonvs/open-code-review-toolkit/issues/35))


## 0.4.0 - 2026-07-31

### Features

- Add the repository evidence architecture for OCR reviews:

  - collect schema-versioned facts and immutable base/head deltas through bounded Git reads;
  - prepare private evidence, compact bootstrap, and composed MCP configuration automatically in `ocr-ci review`;
  - expose detailed context on demand through the built-in read-only evidence MCP instead of embedding legacy Markdown;
  - preserve Ansible Galaxy role and collection declarations, optional sources and versions, and bounded requirement includes as typed immutable evidence with explicit degradation diagnostics;
  - preserve Python declarations, runtime constraints, dependency groups, recursive requirements includes, and resolved uv, Poetry, Pipenv, and standardized lock facts as bounded typed evidence available through the built-in MCP;
  - require Python 3.12 or newer for toolkit 0.4 while retaining tested support through Python 3.14;
  - preserve JavaScript runtime and package-manager constraints, scoped package declarations, and resolved npm, Yarn, and pnpm lock facts as bounded typed evidence;
  - preserve Go module identity, language and toolchain declarations, direct/indirect requirements, replacements, exclusions, and resolved `go.sum` checksums as bounded typed evidence;
  - preserve Composer/PHP package identity, production/development links, virtual-platform constraints, safe repository-source classifications, resolution policy, and resolved lock metadata as bounded typed evidence;
  - preserve application and infrastructure version pins, nested container images, and Ansible role vars as bounded typed evidence with safe exclusions and immutable deltas; and
  - bind a safe review-time MCP-use receipt to the private OCR result and report independently configured servers that OCR actually used while omitting unused servers and sensitive connection details.

  ([#30](https://github.com/xeonvs/open-code-review-toolkit/issues/30))

### Bug fixes

- Improve GitLab review summaries:

  - distinguish skipped, clean, warning, error, and finding outcomes;
  - omit zero-value counters that do not help the reviewer;
  - add severity and category emoji that can be disabled through configuration;
  - refresh the development toolchain and immutable GitHub Actions pins, and cover every supported Python minor in CI;
  - negotiate the MCP 2025-11-25 revision used by Open Code Review 1.8.0 while retaining the older supported revisions;
  - launch the built-in evidence MCP through the toolkit's current Python installation so reviews do not depend on the caller's executable search path;
  - keep evidence records and deltas recursively immutable, and revalidate persisted values, metadata, diagnostics, and limits before serving them through MCP;
  - preserve semantic dependency and infrastructure facts across supported Ansible, Python/Poetry, JavaScript, Go, Composer, lockfile, URL, variable, tag, and digest variants, with explicit bounded-traversal notices;
  - harden evidence parsing and persistence against type-confused JSON, unusual Git paths, nested manifest variants, duplicate identities, descriptor reuse, and provider-controlled summary text;
  - keep repository evidence snapshots, private artifacts, bootstrap diagnostics, MCP requests, immutable OCR refs, result reads, and fallback Markdown safe and atomic at their trust boundaries;
  - bind evidence and GitLab remap reads to authenticated Git objects despite repository replacement refs or inherited Git configuration, and bound existing OCR configuration before parsing it; and
  - add a pinned, history-aware local Gitleaks gate so secret-shaped content is rejected before branch publication as well as in CI.

  ([#30](https://github.com/xeonvs/open-code-review-toolkit/issues/30))


## 0.3.1 - 2026-07-28

### Features

- Qualify Open Code Review 1.8.0 as the tested and recommended baseline, add native HTTPS Streamable HTTP MCP servers with environment-backed headers while preserving stdio fallback, and run OCR through a private-artifact wrapper that emits bounded redacted failure diagnostics to CI logs without posting. Repair interrupted package metadata only inside the disposable quality environment and avoid repeated synchronization noise. ([#24](https://github.com/xeonvs/open-code-review-toolkit/issues/24))


## 0.3.0 - 2026-07-28

### Features

- Add a bounded Bandit security gate and checksum-verified OCR compatibility qualification without automatic upstream upgrades. ([#19](https://github.com/xeonvs/open-code-review-toolkit/issues/19))

### Documentation

- Correct roadmap dependencies and rollout invariants for external MCP, repository evidence, compact bootstrap, and framework selection. ([#17](https://github.com/xeonvs/open-code-review-toolkit/issues/17))


## 0.2.1 - 2026-07-27

### Features

- Target Open Code Review 1.7.17 in preflight validation and the checksum-pinned GitLab CI example. ([#12](https://github.com/xeonvs/open-code-review-toolkit/issues/12))

### Documentation

- Document the durable toolkit strategy, milestone roadmap, and reconciled implementation backlog. ([#13](https://github.com/xeonvs/open-code-review-toolkit/issues/13))


## 0.2.0 - 2026-07-21

### Features

- Target Open Code Review 1.7.14 in preflight validation and the checksum-pinned GitLab CI example. ([#11](https://github.com/xeonvs/open-code-review-toolkit/issues/11))
- Replace the ambiguous `/ocr keep` and `/ocr skip` discussion replies with `/ocr resolve` and `/ocr suppress`, preserve human-owned deduplication, and document the complete GitLab review lifecycle for developers and CI operators. ([#8](https://github.com/xeonvs/open-code-review-toolkit/issues/8))

### Bug fixes

- Allow stable release verification to coexist with previously published development builds of the same base version on TestPyPI. ([#10](https://github.com/xeonvs/open-code-review-toolkit/issues/10))
- Treat ordinary merged pull requests as a successful no-op in the production release workflow while keeping release-branch authorization fail-closed. ([#7](https://github.com/xeonvs/open-code-review-toolkit/issues/7))

### Security

- Mark every source-distribution smoke install as hash-required while retaining the no-dependency boundary, and document the single-maintainer security posture and Scorecard triage policy. ([#6](https://github.com/xeonvs/open-code-review-toolkit/issues/6))

### Documentation

- Reduce the routine Ubuntu CI matrix to the supported Python 3.10 and 3.14 endpoints, matching the macOS matrix. ([#10](https://github.com/xeonvs/open-code-review-toolkit/issues/10))
- Document accepted project decisions, their optional `ocr-accept` marker convention, and the guard that prevents a merge request from whitelisting its own findings. ([#11](https://github.com/xeonvs/open-code-review-toolkit/issues/11))


## 0.1.0 - 2026-07-20

### Features

- Publish one deterministic, checksum-verified TestPyPI development build after every merge into `main`, with bounded registry downloads and idempotent reruns. ([#4](https://github.com/xeonvs/open-code-review-toolkit/pull/4))
- Target Open Code Review 1.7.13 in preflight validation and the pinned GitLab CI example. ([#4](https://github.com/xeonvs/open-code-review-toolkit/pull/4))
- Support and continuously test Python 3.14 while retaining Python 3.10-3.13 compatibility. ([#4](https://github.com/xeonvs/open-code-review-toolkit/pull/4))
- Publish reproducible 0.1.0 distributions to TestPyPI and PyPI with exact hash verification, provenance attestations, and immutable GitHub Release assets.
- Introduce the standalone `ocr-ci` toolkit with safe context generation, GitLab posting, runtime configuration, MCP configuration, and preflight checks.

### Bug fixes

- Bind production release smoke tests to the exact reviewed wheel and sdist hashes, with bounded HTTPS downloads from TestPyPI and PyPI. ([#4](https://github.com/xeonvs/open-code-review-toolkit/pull/4))
- Use `OCR_REVIEW_LANGUAGE` as the single safe language setting for OCR configuration and generated review context, with English as the default and Russian as an explicit option. ([#4](https://github.com/xeonvs/open-code-review-toolkit/pull/4))
- Preserve bounded context and version discovery with a 7,950-character ceiling, improve provider billing classification, and prevent cross-file remapping of findings that already name a path. ([#3](https://github.com/xeonvs/open-code-review-toolkit/pull/3))

### Security

- Require secure credential endpoints, block unsafe GitLab redirects, redact secret-shaped environment values, and reduce GitHub Actions credential persistence and permissions. ([#3](https://github.com/xeonvs/open-code-review-toolkit/pull/3))

### Documentation

- Document the checksum-verified TestPyPI prerelease path used before the public stable release. ([#2](https://github.com/xeonvs/open-code-review-toolkit/pull/2))


# Changelog

Changes for each release are assembled from `changelog.d/` by Towncrier.
