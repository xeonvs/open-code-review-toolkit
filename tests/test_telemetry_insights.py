"""Exercise offline analytics using synthetic findings, analyses and prices."""

import json

import pytest

from ocr_toolkit.telemetry.collection.discussions import MAX_NOTES
from ocr_toolkit.telemetry.collection.observations import merge_note_history
from ocr_toolkit.telemetry.metrics import aggregate_report
from ocr_toolkit.telemetry.metrics.common import ratio

FIRST_WEEK = "2026-01-05T12:00:00Z"
SECOND_WEEK = "2026-01-12T12:00:00Z"


def _record(project_id=1, **fields):
    """Build a minimal MR in the reporting cohort, with no optional signals."""

    return {
        "project_id": project_id,
        "iid": 17,
        "state": "opened",
        "created_at": FIRST_WEEK,
        **fields,
    }


def _snapshot(*records):
    """Provide valid scope and duplicate-local MR IDs across distinct projects."""

    return {
        "scope": {
            "start": "2026-01-05",
            "end": "2026-01-18",
            "updated_at": "2026-01-20T12:15:00Z",
            "host": "gitlab.example.test",
            "base_path": "/gitlab",
        },
        "projects": [
            {"id": 1, "path": "group/one"},
            {"id": 2, "path": "group/two"},
        ],
        "records": list(records),
    }


def _finding(note_id, **fields):
    """Build a verified note with normal closed metadata and explicit state."""

    return {
        "note_id": note_id,
        "severity": "high",
        "category": "bug",
        "resolved": True,
        "author_reply": False,
        "created_at": FIRST_WEEK,
        "repeated": False,
        **fields,
    }


def test_finding_quality_distinguishes_feedback_and_suggestion_populations():
    """Reconcile per-project notes, uncertain responses and week boundaries."""

    first = _finding(70001, positive=3, negative=0, proposals=3, applied=2)
    first_mr = _record(
        findings=[
            first,
            {**first},
            _finding(70002, positive=1, negative=1, proposals=1, applied=None, author_reply=True),
            _finding(70003, positive=0, negative=2, proposals=0, applied=0, created_at=SECOND_WEEK),
        ],
        completeness={"findings": "complete"},
    )
    second_mr = _record(
        2,
        findings=[
            _finding(70001, positive=0, negative=0, resolved=False, category="test", repeated=True),
            _finding(
                70004,
                severity="private text",
                category="private category",
                resolved=None,
                author_reply=None,
                positive=0,
                negative=None,
                proposals=1,
                applied=9,
                created_at="2026-01-19T10:00:00Z",
            ),
        ],
        completeness={"findings": "partial"},
    )
    report, _ = aggregate_report(
        _snapshot(first_mr, second_mr, _record(iid=18)), anonymize=True, costs=False
    )
    quality = report["quality"]
    assert quality["findings"] == 5
    assert quality["source_coverage"] == ratio(1, 3)
    assert quality["sources"] == {"complete": 1, "partial": 1, "unavailable": 1}
    assert quality["ratings"] == dict.fromkeys(
        ("positive", "negative", "mixed", "unrated", "unknown"), 1
    )
    assert quality["positive_rating"] == ratio(1, 2)
    assert quality["rated_coverage"] == ratio(3, 5)
    assert quality["verdicts"]["legacy_mixed"] == 1
    assert quality["fully_confirmed_rating"] == ratio(1, 3)
    assert quality["at_least_partly_confirmed_rating"] == ratio(1, 3)
    assert quality["disputed_rating"] == ratio(0, 3)
    assert quality["rating_observation_coverage"] == ratio(4, 5)
    assert quality["author_reply"] == ratio(1, 4)
    assert quality["resolution"] == ratio(3, 4)
    assert quality["repeated"] == ratio(1, 4)
    assert quality["proposals_observed"] == 5
    assert quality["proposal_application"] == ratio(2, 3)
    assert quality["proposal_outcome_coverage"] == ratio(3, 5)
    assert quality["severity_category"] == {
        "high": {"bug": 3, "test": 1},
        "unknown": {"unknown": 1},
    }
    assert quality["by_category"]["bug"]["positive_rating"] == ratio(1, 2)
    assert quality["by_category"]["test"]["resolution"] == ratio(0, 1)
    assert quality["by_category"]["unknown"]["proposal_outcome_coverage"] == ratio(0, 1)
    assert [(row["week_start"], row["findings"]) for row in quality["weekly"]] == [
        ("2026-01-05", 3),
        ("2026-01-12", 1),
    ]
    assert [row["quality"]["findings"] for row in report["projects"]] == [3, 2]
    assert list(report["projects"][0]["quality"]["by_category"]) == ["bug"]


