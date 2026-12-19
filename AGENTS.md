# Agent Instructions

instruction_contract_version: 3

Use this file as the short repository map and route table for Open Code Review Toolkit maintenance. It points to canonical owners; it does not duplicate their rules.

## Repository Map

- `src/ocr_toolkit/` - runtime package and the `ocr-ci` command.
- `src/ocr_toolkit/local_arguments.py`, `local_cli.py`, `workspace_review.py` and `evidence/workspace*.py` - local sources, private snapshots and cleanup. `evidence/repository.py` owns isolated Git reads.
- `src/ocr_toolkit/review_analysis.py`, `analysis_advice.py` and `analysis_plan.py` - Analysis selection, admission and optional plan input.
- `src/ocr_toolkit/posting/analysis_job.py`, `analysis.py` and `analysis_report.py` - job proof, GitLab requests and delivery, and report layout.
- `src/ocr_toolkit/common/catalogs.py` - shared language resolution for reporting and telemetry catalogs.
- `src/ocr_toolkit/native_capabilities.py` - pure exact-version qualifications for OCR handoffs and API URL routing; preflight owns runtime acceptance separately.
- `src/ocr_toolkit/common/provider_http.py` - pure shared forge User-Agent policy; adapters select operator environment and own transport.
- `src/ocr_toolkit/context/dlp/` - shared DLP facade, admission and bounded text interpretation.
- `src/ocr_toolkit/evidence/ecosystems/dotnet/` - static declarations and shared input/fact construction bounds; no build or dependency resolution.
- `src/ocr_toolkit/dlp_audit/` - local-only private corpus diagnosis and replay.
- `src/ocr_toolkit/reporting/warnings.py` - pure shared warning text selection; artifact loaders and adapters preserve structured warning provenance separately.
- `src/ocr_toolkit/evidence/text_contracts.py` and `text_excerpts.py` - pure text bounds, LF-addressed facts and incremental excerpt retention.
- `src/ocr_toolkit/evidence/budgets.py` and `store/` - structural sizing, optional headroom, atomic bounded persistence and hostile readback.
- `src/ocr_toolkit/evidence/ecosystems/`, `collectors/` and `frameworks/` - pure source adapters, immutable Git orchestration and static framework plugins; .NET XML/JSON/linking lives under `ecosystems/dotnet/` and its framework provider under `frameworks/providers/`.
- `src/ocr_toolkit/evidence/container_paths.py` - shared container build-file recognition for categorization and image acquisition/parsing.
- `src/ocr_toolkit/evidence/source_reader.py` and `text_metadata.py` - shared immutable Git text sessions and whole-blob validation; `src/ocr_toolkit/diagrams/sources.py` projects optional diagram references.
- `src/ocr_toolkit/posting/source_suggestions.py` - bounded acquisition for already remapped GitLab suggestion ranges.
- `tests/` - regression, contract, and synthetic integration tests.
- `examples/gitlab/` - public synthetic GitLab CI examples.
- `docs/` - user, security, development, strategy, and release documentation.
- `.github/workflows/` - pinned CI, security, build, and release automation.
- `scripts/ocr_qualification/` - repository-only OCR contracts, controlled probes, asset verification and promotion; `scripts/ocr_compat.py` is its CLI.

## Sources Of Truth

