"""High-level OCR result posting workflow."""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any

from ocr_toolkit import gitlab_history, review_analysis
from ocr_toolkit.common.catalogs import report_labels
from ocr_toolkit.common.git import isolated_git_environment, read_only_git_prefix
from ocr_toolkit.common.markdown import neutralize_quick_actions
from ocr_toolkit.common.posting_timing import posting_stage
from ocr_toolkit.common.review_spend import REVIEW_SPEND_REASONS, format_review_spend
from ocr_toolkit.context.dlp import ForbiddenMatcher
from ocr_toolkit.diagrams.admission import admit_candidate
from ocr_toolkit.diagrams.contracts import (
    DiagramError,
    DiagramMode,
    DiagramResult,
    parse_diagram_mode,
)
from ocr_toolkit.diagrams.lifecycle import diagram_warning
from ocr_toolkit.diagrams.persistence import parse_diagram_payload
from ocr_toolkit.diagrams.sources import DiagramSourceReader
from ocr_toolkit.evidence.artifacts import repository_artifacts
from ocr_toolkit.evidence.gitlink_projection import (
    make_gitlink_projection,
    receipted_manifest_selection,
    selected_gitlink_proof_entries,
    selection_from_review_proof,
    verify_gitlink_projection,
)
from ocr_toolkit.evidence.gitlinks import plan_gitlink_input, plan_review_input
from ocr_toolkit.evidence.repository import GitRepositoryReader, RepositoryEvidenceError
from ocr_toolkit.ocr_result import (
    PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION,
    TOOLKIT_ADVISORY_KEY,
    TOOLKIT_GITLINK_SELECTION_KEY,
    TOOLKIT_PRIVATE_DIAGNOSTIC_KEY,
    TOOLKIT_RESULT_KEY,
    TOOLKIT_RESULT_SCHEMA_VERSION,
    OcrResultMalformed,
    OcrResultMissing,
    OcrResultTooLarge,
    is_workspace_result,
    load_ocr_result,
    parse_toolkit_advisory,
    readback_omitted_findings,
)
from ocr_toolkit.posting import analysis_job
from ocr_toolkit.posting import gitlab as gitlab_api
from ocr_toolkit.posting import history as history_readback
from ocr_toolkit.posting.analysis import Unconfirmed
from ocr_toolkit.posting.approval import (
    ApprovalEligibility,
    ApprovalResult,
    ApprovalStatus,
    evaluate_approval_policy,
    provisional_approval_result,
    publication_dlp_state,
    publication_outcome_for_summary,
    toolkit_receipt_is_valid,
)
from ocr_toolkit.posting.comments import (
    clean_text,
    code_text,
    comment_line,
    stub_content,
)
from ocr_toolkit.posting.draft_positions import DraftPositions
from ocr_toolkit.posting.fallback import fallback_intro
from ocr_toolkit.posting.formatting import (
    fallback_comment_batches,
    format_inline_comment,
    format_mcp_usage_summary,
    format_ocr_core_advisory,
    format_omitted_comments_summary,
    format_publication_dlp_details,
    format_reviewer_guide,
    format_token_usage_summary,
    format_tool_calls_summary,
    publication_dlp_signal,
    summarize_result,
)
from ocr_toolkit.posting.freshness import (
    ReviewFreshnessResult,
    ReviewFreshnessStale,
    ReviewFreshnessUnavailable,
    TargetHeadChanged,
    validate_review_freshness,
)
from ocr_toolkit.posting.gitlab import (
    GitLabConfig,
    get_diff_refs,
    load_gitlab_config,
    post_review_discussion,
    post_review_note_bounded,
    publish_created_draft_notes,
    resolve_discussion,
    update_plain_note,
)
from ocr_toolkit.posting.gitlab_approval import ApprovalExecution, execute_approval
from ocr_toolkit.posting.markers import (
    REVIEW_REVISION,
    SETUP_PENDING_MARKER,
    TERMINAL_MR_MARKER,
    annotate_comment_fingerprints,
    build_summary_run_marker,
    build_write_marker,
    fallback_digest,
    fallback_manifest,
    has_summary_run_marker,
    is_own_bot_note,
    repeat_digest,
    unique_publication_comments,
)
from ocr_toolkit.posting.payloads import (
    build_marked_note_body,
    note_body_budget,
    truncate_note_body,
)
from ocr_toolkit.posting.reconciliation import published_writes
from ocr_toolkit.posting.repeats import Anchor, filter_cross_revision_repeats
from ocr_toolkit.posting.result import (
    llm_billing_failure_reason,
    normalize_coverage_diagnostics,
)
from ocr_toolkit.posting.snapshot import (
    BotCommentRefs,
    collect_terminal_status_note_ids,
    delete_previous_bot_comments_if_collected,
    delete_previous_summary_notes,
    delete_previous_terminal_notes,
    filter_previously_published_comments,
    filter_suppressed_comments,
    posting_failure_exit,
    print_posting_failure_banner,
    publish_failure_exit,
    rollback_current_run_comments,
)
from ocr_toolkit.posting.snapshot import (
    collect_review_refs as collect_previous_bot_comment_refs,
)
from ocr_toolkit.posting.source_suggestions import SuggestionSourceReader
from ocr_toolkit.posting.suggestions import (
    SuggestionDecision,
    SuggestionState,
)
from ocr_toolkit.posting.transaction import PostingTransaction
from ocr_toolkit.pre_execution import (
    BACKGROUND_REASONS,
    EVIDENCE_BUDGET_EXCEEDED,
    GITLAB_MERGE_REQUEST_TERMINAL,
    GITLINK_NO_REVIEWABLE_FILES,
    GITLINK_PREVIEW_UNSUPPORTED,
    GITLINK_PROJECTION_UNQUALIFIED,
    PROTECTED_POLICY_RULE_PATH_PENDING,
    PROTECTED_RULE_PATH_MISSING,
    PROTECTED_TARGET_RULE_PATH_PENDING,
    REVIEW_IDENTITY_UNAVAILABLE,
    REVIEWED_REVISION_NO_LONGER_CURRENT,
    UNCLASSIFIED_PREVIEW_DIAGNOSTICS,
    PreExecutionStatus,
    PreExecutionStatusError,
    pre_execution_review_identity,
    read_pre_execution_status,
)
from ocr_toolkit.provider_failure import (
    ProviderFailureReason,
    provider_failure_reason,
)
from ocr_toolkit.providers.gitlab import (
    GitLabMergeRequestLifecycle,
    GitLabMergeRequestTerminal,
    GitLabProviderError,
    parse_merge_request_lifecycle,
)
from ocr_toolkit.reporting.result import read_failed_coverage
from ocr_toolkit.reporting.reuse import RESULT_KEY as REUSE_RESULT_KEY
from ocr_toolkit.reporting.sections import coverage_description
from ocr_toolkit.reporting.setup import missing_rules_body
from ocr_toolkit.repository_coverage import (
    RepositoryCoverage,
    RepositoryCoverageError,
    coverage_from_projection,
    parse_repository_coverage,
    repository_coverage_summary,
)
from ocr_toolkit.result_contract import OcrResultContractError, ReviewOutcome, parse_result_outcome
from ocr_toolkit.result_diagnostics import EVIDENCE_UNCONFIRMED_EXIT, TARGET_HEAD_CHANGED_EXIT
from ocr_toolkit.result_usage import reported_token_total
from ocr_toolkit.review_coverage import (
    ReviewCoverage,
    ReviewCoverageError,
    coverage_from_selection,
    parse_review_coverage,
)
from ocr_toolkit.review_identity import effective_reviewed_sha, full_sha
from ocr_toolkit.review_range import ReviewRange, admit_native_range, parse_range_payload
from ocr_toolkit.review_receipt import (
    SUPPORTED_REVIEW_TUPLE_VERSIONS,
    ReceiptReviewIdentity,
    validated_review_identity,
)

# Kept as a module-level compatibility seam for tests and external monkey-patching.
post_review_note = gitlab_api.post_review_note

CURRENT_POSTING_RECEIPT_VERSIONS = frozenset(
    {TOOLKIT_RESULT_SCHEMA_VERSION, PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION}
)
from ocr_toolkit.posting.settings import (
    MAX_NOTE_CHARS,
    auto_approve,
    max_post_comments,
    ocr_exit_code,
    post_badges,
    post_emoji,
    post_mode,
    strict_posting,
)


@posting_stage("publish")
def finalize_posting(config: GitLabConfig, transaction: PostingTransaction) -> bool:
    """Publish draft notes created by this script run."""

    return publish_created_draft_notes(config, transaction)


def inline_skip_reason(refs: dict[str, str] | None, path: str, line: int) -> str:
    """Return why an OCR comment cannot be posted inline before API posting."""

    if refs is None:
        return "missing_diff_refs"
    if not path:
        return "missing_path"
    if line <= 0:
        return "missing_line"
    return "unknown"


def reviewed_sha() -> str:
    """Return the validated commit SHA OCR was expected to review in CI."""

    return effective_reviewed_sha(os.environ)


def mr_head_sha() -> str:
    """Return the MR source-branch head SHA when GitLab provides it."""

    return clean_text(os.environ.get("CI_MERGE_REQUEST_SOURCE_BRANCH_SHA", ""))


def approval_receipt_identity(toolkit_metadata: Any) -> tuple[str, int | None]:
    """Return only validated-by-policy receipt identities for provider readback."""

    identity = validated_review_identity(toolkit_metadata)
    if identity is None:
        return "", None
    return identity.source_sha, identity.mr_author_id


def current_merge_request_lifecycle(
    config: GitLabConfig, reviewed_commit: str
) -> GitLabMergeRequestLifecycle:
    """Read and identity-bind the live MR state immediately before publication."""

    payload = gitlab_api.api_request(config, "", method="GET")
    if payload is None:
        raise GitLabProviderError("GitLab merge-request lifecycle is unavailable")
    return parse_merge_request_lifecycle(
        payload,
        expected_project_id=config.project_id,
        expected_merge_request_iid=config.merge_request_iid,
        expected_head=reviewed_commit,
    )


def terminal_approval_eligibility(state: str) -> ApprovalEligibility:
    """Return one explicit comment-only outcome for a terminal merge request."""

    return ApprovalEligibility(
        False,
        ApprovalResult(
            ApprovalStatus.SKIPPED,
            f"merge request was already {state} when publication began; no approval was attempted",
        ),
    )


def publication_lifecycle_or_exit(
    config: GitLabConfig, toolkit_metadata: Any, reviewed_commit: str
) -> tuple[GitLabMergeRequestLifecycle | None, int | None]:
    """Fail closed on live identity errors; preserve legacy result behavior."""

    if toolkit_metadata is None:
        return None, None
    try:
        return current_merge_request_lifecycle(config, reviewed_commit), None
    except GitLabProviderError as exc:
        print(f"Cannot validate GitLab merge-request lifecycle: {exc}", file=sys.stderr)
        print_posting_failure_banner()
        return None, 1


def unprotected_target_limitation(toolkit_metadata: Any) -> bool:
    """Select limited wording only for explicitly unprotected review authority."""

    identity = validated_review_identity(toolkit_metadata)
    return bool(
        identity is not None
        and identity.target_protection == "unprotected"
        and not (
            identity.schema_version in CURRENT_POSTING_RECEIPT_VERSIONS
            and identity.protection_mode == "auto"
            and identity.policy_protection == "protected"
        )
    )


def protected_policy_anchor_sha(toolkit_metadata: Any) -> str:
    """Render only the validated immutable P for automatic comment-only fallback."""

    identity = validated_review_identity(toolkit_metadata)
    if (
        identity is not None
        and identity.schema_version in CURRENT_POSTING_RECEIPT_VERSIONS
        and identity.protection_mode == "auto"
        and identity.target_protection == "unprotected"
        and identity.policy_protection == "protected"
    ):
        return identity.policy_sha
    return ""


def validate_posting_review_identity(
    config: GitLabConfig, identity: ReceiptReviewIdentity
) -> ReviewFreshnessResult:
    """Bind the validated receipt to this job before a current-result write."""

    if identity.schema_version not in SUPPORTED_REVIEW_TUPLE_VERSIONS:
        raise ReviewFreshnessUnavailable("receipt_unavailable")
    if (
        identity.project_id != config.project_id
        or identity.merge_request_iid != config.merge_request_iid
    ):
        raise ReviewFreshnessStale("invocation_changed")
    return validate_review_freshness(os.environ, identity, Path.cwd())


def publication_freshness_or_exit(
    config: GitLabConfig,
    identity: ReceiptReviewIdentity | None,
    initial_result: dict[str, Any] | None = None,
    *,
    cleanup_started: bool = False,
) -> int | None:
    """Reject stale or unprovable current results with accurate cleanup state."""

    if identity is None:
        return None
    prior_state = (
        "previous review cleanup is partial; current-run comments retained."
        if cleanup_started
        else "previous review preserved."
    )
    try:
        validate_posting_review_identity(config, identity)
    except (ReviewFreshnessStale, ReviewFreshnessUnavailable) as exc:
        print(
            f"OCR reviewed identity is no longer publication-eligible ({exc.reason}); "
            f"{prior_state}",
            file=sys.stderr,
        )
        if initial_result is not None and isinstance(exc, ReviewFreshnessStale):
            if exc.reason in REVIEW_SPEND_REASONS:
                _report_refusal(initial_result, exc.reason)
            if isinstance(exc, TargetHeadChanged) and _can_retry_target(initial_result):
                return TARGET_HEAD_CHANGED_EXIT
        return 1
    except GitLabMergeRequestTerminal as terminal:
        if initial_result is not None:
            _report_refusal(initial_result, terminal.lifecycle.state)
        print(
            "Merge request became terminal after review; normal publication stopped "
            f"and {prior_state}",
            file=sys.stderr,
        )
        return 1
    return None


def _report_refusal(result: dict[str, Any], reason: str) -> None:
    tokens = reported_token_total(result)
    print(format_review_spend("refused", reason, tokens), file=sys.stderr)