def test_account_verdicts_distinguish_partial_confirmation_from_disagreement():
    cases = (
        (2, 0, 0, "confirmed"),
        (0, 2, 0, "wrong"),
        (1, 1, 1, "partly_confirmed"),
        (1, 1, 0, "disputed"),
        (2, 1, 1, "partly_confirmed"),
        (1, 2, 1, "disputed"),
        (2, 2, 2, "partly_confirmed"),
        (1, 1, None, "legacy_mixed"),
        (0, 0, 0, "unrated"),
        (None, None, None, "unknown"),
    )
    for positive, negative, both, verdict in cases:
        finding = _finding(70001, positive=positive, negative=negative)
        if both is not None:
            finding["both"] = both
        report, _ = aggregate_report(
            _snapshot(_record(findings=[finding])), anonymize=True, costs=False
        )
        assert {k: v for k, v in report["quality"]["verdicts"].items() if v} == {verdict: 1}


def test_known_proposal_outcomes_survive_unobserved_siblings():
    """Use each proven application state, including legacy complete counts."""

    row = _record(
        findings=[
            _finding(70001, proposals=4, proposals_known=2, applied=1),
            _finding(70002, proposals=2, applied=2),
            _finding(70003, proposals=1, proposals_known=0, applied=None),
            _finding(70004, proposals=3, proposals_known=True, applied=1),
            _finding(70005, proposals=1, proposals_known=2, applied=1),
            _finding(70006, proposals=2, proposals_known=1, applied=None),
            _finding(70007, proposals=2, proposals_known=1, applied=2),
        ],
        completeness={"findings": "complete"},
    )
    report, details = aggregate_report(_snapshot(row), costs=False, anonymize=False)
    quality = report["quality"]
    assert quality["proposal_application"] == ratio(3, 4)
    assert quality["proposal_outcome_coverage"] == ratio(4, 15)
    assert quality["by_category"]["bug"]["proposal_application"] == ratio(3, 4)
    findings = details[0]["findings"]
    assert [finding["proposals_known"] for finding in findings] == [2, 2, 0, None, None, None, None]
    assert [finding["applied"] for finding in findings] == [1, 2, None, None, None, None, None]


def test_analysis_outcomes_are_independent_and_missing_usage_is_unknown():
    """Keep old, complete empty, unavailable history and explicit zero distinct."""

    complete = _record(
        findings=[],
        analyses=[
            {"note_id": 61001, "outcome": "complete", "tokens": 0, "created_at": FIRST_WEEK},
            {"note_id": 61002, "outcome": "partial", "reason": "token_budget", "tokens": 5},
            {"note_id": 61003, "outcome": "failed", "reason": "private provider reply"},
            {"note_id": 61004, "outcome": [], "tokens": True, "created_at": SECOND_WEEK},
            {"note_id": 61006, "outcome": "skipped", "reason": "git_view"},
            {"note_id": 61007, "outcome": "interrupted"},
            {"note_id": 61008, "outcome": "unavailable"},
        ],
        completeness={"findings": "complete", "analyses": "complete"},
    )
    history = _record(
        iid=18,
        analyses=[{"note_id": 61005, "outcome": "partial", "reason": "timeout", "tokens": 7}],
        completeness={"analyses": "unavailable"},
    )
    report, _ = aggregate_report(
        _snapshot(complete, history, _record(2)), anonymize=False, costs=False
    )
    analysis = report["analysis"]
    assert analysis["messages"] == 8
    assert analysis["source_coverage"] == ratio(1, 3)
    assert analysis["outcomes"] == {
        "complete": 1,
        "partial": 2,
        "failed": 1,
        "unknown": 1,
        "skipped": 1,
        "interrupted": 1,
        "unavailable": 1,
    }
    assert analysis["reasons"] == {"token_budget": 1, "timeout": 1, "git_view": 1}
    assert analysis["reason_coverage"] == ratio(3, 4)
    assert analysis["tokens"] == 12
    assert analysis["token_coverage"] == ratio(3, 8)
    assert analysis["weekly"][0]["tokens"] == 0
    assert analysis["weekly"][1]["tokens"] is None
    assert report["projects"][1]["analysis"]["tokens"] is None
    assert report["delivery"]["mrs_with_delivered_review"] == 0
    assert report["technical"]["model_results"] == 0
    assert "private provider reply" not in json.dumps(report)


