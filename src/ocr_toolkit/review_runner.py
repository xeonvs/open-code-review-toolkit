"""Run Open Code Review with private artifacts and safe CI diagnostics."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import asdict, dataclass, replace
from dataclasses import field as dataclass_field
from io import BufferedWriter
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ocr_toolkit import (
    analysis_advice,
    configure,
    gitlab_history,
    local_chatgpt,
    local_continuation,
    local_registration,
    local_reuse_session,
    mcp_config,
    preflight,
    review_analysis,
    workspace_review,
)
from ocr_toolkit.analysis_plan import AnalysisPlan, capture_plan
from ocr_toolkit.analysis_source_proof import independent_tokens
from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.common.git import local_analysis_environment
from ocr_toolkit.common.redaction import redact_sensitive
from ocr_toolkit.common.review_spend import format_review_spend
from ocr_toolkit.config_writer import (
    OCRConfigError,
    read_ocr_config,
    update_ocr_config,
    write_ocr_config,
)
from ocr_toolkit.context.broker import (
    ContextOrigin,
    prepare_discussion_records,
    prepare_remediation_records,
)
from ocr_toolkit.context.ci_outcomes import prepare_ci_outcome_records
from ocr_toolkit.context.code_text import CodeTextContext, TextSink
from ocr_toolkit.context.contracts import (
    CI_OUTCOME_MODEL_FIELD,
    ContextContractError,
    ContextPolicy,
    TextBudgets,
)
from ocr_toolkit.context.dlp import (
    FORBIDDEN_SOURCE_CLASSES,
    ForbiddenMatcher,
    ForbiddenValue,
    check_text,
    dlp_mode,
    resolve_dlp_enabled,
)
from ocr_toolkit.context.dlp.decoding import RepresentationLimit
from ocr_toolkit.context.dlp.result_prose import (
    apply_prepared,
    bounded_prose_text,
    is_prose_path,
    prepared_copy,
    prose_slots,
)
from ocr_toolkit.context.policy import load_protected_policy
from ocr_toolkit.context.store import (
    ContextRecord,
    ContextStore,
    ContextStoreError,
    PendingContextRecord,
)
from ocr_toolkit.darwin_launch import DarwinOCR
from ocr_toolkit.diagrams.contracts import (
    DiagramError,
    DiagramMode,
    DiagramResult,
    diagram_requested,
    parse_diagram_mode,
)
from ocr_toolkit.diagrams.lifecycle import DiagramExecution, diagram_warning
from ocr_toolkit.diagrams.mcp import DIAGRAM_TOOL_NAME
from ocr_toolkit.diagrams.persistence import diagram_payload
from ocr_toolkit.diagrams.sources import DiagramSourceReader
from ocr_toolkit.evidence.actions import (
    PROBE_DIRECTORY_ENV,
    measured_tool_reply_bytes,
    read_execution_receipt,
    read_receipt_snapshot,
)
from ocr_toolkit.evidence.analysis_view import prepare_analysis_view
from ocr_toolkit.evidence.artifacts import (
    LEGACY_ARTIFACT_DIRECTORY,
    EvidenceArtifacts,
    ReviewRunBusy,
    locked_review_run,
    prepare_artifact_directory,
    remove_private_artifact,
    repository_artifacts,
    write_private_bytes,
    write_private_text,
)
from ocr_toolkit.evidence.budgets import MAX_CHANGED_PATHS, EvidenceBudgetExceeded
from ocr_toolkit.evidence.collect import collect_repository_evidence
from ocr_toolkit.evidence.gitlink_projection import (
    GitignoreOmissions,
    GitlinkProjection,
    GitProjectionConfigError,
    GitProjectionLimitError,
    PreviewExclusion,
    RawDiffEntry,
    ReviewSelection,
    gitlink_selection_proof,
    make_gitlink_projection,
    qualify_review_preview,
    review_manifest_omissions,
    review_selection_proof,
    verify_gitlink_projection,
)
from ocr_toolkit.evidence.gitlinks import (
    GitlinkInputPlan,
    changed_gitlinks,
    plan_gitlink_input,
    plan_review_input,
)
from ocr_toolkit.evidence.invocation import collect_invocation_evidence
from ocr_toolkit.evidence.mcp import (
    COVERAGE_TOOL_NAME,
    SEARCH_TOOL_NAME,
    TOOL_NAME,
    call_tool,
    evidence_summary,
)
from ocr_toolkit.evidence.opaque_code import (
    OpaqueCodeProof,
    SyntaxCache,
    code_source_request,
    prove_opaque_code,
)
from ocr_toolkit.evidence.project import render_bootstrap
from ocr_toolkit.evidence.repository import (
    GitRepositoryReader,
    RepositoryEvidenceError,
    RepositoryReadBudget,
    ShallowAncestryUnavailable,
    normalize_repo_path,
)
from ocr_toolkit.evidence.review_context import (
    MergeRequestContext,
    ReviewContextModeError,
    merge_request_context_record,
    parse_review_context_mode,
)
from ocr_toolkit.evidence.review_range import resolve_review_range
from ocr_toolkit.evidence.source_reader import SourceReadSession
from ocr_toolkit.evidence.startup import StartupError, verify_startup
from ocr_toolkit.evidence.store import EvidenceStore, EvidenceStoreError
from ocr_toolkit.evidence.workspace import WorkspaceRange
from ocr_toolkit.federation import start_gateway
from ocr_toolkit.federation.contracts import RUN_SECONDS as FEDERATION_RUN_SECONDS
from ocr_toolkit.federation.contracts import Registry
from ocr_toolkit.local_reuse_state import CACHE_NAME as REUSE_CACHE_NAME
from ocr_toolkit.local_reuse_state import DependencyReason, ReuseError
from ocr_toolkit.native_capabilities import (
    qualified_local_review_assets,
    require_native_inference_url,
    supports_native_capability,
    verified_executables,
)
from ocr_toolkit.ocr_result import (
    MAX_TOOLKIT_MCP_USAGE_COUNT,
    PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION,
    PUBLIC_FINDING_FIELDS,
    PUBLIC_REVIEW_TOOL_CALL_NAMES,
    TOOLKIT_ADVISORY_KEY,
    TOOLKIT_GITLINK_SELECTION_KEY,
    TOOLKIT_PRIVATE_DIAGNOSTIC_KEY,
    TOOLKIT_RESULT_KEY,
    TOOLKIT_RESULT_SCHEMA_VERSION,
    TOOLKIT_REVIEW_SELECTION_KEY,
    WORKSPACE_RESULT_KEY,
    OcrResultMalformed,
    OcrResultMissing,
    OcrResultTooLarge,
    OcrToolkitAdvisory,
    ResultReplacement,
    background_recommended_advisory,
    inspect_ocr_result,
    load_ocr_result,
    max_result_bytes,
    toolkit_advisory_payload,
    transform_ocr_result,
)
from ocr_toolkit.posting import analysis_job
from ocr_toolkit.posting.analysis import Unconfirmed
from ocr_toolkit.posting.comments import compact_text
from ocr_toolkit.posting.freshness import poll_review
from ocr_toolkit.posting.result import ocr_warning_text
from ocr_toolkit.pre_execution import (
    BACKGROUND_CHARACTER_LIMIT_REASON,
    BACKGROUND_FILE_SIZE_LIMIT_REASON,
    EVIDENCE_BUDGET_EXCEEDED,
    EVIDENCE_BUDGET_STATUS_SCHEMA,
    GITLAB_MERGE_REQUEST_TERMINAL,
    GITLINK_NO_REVIEWABLE_FILES,
    GITLINK_PROJECTION_UNQUALIFIED,
    GITLINK_STATUS_SCHEMA,
    OCR_PREVIEW_STAGE,
    PROTECTED_POLICY_RULE_PATH_PENDING,
    PROTECTED_RULE_PATH_MISSING,
    PROTECTED_TARGET_RULE_PATH_PENDING,
    REVIEW_IDENTITY_UNAVAILABLE,
    REVIEWED_REVISION_NO_LONGER_CURRENT,
    RULE_MISSING_STATUS_SCHEMA,
    STATUS_SCHEMA,
    UNCLASSIFIED_PREVIEW_DIAGNOSTICS,
    PreExecutionStatus,
    PreExecutionStatusError,
    write_pre_execution_status,
)
from ocr_toolkit.provider_config import (
    REASONING_EFFORTS,
    ProviderConfigError,
    provider_config_from_environment,
)
from ocr_toolkit.provider_failure import (
    CLOSED_PROVIDER_FAILURE_SCHEMA,
    ProviderFailureDetail,
    ProviderFailureProjection,
    ProviderFailureReason,
    provider_failure_projection,
    render_provider_diagnostics,
)
from ocr_toolkit.providers.gitlab import (
    GitLabMergeRequestStale,
    GitLabMergeRequestTerminal,
    GitLabProviderError,
    acquire_review_snapshot,
    invocation_identifiers,
    is_merge_request_environment,
)
from ocr_toolkit.providers.gitlab_ci import acquire_gitlab_ci_outcomes
from ocr_toolkit.providers.gitlab_discussions import acquire_gitlab_context
from ocr_toolkit.providers.local import (
    FreshLocalOutputs,
    append_history_outcome,
    local_report_parts,
    prepare_local_report_path,
    publish_local_report,
    publish_private_text,
    write_local_report,
)
from ocr_toolkit.providers.local_config import validate_local_context
from ocr_toolkit.providers.plan_relay import plan_relay
from ocr_toolkit.providers.plan_requests import supports_plan
from ocr_toolkit.reporting.analysis_failure import (
    AnalysisFailure,
    DispatchStop,
    PrimaryFailure,
    primary_failure,
)
from ocr_toolkit.reporting.federation import reconcile as reconcile_federation
from ocr_toolkit.reporting.metadata import format_token_usage_summary
from ocr_toolkit.reporting.model import (
    ExecutionFacts,
    FailureStage,
    ReviewReport,
    failed_report,
    report_from_result,
)
from ocr_toolkit.reporting.preview import Preview
from ocr_toolkit.reporting.result import project_failed_coverage
from ocr_toolkit.reporting.reuse import PENDING_SAVE, ReuseReport
from ocr_toolkit.reporting.reuse import RESULT_KEY as REUSE_RESULT_KEY
from ocr_toolkit.reporting.reuse_decision import ReuseRefused
from ocr_toolkit.repository_coverage import RepositoryCoverage, coverage_from_projection
from ocr_toolkit.result_contract import (
    OcrResultContractError,
    ReviewOutcome,
    has_refiled_comment,
    parse_result_outcome,
)
from ocr_toolkit.result_diagnostics import (
    ResultDiagnostic,
    evidence_rejection_cause,
    evidence_start_cause,
    evidence_warnings,
    result_diagnostic,
)
from ocr_toolkit.result_usage import (
    normalize_token_usage,
    reported_token_total,
    token_usage_mapping,
)
from ocr_toolkit.review_controls import (
    REVIEW_LIMIT_OPTIONS,
    ReviewLimits,
    resolve_review_limits,
)
from ocr_toolkit.review_coverage import ReviewCoverageError, coverage_from_selection
from ocr_toolkit.review_debug import DebugBundle, DebugStatus
from ocr_toolkit.review_identity import validate_detached_merge_request_pipeline
from ocr_toolkit.review_limits import MAX_PREVIEW_BYTES
from ocr_toolkit.review_model import admitted_model
from ocr_toolkit.review_progress import (
    FileProgress,
    NativeProgress,
    ReviewProgress,
    progress_enabled,
)
from ocr_toolkit.review_range import ReviewRange, admit_native_range, range_payload
from ocr_toolkit.review_receipt import (
    receipt_review_identity,
    toolkit_receipt_is_valid,
    verified_evidence_actions,
)
from ocr_toolkit.review_runtime import runtime_observation
from ocr_toolkit.review_signals import (
    ReviewRunnerError as ReviewRunnerError,
)
from ocr_toolkit.review_signals import (
    _block_termination_signals,
    _install_termination_handlers,
    _restore_signal_mask,
    _restore_termination_handlers,
)
from ocr_toolkit.review_supervision import ReviewStopped, run_supervised_review
from ocr_toolkit.review_trace import NativeTraceSource
from ocr_toolkit.tool_read_misses import ReadMissKind, classify_read_miss

STDERR_PROBE_BYTES = 64 * 1024
BACKGROUND_PREVIEW_STDERR_BYTES = 64 * 1024
GITLAB_HISTORY_PREVIEW_TIMEOUT = 10.0
DEFAULT_DIAGNOSTIC_CHARS = 4_000
DLP_REASONS = ("forbidden", "invalid_text", "laundering", "limit", "pii", "secret")
BACKGROUND_SOFT_WARNING_RE = re.compile(
    r"\[ocr\] --background-file content is ([0-9]{1,12}) characters, exceeding the "
    r"recommended ([0-9]{1,12}) \(continuing but review quality might be impacted\)\n?\Z"
)
MAX_TOOLS_NORMALIZATION_RE = re.compile(
    r"\[ocr\] --max-tools ([0-9]{1,12}) is below minimum ([0-9]{1,12}), "
    r"using ([0-9]{1,12})\n?\Z"
)
BACKGROUND_HARD_CHARACTER_RE = re.compile(
    r"Error: background content is ([0-9]{1,12}) characters, exceeding the hard limit of "
    r"([0-9]{1,12}) \(aborting\)\n?\Z"
)
BACKGROUND_HARD_FILE_RE = re.compile(
    r'Error: background file "[^"\r\n]+" is ([0-9]{1,12}) bytes, exceeding the maximum '
    r"of ([0-9]{1,12}) bytes; please provide a smaller file\n?\Z"
)

PROVIDER_PRIVATE_RESULT_KEYS = frozenset(
    {
        "encrypted_content",
        "native_payload",
        "reasoning_content",
        "redacted_thinking",
        "thinking",
        "tool_choice",
    }
)
OCR_RAW_LOGGING_ENV = "OCR_RAW_LOGGING"
MAX_TOOL_FAILURE_DETAILS_LOGGED = 20
MAX_TOOL_FAILURE_NAME_CHARS = 256
MAX_TOOL_FAILURE_PATH_CHARS = 4_096
MAX_TOOL_FAILURE_ERROR_CHARS = 32_768
MAX_TOOL_FAILURE_ARGUMENT_CHARS = 32_768
MAX_TOOL_FAILURE_ARGUMENT_BYTES = 131_072
MAX_TOOL_FAILURE_LOG_FIELD_CHARS = 500
FEDERATED_GROUP_REUSE_REASON = (
    "Reuse is unavailable while governed external MCP tools are configured."
)


class RetryTargetReview(ReviewRunnerError):
    """Only the target head moved before any one-shot reservation."""


def freshness_interval() -> int:
    raw = os.environ.get("OCR_REVIEW_FRESHNESS_SECONDS", "").strip() or "60"
    if not re.fullmatch(r"[0-9]{1,5}", raw) or int(raw) > 86400:
        raise ReviewRunnerError("OCR_REVIEW_FRESHNESS_SECONDS must be an integer from 0 to 86400")
    return int(raw)


class ReviewRunnerNoHandoff(ReviewRunnerError):
    """Review setup stopped before this run could invalidate prior handoff state."""


class ReviewRunnerBusy(ReviewRunnerNoHandoff):
    """Another review owns this checkout's fixed private review artifacts."""


class UnexpectedResultContract(ReviewRunnerError):
    """A review-work result omitted required aggregate telemetry."""

    reason = "unexpected-result-contract"
    detail = "missing-tool-calls"

    def __init__(self) -> None:
        super().__init__(
            "OCR result has an unexpected result contract "
            "(reason=unexpected-result-contract; detail=missing-tool-calls). "
            "Result not accepted for publication or automatic approval."
        )


class ReviewRejected(ReviewRunnerError):
    """Carry closed admission facts without guessing the execution cause."""

    def __init__(self, reason: str, outcome: ReviewOutcome, calls: int | None) -> None:
        self.reason = reason
        self.calls = calls
        self.outcome = outcome
        reported = "unavailable" if calls is None else str(calls)
        detail = (
            "required evidence use was not confirmed by OCR result telemetry"
            if reason == "evidence-use-unconfirmed"
            else "mandatory evidence summary action attribution was not confirmed"
            if outcome.requires_evidence_mcp
            else "evidence action attribution was not confirmed"
        )
        super().__init__(
            f"{detail} (reported calls: {reported}; reason={reason}). "
            "Result not accepted for publication or automatic approval."
        )

    def diagnostic(self) -> str:
        """Render only parser-validated outcome and coverage counters."""
        coverage = self.outcome.coverage_summary
        return f"Review rejected: {self} outcome={self.outcome.kind}" + (
            f"; {coverage}" if coverage else ""
        )


@dataclass(frozen=True, slots=True)
class ToolFailureDetail:
    """Carry one validated OCR diagnostic before bounded CI rendering."""

    number: int
    tool: str
    path: str | None
    error: str


@dataclass(frozen=True, slots=True)
class ToolFailureTelemetry:
    """Separate additive OCR diagnostics from the authoritative review result."""

    present: bool
    valid: bool
    failed: int | None
    by_tool: dict[str, int]
    details: tuple[ToolFailureDetail, ...]
    missing_file: int = 0
    past_end: int = 0

    @property
    def read_misses(self) -> int:
        return self.missing_file + self.past_end


def _ocr_child_environment(projected: dict[str, str] | None = None) -> dict[str, str]:
    """Keep configured OCR inputs while disabling unowned raw provider capture."""

    environment = dict(os.environ if projected is None else projected)
    environment.pop(OCR_RAW_LOGGING_ENV, None)
    environment.pop(PROBE_DIRECTORY_ENV, None)
    environment.pop("OCR_REVIEW_PROGRESS", None)
    for name in (*review_analysis.ENVIRONMENT_OPTIONS, *REVIEW_LIMIT_OPTIONS.values()):
        environment.pop(name, None)
    return environment


@dataclass(frozen=True, slots=True)
class BackgroundQualification:
    """Carry closed toolkit-authored projections of installed OCR diagnostics."""

    advisory: OcrToolkitAdvisory | None = None
    operator_notices: tuple[str, ...] = ()
    selected_diff: tuple[RawDiffEntry, ...] = ()
    excluded_diff: tuple[PreviewExclusion, ...] = ()
    preview_stdout: bytes = b""
    omission_asset: tuple[int, str] | None = None
    supplemented_background: Path | None = None


class BackgroundQualificationRejected(ReviewRunnerError):
    """Carry only a closed installed-OCR background rejection."""

    def __init__(self, *, reason: str, actual: int, limit: int, unit: str) -> None:
        super().__init__("installed OCR rejected the review background before model execution")
        self.reason = reason
        self.actual = actual
        self.limit = limit
        self.unit = unit


class BackgroundPreviewUnclassified(ReviewRunnerError):
    """One bounded, unqualified pre-model preview diagnostic outcome."""

    def __init__(self, diagnostic_count: int) -> None:
        super().__init__("OCR background preview diagnostics could not be qualified")
        self.diagnostic_count = max(1, min(diagnostic_count, 1024))


@dataclass(frozen=True, slots=True)
class ReviewRefs:
    """Name the immutable base and head refs represented by one OCR review."""

    base: str
    head: str


@dataclass(slots=True)
class ReviewRunState:
    """Track the actual execution owner reached and its admitted report."""

    local: bool = False
    preview_only: bool = False
    preview_result: Preview | None = None
    workspace: WorkspaceRange | None = None
    plan: AnalysisPlan | None = None
    plan_version: str = ""
    plan_delivered: bool = False
    plan_relay_failure: bool | None = False
    plan_projection: GitlinkProjection | None = None
    plan_selection: ReviewSelection | None = None
    advice: analysis_advice.Decision | None = None
    advised_refs: ReviewRefs | None = None
    advised_input: GitlinkInputPlan | None = None
    stage: FailureStage = "configuration"
    reviewed_sha: str = ""
    report: ReviewReport | None = None
    debug: DebugBundle | None = None
    progress: ReviewProgress | None = None
    repository_coverage: RepositoryCoverage | None = None
    gitlink_unqualified: bool = False
    linked_isolation: bool = False
    diagram_mode: DiagramMode = "on"
    analysis: review_analysis.AnalysisOptions = dataclass_field(
        default_factory=review_analysis.AnalysisOptions
    )
    label_job: analysis_job.LabelJob | None = None
    label_plan: str | None = None
    result_admitted: bool = False
    stopped: str | None = None
    provider_failure: ProviderFailureReason | None = None
    analysis_failure: AnalysisFailure | None = None
    limits: ReviewLimits = dataclass_field(default_factory=ReviewLimits)
    primary_budget: str | None = None
    rate_limited: bool = False
    continue_local: bool = False
    obsolete_checkpoint: local_continuation.Continuation | None = None
    continuation: local_continuation.Continuation | None = None
    # Public local --reuse enables both group proofs and file history.
    # Native qualification can exercise group proofs in isolation.
    group_reuse: bool = False
    reuse: bool = False
    gitlab_reuse: bool = False
    history: gitlab_history.History | None = None
    history_unavailable: gitlab_history.FullReason = gitlab_history.FullReason.PROFILE
    reuse_session: local_reuse_session.ReuseSession | None = None
    history_save: str = "not_saved"
    history_binding: tuple[Path | None, object] | None = dataclass_field(default=None, repr=False)
    registration: local_registration.Registration | None = dataclass_field(default=None, repr=False)
    native_root: Path | None = None
    darwin_ocr: DarwinOCR | None = None

    def bind_history(self, native_store: Path | None) -> object:
        """Bind all local history consumers to one registration without reading credentials."""

        scope = (
            self.registration.identifier
            if self.registration is not None
            else local_continuation.operator_auth_scope(native_store)
        )
        binding = (native_store, scope)
        if self.history_binding is not None and self.history_binding != binding:
            raise local_continuation.ContinuationError("registration changed during preparation")
        self.history_binding = binding
        return binding[1]

    def enter(self, stage: FailureStage, *, native: NativeProgress | None = None) -> None:
        """Enter a real execution phase and notify the optional progress observer."""

        self.stage = stage
        if self.debug is not None:
            self.debug.checkpoint(stage)
        if self.progress is not None:
            self.progress.phase(stage, native=native)

    def observe(
        self, stage: FailureStage, status: DebugStatus, *, facts: dict[str, object] | None = None
    ) -> None:
        """Record a result only when the production owner reaches that branch."""

        if self.debug is not None:
            self.debug.phase(stage, status, facts=facts)

    def admit_report(self, report: ReviewReport) -> None:
        """Accept only the finalizer's result after its atomic safe replacement."""

        self.report = report
        if self.debug is not None:
            outcome = report.outcome
            review: dict[str, object] = {"status": outcome.status}
            if outcome.manifest_present:
                review.update(
                    selected=outcome.selected_count,
                    completed=outcome.completed_count,
                    reused=outcome.reused_count,
                    failed=outcome.failed_count,
                    excluded=outcome.excluded_count,
                    waived=outcome.waived_count,
                )
            self.debug.case["review"] = review


@dataclass(frozen=True, slots=True)
class ReviewIdentity:
    """Bind immutable review/provider identities to context selection."""

    source_sha: str
    policy_sha: str
    mr_author_id: int | None
    context_mode: str
    context: MergeRequestContext | None
    target_sha: str
    target_protection: str
    project_id: str | None = None
    merge_request_iid: str | None = None
    diff_base_sha: str | None = None
    diff_start_sha: str | None = None
    diff_head_sha: str | None = None
    diff_version_id: int | None = None
    target_branch: str | None = None
    policy_project_id: str | None = None
    policy_branch: str | None = None
    policy_protection: str | None = None
    protection_mode: str | None = None
    ci_job_id: str | None = None
    repository_rule: str | None = dataclass_field(default=None, repr=False)

    @property
    def context_state(self) -> str:
        if self.context_mode == "off":
            return "disabled"
        return self.context.state if self.context is not None else "degraded"

    @property
    def has_protected_policy(self) -> bool:
        return self.policy_protection == "protected" or (
            self.policy_protection is None and self.target_protection == "protected"
        )

    @property
    def limited_unprotected(self) -> bool:
        return self.target_protection == "unprotected" and not self.has_protected_policy


def _status_review(identity: ReviewIdentity) -> dict[str, object] | None:
    """Carry the exact authenticated current tuple for a possible GitLab note."""

    if identity.mr_author_id is None:
        return None
    return {
        "source_sha": identity.source_sha,
        "diff_base_sha": identity.diff_base_sha,
        "diff_start_sha": identity.diff_start_sha,
        "diff_head_sha": identity.diff_head_sha,
        "diff_version_id": identity.diff_version_id,
        "project_id": identity.project_id,
        "merge_request_iid": identity.merge_request_iid,
        "target_branch": identity.target_branch,
        "target_sha": identity.target_sha,
        "target_protection": identity.target_protection,
        "policy_project_id": identity.policy_project_id,
        "policy_branch": identity.policy_branch,
        "policy_sha": identity.policy_sha,
        "policy_protection": identity.policy_protection,
        "protection_mode": identity.protection_mode,
        "mr_author_id": identity.mr_author_id,
        **({"ci_job_id": identity.ci_job_id} if identity.ci_job_id is not None else {}),
    }


@dataclass(frozen=True, slots=True)
class EnrichmentReceipt:
    """Carry closed context facts after acquisition and cleanup."""

    policy_digest: str
    completeness: dict[str, str]
    degradation_counts: dict[str, int]
    required_degraded: bool
    mutable_admitted: bool
    forbidden_publication: tuple[str, ...]
    bootstrap_hints: dict[str, int]
    forbidden_sources: tuple[ForbiddenValue, ...] = ()
    legacy_policy: bool = False
    # In-memory comparison inputs only. Never copy raw threads to the receipt.
    history_threads: tuple[object, ...] | None = dataclass_field(
        default=None, repr=False, compare=False
    )
    history_bot_id: int | None = dataclass_field(default=None, repr=False, compare=False)
    history_omitted: int | None = dataclass_field(default=None, repr=False, compare=False)
    history_run_id: str | None = dataclass_field(default=None, repr=False, compare=False)
    history_policy: ContextPolicy | None = dataclass_field(default=None, repr=False, compare=False)
    history_checks: tuple[str, ...] = dataclass_field(default=(), repr=False, compare=False)


def _write_isolated_runtime_config(
    *, debug: DebugBundle | None = None, local: bool = False, qualified_version: str | None = None
) -> str | None:
    """Rebuild validated settings and return this execution's configured model."""

    updates = configure.build_config_updates(**({"local": True} if local else {}))
    url = updates.get("llm.url")
    if isinstance(url, str) and urlsplit(url).query:
        try:
            version = qualified_version or preflight.validate_ocr_binary(
                executable=_resolve_ocr_binary(), announce=False
            )
            require_native_inference_url(version, url)
        except (preflight.PreflightError, ValueError) as exc:
            raise ReviewRunnerError(str(exc)) from exc
    update_ocr_config(updates)
    native = updates.get("providers.chatgpt")
    native = native if isinstance(native, dict) else None
    model = native.get("model", "") if native is not None else updates.get("llm.model")
    if debug is not None:
        protocol = "openai-responses" if native is not None else updates["llm.protocol"]
        body = native.get("extra_body") if native is not None else updates.get("llm.extra_body")
        reasoning = body.get("reasoning") if isinstance(body, dict) else None
        effort = (
            reasoning.get("effort")
            if protocol == "openai-responses" and isinstance(reasoning, dict)
            else body.get("reasoning_effort")
            if protocol == "openai" and isinstance(body, dict)
            else None
        )
        debug.phase(
            "configuration",
            "passed",
            facts={
                "provider": "local",
                "context_mode": "off",
                "output_format": "json",
                "audience": "agent",
                "llm_protocol": protocol,
                "review_effort": updates["effort"],
                "language": updates["language"],
                "llm_model_sha256": hashlib.sha256((model or "").encode("utf-8")).hexdigest(),
                "extra_body_present": body is not None,
                "extra_headers_present": "llm.extra_headers" in updates,
                "telemetry_enabled": updates["telemetry.enabled"],
                "content_logging": updates["telemetry.content_logging"],
                **(
                    {"reasoning_effort": effort}
                    if isinstance(effort, str) and effort in REASONING_EFFORTS
                    else {}
                ),
            },
        )

    return model if isinstance(model, str) else None


