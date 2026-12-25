# Test Evidence Matrix

This matrix records what the repository test suite proves and, equally importantly, what it does not prove. The governing rule is [Test doubles and integration proof](project_principles.md#test-doubles-and-integration-proof): a double may replace a collaborator beyond the production owner under test, but it may not replace that owner and still be cited as integration evidence.

## Local validation

The [quality gate tests](../../tests/test_quality_script.py) run the shell
wrapper and the real input fingerprint against temporary sources. They
inject edits during a successful synthetic pytest command and during
coverage reporting. The [route tests](../../tests/test_instruction_routes.py)
verify that a routine edit and a coverage invocation both reach the same
stable-input decision. These controls do not establish coverage percentages.

## Publication and the next review

| Boundary | Evidence | Limit |
| --- | --- | --- |
| GitLab finding limit | `test_posting_content.py` checks direct-mode counts around 100 and explicit overrides. `test_gitlab_draft_delivery.py` publishes 100 of 101 findings through a paginated HTTP peer and parses the delivered summary. | The peer verifies request and readback behavior. Actual GitLab latency, rate limits and project quotas vary. |
| Grouping protocol | `test_native_grouping_accepts_the_controlled_partition` checks an accepted four-file group and local small changes on adjacent verified binaries. `test_grouping_failure_preserves_native_coverage` verifies completed paths after duplicate file indices and an HTTP refusal. `test_ocr_compat.py` exercises inventory parsing and invalid tool requests. | Supplemental native control, outside the nine schema 5 checks. A controlled partition cannot predict production costs or review quality. |
| DLP and source evidence | `test_dlp_historical_replay.py` pairs published values with protected neighbors through audit and projection. `test_analysis_source_proof.py` checks independent file evidence. See [labeled results](dlp_causal_review.md). | The labeled families do not estimate the error rate of an unclassified corpus. Shared identifiers do not establish authorship. |
| [Reuse limits](../review-limits.md) | `test_review_limits.py` checks parsing, signed state size, mutation and failed writes. `test_installed_reuse_capacity` uses installed CLI processes, real Git, qualified OCR and a loopback model to check 400/200, 512/512, no-work repeats and no dispatch at 513 or with external Rules. | The peer verifies assignment and request counts. It cannot establish review quality or provider prices. |
| Delivery and history | `test_local_reuse.py` and `test_local_incremental.py` check interrupted writes, group dependencies and reasons. Installed `test_installed_filtered_history` inspects real OCR assignments, retained origins and recovery on both distributions. | The loopback peer controls findings and permits one test HTTP endpoint. Avoided file reviews cannot establish token savings. |
| Native delivery | The Ubuntu 3.14 step selects the qualified read-miss probe, installed local Analysis and native GitLab cases. Ubuntu 3.12 owns the general installed suite. | Local peers exercise the protocol. Live provider and forge behavior require separate evidence. Draft or reused jobs may skip execution. Check the source run and SHA. |
| Local Analysis without a plan | In [runner checks](../../tests/test_review_analysis.py), compare the original transport batch with the offline child on identical refs. Verify preview, evidence startup and execution. Run [test_installed_local_sources_and_analysis](../../tests/test_installed_policy_e2e.py) on Linux with explicit and automatic selection. | Verify actual requests against committed content. The macOS plan relay alone cannot exercise the direct Linux HTTPS path. Mixed and source-affecting Git overrides must still stop Analysis. |

The [native plan controls](../../tests/test_analysis_plan_wire.py) compare
ordinary and soft-limit rounds with and without a plan on three protocols.
The restricted round must carry exactly the previously observed submission tool.
Two range cases then exercise the same HTTP 400 visible to OCR. Both let the
peer observe two Review requests before the last Analysis round.

| Case | Analysis tools seen at the HTTPS peer per request | Journal and delivery |
| --- | --- | --- |
| `direct-local-rejection` | Six, then no further request | The relay hits a lowered call limit. The submission has no upstream status. Local diagnostics show `plan_transport`. |
| `direct-no-submission` | Six, then one | The peer returns 400 for submission. Diagnostics show `provider_request`. |

Both require complete Review, missing Analysis, a live checkpoint during
execution and no provider prose in output. The [bounded relay controls](../../tests/test_analysis_plan_relay.py)
also compare actual peer traffic for redirects, incomplete responses, transport
loss and request limits. [Reproduction steps](../local.md#reproduce-a-failed-analysis)
use synthetic data. They cannot establish the cause of an earlier unobserved run.

Run [retry checks](../../tests/test_provider_spending_native.py) on the recommended
OCR with `OCR_GITLINK_QUALIFY_BINARY`. Compare the peer's request count to the
native retry report for transient, terminal and ambiguous HTTP 429 responses.
Run [endpoint checks](../../tests/test_provider_native.py) on Linux with the same
version. The retry fixture's local HTTP endpoint does not test TLS routing.

## Evidence server startup

| Boundary | Evidence | Limit |
| --- | --- | --- |
| Discovery before store access | `test_evidence_startup.py` reads flushed replies over real pipes with missing stores from ordinary and detached directories. In-memory sessions check first-call ordering, failure classes and action counts. Real missing and malformed context files exercise the reader. | Synthetic clock values separate reader cost from client idle time. They do not measure scheduling on a GitLab runner. |
| Abort before dispatch | `test_review_runtime_cleanup.py` forces the real handshake deadline and observes only preview in the synthetic OCR peer. A separate failing peer emits a multiline warning. | The peer checks dispatch order and log privacy. Native installed tests exercise actual successful tool use. |

## Incremental native trace observation

The private JSONL fixtures in `test_review_trace.py` cross the same descriptor,
session binding, streaming parser and group dependency assessment used by
`ocr-ci review --local --reuse`. Sessions at 32,000,000 and 32,000,001 bytes
produce the same expected group-reason counts while the diagnostic projection
stays capped. Temporarily setting the observation limit to 32,000,000 bytes
accepts the first session and rejects the second as truncated. Reduced-limit
fixtures verify exact acceptance and overflow for source bytes, record bytes,
record count and retained observer state. Other fixtures cover foreign records,
interrupted writes, unavailable files and changing source metadata.
The opt-in case in `test_local_incremental.py` uses `OCR_FEDERATION_QUALIFY_BINARY`
to select a checksum-verified OCR executable. Normal runs use the retained
per-executable incremental qualification. With `OCR_QUALIFY_CANDIDATE`, the
fixture grants the handoff within the test after verifying the candidate's identity.
With a synthetic model peer, it verifies aggregate group counts by reason in the
delivered report and saved baseline.

The qualified 17-file diagram tests also inspect the native model peer's file
requests, result coverage, original run IDs and delivered Markdown. A full
diagram review followed by a file-only run on the same head requires zero
fresh file reviews. Sixteen files carry with proof; the diagram owner is skipped and its prior findings are absent. Editing two files requires two fresh reviews. Explicitly requesting
the diagram again selects the full range. The native sequence/repair cases in
`tests/diagrams/test_native.py` use `OCR_GITLINK_QUALIFY_BINARY` and require a delivered `sequenceDiagram` fence.
The peer chooses the diagram kind in these tests.

## Immutable ordinary-review coverage

| Boundary | Evidence | Limit |
| --- | --- | --- |
| Immutable Git range to native selection | `plan_review_input` and `make_gitlink_projection` derive the complete ordinary `B..H` delta; `qualify_review_preview` requires an exact disjoint selected/excluded partition with closed reasons. `test_ordinary_projection_binds_exclusion_to_manifest` uses a real temporary Git repository containing a tracked ignored file. | The preview and OCR result remain native claims; this proves toolkit reconciliation, not model judgment. Unsupported tree modes and over-budget diffs fail closed rather than gaining a partial-review claim. |
| Native manifest to receipt and approval | `qualify_review_manifest` binds selected fingerprints, excluded identities/reasons, source-artifact digest and range. The ordinary receipt carries path-free counts and a partition digest; `automatic_approval_metadata_reason` and `evaluate_approval_policy` reject every exclusion while the all-selected control remains eligible. | Synthetic manifests and receipts prove parser and policy behavior. Exact native producer behavior remains owned by checksum-qualified OCR compatibility evidence. |
| Persisted result to GitLab posting | `verified_review_coverage` rebuilds the immutable range and partition before any write, including path-free DLP-filtered handoffs. Partial coverage renders as incomplete, preserves prior findings and cannot authorize approval. | Posting tests replace GitLab mutations; no live provider write, merge-policy enforcement or concurrent read-after-check guarantee is claimed. |
| Mixed and binary-only GitLab ranges | `test_installed_native_binary_gitlab` runs the installed CLI entry point with a checksum-qualified executable, TLS GitLab peer, real evidence MCP and a loopback provider. It checks the CI image query, provider input, inline discussion, summary and telemetry, plus zero model calls on the skipped range. | The test permits its HTTP fixture in the installed URL parser. Production HTTPS policy remains unchanged. No external GitLab writes or hosted model calls. |

## Local GitLab telemetry

| Boundary | Evidence | Limit |
| --- | --- | --- |
| Published summary to offline report | Installed CLI receives current producer-generated notes through a controlled `glab` executable, collects and updates the same MR population, then renders EN/RU HTML and JSON in ordinary and anonymized modes from the saved snapshot with `glab` unavailable and costs disabled. A checked Python audit hook blocks network calls during rendering. The wheel and the wheel rebuilt from sdist exercise the same entry points. | The controlled peer supplies GitLab API responses. Corporate authentication and the private catalog require a separate operator run. |
| Historical and current telemetry | Publication tests cover older summary and status layouts. Current cases originate in the posting formatter and status workflows. Missing counters, explicit zero, lifecycle skips, DLP, failed jobs and published partial reviews have independent assertions. | Published messages can omit fields and older messages can have been deleted before observation. |
| Input scope and files | Subprocess tests verify host, project and bot identity, deduplication, pagination and restricted data. Filesystem tests exercise real owner-only paths, atomic failures, worktrees, symlinks and hardlinks. | A report describes the selected projects and observed history. It cannot infer hidden findings or establish that a later change fixed a defect. |

## v0.15.0 atomic structural evidence budgets

Real temporary Git repositories cross the production collector, complete
snapshots/deltas, private store serialization/readback and MCP pagination at
255/256/257/260/413/513/1000 changed files. Optional typed limits remain independent
from structural growth. Unicode/escape properties compare the streamed encoder
with canonical JSON and verify atomic failure; target batches retain consistent
indexes with bounded incremental admission and a final real serializer guard.
Optional-fact tests cross real Git snapshots and a controlled expanded fact
producer, then actual persistence and scoped MCP queries. Record, composed-delta,
diagnostic and invocation budgets are independent. Partial coverage survives a
configured-secret collision that redacts the omission notice and a later readback
without that environment value; no diagnostic phrase grants completeness.

The CLI hard-budget tests replace only provider identity acquisition, keeping
Git, collection, status persistence, cleanup and local failure delivery real.
Budget-note tests use production freshness with real Git graphs and a controlled
external snapshot collaborator, and preserve previous comments across target,
policy and job drift. They establish note routing/freshness, not new HTTPS
transport qualification; the shared provider transport suites own that boundary.
Hostile v7 readback, stale identities and v5/v6 downgrade attempts are separate
checks. New sizing, serializer and target owners each have a 90% branch-aware floor.

## v0.15.0 static .NET and container evidence

`test_evidence_dotnet.py` crosses real Git collection, central-version changes,
project isolation, private persistence/readback and an actual stdio MCP child.
It verifies source and range identities, distinct Web SDK/reference signals,
framework-scoped locks and manifest/category recognition. Pure parser and provider
tests exercise malformed/hostile XML/JSON, conditions, conflicts, overrides,
imports, nested central files and construction/fact/project limits. Structural
Hypothesis varies namespaces, attribute/child forms and escaped literal data.
Each new parser/linker/provider has a 90% branch-aware floor. These checks prove
static declarations and mechanical references, not an evaluated MSBuild build.

The shared container grammar crosses category selection, production acquisition
selection and FROM parsing for both naming directions, variants, case, platform
arguments and stage aliases, with near-match negative controls. Existing ecosystem
and framework suites preserve other project types through the same pipeline.

## v0.15.0 numeric material and local diagnostics

Numeric regressions and structural Hypothesis properties cover complete decimals,
grouped amounts, independent fractions, ISO/dotted days and timestamps, Unicode
digits, encoded/Markdown/Mermaid views and full token boundaries. Inverse controls
retain contacts, credentials and configured protected values in adjacent material.
Calendar semantics come from stdlib validation; optional Dateparser research
records both extra recognition and counterexamples to using parse success as
admission authority. Line/branch coverage is not a measure of detector precision.

Initial corpus pairs authenticate identical files and units through the existing
private audit contract. Changed admissions receive individual verdicts; discovered
timestamp punctuation failures cross production proof, admission and publication
in focused replay. Final repeated corpus/resource acceptance remains part of the
release gate. Private source, identities, paths and statistics are not public
fixtures or evidence. An annotation is not a runtime allowlist or a proof that all
remaining conservative blocks are correct.

The local diagnostic suites cross actual private files, callbacks, finalization,
closed budget facts and native-store links. The controlled real-CLI matrix checks
normal/debug/progress parity, safe and raw result separation, both diagram paths,
and evidence capture before cleanup. The ChatGPT process fixture proves private
HOME cleanup without exporting the native auth/config store; its native/model
collaborator is synthetic. Clean wheel/sdist entrypoints and actual own-tool model
acceptance are separate final gates.

## Evidence classes

- **Unit or policy:** pure parsing, normalization, ordering, rendering, validation, or orchestration. A replaced boundary owner limits the claim to wiring.
- **Boundary integration:** the production owner crosses a real filesystem, Git, HTTP, process, persistence, or protocol boundary; a controlled peer may sit beyond it.
- **Installed integration:** a built wheel or sdist-derived wheel runs in a clean environment with hostile import and path conditions.
- **External qualification:** the actual external component is executed. This evidence is version-specific and is not replaced by a fake response.
- **Static contract:** repository configuration, workflows, public examples, package contents, or documentation are inspected without claiming execution of the external service.

## v0.14.8 provider routing and native comparison

| Invariant | Real boundary | Verification | Limit |
| --- | --- | --- | --- |
| Forge reads and writes use one request identity | Production preflight/acquisition/posting clients -> controlled HTTPS GitLab peer | Default/override on all methods, early malformed-header rejection and unchanged `/user` 403 publication gate | A descriptive header cannot guarantee WAF acceptance; unrelated services keep their headers |
| Normalized paths reach the native client | Environment -> shared provider parser -> config writer -> official Linux OCR -> TLS peer | Pathless OpenAI/Responses/Anthropic, explicit terminals and custom prefixes agree on actual request target | The peer returns HTTP 400 after capture; no gateway/model quality claim |
| Valid syntax does not invent native support | Pure URL interpretation -> exact native capability -> preflight/review | Original query components remain intact; unknown query capability stops before model execution and does not echo values | Actual Responses query loss is tracked upstream; metadata is independently toolkit-owned |
| Comparison tools read the selected immutable side | Official Linux/Darwin OCR -> native tools -> deterministic model peer | Exact calls/results, old/new/default, rename/delete, rejected invalid sides, different target and dirty checkout | Mechanically correct source reads do not establish model conclusions |
| Manual readiness job is independently usable | Shared GitLab installation template -> both composed jobs | YAML composition verifies pinned install inheritance, retained credential and preflight/configure commands | Static composition does not claim a live GitLab deployment or model request |

## v0.14.7 recoverable optional output and private metrics

| Invariant | Real boundary | Verification | Limit |
| --- | --- | --- | --- |
| Invalid output is repairable without weakening admission | Actual qualified OCR -> stdio MCP -> collector -> immutable-source/DLP admission -> report | Both variants consume closed invalid feedback before resubmission; state properties cover valid/invalid order, repeats, conflict and budgets, alongside hostile private-state reads | Eight attempts/128 KiB wire input; different valid candidates remain terminal conflict; received is collection only |
| Advertised schema and wire evidence have distinct provenance | Production MCP factory -> native OpenAI, Responses and Anthropic adapters -> controlled HTTP peers | Actual API captures equal the finite structural schema; real SDK tests retain server-only semantic constraints | Capture deliberately ends with a synthetic HTTP error; no arbitrary gateway acceptance claim |
| Debug diagnostics do not become result authority | Run-owned native session -> bounded private trace/debug bundle | Numeric present/absent/zero and invalid metadata properties; private schema snapshot hash/origin; changed/oversized/truncated sources and optional failures | Definition evidence is explicitly not provider wire; metrics do not establish billing, causality or model completeness |
| Native refactoring preserves consumed behavior | Verified official Linux/Darwin OCR -> current contracts and native consumers | Clojure Rules/EDN context, exclusions, frozen predecessor readback, actual concurrency and session lookup controls, gitlink/federation handoffs | Deterministic peers supplement, rather than replace, the final real own-tool review |

Actual native ChatGPT/Astra high acceptance completed all 50 changed files with
an admitted ten-node TB flowchart and two unchanged, DLP-admitted findings.
Those findings are corrected by owning-field/collection diagnostic properties
and pre-response request accounting in the controlled concurrency peer. The
single guessed-path read was recovered in the same group through the real mode
parser. The background-size recommendation did not truncate protected context;
there were no budget, round or context-exhaustion warnings. All 64 model responses
retain reported duration and usage; no billing or parallel-duration inference is
made. The full runtime measurement plus focused qualification-fixture corrections
passes every coverage floor at 90.13% overall; changed diagram/debug/trace owners
measure 94–99%. Security diff review found no candidates across the changed scope.

## v0.14.6 safe prose and carrier evidence

| Invariant | Real boundary | Verification | Limit |
| --- | --- | --- | --- |
| Formatting cannot hide material | Original/hidden/decoded DLP views -> bounded Mistune projection -> independent recheck | Safe-markup regressions and structural properties cover destinations/titles, encoded contacts, HTML comments, images, repeated delimiters, Unicode and expansion bounds | No network access, source execution or model-based classification; harmless formatting alone does not filter a finding |
| Prepared prose authority belongs to the runner | Actual result finalizer -> persisted receipt -> local/GitLab consumers | Filesystem finalization and readback tests reject hostile replacements, preserve filtered sibling indices and ignore a native `prepared_prose` claim | Receipt shapes remain unchanged; disabled/raw local output stays literal |
| Carrier boundaries cannot borrow neighboring material | Shared credential completion -> publication filter and audit worker | Raw/encoded reference parity, computed containers, unknown literal syntaxes, prefix/suffix assembly and inverse material tests; a locally cached complete data proof has explicit allocation bounds | Unknown calls/comparisons remain conservative; the data grammar grants no language-wide source authority |
| Parser positions remain exact | Bounded Markdown tokens -> original code-delimiter offsets -> transformed views | Repeated and wide delimiters, nested/malformed inputs and compositional mapping properties | Unproved mappings cannot waive email checks; a genuine code-span email stays protected |
| Admission survives actual serialization/composition | Finalizer/projection -> current receipt reload -> real local report, GitLab inline and fallback chunks -> offline Markdown render | Structured container, cross-finding reference and delimiter properties remain image-free; complete-slot preflight rejects excessive structure before leaf DLP/sanitization and omits only the affected finding; reserved ancestors cannot break retained siblings | Offline renderer and controlled handoffs do not claim live provider pixel behavior; warning provenance remains structured and its presentation escaped |
| Work remains proportional to bounded input | Real Markdown references and URI userinfo -> shared material and projection helpers | Forwarding work counters detect repeated long destinations; unique hidden material and URL validation remove amplification; a large-field regression and differential URI-prefix property cover the py-spy hotspot | Synthetic bounded stress and authenticated corpus profiles supplement line coverage; no universal CPU/RSS guarantee |

The matched public population and individual causal verdicts are recorded in the
[causal matrix](dlp_causal_review.md); private sources and replay details stay in
private audit state. Focused checks do not replace final release acceptance.

## v0.14.5 source and parser evidence

| Invariant | Real boundary | Verification | Limit |
| --- | --- | --- | --- |
| Short excerpts do not require full syntax retention | Complete immutable Git blob -> shared session -> source proof -> publication and GitLab suggestion consumers | Real Git tests coalesce object aliases and distinct ranges, preserve dirty worktrees, reject late invalid text/identity changes, cache failed reads, and verify remapping before suggestion planning. A finalizer fixture admits 115 distinct synthetic fields with one read; optional diagram failures leave findings intact | 5 MB/blob, 32 MB/session, 30 seconds; existing fragment bounds and separate 256000-character/four-file syntax limit remain |
| Private diagnoses do not become disclosure authority | Actual audit worker -> authenticated state -> closed old/new readback | Large snapshot proof and malformed/nested diagnostic properties exercise whole-run rejection; old records retain frozen identities and unavailable diagnoses | Logical audit population/profile unchanged; diagnoses cannot bypass DLP or transfer historical classifications |
| Supplemental parsers need their own qualification | Actual optional Tree-sitter C, Pygments and PIISA lexical stage -> synthetic counterexamples | `tests/research/test_dlp_parser_candidates.py` reproduces recovered expressions in erroneous trees, identical lexer tokens in valid/broken programs, and omitted prefix-free contacts; toolkit contact controls remain active | Optional research environment, not production dependencies or a full PIISA regional pipeline. Python 3.15 Tree-sitter binary install and PIISA plugin wheel availability currently fail qualification |

Focused source integration measures about 98% combined branch-aware coverage,
with each new owner above its independent 90% floor. Fresh authenticated public
corpus replay also verifies 115 large-source observations through independent
immutable Git proof and the installed publication path, without fragment syntax
authority. This does not authenticate the unavailable historical HMAC state or
complete the remaining causal/private-corpus acceptance.

The completed local Linux amd64/Python 3.14 measurement is 89.84% overall and
87.10% for the posting group. A minimal-container run first exposed a missing
`jq` prerequisite and an empty-directory assumption in retained-HOME fixture
cleanup. Installing the prerequisite and replaying all affected cases passed;
the fixture now removes its own complete temporary tree. HTTP delivery, hostile
snapshot/result and terminal-state tests qualify total/posting floors of 88%/85%.
This local evidence does not replace protected hosted CI. The
[causal matrix](dlp_causal_review.md) records the fourteen reviewed categories and
explicit missing-key limitations.

## v0.14.4 bounded DLP and diagram-source evidence

| Invariant | Real boundary | Verification | Limit |
| --- | --- | --- | --- |
| Original material survives representation interpretation | Shared DLP -> context/federation/publication and diagram admission | `test_dlp_0144.py`, common helpers and DLP/source/network properties cover Unicode email, standard emoji versus unrelated controls, quoted/masked/query values, ternary versus URI authority, Markdown contact boundaries, technical tokens and inverse material | Deterministic contracts and synthetic properties do not measure universal precision/recall; unsupported roles remain conservative |
| Absence proof cannot erase later material | `common.value_boundaries` -> material checks -> key-preserving credential projection -> finding publication | Parser-boundary regressions reproduce both own-tool reviews; composed properties vary quote runs, comments, newline forms, encoding order, distinct Unicode fields and separately encoded continuations through the production publication filter | 4096 trailing code points and 4096 semantic fields/carriers; no expression execution or language-wide semantic inference; ambiguous active-prose comment rendering remains conservative |
| Source roles are exact and bounded | Full immutable source -> `SourceSyntax` -> source proof -> publication projection | Source-semantic tests exercise exact numeric/name roles without filename authority; quoted, unrelated, malformed, stale, literal-material and budget cases retain checks. Permission-map names and quoted data cannot manufacture roles | Source identity is not confidentiality authority; no execution or alias/factory dataflow inference |
| Diagram references do not inherit the smaller evidence limit | Git text stream -> `DiagramSourceReader` -> pure admission and GitLab revalidation | Real temporary Git blobs cross 256000/5000000-byte boundaries, split UTF-8, late NUL/invalid text, final lines, unsafe object modes, shared budgets and killed/reaped peer failures; runner/result/receipt consumers use the same adapter | 5000000 bytes/blob, 32000000 bytes/session, 30 seconds and <=65536-byte chunks; optional failure omits only the diagram |
| Layout remains pure and deterministic | Admitted flowchart -> shared renderer -> local/GitLab | Chain, branch, cycle, Unicode/condition-width and permutation properties qualify LR/TB selection; sequence output stays unchanged | Estimated width selects orientation; it does not prove model semantics or exact provider pixel layout |
| Private audit observations stay non-authoritative | Official local CLI -> isolated worker -> authenticated state and source-free report | Existing native lifecycle/persistence tests plus report grouping and dependency-identity regressions cover role/proof mismatch visibility, aggregate-child probes, deterministic ordering and library-version changes | No new audit command or CI corpus stage; classifications never suppress runtime checks |

Affected DLP/material/audit and new source/layout owners have individual 90%
branch-aware floors. Properties cross query punctuation, leading whitespace,
adjacent fields/fragments, actual Markdown masks, unknown enclosures, semicolon
query keys, quote runs and the production publication projection. Minimized
actual-review regressions exercise the real HTML parser and forbidden-value
preparation on Python 3.12 as well as the current interpreter. Two obsolete UUID diagnostic expectations
were corrected without dropping ambiguous-identifier sidecar coverage. Current
gate, installed/resource and model/diagram acceptance results belong to the
active plan; line coverage alone is not semantic evidence. Strictly private
validation details are absent.
Explicit following-field controls verify independent email and encoded configured
secrets after a symbolic reference. Bare mixed-prose continuations remain
conservative and are tested separately; reason priority is not an accuracy metric.

## v0.14.3 source interpretation and private audit evidence

Final runtime `b4cfbb1` passes the complete sequential quality gate: 3747 tests,
47 skips, 357 subtests and 88.79% total coverage. Every scoped floor passes;
each audit module measures 92-100%, source syntax 93% and text contexts 100%.
The gate includes clean wheel/sdist installation and installed local/MCP checks.

| Boundary | Production owner and entry point | Evidence | Claim limit |
| --- | --- | --- | --- |
| Source references versus sensitive material | Immutable reader -> `prove_opaque_code` -> `check_text` -> publication projection | Source-semantic and raw-review regressions check reference/empty bindings, Unicode positions, stale proofs, docstrings, interpreter contradictions, embedded/default/mapping-key literals, escaped contacts and resource bounds; a real temporary Git repository with only C/JavaScript/JSON crosses the isolated audit worker | Python refinement is bounded syntax analysis, with no filename authority or alias/factory dataflow claim; unknown syntax and arbitrary data keep conservative decisions |
| Literal rendering and independent security views | Shared DLP -> code fields and diagram admission | Source-context properties vary operator spacing, compatibility Unicode, HTML/Mermaid entities and markup; inverse cases retain actual configured secrets, credential literals, phone and email protection; minimized regressions include fullwidth markup and escaped national phone separators | Semantic counterexamples complement coverage; this is not a general precision/recall measurement |
| Private local corpus lifecycle | `ocr-ci dlp-audit` -> descriptor/Git readers -> isolated framed worker -> authenticated state/reports/compare/cleanup | Native peers cover deadlines, full pipes, malformed/stale frames, cancellation/reaping, content-based binary skips, moving originals, hostile persistence and owned cleanup; clean wheel/sdist checks execute the installed command outside checkout | No audited code is imported or executed, no automatic CI corpus scan, and raw-hit counts are not false-positive rates |
| Analysis versus delivered output | Runner projection -> shared outcome -> local/GitLab adapters | Existing filtered, partial, failed, private-only and approval regression suites preserve coverage/finding counts and render `Analysis complete; output incomplete` for omitted public output | Complete native analysis does not certify complete publication; optional diagram omission alone remains independent |

Extended local source/DLP qualification uses the 1000-example profile with
explicit independent seeds. Full private corpus comparisons and actual model
acceptance remain distinct release gates recorded by the active plan.

The accepted actual ChatGPT/Astra high review of `72abb603..b4cfbb1` completed
51/51 selected files, with zero raw or delivered findings and no DLP omissions.
One output-tool call produced an admitted twelve-node flowchart after global
cross-group reads. Its complete native trace retained all 147 tool calls. A
guessed nonexistent reporting path was followed by successful reads of the
actual local provider and shared outcome owner. The unchanged oversized lock
remained an explicit bounded-evidence omission; a soft bootstrap recommendation
was accepted by OCR, without token/tool/context-exhaustion warnings. These
facts qualify the observed handoff and diagram, not general model completeness.

Post-review qualification passes 545 DLP/source tests and properties with the
1000-example profile, plus 24 official native grouping/round/diagram checks.
Captured populations contain 121583 and 19050 units; all 80 newly admitted
role units and 23 changed reasons were reviewed privately. No new rejection or
unexplained transition was observed. Unchanged untriaged observations remain
visible, so these comparisons do not claim a detector accuracy rate.

## v0.14.2 compact context, presentation and DLP evidence

Final runtime `ddb510c` passes the complete quality gate: 3426 tests, 41 skips
and 357 subtests; 88.30% total coverage, 98% DLP and every scoped floor pass.
Independent extended seeds 31446/31546 each pass 372 DLP cases under the
1000-example profile. Focused corrections are reviewed at their existing
boundary; later documentation changes do not replace the runtime evidence.

| Boundary | Production owner and entry point | Evidence | Claim limit |
| --- | --- | --- | --- |
| Protected bootstrap and unchanged full evidence | `evidence.project.render_bootstrap` and production evidence MCP | `test_evidence_bootstrap.py` covers 40 supported profiles, distinct/missing/equal ref roles, 513 admitted records, oversized inventories and UTF-8 clipping with both required ends retained; extended `test_bootstrap_reporting.py` properties vary routing and aliases | Full MCP records/counts remain independently asserted; presentation tests do not prove model behavior |
| Real native grouped and federated routing | Qualified OCR 1.13.3 -> production stdio MCP -> admission/cleanup | 18 `test_native_context.py` cases retrieve framework/runtime and locked dependency facts, inspect cross-group changes and preserve staged/unstaged/untracked work; `test_ocr_qualification.py` preserves intent-to-federation routing under forced clipping | Controlled model peers prove native/toolkit handoffs, not natural model choice or diagram semantics |
| Mermaid-only reporting and exact human range | Shared pure renderer -> local/GitLab adapters and clean installed artifacts | Diagram/admission, reporting properties and installed wheel/sdist suites cover both variants, modes, malformed labels, legacy/different identities and optional faults; technical edge conditions are checked against independent literal expected strings | Formatting preserves an admitted model; mechanical source references do not prove semantic correctness |
| Technical DLP versus contacts | `context.dlp.check_text` -> runner publication projection | Extended DLP/network generators mix raw/encoded comparison operators, Unicode forms, dates/versions, IPv4/CIDR/dotted masks, IPv6 and mapped addresses, malformed neighbors, controls and contacts; minimized regressions cover Mermaid, mapped-CIDR and long-mask false positives, complete-token contact priority, explicit labels versus hextets and long zero-padded entities; standard-library scalar-oracle and decoded-line tests preserve bounds; producer tests verify findings survive while mixed secrets/contacts are omitted | Network exceptions require a complete token of at most 64 characters parsed by `ipaddress`; DLP is not a general network-configuration validator |

The first actual ChatGPT review of `3c483ae1..4326742` completed 25/25 selected
files, made one diagram submission and produced an admitted nine-node flowchart.
Its complete native trace confirms repository Rules at the matching file groups,
cross-group source reads by the diagram owner and no failed source/tool responses.
One valid independent-condition test finding was hidden by the reproduced Mermaid
DLP false positive; both are corrected and the original finding now survives the
real publication projection. Later model reviews and scoped corrections below
complete the acceptance evidence.

The later review of `3c483ae1..82349c4` completes 32/32 files and finds two
valid network punctuation/contact defects, including one DLP-filtered proposal;
both are triaged from the raw result and corrected. Its background compression
cancellation occurs after that group completes, without an exhaustion warning.
The final actual review of `3c483ae1..5739600` completes 32/32 files, uses
1,368,358 tokens and produces one admitted ten-node/ten-edge flowchart. It finds
one valid label-versus-hextet defect, corrected with recognized-label parsing,
generated single-hextet negatives and complete IPv6 positives. These scoped
corrections use regression tests and semantic review of the same boundary.

The last trace has 222 complete records, no LLM errors or exhaustion warnings,
and one failed auxiliary read of nonexistent `evidence/store.py`. Native
`file_find` locates the actual package; scoped follow-up inspection of its facade,
core and caller plus existing store/MCP tests close that context question. This
is not claimed as a successful native read. The diagram owner reads all five
changed runtime files across groups plus admission/orchestration before its
single submission. Every group retains native system Rules and the applicable
repository Rules. The original Mermaid is the feature PR's change-flow artifact;
no textual listing is reintroduced. Oversized unchanged lockfile blobs remain
explicitly omitted evidence, not a full lockfile-coverage claim.

## v0.14.1 corrective diagram and debug qualification

The corrective runtime at `b3c0029` passes the complete quality gate: 3153 tests,
357 subtests and 88.37% total coverage, with every component floor satisfied.
Its one correction-diff Codex Security scan covers all six changed runtime files
and supporting changed files with zero findings and no deferred security work.

An actual native ChatGPT `gpt-6.1-sol/high` review of `b81b4a1..eed522b` completes
53/53 selected files with zero findings and one admitted flowchart submission.
The output group receives diffs of eight runtime files and `pyproject.toml` from other groups before its
call; its nine-node/nine-edge normal GitLab publication flow is checked against
source and the complete private Mermaid/text. The private debug projection
retains all 317 native records without truncation, source change or omission;
cleanup, DLP and report delivery pass. This proves positive model delivery for
that reviewed candidate, not exhaustive graph semantics or live GitLab writes.

The run uses aggregate budget zero and has no budget/tool/context-exhaustion
warning. The 2172-character background recommendation is assessed separately:
all 50 main requests contain the complete bootstrap and no compression occurs.
One bounded search and an auxiliary read of the installed-test helper reach
their display caps; targeted source reads, the selected diff and inspection of
the mostly unchanged helper tail close those context questions. These
observations do not turn zero failed-tool counts into a blanket source-read proof.

## v0.14.0 range, diagrams and bounded fuzzing

| Boundary | Production owner and entry point | Evidence and observable result | Claim limit |
| --- | --- | --- | --- |
| Immutable range before evidence and final admission | `evidence.review_range.resolve_review_range`; runner; pure `review_range.admit_native_range` | `test_review_range.py`, actual Git topology/hostile-control and reused-checkout tests, controlled native identities, gitlink/selection regressions | Source proof is mechanical; unsupported/shallow topology never becomes a confirmed range claim |
| Typed grammar and run collector | `diagrams.contracts`, `diagrams.collector` | `tests/diagrams/` and `tests/fuzz/`: nested/global limits, malformed types/Unicode, normalized repeats, sticky conflict/budget omission, concurrent real processes, private hostile readback | No semantic graph correctness claim |
| Real native producer through MCP and cleanup | checksum-qualified OCR 1.13.3; runner; isolated evidence stdio server | Opt-in `test_native.py` exercises both formats, no candidate, off, stale candidate, conflict, failed output I/O, failed startup and failed optional executable lookup; manifest remains complete and checkout HEAD/index/staged/unstaged/untracked bytes remain unchanged | Local model peer controls tool calls; this proves transport/composition rather than natural model choice |
| Historical v0.14.0 own-tool model reviews | Runner, OCR 1.13.3 and native ChatGPT gpt-6.1-sol/high | Two native-complete immutable-range reviews, 46/46 items and zero recorded auxiliary failures each; the first has budget warnings, the second has none and its release-matrix finding is fixed with authorized-checkout payload regressions | The first does not satisfy the current engineering acceptance rule; neither submitted a diagram. Controlled native/installed tests prove transport separately and do not close positive natural-model diagram acceptance |
| Installed delivery | installed CLI, MCP, receipt admission and local provider | `test_installed_policy_e2e.py` builds direct wheel and sdist-derived wheel; installed local peer delivers both Mermaid/text variants with hostile import/PATH conditions and private artifacts; Python 3.15 passes | Controlled OCR peer is beyond the installed launcher; actual OCR proof is separate |
| Optional error isolation and exact persistence | lifecycle, admission, reporting and post consumers | Fault injection keeps mandatory evidence/findings/outcome usable; transient optional source-read failures cannot populate the finding-proof cache; whole-unit DLP omits sensitive diagrams; current/historical receipt tests reject corrupt envelopes and preserve empty/template branch conditions byte-for-byte | Malformed persisted artifacts still reject atomically; diagrams do not prove approval eligibility |
| Full bounded BL-019 campaign | `context.dlp`, result/range, policy/diagrams, evidence models/store, internal/context MCP, GitLab payload/CI projection, federation registry/schema/admission/wire/receipt, distribution registry metadata | `tests/fuzz/`: 100-example default profile replayed on Python 3.12–3.15; 1000-example profile on 3.14/3.15 with independent seeds 31514/31515; minimized failures retained in ordinary component suites | Finite strategies may exhaust before the example limit; no live-service, model-quality or exhaustive-input claim |
| Corpus ownership and discovered regressions | Shared generators in `tests/fuzz/strategies.py`; each property module and corresponding component regression suite | Technical/encoded DLP, malformed enums, exact range/diagram identity, canonical record/delta IDs, hostile duplicate-key and Unicode persistence, handle/cursor/lifetime isolation, MCP request/response budgets and recovery, federation counter conservation and registry identity/origin laws | Parser and policy properties retain their own limits; real TLS/stdio/installed boundary evidence remains separate |
| Weak runtime branches | GitLab CI acquisition, policy schema, private filesystem, reporting usage and result contracts | Real TLS bounds/redirect/credential cases, malformed schemas, unsafe filesystem and exact counter tests; independent quality floors of 85%, result 90% | Coverage does not replace semantic regex alternatives or live provider qualification |

Protected stable publication remains a separate active-plan gate; local model
and deterministic evidence do not claim external delivery.

BL-019 is complete as the bounded campaign selected for this release. The
generators and minimized synthetic corpus remain normal CI work, owned by the
component suites; future protocol changes extend the matching family. No second
fuzzing engine, production-data corpus or unbounded background campaign is part
of this result.

## v0.6.1 requirement-to-evidence audit

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| #87 capture current protected target identity | `providers.gitlab.acquire_review_snapshot` | MR head, target project, protected branch, and target SHA agree through bounded HTTPS | `test_gitlab_snapshot_crosses_real_https_adapter_and_binds_protected_target`; identity, redirect, size, and deadline variants in the same module | local TLS GitLab peer is beyond the production urllib adapter | proven |
| #87 source cannot select policy and concurrent movement cannot switch the captured object | `review_runner._prepare_policy_context`; `GitRepositoryReader.fetch_commit` | exact captured SHA is fetched without moving checkout refs; unavailable or unsafe objects fail closed | `test_bounded_fetch_gets_exact_commit_without_moving_refs`; policy input negative cases; complete review-preflight E2E | real local bare remote is beyond Git plumbing; no Git reader mock | proven |
| #87 exact repository-owned rules and operator-owned external rules | `_prepare_policy_context`; `write_private_bytes`; `GitRepositoryReader.read_blob` | exact policy-commit blob becomes mode-0600 private input; checkout is unchanged; external absolute path is preserved | exact-policy transport test and complete review-preflight E2E | no owner is replaced | proven |
| #87 unchanged diff range with actual OCR rule consumption | `ocr_compat.run_contracts` invoking real `ocr review --preview` | the same base/head excludes the synthetic extension without the rule and selects it with target rules | `target_rule_selection_probe` in the OCR compatibility harness; committed OCR 1.9.4 evidence after rerun | actual OCR binary; no LLM needed for deterministic selection | proven |
| #87 target guidance and decisions, not base/source policy | `collect_repository_evidence(..., policy_ref=...)`; store; MCP | policy records bind policy SHA and changed-path applicability, source policy has no authority | collector policy tests; schema-v4 hostile readback; installed wheel/sdist MCP; complete review-preflight E2E | real Git/store/stdio in integration tests | proven |
| #87 schema compatibility | `EvidenceStore.read/write` | v4 policy identity round-trips; v1-v3 retain explicit legacy semantics and hostile extensions fail | schema tests in `test_evidence_model.py` | persisted files are real; mutation of fixture data is beyond loader | proven |
| #88 changed-template priority | template plugin plus core/store admission | added, modified, removed, renamed, and over-limit changed templates precede unchanged inventory without raising limits; partial remains explicit | `test_evidence_framework_plugins.py` priority cases and collector/store limit cases | temporary Git repositories and real store | proven |
| #88 installed queryability and version CLI | installed `ocr-ci`; installed stdio MCP | direct wheel and sdist-derived wheel expose typed late template facts and centralized version under hostile import/PATH conditions | `test_installed_policy_e2e.py` | clean built artifacts; real child process and stdio protocol | proven |
| #89 bounded provider projection | GitLab adapter plus `normalize_merge_request_context` | only title, description, labels, branch, identity and statuses survive; limits, controls, redaction and collisions are enforced | real-TLS adversarial provider test plus normalizer boundary tests | local TLS peer beyond adapter | proven |
| #89 source-head binding and quality-signal degradation | `acquire_review_snapshot`; `run_evidence_review` | mismatched head is rejected; no fabricated intent enters the store | real-TLS mismatch and complete preflight E2E | no provider-owner mock | proven |
| #89 persistence, hostile readback, bootstrap omission, MCP query | store/readback/project/MCP | closed invocation-trust descriptor round-trips; raw values are absent from bootstrap; OCR-materialized optional fields do not break summary/list/get; raw values are retrievable only by an explicit list/get path | `test_review_context.py`; direct wheel and sdist-derived wheel stdio MCP with OCR-1.9.4-shaped arguments; complete preflight E2E | real files and stdio; direct dispatcher test alone is component evidence | proven |
| #100 context selector privacy and receipt v3 | `parse_review_context_mode`; provider snapshot; `run_evidence_review` | `off` never normalizes mutable MR text; metadata has closed completeness; receipt binds identities/context/capability/evidence without raw provider or transport values | parser/provider/hostile receipt tests; real-TLS provider and complete preflight E2E | synthetic child is beyond real subprocess launcher; local TLS peer is beyond production HTTP owner | proven |
| #100 metadata/approval/MCP authority | separate provider projection, receipt-v3 policy, profiled MCP composition, post-time GitLab identity readback | complete metadata is eligible but non-authoritative; degraded metadata or any external MCP blocks; source/author movement and self-approval write nothing | review-context, approval, runtime-helper, and complete preflight tests | posting/API mocks prove policy and ordering, not live GitLab mutation; real config/persistence/subprocess boundaries are exercised separately | proven for toolkit authority |
| #89 matching, contradictory, absent/ambiguous intent and objective-defect review semantics | toolkit-authored bootstrap guidance consumed by OCR/model | model output demonstrates calibrated outcomes without a follow-up question | the single OCR 1.9.4 run did not read MR context: its 70 union-shaped calls all selected `summary` and failed on an inactive materialized field; deterministic guidance and corrected installed stdio retrieval are not substituted for model evidence | a fake LLM would replace the behavior being claimed; no second OCR run is permitted for this release | not qualified in 0.6.1 |
| #90 OCR 1.9.4 CLI/result/selection compatibility | compatibility harness against checksum-verified asset | actual binary passes version, help, preview, target-rule selection, deterministic local-gateway review, and result consumer contracts | hosted qualification plus local `probe-local`; compatibility evidence must be regenerated after adding selection probe | local gateway is beyond OCR's HTTP client and proves protocol/result behavior, not general model quality | proven |

The complete `run_evidence_review` synthetic test deliberately uses one controlled child executable beyond the production subprocess launcher. The child reads the exact generated rule artifact, starts the configured production MCP server over stdio, queries summary/policy guidance/MR context, and only then emits tool-call counts. It proves orchestration and boundary composition; it does not claim to be the real OCR selector. The separate compatibility probe supplies that real-consumer proof.

## v0.6.2 OCR 1.9.5 and aggregate-budget evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Official OCR 1.9.5 identity and consumed CLI/result compatibility | `scripts/ocr_compat.run_contracts` invoking the checksum-verified `ocr` executable | version/help, JSON preview, target-rule selection, clean JSON review, structured comment fields, and toolkit result consumers agree | hosted run `32000131436`; repeated local Darwin arm64 `probe-local`; committed evidence and manifest asset hashes | deterministic local HTTP server replaces only the external LLM API beyond OCR's real HTTP/agent/result boundary; OCR itself is not mocked | proven |
| Aggregate review budget preserves usable work and exposes lost coverage | `scripts/ocr_compat._budget_result_probe` entering through the official `ocr review --max-tokens-budget` CLI | one real run completes two of three selected files, preserves their findings, emits `summary.budget_exceeded`, `token_budget_reached`, and one manifest `failed(budget)` record, and normalizes to partial | checksum-verified local OCR 1.9.5 qualification recorded in `compatibility/evidence/ocr-1.9.5.json` | controlled local LLM peer reports deterministic usage; it does not replace OCR dispatch, usage accounting, manifest creation, JSON serialization, or toolkit parsing | proven |
| Synthetic GitLab budget reaches OCR argv without shell interpretation | `review_runner.run_review` production subprocess launcher | quoted `--max-tokens-budget` and its value cross the real process boundary with private artifacts | `test_run_review_crosses_real_subprocess_boundary_with_private_artifacts`; static GitLab example contracts | synthetic executable is beyond the real launcher and proves transport only; actual OCR budget semantics are separately qualified above | proven |
| Budget-stopped results remain partial and approval-ineligible | `result_contract.parse_result_outcome`; posting and approval policy | completed findings remain publishable; budget attribution and manifest partition agree; outcome never looks clean or authorizes approval | `test_result_contract.py`, budget cases in `test_review_runner.py`, `test_posting_helpers.py`, and `test_posting_approval.py` | fixture-driven parser/policy evidence is not cited as OCR integration; official executable qualification supplies that boundary | proven |
| Scan-only 1.9.5 signal does not widen toolkit scope | toolkit strategy, compatibility contract, backlog, and executable example | the toolkit continues to invoke diff `review`, does not add `scan`, and does not duplicate OCR telemetry | static contract tests and complete architecture diff review | static evidence proves ownership/scope, not OCR scan behavior | proven |

## M3 BL-011 generic external-MCP qualification

The no-release qualification used official OCR 1.9.5 with SHA-256 `459d3986e59fed5ed8ad6a97bc02d2eb995a89106b3fe6a6fcf74bb69cab1b73`, a disposable synthetic repository, owner-only isolated homes, a local OpenAI-compatible peer, and a real stdio MCP protocol peer. The private transient payload and peer were deleted after a bounded observation summary was extracted.

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Tool-name allowlist and object-authorization limit | `mcp_config` composition -> real `ocr-ci review` -> OCR `RegisterAll`/`Provider.Execute` | only configured names reach model; model-generated cross-tenant argument reaches allowed peer unchanged | one real peer advertised allowed and hidden/reserved tools; the gateway exposed only allowed external `tenant_read`/`tenant_fail`; stdio peer recorded the exact synthetic object ID | local model peer chooses deterministic calls; proves transport/authorization absence, not safe provider semantics | proven |
| Server-authored description/schema trust and phase exposure | OCR 1.9.5 MCP client/tool-definition projection | hostile markers reach plan/main context and the same external tools are available in both phases | real model requests contained description/schema markers in plan prompt and main tool definitions; session records included `plan_task` and `main_task` | controlled model peer observes exact OCR request; no claim about general model susceptibility | proven |
| Text-result boundary | OCR MCP `CallTool`/`contentToText` -> real model request | complete bounded high-volume result reaches the next request without toolkit-side truncation at the tested size | real stdio response marker and complete synthetic payload appeared in the subsequent model request | bounded payload proves no toolkit cap was enforced below the tested size in this path, not absence of all caps or behavior for unbounded/exhaustive input; separate configuration/source audit establishes the missing operator cap | proven |
| OCR session persistence | OCR `session.jsonlWriter` reached by real review | prompts, responses, tool arguments, results, plan/main task identity persist in owner-only JSONL | one mode-0600 session contained all named fields and the complete synthetic result | isolated home and synthetic data only; does not prove cleanup because current toolkit has none | proven |
| Failure/degradation and mandatory evidence | OCR optional MCP init/tool error plus toolkit receipt gate | unavailable server and `isError` tool result do not become false successful context evidence; mandatory evidence remains required | tool-error run completed; unavailable-server run warned and completed with one evidence call; receipt omitted unavailable server | local unavailable path proves degradation, not every network/provider failure | proven |
| Reserved names, collisions, and receipt limits | `mcp_config.parse/compose`; `_mcp_usage_receipt` | reserved server/tool and cross-server collision fail closed; receipt counts known calls only | production parser/composer rejected all three; real result receipt contained evidence=1/external=2 and no arguments/results | parser checks are policy evidence; real receipt proves serialization only, not authorization/completeness/content safety/model correctness | proven with stated limits |

## Governed federation and stage-aware DLP evidence

The v0.12.0 targeted qualification uses checksum-verified OCR 1.13.2, a
synthetic MR record and a controlled model peer: actual internal evidence MCP
`summary` and direct `get` return the intent; the peer derives the tracker
argument from that returned data; the production federation relay/gateway sends
the request to a controlled tracker. The test asserts the evidence action receipt,
exact serialized argument and completed federation accounting. It proves context
availability and routing, not natural model choice or private service behavior.

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Registry v3 and mandatory internal evidence | `federation.registry.parse_registry`; `federation.gateway.Gateway.prepare`; `mcp_config.compose_mcp_servers` | closed operator descriptions/input schemas remain model and argument authority despite hostile live-definition drift; reserved names/collisions reject, credentials stay environment-backed, and evidence MCP remains independent | `test_mcp_config_v3.py`, closed argument-schema admission tests, real TLS description/schema-drift tests, exact config round-trip/redaction tests, and installed wheel/sdist review | parser/config and controlled peers prove toolkit authority; they do not prove an upstream service's authorization or truth | verified with controlled peers |
| HTTPS/stdio gateway and independently negotiated peers | `federation.transport`, `federation.start_gateway`, private relay | real TLS and child-process sessions cross byte/request/deadline/schema/origin/DLP bounds; SDK-v1/v2 peers and OCR negotiate independently; cleanup uncertainty blocks receipts | `tests/federation/` real TLS/stdio/relay tests, opt-in SDK-v1/v2 matrix, and checksum-verified OCR qualification | controlled peers sit beyond production transports; they prove interoperability and containment, not service truth or model judgment | proven for qualified peers and OCR |
| Cache, single-flight, cancellation and content-free accounting | `Gateway.call`, run-local cache, `reporting.federation` and receipt v10 (compatible v9) | each caller has one reconciled terminal outcome; cancelled waiters do not cancel shared work; only admitted successes cache; hostile receipts fail closed | gateway concurrency/cancellation tests, hostile receipt validators, OCR-attempt reconciliation and approval tests | deterministic peers select timing and outcomes; no performance or availability claim for production upstreams | proven |
| Cross-server result provenance | `Gateway.call_tool` result delivery -> source matcher -> destination argument admission | delivered result material may return to its source server. Other servers reject whole matching argument values and long matching excerpts, including material delivered from cache or shared-flight calls | `test_cross_server_result_egress_is_denied_without_blocking_source_reuse`, `test_result_provenance_includes_structured_keys_and_values` and `test_dlp_disabled_relay_preserves_exact_result_provenance_and_admits_unrelated_inputs` | controlled calls cover exact matches and bounded long excerpts. Cache and shared-flight callers share the same delivery path; these tests do not isolate their first registration. Semantic paraphrases and service authorization remain external | verified with controlled peers |
| Default-on and explicitly disabled DLP | shared `context.dlp` mode, context store, federation gateway, publication projection and reporting | one resolved mode crosses parent and isolated evidence child; false bypasses semantic material rejection but keeps bounded inert-Markdown projection and unsafe-destination rejection, emits warnings, records receipt state and blocks approval | DLP attribution/toggle tests, disabled-mode safe-markup composition, real stdio context subprocess with opposing ambient environment, local/GitLab formatter and approval regressions | deliberately unsafe sample values prove the escape-hatch path; disabling DLP cannot make external egress safe or retract it | proven for toolkit behavior |
| Policy migration and actual-use approval | policy v1-v4 parser, legacy degradation, receipt v10 (compatible v9) and posting policy | v1-v3 references never execute; required legacy work degrades; unused/review-read federation can remain eligible while advisory use/failure/mismatch is comment-only and cleanup uncertainty blocks | policy, runner, installed-package, receipt, posting and approval suites plus public-contract tests | no legacy vendor service is contacted; live GitLab writes and configured-model quality remain external handoff gates | proven with stated non-claims |

## v0.6.3 context, approval, and GitLab write reconciliation evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Closed context selection and identity-only `off` | `evidence.review_context.parse_review_context_mode`; `review_runner.run_evidence_review`; GitLab provider snapshot | invalid/enriched fails before OCR without raw value; `off` validates source/protected-target/author while mutable text never enters normalizer/store/bootstrap/result/log | `test_review_context.py`, `test_gitlab_provider.py`, `test_review_runner.py` including local TLS/full subprocess path | local TLS and synthetic OCR child sit beyond real HTTP/subprocess owners; no model-intent judgment claim | proven |
| Receipt-v3 approval identity and self-approval prevention | `review_runner._review_receipt`; `posting.approval`; `posting.gitlab_approval.execute_approval` | exact closed hostile readback; complete metadata eligible; degraded/external/legacy blocked; current source+author required; bot author performs zero writes | `test_review_context.py`, `test_posting_approval.py`, `test_review_runner.py` | mocked GitLab API proves adapter policy/ordering only; no live approval mutation is claimed | proven for deterministic toolkit policy |
| GitLab-MR MCP topology | `mcp_config.parse_mcp_servers`/`compose_mcp_servers`; `run_evidence_review` | external remote HTTPS only; stdio/setup fields rejected; inherited registry revalidated; fixed built-in remains independent | `test_runtime_helpers.py`, complete review preflight | parser/persistence path is real; no claim that OCR tool annotations prove semantic read-only behavior | proven with annotation-enforcement non-claim |
| Create outcome and marker transport | `posting.gitlab.api_write_url_detailed`; inline create callers; `posting.payloads`/`markers` | `posted|invalid_position|definite_failure|ambiguous_create`; endpoint-specific 2xx identity; independent marker survives character/UTF-8 budgets; no blind create retry | `test_posting_helpers.py` local HTTP peer plus hostile response cases | local peer crosses real urllib serialization/read boundary but is not live GitLab | proven |
| One-shot reconciliation and explicit transaction rollback | `posting.reconciliation`; `PostingTransaction`; `posting.snapshot.rollback_current_run_comments` | complete endpoint pagination; exact marker+author one-match recovery; zero/multiple/foreign/malformed unavailable stay ambiguous; exactly-once draft publish; rollback only explicit IDs absent from baseline | `test_posting_helpers.py` real paginated local HTTP read, workflow state matrices, baseline rollback tests | mocked item sets prove hostile shape/state branches; local peer proves production GET pagination, not GitLab service semantics | proven with no live GitLab write claim |

## Context threat-to-control evidence matrix

The architecture checkpoint assigned every claim to a production owner before implementation. This matrix now promotes only claims exercised through that owner and keeps final real-OCR, external-service, stable-release, and model-judgment limits explicit. Unit mocks cannot prove the broker, adapter, protocol, persistence, subprocess, Git, OCR, or model behavior whose owner they replace.

The M5 negative suite is an attacker matrix, not merely a replay of observed review findings. It crosses malformed scalar/container types and recursion; ordering, exact/changed duplicates, and admission-budget accounting; no-read/timeout/partial-frame/pagination mutation; replay, expiry, wrong-run/policy, and retry accumulation; tenant/service identity confusion; HTML/entity/Unicode/inline-reference-autolink Markdown laundering; marker smuggling and duplicate multiplicity; repository-owned executable resolution; and request/byte/character/line/item/work limits. Those deterministic cases do not make an adapter truthful, detect semantic paraphrase, or protect same-owner memory/files after host compromise.

| Threat/property | Production control and owner | Evidence | Current state |
| --- | --- | --- | --- |
| Source branch expands access | `review_runner._prepare_enriched_context` and `context.policy.load_protected_policy` bind the captured policy SHA and exact policy path | real immutable Git loader/wiring tests plus exact-call, source-policy, duplicate/UTF-8/size/schema/object-type cases | proven for deterministic Git/policy wiring; live forge service remains outside local evidence |
| Source rules select public setup wording | `review_runner._record_rules_path_setup` plus `pre_execution` atomic envelope/hostile read and `posting.workflow.post_pre_execution_status` | real immutable Git and local-TLS GitLab identity prove absence at base/policy plus metadata-only regular source blob; hostile file/identity matrix and static posting tests cover malformed, stale, unknown, symlink/hard-link, oversize, emoji, stderr exclusion, and strict/advisory behavior | deterministic setup classification and source-to-sink wording proven; same-CI-identity compromise remains a host residual risk |
| Generated background exceeds current OCR guidance | `review_runner._qualify_review_background` invokes the resolved preflight-qualified OCR with the exact production refs, selection arguments, rules, and background under `review --preview`; result finalization owns the post-DLP advisory and `pre_execution` owns hard-rejection persistence | exact-argv, bounded output, cleanup, near-miss, advisory spoof/schema/receipt/approval tests, hard-rejection/no-model, hostile status, and static posting tests pass; the exact supported OCR executable independently owns and returns its current recommendation/rejection thresholds | deterministic toolkit orchestration and closed reporting are proven; the numeric advisory is not a warning, DLP/coverage/receipt input, telemetry signal, or approval blocker, while the subsequent actual review remains OCR's independent production revalidation |
| BOLA/confused deputy/service credential mismatch | `context.adapters.authorize_and_resolve` plus `context.broker.acquire_external_records` before handle minting | real stdio and local-TLS peers exercise operator tenant/resource allowlists, request/run mismatch, uniform unavailable, replacement, and cross-tenant denial | proven for toolkit broker/protocol; adapter service truth remains a deployment non-claim |
| Arbitrary URL/ID, SSRF, redirects, traversal, writes | `context.recognizers.recognize`, broker admission, redirect-free fixed transports, and `context.mcp.call_context_tool` | fixed-grammar/malformed-authority/config/redirect tests plus real one-process stdio MCP prove only committed handles reach `context_get`; arbitrary IDs, URLs, malformed/tampered cursors, unknown args/tools and source-bound cursors fail before store access | deterministic toolkit path and real local MCP proven; the real OCR run advertised both tools but made zero context calls, so model-driven list/get is not claimed |
| Oversize, omission, TOCTOU, replay | separate request/admission/streaming limits, repeated bounded GitLab digest, aggregate orchestration, and `context.store.ContextStore` binding | real child/TLS no-read, request-write timeout, oversize, partial/multiple frame and bounded-pagination mutation; authorization-before-budget, exact/changed duplicate, hard-link/persistence/recursive-readback, version, lifetime and replay cases | proven through production transport owners, committed store, and local MCP readback |
| PII/secret leakage and output laundering | `context.dlp.check_text`, context provider/broker admission, `context.store.validate_model_projection`, `context.mcp.call_context_tool`, `review_runner._publication_projection`, and `ocr_result.transform_ocr_result` own model-egress, sink/private-retention and receipt replacement boundaries; explicit local preservation may add only the bounded value-free `_private_dlp_decisions` attribution | multibyte/line/PII/secret, raw/decimal/hexadecimal/nested entity contacts, decoded markup destinations, harmless entity preservation, hostile store readback and final in-memory MCP revalidation join the existing technical-ID, exact-excerpt, hidden HTML, Markdown, sanitization and work-bound cases; unsafe sink units disappear while private-only fields are sanitized without losing a valid manifest | deterministic tests cover acquisition through final model projection and publication transform without claiming natural model choice. The real triggering run predates the final correction and is not cited as exact-final-tree proof; operators must compare sidecar digests to separately retained private data before classifying a conservative match |
| Identity spoofing | `providers.gitlab_discussions.acquire_discussions` provider class plus run-local pseudonym; unknown fails closed | repeated real-TLS provider classification, ordered pagination, unknown actor, mutation, and display-identity exclusion | proven for GitLab acquisition |
| Same-revision CI identity and scope | `providers.gitlab_ci.acquire_gitlab_ci_outcomes` plus `context.ci_outcomes.prepare_ci_outcome_records`; protected policy v3 owns exact check names and path prefixes | exact-head/current-versus-other-pipeline, stale, duplicate retry, pagination, mutation, hostile payload, DLP, store replay, MCP list/get, bootstrap, and approval-independence tests | proven for bounded GitLab acquisition and provider-neutral projection; job truth and model use remain service/model non-claims |
| Prompt injection and authority escalation | fixed adapter fields, static bootstrap authority text, exact marker preambles, and fixed `context_list`/`context_get`; context cannot alter policy/tools/commands/suppression/approval | hostile schema/description and marker-smuggling tests, fixed MCP declarations, separate evidence-call accounting, and receipt approval tests pass; the real OCR run saw the fixed three-tool declaration but did not call context tools | deterministic authority boundaries proven; model judgment and model context consumption remain non-claims |
| Model skips mandatory repository evidence | `evidence.project.build_bootstrap` places an unclippable static summary-call instruction before repository-derived detail; `review_runner._attach_receipt` requires OCR-recorded usage | exact minimum-budget ordering/rendering/truncation tests and zero-call receipt rejection; self-query is independently recorded and never counted; final real OCR 1.9.8 output recorded 44 evidence calls | deterministic bootstrap/receipt gate and real model compliance at the reviewed pre-remediation head proven |
| GitLab CI unresolved inheritance invents defaults | protected `examples/gitlab/rules.json` GitLab CI rule; optional compiled facts use only the M5 document adapter/broker | four synthetic cases freeze unknown/proven expectations; real stdio broker records prove compiled true/false delivery; checksum-verified OCR 1.9.8 receives the exact rule and field set during a real review | rule selection/delivery proven; finding judgment remains explicitly non-deterministic and no compiled-config fetch is claimed |
| Session leakage | `review_runner.run_evidence_review` owner-only OCR HOME, safe absolute non-repository executable resolution, termination deferral across `finally` cleanup, and atomic result transformation | orchestration and real stdio MCP prove HOME isolation/context removal, failure/interruption cleanup and cleanup-gated receipt; inode replacement rejects races. Final real OCR completed one pass and left no context/session artifact | deterministic success/failure/interruption containment proven; real OCR success cleanup proven at the reviewed pre-remediation head |
| Second review engine/model semantics | `review_runner.run_evidence_review` invokes one exact OCR process; native OCR is required for any future separate adjudication | orchestration tests assert one process/model loop; the final real run completed once with 44 evidence calls, while expected finding/context-use scenarios remain model-dependent | one-engine execution proven; model semantics remain unqualified |

## v0.8.1 provider request and failure-projection evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Explicit completion/output cap reaches OCR 1.9.10 wire request | `provider_config.provider_config_from_environment` -> `configure.build_config_updates` -> generated OCR config -> actual `ocr review` | unset preserves OCR's observed `max_completion_tokens=58888`; explicit `4096` replaces only that wire field | checksum-verified Darwin arm64 OCR 1.9.10 no-LLM local-gateway probe; reusable compatibility probe; generated-config and installed wheel/sdist tests | controlled local gateway is beyond OCR's real HTTP client and observes request shape only; it does not prove model quality, spending policy, or that `4096` suits every provider | proven for exact qualified OCR wire contract |
| Configure/preflight provider boundary stays canonical and secret-safe | `provider_config.ProviderConfig` shared by configure and preflight | explicit protocol, normalized HTTPS root/terminal endpoint, query handling, auxiliary URL, headers, and request-body controls agree; credentials/fragments/mismatches fail closed | `test_runtime_helpers.py`, `test_environment_contract.py`, and installed-artifact tests | local metadata peers and environment fixtures prove parser/transport wiring, not a live provider's endpoint policy | proven |
| Non-zero retry diagnostics become a closed GitLab failure note | bounded result owner -> `provider_failure.parse_retry_report_failure` -> posting renderer | only validated class/phase/status/terminal outcome selects static text; classified raw result/stderr stays private; previous review remains; findings and approval are unreachable | `test_provider_failure.py`, `test_posting_helpers.py`, and `test_review_runner.py`, including the required status/failure/malformed/oversize/privacy matrices | result fixtures and mocked GitLab writes prove strict parsing, control flow, and rendered payload; no live GitLab write or provider semantic claim | proven for deterministic toolkit policy |

## v0.8.2 OCR 1.10.0 evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Exact OCR 1.10.0 review contract | compatibility gateway -> hosted Linux binary -> manifest/evidence promotion | path-aware comments, semantic grouping/filtering, default-medium two rounds, token/tool accounting, partial budget, inherited `16384` and explicit `4096` completion caps, and closed numeric CLI/effective-value boundaries | hosted run 32825123658; checksum-pinned `compatibility/evidence/ocr-1.10.0.json`; independent Darwin arm64 no-LLM gateway probes including actual max-tools loop exhaustion | deterministic gateway proves the consumed wire/result/loop contract, not provider quality or production spending policy | proven for exact qualified OCR wire contract |
| Normalized max-tools preview reaches enriched production orchestration safely | `run_evidence_review` collection -> context/store -> MCP composition/self-query -> exact production OCR preview argv | exact recognized `30 -> 50` diagnostic crosses the gate, emits only a closed operator notice, and does not enter result warnings or approval inputs; unknown output remains rejected | parser adversarial matrix plus complete enriched/MCP production-caller regression in `test_review_runner.py` | a subprocess double beyond the production launcher emits the qualified OCR diagnostic and stops at the model-review boundary; the exact binary probe separately proves its grammar and effective rounds | proven for toolkit orchestration without a model-quality claim |
| Operator effort stays closed and source-independent | `configure.review_effort` -> generated root `effort` -> OCR CLI precedence | unset/empty becomes `medium`; only `low|medium|high` is accepted; explicit OCR `--effort` remains the per-run override | environment/configuration, runtime-helper, integration, compatibility, and installed wheel/sdist tests | environment and local gateway fixtures prove configuration/round wiring; they do not prescribe a cost-quality choice for every repository | proven |
| Group/round diagnostics cannot gain posting or approval authority | private result -> recursive DLP -> canonical projection -> receipt v6 -> approval | safe group data leaves the canonical projection and eligibility unchanged; PII/secrets are privately sanitized; receipt extensions fail closed | `test_review_runner.py`, `test_posting_approval.py`, and BL-017 source-to-signal audit | result fixtures prove deterministic toolkit isolation, not the semantic quality of OCR grouping | proven |
| Result-file ownership remains toolkit-only | review argument validation -> pre-opened result descriptor -> atomic finalization/cleanup | caller `--output`, `--output=...`, `-o`, and attached short forms fail before preview | `test_review_runner.py` and installed-artifact tests | subprocess doubles prove rejection timing; the exact OCR binary independently proves the new flag exists | proven |
| Failed qualification retains bounded coordination evidence without becoming green | qualification status owner -> always-run issue/artifact handling -> terminal failure step | closed phase/reason/version/run reaches the canonical issue/artifact; raw exception remains job-log-only; aggregate cannot run from failure | compatibility CLI/workflow tests and the repaired workflow contract | static Action tests prove control flow; the next real failed candidate run remains operational readback evidence | proven for workflow contract |

## v0.8.4 OCR 1.10.1 evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Exact OCR 1.10.1 review contract | compatibility gateway -> hosted Linux binary -> manifest/evidence promotion | result/manifest, inherited `16384` and explicit `4096` completion caps, default-medium two rounds, semantic grouping, and behaviorally observed max-tools values remain compatible | hosted run 32955196785; checksum-pinned `compatibility/evidence/ocr-1.10.1.json`; independent checksum-verified Darwin arm64 local gateway probe | deterministic gateways prove the consumed wire/result/loop contract, not provider quality or production spending policy | proven for exact qualified OCR wire contract |
| New upstream rule selection | exact OCR preview -> allowlist and built-in rule resolver | `.m` input is reviewable and content selects MATLAB or Objective-C behavior without changing the toolkit rule file | isolated Darwin arm64 no-LLM `ocr rules check` readback for MATLAB and Objective-C plus upstream semantic audit | selection evidence proves language/rule routing, not finding quality | proven |
| Bounded upstream session keys stay private | OCR runtime private cache/session owner -> toolkit result boundary | new bounded keys do not enter result, receipt v6, toolkit telemetry, GitLab text, or approval | upstream semantic audit plus unchanged result/manifest probes | source and result evidence prove the consumed boundary, not every upstream internal cache implementation | proven |

## v0.8.5 OCR 1.10.2 evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Exact OCR 1.10.2 review contract | compatibility gateway -> hosted Linux binary -> human-reviewed manifest/evidence promotion | result/manifest, inherited and explicit completion caps, default-medium rounds, semantic grouping, and effective max-tools remain compatible; grouping uses the inherited `16384` cap | hosted run 33055459209; checksum-pinned `compatibility/evidence/ocr-1.10.2.json`; adjacent source audit; isolated checksum-verified Darwin arm64 version/help and no-LLM selection/rule checks | deterministic gateways and previews prove consumed wire/result/selection contracts, not provider quality or production spending policy | proven for exact qualified OCR contract |
| Feature-bearing patch notes cannot silently promote | release-note classifier -> qualification lane -> protected reviewed promotion | a patch containing `Features` or a conventional `feat(...)` entry requires human review even when maintenance keywords are also present | focused classifier regression plus the reviewed correction of run 33055459209 evidence | static release-note classification proves routing, while human review owns semantic impact | proven |
| New language Rules are selected without widening toolkit authority | exact OCR preview/rule resolver -> recommended built-in Rules | `.sol` and `.vy` inputs are reviewable and resolve Solidity/Vyper Rules; no toolkit result, DLP, receipt, telemetry, or approval contract changes | isolated Darwin arm64 no-LLM preview/rule readback plus upstream semantic audit | selection proves language/rule routing, not finding quality | proven |
| Upstream Action/session additions do not claim backlog completion | source audit -> forge and M6 ownership records | Action checkpoint ranges remain upstream-Action-only; session comparison and private grouping/grace records are not toolkit forge parity or telemetry | adjacent source/release audit and backlog/strategy reconciliation | source evidence classifies overlap only; no second forge integration is claimed | proven as partial overlap only |

## v0.8.6 OCR 1.11.0 evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Exact OCR 1.11.0 review contract | compatibility gateway -> hosted Linux binary -> human-reviewed manifest/evidence promotion | status-first grouping inventory preserves status/churn; result/manifest, inherited `16384`, an explicitly tested positive override, medium rounds, and effective max-tools remain compatible | hosted run 33158664020; checksum-pinned `compatibility/evidence/ocr-1.11.0.json`; strict historical-1.10/1.11.0 inventory fixtures; adjacent source audit | deterministic gateways prove structural wire/result/loop contracts, not provider quality or production reasoning replay; the tested override is evidence, not a toolkit default or recommendation | proven for exact qualified OCR contract |
| Max-tools help correction does not imply runtime drift | exact numeric CLI and effective loop probes -> public operator docs | omitted/`0` remain effective `100`; `49` reports `50` but stays effective `100`; `50` stays effective `100`; `101` becomes effective `101` | identical hosted 1.10.2 and 1.11.0 evidence plus upstream #1077 source/release audit | behavioral probes prove current embedded-template ownership; they do not promise future OCR defaults | proven unchanged |
| Private reasoning and request controls do not widen toolkit schemas | OCR isolated session -> canonical result projection -> DLP/publication/receipt/approval | provider-native reasoning and `tool_choice` remain absent from every toolkit public or authority-bearing sink; cleanup precedes publication | upstream adapter/session audit, result-contract probe, toolkit hostile projection/cleanup regressions, and external configured-environment checklist | local tests prove toolkit containment, while real provider replay remains an external qualification item | toolkit containment proven; provider replay pending external qualification |
| New selection behavior stays at the OCR edge | exact no-LLM preview/rule resolver -> built-in OCR Rules | repository-relative/backslash `file_find` fallback and `.hbs`/`.mustache` rule selection work without changing toolkit evidence authority | adjacent source audit plus isolated checksum-verified Darwin version/help, rule readback, and soft/hard background previews | selection proves routing, not review finding quality or evidence-pack completion | proven |
| Contextual security-signal classification | DLP-checked published finding -> closed metadata/term matcher -> reviewer guide | explicit vulnerability classes remain promoted while neutral injection domains do not increase the count or effort | issue #153 reproducer, closed positive/neutral separator matrix, deterministic ranking, and immutability regressions in `test_posting_helpers.py` | guide analytics only; severity, finding lifecycle, suppression, and approval inputs remain unchanged | proven |

## v0.9.0 source, action, and constrained-target integrity evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| One effective reviewed source identity | `review_identity.effective_reviewed_sha` shared by review, posting, and pre-execution status validation | a lowercase 40-hex non-zero MR SHA wins; only an absent or all-zero MR SHA may use the exact `CI_COMMIT_SHA`; malformed populated values, stale receipts, and cross-boundary mismatches fail closed | strict scalar/type/value matrix, detached setup/background status cases, provider diff-ref assertions, and stale/malformed receipt cases in `test_gitlab_provider.py`, `test_posting_helpers.py`, and `test_review_runner.py` | environment and local-TLS fixtures prove deterministic parser and production-provider wiring, not GitLab's truthfulness or runner integrity | proven for deterministic identity selection and binding |
| Terminal GitLab MR races preserve valid review signal | shared strict lifecycle parser -> pre-execution status v3 or receipt-v8 publication guard -> posting transaction | pre-admission `merged|closed` skips evidence/OCR and upserts one status note; admitted results retain findings/DLP/limits/partial behavior but skip approval; invalid state/project/IID/SHA stops before mutation | real local HTTPS provider tests, hostile status tests, duplicate-note/emoji tests, admitted terminal result and pre-mutation failure tests in `test_gitlab_provider.py`, `test_pre_execution_status.py`, and `test_terminal_merge_request.py` | synthetic provider and mocked writes prove deterministic toolkit ordering and payloads, not live GitLab scheduling or merge policy | proven for deterministic terminal-race handling |
| Evidence action receipt cannot be forged or skipped | fixed evidence MCP owner -> owner-only action receipt v3 -> `review_receipt.verified_evidence_actions` -> inode-checked atomic result publication | MCP-received attempts cannot exceed OCR by-tool totals, OCR-preparse residuals become count-only unattributed attempts, and only completed actions establish successful use; missing, malformed, incomplete, unwritable, type-confused, overflowed, unattributed, completion-without-attempt, or per-tool-mismatched action attribution blocks finalization before findings, advisories, or approval; a failed or malformed attempt cannot satisfy the mandatory summary | real local MCP action-receipt writes plus missing/extra-key, old-schema, malformed/failed action, concurrency, bounds, type, per-tool, producer-validation, formatting, and approval regressions in `test_evidence_actions.py`, `test_evidence_mcp.py`, `test_review_runner.py`, `test_posting_helpers.py`, and `test_posting_approval.py` | local protocol and hostile files prove toolkit ownership and aggregate reconciliation; they do not prove model judgment, per-call identity, or an uncompromised same-user host | proven for exact attempt/completion integrity boundary |
| Explicit unprotected target remains constrained and comment-only | `providers.gitlab.acquire_review_snapshot` -> `review_runner` constrained preparation -> receipt-v8 validation -> posting/approval workflow | secure default remains protected-only; explicit unprotected mode accepts only actual unprotected state with `off` or bounded `metadata`, immutable repository evidence, and exact-target Rules; enriched context, adapters, protected policy, external MCP, accepted decisions, structured guidance, and approval mutation remain unreachable | real local HTTPS protection-state matrix, real immutable Git Rules reads, privileged-context/external-MCP rejection ordering, omitted target-policy records, hostile receipt fields, all outcome renderings, and unreachable approval-executor regressions across provider, evidence, runner, posting, and approval tests | controlled GitLab and OCR peers prove deterministic toolkit controls, receipt provenance, and call ordering; they do not establish branch governance, live GitLab merge policy, or semantic finding quality | proven for constrained toolkit path; operational protection remains external |
| Exact OCR 1.11.2 compatibility contract | compatibility gateway -> hosted Linux binary -> human-reviewed evidence promotion | prior result/manifest/budget/provider contracts remain compatible; `.mjs`/`.cjs` select JavaScript Rules, `.cxx`/`.hxx` select C++ Rules, and `.svh` remains excluded | hosted run 33508349494; checksum-pinned `compatibility/evidence/ocr-1.11.2.json`; independent checksum-verified Darwin arm64 no-LLM qualification | deterministic gateways and rule checks prove consumed structural and selection contracts, not provider-backed review quality | proven for exact qualified OCR contract |

## Installed release dependency boundary

The official installation consumes a verified runtime lock before the toolkit wheel.
`test_installed_policy_e2e.py` exercises that sequence in empty wheel/sdist environments,
including configuration, preflight and a real local MCP/schema exchange through
`scripts/installed_runtime_smoke.py`. The negative control omits runtime dependencies
and must fail the functional probe. Registry CI uses the same probe after `pip check`;
help output is not an installation gate. This proves installed runtime wiring, not a
live upstream provider or model's review quality.

`test_release_receipt.py` exercises runtime-lock checksum generation and receipt-v2
auxiliary digests while retaining exactly two registry distributions. Live CI owns
provenance, draft recovery and immutable asset readback; local schema tests do not
establish publication.

## Complete suite module audit

Every top-level test module is classified below. A module can contain more than one evidence class; the strongest class applies only to the named boundary, never to all tests in that file.

| Test module | Primary owners and evidence | Doubles and non-claims |
| --- | --- | --- |
| `test_actions_cleanup.py` | cleanup planning and bounded deletion policy; static workflow contract | API replacement tests prove classification/idempotence, not live GitHub deletion |
| `test_cli.py` | parser/dispatch unit contract; source version identity | patched dispatch is wiring only; installed CLI is proven in installed E2E |
| `test_common_helpers.py` | pure redaction/Markdown/config parsing | environment patching supplies hostile input, not an external integration claim |
| `test_distribution_contents.py` | real wheel/sdist archive contents | no registry publication claim |
| `test_evidence_ansible.py` | real temporary Git collection, typed store, MCP dispatcher | dispatcher calls are component evidence, not stdio; installed stdio is elsewhere |
| `test_evidence_categorize.py` | pure deterministic categorization | no boundary claim |
| `test_evidence_collectors.py` | parsers plus real immutable Git/store collection and deltas | monkeypatches around read counters or constrained stores prove batching/admission policy only |
| `test_evidence_composer.py` | parser semantics plus real Git/store/MCP component projection | no Composer execution or Packagist claim |
| `test_evidence_ecosystems.py` | static architecture/dependency ownership | no runtime integration claim |
| `test_evidence_framework_plugins.py` | pure static plugin contracts plus real Git/core/store priority cases | patched limits are boundary-condition inputs; no framework runtime execution claim |
| `test_evidence_go.py` | parser plus real Git/store/MCP component projection | no Go toolchain execution claim |
| `test_evidence_infrastructure.py` | parser plus real Git/store/MCP component projection | no container/CI execution claim |
| `test_evidence_invocation.py` | closed environment-to-identifier projection | synthetic mappings, no provider API claim |
| `test_evidence_javascript.py` | parser plus real Git/store/MCP component projection | no npm/Yarn/pnpm execution or registry claim |
| `test_evidence_mcp.py` | dispatcher abuse tests and real stdio child-process protocol launch | in-memory `serve` tests are component evidence; process tests prove stdio/import/PATH |
| `test_evidence_model.py` | real persistence, atomic replacement, hostile readback, schema and budgets | patched `os` calls prove error handling/ordering where the filesystem owner is not claimed |
| `test_evidence_policy.py` | pure closed policy grammar, matching and bounds | no repository acquisition claim |
| `test_evidence_repository.py` | real Git objects/plumbing, private files, collection/store | subprocess wrappers used for counting/corruption limit those cases to orchestration/parser rejection; neighboring real Git tests prove plumbing |
| `test_evidence_target.py` | real Git B/H/P/T collection, v5 persistence/readback, target-context MCP projection and bounded omission | controlled temporary commits prove repository/evidence contracts; no model use or GitLab policy authority is inferred from T |
| `test_gitlab_provider.py` | local TLS provider transport, real Git fetch/object reads, full read-only review preflight through real store/config/stdio/subprocess | local peer and synthetic child sit beyond production owners; actual OCR selection is separately qualified |
| `test_install_local_artifact.py` | exact requirement/hash generation unit policy | monkeypatched hash/metadata inputs do not prove pip installation |
| `test_installed_policy_e2e.py` | clean wheel and sdist-derived wheel, isolated imports, private files, real Git and stdio MCP | package installer/venv are real; no OCR model claim |
| `test_integration_contracts.py` | static public example/workflow/rules contracts | “integration” here means repository integration configuration, not execution |
| `test_ocr_compat.py` | qualification policy/unit tests; committed evidence validation | mocked GitHub/download responses prove bounds/retries only; hosted and local harness runs prove actual asset execution |
| `test_ocr_result_contract.py` | fixed upstream-result parser compatibility | fixture parsing, not OCR execution |
| `test_operations_docs.py` | static public documentation/workflow contract | no operator or provider execution claim |
| `test_posting_approval.py` | approval policy, exact-SHA request construction, ordering and fail-closed workflow | API owners are replaced; no live GitLab approval integration is claimed because writes are unsafe in tests |
| `test_posting_freshness.py` | current identity, frozen pre-execution tuples, CI-job handoff and bounded local Git ancestry policy | provider snapshots and graph faults are controlled; no atomicity or live GitLab protection guarantee |
| `test_posting_helpers.py` | pure formatting/workflow policy, real Git reads, real local HTTP create serialization and paginated reconciliation reads, real result-file boundaries | mocked GitLab API owner cases prove response/error/workflow behavior only; local peers prove transport/completeness mechanics, not live GitLab semantics |
| `test_posting_no_write_diagnostics.py` | invalid/stale/unavailable handoff classification, cross-job static-status rejection, and static-note gating | captured note writes prove no-write boundaries, not live provider delivery |
| `test_posting_suggestions.py` | pure proof-bound suggestion decisions | fake readers are collaborators beyond the pure decision owner; no Git blob integration claim |
| `test_posting_v11_flow.py` | current normal, partial, stale and approval ordering plus frozen pre-execution tuple handoffs | provider/API doubles prove decisions and payload shape, not live mutation or race elimination |
| `test_provider_failure.py` | strict bounded retry-report v1 parsing and closed provider-neutral reason projection | fixture records prove the toolkit parser only; actual OCR request behavior is separately observed by the compatibility probe |
| `test_python_support.py` | static metadata/CI support range | supported interpreters are proven by the quality matrix, not this test alone |
| `test_quality_script.py` | real synthetic Git history for Gitleaks range plus static wrapper policy | fake scanner proves wrapper invocation/range, not secret-detection efficacy; pinned real Gitleaks runs before push |
| `test_release_authorization.py` | pure authorization rules plus real bounded helper subprocess/filesystem behavior | API response fixtures do not prove GitHub state; release closure requires live readback |
| `test_release_notes.py` | parser and repository changelog structure | no GitHub Release publication claim |
| `test_release_receipt.py` | receipt schemas, descriptor-safe files, release workflow policy | mocked provider requests prove request sequencing/parsing only; stable closure requires live registry/GitHub readback |
| `test_result_contract.py` | pure normalized outcome parser | no OCR execution claim |
| `test_review_context.py` | real store persistence/hostile reload and MCP component projection | direct dispatcher is not stdio; stdio proof is installed/full-preflight E2E |
| `test_review_runner.py` | private result/filesystem owner, real child-process launcher, receipt parser; separate wiring tests | patched subprocess/orchestration tests are explicitly unit evidence only |
| `test_review_receipt_v11.py` | hostile v11 review identity, policy capability and historical compatibility parsing | synthetic receipt values prove validation, not authenticated producer truth |
| `test_review_receipt_v13.py` | range and diagram grammar, optional failure accounting, approval neutrality and v14 partial proof | synthetic receipts prove validation; native and installed producer boundaries are covered separately |
| `test_runtime_helpers.py` | config filesystem boundaries and real local preflight HTTP transport; MCP/config parsing | mocked binary and `URL_OPENER` cases prove version/request/error policy only, not executable/network integration |
| `test_testpypi_preview.py` | registry-manifest parser and static workflow contract | fixture index payloads do not prove publication; live TestPyPI/PyPI verification is a release gate |

## v0.9.1 private arguments and qualification evidence

| Boundary | Evidence | Claim limit |
| --- | --- | --- |
| Opaque failure arguments → finalization → DLP → GitLab posting | Paired clean/finding/warning/partial/filtered results in `test_review_runner.py` preserve byte-equivalent finalized artifacts and note bodies; malformed/oversized arguments degrade diagnostics only | Real toolkit parser and posting workflow; GitLab transport is replaced with a capture, not a live service |
| Serialized comment repair and failure arguments | Checksum-verified OCR 1.11.4 and 1.11.5 use a local deterministic gateway; native, serialized and repaired batches preserve fields and anchors, suspect batches fail with original arguments in private failure data | Binary behavior and field preservation, not model judgment |
| Forward-only suite and historical evidence | Complete real no-LLM runs before/after refactoring yield identical JSON contracts; frozen promotion-baseline and historical-independence tests reject missing proof before writes | Historical readback does not imply supported execution of old binaries |

## v0.14.5 adjacent OCR qualification

Complete calendar interpretation is covered by `test_dlp_datetimes.py` and the
matching bounded property family: valid/invalid clocks and offsets, continued
tokens, leap days, Unicode decimal scripts, encoded display views, contact intent
and independent neighboring sensitive material. Extended independent seeds
exercise 1000 examples per property; measured module coverage is not a substitute
for the causal corpus replay and protection-loss classification.

| Boundary | Evidence | Claim limit |
| --- | --- | --- |
| Live and frozen consumed contracts | Immutable evidence through 1.13.4 remains independently readable; 1.13.5 measures omitted/zero and exact tool limits against real rounds and native manifest fields; verified Linux amd64 and Darwin arm64 base suites pass | Controlled model peer, not configured-model acceptance |
| Optional native handoffs | `test_native.py`, `test_native_context.py`, `test_gitlinks.py` and federation `test_ocr_qualification.py` passed 111 checks per adjacent Darwin binary with platform-specific official digests; pure capability gates reject unseen versions | Real OCR, MCP, filesystem, Git and toolkit consumers; no paid model or live forge |
| Diff recovery, paths and anchors | `test_native_paths.py` checks missing/mixed/all-found reads on both patches; 1.13.5 additionally exercises delimiter paths, rename/copy output paths and new-side blank-line anchors | Actual Git and OCR; copied destinations may be selected as new files; no claim of upstream copy-header classification |

Hosted scheduled-workflow execution, clean installed toolkit qualification and
the admitted actual-model diagram are separate final release gates.

## Shared reporting and local output

| Boundary | Owner and entry point | Evidence | Claim limit |
| --- | --- | --- | --- |
| Provider-neutral reporting | `reporting.model.report_from_result` and shared pure formatters | `tests/reporting/` exercises outcome, invalid admission, coverage recovery, mandatory action counts, snapshot isolation and forbidden forge dependencies; existing posting and approval tests preserve GitLab behavior | synthetic execution facts stand in for the runner's verified output; these tests do not prove OCR or MCP execution |
| Local Markdown delivery | `providers.local.write_local_report` into a real text stream | all admitted findings and code fields, posting-environment independence, fence/control escaping and truthful failure output | proves the output adapter, not standalone CLI acquisition, subprocess execution or debug retention |
| Private report persistence | `providers.local.publish_local_report`; local CLI failure delivery | `tests/providers/test_local_artifact.py` crosses real descriptor-relative exclusive atomic file publication, permissions, hostile targets, output collisions, partial-render failure, destination races and same-user ancestor replacement | proves filesystem delivery, not OCR/model execution |
| Installed standalone execution | installed `ocr-ci review --local` through the common runner and finalizer | `tests/test_installed_policy_e2e.py` invokes `tests/providers/installed_local_review.py` for direct wheel and sdist-derived wheel; real immutable Git, subprocess, built-in stdio MCP, optional external MCP, polluted CI identity, admitted JSON/Markdown parity and forged mandatory-usage rejection | synthetic OCR process is beyond the real toolkit launcher; proves installed toolkit boundaries, not actual OCR protocol compatibility or model judgment; actual OCR evidence is recorded separately below |
| Reasoning configuration and wire shape | shared provider configuration -> actual native OCR -> capture-only HTTP peer | configuration/preflight conflict and protocol tests; checksum-verified OCR 1.11.6 current qualification checks unset, none and high for OpenAI and Responses with preserved siblings, on Linux amd64 and Darwin arm64 | deliberate HTTP rejection prevents model execution; provider acceptance and application remain untested |
| Review progress | `review_progress` observes phases, dispatch selection, evidence calls and private file checkpoints | Growing and interrupted trace, timing parser parity, native local reuse and Analysis, installed GitLab review, on/off parity, SIGTERM, terminals, Linux pipes, full and closed sinks, stale ticks and timer failures | Unsafe transports stay silent. Checkpoints cannot establish final coverage, Analysis completion or remaining time. |

The local debug boundary is exercised by `tests/test_review_debug.py` through
real private files, descriptor-pinned directories, atomic journal publication,
capture bounds and hostile targets. `tests/test_review_trace.py` and its bounded
fuzz properties exercise run/range/chain identity, source and whole-record output
caps, hostile filesystem objects, malformed types/Unicode and exclusion of native
replay/reasoning fields. `tests/diagrams/test_native_context.py` crosses the actual
qualified native process, MCP, trace capture and cleanup with a controlled model
for combined, per-file and fallback grouping, fresh rounds, renamed/deleted/filtered
files and unchanged staged/unstaged/untracked work. Cases cover both diagram
formats, cross-group reads and a single submission; absent or error-text source responses
preserve findings. These controlled-model cases prove wiring, not natural model
choice, source-context sufficiency or semantic graph correctness.
DLP observer tests compare both the complete
projection and the number of production checks, proving no diagnostic rescan.
The installed wheel/sdist scenario compares normal/debug exit codes, JSON and
Markdown for clean, finding, warning, partial, budget, DLP-filtered, forged-use
and subprocess-failure results, including an actual SIGTERM to the synthetic
OCR child. The external OCR collaborator is synthetic in
that matrix; actual OCR qualification and model judgment remain separate gates.
Injected late write failures prove error handling, not operating-system fault
frequency or durability after host failure.

The v0.10.0 hosted matrix initially passed 1694 tests per platform and identified
two stale environment-inventory expectations for the new controls; their exact
default entries are synchronized without removing the inventory assertions.
The v0.10.0 real-OCR evidence reached
`compatibility/evidence/ocr-1.11.9.json` in bounded hosted run `34710401633`.
It preserves older snapshots and freezes the 1.11.7 pre-Rego epoch. The current
recommended candidate is indexed by `compatibility/ocr-support.json`; its exact
qualification evidence is linked there.

## v0.13.0 / #264 protected-policy authority evidence

The v0.12.x receipt-v10 and evidence-v4 rows above are historical evidence for
their released contracts. They do not prove the current v11 B/H/T/P identity
or evidence-store-v5 target-context boundaries. The following assertions are
the #264 producer-to-consumer regression map; release qualification and live
provider/write readback remain separate gates.

| Producer and production entry point | Required observable result | Repository evidence | Test-double boundary and non-claim |
| --- | --- | --- | --- |
| Authenticated GitLab snapshot and detached-MR preflight -> `review_runner` | Absent mode selects `auto`; source H and current MR diff base/version B remain distinct from actual target T and policy P; protected T uses itself, unprotected T may use only same-project protected default P; explicit `required` and `unprotected` keep their own behavior; missing, synthetic, stale or contradictory identities stop before model execution | `test_gitlab_provider.py`, `test_pre_execution_status.py`, `tests/providers/test_local_review.py`, `test_review_runner.py` | Local TLS and synthetic OCR peers exercise toolkit acquisition, subprocess ordering and closed diagnostics; they do not prove a live GitLab project's branch governance or model judgment. `--local` must not start GitLab selection. |
| Immutable Git collector -> evidence store v5 -> built-in MCP | B..H deltas remain authoritative; bounded actual-target T code/dependency context has `target_repository` trust and cannot replace B/H/P, evict their budget, prove absence or authorize policy; historical v4 stores remain readable without inventing T | `test_evidence_target.py`, `test_evidence_model.py`, `test_evidence_mcp.py`, installed package E2E | Real temporary Git objects, file readback and stdio establish toolkit storage/query behavior; they do not prove the model used T correctly or infer target-branch merge safety. |
| Finalizer -> receipt-v11 hostile parser -> posting readback | Closed project/MR, diff, actual target and protected-policy identities stay separate; contradictory tuples, absent receipts in GitLab CI, and old v9/v10 authority are rejected for new current publication. Historical receipts remain parseable and standalone direct posting remains explicitly lower trust without guessed upgrades | `test_review_receipt_v11.py`, `test_posting_v11_flow.py`, `test_review_runner.py` | Fixture receipts prove exact parser/policy behavior, not authenticated remote identity or an atomic provider write. |
| Authenticated live recheck and bounded Git ancestry -> provider publication and separate approval gate | Stale B/H/T or authority blocks current-result writes; same protected P branch may advance only with proven fast-forward while captured P stays immutable; a newly fetched shallow tip receives one depth-128 history refresh; rewrite or unprovable ancestry blocks; unprotected T never approves; prior bot approval is not automatically removed | `test_posting_freshness.py` includes a real remote advance after checkout; `test_posting_v11_flow.py`, `test_posting_approval.py` | Provider/API doubles prove decision ordering and no-write behavior; the temporary Git remote proves ancestry acquisition. Read-before-write retains a race; no live GitLab mutation, approval reset or merge-policy guarantee is claimed. |
| Closed pre-execution status v5 and posting diagnostics | Note-capable setup/preview stops carry the authenticated v11 B/H/T/P tuple and revalidate it before writes; setup also requires exact captured P. Unavailable diff, stale or invalid handoff, and receipt-less generic/schema/provider errors stay job-local; a green advisory job does not imply OCR ran; local review remains platform-receipt-free | `test_posting_no_write_diagnostics.py`, `test_posting_v11_flow.py`, `test_pre_execution_status.py`, `tests/providers/test_local_review.py` | Synthetic identity and note capture prove text and mutation gating, not a live pipeline's delivery or OCR model execution. Published draft IDs do not prove visible-note rollback. |
| GitLab example mode selection | Copying a mode's variable entries over overlapping main-file values selects the intended profile; a standalone `include` cannot override those main values under GitLab merge precedence | `test_operations_docs.py`, `examples/gitlab/README.md` | YAML and documentation checks prove the example route, not a hosted project's variable precedence or pipeline execution. |

Documentation regression assertion: future edits must keep B, H, actual T and
protected P distinct in this matrix, the [strategy](toolkit_strategy.md),
[governed federation contract](governed_federation_contracts.md), and public
[decision flow](../review-decision-flow.md). A receipt v10 or evidence v4
historical readback must never be described as authorizing current v11
publication or supplying T records.

## Unsafe or nondeterministic external boundaries

The suite intentionally does not perform live GitLab comment, discussion, cleanup, or approval writes; live GitHub issue/release mutations; or PyPI publication. Their tests prove closed payloads, ordering, fail-closed decisions, transport serialization, and receipt parsing. Release completion requires independent live readback as defined in `docs/release.md`.

Likewise, a deterministic local LLM gateway proves OCR request/result integration but cannot prove general model judgment. The one OCR 1.9.4 release run exposed an actual MCP argument-shape incompatibility and never read `review.merge_request_context`; its four code findings therefore do not qualify matching, contradictory, absent/ambiguous, or objective-defect intent calibration. Corrected real installed stdio summary/list/get paths prove transport and queryability only. Model-dependent intent calibration remains a named future qualification item; no mock-selected finding can close it.

### OCR 1.11.3 diagnostic and publication evidence

| Requirement or boundary | Production owner and entry point | Required observable result | Evidence | Double boundary and claim limit | State |
| --- | --- | --- | --- | --- | --- |
| Exact OCR 1.11.3 compatibility contract | compatibility gateway -> hosted Linux binary -> reviewed evidence promotion | 1.11.2 contracts and ten-extension language probe remain stable; official assets and adjacent release metadata agree | hosted run 33725971286; checksum-pinned `compatibility/evidence/ocr-1.11.3.json`; independent Darwin arm64 checksum/version readback; adjacent source audit | deterministic qualification proves consumed wire, structural, and selection contracts, not provider-backed finding quality | proven for exact qualified OCR contract |
| Raw traffic capture cannot be inherited | review owner -> preview and actual OCR child environments | `OCR_RAW_LOGGING` is absent from both children while other provider configuration remains available | subprocess-boundary regressions in `test_review_runner.py` | child doubles prove exact environment projection; no provider request is made | proven |
| Additive failed-tool diagnostics cannot erase useful review signal | OCR result -> diagnostic parser -> action receipt v3 -> DLP -> receipt v8 -> posting transaction | absent, malformed, hostile, non-zero, and contradictory diagnostics retain valid findings, summary, manifest, and posting; details are bounded redacted console-only data; completed toolkit evidence remains authoritative | hostile parser, local/provider finalization, DLP, formatter, approval, and actual posting-workflow regressions across `test_review_runner.py`, `test_posting_helpers.py`, and `test_posting_approval.py` | synthetic OCR results and mocked/local GitLab writes prove toolkit control flow and payloads, not upstream tool success or live GitLab semantics | proven for deterministic toolkit policy |
| Decision diagrams stay aligned with executable contracts | public documentation -> runtime/test owner comparison | canonical Mermaid flow distinguishes integrity errors from additive warnings and separates publication from later-action eligibility with stable terminal colors | `docs/review-decision-flow.md`, fenced/static structure contract tests, and holistic source review | static diagrams explain implemented decisions; they do not replace runtime validation or a renderer | proven when release gates pass |

| Mandatory evidence rejection and private retention | `review_runner._finalize_ocr_result` -> atomic result transform -> `ocr_result.load_ocr_result` -> `posting.workflow.post_results` | explicit zero and unavailable counts have closed distinct facts; invalid telemetry remains an integrity error; rejected private retention has no successful report; admitted local retention emits only the safe projected report alongside marked raw JSON; the marker blocks receipt-less finding publication and approval | `tests/test_review_rejection.py`, `tests/test_posting_no_write_diagnostics.py`, and preservation/real action-receipt wiring cases in `tests/test_review_runner.py` | real atomic filesystem, parser, hostile readback and posting policy; current no-write error delivery is covered by posting regressions, while orchestration tests double finalization and do not claim model execution truth | proven for toolkit admission and persistence |
