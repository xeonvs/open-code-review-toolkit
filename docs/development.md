# Development

Install [uv](https://docs.astral.sh/uv/) and validate the committed manifest/lockfile before using its environment. CI uses `uv sync --locked`; subsequent commands use `uv run --no-sync` to prevent implicit resolution. Dependabot uses the uv ecosystem as the sole Python update owner. The runtime PyJWT and OpenTelemetry API lower bounds protect resolver-based consumer installs as well as the release lock.

Before starting checks or editing during a run, read [local validation](#local-validation).
For model-backed reviews, start with [review preparation](local.md#review-preparation)
and the [cost checklist](review-limits.md).

For local setup and checks:

```console
uv sync --locked
uv run --no-sync ruff format .
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy src/ocr_toolkit
uv run --no-sync bandit -r src/ocr_toolkit --severity-level medium --confidence-level medium
uv run --no-sync pytest --cov=ocr_toolkit --cov-report=term-missing --cov-fail-under=88
uv run --no-sync python -m build
uv run --no-sync twine check dist/*
```

Release/workflow shell contract tests require `bash` and `jq` alongside Git and the locked Python environment.

For routine agent and contributor checks, run focused tests for each logical change and `scripts/quality.sh check` once on the completed handoff head. After changing Python, run `scripts/quality.sh format` before self-review so Ruff's formatter is applied immediately; before every Python commit, require a clean repository-wide `uv run --frozen ruff format --check .` result. The full wrapper remains the final owner and repeats that check, so a formatting failure discovered only after push is a missed local commit gate rather than a missing quality control. It replaces the selected mode's prior log, captures current output under ignored `.quality-logs/`, and prints only a short status; on failure it prints the last 80 lines and preserves the failing command's exit status. Individual modes are `format`, `lint`, `test`, `coverage`, `types`, and `security`.

Local `coverage` and `check` split branch coverage by file across four
workers to keep module fixtures together. Hosted Ubuntu 3.14 runs installed
native checks first and coverage second. Both steps use four workers.
Even with `--maxschedchunk=1`, xdist can queue a second case for a busy
worker. The hosted coverage step uses `--native-first` to take one case
per module in rounds from tests using the native OCR inventory fixture,
then run the remaining tests in collection order. This changes scheduling
only. Keep the same collected IDs, branch coverage and boundary checks
when comparing schedules.
Only Ubuntu 3.14 gets a 50-minute budget for installation, native coverage
and boundary checks.
A crashed worker is not restarted. The log lists the 10 slowest installed
durations and the 20 slowest coverage durations.
Use `scripts/quality.sh test` for serial pytest scheduling. In either mode
the installed MCP test checks the wheel and the build from the source
distribution concurrently, each with its own home, checkout and executable.

Result/preflight,
review/context/DLP/approval and MCP/provider/policy/result groups have 85% floors;
GitLab posting transactions have an 85% floor and total coverage has an 88% floor.
Negative transport, snapshot, artifact and terminal-status checks qualify these
thresholds on the Linux/Python 3.14 coverage owner; retain the measured margin
in the release evidence rather than inferring it from the configured floor.
A high combined result cannot hide a weak group. Individual DLP/audit, source
syntax, shared credential material/completion, diagram-source metadata and orientation owners have 90% floors in the
local and hosted coverage gates. Structural evidence sizing, bounded store
serialization and optional target admission each have an independent 90% floor.

Aim for **95% line coverage and 95% branch coverage** in each module where
practical. For each implementation stage, compare the affected modules before
and after with the same test selection and native prerequisites. Report the
full-suite totals separately. Prioritize missing failure and recovery paths,
including what a user sees after a partial run. When a path requires another
host or provider, record the gap and the check that would close it. Keep the
enforced CI thresholds above until the supported matrix demonstrates the margin.

## Python test matrix

Ready product PRs exercise four required Linux versions and two advisory
macOS versions. Manual CI defaults to Linux. Set `include_macos=true` to
request both advisory jobs when hosted Mac evidence matters. Local macOS
checks cover the local environment only.

| Runner | Test selection |
| --- | --- |
| Ubuntu 3.14 | Full source suite under coverage, regular reuse profiles and the native installed cases selected by `scripts/quality.sh hosted-coverage`. |
| Ubuntu 3.12 | [Python compatibility](../tests/ci-python.txt), clean-install wheel and sdist behavior, and [release contracts](../tests/ci-release.txt). |
| Ubuntu 3.13 and 3.15 | Python compatibility. |
| Advisory macOS | Python compatibility plus the platform-specific launch and recovery checks described below. |
| Manual Ubuntu 3.14 with `extended_reuse=true` | Two parallel jobs for [additional reuse comparisons](#choosing-reuse-checks) alongside coverage. |

Compatibility jobs compile the entire package before running the focused
suite. Use `uv run --no-sync pytest -q @tests/ci-python.txt` to exercise
CLI parsing, stdio MCP, date parsing, schemas, filesystem and source reads,
endpoint handling, process supervision and CI identity on a given interpreter.
Keep interpreter-sensitive regressions in that list. Ordinary source tests
run on Ubuntu 3.14. The separate build job smoke-tests both distributions.

To add a Linux native installed scenario, update the explicit pytest selection
in `scripts/quality.sh hosted-coverage` and the corresponding test in
[the gate contracts](../tests/test_quality_script.py). This CI entry point
expects an already synchronized environment and all three OCR variables bound
to the same verified executable. Local `check`, local `coverage` and hosted
coverage share the boundary reports in `run_boundary_reports`. Add new floors
there. Keep the 88% total gate and test failure propagation on both paths.

CI omits advisory macOS jobs for positively classified same-repository
documentation-only PRs and direct dev promotions. All four Linux contexts
remain required. For protected promotions and release preparation, see
[reuse of source tests](release.md#reuse-of-source-tests). Each applicable
job summary reports **Run** or **Reuse**, the reason and the source attempt
when available. Check the classifier summary first when all jobs ran.
Manual CI always runs the matrix and cannot authorize a skip.

## PR readiness and runner delays

1. While the PR is a draft, finish the scoped tests, failure cases and review
   of the complete change. Group related fixes before starting the final local
   coverage run. Use `uv run --frozen pytest` for focused checks so subprocesses
   inherit the project environment. Keep the [measured inputs](#local-validation)
   stable. Reuse an existing full local result for unchanged inputs and run the
   affected documentation checks separately. A material change requires a fresh
   final gate. Review incoming comments while tests run.
2. Verify the draft checks on the latest head and target before marking ready.
   For code changes, `draft-quality` exercises the matrix selector for Linux
   and macOS against the real PR base and candidate. It checks the runtime
   version and qualified assets offline. A local fixture alone cannot prove
   what the target selects. Resolve mismatches before the full matrix.
   Finalize metadata first. If the PR is already ready, keep it ready.
3. For a ready PR, use `gh pr checks NUMBER --required --watch --interval 45`.
   Confirm the nonempty expected set and source apps against the target rules,
   successful results, current base and head, mergeability, reviews and unresolved
   threads. Recheck these after any revision change. An empty set, unknown
   result or missing required job is a blocker. Inspect all remaining checks
   separately with `gh pr checks NUMBER`.
4. Investigate actual test failures, including advisory failures. If an advisory
   job is waiting for capacity or was cancelled before assignment, check the
   runner, steps and annotations. Report missing evidence separately and finish
   readiness when the other criteria are met. Do not retry for a green badge,
   duplicate the suite locally or wait on an unrelated queue. Never hold
   Linux delivery for macOS capacity. When the task
   explicitly requires that platform evidence, wait for the run to finish
   and retry only the affected job. Preserve the required native proofs for
   OCR changes. Use manual CI for deferred coverage where applicable.

Readiness does not authorize merging. A failed or incomplete source workflow
can still require a full [promotion matrix](release.md#reuse-of-source-tests).
Never reuse evidence from an older attempt to fill a missing result.

When measuring CI latency, identify the required checks and their source apps
from the target branch ruleset. Measure the interval from the last required
success to the PR merge. Report that interval separately from runner time and
advisory queue time. A job that never received a runner contributes zero runner
time. An advisory cancellation can leave the workflow run marked failed even
when all required checks passed.

## Hosted checks and publication boundaries

Bandit scans only the supported runtime package
at medium-or-higher severity and confidence; tests and synthetic fixtures are
outside that bounded gate.

The Ubuntu/Python 3.14 coverage job installs the official Linux amd64 OCR
binary into its runner's temporary directory. It verifies the asset size and
SHA-256 recorded for the tested recommended version before making it available
to the native integration tests. PRs normally use the committed target-base pin,
including repository-owned branches and Dependabot. Qualify new pins through
the OCR qualification workflow. A manual CI dispatch tests the committed
version of its selected revision.

For changes to local Analysis or Git environment handling, require the Linux
run of `test_installed_local_sources_and_analysis` in the Ubuntu 3.14 job.
It exercises explicit and automatic plain ranges without a plan under
host-injected HTTPS settings. The macOS selector omits these cases because
the native client cannot use the test CA directly there. Its passing plan
relay cases do not establish this no-plan behavior.

The existing macOS/Python 3.14 job also selects the latest recovery-qualified
Apple Silicon asset from the committed target-base inventory and exercises
the OS launch constraint with a matching and substituted image, same-commit
continuation and changed-commit reuse. Manual CI also checks the recommended
Darwin image in the existing macOS/Python 3.12 job. Native tests
use isolated workspaces and synthetic peers. Keep the compatibility manifest and capability records
synchronized when promoting OCR. The candidate must still recognize the exact
base asset during ordinary PR validation. A change that removes or replaces its recorded
digest requires a separate compatibility and recovery decision.

For future floor changes, verify that both target-base assets satisfy the
proposed minimum before starting the matrix. If either is incompatible,
review the transition separately. A missing target inventory stops the job.

Draft pull requests to `main` and `dev` run formatting, lint, type checking,
dependency review, and the secret scan under distinct draft check names.
The test matrices, package build and install smoke, Bandit, installed dependency
audit, and CodeQL wait for review readiness. Marking a pull request ready,
reopening it, updating its head, or editing its base starts checks for the
current GitHub test merge. Converting it to draft cancels in-progress review
CI on that pull request and uses the draft jobs. Manual and scheduled job
names also differ from the ready pull request contexts. Keep the existing
ready jobs required and confirm the successful checks for the current candidate
and target before merging. GitHub Actions reports `analyze-python` and the code
scanning app reports the separate required `CodeQL` result. Finalize the title
and body while the PR is a draft. GitHub sends title, body and base changes as
`edited` events, and the required workflows listen for them to validate
retargeting. Metadata edits after readiness can restart checks for the same
test merge. See the [protected release path](release.md#stable-release) for the
additional release authorization.

Runtime code must remain compatible with the Python range and runtime dependencies declared in `pyproject.toml`; `uv.lock` owns the resolved dependency set. Tests must use synthetic data; public examples must use safe placeholder hosts and credentials while describing the real operating behavior rather than labelling the feature itself as synthetic. User-visible changes require a fragment in `changelog.d/`.
Repository-only qualification tools and evidence live under `scripts/` and `compatibility/`; they are excluded from both published distributions. Validate the manifest with `PYTHONPATH=src python scripts/ocr_compat.py validate`.

For package, executable-integration, or release-machinery changes, install the wheel and sdist into separate temporary virtual environments, run `pip check`, and exercise the changed installed runtime entry point outside the checkout with repository paths removed from `PYTHONPATH`. Use `ocr-ci --help` to establish entry-point availability and exercise the changed installed behavior to establish runtime correctness. The official recipe and registry smoke share the hash-locked binary runtime installation and installed MCP/schema checks. Dependency metadata changes must preserve that clean-install contract. Ordinary runtime changes rely on the ready pull request's `Build artifacts` job. Repeat deterministic builds locally only when reproducibility or release machinery is in scope.

Before every commit, run `scripts/gitleaks.sh --staged` on the intended index.
Before every push, fetch the upstream repository's intended PR target and pass
its refreshed ref to the history scan. Run `scripts/gitleaks.sh origin/dev` for
a PR targeting `dev` or `scripts/gitleaks.sh origin/main` for one targeting
`main`. Substitute the correct upstream remote name when working in a fork.
If the target is no longer an ancestor of your head, synchronize the candidate
with that target through its [PR workflow](contributor-intake.md) and rerun the
scan. Also run `scripts/gitleaks.sh --tree`, the
[dependency audit](#dependency-audit-before-push) and the applicable quality
checks. The tree mode includes tracked and non-ignored untracked files without
following symlinks. History mode scans the full base-to-head range, including
side-branch commits and each merge's diff against its first parent. It reads
scanner policy from the selected base commit and scans through candidate inline
suppressions. Failed or incomplete scanning blocks the commit or push.
Install the exact engine printed by `scripts/gitleaks.sh --version`.

The hosted Secrets job reads the same version from the protected base checkout
and verifies the upstream binary archive against its reviewed checksum. It
fetches GitHub's public PR head ref without checkout credentials, checks its
SHA against the event, and scans the complete candidate range as Git objects
while leaving the base policy checked out. Trusted base
configuration and ignore files apply. Candidate inline suppressions are
disabled. The job reports a redacted result in the runner log and uploads no
scanner artifact. If the PR head has moved, inspect the run for its latest
revision. Review changes to the hosted workflow before approving each new
external head.

When upgrading Gitleaks, add the new reviewed Linux x64 archive checksum to
`security.yml` alongside every version selected by a protected target base.
Update the local wrapper pin in the upgrade PR. Its hosted check still scans
with the base version. Verify the new engine locally and keep the older
checksum entries until both `main` and `dev` have advanced to the new wrapper
pin and old-base PR runs have been refreshed.

`tests/test_installed_policy_e2e.py` builds both the direct wheel path and the sdist-to-wheel path, installs each into a clean environment, and exercises target decisions and nested guidance through the real stdio MCP. Ubuntu 3.12 owns this behavioral check. Ubuntu 3.14 selects installed native cases separately. Build and registry gates retain their distinct installed-artifact checks. The test uses a hostile repository shadow package, restricted `PATH`, owner-only artifacts and the installed console entry point. Keep package-boundary changes inside that test.

GitHub Actions storage is repository-owned infrastructure. The repository's [Actions retention setting](https://docs.github.com/en/rest/actions/permissions#set-artifact-and-log-retention-settings-for-a-repository) keeps new checks, workflow runs and commit statuses for 60 days. Each artifact upload overrides the default with `retention-days: 2`. The setting applies only to new records. First-party PR jobs can restore setup-uv caches, with saving disabled. Fork jobs disable both operations, and their distribution smoke check keeps artifacts local to the job. Keep base caches free of private packages and credentials. Protected-main publication may refresh shared dependency state. CodeQL TRAP caching and the separately controlled v4 overlay-database mode are disabled. Ready PRs receive full analysis and SARIF reporting to GitHub code scanning. Gitleaks downloads its verified binary without a cache.

The [Actions storage cleanup](../.github/workflows/actions-storage.yml) jobs on `main` alone receive `actions: write` in this workflow. At 06:23 UTC each day it deletes [log archives](https://docs.github.com/en/rest/actions/workflow-runs#delete-workflow-run-logs) for completed runs whose last update was at least 48 hours ago. Allow up to another day for the scheduled pass, plus any GitHub scheduling delays. Run records and check history expire through GitHub. On Sunday a separate job with its own timeout and concurrency group runs even if the log job stalls or fails. It removes CodeQL caches, non-main or superseded setup-uv caches, superseded Gitleaks caches and expired or two-day-old artifacts.

The collector looks up runs by UTC creation day across the retention period with a fail-closed ten-page limit per day. The 48-hour cutoff is best effort. The job rechecks status and last update immediately before deletion. A rerun starting between the check and deletion can still lose fresh logs because the delete request addresses the entire run. Daily cleanup retries for three days. When the workflow file lands or changes on `main`, a log-only pass includes older eligible archives. For recovery, dispatch on `main` with `catch_up` selected, inspect the plan, then select `execute` to apply it. The equivalent local dry run is `python scripts/actions_cleanup.py --logs-only --include-all-old-logs` with `GITHUB_REPOSITORY` and `GITHUB_TOKEN` set. Deletion requires `--execute`.

The daily schedule assumes sufficient API quota and time to process the
eligible runs. Backlogs or reruns can extend that window. Manual full cleanup
shares the weekly job's concurrency group.

Log-only catch-up processes up to 300 runs in increasing ID order. Preview
and execute with the same starting ID. Only advance after execution. A remaining
tail fails the executing job with a resume ID. After a rate limit or timeout,
wait for quota to recover and resume with the last completed `after_run_id`
(or zero if no checkpoint was printed). Select `catch_up` and check the new
plan before executing. The CLI equivalent adds `--after-run-id ID` to the
log-only catch-up command. Resume skips earlier IDs, so start a fresh sweep
for newly eligible older runs. Avoid rerunning jobs during cleanup.

For documentation-only or bookkeeping changes that do not alter runtime, packaging, dependencies, or CI behavior, run the existing contracts for the affected documents and review the instructions against representative tasks. The full local Python matrix is not required for that scope. Preserve applicable results for unchanged inputs; rerun affected checks after a material edit or failure. The hosted documentation-only classifier accepts only an exact nonempty commit range of explicitly allowed Markdown paths, rejects detected renames and uncertain Git evidence, and lets required Python, build, Bandit, and dependency-audit job names succeed without redundant work. Ready pull requests still run secrets, dependency review, and CodeQL for documentation-only changes. The pinned pre-push secret gate remains required. Ready feature PRs run the source matrix for code, workflow, marker and unknown changes. Protected promotions and release preparation can reuse verified full source test results under the [release CI policy](release.md#reuse-of-source-tests).

During an authorized implementation task, run the scoped local tests that use synthetic fixtures and temporary resources, fix failures caused by the change, and rerun affected tests without asking for approval at each step. This does not authorize live provider calls, OCR execution, production access, or publication; follow the user's current constraints for those actions.

For an authorized real local OCR review, follow the [local review preparation and output recipe](local.md#review-preparation) before launching the model. Select the API or native authentication mode, verify the exact qualified executable and supported local flags, and check native model reachability separately from toolkit preflight. Use a fresh private directory and its physical `pwd -P` path for JSON, stderr and Markdown; verify the process exit status and delivered report, then inspect the admitted findings. Do not infer success from OCR's intermediate JSON when report publication fails.

## Choosing a GitHub client

Check the available operations once. Prefer the GitHub connector for issues,
PRs and reviews when it exposes the needed fields. For release binaries and
Actions artifacts, go straight to `gh release download` and `gh run download`
when the connector lacks file downloads. Use `gh api` for missing API fields.
Keep the repository, tag or run ID explicit and verify downloaded assets.
Read access never implies permission to publish or dispatch a workflow.

## Maintaining OCR qualification

`scripts/ocr_compat.py` is the stable repository-only CLI. Its
`ocr_qualification/` package separates contract validation, execution, verified
asset acquisition, the deterministic peer, numeric/selection/comment probes,
candidate orchestration, promotion and GitHub delivery. `settings.py` owns the
shared qualification inputs; `core.py` owns bounded document/version primitives.
`comparison.py` owns immutable old/new/default native code-tool observations;
`exclusions.py` checks selection exclusions against terminal coverage, and
`declarations.py` checks call/result admission and fresh-round tool inventories.
`wire_controls.py` owns API request-control captures, `selection.py` owns language
and unchanged-project-context probes, and `peer.py` binds their bounded synthetic
exchanges, including exact tool-call identities for context-read evidence.
Tests patch the actual owning modules rather than a compatibility re-export.
These tools and their controlled peer are excluded from installed distributions.

For grouping changes, run `tests/test_ocr_qualification_selection.py -k grouping`
with `OCR_GITLINK_QUALIFY_BINARY` set to each adjacent verified executable.
Check the indexed inventory and accepted partition against the actual requests.
Exercise both the tool-free response and `submit_review_groups`. A successful
review can hide a rejected grouping response followed by local fallback.
Keep this supplemental control separate from the schema 5 evidence fields.

During release intake, follow the tag-to-tag integration review in [the compatibility policy](compatibility.md). Trace changes in upstream wrappers to the toolkit consumer even when the native asset passes its probes.

For every adjacent OCR tag pair inspect the producer and consumers of preview
even when the release notes omit selection changes. Enumerate `diffStatus`,
provider filters, `whyExcluded`, size and deletion gates and the model reason
constants. Compare reachable status, selection, reason and count combinations
in order of precedence with Git projection, local reuse, manifest readback,
posting and telemetry. Record the observed delta or unchanged inventory.
The blocking `range-preview` check runs `exclusions.mixed_preview` on a real
Git range with the candidate binary and no model. An unknown value, omission,
priority change or changed rename identity requires investigation before promotion.
Add a distinguishing fixture for every new branch. Use
`OCR_GITLINK_QUALIFY_BINARY=/absolute/path/to/ocr uv run --frozen pytest -q tests/test_ocr_qualification_selection.py -k mixed_preview`
for a checksum-verified supported patch. See the [archive index](../compatibility/archive/README.md)
for offline historical validation and the exclusive comparison boundary.

Current operator guidance describes the qualified OCR contract without repeating
release numbers or asset hashes; link to `compatibility/ocr-support.json` for the
exact recommendation of the same toolkit revision. Keep exact versions in
executable pins, binary-identity checks, release-specific plans/notes and historical
evidence. Generic fixtures derive the current identity from its runtime owner;
frozen historical fixtures must not follow the current pin. A version-neutral
description still needs semantic review when the consumed contract changes.

Optional local ChatGPT authentication reads the exact binary's qualified native
handoffs after preflight validates its version. During OCR promotion, compare upstream
changes in native provider resolution, auth-store ownership, locking/refresh and
supported request controls with the previously reviewed contract. Record the
offline native-auth check in the candidate evidence. The check covers the CLI
and configuration boundary. Account reachability requires a separate operator login.
Keep personal credentials out of shared CI. Use an operator-authorized local
native login/review when a changed consumed auth contract requires it.

New qualifications of OCR 1.14 and later produce evidence schema 5. A blocking check must name its
toolkit consumer and demonstrate a failure that affects that consumer.
Use a verified native binary and the deterministic gateway to exercise the
immutable range, user exclusions, result parser, partial coverage, configured
provider controls, and advertised MCP tools. Record optional handoffs per exact
binary. Package the validated handoff decisions with the wheel so an installed
consumer can operate outside the source checkout.

Each new OCR candidate must pass the paired API controls and the public
`ocr-ci local workspace --analysis --plan FILE` flow in
[`test_analysis_plan_wire.py`](../tests/test_analysis_plan_wire.py).
For an already qualified release, set `OCR_GITLINK_QUALIFY_BINARY`
(plan wire and installed GitLab) and `OCR_FEDERATION_QUALIFY_BINARY`
(local scenarios and reuse) to the absolute path of the verified executable.
Set `OCR_READ_MISS_QUALIFY_BINARY` to the same path for
`tests/test_native_read_misses.py`. Check the emitted details before relying on
the receipt classification. A skipped case leaves the boundary unverified.
Run `uv run --frozen pytest -q -rs tests/test_analysis_plan_wire.py tests/test_analysis_scenarios.py tests/test_native_read_misses.py`.
When changing local selection, refusals or Analysis outcomes, also check
the range cases in `test_analysis_plan_wire.py` with the qualified binary.
The same case can combine a plan, linked checkout, submodule change and
explicit reuse. Compare provider request counts and delivered results with
and without reuse. A default suite that skips the native cases cannot
establish those outcomes. Exercise normal and submission-only rounds for
all three protocols. Prove that the intended request actually reached the
test peer before attributing a response to it. A local rejection can give
OCR the same HTTP status. For a failed final submission, check the loop
stop, provider response class and usage independently. Keep raw text private.
The plan probe requires six distinct completed cases. They cover three paired
protocols, a workspace command and both [refusal origins](local.md#reproduce-a-failed-analysis).
Inspect the far-side assertions in the [evidence matrix](engineering/test_evidence_matrix.md)
when reviewing a new failure test. Earlier receipts retain their original scope.

Identify the OS and architecture of both the interpreter and the executable
before a native probe. The fixture normally selects the interpreter platform.
For a cross-architecture probe use the exact verified asset receipt and report
emulation. Do not treat either a platform mismatch or a missing candidate
handoff as an OCR behavior failure. Repeat combined handoffs against the
packaged registry on the intended platform before promotion.

For a new candidate use the qualification workflow, which binds
`OCR_QUALIFY_CANDIDATE` to the verified asset.
This override isolates individual handoffs. Unset it for combined installed
tests after staging the reviewed registry. Otherwise the reuse-only
fixture can hide plan support that the full package must supply.
Check `contracts.observations.native_handoffs.analysis_plan` for all three
protocols, unchanged primary review, isolated plan claims and the reported
comparison. Treat a skipped case or changed tool schema as a qualification
failure. Keep the original OCR 1.14.12 receipt intact. The 1.15.0 minimum supersedes the earlier requirement to preserve the
1.14 patch minimum. Keep the historical evidence available for offline validation.

For a macOS recovery or Git-ignored preview handoff, generate the launch
requirement on a trusted macOS host with
`swift scripts/ocr_qualification/darwin_requirement.swift <official-asset>`.
Verify the printed full-file SHA-256 against the independently qualified asset
before recording the version, size and requirement under that digest in
`src/ocr_toolkit/_darwin_launch_requirements.json`. Registering a signed image
allows a protected full review. The handoff inventory separately determines
whether continuation or reuse is qualified.
The tool reads the signed CodeDirectory and serializes Apple's launch
requirement. Its Swift toolchain is only needed during maintenance. Exercise
both the installed asset and a substituted image on macOS before promotion.

Local continuation and review with reuse qualify independently. Candidate
checks run the toolkit through the verified native executable and a loopback
peer. Continuation proves that a 3-of-17 partial result needs only 14 fresh
file tasks. Review with reuse proves that a full Analysis run can seed the
primary review baseline, that two isolated edits need two fresh file tasks,
and that observed source dependencies can widen that selection. Both check
invalidation after a rule change.

For a tested release recorded before these consumers were added,
`probe-local --local-review-handoffs --binary PATH --version VERSION --output PATH`
collects the same observations for a manifest-matched platform asset. A linked
supplement retains those observations alongside the frozen release evidence.
Future candidate receipts record supported and unsupported reuse handoffs
against the hosted Linux amd64 executable. A refresh rejects a fresh
unsupported outcome that contradicts a retained proof for the same executable.

ChatGPT registration binding requires a separate per-executable supplement
linked by `chatgpt_registration_evidence` at
`compatibility/evidence/ocr-VERSION-chatgpt-registration.json`. Use the
same signed-off asset identity as for local recovery. Verify all observations
in `CHATGPT_REGISTRATION_HANDOFF` for that binary. Check the original
parent proof after reconstruction and count actual file requests. Switch
clients with the same subject and check that changing registration during
requests cannot mix credentials. A development transport or a matching
version string alone cannot qualify a release asset.

The local gitlink consumer records whether the verified candidate omitted a
tracked Git-ignored path from its production manifest. Only the successful
immutable preview and result exchange can add the handoff for the exercised
executable. The supplemental 1.14.6 receipt records the result of
`tests/test_gitlinks.py::test_installed_ocr_toolkit_local_gitlink_route[updated]`
on Linux amd64 and on the installed Darwin arm64 executable. The hosted
`qualify --public-log --status-output` invocation reports closed identifiers
for failures annotated by a probe after writing a valid status. Local runs can
show bounded private excerpts of standard error and output. Share the closed
identifiers in qualification issues and hosted logs.

When upstream changes Analysis Git access, run the opt-in partial-clone case in
`tests/test_review_analysis.py::test_native_analysis_keeps_a_missing_promisor_blob_local`.
Set `OCR_GITLINK_QUALIFY_BINARY` to the absolute path of the verified executable.
A candidate outside the tested manifest also requires `OCR_QUALIFY_CANDIDATE`, a JSON object with the
verified `version`, `size` in bytes and `sha256`. Candidate executables run in
isolated Linux. The positive control reaches a loopback promisor for a missing
object. On OCR 1.14.7 and later the test also verifies that the same Analysis
read reaches the promisor when invoked directly. The toolkit run must generate
zero promisor contacts, preserve the successful primary review at the requested immutable range, admit the
incomplete Analysis, and suppress inherited raw capture.

Keep observations about upstream defaults, language coverage and rule selection
separate from blocking consumer checks. A new extension, a reordered group,
a renamed Markdown heading or an equivalent rule glob can change a report
without changing a consumed contract. Test that these changes survive evidence
write, manifest readback and promotion. A malformed result or a controlled
violation of the consumer contract must still identify the failing operation.

Archived evidence remains tied to its original schema and bytes.
Evidence before 1.13.9 uses `scripts/ocr_compat_history.py` for readback.
OCR 1.13.9–1.13.13 use the archived schema-3 checks in
`scripts/ocr_qualification/contracts.py`. The initial schema-4 evidence for OCR 1.14.x remains readable in the
manifest archive. Fresh checks and promotions on the behavioral line require
schema 5 with per-handoff observations and immutable comparison-side evidence. A previously qualified release outside the selected
line is historical. Test preflight and optional capability selection against
the installed wheel.

Use exact-tag dispatch for one candidate. For a scoped series, set
`through_tag` to the authorized ceiling. Keep the tested baseline and adjacent
comparison explicit. Review incompatible candidates independently and keep
diagnostics for download, setup, integrity or harness failures. Check the
aggregate against the discovery matrix before any promotion. Promotion must
validate generated destinations before writing: reuse identical evidence and
reject a conflicting destination.

To refresh receipts for an already supported behavioral release window, verify
that the qualification-only run succeeded at the reviewed full workflow SHA.
Set `run_id` and `run_head` to that run number and SHA. Download only the
candidate artifacts into a fresh directory, then refresh and validate:

```sh
artifacts=$(mktemp -d)
gh run download "$run_id" --pattern 'ocr-compatibility-v*' --dir "$artifacts"
PYTHONPATH=src python scripts/ocr_compat.py refresh-receipts --artifacts "$artifacts" \
  --head "$run_head" --after-tag v1.13.13 --through-tag v1.14.2
PYTHONPATH=src python scripts/ocr_compat.py validate
```

Refresh requires the original release asset identities. It updates per-version
evidence, manifest hashes and packaged handoffs for the tested window.

Schema-5 qualification exercises immutable comparison sides in the candidate
run. The same boundary also has an opt-in native pytest case in
`tests/test_ocr_comparison.py`. Request-declaration probes run separately in
`tests/test_ocr_qualification_selection.py`; their results require that test
when assessing this boundary. The comparison-side probe binds actual `file_read`, `file_find` and
`code_search` calls/results to immutable base/head objects. Renamed/deleted paths,
invalid side values, a different checked-out target and dirty files cannot borrow
another side's content. Successful same-tool controls separate independent negative
cases so OCR's repeated-failure guard cannot replace the rejection being tested.
Excluded coverage is checked independently from the selected terminal partition.
Request-scoped tools retain declared reads across review rounds. The negative
grace control requests a registered read that is absent from that request's tool
declarations; it must neither execute nor complete the task. Unknown tool names
alone do not prove that stronger boundary.
Metadata/help/status paths remain usable with stdlib Python; import installed
toolkit dependencies only inside the executable probe that consumes them.

Qualification uses one existing deterministic gateway and bounded observations.
Do not copy OCR's implementation, add another configuration framework, or turn
unconsumed upstream wording/features into mandatory checks. Prove preservation
with real no-LLM OCR runs and adversarial verifier tests. Separate those proofs
from model-quality qualification in a configured external environment.

### Rechecking OCR registration and resume

At release intake, check each change below against the actual stable tag.
Start a new **OCR compatibility** workflow on `main` for that tag. Retrying
an earlier run repeats its inputs. Confirm the job name, candidate version,
asset digests and evidence before changing any runtime capability. If a
change is absent, keep its existing fallback and proceed with the other one.

1. **ChatGPT registration** ([#2497](https://github.com/alibaba/open-code-review/issues/2497),
   [#2498](https://github.com/alibaba/open-code-review/pull/2498)).
   Compare the released status, request pin and parent manifest proof with
   `local_registration.py` and `local_continuation.py`. Use a synthetic store
   and a loopback provider. Interrupt `ocr-ci local range BASE HEAD --reuse`,
   refresh the same account and restore the checkpoint through Toolkit's
   reconstructed session. Verify actual file requests and the next preview.
   Repeat with a different workspace, client or subject, a switch from A to B
   and back during requests, and missing or altered parent proof. Require
   that no request uses the wrong account and no unverified work is reused.
   Only then record the per-asset supplement described above. Keep metadata
   checks for older binaries.
2. **Review groups** ([#2500](https://github.com/alibaba/open-code-review/issues/2500),
   [#2503](https://github.com/alibaba/open-code-review/pull/2503)).
   Replay the four-file fixture from #2500 on identical commits. Compare the
   original groups and tool replies with native resume and Toolkit resume.
   Check missing checkpoints, changed settings and cross-group comments.
   Then change the head and test explicit exclusions separately. A same-range
   resume cannot establish independence on the next push.
   Before allowing skips with external MCP, repeat locally and through
   `review` and `post` on two disposable GitLab runners. Vary catalog contents,
   access and search results, including an empty result. Check shared server
   state, DLP omissions and ambiguous finding ownership against a full control.
   Require isolated context and preserved findings without duplicates. If
   independence remains unproven, retain local refusal and GitLab full review.

<!-- ew:invariant id="development.status-reconciliation" -->
## Planning and documentation lifecycle

Choose the smallest record that preserves the requested outcome. Reassess
when scope, risk or authorization changes.

| Work | Record before editing | Completion |
| --- | --- | --- |
| Read-only inspection | None | Report findings and limits. |
| Bounded reversible change | Use the related queue item in [PLANS.md](../PLANS.md) or a short separate entry. | Record the result and remaining work. Remove a finished short entry once its evidence is retained. |
| Explicit or approved plan, scaffolding, workflow migration, approved document restructuring, publication or high-risk change | Write the full plan first using the installed `engineering-workflow` template `assets/templates/PLANS.md.tmpl`. Run `python3 <skill>/scripts/plan_lifecycle.py check --repo-root . --require-active` and verify requirement and queue coverage before implementation. | Reconcile the full plan and follow the closure gates below. |

Short entry template — **Outcome** · **Scope and constraints** · **Check and
result** · **Next safe action**. Add exact inputs, acceptance criteria and
ordered pending steps when interruption could lose them. No schema check
or archive is needed for a short entry. Preserve unrelated active work.
An existing formal task keeps its full plan even for a small follow-up.
Keep current facts in one place and link durable evidence. Avoid activity logs.

Before a logical commit, update the plan and directly affected status-bearing documents to describe post-commit truth. A milestone closes only after current implementation and tests prove its own outcome; update roadmap, backlog, strategy, or README only when their recorded facts change. For a standalone completed `no-release` plan, close it through the installed lifecycle once its outcome and validation are retained in the commit or PR; an open PR alone does not imply pending implementation when PR creation is the requested endpoint. Keep genuinely unfinished work with its exact resume action. The [release guide](release.md#external-reconciliation-and-plan-archiving) owns when a stable plan can close; the installed lifecycle owns its checked state transition and the declared per-plan archive graph.

Historical wording is evidence, not a specification. Rebuild a capability matrix from current code, tests, and published behavior before retaining backlog work or dependency edges. Keep implementation, safety, and rollout dependencies distinct so conditional future work does not block an independently safe capability.

For a backlog proposal, first show the operator problem, the current way to
perform the task and the outcome that remains unavailable. Check the activation
condition and cheaper existing controls. Separate a request to assess an idea
from permission to ship it, remove it or [change the release line](release.md#choose-a-release-branch-and-milestone).
For an efficiency claim, identify the mechanism and baseline. Compare equivalent
scope, completion, missed findings, false positives and retries. Distinguish
measured usage, price estimates and unknown cost. Model aliases and a smaller
selection alone provide no evidence of improved value.

The resume point names only remaining work and the first safe action. Keep
completed evidence separate. Before committing, compare both with the current
queue and actual checks so recovery cannot instruct another agent to repeat a
completed scan, implementation step or publication action.

When a failure recurs, classify its cause before changing guidance: add or repair the canonical requirement when it is missing or conflicting, correct startup selection when it was not loaded, and otherwise add or repair the concrete subsystem control. Add a pitfalls entry only for a distinct reusable incident class with historical evidence; the catalogue itself does not own the correction.

## Task coordination and recovery

Use `python3 scripts/instruction_routes.py PATH_OR_ACTIVITY ...` with
repository-relative paths or activity names from [the router](../AGENTS.md).
It reads route metadata and lists owners and guards without running commands.
A named test also selects the routes that require it. Supply the production
paths too, especially for new tests. The output cannot infer runtime callers
or replace a review of the affected branch. For example, changing a shared
runner can affect preview, delivery and the next invocation. Start with the
[decision flow](review-decision-flow.md) and follow each changed handoff.
A generic-only match for a new runtime module is a missing route. Add the
domain owner, a relevant test and a path example in the route tests.

The root owns shared plans, backlog, workflow state, decisions and closure.
Use the [documentation map](README.md) to locate owners when needed. Load
only affected branches and expand archived evidence on demand. Reuse
unchanged inputs and verified results within a continuous task. Give an
authorized worker a bounded packet with accessible evidence, permitted
actions and a stopping condition. Keep dependent changes with one owner.
Respect model pins, exclusions and the configured depth.

After context loss, a new session or an uncertain interruption, read the
applicable task entry and any full active plan for that task. Reconcile
the latest request, authorization, Git diff, active processes and durable
artifacts. Check the actual outcome of any pending side effect before retrying,
especially posting, release jobs and tag changes. Resume at the first
unverified step. A same-root worker return needs only the affected state.

Record changed decisions before dependent work. Distinguish requested,
implemented, verified and user-accepted outcomes. Keep private logs only
when required for diagnosis or evidence. Leave a precise next action and
any missing authorization at handoff.

## Bounded tool evidence

Before a search or diagnostic call, identify the decision it will inform and select the smallest useful output: filenames for discovery, focused ranges for inspection, or status and counts for a structured report. Inspect headings before loading a large owner document. Read additional sections when the changed boundary requires them; a route to a document does not require repeatedly loading its entire contents.

For potentially large audit, export, build, and test output, preserve the complete result in an ignored private artifact and return a bounded summary with exit status, errors, truncation state, and the artifact location. Reduce known JSON schemas before sending them to the model; do not print a full report and then wrap or serialize that same output again. If a result is truncated, narrow the next query or inspect a relevant range of the preserved artifact instead of repeating the broad call with a larger output limit. Inventory tracked and non-ignored source files; keep ignored logs, caches, virtual environments, and generated dependency trees out of ordinary source discovery. Explicitly scoped incident diagnosis may inspect an ignored artifact.

Reuse evidence only while its relevant inputs remain unchanged. Repeat a successful check after an affected code, dependency, environment, or contract change, a prior incomplete result, or a required release/publication boundary; state that reason. Before pushing, run the tests and static checks that cover the changed inputs and their consumers. For CI changes, exercise the affected workflow conditions and both routing outcomes. For release preparation, run the focused release contracts after updating the markers, notes and archive. Use the full local suite when the affected scope cannot be bounded. The protected ready checks own the cross-version matrix. Avoid adding bookkeeping files, wrapper scripts, or prose-presence tests merely to enforce an agent habit that bounded semantic review can assess.

Inventory open dependency PRs, consumed upstream changes and compatible updates
at the start of a release; freeze that composition before expensive reviews.
Use the [qualification stages](#qualification-stages) to select acceptance work.
Use native CI watch
commands, retain their completion/exit evidence and avoid model turns for
unchanged statuses. Recover from the active plan and necessary private artifacts,
not duplicate command transcripts or a new orchestration layer.

When auditing session efficiency, distinguish tool-call counts, output volume, cached input, and fresh input. Do not sum overlapping resumed histories or interpret cumulative token counters as subscription charges. Repeated calls require contextual review before being classified as unnecessary. Keep raw sessions and private identifiers out of public PRs and issues.

## Long-running command waits

For a PR-only task, finish the scoped local checks, review security-relevant changes and run the pinned secret gate before push, create the PR, and read its initial check state once. Report pending CI honestly. Wait for completion when merge, release, CI repair, or explicit monitoring is part of the task; otherwise PR creation is the handoff boundary. When waiting is needed, keep repeated watch output in the execution layer and return only meaningful changes or the terminal result.

Wait for a long-running local command through one completion-driven waiter when the execution environment exposes a persistent process or session identity. Use its native exit status and standard streams as ordinary completion evidence. Keep unchanged watch output in the execution layer. Preserve a private log or result only when output truncation, detachment/recovery, diagnosis or a required acceptance artifact makes durable output necessary.

Keep the wait bounded and diagnosable:

- assign an overall command deadline and preserve a cancellation path; terminate and clean up owned child processes when either is reached;
- when durable output is needed, choose ignored owner-only paths outside directories the command cleans up, reject stale results, and preserve the command's exit status;
- reduce large results before sending them to the model; report the terminal status, relevant diagnostics and any required artifact location;
- validate required artifacts according to their existing consumer contract; a missing or invalid required artifact makes the run inconclusive, while routine commands need no extra receipt, digest or completion-marker protocol;
- retain enough process or session identity to distinguish completion from a lost waiter, but do not expose credentials, inherited environment, unbounded logs, or result bodies through the waiter;
- let the outer wait return immediately on process completion even when its maximum deadline is much longer; and
- inspect full logs only after a concrete failure makes a focused range relevant.

Use periodic polling only when no completion notification or persistent waiter exists, when the process can require interactive input, or when intermediate state can change an authorized operational decision. In that fallback, choose an interval proportionate to expected duration, suppress unchanged observations, and increase the interval for stable work. Delete preserved private artifacts only after the relevant evidence has been extracted and verified. This discipline reduces redundant model turns and context growth; it does not waive required monitoring, validation evidence, timeouts, cleanup, or the cost of analyzing the eventual result, and it makes no exact subscription-billing claim.

<!-- ew:invariant id="development.boundary-validation" -->
## Local validation

Keep the source and tests fixed from pytest startup through the last coverage
report. A report produced against edited lines cannot qualify the change.
Before launching a gate or resuming edits, identify its working directory,
running session and measured inputs. Finish focused fixes first. If more work
arrives during validation, use a separate checkout or wait. Keep new work out
of the measured tree until the command exits. If inputs changed, identify
which results are still valid before diagnosing a coverage regression.

The local `check` and `coverage` gates compare a single in-memory fingerprint
of source, tests, scripts, manifest and lockfile before pytest, after it and
after the last report. Generated version metadata and tool caches are excluded.
Installed tests stage build inputs separately so their synthetic package
version cannot overwrite the editable installation's version.
The check detects changes at these boundaries and cannot lock a checkout,
prove the state of external services or cover a documentation-only change.
[Wrapper tests](../tests/test_quality_script.py) exercise edits during both
phases. Apply the same discipline to manual pytest and coverage commands.
Check the commit and working tree at both ends. If they differ, identify
the affected inputs and repeat the gate on a stable revision.

Before marking a change ready, exercise the guards on each matching route.
For an affected boundary, follow a real producer example into its final
consumer. Include a negative control that fails without the correction.
Record any unavailable check and its effect on acceptance.

| Changed boundary | Required evidence |
| --- | --- |
| Publication | Compare ordinary prose with equivalent code, quoted fields and hidden text before and after normalization. Exercise a repeat publication with prior notes, a mixed result and an empty replacement. Verify writes, retained notes and approval. |
| Telemetry | Round-trip producer output and historical data through the snapshot reader. Compare observed zero, missing, contradictory and partial evidence including a missing project. Check the same population in totals, dates, costs and samples. Compare the demo with collector field semantics. |
| Offline interaction | Run the synthetic browser matrix below when changing the report or demo. Exercise a second page after sorting, stale saved filters, language changes, assessment import and anonymous output. |
| Process and storage | Exercise real streams with adverse encoding or capabilities, delayed shutdown and interrupted recovery. For scheduled jobs check that one timeout or a pending dispatch cannot displace unrelated maintenance. |

For a requested native review, triage every observation against the reviewed
tree before promotion. Group duplicates by root cause. Link confirmed cases
to regression evidence and explain any retained limitation. If implementation
changes, validate the new head and keep the original review range explicit.

To check the offline telemetry report in Chrome, build the synthetic reports with the installed-package test. Run these commands from the repository with Chrome, Node.js and npm available. Dependencies and generated reports stay in a temporary directory.

```sh
report_check=$(mktemp -d)
uv run pytest -q tests/test_installed_policy_e2e.py::test_installed_telemetry_cli --basetemp="$report_check/run"
npm install --prefix "$report_check/browser" playwright-core
NODE_PATH="$report_check/browser/node_modules" node tests/providers/telemetry_browser.cjs "$report_check/run/test_installed_telemetry_cli0/wheel/telemetry-state"
```

For the four views, start with the same temporary browser installation.
The demo checks keyboard navigation, drill-down, filters, sample import and
export, anonymous output and print at five widths. Use synthetic data only.

```sh
demo=$(mktemp -d "$HOME/ocr-demo.XXXXXXXX") && demo=$(cd "$demo" && pwd -P) || exit 1
(umask 077 && uv run --frozen python scripts/telemetry_demo.py > "$demo/snapshot.json")
ru=$(uv run ocr-ci telemetry report --state-dir "$demo" --lang ru)
en=$(uv run ocr-ci telemetry report --state-dir "$demo" --lang en)
anon=$(uv run ocr-ci telemetry report --state-dir "$demo" --lang en --anonymize --no-costs)
NODE_PATH="$report_check/browser/node_modules" node tests/providers/telemetry_demo_browser.cjs "$ru/report.html" "$en/report.html" "$anon/report.html" "$demo"
```

### Choosing reuse checks

| Stage | What to run | When to stop |
| --- | --- | --- |
| Development | Reproduce the changed behavior and its failure case locally. Select individual pytest cases during iteration. | Run the combined local gate once for stable inputs. |
| Draft | Let the draft checks run on the pushed head. | Reserve a manual matrix for missing platform or candidate OCR evidence. A manual run cannot qualify a protected promotion. |
| Ready product PR | Ubuntu 3.14 runs installed native cases and coverage with the regular reuse set. Other platforms keep their own compatibility checks. | Use the completed product PR evidence for [protected promotion](release.md#reuse-of-source-tests) when eligible. |
| Targeted qualification | For changed grouping, history or native tool behavior, exercise the additional combinations below once on the affected implementation and OCR asset. | Repeat only if those inputs change. Upgrade tests separately require the actual sequence of binaries. |
| Release | Verify the release delta, packages, published artifacts and provenance. | Do not schedule another profile sweep for release metadata alone. Let the protected classifier decide when source tests need repeating. |

The regular set covers all eight enriched scenarios. Each runs every Rules/MCP
pair, both read schedules and all three diagram modes. Together the 32 cases
exercise all 24 context profiles. Each case compares full review with reuse
across four isolated checkouts per mode. The full Cartesian product
also checks higher-order interactions that this selection cannot rule out.

For a candidate on GitHub, dispatch CI on its branch with `extended_reuse=true`.
After classification, three independent Ubuntu 3.14 jobs can run in parallel.
Coverage includes the 32 regular profiles. `manual-extended-reuse-rules`
runs the 80 additional profiles with an explicit Rules list.
`manual-extended-reuse` runs the other 80 and the metadata comparison.
All three verify the same committed OCR pin. Retry the affected job on unchanged
inputs. Runner availability determines whether their execution overlaps.
Confirm the logged version and check for skipped probes. Ordinary PRs and
manual runs without this input keep the regular set.

With `OCR_FEDERATION_QUALIFY_BINARY` exported to a verified executable, run
only the 160 additional cases after the regular set on matching inputs:

```console
uv run --frozen pytest -q -rs -n 4 --maxschedchunk=1 --max-worker-restart=0 -m reuse_extended tests/test_gitlab_history_profiles.py
```

For a standalone comparison of all 192 cases, select
`tests/test_gitlab_history_profiles.py::test_enriched_indirect_profiles`
without a marker filter instead. A skipped probe supplies no native evidence.
Keep regressions for specific failures in the regular set.

For changes to metadata history, run the four-push comparison with
`tests/test_reuse_upgrade.py::test_metadata_history` on the same verified
binary. The regular diagram cases already cover metadata with all display
modes and the changed-label refusal at posting.

### Qualification stages

Before implementation, define the changed contract and its uncertainty boundary:
what establishes a valid result, what remains unknown, and how invalid or partial
input degrades. Map the changed producer, transformations/persisted handoffs and
consumers, including older callers of a shared helper. Name the focused tests
that exercise each changed edge and its failure behavior. Keep this small map in
the active plan or existing tests; no separate tracking file is needed.

Make each claimed behavior falsifiable at its owning boundary. When content,
identity, location, provenance or completeness is promised, assert that property
rather than only a success/failure flag. Identify an incorrect result that the
positive oracle could still accept, and add a focused counterexample.

Before each logical commit, the semantic reviewer must inspect the changed
claims against their actual assertions and generated handoff, not just a green
test summary. For each security, identity, completeness or resource claim, name
the observable witness and a structurally different invalid case that its test
rejects. Keep those references in existing tests or the active plan; do not add
another report or a prose-presence test. A missing witness or counterexample
leaves the claim unverified and blocks the commit until the implementation,
assertion or claim is corrected. Independent reviewers apply the same gate.
For a changed or removed shared interface, inspect its current runtime and test
references before selecting focused checks. Reconcile every affected caller and
rejection contract; update obsolete fixtures without restoring a removed API.

Apply that gate across the affected dimensions:

- Derive supported syntax, enum variants and representation rules from the
  format owner or real producer. Vary grammar and composition in property
  tests, rather than varying only values inside one convenient spelling.
- Bind qualification to the expected external identity and membership, not only
  an internally consistent result. A phase/freshness claim needs an observed
  transition; a request index, elapsed time or counter alone is insufficient.
- For derived associations, test a competing eligible source as well as an
  unrelated source that must preserve the result. Audit the full input set
  before claiming uniqueness, effective configuration or absence.
- Check independent resource units and composed stages, including expanded
  parser state and remaining optional capacity. Prove the mandatory result
  survives an optional-domain overflow and that degraded coverage stays explicit.
- Verify operational documentation's absolute claims against every affected
  mode and consumer. Distinguish data admission, operator authorization,
  publication and automatic approval instead of treating them as one permission.

Before measuring bounded or concurrent work, define the counted unit and its
start/end events. Distinguish work completion, consumer-visible delivery and
cleanup instead of assuming their intervals coincide. Exercise valid reorderings,
delays and cancellation through controlled peers. Timeouts bound an inconclusive
probe; elapsed time alone does not prove a semantic outcome or the absence of work.

For a repeated defect, reduce related findings to their common cause before
changing heuristics. For DLP, compare admitted benign cases and blocked
sensitive neighbors at each affected sink, then inspect the next run. Keep
unclassified observations separate from confirmed errors. For review history,
exercise the [installed selection boundary](review-limits.md#before-the-first-model-request)
and check actual model requests as well as state reload. Treat an unexpected
full selection as a cost decision. Keep retries within the operator's scope.

Before a full corpus replay or model-backed acceptance, qualify that contract
with a compact set of structurally different cases, inverse sensitive-material
controls where relevant, and the real producer-consumer handoff. Include old
regressions when changing shared semantics. For unknown syntax, test the unknown
result rather than assuming another language's grammar applies. A broad run is
appropriate earlier only when discovery or measurement is itself needed to choose
the contract; state that question and retain the resulting baseline for reuse.

If the compact qualification fails, inspect the failure class and revise the
contract before another full replay. A new defect expands the compact matrix
and affected consumer tests first. Record only the changed decision, affected
evidence and next safe action in the existing plan. Stop equivalent iterations
as required by the [evidence-driven completion invariant](engineering/project_principles.md#evidence-driven-completion);
do not respond by adding more examples of the same spelling or repeating an
unchanged successful check.

Once the contract and consumer checks pass, run the required population/resource
checks and the applicable aggregate Security and own-tool acceptance below. Run
one full quality gate on the final runtime handoff. A subsequent change
invalidates evidence only for its affected inputs; a concrete uncovered boundary
or incomplete result justifies a repeated expensive check. Document-only and
internal-test changes use the scoped validation rule above rather than inheriting
runtime release acceptance. These transitions require evidence, not an extra
status-maintenance loop or a fixed command/time budget.

### Property and corpus checks

Bounded property tests live in `tests/fuzz/`. The default `ocr-ci` Hypothesis
profile runs 100 reproducible examples per property with no persistent database;
`uv run --no-sync pytest tests/fuzz --hypothesis-profile=ocr-local --hypothesis-seed=12345`
selects up to 1,000 examples per property. Use a different seed for each
independent campaign. Without a seed the local profile draws fresh examples.
The default CI profile is deterministic and ignores explicit seeds.
Keep generated inputs synthetic and retain minimized failures as ordinary
regressions. The campaign exercises parser, protocol, persistence and DLP invariants, not live providers or
model quality.

BL-019's selected campaign is complete. Evidence models/store, internal/context
MCP, handle/cursor isolation, GitLab CI projection, federation admission/wire and
receipt reconciliation, and distribution registry metadata join the original
DLP/result/range/policy/diagram families. The matching component regression
suite owns each minimized synthetic failure; supported-Python replay and claim
limits are recorded in the [test evidence matrix](engineering/test_evidence_matrix.md#v0140-range-diagrams-and-bounded-fuzzing).

Vary input structure as well as counts: scalar types, nested objects/arrays,
Unicode and encoded display representations, collector transition sequences,
global budgets across sequence alternatives, and exact persisted round-trips.
Extended local qualification uses independent explicit `--hypothesis-seed`
values; preserve successful evidence while the tested inputs are unchanged.
Result contracts have a 90% coverage floor; GitLab CI acquisition, policy schema,
private filesystem and reporting usage each have an independent 85% floor.
For regexes, review the semantic alternatives too: line coverage cannot prove
that every encoded representation or boundary is exercised.

Give large parametrized fixtures short semantic IDs. Pytest includes the test
ID in `PYTEST_CURRENT_TEST`; embedding a raw blob there can exceed a platform's
per-environment-string exec limit before the tested subprocess starts. Keep the
original boundary-sized payload and exercise the real child on Linux as well
as macOS when this handoff matters. A data generator does not cover its test
runner's process environment automatically.

Cross transformations and context, rather than only varying strings: configured
secrets may contain words rewritten by canonicalization; markup may be unpaired
and contacts unlabelled; ambient secrets may match diagnostic wrapper fields.
Pair each minimized defect with inverse cases and the actual audit/projection
handoff. Use work bounds for repeated files/ranges, not just line coverage or
process-reuse assertions, when checking scanner performance.

Use the local [private DLP audit commands](dlp-audit.md) for offline
corpus diagnosis and baseline/candidate replay without OCR. Curate private
inputs before capture, classify exact units without production suppression,
repeat complete populations after corrections, and remove owned raw snapshots
after acceptance. Raw-hit counts and coverage percentages are not precision
or recall measurements. Each audit-helper module has its own branch-aware 90%
coverage floor in the local quality gate.

For each change to admission or local history, extend the
[paired cases](engineering/dlp_causal_review.md) and run the guards selected
by the `dlp` and `history-delivery` routes as applicable. Count false blocks
and lost protections separately by family and role. Reconcile every changed
decision with its original and rendered representations. Keep unresolved
observations separate from the labeled sample.

Inspect the initial result, publication, saved state and actual next model
inputs. Compare assignments with a full preview after the edit. Preserve
retained run identities through repeated filtering, interruption and clean
recovery. Verify strict finding carry, continuation and approval separately.
Run `tests/test_installed_policy_e2e.py::test_installed_filtered_history`
with the qualified local binary alongside the deterministic tests. Check
both distributions and report skipped cases. See the
[evidence matrix](engineering/test_evidence_matrix.md) for proof limits.

Maintain common MCP field names in the
[versioned vocabulary](../src/ocr_toolkit/context/dlp/schema_words.json).
Keep each reviewed lowercase word in one group. For every addition, reproduce
the unrelated prose and verify the quoted field, independent secret, delivered
key and value controls in `tests/federation/test_schema_publication.py`.
Check [private audit overlap](dlp-audit.md#mcp-field-names) on replay.
High frequency alone does not justify an exception. Verify wheel and sdist
delivery after changing the resource or its loader.

Source interpretation is tested at the real immutable-source proof and
publication projection, including a temporary repository containing only C,
JavaScript and JSON. Filename changes must not grant syntax authority. Vary
reference expressions, Unicode columns, docstrings, embedded/default/mapping-key
literals, stale contexts and parser bounds. Pair proven numeric computation with
obfuscated phone/email/credential controls and configured-secret Unicode/space
variants. Exercise configurations, prose, logs and unknown syntax without granting
authority to an expression merely because it parses. Vary phone tails beyond
leading-zero fixtures so valid numeric syntax cannot hide a false negative.
The two source-context modules each have a local 90% branch-aware
floor. These measures complement semantic counterexamples; they do not establish
a detector precision or recall rate.

### Supplemental parser qualification

`tests/research/test_dlp_parser_candidates.py` retains synthetic comparisons for
optional parser additions. Run it separately in an isolated Python 3.14 environment
with the built toolkit wheel and `pytest==9.2.0`, `tree-sitter==0.26.0`,
`tree-sitter-c==0.24.2`, `pygments==2.21.0`, `pii-extract-plg-regex==0.5.1`,
and `dateparser==1.5.0`:

```sh
"$probe_env/bin/pytest" --confcutdir=tests/research -o addopts= \
  -q tests/research/test_dlp_parser_candidates.py
```

The normal suite skips unavailable optional research packages. These packages
are not runtime/dev-lock additions or a CI corpus audit. The retained decision
is to keep current admission and bounded stdlib fixes: Tree-sitter returns
expression nodes even in erroneous trees, and its qualified version lacks a
Python 3.15 wheel; Pygments gives identical numeric tokens in complete and broken
programs; PIISA's international lexical stage omits a contact without an explicit
international prefix. Such observations cannot grant source roles or prove PII
absence. PIISA's full regional/context pipeline is not qualified by that lexical
probe. Its plugin currently also lacks a wheel. Reconsider a focused addition
only with supported binary installs, bounded correct role proof and demonstrated
benefit on independently classified cases. No model downloads are involved.

[Dateparser](https://dateparser.readthedocs.io/en/latest/settings.html) was tested
as a supplement to current admission. Strict automatic
parsing reinterprets an invalid ISO-like month, and even a fixed strict order
accepts excessive fractional-second precision. Its ability to recognize further
numeric dates therefore needs separate whole-span, ambiguity and protection
qualification; a successful parse alone must not override a DLP rejection.
The current calendar fix uses one shared lexical grammar and stdlib calendar
validation. Repeat corpus analysis includes residual calendar rejections before
selecting any broader supplemental recognizer. The optional research probes keep
both its demonstrated benefit and its admission counterexamples.

Primary contracts: [Tree-sitter node errors](https://tree-sitter.github.io/py-tree-sitter/classes/tree_sitter.Node.html),
[Pygments lexer API](https://pygments.org/docs/api/), and
[PIISA regex plugin](https://github.com/piisa/pii-extract-plg-regex).

Select checks from the changed boundary rather than from an ever-growing generic prohibition list. Start with the narrowest reproducer, then run the applicable contract tests and the complete quality gate before release handoff. In particular:

- parser changes exercise the semantic grammar and bounded degradation;
- repository, persistence, subprocess, network, provider-write, and report changes use the [cross-cutting trust invariants](engineering/project_principles.md#trust-boundary-invariants) and the checklist below;
- package or executable-integration changes include clean wheel and sdist validation rather than mocks alone;
- public-source changes keep private audit material untracked and run the pinned complete-range Gitleaks wrapper before push; and
- release changes run the release authorization, receipt, workflow, artifact, and documentation suites owned by `docs/release.md`.
- OCR pin changes run production-equivalent behavioral probes for every numeric
  CLI option the toolkit example passes. Cover omitted/default, each sentinel,
  invalid-below-boundary, minimum minus one, minimum, a representative value,
  and maximum plus one when a maximum exists. Record only closed exit,
  diagnostic, normalization, ownership, and effective-value facts; help text
  alone is not compatibility evidence.

For forge posting changes, follow one finding through draft creation, publication,
and a separate read as the configured bot. Compare the visible finding and its
location with the summary, job output and telemetry. Exercise an accepted draft
that produces no discussion and an incomplete readback. Test the current forge
release when earlier versions and account types differ in delivery behavior.
Apply this check to the existing publication path when changing its counters.

Keep a completed security or local OCR review tied to its exact reviewed range.
Run one aggregate Codex Security diff scan before own-tool acceptance when the
change affects runtime behavior or a security boundary. State that reason and
the reviewed range. Later documentation-only corrections need their applicable
guards and semantic review; they do not justify another aggregate scan. For a
subsequent code correction, check the affected boundary and repeat the scan only
if a concrete material gap remains in its existing coverage.
For an actual own-tool engineering acceptance run, pass
`--max-tokens-budget 0`; a positive ceiling is for explicitly bounded exploration.
Treat budget, tool-round or context-exhaustion warnings as an unsuccessful
acceptance check even when the native manifest is `complete`. Assess other
warnings and required auxiliary reads for material gaps; zero failed-call
counts alone do not prove every source response was valid. Keep the native
terminal state and the engineering acceptance decision distinct, and do not
silently reset an owner-imposed run allowance by relabelling a completed run.
If DLP omits a finding, inspect and triage its private raw-result entry before
acceptance; a safe report with no findings does not establish a clean native
review. Keep that raw material private and verify the correction through the
production DLP boundary as well as the finding's own regression test.

During implementation, use the [fixed-base local review commands](local.md#review-a-fix-after-an-earlier-review) across logical commits. Set distinct private result, stderr and report paths on each run. Leave the diagram mode unset (or set it to `off`
for the command when the shell exports `local`). Remove any explicit `--analysis` flag
and set `OCR_ANALYSIS=false` to override an exported setting. To qualify
Rules changes absent from the immutable base, use an absolute Rules copy
outside the checkout and omit `--reuse` for that full review. Check the reviewed, carried
and skipped counts after each edit. For final pre-push acceptance, review the
complete feature range, set `OCR_REVIEW_DIAGRAM_MODE=local` for that command,
and require an actual model-generated, admitted diagram before accepting that
check. Inspect the production output-tool call and the private Mermaid diagram.
At the final feature push, include that exact admitted Mermaid in the PR body
under a descriptive change-flow title; do not publish raw debug artifacts or
reconstruct a replacement graph. An explicit owner exception may waive positive
diagram acceptance for a particular task. Check the graph's source context
across relevant native groups, not just its paths/lines or a complete finding manifest. Grouping and
group-local plans do not provide a global semantic summary. Controlled-model
integration tests prove wiring separately; optional omission remains valid
product behavior but does not satisfy that positive acceptance requirement.

Use the repository's [self-review Rules](engineering/review-rules.json) with
`--rule docs/engineering/review-rules.json` after the `ocr-ci review --local`
argument separator. They add toolkit-specific checks while merging native
system rules and including maintained documentation/changelog text.
For a separate test review, list the exact changed test paths in an operator
Rules copy and exclude the other diff paths. First confirm Toolkit selection
with `ocr-ci local range BASE HEAD --preview=json -- --rule FILE`. Include
`--reuse` before the separator only for a history-eligible review.
If individual paths need verification, inspect a private native preview with
`ocr review --preview --format json` on the same refs and Rules file.
Report test observations separately from product findings. Avoid repeating
reviews of unchanged files unless an untested interaction requires them.
Test-specific guidance is available, but tests are not blanket-included: select
changed contract, property or integration tests explicitly when their meaning
or boundary claims matter to the task. Native default selection can omit
`test_*.py`; an operator Rules copy can add the relevant paths to `include`.
Local repository-relative Rules are read from the immutable review base;
local mode does not query a forge or assign protected status to a branch name.
When deliberately qualifying new Rules absent from that base, review their
committed content, copy it into the private review directory outside the
checkout and pass that absolute operator Rules path. For example:

```console
git show HEAD:docs/engineering/review-rules.json > "$review_dir/rules.json"
chmod 600 "$review_dir/rules.json"
```

Then pass `--rule "$review_dir/rules.json"` **without `--reuse`** for a
deliberate full review. Even a byte-identical external copy stops explicit
reuse before model work. For a reusable run, choose equivalent repository
Rules present in BASE. An automatically discovered HEAD file is a different
input. Check the [model-free preview and cost checklist](review-limits.md)
with the intended Rules, base, head and exclusions. Record aggregate counts
only. Never retry a refusal as paid work without the operator's intent.

`--debug-dir` only enables diagnostics and does not alter the
source of Rules. The same Rules can be selected for a forge review through its
existing policy-authority contract. Do not copy the GitLab example's test
exclusion into toolkit self-review.

After fixing review findings, use focused regression tests and a scoped self-review
of the correction. Start another full review only when the earlier result was
incomplete or a materially new risk boundary is outside its coverage; record
that gap and the intended range before launch. Run the complete quality gate
once on the final runtime handoff head. Later documentation-only changes need
their documentation and instruction guards, not another full test matrix.

Safe bounded read-only diagnostics are allowed. A boundary rule prohibits the unsafe acquisition, trust transition, or mutation mechanism, not HTTP, subprocesses, provider APIs, file cleanup, or debugging as whole categories.

For every boundary or integration claim, write down the production owner, the entry point exercised, the observable result, and any external collaborator replaced by a test double. The double must sit beyond the claimed boundary: do not mock the Git reader to prove Git isolation, the HTTP adapter to prove redirect or byte limits, the store loader to prove hostile readback, the subprocess launcher to prove argv or descriptor behavior, or the MCP dispatcher to prove stdio protocol behavior. A mocked-owner test may prove orchestration only and must be paired with a production-path test before the broader claim is accepted. Prefer real temporary repositories, local HTTP peers, child processes, persisted files, stdio clients, and clean installed wheel/sdist environments. Make hostile cases traverse the same owner and assert the intended rejection branch rather than an earlier mock-selected failure.
The maintained [test evidence matrix](engineering/test_evidence_matrix.md) records those owners, entry points, external qualifications, and non-claims across the complete suite. Update it when a new boundary claim is introduced or when a test double moves across an existing owner.

Treat one confirmed boundary or parser defect as a risk class: inspect sibling implementations, make negative tests reach the intended rejection or degradation branch, and assert that contract rather than an unrelated earlier failure. Before implementing a new parser or trust boundary, record its grammar, normalization, degradation, budget units, inherited-process state, and adversarial fixtures in the active plan or focused tests.

The qualification-stage handoff map also identifies cleanup after external
work, hostile wire types and process-local inputs that can change an edge.
Review the observed consumer result and remaining private artifacts, not only
each producer's unit result.

New runtime modules, classes, and functions need purpose-focused docstrings.
Inspect new and changed definitions during each logical self-review, including
constructors, private/nested callbacks and new test helpers. Describe the contract
or observable test intent; formatter, type and coverage success does not establish
this documentation check. Comments at non-obvious security, compatibility,
ownership, and state-transition boundaries explain why the constraint exists
rather than narrating the code. Do not add legacy namespace shims or historical
integrations outside the public contract.

Apply the [cohesive-module invariant](engineering/project_principles.md#product-and-architecture) during self-review. Prefer an extract-and-delegate refactor that moves already characterized functions or classes intact, preserves the intentional package facade, and reruns the same contract suite before and after each move. Split on distinct responsibility and dependency direction, not an arbitrary line count; do not rewrite a working algorithm merely to make a file shorter. Architecture tests should protect required owners and forbidden upward dependencies without freezing every future helper-module name.

## Review reporting and provider adapters

For a changed reporting signal, generate the normal producer output and follow it to its readers. Check the private Markdown, JSON and console for local-only facts. For a GitLab summary, feed the actual note to the collector and inspect the offline report; for example, retained findings and newly posted findings have separate counts. Keep unknown measurements distinguishable from measured zero.

`ocr_result.TOOLKIT_RESULT_SCHEMA_VERSION` owns the current ordinary receipt format;
`PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION` owns the qualified gitlink partial
receipt v14. The ordinary receipt is v16. Posting accepts the exact current form for each result route;
automatic approval accepts only an eligible ordinary receipt with verified native range and
complete immutable changed-path coverage. The frozen v9–v13 and v15 result readback
rules, shared tuple parser, and pre-execution
status v5/v6 with unchanged embedded v11/v12 tuples are separate
version-specific contracts. Evidence-budget status v7 also binds the existing
v11 tuple and is not a completed review receipt. When a new receipt version is introduced, preserve
prior wire meanings, implement its parser and nested-schema mapping explicitly,
and version the private pre-execution status if its embedded review tuple changes. Verify
old readback, new producer/readback, static-note handoff, normal publication,
approval, and cross-job rejection separately. A version bump alone must fail
closed rather than silently treating the new shape as the old one.

`reporting/` owns provider-neutral report data and pure presentation.
`analysis_failure.py` retains only closed local failure categories and
consistent dispatch estimates. `model.py` snapshots admitted results and
execution-owner facts, `outcome.py` describes
review health separately from finding delivery, `diagram.py` renders admitted
typed summaries without I/O, and `result.py` normalizes coverage
and warnings, and `metadata.py`, `usage.py`, `dlp.py`, `sections.py`, and `text.py`
own their respective pure calculations. Shared reporting must not import posting,
forge acquisition, forge receipts, environment configuration or provider actions.
Posting facades preserve existing imports while GitLab retains its publication
transactions, discussion anchors, suppression and approval policy.

`context/dlp/` is the shared detector boundary. Its short `__init__.py` preserves
the `ocr_toolkit.context.dlp` API; `admission.py` composes decisions and forbidden
matching, `decoding.py` handles bounded entities, `markup.py` owns bounded
Markdown/HTML interpretation, `numeric.py` and `email.py` own candidates, and
`presentation.py` qualifies standard Unicode sequences. `credentials.py` owns
closed absent-value reference roles and key-preserving encoded-carrier projection.
Application field names do not establish
permission semantics. Keep these owners at one
package level. They do not acquire sources, store snapshots or publish reports.
`common/redaction.py` remains the independent diagnostic/material primitive,
with separate complete-query and diagnostic-replacement grammars;
`common/value_boundaries.py` owns bounded lexical completion across whitespace,
comments and container closers. It has no detector, parser or I/O dependency.
`common/literal_context.py` supplies complete bounded closed-data proof, without
executing source or inferring unknown language semantics. The local `dlp_audit/`
package owns acquisition, isolated execution and private
comparison. Its `report.py` summarizes source-free role/proof and whole-file
observations without assigning causal verdicts. Reporting imports shared source-class enums from the pure result
contract, not the detector. `dlp_audit/proof.py` supplies authenticated snapshot
excerpts and validates closed source/syntax diagnoses; historical runs retain
their original identities without invented diagnoses. Git text streaming lives
in `evidence/text_metadata.py`, bounded capture in `text_excerpts.py`, and pure
limits/facts in `text_contracts.py`. `evidence/source_reader.py` owns the shared
immutable-head session and budgets. It coalesces planned ranges by object,
completes finding proofs before optional diagram reads, and keeps syntax separate
from excerpt identity. `diagrams/sources.py` projects metadata;
`posting/source_suggestions.py` acquires remapped replacement excerpts without
full syntax retention. `reporting/diagram_layout.py` estimates orientation without I/O.

`providers/local.py` publishes private Markdown artifacts and console output from that shared report, with every
admitted finding and no posting cap, remote badge or HTML disclosure. It does not
acquire forge data or accept discussion commands. The runner, not the formatter,
must establish immutable identity, mandatory completed evidence use and DLP
admission before constructing a successful report. Passing a model-authored
receipt to a formatter is not evidence of successful execution.

New shared reporting tests live in `tests/reporting/`; keep GitLab transaction
regressions with their existing owners. Dependency tests enforce the downward
boundary, while outcome and rendering tests prove the pure report contract.
Provider I/O and executable CLI claims require separate production-boundary tests.

## Extending ecosystem evidence

The `.NET` pack lives under `ecosystems/dotnet/`: `xml.py` and `json.py` own
bounded declaration parsing, and `linking.py` derives conservative central links
from normalized records, immutable path names and source states. It imports no
framework lifecycle or Git I/O. `ManifestParseResult.runtime_dependent` is the
shared adapter signal for unsupported evaluation; orchestration preserves it as
partial source coverage for any ecosystem. `ManifestFact.source_scoped` keeps
source-local declaration identities separate across files and their deltas
without a language-specific rule in core projection. The ASP.NET Core provider belongs to
`frameworks/providers/dotnet.py`. The [current pack contract](review-context.md#static-net-evidence)
owns supported inputs and non-claims.

`container_paths.py` owns the common Dockerfile/Containerfile grammar used by
categorization and infrastructure acquisition/parsing. File recognition does not
alter generic confidentiality, policy or publication boundaries.

Normalized source adapters live under `src/ocr_toolkit/evidence/ecosystems/`. Shared parser result contracts belong in `ecosystems/contracts.py`; Python, JavaScript, Go, and PHP package metadata each have one adapter module. Ansible keeps Galaxy requirements and topology/inventory analysis as separate modules under `ecosystems/ansible/`. These adapters consume text or already bounded metadata and return normalized facts: they do not own Git or filesystem reads, subprocesses, network access, framework derivation, persistence, or MCP lifecycle.

The `evidence/collectors/` package is the bounded immutable acquisition boundary. `registry.py` owns path-to-adapter registration, `sources.py` owns small cross-ecosystem CI/container source projections, `graphs.py` owns local include-graph reads, `projections.py` owns record/coverage/delta projection, and `orchestration.py` coordinates one immutable ref. Pure helper modules must not import orchestration, persistence, MCP, or higher policy/framework lifecycles. The package `__init__.py` is the intentional runtime facade; do not recreate a flat compatibility module.

Do not add a flat compatibility module when moving or adding an adapter. Parser changes need semantic-variant fixtures, explicit item/include bounds, malformed-input behavior, redaction checks, and collector/delta/MCP coverage where applicable. A new framework that interprets those normalized facts belongs in `evidence/frameworks/`, not in the source adapter.

## Extending repository policy evidence

Pure policy contracts, accepted-decision parsing, safe scope matching, and guidance applicability live under `src/ocr_toolkit/evidence/policy/`. Register providers statically; do not use entry points or repository-controlled imports. Policy code consumes bounded immutable text and normalized changed paths only. Git/tree/blob reads remain in `evidence.collectors`, compact hints remain in `evidence.project`, and transport remains in the single built-in evidence MCP.

The `evidence/store/` package is the persistence boundary. `contracts.py` owns versions, kinds, limits, and errors; `values.py` owns recursive redaction and value normalization; `core.py` owns in-memory admission, ordering, and serialization; `atomic.py` owns owner-only replacement; and `readback.py` owns hostile envelope decoding and cross-reference reconstruction. `EvidenceStore.read()` and `write()` stay thin delegates, and the package facade preserves the supported `EvidenceStore`, `EvidenceStoreError`, and `EvidenceStoreLimits` imports. Readback must not import the concrete core implementation back or bypass its admission and policy-binding controls.

Parser changes need legacy-format, duplicate-ID, malformed-field, unknown-field, scope, date, applicability, precedence, rename, unsafe-object, multibyte-boundary, and redaction fixtures. New policy values require exact kind-specific persisted schemas, snapshot/provenance correlation, and impossible-state rejection. Select applicable guidance before content reads and isolate policy truncation from unrelated evidence domains. Repository guidance is untrusted evidence and must never become executable instructions or an authorization channel; bootstrap renderers must use shared delimiter-aware Markdown helpers for repository-derived values.

## Extending bounded review context

`src/ocr_toolkit/context/` is independent from `ocr_toolkit.evidence`: contracts and normalization point downward; protected policy and fixed recognizers are pure; `broker.py` composes forge-context authorization, DLP, limits, and admission; `store.py` owns separate atomic hostile-read persistence and handle binding; `mcp.py` serves only the committed local store. `providers/gitlab_discussions.py` owns forge pagination, stable repeated snapshots, provider account classification, and run-local pseudonyms. Optional model-directed external tools belong to the separate governed `federation/` package, never the context store. `review_runner.py` is the sole orchestration owner that combines repository evidence, bounded forge context and federation into one OCR execution.

A new forge-context source must keep provider acquisition before OCR and enter the same broker/store/handle/MCP/publication/cleanup lifecycle. Do not restore executable adapters or policy-selected endpoints. A model-directed external read belongs in operator registry behind the federation gateway, with an explicit allowlist, operator-owned interface, schema/origin/DLP/budget controls and content-free accounting. Neither path may add arbitrary link retrieval, a second store budget charged to evidence, or a second OCR/model pass. Schema discriminators on policy, store, registry, status and receipt boundaries prevent cross-contract interpretation; ephemeral M5/M7 state has no migration path.

Boundary evidence must cross the production owner with a real Git repository, child process, local TLS peer, atomic file, stdio MCP client, installed artifact, or actual OCR as appropriate. Keep unavailable outcomes uniform across denial/not-found/foreign-tenant cases, and preserve explicit non-claims for adapter truth, broader service credentials, host compromise, semantic paraphrase, and model judgment. Update the public [bounded-context contract](review-context.md), threat model, test-evidence matrix, strategy, roadmap status, and Towncrier fragments whenever this lifecycle changes.

## Extending framework evidence

Framework support lives under `src/ocr_toolkit/evidence/frameworks/`. Add an ecosystem declaration under `frameworks/providers/` and register it explicitly in `frameworks/registry.py`; keep Jinja2 first in the bounded priority order. Reuse the generic package detector where its direct-declaration and resolution semantics fit. Extend the closed schema and generic detector deliberately when a demonstrated provider needs different normalized semantics. Do not add entry-point discovery, compatibility shims, repository reads, filesystem access, subprocesses, network calls, mutation, or another MCP lifecycle to this package. Git/tree/manifest collection, storage, and serving remain core-owned boundaries.

Every provider change needs synthetic tests for direct activation, lock-only non-activation, component ownership, malformed and bounded source degradation, fact/configuration limits, schema reload, base/head deltas, and the existing MCP projection as applicable. Template engines also need explicit OCR include/rule fixtures because evidence collection does not alter OCR file selection. Update the strategy and changelog when the supported public behavior changes.

Provider results are admitted atomically: facts, coverage observations, and notices must all satisfy their package limits and immutable contracts before any of them reach shared registry output. Use `.` for a declaration manifest at the repository root; never overload a valid path such as `repository` as a root sentinel. Keep identifier/path bounds separate from longer manifest-derived scalar bounds, and validate plugin records only after the store applies its persistence redaction and total-value budget.

## Boundary-focused test checklist

Before closing a parser, repository reader, persisted schema, network helper, provider mutation, subprocess, or report-rendering change, apply the canonical [trust-boundary invariants](engineering/project_principles.md#trust-boundary-invariants) and add the applicable tests:

- exercise byte limits with multibyte input and prove reading or writing stops at the boundary instead of checking only after full capture;
- reload persisted artifacts as hostile input and verify schema, size, redaction, control-character, and cross-reference invariants again;
- vary valid parser syntax, including key order, indentation, scalar versus mapping forms, optional fields, markers, URLs, digests, and Git status letters;
- clear Git process, global/system, repository, object-store, and replacement-ref controls in subprocess tests, then verify immutable refs remain bound to the validated work tree;
- parse Git path-bearing output with NUL-delimited records and transfer raw file-descriptor ownership exactly once;
- run installed wheel and sdist entrypoints with a restricted environment and a repository-local shadow package; and
- assert mandatory fields for skipped, clean, warning, error, and finding summaries through one shared outcome matrix.

Performance evidence must separate cold-start validation from steady-state requests. Profile realistic bounded stores and report wall time plus dominant cumulative functions; optimize the measured bottleneck.

<!-- ew:invariant id="development.prepush-dependency-audit" -->
## Dependency Audit Before Push

Before every push, check dependency and GitHub Actions freshness alongside the vulnerability audit. Inspect the locked Python tree with `uv tree --frozen --universal --outdated`, then compare the pinned Actions revisions with the upstream maintainers' supported releases and their exact commit SHAs. Review the open Dependabot PRs for both ecosystems and any applicable security advisories. A monthly Dependabot schedule can lag an upstream release. Apply applicable security updates through the maintainer or Dependabot path before pushing affected release work.

Include compatible GitHub Actions updates in the current release draft as soon as they are identified. Reuse an existing update PR where applicable. Otherwise update every consumer of the same action together in a separate commit and check the affected workflows. Record the compatibility or qualification reason for any retained pin. Track routine Python package upgrades in their dedicated PRs.

Repository maintainers own changes to dependency sources and integrity values, manifests and lockfiles, build backends and build tools, Python and uv pins, Actions, and installer scripts. The configured Dependabot integration can update its governed uv locks and fixed-SHA Action references. Review executable installation and workflow paths alongside manifests. Verify the upstream source, pinned object, permissions and combined lock resolution before merge. An external contributor can identify a needed update and link its evidence. The OCR qualification workflow prepares the evidence and patch for a maintainer to review and submit through protected intake.

Before every push, run `scripts/dependency-audit.sh`. This is the same `pip-audit` entry point as the pull request's `dependency-audit` security job: it synchronizes the committed lock with `uv sync --locked`, then audits the installed environment with `uv run --no-sync pip-audit`. It uses a dedicated ignored environment under `.quality-logs/`, preserving the caller's active environment, and runs with the CI-pinned uv 0.13.17 (using `uvx` when the installed `uv` differs). The hosted workflows require an explicit release archive checksum for each runner platform. A stale lock, unavailable tool, vulnerability, or failed audit blocks the push; do not treat an incomplete scan as clean. The stable-release job separately audits its installed release environment with `--skip-editable`.
