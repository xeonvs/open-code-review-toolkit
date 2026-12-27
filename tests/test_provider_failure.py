"""Closed projection tests for private OCR provider retry diagnostics."""

from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from ocr_toolkit import review_runner
from ocr_toolkit.provider_failure import (
    MAX_ATTEMPTS_PER_REQUEST,
    ProviderFailureDetail,
    ProviderFailureReason,
    RetryReportError,
    parse_retry_report_failure,
    parse_retry_report_projection,
    provider_failure_projection,
    provider_failure_reason,
    render_provider_diagnostics,
)
from ocr_toolkit.review_range import ReviewRange


def _error_attempt(*, status: int, error_class: str, phase: str, number: int = 1) -> dict[str, Any]:
    """Return one v1 error attempt with hostile additive diagnostics."""

    return {
        "attempt": number,
        "outcome": "error",
        "error_class": error_class,
        "failure_phase": phase,
        "status_code": status,
        "request_id": "private-request-id",
        "provider_body": "Authorization: Bearer private-token",
    }


def _success_attempt(number: int) -> dict[str, Any]:
    """Return one v1 successful attempt."""

    return {"attempt": number, "outcome": "success", "status_code": 200}


@pytest.mark.parametrize(
    ("hint", "seconds"),
    [(120000, 120), (1501, 2), (True, None), ("120", None), (86400001, None), (-1, None)],
)
def test_terminal_rate_limit_delay_is_a_bounded_number(hint, seconds):
    attempt = _error_attempt(status=429, error_class="rate_limited", phase="http")
    attempt["retry_after_ms"] = hint
    projection = parse_retry_report_projection(_result([_request("failed", [attempt])]))
    assert projection and projection.retry_after_seconds == seconds
    line = render_provider_diagnostics(projection)
    assert ("retry_after_seconds=" in line) == (seconds is not None)
    assert seconds is None or f"retry_after_seconds={seconds}" in line


def _request(outcome: str, attempts: list[dict[str, Any]]) -> dict[str, Any]:
    """Return one logical request with raw identity fields the parser must ignore."""

    return {
        "logical_request_id": "private-logical-id",
        "provider": "private-provider",
        "model": "private-model",
        "file_path": "/private/repository/file.py",
        "task_type": "main_task",
        "request_no": 1,
        "outcome": outcome,
        "attempts": attempts,
    }


def _result(requests: list[dict[str, Any]], *, total_requests: int | None = None) -> dict[str, Any]:
    """Return a counter-consistent retry-report result."""

    return {
        "comments": [{"content": "private finding must not be consumed"}],
        "retry_report": {
            "schema_version": "ocr.llm-retry-report/v1",
            "total_requests": len(requests) if total_requests is None else total_requests,
            "retried_requests": sum(len(request["attempts"]) > 1 for request in requests),
            "total_retries": sum(len(request["attempts"]) - 1 for request in requests),
            "recovered_requests": sum(request["outcome"] == "recovered" for request in requests),
            "failed_requests": sum(request["outcome"] == "failed" for request in requests),
            "cancelled_requests": sum(request["outcome"] == "cancelled" for request in requests),
            "requests": requests,
            "provider_private_extension": "private-response-body",
        },
    }


def _terminal_429():
    attempt = _error_attempt(status=429, error_class="rate_limited", phase="http")
    attempt["retry_after_ms"] = 120000
    result = _result([_request("failed", [attempt])])
    result["session_id"] = "10000000-0000-4000-8000-000000000000"
    return result


def _terminal_trace(result, body, *, later_errors=(), status="passed", **overrides):
    error_prefix = (
        'POST "https://synthetic.invalid/v1/messages?private=query": '
        "429 Too Many Requests (Request-ID: private-id) "
    )
    row = {
        "type": "llm_error",
        "sessionId": result["session_id"],
        "filePath": "/private/repository/file.py",
        "taskType": "main_task",
        "request_no": 1,
        "error": error_prefix + body,
        **overrides,
    }
    trace = Mock()

    def inspect(observe):
        observe(row)
        for request_no, error in later_errors:
            observe({**row, "request_no": request_no, "error": error_prefix + error})
        return SimpleNamespace(status=status)

    trace.inspect.side_effect = inspect
    return trace


