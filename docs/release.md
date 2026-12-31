# Releases

Production versions come from SCM tags through hatch-vcs. The tracked `.release-version` and `.release-source-date-epoch` files authorize one reproducible stable build, while `.next-version` defines the next TestPyPI development line. Public interfaces may evolve before 1.0, but every user-visible 0.x change still requires a Towncrier fragment.

Both registry installation matrices are derived from `requires-python` in the
authorized release checkout, using the same supported-minor parser as the
receipt. A recovery dispatch therefore retains the original release's Python
bounds even when the current workflow supports a newer minor.
OCR compatibility updates may be prepared mechanically only after the [qualification policy](compatibility.md) returns `automatic-safe`; this never replaces the protected feature and stable-release PR gates.

The toolkit release version remains single-sourced from VCS tags and is read at runtime through `ocr_toolkit.__version__`. Schema, wire-protocol, fixture, and qualified-upstream versions are independent compatibility contracts and use explicitly named constants rather than duplicated toolkit release literals.

Towncrier renders `🚀 Features`, `🐛 Bug Fixes`, `🛠 Maintenance`, `🔧 Refactoring`, and `📖 Documentation` only when their categories have entries; Security, Deprecations, and Removals remain conditional categories as well. Use Maintenance for dependency, tool, or qualified-upstream pin and evidence updates that preserve toolkit runtime, CI, configuration, and rules behavior. A compatibility-discovered defect is a Bug Fix; exposing or consuming a new upstream capability is a Feature. Use `🧩 Rules` when the effective rules contract changes in the toolkit `examples/gitlab/rules.json`, the recommended OCR release's built-in rules, or OCR's allowlist of reviewable file types. Omit `🧩 Rules` when all three layers are unchanged. If OCR qualification changes CI behavior beyond version and checksum pins, give that effect its own correctly classified entry and state the exact CI impact. Write readable entries without conventional-commit prefixes. GitHub Release notes contain the exact new Towncrier section and end with `**Full Changelog**:` comparing the adjacent previous stable changelog section to the release being published.

After publication, a factual classification or wording correction is `no-release`: correct `CHANGELOG.md` through the protected pull-request path and, when GitHub permits editing release metadata, make the existing Release body byte-identical to the corrected section. Do not create a version for the correction or mutate the annotated tag, distributions, hashes, attestations, provenance, or immutable receipt. If Release metadata is no longer editable, preserve immutability and record the canonical correction only in the repository rather than replacing the Release or its assets.

Towncrier places `⭐ Highlights` first when a maintainer selects a key user-facing change with a [highlight fragment](../changelog.d/README.md). Releases without one start with the first populated regular category.

<!-- ew:invariant id="release.intake" -->
## Choose a release branch and milestone

Before assigning an issue or creating a versioned branch, read the latest
published stable GitHub Release, active plan, open milestones and open PRs
targeting `dev`. Ignore drafts of GitHub Releases, prereleases and older
milestones. Before choosing a branch or assigning a milestone, compare the
stable tag's `compatibility/ocr-support.json` with the proposed runtime
support. Repeat this decision if OCR qualification changes the scope.

- For Toolkit 0.x, raising `runtime_support.rejected_before` so previously
  supported binaries stop working selects the next minor with patch zero.
  Dropping OCR 1.14.x after Toolkit 0.18.4 therefore selects 0.19.0.
- With compatible runtime support, increment the patch by default. A new
  recommended binary, a higher monitoring floor, a feature or a redesign
  alone does not trigger a minor bump. After 0.19.0 the default is 0.19.1.
- Record the comparison and any explicit owner override in the active plan.
  If the target changes, align the milestone, PR, branch, pending notes,
  upgrade documentation and development build marker. Preserve published
  release metadata and example pins until stable release preparation.

