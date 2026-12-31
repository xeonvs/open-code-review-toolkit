# Review signal ownership

This matrix carries the completed BL-017 ownership decision forward to the
current receipt. It separates provider/review telemetry from the toolkit's
deterministic control-plane receipts. It is an ownership map, not a new
telemetry API.

The v0.12 receipt v10 was the earlier publication-accounting boundary. Its
closed counts remain historical readback data; current provider writes require
the independently bound review identity, native range and separate freshness checks.

## Source-to-signal matrix

| Signal | Authoritative source | Toolkit projection | Privacy and authority boundary |
| --- | --- | --- | --- |
| Discarded stubs | Whole comment content at posting | Count in job log and localized summary | Excluded from publication and severity counts. Original findings remain in approval input and any discard blocks approval. |
| Draft fallback reasons | Reviewed GitLab version and local Git range | Review-wide counts in notes and telemetry, capped path examples in the job log | Missing files may indicate a diff limit. Classification cannot authorize fallback or change approval. |
| Live progress | Runner phases, monotonic clock, verified dispatch preview, bounded evidence counters and run-bound native file checkpoints | Optional stderr milestones and 30-second updates with a separate checkpoint line | Counts are provisional. No native diagnostics, model content, paths, coverage decisions or approval signals. |
| GitLab posting timing | Monotonic `ocr-ci post` stages and request attempts at the posting and freshness HTTP boundaries | One aggregate stderr line with exclusive stage durations, attempts and GET backoff | Counts and durations only. Approval polling time belongs to its stage. The line carries no publication outcome or authority. |
| Job timing observations | Verified GitLab job metadata and explicitly opted-in trace reads | Total pre-start wait and its validated queue split. Numeric toolkit milestones, waits, store measurements and posting partitions appear in private state and offline aggregates. | The residual wait can have several causes. Trace counters carry no authority. The matching job identity stays in private state and trace text is discarded. |
| Stopped or refused review spend | Closed `review-spend` line from GitLab review or posting | Verified job traces contribute one outcome, reason and optional token total per job to offline Operations. Retries contribute by their own job identity. | Unavailable usage stays unknown. The trace contributes no publication authority, and the report exposes neither raw trace text nor job identity. |
| Primary automatic approval refusal | Toolkit policy's primary declaration in a verified bot summary | One allowlisted reason per refusal from Technical details. Unknown published reasons count as Other. | Additional blockers and guide text do not enter the primary count. The projection cannot grant approval. |
| Offline pricing | Recorded review model, dated operator assumption, or current project setting, combined with priceable usage and catalog rates | Source and coverage accompany estimated costs. | A recorded model takes precedence. A rejected identity prevents estimates from fallback. The report cannot infer why a setting or rate was unavailable. |
| Workspace snapshot | Locked Git capture and verified native preview | Private `ocr.workspace/v1` JSON records the base, synthetic child, explicit file count and nested result. The local report identifies the base. | No reusable checkpoint or publication authority. Either the schema or the workspace marker blocks posting, including after failure. |
| Local Analysis decision | Pinned Git change, statically recognized declarations and callers, explicit mode, budget and reuse request | `toolkit_analysis_advice`, the pre-dispatch explanation and local Markdown use the same decision. Actual Analysis counters remain separate. | No raw paths, claims or inferred prices. Uncertainty cannot trigger automatic spending. Advice never changes selection or grants approval. |
| GitLab file history | Signed clean-file chain with verified exclusions for off and metadata, plus MR intent readback for metadata. Protected enriched jobs verify group observations and exact post readback. | The MR reports a narrowed selection and whether parent proof survived. Offline telemetry requires matching counts and blocked approval. Enriched recording alone has no skip count. | Exclusions remain outside native completion. Lost parent proof blocks partial success. An optional export failure after confirmed delivery never retries publication. |
| Local file history | Verified native completion, finding presence before filtering, stable rules and primary publication admission | Eligibility precedes delivery. The writer confirms persistence on stderr and supplies the final Markdown outcome and JSON `toolkit_incremental.history_save`. Missing or pending confirmation is inconclusive. | A marked identity requires separate group proof, exact native continuation or fresh work. History alone cannot restore findings or authorize approval. |
| Local preview | Native selection, immutable range, resolved Review limits and checked workload partition | `ocr-preview/v1` or localized text with limit sources, overrides, expected tool cap, fresh counts, candidates and unverified checks. | No history writes, report delivery or approval authority. Repeat checks at dispatch. |
| [Reuse readiness](../review-limits.md) | Qualified asset, Rules provenance, immutable comparison, full preview and bounded private slot | Before dispatch the session announces fresh, carried, skipped and resumed counts or returns a closed refusal code through stderr, console and Markdown. | No raw paths or Rules in refusals. Eligibility precedes delivery. Terminal write confirmation is separate from cached group proof. |
| Filtered file history | In-memory comment positions, original manifest, immutable file keys and verified native groups | The reuse session excludes affected groups and dependent readers. Eligible identities retain their origin and finding flag. | Unknown attribution or global loss blocks fresh entries. No rejected text, group names or new location fields persist. |
| Failed local review with Analysis | Process exit, validated provider reason or failed combined review manifest | Console, private Markdown and debug summary share one closed diagnostic. A primary budget stop requires matching failure classes and the budget flag. Only an exact dispatch warning with consistent arithmetic and the caller's limit can supply the estimate and counters at dispatch. | No native prose, inferred charges, admission, retry, receipt or posting authority. |
| Partial or failed Analysis execution | Native v2 loop stop or a single consistent, recognized error | Optional `toolkit_analysis.stop_reason` supplies the console, local report and authenticated GitLab note with a fixed explanation. | Independent of declared completeness, DLP admission of the body, usage and primary coverage. Unknown signals show that the reason is unavailable. |
| [Plan transport observations](../local.md#reproduce-a-failed-analysis) | Authenticated relay exchanges and observed upstream status | The private journal records the last 32 completed exchanges. A native HTTP 400 with evidence of a local refusal alone can yield `plan_transport`. | Mixed or missing origin evidence leaves the cause unknown. A response alone cannot establish report delivery. |
| Failed local Analysis observations | Native v2 stop and error codes, admitted total usage and the requested soft limit | Private `toolkit_analysis.diagnostics` separates the loop signal, up to two closed error categories and a threshold comparison. Console and Markdown can explain coexisting signals when a single cause is unavailable. | No raw text, inferred round count, inferred cause, GitLab projection or retry authority. A missing submission is independent of Review completion. |
| Explicit plan in the runner | Immutable admitted Markdown and observed delivery to a qualified Analysis request | Private `toolkit_analysis.plan` binds the admitted SHA-256 and `reported` or `unavailable` before signing. | The state checks substantive comparison structure outside code fences, after omissions. It grants no policy, tool, approval or primary selection authority. No plan path or source field enters the receipt. |
| Analysis report edits or withholding | Mandatory Analysis DLP, protected plan matches and verified immutable selection | `toolkit_analysis.report_filter` binds the closed reason, action and optional omission count before signing. The local debug journal records fixed stage outcomes and counts. | DLP refusal takes precedence. Rendered publication and note size have their own decisions. No rejected text, value digest, path or native prose in the new diagnostic. |
| GitLab Analysis request | Live label addition, serialized job and verified bot draft | A job-bound report links the event, reservation and review identity. A recovery envelope carries only status. Authenticated readback can recover a staged report after primary delivery. | Never grants primary coverage, approval or repeated dispatch. Keep the attempt on ambiguous cleanup. |
| Separate Analysis report | Admitted text and counts signed by the current job | A bot note per MR and SHA with readback before linking and consuming a label. Both triggers share the renderer. The offline report counts the current verified note once, with its own status, reason and token coverage. | No primary telemetry, prior finding cleanup or approval authority. |
| Individual finding feedback | Verified bot discussion root, GitLab suggestions, replies and award emoji | The private snapshot stores note identity and bounded facts. The offline report shows known application status, reactions, source coverage and matching repeats. | No discussion bodies, reaction identities or inference of a fix from a resolved thread. |
| Independent assessment | Private selections in the named report | A sample-bound local export restores judgments for the same items. | No provider writes, scoring of people, automatic approval or population-wide accuracy claim. |
| Translated presentation | Packaged reporting and telemetry catalogs, shared language resolver | Render supported labels and explanations with the same validated facts. Readers recognize historical and translated outcomes, section headings and counts independent of the current locale. | Do not translate machine keys, control markers, paths or model prose. |
| Private audit MCP overlap | Isolated DLP worker, packaged schema words and the production matcher | The local scan summary, authenticated JSON and localized Markdown share aggregate counts for admitted text. Historical reports can omit the counters. | No matched values, remote calls, classification changes, telemetry or publication authority. |
| Optional change diagram | Model proposal through the fixed private output collector; runner-owned source/DLP admission | Closed mode/state/counts and one admitted typed flow/sequence candidate; deterministic Mermaid in the report | Bounded labels/conditions/references may be retained after whole-unit admission. No raw source blobs, raw Mermaid, output destination or provider-write authority. Diagram faults/omission do not change findings, coverage or approval. |
| Provider/model identity, request/session correlation, retries, latency, HTTP outcome, and cost | OCR and its configured provider telemetry | One closed job failure class, protocol details, shared status and retry counters. Uniform 404s can add a screened configured model ID and a catalog membership hint with separate guidance in the job log | Raw identities, request IDs, response text, provider codes, URLs, paths, warnings, and stderr do not enter the projection, GitLab notes, ordinary receipt, DLP signals, toolkit telemetry, or approval. HTTP detail does not prove a provider business cause. |
| Prompt, completion, cached, reasoning, and total tokens | OCR result and OCR telemetry | Closed non-negative provider-neutral token buckets in the result summary and canonical publication comparison | Unknown fields are ignored; malformed or contradictory counters are unavailable. Token counts never authorize approval or automatic routing. |
| Review effort and executed rounds | Operator-owned root `effort` config and OCR runtime | `OCR_REVIEW_EFFORT` writes one closed `low`, `medium`, or `high` setting; the toolkit does not publish inferred round telemetry | Merge-request content cannot select effort. Budget or incomplete coverage remains approval-ineligible through the existing result contract. |
| Semantic grouping, group file membership, per-group spans, and filter activity | OCR runtime and OCR telemetry | Additive private result fields may be DLP-sanitized; no group or round field enters ordinary receipt, GitLab text, fingerprints, severity, lifecycle commands, toolkit telemetry, or approval | Group labels are model-produced. Group keys are sorted changed paths, so both are untrusted and potentially high-cardinality. |
| Tool requests and MCP use | OCR result for aggregate attempts; internal evidence and federation gateway for authenticated attempts/outcomes | Private action receipt v4 counts protocol observations separately from mandatory action accounting. The ordinary receipt uses the validated action counters and content-free per-alias federation reconciliation | Protocol observations can explain an unconfirmed review in the job log. They cannot establish evidence use. Arguments, paths, queries, scopes, IDs, results, headers and content are excluded. |
| OCR read misses | Verified native failure details, the admitted review range and the exact qualified release executable | Ordinary receipt v16, job log and GitLab Technical details carry missing-file and past-end counts | A version match alone cannot discount failures for approval. The original failure count stays intact and also bounds separate diagram failures. |
| Selection, completed/reused/failed/waived coverage, and aggregate-budget stop | Toolkit immutable Git inventory, native preview and terminal manifest | Path-free counts and digest bind the ordinary partition. Qualified preview-only exclusions require a separate proof and block approval. | Incomplete, malformed, failed, waived, or budget-stopped coverage fails closed; no duplicate toolkit budget metric is needed. |
| Findings, severity, fingerprints, suppression, resolution, and repeated discussions | OCR findings plus toolkit-owned posting snapshots and human commands | GitLab discussions, summary, exact fingerprints, and closed lifecycle state | Remediation text and additive group metadata cannot change severity, prove resolution, suppress findings, or issue commands. |
| Context admission, degradation, mutation, and evidence use | Toolkit broker/store and fixed MCP receipts | Count-only receipt context/evidence state | Raw merge-request title, description, discussions, CI provider identities/payloads, rejected text, and record contents do not enter the receipt or telemetry event. |
| Current MR and policy authority identity | Authenticated GitLab provider snapshot plus bounded Git ancestry check | The ordinary receipt binds source H, diff B/version, actual target T and protected policy P independently; closed preflight and post-time stale/unavailable reasons | B..H is the review range, T code context is untrusted, and P grants review capabilities only. A newer protected P needs same-branch fast-forward proof; unprotected T never grants approval. Branch names and provider text do not enter trusted diagnostic prose. |
| Actual-target repository context | Immutable Git reader and evidence store v5 | Bounded T records served through the existing evidence MCP as `target_repository` code evidence | T neither replaces B/H/P, changes deltas or proves absence nor makes unprotected rules authoritative. An incomplete T stays explicit and cannot evict base/head/policy evidence. |
| Publication DLP and posting transaction state | Toolkit result projection and GitLab transaction owner | Stage-aware receipt state, one parseable summary marker, and one local count-only log event | OCR coverage, DLP omission and posting outcomes remain separate; source-class counts can overlap and no rejected value or location is emitted. |
| OCR compatibility qualification | Compatibility workflow and checksum-pinned evidence | Canonical issue plus bounded success or failure artifact | Public failure status contains only closed phase/reason/version/run fields. Raw qualification exceptions stay in the job log. |

## OCR telemetry privacy

OCR telemetry remains opt-in. The toolkit defaults both
`OCR_TELEMETRY_ENABLED` and `OCR_TELEMETRY_CONTENT_LOGGING` to `false` and adds
no exporter of its own.

OCR constructs group span names from sorted changed paths and attaches
group path keys, model-produced labels, file counts, round numbers, churn, and
filter counters to upstream spans and events. Disabling content logging must not
be treated as removing those identifiers: operators who enable OCR telemetry
must regard the configured exporter as receiving repository-derived,
high-cardinality data and apply their own retention, access, and redaction
policy. The toolkit does not ingest those spans or turn them into receipt,
approval, routing, or quality signals.

## Audit conclusion

The established owners already cover provider operations, completeness,
evidence use, context degradation, publication safety, posting, and approval.
The remaining data is either provider-specific telemetry already owned by OCR
or untrusted high-cardinality group data that should not be duplicated.
Therefore BL-017 concludes `no-new-layer`: the toolkit adds no exporter,
metric schema, context telemetry implementation, or automatic routing. The
bounded failure-only operator line does not reopen that conclusion.

Operators select the model directly. Workload and price estimates cannot
establish which model would have caught a missed defect. The bounded
Hypothesis campaign from BL-019 is complete. Its properties and minimized
regressions remain owned by the component test suites.

## Local reuse implementation

The single `--reuse` option coordinates three responsibilities.

- [ReuseSession](../../src/ocr_toolkit/local_reuse_session.py) selects fresh work and admits carried results.
- [Group state](../../src/ocr_toolkit/local_reuse_state.py) verifies the baseline and checkpoints and provides private storage.
- [FileReuseHistory](../../src/ocr_toolkit/local_reuse_files.py) matches completed file identities and retains their origins.

[ReuseReport](../../src/ocr_toolkit/reporting/reuse.py) preserves the
`toolkit_incremental` JSON key and `ocr.local-incremental-result/v1` schema.
The `local_review_incremental` capability identifies an existing OCR
qualification record. None of these identifiers selects a second CLI mode.
