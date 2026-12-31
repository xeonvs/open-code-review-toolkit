"""Exercise offline history, coverage, cost, and localized rendering with synthetic facts."""

import json
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser

import pytest

from ocr_toolkit.posting.formatting import format_token_usage_summary, summarize_result
from ocr_toolkit.posting.payloads import build_marked_note_body
from ocr_toolkit.posting.workflow import summary_with_run_marker
from ocr_toolkit.telemetry.metrics.common import ratio
from ocr_toolkit.telemetry.metrics.process import adoption_comparison
from ocr_toolkit.telemetry.metrics.technical import technical_summary
from ocr_toolkit.telemetry.presentation import build_report
from ocr_toolkit.telemetry.publications import parse_publication


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs)["href"])


def test_rendered_coverage_exclusions_reach_technical_totals():
    note = summarize_result(
        0,
        0,
        0,
        0,
        outcome_status="partial",
        coverage_summary="Coverage: selected 1; completed 1; reused 0; failed 0; waived 0; excluded 2.",
    )
    publication = parse_publication(build_marked_note_body(summary_with_run_marker(note, "a" * 32)))
    assert publication and publication["coverage"]["excluded"] == 2
    totals = technical_summary([publication], {}, prices={}, costs=False)["counts"]
    assert totals["coverage"]["excluded"] == 2


def _snapshot():
    parsed = parse_publication(
        "## Open Code Review\n\n"
        "**Review incomplete — 1 finding published**\n\n"
        "<details>\n<summary>Technical details</summary>\n\n"
        "- Coverage: selected 2; completed 1; reused 0; failed 1; waived 0.\n"
        "</details>\n"
    )
    assert parsed is not None
    return {
        "projects": [
            {"id": 481747, "path": "synthetic/team", "archived": True, "access": "partial"},
            {"id": 732145, "path": "synthetic/zero<test>", "archived": False, "access": "complete"},
        ],
        "scope": {
            "start": "2026-01-01",
            "end": "2026-03-01",
            "discovery": "explicit",
            "bot": "synthetic.bot",
            "host": "gitlab.example.test",
            "updated_at": "2026-03-02T09:00:00Z",
        },
        "records": [
            {
                "project_id": 481747,
                "iid": 247915,
                "state": "merged",
                "created_at": "2026-01-19T09:00:00Z",
                "merged_at": "2026-01-24T09:00:00Z",
                "web_url": "https://gitlab.example.test/synthetic/team/-/merge_requests/247915",
                "revisions": [
                    {
                        "comparable": True,
                        "commits": 4,
                        "non_merge_commits": 2,
                        "followup_review": True,
                    },
                    {"comparable": True, "commits": 0, "non_merge_commits": 0, "final_tail": True},
                ],
                "runs": [
                    {
                        "status": "failed",
                        "started": True,
                        "started_at": "2026-01-19T10:00:00Z",
                        "allow_failure": True,
                        "pipeline_created_at": "2026-01-19T09:32:00Z",
                    },
                    {
                        "status": "success",
                        "success": True,
                        "started": True,
                        "started_at": "2026-01-20T10:00:00Z",
                        "pipeline_created_at": "2026-01-20T09:00:00Z",
                        "created_at": "2026-01-20T09:55:00Z",
                        "review_finished_at": "2026-01-20T10:05:00Z",
                        "attempt_kind": "repeat_new_pipeline",
                    },
                ],
                "checkpoints": [{"pipeline_created_at": "2026-01-20T09:00:00Z"}],
                "reviews": [
                    {
                        **parsed,
                        "created_at": "2026-01-19T10:03:00Z",
                        "model": "synthetic/private-model",
                        "tokens": {"input": 10, "output": 3, "cached": 4, "total": 13},
                        "publication_filter": {
                            "version": "v4",
                            "state": "publication-filtered",
                            "public_output": {
                                "comments": 1,
                                "warnings": 0,
                                "fields": 0,
                                "reason_counts": {"secret": 1},
                            },
                            "private_sanitization": {"fields": 2, "reason_counts": {"pii": 2}},
                        },
                    },
                    {
                        "created_at": "2026-01-20T10:06:00Z",
                        "outcome": "complete",
                        "recognized": True,
                        "findings": 0,
                        "tokens": {"total": 5},
                    },
                    {
                        "created_at": "2026-01-21T10:06:00Z",
                        "outcome": "setup_pending",
                        "recognized": True,
                        "result_kind": "pre_model",
                    },
                ],
                "process": {
                    "assigned_reviewer_count": 2,
                    "assigned_involved_reviewer_count": 1,
                    "first_assigned_reviewer_action_at": "2026-01-20T09:00:00Z",
                    "changed_lines": 501,
                },
                "completeness": {
                    "reactions": "complete",
                    "discussions": "complete",
                    "pipelines": "complete",
                    "revisions": "complete",
                },
                "discussions": [{"bot_note_count": 3, "has_author_reply": True}],
                "reactions": {
                    "reacted_bot_notes": 1,
                    "author_reactions": 2,
                    "reactions_from_others": 3,
                },
                "correlation": {"messages": 1, "matched_messages": 1},
            },
            {
                "project_id": 481747,
                "iid": 247916,
                "state": "opened",
                "draft": True,
                "created_at": "2026-02-25T09:00:00Z",
                "web_url": "https://different.example.test/invalid",
                "reviews": [{"recognized": False, "outcome": "complete"}],
                "process": {},
                "completeness": {"reactions": "partial", "revisions": "unavailable"},
                "reactions": {"author_reactions": 1000},
            },
        ],
        "prices": {
            "synthetic/private-model": {
                "prompt": "0.01",
                "completion": "0.02",
                "input_cache_read": "0.003",
            }
        },
        "prices_at": "2026-03-02T05:00:00Z",
    }


def test_report_separates_delivery_coverage_and_excludes_incomplete_reaction_samples():
    _, report = build_report(_snapshot(), anonymize=False, costs=True, lang="en")
    assert report["overview"]["archived_projects"] == 1
    assert report["overview"]["projects_with_merge_requests"] == 1
    assert report["projects"][0]["access"] == "partial"
    delivery = report["delivery"]
    assert (
        delivery["attempts"],
        delivery["successful_attempts"],
        delivery["reviewed_revisions"],
    ) == (2, 1, 1)
    assert delivery["mrs_with_delivered_review"] == 1
    assert delivery["mrs_with_partial_model_delivery"] == 1
    assert delivery["reaction_snapshot"] == {
        "author_reactions": 2,
        "reacted_bot_notes": 1,
        "reactions_from_others": 3,
    }
    assert delivery["reaction_snapshot_coverage"] == ratio(1, 2)
    assert report["source_coverage"]["reactions"] == {"complete": 1, "partial": 1}
    assert report["source_coverage"]["pipelines"] == {"complete": 1, "unavailable": 1}
    technical = report["technical"]
    assert technical["observed_publications"] == 4
    assert technical["recognized_publications"] == 3
    assert technical["counts"]["tokens"] == {"input": 10, "output": 3, "cached": 4, "total": 18}
    assert technical["cost"]["estimated_usd"] == 0.132
    assert technical["cost"]["pricing_coverage"] == ratio(1, 2)
    assert technical["cost"]["usage_coverage"] == ratio(1, 2)
    assert technical["partial_model_results"] == 1
    assert technical["successful_model_results"] == 1
    assert technical["publication_dlp"]["omitted"]["comments"] == 1
    assert technical["publication_dlp"]["reasons"]["secret"] == 1
    assert technical["publication_dlp"]["private_sanitization"]["pii"] == 2
    process = report["process"]
    assert process["merged_within_14_days"] == ratio(1, 1)
    assert process["revision_flow"]["non_merge_commits"] == 2
    assert process["revision_flow"]["merge_commits"] == 2
    assert process["revision_flow"]["mrs_with_unknown_change"] == 1
    assert process["calendar_durations"]["opening_to_assigned_action"]["p50_seconds"] == 86400
    assert report["trends"]["four_week_comparison"]["earlier_four_weeks"]["attempts"] == 2


