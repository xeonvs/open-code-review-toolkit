"""Capture protected enrichment for GitLab file history without changing model inputs."""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from ocr_toolkit import addition_inputs
from ocr_toolkit.context.contracts import POLICY_SCHEMA_V4
from ocr_toolkit.context.store import ContextStore, validate_model_projection
from ocr_toolkit.evidence.mcp import evidence_summary
from ocr_toolkit.evidence.review_context import (
    CONTEXT_KIND,
    MergeRequestContext,
    merge_request_context_record,
)
from ocr_toolkit.evidence.store import EvidenceStore
from ocr_toolkit.local_reuse_state import canonical_json
from ocr_toolkit.posting.markers import (
    FINGERPRINT_LEN,
    fingerprint_from_marker,
    has_summary_run_marker,
    write_id_from_body,
)

if TYPE_CHECKING:
    from ocr_toolkit.context.contracts import ContextPolicy
    from ocr_toolkit.context.store import ContextRecord
    from ocr_toolkit.evidence.artifacts import EvidenceArtifacts
    from ocr_toolkit.evidence.model import CoverageRecord, EvidenceRecord, EvidenceValue
    from ocr_toolkit.review_runner import EnrichmentReceipt, ReviewIdentity

_DISCUSSIONS = "forge:gitlab_discussions"
_REMEDIATION = "forge:gitlab_remediation_threads"
_CI = "forge:ci_outcomes"
_BOUND_INVOCATIONS = frozenset(
    {"gitlab.environment:CI_PIPELINE_ID", "gitlab.environment:CI_JOB_ID"}
)


@dataclass(frozen=True, slots=True)
class Capture:
    """Keep raw threads private until the caller verifies the exact posting transition."""

    scope: str
    bootstrap: str = field(repr=False)
    summary: dict[str, object] = field(repr=False)
    evidence: str
    eligible: bool
    threads: tuple[object, ...] | None = field(repr=False, compare=False)


def review_intent(context: MergeRequestContext) -> MergeRequestContext:
    """Keep the one-shot trigger out of primary evidence after label selection."""
    from ocr_toolkit.posting.analysis import LABEL

    labels = context.fields.get("labels")
    if context.state != "complete" or not isinstance(labels, Mapping):
        return context
    values = labels.get("values")
    if not isinstance(values, list) or values.count(LABEL) != 1:
        return context
    kept = [v for v in values if v != LABEL]
    field_value = {**labels, "values": kept, "status": "admitted" if kept else "absent"}
    return replace(context, fields={**context.fields, "labels": field_value})


def _intent_settings(
    identity: ReviewIdentity,
    artifacts: EvidenceArtifacts,
    store: EvidenceStore,
    bootstrap: str,
    summary: dict[str, object],
) -> tuple[dict[str, EvidenceValue], str, dict[str, object]]:
    """Normalize only the verified invocation-specific head and intent locator."""

    context = identity.context
    if (
        identity.context_mode not in {"metadata", "enriched"}
        or identity.target_protection != "protected"
        or not identity.has_protected_policy
        or context is None
        or context.provider != "gitlab"
        or context.project_id != identity.project_id
        or context.merge_request_iid != identity.merge_request_iid
        or context.source_sha != identity.source_sha
        or context.state != "complete"
        or not context.admitted
    ):
        raise ValueError("unbound GitLab review intent")
    if (
        store.head is None
        or store.head.commit_sha != identity.source_sha
        or summary.get("head") != identity.source_sha
        or summary != evidence_summary(store)
        or bootstrap != artifacts.bootstrap.read_text(encoding="utf-8")
    ):
        raise ValueError("unbound GitLab evidence settings")
    intents = [record for record in store.records if record.kind == CONTEXT_KIND]
    if intents != [merge_request_context_record(context)]:
        raise ValueError("unbound GitLab intent record")
    (intent,) = intents
    head_line = f"- head: `{identity.source_sha}`\n"
    intent_call = f'action=get, id="{intent.id}"'
    if bootstrap.count(head_line) != 1 or bootstrap.count(intent_call) != 1:
        raise ValueError("unbound GitLab intent bootstrap")
    bootstrap = bootstrap.replace(head_line, "- head: <head>\n", 1).replace(
        intent_call, "action=get, id=<intent>", 1
    )
    payload = intent.to_dict()
    value = payload["value"]
    if not isinstance(value, Mapping):
        raise ValueError("unbound GitLab intent payload")
    payload.update(
        id="<intent>",
        commit_sha="<head>",
        value={**value, "source_sha": "<head>"},
    )
    return payload, bootstrap, {**summary, "head": "<head>"}