@pytest.mark.parametrize(
    ("body", "spending", "reset"),
    [
        (
            {
                "error": {"type": "insufficient_quota"},
                "extra": {"reset_at": "2026-12-05T05:30:01.25+05:30"},
            },
            True,
            "2026-12-05T00:00:01.250000Z",
        ),
        (
            {"code": "monthly_limit_exceeded", "message": "Your spending-limit was reached"},
            True,
            None,
        ),
        ({"message": "api_key spending limit exceeded"}, True, None),
        ({"message": "No spending limit was exceeded; too many concurrent requests"}, False, None),
        ({"message": "Spending limit exceeded messages are disabled"}, False, None),
        ({"message": "Spending limit exceeded: false"}, False, None),
        ({"code": "rate_limit_exceeded", "reset_at": "2026-12-05T00:00:00Z"}, False, None),
        (
            {"code": "rate_limit_exceeded", "message": "Check requests and spending limit"},
            False,
            None,
        ),
        (
            {
                "code": "requests_per_minute_limit_exceeded",
                "type": "rate_limit_error",
                "message": "Request limit exceeded; check your spending limit in the dashboard",
            },
            False,
            None,
        ),
        ({"code": "rate_limit_exceeded", "type": "insufficient_quota"}, False, None),
        ({"code": "insufficient_quota", "type": "rate_limit_exceeded"}, False, None),
        ({"code": "insufficient_quota", "type": "rate_limit_error"}, True, None),
        (
            {
                "type": "rate_limit_error",
                "code": "api_key_limit_exceeded",
                "message": "spending limit exceeded",
            },
            True,
            None,
        ),
        ({"code": "account_limit_exceeded", "message": "request limit exceeded"}, False, None),
        ({"code": "insufficient_quota", "reset_at": "2026-12-05T00:00:00"}, True, None),
        ({"code": "insufficient_quota", "reset_at": "2026-12-05T00:00:00Z\nprivate"}, True, None),
        ({"code": "insufficient_quota", "reset_at": "0001-01-01T00:00:00+12:00"}, True, None),
        (
            {"type": "insufficient_quota", "reset_at": "2026-12-05t00:00:00z"},
            True,
            "2026-12-05T00:00:00Z",
        ),
        (
            {"type": "insufficient_quota", "reset_at": "2026-12-05T00:00:00.123456789Z"},
            True,
            "2026-12-05T00:00:00.123457Z",
        ),
        (
            {"type": "insufficient_quota", "reset_at": "2026-12-04T23:59:59.999999001Z"},
            True,
            "2026-12-05T00:00:00Z",
        ),
        ({"code": "insufficient_quota", "message": "x" * 16_384}, False, None),
    ],
)
def test_terminal_spending_classification_projects_only_closed_values(body, spending, reset):
    result = _terminal_429()
    trace = _terminal_trace(result, json.dumps(body))
    projection = provider_failure_projection(result, trace=trace)
    assert projection is not None
    diagnostic = render_provider_diagnostics(projection)
    assert ("detail=spending-exhausted" in diagnostic) is spending
    assert ("retry_after_seconds=120" in diagnostic) is not spending
    assert projection.spending_reset_at == reset
    assert ("reset_at=" in diagnostic) is (reset is not None)
    assert "private" not in diagnostic and "synthetic.invalid" not in diagnostic


@pytest.mark.parametrize(
    ("body", "status", "overrides"),
    [
        ('{"code":"insufficient_quota"}', "truncated", {}),
        ('{"code":"insufficient_quota"}', "passed", {"request_no": 2}),
        ('{"code":"insufficient_quota"}', "passed", {"filePath": "unrelated.py"}),
        ('{"code":"insufficient_quota"}', "passed", {"sessionId": "different"}),
        ('{"code":"insufficient_quota","code":"rate_limit_exceeded"}', "passed", {}),
        ('{"error":{"code":"insufficient_quota"}', "passed", {}),
        ('{"code":"insufficient_quota","extra":{"reset_at":NaN}}', "passed", {}),
        ('{"error":{"code":"insufficient_quota"},"other":Infinity}', "passed", {}),
        ('{"code":"insufficient_quota","other":-Infinity}', "passed", {}),
    ],
)
def test_unbound_or_invalid_spending_metadata_preserves_the_protocol_fallback(
    body, status, overrides
):
    result = _terminal_429()
    assert provider_failure_projection(
        result, trace=_terminal_trace(result, body, status=status, **overrides)
    ) == provider_failure_projection(result)


