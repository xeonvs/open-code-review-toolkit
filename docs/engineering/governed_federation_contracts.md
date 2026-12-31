# Governed MCP federation contracts

Governed federation keeps OCR as the only model/review loop. The toolkit mediates
external tool use; upstream services remain responsible for tenant/object authorization. This
contract supersedes M5's external adapter acquisition architecture only. Internal
repository evidence, immutable forge acquisition and the separate context store
retain their existing owners and admission rules.

## Ownership and startup

The internal evidence MCP is mandatory and cannot be replaced by operator
configuration. A separate federation gateway exports only operator-allowlisted
tools. Configuration parses the registry; federation owns schema validation,
transport, dispatch, cache and lifecycle; review_runner coordinates admission;
shared receipt/reporting owners interpret content-free results.

For GitLab, the current `auto` profile may use an already configured federation
gateway when the actual MR target T is unprotected and the same project's
captured default branch P is protected. The registry and the gateway retain
their independent operator/tenant/object/origin/DLP/budget gates; P does not
install a tool or expand a credential. An absent setting selects `auto`;
explicit `required` rejects an unprotected T, and explicit `unprotected`
retains its historical limited profile without federation. Local review keeps
its own explicit configuration and does not initiate GitLab policy selection.

Before OCR starts, an owned background async worker connects to configured
upstreams, discovers and freezes their allowlisted tool names, validates the
operator-owned schemas and metadata, and reports readiness. The same sessions
remain alive for execution.
OCR connects through a minimal fixed stdio relay to a private Unix socket. The
socket directory is owner-only and the session accepts one bound client. No
upstream secrets are serialized into OCR configuration or relay arguments.

Shutdown stops admission and discards buffered relay output so a stalled
reader cannot delay cleanup. It settles outstanding requests and clears caches.
Each SDK client enters and exits on its own task. Discovery stays sequential.
On shutdown the tasks close sessions and reap owned process groups concurrently
within the worker's existing join limit. Only verified
cleanup permits finalized receipt admission. Unknown cleanup blocks publication.
This is process ownership, not a sandbox against an operator executable escaping
its process group or a compromised host.

## Registry version 3

`OCR_MCP_SERVERS_JSON` is a strict object with `version: 3` and a `servers` object.
Each server has `transport`, `tools`, optional HTTPS `auth` and `headers_from`.
HTTPS transport is `{type: https, url: ...}`. Local-only stdio transport is
`{type: stdio, command: ..., args: [...], env_from: {...}}`; the executable is an
absolute operator-selected path and env_from maps child names to source names.
GitLab accepts only HTTPS. An empty registry configures no external services.

Tool keys are upstream tool names; values require an operator-authored `description`
and closed `input_schema`, and hold optional `assurance` (default `advisory`, or
explicit `review_read`) and `resource_origins`. The gateway exports and validates
only that operator interface; a live upstream description or input schema has no
model or argument authority. Origins default to the configured HTTPS endpoint
origin; explicit additional origins authorize only URL-shaped arguments, never
toolkit link retrieval. Registry fields contain no credential values. Auth uses
scheme `Bearer` and token_from naming an environment variable; headers_from maps
header names to variable names.

Server/tool components start with an ASCII letter, contain ASCII letters, digits,
underscore or hyphen, and cannot contain `__`. Exported `server__tool` aliases are
at most 64 characters and cannot collide with toolkit tools. Unknown fields,
unsafe combinations, missing secrets/tools and unsupported schemas fail before
model execution. Server metadata and notifications cannot expand the frozen
inventory or promote assurance.

## Dependency and protocol boundary

The federation package uses the official MCP SDK v2, JSON Schema validator,
httpx2 and anyio. This is the documented exception to the zero-runtime-dependency
baseline; SDK extras and another framework are unnecessary. Reporting and pure
receipt validation must not import the SDK or start transport machinery.

SDK major versions are not wire protocol revisions. Negotiate separately with
OCR and each upstream, using SDK automatic modern discovery/legacy initialization.
Qualified SDK v1 and v2 peers run in separate environments. Do not require OCR to
adopt Python SDK v2. Unsupported revisions or optional capabilities fail explicitly.
No sampling, roots, elicitation, OAuth, server-directed headers or model retries
are enabled by federation.

For HTTPS use SDK transport with a bounded raw-byte wrapper, explicit timeouts,
connection limits, trust_env disabled, max_redirects zero and no cookie authority.
Reject compressed bodies before decoding. Observe cleanup HTTP results independently
because SDK exit alone does not prove successful server-session deletion. Stdio
uses the public SDK transport interface with toolkit-owned bounded framing and
process cleanup; the stock unbounded line reader is not an admission boundary.

## Bounded schema and calls

