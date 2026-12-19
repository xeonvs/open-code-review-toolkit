# Toolkit Strategy

This document is the durable source of truth for the product and architecture direction of Open Code Review Toolkit. It describes boundaries and intended outcomes, not execution order; see [the roadmap](../../ROADMAP.md) for sequencing, [the backlog](../codex/TASKS_BACKLOG.md) for implementation-ready work, and the [review decision flow](../review-decision-flow.md) for the canonical detailed execution, diagnostic, publication, and later-action branches. The compact Mermaid diagrams below remain architecture overviews and must not duplicate that operational flow.

## Product purpose

The [local workflow](../local.md#review-a-fix-after-an-earlier-review) can
reuse verified file history across commits. Keep that decision independent
of whether every finding could be published. Analysis needs the full selected
range. [GitLab jobs](../gitlab.md#follow-a-running-review) reconcile earlier
discussions separately from file coverage.

Open Code Review Toolkit is a provider-neutral review control and integration layer around Alibaba Open Code Review (OCR), with GitLab CI as the current forge implementation. Its purpose is to make OCR review predictable and safe in real pipelines: configuration is validated, project evidence is deterministic and bounded, and model-controlled results are normalized before forge publication.

The toolkit does not replace OCR. OCR owns diff review, file selection and bundling, codebase exploration, rule matching, its agent tool loop, finding generation, and initial finding positioning. The toolkit owns CI orchestration, OCR/provider/MCP configuration, deterministic project evidence, compact trusted bootstrap generation, project-policy overlays, OCR compatibility validation, safe result publication, and the discussion deduplication, suppression, ownership, and resolution lifecycle. Forge API identity, pagination, acquisition, and writes remain provider-edge responsibilities; common context, DLP, store, MCP, receipt, and lifecycle contracts do not import GitLab semantics and are reusable by a future GitHub adapter.

```mermaid
flowchart LR
    CI[GitLab CI today] --> CT[Toolkit control layer]
    LOCAL[Explicit local immutable review] --> CT
    CT -->|validated config and bounded bootstrap| OCR[Alibaba OCR]
    OCR -->|review findings| CT
    CT -->|normalized bounded writes| GL[GitLab discussions today]
    CT -->|all admitted findings| MD[Private Markdown and console]
    OCR -->|native repository tools| REPO[Repository]
```

### Non-goals

The toolkit will not:

- modify or fork OCR, build a second review engine, agent loop, or per-tool model router;
- build a full repository scanner, symbol graph, call graph, or run full-repository `ocr scan` for merge-request review;
- add CodeGraph as a runtime dependency or project linters as a toolkit product capability;
- store versioned library documentation or prefetch issue and page contents into the bootstrap;
- add write tools for external systems or give OCR or an LLM direct GitLab write credentials.

Repository-maintenance analyzers such as Bandit remain valid quality controls for this codebase. They are not evidence providers or features offered to downstream repositories.

## Implemented architecture

One runner-owned immutable Git range connects acquisition, native admission,
coverage, receipts and publication. Optional typed flow/sequence summaries use
the existing OCR model loop and a separate private output collector on the
internal MCP transport. Source/DLP admission precedes pure deterministic
reporting; provider adapters own presentation and writes. This bounded summary
capability is not a graph-analysis service or an independent review engine.

The explicit local provider supplies immutable Git identity and private Markdown
delivery through the same OCR execution, evidence MCP and result finalization as
GitLab. Pure shared reporting owns review facts and wording, not forge acquisition
or actions. Local execution has no discussion-command channel, suppression,
approval or fabricated platform receipt. Private debug observations follow actual
production checks without rescanning or bypassing them; optional progress reads
no review content. Reasoning effort is a protocol-specific configuration overlay,
not a model-profile router. These capabilities do not activate a second forge,
repository scanning, automatic profile routing or another telemetry layer.

The M1 implementation provides a schema-versioned Repository Evidence Engine with bounded immutable base/head reads, typed dependency/runtime/image/guidance records and deltas, redaction-before-storage, a compact bootstrap, and the built-in read-only `ocr_toolkit_evidence` MCP server. MCP configuration always registers that server independently from optional federation.

The legacy `context/*` Markdown renderer, its CLI/environment contract, and its parity-only bridge have been removed. The evidence store and compact bootstrap are private artifacts owned by `ocr-ci review`, not separately configured workflows.

The built-in evidence MCP is mandatory for ordinary evidence-backed reviews. Optional HTTPS or local stdio upstreams remain behind one toolkit-owned federation gateway; operator registry cannot remove, replace or shadow the built-in server. The compact bootstrap is generated from the same validated capability inventory that is written to OCR.

GitLab result normalization and posting are implemented behind provider-oriented modules. They bound and neutralize model-controlled text, use stable finding fingerprints, preserve human-owned discussions, and expose no forge write tools or forge credentials in OCR configuration/arguments; the trusted OCR child can still inherit operator environment credentials. The ordinary receipt retains the v13 publication, DLP, evidence and federation contracts while binding the complete immutable changed-path partition, current MR diff version, actual code target, and policy authority independently. Actual target protection controls approval; a separate protected policy snapshot can authorize review context and governed tools for an unprotected target without conferring approval. OCR coverage, public-projection integrity, published findings, core advisories, reconciled count-only evidence use, privacy-safe normalized token buckets, multi-finding Recommended focus ranking, and collapsed technical details are separate implemented concepts. The current recommended and tested OCR baseline belongs in the operational compatibility contract, not this durable strategy.

## Implemented Repository Evidence Engine

One Repository Evidence Engine analyzes immutable diff base B and source-head H states, detects components affected by changed files, and records structured facts. Evidence store v5 may add bounded actual-target T code context with its own untrusted role; T does not redefine the B..H delta, displace B/H/P records, establish absence, or authorize policy. The protected policy snapshot P has a separate identity. Bootstrap and MCP project the same stored evidence; they must not grow separate collectors.

```mermaid
flowchart LR
    SNAP[Source and target snapshots] --> COL[Bounded collectors]
    COL --> MODEL[Common evidence model]
    MODEL --> PLAN[Bootstrap planner]
    PLAN --> BOOT[Compact OCR bootstrap]
    MODEL --> MCP[Built-in evidence MCP]
    EXT[Allowlisted external read-only MCP] --> GATE[Toolkit federation gateway]
    GATE --> OCR[OCR tool loop]
    MCP --> OCR
    BOOT --> OCR
```

Every evidence record should preserve its kind and value together with source path, git ref, component scope, provenance, confidence, and staleness where meaningful. Collection is deterministic and network-independent. Storage has explicit bounds and stable ordering. Rendering never upgrades inferred or untrusted material into authoritative policy.

The engine keeps implemented responsibilities separate:

- collectors select and acquire immutable repository material, then project it into structured evidence;
- bounded storage normalizes, indexes, serializes, and strictly reloads that evidence;
- bootstrap planning selects the smallest useful trusted overview;
- renderers produce stable text or read-only MCP responses.

The evidence model is the main extension point. Ecosystem and framework plugins may contribute typed facts, but cannot run arbitrary commands, fetch the network, mutate the repository, or introduce a second review workflow.

Runtime packages follow responsibility rather than file-count boundaries. Pure registries, contracts, and projections point downward; one-ref orchestration may compose them, but they cannot import it back. Persistence normalization and hostile readback share contracts without importing the concrete store cyclically. This keeps future adapters and policy kinds extensible through the existing model while retaining one collector, store, bootstrap, and MCP lifecycle.

## Implemented compact bootstrap and built-in evidence MCP

The OCR background is a compact, independently bounded bootstrap. The same installed and preflight-qualified OCR executable classifies it under `review --preview` with the exact production refs, rules, and selection inputs, so OCR remains the sole owner of its current recommended and hard byte/character thresholds. The toolkit exposes no threshold setting and duplicates no threshold constant. A recognized OCR soft diagnostic remains reviewable and becomes only a receipt-gated, post-DLP numeric Technical details advisory; it does not enter OCR warnings or approval inputs. A recognized hard rejection stops before model execution and produces an identity-bound closed numeric failure summary. The bootstrap contains authoritative constraints and trust instructions, base/head identity, evidence and delta-kind counts, the validated composed MCP capability inventory, relevant accepted decisions, and short project-guidance hints. Bootstrap planning and OCR MCP configuration consume the same composition plan so the instructions cannot advertise unavailable tools or omit available allowlisted tools; detailed evidence remains available through the built-in MCP rather than expanding the bootstrap.

Complete manifests, dependency inventories, guidance documents, and external issue/page contents do not belong in the bootstrap. Detailed repository facts are available on demand through a built-in server registered under a reserved namespace such as `ocr_toolkit_evidence`, with tools prefixed `ocr_toolkit_`. Candidate tools expose review environment, changed components, dependency state and deltas, framework state, version evidence, and accepted decisions.

The server is read-only, repository-root constrained, bounded, deterministic, network-independent, and incapable of arbitrary command execution. Its summary, filtered/paginated list, and stable-ID get actions expose facts, scoped completeness, and an explicit first-class base/head delta projection. Delta values and metadata are re-redacted and re-bounded before their content-addressed IDs are derived or any list/get response is rendered. Absence supports a negative conclusion only for an applicable complete scope. Reserved server and tool names plus global tool-collision checks prevent downstream configuration from shadowing built-in capabilities.

Compact bootstrap and built-in evidence MCP are one established user-visible unit. Detailed facts removed from the bootstrap remain available on demand through the built-in MCP.

## Established evidence domains and conditional extensions

### Dependencies, runtimes, and components

Evidence already distinguishes declared constraints, locked versions, runtime declarations, repository-provided checksums, container/image versions, and unknown or runtime-dependent coverage. Source and target snapshots produce explicit deltas rather than an unlabelled merged inventory. Repository-derived installed metadata, workspace/platform variants, precedence conflicts, explicit mutable-tag versus immutable-digest semantics, and broader component-scoped completeness remain planned only where demonstrated use justifies them. Mutable runner inspection and arbitrary repository execution are non-goals.

Implemented collectors cover Python declarations, requirements, uv, Poetry, Pipenv locks, and standardized locks; JavaScript package metadata plus npm, Yarn, and pnpm locks; Go modules, toolchains, requirements, replacements, and checksums; Composer manifests, locks, and platform evidence; Ansible Galaxy requirements, role topology, inventories, and runtime-dependent coverage; and declarative container and GitLab CI images. Further expansion follows demonstrated repository use and requires private-safe controlled fixtures, deterministic semantics, size bounds, and explicit behavior for malformed or missing files.

The normalized adapters form the internal `ocr_toolkit.evidence.ecosystems` layer below framework derivation. Shared fact/result contracts plus Python, JavaScript, Go, and PHP adapters live directly in that package; Ansible Galaxy and topology/inventory adapters live under `ecosystems.ansible` because they are distinct inputs from one automation ecosystem, not framework plugins. The `ocr_toolkit.evidence.collectors` package retains immutable Git/tree orchestration and source-status ownership behind one facade, with separate registry, source selection, include-graph, projection, and one-ref orchestration modules. Storage is likewise one `ocr_toolkit.evidence.store` facade over contracts, normalization, in-memory admission/serialization, owner-only atomic writes, and hostile readback. Neither package has a flat compatibility module or a second collection, persistence, or serving lifecycle.

### Framework and template evidence

Static .NET evidence adds project, shared-build, central-package, lock and SDK
declarations through the same collectors and MCP. Its conservative central links
retain both source identities without claiming an evaluated MSBuild version;
the [current context contract](../review-context.md#static-net-evidence) owns the
details. ASP.NET Core is a package-owned provider with exact project-path scopes,
distinct Web SDK/reference signals and no TFM-to-runtime-version inference.

Framework support is package-owned static plugin extraction, not a code graph or framework-specific review engine. The established registry covers Jinja2 and Jinja/Ansible-style templates, Echo/Fiber with direct gRPC stack context, Symfony/Twig, and React/Next with TypeScript/Vite context. Plugins receive only immutable normalized dependency/tree evidence and exact core-owned source-status records from the collector, publish closed framework/template facts plus scoped completeness, and cannot read the repository independently, execute commands, fetch the network, mutate state, or create another MCP/review flow. Components follow the nearest declaration manifest (or conventional Ansible role); `.` is the unambiguous repository-root component and every other value is a real path. Go uses effective `go.mod` requirement/replacement semantics, and every read, parse, configuration, template, or provider limit degrades its exact scope instead of turning missing facts into proof.

The implementation boundary is the internal `ocr_toolkit.evidence.frameworks` package. It owns immutable plugin contracts, closed framework/template schemas, generic package detection, template inventory, a static ordered registry, and package-owned declarations under `frameworks.providers`. The core collector remains responsible for Git/tree/manifest reads and passes only bounded immutable inputs; the evidence store and built-in MCP remain outside the package. Provider results are bounded and committed atomically so malformed facts, coverage, or notices from one provider cannot leak partial state or suppress its siblings. There are no runtime discovery hooks, legacy import shims, plugin-owned I/O, or framework-specific MCP services. A new demonstrated provider extends this one registry and the shared schemas instead of adding another collection or serving path.

OCR file selection remains a separate review-engine boundary. The public rules pack explicitly includes Jinja and Twig template paths that the recommended OCR does not allowlist by default, then supplies narrowly scoped merged rules. Framework identity, versions, component scope, configuration paths, template inventory, scoped completeness, and their base/head deltas are stored once and served on demand by the existing built-in evidence MCP; rules neither duplicate those facts nor render templates.

The design borrows useful CodeGraph principles without adopting CodeGraph: deterministic extraction precedes rendering, work is component-scoped, facts retain provenance and staleness, and OCR retrieves surgical evidence on demand. Route, symbol, and call graphs remain out of scope.

### Planned versioned documentation

Version-specific library documentation belongs to a separate future documentation MCP. The evidence MCP establishes which package and version are present; the documentation MCP supplies matching documentation; OCR combines them. The toolkit does not mirror or store that documentation.

## Governed MCP federation

M7 supersedes the historical M3 direct-composition boundary. Operator registry
configures reviewed upstreams behind one toolkit-owned gateway; external entries
are never passed directly into OCR. The gateway freezes allowlisted tools, exports
operator-owned descriptions and closed input schemas, validates
arguments/origins/DLP/bounds, owns transport lifecycle and
reconciles a content-free receipt. The mandatory internal evidence MCP remains a
separate unreplaceable server and successful evidence use remains required.

GitLab accepts HTTPS upstreams only; local review may also use an explicit
absolute stdio executable with no shell or setup hook. The official SDK v2 is the
primary integration boundary, while wire revisions are negotiated independently
with explicitly supported SDK v1/v2 peers. Upstreams retain tenant/object
authorization responsibility. The current ordinary receipt retains the v0.12/v10 federation contract: used advisory tools, known
failures/denials and accounting mismatches comment-only; uncertain cleanup or an
invalid federation receipt blocks normal publication. Unused services and
successful `review_read` use are not independent approval blockers.

## Bounded review-context enrichment

M5's foundation is established in v0.7.0. It extends the v0.6.3 selection/approval foundation with protected-target policy, stable GitLab discussions, deterministic references, provider-neutral adapters, a separate private context store, opaque handles, fixed `context_list`/`context_get`, isolated OCR sessions, publication DLP, receipt v4, and closed setup/CI-uncertainty outcomes. Receipt v5 in v0.7.1 superseded the result/posting contract without changing the established acquisition boundary. The v0.8.0 release tree adds policy v2 remediation selection, private context-store v2, authenticated toolkit-root ownership, fixed remediation projections, live-username mention commands, and explicit provider-neutral forge views. Toolkit 0.8.7 advanced output to receipt v6 and action receipt v2 for two additional fixed evidence search/coverage tools without reopening provider access or approval authority. Toolkit 0.9.0 advanced the then-current result boundary to receipt v8, advanced the private action receipt to v3 with separately authenticated attempted and completed counters, and added a separately constrained path for an explicitly permitted unprotected GitLab target. That path is comment-only, rejects enriched context, adapters, protected policy acquisition, and direct or inherited external MCP before OCR, omits accepted decisions and structured project guidance, and exposes only immutable repository evidence plus bounded target Rules. It is not protected-policy equivalence and cannot authorize approval. The owner waived the separate enriched OCR+LLM qualification: no receipt proves model-time `context_list`/`context_get`, still-present/evidence-resolved scenarios, or receipt-level raw provider-data leakage inspection. The protected release workflow and independent registry/GitHub readback remain mandatory delivery proof but do not substitute for that absent qualification.

For the current GitLab profile, a closed ordinary receipt binds source H, authenticated current MR diff base/version B, the complete ordinary changed-path selection partition, actual target branch/head T and protection, and protected policy project/branch/commit P as separate identities. An absent `OCR_GITLAB_TARGET_PROTECTION_MODE` selects `auto`: a protected actual target supplies P itself, while an unprotected target can use the same project's captured protected default branch P for rules and eligible context/tool policy without gaining approval authority. Explicit `required` still rejects an unprotected target; explicit `unprotected` keeps the historical limited comment-only profile. The actual review remains B..H even when B differs from T. Detached MR source identity is required; synthetic merged-results and merge-train commits are not silently treated as H. The local entry point does not select GitLab policy or create a platform receipt.

The partial gitlink receipt shares the B/H/T/P identity. It binds a separate
repository coverage claim for reviews containing safely separable gitlinks. A private immutable-tree
plan and qualified OCR projection identify selected ordinary work, while the
native manifest keeps its OCR coverage meaning. The public receipt carries
only closed effective-coverage counts; no skipped pointer or submodule
contents gain finding or approval authority. Historical receipt v13 retains its
frozen readback meaning but cannot satisfy current posting. A v6 pre-execution
status records a no-model gitlink stop.

When a protected policy authority is available, the review acquires only the current MR's authorized forge context before OCR. An immutable `.opencodereview/review-context-policy.json` read only from captured P controls admission, retrieval, model egress, publication, and retention. Protected policy is separate from untrusted source/target code, MR prose, and target-context evidence. The provider authorizes the exact project and current MR, normalizes bounded fields through DLP, and commits admitted records to a run-local context store before opaque handles are minted. Handles bind run, source, projection and expiry without exposing upstream identifiers.

During OCR, the model may list or read only minted handles through fixed toolkit-authored closed-schema tools projected by the mandatory toolkit MCP process. Current policy v4 has no external references; v1-v3 references are parse-only and never execute. Optional external tools use the M7 governed federation gateway with frozen allowlists, admission bounds, DLP and content-free accounting. Context budgets cannot evict repository evidence. Unknown identity, authorization, DLP, completeness, version, protocol or OCR capability fails closed; unavailable, partial, stale or mutated context stays visible and cannot prove absence. DLP-clean metadata and generic discussions do not independently block approval; required-source degradation, any DLP rejection or an admitted remediation thread does. Context cannot change policy, tools, permissions, lifecycle commands, suppression, posting authority or approval.

OCR remains the only model review engine. If a separate contextual adjudication phase is required, M5 waits for a native structured OCR capability instead of running and merging a second toolkit-driven review. OCR uses an isolated owner-only home with deterministic session cleanup; inability to contain or clean ordinary runs blocks publication. An explicit local diagnostic can retain owner-only private state only without a posting receipt, and validated GitLab MR execution rejects it before OCR. Publication validation and DLP are independent from retrieval and model egress and cannot reverse an earlier disclosure to the model.

Before each current-result provider write, draft publication, previous-note
cleanup and possible approval, authenticated freshness checks compare the
captured source, MR diff, actual target and policy authority. A same-branch protected P fast-forward can
finish under the original immutable P after ancestry proof; a rewrite,
retarget, lost protection or unavailable proof blocks the write. Stale and
unavailable diagnostics use closed reasons and preserve earlier review notes.
They cannot establish that a model ran. An actual unprotected target remains
comment-only under `auto`, and an earlier bot approval is not automatically
revoked. Provider read-before-write has a residual race; it does not create an
atomic merge-policy guarantee; a published draft may remain visible if drift
is detected before the rest of that run is published.

Toolkit 0.6.3 remains the historical context-selection, receipt-v3, approval-identity, and GitLab-MR transport foundation tracked by #100. v0.7.0 activated discussion/reference acquisition, the broker/store/handle lifecycle, and enriched mode through BL-023. Toolkit 0.8.7 added protected policy-v3 same-revision CI outcomes. M7 policy v4 removes references from new policy; v1-v3 references remain parse-only and never execute. Governed federation is the sole current external-tool path.

Public qualification uses private-safe controlled peers. Issue-tracker, documentation/wiki, native API, and read-only MCP bridge peers are validated only behind the broker with dedicated credentials, real process/TLS protocol and persistence evidence, hostile-provider cases, installed-artifact/real-OCR gates, and explicit model-dependent claim limits. Vendor-specific production clients are not added by M5.

## Established project policy and guidance

### Implemented accepted-decision metadata

`.opencodereview/accepted-decisions.md` evolves into tolerant semi-structured Markdown while preserving the existing heading-and-rationale format:

```markdown
## generated-client-timeout
The generated client retains its provider timeout so regeneration stays reproducible.

- Scope: `src/client/generated/**`
- Category: performance
- Review after: 2026-12-01
- Owner: client-platform
```

Metadata is optional and unknown fields do not invalidate the document. Only decisions from the captured policy authority P may enter a review; protected P can differ from actual target T. Local policy comes from the immutable selected base without a forge-protection claim. Scoped summaries enter the bootstrap only when relevant; complete rationale may be exposed through evidence MCP. Decisions remain contextual evidence, not unconditional suppression or permission to ignore unrelated findings.

### Implemented policy-derived AGENTS.md and CLAUDE.md evidence

The evidence engine selects applicable root and ancestor guidance before immutable policy-authority P blob reads, excludes guidance touched by the current merge request, and orders it root-to-file with deterministic same-directory precedence. An explicit policy-document budget and domain-isolated store admission prevent unrelated guidance from evicting applicable or sibling evidence. Bootstrap carries only safely rendered policy paths, scopes, and toolkit-generated applicability hints; full redacted text remains available through the built-in evidence MCP. Schema-v3 readback rebinds structured policy provenance and applicability to the atomic snapshots, while historical text records retain explicit legacy provenance. Guidance is non-authoritative repository evidence and cannot change policy, permissions, posting, findings, or authorize actions. The evidence MCP is the complete delivery contract. Stable v0.6.0 and its independently verified publication receipts establish this policy-and-guidance milestone; later target-policy identity improvements extend the established boundary rather than reopening it. A future native OCR adapter is justified only by a demonstrated target-ref-aware capability.

## Conditional profiles and quality measurement

Qualified OCR releases expose explicit per-run provider/model overrides, additive result identity, and an independent aggregate review budget. Toolkit v0.7.1 normalizes only closed privacy-safe token buckets and distinguishes OCR-wide tool totals from verified MCP-server and evidence-action counts; OCR remains authoritative for provider telemetry, and the toolkit adds no exporter. Direct operator settings remain the current contract. Model-profile aliases such as `economy`, `standard`, or `strong` are parked until repeated use demonstrates that aliases are needed and the owner approves a closed matrix. A profile cannot hide aggregate, per-file, or tool limits that change review completeness; those remain explicit inputs with partial coverage reported normally.

The completed [BL-017 signal-ownership audit](review_signal_ownership.md) reaches
`no-new-layer`. OCR owns provider, request, latency, cost, grouping, round, and
tool telemetry. The toolkit owns only deterministic closed result, receipt,
context, publication-DLP, posting, and approval projections. OCR group
keys contain changed paths, its labels are model-produced, and its private
session can retain provider-native reasoning/tool state, so none becomes a
toolkit metric, routing input, public summary, or approval authority. A single bounded
toolkit-authored failure diagnostic derived from closed retry-report enums and
counts is operator feedback, not a second telemetry or exporter layer.

Automatic routing is conditional on stable evidence, latency, token, and review-quality metrics. If activated, it is deterministic, conservative, observable, never changes explicit coverage controls, and never routes a merge request to a full-repository scan.

## OCR compatibility policy

Fast-moving upstream compatibility is a product capability, not an ad hoc version string update. One machine-readable manifest should define recommended and tested OCR releases and known capabilities. Version and capability inspection is centralized, additive output fields are parsed tolerantly, and required contract removal fails closed.

Contract tests cover the supported release set. Exact-tag manual qualification enumerates unseen stable upstream releases, verifies official checksums before bounded machine probes, and records reproducible evidence. Ordered candidates retain the current tested baseline while each classification uses its adjacent predecessor. A conservative same-minor maintenance classifier may prepare one cumulative compatibility patch only when the sequence is contiguous, every consumed contract remains stable, and no release notes contain a feature or other material signal. Minor/major, feature-bearing, ambiguous, changed, failed, or mixed candidates always require human qualification. No lane writes directly to `main`: updating the manifest or recommended version remains a separate reviewed, checksum-pinned change with the normal protected PR and release gates.

## Historical and migration-only evidence

The [evidence migration matrix](execution_history/evidence_migration_matrix.md) records the removal gates and parity evidence for the pre-0.4 `context/*` implementation. It is historical audit material, not a description of current runtime flow or an authority for future backlog scope.

## Architectural invariants

- Repository and external content are untrusted, bounded, redacted, and rendered safely.
- Evidence retains origin and trust level; content cannot promote itself into policy.
- Core evidence behavior is provider-neutral; forge-specific orchestration and publication stay behind adapters.
- OCR remains the only review and agent engine. Forge write tools stay toolkit-owned; the trusted OCR process is not isolated from inherited operator credentials.
- Bootstrap and MCP use one evidence model and one collector path.
- Built-in and external MCP tools are explicit, read-only, bounded, and auditable.
- Runtime dependencies are limited to documented package or process boundaries; federation and bounded text parsing have explicit dependency owners.
- Public documentation and examples use operational names with safe placeholder hosts and credentials; controlled fixtures remain private-safe.