def test_optional_note_arrays_fail_closed_at_the_readback_limit():
    """Reject oversized note collections and downgrade incomplete identity evidence."""

    malformed = _record(
        findings=[_finding(61001)] * (MAX_NOTES + 1),
        analyses=[
            None,
            {"note_id": 61001, "outcome": "complete", "tokens": 0},
            {"note_id": 61001, "outcome": "failed", "tokens": 10},
            {"note_id": 61002, "outcome": "complete", "created_at": "0001-01-01T00:00:00+01:00"},
        ],
        completeness={"findings": "complete", "analyses": "complete"},
    )
    report, details = aggregate_report(_snapshot(malformed), anonymize=False, costs=False)
    assert report["quality"]["sources"]["unavailable"] == 1
    assert report["quality"]["positive_rating"] == ratio(0, 0)
    assert report["analysis"]["sources"]["partial"] == 1
    assert report["analysis"]["messages"] == 1
    assert report["analysis"]["date_coverage"] == ratio(0, 1)
    assert details[0]["findings"] == []


def test_reissued_analysis_is_counted_once_in_the_current_publication_week():
    """Move the updated note's current outcome and usage into its newer week."""

    note = {
        "note_id": 61001,
        "outcome": "complete",
        "tokens": 20,
        "created_at": FIRST_WEEK,
    }
    source = _snapshot(_record(analyses=[note], completeness={"analyses": "complete"}))
    initial, _ = aggregate_report(source, anonymize=True, costs=False)
    assert initial["analysis"]["weekly"][0]["week_start"] == "2026-01-05"

    reissued = {
        **note,
        "outcome": "partial",
        "reason": "token_budget",
        "tokens": 9,
        "updated_at": SECOND_WEEK,
    }
    source["records"][0]["analyses"] = merge_note_history([note], [reissued], maximum=MAX_NOTES)
    updated, _ = aggregate_report(source, anonymize=True, costs=False)
    result = updated["analysis"]
    assert result["messages"] == 1
    assert result["outcomes"]["partial"] == 1
    assert sum(result["outcomes"].values()) == 1
    assert [row["week_start"] for row in result["weekly"]] == ["2026-01-12"]
    assert result["weekly"][0]["tokens"] == 9
    assert updated["projects"][0]["analysis"]["weekly"] == result["weekly"]

    source["records"][0]["analyses"] = [{**reissued, "updated_at": "2026-01-01T10:00:00Z"}]
    impossible, _ = aggregate_report(source, anonymize=True, costs=False)
    assert impossible["analysis"]["weekly"][0]["week_start"] == "2026-01-05"


def test_named_findings_validate_private_data_and_conflicting_duplicates():
    """Keep note IDs, links and author handles exclusively in the named projection."""

    mr_url = "https://gitlab.example.test/gitlab/group/one/-/merge_requests/17"
    source = _snapshot(
        _record(
            web_url=mr_url,
            process={"participants": {"author": [{"id": 91, "username": "private-demo.author"}]}},
            findings=[
                _finding(
                    733311111,
                    severity="secret body",
                    positive=1,
                    negative=False,
                    url="https://attacker.example.test",
                ),
                _finding(7111, positive=1),
                _finding(7111, positive=2),
                _finding(True),
            ],
            completeness={"findings": "complete"},
        )
    )
    named, details = aggregate_report(source, anonymize=False, costs=False)
    anonymous, hidden_details = aggregate_report(source, anonymize=True, costs=False)
    assert hidden_details == []
    assert named["quality"] == anonymous["quality"]
    assert named["quality"]["sources"]["partial"] == 1
    assert details[0]["author"] == "private-demo.author"
    assert details[0]["findings_source"] == "partial"
    assert len(details[0]["findings"]) == 1
    finding = details[0]["findings"][0]
    assert finding["url"] == mr_url + "#note_733311111"
    assert finding["severity"] is finding["negative"] is None
    for value in ("private-demo.author", "733311111", "secret body", "attacker.example.test"):
        assert value not in json.dumps(named) + json.dumps(anonymous)
    assert "group/one" not in json.dumps(anonymous)
    binding = details[0]["sample_scope"]
    assert binding and len(binding) == 64
    assert binding not in json.dumps(named)

    source["scope"]["base_path"] = "/another"
    source["records"][0]["process"]["participants"]["author"][0]["username"] = "<raw>"
    _, changed = aggregate_report(source, anonymize=False, costs=False)
    assert changed[0]["author"] is changed[0]["url"] is changed[0]["findings"][0]["url"] is None
    assert changed[0]["sample_scope"] != binding

    source["scope"]["base_path"] = "/./"
    _, unbound = aggregate_report(source, anonymize=False, costs=False)
    assert unbound[0]["sample_scope"] is None