def test_mixed_spending_and_throttle_guidance_survives_optional_trace_close_failure(
    tmp_path, monkeypatch, capsys
):
    requests = []
    for request_no, delay in enumerate((120000, 90000, 30000), 1):
        attempt = _error_attempt(status=429, error_class="rate_limited", phase="http")
        attempt["retry_after_ms"] = delay
        requests.append({**_request("failed", [attempt]), "request_no": request_no})
    result = _result(requests)
    result["session_id"] = _terminal_429()["session_id"]
    trace = _terminal_trace(
        result,
        '{"code":"insufficient_quota","reset_at":"2026-12-05T00:00:00Z"}',
        later_errors=(
            (2, '{"code":"budget_exceeded"}'),
            (3, '{"code":"rate_limit_exceeded"}'),
        ),
    )
    trace.close.side_effect = OSError("private close failure")

    def run(argv, *, stdout, **_kwargs):
        stdout.write(json.dumps(result).encode())
        return subprocess.CompletedProcess(argv, 1)

    monkeypatch.setattr(review_runner, "NativeTraceSource", lambda *_args: trace)
    monkeypatch.setattr(review_runner.subprocess, "run", run)
    assert (
        review_runner.run_review(
            tmp_path / "result.json",
            tmp_path / "stderr.txt",
            ["--format", "json"],
            provider_trace=(tmp_path, ReviewRange("a" * 40, "b" * 40)),
        )
        == 1
    )
    trace.close.assert_called_once_with()
    diagnostic = capsys.readouterr().err
    assert "details=http-rate-limited:1,spending-exhausted:2" in diagnostic
    assert "retry_after_seconds=30 reset_at=2026-12-05T00:00:00Z" in diagnostic
    assert "spending-limit reset for requests with a known reset" in diagnostic
    assert "For spending failures without a reset, check the provider balance" in diagnostic
    assert "private" not in diagnostic


@pytest.mark.parametrize(
    ("status", "error_class", "expected", "detail"),
    [
        (400, "provider", ProviderFailureReason.REQUEST_REJECTED, "http-bad-request"),
        (401, "authentication", ProviderFailureReason.AUTHENTICATION, "http-unauthorized"),
        (402, "provider", ProviderFailureReason.RATE_OR_SPENDING_LIMIT, "http-payment-required"),
        (403, "authentication", ProviderFailureReason.AUTHORIZATION, "http-forbidden"),
        (404, "provider", ProviderFailureReason.ENDPOINT_OR_MODEL_NOT_FOUND, "http-not-found"),
        (408, "timeout", ProviderFailureReason.TIMEOUT, "http-request-timeout"),
        (409, "provider", ProviderFailureReason.REQUEST_REJECTED, "http-conflict"),
        (413, "provider", ProviderFailureReason.REQUEST_REJECTED, "http-content-too-large"),
        (
            422,
            "provider",
            ProviderFailureReason.REQUEST_REJECTED,
            "http-unprocessable-content",
        ),
        (429, "rate_limited", ProviderFailureReason.RATE_OR_SPENDING_LIMIT, "http-rate-limited"),
        (500, "provider", ProviderFailureReason.PROVIDER_UNAVAILABLE, "http-server-error"),
        (503, "provider", ProviderFailureReason.PROVIDER_UNAVAILABLE, "http-server-error"),
        (504, "timeout", ProviderFailureReason.TIMEOUT, "http-gateway-timeout"),
        (529, "overloaded", ProviderFailureReason.OVERLOADED, "http-overloaded"),
    ],
)
def test_http_status_matrix_maps_only_validated_attempt_fields(
    status: int, error_class: str, expected: ProviderFailureReason, detail: str
) -> None:
    """Map the complete required HTTP matrix without reading provider text."""

    result = _result(
        [_request("failed", [_error_attempt(status=status, error_class=error_class, phase="http")])]
    )

    projection = parse_retry_report_projection(result)

    assert projection is not None
    assert projection.reason is expected
    assert projection.details[0][0].value == detail