def test_render_localizes_html_with_stable_json_and_omits_identifiers_and_costs():
    source = _snapshot()
    english, report = build_report(source, anonymize=True, costs=False, lang="en")
    russian, translated = build_report(source, anonymize=True, costs=False, lang="ru")
    named, _ = build_report(source, anonymize=False, costs=False, lang="en")
    assert report == translated
    assert "<title>Review telemetry</title>" in english
    assert "<title>Телеметрия ревью</title>" in russian
    assert "Проект 01" in russian
    assert "<svg " in english
    assert "100.0% (1/1)" in english
    assert "zero&lt;test&gt;" in named
    links = _Links()
    links.feed(named)
    assert "https://gitlab.example.test/synthetic/team/-/merge_requests/247915" in links.links
    assert all("different.example.test" not in link for link in links.links)
    anonymized = english + russian + json.dumps(report)
    for value in (
        "synthetic",
        "247915",
        "481747",
        "gitlab.example.test",
        "estimated_usd",
        "prices_at",
    ):
        assert value not in anonymized


def _adoption_periods(adopted):
    periods = []
    for offset in range(-16, 10):
        opened = adopted + timedelta(days=3 * offset)
        merged = opened + timedelta(days=2) if offset >= 0 else None
        periods.append(
            {
                "created_at": opened.isoformat(),
                "merged_at": merged.isoformat() if merged else None,
                "closed_at": None if merged else (opened + timedelta(days=1)).isoformat(),
                "state": "merged" if merged else "closed",
                "process": {"changed_lines": 42},
                "runs": [{"created_at": adopted.isoformat()}] if offset == 0 else [],
            }
        )
    periods.append({"created_at": (adopted - timedelta(days=1)).isoformat(), "state": "opened"})
    return periods


def test_adoption_uses_balanced_observed_window_and_excludes_transitional_mrs():
    adopted = datetime(2026, 2, 1, tzinfo=UTC)
    periods = _adoption_periods(adopted)
    captured = adopted + timedelta(days=60)
    comparison = adoption_comparison(
        {1: periods, 2: periods},
        {1: "Project 01", 2: "Project 02"},
        captured,
        captured_at=captured,
    )
    assert comparison["eligible_projects"] == 2
    assert comparison["exclusions"]["transitional"] == 2
    assert comparison["projects"][0]["sample_per_period"] == 10
    assert comparison["effect"]["before"] == ratio(0, 20)
    assert comparison["effect"]["after"] == ratio(20, 20)
    assert comparison["effect"]["pooled_delta"] == 1.0
    assert comparison["effect"]["confidence_interval_95"] == {"low": 1.0, "high": 1.0}
    assert comparison["by_change_size"]["small"]["after"] == ratio(20, 20)


def test_future_scope_has_no_observed_calendar_days():
    snapshot = _snapshot()
    snapshot["scope"].update(start="2026-03-10", end="2026-04-10")
    snapshot["records"] = []
    _, report = build_report(snapshot, anonymize=True, costs=False, lang="en")
    assert report["scope"]["observed_through"] == report["scope"]["captured_at"]
    assert report["trends"]["daily"] == []
    assert report["process"]["merged_within_14_days"] == ratio(0, 0)


def test_optional_signals_require_observations_and_hidden_findings_are_not_clean():
    base = {"outcome": "complete", "recognized": True, "result_kind": "model"}
    for retained, clean in ((1, 0), (0, 1), (None, 0)):
        row = {**base, "findings": 0, "retained_findings": retained}
        assert technical_summary([row], {}, prices={}, costs=False)["clean_model_results"] == clean
    technical = technical_summary(
        [
            {
                **base,
                "findings": 0,
                "findings_reported": True,
                "tool_calls": 0,
                "retained_findings": 0,
            },
            {**base, "findings": 0, "findings_reported": False, "warning_count": 0},
            {**base, "findings": 0, "reviewer_suppressed_findings": 2},
            {**base, "findings": 0, "posting": {"omitted": 1}},
            {**base, "model_started": False, "outcome": "skipped"},
            {**base, "recognized": False, "tokens": {"total": 10}},
            {
                **base,
                "mcp": {
                    "kind": "verified_calls",
                    "servers": 2,
                    "calls": 3,
                    "calls_by_name": {"ocr_toolkit_evidence": 1, "ocr_toolkit_federation": 2},
                },
            },
        ],
        {},
        prices={},
        costs=False,
    )
    assert technical["recognized_publications"] == 6
    assert technical["model_results"] == 5
    assert technical["clean_model_results"] == 1
    assert technical["unrecognized_token_counts"] == {"total": 10}
    assert technical["tool_call_distribution"] == {
        "count": 1,
        "mean": 0,
        "p50": 0,
        "p75": 0,
        "p90": 0,
    }
    assert technical["field_coverage"]["warning_count"] == ratio(1, 5)
    assert technical["counts"]["mcp.verified_calls"] == {
        "ocr_toolkit_evidence": 1,
        "ocr_toolkit_federation": 2,
    }


def test_locked_state_counts_and_renders():
    source = _snapshot()
    source["records"][1]["state"] = "locked"
    rendered, report = build_report(source, anonymize=False, costs=False, lang="ru")
    assert report["overview"]["lifecycle"] == {"closed": 0, "locked": 1, "merged": 1, "opened": 0}
    assert "<td>Заблокировано</td>" in rendered


