# Bounded review context

Review context is selected by `OCR_REVIEW_CONTEXT_MODE`: `off`, `metadata`, or
`enriched`. OCR remains the only review/model loop. Repository evidence always
uses the mandatory internal MCP; operator configuration cannot replace or remove
it. Optional external tools use the separate governed federation described in
[configuration](configuration.md#governed-mcp-federation-and-trust-boundary).

The built-in MCP serves initialization and tool discovery before loading its
stores. The first well-formed request to a recognized tool loads and validates the repository evidence
and any configured private context store, then the session reuses the loaded
stores. Each store read takes its own snapshot of environment secrets when
text first requires checking. Validation releases that snapshot even on error.

## Binary sources

Manifest and nested include readers and source excerpts require valid UTF-8
without NUL bytes. Git attributes are checked by path at the immutable revision
with `git check-attr --source` in a private Git view that shares only the object store.
Local `info/attributes` cannot override committed rules. The reader first
checks the trees and the sizes of applicable `.gitattributes` blobs locally.
An unavailable object can otherwise appear to have no attribute rules.
A path marked `-diff` or `binary` cannot supply
text or derived facts even when another name for the same object is readable.
When Git cannot resolve attributes, affected text evidence is unavailable.
File identities and omission diagnostics remain available for coverage.

## Modes and lifecycle

`off` retains only the validated review identities needed for execution and
publication. `metadata` adds bounded merge-request title, description, labels,
and source branch. `enriched` additionally reads the selected protected policy:
the actual protected target, or the same project's protected default branch P
when `OCR_GITLAB_TARGET_PROTECTION_MODE=auto` and the target is unprotected. It
can acquire generic GitLab discussions, verified remediation threads, and exact
same-revision CI outcomes before OCR starts. The latter remain tied to the
reviewed source H; a synthetic merge commit is not same-revision evidence.

When metadata is selected, the compact bootstrap supplies an opaque MR-context
record ID for a direct `ocr_toolkit_evidence(action=get, id=...)` read after the
mandatory summary; no preceding list call is needed. Title and description stay
in the private evidence record. Read available MR intent before considering
relevant allowlisted external tools. The bootstrap preserves this navigation
and external capability availability when optional detail is clipped; actual MCP
tool definitions supply the full names and schemas. Tool use remains optional
and model-directed, with no automatic reference lookup. Missing fields remain
unknown, and degraded metadata cannot authorize acquisition.

The bootstrap uses common review-intent and evidence navigation for local and
forge-backed reviews. It names relevant evidence families (framework/runtime,
declared and locked dependency versions, templates, CI/images/infrastructure,
policy/guidance) and routes discovery through the required summary's
`kinds`, `components` and `delta_kinds`, followed by scoped list/get/search.
The framework and version values remain in MCP records, not duplicated prompt
text. Local runs without intent metadata have no MR prerequisite for external
tools. Only captured intent/protection facts add their conditional hints.
The protected opening and optional diagram closing are budgeted before the
overview and hints; clipping those optional hints never removes MCP records or
their mandatory navigation. An impossible private projection bound is rejected.
Local runs with reuse and no external MCP servers reserve
the same space with or without a diagram. Diagram guidance follows the shared
file-review body, so both modes keep the same optional lines under the character
and UTF-8 byte bounds.
With external MCP or in GitLab the ordinary file-only overview can be
longer. History comparisons preserve that difference. When the complete
same-revision CI hint fits alongside required navigation, the diagram
instructions and a truncation notice, it takes priority over optional
inventory details. If the hint is missing, the corresponding enriched
inventory cannot authorize skips.
The default bootstrap bound is 3000 characters and 32 KiB; the separate native
preview still qualifies the exact produced background before model execution.
When space permits, the bootstrap asks OCR to treat each `code_comment`
as final and submit only complete findings. GitLab posting checks for
standalone placeholders independently of this instruction.
The bound covers complete routing for combined metadata, enriched context,
federation and protected-policy fallback without shortening those instructions.

All selected text is untrusted. Acquisition, model projection, publication, and
retention are separate stages with separate limits and DLP decisions. Context
cannot add tools, authorize credentials, change review policy, suppress findings,
issue lifecycle commands, or grant approval. The private context store exposes
only committed records through fixed `context_list` and `context_get` tools on
the mandatory internal MCP; neither tool has network, subprocess, arbitrary URL,
arbitrary identifier, search, traversal, or write authority.

## GitHub Actions references

When a direct `.github/workflows/*.yml` or `*.yaml` file changes, the
collector compares external `uses` references across the two Git trees.
For example, updating `example/build/check@v1` to `@v2` in one job still
shows a peer using `@v1` outside the patch. Compare the `ci.action` facts
for component `github-actions` on BASE and HEAD. Each fact groups the pins
by workflow path, job, target including subpath, and step action versus
reusable workflow. Repetitions count. Reordering steps alone changes nothing.
A 40-digit hexadecimal ref only describes its syntax. Mixed refs may be intentional.

Coverage scope `changed-targets` only covers targets whose use changed.
Local references, Docker images and scripts are outside this comparison.
The parser uses only previously admitted blobs. It never follows remote refs.
Each tree allows 48 workflows, 512 KiB and 256 external uses in total.
Each file allows one document, 128 KiB, 8,192 events, 24 nesting levels,
32,768 characters per scalar and 128 external uses. Missing sources, ambiguous
keys, anchors, unsupported expressions or limits can make the comparison
unknown. In that case do not infer deletion or consistent versions.

## Static .NET evidence

The `dotnet` pack uses the existing immutable collector, store and evidence MCP.
It reads `*.csproj`, `*.fsproj`, `*.vbproj`, `Directory.Build.props/targets`,
`Directory.Packages.props`, `packages.lock.json` and `global.json`. It retains SDK,
TFM(s), language/nullable settings, package/framework declarations and conditions,
central package declarations, framework-scoped direct/transitive/central-transitive lock versions,
and declared SDK selection/roll-forward. It never reads `nuget.config`, evaluates
MSBuild, follows imports, restores packages, builds or resolves dependencies online.
SDK `global.json` accepts its documented line/block comments and preserves quoted
comment markers. NuGet lock JSON remains strict; UTF-8 BOMs do not become content.
Root `Sdk="name/version"` and child `Sdk Name="name" Version="version"`
retain the same declared SDK name/version, following the
[MSBuild SDK forms](https://learn.microsoft.com/en-us/visualstudio/msbuild/how-to-use-project-sdk).
See the [SDK format](https://learn.microsoft.com/en-us/dotnet/core/tools/global-json)
and [NuGet lock producer](https://github.com/NuGet/NuGet.Client/blob/dev/src/NuGet.Core/NuGet.Commands/PackagesLockFileBuilder.cs).

These are declarations, not the evaluated build configuration. Conditional,
expression-based, imported, updated or overridden values remain explicit and
partial/runtime-dependent. Percent-escaped values and list/wildcard item identities
retain their raw spelling without MSBuild evaluation; supported SDK and TFM lists
remain separate declarations. Shared files retain their own provenance. The nearest
canonical central file may supply a `dotnet.central_version` link only when its
enablement and declaration are unambiguous and relevant project/build sources
contain no unsupported evaluation. The link records both sources and explicitly
does not assert an effective version. Missing, malformed, omitted, conflicting or
noncanonical-case automatic-discovery inputs cannot prove that association.
Nearer case-variant discovery candidates block ancestor fallback, including
shared-build files; the declaration link must hold across filesystem case rules.
Competing package-version declarations in the project or applicable shared-build
files withhold the affected package's central link while preserving raw facts.
Nested central files and colocated projects remain separate scopes.

Constructed .NET fact payloads have a shared UTF-8 byte budget before collector
retention, independently of input-tree and evidence-store limits. XML semantic
locations have fixed-size digest identities. Exhaustion retains explicit partial
coverage and cannot establish central-version uniqueness or framework absence.

The ASP.NET Core plugin distinguishes Web SDK, framework-reference and package-
reference signals. Its component is the exact project path, and a TFM never becomes
a resolved ASP.NET Core version. Lock-only data does not activate the framework.
Facts, partial coverage and base/head deltas remain available through the same
list/get/search MCP interface. Categorization of manifests and `.cs`/`.csx` is
independent of which extensions the qualified native OCR actually reviews.

## Protected policy v4

The toolkit reads only `.opencodereview/review-context-policy.json` from the
captured protected policy commit P. An `auto` review of an unprotected target
uses the protected default branch, while an actually protected target uses
itself. New policy documents use
`ocr.review-context-policy/v4`. V4 retains the bounded aggregate budgets,
`forge_discussions`, `remediation_threads`, and `ci_outcomes` selectors from the
established contracts. It does not accept `references`: external acquisition is
now governed by operator registry rather than policy-selected executable
adapters.

Discussion selectors define account classes, resolved/outdated selection, age,
item and text limits, required/optional behavior, and closed projections. A
verified remediation bundle begins only at a toolkit-owned root whose author and
marker/fingerprint match the live review identity; its ordered replies remain
historical evidence, never proof that current code is fixed. Any admitted
remediation record makes the review comment-only.

CI outcomes select exact job names and truthful path prefixes. The GitLab edge
reads bounded pipeline/job metadata twice for the exact reviewed SHA. It never
downloads logs or artifacts. A unique current passing job can challenge a narrow
runtime claim for a declared path, but it cannot suppress a finding, establish a
clean review, change severity/lifecycle, or authorize approval.

Findings can mention check names and paths declared by the repository policy.
The CI adapter admits closed outcome metadata. Private material supplied by
other sources still receives publication DLP checks, including when its text
also occurs in a policy selector.

Start optional selectors with `required: false`. A stable complete snapshot with
zero selected records is complete. When `required: true`, unavailable, mutated,
DLP-rejected, or bounded-partial acquisition is required degradation and makes the
run comment-only; it still does not fabricate evidence.

Complete private-safe examples are in
[`examples/gitlab/context/`](../examples/gitlab/context/).

## Legacy policy v1-v3 migration

Policy v1, v2, and v3 remain parse-only compatibility inputs. Their safe native
selectors continue to work: v1 discussions, v2 remediation threads, v3 CI
outcomes, plus their established budgets, rules and guidance. The toolkit emits
one private migration warning and at most one bounded Technical-details warning
for an accepted legacy policy.

Legacy `references` are never executed. No command, endpoint, adapter protocol,
credential, candidate identifier, or legacy result is passed to OCR or converted
implicitly into registry.

- Optional legacy references are marked unavailable and skipped. Other safe
  selectors can still produce a review, subject to their normal gates.
- Any required legacy reference makes the context required-degraded and the run
  comment-only.
- A policy whose only selected work is legacy references follows the same rule:
  optional references produce no external records; required references degrade
  the run. It never restores legacy execution.

Migrate by moving reviewed external services into the operator-owned
`OCR_MCP_SERVERS_JSON` [registry](configuration.md#governed-mcp-federation-and-trust-boundary) and then removing `references` while advancing
the protected policy to v4. Registry tools are model-directed federation tools;
they are not a field-for-field replacement for the old pre-OCR adapter records.
Reassess schemas, origins, assurance and credentials rather than copying an old
adapter definition.

`OCR_REVIEW_CONTEXT_ADAPTERS_JSON`, adapter request/response frames, executable
adapter examples, `OCR_MCP_REPLACE`, and legacy direct-passthrough registry shapes
are removed. Their presence fails closed with migration guidance.

## Handles and completeness

The private `ocr.context-store/v2` is independent from repository evidence. It is
written atomically with owner-only permissions and read back as hostile input
before OCR. Only a normalized, bounded, DLP-admitted record receives a random
run-bound `ctx1_` handle. The mapping binds the run, policy digest, source,
projection, version/digest and expiry without encoding an upstream identifier.

`context_list` accepts only closed filters, a bounded page size and an opaque
cursor. `context_get` accepts one previously listed handle and returns only its
model projection. Invalid, expired, wrong-run, wrong-policy, missing or forged
handles fail before record access. Context calls never satisfy the independent
mandatory evidence-summary requirement.

Completeness is per selected source. Optional non-DLP degradation is visible and
cannot support an absence claim. Required degradation, selected-source DLP
rejection, or malformed state cannot be hidden by successful records from another
source.

## DLP, publication and source accounting

With the default `OCR_DLP_ENABLED=true`, selected context and federation content
cross DLP before model egress, and every renderable result crosses publication
DLP. Private retention is checked separately. Publication filtering does not
rewrite OCR coverage: a complete OCR manifest remains complete while omitted
public fields and findings are reported as publication omissions.

Model-egress admission independently inspects bounded HTML-decoded, nested
decoded-markup, display/source, compatibility and reversible renderer views.
Those views are enforced during acquisition, hostile store readback and again
immediately before `context_get` returns the complete model projection; unlike
publication preparation, they do not rewrite harmless entity spelling.

Publication always prepares prose as bounded inert Markdown. With semantic DLP
enabled, it first checks original, hidden and decoded material. The same prepared
values reach local and GitLab presentation; safe escaping alone is not an omission.
Literal source and typed diagram labels keep their separate sink contracts. The
[security contract](security.md#dlp-and-publication) owns destination validation,
representation bounds and hostile current-receipt readback.

Forbidden values are registered with a closed source class at acquisition:
`forge_discussions`, `remediation_threads`, `ci_outcomes`, `external_context`,
`operator_secret`, or `other`. Each rejected item counts each matching class at
most once. Classes may overlap, so source-class counts do not need to sum to the
total omitted-item count. The toolkit never retains rejected text merely to infer
its class later.

An unused MCP tool can contribute interface metadata to `external_context`.
Common input field names alone can occur as ordinary words in review prose.
An independent match from a delivered result or a secret still suppresses
the affected unit. See the [federation boundary](security.md#governed-federation-boundary).

Previous review comments are preserved with the actual incomplete publication
reason. Posting counters describe admitted findings only; DLP omissions are shown
separately. Publication `ocr.publication/v2` separates public omitted fields and
reasons from private-only sanitized fields and reasons. The
`ocr.publication-dlp-signal/v4` marker and the receipt’s publication-accounting fields carry only closed counts
and state, never protected content, paths, identifiers, URLs, or raw errors.
Historical v3 aggregates do not establish this public/private split.

`OCR_DLP_ENABLED=false` is a strict operator escape hatch. It disables context,
federation and publication DLP for that run, adds a prominent local/GitLab warning,
and always blocks automatic approval. It does not disable bounded inert-Markdown
projection or destination validation; unsafe presentation fails result admission.
Sensitive data may leave through service egress, local Markdown, or GitLab
publication, and enabling DLP later cannot
retract it. Use the complete [local debug invocation](local.md#private-debug-bundle) before considering
this setting; non-DLP schema, size, origin, identity, cleanup, evidence and posting
transaction gates remain enforced.

## Receipt and cleanup

The ordinary receipt binds the current MR diff/version and source H, actual target
branch/T/protection, selected policy project/branch/P/protection/mode, context
mode and per-source state, legacy policy state, DLP mode, stage-aware publication
accounting, mandatory evidence, governed federation reconciliation, and cleanup.
Context/evidence/federation accounting remains content-free. The separately
admitted optional typed diagram may carry bounded labels and source references;
see [diagram admission and delivery](diagrams.md). Exact v9–v13 and v15 receipts retain
their frozen historical invariants but cannot publish a current result; v1-v8
remain unsupported. Ephemeral results have no migration path.

`OCR_GITLAB_TARGET_PROTECTION_MODE` defaults to `auto`. An unprotected target
with a verified protected P can use the configured context mode and federation;
the review is still comment-only. Exact `unprotected` retains the earlier
limited profile: only `off|metadata`, exact-target Rules as untrusted guidance,
and no enriched context or federation. Missing Rules, malformed authority, and
unsupported rule forms fail before OCR. Neither profile changes result
completeness or turns the actual target into a protected branch.

A federation receipt records configured aliases and closed attempt/completion/
denial/failure/timeout/DLP/oversize/cache/single-flight counts. OCR attempts are
reconciled independently. Used advisory tools, known failed or denied calls, and
accounting mismatch are comment-only; missing/corrupt/unfinalized receipts or
uncertain cleanup block normal publication. Unused services and successful
`review_read` use are not independent approval blockers.

Ordinary runs remove OCR sessions, the context store, gateway sockets, caches,
and owned child processes before final admission. Unknown cleanup blocks
publication. Local diagnostic retention is owner-only, produces no posting-
eligible receipt, and must never be uploaded as a public artifact.

## Deployment boundary

Use dedicated least-privilege identities. Upstream services remain responsible
for tenant and object authorization; a valid registry and successful TLS do not
make a broader credential safe. The toolkit cannot make a lying service truthful,
protect same-owner memory after host compromise, reverse model or service egress,
detect arbitrary semantic paraphrase, or make model judgment deterministic.
