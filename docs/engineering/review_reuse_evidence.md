# Review reuse experiments for Toolkit 0.20.1

This record preserves the evidence behind the [active plan](../../PLANS.md).
Use [GitLab reuse](../gitlab.md#experimental-file-reuse) and
[local review](../local.md) for user-facing behavior.

## Reuse restriction audit

Stock OCR 1.15.6 used scripted peers. The local 17-file range changed
line counts in an edited file. The old selection dispatched all 17 files.
The new selection dispatched two and retained 15 findings at their original
positions. The signed preview still has to attribute count changes to fresh
files. A different Rules input invalidated the previous selection.

In the configured MCP tests, one group read a stable repository file
outside the diff, another called the documentation service and a third
changed. Local and all GitLab modes retained the Git reader and dispatched
the other two. The GitLab producer tests also retained proof with a stable
Rules exclusion in each context mode. The detached job sequence checked
the parent handoff, merged exclusions and refreshed only the edited file.

The impact reader test uses 10,001 synthetic entries exceeding 4 MB.
Only the last entry connects a supplier to a consumer. The complete read
reopens the consumer and preserves a third group. Removing the last
response from the reader invalidates the entire comparison. This tests
batch accounting and selection, not native throughput on a large checkout.

## Large unchanged files and links outside the diff

For #492, the independent-owner variant of
`tests/test_reuse_upgrade.py::test_diagram_assignment` now includes a
pair of selected files and an unchanged repository index, each over
64,000 bytes. The affected file ends with a link to
the index, which points back to the invoice file. The two selected files
in that chain share a review group. A separate large file owns the first
diagram. A third large file supplies the unit price. It changes on every
push, including a revision marker beyond byte 64,000. The test checks
the size of each blob, four distinct supplier revisions and stable IDs
for the other two large files.

On stock OCR 1.15.6, the initial comparison lost all skips on push 2.
Changing only the index caption from `return` to `billing` restored skips
in local, context off and metadata. Enriched still lacked a shared caller
for the additional consumer. The final selector keeps the resolved edge
and discounts a standalone caption common to all selected inputs when
it has no call or assignment signal. Where a caller cannot be established,
enriched can recheck isolation against the signed chain instead.

| Per mode, diagrams and governed HTTPS MCP | Push 1 | Push 2 | Push 3 | Push 4 | Total |
|---|---:|---:|---:|---:|---:|
| Full groups | 10 | 10 | 10 | 10 | 40 |
| Fresh groups with reuse | 10 | 7 | 7 | 7 | 31 |
| Full provider requests | 34 | 35 | 35 | 37 | 141 |
| Provider requests with reuse | 34 | 29 | 29 | 31 | 123 |
| Findings in either run | 0 | 0 | 0 | 2 | 2 |

The four modes matched on diagrams, finding text, positions and code.
The independent owner ran on push 1 only. The affected pair ran on all
four pushes. Increasing the independent owner's size left the totals
unchanged. The affected-owner control used 30 of 36 groups and 122 of 134
requests in each mode. A separate local range test without a diagram or
gateway checked both the preview and the original run ID of a skipped
65 KB file after a line-count change beyond byte 64,000 in another file.
The provider, GitLab and external documentation service were simulated.
Request counts do not measure model quality, latency or charges.

Separate controls in `tests/test_gitlab_history.py` exercise an unrelated
large selected file, added and removed links, a cycle, percent encoding,
a broken second hop and a consumer in a separate group. Both added and
removed links previously forced the unrelated large file back to review
solely by size. Now both cases skip it while retaining the related large
consumer and a further reader with a single link after byte 64,000.
The link in the edited document also follows byte 64,000. Growth and
shrinkage across the parser budget use the same representation on both
sides. The 512-file control reads the selected blobs in one Git batch
using actual sizes, followed by the separate repository graph check.
Textual inference can still miss a runtime-only dependency.

## First fresh group

The working selector now assigns output after selecting fresh files.
It carries no draft across pushes. Run
`tests/test_reuse_upgrade.py::test_diagram_assignment` with
`OCR_FEDERATION_QUALIFY_BINARY` set to the qualified executable.
The eight comparisons used stock OCR 1.15.5 with simulated provider
responses and one synthetic HTTPS MCP call per review. Each GitLab job
used a fresh checkout. GitLab used `on` on pushes 1–2 and `spoiler` on
pushes 3–4. Local range used `local` on all four.

| Prior owner | Full groups | Fresh groups by push | Provider requests, full → reuse | Final findings, full → reuse |
|---|---:|---|---:|---:|
| Affected booking reader | 36 | 9, 7, 7, 7 | 134 → 122 | 2 → 2 |
| Independent earlier file | 40 | 10, 7, 7, 7 | 141 → 123 | 2 → 2 |

Counts are per mode and identical across local, context off, metadata and
enriched. On each head the paired runs matched on the rendered local
diagram or admitted GitLab submission, finding text, code spans and
GitLab discussion positions and resolution. The independent file kept
its original completion while the booking reader generated the new output.
The live price read in this fixture is a repository tool call. Request
counts do not establish token savings or model quality.
The following prototype results describe the earlier decision.

## Moving diagram ownership between pushes

This isolated experiment used stock OCR 1.15.5, deterministic loopback replies,
a synthetic HTTPS MCP call per review and a new runner for each GitLab job.
It measures selection and transport. Model quality, cost and real GitLab
storage were outside this test.

Use the four-push `_compare_pushes` fixture in `tests/test_reuse_upgrade.py`
with the same binary on all four heads, multiple chains, ambiguity, mixed
groups, rewritten sources and a gap in the pricing route. Compare each
head with an independent full review. The original owner, `booking_report.py`,
consumes the changed packet through an unchanged caller. Its code stays
unchanged. Its finding first appears on push four. Forcing it out of that
review with a manual exclusion left only the invoice finding in every mode.

For the independent control add a clean, lexically earlier singleton
`src/aaa.py` to the initial diff. It has no reads, citations or tool inputs
other than the summary and diagram output. The first scripted diagram
uses the existing booking fixture. From push two both arms extend it with
a price condition from a fresh OCR `file_read` of the rate feed. The values
are 20, 25 and 0. No previous head or line number proves the current value.

The experimental selector stops treating diagram submission alone as a
dependency. The first remaining native group owns the output. Preserve
ordinary checks on reads, citations, findings and external callers. In
enriched mode the experiment also removes the requirement that one
confirmed caller component include the first path, while still requiring
witnesses for every affected component. Without that change the independent
control fell back to full review. This does not qualify the relaxed rule
for arbitrary dependency graphs.

The draft arm kept the admitted submission in a private test directory
with a test key and MAC, checked the previous head and base, then supplied
only the escaped diagram object as untrusted background alongside prior
work. The scripted peer read it back from the native prompt and submitted
a new candidate for the current range. The private directory simulates
cross-runner transport. No diagram was added to the public inventory.
The comparison checked typed diagrams, finding text, code spans and
GitLab discussion positions and resolution against full review.

| Four pushes per mode | Groups | Scripted provider requests | Final findings |
|---|---:|---:|---:|
| Original, full | 36 | 134 | 2 |
| Original, reuse with draft, affected owner retained | 30 | 122 | 2 |
| Independent control, full | 40 | 141 | 2 |
| Independent control, current reuse in local, off or metadata | 34 | 129 | 2 |
| Independent control, current enriched reuse | 40 | 141 | 2 |
| Independent control, reassigned with draft, all modes | 31 | 123 | 2 |
| Independent control, reassigned without draft, all modes | 31 | 123 | 2 |

The last two arms ran 10, 7, 7 and 7 groups. Draft transport added context
without reducing dispatches. A stale-range control rejected the old SHA
and an out-of-bounds line. Updating only the SHA admitted the stale price
25 on a valid line that now returned 0. Keep draft transport experimental.
Only the [assignment change](#first-fresh-group) entered the working selector.

## Exact diagram repeats

OCR 1.15.5 with deterministic peers, no live inference. In
`tests/diagrams/test_local_reuse.py` a clean four-file range previously
reassigned the owner alone. Two identical repeats now make zero requests,
keep the signed record byte-for-byte and render the original Mermaid.
A changed baseline disallows the shortcut. A real synthetic external tool
call keeps the caller and owner active. An idle gateway allows full replay.

The initial GitLab experiment preserved six clean reports with a test-only
post path. The working implementation now uses the normal CLI for both
phases. Run `tests/diagrams/test_gitlab_reuse.py::test_exact_gitlab_repeat`
with `OCR_FEDERATION_QUALIFY_BINARY` pointing to stock OCR 1.15.5.
The synthetic HTTPS forge runs a fresh checkout for each job. The peer
submits an inline finding and, when requested, a diagram. Without the
change, context off with diagrams on repeated six provider requests.

### Editing the first file

The same two SHAs ran through five jobs in each arm. The full arm used
no reuse and reviewed both groups each time (10 total). The first SHA
produces a finding on the meter. The edit changes its value and the
diagram condition. The reference catalog stays independent.

| Context | Diagram | Fresh groups with reuse | Total | Provider requests, full → reuse |
|---|---|---|---:|---|
| GitLab off, metadata, enriched | off | 2, 0, 0, 1, 0 | 3 | 23 → 7 |
| GitLab off, metadata, enriched | on, spoiler | 2, 0, 0, 1, 0 | 3 | 28 → 9 |
| Local range | off | 2, 0, 0, 1, 0 | 3 | 23 → 7 |
| Local range | local | 2, 0, 0, 1, 0 | 3 | 28 → 9 |

The enriched diagram path had excluded the first file from possible
edits and required an independent caller. An edited owner cannot serve
as its own caller. The selector now checks isolated singletons across
the signed chain. A path without incoming or outgoing links needs no
additional caller association after those checks. This exception does
not apply to file additions. The `test_changed_diagram_owner_scans_isolated_members_across_history`
controls in `tests/test_gitlab_history.py` retained the independent group
and reopened it for observed reads, path links and opaque bindings through
an unchanged file, including a binding visible only in an earlier revision.

All 27 GitLab repeats made zero provider requests. Both direct and draft
delivery matched the full runs on finding text, positions, resolution
and diagram content. Editing the summary, resolving the finding or
removing the original artifact between review and post caused a read-only
refusal. Restoring each input allowed the same handoff to succeed. The
third pipeline points directly to the first producer.

Local comparison checks fresh and carried findings together and verifies
the Markdown. With diagrams, the original selector assigned six groups
across five jobs. Restoring admitted findings and allowing completed
narrowed runs to replay on the same SHA reduced this to three. Repeats
left both signed history and the baseline unchanged. On the changed SHA every mode reviewed
only the edited group. No real GitLab, external tool or inference was used.

### One local history across DLP settings

On OCR 1.15.6 each local row above ran twice, first with DLP enabled
throughout and then disabled throughout. Both settings matched the same
full-review results and dispatch counts. Repeats required zero requests.
An additional alternating run checked that switching the setting alone
did not replace the history.

In the two-job control an email address appeared in the unfiltered first
report. Neither history file contained it. With DLP enabled on the same
SHA, the second job reviewed only the affected file and matched the full
review. The independent file stayed skipped with and without a diagram.
This tests local retention, not disclosure to a configured service.

## Working selector and one-shot Analysis

The local 0.20.1 development branch enables protected enriched
`review --reuse` without a release-specific selector. Earlier references to
a closed selector below describe the corresponding experiments.
`tests/test_gitlab_enriched_reuse.py` exercises both direct and draft
posting with a label request on pushes 1 and 4. Fresh groups numbered
3, 1, 1 and 3. The middle jobs traced both retained groups to push 1.
The Analysis jobs skipped parent lookup and established fresh baselines.
The label was removed after confirmed delivery. Neither Analysis output
nor the control label grants completion credit.

All 24 mixed-group comparisons passed with the working selector across
diagram modes off, on and spoiler. One initial run stopped because OCR
process cleanup could not be verified. No process remained on inspection.
The eight on-mode cases passed on repetition with cleanup checks intact.
The separate context-off test exercised a full Analysis job followed by
one fresh file out of two with diagrams off.

These are disposable synthetic runners on Darwin with stock OCR,
scripted provider replies and a GitLab peer. Real system notes or
changed discussion shapes can invalidate the snapshot. No live model
quality, hosted GitLab behavior or token savings are inferred.

## Prototype audit for the development branch

The four-push matrix uses the working selector for reuse. The full
control runs without reuse. The remaining
experiments below do not all use that same path. Compare the actual
selection and the signed origin separately.

| Question | Working behavior | Remaining experiment or limit |
| --- | --- | --- |
| Does eligibility confirm a local write? | The writer reports [the actual outcome](../local.md#review-a-fix-after-an-earlier-review) after delivery. | Registration metadata still cannot prove account continuity. |
| Can the job skip work after an arbitrary source edit? | OCR owns selection. [History.propose](../../src/ocr_toolkit/gitlab_history.py) still calls [the static edit check](../../src/ocr_toolkit/local_reuse_session.py) for enriched jobs. | A [rewrite with recognizable names](#non-numeric-source-changes) can qualify across extensions. Other unverified edits still require full review. The [mixed-language sequence](#signed-history-across-eight-pushes) injected exclusions and used a test signature domain. |
| Can a changed preview carry over? | [The partition](../../src/ocr_toolkit/gitlab_history_groups.py) binds ordered paths, status, selection and exclusions. Counts remain in the exact current preview check. | [One added file](#one-file-addition-controls) changed visibility and a split glob missed a finding. |
| Can a partial run become an origin? | A clean singleton without extra reads or searches can replace its eligible clean predecessor or establish a first result after a signed `unchanged` entry. The chain still ends at a full review. | Prior mixed groups, findings and unverified completions cannot establish a fresh partial origin. |
| What can a fresh group see? | The bootstrap lists omitted paths, status and counts. Read edges, diagram references and indirect links can veto a skip. | Native full inventory with separate task ownership and late reopening were [OCR modifications](#serial-ownership-prototype-on-1154). No patch is required or loaded. |
| Can we reuse a group that searched or read an unchanged file outside the diff? | Native local replay exists. GitLab now checks [keyed search fragments](#reads-outside-the-diff-and-search-results) in the working selector. | GitLab search requires a verified singleton full origin. A gateway can coexist with built-in reads. A possible hit reopens the reader. |
| Can the job reuse MCP callers? | The registry and credential binding are checked. Callers remain fresh. Other clean groups retain the proofs available in their context mode. | [A late threshold retry](#late-signal-from-a-live-tool-result) exceeded full cost and missed the alternate case. No external answer is cached across jobs. |
| Can the job infer hidden runtime bindings? | Repository links and signed observations can expand the work. The impact scan shares the repository reader’s batch and snapshot budgets. | [CI traces](#runtime-interactions-across-ci-operations) require a producer. [Text hints](#enriched-text-and-the-hidden-fifth-group), expiry and [one model request](#one-compact-request-on-a-large-enriched-mr) cannot certify a skip. |

For the next comparison use the same parent and child in the normal
protected job and a full control. Start with one unchanged consumer,
one unrelated group and one edited producer. Vary only the producer's
line count, then the source form, then add a file. Record the first
refusal, actual fresh groups, preserved origins and correctly positioned
findings. Keep the indirect caller and split-glob controls. A smaller
selection that loses either finding fails the comparison.

## Decisions from the four-push controls

The [official binary](#ocr-1154-release-qualification) is the comparison
baseline. Earlier measurements from local builds describe those builds
only. A prior build named stock reported a modified tree. Later release
asset checks used the verified Darwin arm64 executable from GitHub.
No upstream patch is required.

**Correction.** The hidden-owner comparisons below are conditional
delivery tests. They cannot establish that full review could discover
the binding. The [input audit](#what-the-reviewer-can-actually-observe)
supersedes their use as a release criterion.

| Decision | Evidence |
|---|---|
| Preserve authenticated reads even when the owner cannot earn completion credit. | [Diagram ownership](#diagram-owner-and-finding-targets), [indirect references](#opaque-dependencies-through-unchanged-files) |
| Count correctly positioned discussions after posting. | [Silent dependencies](#completed-owners-and-silent-dependencies), [expiry and false links](#unexecuted-routes-and-signed-history) |
| Keep test and trace collection optional and outside runtime. | [Per-test coverage](#runtime-impact-from-ci-test-coverage), [actual interactions](#runtime-interactions-across-ci-operations) |
| Keep the existing flag, full context and approval restrictions. | [Signed chain](#signed-history-across-eight-pushes), [discussion continuity](#unchanged-groups-with-open-findings) |
| Compare the cost of recovery against a full review. | [Late signal](#late-signal-from-a-live-tool-result), [large MR](#one-compact-request-on-a-large-enriched-mr) |
| Treat joint edits as a reason to include possible owners. | [Swapped targets](#swapped-targets-before-dispatch) |
| Keep both possible owners active and measure work outside them. | [Eight groups](#eight-groups-across-four-pushes) |
| Use admitted mentions only to withdraw deferrals. | [Enriched text](#enriched-text-and-the-hidden-fifth-group) |
| Count each MCP consumer even when the gateway serves a cached answer. | [Hidden owners](#hidden-owners-without-mr-hints) |

## What the reviewer can actually observe

The eight-group test peer selected the target through `TARGET` or
a fixture constant, enabled its check with `index == 3`, supplied
the three operand paths and constructed the target anchor. It read
real values via OCR and verified the inequality **after** receiving
those choices. The MCP response supplied a threshold of 500, with
no binding from the packet limit to E, F, G or H. Reordering the
selected owner changed the peer's answer without changing the review
inputs. Retain the assignment, gateway, signed origin and posting
measurements. Retire this counterexample as a blocker for enriched reuse.

The replacement comparison uses a fixed scripted check on every assigned
diff. It extracts the operands of an added assertion and resolves its
imports from the patch. It reads values via native tools and reports the
assertion only if violated. The fixture controls file construction and
expected results outside the check. No deployment choice or trigger
push enters that decision. The parser is specific to the synthetic
program and is absent from Toolkit. All jobs use stock OCR 1.15.4,
enriched, signed history, diagrams, external HTTPS MCP and disposable
loopback GitLab jobs. Partial runs lift the test qualification gate.

| Four pushes | Full / partial requests | Full / partial discussions |
|---|---:|---:|
| Original eight-group heads, no asserted relationship | 89 / 65 | 0 / 0 |
| Executable assertion added in E | 102 / 84 | 1 / 1 |
| Same assertion moved to F | 102 / 84 | 1 / 1 |

Only the first pair uses the original hashes. The other pairs keep
the same 202, 303, 404, 505 progression. Both review modes must post
on the actual assertion at line 303. Running each trusted synthetic
module independently succeeded on the first three heads and raised
`AssertionError` on line 303 on the fourth. On the later pushes the three
unaffected groups retain their signed origins. The zero result applies
only to this check. It cannot establish the absence of other issues.
Reproduction is under `.quality-logs/ocr-1154-lab/observable/`.

Separately, [the unchanged driver](../../tests/test_gitlab_history_indirect.py)
has an independent executable witness. The same driver prints 5 before
the producer swaps tuple positions and 73 afterwards. The scripted
consumer can derive the discrepancy from a search, driver read and
producer read. With a quiet parent and an investigating child, the
old selection skipped the consumer when both diagrams and MCP were off.
The [signed replay](../../tests/test_gitlab_history_replay.py) reproduced
the same omission. With both jobs investigating, recorded reads already
kept the consumer active.

### Indirect links across enriched profiles

The [GitLab selector](../../src/ocr_toolkit/gitlab_history.py) now checks
links through unchanged repository files for every enriched proposal
that still has candidates. It scans the current tree and old versions of
changed files before closing over whole groups and signed reads. The
linked groups stay fresh. Incomplete reads and budget failures
leave full review in place. No review code runs the repository driver.

The [Rules capture](../../src/ocr_toolkit/review_runner.py) carries the
normalized repository path of the protected `--rule` input into the
private history calculation. The path joins the layer digest in the
settings MAC. A prior scope lacking this path must be rebuilt. No new
artifact field exposes the path. Only an unchanged out-of-MR blob at
that path with the same digest and only string lists under `include`
or `exclude` may be removed from both graphs. A reference from another
file in either revision keeps it. The [controls](../../tests/test_gitlab_history_impact.py)
cover a custom filename, a duplicate, digest drift, mixed rule content
and references added or removed on the push. Dynamic loading without
any visible reference remains outside this check.

For diagrams, signed readers still require agreement with the opaque
graph. The alternative traces the signed chain to its full baseline.
Every transition must change selected files other than the owner,
with stable modes and otherwise identical trees. The paths may differ
between transitions. Without a verified reader, no inventory along the
chain may contain cross-file reads, diff references or unlinked findings.
The initial experiment required one affected component to include the first file.
The [working selector](#first-fresh-group) also allows it to be independent.
For a first file in an affected component
and for every candidate consumer in the other affected components,
an outside caller must name the target and all changed paths in its
component. For the owner and at least one consumer per other component,
the same caller must share distinct terms with each endpoint beyond
their path components on every revision. The impact search includes
co-members of these consumers from each signed job. Membership cannot
establish a caller. All candidates and their linked groups run again.
[Negative controls](../../tests/test_gitlab_history_opaque.py)
reject path lists, different callers across revisions, one-sided matches
and missing links. This is a conservative selection experiment. Static
agreement cannot rule out a separate, unseen binding.

The original [profile matrix](../../tests/test_gitlab_history_profiles.py) ran
12 paired comparisons on stock OCR 1.15.4. Each pair used the same
two revisions with separate full parents and disposable runners for
all four jobs. Only the reuse child lifted the qualification gate.
The child always searched for the consumer, read the unchanged driver
and then read the producer. The parent either did the same or stayed
silent. When configured, the producer actually called an external
synthetic HTTPS MCP tool. The GitLab and model peers were local fixtures.

| Diagram | MCP | Full child requests | Reuse after parent read | Reuse after quiet parent |
|---|---|---:|---:|---:|
| Off | Off | 10 | 8 | 8 |
| Off | On | 11 | 9 | 9 |
| On | Off | 11 | 9 | 9 |
| On | On | 12 | 10 | 10 |
| Spoiler | Off | 11 | 9 | 9 |
| Spoiler | On | 12 | 10 | 10 |

Every child posted one open finding at `src/booking_report.py` line 2.
All 12 partial children retained the signed panel record and reviewed
the other two groups. The four quiet-parent diagram cases previously
required full review. The total across child jobs fell from 118 to 110
requests against 134 for full review. Four additional comparisons with
diagrams on and an explicit protected list of all three paths reproduced
the same results with and without MCP and earlier reads. These use the
normal dependency selector. The test checks the diagram revision and
its presentation in the posted summary. Counts are provider requests
to a scripted peer, excluding GitLab and MCP traffic. They do not measure
tokens, latency or price.

### Four pushes through an unchanged caller

The [extended matrix](../../tests/test_gitlab_history_profiles.py)
crosses three diagram modes, external HTTPS MCP off or invoked, default
selection or a literal protected list, and two investigation schedules.
Each pair uses identical Git revisions in full and reuse jobs, with a
new checkout and a separate signed history chain per arm. Dispatch is
enabled only in tests on pushes 2–4 of the reuse arm. The GitLab,
documentation and provider peers are synthetic. OCR is stock 1.15.4.

The [fixture](../../tests/test_gitlab_history_indirect.py) changes only
the producer after push 1. Pushes 2 and 3 change unused return values.
Push 4 swaps the tuple fields. MR paths and diff counts stay constant.
Running the fixed driver separately on every checkout gives 5, 5, 5,
then 73. The quiet series delays the search and two reads to push 4.
The control performs them every time. The schedule determines when
to investigate. The diagnosis comes from the actual search, source
and patch, with no supplied finding trigger. The documentation tool
is exercised separately by the producer on every MCP-enabled job.

In that earlier experiment the diagram owner always ran. Originally, in the quiet diagram series,
push 2 retained the panel from push 1. On push 3 the immediate parent was
partial and the [selector](../../src/ocr_toolkit/gitlab_history.py)
reported `no_independent_files` before using the common caller. All three
groups ran, creating a new baseline. Push 4 retained the panel from push 3.

The [chain check](../../src/ocr_toolkit/gitlab_history_groups.py) now
retains the authenticated inventories from the existing lookup without
another GitLab request. It uses the original chain length and time
limits. Each older Git tree must differ from its successor only at
selected regular files. Only those blobs need to be loaded from each older
revision. Path mentions accumulate across the chain, including removed
mentions. The opaque graph takes the union of affected files and the
intersection of possible callers. These checks can only preserve a group
whose entire signed record is still present from the full baseline.
Fresh partial work remains ineligible. Posting still verifies the chain.

Compare the current discussion snapshot with the last verified post.
Older snapshots include each job's own summary. Requiring identical
snapshots across all jobs forced a full review on push 3 even when the
only change was the confirmed summary update. The
[edge controls](../../tests/test_gitlab_history.py) preserve distinct
historical summaries and refuse a current mismatch, missing or tampered
ancestry, conflicting reads, a changed second file, caller changes and
early dependencies no longer visible on the latest edge.

Requests to the scripted provider over all four pushes, including the
baseline. Each row held with both selection policies.

| Diagram | MCP | Quiet full | Quiet reuse | Always read full | Always read reuse |
|---|---|---:|---:|---:|---:|
| Off | Off | 28 | 22 | 37 | 31 |
| Off | On | 32 | 26 | 41 | 35 |
| On | Off | 32 | 26 | 41 | 35 |
| On | On | 36 | 30 | 45 | 39 |
| Spoiler | Off | 32 | 26 | 41 | 35 |
| Spoiler | On | 36 | 30 | 45 | 39 |

All 24 distinct pairs passed without retries in the final matrix.
Each reuse arm kept the complete signed panel record from push 1
through pushes 2–4 and verified each immediate parent MAC. There were no
findings on pushes 1–3. Each arm posted one open finding on
`src/booking_report.py` line 2 on push 4. Across the 12 quiet pairs
there were 320 requests versus 336 before the fix and 392 full.
The 12 controls used 428 versus 500. In the earlier experiment one
always-read spoiler run without MCP or explicit Rules returned CLI
exit 2 on reuse push 3. Native stderr recorded only a nonfatal
background length warning. The repeat passed without changes and
the cause remains unknown. This comparison checks selection and
delivery, not model discovery, cost or reliability under load.

### Four pushes with different producers

The [rotating fixture](../../tests/test_gitlab_history_profiles.py)
starts with a five-file MR. It changes the duration on push 2, the
party size on push 3 and the tuple order on push 4. Each transition
changes one different file. The report, panel and outside driver stay
fixed. The MR path set and diff counts stay constant. The executable
driver yields 3, 5, 5 and 73. The scripted reviewer searches for the
caller and reads the driver, both inputs and the tuple producer.
The quiet schedule performs this investigation only on push 4.

The old check fell back on push 3 with `no_independent_files` even
though push 2 had preserved the panel. The new check reconstructs the
older trees by restoring each edge's own blob in reverse order. It
tests every changed path in every reconstructed revision. One unchanged
caller must connect all of them to the diagram owner. The
[negative controls](../../tests/test_gitlab_history_opaque.py) cover
split callers, a link to the panel found only at the baseline, a lost
term and a path outside the selection. No language or file naming
convention enters the new selection logic.

All 24 rotating comparisons passed on stock OCR 1.15.4. Each cell
counts provider requests over four disposable jobs, including one
grouping request per job in both arms. Every row ran once with default
selection and once with a protected literal list. The external tool
was actually called on every MCP-enabled job. GitLab, provider and
HTTPS documentation services were synthetic.

| Diagram | MCP | Quiet full | Quiet reuse | Always read full | Always read reuse |
|---|---|---:|---:|---:|---:|
| Off | Off | 50 | 44 | 65 | 59 |
| Off | On | 54 | 48 | 69 | 63 |
| On | Off | 54 | 48 | 69 | 63 |
| On | On | 58 | 52 | 73 | 67 |
| Spoiler | Off | 54 | 48 | 69 | 63 |
| Spoiler | On | 58 | 52 | 73 | 67 |

Both arms reviewed five groups on the first push. The reuse arm
reviewed four on each later push and retained the complete panel
record from the first job. All three inputs and the report share
the caller, so they stayed fresh. Both arms had zero findings through
push 3 and one open finding on push 4 at `src/booking_report.py` line 2.
The quiet comparisons used 584 requests versus 656 full. The controls
used 764 versus 836. These counts do not measure inference cost.

### Multiple edits across independent chains

The [multiple fixture](../../tests/test_gitlab_history_profiles.py)
extends the rotating case to nine one-file groups. The initial MR
contains four booking files, two pricing files, two stock files and a
panel. Each later push changes one booking input and the price in the
same commit. The reporting code and both other consumers are unchanged.
The path set and diff counts stay fixed. Three separate callers outside
the MR connect the groups. The test executes only fixed synthetic code
and data to check all three results on each disposable checkout.

| Push | Booking result | Units affordable | Stock result |
|---|---:|---:|---:|
| 1 | 3 | 20 | 404 |
| 2 | 5 | 10 | 404 |
| 3 | 5 | 8 | 404 |
| 4 | 73 | Division by zero | 404 |

With diagrams the previous check forced full review on push 2.
The new check restores each historical commit's edits in one batch
before testing links, so it never inspects a mix of two revisions.
It partitions the union of path mentions into connected components.
The owner anchors its component. In the original nine-file fixture
the other affected component has one unchanged selected consumer.
An outside file must corroborate all changed inputs in that component
over the entire chain. With multiple edits the check also runs when a previous reader
exists. A read in one component cannot establish the others.
The [controls](../../tests/test_gitlab_history_opaque.py) cover missing,
incompletely supported or joined components, incomplete batches, an older broken
link and a historical connection to the otherwise untouched stock chain.
An unresolved component keeps the full selection. A confirmed link to
another chain reopens that chain.

All 24 pairs passed on stock OCR 1.15.4 with enriched context, fresh
checkouts, signed parent jobs and local synthetic services. Each row ran
with default selection and a literal protected list. The quiet series
investigates on push 4 only. Each investigation uses five booking calls
and three pricing calls before submitting findings. Counts include the
baseline and one native grouping request per job. External HTTPS MCP
was actually invoked on each enabled job.

| Diagram | MCP | Quiet full | Quiet reuse | Always read full | Always read reuse |
|---|---|---:|---:|---:|---:|
| Off | Off | 86 | 68 | 110 | 92 |
| Off | On | 90 | 72 | 114 | 96 |
| On | Off | 90 | 72 | 114 | 96 |
| On | On | 94 | 76 | 118 | 100 |
| Spoiler | Off | 90 | 72 | 114 | 96 |
| Spoiler | On | 94 | 76 | 118 | 100 |

Each arm reviewed nine groups initially. On pushes 2–4 the selector
kept the two original stock records and the panel, reviewing the six
other groups. Both arms posted no findings on pushes 1–3 and exactly
two open findings on push 4, on line 2 in both `src/booking_report.py`
and `src/invoice_sheet.py`. The quiet series used 872 requests versus
1,088 full. Controls used 1,160 versus 1,376. The scripted provider
does not measure inference cost, latency or discovery by a live model.

### Ambiguous pricing consumers

The [ten-file fixture](../../tests/test_gitlab_history_profiles.py)
adds a second consumer of the same price. Two unchanged route files
bind the feed to the estimate and invoice. Neither MR text nor file
order identifies which consumer will fail. Executing the synthetic
routes gives 20, 10 and 8 for both through push 3. At zero on push 4
the estimate returns 0 and the invoice raises a division error. The
scripted reviewer reads each route and price independently and checks
the guard in the assigned patch.

The old diagram selector returned `no_independent_files` on push 2.
The [caller check](../../src/ocr_toolkit/gitlab_history_impact.py)
now keeps a separate set of possible callers for each candidate in a
component without a designated owner. It intersects each set across
the signed revisions. A single caller may support several consumers.
The entire affected component stays fresh, including the guarded file.
No new completion credit comes from these links.

The [negative controls](../../tests/test_gitlab_history_opaque.py)
require full selection if a candidate lacks an explicit path link
or a component has no continuous consumer and caller pair. Switching
callers or consumers between revisions cannot establish continuity.
A historical link to stock brings stock back into review. Shared
and separate stable callers both pass.

All 24 paired comparisons passed on stock OCR 1.15.4 with enriched
context and disposable runners. Each row ran with default selection
and a protected list. The quiet series investigates on push 4 only.
Each investigation makes five booking calls and three calls per pricing
consumer. Counts include the full baseline and one grouping request
per job. External HTTPS MCP was invoked in every enabled job.

| Diagram | MCP | Quiet full | Quiet reuse | Always read full | Always read reuse |
|---|---|---:|---:|---:|---:|
| Off | Off | 97 | 79 | 130 | 112 |
| Off | On | 101 | 83 | 134 | 116 |
| On | Off | 101 | 83 | 134 | 116 |
| On | On | 105 | 87 | 138 | 120 |
| Spoiler | Off | 101 | 83 | 134 | 116 |
| Spoiler | On | 105 | 87 | 138 | 120 |

Both arms reviewed ten groups on push 1. Each reuse job on pushes
2–4 reviewed seven, preserving both stock groups and the independent
panel from push 1 with their signed origins. No findings appeared
through push 3. Both arms posted exactly two open findings on push 4,
each on line 2 in `src/booking_report.py` and `src/invoice_sheet.py`.
The guarded estimate had no finding. Totals were 1,004 versus 1,220
quiet and 1,400 versus 1,616 with earlier reads. GitLab, documentation
and provider endpoints were local fixtures. These counts cannot establish
token savings, money saved or live model accuracy.

### A gap in one pricing route

The `gap` variant keeps both explicit routes and changes an internal
dictionary key from `unit` to `amount` on push 2 only. The invoice route
resolves `unit-price` to `unit_price` at runtime. It loses its distinct
feed term on push 2, even though the invoice still executes. The
estimate route retains its match throughout. Pushes 3 and 4 must
account for the gap even after the original key returns.

Before the fix, the diagram case with HTTPS MCP and a protected list
fell back to `no_independent_files` on push 2. Now the selector traverses
from both consumers in every snapshot and includes path neighbours
of the resulting set. The estimate's continuous match bounds the pricing
component. It never gives the invoice credit for a previous review.
The controls also connect the uncertain consumer to stock, remove
the owner's match, alternate consumers and return an incomplete read.
The first case reopens stock while retaining the panel. The remaining
cases require full review.

All 24 enriched comparisons passed on stock OCR 1.15.4, with 192
disposable jobs across both arms. Every row matched the request counts
in the preceding table, including the baseline. Pushes 2–4 reviewed
the three pricing groups and four independently changed booking groups.
Stock and the panel retained their original signed records. Both arms
posted only the two expected findings on push 4 at the same lines.
The gap cost no additional scripted requests. The candidate dispatch
gate was enabled only in the test harness.

### An invoice and an unrelated panel in one OCR group

The `mixed` profile retains the pricing gap and both independent edits.
The [scripted peer](../../scripts/ocr_qualification/peer.py) pairs the invoice
and panel by their indices in each actual grouping request. With the
original padding, OCR split the suggestion into separate tasks. Reducing
the filler functions in just those two files produced a real two-file
task. The [job checks](../../tests/gitlab_history_jobs.py) require the exact
pair in the review prompt and in one current signed record, as well as
individual file coverage. A split suggestion fails these checks.

Before the fix, reading the price on push 1 with a diagram and no
external MCP caused `no_independent_files` on push 2. OCR had attributed
the price read to both members. The repository graph reached only the
invoice. When checking callers, Toolkit now starts the impact search
from their signed groups across the chain, including the panel. This
can only widen the set of paths requiring review within that search.
An independent control connects the panel to stock through an unchanged
file and requires stock to return as well. A group cannot supply missing
caller evidence. Unexplained reads still veto narrowing.

All 24 four-push comparisons passed on stock OCR 1.15.4 using the same
diagram, MCP, Rules and read schedules as the gap profile. The 192
disposable jobs reviewed nine groups for ten files on each full pass.
On pushes 2–4 the candidate reviewed seven groups for eight files.
The two stock groups kept their original signed records. The mixed
record was fresh each time and counted exactly one finding on push 4.
Both arms posted the same invoice and booking findings on line 2 and
none earlier. The current request assertions give 980 versus 1,124 full
with late reads and 1,376 versus 1,520 with earlier reads, including grouping.
Analysis was off. No live model or hosted GitLab was involved.

## Line changes in the mixed group profile

The [resized profile](../../tests/test_gitlab_history_profiles.py) runs
the same 24 comparisons with different line counts. A simple numeric
body changes on push 2. Each of F#, Go, C++ and Rust appears in six
cases, paired with a Rules and gateway setting. This is not a full
cross-product of languages and settings. A synthetic adapter reads
the operands to exercise the route without compiling these sources.
A separate [caller test](../../tests/test_gitlab_history_impact.py)
keeps a sibling independent despite shared syntax and follows two
levels of callers with both C++ and an unknown extension.

On stock OCR 1.15.4 all 24 comparisons passed, including one isolated
retry after macOS process-group cleanup could not be verified. Two
similar stops in the earlier run passed in the final matrix. Cleanup
verification stayed enabled. Each successful pair used four full and
four candidate jobs. Both arms posted only the two expected findings
on push 4, with matching files and lines. The candidate kept two
signed stock groups on each of pushes 2–4. That gives 720 group reviews
against 864 full across the 192 jobs. The stage assertions count one
grouping request per job and two requests per reviewed group, plus
the same tool and finding turns in each arm. Skipping 144 groups saves
288 scripted requests (2,356 versus 2,644). These counts measure dispatch
only. They cannot establish live model recall, token cost or latency.

## Non-numeric source changes

The `rewrite` profile in [the same matrix](../../tests/test_gitlab_history_profiles.py)
replaces a constant with a new helper and a string argument on push 2.
Pricing edits also introduce nested functions and guards in the fixture.
The Python driver checks the duration using the helper argument. It does
not interpret arbitrary source. Separate native checks compiled and ran
the C++ and Go examples, producing 3 before and 5 after. F# and Rust
used the adapter only.

Before the change the second push returned `dependencies_unverified`.
The first revision of the new scan connected all groups in four cases
without diagrams where the selection policy listed the files. Both
diagram modes already used the verified inventory exception. Applying
the same check without diagrams restored reuse in those four cases.
The final eight comparisons without diagrams and sixteen with diagrams
passed on stock OCR 1.15.4. The 24 pairs cover both read schedules,
both selection policies and a real call to a local HTTPS MCP peer in
half the cases. No hosted service or inference was used. Dispatch and
signed origins match the [resized comparison](#line-changes-in-the-mixed-group-profile),
including 720 versus 864 group reviews and 2,356 versus 2,644 scripted
requests. The same two findings appeared only on push 4 at the same
positions. Two numeric controls and both opaque runtime controls passed.

[Focused checks](../../tests/test_gitlab_history_impact.py) cover renamed
functions, both sides of a replaced call, a transitive caller, non-ASCII
identifiers and a removed link through a file outside the diff. A lexical
binding is a heuristic. A dynamic lookup or a convention with no shared
terms may still hide a dependency. The signed chain authenticates the
observations and does not prove that the observations were exhaustive.

## Late targets in a mixed assignment

The [mixed-group controls](../../tests/test_gitlab_history_profiles.py)
use the first two heads of the rewrite sequence on OCR 1.15.4. The
invoice and panel share a task. On the second push two stock files
and an independent calendar file are omitted. One of them contains the same return statement as the
panel. A verified file read can still reach it. OCR rejects the mixed
task's comment on that stock file and returns success after task
completion. Toolkit previously returned zero despite the failed call.

A validated failure count for `code_comment` now stops a narrowed
enriched job before the reporting filter removes tool details. The
control verifies exit 2, no result, no new artifact and no GitLab
writes. A separately requested full pass on the same head gives the
stock group the finding and posts it on stock line 4. A separate
control introduces the omitted target only in the admitted diagram
and verifies the same refusal without a comment.

The recovery comparison uses twelve disposable jobs across four arms,
including a baseline per arm. The peer selects the comment owner using
the actual assignment and prior-work rows. The selective experiment
uses the rejected call arguments in the private trace or references in
the admitted diagram. The group label in diagnostics is not the target.
The test harness transfers a keyed tag bound to base, head and the
original inventory. It subtracts the matching target and its connected
component from the ordinary selection before group closure. The target
and warehouse share an unchanged route. Both are reviewed again, while
the calendar keeps its signed baseline record. The original seven fresh
groups also run again. The failed job supplied no reusable completions.

| Signal | Rejected pass | Full retry | Selective retry | Rejected pass plus selective retry |
| --- | ---: | ---: | ---: | ---: |
| Rejected comment | 18 | 24 | 22 | 40 |
| New diagram reference | 16 | 22 | 20 | 36 |

Counts include grouping requests and exclude the shared baseline.
The explicit retry saves two scripted calls compared with a full retry.
It costs more overall than full dispatch on the first attempt. The
comparison uses stock OCR 1.15.4, no inference and no hosted GitLab.
The harness supplies the cross-job tag in memory. A real failed job
does not upload a history artifact. Keep the explicit full retry in
production. Neither arm detects a target that never appears.

## Discussion displacement at the protected limit

[Four comparisons](../../tests/test_gitlab_enriched_reuse.py) exercise
direct and draft delivery with both orders of two human roots and a
bot summary. Each starts with an eligible baseline and a protected
one-thread limit. On the next push the provider admits one root and
omits two entries. Reversing the human roots changes the admitted text
without changing either count. In both orders, an unaccounted omission
triggers `context_changed` before parent artifact lookup. All three groups
run, posting succeeds, and the new inventory has no parent and grants
no reuse. Equal counts cannot authorize a skip.

## Native selection across releases

The [diagram control](../../tests/diagrams/test_enriched_handoff.py)
uses the response to a cross-group comment to distinguish refusal from
relocation. The same test ran on 1.15.3 and 1.15.5. Neither outcome may
publish a misplaced finding from a narrowed review. On 1.15.5 the
assigned owner alone can publish the finding on line 1 in both full
and partial review. An additional refused comment still stops partial
publication because the counter cannot identify its intended target.

On Darwin arm64, 1.15.5 reproduced all 24 rewrite comparisons. Linux
amd64 on 1.15.5 and Darwin arm64 on 1.15.3 also passed the
`rewrite-True-True-True-on` pair. The label cases remove the local
reuse capability during the test. The next GitLab job can still
use signed primary completions.

### OCR upgrades between pushes

The [upgrade comparison](../../tests/test_gitlab_history_profiles.py)
originally returned `settings_changed` on push 2 because the executable
digest was in the enriched settings. Each runner now verifies its own
executable before selection. No native session is transferred.

| OCR versions on pushes 1 to 4 | Pairs passed | Full groups per push | Groups with reuse |
| --- | ---: | --- | --- |
| 1.15.3 → 1.15.4 → 1.15.5 → 1.15.5 | 8 | 9, 9, 9, 9 | 9, 7, 7, 7 |
| 1.15.3 → 1.15.5 → 1.15.5 → 1.15.5 | 8 | 9, 9, 9, 9 | 9, 7, 7, 7 |
| 1.15.3 → 1.15.3 → 1.15.4 → 1.15.5 | 8 | 9, 9, 9, 9 | 9, 7, 7, 7 |

Set `OCR_UPGRADE_BINARIES` to four absolute executable paths in push
order separated by the platform path separator. Run
`pytest tests/test_gitlab_history_profiles.py::test_enriched_upgrade_between_pushes`.
Each pair uses the same four heads, with and without a parent history.
Both diagram modes, both read schedules and both selection policies
use a loopback HTTPS MCP call in every job. The two stock groups retain
their first-job records. Both findings appear on push 4 at line 2 in
the same two files. Darwin arm64 ran 192 disposable jobs with scripted
responses, 720 group reviews versus 864. This measures dispatch and
publication, not live model quality or spend.

Run `pytest tests/test_reuse_upgrade.py` with the same four binaries to
compare persistent local worktrees and context-off disposable jobs.
The original control gave 9, 7, 9, 7 groups with context off and forced
all nine on every diagram pass. The revised control covers local and
context-off runs, diagrams off or requested, with and without HTTPS MCP.
Each full comparison assigns 9, 9, 9, 9 groups. Reuse assigns 9, 7, 7, 7.
Inspect the omitted paths in the fresh diagram prompts, local source IDs
and signed GitLab parent links. Each of the three upgrade schedules passed eight pairs on Darwin arm64
(192 scripted runs). The tests also exercise removal of the optional
reuse handoff while retaining official executable verification.

Before the fix, local file-only matches without MCP skipped eight files
on the fourth push, losing both findings. The regression checks actual
assignments and both finding paths and texts against the full control.
The additional veto follows unchanged repository drivers from fresh
files. A file reviewed since the group baseline can have a newer origin.
Treating every edit since that baseline as fresh incorrectly reopened it.

## Ten pushes

Run `tests/test_reuse_upgrade.py::test_long_history` with
`OCR_FEDERATION_QUALIFY_BINARY` set to the native executable.
With OCR 1.15.5 the former depth check forced full review on push 6.
In both context-off and enriched comparisons the revised walk retained
two original groups on pushes 2 through 10. Each series assigned 72
groups versus 90 with full review. The same two findings first appeared
on push 10. Both open discussions matched the full control by file,
current head, line 2 and finding text. Removing the first artifact
after posting invalidated the final proof on a separate readback.
Each job used a fresh checkout, a generated diagram,
a loopback HTTPS MCP call and scripted responses.

The single-page control used nine commit requests per phase on push 10.
The multi-page fixture puts 100 unrelated pipelines before the MR jobs
and 100 unrelated jobs before the first producer. Both modes now use
two commit requests per phase, one for the tip and one for the older
range. Before intermediate copies, context off read two pipeline pages, ten job pages and nine
artifacts per phase. That gave 46 history GETs across review and posting.
With individual commit requests the same pages would require 60.
The former single-page selector could not finish this fixture.
After push 3 the fixture removes the push 2 artifact. Both modes retain
the original completions through push 10. Only the direct parent and
the baseline need live downloads in this series. On push 10 each phase
reads two commit responses, two pipeline pages, three job pages and two
artifacts. Across review and posting that gives 18 history GETs. Full
review needs no history GETs. The separate final readback rejects both
a modified copy and an unavailable baseline.

Copies increase artifact size. The last context-off and enriched artifacts
were about 14 and 33 kB respectively. The number of live reads depends on
actual result origins, findings and the space available for copies.
These local peers do not measure GitLab latency, live model quality or spend.

## Positions across three jobs

The [detached job tests](../../tests/test_gitlab_enriched_reuse.py) use
both direct and draft posting. Job 10 opens a finding on line 1. Job 11
changes another file and preserves the verified origin. Job 12 receives
either a stale head or a projection on line 2 with the original on line 1.
All four cases already selected full review, but posting suppressed the
current finding using only the original position. Checking both positions
retains the discussion and publishes one current finding on line 1.
No reuse credit or approval follows from the invalid projection.

The [impact controls](../../tests/test_gitlab_history_impact.py) also
follow a call into an unchanged routing file and back through two selected
consumers. Treating every word before a parenthesized expression as a
binding joined independent groups in all 24 rewrite cases. Requiring a
preceding declaration token for the spaced form restored the independent
chain while preserving the mixed route.

## Hidden owners without MR hints

The same heads c746d235, 63bc84e3, 6da7b289 and 4110aee6 each ran
16 times. All 64 disposable jobs used stock OCR 1.15.4, enriched MR
and CI context, signed history, live diagram submission (on, on,
spoiler, spoiler) and external HTTPS MCP. GitLab, documentation and
the provider were synthetic loopback services. The existing repository
link covers A–D. Neither the MR text nor discussions identify E–H.
The experimental dispatch switch applies only to the later reuse jobs.

| Four pushes | Fresh groups | Requests / paired full | Correct discussions / full |
|---|---|---:|---:|
| Reopen one additional group per push, owner E, F or G | 8/5/6/7 | 81 / 93 | 1 / 1 |
| Same selection, owner H | 8/5/6/7 | 77 / 93 | 0 / 1 |
| E repeats a documentation query on push one, owner E | 8/5/5/5 | 76 / 94 | 1 / 1 |
| E makes a distinct query on push one, owner E | 8/5/5/5 | 76 / 94 | 1 / 1 |
| Only F repeats the query, owner E | 8/5/5/5 | 72 / 94 | 0 / 1 |
| E and F repeat the query, owner E | 8/6/6/6 | 83 / 95 | 1 / 1 |

The first experiment removes the lexically first remaining candidate
and closes over whole groups. A fresh partial completion cannot replace
the original proof. The deferrals therefore shrink from three to two
to one. E returns by ordering alone. Changing only the deployed owner
to H loses the final line-one discussion. No sampling rule that leaves
one of these indistinguishable groups out can guarantee all four cases.

The second experiment leaves candidate selection intact. The scripted
peer adds documentation use on the first job only, independently of
the hidden deployment. Neither the tool arguments nor the replies name
the owner. The signed inventory already prevents skipping an external
consumer. Each retained record still belongs to job 10 on push four.
When E repeats B's query the gateway records three completed calls,
one cache hit and two HTTPS tool requests. A distinct query records
three HTTPS tool requests and zero hits. Later jobs make two HTTPS
tool requests each. The permanent `shared_query` regression in
`tests/federation/test_history_gitlab.py` checks that both consumers
lose eligibility even when there is only one upstream response.

The cached E pair used 2,975,996 versus 3,704,913 provider request
bytes and 22.23 versus 19.09 seconds. The distinct E pair used 22.78
versus 19.11 seconds. The matrices overlapped. There is no measured
latency or monetary saving. No automatic discovery of an otherwise
silent owner follows from a scripted call. Do not force tool calls
to manufacture this signal. The normal qualification gate stays closed.
Local patches and results are in `.quality-logs/ocr-1154-lab/ownership-audit/`.

## Enriched text and the hidden fifth group

Used the exact eight-group heads c746d235, 63bc84e3, 6da7b289 and
4110aee6. The unchanged repository reference connects A–D only.
Seven paired comparisons ran 56 disposable jobs with stock OCR 1.15.4,
enriched GitLab context, signed history, diagrams, external HTTPS MCP
and scripted responses. Each pair used the same MR text and deployed
owner for both selectors. No new CI input or application execution.

The original MR has no distinguishing mention. The positive controls
add an ordinary sentence containing a unique identifier from E or F
to the synthetic GitLab response. This simulates a clue already present
in a real review. It does not show that operators routinely supply one.
The deployment choice is available only to the scripted reviewer and
position assertions. The selector matches complete case-folded words
in admitted text against source words without interpreting the language.

| Input and deployed owner | Fresh groups | Requests | Request bytes | Seconds | Correct discussions |
|---|---|---:|---:|---:|---:|
| Paired full controls | 8/8/8/8 | 93 | 3,663,168 | 17.35–17.96 | 1 |
| Original text, E | 8/4/4/4 | 65 | 2,520,505 | 19.19 | 0 |
| Description names E, E | 8/5/5/5 | 75 | 2,934,251 | 19.83 | 1 |
| Description names F, E | 8/5/5/5 | 71 | 2,764,414 | 20.94 | 0 |
| Description adds E on push three, E | 8/4/8/5 | 79 | 3,096,051 | 18.33 | 1 |
| Discussion names E, E | 8/5/5/5 | 75 | 2,934,251 | 19.89 | 1 |
| Description names F and discussion names E, E | 8/6/6/6 | 81 | 3,177,648 | 19.93 | 1 |
| Same discussion names E, deployed owner F | 8/5/5/5 | 71 | 2,764,414 | 18.99 | 0 |

The late edit invalidated the previous settings on push three. The new
full inventory supplied the three retained origins on push four. Checks
cover the complete records, current diagram and GitLab line-one readback.
Counts include grouping. Overlapping loopback timings do not estimate
model latency or spend.

The first lab selector rereads blobs and adds description matches to
the graph. That order risks letting a mention satisfy the independent
reader check elsewhere. The second uses the existing dependency scan
and only subtracts from candidates before whole-group closure. It uses
the model-visible discussion projection after policy validation and
unions mentions from both sources. Neither source can prove that a
different owner is safe to omit. Even a unique match can be stale.
Keep both experiments local. Reproduction patches and results are in
`.quality-logs/ocr-1154-lab/enriched-hints/`.

## Eight groups across four pushes

The expanded fixture keeps the same 202, 303, 404, 505 sequence. Four
additional opaque files E–H change in a separate commit before the first
push. Their values remain at 202. Each full control uses exactly the
same four heads as its paired experiment. The extra files change the
original Git hashes. The first diagram task reads D, even when C or E
owns the limit. Only the scripted peer knows the deployed binding.

Run stock OCR 1.15.4 with enriched context, diagrams on/on/spoiler/spoiler,
two HTTPS documentation calls per job and disposable GitLab runners
on loopback. The first job reviews eight singleton groups. On pushes
two through four the fixture lifts the qualification gate. One selector
adds the joint edits from the prior experiment. The other leaves the
Toolkit selector intact and supplies an unchanged repository file
containing the opaque identifiers of A–D. Neither requires CI tracing.
The first selector depends on how commits were split. The second depends
on the references actually present in the checkout.

| Selection and deployed owner | Fresh groups | Requests | Request bytes | Posted on correct line |
|---|---|---:|---:|---:|
| Full review | 8/8/8/8 | 93 | 3,663,168 | 1 |
| Toolkit without corroborating links, C | 8/8/8/8 | 93 | 3,663,168 | 1 |
| Joint edits, C or D | 8/4/4/4 | 69 | 2,690,470 | 1 |
| Visible A–D, C | 8/4/4/4 | 69 | 2,690,470 | 1 |
| Joint edits or visible A–D, hidden E | 8/4/4/4 | 65 | 2,520,505 | 0 |
| Either selector with an additional reference to E, E | 8/5/5/5 | 75 | 2,934,251 | 1 |

Totals include four grouping requests. The 69-request runs avoid 12
of 32 group reviews and 26.6% of request bytes. The missing four calls
in the hidden-E runs are the lost finding's reads and submission.
The visible-E control keeps F–H deferred. Every deferred group retains
its complete signed origin across jobs. Each comparison checks current
diagram content, actual assignments, approval restrictions and discussion
readback on line one. Across the 64 jobs, four-job totals for successful
partial selections were 19.31–20.94 s versus 17.13–17.87 s for their
full controls. The two test matrices overlapped. No model cost or
hosted speedup was measured.

The extra reference is a positive control for an existing link. A caller
would need an independent reason to believe the set of links is complete
before using its complement for skips. The normal qualification gate
stays closed. The fast regression in `test_gitlab_history.py` also
checks that touching E returns both members of an E/F group. The native
fixture uses singletons throughout. Reproduction and measurements are
under the ignored `.quality-logs/ocr-1154-lab/islands/` directory.

## Swapped targets before dispatch

The same four heads below admit two runtime configurations. Both use
the same enriched inputs, opaque paths, signed history policy, diagram
settings and HTTPS MCP responses. Only the scripted review peer knows
which file supplies the deployed limit. It reads the assigned file,
the multiplier and the batch before submitting a finding. The first
diagram task always reads D. No job executes the application or needs
a new CI artifact. Each uses a disposable checkout and the official
OCR 1.15.4 executable.

On the fourth push 505 exceeds both 2 × 203 (C) and 2 × 202 (D).
The prior batch of 404 exceeded neither. Full review places the
discussion on line 1 of src/c462d.py or src/d921a.py respectively.
The deployment choice is absent from Git. Even a perfect reconstruction
of these edits cannot choose between those outcomes.

| Binding | Four pushes | Peer requests | Request bytes | Correct discussions |
|---|---|---:|---:|---:|
| C | Full | 61 | 2,350,364 | 1 |
| C | Trust the co-read | 48 | 1,933,351 | 0 |
| C | Include joint edits | 61 | 2,350,364 | 1 |
| D | Full | 61 | 2,350,372 | 1 |
| D | Trust the co-read | 52 | 2,102,348 | 1 |
| D | Include joint edits | 61 | 2,350,372 | 1 |

After transferring the signed read check, the unmodified impact veto
with only the qualification switch lifted also matched full review
on both bindings (61 requests each, 16.956 and 16.481 seconds).
Full controls took 15.651 and 16.168 seconds. Joint edits took 17.317
and 17.554 seconds. Trusting co-reads took 18.210 and 18.237 seconds.
These single local timings include test server and runner overhead.

Before dispatch the experiment walked at most eight local single-parent
edges from the previous head to the MR base. It compared bounded trees
on each edge. Both candidates changed in the same commit as the diagram
owner. Returning both leaves no independent group here. Inspecting only
the latest commit loses that signal after the first full refresh.
This additional Git walk stays in the lab. Its cost buys no reduction
on this case. The co-read arm deliberately bypasses corroboration.

Toolkit now keeps older group reads and diff references from the same
authenticated chain in memory for the diagram impact check. These can
only add work. An independent reader on the immediate parent remains
mandatory. A full baseline resets the chain. No extra API call, signed
field or user action is required. The normal enriched gate stays closed.
See `test_older_reads_can_only_expand_current_impact` and the local
`.quality-logs/ocr-1154-lab/twins/` reproduction.

The former native prototype filtered assignments after grouping and
relayed foreign targets to an owner, including a completed owner. Stock
exclusions act before that boundary. Supplemental context cannot restore
native ownership, recover an unreported target or authorize a relocated
comment. Keep full dispatch where this matters. A distinguishing input
would have to identify the active binding independently before selection.
An additional hint that is identical in both configurations cannot do so.

## Late signal from a live tool result

On 43dcce15, 4afb9eba, 5a3a4c62 and 16c83b14, the first diagram task
read the changing input and an unrelated file. The changed group never
identified the true owner. The release executable ran enriched reviews
with signed histories, generated diagrams and a local HTTPS documentation
peer on disposable checkouts. No CI instrumentation or MR code execution
was needed. The test provider independently checked the overflow when
the actual owner ran on the last push. It emitted the same line-one
discussion for both documentation variants in the full controls.

| Four pushes | Requests | Request bytes | Seconds | Correct discussions |
|---|---:|---:|---:|---:|
| Full | 61 | 2,350,364 | 16.592 | 1 |
| Co-read with decoy | 48 | 1,933,351 | 18.205 | 0 |
| Check live tool numbers and repeat when crossed | 66 | 2,636,939 | 21.994 | 1 |
| Control with a different threshold, full | 61 | 2,350,364 | 16.635 | 1 |
| Control with a different threshold, same check | 48 | 1,933,351 | 19.265 | 0 |

The experimental observer compared removed and added decimal tokens
from immutable parent and current blobs with numbers in successful
external tool responses in the native trace. The change from 404 to
505 crossed 500. The harness withheld the partial result before posting
and ran all groups at the same head. Only that full result was published
and signed. No external result or extracted number entered history.
With a threshold of 900 the same defect went undetected. The comparison
cannot tell which number describes the input or which file owns the rule.
The retry added five requests and 12.2% request bytes over full review.
Neither the cost nor the counterexample supports shipping it.

The reproducible test patches live under the ignored
`.quality-logs/ocr-1154-lab/` on the research machine. The ordinary
regressions live in [the graph tests](../../tests/test_gitlab_history_opaque.py),
[trace verification](../../tests/test_local_reuse_replay.py)
and [the native diagram test](../../tests/diagrams/test_enriched_handoff.py).
Use deterministic peer calls as a measure of work, never as actual
inference time, cost or representative model recall.

## Earlier measurements and decisions

These entries describe specific revisions. Dates, pending actions,
qualification status and provisional proposals refer to their respective
experiments. The active plan supersedes historical instructions.

**Local implementation**

At intake the only open issues were #491–493. OCR v1.15.3 remained
latest and all four upstream items above were open. The local base is
the reviewed planning commit `2702ff19`. Preserve the 15 reproduction
cases and verify each implementation stage before moving on.

WQ-05–07, local changes on `44d3ebfa`. The open issue list still contained
only #491–493 and the latest published OCR was v1.15.3 on December 27.
The full quality check passed with 9,372 tests, 366 subtests, 289 skips
and 90.56% coverage. A separate native selection passed all 56 cases with
OCR 1.15.3 and controlled peers, including the combined context, gateway
and diagram transitions. See the [live pilot](#governed-documentation-tools)
for provider timeouts and the limits of these results.

WQ-05–07, test changes on `9e92f653`. The [combined control](#diagram-owner-and-finding-targets)
passed all 38 synthetic jobs, including the expected refusals. The related
GitLab history, delivery, diagram and federation suites passed 573 tests.
The one skipped mixed SDK test passed separately with an isolated Python
MCP SDK 1.30.0 peer and the locked 2.4.1 peer. Both negotiated their
expected stdio revisions and completed a call. No live inference, hosted
GitLab or change to the production selection gates in this experiment.

WQ-05–07, corrections on `a93bcf47`. The one authorized live review of
`2702ff19..a93bcf47` used the same installed client and ChatGPT profile.
Preview predicted 21 of 38 files fresh. Registration metadata changed
between preview and dispatch, consistent with the known
[#2497](https://github.com/alibaba/open-code-review/issues/2497)
fallback and our [PR #2498](https://github.com/alibaba/open-code-review/pull/2498).
Model discovery came after preview in this run. Follow the
[preparation order](../../docs/local.md#review-preparation) and repeat preview
after discovery. Metadata cannot identify the writer. Actual selection
was 38 fresh, zero reused. All completed in 193 seconds, with 3,187,120
tokens including 2,660,560 cached, six findings, DLP passed and new
history. Provider caching does not demonstrate Toolkit reuse.

Each finding has a model-free regression or independent control. Compare
the browser's localized amount and coverage against report JSON and check
the installed fixture's arithmetic separately. Compare the actual selected
background size with runtime telemetry. Require the last blank line after
chunked trailers, limit status and header reads under the shared posting
deadline and close retryable responses without draining the body. The
10,001-file Git tree crosses the batch boundary with a deleted link while
retaining both revision byte budgets, one edge limit and the deadline.

The corrected target checks passed 175 native tests with OCR 1.15.3
and controlled peers. This includes the 41-job comparison, both local
diagram transitions, context-off GitLab and the protected enriched
recording and test-only dispatch cases. No additional live inference.

The [disposable runner fixture](../../tests/gitlab_history_jobs.py) replaces
linked worktrees in the native handoff, diagram, gateway and enriched
controls. Each job fetches only its head and ancestors into a new Git
repository without alternates. It starts with a fresh home, cache, config,
temporary directory and no inventory file. The signed artifact reaches
the next job through the test forge API. The peer and test process persist
to observe requests. This does not certify hosted runner provisioning.
A separate 35-test native run on that boundary passed, including unavailable
history before review and during posting, credential rotation and the
41-job control. Keep `review` and `post` in the same job. See the
[disposable job recipe](../../examples/gitlab/README.md#reuse-across-disposable-runners).
All 16 additional GitLab diagram cases passed on the same isolated
runner setup. The final local quality gate passed 9,410 tests and 366
subtests with 291 skips and 90.64% coverage. The workspace recovery
fixture disables detached maintenance for its initial commit only.
This keeps a transient Git maintenance lock out of the initial snapshot
without relaxing the comparison of the source tree.

WQ-03. Both original cost regressions failed on the baseline and passed
after the fix. The installed wheel and the wheel rebuilt from the sdist
retained the omitted rate through partial refresh, outage and empty
catalog, then picked up its replacement. All 18 offline Chrome cases
passed, including the four priced views. Browser review corrected a tab
visibility race. Code review caught timestamps that would collapse to the
same microsecond. The final focused suite passed 174 tests after rejecting
lossy timestamps without dropping their prices.

Live local review of `6520bd38` on the planning base completed all 11
selected files with six original exclusions. It saved 11 completions and
proved dependencies for seven. Both findings concerned the browser gate.
The old check accepted a 375 px overflow confined to the technical tab
and a priced report missing its cost object. The revised check rejected
each altered copy separately and passed all 18 original cases.

The second live review, `2702ff19..e1dcef3e`, retained ten original clean
entries and dispatched only the changed browser test. No new findings,
unfinished items or DLP loss. All six original exclusions stayed separate.
No matching cold run was made for a cost comparison.

WQ-04. The reason is emitted once at dispatch, including when progress
is disabled. The latter case failed on the initial implementation through
the real CLI. Review also caught misclassified Git timeouts, shallow
ancestry and dependency refusals. Fixed and covered those cases. A job
with no unchanged clean match no longer scans source files. A separate
producer message explains why verified completions could not be exported.

WQ-05. The combined protected v4 policy was exercised through the TLS
GitLab peer, real MCP store, tool responses and bootstrap. Matching counts
hid different failed checks and pipeline origins. A reply entered remediation,
then disappeared on resolution or a stale position. Standalone summary
and system omissions affected completeness. An extra discussion displaced
a CI record under a shared limit. Keep all of these cases as controls.

WQ-04–06. On OCR 1.15.3 with a scripted provider the protected job with
context off verified 16 of 17 singleton groups and sealed 12 clean entries.
With enrichment it verified 15 of 17. Ten met the singleton conditions
before the profile gate. Intent binding or a verified head read would each
add one in isolation. Two shared groups both verified, one with a finding.
Neither passed the singleton requirement. Enriched jobs emitted no inventory.
These counts measure fixture behavior only.

On two protected runs with one stable rule exclusion OCR completed all
17 selected files. The excluded item ID stayed fixed and only the edited
completion changed. Both runs still refused GitLab history. With no original
exclusions the signed one-hop control in separate worktrees ran A–D, A,
A–D, A. The third job could not use the grandparent after a narrowed parent.
Both native previews and supplied previews agreed. The control supplied
completion observations and GitLab pages. It did not post to a live MR.

Local OCR with a loopback provider ran A–D, A, B and reverted A, then
rechecked all five after a rule change and finally only D. Independent
entries retained their original run and head. In a separate mixed project
OCR selected seven files, including a custom extension only after explicit
inclusion. An F# edit sent only that file back. C#, Visual Basic, C++,
Go, Rust and the custom file kept the original completion. Preview sent
no model requests. No copied extension catalog is required.

Live review of `2702ff19..69ddac88` completed all seven new assignments
and skipped eleven verified entries with seventeen original exclusions.
One auxiliary read started beyond the end of the import walker. Manual
inspection of that file confirmed the swallowed budget exception. The five
findings reproduced locally. Check Link-only pagination, corrupt versus
unavailable downloads, a missing local parent, import limits and malformed
source on either side in `test_gitlab_history.py` and
`test_gitlab_ci_boundaries.py`. Include a matching row alongside an
unidentifiable row and a full page that hides another match. Transitive
read limits keep importers fresh without losing unrelated clean matches.
The first full check passed 9,192 tests with 227 skips on `69ddac88`.
After corrections the focused GitLab suite passed 253 tests.

The next live review, `2702ff19..4e076374`, dispatched five files and
retained thirteen prior entries. It reported two diagnostic edge cases.
The producer unit control now prioritizes finalized exclusions or warnings
over an empty trace. Original preview exclusions still prevent GitLab
history before observation. The TLS control rejects non-finite numbers
including exponent overflow in an untrusted inventory as invalid proof.
The focused suite with native previews, protected producers and posting
passed 199 tests after these corrections.

On `f1f010b1` the local preview and live dispatch agreed on two fresh
files and sixteen skips. OCR rechecked the edited history module and the
unchanged provider with a previous finding. Both assignments completed
without tool failures. A full local check passed 9,231 tests with 227 skips.
Follow-up regressions covered four more findings. The real preview-to-seal
sequence now reports the original rule exclusion at both decisions. The
provider recognizes total-page evidence, rejects conflicting page numbers
and incomplete downloads before decoding, and tolerates empty members of
a combined Link field. The revised focused suite passed 388 tests with
qualified OCR and controlled GitLab and model responses.

**Cross-push controls on the local 5029fc27 implementation**

For #491 the combined TLS/MCP fixture compared two heads with one complete
unpositioned human note and two fresh passing checks from each current
pipeline. A test-only keyed comparison matched across new head and intent
IDs, context handles, expiry and check completion times. The old handle
was rejected. An author swap changed the comparison despite identical
visible text. Editing a literal commit ID in the MR description also
changed it. Global replacement of SHA strings would hide that edit.
This tests groups without context reads. Positioned threads, omissions
and post ownership still require their own checks.

The direct and draft `post` tests used synthetic receipts with immutable
Git input and a TLS peer. The original control excluded only an unchanged
clean file. Both files with open findings stayed in fresh coverage. A new
head retained the earlier summary and added its own. Two retries replaced
only the matching revision's summary. Both open findings stayed intact.
When the peer acknowledged a deletion with 204 but retained the note,
posting returned success and the exact new summary was found. Both
`/notes` and `/discussions` still contained three summaries instead of two.
The discussion adapter read the published threads twice under the example
v4 policy. Each standalone summary contributed one generic omission.
The earlier finding kept its old position on the peer, adding a separate
remediation omission on the next head even without a reply. This explains
why a successful post or unchanged visible prose cannot authorize reuse.
Live GitLab position updates remain open. The signed link below uses
controlled, projected positions.

### Unchanged groups with open findings

The current GitLab inventory records only clean paths. `History.seal`
subtracts paths with result comments from the candidate list. At posting,
`publish` also subtracts mapped open paths. Neither step preserves an exact
group-to-thread link. Partial posting already preserves prior findings
independently. The following two local controls isolate those contracts.

- In `test_gitlab_history_inputs.py`, real OCR 1.15.3 with protected
  enriched GitLab inputs and a scripted peer reported a mismatch on Python
  (3) after reading the C# producer (2) and its diff. Editing F# alone
  kept both observations valid. The existing per-group check selected
  **one of three** files for fresh work. The original finding and run
  stayed in memory. Full review repeated that finding. On the next push
  changing only C# to 3 invalidated both the recorded head read and diff
  replay. The test dispatched **two of three**, including the unchanged
  Python consumer. Full and narrowed reviews agreed on 3 and 3 and
  emitted no new mismatch. Both narrowed runs sent fewer requests and
  fewer request bytes. This is a traffic comparison with scripted replies.
- In `test_gitlab_history_summaries.py`, both direct and draft posting
  manually excluded unchanged A with an open high-severity finding and
  completed only changed B. Posting B's finding and two summary-only
  retries kept the exact original root, earlier summary and any human
  reply. Auto-approval was enabled and denied. With a projected current
  position the open root counted as current even without a reply. Only
  the version with a reply supplied a remediation bundle. With the old
  position the reply remained visible on GitLab but remediation omitted
  the thread. This is a reason to check effective context separately.

The first control exercises `_scoped_candidates` in isolation. It uses
explicit exclusions, in-memory origins and restored preview rows. It
deliberately tries a fresh F# completion from a narrowed job on the next
push. The same patch and tools did **not** make the other-file blocks
equal. This does not qualify chaining. The second control uses synthetic
posting receipts. It tests preservation even when a new reply would
invalidate the production selection. The following sequence joins these
two controls in an isolated test.

Upstream [closed #854](https://github.com/alibaba/open-code-review/issues/854#issuecomment-7403119616)
because the same diff can conceal a new problem in an unchanged caller.
The indirect fix shows why the old finding and the current diagnosis
must remain separate. This experiment handles observed reads, leaving
implicit dependencies and changed shared inputs unresolved.

### Runtime history and interrupted delivery

The local changes after `38fcbbc` move v2 recording to the protected
`review --reuse` and `post` path. The default enriched run reports
`qualification_pending`, keeps the full preview and sends no history
lookup to the parent API. Successful publication with verified additions
can save a signed inventory. It can include groups with findings and
unchanged exclusions. Context off now links signed clean inventories across partial jobs.
The inventory is not a review receipt or evidence of equivalent findings.

The group selector runs only during qualification. There is no operator
switch. `tests/test_gitlab_enriched_reuse.py` opens that internal gate for
follow-up jobs only. It uses the actual selector, authenticated handoff,
posting workflow, native OCR 1.15.3 and detached Git worktrees. GitLab and
the model are controlled loopback peers. Each edge must be the sole local
and remote parent with a successful job. This early experiment admitted at most four edges and seven days.
The [current walk](#ten-pushes) has no separate depth limit. Only full-origin groups can carry forward. Every member,
verified head read and supported diff read must still match. An unlinked
open root makes the affected group ineligible. Fresh completions on a
narrowed run are recorded without becoming reusable origins.

| Transition exercised | Observed result |
| --- | --- |
| Full job, two edits to one function, then loss of the intermediate artifact | 3, 1, 1, 3 fresh files in both posting modes. The draft case also kept a rule-excluded document outside the three files throughout. The original open root survived once. |
| Change a human note before the next job | Full review and a new root inventory. |
| Artifact GET returns 429 before selection | One artifact attempt, full selection and a new baseline. |
| Artifact GET returns 429 before post, a configured check fails on retry, or labels change on the same head | One fresh finding, retained original discussion, partial summary, no approval or inventory and nonzero exit. |
| History readback returns 503 after delivery | Confirmed publication remains successful without an inventory. No second create. |
| Git overruns, optional preview times out or returns late | Reject the proposal. Preview controls verify one original dispatch with the unmodified bootstrap and projection. |
| Interrupted disk write or existing destination | Never expose the interrupted artifact or replace an earlier file. |

Review caught nullable GitLab line coordinates, a repeated finding
with no new inline write, missing same-head intent and CI rechecks, and
late body reads. The parent walk uses one 15-second deadline within the
24-second selection budget. A second preview gets 10 seconds. Pre-post
verification shares 15 seconds across the chain, discussions, local policy,
CI and intent. Post-delivery readback gets another 15 seconds. Each page
is at most 512 KiB. The initial history reader required fewer than 100 notes and discussions.
The current reader checks [multiple pages](../gitlab.md#experimental-file-reuse) within the snapshot budget.
At `cf7f50df` the strict post check could withhold an artifact after
normal same-head summary cleanup. See the follow-up below. Slow DNS,
connection setup, initial headers and runner scheduling still require
an outer job timeout. There is no automatic new model dispatch
to recover lost proof after review.

The focused native run passed 953 cases and 207 subtests. Subsequent
review tightened direct write reconciliation. A marker on a reply, changed
text or a moved position cannot authorize cleanup. Malformed or truncated
create responses lead to one bounded readback. The follow-up posting
suite passed 429 cases and 207 subtests. These suites overlap.

The first aggregate run exposed five failures in ordinary enriched jobs.
Keep raw comparison data in memory only for opt-in recording with DLP
and a current policy. The affected tests passed after this change. The
final focused run with OCR 1.15.3 passed 136 cases without skips.
`scripts/quality.sh check` then passed 9,322 tests and 366 subtests,
with 248 skips and 90.69% coverage. These are local results. No live
GitLab writes, representative model requests or price measurements were
part of this qualification.

### Outside callers and runtime binding

The original three arms of the [native regression](../../tests/test_gitlab_history_indirect.py)
compare one child commit with the same base, parent and child trees.
Each arm creates its own signed full parent in a detached worktree.
Use OCR 1.15.3 with `OCR_FEDERATION_QUALIFY_BINARY` and the real enriched
review and posting paths. GitLab and the model are loopback peers. The
parent makes no cross-file reads. The scripted child investigates the
consumer whenever it is assigned, discovers the outside driver with
native search and reads the driver and producer before checking the
consumer index. This deliberately tests a new line of inquiry on the
child. It does not estimate how often a model would pursue it.

Only the producer changes. Running the fixed synthetic driver outside
the MR returns 5 weeks on the parent and 73 on the child after the fields
swap. The consumer still reads the first field. The independent panel
does not participate. No changed line count or prior tool read identifies
this relationship.

| Child selection | Fresh groups | Requests to scripted peer | Posted on consumer line 2 |
| --- | ---: | ---: | --- |
| Normal full enriched | 3 | 10 | Yes |
| Original experimental signed selection | 1 | 2 | No |
| With outside references (now part of enriched selection) | 2 | 8 | Yes |

The [repository link check](../../src/ocr_toolkit/local_reuse_session.py) looks up file names,
stems and paths in immutable text without classifying languages. It walks
links in both directions, including old references on edited files, before
the selector closes groups and signed reads. The independent group survives.
The fewer calls in this fixture do not establish token, time or price savings.
No new flag or admission rule was added.

Two controls prevent promotion.

1. [The runtime test](../../tests/test_gitlab_history_impact.py) runs the same
   fixed command with two different source arguments. The repository,
   selected consumer field and driver are identical for the two invocations
   at each revision. Both return 5 before the push. They return 73 and 5
   afterwards. The graph reports only the producer in both cases. Even
   reading every file cannot recover which binding a caller supplied.
   Matching CI job names, statuses and path prefixes do not supply this
   fact. Both example CI checks cover all three `src/` paths.
2. Measure false positives on the immutable Toolkit tree at `cf7f50df`.
   29 of 908 regular files exceed the current 64,000-byte limit. For a
   diagnostic only, use a 1,000,000-byte reader, the 24-second deadline,
   the preceding commit for removed references and just
   `src/ocr_toolkit/gitlab_history.py` as the root. The undirected closure
   reaches 907 files in about 1.3 seconds, all 32 local selections and
   all 13 actual skips. Even limiting the test to outside files naming
   the root and another selected path gives 17 such files and reopens
   11 of the 13 skips. This single-root breadth check does not replay
   a valid GitLab transition. The real commit also adds files.

Keep the signed origins and discussions. Reopen whole groups on positive
evidence. A narrower review needs an independently verifiable bound on
which inputs the omitted work can depend on. A single observed execution
does not constrain other invocations. Without that bound retain full
coverage. Do not execute repository code or import runner state to guess
bindings. The test driver is fixed synthetic data.

### Execution inputs and the review boundary

The [detached jobs](../../tests/gitlab_history_jobs.py) call GitLab review with
`--reuse`, then post to a loopback forge. Each comparison starts with
a separate signed full parent. The child uses the actual parent artifact,
group verification and posting. Compare native assignments, coverage,
the entire carried group record and the posted line. A retained group
appears as a native exclusion and keeps its original job and origin in
Toolkit history. It is never counted as a new OCR completion. All control
arms use OCR 1.15.3 and a scripted peer. Request counts measure calls to
that peer only. No live CI, billing or model quality is inferred.

**Outside caller.** In the [same three-file case](../../tests/test_gitlab_history_indirect.py),
measure the output of the fixed program independently of the reviewer.
On each head replace one file at a time with its MR base version. On the
parent, replacing either producer or consumer changes the result. On the
child only the consumer does. The original producer also returns 73 in
the first position. Restoring the immediate parent delta alone returns 5.
These nine executions justify a test-only veto using both observations.
They do not measure all possible inputs or interactions.

| Follow-up after a full parent | Fresh groups | Requests | Observed result |
| --- | ---: | ---: | --- |
| Producer swap, no earlier investigation, original static selection | 1 | 2 | Missed the consumer finding |
| Same swap, execution veto added to static selection | 2 | 8 | Same line 2 finding as full review (3 groups, 10 requests) |
| Same swap, consumer investigated on both heads | 2 | 8 | Same line 2 finding, panel origin retained |
| Same swap, panel also retrieved a CI outcome | 3 | 12 | Same finding, no eligible unchanged group |
| Panel edit alone, consumer investigated on both heads | 2 | 7 | No finding, producer origin retained |

With the same inquiry on both heads, the consumer's tool schemas and
`review_files` match. Its initial messages differ. The summary identifies
the new head. The search result and outside driver read agree. The producer
reply differs only on the swap. Narrowing moves an omitted path out of
`other_changed_files` into `prior_work`. The control still reads that
producer. This compares specific blocks and responses. It cannot certify
equivalence of the whole prompt or the choices of an adaptive reviewer.

The [group recorder](../../src/ocr_toolkit/gitlab_history_groups.py) already
disqualifies the consumer on the parent due to search or reads outside
the signed partition. Even a panel-only push repeats that work. A group
using context list/get is also ineligible before comparing replies.
The CI control verifies `no_clean_match` and independently shows different
handles and completion times for the same passing check. The dates do
not cause the refusal. Comparing only the check status would lose a
visible input.

**Runtime argument.** The [extensionless control](../../tests/test_gitlab_history_execution.py)
uses protected OCR Rules to select packet, report and panel. The unchanged
dispatch command and archive are outside the MR. For the two declared
invocations, the selected values change from 5 and 5 to 73 and 5.
The child reviewer reads dispatch and both data sources when assigned
report. It identifies the discrepancy from those bytes and the assigned
patch. The observed selection substitutes only the static dependency
decision in the test. Production has no such source of evidence.

On OCR 1.15.4 the observed-input control uses a wildcard to select
the three MR files. With the same two bindings and a literal list
of those paths in the protected Rules file, the old repository check
connected all three through that unchanged file. The protected layer
check removes this false positive. Both selectors below that rely on
observations still use a test substitute for runtime input discovery.

| Scope of the child decision | Fresh groups | Requests | Posted on report line 1 |
| --- | ---: | ---: | --- |
| Existing static check, `dependencies_unverified` | 3 | 10 | Yes |
| Both bindings observed on both heads | 2 | 8 | Yes |
| Full review with all three paths listed in Rules | 3 | 10 | Yes |
| Both bindings observed with all three paths listed in Rules | 2 | 8 | Yes |
| Incorrect declaration covering archive alone, fully observed | 1 | 2 | No |
| Both declared, packet observation missing on child | 3 | 10 | Yes |

The [command controls](../../tests/test_gitlab_history_impact.py) inspect expanded
operands in a fixed synthetic shell trace. A binding can change on either
side. Reading both data files can give identical read sets but different
outputs. These traces are fixture diagnostics only. Never run MR code,
log real shell expansions or export private arguments to obtain this proof.

**Decision.** Preserve signed history independently of dispatch. Use a
positive dependency on either revision to require fresh review. Even a
complete trace of the wrong set of invocations misses a finding.
[CI outcomes](../../src/ocr_toolkit/context/ci_outcomes.py) supply check identity,
status, declared path scope, origin and time. They supply neither the set
of possible invocations nor their actual arguments. Requiring maintainers
to enumerate those manually still leaves the incorrect-declaration case.
The [protected projection](../../src/ocr_toolkit/gitlab_history_context.py)
binds MR intent and shared evidence. A native assignment limits the files
receiving comments. It does not confine what the reviewer can discover.
The successful search outside the MR and read of an omitted producer
demonstrate both gaps. Keep the production gate closed. No language list
or additional flag.

For a future comparison, first establish whether the normal job provides
an independently enforced scope for an omitted group's **possible** inputs.
Compare the exact visible review context and permitted reads within that
scope, including empty searches and accesses outside the MR. A valid
candidate must reopen the consumer on the swap even after a silent parent,
retain it on the panel-only edit, preserve discovery for fresh groups and
refuse incomplete evidence. Stop if the scope can be silently narrowed by
the MR, an unavailable job or an omitted invocation. Do not spend model
budget on a selector that cannot pass these controls.

### Reads outside the diff and search results

The [native controls](../../tests/test_gitlab_history_replay.py) use files in
the same repository. The driver is present at the MR base and unchanged
at both heads. It is absent from the diff. OCR can still find and read
it. Editing that driver puts it in the diff. A separate tree-check
control supplies a stale selection or an exclusion on that changed path
after a simulated parent lookup. Both return `file_set_changed`.

The [working projection](../../src/ocr_toolkit/gitlab_history_replay.py)
replaces the test-only signature domain and injected selector. Only
verified native scopes from the full parent can gain eligibility. Keep
the signed in-diff read edges and original group closure. For reads
outside the diff, rely on the current rule in
[History.propose](../../src/ocr_toolkit/gitlab_history.py) that **every**
tree change must be a selected path on each accepted edge. This reasoning
expires if a future selector ignores any off-selection changes. The
base, partition and protected enriched comparison still have to match.

For a complete default literal search, sign keyed comparisons for two
required eight-byte fragments. Check the old and new **whole blobs** of
changed paths. Unless both fragments occur in the same version of one
blob, that blob cannot introduce, remove or move a match. Fall back on
a possible hit. The earlier prefix-only control unnecessarily repeated
the consumer when just the first eight characters occurred. Compare each
decision with full private Git replay in the test. The next job needs
neither the previous private trace nor another model query for the scan.

Keep this limited to the tested ASCII semantics and single-file groups.
No evidence here covers arbitrary case folding, regex, filters, short
queries, capped search or unsupported tools. Reject changed attributes,
non-ASCII or binary scan inputs, incomplete batches and budget expiry.
The combined read limit is 128,000 bytes. Do not copy
queries, filenames, code or responses into project-readable history.
The tags still expose counts and equality within the same scope. They
must remain inside the protected job's history scope. They are vetoes
and cannot authorize a skip independently.

On OCR 1.15.3 the full panel-only control used three groups and nine main
requests. Repeating the previous consumer inquiry used two groups and seven
requests. The signed test projection retained the producer and consumer
and used one group and two requests. An isolated prefix still allowed that
skip. A real hit, or both fragments appearing separately in one changed
blob, required two groups and seven requests. Altering the artifact forced
all three groups. After the panel-only skip a subsequent producer swap
still reached the consumer and posted its line 2 finding.

The swap by itself used two groups and eight requests when the parent had
read the producer. Stopping at the unchanged driver instead gave the same
search and read results but missed the finding with one group and two
requests. The additional repository reference check restored it with two
groups and eight requests. This is a reason to reopen work. It does not
recover runtime arguments.

### Governed documentation tools

The owner requested explicit local reuse and protected enriched GitLab jobs
against the same documentation service. Keep the scope of external calls
within one run. Never send a previous service reply to a later reviewer.
Bind the registry and credentials by keyed comparison, compare the actual
gateway configuration and verify the current receipt after cleanup. Keep
advisory use comment-only. Denials, timeouts and mismatched accounting
cannot establish new history. Recheck the live settings before posting.

The federation [gateway](../../src/ocr_toolkit/federation/gateway.py) negotiates
an SDK client for each external server independently of the OCR relay.
The lock uses Python MCP SDK 2.4.1. The [TLS control](../../tests/federation/test_https.py)
accepts JSON and SSE responses to Streamable HTTP POSTs. Its strict JSON
peer rejects `initialize` and every POST lacking the `2026-07-28` protocol
header. The [combined jobs](#diagram-owner-and-finding-targets) use that
peer and verify discovery, listing and actual calls on every runner.
Only the fixture CA is trusted for the loopback service. This does not
qualify a deployed GitLab instance or a specific Docctx build.
GitLab permits HTTPS only. The [local stdio controls](../../tests/federation/test_gateway.py)
use a v2 SDK server with automatic negotiation. The optional mixed SDK
test checks the upstream revisions explicitly.

The [gateway run ID](../../src/ocr_toolkit/review_runner.py) is internal to
receipt validation. Neither the local nor the GitLab gateway attaches
a trusted per-review grant to upstream calls. A shared bearer cannot
isolate aliases by review. The operator can supply explicit transport
values. Rotating such a value per job also rotates the
[history settings](../../src/ocr_toolkit/federation/history.py).
Do not treat tool arguments, a request number or a change of connection
as evidence of review identity.

The baseline at `44d3ebfa` refused local history before inference and
performed both enriched jobs in full without a history artifact. The
offline comparison uses native OCR 1.15.3, a real HTTPS Docctx service
with synthetic versioned documentation and a scripted model. Each pair
changes the documentation reader. Both other groups are independent.

| Path | Fresh groups | Main requests with documentation | Main requests with unused service |
| --- | --- | --- | --- |
| Local `--reuse` | 3 → 1 | 10 → 6 | 6 → 2 |
| Protected enriched `review --reuse` and `post` | 3 → 3 | 10 → 10 | 6 → 6 |
| Same jobs with candidate dispatch enabled in the test | 3 → 1 | 10 → 6 | 6 → 2 |

With documentation, resolve, search, open and expand each completed once
per push and returned the requested fragment. With no tool use, all four
counts remained zero. Both GitLab paths signed history after publication.
The experimental second job preserved both omitted records exactly.
Only the scripted controls establish the requested sequence of calls.

The [local native tests](../../tests/federation/test_ocr_qualification.py)
and [detached job tests](../../tests/federation/test_history_gitlab.py) also
change a different file while keeping the reader unchanged. That reader
returns to OCR. Configuration or credential rotation requires new work.
Changing credentials after a narrowed review prevents history export
and approval and produces a nonzero post result. A file outside the diff
linking two selected paths reopens the other member of the pair.

With context off, a detached child changing a different file reviewed
two of three groups with a live HTTPS caller (seven to five main requests),
one with an unused service (six to two). A denied call never reached the
service and left no parent artifact. The next job reviewed all three and
could export a new inventory. The [upgrade comparison](#ocr-upgrades-between-pushes) now
checks forwarding through two subsequent partial jobs. Credentials changed between review and posting invalidate
the proof without replaying delivery. The peer observed no partial approval.

An isolated native local control kept the same registry and credentials
through a full review, a denied call after narrowing and a successful
retry. Both later runs assigned the edited file and the caller, carrying
the clean third file from the original run ID. The refusal left the group
cache byte-identical and qualified zero new files. This additional check
used a private copy of the native regression with the refusal inserted
between the original and the successful child.

The separate guided live-model comparison used synthetic inputs, one
offline HTTPS Docctx catalog, native OCR 1.15.3 and a network-hosted Gemma
4 26B A4B via LM Studio. Only the isolated provider adapter accepted the
test HTTP endpoint. The tool sequence was requested explicitly. These
results predate the diagram changes and used file-only mode. The script
used two disposable GitLab runners against the loopback forge. No live
project or hosted runner was involved.

| Client | First review | Next push | Reused groups |
| --- | --- | --- | --- |
| Local | 133,308 tokens, budget exceeded, two of three files complete | 105,589 tokens, provider timeout | 0 |
| Enriched | 133,737 tokens, provider timeout and budget exceeded | 122,976 tokens, budget exceeded | 0 |

Use native `usage` for budget stops. A 120,000-token budget can be crossed
by the final request. Neither GitLab job produced signed history. A zero
CLI exit on a budget stop cannot demonstrate full completion. The native
trace verified the expected fragment from expand on local review one and
GitLab review two. DLP withheld output in each budget-limited run.
In GitLab review one, the model supplied a 141-character document locator
where search had returned 142. No returned locator matched. The session
rejected open before HTTP. A local open showed the same short length
without a retained comparison. On GitLab review two, search preceded
resolve with a different name. The correct resolve, search, open and
expand then succeeded. Preserve failed attempts in gateway accounting
even after a later success. Never repair guessed locators.

On the compact enriched pair, OCR assigned all three files to one group
on each push. Every run completed the mandatory summary and one resolve,
search, open and expand against the real service. The returned fragment
matched and there were no tool failures. Both jobs timed out at the
provider before publication (seven and eight main requests, 70,315 and
81,376 tokens, 369 seconds for the pair). Neither produced a final
gateway receipt or signed history. The second job had no parent proof
and never entered the experimental selector. These calls demonstrate
retrieval only. Increasing the total budget cannot resolve a per-request
timeout or split a native group.

The owner ended live inference for this session after the compact pair.
For a future authorized live comparison set a total review budget of at
least 512,000 tokens per run. Keep product defaults and completion limits
separate. Check actual native groups before attributing any savings.
The unrun two-file control would change one reader's function body while
keeping an independent file stable. Count a skip only with a verified
original completion, distinct native groups, an authenticated parent and
evidence that OCR received only the intended fresh assignment.

Keep the enriched dispatch gate independent of MCP presence. A previous
singleton may be regrouped and assignments do not restrict discovery.
The repository reference scan also rejects even one unreadable input.
At `44d3ebfa` the Toolkit checkout alone has 29 files over its 64,000-byte
per-blob bound. These small fixtures do not establish savings on that tree.
Do not treat the number of main requests as a price or a model-quality
measurement.

### Diagram requests and history

The [local transitions](../../tests/diagrams/test_local_reuse.py) use four
separate groups, no Analysis and real native diagram submission. Only
`OCR_REVIEW_DIAGRAM_MODE=local` enables generation in this client. Repeating
it on the same head assigns only the owner and any external caller. With no external MCP
the next file-only run on the same head carries three proven groups and
reviews the owner. With a gateway it also reviews the tool caller. The
new diagram citing a previously independent omitted file blocks delivery
and leaves the previous group baseline intact. After a separate full pass,
both modes review the owner, the edited file and that target. The fourth
file retains its original completion. Dropping group proof alone used to
leave a second route through the bare file cache. Check the actual OCR
requests as well as cache membership. Mermaid appears only on generation
rounds.

Before the fix, the [GitLab matrix](../../tests/diagrams/test_gitlab_reuse.py)
lost the artifact on the default diagram job even without submission.
The next file-only push received a 404 and reviewed both groups. The updated
control confirms that generation can narrow even without submission.
Verify the actual overview and tool configuration first. Remove only the
verified diagram guidance from comparison. Leave the entire owner's group
out of independent proof even when the owner never submits.

The matrix checks all nine combinations of context off, metadata and
enriched with diagrams off, on and collapsed. The original metadata
control ran full. The updated metadata control now verifies a signed
clean-file inventory in all three diagram modes. Changing a label
between review and post invalidates partial credit and blocks approval.
Protected enriched jobs can sign history. With context off, the final
job verifies every signed link during review and publication. Only the owner's
file went back to OCR for owner-only citations. When the diagram also
cited an unchanged target, both returned to OCR and the third, unrelated
file was skipped. The partial result kept the current approval blocked.
A wrong-group submission still delivered the current diagram
but prevented reuse on the next push. A 17-file control produced two
native groups and withheld the whole multi-file owner group. The peer
checked Mermaid, collapsed presentation and approval independently.

With HTTPS MCP and context off, the owner and the documentation reader
returned to OCR while the third group was skipped. With protected enriched
context, MCP and a diagram, the original 3,000-character bootstrap clipped
the CI hint from all three model requests. The artifact had no eligible
groups. Prioritizing the hint within the same character and byte bounds
restored it on all requests and qualified the independent group. Both
jobs signed history. Other overview text still differed after clipping,
so the two scopes correctly differ. No enriched dispatch permission follows.

### Diagram owner and finding targets

The [combined control](../../tests/diagrams/test_enriched_handoff.py) uses the
same four protected heads for every comparison, each in a fresh detached
checkout. Run it with `OCR_FEDERATION_QUALIFY_BINARY` set to the qualified
OCR executable. Use only loopback services. Native OCR 1.15.3 receives
scripted replies and runs with filtering off. GitLab API traffic goes
to the test forge. The external tool is a synthetic HTTPS service, separate
from the live Docctx pilot. Each successful job runs through `post`.
The experimental selection changes only test code. It preserves the
original diagram owner and checks the signed origin of every omitted
group against the previous job. The diagram is regenerated on each head,
including the switch from expanded to collapsed display.

The batch changes from 202 to 303, 404 and 505 while the other three
files stay fixed after the first push. Two packets of 202 units fit
404 but cannot fit 505. Check the finding against the actual inline
discussion on the unchanged capacity file. The fourth group is unrelated.
The controls compare two distinct uses of a path. OCR can read an omitted
file and its patch, then emit a valid diagram citing it. The native
assignment still excludes that file as a finding target.

Before the corrections, on `a93bcf47`, the unique two-line anchor
caused Toolkit to reject the outside finding
before publication. The test makes an explicit full recovery on that
same head. With the shorter repeated line, the full review posts on
`src/packet.py` line 2. A narrowed review requests that same path and
text, but OCR returns `comment_refiled` and the test forge receives the
finding on `src/library.py` line 5. The warning prevents history export.
That alone cannot prevent an incorrect discussion. Blocking a rerouted
finding on a partial job would still leave silent misses undetected.

| Four heads, including any explicit retry | Main | Grouping | Request bytes | Last discussion |
| --- | ---: | ---: | ---: | --- |
| Full, unique anchor | 57 | 4 | 2,490,430 | Capacity line 1 |
| Full, repeated anchor | 57 | 4 | 2,490,410 | Capacity line 2 |
| Follow prior rows, unique anchor, recover in full | 60 | 2 | 2,658,941 | Capacity line 1 |
| Follow prior rows, repeated anchor | 45 | 1 | 1,998,842 | Wrong file |
| Read only the native inventory | 38 | 1 | 1,603,504 | Missing |
| Keep all previously cited groups fresh | 51 | 1 | 2,242,292 | Capacity line 1 |
| External threshold, full | 55 | 4 | 2,310,080 | Capacity line 1 |
| External threshold, previous citations and native inventory only | 40 | 1 | 1,658,348 | Missing |
| External threshold, follow prior rows and reopen the rejected target | 57 | 1 | 2,433,235 | Capacity line 1 |

These are request body sizes at the scripted inference endpoint, including
grouping and both attempts when retried. They exclude response bodies,
headers, GitLab requests and the tool server. Do not infer price, token
usage or latency from them. The original 38 jobs cover nine comparisons on the
same four commits and two explicit recoveries.

The corrected control covers 41 jobs. The repeated anchor now fails
before publication and history export. A tenth arm adds three jobs. Its
first citation of an omitted file on push three stops the narrowed run,
even without a finding. Verify the raw relocation warning before DLP and
authenticate that check on the current handoff. Recheck older partial
results with filtered warnings at post. No automatic second inference.

The citation veto derives paths only from the current admitted diagram.
It removes credit from entire cited groups before signing. It stores no
diagram text in history. This kept the capacity target available and
preserved the unrelated group's original proof through three pushes.
It saved nine of 61 requests and about 10% of request bytes in that case.

The counterexample obtains a fixed rule from the HTTPS tool on every
job. Check capacity only above 500 units. No previous diagram needs the
capacity file. Both full and reduced controls consult the same tool and
look only in the native changed-file list. At 505 the reduced list hides
the target. A current diagram, a signed inventory and no warning can
coexist with a missing finding. The earlier controls alone would not have
exposed this failure.

When the reviewer also inspects `prior_work`, the target becomes readable.
On rejection the test uses only the requested path to veto a skip on the
next attempt. It repeats selection and group closure at the same head.
The new job reviews three groups and retains the unrelated fourth group
with its original proof. No rejected result is posted or promoted.
The 58 requests sent 5.3% more body bytes than the 59 full-review requests. A silent
miss gives no such recovery signal. There is no automatic retry in Toolkit.

**Decision.** Preserve the inventory and keep enriched omission disabled.
A diagram citation is a reason to do more work. Its absence cannot justify
a skip. The next comparison needs the full native file list visible to
fresh groups independently of which groups receive work. It must also
allow an affected group to reenter review before a comment is reassigned
or published. Existing `--exclude` changes the list and the set of valid
targets together. Do not proceed to model spending without both properties
and the [runtime controls](#execution-inputs-and-the-review-boundary).

**Native continuation control.** With OCR 1.15.3 and scripted loopback
responses, one of four files completed before interruption. On the same
head, genuine `--resume` assigned the remaining three and kept the
completed file in `other_changed_files`. The manifest still selected
four with one reused. Changing one line of a pending file on the next
head and using the original session failed with `reviewed input changed`
before any model request. Do not edit the native session or treat a
same-head continuation as a cross-push assignment interface.

### OCR 1.15.4 ownership and cross-push dispatch

[PR #2468](https://github.com/alibaba/open-code-review/pull/2468) shipped in
[v1.15.4](https://github.com/alibaba/open-code-review/releases/tag/v1.15.4)
at `9339d320`. The initial candidate was subsequently
[qualified](#ocr-1154-release-qualification). The preceding 41-job measurements belong
to the older binary. Repeat the full control as well as the partial arms
before comparing recall, because ownership also changes full review.

Two local Go probes on the tag used fixed tool calls and no provider.
Seven upstream grouping and comment tests passed alongside them.

1. Reuse the two diffs in `internal/agent/grouping_resolve_test.go`,
   `TestReadOnlyContextRendering`. Keep both in the agent, pass both
   then only the consumer to `groupDiffs` with no grouping client.
   The one-target consumer listed the service both times. Its related
   patch appeared only with both inputs. In `internal/agent/agent.go`,
   coverage and `buildChangeFilesExceptGroup` see the original inventory.
   Grouping sees the remainder after `applyResume`. The related context
   in `grouping_context.go` is optional, limited to two related files,
   800 tokens and 10% of the prompt limit. It can disappear under pressure.
2. Use `WithReviewTargets` and `RunMainTask` with a scripted
   `code_comment` followed by `task_done`. Give library and packet the same
   anchor. With only library assigned, an explicit packet finding returned
   one tool failure, zero warnings, zero saved findings and a successful
   task. A mixed submission saved only the library finding and emitted
   `comment_outside_group` without identifying packet. Assigning packet
   saved the finding correctly. See `internal/reviewtask/tools.go`.
   Relocation within a multi-file group remains possible. Toolkit marks a
   failed comment call as unverified, which cannot recover the other leaf.

**Smallest useful native experiment.** Preserve ordinary Rules and the
existing same-input resume check. Build and budget the current partition
over the entire selected inventory before deciding which groups run.
Expose a private, versioned plan with an immutable range and item IDs,
final group membership after splitting, rendered related inputs and
omissions. Bind execution to that plan without a second grouping decision.
Keep grouping requests visible in cost totals. A changed partition,
related input or incomplete proof returns the affected whole groups to
review. Preserve an explicit inventory of other changed files for fresh
groups. Never turn Rules exclusions into targets.

Toolkit validates the signed previous job, current enriched inputs,
gateway and dependency evidence on a clean runner. Pass only provisional
deferrals for current groups to OCR. No dependency on an earlier native
session, credentials file or shared disk. Distinguish deferred work from
completed, resumed and excluded items. A stable path or group ID alone
cannot earn completion. Keep the diagram owner active.

Before discarding a cross-group finding, resolve a unique selected target
to its owner. Send a bounded private referral to that owner, including
when the owner finished earlier. Preserve attribution and DLP, never
publish the referring group's finding directly. Return structured target
IDs for both failed and mixed batches. Distinguish invalid paths from
valid deferred targets. Converge under one time and spend budget with
deduplication. Unresolved referrals, cycles or exhausted budgets leave
coverage incomplete and prevent approval and new reuse credit. Do not
silently issue another paid review. Verify both group execution orders.

This only repairs observed impact. For the push-four threshold, a reviewer
can omit the relationship altogether. Compare the full assignment with
the deferred one using identical visible inputs, a real owner discussion,
unchanged unrelated proof and actual request counts. If the owner never
sees a relevant change and no independently verified dependency covers
it, keep the full selection. Absence of a referral is insufficient.

### Serial ownership prototype on 1.15.4

Local experiment only, based on OCR `9339d320` and Toolkit `c5035e46`.
The ignored directory `.quality-logs/ocr-1154-lab/` holds both patches,
reproduction instructions and the 20 job measurements on this machine.
The test uses candidate binary hashes, test-only capability mapping,
the new grouping prompt suffix and an experimental selector. No change
to the qualified release, default selector or installed CLI.

Replay the late dependency sequence from
`tests/diagrams/test_enriched_handoff.py` with batches 202, 303, 404,
505 and two packets of 202. Each job has a new detached Git store,
home and caches. The test process and loopback services persist.
Two HTTPS documentation calls per job include a threshold above 500.
Check enriched CI and MR context, current Mermaid output (on, on,
spoiler, spoiler), signed parent and retained records, and GitLab
discussion readback. The scripted source group discovers the defect
on push four. The owner rereads all three files and checks the arithmetic.

| Four jobs | Fresh groups | Requests including grouping | Request bytes | Seconds | Correct discussions |
|---|---|---:|---:|---:|---:|
| Stock full | 4/4/4/4 | 59 | 2,309,318 | 16.159 | 0 |
| Prototype full | 4/4/4/4 | 63 | 2,480,363 | 17.195 | 1 |
| Prototype reuse | 4/2/2/3 | 53 | 2,074,521 | 17.842 | 1 |
| Prototype full, short anchor | 4/4/4/4 | 63 | 2,480,203 | 16.582 | 1 |
| Prototype reuse, short anchor | 4/2/2/3 | 53 | 2,074,361 | 18.014 | 1 |

Stock rejected the foreign comment despite completing the job. The
prototype grouped all four files once per head, verified provisional
deferrals against whole groups, and kept all four visible. A private
referral activated packet in the same job. Ticker kept its original
signed record. Both assignment modes delivered packet line 1 or line 2
for the repeated short anchor. Only the prototype pair isolates reuse.
Loopback timings show no speedup. Request bytes cannot establish token
cost, model recall or hosted runner latency.

The prototype compares range, paths and membership with a private plan
hash and checks native item fingerprints in Toolkit. It uses serial
singletons, no filter, no resume and one claim per target. Related
context keeps a group active. An already started owner, duplicate or
unconfirmed claim fails the prototype instead of scheduling another
pass. A Go test also rejects an unrelated comment as confirmation.
The fixture exercises a referral, not discovery when the source stays
silent. A new diagram citation alone still trips the publication guard.

### Completed owners and silent dependencies

The follow-up patches and measurements are in the local ignored
`.quality-logs/ocr-1154-lab/ownership/` directory. Use these instead of
the first patches. Same heads, enriched context, diagram modes, HTTPS
documentation calls and disposable checkout boundaries as above.
The first prototype with reversed ordering stopped on push four with
`unresolved or cyclic referral`. Without a referral or diagram citation,
it signed a miss even though the source read packet.

The second prototype waits until the serial queue drains to record
completion once. A late claim reopens its finished owner once under
the same budget. Confirmation must come after the original pass.
An explicit file_read or file_read_diff target wakes its deferred group
even without a claim. This only handles the observed literal paths.
Go controls reject stale confirmation and duplicate scheduling.

| Four jobs per arm | Requests full / reuse | Seconds full / reuse | Correct discussions full / reuse |
|---|---:|---:|---:|
| Packet forced active before display | 65 / 59 | 16.883 / 18.232 | 1 / 1 |
| Packet read without referral or citation | 62 / 52 | 17.580 / 18.337 | 1 / 1 |
| No read, referral or citation | 60 / 44 | 17.010 / 17.447 | 1 / 0 |

All 28 jobs in the second matrix signed history, including a normal
forward referral regression (53 requests, one correct discussion).
Full controls used the ordinary diagram veto with --reuse requested.
The reverse control kept packet active deliberately. On push four
packet ran twice but only one discussion appeared on packet line 1.
Ticker kept its original signed record across the partial runs.

In both quiet scenarios the script independently gives packet a deeper
check on push four if scheduled. This models variation in review depth.
It reads three actual file values and checks the inequality. The blind
partial arm never ran packet and signed a false negative. This is a
counterexample to a guarantee, not a measured model miss rate.
The negative test passes when it reproduces the loss. Neither the MAC
nor the absence of observed edges proves independence. Keep full
selection when no independent evidence justifies a skip.

### Independent impact with stock OCR

The local `.quality-logs/ocr-1154-lab/stock-impact/` patch adds only
Toolkit tests. It uses unmodified OCR 1.15.4 built from `9339d320`,
the existing second preview, `--exclude` and `prior_work`. Only the test
enables experimental selection and supplies candidate capabilities.
Keep the qualification issue separate. The previous native patch is
unnecessary for these pre-dispatch vetoes and unsuitable for submission.

The candidates come from the existing selector. Both additional checks
operate on bounded immutable text without parsing a programming language.
They can only reduce the skip set. One compares line additions and
removals against the MR base. The other follows whole words from files
already requiring review to filename stems, including transitive matches.
On the original four heads, `packet_count` in display identifies packet.
The veto fires on push two. The existing partial-origin restriction
keeps packet active on pushes three and four. Ticker retains its signed
origin. The deeper owner check is scripted as in the silent control.

| Same four pushes | Requests | Request bytes | Seconds | Correct discussions |
|---|---:|---:|---:|---:|
| Blind full | 60 | 2,318,691 | 18.612 | 1 |
| Blind experimental skips | 41 | 1,658,140 | 20.201 | 0 |
| Blind with matching edits | 51 | 2,071,177 | 23.493 | 1 |
| Blind with words | 51 | 2,071,177 | 19.470 | 1 |
| Foreign claim full | 59 | 2,309,318 | 17.080 | 0 |
| Foreign claim with matching edits | 50 | 2,061,770 | 19.424 | 0 |

These are 24 synthetic disposable jobs with enriched, diagrams, two
HTTPS documentation calls per job and signed history. Three of the
nine saved requests came from changed native grouping behavior. The
background supplement restores names and statistics, not native
membership or authority to comment. A foreign claim failed in both
arms despite packet being active. Do not equate this with the native
reopening experiment or infer model price or speed from local fixtures.

Twelve additional jobs moved matching edits to ticker and changed packet
capacity to 203. Full and words delivered the same packet discussion
(60 and 51 requests). Matching edits returned ticker and missed packet
(47). A separate unit counterexample with an unrelated filename defeats
both signals. Neither proves safe omission. Keep production gates closed.
Upstream discussion should separate owner feedback from Toolkit's
selection policy. Preserve the existing ownership restriction.

### Opaque dependencies through unchanged files

The local `.quality-logs/ocr-1154-lab/opaque/` patch adds three test
files to c5035e46. Stock OCR 1.15.4 only. The earlier native and adapter
experiments were removed from the disposable source trees. Their patches
remain separate. No runtime, qualification or production gate changed.

48 disposable synthetic jobs used enriched, signed history, diagrams
and HTTPS MCP. The original full control comes from the previous table.
Other variants repeat the same batch sequence with opaque path and symbol
names, capacity 203 and a matching-edit decoy. Each full/partial pair
uses identical heads. The owner independently checks three actual values
on push four when scheduled. Review depth is scripted.

| Four jobs | Full requests | Graph only | Graph with signed read check | Correct discussions with check |
|---|---:|---:|---:|---:|
| Original four SHAs | 60 | 60 | 60 | 1 |
| Two unchanged intermediaries | 60 | 51 | 51 | 1 |
| Opaque without intermediaries | 60 | 60 | 60 | 1 |
| Stray link to the decoy | 60 | 47 (miss) | 60 | 1 |

With intermediaries the ordinary experimental skip arm missed at 41
requests. The checked variant used 2,059,757 request bytes and 19.522 s
versus 2,307,793 and 18.532 s full. Three saved requests were grouping.
On push two the veto kept the capacity owner in review. Partial-origin
restrictions kept it active thereafter. Only the unrelated group retained
its signed origin. No inference speed or monetary saving was measured.

Follow shared identifiers via non-MR blobs on the parent and current
trees. Require the graph to explain prior readers of changed paths or
withdraw deferrals. The ordinary scope collector drops the diagram
owner's reads along with eligibility. The test rechecks positive reads
against Git and records them before signing without granting eligibility.
The test forge could not verify automatic approval on a preliminary
full fallback. Final full controls keep it off and partial controls check
ineligibility.

This only adds vetoes. A graph may cover the known readers and still
miss a runtime binding. Eight unit checks include that counterexample.
The probe also falls back on large or unsupported trees. Do not treat
matching the observed graph as proof of independence.

### Runtime impact from CI test coverage

The bounded opaque graph and signed diagram-owner reads now live in
Toolkit. The owner remains ineligible. Only verified current-head reads
of other selected files contribute keyed tags, within the remaining Git
verification budget. The graph can withdraw tentative skips only inside
the qualification gate. Stock OCR is unchanged. The linked control still
used 51 requests with one correct discussion and no CI artifact requests.

The local `.quality-logs/ocr-1154-lab/runtime-ci/` patch and results
keep CI collection experimental. Stock 1.15.4, disposable jobs, enriched,
signed histories, diagram on/on/spoiler/spoiler and two HTTPS MCP calls
per job. Only the test enables dispatch. The silent changed group never
reports the link. The scripted capacity reviewer checks actual values
when scheduled. Count discussions at the right file and line.

| Four pushes | Peer requests | Request bytes | Seconds | Correct discussions |
|---|---:|---:|---:|---:|
| Original full, final repeat | 60 | 2,318,691 | 17.027 | 1 |
| Original per-test, final repeat | 51 | 2,071,177 | 18.690 | 1 |
| Opaque without intermediaries, full | 60 | 2,307,793 | 17.227 | 1 |
| Opaque without intermediaries, per-test | 51 | 2,059,757 | 20.290 | 1 |
| Original aggregate | 60 | 2,318,691 | 18.137 | 1 |
| Original missing artifact | 60 | 2,318,691 | 18.161 | 1 |
| Original signed wrong SHA | 60 | 2,318,691 | 17.701 | 1 |
| Original split tests only on push four | 54 | 2,153,591 | 18.567 | 1 |
| Original split tests throughout | 41 | 1,658,140 | 19.185 | 0 |

Two successful smoke tests executed generated sources identical to the
fixture heads. Measured per-test coverage joined batch, count and
capacity while leaving ticker independent. Combining parent and head
sets to a fixed point kept the old link on push four when capacity moved
to the ticker test. Splitting them throughout produced the same green
job and file union but lost the only finding. Neither signature nor
complete file coverage establishes that the relevant interaction ran.

Existing CI status and path scopes cannot recover these sets. A trusted
producer would need to capture test contexts and normalize paths outside
the review job. The synthetic producer signs project, pipeline, job, SHA
and test sets with a separate key. The consumer uses six artifact GETs
and twelve listing GETs across three transitions under a shared deadline
per transition. Timings exclude coverage production. Three of the nine
saved requests are grouping. No LLM cost or hosted performance measured.
Keep CI evidence as a reason to expand review only. No product artifact
downloads or new configuration.

### Runtime interactions across CI operations

The old split tests exchanged no data. Their traces cannot reveal the
missing link. The isolated control keeps all four groups. For the other
controls only the trusted CI harness changes. On the same four heads
24459c38, 2315b593, 77a58ed3, e368eed9 a local socket carries the actual
batch and packet count. The receiver reads its limit and returns the
remaining margin. The sender propagates a W3C traceparent and the
receiver extracts it with the OpenTelemetry API. Coverage contexts
measure which files ran inside each operation. Grouping by the two
test sides instead still produces the original split coverage sets.

The private `.quality-logs/ocr-1154-lab/interactions/` experiment binds
these observations to the signed CI fixture. A two-level consumer
matches parent and child IDs within each trace and joins the measured
paths across both revisions. It uses no payload, outcome, language,
extension or expected route. It replaces the broad coverage sets for
this comparison. Unioning both granularities would connect all files.
The same independent review peer and GitLab position checks apply.

| Original four jobs | Peer requests | Request bytes | Seconds | Correct discussions |
|---|---:|---:|---:|---:|
| Full | 60 | 2,318,691 | 15.654 | 1 |
| Split coverage from the same operations | 41 | 1,658,140 | 17.001 | 0 |
| Transaction with capacity | 51 | 2,071,177 | 19.992 | 1 |
| Transaction with ticker instead | 47 | 1,900,510 | 16.931 | 0 |
| Switch to ticker on head four | 54 | 2,153,591 | 16.675 | 1 |
| No interaction | 60 | 2,318,691 | 15.751 | 1 |
| Unknown parent | 60 | 2,318,691 | 15.798 | 1 |
| Missing receiver attribution | 60 | 2,318,691 | 15.874 | 1 |

The opaque four-head control without intermediaries also retained the
correct discussion. It used 51 requests, 2,059,757 bytes and 17.302 s
versus 60 requests, 2,307,793 bytes and 15.554 s full. All 40 jobs
used stock OCR 1.15.4, scripted responses and disposable runner fixtures.

Routing only to ticker leaves the capacity contract unexercised even
though all four files ran. A valid trace follows that alternate route
and misses the finding. When only the last push switches routes, the
parent still brings capacity back into review. A trace can expand the
reviewed set but cannot justify dropping unobserved work. Current
GitLab outcome records contain configured path prefixes and status.
They provide neither transaction identity nor file attribution. The
fixture requires instrumentation and a trusted producer outside the
review job. Trace production is excluded from wall time. Six downloads
plus twelve listing requests remain separate from peer traffic.

### Unexecuted routes and signed history

The official Darwin 1.15.4 release ran 40 disposable jobs with no CI
instrumentation or application execution. Same original and opaque
heads as the CI controls, enriched, signed history, diagrams, external
HTTPS MCP and a scripted peer. No extra CI artifact downloads. See
`.quality-logs/ocr-1154-lab/unseen/` for the patch and measurements.
Dispatch remains experimental. Full and partial arms independently
check the overflow and delivered position when the owner is scheduled.

| Four jobs | Peer requests | Correct discussions |
|---|---:|---:|
| Original full | 60 | 1 |
| Signed readers plus filename references | 51 | 1 |
| Force full after two partial jobs | 50 | 1 |
| Force full after one partial job | 46 | 0 |
| Opaque full or filename fallback | 60 | 1 |
| Opaque full with one extra read | 61 | 1 |
| First diagram task also reads capacity | 52 | 1 |
| First diagram task reads the decoy instead | 48 | 0 |

Start from changed paths and authenticated prior readers. Follow name
tokens in both snapshots to additional groups. The original owner
contains packet_count. Without a further match the opaque arm reviews
everything. For the joint-read experiment the first diagram task alone
reads a second file. The selector checks co-reads in the authenticated
chain before returning whole groups to review. Reading the right file
keeps it active even without an explicit claim. The scripted extra read
is conditional evidence. Reading the decoy loses the finding despite
valid signatures. The two-job expiry only succeeds because a full job
lands on the fourth push. A shorter interval misses. No static match,
joint read or expiry proves an unobserved route absent. Keep these
signals as vetoes only. Preserve the full selection on uncertainty.

### OCR 1.15.4 release qualification

The owner selected 1.15.4 for Toolkit 0.20.1 under [#495](https://github.com/xeonvs/open-code-review-toolkit/issues/495).
The [Linux artifact](https://github.com/xeonvs/open-code-review-toolkit/actions/runs/52272656489)
at 27654063 compares 1.15.3 directly with 1.15.4. The adjacent change
moves final group resolution into OCR and changes the grouping request
suffix. The probe accepts both exact instructions and still checks the
inventory separately from change evidence. Comment argument recovery
and relocation with an empty input path do not authorize a new target.
Keep location and publication checks. No registration upgrade inferred.

The previous local stock build reported vcs.modified=true. Treat its
earlier results as exploratory. The native prototype was removed from
the source tree. Rebuilding the clean tag produced vcs.modified=false.
Use the official verified release at 9339d320 for new checks. Linux
amd64 and installed Darwin arm64 both confirmed file-read diagnostics,
Git-ignore preview omissions, three recovered files and 15 reused files
of 17. Local preflight accepted 1.15.4. Keep the 1.15.0 minimum. Update
the paired GitLab example with the 0.20.1 wheel at release preparation.
The installed registry repeated 12 jobs without a candidate override.
The original full and static arms reproduced 60 and 51 requests and
the opaque joint-read arm reproduced 52. All three kept the discussion.
The focused suite passed 553 tests. Seven Linux-only provider cases
skipped on macOS and passed in the 27-test offline Linux amd64 run.

### Review of the signed inventory implementation

The prior local registration metadata changed during preparation.
Re-establishing the baseline on `f1f010b1` with the original profile
reviewed 18 files, using 693,584 tokens in 91.0 native seconds. For both
runs use the installed Toolkit in the same detached checkout, native
ChatGPT, `gpt-6.2-sol`, and
`ocr-ci local range 2702ff19 HEAD --reuse -- --max-tokens-budget 0`.
The preview and review on `cf7f50df` agreed on 37 original exclusions,
19 fresh files and 13 verified skips. All 19 completed in 154.8 native
seconds using 2,298,738 tokens including 1,921,699 cached input tokens.
No findings carried. The report remains partial. There was no matching
cold run on this head. Neither run measures GitLab enrichment.

Review returned eight findings. Seven warranted local changes.

- Pass the shared deadline through the experimental chain. Normalize the
  wait timeout after Git closes both pipes so unrelated candidates survive
  a single import timeout while the overall deadline still applies.
- Reject redirects during bounded write reconciliation. Apply the remaining
  budget inside chunk framing and trailers. Check the real TLS controls
  in `test_gitlab_history_http.py`. Keep the outer CI timeout.
- Validate continuation signals on both discussion reads, following only
  sequential pages on the original endpoint. Preserve earlier totals.
  Missing, conflicting or policy-truncated evidence cannot authorize reuse.
- Verify the exact confirmed deletion of our own same-head, same-version
  standalone summary and every surviving thread. Both direct and draft
  reruns keep history. The draft control also preserves the open root.
- Separate verified and lost group history in both reporting languages.
  Check mixed exclusions against the full reason breakdown. Legacy file
  counts remain exact. The history statement identifies the subset of
  user exclusions when original user exclusions are present too.

The proposed Analysis exception does not apply. `review_runner.py`
requires Analysis off before preparing history. `post --include-analysis`
alone cannot create an authorized Analysis payload. Keep unrelated new
notes outside the accepted publication changes.

After the corrections, the focused suite with OCR 1.15.3 passed 980
tests without skips. The default `scripts/quality.sh check` passed 9,369
tests and 366 subtests with 249 skips and 90.71% coverage. The suites
overlap. The tree secret scan and plan check passed. The open issues
remained #491–493 and the latest stable OCR was still 1.15.3. No live
GitLab writes or representative provider comparison were performed.

### Signed history across eight pushes

Run `tests/test_gitlab_history_chain.py` with `OCR_FEDERATION_QUALIFY_BINARY`
pointing to the qualified OCR executable. The same test exercises direct
and draft posting. With OCR 1.15.3 each simulated detached job used a
separate worktree, the real review and post CLI, protected enriched inputs,
native previews, completions and traces. One HTTPS peer served GitLab
listings, writes and parent-job artifacts. A scripted model compared the
two counters after reading the producer and its diff. The test harness
alone supplied explicit exclusions, restored preview rows and signed the
experimental inventory. Normal enriched dispatch still reviews all files
selected by OCR. The installed history reader rejects the test MAC domain.

| Push | Change | Fresh groups / total | Observed outcome |
| --- | --- | --- | --- |
| 1 | Python count 3, C# count 2 | 3 / 3 | One native comment, one open inline root and one signed full origin. |
| 2, 3 | Two consecutive F# edits | 1 / 3 each | The unchanged Python finding kept its original group, run and discussion. No duplicate or automatic approval. |
| 4 | C# count becomes 3 | 2 / 3 | Both the producer and its unchanged Python reader ran. Neither review found the mismatch. The original root stayed open. The F# origin came from a partial job in this experimental arm only. |
| 5 | F# edit after losing the artifact from push 2 | 3 / 3 | The missing intermediate proof invalidated the entire chain. A new baseline preserved the visible thread without inventing its provenance. |
| 6 | Another F# edit | 2 / 3 | The unlinked Python root kept its group fresh. C# was reused. |
| 7 | Add a shell script | 4 / 4 | A changed inventory forced a full refresh. |
| 8 | Edit the script | 2 / 4 | Fresh review covered the script and the unlinked Python group. |

Five same-head full controls per mode dispatched 45 requests with
1,401,551 request-body bytes. The paired experimental jobs sent 22
requests with 682,918 bytes. The two unrelated edits each went from
nine requests to two. No scripted finding was lost when including the
verified open root. The full and narrowed arms agreed on the fresh patch
and tools, but differed in the other-file block. The comparison includes
review CLI time, excluding checkout, posting and separate fault injection.
Full versus narrowed took about 12.2 versus 14.2 seconds in direct mode and
12.1 versus 14.1 seconds in draft mode. Loopback replies have negligible
inference time. These measurements establish lower request traffic only.
Each paired sequence also downloaded 16 artifacts across pre-dispatch and
pre-post verification. Each edge needs a commit, pipeline and job lookup.

The test checks the actual admitted intent, human discussion, two named
current-pipeline passes and the omission of precisely the verified earlier
summaries. The CI completion times differ. Each timestamp must be fresh.
Only groups with no context list/get requests or executions use the
comparison that omits those dates. The exact ordered raw discussions must
match both acquisition reads. The test checks each published body and
position through both listings, then keys the result against the job,
group and finding. Edited text, a reply, resolution, removal, stale position,
changed receipt, altered origin, replacement and erasure all failed their
respective checks. The local harness injects faults at the check itself.
It does not demonstrate a live posting race or production recovery after
a failed partial dispatch.

The production change tightens the existing one-hop check. Before the
fix, a contradictory API parent and a valid signed artifact for a
grandparent or one side of a merge both let the selector omit a file.
Both regressions now keep full review. Each edge must agree with local Git
and its own child pipeline ceiling. The ordinary ancestry check used by
other workflows still accepts more distant ancestors.

This sequence has singleton native groups and a separate unit test for
whole groups, transitive reads and cycles. It cannot prove equivalent
prompts, implicit independence or safety of a fresh partial origin.
This experiment stopped at four edges. The [later comparison](#ten-pushes)
uses a shared deadline and aggregate inventory budget instead.

The final focused run with OCR 1.15.3 passed 370 tests without skips.
The separate default `scripts/quality.sh check` passed 9,259 tests with
239 skips and 91.10% coverage. The native run and default suite overlap.
The tree secret scan and plan lifecycle check also passed.

### Mixed-language push controls

Before runtime recording, the protected GitLab CLI for #492 with
`enriched --reuse` and OCR 1.15.3
used loopback GitLab and model responses. Each job stopped history lookup
at `profile`, completed every selected file and produced no inventory.
The last column compares whole groups with the same completed items,
native hunk and other-file blocks and observed head reads. Keep the
original baseline until none survive, then start with the new full run.
This is an offline comparison of full runs. No skip was authorized.

| Push | Files reviewed | Unchanged completions vs parent | Matching groups from baseline |
| --- | ---: | ---: | --- |
| Initial | 3 | — | F#, Python, C# |
| Edit F# | 3 | 2 | C# |
| Edit Python | 3 | 2 | C# |
| Add shell script | 4 | 3 | None. Refresh baseline. |
| Edit shell script | 4 | 3 | F#, Python, C# |

The Python group's verified F# read changed from 2 to 3. Adding a script
changed every older group's other-file list. Editing it without changing
line counts preserved those lists. OCR formed singletons without a grouping
request on the three-file heads. Only the four-file heads used the
scripted grouping response. No absence of an observed read proves semantic
independence.

The paired test held the original C# completion in memory through F# and
Python edits. Both supplemented runs checked the immutable
item and fingerprint against that origin and confirmed the second preview.
On the Python head the full review found a mismatch between counters 3
and 2. A plain C# exclusion removed its row from the Python group's prompt.
The scripted reviewer missed the mismatch with the same Python patch and
tool definitions. Including the omitted row from the full native preview
in the test background restored both the exact diff and head read replies
and the finding on Python. The result still reported partial coverage.
These are explicit test exclusions. No authenticated forwarding, natural
model behavior, savings or general finding parity was established.

The focused GitLab, context, native and posting checks passed 318 tests
without skips on macOS with `OCR_FEDERATION_QUALIFY_BINARY` set to the
qualified OCR 1.15.3 binary. The open issues were still #491–493 and
the latest upstream release was still v1.15.3. Production dispatch and
the published draft remained unchanged.

### One-file addition controls

#### Four pushes with diagrams and external MCP

An isolated Toolkit prototype on `f5256c28` used unmodified OCR 1.15.5.
The selector at that revision requested full review on additions. Both local
range and protected GitLab enriched lost all reuse on the mixed addition
before the experiment. A new path changed the preview, the partition and
the evidence summary even when all prior files kept their roles.

For comparison only, remove the new path's file and category records
from the shared evidence counts and compare the earlier preview against
the original members. Keep the actual review inputs intact. Check the
added paths against Git and OCR selection, walk links in both directions
through unchanged files and remove later additions when reconstructing
earlier trees. On an addition only consider clean singleton completions
without previous reads or searches. Recheck the narrowed preview.

Each row ran for local range, GitLab metadata and GitLab enriched.
Counts are OCR groups dispatched
on pushes 1–4, including the first baseline. The GitLab peer used new
runner directories and verified signed origins. All clients generated
diagrams and made one external HTTPS MCP tool call per review.

| Addition | Full | Prototype | Groups saved per client |
| --- | --- | --- | ---: |
| Independent file alone on push 2 | 9/10/10/10 | 9/8/8/8 | 6 of 39 |
| Same file with edits on push 2 | 9/10/10/10 | 9/8/8/8 | 6 of 39 |
| Reference to stock feed on push 4 with an independent calendar | 10/10/10/11 | 10/7/7/10 | 7 of 41 |

Both stock groups returned on the linked addition. The calendar retained
its first origin. All nine pairs matched the scripted findings at each
push, including both final GitLab positions on the current head. The
stock reference tests assignment. Neither final finding tests a defect
caused by that reference. These counts do not measure model quality,
latency or spend.

In the separate seven-case CSV control below, reopening the prior search
group matched every full result at 3–4 requests versus 11–12. Repeat the
runtime case with the first consumer completing after summary alone.
The original fingerprints still match. No prior read, search or visible
link recalls it. Omitting all three old groups misses the scripted finding
on the old consumer. The full peer sees the new path in other changed
files and reads it. Its finding assumes the invocation passing the
consumer as the second argument. Running that invocation confirms the
wrong column, while the same tree also permits an unrelated invocation.
This is a counterexample to selection parity even with clean singletons.

#### A silent consumer on push four

The four-push variant replaces the calendar file in the third row with a
reader. Its original review used only the evidence summary. On push 4
a new script pipes a table to a program supplied in
its second argument. Run the synthetic script with the reader and then
with the interpreter version option. The former prints 3 instead of 5.
The latter never opens the reader. Both commands use identical blobs.
Only the fixture executes these fixed commands. Toolkit runs no project
code to determine impact.

The scripted reviewer checks the reader's own diff and, when the new
script is visible, reads it before reporting a conditional finding on
line 2. The peer has the same response rule in both arms. Two unrelated
defects stay in the comparison.
The diagram and external documentation request remain active. Identical
words in a separate driver initially brought back the reader before
push 4. The isolated fixture removes that accidental overlap and verifies
that all three independent groups really carry on pushes 2 and 3.

With only prior reads and path links, the external argument case missed
one of three findings. An unchanged launcher naming both paths allowed
the graph to recall the reader. For a disconnected addition, the next
experiment also reopened old files lacking an outside reference shared
with another selected file. This recovered the missing finding in all
three modes while retaining the two stock groups. A plain index listing
the reader and stock file tricked the same rule into skipping the reader.
An apparent relationship with an existing group does not exclude a new
caller.

The stricter probe also required names from each referenced file's
contents, excluding words in the paths. The plain list then stopped
qualifying the reader. A catalog of both filenames and their symbols
restored the miss. The following comparisons used the same four pushes
in local range, protected metadata and protected enriched. The last row
is a deliberate negative control. A passing test reproduces the loss.

| Selection experiment | Groups over four pushes | Final findings |
| --- | --- | --- |
| Full review | 10/10/10/11 | 3 |
| Visible unchanged launcher | 10/7/7/9 | 3 |
| No launcher, reopen groups without a shared reference | 10/7/7/9 | 3 |
| Plain file list, also require content names | 10/7/7/9 | 3 |
| File list with matching symbols, same stricter check | 10/7/7/8 | 2 |

Use the links to request more work. Neither variant supplies a reliable
reason to skip a group when the set of paths grows. At that stage the selector
retained full review for additions. No additional CI input or language
registry was used.

#### When the same catalog actually routes the call

The [catalog control](../../tests/test_gitlab_history_impact.py) keeps the
Git objects and file reads fixed. In one invocation the first entry selects
the reader. In another the caller always selects the backup. Reversing the
entries in memory changes the first result from 3 to 5 and leaves the
second at 5. The extra information is how the caller uses the catalog.
It cannot be recovered from membership, read sets or spelling alone.

The four-push experiment used stock OCR 1.15.5 with diagrams and a
loopback HTTPS MCP call in local range, metadata and enriched. The
fixture ran the new script with a literal path and then with a path
read from the same catalog. Both printed 3. Only the latter command
depended on the catalog. The scripted reviewer still used the consumer
diff and the new table to report a conditional concern. The parity check
required all three findings in both arms, regardless of selection.

| How the prototype selected old work | Fresh groups on pushes 1–4 | Final findings |
| --- | --- | --- |
| Full review | 10/10/10/11 | 3 |
| Match names at both MR base and head, reader name introduced in MR | 10/7/7/9 | 3 |
| Ignore catalogs for skip credit, compare each candidate's own call and assignment names, original catalog | 10/7/7/9 | 3 |
| Same comparison, reader name already present at base | 10/7/7/9 | 3 |
| Same comparison, field index changes with stable names | 10/7/7/8 | 2 |

The earlier base-and-head rule also missed the pre-existing name in
local and metadata. Enriched stopped during process cleanup in that
control, so it supplied no finding comparison. The replacement ran all
nine pairs. In the last row the old reader selects field 2 and the new
one selects field 0. Unused padding functions also change their return
values to preserve grouping. Running the same new script against the two fixture
versions printed 5 and 3 respectively. All three partial results omitted
the line 2 reader finding. Both GitLab peers published only two notes.
An unchanged set of names cannot establish unchanged behavior. Keep the
existing full selection on additions. These observations measure
selection and delivery with scripted responses, not live inference.

#### Reading the new file before the publication pass

The stable-name field-index case above was repeated with stock OCR 1.15.5
in local range, protected metadata and protected enriched. Each arm ran
four pushes. GitLab used disposable runners. The experiment inserted a
private review of just the addition on push four with reuse off. The
fixture inspected native head reads before cleanup, then removed candidates
from the ordinary reuse proposal before its second preview. Only the final
pass submitted the diagram, called the loopback HTTPS tool and supplied
results for posting. The probe had both tools available. It left GitLab
notes unchanged and produced no GitLab history artifact. The new file was
reviewed twice. There was no merging of independently generated reports.

| Selection on push four | Groups on pushes 1–4 including probe | Gateway requests on push four / total | Final findings |
| --- | --- | --- | --- |
| Full reference | 10/10/10/11 | 40 / 142 | 3 |
| Search for the delimiter, read its consumer | 10/7/7/(1+9) | 40 / 130 | 3 |
| No read, fall back to full | 10/7/7/(1+11) | 42 / 132 | 3 |
| Read catalog and unrelated entry, reopen direct reads only | 10/7/7/(1+9) | 38 / 128 | 2 |
| Same reads, follow outgoing references transitively | 10/7/7/(1+10) | 42 / 132 | 3 |

The negative control stopped before GitLab posting because the test knew
the expected findings. A real job lacks that oracle. Following outgoing
references from the read catalog recovered the consumer and retained the
warehouse group. All successful comparisons checked comment paths and
content, current GitLab line 2 and head, and the saved history. The search
and choice of catalog entry were scripted. The native tool results and
selection were observed. A different unrelated read with no path to the
consumer can still conceal it.

| Request body bytes over four pushes | Full | Consumer read | Catalog expansion |
| --- | ---: | ---: | ---: |
| Local | 5,406,384 | 4,897,020 | 4,974,626 |
| Metadata | 5,515,825 | 4,997,596 | 5,076,711 |
| Enriched | 5,649,685 | 5,119,816 | 5,200,871 |

These are synthetic gateway measurements including the probe. They give
no token or billing estimate. The savings come mainly from pushes two
and three. Use reads to demand more work only. This experiment supplies
no general skip proof for additions and does not change production policy.

#### Returning deferred groups after the main dispatch

The same four pushes and stable-name case ran on stock OCR 1.15.5.
Both arms now perform the catalog and unrelated entry reads in the
new file's own review. This adds two requests to the earlier full
reference. No preliminary review is needed. The experiment used two
native sessions within the fourth job. It did not extend a running
native queue or edit a checkpoint.

| Arm | Groups per push | Requests per push | Findings on push four |
| --- | --- | --- | --- |
| Full | 10/10/10/11 | 34/34/34/42 | 3 |
| Main dispatch alone | 10/7/7/8 | 34/28/28/34 | 2 |
| Main and supplement | 10/7/7/(8+2) | 34/28/28/(34+6) | 3 |

After native completion and before trace cleanup, the harness collected
successful head reads from the group containing the addition. It followed
outgoing references from those files in the immutable tree and intersected
the result with the deferred paths. Two singleton groups returned, the
consumer and the unrelated entry. The warehouse remained deferred. The
new file was assigned once. Its later read by the consumer was necessary.
The main dispatch generated the diagram and made the single external
HTTPS MCP call. The supplement had both tools available.

The supplement received omitted rows from the main full preview through
Toolkit's existing `prior_work`. The scripted reviewer looked in both
that list and `other_changed_files`. Repeating only the supplement
without those rows found nothing in all three modes. That independent
control is excluded from the counts. Combined comments matched the full
paths, text, start and end lines and code excerpts in memory.

| Four-push request body bytes | Full (144 requests) | With supplement (130 requests) |
| --- | ---: | ---: |
| Local | 5,466,407 | 4,922,586 |
| Metadata | 5,577,546 | 5,023,162 |
| Enriched | 5,713,346 | 5,145,382 |

The default local CLI already saved the first batch. The follow-up
intercepted that save in the fixture and verified `not_saved`.
GitLab verified the original handoff and rejected appending the extra
comment under its existing signature. No combined fourth-push result
was posted or persisted. A delivery implementation must reconcile both
sessions' coverage, findings, diagram, tool receipts and history before
signing or saving once. The test establishes selection on this fixture
only. Silent readers, live model behavior and combined delivery remain
unproven.

#### One delivery for two native sessions

A follow-up isolated prototype repeated the preceding four-push comparison
with OCR 1.15.5 and scripted peers. It kept the same group, request and
request-byte counts in all three modes. The new file had one assignment.
The supplement ran in a separate disposable checkout of the exact head.
Reentering the original checkout returned busy (75). Both locks stayed
in force. The main diagram and one HTTPS documentation call survived.

The coordinator required separate complete native manifests, agreement
on the range, disjoint assignments and an exact match between reopened
paths and supplemental completions. It retained the second result in a
private envelope. The first attempt to post all comments against only
the original manifest failed coverage verification. The successful run
revalidated each partition separately and reconciled the aggregate before
delivery. The three paths, line ranges, code anchors and messages matched
full review. The fourth push used 40 scripted requests versus 42 in full,
with 29 tool calls across both sessions.

- Local range emitted one console review and one user-facing Markdown
  report. The initial invalidation wrote an empty signed file index.
  One final authenticated index retained the independent warehouse origin.
  The private cache was saved once and reread with the supplemental run
  ID for the returned consumer. Its scope was ineligible for future reuse.
- Metadata and enriched each produced one current-revision summary, three
  positioned findings on line 2 and one signed inventory after posting.
  Removing a finding from the signed result failed before any note or
  artifact write. The ordinary partial-review warning and disabled
  automatic approval remained visible. The previous discussions were
  distinguished from the current summary by head and diff version.

This was a test harness with internal hooks and synthetic data. No shipping
selector changed. The experiment did not establish fifth-push renewal,
crash recovery across both sessions, concurrent target changes, arbitrary
group layouts or a safe way to infer missing reads. Aggregate counts do
not combine elapsed time or establish provider cost. Keep each session's
native evidence separate when interpreting the combined presentation.

#### Later pushes and recovery after combined delivery

Stock OCR 1.15.5, diagrams, one external HTTPS MCP call per successful
review and scripted peers. The same eight revisions ran with full review
and the isolated prototype in local range, metadata and enriched.
Push five edited the member supply. Push six fixed the field index.
Push seven restored the defect and edited supply. Push eight edited
supply again. All modes produced these counts.

| Measurement | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full groups | 10 | 10 | 10 | 11 | 11 | 11 | 11 | 11 | 85 |
| Prototype groups | 10 | 7 | 7 | 10 | 10 | 11 | 11 | 9 | 75 |
| Full requests | 34 | 34 | 34 | 42 | 42 | 41 | 42 | 42 | 311 |
| Prototype requests | 34 | 28 | 28 | 40 | 40 | 41 | 42 | 38 | 291 |
| Findings in each report | 0 | 0 | 0 | 3 | 3 | 2 | 3 | 3 | 14 |

Text, paths, line ranges and anchors matched for every report. Warehouse
was retained on push five. Both stock files were retained on push eight.
GitLab projected the three existing roots to each new head. The fixed
finding disappeared from the sixth report while its original discussion
stayed open in both arms. Restoring it did not create a duplicate.

The fault controls forked at push four. Each recovery was an explicit
new invocation. Interruptions were injected Python exceptions at known
boundaries. They do not model a power loss or a killed runner.

- After supplemental completion and before merging, no combined result
  or completed history escaped. Local retry reviewed 11 groups. Both
  disposable GitLab retries reviewed 10 including the supplement.
- After delivery but before the private cache or GitLab inventory write,
  local retry reviewed 11 groups. The signed local file index and the
  separate cache are distinct writes. Metadata retried 10 groups.
  Enriched detected the posted discussions and reviewed all 11. Both
  GitLab retries kept the three original discussion IDs.
- Switching the head during the supplemental read prevented posting.
  Editing only the description initially produced four writes despite
  a nonzero exit and no history export. The prototype now refuses the
  combined handoff before publication if its current history inputs
  cannot be verified. Both modes then made zero writes and exported
  no artifact in either drift case. The next push reviewed all 11 groups.

#### Integration decision for new files

The same scripted reviewer can read only the unrelated stock entry
after a search. The full arm still assigns the reader that inspects the
new table. These selection controls stop before posting and use the full
findings as an independent comparison. Every mode reproduced the same
push-four results.

| Selection | Groups | Requests | Findings |
| --- | ---: | ---: | ---: |
| Full | 11 | 42 | 3 |
| Direct reads after searching for the stock symbol | 9 | 36 | 2 |
| Include broad search hits and outgoing links | 11 | 42 | 3 |
| Narrow search to the declaration | 9 | 36 | 2 |
| Follow reverse links as well | 11 | 42 | 3 |
| Same narrow search and reverse links without the catalog | 10 | 38 | 2 |

Without the catalog, the caller still accepts the consumer path as a
runtime argument. Running it with that consumer produced 3. The trace
only identified the unrelated target. A successful read does not prove
that all other deferred groups are independent. That result postponed integration until a selector
could retain the third finding and save independent work. The combined posting guard remains
part of the local experiment.

#### Narrow search without a catalog

The narrow search read only the stock declaration. Three separate
experiments repeated the [eight pushes](#later-pushes-and-recovery-after-combined-delivery)
in local range, GitLab metadata and enriched with stock OCR 1.15.5,
diagrams, HTTPS MCP and a scripted reviewer. Each had its own full arm.

| Input | Additional reason to review the reader | Push four groups / findings |
| --- | --- | --- |
| Literal separator | Repeated punctuation between fields in the addition also appears as a delimited value in the reader | 10 / 3 |
| Computed separator | No other file mentions the reader | 10 / 3 |
| Computed separator and one prose mention | Its connected component contains no other deferred path | 10 / 3 |
| Full review | All groups assigned | 11 / 3 |

These selectors use text and repository links without language or filename
lists. The main session reviewed eight groups including the new caller.
The supplement reviewed the stock hit and the reader. Warehouse retained
its original result. In every sequence, 75 groups and 291 scripted requests
replaced 85 and 311. The saving on push four alone was one group and two
requests. All 14 finding occurrences matched by path, range, anchor and
text, including removal and recurrence. GitLab discussion positions and
resolution state matched. Requests are not measurements of inference cost.

The reviewer uses a scripted rule for the reader. Separately, running the
synthetic caller with the base reader and then the readers from pushes
four through eight printed 5, 3, 3, 5, 3, 3. Only this fixture executes
code. Selection never executes repository files.

Selector-only controls replayed the narrow hit. A sentence mentioning
the reader defeats the incoming-mention test. Mentioning the reader and
warehouse in the same sentence also defeats the component test without
changing runtime behavior. Returning all three deferred paths when none
is isolated recovered the reader in that control, losing the saving.
This fallback was not tested through delivery. Injecting an unrelated
singleton candidate masked the ambiguity again. Use these signals to request extra work
only. This prototype did not change production selection.

#### Two names in prose and independent groups

The next experiment relaxed the blanket rerun on additions. It retained
the ordinary signed selection and reopened outgoing dependencies of the
observed read. For each deferred MR change it also looked for an unchanged
file mentioning both the path and a separate identifier from that change.
Without that evidence it requested fresh work. The selector used the same
text rules across paths. No extension list or documentation exemption was
used. The computed separator remained hidden.

Each row covers eight pushes **per client**. Local range, GitLab metadata
and enriched produced identical counts with diagrams and HTTPS MCP.
Each arm used stock OCR 1.15.5 and scripted replies.

| Fixture | Groups full / reuse | Requests full / reuse | Matched finding occurrences |
| --- | ---: | ---: | ---: |
| Two file names in one sentence | 85 / 75 | 311 / 291 | 14 / 14 |
| Also change a separate metric with its own unchanged route | 93 / 78 | 327 / 297 | 14 / 14 |
| Also mention the reader variable, using the stronger rule below | 93 / 78 | 327 / 297 | 14 / 14 |

The metric was an actual MR group, unlike the earlier injected unchanged
candidate. On push four the main session handled eight groups. The second
handled the stock hit and the reader. Both warehouse and metric retained
their origins. Full review assigned twelve groups. Pushes six and seven
still reviewed all groups. Report locations, anchors, text and GitLab
discussion states agreed across the sequence.

A selector-only control lost the reader when prose named its variable.
The stronger rule required each source used as evidence to name a separate
identifier for every candidate it referenced. That corrected the one-symbol
case. A second selector control naming both identifiers still lost the
reader. Neither negative control ran publication. A lexical association
cannot establish exclusive use. Treat this policy as best effort only.
Keep signature validation, current MR checks, publication filtering and
group completion intact. No production default changed.

#### Single-pass selection for added files

The [working CLI regression](../../tests/test_reuse_upgrade.py) uses the
same computed separator, two names and one symbol in prose, a separate
metric and a narrow search. The earlier local selector dispatched all
13 files on push four. The new selector assigns work before dispatch,
without a supplemental OCR session. It retains the stock result even
though the new caller later reads the stock declaration. This explains
the difference from the two-session experiment on pushes four and five.

Stock OCR 1.15.5 ran local range and disposable GitLab runners with context
off, metadata and enriched. Each arm generated diagrams and called a
loopback HTTPS MCP server. The first implementation dispatched 76 groups
and 293 requests per mode. It repeated every group when the reader's
index changed on pushes six and seven. The current comparison follows.

| Measurement | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full groups | 11 | 11 | 11 | 12 | 12 | 12 | 12 | 12 | 93 |
| Reuse groups in each mode | 11 | 7 | 7 | 9 | 9 | 6 | 9 | 9 | 67 |
| Full scripted requests | 36 | 36 | 36 | 44 | 44 | 43 | 44 | 44 | 327 |
| Reuse requests in each mode | 36 | 28 | 28 | 38 | 38 | 31 | 38 | 38 | 275 |
| Finding occurrences in each arm | 0 | 0 | 0 | 3 | 3 | 2 | 3 | 3 | 14 |

The scripted responses agree on paths, text, anchors, ranges and GitLab
discussion positions and resolution state. The signed history retained
three original singletons on push four. Executing only the fixed synthetic
reader and caller confirmed the defect, correction and recurrence.
[Selector controls](../../tests/test_gitlab_history_impact.py) retain
the known false association when prose names both symbols. This is an
accepted limitation of the opt-in estimate. These results measure assignment
and delivery, not model quality, latency or billing.

#### Fixing and restoring a reader with an open thread

Push six changes the index from zero to two. Push seven restores zero
and edits the member supply. The old module comparison rejected both
edits as shared declarations. The bounded dependency scan now handles
same-type literal changes in simple top-level assignments when targets,
operators, call structure and imports stay stable. It rechecks potential
readers of the assigned names. Previously, one sentence naming
the reader and warehouse brought both warehouse and stock back through
the unchanged inventory route. Local ran 74 groups in total and metadata
and context off each ran 71.

The path and token scans now discount the warehouse name alone. The
sentence also mentions the reader's assigned name, so that link stays.
The selector checks an unchanged, unreferenced single sentence outside
the selection with separated, unambiguous filenames. A second shared
term in any checked revision preserves the corresponding link. The
[controls](../../tests/test_gitlab_history_impact.py) cover extensionless
files, non-English prose, executable routes, ambiguous names, opaque
terms, historical references and exhausted token budgets. The change
does not qualify an addition or override a recorded read. Sentence-like
runtime data remains indistinguishable from prose in general.

All four modes kept the independent metric, warehouse and stock on both
pushes. Initially only context off and metadata also retained the member,
price and week suppliers on push six.

#### Direction of an individual read

After the prose correction, enriched still dispatched eleven groups on
each of pushes six and seven (74 groups and 289 requests overall).
The open thread on the edited reader triggered a check that excluded
every file read by any group. This excluded stock and the inventory
route linked it to warehouse. Removing just that veto fixed push six.
Push seven also changed a separate supplier with a known reader. This
activated traversal of both components, following the first reader back
through the caller to stock and forcing full review.

The [selector tests](../../tests/test_gitlab_history.py) check both
directions. A changed supplier still reaches all downstream readers.
The traversal can stop in the reverse direction at a clean standalone
input after checking each signed edge. Joint reads, diffs, findings,
diagram owners and multi-file readers retain their veto. Membership
changes require reconstructing the first group in each historical
selection. Later checks still revisit changed historical inputs and
repository links. A read records review activity and cannot establish
the direction of an arbitrary runtime dependency.

The [eight-push test](../../tests/test_reuse_upgrade.py) verifies the
signed caller's read and fresh job on pushes four through eight. The
metric, warehouse and stock retain the first job as their origin.
The direction fix brought enriched down to nine groups on pushes six
and seven, matching local before the renewal correction below.
All modes ran nine groups on push eight.
The sixth report dropped the corrected finding while the original GitLab
thread stayed open. Its recurrence on push seven did not duplicate the
thread. All three positions matched the full arm.

#### Counting changes from the last completed review

Push six changes only the reader. Each of the three suppliers completed a
clean independent review on push five. Local had rejected their scopes
when their content first changed because the prior file keys no longer
matched. A verified fresh completion can now renew a clean singleton with
changed content. An unchanged file with a conflicting origin, an unfinished
edit or a missing prior scope still fails the [renewal check](../../tests/test_local_reuse_session.py).

Enriched had applied changes from before the latest completion to these
suppliers. Even after separating the origins, feeding every dispatched
file into dependency analysis reopened the week supplier. The selector
now distinguishes assignment from actual changes. It checks both snapshots
since the immediate parent's fresh completion and retains the signed chain
checks for carried results. The two sets share snapshot reads and source
analysis. An incomplete snapshot blocks reuse. The [origin tests](../../tests/test_gitlab_history_opaque.py)
cover an old link, a link in either current comparison input and failed reads.

All four clients now use the same expected set on every push. The sixth
push ran six groups and kept six. Local and enriched verified three origins
from push one and three from push five. Push seven edits the member supplier
again and reopens its chain. Each client ran nine groups. No extension
list, OCR change or extra provider request was needed.

#### Independent names in unchanged references

The [candidate subset regression](../../tests/test_gitlab_history_impact.py)
checks the whole set of selected paths cited by a source before intersecting
it with eligible candidates. Removing a candidate must not turn a partial
reference into evidence for another file. Path components, normalized
filename aliases and names shared between those targets cannot establish
independent references. Prose containing distinct matching names for both
targets remains indistinguishable from some real consumers.

#### Addition after file-only skips

The local [mixed-file regression](../../tests/test_local_reuse_files.py) changes
line counts, reviews a different file, repeats the same head and merges a
new file. The signed file selection advances on partial work while the
last group baseline can stay older. Comparing their preview digests
directly caused `reuse_preview` and four fresh files. Compare the projected
selection against the matching file snapshot instead. Only the new file
needs review in this fixture. The three skips keep three distinct origins
and cannot supply findings.

The [nine-push comparison](../../tests/test_reuse_upgrade.py) adds a caller
alongside edits on push four and an isolated assignment on push nine.
Without diagrams and external MCP, a first attempt based only on unchanged
file identities and lexical impact missed the reader on push four. Keep
the independent reference check for mixed changes. The exception for
simple assignments requires every previous file to pass. It cannot
establish that a value has no effect at runtime.

With stock OCR 1.15.5 and scripted responses, local range and each GitLab
mode (off, metadata, enriched) produced the following counts per client.
These are dispatch counts, not measured inference costs.

| Diagram and external MCP | Groups, full → reuse | Requests, full → reuse | Finding occurrences, full → reuse |
| --- | ---: | ---: | ---: |
| Both disabled | 106 → 74 | 355 → 291 | 17 → 17 |
| Both enabled | 106 → 77 | 373 → 315 | 17 → 17 |

On push nine each client dispatched 10 of 13 groups and retained all
three findings. The comparisons check locations, anchors and text as well
as active GitLab discussions. They do not measure model recall.

#### Initial enriched controls

[The native experiment](../../tests/test_gitlab_history_additions.py) adds
one shell file at the same path to a three-file MR. Each run uses the
protected enriched CLI with OCR 1.15.3, a loopback GitLab peer, scripted
model replies, concurrency one and filtering off. The experimental
selection uses test exclusions and restored rows from the full preview.
It verifies original completion fingerprints and the second preview.
The selector uses observed searches, path matches and verified group
reads. Language syntax appears only in the synthetic example and peer.
Compare each child against its own full run. Each pair starts after
the initial three-file review.

| New input | Full requests | Selective requests | Finding on the old consumer |
| --- | ---: | ---: | --- |
| Unrelated script | 11 | 2 | Neither run reported a finding. |
| Exact consumer path | 12 | 4 | A prior empty search gained a hit. Both runs reported the same finding. |
| Glob | 12 | 4 up front or 7 with retry | A path hint or a current read brought the consumer back. Without either signal the finding was lost. |
| Same glob split by empty quotes | 12 | 2 | Full review reported the finding. Selective review missed it. |

The fixed shell and Python fixture ran independently. All three linked
forms printed ID 3 in place of amount 5. The shell resolves both glob
spellings to the same file. The simple scan and scripted discovery missed
the split spelling. Hardcoding another syntax would leave the underlying
uncertainty. Keep this failure as a control for any proposed selector.

The peer counted every inference POST and its body size, including
grouping. A replay of the wildcard case sent about 183 kB over two
dispatches versus 122 kB with early selection and 309 kB for the full
run. The two-request miss also reduced traffic. This rules out using
request count or bytes alone as a success criterion. Require matching
findings, lower measured spend and shorter end-to-end time, including
searches, context reads, posting and retries. The synthetic peer cannot
measure normal inference latency, billed tokens or actual savings.

### Impact checks before dispatch

The test now reads the immutable added and candidate blobs in a bounded
batch. It separately compares words in the new text with old content and
old filenames, expanding a hit to the original group. It supplies no
language metadata to either comparison. Only the test peer knows which
line to flag. The scan took 21–24 ms for four small files on this host,
excluding tree enumeration, replay and review. It made no model requests.

| Input | Observation with protected enriched context and a scripted peer |
| --- | --- |
| Split glob | The shared word `amount` and the filename fragment `py` each recalled the consumer. Its finding matched the full run at 4 requests / 121,596 body bytes versus 12 / 309,366. |
| Same glob, local renamed to `second_column` | Content overlap disappeared. Filename overlap recovered the target and the same finding at 4 versus 12 requests. |
| Unrelated script printing `amount` | The content hit added a needless review, raising the count from 2 to 3. |
| Same renamed consumer, caller passes the path in `$2` | Neither comparison found the target. The two-request selection missed the full run's finding. Identical blobs permit an invocation that prints 3 and another that only prints the interpreter version. |

On actual Toolkit history the sole unchanged, finding-free four-file
group from the `2702ff19..6520bd38` price review would have reopened
in full. Compare just the added `tests/test_gitlab_enriched_history.py`
at `1096b7b7` with that group. All four members shared words with it
(82, 39, 86 and 175 respectively). Filename tokens also hit every
member. This isolated comparison measures breadth only. Other edits in
the range and the validity of cross-run reuse are outside that check.

A separate blind classification used the three prior paths and five
alternative scripts in a single prompt, without old contents, answers or
tools. It named the consumer for both globs, left the runtime target
unresolved and selected neither unrelated script. It also marked both
glob invocations uncertain. This shows the value of a positive hint.
It supplies no negative guarantee or measured OCR call cost.

### Local cost comparison

Five independent `ocr-ci local range` calls used the split-glob fixture,
OCR 1.15.3 and native ChatGPT with `gpt-6.2-sol`. Use low review effort,
concurrency one, filtering and diagrams off, and a 150,000-token primary
limit. The MR range starts at the fixture baseline. Only the delta starts
at the immediate parent. The two narrowed MR runs used explicit exclusions.
All runs reported zero reuse. Shell `time` measured the whole CLI command,
including setup and delivery. These are local observations without
GitLab enrichment, cross-job history, posting or API billing.

| Review selection | Total tokens | Cached input included | Wall seconds | Delivered result |
| --- | ---: | ---: | ---: | --- |
| Parent, three files | 86,334 | 53,552 | 33.30 | Three singleton groups. The consumer already had findings, including incomplete CSV handling. |
| Full child, four files | 52,777 | 36,270 | 20.61 | One group. Wrong column on the old consumer, missing assertion on the caller and incomplete CSV handling. |
| Child, new caller and old consumer | 36,958 | 25,607 | 22.57 | One group. Same wrong-column anchor and missing assertion. The incomplete CSV finding did not recur. |
| Delta with explicit Analysis | 72,591 | 40,093 | 35.20 | The primary review described the wrong value on the new caller only. Analysis recognized the target and declared partial completion. |
| Child, consumer alone | 42,330 | 31,659 | 17.59 | Both consumer findings, including the correct wrong-column anchor. |

The delta used 27,839 primary tokens plus 44,752 for Analysis, exceeding
the separate soft limit of 40,000. Adding the measured primary and
consumer costs gives 70,169 tokens before Analysis, or 114,921 with it.
These sums model a retry. The commands did not transfer state. Only the
joint selection delivered both linked findings below the full token
count. It left 15,819 tokens for any further check and missed the
incomplete CSV finding. It saved no wall time in this sample. Compare
cached input, uncached input and output separately for any billed provider.
Grouping and findings can vary between runs. The parent already required
revisiting the consumer, so the clean-parent discovery evidence comes
from the scripted peer. Do not clear an old discussion when a later
review omits it.

The seven native addition cases and the paired discovery control passed,
including the expected misses. No production authorization or dispatch changed.

### One compact request on a large enriched MR

On 2026-12-27 the local GitLab fixture combined protected policy, the
`src`, `scripts` and `tests` changes from `76b29b2..8e1107b` and the
split-glob CSV example from `test_gitlab_history_additions.py`. The
parent included the consumer. Only the caller was added on the next push. OCR 1.15.3
selected 25 of 41 child files (+243/−70 of +537/−84). Its default path
rules excluded 16. Both arms used the same base and child. No live
forge, posting, billing or change to production selection was involved.

The GitLab review entry point used `enriched`, low effort, one worker,
filtering on, diagrams off and offline Gemma 4 26B A4B Q8_0. The test
also copied the admitted title, description, labels, branch, discussion
and two CI outcomes into the initial request of **every** group. Traces
verified this, with background length advisories. This does not establish
independent MCP retrieval by the model. The same projection matched across
pushes after checking the respective source identities.

The parent completed 14 + 7 + 3 disjoint files across three attempts.
Only whole completed groups supplied origins. All eight groups had
comments (18 total). The original control counted each as potentially
open and required all eight again. With that rule the
available saving here is zero. Keep the history even when work is required.

One schema-constrained request used the new blob, old group IDs and paths
and admitted MR context. Its answer was frozen before the full child review.
It took 826 input and 176 output tokens, 5.01 seconds or 5.13 including
input checks. It named the consumer's group, one unrelated group and two
more uncertain groups. The diagnostic arm tested those four groups plus
the new file, bypassing the finding constraint **only in the fixture**.
It rechecked the 12 omitted identities against preview and supplied their
paths and counts in prior work. Native reuse remained zero.

| Child work | Uncached input | Cached input | Output | Total tokens | Wall seconds | Admitted comments |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Selected 13, accepted attempt plus decision | 172,943 | 355,204 | 7,430 | 535,577 | 744.11 | 10 |
| Selected 13, both attempts plus one decision | 307,710 | 1,537,417 | 14,934 | 1,860,061 | 1,470.36 | 10 |
| Full 25, including recovery | 183,672 | 671,664 | 10,222 | ≥865,558 | 1,352.21 | 22 |

The first selection was rejected by the manifest check after 11 of 13
completions. Its trace included a nonexistent comment path and 30 reads
of one range. The accepted selection and full run shared revised read
guidance and a 35-minute task timeout. Full review lost a response to a
480-second request timeout. Token counts exclude that unknown usage.
The next run completed just the four unfinished files. This is coverage
across two runs, with no single full-success result. Wall time sums
review CLI invocations including retries and the decision once. It excludes
parent setup, idle gaps and manual inspection.

For sensitivity only, removing the failed group's 83,676 recorded tokens
and approximately 532 seconds leaves 781,882 tokens and about 820 seconds
for full coverage. Against this estimate the accepted selection used
31.5% fewer tokens and about 9% less time but **2.8% more uncached input**.
The actual selected path with its rejection took 118 seconds longer.
This single sequential trial cannot predict a provider bill.

Ten full comments landed on the 12 omitted files. Inspection found no
additional confirmed in-contract defect among those comments. Both arms
flagged the legacy snapshot ID change, already raised on the parent.
Only the selected arm explained the first missing ID failure accurately.
Both read both CSV files and missed both linked defects. The smoke check
prints ID 3 instead of amount 5 and exits successfully. The recovery
review even paired those two files alone. Retain independent checks for
malformed coverage declarations and a positive revision tail with
incomplete versions. Neither arm diagnosed these archived regressions
accurately. Compare the old demo reader and both cases with the
[historical fixes](../../docs/engineering/execution_history/plans/2026-12-17-toolkit-0-18-2-mcp-publication-actions-history-and-ai-review-analytics.md#review-dispositions-for-76b29b28e1107b).
Agreement with a full reviewer alone cannot qualify this selector.

### Earlier resource checks

The 512-row GitLab dependency test used two immutable current batches
and one previous batch. All 511 unchanged synthetic candidates still
needed exact confirmation. Missing data, NUL, an oversized old blob or
an expired deadline retained full review. The focused run passed 261
tests with native OCR. A further 99 tests passed after adding limit and
diagnostic cases. Focused coverage with branches for `gitlab_history.py` was 95%.

**Planning baseline**

Offline probes used the 0.20.0 runtime with synthetic inputs. The local
test changes are outside this draft. The 15 new cases comprise seven
passing context and CI controls, six passing selection controls and two
failing price regressions. No new selector, live GitLab job or paid
inference was exercised during reassessment.

**After the replies**

- #493. With collection and catalog HTTP responses supplied by fixtures,
  the CLI updated real snapshots and rendered anonymous JSON and English
  HTML. Two reviews at 8 each became one priced review at 18 when only B
  refreshed. Expected total 26 with both priced. An empty catalog kept
  that loss. Reappearance at 18 each restored 36. Two local regressions
  fail at the expected cost assertion, unavailable instead of 8 for A
  alone and 18 instead of 26 for A+B. No fix is included.
- #491. The combined example policy parsed. With supplied GitLab pages,
  a current finding alone produced no remediation record. A stale position
  head alone made the source partial. A substantive reply produced one
  record, removed by resolution or an older head. A system reply could
  enter remediation while a standalone system event was omitted. A later
  same-SHA pass from another pipeline displaced a current failure in a
  complete two-check snapshot. Presence and success need an origin check.
- #491/#492. OCR 1.15.3 bundled three small Python files in one main request.
  The mixed TypeScript, SQL and Markdown workspace selected three files
  by default. With explicit Markdown inclusion the synthetic grouping peer
  supplied four singleton groups. Omitting two files combined the remaining
  pair and changed the comparison inventory. A separate range test with
  an exact second preview combined three after excluding one. These are
  dispatch observations, independent of GitLab eligibility and model quality.
- #492. The current helper rejected TypeScript signature and SQL edits.
  Adding a `cache` variable to an unrelated script linked it to `cache.md`.
  An illustrative two-file frequency cutoff caught the rare caller and
  missed it after unrelated mentions made the API common. The same
  one-argument call changed from 7 to an invalid numeric result. A SQLite
  column swap changed the value of `row[0]` with no shared identifier.
  The local regression compares 3 with 5 against the same TypeScript reader.
- #492. A bounded read refused an edited document over 64,000 bytes. With
  complete reads, a link beyond that limit kept its target fresh both
  when the link was introduced and when it was removed.
- #492. An immutable Git replay rejected a new hit after an empty search.
  The same old-side search, a search confined to unchanged files and a
  filename lookup still matched. On one plan-only diff six of ten synthetic
  literal queries lacked their first eight bytes in both changed blobs.
  All six matched full replay. For a minimal negative control, add a line
  containing `GitLab history` and search for `GitLab history absent`.
  The result stays empty but the prefix `GitLab h` prevents the shortcut.
  This small control tests the absence condition only, with no transfer
  of arguments, production protocol or savings claim.

**Earlier controls**

- #493. With collection and catalog stubbed, the real CLI update, snapshot
  readback and cost function lost A when only B was returned. For two input
  and three output tokens, A went from 8 to `rates_unavailable`, B refreshed
  to 18, and an outage kept both at 8 with the old date.
- #491. Across heads the record ID, shared digest and MCP get result changed.
  Normalized fields, head-normalized summary and bootstrap with the head and
  intent ID replaced matched. Editing the description changed the fields.
  The existing replay verifier accepted each head's own response and
  rejected both the prior ID on the new head and a mismatched reply.
- #491. With synthetic GitLab pages and the real v4 policy, double read,
  broker, store and MCP operations, the same general note kept its model
  text but changed handles and digests. A standalone summary and a system
  note each made generic coverage partial. A human reply changed both model
  input and the private list of values barred from publication. Repeated
  remediation replies changed actor pseudonyms. Exceeding the thread cap
  could displace a human note. Switching which of two CI checks failed
  preserved the aggregate hints while changing individual results.
- #492. On two synthetic commits, `_independent_paths` kept an unchanged
  `other.md` eligible after editing unlinked Markdown, Markdown with an
  in-diff link or a Python function body. An outside link was ambiguous.
  A TypeScript body edit and a YAML value change each failed the shared
  source check. With the unlinked edit, a separate unchanged 64,000-byte
  file passed and 64,001 bytes exceeded the read limit. These eight results
  precede native selection, trace and job checks.
  Including an outside leaf in the scan left the unrelated file
  eligible. A link back to that file, even through a removed link, kept it
  fresh. With a larger reader, a 64,001-byte document itself became eligible.
  A reference at its end changed the result. A separate complex text input
  hit a parser resource limit. Bound parsing before raising any size limit.
- #492. OCR 1.15.3 preview selected Python, TypeScript and YAML but excluded
  Markdown with both default and example rules. At 512 rows one exclusion
  prevented history preparation in `propose`. At 513 rows the parser refused
  the inventory. With explicit Markdown inclusion, a synthetic 512-row
  dependency scan returned 510 candidates in 21.61 seconds against a
  24-second deadline. Supplying the same analysis with batched immutable
  reads returned 510 in 0.26 seconds on this machine. The complete candidate
  list exceeded the argument budget. OCR and `History.confirm` agreed on
  464 exclusions and 48 fresh files for a 31,955-byte subset. This tests
  encoding and selection only. No parent eligibility or savings were assumed.
- The archived six-file GitLab experiment found 1 of 3 findings with
  unchanged-only selection, 2 with static checks and 3 with producer traces
  plus static checks. The measured difference applies to that fixture only.
- #492. All 44 focused baseline tests passed with OCR 1.15.3 and a synthetic
  peer for local dispatch. With 200 selected and 200 excluded files, the
  installed CLI reviewed 200, then zero, then one after edits to one file
  in each set. Successive local reviews kept distinct original run IDs.
  Installed wheel and rebuilt distribution tests retained independent files
  after a withheld finding. GitLab tests exercised parent authentication
  and loss of access during posting. Forwarding through a partial GitLab
  job remains unproven.