def _shared_inputs(store: EvidenceStore) -> list[dict[str, EvidenceValue]]:
    """Bind the ordinary shared evidence while intent is separately authenticated."""

    inputs: list[dict[str, EvidenceValue]] = []

    added = addition_inputs.additions(store)
    records: tuple[EvidenceRecord | CoverageRecord, ...] = (*store.records, *store.coverage)
    for record in records:
        if (
            addition_inputs.projected(record, added)
            or record.kind in {"repository.file", CONTEXT_KIND}
            or (record.kind == "review.ci_context" and record.provenance in _BOUND_INVOCATIONS)
        ):
            continue
        payload = record.to_dict()
        payload.pop("id", None)
        payload.pop("commit_sha", None)
        inputs.append(payload)
    return sorted(inputs, key=canonical_json)


def _discussion_inputs(
    identity: ReviewIdentity, enrichment: EnrichmentReceipt, policy: ContextPolicy
) -> tuple[tuple[object, ...], int, int]:
    """Constrain possible post-only omissions before the exact posting transition check."""

    from ocr_toolkit.posting.analysis import REPORT

    if policy.forge_discussions is None and policy.remediation_threads is None:
        return (), 0, 0
    threads, bot = enrichment.history_threads, enrichment.history_bot_id
    if threads is None or type(bot) is not int or bot <= 0:
        raise ValueError("unbound GitLab discussion snapshot")
    retained = []
    summaries = 0
    note_count = 0
    for thread in threads:
        if (
            not isinstance(thread, dict)
            or not isinstance(notes := thread.get("notes"), list)
            or not notes
        ):
            raise ValueError("invalid GitLab discussion snapshot")
        root = notes[0]
        if not isinstance(root, dict):
            raise ValueError("invalid GitLab discussion root")
        author, body = root.get("author"), root.get("body")
        if isinstance(author, dict) and type(author.get("id")) is int and author["id"] == bot:
            if len(notes) != 1 or root.get("system") is True or not isinstance(body, str):
                raise ValueError("mutable GitLab toolkit thread")
            position = root.get("position")
            if position is None and (
                (
                    thread.get("individual_note") is True
                    and root.get("type") is None
                    and has_summary_run_marker(body)
                )
                or (root.get("type") in (None, "DiscussionNote") and body.startswith(REPORT))
            ):
                summaries += 1
                continue
            if (
                policy.remediation_threads is not None
                and thread.get("individual_note") is False
                and root.get("type") == "DiffNote"
                and root.get("resolved") is False
                and isinstance(position, dict)
                and position.get("head_sha") == identity.source_sha
                and len(fingerprint_from_marker(body) or "") == FINGERPRINT_LEN
                and write_id_from_body(body) is not None
            ):
                continue
            raise ValueError("unrecognized GitLab toolkit note")
        retained.append(thread)
        note_count += len(notes)
    return tuple(retained), summaries, note_count


def _admitted_inputs(
    identity: ReviewIdentity,
    enrichment: EnrichmentReceipt,
    artifacts: EvidenceArtifacts,
    bootstrap: str,
) -> dict[str, object]:
    policy = enrichment.history_policy
    if (
        policy is None
        or policy.schema_version != POLICY_SCHEMA_V4
        or policy.digest != enrichment.policy_digest
        or policy.references
        or enrichment.legacy_policy
        or enrichment.required_degraded
        or enrichment.mutable_admitted
        or enrichment.history_run_id is None
    ):
        raise ValueError("unsupported GitLab history context")
    threads, summaries, expected_notes = _discussion_inputs(identity, enrichment, policy)
    omitted = summaries if policy.forge_discussions is not None else None
    if enrichment.history_omitted != omitted or enrichment.degradation_counts != {
        "invalid": 0,
        "unavailable": 0,
        "limit": int(bool(omitted)),
    }:
        raise ValueError("unaccounted GitLab context omissions")
    completeness = {
        source: "partial" if source == _DISCUSSIONS and omitted else "complete"
        for source, selected in (
            (_DISCUSSIONS, policy.forge_discussions),
            (_REMEDIATION, policy.remediation_threads),
            (_CI, policy.ci_outcomes),
        )
        if selected is not None
    }
    now = int(time.time())
    context = ContextStore.read(
        artifacts.context_store,
        expected_run_id=enrichment.history_run_id,
        expected_policy_digest=enrichment.policy_digest,
        now=now,
    )
    if (
        not completeness
        or context.completeness != completeness
        or enrichment.completeness != completeness
    ):
        raise ValueError("incomplete GitLab history context")
    checks = policy.ci_outcomes
    remaining = {check.name: check.path_prefixes for check in checks.checks} if checks else {}
    records: list[object] = []
    counts: Counter[str] = Counter()
    seen_notes = 0
    for record in context.records:
        if record.expiry <= now or record.adapter != "gitlab" or record.tenant != "project":
            raise ValueError("unbound GitLab context record")
        model = dict(validate_model_projection(record))
        if record.source == _DISCUSSIONS and policy.forge_discussions is not None:
            if (record.resource_class, record.descriptor, record.mutable) != (
                "issue",
                "discussion",
                True,
            ):
                raise ValueError("invalid GitLab discussion record")
            seen_notes += 1
        elif record.source == _CI and checks is not None:
            counts[_ci_model(record, model, remaining, checks.max_age_seconds, now)] += 1
        else:
            raise ValueError("unexpected GitLab history context record")
        records.append(
            [record.source, record.resource_class, model, dict(record.projections["publish"])]
        )
    if remaining or (policy.forge_discussions is not None and seen_notes != expected_notes):
        raise ValueError("missing GitLab history context records")
    if dict(counts) != enrichment.bootstrap_hints:
        raise ValueError("unbound GitLab CI bootstrap")
    if counts:
        hints = ", ".join(f"{name}={count}" for name, count in sorted(counts.items()))
        if bootstrap.count(f"Protected same-revision CI outcomes: {hints};") != 1:
            raise ValueError("unbound GitLab CI bootstrap")
    return {
        "policy": policy.digest,
        "sources": sorted(completeness),
        "records": records,
        "discussions": threads,
        "publication": enrichment.forbidden_publication,
    }