def _verify_evidence_mcp(store: EvidenceStore) -> None:
    """Exercise summary, paginated list, and stable-ID get before starting OCR."""

    summary = call_tool(store, {"action": "summary"})
    if summary.get("isError") is True:
        raise ReviewRunnerError("OCR evidence MCP summary self-query failed")
    listed = call_tool(store, {"action": "list", "ref": "head", "page_size": 1})
    if listed.get("isError") is True:
        raise ReviewRunnerError("OCR evidence MCP list self-query failed")
    content = listed.get("content")
    if not isinstance(content, list) or not content or not isinstance(content[0], dict):
        raise ReviewRunnerError("OCR evidence MCP list self-query returned an invalid envelope")
    text = content[0].get("text")
    if not isinstance(text, str):
        raise ReviewRunnerError("OCR evidence MCP list self-query returned invalid text")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ReviewRunnerError("OCR evidence MCP list self-query returned invalid JSON") from exc
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise ReviewRunnerError("OCR evidence MCP list self-query returned invalid records")
    if records:
        record_id = records[0].get("id") if isinstance(records[0], dict) else None
        fetched = call_tool(store, {"action": "get", "id": record_id})
        if fetched.get("isError") is True:
            raise ReviewRunnerError("OCR evidence MCP get self-query failed")


def _review_receipt(
    payload: dict[str, object],
    composition: mcp_config.MCPComposition,
    identity: ReviewIdentity,
    enrichment: EnrichmentReceipt | None = None,
    evidence_action_counts: dict[str, dict[str, int]] | None = None,
    *,
    dlp_enabled: bool = True,
    review_range: ReviewRange | None = None,
    diagram: DiagramResult | None = None,
    failure_telemetry: ToolFailureTelemetry | None = None,
) -> dict[str, object]:
    """Return a closed privacy-safe receipt tied to review-time facts."""

    try:
        outcome = parse_result_outcome(payload)
    except OcrResultContractError as exc:
        raise ReviewRunnerError(f"OCR result has an unsupported outcome contract: {exc}") from exc

    tool_calls = payload.get("tool_calls")
    if tool_calls is None and "tool_calls" in payload:
        raise ReviewRunnerError("OCR result has malformed MCP usage telemetry")
    if tool_calls is None and outcome.requires_evidence_mcp:
        raise UnexpectedResultContract()
    by_tool = tool_calls.get("by_tool") if isinstance(tool_calls, dict) else None
    total_calls = tool_calls.get("total") if isinstance(tool_calls, dict) else None
    if tool_calls is None and outcome.kind == "failed":
        by_tool = {}
        total_calls = 0
    elif not isinstance(tool_calls, dict) or not isinstance(by_tool, dict):
        raise ReviewRunnerError("OCR result has inconsistent aggregate MCP usage")
    if failure_telemetry is None:
        failure_telemetry = _tool_failure_telemetry(tool_calls)
    if outcome.kind == "skipped":
        legacy_message_invalid = (
            not outcome.manifest_present and payload.get("message") != "No supported files changed."
        )
        if (
            legacy_message_invalid
            or payload.get("comments") != []
            or not isinstance(tool_calls, dict)
            or tool_calls.get("total") != 0
            or by_tool != {}
        ):
            raise ReviewRunnerError(
                "OCR skipped result does not match the pinned no-supported-files contract"
            )

    owners = {
        tool: capability.server
        for capability in composition.capabilities
        for tool in capability.tools
    }
    usage: dict[str, int] = {}
    if isinstance(by_tool, dict):
        for tool, count in by_tool.items():
            if not isinstance(tool, str) or tool not in owners:
                continue
            if (
                not isinstance(count, int)
                or isinstance(count, bool)
                or not (
                    0 <= count <= MAX_TOOLKIT_MCP_USAGE_COUNT
                    if tool == TOOL_NAME
                    else 0 < count <= MAX_TOOLKIT_MCP_USAGE_COUNT
                )
            ):
                raise ReviewRunnerError("OCR result has an invalid known MCP usage count")
            owner = owners[tool]
            aggregate = usage.get(owner, 0) + count
            if aggregate > MAX_TOOLKIT_MCP_USAGE_COUNT:
                raise ReviewRunnerError("OCR result exceeds the per-server MCP usage bound")
            usage[owner] = aggregate
    known_usage_total = sum(usage.values())
    if (
        not isinstance(total_calls, int)
        or isinstance(total_calls, bool)
        or not 0 <= total_calls <= MAX_TOOLKIT_MCP_USAGE_COUNT
        or total_calls < known_usage_total
    ):
        raise ReviewRunnerError("OCR result has inconsistent aggregate MCP usage")
    evidence_by_tool = {
        name: by_tool.get(name, 0) if isinstance(by_tool, dict) else 0
        for name in (TOOL_NAME, SEARCH_TOOL_NAME, COVERAGE_TOOL_NAME)
    }
    evidence_calls = sum(evidence_by_tool.values())
    if outcome.requires_evidence_mcp and not evidence_by_tool[TOOL_NAME]:
        raise ReviewRejected("evidence-use-unconfirmed", outcome, evidence_by_tool[TOOL_NAME])
    try:
        action_attribution = verified_evidence_actions(
            evidence_by_tool,
            evidence_action_counts,
            mandatory=outcome.requires_evidence_mcp,
        )
    except ValueError as exc:
        raise ReviewRejected(
            "evidence-action-attribution-invalid", outcome, evidence_by_tool[TOOL_NAME]
        ) from exc
    completed = action_attribution.get("completed")
    failure_state = (
        "absent"
        if not failure_telemetry.present
        else "invalid"
        if not failure_telemetry.valid
        else "verified"
    )
    if failure_telemetry.valid and failure_telemetry.present and isinstance(completed, dict):
        completed_by_tool = {
            TOOL_NAME: sum(completed.get(name, 0) for name in ("summary", "list", "get")),
            SEARCH_TOOL_NAME: completed.get("search", 0),
            COVERAGE_TOOL_NAME: completed.get("coverage", 0),
        }
        if any(
            completed_by_tool[name]
            > evidence_by_tool[name] - failure_telemetry.by_tool.get(name, 0)
            for name in completed_by_tool
        ):
            # The private action receipt is recorded by the toolkit MCP owner and
            # remains the authority for completed evidence. OCR's additive
            # diagnostic counters must not discard a valid review when the two
            # observations disagree.
            failure_state = "conflicting"
    completed_actions = action_attribution.get("completed")
    evidence_used = (
        isinstance(completed_actions, dict)
        and all(isinstance(count, int) for count in completed_actions.values())
        and sum(completed_actions.values()) > 0
    )
    capabilities = [
        {
            "server": capability.server,
            "transport": "builtin" if capability.builtin else capability.transport,
            "tools": list(capability.tools),
        }
        for capability in composition.capabilities
    ]
    context_classes = []
    if identity.context_mode in {"metadata", "enriched"}:
        context_classes.append("merge_request_metadata")
    if identity.context_mode == "enriched":
        context_classes.extend(("forge_discussions", "external_records"))
    context_receipt: dict[str, object] = {
        "mode": identity.context_mode,
        "state": identity.context_state,
        "classes": context_classes,
        "policy_digest": None,
        "per_source": {},
        "degradation_counts": {"invalid": 0, "limit": 0, "unavailable": 0},
        "required_degraded": False,
        "mutable_admitted": False,
        "legacy_policy": False,
        "tool_usage": {"context_get": 0, "context_list": 0},
    }
    if enrichment is not None:
        context_receipt.update(
            {
                "state": "degraded" if enrichment.required_degraded else "complete",
                "policy_digest": enrichment.policy_digest,
                "per_source": enrichment.completeness,
                "degradation_counts": enrichment.degradation_counts,
                "required_degraded": enrichment.required_degraded,
                "mutable_admitted": enrichment.mutable_admitted,
                "legacy_policy": enrichment.legacy_policy,
                "tool_usage": {
                    "context_get": (
                        by_tool.get("context_get", 0) if isinstance(by_tool, dict) else 0
                    ),
                    "context_list": (
                        by_tool.get("context_list", 0) if isinstance(by_tool, dict) else 0
                    ),
                },
            }
        )
    return {
        "review": {
            "source_sha": identity.source_sha,
            "diff_base_sha": identity.diff_base_sha,
            "diff_start_sha": identity.diff_start_sha,
            "diff_head_sha": identity.diff_head_sha,
            "diff_version_id": identity.diff_version_id,
            "project_id": identity.project_id,
            "merge_request_iid": identity.merge_request_iid,
            "target_branch": identity.target_branch,
            "policy_sha": identity.policy_sha,
            "target_sha": identity.target_sha,
            "target_protection": identity.target_protection,
            "policy_project_id": identity.policy_project_id,
            "policy_branch": identity.policy_branch,
            "policy_protection": identity.policy_protection,
            "protection_mode": identity.protection_mode,
            "mr_author_id": identity.mr_author_id,
            **({"ci_job_id": identity.ci_job_id} if identity.ci_job_id is not None else {}),
        },
        "context": context_receipt,
        "mcp": {
            "capabilities": capabilities,
            "usage": dict(sorted(usage.items())),
            "federation": (
                reconcile_federation(
                    composition.federation_receipt,
                    by_tool,
                    {
                        tool
                        for cap in composition.capabilities
                        if not cap.builtin
                        for tool in cap.tools
                    },
                )
                if composition.external_servers
                else None
            ),
        },
        "evidence": {
            "mandatory": outcome.requires_evidence_mcp,
            "used": evidence_used,
            "calls": evidence_calls,
            "actions": action_attribution,
        },
        "dlp": {"enabled": dlp_enabled},
        "publication": {"state": "passed"},
        "tool_execution": {
            "state": failure_state,
            "failed": failure_telemetry.failed if failure_state == "verified" else None,
        },
        "cleanup": {"result": "passed"},
        "range": range_payload(review_range),
        "diagram": diagram_payload(diagram or DiagramResult("off", "disabled")),
    }


def _dlp_reasons(
    value: object,
    *,
    budgets: TextBudgets,
    matcher: ForbiddenMatcher,
    allow_horizontal_tabs: bool = False,
    allow_opaque_code: bool = False,
    code_context: CodeTextContext | None = None,
    sink: TextSink = TextSink.PROSE,
    enabled: bool = True,
    debug: DebugBundle | None = None,
    path: tuple[object, ...] = (),
    action: str = "detect-sink",
    source_classes: set[str] | None = None,
    prepared: dict[tuple[object, ...], str] | None = None,
) -> Counter[str]:
    """Count closed DLP failures without retaining hostile strings or locations."""

    reasons: Counter[str] = Counter()
    stack = [(value, path, False)]
    while stack:
        nested, nested_path, is_key = stack.pop()
        if isinstance(nested, dict):
            for key, value in nested.items():
                if isinstance(key, str) and key in PROVIDER_PRIVATE_RESULT_KEYS:
                    reasons["invalid_text"] += 1
                    if debug is not None:
                        debug.decision(
                            path=(*nested_path, key),
                            action=action,
                            reason="invalid_text",
                            detector="reserved_field",
                            value=key,
                        )
                stack.extend(
                    ((key, (*nested_path, key), True), (value, (*nested_path, key), False))
                )
        elif isinstance(nested, list):
            stack.extend((item, (*nested_path, index), False) for index, item in enumerate(nested))
        elif isinstance(nested, str):
            checked = check_text(
                nested,
                budgets=budgets,
                publication=True,
                forbidden_matcher=matcher,
                allow_horizontal_tabs=allow_horizontal_tabs,
                allow_opaque_code=allow_opaque_code,
                code_context=code_context,
                sink=sink,
                enabled=enabled,
            )
            unsafe_key = (
                is_key
                and is_prose_path(nested_path)
                and nested_path[0] != "warnings"
                and checked.text != nested
            )
            if not checked.admitted or unsafe_key:
                rejection = checked.reason if not checked.admitted else "invalid_text"
                reasons[rejection] += 1
                if source_classes is not None:
                    source_classes.update(checked.source_classes)
                if debug is not None:
                    debug.decision(
                        path=nested_path,
                        action=action,
                        reason=rejection,
                        detector=checked.detector,
                        value=nested,
                    )
            elif (
                prepared is not None
                and not is_key
                and checked.text != nested
                and is_prose_path(nested_path)
                and nested_path == path
                and nested_path[0] != "warnings"
            ):
                # These are presentation values, never paths, code or native
                # enum/identity fields. The caller applies them to its copy.
                assert checked.text is not None
                prepared[nested_path] = checked.text
    return reasons


def _project_disabled_publication_prose(
    payload: dict[str, object],
    *,
    budgets: TextBudgets,
    debug: DebugBundle | None = None,
) -> dict[str, object]:
    """Apply mandatory inert presentation without semantic material rejection."""

    matcher = ForbiddenMatcher.compile(())
    prepared: dict[tuple[object, ...], str] = {}
    for path, value in prose_slots(payload):
        try:
            bounded_prose_text(value, budgets)
        except (RepresentationLimit, UnicodeError, ValueError) as exc:
            if debug is not None:
                debug.decision(
                    path=path,
                    action="reject-rendered-prose",
                    reason="invalid_text" if isinstance(exc, UnicodeError) else "limit",
                    detector="rendered_representation",
                    value=None,
                )
            raise ReviewRunnerError(
                "OCR result prose exceeds mandatory safe-presentation bounds"
            ) from exc

    for sink, allow_horizontal_tabs, sink_path in _publication_sinks(payload):
        reasons = _dlp_reasons(
            sink,
            budgets=budgets,
            matcher=matcher,
            allow_horizontal_tabs=allow_horizontal_tabs,
            sink=TextSink.LITERAL_CODE if allow_horizontal_tabs else TextSink.PROSE,
            enabled=False,
            debug=debug,
            path=sink_path,
            action="reject-unsafe-presentation",
            prepared=prepared,
        )
        if reasons:
            raise ReviewRunnerError("OCR result prose failed mandatory safe presentation")

    for path, value in prose_slots(prepared_copy(payload, prepared)):
        try:
            text = bounded_prose_text(value, budgets)
            if path[0] == "warnings":
                text = ocr_warning_text(value)
        except (RepresentationLimit, UnicodeError, ValueError) as exc:
            if debug is not None:
                debug.decision(
                    path=path,
                    action="reject-rendered-prose",
                    reason="invalid_text" if isinstance(exc, UnicodeError) else "limit",
                    detector="rendered_representation",
                    value=None,
                )
            raise ReviewRunnerError(
                "OCR result prose exceeds mandatory safe-presentation bounds"
            ) from exc
        if isinstance(value, str) or not text:
            continue
        checked = check_text(text, budgets=budgets, publication=True, enabled=False)
        if not checked.admitted:
            if debug is not None:
                debug.decision(
                    path=path,
                    action="reject-rendered-prose",
                    reason=checked.reason,
                    detector=checked.detector,
                    value=text,
                )
            raise ReviewRunnerError("OCR result prose failed mandatory safe presentation")
        if path[0] != "warnings":
            assert checked.text is not None
            prepared[path] = checked.text
    return prepared_copy(payload, prepared) if prepared else payload


def _code_field_allows_horizontal_tabs(path: tuple[object, ...]) -> bool:
    """Allow HTAB only in the two closed code-bearing finding fields."""

    return bool(
        len(path) == 3
        and path[0] == "comments"
        and isinstance(path[1], int)
        and path[2] in {"existing_code", "suggestion_code"}
    )


def _publication_sinks(payload: dict[str, object]) -> list[tuple[object, bool, tuple[object, ...]]]:
    """Select only OCR-controlled values that the posting owner can render."""

    sinks: list[tuple[object, bool, tuple[object, ...]]] = []
    message = payload.get("message")
    if message is not None:
        sinks.append((message, False, ("message",)))
    comments = payload.get("comments")
    if isinstance(comments, list):
        for index, item in enumerate(comments):
            if not isinstance(item, dict):
                continue
            sinks.extend(
                (
                    value,
                    isinstance(value, str) and key in {"existing_code", "suggestion_code"},
                    ("comments", index, key),
                )
                for key, value in item.items()
                if key in PUBLIC_FINDING_FIELDS
            )
    warnings = payload.get("warnings")
    if warnings is not None:
        sinks.append((warnings, False, ("warnings",)))
    manifest = payload.get("manifest")
    coverage = manifest.get("coverage") if isinstance(manifest, dict) else None
    failed = coverage.get("failed") if isinstance(coverage, dict) else None
    if isinstance(failed, list):
        for index, item in enumerate(failed):
            if isinstance(item, dict):
                sinks.extend(
                    (item[key], False, ("manifest", "coverage", "failed", index, key))
                    for key in ("path", "reason")
                    if key in item
                )
    return sinks


def _is_publication_sink_path(path: tuple[object, ...]) -> bool:
    """Return whether one result path can reach toolkit GitLab rendering."""

    if path == ("message",) or (path and path[0] == "warnings"):
        return True
    if (
        len(path) >= 3
        and path[0] == "comments"
        and isinstance(path[1], int)
        and path[2] in PUBLIC_FINDING_FIELDS
    ):
        return True
    return bool(
        len(path) >= 5
        and path[:3] == ("manifest", "coverage", "failed")
        and isinstance(path[3], int)
        and path[4] in {"path", "reason"}
    )


def _is_static_public_tool_key_path(path: tuple[object, ...]) -> bool:
    """Return whether a map key is one compile-time public tool label."""

    return bool(
        len(path) == 3
        and path[:2] == ("tool_calls", "by_tool")
        and path[2] in PUBLIC_REVIEW_TOOL_CALL_NAMES
    )


def _sanitize_nonpublication_fields(
    payload: dict[str, object],
    *,
    budgets: TextBudgets,
    matcher: ForbiddenMatcher,
    debug: DebugBundle | None = None,
    source_counts: Counter[str] | None = None,
) -> tuple[dict[str, object], Counter[str], int, bool]:
    """Redact unsafe private result fields without changing publication sinks."""

    sanitized: dict[str, object] = {}
    reasons: Counter[str] = Counter()
    replacements: dict[str, str] = {}
    redacted_fields = 0
    reserved_removed = False
    stack: list[
        tuple[
            dict[str, object] | list[object], dict[str, object] | list[object], tuple[object, ...]
        ]
    ] = [(payload, sanitized, ())]
    while stack:
        source, target, path = stack.pop()
        items = source.items() if isinstance(source, dict) else enumerate(source)
        for key, value in items:
            child_path = (*path, key)
            if isinstance(source, dict):
                assert isinstance(key, str)
                if key in PROVIDER_PRIVATE_RESULT_KEYS and not _is_publication_sink_path(
                    child_path
                ):
                    reserved_removed = True
                    if debug is not None:
                        debug.decision(
                            path=child_path,
                            action="remove-private-field",
                            reason="invalid_text",
                            detector="reserved_field",
                            value=key,
                        )
                    continue
                if not _is_publication_sink_path(
                    child_path
                ) and not _is_static_public_tool_key_path(child_path):
                    checked_key = check_text(
                        key,
                        budgets=budgets,
                        publication=True,
                        forbidden_matcher=matcher,
                        enabled=True,
                    )
                    if not checked_key.admitted:
                        reasons[checked_key.reason] += 1
                        if source_counts is not None:
                            source_counts.update(checked_key.source_classes)
                        redacted_fields += 1
                        if debug is not None:
                            debug.decision(
                                path=child_path,
                                action="reject-key",
                                reason=checked_key.reason,
                                detector=checked_key.detector,
                                value=key,
                            )
                        continue
            if isinstance(value, dict):
                nested: dict[str, object] = {}
                if isinstance(target, dict):
                    target[key] = nested
                else:
                    target.append(nested)
                stack.append((value, nested, child_path))
                continue
            if isinstance(value, list):
                nested_list: list[object] = []
                if isinstance(target, dict):
                    target[key] = nested_list
                else:
                    target.append(nested_list)
                stack.append((value, nested_list, child_path))
                continue
            projected = value
            if isinstance(value, str) and not _is_publication_sink_path(child_path):
                checked = check_text(
                    value,
                    budgets=budgets,
                    publication=True,
                    forbidden_matcher=matcher,
                    enabled=True,
                )
                if not checked.admitted:
                    reasons[checked.reason] += 1
                    if source_counts is not None:
                        source_counts.update(checked.source_classes)
                    redacted_fields += 1
                    if debug is not None:
                        debug.decision(
                            path=child_path,
                            action="redact-value",
                            reason=checked.reason,
                            detector=checked.detector,
                            value=value,
                        )
                    projected = replacements.setdefault(
                        value, f"ocr-redacted-{len(replacements) + 1:06d}"
                    )
            if isinstance(target, dict):
                target[key] = projected
            else:
                target.append(projected)
    return sanitized, reasons, redacted_fields, reserved_removed


def _safe_publication_comments(
    value: object,
    *,
    budgets: TextBudgets,
    matcher: ForbiddenMatcher,
    opaque_fields: frozenset[tuple[int, str]] = frozenset(),
    code_contexts: dict[tuple[int, str], CodeTextContext] | None = None,
    debug: DebugBundle | None = None,
    prepared_comments: object = None,
    unsafe_rendered: frozenset[tuple[object, ...]] = frozenset(),
    require_bound_path: bool = False,
    dropped_slots: set[tuple[object, ...]] | None = None,
) -> tuple[list[dict[str, object]], int, int]:
    """Retain safe findings and any path required by the immutable proof."""

    if not isinstance(value, list):
        return [], 0, 0
    retained: list[dict[str, object]] = []
    omitted_fields = 0
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            continue
        projected: dict[str, object] = {}
        content_unsafe = False
        for key, field_value in item.items():
            if not isinstance(key, str) or key not in PUBLIC_FINDING_FIELDS:
                continue
            if ("comments", index, key) in unsafe_rendered or _dlp_reasons(
                field_value,
                budgets=budgets,
                matcher=matcher,
                allow_horizontal_tabs=(
                    isinstance(field_value, str) and key in {"existing_code", "suggestion_code"}
                ),
                allow_opaque_code=(index, key) in opaque_fields,
                code_context=(code_contexts or {}).get((index, key)),
                sink=TextSink.LITERAL_CODE
                if isinstance(field_value, str) and key in {"existing_code", "suggestion_code"}
                else TextSink.PROSE,
                debug=debug,
                path=("comments", index, key),
                action="omit-field",
            ):
                omitted_fields += 1
                if dropped_slots is not None:
                    dropped_slots.add(("comments", index, key))
                content_unsafe = content_unsafe or key == "content"
                continue
            projected[key] = (
                prepared_comments[index][key]
                if isinstance(prepared_comments, list)
                else field_value
            )
        path_missing = require_bound_path and "path" not in projected
        if projected and not content_unsafe and not path_missing:
            retained.append(projected)
        elif debug is not None:
            reason = (
                "unsafe_content"
                if content_unsafe
                else "unsafe_path"
                if path_missing
                else "empty_projection"
            )
            debug.decision(
                path=("comments", index),
                action="omit-finding",
                reason=reason,
                detector=None,
                value=None,
            )
    return retained, len(value) - len(retained), omitted_fields


def _safe_publication_warnings(
    value: object,
    *,
    budgets: TextBudgets,
    matcher: ForbiddenMatcher,
    debug: DebugBundle | None = None,
    prepared_warnings: object = None,
    unsafe_rendered: frozenset[tuple[object, ...]] = frozenset(),
) -> tuple[list[object], int]:
    """Retain DLP-safe warnings while dropping unsafe or malformed items atomically."""

    if not isinstance(value, list):
        return [], 0
    retained = [
        prepared_warnings[index] if isinstance(prepared_warnings, list) else item
        for index, item in enumerate(value)
        if ("warnings", index) not in unsafe_rendered
        and not _dlp_reasons(
            item,
            budgets=budgets,
            matcher=matcher,
            debug=debug,
            path=("warnings", index),
            action="omit-warning",
        )
    ]
    return retained, len(value) - len(retained)


def _bounded_tool_failure_arguments(value: object) -> bool:
    """Validate opaque private arguments without retaining or interpreting their content."""

    if not isinstance(value, str) or len(value) > MAX_TOOL_FAILURE_ARGUMENT_CHARS:
        return False
    try:
        return len(value.encode("utf-8")) <= MAX_TOOL_FAILURE_ARGUMENT_BYTES
    except UnicodeEncodeError:
        return False


def _tool_failure_telemetry(
    value: object,
    *,
    native_version: str | None = None,
    review_range: ReviewRange | None = None,
) -> ToolFailureTelemetry:
    """Parse additive OCR diagnostics without granting them result authority."""

    if not isinstance(value, dict):
        return ToolFailureTelemetry(False, True, None, {}, ())
    present = {name for name in ("failure", "failure_by_tool", "failure_details") if name in value}
    if not present:
        return ToolFailureTelemetry(False, True, None, {}, ())
    if present != {"failure", "failure_by_tool", "failure_details"}:
        return ToolFailureTelemetry(True, False, None, {}, ())
    total = value.get("total")
    by_tool = value.get("by_tool")
    failed = value.get("failure")
    failed_by_tool = value.get("failure_by_tool")
    details = value.get("failure_details")
    if (
        not isinstance(total, int)
        or isinstance(total, bool)
        or not 0 <= total <= MAX_TOOLKIT_MCP_USAGE_COUNT
        or not isinstance(by_tool, dict)
        or not isinstance(failed, int)
        or isinstance(failed, bool)
        or not 0 <= failed <= total
        or not isinstance(failed_by_tool, dict)
        or len(failed_by_tool) > MAX_TOOLKIT_MCP_USAGE_COUNT
        or not isinstance(details, list)
        or len(details) != failed
    ):
        return ToolFailureTelemetry(True, False, None, {}, ())
    normalized: dict[str, int] = {}
    for name, count in failed_by_tool.items():
        attempted = by_tool.get(name)
        if (
            not isinstance(name, str)
            or not name
            or len(name) > MAX_TOOL_FAILURE_NAME_CHARS
            or not isinstance(count, int)
            or isinstance(count, bool)
            or not 0 < count <= MAX_TOOLKIT_MCP_USAGE_COUNT
            or not isinstance(attempted, int)
            or isinstance(attempted, bool)
            or count > attempted
        ):
            return ToolFailureTelemetry(True, False, None, {}, ())
        normalized[name] = count
    if sum(normalized.values()) != failed:
        return ToolFailureTelemetry(True, False, None, {}, ())
    detail_counts: Counter[str] = Counter()
    miss_counts: Counter[ReadMissKind] = Counter()
    classify_misses = (
        supports_native_capability(native_version, "file_read_misses")
        and review_range is not None
        and all(type(count) is int and 0 <= count <= total for count in by_tool.values())
        and sum(by_tool.values()) == total
    )
    call_numbers: set[int] = set()
    normalized_details: list[ToolFailureDetail] = []
    for detail in details:
        if not isinstance(detail, dict) or set(detail) not in (
            {"tool_call_number", "tool_name", "error"},
            {"tool_call_number", "tool_name", "file_path", "error"},
            {"tool_call_number", "tool_name", "arguments", "error"},
            {"tool_call_number", "tool_name", "file_path", "arguments", "error"},
        ):
            return ToolFailureTelemetry(True, False, None, {}, ())
        if "arguments" in detail and not _bounded_tool_failure_arguments(detail["arguments"]):
            return ToolFailureTelemetry(True, False, None, {}, ())
        number = detail.get("tool_call_number")
        name = detail.get("tool_name")
        error = detail.get("error")
        file_path = detail.get("file_path")
        if (
            not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= total
            or number in call_numbers
            or not isinstance(name, str)
            or name not in normalized
            or not isinstance(error, str)
            or not error
            or len(error) > MAX_TOOL_FAILURE_ERROR_CHARS
            or (
                file_path is not None
                and (not isinstance(file_path, str) or len(file_path) > MAX_TOOL_FAILURE_PATH_CHARS)
            )
        ):
            return ToolFailureTelemetry(True, False, None, {}, ())
        call_numbers.add(number)
        detail_counts[name] += 1
        normalized_details.append(ToolFailureDetail(number, name, file_path, error))
        if classify_misses and (
            miss := classify_read_miss(
                native_version=native_version,
                review_range=review_range,
                tool=name,
                arguments=detail.get("arguments"),
                error=error,
            )
        ):
            miss_counts[miss] += 1
    if dict(detail_counts) != normalized:
        return ToolFailureTelemetry(True, False, None, {}, ())
    normalized_details.sort(key=lambda detail: detail.number)
    return ToolFailureTelemetry(
        True,
        True,
        failed,
        normalized,
        tuple(normalized_details),
        miss_counts["missing_file"],
        miss_counts["past_end"],
    )


