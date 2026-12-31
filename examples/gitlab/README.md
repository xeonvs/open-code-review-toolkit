# GitLab operating modes

[`ocr-review.gitlab-ci.yml`](ocr-review.gitlab-ci.yml) is the complete checksum-pinned pipeline. It defaults to identity-only review and leaves `OCR_GITLAB_TARGET_PROTECTION_MODE` unset so the pinned toolkit wheel supplies its own default. The default is `auto`: an unprotected target uses the same project's captured protected default branch as policy authority and remains comment-only. Set exact `required` to reject unprotected targets. The pipeline contains the install, preflight, configure, review, and post lifecycle. To select a mode below, copy its `variables` entries into the main pipeline's top-level `variables` mapping, replacing any keys already there. Check the resulting values before running the job. Do not merely `include` a mode file alongside the main example: [GitLab merges the main configuration after included files](https://docs.gitlab.com/ci/yaml/includes/#override-included-configuration-values), so the main file's overlapping variables win.

The example uses GitLab's predefined detached MR event and checked-out
`CI_COMMIT_SHA` as the source head. Merged-results and merge-train jobs stop
before model execution; no new project variable is needed.

The pipeline pins the exact qualified OCR release from the [compatibility manifest](../../compatibility/ocr-support.json) and explicitly sets `OCR_REVIEW_EFFORT=medium`, which permits two review rounds. Use `low` for one round when latency/cost is the priority, or `high` for three only after accepting the additional provider work. OCR uses a 15-minute subtask base and scales it to 15/30/45 minutes for low/medium/high; the example's 45-minute job timeout accommodates every preset without adding another environment control. Semantic grouping and filtering are OCR behavior shared by every context mode; they do not change which merge-request text a mode admits. Omitted `OCR_MAX_TOOLS` or `0` selects the embedded template default `100`; values `1-49` normalize to `50`, and explicit `50` or `75` remains effective. `OCR_MAX_TOKENS_BUDGET` and the optional completion cap remain independent controls.

The toolkit automatically handles safely separable changed Git submodule
pointers with its qualified OCR binary. Selected ordinary files can
receive findings, while changed pointers and submodule contents remain
unreviewed and the GitLab summary explicitly reports partial repository
coverage. This route cannot automatically approve or resolve prior finding
threads. A gitlink-only diff starts no model review and posts an advisory
status; set the existing `OCR_STRICT_POSTING=true` only if that advisory should
fail the job. No extra CI variable or MCP capability is needed.

## Reuse across disposable runners

**Experimental. Off by default.** Check the
[protected configuration and token requirements](../../docs/gitlab.md#experimental-file-reuse)
first. In the matching release template, keep preflight and configure.
Use `ocr-ci review --reuse` for a protected target without custom rules.
If your job uses `--rule`, keep it after `--` on both runs.

```sh
out="/tmp/ocr-${CI_JOB_ID}"
ocr-ci review --reuse --result "$out.json" --stderr "$out.log" -- \
  --from "$CI_MERGE_REQUEST_DIFF_BASE_SHA" --to "$CI_COMMIT_SHA" \
  --format json || export OCR_EXIT_CODE=$?
ocr-ci post --result "$out.json" --stderr "$out.log"
```

Merge these settings into `open_code_review` for cross-runner history.

```yaml
dependencies: []
cache: []
variables:
  GIT_STRATEGY: clone
  GIT_DEPTH: "0"
  OCR_AUTO_APPROVE: "false"
artifacts:
  paths: [.ocr-ci-history.json]
  expire_in: 5 days
```

Reserve the artifact path. Start the script with
`test ! -e .ocr-ci-history.json && test ! -L .ocr-ci-history.json || exit 1`.
After a full selection and successful post, push one fix and check the MR
summary for verified skips. All three context modes can forward eligible work after
a partial review. Keep earlier job artifacts available. For protected enriched history and one-shot Analysis,
see the [four-push example](../../docs/reuse.md#four-pushes).
The five-day window covers a weekend. Keep private results and logs out
of artifacts. See [retention and DLP limits](../../docs/gitlab.md#experimental-file-reuse).

## Review and Analysis in CI

The standard job runs Review with drafts and progress enabled. To request a
separate impact report, replace the review job with the
[serialized job](../../docs/gitlab.md#one-shot-analysis). It keeps the
per-MR lock and publishes both results in the same job. Both triggers run
Review as well as Analysis.

| Desired result | Job | `OCR_ANALYSIS` | Posting |
| --- | --- | --- | --- |
| Review only | Standard | `"false"` | `ocr-ci post` |
| One impact report on the next eligible run after applying `ocr-analysis` | Serialized | `"label"` | `ocr-ci post --include-analysis` |
| Impact report on each eligible run | Serialized | `"true"` | `ocr-ci post --include-analysis` |

Keep the separate Analysis budget at `"100000"` for the default. Label
requests require a positive budget. The main Review budget defaults to
`"0"` (unlimited). A label does not start a pipeline. The bot removes it
after confirmed delivery, including a partial or failed report.
See [plan comparison](../../docs/gitlab.md#compare-a-plan-in-ci) and
[request recovery](../../docs/operations.md#recover-a-label-request).

For example, to publish directly, collapse the diagram and silence the
progress messages, merge these entries into the top-level variables.
Use `"draft"` instead of `"direct"` to stage new reports with Review.

```yaml
variables:
  OCR_POST_MODE: "direct"
  OCR_REVIEW_DIAGRAM_MODE: "spoiler"
  OCR_REVIEW_PROGRESS: "false"
```

An unset `OCR_REVIEW_DIAGRAM_MODE` requests one expanded diagram.
Use `"off"` to suppress it.

This selector is independent of the context recipes below. Missing or failed
diagrams leave findings, coverage and approval unchanged. `local` is reserved
for standalone private reports and is invalid in GitLab. See the
[mode table, examples and bounds](../../docs/diagrams.md).

## Context recipes

Automatic review remains enabled by default. An optional exact `no-ai-review`
label rule is documented in the
[GitLab guide](../../docs/gitlab.md#optional-automatic-review-skip-label), including
pipeline timing and merge-policy implications. It does not replace manual readiness.

| Mode | Recipe | MR text admitted | External access | Automatic approval |
| --- | --- | --- | --- | --- |
| Identity only | [`modes/identity-only.gitlab-ci.yml`](modes/identity-only.gitlab-ci.yml) | None | None | May remain enabled |
| Metadata | [`modes/metadata.gitlab-ci.yml`](modes/metadata.gitlab-ci.yml) | Bounded title, description, labels, and source branch | None | May remain enabled when all receipt gates pass |
| Explicit limited unprotected target | [`modes/unprotected-target.gitlab-ci.yml`](modes/unprotected-target.gitlab-ci.yml) | Bounded metadata plus exact-target Rules as untrusted guidance | No protected policy or external federation | Structurally comment-only when the actual target is unprotected |
| Enriched discussions | [`modes/enriched-discussions.gitlab-ci.yml`](modes/enriched-discussions.gitlab-ci.yml) | Metadata plus protected-policy GitLab discussions and remediation threads | GitLab reads before OCR | Explicitly disabled in the recipe |
| Governed MCP federation | [`modes/direct-mcp.gitlab-ci.yml`](modes/direct-mcp.gitlab-ci.yml) | Metadata plus model-selected, gateway-admitted tool results | Authorized HTTPS upstream through the bounded gateway | Used advisory tools are comment-only; unused services and successful `review_read` use are not independent blockers |

Use the mode files from the same Git tag as the checksum-pinned wheel. The
governed MCP recipe requires the operator-authored registry interface.
[Registry v3 migration](../../docs/configuration.md#governed-mcp-federation-and-trust-boundary)

The default `auto` profile can use `off`, `metadata`, `enriched`, and configured federation for a single MR targeting an unprotected branch; its Rules and context policy come from the protected default branch P, while the actual diff and target stay separate. It never adds an approval for that unprotected target. The explicit `unprotected` recipe retains the earlier limited profile: only `off` or `metadata`, Rules at the exact captured target SHA as untrusted guidance, no accepted decisions or structured guidance, and no enriched context or external federation. Its limitation line does not make a complete result incomplete. A protected target keeps normal behavior in either profile.

The enriched-discussions mode uses [`context/policy-discussions.json`](context/policy-discussions.json). Copy the selected policy to `.opencodereview/review-context-policy.json` on the protected policy branch. Governed federation is operator configuration: the gateway exposes operator-authored tool definitions and admits model-selected arguments and upstream results. Do not combine mode files until the resulting union has been reviewed deliberately.

For first setup, merge Rules and any protected review configuration into the selected policy branch before enabling the review job in a later merge request. If both are introduced together, the integration MR may stop before OCR with a setup-pending note; retrying it cannot promote source Rules, and later MRs work after the policy change merges. Explicit `unprotected` with missing target Rules, or a missing/mismatched immutable status identity, fails closed. A green advisory pipeline/job is not evidence that OCR or the model executed. GitLab Code Owners and approval rules remain separate merge policy, not OCR prerequisites.

The manual `open_code_review_self_test` inherits the same checksum-pinned install steps as the production job, then runs `ocr-ci preflight` and `ocr-ci configure` with the configured credentials. It does not call OCR's model test or start a review. Check that protected CI variables are available to the detached MR pipeline under the project's branch rules; keep secrets protected. Confirm bot `/user`, project, and MR access, selected posting permissions, GitLab/WAF policy, and trusted CA configuration when a 401/403 or TLS error occurs. Preflight always requires the LLM URL, token, and model; disabling `/models` metadata validation is only a readiness choice. Run `ocr llm test` separately with the generated OCR configuration and protected credential path before declaring real model readiness. An optional `OCR_FORGE_API_USER_AGENT` applies to all GitLab API methods and defaults to `open-code-review-toolkit-provider/1`; use nonblank printable ASCII up to 256 bytes.

Use a query-free `OCR_LLM_URL` with the currently qualified OCR clients.
Preflight and review check the exact native query capability before model
execution; writing a valid URL with configure does not prove support. See the
[endpoint contract](../../docs/configuration.md#provider-endpoint-and-completion-cap-contract)
for the upstream limitation and provider-supported alternatives. A separate
`OCR_LLM_MODELS_URL` may carry a toolkit-owned metadata query. Metadata success
is still not an inference check.

[`accepted-decisions.md`](accepted-decisions.md) shows a policy decision document. Merge it as `.opencodereview/accepted-decisions.md` on the protected policy branch before relying on it in a later merge request; source-branch additions never authorize their own review. The usage walkthrough is in [Accepted project decisions](../../docs/configuration.md#accepted-project-decisions).