def test_named_work_requires_real_coverage_for_clean_and_recheck():
    """Check explicit no-finding evidence and the final comparable revision tail."""

    complete_review = {
        "outcome": "complete",
        "recognized": True,
        "findings": 0,
        "findings_reported": True,
        "retained_findings": 0,
        "reviewer_suppressed_findings": 0,
        "posting": {"inline": 0, "fallback": 0, "omitted": 0},
    }
    row = _record(
        findings=[],
        completeness={"findings": "complete", "revisions": "complete"},
        reviews=[complete_review],
        review_on_current_head=True,
        checkpoints=[{}],
        revisions=[{"final_tail": True, "comparable": True, "commits": 1}],
    )

    def work():
        """Inspect exactly the named row available to the HTML renderer."""

        _, details = aggregate_report(_snapshot(row), costs=False, anonymize=False)
        return details[0]["no_findings"], details[0]["needs_recheck"]

    assert work() == (False, True)
    row["completeness"]["revisions"] = "partial"
    assert work() == (False, None)
    row["completeness"]["versions"] = "complete"
    assert work() == (False, True)
    row["revisions"][0]["commits"] = 0
    assert work() == (False, None)
    row["completeness"]["revisions"] = "complete"
    assert work() == (True, False)
    for receipt in ({"state": "disabled"}, {"version": "v4", "state": "disabled"}):
        complete_review["publication_filter"] = receipt
        assert work() == (True, False)
    complete_review["publication_filter"] = {"state": "publication-filtered"}
    assert work() == (False, False)
    del complete_review["publication_filter"]
    complete_review["coverage_invalid"] = True
    assert work() == (False, False)
    del complete_review["coverage_invalid"]
    row["revisions"][0]["comparable"] = False
    complete_review["retained_findings"] = None
    assert work() == (False, None)
    complete_review["retained_findings"] = 0
    row["reviews"].append({"outcome": "complete"})
    assert work() == (False, None)
    row["reviews"].pop()
    row["completeness"]["findings"] = "partial"
    assert work() == (False, None)


def test_quality_costs_keep_pricing_and_cohorts_explicit():
    """Price known Review units and withhold expenses for unlinked events."""

    first = _record(
        findings=[_finding(61001, proposals=4, applied=2)],
        analyses=[{"note_id": 62001, "outcome": "complete", "tokens": 1000}],
        runs=[{"attempt_kind": "repeat_same_pipeline", "status": "failed"}],
        reviews=[
            {"outcome": "complete", "model": "demo-model", "tokens": {"input": 100, "output": 50}},
            {"outcome": "failed", "tokens": {"input": 10, "output": 5}},
            {"outcome": "failed", "result_kind": "status", "status_type": "failed_result"},
            {"outcome": "failed", "result_kind": "status", "status_type": "failure"},
        ],
    )
    second = _record(2, reviews=[{"outcome": "complete", "tokens": {"input": 20, "output": 5}}])
    source = _snapshot(first, second)
    source["prices"] = {"demo-model": {"prompt": "0.001", "completion": "0.002"}}
    source["projects"][0].update(cost_model="demo-model", cost_model_observed_at=SECOND_WEEK)
    report, _ = aggregate_report(source, anonymize=True, costs=True)
    costs = report["quality"]["cost"]
    assert costs["per_change"] == {
        "units": 1,
        "pricing_coverage": ratio(1, 2),
        "estimated_usd": pytest.approx(0.22),
        "by_source": {
            "publication_model": 0,
            "operator_assumed_model": 0,
            "current_project_configuration": 1,
            "unavailable": 1,
        },
    }
    assert costs["per_successful_result"]["estimated_usd"] == pytest.approx(0.20)
    assert costs["per_successful_result"]["pricing_coverage"] == ratio(1, 2)
    assert costs["per_successful_result"]["by_source"]["publication_model"] == 1
    assert costs["failed_result_spend"]["estimated_usd"] == pytest.approx(0.02)
    assert costs["failed_result_spend"]["pricing_coverage"] == ratio(1, 2)
    assert costs["failed_result_spend"]["by_source"]["current_project_configuration"] == 1
    assert costs["per_applied_proposal"]["pricing_coverage"] == ratio(0, 2)
    assert costs["repeat_spend"]["pricing_coverage"] == ratio(0, 1)
    assert costs["repeat_spend"]["by_source"]["unavailable"] == 1
    assert (
        costs["per_applied_proposal"]["estimated_usd"]
        is costs["repeat_spend"]["estimated_usd"]
        is None
    )
    assert report["analysis"]["tokens"] == 1000

    disabled, _ = aggregate_report(source, anonymize=True, costs=False)
    assert "cost" not in disabled["quality"]
    assert all("cost" not in row["quality"] for row in disabled["projects"])


