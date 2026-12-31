# Optional change diagrams

A review can include one model-proposed summary of the changed behavior. The
model chooses a flowchart for conditions and branches, or a sequence diagram for
ordered interactions between components. Findings remain the primary review
signal. A diagram may omit routes and error handling; valid source locations do
not prove that the proposed behavior is correct.

Set `OCR_REVIEW_DIAGRAM_MODE` for both review and posting:

| Value | GitLab review | Standalone `local` or `review --local` |
| --- | --- | --- |
| `on` (unset default) | Request and show expanded | Do not request |
| `off` | Do not request or publish | Do not request |
| `spoiler` | Request and show collapsed | Do not request |
| `local` | Configuration error before acquisition | Request for private Markdown |

Keep `--reuse` enabled from the first pass. Set
`OCR_REVIEW_DIAGRAM_MODE=local` for private Markdown. In GitLab use
`on` (the default) or `spoiler`. Protected GitLab jobs can reuse eligible
work with context off, metadata or enriched context.

### Exact local repeats

Local range reviews with `--reuse` can restore a completed review
when the base, head, inputs and preview match. The private signed file
history can include the admitted diagram and a digest of the group baseline.
This includes admitted findings, even when the previous run reviewed only
the changed groups. Toolkit checks the source references and DLP again.
An idle external MCP gateway is compatible. An actual external call, dropped findings, warnings or
unverified dependencies prevent this shortcut. Older history or a snapshot
that does not fit the existing size bound falls back to normal selection.

### Regeneration