@pytest.mark.parametrize(
    ("attempt", "expected"),
    [
        (
            _error_attempt(status=0, error_class="timeout", phase="context"),
            ProviderFailureReason.TIMEOUT,
        ),
        (
            _error_attempt(status=0, error_class="network", phase="transport"),
            ProviderFailureReason.NETWORK,
        ),
        (
            _error_attempt(status=200, error_class="network", phase="response_decode"),
            ProviderFailureReason.INVALID_RESPONSE,
        ),
        (
            _error_attempt(status=200, error_class="provider", phase="response_status"),
            ProviderFailureReason.INVALID_RESPONSE,
        ),
        (
            _error_attempt(status=0, error_class="unknown", phase="transport"),
            ProviderFailureReason.UNKNOWN,
        ),
    ],
)
def test_non_http_failure_matrix_uses_class_and_phase(
    attempt: dict[str, Any], expected: ProviderFailureReason
) -> None:
    """Classify transport and response failures from closed fields only."""

    assert parse_retry_report_failure(_result([_request("failed", [attempt])])) is expected


def test_cancelled_and_mixed_terminal_outcomes_are_closed() -> None:
    """Prefer terminal cancellation and collapse heterogeneous failures to mixed."""

    cancelled = _request(
        "cancelled",
        [_error_attempt(status=0, error_class="cancelled", phase="context")],
    )
    unavailable = _request(
        "failed",
        [_error_attempt(status=503, error_class="provider", phase="http")],
    )

    assert parse_retry_report_failure(_result([cancelled])) is ProviderFailureReason.CANCELLED
    assert (
        parse_retry_report_failure(_result([cancelled, unavailable])) is ProviderFailureReason.MIXED
    )


def test_recovered_only_report_does_not_create_a_failure_reason() -> None:
    """Keep successful recovery private and outside failure-note semantics."""

    recovered = _request(
        "recovered",
        [
            _error_attempt(status=429, error_class="rate_limited", phase="http"),
            _success_attempt(2),
        ],
    )

    assert parse_retry_report_failure(_result([recovered], total_requests=2)) is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda report: report.update(schema_version="future"),
        lambda report: report.update(requests=[], total_requests=1, failed_requests=0),
        lambda report: report.update(failed_requests=2),
        lambda report: report["requests"][0]["attempts"][0].update(attempt=True),
        lambda report: report["requests"][0]["attempts"][0].update(status_code=True),
        lambda report: report["requests"][0]["attempts"][0].update(error_class="future"),
        lambda report: report["requests"][0]["attempts"][0].update(
            error_class="provider", status_code=401
        ),
    ],
)
def test_malformed_or_impossible_reports_degrade_to_generic(
    mutate: Any,
) -> None:
    """Reject unsupported and internally contradictory private diagnostics."""

    result = _result(
        [
            _request(
                "failed",
                [_error_attempt(status=429, error_class="rate_limited", phase="http")],
            )
        ]
    )
    mutate(result["retry_report"])

    with pytest.raises(RetryReportError):
        parse_retry_report_failure(result)
    assert provider_failure_reason(result) is None


def test_attempt_and_request_bounds_fail_before_projection() -> None:
    """Reject per-request and aggregate lists beyond their fixed parser bounds."""

    attempts = [
        _error_attempt(status=503, error_class="provider", phase="http", number=index)
        for index in range(1, MAX_ATTEMPTS_PER_REQUEST + 2)
    ]
    result = _result([_request("failed", attempts)])

    with pytest.raises(RetryReportError, match="attempts"):
        parse_retry_report_failure(result)


def test_raw_provider_identity_and_payload_fields_do_not_affect_reason() -> None:
    """Ignore additive identity and payload data even when it contains secrets."""

    result = _result(
        [
            _request(
                "failed",
                [_error_attempt(status=404, error_class="provider", phase="http")],
            )
        ]
    )

    reason = parse_retry_report_failure(result)

    assert reason is ProviderFailureReason.ENDPOINT_OR_MODEL_NOT_FOUND
    assert "private" not in reason.value


@pytest.mark.parametrize(
    ("status", "error_class", "detail"),
    [
        (402, "provider", ProviderFailureDetail.HTTP_PAYMENT_REQUIRED),
        (429, "rate_limited", ProviderFailureDetail.HTTP_RATE_LIMITED),
    ],
)
def test_payment_and_rate_statuses_keep_one_public_reason_with_distinct_detail(
    status: int,
    error_class: str,
    detail: ProviderFailureDetail,
) -> None:
    """Distinguish protocol status without claiming a provider business cause."""

    result = _result(
        [_request("failed", [_error_attempt(status=status, error_class=error_class, phase="http")])]
    )

    projection = parse_retry_report_projection(result)

    assert projection is not None
    assert projection.reason is ProviderFailureReason.RATE_OR_SPENDING_LIMIT
    assert projection.details == ((detail, 1),)
    assert projection.status_code == status
    assert render_provider_diagnostics(projection) == (
        "OCR provider diagnostics: summary=rate-or-spending-limit "
        f"detail={detail.value} status={status} failed_requests=1"
    )