- `PLANS.md` - active or blocked repository work and its release classification.
- `docs/engineering/toolkit_strategy.md` and `ROADMAP.md` - durable direction, evidence architecture, and outcome state.
- `docs/engineering/project_principles.md` - cross-cutting invariants; `docs/review-context.md` owns current context behavior and `docs/engineering/governed_federation_contracts.md` owns federation. The M5 foundation is archived in `docs/engineering/execution_history/review_context_design_checkpoint.md`.
- `docs/review-decision-flow.md` - canonical detailed Mermaid map for review, diagnostics, receipts, DLP, publication, and later-action decisions; keep it synchronized with runtime and public contracts.
- `docs/development.md` - implementation workflow, boundary checklists, local validation, and [OCR qualification maintenance](docs/development.md#maintaining-ocr-qualification).
- `docs/release.md` - release classification, authorization, publication, and archival lifecycle.
- `docs/codex/TASKS_BACKLOG.md` - inactive work with activation conditions.
- `docs/codex/AGENT_EXECUTION_PITFALLS.md` - incident catalogue for diagnosis, not an instruction source.
- `docs/configuration.md`, `docs/operations.md`, `docs/gitlab.md`, and `docs/security.md` - public product and operator contracts; `SECURITY.md` owns vulnerability reporting.
- `docs/engineering/execution_history/README.md` - archived release-plan index and historical receipts.

## Task Routes

Read the matching owners and run their applicable guards. The general repository route applies alongside a more specific route; a shared owner or unchanged-state guard needs only one current read or check.

<!-- ew:route id="gitlab-recipes" triggers="examples/gitlab/**|docs/gitlab.md|docs/configuration.md|src/ocr_toolkit/review_analysis.py|src/ocr_toolkit/review_progress.py" owners="docs/development.md|docs/gitlab.md|docs/configuration.md|examples/gitlab/README.md" guards="test:tests/test_environment_contract.py|test:tests/test_operations_docs.py|manual_review:compare serialized job, defaults and CLI options through review and publication" -->
| `gitlab-recipes` | CI settings, job examples or Analysis triggers | Development, GitLab, configuration and mode recipes | Parsed YAML, CLI options and same-job handoff |

<!-- ew:route id="evidence-packs" triggers="src/ocr_toolkit/evidence/ecosystems/**|src/ocr_toolkit/evidence/collectors/**|src/ocr_toolkit/evidence/frameworks/**|src/ocr_toolkit/evidence/categorize.py|src/ocr_toolkit/evidence/container_paths.py|ecosystem evidence" owners="docs/development.md|docs/review-context.md|docs/engineering/toolkit_strategy.md" guards="test:tests/test_evidence_collectors.py|test:tests/test_evidence_framework_plugins.py|manual_review:compare source grammar scoped completeness immutable provenance and generic MCP handoffs" -->
| `evidence-packs` | Ecosystem adapters, scoped facts and framework derivation | Development, context and strategy owners | Grammar, scope and real Git/store/MCP boundary evidence |

<!-- ew:route id="ocr-qualification" triggers="src/ocr_toolkit/native_capabilities.py|src/ocr_toolkit/_qualified_handoffs.json|src/ocr_toolkit/preflight.py|scripts/ocr_compat.py|scripts/ocr_compat_history.py|scripts/ocr_qualification/**|compatibility/**|.github/workflows/ocr-compatibility.yml|OCR qualification|new OCR releases|upstream OCR release intake" owners="docs/compatibility.md|docs/development.md" guards="manual_review:run native cases with OCR_GITLINK_QUALIFY_BINARY and report skips separately|manual_review:qualify read outcomes with OCR_READ_MISS_QUALIFY_BINARY|test:tests/test_native_read_misses.py|test:tests/test_ocr_compat.py|test:tests/test_ocr_qualification_boundaries.py|test:tests/test_ocr_qualification_recovery.py|test:tests/test_analysis_plan_wire.py|test:tests/test_installed_policy_e2e.py::test_installed_ocr_patch_floor|test:tests/test_ocr_qualification_selection.py|test:tests/test_native_capabilities.py|manual_review:compare adjacent upstream tags and integration paths with release notes toolkit consumers frozen readback live probes and immutable assets" -->
| `ocr-qualification` | OCR contracts, qualification and promotion | Compatibility policy and qualification maintenance | Contract tests and actual candidate boundary evidence |

<!-- ew:route id="repository-change" triggers="**" owners="docs/engineering/project_principles.md|docs/development.md" guards="manual_review:inspect the scoped final diff and applicable repository checks" -->
| `repository-change` | Every repository change | Project principles and development procedures | Scoped diff review and applicable checks |

<!-- ew:route id="planning" triggers="PLANS.md|docs/codex/TASKS_BACKLOG.md|plan closure|release classification" owners="docs/development.md|docs/release.md|skill://engineering-workflow/references/planning_and_backlog.md" guards="manual_review:reconcile the active plan classification status and exact resume point" -->
| `planning` | Active plan, backlog, classification, or closure | Development and release owners with installed planning reference | Plan and status reconciliation |

<!-- ew:route id="review-flow" triggers="docs/review-decision-flow.md|review execution|publication branch" owners="docs/review-decision-flow.md|docs/engineering/project_principles.md" guards="manual_review:compare changed execution branches with the decision flow" -->
| `review-flow` | Review execution or publication branch | Review decision flow and project principles | Branch and diagram comparison |

<!-- ew:route id="local-sources" triggers="src/ocr_toolkit/local_arguments.py|src/ocr_toolkit/local_cli.py|src/ocr_toolkit/workspace_review.py|src/ocr_toolkit/evidence/workspace*.py|src/ocr_toolkit/evidence/repository.py|src/ocr_toolkit/evidence/gitlink_projection.py|src/ocr_toolkit/evidence/analysis_view.py|src/ocr_toolkit/providers/local.py|workspace snapshot" owners="docs/local.md|docs/review-context.md|docs/security.md" guards="manual_review:run native cases with OCR_GITLINK_QUALIFY_BINARY and OCR_FEDERATION_QUALIFY_BINARY and report skips separately|test:tests/test_local_cli.py|test:tests/providers/test_local_artifact.py|test:tests/test_installed_policy_e2e.py::test_installed_local_sources_and_analysis|test:tests/test_workspace_capture.py|test:tests/test_workspace_review.py|test:tests/test_analysis_view.py|test:tests/test_gitlinks.py|test:tests/test_evidence_collectors.py|manual_review:compare captured contents isolated Git attributes alternate objects and cleanup against live checkout boundaries" -->
| `local-sources` | Local source selection and immutable Git views | Local, context and security contracts | Capture, isolation, provenance and cleanup |

<!-- ew:route id="analysis-execution" triggers="src/ocr_toolkit/common/git.py|src/ocr_toolkit/analysis_*.py|src/ocr_toolkit/review_analysis.py|src/ocr_toolkit/review_runner.py|src/ocr_toolkit/providers/plan_*.py|src/ocr_toolkit/configure.py|src/ocr_toolkit/reporting/analysis_failure.py|src/ocr_toolkit/ocr_result.py|src/ocr_toolkit/result_contract.py|Analysis execution" owners="docs/development.md|docs/local.md|docs/configuration.md|docs/security.md|docs/review-decision-flow.md" guards="manual_review:run native cases with OCR_GITLINK_QUALIFY_BINARY and OCR_FEDERATION_QUALIFY_BINARY and report skips separately|test:tests/test_analysis_source_proof.py|test:tests/test_analysis_redaction.py|test:tests/test_analysis_advice.py|test:tests/test_analysis_scenarios.py|test:tests/test_analysis_plan.py|test:tests/test_analysis_plan_relay.py|test:tests/test_analysis_plan_wire.py|test:tests/test_review_analysis.py|test:tests/test_installed_policy_e2e.py::test_installed_local_sources_and_analysis|test:tests/test_ocr_result_contract.py|manual_review:trace opt-in budget plan access and independent failure outcomes through admission and reporting" -->
| `analysis-execution` | Analysis selection, plan and native handoff | Local, configuration, security and decision flow | Budget, plan transport, admission and failures |

<!-- ew:route id="gitlab-analysis" triggers="src/ocr_toolkit/posting/analysis*.py|src/ocr_toolkit/posting/workflow.py|src/ocr_toolkit/review_receipt.py|src/ocr_toolkit/review_runner.py|src/ocr_toolkit/cli.py|examples/gitlab/**|docs/gitlab.md|GitLab Analysis" owners="docs/gitlab.md|docs/operations.md|docs/review-decision-flow.md|docs/engineering/review_signal_ownership.md" guards="manual_review:run native cases with OCR_GITLINK_QUALIFY_BINARY and report skips separately|test:tests/test_environment_contract.py|test:tests/test_analysis_label_probe.py|test:tests/test_installed_policy_e2e.py::test_installed_post_refuses_workspace_without_mr_access|test:tests/test_analysis_report.py|test:tests/test_posting_v11_flow.py|test:tests/test_installed_policy_e2e.py::test_installed_native_binary_gitlab|manual_review:follow both triggers through same-job proof reservation retry report readback and label conflict handling in both posting modes" -->
| `gitlab-analysis` | GitLab Analysis requests and reports | GitLab, operations, decision flow and signal ownership | Serialization, delivery, recovery and installed CLI |

<!-- ew:route id="telemetry-evidence" triggers="src/ocr_toolkit/telemetry/**|scripts/telemetry_demo.py|tests/providers/telemetry_demo_browser.cjs|tests/providers/installed_telemetry.py" owners="docs/development.md|docs/telemetry.md|docs/engineering/review_signal_ownership.md" guards="test:tests/test_telemetry_collection.py|test:tests/test_telemetry_metrics.py|test:tests/test_telemetry_observations.py|test:tests/test_telemetry_insights.py|test:tests/test_telemetry_dashboard.py|test:tests/test_telemetry_demo.py|test:tests/test_telemetry_operations.py|test:tests/test_telemetry_results.py|test:tests/test_telemetry_assessment.py|test:tests/test_installed_policy_e2e.py::test_installed_telemetry_cli|harness:tests/providers/telemetry_demo_browser.cjs" -->
| `telemetry-evidence` | Collection, refresh, samples, aggregates, demo and offline reports | Development, telemetry and signal ownership | Publication through to the displayed value and browser interactions |

<!-- ew:route id="publication-integrity" triggers="src/ocr_toolkit/context/dlp/**|src/ocr_toolkit/federation/admission.py|src/ocr_toolkit/posting/**|src/ocr_toolkit/telemetry/publications/**|src/ocr_toolkit/review_runner.py" owners="docs/development.md|docs/security.md|docs/operations.md|docs/engineering/governed_federation_contracts.md" guards="test:tests/federation/test_schema_publication.py|test:tests/test_posting_content.py|test:tests/test_posting_v11_flow.py|test:tests/test_telemetry_observations.py" -->
| `publication-integrity` | Text admission, posting, summary and historical note parsing | Development, security, operations and federation | Original and rendered text, prior notes, readback and cleanup |

<!-- ew:route id="review-transport" triggers="src/ocr_toolkit/common/diagnostics.py|src/ocr_toolkit/review_progress.py|src/ocr_toolkit/context/mcp.py|src/ocr_toolkit/evidence/mcp.py|src/ocr_toolkit/evidence/__main__.py|tests/providers/installed_local_review.py|src/ocr_toolkit/review_runner.py" owners="docs/development.md|docs/configuration.md|docs/review-context.md" guards="test:tests/test_review_progress.py|test:tests/test_context_mcp.py|test:tests/test_installed_policy_e2e.py::test_installed_wheel_and_sdist_expose_target_policy_through_real_mcp" -->
| `review-transport` | Runtime progress and evidence stdio | Development, configuration and review context | Live transport, failed observation and installed process boundaries |

<!-- ew:route id="actions-retention" triggers="scripts/actions_cleanup.py|.github/workflows/actions-storage.yml" owners="docs/development.md" guards="test:tests/test_actions_cleanup.py|test:tests/test_operations_docs.py::test_actions_storage_maintenance_preserves_completed_run_metadata" -->
| `actions-retention` | Actions storage policy and schedules | Development | Replay, interruption, scope and independent scheduling |

<!-- ew:route id="review-reporting" triggers="src/ocr_toolkit/cli.py|src/ocr_toolkit/review_runner.py|src/ocr_toolkit/local_reuse.py|src/ocr_toolkit/local_continuation.py|src/ocr_toolkit/local_incremental_state.py|src/ocr_toolkit/local_incremental.py|src/ocr_toolkit/reporting/**|src/ocr_toolkit/providers/local.py|src/ocr_toolkit/posting/**|src/ocr_toolkit/telemetry/**|local review reporting|GitLab summary format" owners="docs/local.md|docs/operations.md|docs/telemetry.md|docs/engineering/review_signal_ownership.md|docs/development.md" guards="test:tests/test_local_continuation.py|test:tests/test_posting_cross_push.py|test:tests/test_telemetry_publications.py|test:tests/test_local_incremental.py|test:tests/test_local_reuse.py|test:tests/test_posting_helpers.py|test:tests/test_gitlab_draft_delivery.py|test:tests/test_installed_policy_e2e.py::test_installed_telemetry_cli|manual_review:follow changed reporting signals from their producer to the rendered report and applicable readers; verify native local reuse with OCR_FEDERATION_QUALIFY_BINARY" -->
| `review-reporting` | Local results, GitLab summaries and offline telemetry | Local, operations, telemetry and signal ownership | Compare generated reports with downstream observations |

<!-- ew:route id="review-context" triggers="src/ocr_toolkit/context/**|docs/review-context.md|review context admission|context publication" owners="docs/review-context.md|docs/engineering/project_principles.md" guards="manual_review:compare context acquisition admission store and publication with the current contract|test:scripts/quality.sh check" -->
| `review-context` | Review-context admission or publication | Current bounded-context contract and project principles | Context lifecycle comparison and quality checks |

<!-- ew:route id="history-delivery" triggers="src/ocr_toolkit/common/redaction.py|src/ocr_toolkit/common/value_boundaries.py|src/ocr_toolkit/common/literal_context.py|src/ocr_toolkit/context/dlp/**|src/ocr_toolkit/dlp_audit/**|src/ocr_toolkit/local_incremental*.py|src/ocr_toolkit/local_reuse.py|src/ocr_toolkit/local_continuation.py|src/ocr_toolkit/review_runner.py|src/ocr_toolkit/posting/**|src/ocr_toolkit/reporting/**|src/ocr_toolkit/providers/local.py|src/ocr_toolkit/analysis_*.py" owners="docs/development.md|docs/engineering/review_signal_ownership.md|docs/engineering/dlp_causal_review.md|docs/local.md|docs/review-decision-flow.md" guards="manual_review:use OCR_FEDERATION_QUALIFY_BINARY for multi-run acceptance and account for skips separately|test:tests/test_dlp_historical_replay.py|test:tests/test_local_reuse.py|test:tests/test_local_incremental.py|test:tests/test_installed_policy_e2e.py::test_installed_filtered_history|test:tests/test_installed_policy_e2e.py::test_installed_ci_selectors_preserve_gitlab_findings_and_private_result|test:tests/providers/test_local_artifact.py|test:tests/reporting/test_report_catalogs.py" -->
| `history-delivery` | DLP, local history and publication or report changes | Development, signal ownership, causal review, local guidance and decision flow | Paired protections, actual next-run model inputs, installed delivery and localized reporting |

<!-- ew:route id="review-signals" triggers="src/ocr_toolkit/common/diagnostics.py|src/ocr_toolkit/tool_read_misses.py|src/ocr_toolkit/common/posting_timing.py|src/ocr_toolkit/posting/**|src/ocr_toolkit/ocr_result.py|src/ocr_toolkit/review_receipt.py|src/ocr_toolkit/review_runner.py|src/ocr_toolkit/telemetry/collection/timings.py" owners="docs/development.md|docs/operations.md|docs/engineering/review_signal_ownership.md" guards="manual_review:run OCR_READ_MISS_QUALIFY_BINARY and OCR_GITLINK_QUALIFY_BINARY cases separately from skipped tests|test:tests/test_native_read_misses.py|test:tests/test_posting_approval.py|test:tests/test_posting_timing.py|test:tests/test_installed_policy_e2e.py::test_installed_native_binary_gitlab|test:tests/test_telemetry_collection.py|test:tests/test_telemetry_publications.py" -->
| `review-signals` | Native read misses, signed decisions and posting measurements | Development, operations and signal ownership | Native classification, receipt consistency, approval, transcript parsing and collection |

<!-- ew:route id="store-readback" triggers="src/ocr_toolkit/context/store.py|src/ocr_toolkit/evidence/store/**" owners="docs/development.md|docs/review-context.md" guards="test:tests/test_context_store.py|test:tests/test_evidence_store.py|test:tests/test_evidence_mcp.py" -->
| `store-readback` | Immutable store loading and per-load context | Development and context | Secret policy refresh, bounded readback and MCP responses |

<!-- ew:route id="dlp" triggers="src/ocr_toolkit/context/dlp/**|src/ocr_toolkit/common/redaction.py|src/ocr_toolkit/common/value_boundaries.py|src/ocr_toolkit/common/literal_context.py|src/ocr_toolkit/dlp_audit/**|DLP interpretation|DLP corpus audit" owners="docs/security.md|docs/dlp-audit.md|docs/development.md|docs/engineering/project_principles.md" guards="manual_review:compare material representations source proof sink authority private replay and resource bounds|test:tests/test_dlp_historical_replay.py|test:tests/test_dlp_audit.py|test:tests/test_dlp_date_ranges.py|test:tests/test_dlp_publication_edges.py|test:scripts/quality.sh check|lint:scripts/gitleaks.sh" -->
| `dlp` | Shared DLP interpretation, redaction or local corpus audit | Security, audit and development contracts | Material/sink comparison, replay and bounded-work checks |

<!-- ew:route id="federation" triggers="src/ocr_toolkit/federation/**|docs/engineering/governed_federation_contracts.md|federation admission|external MCP gateway" owners="docs/engineering/governed_federation_contracts.md|docs/engineering/project_principles.md" guards="manual_review:compare registry admission gateway DLP and receipt changes with the federation contract|test:scripts/quality.sh check" -->
| `federation` | Governed external-tool admission or gateway | Federation contract and project principles | Gateway contract comparison and quality checks |

<!-- ew:route id="long-running-execution" triggers="long-running commands|builds|tests|local processes|polling|terminal sessions" owners="docs/engineering/project_principles.md|docs/development.md" guards="manual_review:verify process completion exit status bounded output and task-owned cleanup" -->
| `long-running-execution` | Long-running command, waiter, or process cleanup | Project principles and development procedures | Completion evidence and bounded output |

<!-- ew:route id="local-ocr-review" triggers="local OCR review|ocr-ci local|ocr-ci review --local|review artifacts" owners="docs/local.md|docs/development.md" guards="manual_review:verify selected auth mode qualified executable native model reachability supported local flags physical private paths terminal status report and admitted findings|manual_review:inspect failed auxiliary reads for material review gaps" -->
| `local-ocr-review` | Authorized real local OCR review | Local review and development procedures | Mode, binary, flags, private paths, result, findings and failed reads |

<!-- ew:route id="report-localization" triggers="src/ocr_toolkit/common/catalogs.py|src/ocr_toolkit/common/language.py|src/ocr_toolkit/local_arguments.py|src/ocr_toolkit/local_cli.py|src/ocr_toolkit/analysis_advice.py|src/ocr_toolkit/local_reuse.py|src/ocr_toolkit/local_continuation.py|src/ocr_toolkit/local_incremental.py|src/ocr_toolkit/review_runner.py|src/ocr_toolkit/reporting/**|src/ocr_toolkit/review_analysis.py|src/ocr_toolkit/providers/local.py|src/ocr_toolkit/posting/**|src/ocr_toolkit/telemetry/**|report localization" owners="docs/engineering/project_principles.md|docs/engineering/review_signal_ownership.md" guards="test:tests/reporting/test_report_catalogs.py|test:tests/test_telemetry_publications.py|test:tests/test_analysis_report.py|test:tests/test_telemetry_metrics.py::test_packaged_report_catalogs_translate_the_same_fields_and_templates|manual_review:compare installed localized reports with their source signals and historical readers" -->
| `report-localization` | Report text, templates and catalogs | [Report localization](docs/engineering/project_principles.md#report-localization) and signal ownership | Catalog parity, rendering and reader compatibility |

<!-- ew:route id="workflow-instructions" triggers="AGENTS.md|tests/test_instruction_routes.py|docs/engineering/project_principles.md|docs/codex/AGENT_EXECUTION_PITFALLS.md" owners="skill://engineering-workflow/references/instruction_lifecycle.md|docs/engineering/project_principles.md" guards="lint:instruction-contract|test:tests/test_instruction_routes.py|manual_review:compare route coverage with changed module responsibilities" -->
| `workflow-instructions` | Instruction owner, route, or incident change | Installed instruction lifecycle and project principles | `lint:instruction-contract` |

<!-- ew:route id="agent-configuration" triggers=".codex/config.toml|.codex/agents/**|docs/codex/ENGINEERING_WORKFLOW_STATE.yaml" owners="skill://engineering-workflow/references/agent_orchestration.md|skill://engineering-workflow/references/instruction_lifecycle.md" guards="lint:instruction-contract|manual_review:inspect agent configuration and instruction semantics against the installed owners" -->
| `agent-configuration` | Agent settings, role instructions, or workflow state | Installed agent orchestration and instruction lifecycle | Contract lint and semantic configuration review |

<!-- ew:route id="release-lifecycle" triggers="branch selection|issue assignment|milestone assignment|new release intake|docs/release.md|.github/workflows/release.yml|release-required change|release-deferred change|stable publication|release authorization|stable delivery|release closure|post-release dev alignment" owners="docs/release.md" guards="manual_review:match stable patch or explicit owner override to plan issue milestone and draft head before intake|release_gate:.github/workflows/release.yml|manual_review:reconcile current archive and external receipts" -->
| `release-lifecycle` | Branch and milestone selection, release authorization, stable delivery, or closure | [Release intake](docs/release.md#choose-a-release-branch-and-milestone) | Protected release gate, external receipt and [post-release dev alignment](docs/release.md#align-dev-after-publication) before new intake |

<!-- ew:route id="development-validation" triggers="docs/development.md|status-bearing documents|parser changes|provider changes|subprocess changes" owners="docs/development.md" guards="manual_review:compare status documents with current implementation|manual_review:map changed producer-consumer handoffs and failure cleanup|test:scripts/quality.sh check" -->
| `development-validation` | Status or changed-boundary validation | Development guide | Status and handoff review; Python quality matrix |

<!-- ew:route id="quality-gates" triggers="scripts/quality.sh|.github/workflows/ci.yml|coverage floor" owners="docs/development.md" guards="test:tests/test_quality_script.py|manual_review:compare local and hosted gate inventories and failure exit behavior" -->
| `quality-gates` | Local and hosted validation ownership or floors | Development validation procedures | Focused wrapper contracts before the full gate |

<!-- ew:route id="dependency-audit" triggers="pre-push|pyproject.toml|uv.lock|.github/workflows/security.yml|scripts/dependency-audit.sh" owners="docs/development.md" guards="test:scripts/dependency-audit.sh" -->
| `dependency-audit` | Every push and dependency or audit-workflow change | Development guide | Shared local and hosted dependency audit |

<!-- ew:route id="trust-boundary" triggers="src/ocr_toolkit/**|tests/**|public fixtures|release artifacts" owners="docs/engineering/project_principles.md" guards="test:scripts/quality.sh check|lint:scripts/gitleaks.sh|manual_review:verify clean built artifacts and real external boundary evidence" -->
| `trust-boundary` | Runtime, test, or public-source trust boundary | Project principles | Behavioral tests, secret scan, and installed integration review |