def _safe_tool_failure_log_field(value: str) -> str:
    """Redact and compact one OCR-controlled field before CI console output."""

    return compact_text(redact_sensitive(value), MAX_TOOL_FAILURE_LOG_FIELD_CHARS)


def _render_tool_failure_diagnostics(telemetry: ToolFailureTelemetry) -> tuple[str, ...]:
    """Render bounded diagnostics for the local/CI console, never MR publication."""

    if not telemetry.present:
        return ()
    if not telemetry.valid:
        return (
            "OCR tool failure diagnostics: malformed additive telemetry ignored; "
            "authoritative review result retained.",
        )
    if not telemetry.failed:
        return ()
    lines = [f"OCR tool failures: {telemetry.failed} failed call(s)."]
    if telemetry.read_misses:
        lines.append(
            report_labels()["ocr_read_misses"].format(
                count=telemetry.read_misses,
                missing_file=telemetry.missing_file,
                past_end=telemetry.past_end,
            )
        )
    if telemetry.missing_file:
        lines.append(report_labels()["ocr_file_read_path_hint"])
    for detail in telemetry.details[:MAX_TOOL_FAILURE_DETAILS_LOGGED]:
        tool = _safe_tool_failure_log_field(detail.tool)
        path = (
            f" path={_safe_tool_failure_log_field(detail.path)}" if detail.path is not None else ""
        )
        error = _safe_tool_failure_log_field(detail.error)
        lines.append(f"- call={detail.number} tool={tool}{path} error={error}")
    omitted = telemetry.failed - min(telemetry.failed, MAX_TOOL_FAILURE_DETAILS_LOGGED)
    if omitted:
        lines.append(f"- ... {omitted} additional failed call(s) omitted")
    return tuple(lines)


def _print_tool_failure_diagnostics(telemetry: ToolFailureTelemetry | None) -> None:
    """Write safe failed-tool detail to the current process stderr/CI job log."""

    if telemetry is None:
        return
    for line in _render_tool_failure_diagnostics(telemetry):
        print(line, file=sys.stderr)


def _closed_tool_calls(
    value: object,
    *,
    allowed_tools: frozenset[str],
    failures: ToolFailureTelemetry | None = None,
) -> dict[str, object]:
    """Project only bounded counters needed to prove model-side toolkit use."""

    if not isinstance(value, dict):
        return {"total": 0, "by_tool": {}}
    total = value.get("total")
    by_tool = value.get("by_tool")
    if (
        not isinstance(total, int)
        or isinstance(total, bool)
        or not 0 <= total <= MAX_TOOLKIT_MCP_USAGE_COUNT
        or not isinstance(by_tool, dict)
    ):
        return {"total": 0, "by_tool": {}}
    projected = {
        tool: count
        for tool, count in by_tool.items()
        if tool in allowed_tools
        and tool in PUBLIC_REVIEW_TOOL_CALL_NAMES
        and isinstance(count, int)
        and not isinstance(count, bool)
        and 0 < count <= MAX_TOOLKIT_MCP_USAGE_COUNT
    }
    closed: dict[str, object] = {
        "total": total,
        "by_tool": dict(sorted(projected.items())),
    }
    if failures is not None and failures.present and failures.valid:
        closed["failure"] = failures.failed
    return closed