Initial limits are fixed, named product defaults: 16 servers, 128 exported tools,
64 KiB registry, 16 KiB per schema, schema depth 12, 512 nodes, 64 object properties,
32 enum values and eight combinator branches for response schemas. Reject references,
regex constraints, dynamic/executable schema extensions and unsupported keywords
rather than ignoring them. Operator input schemas additionally require an explicit
top-level object, `additionalProperties: false` on every object, explicit item
schemas for arrays, and one concrete JSON type per node; combinators cannot broaden
argument data classes. Validate this profile before model execution.

Arguments have 32 KiB, depth 16 and 1,024-node bounds. Responses have 256 KiB,
128K-character and 128-item limits, with 2 MiB admitted run aggregate. There are
64 model calls, concurrency four, 30-second call deadlines and a 300-second run
deadline. The run clock includes time spent waiting for the model. Expiry
ends tool access and disconnects the relay before waiting for listener shutdown.
Only session deletion may finish past the deadline. After a fully read HTTP
429 or 503, retry a bodyless DELETE with a session ID at most once if
cleanup has no prior failure. Honor a single valid Retry-After in seconds
or HTTP date form. Skip the retry if the delay would consume the remaining
time. Only 503 permits a missing header, with a 100 ms delay. Both attempts use the same
request and share a 30-second limit including the delay and response bodies.
Both consume the original request and byte budgets. A first 405 indicates
that client termination is unsupported. After a 503, only 200 or 204
confirms recovery.
Wire traffic is independently bounded to 256 requests and 8 MiB. Cache
holds at most 32 entries and 1 MiB. Metadata totals at most 128 KiB.

Every argument crosses the operator schema, origin policy and outbound DLP before
upstream dispatch. Every response crosses content-kind/bounds/inbound DLP before
delivery. The gateway validates every operator description and input schema before
opening any upstream connection, with DLP applied when enabled. Live upstream
descriptions and input schemas are never exported. Rejected, truncated or incomplete
content is never returned partially. Returned links remain inert. Reuse context.dlp
rather than another secret/PII detector; fixed authority instructions and lifecycle
code prevent external text from becoming policy or publication authority.

Every delivered result string is also bound to its source server, including text
content and structured keys and values. Before dispatch, a destination rejects raw
exact matches, normalized exact matches and bounded long excerpts from both forms
learned from every other server. Excerpt matching requires at least one non-whitespace
character. The closed argument schema authorizes the argument keys, and the
provenance check applies to model-selected values. A queued call
checks again when it can dispatch to the upstream. Tools on the source server
may reuse their own results. The gateway registers provenance when delivering both
cached and shared-flight results.

### Publication of MCP schema names

The gateway registers descriptions and model-visible input schemas before OCR
starts. The bounded schema walk distinguishes fixed keywords and type names,
declared property names and external data. An exact word from the
[packaged vocabulary](../../src/ocr_toolkit/context/dlp/schema_words.json)
in a `properties` map or its matching `required` list can appear bare in
publication prose. For example, a schema declaring `version` does not suppress
“The version is wrong.” This also covers short standalone parenthetical
phrases such as “(version mismatch)”. Indented Markdown code blocks
retain their original code context even on the first line. Explicit
references such as `record.version`, quoted
names and assignments still match. Literal code and diagram labels retain
strict token checks. Unknown names and noncanonical spellings stay strict.

