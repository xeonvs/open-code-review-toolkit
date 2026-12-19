# Private offline DLP audits

`ocr-ci dlp-audit` is a local diagnostic tool for testing production DLP against selected
text and code, including other projects. It ships with the toolkit on Linux and
macOS. Commands run manually, write private reports and never grant publication
or approval authority. They do not invoke OCR, import audited code, read
target-owned exclusions, or add a GitLab pipeline stage. Use a trusted toolkit
installation or its development environment:

```sh
ocr-ci dlp-audit --help
ocr-ci dlp-audit --state-dir "$audit_state" scan --help
```

## Capture and evaluate

The audit needs only the toolkit installation. OCR, LLM credentials and provider
preflight are unnecessary. The scanner is always enabled for this diagnostic
command, including when `OCR_DLP_ENABLED=false` is set for other toolkit work.
Ambient configured secret values still participate in DLP; only their keyed
set fingerprint persists, so changing that set invalidates comparison.

Select an explicit **private state directory outside every input root and Git
worktree**. Physical ancestors must not be symlinks; state directories require
mode 0700 and files mode 0600. The helper snapshots the selected input bytes for
later comparisons. Before capturing private code, inspect provenance and exclude
whole files containing working credentials, keys, measurements, dumps, generated
profiles or logs. Moving inputs, limits and unsupported inputs cannot pass.

For a new disposable private location, create and resolve it before the scan:

```sh
audit_state=$(mktemp -d)
audit_state=$(cd "$audit_state" && pwd -P)
```

```sh
ocr-ci dlp-audit --state-dir "$audit_state" \
  scan --root "$source_root" --git-ref "$immutable_ref"

ocr-ci dlp-audit --state-dir "$audit_state" \
  scan --root "$source_root" --files-from0 "$private_selection"

printf 'amount = 17\n' | ocr-ci dlp-audit \
  --state-dir "$audit_state" scan --stdin
```

The file-list mode accepts a bounded UTF-8, NUL-terminated list of exact relative
file names. It does not recurse. Symlinks, hardlinks, devices and FIFOs are not
read as source. Git mode reads immutable blobs with the production Git reader,
without checking them out, fetching or initializing submodules. Gitlinks and
unsupported/binary inputs are explicit omissions, not successful checks. File
selection is checked again before capture to reject a changing source tree.

When source copying is inappropriate, add `--metadata-only` to an explicit
file-list scan. Only authenticated metadata/identities persist; source bytes
remain in memory. `scan --snapshot` then rereads the exact original files and
checks every fingerprint before and after evaluation. Changed or unavailable
originals make replay invalid, rather than comparing different corpora. This
mode cannot be combined with Git/snippet input. It preserves full evaluation
without retaining a second copy of potentially sensitive code.

Input limits are 20000 files, 1 MiB per file, 16 MiB total and 200000
whole-file/nonempty-line units. Oversize files are rejected from metadata before
reading; NUL bytes or invalid UTF-8 reject binary content during acquisition,
regardless of filename extension. Git size preflight applies the remaining
aggregate budget before transferring blob bodies.

A single isolated worker is reused within one scan and evaluates one file at a
time; no source-bearing request queue is built. Each exchange has a fresh request
identity and bounded length framing. A stale/invalid response cannot count as
evaluation of the next file. Each worker freezes the installed scanner identity
at startup; the parent independently verifies it before and after the scan.
The opaque scanner identity includes the packaged MCP vocabulary digest,
installed Mistune, regex and emoji versions and the interpreter's Unicode
tables, so a dependency-only change cannot be
mistaken for an identical scanner. Existing persisted run formats remain readable.
Source lines and bounded syntax are prepared once per file rather than once per
rejected line. Source-bearing locals are released between files. Defaults are 900 seconds overall, 60 seconds per file and 120
seconds per Git command. For large projects or slower hosts, use `--seconds`
(1–86400), `--file-seconds` and `--git-seconds` (both 1–3600). The total deadline
also caps each child process and source verification. Increasing time does not
increase input/output budgets. Existing review Git readers keep their original
timeouts. Effective execution settings are recorded but do not make otherwise
identical complete scanner comparisons incompatible.