def _canonical_result_projection(
    payload: dict[str, object], *, failures: ToolFailureTelemetry | None = None
) -> bytes:
    """Serialize every publication and approval input into one closed comparison."""

    outcome = parse_result_outcome(payload)
    comments = payload.get("comments", [])
    warnings = payload.get("warnings", [])
    if not isinstance(comments, list) or not isinstance(warnings, list):
        raise OcrResultContractError("finding and warning collections must be lists")
    if any(not isinstance(comment, dict) for comment in comments):
        raise OcrResultContractError("every finding must be an object")
    normalized_usage = normalize_token_usage(payload)
    if token_usage_mapping(payload) is not None and normalized_usage is None:
        raise OcrResultContractError("token telemetry is malformed or contradictory")
    projected_comments = [
        {key: value for key, value in comment.items() if key in PUBLIC_FINDING_FIELDS}
        if isinstance(comment, dict)
        else comment
        for comment in comments
    ]
    projected_tool_calls = _closed_tool_calls(
        payload.get("tool_calls"),
        allowed_tools=PUBLIC_REVIEW_TOOL_CALL_NAMES,
        failures=failures,
    )
    projection = {
        "outcome": {
            "status": outcome.status,
            "kind": outcome.kind,
            "message": "" if payload.get("message") is None else str(payload["message"]).strip(),
            "budget_exceeded": outcome.budget_exceeded,
            "manifest_present": outcome.manifest_present,
            "selected": outcome.selected_count,
            "completed": outcome.completed_count,
            "reused": outcome.reused_count,
            "failed": outcome.failed_count,
            "waived": outcome.waived_count,
            "excluded": outcome.excluded_count,
            "failed_items": [
                {
                    "item_id": failure.item_id,
                    "path": failure.path,
                    "classification": failure.classification,
                    "reason": failure.reason,
                }
                for failure in outcome.failed_items
            ],
        },
        "comments": projected_comments,
        "warnings": [ocr_warning_text(warning) for warning in warnings],
        "tool_calls": projected_tool_calls,
        "token_usage": normalized_usage,
    }
    try:
        return json.dumps(
            projection, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise OcrResultContractError("canonical publication projection is malformed") from exc


def _publication_projection(
    payload: dict[str, object],
    *,
    forbidden: tuple[str | ForbiddenValue, ...],
    allowed_tools: frozenset[str],
    dlp_enabled: bool = True,
    code_proof: Callable[[dict[str, object]], OpaqueCodeProof] | None = None,
    review_manifest_check: Callable[[dict[str, object]], object] | None = None,
    finding_losses: Callable[[set[int]], None] | None = None,
    debug: DebugBundle | None = None,
) -> tuple[dict[str, object], dict[str, object], bool]:
    """Return a DLP-safe result plus one disjoint v2 publication state."""

    failures = _tool_failure_telemetry(payload.get("tool_calls"))
    budgets = TextBudgets(max_chars=2_000_000, max_bytes=8_000_000, max_lines=100_000)
    if not dlp_enabled:
        projected = _project_disabled_publication_prose(payload, budgets=budgets, debug=debug)
        if failures.present:
            projected = dict(projected)
            projected["tool_calls"] = _closed_tool_calls(
                payload.get("tool_calls"), allowed_tools=allowed_tools, failures=failures
            )
        return projected, {"schema": "ocr.publication/v2", "state": "disabled"}, False

    matcher = ForbiddenMatcher.compile(forbidden)
    sink_reasons: Counter[str] = Counter()
    unsafe_rendered: set[tuple[object, ...]] = set()
    unrenderable: dict[tuple[object, ...], str] = {}
    # Bound complete slots before any per-leaf DLP or generic sanitization.
    # Preserve indices so quarantine can omit just the original unsafe unit.
    for path, value in prose_slots(payload):
        try:
            bounded_prose_text(value, budgets)
        except (RepresentationLimit, UnicodeError, ValueError) as exc:
            reason = "invalid_text" if isinstance(exc, UnicodeError) else "limit"
            sink_reasons[reason] += 1
            unsafe_rendered.add(path)
            unrenderable[path] = ""
            if debug is not None:
                debug.decision(
                    path=path,
                    action="reject-rendered-prose",
                    reason=reason,
                    detector="rendered_representation",
                    value=None,
                )
    bounded_payload = prepared_copy(payload, unrenderable)
    opaque_fields: set[tuple[int, str]] = set()
    code_contexts: dict[tuple[int, str], CodeTextContext] = {}
    if code_proof is not None and isinstance(payload.get("comments"), list):
        for index, comment in enumerate(payload["comments"]):
            if not isinstance(comment, dict) or ("comments", index, "content") in unrenderable:
                continue
            proof = code_proof(comment)
            if proof.existing_verified:
                opaque_fields.add((index, "existing_code"))
                if proof.existing_context is not None:
                    code_contexts[index, "existing_code"] = proof.existing_context
            if proof.suggestion_verified:
                opaque_fields.add((index, "suggestion_code"))
                if proof.suggestion_context is not None:
                    code_contexts[index, "suggestion_code"] = proof.suggestion_context
    verified_opaque_fields = frozenset(opaque_fields)
    source_units: dict[tuple[object, ...], set[str]] = {}
    source_counts: Counter[str] = Counter()
    prepared: dict[tuple[object, ...], str] = {}
    original_unsafe: set[tuple[object, ...]] = set()
    for sink, allow_horizontal_tabs, sink_path in _publication_sinks(bounded_payload):
        unit = (
            sink_path[:2] if sink_path and sink_path[0] in {"comments", "warnings"} else sink_path
        )
        sources = source_units.setdefault(unit, set())
        reasons = _dlp_reasons(
            sink,
            budgets=budgets,
            matcher=matcher,
            allow_horizontal_tabs=allow_horizontal_tabs,
            allow_opaque_code=(
                len(sink_path) == 3
                and sink_path[0] == "comments"
                and (sink_path[1], sink_path[2]) in verified_opaque_fields
            ),
            code_context=code_contexts.get((sink_path[1], sink_path[2]))
            if len(sink_path) == 3 and sink_path[0] == "comments"
            else None,
            sink=TextSink.LITERAL_CODE if allow_horizontal_tabs else TextSink.PROSE,
            debug=debug,
            path=sink_path,
            source_classes=sources,
            prepared=prepared,
        )
        sink_reasons.update(reasons)
        if reasons:
            original_unsafe.add(sink_path)
    for sources in source_units.values():
        source_counts.update(sources)
    sanitization_payload = bounded_payload
    raw_tool_calls = payload.get("tool_calls")
    if failures.present and isinstance(raw_tool_calls, dict):
        # The details are a validated local/CI diagnostic channel, not an MR
        # publication sink or approval input. Remove them before generic DLP;
        # their dedicated console renderer applies redaction and tighter bounds.
        sanitization_payload = dict(bounded_payload)
        sanitization_payload["tool_calls"] = {
            key: value
            for key, value in raw_tool_calls.items()
            if key not in {"failure", "failure_by_tool", "failure_details"}
        }
    sanitized, private_reasons, redacted_fields, reserved_removed = _sanitize_nonpublication_fields(
        sanitization_payload,
        budgets=budgets,
        matcher=matcher,
        debug=debug,
        source_counts=source_counts,
    )
    apply_prepared(sanitized, prepared)
    for path, value in prose_slots(prepared_copy(bounded_payload, prepared)):
        if path in original_unsafe or path in unsafe_rendered:
            continue
        if path[0] == "warnings":
            originals = payload.get("warnings")
            index = path[1]
            assert isinstance(index, int)
            if isinstance(originals, list) and _dlp_reasons(
                originals[index], budgets=budgets, matcher=matcher, path=path
            ):
                continue
        try:
            text = bounded_prose_text(value, budgets)
            if path[0] == "warnings":
                text = ocr_warning_text(value)
        except (RepresentationLimit, UnicodeError, ValueError) as exc:
            reason = "invalid_text" if isinstance(exc, UnicodeError) else "limit"
            sink_reasons[reason] += 1
            unsafe_rendered.add(path)
            if debug is not None:
                debug.decision(
                    path=path,
                    action="reject-rendered-prose",
                    reason=reason,
                    detector="rendered_representation",
                    value=None,
                )
            continue
        if isinstance(value, str):
            # Raw string warnings retain their metadata bytes; the receipt
            # reader applies these same bounds before display normalization.
            continue
        if not text:
            continue
        checked = check_text(
            text, budgets=budgets, publication=True, forbidden_matcher=matcher, enabled=True
        )
        if not checked.admitted:
            sink_reasons[checked.reason] += 1
            unsafe_rendered.add(path)
            unit = path[:2] if path[0] in {"comments", "warnings"} else path
            sources = source_units.setdefault(unit, set())
            source_counts.update(set(checked.source_classes) - sources)
            sources.update(checked.source_classes)
            if debug is not None:
                debug.decision(
                    path=path,
                    action="reject-rendered-prose",
                    reason=checked.reason,
                    detector=checked.detector,
                    value=text,
                )
        elif path[0] != "warnings":
            assert checked.text is not None
            prepared[path] = checked.text
            apply_prepared(sanitized, {path: checked.text})
    attribution = {
        "schema": "ocr.forbidden-sources/v1",
        "counts": {name: source_counts[name] for name in sorted(FORBIDDEN_SOURCE_CLASSES)},
    }
    if failures.present:
        sanitized["tool_calls"] = _closed_tool_calls(
            payload.get("tool_calls"), allowed_tools=allowed_tools, failures=failures
        )
    if not sink_reasons and not private_reasons and redacted_fields == 0 and not reserved_removed:
        return (
            sanitized if failures.present or prepared else payload,
            {"schema": "ocr.publication/v2", "state": "passed"},
            False,
        )

    outcome = parse_result_outcome(payload)
    publication_changed = bool(sink_reasons)
    if not publication_changed:
        try:
            original_projection = _canonical_result_projection(
                prepared_copy(payload, prepared) if prepared else payload, failures=failures
            )
            publication_changed = original_projection != _canonical_result_projection(
                sanitized, failures=failures
            )
            if not publication_changed and review_manifest_check is not None:
                # The native manifest backs the current receipt at posting time.
                # Preserve safe findings if sanitization invalidates that proof.
                review_manifest_check(sanitized)
        except (OcrResultContractError, RepositoryEvidenceError):
            publication_changed = True
    if publication_changed and reserved_removed and not sink_reasons and not private_reasons:
        raise ReviewRunnerError(
            "removing reserved provider-private fields invalidated the review proof; "
            "refusing to publish an unverified review"
        )
    if publication_changed:
        publication_prepared = prepared_copy(bounded_payload, prepared)
        dropped_slots: set[tuple[object, ...]] | None = set() if finding_losses else None
        comments, omitted_comments, omitted_fields = _safe_publication_comments(
            payload.get("comments"),
            budgets=budgets,
            matcher=matcher,
            opaque_fields=verified_opaque_fields,
            code_contexts=code_contexts,
            debug=debug,
            prepared_comments=publication_prepared.get("comments"),
            unsafe_rendered=frozenset(unsafe_rendered),
            require_bound_path=review_manifest_check is not None,
            dropped_slots=dropped_slots,
        )
        warnings, omitted_warnings = _safe_publication_warnings(
            payload.get("warnings"),
            budgets=budgets,
            matcher=matcher,
            debug=debug,
            prepared_warnings=publication_prepared.get("warnings"),
            unsafe_rendered=frozenset(unsafe_rendered),
        )
        # Hand off only closed comment positions before the manifest disappears.
        # A global loss or a change to the proof cannot be scoped to a file.
        if finding_losses is not None and omitted_comments and not omitted_warnings:
            losses = original_unsafe | unsafe_rendered
            if (
                losses == dropped_slots
                and len(losses) == omitted_fields
                and all(payload.get(key) == sanitized.get(key) for key in ("manifest", "groups"))
            ):
                finding_losses({index for _, index, _ in losses if isinstance(index, int)})
        projected: dict[str, object] = {
            "status": "budget_exceeded" if outcome.budget_exceeded else "completed_with_errors",
            "message": (
                "Publication projection is incomplete. Independently safe "
                "findings may be published, but the result must not be treated as a complete "
                "review."
            ),
            "comments": comments,
            "warnings": warnings,
            "tool_calls": _closed_tool_calls(
                payload.get("tool_calls"), allowed_tools=allowed_tools, failures=failures
            ),
        }
        if outcome.budget_exceeded:
            projected["summary"] = {"budget_exceeded": True}
        usage = normalize_token_usage(sanitized)
        if (
            usage
            and usage == normalize_token_usage(payload)
            and max(usage.values()) <= 2**63 - 1
            and check_text(
                format_token_usage_summary(sanitized),
                budgets=budgets,
                publication=True,
                forbidden_matcher=matcher,
                enabled=True,
            ).admitted
        ):
            explicit_total = reported_token_total(payload)
            projected["usage"] = {
                f"{key}_tokens": value
                for key, value in usage.items()
                if key != "other" and (key != "total" or explicit_total is not None)
            }
    else:
        reasons = sink_reasons + private_reasons
        if not reasons:
            return sanitized, {"schema": "ocr.publication/v2", "state": "passed"}, False
        return (
            sanitized,
            {
                "schema": "ocr.publication/v2",
                "state": "private-sanitized",
                "private_sanitization": {
                    "fields": redacted_fields,
                    "reason_counts": {
                        reason: private_reasons.get(reason, 0) for reason in DLP_REASONS
                    },
                },
                "source_attribution": attribution,
            },
            False,
        )
    publication: dict[str, object] = {
        "schema": "ocr.publication/v2",
        "state": "publication-filtered",
        "source_attribution": attribution,
        "reason_counts": {reason: sink_reasons.get(reason, 0) for reason in DLP_REASONS},
        "private_sanitization": {
            "fields": redacted_fields,
            "reason_counts": {reason: private_reasons.get(reason, 0) for reason in DLP_REASONS},
        },
        "retained": {"comments": len(comments), "warnings": len(warnings)},
        "omitted": {
            "comments": omitted_comments,
            "warnings": omitted_warnings,
            "fields": omitted_fields,
        },
        "original": {
            "outcome": outcome.kind,
            "selected": outcome.selected_count,
            "completed": outcome.completed_count,
            "reused": outcome.reused_count,
            "failed": outcome.failed_count,
            "waived": outcome.waived_count,
            "excluded": outcome.excluded_count,
        },
    }
    if (diagnostics := project_failed_coverage(outcome, matcher)) is not None:
        publication["coverage_diagnostics"] = diagnostics
    return projected, publication, True


def _discard_unadmitted_result(result_path: Path) -> None:
    """Remove owned model output without masking its original rejection or failure."""

    try:
        result_path.unlink(missing_ok=True)
    except OSError:
        pass


def _verify_projection_after_execution(result_path: Path, projection: GitlinkProjection) -> None:
    """Reject review-input drift before any publication DLP work."""

    try:
        verify_gitlink_projection(GitRepositoryReader(Path.cwd(), local_only=True), projection)
    except (RepositoryEvidenceError, OSError, subprocess.TimeoutExpired) as exc:
        _discard_unadmitted_result(result_path)
        raise ReviewRunnerError("OCR review inputs drifted during model execution") from exc


def _finalize_ocr_result(
    result_path: Path,
    composition: mcp_config.MCPComposition,
    identity: ReviewIdentity,
    enrichment: EnrichmentReceipt | None,
    evidence_action_counts: dict[str, dict[str, int]] | None = None,
    *,
    forbidden: tuple[str | ForbiddenValue, ...],
    dlp_enabled: bool = True,
    toolkit_advisory: OcrToolkitAdvisory | None = None,
    report_consumer: Callable[[ReviewReport], None] | None = None,
    state: ReviewRunState | None = None,
    projection: GitlinkProjection | None = None,
    selected_diff: tuple[RawDiffEntry, ...] = (),
    excluded_diff: tuple[PreviewExclusion, ...] = (),
    omission_asset: tuple[int, str] | None = None,
    expected_range: ReviewRange | None = None,
    diagram_execution: DiagramExecution | None = None,
    evidence_cause: str = "unknown",
    ocr_exit_code: int | None = None,
    analysis_requested: bool = False,
    configured_model: str | None = None,
    native_version: str | None = None,
    review_runtime: dict[str, Any] | None = None,
) -> tuple[dict[str, int], bool, dict[str, object]]:
    """Validate, DLP-project, and receipt-bind one result in one atomic read/replace."""

    filtered = False
    publication: dict[str, object] = {"state": "passed"}
    usage: dict[str, int] = {}
    failure_telemetry = ToolFailureTelemetry(False, True, None, {}, ())
    allowed_tools = PUBLIC_REVIEW_TOOL_CALL_NAMES
    report: ReviewReport | None = None
    syntax_cache: SyntaxCache = {}
    diagnostic: ResultDiagnostic | None = None
    selection = ReviewSelection(selected_diff, excluded_diff, omission_asset)
    if expected_range is None and projection is not None:
        expected_range = ReviewRange(projection.plan.base_sha, projection.plan.head_sha)
    if expected_range is not None and (
        expected_range.head != identity.source_sha
        or (
            identity.target_protection != "local"
            and (identity.diff_base_sha, identity.diff_head_sha)
            != (expected_range.base, expected_range.head)
        )
    ):
        raise ReviewRunnerError("review range disagrees with the execution identity")

    def finalize(payload: dict[str, object]) -> dict[str, object]:
        """Prepare an admitted range, receipt and material projection for atomic replacement."""
        nonlocal failure_telemetry, filtered, publication, usage, report, diagnostic
        try:
            checks = None
            if analysis_requested and state is not None and state.debug is not None:
                checks = review_analysis.AnalysisChecks()
                state.debug.analysis_checks = checks
            analysis_result = review_analysis.admit_analysis(
                payload,
                requested=analysis_requested,
                forbidden=forbidden,
                checks=checks,
                relay_failure=state is not None and state.plan_relay_failure,
                local_budget=(
                    state.analysis.budget
                    if state is not None and identity.target_protection == "local"
                    else None
                ),
            )
        except ValueError as exc:
            raise ReviewRunnerError(str(exc)) from exc
        if ocr_exit_code in {0, 1}:
            try:
                operational_partial = parse_result_outcome(payload).operational_partial
            except OcrResultContractError as exc:
                raise ReviewRunnerError("OCR result outcome is invalid") from exc
            if operational_partial != (ocr_exit_code == 1):
                raise ReviewRunnerError("OCR exit does not match operational partial coverage")
        diagnostic = result_diagnostic(
            payload, exit_code=ocr_exit_code, action_counts=evidence_action_counts
        )
        for reserved in (
            TOOLKIT_RESULT_KEY,
            TOOLKIT_ADVISORY_KEY,
            TOOLKIT_PRIVATE_DIAGNOSTIC_KEY,
            TOOLKIT_GITLINK_SELECTION_KEY,
            TOOLKIT_REVIEW_SELECTION_KEY,
            WORKSPACE_RESULT_KEY,
            REUSE_RESULT_KEY,
            gitlab_history.KEY,
            analysis_advice.RESULT_KEY,
            analysis_job.RECOVERY_KEY,
        ):
            if reserved in payload:
                raise OcrResultMalformed(f"OCR result contains reserved field {reserved!r}")
        warnings = payload.get("warnings", [])
        if not isinstance(warnings, list):
            raise OcrResultMalformed("OCR result warnings must be a list")
        admitted_range = None
        if expected_range is not None:
            try:
                admitted_range = admit_native_range(payload, expected_range)
            except OcrResultContractError as exc:
                raise ReviewRunnerError(
                    "OCR native manifest did not prove the review range"
                ) from exc
        if state is not None and state.registration is not None:
            try:
                local_registration.manifest_binding(
                    state.registration.identifier, payload.get("manifest")
                )
            except ValueError as exc:
                raise ReviewRunnerError("OCR did not prove the ChatGPT registration") from exc
        if state is not None and state.continuation is not None:
            try:
                state.continuation.verify_native(payload)
            except ValueError as exc:
                raise ReviewRunnerError(
                    "OCR did not prove the local continuation coverage"
                ) from exc
        session = state.reuse_session if state is not None else None
        if session is not None:
            try:
                session.verify_native(payload, evidence_actions=evidence_action_counts)
            except ReuseError as exc:
                raise ReviewRunnerError(str(exc)) from exc

        def check_review_manifest(candidate: dict[str, object]) -> GitignoreOmissions | None:
            assert projection is not None
            return review_manifest_omissions(
                projection,
                selection,
                candidate,
                require_fresh_complete=bool(projection.gitlink_diff),
            )

        gitignore_omissions = None
        if projection is not None:
            try:
                gitignore_omissions = check_review_manifest(payload)
            except RepositoryEvidenceError as exc:
                raise ReviewRunnerError(
                    "OCR manifest did not prove the immutable selected/excluded partition"
                ) from exc
        # A relocated line may now pass the manifest check on an unrelated selected
        # file. The original warning can disappear during publication filtering.
        history = state.history if state is not None else None
        narrowed = bool(
            (history and history.skipped) or (session and (session.skipped or session.carried))
        )
        if narrowed:
            if has_refiled_comment(warnings):
                raise ReviewRunnerError(
                    "OCR moved a finding between files during partial review "
                    "(comment_refiled). Run a full review without reuse."
                )
            if history is not None:
                history.relocation_checked = True
        if state is not None and analysis_result is not None:
            analysis_result["budget"] = state.analysis.budget
            if identity.target_protection != "local" and state.label_job is not None:
                state.label_job.bind(analysis_result)
        if state is not None and state.plan is not None and analysis_result is not None:
            tokens: frozenset[str] = frozenset()
            text = analysis_result.get("markdown")
            plan_projection = projection or state.plan_projection
            plan_selection = selection if projection is not None else state.plan_selection
            if (
                admitted_range is not None
                and state.plan_delivered
                and isinstance(text, str)
                and plan_projection is not None
                and plan_selection is not None
            ):
                cwd = Path.cwd()
                tokens = independent_tokens(
                    state.plan,
                    text,
                    source_root=state.workspace.source if state.workspace is not None else cwd,
                    object_root=cwd,
                    projection=plan_projection,
                    selection=plan_selection,
                    native_result=payload,
                )
            state.plan.bind(
                analysis_result,
                delivered=state.plan_delivered,
                checks=checks,
                independent_tokens=tokens,
                forbidden=forbidden,
                head=identity.source_sha,
            )
        failure_telemetry = _tool_failure_telemetry(
            payload.get("tool_calls"),
            native_version=native_version,
            review_range=admitted_range,
        )
        # Scoped OCR may reject a foreign target and still finish the job
        # successfully. Check the original counters before DLP drops the
        # details. A later successful call cannot prove the same target.
        if narrowed and failure_telemetry.by_tool.get("code_comment"):
            client = "GitLab" if history else "local"
            raise ReviewRunnerError(
                f"OCR rejected a finding during partial {client} review "
                "(code_comment). Run a full review without reuse."
            )
        if state is not None:
            state.enter("mcp-use")
        metadata = _review_receipt(
            payload,
            composition,
            identity,
            enrichment,
            evidence_action_counts,
            dlp_enabled=dlp_enabled,
            review_range=admitted_range,
            failure_telemetry=failure_telemetry,
        )
        tool_execution = metadata["tool_execution"]
        assert isinstance(tool_execution, dict)
        verified_failures = tool_execution["state"] == "verified"
        if not verified_failures and failure_telemetry.read_misses:
            failure_telemetry = replace(failure_telemetry, missing_file=0, past_end=0)
        comments = payload.get("comments")
        requests: dict[str, set[tuple[int, int]]] = {}
        if (dlp_enabled or session is not None) and isinstance(comments, list):
            for comment in comments:
                if (
                    isinstance(comment, dict)
                    and isinstance(path := comment.get("path"), str)
                    and (request := code_source_request(comment, path)) is not None
                ):
                    requests.setdefault(path, set()).add(request)
        source_session = None
        source_failure = OpaqueCodeProof(source_reason="unavailable")
        try:
            source_session = SourceReadSession(
                Path.cwd(),
                identity.source_sha,
                {path: tuple(sorted(spans)) for path, spans in requests.items()},
            )
        except RepositoryReadBudget:
            source_failure = OpaqueCodeProof(source_reason="budget")
        except (OSError, ValueError):
            pass
        proofs: dict[int, OpaqueCodeProof] = {}
        if dlp_enabled and isinstance(comments, list):
            for comment in comments:
                if not isinstance(comment, dict):
                    continue
                path = comment.get("path")
                proofs[id(comment)] = (
                    prove_opaque_code(
                        comment,
                        path,
                        read_head_excerpt=source_session.read_excerpt,
                        syntax_cache=syntax_cache,
                    )
                    if source_session is not None and isinstance(path, str)
                    else source_failure
                )
        admitted_diagram = DiagramResult("off", "disabled")
        if diagram_execution is not None:
            raw_tools = payload.get("tool_calls")
            raw_counts = raw_tools.get("by_tool", {}) if isinstance(raw_tools, dict) else {}
            calls = raw_counts.get(DIAGRAM_TOOL_NAME, 0) if isinstance(raw_counts, dict) else 0
            failed = (
                failure_telemetry.by_tool.get(DIAGRAM_TOOL_NAME, 0)
                if failure_telemetry.valid
                else 0
            )
            admitted_diagram = diagram_execution.finish(
                review_range=admitted_range,
                calls=calls,
                failed_calls=failed,
                read_source=DiagramSourceReader(
                    Path.cwd(), identity.source_sha, session=source_session
                ),
                forbidden_matcher=ForbiddenMatcher.compile(forbidden),
                dlp_enabled=dlp_enabled,
            )
            omitted = (
                session.skipped | (session.carried or {}).keys()
                if session
                else history.skipped
                if history
                else set()
            )
            if not admitted_diagram.referenced_paths.isdisjoint(omitted):
                raise ReviewRunnerError(
                    "The new diagram references a file omitted from this review. "
                    "Run a full review without --reuse."
                )
            metadata["diagram"] = diagram_payload(admitted_diagram)
        if state is not None:
            evidence = metadata.get("evidence")
            actions = evidence.get("actions") if isinstance(evidence, dict) else None
            completed = actions.get("completed") if isinstance(actions, dict) else None
            facts = None
            if isinstance(evidence, dict) and isinstance(completed, dict):
                facts = {
                    "used": evidence.get("used"),
                    "summary_completed": completed.get("summary"),
                }
            state.observe("mcp-use", "passed", facts=facts)
            state.enter("dlp")
        qualifier = session if session is not None and session.reuse is not None else history
        projected, publication, filtered = _publication_projection(
            payload,
            forbidden=forbidden,
            allowed_tools=allowed_tools,
            dlp_enabled=dlp_enabled,
            code_proof=lambda comment: proofs.get(id(comment), OpaqueCodeProof()),
            review_manifest_check=check_review_manifest if projection is not None else None,
            finding_losses=(
                (lambda indices: qualifier.qualify_filtered_files(payload, indices))
                if qualifier is not None
                else None
            ),
            **({"debug": state.debug} if state is not None and state.debug is not None else {}),
        )
        if state is not None:
            state.observe(
                "dlp",
                "degraded" if publication.get("state") != "passed" else "passed",
                facts={"dlp_state": publication["state"]},
            )
            state.enter("result-validation")
        if filtered and ocr_exit_code == 1:
            original = publication["original"]
            assert isinstance(original, dict)
            # The native operational partial was validated before its manifest was filtered.
            original["operational_partial"] = True
        provider_receipt = identity.target_protection in {"protected", "unprotected"}
        if provider_receipt and projection is None and filtered:
            original = publication["original"]
            assert isinstance(original, dict)
            original.pop("excluded")
        metadata["publication"] = publication
        effective_coverage: RepositoryCoverage | None = None
        if projection is not None and projection.gitlink_diff:
            effective_coverage = coverage_from_projection(
                projection, selected_diff, state="partial"
            )
            metadata["repository_coverage"] = effective_coverage.payload()
            metadata["schema_version"] = PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION
        elif projection is not None:
            try:
                metadata["review_coverage"] = coverage_from_selection(
                    projection, ReviewSelection(selected_diff, excluded_diff)
                ).payload()
            except ReviewCoverageError as exc:
                raise ReviewRunnerError("immutable review coverage could not be receipted") from exc
            metadata["schema_version"] = TOOLKIT_RESULT_SCHEMA_VERSION
            tool_execution["read_misses"] = (
                failure_telemetry.read_misses if verified_failures else None
            )
            tool_execution["read_miss_breakdown"] = (
                {
                    "missing_file": failure_telemetry.missing_file,
                    "past_end": failure_telemetry.past_end,
                }
                if verified_failures
                else None
            )
        else:
            # Historical receipts carry no proof of the complete changed-path set.
            metadata["schema_version"] = 13
        if provider_receipt:
            if review_runtime is not None and projection is not None:
                metadata["review_runtime"] = review_runtime
            if analysis_result is not None and (
                signature := review_analysis.publication_digest(analysis_result, metadata["review"])
            ):
                metadata["analysis_hmac_sha256"] = signature
            native_identity = payload.get("llm")
            if (
                configured_model
                and isinstance(native_identity, dict)
                and native_identity.get("model") == configured_model
            ):
                selected_model = admitted_model(configured_model, forbidden=forbidden)
                if selected_model is not None:
                    metadata["review_model"] = selected_model
                    if filtered:
                        # The closed publication projection omits all other native LLM metadata.
                        projected["llm"] = {"model": selected_model}
            if not toolkit_receipt_is_valid(metadata):
                raise ReviewRunnerError("toolkit generated an invalid review receipt")
        elif identity.target_protection != "local" or identity.mr_author_id is not None:
            raise ReviewRunnerError("toolkit generated an invalid review identity")
        mcp = metadata.get("mcp")
        raw_usage = mcp.get("usage") if isinstance(mcp, dict) else None
        usage = dict(raw_usage) if isinstance(raw_usage, dict) else {}
        finalized = {**projected, TOOLKIT_RESULT_KEY: metadata} if provider_receipt else projected
        if analysis_result is not None:
            finalized[review_analysis.PRIVATE_RESULT_KEY] = analysis_result
        if projection is not None and provider_receipt:
            if filtered and gitignore_omissions is not None:
                finalized[TOOLKIT_REVIEW_SELECTION_KEY] = review_selection_proof(
                    projection, selection, filtered_omissions=gitignore_omissions
                )
            elif filtered and projection.gitlink_diff:
                finalized[TOOLKIT_GITLINK_SELECTION_KEY] = gitlink_selection_proof(
                    projection, selected_diff
                )
            elif filtered or gitignore_omissions is not None:
                finalized[TOOLKIT_REVIEW_SELECTION_KEY] = review_selection_proof(
                    projection,
                    ReviewSelection(selected_diff, excluded_diff) if filtered else selection,
                )
        if toolkit_advisory is not None and provider_receipt:
            finalized[TOOLKIT_ADVISORY_KEY] = toolkit_advisory_payload(toolkit_advisory)
        if report_consumer is not None:
            evidence = metadata.get("evidence")
            if not isinstance(evidence, dict):
                raise ReviewRunnerError("verified evidence facts are unavailable")
            try:
                report = report_from_result(
                    projected,
                    execution=ExecutionFacts(
                        usage,
                        evidence,
                        publication,
                        toolkit_advisory,
                        mcp.get("federation") if isinstance(mcp, dict) else None,
                        enrichment.legacy_policy if enrichment is not None else False,
                        effective_coverage,
                        review_range=admitted_range,
                        diagram=admitted_diagram,
                        prepared_prose=True,
                    ),
                    reviewed_sha=identity.source_sha,
                )
            except OcrResultContractError as exc:
                raise ReviewRunnerError("admitted review report is inconsistent") from exc
            if session is not None:
                try:
                    finalized, report = session.admit(
                        finalized,
                        report,
                        source_session=source_session,
                        forbidden=forbidden,
                        federation=mcp.get("federation") if isinstance(mcp, dict) else None,
                    )
                except (OSError, ValueError, RuntimeError) as exc:
                    raise ReviewRunnerError(
                        "carried findings could not be safely revalidated"
                    ) from exc
            elif state is not None and state.group_reuse and composition.external_servers:
                full_review = ReuseReport((), 0, full_reason=FEDERATED_GROUP_REUSE_REASON)
                finalized = local_reuse_session.bounded_reuse_result(finalized, full_review)
                report = replace(report, reuse=full_review)
        if state is not None and state.advice is not None:
            finalized[analysis_advice.RESULT_KEY] = state.advice.payload()
        if state is not None and state.history is not None:
            try:
                state.history.seal(finalized, exit_code=ocr_exit_code)
            except gitlab_history.UNAVAILABLE as exc:
                if state.history.skipped:
                    raise ReviewRunnerError("Could not verify GitLab reuse coverage") from exc
                print("GitLab history: no inventory, reason=handoff", file=sys.stderr)
        return finalized

    try:
        finalized_result = transform_ocr_result(
            result_path,
            finalize,
            **(
                {"optional_field": review_analysis.PRIVATE_RESULT_KEY} if analysis_requested else {}
            ),
        )
    except BaseException as exc:
        try:
            if isinstance(exc, ReviewRejected):
                print(exc.diagnostic(), file=sys.stderr)
                if exc.reason == "evidence-use-unconfirmed":
                    print(f"OCR evidence diagnosis: {evidence_cause}", file=sys.stderr)
            if diagnostic is not None:
                print(diagnostic.render(), file=sys.stderr)
        except Exception:
            # Diagnostic delivery never replaces the original failure or skips
            # disposal of output that has not passed admission.
            pass
        finally:
            _discard_unadmitted_result(result_path)
        if isinstance(exc, (OcrResultMalformed, OcrResultMissing, OcrResultTooLarge)):
            raise ReviewRunnerError("OCR result is not valid bounded JSON") from exc
        raise
    _print_tool_failure_diagnostics(failure_telemetry)
    if state is not None:
        state.observe("result-validation", "passed")
    if report_consumer is not None and report is not None:
        report_consumer(report)
    if state is not None and state.continuation is not None and not filtered:
        state.continuation.admit(finalized_result, forbidden=forbidden)
    return usage, filtered, publication


def _record_ocr_result_mcp_usage(
    result_path: Path,
    composition: mcp_config.MCPComposition,
    identity: ReviewIdentity,
    enrichment: EnrichmentReceipt | None = None,
    evidence_action_counts: dict[str, dict[str, int]] | None = None,
) -> dict[str, int]:
    """Verify MCP use and bind the closed review-time receipt to the result."""

    usage, filtered, _publication = _finalize_ocr_result(
        result_path,
        composition,
        identity,
        enrichment,
        evidence_action_counts,
        forbidden=(),
    )
    if filtered:
        raise ReviewRunnerError("OCR result failed publication DLP")
    return usage


def _option_values(args: list[str], name: str, short: str | None = None) -> list[str]:
    """Return values for one bounded OCR option form."""

    values: list[str] = []
    index = 0
    while index < len(args):
        argument = args[index]
        if argument == name or (short is not None and argument == short):
            if index + 1 >= len(args) or args[index + 1].startswith("-"):
                raise ReviewRunnerError(f"OCR option {argument} requires a value")
            values.append(args[index + 1])
            index += 2
            continue
        prefix = f"{name}="
        if argument.startswith(prefix):
            value = argument[len(prefix) :]
            if not value:
                raise ReviewRunnerError(f"OCR option {name} requires a value")
            values.append(value)
        index += 1
    return values


def _review_format_values(args: list[str]) -> list[str]:
    return [
        *_option_values(args, "--format", "-f"),
        *(arg[2:].removeprefix("=") for arg in args if arg.startswith("-f") and len(arg) > 2),
    ]


def _one_option(args: list[str], name: str, short: str | None = None) -> str | None:
    """Return one unique OCR option value or reject ambiguous duplicates."""

    values = _option_values(args, name, short)
    if len(values) > 1:
        raise ReviewRunnerError(f"OCR option {name} must be provided at most once")
    return values[0] if values else None


def _without_diff_options(args: list[str]) -> list[str]:
    """Return OCR arguments without caller-supplied diff selectors."""

    remaining: list[str] = []
    index = 0
    valued = {"--from", "--to", "--commit", "-c"}
    while index < len(args):
        item = args[index]
        if item in valued:
            index += 2
            continue
        if item.startswith(("--from=", "--to=", "--commit=")):
            index += 1
            continue
        remaining.append(item)
        index += 1
    return remaining


def _review_refs(args: list[str]) -> ReviewRefs:
    """Derive immutable evidence refs from the exact OCR diff arguments."""

    base = _one_option(args, "--from")
    head = _one_option(args, "--to")
    commit = _one_option(args, "--commit", "-c")
    if commit is not None:
        if base is not None or head is not None:
            raise ReviewRunnerError("OCR --commit cannot be combined with --from or --to")
        return ReviewRefs(f"{commit}^", commit)
    if (base is None) != (head is None):
        raise ReviewRunnerError("OCR evidence review requires both --from and --to")
    if base is None or head is None:
        raise ReviewRunnerError(
            "OCR evidence review requires immutable --from/--to refs or --commit"
        )
    return ReviewRefs(base, head)


def _immutable_review_refs(refs: ReviewRefs) -> ReviewRefs:
    """Resolve both OCR and evidence collection to one immutable commit pair."""

    reader = GitRepositoryReader(Path.cwd())
    resolved = resolve_review_range(reader, refs.base, refs.head)
    return ReviewRefs(resolved.base, resolved.head)


def _reject_owned_review_options(args: list[str]) -> None:
    """Reject caller attempts to replace toolkit-owned inputs, execution or outputs."""

    for option in ("--repo", "--resume"):
        if _option_values(args, option):
            raise ReviewRunnerError(
                f"{option} is managed by ocr-ci review; the immutable repository and "
                "current execution cannot be replaced by caller-selected state"
            )
    background_files = _option_values(args, "--background-file")
    backgrounds = _option_values(args, "--background")
    if background_files or backgrounds:
        option = "--background-file" if background_files else "--background"
        raise ReviewRunnerError(
            f"{option} is managed by ocr-ci review; repository evidence and selected context "
            "must use toolkit-owned inputs"
        )
    if any(
        argument in {"--preview", "-p"} or argument.startswith("--preview=") for argument in args
    ):
        raise ReviewRunnerError(
            "--preview is managed by ocr-ci review as a pre-model background qualification"
        )
    if any(
        argument in {"--output", "-o"}
        or argument.startswith("--output=")
        or (argument.startswith("-o") and len(argument) > 2)
        for argument in args
    ):
        raise ReviewRunnerError(
            "--output is managed by ocr-ci review; OCR stdout must use the toolkit-owned "
            "private result artifact"
        )


class _ArtifactTooLarge(ReviewRunnerError):
    def __init__(self, label: str, actual: int, limit: int) -> None:
        self.label, self.actual, self.limit = label, actual, limit
        super().__init__(f"OCR {label} exceeds its byte limit")


def _private_artifact_size(path: Path) -> int | None:
    """Observe bytes of a private session artifact without reading its contents."""
    try:
        info = path.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
        return None
    return info.st_size


def _read_bounded_artifact(path: Path, *, limit: int, label: str) -> bytes:
    """Read one process artifact through a fixed regular-file byte boundary."""

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    descriptor = -1
    try:
        descriptor = os.open(path, flags)
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise ReviewRunnerError(f"OCR {label} is unsafe")
        if metadata.st_size > limit:
            raise _ArtifactTooLarge(label, metadata.st_size, limit)
        chunks: list[bytes] = []
        remaining = limit + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        if len(payload) > limit:
            raise ReviewRunnerError(f"OCR {label} exceeds its byte limit")
        return payload
    except OSError as exc:
        raise ReviewRunnerError(f"OCR {label} is unavailable") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _parse_background_preview(*, returncode: int, stderr: bytes) -> BackgroundQualification:
    """Classify only exact installed-OCR preview diagnostics consumed by the toolkit."""

    try:
        text = stderr.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise BackgroundPreviewUnclassified(1) from exc
    lines = [line for line in text.splitlines(keepends=True) if line.strip()]
    soft_matches = [
        match for line in lines if (match := BACKGROUND_SOFT_WARNING_RE.fullmatch(line)) is not None
    ]
    max_tools_matches = [
        match for line in lines if (match := MAX_TOOLS_NORMALIZATION_RE.fullmatch(line)) is not None
    ]
    hard_character = BACKGROUND_HARD_CHARACTER_RE.fullmatch(text)
    hard_file = BACKGROUND_HARD_FILE_RE.fullmatch(text)
    if returncode == 0:
        if (
            len(soft_matches) + len(max_tools_matches) != len(lines)
            or len(soft_matches) > 1
            or len(max_tools_matches) > 1
        ):
            raise BackgroundPreviewUnclassified(len(lines))
        advisory: OcrToolkitAdvisory | None = None
        if soft_matches:
            actual, limit = (int(value) for value in soft_matches[0].groups())
            if not 0 < limit < actual:
                raise BackgroundPreviewUnclassified(len(lines))
            advisory = background_recommended_advisory(
                actual=actual,
                recommended=limit,
            )
        operator_notices: tuple[str, ...] = ()
        if max_tools_matches:
            requested, minimum, normalized = (int(value) for value in max_tools_matches[0].groups())
            if not 0 < requested < minimum or normalized != minimum:
                raise BackgroundPreviewUnclassified(len(lines))
            operator_notices = (
                "Installed OCR reported "
                f"--max-tools {requested} below its CLI minimum and a normalization target "
                f"of {normalized}; the installed OCR template remains authoritative for the "
                "effective tool-call limit.",
            )
        return BackgroundQualification(
            advisory=advisory,
            operator_notices=operator_notices,
        )
    if hard_character is not None:
        actual, limit = (int(value) for value in hard_character.groups())
        if not 0 < limit < actual:
            raise BackgroundPreviewUnclassified(len(lines))
        raise BackgroundQualificationRejected(
            reason=BACKGROUND_CHARACTER_LIMIT_REASON,
            actual=actual,
            limit=limit,
            unit="characters",
        )
    if hard_file is not None:
        actual, limit = (int(value) for value in hard_file.groups())
        if not 0 < limit < actual:
            raise BackgroundPreviewUnclassified(len(lines))
        raise BackgroundQualificationRejected(
            reason=BACKGROUND_FILE_SIZE_LIMIT_REASON,
            actual=actual,
            limit=limit,
            unit="bytes",
        )
    raise BackgroundPreviewUnclassified(len(lines))


def _qualify_review_background(
    ocr_args: list[str],
    *,
    ocr_binary: str,
    session_home: Path,
    projection: GitlinkProjection | None = None,
    retain_preview: bool = False,
    darwin_ocr: DarwinOCR | None = None,
    child_environment: dict[str, str] | None = None,
    timeout: float | None = None,
) -> BackgroundQualification:
    """Ask installed OCR to qualify the background with an optional native launch limit."""

    preview_directory = Path(tempfile.mkdtemp(prefix="background-preview-", dir=session_home))
    preview_directory.chmod(0o700)
    stdout_path = preview_directory / "stdout.json"
    stderr_path = preview_directory / "stderr.log"
    previous_umask = os.umask(0o077)
    try:
        try:
            with ExitStack() as stack:
                stdout_file = stack.enter_context(
                    _open_private_artifact(stdout_path, "background preview stdout")
                )
                stderr_file = stack.enter_context(
                    _open_private_artifact(stderr_path, "background preview stderr")
                )
                code = _execute_native_review(
                    ocr_binary,
                    [*ocr_args, "--preview"],
                    stdout_file,
                    stderr_file,
                    _ocr_child_environment(
                        projection.child_environment()
                        if projection is not None
                        else child_environment
                    ),
                    darwin_ocr,
                    timeout=timeout,
                )
        except OSError as exc:
            raise ReviewRunnerError(f"could not execute OCR background preview: {exc}") from exc
        stdout = _read_bounded_artifact(
            stdout_path, limit=MAX_PREVIEW_BYTES, label="background preview stdout"
        )
        stderr = _read_bounded_artifact(
            stderr_path, limit=BACKGROUND_PREVIEW_STDERR_BYTES, label="background preview stderr"
        )
        qualification = _parse_background_preview(returncode=code, stderr=stderr)
        if retain_preview:
            qualification = replace(qualification, preview_stdout=stdout)
        if projection is not None:
            try:
                selection = qualify_review_preview(projection, stdout)
            except RepositoryEvidenceError as exc:
                raise ReviewRunnerError(
                    "OCR preview did not exactly partition the immutable ordinary diff"
                ) from exc
            return replace(
                qualification,
                selected_diff=selection.selected,
                excluded_diff=selection.excluded,
            )
        return qualification
    finally:
        active_error = sys.exception()
        os.umask(previous_umask)
        try:
            shutil.rmtree(preview_directory)
        except OSError as exc:
            cleanup_error = ReviewRunnerError("OCR background preview cleanup failed")
            if active_error is not None:
                raise active_error from cleanup_error
            raise cleanup_error from exc


def _bind_gitignore_preview_executable(
    qualification: BackgroundQualification,
    ocr_args: list[str],
    ocr_binary: str,
    session_home: Path,
    projection: GitlinkProjection,
    state: ReviewRunState | None,
) -> tuple[BackgroundQualification, str]:
    if not any(exclusion.reason == "gitignore" for exclusion in qualification.excluded_diff):
        return qualification, ocr_binary
    capability = "gitignore_preview_exclusions"
    guard = state.darwin_ocr if state is not None else None
    if (
        state is not None
        and state.local
        and sys.platform == "darwin"
        and (guard is not None or DarwinOCR.available())
    ):
        if guard is None:
            guard = DarwinOCR.identify(ocr_binary)
        if guard is None or guard.asset not in qualified_local_review_assets(
            guard.version, capability
        ):
            return qualification, ocr_binary
        state.darwin_ocr = guard
        asset, pinned = guard.asset, guard.path
    else:
        try:
            version = preflight.validate_ocr_binary(executable=ocr_binary, announce=False)
        except preflight.PreflightError:
            return qualification, ocr_binary
        pinned = preflight.stage_local_review_executable(
            ocr_binary, version, capability, session_home
        )
        if pinned is None:
            return qualification, ocr_binary
        asset = preflight.qualified_local_executable_identity(pinned, version, capability)
        if asset is None:
            return qualification, ocr_binary
    checked = _qualify_review_background(
        ocr_args,
        ocr_binary=pinned,
        session_home=session_home,
        projection=projection,
        **({"darwin_ocr": guard} if guard is not None else {}),
    )
    if (
        checked.selected_diff != qualification.selected_diff
        or checked.excluded_diff != qualification.excluded_diff
    ):
        raise ReviewRunnerError("OCR preview selection changed after executable qualification")
    return replace(
        checked,
        omission_asset=asset,
        preview_stdout=qualification.preview_stdout,
        supplemented_background=qualification.supplemented_background,
    ), pinned


@contextmanager
def _plan_execution(state: ReviewRunState | None, child_options: dict[str, Any]) -> Iterator[None]:
    """Keep the original provider identity for preview, evidence and recovery."""
    if state is None or state.plan is None:
        yield
        return
    relay = None
    try:
        provider = provider_config_from_environment()
        original = read_ocr_config()
        if (
            original.get("provider") != ""
            or "providers" in original
            or original.get("llm") != configure.api_settings(provider)
        ):
            raise ValueError("Provider changed after preview")
        with plan_relay(
            provider,
            state.plan,
            version=state.plan_version,
            auth_mode=local_chatgpt.auth_mode(os.environ, local=state.local),
        ) as relay:
            settings = relay.native_settings()
            environment = _ocr_child_environment(child_options.get("child_environment"))
            for name in (
                "OCR_LLM_TOKEN",
                "OCR_LLM_URL",
                "OCR_LLM_AUTH_HEADER",
                "OCR_LLM_EXTRA_HEADERS",
            ):
                environment.pop(name, None)
            child_options["child_environment"] = environment
            write_ocr_config({**original, "llm": {**original["llm"], **settings}})
            try:
                yield
            finally:
                write_ocr_config(original)
        state.plan_delivered = relay.delivered
        state.plan_relay_failure = relay.rejected_locally
    except (OCRConfigError, ProviderConfigError, ValueError) as exc:
        raise ReviewRunnerError("Could not use the isolated Analysis plan transport") from exc
    finally:
        if state.debug is not None and relay is not None and relay.closed:
            state.debug.case["plan_transport"] = {
                "protocol": relay.protocol,
                "delivered": relay.delivered,
                "exchanges": [asdict(event) for event in relay.exchanges],
                "omitted": relay.omitted,
            }


def _history_arguments(artifacts: EvidenceArtifacts, args: list[str]) -> list[str]:
    """Recover the logical filenames used for real dispatch, only for scope hashing."""
    original = repository_artifacts(artifacts.root)
    logical = list(args)
    if logical[-2:] != ["--background-file", str(artifacts.bootstrap)]:
        raise ReviewRunnerError("Preview background differs from the prepared input")
    logical[-1] = str(original.bootstrap)
    if _option_values(logical, "--rule") == [str(artifacts.policy_rules)]:
        logical = _replace_rule_argument(
            logical, str(artifacts.policy_rules), str(original.policy_rules)
        )
    return logical


def _preview_result(
    state: ReviewRunState, args: list[str], qualification: BackgroundQualification
) -> Preview:
    session = state.reuse_session
    if session is not None and session.reuse is not None:
        work = session.verify_assignment()
        session.reuse.check_capacity()
    elif state.reuse:
        raise ReuseRefused("settings")
    else:
        work = local_reuse_session.fresh_workload(qualification.preview_stdout)
    efforts = _option_values(args, "--effort")
    if len(efforts) > 1 or (efforts and efforts[0] not in configure.REVIEW_EFFORTS):
        raise ReviewRunnerError("Ambiguous review effort")
    analysis = state.analysis
    return Preview(
        work=work,
        effort=efforts[0] if efforts else configure.review_effort(),
        limits=state.limits,
        analysis_mode=analysis.policy or ("on" if analysis.enabled else "off"),
        analysis_enabled=analysis.enabled,
        analysis_budget=analysis.budget,
        plan=state.plan is not None,
    )


def _prior_work(
    full: dict[str, local_reuse_session.PreviewFile], paths: set[str], bootstrap: str
) -> str:
    """Show the omitted portion of the qualified inventory to the fresh tasks."""
    from ocr_toolkit.evidence.project import MAX_BOOTSTRAP_MAX_BYTES, MAX_BOOTSTRAP_MAX_CHARS

    rows = []
    for path, row in full.items():
        if path in paths:
            data = json.dumps([path, row.status, row.insertions, row.deletions], ensure_ascii=True)
            rows.append(
                "<prior_work>"
                + data.replace("<", r"\u003c").replace(">", r"\u003e")
                + "</prior_work>"
            )
    text = bootstrap + "\n" + "\n".join(rows) + "\n"
    if len(text) > MAX_BOOTSTRAP_MAX_CHARS or len(text.encode()) > MAX_BOOTSTRAP_MAX_BYTES:
        raise gitlab_history.Fallback(gitlab_history.FullReason.HISTORY_LIMIT)
    return text


def _run_background_qualified_review(
    result_path: Path,
    stderr_path: Path,
    production_args: list[str],
    *,
    ocr_binary: str,
    session_home: Path,
    artifacts: EvidenceArtifacts,
    refs: ReviewRefs,
    identity: ReviewIdentity,
    composition: mcp_config.MCPComposition | None = None,
    gitlink_detected: bool = False,
    projection: GitlinkProjection | None = None,
    state: ReviewRunState | None = None,
) -> tuple[int, BackgroundQualification]:
    """Run the model review only after installed OCR accepts its background."""

    status_review = _status_review(identity)
    session = state.reuse_session if state is not None else None
    isolate_analysis = bool(
        state
        and state.analysis.enabled
        and state.workspace is None
        and (projection is not None or session is not None)
    )
    if gitlink_detected:
        if state is not None:
            state.gitlink_unqualified = True
        if status_review is not None:
            write_pre_execution_status(
                artifacts.pre_execution_status,
                PreExecutionStatus(
                    schema_version=GITLINK_STATUS_SCHEMA,
                    reason=GITLINK_PROJECTION_UNQUALIFIED,
                    diff_base_sha=refs.base,
                    source_sha=refs.head,
                    policy_sha=identity.policy_sha,
                    review=status_review,
                    stage=OCR_PREVIEW_STAGE,
                ),
            )
        if state is not None:
            state.observe("preview", "failed")
        print(
            "OCR preview qualification: changed gitlink is unsupported; model review did not run",
            file=sys.stderr,
        )
        return 2, BackgroundQualification()
    guard_options = (
        {"darwin_ocr": state.darwin_ocr}
        if state is not None and state.darwin_ocr is not None
        else {}
    )
    preview_environment = session.child_environment if session is not None else None
    if state is not None and state.analysis.enabled and projection is None:
        preview_environment = _ocr_child_environment(preview_environment)
        if state.local and state.workspace is None and session is None:
            preview_environment = local_analysis_environment(preview_environment)
        else:
            preview_environment.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    try:
        qualification = _qualify_review_background(
            production_args,
            ocr_binary=ocr_binary,
            session_home=session_home,
            **guard_options,
            **({"projection": projection} if projection is not None else {}),
            **(
                {"retain_preview": True}
                if session is not None
                or isolate_analysis
                or (
                    state
                    and (
                        state.history is not None
                        or state.plan_projection
                        or state.preview_only
                        or (state.local and state.progress is not None)
                    )
                )
                else {}
            ),
            **(
                {"child_environment": preview_environment}
                if preview_environment is not None
                else {}
            ),
        )
        if state is not None and state.history is not None:
            proposal = state.history.narrow(qualification.preview_stdout, production_args)
            if proposal is not None:
                candidate_args, paths = proposal
                try:
                    deadline = time.monotonic() + GITLAB_HISTORY_PREVIEW_TIMEOUT
                    background = None
                    if not state.history.repeat and (
                        state.history.groups is not None or state.history.diagram
                    ):
                        # The original bootstrap must survive a rejected second preview.
                        previous = artifacts.bootstrap.read_text(encoding="utf-8")
                        supplemented = _prior_work(state.history.full, paths, previous)
                        background = session_home / "prior-work.md"
                        write_private_text(background, supplemented)
                        candidate_args[candidate_args.index("--background-file") + 1] = str(
                            background
                        )
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    candidate = _qualify_review_background(
                        candidate_args,
                        ocr_binary=ocr_binary,
                        session_home=session_home,
                        projection=projection,
                        retain_preview=True,
                        timeout=remaining,
                        **guard_options,
                    )
                    if time.monotonic() >= deadline:
                        raise TimeoutError
                    if state.history.confirm(candidate.preview_stdout, paths):
                        production_args = candidate_args
                        qualification = replace(candidate, supplemented_background=background)
                except (
                    _ArtifactTooLarge,
                    local_reuse_session.PreviewLimit,
                    subprocess.TimeoutExpired,
                    TimeoutError,
                ):
                    state.history.fallback = DependencyReason.BUDGET
                except gitlab_history.Fallback as exc:
                    state.history.fallback = exc.reason
                except (ReviewRunnerError, ValueError, OSError):
                    state.history.fallback = gitlab_history.FullReason.PREVIEW_INVALID
        if session is not None:
            narrowed_args = session.select(qualification.preview_stdout)
            continuation = state.continuation if state is not None else None
            if continuation is not None and continuation.prior is not None:
                snapshot = continuation.prior
                completed = {item.path for item in snapshot.reusable.values()}
                selected = {item.path for item in snapshot.selected.values()}
                if (
                    session.reuse is not None
                    and session.full is not None
                    and selected == session.reuse.keys.keys()
                    and completed == session.reuse.matching.keys()
                    and session.reuse.checkpoint_digest == snapshot.digest(continuation.scope)
                    and all(
                        origin[0] == session.review_range.head
                        for origin in session.reuse.matching.values()
                    )
                ):
                    session.resumed = completed
                    session.reason_code = "reuse_continuation"
                    narrowed_args = None
                else:
                    continuation.prior = None
            if narrowed_args is not None:
                try:
                    if session.diagram_observed and session.replay_diagram is None:
                        assert session.full is not None
                        prior = _prior_work(
                            session.full,
                            set(session.proposed or {}),
                            artifacts.bootstrap.read_text(encoding="utf-8"),
                        )
                        background = session_home / "prior-work.md"
                        write_private_text(background, prior)
                        narrowed_args[narrowed_args.index("--background-file") + 1] = str(
                            background
                        )
                    narrowed = _qualify_review_background(
                        narrowed_args,
                        ocr_binary=ocr_binary,
                        session_home=session_home,
                        projection=projection,
                        retain_preview=True,
                        **guard_options,
                        child_environment=session.child_environment,
                    )
                except (
                    BackgroundQualificationRejected,
                    BackgroundPreviewUnclassified,
                    gitlab_history.Fallback,
                    OSError,
                ):
                    session.reason_code = "reuse_preview_rejected"
                else:
                    if session.confirm(narrowed.preview_stdout):
                        production_args = narrowed_args
                        qualification = narrowed
                        if state is not None:
                            # A checkpoint from a narrowed batch cannot resume the full preview.
                            state.obsolete_checkpoint = state.continuation
                            state.continuation = None
        if projection is not None and (not projection.gitlink_diff or qualification.selected_diff):
            qualification, ocr_binary = _bind_gitignore_preview_executable(
                qualification, production_args, ocr_binary, session_home, projection, state
            )
    except _ArtifactTooLarge as exc:
        if state is not None and state.reuse and exc.label == "background preview stdout":
            raise ReuseRefused("bytes", exc.actual, exc.limit) from exc
        raise
    except BackgroundQualificationRejected as exc:
        if state is not None:
            state.observe("preview", "failed")
        try:
            if status_review is not None:
                write_pre_execution_status(
                    artifacts.pre_execution_status,
                    PreExecutionStatus(
                        schema_version=STATUS_SCHEMA,
                        reason=exc.reason,
                        diff_base_sha=refs.base,
                        source_sha=refs.head,
                        policy_sha=identity.policy_sha,
                        review=status_review,
                        stage=OCR_PREVIEW_STAGE,
                        actual=exc.actual,
                        limit=exc.limit,
                        unit=exc.unit,
                    ),
                )
        except PreExecutionStatusError as status_exc:
            raise ReviewRunnerError(
                "OCR background rejection status could not be persisted safely"
            ) from status_exc
        print(
            "OCR background qualification: rejected by installed OCR "
            f"actual={exc.actual} limit={exc.limit} unit={exc.unit}; "
            "model review did not run",
            file=sys.stderr,
        )
        return 2, BackgroundQualification()
    except BackgroundPreviewUnclassified as exc:
        if state is not None:
            state.observe("preview", "failed")
        if status_review is not None:
            write_pre_execution_status(
                artifacts.pre_execution_status,
                PreExecutionStatus(
                    schema_version=STATUS_SCHEMA,
                    reason=UNCLASSIFIED_PREVIEW_DIAGNOSTICS,
                    diff_base_sha=refs.base,
                    source_sha=refs.head,
                    policy_sha=identity.policy_sha,
                    review=status_review,
                    stage=OCR_PREVIEW_STAGE,
                    diagnostic_count=exc.diagnostic_count,
                ),
            )
        print(
            "OCR preview qualification: diagnostics unclassified; model review did not run",
            file=sys.stderr,
        )
        return 2, BackgroundQualification()
    if qualification.advisory is not None:
        print(
            "OCR core advisory: "
            f"background {qualification.advisory.actual} characters; recommended "
            f"{qualification.advisory.recommended} characters; accepted by OCR core",
            file=sys.stderr,
        )
    for notice in qualification.operator_notices:
        print(f"OCR argument qualification notice: {notice}", file=sys.stderr)
    if state is not None:
        state.observe("preview", "degraded" if qualification.advisory is not None else "passed")
        if state.plan_projection is not None:
            try:
                state.plan_selection = qualify_review_preview(
                    state.plan_projection, qualification.preview_stdout
                )
                verify_gitlink_projection(
                    GitRepositoryReader(Path.cwd(), local_only=True), state.plan_projection
                )
            except (RepositoryEvidenceError, OSError, subprocess.TimeoutExpired):
                state.plan_selection = None
    if projection is not None:
        if projection.gitlink_diff and not qualification.selected_diff:
            coverage = coverage_from_projection(projection, (), state="not_started")
            if state is not None:
                state.repository_coverage = coverage
            if status_review is not None:
                try:
                    write_pre_execution_status(
                        artifacts.pre_execution_status,
                        PreExecutionStatus(
                            schema_version=GITLINK_STATUS_SCHEMA,
                            reason=GITLINK_NO_REVIEWABLE_FILES,
                            diff_base_sha=refs.base,
                            source_sha=refs.head,
                            policy_sha=identity.policy_sha,
                            review=status_review,
                            stage=OCR_PREVIEW_STAGE,
                            repository_coverage=coverage.payload(),
                        ),
                    )
                except PreExecutionStatusError as exc:
                    raise ReviewRunnerError(
                        "OCR gitlink no-model status could not be persisted safely"
                    ) from exc
            print(
                "OCR gitlink qualification: no ordinary files selected; model review did not run",
                file=sys.stderr,
            )
            return 2, qualification
        try:
            verify_gitlink_projection(GitRepositoryReader(Path.cwd(), local_only=True), projection)
        except (RepositoryEvidenceError, OSError, subprocess.TimeoutExpired) as exc:
            raise ReviewRunnerError("OCR review inputs drifted before model execution") from exc
    if state is not None and state.workspace is not None:
        workspace_review.verify_execution(state.workspace, projection, state.analysis.enabled)
        workspace_review.show_selection(
            state.workspace, qualification.selected_diff, qualification.excluded_diff
        )
    analysis_view = None
    if isolate_analysis:
        try:
            reader = GitRepositoryReader(Path.cwd(), local_only=True)
            source_projection = projection or make_gitlink_projection(
                reader, plan_review_input(reader, refs.base, refs.head)
            )
            analysis_view = prepare_analysis_view(
                reader.root,
                session_home,
                source_projection,
                policy_sha=identity.policy_sha if state is not None and not state.local else None,
            )
            production_args = [*production_args, "--repo", str(analysis_view.root)]
            isolated = _qualify_review_background(
                production_args,
                ocr_binary=ocr_binary,
                session_home=session_home,
                child_environment=analysis_view.environment,
                retain_preview=True,
                darwin_ocr=state.darwin_ocr if state is not None else None,
            )
            if isolated.preview_stdout != qualification.preview_stdout:
                raise ReviewRunnerError("Analysis preview differs from the original selection")
            analysis_view.verify()
            assert state is not None
            state.native_root = analysis_view.root
        except GitProjectionConfigError as exc:
            if state is not None and state.local and (Path.cwd() / ".git").is_file():
                state.linked_isolation = True
                state.gitlink_unqualified = bool(projection and projection.gitlink_diff)
                raise ReviewRunnerError(report_labels()["linked_isolation"]) from exc
            raise ReviewRunnerError(f"Cannot isolate Analysis: {exc}") from exc
        except (RepositoryEvidenceError, OSError, subprocess.TimeoutExpired) as exc:
            raise ReviewRunnerError("Could not verify an isolated Analysis repository") from exc
    projected = preview_environment
    if analysis_view is not None:
        projected = analysis_view.environment
    elif projection is not None:
        projected = projection.child_environment()
    elif session is not None:
        projected = session.child_environment
    if composition is not None and not (state and state.preview_only):
        if state is not None:
            state.enter("mcp-preflight")
        probe_environment = _ocr_child_environment(projected)
        if state is not None and state.analysis.enabled:
            probe_environment.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
        try:
            elapsed = verify_startup(
                composition,
                artifacts,
                analysis_view.root if analysis_view is not None else Path.cwd(),
                probe_environment,
            )
        except StartupError as exc:
            raise ReviewRunnerError(f"OCR evidence preflight failed: {exc}") from exc
        print(f"OCR evidence preflight: ready handshake_ms={elapsed}", file=sys.stderr)
    if state is not None:
        # Narrowed reuse has its own final preview. Ordinary local reviews can
        # lack the Git projection used by CI, even with a complete preview.
        selected = None
        if projection is not None:
            selected = frozenset(entry.path for entry in qualification.selected_diff)
        elif state.local and state.progress is not None:
            try:
                selected = local_reuse_session.selected_preview_paths(qualification.preview_stdout)
            except (ValueError, RecursionError):
                pass
        files = None
        if state.progress is not None and selected:
            files = FileProgress(
                session_home,
                state.native_root or Path.cwd(),
                ReviewRange(refs.base, refs.head),
                selected,
            )
        state.enter(
            "subprocess",
            native=NativeProgress(
                artifacts.action_receipt,
                len(selected) if selected is not None else None,
                state.analysis.enabled,
                files,
            ),
        )
    continuation = state.continuation if state is not None else None
    session_id = None
    if continuation is not None:
        try:
            session_id = continuation.native_session(session_home)
        except (OSError, ValueError):
            continuation.prior = None
            if session is not None:
                session.resumed.clear()
                session.reason_code = "reuse_continuation_input"
            print(
                "Local continuation could not prepare native input. Starting a full review.",
                file=sys.stderr,
            )
    if state is not None and state.preview_only:
        # Return through private-session cleanup without entering native dispatch,
        # result admission, history invalidation, or delivery.
        state.preview_result = _preview_result(state, production_args, qualification)
        return 2, qualification
    code = 2
    try:
        native_args = [
            *production_args,
            *(state.analysis.native_args() if state is not None else ()),
        ]
        child_options: dict[str, Any] = {}
        if state is not None and state.darwin_ocr is not None:
            child_options["darwin_ocr"] = state.darwin_ocr
        if state is not None and state.local:
            child_options["provider_trace"] = (session_home, ReviewRange(refs.base, refs.head))
        if projected is not None:
            child_options["child_environment"] = projected
        if analysis_view is not None:
            child_options["native_root"] = analysis_view.root
        if session is not None:
            session.begin_review()
        if session_id is not None and continuation is not None:
            code = run_review(
                result_path,
                stderr_path,
                [*native_args, "--resume", session_id],
                ocr_binary=ocr_binary,
                **child_options,
            )
            # Empty stdout and the closed native refusal prove no model work began.
            if code != 0 and _native_resume_refused(result_path, stderr_path):
                continuation.prior = None
                if session is not None:
                    session.resumed.clear()
                    session.reason_code = "reuse_continuation_changed"
                    session.begin_review()
                print("Local continuation inputs changed. Starting a full review.", file=sys.stderr)
                session_id = None
        if session_id is None:
            if status_review and identity.target_protection != "local":
                interval = freshness_interval()
                reviewed = receipt_review_identity(
                    {"schema_version": TOOLKIT_RESULT_SCHEMA_VERSION, "review": status_review}
                )
                if interval and reviewed is not None:
                    child_options["supervision"] = (
                        interval,
                        lambda: poll_review(os.environ, reviewed),
                    )
            with _plan_execution(state, child_options):
                if state is not None and state.label_job is not None:
                    try:
                        state.label_job.reserve()
                    except Unconfirmed as exc:
                        raise ReviewRunnerError(str(exc)) from exc
                if state is not None and state.gitlab_reuse:
                    gitlab_history.report_selection(state.history, state.history_unavailable)
                code = run_review(
                    result_path, stderr_path, native_args, ocr_binary=ocr_binary, **child_options
                )
        if state is not None and state.workspace is not None:
            workspace_review.verify_execution(state.workspace, projection, state.analysis.enabled)
        if analysis_view is not None:
            try:
                analysis_view.verify()
            except (RepositoryEvidenceError, OSError) as exc:
                _discard_unadmitted_result(result_path)
                raise ReviewRunnerError("Analysis repository changed during execution") from exc
    except ReuseError as exc:
        raise ReviewRunnerError(str(exc)) from exc
    finally:
        if (
            state is not None
            and state.debug is not None
            and not state.analysis.enabled
            and state.workspace is None
        ):
            state.debug.capture("raw-result.json", result_path)
            state.debug.capture("raw-stderr.log", stderr_path)
    if state is not None:
        state.observe("subprocess", "passed" if code == 0 else "failed", facts={"exit_code": code})
    return code, qualification


def _native_resume_refused(result_path: Path, stderr_path: Path) -> bool:
    """Identify an exact qualified pre-dispatch native resume refusal."""

    try:
        output = _read_bounded_artifact(result_path, limit=1, label="native continuation output")
        diagnostic = _read_bounded_artifact(
            stderr_path, limit=BACKGROUND_PREVIEW_STDERR_BYTES, label="native continuation refusal"
        )
    except (OSError, ReviewRunnerError):
        return False
    return not output and any(
        line.startswith(local_continuation.NATIVE_REFUSAL) for line in diagnostic.splitlines()
    )


def _prepare_review_output_artifacts(result_path: Path, stderr_path: Path) -> None:
    """Validate and empty public handoff artifacts before the preview gate."""

    if result_path.absolute() == stderr_path.absolute():
        raise ReviewRunnerError("result and stderr paths must be different")
    for path, label in ((result_path, "result"), (stderr_path, "stderr")):
        if path.is_symlink():
            raise ReviewRunnerError(f"{label} path must not be a symlink: {path}")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous_umask = os.umask(0o077)
    try:
        with ExitStack() as stack:
            result_file = stack.enter_context(_open_private_artifact(result_path, "result"))
            stderr_file = stack.enter_context(_open_private_artifact(stderr_path, "stderr"))
            if os.path.samestat(os.fstat(result_file.fileno()), os.fstat(stderr_file.fileno())):
                raise ReviewRunnerError("result and stderr paths must be different")
    finally:
        os.umask(previous_umask)


def _replace_rule_argument(args: list[str], old_value: str, new_value: str) -> list[str]:
    """Replace only the one parsed repository-owned OCR rule argument."""

    replaced: list[str] = []
    index = 0
    matches = 0
    while index < len(args):
        item = args[index]
        if item == "--rule":
            if index + 1 >= len(args):
                raise ReviewRunnerError("OCR option --rule requires a value")
            value = args[index + 1]
            replaced.extend((item, new_value if value == old_value else value))
            matches += value == old_value
            index += 2
            continue
        if item.startswith("--rule="):
            value = item.removeprefix("--rule=")
            replaced.append(f"--rule={new_value}" if value == old_value else item)
            matches += value == old_value
            index += 1
            continue
        replaced.append(item)
        index += 1
    if matches != 1:
        raise ReviewRunnerError("repository-owned OCR rule input is ambiguous")
    return replaced


def _repository_rule_path(value: str, root: Path) -> str | None:
    """Return a normalized in-repository rule path or None for explicit external input."""

    candidate = Path(value)
    if candidate.is_absolute():
        try:
            value = candidate.relative_to(root).as_posix()
        except ValueError:
            return None
    try:
        return normalize_repo_path(value)
    except RepositoryEvidenceError as exc:
        raise ReviewRunnerError("OCR --rule repository path is unsafe") from exc


def _record_rules_path_setup(
    reader: GitRepositoryReader,
    artifacts: EvidenceArtifacts,
    *,
    refs: ReviewRefs,
    policy_sha: str,
    repository_path: str,
    identity: ReviewIdentity,
    setup_reason: str = PROTECTED_TARGET_RULE_PATH_PENDING,
) -> bool:
    """Record only a bounded regular-blob introduction without reading source content."""

    if reader.object_at(refs.base, repository_path) is not None:
        return False
    source = reader.object_at(refs.head, repository_path)
    if source is None:
        return False
    reader.bounded_regular_blob_size(source)
    write_pre_execution_status(
        artifacts.pre_execution_status,
        PreExecutionStatus(
            schema_version=STATUS_SCHEMA,
            reason=setup_reason,
            diff_base_sha=refs.base,
            source_sha=refs.head,
            policy_sha=policy_sha,
            review=_status_review(identity),
        ),
    )
    return True


def _review_budget_failure(
    exc: EvidenceBudgetExceeded,
    refs: ReviewRefs,
    identity: ReviewIdentity,
    artifacts: EvidenceArtifacts,
    *,
    local: bool,
) -> ReviewRunnerError:
    if not local:
        write_pre_execution_status(
            artifacts.pre_execution_status,
            PreExecutionStatus(
                schema_version=EVIDENCE_BUDGET_STATUS_SCHEMA,
                reason=EVIDENCE_BUDGET_EXCEEDED,
                diff_base_sha=refs.base,
                source_sha=refs.head,
                policy_sha=identity.policy_sha,
                review=_status_review(identity),
                actual=exc.actual,
                limit=exc.limit,
                unit=exc.unit,
            ),
        )
    return ReviewRunnerError(
        f"repository evidence requires at least {exc.actual} {exc.unit}; "
        f"limit {exc.limit}. No model review was started"
    )


def _collect_run_evidence(
    refs: ReviewRefs, identity: ReviewIdentity, artifacts: EvidenceArtifacts, *, local: bool
) -> EvidenceStore:
    """Collect atomically or retain only an identity-bound hard-budget diagnosis."""

    try:
        store = collect_repository_evidence(
            base_ref=refs.base,
            head_ref=refs.head,
            policy_ref=identity.policy_sha,
            target_ref=identity.target_sha if not local else None,
            include_policy_records=local or identity.has_protected_policy,
        )
    except EvidenceBudgetExceeded as exc:
        raise _review_budget_failure(exc, refs, identity, artifacts, local=local) from exc
    store.reserved_bytes = 0
    store.reserved_records = 0
    return store


def _record_unavailable_review_identity(artifacts: EvidenceArtifacts, refs: ReviewRefs) -> None:
    """Keep an unproven provider boundary as a private, job-only outcome."""

    write_pre_execution_status(
        artifacts.pre_execution_status,
        PreExecutionStatus(
            schema_version=STATUS_SCHEMA,
            reason=REVIEW_IDENTITY_UNAVAILABLE,
            diff_base_sha=refs.base,
            source_sha=refs.head,
            policy_sha=None,
        ),
    )


def _prepare_policy_context(
    refs: ReviewRefs, ocr_args: list[str], artifacts: EvidenceArtifacts, *, local: bool = False
) -> tuple[ReviewIdentity, list[str]]:
    """Capture policy identity and selected context, then materialize rules."""

    try:
        context_mode = parse_review_context_mode(os.environ.get("OCR_REVIEW_CONTEXT_MODE"))
    except ReviewContextModeError as exc:
        raise ReviewRunnerError(str(exc)) from exc
    if local:
        try:
            validate_local_context(os.environ)
        except ValueError as exc:
            raise ReviewRunnerError(str(exc)) from exc
    reader = GitRepositoryReader(Path.cwd())
    context = None
    author_id = None
    target_protection = "local"
    snapshot = None
    if not local and not is_merge_request_environment(os.environ):
        _record_unavailable_review_identity(artifacts, refs)
        raise ReviewRunnerError(
            "GitLab merge-request identity is required; use --local for a standalone review"
        )
    if not local:
        try:
            snapshot = acquire_review_snapshot(
                os.environ,
                expected_head=refs.head,
                include_metadata=context_mode in {"metadata", "enriched"},
            )
        except GitLabMergeRequestStale as exc:
            write_pre_execution_status(
                artifacts.pre_execution_status,
                PreExecutionStatus(
                    schema_version=STATUS_SCHEMA,
                    reason=REVIEWED_REVISION_NO_LONGER_CURRENT,
                    diff_base_sha=refs.base,
                    source_sha=refs.head,
                    policy_sha=None,
                    provider="gitlab",
                    project_id=exc.project_id,
                    change_id=exc.merge_request_iid,
                ),
            )
            raise ReviewRunnerError("reviewed merge request revision is no longer current") from exc
        except GitLabMergeRequestTerminal as exc:
            lifecycle = exc.lifecycle
            write_pre_execution_status(
                artifacts.pre_execution_status,
                PreExecutionStatus(
                    schema_version=STATUS_SCHEMA,
                    reason=GITLAB_MERGE_REQUEST_TERMINAL,
                    diff_base_sha=refs.base,
                    source_sha=refs.head,
                    policy_sha=None,
                    provider="gitlab",
                    project_id=lifecycle.project_id,
                    change_id=lifecycle.merge_request_iid,
                    terminal_state=lifecycle.state,
                ),
            )
            raise ReviewRunnerError(str(exc)) from exc
        except GitLabProviderError as exc:
            _record_unavailable_review_identity(artifacts, refs)
            raise ReviewRunnerError(
                "GitLab review identity or policy authority is unavailable"
            ) from exc
        if snapshot.diff_base_sha != refs.base or snapshot.diff_head_sha != refs.head:
            write_pre_execution_status(
                artifacts.pre_execution_status,
                PreExecutionStatus(
                    schema_version=STATUS_SCHEMA,
                    reason=REVIEWED_REVISION_NO_LONGER_CURRENT,
                    diff_base_sha=refs.base,
                    source_sha=refs.head,
                    policy_sha=None,
                    provider="gitlab",
                    project_id=snapshot.project_id,
                    change_id=snapshot.merge_request_iid,
                ),
            )
            raise ReviewRunnerError(
                "reviewed refs do not match the authenticated current GitLab MR diff"
            )
        try:
            reader.fetch_commit(snapshot.target_sha)
            target_sha = reader.resolve_commit(snapshot.target_sha)
            if snapshot.policy_sha != snapshot.target_sha:
                reader.fetch_commit(snapshot.policy_sha)
            policy_sha = reader.resolve_commit(snapshot.policy_sha)
        except RepositoryEvidenceError as exc:
            _record_unavailable_review_identity(artifacts, refs)
            raise ReviewRunnerError(
                "captured GitLab target or policy object is unavailable"
            ) from exc
        context = snapshot.context
        author_id = snapshot.author_id
        target_protection = snapshot.target_protection
        if snapshot.policy_protection == "unprotected":
            if context_mode == "enriched":
                raise ReviewRunnerError(
                    "enriched review context requires a protected GitLab target branch"
                )
            if os.environ.get("OCR_REVIEW_CONTEXT_ADAPTERS_JSON") is not None:
                raise ReviewRunnerError("unprotected-target reviews do not allow context adapters")
    else:
        if context_mode in {"metadata", "enriched"}:
            raise ReviewRunnerError(
                f"{context_mode} review context requires a GitLab merge request"
            )
        policy_sha = refs.base
        target_sha = policy_sha
    identity = ReviewIdentity(
        source_sha=refs.head,
        policy_sha=policy_sha,
        mr_author_id=author_id,
        context_mode=context_mode,
        context=context,
        target_sha=target_sha,
        target_protection=target_protection,
        project_id=snapshot.project_id if snapshot is not None else None,
        merge_request_iid=snapshot.merge_request_iid if snapshot is not None else None,
        diff_base_sha=snapshot.diff_base_sha if snapshot is not None else None,
        diff_start_sha=snapshot.diff_start_sha if snapshot is not None else None,
        diff_head_sha=snapshot.diff_head_sha if snapshot is not None else None,
        diff_version_id=snapshot.diff_version_id if snapshot is not None else None,
        target_branch=snapshot.target_branch if snapshot is not None else None,
        policy_project_id=snapshot.project_id if snapshot is not None else None,
        policy_branch=snapshot.policy_branch if snapshot is not None else None,
        policy_protection=snapshot.policy_protection if snapshot is not None else None,
        protection_mode=snapshot.protection_mode if snapshot is not None else None,
        ci_job_id=os.environ.get("CI_JOB_ID") if snapshot is not None else None,
    )
    rule = _one_option(ocr_args, "--rule")
    if rule is None:
        if target_protection == "unprotected":
            raise ReviewRunnerError(
                "unprotected-target reviews require repository rules from the captured policy commit"
            )
        remove_private_artifact(artifacts.policy_rules)
        return identity, ocr_args
    repository_path = _repository_rule_path(rule, reader.root)
    if repository_path is None:
        if target_protection == "unprotected":
            raise ReviewRunnerError(
                "unprotected-target reviews require repository rules from the captured policy commit"
            )
        remove_private_artifact(artifacts.policy_rules)
        return identity, ocr_args
    try:
        content = reader.read_blob(policy_sha, repository_path)
    except RepositoryEvidenceError as exc:
        raise ReviewRunnerError("target OCR rule is unavailable or unsafe") from exc
    if content is None:
        if author_id is not None and identity.has_protected_policy:
            protected_branch_label = (
                "protected policy"
                if identity.target_protection == "unprotected"
                else "protected target"
            )
            try:
                setup_pending = _record_rules_path_setup(
                    reader,
                    artifacts,
                    refs=refs,
                    policy_sha=policy_sha,
                    repository_path=repository_path,
                    identity=identity,
                    setup_reason=(
                        PROTECTED_POLICY_RULE_PATH_PENDING
                        if identity.protection_mode == "auto"
                        and identity.target_protection == "unprotected"
                        and identity.policy_protection == "protected"
                        else PROTECTED_TARGET_RULE_PATH_PENDING
                    ),
                )
                if not setup_pending:
                    write_pre_execution_status(
                        artifacts.pre_execution_status,
                        PreExecutionStatus(
                            schema_version=RULE_MISSING_STATUS_SCHEMA,
                            reason=PROTECTED_RULE_PATH_MISSING,
                            diff_base_sha=refs.base,
                            source_sha=refs.head,
                            policy_sha=policy_sha,
                            review=_status_review(identity),
                        ),
                    )
            except (PreExecutionStatusError, OSError) as exc:
                raise ReviewRunnerError("could not persist protected Rules setup status") from exc
            except RepositoryEvidenceError as exc:
                raise ReviewRunnerError(
                    f"{protected_branch_label} OCR rule does not exist and the source candidate is unsafe"
                ) from exc
            if setup_pending:
                raise ReviewRunnerError(f"{protected_branch_label} OCR rule path setup is pending")
        authority_kind = "protected policy" if identity.has_protected_policy else "target"
        raise ReviewRunnerError(f"{authority_kind} OCR rule does not exist")
    policy_rules = artifacts.policy_rules
    write_private_bytes(policy_rules, content)
    return replace(identity, repository_rule=repository_path), _replace_rule_argument(
        ocr_args, rule, str(policy_rules)
    )


def _context_texts(context: MergeRequestContext) -> tuple[str, ...]:
    """Return only already-admitted MR metadata text for fixed recognizers."""

    values: list[str] = []
    for name in ("title", "description", "source_branch"):
        field = context.fields.get(name)
        value = field.get("value") if isinstance(field, dict) else None
        if isinstance(value, str):
            values.append(value)
    labels = context.fields.get("labels")
    label_values = labels.get("values") if isinstance(labels, dict) else None
    if isinstance(label_values, list):
        values.extend(value for value in label_values if isinstance(value, str))
    return tuple(values)


def _bounded_combined_records(
    records: list[PendingContextRecord], policy: ContextPolicy
) -> tuple[list[PendingContextRecord], set[str]]:
    """Apply aggregate units across forge and adapter records together."""

    admitted: list[PendingContextRecord] = []
    chars = bytes_count = lines = 0
    limited_sources: set[str] = set()
    for record in records:
        model = record.projections.get("model", {})
        texts: list[str] = []
        text = model.get("text")
        if isinstance(text, str):
            texts.append(text)
        remediation = model.get("remediation_thread")
        if isinstance(remediation, dict):
            root = remediation.get("root")
            root_text = root.get("text") if isinstance(root, dict) else None
            if isinstance(root_text, str):
                texts.append(root_text)
            replies = remediation.get("replies")
            if isinstance(replies, list):
                for reply in replies:
                    reply_text = reply.get("text") if isinstance(reply, dict) else None
                    if isinstance(reply_text, str):
                        texts.append(reply_text)
        ci_outcome = model.get(CI_OUTCOME_MODEL_FIELD)
        if isinstance(ci_outcome, dict):
            stack: list[object] = [ci_outcome]
            while stack:
                nested = stack.pop()
                if isinstance(nested, dict):
                    stack.extend(nested.values())
                elif isinstance(nested, list):
                    stack.extend(nested)
                elif isinstance(nested, str):
                    texts.append(nested)
        record_chars = sum(len(value) for value in texts)
        record_bytes = sum(len(value.encode()) for value in texts)
        record_lines = sum(value.count("\n") + 1 for value in texts)
        next_chars = chars + record_chars
        next_bytes = bytes_count + record_bytes
        next_lines = lines + record_lines
        if (
            len(admitted) >= policy.budgets.max_records
            or next_chars > policy.budgets.max_chars
            or next_bytes > policy.budgets.max_bytes
            or next_lines > policy.budgets.max_lines
        ):
            limited_sources.add(record.source)
            continue
        admitted.append(record)
        chars, bytes_count, lines = next_chars, next_bytes, next_lines
    return admitted, limited_sources


def _remediation_mutable_admitted(records: Sequence[ContextRecord]) -> bool:
    """Report only admitted remediation as the receipt-v8 comment-only condition."""

    return any(
        record.mutable and record.resource_class == "remediation_thread" for record in records
    )


def _prepare_enrichment(
    identity: ReviewIdentity,
    artifacts: EvidenceArtifacts,
    reader: GitRepositoryReader,
    *,
    dlp_enabled: bool = True,
    capture_history: bool = False,
) -> tuple[mcp_config.MCPContextConfig | None, EnrichmentReceipt | None]:
    """Acquire forge context; legacy references are parsed but never executed."""

    if os.environ.get("OCR_REVIEW_CONTEXT_ADAPTERS_JSON") is not None:
        raise ReviewRunnerError(
            "OCR_REVIEW_CONTEXT_ADAPTERS_JSON was removed; configure governed MCP"
        )

    if identity.limited_unprotected:
        if identity.context_mode == "enriched":
            raise ReviewRunnerError(
                "enriched review context requires a protected GitLab target branch"
            )
        if os.environ.get("OCR_REVIEW_CONTEXT_ADAPTERS_JSON") is not None:
            raise ReviewRunnerError("unprotected-target reviews do not allow context adapters")
        remove_private_artifact(artifacts.context_store)
        return None, None
    if identity.context_mode != "enriched":
        remove_private_artifact(artifacts.context_store)
        return None, None
    if identity.context is None:
        raise ReviewRunnerError("enriched review context requires validated MR metadata")
    policy = load_protected_policy(reader.read_blob, policy_sha=identity.policy_sha)
    legacy_policy = policy.schema_version != "ocr.review-context-policy/v4"
    capture_history = capture_history and dlp_enabled and not legacy_policy
    if legacy_policy:
        print(
            "OCR context policy migration v1: legacy policy consumed; references not executed",
            file=sys.stderr,
        )
    now = int(time.time())
    acquisition_deadline = time.monotonic() + policy.budgets.timeout_ms / 1000
    run_id = secrets.token_urlsafe(24)
    completeness: dict[str, str] = {}
    degradation = {"invalid": 0, "limit": 0, "unavailable": 0}
    required_degraded = False
    pending: list[PendingContextRecord] = []
    adapter_secrets: tuple[str, ...] = ()
    discussion_policy = policy.forge_discussions
    remediation_policy = policy.remediation_threads
    ci_policy = policy.ci_outcomes
    history_threads = None
    history_bot_id = None
    history_omitted = None
    history_checks = ()
    discussion_origin = ContextOrigin(
        source="forge:gitlab_discussions", adapter="gitlab", tenant="project"
    )
    remediation_origin = ContextOrigin(
        source="forge:gitlab_remediation_threads", adapter="gitlab", tenant="project"
    )
    if discussion_policy is not None or remediation_policy is not None:
        try:
            snapshot = acquire_gitlab_context(
                os.environ,
                project_id=identity.context.project_id,
                merge_request_iid=identity.context.merge_request_iid,
                source_sha=identity.source_sha,
                run_id=run_id,
                discussion_policy=discussion_policy,
                remediation_policy=remediation_policy,
                now=now,
                deadline=acquisition_deadline,
                forbidden=adapter_secrets,
                capture_history=capture_history,
            )
        except GitLabProviderError:
            for origin, source_policy in (
                (discussion_origin, discussion_policy),
                (remediation_origin, remediation_policy),
            ):
                if source_policy is None:
                    continue
                completeness[origin.source] = "unavailable"
                degradation["unavailable"] += 1
                required_degraded = required_degraded or source_policy.required
        else:
            if capture_history:
                history_threads = snapshot.history_threads
                history_bot_id = snapshot.history_bot_id
            if discussion_policy is not None and snapshot.discussions is not None:
                discussion_snapshot = snapshot.discussions
                if capture_history:
                    history_omitted = discussion_snapshot.omitted
                completeness[discussion_origin.source] = discussion_snapshot.state
                if discussion_snapshot.state != "complete":
                    if discussion_snapshot.state == "mutated":
                        degradation["invalid"] += 1
                    else:
                        if discussion_snapshot.omitted > discussion_snapshot.dlp_rejected:
                            degradation["limit"] += 1
                        degradation["invalid"] += discussion_snapshot.dlp_rejected
                    required_degraded = required_degraded or discussion_policy.required
                    required_degraded = required_degraded or discussion_snapshot.dlp_rejected > 0
                discussion_records = prepare_discussion_records(
                    discussion_snapshot.records,
                    policy=discussion_policy,
                    origin=discussion_origin,
                    expiry=now + 3_600,
                    forbidden=adapter_secrets,
                )
                if len(discussion_records) != len(discussion_snapshot.records):
                    completeness[discussion_origin.source] = "partial"
                    degradation["invalid"] += len(discussion_snapshot.records) - len(
                        discussion_records
                    )
                    # A DLP/shape rejection cannot silently make automatic approval eligible.
                    required_degraded = True
                pending.extend(discussion_records)
            if remediation_policy is not None and snapshot.remediation_threads is not None:
                remediation_snapshot = snapshot.remediation_threads
                completeness[remediation_origin.source] = remediation_snapshot.state
                if remediation_snapshot.state != "complete":
                    if remediation_snapshot.state == "mutated":
                        degradation["invalid"] += 1
                    else:
                        if remediation_snapshot.omitted > remediation_snapshot.dlp_rejected:
                            degradation["limit"] += 1
                        degradation["invalid"] += remediation_snapshot.dlp_rejected
                    required_degraded = required_degraded or remediation_policy.required
                    required_degraded = required_degraded or remediation_snapshot.dlp_rejected > 0
                remediation_records = prepare_remediation_records(
                    remediation_snapshot.records,
                    policy=remediation_policy,
                    origin=remediation_origin,
                    expiry=now + 3_600,
                    forbidden=adapter_secrets,
                )
                if len(remediation_records) != len(remediation_snapshot.records):
                    completeness[remediation_origin.source] = "partial"
                    degradation["invalid"] += len(remediation_snapshot.records) - len(
                        remediation_records
                    )
                    required_degraded = True
                pending.extend(remediation_records)
    ci_origin = "forge:ci_outcomes"
    if ci_policy is not None:
        try:
            ci_snapshot = acquire_gitlab_ci_outcomes(
                os.environ,
                project_id=identity.context.project_id,
                source_sha=identity.source_sha,
                policy=ci_policy,
                now=now,
                deadline=acquisition_deadline,
            )
        except GitLabProviderError:
            completeness[ci_origin] = "unavailable"
            degradation["unavailable"] += 1
            required_degraded = required_degraded or ci_policy.required
        else:
            if capture_history:
                history_checks = tuple(record.digest for record in ci_snapshot.records)
            completeness[ci_origin] = ci_snapshot.state
            if ci_snapshot.state != "complete":
                degradation["invalid"] += max(1, ci_snapshot.invalid)
                degradation["limit"] += int(ci_snapshot.omitted > 0)
                required_degraded = required_degraded or ci_policy.required
            ci_records = prepare_ci_outcome_records(
                ci_snapshot,
                policy=ci_policy,
                now=now,
                forbidden=adapter_secrets,
            )
            if len(ci_records) != len(ci_snapshot.records):
                completeness[ci_origin] = "partial"
                degradation["invalid"] += len(ci_snapshot.records) - len(ci_records)
                required_degraded = required_degraded or ci_policy.required
            pending.extend(ci_records)
    if policy.references:
        completeness["legacy:references"] = "unavailable"
        required_degraded = (
            any(reference.required for reference in policy.references) or required_degraded
        )
        if required_degraded:
            degradation["unavailable"] += 1
    admitted, limited_sources = _bounded_combined_records(pending, policy)
    if limited_sources:
        degradation["limit"] += 1
        required_sources = {
            f"reference:{reference.adapter}:{reference.tenant}:{reference.resource_class}"
            for reference in policy.references
            if reference.required
        }
        if policy.forge_discussions is not None and policy.forge_discussions.required:
            required_sources.add("forge:gitlab_discussions")
        if policy.remediation_threads is not None and policy.remediation_threads.required:
            required_sources.add("forge:gitlab_remediation_threads")
        if policy.ci_outcomes is not None and policy.ci_outcomes.required:
            required_sources.add("forge:ci_outcomes")
        required_degraded = required_degraded or bool(limited_sources & required_sources)
        for source in limited_sources:
            completeness[source] = "partial"
    store_expiry = max((record.expiry for record in admitted), default=now + 3_600)
    context_store = ContextStore.commit(
        artifacts.context_store,
        run_id=run_id,
        policy_digest=policy.digest,
        completeness=completeness,
        records=admitted,
        created_at=now,
        expiry=store_expiry,
    )
    forbidden_values: list[str] = []
    forbidden_sources = [ForbiddenValue(v, "operator_secret") for v in adapter_secrets]
    for record in context_store.records:
        # This closed projection contains policy selectors and typed outcome metadata.
        # The provider adapter admits no free-text excerpt from the CI job.
        if record.resource_class == "ci_outcome":
            continue
        source_class = (
            "remediation_threads"
            if record.resource_class == "remediation_thread"
            else "forge_discussions"
            if record.source.startswith("forge:")
            else "external_context"
        )
        published = record.projections["publish"]
        for field, value in record.projections["model"].items():
            if field in published:
                continue
            stack: list[tuple[object, tuple[str, ...]]] = [(value, ())]
            while stack:
                nested, path = stack.pop()
                if isinstance(nested, dict):
                    stack.extend(
                        (item, (*path, key if isinstance(key, str) else "<non-string>"))
                        for key, item in nested.items()
                    )
                elif isinstance(nested, list):
                    stack.extend((item, path) for item in nested)
                elif isinstance(nested, str) and nested:
                    if (
                        source_class == "remediation_threads"
                        and field == "remediation_thread"
                        and (
                            (
                                path == ("anchor_state",)
                                and nested in {"current", "outdated", "unpositioned"}
                            )
                            or (path == ("completeness",) and nested in {"complete", "partial"})
                            or (
                                path == ("replies", "author_class")
                                and nested in {"user", "automation"}
                            )
                        )
                    ):
                        # These fixed broker labels describe structure, not protected source text.
                        continue
                    forbidden_values.append(nested)
                    forbidden_sources.append(ForbiddenValue(nested, source_class))
    forbidden = (*adapter_secrets, *forbidden_values)
    ci_hints: dict[str, int] = {}
    for record in context_store.records:
        model = record.projections["model"].get(CI_OUTCOME_MODEL_FIELD)
        if not isinstance(model, dict):
            continue
        status = model.get("status")
        requirement = model.get("requirement")
        if isinstance(status, str) and isinstance(requirement, str):
            key = f"{requirement}_{status}"
            ci_hints[key] = ci_hints.get(key, 0) + 1
    receipt = EnrichmentReceipt(
        policy_digest=policy.digest,
        completeness=dict(sorted(completeness.items())),
        degradation_counts=dict(sorted(degradation.items())),
        required_degraded=required_degraded,
        mutable_admitted=_remediation_mutable_admitted(context_store.records),
        forbidden_publication=forbidden,
        forbidden_sources=tuple(forbidden_sources),
        legacy_policy=legacy_policy,
        bootstrap_hints=dict(sorted(ci_hints.items())),
        history_threads=history_threads,
        history_bot_id=history_bot_id,
        history_omitted=history_omitted,
        history_run_id=run_id if capture_history else None,
        history_policy=policy if capture_history else None,
        history_checks=history_checks,
    )
    return (
        mcp_config.MCPContextConfig(
            store_path=str(artifacts.context_store.resolve()),
            run_id=run_id,
            policy_digest=policy.digest,
            dlp_enabled=dlp_enabled,
        ),
        receipt,
    )


def _remove_ephemeral_review_artifacts(artifacts: EvidenceArtifacts) -> None:
    """Remove ephemeral inputs for every run while preserving static handoff state."""

    cleanup_error: OSError | None = None
    for path in (
        artifacts.store,
        artifacts.bootstrap,
        artifacts.policy_rules,
        artifacts.context_store,
        artifacts.action_receipt,
        artifacts.action_receipt_lock,
    ):
        try:
            remove_private_artifact(path)
        except OSError as exc:
            cleanup_error = cleanup_error or exc
    _remove_optional_diagram_artifacts(artifacts)
    if cleanup_error is not None:
        raise cleanup_error


def _remove_optional_diagram_artifacts(artifacts: EvidenceArtifacts) -> None:
    """Optional output cleanup must not change mandatory review delivery."""

    for path in (artifacts.diagram, artifacts.diagram_lock):
        try:
            remove_private_artifact(path)
        except Exception:
            diagram_warning()


@contextmanager
def _analysis_directory() -> Iterator[Path]:
    """Keep termination guarded until the last native Analysis byte is removed."""

    previous_mask = None
    previous_handlers = _install_termination_handlers()
    try:
        with tempfile.TemporaryDirectory(prefix="ocr-analysis-") as name:
            try:
                yield Path(name)
            finally:
                previous_mask = _block_termination_signals()
    finally:
        _restore_termination_handlers(previous_handlers)
        _restore_signal_mask(previous_mask)


def _save_local_history(state: ReviewRunState, code: int) -> bool:
    """Update history after delivery and return whether a retry checkpoint was saved."""

    checkpoint = state.continuation
    if checkpoint is None and state.obsolete_checkpoint is None and state.reuse_session is None:
        return False
    if state.history_binding is None:
        state.history_save = "auth_unverified"
        print(report_labels()["history_auth_unverified"], file=sys.stderr)
        return False
    store, original = state.history_binding
    try:
        current = (
            state.registration.current()
            if state.registration is not None
            else local_continuation.operator_auth_scope(store)
        )
    except (OSError, ValueError):
        state.history_save = "auth_unverified"
        print(report_labels()["history_auth_unverified"], file=sys.stderr)
        return False
    if current != original:
        state.history_save = "registration_changed" if state.registration else "auth_changed"
        print(report_labels()["history_" + state.history_save], file=sys.stderr)
        return False

    if state.obsolete_checkpoint is not None and code == 0 and state.result_admitted:
        state.obsolete_checkpoint.settled = True
        state.obsolete_checkpoint.save()
    saved = checkpoint.save() if checkpoint is not None else False
    if saved and checkpoint is not None:
        print(
            f"Local continuation checkpoint directory: {str(checkpoint.path.parent)!a}",
            file=sys.stderr,
        )
    if state.reuse_session is not None:
        state.history_save = state.reuse_session.save(
            checkpoint_digest=checkpoint.pending.digest(checkpoint.scope)
            if saved and checkpoint is not None and checkpoint.pending is not None
            else ""
        )
    return saved


def _report_history_save(
    outcome: str,
    result: Path,
    result_identity: os.stat_result | None,
    markdown: Path,
    original: os.stat_result,
    delivery: FreshLocalOutputs | None,
) -> None:
    """Confirm persistence independently of admission, Analysis and retry hints."""

    labels = report_labels()
    message = labels["history_outcome"].format(outcome=labels["history_" + outcome])
    if delivery is not None:
        result, markdown = delivery.outputs["result"], delivery.outputs["report"]
        original = delivery.delivered["report"]

    def update(payload: dict[str, Any]) -> dict[str, Any]:
        reuse_payload = payload.get(REUSE_RESULT_KEY)
        if not isinstance(reuse_payload, dict) or reuse_payload.get("history_save") != PENDING_SAVE:
            raise ValueError("no reserved history field")
        reuse_payload["history_save"] = outcome
        return payload

    try:
        if delivery is not None:
            delivery.verify()
        append_history_outcome(markdown, original, message)
    except (OSError, ValueError):
        print(labels["history_report_failed"], file=sys.stderr)
    try:
        if delivery is not None:
            delivery.verify()
            result_identity = delivery.delivered.get("result")
        if result_identity is None:
            raise ValueError("no delivered result")
        identity = ResultReplacement(result_identity)
        try:
            transform_ocr_result(result, update, identity=identity)
        finally:
            if delivery is not None and identity.replacement is not None:
                delivery.delivered["result"] = identity.replacement
    except (OSError, ValueError, OcrResultMalformed, OcrResultMissing, OcrResultTooLarge):
        print(labels["history_result_failed"], file=sys.stderr)


def run_evidence_review(
    result_path: Path,
    stderr_path: Path,
    ocr_args: list[str],
    *,
    local: bool = False,
    report_path: Path | None = None,
    debug_dir: Path | None = None,
    continue_local: bool = False,
    group_reuse: bool = False,
    reuse: bool = False,
    workspace: WorkspaceRange | None = None,
    plan_path: str | None = None,
    delivery: FreshLocalOutputs | None = None,
    preview: list[Preview] | None = None,
) -> int:
    """Run the review and deliver an admitted local report or a closed failure summary."""

    if preview is not None and (
        not local or debug_dir or delivery or continue_local or group_reuse or report_path
    ):
        raise ReviewRunnerError("Preview requires a standalone local source")
    if workspace is not None and (not local or reuse or continue_local or group_reuse):
        raise ReviewRunnerError("Workspace review is local and does not support reuse")
    if reuse and not local and not is_merge_request_environment(os.environ):
        raise ReviewRunnerError("--reuse requires --local or a GitLab merge request")
    if (continue_local or group_reuse) and not local:
        raise ReviewRunnerError("Recovery requires local review")
    if continue_local and group_reuse:
        raise ReviewRunnerError("local continuation and group-only reuse are mutually exclusive")
    state = ReviewRunState(
        local=local,
        preview_only=preview is not None,
        workspace=workspace,
        continue_local=continue_local,
        group_reuse=group_reuse or (reuse and local),
        reuse=reuse and local,
        gitlab_reuse=reuse and not local,
    )
    report_destination: Path | None = None
    local_input_error: ReviewRunnerError | None = None
    review_lock = ExitStack()
    try:
        try:
            state.diagram_mode = parse_diagram_mode(
                os.environ.get("OCR_REVIEW_DIAGRAM_MODE"), local=local
            )
        except DiagramError as exc:
            raise ReviewRunnerError(str(exc)) from exc
        if local:
            # Local-only context refusal precedes even private artifact I/O.
            try:
                validate_local_context(os.environ)
            except ValueError as exc:
                raise ReviewRunnerError(str(exc)) from exc
        destination = (report_path or Path(str(result_path) + ".md")) if local else None
        output_paths = tuple(
            path
            for path in (result_path, stderr_path, destination, debug_dir if local else None)
            if path is not None
        )
        if plan_path is not None:
            try:
                remaining, requested = review_analysis.extract_options(
                    ocr_args, os.environ, local=local
                )
                if local_chatgpt.auth_mode(os.environ, local=local) != "api-key":
                    raise ValueError("--plan requires API authentication")
                if any(arg.partition("=")[0] in ("--model", "--provider") for arg in remaining):
                    raise ValueError("--plan requires the configured provider and model")
                if requested.label:
                    state.label_plan = plan_path
                else:
                    state.plan = capture_plan(
                        plan_path,
                        explicit_analysis=requested.enabled
                        and any(arg.partition("=")[0] == "--analysis" for arg in ocr_args),
                    )
                if Path(plan_path).resolve() in (output.resolve() for output in output_paths):
                    raise ValueError("Analysis plan must be separate from review outputs")
            except (OSError, ValueError) as exc:
                raise ReviewRunnerError(str(exc)) from exc
        if workspace is not None:
            try:
                review_lock.enter_context(workspace_review.execution(workspace, output_paths))
                ocr_args = workspace_review.review_args(workspace, ocr_args)
            except (OSError, ValueError) as exc:
                raise ReviewRunnerError("Workspace inputs or outputs are unsafe") from exc
        try:
            artifacts = repository_artifacts()
        except (OSError, RuntimeError) as exc:
            raise ReviewRunnerNoHandoff("OCR private pre-execution state is unsafe") from exc
        try:
            outputs = [path.resolve() for path in output_paths]
        except (OSError, ValueError, RuntimeError) as exc:
            raise ReviewRunnerNoHandoff("OCR output destination is unavailable or unsafe") from exc
        if any(
            path.is_relative_to(artifacts.private_root)
            for path in (*outputs, *(Path(os.path.abspath(path)) for path in output_paths))
        ):
            raise ReviewRunnerNoHandoff("OCR outputs must be outside private working artifacts")
        try:
            review_lock.enter_context(locked_review_run(artifacts))
            if state.preview_only:
                scratch = review_lock.enter_context(_analysis_directory()).resolve(strict=True)
                artifacts = replace(repository_artifacts(scratch), root=artifacts.root)
                result_path, stderr_path = scratch / "result.json", scratch / "stderr"
            else:
                remove_private_artifact(artifacts.pre_execution_status)
        except ReviewRunBusy as exc:
            # This process owns no review artifacts. A failure report at the
            # caller's shared destination could preempt the active review.
            report_destination = None
            raise ReviewRunnerBusy("another review is already running in this repository") from exc
        except (OSError, RuntimeError) as exc:
            report_destination = None
            raise ReviewRunnerNoHandoff("OCR private pre-execution state is unsafe") from exc
        if local:
            assert destination is not None
            try:
                state_directory = Path.home().resolve() / local_continuation.STATE_DIRECTORY.parent
                reuse_cache = artifacts.root / LEGACY_ARTIFACT_DIRECTORY / REUSE_CACHE_NAME
                if any(path.is_relative_to(state_directory) for path in outputs):
                    raise ReviewRunnerError("local outputs must be outside private review state")
                if any(path.is_relative_to(reuse_cache) for path in outputs):
                    raise ReviewRunnerError("local outputs must be separate from reuse state")
            except (OSError, ValueError, RuntimeError) as exc:
                raise ReviewRunnerError(
                    "local output destination is unavailable or unsafe"
                ) from exc
            try:
                ocr_args = _local_review_options(ocr_args)
                try:
                    if not state.preview_only:
                        prepare_local_report_path(
                            destination, other_outputs=(result_path, stderr_path)
                        )
                except (OSError, ValueError, RuntimeError) as exc:
                    raise ReviewRunnerError(
                        "local report destination is unavailable or unsafe"
                    ) from exc
                if delivery is not None:
                    # Native execution may reopen or truncate its own files. Give it
                    # only private scratch names, never the caller's fresh names.
                    scratch = review_lock.enter_context(_analysis_directory()).resolve(strict=True)
                    result_path, stderr_path = scratch / "result.json", scratch / "stderr"
                    report_destination = scratch / "review.md"
                else:
                    report_destination = destination
            except ReviewRunnerError as exc:
                if debug_dir is None:
                    raise
                # A requested debug journal records early local refusal only
                # after this run has safely claimed the private handoff.
                local_input_error = exc
        if debug_dir is not None:
            if not local:
                raise ReviewRunnerError("--debug-dir requires --local")
            try:
                state.debug = DebugBundle(
                    debug_dir,
                    other_outputs=(
                        result_path,
                        stderr_path,
                        report_path or Path(str(result_path) + ".md"),
                    ),
                )
                state.debug.flush()
            except (OSError, ValueError, RuntimeError) as exc:
                raise ReviewRunnerError("debug directory could not be prepared safely") from exc
        if local_input_error is not None:
            raise local_input_error
        try:
            mode = local_chatgpt.auth_mode(os.environ, local=local)
            if mode == "chatgpt":
                local_chatgpt.provider_entry(os.environ)
                if any(
                    argument == "--provider" or argument.startswith("--provider=")
                    for argument in ocr_args
                ):
                    raise local_chatgpt.LocalChatGPTError(
                        "--provider cannot override explicit ChatGPT authentication"
                    )
        except local_chatgpt.LocalChatGPTError as exc:
            raise ReviewRunnerError(str(exc)) from exc
        try:
            dlp_enabled = resolve_dlp_enabled(os.environ)
        except ValueError as exc:
            raise ReviewRunnerError(str(exc)) from exc
        if not dlp_enabled:
            print(
                "WARNING: OCR DLP IS DISABLED by OCR_DLP_ENABLED. Sensitive context or "
                "model output may be sent to configured services and written to local or "
                "GitLab output; automatic approval is blocked for this run.",
                file=sys.stderr,
            )
        try:
            enabled = progress_enabled(os.environ.get("OCR_REVIEW_PROGRESS", ""))
        except ValueError as exc:
            raise ReviewRunnerError(str(exc)) from exc
        if enabled and not state.preview_only:
            state.progress = ReviewProgress(sys.stderr)
            state.progress.start()
        if report_path is not None and not local:
            raise ReviewRunnerError("--report requires --local")
        try:
            ocr_args, state.analysis = review_analysis.extract_options(
                ocr_args, os.environ, local=local
            )
            ocr_args, state.limits = resolve_review_limits(ocr_args, os.environ)
        except ValueError as exc:
            raise ReviewRunnerError(str(exc)) from exc
        for flag, limit in (
            ("--max-tools", state.limits.tools),
            ("--max-tokens-budget", state.limits.budget),
        ):
            if limit.overrides_environment:
                print(f"Warning: {flag} overrides {REVIEW_LIMIT_OPTIONS[flag]}", file=sys.stderr)
        if state.analysis.policy is not None:
            _advise_analysis(state, ocr_args)
        if state.analysis.enabled and continue_local:
            raise ReviewRunnerError("Native continuation is unavailable with --analysis")
        if local and state.analysis.enabled:
            budget = state.limits.budget.value
            if budget:
                state.primary_budget = str(budget)
                print(
                    report_labels()["reuse_budget_notice"],
                    file=sys.stderr,
                )
        if state.analysis.enabled and state.group_reuse:
            print(
                report_labels()["reuse_analysis_full"],
                file=sys.stderr,
            )
        execution_result, execution_stderr = result_path, stderr_path
        if workspace is not None:
            execution_result = artifacts.directory / "workspace-native.json"
            execution_stderr = artifacts.directory / "workspace-stderr"
        elif state.analysis.enabled or state.analysis.label:
            formats = _review_format_values(ocr_args)
            if any(value != "json" for value in formats):
                raise ReviewRunnerError("Analysis requires --format json")
            if not formats:
                ocr_args = [*ocr_args, "--format", "json"]
            _prepare_review_output_artifacts(result_path, stderr_path)
            directory = review_lock.enter_context(_analysis_directory())
            execution_result, execution_stderr = directory / "result.json", directory / "stderr"
        with dlp_mode(dlp_enabled):
            code = _run_evidence_review(
                execution_result,
                execution_stderr,
                ocr_args,
                artifacts=artifacts,
                state=state,
                dlp_enabled=dlp_enabled,
            )
        if state.stopped is not None:
            if state.stopped == "target_head_changed" and state.label_job is None:
                raise RetryTargetReview()
            return 1
        if preview is not None:
            if state.preview_result is None:
                raise ReviewRunnerError("No verified workload")
            preview.append(state.preview_result)
            return 0
        admitted: bytes | None = None
        if (
            state.analysis.enabled or state.analysis.label or workspace is not None
        ) and state.result_admitted:
            admitted = _read_bounded_artifact(
                execution_result, limit=max_result_bytes(), label="admitted review result"
            )
        elif state.label_job is not None and (
            state.label_job.recovery or state.label_job.reservation
        ):
            admitted = state.label_job.handoff(state.provider_failure)
        elif (
            state.analysis.enabled or state.analysis.label or workspace is not None
        ) and state.provider_failure is not None:
            admitted = json.dumps(
                {
                    "schema_version": CLOSED_PROVIDER_FAILURE_SCHEMA,
                    "reason": state.provider_failure.value,
                }
            ).encode("utf-8")
        analysis_output = None
        if state.analysis.enabled and state.result_admitted and admitted is not None:
            analysis_output = json.loads(admitted).get(review_analysis.PRIVATE_RESULT_KEY)
        if state.analysis.enabled and state.debug is not None:
            state.debug.analysis_outcome(analysis_output)
        if workspace is not None:
            try:
                # Keep native traces inside the lease. Only a bounded, redacted
                # diagnostic can leave an ordinary workspace run.
                diagnostic = "" if state.analysis.enabled else read_stderr_excerpt(execution_stderr)
                publish_private_text(stderr_path, lambda stream: stream.write(diagnostic))
                workspace_review.publish_result(
                    result_path, workspace, json.loads(admitted) if admitted else None
                )
            except (OSError, ValueError) as exc:
                raise ReviewRunnerError("Private workspace result could not be delivered") from exc
        elif admitted is not None:
            try:
                write_private_bytes(result_path, admitted)
            except OSError as exc:
                _discard_unadmitted_result(result_path)
                raise ReviewRunnerError("admitted Analysis result could not be delivered") from exc
        if local:
            if code == 0 and state.report is None:
                raise ReviewRunnerError("local review did not produce an admitted report")
            report = (
                state.report
                if state.report is not None
                else failed_report(
                    state.stage,
                    reviewed_sha=state.reviewed_sha,
                    repository_coverage=state.repository_coverage,
                    gitlink_unqualified=state.gitlink_unqualified,
                    linked_isolation=state.linked_isolation,
                    analysis_failure=state.analysis_failure,
                )
            )
            assert report is not None
            if state.debug is not None and state.report is None:
                state.debug.case["review"] = {"status": report.outcome.status}
            if workspace is not None:
                report = replace(report, workspace_base=workspace.base)
            state.enter("reporting")
            record_save = (
                state.reuse and report.reuse is not None and bool(report.reuse.history_reason)
            )
            result_identity = None
            if record_save and delivery is None and state.result_admitted:
                with suppress(OSError):
                    result_identity = result_path.lstat()
            try:
                assert report_destination is not None
                if state.analysis.enabled or state.advice is not None:
                    report_identity = publish_local_report(
                        report,
                        report_destination,
                        _local_analysis_section(state, analysis_output),
                    )
                    if state.debug is not None:
                        state.debug.capture_parts("summary.md", local_report_parts(report))
                else:
                    report_identity = publish_local_report(report, report_destination)
                if state.debug is not None and not state.analysis.enabled:
                    state.debug.capture("summary.md", report_destination)
                if delivery is not None:
                    delivery.publish(result_path, stderr_path, report_destination)
            except (OSError, ValueError) as exc:
                failure = failed_report("reporting")
                if state.debug is not None:
                    state.debug.capture_parts("summary.md", local_report_parts(failure))
                try:
                    write_local_report(failure, sys.stdout)
                except (OSError, ValueError):
                    pass
                raise ReviewRunnerError("local report artifact output failed") from exc
            try:
                write_local_report(report, sys.stdout)
                if state.analysis.enabled:
                    labels = report_labels()
                    print(
                        labels["local_output"].format(
                            title=labels["local_title"],
                            status=review_analysis.describe(analysis_output, labels),
                            path=ascii(str(destination)),
                        )
                    )
            except (OSError, ValueError) as exc:
                raise ReviewRunnerError("local report output failed") from exc
            state.observe("reporting", "passed", facts={"report_artifact": True, "console": True})
            saved = _save_local_history(state, code)
            if record_save:
                _report_history_save(
                    state.history_save,
                    result_path,
                    result_identity,
                    report_destination,
                    report_identity,
                    delivery,
                )
            if code == 0 and report.reuse is not None and report.reuse.incomplete:
                code = 1
            if state.rate_limited:
                if saved and state.reuse:
                    print(
                        report_labels()["reuse_rate_retry"],
                        file=sys.stderr,
                    )
                elif (
                    workspace is None
                    and not state.continue_local
                    and not state.analysis.enabled
                    and not state.group_reuse
                ):
                    print(
                        report_labels()["reuse_rate_hint"],
                        file=sys.stderr,
                    )
        return code
    except Exception as exc:
        if state.preview_only:
            raise
        budget = exc.__cause__
        facts = (
            {
                "reason": EVIDENCE_BUDGET_EXCEEDED,
                "unit": budget.unit,
                "actual": budget.actual,
                "limit": budget.limit,
            }
            if state.stage == "evidence" and isinstance(budget, EvidenceBudgetExceeded)
            else None
        )
        state.observe(state.stage, "failed", facts=facts)
        if state.debug is not None:
            state.debug.case.setdefault("review", {"status": "failed"})
            if isinstance(exc, ReuseRefused):
                state.debug.case["reuse_refusal"] = asdict(exc.decision)
        if local and state.stage != "reporting":
            failure = failed_report(
                "preview" if isinstance(exc, ReuseRefused) else state.stage,
                reviewed_sha=state.reviewed_sha,
                linked_isolation=state.linked_isolation,
                gitlink_unqualified=state.gitlink_unqualified,
            )
            if isinstance(exc, ReuseRefused):
                failure = replace(failure, reuse_refusal=exc.decision)
            if workspace is not None:
                failure = replace(failure, workspace_base=workspace.base)
                if report_destination is not None:
                    try:
                        if not os.path.lexists(result_path):
                            workspace_review.publish_result(result_path, workspace, None)
                        if not os.path.lexists(stderr_path):
                            publish_private_text(
                                stderr_path,
                                lambda stream: stream.write(
                                    f"Workspace stopped at {state.stage}.\n"
                                ),
                            )
                    except (OSError, ValueError, ReviewRunnerError):
                        print("Private workspace failure result unavailable.", file=sys.stderr)
            artifact_delivered = False
            console_delivered = False
            if state.debug is not None:
                state.debug.capture_parts("summary.md", local_report_parts(failure))
            if report_destination is not None:
                try:
                    publish_local_report(
                        failure,
                        report_destination,
                        _local_analysis_section(state, None),
                    )
                    if delivery is not None:
                        delivery.publish(result_path, stderr_path, report_destination)
                    artifact_delivered = True
                    if state.debug is not None and not state.analysis.enabled:
                        state.debug.capture("summary.md", report_destination)
                except (OSError, ValueError):
                    try:
                        print("Local failure report artifact output failed.", file=sys.stderr)
                    except (OSError, ValueError):
                        pass
            try:
                write_local_report(failure, sys.stdout)
                if state.analysis.enabled:
                    labels = report_labels()
                    status = review_analysis.describe(None, labels)
                    print(
                        labels["local_output" if artifact_delivered else "local_no_report"].format(
                            title=labels["local_title"],
                            status=status,
                            path=ascii(str(destination)),
                        )
                    )
                console_delivered = True
            except (OSError, ValueError):
                try:
                    print("Local failure summary output failed.", file=sys.stderr)
                except (OSError, ValueError):
                    pass
            state.observe(
                "reporting",
                "passed"
                if console_delivered and (report_destination is None or artifact_delivered)
                else "failed",
                facts={"report_artifact": artifact_delivered, "console": console_delivered},
            )
        raise
    finally:
        try:
            if state.progress is not None:
                state.progress.close()
            if state.debug is not None:
                try:
                    if state.report is not None and not state.analysis.enabled:
                        state.debug.capture("safe-result.json", result_path)
                    state.debug.flush(complete=True)
                except (OSError, ValueError):
                    try:
                        print("Local debug journal output failed.", file=sys.stderr)
                    except (OSError, ValueError):
                        pass
                finally:
                    state.debug.close()
        finally:
            review_lock.close()


def _local_review_options(args: list[str]) -> list[str]:
    """Require JSON/agent output and refuse competing local execution inputs."""

    for option in ("--repo", "--resume", "--background", "--background-file"):
        if _option_values(args, option):
            raise ReviewRunnerError(f"{option} is not supported by standalone local review")
    if any(arg.startswith(("-b", "-B")) and not arg.startswith("--") for arg in args):
        raise ReviewRunnerError("local review background is managed by the toolkit")
    if any(value != "json" for value in _review_format_values(args)):
        raise ReviewRunnerError("local review requires --format json")
    if any(value != "agent" for value in _option_values(args, "--audience")):
        raise ReviewRunnerError("local review requires --audience agent")
    return [*args, "--format", "json", "--audience", "agent"]


def _local_analysis_section(state: ReviewRunState, output: object) -> str:
    parts = []
    if state.advice is not None:
        labels = report_labels()
        parts.append("## " + labels["advice_title"] + "\n\n" + state.advice.describe(labels) + "\n")
    if state.analysis.enabled:
        parts.append(review_analysis.markdown_section(output, budget=state.analysis.budget))
    return "\n".join(parts)


def _resolve_review_input(ocr_args: list[str]) -> ReviewRefs:
    try:
        return _immutable_review_refs(_review_refs(ocr_args))
    except ShallowAncestryUnavailable as exc:
        raise ReviewRunnerError(
            "immutable review range could not be proved in a shallow repository; "
            "fetch sufficient history before review"
        ) from exc
    except RepositoryEvidenceError as exc:
        raise ReviewRunnerError(
            "immutable review range could not be proved; require resolvable commits "
            "with base an ancestor of head"
        ) from exc


def _advise_analysis(state: ReviewRunState, ocr_args: list[str]) -> None:
    """Resolve once under the review lock. Do not follow a moved ref after advice."""
    policy = state.analysis.policy
    assert policy is not None and state.local
    state.enter("identity")
    refs = state.advised_refs = _resolve_review_input(ocr_args)
    try:
        reader = GitRepositoryReader(Path.cwd(), local_only=True)
        state.advised_input = plan_review_input(reader, refs.base, refs.head)
        advice = analysis_advice.assess(reader, state.advised_input)
    except (RepositoryEvidenceError, OSError, subprocess.TimeoutExpired):
        # The main review still performs its mandatory qualification.
        advice = analysis_advice.Advice()
    state.advice = analysis_advice.Decision(
        advice, policy, state.analysis.budget, state.group_reuse
    )
    state.analysis = replace(state.analysis, enabled=state.advice.run_analysis)
    print(state.advice.describe(), file=sys.stderr)


def _run_evidence_review(
    result_path: Path,
    stderr_path: Path,
    ocr_args: list[str],
    *,
    artifacts: EvidenceArtifacts,
    state: ReviewRunState,
    dlp_enabled: bool,
) -> int:
    """Prepare private evidence and run OCR through the composed MCP context."""

    native_store = None
    native_binary = None
    native_version: str | None = None
    try:
        chatgpt = local_chatgpt.auth_mode(os.environ, local=state.local) == "chatgpt"
        if state.debug is not None:
            state.debug.case.update(
                auth="chatgpt" if chatgpt else "api-key",
                workspace=state.workspace is not None,
                reuse=state.reuse,
                analysis_requested=state.analysis.enabled,
                plan_requested=state.plan is not None,
            )
            if state.analysis.enabled:
                state.debug.case["analysis_budget"] = state.analysis.budget
        if chatgpt:
            local_chatgpt.provider_entry(os.environ)
        if (
            chatgpt
            or state.preview_only
            or state.analysis.enabled
            or state.analysis.label
            or state.continue_local
            or state.group_reuse
            or state.workspace is not None
        ):
            native_binary = _resolve_ocr_binary()
            if state.workspace is not None and Path(native_binary).is_relative_to(
                state.workspace.source
            ):
                raise ReviewRunnerError(
                    "Workspace OCR executable must be outside the source repository"
                )
            if sys.platform == "darwin" and (state.continue_local or state.group_reuse):
                if not DarwinOCR.available():
                    raise ReviewRunnerError(
                        "Protected local OCR launch requires macOS 14.4 or newer and the toolkit macOS dependencies"
                    )
                state.darwin_ocr = DarwinOCR.identify(native_binary)
                if state.darwin_ocr is None:
                    raise ReviewRunnerError(
                        "Local recovery requires an official Darwin OCR asset with a launch requirement. "
                        "Install an asset from the compatibility guide, or request a full review."
                    )
                try:
                    state.darwin_ocr.verify_host()
                except OSError as exc:
                    raise ReviewRunnerError(str(exc)) from exc
                except subprocess.TimeoutExpired as exc:
                    raise ReviewRunnerError(
                        "Timed out confirming macOS launch constraint enforcement."
                    ) from exc
                native_version = state.darwin_ocr.version
            else:
                native_version = preflight.validate_ocr_binary(
                    executable=native_binary, announce=False
                )
        if chatgpt and native_version is not None:
            local_chatgpt.require_supported_version(native_version)
            if os.environ.get("OCR_HOME") and native_binary is not None:
                local_chatgpt.verify_storage_override(
                    native_binary,
                    **({"guard": state.darwin_ocr} if state.darwin_ocr is not None else {}),
                )
            native_store = local_chatgpt.native_store(os.environ)
        if state.analysis.enabled and not supports_native_capability(native_version, "analysis"):
            raise ReviewRunnerError("installed OCR lacks qualified Behavior/Impact Analysis")
        if state.plan is not None:
            if not state.analysis.enabled or not supports_plan(native_version):
                raise ReviewRunnerError(
                    "--plan requires explicit Analysis with a plan-qualified OCR release"
                )
            state.plan_version = native_version
    except (local_chatgpt.LocalChatGPTError, preflight.PreflightError) as exc:
        raise ReviewRunnerError(str(exc)) from exc
    try:
        prepare_artifact_directory(artifacts)
        _remove_ephemeral_review_artifacts(artifacts)
    except OSError as exc:
        raise ReviewRunnerError("OCR private pre-execution state is unsafe") from exc
    state.enter("identity")
    refs = state.advised_refs or _resolve_review_input(ocr_args)
    state.reviewed_sha = refs.head
    effective_range = ReviewRange(refs.base, refs.head)
    if not state.local and not is_merge_request_environment(os.environ):
        _record_unavailable_review_identity(artifacts, refs)
        raise ReviewRunnerError(
            "GitLab merge-request identity is required; use --local for a standalone review"
        )
    if not state.local:
        try:
            validate_detached_merge_request_pipeline(os.environ, expected_source_sha=refs.head)
        except ValueError as exc:
            _record_unavailable_review_identity(artifacts, refs)
            raise ReviewRunnerError(str(exc)) from exc
    _reject_owned_review_options(ocr_args)
    _prepare_review_output_artifacts(result_path, stderr_path)
    print("OCR evidence preflight: collecting immutable review refs", file=sys.stderr)
    previous_home = os.environ.get("HOME")
    operator_home = Path.home() if state.continue_local or state.group_reuse else None
    session_home = Path(
        tempfile.mkdtemp(
            prefix="ocr-toolkit-session-",
            dir=state.workspace.root.parent if state.workspace is not None else None,
        )
    )
    session_home.chmod(0o700)
    previous_ocr_home = os.environ.pop("OCR_HOME", None)
    os.environ["HOME"] = str(session_home)
    cleanup_error: OSError | None = None
    exit_code = 2
    enrichment: EnrichmentReceipt | None = None
    usage: dict[str, int] = {}
    publication_filtered = False
    publication: dict[str, object] = {"state": "passed"}
    evidence_action_counts: dict[str, dict[str, int]] | None = None
    review_runtime: dict[str, Any] | None = None
    background_qualification = BackgroundQualification()
    gateway = None
    federation_forbidden: tuple[ForbiddenValue, ...] = ()
    diagram_execution: DiagramExecution | None = None
    previous_handlers = _install_termination_handlers()
    try:
        try:
            state.enter("configuration")
            configured_model = _write_isolated_runtime_config(
                **(
                    {"qualified_version": state.darwin_ocr.version}
                    if state.darwin_ocr is not None
                    else {}
                ),
                **({"debug": state.debug} if state.debug is not None else {}),
                **({"local": True} if native_store is not None else {}),
            )
            if state.preview_only and read_ocr_config().get("telemetry", {}).get("enabled"):
                raise ReviewRunnerError("Preview does not allow external telemetry")
            if native_store is not None and not state.preview_only:
                try:
                    local_chatgpt.link_native_store(native_store, session_home)
                except local_chatgpt.LocalChatGPTError as exc:
                    raise ReviewRunnerError(str(exc)) from exc
            state.enter("identity")
            identity, effective_ocr_args = _prepare_policy_context(
                refs, ocr_args, artifacts, **({"local": True} if state.local else {})
            )
            if state.analysis.label:
                try:
                    state.label_job = analysis_job.LabelJob.select(_status_review(identity))
                    if state.label_job is not None:
                        if state.label_job.recovery:
                            raise analysis_job.RecoverAttempt
                        if not supports_native_capability(native_version, "analysis"):
                            raise ValueError(
                                "installed OCR lacks qualified Behavior/Impact Analysis"
                            )
                        state.analysis = replace(state.analysis, enabled=True)
                        if (
                            state.gitlab_reuse
                            and state.label_plan is None
                            and identity.context_mode in {"metadata", "enriched"}
                            and identity.context is not None
                        ):
                            from ocr_toolkit.gitlab_history_context import review_intent

                            identity = replace(identity, context=review_intent(identity.context))
                        if state.label_plan is not None:
                            if not supports_plan(native_version):
                                raise ValueError("--plan requires a plan-qualified OCR release")
                            state.plan = capture_plan(state.label_plan, explicit_analysis=True)
                            state.plan_version = native_version
                except (ValueError, OSError) as exc:
                    raise ReviewRunnerError(str(exc)) from exc
            if state.debug is not None and not state.analysis.enabled:
                state.debug.bind_native_session(session_home, Path.cwd(), effective_range)
            state.observe(
                "identity",
                "passed",
                facts={
                    "base_sha": refs.base,
                    "head_sha": refs.head,
                    "policy_sha": identity.policy_sha,
                },
            )
            state.enter("evidence")
            projection: GitlinkProjection | None = None
            gitlink_detected = False
            review_plan = None
            try:
                reader = GitRepositoryReader(Path.cwd(), local_only=True)
                plan_input = (
                    plan_gitlink_input
                    if state.local and state.workspace is None and state.plan is None
                    else plan_review_input
                )
                if state.advised_input is not None:
                    if (
                        state.workspace is not None
                        or state.advised_input.changes
                        or state.plan is not None
                    ):
                        review_plan = state.advised_input
                else:
                    review_plan = plan_input(reader, refs.base, refs.head)
                if (
                    review_plan is not None
                    and len(review_plan.ordinary) + len(review_plan.changes) > MAX_CHANGED_PATHS
                ):
                    # Each immutable changed path is represented once in the plan.
                    # Let the evidence reader confirm its own rename-aware limit.
                    reader.changed_paths(refs.base, refs.head)
                if review_plan is not None and review_plan.changes:
                    if native_version is None:
                        try:
                            native_binary = native_binary or _resolve_ocr_binary()
                            native_version = preflight.validate_ocr_binary(
                                executable=native_binary, announce=False
                            )
                        except preflight.PreflightError as exc:
                            raise ReviewRunnerError(str(exc)) from exc
                    if supports_native_capability(native_version, "gitlink_projection"):
                        projection = make_gitlink_projection(reader, review_plan)
                    else:
                        gitlink_detected = True
                elif review_plan is not None and state.local and state.workspace is None:
                    # Preserve the ordinary local preview and execution. This
                    # optional immutable proof grants no new review coverage.
                    try:
                        state.plan_projection = make_gitlink_projection(reader, review_plan)
                    except (RepositoryEvidenceError, OSError, subprocess.TimeoutExpired):
                        pass
                elif review_plan is not None:
                    projection = make_gitlink_projection(
                        reader,
                        review_plan,
                        ordinary_config_home=session_home if not state.local else None,
                    )
                    if state.workspace is not None and state.analysis.enabled:
                        projection = workspace_review.analysis_projection(
                            state.workspace, projection
                        )
            except EvidenceBudgetExceeded as exc:
                raise _review_budget_failure(
                    exc, refs, identity, artifacts, local=state.local
                ) from exc
            except RepositoryEvidenceError as exc:
                if isinstance(exc, GitProjectionLimitError):
                    gitlink_detected = False
                elif review_plan is not None and review_plan.changes:
                    gitlink_detected = True
                    if (
                        isinstance(exc, GitProjectionConfigError)
                        and state.local
                        and state.analysis.enabled
                        and (Path.cwd() / ".git").is_file()
                    ):
                        state.linked_isolation = True
                else:
                    try:
                        gitlink_detected = bool(changed_gitlinks(reader, refs.base, refs.head))
                    except RepositoryEvidenceError:
                        pass
                if not gitlink_detected:
                    reason = "immutable review coverage could not be qualified"
                    if isinstance(exc, (GitProjectionConfigError, GitProjectionLimitError)):
                        reason += f": {exc}"
                        with _open_private_artifact(stderr_path, "stderr") as diagnostic:
                            diagnostic.write((reason + "\n").encode())
                    raise ReviewRunnerError(reason) from exc
                print(
                    "OCR gitlink qualification: immutable changed pointer is outside the "
                    "qualified subset; model review did not run",
                    file=sys.stderr,
                )
            store = _collect_run_evidence(refs, identity, artifacts, local=state.local)
            head_sha = store.head.commit_sha if store.head else ""
            identifiers = () if state.local else invocation_identifiers(os.environ)
            for record in collect_invocation_evidence(identifiers, head_sha=head_sha):
                if not store.add(record):
                    store.add_diagnostic("review invocation evidence was truncated by store limits")
                    break
            if identity.context is not None and not store.add(
                merge_request_context_record(identity.context)
            ):
                store.add_diagnostic("merge-request context was truncated by store limits")
            store.write(artifacts.store)
            context_config, enrichment = _prepare_enrichment(
                identity,
                artifacts,
                GitRepositoryReader(Path.cwd()),
                dlp_enabled=dlp_enabled,
                capture_history=state.gitlab_reuse,
            )
            if state.debug is not None:
                diagnostic_count = len(store.diagnostics) + sum(
                    len(snapshot.diagnostics)
                    for snapshot in (store.base, store.head, store.policy, store.target)
                    if snapshot is not None
                )
                state.observe(
                    "evidence",
                    "degraded" if diagnostic_count else "passed",
                    facts={"diagnostic_count": diagnostic_count},
                )
            state.enter("mcp-preflight")
            if native_version is None:
                # Direct reviews may run without a separate preflight command.
                # The runtime minimum applies even when diagrams are off.
                try:
                    native_binary = native_binary or _resolve_ocr_binary()
                    native_version = preflight.validate_ocr_binary(
                        executable=native_binary, announce=False
                    )
                except preflight.PreflightError as exc:
                    raise ReviewRunnerError(str(exc)) from exc
            if state.debug is not None and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", native_version):
                state.debug.case["ocr"] = native_version
            diagram_execution = DiagramExecution.prepare(
                state.diagram_mode,
                local=state.local,
                native_version=native_version,
                review_range=effective_range,
                path=artifacts.diagram,
            )
            if state.debug is not None and diagram_execution.collector is not None:
                state.debug.capture_diagram_definition()
            profile = "gitlab_mr" if identity.mr_author_id is not None else "local"
            servers = mcp_config.parse_mcp_servers(profile=profile)
            if servers and state.preview_only:
                raise ReuseRefused("federation")
            if servers and identity.limited_unprotected:
                raise mcp_config.MCPConfigError(
                    "unprotected-target reviews do not allow external MCP"
                )
            if servers:
                gateway = start_gateway(
                    Registry(tuple(servers)),
                    environment=dict(os.environ),
                    forbidden=enrichment.forbidden_publication if enrichment is not None else (),
                    dlp_enabled=dlp_enabled,
                    run_id=secrets.token_hex(16),
                )
            composition = mcp_config.build_mcp_composition(
                profile="gitlab_mr" if identity.mr_author_id is not None else "local",
                context=context_config,
                allow_external=not identity.limited_unprotected,
                **({"history": True} if state.group_reuse or state.continue_local else {}),
                # Native --repo changes the MCP process cwd. Bind the original
                # locked store consistently across the full run and reuse rounds.
                **(
                    {"artifact_root": str(artifacts.root)}
                    if state.analysis.enabled or state.group_reuse
                    else {}
                ),
                **({"gateway": gateway} if gateway is not None else {}),
                **(
                    {"diagram_run_id": diagram_execution.collector.run_id}
                    if diagram_execution.collector is not None
                    else {}
                ),
            )
            if state.plan is not None:
                private_sources: tuple[str | ForbiddenValue, ...] = tuple(composition.secret_values)
                if enrichment is not None:
                    private_sources += (
                        enrichment.forbidden_sources or enrichment.forbidden_publication
                    )
                state.plan.check_sources(private_sources)
            if diagram_execution.collector is not None and not any(
                DIAGRAM_TOOL_NAME in capability.tools for capability in composition.capabilities
            ):
                diagram_execution.unavailable()
            bootstrap = render_bootstrap(
                store,
                capabilities=composition.capabilities,
                context_hints=enrichment.bootstrap_hints if enrichment is not None else None,
                unprotected_target=identity.limited_unprotected,
                protected_policy_fallback=(
                    identity.target_protection == "unprotected" and identity.has_protected_policy
                ),
                reserve_diagram_space=state.group_reuse and not servers,
            )
            write_private_text(artifacts.bootstrap, bootstrap)
            if state.debug is not None:
                state.debug.capture("bootstrap.md", artifacts.bootstrap)
            mcp_config.apply_mcp_composition(composition)
            mcp_config.verify_mcp_composition(composition)
            summary = evidence_summary(store)
            _verify_evidence_mcp(store)
        except (
            ContextContractError,
            ContextStoreError,
            EvidenceStoreError,
            OCRConfigError,
            OSError,
            configure.OCRRuntimeConfigError,
            GitLabProviderError,
            RepositoryEvidenceError,
            ValueError,
            mcp_config.MCPConfigError,
        ) as exc:
            raise ReviewRunnerError(
                f"OCR evidence preflight failed: {redact_sensitive(str(exc))}"
            ) from exc
        records = summary.get("records")
        if not isinstance(records, int) or isinstance(records, bool) or records < 0:
            raise ReviewRunnerError("OCR evidence preflight returned an invalid MCP summary")
        state.observe(
            "mcp-preflight",
            "passed",
            facts={
                "record_count": records,
                "server_count": len(composition.capabilities),
            },
        )
        print(
            "OCR evidence store: prepared "
            f"base={summary.get('base')} head={summary.get('head')} records={records} "
            f"mcp_servers={len(composition.capabilities)} builtin_tool={TOOL_NAME}",
            file=sys.stderr,
        )
        print(
            "OCR MCP registry: ready "
            f"servers={len(composition.capabilities)} mandatory={TOOL_NAME} self_query=summary",
            file=sys.stderr,
        )
        production_args = [
            "--from",
            refs.base,
            "--to",
            refs.head,
            *_without_diff_options(effective_ocr_args),
            "--background-file",
            str(artifacts.bootstrap),
        ]
        model_overrides = _option_values(effective_ocr_args, "--model")
        if model_overrides:
            configured_model = model_overrides[0] if len(model_overrides) == 1 else None
        state.enter("preview")
        ocr_binary = native_binary or _resolve_ocr_binary()
        reuse_binary = None
        file_asset = None
        local_diagram = diagram_requested(state.diagram_mode, local=True)
        if (
            (state.continue_local or state.group_reuse)
            and (dlp_enabled or state.reuse)
            and (not servers or state.reuse)
            and (not state.continue_local or not local_diagram)
            and not gitlink_detected
            and (projection is None or not projection.gitlink_diff)
        ):
            # Toolkit exclusions use native preview and the verified current
            # executable. Only native session recovery needs its own handoff.
            assets = (
                verified_executables(native_version)
                if state.reuse
                else qualified_local_review_assets(
                    native_version,
                    "local_review_continuation"
                    if state.continue_local
                    else "local_review_incremental",
                )
            )
            if state.darwin_ocr is None:
                staged = preflight.stage_verified_executable(ocr_binary, assets, session_home)
                if staged is not None:
                    reuse_binary, file_asset = staged
            elif state.darwin_ocr.asset in assets:
                reuse_binary, file_asset = state.darwin_ocr.path, state.darwin_ocr.asset
        if state.reuse and not gitlink_detected:
            if projection is not None and projection.gitlink_diff:
                raise ReuseRefused("gitlink")
            if reuse_binary is None or file_asset is None:
                raise ReuseRefused("executable")
        if native_store is not None and native_version is not None and reuse_binary is not None:
            try:
                state.registration = local_registration.Registration.prepare(
                    native_store, ocr_binary, reuse_binary, native_version, state.darwin_ocr
                )
                if state.registration is not None:
                    update_ocr_config(
                        {"expected_chatgpt_registration": state.registration.identifier}
                    )
                    ocr_binary = reuse_binary
            except (OSError, ValueError, OCRConfigError) as exc:
                raise ReviewRunnerError("Cannot verify the OCR ChatGPT registration") from exc
        continuation_qualified = (
            state.reuse
            and dlp_enabled
            and not servers
            and not state.analysis.enabled
            and not local_diagram
            and reuse_binary is not None
            and file_asset
            in qualified_local_review_assets(native_version, "local_review_continuation")
        )
        if state.continue_local or continuation_qualified:
            if reuse_binary is None or native_version is None:
                print(
                    "Local continuation is unavailable for these inputs. Starting a full review.",
                    file=sys.stderr,
                )
            else:
                try:
                    assert operator_home is not None
                    state.continuation = local_continuation.Continuation.prepare(
                        home=operator_home,
                        checkout=reader.root,
                        review_range=effective_range,
                        native_version=native_version,
                        args=_history_arguments(artifacts, production_args)
                        if state.preview_only
                        else production_args,
                        bootstrap=bootstrap,
                        runtime=read_ocr_config(),
                        auth_scope=state.bind_history(native_store),
                        registration=state.registration.identifier if state.registration else None,
                        child_environment=_ocr_child_environment(),
                    )
                except (OCRConfigError, OSError, ValueError, RuntimeError):
                    print(
                        "Local continuation could not bind the inputs. Starting a full review.",
                        file=sys.stderr,
                    )
        if state.group_reuse and servers and not state.reuse:
            print(f"{FEDERATED_GROUP_REUSE_REASON} Starting a full review.", file=sys.stderr)
        elif state.group_reuse and reuse_binary is None:
            print(
                "Local review reuse is unavailable for these inputs. Starting a full review.",
                file=sys.stderr,
            )
        elif state.group_reuse:
            try:
                auth_scope = state.bind_history(native_store)
            except (OSError, ValueError) as exc:
                if state.reuse:
                    raise ReuseRefused("settings") from exc
                print(
                    "OCR review reuse could not bind the native registration. "
                    "Starting a full review.",
                    file=sys.stderr,
                )
            else:
                assert operator_home is not None
                diagram_run_id = (
                    diagram_execution.collector.run_id
                    if diagram_execution is not None
                    and diagram_execution.collector is not None
                    and any(DIAGRAM_TOOL_NAME in cap.tools for cap in composition.capabilities)
                    else None
                )
                file_only_bootstrap = None
                if diagram_run_id is not None:
                    file_only_bootstrap = render_bootstrap(
                        store,
                        capabilities=tuple(
                            replace(
                                cap,
                                tools=tuple(
                                    tool for tool in cap.tools if tool != DIAGRAM_TOOL_NAME
                                ),
                            )
                            for cap in composition.capabilities
                        ),
                        context_hints=enrichment.bootstrap_hints
                        if enrichment is not None
                        else None,
                        reserve_diagram_space=True,
                    )
                state.reuse_session = local_reuse_session.prepare(
                    artifacts,
                    effective_range,
                    args=production_args,
                    native_version=native_version,
                    operator_home=operator_home,
                    bootstrap=bootstrap,
                    external_tools=bool(servers),
                    federation=composition if servers else None,
                    diagram=local_diagram,
                    dlp_enabled=dlp_enabled,
                    store=store,
                    auth_scope=auth_scope,
                    allow_reuse=not state.analysis.enabled,
                    track_files=state.reuse and file_asset is not None,
                    **(
                        {
                            "read_only": True,
                            "logical_args": _history_arguments(artifacts, production_args),
                        }
                        if state.preview_only
                        else {}
                    ),
                    native_asset=file_asset,
                    diagram_run_id=diagram_run_id,
                    file_only_bootstrap=file_only_bootstrap,
                    file_summary=summary,
                    forbidden=tuple(
                        ForbiddenValue(v, "operator_secret") for v in composition.secret_values
                    ),
                )
        if state.reuse and state.reuse_session is None:
            state.continuation = None
            if not gitlink_detected:
                raise ReuseRefused("settings")
        if state.continuation is not None or state.reuse_session is not None:
            assert reuse_binary is not None
            ocr_binary = reuse_binary
        # A version alone does not qualify the executable for an approval exception.
        read_miss_version = None
        asset = None
        if not state.local:
            read_assets = qualified_local_review_assets(native_version, "file_read_misses")
            staged = preflight.stage_verified_executable(
                ocr_binary,
                verified_executables(native_version) if state.gitlab_reuse else read_assets,
                session_home,
            )
            if staged is not None:
                ocr_binary, asset = staged
                if asset in read_assets:
                    read_miss_version = native_version
        elif preflight.local_review_executable_qualified(
            ocr_binary, native_version, "file_read_misses"
        ):
            read_miss_version = native_version
        if state.gitlab_reuse and asset is not None:
            from ocr_toolkit.posting.settings import strict_posting

            generating = diagram_requested(state.diagram_mode, local=False)
            collector = diagram_execution.collector if diagram_execution is not None else None
            if (
                dlp_enabled
                and (not state.analysis.enabled or state.plan is None)
                and not gitlink_detected
                and projection is not None
                and not projection.gitlink_diff
                and (not generating or collector is not None)
                and strict_posting()
            ):
                try:
                    state.history = gitlab_history.History.prepare(
                        identity,
                        effective_range,
                        production_args,
                        artifacts,
                        bootstrap,
                        store,
                        summary,
                        tuple(composition.secret_values),
                        enrichment=enrichment,
                        projection=projection,
                        composition=composition,
                        diagram_run_id=collector.run_id
                        if generating and collector is not None
                        else None,
                    )
                    state.history.analysis = state.analysis.enabled
                    if state.label_job:
                        if state.history.groups:
                            state.history.groups.live["analysis_label"] = "requested"
                        elif state.history.metadata_live:
                            state.history.metadata_live["analysis_label"] = "requested"
                except gitlab_history.Fallback as exc:
                    state.history_unavailable = exc.reason
                except (*gitlab_history.UNAVAILABLE, OCRConfigError):
                    state.history_unavailable = gitlab_history.FullReason.OTHER
        exit_code, background_qualification = _run_background_qualified_review(
            result_path,
            stderr_path,
            production_args,
            ocr_binary=ocr_binary,
            session_home=session_home,
            artifacts=artifacts,
            refs=refs,
            identity=identity,
            composition=composition,
            gitlink_detected=gitlink_detected,
            projection=projection,
            **(
                {"state": state}
                if state.local
                or state.progress is not None
                or state.analysis.enabled
                or state.gitlab_reuse
                else {}
            ),
        )
    except ReviewStopped as stopped:
        state.stopped = stopped.reason
        reason = "target_changed" if stopped.reason == "target_head_changed" else stopped.reason
        tokens = None
        try:
            tokens = reported_token_total(load_ocr_result(result_path))
        except (OcrResultMissing, OcrResultTooLarge, OcrResultMalformed):
            pass
        finally:
            for output in (result_path, stderr_path):
                try:
                    output.unlink(missing_ok=True)
                except OSError as exc:
                    cleanup_error = cleanup_error or exc
        print(format_review_spend("stopped", reason, tokens), file=sys.stderr)
        exit_code = 1
    except analysis_job.RecoverAttempt:
        print(
            "GitLab Analysis already attempted. Skipping model calls for delivery recovery.",
            file=sys.stderr,
        )
        exit_code = 1
    finally:
        previous_mask = _block_termination_signals()
        try:
            try:
                if state.reuse_session is not None:
                    state.reuse_session.observe_rule_inputs()
                if gateway is not None:
                    try:
                        receipt = gateway.close()
                        federation_forbidden = gateway.forbidden_publication
                        if receipt["state"] == "finalized_timeout":
                            print(
                                f"MCP federation reached its {FEDERATION_RUN_SECONDS:g}-second limit. "
                                "External tools closed. Automatic approval disabled.",
                                file=sys.stderr,
                            )
                        composition = replace(composition, federation_receipt=receipt)
                    except (ValueError, OSError):
                        cleanup_error = OSError("federation cleanup could not be verified")
                if state.progress is not None:
                    state.progress.phase("cleanup")
                partial = (
                    exit_code != 0
                    and state.stopped is None
                    and not (state.label_job and state.label_job.recovery)
                    and _failed_review_result_is_partial(
                        result_path,
                        exit_code=exit_code,
                        analysis_requested=state.analysis.enabled,
                        state=state,
                    )
                )
                try:
                    native_stderr = _read_bounded_artifact(
                        stderr_path, limit=1024 * 1024, label="evidence diagnostics"
                    )
                    warnings = evidence_warnings(native_stderr)
                except ReviewRunnerError:
                    warnings = None
                try:
                    for warning in sorted(warnings or ()):
                        if warning == "server-start-failed":
                            warning += f" cause={evidence_start_cause(native_stderr)}"
                        print(f"OCR evidence MCP warning: {warning}", file=sys.stderr)
                    action_snapshot = read_receipt_snapshot(artifacts.action_receipt) or {}
                    startup = action_snapshot.get("startup")
                    if startup:
                        print(
                            "OCR evidence MCP startup: "
                            + " ".join(f"{key}={value}" for key, value in startup.items()),
                            file=sys.stderr,
                        )
                except (OSError, ValueError):
                    action_snapshot = {}
                if exit_code == 0 or partial:
                    if state.reuse_session is not None:
                        state.reuse_session.observe_native_dependencies(
                            session_home, native_root=state.native_root
                        )
                    evidence_action_counts, protocol = read_execution_receipt(
                        artifacts.action_receipt
                    )
                    if state.history is not None and exit_code == 0:
                        try:
                            state.history.observe(
                                session_home,
                                load_ocr_result(result_path),
                                evidence_action_counts,
                                store,
                                summary,
                                native_root=state.native_root,
                            )
                        except (
                            *gitlab_history.UNAVAILABLE,
                            OcrResultMissing,
                            OcrResultTooLarge,
                            OcrResultMalformed,
                        ):
                            # The final handoff explains the missing inventory exactly once.
                            pass
                    if native_version is not None and not state.local:
                        review_runtime = runtime_observation(
                            native_version,
                            instructions_bytes=_private_artifact_size(
                                background_qualification.supplemented_background
                                or artifacts.bootstrap
                            ),
                            context_bytes=(
                                _private_artifact_size(artifacts.context_store)
                                if enrichment is not None
                                else 0
                            ),
                            tool_reply_bytes=measured_tool_reply_bytes(action_snapshot, protocol),
                        )
                    evidence_cause = evidence_rejection_cause(
                        warnings, protocol, evidence_action_counts
                    )
                    if diagram_execution is not None:
                        diagram_execution.capture()
                if state.debug is not None:
                    state.debug.capture("evidence.json", artifacts.store)
                    state.debug.capture("context.json", artifacts.context_store)
                    state.debug.capture("policy-rules.json", artifacts.policy_rules)
                    state.debug.capture("evidence-actions.json", artifacts.action_receipt)
                    state.debug.capture("diagram.json", artifacts.diagram)
                    if not state.analysis.enabled:
                        state.debug.capture_native_trace()
                if (
                    (exit_code == 0 or partial)
                    and projection is not None
                    and projection.git_view_digest is not None
                ):
                    # Check the model's isolated Git inputs before removing their private home.
                    _verify_projection_after_execution(result_path, projection)
            finally:
                try:
                    try:
                        _remove_ephemeral_review_artifacts(artifacts)
                    except OSError as exc:
                        cleanup_error = cleanup_error or exc
                    finally:
                        try:
                            shutil.rmtree(session_home)
                        except OSError as exc:
                            cleanup_error = cleanup_error or exc
                    state.observe("cleanup", "failed" if cleanup_error is not None else "passed")
                finally:
                    if previous_ocr_home is not None:
                        os.environ["OCR_HOME"] = previous_ocr_home
                    if previous_home is None:
                        os.environ.pop("HOME", None)
                    else:
                        os.environ["HOME"] = previous_home
            if cleanup_error is None and (exit_code == 0 or partial):
                state.enter("result-validation")
                forbidden: tuple[str | ForbiddenValue, ...] = tuple(
                    ForbiddenValue(v, "operator_secret") for v in composition.secret_values
                )
                forbidden += federation_forbidden
                if state.registration is not None:
                    forbidden += (ForbiddenValue(state.registration.identifier, "operator_secret"),)
                if enrichment is not None:
                    forbidden += enrichment.forbidden_sources or tuple(
                        ForbiddenValue(v, "other") for v in enrichment.forbidden_publication
                    )
                if projection is not None and projection.git_view_digest is None:
                    _verify_projection_after_execution(result_path, projection)
                if state.plan_projection is not None and state.plan_selection is not None:
                    try:
                        verify_gitlink_projection(
                            GitRepositoryReader(Path.cwd(), local_only=True), state.plan_projection
                        )
                    except (RepositoryEvidenceError, OSError, subprocess.TimeoutExpired):
                        state.plan_selection = None
                usage, publication_filtered, publication = _finalize_ocr_result(
                    result_path,
                    composition,
                    identity,
                    enrichment,
                    evidence_action_counts,
                    forbidden=forbidden,
                    dlp_enabled=dlp_enabled,
                    toolkit_advisory=background_qualification.advisory,
                    expected_range=effective_range,
                    diagram_execution=diagram_execution,
                    evidence_cause=evidence_cause,
                    ocr_exit_code=exit_code,
                    native_version=read_miss_version,
                    **({"review_runtime": review_runtime} if review_runtime is not None else {}),
                    **({"configured_model": configured_model} if configured_model else {}),
                    **({"analysis_requested": True} if state.analysis.enabled else {}),
                    **(
                        {
                            "projection": projection,
                            "selected_diff": background_qualification.selected_diff,
                            "excluded_diff": background_qualification.excluded_diff,
                            "omission_asset": background_qualification.omission_asset,
                        }
                        if projection is not None
                        else {}
                    ),
                    **({"report_consumer": state.admit_report} if state.local else {}),
                    **(
                        {"state": state}
                        if state.local
                        or state.progress is not None
                        or state.analysis.enabled
                        or state.history is not None
                        else {}
                    ),
                )
                state.result_admitted = True
        finally:
            _restore_termination_handlers(previous_handlers)
            _restore_signal_mask(previous_mask)
    if cleanup_error is not None:
        state.enter("cleanup")
        try:
            result_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise ReviewRunnerError("OCR private session cleanup failed") from cleanup_error
    if state.result_admitted:
        calls = usage.get(mcp_config.BUILTIN_EVIDENCE_SERVER, 0)
        if calls > 0:
            print(
                f"OCR evidence usage: verified tool={TOOL_NAME} calls={calls}",
                file=sys.stderr,
            )
        else:
            print("OCR evidence usage: skipped no-supported-files review", file=sys.stderr)
        if publication_filtered:
            counts = publication.get("reason_counts")
            closed_counts = counts if isinstance(counts, dict) else {}
            print(
                "OCR publication DLP: publication-filtered; safe partial result retained "
                + " ".join(f"{reason}={closed_counts.get(reason, 0)}" for reason in DLP_REASONS),
                file=sys.stderr,
            )
        elif publication.get("state") == "private-sanitized":
            counts = publication.get("reason_counts")
            closed_counts = counts if isinstance(counts, dict) else {}
            print(
                "OCR publication DLP: private-sanitized; canonical publication unchanged "
                + " ".join(f"{reason}={closed_counts.get(reason, 0)}" for reason in DLP_REASONS),
                file=sys.stderr,
            )
    return exit_code


def _open_private_artifact(path: Path, label: str) -> BufferedWriter:
    """Open one regular artifact without following a final-component symlink."""

    flags = os.O_CREAT | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        # The pre-check gives a clear error; O_NOFOLLOW closes the replacement race
        # between that check and open on platforms that expose the flag.
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        # Opening a pre-created FIFO for writing could otherwise block the CI job
        # before the descriptor can be rejected as a non-artifact sink.
        flags |= os.O_NONBLOCK
    descriptor = -1
    try:
        descriptor = os.open(path, flags, 0o600)
        file_stat = os.fstat(descriptor)
        if not stat.S_ISREG(file_stat.st_mode):
            raise ReviewRunnerError(f"private {label} artifact must be a regular file: {path}")
        if file_stat.st_nlink > 1:
            raise ReviewRunnerError(f"private {label} artifact must not have hard links: {path}")
        os.fchmod(descriptor, 0o600)
        # Delay truncation until the descriptor has passed type and link checks.
        os.ftruncate(descriptor, 0)
    except ReviewRunnerError:
        if descriptor >= 0:
            os.close(descriptor)
        raise
    except OSError as exc:
        if descriptor >= 0:
            os.close(descriptor)
        raise ReviewRunnerError(f"could not open private {label} artifact: {exc}") from exc
    return open(descriptor, "wb", closefd=True)


def read_stderr_excerpt(stderr_path: Path, max_chars: int = DEFAULT_DIAGNOSTIC_CHARS) -> str:
    """Read a bounded, redacted excerpt of an OCR stderr artifact."""

    if not stderr_path.exists():
        return ""
    try:
        with stderr_path.open("rb") as handle:
            chunk = handle.read(STDERR_PROBE_BYTES)
    except OSError:
        return ""

    # Go can join multiple errors with newlines and no prefix on continuations.
    prefix = []
    for line in chunk.split(b"\n"):
        warnings = evidence_warnings(line)
        if "server-start-failed" in warnings:
            break
        if not warnings:
            prefix.append(line)
    chunk = b"\n".join(prefix)
    text = chunk.decode("utf-8", errors="replace").strip()
    if not text:
        return ""
    # Redact before truncation so a secret crossing the display boundary is
    # matched against its complete environment value or credential pattern.
    return redact_sensitive(text)[:max_chars]


def _closed_provider_failure_projection(
    result_path: Path,
    provider_trace: tuple[Path, ReviewRange] | None = None,
    *,
    native_root: Path | None = None,
) -> ProviderFailureProjection | None:
    """Return only validated retry-report diagnostics from one private result."""

    try:
        result = load_ocr_result(result_path)
    except (OcrResultMalformed, OcrResultMissing, OcrResultTooLarge):
        return None
    trace = None
    if provider_trace is not None:
        home, review_range = provider_trace
        try:
            trace = NativeTraceSource(home, native_root or Path.cwd(), review_range)
        except (OSError, ValueError, RuntimeError):
            pass
    try:
        return provider_failure_projection(result, trace=trace)
    finally:
        if trace is not None:
            with suppress(OSError):
                trace.close()


def _failed_review_result_is_partial(
    result_path: Path,
    *,
    exit_code: int,
    analysis_requested: bool,
    state: ReviewRunState | None = None,
) -> bool:
    """Keep a candidate for full admission, or only closed failure diagnostics."""

    reason: PrimaryFailure | ProviderFailureReason | DispatchStop = PrimaryFailure.UNAVAILABLE
    try:
        raw = inspect_ocr_result(result_path, analysis_input=analysis_requested)
    except OcrResultTooLarge:
        reason = PrimaryFailure.TOO_LARGE
        raw = None
    except (OSError, OcrResultMalformed, OcrResultMissing):
        raw = None
    if (
        isinstance(raw, dict)
        and not any(
            key in raw
            for key in (
                TOOLKIT_RESULT_KEY,
                TOOLKIT_ADVISORY_KEY,
                TOOLKIT_PRIVATE_DIAGNOSTIC_KEY,
                TOOLKIT_GITLINK_SELECTION_KEY,
                TOOLKIT_REVIEW_SELECTION_KEY,
                REUSE_RESULT_KEY,
                analysis_advice.RESULT_KEY,
                review_analysis.PRIVATE_RESULT_KEY,
            )
        )
        and (analysis_requested or not review_analysis.has_native_analysis_fields(raw))
    ):
        projection = provider_failure_projection(raw)
        if state is not None and state.local:
            state.rate_limited = (
                projection is not None
                and projection.reason == ProviderFailureReason.RATE_OR_SPENDING_LIMIT
            )
        if exit_code == 1:
            try:
                outcome = parse_result_outcome(raw)
                if outcome.operational_partial:
                    return True
                if analysis_requested and state is not None and state.local:
                    reason = primary_failure(raw, outcome, state.primary_budget)
            except OcrResultContractError:
                pass
        if projection is not None:
            if state is not None and (analysis_requested or state.analysis.label):
                state.provider_failure = projection.reason
            if not analysis_requested:
                return False
            reason = projection.reason
    if analysis_requested and state is not None and state.local:
        state.analysis_failure = AnalysisFailure(exit_code, reason)
    _discard_unadmitted_result(result_path)
    return False


def _resolve_ocr_binary() -> str:
    """Resolve one exact executable before entering the repository-owned process cwd."""

    search_path = os.environ.get("PATH", "")
    entries = search_path.split(os.pathsep)
    if not entries or any(not entry or not Path(entry).is_absolute() for entry in entries):
        raise ReviewRunnerError("OCR executable search path is unsafe")
    candidate = shutil.which("ocr")
    if candidate is None:
        raise ReviewRunnerError("could not resolve the OCR executable")
    resolved = Path(candidate).resolve(strict=True)
    metadata = resolved.stat()
    repository = Path.cwd().resolve()
    if (
        not stat.S_ISREG(metadata.st_mode)
        or not os.access(resolved, os.X_OK)
        or resolved == repository
        or repository in resolved.parents
    ):
        raise ReviewRunnerError("resolved OCR executable is unsafe")
    return str(resolved)


def _execute_native_review(
    binary: str,
    arguments: list[str],
    stdout: Any,
    stderr: Any,
    environment: dict[str, str],
    guard: DarwinOCR | None,
    supervision: tuple[int, Callable[[], str | None]] | None = None,
    *,
    timeout: float | None = None,
) -> int:
    if guard is not None:
        if binary != guard.path:
            raise ReviewRunnerError("Qualified OCR path changed before launch")
        return guard.run(
            ["review", *arguments], stdout=stdout, stderr=stderr, env=environment, timeout=timeout
        )
    if supervision is not None:
        interval, poll = supervision
        return run_supervised_review(
            [binary, "review", *arguments],
            stdout=stdout,
            stderr=stderr,
            env=environment,
            interval=interval,
            poll=poll,
        )
    return subprocess.run(
        [binary, "review", *arguments],
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=stdout,
        stderr=stderr,
        env=environment,
        timeout=timeout,
    ).returncode


def _not_found_hint(args: list[str]) -> tuple[str, str | None]:
    """Resolve one API model without treating a catalog result as a failure cause."""

    lookup = preflight.metadata_enabled()
    listed = "unknown"
    visible = None
    try:
        if local_chatgpt.auth_mode(os.environ, local=True) == "api-key" and not _option_values(
            args, "--provider"
        ):
            provider = provider_config_from_environment()
            model = _one_option(args, "--model") or provider.model
            body = provider.request_controls.extra_body or {}
            if model and model.strip() == model and not {"model", "models"}.intersection(body):
                visible = preflight.display_model(provider, model)
                if lookup:
                    listed = preflight.model_listing(provider, model)
    except (ProviderConfigError, ReviewRunnerError, ValueError, RecursionError):
        pass
    fields = f" model={visible}" if visible else ""
    if not lookup:
        return (
            fields,
            "Check the API root and requested model ID. OCR_LLM_VALIDATE_MODEL=true enables catalog checks.",
        )
    guidance = {
        "yes": "The provider lists the requested model. Check the inference endpoint and credential access.",
        "no": "The provider did not list the requested model. Check the model ID first. Unlisted models may still work.",
        "unknown": "Model listing could not be verified. Check both the API root and the model ID.",
    }
    return f"{fields} model_listed={listed}", guidance[listed]


def run_review(
    result_path: Path,
    stderr_path: Path,
    ocr_args: list[str],
    *,
    ocr_binary: str = "ocr",
    darwin_ocr: DarwinOCR | None = None,
    child_environment: dict[str, str] | None = None,
    provider_trace: tuple[Path, ReviewRange] | None = None,
    native_root: Path | None = None,
    supervision: tuple[int, Callable[[], str | None]] | None = None,
) -> int:
    """Execute `ocr review`, retain private artifacts, and report safe failures."""

    if not ocr_args:
        raise ReviewRunnerError("at least one OCR review argument is required after --")
    if result_path.absolute() == stderr_path.absolute():
        raise ReviewRunnerError("result and stderr paths must be different")
    for path, label in ((result_path, "result"), (stderr_path, "stderr")):
        if path.is_symlink():
            raise ReviewRunnerError(f"{label} path must not be a symlink: {path}")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

    # Use explicit argv and file descriptors: OCR-controlled output never crosses
    # a shell, while umask 077 keeps both artifacts private on shared runners.
    previous_umask = os.umask(0o077)
    try:
        with ExitStack() as stack:
            result_file = stack.enter_context(_open_private_artifact(result_path, "result"))
            stderr_file = stack.enter_context(_open_private_artifact(stderr_path, "stderr"))
            if os.path.samestat(os.fstat(result_file.fileno()), os.fstat(stderr_file.fileno())):
                raise ReviewRunnerError("result and stderr paths must be different")
            environment = _ocr_child_environment(child_environment)
            if "--analysis" in ocr_args:
                # Native Analysis can ask Git to fill missing objects in a partial clone.
                # Keep its source reads local even if repository or caller settings allow fetching.
                environment.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
            code = _execute_native_review(
                ocr_binary, ocr_args, result_file, stderr_file, environment, darwin_ocr, supervision
            )
    except OSError as exc:
        raise ReviewRunnerError(f"could not execute OCR: {exc}") from exc
    finally:
        os.umask(previous_umask)

    if code != 0:
        print(f"Open Code Review exited with code {code}.", file=sys.stderr)
        provider_projection = _closed_provider_failure_projection(
            result_path, provider_trace, native_root=native_root
        )
        if provider_projection is not None:
            diagnostic = render_provider_diagnostics(provider_projection)
            hint, guidance_404 = (
                _not_found_hint(ocr_args) if provider_projection.status_code == 404 else ("", None)
            )
            print(diagnostic + hint, file=sys.stderr)
            if guidance_404:
                print(guidance_404, file=sys.stderr)
            if any(
                detail == ProviderFailureDetail.SPENDING_EXHAUSTED
                for detail, _count in provider_projection.details
            ):
                guidance = (
                    "Wait for the reported spending-limit reset for requests with a known reset. "
                    "For spending failures without a reset, check the provider balance or raise the limit."
                    if provider_projection.spending_reset_at is not None
                    else "Check the provider balance or raise the spending limit before rerunning."
                )
                print(guidance, file=sys.stderr)
        elif "--analysis" not in ocr_args:
            excerpt = read_stderr_excerpt(stderr_path)
            if excerpt:
                print("Safe OCR stderr excerpt:", file=sys.stderr)
                print(excerpt, file=sys.stderr)
            else:
                print("OCR did not provide a readable stderr diagnostic.", file=sys.stderr)
    return code