def test_rolling_merge_rate_waits_for_all_openings_on_the_last_day():
    source = _snapshot()
    source["scope"].update(start="2026-05-19", end="2026-06-15", updated_at="2026-06-15T12:00:00Z")
    source["records"] = [
        {
            "project_id": 481747,
            "iid": 1,
            "state": "merged",
            "created_at": "2026-06-01T18:00:00Z",
            "merged_at": "2026-06-02T09:00:00Z",
        },
        {
            "project_id": 481747,
            "iid": 2,
            "state": "opened",
            "created_at": "2026-06-01T19:00:00Z",
            "lifecycle_observed_at": "2026-06-15T19:00:00Z",
        },
        {
            "project_id": 481747,
            "iid": 3,
            "state": "opened",
            "created_at": "2026-06-01T19:00:00Z",
            "lifecycle_observed_at": "2026-06-04T19:00:00Z",
        },
    ]

    def june_first_rate():
        _, result = build_report(source, anonymize=True, costs=False, lang="en")
        windows = result["trends"]["rolling_14_days"]
        return next(row for row in windows if row["date"] == "2026-06-01").get(
            "merge_completion_rate"
        )

    assert june_first_rate() is None
    source["scope"]["updated_at"] = "2026-06-15T23:59:59.999999Z"
    assert june_first_rate() == ratio(1, 2)


def test_calendar_uses_retry_job_day_and_enforces_exact_capture_time():
    source = _snapshot()
    source["scope"].update(start="2026-05-31", end="2026-06-01", updated_at="2026-06-01T12:00:00Z")
    record = source["records"][0]
    record.update(created_at="2026-05-31T23:00:00Z", merged_at="2026-06-01T12:00:00.1Z")
    source["records"][1].update(created_at="2026-06-01T12:00:00.1Z")
    first_pipeline = "2026-05-31T23:30:00Z"
    record["runs"] = [
        {"pipeline_created_at": first_pipeline, "status": "failed"},
        {
            "pipeline_created_at": first_pipeline,
            "created_at": "2026-06-01T12:00:00Z",
            "status": "failed",
        },
        {
            "pipeline_created_at": first_pipeline,
            "created_at": "2026-06-01T12:00:00.1Z",
            "status": "failed",
        },
    ]
    observed, later, _ = record["reviews"]
    record["reviews"] = [
        {**observed, "created_at": "2026-06-01T12:00:00Z"},
        {**later, "created_at": "2026-06-01T12:00:00.1Z"},
    ]
    _, report = build_report(source, anonymize=True, costs=True, lang="en")
    sunday, monday = report["trends"]["daily"]
    assert (sunday["attempts"], monday["attempts"]) == (1, 1)
    assert (sunday["opened"], monday["opened"], monday["merged"]) == (1, 0, 0)
    assert (monday["publications"], monday["tokens"], monday["estimated_usd"]) == (1, 13, 0.132)
    assert report["overview"]["lifecycle"]["merged"] == 1
    assert report["delivery"]["attempts"] == 3


def test_inactivity_uses_snapshot_time_and_reactions_require_current_coverage():
    source = _snapshot()
    source["scope"].update(updated_at="2026-04-15T12:00:00Z")
    first, second = source["records"]
    first.update(state="opened")
    for row in (first, second):
        row["completeness"].update(
            discussions="complete", versions="complete", approvals="complete"
        )
    first["process"].update(
        latest_meaningful_activity_at="2026-04-04T12:00:00Z",
        human_reactions_comparable=True,
        author_reactions_to_assigned_review=0,
    )
    second["process"].update(
        latest_meaningful_activity_at="2026-02-27T12:00:00Z",
        human_reactions_comparable=True,
        author_reactions_to_assigned_review=1000,
    )
    second["completeness"]["reactions"] = "unavailable"
    _, report = build_report(source, anonymize=True, costs=False, lang="en")
    process = report["process"]
    assert report["scope"]["observed_through"].startswith("2026-03-01")
    assert process["open_inactivity"] == {"days_8_14": 1, "days_15_plus": 1}
    assert process["author_reaction_coverage"] == ratio(1, 2)
    assert process["author_reactions_to_assigned_review"] == ratio(0, 1)
    assert process["process_counts"]["author_reactions_to_assigned_review"] == 0
    assert process["process_field_coverage"]["author_reactions_to_assigned_review"] == ratio(1, 2)
    second["completeness"]["versions"] = "partial"
    _, partial = build_report(source, anonymize=True, costs=False, lang="en")
    assert partial["process"]["open_inactivity"] == {"days_8_14": 1, "unknown": 1}


def test_preparing_and_canceling_jobs_are_nonterminal():
    source = _snapshot()
    for run, state in zip(source["records"][0]["runs"], ("preparing", "canceling"), strict=True):
        run["status"] = state
    _, report = build_report(source, anonymize=True, costs=False, lang="en")
    assert report["delivery"]["statuses"] == {"preparing": 1, "canceling": 1}
    assert report["delivery"]["failed_created_attempts"] == ratio(0, 2)
    assert sum(day["failed_attempts"] for day in report["trends"]["daily"]) == 0


def test_project_path_reuse_keeps_adoption_and_drilldowns_distinct():
    source = _snapshot()
    source["scope"].update(start="2025-12-01", end="2026-03-15", updated_at="2026-03-16T00:00:00Z")
    adopted = datetime(2026, 2, 1, tzinfo=UTC)
    source["projects"][1].update(path="synthetic/team", access="unavailable")
    source["records"] = [
        {
            **row,
            "project_id": project["id"],
            "iid": 91224 + index,
            "web_url": f"https://gitlab.example.test/synthetic/team/-/merge_requests/{91224 + index}",
        }
        for project in source["projects"]
        for index, row in enumerate(_adoption_periods(adopted))
    ]
    named, named_report = build_report(source, anonymize=False, costs=False, lang="en")
    anonymous, anon_report = build_report(source, anonymize=True, costs=False, lang="en")
    for report in (named_report, anon_report):
        assert report["overview"]["projects_with_merge_requests"] == 2
        assert report["overview"]["projects_with_attempts"] == 2
        assert report["adoption"]["eligible_projects"] == 2
        assert report["adoption"]["effect"]["after"] == ratio(20, 20)
    assert [row["project"] for row in named_report["projects"]] == [
        "synthetic/team (1)",
        "synthetic/team (2)",
    ]
    assert [row["project"] for row in anon_report["projects"]] == ["Project 01", "Project 02"]
    details = named.split('<h3 id="details">', 1)[1]
    assert "<summary>synthetic/team (1)</summary>" in details
    assert "<summary>synthetic/team (2)</summary>" in details
    assert details.count("!91224") == 2
    assert "https://gitlab.example.test/" not in details
    assert "synthetic/team" not in anonymous and "!91224" not in anonymous


@pytest.mark.parametrize(
    ("host", "url", "linked"),
    [
        (
            "gitlab.example.test:8443",
            "https://gitlab.example.test:8443/forge/synthetic/team/-/merge_requests/247915",
            True,
        ),
        ("", "https:///other.example.test/synthetic/team/-/merge_requests/247915", False),
        (
            "gitlab.example.test",
            "https://gitlab.example.test/forge/other/team/-/merge_requests/247915",
            False,
        ),
        (
            "gitlab.example.test",
            "https://gitlab.example.test/forge/synthetic/team/-/merge_requests/247916",
            False,
        ),
        (
            "gitlab.example.test",
            "https://gitlab.example.test/forge/synthetic/team/-/merge_requests/247915?redirect=1",
            False,
        ),
        (
            "gitlab.example.test",
            "https://gitlab.example.test/other/../forge/synthetic/team/-/merge_requests/247915",
            False,
        ),
    ],
)
def test_offline_links_require_nonempty_https_authority_and_exact_project_mr_path(
    host, url, linked
):
    source = _snapshot()
    source["scope"].update(host=host, base_path="/forge")
    source["records"][0]["web_url"] = url
    rendered, _ = build_report(source, anonymize=False, costs=False, lang="en")
    links = _Links()
    links.feed(rendered)
    assert (url in links.links) is linked
    assert "!247915" in rendered


