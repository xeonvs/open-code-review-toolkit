# Tasks Backlog

Apply the [backlog admission criteria](../engineering/project_principles.md#before-adding-a-backlog-item) before assigning an ID or adding work to the roadmap.

This file contains inactive work derived from the [toolkit strategy](../engineering/toolkit_strategy.md) and ordered by the [roadmap](../../ROADMAP.md). Active execution belongs in [PLANS.md](../../PLANS.md). Completed work belongs to the implemented strategy and [execution history](../engineering/execution_history/README.md), not this backlog.

Statuses are `ready`, `planned`, `parked`, `conditional`, or `owner action`; a temporary `promoted` slice points to its active plan. IDs are stable and never reused. Acceptance criteria are each item's exit gate; activation and the next safe action do not authorize implementation by themselves. Release classification is confirmed on activation.

## Review coverage

### BL-025: Verify a declared stack of GitLab merge requests

- **Status:** conditional
- **Priority:** low
- **Source:** [Planning issue #265](https://github.com/xeonvs/open-code-review-toolkit/issues/265).
- **Roadmap theme:** M8, review coverage.
- **Decision:** Can a reviewer account for each expected layer and the final
  change before accepting a stack? A [local range](../local.md) already shows
  the net change. A file added in one layer and removed in the next disappears
  from that range. Checking each layer separately requires tracking which
  revisions the reports actually cover.
- **Inputs:** An operator supplies the expected ordered list of distinct MR
  identities in one project, an immutable base and pinned heads. Compare that
  list with independently obtained GitLab revision data and the exact ranges
  in available review evidence. Git ancestry alone accepts a skipped layer
  and a repeated head. Without an independent expected list the strongest
  possible claim concerns the supplied ranges alone.
- **Scope:** Verify a linear nested stack on existing commits. Check identity,
  target relationships, ancestry and fresh heads before reporting. Distinguish
  verified, missing, stale and unverified layers. Show the final base-to-tip
  range separately. A verified chain proves neither that reviews ran nor
  that every file completed. Require matching review evidence for each
  coverage claim, with exclusions and unfinished work visible.
- **Boundaries:** Use authorized read-only access and existing protected
  policy, DLP and resource limits. Preserve ordinary single-MR behavior.
  Exclude automatic discovery, sibling branches, synthetic merges, new
  model runs, posting, approvals and changes to refs or permissions.
- **Activation trigger:** An owner supplies a representative stack, agrees
  on the expected list and evidence source, and approves a bounded evaluation
  against manual reconciliation. The original issue covered planning only.
- **Next safe action:** Replay a synthetic two-layer stack with a transient
  file. Compare the verification result with the known list and manual
  inspection of each range. Repeat with an omitted or duplicated layer,
  reversed order, sibling tip, changed target, moved head, unavailable
  revision and a report from a different range.
- **Exit criterion:** Detect each mismatch without a false completeness
  claim. Measure operator time including list preparation and disputes.
  Stop if evidence is unavailable or the check saves no work at equivalent
  reliability. Any product change needs a separate scope and release decision.