def _ci_model(
    record: ContextRecord,
    model: dict[str, object],
    remaining: dict[str, tuple[str, ...]],
    max_age: int,
    now: int,
) -> str:
    """Validate the independently acquired outcome before ignoring its displayed date."""

    outcome = model.get("ci_outcome")
    if (
        (record.resource_class, record.descriptor, record.mutable)
        != ("ci_outcome", "ci_outcome", False)
        or not isinstance(outcome, dict)
        or not isinstance(check := outcome.get("check"), str)
        or check not in remaining
        or outcome.get("revision") != "reviewed_head"
        or outcome.get("status") != "passed"
        or outcome.get("origin") != "current_pipeline"
        or (requirement := outcome.get("requirement")) not in ("required", "advisory")
        or outcome.get("scope") != {"mode": "declared", "path_prefixes": list(remaining[check])}
        or type(completed := outcome.get("completed_at")) is not int
        or not -300 <= now - completed <= max_age
    ):
        raise ValueError("unbound or incomplete GitLab CI outcome")
    del remaining[check]
    model["ci_outcome"] = {key: value for key, value in outcome.items() if key != "completed_at"}
    return f"{requirement}_passed"


def capture(
    identity: ReviewIdentity,
    enrichment: EnrichmentReceipt | None,
    artifacts: EvidenceArtifacts,
    store: EvidenceStore,
    bootstrap: str,
    summary: dict[str, object],
) -> Capture:
    """Bind admitted context for nonreaders, or leave this full review ineligible."""

    from ocr_toolkit.gitlab_history import UNAVAILABLE, _mac

    threads = enrichment.history_threads if enrichment is not None else None
    try:
        store_on_disk = EvidenceStore.read(artifacts.store)
        if evidence_summary(store) != summary:
            raise ValueError("unbound GitLab evidence summary")
        intent, bootstrap, summary = _intent_settings(
            identity, artifacts, store_on_disk, bootstrap, summary
        )

        bootstrap, compared = addition_inputs.comparison(store_on_disk, bootstrap, summary)
        assert compared is not None
        summary = compared
        evidence = _mac("enriched-evidence", _shared_inputs(store_on_disk))
        if enrichment is None:
            if identity.context_mode != "metadata":
                raise ValueError("missing enrichment receipt")
            return Capture(
                _mac("metadata-context", intent), bootstrap, summary, evidence, True, None
            )
        if identity.context_mode != "enriched":
            raise ValueError("unexpected enrichment receipt")
        unsupported_scope = _mac("enriched-context", {"intent": intent, "state": "unverified"})
        try:
            inputs = _admitted_inputs(identity, enrichment, artifacts, bootstrap)
            scope = _mac("enriched-context", {**inputs, "intent": intent})
        except UNAVAILABLE:
            return Capture(unsupported_scope, bootstrap, summary, evidence, False, threads)
    except UNAVAILABLE:
        return Capture("", bootstrap, summary, "", False, threads)
    return Capture(scope, bootstrap, summary, evidence, True, threads)
