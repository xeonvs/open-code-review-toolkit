"""Bind a GitLab Analysis request to a review and its current CI job."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from ocr_toolkit import review_analysis
from ocr_toolkit.ocr_result import TOOLKIT_RESULT_SCHEMA_VERSION
from ocr_toolkit.posting import gitlab
from ocr_toolkit.posting.analysis import Channel, Delivery, Revision, Unconfirmed
from ocr_toolkit.posting.analysis_report import render
from ocr_toolkit.posting.freshness import ReviewFreshnessError, validate_review_freshness
from ocr_toolkit.provider_failure import ProviderFailureReason
from ocr_toolkit.providers.gitlab import GitLabProviderError
from ocr_toolkit.review_receipt import ReceiptReviewIdentity, receipt_review_identity

RECOVERY_KEY = "toolkit_analysis_recovery"


class RecoverAttempt(Exception):
    """Stop before model work and let post reconcile an existing request."""


def parse_identity(review: object) -> ReceiptReviewIdentity:
    identity = receipt_review_identity(
        {"schema_version": TOOLKIT_RESULT_SCHEMA_VERSION, "review": review}
    )
    if identity is None or not os.environ.get("CI_JOB_TOKEN"):
        raise Unconfirmed()
    return identity


def revision(config: gitlab.GitLabConfig, identity: ReceiptReviewIdentity) -> Revision:
    if (
        identity.project_id != config.project_id
        or identity.merge_request_iid != config.merge_request_iid
        or not identity.diff_version_id
        or not identity.ci_job_id
        or identity.ci_job_id != os.environ.get("CI_JOB_ID")
    ):
        raise Unconfirmed()

    def verify() -> None:
        try:
            validate_review_freshness(os.environ, identity, Path.cwd())
        except (GitLabProviderError, ReviewFreshnessError) as exc:
            raise Unconfirmed("GitLab Analysis revision is stale or unavailable") from exc

    return Revision(
        config,
        identity.source_sha,
        identity.diff_version_id,
        identity.policy_sha,
        int(identity.ci_job_id),
        verify,
    )


@dataclass
class LabelJob:
    review: dict[str, object]
    channel: Channel
    reservation: int | None = None
    recovery: bool = False

    @classmethod
    def select(cls, review: dict[str, object] | None) -> LabelJob | None:
        if not review:
            raise Unconfirmed()
        identity = parse_identity(review)
        config = gitlab.load_gitlab_config()
        if not config:
            raise Unconfirmed()
        channel = revision(config, identity).open(label=True)
        if channel is None:
            return None
        job = cls(review, channel)
        if channel.recovering():
            held = channel.records().attempt
            job.reservation = held.id if held else None
            job.recovery = True
        return job

    def reserve(self) -> None:
        if self.reservation is not None or self.recovery:
            raise Unconfirmed()
        self.reservation = self.channel.reserve()

    def bind(self, value: dict[str, object]) -> None:
        value["request"] = {"event": self.channel.event, "reservation": self.reservation}

    def handoff(self, reason: ProviderFailureReason | None = None) -> bytes:
        """A status-only retry cannot carry a review, authorize approval or erase findings."""
        value: dict[str, object] = {"status": "interrupted" if self.recovery else "failed"}
        self.bind(value)
        envelope: dict[str, object] = {"review": self.review, "analysis": value}
        if reason is not None and not self.recovery:
            envelope["provider_failure"] = reason.value
        digest = review_analysis.publication_digest(envelope, RECOVERY_KEY)
        return json.dumps({RECOVERY_KEY: envelope, "signature": digest}).encode()


@dataclass(frozen=True)
class Publication:
    """An optional post operation. No primary findings or approval authority."""

    value: object
    digest: object
    review: object

    def stage(self, config: gitlab.GitLabConfig, *, draft: bool, emoji: bool) -> Delivery:
        if not isinstance(self.value, dict) or not review_analysis.publication_verified(
            self.value, self.digest, self.review
        ):
            raise Unconfirmed("GitLab Analysis job signature unavailable or invalid")
        return _stage(config, self.value, self.review, draft=draft, emoji=emoji, recovery=False)


def _stage(
    config: gitlab.GitLabConfig,
    value: dict[str, object],
    review: object,
    *,
    draft: bool,
    emoji: bool,
    recovery: bool,
) -> Delivery:
    identity = parse_identity(review)
    request = value.get("request")
    channel = revision(config, identity).open(label=request is not None)
    if channel is None:
        raise Unconfirmed()
    held = None
    if request is not None:
        if (
            not isinstance(request, dict)
            or type(request.get("event")) is not int
            or request["event"] != channel.event
        ):
            raise Unconfirmed()
        held = request.get("reservation")
        if not (recovery and held is None) and (type(held) is not int or held <= 0):
            raise Unconfirmed()
    if recovery and (request is None or not channel.recovering()):
        raise Unconfirmed()
    text = render(value, identity.source_sha, emoji=emoji)
    return channel.stage(text, reservation=held, draft=draft, recovery=recovery)


def verified_recovery(
    result: dict[str, object],
) -> tuple[dict[str, object], object, ProviderFailureReason | None]:
    """Authenticate the job-only reason separately from the publishable Analysis value."""

    envelope = result.get(RECOVERY_KEY)
    if (
        set(result) != {RECOVERY_KEY, "signature"}
        or not isinstance(envelope, dict)
        or set(envelope) not in ({"review", "analysis"}, {"review", "analysis", "provider_failure"})
        or not review_analysis.publication_verified(envelope, result.get("signature"), RECOVERY_KEY)
    ):
        raise Unconfirmed()
    value = envelope.get("analysis")
    review = envelope.get("review")
    if (
        not isinstance(value, dict)
        or set(value) != {"status", "request"}
        or value["status"] not in ("failed", "interrupted")
    ):
        raise Unconfirmed()
    reason = None
    if "provider_failure" in envelope:
        if value["status"] != "failed":
            raise Unconfirmed()
        try:
            reason = ProviderFailureReason(envelope["provider_failure"])
        except (ValueError, TypeError) as exc:
            raise Unconfirmed() from exc
    return value, review, reason


def recover(
    config: gitlab.GitLabConfig, result: dict[str, object], *, draft: bool, emoji: bool
) -> None:
    """Recheck live authority before publishing a status-only recovery."""

    value, review, _ = verified_recovery(result)
    delivery = _stage(config, value, review, draft=draft, emoji=emoji, recovery=True)
    delivery.consume(delivery.publish())
