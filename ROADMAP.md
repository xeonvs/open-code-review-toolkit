# Roadmap

This roadmap tracks delivered capabilities and future work without calendar
commitments. [PLANS.md](PLANS.md) owns active execution. The
[toolkit strategy](docs/engineering/toolkit_strategy.md) owns implemented
architecture; [execution history](docs/engineering/execution_history/README.md)
owns completed milestones and releases. The [backlog](docs/codex/TASKS_BACKLOG.md)
keeps stable task IDs, dependencies, activation signals, next actions and exit
criteria.

## Milestones through 0.19.2

The [release index](docs/engineering/execution_history/README.md#release-index)
tracks delivery by version. This table uses the historical M0–M8 identifiers
to show which capabilities teams can rely on and where work remains.

| Stage | Outcome | Product boundary |
| --- | --- | --- |
| M0 · Foundation | Established | [OCR compatibility](docs/compatibility.md), release checks and repository security gates. Each new OCR version still needs qualification. |
| M1 · Repository evidence | Established | Immutable Git snapshots, typed changes, bounded storage and [read-only evidence tools](docs/review-context.md) supply context to OCR. |
| M2 · Ecosystems and frameworks | Established | [Static collectors and framework support](docs/engineering/toolkit_strategy.md#established-evidence-domains-and-conditional-extensions) include GitHub Actions references. Additional ecosystems require a demonstrated gap. |
| M3 · Direct external MCP | Closed and superseded | The historical qualification is complete. M7 replaced direct passthrough. There is no fallback to it. |
| M4 · Project policy | Established | [Target-derived decisions and guidance](docs/engineering/toolkit_strategy.md#established-project-policy-and-guidance) prevent a change from defining its own review exceptions. |
| M5 · Review context | Established | GitLab discussions, remediation and same-revision CI evidence are available under [bounded context rules](docs/engineering/toolkit_strategy.md#bounded-review-context-enrichment). A separate live model qualification was waived. Legacy policy references remain parse-only. |
| M6 · Profiles and measurement | Partly delivered | The [signal ownership audit](docs/engineering/review_signal_ownership.md) is complete. [Telemetry](docs/telemetry.md) covers sampled feedback, spend and version comparisons. Operators can select a model directly. Named profiles and automatic routing remain outside the product. |
| M7 · Governed federation | Established | A [registry and gateway](docs/engineering/governed_federation_contracts.md) enforce tool admission, resource limits and accounting. Managed OAuth remains conditional. |
| M8 · Further extensions | Partly delivered | Bounded fuzzing (BL-019) is complete. The [Actions evidence slice](docs/review-context.md#github-actions-references) of BL-010 shipped in 0.19.0. Other extensions have separate triggers below. |

### What 0.19.2 adds

- **Developers** can distinguish selected files from exclusions, see why
  history could not be saved and [evaluate a reviewer](docs/model-study.md)
  against known defects.
- **Teams** can see repeated warning counts and admitted unfinished-file
  details even when publication filters other text. Ambiguous credential-like
  test counts remain protected. [Use unambiguous wording](docs/local.md#offline-dlp-audits).
- **Budget owners** can compare [usage across versions](docs/telemetry.md#compare-review-versions)
  for comparable workloads. Measuring the cost of a confirmed defect still
  requires someone to verify the findings.

## Remaining work

**Conditional**
requires a demonstrated need and an approved bounded scope; **parked** has no
current activation signal. A qualified upstream capability alone does not activate
a new toolkit product or expand trust.

| Outcome | State | Scope and activation | Owner |
| --- | --- | --- | --- |
| Further ecosystem/framework evidence | Conditional | One demonstrated missing pack with deterministic semantics, provenance, scoped completeness and common MCP validation. | [BL-010](docs/codex/TASKS_BACKLOG.md#bl-010-add-evidence-packs-from-demonstrated-use-cases) |
| Federation authentication and more forges | Conditional | A real upstream OAuth requirement or funded forge use case, preserving resource authorization and provider-neutral lifecycle boundaries. | [External integrations](docs/codex/TASKS_BACKLOG.md#external-integrations), BL-012 and BL-021 |
| Related-change or combined-delivery review | Conditional | An explicitly approved product/graph, immutable revision and publication contract, bounded resources and a separate implementation plan. | [BL-025](docs/codex/TASKS_BACKLOG.md#bl-025-evaluate-optional-review-of-related-mrs-and-delivery-sets) |
| File configuration and explicit model profiles | Parked | Repeated operational evidence must show direct settings are insufficient; choose one closed schema or matrix before implementation. | [Configuration and model profiles](docs/codex/TASKS_BACKLOG.md#configuration-and-model-profiles), BL-020 and BL-016 |
| Evaluate a Toolkit change | Parked | Only on a separate request for a specific decision requiring matched reviews. | [BL-026](docs/codex/TASKS_BACKLOG.md#review-evaluation) |
| Automatic profile routing | Conditional | Depends on explicit profiles, an owner-approved quality/cost policy and representative offline replay. | [BL-018](docs/codex/TASKS_BACKLOG.md#bl-018-evaluate-conservative-automatic-profile-routing) |

## Ordering notes

- Keep completed work out of future-work tables. A finished extension does
  not automatically activate adjacent work.
- Extend the existing evidence, framework, policy and federation owners. A new
  language rule does not supply a framework evidence pack; authentication does
  not supply object authorization.
- Versioned documentation remains a separate integration: the toolkit supplies
  package/version evidence and does not store documentation.
- Conditional profiles retain the existing signal-ownership conclusion and
  explicit budget/completeness controls. No new telemetry layer follows from
  upstream viewer, session or diagnostic changes.
