# DLP causal review

## 0.18.3 historical replay

The [historical replay](../../tests/test_dlp_historical_replay.py) tests the
same synthetic inputs in publication and the offline audit. Interpret the
following expectations per role. One source line can legitimately have two
different outcomes.

| Family | Required admission | Independent protection |
| --- | --- | --- |
| #248, #292, #314, #338 | Complete decimals, versions, grouped amounts, local networks, clocks and dates | Contacts and credentials on either side remain blocked |
| #251, #282, #337 | Complete symbolic reference or verified variable use in its source role | A compound credential field loses the standalone exception. Prose cannot borrow verified code syntax |
| #253, #286, #297, #358 | Inert formatting, complete binary-size assignment, date range and parsed local heading | Formatted phone numbers remain private. Literal code cannot assume Markdown link semantics |
| #250, #339 | Keep a safe sibling and usage when the other finding is withheld | Check omission counts and the actual primary detector |
| #427, #429 | Bare vocabulary in ordinary prose | [Schema-specific checks](../../tests/federation/test_schema_publication.py) retain protected references and independent forbidden origins |
| #452 | All six adjacent count and ISO day examples in both roles | The separate phone and the whole document containing it stay protected in both roles |

Before the fix, the ten-line #452 sample has six false blocks among nine
benign lines per role (66.7%). The control phone has zero missed detections
in one attempt per role. Whole-document probes are separate from lines.
After the change, the [audit comparison](../dlp-audit.md#replay-and-compare)
recorded 12 newly admitted role observations and zero remaining false
blocks on this sample. Both phone and both document protections remained.
The old detector treated a short count and a day as one phone-shaped span.
The publication check now verifies the whole pair before accepting it.
Reject a preceding percent sign as well as a fragment marker so an encoded
heading cannot supply the count.

The wider baseline uses the tracked tree at `94342c5`, split into tests
and all remaining files to stay within the unit limit. Treat different
outputs as a review queue. In particular, repeated calendar-style versions
in dependency metadata can look like phone numbers. A file name or the
frequency of a spelling cannot establish the role of an arbitrary number.
The replay changed six decisions, all for the same bare count-and-day
example in the plan and the two earlier tests. Review confirmed all six.
There were no new rejections. The 3,370 unchanged rejections were unclassified
and kept the broad comparison at exit 1. They are outside the labeled sample.

The [paired regression set](../../tests/test_dlp_historical_replay.py) tests
each listed family in prose and literal code. Each historical family has
one benign example and eight protected combinations per role (four controls
on both sides). The counts below are per family and per role.

| Synthetic families | Benign withheld | Protected admitted |
| --- | ---: | ---: |
| Decimal, network, version, symbolic reference, markup, timestamp, grouping, calendar, loopback, range, size assignment, prose | 0/1 (0%) each | 0/8 (0%) each |
| Count with ISO day | 0/6 (0%) | 0/48 (0%) |
| Dated package entries, including releases with separate build dates | 0/5 (0%) | 0/40 (0%) |
| Quoted requirements, byte limits and loopback port templates | 0/5 (0%) | 0/40 (0%) |
| Ten-line audit of count and day, including three additional clear controls | 0/9 (0%) | 0/1 (0%) |

These are regression outcomes on a small labeled set. They do not estimate
production precision.

### Dated package versions

The initial lockfile check counted 103 artifact lines and three specifiers.
Checking every rejected line against the parsed lockfile at `982546f` also
identified versions with separate build dates. The full baseline was 105
artifact lines and four constraints per role. One release of a single
package accounted for 97 of those lines. Count a repeated release separately
from the number of distinct grammar problems.

The normalized phone detector saw a sequence of dotted digits without
the package context. Require the exact version, a valid calendar day and
a bounded [dependency entry](../security.md) for publication. A URL alone
cannot establish this interpretation. Test both roles with incomplete
entries, impossible dates, contact labels and independent protected values.
The labeled nine-line audit admitted all ten benign role observations and
kept four protected lines in both roles plus both whole-document protections.

The frozen replay covered 96,297 test units and 137,959 other units. Only
the 109 verified lockfile lines changed, each in both roles. There were
no new rejections or unexplained admissions. The 2,688 test observations
and 568 other rejections remained unclassified and unchanged. Both broad
comparisons returned 1. The labeled comparison returned 0.

### Follow-up on the 3,256 remaining observations

Reconstruct the same 844 files at `982546f` and verify their fingerprints
against the retained inventories. Match every rejection by file, unit,
role, detector, reason and evidence. Replaying with just the refreshed
dependencies changed no decisions. Classify exact observations in the
private audit state. A label never changes runtime behavior.

| Classification | Observations | Basis |
| --- | ---: | --- |
| Confirmed false blocks | 63 | 40 loopback templates, 12 byte limits, 8 quoted requirements and 3 whole-file decisions |
| Expected protection | 881 | 450 email examples, 249 contact controls, 80 credential literals, 70 document boundaries and 32 unsafe presentations |
| Conservative ambiguity | 2,312 | 1,240 possible credentials or references, 511 other numeric matches, 407 whole files and 154 possible addresses or mentions |

The 60 line observations represent 30 lines in two roles. Independently
replacing only the loopback template in two synthetic peers explained the
three additional whole-file decisions. Two other whole-file refusals in
literal code remained in force. The manifest still triggered a displayed
phone check and the qualification peer triggered the HTML tag check.
Do not grant an entire file the authority of one verified line.

After review, both comparisons returned 0. The test corpus gained 40
admissions and the remaining files gained 23. No new rejections, lost
protections or unexplained admissions remained. The ambiguous group still
requires stronger evidence before any policy change. Outside this sample,
generated cases also caught IPv4 ports immediately before escaped terminal
punctuation or a closing tag. Recheck the exact projected text and reject
invalid ports, arbitrary entities and neighboring contacts.

## 0.14.6: safe presentation and exact material boundaries

The authenticated public corpus is the toolkit tree at immutable revision
`72abb6039f82d0601d8207326c1ddff27caf7413`: 121583 units in 452 files.
The published 0.14.5 baseline has 2192 rejected role observations. Final
post-review replay retains 1510: 708 former rejections are admitted and 26
conservative source-boundary rejections are added. No annotated protection is
lost, and retained primary reasons do not change. These are observation
counts, not a false-positive rate or a universal precision/recall claim.

| Former primary detector | Admissions | Basis |
| --- | ---: | --- |
| HTML-like tokens | 273 | Original and hidden material checks followed by visible inert presentation |
| HTML comments | 97 | Complete content remains checked and visible; no hidden execution |
| Markdown destinations | 320 | Independent material and destination validation; images become ordinary links |
| Email | 6 | Exact original Markdown opening delimiters, not a repeated-text search or domain exception |
| Credential-like material | 12 | Complete formal-reference carriers agree in raw and encoded form; continuations remain checked |

All 1611 originally unannotated observations have individual causal dispositions:

| Disposition | Observations | Meaning |
| --- | ---: | --- |
| Confirmed benign | 583 | Reproduced errors corrected by presentation, delimiter positions or complete carrier proof |
| Expected protection | 891 | Address forms, nonempty credential/auth material, explicit contact shapes or unsafe controls remain protected, including synthetic fixtures |
| Conservative ambiguity | 137 | 101 unqualified credential roles, 27 incomplete numeric roles, eight literal-delimiter roles and one incomplete destination fragment lack the specified proof |

Every conservative entry retains its concrete missing evidence. Classification
does not make that evidence available or suppress scanning. The 26 additional
rejections concern quoted absent/masked values inside unqualified calls and
comparisons. They are not claims that 26 secrets were found: neither a separator
nor a partial quote inventory proves independent complete data. A repository,
test path, function name or language extension cannot waive that boundary.

The old annotations included 117 expected-protection and eight conservative
observations whose rejection depended only on formatting. Their migration is
explicit: independently checked inert presentation replaces blanket rejection.
No credential/contact-material exception follows from that change. Every new
admission crosses the production projection and inverse phone, email, credential,
configured-secret and forbidden-origin checks. Exact identities, source facts and
verdicts stay in authenticated private audit state, never runtime allowlists.
Authorized private replay results remain private.

## 0.14.5: complete source and calendar interpretation

The release corrects complete calendar-clock interpretation and unavailable
literal-source proof for short fields in large files. It does not turn a
successful parser result, a filename, or a lower rejection count into permission
to publish. This matrix records the disposition of all fourteen historical
conservative categories; individual correspondence and current replay judgments
stay in private audit state.

| Category | Synthetic example or boundary | Disposition and required proof |
| --- | --- | --- |
| Missing literal proof | `List<Entry> value;` in a large immutable text file | Corrected: validate the entire Git blob and capture the exact bounded excerpt. No fragment syntax authority. |
| Unproved credential value reference | `id-token: write` | Conservative: a permission-map key is not an absent credential. Field names do not confer authority. |
| Literal or computed credential material | `api_token = lookup("CONFIG_TOKEN")` | Conservative: calls and literals do not establish the value's absence. No execution, alias tracing or inferred environment lookup. |
| Raw profile reference without syntax authority | `def probe(token: str):` as arbitrary text | Conservative in prose; a qualified immutable source role can refine the separate code field. Parsing the standalone string cannot grant that role. |
| Numeric candidate without a complete technical role | `component minimum 2026.10.19` | Complete calendar clocks are corrected. Other numbers still require a bounded technical grammar; a dependency-looking name is insufficient. |
| Additional unproved numeric composition | `to0.12.0/1.13.2` | Conservative: glued or partial tokens cannot borrow a neighboring version's interpretation. |
| Secondary unproved identifier role | `TKT-008/009/010/015/016/017` | Conservative: no ticket-prefix allowlist or arbitrary identifier waiver. |
| Numeric operators without authorized syntax | A quoted expression assembling a version comparison | Conservative: source text describing a computation is not its evaluated result. Unknown syntax and embedded strings keep ordinary checks. |
| Unproved or invalid network token | `network 192.0.2.1/255.0.255.0` | Conservative: invalid masks/addresses do not qualify the complete-network exception. No extension or repository exemption. |
| Aggregate source or role ambiguity | Whole-file probe containing multiple roles | Conservative: absence in one line or sink cannot establish absence across the aggregate. Preserve the whole-file and line observations separately. |
| Aggregate requiring complete material replay | A document containing technical values and independent contacts | Replay the complete original and derived representations. A safe technical token cannot erase adjacent material. |
| Whole-unit literals close reference refinement | An entire source excerpt containing a reference and a nonempty literal | Conservative: the bounded syntax rule cannot establish absence for that mixed unit. Narrow line proofs do not authorize the aggregate. |
| Whole unit outside the code-proof budget | A file larger than the publishable code-field bound | Conservative: an audit whole-file unit is not an enlarged publication field. Identity proof does not enlarge fragment limits. |
| Historical oracle correction | `limit = 8 * 1024 * 1024` supplied without a source role | Retain the corrected conservative oracle. Numeric syntax alone does not prove arithmetic intent; the exact qualified source-code path remains separate. |

Calendar qualification checks every numeric candidate against its complete
calendar token, including clock, fractional seconds, timezone and boundaries.
Explicit contact context still wins. Independent inverse controls append phone,
email and credential material; source identity never bypasses those checks.

The historical pre-0.14.5 audit HMAC key is unavailable. Those records remain
unverified locator hints. Fresh authenticated baseline/candidate runs use the
same selected inputs and environment. Where a historical locator corresponds to
that immutable input, retain both identities with that limited correspondence;
it does not authenticate the old record. Unrecoverable locators remain explicitly
unknown. No old classification becomes a current exemption.

Current admission changes have independently reviewed calendar or exact-source
bases. Retained rejection changes are distinguished as newly verified source
facts, independently retained control/material checks, or a different primary
reason after the calendar correction. An unchanged rejection is not evidence
that its material is sensitive; unresolved roles remain conservative.

The executable evidence is in the datetime and source-context property families,
`test_source_reader.py`, `test_source_suggestions.py`, `test_audit_proof.py`,
`test_opaque_code_proof.py`, and `test_opaque_code_publication.py`. The optional
[parser qualification](../development.md#supplemental-parser-qualification)
retains concrete counterexamples to borrowing authority from Tree-sitter,
Pygments or PIISA's lexical stage. It adds no runtime dependency or model.
