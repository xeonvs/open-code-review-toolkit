"""Check Operations against synthetic Review, CI and Analysis observations."""

import html
import json
import re
from typing import Any

import pytest

from ocr_toolkit.telemetry.metrics.common import ratio
from ocr_toolkit.telemetry.presentation import build_report
from ocr_toolkit.telemetry.presentation.markup import ReportMarkup


def _snapshot() -> dict[str, Any]:
    start = "2026-01-04T15:00:00Z"
    return {
        "scope": {
            "start": "2026-01-03",
            "end": "2026-01-18",
            "updated_at": "2026-01-21T09:00:00Z",
            "discovery": "explicit",
            "host": "gitlab.example.test",
            "bot": "synthetic.bot",
        },
        "projects": [{"id": 1, "path": "synthetic/widget", "access": "complete"}],
        "records": [
            {
                "project_id": 1,
                "iid": 17,
                "state": "opened",
                "created_at": "2026-01-03T08:00:00Z",
                "web_url": "https://gitlab.example.test/synthetic/widget/-/merge_requests/17",
                "completeness": {
                    "pipelines": "complete",
                    "discussions": "complete",
                    "analyses": "complete",
                },
                "runs": [
                    *[
                        {
                            "status": status,
                            "failure_reason": reason,
                            "pipeline_created_at": start,
                            "started_at": start if status != "canceled" else None,
                        }
                        for status, reason in (
                            ("failed", "script_failure"),
                            ("failed", "script_failure"),
                            ("canceled", "runner_system_failure"),
                        )
                    ],
                    {
                        "status": "success",
                        "pipeline_created_at": start,
                        "created_at": "2026-01-04T15:01:00Z",
                        "started_at": "2026-01-04T15:01:10Z",
                        "finished_at": "2026-01-04T15:04:10Z",
                    },
                ],
                "reviews": [
                    {
                        "outcome": "complete",
                        "created_at": "2026-01-05T00:01:00Z",
                        "model": "synthetic/model",
                        "tokens": {"input": 4, "output": 2, "total": 6},
                        "tool_calls": 0,
                        "mcp": {"calls": 2},
                        "publication_filter": {
                            "state": "publication-filtered",
                            "public_output": {"comments": 1},
                        },
                    },
                    {
                        "outcome": "provider_failure",
                        "result_kind": "provider_failure",
                        "provider_failure_reason": "authentication",
                        "created_at": "2026-01-05T00:05:00Z",
                    },
                    {"outcome": "partial", "created_at": "2026-01-20T08:00:00Z"},
                ],
                "analyses": [
                    {
                        "note_id": 71,
                        "outcome": "partial",
                        "reason": "token_budget",
                        "created_at": "2026-01-10T08:00:00Z",
                        "tokens": 21,
                    },
                    {
                        "note_id": 72,
                        "outcome": "failed",
                        "reason": "provider_limit",
                        "created_at": "2026-01-20T09:00:00Z",
                    },
                ],
            },
        ],
        "account_activity": {"2026-01-07": {"approvals": 2}},
        "prices": {"synthetic/model": {"prompt": "0.01", "completion": "0.02"}},
    }


def _operations(document: str) -> str:
    return document.split('<div class="ops">', 1)[1].split("</section>", 1)[0]


def _charts(operations: str) -> list[list[Any]]:
    return [
        json.loads(html.unescape(points))
        for points in re.findall(r'data-points="([^"]*)"', operations)
    ]


def _label(key: str, *, lang: str = "en") -> str:
    ui = ReportMarkup(lang, anonymize=False)
    assert key in ui.labels
    return ui.label(key)


def _card(key: str, value: str, *, lang: str = "en") -> str:
    return f"<dt>{_label(key, lang=lang)}</dt><dd>{value}</dd>"


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_operations_distinguishes_runner_queue_from_other_wait(lang):
    snapshot = _snapshot()
    run = snapshot["records"][0]["runs"][-1]
    run.update(created_at="2026-01-04T15:00:00Z", started_at="2026-01-04T15:10:00Z")
    run.update(finished_at="2026-01-04T15:15:00Z", queued_duration=3)
    document, report = build_report(snapshot, anonymize=False, costs=False, lang=lang)
    assert report["delivery"]["latency"]["pre_start_wait"]["p50_seconds"] == 600
    assert report["delivery"]["latency"]["runner_queue"]["p50_seconds"] == 3
    assert report["delivery"]["latency"]["other_pre_start_wait"]["p50_seconds"] == 597
    operations = _operations(document)
    for key in ("pre_start_wait", "runner_queue", "other_pre_start_wait"):
        assert f"<strong>{_label(key, lang=lang)}</strong>" in operations
    assert f"<strong>{_label('queue', lang=lang)}</strong>" not in operations