@pytest.mark.parametrize("state", ["opened", "closed", "merged"])
def test_real_zero_finding_publication_requires_unchanged_reviewed_revision(state):
    from ocr_toolkit.posting.formatting import summarize_result
    from ocr_toolkit.posting.payloads import build_marked_note_body
    from ocr_toolkit.telemetry.publications import parse_publication

    summary = parse_publication(build_marked_note_body(summarize_result(0, 0, 0, 0)))
    tail = {"final_tail": True, "comparable": True, "commits": 0}
    row = _record(
        state=state,
        reviews=[summary],
        checkpoints=[{}],
        revisions=[tail],
        findings=[],
        completeness={"findings": "complete", "revisions": "complete"},
    )

    def eligible():
        _, details = aggregate_report(_snapshot(row), costs=False, anonymize=False)
        return details[0]["no_findings"]

    # A successful job for B does not link an older publication for A to B.
    assert not eligible()
    row["review_on_current_head"] = False
    assert not eligible()
    row["review_on_current_head"] = True
    assert eligible()
    coverage = dict(selected=2, completed=1, reused=1, failed=0, waived=0)
    summary["coverage"] = coverage
    assert eligible()
    for bad in (
        [],
        {"selected": 2},
        {**coverage, "completed": 0},
        {**coverage, "excluded": 1},
        {**coverage, "completed": True},
    ):
        summary["coverage"] = bad
        assert not eligible()
    summary["coverage"] = coverage
    tail["commits"] = 1
    assert not eligible()
    tail.update(commits=0, comparable=False)
    assert not eligible()
    tail["comparable"] = True
    row["completeness"]["revisions"] = "partial"
    assert not eligible()


@pytest.mark.parametrize("start,end", [("0001-01-01", "0001-01-31"), ("9999-12-01", "9999-12-31")])
def test_calendar_window_limits_and_unrepresentable_offsets(start, end):
    from ocr_toolkit.telemetry.metrics.common import timestamp

    record = _record(created_at=end + "T01:00:00Z")
    source = _snapshot(record)
    source["scope"].update(start=start, end=end, updated_at=end + "T23:59:59.999999Z")
    report, _ = aggregate_report(source, costs=False, anonymize=True)
    assert report["overview"]["lifecycle"]["opened"] == 1
    assert timestamp("0001-01-01T00:00:00+01:00") is None
    assert timestamp("9999-12-31T23:00:00-02:00") is None


def test_calendar_expires_day_one_and_closes_sunday_at_last_microsecond():
    source = _snapshot(_record())
    source["scope"].update(end="2026-01-19", updated_at="2026-01-19T23:59:59Z")
    report, _ = aggregate_report(source, anonymize=True, costs=False)
    assert [row["opened"] for row in report["trends"]["rolling_14_days"]] == [1, 0]
    for part, full in [("999998", False), ("999999", True)]:
        source["scope"]["updated_at"] = "2026-01-11T23:59:59." + part + "Z"
        report, _ = aggregate_report(source, anonymize=True, costs=False)
        assert report["trends"]["weekly"][0]["complete_week"] is full