def test_legacy_dlp_reason_counts_remain_distinct_from_current_public_filters():
    reviews = [
        {
            "recognized": True,
            "outcome": "complete_publication_filtered",
            "publication_filter": {
                "state": "publication-filtered",
                "historical_reason_counts": {"pii": 3},
            },
        },
        {
            "recognized": True,
            "outcome": "complete_publication_filtered",
            "publication_filter": {
                "state": "publication-filtered",
                "public_output": {"reason_counts": {"pii": 1}},
            },
        },
        {
            "recognized": True,
            "outcome": "complete",
            "publication_filter": {
                "state": "private-sanitized",
                "private_sanitization": {"fields": 2, "reason_counts": {"pii": 2}},
            },
        },
    ]
    values = technical_summary(reviews, {}, prices={}, costs=False)["publication_dlp"]
    assert values["historical_reasons"] == {"pii": 3}
    assert values["reasons"] == {"pii": 1}
    assert values["private_sanitization"] == {"pii": 2}


def test_named_model_ids_remain_literal_and_active_job_states_are_localized():
    source = _snapshot()
    record = source["records"][0]
    record["reviews"][0]["model"] = "medium"
    record["runs"] = [
        {"status": status, "created_at": "2026-01-19T10:00:00Z"}
        for status in ("created", "pending", "running", "scheduled", "waiting_for_resource")
    ]
    named, report = build_report(source, anonymize=False, costs=False, lang="ru")
    assert any(row["model"] == "medium" for row in report["technical"]["models"])
    assert "<td>medium</td>" in named and "<td>Средние</td>" not in named
    for status in ("Создано", "В очереди", "Выполняется", "Запланировано", "Ожидает ресурса"):  # noqa: RUF001
        assert f'<th scope="row">{status}</th>' in named
    anon, _ = build_report(source, anonymize=True, costs=False, lang="ru")
    assert "<td>Модель 01</td>" in anon


def test_empty_recent_chart_shows_its_range_while_earlier_usage_stays_in_table():
    source = _snapshot()
    source["scope"].update(end="2026-06-01", updated_at="2026-06-02T00:00:00Z")
    html, report = build_report(source, anonymize=True, costs=True, lang="en")
    weekly = report["trends"]["weekly"]
    assert any(row["tokens"] == 18 for row in weekly[:-12])
    assert all(row["tokens"] is None for row in weekly[-12:])
    assert "<figcaption>Reported tokens by day</figcaption>" in html
    assert report["trends"]["daily"][0]["date"] in html
    assert report["trends"]["daily"][-1]["date"] in html


def test_adoption_excludes_early_terminal_and_still_open_mrs_of_equal_age():
    adopted = datetime(2026, 2, 1, tzinfo=UTC)
    horizon = adopted + timedelta(days=40)
    observed_at = horizon.isoformat()
    opened = (horizon - timedelta(days=2)).isoformat()
    mature = [
        row
        for row in _adoption_periods(adopted)
        if row["created_at"] < (adopted + timedelta(days=27)).isoformat()
    ]
    early = [
        {"created_at": opened, "state": "opened", "lifecycle_observed_at": observed_at},
        {
            "created_at": opened,
            "state": "merged",
            "merged_at": observed_at,
            "lifecycle_observed_at": observed_at,
        },
    ]
    baseline = adoption_comparison({1: mature}, {1: "Project 01"}, horizon, captured_at=horizon)
    report = adoption_comparison(
        {1: mature + early}, {1: "Project 01"}, horizon, captured_at=horizon
    )
    assert report["eligible_projects"] == 0
    assert (
        report["exclusions"]["unobserved_completion_window"]
        == baseline["exclusions"]["unobserved_completion_window"] + 2
    )


def test_adoption_uses_job_time_and_only_skips_self_service_with_complete_evidence():
    adopted = datetime(2026, 2, 1, tzinfo=UTC)
    horizon = adopted + timedelta(days=60)
    rows = _adoption_periods(adopted)
    first_job = next(row["runs"][0] for row in rows if row["runs"])
    first_job["pipeline_created_at"] = (adopted - timedelta(days=2)).isoformat()
    last_terminal = rows[-2]
    last_terminal["process"].update(terminal_actor_is_author=True, involved_reviewer_count=0)
    last_terminal["completeness"] = {"discussions": "complete", "approvals": "unavailable"}
    report = adoption_comparison({1: rows}, {1: "Project 01"}, horizon, captured_at=horizon)
    assert report["eligible_projects"] == 1
    assert report["projects"][0]["adoption_at"] == adopted.isoformat()
    assert report["effect"]["after"] == ratio(10, 10)
    last_terminal["completeness"]["approvals"] = "complete"
    verified = adoption_comparison({1: rows}, {1: "Project 01"}, horizon, captured_at=horizon)
    assert verified["exclusions"]["self_service"] == 1
    assert verified["eligible_projects"] == 0


def test_edited_terminal_note_is_latest_by_normalized_content_timestamp():
    source = _snapshot()
    source["records"] = [source["records"][0]]
    source["records"][0]["reviews"] = [
        {
            "created_at": "2026-01-19T10:00:00Z",
            "updated_at": "2026-01-24T11:00:00+01:00",
            "result_kind": "terminal_lifecycle",
            "outcome": "terminal_merged",
        },
        {"created_at": "2026-01-24T09:30:00Z", "result_kind": "status", "outcome": "failed"},
    ]
    _, report = build_report(source, anonymize=True, costs=False, lang="en")
    assert report["delivery"]["latest_observed_outcomes"] == {"terminal_merged": 1}
    assert report["delivery"]["mrs_with_successful_job_and_latest_failed_result"] == 0


def test_retained_intervals_preserve_history_without_claiming_a_fresh_tail():
    source = _snapshot()
    fresh = source["records"][0]
    fresh["revisions"] = [fresh["revisions"][1]]
    stale = source["records"][1]
    stale["revisions"] = list(fresh["revisions"])
    _, report = build_report(source, anonymize=True, costs=False, lang="en")
    flow = report["process"]["revision_flow"]
    assert flow["comparable_intervals"] == 2
    assert flow["mrs_with_fresh_final_revision"] == 1
    assert flow["mrs_with_no_observed_change"] == 1
    assert flow["mrs_with_unknown_change"] == 1