def test_queue_split_uses_each_attempt_and_preserves_unknowns():
    snapshot = _snapshot()
    runs = snapshot["records"][0]["runs"]
    first = runs[-1]
    first["queued_duration"] = 2.5  # Ten seconds in total.
    runs.extend(
        [
            {**first, "status": "failed", "queued_duration": 0},
            {**first, "status": "failed", "queued_duration": 11},
            {key: value for key, value in first.items() if key != "queued_duration"},
            {**first, "created_at": "2026-01-04T15:03:00Z", "queued_duration": 3},
        ]
    )
    _, report = build_report(snapshot, anonymize=False, costs=False, lang="en")
    stats = report["delivery"]["latency"]
    assert stats["pre_start_wait"]["count"] == 4
    assert stats["runner_queue"]["count"] == stats["other_pre_start_wait"]["count"] == 2
    assert stats["runner_queue"]["p50_seconds"] == 1.25
    assert stats["other_pre_start_wait"]["p50_seconds"] == 8.75
    assert stats["queue"]["count"] == 2


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_operations_counts_each_known_or_other_refusal_once(lang):
    snapshot = _snapshot()
    reviews = snapshot["records"][0]["reviews"]
    reviews[0].update(approval_state="not eligible")
    for reason in ("review_warnings", "coverage_incomplete", "other"):
        reviews.append(
            {**reviews[0], "approval_primary_reason": reason, "approval_other_reasons": [reason]}
        )
    reviews.append(
        {
            **reviews[0],
            "outcome": "skipped",
            "model_started": False,
            "approval_primary_reason": "paths_excluded",
        }
    )
    document, report = build_report(snapshot, anonymize=True, costs=False, lang=lang)
    assert report["technical"]["approval_refusals"] == {
        "by_primary_reason": {
            "review_warnings": 1,
            "coverage_incomplete": 1,
            "other": 1,
            "paths_excluded": 1,
        },
        "primary_reason_coverage": ratio(4, 5),
    }
    operations = _operations(document)
    for reason in ("review_warnings", "coverage_incomplete", "other"):
        assert _label(f"ops_code_{reason}", lang=lang) in operations


def test_operations_uses_distinct_dates_and_populations_for_jobs_and_publications() -> None:
    """Keep pipeline attempts and published reviews on their own weekly timelines."""

    document, report = build_report(_snapshot(), anonymize=False, costs=True, lang="en")
    operations = _operations(document)
    assert _card("ops_attempts", "4") in operations
    assert _card("ops_successful_jobs", "1") in operations
    assert _card("mrs_with_delivered_review", "1") in operations
    assert _card("partial_model_results", "1") in operations
    assert _card("ops_failure_publications", "1") in operations
    assert report["delivery"]["failed_started_attempts"] == ratio(2, 3)
    jobs, publications, *_ = _charts(operations)
    assert jobs == [["2025-12-29", "2026-01-05", "2026-01-12"], [[4, 0, 0], [1, 0, 0], [3, 0, 0]]]
    assert publications == [jobs[0], [[0, 2, 0], [0, 1, 0]]]
    assert 'class="level4"' in operations and "2026-01-07" in operations
    assert operations.index("<code>script_failure</code>") < operations.index(
        "<code>canceled_unknown</code>"
    )
    assert f"2 · {_label('ops_cumulative')} 67%" in operations
    assert f"1 · {_label('ops_cumulative')} 100%" in operations
    assert "<code>authentication</code>" in operations
    assert f"{_label('ops_median')} 10.00 {_label('ops_seconds')}" in operations
    assert f"{_label('ops_known_timings')} 1 / 1" in operations
    assert _card("ops_dlp_omitted_comments", "1") in operations
    assert '<strong class="ops-cost-total">$0.08</strong>' in operations
    assert report["technical"]["cost"]["pricing_coverage"] == ratio(1, 2)
    assert '<h3 id="details">' in operations
    assert "<details><summary>synthetic/widget</summary>" in operations


def test_operations_keeps_analysis_and_review_usage_separate_in_anonymized_no_cost_report() -> None:
    document, report = build_report(_snapshot(), anonymize=True, costs=False, lang="ru")
    operations = _operations(document)
    assert _card("ops_review_tokens", "6", lang="ru") in operations
    assert _card("ops_analysis_tokens", "21", lang="ru") in operations
    assert _card("ops_analysis_messages", "2", lang="ru") in operations
    assert _card("ops_analysis_failed", "1", lang="ru") in operations
    assert "<code>token_budget</code>" in operations and "<code>provider_limit</code>" in operations
    assert report["analysis"]["weekly"][0]["week_start"] == "2026-01-05"
    assert report["analysis"]["weekly"][0]["messages"] == 1
    assert report["analysis"]["token_coverage"] == ratio(1, 2)
    assert _label("ops_review_cost", lang="ru") not in operations
    assert "cost" not in report["technical"]
    assert "/merge_requests/17" not in document and "synthetic/widget" not in document
    assert "synthetic/model" not in document and '<h3 id="details">' not in operations


