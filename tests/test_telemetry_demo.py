"""Keep the offline demo compatible with the current snapshot and report."""

import json
from pathlib import Path
from runpy import run_path
from typing import Any

import pytest

from ocr_toolkit.telemetry.metrics import aggregate_report
from ocr_toolkit.telemetry.snapshot import read_document

DEMO = Path(__file__).resolve().parents[1] / "scripts" / "telemetry_demo.py"


@pytest.fixture(scope="module")
def demo() -> dict[str, Any]:
    snapshot = run_path(str(DEMO))["snapshot"]
    return read_document(json.dumps(snapshot()).encode())


def test_demo_emits_stable_serializable_snapshot(
    demo: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", [str(DEMO)])
    run_path(str(DEMO), run_name="__main__")
    assert read_document(capsys.readouterr().out.encode()) == demo
    assert {project["path"].split("/")[0] for project in demo["projects"]} == {"example"}
    assert all(
        record["web_url"].startswith("https://gitlab.example.test/") for record in demo["records"]
    )


def test_demo_supports_cohort_decisions_and_auditable_drilldown(demo: dict[str, Any]) -> None:
    for row in demo["records"]:
        assert row["lifecycle_observed_at"] == demo["scope"]["updated_at"]
        assert len(row["discussions"]) == len(row["reviews"]) + len(row["findings"])
        assert all(
            review["outcome"] in {"complete", "failed", "partial"} for review in row["reviews"]
        )
        if "reactions_from_others" in row["reactions"]:
            assert row["reactions"]["reactions_from_others"] == sum(
                finding["positive"] + finding["negative"] for finding in row["findings"]
            )
    report, details = aggregate_report(demo, anonymize=False, costs=True)
    assert 200 <= report["overview"]["merge_requests"] <= 320
    assert 4 <= report["overview"]["projects"] <= 5
    assert report["overview"]["lifecycle"]["opened"] > 0
    assert report["process"]["stage_timing"]["ready"]
    assert {row["role"] for row in report["process"]["participants"]} == {"author", "reviewer"}
    assert len(report["account_activity"]) > 30
    assert all(report["invariants"].values())

    before_after = {
        row["project"]: (
            row["before"]["merged_within_14_days"]["value"],
            row["after"]["merged_within_14_days"]["value"],
        )
        for row in report["adoption"]["projects"]
    }
    assert len(before_after) >= 3
    assert any(after > before for before, after in before_after.values())
    assert any(after < before for before, after in before_after.values())

    projects = {row["project"]: row for row in report["projects"]}
    mr_cost = {
        name: row["quality"]["cost"]["per_change"]["estimated_usd"]
        for name, row in projects.items()
    }
    assert mr_cost["example/wicket"] > mr_cost["example/bramble"]
    assert projects["example/wicket"]["delivery"]["statuses"]["failed"] >= 5
    assert projects["example/hedge"]["delivery"]["attempts"] == 0
    assert report["technical"]["counts"]["tokens"]["cached"] > 0
    assert report["technical"]["partial_model_results"] > 0
    timings = report["delivery"]["job_timings"]
    assert 0 < timings["coverage"]["value"] < 1
    assert timings["durations"]["store_read"]["p50_seconds"] > 0
    assert (
        timings["durations"]["store_ready"]["p90_seconds"]
        > timings["durations"]["store_read"]["p90_seconds"]
    )
    refused, stopped = report["delivery"]["review_spend"]
    assert (refused["outcome"], refused["reason"]) == ("refused", "target_changed")
    assert refused["attempts_with_tokens"] == refused["attempts"] > 0
    assert refused["tokens"] > 0
    assert (stopped["outcome"], stopped["reason"]) == ("stopped", "diff_changed")
    assert stopped["attempts"] > 0 and stopped["attempts_with_tokens"] == 0
    assert stopped["tokens"] is None
    assert report["technical"]["approval_refusals"]["by_primary_reason"]["coverage_incomplete"] > 0
    assert report["technical"]["cost"]["by_source"]["operator_assumed_model"]["estimated_usd"] > 0
    costs = report["quality"]["cost"]
    assert costs["per_successful_result"]["estimated_usd"] > 0
    assert costs["per_successful_result"]["pricing_coverage"]["value"] < 1
    assert costs["failed_result_spend"]["estimated_usd"] > 0

    quality = report["quality"]
    assert all(
        quality["ratings"][state] > 0 for state in ("positive", "negative", "mixed", "unknown")
    )
    assert all(
        quality["verdicts"][state] > 0
        for state in ("confirmed", "partly_confirmed", "wrong", "disputed", "legacy_mixed")
    )
    applied = quality["proposal_application"]
    assert 0 < applied["numerator"] < applied["denominator"]
    assert all(
        report["analysis"]["outcomes"][state] > 0 for state in ("complete", "partial", "failed")
    )
    assert any(row["no_findings"] for row in details)
    drilldown = next(row for row in details if row["findings"] and row["open_bot_discussion"])
    assert drilldown["author"].startswith("example-dev-")
    finding = drilldown["findings"][0]
    assert finding["url"] == f"{drilldown['url']}#note_{finding['note_id']}"
    assert finding["severity"] and finding["category"]