def _can_retry_target(result: dict[str, Any]) -> bool:
    """A reserved label retry recovers delivery only, even without --include-analysis."""
    value = result.get(review_analysis.PRIVATE_RESULT_KEY)
    if isinstance(value, dict) and "request" in value:
        return False
    metadata = result.get(TOOLKIT_RESULT_KEY)
    if isinstance(metadata, dict) and "analysis_hmac_sha256" in metadata:
        return isinstance(value, dict) and review_analysis.publication_verified(
            value, metadata["analysis_hmac_sha256"], metadata["review"]
        )
    return True


def current_publication_or_rollback(
    config: GitLabConfig,
    identity: ReceiptReviewIdentity | None,
    previous_refs: BotCommentRefs,
    transaction: PostingTransaction,
    *,
    published_draft: bool = False,
) -> bool:
    """Stop current-result writes at drift without claiming draft rollback."""

    if publication_freshness_or_exit(config, identity) is None:
        return True
    if published_draft:
        print(
            "OCR draft publication is partial: a published note may remain visible. "
            "Previous review was preserved; no further posting or old-note cleanup was attempted.",
            file=sys.stderr,
        )
    else:
        rollback_current_run_comments(config, previous_refs, transaction)
    return False


def pre_execution_status_fresh_or_exit(
    config: GitLabConfig,
    status: PreExecutionStatus,
    *,
    exact_policy: bool = False,
    cleanup_started: bool = False,
) -> int | None:
    """Bind a static note to the stored MR version before each provider write."""

    previous_state = (
        "previous setup-note cleanup may be partial; current replacement retained."
        if cleanup_started
        else "previous review preserved."
    )

    try:
        identity = pre_execution_review_identity(status)
    except PreExecutionStatusError:
        identity = None
    if identity is None:
        print(
            "Pre-execution status has no authenticated review identity; "
            f"no further merge-request note was written; {previous_state}",
            file=sys.stderr,
        )
        return 1
    try:
        current = validate_posting_review_identity(config, identity)
    except (ReviewFreshnessStale, ReviewFreshnessUnavailable) as exc:
        print(
            f"Pre-execution review identity is no longer current ({exc.reason}); {previous_state}",
            file=sys.stderr,
        )
        return 1
    except GitLabMergeRequestTerminal:
        print(
            "Merge request became terminal before pre-execution status publication; "
            f"{previous_state}",
            file=sys.stderr,
        )
        return 1
    if exact_policy and current.current_policy_sha != status.policy_sha:
        print(
            f"Protected policy changed after setup-pending admission; {previous_state}",
            file=sys.stderr,
        )
        return 1
    return None


def exact_receipt_diff_refs(identity: ReceiptReviewIdentity) -> dict[str, str]:
    """Use the reviewed diff tuple, never a provider version matched only by H."""

    if (
        identity.schema_version not in CURRENT_POSTING_RECEIPT_VERSIONS
        or identity.diff_base_sha is None
        or identity.diff_start_sha is None
        or identity.diff_head_sha is None
    ):
        raise ValueError("exact current-receipt diff refs are unavailable")
    return {
        "base_sha": identity.diff_base_sha,
        "start_sha": identity.diff_start_sha,
        "head_sha": identity.diff_head_sha,
    }


def gitlab_ci_profile_present() -> bool:
    """Treat even malformed GitLab CI identity as requiring a current receipt."""

    return any(
        key in os.environ
        for key in (
            "GITLAB_CI",
            "CI_COMMIT_SHA",
            "CI_MERGE_REQUEST_EVENT_TYPE",
            "CI_MERGE_REQUEST_DIFF_BASE_SHA",
            "CI_MERGE_REQUEST_SOURCE_BRANCH_SHA",
            "CI_PIPELINE_ID",
            "CI_JOB_ID",
            "CI_PIPELINE_SOURCE",
        )
    )


def summary_with_run_marker(body: str, run_id: str, *, analysis_note_id: int | None = None) -> str:
    """Attach one bounded hidden transaction identity to the summary."""

    marker = build_summary_run_marker(run_id)
    budget = note_body_budget(MAX_NOTE_CHARS, None) - len(marker) - 1
    link = ""
    if analysis_note_id is not None:
        link = f"\n\n[{report_labels()['analysis_title']}](#note_{analysis_note_id})"
    return marker + "\n" + truncate_note_body(body, max_chars=budget - len(link.encode())) + link


@posting_stage("readback")
def find_current_summary_note(
    config: GitLabConfig, run_id: str, expected_body: str | None = None
) -> int | None:
    """Find exactly one owned published summary for this posting transaction."""

    marker = build_summary_run_marker(run_id)
    notes = gitlab_api.api_get_paginated(
        config,
        "/notes?sort=desc&order_by=created_at",
        max_pages=50,
    )
    if notes is None:
        return None
    matches: list[int] = []
    for note in notes:
        if not isinstance(note, dict) or not is_own_bot_note(config, note, "body"):
            continue
        body = note.get("body")
        note_id = note.get("id")
        if (
            isinstance(body, str)
            and has_summary_run_marker(body)
            and marker in body.splitlines()[:3]
            and isinstance(note_id, int)
            and not isinstance(note_id, bool)
            and note_id > 0
        ):
            if expected_body is not None and body != expected_body:
                return None
            matches.append(note_id)
    return matches[0] if len(matches) == 1 else None


@posting_stage("summary")
def replace_current_summary(
    config: GitLabConfig,
    run_id: str,
    body: str,
    *,
    review_identity: ReceiptReviewIdentity | None = None,
) -> bool:
    """Update and read back one current summary without retrying the write."""

    note_id = find_current_summary_note(config, run_id)
    if note_id is None:
        print(
            "Cannot identify exactly one current OCR summary; "
            "leaving the published advisory review unchanged.",
            file=sys.stderr,
        )
        return False
    if (
        review_identity is not None
        and publication_freshness_or_exit(config, review_identity) is not None
    ):
        return False
    write = update_plain_note(config, note_id, body)
    if not write.posted:
        return False
    with posting_stage("readback"):
        readback = gitlab_api.api_request(config, f"/notes/{note_id}", method="GET")
        return bool(
            isinstance(readback, dict)
            and is_own_bot_note(config, readback, "body")
            and readback.get("body") == build_marked_note_body(body)
        )


@posting_stage("publish")
def publish_finding_drafts(
    config: GitLabConfig,
    transaction: PostingTransaction,
    previous: BotCommentRefs,
    identity: ReceiptReviewIdentity | None,
    expected_count: int,
) -> bool:
    """Publish a finding batch, keeping an ambiguous attempt and cleaning only its pending tail."""

    ids = transaction.consume_drafts_for_publication()
    baseline = previous.all_draft_note_ids or previous.draft_note_ids
    if len(ids) != expected_count or set(ids).intersection(baseline):
        for pending in ids:
            if pending not in baseline and not gitlab_api.delete_draft_note(config, pending):
                print("Unattempted draft cleanup could not be confirmed.", file=sys.stderr)
        print(
            "Draft identities could not be confirmed; previous review preserved.", file=sys.stderr
        )
        return False
    for index, draft_id in enumerate(ids):
        if identity and publication_freshness_or_exit(config, identity) is not None:
            unattempted = ids[index:]
        elif not gitlab_api.publish_draft_note(config, draft_id):
            unattempted = ids[index + 1 :]
        else:
            continue
        for pending in unattempted:
            if not gitlab_api.delete_draft_note(config, pending):
                print("Unattempted draft cleanup could not be confirmed.", file=sys.stderr)
        print("Draft publication unconfirmed; previous review preserved.", file=sys.stderr)
        return False
    return True


def finalize_review_approval(
    config: GitLabConfig,
    previous_refs: BotCommentRefs,
    outcome: ReviewOutcome,
    transaction: PostingTransaction,
    eligibility: ApprovalEligibility,
    reviewed_commit: str,
    reviewed_author_id: int | None,
    run_id: str,
    render_summary: Callable[[ApprovalResult], str],
    publication: object = None,
    *,
    review_identity: ReceiptReviewIdentity | None = None,
    verify_summary: bool = False,
    analysis: analysis_job.Publication | None = None,
    history_summary: history_readback.SummaryChange | None = None,
) -> int:
    """Publish notes, manage exact-SHA approval, update summary, then clean old state."""

    publish_attempted = False
    published_draft = False
    unattempted_drafts: list[int] = []

    @posting_stage("other")
    def stop_current_review() -> int:
        if publish_attempted:
            baseline_drafts = set(previous_refs.all_draft_note_ids or previous_refs.draft_note_ids)
            unconfirmed_cleanup = False
            for note_id in unattempted_drafts:
                if note_id in baseline_drafts or not gitlab_api.delete_draft_note(config, note_id):
                    unconfirmed_cleanup = True
            print(
                "OCR draft publication is partial or unconfirmed: an attempted note may "
                "remain visible. Previous review was preserved; no old-note cleanup was "
                "attempted.",
                file=sys.stderr,
            )
            if unconfirmed_cleanup:
                print(
                    "OCR unattempted draft cleanup could not be confirmed; pending drafts "
                    "are not counted as published findings on a later run.",
                    file=sys.stderr,
                )
        else:
            rollback_current_run_comments(config, previous_refs, transaction)
        return 1

    with posting_stage("publish"):
        if (
            review_identity is not None
            and publication_freshness_or_exit(config, review_identity) is not None
        ):
            return stop_current_review()
        if review_identity is not None and post_mode() == "draft" and transaction.draft_note_ids:
            unattempted_drafts = list(transaction.consume_drafts_for_publication())
            for note_id in tuple(unattempted_drafts):
                if publication_freshness_or_exit(config, review_identity) is not None:
                    return stop_current_review()
                unattempted_drafts.pop(0)
                publish_attempted = True
                if not gitlab_api.publish_draft_note(config, note_id):
                    print(f"Failed to publish OCR draft note id={note_id}.", file=sys.stderr)
                    return stop_current_review()
                published_draft = True
        elif not finalize_posting(config, transaction):
            return publish_failure_exit(config, transaction)
    if (
        review_identity is not None
        and not eligibility.eligible
        and publication_freshness_or_exit(config, review_identity) is not None
    ):
        return stop_current_review()

    with posting_stage("summary"):
        provisional_body = summary_with_run_marker(
            render_summary(provisional_approval_result(eligibility)),
            run_id,
        )
    if (verify_summary or analysis is not None) and find_current_summary_note(
        config,
        run_id,
        build_marked_note_body(gitlab_api.bounded_note_text("", provisional_body)),
    ) is None:
        print("Review summary delivery unconfirmed; previous review preserved.", file=sys.stderr)
        return 1
    freshness_options = (
        {
            "review_identity": review_identity,
            "freshness_check": lambda: validate_posting_review_identity(config, review_identity),
        }
        if review_identity is not None
        else {}
    )
    execution = (
        execute_approval(
            config,
            eligibility,
            reviewed_commit,
            reviewed_author_id,
            **freshness_options,
        )
        if eligibility.eligible
        else ApprovalExecution(eligibility.result)
    )
    if execution.preserve_previous_review:
        stop_current_review()
        print(
            "OCR review identity could not be safely confirmed before approval; "
            "the previous review was preserved.",
            file=sys.stderr,
        )
        return 1
    # A staged Analysis draft is proof that primary publication passed.
    # Recovery may safely finish this exact draft after the original job is lost.
    delivery = None
    analysis_failed = False
    with posting_stage("summary"):
        if analysis is not None:
            try:
                delivery = analysis.stage(config, draft=post_mode() == "draft", emoji=post_emoji())
            except Unconfirmed as exc:
                print(str(exc), file=sys.stderr)
                analysis_failed = True
        final_summary = render_summary(execution.result)
        confirmed = None
        if delivery is not None:
            try:
                confirmed = delivery.publish()
            except Unconfirmed as exc:
                print(str(exc), file=sys.stderr)
                analysis_failed = True
        final_body = summary_with_run_marker(
            final_summary, run_id, analysis_note_id=confirmed.id if confirmed else None
        )
    if (
        review_identity is not None
        and publication_freshness_or_exit(config, review_identity) is not None
    ):
        return stop_current_review()
    summary_updated = final_body == provisional_body or replace_current_summary(
        config,
        run_id,
        final_body,
        **({"review_identity": review_identity} if review_identity is not None else {}),
    )
    if (
        review_identity is not None
        and publication_freshness_or_exit(config, review_identity) is not None
    ):
        return stop_current_review()
    if (
        not summary_updated
        and confirmed is not None
        and summary_with_run_marker(final_summary, run_id) == provisional_body
    ):
        print("Analysis link update unconfirmed. Primary review preserved.", file=sys.stderr)
        analysis_failed = True
    elif not summary_updated:
        if review_identity is not None:
            print(
                "Automatic approval summary update could not be confirmed; "
                "previous review preserved.",
                file=sys.stderr,
            )
            return stop_current_review()
        execution = ApprovalExecution(
            ApprovalResult(
                ApprovalStatus.FAILED,
                "the published approval status could not be safely confirmed",
            ),
        )
        print(
            "Automatic approval summary update failed after review publication.",
            file=sys.stderr,
        )

    if delivery is not None and confirmed is not None and summary_updated:
        with posting_stage("summary"):
            try:
                delivery.consume(confirmed)
            except Unconfirmed as exc:
                print(str(exc), file=sys.stderr)
                analysis_failed = True
    cleanup_options = (
        {
            "review_identity": review_identity,
            "transaction": transaction,
            "published_draft": published_draft,
        }
        if review_identity is not None
        else {}
    )
    if history_summary is not None:
        cleanup_options["history_summary"] = history_summary
    if publication is None:
        cleaned = finalize_previous_review_state(config, previous_refs, outcome, **cleanup_options)
    else:
        cleaned = finalize_previous_review_state(
            config, previous_refs, outcome, publication=publication, **cleanup_options
        )
    if cleaned is False:
        return 1
    if (analysis_failed or execution.result.status is ApprovalStatus.FAILED) and strict_posting():
        return 1
    if history_summary is not None and summary_updated:
        history_summary.body = build_marked_note_body(gitlab_api.bounded_note_text("", final_body))
        if confirmed is not None:
            history_summary.analysis = (confirmed.id, confirmed.text)
    return 0