def test_current_project_model_prices_only_unattributed_reviews_and_keeps_sources_separate():
    source = _snapshot()
    current_model = "synthetic/private-project-configuration"
    source["projects"][0].update(
        cost_model=current_model, cost_model_observed_at="2026-03-02T09:01:00Z"
    )
    source["prices"][current_model] = {
        "prompt": "0.02",
        "completion": "0.03",
        "input_cache_read": "0.005",
    }
    record, other = source["records"]
    baseline = {"recognized": True, "outcome": "complete", "result_kind": "model"}
    record["reviews"].extend(
        [
            {
                **baseline,
                "created_at": "2026-01-20T14:00:00Z",
                "tokens": {"input": 20, "output": 5, "cached": 2, "total": 25},
            },
            {
                **baseline,
                "created_at": "2026-01-20T15:00:00Z",
                "model": "synthetic/unpriced-review-alias",
                "tokens": {"input": 1, "output": 1},
            },
        ]
    )
    other.update(
        project_id=732145,
        reviews=[
            {**baseline, "created_at": "2026-02-25T10:00:00Z", "tokens": {"input": 1, "output": 1}}
        ],
    )
    doc, report = build_report(source, anonymize=True, costs=True, lang="ru")
    cost = report["technical"]["cost"]
    assert cost["estimated_usd"] == 0.652
    assert cost["pricing_coverage"] == ratio(2, 5)
    assert cost["usage_coverage"] == ratio(4, 5)
    assert cost["by_source"] == {
        "operator_assumed_model": {
            "model_results": 0,
            "estimated_usd": None,
            "pricing_coverage": ratio(0, 0),
            "usage_coverage": ratio(0, 0),
        },
        "publication_model": {
            "model_results": 2,
            "estimated_usd": 0.132,
            "pricing_coverage": ratio(1, 2),
            "usage_coverage": ratio(2, 2),
        },
        "current_project_configuration": {
            "model_results": 2,
            "estimated_usd": 0.52,
            "pricing_coverage": ratio(1, 2),
            "usage_coverage": ratio(1, 2),
        },
        "unavailable": {
            "model_results": 1,
            "estimated_usd": None,
            "pricing_coverage": ratio(0, 1),
            "usage_coverage": ratio(1, 1),
        },
    }
    observed_breakdown = {row["model"]: row for row in report["technical"]["models"]}
    assert set(observed_breakdown) == {"Model 01", "Model 02", "unknown"}
    assert observed_breakdown["Model 01"]["estimated_usd"] == 0.132
    assert observed_breakdown["unknown"]["results"] == 3
    assert observed_breakdown["unknown"]["estimated_usd"] is None
    project = report["projects"][0]["technical"]["cost"]
    assert project["cost_model_observed_at"] == "2026-03-02T09:01:00+00:00"
    days = {row["date"]: row for row in report["trends"]["daily"]}
    assert days["2026-01-19"]["priced_publication_model_results"] == 1
    assert days["2026-01-19"]["estimated_usd"] == 0.132
    assert days["2026-01-20"]["priced_current_project_configuration_results"] == 1
    assert days["2026-01-20"]["estimated_usd"] == 0.52
    assert "Оценка по текущей настройке проекта" in doc
    assert "Модель из публикации" in doc
    exported = doc + json.dumps(report)
    assert "synthetic/" not in exported

    named, machine = build_report(source, anonymize=False, costs=True, lang="en")
    assert "Estimate based on current project configuration" in named
    assert current_model not in named + json.dumps(machine)

    disabled, machine = build_report(source, anonymize=True, costs=False, lang="en")
    exported = disabled + json.dumps(machine)
    for field in (
        "estimated_usd",
        "prices_at",
        "cost_model_observed_at",
        "current_project_configuration",
        "current project configuration",
    ):
        assert field not in exported


def test_operator_model_is_dated_and_separate_in_offline_totals():
    source = _snapshot()
    assumed = "synthetic/assumed"
    fallback = "synthetic/current"
    source["assumed_model"] = {"model": assumed, "since": "2026-01-19", "until": "2026-01-20"}
    source["prices"].update(
        {assumed: {"prompt": "1", "completion": "2"}, fallback: {"prompt": "3", "completion": "4"}}
    )
    source["projects"][0].update(cost_model=fallback, cost_model_observed_at="2026-03-02T09:00:00Z")
    baseline = {"outcome": "complete", "tokens": {"input": 1, "output": 1}}
    source["records"][0]["reviews"] = [
        {**baseline, "created_at": "2026-01-18T19:00:00-05:00"},
        {**baseline, "created_at": "2026-01-20T23:59:59Z"},
        {**baseline, "created_at": "2026-01-20T19:00:00-05:00"},
        {**baseline, "created_at": "2026-01-20T08:00:00Z", "model": "synthetic/no-rate"},
        {**baseline, "created_at": "2026-01-20T09:00:00Z", "model_rejected": True},
        {**baseline, "created_at": "2026-01-20T10:00:00Z", "tokens": {}},
    ]
    document, report = build_report(source, anonymize=True, costs=True, lang="en")
    costs = report["technical"]["cost"]
    assert costs["estimated_usd"] == 13
    assert costs["pricing_coverage"] == ratio(3, 6)
    assert costs["by_source"]["operator_assumed_model"]["estimated_usd"] == 6
    assert costs["by_source"]["current_project_configuration"]["estimated_usd"] == 7
    assert costs["unpriced_by_reason"] == {
        "model_unavailable": 1,
        "usage_unavailable": 1,
        "rates_unavailable": 1,
    }
    daily = {row["date"]: row for row in report["trends"]["daily"]}
    assert daily["2026-01-19"]["priced_operator_assumed_model_results"] == 1
    assert daily["2026-01-20"]["priced_operator_assumed_model_results"] == 1
    assert daily["2026-01-21"]["priced_current_project_configuration_results"] == 1
    assert "operator&#x27;s assumed model" in document
    assert assumed not in document + json.dumps(report)


def test_rejected_model_line_never_prices_using_the_current_project_setting():
    source = _snapshot()
    priced_model = "synthetic-model-v1"
    source["prices"][priced_model] = source["prices"]["synthetic/private-model"]
    source["projects"][0].update(
        cost_model=priced_model, cost_model_observed_at="2026-03-02T09:01:00Z"
    )
    token_line = format_token_usage_summary({"usage": {"input": 80, "output": 15, "total": 95}})
    with_model = summarize_result(
        0, 0, 0, 0, review_model=priced_model, token_usage_summary=token_line
    )
    rejected = parse_publication(
        build_marked_note_body(
            summary_with_run_marker(
                with_model.replace(
                    f"- Review model v1: `{priced_model}`", "- Review model v1: malformed-alias"
                ),
                "a" * 32,
            )
        )
    )
    historical = parse_publication(
        build_marked_note_body(
            summary_with_run_marker(
                summarize_result(0, 0, 0, 0, token_usage_summary=token_line),
                "b" * 32,
            )
        )
    )
    assert rejected is not None and rejected["model_rejected"] is True and "model" not in rejected
    assert historical is not None and "model_rejected" not in historical
    source["records"] = [source["records"][0]]
    source["records"][0]["reviews"] = [
        {**rejected, "created_at": "2026-01-19T10:00:00Z"},
        {**historical, "created_at": "2026-01-20T10:00:00Z"},
        {**rejected, "created_at": "2026-01-21T10:00:00Z", "model": priced_model},
    ]
    rendered, report = build_report(source, anonymize=False, costs=True, lang="en")
    technical = report["technical"]
    assert technical["cost"]["estimated_usd"] == 1.1
    assert technical["cost"]["pricing_coverage"] == ratio(1, 3)
    assert technical["cost"]["usage_coverage"] == ratio(3, 3)
    assert technical["cost"]["by_source"]["unavailable"]["model_results"] == 2
    assert technical["cost"]["by_source"]["current_project_configuration"][
        "pricing_coverage"
    ] == ratio(1, 1)
    assert technical["models"][0]["model"] == "unknown"
    days = {row["date"]: row for row in report["trends"]["daily"]}
    assert [days[f"2026-01-{day}"]["estimated_usd"] for day in (19, 20, 21)] == [None, 1.1, None]
    assert "malformed-alias" not in rendered + json.dumps(report)
    assert priced_model not in rendered + json.dumps(report)


