"""Verify runtime lineage and normalized usage without private review data."""

import pytest

from ocr_toolkit.posting.formatting import summarize_result
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.posting.workflow import summary_with_run_marker
from ocr_toolkit.review_runtime import BYTE_FIELDS, format_runtime
from ocr_toolkit.telemetry.collection.attempts import correlate_runtime
from ocr_toolkit.telemetry.collection.timings import parse_trace
from ocr_toolkit.telemetry.metrics.technical import technical_summary
from ocr_toolkit.telemetry.metrics.versions import version_usage
from ocr_toolkit.telemetry.presentation.markup import ReportMarkup
from ocr_toolkit.telemetry.presentation.usage import spend_charts
from ocr_toolkit.telemetry.publications import parse_publication


def _runtime(toolkit: str = "0.19.1") -> dict:
    """Provide one closed observation with known and unavailable byte counts."""
    return {
        "toolkit": toolkit,
        "ocr": "1.15.1",
        "instructions_bytes": 2048,
        "context_bytes": 0,
        "tool_reply_bytes": None,
    }


def test_verified_runtime_survives_the_real_note_renderer_and_reader():
    """Read the technical marker without treating copied prose as provenance."""
    runtime = _runtime()
    body = summarize_result(0, 0, 0, 0, review_runtime=runtime)
    parsed = parse_publication(build_marked_note_body(summary_with_run_marker(body, "a" * 32)))
    assert parsed["review_runtime"] == runtime
    duplicate = body.replace(format_runtime(runtime), (format_runtime(runtime) + "\n") * 2)
    marked = build_marked_note_body(summary_with_run_marker(duplicate, "a" * 32))
    assert "review_runtime" not in parse_publication(marked)


def test_historical_versions_require_one_matching_authenticated_job_window():
    """Keep unknown versions when two jobs could have delivered the same note."""
    trace = (
        b"Successfully installed open-code-review-toolkit-0.19.1\n"
        b"Open Code Review binary validated: 1.15.0\n"
    )
    run = {
        "status": "success",
        "timing_job_id": 1,
        "started_at": "2026-01-01T10:00:00Z",
        "finished_at": "2026-01-01T10:05:00Z",
        "review_finished_at": "2026-01-01T10:05:00Z",
        **parse_trace(trace),
    }
    note = {
        "recognized": True,
        "source_note_id": 1,
        "result_kind": "model",
        "created_at": "2026-01-01T10:01:00Z",
        "updated_at": "2026-01-01T10:01:00Z",
    }
    correlate_runtime([(run, "head")], [note], "head", {1})
    assert note["review_runtime"] == {
        "toolkit": "0.19.1",
        "ocr": "1.15.0",
        **dict.fromkeys(BYTE_FIELDS),
    }
    correlate_runtime([(run, "head"), ({**run, "timing_job_id": 2}, "head")], [note], "head", {1})
    assert "review_runtime" not in note


@pytest.mark.parametrize("multiplier", [1, 2])
def test_version_comparison_normalizes_different_merge_request_sizes(multiplier):
    """Recover the same constant-rate estimate or a known doubled cohort."""
    records = []
    for version, sizes, scale in (
        ("0.19.1", (1, 3, 5, 7, 9), 1),
        ("0.19.2", (2, 4, 5, 8, 10), multiplier),
        ("0.19.3", (2, 4, 5, 8), 3),
    ):
        for size in sizes:
            records.append(
                {
                    "project_id": 1,
                    "iid": len(records) + 1,
                    "reviews": [
                        {
                            "outcome": "complete_publication_filtered" if size == 5 else "complete",
                            "model": "synthetic-model",
                            "coverage": {"selected": size, "completed": size},
                            "tokens": {"total": scale * size * 200},
                            "tool_calls": 9,
                            "review_runtime": _runtime(version),
                        }
                    ],
                }
            )
    report = version_usage(records, {"synthetic-model": "Model 01"})
    assert report == version_usage(records, {"synthetic-model": "Model 01"})
    first, second, sparse = report["models"][0]["versions"]
    assert first["tokens"] == pytest.approx(1000)
    assert second["tokens"] == pytest.approx(multiplier * 1000)
    assert second["comparison"]["ratio"] == pytest.approx(multiplier)
    assert second["comparison"]["direction"] == ("higher" if multiplier == 2 else None)
    assert first["tool_calls"] == second["tool_calls"] == pytest.approx(9)
    assert sparse["tokens"] is sparse["interval90"] is sparse["comparison"] is None


def test_price_comparisons_share_one_cache_basis():
    """Keep the original estimate while making day and version totals comparable."""
    reviews = [
        {
            "model": "m",
            "created_at": f"2026-01-0{day}T08:03:00Z",
            "tokens": {"input": 100, "output": 0, **cache},
            "review_runtime": _runtime(version),
        }
        for day, cache, version in [(1, {"cached": 80}, "0.19.1"), (2, {}, "0.19.2")]
    ]
    report = technical_summary(
        reviews,
        {"m": "Model 01"},
        prices={"m": {"prompt": "1", "completion": "1", "input_cache_read": "0.1"}},
        costs=True,
    )["cost"]
    comparison = report["comparison"]
    assert report["cache_unknown"] == 1
    assert report["estimated_usd"] == 128
    assert comparison["basis"] == "full_input_price"
    assert comparison["total_usd"] == 200
    assert [row["estimated_usd"] for row in comparison["daily"]] == [100, 100]
    assert [row["estimated_usd"] for row in comparison["versions"]] == [100, 100]


def test_zero_prices_keep_positive_median_on_plot():
    """Keep the median visible when it falls below every positive observation."""
    prices = (0, 0, 10, 11)
    html = spend_charts(
        ReportMarkup("en", anonymize=True),
        {
            "basis": "full_input_price",
            "total_usd": 21,
            "daily": [{"date": "2026-01-01", "model": "unknown", "estimated_usd": 21}],
            "reviews": [{"model": "unknown", "usd": price} for price in prices],
        },
    )
    assert 'class="dot-marker" d="M48.00 2V48"' in html
    assert html.count('cx="6.00"') == 2