Reuse the matching open milestone, active draft and its head branch for
work assigned to the current release. Attach both the issue and PR to that
milestone. If the milestone is absent, create it for the agreed target.
For a fresh intake use `codex/X.Y.Z-topic` from aligned `dev`. Reserve
`release/vX.Y.Z` for stable delivery. When the active plan, milestone or
draft disagree, reconcile them against the owner's decision before writing
to GitHub. Never silently move another contributor's work or open a second
release line. During publication, finish reconciliation before new intake.

Verify the issue, PR base and head, milestone and plan target by readback.
The TestPyPI marker `.next-version` does not select a stable branch. During
release preparation set it to the next patch after the version being
prepared, subject to the same explicit owner override. For example, prepare
`v0.18.2` with `.next-version` set to `0.18.3`. Install TestPyPI builds by
exact version when switching lines. An older `0.19.0.devN` build sorts
above every `0.18.3.devN` build regardless of its run number.

<!-- ew:invariant id="release.delivery-lifecycle" -->
## Release-required changes

A change is release-required when it removes or incompatibly changes a public CLI, environment variable, generated schema, reviewer command, or documented integration behavior, or when the user explicitly requests stable publication. Select the target version before implementation closure and keep one delivery objective across implementation, publication, and external reconciliation. Keep its complete repository plan active until the release PR archives the final repository state. Other user-visible fixes and features must still be classified explicitly; they are not automatically entitled to a stable release after every merge.

At plan start, classify user-visible work as `no-release`, `release-required`, or `release-deferred` and record the target stable version where applicable. A deferral is a pending or blocked delivery state, not completion: retain the reason, completed checkpoints, and exact resume action. Feature validation proves readiness; only the external gates below prove stable delivery.

The delivery sequence is:

1. implement and validate the feature through a protected pull request to `dev`;
2. promote the reviewed development tree through a protected `dev` to `main` pull request;
3. verify the deterministic `.devN` wheel and sdist on TestPyPI;
4. prepare and merge a protected signed `release/vX.Y.Z` pull request;
5. start the Release workflow on protected `main` for the reviewed squash and monitor stable TestPyPI and PyPI publication, annotated tag, provenance, attestations, and immutable GitHub Release;
6. require the release CI jobs to independently compare artifact hashes and smoke-install every supported Python boundary;
7. require CI readback of the immutable `release-receipt.json`, then close the tracked issues and milestone;
8. independently read back the exact external state against the immutable receipt and issue comments, then [align dev with the published commit](#align-dev-after-publication) without another repository pull request for the toolkit.
9. [Complete the website rollout](#complete-the-website-rollout).
10. [Clean up the release](#clean-up-the-release) and verify the result before closing delivery.

For a full release, confirm the target, upstream decision, current PR and
[alignment scope](#align-dev-after-publication) at intake. Resolve outstanding
decisions while independent validation runs. Reuse applicable checks on unchanged
inputs. Prepare release notes and verify pins while protected checks run, then
apply them to the verified promotion. Use the [source test reuse rules](#reuse-of-source-tests)
and keep all required checks. A failed stage resumes from its last verified
predecessor. Check existing runs and registry state before retrying publication.

The release pull request fixes the final source tree for stable publication. An explicitly authorized protected workflow repair can advance `main` before a historical recovery. The release PR owns stable and next version markers, deterministic source epoch, tracked authorization metadata, generated Towncrier changelog, release notes, and reconciliation of the plan and status documents. Follow the checked [plan archive and external reconciliation](#external-reconciliation-and-plan-archiving) below. `.release-reconciled-version` is historical evidence for releases that used a post-publication repository closure PR; it does not advance for plans closed in the release PR. Current validation uses the archived plan, stable index and immutable external receipts instead. The release PR must not claim that registry files, provenance, tag, immutable Release, receipt, or installs already exist. The protected-main merge may run the normal TestPyPI development workflow described below; verify its workflow outcome, but do not treat that development build as another stable release or repeat stable artifact readback.

List tracked release issues in a release PR as bare references or ordinary non-closing prose. Do not use GitHub closing-keyword forms such as `close`, `closes`, `closed`, `fix`, `fixes`, `fixed`, `resolve`, or `resolves` together with those issue references: merging such a PR can close the issues before the immutable receipt exists. The Release workflow is the sole closure owner, and acts only after its post-publication receipt readback.

The post-merge workflow executes its authorizer from the protected base SHA that
predates the release PR; candidate head and squash-merge commits are inspected
only as bounded data and cannot supply the code that authorizes themselves.
Authorization then binds the squash merge to the exact reviewed release-head
tree, its exact protected base parent, and the live `main` ruleset's required
checks. It publishes or exact-hash-verifies the stable artifacts, verifies
registry and GitHub provenance plus supported-Python installs, and creates
`ocr-toolkit.release-receipt/v2` before publishing the GitHub Release. The
receipt deliberately marks Release asset self-readback as pending; the workflow
then downloads the complete asset set, publishes the draft, requires GitHub's
immutable state, and only afterward records idempotent issue receipts and closes
the tracked issues. Do not mark the release objective complete after feature
merge, development publication, or release-PR preparation. If the owner
explicitly defers stable publication, keep the release-required plan active or
blocked and record the reason, target stable version, completed checkpoints,
and exact resume action.

## Development builds

Every non-release push to protected `main` with a product or release-relevant change runs the **TestPyPI development build** workflow. The [development classifier](../scripts/docs_only.py) skips the build when the entire GitHub push range from event.before to github.sha contains only approved documentation, internal workflows, classifiers, the `scripts/quality.sh` test gate, Python tests or repository agent settings. The agent settings list covers `AGENTS.md`, `.codex/config.toml`, the explorer, reviewer and utility TOML files in `.codex/agents/`, and `docs/codex/ENGINEERING_WORKFLOW_STATE.yaml`. Unknown paths, uncertain evidence, renames and mixed product changes still take the build route. The pull-request classifier remains narrower: only Markdown can skip full PR checks. The immutable workflow run number produces `<next-version>.devN` (for example `0.2.1.devN` after the 0.2.0 release); rerunning the same run reuses the version and succeeds only when the already-published filenames and SHA-256 values match the reviewed artifacts. Source tests, coverage, security, CodeQL, dependency review, and the package smoke gate already bind the protected pull-request tree, so this main-push workflow does not repeat them. It owns the new boundary instead: TestPyPI Trusted Publishing, attestations, exact `testpypi.yml` PEP 740 publisher and subject verification, bounded HTTPS readback, and smoke-installation of the exact development wheel and sdist with `--no-deps` after installing the reviewed hash-locked binary runtime dependencies. Each environment runs `pip check` and real installed MCP/schema probes.

For a contributor retest before promotion, use the [on-demand GitLab bundle](gitlab-retest.md).

Development builds never create tags or GitHub Releases and never publish to production PyPI. TestPyPI is public disclosure, so only reviewed pull requests may reach `main`.

<!-- ew:invariant id="release.protected-authorization" -->
## Stable release

Prepare `release/vX.Y.Z` locally from synchronized `main`. Update `.release-version`, `.release-source-date-epoch`, package metadata, documentation, checksum-pinned examples and their `docs/configuration.md` default table, and the Towncrier changelog. Run `tests/test_environment_contract.py` with the focused release/documentation contracts before the release PR so the published example and documented pin agree. Reconcile the active plan and release history as described below. The pull request title must be exactly `Release vX.Y.Z`. Required CI, security, CodeQL, Dependency Review, and build checks must pass before squash merge. Because TestPyPI is public disclosure, the protected feature/release review includes the privacy and license gate before either publication path.

For external changes, record release credit after accepting the contribution
into the release tree. Use the conditional Towncrier `Contributors` category
and the public PR number. Verify the generated section occurs once in the
changelog and once in the extracted GitHub Release body, before the final
comparison link.

After marking the pull request ready, verify the full ready-check jobs for its
current head and current `main` base. Before squash merge, verify the live
PR's source repository and release branch, title, target and reviewed revisions.
Follow the [protected review and merge procedure](contributor-intake.md#review-and-merge-a-pr).
Draft, manual and scheduled jobs use different GitHub Actions check names.
The release authorizer requires each strict main ruleset check's successful
conclusion from its configured app at the reviewed head, then reconciles the
squash parent and tree against the reviewed pair.

Finalize the title and body before opening the ready release PR. Editing the
body can start another suite on the same head. Even when the PR shows green,
GitHub can return multiple runs for a required name and app under `filter=latest`.
Before merging, use the protected base checkout and the reviewed full head
SHA to check the same response as the release authorizer.

```sh
repo=xeonvs/open-code-review-toolkit
checks=$(gh api "repos/$repo/commits/${HEAD_SHA:?}/check-runs?filter=latest&per_page=100") &&
rules=$(gh api "repos/$repo/rules/branches/main") &&
printf '[%s,%s]\n' "$checks" "$rules" | python3 -c '
import json, sys
from scripts.release_authorization import _validate_check_runs
checks, rules = json.load(sys.stdin)
_validate_check_runs(checks, {"rules": rules}, sys.argv[1])
' "$HEAD_SHA"
```

A duplicate blocks merge. Preserve the runs and validate a fresh signed head.
After a merged authorization failure, first rule out any build, publication,
tag or draft before preparing a replacement PR for the same version.

The focused release set includes `tests/test_release_authorization.py`,
`tests/test_release_receipt.py`, `tests/test_release_notes.py`,
`tests/test_environment_contract.py` and `tests/test_operations_docs.py`.
Run it after preparing the final markers, archive and indexes: those documents
are inputs to the release contracts, not bookkeeping covered by an earlier run.
Add focused tests for any other changed release boundaries. Protected CI owns
the complete source matrix or verifies eligible prior results.

Squash-merging the exact repository-owned release PR authorizes publication. Start the Release workflow once on protected `main` using the reviewed identities, preferably before advancing the branch again.

```sh
gh workflow run release.yml --ref main \
  -f pull-request-number="$PR_NUMBER" -f version="$VERSION" \
  -f merge-commit="$MERGE_SHA" -f reviewed-head="$HEAD_SHA" -f reviewed-base="$BASE_SHA"
```

The **Release** workflow performs these steps.

1. It validates the branch, title, tracked metadata, reviewed head/base, exact required checks, squash-tree equivalence, merge parent, canonical version, and tracked build epoch;
2. relies on successful required PR quality/build checks bound to the exact reviewed tree, then runs release dependency, packaging, and artifact-set checks;
3. builds wheel and sdist once, records SHA-256 values, and creates GitHub provenance attestations;
4. publishes or exact-hash-verifies the same bytes on TestPyPI through OIDC;
5. publishes or exact-hash-verifies the same bytes on PyPI through OIDC;
6. verifies every supported Python minor, registry provenance, and GitHub artifact attestations;
7. creates an annotated `vX.Y.Z` tag and GitHub Release with wheel, sdist, `runtime-requirements.txt`, `SHA256SUMS`, `artifact-hashes.json`, `release-receipt.json`, and the matching `CHANGELOG.md` section;
8. reads back the complete asset set and immutable Release before closing the tracked issues.

After a successful Release run, the separate `site-release-notify.yml` workflow can request a promotional-site refresh. Its read-only verification job checks the Release workflow identity and the exact run, attempt and source commit in the jobs API. It retries an unfinished publication job for a bounded interval. A successful publication job records the tag and SHA-256 of the immutable v2 receipt it verified. The notifier checks that evidence against the latest stable GitHub Release before one dispatch. A fresh receipt must identify the triggering run and attempt. Recovery binds a reused, unchanged receipt to the current publication job through the recorded digest and retains the receipt's original identity. Missing, malformed, unsuccessful or persistently unfinished evidence blocks dispatch. The site owns its own checks, current-main identity and publication path, including any initial launch authorization.

The dispatch job uses the `site-release-notification` GitHub Actions environment. Restrict its deployment policy to the `main` branch, place `OCR_SITE_DISPATCH_TOKEN` in that environment, and remove the repository-level copy before opening `dev` intake. Give the credential only the access needed to dispatch the site workflow. The verification job uses the repository's read-only Actions token. A site notification failure leaves the toolkit's published artifacts and release receipts in place.

The runtime lock is exported once from the reviewed `uv.lock` without default dependency groups. The same workflow artifact supplies it to registry verification before the GitHub Release exists. `artifact-hashes.json` remains the exact wheel/sdist map; receipt v2 records the lock separately under `auxiliary_assets`. `SHA256SUMS`, GitHub attestations, draft recovery and immutable asset readback include the lock. Recovery rejects a missing or conflicting auxiliary digest in the receipt, a changed or extra asset, and a missing asset in a published Release; an incomplete draft may receive its missing exact asset and does not accept a v1 receipt for a v2 release. Historical published v1 receipts remain immutable and are handled by their original release workflow revision.

The official installation first verifies the runtime lock against the release checksum manifest, installs it with `--require-hashes --only-binary=:all:`, installs the verified toolkit wheel with `--no-deps`, and runs `pip check`. Binary-only dependencies avoid an implicit source-build dependency graph. CI verifies the selected wheels on supported Python/platform targets and exercises installed federation imports and a local MCP/schema exchange outside the checkout. Help output alone does not establish a working runtime.

Registry reruns are fail-closed. An absent release may be published and an exact existing artifact set may be accepted; partial sets, extra files, unexpected hosts, or digest mismatches stop the workflow. No registry API token or long-lived release PAT is stored in GitHub.

## Reuse of source tests

The protected base runs [the classifier](../scripts/ci_matrix.py). For a
first-party ready PR from `dev` to `main`, it traces the integrated head to
the product PR. A release PR traces the protected promotion back to that
same product PR. Both routes require the original tested tree, both merge
parents, the workflow file revision and the PR merge ref in the run title.
A policy change in `ci.yml` or `ci_matrix.py` requires a full promotion.
Changing the test inventory in `scripts/quality.sh` runs the new tests on the
product PR and preserves eligibility for the identical promoted tree.

Use only the latest completed source run and its current attempt.
A failed run qualifies only when the complete job inventory shows failures
confined to advisory macOS jobs, including cancellation before assignment.
Classification, quality and all Linux jobs must have succeeded in that case.
A cancelled workflow cannot qualify. In the advisory failure case the
two manual jobs `manual-extended-reuse` and `manual-extended-reuse-rules`
must both be present as skipped.
Each Linux job must have executed its entire [assigned suite](development.md#python-test-matrix),
including native installation and full source coverage on 3.14, with a
unique matching `Matrix v2` step.
A reused result carries no new full marker. Missing, stale, partial or
ambiguous Linux evidence runs all Linux tests. All required checks still
report on the new PR.

| Change since the full run | Work on the new PR |
| --- | --- |
| Runner image, architecture, Python build or uv differs | Repeat that runner's suite. |
| Verified OCR version, SHA-256 or size differs | Repeat the affected 3.14 job, including Linux coverage on Ubuntu. Other jobs do not consume that binary. |
| Only unrelated base qualification records differ | Compare the selected asset. The actual product manifest remains covered by the tested tree. |
| Missing macOS evidence on a release PR | Run the affected advisory suite. A matching 3.14 result still runs the launch checks. |
| Unknown release delta or unverified ancestry | Run the full applicable matrix. |

A same-repository `Release vX.Y.Z` PR from the matching release branch
must be based on the verified promotion. Eligible differences are stable
markers, generated notes, fragment removals, plan archival and literal
substitutions of the three GitLab example pins. Ubuntu 3.12 always checks
the release contracts, including the example digest, in either its focused
or full suite. Quality, build smoke, secrets, dependency audit and review,
CodeQL, release authorization and independent registry and provenance
verification keep their own gates.

For rollout, compare the proposed matches with actual full test steps on
the policy-changing PR and its promotion. Verify each platform separately
in the Actions job summaries and the source attempt. If evidence disagrees,
stop promotion, run manual CI for diagnosis and repair or revert the policy
through a protected PR. Manual results never replace required PR checks.

## Maintenance rollout

For an owner-requested internal `no-release` delivery through protected
`dev` and `main`, include [dev alignment](#align-dev-after-publication)
in the rollout. A request to prepare a draft or to merge only into `dev`
ends at that boundary. The intermediate promotion of a stable release
follows the [stable delivery sequence](#release-required-changes) instead.

1. Before merging the protected dev-to-main PR, verify required checks and
   the complete main-to-dev diff. Require `scripts/docs_only.py --development`
   with the exact base and head to return `development_only=true`. Stop on
   mixed or uncertain changes. Keep version markers, tags and packages intact.
2. After merge, check the **TestPyPI development build** push run for that
   exact main SHA. Require successful classification and skipped build,
   publication and registry verification. A green workflow alone can also
   mean that a package was published. Do not dispatch Release.
3. Use the merged promotion squash as `TARGET_MAIN`. Complete the shared
   procedure below without waiting for a release tag or receipt.

## Complete the website rollout

Each owner-requested full stable release includes related draft PRs in
[`xeonvs/ocr-toolkit-site`](https://github.com/xeonvs/ocr-toolkit-site).
Identify them at intake and check again after the release notification.
Verify the release link, target version and scope from the diff. Leave unrelated
work alone. Reconcile the automatic refresh with each draft on current site
main, review the final diff and run the site's required checks. Mark matching
drafts ready and merge through the site's normal protected path.

Verify the deployment for the final site commit and open the
[production site](https://open-code-review-toolkit.pages.dev/). Check the
published version and destination links, then exercise the changed visitor
flows on desktop and mobile, including any relevant accessibility or fallback
behavior. Record the PRs, deployed commit, workflow and observations. With no
related drafts, still verify the refresh and production version. If a check
fails, retain the website step as pending and resume at the failed step.
Never republish toolkit artifacts to retry a website deployment.

## Clean up the release

Each owner-requested full release authorizes the following routine cleanup
without a separate request. Track the cycle's PRs, worktrees and temporary
paths from intake. Start cleanup after receipt verification, restored branch
protection, dev alignment and production website checks. Keep this step in
the plan's Post-Close Delivery section.

1. **Branches.** Fetch and prune stale remote-tracking refs. Check local and
   remote feature and release branches against this cycle's merged PRs in
   the toolkit and site repositories. Exclude forks. Verify the exact
   head SHA against the merged PR, including for squash merges. A superseded
   draft branch also qualifies if closed and its tip is an ancestor of the
   merged replacement's reviewed head. Check each local and remote tip
   separately. Preserve permanent, protected, archived, unrelated or moved
   branches, branches in use by worktrees and either side of any open PR.
   Switch a clean release checkout to synchronized main first. Verify that
   `origin` is the intended repository. Recheck open PRs immediately before
   deletion. Use the reviewed short branch name and full expected SHA for
   each eligible ref, running only its applicable command.

   ```sh
   git push --force-with-lease="refs/heads/${branch:?}:${expected:?}" origin ":refs/heads/${branch:?}"
   git update-ref -d "refs/heads/${branch:?}" "${expected:?}"
   ```

   Treat absent refs as complete. On a mismatch stop and reassess that ref.
2. **Temporary files.** Wait for task processes to finish. Remove only clean,
   task-created worktrees and known disposable build, test and qualification
   files or environments after extracting required evidence. Inspect ignored
   files too. Prefer recoverable removal. Preserve user changes, active
   environments, credentials, private inputs and diagnostic or recovery
   evidence. Avoid blanket workspace cleanup.
3. **GitHub Actions.** On synchronized toolkit main, use the existing
   [storage policy](development.md#hosted-checks-and-publication-boundaries).
   With the toolkit repository and token supplied through `GITHUB_REPOSITORY`
   and `GITHUB_TOKEN`, preview `python3 scripts/actions_cleanup.py --skip-logs`.
   Review eligible caches and artifacts for ongoing use or recovery needs.
   If the set is safe and nonempty, run
   `python3 scripts/actions_cleanup.py --skip-logs --execute` and repeat the
   preview. Execution recomputes the set, so avoid concurrent runs and defer
   if the inventory is unstable. Preserve logs, runs, checks, tags, published
   packages, Release assets, attestations and receipts.

Recheck remote and local refs, worktrees, working tree status, removed paths
and Actions inventory. Confirm toolkit main and dev still match the release
with protection restored. Report removals, retained exceptions and any
remaining eligible items. Leave uncertain items intact. Resume incomplete
cleanup from a fresh inventory without repeating publication or deployment.

## Align dev after publication

The repository owner authorizes routine alignment for each explicitly
requested full stable release or [maintenance rollout](#maintenance-rollout).
Proceed without another prompt unless the owner limits or revokes this
decision. It covers only the leased update of `dev` below and, when needed,
a temporary exception for `xeonvs` alone on the active dev ruleset. A CI
event, equal trees or a draft cannot authorize a rollout. Never rewrite
`main`, tags or contributor branches.

1. Fetch both branches. Verify the merged same-repository `dev` to `main`
   PR, its recorded head (`PROMOTION_HEAD`), its base and its squash commit.
   Require the base as the squash's sole parent and identical trees for
   the promotion head and squash. Record the PR URL and full head SHA for
   recovery. Select the target for the delivery type.

   - **Stable release** — verify the immutable receipt and fetch the annotated
     release tag. Require its peeled SHA, the receipt's release merge and
     `origin/main` to agree. Use that release merge as `TARGET_MAIN`.
   - **Maintenance** — require the verified promotion squash itself to equal
     `origin/main` and confirm the skipped publication above.
2. If both remote tips already equal the verified target, check protection
   and local refs without rewriting anything. Otherwise require `origin/dev`
   to equal `PROMOTION_HEAD`. Stop on missing evidence, moved tips, open PRs
   targeting or sourced from this repository's `dev`, or any inability to
   scope and restore the exception. Never substitute a later tip for the lease.
3. Snapshot the complete dev ruleset. Arrange immediate restoration on success,
   failure and interruption before applying an exception. Keep enforcement
   active and verify the temporary scope. Recheck both tips and open PRs
   immediately before the push. Use the verified full SHAs in Bash or zsh.

   ```sh
   git push --force-with-lease="refs/heads/dev:${PROMOTION_HEAD:?}" origin "${TARGET_MAIN:?}:refs/heads/dev"
   ```

4. Restore the original ruleset immediately, even if the push fails.
   Compare its rules, enforcement, selectors and bypass actors with the
   snapshot. A failed lease requires investigation before any retry.
5. Fetch again. Both tips must equal `TARGET_MAIN` and
   `git rev-list --left-right --count origin/main...origin/dev` must print
   two zeroes. Inspect local work and other worktrees before moving local
   refs. Preserve private commits. Report the shared SHA and protection state.
   Start new branches at the verified dev tip. Before the next promotion,
   inspect `git log origin/main..origin/dev` and the three-dot diff for
   unintended commits or files.

## Required configuration

- TestPyPI development Trusted Publisher: workflow `testpypi.yml`, environment `testpypi-public-disclosure`.
- TestPyPI stable Trusted Publisher: workflow `release.yml`, environment `testpypi-public-disclosure`.
- PyPI Trusted Publisher: workflow `release.yml`, environment `pypi-production`.
- Both environments explicitly allow only the `main` branch and retain the release PR merge as the human publication approval.
- The `main` ruleset requires pull requests, linear history, signed commits, resolved conversations, required merge checks, and blocks deletion and force pushes.
- Public security features include secret scanning and push protection, private vulnerability reporting, Dependabot, CodeQL, Dependency Review, OpenSSF Scorecard, and immutable releases.

Release CI owns independent SHA-256 comparison of TestPyPI, PyPI, the GitHub workflow artifact and GitHub Release assets, provenance and tag verification, immutable receipt readback, and installed-artifact smoke on every Python minor derived from `requires-python`. After publication, the release operator checks successful jobs bound to the authorized commit, the expected asset inventory and issue/milestone closure through the provider API. Do not repeat successful CI artifact downloads or installations locally; investigate missing or failed evidence at its owning job.

<!-- ew:invariant id="release.external-reconciliation" -->
## External reconciliation and plan archiving

The immutable receipt carries the release PR, reviewed base/head/merge/tree, original workflow run and attempt, tracked issue set, distribution hashes, registry/provenance verification states, annotated-tag target, and supported-Python matrix. Independent external readback confirms facts that the receipt cannot assert about itself, especially Release asset equality and immutable state. Issue comments retain the receipt asset hash and are the durable post-merge closure surface.

In the release PR, use the installed `engineering-workflow` plan lifecycle to archive the complete repository plan under `docs/engineering/execution_history/plans/` with external delivery pending. Classify unverified publication and readback as required post-close delivery outside the repository plan; do not mark those facts complete before the external receipt exists. Link the archived file from the stable-tag row in the [execution-history index](engineering/execution_history/README.md), and return `PLANS.md` to its template state. Before publication, describe the repository handoff and explicitly preserve the archived plan as a prepublication snapshot. The archive's target release, classification, closed status and Post-Close Delivery section establish its lifecycle; free-form index wording is not a publication-state selector. The lifecycle transition updates the active-plan state and managed archive indexes atomically; review its result as ordinary release documentation. Earlier plans in `releases.md` remain historical and are not rewritten by the new lifecycle.

After archiving, resolve relative Markdown links from the new file's directory. The lifecycle copies the root plan with its original link destinations. Rebase links to earlier plans and guides, preserving their labels and section fragments. Run `tests/test_operations_docs.py::test_archived_plan_links_resolve_from_their_archived_location` before committing the archive.

After publication, independently verify the immutable release, workflow, tag, receipt, issue, milestone, branch and synchronized-main state. Keep those exact external facts in the immutable receipt and Actions-owned issue comments; the archived plan truthfully retains the pre-publication handoff as historical context. Do not revise older release sections opportunistically, publish another stable version, or mutate an existing release object. Use stable tags rather than calendar years as lookup keys.

Recovery dispatch is bound to the original release PR, version, merge commit,
reviewed head, and protected reviewed base. Before loading the historical
authorizer, the workflow confirms that the squash merge is on the first-parent
history of the exact `main` commit that started the dispatch. If main has advanced,
the rebuilt wheel, sdist and runtime lock must each match an existing GitHub-hosted
release workflow attestation for the original squash on main before either
registry can receive files. Recovery
evaluates the current effective `main` rules against the original reviewed
head. Reconcile outstanding releases before adding new required check
contexts, since the original reviewed head must still satisfy those checks.

Recovery accepts only exact registry bytes and the existing immutable receipt's
closed release identity, and rejects unknown receipt fields. When a prior
dispatch created the receipt, resume through a new recovery dispatch
from `main`. Draft
GitHub Releases are retained and addressed by their numeric release ID until
publication because tag lookup does not expose private drafts reliably. Every
numeric-ID read, asset upload, and publication step revalidates the expected
tag, target commit, title, notes, draft state, unique asset names, and bytes. If only
issue commenting or closure failed, recovery reuses the exact GitHub
Actions-owned receipt comment, accepts an already-completed issue, and does not
change repository files, tag, or immutable Release assets. A user-authored
marker cannot preempt that bot-owned receipt.