@pytest.mark.parametrize(
    ("total", "omit_residual", "estimate"),
    [(95, False, 0.96), (100, False, None), (100, True, None)],
)
def test_cost_requires_all_reported_tokens_to_be_priced(total, omit_residual, estimate):
    source = _snapshot()
    model = "synthetic-model-v1"
    source["prices"][model] = source["prices"]["synthetic/private-model"]
    token_line = format_token_usage_summary(
        {
            "usage": {
                "input": 80,
                "output": 15,
                "total": total,
                "cached_tokens": 20,
                "reasoning_tokens": 5,
            }
        }
    )
    publication = parse_publication(
        build_marked_note_body(
            summary_with_run_marker(
                summarize_result(0, 0, 0, 0, review_model=model, token_usage_summary=token_line),
                "a" * 32,
            )
        )
    )
    assert publication is not None and publication["model"] == model
    assert publication["tokens"]["cached"] == 20 and publication["tokens"]["reasoning"] == 5
    assert publication["tokens"].get("other", 0) == total - 95
    if omit_residual:
        del publication["tokens"]["other"]
    source["records"] = [source["records"][0]]
    source["records"][0]["reviews"] = [{**publication, "created_at": "2026-01-19T10:00:00Z"}]
    _, report = build_report(source, anonymize=True, costs=True, lang="en")
    technical = report["technical"]
    assert technical["counts"]["tokens"]["total"] == total
    assert technical["cost"]["estimated_usd"] == estimate
    assert technical["cost"]["usage_coverage"] == ratio(1, 1)
    assert technical["cost"]["by_source"]["publication_model"]["pricing_coverage"] == ratio(
        int(estimate is not None), 1
    )
    day = next(row for row in report["trends"]["daily"] if row["date"] == "2026-01-19")
    assert (day["tokens"], day["estimated_usd"]) == (total, estimate)


def test_observed_merge_duration_distribution_matches_reference():
    from ocr_toolkit.telemetry.metrics.common import distribution

    actual = distribution([0, 86400, 345600, 1296000])
    assert actual == pytest.approx(
        {
            "count": 4,
            "mean_seconds": 432000,
            "p50_seconds": 216000,
            "p75_seconds": 583200,
            "p90_seconds": 1010880,
        }
    )


def test_bot_activity_is_independent_of_review_counts_and_private_in_both_locales():
    source = _snapshot()
    source["account_activity"] = {"2026-02-01": {"comments": 3, "approvals": 1}}
    for lang in ("en", "ru"):
        html, report = build_report(source, anonymize=True, costs=False, lang=lang)
        assert report["account_activity"] == source["account_activity"]
        assert html.count("<rect x=") == 60
        assert 'class="level4"' in html and 'class="level0"' in html
        assert "synthetic.bot" not in html


def test_reference_review_matrix_and_open_threads_reconcile_for_both_populations():
    from ocr_toolkit.telemetry.metrics.diagnostics import delivery_diagnostics

    corpus = [
        {
            "state": "merged",
            "checkpoints": [{}] * check,
            "revisions": [{}] * depth,
            "discussions": [{"bot_note_count": 1, "resolvable_count": 1, "resolved_count": 0}]
            * output,
            "completeness": {"discussions": "complete", "pipelines": "complete"},
        }
        for check, output, depth in [(2, 1, 1), (1, 0, 0), (0, 1, 0), (0, 0, 0)]
    ]
    for selection, expected in ((corpus, [1, 1, 1, 1]), (corpus[:2], [1, 1, 0, 0])):
        result = delivery_diagnostics(selection)
        assert result["review_output_matrix"] == dict(
            zip(
                (
                    "checked_with_output",
                    "checked_without_output",
                    "output_without_checkpoint",
                    "without_check_or_output",
                ),
                expected,
                strict=True,
            )
        )
        assert result["revision_depth"] == {"1": 1, "2": 1, "3-5": 0, "6-10": 0, "11+": 0}
        assert result["maximum_reviewed_revisions_per_mr"] == 2
        assert result["completed_with_open_discussion"] == ratio(
            len(selection) // 2, len(selection)
        )


def test_packaged_report_catalogs_translate_the_same_fields_and_templates():
    from string import Formatter

    from ocr_toolkit.telemetry.presentation.labels import DEFAULT_LANGUAGE, LANGUAGES, catalog

    reference = catalog(DEFAULT_LANGUAGE)
    for language in LANGUAGES:
        translated = catalog(language)
        assert translated.keys() == reference.keys()
        for key, pattern in reference.items():
            assert translated[key].strip()
            expected = [field for _, field, _, _ in Formatter().parse(pattern) if field]
            actual = [field for _, field, _, _ in Formatter().parse(translated[key]) if field]
            assert sorted(actual) == sorted(expected), key


@pytest.mark.parametrize(("observed", "ready"), [(6, False), (7, True)])
def test_stage_timing_requires_both_intervals_for_seventy_percent(observed, ready):
    from ocr_toolkit.telemetry.metrics.stages import stage_timing

    merged = {
        "state": "merged",
        "created_at": "2026-02-01T00:00:00Z",
        "merged_at": "2026-02-03T00:00:00Z",
        "completeness": {"discussions": "complete", "approvals": "complete"},
    }
    acted = {**merged, "process": {"first_assigned_reviewer_action_at": "2026-02-02T00:00:00Z"}}
    author_only = {
        **merged,
        "process": {"terminal_actor_is_author": True, "involved_reviewer_count": 0},
        "completeness": {"discussions": "complete", "approvals": "complete"},
    }
    result = stage_timing([acted] * observed + [merged] * (10 - observed) + [author_only])
    assert result["population"] == 10 and result["ready"] is ready
    for stage in result["stages"].values():
        assert stage["coverage"] == ratio(observed, 10)
        assert stage["p50_seconds"] == 86400