DiffLineCache = dict[tuple[str, str, str], set[int]]
FileLineCache = dict[tuple[str, str], list[tuple[int, str]]]
ChangedPathCache = dict[tuple[str, str], list[str]]
MAX_CROSS_FILE_REMAP_PATHS = 200
MAX_REMAP_FILE_BYTES = 2_000_000
MAX_REMAP_DIFF_BYTES = 8_000_000


def _git_read_environment() -> dict[str, str]:
    """Return an isolated environment for untrusted-repository Git reads."""

    return {**isolated_git_environment(), "GIT_ALLOW_PROTOCOL": "", "GIT_NO_LAZY_FETCH": "1"}


def _git_read_prefix() -> list[str]:
    """Return Git arguments that disable repository-controlled hooks."""

    return read_only_git_prefix()


def changed_new_lines(
    refs: dict[str, str], path: str, cache: DiffLineCache | None = None
) -> set[int]:
    """Return changed new-file lines for a path from the reviewed Git diff."""

    cache_key = (refs["base_sha"], refs["head_sha"], path)
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    try:
        result = subprocess.run(
            [
                *_git_read_prefix(),
                "diff",
                "--unified=0",
                refs["base_sha"],
                refs["head_sha"],
                "--",
                path,
            ],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_git_read_environment(),
            text=True,
            timeout=15,
        )
    except (OSError, UnicodeDecodeError, subprocess.SubprocessError):
        lines: set[int] = set()
        if cache is not None:
            cache[cache_key] = lines
        return lines

    if result.returncode != 0:
        lines = set()
        if cache is not None:
            cache[cache_key] = lines
        return lines
    if len(result.stdout.encode("utf-8")) > MAX_REMAP_DIFF_BYTES:
        lines = set()
        if cache is not None:
            cache[cache_key] = lines
        return lines

    lines = set()
    for match in re.finditer(r"(?m)^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", result.stdout):
        start = int(match.group(1))
        length = int(match.group(2) or "1")
        if start <= 0 or length <= 0:
            continue
        lines.update(range(start, start + length))
    if cache is not None:
        cache[cache_key] = lines
    return lines


