# Execution Plans

plan_schema_version: 2

Use the [planning route](docs/development.md#planning-and-documentation-lifecycle).
For bounded work use a short entry with scope, constraints, verification and
next action. Keep formal tasks on the installed schema through closure.

## Active Plan: Toolkit 0.20.1 — GitLab file reuse and telemetry prices

Status: active
Owner: root
Last Updated: 2026-12-31
Release classification: release-required
Target release: 0.20.1

### Goal

Keep the cost of past reviews visible and explain when review history can
save work. Preserve authenticated evidence on disposable runners without
losing current findings or existing discussions. Ship only independently
qualified behavior with OCR 1.15.7.

### Plan Origin

direct_execution

### Requested Scope

Reconcile [draft #494](https://github.com/xeonvs/open-code-review-toolkit/pull/494),
[milestone 45](https://github.com/xeonvs/open-code-review-toolkit/milestone/45)
and upstream OCR against the 0.20.1 candidate. Review the accumulated local
changes for `unchanged`, fix findings and recheck all four reuse modes.
Commit the reviewed changes and qualification reconciliation locally.
Qualify OCR 1.15.7, reconcile #499, compare eight pushes and recommend
the patch for 0.20.1. Squash the draft changes, update #494 and #499,
and run Linux CI with extended reuse. No live inference or release.

### Requirement Traceability

| ID | Outcome | Queue | State |
| --- | --- | --- | --- |
| REQ-001 | Check version, upstream contracts and safety for the three original issues. | WQ-01 | done |
| REQ-002 | Prepare the milestone and draft. | WQ-02 | done |
| REQ-003 | Preserve whole dated rate sets per model and report partial refreshes (#493). | WQ-03 | done |
| REQ-004 | Explain full-review decisions separately from recording failures (#492). | WQ-04 | done |
| REQ-005 | Retain MR intent, remediation and CI context across pushes (#491). | WQ-05 | done |
| REQ-006 | Verify whole groups, reads, exclusions and large mixed-language changes (#492). | WQ-04, WQ-06, WQ-31, WQ-32, WQ-33, WQ-34 | done |
| REQ-007 | Review the combined release scope and regressions. | WQ-07, WQ-21, WQ-22, WQ-23, WQ-24, WQ-25, WQ-26, WQ-27, WQ-28, WQ-30, WQ-34, WQ-35 | in_progress |
| REQ-008 | Deliver the stable release after authorization. | WQ-08 | pending |
| REQ-009 | Preserve independently verified original work across partial runs on both clients. | WQ-05, WQ-06 | done |
| REQ-010 | Keep local reproductions and account for reporter replies. | WQ-09 | done |
| REQ-011 | Qualify OCR 1.15.4 through 1.15.7 with the existing minimum (#495, #496, #498, #499). | WQ-07, WQ-10, WQ-29 | done |
| REQ-012 | Adopt workflow 0.13.0 without displacing this plan or changing security and release ownership. | WQ-11 | done |
| REQ-013 | Compare combined multi-session delivery with full review on four synthetic pushes across all three clients. | WQ-12 | done |
| REQ-014 | Check later pushes, interruption recovery and live MR changes before integrating combined delivery. | WQ-13 | done |
| REQ-015 | Compare language-independent signals on the catalog-free narrow search over eight pushes. | WQ-14 | done |
| REQ-016 | Evaluate relaxing the addition fallback with two names in prose and independent groups. | WQ-15 | done |
| REQ-017 | Enable best-effort reuse on additions and compare eight pushes without inference. | WQ-16 | done |
| REQ-018 | Preserve independent work on pushes six and seven without losing findings or discussions. | WQ-17 | done |
| REQ-019 | Separate incidental co-mentions from dependency evidence across the eight pushes. | WQ-18 | done |
| REQ-020 | Respect read direction in enriched reuse on pushes six and seven. | WQ-19 | done |
| REQ-021 | Align fresh supplier reuse with full review across all four modes. | WQ-20 | done |

### Explicit Non-Goals

No live inference, upstream modifications, merge,
release or automatic retry in this stage. No additional CLI flag, language
catalog, CI instrumentation requirement or reliance on a persistent runner.

### Constraints

- Use the existing opt-in `--reuse`. OCR preview owns reviewability.
  Require the exact second preview, immutable objects and whole groups.
- Bind every forwarded origin to the protected job and policy, successful
  sole parent, current access, signed inventory, review inputs and posting
  readback. Stop at a missing link. Analysis always reviews all groups.
  Only primary review can seed history. Keep plan and gitlink restrictions.
- Never grant completion to an exclusion. Treat a narrowed run as partial
  and deny approval. Only a full run creates a new GitLab baseline.
- Keep external MCP results live and private. Never infer independence
  from a missing tool call, a passing test, a matching token or elapsed time.
- Retain older reads from the authenticated partial chain for vetoes only.
  Never replace conflicting signed reads. Restore each signed edge as
  a unit and require a stable caller per affected component when
  qualifying diagrams without earlier reads or with multiple edits. For an
  edited owner or unmatched thread, the alternative is to recheck every
  group except isolated singletons with verified origins. For eligible fresh
  completions from the immediate parent, compare the two trees since that
  review. A signed header-only gap gives no completion credit. Only an
  actual clean singleton reviewed after the gap can start a new origin.
  Authenticate the full chain for every partial job. Reset
  older evidence at a full baseline. The optional relay map carries earlier
  signed bodies. Each entry must match an authenticated parent pointer.

### Inputs And Sources

- [#491 and the context reply](https://github.com/xeonvs/open-code-review-toolkit/issues/491#issuecomment-8122016291),
  [#492 and the push sequence](https://github.com/xeonvs/open-code-review-toolkit/issues/492#issuecomment-8122017001),
  [#493](https://github.com/xeonvs/open-code-review-toolkit/issues/493),
  [#495](https://github.com/xeonvs/open-code-review-toolkit/issues/495),
  [#496](https://github.com/xeonvs/open-code-review-toolkit/issues/496),
  [#497](https://github.com/xeonvs/open-code-review-toolkit/issues/497),
  [#498](https://github.com/xeonvs/open-code-review-toolkit/issues/498) and
  [#499](https://github.com/xeonvs/open-code-review-toolkit/issues/499).
- [Local history](docs/local.md), [GitLab reuse](docs/gitlab.md#experimental-file-reuse),
  [security](docs/security.md), [telemetry](docs/telemetry.md) and
  [qualification](docs/compatibility.md#ocr-1157).
- [Research and negative controls](docs/engineering/review_reuse_evidence.md).
  Earlier design alternatives and original acceptance matrices are in
  `c5035e46:PLANS.md`. Historical instructions never override this plan.

### User Decisions And Answers

Keep enriched title, description, replies, discussions and selected CI
outcomes. The owner wants only affected groups reviewed again, including
when a file is added. An open finding alone does not establish a need for
another review. Verify its position and continuity independently. No weaker
publication policy was approved. Preserve history even when skipping is
unsafe. The owner accepted signed copies for intermediate jobs that only
forward retained results. Keep the direct parent, baseline and active
origins live. Review each stage locally. Include an optional Towncrier
Highlights section with enriched reuse as the lead change for 0.20.1.

### Completed Baseline State

Toolkit 0.20.0 at `27654063` was the intake baseline. The initial plan
at `2702ff19` was the pre-squash comparison base. The owner selected OCR
1.15.7 for 0.20.1. The minimum remains 1.15.0. Keep the published example
on the matching 0.20.0/1.15.3 pair until release preparation.
The implementation includes cross-version reuse, diagram and partial
history changes, paginated lookup, signed copies and review corrections.
`tests/test_reuse_upgrade.py` covers upgrades and long histories.

The original native Linux coverage job timed out after 30 minutes at 54%
and then 98% with file-level scheduling. Individual scheduling and the
regular 32-case selection preserve all eight scenarios and all 24 context
profiles across the set. All 32 comparisons passed on local macOS with
OCR 1.15.5. Collection confirmed 160 disjoint additional cases.
Manual CI defaults to Linux. Both Mac jobs are advisory. A failed
workflow with only advisory failures requires a complete job inventory
and successful Linux proofs before reuse. This policy change requires
a full dev promotion once. Preserve all existing branch protections.

[Our registration PR #2498](https://github.com/alibaba/open-code-review/pull/2498)
and [ff66ccff's implementation #2503](https://github.com/alibaba/open-code-review/pull/2503)
for [our issue #2500](https://github.com/alibaba/open-code-review/issues/2500)
are outside this tag. Retain the registration fallback and distinguish
same-range recovery from new-head selection. No native patch is in use.

### Current Work Queue

1. WQ-01 `done` — REQ-001. Verified intake and upstream boundaries.
2. WQ-02 `done` — REQ-002. Established the draft and original milestone scope.
3. WQ-09 `done` — REQ-010. Preserved reporter scenarios and negative controls.
4. WQ-03 `done` — REQ-003. Verified partial catalog refresh through stored costs and offline reports.
5. WQ-04 `done` — REQ-004, REQ-006. Delivered fallback diagnostics and measured native selections.
6. WQ-10 `done` — REQ-011. Validated the release assets, signed launch, recovery, grouping and read outcomes.
7. WQ-05 `done` — REQ-005, REQ-009. Verified discussion displacement, current projections, signed origins and publication in direct and draft mode.
8. WQ-06 `done` — REQ-006, REQ-009. Verified indirect repository links, mixed edits and group assignments. WQ-16 supersedes the original fallback on additions. The hidden-owner fixture only checks assignment and delivery.
9. WQ-07 `in_progress` — REQ-007, REQ-011. Local #499 qualification complete. After authorization, include the update in #494 and verify the protected checks.
10. WQ-08 `pending` — REQ-008. Follow [stable delivery](docs/release.md) only after authorization.
11. WQ-11 `done` — REQ-012. Adopted 0.13.0 in isolation and restored the active plan pointer. All six owner reviews resolved. Plan, navigation, instruction graph, TOML and approved snapshot checks passed, along with 52 routing and documentation tests.
12. WQ-12 `done` — REQ-013. [Isolated combined delivery](docs/engineering/review_reuse_evidence.md#one-delivery-for-two-native-sessions) matched all three findings in local, metadata and enriched with diagrams and HTTPS MCP. Signed history readback and GitLab posting passed. No production rollout.
13. WQ-13 `done` — REQ-014. [Eight pushes and recovery](docs/engineering/review_reuse_evidence.md#later-pushes-and-recovery-after-combined-delivery) passed on the catalog fixture after correcting stale publication in the prototype. The independent narrow search missed a finding. Integration withheld.

14. WQ-14 `done` — REQ-015. [Narrow search without a catalog](docs/engineering/review_reuse_evidence.md#narrow-search-without-a-catalog) matched full delivery in three eight-push variants. Two names in prose defeat the component heuristic in a selection control.
15. WQ-15 `done` — REQ-016. [Two names in prose](docs/engineering/review_reuse_evidence.md#two-names-in-prose-and-independent-groups) matched full review across eight pushes with two retained groups on push four. Both symbols in prose still defeat the selector.
16. WQ-16 `done` — REQ-017. [Single-pass selection](docs/engineering/review_reuse_evidence.md#single-pass-selection-for-added-files) retained three original groups on push four in all four modes. The owner accepted the documented runtime risk for opt-in reuse.
17. WQ-17 `done` — REQ-018. [Reader correction and recurrence](docs/engineering/review_reuse_evidence.md#fixing-and-restoring-a-reader-with-an-open-thread) retained the independent metric on pushes six and seven. All four clients matched full findings over eight pushes and retained three groups on push eight.
18. WQ-18 `done` — REQ-019. [Incidental references](docs/engineering/review_reuse_evidence.md#fixing-and-restoring-a-reader-with-an-open-thread) saved four more groups over eight pushes locally, in metadata and context off. Enriched retained the signed read veto. All four modes matched full delivery.
19. WQ-19 `done` — REQ-020. [Directional reads](docs/engineering/review_reuse_evidence.md#direction-of-an-individual-read) retained three original enriched groups on pushes six and seven. All four modes matched full delivery across eight pushes.
20. WQ-20 `done` — REQ-021. [Fresh origins](docs/engineering/review_reuse_evidence.md#counting-changes-from-the-last-completed-review) matched selection on all eight pushes in all four modes. Each dispatched 67 of 93 groups and matched full findings.
21. WQ-21 `done` — REQ-007. Reviewed the aggregate release diff, fixed ambiguous references and conflicting catalog rates and reconciled remaining delivery evidence.
22. WQ-22 `done` — REQ-007. Fixed premature macOS status checks after observed exit. Verified forced shutdown, signal ordering and unconfirmed cleanup refusals.
23. WQ-23 `done` — REQ-007. [Addition after partial reviews](docs/engineering/review_reuse_evidence.md#addition-after-file-only-skips) uses signed file selections independently of group carry. All four clients dispatched 10 of 13 groups on push nine with matching findings. All 14 native comparisons passed using scripted responses.
24. WQ-24 `done` — REQ-007. Aligned [reuse names](docs/engineering/review_signal_ownership.md#local-reuse-implementation) across modules, tests, CI and documentation. Verified pre-rename group state, checkpoint, signed file history and byte-identical synthetic JSON. Passed 22 native comparisons, two installed distribution tests and the local gate (9,611 passed, 363 skipped, 90.44% coverage).
25. WQ-25 `done` — REQ-007. An unused local MCP gateway now permits zero fresh assignments. Two repeats retained all three origins and the next edit assigned one file. Passed the native regression, 18 diagram, label and federation checks and the local gate (9,611 passed, 363 skipped, 90.44% coverage). Clarified [first passes and idle labels](docs/reuse.md). Local follow-up only.
26. WQ-26 `done` — REQ-007. [Exact diagram repeats](docs/engineering/review_reuse_evidence.md#exact-diagram-repeats) restore local findings and diagrams after full and narrowed runs. Five jobs assigned 3 of 10 groups with and without diagrams. GitLab preserved published findings and diagrams in all nine context and diagram combinations. Verified two repeats, the next push and another repeat on separate runners. Signed pointers retain the real origin. Changed publication or lost origin stopped posting.
27. WQ-27 `done` — REQ-007. [Diagram ownership experiment](docs/engineering/review_reuse_evidence.md#moving-diagram-ownership-between-pushes) compared four pushes in all four modes. Reassignment saved work only for an independent owner. Passing a draft saved no additional requests. The subsequent implementation adopts only the assignment change. Draft transport remains isolated.
28. WQ-28 `done` — REQ-007. [First fresh group](docs/engineering/review_reuse_evidence.md#first-fresh-group) generates the current diagram. Full and partial review matched across four pushes in all modes with both independent and affected owners. No model inference. [Editing the first file](docs/engineering/review_reuse_evidence.md#editing-the-first-file) kept the independent group in all 11 comparisons. Read, path and historical bridge controls vetoed unsafe skips.
29. WQ-29 `done` — REQ-011. Qualified [OCR 1.15.6](https://github.com/xeonvs/open-code-review-toolkit/issues/498) from 1.15.5 in emulated Linux amd64 and verified Darwin arm64. Fixed the qualification fixture for unpublished binaries. Both platforms reused 15 of 17 files after two edits. Routed GitHub reads by capability. Local only, no inference or publication.
30. WQ-30 `done` — REQ-007. [Shared local history](docs/engineering/review_reuse_evidence.md#one-local-history-across-dlp-settings) retained 7 of 10 groups with DLP always on and always off. A sensitive finding reopened only its file. The installed Linux wheel passed 22 controls including provider TLS and both five-job diagram series.
31. WQ-31 `done` — REQ-006. [Large unchanged files and links outside the diff](docs/engineering/review_reuse_evidence.md#large-unchanged-files-and-links-outside-the-diff) retained nine independent group completions across four pushes in each mode (#492).
32. WQ-32 `done` — REQ-006. Removed size-only invalidation. The [large independent owner](docs/engineering/review_reuse_evidence.md#large-unchanged-files-and-links-outside-the-diff) ran once and the large affected group ran four times in each mode.
33. WQ-33 `done` — REQ-006. Large edits use complete text on both sides. The syntax budget no longer controls eligibility or Git batch size. Documented proportional restrictions in the implementation principles.
34. WQ-34 `done` — REQ-006, REQ-007. [Audited all four modes](docs/engineering/review_reuse_evidence.md#reuse-restriction-audit). Retained stable exclusions, verified reads and unaffected findings. Scoped path ambiguity to candidate paths and shared the repository batch budget. [Remaining limits](docs/reuse.md#why-reuse-stops) distinguish assignment, proof and publication.
35. WQ-35 `done` — REQ-007. Reviewed the cumulative release delta against dev, corrected repeat dispatch, preview validation, cleanup signal delivery and DLP timing. See [local review](#local-review-on-2026-12-30).

### Locked Decisions

| Area | In the working implementation | Boundary |
|---|---|---|
| #493 | Keep complete rates and capture dates by model across updates. | Never invent missing historical prices or dates. |
| #492 | Explain fallback reasons, batch Git reads, retain independently verified original groups. | Static and observed impact can withdraw candidates. They cannot establish independence. |
| #491 | Use signed enriched history and support metadata on the clean-file chain. | Explicit protected reuse with native preview confirmation. Assign diagram output to the first fresh group. Recheck affected groups, diagram reads, cited targets and external callers. |
| #495, #496, #498, #499 | Official 1.15.4 through 1.15.7 assets, exact grouping instructions, per-platform capabilities and Darwin launch constraint. | Retain old qualified versions. Do not infer native account continuity. |
| #497 | Reject a repeated requested version anywhere in the changelog and require content below its heading. | Release tooling only. Preserve the exact valid section and adjacent comparison link. |

Keep the OCR prototype, signed-history test overrides, CI coverage and
trace producers, expiry experiments and MCP threshold retries out of the
shipping path. The private patches are optional reproductions. Maintain
lasting regressions in the ordinary test owners.

### Verification

- WQ-03. Reuse `tests/test_telemetry_state.py` and the installed telemetry
  CLI case for catalog loss, partial recovery and saved reports.
- WQ-05. Use `tests/test_gitlab_enriched_history.py`,
  `tests/test_gitlab_history_summaries.py` and `tests/test_gitlab_enriched_reuse.py`.
  Exercise matching and displaced discussion roots, changed CI pipeline
  identity and parent loss at posting. Inspect actual published positions.
- WQ-06. Use `tests/test_gitlab_history_profiles.py`,
  `tests/test_gitlab_history_opaque.py`, local reuse
  replay, the signed sequence and `tests/diagrams/test_enriched_handoff.py`.
  Compare original completion identities, eligible groups, real dispatch,
  discussion continuity and approval separately. Include a silent source,
  an unrelated co-read, duplicate anchors and an unresolved new path.
- WQ-07 and WQ-10. Run the manifest validator, release asset tests,
  installed packages and the applicable [qualification stages](docs/development.md#qualification-stages).
  Use the [reuse check split](docs/development.md#choosing-reuse-checks)
  to avoid repeating the same profile sweep at promotion and release.
  Keep the 32 regular comparisons in coverage. Qualify the other 160
  separately on affected inputs. Preserve the signed chain, late-target,
  explicit upgrade and failure tests outside that split.
  Before release, test the paired example and update both pins and checksum.
  Preserve fixture controls separately from hosted CI and live-model checks.

### Latest Validation Results

2026-12-31. [Manual Linux CI](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52928904964)
passed on `a39d3050` on attempt one with stock OCR 1.15.6. All 34 installed
native tests and both extended jobs (81 and 80) passed. Coverage included
32 regular profiles, 9,932 passes and 31 skips at 91.90%. Across both
selections this covers 192 enriched profiles and one metadata control.
The coverage step took 12m22s. The whole workflow took 16m14s and used
47m03s of summed runner time, down from 28m33s and 64m13s. Runner speeds
also varied. The local controlled timing below isolates scheduling.
The [draft check](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52928900625),
[dependency review](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52928900535)
and [secret check](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52928900653)
passed after the description edit superseded the first draft checks.
Manual and draft results do not authorize a protected merge.

WQ-07 local timing on macOS, Python 3.14 and OCR 1.15.6. On 534 tests,
two ten-push variants queued on one worker at 99%. Scheduling native cases
early across modules reduced this sample from 267.56s to 174.14s. Fresh
per-peer TLS certificates using P-256 with RSA controls reduced a separate
170-test sample from 9.78s to 8.28s.

The full hosted coverage selection with those same TLS fixtures took
1,254.99s in collection order and 1,140.57s with `--native-first` on four
workers. Both passed 9,934 with 29 skips, identical 40,527 covered statements
and 15,801 branch destinations (91.96%). All 34 installed tests and 55
boundary checks passed. Measure Linux runner time separately on the next
authorized run.

The [Linux run on 6b8e590d](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52851150610)
passed in 28m33s with 64m13s of runner time. Both extended jobs passed
(81 and 80). Coverage took 22m29s with 9,932 passes, 31 skips and 91.89%.

WQ-07. The [Linux run on 56d7d9d7](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52839956019)
cut elapsed time from 52m to 34m20s and summed runner time from 82m51s
to 71m04s. Installed, coverage and additional suites individually took
19%, 20% and 31% longer on the same runner image and OCR pin. The logs
do not establish a hardware cause. Local changes parallelize the installed
suite and partition manual comparisons by Rules membership. The 80 and
81 collected IDs exactly partition the previous 161. All 34 installed
checks passed on macOS with the refreshed lock and stock OCR 1.15.6.
The local gate passed 9,645 tests and 369 subtests with 366 skips and
90.22% coverage. Four native controls passed across both partitions,
metadata and long enriched history.
The 512-file capacity probe remains intact.

The [Linux run on a0ed0673](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52791556379)
passed with OCR 1.15.6 after correcting the diagram-owner and mixed-language
assertions. Ubuntu 3.14 took 51m35s with 91.90% coverage and 161 additional
comparisons. Coverage and extended comparisons ran sequentially.

Under WQ-07 the [Python matrix](docs/development.md#python-test-matrix)
keeps full coverage on Ubuntu 3.14. A separate manual job shares its
verified OCR installer. The compatibility selections passed locally on
3.13 and 3.15 (286 each). The 3.12 selection including installed packages
and release checks passed 455 with 41 skips. The local gate passed 9,643
tests and 369 subtests with 366 skips and 90.22% coverage on macOS.

On 2026-12-30, local commit `6839c1bf` passed the
[full reuse matrix](docs/development.md#choosing-reuse-checks) with stock
OCR 1.15.6 (`6b811e1e`, darwin/arm64). Four workers passed 192 distinct
enriched profiles (32 regular and 160 additional) and the metadata control
in 37m55s with no skips or retries. Each compared reuse with full review
over four pushes on disposable runners using scripted peers. Both previous
macOS cleanup failures passed in this run. Subsequent Linux results are above.

WQ-35. The combined offline gate on the working tree above `abdc244f`
passed 9,640 tests and 369 subtests with 366 skips, 90.22% coverage and
all boundary gates. A separate targeted run passed 51 tests with no skips,
including stock Darwin arm64 OCR 1.15.6 and scripted peers for exact repeats
in local, off, metadata and enriched modes. The sets overlap. The support
manifest, installed checksum and Towncrier draft were checked locally.
No hosted checks, live inference, full profile sweep or real MR in this pass.


WQ-34. The local suite passed 883 tests with 303 skips before the shared
batch change. After it, 121 focused checks passed, including eight native
four-push comparisons on OCR 1.15.6. All four modes matched WQ-33 on
groups, requests, diagrams and findings. Scripted peers only. The batch
boundary control used 10,001 synthetic entries with a missing-response
control. Ruff and mypy passed on the changed implementation.

WQ-33. Stock OCR 1.15.6 passed eight four-push comparisons and one plain
local range control. The large supplier changed on each push. Every mode
used 31 of 40 groups and 123 of 141 requests, with matching diagrams and
both findings. The affected-owner control retained the WQ-31 totals.
Focused tests passed 457 with 59 skips. Ruff, mypy and the instruction
contract passed. No live model or real GitLab MR was used.

WQ-31. Stock OCR 1.15.6 passed all eight four-push diagram comparisons
with synthetic provider and HTTPS MCP responses. Per mode the large-file
case used 31/40 groups and 123/141 requests. The affected-owner control
used 30/36 and 122/134. Diagrams and both anchored findings matched.
Focused suites passed 376 tests with 39 skips. Ruff and mypy passed.

The [prototype audit](docs/engineering/review_reuse_evidence.md#prototype-audit-for-the-development-branch)
separates working selection from fixture-only overrides. Counts alone no longer
invalidate the partition. Verified literal searches and off-diff reads
can qualify in full singleton groups without federation. A partial job
can renew a clean independent singleton under its prior signed scope.
The [mixed target controls](docs/engineering/review_reuse_evidence.md#late-targets-in-a-mixed-assignment)
reproduced a successful exit after OCR rejected a foreign comment.
The narrowed job now stops before publication. A separate full job
posted on the correct stock file despite an identical panel line.
The [non-numeric comparison](docs/engineering/review_reuse_evidence.md#non-numeric-source-changes)
matched 24 full controls after introducing helper calls and branching.
Enriched selection checks old and new names and outside links without
an extension list. Runtime-only dependencies remain unresolved.
The [resized matrix](docs/engineering/review_reuse_evidence.md#line-changes-in-the-mixed-group-profile)
matched both findings across 24 comparisons, including one cleanup retry.
It required 720 group reviews against 864 full. Local history
now distinguishes eligibility from confirmed file and group writes.
Five synthetic Analysis cases reproduced missing status before the fix
and confirmed the writer outcome with filtered Analysis afterward.

Protected metadata jobs now bind the author and complete MR intent to the
clean-file chain. With OCR 1.15.5, diagrams and HTTPS MCP, the four-push
control sent 9, 7, 7 and 7 groups versus 9 each in full review. The two
final findings matched, including GitLab positions. Changing the labels
after selection blocked partial credit, export and approval. See the
[addition controls](docs/engineering/review_reuse_evidence.md#four-pushes-with-diagrams-and-external-mcp)
for the earlier prototype. WQ-16 supersedes its full-review fallback for eligible additions.

The working selector now accepts protected enriched jobs. With label
Analysis on pushes 1 and 4, direct and draft synthetic GitLab jobs
reviewed 3, 1, 1 and 3 groups. Both intermediate jobs retained two
original completions. A missing or altered Analysis report blocks export.
No hosted GitLab, real inference or published binaries were used for this
change beyond the official OCR executable.

The [mixed-group comparison](docs/engineering/review_reuse_evidence.md#an-invoice-and-an-unrelated-panel-in-one-ocr-group)
passed all 24 enriched cases on stock OCR 1.15.4. The invoice and panel
ran together. Two independent stock groups retained signed origins
through push 4. Both findings matched full review. The [operator guide](docs/reuse.md)
documents the experimental opt-in and its fallback rules.

The [single-consumer gap](docs/engineering/review_reuse_evidence.md#a-gap-in-one-pricing-route)
passed all 24 four-push comparisons on stock OCR 1.15.4. A temporary
loss of the invoice match no longer forced full review on push 2.
All seven groups in the two edited chains ran again on pushes 2–4.
Three independent groups kept their original completions. Both findings
matched full review. Scripted requests totaled 2,404 versus 2,836 full.

The [ambiguous-consumer matrix](docs/engineering/review_reuse_evidence.md#ambiguous-pricing-consumers)
passed all 24 four-push comparisons on OCR 1.15.4. Both consumers were
reviewed each time. The guarded estimate had no finding and the faulty
invoice and booking report matched full review at line 2. Three original
group records survived through push 4. Scripted requests totaled 2,404
versus 2,836 full, including grouping.

The [multiple-edit matrix](docs/engineering/review_reuse_evidence.md#multiple-edits-across-independent-chains)
passed all 24 four-push comparisons on OCR 1.15.4. Two chains changed
simultaneously. The third chain and the panel retained three original
group records through push 4. Both arms delivered the same two findings
at the same positions. Scripted requests totaled 2,032 versus 2,464
with full review, including the baseline and grouping.

The [different-producer comparison](docs/engineering/review_reuse_evidence.md#four-pushes-with-different-producers)
passed all 24 cases on stock 1.15.4. All three follow-up pushes kept
the original panel record. Both arms posted only the push 4 finding
on the same line. Scripted requests including grouping totaled 1,348
versus 1,492 full. The MR inventory stayed fixed throughout.

The [four-push comparison](docs/engineering/review_reuse_evidence.md#four-pushes-through-an-unchanged-caller)
passed all 24 paired cases on stock OCR 1.15.4 without retries in the
final matrix. Both arms posted only the push 4 finding on the same line.
All reuse jobs kept the original panel record through push 4. Checking
each signed edge eliminated the eight push 3 rebuilds. The quiet series
used 320 scripted requests versus 336 before and 392 full. Controls used
428 versus 500. Both totals include the initial full push.

The [indirect link matrix](docs/engineering/review_reuse_evidence.md#indirect-links-across-enriched-profiles)
ran 12 paired comparisons on OCR 1.15.4 and four more with a protected
literal inventory. All retained the panel origin and posted the same
finding on the same line. The original 12 second jobs used 110 scripted
requests versus 118 before and 134 full. The four additional cases used
the ordinary dependency selector. No live model or forge was used.
The [runtime binding control](docs/engineering/review_reuse_evidence.md#execution-inputs-and-the-review-boundary)
now preserves the panel with either a literal list or a wildcard when
both runtime bindings are supplied by the test.

The [reviewer input audit](docs/engineering/review_reuse_evidence.md#what-the-reviewer-can-actually-observe)
supersedes the earlier hidden-owner interpretations below. The synthetic
peer received the target and trigger outside OCR. Its missed discussion
does not block enriched dispatch. The measured assignments, origin
continuity and request counts still describe those scripted workloads.
On the original four heads the replacement check yielded zero comments
in both arms. With an executable constraint in E and then in F, both
arms found the actual failure at line 303. Each partial comparison
used 84 calls versus 102 full. The separate unchanged-driver test
confirmed a real selection gap without diagrams or external MCP.

The [no-hint comparison](docs/engineering/review_reuse_evidence.md#hidden-owners-without-mr-hints)
ran 64 jobs on the same four heads. A baseline MCP consumer stayed
active even on a gateway cache hit. E as a consumer preserved the
finding at 76 versus 94 calls. F alone missed it. Reopening one extra
group per push missed H and consumed original proofs. All 14 native
GitLab federation tests passed, including the shared-query regression.

The [enriched text experiment](docs/engineering/review_reuse_evidence.md#enriched-text-and-the-hidden-fifth-group)
reused the same four heads in 56 jobs. An existing identifier in an
admitted discussion brought E back at 75 requests versus 93 full.
Conflicting description and discussion mentions retained G and H at
81 requests. The original text and stale mentions missed the finding.
Changing the description on push three rebuilt history and allowed
three deferrals on push four. Both selectors remain experimental.

The [eight-group comparison](docs/engineering/review_reuse_evidence.md#eight-groups-across-four-pushes)
covered 64 synthetic jobs on stock OCR 1.15.4. Keeping both possible
owners active saved 24 of 93 calls and retained four signed groups on
each later push. Moving the binding to an unobserved fifth group lost
the finding. An existing reference to that group restored the correct
line at 75 calls with three groups retained. Without corroborating
links the Toolkit selector fell back to 93 calls. The focused history
and impact suite passed 119 tests. No production dispatch change.

The [evidence record](docs/engineering/review_reuse_evidence.md) preserves
earlier findings, costs and the limitations of individual baselines.
The [swapped-target controls](docs/engineering/review_reuse_evidence.md#swapped-targets-before-dispatch)
used identical Git inputs. A trusted co-read lost one discussion in the
48-request case and preserved one in the 52-request case. Joint edits
and the conservative selector each matched both full controls at 61
requests. Keep the extra Git walk experimental. The earlier MCP retry
cost more than full review and failed with a different threshold.

The local history and delivery run passed 427 of 439 cases initially.
The search prototype lost its artifact when its override omitted
`diagram_reads`. The combined-group peer suggested 17 files despite
the native schema limit of ten. Forwarding the reads and respecting
`files.maxItems` restored all 12 failures in focused reruns, including
actual shared ownership. No production grouping rule changed.

On 1.15.4 the focused suite passed 553 tests. Seven Linux-only cases
skipped on macOS and passed in the 27-test Linux run. The installed
binary passed local preflight. Both platforms reused 15 of 17 files
and recovered three completed files. No live model was contacted.
The history suite passed 433 cases. The native diagram case then passed
20 jobs after separating the 1.15.4 ownership contract from older
relocation behavior. Full and partial review both delivered the same
line when the assigned group independently submitted the finding.

On 1.15.5 the [hosted qualification](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52453381760)
used main's 1.15.3 baseline. A separate Linux amd64 run qualified the
adjacent 1.15.4 to 1.15.5 transition. Darwin arm64 passed 168 focused
checks including 24 paired rewrite comparisons. Analysis seeded the next
job with local reuse recovery disabled. The Linux smoke covered a
four-push rewrite with MCP and diagrams. Retain the same protected job
inputs and let the native previews determine selection. No separate
enriched version list is required.

The [cross-version matrix](docs/engineering/review_reuse_evidence.md#ocr-upgrades-between-pushes)
passed all 24 paired comparisons across three OCR upgrade schedules.
Keep executable verification per job. Local and context-off history also
compare completed work across OCR updates. Native continuation remains separate.
Local and context-off comparisons passed the three four-push schedules
with diagrams and external MCP independently on and off. Both findings
survived. Each sequence assigned 30 groups versus 36. Context-off jobs
forward clean files through signed links checked at review and posting.
Both GitLab modes now verify every signed link within a shared deadline
and cumulative inventory budget. Each verification reads the MR pipeline
listing once across all pages. Older commits use range requests. Push 10
needed four commit requests across review and posting instead of 18.
Copied intermediate records preserve signed inputs while direct parents,
baselines and retained origins stay live. The ten-push fixture lost its
second artifact after push 3 and retained both late findings. Job and
artifact requests fell from 38 to 10 on push 10 across review and posting.
Ten pushes with diagrams and HTTPS MCP assigned 72 groups
versus 90 in each mode and preserved both late findings. See the
[long comparison](docs/engineering/review_reuse_evidence.md#ten-pushes).
A newly cited omitted path stops delivery without automatic
retry. The same-head local control kept the owner and gateway caller fresh.

### Risks And Recovery

Missing proof before dispatch keeps the full selection. Lost parent
access after narrowing permits only authorized partial delivery and fails
the job. Invalid current authorization stops posting. Restore access and
repeat with full review. Never promote a withheld result or assume a retry
fits the budget. A lost rate requires a prior snapshot or a new valid capture.

### Aggregate Review

The earlier review covered changes from 0.20.0 through the then-local work, including
telemetry pricing, native acceptance, local persistence, selection, signed
GitLab history, governed MCP, diagrams and delivery. The inspection found
and corrected three issues.

- Ambiguous draft recovery now compares the intended body and position
  before publishing. An edited draft with the same author and marker is refused.
- Publication reads beyond 99 notes and threads within the snapshot and
  time budgets. Tests cover 100 and 101 entries and a changed last page.
  A full discussion page without pagination headers requires a probe or
  an incomplete snapshot when the protected policy disallows another read.
- A failed code_comment stops narrowed local review even without diagrams,
  for both carried results and skipped files. Full review and native
  continuation retain their previous behavior.

The first combined run exposed four stale runtime test cases using a session
without the diagram state. Correcting the fixture restored those cases.
The second `scripts/quality.sh check` passed 9,527 tests and 369 subtests
with 522 skips and 90.49% coverage. All configured boundary gates passed.
An additional diagnostic subset of four changed modules measured 83%
against the default global 88% threshold. That subset is not a configured
gate. The support manifest and public tree scan passed.

A separate run passed all 166 selected tests without skips, including
installed packages, GitLab enriched reuse, diagrams, native read misses
and upgrades from OCR 1.15.3 through 1.15.4 to 1.15.5. It used local
scripted peers without inference. This selection overlaps the general suite.

#### Local review on 2026-12-29

Reviewed the combined branch and working tree against `27654063`. Four
[ambiguous reference cases](docs/engineering/review_reuse_evidence.md#independent-names-in-unchanged-references)
incorrectly allowed skips. All selected targets now need independent names
before candidate filtering. Two catalog order tests reproduced different
estimates for one model. Conflicting rates now preserve the saved set and
date while other models refresh normally.

The offline quality gate passed 9,590 tests and 369 subtests with 363
skips and 90.42% coverage. The public tree scan and support manifest passed.
Local wheel and sdist contained the new module. The draft notes retained
Highlights and the comparison with 0.20.0.

On OCR 1.15.5, local, GitLab without context, metadata and enriched each
ran 67 of 93 groups across eight pushes with diagrams and governed MCP.
Each matched all 14 finding occurrences and sent 275 versus 327 scripted
requests. The separate metadata control passed. The first parallel
enriched run stopped because macOS process group cleanup was unverified.
The isolated repeat passed. WQ-22 addresses the exit-status race and retains refusal on uncertain cleanup.

#### Local review on 2026-12-30

Reviewed the release delta against local dev `27654063`, including the
working tree, compatibility evidence, price refresh, publication, CI and
release tooling. Regression tests reproduced these failures before fixes.

- The second GitLab preview accepted a reordered inventory. It now checks
  the ordered rows. Rule-excluded names with commas no longer invalidate
  strict preview parsing. A selected comma still conflicts with native
  group attribution. The earlier exclusion encoder check alone did not
  establish group reuse for such names.
- An exact enriched repeat made six scripted requests when the omitted
  file list exceeded the background budget. Zero-task repeats now omit
  that list and retain both native previews and publication readback.
- The first combined run exposed late termination during Analysis cleanup
  and a transient representation refusal. Both passed in isolation.
  Deterministic controls reproduced delayed signal recording and a timed
  email iterator spanning Markdown interpretation. Owned signals now enter
  the deferred handler during cleanup. The email search finishes before
  delimiter mapping. Its timeout remains unchanged and still withholds text.
  The specific source of the original transient DLP limit was not logged.

### Resume Point

WQ-07 has selected OCR 1.15.7 locally. On 2026-12-31 the draft was
mergeable with one commit `a39d3050` over `dev` and `main` at `27654063`.
There were no submitted reviews or inline comments. Track #491, #492,
#493, #495, #496, #497, #498 and the newly assigned #499 alongside PR
#494 in [v0.20.1](https://github.com/xeonvs/open-code-review-toolkit/milestone/45).

#### Local self-review on 2026-12-31

The prior draft omitted the local plan commit `4019c11f` and subsequent
reuse changes. Its CI results apply only to that prior head. Two regressions were
reproduced and fixed locally. Enriched inventory comparison now includes
signed header-only paths when another file is added on the same push.
Local reuse rejects a preview that reports a pure rename as an addition.
The combined-addition cases have focused tests. The eight-push comparison
below exercises the original sequence separately.

The offline gate passed 9,659 tests and 369 subtests with 367 skips and
90.21% coverage. The support manifest and both native preview and header-only
checks passed on 1.15.6. The isolated #2101 build repeated all four
eight-push comparisons after the fixes. No live model or real MR was used.

#### Qualification checklist reconciliation

The [automated intake](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52754122483)
used 1.15.3 for all three candidates. The validated [support manifest](compatibility/ocr-support.json)
and adjacent receipts record compatible results and consumer decisions.

| Issue | Adjacent comparison | Toolkit impact and decision |
|---|---|---|
| [#495](https://github.com/xeonvs/open-code-review-toolkit/issues/495) | [1.15.3 to 1.15.4](docs/compatibility.md#ocr-1154) | Tested. Check actual groups and independently validate finding positions. |
| [#496](https://github.com/xeonvs/open-code-review-toolkit/issues/496) | [1.15.4 to 1.15.5](docs/compatibility.md#ocr-1155) | Tested. Analysis tracing, revision lookup and bounded diff reads retain replay checks. |
| [#498](https://github.com/xeonvs/open-code-review-toolkit/issues/498) | [1.15.5 to 1.15.6](docs/compatibility.md#ocr-1156) | Tested and recommended in #494. Preview remains authoritative for renames and mode changes. Scan-only changes are outside review. |

The #495, #496 and #498 issue bodies still have five unchecked human-review items.
Local reconciliation on 2026-12-31 did not modify GitHub.

1. Compared adjacent tag inventories with release notes, including wrappers,
   tests and documentation. The three pairs changed 73, 252 and 189 files.
   The release notes match the saved digests. The 7, 9 and 7 merged changes
   correspond to the listed PRs. Inspected integration patches and relevant
   tests. Maintainer sign-off on the full comparison remains outstanding.
2. For #495, native grouping and repaired comment submissions feed
   `local_reuse_dependencies.py` and the relocation guard in `review_runner.py`.
   Keep the existing group checks. Plugin installation, scan and upstream
   workflow triggers are outside Toolkit review. For #496, keep Analysis
   handoff and bounded diff replay checks. Commit background disambiguation
   is native. ACP and website navigation have no Toolkit consumer.
   For #498, retain native selection and independent position checks.
   `test_mixed_preview_partition`, `test_header_only_range` and
   `test_review_trace.py` cover selection and duration reporting.
   Rooted path rejection and empty-file filtering changed scan only.
3. Each adjacent Linux qualification records nine passed contract checks
   and a compatible result. All seven recorded asset sizes and SHA-256
   values per release match GitHub metadata. This is a receipt comparison,
   not a rerun of qualification on every platform.
4. The validated candidate manifest retains all three as tested. The
   recommendation has since advanced to 1.15.7 with the same minimum.
5. Protected PR checks and stable delivery remain pending. Only close
   the issues after the applicable release gates.

#### OCR 1.15.7 and #499 checklist

The [adjacent comparison](https://github.com/alibaba/open-code-review/compare/v1.15.6...v1.15.7)
contains five commits across 75 files. #2101 changes dispatch, estimates,
coverage and resume accounting for header-only patches. Live workspace
fingerprints keep the old empty-file representation. #2555 skips full
content reads during preview. #2408 caches session listings independently
of Toolkit history. #2452 affects the Gerrit example and #2540 generates
provider documentation. Neither changes GitLab posting or native login.
All seven asset sizes and digests matched release metadata.

| [#499](https://github.com/xeonvs/open-code-review-toolkit/issues/499) item | Local reconciliation |
|---|---|
| Inspect evidence | Checked the bounded failure receipt, status and Actions job log. |
| Identify or fix the boundary | Reproduced the old parser rejection. Mixed and header-only ranges pass on the release branch. |
| Rerun the same candidate and update the issue | Verified the same Linux binary locally. Keep #499 open for the updated workflow result and authorized issue update. |
| Compatible evidence and protected review | [Evidence](compatibility/evidence/ocr-1.15.7.json) supports the local recommendation. Protected review and delivery remain pending. |

- [OCR 1.15.7](https://github.com/alibaba/open-code-review/releases/tag/v1.15.7)
  shipped on 2026-12-31. [GitHub intake](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52997991693)
  completed and opened #499 with `incompatible (invalid-preview)` against
  1.15.3. Reproduced the unknown exclusion on `main` at `27654063`.
  Local `5381216b` accepts `unchanged` in both mixed and header-only probes.
  The verified Darwin arm64 binary is installed locally. Initial tests used
  isolated candidate metadata. The [runtime registry](src/ocr_toolkit/_qualified_handoffs.json)
  now includes both tested assets. Darwin recovery continued 14 of 17 file
  tasks after three completions and reused 15 of 17 after two edits.
- On the same Linux amd64 executable (size and SHA-256 matched GitHub),
  local qualification of 1.15.7 against 1.15.6 passed all nine contracts
  under Docker emulation. The source archive of `5381216b` used fallback
  package metadata. The result is `compatible`, with `human-review-required`
  for the release notes. This does not qualify the published Toolkit.
- With the final registry, local preflight accepted 1.15.7. On macOS,
  496 qualification and integration tests passed. Seven Linux TLS cases
  and one historical Analysis control skipped. All 29 installed Linux
  checks passed, including those seven TLS cases. The emulated Linux
  wheel used version 0.20.1.dev0. Another 46 operator documentation
  tests passed. The manifest validator and Towncrier draft passed.
- The first Linux run with 1.15.7 passed all 161 extended comparisons.
  Coverage exposed four failures. Patch-only preview can omit the old
  gitlink read warning. The test still checks selection and rejects other
  warnings. A newer file snapshot could also be mistaken for a header-only
  transition when the group baseline predated an addition. Check that
  snapshot first and preserve exact file matches when changing the base.
  All nine affected native cases passed locally, along with three previous
  patch preview cases and the four eight-push comparisons.
- WQ-07 prepared [#2101](https://github.com/alibaba/open-code-review/pull/2101)
  locally using its unmodified merge `9f4376150549` and an isolated Darwin
  test inventory. The original preview rejected `unchanged`. Accepting the
  reason alone lost local history and failed GitLab manifest verification.
  Include header-only patches in the range digest while keeping them outside
  dispatch, completion, history credit and approval. Preserve v1 receipts
  without the counter. See [reuse](docs/reuse.md#changes-without-edited-lines).
- Native mixed and header-only probes cover pure renames, mode changes and
  empty additions on OCR 1.15.3–1.15.6 and the merge. With the merge, an
  empty addition alone returned `skipped` with zero gateway requests locally
  and in GitLab off, metadata and enriched. The four-push diagram and external
  MCP comparison in each mode used 30 groups versus 36 full on the merge,
  31 versus 40 on 1.15.6. Both preserved the two final scripted findings,
  positions and diagram. The older engine dispatched the empty file initially.
  Recheck the official assets with `test_mixed_preview_partition`,
  `test_header_only_range` and `test_diagram_assignment` before promotion.
  This source build provides no release qualification or live model evidence.
- The same four modes on 1.15.5 → 1.15.6 → merge → merge dispatched
  10, 7, 7 and 7 groups versus 10, 10, 9 and 9 full. The third push previously
  dispatched all nine groups when the empty file became `unchanged`.
  Keeping it in the input comparison preserves the two independent groups
  across both subsequent pushes without new GitLab requests. All modes matched
  the full diagrams, findings and positions. The isolated test build used
  the synthetic version 1.15.999 for the test harness only.
- With the first code added to that empty file on push four, all four modes
  reviewed 10, 7, 7 and 8 groups versus 10, 10, 9 and 10 full (126 vs 140
  scripted gateway requests). OCR received the new function. Both stock
  groups stayed reusable. Diagrams and both final findings including positions
  matched full review. With 1.15.6 throughout, the same test used 32 of 40
  groups (126 vs 142 requests). A separate empty-source case reopened both
  direct and transitive callers while retaining an independent file.
- Extended the mixed-version comparison through push eight on the same
  #2101 build. Pushes 5–8 changed packet and rate helpers. Push 7 also
  changed the restored batch size from 17 to 23. Local, off and metadata
  dispatched 64 groups / 258 scripted requests vs 79 / 288 full. Enriched
  dispatched 70 / 270. All drawings, findings, positions and GitLab thread
  states matched full review. The fourth push originally lacked a usable
  predecessor, and two unmatched discussion paths forced full enriched
  reviews on pushes 6–8.
- After the fix, the signed header-only entry permits a verified fresh
  singleton to supply its first result. Enriched rechecks isolated groups
  when open threads prevent common-caller verification. All four modes ran
  10, 7, 7, 8, 7, 7, 8 and 7 groups (61 / 252 requests vs 79 / 288 full).
  Pushes 5–6 reused the fourth completion and push 8 reused the seventh.
  Both discussion targets stayed fresh. Repeated with official 1.15.5,
  1.15.6 and 1.15.7 (pushes 3–8) using the same affected diagram case and
  external MCP. Repeated again with the final registry and no candidate
  overrides. All four modes reproduced these counts and matched full
  findings, positions, diagrams and applicable thread states with scripted
  responses. The empty file became unchanged on push 3 and selected on 4.

- The [published Toolkit](https://github.com/xeonvs/open-code-review-toolkit/releases/tag/v0.20.0)
  and this branch retain the same 1.15.0 minimum. Recommend
  [1.15.7](docs/compatibility.md#ocr-1157) for 0.20.1 only.
- Upstream [#2468](https://github.com/alibaba/open-code-review/pull/2468)
  is included since 1.15.4. #2498, #2500 and #2503 remain open. No patch
  required. [Preview optimization #2555](https://github.com/alibaba/open-code-review/pull/2555)
  shipped in 1.15.7. Preview and actual selection agreed in the mixed range.
  Track [session redaction #2558](https://github.com/alibaba/open-code-review/issues/2558)
  and [open fix #2559](https://github.com/alibaba/open-code-review/pull/2559)
  during privacy review. The report concerns upstream main. Keep native
  sessions private and do not assume the release contains the fix.
- Before marking ready, include any plan edits in the reviewed revision,
  keep the draft reference to #497 in plain text and avoid
  copying closing keywords into promotion or release metadata. Verify
  the final base and head. Require the 12 current dev checks including
  Linux 3.12–3.15, quality, security, dependency review and audit, CodeQL
  and package builds. Recheck live rules. The CI policy diff requires
  a full protected dev-to-main promotion. Reuse unchanged extended
  comparisons unless their inputs change.
- Keep [addition reuse](docs/reuse.md#adding-files) opt-in. Late reads do
  not reschedule groups. The [two-symbol control](docs/engineering/review_reuse_evidence.md#two-names-in-prose-and-independent-groups)
  documents the accepted risk.

#### Historical controls

- On 2026-12-29, local commit `aba645e` with OCR 1.15.5 (`fcc59d0f`,
  darwin/arm64) completed the [full matrix](docs/development.md#choosing-reuse-checks).
  Four workers passed 32 regular and 158 additional profiles in 32m38s.
  `mixed-False-True-False-spoiler` and `resized-True-False-False-off` stopped
  because OCR process group cleanup could not be verified. Both passed
  sequentially on unchanged inputs in 83s. All 192 distinct profiles have
  a passing comparison, with no skips. This was not a clean parallel run.
  The current Linux run above covers the replacement candidate.
- WQ-22 addressed the macOS failure locally after that matrix.
  [XNU exit handling](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_exit.c#L2353-L2429)
  posts NOTE_EXIT before the child becomes waitable. After killpg returned
  EPERM, a zero-time wait failed twice in 5,000 short native exits. Both
  subsequently returned zero. With the existing bounded wait after observed
  exit, all 5,000 passed. Cancellation without exit evidence retains the
  immediate check on EPERM. The group is signalled before reaping the leader.
  The [supervision tests](tests/test_review_supervision.py) cover invalid
  events, timeouts, permission denial and a surviving MCP descendant.
  All 47 targeted native tests passed in parallel, including both earlier
  failures and eight-push enriched reuse. The full 192 profiles were not
  repeated for this supervision-only change. The offline gate passed
  9,600 tests and 369 subtests with 363 skips and 90.43% coverage.

#### Delivery follow-up

- The #497 regression suite went from three failures to 28 passes.
  CLI output for 0.20.0 was byte-identical. The draft 0.20.1 section
  retained Highlights and the comparison against 0.20.0.
- Keep real-MR selection without inference as a separate owner-deferred
  check. Do not equate scripted findings with live model quality or spend.
- Keep reuse opt-in. File additions, changed partitions or unverifiable
  dependencies can still require full review. A rejected late target
  requires an explicit full rerun. No automatic retry or failed-job artifact.
- The authorized locked dependency audit found no known vulnerabilities.
  Only the unpublished Toolkit development build was skipped by pip-audit.
  Recheck dependency and secret gates on changed inputs before promotion.
- WQ-08 requires authorization. Promote through dev, main and TestPyPI.
  In the release PR update the paired example from 0.20.0 / OCR 1.15.3
  to 0.20.1 and the final qualified OCR recommendation with verified checksum. Prepare version markers,
  release metadata for the seven issues, changelog, notes and plan archive. Follow the receipt
  and reconciliation steps below only after stable publication.

### Plan Fidelity Check

Every requested outcome maps to an owner, test and decision boundary.
Current research does not widen user authorization or the publication scope.

### Reconciliation Check

Reconcile #491, #492, #493, #495, #496, #497, #498 and #499 against the release diff and
verify the publication receipt before closing them. No new backlog item
or release floor change is required.

### Closure Gate

Keep this plan active through implementation and promotion. Confirm scope
and release checks before closing issues. Archive in the stable release PR.

### Post-Close Delivery

Verify publication, installation, provenance, immutable receipt, tracked
issues, milestone, branch alignment, website and cleanup under the
[release procedure](docs/release.md).

### Handoff Notes

Keep #494 in draft. See the #499 checklist above. Verify the squashed
head against Linux CI and the extended reuse
comparisons on the new revision. The published
markers and example still belong to 0.20.0.
The Towncrier draft renders Highlights first. #497 covers internal release
tooling. Do not close issues or archive this plan before the applicable
[release gates](docs/release.md#external-reconciliation-and-plan-archiving).

## Recently Completed

- [x] 2026-12-27: Completed Toolkit 0.20.0 — review reuse, diagnostics and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-27-toolkit-0-20-0-review-reuse-diagnostics-and-telemetry.md).
- [x] 2026-12-23: Completed Toolkit 0.19.1 — GitLab review freshness and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-23-toolkit-0-19-1-gitlab-review-freshness-and-telemetry.md).
- [x] 2026-12-23: Completed Recover stable authorization after duplicate checks.
- [x] 2026-12-23: Completed Toolkit 0.19.0 — OCR compatibility, telemetry, local workload and Actions evidence; [full archived plan](docs/engineering/execution_history/plans/2026-12-23-toolkit-0-19-0-ocr-compatibility-telemetry-local-workload-and-actions-evidence.md).
- [x] 2026-12-20: Completed Align dev after owner-requested maintenance.
- [x] 2026-12-20: Completed Verified CI reuse across protected PRs.
- [x] 2026-12-20: Completed Toolkit 0.18.4 — Review limits, cost warnings and reliable local history; [full archived plan](docs/engineering/execution_history/plans/2026-12-20-toolkit-0-18-4-review-limits-cost-warnings-and-reliable-local-history.md).
- [x] 2026-12-19: Completed Toolkit 0.18.3 — Analysis, evidence performance, GitLab reviews and telemetry; [full archived plan](docs/engineering/execution_history/plans/2026-12-19-toolkit-0-18-3-analysis-evidence-performance-gitlab-reviews-and-telemetry.md).
- [x] 2026-12-17: Completed Archive link repair and internal workflow maintenance.
- [x] 2026-12-17: Upgraded the repository workflow contract to 0.12.0 and validated instruction routing, indexes, ownership, and privacy.