An [exact GitLab repeat](gitlab.md#repeating-a-review-on-the-same-sha)
keeps the existing report in place, including the diagram. The history
artifact contains no diagram text. Switching between `on` and `spoiler`
changes presentation and requires a new report.

When a review has fresh work, Toolkit requests a new diagram.
Toolkit selects the groups that need review first. The group containing
the lexically first remaining file generates the diagram for the current
range. Submitting a diagram alone does not force that group to run again.
Cited groups and groups with diagram reads still require fresh review.
In enriched GitLab jobs, editing the first file can leave unrelated
single-file groups reusable. Toolkit checks their recorded reads and
repository links across the signed history, including earlier revisions.

On a new push, Toolkit passes omitted paths, status and line counts to
fresh groups. It does not pass the previous diagram or resume the previous
conversation. If every local group could be skipped but the requested
diagram has no verified snapshot, one group runs to produce it.
A new citation of an omitted file stops delivery before publication.
Run a full review without `--reuse` to include that target.

Local reviews can carry whole independent clean groups. Context-off and metadata jobs carry clean singletons.
Enriched jobs also verify group dependencies across the signed chain.
Changes to the actual overview, including clipping with external MCP,
can require a full review. Hiding a diagram at posting time cannot
reduce work already assigned.

See [reuse across fixes and pushes](reuse.md) for combinations with
Analysis and external MCP.

Blank, differently cased and unknown values are configuration errors. Private
artifacts from a GitLab run retain that run's GitLab mode. Posting may suppress
an admitted diagram with `off`, or collapse an admitted `on` diagram with
`spoiler`; it cannot enable a diagram that review did not request.

For example, add `OCR_REVIEW_DIAGRAM_MODE=local` to the environment of the
[local review command](local.md). Its private Markdown contains a Mermaid fence.
GitLab uses the same admitted model with expanded or collapsed presentation.
Neither report appends a textual node, message or edge listing. Source references
remain in the typed candidate and GitLab receipt; an explicit private debug
bundle retains the submitted candidate in `diagram.json`.
The host Markdown viewer supplies its own viewing controls. Use browser zoom when a separate diagram toolbar is unavailable. No external rendering service is required.

The two summary forms look like these simplified examples:

```mermaid
flowchart LR
    n0{"Supported request?"}
    n1["Handle request"]
    n0 -->|"yes"| n1
```

```mermaid
sequenceDiagram
    participant p0 as API
    participant p1 as Service
    p0->>p1: Read request
    p1-->>p0: Return result
```

Production output also supplies mechanically checked paths and inclusive line
ranges at the effective immutable reviewed head. It never derives a diagram
from finding prose or runs a second review/model pass. The pure
`native_capabilities` owner records exact qualified OCR versions separately from
runtime support; an unqualified version reports `unsupported`.

The fixed internal `ocr_toolkit_review_diagram` MCP tool accepts typed data into
one private run collector. The model selects no output path, network destination
or publication action. Existing evidence/context tools keep their read-only
behavior. Raw Mermaid, HTML, directives and styling are not accepted; the
toolkit renders identifiers, arrows and labels deterministically.

The toolkit background explicitly requests output during native main review.
Its protected opening contains the required evidence call, one immutable-ref
block and review navigation. Each distinct SHA appears once in that block;
equal roles use `same commit as base`, `head` or `policy` without changing
their trust or authority. Diagram arguments use the base/head values from this
block. The diagram request follows the evidence overview at the end.
Clipping preserves both the required opening and this closing instruction, or
rejects an insufficient bound.
Only the group containing the case-sensitive lexically first fresh non-deleted
full path, including dotfiles, is asked to submit. Output is requested even when
that group has no findings; pending output must be submitted before `task_done`.
This selects an output executor, not the diagram's source scope: it
must inspect the global inventory and relevant immutable cross-group diffs with
the existing native reader. Other groups keep their independent finding reviews.
The diagram describes one coherent changed flow; it does not assert complete
repository coverage. Insufficient source context or an unavailable output tool
leaves the optional output absent without changing the review outcome.

When output is enabled, the mandatory evidence summary also exposes a closed
`diagram_output.state`: `pending`, `retryable-invalid`, `received`,
`omitted-invalid` or `unavailable`.
Fresh review rounds can check that state before submitting. It contains no
candidate text or source references, makes no admission/publication claim, and
does not consume a submission. An optional status-read fault leaves mandatory
evidence usable. Unexpected submissions still face the same conflict and budget
rules; the collector never picks a winner among competing candidates.
`received` confirms collection, before source and DLP admission. Invalid attempts
return a closed error code, canonical field/index pointer, static explanation,
allowed values, remaining submissions and `retryable`. The model may correct
the canonical payload within the existing budgets; guessed aliases are rejected.
Feedback never echoes rejected labels, unknown keys or exception text. Private
storage/run faults are unavailable output, not model-correctable validation.

Limits apply to the whole candidate:

- Flowchart: at most 12 nodes and 16 edges. The toolkit automatically selects
  `LR` or `TB` using graph topology and displayed label/condition widths. It
  prefers `LR` when the estimated width fits an ordinary report viewport;
  otherwise it chooses the narrower estimate. Cycles and Unicode labels are
  included. This is a deterministic readability estimate, not a provider-font
  guarantee or another model request. Sequence diagrams retain their standard
  time ordering.
- Sequence: at most eight participants, 16 messages across **all** branches,
  four two-way `alt` fragments and nesting depth two.
- Candidate: 16 KiB; each label/condition is one line, at most 80 code points and
  320 UTF-8 bytes; each source-bearing element has one or two references.
- Run collector: at most eight submissions and 128 KiB of original wire input.
  Every attempt counts. Invalid attempts can be corrected and do not discard a
  previously valid candidate. Identical normalized valid repeats are idempotent.
  Different valid candidates or exhausted budgets terminally omit the diagram;
  fragments are never merged and arrival order does not select a winner.

The runner snapshots the candidate before cleanup, then checks the final native
range identity, endpoints, IDs, nesting, budgets, source paths/lines and whole
original text through DLP. A sensitive condition is never redacted into a
different route: the entire optional diagram is omitted. Publication rechecks
the immutable source references and DLP; a GitLab note budget also omits the
whole diagram rather than cutting its conditions.

Source-reference validation streams the complete immutable regular blob and
retains only its byte count and validated UTF-8/LF line metadata. It permits
5,000,000 bytes per source and 32,000,000 bytes across distinct objects in one
30-second validation session. NUL or invalid UTF-8 anywhere in the blob rejects
the reference, including after the requested line. Aliases share validated
object metadata. These limits are independent of the 256,000-byte evidence and
code-proof reader limit; diagram support does not grant larger evidence reads.

Technical details record `disabled`, `not-applicable`, `unsupported`, `generated`,
`not-generated` or `omitted-invalid`. An omitted-invalid entry also shows its
closed reason, such as `budget`, `reference` or `unavailable`, without source or
exception text. No candidate, MCP output failure, unsafe
collector, source-read failure, cleanup failure or rendering error changes
findings, native coverage, review outcome or approval eligibility. A bounded
warning may be logged. Mandatory evidence/range failures retain their normal
gates. A malformed persisted result/receipt is still rejected atomically;
optional-channel recovery does not make hostile handoffs valid.
