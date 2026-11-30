# Execution Plans

## Active Plan: Toolkit 0.16.0 — GitLab telemetry and local review recovery

plan_schema_version: 2
Status: done
Release classification: release-required
Target release: 0.16.0
Next development marker: 0.17.0
Last Updated: 2026-11-30

### Goal

Restore the complete local GitLab review report, qualify the recommended OCR and address issues #335–343. Land collection, metrics, presentation, publication safety, installation and local review recovery in independently reviewable commits. Pause after the draft feature PR. Keep real reports and acceptance evidence private.

| Reader question | Reference and source | Implementation and acceptance |
| --- | --- | --- |
| Where did completion change? | Within-project comparison, mature cohorts, ten MR on each side | Overview links pooled and per-project results, sample sizes and timing distributions. |
| Where does review stall? | Opening, assigned action, author response, merge, subsequent revisions | Show stage distributions, time to merge, inactivity and size strata. Confirm original boundaries on synthetic MR. |
| When was the bot active? | UTC profile-event calendar, seven weekdays per week | Preserve the discrete intensity scale and action breakdown. Distinguish unavailable from zero. |
| Was a review actually delivered? | CI attempts, terminal publications, partial DLP, reviewed revisions | Follow discrepancies into named MR and reconcile project totals with aggregate JSON. |
| Which signals and costs were observed? | Daily results, admitted tool and MCP counters, model and usage observations | Linked series and tables distinguish missing coverage from zero. Check both languages and anonymization offline. |

