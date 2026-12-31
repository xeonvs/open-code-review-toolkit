# Documentation

This page routes readers to the canonical document for each topic. It does not replace the contracts linked below.

<!-- engineering-workflow:index:start -->
- [ai-assisted-development.md](ai-assisted-development.md)
- [codex/README.md](codex/README.md)
- [compatibility-archive.md](compatibility-archive.md)
- [compatibility.md](compatibility.md)
- [configuration.md](configuration.md)
- [contributor-intake.md](contributor-intake.md)
- [development.md](development.md)
- [diagrams.md](diagrams.md)
- [dlp-audit.md](dlp-audit.md)
- [engineering/README.md](engineering/README.md)
- [gitlab-retest.md](gitlab-retest.md)
- [gitlab.md](gitlab.md)
- [local.md](local.md)
- [model-study.md](model-study.md)
- [operations.md](operations.md)
- [release.md](release.md)
- [reuse.md](reuse.md)
- [review-context.md](review-context.md)
- [review-decision-flow.md](review-decision-flow.md)
- [review-limits.md](review-limits.md)
- [security.md](security.md)
- [telemetry.md](telemetry.md)
<!-- engineering-workflow:index:end -->

## Use and operate the toolkit

- [Get a second opinion on AI-generated code](ai-assisted-development.md) — choose a reviewer, reproduce a finding and adapt instructions for your coding agent.
- [Choosing a review model](model-study.md) — compare findings, coverage and cost on a change with known defects.

- [Standalone local review](local.md) — review workspace edits or commits, check a fix, resume interrupted work or compare against a plan.
- [Reuse across fixes and pushes](reuse.md) — compare local and GitLab history, diagrams, external MCP and Analysis.
- [GitLab integration](gitlab.md) — installation, operating modes, bot setup, and provider behavior.
- [Environment configuration](configuration.md) — supported variables, owners, exact defaults, and trust boundaries.
- [Experimental GitLab file reuse](gitlab.md#experimental-file-reuse) — trusted job setup, eligible files and recovery across disposable runners.
- [GitLab review operations](operations.md) — posting, approval, discussion commands, reruns, and failure handling.
- [Optional change diagrams](diagrams.md) — flow/sequence selection, modes, budgets and failure behavior.
- [Review decision flow](review-decision-flow.md) — canonical Mermaid maps for execution, diagnostics, DLP, publication, and later actions.
- [Bounded review context](review-context.md) — context modes, policy selection, adapters, DLP, store/MCP, and remediation threads.
- [OCR compatibility](compatibility.md) — supported upstream versions, qualification, and checksums.
- [Security and trust model](security.md) — threat boundaries and safe deployment requirements.

## Contribute and release

- [Development guide](development.md) — local environment, tests, quality gates, and implementation checks.
- [Protected contributor intake](contributor-intake.md) — maintainer setup, dependency ownership, and merge checks.
- [Private DLP audits](dlp-audit.md) — offline corpus diagnosis, exact expectations, replay and owned source cleanup.
- [Release process](release.md) — release classification, qualification, publication, and reconciliation.
- [Contributing guide](../CONTRIBUTING.md) and [security policy](../SECURITY.md) — contribution and vulnerability-reporting routes.

## Architecture and project state

- [Engineering index](engineering/README.md) — strategy, principles, current contracts, evidence matrices, and history.
- [Roadmap](../ROADMAP.md) — ordered product outcomes and milestone status.
- [Active plan](../PLANS.md) — current or blocked execution and resume state.
- [Maintenance-work index](codex/README.md) — inactive backlog and diagnostic history.