def test_inactive_days_requires_observed_sources_and_elapsed_full_days():
    from ocr_toolkit.telemetry.metrics.process import inactive_days

    activity = datetime(2026, 4, 1, 12, tzinfo=UTC)
    row = {
        "state": "opened",
        "process": {"latest_meaningful_activity_at": activity.isoformat()},
        "completeness": {
            "discussions": "complete",
            "versions": "complete",
            "approvals": "complete",
        },
    }
    for days in (14, 15, 90):
        assert inactive_days(row, activity + timedelta(days=days, hours=23)) == days
    assert inactive_days({**row, "completeness": {}}, activity + timedelta(days=90)) is None


def test_participant_names_stay_in_named_html_and_require_five_comparable_records():
    source = _snapshot()
    example = source["records"][0]
    source["records"] = [
        {
            **example,
            "iid": i,
            "process": {"participants": {"author": [{"id": 42, "username": "sample-reviewer"}]}},
            "completeness": {"discussions": "complete", "approvals": "complete"},
        }
        for i in range(1, 6)
    ]
    named, report = build_report(source, anonymize=False, costs=False, lang="en")
    assert "sample-reviewer" in named
    assert "sample-reviewer" not in json.dumps(report)
    assert report["process"]["participants"][0]["merge_requests"] == 5
    source["records"][0]["completeness"]["approvals"] = "unavailable"
    named, report = build_report(source, anonymize=False, costs=False, lang="en")
    assert "sample-reviewer" not in named and not report["process"]["participants"]


def test_merge_after_the_reporting_cutoff_counts_as_awaiting_at_that_cutoff():
    source = _snapshot()
    record = source["records"][0]
    record.update(created_at="2026-02-27T09:00:00Z", merged_at="2026-03-04T10:00:00Z")
    source["records"] = [record]
    source["scope"]["updated_at"] = "2026-03-05T09:00:00Z"
    _, report = build_report(source, anonymize=True, costs=False, lang="en")
    assert report["process"]["awaiting_window"] == 1
    assert report["process"]["merged_within_14_days"]["numerator"] == 0


@pytest.mark.parametrize(
    ("extra", "price"),
    [
        ({}, 2.782738),
        ({"cache_read_tokens": 905630}, 1.062041),
        ({"cache_read_tokens": 905630, "cache_write_tokens": 100000}, 1.112041),
    ],
)
def test_native_cache_cost_survives_publication(extra, price):
    line = format_token_usage_summary(
        {
            "summary": {
                "total_tokens": 1340653,
                "input_tokens": 1327974,
                "output_tokens": 12679,
                **extra,
            }
        }
    )
    assert ("cached: 905630" in line) == bool(extra)
    note = summarize_result(0, 0, 0, 0, token_usage_summary=line, review_model="example/model")
    parsed = parse_publication(build_marked_note_body(summary_with_run_marker(note, "b" * 32)))
    assert parsed
    prices = {
        "example/model": {
            "prompt": "0.000002",
            "input_cache_read": "0.00000010",
            "input_cache_write": "0.0000025",
            "completion": "0.000010",
        }
    }
    result = technical_summary([parsed], {}, prices=prices, costs=True)["cost"]
    assert result["estimated_usd"] == price
    assert result["cache_unknown"] == int(not extra)
    if "cache_write_tokens" in extra:
        del prices["example/model"]["input_cache_write"]
        assert (
            technical_summary([parsed], {}, prices=prices, costs=True)["cost"]["estimated_usd"]
            is None
        )


def test_spend_cohort_and_missing_model_hint():
    reviews = [
        {
            "created_at": f"2026-01-0{day}T08:03:00Z",
            "tokens": {"input": n, "output": 0},
            "model": "m",
            "outcome": state,
        }
        for day, n, state in [(1, 1, "budget_exceeded"), (1, 2, "incomplete"), (2, 9, "complete")]
    ]
    reviews.extend(
        [{"tokens": {"input": 5, "output": 0}}, {"tokens": {"input": 1, "output": 0}}, {}]
    )
    result = technical_summary(
        reviews, {}, prices={"m": {"prompt": 1, "completion": 1}}, costs=True
    )["cost"]
    assert (result["mean_usd"], result["median_usd"], result["p90_usd"]) == (
        4,
        2,
        pytest.approx(7.6),
    )
    assert [row["estimated_usd"] for row in result["daily_spend"]] == [3, 9]
    assert result["assumable_results"] == 2
    assert result["incomplete_results"] == result["budget_stops"] == 1
    assert result["unpriced_results"] == result["cache_unknown"] == 3


def test_cache_effect_matches_priced_rows_and_keeps_write_premiums():
    """Exclude unknown cache activity and missing rates from both price totals."""

    reviews = [
        {"model": "m", "tokens": {"input": 100, "output": 10, **extra}}
        for extra in ({"cached": 40}, {"cached": 0}, {"cache_write": 80}, {})
    ]
    prices = {"m": {"prompt": 1, "completion": 2, "input_cache_read": 0.5, "input_cache_write": 2}}
    cost = technical_summary(reviews, {}, prices=prices, costs=True)["cost"]
    assert cost["estimated_usd"] == 540
    assert cost["cache_effect"] == {
        "cache_coverage": ratio(3, 4),
        "cache_read_coverage": ratio(2, 4),
        "cache_write_coverage": ratio(1, 4),
        "cached_input_share": ratio(40, 200),
        "full_price_usd": 360,
        "cache_price_usd": 420,
        "cache_difference_usd": -60,
        "cache_difference_percent": pytest.approx(-100 / 6),
    }
    del prices["m"]["input_cache_write"]
    effect = technical_summary(reviews, {}, prices=prices, costs=True)["cost"]["cache_effect"]
    assert effect["cache_coverage"] == ratio(2, 3)
    assert effect["full_price_usd"] == 240
    assert effect["cache_price_usd"] == 220
    assert effect["cache_difference_usd"] == 20


def test_cache_effect_zero_price_and_unknown_counters():
    """An observed free review has a zero amount but no relative savings."""

    reviews = [{"model": "m", "tokens": {"input": 0, "output": 0, "cached": 0}}]
    prices = {"m": {"prompt": 0, "completion": 0}}
    effect = technical_summary(reviews, {}, prices=prices, costs=True)["cost"]["cache_effect"]
    assert effect["cache_difference_usd"] == 0
    assert effect["cached_input_share"] == ratio(0, 0)
    assert effect["cache_difference_percent"] is None
    del reviews[0]["tokens"]["cached"]
    effect = technical_summary(reviews, {}, prices=prices, costs=True)["cost"]["cache_effect"]
    assert effect["cache_difference_usd"] is None
    assert effect["cache_coverage"] == ratio(0, 1)