def changed_new_paths(refs: dict[str, str], cache: ChangedPathCache | None = None) -> list[str]:
    """Return changed new-file paths for the reviewed Git diff."""

    cache_key = (refs["base_sha"], refs["head_sha"])
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    try:
        result = subprocess.run(
            [
                *_git_read_prefix(),
                "diff",
                "--name-only",
                "--diff-filter=ACMR",
                "-z",
                refs["base_sha"],
                refs["head_sha"],
            ],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_git_read_environment(),
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        paths: list[str] = []
        if cache is not None:
            cache[cache_key] = paths
        return paths
    if result.returncode != 0:
        paths = []
        if cache is not None:
            cache[cache_key] = paths
        return paths

    if len(result.stdout) > MAX_REMAP_DIFF_BYTES:
        paths = []
        if cache is not None:
            cache[cache_key] = paths
        return paths
    try:
        paths = sorted(path.decode("utf-8") for path in result.stdout.split(b"\0") if path)
    except UnicodeDecodeError:
        paths = []
    if cache is not None:
        cache[cache_key] = paths
    return paths


def head_file_lines(
    refs: dict[str, str], path: str, cache: FileLineCache | None = None
) -> list[tuple[int, str]]:
    """Return non-blank head file lines with original 1-based line numbers."""

    cache_key = (refs["head_sha"], path)
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    try:
        size_result = subprocess.run(
            [*_git_read_prefix(), "cat-file", "-s", f"{refs['head_sha']}:{path}"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_git_read_environment(),
            text=True,
            timeout=15,
        )
        if (
            size_result.returncode != 0
            or int(size_result.stdout.strip() or "0") > MAX_REMAP_FILE_BYTES
        ):
            lines: list[tuple[int, str]] = []
            if cache is not None:
                cache[cache_key] = lines
            return lines
        file_text = subprocess.run(
            [*_git_read_prefix(), "show", f"{refs['head_sha']}:{path}"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_git_read_environment(),
            timeout=15,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        lines = []
        if cache is not None:
            cache[cache_key] = lines
        return lines
    if file_text.returncode != 0:
        lines = []
        if cache is not None:
            cache[cache_key] = lines
        return lines

    lines = [
        (line_number, line.rstrip())
        for line_number, line in enumerate(
            file_text.stdout.decode("utf-8", errors="replace").splitlines(), start=1
        )
        if line.strip()
    ]
    if cache is not None:
        cache[cache_key] = lines
    return lines


def unique_existing_code_line(
    refs: dict[str, str],
    path: str,
    comment: dict[str, Any],
    *,
    diff_line_cache: DiffLineCache | None = None,
    file_line_cache: FileLineCache | None = None,
) -> int:
    """Map existing_code to one changed line when the match is unambiguous."""

    existing = code_text(comment.get("existing_code")).strip("\n")
    if not existing:
        return 0
    needle = [line.rstrip() for line in existing.splitlines() if line.strip()]
    if not needle:
        return 0

    changed_lines = changed_new_lines(refs, path, diff_line_cache)
    if not changed_lines:
        return 0

    haystack = head_file_lines(refs, path, file_line_cache)
    if not haystack:
        return 0
    matches: list[int] = []
    width = len(needle)
    for index in range(0, max(0, len(haystack) - width + 1)):
        window = haystack[index : index + width]
        if [line_text for _, line_text in window] != needle:
            continue
        changed_anchor = next(
            (line_number for line_number, _ in window if line_number in changed_lines),
            0,
        )
        if changed_anchor > 0:
            matches.append(changed_anchor)
    return matches[0] if len(matches) == 1 else 0


def remap_existing_code_location(
    refs: dict[str, str],
    path: str,
    comment: dict[str, Any],
    *,
    diff_line_cache: DiffLineCache,
    file_line_cache: FileLineCache,
    changed_path_cache: ChangedPathCache,
) -> tuple[str, int]:
    """Map an anchorless OCR finding to one changed path and line when unambiguous."""

    if path:
        line = unique_existing_code_line(
            refs,
            path,
            comment,
            diff_line_cache=diff_line_cache,
            file_line_cache=file_line_cache,
        )
        if line > 0:
            return path, line
        return path, 0

    candidate_paths = changed_new_paths(refs, changed_path_cache)
    if len(candidate_paths) > MAX_CROSS_FILE_REMAP_PATHS:
        return path, 0

    matches: list[tuple[str, int]] = []
    for candidate_path in candidate_paths:
        if candidate_path == path:
            continue
        line = unique_existing_code_line(
            refs,
            candidate_path,
            comment,
            diff_line_cache=diff_line_cache,
            file_line_cache=file_line_cache,
        )
        if line > 0:
            matches.append((candidate_path, line))
            if len(matches) > 1:
                break

    return matches[0] if len(matches) == 1 else (path, 0)


def verified_partial_repository_coverage(
    result: dict[str, Any], identity: ReceiptReviewIdentity
) -> RepositoryCoverage:
    """Rebuild the original trees and native selected work before GitLab writes."""

    if identity.diff_base_sha is None:
        raise RepositoryEvidenceError("partial review has no original diff identity")
    reader = GitRepositoryReader(Path.cwd())
    plan = plan_gitlink_input(reader, identity.diff_base_sha, identity.source_sha)
    if plan is None:
        raise RepositoryEvidenceError("partial review has no changed gitlink")
    projection = make_gitlink_projection(reader, plan)
    metadata = result.get(TOOLKIT_RESULT_KEY)
    publication = metadata.get("publication") if isinstance(metadata, dict) else None
    if isinstance(publication, dict) and publication.get("state") == "publication-filtered":
        selected = selected_gitlink_proof_entries(
            projection,
            result,
            require_excluded_count=identity.schema_version == PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION,
        )
    else:
        if TOOLKIT_GITLINK_SELECTION_KEY in result:
            raise RepositoryEvidenceError("OCR gitlink selection proof is unexpected")
        selected = receipted_manifest_selection(
            projection, result, require_fresh_complete=True
        ).selected
    try:
        actual = coverage_from_projection(projection, selected, state="partial")
    except RepositoryCoverageError as exc:
        raise RepositoryEvidenceError("partial review selected coverage is invalid") from exc
    try:
        claimed = parse_repository_coverage(
            metadata["repository_coverage"], required_state="partial"
        )
    except (KeyError, TypeError, RepositoryCoverageError) as exc:
        raise RepositoryEvidenceError("partial review coverage is invalid") from exc
    if claimed != actual:
        raise RepositoryEvidenceError("partial review coverage disagrees with Git and OCR")
    verify_gitlink_projection(reader, projection)
    return actual


def verified_review_coverage(
    result: dict[str, Any], identity: ReceiptReviewIdentity
) -> ReviewCoverage:
    """Rebuild the full ordinary diff and selection before any GitLab write."""

    if identity.diff_base_sha is None:
        raise RepositoryEvidenceError("ordinary review has no original diff identity")
    reader = GitRepositoryReader(Path.cwd(), local_only=True)
    plan = plan_review_input(reader, identity.diff_base_sha, identity.source_sha)
    if plan.changes:
        raise RepositoryEvidenceError("ordinary review receipt contains a changed gitlink")
    try:
        with TemporaryDirectory(prefix="ocr-post-git-view-") as home:
            projection = make_gitlink_projection(reader, plan, ordinary_config_home=Path(home))
            metadata = result.get(TOOLKIT_RESULT_KEY)
            publication = metadata.get("publication") if isinstance(metadata, dict) else None
            filtered = (
                isinstance(publication, dict) and publication.get("state") == "publication-filtered"
            )
            selection = (
                selection_from_review_proof(projection, result)
                if filtered
                else receipted_manifest_selection(projection, result)
            )
            try:
                actual = coverage_from_selection(projection, selection)
                claimed = parse_review_coverage(metadata["review_coverage"])
            except (KeyError, TypeError, ReviewCoverageError) as exc:
                raise RepositoryEvidenceError("ordinary review coverage is invalid") from exc
            if claimed != actual:
                raise RepositoryEvidenceError("ordinary review coverage disagrees with Git and OCR")
            if filtered and isinstance(publication, dict) and "coverage_diagnostics" in publication:
                details = read_failed_coverage(
                    publication["coverage_diagnostics"], publication["original"]["failed"]
                )
                if details is None or not {record.path for record in details.records} <= {
                    entry.path for entry in selection.selected
                }:
                    raise RepositoryEvidenceError(
                        "OCR coverage diagnostics are outside the verified selection"
                    )
            verify_gitlink_projection(reader, projection)
            return actual
    except OSError as exc:
        raise RepositoryEvidenceError("OCR ordinary Git review inputs are unavailable") from exc


def verified_no_model_repository_coverage(status: PreExecutionStatus) -> RepositoryCoverage:
    """Rebuild a path-free gitlink-only advisory before publishing it."""

    reader = GitRepositoryReader(Path.cwd())
    plan = plan_gitlink_input(reader, status.diff_base_sha, status.source_sha)
    if plan is None:
        raise RepositoryEvidenceError("gitlink advisory has no changed gitlink")
    projection = make_gitlink_projection(reader, plan)
    try:
        actual = coverage_from_projection(projection, (), state="not_started")
    except RepositoryCoverageError as exc:
        raise RepositoryEvidenceError("gitlink advisory coverage is invalid") from exc
    try:
        claimed = parse_repository_coverage(
            status.repository_coverage, required_state="not_started"
        )
    except RepositoryCoverageError as exc:
        raise RepositoryEvidenceError("gitlink advisory coverage is invalid") from exc
    if claimed != actual:
        raise RepositoryEvidenceError("gitlink advisory coverage disagrees with Git")
    verify_gitlink_projection(reader, projection)
    return actual


def publication_range_and_diagram(
    result: dict[str, Any], metadata: dict[str, Any], mode: DiagramMode
) -> tuple[ReviewRange | None, DiagramResult]:
    """Bind immutable publication facts and isolate optional source/DLP failures."""

    review_range = parse_range_payload(metadata["range"])
    diagram = parse_diagram_payload(metadata["diagram"], review_range=review_range)
    if review_range is not None:
        if "manifest" in result:
            admit_native_range(result, review_range)
        elif metadata["publication"].get("state") != "publication-filtered":
            raise OcrResultContractError("verified range has no native manifest")
    if mode == "off":
        return review_range, DiagramResult("off", "disabled")
    if diagram.mode == "on" and mode == "spoiler":
        diagram = replace(diagram, mode="spoiler")
    if diagram.state != "generated":
        return review_range, diagram
    try:
        assert review_range is not None
        diagram = admit_candidate(
            diagram.mode,
            diagram.submission,
            review_range=review_range,
            output_calls=diagram.calls,
            read_source=DiagramSourceReader(Path.cwd(), review_range.head),
            forbidden_matcher=ForbiddenMatcher.compile(()),
            dlp_enabled=metadata["dlp"]["enabled"],
        )
    except Exception:
        diagram = replace(diagram, state="omitted-invalid", reason="unavailable", submission=None)
    if diagram.state == "omitted-invalid":
        diagram_warning()
    return review_range, diagram


class _RetryBeforeWrite(Exception):
    """Unwind a nested draft-position callback before the first write."""


def post_results(
    config: GitLabConfig, result: dict[str, Any], *, include_analysis: bool = False
) -> int:
    """Scope this publication and its cleanup to the validated GitLab diff version."""
    if is_workspace_result(result):
        return invalid_ocr_schema_exit(config, "workspace review is private")
    identity = validated_review_identity(result.get(TOOLKIT_RESULT_KEY))
    revision = (
        (identity.source_sha, identity.diff_version_id)
        if identity and identity.diff_version_id
        else None
    )
    token = REVIEW_REVISION.set(revision)
    try:
        return _post_results(config, result, include_analysis=include_analysis)
    except _RetryBeforeWrite:
        return TARGET_HEAD_CHANGED_EXIT
    finally:
        REVIEW_REVISION.reset(token)


def _post_results(config: GitLabConfig, result: dict[str, Any], *, include_analysis: bool) -> int:
    """Validate publication evidence before writing findings and return the posting exit code."""

    history = None
    if gitlab_history.KEY in result:
        result = result.copy()
        try:
            # Keep posting state separate from the signed review handoff.
            history = {**gitlab_history.verify(result), "relays": {}}
        except gitlab_history.UNAVAILABLE:
            print(
                "GitLab history could not be verified. Run a full review before posting.",
                file=sys.stderr,
            )
            return 1
    if history and "repeat" in history:
        try:
            identity = validated_review_identity(result.get(TOOLKIT_RESULT_KEY))
            if identity is None:
                raise ValueError("unverified repeat")
            if validate_posting_review_identity(config, identity).policy_advanced:
                raise ValueError("review policy changed")
            deadline = monotonic() + gitlab_history.LOOKUP_SECONDS
            if not gitlab_history.producer_available(history, deadline=deadline):
                raise ValueError("missing repeat origin")
            if history["enriched"] or "metadata" in history["live"]:
                history_readback.verify_inputs(config, history, deadline=deadline)
            else:
                history_readback.verify_gateway(history)
            job = history["body"]["job"]
            current = history_readback.readback(
                config, head=job["head"], base=job["base"], deadline=deadline
            )
            if current.digest != history["repeat"]:
                raise ValueError("changed publication")
            gitlab_history.write_repeat(history)
        except gitlab_history.UNAVAILABLE:
            print(
                "GitLab history: cannot confirm published review. Run a full review.",
                file=sys.stderr,
            )
            return 1
        print(
            "GitLab history: kept the existing report and discussions without writes.",
            file=sys.stderr,
        )
        return 0
    lost_history = False
    if history and history["body"].get("version") == 2:
        body = history["body"]
        job = body["job"]
        deadline = monotonic() + gitlab_history.LOOKUP_SECONDS
        try:
            if history["skipped"] and not gitlab_history.producer_available(
                history, deadline=deadline, export=history["relays"]
            ):
                raise ValueError("review origin unavailable")
            if not body["discussion"]:
                raise ValueError("no discussion snapshot")
            before = history_readback.readback(
                config, head=job["head"], base=job["base"], deadline=deadline
            )
            if before.digest != body["discussion"]:
                raise ValueError("review discussions changed")
            history_readback.verify_inputs(config, history, deadline=deadline)
            history["before"] = before
        except gitlab_history.UNAVAILABLE:
            # Current review delivery is independent of permission to carry prior work.
            history["export"] = False
            lost_history = bool(history["skipped"])
            if not lost_history:
                print("GitLab history: no inventory, reason=unverified_context", file=sys.stderr)
    elif history:
        try:
            if "metadata" in history.get("live", {}):
                history_readback.verify_inputs(
                    config, history, deadline=monotonic() + gitlab_history.LOOKUP_SECONDS
                )
            else:
                history_readback.verify_gateway(history)
        except gitlab_history.UNAVAILABLE:
            lost_history = bool(history["skipped"])
            if not lost_history:
                # Full review delivery does not depend on optional history export.
                print("GitLab history: no inventory, reason=unverified_context", file=sys.stderr)
                history = None
        else:
            if history["skipped"]:
                lost_history = not gitlab_history.producer_available(
                    history, export=history["relays"]
                )
    if history and "repeat_inputs" in history and "before" not in history:
        job = history["body"]["job"]
        try:
            history["before"] = history_readback.readback(
                config, head=job["head"], base=job["base"]
            )
        except gitlab_history.UNAVAILABLE:
            history.pop("repeat_inputs")
    if lost_history:
        print("GitLab history changed or became unavailable. Run a full review.", file=sys.stderr)
    code = _publish_results(config, result, include_analysis, history, lost_history)
    return 1 if lost_history and code == 0 else code


def _publish_results(
    config: GitLabConfig,
    result: dict[str, Any],
    include_analysis: bool,
    history: dict[str, Any] | None,
    lost_history: bool,
) -> int:
    """Publish fresh findings even if a narrowed review lost its parent."""
    if REUSE_RESULT_KEY in result:
        return invalid_ocr_schema_exit(config, "local review with reuse is private")
    try:
        post_diagram_mode = parse_diagram_mode(
            os.environ.get("OCR_REVIEW_DIAGRAM_MODE"), local=False
        )
    except DiagramError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if config.current_user_id is None:
        print(
            "Cannot resolve current GitLab user; refusing to publish OCR review notes.",
            file=sys.stderr,
        )
        print_posting_failure_banner()
        return 1

    if TOOLKIT_PRIVATE_DIAGNOSTIC_KEY in result:
        return invalid_ocr_schema_exit(
            config, "private diagnostic result is not publication-eligible"
        )

    toolkit_metadata = result.get(TOOLKIT_RESULT_KEY)
    if TOOLKIT_RESULT_KEY in result and not toolkit_receipt_is_valid(toolkit_metadata):
        print(
            "Toolkit review receipt is invalid; no merge-request note was written. "
            "Previous review preserved.",
            file=sys.stderr,
        )
        return 1
    receipt_identity = validated_review_identity(toolkit_metadata)
    if toolkit_metadata is None and gitlab_ci_profile_present():
        print(
            "GitLab CI review result has no authenticated current receipt; no merge-request "
            "note was written and previous review was preserved.",
            file=sys.stderr,
        )
        return 1
    if (
        receipt_identity is not None
        and receipt_identity.schema_version not in CURRENT_POSTING_RECEIPT_VERSIONS
    ):
        print(
            "Historical toolkit receipt is readback-only; current publication requires "
            "a current review identity. Previous review preserved.",
            file=sys.stderr,
        )
        return 1
    review_range = None
    diagram = None
    if receipt_identity is not None:
        try:
            review_range, diagram = publication_range_and_diagram(
                result, toolkit_metadata, post_diagram_mode
            )
        except (OcrResultContractError, DiagramError):
            print(
                "Review range or diagram receipt is invalid; previous review preserved.",
                file=sys.stderr,
            )
            return 1
    repository_coverage: RepositoryCoverage | None = None
    if (
        receipt_identity is not None
        and receipt_identity.schema_version == PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION
    ):
        try:
            repository_coverage = verified_partial_repository_coverage(result, receipt_identity)
        except (RepositoryEvidenceError, OSError) as exc:
            print(
                f"Partial review could not be revalidated ({exc}); no merge-request note "
                "was written. Previous review preserved.",
                file=sys.stderr,
            )
            return 1
    ordinary_coverage: ReviewCoverage | None = None
    if (
        receipt_identity is not None
        and receipt_identity.schema_version == TOOLKIT_RESULT_SCHEMA_VERSION
    ):
        try:
            ordinary_coverage = verified_review_coverage(result, receipt_identity)
        except (RepositoryEvidenceError, OSError) as exc:
            print(
                f"Ordinary review coverage could not be revalidated ({exc}); no merge-request "
                "note was written. Previous review preserved.",
                file=sys.stderr,
            )
            return 1
    constrained_target = unprotected_target_limitation(toolkit_metadata)
    policy_anchor_sha = protected_policy_anchor_sha(toolkit_metadata)
    publication = toolkit_metadata.get("publication") if toolkit_metadata is not None else None
    publication_state = "direct" if toolkit_metadata is None else publication_dlp_state(publication)
    if publication_state is None:
        print(
            "Toolkit receipt publication state is invalid; no merge-request note was written. "
            "Previous review preserved.",
            file=sys.stderr,
        )
        return 1

    advisory = None
    if TOOLKIT_ADVISORY_KEY in result:
        try:
            advisory = parse_toolkit_advisory(result[TOOLKIT_ADVISORY_KEY])
        except OcrResultMalformed as exc:
            return invalid_ocr_schema_exit(config, str(exc))
        if not toolkit_receipt_is_valid(toolkit_metadata):
            return invalid_ocr_schema_exit(
                config,
                "OCR toolkit advisory is not bound to a valid receipt",
            )
    ocr_core_advisory_summary = format_ocr_core_advisory(advisory)

    comments_value = result.get("comments", [])
    warnings_value = result.get("warnings", [])
    tool_calls_summary = format_tool_calls_summary(result.get("tool_calls"))
    read_miss_counts = (
        toolkit_metadata["tool_execution"].get("read_miss_breakdown")
        if receipt_identity is not None and toolkit_metadata is not None
        else None
    )
    mcp_usage_summary = format_mcp_usage_summary(result.get(TOOLKIT_RESULT_KEY))
    token_usage_summary = format_token_usage_summary(result)
    review_model = toolkit_metadata.get("review_model") if toolkit_metadata is not None else None
    review_runtime = (
        toolkit_metadata.get("review_runtime") if toolkit_metadata is not None else None
    )
    analysis = None
    if (
        receipt_identity is not None
        and toolkit_metadata is not None
        and include_analysis
        and (
            "analysis_hmac_sha256" in toolkit_metadata
            or review_analysis.PRIVATE_RESULT_KEY in result
        )
    ):
        analysis = analysis_job.Publication(
            result.get(review_analysis.PRIVATE_RESULT_KEY),
            toolkit_metadata.get("analysis_hmac_sha256"),
            toolkit_metadata["review"],
        )
    native_llm = result.get("llm")
    if not isinstance(native_llm, dict) or native_llm.get("model") != review_model:
        review_model = None
    try:
        outcome = parse_result_outcome(result)
    except OcrResultContractError as exc:
        return invalid_ocr_schema_exit(config, str(exc))
    if ordinary_coverage is not None and outcome.manifest_present:
        outcome = replace(outcome, excluded_count=ordinary_coverage.excluded)
    if readback_omitted := readback_omitted_findings(result):
        outcome = replace(outcome, publication_incomplete=True)
        print(f"Omitted {readback_omitted} finding(s) with redacted locations at readback.")
    outcome_message = clean_text(result.get("message"))

    if not isinstance(comments_value, list):
        return invalid_ocr_schema_exit(config, "field 'comments' must be a list")
    if not isinstance(warnings_value, list):
        return invalid_ocr_schema_exit(config, "field 'warnings' must be a list")
    if publication_state == "publication-filtered" and not _filtered_handoff_matches(
        result, publication, outcome
    ):
        return invalid_ocr_schema_exit(
            config, "filtered result contradicts its publication receipt"
        )

    comments: list[dict[str, Any]] = []
    for index, comment in enumerate(comments_value):
        if not isinstance(comment, dict):
            return invalid_ocr_schema_exit(config, f"field 'comments[{index}]' must be an object")
        comments.append(comment)

    # Approval policy consumes the complete authoritative OCR finding set,
    # before reviewer suppression or the publication cap can hide a blocker.
    approval_comments = list(comments)

    warnings = warnings_value
    try:
        summary_outcome = publication_outcome_for_summary(outcome, publication)
    except OcrResultContractError as exc:
        return invalid_ocr_schema_exit(config, str(exc))
    if ordinary_coverage is not None:
        summary_outcome = replace(summary_outcome, excluded_count=ordinary_coverage.excluded)
    filtered_diagnostics = (
        read_failed_coverage(publication.get("coverage_diagnostics"), summary_outcome.failed_count)
        if ordinary_coverage is not None and isinstance(publication, dict)
        else None
    )
    coverage_diagnostics = filtered_diagnostics or normalize_coverage_diagnostics(
        summary_outcome,
        warnings,
        legacy_warning_fallback=publication_state != "publication-filtered",
    )
    if summary_outcome.kind == "failed":
        freshness_exit = publication_freshness_or_exit(config, receipt_identity)
        if freshness_exit is not None:
            return freshness_exit
        return post_manifest_failure()

    billing_reason = llm_billing_failure_reason(warnings)
    if billing_reason is not None:
        freshness_exit = publication_freshness_or_exit(config, receipt_identity)
        if freshness_exit is not None:
            return freshness_exit
        print(
            "OCR reported an LLM provider billing/quota failure; refusing to publish normal review notes.",
            file=sys.stderr,
        )
        return post_llm_provider_failure(config, billing_reason)

    previous_bot_comment_refs = collect_previous_bot_comment_refs(config)
    transaction = PostingTransaction()
    if previous_bot_comment_refs is None:
        print(
            "Cannot collect previous OCR bot comments reliably; refusing to publish "
            "new OCR review notes so resolved, /ocr suppress, and /ocr resolve state is preserved.",
            file=sys.stderr,
        )
        print_posting_failure_banner()
        return 1 if strict_posting() else 0

    comments = [comment for comment in comments if not stub_content(comment.get("content"))]
    stub_count = len(approval_comments) - len(comments)
    if stub_count:
        # A dropped item cannot replace previous findings, even when the
        # native review completed and the new summary has no visible items.
        transaction.stubs_only_omission = not preserves_previous_findings(outcome, receipt_identity)
        outcome = replace(outcome, publication_incomplete=True)
        print(f"OCR comments dropped reason=stub_content count={stub_count}", file=sys.stderr)
    annotate_comment_fingerprints(comments)

    comments, suppressed_count = filter_suppressed_comments(comments, previous_bot_comment_refs)
    if suppressed_count:
        print(
            f"Suppressed {suppressed_count} OCR comment(s) at locations resolved or "
            "suppressed by the reviewer."
        )
    comments = unique_publication_comments(approval_comments, comments)
    carried_forward_count = 0
    if preserves_previous_findings(outcome, receipt_identity):
        comments, carried_forward_count = filter_previously_published_comments(
            comments, previous_bot_comment_refs, review_comments=approval_comments
        )
        if carried_forward_count:
            print(
                f"Preserved {carried_forward_count} matching finding(s) from the previous "
                "OCR review instead of publishing duplicates."
            )
    diff_line_cache: DiffLineCache = {}
    file_line_cache: FileLineCache = {}
    changed_path_cache: ChangedPathCache = {}

    def locate_comment(raw_comment: dict[str, Any], refs: dict[str, str] | None) -> dict[str, Any]:
        path = clean_text(raw_comment.get("path"))
        line = comment_line(raw_comment)
        if refs and line <= 0:
            remapped_path, remapped_line = remap_existing_code_location(
                refs,
                path,
                raw_comment,
                diff_line_cache=diff_line_cache,
                file_line_cache=file_line_cache,
                changed_path_cache=changed_path_cache,
            )
            if remapped_line > 0:
                path = remapped_path
                line = remapped_line
                raw_comment["path"] = remapped_path
                raw_comment["line"] = remapped_line
                raw_comment.pop("old_path", None)
                print(
                    "Inline posting remapped missing line from existing_code, "
                    f"path={path!r}, line={line!r}.",
                    file=sys.stderr,
                )

        return raw_comment

    matched_roots: set[tuple[str, Anchor]] = set()
    fallback_matches = 0
    if receipt_identity and previous_bot_comment_refs.current_findings:
        current_refs = exact_receipt_diff_refs(receipt_identity)
        comments, current_matches = filter_cross_revision_repeats(
            comments,
            previous_bot_comment_refs.current_inline_roots,
            receipt_identity.source_sha,
            matched_roots=matched_roots,
            locate_missing=lambda item: locate_comment(item, current_refs),
        )
        carried_forward_count += current_matches
        if not preserves_previous_findings(outcome, receipt_identity):
            comments, fallback_matches = filter_previously_published_comments(
                comments, previous_bot_comment_refs, fallback_only=True
            )
            carried_forward_count += fallback_matches
    # Several incoming comments can resolve to one root. Legacy suppression
    # without a proven current position cannot clear an open finding.
    previous_open = (
        previous_bot_comment_refs.current_findings > len(matched_roots) + fallback_matches
    )
    if receipt_identity is not None:
        comments, cross_revision_count = filter_cross_revision_repeats(
            comments,
            previous_bot_comment_refs.previous_inline_roots,
            receipt_identity.source_sha,
        )
        carried_forward_count += cross_revision_count
    dlp_signal = publication_dlp_signal(
        publication,
        carried_forward_comments=(
            carried_forward_count if publication_state == "publication-filtered" else 0
        ),
    )
    dlp_details = format_publication_dlp_details(dlp_signal)
    if dlp_signal is not None:
        print(
            "OCR toolkit telemetry event: "
            + json.dumps(dlp_signal, sort_keys=True, separators=(",", ":"))
        )

    publishable_comment_count = len(comments)
    publish_limit = max_post_comments()
    omitted_count = max(0, publishable_comment_count - publish_limit)
    if omitted_count:
        print(
            f"Omitting {omitted_count} OCR comment(s) because OCR_MAX_POST_COMMENTS="
            f"{publish_limit}.",
            file=sys.stderr,
        )
        comments = comments[:publish_limit]

    emoji = post_emoji()
    badge_mode = post_badges()
    approval_setting = auto_approve()
    approval_eligibility = evaluate_approval_policy(
        approval_setting,
        outcome,
        approval_comments,
        warnings,
        omitted_count + stub_count,
        result.get(TOOLKIT_RESULT_KEY),
    )
    if previous_open and approval_eligibility.eligible:
        approval_eligibility = ApprovalEligibility(
            False,
            ApprovalResult(
                ApprovalStatus.NOT_ELIGIBLE, report_labels()["outcome_text_previous_open"]
            ),
        )
    summary_run_id = secrets.token_hex(16)
    receipt_sha, reviewed_author_id = approval_receipt_identity(result.get(TOOLKIT_RESULT_KEY))
    reviewed_commit = receipt_sha or reviewed_sha()
    publication_lifecycle: GitLabMergeRequestLifecycle | None = None
    summary_status = (
        "skipped"
        if summary_outcome.kind == "skipped"
        else "budget_exceeded"
        if summary_outcome.budget_exceeded
        else "partial"
        if summary_outcome.excluded_count
        or summary_outcome.waived_count
        or summary_outcome.reused_count
        else "publication-filtered"
        if publication_state == "publication-filtered"
        and summary_outcome.kind in {"clean", "warning"}
        else summary_outcome.kind
    )
    # This status describes the text review only. Approval, retention and
    # machine-readable coverage still consume the original outcome.
    binary_excluded_count = 0
    if (
        ordinary_coverage is not None
        and repository_coverage is None
        and summary_status == "partial"
        and summary_outcome.kind in {"clean", "partial"}
        and summary_outcome.manifest_present
        and summary_outcome.completed_count
        == summary_outcome.selected_count
        == ordinary_coverage.selected
        > 0
        and not (
            summary_outcome.failed_count
            or summary_outcome.waived_count
            or summary_outcome.reused_count
            or summary_outcome.publication_incomplete
            or publication_state == "publication-filtered"
            or warnings
            or omitted_count
            or stub_count
            or readback_omitted
        )
        and ordinary_coverage.exclusion_reasons["binary"] == ordinary_coverage.excluded > 0
    ):
        binary_excluded_count = ordinary_coverage.excluded
        summary_status = "clean"
    exclusion_reasons = ordinary_coverage.exclusion_reasons if ordinary_coverage else None
    reviewer_guide = format_reviewer_guide(
        comments,
        omitted_count,
        outcome_status=summary_status,
        coverage_summary=coverage_description(summary_outcome, report_labels()),
        readback_omitted_count=readback_omitted,
        carried_forward_count=carried_forward_count,
    )

    enriched_history = bool(history and history["body"].get("version") == 2)
    capture_publication = enriched_history or bool(history and "repeat_inputs" in history)
    history_summary = history_readback.SummaryChange()
    history_writes: list[dict[str, Any]] = []
    if history and history["skipped"]:
        key = "gitlab_history_lost" if lost_history else "gitlab_history"
        if enriched_history:
            key = "gitlab_history_groups_lost" if lost_history else "gitlab_history_groups"
        note = report_labels()[key].format(count=len(history["skipped"]))
        reviewer_guide = f"{note}\n\n{reviewer_guide}"
        approval_eligibility = ApprovalEligibility(
            False,
            ApprovalResult(ApprovalStatus.NOT_ELIGIBLE, report_labels()["gitlab_partial_approval"]),
        )

    def finish(code: int) -> int:
        """Only successful publication can seed a future job."""
        if code == 0 and history and capture_publication:
            if lost_history or not history.get("export", True):
                return code
            from ocr_toolkit import gitlab_history_groups

            try:
                if (
                    not receipt_identity
                    or not receipt_identity.diff_version_id
                    or not receipt_identity.diff_base_sha
                    or history_summary.body is None
                    or len(history_writes) + carried_forward_count != len(result["comments"])
                    or readback_omitted
                ):
                    raise ValueError("incomplete GitLab history delivery")
                digest = history_readback.after_post(
                    config,
                    history["before"],
                    head=receipt_identity.source_sha,
                    base=receipt_identity.diff_base_sha,
                    version=receipt_identity.diff_version_id,
                    summary=history_summary.body,
                    comments=history_writes,
                    removed_summaries=tuple(history_summary.removed),
                    analysis=history_summary.analysis,
                )
                if "repeat_inputs" in history:
                    history["body"]["published"] = dict(
                        inputs=history["repeat_inputs"], discussion=digest
                    )
                if enriched_history:
                    gitlab_history_groups.publish(
                        history["body"],
                        digest,
                        previous_bot_comment_refs.open_finding_paths,
                        relays=history.get("relays"),
                    )
            except gitlab_history.UNAVAILABLE:
                if enriched_history:
                    print(
                        "GitLab history: no inventory, reason=unverified_publication. "
                        "Posting completed. Do not retry writes to recover history.",
                        file=sys.stderr,
                    )
        if (
            code == 0
            and history
            and not enriched_history
            and not lost_history
            and (not history["skipped"] or history["body"].get("parent"))
        ):
            try:
                gitlab_history.publish(
                    history["body"],
                    open_paths=previous_bot_comment_refs.open_finding_paths,
                    relays=history.get("relays"),
                )
            except gitlab_history.UNAVAILABLE:
                print("GitLab history could not be exported.", file=sys.stderr)
        return code

    attempted_write = False

    def before_create(*, draft_inline: bool = False) -> bool:
        """Only the first create can still safely yield a fresh job."""
        nonlocal attempted_write
        if attempted_write:
            if draft_inline:
                # The discussion caller owns rollback on draft creation failure.
                return publication_freshness_or_exit(config, receipt_identity) is None
            return current_publication_or_rollback(
                config, receipt_identity, previous_bot_comment_refs, transaction
            )
        decision = publication_freshness_or_exit(config, receipt_identity, result)
        if decision == TARGET_HEAD_CHANGED_EXIT:
            raise _RetryBeforeWrite
        if decision is not None:
            return False
        attempted_write = True
        return True

    if publishable_comment_count == 0:
        if receipt_identity is not None:
            freshness_exit = publication_freshness_or_exit(config, receipt_identity, result)
            if freshness_exit is not None:
                return freshness_exit
        else:
            publication_lifecycle, lifecycle_exit = publication_lifecycle_or_exit(
                config, toolkit_metadata, reviewed_commit
            )
            if lifecycle_exit is not None:
                return lifecycle_exit
            if publication_lifecycle is not None and publication_lifecycle.state != "opened":
                approval_eligibility = terminal_approval_eligibility(publication_lifecycle.state)

        def render_no_comments_summary(approval_result: ApprovalResult) -> str:
            """Render the no-findings summary with one approval state."""

            return summarize_result(
                total=0,
                inline_count=0,
                fallback_count=0,
                warning_count=len(warnings),
                stub_count=stub_count,
                readback_omitted_count=readback_omitted,
                comments=(),
                tool_calls_summary=tool_calls_summary,
                read_miss_counts=read_miss_counts,
                mcp_usage_summary=mcp_usage_summary,
                token_usage_summary=token_usage_summary,
                review_model=review_model,
                review_runtime=review_runtime,
                ocr_core_advisory_summary=ocr_core_advisory_summary,
                publication_dlp_details=dlp_details,
                reviewer_guide=reviewer_guide,
                reviewed_sha=reviewed_commit,
                review_range=review_range,
                diagram=diagram,
                mr_head_sha=mr_head_sha(),
                outcome_status=summary_status,
                outcome_message=outcome_message,
                coverage_summary=summary_outcome.coverage_summary,
                repository_coverage_summary=(
                    repository_coverage_summary(repository_coverage)
                    if repository_coverage is not None
                    else ""
                ),
                binary_excluded_count=binary_excluded_count,
                exclusion_reasons=exclusion_reasons,
                coverage_diagnostics=coverage_diagnostics,
                coverage_outcome=summary_outcome,
                warnings=warnings,
                suppressed_count=suppressed_count,
                carried_forward_count=carried_forward_count,
                previous_open=previous_open,
                approval_result=approval_result,
                unprotected_target=constrained_target,
                protected_policy_anchor_sha=policy_anchor_sha,
                merge_request_lifecycle=(
                    publication_lifecycle.state
                    if publication_lifecycle is not None and publication_lifecycle.state != "opened"
                    else ""
                ),
                emoji=emoji,
            )

        with posting_stage("summary"):
            body = summary_with_run_marker(
                render_no_comments_summary(provisional_approval_result(approval_eligibility)),
                summary_run_id,
            )
            if not before_create():
                return 1
            response = post_review_note_bounded(config, "", body, transaction)
        if response is None:
            print("Failed to create OCR no-comments note.", file=sys.stderr)
            return posting_failure_exit(config, previous_bot_comment_refs, transaction)
        return finish(
            finalize_review_approval(
                config,
                previous_bot_comment_refs,
                outcome,
                transaction,
                approval_eligibility,
                reviewed_commit,
                reviewed_author_id,
                summary_run_id,
                render_no_comments_summary,
                publication=publication,
                **({"history_summary": history_summary} if capture_publication else {}),
                review_identity=receipt_identity,
                verify_summary=bool(transaction.draft_note_ids),
                **({"analysis": analysis} if analysis is not None else {}),
            )
        )

    if receipt_identity is not None:
        refs = exact_receipt_diff_refs(receipt_identity)
        freshness_exit = publication_freshness_or_exit(config, receipt_identity, result)
        if freshness_exit is not None:
            return freshness_exit
    else:
        refs = get_diff_refs(config)
        publication_lifecycle, lifecycle_exit = publication_lifecycle_or_exit(
            config, toolkit_metadata, reviewed_commit
        )
        if lifecycle_exit is not None:
            return lifecycle_exit
        if publication_lifecycle is not None and publication_lifecycle.state != "opened":
            approval_eligibility = terminal_approval_eligibility(publication_lifecycle.state)
    for comment in comments:
        comment["_ocr_fallback_digest"] = fallback_digest(comment)
    located_comments = [locate_comment(comment, refs) for comment in comments]
    finding_digests = (
        {id(comment): repeat_digest(comment) for comment in located_comments}
        if receipt_identity
        else {}
    )
    suggestion_sources = SuggestionSourceReader(
        Path.cwd(), refs["head_sha"] if refs else "", located_comments
    )
    positions = (
        DraftPositions(
            config,
            refs,
            receipt_identity.diff_version_id if receipt_identity else None,
            suggestion_sources.line_counts(located_comments),
            lambda: changed_new_paths(refs, changed_path_cache),
        )
        if refs and post_mode() == "draft"
        else None
    )
    expected_positions: dict[str, dict[str, Any]] = {}
    pending_inline: dict[str, tuple[dict[str, Any], SuggestionDecision]] = {}
    expected_inline_bodies: dict[str, str] = {}
    fallback_bodies: dict[str, str] = {}
    finding_stage = "drafts" if post_mode() == "draft" else "publish"
    inline_count = 0
    failed_comments: list[tuple[dict[str, Any], SuggestionDecision]] = []
    fallback_reasons: Counter[str] = Counter()
    outside_paths: set[str] = set()
    for raw_comment in located_comments:
        path = clean_text(raw_comment.get("path"))
        old_path = clean_text(raw_comment.get("old_path")) or None
        line = comment_line(raw_comment)
        suggestion_decision = suggestion_sources.evaluate(raw_comment, path)
        if not refs or not path or line <= 0:
            reason = inline_skip_reason(refs, path, line)
            print(
                f"Inline posting skipped reason={reason}, path={path!r}, line={line!r}; "
                "will publish as fallback.",
                file=sys.stderr,
            )
            fallback_reasons[reason] += 1
            failed_comments.append((raw_comment, suggestion_decision))
            continue

        with posting_stage(finding_stage):
            if positions is None and not before_create():
                return 1
            inline_result = post_review_discussion(
                config=config,
                path=path,
                line=line,
                body=format_inline_comment(
                    raw_comment,
                    suggestion_decision=suggestion_decision,
                    emoji=emoji,
                    badge_mode=badge_mode,
                ),
                refs=refs,
                transaction=transaction,
                repeat=finding_digests.get(id(raw_comment))
                if receipt_identity
                and suggestion_decision.state
                in {SuggestionState.ABSENT, SuggestionState.ACTIONABLE}
                else None,
                fingerprint=clean_text(raw_comment.get("_ocr_fingerprint")) or None,
                old_path=old_path,
                draft_position=positions.resolve if positions else None,
                before_draft_create=(lambda: before_create(draft_inline=True))
                if receipt_identity and positions
                else None,
            )

        if inline_result.posted:
            attempted_write = True
            if (
                capture_publication
                and inline_result.expected_body
                and inline_result.expected_position
            ):
                witness: dict[str, Any] = dict(
                    body=inline_result.expected_body, position=inline_result.expected_position
                )
                if inline_result.discussion_note_id is not None:
                    witness.update(
                        id=inline_result.discussion_note_id,
                        discussion_id=inline_result.discussion_id,
                    )
                history_writes.append(witness)
            if inline_result.create_kind == "draft":
                if not inline_result.write_id or inline_result.write_id in pending_inline:
                    return posting_failure_exit(config, previous_bot_comment_refs, transaction)
                if inline_result.expected_position is not None:
                    expected_positions[inline_result.write_id] = inline_result.expected_position
                if inline_result.expected_body is not None:
                    expected_inline_bodies[inline_result.write_id] = inline_result.expected_body
                pending_inline[inline_result.write_id] = (raw_comment, suggestion_decision)
            else:
                inline_count += 1
        elif inline_result.invalid_position:
            reason = positions.rejection_reason(path) if positions else "invalid_position"
            if reason == "outside_gitlab_diff":
                outside_paths.add(path)
            else:
                print(
                    f"Inline posting skipped reason={reason}, path={path!r}, line={line!r}; "
                    "will publish as fallback.",
                    file=sys.stderr,
                )
            fallback_reasons[reason] += 1
            failed_comments.append((raw_comment, suggestion_decision))
        else:
            print(
                f"Inline posting failed reason={inline_result.status}, "
                f"path={path!r}, line={line!r}; refusing fallback because only "
                "a definite invalid-position rejection permits fallback.",
                file=sys.stderr,
            )
            rollback_current_run_comments(config, previous_bot_comment_refs, transaction)
            print_posting_failure_banner()
            return 1

    if outside_paths:
        examples = ", ".join(ascii(p[:100]) for p in sorted(outside_paths)[:5])
        print(
            "Inline posting skipped reason=outside_gitlab_diff "
            f"comments={fallback_reasons['outside_gitlab_diff']} paths={len(outside_paths)} "
            f"examples=[{examples}]; will publish as fallback.",
            file=sys.stderr,
        )

    if pending_inline:
        if not publish_finding_drafts(
            config, transaction, previous_bot_comment_refs, receipt_identity, len(pending_inline)
        ):
            return 1
        visible = published_writes(
            config,
            set(pending_inline),
            inline=True,
            positions=expected_positions,
            bodies=expected_inline_bodies,
        )
        if visible is None:
            print("Inline draft readback unconfirmed; previous review preserved.", file=sys.stderr)
            return 1
        inline_count += len(visible)
        for marker, finding in pending_inline.items():
            if marker not in visible:
                failed_comments.append(finding)
                fallback_reasons["missing_published_note"] += 1
        # The consumed draft IDs no longer denote pending notes. Later failure
        # cleanup must only touch notes from the remaining publication phase.
        transaction = transaction.next_draft_batch()

    if failed_comments:
        labels = report_labels()
        intro = fallback_intro(labels, fallback_reasons)
        fallback_chunks = fallback_comment_batches(
            failed_comments,
            emoji=emoji,
            badge_mode=badge_mode,
        )

        for index, (fallback_chunk, identities) in enumerate(fallback_chunks, start=1):
            fallback_title = labels["fallback_title"].format(
                index=index, total=len(fallback_chunks)
            )
            fallback_body = f"{intro}\n\n{fallback_chunk}"

            with posting_stage(finding_stage):
                if not before_create():
                    return 1
                draft_fallback = post_mode() == "draft"
                if receipt_identity or draft_fallback:
                    marker = secrets.token_hex(16)
                    content = f"{fallback_title}\n\n{fallback_body}"
                    fallback_title = f"{build_write_marker(marker)}\n{fallback_manifest(identities, content)}\n{fallback_title}"
                if draft_fallback:
                    fallback_bodies[marker] = build_marked_note_body(
                        gitlab_api.bounded_note_text(fallback_title, fallback_body)
                    )
                fallback_response = post_review_note_bounded(
                    config,
                    fallback_title,
                    fallback_body,
                    transaction,
                )

            if fallback_response is None:
                print("Failed to create OCR fallback note.", file=sys.stderr)
                failure_exit = posting_failure_exit(config, previous_bot_comment_refs, transaction)
                return 1 if fallback_bodies else failure_exit

    if fallback_bodies:
        if not publish_finding_drafts(
            config, transaction, previous_bot_comment_refs, receipt_identity, len(fallback_bodies)
        ):
            return 1
        if (
            published_writes(config, set(fallback_bodies), inline=False, bodies=fallback_bodies)
            != fallback_bodies.keys()
        ):
            print("Fallback delivery unconfirmed; previous review preserved.", file=sys.stderr)
            return 1
        transaction = transaction.next_draft_batch()

    if omitted_count:
        with posting_stage(finding_stage):
            if not before_create():
                return 1
            omitted_response = post_review_note_bounded(
                config,
                report_labels()["omitted_title"],
                format_omitted_comments_summary(
                    publishable_total=publishable_comment_count,
                    publish_limit=publish_limit,
                    omitted=omitted_count,
                ),
                transaction,
            )
        if omitted_response is None:
            print("Failed to create OCR omitted-comments note.", file=sys.stderr)
            failure_exit = posting_failure_exit(config, previous_bot_comment_refs, transaction)
            return 1 if pending_inline or fallback_bodies else failure_exit

    def render_findings_summary(approval_result: ApprovalResult) -> str:
        """Render the findings summary with one approval state."""

        return summarize_result(
            total=len(comments),
            inline_count=inline_count,
            fallback_count=len(failed_comments),
            warning_count=len(warnings),
            comments=comments,
            omitted_count=omitted_count,
            stub_count=stub_count,
            readback_omitted_count=readback_omitted,
            tool_calls_summary=tool_calls_summary,
            read_miss_counts=read_miss_counts,
            mcp_usage_summary=mcp_usage_summary,
            token_usage_summary=token_usage_summary,
            review_model=review_model,
            review_runtime=review_runtime,
            ocr_core_advisory_summary=ocr_core_advisory_summary,
            publication_dlp_details=dlp_details,
            reviewer_guide=reviewer_guide,
            fallback_reasons=fallback_reasons,
            reviewed_sha=reviewed_commit,
            review_range=review_range,
            diagram=diagram,
            mr_head_sha=mr_head_sha(),
            outcome_status=summary_status,
            outcome_message=outcome_message,
            coverage_summary=summary_outcome.coverage_summary,
            repository_coverage_summary=(
                repository_coverage_summary(repository_coverage)
                if repository_coverage is not None
                else ""
            ),
            binary_excluded_count=binary_excluded_count,
            exclusion_reasons=exclusion_reasons,
            coverage_diagnostics=coverage_diagnostics,
            coverage_outcome=summary_outcome,
            warnings=warnings,
            suppressed_count=suppressed_count,
            carried_forward_count=carried_forward_count,
            previous_open=previous_open,
            approval_result=approval_result,
            unprotected_target=constrained_target,
            protected_policy_anchor_sha=policy_anchor_sha,
            merge_request_lifecycle=(
                publication_lifecycle.state
                if publication_lifecycle is not None and publication_lifecycle.state != "opened"
                else ""
            ),
            emoji=emoji,
        )

    with posting_stage("summary"):
        if not before_create():
            return 1
        summary_response = post_review_note_bounded(
            config,
            "",
            summary_with_run_marker(
                render_findings_summary(provisional_approval_result(approval_eligibility)),
                summary_run_id,
            ),
            transaction,
        )

    if summary_response is None:
        print("Failed to create OCR summary note.", file=sys.stderr)
        failure_exit = posting_failure_exit(config, previous_bot_comment_refs, transaction)
        return 1 if pending_inline or fallback_bodies else failure_exit

    approval_exit = finalize_review_approval(
        config,
        previous_bot_comment_refs,
        outcome,
        transaction,
        approval_eligibility,
        reviewed_commit,
        reviewed_author_id,
        summary_run_id,
        render_findings_summary,
        publication=publication,
        **({"history_summary": history_summary} if capture_publication else {}),
        review_identity=receipt_identity,
        verify_summary=bool(transaction.draft_note_ids),
        **({"analysis": analysis} if analysis is not None else {}),
    )
    if approval_exit:
        return approval_exit

    print(
        f"Posted OCR comments: mode={post_mode()}, inline={inline_count}, "
        f"fallback={len(failed_comments)}, omitted={omitted_count}, "
        f"total={publishable_comment_count}"
    )
    return finish(approval_exit)


def preserves_previous_findings(
    outcome: ReviewOutcome, review_identity: ReceiptReviewIdentity | None
) -> bool:
    """Preserve prior findings even for direct native reuse without a CI receipt."""

    return (
        outcome.kind == "partial"
        or outcome.publication_incomplete
        or outcome.reused_count > 0
        or (
            review_identity is not None
            and (
                outcome.excluded_count > 0
                or outcome.waived_count > 0
                or review_identity.schema_version == PARTIAL_TOOLKIT_RESULT_SCHEMA_VERSION
            )
        )
    )


def finalize_previous_review_state(
    config: GitLabConfig,
    previous_refs: BotCommentRefs,
    outcome: ReviewOutcome,
    *,
    publication: object = None,
    review_identity: ReceiptReviewIdentity | None = None,
    transaction: PostingTransaction | None = None,
    published_draft: bool = False,
    history_summary: history_readback.SummaryChange | None = None,
) -> bool:
    """Replace prior notes only after a complete outcome; preserve them for partial coverage."""

    preserve_findings = preserves_previous_findings(outcome, review_identity)
    if review_identity is not None:
        if transaction is None:
            raise ValueError("current-receipt cleanup requires the posting transaction")
        cleanup_started = False

        def remove_if_current(delete: Callable[..., bool], *args: object) -> bool:
            nonlocal cleanup_started
            if cleanup_started:
                if (
                    publication_freshness_or_exit(config, review_identity, cleanup_started=True)
                    is not None
                ):
                    return False
            elif not current_publication_or_rollback(
                config,
                review_identity,
                previous_refs,
                transaction,
                published_draft=published_draft,
            ):
                return False
            # A provider may apply a mutation even when its response is lost.
            # Once cleanup is attempted, rolling back the replacement could
            # leave the MR without either a complete old or new review.
            cleanup_started = True
            if not delete(config, *args):
                print(
                    "OCR previous review cleanup is partial: provider did not confirm "
                    "the mutation; current-run comments retained.",
                    file=sys.stderr,
                )
                return False
            return True

        if preserve_findings:
            note_ids = previous_refs.summary_plain_note_ids
            draft_ids = previous_refs.summary_draft_note_ids
            discussion_refs: list[tuple[str, int]] = []
        else:
            note_ids = list(
                dict.fromkeys(
                    [
                        *previous_refs.plain_note_ids,
                        *previous_refs.setup_plain_note_ids,
                        *previous_refs.terminal_plain_note_ids,
                    ]
                )
            )
            draft_ids = list(
                dict.fromkeys([*previous_refs.draft_note_ids, *previous_refs.setup_draft_note_ids])
            )
            discussion_refs = previous_refs.discussion_note_refs
        for note_id in note_ids:
            if not remove_if_current(gitlab_api.delete_plain_note, note_id):
                return False
            if history_summary is not None and note_id in previous_refs.summary_plain_note_ids:
                history_summary.removed.append(note_id)
        for discussion_id, note_id in discussion_refs:
            if not remove_if_current(gitlab_api.delete_discussion_note, discussion_id, note_id):
                return False
        for note_id in draft_ids:
            if not remove_if_current(gitlab_api.delete_draft_note, note_id):
                return False
        if preserve_findings:
            for note_id in previous_refs.terminal_plain_note_ids:
                if not remove_if_current(gitlab_api.delete_plain_note, note_id):
                    return False
        # A reviewer command is independent of automatic replacement.
        if not preserve_findings or transaction.stubs_only_omission:
            for discussion_id in previous_refs.discussions_to_resolve:
                if not remove_if_current(resolve_discussion, discussion_id):
                    return False
        return True

    if preserve_findings:
        if publication_dlp_state(publication) == "publication-filtered":
            original = publication["original"]
            coverage = "complete" if original["outcome"] in {"clean", "warning"} else "incomplete"
            print(
                f"OCR coverage is {coverage}; publication projection is incomplete, "
                "so previous review comments are preserved."
            )
        elif outcome.publication_incomplete and outcome.kind != "partial":
            print("OCR publication is incomplete. Previous review comments are preserved.")
        else:
            print(
                "OCR coverage is partial; preserving previous review comments until a complete run."
            )
        delete_previous_summary_notes(config, previous_refs)
        delete_previous_terminal_notes(config, previous_refs)
    else:
        delete_previous_bot_comments_if_collected(config, previous_refs)
    resolve_requested_discussions(config, previous_refs)
    return True


def resolve_requested_discussions(
    config: GitLabConfig, previous_refs: BotCommentRefs | None
) -> None:
    """Resolve discussions marked with `/ocr resolve` after successful posting."""

    if previous_refs is None or not previous_refs.discussions_to_resolve:
        return

    resolved = 0
    for discussion_id in previous_refs.discussions_to_resolve:
        if resolve_discussion(config, discussion_id):
            resolved += 1

    if resolved:
        print(f"Resolved {resolved} OCR discussion(s) per /ocr resolve reply.")


def invalid_ocr_schema_exit(
    config: GitLabConfig,
    message: str,
) -> int:
    """Keep an unbound result error in the job; preserve prior MR state."""

    print(
        f"OCR result schema error: {neutralize_quick_actions(clean_text(message))}. "
        "No merge-request note was written; previous review preserved.",
        file=sys.stderr,
    )
    return 1


def post_manifest_failure() -> int:
    """Keep a failed result job-only until its live review tuple can be proven."""

    print(
        "OCR review failed; no merge-request note was written and previous review "
        "was preserved. Inspect the private job diagnostics.",
        file=sys.stderr,
    )
    return 1


def post_llm_provider_failure(
    config: GitLabConfig,
    reason: ProviderFailureReason,
) -> int:
    """Keep an unbound provider failure in the job, with a closed reason."""

    _print_provider_failure(reason, recovery=False)
    return 1


def _print_provider_failure(reason: ProviderFailureReason, *, recovery: bool) -> None:
    """Keep operator guidance accurate even when Analysis may publish a status note."""

    summary, remediation = {
        ProviderFailureReason.AUTHENTICATION: (
            "The LLM provider did not accept the configured credential.",
            "Check the protected credential and its authentication header, then rerun the pipeline.",
        ),
        ProviderFailureReason.AUTHORIZATION: (
            "The LLM provider authenticated the request but did not authorize it.",
            "Check the credential permissions and provider access policy, then rerun the pipeline.",
        ),
        ProviderFailureReason.RATE_OR_SPENDING_LIMIT: (
            "The LLM provider rejected the request under a rate or spending limit.",
            "Try lowering native concurrency (`ocr-ci review ... -- --concurrency N`) and/or `OCR_LLM_MAX_COMPLETION_TOKENS`, then start a new merge request pipeline. If it still fails, check the provider's request and account limits.",
        ),
        ProviderFailureReason.OVERLOADED: (
            "The LLM provider reported that it was overloaded.",
            "Retry later or use another already-qualified provider deployment.",
        ),
        ProviderFailureReason.TIMEOUT: (
            "The LLM provider request timed out.",
            "Check provider latency and the network path, then rerun the pipeline.",
        ),
        ProviderFailureReason.NETWORK: (
            "The LLM provider could not be reached reliably.",
            "Check DNS, TLS, proxy, and runner connectivity, then rerun the pipeline.",
        ),
        ProviderFailureReason.ENDPOINT_OR_MODEL_NOT_FOUND: (
            "The LLM provider reported that the configured endpoint or model was not found.",
            "Verify both the provider API root and model identifier. If the review log includes model_listed, use it as a hint. A 404 alone cannot distinguish which one was absent.",
        ),
        ProviderFailureReason.REQUEST_REJECTED: (
            "The LLM provider rejected the review request.",
            "Check the explicit protocol, endpoint shape, model contract, and request controls, then rerun the pipeline.",
        ),
        ProviderFailureReason.PROVIDER_UNAVAILABLE: (
            "The LLM provider was unavailable while processing the review.",
            "Retry later and check the provider service status.",
        ),
        ProviderFailureReason.INVALID_RESPONSE: (
            "The LLM provider returned a response that could not be consumed safely.",
            "Check protocol compatibility and provider response health, then rerun the pipeline.",
        ),
        ProviderFailureReason.CANCELLED: (
            "The LLM provider request was cancelled before the review completed.",
            "Check pipeline cancellation and deadline signals, then rerun when the job can complete.",
        ),
        ProviderFailureReason.MIXED: (
            "The review encountered more than one provider failure category.",
            "Inspect the private CI diagnostics, correct every provider-side failure, then rerun the pipeline.",
        ),
        ProviderFailureReason.UNKNOWN: (
            "The LLM provider request failed for an unclassified safe reason.",
            "Inspect the private CI diagnostics and provider health, then rerun the pipeline.",
        ),
    }[reason]

    outcome = (
        "Previous review preserved."
        if recovery
        else "No merge-request note was written; previous review preserved."
    )
    print(
        f"Open Code Review provider failure ({reason.value}): {summary} {remediation} {outcome}",
        file=sys.stderr,
    )


def _filtered_handoff_matches(
    result: dict[str, Any], publication: dict[str, Any], outcome: ReviewOutcome
) -> bool:
    """Bind the validated receipt to this payload before filtering or posting it."""
    original = publication["original"]
    comments, warnings = result.get("comments"), result.get("warnings")
    return (
        isinstance(comments, list)
        and isinstance(warnings, list)
        and publication["retained"] == {"comments": len(comments), "warnings": len(warnings)}
        and (
            original.get("operational_partial") is not True
            or (
                outcome.kind == "partial"
                and (not outcome.budget_exceeded or original["failed"] >= 2)
            )
        )
    )


def _admitted_operational_partial(result: Any) -> bool:
    """Recognize a current toolkit handoff eligible for normal posting checks."""

    if not isinstance(result, dict):
        return False
    identity = validated_review_identity(result.get(TOOLKIT_RESULT_KEY))
    if identity is None or identity.schema_version not in CURRENT_POSTING_RECEIPT_VERSIONS:
        return False
    try:
        outcome = parse_result_outcome(result)
        if outcome.manifest_present:
            return outcome.operational_partial
        publication = result[TOOLKIT_RESULT_KEY]["publication"]
        original = publication.get("original")
        return (
            publication.get("state") == "publication-filtered"
            and isinstance(original, dict)
            and original.get("operational_partial") is True
            and _filtered_handoff_matches(result, publication, outcome)
        )
    except OcrResultContractError:
        return False


def post_parse_error(config: GitLabConfig, stderr_path: Path) -> int:
    """Keep a malformed result job-only without replacing old review notes."""

    print(
        "Open Code Review did not produce valid JSON. No merge-request note was "
        "written; previous review preserved. Inspect the private job diagnostics.",
        file=sys.stderr,
    )
    return 1


def post_no_handoff_failure() -> int:
    """Keep a review that did not claim private handoff state in its own job."""

    print(
        "Review handoff was not claimed; no merge-request note was written. "
        "Previous review preserved.",
        file=sys.stderr,
    )
    return 1


def post_ocr_failure(
    config: GitLabConfig,
    stderr_path: Path,
    exit_code: int,
    result_path: Path | None = None,
    *,
    include_analysis: bool = False,
) -> int:
    """Handle an unsuccessful OCR invocation, including admitted partial reviews.

    Current toolkit receipts can preserve completed findings from operational
    partials. A bounded retry report can contribute a closed provider-failure
    reason. Raw diagnostics and stderr remain private.
    Previous OCR bot notes are intentionally NOT cleaned up here: the last
    valid review must remain visible until a successful run replaces it.

    A negative `exit_code` is the convention used by `main()` to flag a
    successful OCR run that produced no result artifact at all (so there
    is no real exit code to report); render that as "missing artifact"
    instead of a confusing negative number.
    """

    if exit_code == os.EX_TEMPFAIL:
        # Review could not claim the checkout's private handoff. Its status may
        # belong to another process, even when both reviews target the same MR.
        return post_no_handoff_failure()

    source_sha = reviewed_sha()
    diff_base_sha = full_sha(os.environ.get("CI_MERGE_REQUEST_DIFF_BASE_SHA", ""))
    if not source_sha or not diff_base_sha:
        print(
            "Review identity is unavailable; no merge-request note was written. "
            "Previous review preserved.",
            file=sys.stderr,
        )
        return 1
    result = None
    if result_path is not None:
        try:
            result = load_ocr_result(result_path)
        except OcrResultTooLarge as exc:
            return invalid_ocr_schema_exit(config, str(exc))
        except (OcrResultMalformed, OcrResultMissing):
            pass
        if is_workspace_result(result):
            return invalid_ocr_schema_exit(config, "workspace review is private")
    try:
        status_path = repository_artifacts().pre_execution_status
    except (OSError, RuntimeError):
        return post_no_handoff_failure()
    status = None
    try:
        status = read_pre_execution_status(
            status_path,
            expected_diff_base_sha=diff_base_sha,
            expected_source_sha=source_sha,
        )
    except (OSError, PreExecutionStatusError):
        if os.path.lexists(status_path):
            print(
                "Private pre-execution status could not be authenticated; no "
                "merge-request note was written. Previous review preserved.",
                file=sys.stderr,
            )
            return 1
    if status is not None:
        return post_pre_execution_status(config, status)
    if isinstance(result, dict) and analysis_job.RECOVERY_KEY in result:
        try:
            _, _, reason = analysis_job.verified_recovery(result)
        except Unconfirmed as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if reason is not None:
            _print_provider_failure(reason, recovery=True)
        if include_analysis:
            with posting_stage("summary"):
                try:
                    analysis_job.recover(
                        config, result, draft=post_mode() == "draft", emoji=post_emoji()
                    )
                except Unconfirmed as exc:
                    print(str(exc), file=sys.stderr)
        # Recovery never supplies primary findings, approval or a green review.
        return 1
    if isinstance(result, dict) and REUSE_RESULT_KEY in result:
        return invalid_ocr_schema_exit(config, "local review with reuse is private")
    if exit_code == 1 and _admitted_operational_partial(result):
        # Posting still enforces live MR freshness, partial cleanup and approval policy.
        # Keep the operational failure visible to the CI job even if posting succeeds.
        post_results(config, result, **({"include_analysis": True} if include_analysis else {}))
        return 1
    reason = provider_failure_reason(result)
    if reason is not None:
        return post_llm_provider_failure(config, reason)
    detail = "result artifact missing" if exit_code < 0 else "OCR process failed"
    print(
        f"Open Code Review {detail}; no merge-request note was written. "
        "Previous review preserved. Inspect the private job diagnostics.",
        file=sys.stderr,
    )
    return 1


def terminal_status_exit(config: GitLabConfig, source_sha: str, *, posting_succeeded: bool) -> int:
    """Confirm terminal state on every advisory-success path and protect strict gates."""

    try:
        lifecycle = current_merge_request_lifecycle(config, source_sha)
    except GitLabProviderError as exc:
        print(f"Cannot confirm terminal merge-request lifecycle: {exc}", file=sys.stderr)
        return 1
    if lifecycle.state == "opened":
        print(
            "Merge request reopened while terminal status was handled; a new review is required.",
            file=sys.stderr,
        )
        return 1
    if strict_posting() and (not posting_succeeded or lifecycle.state == "closed"):
        if lifecycle.state == "closed" and posting_succeeded:
            print(
                "Closed merge request remains reopenable; strict review gates require a new review.",
                file=sys.stderr,
            )
        return 1
    return 0


@posting_stage("summary")
def post_terminal_merge_request_status(config: GitLabConfig, status: PreExecutionStatus) -> int:
    """Upsert one plain terminal-MR status note without touching prior review state."""

    if status.project_id != config.project_id or status.change_id != config.merge_request_iid:
        print(
            "Terminal merge-request status identity does not match posting target.", file=sys.stderr
        )
        return 1
    try:
        lifecycle = current_merge_request_lifecycle(config, status.source_sha)
    except GitLabProviderError as exc:
        print(f"Cannot revalidate terminal merge-request lifecycle: {exc}", file=sys.stderr)
        return 1
    if lifecycle.state == "opened":
        print(
            "Merge request reopened after terminal review admission; a new review is required.",
            file=sys.stderr,
        )
        return 1
    terminal_note_ids = collect_terminal_status_note_ids(config)
    if terminal_note_ids is None:
        print("Cannot collect previous OCR terminal status notes reliably.", file=sys.stderr)
        return terminal_status_exit(config, status.source_sha, posting_succeeded=False)
    if len(terminal_note_ids) > 1:
        print("Cannot identify exactly one previous OCR terminal status note.", file=sys.stderr)
        return 1

    state = lifecycle.state
    heading = (
        f"**⏭️ Open Code Review skipped — merge request is already {state}**"
        if post_emoji()
        else f"**Open Code Review skipped — merge request is already {state}**"
    )
    body = (
        "No model review was run because the merge request reached an expected terminal "
        f"lifecycle state (`{state}`) before review admission.\n\n"
        "- No review findings were produced.\n"
        "- Automatic approval was not attempted.\n"
        "- Previous Open Code Review comments and reviewer state were preserved."
    )
    note_body = f"{TERMINAL_MR_MARKER}\n{heading}\n\n{body}"
    if terminal_note_ids:
        note_id = terminal_note_ids[0]
        write = update_plain_note(config, note_id, note_body)
        posted = write.posted
    else:
        response = gitlab_api.post_note(config, note_body)
        note_id = gitlab_api.plain_note_id(response)
        posted = note_id is not None
    with posting_stage("readback"):
        readback = (
            gitlab_api.api_request(config, f"/notes/{note_id}", method="GET")
            if posted and note_id is not None
            else None
        )
    if not (
        isinstance(readback, dict)
        and is_own_bot_note(config, readback, "body")
        and readback.get("body") == build_marked_note_body(note_body)
    ):
        print("Failed to upsert and verify OCR terminal merge-request note.", file=sys.stderr)
        return terminal_status_exit(config, status.source_sha, posting_succeeded=False)
    return terminal_status_exit(config, status.source_sha, posting_succeeded=True)


def post_pre_execution_status(config: GitLabConfig, status: PreExecutionStatus) -> int:
    """Render static toolkit text for one already hostile-validated closed outcome."""

    version = (status.review or {}).get("diff_version_id")
    revision = (status.source_sha, version) if type(version) is int and version > 0 else None
    token = REVIEW_REVISION.set(revision)
    try:
        return _post_pre_execution_status(config, status)
    finally:
        REVIEW_REVISION.reset(token)


@posting_stage("summary")
def _post_pre_execution_status(config: GitLabConfig, status: PreExecutionStatus) -> int:
    if status.reason == GITLAB_MERGE_REQUEST_TERMINAL:
        return post_terminal_merge_request_status(config, status)
    if status.reason == REVIEWED_REVISION_NO_LONGER_CURRENT:
        # The old pipeline no longer owns the live MR head. Keep the actionable
        # explanation in its job without mutating newer review notes.
        print(
            "Review not started: the merge request changed before revision validation. "
            "Run a pipeline for the current revision; previous review preserved.",
            file=sys.stderr,
        )
        return 1
    if status.reason == REVIEW_IDENTITY_UNAVAILABLE:
        print(
            "Review not started: the current merge-request diff identity could not be "
            "validated. Check the private job diagnostics and retry a pipeline for the "
            "current revision; previous review preserved.",
            file=sys.stderr,
        )
        return 1
    exact_policy = status.reason in {
        PROTECTED_TARGET_RULE_PATH_PENDING,
        PROTECTED_POLICY_RULE_PATH_PENDING,
        PROTECTED_RULE_PATH_MISSING,
    }
    if pre_execution_status_fresh_or_exit(config, status, exact_policy=exact_policy) is not None:
        return 1
    no_model_coverage: RepositoryCoverage | None = None
    if status.reason == GITLINK_NO_REVIEWABLE_FILES:
        try:
            no_model_coverage = verified_no_model_repository_coverage(status)
        except (RepositoryEvidenceError, OSError) as exc:
            print(
                f"Gitlink advisory could not be revalidated ({exc}); previous review preserved.",
                file=sys.stderr,
            )
            return 1

    published_draft = False
    cleanup_started = False

    def current_or_rollback(
        transaction: PostingTransaction, previous_refs: BotCommentRefs | None = None
    ) -> bool:
        if (
            pre_execution_status_fresh_or_exit(
                config, status, exact_policy=exact_policy, cleanup_started=cleanup_started
            )
            is None
        ):
            return True
        if cleanup_started:
            print(
                "OCR setup-note cleanup is partial: current replacement retained; "
                "no further old-note cleanup was attempted.",
                file=sys.stderr,
            )
        elif published_draft:
            print(
                "OCR setup note publication is partial: a published note may remain visible. "
                "Previous review was preserved; no further posting or old-note cleanup was attempted.",
                file=sys.stderr,
            )
        else:
            rollback_current_run_comments(config, previous_refs, transaction)
        return False

    try:
        lifecycle = current_merge_request_lifecycle(config, status.source_sha)
    except GitLabProviderError:
        print(
            "Pre-execution status cannot be bound to the current merge request revision; "
            "previous review preserved.",
            file=sys.stderr,
        )
        return 1
    if lifecycle.state != "opened":
        print("Merge request is no longer open; previous review preserved.", file=sys.stderr)
        return 1
    previous_refs = collect_previous_bot_comment_refs(config)
    if previous_refs is None:
        print(
            "Cannot collect previous OCR bot notes reliably; previous review preserved.",
            file=sys.stderr,
        )
        return 1
    if status.reason in {
        GITLINK_PREVIEW_UNSUPPORTED,
        GITLINK_NO_REVIEWABLE_FILES,
        GITLINK_PROJECTION_UNQUALIFIED,
        UNCLASSIFIED_PREVIEW_DIAGNOSTICS,
    }:
        transaction = PostingTransaction()
        if status.reason == GITLINK_NO_REVIEWABLE_FILES:
            heading = "**Open Code Review: changed gitlinks remain unreviewed**"
            body = (
                repository_coverage_summary(no_model_coverage)
                + " Ordinary files were not reviewed in this run. Previous review "
                "comments were preserved."
            )
        elif status.reason in {GITLINK_PREVIEW_UNSUPPORTED, GITLINK_PROJECTION_UNQUALIFIED}:
            heading = "**Open Code Review preview could not cover a changed gitlink**"
            body = (
                "Review not started: a changed Git submodule pointer cannot be safely covered "
                "by the installed OCR preview. Ordinary files were not reviewed in this run. "
                "Previous review comments were preserved."
            )
        else:
            heading = "**Open Code Review preview diagnostics could not be qualified**"
            body = (
                "Review not started: OCR preview diagnostics were unclassified. "
                "No model review was started. Check the job's closed preview status "
                "and installed OCR compatibility. "
                "Previous review comments were preserved."
            )
        if not current_or_rollback(transaction, previous_refs):
            return 1
        response = post_review_note_bounded(config, heading, body, transaction)
        if response is not None and not current_or_rollback(transaction, previous_refs):
            return 1
        if response is None:
            return posting_failure_exit(config, previous_refs, transaction)
        attempted_draft_publish = post_mode() == "draft" and bool(transaction.draft_note_ids)
        if not finalize_posting(config, transaction):
            if attempted_draft_publish:
                print(
                    "OCR preview draft publication could not be confirmed; "
                    "a note may remain visible. Previous review preserved.",
                    file=sys.stderr,
                )
                return 1
            return posting_failure_exit(config, previous_refs, transaction)
        return 1 if strict_posting() else 0
    if status.reason in BACKGROUND_REASONS or status.reason == EVIDENCE_BUDGET_EXCEEDED:
        transaction = PostingTransaction()
        heading = (
            "**Open Code Review evidence budget was exceeded**"
            if status.reason == EVIDENCE_BUDGET_EXCEEDED
            else "**⛔ Open Code Review background was rejected**"
            if post_emoji()
            else "**Open Code Review background was rejected**"
        )
        unit = status.unit
        body = (
            (
                "Review not started: complete repository evidence requires at least "
                f"`{status.actual}` {unit}; the hard limit is `{status.limit}` {unit}. "
                "No model review or review findings were produced. Previous Open Code Review "
                "comments were preserved."
            )
            if status.reason == EVIDENCE_BUDGET_EXCEEDED
            else (
                "The installed, preflight-qualified OCR executable rejected the generated review "
                f"background before model execution: `{status.actual}` {unit} exceeded its current "
                f"hard limit of `{status.limit}` {unit}.\n\n"
                "No model review or review findings were produced. Previous Open Code Review "
                "comments were preserved."
            )
        )
        if not current_or_rollback(transaction, previous_refs):
            return 1
        response = post_review_note_bounded(config, heading, body, transaction)
        if response is None:
            print("Failed to create OCR background-rejection note.", file=sys.stderr)
            return posting_failure_exit(config, previous_refs, transaction)
        if not current_or_rollback(transaction, previous_refs):
            return 1
        attempted_draft_publish = post_mode() == "draft" and bool(transaction.draft_note_ids)
        if not finalize_posting(config, transaction):
            if attempted_draft_publish:
                print(
                    "OCR background draft publication could not be confirmed; "
                    "a note may remain visible. Previous review preserved.",
                    file=sys.stderr,
                )
                return 1
            return publish_failure_exit(config, transaction)
        return 1 if strict_posting() else 0
    if status.reason not in {
        PROTECTED_TARGET_RULE_PATH_PENDING,
        PROTECTED_POLICY_RULE_PATH_PENDING,
        PROTECTED_RULE_PATH_MISSING,
    }:
        raise ValueError("unsupported pre-execution status")
    transaction = PostingTransaction()
    heading = (
        "**⏳ Open Code Review setup is pending**"
        if post_emoji()
        else "**Open Code Review setup is pending**"
    )
    missing_rules = status.reason == PROTECTED_RULE_PATH_MISSING
    if missing_rules:
        default_policy = (status.review or {}).get("target_protection") == "unprotected"
        destination = "protected default branch" if default_policy else "protected target branch"
        body = missing_rules_body(destination)
    else:
        authority = (
            "protected default-branch policy commit"
            if status.reason == PROTECTED_POLICY_RULE_PATH_PENDING
            else "protected-target commit"
        )
        destination = (
            "protected default branch"
            if status.reason == PROTECTED_POLICY_RULE_PATH_PENDING
            else "protected target branch"
        )
        body = (
            "This merge request adds the repository rules file configured for Open Code Review. "
            f"Open Code Review did not run because this file was not present in the {authority} "
            "captured for this pipeline. This is expected while the rules path is being "
            f"introduced. Once valid rules are available at this path in the {destination}, "
            "subsequent merge requests can run a full review.\n\n"
            "No review findings were produced. Previous Open Code Review comments were preserved."
        )
    if not current_or_rollback(transaction, previous_refs):
        return 1
    response = post_review_note_bounded(
        config,
        heading,
        f"{SETUP_PENDING_MARKER}\n{body}",
        transaction,
    )
    if response is None:
        print("Failed to create OCR setup-pending note.", file=sys.stderr)
        failure = posting_failure_exit(config, previous_refs, transaction)
        return 1 if missing_rules else failure
    if not current_or_rollback(transaction, previous_refs):
        return 1
    attempted_draft_publish = post_mode() == "draft" and bool(transaction.draft_note_ids)
    if not finalize_posting(config, transaction):
        if attempted_draft_publish:
            print(
                "OCR setup draft publication could not be confirmed; a note may remain visible. "
                "Previous review was preserved.",
                file=sys.stderr,
            )
            return 1
        return publish_failure_exit(config, transaction)
    published_draft = attempted_draft_publish

    @posting_stage("other")
    def remove_setup_if_current(delete: Callable[[GitLabConfig, int], bool], note_id: int) -> bool:
        nonlocal cleanup_started
        if not current_or_rollback(transaction, previous_refs):
            return False
        # The provider can apply a delete even if its response is lost.
        cleanup_started = True
        if not delete(config, note_id):
            print(
                "OCR setup-note cleanup is partial: provider did not confirm the "
                "mutation; current replacement retained.",
                file=sys.stderr,
            )
            return False
        return True

    for note_id in previous_refs.setup_plain_note_ids:
        if not remove_setup_if_current(gitlab_api.delete_plain_note, note_id):
            return 1
    for note_id in previous_refs.setup_draft_note_ids:
        if not remove_setup_if_current(gitlab_api.delete_draft_note, note_id):
            return 1
    return 1 if missing_rules or strict_posting() else 0


def main(argv: list[str] | None = None, *, include_analysis: bool = False) -> int:
    """CLI entrypoint."""

    args = argv if argv is not None else sys.argv[1:]
    # Defaults are per-job files in the isolated CI container; callers can override both.
    result_path = Path(args[0]) if len(args) >= 1 else Path("/tmp/ocr-result.json")  # nosec B108
    stderr_path = Path(args[1]) if len(args) >= 2 else Path("/tmp/ocr-stderr.log")  # nosec B108

    exit_code = ocr_exit_code()
    if exit_code == TARGET_HEAD_CHANGED_EXIT:
        print("Target head changed; previous review preserved.", file=sys.stderr)
        return TARGET_HEAD_CHANGED_EXIT
    if exit_code == EVIDENCE_UNCONFIRMED_EXIT:
        print("Evidence use unconfirmed; previous review preserved.", file=sys.stderr)
        return EVIDENCE_UNCONFIRMED_EXIT
    if exit_code == os.EX_TEMPFAIL:
        # No-handoff exit is decided before config/provider reads so a losing
        # review cannot adopt the running review's authenticated status.
        return post_no_handoff_failure()

    try:
        parse_diagram_mode(os.environ.get("OCR_REVIEW_DIAGRAM_MODE"), local=False)
    except DiagramError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    config = load_gitlab_config()
    if config is None:
        print(
            "GitLab posting configuration is missing or invalid; refusing to report success.",
            file=sys.stderr,
        )
        return 1
    if config.current_user_id is None:
        print(
            "Cannot resolve current GitLab user; refusing to publish any OCR notes.",
            file=sys.stderr,
        )
        print_posting_failure_banner()
        return 1

    if exit_code != 0:
        return post_ocr_failure(
            config,
            stderr_path,
            exit_code,
            result_path,
            **({"include_analysis": True} if include_analysis else {}),
        )

    try:
        result = load_ocr_result(result_path)
    except OcrResultMissing as exc:
        # OCR exited 0 but did not produce the result file at all —
        # treat as a failed run, not a parse error. The note text
        # comes from post_ocr_failure with a synthetic exit code so
        # the reviewer sees "did not complete successfully".
        print(f"OCR result file missing or unreadable: {exc}", file=sys.stderr)
        return post_ocr_failure(config, stderr_path, exit_code=-1)
    except OcrResultTooLarge as exc:
        print(f"OCR result file is too large: {exc}", file=sys.stderr)
        return invalid_ocr_schema_exit(config, str(exc))
    except OcrResultMalformed as exc:
        print(f"Cannot parse OCR result JSON: {exc}", file=sys.stderr)
        return post_parse_error(config, stderr_path)

    if not isinstance(result, dict):
        print("OCR result JSON must be an object.", file=sys.stderr)
        return invalid_ocr_schema_exit(config, "top-level JSON value must be an object")

    return post_results(config, result, **({"include_analysis": True} if include_analysis else {}))