Current work includes recoverable glab reads and private per-MR resume (#335), qualification and storage isolation for OCR 1.14.5 (#336), and report parity. Verify installed collection, interrupted updates and browser tasks at 1024, 1280 and 1440 pixels. Review each commit and the assembled range, run quality, secrets, dependency and security checks, and attach the self-review diagram to the draft. After owner resume, follow the protected release and receipt lifecycle.

### Incoming issue investigation

| Issue | Confirmed boundary | Proposed correction and exit check |
| --- | --- | --- |
| #337 | The normalized credential detector rejects a value-free C# lambda in the literal-code sink. | Follow the finding through source verification, publication and audit replay. Distinguish lambda syntax from assignment, require source proof for ambiguous expressions and retain detection of embedded credentials. Compare renamed parameters, named arguments, real assignments and mixed prose/code. |
| #338 | The normalized phone detector rejects syntactically valid loopback and private IPv4 literals. | Parse the exact address span, including URL authority, optional port and CIDR. Protect only validated address digits from the phone detector. Preserve independent evidence for adjacent phone numbers, URL credentials and operator-forbidden values. Replay prose and source cases in the private DLP audit and through posting. |
| #339 | Filtering reconstructs the result and drops the native token summary. | Carry only admitted bounded usage counters through the partial publication projection and its receipt. Reject invalid and contradictory counts. Round-trip a filtered field through the actual formatter, collector and model-cost coverage, with an independent partial approval outcome. |
| #340 | The binary download shares a 120-second wall limit with much smaller metadata files. | Give the binary a bounded long-transfer deadline and stalled-transfer detection. Keep HTTPS and exact SHA verification before execute. Exercise a delayed transfer, stalled transfer, retry and wrong digest with a local server. |
| #341 | The wrapper prohibits native resume and deletes its private runtime home. | Qualify private local checkpoints against identical immutable refs, selected inputs, model/runtime, effective rules, context, DLP and operator scope. Keep credentials, raw payloads and other native sessions outside saved state. A synthetic 3/17 partial must resume with 3 reused and 14 actually requested; changed inputs must start fresh. |
| #342 | A changed head invalidates an ordinary review run. Per-file identity alone cannot establish equivalent cross-file context. | Design opt-in local reuse separately from same-head continuation. Identify per-file and shared inputs, invalidate affected dependants conservatively, revalidate carried findings and label their origin. Prove 15/17 reuse for an isolated two-file edit and full invalidation on shared rule or context changes. Require an ordinary full run for pre-push acceptance. |
| #343 | OCR emits a numeric retry delay. Its SDK completes retries before the wrapper sees the result. | Toolkit renders bounded terminal delays. The [issue comment and candidate upstream patch](https://github.com/xeonvs/open-code-review-toolkit/issues/343#issuecomment-7284159466) document the native boundary and a gateway workaround. The isolated SDK test observed one request on explicit exhaustion. The release uses the unmodified qualified binary. |

### Completed Baseline State

For same-head recovery (#341), an explicit continuation with Analysis stops before a model call. The native core rejects this combination. For changed-head review (#342), requesting Analysis runs one fresh review over the operator's entire selected range. Native Analysis inherits file exclusions, so incremental narrowing would change its scope. The opted-in full run can establish the private baseline from its primary file review for a later changed-head review. Recompute Analysis whenever requested. Apply both decisions after resolving CLI and environment options. On quota exhaustion (#343) preserve the operator's recovery choice. Do not relaunch a review automatically. Compare the incremental path on successive toolkit revisions and use a separate full review with diagram and Analysis as the pre-push gate.

The existing [upstream quota fix](https://github.com/alibaba/open-code-review/pull/2114) reduced six requests to one on the explicit exhaustion case in an independent loopback test. Ordinary throttling retried successfully in both revisions. [Toolkit issue follow-up](https://github.com/xeonvs/open-code-review-toolkit/issues/343#issuecomment-7284956288).

Wheel and sdist collection and bilingual offline rendering passed with the project coverage charts included. Chrome verified twelve width, language and privacy combinations, including order after sorting, chart navigation, calendar details and MR links. The DLP audit replayed the lambda and loopback URI examples in an isolated synthetic Git repository.

The installer accepted a progressing 256,000-byte HTTPS download that took over 124 seconds. It retried a stalled download and verified the digest before accepting the retry. A wrong digest failed.

With the official OCR binary and a loopback model service, the same-commit retry sent the remaining 14 of 17 files after three completed. The changed-commit scenario with two independent edits reused 15 files. When two other groups depended on the changes or performed broad searches, it reused 13. On the toolkit's own code, a full review completed Analysis and saved its baseline. The one reviewed file had unverified dependencies, so the follow-up must check it again.

Both recovery modes passed their native consumer tests on the official Darwin arm64 and Linux amd64 executables. The changed-commit run on toolkit code rechecked both selected files and reported zero reused. The resulting review identified an IPv4 port boundary defect; targeted regressions reproduced it before the fix. Worktree acceptance covers switching branches and returning, a linked detached checkout, and discarding only that checkout's private state.

The full local OCR review covered 68 selected files, generated the diagram and returned a partial Impact Analysis. Its findings drove corrections to recovery, DLP, qualification and reporting. A subsequent full review completed all 72 selected files, produced an admitted diagram and declared partial Analysis. Follow-up acceptance uses only the changed code. With the official binary and a controlled provider, a diagram and Analysis run covered 17 files. The next file-only review carried 14 and requested three. Ordinary Git staging in four worktrees excluded the persistent caches. A separate staging test ran while the transient evidence directory was in use. Codex Security rejected both the worktree and a clean clone before creating a scan ID. The owner authorized a draft push after local checks and requires the scan before merge. The draft pause was honored. The release PR updates the GitLab example.

### Plan Origin

plan_mode_approved

### Requested Scope

Restore the bilingual offline report, integrate the qualified OCR core, address issues #335–343 and deliver Toolkit 0.16.0 through the protected release workflow.

### Requirement Traceability

| Requirement | Outcome | Queue | Status |
| --- | --- | --- | --- |
| REQ-001 | Recover interrupted collection and restore report coverage, metrics and visualizations | WQ-01 | `done` |
| REQ-002 | Qualify OCR, correct DLP boundaries and retain partial usage | WQ-02 | `done` |
| REQ-003 | Bound slow downloads, support private local retry and incremental review, report observable quota evidence | WQ-03 | `done` |
| REQ-004 | Complete self-review, security findings, publication and receipt reconciliation | WQ-04 | `done` |

### Explicit Non-Goals

PR-Agent historical comparisons and downstream modifications to the native OCR executable are outside this release.

### Constraints

Private reports, caches and raw scan artifacts stay outside public deliverables. Preserve the observed populations and distinguish partial measurements. Keep user-facing guidance independent of release numbers except where a specific pin or migration matters.

### Inputs And Sources

Feature review: https://github.com/xeonvs/open-code-review-toolkit/pull/344. The issue investigation and qualification used these sources:

- https://github.com/alibaba/open-code-review/pull/2114
- https://github.com/xeonvs/open-code-review-toolkit/issues/343#issuecomment-7284159466
- https://github.com/xeonvs/open-code-review-toolkit/issues/343#issuecomment-7284956288

### User Decisions And Answers

The owner selected 0.16.0, required diagram and Analysis review before draft, then authorized the protected release sequence after security findings and CI checks are addressed.

### Current Work Queue

| Item | Work | Requirements | Status |
| --- | --- | --- | --- |
| WQ-01 | Complete telemetry collection, reporting and offline acceptance. | REQ-001 | `done` |
| WQ-02 | Verify OCR compatibility, DLP precision and partial output. | REQ-002 | `done` |
| WQ-03 | Verify opt-in recovery and update operator guidance. | REQ-003 | `done` |
| WQ-04 | Address security findings, verify feature merge and TestPyPI development publication, prepare release metadata and hand off to release CI. | REQ-004 | `done` |

### Locked Decisions

Opt-in local reuse requires trustworthy inputs and separate evidence for the selected executable. The reporter consumes observable Toolkit and GitLab data. Provider-specific pricing inputs remain private.

### Verification

Compare report metrics on synthetic observations, exercise wheel and sdist entry points, verify real native reuse, check the feature branch with OCR and Codex Security, and inspect protected CI on the exact head.

### Latest Validation Results

On 2026-11-30 all 17 protected feature checks passed at `43aff77`. Feature PR #344 merged at `bf9f0ed`. The [TestPyPI development run](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/46500012091) published and verified the wheel and sdist for `0.16.0.dev152`. Focused native tests exercised local review, GitLab posting and MCP. A follow-up self-review covered the eight changed files. Regression tests checked Git worktree isolation, private destination rejection, dynamic Python loader detection and telemetry snapshot refresh.

The local Codex Security scan examined all 120 files through `cc2ee4c`. It identified two low-severity findings. The corrections make dynamic loaders ineligible for stale incremental reuse and place working artifacts in the Git administrative directory. Import resolution has a shared work budget. Report timings consume whole GitLab system actions, and the guide explains when resumed collections observed mutable discussions. The Ubuntu integration failure with a leading hyphen in a generated context ID was reproduced and corrected.

### Risks And Recovery

When GitHub cannot allocate a hosted runner, retry the affected job. When verification identifies a product defect, fix the owning layer and check the new commit before merge. The previous stable release remains available throughout preparation.

### Resume Point

No repository implementation remains. This archive records the prepublication handoff.

### Plan Fidelity Check

REQ-001 through REQ-004 cover the accepted reporting, compatibility, security, local recovery and publication requirements. The issue and parity tables retain the original investigation and acceptance details.

### Reconciliation Check

The draft pause was honored. Release planning uses the published core and preserves external verification as an explicit delivery stage.

### Closure Gate

The protected feature merge and verified development publication cover the accepted implementation. The release PR carries the stable and next development markers, reproducible build epoch, nine authorized issues, changelog, qualified GitLab example and archived plan.

### Post-Close Delivery

Stable publication and independent readback are outside the closed repository plan. Release CI verifies the stable registry artifacts, provenance, tag and immutable receipt before closing the issues. The operator then reconciles the external state and removes release-owned temporary resources.

### Handoff Notes

No in-scope work remains.

## Recently Completed

- [x] 2026-11-28: Completed Toolkit 0.15.2 — CI outcome DLP, OCR qualification, Analysis and local telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-11-28-toolkit-0-15-2-ci-outcome-dlp-ocr-qualification-analysis-and-local-telemetry.md).
- [x] 2026-11-16: Completed Toolkit 0.15.1 — evidence diagnostics and rejection cleanup; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-1-evidence-diagnostics-and-rejection-cleanup.md).
- [x] 2026-11-16: Completed Toolkit 0.15.0 — complete evidence, .NET and numeric DLP; [full archived plan](docs/engineering/execution_history/plans/2026-11-16-toolkit-0-15-0-complete-evidence-net-and-numeric-dlp.md).
- [x] 2026-11-12: Completed Toolkit 0.14.8 — OCR 1.13.8, provider HTTP and first integration; [full archived plan](docs/engineering/execution_history/plans/2026-11-12-toolkit-0-14-8-ocr-1-13-8-provider-http-and-first-integration.md).
- [x] 2026-11-10: Completed Toolkit 0.14.7 — OCR 1.13.7, recoverable diagrams and private diagnostics; [full archived plan](docs/engineering/execution_history/plans/2026-11-10-toolkit-0-14-7-ocr-1-13-7-recoverable-diagrams-and-private-diagnostics.md).
- [x] 2026-11-06: Completed Internal engineering cycle corrections; [full archived plan](docs/engineering/execution_history/plans/2026-11-06-internal-engineering-cycle-corrections.md).
- [x] 2026-11-06: Completed Toolkit 0.14.6 — OCR 1.13.6, DLP precision and efficient delivery; [full archived plan](docs/engineering/execution_history/plans/2026-11-06-toolkit-0-14-6-ocr-1-13-6-dlp-precision-and-efficient-delivery.md).
- [x] 2026-11-04: Completed Toolkit 0.14.5 — DLP precision, OCR qualification and maintenance quality; [full archived plan](docs/engineering/execution_history/plans/2026-11-04-toolkit-0-14-5-dlp-precision-ocr-qualification-and-maintenance-quality.md).
- [x] 2026-10-31: Completed Toolkit 0.14.4 systematic DLP corrections and diagram source validation; [full archived plan](docs/engineering/execution_history/plans/2026-10-31-toolkit-0-14-4-systematic-dlp-corrections-and-diagram-source-validation.md).
- [x] 2026-10-30: Completed Toolkit 0.14.3 source-aware DLP and private corpus audits; [full archived plan](docs/engineering/execution_history/plans/2026-10-30-toolkit-0-14-3-source-aware-dlp-and-private-corpus-audits.md).