At most 80000 rejection records and 24 MB of their encoded data are retained.
These limits are enforced while producing and accepting records, leaving room
inside the 32 MB authenticated-document limit for omissions and the envelope.
A capped file contributes no partial pass population; unprocessed files remain
explicit omissions. Worker timeout, launch failure, unsuccessful exit, observed
allocation failure and output caps have closed diagnoses. A killed worker alone
is not classified as out of memory. Timeouts/cancellation kill and reap the owned
worker. A failed peer is reaped and restarted for a later file; normal scan
teardown also reaps it. Storage/allocation failures that prevent a report return exit 2; the
previously saved corpus inventory still owns raw cleanup. These are bounded
application-data/work limits, not an exact process-RAM guarantee. Workers execute
only the trusted installed toolkit; Python isolation prevents imports from the
audited working directory.

Every whole file and nonempty line is checked as publication text and as an
existing-code field. These are sink comparisons for arbitrary text, including
configuration, documentation and logs, not language detection by filename.
Text uses the ordinary prose contract; only the literal source field permits
horizontal tabs. Both sink interpretations are checked independently. If either rejects, the
unit is replayed through the real immutable source-proof and publication-projection
owners. Prose admission is never used to infer code admission; different rendering
can expose different material. If both strict checks pass, the optional source
refinement can only relax them. Proof
eligibility remains bounded by the production code-field contracts. Whole-file
and line observations are different units; a count is not a false-positive rate.
The scanner records one primary rejection per role, not every possible match.
The projection wrapper contains no descriptive text that could collide with an
ambient secret; rejection of the input field remains independently observable.

For example, the [publication date rule](security.md) admits a standalone
`8-2026-11-30` in text and literal code. Test it alongside a contact label,
an invalid day and a numeric link destination. Compare both roles on the
same captured lines before and after the change. A whole document with a
protected contact must remain withheld even when the date line passes.

For dependency metadata, capture the complete entry. Compare a dated
wheel with its hash, the same URL alone and a neighboring contact. A single
release can produce many wheel rows. Group repeated failures by detector,
version and entry type before choosing a rule. Check every changed line in
both roles and keep whole-document decisions separate.

## Reports and exact classifications

The [causal matrix](engineering/dlp_causal_review.md) distinguishes corrected
presentation, delimiter, carrier and calendar/source cases from deliberately
conservative role, grammar and aggregate boundaries. Historical missing-key records remain unverified; current annotations
bind fresh authenticated inputs and never become runtime suppressions.

Console output contains generated identities and aggregate counts. Private JSON
and Markdown reports contain no snippets or matched values. The authenticated
corpus manifest maps generated file slots to local source locators; keep it
private too. JSON reports contain each rejected unit's role, line, primary
reason, detector and source-proof fact. Markdown groups the ten largest primary
detectors by role and source proof. It separately counts distinct line locations,
whole-file probes with/without a child primary reason, and differing role facts.
New runs separately record source-proof and syntax-proof diagnoses, including
unavailable source, range/fragment limits, mismatch, and bounded syntax refinement.
Historical runs remain readable with unavailable diagnoses; no new proof is
inferred from them. Diagnostics do not change classifications or sink authority.
Historical diagnostic unit numbers retain their original Unicode-aware line
population. Source proof separately maps each unit to Git's LF addresses; a
partial segment of an LF line does not gain whole-line or syntax authority.
These are diagnostic queues, not automatic causal labels. The key, local paths and reports must never be committed or
attached to a public issue. Use independently constructed synthetic examples
for public regressions.

### MCP field names

The scan summary and authenticated JSON report include `schema_overlap`.
The private Markdown report uses `OCR_REVIEW_LANGUAGE` for English or
Russian labels, with English as the fallback. No new flag is required.

