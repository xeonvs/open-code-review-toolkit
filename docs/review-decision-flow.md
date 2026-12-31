# Review decision flow

With `--debug-dir` on either local command, a private observer records these
checks without changing execution or admission. Ordinary commit and range
reviews can capture raw output before finalization. Workspace and Analysis
omit raw output. The [journal](local.md#reproduce-a-failed-analysis) saves stage
checkpoints, separates Review from Analysis, and records cleanup
and successful or failed report delivery. See [local debug bundles](local.md#private-debug-bundle)
for bounds, missing artifacts and incomplete journal semantics. The actual
bootstrap, private diagram collector and run-bound native task/tool projection
are captured only where permitted before isolated-session cleanup. Their raw content never enters
result admission or provider publication. Local report and
debug delivery pin their private parent directory before creating entries, so a
same-user replacement of a visible ancestor cannot redirect a retained artifact.

This document is the canonical visual map of the toolkit's end-to-end review decisions. It
connects configuration and immutable identity, OCR execution, result and action-receipt
validation, additive diagnostics, publication DLP, GitLab posting, and optional later actions.
The shorter diagrams in [the toolkit strategy](engineering/toolkit_strategy.md) remain
architecture overviews; this document owns the detailed operational branches.

The diagrams describe toolkit decisions, not OCR finding quality or GitLab merge policy. The
executable authorities remain the runtime validators and their contract tests. If this map and
an executable contract disagree, the change is incomplete: update the implementation, tests,
and every affected public contract together before release.

## Color legend

| Color | Meaning |
| --- | --- |
| Green | Successful terminal state: the intended review signal was retained or published. |
| Orange | Warning terminal state: useful signal survived, but completeness or a later action is limited. |
| Red | Error terminal state: the current stage stopped and must not claim successful publication. |
| Gray | Auxiliary or neutral state: input, processing step, or an intentional non-publication path. |
| Blue | Decision or validation boundary. |

The same palette is repeated in every diagram so a terminal state never changes meaning between
views.

## Optional progress observer

[`OCR_REVIEW_PROGRESS`](configuration.md#review-progress) observes toolkit phases
and elapsed time. The native step may also expose the verified preview size
and the sum of completed built-in evidence actions in a validated, bounded
receipt. These provisional counts grant no coverage or publication authority.
The observer can count distinct file checkpoints in a stable prefix of this
run's private session. It checks repository, range, record chain and membership
in the dispatched selection. This does not satisfy the terminal trace check
for reuse. The observer never forwards native text or reads the review result.

```mermaid
flowchart TD
    requested[Review starts] --> enabled{Progress enabled?}
    enabled -- Explicit false --> absent[No observer]
    enabled -- True, empty or omitted --> stream{Safe output transport?}
    stream -- Interactive terminal --> terminal[Open an owned nonblocking terminal writer]
    stream -- Explicitly nonblocking --> nonblocking[Use the supplied nonblocking stream]
    stream -- Linux blocking pipe --> pipe{Independent nonblocking writer<br/>verified on the same pipe?}
    pipe -- No --> disabled[Disable optional observer]
    stream -- Other blocking or unavailable --> disabled
    terminal --> emit[Emit bounded milestones and timed updates]
    pipe -- Yes --> emit
    nonblocking --> emit
    emit --> writable{Write accepted?}
    writable -- Yes --> next[Continue until review ends or message cap]
    writable -- Full or closed --> disabled
    next --> stopped[Stop and release observer]
    disabled --> review[Review continues unchanged]
    absent --> review
    stopped --> review

    classDef success fill:#d1fae5,stroke:#15803d,color:#14532d,stroke-width:2px;
    classDef warning fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px;
    classDef error fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:2px;
    classDef auxiliary fill:#f3f4f6,stroke:#6b7280,color:#1f2937;
    classDef decision fill:#dbeafe,stroke:#2563eb,color:#1e3a8a;

    class emit,next success;
    class disabled,absent,stopped,review,requested,terminal,nonblocking auxiliary;
    class enabled,stream,pipe,writable decision;
```

## End-to-end control flow

Local execution preserves the configured API provider by default. Optional
`OCR_LLM_AUTH_MODE=chatgpt` selects native OCR authentication only with
`local` or `review --local`. GitLab rejects it before native-store access. Its preflight
checks structural readiness, while OCR owns grant/expiry validation on use.
Neither preflight nor review initiates login or falls back to another provider.

API preflight first requires a valid protocol, URL, token and model. After exact
binary qualification, it checks native routing capabilities before GitLab or
metadata HTTP. The shared URL parser preserves valid URL components; a native
client without qualified query preservation cannot review a queried inference
URL. Review enforces that same capability before writing its isolated API config.
Pathless OpenAI roots receive the documented `/v1` default; this notice is not a
review warning or evidence of model reachability. Optional `/models` validation
does not send an inference request; [configuration](configuration.md#provider-endpoint-and-completion-cap-contract)
owns the full endpoint contract.

```mermaid
flowchart TD
    start{Review command?} -- review with explicit paths --> auth{Explicit local ChatGPT mode?}
    start -- local --> source{Source and options valid?}
    source -- No --> preflight_error
    source -- Workspace --> capture{Locked snapshot acquired with base rules<br/>and external MCP disabled?}
    capture -- No --> preflight_error
    capture -- Yes --> outputs{Fresh private outputs outside checkout<br/>and recovery state?}
    source -- Commit or range --> outputs
    outputs -- No --> preflight_error
    outputs -- Yes --> auth
    auth -- No --> api[Use configured API provider]
    auth -- Yes --> local_auth{Local profile, qualified binary,<br/>native store and config valid?}
    local_auth -- No --> preflight_error[Review blocked before OCR]
    local_auth -- Yes --> native_auth[Isolate runtime config; link only native auth;<br/>OCR owns grant checks and refresh]
    api --> input{Review limits, configuration, immutable B/H and ancestry,<br/>merge-base B, target state and paths valid?}
    native_auth --> input
    input -- No --> preflight_error
    input -- Yes --> profile{Local or GitLab MR?}
    profile -- Local --> advice_mode{Local Analysis mode?}
    advice_mode -- Configured, enabled or off --> recovery_host{macOS reuse requested?}
    advice_mode -- Auto with explicit zero budget --> preflight_error
    advice_mode -- Advice or budgeted auto --> advise[Compare immutable declarations and callers<br/>and print a local decision before dispatch]
    advise --> auto_run{Auto with supported evidence<br/>and no reuse request?}
    auto_run -- Yes --> opt_in[Enable full Analysis with separate soft budget<br/>100,000 tokens by default]
    auto_run -- No --> ordinary_review[Keep ordinary review and eligible reuse]
    opt_in --> recovery_host
    ordinary_review --> recovery_host
    recovery_host -- No --> acquire
    recovery_host -- Yes --> protected_launch{Registered image and host launch enforcement verified?}
    protected_launch -- No --> preflight_error
    protected_launch -- Yes --> acquire
    profile -- GitLab MR --> detached{Detached pipeline and<br/>checked-out source H?}
    detached -- No --> preflight_error
    detached -- Yes --> initial_state{Same-project MR identity<br/>and lifecycle valid?}
    initial_state -- Invalid --> preflight_error
    initial_state -- Merged or closed --> terminal_route[Upsert expected terminal status;<br/>no evidence, OCR, findings, or approval]
    terminal_route --> terminal_gate{Closed with strict posting?}
    terminal_gate -- Yes --> terminal_strict_error[Required gate nonzero;<br/>a reopened MR needs a new review]
    terminal_gate -- No --> terminal_note[Advisory terminal skip complete]
    initial_state -- Open --> current_diff{Current MR diff base/start/<br/>head/version and target valid?}
    current_diff -- No --> preflight_error
    current_diff -- Yes --> protected{Actual target protected?}
    protected -- Yes --> target_policy[Use captured target T as policy P]
    protected -- No --> selector{Protection mode?}
    selector -- required --> preflight_error
    selector -- unprotected --> limited{Limited context and<br/>no federation?}
    limited -- No --> preflight_error
    limited -- Yes --> unprotected_rules[Read T Rules only as<br/>untrusted guidance]
    selector -- auto --> default_policy{Same-project default branch<br/>exists and is protected?}
    default_policy -- No --> preflight_error
    default_policy -- Yes --> separate_policy[Capture default policy P<br/>separate from actual target T]
    target_policy --> label_check
    unprotected_rules --> label_check
    separate_policy --> label_check
    label_check{Serialized label request?} -- Disabled or absent --> acquire[Collect bounded immutable evidence<br/>and optional authorized context]
    label_check -- Fresh addition --> acquire
    label_check -- Ambiguous --> preflight_error
    label_check -- Existing attempt --> recover_analysis[Reconcile verified report or issue a signed interruption<br/>without model calls or approval]
    acquire --> evidence_budget{Complete mandatory evidence<br/>fits hard resource bounds?}
    evidence_budget -- No --> evidence_budget_stop[Closed v7 evidence-budget status;<br/>no model; fresh diagnostic only;<br/>preserve previous review]
    evidence_budget -- Yes --> version_ok{OCR patch qualified for this toolkit<br/>and requested plan comparison?}
    version_ok -- No --> preflight_error
    version_ok -- Yes --> diagram_setup[Prepare optional run collector by mode<br/>and qualified OCR capability;<br/>closed feedback allows bounded corrections;<br/>fault/conflict/budget omits only diagram]
    diagram_setup --> registry[Parse registry; freeze operator interfaces/tools;<br/>start bounded federation gateway]
    registry --> acquire_ok{Mandatory evidence, context, and<br/>federation readiness valid?}
    acquire_ok -- No --> preflight_error
    acquire_ok -- Yes --> gitlink_check{Changed gitlink?}
    gitlink_check -- Yes --> gitlink_scope{Pure pointer shape and<br/>capability-qualified OCR?}
    gitlink_scope -- No --> gitlink[Closed v6 unqualified status;<br/>model not started]
    gitlink_scope -- Yes --> gitlink_projection[Freeze original trees, ordinary diff,<br/>Git inputs and child overrides]
    gitlink_projection --> preview[Run exact OCR preview with<br/>toolkit-owned child environment]
    gitlink_check -- No, local --> plain_analysis{Plain local Analysis without<br/>a workspace or reuse session?}
    plain_analysis -- No --> preview
    plain_analysis -- Yes --> offline_git[Disable Git transport and lazy fetch<br/>Omit only a complete recognized HTTPS transport batch]
    offline_git --> preview
    gitlink_check -- No, GitLab --> ordinary_projection[Freeze immutable ordinary diff and Git inputs;<br/>isolate unconditional Runner include]
    ordinary_projection --> preview
    preview --> preview_ok{Preview accepted and applicable<br/>Git partition verified, including<br/>binary exclusions?}
    preview_ok -- Unclassified diagnostics --> preview_unclassified[Closed stage/count status;<br/>model not started]
    preview_ok -- Other failure --> preview_error[OCR not started; bounded failure path]
    preview_ok -- Yes --> selected{Qualified gitlink and<br/>no ordinary file selected?}
    selected -- Yes --> no_work[Closed v6 no-model coverage;<br/>advisory post, strict mode nonzero]
    selected -- No --> gitlab_history{GitLab --reuse with verified profile, parent chain,<br/>settings, original paths plus Git additions,<br/>dependencies and second preview?}
    gitlab_history -- Exact published repeat --> ci_repeat[Confirm exclusions for all selected files.<br/>No fresh groups or model requests]
    ci_repeat --> handshake
    gitlab_history -- Analysis --> ci_diagram[Full inventory without parent lookup.<br/>Eligible primary work can seed history after posting.]
    ci_diagram --> handshake
    gitlab_history -- Enriched fallback --> ci_record[Keep the full selection and capture whole groups before cleanup.]
    ci_record --> handshake
    gitlab_history -- Yes --> ci_partial[Exclude verified files or whole enriched groups.<br/>Recheck diagram dependencies and gateway callers.<br/>Assign diagram output to the first fresh group.<br/>Keep partial coverage and block approval]
    ci_partial --> handshake
    gitlab_history -- No --> reuse_check{Explicit local reuse unable to seed history?<br/>External Rules, offline MCP preview, unsafe inputs, empty selection,<br/>more than 512 rows including exclusions or unverified diff}
    reuse_check -- Yes --> reuse_stop[Exit 2 before model dispatch with a localized reason]
    reuse_check -- No --> local_reuse{Eligible local reuse with matching completed file keys?<br/>Qualified binary, checked history text, no changed gitlinks,<br/>no full-range Analysis}
    local_reuse -- Yes --> federated_reuse{Governed external MCP or local diagram?}
    federated_reuse -- Yes --> live_tools[Confirm exclusions with a second preview.<br/>An exact signed diagram repeat can skip all groups.<br/>Otherwise the first fresh group draws the diagram.<br/>Recheck cited groups and gateway callers]
    live_tools --> handshake
    federated_reuse -- No --> continuation{Exact partial checkpoint and matching completed file history?<br/>Original registration proof when qualified}
    continuation -- Yes --> handshake
    continuation -- No --> local_reuse_preview[Check new paths and strict group carry. Skip only clean file matches.<br/>Recheck other findings and confirm exclusions with a second preview]
    local_reuse_preview -- Confirmed --> handshake
    local_reuse_preview -- Execution or artifact failure --> preview_error
    local_reuse_preview -- Unrepresentable, refused, unclassified or mismatched exclusions --> reuse_full[Keep full native selection]
    reuse_full --> handshake
    local_reuse -- No --> workspace_view{Workspace Analysis?}
    workspace_view -- Yes --> locked_view[Recheck the captured range and base rules<br/>in the locked workspace repository]
    locked_view --> same_preview
    workspace_view -- No --> analysis_view{Analysis with Git projection<br/>or active local reuse session?}
    analysis_view -- No --> handshake
    analysis_view -- Yes --> analysis_layout{Direct Git directory or verified local<br/>linked worktree with common objects?}
    analysis_layout -- No --> preview_error
    analysis_layout -- Yes --> analysis_repo[Prepare detached GitLab or local repository<br/>and bind MCP to original review store]
    analysis_repo --> same_preview{Range, patch, selection and<br/>private inputs verified?}
    same_preview -- No --> preview_error
    same_preview -- Yes --> handshake{Built-in stdio initialize and tools/list<br/>in native directory within 25 seconds?}
    handshake -- No --> preflight_error
    handshake -- Yes --> resume_check{Local continuation checkpoint available?}
    resume_check -- No --> plan_input{Plan requested for explicit Analysis<br/>or a fresh label event?}
    resume_check -- Yes --> reconstruct[Reconstruct completed items in the disposable OCR home]
    reconstruct -- Failed --> review
    reconstruct -- Ready --> resumed[Run native review with --resume]
    resumed -- Confirmed pre-dispatch refusal --> review
    resumed -- Other outcome, no retry --> exit
    plan_input -- No --> label_reserve
    plan_input -- Yes --> plan_route{Admitted input, pinned version and<br/>unchanged HTTPS API settings?}
    plan_route -- No --> preview_error
    plan_route -- Yes --> plan_transport[Bind one private listener<br/>and preserve primary request bodies]
    plan_transport --> label_reserve
    label_reserve{Live one-shot request?} -- No --> review[Run OCR against immutable from/to refs<br/>with the admitted tools and review guidance]
    label_reserve -- Yes --> claim{Unique bot draft reserved<br/>and read back for current event?}
    claim -- Yes --> review
    claim -- No --> preflight_error
    plan_transport -. Full declaration or exact submission tool after a successful nonempty Analysis response .-> plan_claims[Append untrusted claims to Analysis user input]
    plan_claims -.-> analysis
    review -. Opted-in full run with diagram or Analysis .-> baseline[Save eligible primary file groups for a later local review;<br/>whole-range outputs are generated fresh]
    review -. Analysis enabled .-> analysis[Investigate the same range with a separate token budget]
    review -. GitLab polling enabled .-> drift{Stale or terminal MR proven<br/>during the native run?}
    analysis -. Same GitLab poll .-> drift
    drift -- No or unavailable --> keep_running[Continue the same run]
    drift -- Yes --> stop_native[Stop the process group, discard output,<br/>report spend and clean up]
    stop_native -- Cleanup succeeded --> retry_target{Only target head changed<br/>before any write or reservation?}
    stop_native -- Cleanup failed --> integrity_error
    retry_target -- Yes --> retry_job[Exit 77 without posting;<br/>optional new GitLab job]
    retry_target -- No --> posting_error
    analysis -. returns with main review .-> verify_view{Private view unchanged<br/>or unnecessary?}
    verify_view -- No --> discard_view[Discard unadmitted result<br/>and clean up the session]
    verify_view -- Yes --> exit
    review -- Analysis disabled --> exit{Review exit code}
    exit -- No private handoff (75) --> no_handoff[Job-only failure;<br/>do not read another run's status or contact GitLab]
    exit -- Other nonzero --> execution_cleanup
    exit -- Zero or admitted exit-one operational partial --> local_reuse_trace[Observe bounded dependencies for reviews with reuse<br/>enabled while the native HOME is available]
    local_reuse_trace --> action_receipt[Read evidence action receipt]
    action_receipt --> diagram_snapshot[Snapshot optional candidate before cleanup;<br/>failure becomes omission]
    diagram_snapshot --> execution_cleanup[Capture optional local debug inputs and trace;<br/>remove ephemeral inputs and native HOME]
    execution_cleanup --> cleaned{Mandatory cleanup succeeded?}
    cleaned -- No --> integrity_error[Delete unsafe handoff;<br/>normal publication blocked]
    cleaned -- Yes --> successful_run{Exit zero or verified operational partial?}
    successful_run -- No --> runtime_error[No normal result publication;<br/>failure remains in job without full review identity]
    runtime_error -. Local Analysis .-> local_failure_reason[Show exit code and closed diagnostic in local report<br/>Keep an unknown cause explicit and discard raw output]
    successful_run -- Yes --> finalize[Enter result finalization]
    finalize --> analysis_admit{Native Analysis fields match request and main status?}
    analysis_admit -- No --> integrity_error
    analysis_admit -- Yes --> analysis_signals[Keep verified stop and failed submission states separately<br/>For local failures retain closed signals and compare admitted usage to budget<br/>Always run Analysis DLP independently of primary DLP<br/>Discard raw Analysis diagnostics]
    analysis_signals --> core{Result, manifest exact B/H/range, full selection<br/>and reuse coverage, mandatory cleanup,<br/>action and federation receipts valid?<br/>No comment_refiled after Toolkit narrowed review?<br/>No reported code_comment failure in narrowed local or GitLab review?}
    core -- No --> rejection_diag[Emit closed result shape and execution facts;<br/>missing contract vs zero evidence;<br/>independent summary counts when available]
    rejection_diag --> integrity_error
    core -- Yes --> analysis_plan_check[For admitted Analysis with a plan, check quotes<br/>Use verified selected head objects for technical tokens<br/>Omit protected units and recheck joins, DLP and rendering]
    analysis_plan_check --> diagram_admit[Admit optional typed candidate against native range,<br/>bounded immutable text metadata and whole-unit DLP;<br/>fault, conflict or budget omits whole diagram]
    diagram_admit --> diag[Classify native read misses using qualified error forms;<br/>keep unknown tool failures independent;<br/>validated diagram failures stay optional]
    diag --> dlp_mode{OCR_DLP_ENABLED?}
    dlp_mode -- true --> dlp[Check original, hidden and decoded material;<br/>prepare bounded inert prose and recheck it;<br/>check registered external metadata, result keys and values;<br/>source roles refine keys, never confidentiality;<br/>publication and private-field DLP]
    dlp_mode -- false --> disabled[Skip semantic material rejection;<br/>prepare bounded inert prose;<br/>reject unsafe presentation;<br/>keep risk warning and force comment-only]
    disabled -- Unsafe or over bounds --> integrity_error
    disabled -- Safe --> publishable
    dlp --> dlp_state{DLP state}
    dlp_state -- passed --> publishable[Complete publishable projection]
    dlp_state -- private-sanitized --> publishable
    dlp_state -- publication-filtered --> partial[Safe partial output; analysis stays complete<br/>only when native coverage proves it]
    publishable --> mode{Execution profile}
    partial --> mode
    mode -- Local --> local_history[Determine fresh file history eligibility<br/>from original coverage and publication decisions.<br/>After a hidden finding retain only proven independent groups.<br/>Global loss or uncertain attribution blocks fresh entries.]
    local_history --> local_result[Validate receipt-less local result;<br/>bind observed dependencies to native coverage for reuse;<br/>revalidate carried findings before delivery;<br/>record fallback for federated reuse requests]
    local_result --> local_output{Explicit local provider?}
    local_output -- Yes --> local_file[Shared summary and findings to private Markdown and console;<br/>optional Analysis text in private Markdown]
    local_file --> local_delivery{Artifact and console delivery succeed?}
    local_delivery -- Yes --> workspace_local{Workspace snapshot?}
    workspace_local -- Yes --> local_done
    workspace_local -- No --> checkpoint[Recheck account binding before saving history or checkpoints.<br/>Skip saving and warn if changed or unverifiable.<br/>Confirm successful writes separately.<br/>Only an admitted full-selection provider partial can seed<br/>a checkpoint for verified groups.<br/>A narrowed partial leaves the existing checkpoint unchanged.]
    checkpoint --> local_done[Local delivery complete with the admitted status;<br/>no platform actions]
    local_delivery -- No --> local_error[Nonzero delivery failure;<br/>preserve any completed artifact]
    runtime_error -- Explicit local --> local_failure[Closed failure summary to console;<br/>artifact if destination was accepted]
    integrity_error -- Explicit local --> local_failure
    local_output -- No --> local_handoff[Private JSON handoff only]
    transaction_ok -. Confirmed primary and same-job post --include-analysis .-> analysis_stage[Verify signature and current MR<br/>Recheck Analysis body and assembled note with DLP<br/>Stage new report in draft mode]
    analysis_stage --> analysis_summary[Publish or update one report per SHA<br/>and verify its link in the summary]
    analysis_summary -. Link alone unconfirmed .-> link_pending[Keep primary review and reservation<br/>Retry delivery without new model work]
    recover_analysis --> recovery_note[Same-job post verifies status-only proof<br/>and reconciles the visible note or verified staged draft]
    runtime_error -. Reserved request .-> recovery_note
    analysis_summary -. Confirmed label report .-> consume_request
    recovery_note -. Verified label delivery .-> consume_request
    consume_request{Same event before removal<br/>and bot removal confirmed?} -- Yes --> retire_attempt[Retire only this reservation]
    consume_request -- No --> retain_attempt[Keep attempt and report conflict<br/>Ask to reapply a lost label]
    mode -- GitLab MR --> receipt[Attach validated ordinary or partial receipt:<br/>diff, full selection, target T, policy P and CI job;<br/>retain the preview and executable identity for omitted Git ignores]
    receipt --> history_readback[Authenticate any private history handoff.<br/>If only parent evidence is lost, publish fresh findings<br/>as partial and fail the job. Recheck MR intent for metadata<br/>and enriched jobs, plus CI outcomes and discussions for enriched.]
    history_readback -- Exact repeat --> repeat_check{Original job, signed inputs, diff and published discussions still match?}
    repeat_check -- Yes --> keep_report[Keep report and threads unchanged.<br/>Save a signed pointer without approval]
    repeat_check -- No --> posting_error
    history_readback --> post{Posting input valid at readback?}
    post -- No --> posting_error[Job-local publication-policy error;<br/>findings transaction not started]
    post -- Yes --> diagram_post[Revalidate the same source bounds and DLP;<br/>render flowchart with deterministic LR/TB or sequence;<br/>fault omits diagram, findings continue]
    diagram_post --> live_state{Current MR diff, target T,<br/>policy P and lifecycle valid?}
    live_state -- Proven stale before first write --> retry_target
    live_state -- Invalid, unavailable or terminal --> posting_error
    live_state -- Open --> transaction[Publish current findings and summary<br/>with bounded readback and rollback]
    transaction --> transaction_ok{All required writes succeed?}
    transaction_ok -- No --> posting_error
    transaction_ok -- Yes --> published{Projection complete?}
    transaction_ok -. Context off .-> clean_export[Forward signed clean files after verified delivery.<br/>Bind partial work to its parent inventory.]
    transaction_ok -. Enriched recording .-> history_export[Verify additions, confirmed same-version summary replacement<br/>and all remaining threads. A failed export leaves delivery intact.]
    published -- Yes --> success[Review signal published]
    published -- Safe partial --> warning[Safe review subset published;<br/>not a complete public review]
    published -- Repository partial v14 --> warning

    classDef success fill:#d1fae5,stroke:#15803d,color:#14532d,stroke-width:2px;
    classDef warning fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px;
    classDef error fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:2px;
    classDef auxiliary fill:#f3f4f6,stroke:#6b7280,color:#1f2937;
    classDef decision fill:#dbeafe,stroke:#2563eb,color:#1e3a8a;

    class success,local_result,terminal_note success;
    class warning warning;
    class local,local_history,analysis_plan_check auxiliary;
    class reuse_stop,preflight_error,terminal_strict_error,preview_error,discard_view,gitlink,preview_unclassified,no_handoff,runtime_error,integrity_error,posting_error error;
    class no_work warning;
    class start,api,native_auth,terminal_route,target_policy,unprotected_rules,separate_policy,acquire,diagram_setup,registry,gitlink_projection,ordinary_projection,preview,analysis_repo,review,diagram_snapshot,local_reuse_trace,finalize,diagram_admit,diag,dlp,disabled,publishable,partial,receipt,diagram_post,transaction auxiliary;
    class workspace_view,auth,local_auth,input,profile,detached,initial_state,terminal_gate,current_diff,protected,selector,limited,default_policy,acquire_ok,gitlink_check,gitlink_scope,preview_ok,selected,reuse_check,analysis_view,analysis_layout,same_preview,verify_view,exit,core,dlp_mode,dlp_state,mode,post,live_state,transaction_ok,published decision;
```

A standalone `local --preview` follows source preparation and selection under
the review lock with disposable artifacts. It checks the prospective history
size and returns before MCP startup, history invalidation and native review.
Failure to prove selection ends the estimate. A real review repeats preparation.

For [local reuse](review-limits.md), recheck Rules and checkout, bound
the prospective record and mark assigned work unfinished before dispatch.
Failure here also stops model work. Report the actual split before launch.
Only a successful write after delivery confirms new history.
For local `--reuse`, record eligibility first. After delivering the report
and rechecking the registration, append the writer outcome to private
Markdown and finalize the reserved JSON field on the same delivered
artifacts. A missing confirmation never establishes persistence.

Recognized stops record an identity-bound `ocr.pre-execution-status/v5` or
gitlink-specific v6, or hard-evidence-budget v7, with a closed stage and
`model_execution=not_started`. Mandatory snapshot/category capacity scales with
the immutable inputs while optional typed facts retain separate limits. Optional
record/delta byte overflow retains mandatory evidence, withholds unsafe
comparisons and persists partial coverage; only a genuine mandatory overflow
selects the hard-budget stop. The
absolute store bounds are 100000 records and 20 MB serialized evidence; Git trees
remain limited to 20000 entries and changed paths to 10000. A v7 note contains
only unit/count/limit and the authenticated review identity. It never authorizes
approval or old-thread cleanup.
A stale merge-request revision is reported only in the old job's local output;
it never posts into the newer merge request. Pure changed gitlinks under
capability-qualified OCR are projected from the original trees before preview; unsafe forms
stop. Zero selected ordinary files also stop without model execution and use
an advisory v6 status. A missing Rules path on the protected policy commit, outside the introducing MR case, produces a v8 setup note after exact-policy revalidation and exits nonzero. Note-capable setup and preview statuses carry the complete authenticated
B/H/T/P identity for live revalidation before each write; setup also requires
the exact captured P. Unclassified preview diagnostics retain only a bounded
count, never raw stderr. Generic OCR, parse, schema and provider failures
without a posting-eligible full identity remain in the job. A current result whose
MR becomes terminal before posting does not publish a new normal review; the
pre-execution terminal-status note is a separate path.

On provider failure in label mode, a job without a matching label passes
only the closed failure reason to post. A reserved request binds the reason
inside its signed recovery envelope. Post verifies it before printing guidance
in the job. Only the Analysis status can reach the MR through recovery.

Evidence keeps the reviewed `B..H` delta, the actual target T, and the selected
policy commit P distinct. The optional bounded `ref=target` snapshot exposes
untrusted file metadata and dependency facts for relevant changed paths at T;
it cannot supply Rules, guidance, decisions, a second delta, or an absence
proof. If only T's optional tree scan exceeds its entry budget, the snapshot
stays empty with an explicit omission diagnostic while B/H/P evidence remains
intact. Failure to resolve T or a non-budget repository read error still stops
the review. Local review has no GitLab target snapshot.

Source-bound `existing_code` and `suggestion_code` may contain HTML-like syntax
only after exact immutable reviewed-head proof and safe code rendering. Other
publication text and unproved code retain the ordinary HTML restriction; all
code still crosses the remaining secret, PII, forbidden-value and control
checks. Publication `ocr.publication/v2` separates public omitted fields and
reasons from private-only sanitized fields and reasons. The v4 summary signal
and ordinary receipt expose those closed counts without converting OCR coverage or
provider posting counts.

Finding source requests are planned together and coalesced by immutable Git
object before optional diagram reads. Complete bounded text validation precedes
excerpt admission; small excerpts from large files do not become full syntax
inputs. GitLab remapping precedes its separate batched suggestion verification.
Read or budget failures withhold the optional code exception/replacement while
retaining the finding and ordinary DLP checks.

Receipt v14 adds separate path-free effective repository coverage only for a
qualified partial gitlink review. Native OCR `complete` then covers its selected
ordinary files; it does not claim the skipped pointer or submodule contents.
Posting independently rebuilds original Git inputs and checks the native
selected/completed manifest before a current-result write. If publication DLP
filters the result, the producer first validates that native manifest and
passes only a path-free selection proof; posting checks the proof, original
coverage counts and remaining findings against Git. This route blocks
automatic approval, old finding-thread deletion, and requested discussion
resolution even when the native manifest is complete.

The core integrity boundary deliberately precedes additive diagnostics. A malformed result,
contradictory manifest, stale identity, failed cleanup, or missing/mismatched toolkit action
receipt blocks finalization. Missing required telemetry is an unexpected result
contract; valid telemetry with no primary evidence reports zero evidence calls
even when other calls ran. Closed result-shape and independent summary-count
diagnostics do not change error precedence or supply admission authority.
Result disposal and the original failure survive diagnostic output errors.
Explicit local debug can capture bounded inputs. Workspace and Analysis omit
raw output. Successful output always takes normal admission and atomic replacement.
Rejected handoffs are discarded. Historical private-diagnostic markers remain
hostile readback input and cannot authorize even receipt-less posting; current
execution does not produce those envelopes. By contrast, OCR's additive failed-tool envelope is diagnostic: it
cannot replace an otherwise valid manifest, findings, summary, or posting transaction.

During GitLab OCR execution, [periodic checks](operations.md#current-mr-freshness)
stop work on a proven stale or terminal MR. Unavailable reads leave OCR running.
Stopped output never enters partial admission. If only the target head changed
before any write or Analysis reservation, review and post propagate 77. Post
can also select 77 at its initial publication check. Later checks retain the
usual rollback and cleanup rules. Local and preview paths skip polling.

For a rejected review with valid zero primary evidence usage, review and post return 76.
The probe receipt is removed before OCR starts. The actual server advertises
tools before reading the private stores and loads them on the first tool call.
The job log distinguishes [startup causes and store timings](operations.md#ocr-diagnostics),
registration warnings and observed listing without calls.
An unavailable observation leaves the cause unknown. This exit preserves the previous MR state.

## Additive failed-tool diagnostic states

```mermaid
flowchart TD
    raw[OCR tool_calls] --> present{All diagnostic fields absent?}
    present -- Yes --> absent[State: absent<br/>no diagnostic log]
    present -- No --> shape{failure, failure_by_tool, and<br/>failure_details form one bounded envelope?}
    shape -- No --> invalid[State: invalid<br/>static malformed notice in console]
    shape -- Yes --> omit_args[Verify qualified read misses and discard raw arguments<br/>before normalized diagnostics and publication DLP]
    omit_args --> failed{Failed count is zero?}
    failed -- Yes --> verified_zero[State: verified, failed: 0<br/>no detail lines]
    failed -- No --> reconcile{Contradicts toolkit-owned<br/>completed evidence actions?}
    reconcile -- Yes --> conflicting[State: conflicting<br/>toolkit completion remains authoritative]
    reconcile -- No --> verified[State: verified, failed: N<br/>bounded redacted detail in console]

    absent --> retain[Retain authoritative review signal]
    invalid --> retain
    verified_zero --> retain
    conflicting --> retain
    verified --> retain
    retain --> later{Separate later-action policy}
    later -- Eligible --> later_ok[Later action may proceed]
    later -- Diagnostic blocker --> later_warn[Review stays published;<br/>later action does not proceed]

    classDef success fill:#d1fae5,stroke:#15803d,color:#14532d,stroke-width:2px;
    classDef warning fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px;
    classDef error fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:2px;
    classDef auxiliary fill:#f3f4f6,stroke:#6b7280,color:#1f2937;
    classDef decision fill:#dbeafe,stroke:#2563eb,color:#1e3a8a;

    class retain,later_ok success;
    class invalid,conflicting,verified,later_warn warning;
    class raw,absent,verified_zero,omit_args auxiliary;
    class present,shape,failed,reconcile,later decision;
```

Valid detail records are bounded, credential-redacted, and control-safe before they reach the
local stderr or CI job log. Dynamic detail text, paths, and per-tool failure maps never enter the
finalized result, receipt, merge-request comments, publication-DLP telemetry, or later-action
inputs. Ordinary receipt v16 records the failure state and original failure count.
Verified diagnostics also carry a read-miss total and separate counts for missing
files and ranges starting past the last line. Approval deducts those misses and
disjoint optional diagram failures. The toolkit action receipt v4 remains authoritative
for evidence attempts and completions.

The optional raw `arguments` string is bounded to 32768 characters and 131072
UTF-8 bytes. For a qualified `file_read` diagnostic it binds the request to the
admitted range before the raw string is discarded. Invalid
arguments make the additive diagnostic envelope invalid while retaining the review
signal. Public findings, warnings and suggestions still pass the full DLP checks.
Raw OCR stderr can contain arguments and stays private. A recovered comment batch
keeps its ordinary repair warning; neither repair nor diagnostic failure controls
summary publication through the later-action branch.

This separation applies in every execution profile. It is not a local-mode exception and it is
not an automatic-approval feature: publication owns review-signal delivery, while any later action
evaluates the already-published result independently.

## Posting and later-action states

The public `ocr-ci post` command emits one timing line after the posting
path completes, including failure paths. Stage times and request attempts
include nested freshness checks and any recovery the command performs.
See [GitLab posting measurements](gitlab.md#measure-gitlab-posting) for the
console fields.

```mermaid
flowchart TD
    handoff[Finalized result handoff] --> workspace_private{Workspace schema or marker present?}
    workspace_private -- Yes, including failed runs --> schema_error
    workspace_private -- No --> receipt{Toolkit receipt present?}
    receipt -- No --> ci_context{GitLab CI MR context?}
    ci_context -- Yes --> schema_error
    ci_context -- No --> direct[Standalone compatible receipt-less posting path]
    receipt -- Yes --> exact{Valid current ordinary or partial receipt?}
    exact -- No --> schema_error[Job-local publication-policy error]
    exact -- Yes --> partial_check{v14 partial gitlink receipt?}
    partial_check -- Yes --> filtered_gitlink{Publication-filtered gitlink receipt?}
    filtered_gitlink -- No --> source_proof{Original Git trees match fresh native selected and completed work;<br/>require a preview witness for omitted Git ignores?}
    filtered_gitlink -- Yes --> filtered_proof{Selected-item proof and original coverage match Git;<br/>validate the full preview witness for omitted Git ignores?}
    source_proof -- No --> schema_error
    source_proof -- Yes --> fresh{Current CI job, diff, target<br/>and policy authority valid?}
    filtered_proof -- No --> schema_error
    filtered_proof -- Yes --> fresh
    partial_check -- No --> ordinary_proof{Immutable Git diff matches native selection<br/>or the validated private selection proof?}
    ordinary_proof -- No --> schema_error
    ordinary_proof -- Yes --> fresh
    fresh -- No --> stale_error[Stale or unavailable;<br/>preserve prior review]
    fresh -- Yes --> projection{Publication projection}
    direct --> content[Discard empty and stub comments before counting;<br/>preserve previous findings and block approval on any discard]
    projection --> content
    content -- passed or private-sanitized --> exact_repeat[Count verified earlier threads before posting cap]
    publish[Publish findings and summary]
    exact_repeat --> publish
    content -- publication-filtered --> publish_partial[Count verified repeats; publish safe subset and limitation]
    publish --> writes{Posting transaction complete?}
    publish_partial --> writes
    writes -- No attempt or direct failure --> post_error[Posting failed;<br/>previous review state preserved]
    writes -- Draft publish attempted, partial or unknown --> draft_partial[Stop nonzero; retain attempted notes;<br/>attempt cleanup of unattempted drafts;<br/>preserve prior review]
    writes -- Yes --> public_ok[Review signal published]
    public_ok --> action{Optional later action eligible?<br/>v14 always ineligible}
    action -- Yes --> fresh_again{Identity and authority<br/>still current before write?}
    fresh_again -- Yes --> action_ok[Review published; later action completed]
    fresh_again -- No --> action_stale[Current publication stops nonzero;<br/>previous review preserved;<br/>published drafts may remain visible]
    action -- No --> action_warn[Review published; later action skipped,<br/>disabled, ineligible, or failed]
    action_ok --> cleanup{Old-review cleanup<br/>before each mutation}
    action_warn --> cleanup
    cleanup -- Before first mutation, stale --> action_stale
    cleanup -- All confirmed --> complete[Summary replaced;<br/>published finding threads preserved]
    cleanup -- After cleanup starts, drift or unconfirmed write --> cleanup_partial[Stop nonzero; old cleanup partial;<br/>retain current-run comments]

    classDef success fill:#d1fae5,stroke:#15803d,color:#14532d,stroke-width:2px;
    classDef warning fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px;
    classDef error fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:2px;
    classDef auxiliary fill:#f3f4f6,stroke:#6b7280,color:#1f2937;
    classDef decision fill:#dbeafe,stroke:#2563eb,color:#1e3a8a;

    class public_ok,action_ok,complete success;
    class publish_partial,action_warn warning;
    class schema_error,stale_error,post_error,draft_partial,action_stale,cleanup_partial error;
    class handoff,direct,content,publish auxiliary;
    class receipt,ci_context,exact,partial_check,source_proof,fresh,projection,writes,action,fresh_again,cleanup decision;
```

The current GitLab later action is an optional receipt-bound approval write. It is only one
consumer of the finalized state. Unprotected targets, disabled DLP, incomplete coverage,
publication filtering, non-zero or uncertain tool diagnostics, context blockers, used advisory
federation tools or uncertain federation accounting, identity movement, and
other documented gates can make that action unavailable without turning a successfully published
review into a failure. GitLab approval rules, Code Owners, protected-branch policy, and mergeability
remain external merge-policy authorities.

For a current GitLab review, `auto` selects protected default P only after the
actual target T is authenticated as unprotected; explicit `required` rejects T
and explicit `unprotected` retains its limited path. B is the current MR diff
base, H its source head, and `B != T` is valid. The code tuple and authority are
checked before each current-result write and again before an eligible approval. A policy-only
fast-forward of the same still-protected default branch may finish against
captured P when ancestry is proved; a changed default, lost protection, rewrite,
unverifiable ancestry, or moved code tuple stops. Exact v9–v13 and v15 receipts remain
historically readable under their frozen invariants but cannot authorize a
new current publication. Pre-execution v5/v6 retain embedded v11/v12 review
tuples; v7 retains the embedded v11 tuple for hard evidence-budget diagnostics.
All of those tuples still receive freshness checks. A detached GitLab CI job without the applicable receipt cannot use the
standalone direct-posting path; local review stays receipt-less and does not post
to GitLab. Pre-write checks leave a provider-side race; neither the diagram nor a comment-only
outcome implies that an earlier bot approval was revoked.

An approval refusal in a protected current ordinary review with an authoritative
manifest keeps the policy's first reason. The Technical details line for other
blockers groups exclusions with their dependent coverage and uses findings
before suppression and publication caps. Both the provisional and final note
carry the same refusal.

Within a single review, GitLab posting keeps the first copy of each exact finding before partial-review matching and the posting limit. If a reviewer suppressed any occurrence, all exact copies stay suppressed. Historical occurrence markers and the ambiguity check for partial retries use the original finding list. Distinct findings at the same location each retain a slot. With a current review receipt, a verified exact repeat on a retry or across diff versions in an untouched published inline root is counted as retained before the posting limit. If all findings are retained, only the new summary is written. Unknown identity or location leaves the finding eligible for publication. Receipt-free standalone posting does not match cross-revision discussions. Approval evaluates the full input finding set. Unmatched open bot findings on the current revision also block approval. Summary replacement preserves published findings even when a full repeat review omits them.

The draft publication sequence below applies to findings on the reviewed MR version.

```mermaid
sequenceDiagram
    participant T as Toolkit
    participant G as GitLab
    T->>G: Fetch reviewed diff version
    T->>G: Create and publish resolved inline drafts
    T->>G: Read published discussions
    alt Complete read with missing findings or unresolved positions
        T->>G: Publish fallback chunks once
        T->>G: Verify published fallback notes
        opt Missing or edited fallback note
            T->>T: Stop and preserve previous review
        end
    else All inline findings confirmed
        T->>T: Count published inline discussions
    else Unconfirmed read or ambiguous delivery
        T->>T: Stop and preserve previous review
    end
    opt Delivery confirmed and review still current
        T->>G: Publish summary with verified counts
        T->>G: Read back exact summary body
        alt Exactly one owned summary matches
            T->>G: Apply eligible approval and cleanup
        else Missing or changed summary
            T->>T: Stop and preserve previous review
        end
    end
```

Pending drafts are not counted as published findings on a later partial retry.
After a draft publish attempt fails or freshness changes, the transaction retains
every attempted note whose visibility is uncertain and attempts to delete only drafts whose
publication was never attempted. Setup-pending note replacement follows the
same old-state boundary: after its first old-note deletion attempt, later drift
or an unconfirmed delete retains the replacement and reports partial cleanup.

## Maintenance contract

Update this document in the same change whenever any of these boundaries changes:

- review preflight, immutable identity, target-protection, OCR preview, or child environment;
- result/manifest parsing, action receipt, receipt schema, cleanup, or DLP projection;
- diagnostic parsing or any console, result, receipt, summary, comment, or telemetry sink;
- posting transaction ordering, partial-publication behavior, or a later-action gate.

Before merging such a change, compare every diagram branch with the relevant runtime owner and
hostile regression, render or parse the Mermaid blocks, and reconcile
[configuration](configuration.md), [operations](operations.md),
[security](security.md), [review context](review-context.md), the
[test evidence matrix](engineering/test_evidence_matrix.md), and the architecture summary in
[toolkit strategy](engineering/toolkit_strategy.md). Do not add a second detailed flow elsewhere;
link to this document instead.