def test_retries_and_recovered_requests_are_aggregated_without_zero_fields() -> None:
    """Expose only useful validated counts and one terminal status."""

    failed = _request(
        "failed",
        [
            _error_attempt(status=429, error_class="rate_limited", phase="http", number=number)
            for number in (1, 2, 3)
        ],
    )
    recovered = _request(
        "recovered",
        [
            _error_attempt(status=429, error_class="rate_limited", phase="http"),
            _success_attempt(2),
        ],
    )

    projection = parse_retry_report_projection(_result([failed, recovered]))

    assert projection is not None
    assert render_provider_diagnostics(projection) == (
        "OCR provider diagnostics: summary=rate-or-spending-limit "
        "detail=http-rate-limited status=429 failed_requests=1 retried_requests=2 "
        "total_retries=3 recovered_requests=1"
    )
    assert "cancelled_requests=" not in render_provider_diagnostics(projection)


def test_mixed_details_are_counted_and_sorted_without_nonuniform_status() -> None:
    """Collapse heterogeneous terminal failures into one deterministic line."""

    requests = [
        _request(
            "failed",
            [_error_attempt(status=429, error_class="rate_limited", phase="http")],
        ),
        _request(
            "failed",
            [_error_attempt(status=402, error_class="provider", phase="http")],
        ),
        _request(
            "failed",
            [_error_attempt(status=0, error_class="network", phase="transport")],
        ),
    ]

    projection = parse_retry_report_projection(_result(requests))

    assert projection is not None
    line = render_provider_diagnostics(projection)
    assert line == (
        "OCR provider diagnostics: summary=mixed "
        "details=http-payment-required:1,http-rate-limited:1,network:1 "
        "failed_requests=3"
    )
    assert "status=" not in line


def test_malformed_projection_and_private_extensions_never_reach_renderer() -> None:
    """Keep malformed reports and provider-controlled additive values unavailable."""

    result = _result(
        [
            _request(
                "failed",
                [_error_attempt(status=429, error_class="rate_limited", phase="http")],
            )
        ]
    )
    projection = provider_failure_projection(result)

    assert projection is not None
    line = render_provider_diagnostics(projection)
    for private in (
        "private-provider",
        "private-model",
        "private-request-id",
        "private-token",
        "/private/repository/file.py",
        "private-response-body",
    ):
        assert private not in line

    result["retry_report"]["failed_requests"] = 2
    assert provider_failure_projection(result) is None


@pytest.mark.parametrize("field", ["outcome", "failure_phase", "error_class"])
def test_container_in_closed_failure_field_cannot_interrupt_handoff_cleanup(field: str) -> None:
    attempt = _error_attempt(status=401, error_class="authentication", phase="http")
    attempt[field] = []
    assert provider_failure_projection(_result([_request("failed", [attempt])])) is None


@pytest.mark.parametrize("field", ["failure_phase", "error_class"])
def test_recovered_success_requires_string_classification(field: str) -> None:
    recovered = _success_attempt(2)
    recovered[field] = []
    failure = _error_attempt(status=401, error_class="authentication", phase="http")
    assert (
        provider_failure_projection(
            _result([_request("recovered", [failure, recovered]), _request("failed", [failure])])
        )
        is None
    )


def test_mixed_404_does_not_consult_catalog(tmp_path, monkeypatch, capsys):
    """Only uniform terminal failures justify a second metadata read."""

    result = _result(
        [
            _request(
                "failed", [_error_attempt(status=status, error_class="provider", phase="http")]
            )
            for status in (404, 400)
        ]
    )

    def run(argv, *, stdout, **kwargs):
        """Return a synthetic nonzero native result with a validated mixed report."""

        stdout.write(json.dumps(result).encode())
        return subprocess.CompletedProcess(argv, 1)

    monkeypatch.setattr(review_runner.subprocess, "run", run)
    monkeypatch.setattr(
        review_runner, "_not_found_hint", lambda _: pytest.fail("unexpected lookup")
    )
    assert (
        review_runner.run_review(tmp_path / "result", tmp_path / "stderr", ["--format", "json"])
        == 1
    )
    assert "summary=mixed" in capsys.readouterr().err