@pytest.mark.parametrize("state, visible_count", [("unavailable", "—"), ("complete", "0")])
def test_operations_distinguishes_unavailable_history_from_observed_zero(
    state: str, visible_count: str
) -> None:
    """Show zero only when the collector could observe the empty history."""

    snapshot = _snapshot()
    snapshot.pop("account_activity")
    record = snapshot["records"][0]
    record.update(
        runs=[], reviews=[], analyses=[], completeness=dict.fromkeys(record["completeness"], state)
    )
    document, report = build_report(snapshot, anonymize=False, costs=True, lang="en")
    operations = _operations(document)
    for key in (
        "ops_attempts",
        "ops_complete_results",
        "ops_analysis_messages",
        "ops_analysis_unknown",
    ):
        assert _card(key, visible_count) in operations
    for key in ("ops_review_tokens", "ops_analysis_tokens", "ops_ocr_calls"):
        assert _card(key, "—") in operations
    assert '<strong class="ops-cost-total">—</strong>' in operations
    assert _label("activity_unavailable") in operations
    assert report["delivery"]["attempts"] == 0
    assert report["technical"]["cost"]["estimated_usd"] is None
    assert report["analysis"]["messages"] == 0
    assert report["analysis"]["tokens"] is None
    if state == "unavailable":
        assert (
            _charts(operations)[0][0][0] == "2026-01-03"
        )  # Observed MR lifecycle remains available.


def test_mixed_coverage_does_not_establish_a_measured_zero():
    snapshot = _snapshot()
    record = snapshot["records"][0]
    record.update(runs=[], reviews=[], analyses=[])
    snapshot["records"].append(
        {**record, "iid": 18, "completeness": dict.fromkeys(record["completeness"], "unavailable")}
    )
    document, report = build_report(snapshot, anonymize=False, costs=False, lang="en")
    operations = _operations(document)
    assert report["analysis"]["source_coverage"] == ratio(1, 2)
    for key in ("ops_attempts", "ops_complete_results", "ops_analysis_messages"):
        assert _card(key, "—") in operations


def test_unavailable_project_without_mr_rows_also_invalidates_zero():
    snapshot = _snapshot()
    snapshot["records"][0].update(runs=[], reviews=[], analyses=[])
    snapshot["projects"].append({"id": 2, "path": "synthetic/missing", "access": "unavailable"})
    document, _ = build_report(snapshot, anonymize=False, costs=True, lang="en")
    for key in ("ops_attempts", "ops_complete_results", "ops_analysis_messages"):
        assert _card(key, "—") in _operations(document)


def test_unknown_start_is_not_a_measured_nonstart():
    snapshot = _snapshot()
    runs = [{"status": "canceled", "started": False}, {"status": "failed"}]
    snapshot["records"][0]["runs"] = runs
    for expected in ("—", "0"):
        document, _ = build_report(snapshot, anonymize=False, costs=True, lang="en")
        assert _card("ops_started_attempts", expected) in _operations(document)
        runs[-1]["started"] = False


@pytest.mark.parametrize("missing_date", [True, False])
def test_partial_analysis_week_keeps_positive_counts_but_withholds_zero(missing_date):
    snapshot = _snapshot()
    record = snapshot["records"][0]
    if missing_date:
        record["analyses"][1].pop("created_at")
    else:
        record["analyses"] = record["analyses"][:1]
        record["completeness"]["analyses"] = "partial"
    document, report = build_report(snapshot, anonymize=False, costs=True, lang="en")
    (week,) = report["analysis"]["weekly"]
    assert week["week_start"] == "2026-01-05" and week["outcomes"]["partial"] == 1
    cells = "<td>—</td>" * 3 + "<td>1</td>" + "<td>—</td>" * 3
    assert f"<td>{week['week_start']}</td><td>1</td>{cells}" in _operations(document)


@pytest.mark.parametrize(
    ("history", "undated", "priced"),
    [("unavailable", False, "—"), ("complete", True, "—"), ("complete", False, "0")],
)
def test_price_count_uses_the_same_coverage_as_review_count(history, undated, priced):
    snapshot = _snapshot()
    snapshot["scope"]["start"] = "2025-11-01"
    row = snapshot["records"][0]
    row["reviews"] = [{**row["reviews"][0], "created_at": None}] if undated else []
    row["completeness"]["discussions"] = history
    document, report = build_report(snapshot, anonymize=False, costs=True, lang="en")
    assert set(report["trends"]["four_week_comparison"]) == {
        "earlier_four_weeks",
        "latest_four_weeks",
    }
    for period in ("earlier_four_weeks", "latest_four_weeks"):
        prefix = "<tr><td>" + _label(period) + "</td>"
        cells = _operations(document).split(prefix, 1)[1].split("</tr>", 1)[0]
        assert re.findall(r"<td>(.*?)</td>", cells)[-2:] == [priced, "—"]


def test_calendar_success_is_gitlab_success_even_for_a_pre_model_stop():
    snapshot = _snapshot()
    record = snapshot["records"][0]
    success = next(run for run in record["runs"] if run["status"] == "success")
    success.update(success=False, pre_model_stop=True)
    document, report = build_report(snapshot, anonymize=False, costs=False, lang="en")
    assert report["delivery"]["successful_attempts"] == 0
    assert report["delivery"]["gitlab_successful_attempts"] == 1
    charts = _charts(_operations(document))
    assert sum(charts[0][1][1]) == sum(charts[3][1][1]) == 1