For each unit admitted as text, the audit repeats the publication check as
if an MCP input schema declared every name in the
[packaged vocabulary](../src/ocr_toolkit/context/dlp/schema_words.json).
It checks the original and prepared prose, including the strict checks on
decoded link destinations, hidden markup and renderer-specific text.
It counts the whole file and each nonempty line separately. Each unit
contributes to exactly one category.

| Counter | Meaning |
| --- | --- |
| `plain` | A strict field-name match disappears in ordinary prose, as in “The version is wrong.” |
| `reference` | A field reference such as `record.version` or a strict match such as a decoded link path takes precedence over a plain mention. |
| `unmatched` | Neither mode matches a field name. |
| `limited` | The simulation could not finish the comparison, for example because it reached a work limit. |

These are simulated overlaps. The audit never loads a real MCP registry or
connects to a tool. Counts exclude rejected text, retain no words or excerpts
and do not alter the verdict of a completed scan. The extra pass consumes
the same file and scan deadlines. A worker timeout can leave the file
incomplete and return exit code 2. A missing vocabulary can also prevent
completion.
Earlier reports have no overlap counters. Replay the same private snapshot
to measure it with the installed vocabulary. A missing or invalid vocabulary
prevents a new scan from claiming a complete result.

### Classifying rejections

An operator can classify exact rejected identities from a complete run:

```sh
ocr-ci dlp-audit --state-dir "$audit_state" \
  annotate "$baseline_run" --label confirmed-benign --hit "$exact_hit"
```

Labels mean:

- `expected-protection`: this exact unit must remain rejected.
- `confirmed-benign`: this exact unit should be admitted; its rejection remains
  an unsatisfied expectation, even after classification.
- `conservative-ambiguity`: retain the reviewed conservative rejection until
  stronger evidence justifies a change.

These labels do not suppress scanning or modify runtime policy. A private HMAC
key binds identities to the exact corpus, file bytes, unit and sink role.
Annotations also bind the profile and effective environment-secret set. New
inputs cannot inherit an old exemption. A changed rejected reason or proof fact
needs an explicit new classification. Untriaged rejections remain visible.

Keep the owner-only state directory, including its `key`, in durable private
storage when later replay is required. Removing raw snapshots does not remove
that key. A retained signed manifest without its original key cannot authenticate
old fingerprints or annotations. If the key is lost, capture a fresh baseline
and candidate from identical verified inputs; historical counts remain historical
and old classifications cannot be transferred automatically.

## Replay and compare

Keep the captured corpus unchanged while changing the scanner:

```sh
ocr-ci dlp-audit --state-dir "$audit_state" \
  scan --snapshot "$corpus_id"

ocr-ci dlp-audit --state-dir "$audit_state" \
  compare "$baseline_run" "$candidate_run"
```

Comparisons require complete identical populations, profile and secret-set
fingerprints. They include previously passing inputs. A verified complete run's
rejection set plus exact evaluated population allows the other units to be
treated as passes; a missing record in an incomplete run proves nothing.
New rejections, lost protection, unexplained admissions and unreviewed decision
changes require triage. A lower rejection count alone cannot pass acceptance.
After fixing findings, repeat both complete captured corpora and scan the new
candidate repository, then inspect every unexpected transition.

Exit 0 means complete evaluation with satisfied expectations; exit 1 means a
complete evaluation needs triage or has a regression; exit 2 means invalid,
incomplete or incomparable execution. `annotate` exit 0 only confirms the state
update, not scanner acceptance. Reports are diagnostics, not review receipts.

## Remove raw snapshots

Source copying has an authenticated ownership inventory before any raw write,
including when capture is interrupted. Preserve its recovery location while
work is active. After the task's required verification, remove every owned raw
corpus:

```sh
ocr-ci dlp-audit --state-dir "$audit_state" \
  cleanup "$corpus_id"
```

Cleanup revalidates ownership, rejects unowned entries and substituted links,
removes only inventoried raw copies, verifies their absence, and is idempotent.
It preserves original inputs and source-free reports/expectations. Metadata-only
corpora have no raw source directory to remove. Cleanup failure leaves the task
incomplete; do not replace it with a recursive deletion of an arbitrary directory.
