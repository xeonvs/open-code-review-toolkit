# Roadmap

This roadmap tracks delivered capabilities and future work without calendar
commitments. [PLANS.md](PLANS.md) owns active execution. The
[toolkit strategy](docs/engineering/toolkit_strategy.md) owns implemented
architecture; [execution history](docs/engineering/execution_history/README.md)
owns completed milestones and releases. The [backlog](docs/codex/TASKS_BACKLOG.md)
keeps stable task IDs, dependencies, activation signals, next actions and exit
criteria.

## Milestones through 0.20.0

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
| M6 · Profiles and measurement | Partly delivered | The [signal ownership audit](docs/engineering/review_signal_ownership.md) is complete. [Telemetry](docs/telemetry.md) covers sampled feedback, spend and version comparisons. Operators select a model directly. Named profiles and automatic routing remain outside the product. |
| M7 · Governed federation | Established | A [registry and gateway](docs/engineering/governed_federation_contracts.md) enforce tool admission, resource limits and accounting. HTTPS authentication uses operator-supplied credentials. |
| M8 · Further extensions | Partly delivered | Bounded fuzzing (BL-019) is complete. [GitHub Actions evidence](docs/review-context.md#github-actions-references) shipped in 0.19.0. Verification of declared MR stacks remains conditional. |

### What 0.20.0 adds

- **Developers** can distinguish selected files from exclusions, see why
  history could not be saved and [evaluate a reviewer](docs/model-study.md)
  against known defects.
- **GitLab teams** can opt into [file reuse on disposable runners](docs/gitlab.md#experimental-file-reuse).
  Shortened reviews keep prior discussions open and block automatic approval.
  [Telemetry](docs/telemetry.md#gitlab-file-reuse) distinguishes verified skips from lost history.
- **Teams** can see repeated warning counts and admitted unfinished-file
  details even when publication filters other text. Ambiguous credential-like
  test counts remain protected. [Use unambiguous wording](docs/local.md#offline-dlp-audits).
- **Budget owners** can use the same [Review limits](docs/configuration.md#token-controls)
  locally and in GitLab and compare [usage across versions](docs/telemetry.md#compare-review-versions)
  for comparable workloads. Measuring the cost of a confirmed defect still
  requires someone to verify the findings.

## Remaining work

| Outcome | State | Scope and activation | Owner |
| --- | --- | --- | --- |
| Verify a declared stack of GitLab merge requests | Conditional | Compare an operator-supplied list and pinned heads with observed revisions. Keep per-layer coverage separate from the final change. Evaluate against manual checks on an approved representative stack. | [BL-025](docs/codex/TASKS_BACKLOG.md#bl-025-verify-a-declared-stack-of-gitlab-merge-requests) |
