# Security and trust model

The toolkit bridges repository and forge content, OCR and its LLM provider,
operator configuration, governed MCP upstreams, CI secrets, and publication APIs.
No input becomes safe merely because a trusted pipeline acquired it.

One runner-owned immutable B/H range is proved before range-dependent evidence
and independently matched to native requested/resolved/exact-range fields at
admission. Complete coverage does not prove range identity. Current ordinary and partial result receipts bind that claim; frozen v9–v13 and v15 remain historical readback and
pre-execution v5/v6 keep their unchanged embedded review tuples. The v7 hard-evidence
budget status uses the existing v11 review tuple and carries only closed numeric
resource facts, without a review result or approval authority.

The optional [typed diagram](diagrams.md) has a separate run-bound private output
collector. It accepts no destination or provider-write authority. Whole-unit DLP
checks original labels, conditions and paths alongside immutable source validation;
loss of a sensitive condition omits the complete candidate. The renderer accepts
only admitted types and owns all Mermaid syntax. Optional construction, MCP,
source, cleanup and rendering faults cannot change review health or authorize an
action. This recovery does not bypass mandatory evidence/range gates or atomic
rejection of a malformed persisted result. [Automatic approval](operations.md#automatic-approval-lifecycle)
can discount verified optional diagram failures and qualified missing-file
or past-end reads. Receipt v16 preserves the original failed-call count.

## Threat model

Protected assets include immutable review identities (source H, current MR diff,
actual target T, and policy authority P), coverage and finding integrity,
private evidence/context/result/session data, registry and receipts,
forge/LLM/MCP credentials, external-object confidentiality, and publication and
approval state. Local audit assets also include selected source snapshots,
private origin locators, the state authentication key and exact expectations.
Release assets include protected authorization, distribution bytes, provenance
and immutable publication receipts. Repository maintenance also protects canonical
qualification issues and existing qualification evidence or changelog fragments.

A contributor can control repository content, merge-request metadata and
discussion text, including tool-like instructions and crafted references. Public
issue authors can copy qualification markers; their text cannot authorize a
privileged workflow to edit or reopen their issue. An MCP upstream controls its
live descriptions, schemas and responses, but its description and input schema
are not authority: the operator-owned registry supplies the model-facing interface.
An operator controls the reviewed registry, credentials and selected protected
policy. A compromised runner or same-user process remains a host-level threat
outside the toolkit's process-isolation guarantees.

The main trust transitions are:

1. Immutable Git objects and authenticated provider identities cross closed
   bounded parsers. The actual MR code target and protected policy authority
   remain separate; a source branch, arbitrary protected branch, or synthetic
   merge commit cannot stand in for either.
2. Optional metadata and protected-policy discussions/remediation/CI outcomes
   cross normalization, stage-specific DLP and owner-only storage.
3. Repository evidence enters the mandatory internal MCP. Operator registry
   cannot remove, replace, rename or shadow that server.
4. Optional external tools cross the toolkit-owned federation gateway. OCR sees
   only frozen `server__tool` aliases through a fixed private relay; upstream
   credentials never enter OCR configuration or arguments.
5. OCR output crosses result validation, publication projection, stage-aware DLP,
   cleanup, a versioned review receipt, current-MR freshness checks and the
   provider posting transaction.
6. An explicit local `dlp-audit` command captures selected immutable Git objects,
   files or stdin into bounded private state, then passes one file at a time to
   a trusted installed scanner worker. Corpus input cannot select an executable,
   import path, output destination or exception policy. This path has no OCR,
   forge publication or approval capability and is not an automatic CI scan.
7. Local review delivery crosses independently checked result/stderr paths and
   a fresh report destination. A pinned parent and exclusive owner-only
   publication prevent report overwrite or redirection through a replaced path.
8. Release candidates cross authorization executed from the protected
   predecessor, exact reviewed commit/tree/check identities, reproducible builds,
   registry verification and environment-bound publishing. Candidate source
   cannot supply the policy that authorizes its own privileged publication.
9. Qualification issue reuse requires an exact first-line version marker and
   GitHub-controlled authorship by the repository's individual owner or the
   verified Actions bot. Membership associations and marker text alone grant no
   authority. Generated promotion outputs reject conflicting existing content
   before any pin is changed; exclusive creation protects new destinations.

### Runtime trust boundaries

The following checks also apply when changing a parser, transport, renderer or
approval adapter. Each row describes a property to preserve across upgrades.

| Untrusted input or decision | Required protection |
| --- | --- |
| Git tree and diff size | Bound bytes and records while consuming the stream. Stop and reap the child on overflow or timeout. |
| Review selection and exclusions | Compare selected and excluded entries to the immutable diff. Excluded or unaccounted changes prevent automatic approval. Recheck the reviewed identity at posting. |
| Interrupted local review | Authenticate the private checkpoint and bind it to its original baseline, range, review inputs and preview. Recheck each completed group's dependencies before excluding its files from another model request. Preserve the incomplete outcome of the interrupted run. |
| Native session trace | Bound input, record size, record count and retained diagnostic output. Verify the source identity and terminal record before trusting group observations. An incomplete trace requires fresh review. |
| Live file progress | Read only a stable snapshot of the private session bound to this run. Expose aggregate checkpoint counts without file names, content or native error text. A prefix cannot authorize reuse, publication or approval. |
| Provider billing errors | Bind diagnostics to the failed request. Expose a recognized category, counters and a validated reset time. Keep raw provider messages and private native traces out of published diagnostics. |
| Analysis in a partial Git clone | Disable lazy fetch and Git transports in the native Analysis process. A missing object can limit the investigation. It cannot authorize contact with the configured remote. |
| MCP tool discovery | Bind the exposed description and argument contract to operator policy. Live server metadata cannot add a model-facing capability. |
| Results from multiple MCP servers | Track the origin of delivered material, including cached replies. Check arguments before dispatch to a different destination. |
| Structured results and tool metadata | Apply publication checks to external keys, values and exposed metadata, including material absent from the visible prose. |
| Destination hostnames | Use one unambiguous host identity for registry admission and transport authorization. Reject names whose interpretation can change between the two. |
| External context sent to the model | Check bounded decoded representations at acquisition, store readback and delivery. A harmless display transformation cannot confer disclosure authority. |
| Rendering with semantic DLP disabled | Keep destination validation, inert Markdown and presentation bounds active. Retain the disabled-mode warning and block automatic approval. |

### External contributions and the software supply chain

A fork author controls the proposed tests, build backend, workflow steps and scripts they invoke. Read-only token permissions limit GitHub API operations. The job can still read its checkout, accessible base caches and inherited data, write logs and artifacts, and contact the network. Keep base caches free of private packages and credentials. Review the exact revision before approving hosted fork CI. Privileged jobs build from reviewed source and bind downloads to their own authorized run. Release authorization, registry environments and the site dispatch credential have separate owners.

Merging a contributor's change into a branch in the main repository changes its trust context. Before introducing a protected intake branch, restrict each publishing environment explicitly to `main` and isolate cross-repository dispatch credentials. A deployment rule permitting every protected branch would also permit a newly protected `dev`. Check the ruleset, required checks and actual token permissions on a fork PR and on promotion to `main`.

The GitLab example pins the official Python image from Docker Hub by its multi-platform manifest digest. The runner starts that image before verifying the OCR binary or toolkit package, so protected job credentials still depend on the trusted image publisher and runner. The example uses an OCR binary for `linux/amd64` and requires a runner with that image platform. The maintainer checks the digest monthly and when a security fix is available, verifies the official `linux/amd64` manifest, and exercises the installed toolkit before changing the pin. The configured Dependabot ecosystems do not update this GitLab YAML pin. [Docker image pinning](https://docs.docker.com/build/building/best-practices/#pin-base-image-versions).

### Local GitLab telemetry

The operator chooses a trusted local `glab` installation, authenticated context and private state directory. A person who can write an MR, note, reaction or project setting can influence observations. Those inputs cannot grant collection access, publish a finding or approve an MR.

| Boundary | Controls and residual exposure |
| --- | --- |
| GitLab session → collector | Requests use the same local executable, working directory and credential context. Responses cannot select a new host for an authenticated request. Collection checks the instance and project identities, pins the numeric bot identity, and interprets supported bot publications. Missing permissions and incomplete history affect coverage. |
| Review → MR audience | The optional model field binds the native selection to the configuration of that run. The receipt and publication checks admit the bounded identifier and apply DLP. Readers of the MR can see the published identifier. A model alias does not attest to the provider's underlying deployment. |
| Project settings and catalog → cost estimate | A project with historical usage that needs a model can trigger a read of the exact default-scope variable. GitLab returns visibility flags together with the value. The collector checks them after receiving the response and discards protected, masked, hidden or inadmissible values before storage. The pricing request uses the operator-configured HTTPS catalog and its own credentials. It sends no MR text or GitLab token. The report distinguishes the recorded run model from a later project setting and reports missing coverage. |
| Snapshot → local files | Collection normalizes notes before persistence, including the private per-MR progress journal. Resuming verifies the authenticated account and observation scope. Owner-only directories and files, checked directory descriptors, exclusive locking and atomic replacement protect the snapshot and report outputs. The snapshot and ordinary HTML can identify people, projects or MRs. Storage is plaintext. Copies from another operator require a trusted transfer and source. A process with the same user privileges can modify or read these files. |
| Snapshot → browser | Sorting and chart inspection use static embedded code and local data. Rendering works offline. Dynamic text is escaped, and MR links are checked against the saved HTTPS instance, project path and IID. Following a link contacts GitLab. Anonymized HTML omits MR links and uses local labels. Aggregate counts and small cohorts can still identify a team or an event, so all report variants remain private. |

[Collection, cost coverage and private file handling](telemetry.md)

### Static declaration parsing

Static .NET inputs are hostile repository data. XML construction rejects DTDs,
entity declarations and external entities, with independent 1 MB input, 32-level,
4096-element, 32-attribute and 4096-character scalar bounds. Fact construction is
capped at 512 per source. Composed XML locations use fixed-size semantic digests;
all .NET parsers enforce a cumulative UTF-8 fact-payload budget before retention:
at most 1 MB and 16 times source bytes, with 1 KiB headroom for small inputs.
A non-expanding Expat prepass enforces the per-element attribute bound, including
namespace declarations, before the namespace-aware parser can multiply URI copies
across attribute names. Both passes refuse DTD/entity features. The second pass
preserves namespace validation and charges expanded names, attributes and text
before tree retention. These limits bound retained construction and namespace
fanout; Expat's temporary raw dictionaries still consume input-proportional memory,
so the construction budget is not a total-process memory limit.
Exhaustion explicitly degrades completeness rather than proving absence or a
unique central version. These are construction bounds, independent of the later
store admission and persistence limits. JSON has independent duplicate-key, type, nesting,
scalar and traversal checks. MSBuild expressions/imports remain unevaluated;
no build, restore, configuration-file credential read or network resolution is
available. Ambiguous central declarations do not become effective versions.
These parser bounds supplement the shared immutable Git, optional fact, private
store and DLP controls; file type supplies no confidentiality exception.

### Operator and execution assumptions

The operator selects model/metadata endpoints, credentials, the installed OCR
executable and optional upstream identities. Repository text cannot select those
resources. URL syntax, protocol normalization and native routing capability are
separate checks: a syntactically valid queried inference URL needs exact native
query-preservation qualification before review. The toolkit's independent
metadata client may use an explicit queried URL and sends the configured model
credential/headers to that operator-selected endpoint.

The binary version probe inherits the process environment and its current HOME. Standalone preflight and the early Analysis or ChatGPT capability probe use the operator HOME. Diagram and gitlink fallback probes run after review setup has selected the private session HOME. Before launching the OCR preview and model review, the toolkit removes `OCR_RAW_LOGGING` and consumes
`OCR_ANALYSIS` and `OCR_ANALYSIS_MAX_TOKENS_BUDGET`. The child inherits the remaining operator environment subject to [local Analysis Git settings](#local-analysis-git-settings). Its fresh private HOME isolates session/configuration files;
it does not clear environment variables or sandbox the executable. Gateway
credentials stay out of OCR configuration and arguments, but corresponding
operator variables can remain in the inherited environment. Trust the installed
OCR process with that environment. Native ChatGPT deliberately shares its
validated persistent auth directory for refresh and locking.

Local recovery on macOS verifies the complete installed asset against the packaged
Darwin asset inventory and selects a packaged Apple launch requirement by SHA-256. The same supervisor requires affirmative kernel AMFI flags for active enforcement and third-party constraints, then runs a sealed system control with fixed arguments, an empty environment and no repository working directory. It requires the control to exit successfully without the constraint and to be killed with the image constraint. An unexpected result stops the invocation before handing data to OCR.
The kernel checks the signed code-directory identity at each launch from the
installed path, including a retry after native resume refusal. This binds the
executable across a concurrent replacement between verification and launch.
An isolated toolkit subprocess holds the native process group until cleanup finishes. It sends the requested environment through a private socket, enforces the image requirement at the installed path, and retires surviving group members when the launcher exits.
Completed file history uses the verified installation and confirmed previews.
Only native session continuation requires its own recovery handoff. See [cost and safety checks](review-limits.md). An unsupported asset or OS cannot enter protected macOS recovery. Linux
recovery uses the same private verified copy for preview and model work.

HTTP controls belong to each client. Preflight, snapshot, discussion and CI
acquisition reads reject redirects. Posting permits same-origin HTTPS
GET/HEAD redirects only on reads without a shared deadline. Mutations
reject redirects and are attempted once.
Federation additionally disables cookies and ambient proxy trust. The external
native model client has its own qualified protocol/transport contract; a forge
User-Agent setting changes none of those boundaries.

Live branch protection, eligible approvers, protected-secret availability,
publishing environments and OIDC policy remain deployment prerequisites. Source
review establishes the toolkit's checks, not that those external settings are
currently enabled. External services still own object authorization. See the
[GitLab prerequisites](gitlab.md) and [release contract](release.md).

Mandatory evidence snapshots and category indexes scale with the exact immutable
range inside absolute record/byte bounds. Optional typed facts have a separate
bounded pool; actual-target facts are admitted afterward. Serialization checks
UTF-8 bytes during construction, and target batches account incremental cost
before a final atomic validation. A genuine record, byte or entry overflow stops
before the model. Its private v7 status binds B/H/T/P; a GitLab diagnostic note
requires fresh identity, contains no paths or source text, and preserves old
findings without approval or thread cleanup. Corruption and unknown failures do
not become budget diagnoses.

Ordinary GitLab review coverage is independently bound to the same immutable range.
The toolkit derives every changed path from Git, freezes repository selection
inputs, and requires native preview-selected and preview-excluded records to form
an exact disjoint partition with closed reasons. Native manifest identities and
reasons must reproduce that partition. If a qualified native version omits a
previewed gitignore exclusion, posting requires a separate selection proof and
counts the excluded path. The ordinary receipt carries only path-free counts,
reason totals, and a digest; posting rebuilds them before writing. Any exclusion,
including committed ignore rules, unsupported files, binaries, deletions, size
limits, secrets, provider directories, defaults, or user exclusions, blocks
automatic approval while preserving publication of the safely reviewed subset.
Any reused native work blocks a new automatic GitLab approval and preserves
prior finding threads.

Do not import a runner's local history into another job. Two matching
downloads by MR ref and job ID can both come from the same untrusted
producer. A job name, a successful pipeline and a matching commit alone
cannot establish which configuration, executable, rules or provider ran.
Artifact readers can also learn which files had findings if they can
reconstruct file identities. Keep completion records private, including
their finding flags. Never export the local signing key or re-sign downloaded
state with a new runner's key.

[Experimental GitLab reuse](gitlab.md#experimental-file-reuse) assumes a
trusted CI configuration, runner and dedicated bot token. Separate HMAC
domains bind settings, the current private result and the job inventory.
Anyone holding the token can produce valid inventories. A successful job
alone does not establish that the job definition was trusted. Rotating the
token invalidates prior inventories. The artifact discloses path membership
to readers able to enumerate the diff. Grant access accordingly.

Before publication removes a finding, verified comment positions can
qualify unrelated clean files. Every original finding must map to a
verified group. With governed MCP the entire publication must pass before
new history can be recorded. With context off or metadata, GitLab admits only singletons without reads of other diff paths or
tool replays and removes every original finding path. Unattributed
losses and warnings prevent export. No new fields identify hidden
findings in the artifact. Partial publication still blocks approval.

Metadata reuse binds complete normalized MR fields and the author to the
signed settings. Posting rechecks these inputs at the exact reviewed head.
Enriched recording uses a separate inventory domain. It binds the admitted
MR metadata, policy, selected CI results, discussion snapshot and native
group evidence. The verified executable identity stays local to the job
in all three context modes. The cross-job comparison uses the signed file
partition, group inputs and confirmed preview. These checks do not prove
that a different OCR would group files or report findings identically.
For [new paths](reuse.md#adding-files), the history comparison separates
the added inventory and category counts from shared evidence. The review
receives the original evidence. The earlier partition must match after
removing the newly selected Git additions. Each signed transition that
extends the inventory is checked against the corresponding Git trees.
A signature authenticates recorded work. It cannot establish that the
old result applies to a new runtime interaction. Even an unchanged
document mentioning paths and symbols can mislead the dependency estimate.
Local completed work also survives compatible OCR updates. Native session
continuation still checks the original OCR version.
Only the authenticated private handoff links review to post
within a job. Public artifacts expose group membership through keyed tags,
counts and origin metadata. They omit raw paths, credentials and text.
For verified singleton searches, the artifact can include pairs of keyed
tags for the first and last eight ASCII characters of a default literal
query. They reveal equality within the same history scope and the number
of distinct pairs. No query or result text is exported. A flag can also
indicate a verified read outside the diff. Every signed transition requires
all edits to be selected paths. The old and new blobs of those edits share
a 128,000-byte search budget. A possible match in either version,
non-ASCII or binary input, changed Git attributes or incomplete evidence
prevents transfer of the affected search. The selector checks group
dependencies again after this exclusion.
Posting checks both listings for the exact expected additions. A confirmed
deletion can remove only the bot's standalone summary for the same head and
diff version from the expected snapshot. All other prior threads must match.
Only an unchanged position with a proven original anchor
can survive a head projection. An unsupported or unconfirmed transition
cannot establish eligibility. The runner stages the complete inventory
privately and links it into place without replacing an existing entry.
A filesystem without hard-link support cannot export history.
Context-off partial inventories bind the parent signature and identify
carried path hashes separately. Their clean set cannot grow. Review and
posting independently verify every link back to the original full job.
Reaching a time or size limit never authorizes a truncated chain.

A partial inventory may include a flat map of earlier bodies keyed by
their original MACs. Only a signed parent pointer can select a copy.
The verifier recomputes its MAC in the same domain and checks scope,
job identity, unique successful pipeline and local and remote ancestry.
A copied record can stand in for a job that only passed through retained
results. Its later removal or replacement alone does not revoke the copy.
Direct parents, full baselines, active result origins and enriched records
with findings or unlinked threads still require live jobs and artifacts.
Copies preserve the original timestamps and observations. If the combined
artifact exceeds the page limit, the writer omits copies and the next
walk downloads required records separately.

A diagram reference to an omitted path stops delivery.
The owner cannot qualify for a later skip. Enriched GitLab history may
retain keyed path tags for its verified reads of other selected files at
the current head. These observations can require additional review and
never grant completion credit. Only the verified diagram
instructions can be removed from the comparison of the actual overview.
With external MCP, the scope additionally binds the operator registry and
its selected credentials by keyed comparison. Posting verifies this binding
again. See the [gateway history rules](engineering/governed_federation_contracts.md#result-caching)
for local selection, tool use and failed calls.
Only an explicit protected `--reuse` job with a qualified executable can
skip enriched groups after verifying the complete signed chain, context,
dependencies and second preview. Partial review cannot approve. Analysis
always uses the full selection. Its report grants no completion credit.
For one-shot Analysis the verified control label is excluded from primary
context and checked separately at posting. Any newly published Analysis
note must match the confirmed ID, bot author and body for history export.

The current job must establish its own immutable selection, policy and DLP
decisions. A local exclusion does not count as a native completion or a
verified CI reuse event. Posting rejects local reuse results and CI
requires a current receipt. An earlier receipt cannot authorize publication,
cleanup or approval in a later job.

GitLab Runner may externalize checkout credentials and Git settings through an
unconditional `include.path` in the direct checkout's local config. Runner
owns that configuration. Its settings grant no authority to select fewer files
for review, mark a partial review complete, or publish configuration values.
For an ordinary GitLab MR in this layout, preview and native review use a
private Git directory with HEAD and index derived from the reviewed commit.
The view uses local objects, disables Git transports and lazy fetches, and
imports only the direct case-sensitivity setting and bounded checkout metadata
for attributes, exclusions and shallow history. The external config is outside
this projection. This boundary governs Git selection; the Runner and the OS
account executing the job remain trusted.

<a id="local-analysis-git-settings"></a>

For ordinary local Analysis, preview, evidence startup and review share one
Git environment with transports and lazy fetch disabled. The toolkit can
omit an entire `GIT_CONFIG_COUNT` batch of up to 99 entries from that child
environment. Only HTTPS-scoped `credential` settings for `helper` and
`useHttpPath`, and `http` settings for `proactiveAuth` and `followRedirects`,
qualify. Mixed, incomplete and unsupported batches stay intact for native
checks. The parent environment and repository configuration are unchanged.

Local Analysis can isolate a linked worktree after checking its gitfile,
administrative directory, reciprocal backlink and common Git directory.
The toolkit pins directory identities and bounded pointer contents, refuses
symlink traversal, and rechecks the inputs before and after native execution.
Only the verified common object directory supplies the private alternate.
Nested alternates, linked config includes and ambiguous routing stop isolation.
The Runner exception above is limited to direct checkouts. Workspace snapshots
still require a direct checkout.

Review checks the projection again after OCR returns. Before a GitLab write,
posting independently reconstructs selection and checks coverage. Missing
proof stops publication; a proven exclusion blocks automatic approval.
Conditional includes and changed gitlinks retain their separate restrictions.
When hardening expands a check to another MR type, qualify both ordinary Runner
layouts (with and without an include) through review and posting. Include a
tracked, ignored change so the test observes partial coverage as well as a
successful review. This guards against denying routine reviews or silently
approving work that OCR skipped.

Changed Git submodule pointers are a separate repository-coverage boundary.
For an exact capability-qualified OCR version, the toolkit compares complete before/after Git
trees, the explicit unfiltered diff, and the ordinary-file projection before
the model runs. It reads `.gitmodules` from immutable blobs without using its
URLs, freezes process-local Git overrides for preview and production, then
checks the native manifest against the ordinary files selected by preview.
User and XDG Git attributes are disabled for this projection; repository
attributes remain input-bound across review and posting.
Type transitions, ambiguous moves, unsafe configuration, unknown diagnostics,
drift, reuse, or mismatched manifest evidence stop the review. Neither the
internal evidence MCP nor an external MCP server can grant review coverage for
a skipped gitlink or authorize a finding about its contents. A v14 receipt
states path-free partial repository coverage and blocks automatic approval and
old finding-thread cleanup; the native OCR manifest retains its own meaning.
`post` independently rechecks the original Git trees and selected native work
before a GitLab write. An ordinary item omitted from the native manifest
requires the private producer's witness that records its Git-ignore preview
decision. The review step pins the qualified executable for both the confirmed
preview and production run. Posting checks the full immutable partition and
the recorded size and digest against packaged evidence. When publication
filtering removes the manifest, the witness carries the omitted item digests
and executable version so posting can verify the same exclusion evidence.
The original coverage counts still attest to completed work. This witness has
the same producer trust as the other private selection proofs below. A v6
no-model status contains only closed counts or a
closed unqualified reason, with the authenticated MR identity.
With Behavior/Impact Analysis enabled, the private JSON can contain admitted
report Markdown, status, declared completeness and bounded token counts.
For failed local Analysis the toolkit retains only recognized stop codes,
up to two closed error categories and a budget comparison when available.
Unrecognized strings are discarded. These local diagnostics stay out of
the GitLab handoff. Treat
that artifact as private repository material. Only an explicit `post --include-analysis` can publish admitted report text in the MR. The posting path verifies the HMAC over the report and validated review identity with the current GitLab job token and rechecks DLP before rendering. The standard job uploads no Analysis artifact. Native session paths, raw
observations and traces belong to the isolated execution directory. GitLab
findings, approval and coverage derive from the main review.

In [label mode](gitlab.md#one-shot-analysis), the live event requests paid
work. It grants no source, policy or approval authority. Before dispatch,
`review` writes a private bot draft containing only the request and revision
identities. Keep the bot account exclusive and serialize MR jobs. Report
digests detect edits. They cannot authenticate authors, so the bot identity
and current MR revision are checked separately. Recovery after job loss
uses authenticated provider state and a fresh status-only handoff. Never
reuse the previous job's private JSON or publish all bot drafts in bulk.
See [label cleanup and race recovery](operations.md#recover-a-label-request).

The [isolated plan input](engineering/workspace-analysis-plan.md#what-the-isolated-plan-experiment-established)
selected with `--analysis --plan FILE` sends admitted Markdown to the configured API provider.
Only supply material that provider may process. Plan input, private source
checks, Analysis report admission and final GitLab note checks always apply DLP,
including when `OCR_DLP_ENABLED=false`.

Before signing or saving Analysis, the toolkit checks for the entire plan,
an exact plan line of at least 16 characters, or matching 32-character passages
after whitespace normalization. A match confined to an exact technical token
and its formatting can survive if a different selected and completed file at
the immutable reviewed head contains the same token. The check excludes the
plan path, known alias blobs and copies. Whole-plan matches and matching prose
around a shared token remain protected. Missing proof keeps the strict check.
The toolkit removes quotes at the fragment, block or section level, then checks
the surviving text and rendered variants. It withholds the report if usable text
cannot be safely delivered. Short fragments and paraphrases can still reveal
claims. Inspect admitted text before sharing it.

A single-run listener
binds to IPv4 loopback with an ephemeral credential in the private OCR home.
As with other private session files, protect the operator account from
untrusted processes. The transport uses verified HTTPS with the local trust
store and ignores ambient proxies. It refuses redirects, framing overrides,
streaming overrides and compressed responses. It suppresses remote error
bodies and retains the HTTP error status. It forwards only canonical
`Retry-After` delays or HTTP dates and boolean `x-should-retry` values
from error responses. It never switches native ChatGPT
login to an API key.

Review and Analysis share one listener and its limits for the whole run.
Only a successful nonempty response to a qualified Analysis request enables
the restricted final round. The sole tool must match the complete submission
definition in that run's verified set. The same model and plan checks apply.
It permits eight active exchanges, 4,096 forwarded requests,
16 MB per request, 8 MB per response and 512 MB in aggregate. It allows
ten seconds to receive a request and 300 seconds for an upstream exchange.
These limits do not replace the operator's token budget. The native client
owns provider retries. Session exit cancels outstanding exchanges and
restores the original isolated settings.

The private debug journal retains at most 32 completed, authenticated relay
exchanges in completion order and counts older omissions. Each entry contains
only the route, outcome and observed upstream status when available. Request
and response content, headers, addresses, tool definitions and credentials
stay out of this record. Rejected framing and unauthenticated traffic do not
create entries. No extra relay runs for diagnostics.

If publication DLP removes a finding or warning, the filtered handoff omits
the native manifest. After validating that manifest, the toolkit carries a
path-free proof of selected work or of the full partition. `post` checks the
item identities and either the selected-source digest or the full-partition
digest against immutable Git changes. The full-partition digest covers item
identities, Git fingerprints and selection decisions. Posting also checks the
original coverage before publishing retained findings. A missing proof or a mismatch
with independently checked Git data stops publication. The producer owns the
claim about what OCR observed. The selection digest provides consistency within
the job’s private handoff; the digest cannot authenticate a replacement from a
compromised runner. Filtered results cannot grant approval or remove prior
finding threads. Git diff output is also bounded while the child runs, so
an oversized patch cannot fill temporary storage before the limit is checked.

The `auto` fallback is sensitive to wrong-project source substitution,
retargeting, default-branch or protection changes, stale diff versions,
cross-job handoff replacement, and policy object replacement. It requires
authenticated same-project IDs and bounded provider/Git reads; a locally
available SHA or CI declaration alone is
not authority. A forged persisted receipt cannot fill missing review authority
fields from older versions. Configured federation still carries
confused-deputy and object/tenant authorization risk: DLP and origin checks do
not repair an overprivileged upstream service. These controls do not secure an
untrusted CI job or runner, or an already exposed CI credential.

### Local audit and source interpretation

The [offline audit](dlp-audit.md) treats selected source and persisted state as
untrusted. State resides outside audited roots and Git worktrees, with physical
owner-only directories/files, closed bounded documents and authenticated corpus,
run and expectation identities. Raw snapshots use generated slots and an
authenticated ownership inventory; metadata-only inputs are revalidated before
and after evaluation. Cleanup removes only owned snapshot entries and preserves
original projects. Private manifests retain source locators; diagnostic reports
omit source snippets and matched values.
The [MCP field simulation](dlp-audit.md#mcp-field-names) counts overlaps
only in admitted text. Neither the scanned corpus nor an external tool can
add entries to the installed vocabulary. Audit results cannot relax publication
checks or override independent secret or tool-result registrations.

The serial worker uses a fixed interpreter/module, isolated Python imports and
bounded nonce-framed pipes. Deadlines, byte/item limits and kill/reap handling
bound work and expose omissions. They do not promise an exact RAM ceiling or
isolation from another process running as the same OS user. The trusted worker
inherits the operator environment so production configured-secret checks remain
effective. HMAC keys stored beside private state do not defend against that same
owner replacing the installation or key. Temporary review HOME likewise does
not isolate native ChatGPT credentials: the validated original auth directory is
deliberately linked to preserve OCR's account refresh and locking lifecycle.

Source provenance establishes origin, not confidentiality. Bounded syntax
refinement never executes audited code and does not waive independent checks on
original or encoded sensitive material. Source characters are bounded before
Python parsing; the AST node cap is checked afterward and is not a preallocation
memory ceiling. Application-defined labels cannot manufacture semantic authority
for a quoted or otherwise unqualified literal. Audit evaluation always enables production
DLP, independently of the review-mode switch. Incomplete evaluation cannot become a
clean audit because no hits were recorded. Exact expectation labels never stop
scanning, broaden source selection or authorize publication; complete-population
comparisons remain diagnostic evidence rather than review receipts.

## Governed federation boundary

`OCR_MCP_SERVERS_JSON` accepts only a closed operator registry. Every tool requires
an operator-authored description and closed input schema; undeclared object fields,
open nested objects, untyped array items and argument combinators are rejected.
Unknown fields, legacy passthrough shapes, ambiguous aliases, missing
environment-backed secrets, unsupported schemas, missing allowlisted tools and
collisions fail before model execution. GitLab permits HTTPS upstreams only.
Local review may also use an absolute operator-selected stdio executable with
bounded arguments and an allowlisted environment; there is no shell or setup hook.

The gateway validates all operator descriptions and input schemas before opening
any upstream connection. It discovers and freezes the inventory before OCR and
exports only the operator interfaces. Live upstream definitions cannot add fields,
solicit repository data or alter model-facing instructions. The gateway validates
arguments, their URL-shaped origins, response kinds, and all
byte/item/depth/time/call/run bounds. Outbound arguments and
inbound output schemas and results cross DLP when enabled; operator interface text
crosses DLP before export. HTTPS disables
redirects, cookies and ambient proxy trust; stdio uses toolkit-owned bounded
framing and child-process cleanup. Returned links remain inert. Sampling, roots,
elicitation, OAuth, server-directed headers, generic link retrieval, writes and
resource/media projection are unsupported.

Delivered result strings, including structured keys and values, retain their
source-server provenance. Raw and normalized exact matches and bounded long
excerpts cannot be sent as model-selected values to a different configured server.
The operator schema authorizes the keys in destination arguments. Same-server reuse
remains available. This isolation also applies when generic DLP is explicitly
disabled and follows cache hits and shared-flight delivery. Publication DLP checks
short external structural keys at token boundaries. An operator input schema
may use a common field name such as `version`. That declaration alone no
longer hides a review sentence containing the ordinary word. The
[schema matching rules](engineering/governed_federation_contracts.md#publication-of-mcp-schema-names)
keep sensitive or unknown names, explicit field references and independently
protected data subject to DLP. Actual tool results and registered secrets
retain their own protection even when a spelling also appears in a schema.

The official Python MCP SDK v2 is the primary integration boundary, while the
wire protocol is negotiated independently for OCR and each upstream. Explicitly
qualified SDK v1/v2 peers are supported; SDK major is not a protocol revision.
Unsupported revisions or capabilities fail explicitly.

Upstream services still own tenant/object/field authorization. A tool allowlist,
TLS connection, schema validation, origin allowlist, or `review_read` assurance
does not make an overprivileged credential safe or a lying service truthful. Use
dedicated least-privilege service identities and data suitable for model egress
and OCR-session retention.

The content-free `ocr.federation/v2` receipt records closed per-alias counts,
argument/result DLP gate and reason counts, and cleanup state. Legacy v1
receipts remain readable but do not identify the rejection boundary or reason.
The ordinary receipt reconciles OCR attempts independently with gateway
attempts and terminal outcomes. Used advisory tools, known denied/failed calls,
or accounting mismatch make the run comment-only. Missing, malformed,
unfinalized or cleanup-uncertain federation evidence blocks normal publication.
Result-gate DLP denial means the external context was unavailable to the
review; it is never recast as an OCR finding or public omission.
Unused services and successful `review_read` use do not independently block
approval. Commands, URLs, arguments, results, credentials, paths, identifiers and
raw errors never enter the receipt.

## Review context and legacy migration

The public [bounded review-context contract](review-context.md) defines the
current policy, store, handle, receipt, and cleanup behavior in detail.

The context selector is closed to `off|metadata|enriched`. Current protected
policy v4 supports bounded GitLab discussions, verified remediation threads and
same-revision CI outcomes. The private context store exposes only committed local
handles through fixed internal `context_list` and `context_get`; neither tool has
network, subprocess, arbitrary URL/identifier, search, traversal or write access.

Policy v1-v3 remains parse-only for migration. Safe selectors and budgets still
apply, but legacy `references` never execute. Optional references are skipped;
required references, including references-only policies, create required
degradation and make the run comment-only. The removed adapter environment,
command/HTTPS proxy protocol, `OCR_MCP_REPLACE`, and direct OCR passthrough cannot
be restored by legacy configuration.

An admitted remediation thread remains historical evidence and blocks automatic
approval. A CI pass is scoped context, never suppression or approval authority.
Source policy and MR discussion text cannot grant tools, credentials or consent.
The missing `OCR_GITLAB_TARGET_PROTECTION_MODE` setting now selects `auto`: an
actually unprotected target can use the authenticated same-project protected
default branch P for Rules, context policy and governed federation. The review
still uses the actual `B..H` MR diff, keeps target T separate, and remains
comment-only. Bounded target-snapshot facts at T are untrusted code context;
they carry no policy, completeness, tool, posting or approval authority. The
explicit `unprotected` setting retains the earlier limited
`off|metadata`, exact-target Rules and no-enrichment/federation profile;
`required` rejects an unprotected target. Malformed values fail before OCR.
Neither protected P nor a clean current-MR review proves the unprotected target
is safe to merge into P. An actually unprotected target cannot reach the
approval executor for a new approval write.

## DLP and publication

`OCR_DLP_ENABLED` is a strict boolean that defaults to `true`. The effective value
is resolved once before acquisition and is shared by local and GitLab execution.
With DLP enabled, context and federation ingress/egress plus publication sinks
cross the shared detector. Private retention is checked separately.
Local `--reuse` keeps a single history across DLP settings. A disabled
run can expose sensitive text in its own report. The override does not
apply to stored paths, replay arguments, findings or diagram submissions.
GitLab history still requires DLP.

Context model egress uses bounded HTML-decoded, nested decoded-markup,
display/source, compatibility and renderer-derived security views. Markup and
bare HTTP(S) or `mailto` destinations share one bounded sweep across original,
HTML-decoded and compatibility-normalized text. The sweep reads text only and
preserves the original presentation. Provider and broker admission,
hostile store readback and the final complete `context_get` projection each
enforce those views, so a reversible entity spelling cannot defer disclosure to
the model boundary.

Publication classifies sensitive material independently of diagnostic redaction:
a redactor changing formatting alone does not prove that text contains a secret.
Literal source can preserve operators only when exact full-source proof establishes
their computational role. A scalar parsing as an expression is insufficient;
configuration, documents, logs and diagram labels receive no such authority.
Quoted absent-value credential carriers require complete bounded literal data
or named literal fields. Unknown calls, comparisons, references and literal
syntaxes cannot prove absence from a partial quote inventory. This data grammar
does not qualify the semantics of a programming language.
Independent security views still inspect Markdown/HTML obfuscation, compatibility
Unicode, configured secret values, credential literals, contacts and forbidden
source text. Configured values are checked before whitespace/NFC normalization
as well as afterwards. An exact code match does not exempt sensitive material.

A code-spanned credential identifier followed by a colon and a small integer
can become an assignment in the rendered security view. A test-count phrase
after that integer gives no proof about the value's origin. Publication keeps
this case subject to the same credential checks in prose and literal source.

Publication prose has a separate safe presentation step that remains mandatory when
semantic DLP is disabled. HTTP/HTTPS, relative and anchor Markdown links remain links
after destination validation;
unsafe schemes, user information, controls, malformed authorities and excessive
decoding are rejected without network access. Leading whitespace cannot hide an
encoded scheme-relative authority. Images become ordinary links.
HTML/comments are visible literal text, including their attributes and embedded
Markdown, rather than executable or silently discarded material. Prose code
fences use a neutral text renderer; the optional typed diagram owns Mermaid.
Valid code-span contents remain literal. Repeated mention commands use exact
parser positions, never an occurrence-count heuristic; decoded or compatibility
characters cannot invent original delimiter authority.

Original, hidden, decoded and projected material receive independent checks.
Projection is deterministic, idempotent and bounded during construction in
characters, UTF-8 bytes, lines and parser work. Existing harmless markup is not
rewritten solely for canonicalization. The finalizer passes this prepared model
to both report adapters; current-receipt readback rejects unprepared or sensitive
prose atomically. Safe formatting changes do not count as finding omissions.
Literal source and diagram labels retain separate source/sink contracts.

Structured finding content and messages are checked as original keys/leaves and
as the exact complete text consumed by report adapters. A bounded prepass covers
quoting, Unicode escapes and container punctuation before that representation is
allocated or leaf admission/sanitization begins (32768 nodes, depth 64 and
16384-bit integers). Newly finalized active
prose is canonical text; harmless historical containers remain readable when
their consumed representation is already canonical. Structured warnings retain
their original type/path provenance. All original warning material is checked
before legacy selection/truncation, the selected text receives its own material
check, and the pure warning formatter escapes its presentation.

Literal image markers and unmatched code delimiters in prose are inert across
finding boundaries; parsed code contents retain their bytes. Repeated references
share one bounded unique hidden-material view and one destination validation per
distinct URL. A short reference cannot multiply scans of a long destination.

Credential-bearing URI userinfo remains protected when its data contains encoded
delimiters, including on internal hostnames. Ordinary path/query data does not
acquire userinfo authority. Scheme near-matches are searched once per contiguous
scheme-character run, avoiding repeated suffix scans on long unrelated text.

Numeric interpretation recognizes full single-dot decimals, correctly grouped
fractional amounts and independent decimals separated by spaces or parentheses.
A complete single-dot decimal without a leading `+` or explicit contact intent
is treated as a decimal, including an otherwise ambiguous short telephone shape.
Other national and multi-dot telephone forms retain conservative checks. A technical
span cannot cover a neighboring contact or combine independent fractions.

Explicit contact intent includes adjacent human labels and closed literal/bare
keys bound by `=` or `:`, with numeric ordinal postfixes. A shared bounded lexical
reader recognizes those targets without evaluating source-language expressions.
Computed keys, completed calls, comparisons and terminal non-contact members do
not borrow a preceding contact label. Source proof does not exempt contact data.

One shared grammar recognizes ISO and `DD.MM.YYYY` calendar days and complete
bounded timestamps, including their clock, optional fractional seconds and
timezone. Calendar validation uses the standard library rather than enumerating
months and leap years in regular expressions. Complete timestamps may precede
prose punctuation; incomplete clocks and numeric zone continuations do not gain
that boundary. The checks preserve explicit contact priority. Unicode decimal digits
have the same calendar meaning as ASCII digits; no surrounding keyword, filename
or source proof grants an exception. Other contacts, credentials and configured
values in the original and derived material remain independently checked.

Ordinary quoted credential-field carriers use the same absence rules in raw and
encoded form. A closing quote or comma alone cannot prove that neighboring
literals are independent. Unquoted references do not invent literal material;
additional quoted material, numeric or standard data-scalar literals require
independence through a closed JSON/literal-data grammar. Its scalar spelling
remains stable under the independent case-folded material view. Calls, operators,
subscripts and interpolation do not qualify, nor can quoted material discarded
by a parser as a comment acquire the proof of a different value.
Closed postfix ordinals select references rather than contributing new literal
values. Independent records retain their completion boundaries; adjacent or
continued expressions do not inherit that independence. Once absence and
completion are proved on the original, semantic refinement preserves that proof
without inventing a masked binding after lossy display normalization. It preserves
enclosing data grammar; original material and every other protection still apply.
This local proof is bounded to two million
characters, 32768 punctuation/tokens and depth 20 before parser allocation. It
also bounds an unquoted decimal run to 4096 digits before numeric conversion. It
executes no source and grants no language-wide authority. Unknown syntax remains
conservative, including otherwise harmless source expressions.

For an exact immutable-source excerpt, bounded full-source Python syntax can
identify non-value credential names in declarations and reference expressions,
including `token = "".join(parts)`. Filenames do not authorize this interpretation.
A contradictory interpreter declaration, ambiguous data or unsupported syntax
keeps strict credential checks. Any nonempty literal in the published excerpt
disables credential-name refinement, including dictionary keys and default values: the
toolkit does not infer dataflow through aliases or factories. Other languages
and unqualified inputs keep conservative credential and ambiguous-number handling.
The bounded Python analysis can also identify numeric multiplication operators;
comments, strings, annotations and templates cannot supply that proof. This
operator interpretation does not exempt other sensitive material in the excerpt.
Authored actionable suggestions never inherit an existing-code syntax waiver.

Source identity and syntax authority have separate bounds. A shared immutable
Git session validates the complete regular UTF-8, NUL-free blob and its object
digest before admitting requested LF-addressed excerpts. Limits are 5 MB per
blob, 32 MB read/retained excerpt budgets and 30 seconds per session. Captured
fragments retain the existing 12,000-character and 200-line-span limits; CRLF
transport overhead does not enlarge the normalized publication limit. Full-source
syntax remains limited to 256,000 characters with four cached files. A large
source can therefore prove a short excerpt without conferring syntax authority
on a fragment. Bare CR and other non-LF separators cannot invent Git line
addresses. Source failures close the optional code exception, and optional
diagram reads run after finding proofs so they cannot consume their budget first.
Completed excerpts retain their reservation; active overlapping spans use sorted
source-span priority at source-character positions. Arbitrary pipe chunk boundaries
cannot change which proofs fit the aggregate budget. Normal acquisition batches
prefixes between allocation limits.

Closed configuration grammar also distinguishes whole symbolic references
(`${{ source.member }}`, `${NAME}`, or `{{ NAME }}`) from literal credentials,
without evaluating them. Calls, defaults, concatenations and incomplete forms
retain conservative checks. Application labels such as `permissions` and values
such as `write` do not establish absent credential material in an arbitrary
repository. No permission-map waiver or configuration fallback supplies source
authority. Unknown structures and quoted data retain ordinary checks.
Known-secret values and contacts remain independently protected.

Material interpretation uses a bounded Mistune token tree without plugins,
plus bounded standard HTML events. Safe prose projection reuses Mistune's
Markdown renderer with inert HTML/image/fence handling and bounded output.
Each parse shares a 32768-token
budget and combined block/inline depth 20. Inline finalization reserves its
construction work before allocating native emphasis nodes. Compatibility
normalization and case folding check both characters and UTF-8 bytes against
four times the input size plus 4096 before subsequent interpretation.
Oversized HTML fragments, derived views, position-mapping work and timed
Unicode matches fail closed as `limit`. Source text and
applicable normalized/decoded views are checked independently. A formatting
boundary cannot silently join a contact into a bare identifier. Unproved
formatted numbers retain conservative phone checks; arithmetic syntax alone
does not establish an executable-source role. Publication recognizes a range
when both ISO dates are calendar-valid and the entire phone candidate falls
inside the range. The range must have a clear token boundary on each side.
A colon immediately after the final date still prevents recognition.
The separator can be two or three periods, an ellipsis, or
an en dash, with up to 16 spaces or tabs on either side. A parsed link to a
fragment in the current document or a local `.md` or `.markdown` file can retain
Unicode letters in its heading. This requires a letter-based slug followed by a
literal ISO date and a destination without a query. An optional one- to
three-digit ordinal can precede the slug.

For publication, a whole numeric candidate can also consist of an ISO day
and a one- or two-digit count separated by up to 16 spaces, in either order.
The count may precede the day with a single hyphen instead. Calendar validity,
token boundaries and contact checks still apply. A numeric link fragment,
a percent-encoded byte next to a date or a longer numeric sequence does not
qualify. This interpretation does not extend to model input.

Publication also checks whether the entire candidate is a dated package
version. It requires a named lower-bound constraint in a lock entry or
on its own double-quoted requirement line, or an HTTPS wheel or source
archive entry with a SHA-256 field. The version must contain a valid
calendar day. A dated build suffix cannot precede its release day. This
recognizes the shape of the entry only. It does not verify the download or
trust the registry. Bare numbers, incomplete entries, contact labels and
other protected material remain subject to the usual checks.

A standalone assignment such as `size = 16 * 1024 * 1024`, or that exact text
inside a supported inline code span, preserves its multiplication operators
during phone checks. This form accepts two to four power-of-two operands of up
to five decimal digits without leading zeros. At least two must be 1024 or
greater. An uppercase constant ending in `_BYTES` also supports a short
positive coefficient below 1,000 multiplied by 1024 twice, or a power of
two below 1,000 multiplied by 1024 once. These additional forms require
ordinary multiplication and exclude contact labels.
Each `*` or `**` takes one to eight spaces or tabs on each side.
Text that also requires Mermaid entity decoding can still be withheld during
the independent check of the decoded representation.
Explicit contact context, adjacent phone numbers and credential checks still apply. Literal code
does not activate its markup, while its obfuscated sensitive material remains
subject to checks. Diagnostic substitutions never establish credential material;
complete empty/masked query values stay empty/masked in surrounding syntax.
Query classification walks keys and complete values independently of diagnostic
replacement. A safe mask neutralizes only its key for generic assignment checks;
adjacent fields and fragments remain visible. Source-string ends require bounded
carrier evidence. Whitespace after `=` cannot prove an empty value. Canonical masks
remain literal during Markdown interpretation so masks in separate fields cannot
form an emphasis pair and invent credential material.
Sensitive encoded keys remain detectable after semicolon query separators;
semicolons in an already sensitive value cannot prove that value empty.
Only a single unambiguous outer carrier can close a quoted assignment;
ambiguous quote runs retain material checks. Malformed HTML parser assertions
make the security view unavailable and fail closed, including when preparing
forbidden values, rather than escaping the DLP result contract.
Encoded fields inside original ordinary quoted carriers retain their sensitive
key and surrounding source in the semantic view. The complete decoded payload
must prove an empty, masked or closed symbolic value before its absent value
is represented as a canonical mask with unambiguous carrier quotes. Later
decoding and continuation checks still see the field. Whitespace, closing
delimiters and trailing container separators cannot hide an immediate postfix;
unknown separator tokens retain conservative checks. Semantic construction
allows at most 4096 fields/carriers per view. Original known secrets, contacts,
userinfo, bearer/JWT and forbidden-origin checks remain independent.
The shared lexical completion check examines at most 4096 trailing code points.
Comments and newlines are trivia, not proof that a value ended: adjacent literals,
operators and container postfixes retain material checks. A distinct following
field may establish a boundary; incomplete comments or an exhausted tail budget
cannot. No-material projections preserve sensitive keys and never invent a
separator. This is bounded lexical evidence, not execution or general expression
evaluation. Source-format ambiguity in active prose remains conservative.
A newline followed by unstructured prose does not qualify a declarative
reference field. Rendering may also lose field/comment boundaries in a larger
unit. Such mixed inputs can retain a conservative credential rejection even
when an isolated field is empty; this is a precision limit, not evidence that
the scanner found an actual credential. Explicit independent fields still
receive their own contact, configured-secret and forbidden-origin checks.
Static emoji data qualifies only exact standard presentation spans. An emoji
elsewhere does not authorize an unmatched joiner, bidi control or variation
selector. Internationalized and quoted email-shaped addresses remain protected
without DNS or registration checks.

Technical versions, dates and Decimal expressions retain their bounded grammar
after the renderer's decimal Mermaid escaping, including comparison operators
and Unicode spaces. DLP inspects one decoded layer as an additional untrusted
representation for secrets, PII, forbidden-source attribution, controls and line
bounds; it preserves the original text and exact empty/template credential
grammar. This decoding is bounded and non-expanding, and does not recursively
reinterpret literal escaped hashes. Phone-shaped fragments of CIDR or dotted-mask
notation receive an exception only after the complete network token, bounded to
64 characters, parses through `ipaddress`, including IPv6 with an embedded IPv4
address. Escaped network punctuation is reconstructed around that exact numeric
fragment, while original-text checks remain active. Recognized labels and one
terminal prose period stay outside the address; explicit contact context is checked
before the complete token. Other contacts and credentials in the same unit
remain subject to their independent checks. For publication, a valid IPv4
port can end at an escaped backtick, exclamation mark or literal closing
tag at the end of the rendered text.
An HTTP or HTTPS loopback URL at `127.0.0.1` may use a bounded port
placeholder such as `{server.server_port}`. No template is evaluated.
Numeric HTML references retain
standard-library scalar mappings with bounded integer conversion, including long
leading-zero forms; decoded HTML/decimal-Mermaid newlines obey the line limit.
DLP does not validate network configuration: malformed text
without a phone-shaped token is not necessarily a DLP rejection.
Complete valid calendar dates, UUIDs and short dotted-version pairs are checked
as bounded typed tokens, with explicit contact context taking precedence.
Numeric iteration syntax distinguishes a bounded list of single-digit loop
items from a formatted contact; additional material outside that span still
receives every check. Seven-digit national layouts are protected; longer
six-digit layouts retain their previous conservative classification. Explicit
contact labels/plus prefixes remain conservative. Underscores
inside numeric identifiers do not activate Markdown emphasis.

A parsed false value bypasses semantic material checks for one run, emits a prominent
warning in private logs and bounded Technical details, and always blocks automatic
approval. Bounded inert Markdown projection remains mandatory: images become links,
HTML stays literal, fences use the neutral text renderer, and an unsafe destination or
presentation limit rejects result admission.
Schema, byte/item/time/origin, identity, evidence, cleanup and posting-transaction
gates remain active. Disabling DLP can expose sensitive data to an upstream MCP,
the model, local Markdown, or GitLab. Re-enabling it cannot retract prior egress
or publication. Operators should diagnose locally with
`--debug-dir PATH` before using this escape hatch and must keep those
owner-only artifacts off shared storage.

Publication accounting keeps OCR coverage, DLP projection and provider posting
separate. DLP omission cannot relabel complete OCR coverage as partial. Previous
comments are preserved with the actual incomplete-stage reason. Posting counters
cover admitted findings; DLP omissions are separate.

Forbidden values carry one or more closed source classes registered before
rejection: `forge_discussions`, `remediation_threads`, `ci_outcomes`,
`external_context`, `operator_secret`, or `other`. Each rejected item counts each
matching class once. Counts may overlap and need not sum to total omitted items.
Rejected text is not retained or reprocessed later to infer attribution.
`ocr.publication-dlp-signal/v4`, Technical details and the ordinary receipt expose only
bounded states and counts. Publication `ocr.publication/v2` separates omitted
public fields and reasons from private-only sanitized fields and reasons; OCR
coverage and provider posting counts remain independent.

## Local DLP diagnostics

[`ocr-ci dlp-audit`](dlp-audit.md) evaluates explicitly selected local inputs
with the production scanner. It is a manually invoked diagnostic command,
independent of review/provider acquisition and GitLab publication. Audits always
enable DLP and bind comparisons to the effective known-secret set. Their exit
status and reports describe scanner expectations; review and approval authority
remain with the existing review contracts.

Audit state lives outside source roots and Git worktrees with owner-only
permissions. HMAC identities bind exact inputs and sink roles; annotations
classify results while every unit is still evaluated. Reports retain metadata
and local locators, not snippets. Explicit source snapshots store selected bytes
under the same private ownership and require verified cleanup. Metadata-only
mode evaluates original bytes in memory and rejects drift during replay. Input
projects supply neither executable code nor exclusion policy to the audit.

## Preserved controls

- All forge API reads and writes use the same bounded operator-controlled
  `OCR_FORGE_API_USER_AGENT`; it never changes credentials, endpoint authority,
  redirect policy, freshness or publication gates. LLM/federation/download
  clients retain their independently owned headers. A WAF or `/user` failure
  remains a failure, even when another client signature would pass.
- Repository reads use immutable objects, fixed roots and bounds, reject unsafe
  symlinks/submodules, and never execute repository content.
- Unknown, malformed, unavailable, or mismatched provider data fails closed
  before a publication mutation. On a validated provider failure, one separate local line may contain closed protocol detail and bounded aggregate counters;
  raw response text, identifiers, URLs, paths and stderr remain private and cannot
  become a receipt, DLP, telemetry, severity, finding, or approval signal.
- Result and provider reads are byte-bounded; Markdown neutralizes controls and
  GitLab quick actions. Suggestions require exact reviewed-head source proof.
- Publication DLP admits horizontal tab only in `existing_code` and
  `suggestion_code`. HTML-like syntax in those fields additionally requires
  exact immutable reviewed-head source proof and safe code rendering. All
  other sensitive-data checks still run on the original text; unproved code
  retains the literal-code HTML restriction. Prose uses the shared inert HTML
  and comment projection after original-material checks.
- The mandatory evidence MCP requires reconciled attempted/completed action
  accounting and a completed summary. Federation cannot satisfy or replace it.
- Built-in evidence search reads only the already DLP-admitted store and exposes
  stable IDs plus closed metadata. Arguments, queries, scopes, IDs and results
  remain private.
- OCR runs under a fresh owner-only home. Gateway sessions, sockets, caches,
  context stores and owned child processes must clean up before final admission.
  Optional local ChatGPT authentication exposes only OCR's validated native
  private auth directory through a link in that home. Persistent host/account
  state, refresh and locking stay OCR-owned; credentials are not copied into
  toolkit artifacts. GitLab rejects this option before auth-store access.
- Explicit local `--debug-dir` retains a bounded private projection of this
  run's native task/tool history, bootstrap, diagram candidate and factory tool
  definition before normal
  session cleanup. Those raw diagnostics can contain confidential or DLP-rejected
  text; they are not publication input. Separate auth/config files, opaque
  provider replay and native reasoning fields are excluded. Closed diagram
  feedback contains only canonical pointers/static messages and never echoes
  rejected values or unknown keys; corrections retain the shared run budgets.
  Definition provenance does not assert provider wire observation. See the
  [debug containment contract](local.md#private-debug-bundle).
- Automatic approval binds exact source, actual target/diff, policy authority,
  protection and author identity, skips self-approval, and requires a current ordinary
  receipt with enabled DLP and every existing eligibility gate satisfied.
  The toolkit never removes an existing approval; a prior bot approval may
  remain after retargeting under GitLab's approval-reset policy.
- Provider identity, diff, authority and lifecycle are revalidated before normal
  publication and again before an eligible approval. Code-tuple movement and
  changed or unverifiable authority stop the write. Only a proven same protected
  default-policy branch fast-forward may finish against captured P. A current result
  whose MR became terminal is not newly published; the prior review remains.
- Ambiguous inline creates use one author-bound readback without retry. Rollback deletes only recorded IDs absent from the baseline; marker text cannot claim
  ownership of another note.
- Secrets and raw transport diagnostics remain outside public notes, fixtures,
  receipts and release artifacts.

## Deployment guidance and residual risks

Use a dedicated bot, protected/masked secrets, least-privilege upstream identities,
and exact pinned OCR/toolkit artifacts. Begin comment-only and enable approval only
after qualifying the selected context and federation behavior. Keep OCR telemetry
off unless its high-cardinality path/group/session data and exporter retention are
accepted.

Pin the exact recommended Open Code Review release and checksum from the
[qualification manifest](../compatibility/ocr-support.json); do not treat an
unlisted patch as compatible merely because its minor line is supported.

The toolkit cannot reverse model or service egress, detect every semantic
paraphrase, make model judgment deterministic, protect data after same-user host
compromise, or prove an upstream's internal authorization. Local stdio process
groups are lifecycle ownership, not a sandbox against a malicious executable or
compromised host.

Authenticated reads before GitLab publication and approval reduce stale writes,
but they are not mutation-time guards. A provider-side change between the final
read and write remains a residual race. GitLab's merge/approval policy and reset
settings remain the final authorities.

Local ChatGPT authentication is optional; custom API providers remain the
default locally and in GitLab. Native browser login and plan consent authorize
OCR's access under the selected account. Structural preflight does not prove
consent, eligibility, expiry or quota, and an auth failure cannot enable API
billing fallback. The native auth directory remains sensitive persistent state;
keep it private on the trusted host. Filesystem checks do not defend against
same-user host compromise or a malicious native executable.

On separately qualified OCR builds the private registration ID binds local
history to the verified account, issued client and host. A matching email or
subject alone cannot bridge registrations. OCR owns token refresh and
authorization. Toolkit passes the expected ID in the temporary configuration
and checks the run receipt on return. Only the original run ID and its scoped
digest accompany admitted work in the authenticated checkpoint. This proof
does not authorize GitLab publication or access to another user's history.

Optional remote finding images add a separate disclosure boundary. External finding images are disabled by default. Enabling them does not send finding prose,
repository paths, project identifiers, or arbitrary OCR metadata in the image URL,
but viewer and network metadata can reach the image service. Keep text badges when
a third-party image request is unacceptable. GitLab rules, Code
Owners, protected branches and eligible approver policy remain authoritative.

Bandit scans runtime source at medium-or-higher severity and confidence. A narrow
`# nosec B108` temporary-path suppression requires adjacent containment rationale.

The controls align with [MCP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization), [MCP security best practices](https://modelcontextprotocol.io/specification/2026-07-28/basic/security_best_practices), [OAuth resource indicators](https://www.rfc-editor.org/rfc/rfc8707), [OAuth best current practice](https://www.rfc-editor.org/rfc/rfc9700), and [OWASP API BOLA](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/). References inform the design; they do not prove the implementation.

Repository contribution and vulnerability reporting requirements are in
[SECURITY.md](../SECURITY.md).

### Local Python environments

OCR still launches the built-in evidence server with the absolute Python
executable and isolated mode. Only the private comparison for local history
can replace that command with an installation identity. It binds the base
Python installation, interpreter version and binary contents, and hashes
installed file names and contents, including dependencies. Installer records
(`RECORD`, `direct_url.json`, `uv_cache.json`) and generated bytecode in
`__pycache__` do not identify a build. For local history the built-in server
runs with bytecode writes disabled and a cache prefix under `/dev/null`.
This keeps stale timestamp-based cache entries out of its imports. Only
this launch qualifies for path normalization. As with the running CLI, use a
trusted installation and keep it stable during review. This comparison
cannot authenticate a compromised interpreter or package cache.

The check requires a single isolated package tree without startup path
hooks or symlinked entries. Uncertain layouts and installations over
12,000 entries or 256 MiB retain the exact command path. The other MCP
arguments, provider settings, account, checkout, rules, OCR qualification
and signed history checks remain in force. GitLab has a separate contract.