@pytest.mark.parametrize(
    ("lang", "title", "amount", "missing"),
    [
        ("en", "How caching affects estimated spend", "$0.03", "Savings are unknown"),
        ("ru", "Как кеш влияет на оценку расходов", "$0,03", "Экономия неизвестна"),
    ],
)
def test_cache_effect_reaches_localized_reports(lang, title, amount, missing):
    """Render the matched estimate only when the operator enables pricing."""

    source = _snapshot()
    html, report = build_report(source, anonymize=True, costs=True, lang=lang)
    effect = report["technical"]["cost"]["cache_effect"]
    assert effect["cache_difference_usd"] == 0.028
    assert title in html and amount in html.split(title)[1] and missing not in html
    del source["records"][0]["reviews"][0]["tokens"]["cached"]
    html, _ = build_report(source, anonymize=True, costs=True, lang=lang)
    assert missing in html
    html, report = build_report(source, anonymize=True, costs=False, lang=lang)
    assert title not in html and "cost" not in report["technical"]


@pytest.mark.parametrize(
    ("lang", "rate", "display"),
    [
        ("en", "0.011", "-$0.001"),
        ("ru", "0.011", "-$0,001"),
        ("ru", "0.02", "-$0,01"),
    ],
)
def test_cache_premium_keeps_its_sign_in_html(lang, rate, display):
    """Render a write premium even when it would round to zero cents."""

    source = _snapshot()
    tokens = source["records"][0]["reviews"][0]["tokens"]
    del tokens["cached"]
    tokens["cache_write"] = 1
    source["prices"]["synthetic/private-model"]["input_cache_write"] = rate
    html, report = build_report(source, anonymize=True, costs=True, lang=lang)
    assert report["technical"]["cost"]["cache_effect"]["cache_difference_usd"] < 0
    assert display in html


@pytest.mark.parametrize("language", ["ru", "en"])
@pytest.mark.parametrize(
    "key",
    [
        "gitlab_history",
        "gitlab_history_groups",
        "gitlab_history_lost",
        "gitlab_history_groups_lost",
    ],
)
def test_gitlab_history_reports_only_proven_exclusions(monkeypatch, language, key):
    """Round-trip the current MR phrases through the offline JSON and HTML report."""
    from ocr_toolkit.common.catalogs import catalog
    from ocr_toolkit.posting.approval import ApprovalResult, ApprovalStatus

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    labels = catalog("reporting", language)
    lost = key.endswith("_lost")
    text = labels[key].format(count=2)
    note = summarize_result(
        0,
        0,
        0,
        0,
        outcome_status="partial",
        reviewer_guide=text,
        approval_result=ApprovalResult(
            ApprovalStatus.NOT_ELIGIBLE, labels["gitlab_partial_approval"]
        ),
        coverage_summary="Coverage: selected 4; completed 4; reused 0; failed 0; waived 0; excluded 2.",
    )
    body = build_marked_note_body(summary_with_run_marker(note, "a" * 32))
    publication = parse_publication(body)
    assert publication and publication["coverage"]["reused"] == 0
    assert publication["approval_primary_reason"] == "paths_excluded"
    for altered in (
        body.replace(text, "> " + text),
        body.replace(text, text + "\n" + text),
        body.replace("excluded 2", "excluded 1"),
    ):
        assert "gitlab_history" not in parse_publication(altered)
    snapshot = _snapshot()
    snapshot["records"][0]["reviews"] = [publication]
    for costs in (False, True):
        html, report = build_report(snapshot, anonymize=True, costs=costs, lang=language)
        assert report["technical"]["counts"]["gitlab_history"] == {
            "history_reviews": 1,
            "history_fresh": 4,
            "history_verified": 0 if lost else 2,
            "history_unverified": 2 if lost else 0,
            "history_lost_reviews": int(lost),
        }
        assert html.count(catalog("telemetry", language)["history_note"]) == 1


@pytest.mark.parametrize("language", ["ru", "en"])
@pytest.mark.parametrize("original_reason", ["gitignore", "user_exclude", "unchanged"])
@pytest.mark.parametrize("key", ["gitlab_history_groups", "gitlab_history_groups_lost"])
def test_gitlab_group_history_preserves_mixed_exclusion_counts(
    monkeypatch, language, original_reason, key
):
    """Use the posted coverage and its localized breakdown to corroborate three skips."""

    from ocr_toolkit.common.catalogs import catalog
    from ocr_toolkit.posting.approval import ApprovalResult, ApprovalStatus

    monkeypatch.setenv("OCR_REVIEW_LANGUAGE", language)
    labels = catalog("reporting", language)
    exclusions = {"user_exclude": 3}
    exclusions[original_reason] = exclusions.get(original_reason, 0) + 2
    coverage = dict(selected=4, completed=4, reused=0, failed=0, waived=0, excluded=5)
    lost = key.endswith("_lost")
    text = labels[key].format(count=3)
    note = summarize_result(
        0,
        0,
        0,
        0,
        outcome_status="partial",
        reviewer_guide=text,
        approval_result=ApprovalResult(
            ApprovalStatus.NOT_ELIGIBLE, labels["gitlab_partial_approval"]
        ),
        coverage_summary=labels["review_exclusions"].format(**coverage),
        exclusion_reasons=exclusions,
    )
    body = build_marked_note_body(summary_with_run_marker(note, "a" * 32))
    publication = parse_publication(body)
    assert publication and publication["coverage"] == coverage
    history = {
        "history_reviews": 1,
        "history_fresh": 4,
        "history_verified": 0 if lost else 3,
        "history_unverified": 3 if lost else 0,
        "history_lost_reviews": int(lost),
    }
    assert publication.get("gitlab_history") == history
    counts = technical_summary([publication], {}, prices={}, costs=False)["counts"]
    assert counts["coverage"]["excluded"] == 5
    assert counts["coverage"]["reused"] == 0
    assert counts["gitlab_history"] == history

    prefix = "- " + labels["exclusion_reasons"].partition("{reasons}")[0]
    (breakdown,) = (line for line in body.splitlines() if line.startswith(prefix))

    def reason(name, count):
        return labels["exclusion_reason_count"].format(
            reason=labels[f"exclusion_reason_{name}"], count=count
        )

    def breakdown_with(*entries):
        return "- " + labels["exclusion_reasons"].format(reasons=", ".join(entries))

    for tampered in (
        body.replace(breakdown + "\n", ""),
        body.replace(breakdown, f"{breakdown}\n{breakdown}"),
        body.replace(breakdown, breakdown_with(reason("user_exclude", 3))),
        body.replace(breakdown, breakdown_with(reason("gitignore", 3), reason("user_exclude", 2))),
        body.replace(
            breakdown, breakdown_with(reason("user_exclude", 2), reason("user_exclude", 3))
        ),
        body.replace(breakdown, breakdown_with(reason("user_exclude", 5), "unknown 1")),
        body.replace(text, labels[key].format(count=0)),
        body.replace(text, labels[key].format(count=6)),
        body.replace(
            text, labels["gitlab_history_lost" if lost else "gitlab_history"].format(count=3)
        ),
    ):
        rejected = parse_publication(tampered)
        assert rejected and rejected["coverage"] == coverage
        assert "gitlab_history" not in rejected

    if original_reason != "user_exclude":
        contradicted = parse_publication(body.replace(text, labels[key].format(count=5)))
        assert contradicted and "gitlab_history" not in contradicted