The versioned resource groups names by review, source, query and data.
Those groups aid maintenance and confer identical permissions. Only installed
package data supplies the vocabulary. Missing, invalid or oversized data
leaves every name strict. The [private audit](../dlp-audit.md#mcp-field-names)
can measure overlap without granting exceptions.

Descriptions, defaults, examples, enum members and other data retain their
own registrations. Each delivered result independently registers text,
structured keys and values, including on cache hits. Identical spellings keep
all applicable protections regardless of registration order. Short structural
keys match whole tokens. Rejections count the applicable source classes once
per unit. Schema words use a bounded token scan independent of vocabulary size.
The long-excerpt scan budget counts indexed
windows and source-corpus passes. A scan that exceeds its independent work or
representation limits fails closed. The federation receipt remains content-free.

### Result caching

Cache only fully admitted successes, using server/tool/canonical arguments within
one run. Each caller, including a cache hit or shared-flight waiter, gets its own
attempt and terminal outcome and consumes delivery budgets. One waiter's cancellation
does not silently cancel the other waiters' shared operation.

File selection does not isolate an external result. OCR may group the remaining
files differently after an exclusion, and the gateway tracks publication and
cross-server restrictions across the run. A file with no direct calls in the
previous trace is insufficient proof of independence.

Explicit local `--reuse` starts a fresh gateway and binds the live registry
and selected secrets by keyed comparison. The socket is invocation-specific.
Only clean singletons with a verified native trace, matching shared inputs
and no external requests, additional reads or replay operations qualify.
Changed heads also require the static dependency check and a bounded veto
on references through unchanged files. If every group qualifies and
no diagram is requested, confirm the empty assignment through OCR and
reconcile the fresh gateway receipt. Keep the original completion IDs.
A requested diagram still needs its owner.
No prior comments, gateway material or calls are restored. An isolated
file completion or native checkpoint cannot substitute for group proof.
The offline preview still refuses and the internal group-only path runs in full.

Protected GitLab jobs with context off can also use clean singletons from
the direct parent under these checks. A partial context-off job can
forward eligible files through a verified chain back to the full job. Enriched jobs can record signed groups with a governed
HTTPS registry. Posting rechecks its keyed identity in both modes. The same enriched
dispatch gate applies with or without a gateway. A reconciled, successful
advisory call still blocks approval. The caller must be reviewed again.
Only a clean final v2 receipt with matching, successful attempts for all
aliases can seed fresh history. A timeout without attempts also fails.

## Receipts and outcomes

`ocr.federation/v2` is a closed content-free finalized receipt bound to run_id.
Its state is `finalized` or `finalized_timeout`. The latter requires verified
cleanup and terminal accounting, keeps the full run's publication protections
and forces degraded reconciliation even with no failed calls. It does not
invent a tool attempt. A failed cleanup still prevents publication.
The receipt includes cleanup state and a mapping of exported aliases to server, assurance,
attempted, completed, denied, failed, timed_out, dlp_rejected, oversized, cache_hits
and single_flight counts. Each alias also records closed argument/result DLP gate
counts by `forbidden`, `invalid_text`, `limit`, `pii`, and `secret`. Result-gate
rejection means external context was unavailable to the review; it is not an
OCR finding or publication omission. Configured unused aliases have zero counts.
No arguments, URLs, response content, paths, identifiers or raw errors enter
this receipt. Historical v1 receipts remain readable, but their aggregate
`dlp_rejected` count cannot identify a gate or reason and must not be
retrospectively attributed.

The applicable toolkit receipt binds federation reconciliation to the authenticated
B/H/T/P review identity and independently admitted native range. Historical receipts
remain readable and cannot authorize a current-result publication. External
gateway counts cannot prove source, target or protected-policy freshness;
those checks occur separately before provider writes.

Each gateway attempt closes exactly once. OCR attempt counts are independent and
must match per alias; malformed arguments rejected by OCR before dispatch cause a
mismatch, not a fabricated gateway count. Used advisory tools, known failed/denied
calls or accounting mismatch make an otherwise admissible review comment-only.
Missing/corrupt/unfinalized receipts and cleanup uncertainty block normal publication.
Unused configuration and successful review_read use do not independently block
approval; every pre-existing approval gate remains enforced.

Stage-aware publication DLP is separately owned by shared reporting contracts:
OCR coverage, publication projection and posting counters remain distinct. Source
classes are recorded at forbidden-value registration, never inferred from retained
rejected text. Source-class counts are bounded overlapping item counts, not an
alternative total omission count. Local output shares validators and formatter
without claiming GitLab protection, publication or approval.

## Legacy migration

Current protected policy v4 does not accept `references`. Policy v1-v3 remains
parse-only for migration: its safe discussion, remediation, CI, budget and
guidance fields retain their established behavior, while references never invoke
a command, endpoint or adapter. Optional references are unavailable and skipped.
Any required reference makes the run required-degraded and comment-only, including
a references-only policy. One private migration warning and at most one bounded
Technical-details warning are emitted per accepted legacy policy.

`OCR_REVIEW_CONTEXT_ADAPTERS_JSON`, its request/response protocol,
`OCR_MCP_REPLACE`, inherited direct OCR MCP entries and legacy registry shapes
fail closed. Operators migrate reviewed external tools into registry v3 and
reassess schemas, origins, assurance and credentials; federation is model-directed
and is not a field-for-field conversion of pre-OCR adapter records.

## DLP mode

`OCR_DLP_ENABLED` is resolved once before acquisition and defaults to enabled.
The strict boolean families are `true|1|yes|on` and `false|0|no|off`,
case-insensitively; another value fails before OCR. False bypasses context and
federation ingress/egress DLP plus publication DLP only. Cross-server result
provenance, schema, size, time, origin, identity, evidence, cleanup and
posting-transaction gates remain active.

Disabled mode emits a prominent private warning and bounded Technical-details
warning, records the effective state in current ordinary or partial receipt, and is always comment-only.
It may expose sensitive material through service/model egress, local Markdown or
GitLab publication, and later re-enablement cannot retract prior disclosure.
Operators should use the complete [local debug invocation](../local.md#private-debug-bundle) before this
escape hatch. Local and GitLab use the same resolved value and formatter.

## Acceptance

Real TLS, stdio child processes, socket relay, installed artifacts and the exact
qualified OCR must cross production owners. Cover mixed SDK peers, startup failures,
malformed-before-dispatch, bounds before parsing, DLP, origins, cache/cancellation,
cleanup, hostile receipts, migration and local/GitLab reporting parity. Synthetic
model peers establish protocol integration, not configured model quality.
